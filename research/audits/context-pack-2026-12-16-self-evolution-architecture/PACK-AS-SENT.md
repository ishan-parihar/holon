# CONTEXT PACK — context-pack-2026-12-16-self-evolution-architecture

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

# FILE: research/audits/context-pack-2026-12-16-self-evolution-architecture/B-DELTA.md (lines 1,84)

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

# SECTION F5-ROSTER

# FILE: research/audits/context-pack-2026-12-16-self-evolution-architecture/F5-ROSTER.txt (lines 1,128)

# roster & authority (2026-12-16 21:40+05:30 IST)

## departments (13, 11 headed)

- Architectural Leads: head=set, employees=3
- Career Pipeline: head=set, employees=3
- Community LoO: head=set, employees=4
- Executive Office: head=set, employees=3
- Freelance Agency: head=set, employees=3
- LifeOS: head=NONE, employees=0
- Operations: head=set, employees=3
- Opportunity Recon: head=set, employees=3
- Oss Growth: head=set, employees=3
- Pioneer: head=NONE, employees=0
- Platform Ops: head=set, employees=4
- Tools: head=set, employees=4
- Trading Ops: head=set, employees=3

## employees (36)

Architectural Leads | ARC-checker | ["researcher", "verifier"] | active | conc=3
Architectural Leads | ARC-lead | ["head", "steward"] | active | conc=1
Architectural Leads | Sena | ["executor", "planner"] | active | conc=3
Career Pipeline | CAR-checker | ["researcher", "verifier"] | active | conc=3
Career Pipeline | CAR-lead | ["head", "steward"] | active | conc=1
Career Pipeline | Nila | ["executor", "planner"] | active | conc=3
Community LoO | LoO Checker | ["researcher", "verifier"] | active | conc=3
Community LoO | LoO Conversational | ["executor"] | active | conc=2
Community LoO | LoO Lead | ["head", "steward"] | active | conc=1
Community LoO | LoO Maker | ["executor", "planner"] | active | conc=3
Executive Office | Ava | ["executor", "head", "planner", "steward"] | active | conc=2
Executive Office | Uma | ["researcher"] | active | conc=3
Executive Office | Vik | ["verifier"] | active | conc=3
Freelance Agency | FRE-checker | ["researcher", "verifier"] | active | conc=3
Freelance Agency | FRE-lead | ["head", "steward"] | active | conc=1
Freelance Agency | Remy | ["executor", "planner"] | active | conc=3
Operations | Ops Checker | ["researcher", "verifier"] | active | conc=3
Operations | Ops Lead | ["head", "steward"] | active | conc=3
Operations | Ops Maker | ["executor", "planner"] | active | conc=3
Opportunity Recon | OPP-checker | ["researcher", "verifier"] | active | conc=3
Opportunity Recon | OPP-lead | ["head", "steward"] | active | conc=1
Opportunity Recon | OPP-maker | ["executor", "planner"] | active | conc=3
Oss Growth | Cato | ["researcher", "verifier"] | active | conc=3
Oss Growth | Iris | ["head", "steward"] | active | conc=1
Oss Growth | Nyx | ["executor", "planner"] | active | conc=3
Platform Ops | Ada | ["executor", "planner"] | active | conc=3
Platform Ops | Juno | ["executor", "planner"] | active | conc=3
Platform Ops | Rook | ["head", "steward"] | probation | conc=1
Platform Ops | Ves | ["researcher", "verifier"] | probation | conc=1
Tools | Cara | ["researcher", "verifier"] | active | conc=3
Tools | Milo | ["executor", "planner"] | active | conc=3
Tools | Oto | ["executor", "planner", "researcher", "verifier"] | active | conc=3
Tools | Tess | ["head", "steward"] | active | conc=1
Trading Ops | TRD-checker | ["researcher", "verifier"] | probation | conc=1
Trading Ops | TRD-lead | ["head", "steward"] | probation | conc=1
Trading Ops | TRD-maker | ["executor", "planner"] | probation | conc=1

## authority rows (max_grade by class)

