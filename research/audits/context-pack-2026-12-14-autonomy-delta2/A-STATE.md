# The system's current self-description (2026-12-14 ~02:06 UTC)

## Estate shape

12 departments, 31 active employees, 10 staffed (LifeOS empty shell; Pioneer unstaffed). Each staffed dept: head (conc 1, Ava 2) + planner/executor (conc 3) + researcher/verifier (conc 3). Platform Ops has no researcher/verifier seat; verification flows cross-department in practice (Ops Checker verifies platform-ops work).

Authority today: chair wildcard G4; Ava wildcard G3 (CEO); HOD wildcards G2. 22 class rows at G1 written by kernel demotion after 2 failed verifications — each shadows its wildcard. Dept scope does not exist in the authority schema (approver, task_class, max_grade).

## Scoreboard (same census as B-DELTA)

doctor 16 ERR / 105 WARN; incidents open 194, unowned>24h 169; ready stages 4,578 (freeze on ≥100); approvals ready 669 (chair 353 incl. G3 98, Ava 278, OPP-lead 48); needs_input 824; runs_1h low-variance (19–21 in recent verifier samples vs 1,862 earlier — tick length dominates the hour);

tick 467.6s (spawn 422s) — Q37 gate closed; mint 24h incident 1,034 / refine 822 (trailing windows) vs 3h current rates 38 / 10 — the trailing lines are pre-guard arithmetic, the estate's own verifier now carries a kind column distinguishing them.

Budget: global 900 results / 3000 runs per dept per day, unlimited=false; `[budget.dept.oss-growth]` override still 12/40/3. Refusals: allowance refusals are now the top class in every busy department.

## Carriers (the Phase 1 package and its siblings)

- Phase 1 kernel package `tsk_01M9RWWW…` (demotion floor, dept-scoped sign-off, F-01, F-02, sweep ordering, mint admission): shape READY after empty-log timeout 00:53:57Z.
- F-01 wake/claim format `tsk_01M9QR4CBF…`: shape READY after empty-log timeout 00:54:00Z.
- Sweep-ordering `tsk_01M9PTYP46…`: plan READY after empty-log timeout 00:54:07Z.
- B1 empty-log lane fix `tsk_01M9PT54…`: approve done ×3, execute READY (signed, not yet executed).

Empty-log class: 128/24h = 7.5% of runs; the three carrier timeouts share the same minute, suggesting spawn-time saturation rather than per-task faults. Supervisor pool max_workers default 24; `prepare_dispatch` runs synchronously on the tick thread (~2s per due wake).
