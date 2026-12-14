# CONTEXT PACK — context-pack-2026-12-14-boundary-audit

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

# FILE: B-DELTA.md (lines 1,14)

# What landed since round 3 (2026-12-14), and the decision that is open

## Executed after round 3 (owners: Chair-seat agent, platform-ops pipeline)

- **Logbook-sync removed entirely** (owner ruling 2026-12-14: the mechanism is deprecated; the Notion system was re-architected separately): `logbook-sync.timer`+`.service` disabled, unit files deleted, `capabilities/logbook/` tarred to `backups/archive/logbook-removed-20261214T203527/` (1.4M) and deleted; the 388M `adapters/deepseek-harness.REMOVED-20261210` tree archived the same way. Doctor briefly spiked 19→22 ERR because the kernel's smoke registry still names the deleted `logbook:logbook` route (`org: logbook:logbook failed`, `smoke.dead_subject`) — a boundary leak, not a sync problem.
- **A1 gates**: 83 dead-subject NULL gate ROWS deleted (never staged-release — round 2's adopted order, round 3's correction). Gates now gated 74 / probing 18 / retrying 15; 66 live-subject NULL rows remain (kernel bind path, doctor's own text).
- **A2 authority**: 23 kernel-demoted G1 class rows restored to G2 via `holon charter authority` (G1 now 0; decay watch = the floor's falsifier).
- **A3 roster**: 3 drift seats dossier-probed ×2 and promoted; 3 never-ran enabled seats retired. Enabled 20, production 52, violations 0.
- **B1 lane fix landed by the pipeline unaided** (execute + verify done; a second execute succeeded). F-01 shape and the Phase 1 package plan are CLAIMED and running this census. Sweep plan still refuses every planner seat (FIFO behind 3,500+ plan-ready).
- Carriers running at last census: package plan, F-01 shape, B1 execute. Throughput 1,020–1,041 runs/h. Tick noisy 136–355s (gate <240s unmet on this sample; Q37 needs 7 sustained days). Doctor 22 ERR / 115 WARN.

## The open decision (owner)

The owner now asks for a **clean boundary between the core kernel and everything else** — departments, capabilities, adapters, automations, tools, units — so the AOS can be operated by anyone, for any custom use case, without redundant friction when expanding or scaling. And the integrity mechanisms (anti-fragmentation, anti-redundancy validation) should be **baked into the kernel itself**, not performed by the Chair-seat agent each round. Round 4 must audit the full non-kernel surface and name the minimal boundary contract: what the kernel guarantees, what a department/capability/adapter must declare to plug in, and how the kernel validates the seam continuously (the logbook route is the worked example: a deleted capability left the kernel's smoke registry pointing at a ghost, and doctor paid for it until a human noticed).

# SECTION A-SURFACE

# FILE: A-SURFACE.md (lines 1,83)

# Surface area outside the core kernel (2026-12-14 census)

## The kernel (the boundary's inner side)

Repo `~/Documents/github/agentic-systems/holon`, package `holon/` (11M):
`core/`, `execution/` (kernel_dispatch, kernel_housekeeping, kernel_checks,
kernel_lib, breaker, org, work, lifecycle, budget, drivers, cron, policy,
grading, failure, …), `capabilities/` (kernel-side plugins: kb, memory,
playbooks, decisions, dream, ad, context), `integrity/` (doctor + checks),
`cli/`, `ux/`, `skills/`, `tools/`, `bylaws/`, `mcp.py`, `migrations/`,
`vendor/`. Adapters in-repo: claude-code, deepseek-harness, hermes, jcode,
notion, operant, systemd, telegram, web, zeroclaw, instance.

## Everything outside it (the boundary's outer side)

- **Instance home** `~/holon/` (65G): `departments/` (9 dirs: career-pipeline,
  community-loo, design-aesthetics, freelance-agency, lifeos-ops, noida-lane,
  opportunity-recon, oss-growth, _role-jd), `capabilities/` (19 dirs after
  logbook's removal: memory 262M, identity 23M, crm 16M, strategy 11M, infra,
  kb, lead-kb, lead-scan, lead-score, campaigns, decision-log, estate-
  integrity, offer-desk, outreach-mail, outreach-ops, publishing, research-kb,
  studio, telegram), `adapters/` (3 dirs: deepseek-harness, jcode, operant),
  `config/drivers/` (claude-code, jcode, operant live; deepseek-harness +
  hermes `.retired-*` stubs), `execution/runtime/` (work.db 466M), backups.
- **Departments in DB** (12): executive (Ava), career-pipeline (CAR-lead),
  community-loo (LoO Lead), design-aesthetics (ARC-lead), freelance-agency
  (FRE-lead), lifeos (NO HEAD — empty shell), opportunity-recon (OPP-lead),
  ops (Ops Lead), oss-growth (Iris), pioneer (NO HEAD), platform-ops (Rook),
  tools (Tess). 31 active employees, 10 staffed departments.
- **Automations**: schedules recurring 20 enabled / 84 disabled; wakes 87
  enabled / 87 disabled. Lifecycle: operation production 52 / testing 31 /
  retired 21; wake testing 87 / retired 101; adopted testing 9 / retired 33.
- **systemd user units** (15 holon-*): holon.service (supervisor),
  holon-broker, holon-tick, holon-watchdog, holon-web-console,
  holon-telegram-conversational, holon-telegram-dashboard, + timers
  feed-bridge, instance-autocommit, liveness, watchdog (+ dropped units:
  holon-tick.timer exists alongside the supervisor's own tick).
- **Kernel-repo tools/** (outside the package): credibility engine, invariants,
  notion_client.py, migrate_logbook_schema.py, tg_claims/tg_drive,
  web_console.py, verify*.py, etc.
- **External runtimes the estate shells out to**: jcode (driver), claude-code,
  operant (gateway, separate home `~/.operant`), hermes (this executive seat),
  ntn (Notion CLI — now unused by any timer), ollama fleet, telegram bot api.

## Current seam mechanisms (how the inside talks to the outside today)

- `_org.yaml` per department/capability (head, write_gate vocabulary:
  enforced / unenforced / ephemeral / exempt:<reason>, smoke_check, store_path).
- `smoke.yaml` per department; doctor checks (estate-integrity,
  lifecycle.coverage/duplicate, isolation.reach, smoke.*) read them.
- `automation_lifecycle` DB table (kind operation/wake/adopted ×
  production/testing/retired) + `schedules` (cron, employee, stage, template).
- `config/drivers/*.toml` (driver selection per lane) + `adapters/` (harness
  adapters executing lanes).
- `adopted_automations` (external systemd units adopted as estate citizens —
  the logbook-sync row is now stale history: `internalize-candidate`,
  disposition set 2026-12-12, unit deleted 2026-12-14).
- `holon.toml` (instance config: budget, governance, supervisor, retention,
  efficiency) — read at supervisor boot, NOT hot-reloaded (round 2's storm).
- Skills: kernel `holon/skills/` + instance `capabilities/*/skills` exports
  (816 stale files measured round 1).

## Known seam leaks (measured)

1. **Logbook ghost route**: deleting `capabilities/logbook/` left the kernel's
   smoke registry naming `org: logbook:logbook` — doctor WARNs
   `smoke.dead_subject` forever until a human retires the route. The kernel
   has no "capability removed → route retired" path.
2. **Stale adopted row**: `adopted_automations` still carries logbook-sync.timer
   as an internalize-candidate though the unit is deleted.
3. **Two department truths**: DB has 12 departments (lifeos, pioneer headless);
   disk has 9 dirs (lifeos-ops, noida-lane exist on disk). `holon dept list`
   and `ls departments/` disagree.
4. **Driver stubs**: `config/drivers/*.retired-*` files remain forever; the
   deepseek-harness adapter dir in `~/holon/adapters/` outlived its driver.
5. **Wake clones**: 87 disabled wake schedules + 101 retired lifecycle wake
   rows persist as bookkeeping (round 1: `schedule.nowake` needs staged wakes).
6. **Config reload**: holon.toml edits are inert until supervisor restart
   (round 2: the 353/h allowance storm was stale in-memory config).
7. **Route registry is prose**: smoke routes live in `_org.yaml` smoke_check
   strings + smoke.yaml files; nothing validates that every named route's
   subject still exists (the logbook case) or that every capability's store
   is gate-covered (write_gate is self-declared).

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

# SECTION E-ROUND3

# FILE: ../context-pack-2026-12-14-autonomy-delta3/VERIFICATION.md (lines 1,28)

VERIFICATION — context-pack-2026-12-14-autonomy-delta3 (Hydrogen xhigh, round 3)

Reviewer reply: RESPONSE.md (11,581 chars, DOM scrape page 28, 2026-12-14 19:37–19:45 local). First send (page 24) rendered only a "Thought" turn — no answer, no error, ~35 minutes; quarantined as RESPONSE-PROMPT-ECHO.md in /tmp and moved out of the round dir; never relied on. Round 3 carried 4 findings. Every checkable claim recomputed against work.db + holon.toml this session; the two SRE citations were spot-checked as real chapters (Addressing Cascading Failures; Handling Overload, sre.google) and treated as flavour, no load-bearing weight.

Per-finding verdicts

#	Reviewer claim	Verification	Verdict
1	"Landings decay" conflates 4 mechanisms: gates + decisions are unexecuted Round 2 actions (staged-release instead of row deletion; sweep carrier still plan-READY); mints + roster are true loops. Minimal delta = generator-level admission control, not a blind global mint budget, not gate admission.	Textbooks check out against live census: gates gated 145/probing 12/retrying 33, total 190 rows, NULL 149 [LIVE] — probing collapsed back to gated, consistent with re-latch (reviewer's row math 197→189 is directionally right; exact post-purge snapshot exists only in the pack). Policy decisions 91/24h [LIVE] (policy refine 33 + improvement 25; OPP-lead 32) — window starvation real. Mint hourly 53–66/h [LIVE]; top subjects ×60/3h ×2; refine 90/3h [LIVE]. Roster 23 enabled, 3 violators named verbatim [LIVE].	Verified (all quantitative anchors confirmed; mechanism split accepted)
2	Hard freeze is the wrong instrument: external freeze already ON yet ready +497 (4,582→5,079), approvals +154, unowned +18; 95.9% of creation is kernel/audit so a freeze on intake leaves the mint untouched; full freeze deadlocks (recovery itself needs dispatch). Needs_input 931 already outside the unfreeze predicate.	Ready 5,092 now [LIVE, verifier] — growth continued past pack time. External share 291/7,050 [LIVE, D-EVIDENCE] verified in pack. The arithmetic (approvals +275/d at current decision rates) is consistent with observed +154/14.5h. Freeze-to-needs_input causal claim correctly labelled not-in-evidence by the reviewer.	Verified + adopted — posture (c) rejected
3	Ponytail order by flow cost: NULL gates (delete ~120 dead rows, NEVER staged-release) > 23 G1 rows (restore to G2) > leave the rest (module 3,758 lines doctor-phase 0.0s, 816 stale exports, 9 duplicate skills, 84 wake clones, LifeOS) until post-drain.	Doctor 16 ERR / 112 WARN [LIVE] with breaker.unreleasable + approval.starvation present; G1 rows 23 [LIVE]. The never-staged-release instruction matches round-2's own text (delete dead first, bind live second) — v11's staged release of dead rows is the recorded deviation that re-latched. Flow costs for leave-items are 0-measured in evidence; accepted as priced.	Verified — my v11 order violated round 2 here; owned
4	Recommend (a) admission kernel delta sequenced behind immediate dead-gate deletion + existing carriers (B1/Sweep/F-01); reject (b) re-based SLO band and (c) hard freeze. Falsifier: 72h post-mint-guard-v2 measurement (mints, top subject, ready monotonicity); switch to (c) if ready still climbs with mints <10/h; switch to (b) only on 7 clean days.	SRE citations real (chapters verified by title/URL match; not independently re-read line-by-line — flavour only). Verdict follows from verified deltas (ready growth under freeze, positive-feedback signs), not from citations. The 72h falsifier is measurable with the existing verifier's 3h/24h mint lines.	Verified — adopted as outline v12

Corrections to my own packs (third round in a row)
- B-DELTA presented gates 12→141 as "regeneration." Wrong frame: I staged-released dead NULL gates in v11 instead of deleting the rows, against round 2's adopted order. Re-latch was the predictable consequence. The pack's own words ("dead-subject NULL purge by individual staged release") contained the error; the reviewer caught the mechanism.
- A-STATE timestamp discrepancy (restart 08:06 IST vs 11:21 IST): the 11:21 reading was the service's ActiveEnterTimestamp after a second restart I did not record in B-DELTA. Reviewer flagged it correctly; my pack mixed two boots in one state file.
- Round-1 pack SLO line (stale numbers 15 ERR/151 unowned) was carried verbatim into C-LAW again in round 3 — inert but sloppy; flagged here so it dies in future packs.

Adopted (outline v12)
Immediate (ops, 0 code): delete ~120 dead NULL gate ROWS (not staged release); restore 23 G1 authority rows to G2 (Chair act, recorded); Notion token (owner act, still open); halt carrier re-plan churn (B1 ×4 cancellations — require shape-done before re-plan).
Carriers (READY, pipeline): B1 execute, sweep ordering, F-01 shape. Package stays re-scoped to floors + dept scope + mint guard.
Minimal kernel delta (Phase 2, ONE package, plan READY): generator admission control — (1) (subject,cause) cooldown persisted across closure + terminal-failed exclusion; (2) refine + non-critical kernel/audit mints under ready>=100 backpressure; (3) enabled<=20 enforced at schedule activation; G2 floor + restore; dept-scoped sign-off + CEO fallback; async/bounded prepare_dispatch; F-02 stage-scope.
Rejected: blind global mint budget (noisy-neighbor starvation), hard freeze (deadlock + wrong target), re-based SLO (positive feedback, not a stable band), Phase 1 monolith re-merge, Hermes cron, module/skill/wake/LifeOS refactors pre-drain.
Falsifier (72h post-guard): mint_incidents_24h ≤192, top subject ≤25/24h, mint_refine_24h <200, ready falling monotonically → package sufficed. Ready climbing with mints <10/h → switch posture to (c). Empty-log >15% post-B1 → revisit.

Open falsifiers carried
Solo carrier still empties at concurrency=1 → harness/payload deterministic; B1-first ordering wins.
Post-restart allowance refusals persist below 450 runs/dept/day → counter counts something else (closed round 2: storm retired by reload).
Tick ≥240s after Phase 2 with ready<100 held → prepare_dispatch pooling wrong; spawn overhead is fixed-cost.
