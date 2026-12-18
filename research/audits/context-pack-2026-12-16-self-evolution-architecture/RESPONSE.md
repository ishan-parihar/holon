Q1. Ranked by actual closed-loop efficacy (self-evolving vs. failing safe):
Approvals curation (internal_approve, # SECTION F4-SWEEP F4-SWEEP.txt:8-40): Highest closed-loop throughput (291–309 self-decided/24h [UNCONFIRMED], # SECTION B-DELTA B-DELTA.md:40-41; 145/24h prior [PRIOR], # SECTION E-LAW C-LAW.md:33), holding ready approvals at 37–39. However, it clears only payload-free G<=2 paperwork; rows[:25] pre-slicing starves newer rows (F4-SWEEP.txt:25-30, C-LAW.md:27), and G3/command/gate fixes stall on Ava (B-DELTA.md:44-45,51).
Skill refinement (_skill_refinements, # SECTION F2-MINT F2-MINT.txt:70-116): Reads run_skills (:79-80) and enters internal_approve_classes (C-LAW.md:27; 107/24h policy-decided [PRIOR]), but 0 refinements have landed (# SECTION G1-DYNAMICS G-DYNAMICS.txt:18 [LIVE]): G3 command/gate refinements pile in Ava's Needs-you (8) queue (B-DELTA.md:44-45).
Playbook learning (_playbook_refinements, F2-MINT.txt:1-69): Has outputs.verified checks (:30-31), version bumps (:62), and _efficiency_quarantined (:9), yet 0 refinements landed (G-DYNAMICS.txt:18 [LIVE], despite PROCEED_THRESHOLD 30 <2h at 365/24h [LIVE]). Excluded from internal_approve_classes (C-LAW.md:27); OSS Growth stays at 0 artifact-verified results (B-DELTA.md:42 [UNCONFIRMED]).
Executor triage (mint admission, heal verdicts, backed_off, B-DELTA.md:14-26, # SECTION F1-F01 F1-F01.txt:63-79): Fail-safe only, zero healing. _mint_suppressed cut hourly mints ~98% (112/110 -> 4/2, 2,925 suppressed [LIVE], B-DELTA.md:24-25), but only 2 checks carry 'agent' verdicts (G-DYNAMICS.txt:4); doctor_err=16–18, 163–268 incidents, 187–208 unowned>24h (B-DELTA.md:30 [LIVE]), and 168/234 (72%) Career fails (B-DELTA.md:43 [UNCONFIRMED]) persist.
Executor/steward seats (# SECTION F5-ROSTER F5-ROSTER.txt:19-56): 0/4 carriers pipeline-closed (F-01 open, B4 executor never wrote, item6 Chair-bypassed, B-DELTA.md:27-29 [LIVE]), ~5,397 ready backlog (B-DELTA.md:31 [LIVE]), stalled by F-01/F-02 (C-LAW.md:28-29), headless/probation seats, and Ava's 4-role collapse (F5-ROSTER.txt:31). Move: bind 'report' checks to actuators or retire them.
Q2. The missing layer is an Outcome-Bound Defect-to-Amendment State Machine connecting recurring execution (schedules) and checks (doctor, stagnation_scan, balance.py) to department-owned remediation and adoption/retirement. Today, outputs.verified=1 proves a stage completed (F2-MINT.txt:30-31), while defects emit unowned 'report' lines (G-DYNAMICS.txt:4,15) or synthesis tasks (F4-SWEEP.txt:48-54) that govern neither schedules nor skills. Move: enforce one writer per store and require every evaluation to bind an owner and terminal verdict.
Minimum Object Set:
DefectSignal (defect_signals table or outputs.kind='defect-signal')
Fields: id, subject_ref, dept_id, owner_seat, evidence_hash, window_stats (runs, verified_artifacts), status.
Writer (1): kernel sweep (_incidents, stagnation_scan, doctor). Readers: Dept Observer, Dept Head, Exec Auditor. Read-only signal: exports/reports never amend (ruling b).
DefectTriage (tasks task_class='defect-triage', dept_id NOT NULL)
Writer: Dept Observer (research/plan, ruling a: scoped to dept_id; headless depts like LifeOS/Pioneer, F5-ROSTER.txt:10,14, freeze schedules and page Chair per C-LAW.md:17). Readers: Dept Head, Executor.
AmendmentProposal (tasks task_class in {'skill-refinement','playbook-refinement','schedule-fix','schedule-retire'}, parent_id)
Writers: Dept Planner plans; Dept Head (G2) or CEO/Chair (G3, C-LAW.md:9) decides approve. Readers: Executor, Verifier (holon skill check, F2-MINT.txt:67).
OutcomeVerdict (schedules columns health_state, owner_seat, probation_runs, outcome_contract + evolution_ledger)
Writer: Verifier / _efficiency_quarantined (F4-SWEEP.txt:57-58). Bindings (ruling c):
WATCH: assigns owner_seat + 24h SLA; stays enabled.
ADOPT_TRIAL: bumps version (F2-MINT.txt:62); requires >=1 verified_artifact in N runs or auto-reverts.
RETIRE: 0 verified artifacts over 7d or >24h unowned -> Schedules.set_enabled(False) (B-DELTA.md:19) + schedule-retire.
Q3. The Telegram snapshot (B-DELTA.md:38-52, [UNCONFIRMED] per :8-9) proves alerts surface while the execution loop stays blind:
(a) Signal the kernel ALREADY KNOWS and IGNORES:
Career Pipeline 72% fail (168/234, :43) & 'approved script' >24h (:50): Kernel already tracks run failures (_incidents, C-LAW.md:26), skill_evidence (F2-MINT.txt:89-93), and doctor_err=16–18 (B-DELTA.md:30 [LIVE]). Ignored because heal verdicts default to 'report' (G-DYNAMICS.txt:4), _mint_suppressed hides repeat alerts (2,925 suppressed [LIVE], B-DELTA.md:24), backed_off() only sleeps (F1-F01.txt:64-66), and F-01/F-02 block active Career seats (F5-ROSTER.txt:24-26, C-LAW.md:28-29).
OSS Growth zero verified progress (:42): efficiency.stagnation_scan already detects recurring zero-verified-progress loops (F4-SWEEP.txt:41-54) via outputs.verified (F2-MINT.txt:30-31), yet only queues synthesis/briefing rows without halting Iris/Nyx/Cato's schedule (F5-ROSTER.txt:43-45).
(b) Signal that EXISTS NOWHERE:
Outcome-linked artifact yield: outputs.verified=1 (F2-MINT.txt:31) verifies stage completion, not domain deliverables (6 firings -> 2 outputs -> 0 artifacts). Telegram's 7d rollups are not recomputable from DB (B-DELTA.md:8-9).
Seat/HOD liveness & wake drops: F5-ROSTER.txt:21-56 tracks status and conc, not whether HODs wake (B-DELTA.md:58-59) or why 4/6 OSS firings yielded no output.
(c) Approval-authority bottleneck (F5-ROSTER.txt, # SECTION F3-AUTH F3-AUTH.txt, F4-SWEEP.txt):
Ava G3 monopoly + self-approval trap: Ava (emp_01M5DYT6K005920WY8YWRPCK93) is the sole G3 employee (F5-ROSTER.txt:64-70,100-105; HODs cap at G2, Tess shadowed to G1, :89-93) AND holds ["executor","head","planner","steward"] at conc=2 (:31). Any G3 or apply/command/cron fix skips internal_approve (F4-SWEEP.txt:28-30), queues on Ava, and—when raised by Ava's graph—hits work.py decide self-approval refusal (C-LAW.md:10, exact work.py line not in evidence), paging Chair (Needs-you 8->1, B-DELTA.md:44-45,51,55).
Global authority (F3-AUTH.txt:2-4) lacks dept_id, blocking dept-scoped G3, while internal_approve rows[:25] pre-slicing (F4-SWEEP.txt:25-30, C-LAW.md:27) starves newer G<=2 fixes.
Q4. To make "healthy and evolving" DB-verifiable rather than asserted from doctor or stale slo-latest.json (B-DELTA.md:33-34):
Minimal Seat-Set:
Split Ava (F5-ROSTER.txt:31): drop executor, planner (head, steward only) to stop CEO authoring her own G3 queue (C-LAW.md:10, B-DELTA.md:55).
1 Exec auditor seat (distinct from Uma/Vik): owns cross-dept SLO truth, headless suspension (LifeOS/Pioneer, F5-ROSTER.txt:10,14), and probation enforcement (:48-49,54-56).
1 Dept observer role per headed dept (distinct from executor/planner/steward, B-DELTA.md:76-77): owns DefectSignal/DefectTriage per dept_id.
Hold new approval lanes (B-DELTA.md:82-83): census open ready/approvals by class/age/owner first.
Tables / Edges / CLI:
authority (F3-AUTH.txt:2-4): add dept_id TEXT (NULL for Chair/CEO only) to enable future dept-scoped G3.
schedules: add tier (production|testing enforced in Schedules._roster_guard, B-DELTA.md:19, closing the 3 enabled testing rows in F5-ROSTER.txt:126-128), owner_seat, health_state, outcome_contract.
slo_snapshots + evolution_ledger (1 writer: sch_01M9VZMC8T): store doctor_err, unowned_gt_24h, tick_p95_s, ready_census, verified_artifacts_7d, and amendments (adopted/reverted/retired); generate slo-latest.json/Telegram pulse from DB.
Edge fixes: match _claimable_for emp:<id> to work.py claim (F-01, F1-F01.txt:45,53-55, C-LAW.md:28), scope breaker (root_id, stage) (F-02, C-LAW.md:29), filter payloads before [:25] (F4-SWEEP.txt:25-30).
CLI: holon fleet health --db, holon work census, holon schedule retire; purge stale holon work list --dept (C-LAW.md:33).
Must NOT change: Tick loop; Law 7 (# SECTION G1-LENSES F-LENSES.md:10: every term binds a mechanism; verbatim C-LAW #10 and full #7 text: not in evidence in C-LAW.md:1-33); under C-LAW.md, preserve four-tier authority + no self-approval (:9-10), kernel code via pipeline (:15), no Hermes cron (:21), enabled ⊆ production <=20 (:19), intake freeze >=100 (:18).
Q5. Most sensing and refinement machinery already exists—wiring replaces ~80% of new code:
efficiency.stagnation_scan (# SECTION F4-SWEEP F4-SWEEP.txt:41-54): Already detects zero-verified-progress recurring departments every 24h, but only opens unowned synthesis tasks/briefings. Wire it to emit DefectSignal bound to a Dept Observer owner_seat and Schedules.set_enabled(False) auto-retirement instead of building a new stagnation detector.
_playbook_refinements, _skill_refinements, _efficiency_quarantined (# SECTION F2-MINT F2-MINT.txt:1-116, F4-SWEEP.txt:57-58): Already compute playbook_evidence/skill_evidence, bump versions (F2-MINT.txt:62), and revert/quarantine regressions. Wire instead of building a second refinement loop: add payload-free G<=2 playbook-refinement to internal_approve_classes (C-LAW.md:27), fix rows[:25] pre-slicing (F4-SWEEP.txt:25-30), tune PROCEED_THRESHOLD 30 (G-DYNAMICS.txt:18), and remove Ava's planner role (F5-ROSTER.txt:31).
balance.py (G-DYNAMICS.txt:15), doctor, watch_probe (:4,19): Already detect drift and 16–18 ERR (B-DELTA.md:30 [LIVE]), but default to unowned 'report' verdicts. Wire check categories to owning dept_id + 'agent'/defect-triage tasks instead of a new observability daemon.
sch_01M9VZMC8T SLO verifier (F5-ROSTER.txt:126, B-DELTA.md:33-34): Already scheduled; wire it to write slo_snapshots in SQLite (and generate slo-latest.json/Telegram pulse from DB) rather than keeping ungenerated JSON sidecars.
dreaming (~/holon/data/dreaming/review/, auto_commit=False, G-DYNAMICS.txt:16) & reflection (:17): Already generate candidates; wire read-only into Dept Observer DefectTriage (exports never amend directly).
Schedules._roster_guard (B-DELTA.md:19) & backed_off() (F1-F01.txt:63-79): Extend _roster_guard to enforce enabled ⊆ production (C-LAW.md:19); delete the class-blind time ladder in backed_off() (150/150 shadowed by gated_task_ids, F1-F01.txt:74-75).
content_copy
10:44 PM
·
3m27.2s