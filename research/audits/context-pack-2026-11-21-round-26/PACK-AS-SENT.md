# CONTEXT PACK — context-pack-2026-11-21-round-26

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

# FILE: research/audits/context-pack-2026-11-21-round-26/DESIGN-SUMMARY.md (lines 1,767)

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

# SECTION B-ASK

# FILE: research/audits/context-pack-2026-11-21-round-26/ASK.md (lines 1,44)

# What this round asks

The Holon automation re-architecture is 25 rounds in. Five objectives are implemented, the tree is
green (239 tests, 0 lint errors). Two config flags are the Chair's to set; everything else is code.

The question: **what is still wrong that I cannot see from inside the loop?**

## The pattern I keep finding, and whether it is still present

Rounds 12 through 25 each found one of two shapes:

1. **A reader that consults the wrong population.** The sweep excluded `'unknown'` (12), the
   incident dedupe filtered `stage IS NULL` so it saw half the estate (13), the lifecycle rule
   queried `state_of("operation", work["id"])` when an operation is keyed by `sch_…` (19), and the
   automation-state resolver governed one of three populations (20).

2. **A rule that was documented and never implemented.** `check_id` was printed by the CLI and
   written by nothing (17), the Chair-only flip required a dossier in prose and nothing enforced it
   (16), `_retired_automations()` was defined and never called (14), and the dispatch-boundary hook
   existed in the breaker and was wired nowhere (11).

Both shapes are about **the distance between what a mechanism says and what it does**. Is that
distance still there? Where?

## Four specific things I cannot check from here

- **The breaker's budgets.** Four modes with per-mode retry budgets: `agent` 4, `operational` 1,
  `efficacy` 1, `rubric` 2. A budget of 1 means the *second* failure gates. On a real estate where a
  dependency flaps for ten minutes, is `operational: 1` going to gate a healthy automation and stop
  work it should be doing? Is any budget wrong in a way that makes the breaker either useless or
  over-eager?

- **Whether `testing` now means anything.** The lifecycle state now forces full verification, so a
  `testing` automation never has its verification sampled out. Is that a *meaningful* difference
  from `production`, or is the flip still cosmetic? What would make it real?

- **The first tick after the Chair sets both flags.** The live instance has run with
  `unlimited=false` and `breaker_enabled=false` for its whole life. The moment both flip: ceilings
  disarm, the breaker starts gating on phase boundaries, and 125 lifecycle rows sit at `testing`.
  What breaks first?

- **What the ledger's own shape hides.** Every row names a guard test and `ref.guard` checks it.
  Is there a class of defect this ledger cannot express — one where the test passes and the defect
  is real?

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

