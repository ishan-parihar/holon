---
status: superseded
date: 2026-11-16
description: "Rev 2. Superseded by docs/plans/2026-11-16-open-gaps-grounded.md, which re-measured every row against efff036 and executed T1. This file is kept for one thing only: it carries the retraction of T5 and two corrections the successor's §6 gets wrong."
tags: [plan, gaps, superseded, red-team]
superseded-by: docs/plans/2026-11-16-open-gaps-grounded.md
---

# 2026-11-16: the open gaps — SUPERSEDED, kept for two corrections

**Do not execute from this file.** The live ledger is
[`2026-11-16-open-gaps-grounded.md`](2026-11-16-open-gaps-grounded.md), which
re-measured every row against `efff036`, and whose T1 is already committed
(`9437407`: the lint gate's two errors are closed).

This file is kept because two things in it are not in the successor, and one of
them is a **retraction of the successor's T5**.

## 1. T5 is retracted — the operator has answered the question

Both plans carried the same T5: report (or refuse) wake schedules against
`[lanes] max_body_firings_per_day`. The operator's ruling is that the platform
must **not** limit operationalisation. Measured, that ruling costs nothing,
because the dial constrains nothing today:

| layer | bound | enforced | live effect |
|---|---|---|---|
| creation | `[lanes] max_body_firings_per_day` = 4 | `add_operation` only | **none** — all **31** enabled operations are **<=2/day** |
| claim | `[budget] max_runs_per_dept_per_day` = 40, `max_results_per_dept_per_day` = 12 | every dispatch, per dept per 24h | **active** — `budget.cap` fires live |
| claim | `max_concurrency`, `smoke_blocked`, `backed_off` | every dispatch | active |

So the dial is **redundant for cost** — the budget ceiling is strictly better,
being per-department, per-24h, counted from real runs, and naming the number that
refused — and **not redundant for architecture**: it is the only bound that asks
*"must an agent do this?"* before anything runs, with `--command` (make it a
script, zero sessions) and `--why` (record the reason) as its two answers.

It is **dormant, not limiting**. Extending it to wakes would make it limiting for
the first time, which is what the operator ruled against.

**Remaining work in this row: one documentation line.** BYLAWS should say the dial
governs *operations* and that wakes are bounded by
`[budget] max_runs_per_dept_per_day`. Not a tranche — a sentence.

## 2. Two corrections the successor's §6 gets wrong

The successor strikes my hermeticity row and attributes a defect to my commit
`adf78fa`. Both were re-verified against the tree and **neither reproduces**:

**(a) "T4 struck — every module fails identically alone and in the run."**
Measured on `efff036`, one module does not:

```
python3 -m unittest tests.test_operations   -> Ran 24 tests ... OK
python3 -m unittest tests.test_mcp.OneFence -> Ran  2 tests ... OK
```

Both pass alone while both appear in the full run's failure list. The
deterministic 17 do fail identically alone and in the run; the ~6 that rotate
do not. The row stands, narrowed to those.

**(b) "`adf78fa` left `rc == 1` where it made it 2."** Not reproduced, including
by the successor's own tests:

```
holon dispatch                       -> rc=2
holon adapter test                   -> rc=2
holon operation add --steps bad      -> rc=2
python3 -m unittest tests.test_capability_exit  -> Ran 10 tests ... OK
python3 -m unittest tests.test_exit_contract    -> Ran  8 tests ... OK
```

If a specific case exists, it is not in either suite and not on any
`UsageError` raise site. The line drawn in `adf78fa` stands: lookup misses
(`no such capability`, `no unit`) stay 1, because the contract defines 1 as "a
lookup missed"; the `--force` safety gates stay 1, because an agent reading 2
there would fix its argv and retry a destructive operation.

## 3. What still stands from rev 1

The triage, the dependency ordering (gate first; hermeticity before the
deterministic failures), the G-G stage-goals handover with both shapes written
out, and the G-C/G-D/G-E Chair actions. The successor carries all of these.
