---
status: proposed
date: 2026-11-26
description: "The third-pass gap plan, after the 32-row audit closed 26 and the red-team named the escalation engine. Three classes, each row measured on the live estate at 2026-11-26 16:30 UTC. Nothing here is implemented."
tags: [plan, gaps, audit, redundancy, upgrade]
---

# 2026-11-26: the remaining gaps, third pass

**Status: nothing here is implemented.** Every row was measured, not inferred. The gate the Chair
set was *continue only if a gap, a redundancy or a real upgrade exists* — **they exist**, and the
largest is not a code defect: it is **retired and superseded checks still running, whose failures
gate real work**.

## 1. The gate, measured

| Check | Command | Result |
|---|---|---|
| doctor | `holon doctor` (live, read-only) | **27 errors / 76 warnings** |
| smoke | `holon smoke` (re-ran for real, wrote cache) | **115 ok, 10 `warn`** |
| Chair's queue | `sqlite3 … tasks WHERE stage='approve' AND approver='chair'` | **23** (18 `incident` G2 authored by Ava, 5 `improvement` G2/G3 authored by Ava) |
| repair behind them | `… a.stage='approve' AND status='ready'` → repair stages | **0 of 23** — no repair path exists |
| wake rows | `schedules WHERE kind='wake'` | **90** (Tess 6, Ava 5, seven heads 4) |
| breaker holds | refusals in 24h whose `why` names the breaker | **3,570** |
| authority | `authority` where a per-class row is below the owner's `*` | **4 HODs demoted by one uncorroborated failure each** |

**The two figures in the Chair's question, re-derived.** 27 errors decompose as: **10 are the
Chair's own pause working as designed** (Remy, freelance-agency — the doctor correctly reports 23
unstaffed rows), **6 are a false cause** (`schedule.skipping` asserts "routed to the Chair, which no
autonomous path claims" on rows naming *active* employees), **5 are install artefacts** (broker goes
stale on every commit; the launcher runs a checkout; notion.mirror is dead), and **6 are
unaddressed defects**. And the 23 approvals are not frozen rows — I drove `holon hr reroute` on a
copy of the live instance and it moved **0**, because every one is a plan Ava wrote and nobody
approves their own.

## 2. Class A — bottlenecks, fragmentations, integration gaps

**A1 · Retired and superseded smoke checks still run, and their failures gate real work**
(`holon smoke`, measured 16:30 UTC: 10 of 125 `warn`)
- **What this is:** a smoke check that is critical is a gate; when it fails, the breaker opens on the
  subject and every claimable work behind it is held. Ten are failing, and their own notes say why.
  Six of them name a subject that no longer exists, and the evidence is in the reason field itself:
  several declare themselves retired with a date, two were demoted, one names a **deleted script**
  (`[Errno 2] No such file or directory` on a path removed in the 82-file tools cleanup), and one
  guards a route that a later decision superseded.
- **Problem:** `org memory:project-memory` and `opportunity-recon browseros-neo endpoint answers` are
  the only two failing for a reason that is still true, and they are indistinguishable in the queue
  from the eight that fail because their subject no longer exists. So the operator cannot tell a live
  fault from a dead check, and **3,570 refusals in 24h** are held behind checks nobody can fix.
