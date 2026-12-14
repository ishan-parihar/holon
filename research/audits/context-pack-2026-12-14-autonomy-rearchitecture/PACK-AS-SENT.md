# CONTEXT PACK — context-pack-2026-12-14-autonomy-rearchitecture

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


# SECTION A-STATE

# FILE: A-STATE.md (lines 1,58)

# AOS hierarchy as designed, and as staffed (2026-12-14 04:18 IST)

## Departments (12) and their heads

| department (slug) | display | head (HOD) | employees |
|---|---|---|---|
| executive | Executive Office | Ava (emp_01M5DYT6K005920WY8YWRPCK93) | Ava, Uma, Vik |
| career-pipeline | Career Pipeline | CAR-lead | Nila, CAR-checker |
| community-loo | Community LoO | LoO Lead | LoO Maker, LoO Checker, LoO Conversational |
| design-aesthetics | Architectural Leads | ARC-lead | Sena, ARC-checker |
| freelance-agency | Freelance Agency | FRE-lead | Remy, FRE-checker |
| lifeos | LifeOS | — (no head) | — (no employees) |
| opportunity-recon | Opportunity Recon | OPP-lead | OPP-maker, OPP-checker |
| ops | Operations | Ops Lead | Ops Maker, Ops Checker |
| oss-growth | Oss Growth | Iris | Nyx, Cato |
| platform-ops | Platform Ops | Rook | Ada, Juno |
| tools | Tools | Tess | Milo, Cara, Oto |

Total: 33 employees. LifeOS is an empty department (no head, no staff).

## Who reports to whom (dept × staff, roles, concurrency)

- Executive Office (dept_01M4R96CA): Ava — head, planner, steward, executor, conc 2; Uma — researcher, conc 3; Vik — verifier, conc 3.
- Career Pipeline: CAR-lead — head, steward, conc 1; Nila — executor, planner, conc 3; CAR-checker — researcher, verifier, conc 3.
- Community LoO: LoO Lead — head, steward, conc 1; LoO Maker — executor, planner, conc 3; LoO Checker — researcher, verifier, conc 3; LoO Conversational — executor, conc 2.
- Architectural Leads: ARC-lead — head, steward, conc 1; Sena — executor, planner, conc 3; ARC-checker — researcher, verifier, conc 3.
- Freelance Agency: FRE-lead — head, steward, conc 1; Remy — executor, planner, conc 3; FRE-checker — researcher, verifier, conc 3.
- Opportunity Recon: OPP-lead — head, steward, conc 1; OPP-maker — executor, planner, conc 3; OPP-checker — researcher, verifier, conc 3.
- Operations: Ops Lead — head, steward, conc 1; Ops Maker — executor, planner, conc 3; Ops Checker — researcher, verifier, conc 3.
- Oss Growth: Iris — head, steward, conc 1; Nyx — executor, planner, conc 3; Cato — researcher, verifier, conc 3.
- Platform Ops: Rook — head, steward, conc 1; Ada — executor, planner, conc 3; Juno — executor, planner, conc 3. (Platform Ops has NO researcher/verifier seat.)
- Tools: Tess — head, steward, conc 1; Milo — executor, planner, conc 3; Cara — researcher, verifier, conc 3; Oto — executor, planner, researcher, verifier, conc 3.

Pattern: each department is head + one planner/executor + one researcher/verifier. Heads carry concurrency 1 everywhere except Ava (2).

## Authority table (the signing ladder as it stands now)

Wildcards: chair `*` G4 (2026-10-12, "the Chair holds full authority"); Ava `*` G3 (2026-11-24, "the CEO arbitrates across departments at grade 3"); every other head `*` G2 (2026-11-24, "a HOD signs its own department's grade-2 work") except Ops Lead whose wildcard row reads "the operator's ruling: incidents belong to ops; grade 3+ still escalates" (2026-11-26).

Class rows BELOW wildcard (21 rows, all kernel demotions after 2 failed verifications, most written 2026-12-12/13): Ava improvement G1, incident G1, repair G1; Tess improvement G1, skill-refinement G1; Rook improvement G1, skill-refinement G1; CAR-lead improvement G1, routine-repair G1 constellated; FRE-lead improvement G1, skill-refinement G1; ARC-lead improvement G1, skill-refinement G1; Iris improvement G1, skill-refinement G1; OPP-lead skill-refinement-class rows G1; LoO Lead improvement G1, skill-refinement G1, daily-quote-verification G1, verify-social-publish G1; Ops Lead improvement G1, incident G1, repair G1.

One surviving Chair widening: OPP-lead improvement G3 (2026-12-13, "alternate G3 signer so the Chair bucket stops being single-seat"). Ava's identical improvement G3 widening of the same day was demoted back to G1 on 2026-12-13T15:42 ("2 failed verification(s)"). Demotions carry `[governance] authority_demote_ttl_h = 168` — ceilings re-narrow within the week by construction.

## The four tiers (owner ruling, 2026-11-24)

1. Script lane (no-risk production tasks): auto-approved by operation_auto_approve.
2. Internal policy: grade ≤2 in listed classes, plan body without apply/command/cron/decompose payload, decided by `policy:internal_approve` (no employee).
3. HOD: signs own-department grade-2 work (wildcard G2, class rows permitting).
4. CEO (Ava): cross-department arbitration at G3 (wildcard G3).
5. Chair (human owner): G4 wildcard; the only signer above CEO ceilings, breaker releases, promotions.

