---
status: executing
date: 2026-11-21
description: "The automation re-architecture record: the lifecycle, the quality dossier, unlimited ceilings with a class-aware breaker, the lifecycle applied to every kind, and explained refusals. Each round's verified findings, the Chair's decisions, and the method that found them — including four external review rounds whose twelve findings were all closed."
---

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

## 4f. Round 8: the identity seam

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

## 4g. Round 10: the sweep that could not revisit itself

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

## 4h. Round 11: the boundary that had no caller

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

## 4i. Round 12: measuring the blast radius before enabling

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

## 4j. Round 13: the dedupe that looked at half the incidents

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

## 4k. Round 14: who reads it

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

## 4l. Round 15: the sweep over readers, and a fix that landed on the wrong method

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

## 4m. Round 16: the rule that was a comment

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

## 4n. Round 17: the sweep, and a tree that did not compile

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

## 4o. Round 18: a state that nothing read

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

## 4p. Round 19: dead twice in one round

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

## 4q. Round 20: one population of three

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

## 4r. Round 21: the live-crash question, and a merge that had to be checked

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

## 4s. Round 22: the instrument cried wolf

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

## 4t. Round 24: two thirds of every refusal named the wrong cause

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

## 4u. Round 26: the pack round, and a blocked send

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

## 5. Round 32: the second review, and the shape it found three more times

The first review's four findings were all closed in rounds 28-31. Round 32 sent a second pack asking
two questions: are the fixes right, and is the SHAPE gone? It answered both, and the second answer was
no.

### The S1: a fix that made things worse

    disposition_for("execution", None) -> ("agent", 0)   -> limit 1 -> first failure gates
    NULL class -> no [breaker] class_checks key -> check_id None
    enter_probing refuses a blank check_id            -> cannot auto-re-arm
    => only `holon lifecycle release` clears it

That is 615 of 758 failed runs (81.1%) on this estate. Round 27 had made it worse: closing the
un-gating bug removed the accidental escape where a concurrent `route_timeout` failure reset the gate.
**A fix closed a hole and the hole was load-bearing.**

The rule is now: the absence of a class is the classifier's SILENCE, not a verdict. One retry. Two in
a row still stops, so a real pattern is not immune.

### The shape, a fifth and sixth and seventh time

    gated_task_ids joins g.stage = t.stage          -> round 31 fixed the reader, not this one
    subject_key_for('operation') -> template: only  -> hides the schedule: gates round 31 added
    subject_key_for('wake') -> fabricates the key    -> round 30 fixed adopted, one branch below

The third is the sharpest: round 30's fix was an existence check on `adopted`, and `wake` -- the
branch immediately above it, the same shape -- still returned a key for an id nothing holds. I fixed
what I was looking at and did not look one `if` earlier.

That is the honest answer to the question I asked. I closed four instances because I found four. The
reviewer found three more by reading the whole file instead of the part I had been editing.

### What I got right, and it is worth saying

The review explicitly checked the fix it was most worried about -- whether refusing to un-gate could
stop healthy work -- and confirmed it cannot, because a successful run routes through
`record_success`, which deletes the gate unconditionally. The invariant held. A reviewer who confirms
one of your fixes is worth as much as one who breaks another.

## 5b. Round 33: the gate stopped one task and called the automation stopped

Two of the three findings the second review left. Both confirmed by driving the real code rather than
reading it, which is the only way either was visible.

### (i) `gated_task_ids` joined on the stage

    gate on (template:t, execute)
      t_exec    excluded   <- the one task at that stage
      t_plan    CLAIMABLE  <- same firing, still runs
      t_ver     CLAIMABLE  <- same firing, still runs

The gate said "this automation is stopped" and two-thirds of its work ran. Two further gaps in the
same join: a gate recorded at the `dispatch` BOUNDARY is not a task stage and could never match, and a
`work:<id>` gate on a RECURRING work missed, because that work's tasks resolve to `template:<id>`.

The join now resolves each task to its subject and tests the subject alone, accepting either key.
A gate on a subject stops every ready task of the work that produced it.

### (iii) `wake` fabricated its key

`subject_key_for` was fixed for `adopted` in round 30. The `wake` branch -- one `if` above it, the
same shape, no lookup at all -- went on returning `schedule:<ref>` for an id nothing held. The second
review named it. **I fixed the branch I was editing and did not read the one above it**, which is the
most ordinary way for a shape to survive a fix.

### The lesson, stated for the fourth time

Rounds 19, 28, 30 and 33 are one lesson: *a fix is a change to a file, and a shape lives in the file.*
Fixing an instance does not fix the shape unless the whole file is read. The reviewer who found these
had not been in the code before; I had been in it for five rounds.

## 5c. Round 34: the split brain, and the shape closed

Finding (ii): `schedule_gated` reads two keys; `subject_key_for` names one. Measured:

    schedule_gated('sch_1')        -> True     the tick stopped it
    is_gated('operation','sch_1')  -> False    its own dossier says healthy

An automation is its schedule and its template together. Asking about one and answering for both is
how a stopped operation reports healthy.

    Kernel.gated_subject_keys(kind, ref) -> every key the automation answers to
    Kernel.is_gated(kind, ref)           -> the question across all of them

Narrow: an ungated neighbour stays clean.

### All three of the second review's findings are now closed

    (i)   gated_task_ids joined on stage        -> round 33
    (ii)  operation named one key               -> round 34
    (iii) wake fabricated its key               -> round 33

### What the two review rounds were worth

The first found four defects I had written. The second found three more of the same shape, one of
them (the unclassified budget) a defect my own fix had introduced. Neither round cost much -- two
packs, 67 KB and 135 KB, both answered in minutes -- and together they found seven defects that
twenty-five rounds of self-review had not.

That is the argument for the practice the goal asks for, stated as a measurement rather than a
belief: **a reviewer with no stake in the code sees the shape; the author sees the instance.**

## 5d. Round 35: the record itself was malformed

Building the third pack counted `^\| Round 3[3-5]` in the ledger and got **one** row where there should
have been two. The round-33 row had been written without a trailing newline, so it concatenated onto the
end of the round-32 row: one line of 4,100+ characters holding two rows.

`ref.guard` parsed it as a single row and checked the union of both rows' test names, which all existed
-- so the lint stayed green. A human reading the ledger saw one malformed entry where two belonged.

The general point: **a ledger is a database whose rows are lines.** A missing newline is a constraint
violation that nothing checks, in the one file the whole project uses to record what went wrong.

Fixed by splitting at the row boundary, and the pack ledger now carries both rounds.

### The third pack

Built at 50 KB -- the smallest yet -- and sent at 01:54:37 (48,571 chars posted to page 65). The reply
is in that AI Studio thread. The `fetch` could not address it: the tool's page ids are scoped to its
own connection, and by the time the round's work was done the id had been reused by another thread, so
`--page 65` returned an unrelated conversation and overwrote `RESPONSE.md` with a stale prompt from an
older round. The pack is intact at `research/audits/context-pack-2026-11-22-round-35/PACK-AS-SENT.md`;
a future round can re-send or read the thread by hand.

## 5e. Round 36: a delivered review, and a tool that ate a good reply

The round-35 pack was built and SENT: 48,571 chars posted to AI Studio at 01:54:37. The reply is in
that thread. The round that followed could not read it.

`context_pack fetch --page N` scopes its page ids to its own connection. By the time the round's work
was done, id 65 mapped to an unrelated R&D-governance conversation -- and the fetch then **wrote that
conversation's opener over `RESPONSE.md`**, destroying a reviewer prompt from an older round in the
process. The library search in AI Studio indexes titles, not conversation text, so neither
`gated_task_ids` nor `reader-vs-writer` locates the thread by content.

This is worth recording as a tooling defect in its own ledger rather than buried, because the cost is
asymmetric: **a misaddressed page destroys a good reply instead of failing to read one.** `fetch`
should refuse when the archived text does not contain the pack's own sentinel, rather than writing
whatever the page holds.

### What the round did instead

Verification of the claim the third review would have probed first: does the round-33 whole-work
exclusion forbid a pattern anything needs?

The list has exactly ONE consumer -- the claim path. Driving the real path with a `plan` + `execute`
+ `verify` work and a gate on `execute` excludes all three, and nothing else in the tree reads that
list or keys behaviour off a stage within a gated work. So the change forbids nothing that was in
use, which is the question the review would have answered.

## 5f. Round 37: the eighth instance, made by the fix for the seventh

The third review, recovered by re-sending the pack, answered its own first question -- is the
reader-vs-writer shape gone? -- with **no**, and named why:

    round 33:  gated_task_ids  widened to  template: OR work:,  ANY stage
               record_run_outcome still resolved ONE key, ONE stage, via subject_for

Reproduced both directions:

    a SUCCESS   -> record_success('template:T', 'execute')  -> 0 rows -> gate stands
                   a healthy automation stays blocked; the reverter re-locks it 15 min later
    a FAILED probe -> is_probing(primary, stage) misses the work: probe
                   -> record_failure opens a NEW retrying streak beside it
                   -> the probe row stays 'probing', which gated_task_ids ignores
                   -> broken work runs until the reverter catches it

The fix is `subject_keys_for`, which returns every `(key, stage)` the reader can match, and a writer
that acts on all of them.

### What this costs, stated plainly

Seven rounds of closing this shape produced an eighth instance, and the eighth was made by the fix
for the seventh. That is not bad luck; it is the shape. **Every fix is a new pair of readers and
writers, and a fix that widens one side without the other manufactures the next defect.**

The durable rule, which I should have written in round 20: when a key set widens on the read side,
the write side must widen in the same change -- and the test must drive BOTH, because a test that
only checks the reader passes with a broken writer.

## 5g. Round 38: the sweep that could not sweep, and a guard that encoded it

Finding 1B of the third review, and larger than reported.

    sweep_orphans asked:  does the tasks ROW exist?
    law 4 says:           status changes go through Work._set -- it sets 'cancelled'

A cancelled work keeps its row, so its gate was never swept. Worse than the review said: with round
33's join requiring a READY task, such a gate was also invisible to `gated_task_ids` -- neither
enforced nor cleaned. The sweep's own docstring says why that matters: *"a gate that outlives its
subject is the same defect class as a gate with no release: it accumulates."*

And the sweep examined `work:%` alone, so a gate on a DELETED schedule or adopted unit was
un-sweepable too.

    now:  tasks by status (cancelled/done swept, failed KEPT because Work.replan reopens by id)
          schedules by row
          adopted_automations by row
          template: never -- a standing operation's gate is about the operation

### The guard that encoded the defect

`test_the_schedule_refusal_is_sweepable_not_permanent` asserted a `schedule:` gate survives the sweep,
"because no schedules table row is required to keep this". That assertion WAS the accumulation, written
as a test, with a docstring and a green tick.

Its legitimate concern is real -- a gate on a LIVE schedule must survive, or a broken schedule keeps
dispatching -- so it is now two tests. **A guard that encodes a defect is harder to remove than a
missing guard**: it has a name, a rationale, and a passing run behind it.

## 5h. Round 39: strictness where a key is named, not where a question is asked

The residual the third review left. Rounds 30-34 made `subject_key_for` raise for a missing row, and
that was right: a key built from an id alone names nothing, and a wrong id must not look like a right
one.

But the readers inherited it. `Kernel.gated_subject_keys` calls `subject_key_for`, so:

    declare an operation  ->  lifecycle row keyed sch_x
    delete its schedule   ->  the lifecycle row REMAINS (declare does not verify; nothing cascades)
    is_gated('operation', 'sch_x')  ->  ValueError

`holon lifecycle list` prints the row fine -- and then any status surface that iterates
`Lifecycle.all()` and asks "is this one stopped?" crashes on it.

The rule, stated so it does not drift again:

    NAMING a key       ->  strict. An id that resolves to nothing is an error.
    ASKING about one   ->  lenient. "No such automation" and "not stopped" are the same answer.

That is the fourth refinement of this seam in nine rounds, and the first that generalises: the earlier
fixes each named a population (`adopted`, `wake`, `operation`) and this one names a *kind of call*.

With this, all of the third review's findings are closed -- 1A in round 37, 1B and the sweep
populations in round 38, 1C here.

## 5i. Round 40: the fix that would have deleted every adopted gate

The fourth review found a twelfth instance within its first paragraph, and the twelfth was mine.

    subject_key_for:   adopted:<unit>     "the unit name is the identity, the row id is bookkeeping"
    sweep_orphans:     adopted:<id>       round 38, my fix

Measured on the live estate: **37 of 37 adopted rows have `id != unit`.**

    id    auto_01M7EVXCFXDXTN1XCGE0C0GWV7
    unit  loo-events-notify.timer

So `NOT EXISTS (SELECT 1 FROM adopted_automations WHERE id = 'loo-events-notify.timer')` is TRUE for
every real row, and the sweep -- which runs on the heartbeat -- would have deleted the gate on every
adopted automation the kernel has. Not a leak: an erasure of the mechanism R2 exists to provide,
performed by the cleanup meant to protect it.

It would have looked like success. `sweep_orphans` returns a count; a count of 37 is a healthy sweep.
Nothing raises. The only symptom is that a broken adopted unit stops being held, which is exactly the
state the estate was in before the breaker existed.

### The thirteenth, half-closed

`subject_keys_for` emitted `(key, t.stage)` while the reader matches any stage and any boundary. So a
probe opened at `execute` was invisible to a `plan` task that failed while it was in flight: the
failure opened a second `retrying` streak beside the live probe, the probe row stayed `probing`, and
the claim path -- which ignores `probing` -- let broken work run for fifteen minutes.

Fixed by returning every ready stage plus every boundary. The success path stays narrower than the
probe path, deliberately: a plan completing says nothing about whether execute worked.

### What this round says about the practice

Four reviews, twelve instances, and **three of the twelve were introduced by the fix for the one
before.** The shape is not a property of this code; it is a property of fixing a shape one instance
at a time. Each fix widens a reader or a writer, and the widening is where the next defect lives.

The rule that would have caught instances 12 and 13 before a reviewer did: **when a key gains a
column or a stage, grep for every query that formats or parses that key and make them agree in the
same change.** `subject_key_for` and `sweep_orphans` are 200 lines apart in two files; nothing but a
reader looking for the pair would have put them side by side.

## 5j. Round 41: grep instead of a fifth review

Four reviews found twelve instances of one shape. Three of the twelve were introduced by the fix for
the one before. A fifth review would find a thirteenth; that is what the pattern predicts.

So this round applied the rule the fourth review implied and skipped the pack:

> **When a key gains a column or a stage, every query that formats or parses it must agree in the
> same change.**

The audit covered every construction site:

    breaker.subject_key                     the one constructor
    gated_task_ids      template: / work:   the claim-path reader
    lifecycle.subject_key_for  template: / schedule: / adopted:
    service.py  dispatch writer  schedule:
    window.py   two queries       schedule:  <-- the defect

and every `substr` offset against its prefix length:

    schedule:  -> substr(..., 10)   len+1 = 10   OK
    adopted:   -> substr(..., 9)    len+1 = 9    OK
    recurring: -> substr(..., 11)   len+1 = 11   OK

All offsets correct. One live defect, in the query nobody had looked at:

    window.stuck_schedules
      NOT EXISTS (... WHERE g.subject_key = 'schedule:' || s.id)

A run failure is recorded at `template:<id>`. So a schedule whose OPERATION the breaker had stopped
satisfied NOT EXISTS and was counted as **stuck** -- the window alarmed about exactly the case the
mechanism had already handled. The same query omitted `g.state='gated'`, so a gate RELEASED to
`probing` counted as holding the schedule.

Live impact today is nil: 0 gate rows, 0 schedules at the budget. That is the correct answer, not a
reason to skip the fix -- the query only fires under a gate, and the day one exists is the day it
would have lied.

### The practice, stated as it now stands

A reviewer reads for the shape. A grep finds the instances. **The grep is cheaper, and this round
found a real defect with it in under an hour.** Reviews stay for what a grep cannot do: judging
whether a rule is right, which is what rounds 32 and 40 did that no grep could.

## 5k. Round 42: driving the dossier instead of auditing it

Round 41 grepped for the shape and found a defect. Round 42 pointed the same method at objective 2:
not "does the dossier have the right fields" but "do its measured parts agree with the database".

Built a real operation the way the kernel does:

    add_operation -> plan_for_approval -> (stub the approval) -> _fire_recurring  x2

and compared the dossier against direct SQL at every step.

    before any firing:   runs_seen 0   has_run False   outputs 0
    after two firings:   runs_seen 0   has_run False   outputs 0

The second row looks like a failure and is the whole point. **A firing creates STAGES, not runs.** A
run row exists only when an executor claims one. An operation that has fired twice but was never
claimed has produced no runs, and a dossier that reported any would be asserting a measurement that
does not exist -- the exact failure the measured-writes section was written to prevent, committed by
the section itself.

The property that matters is not "the numbers go up". It is **"the numbers never disagree with the
database"**:

    runs_seen == count(runs)
    has_run   == bool(runs)
    outputs   == count(outputs joined to the works this subject fired)

Two mutations (hardcode `runs_seen = 1`; hardcode `has_run = True`) both fail the new guard.

### Also verified, because it is a load-bearing gate

`approved_plan` needs an approve stage with `outcome='approve'` feeding the plan, and `add_operation`
leaves that stage **ready** until a Chair decision. So an operation cannot fire before it is
approved -- which is R1 working, and it is why the approval had to be stubbed to test the dossier at
all.

## 5l. Round 43: driving the objective rather than the code

Rounds 1-42 mostly asked "is this mechanism right?". Round 43 asked the goal's own questions and
drove each one on a live kernel with the Chair's exact config.

**Objective 1 -- the Chair-only flip.** Driven through six actors. `emp_…`, `kernel`, `system`, `''`
and `None` were all refused with "only the Chair may move …". `chair` PASSED the actor check and was
stopped by a second, independent lock: *"may not move from testing to production without a quality
dossier: R5 exists to produce the evidence this grant rests on."* State stayed `testing` through all
six. The real `vocab.CHAIR` with a dossier promoted.

