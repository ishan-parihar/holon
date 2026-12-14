# What landed since the last round (2026-12-14), and the decision that is open

## Delta since round 1 (context-pack-2026-12-14-autonomy-rearchitecture, settled there)

Round 1 settled: hierarchy needs a kernel delta (G2 demotion floor + restore-on-success, dept-scoped sign-off with CEO fallback, F-01/F-02, sweep ordering, mint admission); constraint order mint > budget > capacity > demotion > F-01 > F-02. Its Phase 0 Chair acts and the Phase 1 package filing followed.

Executed since (owners: Chair-seat agent, platform-ops pipeline):

- **Budget caps re-sized**: `[budget] max_results_per_dept_per_day 12→900`, `max_runs 40→3000` (unlimited=false kept). BUT a per-dept override block `[budget.dept.oss-growth]` still caps oss-growth at 12 results / 40 runs / 3 running — shadowing the global re-size for that one department.
- **B1 lane carrier signed** (`tsk_01M9PT54…`): approve stages done, execute READY — the empty-log harness fix has not yet executed.
- **Phase 1 kernel package filed** (`tsk_01M9RWWWW8SSH3XFVRJ274GCQJ`, ops, P0): shape claimed 2026-12-14T00:53Z — TIMEOUT with empty driver log; shape fell back to ready. Same for F-01 shape (`tsk_01M9QR4CBF…`, 00:54Z) and the sweep carrier's plan (`tsk_01M9PTYP46…`, 00:54Z). All three structural cures claimed simultaneously and all three died empty in the same minute.
- **131 + 125 orphan gates released to probe** (`lifecycle release --orphan-gates` ×2): gated count went 200 → 11 → 137 within hours. Probes re-lock on failure with bound check_ids; NULL-check rows persist at 125 (pre-binding rows keep NULL check_id by design — doctor's own text).
- **Native daily-apply-digest seat restored** (retired→testing→production→enabled; roster rebalanced 21→20). Adopted systemd timer retired+disabled in v9.
- **Verifier hourly mint series shipped** (slo_verifier.py §6b): 3h counts + top-subject-3h with prorated warns; first run caught a real bug in the patch (ISO-T vs space-format lexicographic window = ~25h); fixed to julianday comparisons.

## Measured this morning (2026-12-14 ~02:06 UTC, [LIVE])

- Flow: roots created 2,077/24h vs done events 2,358/24h — drain ahead on roots.
- Incident mints: hourly series 20h=1, 00h=11, 01h=24, 02h=3 (post-guard collapse holds); 3h count 38; top subject 3h = tsk_01M9P8T6DXVM1892MGC4Q9MTVA ×20. Trailing-24h line still reads 1,034 (pre-guard hours dominate the window).
- Refine mints: 10 in 3h (was 812/24h yesterday morning) — the flood subsided with the bulk-promote wave ending; whether a throttle bound it is unmeasured.
- Empty-log timeouts: 128/24h (7.5% of 1,697 runs); succeeded 1,506/24h.
- Tick: 467.6s (dispatch_spawn 422.4s, loops 44.3s, doctor 0.0s) at load 4.0 — Q37 <240s gate closed; earlier samples 269–548s, load-dependent. Supervisor healthy (NRestarts=0 since 00:09 IST), no wedge.
- Gates: gated 137, probing 14, retrying 46; breaker.stage_scope WARN: 37 ready tasks held by gates recorded at a different stage (33 retro, 3 plan, 1 execute).
- Approvals ready 669: Ava skill-refinement G2 250, chair improvement G2 221 + G3 98, OPP-lead skill-refinement G2 33; decisions/24h: policy 148, Ava 38+, others small. G1 authority rows: 22.
- needs_input roots 824, all blocked_reason = "an approval has waited 6h+ … nobody approves their own plan" (654 emp-routed, 170 chair-routed).
- Doctor 16 ERR: unit.failed, schedule.skipping ×10 (heartbeat sweep seat itself refused — its subject task open), dispatch.dead, breaker.unreleasable 125, approvals.unreachable 11, approval.starvation 824, aos.up. (telegram.token rotated off since yesterday's run.)
- Refusals last hour: budget-allowance refusals now the top class across ALL departments (platform-ops 52, community-loo 43, oss-growth 36, freelance 35, opportunity-recon 30, career 28 in 1h) — at caps 900/3000, departments deliver 300+ results/day, so the results ceiling binds every day for every busy dept.

## The open decision (owner, unchanged since round 1 — now with a sharpened edge)

Round 1's Phase 1 package is filed and cannot run its own shape stage through the current harness lane (three simultaneous empty-log timeouts at 00:54Z). The decision: (a) wait for the signed B1 lane fix to execute and carry the carriers, then re-claim; (b) treat the lane itself as the Phase-1 item zero and fix spawn saturation first (bounded concurrent spawns / shed-with-distinct-class); (c) Chair-claim carriers by hand repeatedly until one lands. The owner asks, again: is there a smaller re-architecture — fewer moving parts — that makes this estate boring, or is the Phase 1 package plus B1 lane the irreducible core?
