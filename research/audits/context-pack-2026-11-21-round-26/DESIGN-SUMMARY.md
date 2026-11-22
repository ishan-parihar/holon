<!-- intermediate round detail removed; docs/REGRESSION.md carries those rows -->
# The automation re-architecture — status: in-progress (2026-11-21)

**Status:** in-progress · **Owner:** kernel · **Evidence:** the 2026-11-21 context-pack round and its
census · **Supersedes:** nothing; it amends `2026-11-15-the-unified-automations-infrastructure.md`.

## 1. What this is

The Chair asked for the automation estate to *operationalize itself without regressions*: every
automation created through a process that validates production rigour, able to execute in
`testing` or `production`, with the flip to full autonomy a Chair-only status change. Ceilings come
off; the breaker stays and becomes *class-aware*. Every refusal must be explainable.

The round that settled the design is
`research/audits/context-pack-2026-11-21-automation-rearchitecture/` (Hydrogen venue, 34,660 B pack,
25,378 B reply, every finding verified in its `VERIFICATION.md`).

## 2. The measured problem

Read-only census at `2026-11-21T00:31:42Z`, repo `3c84da4`, live instance database:

| measure | value |
|---|---|
| dispatches, all time | 17,600 — **17,205 refused**, 389 dispatched, 6 crashed |
| runs | 1,074 — **711 failed**, 316 succeeded, **47 timeout** |
| failed runs with no usable class | **568 of 711** (351 NULL, 217 `unknown`) |
| schedules | 88 — 50 enabled; `failure_streak = 0` on all 88 |
| adopted automations | 37 — `health` NULL on all 37; 5 installed timers unregistered |

Three defects sit beneath the taxonomy and cause most of the damage:

1. **The breaker cannot engage on recurring work.** `_fire_recurring` creates a **new work** (new
   `parent_id`) on every firing once the prior is terminal, while `backed_off()` groups by
   `(parent_id, stage)`. Measured: one template has **286 works, 151 failed**, and its schedule reads
   `failure_streak=0`. The breaker has never once engaged on the estate's worst offender.
2. **The breaker is blind to timeouts.** It filters `status='failed'`; 47 timeout runs never reach it.
3. **`failure_streak` never sees a run failure.** `record_outcome` is called with a *schedule firing*
   outcome only, so 711 failed runs and 47 timeouts produced `failure_streak=0` everywhere.

And one design error of the proposer's, caught by the round: a gate released by "the next firing
producing fresh work" self-clears every cadence, because every tick instantiates fresh work.

## 3. The settled design

### 3.1 Key on phase boundary; use class as mechanism metadata

Four boundaries, each 100% populated because it is decided by *which step the kernel just ran*:

| boundary | decided by | disposition |
|---|---|---|
| `dispatch` | `spawn_failed`, or a crash before the claim | `gate_for_repair` |
| `execution` | `runs.status ∈ {failed, timeout}` | retry budget from `FAILURE_CLASSES` |
| `contract_rubric` | schema/contract or judge rejection | `retry_then_gate`, then efficacy |
| `verification_efficacy` | verification, grade floor, twice-run probe | `gate_for_rework` |

`FAILURE_CLASSES` stops being the breaker's bucket key. It selects the **retry budget inside
`execution`** and feeds the dossier's by-class breakdown:

| classes | budget | disposition |
|---|---|---|
| `permission`, `missing_dependency`, `invalid_configuration`, `tools_refused` | **0** | `gate_for_repair` |
| `route_timeout`, `deadline`, `no_output` | 3 | `retry_then_gate` |
| NULL, `unknown` | **1** | retry once, then `blocked_unknown` |

The Chair's four labels (agent, operational, efficacy, rubric) remain the **reporting** vocabulary
for incidents and the dossier. `unknown` stops being a mode.

### 3.2 The breaker key is `(subject_key, stage)`

- `("template", template_id)` for recurring work — **this is the fix for §2.1**
- `("work", work_id)` for one-off work
- `("dispatch_target", employee_id | schedule_id)` for pre-claim failures, which have no work to key on

Not `(…, mode)`: alternating failures (`no_output → unknown → NULL`) would sit at 1 forever and never
trip the threshold.

### 3.3 Half-open circuit breaker, not a clock

`gated → probing → clear | gated`

- an **operational** gate records `(failure_class, check_id, gated_at)` and enters `probing` only when
  its bound check passes *after* `gated_at`, or on operator release;
- an **efficacy** gate enters `probing` only on a human replan or operator release;
- an exhausted **agent** or `blocked_unknown` gate releases only by operator action or a registered
  route-health recovery;
- `probing` allows **exactly one** run; success clears and resets the streak, failure re-locks
  **without refunding** the retry budget.

### 3.4 The lifecycle

Four states — `proposed`, `testing`, `production`, `retired` — over **all three** classes
(operations, wake schedules, adopted units). Testing runs on the **real** cadence against **real**
work. Only the Chair flips `testing → production`. **Testing is the migration default.**

