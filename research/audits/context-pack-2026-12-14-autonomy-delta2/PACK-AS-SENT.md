# CONTEXT PACK — context-pack-2026-12-14-autonomy-delta2

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION B-DELTA

# FILE: B-DELTA.md (lines 1,31)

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

# SECTION A-STATE

# FILE: A-STATE.md (lines 1,24)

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

# SECTION C-LAW

# FILE: ../context-pack-2026-12-14-autonomy-rearchitecture/C-LAW.md (lines 1,33)

# Standing law this system lives under (verbatim owner rulings + constitution extracts)

## SLO (Q1, owner-grilled)

0 doctor ERR; 0 incidents >24h unowned; continuous claiming; daily verified results; held 30 days across the full estate. (Current: 15 ERR, 151 unowned >24h, ready 4,582 ≥100 freeze on — SLO FAIL.)

## Authority model (from BYLAWS §6 and four-tier ruling, 2026-11-24)

- "four tiers: a HOD signs its own department's grade-2 work"; "the CEO arbitrates across departments at grade 3"; "the Chair holds full authority" (wildcard G4).
- nobody approves their own plan (self-approval refused at `work.py` decide; CEO-scoped exemption capped by ceiling).
- Class rows shadow wildcards; a class row below the wildcard is invisible until a queue census counts it.

## Kernel-ownership rules

- Kernel code defects are fixed via pipeline tasks in the holon repo, never hot-patched in the live tree (Q18 hybrid: config/doc direct, code via pipeline).
- Wide autonomy envelope (Q3): the Chair-seat agent may release gates, apply isolation, commit the dirty tree, replan approvals, fix config/doc kernel defects directly; code via platform-ops tasks.
- Escalation: unowned >24h pages the Chair (Q13). HOD demotion floor G2 for authority rows (Chair rule — demotions DO write G1 rows, contradicting the floor; treat as a measured fact to reconcile).
- Intake freeze when ready stages ≥100 (Q4/Q17); auto-lifts below 100.
- Wave-1 roster hard cap 20 production recurring routines (Q20); enabled ⊆ production.
- Q37 wave-2 gate: tick <240s sustained 7d AND live smoke green. Tick now 268.9s at load 2.8 (gate closed).
- No Hermes cron over the estate (owner ruling 2026-12-02): holon's own automation plane is the only automation of the estate.
- Backups: same-device snapshots now, git-synced backups later, never RackNerd (owner ruling). `[retention] backup_keep = 7`.

## Incident/approval mechanics (kernel source, measured)

- Mint (`kernel_housekeeping.py _incidents`): `Incident: runs keep failing on <job>` when failed runs since last success ≥2 and job ran within 3 days. `_incident_open` dedupes ONLY against open incidents; resolvers close on recovery (done/cancelled children read as recovered) → next sweep re-mints. A terminal-`failed` root satisfies the trigger forever. Top subject `tsk_01M9CXW2J23E8YBE81K6FTSS49` minted 333 times/day.
- Policy sweep (`kernel_housekeeping.py` internal_approve, ~1742): hourly; grade ≤2 AND task class in `[governance] internal_approve_classes` (currently improvement, incident, skill-refinement) AND plan body without apply/command/cron/decompose payload; scans `ORDER BY grade, created_at LIMIT 25`, skipping payload rows without counting them as decided → a payload-free class newer than payload-carrying siblings gets zero decisions (skill-refinement decided 0/24h on 2026-12-13 morning; 107/24h by evening after the estate churn shifted the window).
- Claim/wake predicate drift (F-01, source-confirmed): `kernel_checks.py _claimable_for` binds `emp:<id>` for both assignee and approver; `work.py` claim binds bare `who.id` for assignee and `who.ref` (`emp:<id>`) for approver only → assigned-ready stages read "no ready stage is free" to wake probes.
- Gate inheritance (F-02): `gated_task_ids` joins ready tasks to schedule subjects through ANY prior run's `schedule_id`; efficacy gates hold approve stages of unrelated roots. `breaker.stage_scope` WARN: 34 ready tasks held by a gate recorded at a different stage.

## Bot notification shape (the surface that paged today)