## Approval pressure (live, 2026-12-13 ~22:40 UTC)

Ready approvals 721: chair improvement G2 217 + G3 98 (unreachable at G3 until OPP-lead widened; now OPP-signable but still minted to chair), chair incident G2 21, chair repair G3 8, chair repair G2 3, chair incident G3 3; Ava skill-refinement G2 279 (her class row is G1 — demoted), Ava skill-refinement G3 4; OPP-lead skill-refinement G2 46; others small.

Decisions in the last 24h: policy:internal_approve skill-refinement 107 + improvement 88; Ava improvement 47, repair 17, incident 13; Tess skill-refinement 32; LoO Lead skill-refinement 30; OPP-lead improvement 24; plus smaller HOD decisions. Total human+brain decisions ≈ 300/day against minting far above that.

awaiting_chair 350, awaiting_delegated 371 (holon status). `approval.starvation` ERR: 818 works in needs_input because an approval outlived its seat.

# SECTION C-LAW

# FILE: C-LAW.md (lines 1,33)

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

# FILE: D-EVIDENCE.md (lines 1,38)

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

# SECTION B-ASK

# FILE: B-ASK.md (lines 1,21)

# Delta since the last round (2026-12-13), and the decision that is open

## What landed in the last 24h (verbatim owners)

- v8 C1: `[budget] unlimited` flipped false (Chair act, holon.toml) — dept ceilings now refuse work same-night (ops 309 of 12 results; career 160 of 12 with 420 ready waiting).
- A1 incident-cooldown carrier + tick kernel residual + approval-routing carrier: execute+verify done (Platform Ops pipeline). Mint lines unchanged tonight (3,169 incidents/24h) — landed is not effective yet.
- B1 empty-log lane carrier: retro done, approve READY.
- F-01 wake/claim task claimed shape-stage-ready; sweep-ordering carrier plan ready.
- v8 D3: 7 eternal-retry subjects cancelled; D1: 6 drift seats certified+promoted; D2: needs_input batch 1 (25 dead cancelled / 25 alive replanned).
- Demotion machine re-narrowed Ava's improvement G3 widening to G1 within ~11 hours (2026-12-13T15:42).

## The open decision (owner)

Re-architect toward strict hierarchy — CEO (Ava) manages/approves HODs; each HOD manages/orchestrates staff, department and its objectives — or accept the current flat policy-mediated shape (policy sweep + demotion-weighted authority + Chair ceiling) and fund its specific defects. The owner has circled this question through v1–v8 outlines; every pass fixed instances while mint/drain rates regenerated the pile.

## Asks for the reviewer

1. Is the hierarchical shape (CEO→HOD→staff with real delegation) achievable by *re-scoping authority rows and mint routing* on this kernel, or does it need kernel changes (delegation edges, department-scoped sign-off, demotion policy)? Name the minimum kernel delta.
2. Where does autonomy actually stall — minting, approval capacity, demotion, or budget shape? Rank the binding constraints with the evidence given; say which single lever frees the most flow.
3. The redundancy classes (84 wake clones, dual clocks, 816 stale skill exports, 9 duplicate-skill candidates, 3758-line module) — consolidate, delete, or leave? Give the order.
4. What is the smallest change set that makes this estate *boring*: mint below drain for 7 straight days, zero unowned incidents, tick <240s sustained?

# SECTION F-LENSES

# FILE: F-LENSES.md (lines 1,13)

# F — Lenses for the re-architecture review

Each lens must name ONE finding the system's own words cannot express.

**Lens 1 — Span of control.** CEO holds 279 ready skill-refinement approvals at class-row G1 (demoted below her G3 wildcard). HODs hold conc 1. Policy decides ~195/day. Model the approval graph as a queueing network: what is the steady-state depth at each tier, and which tier saturates first under mint 3,169 incidents + 1,691 refines/day?

**Lens 2 — Delegation integrity.** The design says HOD signs own-dept G2; the kernel demotes HOD class rows to G1 after 2 failed verifications, and demotion wins over wildcard. Is a delegation ladder that the kernel re-narrows weekly a ladder at all? What demotion policy (floor, TTL, restore-on-success) would make delegation stable without making it permanent?

**Lens 3 — Minting as policy.** 5,170 kernel-minted roots/day. Every mint spawns approval demand downstream. The budget flip moved the throttle from global (unlimited) to departmental (12 results/day) — and departments now refuse with hundreds ready waiting. Where should admission control live: per-mint budget, per-department ceiling, or per-subject cooldown? What does each do to the other queues?

**Lens 4 — Hierarchy vs flat policy.** The owner wants CEO→HOD→staff. The kernel today is flat: policy sweep (no person), wildcard authority, department routing by mint defaults. Is hierarchy a staffing rule, an authority rule, or a kernel rule? What is the minimum per tier, and what breaks if Platform Ops (no researcher/verifier seat) and LifeOS (no staff at all) stay as they are?

**Lens 5 — Redundancy debt.** 84 disabled wake clones, dual-clock daily-apply-digest, 9 adopted-inactive units, 816 stale skill exports, 9 duplicate-skill candidates, one 3758-line module. Ponytail-audit order: delete first, consolidate second, leave third. Which of these actually cost flow today vs which are cosmetic?