### 3.5 The dossier

One generated artefact per automation: declaration; run history with failures by class; checks and
latest verdicts; **what it actually wrote, measured**; rubric/judge verdicts; tokens and cost per
run; and a **twice-run regression probe** against a fixed input.

### 3.6 Ceilings

`[budget]` ceilings ship **0 = unlimited**, keys and code retained. Backoff is the only brake, which
is why §3.1–3.3 have to be right first.

## 4. Order of work, and where it stands

1. **The breaker** — DONE. `holon/execution/breaker.py` + migration 0037, keyed on
   `(subject_key, stage)`, timeouts included, half-open probe. Wired into `_close_run` and the claim
   path; `[healing] breaker_enabled` is **false** by default because the heartbeat imports the
   working tree.
2. **`failure_streak` gets its real meaning** — DONE. Written from `_close_run` for the schedule that
   owns a recurring work; reset only on success.
3. **Ready-task refusal spin** — DONE, by construction: a gated subject is excluded from the claim,
   so no child is spawned to be refused. (The old behaviour spawned a process whose only outcome was
   a `refused` row: 17,205 of 17,600 dispatches.)
4. **The lifecycle** — DONE. `holon/execution/lifecycle.py` + migration 0038 + `holon lifecycle
   {list,show,promote,retire,testing}`. Backfill verified against a copy of the live database:
   **62 operations, 26 wake schedules and 37 adopted units all enter `testing`; 0 enter production**.
   A retired automation does not fire.
5. **The dossier** — DONE. `holon/execution/dossier.py` + `holon lifecycle dossier <ref> [--probe CMD]`.
   `measured_writes` counts `outputs` rows and reports `tokens.known` honestly (measured live: 6 of
   1,074 runs carry a usage block, so a declared-cost dossier would have reported the cost of half a
   percent of the estate). `regression_probe` runs the command twice and compares digests, reporting
   exit codes rather than swallowing them.
6. **Ceilings disarmed** — DONE. `[budget] unlimited` (default `false`) is one switch that disarms
   every ceiling at once: `over_budget()` returns nothing, the per-tick spawn cap reads as 0, and
   every declared value is left in place so re-arming one ceiling is still a value edit. The live
   instance's own numbers (`max_running_per_dept = 2`, `max_results_per_dept_per_day = 12`,
   `max_runs_per_dept_per_day = 40`, plus a `[budget.dept.oss-growth]` override) live in the
   operator's `holon.toml` and are **not touched by this change** — flipping `unlimited` is the
   Chair's act, and this builds the switch, not the decision.

## 4d. The integration test, and the defect no unit test could see

All five items were individually green and **never run together**. Driving a real instance with the
breaker and the disarm both on found the defect immediately:

    automation                 lifecycle   runs  failed  gate
    fails-deterministically    testing     1     1      gated/efficacy  {command_error: 1}
    fails-with-permission      testing     1     1      gated/efficacy  {command_error: 1}
    works                      testing     1     0      -
    backed_off: [tsk_…P0BTXSB…, tsk_…R3PVM2H…]      <- the two retry stages, correctly excluded
    over_budget: [] | unlimited: True | spawn cap: 0

The five mechanisms cooperated exactly as designed. But then the question the demo could not answer:
**how does anything ever get un-gated?** There was no command, and `enter_probing` required a
`check_id` that no caller supplies — so a deterministic script failure was a **permanent silent
gate**. That is the precise inverse of goal 5 ("every refusal explained rather than silent") and of
the success condition.

Fixed with two surfaces and their guards: `holon lifecycle gates` (every gated automation with its
mode, its streak and **the reason**, plus what re-arms it) and `holon lifecycle release` (Chair only,
one probe run, re-lock on failure). Verified end to end: gated with a reason → listed → released →
`state='probing'`, `probe_at` set, `note` carrying `released by chair`.

Two more guards came out of the battery: `enter_probing` had no test for a subject that was never
gated (removing its `is_gated` check turned nothing red), and the tick's spawn bound needed a
source-level guard because a tested helper the tick ignores is dead code.

## 4c. A guard that proved nothing, and the defect it hid

My first battery reported 1 catch out of 4. Two of the three survivors were vacuous tests: I
asserted "with the flag on, over_budget() is empty" without putting a body in flight, so the
assertion passed whether the flag was honoured or ignored. A third exposed a genuine defect — I had
added `script_spawn_cap()` and tested it, but `_tick_locked` still recomputed the bound inline, so
the helper was **dead code** and the tick never consulted it.

The fix was a source-level guard (`test_the_tick_uses_the_shared_reader`) plus a control test
(`test_the_spawn_cap_is_live_without_the_switch`), and the tick now asks the reader. This is why the
battery is run before a feature is called done: a mutation that survives is a behaviour nothing
asserts, and it is indistinguishable from a working one until you try to break it.

## 4b. What the first real dossier found

