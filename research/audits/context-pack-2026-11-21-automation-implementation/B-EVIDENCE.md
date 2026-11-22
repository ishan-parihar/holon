# B-EVIDENCE — what the implementation does, measured, and what the live estate now looks like

All figures re-derivable by `census.json` beside this file (read-only, `immutable=1`, timestamped
inside). The heartbeat is live, so these are a snapshot at `2026-11-21T02:05Z` on repo `a787772`.

## B1 — The live estate has gone quiet, and backoff is why

| measure | value |
|---|---|
| dispatches today | 177: **173 refused, 4 dispatched** |
| dispatches all time | 17,732: 17,334 refused, 392 dispatched, 6 crashed |
| ready stages waiting | **296** (215 full, 80 script, 1 fast) |
| open works | 217 |
| runs in flight | **0** |
| runs that ended today | **0** |
| last run to end | 2026-11-20 |

Today's refusal reasons, verbatim from `dispatches.why`:

| n | reason |
|---|---|
| **112** | `the work it could claim is backing off after repeated failures` |
| 24 | `freelance-agency has used its daily attempt ceiling (40 of 40 runs started); …backing off` |
| 24 | `career-pipeline has used its daily attempt ceiling (40 of 40 runs started); …backing off` |
| 12 | `executive has delivered its allowance for the day (12 of 12 results); …backing off` |
| 1 | `community-loo's smoke checks are failing; …backing off` |

**The dominant refusal is the class-blind ladder** — the exact mechanism the breaker replaces. The
4 dispatches that did fire were all `research`; none produced a completed run.

## B2 — The lifecycle is live on the production instance

Migration 0038 has already applied to the live database:

| kind | state | rows |
|---|---|---|
| operation | **testing** | 62 |
| wake | **testing** | 26 |
| adopted | **testing** | 37 |
| any | production | **0** |

R7 verified against real data. `automation_gates` exists with **0 rows**, because
`[healing] breaker_enabled` is still `false`.

## B3 — `failure_streak` is still 0, and that is correct

| measure | value |
|---|---|
| schedules with `failure_streak <> 0` | **0** |
| schedules with ≥15 failed runs under them | 5 |

The fix writes `failure_streak` from `_close_run`. **No run has ended since 2026-11-20**, so it has
had nothing to write. This is a correct zero, not a dead one — and it is worth the reviewer checking
that the reasoning holds rather than assuming it.

## B4 — What the implementation actually changed

| mechanism | before | after |
|---|---|---|
| breaker key | `(parent_id, stage)` — resets every firing | `(subject_key, stage)` — `template:` stable across firings |
| breaker input | `runs.status='failed'` only | `failed` **and** `timeout` |
| classification | `failure_class` only (NULL/unknown on 80%) | phase boundary (100% populated), class picks the budget |
| ceiling disarm | none — edit global + each dept override | `[budget] unlimited`, one switch, values retained |
| gate release | none | `holon lifecycle release` → one probe run |
| script lane class | none (deterministic exit → `unknown`) | `command_error` → efficacy, budget 0 |

## B5 — The guards

304 tests across the affected suites; the new modules carry 1,109 lines of guard code. Every
mutation run against the implementation is recorded in the design record, including **the three
vacuous tests the battery found** — each of the form "with the flag on, nothing is over budget",
which passes whether or not the flag is honoured when no body is in flight.

## B6 — Two defects the implementation's own verification found

1. **A gate with no release.** The breaker could gate an automation and nothing in the tree could
   un-gate one: `enter_probing` required a `check_id` no caller supplied, and no command existed. A
   deterministic script failure was a permanent silent gate — the inverse of R5's goal. Fixed with
   `holon lifecycle gates` / `holon lifecycle release`.
2. **Dead code that read as tested.** `script_spawn_cap()` was added and tested, but `_tick_locked`
   still recomputed the bound inline. The helper was never called; the tick never consulted it.

Both are in the pack because a reviewer should be able to judge whether the *class* of defect is
closed, not merely those two instances.