- chair :: * :: 1 rows, max_grade=4
- emp:emp_01M4RAJZB7EPSJDH2HKE17F0JN :: * :: 1 rows, max_grade=2
- emp:emp_01M4RAJZB7EPSJDH2HKE17F0JN :: improvement :: 1 rows, max_grade=2
- emp:emp_01M4RAJZB7EPSJDH2HKE17F0JN :: skill-refinement :: 1 rows, max_grade=2
- emp:emp_01M5DYT6K005920WY8YWRPCK93 :: * :: 1 rows, max_grade=3
- emp:emp_01M5DYT6K005920WY8YWRPCK93 :: improvement :: 1 rows, max_grade=3
- emp:emp_01M5DYT6K005920WY8YWRPCK93 :: incident :: 1 rows, max_grade=3
- emp:emp_01M5DYT6K005920WY8YWRPCK93 :: repair :: 1 rows, max_grade=3
- emp:emp_01M5DYT6K005920WY8YWRPCK93 :: skill-refinement :: 1 rows, max_grade=3
- emp:emp_01M5DYT6K005920WY8YWRPCK93 :: social-publishing-fix :: 1 rows, max_grade=3
- emp:emp_01M5DYT6K005920WY8YWRPCK93 :: defect :: 1 rows, max_grade=2
- emp:emp_01M76P6W92AKXZ3PPDG1QV8CS1 :: * :: 1 rows, max_grade=2
- emp:emp_01M76P6W92AKXZ3PPDG1QV8CS1 :: improvement :: 1 rows, max_grade=2
- emp:emp_01M76P6W92AKXZ3PPDG1QV8CS1 :: skill-refinement :: 1 rows, max_grade=2
- emp:emp_01M76Z7AQ959B30E0K6RD5HQGJ :: * :: 1 rows, max_grade=2
- emp:emp_01M76Z7AQ959B30E0K6RD5HQGJ :: improvement :: 1 rows, max_grade=2
- emp:emp_01M76Z7AQ959B30E0K6RD5HQGJ :: routine-repair :: 1 rows, max_grade=2
- emp:emp_01M76Z7B08AESSPVZW0851EPCD :: * :: 1 rows, max_grade=2
- emp:emp_01M76Z7B08AESSPVZW0851EPCD :: improvement :: 1 rows, max_grade=2
- emp:emp_01M76Z7B08AESSPVZW0851EPCD :: skill-refinement :: 1 rows, max_grade=2
- emp:emp_01M76Z7BDPGS2R8PSNPVJDSJD0 :: improvement :: 1 rows, max_grade=3
- emp:emp_01M76Z7BDPGS2R8PSNPVJDSJD0 :: * :: 1 rows, max_grade=2
- emp:emp_01M76Z7BPJ1MGAJ3HNGKWNS2KQ :: * :: 1 rows, max_grade=2
- emp:emp_01M76Z7BPJ1MGAJ3HNGKWNS2KQ :: improvement :: 1 rows, max_grade=2
- emp:emp_01M76Z7BPJ1MGAJ3HNGKWNS2KQ :: skill-refinement :: 1 rows, max_grade=2
- emp:emp_01M779BRBFDFN867EJWSHC3NT7 :: * :: 1 rows, max_grade=2
- emp:emp_01M779BRBFDFN867EJWSHC3NT7 :: improvement :: 1 rows, max_grade=2
- emp:emp_01M779BRBFDFN867EJWSHC3NT7 :: skill-refinement :: 1 rows, max_grade=2
- emp:emp_01M79F2CZ39QVKGMF9HG9D3B92 :: * :: 1 rows, max_grade=2
- emp:emp_01M79F2CZ39QVKGMF9HG9D3B92 :: daily-quote-verification :: 1 rows, max_grade=2
- emp:emp_01M79F2CZ39QVKGMF9HG9D3B92 :: verify-social-publish :: 1 rows, max_grade=2
- emp:emp_01M79F2CZ39QVKGMF9HG9D3B92 :: improvement :: 1 rows, max_grade=1
- emp:emp_01M79F2CZ39QVKGMF9HG9D3B92 :: skill-refinement :: 1 rows, max_grade=1
- emp:emp_01M85S48GKZ4BKN39T9B8P0SHS :: * :: 1 rows, max_grade=2
- emp:emp_01M85S48GKZ4BKN39T9B8P0SHS :: defect :: 1 rows, max_grade=2
- emp:emp_01M85S48GKZ4BKN39T9B8P0SHS :: improvement :: 1 rows, max_grade=2
- emp:emp_01M85S48GKZ4BKN39T9B8P0SHS :: incident :: 1 rows, max_grade=2
- emp:emp_01M85S48GKZ4BKN39T9B8P0SHS :: repair :: 1 rows, max_grade=2
- emp:emp_01M9VCFK5TE0ZQ94MHGXN7QRYA :: drift-escalation :: 1 rows, max_grade=2
- emp:emp_01M9VCFK5TE0ZQ94MHGXN7QRYA :: refit-audit :: 1 rows, max_grade=2
- emp_01M5DYT6K005920WY8YWRPCK93 :: defect :: 1 rows, max_grade=3
- emp_01M5DYT6K005920WY8YWRPCK93 :: improvement :: 1 rows, max_grade=3
- emp_01M5DYT6K005920WY8YWRPCK93 :: incident :: 1 rows, max_grade=3
- emp_01M5DYT6K005920WY8YWRPCK93 :: repair :: 1 rows, max_grade=3
- emp_01M5DYT6K005920WY8YWRPCK93 :: skill-refinement :: 1 rows, max_grade=3
- emp_01M5DYT6K005920WY8YWRPCK93 :: social-publishing-fix :: 1 rows, max_grade=3

