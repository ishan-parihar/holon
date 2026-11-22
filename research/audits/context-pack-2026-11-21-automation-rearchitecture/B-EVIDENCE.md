# B-EVIDENCE — what the live instance and the source actually measure

Every figure below is re-derivable by `census_rearchitecture.py` in this directory, which is read-only
and leads its output with its own timestamp. **The heartbeat is live**, so these are a snapshot at
`2026-11-21T00:31:42Z` on repo `3c84da4`; a count taken later is a different count. Population for
every row: the live instance database, opened `immutable=1` so the census takes no lock.

## B1 — The refusal estate is near-total, and backoff dominates it

| measure | value |
|---|---|
| dispatches, all time | **17,600** |
| … outcome `refused` | **17,205** |
| … outcome `dispatched` | **389** |
| … outcome `crashed` | **6** |
| dispatches today (`spawned_at` ≥ start of day) | 45: **44 refused, 1 dispatched** |

Refusal reasons, grouped from `dispatches.why` over the last day (a dispatch may name two causes, so
the rows overlap):

| reason as recorded | n |
|---|---|
| `the work it could claim is backing off after repeated failures` | 839 |
| `no claimable work` | 496 |
| `executive has delivered its allowance for the day (12 of 12 results); … backing off` | 154 |
| `the only work it could claim is backing off after repeated failures` | 116 |
| `career-pipeline has used its daily attempt ceiling (40 of 40 runs started); … backing off` | 96 |
| `freelance-agency has used its daily attempt ceiling (40 of 40 runs started); … backing off` | 88 |
| `freelance-agency has used its daily attempt ceiling (40 of 40 runs started)` | 88 |
| `executive has delivered its allowance for the day (12 of 12 results)` | 85 |

**Backoff is named in roughly a thousand of the day's refusals; the ceilings named in a few hundred.**
R3 removes the ceilings. Backoff is the larger term, and R6 keeps it.

## B2 — Runs fail two times in three, and the class column is blank for half of them

| measure | value |
|---|---|
| runs, all time | **1,074** |
| … `succeeded` | 316 |
| … `failed` | **711** |
| … `timeout` | 47 |

Failures by the class the kernel wrote on the row:

| `runs.failure_class` | n |
|---|---|
| **(null) — no class written** | **351** |
| `unknown` | 217 |
| `no_output` | 74 |
| `permission` | 69 |

**568 of 711 failed runs (80%) carry no usable mechanism**: a third have no class at all and a third
say `unknown`. The remaining 143 are `no_output` and `permission`.

## B3 — The schedule health columns disagree with each other

| measure | value |
|---|---|
| schedules, total | **88** |
| … enabled | **50** |
| … recurring | 62 total, **27 enabled** |
| … wake | 26 total, **23 enabled** |
| … `failure_streak <> 0` | **0** |
| … `missed <> 0` | **22** |
| … `next_run_at IS NULL` | 15 (of 88) |
| schedule kinds the vocabulary declares | `wake`, `recurring` — there is no `event` kind |

`failure_streak` is zero on every row while 22 rows carry `missed`. The estate is not reporting its
own condition through the column that is supposed to carry it.

## B4 — The estate

| measure | value |
|---|---|
| departments | 11 (10 active) |
| employees | 29 (20 active, 9 probation) |
| tasks | 4,675 |
| operations (`kind='recurring'`) | 62, of which **27 enabled** |
| adopted automations (separate registry) | 37 rows: 34 systemd-user, 3 crontab; `health` NULL on all 37 |
| installed user timers not in that registry | 5 |
| crontab jobs, daemon dead | 3 |

## B5 — The two retry mechanisms, and what they do not share

Measured from source, not from a doc:

| fact | value | source |
|---|---|---|
| `backed_off()` reads `runs.failure_class` | **false** | `holon/execution/service.py` |
| `backed_off()` groups by | `t.parent_id, t.stage` | same |
| `backed_off()` ladder | `min(10min * 2 ** (n - n0), 1 day)` | same |
| `backed_off()` threshold key | `[healing] run_failures_for_incident` | same |
| `_retry_or_fail()` reads `runs.failure_class` | **false** | `holon/execution/work.py` |
| `FAILURE_CLASSES` the vocabulary declares | `permission`, `route_timeout`, `missing_dependency`, `invalid_configuration`, `tools_refused`, `no_output`, `deadline`, `unknown` | `holon/core/vocab.py` |
| `DISPATCH_OUTCOMES` | `dispatched`, `refused`, `crashed`, `spawn_failed` | same |
| `take_due()` advances `next_run_at` before the firing | **true** | `holon/execution/schedules.py` |

So the kernel has three vocabularies — how a **run** failed, how a **dispatch** ended, and how a
**schedule** is doing — and no code path joins them. `backed_off()` is the only mechanism that gates
the work, and it is blind to all three.

## B6 — The working tree

56 dirty paths at `3c84da4`. The repo's own law makes uncommitted code under `holon/` live on the next
heartbeat tick, and `holon doctor` reports that as an error.