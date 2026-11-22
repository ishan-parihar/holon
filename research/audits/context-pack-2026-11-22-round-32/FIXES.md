<!-- the design record from round 27 onward: what the last review found and what was done -->
## 4v. Round 27: the external review, and three defects it found that I had written

Round 26 built the pack and could not send it (a stale composer in the tool's own tab). Round 27 sent
it -- 135,699 characters to Hydrogen at xhigh -- and got 21,296 characters back. Three of its
findings reproduced against the tree on the first try, and **all three were in code I had written and
tested myself.**

    (1) record_failure un-gated a gated subject
        Two runs in flight; the first closes operational (limit 1, gates), the second agent
        (retry_after 3, limit 4). n = 2 < 4, so state = 'retrying' was written OVER the gate.
        A second failure unlocked the breaker. The mode went with it, and a caller naming no
        check_id erased the binding that says what repairs the subject.

    (2) revert_stale_probes compared 'T' against ' '
        probe_at is written by _now() as 'YYYY-MM-DDTHH:MM:SS.ffffffZ'; the cutoff was built by
        SQLite's datetime('now', ?) as 'YYYY-MM-DD HH:MM:SS'. Index 10 is 'T' (0x54) against ' '
        (0x20), so on the same UTC date the comparison is always False. A probe opened at 00:01Z
        would not revert until the next UTC day: 24 hours, not fifteen minutes. The same method
        wrote gated_at with datetime('now'), a space-separated stamp into a column _now() fills
        with 'T...Z'.

    (3) the dossier rule I added in round 16 was defeated by dossier=""
        The guard accepted the STORED path when the argument was blank -- right -- and then
        COALESCE(?, dossier) wrote that blank over it, because SQLite returns the empty string
        rather than NULL. Promoting produced a production row with no dossier, which is the exact
        state the rule exists to prevent.

### Why my own tests missed all three

Each has the same shape: **the test asserted the property I believed the code had, not the property
the code could lose.**

    (1) no test ran two failures of DIFFERENT classes against one subject. Every test used one
        class, so the budget never disagreed with the mode.
    (2) the stale-probe test used probe_at='2020-01-01T00:00:00Z'. A timestamp so old the year
        decides, where the format never matters. The reviewer's falsifier -- a real _now()
        timestamp, twenty minutes ago, same UTC date -- is the case that runs.
    (3) the dossier test asserted that a flip with NO dossier is refused, and that a flip with one
        succeeds. It never promoted a row that ALREADY HAD one, which is the only path where the
        blank could erase anything.

That is the third consecutive round whose lesson is a form of vacuity. Rounds 19, 20 and 22 each
found a test that passed for a reason unrelated to the claim. This round found three more, and they
came from an outside reviewer precisely because an outside reviewer has no stake in the belief.

### Four findings deferred, with their falsifiers recorded

    (a) check_id is written by no kernel caller for RUN failures, so an operational gate from a
        run failure can never auto-re-arm. Only _guard_triggers writes it, and only for a work
        that has a guard. Falsifier: git grep -n "check_id" holon/ -- no non-test caller
        writes a non-empty check_id into automation_gates for a failed run.
    (b) subject_key_for('adopted', missing_id) returns adopted:missing_id, where an unresolvable
        OPERATION raises. The adopted path fails silently.
    (c) proposed automations still fire. _retired_automations reads only state='retired', so a
        declared-but-never-tested automation runs from the moment it is declared -- which is the
        one thing the lifecycle's first state means.
    (d) a gated multi-stage template still instantiates new firings. gated_task_ids keys on
        t.stage, so a gate on execute leaves plan running on every firing.

(a) and (c) are the objective's own wording rather than robustness: (a) is R3's "a gate opens when
a repair is verified" and (c) is R1's "proposed, never run". Both are next.

## 4w. Round 28: the state that meant nothing, and a vacuous test

Closing finding (c) of the external review: `_retired_automations()` read `state='retired'` alone,
and `declare()` starts every automation at `proposed`. The first state means *declared, never run*,
and the tick's only stop list did not know it existed.

    declare()  -> proposed      <- the tick fired it anyway
    (the fix)  -> proposed, retired   <- both non-running states, one query

All 125 live rows are `testing`, so nothing was misfiring. The defect was in the path every NEW
automation takes, and it would have fired on the first one declared after the upgrade -- which is
how a defect that "cannot happen today" becomes an incident next month.

### The vacuous test, one more time

My first version asserted on `tick()`: the schedule had no `template_id`, so `_fire_recurring`
returned "no approved plan" and nothing fired -- **for a reason unrelated to the list under test.**
The assertion passed, the mechanism was untouched, and only asking "does the tick's report say the
schedule was stopped?" exposed it.

The fix asserts the mechanism directly (`_retired_automations()` contains the id) and then,
separately, that the tick's report names the state. That is rounds 19, 20, 22 and 27 again: **an
assertion on an outcome two paths can produce is not an assertion about the path you meant.**

Rounds 19 and 28 are the same shape at different depths. Round 19's `_automation_state` returned None
for the case it existed to catch, and the test passed because the sampling path also returns None.
Round 28's stop-list omitted `proposed`, and the test passed because the schedule had no template.
In both cases the fixture, not the code, supplied the passing result.

## 4x. Round 29: the check binding, and a test that lied about the path

Finding (a) of the review: `enter_probing` refuses a blank `check_id`; `record_run_outcome` passed
none; so a gate from a run failure could ONLY be cleared by `holon lifecycle release`. That makes R3's
central claim -- a gate opens when a repair is verified -- unreachable for the classes that actually
gate: `permission`, `missing_dependency`, `invalid_configuration`, `tools_refused`, `command_error`.

    [breaker] class_checks.<class> = "<a [checks.class] entry>"
                               |
    Work._record_automation_outcome -> record_run_outcome(check=...) -> record_failure(check_id=...)
                               |
    enter_probing(check=...) now reachable for run failures

Three deliberate decisions worth recording.

**The kernel invents no check.** The name must resolve to a `[checks.class]` entry that EXISTS. A
name nothing runs would leave the gate un-re-armable again -- the defect the mechanism exists to
stop, one level down. An unset class binds nothing and keeps the Chair's release, which is honest
rather than clever.

**The config is declared, BYLAWS §6 documents it**, and `bind.config` passes: a new config key that
lint cannot see is a key the Chair cannot trust.

**The test had to drive the closed run, not the column.** My first version pre-set
`runs.failure_class='missing_dependency'` and then called `_close_run` -- which RECOMPUTES the class
from the log and overwrote my hand-set value. The test failed for a reason that had nothing to do
with the change. Driving the real path (a script work that exits non-zero, which `classify_log`
deterministically reads as `command_error`) is slower and is the only version that exercises the
wiring under test. That is the same lesson as round 28: a fixture that sets a value the code will
overwrite is a fixture that proves nothing about that code.

## 4y. Round 30: a wrong id must not look like a right one

Finding (b) of the review, and the last of the identity seams. `subject_key_for` is the one place the
three identity spaces meet, and it was inconsistent about what to do when an id resolves to nothing:

    operation  -> schedule with no template  -> ValueError   (right)
    wake       -> any string                 -> schedule:<ref>
    adopted    -> no registry row            -> adopted:<ref>  (WRONG: a key naming nothing)

Measured live: `operation 'sch_nope'` raised; `adopted 'auto_nope'` returned `adopted:auto_nope` in
silence. Every consumer of that key then behaved as if the automation existed -- the dossier reported
zero measured writes ("this automation has never done anything"), the breaker gated a subject no
scheduler runs, the window counted a schedule that is not there.

The rule is now uniform: **an id that resolves to no row is an error, not a name.** A real adopted row
still keys by its UNIT, because the unit is what survives the kernel re-adopting it; the row id is
bookkeeping and must not become identity.

Both production callers were already safe, which is worth recording rather than assuming: the CLI
reaches the call only when `_find_lifecycle` returned a row, and `service.py` holds a schedule row it
read moments earlier. A stricter callee breaks a caller only when the caller was already wrong.

That closes the identity findings from the review -- rounds 8, 13, 19, 20 and now 30. The pattern was
stated in round 20 and is now true everywhere: a row, a gate and a dossier each name the same
automation differently, and every reader asks `subject_key_for` instead of inventing a lookup.

## 4z. Round 31: the last finding, and two readers that named one stage

Finding (d) of the review was "a gated multi-stage template still instantiates new firings". Tracing
it found something larger, and then a second defect in the same method.

    (i)  schedule_gated asked is_gated("schedule:<id>", "execute")
         A RUN FAILURE is recorded at template:<id>. Never matched. The schedule kept firing,
         instantiating a new WORK every interval, with the gate's own note unread.

    (ii) is_gated("schedule:<id>", "execute")
         A DISPATCH CRASH is recorded at stage `dispatch` -- a BOUNDARY, not a task stage.
         Never matched either. The schedule key the tick consulted could not be hit at all.

So the schedule gate was reachable by neither of the two things that set it. That is the round-11
defect (a reader that consults one population) returning through the stage axis instead of the
identity axis, in the same method, one round after the identity version was closed.

The fix is one question the tick actually has -- is this subject gated at ANY boundary -- plus both
keys:

    is_gated_at_any_stage("schedule:<id>")  OR  is_gated_at_any_stage("template:<id>")

Narrow on purpose. A gated operation must not stop its neighbours, and a released gate whose probe is
in flight is NOT gated, because the rule is `state='gated'` and not "has a row".

That closes (a)-(d). The review's four deferred findings are all closed, and with them the identity
and reader seams that ran through rounds 8, 13, 19, 20, 28, 30 and 31.