## enabled recurring (with task title)

- 0 11 * * * sch_01M6NG94DX production plan: Routine: daily-apply-digest
- 17 5 * * * sch_01M76WZDPJ production plan: Operation: Reddit job-lead scan
- 30 3 * * * sch_01M779SGZH production plan: Operation: credibility-funnel-triage
- 0 6 * * * sch_01M7DYGEVP production plan: Operation: capability integrity: daily gate
- 0 8 * * * sch_01M8A09JVF production plan: Operation: Daily read-only department record export (script lane, no 
- 0 7 * * * sch_01M8BVB8PB production plan: Operation: Keep the fleet in sync on a cron, not on a body
- 0 10 * * * sch_01M8D7J79E production plan: Operation: Digest dependency preflight (cron, daily 10:00)
- 30 12 * * * sch_01M99ST1DD production plan: Operation: estate-integrity-daily
- */5 * * * * sch_01M9BA6MEW production plan: Operation: Sweep heartbeat tick freshness every 5 minutes (recurring 
- 0 9 * * 1 sch_01M9M2BYSF production plan: Operation: Measure approval gate latency weekly
- 30 * * * * sch_01M9MF2C0Z production plan: Operation: Operation: Sweep the isolation.reach doctor check hourly a
- 0 * * * * sch_01M9PVYBZT production plan: Operation: Seat hourly failed-unit sweep for unit.failed
- 0 9 * * * sch_01M9Q5WQTJ production plan: Operation: Daily script-lane snapshot of opportunity-recon rejection_
- 0 9 * * 1 sch_01M9QNS76K production plan: Operation: Weekly timer liveness check for loo-events-notify
- 0 9 * * * sch_01M9RCX63N production plan: Operation: Recurring read-only audit for illegible script failures
- 15 9 * * 1 sch_01M9SPSBBM production plan: Operation: Weekly loo-events-notify refusal-ledger check
- 5 * * * * sch_01M9WBGD55 production plan: Operation: Hourly liveness check on sole failed-unit sweep
- 17 3 * * * sch_01M9VZMC8T testing plan: Seat daily SLO verifier as enabled production recurring operation (co
- 4,19,34,49 * * * * sch_01M9X80GJR testing plan: Operation: Trading Ops: ledger-sync (15m VPS read-only pull)
- 17 * * * * sch_01M9YAEY0T testing plan: Operation: Seat the hourly telegram.serve sweep at minute 17

# SECTION E-LAW

# FILE: research/audits/context-pack-2026-12-14-autonomy-rearchitecture/C-LAW.md (lines 1,33)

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

# SECTION F2-MINT

# FILE: research/audits/context-pack-2026-12-16-self-evolution-architecture/F2-MINT.txt (lines 1,116)

        # one lane's calibration, so it keeps the configured `pass_p` deliberately.
        c, bar = self.config["playbooks"], float(self.decider.cfg["pass_p"])
        out = []
        for name, dept_id in self.wconn.execute(
                "SELECT DISTINCT playbook, dept_id FROM tasks WHERE stage IS NULL AND playbook IS NOT NULL").fetchall():
            slug = self._dept_slug(dept_id)
            pb = playbooks.read(self.skills, slug, name) if slug else None
            if not pb:
                continue
            if self._efficiency_quarantined(slug, name):
                continue  # the upgrade guard reverted this artifact; refinement waits out the cooldown
            title = f"Refine playbook: {name}"
            last = self.wconn.execute("SELECT max(created_at) FROM tasks WHERE stage IS NULL AND title=?",
                                      (title,)).fetchone()[0] or ""
            if self._incident_open(title):
                continue
            ev = self.playbook_evidence(name, dept_id, pb["version"], last)
            why = []
            if ev["verify_fails"]:
                why.append(f"{len(ev['verify_fails'])} run(s) failed verification")
            if ev["disagreements"]:
                why.append(f"the rubric judge passed {len(ev['disagreements'])} run(s) a verifier failed: the rubric "
                           "misses what matters")
            weak = [x for x in ev["criteria"] if x["n"] >= int(c["min_judged"]) and x["mean"] < bar]
            if weak:
                why.append(f"{len(weak)} criterion(s) average below {bar}")
            if ev["runs"] >= int(c["refine_after"]):
                why.append(f"{ev['runs']} runs on v{pb['version']} to consolidate")
            if why:
                out.append(self._refinement(title, name, slug, pb, ev, why))
        for slug, task_class, n in self._unwritten_class_playbooks():
            out.append(self._refinement(f"Write playbook: {playbooks.for_class(task_class)}",
                                        playbooks.for_class(task_class), slug, None,
                                        {"task_class": task_class, "verified": n},
                                        [f"{n} verified results in class {task_class} and no playbook yet"]))
        return [o for o in out if o]

    def _unwritten_class_playbooks(self) -> list[tuple[str, str, int]]:
        out = []
        for dept_id, task_class, n in self.wconn.execute(
                "SELECT w.dept_id, w.task_class, count(DISTINCT w.id) FROM outputs o JOIN tasks s ON s.id=o.task_id "
                "JOIN tasks w ON w.id=s.parent_id WHERE o.kind='execute' AND o.verified=1 AND w.dept_id IS NOT NULL "
                "AND w.task_class IS NOT NULL AND w.task_class NOT IN ('objective','playbook-refinement','incident',"
                "'retro') AND w.playbook IS NULL GROUP BY w.dept_id, w.task_class HAVING count(DISTINCT w.id)>=?",
                (int(self.config["playbooks"]["class_after"]),)).fetchall():
            slug = self._dept_slug(dept_id)
            if not playbooks.read(self.skills, slug, playbooks.for_class(task_class)) and not self.wconn.execute(
                    "SELECT 1 FROM tasks WHERE stage IS NULL AND title=?",
                    (f"Write playbook: {playbooks.for_class(task_class)}",)).fetchone():
                out.append((slug, task_class, n))
        return out

    def _refinement(self, title: str, name: str, slug: str, pb: dict | None, ev: dict, why: list[str]) -> dict:
        if pb:
            crit = "\n".join(f"- {x['criterion']}: mean p={x['mean']:.2f} over {x['n']} ({x['passed']} passed)"
                             for x in ev["criteria"]) or "- (no judgments yet)"
            fails = "\n".join(f"- {f['work']}: {f['note'][:400]}" for f in ev["verify_fails"][:5]) or "- none"
            learned = "\n".join(f"- {x[:400]}" for x in ev["learned"][-12:]) or "- none recorded"
            vnotes = "\n".join(f"- {x[:600]}" for x in ev["verifier_notes"][-6:]) or "- none"
            gold = (f"{ev['gold']['work_id']}: {(ev['gold']['summary'] or '')[:600]}" if ev.get("gold") else "none yet")
            body = (f"The playbook `{name}` (v{pb['version']}) needs refining: {'; '.join(why)}.\n\n"
                    f"Runs on v{pb['version']}: {ev['runs']} ({ev['done']} done, {ev['failed']} failed).\n\n"
                    f"Rubric judgments per criterion:\n{crit}\n\nVerifier failures:\n{fails}\n\n"
                    f"What the runs learned and proposed (executors):\n{learned}\n\n"
                    f"What verifiers checked (their notes, passes included):\n{vnotes}\n\n"
                    f"Gold standard (the last verified result): {gold}\n\n"
                    f"Current protocol (`holon skill show {name} --dept {slug}`):\n\n{pb['protocol'][:3000]}\n\n"
                    f"Current rubric:\n" + "\n".join(f"- {c}" for c in pb["rubric"]))
        else:
            body = (f"Task class `{ev['task_class']}` has {ev['verified']} verified results in this department and no "
                    f"playbook. Distil one from them (their results and verifier notes: `holon task list --dept "
                    f"{slug}`): the objective, the protocol that worked, and a rubric of checkable criteria.")
        intent = (body + f"\n\nPlan the change as writes to `skill:{name}/SKILL.md` and `skill:{name}/rubric.md` "
                  "(a playbook skill: frontmatter `kind: playbook`, sections `## Objective`, `## Protocol`, "
                  "`## Lessons`; rubric lines start with `- `). Tie every change to the evidence. Sharpen criteria "
                  "that pass when they should not; retire ones that measure nothing; add what verifiers keep "
                  "catching. The kernel bumps the version when the change is verified, and later runs are judged "
                  "against it, so the next refinement can see whether this one helped.")
        w = self.work.add_work(title, intent[:20000], dept=slug, source="kernel", requested_by="kernel", priority=2,
                               task_class="playbook-refinement",
                               acceptance=f"skill:{name} is updated, `holon skill check --dept {slug}` is clean, and "
                                          "each change cites the evidence it answers")
        return {"refinement": w["id"], "playbook": name, "why": why}

    def _skill_refinements(self) -> list[dict]:
        """Each stage-brief skill in use gets refinement work when its evidence calls for it (OPEN-3).

        The sibling of `_playbook_refinements` for the skills every agent reads. A skill whose runs
        keep failing verification, or whose loaded runs were reworked past the configured bar, opens
        a `skill-refinement` task through the full pipeline; the change lands only once verified. A
        skill no run loaded has no evidence and is never guessed at.
        """
        c = self.config.get("skills", {})
        bar = int(c.get("refine_after_failures", 3))
        rework_bar = int(c.get("refine_after_rework", 2))
        out: list[dict] = []
        for name, dept in self.wconn.execute(
                "SELECT DISTINCT skill, dept FROM run_skills").fetchall():
            slug = self._dept_slug(dept) if dept else None
            if slug and self._efficiency_quarantined(slug, name):
                continue  # the upgrade guard reverted this artifact; refinement waits out the cooldown
            title = f"Refine skill: {name}"
            if self._incident_open(title):
                continue
            last = self.wconn.execute(
                "SELECT max(created_at) FROM tasks WHERE stage IS NULL AND title=?", (title,)).fetchone()[0] or ""
            ev = self.skill_evidence(name, dept, last)
            why = []
            if len(ev["verify_fails"]) >= bar:
                why.append(f"{len(ev['verify_fails'])} run(s) that loaded it failed verification")
            if len(ev["reworked"]) >= rework_bar:
                why.append(f"{len(ev['reworked'])} loaded run(s) were reworked")
            if not why:
                continue
            intent = (f"The skill `{name}` needs refining: {'; '.join(why)}.\n\n"
                      f"Runs that loaded it: {ev['runs']} ({ev['done']} succeeded, {ev['failed']} failed).\n\n"

# SECTION F3-AUTH

# FILE: research/audits/context-pack-2026-12-16-self-evolution-architecture/F3-AUTH.txt (lines 1,43)

    def authority_of(self, approver: str, task_class: str | None) -> int:
        rows = {r["task_class"]: r["max_grade"] for r in self.conn.execute(
            "SELECT task_class, max_grade FROM authority WHERE approver=? AND task_class IN (?, '*')",
            (approver, task_class or "*"))}
        if task_class and task_class in rows:
            return rows[task_class]
        return rows.get("*", -1)

    def set_authority(self, approver: str, task_class: str, max_grade: int, reason: str,
                      requested_by: str | None = None) -> None:
        """Write authority. The widening rule lives HERE, in the primitive, so every caller inherits it.

        A widening -- a ceiling moving UP -- needs the Chair, or a department whose autonomy policy
        declares `widen_approver = "auto"`. That rule used to live in `service.Kernel.set_authority`
        and this docstring said so: *"Callers decide whether a widening needed approval
        (service.Kernel)"*. It was a rule about a state change, enforced in a different function on
        a different class, so every sibling entry point that constructed an `Org` skipped it -- and
        one already did: `integrity/conformance.py` and `integrity/supervisor_conformance.py` called
        this with a G4 `*` wildcard and no Chair route at all. A grant of authority checked at the
        edge is a grant the next entry point forgets.

        `requested_by` defaults to this Org's own actor (a Kernel passes its caller's; a bare Org
        defaults to the Chair, which is why the conformance paths read as Chair writes). It is not
        optional in effect: omitting it does not widen what the caller may do, it only says who is
        asking, and a body that omits it inherits the same rule as one that names itself.

        THE PRIMITIVE REFUSES; IT DOES NOT PROPOSE. `Org` has no `work` to route through, so the
        sanctioned alternative -- a proposal for the approver the policy names -- stays in
        `Kernel.set_authority`, which has one. That is the division that survives audit: the rule
        that cannot be bypassed lives at the write, and the convenience that can be offered lives
        above it.
        """
        requested_by = requested_by or self.actor
        current = self.authority_of(approver, None if task_class == "*" else task_class)
        if max_grade > current and requested_by != CHAIR:
            dept = self.employee(approver[4:])["dept"] if approver.startswith("emp:") else None
            if self.policy(dept).get("widen_approver") != "auto":
                raise OrgError(
                    f"a widening needs the Chair: {approver} on {task_class} G{current} -> "
                    f"G{max_grade}, requested by {requested_by}. Use the Kernel's set_authority, "
                    f'which routes it as a proposal; or set the department\'s policy '
                    f'`widen_approver = "auto"`.')
        with write_txn(self.conn):

# SECTION F4-SWEEP

# FILE: research/audits/context-pack-2026-12-16-self-evolution-architecture/F4-SWEEP.txt (lines 1,60)

                out.append({"authority_expired": expired, "rerouted": len(moved)})
        # Policy-gated internal approvals (`[governance] internal_approve_*`): routine plans at
        # or under the grade ceiling inside the named classes are decided by the policy, with
        # `policy:internal_approve` as the recorded decider — the same escape
        # `operation_auto_approve` uses. Anything that would arm an operation, split a
        # decomposition, or carry an `apply` payload is held for a person: auto-approving those
        # would bypass the gate the payload exists to pass through.
        gov = self.config.get("governance") or {}
        max_grade = int(gov.get("internal_approve_max_grade", 0) or 0)
        classes = list(gov.get("internal_approve_classes") or [])
        # Hourly, like every other sweep in this function: `_efficiency_audit` itself runs
        # every tick, and an ungated decide loop would spend the whole ready queue in minutes.
        ia_due = not self._setting("internal_approve_ts") or self._setting(
            "internal_approve_ts") <= (now - timedelta(hours=1)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        if max_grade > 0 and classes and ia_due:
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('internal_approve_ts', ?)",
                                   (now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),))
            marks = ",".join("?" * len(classes))
            rows = self.wconn.execute(
                "SELECT id, grade, coalesce(task_class,'*') AS tc FROM tasks "
                "WHERE stage='approve' AND status='ready' AND grade<=? "
                f"AND coalesce(task_class,'*') IN ({marks}) ORDER BY grade, created_at",
                [max_grade, *classes]).fetchall()
            decided = 0
            for r in rows[:25]:  # bounded per cycle: the sweep cannot spend the queue in one pass
                try:
                    plan = self.work.plan_for_approval(r["id"])
                    body = (plan.get("output") or {}).get("body") or {}
                    if body.get("apply") or body.get("command") or body.get("cron") \
                            or body.get("kind") == "decompose":
                        continue
                    self.decide(r["id"], "approve",
                                f"auto-approved by [governance] internal_approve: "
                                f"G{r['grade']} {r['tc']} inside the pre-authorized classes",
                                decider="policy:internal_approve")
                    decided += 1
                except Exception:
                    continue  # a row that cannot be decided stays for its approver
            if decided:
                out.append({"internal_approve": decided, "scanned": len(rows)})
        # The unreflective-loop sensor (`[cadence] stagnation_every_h`): departments with
        # declared objectives whose recurring work keeps firing with zero verified progress
        # escalate — a synthesis task opens and a Tier-1 briefing row queues.
        s_every_h = float((self.config.get("cadence") or {}).get("stagnation_every_h", 24) or 0)
        if s_every_h > 0:
            last = self._setting("stagnation_ts")
            if not last or last <= (now - timedelta(hours=s_every_h)).strftime(
                    "%Y-%m-%dT%H:%M:%S.%fZ"):
                rep = efficiency.stagnation_scan(self, now=now)
                with write_txn(self.wconn):
                    self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('stagnation_ts', ?)",
                                       (now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),))
                if rep.get("stagnant") or rep.get("escalated"):
                    out.append({"stagnation": rep})
        return out

    def _efficiency_quarantined(self, slug: str, name: str) -> bool:
        """Whether the upgrade guard's cooldown still covers this artifact (refinement skips it)."""

# SECTION G1-DYNAMICS

# FILE: research/audits/context-pack-2026-12-16-self-evolution-architecture/G-DYNAMICS.txt (lines 1,25)

# forces, measured, not anecdotes (live DB, 2026-12-16 21:40+05:30 IST)

## Triage failure mode under load (the false-negative risk)
- withholding guardrail: doctor was 16-18 ERR with 25-293 open approvals; heal verdicts almost never flip any check — only isolation.reach and breaker.unreleasable are 'agent', the rest default to 'report'.
- starvation alarm: approval.starvation counts WORKS awaiting approval (i.e. in-flight backlog), not individual waiting humans. With >1400 ready chains and 'needs_input'
  converging to 1,480, the starvation signal reports an aggregate that never clears; chair cannot tell whether a pending item is novel, blocked, or redundant.

## The fan-out problem
- 36 employees, 13 departments, 2 departments headless (LifeOS, Pioneer), 1 CEO seat (Ava) owns BOTH the Executive Office and carries executor+head+planner+steward.
- There is NO chief-of-staff / deputy / auditor seat and no dept-scoped authority rows. authority rows are GLOBAL: emp_01M79F2CZ39QVKGMF9HG9D3B92 (Tess) has
  max_grade=1 on improvement/skill-refinement (explicit), but wildcard-rows of HODs grant 2 (chair wildcard grants 4). No dept scoping exists.
- All other depts are head + researcher + executor. No dept has a verifier-labelled head distinct from executor/planner/researcher/steward roles filled by one person.

## Closed loops already engineered but NOT closed
- balance.py (integrity/) reads delivery vs Telegram context for a week and writes report only. Never blocks, never escalates, nobody owns outcome.
- dreaming (capabilities/dream): file_fallback with review_dir ~/holon/data/dreaming/review/, auto_commit=False. Intended for self-consolidation; no consumer.
- reflection (capabilities/reflection): llm summarizer object, no automatic feed into prompts/skills.
- playbook refinements: PROCEED_THRESHOLD 30 accumulated approvals before a refinement is even PROPOSED. At 365/24h approve rate, that is <2h of approvals — yet zero refinements have landed and the Ava approval queue above shows them stalled at skill-refinement/skill drift classes.
- doctor + watch_probe know failures the tick produces. They report; nothing routes a failed check to a body that can act on it with authority.

## Telegram snapshot (owner-pasted 2026-12-16 ~19:09-21:15 IST, unedited)
- Pulse 4,834-4,836 open works | 1,511-1,512 questions | 181-182 incidents open | 0-1 merge-audits pending.
- 'Needs you' 8 -> 1 in ~2h. Ava-approval blockers on G3/G2 approvals, all improvement/skill-refinement/operation- script-lane classes.
- 2 new/recurring CRITICAL lines: OSS Growth 0 artifact-verified results (6 recurring firings + 2 outputs / 7d) and Career Pipeline 72% fail rate (168/234 runs / 7d).
- NEITHER has an authored remediation path in automation; both are verified failures from doctor-class checks that nobody is closing.

# SECTION F1-F01

# FILE: research/audits/context-pack-2026-12-16-self-evolution-architecture/F1-F01.txt (lines 1,80)

    def _claimable_for(self, employee_id: str, stage: str | None, backed: set) -> bool:
        """Does this body have a READY task in its stage that is not backing off?

        The wake is asking the body to wake up. If the only thing waiting for it is a task
        whose runs keep failing, the body wakes, finds the same broken thing, and spends its
        lease again — which is what the backoff exists to prevent. The query mirrors the
        claim's own conditions (stage, not the kernel's script lane) so the wake and the claim
        agree on what is claimable.
        """
        # `stage` IS ONE STAGE, A STRING -- not a list of stages. Iterating it yielded its
        # CHARACTERS, so the query asked for stages IN ('r','e','s','e','a','r','c','h') and
        # found none: the guard meant to stop pointless wakes stopped EVERY wake, and the
        # instance dispatched nothing at all while every other guard read green.
        #
        # Measured live 2026-11-12, twice in one change: first the alias was missing
        # (`t.lane` with no `t`), and then this. Both failures were SILENT -- the dispatch
        # died, the schedule stayed live, the clock kept ticking, and the only evidence was a
        # line in a log nobody reads. That is the finding this audit is about.
        stages = [stage] if stage else [s for s in (self.org.employee(employee_id).get("stages") or ()) if s]
        if not stages:
            return False
        # The table is ALIASED, because the query names `t.lane` and an unaliased `FROM tasks`
        # has no `t`. Measured 2026-11-12: this shipped without the alias, so every wake
        # dispatch died with `OperationalError: no such column: t.lane` — 244 times in the
        # dispatch log, and the symptom the operator saw was NOTHING: the clock still ticked,
        # the schedule still read as live, and the only evidence was a line in a log nobody
        # reads. The instance was silently dead for an hour with every guard green.
        # AND THE CONDITIONS THAT MAKE IT CLAIMABLE *BY THIS BODY*, WHICH THE DOCSTRING ABOVE
        # PROMISED AND THE QUERY DID NOT APPLY. It asked only "is there a ready task in this stage
        # that is not backing off" -- no department, no assignee, no live parent -- so on an estate
        # with 958 ready tasks in one department it answered True for a body whose own department
        # held nothing it could reach. `narrowed` then read True, the breaker arm never fired, and
        # the refusal said "no claimable work" for a body the breaker was holding.
        #
        # MEASURED 2026-11-24: 21 of 47 stalled wakes had unassigned ready work in their OWN
        # department and stage, and every one was refused "no claimable work"; the one traced by
        # hand (a probation executor with a ready `improvement` execute stage in her own department)
        # held that stage in `backed_off()`, so the true sentence was the breaker's. A reader that
        # answers a DIFFERENT question than the writer records is this ledger's most frequent
        # defect, and here it also suppressed the sentence that would have named the cause.
        _who = self.org.employee(employee_id)
        _dept = (_who or {}).get("dept_id")
        # `emp:<id>` is the ref the claim's own query binds for `t.approver` and `t.assignee`;
        # the employee row carries no `ref` column, so reading one there yielded None.
        _ref = f"emp:{employee_id}"
        _classes = (_who or {}).get("task_classes") or []
        rows = self.wconn.execute(
            "SELECT t.id, t.task_class FROM tasks t WHERE t.status='ready' AND t.stage IN ("
            + ",".join("?" * len(stages)) + ") "
            "AND NOT (t.lane='script' AND t.stage='execute') "
            "AND EXISTS (SELECT 1 FROM tasks w WHERE w.id=t.parent_id "
            "            AND w.status NOT IN ('done','failed','cancelled')) "
            "AND (t.assignee IS NULL OR t.assignee=?) "
            "AND (t.dept_id=? OR t.dept_id IS NULL OR t.stage='verify') "
            "AND (t.stage<>'approve' OR t.approver=?) "
            # AND NO CLASS GATE WHEN THE BODY DECLARES NONE, because the claim's own query omits
            # the clause in that case; `IN ()` is a syntax error and an empty `task_classes` means
            # "any class" rather than "no class".
            + ("AND (t.task_class IS NULL OR t.task_class IN ("
               + ",".join("?" * len(_classes)) + "))" if _classes else ""),
            [*stages, _ref, _dept, _ref, *_classes] if _classes else
            [*stages, _ref, _dept, _ref]).fetchall()
        return any(r[0] not in backed for r in rows)

    def backed_off(self) -> list[str]:
        """Stages whose runs keep failing wait before the next try: 10 min after reaching the incident
        threshold, doubling with every further failure, at most a day. Retrying a broken harness at
        every wake fixes nothing; the incident does."""
        n0 = int(self.config["healing"]["run_failures_for_incident"])
        out = []
        # THE CLASS-AWARE BREAKER REPLACES THIS LADDER; THE LADDER IS THE FALLBACK FOR AN UNARMED
        # BREAKER. The objective this serves (clause 3) says the breaker replaces the class-blind
        # time ladder, and the two have been running side by side: the ladder computes a set and the
        # breaker computes a set, and `backed_off()` unions them.
        #
        # MEASURED LIVE 2026-11-23: the ladder returned 150 subjects and **all 150 were already in
        # the breaker's `gated_task_ids`** -- it contributed nothing a reader could not get from the
        # breaker, while carrying its own rule (10 min doubling to a day, same base for every class,
        # blind to what kind of subject it is holding). So the union was not belt-and-braces; it was
        # one mechanism's answer with a second, blinder mechanism's answer mixed in, and the refusal

# SECTION G1-LENSES

# FILE: /home/ishanp/Documents/github/agentic-systems/holon/research/audits/context-pack-2026-11-19-agentic-experience/F-LENSES.md (lines 1,27)

# F-LENSES — instruments, each required to name one finding

Naming a lens earns nothing. Each must force a move.

**L1 — The generated-versus-hand test.** Find every artefact the kernel could generate
from a source but does not. For each, name the drift it has already allowed or would
allow. The schemas are generated and cannot drift; what else is in that class?

**L2 — The reverse-binding test.** Law 7 binds every term to a mechanism. Run it
backwards: name a mechanism with no term, or a check that runs and governs nothing.

**L3 — The one-writer audit.** For each database and each shared directory, count the
writers. A store with two writers and no lock is a lost update waiting for a timer.

**L4 — The seam-crossing test.** The kernel's own rule: an interface is done only when one
test crosses the seam with the other side's real artifact. Name an interface whose tests
stub the far side, and say what would break that the tests would not catch.

**L5 — The serialisation test.** One Chair key, one agent UID, one broker, one heartbeat.
For each, say what work queues behind it and whether the queue is load or design.

**L6 — The deletion test.** For each of the eleven laws, name what would break if it were
deleted. A law whose deletion breaks nothing is prose.

**L7 — The growth test.** The tree grew from one kernel module to 32 units. Name the
mechanism that would tell you a unit should be merged, split or deleted — or state that
none exists.