Pointed at the estate's worst offender (`recurring:tsk_01M7BV8…`, the template with 286 works), the
dossier reports: **106 runs, all 106 failed** — 96 `unknown`, 10 `permission` — with 151 outputs
written across 106 execute and 45 plan stages. Its command runs cleanly twice and produces identical
output.

So the failure is not in the command. It is in the harness around it, and **96 of the 106 failures
carry no class at all**. This is the same defect the round's reviewer ranked highest, now measured on
the single worst job in the estate: the classification substrate has a hole in it, and until that
hole is closed no breaker can dispose of these failures correctly.

## 4a. A defect found while building this

My own smoke test found that a script work whose command was `exit 7` classified as **`unknown`**:
every class in `FAILURE_CLASSES` models an LLM harness, and the lane with no harness had none. An
unknown failure earns an agent's retry budget, so a deterministic failure was retried as if it were a
flaky route. There is now a `command_error` class, whose disposition is **efficacy** — no retry,
because the second attempt is the same command failing the same way.

## 5. What would falsify this

- If gating at `(template, stage)` blocks a healthy item because a *different* item failed (a
  recurring automation processing heterogeneous inputs), the efficacy/agent streaks must key on
  `(work, stage)` with a cross-work threshold.
- If fewer than half of real operational faults map to an automated `check_id`, manual gate release
  becomes toil and the gate needs a default check per class.
- If a probe passes on a flaky fault and the next real run fails, probing must require two
  consecutive successes.
## 4e. Round 7: the consultation, and a restoration

Two things happened in round 7, one a defect and one a warning sign.

**The consultation.** Round 6's reviewer ranked first that the legacy `backed_off()` would keep
starving work alongside the breaker. Reading the wiring confirmed a stronger version of that
finding: `gated_task_ids()` was written to turn a gate into a claim-path exclusion **and had no
caller**. A gate the operator could list and the runtime ignored is worse than no gate, because the
operator believes the work is stopped. Two integration tests had passed over it — one asserted on
`backed_off()`'s own output, which the legacy ladder produced for an unrelated reason; the other built
a one-off work that reached `max_attempts` before any retry stage existed, so the exclusion list was
empty either way. Both now prove the property that matters: a recurring operation's **second firing**
is a new work with a new id, and only a `template:` gate can exclude it.

Asserted directly, on a real instance with the breaker on and the ceilings disarmed:

    after firing 1  gates = [('template:tsk_…', 'gated', 1)]
    ready stage 2   tsk_…   <- a different work
    gated_task_ids  ['tsk_…']
    backed_off      ['tsk_…']
    claim 2         REFUSED

That is the exact defect the breaker was built to fix: before, firing 2 ran because its work id was
new and the counter reset. Measured live, one template had 286 works and 151 failures and was never
once backed off.

**The restoration.** While restoring the union, it emerged that a peer commit (`ec847ad`, which says
so explicitly: *"a probe that checked out individual paths from an earlier commit reverted these…"*)
had restored their own work **by path**, and the same checkout reverted every edit of mine to tracked
files. `vocab.py` lost all six new enumerations; `service.py` lost the config keys, the `unlimited` /
`script_spawn_cap` / `_retired_automations` helpers, the breaker injection, the claim-path union and
the bounded script sweep; `work.py` lost `_close_run`'s hook and the `command_error` class; `cli.py`
lost all eight `lifecycle` commands. The new modules and tests survived because they were untracked.

Everything was restored and re-verified (313 tests, lint 0 errors), but the standing lesson is the one
AGENTS.md already states: the heartbeat imports the working tree, so an uncommitted edit is live, and a
peer's edit is a force that removes it. Six rounds of work existed nowhere but this tree.


Round 6's reviewer ranked a finding I did not adopt at the time: the lifecycle keys an operation by
its schedule id, the breaker and the dossier by its template task id, and adopted units by neither.
Round 8 closed it, because it is the difference between a dossier that reports an automation and one
that reports nothing.

    lifecycle ref : sch_01M4V0VTYFQY6JKR7136JJPZ1N
    resolved key  : template:tsk_01M4V0VK82KB0V19GQTZ8JM7KB
    runs          : 2  {'succeeded': 2}
    writes        : 5 across {'execute': 2, 'plan': 2, 'verify': 1}
    tokens known  : False  coverage = 0.0

    --- and the same query with the raw schedule id, before the fix:
    runs = 0   writes = 0

That is the whole finding in four lines: a live operation that had run twice and written five
artefacts reported as having done nothing, because the id the operator holds and the id the dossier
needs were different strings with no translation between them. `lifecycle.subject_key_for()` is now
that translation, in one place, and `adopted` became a breaker subject kind so that R7's third
population can be keyed at all.


The window reading said 25 of 34 failures in 24 hours were `unknown`. The whole-estate figure was
worse: 615 failed runs with no usable class. Reading the logs by hand answered it in one line --
`driver timed out after 3600s` -- and `_DEADLINE` already matched that text. The evidence was there
and the mechanism could not reach it.

