# B-DELTA — the 16h of turning, measured 2026-12-16 ~21:40 IST

Preceding round (2026-12-16-hierarchy-autonomy, never sent) is archived beside this one;
its pack claims were made at ~07:42 IST. This round supersedes its live figures, and
extends the question from hierarchy to SELF-EVOLUTION + OBSERVABILITY + CORE STAFF.

Source of truth for the Telegram snapshot: the owner pasted two holon executive briefings
(2026-12-16 19:09 IST and 21:09-21:15 IST) into this session; their figures moved between
messages and are NOT recomputable from the DB — treat them as claims.


## LANDING SINCE ROUND 7 (2026-12-16 07:42 IST)

commit e2abb52 feat(admission): per-generator mint admission + roster enable guard (9f).
- Mint admission: `_mint_suppressed` inside `_incident`'s write_txn: per-cause cooldown 6h,
  cap 3/day, persisted across closure in settings mint_last/mint_ledger; suppressions counted
  in settings mint_suppressed*. Config keys: [healing] incident_mint_cooldown_h,
  incident_mints_per_cause_per_day. Instance holon.toml sized to 6 and 3.
- Roster guard: `Schedules._roster_guard` at `set_enabled`: cap refusal everywhere, production-
  proof refusal at Chair doors (CLI default; ux act passes _cap_only=True).
- Instance keys are LIVE-read on every call; supervisor restart issued 08:31 IST (PID 3911951).

MEASURED RESULT (the one that matters):
- suppressed_total: 0 -> 15 (08:39) -> 30 -> 45 (08:47/08:56/08:57) -> 2925 (21:40).
- mint hourly: 15Z=22, 16Z=4/2 (vs 112/110 at 01/02Z). Mint FREQUENCY collapsed by ~98%.
- 24h created: kernel 3,920 -> ~480/day extrapolated; daily incident mints 24h not re-totalled.
- CARRIERS still NOT closed by pipeline: F-01 open (verify#2 ready), sweep open (plan ready,
  gate probing 03:24Z streak 3, auto_probes=0, units-answer=ok, logbook tombstoned), B4 root
  failed verification (executor never wrote), item6 executed by CHAIR ROUTE not the lane.
- SLO: still FAIL — doctor_err=16 (one read 18), incidents ~163-268, unowned>24h=208/187/199,
  ready ~5,397, tick 330-567s (>=240s gate), cadence ok 20 enabled (3 testing: verifier, trading, telegram
  telegram sweep seat sch_01M9YAEY0TFCNGREWWAW18V3YS enabled 2026-12-16, 0 runs).
- Verifier schedule ran 2026-12-16T03:18Z but slo-latest.json is stale 2026-12-15T18:42 —
  command/compat question: scheduled run either fails or writes elsewhere (UNVERIFIED).

## THE TELEGRAM SNAPSHOT (owner-pasted, unverifiable verbatim)

2026-12-16 19:09 IST:
- Pulse: 4,834 open works | 39 approvals ready (1 the owner's) | 1,511 questions | 181-182
  incidents open | 0 merge-audits pending. Autonomous wins: 309 approvals self-decided;
  291 at 21:15 IST.
- CRITICAL: OSS Growth: 6 recurring firings + 2 outputs in 7d, ZERO artifact-verified results.
- CRITICAL: Career Pipeline: 168/234 runs (72%) failed/timeout/abandoned in 7d.
- Needs-you list (8): all Ava-authorised ("emp_01M5DYT6K005920WY8YWRPCK93 (G3, raised by...)")
  approvals waiting 6h+; every one is a G3 skill/operation refinement of a command or gate.
14-more digest. Also 2 incidents, 11 failed/breach lines.

2026-12-16 21:15 IST:
- Pulse: 4,835 open works | 37 approvals ready (1 yours) | 1,512 questions | 182 incidents
- CRITICAL: Incident cause 'approved script' open >24h: 3 — task show tsk_01M9VZ4NBHNFP25GWNQQDG7NBY.
- Needs-you (1): Operation "weekly proposal-surface tick as a script-lane cron" — G3, Ava.
- Doctors reports x2, one 'runs keep' x1.

## THE ASK OF THIS ROUND

1. The Telegram briefing reports needs-you items raised BY the CEO's own approval graph and
   stalling on the CEO seat specifically because "nobody approves their own plan". The org
   has an orgchart of sorts (11 HODs + dept rosters) but NOT a formal, enforced hierarchy:
   - no dept-scoped authority rows (authority_of is global, wildcard-class rows),
   - head seats are steward/head by title only; there is no gate between HOD approval and
     execution, and no liveness guarantee an HOD is awake (2 of 13 seats probation, LifeOS
     and Pioneer headless, Trading/Trio all probation),
   - the Executive Office is Ava (head/planner/steward/executor) + researcher (Uma) +
     verifier (Vik): NO core-staff roles beside the CEO — no chief-of-staff, no auditor,
     no operator observer. Everything observability-shaped is kernel internals (heal_status,
     watch_probe, doctor, SLO verifier, slo-latest.json) which nobody with a ROLE watches.
2. Even with the mint admission landed, the system still: (a) surfaces its operational truth
   as 3-hour-late verify JSON + a doctor text dump printed behind `holon status`'s heal line,
   (b) routes every Approvals-Awaiting-Ava into Ava by default (the 87-approval pile),
   (c) has no channel from a failing automation to a dept body and back except ad-hoc career
   pipeline evidence docs, and (d) has zero closed-loop "fix, verify, adopt, or retire" for
   automations that are failing (the Telegram 7-day OSS Growth 0-artifacts alert is exactly
   the case NOTHING currently acts on).

THE QUESTION: given the law section and this fleet census, what is the minimal architecture
of an AUTONOMY + EVOLUTION LAYER that (a) preserves the existing heart,
(b) gives departments a standing OBSERVER role distinct from planner/verifier/steward, and
(c) closes the loop on the observed Estate's failure modes — recurring-work drift, silent
automation rot, approval starvation at the CEO seat, unverifiable "successful run" claims —
using kernel-resident mechanisms where they exist today, and no more scaffolding than that?

Constraint from the round-1/6 verdicts still binding: HOD approval churn is NOT solved by
pre-empting rate limits; it was diagnosis-blind before. Diagnosis first: classify the 3,884
plan-ready works and the 87-open approvals by class/age/owner before any new approval lane.