- **Fix:** SHIPPED (`86cc5db`, `4904c03`, plus eight marks in the live instance's own config).
  A retired check reports instead of executing; the printer says `retrd`; the live estate now runs
  **111 ok / 8 retired / 6 warn**, and the six remaining are four new transient units and two real
  faults. **What is left is the operator's rows, not the kernel's**: the two `opportunity-recon`
  checks still need re-basing on this repo's own scheduler, and that is a decision about which
  contract the check should enforce, not a code change.
- **If we skip it:** the gate's failures keep gating, and the estate's own smoke suite stays a wall
  of red that nobody reads.

**A2 · No repair path behind a blocked approval**
(`tasks.stage='approve' AND status='ready' AND approver='chair'` → `stage='repair' AND status='ready'`: **0 rows for all 23**)
- **What this is:** the estate raises a work, plans it, and routes it to an approval. Nobody approves
  their own plan, so the CEO's work reaches the Chair. When the Chair has not signed, the work sits
  at `open` — **and nothing in the estate repairs that**.
- **Problem:** the 18 `incident` works have waited 1–4 days, and the estate keeps raising the same
  "schedule X keeps failing" incidents. A blocked approval is a terminal state, so the loop produces
  a queue rather than a repair. This is the mechanism that turns one gap into a recurring stream.
- **Fix:** a reader that ages a ready approval against the system's own cadence and opens a repair
  stage (or a `needs_input` ask) past a threshold — the same shape as the staleness sweep, derived
  from the heartbeat rather than a chosen constant. Prefer the ask: a repair stage whose only exit is
  the Chair re-routes the same dependency through a body instead of the Chair.
- **If we skip it:** the 23 keep growing, and every one of them re-raises its incident.

**A3 · One uncorroborated failure demotes a HOD and drains their department**
(`holon/execution/org.py:765-782`, `earned_authority_change`)
- **What this is:** any failed verification since the approver's last authority change demotes them
  one grade. The reason string on the four live rows is literally
  `demoted: 1 failed verification(s), 0 audit disagreement(s)`.
- **Problem:** measured by the red-team — those four departments produce almost entirely
  `improvement` work, so **the CEO holds 225 of 372 ready approvals (61%)**. One person is the gate
  for five departments, on the strength of a single failed verification with no second observer.
- **Fix:** the corroboration gate — demote when `failed + disagreed >= 2`, not on either alone. The
  chair's Q26 ruling. A head who fails twice, or fails once and is contradicted by an audit, is still
  demoted at once; a single uncorroborated verification is not. Tests written against the real
  `approver_track_record` path; the fixture needs its authority grant **before** the record or the
  "since" boundary excludes every row. **Plus the four live rows restored** (tools, platform-ops,
  ops, opportunity-recon), simulated effect: **72 approvals move back to their departments**.
- **If we skip it:** five departments stay one failed verification from total escalation.

## 3. Class B — redundancy consolidation / cleanup

**B1 · 90 wake rows where 33 would do** (`schedules WHERE kind='wake'`) — **BLOCKED ON A JUDGEMENT**
- Tess has 6, Ava 5, seven other heads 4 each, and Remy — **paused by the Chair** — still has 2
  enabled. **Measured cost: 935 refusals in 24h are `already has 1 run(s) in flight (max 1)`**, the
  pure artefact of a duplicate wake against `max_concurrency=1`, on a flat ~204-refused/hour floor.
- **WHY IT IS NOT EXECUTABLE YET, and this measurement is the row's real content.** The existing
  duplicate-resolution mechanism (`automations.duplicate_groups` → `retire`) groups by
  **(employee, stage, clock)** and resolves what it can by merit. It DOES see the same-stage pairs —
  e.g. `emp_...JN@retro` on `*/15` with two refs — but it does **not** see the six `*/15` wakes an
  employee has across four different stages (approve, repair, retro, shape), because that is its
  `same_purpose` case, whose own text says *"both may be wanted; which one survives is a judgement"*.
- **So the question is the Chair's, not the code's:** is a per-stage wake a real scheduling choice
  with a reason worth writing down, or an artefact of the hiring moment? A repair stage wants a
  different urgency than a research stage, which is the strongest argument for keeping them; the
  `max_concurrency=1` refusals are the strongest argument against. **What settles it:** whichever way
  it is decided, the decision must be WRITTEN DOWN — if per-stage wakes stay, each needs its reason
  in the row; if they go, one wake per employee replaces them and the claim's own priority order
  picks the stage.

**B2 · The `schedule.skipping` message asserts a cause it did not read**
(`holon/integrity/doctor.py:2391`)
- The arm that fires on a blocked `approve` stage hardcodes "routed to the Chair, which no autonomous
  path claims". **Measured false:** the rows behind ~7 of the 10 name active employees
  (`emp:Ava`, `emp:OPP-lead`). The rule reads the blocking stage but not the blocking approver.
- **Fix:** SELECT the stage's approver and name it (Q22 was skipped, so this is still open). One query.
- **If we skip it:** a message that names the wrong cause sends the operator to a queue that is not
  blocked, and the false cause is the one they trust.

**B3 · Two live duplication shapes the audit's B-rows already closed in the wrong direction**
- `tests/` carried **34 files with a `__main__` block above a class**, dropping guards in their own
  invocation mode — now fixed and committed (`e96c42b`, `dbb0a12`), guard in
  `tests/test_main_block_last.py`, mutation-verified.
- `authority.shadowed` already names the 7 class rows below their owner's wildcard. The consolidation
  question (career-pipeline + freelance-agency running the same pipeline twice, opportunity-recon as
  a third capture layer) was ruled **deferred** (Q28) because freelance is paused by the Chair.

## 4. Class C — feature / operational upgrades

**C1 · The refusal sentence names modes, not the subject** (`service.py:4268`, 3,570 refusals)
- Ruled (Q23): name the subject key and its mode so a reader can act without a second query. Not
  executed. One sentence.

**C2 · The broker goes stale on every commit** (`isolation.broker_stale`, 1 live error)
- Ruled (Q24): restart it mechanically. Not executed. It fires whenever a commit lands after the
  broker started, which on this install is every session.

**C3 · `audit.chain` — event 1815 breaks the hash chain** (1 live error)
- A `run` event with no envelope. A real integrity defect with no owner. The attestation exists, the
  repair does not.

**C4 · The H11 conformance runner cannot report** (`holon adapter test jcode`)
- The only mechanism that cuts a clause is `SIGALRM` at `conformance.py:115`, armed at the whole-suite
  budget = `driver.timeout_s × clauses` = **3600 × 5 = 18000 s**, so a real jcode (~28 min) waits five
  hours for the first cut and the report prints once, at the end, with no flush. A verified three-hunk
  fix exists in `/tmp/holon-fix` (flush each clause as it lands; dump the partial report on
  SIGINT/SIGTERM/SIGHUP; the final `_out` prints only the total). 14 existing guards still pass.
- **Also in evidence:** the live `H11` register row's "1/5" is stale — the adapter's own README says
  **5/5 since 2026-10-21** — and neither is verifiable until the runner reports.

## 5. The order

1. **A3** — the demotion gate and the four rows, because it is the only row that moves 72 approvals
   off one person with a 4-row change and a one-condition edit. Its tests are written; the fixture's
   window is the last blocker.
2. **A1** — retire the eight dead checks, so the gate's failures mean one thing. Companion to A3:
   the same failed verification opens the breaker behind the 3,570.
3. **A2** — the aged-approval reader, which converts the 23 into something other than a recurring
   incident stream.
4. **B2, C1, C2** — the three one-liners with rulings already taken.
5. **C3, C4** — the chain repair and the runner fix.
6. **B1** — the wake collapse, largest row count but zero correctness risk, so last.

Each row lands with a guard test and a `docs/REGRESSION.md` row in the same commit (law 9). The gate
is `lint --strict` adding no finding plus the row's own test.

## 6. What this document does not know

- Whether the four demotions were *earned* on facts that no longer hold. The reason strings say one
  failure each; the ledger does not say whether the pool has changed since. Restoring the row
  overwrites evidence the policy recorded, so this is the Chair's, not mine.
- Whether the 18 incident works should have a `needs_input` ask instead of a repair stage. The ask
  keeps the Chair in the loop but through a channel that reports rather than queues.
- Whether `opportunity-recon`'s failing checks should be retired or re-based. Re-basing on the Holon
  scheduler is the durable answer; retiring is the cheap one, and the Chair has not said which.
- What the three-department consolidation would actually move. Career-pipeline is mostly probation
  and freelance's only executor is paused, so the blast radius is cheap — but the objective for
  path-003 is undeclared, which is why it is deferred rather than dropped.

## 7. Corrections to the 2026-11-26 second pass (`docs/plans/2026-11-26-remaining-gaps-ponytail-audit.md`)

Two of its must-fix rows are **already closed**, by commits in HEAD's ancestry. They are closed again
below so the next session does not re-do them:

- **its A3 — "Four authority guards never run — a mid-file `unittest.main()`"** is closed:
  `e96c42b` and `dbb0a12`. The defect was wider than one file: **34 of ~130 test files** carried a
  `__main__` block above a class, and my first fix was itself wrong (the guard read the *last* block
  when the *first* is the one that exits, leaving 21 of 71 tests unreachable in `tests/test_variation.py`).
  The guard is `tests/test_main_block_last.py`, mutation-verified both halves.
- **its B12 — "The grade ceiling is `max` over the whole roster, so one high-grade holder masks
  everyone"** is closed: `64b4eda`. `approvals.unreachable` maxed over every task class, so the
  deciding row was the `*` G3 that `repair` re-imports through the fallback, and 113 grade-3
  `improvement` approvals compared against 3 and stayed silent. It now groups by class, the rule
  `resolve_approver` uses, with `tests.TheUnreachableCeilingIsReadPerClassCase` driving `doctor.run()`.

Two of its rows this plan **contradicts**, and the contradiction is the finding:
- its A9/A1 and this plan's A1 are both about gates that fire for reasons nobody can act on, but the
  second pass measured the *intake* and this one measured the *gate* — they are the same 3,570
  refusal population, and retiring the dead checks is what makes the second pass's exploration-debt
  reading readable.
- its B9 restates `result_landed` as having no deliberate disposition. The first pass's row A3 on the
  same subject was verified **fixed** at `dbacca4` (`_close_run` sets `status="succeeded"` when the
  class is `result_landed`, so no failure is recorded). The second pass is right about the *coverage
  guard* being unable to tell one disposition from another, and wrong about the disposition being
  absent; both are worth a row, but they are different rows.
