# CONTEXT PACK — context-pack-2026-12-14-autonomy-delta3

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

# FILE: B-DELTA.md (lines 1,21)

# What landed since round 2 (2026-12-14), and the decision that is open

## Delta since round 2 (context-pack-2026-12-14-autonomy-delta2, settled there)

Round 2 settled: the allowance storm was stale in-memory config (supervisor booted 18:39Z, caps edited 23:47Z, zero restarts); empty-log = spawn-saturation candidate with a solo-carrier falsifier; gates split 120 dead / 37 live; the Phase 1 monolith is not the irreducible core — staged order Phase 0 config → Phase 1 B1+sweep → Phase 2 lean kernel → Phase 3 drain.

Executed after round 2 (owners: Chair-seat agent, platform-ops pipeline):

- **Config loaded**: `[supervisor] max_workers = 12` + `[budget.dept.oss-growth]` 900/3000; graceful supervisor restart 2026-12-14 08:06 IST. Allowance refusals: 353 in the hour before → 0 in the 10 minutes after. Tick: 467.6s → 135.6s first post-restart sample; current sample 190.3s (spawn 155.1s) at load 5.8 — inside the Q37 <240s gate but with the gate's 7-day evidence window unfilled.
- **Gates**: dead-subject NULL purge by individual staged release (147 released; 20 refused as already-moved stage keys). State after: gated 12 / probing 139 / retrying 46. NOW (18:51 IST): gated 141 / probing 16 / retrying 32, NULL-check 149. Gates re-accumulated from 12 to 141 within ~10 hours.
- **Carriers**: Phase 1 package shape SUCCEEDED 03:23Z — its plan stage is now READY (the package, re-scoped by the round-2 verdict to floors+scope+mint-guard, still carries old done-when pins because the task surface has no note verb). F-01 shape timed out again 02:43Z, shape READY. Sweep carrier plan timed out 02:43Z, plan READY. B1 carrier: approve READY (a new approve cycle), execute stages cancelled ×4 by pipeline re-plans; last run succeeded 12:24Z.
- **Minting re-accelerated** (the round-2 "guard effective" read did not hold): incident mints last 6h = 48,73,53,66,63,66 per hour; 3h counts incident 195 / refine 95; top incident subject 3h = tsk_01M9RY0Z8CM7KS7T564ETAQ8VX ×64, trailing-24h top = tsk_01M9P8T6DXVM1892MGC4Q9MTVA ×212. Refine mints 18–45/h steady. Trailing-24h verifier lines: incidents 1,624, refine 1,101.
- **Approvals grew**: ready 875 (chair 541: improvement G2 317 + G3 129 + incident G2 64; Ava 272 skill-refinement G2). Decisions/24h fell: policy 65 total (was 148–195), OPP-lead improvement 30, Ava ~34. G1 authority rows 23 (was 22). awaiting_chair 541.
- **Roster slipped again**: enabled recurring 23 (cap 20), 3 rule violations (sch_01M9S6X8…, sch_01M9SPSB…, sch_01M9T3MK…) — the pipeline seats enabled rows faster than Chair sweeps retire them; production 52.
- **Empty-log improved**: 65/24h (was 128), 4.7% of runs; succeeded 1,291/1,386. Runs_1h 893 (tick-gated throughput healthy post-restart).
- Doctor 16 ERR: unit.failed (logbook-sync, Notion token — owner act, still open), schedule.skipping, schedule.dead (new), dispatch.dead, breaker.unreleasable, approvals.unreachable, approval.starvation. Incidents open 198, unowned>24h 169 (unchanged in kind: "runs keep failing" 97 roots, rubric 14, script-breach 6, doctor 5 per the briefing — matches DB census 97/13/7/6).
- Briefing shape changed: OSS/Career CRITICAL banners replaced by incident-age banners (97+14+6+5 works open >24h by cause). Policy decisions cited 65 in the briefing vs 148 two days ago — the sweep window starvation is back (oldest-first 25-row scan; improvement payload rows again ahead of refinement in the window).

## The open decision (owner)

Round 2's staged order assumed each landing holds. This morning's evidence says landings decay: gates 12→141 in 10h, roster 20→23, policy decisions 195→65, mint guard ≤8/h → ~65/h, empty-log halved but not gone. The owner asks, third time: is per-instance fixing structurally futile against this kernel's regeneration rates — and if the answer is another kernel delta, WHICH ONE, minimal, that stops the regeneration itself rather than each instance? Alternatives on the table: (a) admission control at the mint generators (the Phase 2 mint-guard, re-scoped package, plan READY); (b) acceptance that the estate runs hot and the SLO definition should be re-based to a sustainable band; (c) a freeze-first posture (intake frozen until ready<100 AND gates<50 AND roster=20 all hold simultaneously — no new seats, no new mints above drain).

# SECTION A-STATE

# FILE: A-STATE.md (lines 1,26)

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

# SECTION E-ROUND2

# FILE: ../context-pack-2026-12-14-autonomy-delta2/VERIFICATION.md (lines 1,36)

# VERIFICATION — context-pack-2026-12-14-autonomy-delta2 (Hydrogen xhigh, round 2)

