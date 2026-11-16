---
status: proposed
date: 2026-11-16
description: "The open gaps after red-team rounds 2-7, grounded against tip efff036: every row re-measured this session, nine root causes, and the two tranches the original plan got wrong."
tags: [plan, gaps, red-team, execution]
---

# 2026-11-16: the open gaps, grounded

**Status: nothing here is implemented.** This file replaces the measurements in
`docs/plans/2026-11-16-open-gaps-execution-plan.md`, which was written against
`5b46911` and is superseded on four points (§9). Every row below was re-measured
against **`efff036`** on 2026-11-16.

## 1. The gate, measured

| Gate | Command | Result |
|---|---|---|
| suite | `PYTHONPATH=. python3 -m unittest discover -s tests -t .` | **1,502 tests · 18 failures + 2 errors = 20 red · 16 distinct names** |
| lint | `python3 -m holon --home "$(mktemp -d)" lint --strict` | **2 errors · 43 warnings** |
| doctor | `python3 -m holon --home /home/ishanp/holon doctor` | **7 errors** |

The prior plan said 23 failures. It is **20**, and the difference is the prior
plan counting rows rather than distinct names — `test_a_stage_whose_runs_keep_failing_opens_an_incident`
is one test inherited by five subclasses and appears five times.

## 2. The 20 rows, by root cause

Nine causes. Each was reproduced individually this session; the module was run
alone and in the full suite and behaved **identically both ways**.

| # | cause | rows | nature |
|---|---|---|---|
| **A** | two committed lint errors | 3 | real, docs |
| **B** | `dispatch()` returns a refusal DICT; 7 assertions still expect `None` | 7 | **stale tests** |
| **C** | `genome initiative` has no `axis`/`next_rung` | 2 | Chair (T6) |
| **D** | a fixture declares a cron over the operator's own bound | 1 | real, fixture |
| **E** | `apply()` reaches the runner socket of the fixture's own instance id | 2 | **environment** |
| **F** | the peer's own `adf78fa` left `rc == 1` where it made it 2 | 2 | peer's, stale |
| **G** | a default path under a directory wiped per boot | 1 | real |
| **H** | a lint rule emits `ref.smoke`; the test expects `ref.command` | 1 | real |
| **I** | `extstore.missing` ×2 on a **healthy** fixture | 1 | real |

### B, in full, because it is the largest and the most misdiagnosed

`dispatch()` documents its refusal shape in as many words — *"A REFUSAL IS A
REFUSAL, not a silence. `None` reads as 'the dispatch did not happen'"*
(`holon/execution/service.py:2977`). It returns
`{"stage": …, "dispatched": False, "why": …}` deliberately, and
`holon dispatches` is the read side of it.

Seven assertions still read `assertIsNone(self.k.dispatch(…))` or
`assertIsNotNone(…)`, written against the superseded contract:

- `tests/test_loops.py` ×5 (one test, five subclasses)
- `tests/test_loops.py::AuditHoldout::test_a_sampled_approval_is_recorded_and_judged`
- `tests/test_pipeline.py::DeptSecrets::test_an_unreadable_key_file_refuses_the_run_cleanly`

The last one is the same shape as the peer's F: the peer changed the production
contract in `adf78fa`'s neighbourhood and left the assertions behind. **The
production behaviour is correct; the tests encode the old contract.** Fixing the
tests is the fix, and the assertion becomes strictly stronger: assert on
`["dispatched"] is False` and on the `why` text, rather than on a bare `None`.

### E, in full, because it is not a code defect at all

`apply()` runs the agent's own repair commands **through the runner socket**
(`holon/execution/isolation.py:1392`). The address is
`@holon-runner-<k.auth.instance_id>` (`isolation.py:1037`), and `instance_id` is
**per home** — a fixture gets a fresh id and therefore a socket that will never
exist. The fixture's `[isolation] agent_user` is `os.getlogin()` (uid 1000,
`ishanp`), which exists; the socket does not.

`holon-runner.service` is **active** on this host. The failure is not "no
runner"; it is "no runner for THIS instance". A test that asserts a real ACL
apply must either use the live runner's address or be skipped when the socket is
absent. It cannot be fixed in `holon/` without weakening the boundary the test
exists to prove.

## 3. Decisions

| # | choice | rejected alternative |
|---|---|---|
| D1 | **A before everything**: lint is the cheap gate and three rows hang off it | fix the suite first — the suite contains lint assertions, so lint is upstream |
| D2 | **B as one tranche**: one cause, one contract, seven assertions | seven commits — they share a seam and a single test run proves them |
| D3 | **E is skipped with a reason**, not repaired | point the fixture at the live runner: a test that needs a live service is not hermetic |
| D4 | **F is the peer's**; report it, do not edit their tests | edit them: the assertions are theirs to reconcile with their own commit |
| D5 | **C and T7 stay the Chair's** | rule on the schema unilaterally — `next_rung` exists nowhere in `genome/` |
| D6 | the token dial **reports**, does not refuse (unchanged from the prior plan) | extend the bound into `Schedules.add` — that refuses 26 live schedules |

