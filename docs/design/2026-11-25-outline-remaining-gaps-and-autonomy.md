---
status: executed
date: 2026-11-25
---

# Outline — the remaining gaps, and why the estate is not autonomous

2026-11-25. Written after a `/ponytail-audit` pass over the tree **and** a read-only measurement
of the live instance (`HOLON_HOME=~/holon`). Every number below is measured, not
inferred; the commands are named so the next session re-derives them instead of trusting them.

**The owner's question first, because it is the one that matters:** the system was supposed to be
fully autonomous, and 371 approvals are waiting. The answer is not one defect. It is five causes,
and four of them are configuration or policy rather than code.

---

## 1. Why 371 approvals are waiting (measured 09:22, 2026-11-25)

```
371 ready approvals  =  134 routed to the Chair  +  237 routed to employees
Chair's 134          =  113 G3 improvement · 18 G2 incident · 3 G2 improvement
```

**RE-DERIVED 2026-11-25 20:15, and it corrects the figures this document first carried.** The
first draft read `213 to the Chair + 158 to employees`, with 195 approvals above the ceiling. A
peer session raised the CEO's `improvement` row from G1 to **G2** at about 09:00, which moved 79
approvals to her: the split is now 134 / 237 and the population above the per-class ceiling is
**113**, not 195. The live doctor at 13:57Z reports **29 errors / 75 warnings** (was 27 / 73); the
two new errors are `surface.down` (a pooled switchpost route) and `stray.db` (a 0-byte `work.db` at
the instance root, created by a probe). `aos.up` has cleared — the estate is dispatching again.

### 1.1 The per-class ceiling is below the grade the work is minted at — 113 approvals

`authority` holds `*` rows of G2 for eleven employees and G3 for the CEO, but the **per-class**
`improvement` row for the CEO is **G2**. `org.authority_of` prefers the per-class row and falls
back to `*`, so the effective `improvement` ceiling is **G2** while 113 rows are graded **G3**.
`resolve_approver` therefore finds nobody and returns the Chair.

This is the round-86 shape, still live: the two mechanisms are each correct and disagree only in
the queue. The Chair's 2026-11-24 ruling was *CEO authority to grade 3, grade 4 stays Chair*; a peer
session applied it to `*` and to `improvement` at G2, which drained 79 approvals from the Chair.
**What remains is the G3 tier**, and the ruling covers it.

**Seven class rows sit below their owner's wildcard** (`emp_…|improvement|0/1`, and two
`repair|1` rows). The new uncommitted `authority.shadowed` check names that population; the G2
rows routed to the Chair after the first draft's figures were measured are exactly this effect.

### 1.2 The check that would have said so is silent — and the cause is the aggregation

`approvals.unreachable` exists (`tests/test_integrity.py:4751` pins it, round 86 built it) and it
did **not** appear in the live doctor's errors, with 113 approvals sitting above the per-class
ceiling it was written to report.

**Cause, verified at `holon/integrity/doctor.py:1740-1741`:** the ceiling is
`max(k.org.max_employee_grade(c) for c in <every distinct task_class>)`. The generator iterates
`*`, `improvement` and `repair`; the outer `max` makes the number class-blind. Live:
`max_employee_grade('*') = 3` (the CEO), `('improvement') = 2`, `('repair') = 3` (the CEO again,
through the `*` fallback) — so `_emp_max = 3`, and the 113 grade-3 rows are not `> 3`. The comment
at 1735-1739 states this as an intention, which is the defect written down as a design choice.

The counted population is right (`stage='approve' AND status='ready' AND approver='chair'`,
`GROUP BY grade` — no class in the SELECT), so the comparison is the only thing wrong.

**Smallest fix:** group the waiting rows by class and compare like for like, the rule
`resolve_approver` uses; rewrite the comment in the same commit.

**The guard that cannot catch it:** `tests/test_integrity.py:4780-4813` is a source grep for
`approvals.unreachable`, `authority_of`, `_stuck` and `if _stuck:` — the class-blind aggregation
keeps all four strings. No test calls `doctor.run()` and asserts on this finding with a per-class
row in place.

