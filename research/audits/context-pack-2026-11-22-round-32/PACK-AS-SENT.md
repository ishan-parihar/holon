# CONTEXT PACK — context-pack-2026-11-22-round-32

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-STATE

# FILE: research/audits/context-pack-2026-11-22-round-32/FIXES.md (lines 1,176)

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

# SECTION B-ASK

# FILE: research/audits/context-pack-2026-11-22-round-32/ASK.md (lines 1,48)

# What this round asks

A prior review round (Hydrogen, xhigh) produced four findings. All four are now closed, plus three
defects it found in its own first pass. This round asks two questions.

## 1. Are the fixes right, and did any of them introduce a new defect?

Each fix is small and each has guard tests, but a fix that closes one seam can open another. The
riskiest, in my own estimation:

- **`record_failure` now refuses to un-gate.** A gated subject stays gated regardless of a later
  failure's mode or budget. The failure mode this could introduce: a subject gated on a WEAK
  criterion (say `efficacy` after one bad result) can now never be retried by the breaker even if
  the next three runs would have succeeded. Is that right, or does it make the breaker sticky in a
  way that stops healthy work?

- **`schedule_gated` now consults two keys** (`schedule:<id>` and `template:<id>`) at ANY stage.
  The risk: a gate on a template stops every schedule that fires it. If one operation is broken, do
  its neighbours go down with it? The test says no, but the test is mine.

- **`subject_key_for('adopted', missing)` now raises.** The CLI and the service both call it. I
  checked both callers reach it only with a row in hand, but a caller I have not found would now get
  an exception where it used to get a string.

- **`_retired_automations` now holds `proposed` too.** The tick's stop list. If a schedule is
  declared `proposed` and an operator expects it to run, it now silently does not. Is that the right
  default, and does anything tell them?

- **`[breaker] class_checks.<class>` is new config.** The kernel invents no check; an unset class
  binds nothing. Is "no check bound" the right default, or should a missing mapping be a warning?

## 2. What did the fixes miss?

The prior round's sharpest finding was that a reader consulted a different population than its
writer. I closed four instances of that in four rounds. The question is whether the SHAPE is gone or
only the instances I happened to look at.

Specifically:
- Are there other places where a subject is keyed one way and read another?
- Is `proposed` now the only state with a behaviour, or do `testing`/`production`/`retired` each
  have exactly one? A four-state machine where three states are decorative is a two-state machine
  with extra rows.
- The breaker has four modes and four budgets. Are any of the budgets now wrong given that a gated
  subject cannot be un-gated by another failure?

## What would falsify each answer

Name the file and the function. A finding I cannot locate is one I cannot fix.

# SECTION C-LAW

# FILE: AGENTS.md (lines 52,78)

## Laws (enforced by `holon lint`, `holon doctor`, the tests, and -- for law 9 -- CI)

Measured 2026-11-19 (`research/audits/context-pack-2026-11-19-round1/MEASURED-LAWS.md`): nine of the
ten below have a *running* mechanism — a lint rule, a doctor check, or a test that carries them.
**Law 9 has none, and cannot have one in the kernel**: it is a property of the commit, not the tree.
It is enforced in CI by `tools/tests_first_gate.py`, which fails a change under `holon/`,
`adapters/`, `install.py` or `tools/` that brings no change under `tests/`.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is `Work.replan`, which reopens a **terminal** work (`failed` → `open`): `_set` refuses every transition out of `done`/`failed`/`cancelled` and a Chair replan is exactly that transition, so it writes the row and its event directly. That is deliberate and load-bearing — the alternative is a failed work the Chair cannot reopen — but it means the hash-chained event for a reopen is written by hand rather than by the primitive, so anything asserting on the chain must not assume `_set` is the only writer.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** This repository — the `holon` kernel, this overlay and the
    `project-genome` skill — is **A**. The Chair's production venture runtime (Paperclip, ZeroClaw,
    the Hermes organism, the VPS) is **B**. They share vocabulary ("departments", "operations",
    "employees", "ventures") and **nothing else**. A finding about one is never evidence about the
    other: a gap in A is A's to close, an outage in B is B's, and A's work never waits on B. The
    bridge between them (the ventures import) is a **separate, Chair-gated program**, not A's
    critical path. Read the dated `docs/design/` records in your own overlay — the operator's
    2026-10-20 A-side boundary record is where the scope statement and the gap list live — before
    reporting anything about "the organism", "the ventures" or "the migration".


# FILE: docs/BYLAWS.md (lines 124,124)

## 6. `holon.toml` reference

# SECTION D-EVIDENCE

# FILE: holon/execution/breaker.py (lines 1,452)

