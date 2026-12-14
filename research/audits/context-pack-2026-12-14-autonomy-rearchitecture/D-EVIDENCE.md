# Evidence ledger (every figure: population, basis, window, source path)

All figures below are [LIVE] from `~/holon/execution/runtime/work.db` (read-only) and CLI surfaces at 2026-12-13 ~21:15–22:50 IST (04:18 IST census for the final column), windows anchored `datetime('now',...)` in UTC against the DB, unless marked [PRIOR] from the campaign record `/home/ishanp/holon-remediation-campaign-2026-12-13.md`.

## Flow (24h windows)

- Created roots 7,050 (kernel 5,170, audit 1,589, agent 233, chair 31, schedule 27) vs done events 7,572. [LIVE] Earlier same-day census (21:15 IST): created 16,923 vs done 7,234 (2.3×) — the wide window then included the bulk-promote wave; the 04:18 window shows net drain slightly positive on roots but incidents/refines still minting above warn thresholds.
- Verifier mint lines: `mint_incidents_24h=3,169`, `mint_refine_24h=1,691`, `top-incident-subject=tsk_01M9CXW2J23E8YBE81K6FTSS49 mints=333` — against warn thresholds 300 / 200 / 25. [LIVE, slo_verifier.py]
- Approvals: ready 721 (04:18 status) vs decisions/24h ≈ 300 human/policy combined (policy 195 + employees ~110). Mint of approvals ~450/day [PRIOR, v6 census].
- unowned_gt24h=151, incidents_open=197, doctor_err=15, ready=4,582 (freeze on). [LIVE, slo_verifier]
- Tick 268.9s spawn=242.0s loops=26.0s doctor=0.0s at load 2.81 (Q37 <240s gate CLOSED). Supervisor up since 2026-12-14 00:09 IST, NRestarts=0. [LIVE]

## Carriers (the kernel-fix pipeline tasks, stage truth)

- A1 incident-cooldown (`tsk_01M9PPAGFEXYE9PYHMDDE2Q8XC`): research/shape/plan/approve/execute/verify/retro ALL done — landed (but mint still 3,169/24h tonight; the guard's effect is not yet visible in mint lines).
- Tick kernel residual (`tsk_01M9MAS8E8YEZGDGM7M55XP0CF`): shape/plan/approve/execute/verify/retro done — landed (tick still 268.9s; spawn phase 242s remains).
- Approval routing (self-approval fix carrier): execute/verify done, retro ready.
- B1 empty-log lane (`tsk_01M9PT54DV9VR8T36FHJB9SVB8`): plan done ×2 cycles, retro done, approve READY (the lane fix is awaiting a signature tonight).
- Sweep-ordering (`tsk_01M9PTYP46PJN1J292EVA0F7DN`): research/shape done, plan READY — the scan-until-N-decided fix is not yet executed.
- F-01 wake/claim format (`tsk_01M9QR4CBF70MQR8125TNN9CCH`): research done, shape READY — the `emp:` ref mismatch is not yet fixed.

## Budget (flipped 2026-12-13 22:21 IST, v8 C1)

`[budget] unlimited = true → false` in `~/holon/holon.toml` (TOML-validated). Dept ceilings: max_running_per_dept=2, max_results_per_dept_per_day=12, max_runs_per_dept_per_day=40. Effect visible same-night in refusals: "ops has delivered its allowance for the day (309 of 12 results); ops has used its daily attempt ceiling (385 of 40 runs started)" — ceilings bite at department granularity while queues sit ready. `schedule.skipping` ERR on `sch_01M9KJ4WXZF7PFRATQRY0NHBNA` (214 skipped windows, 0 started). `budget.cap` WARN: career-pipeline at 160 of 12 results with 420 ready stages waiting.

## Gates

`automation_gates`: gated 142 (61 efficacy, 50 agent, 22 operational [PRIOR]), 32 with check_id, 158 without [LIVE 21:15 IST]; doctor `breaker.unreleasable` 131 (pre-binding rows, auto-probe budget spent), `breaker.stage_scope` 34 held at a different stage.

## Structure

- 84 disabled `*/15` wake clones (lifecycle-row retire class, not deleted).
- Roster: 21 enabled recurring, 0 non-production (directional rule holds), production 50; over-cap warn 23>20 (pipeline seats faster than the cap drains).
- Doctor 15 ERR + 110 WARN: approval.starvation (818), approvals.unreachable (11: incident G3 3, repair G3 8 vs ceiling G2), breaker.unreleasable (131), schedule.skipping (10), unit.failed (logbook-sync, Notion token missing — owner act), smoke.critical, dispatch.dead, plus WARNs: authority.shadowed (22 class rows below wildcard), budget.cap ×9, breaker.stage_scope, automation.dual_pair (daily-apply-digest both clocks live), unit.adopted_inactive (9), skills.export_stale (816 files), entropy.module_size (3758 lines > 1500), redundancy.duplicate (9 skill candidates).

## Healthy core (what works)

2,013 succeeded runs/24h [PRIOR v7]; 88% of succeeded runs carry outputs [PRIOR v6]; policy self-decisions 195/24h tonight (107 skill-refinement + 88 improvement); supervisor+watchdog active; tick spawn-dominated but loops/doctor phases small.