`classify_failures` selected `failure_class IS NULL`. `_close_run` stores the **string** `'unknown'`
when the classifier finds nothing, and `'unknown' IS NOT NULL`. So the sweep filled in the 362 runs
that predated the rule and stepped over all 253 it had already looked at -- permanently. A class is
written once, at close, and there was no path back.

Widened to `failure_class IS NULL OR failure_class = 'unknown'`, and dry-run against the real logs on
a copy of the live database:

    class                     before   after   moved
    permission                    69     343    +274
    unknown                      253     257      +4
    no_output                     74      78      +4
    route_timeout                  0      40     +40
    missing_dependency             0      23     +23
    tools_refused                  0      11     +11
    deadline                       0       4      +4
    invalid_configuration          0       2      +2
    (null)                       362       0    -362

Unclassified failures: **615 -> 257**. The row that matters for the breaker is the first: 274 more
failures become `permission` -> **operational**, the disposition that says *stop retrying and repair
the grant* rather than spending an agent's retries on a refusal. Under the old class-blind ladder all
274 were indistinguishable from a flaky route.

A REAL class is still never overwritten. A class written at close time came from a log that existed
then; `gc` collects run directories, so re-reading one later could only downgrade a known answer to a
guess. Only NULL and `'unknown'` are revisited, and a sweep that finds nothing leaves the row as it
was rather than inventing a class.

The sweep has NOT been run on the live instance: it is a write to the Chair's estate, and the dry run
above is the evidence for what it would do.


Round 6's reviewer said no caller constructed a `schedule:` subject or passed `"dispatch"` to
`disposition_for`. I recorded that as "not adopted" because it read as a completeness question
rather than a live defect. It was a live defect, and the estate had been showing it for weeks.

Four wake schedules, each:

    dispatches=807  refused=807  failure_streak=0  gate=none

A wake dispatch never claims work, so there is no `runs` row, no stage task, and nothing for
`subject_for()` to join. Its only stable name is its schedule -- and nothing ever built that key
outside the lifecycle resolver. So the largest refusal population in the estate was invisible to the
breaker, to `failure_streak` (which is about runs), and to the incident machinery (already 147 deep).

The fix is one hook in `record_dispatch` -- the single function every outcome passes through, so a
refusal raised in `_dispatch` and one raised in the wake backoff arm both reach it:

    dispatch 1: dispatched=False why=no claimable work
    dispatch 2: dispatched=False why=no claimable work
    dispatch 3: dispatched=False why=no claimable work

    gate: schedule:sch_w | state=gated | mode=operational | streak=3
    note: refused: no claimable work
    operator sees via gated_subjects: ['schedule:sch_w']

`operational`, budget 0: the first refusal gates, because the second dispatch is the same dispatch
meeting the same refusal. `failure_streak` stays 0 throughout, and correctly -- that column counts
run failures, and there are no runs. The gate is the mechanism that carries this now.

A note on how the dead arm survived a green suite: every test called `Breaker.record_failure`
directly. That proves the breaker works and says nothing about whether the dispatch path reaches it.
The guard that closed it drives `record_dispatch` -- the real seam -- and a source-level check names
the method, because the two callers of a refusal are different functions and a hook in either one
alone would miss the other.


Round 11 wired the dispatch boundary to gate a schedule on a refused dispatch, and the tests were
green. Before enabling it on the live estate I measured what it would actually do — and it was wrong.

`_refusal_reason` builds its text FROM the existing ladders: `over_budget()` for the daily ceilings,
`backed_off()` for the backoff. So every live refusal was already owned by another mechanism:

    24 schedules, 808 refusals each, every one naming
      "backing off after repeated failures"   (493)
      "used its daily attempt ceiling (40 of 40)" (480)
      "the only work it could claim is backing off" (468)

Not one of those schedules is broken. The work they would claim is. And a gate stops a schedule
waking at all — the wrong answer to "its department spent today's allowance", and indistinguishable
from a real fault once it is in the list.

So the hook now gates only a **crash**. A crash is an event with no reason text to explain it, and a
schedule whose dispatches keep dying is exactly what a gate is for. Even there, one retry rather than
zero: the estate has 6 crashes all-time on 3 schedules, each a single one-off on one day, and budget 0
would have gated all three permanently on a nine-day-old event with nothing to clear them (a gate must
not open on a clock).

    crashed dispatches (all time): 6 on 3 schedules  -> 1 each -> NO gate
    refused dispatches: 17,486 on 24 schedules      -> NOT gated, by design

    net new gates on enable: 0        (the naive rule would have opened 24)

Refusals are still counted and still explained — `dispatches.why` and `holon window` are untouched.
They are simply not a gate. The dispatch boundary now has a caller, and the caller is careful about
what it gates.

Two lessons worth keeping. First, a green suite says the mechanism works; it does not say the
mechanism should be turned on — that takes the blast radius measured against real data. Second, the
round-11 ledger row named a test I renamed in round 12, and `ref.guard` caught it on the next lint.
That is the ledger doing the job it exists for.