Telegram CRITICAL banners: OSS Growth & Career Pipeline "recurring work unhealthy" (6 firings/2 outputs/7d, ZERO artifact-verified; 168 of 234 runs failed 72%); Pulse: 3,946 open works, 727 approvals ready (351 yours), 693 questions, 183 incidents open; autonomous wins: 145 approvals self-decided by policy in 24h. The named remedy string `holon work list --dept` is a RETIRED verb (fixed at source 2026-12-13, commit 0941e89, but the briefing text is stale until broker restart).

# SECTION D-EVIDENCE

# FILE: ../context-pack-2026-12-14-autonomy-rearchitecture/D-EVIDENCE.md (lines 1,38)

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

# SECTION E-ROUND1

# FILE: ../context-pack-2026-12-14-autonomy-rearchitecture/VERIFICATION.md (lines 1,40)

# VERIFICATION — context-pack-2026-12-14-autonomy-rearchitecture (Hydrogen xhigh)

Reviewer: gemini-4-hydrogen/xhigh via AI Studio (inline), response fetched from page 52 (DISPATCH.json). 8 findings. Verdicts below were recomputed against `~/holon/execution/runtime/work.db` the same session. Web citations in the reply are vertexaisearch grounding redirect URLs — opaque, unverifiable as sources; findings resting on them are classified *my finding prompted by theirs* at best, and none below depends on the citation for its arithmetic.

## Per-finding verdicts

