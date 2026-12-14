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
