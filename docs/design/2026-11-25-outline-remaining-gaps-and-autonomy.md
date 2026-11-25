# Outline — the remaining gaps, and why the estate is not autonomous

2026-11-25. Written after a `/ponytail-audit` pass over the tree **and** a read-only measurement
of the live instance (`HOLON_HOME=/home/ishanp/holon`). Every number below is measured, not
inferred; the commands are named so the next session re-derives them instead of trusting them.

**The owner's question first, because it is the one that matters:** the system was supposed to be
fully autonomous, and 371 approvals are waiting. The answer is not one defect. It is five causes,
and four of them are configuration or policy rather than code.

---

## 1. Why 371 approvals are waiting (measured 09:22, 2026-11-25)

```
371 ready approvals  =  213 routed to the Chair  +  158 routed to employees
                         (145 active, 13 probation)
Chair's 213          =  113 G3 improvement · 82 G2 improvement · 18 G2 incident
```

### 1.1 The per-class ceiling is below the grade the work is minted at — 195 approvals

`authority` holds `*` rows of G2 for eleven employees and G3 for the CEO, but the **per-class**
`improvement` rows are `0, 1, 1, 1`. `org.authority_of` prefers the per-class row and falls back
to `*`, so the effective `improvement` ceiling is **G1** while the work is graded **G2 and G3**.
`resolve_approver` therefore finds nobody and returns the Chair.

This is the round-86 shape, still live: the two mechanisms are each correct and disagree only in
the queue. The Chair's 2026-11-24 ruling was *CEO authority to grade 3, grade 4 stays Chair*. The
CEO holds G3 on `*` and **G1 on `improvement`**, so the ruling was never applied to the class that
carries the queue.

**This is a decision, not a repair** — widen the per-class row or lower the grading floor.

### 1.2 The check that would have said so is silent

`approvals.unreachable` exists (`tests/test_integrity.py:4751` pins it, round 86 built it) and it
did **not** appear in the live doctor's 27 errors / 73 warnings, with 195 approvals sitting above
the ceiling it was written to report. Either its comparison reads the `*` row where the routing
rule reads the per-class row — the exact defect round 86 fixed in `max_employee_grade` — or it is
gated on something the live instance does not satisfy.

**First job of the next session:** drive the check against the live rows and print what it
compares. A finding that fires at 159 in the round-86 fixture and is silent at 195 live is the
highest-value unknown in this document.

### 1.3 The heartbeat is fine; the 75 `schedule.missed` are the restart

`holon-tick.timer` is enabled and active, `last_tick` is 09:22, and the missed windows all name
`2026-11-25T03:46:39Z` — the window when the host and this session restarted. The windows are
recorded, not replayed, which is the documented contract. **No action.**

### 1.4 79 gates can only be released by hand

`breaker.unreleasable`: 79 gates carry a NULL `check_id` because they predate the `[breaker]
class_checks` binding, and the binding only stamps gates at the moment they open. The only exit is
`holon lifecycle release`, one probe run each. The 2 `probing` gates prove the binding works.

The owner already ruled the release in principle; what is missing is the one-word go for **75
probe runs** (the 9 `retrying` rows hold nothing and `release` refuses them by design).

### 1.5 23 stages have no performer, and 69 wakes are refused

- `graph.unstaffed` ×23: no **active** employee performs `plan`; the message names *Remy is
  paused* each time. One paused body, twenty-three blocked stages.
- `schedule.skipping` ×69: breaker-held work, "no ready execute stage is free", or a previous
  instance open on a Chair-routed approve. The last group is §1.1 wearing a schedule's clothes.

### 1.6 The remaining errors, each one line

| finding | count | what it is |
|---|---|---|
| `aos.up` | 1 | the AOS is not whole: **873 ready stages**, 101 reachable from an enabled schedule, **458 with no schedule at all**, and the last dispatch claimed a run **111 minutes ago**. The clock ticks; nothing is being dispatched |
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