# FILE: holon/execution/breaker.py (lines 1,395)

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
from datetime import datetime, timezone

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
        gated = n >= limit
        state = "gated" if gated else "retrying"
        self.conn.execute(
            "INSERT INTO automation_gates "
            "(subject_key, stage, state, mode, streak, gated_at, check_id, note) "
            "VALUES (?,?,?,?,?,?,?,?) "
            "ON CONFLICT(subject_key, stage) DO UPDATE SET "
            "state=excluded.state, mode=excluded.mode, streak=excluded.streak, "
            "gated_at=excluded.gated_at, check_id=excluded.check_id, note=excluded.note",
            (subject, stage, state, mode, n,
             _now() if gated else (row["gated_at"] if row else None), check_id, note))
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
        n = self.conn.execute(
            "SELECT count(*) FROM automation_gates WHERE state='probing' AND probe_at IS NOT NULL "
            "AND probe_at < datetime('now', ?)", (f"-{int(older_than_s)} seconds",)).fetchone()[0]
        if not n:
            return 0
        self.conn.execute(
            "UPDATE automation_gates SET state='gated', probe_at=NULL, gated_at=datetime('now') "
            "WHERE state='probing' AND probe_at IS NOT NULL AND probe_at < datetime('now', ?)",
            (f"-{int(older_than_s)} seconds",))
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
                       failure_class: str | None) -> str | None:
    """Feed a finished run to the breaker. Returns the resulting state, or None if not applicable.

    A run that SUCCEEDED clears its subject's streak for that stage -- a verified success is the
    only thing that may reset a breaker, because a run that merely completed without failing is
    exactly what a flapping automation also produces between flaps.

    A run that failed or timed out counts. Both, deliberately: a timeout is a harness stopped at its
    deadline, and the old breaker's `status='failed'` filter made 47 of them invisible.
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
    return b.record_failure(key, stage, mode, retry_after=budget,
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

# FILE: holon/execution/lifecycle.py (lines 1,204)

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
        self.conn.execute(
            "UPDATE automation_lifecycle SET state=?, since=?, changed_by=?, note=COALESCE(?, note), "
            "dossier=COALESCE(?, dossier) WHERE kind=? AND ref=?",
            (state, _now(), actor, note, dossier, kind, ref))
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
    row = conn.execute("SELECT unit FROM adopted_automations WHERE id=?", (ref,)).fetchone()
    return breaker.subject_key("adopted", (row["unit"] if row else ref))


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

# SECTION E-LEDGER

# FILE: research/audits/context-pack-2026-11-21-round-26/LEDGER-RECENT.md (lines 1,47)

# Regression ledger

Every defect a real run found, with the guard that catches it again. A row names the test that
guards it, and `holon lint` (`ref.guard`) checks that every row names a test that exists -- so a
guard cannot be deleted silently, and a fix that removes its own guard fails the lint.

<!-- 40 of 499 rows: every row from 2026-11-20 onward -->
| 2026-11-21 | **the rubric judge raised AttributeError on every live judgement, behind green lint and 118 passing tests.** `service.judge` calls `self.decider.pass_bar(self.decider.answered_by)`; until now `Decider` had NEITHER `pass_bar` NOR `answered_by`. Measured against the live instance rather than a fixture: the classifier is fully configured (`jev-latest` primary, `pplx-flash-v13-q4` fallback), `decider.on` is True, **40 judgments are on record** in `execution/runtime/work.db`, and the exact expression `judge` evaluates raises. `post_execute` runs inside the heartbeat tick with nothing above it, so the raise takes the tick -- dispatch, retros, incidents, backup -- with it. The call has been in the tree since `0be1120` (2026-11-20). It survived because NO TEST CONFIGURES A LANE: `Decider.on` is false in every fixture, so `judge` never reached the line. `pass_bar` now resolves BY MODEL (exact id, then the stem so a `:latest` tag does not miss) and falls back to `pass_p`; the live instance already carried `pass_p_by_model` with nothing reading it, so this is that key finally getting its reader. Mutation-verified: removing `pass_bar` fails 8 guards, never setting `answered_by` fails 3, keying it on the lane instead of the model fails 2 | `test_the_method_and_the_attribute_both_exist_before_anything_answers`; `test_answered_by_names_the_fallback_when_it_is_the_one_that_answers` |
| 2026-11-21 | **the command handed to a body could reach a DIFFERENT Holon.** `briefs.holon_command` returned `shutil.which("holon")` unconditionally. An installed launcher is a shim that hard-codes its own checkout and PREPENDS it to `PYTHONPATH`, so a body running it while the kernel was imported from another tree talks to a different Holon than the one that prepared its run. Measured: any worktree carrying a new memory migration failed `tests.test_adapters.SupervisorConformance` with `RuntimeError: this instance was migrated by a newer Holon (unknown memory migrations: 0011_dream_lease.sql)`. The conformance body shells out to `holon` exactly as a real body does, so the defect was on the production path, not only in the test -- found while landing this arc's merge. Fix: prefer `-m holon` unless the launcher resolves to the running kernel's own package root; `kernel_env` already prepends that root to `PYTHONPATH`. An install whose launcher IS its tree keeps the launcher, so nothing changes there. Mutation-verified: restoring the unconditional launcher fails 3 guards | `test_a_launcher_elsewhere_is_not_used`; `test_the_live_instance_agrees_with_itself` |
| 2026-11-21 | **a crashed dream pass wedged the watermark, silently and permanently.** `Dream.run` inserted `status='running'` and nothing could tell a live pass from a dead one: no lease, no `target_scope`, and no guard against a second concurrent run. Two consequences, both reproduced by driving the real method before fixing it: (1) `watermark()` read `ORDER BY started_at DESC LIMIT 1` over every row with a non-NULL `watermark_to`, so a pass that STARTED and never finished still advanced it -- a hand-inserted `running` row with `watermark_to='wm-b'` was returned as the watermark, and every later pass started after the gap and never saw those runs; (2) two `holon dream run` calls both proceeded. Fixed with 0011 (lease_expires_at, target_scope, a PARTIAL unique index over `running` only) plus a `reclaim_stale` that fails an expired lease and a `busy` refusal naming the held scope. The lease covers CONCURRENCY, not approval: an earlier cut held the scope through `proposed` and `test_a_new_run_after_the_watermark_is_seen` caught the deadlock -- an unapproved pass would have blocked every later pass. Mutation-verified: restoring the old watermark read fails 2 guards, disabling the reclaim fails 19, removing the busy refusal fails 2 | `test_a_pass_that_never_finished_does_not_move_the_watermark`; `test_an_expired_lease_is_reclaimed_so_the_scope_frees`; `test_a_second_pass_over_one_scope_is_refused`; `test_two_sequential_passes_both_run` |
| 2026-11-20 (B8, the build command) | `service.py::_driver_build` ran a driver's `build_cmd` through `shell=True`, so a `;` or a backtick in a driver file was a second command nobody declared | `test_a_metacharacter_is_data_and_not_a_second_command` |
| Live instance, 2026-11-20 (telegram surface: one send path, two dialects) | the escaping and the parse mode disagreed, and the digest was sent twice. `deliver` sent `parse_mode=Markdown` (legacy, which consumes only `* _ ` [) while `_escape_markdown` escaped the MarkdownV2 set, so every other backslash reached the Chair as content — the live digest read "code\-1" for "code-1" and "at 3:00\!" for "at 3:00!", and a recording transport showed `['\-', '\(', '\-', '\.', '\)', '\!']` on the wire. In the same payload the kernel's unfiltered prose was prepended to the renderer's filtered view, so every item was read twice in two formats, and `_nav_row()` returned a bare row of buttons where `inline_keyboard` is an array of rows, so every /board and /status screen was a 400. The typed commands`_command` took a third path: escaped text with no mode at all and a raw [:3900] slice that could bisect an escape pair into a 400. The suite was green throughout — the three escaper tests asserted that the escaping HAPPENED, which it did — so the class of bug was invisible to every test that existed | `test_the_wire_format_matches_the_parse_mode_and_not_the_prose`, `test_the_command_path_uses_the_same_dialect_and_a_safe_cut` (and `test_a_delivery_carries_the_buttons`, which now asserts the prose is absent when rows exist) |
| Live instance, 2026-11-20 (the serve in an IPv6 black hole) | the dashboard serve could not reach api.telegram.org and every tap went unanswered. The Wi-Fi router advertises an IPv6 default route the ISP does not carry: getaddrinfo returned the AAAA record first, the SYN sat in SYN-SENT, and urlopen's connect waited out its 30 s timeout every poll cycle -- while systemd read "active", NRestarts=0, and no log line existed. Measured: `ss -tnp` showed the serve stuck SYN-SENT to the Telegram IPv6; `curl -6 https://api.telegram.org` timed out while `curl -4` answered 302; the offset file had not moved in two days. The Chair tapped Approve, the serve consumed the callback, and every outbound call (the two-tap confirmation, the action result) failed silently as {"ok":False} -- nothing reached the phone and nothing said why. The same code path served fresh `deliver` processes, which is why digests still arrived while taps died | the adapter now filters getaddrinfo to IPv4 with the measurement in a comment, and every failed API call writes one stderr line the journal carries (`test_the_wire_format_matches_the_parse_mode_and_not_the_prose` guards the send path; the IPv4 filter itself is proven live: `ss` shows ESTAB to <THIRD_PARTY_IP>:443, a real sendMessage returned ok:true, and a nav:status callback edited the real message on the phone) |
| Live instance, 2026-11-20 (telegram: the commands still answered in kernel JSON) | the dialect was fixed (8fb4e60, 90d9a4f) but /status, /board and /approvals still answered with raw `holon --json` stdout -- the operator read 5,875 bytes of `{"work": {"cancelled": 138...` cut at 3900 on the phone, and the same JSON went out under a second nav vocabulary ([Status][Board][Approvals] from _nav_row vs the renderer's nine buttons). The migration had covered seven of nine screens; board and status were left returning `k.run` output, and the board's query was worse: `task list --stages ready` passed "ready" as the BOOLEAN --stages flag's value, so the query was a usage error whose error-dict rendered as an empty board | `test_the_commands_render_screens_not_kernel_json`: each command's payload must not start with `{`/`[`, must carry the renderer's nine-button nav, and /status /board /approvals must contain their human content (the status summary, the ready list, the approval rows for ALL approvers); the approvals screen now reads `plan queue --approver all` (emp-routed approvals visible), `_nav_row` deleted, `/help` uses the same nav |
| Live instance, 2026-11-20 (the serve that ran last week's code) | the dashboard serve loaded holon_telegram.py at start (Nov 19 05:21) and ran that code for a day while three rounds of button fixes shipped under it: every tap was consumed by the OLD code, every answer was built by the OLD code, and nothing anywhere said the process was stale. `deliver` is a fresh process per digest so the digests looked healthy; only the buttons were dead. systemd read "active", the offset never moved, and no check compared the process start to the file mtime. Fixed the instance by restart; fixed the class by a doctor check: `telegram.serve` compares /proc/<pid>/stat's start time to holon_telegram.py's mtime and errors when the serve predates the code | `test_a_serve_that_predates_the_code_is_an_error`, `test_a_serve_started_after_the_file_is_silent`, `test_a_machine_without_the_unit_is_silent` (`tests.test_integrity.TheServeRunsTheCodeOnDisk`) -- a stale serve is an ERROR, a healthy restart is silent, and a machine with no serve is silent |
| Live instance, 2026-11-20 (the click that looked dead, and the crash loop nobody heard) | three hardening defects, each measured on the live instance. (1) The Notion mirror crash-looped 7,000+ times over eight days and NEVER opened an incident: `_notion_mirror`'s "failing on every pass" branch emitted a warning, and the heal loop opens an incident only on severity == "error" -- the check worked, the escalation did not, and the only trace was item #41 of 93 on the health screen. (2) The two-tap gate's first press only sent a NEW message ("Confirm: ... Press the same button again"); on a phone that scrolls past unread, the button still read Approve and nothing on screen changed, so the Chair pressed Approve and reported "nothing changed or worked". (3) `notify()` built the prose from UNFILTERED rows (incidents included) while the renderer's inbox filtered to OWED_KINDS, so an incident-only heartbeat sent "Holon needs you: - incident ..." above a body reading "Nothing needs you. No decisions or questions are waiting for you." -- one message claiming two opposite things | `test_a_mirror_failing_on_every_pass_is_an_error_not_a_warning` (asserts the SEVERITY, because the severity IS the delivery mechanism -- asserting only the message kept passing while the incident stayed unopened); `test_the_first_tap_changes_the_message_that_was_tapped` (asserts the edit hits the tapped message_id); `test_the_prose_never_contradicts_the_rendered_inbox` (the renderer's view never wears the prose's claim, and deliver sends the render whenever it has rows so the two are never spliced) |
| Implementation round, 2026-11-21 (the fix for a blind column was switched off by default) | The fix for "`failure_streak` is blind to run failures" wrote the column from `_record_automation_outcome`, which began `if self.breaker is None: return` — so the operator's column was maintained only on an instance that had also switched on the breaker, and `[healing] breaker_enabled` defaults to **false**. The live estate would have reported `failure_streak=0` through every future failure, which is exactly the defect the fix was written to close. Two mechanisms, one writer, no coupling: the column is now written unconditionally, the breaker remains optional below it, and a source-level guard asserts the ORDER (`test_the_streak_update_is_not_guarded_by_the_breaker`) because no behavioural test can distinguish the two orderings once the breaker is enabled | `test_a_failed_run_updates_the_streak_with_the_breaker_off`, `test_the_streak_update_is_not_guarded_by_the_breaker` (`tests.test_breaker`) |
| Implementation round, 2026-11-21 (the retry budget was computed and then thrown away) | `disposition_for` returned `(mode, retry_budget)` describing how many attempts a failure deserves — 0 for a refused environment, 1 for an undiagnosed one, the agent threshold for a transient route failure — and `record_run_outcome` discarded it (`mode, _ = ...`), while `Breaker.record_failure` recomputed the limit from `BREAKER_THRESHOLDS[mode]` alone. The two rules disagreed, and the disagreement fell on the largest group in the estate: **615 of 758 failed runs (81.1%)** carry no usable class, so the undiagnosed case that should stop after one probe was retried four times. `record_failure` now takes `retry_after`, and `record_run_outcome` threads the disposition's budget into it | `test_the_unclassified_case_gets_one_probe_not_four`, `test_a_transient_failure_still_gets_its_full_budget`, `test_an_environment_failure_spends_nothing`, `test_the_caller_and_the_gate_agree_on_the_threshold` (`tests.test_breaker`) |
| Implementation round, 2026-11-21 (a released gate's failed probe destroyed its own repair binding) | When the Chair released a check-bound gate into one probe run and that run failed, `record_run_outcome` called `record_failure(..., check_id=None)` rather than `record_probe_failure`. `ON CONFLICT DO UPDATE SET check_id=excluded.check_id` then wrote NULL over the one field that said "this re-arms when `unit.down` passes", so a check-bound gate became a gate whose repair nothing could detect; the streak was handed a fresh increment instead of keeping the one already spent, and `probe_at` was left set on a row that was no longer probing. `record_probe_failure` — the method written for exactly this case — had **no callers**. The run-close path now branches on `is_probing` and re-locks | `test_a_failed_run_on_a_probing_subject_keeps_its_check_id`, `test_a_failed_probe_re_locks_without_refunding`, `test_the_probe_path_is_reachable_from_a_run` (`tests.test_breaker`) |
| Implementation round, 2026-11-21 (the lifecycle's actor defaulted to the Chair) | `Lifecycle.declare(..., actor=CHAIR)` and `Lifecycle.set_state(..., actor=CHAIR)` meant any caller that omitted `actor` — a future CLI command, a repair path, a test — could move `testing → production` with nobody behind it. R4 reserves that flip to the Chair, and a default is not an authorization: it is the absence of one, spelled so that it reads as one. Both parameters are now required, and a test asserts the signature carries no default | `test_the_signature_does_not_default_to_the_chair`, `test_a_caller_that_omits_the_actor_is_refused`, `test_declare_does_not_default_to_the_chair_either` (`tests.test_lifecycle`) |
| Implementation round, 2026-11-21 (the dossier asserted a token measurement that does not exist) | `_token_summary` computed `known = count(*) > 0`, true of nearly every work in the estate, while **6 of 1,079 runs carry tokens and 0 carry a cost**. A dossier printing `known: true` over any work with a history asserts a measurement that was never taken — the same failure the measured-writes section exists to prevent, committed by the tokens section itself. It now reports `known`, `coverage`, `runs_with_tokens` and `runs_with_cost`, and an unmeasured cost reads as UNKNOWN with the reason attached | `test_known_is_false_when_no_run_reported_usage`, `test_known_is_true_only_when_a_run_reported`, `test_tokens_are_unknown_when_no_usage_block_was_reported` (`tests.test_dossier`) |
| Round 7, 2026-11-21 (the breaker recorded gates that nothing consulted) | `gated_task_ids()` was written to turn a gate into a claim-path exclusion and **had no caller**: `backed_off()` still ran the legacy `runs` ladder alone, so a gated automation was claimed and run on every tick. A gate the operator can see and the runtime ignores is worse than no gate, because the operator believes the work is stopped. Two integration tests had passed over it: one asserted on `backed_off()`'s own output, which the legacy ladder produced for an unrelated reason, and one built a one-off work that reached `max_attempts` and failed before any retry stage existed — so the exclusion list was empty either way. `backed_off()` now unions the breaker's gated subjects, and the guard drives a RECURRING operation with two firings, where the second firing is a new work with a new id and only a `template:` gate can exclude it | `test_a_gate_spans_firings_and_stops_the_next_one`, `test_the_exclusion_is_derived_from_the_gate_table`, `test_the_config_key_is_read_and_the_breaker_injected` (`tests.test_breaker`) |
| Round 7, 2026-11-21 (a peer's path-restore destroyed six rounds of uncommitted kernel edits) | A peer commit (`ec847ad`, "a probe that checked out individual paths from an earlier commit reverted these…") restored their own in-flight work by path, and the same checkout reverted every edit of mine to *tracked* files — `vocab.py` lost all six new enumerations, `service.py` lost the config keys, the `unlimited`/`script_spawn_cap`/`_retired_automations` helpers, the breaker injection, the claim-path union and the bounded script sweep, `work.py` lost `_close_run`'s hook and the `command_error` class, and `cli.py` lost all eight `lifecycle` commands. The new modules and tests survived because they were untracked. Restored in full and re-verified (313 tests, lint 0 errors), but the standing lesson is the one AGENTS.md already states: the heartbeat imports the working tree, so an uncommitted edit is live, and a peer's edit is a force that removes it. Six rounds of work existed nowhere but this tree | `test_the_config_key_is_read_and_the_breaker_injected`, `test_the_switch_exists_and_defaults_to_false`, `test_a_nonzero_script_exit_is_a_command_error` (`tests.test_breaker`, `tests.test_unlimited`) |
| Round 8, 2026-11-21 (one automation, three identity spaces, no translation) | `automation_lifecycle` keys an operation by its SCHEDULE id (`sch_…`) because that is what an operator enables and disables; the breaker and the dossier key it by its TEMPLATE task id (`template:tsk_…`) because that is what is stable across firings; adopted units are named by neither, but by their unit name. Left unjoined, `holon lifecycle dossier sch_…` fell through `_subject_parts` to a query on an empty parent id and printed a dossier reporting **zero runs and zero writes** for a live operation — which reads as "this automation has never done anything" rather than as "I asked with the wrong id". `lifecycle.subject_key_for()` is now the one place the three are translated, `adopted` is a breaker subject kind (R7 puts the lifecycle over adopted units, and a subject that cannot be keyed cannot be gated or measured), and the CLI accepts the id the operator holds. Verified on the live instance: `sch_01M4V0VTYFQY6JKR7136JJPZ1N` resolves to `template:tsk_01M4V0VK82KB0V19GQTZ8JM7KB` and yields **2 runs (both succeeded), 5 outputs**, where the raw schedule id yielded 0 and 0 | `test_an_operation_resolves_to_its_template_subject`, `test_a_wake_schedule_resolves_to_its_schedule_subject`, `test_an_adopted_unit_resolves_to_its_unit_subject`, `test_every_lifecycle_kind_resolves`, `test_a_schedule_id_resolves_to_a_populated_dossier`, `test_an_unresolvable_operation_is_refused_loudly` (`tests.test_lifecycle`, `tests.test_dossier`) |
| Round 9, 2026-11-21 (the success condition had no instrument) | The re-architecture's success condition is "zero human interventions with zero silent failures, measured over an unattended window" — three measurements, and none had a surface. `holon status` counts points in time, `holon doctor` gates, and `dispatches.why` was a column nobody read, so the estate could not say whether it had been silent. `holon window --hours N` now reads it, and names silent failures as three shapes rather than lumping them: an unexplained run (failed with neither a class nor evidence — while `unknown` is explicitly NOT this, because "the log does not say" is a recorded answer), an unexplained refusal (blank `why`), and a stuck schedule (failing with no gate and no incident). Read against the live instance it returned 104 runs (70 succeeded, 34 failed), 2,026 refusals of which 908 were pure backoff, 0 silent failures, and 6 human interventions — all open incidents, none gated | `test_a_failure_with_no_class_and_no_evidence_is_silent`, `test_the_unclassified_share_is_reported_separately`, `test_an_empty_reason_is_silent`, `test_a_gated_automation_is_a_human_intervention`, `test_since_matches_the_shape_of_db_now` (`tests.test_window`) |
| Round 9, 2026-11-21 (a window bound formatted as `33.33.701Z`) | `_cutoff` built its bound with SQLite's `strftime('%Y-%m-%dT%H:%M:%S.%fZ', 'now', ?)`, emitting `2026-11-20T03:19:33.33.701Z`: SQLite's `%f` is SECONDS plus a 3-digit fraction, not a fraction on its own, so the seconds appeared twice. Every comparison still sorted correctly — which is exactly why it would have survived review, since nothing failed and only a reader or log parsing the timestamp would notice. The bound is now computed in Python in the kernel's own `db.now()` format and passed as a parameter | `test_since_matches_the_shape_of_db_now` (`tests.test_window`) |
| Round 10, 2026-11-21 (the failure sweep could never revisit its own `unknown`) | `classify_failures` selected `failure_class IS NULL`, so it filled in the 362 runs that ended before the rule existed — and skipped every run the classifier had already looked at and failed to explain, because `_close_run` stores the STRING `'unknown'` and `'unknown' IS NOT NULL`. Measured live: 253 such rows, all recent, 604 of the unclassified failures still holding a non-empty log. A dry run of the widened sweep over the real logs classified all 615 rows and moved **310 of them into an actionable class** — 274 to `permission`, 40 to `route_timeout`, 23 to `missing_dependency`, 11 to `tools_refused`, 4 to `deadline`, 4 to `no_output`, 2 to `invalid_configuration` — leaving 257 genuinely undiagnosable. The largest single movement matters most for the breaker: 274 more failures become `operational`, the disposition that says *stop retrying and repair the grant*, instead of earning an agent's retry budget. A real class is still never overwritten, because a class written at close time came from a log that existed then and `gc` may since have collected it | `test_an_unknown_class_is_revisited`, `test_a_real_class_is_never_overwritten`, `test_a_failure_with_no_log_keeps_its_unknown`, `test_the_selection_includes_the_string_unknown`, `test_the_sweep_reports_what_it_changed` (`tests.test_classify_sweep`) |
| Round 11, 2026-11-21 (the dispatch boundary was written, documented, and never called) | `disposition_for` documents an arm for a dispatch that "ran and was refused before it started; a retry is the same attempt again" → `operational`, budget 0. The only caller passed `"execution"`, so that arm had never run: no gate could ever be keyed on a schedule, because a wake dispatch never claims, produces no run and no stage task, and `subject_for()` returns None. Measured live: **four wake schedules each carrying 807 consecutive refused dispatches** with `failure_streak=0`, no gate, and no incident naming them — 3,228 refusals invisible to the mechanism built to see them, while 147 incidents were already open. `record_dispatch` now keys a refused or crashed dispatch on `schedule:<schedule_id>` with the `"dispatch"` boundary, which is the one function every outcome passes; three refusals through the real path produce a `gated/operational` row the operator can see in `lifecycle gates` | `test_a_refused_dispatch_gates_its_schedule`, `test_a_refused_dispatch_is_operational_not_an_agent_retry`, `test_the_refusal_path_calls_the_breaker_with_the_dispatch_boundary`, `test_a_crashed_dispatch_through_the_recorder_gates_its_schedule`, `test_the_schedule_refusal_is_sweepable_not_permanent` (`tests.test_breaker`) |
| Round 12, 2026-11-21 (a gate that would have double-punished 24 schedules) | Round 11 wired the dispatch boundary to gate on any refused dispatch, and it was wrong in a way only measuring the blast radius showed. `_refusal_reason` builds its text FROM the existing ladders — `over_budget()` for the daily ceilings, `backed_off()` for the backoff — so every live refusal was already owned by another mechanism. Measured: **24 schedules at 808 refusals each**, every one naming "backing off after repeated failures" or "used its daily attempt ceiling", and **none of them broken** — the work they would claim was. A gate stops a schedule waking at all, which is the wrong answer to "its department spent today's allowance", and it would have been indistinguishable from a real fault. The hook now gates only a **crash**: the process raised, there is no reason text, and a schedule whose dispatches keep dying is what a gate is for. A single crash gets one retry, because 6 crashes all-time on 3 schedules is a set of one-off events and budget 0 would have gated all three permanently on a nine-day-old crash with nothing to clear them. Refusals are still counted and still explained in `holon window`; they are simply not a gate. Net new gates on enable: 0, where the naive rule would have opened 24 | `test_a_backoff_refusal_does_not_gate_the_schedule`, `test_a_budget_refusal_does_not_gate_the_schedule`, `test_a_plain_no_work_refusal_does_not_gate_the_schedule`, `test_a_single_crash_gets_one_retry_before_gating`, `test_a_crash_still_gates`, `test_the_recorder_still_counts_refusals_it_does_not_gate` (`tests.test_breaker`) |
| Round 13, 2026-11-21 (an incident dedupe that looked at half the incidents) | `_incident_open` normalises a cause's identity correctly — `incident_key` strips the department prefix and the `Incident: ` label, and its docstring records that the exact doubling it prevents once reached **415x2 and 406x2** on the live instance. But the query behind it scanned `WHERE stage IS NULL`, and an incident occupies TWO shapes: a work with no stage, and a stage task (`stage='plan'`, status `ready`). The two populations never saw each other, so the normalisation could not help and the stream doubled anyway. Measured 2026-11-21: **294 open incidents were 146 causes — 148 duplicates**, every single title appearing in both shapes. `_resolve_failure_incidents` carried the same filter, so only one copy was ever considered for closure and the other could sit open after the cause recovered. Both now scan every live incident row; the resolver also matches the prefixed title shape (`'%runs keep%'` rather than `'Incident: runs keep%'`). Three mutations verified: restoring either `stage IS NULL` filter, and dropping the status filter | `test_a_stage_copy_of_an_open_incident_is_a_duplicate`, `test_a_different_cause_is_not_a_duplicate`, `test_a_recovered_stage_copy_does_not_block_a_new_incident`, `test_the_query_covers_both_populations`, `test_resolving_a_failure_incident_sees_stage_copies` (`tests.test_breaker`) |
| Round 14, 2026-11-21 (a schedule gate nothing read, and a retired state nothing performed) | Two halves of one defect, both found by asking who READS what the lifecycle and the breaker write. Round 11 began recording gates on `schedule:<id>` for crashing dispatches; nothing read them. `gated_task_ids` joins `tasks` and can only produce `template:` or `work:` keys, so no task ever maps to a schedule gate, and the tick's dispatch loop never asked — the same defect round 7 fixed for work gates, one population over, and worse because the gate's note says the schedule keeps crashing while the schedule keeps crashing. Separately, `_retired_automations()` was **defined and never called**: `retired` was a lifecycle state with a behaviour that nothing performed, so retiring an automation changed a row and nothing else. `Kernel.schedule_gated()` now answers for a schedule and `_tick_locked` consults both before firing. Verified end to end on a scratch instance: a healthy schedule fires, the same schedule gated reports `{'schedule': …, 'gated': True}` and does not fire, `lifecycle gates` shows it, and after a Chair release it fires again | `test_a_gated_schedule_is_reported_as_backed_off`, `test_an_ungated_schedule_is_not_reported`, `test_the_gate_is_released_by_a_probe_and_then_cleared`, `test_the_tick_skips_a_gated_schedule`, `test_a_retired_schedule_is_also_skipped` (`tests.test_breaker`) |
| Round 15, 2026-11-21 (a gate in `probing` was invisible and unreleasable) | Sequence 1 of the round-6 review, confirmed live in round 15 by asking who READS `probe_at`: it was written on release and cleared on resolution, and nothing read it. `gated_subjects()` filtered `state='gated'`, so a gate released to `probing` vanished from `holon lifecycle gates`; `release()` refused it because `is_gated` is False, so there was no path back. A probe may never resolve at all — the work was deleted, the dispatch crashed before creating a run, the schedule was retired meanwhile — and then the row is a tombstone nothing can see and nothing can clear. `gated_subjects()` now lists `gated` and `probing`, `release()` accepts both, `revert_stale_probes()` returns a probe older than 15 minutes to `gated` (seven heartbeats: a probe that has not resolved was not going to), and the CLI shows the state and says what a probing row means | `test_a_probing_gate_is_listed`, `test_the_operator_list_distinguishes_probing_from_gated`, `test_a_probing_gate_can_be_re_released`, `test_a_stale_probe_reverts_to_gated`, `test_a_fresh_probe_is_left_alone`, `test_the_sweep_is_idempotent` (`tests.test_breaker`) |
| Round 16, 2026-11-21 (the Chair-only flip required evidence in prose and nothing enforced it) | `Lifecycle.set_state` has accepted a `dossier` argument since it was written, and `set_dossier`'s docstring states the rule plainly: "a Chair flipping to production with no dossier attached is a decision taken without the evidence R5 exists to produce." Nothing enforced it. R4 gives the Chair the grant and R5 exists to produce what the grant should rest on; this is the join between them, and it was a comment. The flip now refuses without a dossier — either attached in the same call or already on the row — and the refusal names what is missing and the command that produces one. Narrow on purpose: `testing -> production` only, because retiring, returning to testing and declaring grant nothing and a rule blocking them would be an obstacle rather than a guard. A BLANK string does not count: `dossier=""` is the absence of evidence wearing evidence's clothes. The `holon lifecycle promote` command gained `--dossier` and surfaces the rule's own message, since letting it fall through to "authentication is not configured" would send the operator to look at keys for a problem about evidence | `test_the_flip_is_refused_without_a_dossier`, `test_the_flip_succeeds_with_a_dossier`, `test_an_attached_dossier_counts`, `test_returning_to_testing_needs_no_dossier`, `test_retiring_needs_no_dossier`, `test_a_non_chair_is_still_refused_even_with_a_dossier`, `test_a_blank_dossier_does_not_count` (`tests.test_lifecycle`) |
| Round 17, 2026-11-21 (the sweep over callers, and a half-restored file that would not compile) | Ran the "who calls this?" sweep round 14 predicted, listing callers per function across the four new modules. It found five with no kernel caller: `breaker.streak` and `breaker.list_gates` (tested, unused API), `lifecycle.is_production` and `lifecycle.by_state` (same), and `breaker.revert_stale_probes` -- added in round 15 with four tests and a docstring, then NOT WIRED, because my round-15 edit landed in a block that rounds 12 and 13 had already moved. It worked and nothing reached it: the third mechanism in this re-architecture to exist on disk and not in the running system. Wired into `_tick_locked` beside `sweep_orphans`, with a source-level guard that names the call so prose cannot satisfy it | `test_the_heartbeat_sweeps_stale_probes`, `test_the_heartbeat_sweeps_orphan_gates`, `test_a_probing_gate_is_listed`, `test_a_stale_probe_reverts_to_gated` (`tests.test_breaker`) |
| Round 17, 2026-11-21 (the check-bound gate that no automation could reach) | `automation_gates.check_id` is documented in `0037` ("the doctor/smoke check whose passing re-arms an operational gate") and printed by `holon lifecycle gates` as "re-arms when: <check_id> passes" -- and nothing in the kernel ever wrote it. Only tests set it, so the half-open path (`enter_probing`) had no caller and R3's correction of the old ladder -- a gate opens when a repair is verified, never because time passed -- was available to no operator. `_guard_triggers` now re-arms the gate of the work whose guard just passed (`_rearm_gated`), binding the guard's own check name; `enter_probing` requires a NAMED check, requires the name to match, and refuses a subject with no check bound. Four guards cover the matching rule | `test_a_passing_guard_opens_the_gate`, `test_a_guard_naming_a_different_check_does_not_open_it`, `test_a_gate_naming_no_check_is_never_auto_rearmed`, `test_the_guard_loop_calls_the_rearm`, `test_the_check_failing_keeps_the_gate` (`tests.test_breaker`) |
| Round 17, 2026-11-21 (a half-restored decisions.py: the tree did not compile) | `holon/capabilities/decisions.py` held a partial round-5 edit that did not compile -- a truncated string literal on line 32, and `DEFAULT_STATE_CHARS` / `LANE_STATE_CHARS` / `_state_cap` / `score` / an env-file-aware `_key` all missing, though `pass_bar` and `answered_by` were present. The kernel imports this at module load, so every `holon` invocation failed: the heartbeat, dispatch, the doctor and the backup all down. Found because the mutation battery produced empty output rather than a test result. Restored all five from the contract the untracked `tests/test_decider_state_cap.py` states: caps measured per lane (2,400 for the local lanes against a 60,000 default), stem-keyed not tag-keyed, `state_truncated` counting what the lane could not hold, a `_key` that reads a bare token, a one-assignment env file, or refuses a shared one unless `key_var` names the variable, and `score()` accepting both tuple and dict levels. 21 tests pass; lint 0 errors || `test_a_measured_lane_is_capped_below_the_default`, `test_the_cap_resolves_by_stem_not_tag`, `test_truncation_is_counted_and_reported`, `test_an_env_file_yields_the_value_not_the_assignment`, `test_a_multi_key_file_refuses_without_key_var`, `test_key_var_selects_from_a_shared_file`, `test_answered_by_records_the_fallback`, `test_score_accepts_tuples_and_dicts` (`tests/test_decider_state_cap.py`) |
| Round 18, 2026-11-21 (a lifecycle state that nothing read) | Ran the caller sweep's second half and found the gap that makes objective 1 half-done: **nothing in the kernel read `automation_lifecycle.state`.** `testing` and `production` are both in `vocab`, both reachable through the CLI, both printed by `holon lifecycle list`, and no branch anywhere differs between them -- measured: all 125 live automations were `testing`, and flipping one to `production` would have changed a column and nothing else. The lifecycle was a LEDGER, not a gate. `Lifecycle.state_of` — written in round 4 and never called — is now the reader, and `_sample_verification` consults it: a `testing` automation's results are NEVER sampled out of verification, because sampling out verification is the entire efficiency of the autonomy policy and exactly what a not-yet-trusted automation must not get. `production` keeps the department's policy unchanged, so this is not a new gate on working work. Narrow on purpose: making `testing` work wait for a human would contradict the design record's "testing is real work on the real cadence" | `test_a_testing_automation_is_never_sampled_out`, `test_a_production_automation_keeps_the_department_policy`, `test_state_of_reads_the_row`, `test_is_production_is_true_after_the_flip`, `test_by_state_groups_rows`, `test_the_kernel_constructs_the_lifecycle` (`tests.test_lifecycle_behaviour.py`) |
| Round 18, 2026-11-21 (the guard I reintroduced in the round that closed it) | `_sample_verification` guarded its new rule on `getattr(self, "lifecycle", None) is not None`, and **nothing ever set `self.lifecycle`** — so the rule was permanently unreachable while its test passed, because the test built the lifecycle by hand. This is the dispatch boundary (round 11), the retired state (round 14) and `revert_stale_probes` (round 17) reintroduced by me in one edit. `Kernel.__init__` now constructs it, guarded, because a pre-0038 instance must still boot. Caught by asking "is the reader constructed?" rather than by the tests | `test_the_kernel_constructs_the_lifecycle`, `test_a_pre_0038_instance_still_runs` (`tests.test_lifecycle_behaviour.py`) |
| Round 19, 2026-11-21 (the lifecycle rule was dead twice, in one round) | Round 18 made `_sample_verification` consult the lifecycle so a `testing` automation is never sampled out of verification. It could not fire, for two separate reasons found one after the other. First, IDENTITY: a lifecycle `operation` row is keyed by its SCHEDULE id (`sch_…`, what an operator enables and disables) and the rule queried `state_of("operation", work["id"])` -- a `tsk_…`. Zero match. Second, PARENT: `_automation_state` resolved a task by `SELECT parent_id ... WHERE id=?` and returned None when there was none -- but `_sample_verification` passes a WORK id, whose parent is NULL, so the helper returned None for exactly the case it existed to catch. Both were invisible to the tests: the first built a lifecycle row keyed by a work id (a shape production never produces), and the second passed vacuously because the sampling path also returns None. Fixed by translating through `subject_key_for` and by `work_id = row["parent_id"] or row["id"]`; the two tests now differ -- a `testing` automation returns None before the sampling decision, a `production` one reaches `skip_verification` | `test_the_rule_resolves_the_work_to_its_automation`, `test_a_testing_automation_is_never_sampled_out`, `test_a_production_automation_can_be_sampled`, `test_an_undeclared_task_has_no_automation_state` (`tests.test_lifecycle_behaviour.py`) |
| Round 20, 2026-11-21 (the lifecycle governed one population of three) | R7 asks for the lifecycle across operations, wake schedules and adopted units. `_automation_state` handled `operation` (resolving the template through its schedule) and claimed to handle `adopted` by looking it up by WORK id -- but an `adopted` row is keyed by `auto_…`, so that lookup could never match, and there was **no `wake` branch at all**: a wake schedule's work was never governed. Worse, the entry point was `SELECT ... FROM tasks WHERE id=?`, and a schedule id or an adopted id is not a task, so both returned None before reaching any branch. Now the entry iterates `vocab.AUTOMATION_KINDS` and answers for whichever population holds the id, then falls through to the work resolution. Each population has its own natural key -- `sch_…` for an operation and a wake, `auto_…` for an adopted unit -- which is why this seam keeps being rebuilt. Verified: all three resolve to their declared state, and a `testing` automation of any kind is held to full verification | `test_an_operation_is_governed_by_its_own_schedule_id`, `test_a_wake_schedule_is_governed`, `test_an_adopted_unit_is_governed_by_its_registry_id`, `test_the_state_follows_a_flip_for_every_kind`, `test_an_undeclared_automation_of_each_kind_is_none` (`tests.test_lifecycle_behaviour.py`) |
| Round 21, 2026-11-21 (the live-crash question, answered) | A peer's gap-delta review closed with the sharpest question in any round: does any unit in the live instance configure a decision lane and reach `service._judge` -- because if so, `main` was crashing in production behind green tests, and if not, the bug had zero blast radius. Verified: the live `[classifier]` is FULLY configured (primary URL, `jev-latest`, a key file, a `pplx-flash` fallback), `decider.on` is True, 40 judgments are on record with `passed` set on all 40, and the exact expression `_judge` evaluates -- `pass_bar(getattr(decider, "answered_by", None))` -- returns 0.85 rather than raising `AttributeError`. The peer's fix (commit `4c2de38`) and my round-17 restore converged: their half added `pass_bar`/`answered_by`, mine added `DEFAULT_STATE_CHARS`/`LANE_STATE_CHARS`/`_state_cap`/`score`/`state_truncated`, and the two are ADDITIVE -- HEAD's version has none of my five names. Both test files coexist and pass (35 tests). Verified rather than assumed, because a half-restored `decisions.py` is what took the tree down in round 17 | `test_a_measured_lane_is_capped_below_the_default`, `test_the_cap_resolves_by_stem_not_tag`, `test_an_unmeasured_lane_keeps_the_roomy_default`, `test_truncation_is_counted_and_reported`, `test_a_call_that_fits_reports_no_truncation`, `test_the_measured_cap_is_not_a_silent_drop_to_nothing`, `test_an_env_file_yields_the_value_not_the_assignment`, `test_a_bare_token_file_still_works`, `test_a_multi_key_file_refuses_without_key_var`, `test_key_var_selects_from_a_shared_file`, `test_a_missing_key_var_resolves_to_nothing`, `test_quotes_are_stripped_from_the_value`, `test_a_missing_key_file_is_absent_not_an_error`, `test_the_bar_follows_the_lane_that_answered`, `test_an_unlisted_lane_keeps_the_configured_bar`, `test_the_bar_matches_by_stem_not_tag`, `test_answered_by_records_the_fallback`, `test_answered_by_is_the_primary_when_it_answers`, `test_score_accepts_tuples_and_dicts`, `test_score_with_no_levels_is_empty_not_a_crash`, `test_a_primary_that_is_down_does_not_leave_the_lane_unanswered`, `test_routing_consults_the_second_endpoint_too`, `test_a_failure_cause_is_read_from_the_second_endpoint`, `test_the_message_names_the_endpoint_that_failed_and_the_one_that_answered`, `test_both_endpoints_down_still_takes_the_safe_default_and_says_why`, `test_a_slow_second_endpoint_is_only_waited_for_where_waiting_is_free`, `test_the_method_and_the_attribute_both_exist_before_anything_answers`, `test_the_bar_resolves_for_the_model_that_would_answer`, `test_an_unknown_model_falls_back_to_the_single_bar`, `test_a_tag_does_not_silently_miss_the_key`, `test_nothing_configured_returns_a_float`, `test_answered_by_names_the_primary_when_it_answers`, `test_answered_by_names_the_fallback_when_it_is_the_one_that_answers`, `test_answered_by_stays_none_when_nothing_answers` (`tests/test_decider_state_cap.py`, `tests/test_decision_fallback.py`) |
| Round 22, 2026-11-21 (the window reading alarmed on every retry) | Ran `holon window` against the live estate for the first time since the 610-run class sweep, and it reported **6 stuck schedules**. All six were `recurring` rows at `failure_streak` 1-2 -- inside the breaker's `agent` budget of 4, several disabled, none actually stuck. The reading defined "stuck" as `failure_streak > 0 AND no gate`, but a streak of 1 is a subject on its FIRST retry, which is the breaker working as designed. An instrument that alarms on every retry is worse than one that misses some: the reader learns to ignore the number, and the real stuck schedule arrives beside a count nobody reads -- which is the failure the reading exists to prevent. Now asks what the breaker asks (`streak >=` its budget) and excludes a disabled schedule (switched off, not failing). Live count: 6 -> 0 | `test_a_schedule_inside_its_budget_is_not_stuck`, `test_a_schedule_at_its_budget_is_stuck`, `test_a_gated_schedule_is_not_reported_stuck`, `test_a_disabled_schedule_is_not_stuck`, `test_the_samples_list_the_same_rows_the_count_counts` (`tests/test_window.py`) |
| Round 23, 2026-11-21 (the two Chair decisions, verified executable) | The goal names two decisions only the Chair can make: disarm every ceiling (`budget.unlimited = true`) and live the class-aware breaker (`healing.breaker_enabled = true`). Both are implemented and both were untested end to end -- a config key that parses and does nothing is the exact defect this re-architecture kept finding. Verified on a scratch instance through the public `holon config set`: `[budget] unlimited` goes False -> True and `script_spawn_cap()` goes 12 -> 0, so the declared ceiling is disarmed while its value stays in the file; `[healing] breaker_enabled` goes False -> True and `Kernel.work.breaker` goes None -> Breaker, with `lifecycle` also constructed. Both are off by default in BYLAWS §6 for the same stated reason: a kernel upgrade must not silently disarm a ceiling the Chair set or start gating claims on a working tree. What remains is the Chair's to run, and `holon config set` is the one-line form of each | `test_an_instance_that_declares_nothing_is_unlimited`, `test_the_switch_exists_and_defaults_to_false`, `test_with_the_switch_off_the_ceilings_are_live`, `test_the_switch_disarms_a_department_override`, `test_the_switch_disarms_the_attempt_ceiling`, `test_the_switch_disarms_the_results_ceiling`, `test_the_ceilings_really_are_live_without_the_switch`, `test_the_numbers_are_still_there_to_be_re_armed`, `test_a_zero_ceiling_means_no_cap_with_or_without_the_switch`, `test_the_script_spawn_ceiling_is_disarmed_too`, `test_the_spawn_cap_is_live_without_the_switch`, `test_the_tick_uses_the_shared_reader`, `test_the_key_is_documented_in_bylaws`, `test_the_breaker_modes_are_declared`, `test_the_breaker_is_off_by_default`, `test_the_kernel_leaves_the_breaker_off_unless_configured`, `test_a_failed_run_reaches_the_breaker`, `test_a_nonzero_script_exit_is_a_command_error`, `test_a_failed_run_updates_the_streak_with_the_breaker_off`, `test_the_streak_update_is_not_guarded_by_the_breaker`, `test_the_config_key_is_read_and_the_breaker_injected`, `test_an_instance_with_the_flag_off_has_no_breaker`, `test_the_refusal_path_calls_the_breaker_with_the_dispatch_boundary` (`tests/test_unlimited.py`, `tests/test_breaker.py`) |
| Round 23, 2026-11-21 (the dirty-tree incident: checked, and not a defect) | `holon doctor` raises `code.dirty` as an error and the heartbeat opens an incident; the live history showed 12 pairs of `Incident: doctor reports code.dirty` + `research: …` created and cancelled milliseconds apart, which reads like churn. Traced: the research stage is the incident's own first stage, cancelled by the sweep when nothing claims it, and `_incident_open` keys on the NORMALISED title across both incident populations -- so the pairs are the loop working (clean tree closes, dirty tree re-mints), not a leak. One incident has been open since 2026-11-16 and the stream stopped. Recorded because a plausible finding is not a finding: the dedup query and the pair pattern together say the mechanism is correct, and the remedy is the Chair's commit | `test_a_failure_with_no_class_and_no_evidence_is_silent`, `test_a_failure_with_a_class_is_not_silent` (`tests/test_window.py`) |
| Round 24, 2026-11-21 (two thirds of all refusals named the wrong cause) | Measured against the live estate: **12,639 of 18,663 refusals (67%)** say "the work it could claim is backing off after repeated failures". Two different mechanisms produce that sentence -- the legacy class-blind time ladder and the class-aware circuit breaker, whose gate may be keyed on a template, a schedule or an adopted unit. Both flow through `backed_off()`, so the words are identical either way. The cost is the reader's lever: an `operational` gate means fix a dependency or a permission, `efficacy` means the criterion or the prompt fell short, `rubric` means the result missed the bar, `agent` means the body kept dying -- and one sentence covering all four sends every operator to the wrong fix. `_refusal_reason` now names the breaker and its mode and the gated subject when a gate caused the exclusion, and keeps the ladder's sentence when the ladder did. Verified: `operational mode: template:tpl_1 (jq is not installed)` vs `efficacy mode: template:tpl_1 (exit 7 twice)` | `test_a_breaker_gate_is_named_in_the_refusal`, `test_the_mode_is_named_not_just_the_word`, `test_the_ladder_sentence_survives_when_no_gate_caused_it` (`tests.test_breaker.py`) |
| Round 25, 2026-11-21 (the two Chair flags together: ceilings off, safety on) | The Chair's ruling behind `[budget] unlimited` is that nothing may be capped -- a statement about BUDGETS. The risk is that a reader takes it as a statement about every limit in the kernel, which would silently disarm the class-aware circuit breaker and put the estate back to retrying a broken harness at every wake: the exact regression the breaker exists to prevent. Verified on the chair-configured shape (`unlimited=true` AND `breaker_enabled=true`, which is what the live instance will run): `over_budget()` returns nothing, `script_spawn_cap()` returns 0, AND `gated_task_ids()` still returns the gated task, AND the refusal still reads "held by the circuit breaker (efficacy mode: …)". The mechanisms are deliberately independent -- `unlimited()` short-circuits `over_budget()` only, and neither `backed_off()` nor `smoke_blocked()` consult it. Two mutations: making the breaker's exclusion conditional on `not unlimited()`, and making the refusal naming conditional on it, each turn a test red | `test_unlimited_leaves_the_breaker_gating`, `test_unlimited_leaves_the_refusal_naming_the_mode` (`tests/test_unlimited.py`) |
| Round 25, 2026-11-21 (the silence check, and 28 in-flight dispatches that were not one) | Objective 5's wording is "zero silent failures", and the reading counts a refusal as silent when `why` is empty. Measured: 487 dispatches have no `why`, which reads like 487 silent refusals -- but 459 of them have `outcome='dispatched'` (a successful dispatch needs no reason) and the remaining 28 have `outcome IS NULL` and `finished_at IS NULL`, spawned in a single burst at 14:01:56 with the heartbeat long since stopped. They are IN-FLIGHT rows whose child never wrote its outcome because no further tick ran, not refusals at all. Recorded as a non-defect: the ledger's own invariant -- "the outcome of every dispatch is a ROW" -- holds, and a reading that counted them as silent would have reported 487 failures where there were none | `test_a_failure_with_no_class_and_no_evidence_is_silent`, `test_a_failure_with_a_class_is_not_silent`, `test_a_succeeded_run_is_never_silent`, `test_refusals_are_counted_and_grouped_by_reason`, `test_an_empty_reason_is_silent`, `test_a_dispatched_row_is_not_a_refusal` (`tests/test_window.py`; `unexplained_refusals` counts only `outcome='refused'`) |