| # | Reviewer claim | Verification | Verdict |
|---|---|---|---|
| 1 | Authority-row edits fail; kernel delta required (G2 floor, dept scope, seat fallback, F-01/F-02) | 21 G1 class rows confirmed live in `authority`; Ava improvement G3 widen demoted to G1 2026-12-13T15:42Z confirmed. Dept scoping absent from `authority` schema (approver, task_class, max_grade only) — confirmed by PRAGMA. F-01 source-confirmed v8. F-02/34 stage-scope held confirmed (doctor WARN). | **Verified (pack-anchored)** |
| 2 | Platform Ops verification stalls under strict isolation; LifeOS empty; org census conflict (12/33 vs 11/32) | Platform Ops has 4 staff now (Rook/Ada/Juno/Ves) — pack said 3 (Ves hired after pack cut; table 11 rows/32 staff arithmetic flaw in MY pack: sum of listed rows is 32 staff incl. head rows, header said 33 — reviewer caught a pack error). Carrier verify assignees: Ops Checker (Operations dept) — cross-dept verification already happens in practice (kernel work routed to ops, not platform-ops home). LifeOS: 0 tasks, 0 nonterminal — falsifier met: empty shell, no stall, no backlog. | **Partially verified; org census = my pack error (32 staff rows, header 33 wrong); LifeOS falsifier MET** |
| 3 | Constraint ranking: mint(1) > budget(2) > demotion(3) > capacity(4) > F-01(5) > F-02(6); top lever = stop terminal-failed mints | Mint 5,170/7,050 (73.3%) ✓; caps 12/40/2 ✓ (holon.toml); 10 staffed depts ✓ (`count(DISTINCT dept_id)=10`); 566/721 = 78.5% stalled under demoted ceilings ✓ (279+217+98-overlap arithmetic recomputed from approver census — reviewer summed chair G2/G3 classes; verified). Falsifier test (mints <300/day yet ready ≥100 under caps) is testable in ~7d. | **Verified arithmetic; ranking = their inference, adopted pending falsifier** |
| 4 | Missing splits could invert ranking: payload-free share, assigned share, post-flip drain window | **Measured this pass:** payload split on 720 ready approvals = clean 481 (67%) / payload 239 (33%) / unknown 0. Assigned share of 4,580 ready = 670 (14.6%): approve stage 583/719 assigned, plan 53/3,554. Both falsifiers: clean >50% → sweep fix (#4 capacity) beats demotion (#3) for the approval queue; assigned <50% (14.6%) → F-01 (#5) does NOT beat capacity. Decision-count mismatch (358+ vs ~300): A-STATE "~300/day" was my undercount; reviewer right — decisions are policy 195 + staff 163 = 358+/24h. | **Falsifiers run: capacity > demotion for approvals; F-01 stays last. My pack's ~300/day corrected to 358+** |
| 5 | DELETE 131 unbound gates first; kill dual timer (ponytail 1–2) | 131 breaker.unreleasable ERR confirmed; doctor's own exit text says release OR bind OR auto-probe — gates still hold 34 stage-mismatched tasks; dual_pair WARN confirmed (daily-apply-digest both clocks). "DELETE" overstates: kernel route is `lifecycle release --orphan-gates` (probe run, not delete) — Chair call after consolidation census. | **Verified direction; verb corrected (release-to-probe, not delete)** |
| 6 | Ponytail 3–6: delete 84 clones; delete/regenerate 816 exports; consolidate 9 skills; leave 3758-line module | 84 disabled clones confirmed (flow cost ~0 — disabled rows inert); 816 export_stale WARN confirmed; 9 duplicate candidates confirmed (candidates, not verdicts); module 3758 lines confirmed, tick doctor phase 0.0s so flow cost ~0 today. | **Verified; order = cosmetic tail, agreed** |
| 7 | Phase 0→1→2 sequence: sign B1, gates/dual-clock, cap 21→20, Notion token, raise dept caps; then upstream shed (A1, refine/audit caps, sweep fix, F-01/F-02, G2 floor, reroute Chair rows); then close 151 unowned + 818 starved to ready<100 | Phases consistent with evidence; "raise 12/40 caps" qualified by finding #3's own budget math (caps bite: ops 309/12, career 160/12). Notion token = owner act. Phase ordering (config → kernel → drain) matches v6/v7/v8 order independently derived. | **Verified as sequence; cap-raise needs sizing (see note)** |
| 8 | What NOT to build: LifeOS staffing, strict isolation, module refactor, AI approvers, gate-probe retries, Hermes crons, blind unlimited | LifeOS empty (0 tasks) — staffing it builds nothing. Strict isolation contradicts observed cross-dept verification (finding 2). Hermes-cron ban is owner law (Q-2026-12-02). Blind unlimited = pre-v8 state (ops 309/385 overload measured). | **Verified** |

## Corrections to my own pack (reviewer caught)

- A-STATE header "33 employees" → 31 active + 1 unstaffed dept rows sum to 32 listed; live active = 31, departments = 12. Header fixed here in the verdict record; pack stays as-sent (record integrity).
- A-STATE "~300/day decisions" → 358+/24h (policy 195 + staff 163).

## Adopted (into outline v9)

1. Hierarchy is NOT config-only: minimum kernel delta = G2 HOD floor enforcement + restore-on-success, dept-scoped sign-off with empty-seat CEO fallback, F-01/F-02 fixes. (Finding 1)
2. Constraint order: mint > budget > demotion/capacity (capacity measured ahead of demotion by the payload split: 67% clean approvals are sweep-reachable once ordering lands) > F-01 > F-02. Top lever: stop terminal-failed incident/refine mints at the source (A1 guard already landed but mint lines unchanged — verify the guard actually binds; if it doesn't, the carrier needs a rider).
3. Ponytail tail order: gates release-to-probe + dual-clock retirement (flow) → clones/exports/skills (cosmetic) → module split LAST (after SLO held).
4. Phase sequence adopted with one correction: raise dept caps is *sizing*, not a Phase-0 blanket raise — caps must exceed realized drain per dept (career 160 results/day vs cap 12) or the flip trades flood for refusal-storm.
5. NOT-build list adopted verbatim.

## Rejected / qualified

- "DELETE 131 gates" → release-to-probe via kernel route after consolidation census (doctor's own exit). Deleting gate rows blind would re-arm nothing and lose the probe evidence.
- Web-citation claims (findings 5–7 [1.1.6]/[1.3.2]/[1.2.1]/[1.2.4]) treated as assumption-grade; no adopted item depends on them.

## Open falsifiers carried forward

- Mint <300/day with ready still ≥100 → budget (#2) was the true constraint all along.
- Post-sweep-fix policy decisions still zero in a class → window starvation persists (scan fix wrong).
- Ready <100 with tick ≥240s → spawn overhead is fixed-cost; worker pooling becomes the kernel ask.