The window reading put human interventions at 6 (incidents). The board itself said 147. Measuring the
board properly said 294 -- and 294 was really **146**.

    open incidents: 294
    distinct causes after normalising: 146
    duplicates: 148

Every title appears twice: once as a work with no stage, once as a stage task (`stage='plan'`,
status `ready`) carrying the department prefix. `incident_key` already strips that prefix and its
docstring records that the same doubling once reached **415x2 and 406x2** on this instance. The fix
normalised the key and left the query looking at `WHERE stage IS NULL` -- half the estate -- so the
normalisation had nothing to compare against.

`_resolve_failure_incidents` carried the same filter, which is the quieter half of the defect: a copy
the dedupe cannot see is a copy the resolver cannot close, so an incident could sit open after its
cause recovered. That is how a queue becomes a standing board.

Both now scan every live incident row. The resolver also matches the prefixed title shape
(`'%runs keep%'`, not `'Incident: runs keep%'`), because a stage copy carries `plan: Incident: ...`.

Three mutations verified: restoring either `stage IS NULL` filter, and dropping the status filter so a
`done` copy would block a genuine new incident.

A note on my own process here. My first dry run of the resolver reported "87 of 89 would close" --
which was wrong, and I nearly built a fix for a non-problem. The error was mine: I treated a job whose
status is `failed` as "recovered", when `failed` means it gave up and the path is still broken. The
resolver was right and its 89 open incidents are genuinely failing. The real defect was elsewhere on
the board, and finding it meant reading the titles rather than trusting the count.


Rounds 7 and 11 fixed gates that were recorded and never consulted. Round 14 found the same shape
twice more, and both times the question was the same: not "does the mechanism work" but **who reads
what it writes**.

    schedule:<id> gates   recorded by round 11, read by nothing
                          gated_task_ids joins tasks and can only yield template:/work:,
                          so no task ever maps to a schedule gate.
    _retired_automations() defined, called from nowhere
                          `retired` was a state with a behaviour nothing performed: retiring an
                          automation changed a row and nothing else.

Both now have a reader, and the reader is the loop that could honour them:

    tick 1 (healthy)      [{'schedule': 'sch_a', 'error': 'no task None'}]   <- it ran
    tick 2 (gated)        [{'schedule': 'sch_a', 'gated': True}]             <- it did not
    lifecycle gates       [('schedule:sch_a', 'gated')]
    after Chair release   [{'schedule': 'sch_a', ...}]                       <- it ran again

This is the third round in a row whose finding was a reader looking at the wrong population:
round 12 the sweep excluded `'unknown'`, round 13 the incident dedupe filtered `stage IS NULL`, round
14 two mechanisms wrote state no loop read. The pattern is consistent enough to state as a property of
this codebase: **its writers are careful and its readers are narrow.** A review pass over "who calls
this" would find more.

Two process notes. First, two of my three mutations initially survived because the source-level
guards matched a word that also appeared in an explanatory comment -- a guard that greps prose
survives the mutation it should catch. They now match the CALL (`self.schedule_gated(`). Second, the
behavioural replacement for the retired guard needed `next_run_at` in the past: `take_due` never
returns a schedule that is not due, so the tick never saw it and the test failed for a reason that
had nothing to do with the behaviour under test.


Round 14 ended by naming the pattern -- careful writers, narrow readers -- and predicting a sweep
would find more. It did, on the first pass.

    probe_at    written on release, cleared on resolution, READ BY NOTHING

The consequence is the round-6 review's Sequence 1, which I had noted and not closed:

    release() -> state='probing'
    gated_subjects() -> []          (it filters state='gated')
    release() again -> False        (is_gated is False for probing)

A probe may never resolve -- work deleted, dispatch crashed before creating a run, schedule retired
meanwhile -- and the row is then a tombstone: nothing shows it, nothing clears it. `probe_at` exists
precisely to say "a probe is in flight" and no query ever asked.

Fixed: `gated_subjects()` lists `gated` and `probing`; `release()` accepts both; `revert_stale_probes()`
returns a probe older than fifteen minutes (seven heartbeats) to `gated`; the CLI prints the state and
says what a probing row means.

### A mistake worth recording

My first edit widened the guard in `enter_probing` instead of `release`. The two methods had the SAME
guard text (`row is None or row["state"] not in ("gated", ...)`), so a search-and-replace landed on
whichever came first -- and I then spent two mutation runs confused about why a correct-looking
mutation changed nothing. The two guards now differ deliberately and each carries its own comment:

    enter_probing   state != "gated"           -- a probe already in flight is not a new gate
    release         state in ("gated","probing") -- the operator's re-release path for one that never ran

The general lesson: identical code in two places is not duplication to be factored away when the two
places mean different things. Giving them different text is what lets a later edit find the right one.


Round 15's sweep asked who READS what each module writes. Round 16 asked the same of a rule, and found
one that had been documented and never implemented.

    set_dossier() docstring:
      "A Chair flipping to production with no dossier attached is a decision taken without the
       evidence R5 exists to produce."

    set_state() signature:  ..., dossier: str | None = None
    set_state() body:       no reference to `dossier` in any condition

