# VERIFIED — every reviewer finding re-checked against the live instance

Rule: a reviewer's finding is a hypothesis about the artefacts, never a verdict. Each row below
names the check that settled it. `measure.sh` reproduces the figures.

| # | reviewer finding | verdict | the check that settled it |
|---|---|---|---|
| R1 | "one structural fault with eleven symptoms" is asserted, not proven; four distinct faults | **UPHELD** | mechanism separation is real: `incident_dept` (config), `verified_in_class` (SQL), `class_checks` (unset), `authority.max_grade` (table) share no code path |
| R2 | M1's "all 152 incidents blocked" and "queue grows without bound" are contradicted | **UPHELD, and worse** — the queue is a **flow, not a backlog**: 327 of the 390 approvals are **<6h old**, 63 older. The loop closed 268 on 11-23 against 248 opened. "Grows without bound" is false; the true statement is ~54 approvals/hour minted above every ceiling |
| R3 | M2's fix is not in evidence — may return 0 | **UPHELD, and it is a NO-OP**: `improvement` runs are `research` succeeded 206, `plan` succeeded 164, plus 33/18/6 failures — and **zero script-lane runs**. Counting succeeded *script* runs returns 0 for the class that holds 319 of 390 approvals |
| R4 | "two G2 floors stack" is wrong; `default_proposed = 2` is the real driver | **UPHELD — this overturns my root cause.** `grading.py:213` is `effective = max(floor, proposed or default_proposed)`. Floors **max**, they do not add. With `default_proposed = 2`, every plan with no explicit planner grade is ≥G2 **regardless of novelty**. M2 is therefore *not* the cause of M4 |
| R5 | run failure counts ≠ gate counts; dominance of `permission` unproven | **UPHELD** — the 50 gates' own `failure_class` distribution was never measured; I projected 367 runs onto 50 gates |
| R6 | `incident.guard` ×1,304 (39% of 3,328 closed incidents with no guard) accepted as a chore | **UPHELD as a real miss** — proposing a bulk waiver of 1,304 guards *without* regression protection is backwards |
| R7 | keeping `audit.chain` permanently red blinds every future break | **UPHELD** — a false "unchanged since the last doctor run" signal, in a section I had marked "accepted, do not reopen" |
| R8 | N-2 deferred on an assurance the live state contradicts (`code.dirty`, `isolation.broker_stale`) | **UPHELD** — and S5 was missing from my own rollout numbering (1–6 listed M1–M4 + S1) |
| R9 | L3 lint math unreconciled (117+64+32=213 vs 190) | **REJECTED** — 190/34 is the **owner** split, 117/64/32/6/5 the **rule** split; both sum to 224. Different axes, both correct |
| R10 | M1's ops staffing omits `checker` (verifier) from ops's own 3-slot charter | **UPHELD** — the stall moves from `repair` to `verify` |
| R11 | re-homing 152 risks stalling the ~125 that are draining; adding `steward` to executive is smaller | **UPHELD** — smaller and it fixes executive's own `retro` too |
| R12 | widening all 9 heads flattens HOD→CEO→Chair and bypasses earned authority | **UPHELD** as a design concern — `earned_authority_change` exists and Ava would hold the same G2 as every HOD |
| R13 | a global probe per class is poorly scoped; department `[smoke]` checks exist | **PARTLY UPHELD** — scoping critique sound; whether `breaker.py` can consume `[smoke]` rather than `[checks.class]` is unverified |

## What the round changed

- **M4's cause is `default_proposed = 2`, not M2.** The novelty surcharge is real but is not what
  puts 319 approvals at G2 — the *default proposal grade* does, before novelty is consulted.
- **M2's fix as written drains nothing.** A correct fix must either count the `research`/`plan`
  runs that class actually produces, or accept that the class's novelty is genuinely unevaluated.
- **The queue is a flow (~54 approvals/hour), not a 390-row backlog.** "Grows without bound" was
  wrong and is withdrawn.
- **M1's incident volume claim is withdrawn**; the defect is the 27 executive repair stages plus
  executive's missing `steward` for its own `retro`, not 152 blocked incidents.