### 1.3 The heartbeat is fine; the `schedule.missed` rows are the restart

`holon-tick.timer` is enabled and active, `last_tick` is 09:22, and the missed windows all name
`2026-11-25T03:46:39Z` — the window when the host and this session restarted. The windows are
recorded, not replayed, which is the documented contract. **No action.**

### 1.4 78 gates can only be released by hand

`breaker.unreleasable`: 78 gates carry a NULL `check_id` because they predate the `[breaker]
class_checks` binding, and the binding only stamps gates at the moment they open. The only exit is
`holon lifecycle release`, one probe run each. The 2 `probing` gates prove the binding works.

The owner already ruled the release in principle; what is missing is the one-word go for **75
probe runs** (the 9 `retrying` rows hold nothing and `release` refuses them by design).

### 1.5 23 stages have no performer, and 69 wakes are refused

- `graph.unstaffed` ×23: no **active** employee performs `plan`; 22 of them name *Remy is
  paused*, and the 23rd is an `execute` stage with no named body.

> **RULED 2026-11-25 (the Chair): freelance-agency stays paused, and this is not a defect to
> fix.** The department's objective is under scrutiny and has not been declared. Remy is its
> only planner, so those 22 plan stages are unclaimable **by design** while the pause stands.
> A note is written into the department's own `STATUS.md` so that no later session "fixes" the
> doctor's message by reassigning the work, granting a role, or hiring — each of which is a
> staffing decision reserved to the Chair. **The correction that produced this ruling:** `plan`
> needs the `planner` role (`vocab.STAGE_ROLE`), so the four active heads cannot perform it; a
> proposal to "reassign to an active head" was refused on that ground.
- `schedule.skipping` ×69: breaker-held work, "no ready execute stage is free", or a previous
  instance open on a Chair-routed approve. The last group is §1.1 wearing a schedule's clothes.

### 1.6 The remaining errors, each one line

| finding | count | what it is |
|---|---|---|
| `aos.up` | — | **cleared** since the first draft: the estate is dispatching again |
| `code.dirty` | 1 | the launcher points at this checkout, so the working tree is live in production (AGENTS.md) |
| `isolation.broker_stale` | 1 | commits landed after the broker started; restart the broker |
| `audit.chain` | 1 | event 1815 breaks the hash chain, attested by the Chair at 3584; the rows after it are accepted |
| `notion.mirror` | 1 | the mirror has been dead since 2026-11-12 (`start-limit-hit`); the dashboard is canonical by ruling |
| `schedule.nowake` | 1 | a body whose only wake is disabled while another schedule fires for it |

---

## 2. The audit's own findings (ponytail order: correct, safe, tested, lean)

### Must fix

1. **`approvals.unreachable` is silent at 195.** §1.2. A guard that does not fire on the
   population it was built for is the ledger's most expensive defect class.
2. **`aos.up` is down: 873 ready stages, 458 with no schedule, last dispatch 111 minutes ago.**
   The clock ticks and nothing is dispatched. Everything else in this list is secondary to it.

### Should fix

3. **A granted ceiling can be shadowed by a per-class row nobody reads.** `authority` has two
   rows per approver and the routing rule reads the narrowest. The Chair's ruling (CEO G3) is
   recorded on the row that is never consulted. *Fix:* when a grant is written, name the classes
   it does **not** cover in the same event, so the narrowest row cannot silently win.
4. **A gate's `check_id` is write-once, so every pre-existing gate is unreleasable by design.**
   *Fix:* a backfill that binds an open gate to the class check when the class is bound — one
   command, 79 rows, and the population stops needing a human.
5. **One paused body blocks 23 stages** with no surface that says so in one line. *Fix:* the
   `graph.unstaffed` finding already names Remy; aggregate it to one row per paused body.

### Nice to have

6. `scope.stray` ×6 — the instance root carries `data/ docs/ research/ state/ tests/ .pytest_cache/`
   that no `[scope]` root or workdir names. Declaring them is one config block.
