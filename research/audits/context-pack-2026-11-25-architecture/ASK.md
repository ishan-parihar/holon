# The whole system-architecture audit

Five prior rounds covered the authority hierarchy, grading floors, the lifecycle flip, the dossier
and the breaker. Their findings were verified one by one (most refuted or already recorded). This
round is different: it asks for the **whole-architecture** verdict, not a defect list.

The owner is blind to the system and has asked for the architecture that would let a Chair run it
through a CEO and department heads without reading code. Answer as an architect, not a reviewer.

## Q1 — Bottlenecks, fragmentations, integration gaps

Rank what actually blocks work, and say what each costs. Three candidates measured in the tree:

- **Dispatch is schedule-driven, not queue-driven.** `claim` (dispatch-claim.py:520-572) takes
  `ORDER BY t.priority, t.created_at, t.rowid LIMIT 1` — one task per firing. MEASURED: 864 ready
  stages, **779 with no recurring parent**, so no clock will ever fire for them.
- **Two back-off mechanisms, two labels.** `backed_off()` (refusal-two-labels.py:5574) returns only
  the breaker's set when armed; `_gated_modes` (:4153) resolves a mode by probing the stages of a
  work's *ready* tasks, so a gate at `verify` on a work whose ready tasks are `research` resolves no
  mode. MEASURED in the live log: 13,129 refusals say "backing off", 6,946 say "circuit breaker".
- **Liveness is stamped last.** `_tick_locked` stamps `.clock/last_tick` at :4665-4678 after the
  sweeps, the dossier probe (a 30s subprocess each) and the schedule loop; `take_due` has already
  advanced every due schedule's `next_run_at` in its own transaction. A tick killed at the unit's
  default 90s consumes windows that never fire and reports `heartbeat.stale`.

What is the real top bottleneck, and what is the smallest change that removes it?

## Q2 — Redundancy to consolidate

- `max_employee_grade` exists twice: `work.py:310-341` (SQL) and `org.py:680-712` (Python).
- Four helpers answer "why did this dispatch refuse": `_gated_modes`, `_refusal_sentence`,
  `_refusal_reason`, `_claimable_for`.
- The outputs join is hand-written 15 times across work/dossier/grading/service/balance/doctor/cli.
- `Claimant.is_head` and `is_ceo` are written per claimant (`service.py:1164-1166`) and read nowhere;
  `is_ceo` costs an `org.ceo()` query on every construction.
- 81 of 103 files under `tools/` have no reader (14,832 lines), and `.audit-tmp/` is 17 tracked
  files that `.gitignore`'s own comment says should not be tracked.

What should be deleted outright, what merged, and what must be kept despite looking dead?

## Q3 — The verifiability gap (the owner's own finding)

`invariant-binding.py` shows `binding_resolves` (:1458) and `ref.guard` (:818). Seven
`tools/invariants/*.sh` are the live `[checks.class]` falsifiers for AD-001..AD-007, and their
reader is the *instance* config, not this repo — so deleting one silently disables a bound check and
**lint would not catch it**. `ref.guard` verifies a ledger row names an existing *test*; it does not
verify an AD/RG names a *runnable* check.

The owner's requirement: every AD and every RG must be **verifiable by the system's own integrity
run**, not merely documented. Design that. What exactly should lint resolve for an AD/RG, what is
the failure message, and what does it cost to run every tick?

## Q4 — Feature and operational upgrades for an agentic org

The target is an agentic org where the Chair sets missions, a CEO enforces metrics across
departments, and HODs operationalize through staff and infra — with the Chair reached only for
critical items. The chain exists (`approver-chain.py`, `resolve_approver` :717-738, HOD → CEO →
Chair) but: there is no criticality key (routing reads only grade + task_class), no escalation
(`graph.approval_stale` is a warning, and warnings never open incidents), employee approvers are
never notified, and `departments.parent_id` is written but never walked.

MEASURED: 370 approvals ready, **211 on `chair`**, oldest 2026-11-22; authority rows are keyed
`(approver, task_class)` with no department column.

What is the smallest set of upgrades that makes this org run itself, and which of them are
irreversible or need the Chair's signature?