Reviewer reply: RESPONSE.md (final text lines 169–215; lines 1–168 are the reviewer's own drafting scratch, preserved verbatim in RAW-PAGE.md). 4 findings. Every checkable claim recomputed against work.db + holon.toml this session; web citations (none load-bearing) not relied on.

## Per-finding verdicts

| # | Reviewer claim | Verification | Verdict |
|---|---|---|---|
| 1 | Empty-log triple timeout = spawn-saturation × load; smallest guard = bound concurrent spawns (config), then B1 solo; retry-once harmful; shed needs kernel | Tick phases confirm spawn dominance (dispatch_spawn 422.4s of 467.6s, loops 44.3s [LIVE]). `max_workers` IS config-exposed (`cli/supervisor.py:155` `cfg.get("max_workers", 24)`) but NOT set in holon.toml — default 24 live. Falsifier (solo carrier at concurrency=1, load<2) not yet run — carried as the next measurement order. Retry-agreement: DB already shows ready-fallback retrying the three carriers (all three stages read ready again). | **Verified (mechanism + config path); falsifier pending — run it as the Phase 0 experiment** |
| 2 | 900-cap binding arithmetically inconsistent (300+ < 900; 6×900 > succeeded); likely unreloaded config or hidden metric | **Reviewer right, and stronger than stated.** Allowance refusals 1h = 353 across ALL depts at caps 900/3000 — the 900-results ceiling cannot bind at ≤333 runs/dept/24h. Root cause found: `holon.toml` mtime 2026-12-13T23:47Z vs supervisor start 00:09 IST (=18:39Z) with *NRestarts=0* — supervision read the OLD 12/40 caps at boot (self-reload arms only on clean drift; the edit landed after boot? edit 23:47Z > start 18:39Z — so the running process holds pre-edit values). The refusal text names results_last_24h (`kernel_dispatch.py:609`) — the counter is real; the config in memory is stale. Oss-growth override (12/40/3) confirmed shadow — but irrelevant until reload; at reload it binds at 12 while others get 900. | **Verified — and the mechanism named: stale in-memory config, reload requires supervisor restart (graceful). This also explains schedule.skipping and the allowance storm** |
| 3 | Ponytail order: NULL gates > oss override > stale exports > duplicate skills > wake clones > module > LifeOS | Live/dead split measured (reviewer's "not in evidence"): 157 NULL gates → 120 dead-subject (done/cancelled/failed/disabled/missing) vs 37 live-subject. Dead rows are deletable now (doctor's own text: pre-binding rows need release-or-probe, but dead subjects have nothing to re-arm). Flow costs otherwise as round 1. | **Verified; dead/live split now measured — delete-dead first, bind-live second** |
| 4 | Phase 1 monolith is NOT the irreducible core; stage it: Phase 0 config (throttle spawns, budget shape, reload, purge dead gates, Notion token, split duplicate carriers) → Phase 1 B1+sweep → Phase 2 lean kernel (mint guard, floors+dept scope, async prepare_dispatch, F-02/F-01) → Phase 3 drain | Consistent with all measured facts incl. #2's reload discovery (a supervisor restart the monolith ordering never named). Carrier duplication real: package shape overlaps F-01 shape and sweep plan contents. Dispatch_spawn dominance (422s) is the tick<240 blocker the monolith omits — confirmed in tick_state phases. | **Adopted — supersedes v9/v10 ordering** |

## Corrections to my own packs (again)

- B-DELTA claim "departments deliver 300+ results/day so 900 binds" — WRONG as stated (reviewer caught it). Realized maxima: Operations 333 runs/24h, Platform Ops 277, Community LoO 227 (runs, not results). The 900 ceiling binds nobody; the LIVE caps are the pre-edit 12/40 in supervisor memory. My pack's error, recorded here.
- A-STATE "runs_1h low-variance (19–21)" — that sample was taken inside a 467s tick; the hour-window reading is tick-phase-dependent, not estate throughput. Corrected understanding: runs are tick-gated, so a long tick starves the verifier's 1h window.

## Adopted (outline v11)

1. **Phase 0 (config/ops, immediate)**: graceful supervisor restart ONCE to reload holon.toml (this alone retires the allowance storm + re-arms the sized caps); set `[supervisor] max_workers` consciously (measure: try 12, watch spawn phase + empty-log rate; falsifier = solo-carrier test); delete the oss-growth override OR raise it to the global shape (one line); purge the 120 dead-subject NULL gates (rows via kernel route after census), bind/release the 37 live ones ONCE class binding is confirmed (it is: all 8 classes bound); Notion token (owner act); split the Phase 1 package — F-01 and sweep stay their own carriers, package keeps floors/scope/mint-guard only.
2. **Phase 1**: B1 execute (lane fix) + sweep ordering (67% payload-free approvals drain without the owner).
3. **Phase 2 (lean kernel)**: mint guard (terminal-failed block — replaces the landed A1 guard's closed-cause gap; tsk_01M9P8T6… ×20/3h is the residual), G2 floor + restore + dept scope + CEO fallback, bounded/async prepare_dispatch, F-02 stage-scope, F-01 ref format.
4. **Phase 3**: drain 169 unowned + 824 starved to ready<100; cosmetic tail after.

## Rejected / qualified

- "max_workers ≤ 4" — too aggressive blind; the pool is also the throughput path (tick spawn 422s at 24 workers is prepare-bound, not worker-bound). Size from the spawn-phase measurement, start at 12, falsifier-gated.
- "Delete max_results_per_dept_per_day" — results ceiling is a legitimate runaway bound once config actually reloads; the defect was stale memory + the oss shadow, not the ceiling's existence. Keep, sized at 900, revisit after one clean week.
- Web-search flavour in the reply (none load-bearing) ignored per protocol.

## Open falsifiers carried

- Solo carrier still empties at concurrency=1 → harness/payload deterministic; B1-first ordering wins.
- Post-restart allowance refusals persist below 450 runs/dept/day → counter counts something else (budget_usage definition audit).
- Tick ≥240s after Phase 2 with ready<100 held → prepare_dispatch pooling wrong; spawn overhead is fixed-cost.