R4 gives the Chair the grant of autonomy. R5 exists to produce what that grant should rest on. The
join between them was prose. Fixed: `testing -> production` refuses without a dossier, accepting one
attached in the same call or already on the row, and the refusal names both the gap and the command
that closes it.

Narrow by design. `retired`, back-to-`testing` and `declare` all stay open without one: none of them
grant autonomy, and a rule that blocked them would be an obstacle rather than a guard. A blank string
does not count -- `dossier=""` is the absence of evidence wearing evidence's clothes, and accepting
it would make the rule a rubber stamp with a form to fill in.

The CLI gained `--dossier` and now surfaces the rule's own message. Before that, a refusal printed
"authentication is not configured (open mode)" -- true, but it would send an operator to look at
keys for a problem about evidence.

A process note: this round was interrupted by a full disk (ENOSPC on every write) and resumed after
the operator cleared it. Everything had survived; the only loss was the ledger row and this section,
which is why both are being written now rather than at the end of the round.


Round 14 predicted a caller sweep would find more. Round 17 ran it mechanically -- for each public
function in the four new modules, count callers in `holon/` and in `tests/`:

    revert_stale_probes   kernel=0  tests=4     <-- added round 15, never wired
    streak                kernel=0  tests=12
    list_gates            kernel=0  tests=1
    enter_probing         kernel=0  tests=6
    is_production         kernel=0  tests=0
    by_state              kernel=0  tests=0

`revert_stale_probes` is the one that matters. I wrote it in round 15, with four tests and a
docstring explaining why it exists, and my edit that was meant to wire it into the heartbeat landed
in a block that rounds 12 and 13 had already moved. The tests passed because they call the method
directly. **It worked and nothing reached it.** That is the third time in this re-architecture --
after the dispatch boundary (round 11) and the retired state (round 14) -- and it is the reason the
guards now name the CALL (`self.schedule_gated(`) rather than the word.

`enter_probing` is the same shape with a consequence: `automation_gates.check_id` is documented in
`0037` and printed by the CLI, and nothing ever wrote it. R3's central claim -- a gate opens when a
repair is verified, never because time passed -- had no implementation. `_guard_triggers` now re-arms
the gate of the work whose guard just passed, and `enter_probing` requires a NAMED, MATCHING check.

### The tree did not compile

The mutation battery returned empty output instead of a test result. Cause:
`holon/capabilities/decisions.py` held a partial round-5 edit -- a truncated string literal on line
32, and five names missing -- and the kernel imports it at module load. Every `holon` invocation
failed: heartbeat, dispatch, doctor, backup.

I found it by accident, while checking whether a syntax error I had attributed to a peer was mine. It
was mine. Restored from the contract the untracked test file states, 21 tests pass, lint 0 errors.

The lesson is the one AGENTS.md states and I have now learned twice: **the heartbeat imports the
working tree, so an uncommitted half-edit is live in production.** Law 9's tests-first rule is not
bureaucracy; it is the only thing that would have caught this before the tree stopped compiling.


The caller sweep's second half. Most of its hits were internal helpers (a `_cutoff`, a `_grouped`)
called only from their own module -- correct, and the sweep's limit is that it counts DIRECT callers,
so `record_success` and `record_probe_failure` look dead when they are reached through
`record_run_outcome`. Worth stating: a sweep over callers must follow one level of indirection or it
manufactures work.

The one real finding is a design gap, not a bug:

    nothing in the kernel reads automation_lifecycle.state

`testing` and `production` are both in `vocab`, both reachable from the CLI, both printed by
`holon lifecycle list`. No branch differs between them. All 125 live automations were `testing`, and
flipping one would have changed a column and nothing else. R4's premise -- "an automation is not
trusted until its quality has been reviewed" -- was a ledger entry, not a mechanism.

`state_of` was written in round 4 and never called. It is now the reader, and the one place trust
actually bites consults it: `_sample_verification`, which may close trusted G0 work without
verifying it. That IS the efficiency of the autonomy policy, and it is exactly what a not-yet-trusted
automation must not get.

    testing    -> always verified. No sampling, whatever the department's rate says.
    production -> the department's policy, unchanged.

Narrow on purpose. A rule that made `testing` work wait for a human would contradict the design
record's own claim that testing is real work on the real cadence, and it would turn the safety
mechanism into an obstacle -- the thing this re-architecture is supposed to remove.

### The defect I reintroduced

The first version guarded on `getattr(self, "lifecycle", None) is not None`, and nothing ever set
`self.lifecycle`. The rule was permanently unreachable, and its test passed because the test
constructed the lifecycle by hand. That is the fourth time — dispatch boundary, retired state,
`revert_stale_probes`, and now this — and it happened in the round that closed the pattern.

The general rule it teaches: **a reader that guards on its own injection is a reader that can be
silently absent.** `Kernel.__init__` constructs it now, guarded, and a source-level guard names the
call.