7. `backup.same_device` — backups sit on the instance's own disk.
8. `automation.duplicate` ×2 — two pairs of jobs declare one purpose; a judgement, not a rule.

---

## 3. Redundancy and cleanup (the `/ponytail-audit` half)

Already executed this session and **not** to be re-opened:

- 65 dead `tools/` scripts and 17 tracked scratch files deleted (round 272).
- `Claimant.is_head` / `is_ceo` deleted, with a source-scan guard (round 270).
- The two refusal arms unified behind one decision (rounds 267, 271).

Measured and **not** defects — do not "fix" these:

- `max_employee_grade` exists twice (SQL in `Work`, Python in `Org`) and
  `tests/test_overgrade_warning.py:49` asserts the two are equal. The duplication is the drift
  detector.
- `JOIN outputs` appears 6 times, not 15, and each answers a different question.

Still open, with the measurement that would justify it:

9. **`graph.approval_stale` reported 292 times** — the same rows counted per wake. One row per
   approval with an age would be 292 lines today; the check is correct and the volume is the
   finding. Aggregate before anyone reads the board.

---

## 4. Order, and why

1. **`aos.up`** — is the estate running at all.
2. **`approvals.unreachable`** — the one guard that would explain §1.1 to the operator.
3. **The CEO's `improvement` row** — the Chair's own ruling, unapplied (a decision, one row).
4. **The 79-gate backfill** — removes the largest single class of human action.
5. **`code.dirty` / `isolation.broker_stale`** — commit, then restart the broker.
6. Items 5–9 — aggregation and hygiene, no behaviour change.

## 5. What this document does not know

- Whether `approvals.unreachable` is silent because of its comparison or its gate. That is a
  read of one function against live rows, not a guess.
- Whether the `aos.up` failure is the probe or the service. Not measured here.
- Anything about Stack B. Law 10: a statement about the runtime is never a finding about A.

---

## Grilling rounds 1-3 (2026-11-25) — the rulings

| # | ruling | note |
|---|---|---|
| 1 | Follow the audit's §8 order, with **A8 promoted into batch 1** | it is the only row whose fix reduces the `schedule.skipping` errors |
| 2 | **Raise the CEO's `improvement` row to G3** | executed live: the Chair's queue went **134 -> 23**, the CEO's 88 -> 212 |
| 3 | **Release the gates in one pass, then backfill-bind** | executed live: 79 released, 84 now `probing`, 5 already carry a `check_id` |
| 4 | **Fix the baseline first**: record the 45, require no new reds | `docs/BASELINE.md`, 44 rows at `34c664e` |
| 5 | Leave `doctor.run` alone (C1) | splitting by line count is the anti-pattern |
| 6 | Fix `approvals.unreachable` **per class**, keep `authority.shadowed` | shipped: `64b4eda`, mutation-verified, and the two source-grep guards replaced by a behavioural pair |
| 7 | A8: fix the UPDATE **and** stop gating on a reaped dispatch | the fix was already in; the missing guard is now pinned (`7a84ab7`) |
| 8 | **freelance-agency stays paused** — no unpause, no role grant, no hire | the Chair's objective for path-003 is under scrutiny; a note is in the department's `STATUS.md` |
| 9 | Backfill-bind **only where a class check is bound** | live effect is nil: `class_checks` binds `permission` only, and no gate is that class |
| 10 | A4 in this batch, **A7 deferred** with a note | A7 needs a migration (law 6) |
| 11 | Fix the **H11 conformance runner** in this batch | a runner that cannot finish cannot confirm any adapter |
| 12 | Finish line: **zero unexplained interventions** | not zero doctor errors, and not 32 closed rows |

**The correction that mattered:** my own Q9 told the Chair that "an active head can perform plan".
Heads hold `head`/`steward`; `plan` needs the `planner` role (`vocab.STAGE_ROLE`). The Chair
refused the reassignment and directed that the department stay paused. The note in the department's
`STATUS.md` exists so a later session does not staff its way past the pause.