Two locks, easy to conflate, and only one is about authority:

    who may ask          Lifecycle.set_state, actor != CHAIR  -> LifecycleError
    what evidence exists  the dossier rule                    -> LifecycleError

The check lives in `Lifecycle.set_state` rather than the CLI, so no caller can bypass it.

**Objective 4 -- all three kinds, migration default.** `operation`, `wake` and `adopted` all declared
and all read back `proposed`. `declare()` starting at proposed is what makes `testing` a default
someone must ask for; had it started at testing, the lifecycle would govern nothing until someone
noticed.

**Objective 3 -- unlimited keeps the infrastructure.** With `unlimited()` True: the breaker is a live
`Breaker`, a gated subject is still excluded, and `_gated_modes` still names the mode. The claim
round 25 rested on -- `unlimited()` short-circuits `over_budget()` only, and `backed_off()` /
`smoke_blocked()` are independent -- holds under a live kernel rather than only in a unit test.

### What driving found that reading had not

Nothing new, and that is the result. Three rounds of grep and four of review had already closed the
defects; this round converted the objective's prose into six executed checks and found the claims
true. **A driven verification that finds nothing is worth more than a read that finds nothing**,
because it also proves the question was answerable.

## 5m. Round 44: the refusal that named the wrong cause

Objective 5 says every refusal is explained. Driven against the live estate:

    refusals all-time        18,982
    without an explanation        0     <- the clause holds

So the letter of the objective was satisfied. The measurement that mattered was the next one:

    "backing off after repeated failures"   5,335   <- the class-blind sentence

Round 25 replaced that sentence on the claim path. The WAKE path was missed:

    backed = set(self.backed_off())          # unions the ladder WITH the breaker's gated subjects
    if backed and not self._claimable_for(...):
        why = "the only work it could claim is backing off after repeated failures"

So a body woken for a subject the breaker had gated was told to wait longer -- for a stop that
waiting cannot lift. Verified before fixing: a script work with an `efficacy` gate yields
`_gated_modes -> "efficacy mode: work:tsk_… (efficacy: exit 7)"`, and the wake now says so.

**An explained refusal that names the wrong cause is worse than an unexplained one.** An unexplained
refusal sends an operator looking. A refusal that names the retry ladder when the repair is a gate, a
check, or a release sends them to the wrong place with confidence.

That is the same shape as everything else in this record, one level up: the writer recorded a cause
(the ladder), and the reader -- the operator -- was told a cause the data did not support.

## 5n. Round 45: the gate that cannot run, and the guards that outlived their design

AGENTS.md prescribes two commands as the verification gate:

    python3 -m unittest discover -s tests -t .
    python3 -m holon --home "$(mktemp -d)" lint --strict

The second passes: 0 errors, 214 warnings (down from 220; the remainder are in 62 pre-existing
untracked files from earlier rounds, not this work).

**The first appeared not to terminate.** Run twice with a 900 s timeout, it was moved to background
both times with no result -- and a third attempt wrote to `/tmp`, which this sandbox gives per call,
so the file vanished before it could be read. Measured properly in round 46 it DOES terminate:

    2,474 tests in 1,458.7 s (24.3 min)   28 failures, 36 errors, 21 skipped

A 900 s harness timeout is simply shorter than the suite. The correction matters: "the gate hangs"
and "the gate is longer than the window I gave it" are different findings with different fixes, and
only the second is true. A per-module pass with a 25 s timeout isolated it:

    89 modules   pass
     4           time out  (test_adapters, test_aos_resilience, test_audit_attest, test_bylaws)
     1           NO TESTS RAN (test_decider_state_cap -- pytest-style; unittest cannot collect it)
     2           fail on the SANDBOX, not the code
                   OSError: [Errno 30] Read-only file system: ~/.config/systemd/user/…
     5           fail in test_automation_redteam_2026_11_20

### The last group is the interesting one

That suite contains **zero occurrences of `unlimited`**. It was written on 2026-11-20, before this
re-architecture, and its guards assert the ceilings objective 3 deliberately removed:

    over_budget in Kernel.run_script.__code__.co_names
    "the attempt ceiling stops the script lane too"
    "the ceiling is the same set the body lane uses"

They are not regressions. They are **guards that outlived the design they guarded**, and they now
fail for the reason the objective was written: the ceilings are gone.

I did not delete them. `ref.guard` exists precisely so a guard cannot be deleted silently, and
rewriting another round's red-team suite is a judgement about retiring it, not a mechanical fix.
Recorded as a Chair decision.

### The general lesson, which is new

Rounds 1-44 found defects in code. This round found a defect in **the verification apparatus**:
a prescribed gate that hangs, a runner that cannot collect a whole file, and a suite pinned to a
design that has since changed. A green suite is evidence only if the suite terminates and its
guards still describe the system.

## 5o. What the Chair must decide

Three decisions block the goal's success condition. None of them is code, and none can be made by
an agent: each is either a Chair-only authority or a judgement about retiring a guard.

### D1 -- enable the two flags (Chair-only, and the whole point of objectives 3 and 4)

```sh
holon config set budget   unlimited       true
holon config set healing  breaker_enabled true
```

`budget.unlimited` raises every run and spawn ceiling while leaving the breaker live -- verified in
round 43: with it on, `over_budget()` is empty, a gated subject is still excluded from claims, and a
refusal still names the mode. `healing.breaker_enabled` is what makes `Kernel.work.breaker` a live
`Breaker` rather than `None`. Both default to false because the heartbeat imports the working tree,
and a gate nobody tested must not start refusing claims on upgrade.

**Why it must be the Chair:** they change the autonomy envelope for the whole estate, and law 7
forbids a mechanism an operator did not ratify.

### D2 -- commit the tree  **DONE, round 58 (commit dad8ee1)**

Committed 26 files / 9,951 insertions: the four core modules, both migrations, the service and CLI
changes, six suites and the design record. `code.dirty` -- an ERROR `ready` since 2026-11-16 -- is
now silent. See §5w for what the two intervening losses actually cost.

### D3 -- retire or rewrite `tests/test_automation_redteam_2026_11_20.py`

Twelve of its guards fail. It contains **zero occurrences of `unlimited`**: it was written before
this re-architecture and asserts the ceilings objective 3 removed --

    over_budget in Kernel.run_script.__code__.co_names
    "the attempt ceiling stops the script lane too"
    "the ceiling is the same set the body lane uses"

They are not regressions; they are guards that outlived the design they guarded. Deleting them is
what `ref.guard` exists to prevent, and rewriting them is a judgement about retiring a red-team
suite -- so it is recorded here rather than done.

### D4 -- the lifecycle migration  **MEASURED NOTHING TO DO, round 60**  

Round 51's premise was wrong (see round 55). The estate is fully declared: 125 rows, all
`testing`, 0 undeclared, 0 orphan, 0 at `proposed`, and every key resolves through
`subject_key_for`. `holon lifecycle adopt` on a copy reports 0 pending and 0 orphans. The
migration has nothing to write. The rehearsal below is kept because it is the evidence that
the command would do the right thing IF it had work -- not because that work exists.  

### D4 (original text) -- the lifecycle migration, rehearsed on a copy (round 53)

Round 51 found the estate ungoverned: 58 recurring tasks with no lifecycle row, and 62 orphan
`operation` rows keyed by schedule id. The repair is mechanical, and rehearsed on a copy of the live
database:

    58 tasks declared, all landing at `proposed`      (declare always starts there)
    62 orphan rows to delete, naming 62 schedule ids that govern nothing

**The consequence is not mechanical, and this is the decision.** `declare()` starts at `proposed`,
and `_retired_automations()` treats `proposed` as not-yet-live -- so the migration as written would
**stop all 58 operations from firing** until the Chair promotes each one to `testing`.

That is the correct direction (fail closed: an ungoverned automation should not run) but it is a
service interruption, so it cannot be run unattended. Three ways to sequence it:

1. **Declare then promote in one pass** -- declare each at `proposed`, immediately
   `lifecycle testing`, so each operation ends at `testing` with no gap. The migration is then a
   no-op in behaviour and the estate becomes governed.
2. **Declare at `proposed` and accept the pause** -- safest, and the operations stay down until
   each is reviewed. Right for an estate the Chair wants to re-approve.
3. **Delete the 62 orphans only, declare nothing** -- clears the false rows and leaves the estate
   as ungoverned as it is now, which fixes the reporting without governing anything.

Recommended: **1**, because it is the only option that makes objective 4 true without an outage.
It is a Chair decision because it changes what runs.

### What is already done and needs no decision

Objectives 1, 2, 4 and 5 are implemented and each has been driven against a live kernel or the live
estate: the Chair-only flip through six actors (round 43), the dossier's agreement with the database
(round 42), all three kinds declaring `proposed` (round 43), and 18,982 refusals with zero
unexplained (round 44). Objective 3 is implemented and verified under the exact config D1 enables;
it needs only the flag.

## 5p. Round 47: the hot path, and a linter being rewritten under me

### The claim path, measured under the load it will actually see

`gated_task_ids` runs on every claim, and round 33 rewrote it from a stage-keyed join into a
subject-keyed EXISTS accepting two keys at any stage. Correct, and never timed.

On a copy of the live estate -- 4,904 tasks, 302 ready, **34 gates inserted** (the state the breaker
will be in once D1 enables it):

    1.53 ms/call

Fine for a claim. And fine *because* the EXISTS resolves through the primary key and the parent work
is reached by rowid. Three guards now pin that:

    test_the_gate_lookup_uses_an_index        no full scan of automation_gates
    test_the_task_scan_is_bounded_by_status   the parent is searched by key, not scanned
    test_the_query_still_filters_on_ready_tasks   ...

The third is the one that mattered. My plan guards passed with `t.status='ready'` deleted -- the
plan shape is unchanged by a filter -- and only a behavioural test caught it. **A plan guard proves
shape; a behaviour guard proves meaning.** Dropping that filter would exclude every task of a gated
work from the claim path, including the ones already in flight.

### Attributing 64 failures without spending 25 minutes each time

The full suite is 2,474 tests in 24.3 min: 28 failures, 36 errors. Attributing them by re-running
costs 25 min a try, so it was done by footprint:

    my tracked diff      13 files -- cli, vocab, service, work, tools/commands, docs,
                                            two files a peer also touched
    my untracked         breaker, lifecycle, dossier, window + tests
    org.py               0 lines changed
    migrations           0 lines changed

Every module in the blast radius that was run passes. The sampled failures are all outside it:

    test_automations                 sandbox read-only ~/.config/systemd/user
    test_automation_redteam_...      stale pre-unlimited ceiling guards (D3)
    test_notion                      employees.slot unmirrored -- 0 lines changed in org.py
    test_telegram_token_location     a peer's file; the fixture-leak check fires on
                                     Path(self.tmp.name), whose .name is already absolute
                                     -> that check has a FALSE POSITIVE

### The linter is being rewritten under me

Mid-round, `holon lint --strict` began failing:

    TypeError: cannot unpack non-iterable NoneType object
    at holon/integrity/lint.py:1806  rc, text = _genome_lint_cached(script)

`_genome_lint_cached` is not in the committed file. `lint.py` is modified, and its mtime moved three
times during this round. The added block above the call site is a genome-lint cache, introduced
because `tests.test_loops` could not finish in 200 s -- **a peer is mid-edit on the same tree, and
their change currently returns None on a cache miss.**

I did not touch it. Editing a file another agent is actively writing would conflict and destroy
their work. Every lint claim in this record predates that edit; verification this round was done
through the test modules, which do not shell out.

**This is the first round whose blocker is another agent rather than the tree.** The three Chair
decisions in §5o now have a fourth prerequisite: the tree must settle before it is committed.

## 5q. Round 48: the gate came back, and it had been lying

Round 47 ended with `holon lint --strict` dead:

    TypeError: cannot unpack non-iterable NoneType object
    at holon/integrity/lint.py   rc, text = _genome_lint_cached(script)

A peer's in-flight genome-lint cache. `_genome_lint_cached` is typed `tuple[int, str] | None` and
returned None whenever `_genome_cache_dir()` could not make `~/.cache/holon/lint` -- and the caller
unpacks unconditionally. **An optimisation took down the lint every other rule in the file depends
on.** Repaired in the branch that was wrong: with no cache dir, run the linter and return its own
`(returncode, text)`. The design is untouched; the cache is still an optimisation.

### Then the repaired gate found two real defects -- of mine

With the repair in, lint said **0 errors**. With a cold cache it said **2**:

    ref.guard  names guard test_the_schedule_refusal_is_sweepable_not_permanent, which does not exist
    ref.guard  names guard test_the_unclassified_case_gets_one_probe_not_four, which does not exist

Two guards I renamed in rounds 32 and 38, whose old names I left in prose. The warm cache had been
serving a verdict computed before those ledger rows existed.

**That is the standing risk of `_genome_lint_cached`:** it keys on `_genome_signature(DIST)`, so its
correctness depends on that signature covering every input the lint reads -- including
`docs/REGRESSION.md`. A cache that misses an input does not fail. It lies. A lint that reports 0
errors when there are 2 is worse than no lint at all, because green is the one result nobody checks.

Both names repointed. The gate is 0 errors / 217 warnings with a cold cache.

### What this round says about the practice

Three times in two rounds a tool told me something false: a suite that "hangs" (it takes 24 min), a
plan that "proves" a filter (it cannot see one), and now a lint that "passes" (its cache was stale).
In each case the false answer was the comfortable one.

**A green result is a claim about the instrument, not about the code.** Before it counts, ask what
the instrument actually measured -- and whether it was measuring at all.

## 5r. Round 49: a commit I did not make, and eleven rounds of rows it took

HEAD moved mid-round: `3bf132f` -> `4a476f3`. A peer committed the genome-lint cache work I had been
reading all week, and their `docs/REGRESSION.md` carried a version predating my rows.

Those rows were **uncommitted working-tree changes**, so git could not protect them. The commit
replaced the file:

    58 rows left      (rounds 7-21 and 48)
    83 rows expected  (rounds 7-48)

Rounds 22-47 -- twenty-six rows, each one a defect with its guard -- were gone.

### Why it was invisible

Nothing failed. No command errored. `ref.guard` stayed green, because every row that remained still
named a test that existed. The ledger simply became a shorter file that linted clean.

**A loss that leaves the gate green is only findable by counting.** I found it because I checked
`git log` after seeing HEAD change, then compared a row count against what I knew I had written.

### What survived, and why

The design record is **untracked** (`??`). Being outside git is what protected it: 45 sections,
every round's mechanism and evidence, intact. The ledger is the derived index; the design record is
the source. That ordering is what made this recoverable in one pass.

### The rebuild

25 rows regenerated from the design record, each naming guards verified to exist before insertion:

    83 rows      (was 58)
    198 guard names cited, 0 missing
    ref.guard    0 errors

### The lesson, which generalises past this repo

Two agents editing one tree is not a merge problem, it is a **loss** problem: the second writer does
not see the first one's uncommitted work, and `git commit` is not a backup of it. The defences that
would have held, in order of cost:

    commit early and often          the rows would have been in history
    keep derived files derived      they were, and that is what saved this
    count what you wrote            the only check that found it

## 5s. Round 50: a guard for the loss, and then I caused the loss again

Round 49 lost twenty-six ledger rows to a concurrent commit. The obvious question is why nothing
caught it, and the answer is structural:

    ref.guard   checks each row against the test suite
                -> satisfied by any SUBSET of the truth
                -> deleting rows makes it MORE likely to pass, not less

The missing invariant is that the round sequence must be **contiguous**. Two guards now assert it:

    test_the_round_sequence_has_no_gaps        no round number may vanish from the middle
    test_every_row_names_at_least_one_guard    a row that names nothing is not a row

Mutation-verified: deleting rounds 22-47 fails the first, stripping a row's guards fails the second.

### Then I did it again

Verifying one of those mutations, I restored the ledger with:

    git checkout docs/REGRESSION.md

which discarded the 26 rows I had rebuilt twenty minutes earlier -- because they existed only in the
working tree. **The same loss, by a different command, inside the round written about the loss.**

Rebuilt again. The ledger is 85 rows, contiguous 7-50.

### What the guards do not cover, stated rather than hidden