Round 18's rule -- a `testing` automation is never sampled out of verification -- could not fire, for
two independent reasons, found one after the other.

**Identity.** A lifecycle `operation` row is keyed by its SCHEDULE id (`sch_…`), because that is what
an operator enables and disables; `subject_key_for` says so in its own docstring. The rule queried
`state_of("operation", work["id"])`, and a work id is a `tsk_…`. Zero rows, always. Same seam as
rounds 8 and 13.

**Parent.** `_automation_state` resolved a task with `SELECT parent_id ... WHERE id=?` and returned
None when the parent was NULL. `_sample_verification` passes a WORK id, and a work's parent IS NULL.
So the helper returned None for exactly the case it was written to catch. Fixed with
`work_id = row["parent_id"] or row["id"]`.

Neither was visible to the tests, for different reasons:

* the first test built a lifecycle row keyed by a WORK id -- a shape production never produces;
* the second passed **vacuously**, because the sampling path also returns None, so asserting None
  proved nothing about the rule.

The fix for the second is the useful one: the two tests now genuinely differ, because the fixture's
`verify_sample_rate` is 0.0 (sampling WOULD skip) rather than 1.0 (every result verified, so both
cases return None and the tests agree for the wrong reason). A `testing` automation returns None
before the sampling decision; a `production` one reaches `skip_verification`.

Four mutations now fail the suite: reverting to `work["id"]`, forcing the rule False, widening it to
"is not None", and restoring the parent-only lookup.

The general lesson, and it is the same one for the third round running: **a guard that asserts a
value two code paths can produce is not a guard.** Testing and production must produce DIFFERENT
observable outcomes or the test proves nothing.


R7 asks for the lifecycle across operations, wake schedules and adopted units. It governed one.

    operation  -> sch_…   resolved through the template            OK (round 19)
    wake       -> sch_…   NO BRANCH AT ALL                           dead
    adopted    -> auto_…  looked up by WORK id, so it never matched  dead

And the entry point was `SELECT ... FROM tasks WHERE id=?`. A schedule id and an adopted id are not
tasks, so both populations returned None before reaching any branch. The method had been extended in
round 19 for the operation case and nobody asked what it did with the other two.

The entry now iterates `vocab.AUTOMATION_KINDS` and answers for whichever population holds the id,
then falls through to the work resolution:

    operation  sch_o  testing  testing
    wake       sch_w  testing  -
    adopted    auto_1 testing  -

Each population has its own natural key -- `sch_…` for an operation and a wake, `auto_…` for an
adopted unit -- which is the same seam as rounds 8, 13 and 19. Four rounds, four populations, one
recurring shape: **a row, a gate and a dossier each name the same automation differently, and every
reader has to be told which spelling it is holding.**

Two mutations verified. The second one -- special-casing wake and adopted but not operation at the
entry -- survived the first version of the test file, because every operation test went through a
WORK and none asked the question by schedule id. That is the same vacuity trap as round 19, one level
over: the branch was covered, the *entry* was not.


A peer's gap-delta review ended with the sharpest question any round has produced:

> "Does any unit in the live `$HOLON_HOME` instance currently configure a decision lane and reach
> `service._judge` on `ec847ad`? ... if any live lane runs on `ec847ad`, `main` is actively
> crashing in production behind green lint and test signals ... whereas if no live unit configures a
> lane either, K2/K5 have zero live blast radius."

Answered, by measurement rather than by argument:

    [classifier] in ~/holon/holon.toml
      url = "https://api.experientiallabs.ai/v1/systemone"
      model = "jev-latest", noul_model = "jev-latest", key_file = "~/.config/ar/ar.env"
      fallback_url = "http://127.0.0.1:11434/v1/systemone", fallback_model = "pplx-flash-v13-q4"

    decider.on            True
    judgments on record   40, all with `passed` set
    pass_bar(answered_by) 0.85   (was AttributeError before 4c2de38)

So the answer is **yes, it was configured, and yes, it was crashing** -- the peer's own verification
file records it as "an active production crash", and their commit `4c2de38` fixed it.

### Two halves of one feature, and a merge to check

My round-17 restore and the peer's fix converged on the same file from different directions. Theirs
added `pass_bar` and `answered_by`; mine added `DEFAULT_STATE_CHARS`, `LANE_STATE_CHARS`,
`_state_cap`, `state_truncated` and `score()`. The check that mattered: **is mine additive or
conflicting?** Measured -- HEAD's version contains none of my five names, so the diff is purely
additive, and both test files coexist:

    tests/test_decision_fallback.py    21 passed   (theirs, tracked)
    tests/test_decider_state_cap.py    14 passed   (mine, untracked)
    35 total

The general point: when a peer commits a file you have also edited, the first question is not "does
it still work" but **"are these two versions of the same feature, or two halves of one?"** The
answer determines whether you keep both or reconcile, and guessing wrong either loses work or
double-implements.