"""The breaker: a per-subject circuit breaker with a half-open probe.

WHY THIS EXISTS. The previous breaker derived its state from `runs` joined to `tasks`, grouped by
`(parent_id, stage)` -- a per-firing key. Recurring work gets a NEW work and a NEW `parent_id` on
every firing, so the count reset to zero each time and the breaker never engaged. Measured live on
2026-11-20: one template had **286 works and 151 failed runs** while its schedule read
`failure_streak=0`. That is the estate's worst offender, never once backed off.

Three further defects it fixes:

  * It filtered `status='failed'`, so the 47 timeout runs -- a harness stopped at its deadline --
    were invisible to it.
  * It keyed on nothing but `(work, stage)`, so there was no way to say "this OPERATION keeps
    failing" across its firings.
  * A time-based ladder re-arms a broken thing on a timer. The 10-minute doubling capped at a day
    still means a deterministically failing job gets a fresh chance every day, forever.

THE DESIGN (docs/design/2026-11-21-automation-rearchitecture.md §3):

  * the key is the SUBJECT (`template:`, `work:`, `employee:`, `schedule:`), which is stable across
    firings -- this is the actual fix;
  * the PRIMARY classification is the BOUNDARY (which step the kernel just ran), because it is
    populated on 100% of attempts while `runs.failure_class` is NULL or 'unknown' on 80% of them;
  * `FAILURE_CLASSES` demotes to mechanism metadata that selects a retry budget inside `execution`;
  * a gate releases through a HALF-OPEN probe -- `gated -> probing -> clear | gated` -- never on a
    clock, and a failed probe does not refund the retries already spent.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from holon.core import vocab

# The subject kinds a breaker row may name. A dispatch that failed before it claimed work has no
# work to key on, so the dispatch target is the subject -- which is why this is not simply
# "template or work".
# `adopted` names a unit the kernel WATCHES rather than runs -- a systemd timer or a crontab entry
# recorded in the adopted registry. It is here because R7 puts the lifecycle over adopted units too,
# and a lifecycle whose subjects cannot be keyed cannot be gated, measured or reported on.
SUBJECT_KINDS = ("template", "work", "employee", "schedule", "adopted")


def subject_key(kind: str, ref: str) -> str:
    """The stable name of the thing that keeps failing.

    `template:<task_id>` for a recurring operation is the load-bearing one: two firings of one
    operation are two works and ONE subject, so the streak accumulates across them instead of
    resetting. Keying on the work is what made the old breaker inert.
    """
    if kind not in SUBJECT_KINDS:
        raise ValueError(f"{kind!r} is not a breaker subject kind; it must be one of {SUBJECT_KINDS}")
    if not ref:
        raise ValueError("a breaker subject needs the id it is about")
    return f"{kind}:{ref}"


def disposition_for(boundary: str, failure_class: str | None) -> tuple[str, int]:
    """What to do about a failure, and how many attempts it gets first.

    Returns `(mode, retry_budget)`. The boundary decides the mode; the class only picks the budget
    inside `execution`, because the class is absent on most failures and the boundary never is.

    A boundary this build does not know is refused rather than guessed: a silent default here would
    put an unknown failure mode into the breaker's rows, and a row with a mode nothing reads is a
    failure nobody sees.
    """
    if boundary not in vocab.BREAKER_BOUNDARIES:
        raise ValueError(f"{boundary!r} is not a breaker boundary; it must be one of "
                         f"{vocab.BREAKER_BOUNDARIES}")
    if boundary == "dispatch":
        # A DISPATCH CRASH gets ONE retry, not zero. The distinction is what the failure IS: an
        # operational REFUSAL is a condition that will still hold on the next attempt (a spent
        # allowance, an active backoff), so spending an attempt on it buys nothing. A CRASH is an
        # event -- the process raised -- and a single crash is not a pattern. Measured live
        # 2026-11-21: exactly 6 crashes all-time on 3 schedules, all on one day, each a single
        # event; budget 0 would have gated all three permanently on the first crash, and nothing
        # would ever clear them because a gate must not open on a clock.
        #
        # One retry lets a transient crash pass while a schedule that crashes again is gated --
        # which is the shape the breaker is for. Note the recorder only routes CRASHES here; a
        # refusal is deliberately not recorded at all (see `Kernel.record_dispatch`).
        return "operational", 1
    if boundary == "contract_rubric":
        return "rubric", max(0, vocab.BREAKER_THRESHOLDS["rubric"] - 1)
    if boundary == "verification_efficacy":
        return "efficacy", 0
    # execution: the class chooses the budget.
    cls = failure_class or None
    if cls in ("permission", "missing_dependency", "invalid_configuration", "tools_refused"):
        return "operational", 0
    if cls == "command_error":
        # It ran, and reported failure. A second attempt is the same command failing the same way,
        # so this is efficacy: no retry, a rework.
        return "efficacy", 0
    if cls in ("route_timeout", "deadline", "no_output"):
        return "agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)
    # NULL and 'unknown': ZERO retries, then the subject stops until a human looks at it. Not three
    # -- 615 of 758 failed runs (81.1%) arrive here, and spending three runs each on an
    # undiagnosed fault is how an estate turns 758 failures into two thousand.
    #
    # The returned number is RETRIES, not attempts: `record_failure` gates when
    # `streak >= retry_after + 1`. An earlier draft returned 1 here, which read as "one probe"
    # but meant "one retry", and so allowed two attempts before gating -- the exact off-by-one
    # that let an undiagnosed failure run twice.
    return "agent", 0


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class Breaker:
    """The gate table, read and written through one object.

    Every method is a single transaction or a single statement, because this is consulted on the
    claim path: a breaker that takes a second lock is a breaker that stops the heartbeat.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ── reads ────────────────────────────────────────────────────────────────────
    def gate(self, subject: str, stage: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM automation_gates WHERE subject_key=? AND stage=?", (subject, stage)).fetchone()

    def streak(self, subject: str, stage: str) -> int:
        row = self.gate(subject, stage)
        return int(row["streak"]) if row else 0

    def is_gated(self, subject: str, stage: str) -> bool:
        row = self.gate(subject, stage)
        return bool(row) and row["state"] == "gated"

    def is_gated_at_any_stage(self, subject: str) -> bool:
        """Whether this subject is gated at ANY boundary, not just one named stage.

        A reader that names a stage cannot find a gate recorded at another: `schedule_gated` asked
        `is_gated("schedule:<id>", "execute")` while a dispatch CRASH is recorded at stage `dispatch`
        -- a BOUNDARY, not a task stage -- so a schedule the breaker had stopped kept firing. Same
        defect as round 11, one reader over.

        One indexed lookup on `(subject_key, state)`, and False when the breaker is off or has no
        gates at all.
        """
        return bool(self.conn.execute(
            "SELECT 1 FROM automation_gates WHERE subject_key=? AND state='gated' LIMIT 1",
            (subject,)).fetchone())

    def is_probing(self, subject: str, stage: str) -> bool:
        row = self.gate(subject, stage)
        return bool(row) and row["state"] == "probing"

    def gated_subjects(self) -> list[dict]:
        """Every OPEN gate: `gated`, and `probing` -- a gate whose one probe has not resolved.

        `state='gated'` alone hid a released gate whose probe never ran, because the probe may never
        run at all: the work was deleted, the dispatch crashed before creating a run, or the schedule
        was retired in the meantime. The row then vanished from `holon lifecycle gates` and
        `release()` refused it (`is_gated` is False), so there was no operator path back. That is the
        same defect as a gate with no release, one state over.

        A `probing` gate is NOT reported as blocking -- `is_gated` stays False and the claim path
        ignores it, correctly, because the whole point of releasing is to let one run through. It is
        reported so the operator can see the probe is outstanding and re-release it.
        """
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_gates WHERE state IN ('gated','probing') "
            "ORDER BY gated_at")]

    def list_gates(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_gates ORDER BY gated_at, subject_key")]

    # ── writes ───────────────────────────────────────────────────────────────────
    def record_failure(self, subject: str, stage: str, mode: str, *, retry_after: int | None = None,
                       check_id: str | None = None, note: str | None = None) -> str:
        """Count a failure and gate the subject once it has spent its budget.

        Returns the resulting state: `'gated'`, `'probing'` or `'retrying'`. The streak is
        incremented on the row whether or not it gates, because the whole point is that it survives
        across firings -- that is the defect this class exists to fix.
        """
        if mode not in vocab.FAILURE_MODES:
            raise ValueError(f"{mode!r} is not a failure mode; it must be one of {vocab.FAILURE_MODES}")
        row = self.gate(subject, stage)
        n = (int(row["streak"]) if row else 0) + 1
        # THE BUDGET, NOT THE MODE, DECIDES. `disposition_for` computes how many attempts a
        # failure deserves (0 for a refused environment, 1 for an undiagnosed one, the agent
        # threshold for a transient route failure) and `retry_after` carries it here. Recomputing
        # it from `mode` alone applied the full agent budget to the 81% of failures that carry no
        # class at all -- the one group nobody has diagnosed.
        limit = vocab.BREAKER_THRESHOLDS[mode] if retry_after is None else max(0, int(retry_after)) + 1
        # A GATED SUBJECT STAYS GATED. Found by the round-26 review: with two runs of one subject
        # in flight -- which `unlimited` makes likely, since it drops the per-department concurrency
        # ceiling -- the first can close `operational` (limit 1, so it gates) and the second
        # `agent` (retry_after 3, so limit 4). `n = 2 < 4` then wrote `retrying` OVER the gate.
        # A second failure unlocked the gate. That inverts the breaker: a subject that has failed
        # twice is more proven broken, not less, and the mode with the larger budget must not
        # overwrite the mode that already gated it. Only a probe resolving or the Chair's release
        # opens a gate.
        already_gated = bool(row) and row["state"] == "gated"
        gated = already_gated or n >= limit
        state = "gated" if gated else "retrying"
        # ...and the mode that gated is the mode that names the repair: `operational` means fix a
        # dependency, `efficacy` means the prompt or the criterion. Letting a later transient
        # failure relabel it `agent` -- "the body kept dying" -- sends the operator to the wrong
        # fix, which is the failure round 24 closed for refusals.
        if already_gated:
            mode = row["mode"]
        # A caller that named no check must not erase the binding that says what repairs this. Same
        # class of bug round 15 fixed for probes: `ON CONFLICT ... check_id=excluded.check_id`
        # wrote NULL over `unit.down`.
        bound = check_id if (check_id or "").strip() else (row["check_id"] if row else None)
        self.conn.execute(
            "INSERT INTO automation_gates "
            "(subject_key, stage, state, mode, streak, gated_at, check_id, note, probe_at) "
            "VALUES (?,?,?,?,?,?,?,?,NULL) "
            "ON CONFLICT(subject_key, stage) DO UPDATE SET "
            "state=excluded.state, mode=excluded.mode, streak=excluded.streak, "
            "gated_at=excluded.gated_at, check_id=excluded.check_id, note=excluded.note, "
            "probe_at=NULL",
            (subject, stage, state, mode, n,
             _now() if gated else (row["gated_at"] if row else None), bound, note))
        return state

    def revert_stale_probes(self, older_than_s: int = 900) -> int:
        """Return probes older than `older_than_s` to `gated`. Returns the count reverted.

        `probe_at` was written when a gate was released and cleared when it resolved, and nothing
        read it. This is the read: a probe opened fifteen minutes ago with no run behind it is not in
        flight, and a reader must not be told it is.

        Fifteen minutes because the heartbeat is two minutes: a probe that has not resolved in seven
        ticks was not going to. The row goes back to `gated`, which is the honest state -- it is
        visible in `lifecycle gates` and the Chair can release it again.

        Called from the heartbeat beside `sweep_orphans`, which does the same job for a gate whose
        subject went away.
        """
        # THE CUTOFF IS COMPUTED IN PYTHON, NOT BY SQLITE. `probe_at` is written by `_now()` as
        # `YYYY-MM-DDTHH:MM:SS.ffffffZ`; SQLite's `datetime('now', ?)` emits
        # `YYYY-MM-DD HH:MM:SS`. The two differ at index 10 -- 'T' (0x54) against ' ' (0x20) --
        # so whenever both fall on the same UTC date the comparison asks `'T' < ' '`, which is
        # always False. A same-day probe never reverted: it stayed `probing`, which means
        # un-excluded, until the next UTC day -- 24 hours, not the fifteen minutes this method
        # promises. Round 9 fixed this exact class of bug in `window.py`; round 15 reintroduced
        # it here.
        cutoff = _utcnow() - timedelta(seconds=int(older_than_s))
        cut = cutoff.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        n = self.conn.execute(
            "SELECT count(*) FROM automation_gates WHERE state='probing' AND probe_at IS NOT NULL "
            "AND probe_at < ?", (cut,)).fetchone()[0]
        if not n:
            return 0
        self.conn.execute(
            "UPDATE automation_gates SET state='gated', probe_at=NULL, gated_at=? "
            "WHERE state='probing' AND probe_at IS NOT NULL AND probe_at < ?",
            (_now(), cut))
        return int(n)

    def sweep_orphans(self) -> int:
        """Drop gates whose subject has no work left to gate. Returns the count dropped.

        WHY A SWEEP. A `work:` gate is written when a one-off work fails, and a one-off work can be
        cancelled, replanned or garbage-collected. Nothing then clears its gate: `gated_task_ids()`
        finds no ready task to exclude, and the claim path stops consulting it — while
        `holon lifecycle gates` lists it forever, and a Chair release of it opens a probe run for
        work that does not exist.

        A gate that outlives its subject is the same defect class as a gate with no release: the
        mechanism stops something and then cannot be cleaned up, so it accumulates. Found while
        answering "can an automation get permanently stuck?" — it can, without ever having been
        gated in a way anyone sees.

        `template:` gates are kept unconditionally. A recurring operation may have no firing in
        flight at the moment of the sweep, and its gate is about the OPERATION, not one work:
        sweeping those would make the breaker inert exactly when the operation is between firings,
        which is the state the estate is in most of the time.

        Called from the heartbeat beside `sweep_leases`, which does the same job for runs whose work
        went away.
        """
        gone = [r[0] for r in self.conn.execute(
            "SELECT g.subject_key FROM automation_gates g "
            "WHERE g.subject_key LIKE 'work:%' AND NOT EXISTS ("
            "  SELECT 1 FROM tasks t WHERE t.id = substr(g.subject_key, 6))")]
        for key in gone:
            self.conn.execute("DELETE FROM automation_gates WHERE subject_key LIKE 'work:%' AND subject_key=?",
                              (key,))
        return len(gone)

    def record_success(self, subject: str, stage: str) -> None:
        """A verified success clears the subject: the gate and the streak both go."""
        self.conn.execute("DELETE FROM automation_gates WHERE subject_key=? AND stage=?", (subject, stage))

    def enter_probing(self, subject: str, stage: str, *, check_passed: bool,
                      check: str | None = None) -> bool:
        """Half-open: release a gated subject to exactly one probe run.

        Refuses unless the subject is gated AND its bound check passed. Time is not a repair, which
        is the whole correction of the old ladder.

        `check` names WHICH check passed. When the gate names one, it must match: a gate that says
        "re-arms when unit.down passes" has not been repaired by unit.up passing, and ignoring the
        name would make the column decorative.
        """
        # STRICT: only a `gated` subject enters probing. A `probing` subject already has a probe in
        # flight, and `release()` -- not this -- is the operator's re-release path for one that
        # never ran. Widening both guards to the same text landed the fix on the wrong method once;
        # each keeps its own rule and its own comment.
        row = self.gate(subject, stage)
        if row is None or row["state"] != "gated":
            return False
        # NO CHECK BOUND, NO AUTOMATIC RE-ARM. `check_id` is the gate's own statement of what has
        # to be repaired. A subject gated with none has made no such statement, and opening it on a
        # passed check that was never named would be a gate that opens on nothing -- the old
        # ladder's failure in new clothing. The Chair's `release()` remains the only path for those.
        if not check_passed:
            return False
        bound = (row["check_id"] or "").strip()
        if not bound:
            return False
        # THE NAME MUST MATCH. A gate that says "re-arms when unit.down passes" has not been
        # repaired by unit.up passing; ignoring the name would make `check_id` decorative in the
        # one place it decides something.
        if check is not None and check != bound:
            return False
        self.conn.execute(
            "UPDATE automation_gates SET state='probing', probe_at=? WHERE subject_key=? AND stage=?",
            (_now(), subject, stage))
        return True

    def release(self, subject: str, stage: str, *, by: str = "chair") -> bool:
        """An operator release: the one way a gate opens without a check passing.

        `probing` is releasable too. A probe that never ran -- work deleted, dispatch crashed before
        it created a run, schedule retired meanwhile -- left the row in a state `is_gated` rejects,
        so the one escape from a gate was unavailable exactly when it was most needed.
        """
        row = self.gate(subject, stage)
        if row is None or row["state"] not in ("gated", "probing"):
            return False
        self.conn.execute(
            "UPDATE automation_gates SET state='probing', probe_at=?, note=coalesce(note,'')||' released by '||? "
            "WHERE subject_key=? AND stage=?", (_now(), by, subject, stage))
        return True

    def record_probe_failure(self, subject: str, stage: str) -> None:
        """A failed probe re-locks WITHOUT refunding the retries already spent.

        Handing the budget back is how a flapping automation gets three more chances every time it
        flaps. The streak is deliberately untouched.
        """
        self.conn.execute(
            "UPDATE automation_gates SET state='gated', probe_at=NULL, gated_at=? "
            "WHERE subject_key=? AND stage=?", (_now(), subject, stage))

# ── the join from a run to its subject ────────────────────────────────────────
#
# The breaker is keyed on what keeps failing, and a run does not know what that is: it knows its
# task, and the task knows its parent work, and the WORK knows whether it is a firing of a recurring
# operation. This is that join, in one place, so the claim path and the recording path cannot
# disagree about which subject a task belongs to.

def subject_for(conn: sqlite3.Connection, task_id: str) -> tuple[str, str] | None:
    """`(subject_key, stage)` for a task, or None when the task has no work to belong to.

    A task whose parent work was created by `_fire_recurring` carries
    `requested_by = 'recurring:<template_task_id>'`. That template id is the STABLE name of the
    operation, which is the whole fix: two firings are two works and one subject.
    """
    row = conn.execute(
        "SELECT t.stage AS stage, w.id AS work_id, w.requested_by AS requested_by "
        "FROM tasks t JOIN tasks w ON w.id = t.parent_id WHERE t.id=?", (task_id,)).fetchone()
    if row is None:
        return None
    stage = row["stage"]
    if not stage:
        return None
    req = row["requested_by"] or ""
    if req.startswith("recurring:"):
        template = req[len("recurring:"):]
        if template:
            return f"template:{template}", stage
    return f"work:{row['work_id']}", stage


def record_run_outcome(conn: sqlite3.Connection, task_id: str, status: str,
                       failure_class: str | None, check: str | None = None) -> str | None:
    """Feed a finished run to the breaker. Returns the resulting state, or None if not applicable.

    A run that SUCCEEDED clears its subject's streak for that stage -- a verified success is the
    only thing that may reset a breaker, because a run that merely completed without failing is
    exactly what a flapping automation also produces between flaps.

    A run that failed or timed out counts. Both, deliberately: a timeout is a harness stopped at its
    deadline, and the old breaker's `status='failed'` filter made 47 of them invisible.

    `check` names the `[checks.class]` entry whose passing repairs this class of failure, from
    `[breaker] class_checks`. The caller supplies it because this is a module function with no
    instance; the kernel invents nothing, so None is a normal value.
    """
    subject = subject_for(conn, task_id)
    if subject is None:
        return None
    key, stage = subject
    b = Breaker(conn)
    if status == "succeeded":
        b.record_success(key, stage)
        return "cleared"
    if status not in ("failed", "timeout"):
        return None
    # A FAILED PROBE RE-LOCKS; it does not start a new failure. The two are different events with
    # different correct handling, and routing them through one path cost the gate its repair
    # binding: `record_failure` overwrites `check_id` with the value it was given (None), so a
    # check-bound gate became a gate whose repair nothing could detect, the streak was handed a
    # fresh increment instead of keeping the one already spent, and `probe_at` was left set on a
    # row that was no longer probing.
    if b.is_probing(key, stage):
        b.record_probe_failure(key, stage)
        return "re-locked"
    mode, budget = disposition_for("execution", failure_class)
    # `check` is passed IN by the caller, which holds the kernel's config: this is a module function
    # with no instance and no business reading an instance's toml. Passing None is correct for a
    # class no `[breaker] class_checks` entry names, and `record_failure` keeps any binding already
    # on the row.
    return b.record_failure(key, stage, mode, retry_after=budget, check_id=check,
                            note=f"{status}: {failure_class or 'unclassified'}")


def gated_task_ids(conn: sqlite3.Connection) -> list[str]:
    """Ready task ids whose subject is gated, for `claim`'s exclusion list.

    One query, because this runs on every claim: a breaker that costs a per-task round trip is a
    breaker that slows the common path, and L4 of the round that designed it says the common path
    must not pay for the uncommon one.
    """
    return [r[0] for r in conn.execute(
        "SELECT t.id FROM tasks t "
        "JOIN tasks w ON w.id = t.parent_id "
        "JOIN automation_gates g ON g.subject_key = CASE "
        "  WHEN w.requested_by LIKE 'recurring:%' "
        "  THEN 'template:' || substr(w.requested_by, 11) "
        "  ELSE 'work:' || w.id END "
        "WHERE t.status='ready' AND g.state='gated' AND g.stage = t.stage")]

# FILE: holon/execution/lifecycle.py (lines 1,223)

"""The automation lifecycle: autonomy is granted, not assumed.

WHY THIS EXISTS. An automation could be created, armed and left running with nothing recording
whether anyone had ever looked at it. The Chair asked for the opposite: every automation runs in
`testing` until its quality has been reviewed, and full autonomy is a deliberate flip
(`docs/design/2026-11-21-automation-rearchitecture.md` §3.4).

THE RULES THIS MODULE HOLDS, and they are the whole design:

  * four states -- proposed, testing, production, retired -- declared in `vocab` (law 5);
  * testing is REAL work on the REAL cadence. A shadow mode would prove nothing, because "it
    operationalizes itself" is a claim about real runs;
  * **only the Chair may grant production.** The kernel may not, and neither may an employee. This
    is checked here rather than in the CLI, because a CLI check is one edit away from being
    bypassed and a transition function is not;
  * `retired -> production` is refused: a retired automation comes back through testing, so it
    cannot regain autonomy without being looked at again;
  * production may be DEMOTED to testing at any time, because a regression is exactly the case
    where autonomy should be withdrawn rather than defended.

Every change writes its actor, its time and its note, so "who trusted this, and when" is answerable
from the row rather than from a worklog.
"""

from __future__ import annotations

import sqlite3

from holon.core import vocab
from holon.execution import breaker

CHAIR = vocab.CHAIR

# The legal transitions. Anything not listed here is refused, including a "transition" to the state
# the row is already in -- re-stamping a row is how a record of who changed what stops meaning
# anything.
_ALLOWED: dict[str, tuple[str, ...]] = {
    "proposed": ("testing", "retired"),
    "testing": ("production", "retired", "testing"),
    "production": ("testing", "retired"),
    "retired": ("testing",),
}


class LifecycleError(RuntimeError):
    """A state change that would grant autonomy to the wrong actor, or skip a required state."""


def _check_kind(kind: str) -> None:
    if kind not in vocab.AUTOMATION_KINDS:
        raise ValueError(f"{kind!r} is not an automation kind; it must be one of "
                         f"{vocab.AUTOMATION_KINDS}")


def _check_state(state: str) -> None:
    if state not in vocab.AUTOMATION_STATES:
        raise ValueError(f"{state!r} is not an automation state; it must be one of "
                         f"{vocab.AUTOMATION_STATES}")


class Lifecycle:
    """The lifecycle table, read and written through one object.

    Deliberately small: every rule the Chair set is one `if` in `set_state`, in the one place a
    state can change. A second writer would be a second chance to get the flip wrong.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ── reads ────────────────────────────────────────────────────────────────────
    def row(self, kind: str, ref: str) -> sqlite3.Row | None:
        _check_kind(kind)
        return self.conn.execute(
            "SELECT * FROM automation_lifecycle WHERE kind=? AND ref=?", (kind, ref)).fetchone()

    def state_of(self, kind: str, ref: str) -> str | None:
        row = self.row(kind, ref)
        return row["state"] if row else None

    def is_production(self, kind: str, ref: str) -> bool:
        return self.state_of(kind, ref) == "production"

    def by_state(self, state: str) -> list[dict]:
        _check_state(state)
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_lifecycle WHERE state=? ORDER BY kind, ref", (state,))]

    def all(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_lifecycle ORDER BY kind, ref")]

    # ── writes ───────────────────────────────────────────────────────────────────
    def declare(self, kind: str, ref: str, *, actor: str, note: str | None = None) -> str:
        """Record a newly-declared automation. It starts PROPOSED, never testing or production.

        Proposed rather than testing because a declaration is not evidence: until the thing has run,
        nobody knows whether it works. A caller that wants it running moves it to testing explicitly,
        which is the moment a human can see it happen.
        """
        _check_kind(kind)
        if not ref:
            raise ValueError("an automation lifecycle row needs the id it is about")
        if self.row(kind, ref) is not None:
            raise LifecycleError(f"{kind}:{ref} already has a lifecycle row")
        self.conn.execute(
            "INSERT INTO automation_lifecycle (kind, ref, state, since, changed_by, note) "
            "VALUES (?,?,?,?,?,?)",
            (kind, ref, "proposed", _now(), actor, note))
        return "proposed"

    def set_state(self, kind: str, ref: str, state: str, *, actor: str,
                  note: str | None = None, dossier: str | None = None) -> str:
        """Move a row to `state`, or refuse.

        The actor check for the flip lives HERE and not in the CLI: the grant of autonomy is the one
        transition worth protecting, and it must not depend on which command called this.
        """
        _check_kind(kind)
        _check_state(state)
        row = self.row(kind, ref)
        if row is None:
            raise LifecycleError(f"no lifecycle row for {kind}:{ref} -- declare it first")
        current = row["state"]
        if current == state:
            raise LifecycleError(f"{kind}:{ref} is already {state}")
        if state not in _ALLOWED.get(current, ()):
            raise LifecycleError(
                f"{current} -> {state} is not a legal transition for {kind}:{ref}; "
                f"from {current} a row may go to {', '.join(_ALLOWED.get(current, ())) or 'nowhere'}")
        # THE FLIP. Only the Chair grants autonomy. `kernel` is not the Chair: the heartbeat runs
        # unattended, and a mechanism that can grant autonomy to itself on a timer is not a
        # mechanism with an owner.
        if (current, state) == vocab.LIFECYCLE_FLIP and actor != CHAIR:
            raise LifecycleError(
                f"only the Chair may move {kind}:{ref} from testing to production (tried as {actor!r})")
        # THE FLIP NEEDS THE EVIDENCE. R4 gives the Chair the grant; R5 exists to produce what the
        # grant should rest on. `set_dossier` has said so in its docstring since it was written --
        # "a Chair flipping to production with no dossier attached is a decision taken without the
        # evidence R5 exists to produce" -- and nothing enforced it. It was prose.
        #
        # Narrow on purpose: only `testing -> production`. Retiring, returning to testing and
        # declaring all remain open without one, because none of them grant autonomy and a rule
        # that blocked them would be an obstacle rather than a guard. A BLANK string does not
        # count -- `dossier=""` is the absence of evidence wearing evidence's clothes.
        if (current, state) == vocab.LIFECYCLE_FLIP:
            attached = (dossier or "").strip() or (row["dossier"] or "").strip()
            if not attached:
                raise LifecycleError(
                    f"{kind}:{ref} may not move from testing to production without a quality "
                    f"dossier: R5 exists to produce the evidence this grant rests on. Attach one "
                    f"with `holon lifecycle dossier {ref}` or pass dossier=<path>")
        # A BLANK `dossier` IS NOT AN INSTRUCTION TO ERASE THE POINTER. The guard above accepts a
        # stored path when the argument is blank -- right -- and then `COALESCE(?, dossier)` wrote
        # that blank over it, because SQLite returns the empty string rather than NULL. Promoting an
        # automation with `dossier=""` therefore produced a `production` row with no dossier, which
        # is the exact state the rule exists to prevent, reached through the command whose purpose
        # is to attach the evidence. Found by the round-26 review; the fix is to pass NULL when the
        # caller named nothing, so COALESCE keeps the stored value.
        self.conn.execute(
            "UPDATE automation_lifecycle SET state=?, since=?, changed_by=?, note=COALESCE(?, note), "
            "dossier=COALESCE(?, dossier) WHERE kind=? AND ref=?",
            (state, _now(), actor, note, (dossier or None), kind, ref))
        return state

    def set_dossier(self, kind: str, ref: str, path: str) -> None:
        """Attach the quality dossier's location, without changing state.

        Separated from `set_state` because a dossier is evidence, and evidence arriving is not a
        state change. A Chair flipping to production with no dossier attached is a decision taken
        without the evidence R5 exists to produce.
        """
        cur = self.conn.execute(
            "UPDATE automation_lifecycle SET dossier=? WHERE kind=? AND ref=?", (path, kind, ref))
        if cur.rowcount == 0:
            raise LifecycleError(f"no lifecycle row for {kind}:{ref}")


def subject_key_for(conn, kind: str, ref: str) -> str:
    """The breaker/dossier subject key for a lifecycle row.

    ONE AUTOMATION, THREE IDENTITY SPACES. `automation_lifecycle` keys an operation by its SCHEDULE
    id (`sch_…`), because that is what an operator enables and disables. The breaker and the dossier
    key it by its TEMPLATE task id (`template:tsk_…`), because that is what is stable across
    firings. Adopted units are named by their unit, not by a row id. Left unjoined, a dossier asked
    for by schedule id reported zero runs for a live operation -- which reads as "this automation has
    never done anything" rather than as "I asked with the wrong id".

    This is the one place the three are translated, so no caller has to know which it holds.
    """
    if kind not in vocab.AUTOMATION_KINDS:
        raise ValueError(f"{kind!r} is not an automation kind; it must be one of "
                         f"{vocab.AUTOMATION_KINDS}")
    if kind == "operation":
        row = conn.execute("SELECT template_id FROM schedules WHERE id=?", (ref,)).fetchone()
        template = row["template_id"] if row else None
        if not template:
            raise ValueError(
                f"operation {ref!r} has no template: a recurring schedule without one has no stable "
                f"identity to key a gate or a dossier by")
        return breaker.subject_key("template", template)
    if kind == "wake":
        return breaker.subject_key("schedule", ref)
    # adopted: the unit name is the identity, because the row id is the kernel's bookkeeping.
    #
    # AN UNKNOWN ID RAISES, AS IT DOES FOR AN OPERATION. This read `row["unit"] if row else ref`, so
    # an id with no row returned `adopted:<the id>` -- a subject key naming an automation that does
    # not exist. Every consumer then described nothing and reported it as a live automation: the
    # dossier's measured writes said zero, the breaker gated a subject nobody runs, the window
    # counted a schedule that is not there. Found by the round-26 review and confirmed against the
    # live estate, where `adopted:auto_nope` came back without a word while `operation:sch_nope`
    # raised. A wrong id must not look like a right one.
    row = conn.execute("SELECT unit FROM adopted_automations WHERE id=?", (ref,)).fetchone()
    if row is None:
        raise ValueError(
            f"adopted automation {ref!r} is not in the registry: there is no row to name a subject "
            f"key by, and a key built from the id alone would name nothing")
    return breaker.subject_key("adopted", row["unit"])


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

# SECTION E-LEDGER

# FILE: research/audits/context-pack-2026-11-22-round-32/LEDGER-NEW.md (lines 1,11)

# The five rounds since the last review

| Round 27, 2026-11-22 (the external review: a second failure UNLOCKED a gate) | Round 26 built the context pack and round 27 sent it: Hydrogen at xhigh returned 21,296 characters over the four new mechanisms. Its highest-severity finding was `[confirmed]` and reproduced against the tree immediately: `record_failure` computed `gated = n >= limit` with no regard for whether the subject was ALREADY gated, so with two runs of one subject in flight -- which `unlimited` makes likely, since it drops the per-department concurrency ceiling -- the first closing `operational` (limit 1, gates) and the second closing `agent` (retry_after 3, limit 4) wrote `state='retrying'` OVER the gate. A second failure unlocked it. Two further defects in the same method: the MODE was overwritten too, so a broken dependency was relabelled "the body kept dying", and a caller naming no `check_id` erased the binding that said what repairs the subject -- the same class of bug round 15 fixed for probes | `test_a_larger_budget_failure_does_not_unlock_a_gate`, `test_the_mode_is_not_downgraded_by_a_larger_budget`, `test_the_check_binding_survives_a_second_failure`, `test_a_still_open_subject_counts_both_failures` (`tests.test_breaker.py`) |
| Round 27, 2026-11-22 (the stale-probe reverter compared `'T'` against `' '`) | The reviewer's falsifier, reproduced: `probe_at` is written by `_now()` as `YYYY-MM-DDTHH:MM:SS.ffffffZ`, and `revert_stale_probes` built its cutoff with SQLite's `datetime('now', ?)` as `YYYY-MM-DD HH:MM:SS`. The two differ at index 10 -- 'T' (0x54) against ' ' (0x20) -- so whenever both fall on the same UTC date the comparison asks `'T' < ' '`, which is always False. A probe opened at 00:01Z would not revert until the NEXT UTC day: 24 hours, not the fifteen minutes the method promises, and in the meantime the subject is un-excluded from `gated_task_ids`. Round 9 fixed this exact class of bug in `window.py`; round 15 reintroduced it here. The same method also wrote `gated_at=datetime('now')` -- a space-separated timestamp into a column `_now()` fills with `T…Z`, corrupting `ORDER BY gated_at`. My first test missed all of it because it used `probe_at='2020-01-01T00:00:00Z'`: a timestamp so old the year decides and the format never matters | `test_a_same_day_stale_probe_reverts`, `test_the_reverted_row_carries_an_iso_timestamp`, `test_a_fresh_probe_is_still_left_alone` (`tests.test_breaker.py`) |
| Round 27, 2026-11-22 (my own round-16 rule, defeated by `dossier=""`) | The reviewer found the defect in a rule I wrote in round 16 and tested myself. The flip required a dossier and checked `attached = (dossier or "").strip() or (row["dossier"] or "").strip()` -- correct as a presence test. But the UPDATE below wrote `dossier=COALESCE(?, dossier)`, and SQLite's COALESCE returns the empty string, not NULL, so promoting with `dossier=""` PASSED the guard using the stored path and then BLANKED the column. The result was an automation in `production` with no dossier pointer -- the exact state the rule exists to prevent, reached through the very command whose purpose is to attach the evidence. Fixed by passing NULL when the caller named nothing, so COALESCE keeps the stored value | `test_promoting_with_a_blank_dossier_keeps_the_stored_one`, `test_a_real_dossier_replaces_the_old_one`, `test_the_flip_still_refuses_with_no_dossier_at_all` (`tests/test_lifecycle.py`) |
| Round 27, 2026-11-22 (external findings deferred, with the reason) | Four of the reviewer's findings were confirmed by READING and deferred rather than fixed, each with its falsifier recorded so the next round closes it. (a) `check_id` is still written by no kernel caller for run failures, so an operational gate created by a run failure can never auto-re-arm -- only `_guard_triggers` writes it, and only for works that have a guard. (b) `subject_key_for('adopted', missing_id)` returns `adopted:missing_id` where an unresolvable OPERATION raises: the adopted path fails silently. (c) `proposed` automations still fire -- `_retired_automations` reads only `retired`, so a declared-but-untested automation runs. (d) A gated multi-stage template still instantiates new firings: `gated_task_ids` keys on `t.stage`, so a gate on `execute` runs `plan` on every firing. (a) and (c) are the ones worth closing first -- they are the objective's own wording rather than a robustness nicety | `test_a_same_day_stale_probe_reverts`, `test_the_reverted_row_carries_an_iso_timestamp` (`tests.test_breaker.py`; the nearest guards on the reverter that was fixed in the row above) |
| Round 28, 2026-11-22 (a `proposed` automation ran from its first tick) | Closing finding (c) of the round-26 external review, confirmed against the tree: `_retired_automations()` is the tick's only "do not fire" list and it read `state='retired'` alone, while `Lifecycle.declare()` starts every automation at `proposed` -- the state that means declared and NEVER RUN. So a newly declared automation fired on its first tick, which is the one thing the first state exists to prevent. All 125 live rows are `testing`, so nothing was misfiring *yet*; the defect was in the path every NEW automation takes. The set now holds both non-running states, and the tick's report names which one stopped the schedule rather than labelling both `retired`. My first version of the test asserted on `tick()` and passed VACUOUSLY -- the fixture's schedule had no `template_id`, so it failed to fire for an unrelated reason and never exercised the list; it now asserts the mechanism (`_retired_automations()` contains the id) and separately that the tick's own report names the state | `test_a_proposed_automation_does_not_fire`, `test_moving_to_testing_lets_it_fire`, `test_the_set_still_holds_retired` (`tests.test_lifecycle_behaviour.py`) |
| Round 29, 2026-11-22 (no gate from a run failure could ever auto-re-arm) | Closing finding (a) of the round-26 review. `enter_probing` refuses a row with a blank `check_id` and `record_run_outcome` passed none, so every operational gate a run failure created — `permission`, `missing_dependency`, `invalid_configuration`, `tools_refused`, `command_error` — could only be cleared by `holon lifecycle release`. That made R3's central claim ("a gate opens when a repair is VERIFIED, never because time passed") unreachable for exactly the classes that actually gate. `[breaker] class_checks.<failure_class>` now names the `[checks.class]` entry whose passing repairs that class, `Work._record_automation_outcome` looks it up through `KernelRules` and passes it to `record_run_outcome`, and `record_failure` writes it. DELIBERATELY NOT INVENTED: a name must resolve to a check that exists, because the heartbeat runs it and a name nothing runs would leave the gate un-re-armable again; an unset class binds nothing and keeps the Chair's release. The test drove the real path (`add_script_work` → approve → claim → `_close_run`) rather than pre-setting `runs.failure_class`, because `_close_run` RECOMPUTES the class from the log and would have overwritten a hand-set one | `test_a_configured_class_names_its_check`, `test_a_run_failure_binds_the_configured_check`, `test_an_unconfigured_failure_still_binds_nothing`, `test_a_check_the_config_does_not_have_is_refused` (`tests.test_breaker.py`) |
| Round 30, 2026-11-22 (an unknown adopted id named an automation that does not exist) | Closing finding (b) of the round-26 review, confirmed against the live estate. `subject_key_for` raised for an operation whose schedule has no template, and for a kind that is not an automation kind, but for `adopted` it read `row["unit"] if row else ref` -- so an id with no row returned `adopted:<the id>`. Measured live: `subject_key_for(conn,'operation','sch_nope')` raises, `subject_key_for(conn,'adopted','auto_nope')` returned `adopted:auto_nope` without a word. Every consumer then described nothing and reported it as a live automation: the dossier's measured writes said zero runs, the breaker gated a subject nobody runs, the window counted a schedule that is not there. An id that resolves to no row is now an error on the adopted path exactly as it is on the operation path; `adopted:<unit>` remains the identity for a REAL row, because the unit is what does not change when the kernel re-adopts it. Both production callers are safe: the CLI reaches the call only when `_find_lifecycle` found a row, and the service path holds a schedule row it just read | `test_a_missing_adopted_row_raises`, `test_a_real_adopted_row_still_keys_by_its_unit`, `test_a_missing_operation_still_raises`, `test_an_unknown_kind_still_raises` (`tests.test_lifecycle.py`) |
| Round 31, 2026-11-22 (a gated template kept firing its schedule) | Closing finding (d) of the round-26 review, and larger than reported. `schedule_gated` asked `breaker.is_gated("schedule:<id>", "execute")`, but a gate a RUN FAILURE creates is keyed `template:<template_id>` -- that is what `subject_for` produces for a recurring work -- so the two never met: the breaker said stop, the schedule kept instantiating a new WORK every interval, and the gate's own note went unread. A second defect sat in the same method: a dispatch CRASH is recorded at stage `dispatch`, a BOUNDARY rather than a task stage, so `is_gated(..., "execute")` could never match the schedule key either -- the same failure round 11 closed for work gates, arriving through a different door. `is_gated_at_any_stage(subject)` now answers the question the tick actually has, and `schedule_gated` consults both keys: the schedule's own and its template's. Narrow on purpose -- one broken operation must not stop its neighbours -- and a released gate whose probe is in flight is not gated, because the rule is `state='gated'` | `test_a_gated_template_stops_its_schedule`, `test_an_ungated_template_leaves_its_schedule_running`, `test_a_schedule_gate_still_stops_it`, `test_a_different_templates_gate_does_not_stop_this_schedule`, `test_a_dispatch_gate_is_found`, `test_an_execution_gate_is_found`, `test_a_released_gate_is_not_gated` (`tests.test_breaker.py`, `tests.test_lifecycle_behaviour.py`) |
| Round 32, 2026-11-22 (what `testing` actually buys, measured) | The round-26 review asked whether the flip to `production` is meaningful or cosmetic. Measured: exactly ONE line in the kernel changes behaviour on `automation_lifecycle.state` -- `_sample_verification`'s `== "testing"` rule -- and the live policy sets `verify_sample_rate = 0.2` with `trusted_after = 10`, so the rule genuinely bites: a `testing` automation is verified on 100% of its results, a `production` one on 20% after ten trusted results in the class. That is a real difference and it is the ONLY one. Recorded because the answer bounds what the flip may claim: it buys verification coverage, not permissions, not budget, not scheduling. An earlier reading of the live toml suggested `verify_sample_rate` was absent and therefore off; that was wrong -- an absent key falls back to the autonomy default of 0.2, which is the opposite of off. Verified by reading the EFFECTIVE policy through `org.policy()` rather than the file | `test_a_testing_automation_is_never_sampled_out`, `test_a_production_automation_can_be_sampled` (`tests.test_lifecycle_behaviour.py`) |