## 4. Tranches

One commit each, gated before the next. `done when` is an observable check.

### T1 — A: the lint gate goes green
- **unit**: `boundary.conflated` in `docs/design/2026-11-12-the-ventures-migration-record.md`
  (a paragraph asserting one system across stacks A and B, against AGENTS.md law 10);
  `genome rec emit` for the stale `records` zone in `docs/RECORDS.md`.
- **done when**: `lint --strict` on a scratch home reports **0 errors**, warnings ≤ 43.

### T2 — I: `extstore.missing` stops firing on a healthy instance
- **unit**: two `extstore.missing` findings appear for stores the fixture declares
  but does not create, so a **healthy** instance is reported unhealthy.
- **done when**: `test_a_healthy_instance_is_clean_once_the_chair_key_exists` passes.

### T3 — B: the refusal contract, in the tests
- **unit**: 7 assertions updated from `assertIsNone`/`assertIsNotNone` on
  `dispatch()` to `["dispatched"] is False` + the `why` text.
- **done when**: 7 rows turn green and the suite's failure count drops by 7.

### T4 — D + G + H: three one-row defects
- **D**: the `bridge_m1` fixture's `15 */4 * * *` is 6 firings a day against a
  bound of 4. Give the fixture a cron at or under the bound.
- **G**: `test_the_setup_script_lands_where_a_reboot_cannot_take_it` — the default
  still lives under a directory cleared per boot.
- **H**: `ref.command` vs `ref.smoke` — the rule name the test expects and the one
  the linter emits disagree.
- **done when**: those 3 rows pass.

### T5 — RETRACTED (was: the token dial sees the wakes)

**This tranche was written, committed, and reverted. The measurement that killed
it is worth more than the tranche.**

The row asked for a doctor check reporting each employee's wake firings against
`[lanes] max_body_firings_per_day`. It was built, it worked (23 employees, 22 at
`*/15 * * * *` = 96/day, one at 12/day, against a bound of 4), and then the
question underneath it was asked: **is a wake firing a body firing?**

Measured from the dispatch ledger, 500 most recent rows:

| outcome | count |
|---|---|
| `refused` | **481** |
| `dispatched` | **19** |

The refusals name the real ceiling: **311 "no claimable work"**, 72+23
"backing off after repeated failures", 28 "executive has delivered its allowance
for the day (12 of 12)". A wake fires, the employee calls `claim()`, and `claim`
returns `None` when there is no ready work — so the firing buys nothing. The
bound that actually constrains spend is `[budget] max_runs_per_dept_per_day`,
which is active, fires live, and is already visible in those refusal reasons.

So the check compared the wrong numerator to the wrong denominator: it would
have told the operator that 23 employees violate a bound that does not apply to
wakes. That is the failure mode the ledger records most often — a check that
cries wolf, which the reader then learns to skip.

**The row is closed as a documentation line, not a tranche.** `docs/BYLAWS.md`
now states what the cadence dial governs, and a peer's commit measured the
complement: all 31 enabled operations run at or under 2 firings a day against a
bound of 4, so the dial constrains nothing today.

### T6 — C: the stage-goals design (Chair)
### T7 — E, and the Chair's instance actions (Chair)

## 5. Acceptance set

- `unittest discover -s tests -t .` → **the same set twice**, and it is **empty**
  except the rows T6/T7 own (E: 2 environment, C: 2 Chair).
- `lint --strict` on a scratch home → **0 errors**.
- `holon doctor` on the live instance → 0 errors after T7.

## 6. What changed from the prior plan

| prior | now | why |
|---|---|---|
| 23 test failures | **20** | the prior plan counted rows, not distinct tests |
| T4 "the suite is not hermetic" | **struck** | every module fails identically alone and in the run — measured, not assumed |
| 6 defects / 17 failures (T3) | **9 causes / 20 rows** | four causes the prior plan folded into "T3" or missed |
| T3 = fix six defects | **T3 = seven stale assertions** | `dispatch()`'s dict return is deliberate and documented |
| ApplyVerifies = a defect | **environment** | the fixture's instance has no runner socket; the service is active |
| — | **F is the peer's** | `adf78fa` left `rc == 1` where it made it 2 |

## 7. Open question (one)

For T5, is `[lanes] max_body_firings_per_day` a hard ceiling or an advisory
bound? **Default if unanswered**: report only, because a refusal would change
live behaviour for 26 enabled wake schedules.

**Nothing has changed yet.**