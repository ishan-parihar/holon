# The system's current self-description (2026-12-14 ~13:21 UTC)

## Estate shape (unchanged since round 1)

12 departments, 31 active employees, 10 staffed. Head + planner/executor + researcher/verifier per dept; Platform Ops has no researcher/verifier seat (verification flows cross-dept). Authority: chair G4 wildcard, Ava G3 wildcard, HODs G2 wildcards; 23 class rows at G1 (kernel demotions, shadow wildcards). No department scope in the authority schema.

## Scoreboard (this census)

doctor 16 ERR / 107 WARN; incidents open 198, unowned>24h 169; ready 5,079 (freeze on); approvals ready 875 (chair 541, Ava 272+); needs_input 931; awaiting_chair 541 / awaiting_delegated 334.

Tick 190.3s (spawn 155.1s, loops 34.3s) at load 5.8; supervisor restarted 2026-12-14 11:21 IST (NRestarts=0 since). max_workers=12 live.

Budget: global 900 results / 3000 runs per dept/day, unlimited=false; oss-growth override now 900/3000/3-running. Allowance refusals post-restart: 0 in the sampled 10 minutes (was 353/h pre-restart under stale-memory 12/40 caps).

Mint current rates (3h): incident 195 (~65/h), refine 95 (~32/h); trailing-24h verifier lines read 1,624 / 1,101 (windows dominated by the pre-guard flood hours). Top residual subjects: tsk_01M9RY0Z8CM7KS7T564ETAQ8VX ×64/3h; tsk_01M9P8T6DXVM1892MGC4Q9MTVA ×212/24h. The landed A1 cooldown guard collapsed mints to ≤8/h at 03:00Z on 2026-12-13, then rates re-accelerated by 2026-12-14 morning — the guard consults open-incident dedupe; resolvers close on recovery; a still-failing subject re-mints through the closed-cause gap.

Gates: gated 141 / probing 16 / retrying 32; NULL-check 149 (most predate binding by design); breaker.stage_scope holds cross-stage ready tasks. Empty-log 65/24h (4.7%); runs_1h 893.

## Carriers (stage truth)

- Phase 1 package (re-scoped: demotion floor+restore, dept-scoped sign-off, mint guard v2, async prepare_dispatch): shape DONE, plan READY.
- F-01 wake/claim ref format: research DONE, shape READY (timed out 02:43Z).
- Sweep ordering (scan-until-N-decided): research+shape DONE, plan READY (timed out 02:43Z).
- B1 empty-log lane fix: approve READY (fresh cycle), executes cancelled ×4 by re-plans.

Policy decisions fell 195→65/24h: the internal_approve sweep scans oldest-first capped at 25 rows/h, skipping payload-bearing plans; improvement approvals (317 G2 + 129 G3 ready on chair) again occupy the window ahead of payload-free refinement (481 clean of 720 measured round 2).