Round 16 built `holon window` because the success condition had no reader. Round 22 ran it against the
live estate and it lied in the direction that damages the most: it reported **6 stuck schedules**, and
every one of them was a schedule on its first or second retry.

    stuck (as-built)   6     all `recurring`, streak 1-2, several disabled
    stuck (as-fixed)   0

The definition was `failure_streak > 0 AND no gate`. A streak of 1 is a subject inside the breaker's
`agent` budget of 4 -- the mechanism working exactly as designed. The rule now asks the question the
breaker asks (`streak >=` its budget) and excludes a schedule an operator switched off, which is not
failing.

The reason this matters more than a missed alarm: a reader who sees "6 stuck schedules" every day and
learns they are never real will scroll past the day one of them is. An over-reporting instrument
trains its own operator to ignore it.

### Two mutations that survived the first test file, both instructive

`WHERE s.enabled = 1` had to be removed from TWO SQL statements -- the count and the samples -- and my
mutation hit only the first, so it was a no-op. The second survivor was real: no test asserted that the
count and the samples agree. Both were closed by `test_the_samples_list_the_same_rows_the_count_counts`,
which asserts the ids listed equal the total counted.

The general rule, now seen in rounds 12, 19, 20 and 22: **when one definition is expressed as two
queries, a test on one of them proves nothing about the other.** Either they share one subroutine or
the test compares their outputs.


The objective's fifth clause is that every refusal is explained. Round 22 checked that each refusal
has a reason; round 24 checked whether the reason is any good, and it was not.

    total refusals on the live estate     18,663
    of which "backing off after failures" 12,639   (67%)

Two mechanisms produce that one sentence. The legacy time ladder -- 10 minutes, doubling, capped at a
day -- and the circuit breaker, whose gate is class-aware and may be keyed on `template:`,
`schedule:` or `adopted:` rather than on a stage. Both flow through `backed_off()`, so the words
cannot tell them apart.

The cost is the operator's lever:

    operational   fix a dependency or a permission
    efficacy      the criterion or the prompt fell short
    rubric        the result missed the bar
    agent         the body kept dying
    (time)        nothing. Wait.

One sentence for five causes sends every reader to the wrong one. `_refusal_reason` now names the
breaker, its mode and the gated subject; the ladder's sentence survives unchanged for the ladder.

    no gate    -> no claimable work
    operational -> ...held by the circuit breaker (operational mode: template:tpl_1
                   (jq is not installed))
    efficacy    -> ...held by the circuit breaker (efficacy mode: template:tpl_1 (exit 7 twice))

Two process notes. My first fixture put a gate on a template with no task, so `backed_off()` was
empty and the tests failed for a reason unrelated to the change -- `gated_task_ids` joins `tasks`
through `parent_id`, and a subject with no work has no ready task to exclude. And my first edit
passed a `backed` variable that `_refusal_reason` never had, because the method computes the list
itself via `backed_off()`; the fix was to call it again rather than to thread a parameter.


The goal asks for iterative context-pack-review rounds. Built one: five sections, 156 KB, over the
four new mechanisms and four questions I cannot answer from inside the loop.

The ledger had to be trimmed first. `docs/REGRESSION.md` is 446 KB and was 81% of the pack, which is
exactly what AGENTS.md warns about -- "at 310 KB the oldest rows were cut without a word". A
2026-11-20-onward view is 50 KB and carries every row from this re-architecture. That is a general
point about review packs: **the evidence that matters is the recent evidence**, and a pack that is
four-fifths archive is a pack the reviewer skims.

The send was blocked. The pack tool's own AI Studio tab holds a 3,189-character composer from an
earlier round, and that draft survives "new chat", so `doctor` refuses: "tab 61 is still dirty after
the fresh chat (3189 chars, []) -- open a clean tab by hand and re-run; nothing was sent." Opening a
fresh tab did not help, because the tool keeps its own tab id. The pack is built and waiting under
`research/audits/context-pack-2026-11-21-round-26/PACK-AS-SENT.md`; the next round starts from the
artefact, not from a rebuild.

### The evidence audit that replaced it

With the send blocked, the round's substance became an objective-by-objective check that every
mechanism the goal names is actually in the tree:

    (1) lifecycle      AUTOMATION_STATES = proposed/testing/production/retired
                       LIFECYCLE_FLIP = (testing, production)
                       `_sample_verification` consults `_automation_state`
                       the flip refuses without a dossier
    (2) dossier        measured_writes + regression_probe(times=2), attached by build()
    (3) ceilings       `unlimited()` short-circuits over_budget(); script_spawn_cap() -> 0
                       FAILURE_MODES = agent/operational/efficacy/rubric
                       BREAKER_THRESHOLDS = agent 4, operational 1, efficacy 1, rubric 2
    (4) populations    AUTOMATION_KINDS = operation/wake/adopted; one resolver iterates them
    (5) refusals       `_refusal_reason` names the breaker and its mode; `window` reads silence

Every row is a grep that returns a count, which is the point: **a claim about the tree is worth
exactly as much as the command that checks it.** That audit is what the round produced, and it is
reproducible in one shell session.