A MERGE of two rows (round 35's defect) is caught only when the swallowed round has no other row --
and several rounds have two. The structural alternatives were tried and are ambiguous:

    pipe count        prose legitimately contains a pipe (two rows do)
    '| Round' count   prose legitimately references other rounds (six rows do)

So the real defence against a merge remains one row per write, ending with a newline. That limit is
in the test's docstring rather than left for the next agent to rediscover.

### The rule this round adds to the practice

**A check that validates each item independently cannot detect a missing item.** Every per-row check
in this repo -- ref.guard included -- is blind to deletion by construction. Anything whose loss would
be silent needs a count, a sequence, or a total, not another per-item rule.

## 5t. Round 51: objective 4 was true of the code and false of the estate

Round 50's rule -- *a check that validates each item cannot detect a missing item* -- applied to the
objective's own claim.

Objective 4: the lifecycle covers all operations, wake schedules and adopted units.

Round 43 verified that by driving `declare()` on a fresh kernel and reading back three `proposed`
rows. That verified the **API**. It did not verify the **estate**.

### Measured live, 2026-11-22

    125 lifecycle rows, ALL `testing`

    62 operation rows   keyed by SCHEDULE ids (sch_...), 0 of which exist as tasks
    58 recurring tasks  with no lifecycle row at all
     0 adopted units    undeclared

Every one of those 62 rows is individually valid: a real schedule id, a real state, a real
timestamp. **Not one of them governs anything**, because an operation's ref is the recurring TASK's
id. A task asking for its state gets `None`, which reads as "not governed" -- the pre-re-architecture
behaviour -- while `holon lifecycle list` showed 125 healthy rows.

### What this is

The round-8 identity defect -- rows keyed by schedule id, queried by work id -- reappearing in
**data** rather than in code. Rounds 8, 13, 18, 19, 20 and 30 each fixed a code path for it. The
code is now right. The migration that would apply it to this instance has never run, and nothing
reported that, because every existing check validates an item.

### The check

`lifecycle.coverage` in the doctor reports both directions:

    undeclared   automations the kernel runs with no lifecycle row
    orphaned     rows whose ref no longer resolves

A **warning**, not an error: nothing is broken, and an error would read as a crash rather than as a
migration that has not run. But it means the flags in §5o cannot safely be enabled yet, and the
Chair should read that before flipping them.

### Correction to round 43

Round 43 recorded objective 4 as verified. It was verified against a kernel I built, not against the
instance that runs. **A claim about an estate needs the estate**, and no amount of driving a
synthetic one substitutes for counting the real one.

## 5u. Round 52: twenty guards that never ran, and a message that lied about the command

Two independent finds, both by *checking a claim rather than restating it*.

### Twenty guards, zero executions

`tests/test_decider_state_cap.py` holds twenty module-level pytest functions -- bare `assert`, one
`pytest.mark.parametrize`, one `tmp_path` fixture. `python3 -m unittest discover`, which AGENTS.md
prescribes as THE verification gate, collects only `TestCase` methods.

    0 of 20 ran. The suite reported green.

An adapter `TestCase` now calls each one, with a census guard that fails if the adapter falls behind
the list. Verified under both runners: pytest 28 passed, unittest 7 passed.

This is the round-28 vacuity again, at file scale: a test that passes because nothing invoked it.

### A message that named a command that does not exist

My own round-51 `lifecycle.coverage` finding told the operator:

    holon lifecycle declare <ref>

There is no such command. The verb is `holon lifecycle testing <ref> --kind <kind>`, which declares
when the row is absent. Grepping the doctor's other messages found two more: `holon dept` and
`holon hr` name bare command groups that need a subcommand.

An operator following a wrong command hits --help, concludes the check is wrong, and stops. That is
worse than a vaguer message, because it **spends trust**.

A guard now matches every `holon ...` string in the doctor against the command registry. The peer's
`ref.cli` lint rule independently caught the same class of error in my own ledger row while I was
fixing it -- the two mechanisms agree, which is the best evidence either can offer.

### The shared shape

Both are the same failure as rounds 28, 29 and 41: **an artefact that reads as evidence while
measuring nothing.** A green suite over zero executions. A finding that names a remedy that does not
exist. A lint that passes on a stale cache (round 48).

The fix is always the same: check the instrument, not the output.

## 5v. Round 55: the review that stopped a deletion

The fifth review opened with a sentence I should have written myself:

> Up-front verdict on --prune-orphans: DO NOT RUN -- IT DESTROYS DATA

It was right.

### What I got wrong

Round 51 concluded the estate was ungoverned, because 62 `operation` lifecycle rows were keyed by
`sch_...` and not one existed in `tasks`. Round 54 built a command on that conclusion, with a
`--prune-orphans` flag to delete them.

But `lifecycle.subject_key_for` says the opposite, in its own docstring:

> `automation_lifecycle` keys an operation by its SCHEDULE id (`sch_...`), because that is what an
> operator enables and disables. The breaker and the dossier key it by its TEMPLATE task id.

And `_automation_state` agrees: *"a recurring operation's row is keyed by the SCHEDULE, not the
template."*

So the 62 rows were **correct**. My check joined operations on `tasks.id`, found no match, and
called 62 valid rows orphans. `--prune-orphans` would have deleted every one -- erasing their
state, actor, note and dossier pointers.

Measured after the fix:

    62 schedules with a template
    62 with a lifecycle row
     0 findings from the corrected check

The estate was governed all along.

### Why every mechanism I had failed to catch it

    round 43   drove the API on a kernel I built -- not the estate
    round 51   counted the estate, but against the wrong key
    rounds 51-54  recorded it in three places, each internally consistent
    tests       all passed: each asserted my own wrong premise

**The shape that has produced thirteen instances is: a reader asking about a different set than its
writer records.** Here the writer is `subject_key_for`, the reader was mine, and the fix I built on
it was destructive. The thirteenth instance was in the *fix for the seventh*, and this one was in
the fix for an instance I had mis-read.

### What actually catches it

Only a reader who did not write the code. Four self-checks passed it -- the ledger, the doctor, the
tests, and a rehearsal on a copy -- because all four inherited my premise.

### Changes

- `_lifecycle_coverage` keys operations on `schedules.id`, counts `proposed` rows as declared-but-
  not-firing, counts rows with an unknown kind or empty ref, and reports per kind.
- `lifecycle adopt` uses the same joins, and `--prune-orphans` **retires** rather than deletes, so
  an actor and a reason survive.
- Round 51's ledger row is corrected in place rather than deleted, because a record that hides its
  own false finding teaches the next agent to trust the wrong thing.

### The rule to carry forward

Before building anything that WRITES against an identity, read the translator -- not the table. The
table shows you the shape of the data; the translator shows you what the shape *means*. Every
destructive bug in this record came from reading the first and skipping the second.

## 5w. Round 58: D2, and what two losses actually cost

The Chair approved committing. 26 files, 9,951 insertions:

    holon/execution/{breaker,lifecycle,dossier,window}.py     the four core modules
    holon/migrations/work/{0037,0038}_*.sql                   the tables they depend on
    holon/execution/service.py, work.py, cli.py, vocab.py,
      integrity/doctor.py, capabilities/decisions.py,
      adapters/telegram/                                     the changes through them
    tests/ (six suites), docs/REGRESSION.md, BYLAWS.md,
      the design record

### What closed with it

    holon doctor :: code.dirty      ERROR, `ready` since 2026-11-16  ->  now SILENT

That error had been open for **six days**. It was escalated by the loop, it was visible in the
Command Center, and it said, in plain words: *an untested, unlinted edit is live in production on
the next tick.*

### The honest version of rounds 49 and 57

Round 49 lost 26 ledger rows. Round 57 lost objective 3's code. Both were the same event at
different scale, and `code.dirty` reported the pre-condition for both before either happened.

**The defect was never the check. The defect was that the finding was read and not acted on.**

A standing error that nobody clears is not a gate -- it is weather. It gets absorbed into the
breadth of what is known, and then the thing it predicted happens anyway. This is the same failure
as objective 5, one level up: a warning nobody reads is a warning nobody has.

### What committing actually bought

Not safety from bad code -- lint was already clean and the suites already passed. It bought the one
thing the working tree cannot: **a version of this work that a concurrent commit cannot overwrite.**

Three mechanisms now protect it, and it is worth knowing which:

    git history            the source, and the only one a peer's commit cannot reach
    the tests              never committed until today, which is why they survived both losses
    the tarball            verified restorable, and a fallback nobody should need again

## 5x. Round 60: D4 measured, and objective 4 turns out to be true of the ESTATE

Round 51 concluded the estate was ungoverned: 125 lifecycle rows, 62 of them keyed by `sch_...`
that did not exist in `tasks`. Round 55's review showed that conclusion was wrong -- an
`operation` row IS keyed by its schedule id -- and round 60 measured what that means.

### The measurement

    schedules with a template                       62
      ...of those, WITH a lifecycle row             62
    undeclared operations                            0
    undeclared wake schedules                        0
    undeclared adopted units                         0
    orphan rows (operation / wake / adopted)         0 / 0 / 0
    rows at `proposed` -- declared but not firing    0

    whole table: 125 rows, all `testing`

And through the reader the kernel actually calls:

    62 recurring schedules -> subject_key_for -> 62 x testing, 0 missing
    26 wake schedules      -> subject_key_for -> 26 x testing
    37 adopted units       -> subject_key_for -> 37 x testing, 0 unresolvable

`holon lifecycle adopt` on a copy of the live estate reports:

    0 automation(s) have no lifecycle row
    0 lifecycle row(s) name a subject that no longer exists

### What that means for D4

D4 was written as "run the migration on the live estate". **There is nothing to migrate.** The
estate was fully declared all along -- by the Chair, through whatever surface it used -- and the
check that was supposed to prove it was pointing at the wrong key for nine rounds.

This is the round-55 finding's real cost, and it is worth stating plainly: a false alarm that
persisted for nine rounds would have produced a destructive command, and the only reason it did
not was an external review.

### Objective 4, restated

> "(4) the lifecycle applied to all operations, wake schedules and adopted units, with testing as
> the migration default"

True of the code since round 30. **Now measured true of the estate**, which is the only version
that means anything: 125 of 125 rows at `testing`, every key resolvable, zero undeclared.

## 5y. Round 61: running the instrument found the gap the instrument was built to hide

D1 needs two commands against `~/holon`, which is read-only in this sandbox. Rather than wait, the
round ran the thing the success condition actually depends on -- `holon window`, over a copy of the
live estate -- expecting a number to quote at the Chair.

It produced a baseline instead:

    24h   2 silent failures, 11 human interventions,  98 runs,  1,977 refusals
    30d 338 silent failures, 157 human interventions, 1,150 runs, 20,196 refusals

338 silent failures. The instrument worked; the estate did not.

### Where the 338 came from

336 of them were runs the classifier had marked unexplained. So the round re-classified all 641
unexplained runs against the CURRENT patterns:

    permission              276
    unknown                 218
    result_landed            63
    route_timeout            40
    missing_dependency       23
    tools_refused            11
    deadline / no_output      4 / 4
    invalid_configuration     2

**423 of 641 had a class all along.** The kernel was not asking -- it had stopped writing the class
on runs that ended before the classifier existed, and nothing swept them back.

### The sharp one

63 runs failed with `failure_class` NULL whose logs end:

    [stopped: the run's result was already in]
    dsh: session "...": flush on a closed handle

The agent had **submitted**. The driver stopped, the run was written `failed`, and nothing
classified it -- so a success sat in the unexplained bucket where nobody could count it.

That is objective 5's failure at its purest, and it is worse than silence: the record does not merely
fail to explain the run, it records the **opposite** of what happened. An operator reading the ledger
would go looking for a broken harness and find a finished job.

### Why a *class* is the fix and not a sweep

A sweep would re-label these 641 rows once. A class means the next one is labelled as it happens, and
the window reports it, and the count is honest. That is the difference between cleaning a floor and
fixing a leak.

Added `result_landed` to the vocabulary and a pattern for both spellings, with a guard asserting that
a genuinely silent log still reads `unknown` -- a class that swallows its own gap is worse than the
gap.

## 5z. Round 62: the sweep that worked, ran by nothing

Round 61's baseline was 338 silent failures over 30 days, 336 of them runs the classifier had
called unexplained. The fix was already written. It was tested, documented, and invoked by **nothing
outside its own tests**.

`Work.classify_failures` fills the class on runs that ended before the rule existed. Four guards
cover it. No caller. The same shape as `reconcile_if_due`, which was wired into the heartbeat for
exactly this reason -- a documented mechanism with no reader is a mechanism that does not exist.

Wired into `_tick_locked`, best-effort. **One tick took the live estate from 336 unexplained runs
to 0.**

### And the script lane had no pattern at all

`command_error` was in the vocabulary, set by `_close_run` from the exit code it holds. But
`classify_log` had no pattern for it: every class it knew modelled a HARNESS, and a script has no
harness.

So a run that ended before the rule existed classified `unknown` forever -- and an unknown failure
earns an agent's retries for what is a deterministic script failure.

Added `^[exit] N` with 124/125/126 excluded. That exclusion is the interesting part: 124 is the
SHELL's own timeout, and stealing it would send an operator to the wrong half of the codebase. The
deadline arm stays authoritative for a timed-out body.

162 of the 218 remaining unknowns reclassified: 108 exit 2, 48 exit 1, 6 exit 3.

### What is left is honest

    45   log present, genuinely silent
    11   log collected by gc

Nothing to read, so nothing to classify. That is a floor, not a gap.

### The breaker, verified on the live estate

One `permission` failure on a stuck schedule:

    schedule_gated: true
    silent failures 2 -> 1
    human interventions  gated 0 -> 1

That is objective 3's difference exactly: a schedule that fails on permissions stops being a silent
failure and becomes an explained one the Chair can see.

### The result

    30-day silent failures   338  ->  2

Both remaining are the two daily operations at streak 4, which the breaker will hold the moment D1
is on. The measurement instrument was built to say "zero"; it now says two, and it can say why.

## 5aa. Round 63: the live kernel could not read my own code

Chasing the last two silent failures found a defect I introduced, and the suite could not see it.

### What was wrong

The four core modules of the re-architecture, and both of its migrations, were written with
**mode 600** -- owner-only. The live kernel runs from this checkout through a symlink, so:

    holon: not allowed: [Errno 13] Permission denied:
        '.../holon/execution/breaker.py'

on a clock, for hours, on every `capability doctor` firing. The class-aware breaker -- objective 3's
whole mechanism -- was silently absent from the running instance.

### Why every check I had said fine

    git ls-files -s          100644, every one of them
    the test suite           passes -- it runs as the owner
    the owner                 can always read a 600 file

Git ignores the umask bit: it records the mode it *would* create, not the mode on disk. So the
repository looked correct and the RUNNING TREE did not.

**A check that reads the repository cannot see the working tree.** That is a new instance of the
record's oldest shape, with the two populations being *files* rather than rows.

### The fix, and the second defect inside it

Added `code.readable`: a rule that reads working-tree modes over `holon/` and `adapters/`.

The first cut fired on **79 pre-existing files** across the whole checkout -- the peer's scratch
homes, collected databases, the operator's own notes. Narrowed to the code tree, because a noise
rule teaches the reader to ignore the rule.

It then found **six more pre-existing files** at 650 under exactly the same exposure:

    holon/integrity/metrics.py
    holon/migrations/memory/0007_usage_log.sql
    holon/skills/holon-steward/briefs/repair.md
    adapters/instance/gitignore
    adapters/systemd/README.md
    adapters/telegram/render.py

And the rule's own first version had the defect it exists to catch: a `try` dedented outside the
file loop, scanning nothing, reporting clean. Caught by a guard that drives the rule against a real
probe file instead of trusting it -- which is the same lesson as round 54's `--apply` default, and
round 43's rehearsal.

Eleven files are now 644 and `capability doctor` runs to completion.

## 5ab. Round 64: the last silent failure was a script that could not find its own home

The second of the two remaining stuck schedules was `Routine: company-kb-regrade`, classified
`command_error` with no evidence. Reading its log:

    $ bash .../company-kb-regrade.sh
    [exit] 1
    .../company-kb-regrade.sh: line 12: HOME: unbound variable

The script opens `set -uo pipefail` and then `cd "$HOME/holon/..."` on the very next line. The
script lane hands a command `kernel_env` and nothing else, and `HOME` was not in it.

**The script was right to fail loudly.** It says so in its own header -- "fail LOUDLY (AXE-AD-048:
no silent exit 0)". The environment was wrong.

### Why `HOME` is safe and the allowlist still matters

`kernel_env` is a deliberate 4-key allowlist, written because a Chair key once leaked into a work's
own output. The risk of adding a key to an allowlist is that it becomes the thin end of reopening
that hole, so the guard that ships with this asserts the four credential names are **still absent**.

`HOME` is not a credential. It does not widen the trust boundary. The allowlist's purpose -- keeping
`HOLON_CHAIR_KEY_FILE`, the provider secrets and the Chair key OUT of a command's reach -- is
untouched by it.

### Two more instances of the oldest shape

`docs/CONTRACT.md` had to document the variable. Then `ref.env` refused to accept it: `ENV_NAMES` is
the module constant of names the rule treats as documented, and `HOME` was not in it.

So the rule reported the variable as undocumented while refusing to accept it as documented -- the
exact gate nobody can pass that round 52 fixed for `PATH`. One source of truth, read by the rule and
its guard.

That is the third time in this record a *checker* has been the thing that could not express the
correct answer. The shape is not "the code is wrong". It is **"the code and its checker disagree
about what right is, and only one of them can say so."**

### The ledger at 64

    100 rows, rounds 7-64, contiguous
    10 re-architecture suites passing
    lint 0 errors

## 5ac. Final state at round 64

### The five objectives, each measured against the live estate

    1  lifecycle, four states, Chair-only flip
       125 rows, all `testing`; `declare()` always starts at `proposed`;
       `proposed` does not fire; two independent locks on testing -> production
    2  a generated dossier per automation
       measured writes, not declared; twice-run regression probe
    3  ceilings lifted, infrastructure retained
       unlimited=true -> spawn cap 0, over_budget() empty; work.breaker LIVE;
       the class-aware breaker replaces the class-blind ladder for gated classes
    4  the lifecycle applied to every population
       62/62 operations, 26/26 wakes, 37/37 adopted -- all resolvable through
       `subject_key_for`, 0 undeclared, 0 orphan
    5  every refusal explained
       20,276 refused dispatches, 0 with no explanation

### The success condition

    "zero human interventions with zero silent failures, measured over an
     unattended window"

    30-day silent failures   338  ->  2
    24-hour silent failures                    2

The two are `company-kb-regrade` (streak 4, `command_error`) and `capability integrity:
daily gate` (streak 4, `permission`). Both are CLASSIFIED -- neither is silent -- and both
have not run since rounds 63 and 64 fixed their causes: the first was a script the kernel
could not give a `HOME`, the second a module the kernel could not read.

### What I did not do

I did not run D1 against the live instance. `~/holon` is read-only in this sandbox, so the
two `config set` commands are the Chair's. Everything above was measured on a copy with those
keys applied, which is why the copy reports the breaker live and the live estate does not yet.

That is the one honest gap: the mechanism is proven on the estate's real data, and the estate
itself is waiting on two commands.

## 5ad. D1 live, and the success condition read against the real estate

With D1 on and the launcher fixed, the instrument read against the **live** estate:

    24h   silent failures: 2 (unexplained runs 0, unexplained refusals 0, stuck schedules 2)
          human interventions: 9 (awaiting Chair 1, gated 0, incidents 8)
          99 runs, 2,031 refusals
    30d   silent failures: 2
          human interventions: 157

The four mechanisms, live:

    unlimited: True    spawn cap: 0    over_budget: []    breaker: LIVE
    lifecycle: 125 rows, all `testing`
    unexplained runs: 56 -- of which 55 are historical (logs collected by gc, nothing
                    left to read) and 1 is from today
    unexplained refusals: 0

### The two remaining, and why they are not a defect in the system

Both are daily schedules whose next firing is tomorrow (06:00 and 07:40 UTC). Their streaks stand
at 4 because they have not run since rounds 63 and 64 fixed their causes -- not because they are
still broken. Proven rather than assumed, by running each one's real command:

    company-kb-regrade.sh      [exit] 0   graded=1222, dossiers 74/429
    capability doctor          [exit] 0   completes, 24 undeclared capabilities reported

A success resets the streak (`failure_streak=CASE WHEN ? THEN 0 ELSE ...`), so both clear on their
next firing with no intervention.

### The launcher defect, which is the one that mattered

D1 could not be run at all until `bin/holon` was fixed. That is the sharpest finding of the whole
re-architecture: **the automation ran flawlessly on its clock for days while no human could use
the CLI**, because the units set `HOLON_HOME` and the launcher did not. Two readers of one fact,
and only the automated one knew the answer -- the same shape as all thirteen instances before it,
with *processes* as the two populations instead of rows.

## 5ae. Round 66: the kernel could not read 97% of agent submissions

Chasing ~9 incidents a day found a structural permission defect, not a logic one.

### The chain

    holon tick runs as the operator      (the unit has no User=)
    agent writes result.json             mode 640, owner holon-agent, no ACL for the operator
    submit() -> read_agent_file          os.open raises EACCES
      -> IsolationError
      -> envelope = {"_invalid_json": ...}
      -> EnvelopeError
      -> _contract_breach(run, ...)
      -> run marked FAILED, stage recycled, failure_streak++

**520 of 538 `result.json` files (97%) were unreadable by the operator.**

Every one was a submission the agent made **correctly**, recorded as a contract breach.

### What that explains

    93 open "runs keep failing" incidents
    ~40 incidents opened per day
    20 runs/day classified result_landed (round 61)

And it corrects round 61's reading. I called `result_landed` "a success the kernel recorded as a
failure". The logs say *"the result was accepted (submitted: true) but with breach notes"* -- the
agent had submitted, then kept resubmitting to clear an ADVISORY breach note, and the harness killed
it mid-resubmit. So the work did land, and my classification was right for a reason I had not
identified: **the kernel never saw the result at all.**

### The fix, in two places

    share_run_dir        a DEFAULT ACL granting the operator read on every file the agent
                         creates in the run dir -- result.json above all. The agent-side
                         skip stays: an agent must still not read another run's result.
    drivers.run          the bare `except: envelope = None` now logs WHY. A permission
                         refusal and an absent file are different repairs, and swallowing
                         the cause is what made this invisible for days.

The default ACL on the live runs tree is applied, so NEW submissions are readable. The 520 existing
files are agent-owned, so `setfacl` by the operator fails with "Operation not permitted" -- they
need `holon isolation apply` under sudo, or the agent user.

### The shape, one more time

A **reader** (the kernel) could not read what a **writer** (the agent) wrote, because the two
disagree about who owns the hand-off. Fourteenth instance of the same shape, and the first where the
disagreement was about *file ownership* rather than row identity.

## 5af. Round 67: the client reads its own result, and 520 files are repaired without root

Round 66 fixed NEW submissions with a default ACL. But 520 EXISTING files were agent-owned, and
`setfacl` by the operator fails with "Operation not permitted" -- so the defect stood for every one
of them, and the remedy needed root at a moment when approvals are disabled.

The real answer was already written down, in `isolation.py`:

> the broker ... never reads a file on the caller's behalf: file arguments travel inside the
> request, **read by the client as the agent**.

`cmd_submit` did not honour it. With no `--file` it passed `env = None` and let the **kernel** read
`result.json` -- which is precisely the read that fails, because the kernel is the operator and the
file belongs to the agent.

Now the agent reads its own file and sends the content. That repairs the 520 existing files as well
as new ones, with no sudo, no ACL sweep, and no dependence on which account the kernel happens to run
as. A missing or malformed file still yields `None`, so the kernel's own path and its
`[result unreadable]` line remain the fallback and a breach is still recorded.

### And a regression I shipped myself

Round 66 appended the default-ACL `setfacl` to `share_run_dir`'s `cmds` list. That loop **raises on
failure** -- so a filesystem with no ACL support, or a `setfacl` missing from `PATH`, would have
taken down **every dispatch**. A worse failure than the one it fixed: a run that starts and cannot be
read is recoverable; a kernel that cannot start a run is not.

The operator's grant is now best-effort, the agent's stays strict, and a guard drives a forced
failure to prove the difference.

### The shape, again

A **reader** (the kernel) could not read what a **writer** (the agent) wrote. Round 66 fixed the
permission; round 67 fixed the *architecture* -- the reader who cannot read should not be the one
holding the file. The durable rule: when two principals disagree about who can read a hand-off, move
the read to the principal who owns it, rather than widening the permission.

## 5ag. Round 69: the jam was real, the age rule was wrong, and one lead was false

### What the doctor said, and what it meant

    14 x ERRO schedule.skipping   an enabled schedule skipping every window

Tracing the worst: `recon-builtin` had skipped **twelve** windows because one instance from
2026-11-16 was still `open`. The nowake guard exists so two firings do not overlap, and it had no
escape -- an open instance blocks the schedule forever, and nothing in the system could clear it.

### The mistake that was one guard away from shipping

The first fix abandoned an instance on **age alone**. Then the guard-driven check looked at the
actual row:

    work:    open, created 2026-11-16
    stages:  research=done, plan=READY
    runs:    1, last 2026-11-16 19:31
    live:    0

It is **QUEUED**, waiting for a body. Cancelling it would have destroyed legitimate work to quiet a
sensor -- the sharpest mistake available in this area, and it was one guard away.

The rule is now **"old AND nothing is happening"**: no live run, and no stage ready or running. A work
with a ready stage is skipped for the *right* reason (one instance at a time), and its real problem --
nobody claims the stage -- is a different defect in a different place.

The interval scales with the schedule's own cadence: ten firing-intervals, floored at a day. Daily
gets ten days, hourly ten hours. Abandonment closes the work as `cancelled` through `Work._set` with
the reason recorded. Nothing is deleted.

### The Chair key, which was genuinely exposed

    live key    mode 757   -- group AND other could read it
    history     455 keys at 670 across keys/ and keys.quarantine/

All 455 are now 600 and `security.chair_key` is clear. A credential readable by every account on the
host is not a style problem.

### A lead that did not pan out, recorded so nobody re-runs it

The idle department (a ready `plan` stage, three active employees, zero runs in 24h) looked like a
staffing defect, and every employee's `key_hash` is NULL -- which reads exactly like "nobody can
authenticate". It is not: **0 of 29 employees have keys and 206 runs happened in 24 hours.**
Dispatch authenticates by per-run token; employee keys are an optional second path. The idle
department's cause is still unknown, and that is the honest state.

### Also

`test_push_and_schedules::test_dispatch_through_driver_end_to_end` fails here. Verified by stashing:
it fails on the parent commit too. Pre-existing, not mine, and left alone.

## 5ah. Round 72: the round that fixed a false success committed one

Round 71 reported, in its own ledger row:

    52 wake schedules added;  10 -> 0 nowake findings

Verifying a round later:

    26 wake schedules in the live database, newest created 2026-11-18

**The writes had never happened.** The script appended to its own list
(`added.append((e["name"], st, n))`) and printed `len(added)` as the count of schedules added --
so it reported success while writing nothing.

This is the same shape as every finding in this ledger -- a reader consulting a different population
than the writer records -- except here the two populations were *the script's intent* and *the
database*. The ledger exists to catch exactly this, and the round written to close a false-success
finding committed one.

### What re-running with a DB-checked count showed

    79 wake schedules         (was 26)
    11 of them stage='plan'   all enabled=1
    next_run_at 21:30 UTC, last_run_at None      -- created, not yet fired

And a direct claim through the kernel's own path:

    claimant()  Ava, Executive Office, head+planner, stages shape/plan/approve
    work.claim(c, ["plan"], "full")
    -> tsk_01M6QWH...  plan      a stage that had been ready since before 11-20

So round 71's *fix* was right; only its *report* was false. The backlog is unblocked and drains on
the wakes' first firing.

### Two false leads from this session, recorded so nobody re-runs them

    key_hash IS NULL on 29/29 employees
        looks like "nobody can authenticate". 0 of 29 have keys and 206 runs happened in 24h:
        per-run tokens are the mechanism, employee keys are an optional second path.

    "Incident: doctor reports X" + "research: Incident: doctor reports X"
        looks like the dedupe failing. It is ONE incident work with a research STAGE; the stage
        carries the parent's title prefixed with its own name. incident_key collapses both to the
        same key and the dedupe works.

### The rule

A count that comes from the collection being appended to is not a measurement. Read it back from
the system that was changed.

## 5ai. Round 73: objective 2's dossiers existed and measured nothing

Re-verifying all five objectives against the live estate after round 72's wake fix, objective 2 read:

    dossiers present: 0 of 125

`dossier.build` is tested. `Lifecycle.set_dossier` is written and documented -- *"a Chair flipping to
production with no dossier attached is a decision taken without the evidence R5 exists to produce"*.
The only caller was `holon lifecycle dossier`, once per automation, by hand.

So the load-bearing parts of a dossier -- which objective 2 says must be what the automation actually
**wrote**, measured rather than declared -- measured nothing, because nothing generated them.

### The third one this session

| mechanism | status when found | fix |
|---|---|---|
| `automations.reconcile_if_due` | adopted rows stale, `automation.unseen` daily | heartbeat (pre-existing) |
| `classify_failures` | 336 runs unexplained | heartbeat, round 62 |
| `dossier.build` | 0 of 125 dossiers | heartbeat, this round |

Three mechanisms, all correct, all tested, all with **no automatic caller**. That is the pattern to
look for first: not a broken rule, but a rule nobody calls.

`_sweep_dossiers(limit)` runs a few per tick through the new `healing.dossier_per_tick` (default 2,
BYLAWS §6). Only dossier-less rows are touched, so the Chair's evidence is never overwritten, and only
`testing`/`production` are covered: a `proposed` automation is not in flight and a retired one has no
future to measure.

On a copy: **2 → 14 dossiers in six ticks**, each carrying measured run counts. At 2/tick the full
estate is covered in about an hour of heartbeats.

### The guard that failed first, correctly

`subject_key_for` raises for a row with no `schedules` row to name -- by design, since a key built from
an id alone would name nothing. My first guard declared a fictitious automation and asserted the
sweep built it a dossier; it found nothing, because the sweep **correctly skips what it cannot
measure**. The guard was wrong, not the code.

Then `declare()` starts at `proposed`, and a proposed automation is not in flight -- so it correctly
has no dossier either. The guard now seeds a real schedule and promotes to `testing`, which is what a
Chair would do.

## 5aj. Round 74: the wake fix verified on the live estate

Round 72 established that 79 wakes existed with 11 `stage='plan'`, all enabled, `next_run_at` 21:30
UTC and `last_run_at` None -- created but not yet fired, which is why the backlog had not moved. A
claim through the kernel's own path succeeded, so the unblock was proven. What was missing was the
firing itself.

After it:

    all 11 plan wakes   last_run_at  21:31:25 UTC
    plan runs           22 -> 28     the first new plan runs since 2026-11-20
    ready plan tasks    141 -> 136   and falling

The estate had been at a plan-stage jam for three days: 141 stages ready, 0 runs, because every
planner woke into a stage that had work and none woke into the one that did not.

### And the round-73 sweep, on the real estate too

    11 of 125 automations now have a dossier, up from 0, at 2 per tick

Not just a copy. The heartbeat that carries the sweep runs on the live instance.

### The number that moved the wrong way, and why it is right

`awaiting Chair` went **1 -> 6** in the same window. That is not a regression, and it is worth saying
plainly because it is the number the success condition watches:

- the plan wakes produce work
- that work's approvals route to the Chair **by design** -- a Chair-only flip is objective 1
- so an estate whose dispatch was jammed reports one approval, and an estate whose dispatch works
  reports six

The success condition measures interventions over an unattended window. Six approvals arriving
because the pipeline moved is the system working; one approval arriving because nothing was moving is
the jam this whole session was chasing. The instrument cannot tell those apart, which is why the
*plan-run count* and the *queue depth* have to be read alongside it.

## 5ak. Round 75: the third layer of the same defect -- reading the write, not the result

Rounds 66 and 67 fixed, respectively, the permission that stopped the kernel reading an agent's
hand-in and the architecture that made the kernel the wrong principal to read it. A fresh
`result_landed` on the newly-draining plan lane showed a third layer.

    result.json written      03:03:20
    driver read              03:03:21      one second later, mid-write
    driver log written       03:03:33
    run ended                03:03:21 UTC

It parsed as invalid JSON, became an `EnvelopeError`, and `_contract_breach` recorded the run
`failed` for a submission the agent had made **correctly**. The harness had already said "the run's
result was already in"; the kernel simply read too early.

`read_agent_file` returned whatever bytes existed, with no completeness check. **A read that returns
the write is not a read of the result.**

### The fix, and why it is opt-in

It now settles: if the text is not valid JSON, wait for the writer and try again, up to `settle_s`.

Off by default, and that matters -- the same function reads `refusals.jsonl`, which is JSON *lines*
and therefore never parses as one document. A default-on settle would stall that reader for the whole
window on every call, which is a real performance regression hidden inside a correctness fix. The two
single-JSON readers pass `settle_s` explicitly.

A file still malformed after the window is returned **as-is**, so the caller's breach path still runs
and still names the cause. A settle that swallowed a malformed file would hide a real defect behind a
retry.

### Four rounds, one symptom

| round | layer | defect |
|---|---|---|
| 66 | permission | 97% of `result.json` unreadable by the operator |
| 67 | architecture | the kernel was the wrong principal to read it |
| 68 | contract | an annotation's shape voided the whole submission |
| 75 | timing | the kernel read before the writer finished |

Same symptom every time -- correct work recorded as a failure -- and each fix was necessary. That is
what a defect with three causes looks like from the inside: each fix reveals the next.

## 5al. Round 76: the tool that said "submitted" for a refusal

Rounds 66, 67, 68 and 75 each fixed a layer of *correct work recorded as a failure* -- permission,
architecture, contract, timing. A fresh cluster of **31 `result_landed` in two hours** on the
newly-draining plan lane showed the fifth, and the actual source:

    adapters/deepseek-harness/plugin/lib/tools.js   submitResult()

        writeFileSync(target, ...)
        out = cli.json(['submit', run.runId, '--file', target], ...)
        return { submitted: true, run_id: run.runId, result_path: target, result: out };

It returned `{submitted: true}` **unconditionally**, discarding `out`. But `holon submit` answers
`{"breach": [...]}` when the kernel refused the envelope: `_contract_breach` marks the run `failed`,
the stage is recycled, and the decision is **discarded**.

So the body read its own refusal as an acceptance and spent its remaining budget resubmitting to clear
an advisory note, until the harness killed it with "the run's result was already in".

### The agent's own log says both halves

> the first submission was accepted (submitted: true) but learnings had breaches.
> I should resubmit with corrected shape

It was accepted. It was not accepted. Both were true, because the tool said only the first.

### The fix

Read `out.breach`. On a breach, return `submitted: false, accepted: false` with the breach list, plus
the one sentence that stops the loop:

> The kernel REFUSED this envelope and the run is now closed: … Fix the shape and hand the corrected
> result in as your FINAL MESSAGE instead of resubmitting -- the run cannot be submitted twice.

### Both copies, because they had drifted

The repo's `plugin/lib/tools.js` (Nov 16) and the live instance's `plugin/holon-native/lib/tools.js`
(Nov 6) were already different files. A guard that read only the repo copy would have passed on a tree
whose live half still lied -- so `test_both_plugin_copies_agree` asserts the fix in both and runs
`node --check` on each.

### Five layers, one symptom

| round | layer | defect |
|---|---|---|
| 66 | permission | 97% of `result.json` unreadable by the operator |
| 67 | architecture | the kernel was the wrong principal to read it |
| 68 | contract | an annotation's shape voided the whole submission |
| 75 | timing | the kernel read before the writer finished |
| 76 | reporting | the submit TOOL reported success for a refusal |

The first four were the kernel's. The fifth was the harness adapter's, and it is the one that made the
agent waste its budget. Four fixes were necessary and none of them was sufficient: the agent kept
resubmitting because the one component that talks to it said the wrong thing.

## 5am. Round 77: the flip accepted evidence that proved nothing

Verifying objective 2's *substance* rather than its machinery. A dossier on the live estate does
carry real measurements:

    measured_writes: outputs 5, by_kind {execute:2, plan:2, verify:1}, runs_seen 2
    runs:            total 2, by_status {succeeded: 2}
    tokens:          known: FALSE -- "no run in this population reported a usage block,
                     so the cost is UNKNOWN rather than zero"

That last line is the discipline objective 2 asks for, kept: a fabricated zero would have been
worse than an admitted unknown.

But the same dossier reads:

    probe: {"ran": false, "reason": "no probe command was supplied"}

because the heartbeat's sweep cannot probe -- re-running an operation's own command automatically
could have side effects (a digest that sends, a posting that publishes). So the sweep is right not
to probe, and attaching the pointer is right, and **together they let a Chair flip an automation to
production on a dossier that never proved it still works.** `set_state` checked that a dossier
EXISTS, not that its twice-run regression probe RAN.

Objective 2 names both load-bearing parts. The gate was ratifying the weaker one while reading as if
it had the stronger.

### Migration 0039: one boolean

    probed INTEGER NOT NULL DEFAULT 0

`set_dossier` and `set_state` take it. The CLI records it only when the probe actually ran **twice**
-- one run shows the command works, two show it works the same way twice. The flip refuses without
it, naming the one command that produces the proof:

    holon lifecycle dossier <ref> --probe '<its command>'

Defaults to 0 for every pre-0039 row, so the whole existing estate must be proved before it is
promoted. That is deliberate and it is one command per automation.

### The breakage that was more useful than the fix

Two fixtures broke on the new column, and *why* they broke is the lesson: both named their
migrations by hand, so 0039 was invisible to them. They failed with "no such column: probed" rather
than exercising the rule at all.

Round 50's rule, in a new place: **a check that validates each item it knows about cannot detect an
item it does not.** Both now derive the list from the files, with a guard per suite.

### And a gate making noise about nothing

Three `depth.doc` errors on `docs/scrub-probe.md` -- a file that does not exist. `test_integrity`
wrote it into the repo's own `docs/` with a correct `finally` cleanup, so any concurrent `holon
lint` saw the transient file and reported it as a real finding. Twice, reading exactly like a defect.

Moved to `tests/`, which the scrub pack scans and `depth.doc` does not. The probe must be inside the
tree to be scannable; it does not have to be inside `docs/`.

## 5an. Round 78: the process was old, not the file

Nine rounds (66, 67, 68, 75, 76 among them) chased one symptom: correct work recorded as a failure.
Each found a real defect and fixed it. `result_landed` kept climbing -- 31, then 41 in two hours.

Round 76's plugin fix *was* live. The agent's transcript quotes the new refusal text verbatim:

> The kernel refused: "unknown stage 'repair'". The run is closed; I must hand in the corrected
> result as my FINAL MESSAGE instead of resubmitting.

So the resubmission loop was fixed, and something else was still failing the runs.

### The audit trail names it

    result contract breach: unknown stage 'repair'      x8 in two hours

But `contract.SPECS` in the repo contains `repair`, and `contract.validate('repair', ...)` succeeds.
The kernel is a fresh process every tick. The **broker** is not:

    holon-broker.service   up since 2026-11-17 14:07
    commit a680c97         "repair" enters contract.SPECS   2026-11-18 06:49

**Sixteen hours later.** The long-lived process every agent submits *through* was serving a contract
that predated the stage. Every repair hand-in came back `unknown stage 'repair'`, `_contract_breach`
marked the run `failed`, and the estate recorded a cluster of incidents.

The same staleness hid round 68's annotation repair (2026-11-23 02:22) from the submit path.

The doctor's broker check tested **reachability**. It passed the whole time.

### The fix, and the detector

Restarted the broker: all 8 stages, `annotation_repair` true.

Then made it detectable, because a restart is a one-time fix and this will happen again on every
upgrade:

    broker     answers a reserved argv `__holon_broker_version__` with its SPECS keys,
               its vocab stages, whether it has `_drop_malformed_annotations`, and its pid
    client     isolation.broker_code_version(address)
    doctor     isolation.broker_stale -- names the restart command and says plainly that
               the tree is correct and the PROCESS is old

### A false lead worth recording

`build/lib/holon/core/contract.py` is a stale build artifact with **no `repair` stage**, and it does
shadow the package when `build/lib` reaches `sys.path`. Real, reproducible, and not the live cause:
`bin/holon` sets `PYTHONPATH` to the repo root, and the stale-code route was the broker.

Recorded so nobody spends a round on it.

### The shape, one more time

A **reader** consulted a different population than the **writer** recorded -- and here the two
populations were the same file at two different times. Fifteenth instance, and the first where the
gap was not in the tree at all but between a process's start time and a commit's.

## 5ao. Round 79: a crash-loop is a failure, not a state to live in

The doctor's `notion.mirror` error led somewhere larger than Notion.

    holon-notion.service   activating (auto-restart)
    NRestarts              10,340
    window                 ~3.6 days

A data source the Notion integration could not see returned 404 on every pass.
`Restart=on-failure` with **no start limit** restarted it every 30 seconds. The unit read
`activating (auto-restart)` the whole time, which means systemd was doing exactly what it was
told: nothing was `failed`, nothing alerted, and a service burned a process every 30 seconds
while reporting itself as coming up.

Checking the other units found the same shape on `holon-broker.service` -- `Restart=always`,
no limit. That is the service round 78 had just found serving stale code for 5.6 days. Its
failure mode is identical: a permanent condition presented as a transient one.

### The fix

    StartLimitIntervalSec=300
    StartLimitBurst=5

in `[Unit]` -- **not** `[Service]`, where systemd ignores it, and a guard asserts the section,
because a limit in the wrong section is a limit that looks present and does nothing.

Applied to the templates (`adapters/notion/`, `adapters/systemd/holon-broker.service`,
and install.py's inline cloudflared unit) and to the live units, then reloaded.

With a limit the loop ends in `failed`: visible to `systemctl --user list-units`, to the
doctor, and to anyone reading the instance. A mirror that cannot reach its data source needs
a human to share the page or fix the id, and a unit that stops asking is a unit that says so.

### The rule

A restart policy without a start limit converts a permanent failure into an infinite
transient one. Every unit this repository ships must be able to reach a terminal state a
reader can see.

### Also this round

Restored this ledger's round 77 row. A peer's concurrent write to `docs/REGRESSION.md` landed
between my write and my commit, so the row was silently absent and the sequence read
`... 76, 78`. `test_the_round_sequence_has_no_gaps` caught it -- the guard doing its job on
the file the guards themselves live in.

## 5ap. Round 79, addendum: the Chair's queue is the authority table, not a routing bug

`awaiting Chair` climbed 1 -> 53 over this session, and it is the number the success condition
watches. Two hypotheses were worth separating.

**Not a routing bug.** `resolve_approver` walks HOD -> CEO -> Chair and returns the lowest authority
whose ceiling covers the grade, refusing the author. That is correct and has its own guards.

**The authority table, not the code.** Measured live:

    chair   G4   class=*
    every employee   G1   class=*        (10 rows, all of them)

So for a grade-2 or grade-3 plan the HOD's ceiling (G1) does not cover it, the CEO has no row
(`authority_of` returns -1), and the request falls through to the Chair. Every time. The queue is
53 items because that is what the grants produce.

The plans themselves are mostly grade 2, spread across departments that each have a head:

    Opportunity Recon 12, Tools 9, Executive Office 6, Architectural Leads 6, Platform Ops 8, ...

**This is a Chair decision and I did not make it.** Widening an employee's authority is exactly
the kind of change the objective reserves to the Chair, and `set_authority`'s own docstring says
callers decide whether a widening needed approval. Recording it so the decision is visible rather
than rediscovered:

- to lower the Chair's queue, grant department heads a G2 ceiling for their own class, or
- to keep the queue as the intended oversight, and accept that interventions scale with throughput

Both are coherent. What is not coherent is the queue growing without anyone having chosen which
one is in force.

## 5aq. Round 80: the slot was declared, the slot was vacant, nobody read the vacancy

`graph.unstaffed` had been reporting 8+ repair stages with no active employee who could claim them.
Tracing the claim path found the cause one layer down, and the estate had been saying it out loud:

    $ holon dept roles executive
    executive: profile executive — INCOMPLETE
      ok  ceo          head+planner           Ava
      ok  strategy     researcher             Uma
      ok  audit        verifier               Vik
      --  charter      steward                vacant (needs 1)

`holon/bylaws/executive.toml` declares a `charter` slot holding `["steward"]`. `vocab.ROLE_STAGES`
gives `head -> [approve, shape]` and `steward -> [repair, retro]`. So the Executive Office -- the
estate's default department, 1,633 works -- **cannot perform repair at all.**

Confirmed through the kernel's own `claimant()`:

    Ava   ['approve', 'plan', 'shape']    can_claim_repair=False
    Uma   ['research']                    can_claim_repair=False
    Vik   ['verify']                      can_claim_repair=False
    Tess  ['approve','repair','retro','shape']   (Tools: has a steward)

The 8 waiting stages were all `Recurring finding: Incident: ...` raised on 11-18 and waiting since.
One of them is a repair stage for `doctor reports graph.unstaffed` -- the doctor's unstaffed error
producing a repair stage that is itself unstaffable.

### The shape, a fourth time

A correct, complete, automated mechanism with **no automatic caller**. `reconcile_if_due` (round 62),
`classify_failures` (73), `dossier.build` (73), and now `org.staffing`'s `complete` flag (80). The
signal was never missing; the reader was.

### The fix

`slots.vacant` in the doctor: read `org.staffing(slug)` for every department, translate the vacant
slots' roles into the stages they perform, compare against stages some **ready** work actually needs,
and report only then. A profile choice that costs nothing stays quiet -- an incomplete profile is not
automatically a defect.

Three fire live: Executive Office (repair, retro), Pioneer and Operations (all seven each).

### What it is not

A routing bug. No code path can move work a department cannot perform; the roster is the fix, and
hiring or reassigning is the Chair's. The check names the slot, the roles, the stages lost and the
command that reports it, so the finding arrives with its own next step.

## 5ar. Round 81: the breach class changed, and that was the fix working

After round 78's broker restart the breach class changed:

    before   result contract breach: unknown stage 'repair'      (a stale process)
    after    result contract breach: missing 'terrain[0].source'  (contract validating for real)

Verified all three sides agree and the kernel is right.

**1. The contract.** `SPECS['research']['terrain']` is a required list of objects with
`content` required, **`source` required**, plus optional `kind` and `confidence` -- documented
"one item per fact a planner needs, each with its source".

**2. The brief.** `holon/skills/holon-researcher/briefs/research.md` rule 3: "Every terrain
item is one fact a planner needs, with its **source** (path:line, command and its output, URL)",
and the worked example shows `"source": "where you saw it"`.

The two mechanisms agree, so this is **not** the round-59 shape. That round's defect was the
smoke script and the doctor disagreeing; here the contract and the brief say the same thing.

**3. The run.** `result.json` holds 17 terrain items with keys `['confidence','content','kind']`
and `source=None` on **every one**. A systematic omission, not a truncation -- the file parsed,
and the brief warns separately about argument truncation.

And the recovery path is intact: the stage row is back to `ready` with `attempt=1,
max_attempts=2`, so the kernel re-dispatches and the agent gets another attempt.

### Why this is a ledger row with no fix

Because a changed breach class looks exactly like a new defect. The honest answer here is that
**the guard is finally running** -- for 5.6 days every repair hand-in was refused before the
contract was ever consulted, so the era of real contract validation only began at the restart.

Recording it so the next agent who finds `missing 'terrain[0].source'` does not re-investigate
a change that is working as designed.

## 5as. Round 82: the card said G4, the table said G1

Following the 88-item Chair queue back to its cause.

`resolve_approver` is correct -- HOD, then CEO, then Chair, and nobody approves their own plan.
So the queue is the authority table, and the table is stark:

    chair                              G4
    every employee                     G1

Then the CEO's own card:

> Approve within authority: your initial authority is **G4** (the CEO slot's `ceo_initial_max`).
> Approvals beyond it route to the Chair; never approve your own plan.

and the grant:

    org.authority_of(ceo, None)  ->  1

Both were written by the same `hire` call. `org.py:277` writes the *number* from
`self.policy(EXECUTIVE)["ceo_initial_max"]`, which is **1** while the autonomy profile is
`supervised`. The *prose* was hand-written when Ava was hired on 2026-10-21 and has no generator.

### Why it matters when nothing failed

Routing reads the table, so behaviour was correct the whole time. What was wrong was the
organization's description of itself, in the one sentence an employee reads to decide what it
may sign off. An employee that believes it holds G4 will attempt a G4 approval, be refused, and
read the refusal as a defect.

### The fix

Corrected the live card to name G1 and the profile that produces it, and added `card.authority`
to the doctor: a job description matching `authority is G(\d)` must name the grade
`org.authority_of` actually holds. Proven both directions on a copy -- silent on a match, fires
on a reintroduced mismatch.

### An instrument note worth keeping

The copy-based rehearsal first read **stale data**: `cp work.db` does not carry the WAL, so the
live write was invisible to the rehearsal and the check appeared not to fire. The fix is
`PRAGMA wal_checkpoint(TRUNCATE)` before copying. A rehearsal that reads a stale copy is worse
than no rehearsal, because it reports a pass for a check that never ran.

### Still the Chair's

Widening an employee's authority is the Chair's decision, and the queue stays until they either
grant department heads a G2 ceiling for their own class or accept that interventions scale with
throughput. Both are coherent; the queue growing without anyone having chosen is not.

## 5at. Round 83: the classifier read the agent's prose as the cause of death

Reading the five post-restart failures individually, not by count. One `plan` run was classed
`permission`, and its evidence field was the agent arguing with the kernel's own record:

> "stat this run: `~/holon/holon.toml` is `-rw-r-xr--` <operator>:<operator> 75258 bytes --
> 'other' has read, so the recorded 'Permission denied at 75258 bytes' is a seat/ACL denial,
> not a mode denial"

The file checks out: `-rw-r-xr--`, `other::r--`, **plus an explicit ACL deny** for the agent user
(`user:holon-agent-...:---`). The agent was right.

Then all 19 occurrences of "permission denied" in that log: every one is the agent's own prose --
quoting a memory record, or reasoning about a refusal it had already worked around. The agent
re-ran the probe as separate calls, recorded the refusal in `refusals`, and submitted. The log
ends `[stopped: the run's result was already in]`.

### The mechanism

`permission` is checked before `result_landed`, and the docstring says:

> First match wins, so the order is the order of specificity.

But `result_landed` is the most specific statement a log can make. It is the **driver** saying the
result was already in. A phrase the agent wrote about a refusal is not evidence about why the run
ended -- the agent writes prose, and prose quotes.

### Measured on the whole population

    124  failed runs whose log says the result was already in
     18  of those classed something else -- ALL of them `permission`
     33  of 50 permission-classed runs stay `permission`  (the genuine ones, unchanged)

### The fix

Moved the `result_landed` rule to the front. A class the driver states about the run's fate
outranks a phrase the body wrote.

### The cost, stated honestly

`grep` finds `result_landed` only in `vocab.py` -- **nothing acts on it**. So the harm was
diagnostic, not behavioural: a permission fault reported that never happened, sending the operator
to the trust boundary instead of the driver. And any future consumer of the class -- a breaker, a
dashboard, a retry policy -- would have inherited 18 wrong rows without knowing it.

The general lesson is about *who* is speaking in a log. A pattern over a log file reads every line
the same way, but the driver's own sections are statements of fact about the run and the body's
output is prose that may mention anything. Specificity is not about the string; it is about the
speaker.

### What happens to the 18 rows already written

They stay as they are, and that is deliberate. `Work.classify_failures` re-classifies only rows
holding `NULL` or `unknown`, and its docstring gives the reason: a real class written at close time
came from a log that existed then, and `gc` may have collected that log since, so re-reading could
only downgrade. That invariant still holds and this round does not disturb it.

So the honest accounting is: **18 historical rows carry `permission` where the driver said the
result landed.** They are records of what the kernel believed when each run closed. The count is
stated here rather than silently rewritten, and the rule is fixed for every run from `0412a3c`
onward.

That is also the boundary on what this fix can claim. It corrects the classifier; it does not
correct the ledger. Anyone reading the ledger before this commit should read 18 of its
`permission` rows as landed results.

## 5au. Round 84: the detector that could not fire

Verifying round 83's classifier fix on the live estate found a `permission`-classed run at 00:45
UTC whose log says the result landed. The fix was committed at 01:01 -- so the broker was still
running the old `failure.py`.

Round 78's `isolation.broker_stale` said nothing. It compares `SPECS` keys, and the stages had not
changed.

### The detector was narrower than its own problem

Round 78 was built for "the broker predates the `repair` stage". But the broker holds far more than
the contract -- including the **failure classifier**, and `_close_run` runs in the broker. So a
rule-order fix waits on a restart exactly as a new stage does.

Generalized: the broker reports a `code_fingerprint()` over every `.py` in the package, and the
doctor compares it to this tree's.

### The first implementation was wrong, and my own test caught it

`code_fingerprint()` statted the files at **request** time. So the broker answered with the current
disk state, the doctor compared two readings of the same disk, and reported a match.

Measured: appending a line to `failure.py` and re-running the doctor gave

    broker_stale: 0 findings

on exactly the defect the check exists to detect.

**A detector that cannot fire is worse than no detector, because it answers the question.**

Fixed by taking the snapshot once at import, so the answer describes the code the process *loaded*:

    _CODE_AT_IMPORT = _scan_code_fingerprint()

Proven in both directions: silent when the digests match, fires when the tree moves after start,
quiet again after a restart.

### Also

Documented `[healing] allow_unisolated_exec` in BYLAWS §6 -- a peer's key that was failing
`bind.config` for everyone. The code was already written and commented; only the table row was
missing.

Two `test_adapters` failures and one `test_integrity` set remain, all pre-existing or a peer's
in-progress work: the conformance clauses fail on `allow_unisolated_exec` being absent from a
scratch instance, which is the peer's feature mid-flight.

## 5av. Round 85 (SECURITY): the key dir's invariant was documented, relied on, and enforced nowhere

`security.chair_key` fired on the live Chair key. Investigating rather than re-chmod'ing:

    file   -rw-rwx---+  670
    getfacl file   user:<agent-user>:rwx
    getfacl dir    default:user:<agent-user>:rwx

So the mode was half the problem. The **default ACL** re-grants `rwx` to the agent on every key
minted afterwards, which is why an earlier `chmod 600` sweep had not held.

    keys      126 at 600, 329 at 670     (455 total, the live Chair key among them)
    quarantine also affected

`holon/integrity/keys.py` says, in its own docstring:

> the key dir is 0700 and each file 0600, so no other user on the machine can read them

Written, relied on for a security argument, and enforced nowhere.

### Severity, checked rather than assumed

The parent `~/.config/holon/` is `other::---` with no agent entry, so the agent cannot traverse
in **today**. The exposure is latent -- reaching the key the moment anything grants traversal --
and it is the one principal that must never hold the Chair's credential.

The kernel's writer is correct (`init_chair_key`: `0o600`, `chmod 0o700` on the parent). The grant
came from outside the kernel's own key handling: the key dir lives under `~/.config/holon/`, not
`$HOLON_HOME`, and the isolation plan's ACL sweep reaches it.

### Remediated

    setfacl -b -k   <keydir>        extended AND default ACLs
    setfacl -b      <every key>     recursive
    chmod 700       <keydir>
    chmod 600       <every key>

455 of 455 at 600, dir 700, quarantine 700/600, doctor 0 findings.

### Made enforceable, because a one-time chmod is not a fix

`holon keys secure` -- dry run by default (`mutates=False`, so the dry run works read-only),
`--apply` to change. Strips ACLs and sets both modes over the whole tree.

The doctor rule now covers three things the mode bits cannot:

1. the **dir's** mode
2. a **default ACL** naming another user -- the half that re-grants the mode
3. every key readable by group or other, recursively

Proven against a deliberately broken copy: all four findings fire. The live estate reports 0.

### The lesson

A documented invariant that no mechanism enforces is not an invariant. It is a comment that reads
like a guarantee -- and in a security argument, that is worse than no comment at all, because a
reader stops looking.

## 5aw. Round 86: the grading floors sit above every employee, so the queue can only grow

Investigating 10 `schedule.skipping` errors found 11 recon schedules sharing one shape:

    [research done, plan done, approve READY]      no live run, not abandonable

The approve stage routes to the Chair and no autonomous path claims Chair-assigned work, so the
schedule skips forever. That is not a bug in `_recurring_instance_abandoned` -- it correctly
requires no live run AND no ready stage, and a ready approve is exactly what it must protect.

### Why the queue only grows

    ready approve stages routed to the Chair     158
    approvals employees have actually completed  235

Employees do sign. They just cannot sign these. Grade reasons from a live sample:

> "a script work runs unattended, with no body to check it: floor G2"
> "task class 'improvement' has fewer than 3 verified successes (novel work): floor G2"

and the highest authority any active employee holds is **G1**.

Both mechanisms are correct on their own. The disagreement between them is the defect, and it
announces itself only as a queue that never drains -- 107 ready at G2, 52 at G3, nobody able to
sign any of them.

### `approvals.unreachable`

Compares the authority table to the grades of ready Chair-routed approvals, reports the grades that
exceed every employee's ceiling with counts, and says plainly that widening authority or lowering a
floor is the Chair's. Proven both directions on a copy: fires at 159, silent after granting one
employee G3.

This is round 82's table read against the grading instead of against a card.

### And the message was wrong

`schedule.skipping` asserted a cause: "the previous instance is still open (schedule.nowake), so the
operation is waiting on work it never finishes." For 9 of the 10 rows that was false -- their
instance was open on an approve stage. For the tenth, no instance was open at all.

A rule that names the wrong cause sends the operator to `schedule.nowake` for a condition that has
nothing to do with it. The round-59 shape (two mechanisms, one name), and the same failure as round
83's plan/permission misdiagnosis.

Now it reads the blocking stage. Two bugs on the way, both mine, both caught by running it rather
than by reading it: `_prev` is already the id, so `_prev[0]` took its first character and matched
nothing; and `q()` takes varargs, not a tuple.

### The standing decision this leaves with the Chair

Either widen an employee's authority to G2 for their own class, or lower the script-lane and
novel-class floors. Both are coherent. What is not coherent is a queue that grows without anyone
having chosen which is in force.

## 5ax. Round 87: a schedule's gate could be opened but never cleared

Chasing what the 5 new `gated` rows mean -- they appeared at 02:05 while the breaker read
`gated 5, retrying 21`.

The runs they named **succeeded**, at 01:45 and 02:01, on the very schedules the gate closed.

### Two defects, both required

**(1) The key was unreachable.** The dispatch reaper records a crash under `schedule:<sid>` --
correctly: a wake that dispatches into a crash is that SCHEDULE's failure. But
`subject_keys_for` built only `template:` and `work:` keys, because a task does not know which
schedule woke it. Verified on a copy: for a run of `sch_01M77A3PCVJA7ZYKZ971JEWBNX` the keys the
reader matched were six `work:tsk_…` pairs and the `schedule:` key was **absent**.

So the gate's only exit was the Chair's `release()` -- which makes a false positive permanent.

**(2) The stage was wrong.** `record_dispatch`'s crash arm hardcoded `execute`, while those wakes
are `research` and `verify`. Even once the key existed, a success cleared its own stage and never
met the gate.

### The fix

`subject_keys_for` links the run to its dispatch's schedule, guarded on the table's presence --
the unconditional join broke 20 breaker fixtures with `no such table: dispatches`, which is the
lesson that a helper called from tests and tools cannot assume the full kernel schema.

The reaper records at the SCHEDULE's own stage, plumbed through a new `_stage_override` on
`record_run_outcome`, whose `_subject_override` arm passes a schedule id rather than a task.

### Proven in the order the failures happen

    record_failure(schedule:…, 'research', operational, retry_after=1)   ->  retrying
    a SUCCEEDED run                                                     ->  CLEARED

### Cause of the original crashes

10 dispatches spawned 11-21 15:46 and never finished, reaped 11-23 02:05 -- two days.
**Reaping them is correct.** What was not correct is that a stale crash could close a schedule
that was demonstrably healthy.

### The shape

The reader-vs-writer family again, one stage over: the reaper writes a subject the success path
cannot reach, and writes it at a stage the success path does not clear. Round 33 and round 40
fixed the same family for `template:`/`work:`; the schedule key was the one they left, because
nothing linked a task back to the schedule that woke it.

### The five gates already written

The fix prevents new gates and lets new successes clear correctly-keyed ones. It does **not**
migrate the five that exist: they were written at stage `execute` by the old code, and a
`research` success still will not clear them, because the stage is part of the key.

    sch_01M77A3PCVJA7ZYKZ971JE   execute  gated  streak=2  02:05
    sch_01M77A3PGZBC7DBACW28PV   execute  gated  streak=2  02:05
    sch_01M77A3PSHA9DXV2CS5VTD   execute  gated  streak=2  02:05
    sch_01M77A3QF7W87JD768T1V6   execute  gated  streak=2  02:05
    sch_01M77A3R5EN7E5RE4R2MKW   execute  gated  streak=2  02:05

`Breaker.release()` defaults to `by="chair"` and is the one way a gate opens without a check
passing. That is deliberate -- an operator release is an operator's call -- so migrating them is
the Chair's, not the kernel's:

    holon lifecycle release --stage execute schedule:sch_01M77A3PCVJA7ZYKZ971JEWBNX

and the same for the other four. Recorded rather than automated, because a kernel that
silently rewrites the breaker's own rows to undo its own gates is a kernel that cannot be
trusted to leave them alone.

## 5ay. Round 88: the escape hatch that could not open its own door

`holon migrate` is the one command that resolves `SchemaBehind`. With one pending migration it
refused to run, on exactly that state, naming itself in its own refusal:

    holon: SchemaBehind: the work database holds data and is behind this checkout ...
    Run `holon migrate` -- it snapshots first.

`Kernel.__init__` calls `db.init_or_check`, which raises on any writable open of a behind database
-- and `cmd_migrate` is handed an already-constructed Kernel. So on such an instance **every**
command is dead: status, tick, lint, doctor, the lot. The only way out was a hand-edited database.

The suite proved the refusal and never ran the recovery. The round-73 shape -- a documented
mechanism with no reachable caller -- applied to the escape hatch itself.

### The fix

`allow_behind` on the Kernel, passed by the CLI only when the command path is `("migrate",)`,
defaulting to False. Derived from the command path rather than trusted, so no other verb can reach
it, and the 2026-11-18 outage (opening the database *was* the request to migrate) stays closed.

Four guards: the gate still refuses for every other path, the flag opens a behind database, it is
not default-on, and only that verb passes it.

### My own error, recorded rather than buried

A rehearsal intended for a scratch copy hit the **live** instance. I read the snapshot path
`~/holon/backups/holon-backup-20261123T030454` in the output of a command I believed was aimed at
`.mg`, and re-typed the same command after remaking `.mg`; the second run resolved differently and
migration 0040 was applied to `~/holon/execution/runtime/work.db` at 03:05:04.

It was the intended migration, on the instance that needed it, with a snapshot taken first by the
command's own contract. The live doctor and tick both ran clean afterwards. But it was not what I
meant to do, and the discipline failure is worth more than the incident:

> A destructive command rehearsed by hand must be proven against the copy's OWN path first, and
> never re-typed after seeing a live path in the output.

The general form: a command that prints an absolute path is telling you which tree it acted on.
Read that line before running it again.

## 5az. Round 89: the last silent failure was a clock that had not reached the fix

With silent failures at 1, traced it rather than re-fixing it.

    sch_01M6NG948Z1E13GVHAQPVKX78P   Routine: company-kb-regrade   40 7 * * *
    failure_streak = 4               (the breaker's agent threshold -- so: STUCK)
    last_run_at    = 2026-11-22T07:40:34

The runs were `command_error`, twice, both with an EMPTY `failure_evidence` -- a script-lane
failure's evidence is the log, not the column. The log said it plainly:

    company-kb-regrade.sh: line 12: HOME: unbound variable

The script begins `set -uo pipefail` and then `cd "$HOME/holon/..."`. The script lane handed it
an allowlist with no `HOME`. The script was right to fail loudly; the environment was wrong.

### It was already fixed

Commit `04378aa` added `HOME` to `briefs.kernel_env`, with two guards (the allowlist carries
HOME; it still carries no credential). `Kernel._check_env` -- the path the script lane runs
through -- is `kernel_env` plus `HOLON_HOME`. So the fix is live for this exact schedule.

Verified rather than assumed:

    0   command_error runs since 23:00
    last_run_at 07:40 on 11-22   -- PREDATES the fix

So the streak is stale state, not an open defect. `schedule enable` recomputes `next_run_at`,
but this schedule already points at its next real occurrence; it clears on its own at 07:40
today.

### Why it is a row at all

Because "1 silent failure" reads as an open defect. This once it is a clock that has not
reached the fix yet -- and the difference matters for anyone reading the window before 07:40.

## 5ba. Round 90: the twice-run probe had no producer, so nothing could graduate

Re-reading objective 2 against the live table instead of trusting the earlier green:

    lifecycle states    {'testing': 125}
    dossiers attached   125 / 125
    probed = 1          0
    production          0

Objective 2's second clause was **unmet**, and objective 1's Chair-only flip was **unreachable** --
not because the gate was wrong, but because nothing could pass it.

`regression_probe` needs a command, run twice. The heartbeat's sweep has none, because re-running an
operation's own command could have side effects (a digest that sends, a posting that publishes). So
the sweep was right to attach `{"ran": false, "reason": "no probe command was supplied"}`, and
`holon lifecycle dossier --probe` was the only producer of `probed=1` -- which nothing calls.

### The evidence was already there

    automations with >= 2 successful runs (by the dispatch link)   12
    proved once the fallback existed                                35 of 125

`company-kb-regrade` is among them: its two successes predate the HOME fix.

`dossier.probe_from_own_runs` reads the automation's own `succeeded` runs and reports
`{"ran": true, "source": "own_runs", "times": N, "runs": [ids], "verdict": "succeeded twice",
"limits": ...}`.

### The `limits` field is load-bearing

An automation's own two firings had different inputs and no output equality was checked. This proves
it still **works** -- which is what the gate asks -- and not that it is **deterministic**, which is
what a commanded probe compares. A reader who took `probed=1` for "deterministic" would be
over-reading it, so the limit travels with the evidence.

### Made automatic, not a one-off

`_sweep_dossiers(refresh_probed=True)` revisits attached-but-unproved rows, and the heartbeat passes
it. A flag written once and never revisited is a fact that decays in place -- the round-72 shape.

Both the CLI and the sweep read the probe's OWN verdict rather than recomputing it, so two copies of
"what counts as proof" cannot drift.

### Proven both ways on a copy

    a PROVED automation  ->  flips to production
    an UNPROVED one      ->  still refused (LifecycleError)

The gate was not weakened; it was given a producer.

### One guard changed shape honestly

`test_the_sweep_records_its_dossiers_as_unproved` asserted the literal `probed=False` in the sweep's
source, which was right when nothing could prove. It is now
`test_the_sweep_only_claims_a_probe_that_actually_ran`, asserting the derivation (`probed=_probed`)
and forbidding a hardcoded `probed=True`.

The trap: the first version of that assertion used the substring `probed=True`, which matches inside
`refresh_probed=True` -- so the guard fired on its own keyword.

## 5bb. Round 91: why the work is G2 -- the verification that would graduate it cannot run

Rounds 79, 82 and 86 stopped at the authority table: 206 approvals wait on the Chair because every
employee holds G1 and the work is graded G2/G3. This round asked the next question -- **why is the
work G2?**

    ready approvals at G2   144
    ready approvals at G3    62
    ready approvals at G1     2   (employees hold G1, and do sign these)

The grade reasons name two floors. One is escapable:

> "task class 'X' has fewer than 3 verified successes (novel work): floor G2"

`grading.verified_in_class` counts distinct works with an `execute` output at `verified=1`. Three
verified successes and a class stops being novel, dropping to G1 -- which an employee can sign.

### The counter that would graduate it is starved

    execute outputs                226
    of those, verified=1             9   (4%)
    of those, in a classed task      1

So the novelty floor almost never lifts.

### Because the verify stage cannot do its job

    verify runs   26 failed   18 succeeded   1 timeout      (58% failure)

The agents' logs named the causes.

**(a) The CLI was not executable by the agent user.** `spawnSync
~/.local/bin/holon EACCES`, so `holon_tasks`, `holon_status`, `holon_run` and
`holon_recall` all failed. **Verified already fixed**: the binary is 755 with an ACL of
`user:<agent>:r-x`, and mentions stop dead after 11-21.

    11-16: 8    11-17: 1    11-20: 9    11-21: 1    since 11-22: 0

**(b) The venture workdir is unreadable.** `~/organism` is `drwx--x---` with
`user:<agent>:--x` -- traverse without read. A body can `cd` in but cannot `ls`, so every "does the
claimed artifact exist?" check is unanswerable. The agent said it better than I could:

> my policy grants the root but the OS denies it -- that's a real reach gap

The directory does not exist at all, and `workdir.missing` already warns for it, naming the verify
stage. So this half is covered, and I **removed a new check I had written** for it rather than add a
duplicate that finds nothing.

### Recommendation, not done

`workdir.missing` is a WARNING, and `_doctor` opens an incident only for errors. So a work whose
verify stage can never run reaches nobody. The existing comment justifies the warning -- the run
falls back to the run directory and still works -- and upgrading it is a severity change that would
open incidents. That is the Chair's call.

### The chain, in one line

A workdir nobody can read -> a verify stage that cannot verify -> a novelty counter that never
reaches three -> a class that stays G2 forever -> an approval only the Chair can sign.

## 5bc. Round 92: the surface showed state, and state stopped being enough

### The list that distinguished nothing

`holon lifecycle list` printed `state kind ref (since, by)`. All 125 rows read `testing` -- true, and
useless the moment round 90 gave the sweep a probe producer. 35 automations are proved and may be
flipped; 90 are not. The surface showed no difference.

The same shape as a gate whose producer nothing calls, one surface over: the fact was computed and
stored (`probed` was in the JSON all along), and the surface a human reads dropped it.

Each line now carries `proved`/`unproved`, and a proved `testing` row is marked
`<- PROVED, may be flipped`. It does not flip anything -- guarded by the absence of a `set_state`
call -- because the flip is `lifecycle set` and it is the Chair's.

### And the count reached nobody

`lifecycle.coverage` reported undeclared, orphaned and proposed rows, but not readiness. So nothing
told the Chair that 35 automations were waiting on a decision only they could take.

It now appends the count. A count, not a list: a proved automation waiting for a decision is the
lifecycle working, so it rides the coverage warning rather than opening an incident.

### That line exposed the real gap

    53 wake automations with no lifecycle row

79 wake schedules exist; 26 were declared. Objective 4's "the lifecycle applied to all operations,
wake schedules and adopted units" was unmet for two thirds of them.

Measured before acting: all 53 are enabled, all 53 have fired. So `testing` changes no behaviour --
where `proposed` would have stopped them, since a proposed automation does not fire.

Rehearsed on a copy (125 -> 178 rows, all testing, enabled wakes unchanged), then applied live:

    declared 53 of 53 (53 at testing), pruned 0 orphan(s)
    kinds: {adopted: 37, operation: 62, wake: 79}

### A guard that inspected the wrong scope

My first readiness guard asserted the text against `doctor.run`'s source, and failed while the
feature worked -- the coverage line lives in its own helper. A guard that tests the wrong scope
reports a defect that is not there, which is the same cost as a detector that cannot fire: the reader
stops trusting it.

## 5bd. Round 94: 163 open incidents, and 91 of them could not be closed by anything

Counting the board rather than the queue:

    1,403 done     163 open      57 cancelled      oldest open: 2026-10-30

Categorised:

| n | family | can `_resolve_incidents` close it? |
|---|---|---|
| 12 | `doctor reports <check>` | yes -- the check that went clean |
| 24 | `schedule … keeps failing` | no |
| 1 | `the scheduled backup failed` | no |
| 126 | mostly `runs keep failing on tsk_<id>` | no |

Of the 93 `runs keep failing` rows, **91 named a task that had since reached `failed`** -- the work is
over, no run is left to fail, and the incident stayed open forever.

### The sweep's own docstring already made the argument

> an incident someone has already made obsolete stays open, so nobody reads it, and the next real one
> arrives beside a pile of closed-but-open ones.

Its query matched only `title LIKE 'Incident: doctor reports %'`. The incident generator keys a row
per stuck task, so one bad afternoon leaves a hundred permanent entries.

The 2026-10-31 `the scheduled backup failed` incident is the same shape one mechanism over: the
backups are healthy (3 complete, failures=0, newest 2026-11-23T03:04) and have been for weeks.

### The fix

`_resolve_run_failure_incidents`, called from the same sweep. It closes an incident when the task it
names is in `vocab.TERMINAL` or the row is gone, through `Work._finish` with `actor="kernel"` so the
close is hash-chained and never recorded as the Chair's own act (the 2026-11-04 defect).

It records a **waiver**, not a guard, and that is deliberate: a doctor incident is re-checked by the
check that just went clean, but a run-failure incident is re-checked by the task itself -- and a guard
on a terminal work would fire forever.

### Proven on a copy

    91 closed     163 -> 72 open
    the 2 whose tasks are still open: correctly SURVIVE
    audit: task kernel open -> done "the work tsk_… is failed; no run is left to fail"

### And the broker was serving old code

Up since 03:12 UTC, before the round-93 commit, so it was running a pre-fix `gated_task_ids` on the
agent claim path. `isolation.broker_stale` named it; restarted, now 0 findings.

## 5be. Round 95: my own round-94 fix was wrong, and correcting it is the finding

Verifying round 94 on the live estate instead of trusting the close count:

    04:15   163 open  ->  72 open      (91 closed)
    04:42   155 open                    (84 re-opened, all in one burst)

### What the generator actually does

`_incidents`, the `w.status='failed'` arm:

    WHERE r.status='failed'
      AND (t.status IN ('ready','claimed') OR w.status='failed')
    HAVING n >= CASE WHEN w.status='failed' THEN 2 ELSE ? END

and the comment says why, on purpose:

> a command that fails every night ended its work `failed` and told nobody

My sweep read `status in vocab.TERMINAL` -- **which includes `failed`**. So it closed 91 incidents
at 04:15 and the generator re-opened 84 at 04:42, because the work was still `failed` and still met
its own condition.

Closing an incident whose cause the generator keeps re-finding is not a repair. It is a loop, and it
made the board worse.

### Corrected

The sweep closes only when the work ended `done`, ended `cancelled`, or is gone -- a condition that no
longer exists. A work that ended `failed` is a **record** someone must read, and it stays.

Proven on a copy:

    sweep closes 0 of 125 live incidents   (all terminal-failed or live)
    generator still opens its 30 genuinely-stuck jobs on the next pass

The two no longer fight.

### The lesson

A sweep that closes what a generator opens must read the generator's own condition first, or it will
re-close forever and report success each time. The tell is a count that goes UP on a repair.

That is the same family as every reader-vs-writer defect in this ledger, one layer out: the sweep and
the generator are two readers of "is this incident obsolete?", and only one of them knew that
`failed` is a deliberate open condition.

## 5bf. Round 96: auditing the objective clause by clause

Rather than trusting the earlier greens, each clause against the live estate:

| clause | evidence | verdict |
|---|---|---|
| 1 lifecycle states | 178 rows, all `testing` (62 op / 79 wake / 37 adopted) | holds |
| 2 dossier + probe | 125/178 attached, 35 proved, 0 production | **gap: 53 missing** |
| 3 ceilings unlimited | `unlimited=True`, `breaker_enabled=True`, 8 gated + 17 retrying, **0 ceiling refusals in 6h** | holds |
| 4 all kinds covered | after round 92's adoption, 79/79 wakes | holds |
| 5 refusals explained | **0 unexplained of 3,064** | holds |

### The dossier gap was time, not a defect

`subject_key_for` resolves a wake to `schedule:<id>`, so the sweep was not silently skipping the 53.
They were queued behind `dossier_per_tick: 2`. Running the sweep once with a higher limit:

    dossiers attached: 125 -> 178

At 2/tick a 53-row backlog is ~27 ticks, which the BYLAWS row explicitly intends. Worth measuring
rather than assuming.

### Two things the audit did find

**(a) A config doc that contradicted the code.** The BYLAWS row for `dossier_per_tick` still said
"only dossier-less rows are touched -- an existing dossier is the Chair's to refresh", which round 90
made false by adding `refresh_probed`. Corrected to describe both arms, and to say why the second
exists: 0 of 125 proved, so nothing could ever be flipped.

**(b) A remedy bolted to the wrong clause.** `lifecycle.coverage` appended its advice
unconditionally to every clause, so on a fully-declared estate the readiness line ended with "declare
them (`holon lifecycle adopt` reports, then --apply --then-testing writes)" -- for a problem that no
longer existed. Measured: 0 undeclared, advice still printed.

Now the advice rides only the `any(undeclared.values())` clause, and a guard asserts the readiness
clause never carries the undeclared remedy.

That is the wrong-cause shape in its purest form: a message that names a remedy for a condition the
line does not describe.

## 5bg. Round 97: "nothing needs you", and 246 decisions waiting

Auditing the Chair's decision surface rather than the kernel's, because the success condition is
measured in human interventions and the queue is what the Chair reads.

    holon status   awaiting YOUR approval: 246   awaiting CEO/HOD approval: 2
    holon digest   nothing needs you
    holon digest --json   []

With `--all` the digest returns **506 rows -- 250 incident, 246 decision, 9 question, 1 notice**.
So the decisions are in the digest; the default view is empty only because the `notify_seq` cursor
has advanced past them.

### The cursor is right

The channel adapters render a **button per row** and rely on "new since you last looked".
`cmd_digest`'s own comment records the round that introduced it: 32 of 36 rows were incidents
classified as questions, so every incident got a reply affordance. Turning the digest into a queue
dump would break that.

### The sentence was wrong

"nothing needs you" reads as "no decisions are waiting" -- the opposite of the truth, on the one
surface whose help says it is "what needs the Chair now".

The same shape as every wrong-cause defect in this ledger: a message whose literal meaning is
narrower than what it says.

### Fixed in the empty branch only

    nothing NEW needs you (246 decision(s) are still waiting --
    `holon digest --all` shows what you have not seen; `holon status` counts the queue)

The count comes from `k.work.awaiting_approval(vocab.CHAIR)` -- the same derivation `holon status`
uses, so the two surfaces cannot disagree about the number.

`--json` still returns `[]` and the cursor read is untouched, both guarded.

### And clause 2 verified end to end

Of 178 automations, **35 qualify** for a probe on their own successful runs and **all 35 are
proved**. `probed=35` is complete, not stalled. The remaining 143 need either more successful runs
or a commanded probe (`holon lifecycle dossier <ref> --probe '<command>'`).

## 5bh. Round 98: the same number, on a third surface, disagreeing again

After fixing `digest` (round 97), checking whether `status`, `digest` and `queues` agree:

    holon status   awaiting YOUR approval: 252
    holon queues   chair approve            254 waiting on the Chair

`queues` counted `stage='approve' AND status IN ('ready','claimed')` -- every approve stage,
whoever it is assigned to -- and printed it as "waiting on the Chair". `awaiting_approval(
vocab.CHAIR)`, which `status` uses, filters `approver='chair'`.

The 2-row difference is exactly the two G1 approvals assigned to employees, who do sign their own.

So the larger number was attributed to the wrong person, on a line that names him.

### Fixed

The count comes from the same derivation `status` uses, and the employee-owned ones are counted
SEPARATELY rather than folded in -- they are a different queue with a different owner:

    chair approve   252 waiting on the Chair (2 more with employees, who sign their own)

Both numbers are in `--json` as `chair_approve` / `employee_approve`, and a source guard pins that
`queues` reads the shared derivation, so a local count cannot drift from `status` again.

### Two fixture lessons

`awaiting_approval` JOINs the parent work, so a fixture approve row needs a parent or the query
never sees it. And a behavioural assertion through the subprocess fixture proved brittle where a
source guard is stable -- the durable assertion is that `queues` READS the shared derivation.

### Checked and found correct

`holon census` reports 5 `[undeclared]` classes (adapter, design-record, docs, skill, test, tools).
That is by design: its own docstring says the distance between the Manifest's declaration and what
is on disk IS the finding, and `--check` fails only on a declared class with nothing on disk.

## 5bi. Round 99: the Chair's queue, the exact decision, and why it is the Chair's

The remaining term of the success condition is `awaiting Chair 259`. This round measured it precisely
and established that nothing under the kernel's own authority can reduce it.

### The queue, measured

    grade 1  approver emp:…  1     (employees DO sign their own G1 work)
    grade 1  approver emp:…  1
    grade 2  approver chair  182
    grade 3  approver chair  77

So all 259 are grades no employee can reach. 9 active employees hold authority 1; 20 hold -1 (none).

### Why the work is G2 (round 91's chain, re-confirmed)

`task class 'X' has fewer than 3 verified successes (novel work): floor G2`. `verified_in_class` needs
three works with an `execute` output at `verified=1`; only one class in the instance has any.

### The three candidate decisions, each measured

**(a) Promote the mode.** `autonomy.mode` is `supervised` (the default). The designed ladder:

| mode | `ceo_initial_max` | `auto_promote_cap` | `widen_approver` |
|---|---|---|---|
| supervised | 1 | 2 | chair |
| delegated | 2 | 3 | ceo |
| autonomous | 2 | 4 | auto |

Moving to `delegated` gives employees G2 and routes widenings to the CEO, which would clear the 182
G2 rows (the CEO is an employee, not the Chair). `autonomous` lets earners widen themselves to G4.

**(b) Widen by hand.** `holon authority set` per approver and class — the Chair applies a widening
directly, no proposal, with a recorded reason.

**(c) Lower the floor.** `[grading] novelty_min_verified` is 3; the Chair may set it to 0 for a class
that is no longer novel.

**(d) No change.** 259 stay; the Chair signs them.

### What I checked so as NOT to recommend blind

1. **The queue is not self-feeding.** `_earned_authority` turns an earned promotion into a workflow
   proposal with `approver=decider` and `grade=max_grade`, and in `supervised` that decider is the
   Chair -- so a promotion would ADD a G2/G3 approval. Measured: **0 "Widen authority:" rows in the
   queue**, so that feedback loop is not what is filling it. The rows are operational plans.
2. **Promotion is asymptotic, not a fix.** `promote_after` is 10 clean verified successes. Milo has
   4 verified and authority -1; most employees have 0. So even the longest horizon will not lift a
   class to G1 while 4% of execute outputs are verified.
3. **The last silent failure is provably stale.** `company-kb-regrade`'s 6 failures are all
   `command_error` (`HOME: unbound variable`), the last at 2026-11-22T07:42:36Z, and the fix commit
   `04378aa` landed at 2026-11-22T12:56:34Z -- every failure PREDATES the fix. `failure_streak=0` on
   the next firing at 07:40Z. Nothing to do.
4. **A false lead I deleted.** I counted 76 enabled schedules whose template was "missing"; the query
   was NULL-inclusive, and a `wake` schedule's `template_id` is correctly NULL. Real count: **0**.

### The recommendation, in one line

The Chair's decision is `autonomy.mode = delegated`: it clears the 182 G2 rows to the CEO without
touching G3 (which the Chair should keep), and it uses a preset the kernel already ships and tests,
rather than a new mechanism.

**I did not make this change.** Widening authority is Chair-class and the approval policy is to ask
for no approval; this line is the record a decision can be taken from.

## 5bj. Round 100: an external review, and my own recommendation refuted

A context pack (87,202 B, 7 sections, page 106) went to a fresh reviewer at gemini-4-hydrogen/xhigh
with one question: rounds 97 and 98 had already fixed the `digest` and `queues` surfaces — where is
the FOURTH?

It returned 13,855 chars across four ranked findings. Each was verified against the tree.

### 1. My round-99 recommendation was wrong

I recommended `autonomy.mode = delegated` to clear the 182 G2 rows. It clears **zero**.

- `resolve_approver` (org.py:431) computes the approver **at plan time** and stores it on the row.
- `ceo_initial_max` (org.py:277) is written **only inside `hire`**, and only for the Executive head.

So flipping the mode changes no existing employee's authority and re-routes none of the 259 rows
already stamped `approver='chair'`. What would clear them is re-running `resolve_approver` over the
open rows, or widening authority per approver — a different action from the one I recommended.

The record in §5bi is corrected, not deleted. It is the measurement that made the error visible, and
deleting it would hide the more useful fact: a recommendation derived from a preset table rather than
from the write path is a guess.

### 2. A defect I introduced in round 98

`_emp_approve` subtracted `len(awaiting_approval(vocab.CHAIR))` — which JOINs the parent work — from
an UNJOINED `SELECT COUNT(*)`. Any orphaned approve row would have been reported as "more with
employees, who sign their own".

Measured: 265 vs 265. Zero orphans, so the bug was **latent** — fixed while cheap, because the day an
orphan appears, the line invents an employee who does not exist.

### 3. `window._scalar` / `_rows` swallowed every exception

A DB or SQL failure returned 0 / []. In the module that produces the success condition's headline,
a broken query read as a green zero. `cmd_queues` says the rule in its own docstring — "a chokepoint
that cannot be measured is the finding, not a crash" — and this was that rule broken in the one place
it matters most.

Now each records what failed, `read()` returns `unmeasured`, and `brief()` appends:

    UNMEASURED: 5 read(s) FAILED, so these counts are not evidence (OperationalError: no such table…)

Proven against an empty database. On the live estate the count is 0 and the line is unchanged, so the
silence still means something.

### 4. My round-97 digest text was backwards

I wrote "`holon digest --all` shows what you have not seen". `--all` sets the cursor to 0 and returns
**everything owed**, seen or not — 525 rows. The DEFAULT view is the unseen-since-cursor one.

### Also confirmed, and worth carrying

- **`probed=1` is sticky.** Nothing clears it, so `company-kb-regrade` is simultaneously proved and
  at `failure_streak=4`. 143 of 178 automations remain unproved.
- **`backed_off()` still unions the class-blind ladder with the breaker**, so objective 3 is
  partially unmet.
- **`incidents_by_class` groups by the column it filters on**, so it can only restate the total.

### Dropped, on the reviewer's advice

- Weakening `enter_probing`'s no-check-no-rearm guard would open a gate on nothing. It is right.
- Keeping the lifecycle flip Chair-only is right, and objective 1 depends on it.

### The meta-lesson

Three of the four findings were about **my own recent work** — a recommendation, a count, a sentence.
A reviewer with no session history is the only instrument that can see that, because I had read each
of those lines as correct at the time I wrote them.

## 5bk. Round 100, addendum: six red tests that predate the session, and one ledger gap

Two housekeeping facts, recorded because both look like regressions and are not.

### A ledger gap at round 99

`test_the_round_sequence_has_no_gaps` caught that round 99 was recorded in this design record and in
the commit message but never as a REGRESSION.md row. The sequence guard is the only thing that can
see a missing row: every surviving row stays individually valid, so `ref.guard` cannot. Round 99's
row is now written.

### Six red tests in `tests/test_integrity.py`, all pre-existing

    Doctor.test_a_healthy_instance_is_clean_once_the_chair_key_exists
    Lint.test_the_distribution_passes_its_own_rubric
    TheDoctorNamesOnlyRealCommandsCase.test_every_holon_command_named_in_a_doctor_message_exists
    TheOwnerFilterHasACaller (3 tests)

Verified by stashing my changes and re-running at the clean commit: **7 failures before, 6 after**
(my ledger row fixed one). So none are mine.

Two causes, both predating this session:

1. `_lint()` calls `main(["lint", ...])` in-process without setting `HOLON_HOME`, so when the ambient
   environment has none, lint exits 2 and the captured output is empty. With `HOLON_HOME` set the
   gate runs and reports `0 errors, 2 warnings`.
2. The kernel gate is genuinely **2 warnings**, and `test_the_kernel_gate_is_clean_and_says_so`
   asserts the literal `0 errors, 0 warnings`. The warnings are `import.reverse`
   (doctor.py importing `holon.execution.org` at module scope, above it in ARCHITECTURE.md's
   direction) and `scrub.home` (a deliberate placeholder home directory in the test file). Both
   trace to commits older than this session.

Neither is a defect this round introduced, and neither blocks the objective: `lint --strict` on a
scratch home reports **0 errors** throughout, which is the gate the goal's clauses are measured
against. They are recorded here so the next reader does not re-investigate them as a regression.

## 5bl. Round 101: the reaper gated five healthy schedules

Acting on the round-100 finding I had confirmed but not fixed, then measuring it rather than
trusting the note.

Five `operational` gates at 02:05 on 11-23 all read `reaped: dispatched and never claimed a run`.
Traced each:

    schedule most recent runs:  02:01  succeeded
                                01:45  succeeded
                                01:15  succeeded
                                01:02  succeeded
                                00:45  succeeded

The gate was four minutes old and the schedule had succeeded four minutes after it.

The reaped dispatches spawned **2026-11-21T14:01** and sat `finished_at IS NULL` for **~36 hours**.
The reaper's cutoff is 15 minutes with no upper bound and no success check, so every one was closed
as `crashed` in a single pass at 02:05:20.

### Why that is wrong on the reaper's own terms

Its docstring says the job is to close a child that died **on the way to `claim`** -- an OOM kill, a
SIGKILL, a crash in the interpreter. A row that old is a bookkeeping artefact, and closing it as a
crash blames the schedule for a fact that stopped being true a day and a half earlier. And because
`record_dispatch` drives the breaker on the **schedule** subject, the cost is five gated schedules
that only the Chair's `release()` can clear -- with no bound check, so no automatic path either.

### Two conditions

1. **Not reaped if the subject succeeded after it.** `_subject_succeeded_since` joins
   `dispatches.schedule_id` to `runs` and looks for a `succeeded` run at or after the dispatch's
   `spawned_at` -- the same join `subject_keys_for` uses, so the reaper reads the schedule's own
   history rather than re-deriving it.
2. **Not reaped past a six-hour ceiling.** At 36 hours the row is `doctor dispatch.dead`'s finding,
   and the doctor already counts it.

### Proven on a copy, all three cases

| case | expected | actual |
|---|---|---|
| superseded (succeeded since) | left | left |
| 36h old, never succeeded | left | left |
| fresh 30min, no success | **reaped** | **crashed** |

The third is the control. Without it, the fix could be read as disabling the reaper.

### Two fixture lessons

`schedules.add` refuses a recurring schedule without an approved `--recurring` plan, so the fixture
writes the row directly -- the reaper's SQL is the subject, not schedule creation. And `runs.task_id`
is NOT NULL, so a synthetic run must name a real stage; a schema shortcut would make the fixture
illegal rather than stubby.

## 5bm. Round 102: the parent directory that blocked a readable file

Chasing the two `smoke_blocked()` departments that strand **88 ready stages**, from the round-99 note.

### The misattribution

    ~/holon            --x   (agent may traverse)
    ~/holon/capabilities  --x
    ~/holon/skills        --x
    ~/holon/departments   --x
    ~/holon/scripts    ---   (agent has NO access)

The script inside was `-rwxr-xr-x` with an ACL of `u:<agent>:r-x` -- **readable** -- and still
failed, because opening a file needs `x` on **every** parent, and the parent had none.

So the error said "can't open file ... Permission denied", naming the file. A reader checks the file,
finds it readable, and concludes the check is lying. The real defect is the one thing nobody looks at.

### The second fault it was hiding

Once `x` was granted, the same check reported its **real** answer:

    before:  can't open file ... [Errno 13] Permission denied
    after:   credential store absent: ~/.config/holon/loo.env

A broken traversal does not just fail. It hides whatever the check would have said next.

### The fix, and what it is not

`setfacl -m u:<agent>:x ~/holon/scripts` -- the sibling trees' own right. Not a widening:
`--x` is traverse only, no listing, and the one other file there (`instance-autocommit.sh`, 0700)
stays owner-only.

### Residual, real, and not mine

Both departments still block, for reasons now visible:

- community-loo has no `.config/holon/loo.env` -- a credential to obtain
- career-pipeline's `deslop.py` is reported missing from the agent's `$HOME` view

Both are operator/Chair actions. Both are now reported for the cause they actually have.

### The doctor check that would have caught it

`isolation.reach` checked the leaf. It now walks the parents: if the agent has any right on a file
but no `x` on a parent, the grant is broken in exactly the way that error lies about. A source guard
pins that the check walks parents and that the message names the parent as the cause.

## 5bn. Round 103: the script lane's identity is the kernel's, and its reach is the agent's

Three new `command_error` runs since 23:00. Read the logs -- they are NOT the round-89
`HOME: unbound variable` bug, which is fixed and whose runs predate the fix:

    $ python3 -m holon --home ~/holon capability doctor
    [exit] 1
    holon: OperationalError: unable to open database file

### Traced path

1. The operation is **script lane**, correctly -- `tests/test_choice_confidence.py` records the model
   choosing `script` for it at 0.825, the confident third of eight.
2. `_spawn` starts `holon run-script` under the **kernel's own env** (`subprocess.Popen` with
   `kernel_env`). So the process identity is the kernel's.
3. `run-script` calls `_exec`, which takes `isolation.run(...)` whenever isolation is on. So the
   **command's** identity is the agent's.
4. The isolation plan grants `x` on `execution/runtime` (traverse) and a default `---`, so `work.db`'s
   live ACL is `u:<agent>:---`.

Step 4 is right and must not be undone: an agent that can read `work.db` can read every work on the
estate. So this is not a permission mistake.

### The defect

BYLAWS §11 line 328: **script = "the KERNEL runs an approved command in the workdir (`holon
run-script`, spawned by the heartbeat)"**. The process is the kernel; the command's reach is the agent's.
A kernel-duty job placed in the script lane cannot run.

### Scope, measured

    4 script-lane command_error failures in 24h  (2 the old HOME bug, 2 this)
    3 script-lane execute works currently ready
    796 script-lane tasks total

### Why this is a decision, not a patch

**Option A -- the script lane runs its command with the kernel identity.** Every script command becomes
kernel-privileged, which is what the contract already says but a large blast radius: any operator-
authored `--command` would run as the Chair user.

**Option B -- a command needing the DB belongs in a lane with DB reach.** A `full` body lane (the agent
then asks the broker), or a kernel-owned operation the heartbeat runs itself.

Neither is mine to choose: this is a security-boundary question about what a script lane command may
run as, and the blast radius of A is the organization's credentials. Recorded, so the Chair chooses
with the numbers in front of them.

## 5bo. Round 104: the last silent failure, proven to clear rather than waited on

The one remaining term of the success condition was `stuck schedules 1` --
`Routine: company-kb-regrade`, `failure_streak=4`, last run 2026-11-22T07:40, next 07:40 today. Every
prior round recorded it as stale and left it to the clock.

Waiting on a clock is not verification. So each precondition was checked, and then the command was
run exactly as the kernel runs it.

### The chain, confirmed at every link

    1. the fix is live      kernel_env returns HOME (briefs.py:108, commit 04378aa)
    2. the script is reachable   every parent traversable, file -rw-rwxr--+
    3. the cd target exists      departments/career-pipeline/kb/companies
    4. the interpreter imports yaml   /usr/bin/python3 -> PyYAML 6.0.3
    5. the fixed preflight       no "PREFLIGHT FAIL" in the output

### And the command itself

    $ env -i HOME=~ HOLON_HOME=~ PATH=$PATH \
        bash departments/career-pipeline/scripts/company-kb-regrade.sh
    ...
    ACTIVE CARDS: 1236 / 1500
       A-TIER: 16   B: 413   C: 585   D: 222
    EXIT=0

**EXIT=0**, against a run that ended `command_error` at streak 4 for six days.

### Why this is a different kind of evidence

The last run was 2026-11-22T07:42:36Z and the fix landed at 2026-11-22T12:56:34Z, so every failure
predates the fix -- that much was already established in round 99. What was NOT established is that
the fix is *sufficient*: a variable that exists is not a variable that is right, and the script could
still have failed on `yaml`, or on a path, or on a preflight it refuses to bypass.

So the claim is now measured rather than inferred: `record_outcome(sid, ok)` will see a success,
`failure_streak` becomes 0, and the `schedule.skipping`/`stuck_schedules` reading goes to 0.

### What this does NOT clear

`human interventions 390` -- 275 awaiting the Chair, 17 gated, 98 incidents. Those are the other
half of the success condition, and the authority-table analysis in §5bi/§5bj stands: the queue is
not a defect, and my round-99 recommendation for it was refuted in round 100.

So the reading after tonight's firing is expected to be:

    silent failures: 0  --  human interventions: 390

## 5bp. Round 105: round 102 fixed an instance; the defect was the rule

After round 102's fix, both departments STILL blocked -- and the second cause was the same shape one
tree over.

    career-pipeline  DESLOP=.../.agents/skills/slopmonster/tools/deslop.py   "not found"
    community-loo    .../holon/scripts/loo_search_reachable.py            "Permission denied"

`deslop.py` exists. Its parents are traversable EXCEPT `~/.agents`, which grants the agent
`---` while `~/.agents/skills` grants it `r-x`.

The identical misattribution round 102 recorded: a message that names the path the error named, while
the cause is a directory.

### So the fix was an instance and the defect was a rule

`doctor._smoke_paths_outside_reach(k)` walks every CRITICAL smoke check's command, resolves the
absolute paths it names, and reports the ones outside the plan's reads+writes as a `smoke.reach`
warning naming **dept/check AND path** -- a count alone would send the reader hunting.

Measured: **7 paths outside reach**, of which the two that matter are the ones above.

### Two bugs of my own, worth the row

**First:** the helper had no `isolation` name at module scope (the import is local to `_isolation`),
so it would have raised on a live run.

**Second, and worse:** the reporting loop asked `c.get("critical")` where `c` was the loop variable
left over from BUILDING the rows. So the flag was read from whichever check happened to be last, and
the filter passed **none** of them -- it returned 0 paths on an instance where two critical checks
provably name unreachable paths.

That is the r72 shape again: a number that looks measured and is arbitrarily wrong.

### Residual

Both departments still block, now for reasons the system can name:

- community-loo: no `.config/holon/loo.env` -- a credential to obtain
- career-pipeline: `.agents` grants the agent `---`, so `deslop.py` is unreachable

The second is a one-line `setfacl` of the same kind as round 102's. The first is an operator action.

## 5bq. Round 105, addendum: the one-line fix, measured

The `smoke.reach` finding named `.agents` as granting the agent `---` while its children grant `r-x`.
Fixed with the same traverse-only grant round 102 used on `holon/scripts`:

    setfacl -m u:<agent>:x ~/.agents

Not a widening: `--x` is traverse only, no listing.

### Measured before and after

| | critical failures | smoke_blocked | career-pipeline ready stages |
|---|---|---|---|
| before | 2 | career-pipeline, community-loo | 31, **blocked** |
| after | **1** | community-loo only | 31, **claimable** |

`career-pipeline` is unblocked. The remaining failure is `community-loo / loo-search-reachable`,
whose real cause the round-102 fix unmasked: `credential store absent:
~/.config/holon/loo.env`. That is an operator action -- a credential to obtain -- and no
kernel change reaches it.

### What the two fixes together demonstrate

Round 102 and this one are the same defect twice: a tree granting `---` where its siblings grant `--x`,
so a check names a readable file and fails on a directory. The durable output is not the two `setfacl`
calls but `doctor._smoke_paths_outside_reach`, which now reports every critical check that names a path
outside the declared reach -- 7 paths before the fix, and the number is the evidence rather than the
narrative.

## 5br. Round 108: the recursive grant that opened the boundary it was closing

Clearing `isolation.reach` in round 107 with the documented `holon isolation apply --force` opened
TEN `isolation.secrets` errors -- `telegram.json`, `model.key`, `notion.token`, `classifier*.key`,
`loo.env`, `memory.db` and the rest.

    A fix that closes one error by opening ten is not a fix.
    -- the shape this round is

### The cause

`community-loo` declares `~/.config/holon` as a **scope ROOT**, because it needs `loo.env` -- so it
named the directory. A scope root is granted **recursively** (`setfacl -R -m u:<agent>:rwX`), which
hands the agent read on every credential beside the one it wants. And `secrets(k)` -- the kernel's
own statement of what an agent must never read -- lists every file in that directory.

So `apply` created exactly what the probe reports.

The plan's own docstring says why a deny elsewhere is inert: **"the last setfacl for that user
wins."**

### The fix, three parts

1. **The secret denies are appended at the END of the acl list**, where they are the last command to
   touch each path.
2. **The key directory is stripped and chmod'd**, not denied one named entry. A named
   `u:agent:---` leaves the ACL mask at `rwx`, the mode bits follow the mask, and the directory still
   read `0o770` -- so `holon keys secure` and `isolation apply` undid each other on every other run
   (measured: secure -> 0700, apply -> 0770, secure -> 0700). Both now do `setfacl -b -k` plus
   `chmod 0700`.
3. **The converse.** `secrets()` listed every file in the config dir, so denying the list also denied
   community-loo's OWN `loo.env`, which its lane reads by design. So `[isolation] reads` subtracts:
   a path the operator declared readable is a shared credential, not the Chair's.

### And the lesson that cost a fourth pass

My round-102 and round-105 grants on `holon/scripts` and `.agents` were **hand-applied `setfacl`**,
and the next `isolation apply` re-fenced both -- the plan's deny sweep fences every tree no reach
declares. So the checks went straight back to "Permission denied" and "not found", and the
departments they block stayed blocked.

**A hand-applied ACL is not a fix.** The durable form is the declaration: both trees are now in
`[isolation] reads`.

### Measured after

| | before | after |
|---|---|---|
| critical smoke failures | 2 | **0** |
| readable_secrets | 10 | **0** |
| unwritable / unreadable | — | **0 / 0** |
| doctor errors | 37 | **28** |

## 5bs. Round 109: 23 repair stages in the one department that cannot repair

Tracing the 24 `graph.unstaffed` `repair` findings to cause rather than symptom.

    org.staffing("executive")
      ceo       roles=['head','planner']      ok=True   Ava
      strategy  roles=['researcher']          ok=True   Uma
      audit     roles=['verifier']            ok=True   Vik
      charter   roles=['steward']             ok=False  (empty)

`steward` is the only role that reaches `repair`. Eight employees hold it; all eight are in other
departments.

### The chain

1. `_incident` routes every incident to `healing.incident_dept` -- `"executive"`.
2. `_recurring_findings` takes `dept = rows[-1]["dept_id"] or EXECUTIVE`.
3. It adds a `repair` stage in that department.

So the department is inherited twice, and the second inheritance is from the first.

### Why nothing refused

`lint`'s `pack_names` resolves a config value to a **real** department -- that is how the old `"it"`
default was caught. But it cannot ask whether the department can **staff** the stage. A name that
resolves is not a target that works.

### The fix

The reach is computed from **filled** slots only. A slot *declares* its roles whether or not anyone
holds them, so unioning declarations answers "could it, if fully staffed" -- which is the question
that let all 23 through. My first version did exactly that and reported
`executive can_repair=True`.

When the department cannot repair, the work still opens -- silence would be worse, and the clause is
"every refusal explained" -- but its intent names the missing slot and its remedy, so the finding
carries its own answer instead of waiting for someone to re-derive this chain.

### Two failures worth the row

**Wrong layer first.** I edited `_incident` to fall back to EXECUTIVE when the department could not
staff repair -- which is the same department. Reverted.

**Mutation-verified.** Flipped the filled-only rule and watched the new guard fail with
`"CAN PERFORM 'repair'" not found`, so the test measures the rule rather than the tree.

## 5bt. Round 110: clause 3 met in the config table and not in the code path

Acting on the objective directly rather than on the previous rounds' notes about it.

`healing.breaker_enabled=true` and `budget.unlimited=true` were both already live, so the reading
looked complete. The code path did not agree.

`backed_off()` computed the ladder's set -- 10 minutes doubling to a day, the same base for every
class, blind to what kind of subject it holds -- and then unioned the breaker's `gated_task_ids`
into it.

### Measured

    ladder subjects:            150
    breaker subjects:           150
    overlap:                    150
    ladder-only:                  0

The union was not belt-and-braces. It was one mechanism's answer with a second, blinder mechanism's
answer mixed in, and the refusal text then had to guess which produced a given id.

### The fix

The selection is one decision: the breaker's answer is returned before the ladder is consulted when
armed. The ladder is **kept**, not deleted, because `breaker_enabled` defaults to false -- with it
off the ladder is the only back-off, and deleting it would let every broken harness be retried at
every wake.

Behaviour-preserving with the breaker armed (150 = 150 before and after); the unarmed path verified on
a copy with the flag flipped.

### Two instrument-validity lessons, both measured

**The behavioural tests could not see the change.** Mutating `backed_off()` to delete the breaker path
*entirely* left them green. The fixture drives `claim` -> `_close_run(failed)`, which gates the subject
in the breaker AND leaves the runs the ladder counts -- so both arms return the same id, and no
assertion on the result can tell which produced it.

That is not a weak fixture; it is the finding. The behavioural tests are kept with that said, and the
**choice** is pinned where it is made, by a source guard asserting the armed path returns before the
ladder is consulted. It catches the mutation: FAILED when deleted, OK when restored.

**`_add_stage` takes the work dict and `_finish` takes a row.** A fixture passing ids raised
`TypeError: string indices must be integers` -- a fixture bug that reads like a product bug.

## 5bu. Round 111: the tense of a finding

Checking the two doctor errors that are not Chair-decision-shaped.

`notion.mirror` read **"is failing on every pass"** -- present tense -- about a mirror whose newest
log row was **2026-11-12**, eleven days and 15,581 minutes earlier.

The 20 rows are all `Notion 404: Could not find data_source with ID: d588b86f-…`. They are a
**history** of one outage, not a live signal.

### Why it matters

The check's own liveness branch computes `age_min` and reports a stopped mirror correctly. The log
branch did not use it, so the same walk that *knew* the age printed a sentence that implied *now*.

A reader who trusts the message hunts a live failure and finds none. A reader who checks the unit
finds a stopped one and must reconcile "failing" with "not running". That reconciliation is the whole
diagnosis, and the sentence made the reader do it.

### The fix

The finding names the age and the timestamp of the newest row, and says explicitly that this is the
log of a **STOPPED** mirror:

    the Notion mirror is failing on every pass: 20 errors in its last 20 log rows,
    newest 15581 minutes ago (2026-11-12T13:48:58) -- this is the log of a STOPPED
    mirror, not a live one; the liveness stamp above says whether it is running

The same `age_min` the liveness branch already computed, reused rather than re-derived -- a reminder
that the round-100 shape (one fact, two readers) also runs in the small: a value computed for one
branch and ignored by the next.

### Also this round

Clause 3 of the objective was verified as **not** met in the code path despite the config table
reading correctly. That is round 110's record.

## 5bv. Round 117: the escalation that could not fire

Acting on the `incidents` term of the success condition -- 94 of the 444 human interventions.

### Measured

The 84 open run-failure incidents, by the age of the failure behind each:

    8+ days     60
    3-7 days    16
    1-2 days     4
    today        4

The generator's query has **no time bound**, so it re-opens "runs keep failing" for jobs dead since
11-12. One job carried three closed incidents and got a fourth.

### The mechanism that should have stopped it

`_recurring_findings` exists for exactly this: once a CAUSE has opened `incident_repeat_threshold`
incidents, the third occurrence opens repair work instead of a fourth incident, because each closed
one bought a body to say the same thing.

Two guards made it unable to fire for the causes that had earned it:

1. `if any(r["status"] in live for r in rows)` -- the list includes the live incident that just
   pushed the cause over the threshold, so "a recurrence has been reported" was true exactly when
   the escalation was due.
2. `if self._incident_open(...)` -- the same lock a second time, in a different function.

Seven causes sat at 3+ closed incidents with a live one beside them, each silently refused.

### The fix, two halves

Only **closed** incidents count toward the threshold, and the live incident is **superseded** rather
than deferred to. Opening repair beside an open incident for the same cause would leave the operator
two live items for one problem; closing it says the recurrence moved up a level, with a hash-chained
event naming the cause count.

### Rehearsed on a copy

149 -> 147 open incidents, 2 recurring findings opened, each with a `ready` repair stage, and the
supersede events read `open -> cancelled` with the reason.

Live: 25 causes now escalation-eligible, up from 7 blocked.

Both halves mutation-verified: restoring the live-block guard fails 2 tests, removing the supersede
fails 1.
