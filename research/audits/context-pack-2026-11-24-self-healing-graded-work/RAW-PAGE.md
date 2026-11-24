# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

1. Single-Cause Hypothesis vs. Independent Faults
Finding 1.1 — The single-cause hypothesis (M1–M4 as four symptoms of one structural fault)
What the pack shows:
# SECTION E-AUDIT (# FILE: docs/design/2026-11-24-self-healing-and-graded-work-audit.md (lines 1,211)) claims in its provenance that the audit "found the queue was not eleven decisions but one structural fault with eleven symptoms," yet never names a single causal mechanism linking all four findings. In Section 6, it only links two of the four: "1. M2 (novelty counter) — tests first; it is the root of M4 and cheap."
# SECTION A-ASK (# FILE: research/audits/context-pack-2026-11-24-self-healing-graded-work/ASK.md (lines 1,25)) explicitly states that "the audit asserts it and does not prove it."
Separating the four findings by mechanism across # SECTION B-EVIDENCE (# FILE: research/audits/context-pack-2026-11-24-self-healing-graded-work/EVIDENCE.md (lines 1,54)), # SECTION D-LAW-BREAKER (# FILE: docs/BYLAWS.md (lines 124,239)), and # SECTION E-AUDIT shows multiple independent faults across distinct subsystems:
Fault 1 — Incident routing & role/staffing mismatch (load-bearing for M1's 27 executive repair stages): healing.incident_dept is set to executive (# SECTION E-AUDIT M1 [UNCONFIRMED] in config text), executive's roster is Ava [head, planner], Uma [researcher], Vik [verifier] (# SECTION B-EVIDENCE measure.sh, [LIVE]), none of the three holds steward (while 8 other heads do, [LIVE]), and ops is unstaffed (# SECTION E-AUDIT S6). Even this does not explain the 1 ready, unassigned repair stage in design-aesthetics (# SECTION B-EVIDENCE, [LIVE]), whose head holds steward.
Fault 2 — Novelty counter query defect (load-bearing for the M2-inflated subset of M4): grading.verified_in_class() counts outputs with kind='execute' AND verified=1, and improvement has 537 done tasks with 0 execute outputs (plan 331, research 206) while representing 319 of 390 stuck approvals (# SECTION B-EVIDENCE measure.sh, [LIVE]; # SECTION E-AUDIT M2).
Fault 3 — Grade-floor vs. authority-ceiling mismatch (load-bearing for M4 beyond M2): Highest authority any employee holds in authority is G1 (max = 1), yet 390 distinct parent works sit at G2 (283) and G3 (107) (# SECTION B-EVIDENCE measure.sh, [LIVE]). Per # SECTION D-LAW-BREAKER, [grading] defaults already include default_proposed = 2 (G2) (grade floors), and # SECTION E-AUDIT M4 states script-lane work independently floors at G2 while G3 work (107 rows) belongs to external/sensitive floors. Fixing M2 cannot move G3 rows, non-improvement rows (71 of 390), or any work subject to an independent G2 floor (default_proposed = 2 or script-lane floor).
Fault 4 — Unbound breaker recovery checks (load-bearing for M3): [breaker] class_checks.<failure_class> defaults to *(unset)* (# SECTION D-LAW-BREAKER), and 50 rows in automation_gates have check_id NULL (# SECTION B-EVIDENCE measure.sh, [LIVE]). Neither fixing M1, M2, nor M4 populates [breaker] class_checks or writes repair probes.
What the four share thematically (and which symptom it explains least well): The four faults (along with S1–S6 and the dossier 0/125 proved / keys_gc / tokens_per_run histories in # SECTION D-LAW-BREAKER) share an engineering pattern of open-loop kernel wiring: mechanisms rely on live preconditions (a department with steward, execute outputs, [checks.class] repair probes, G2/G3 approvers) that do not exist in the live instance, causing quiet fallbacks to manual intervention or stalled queues. However, if that shared pattern is framed as "accidental configuration/wiring gaps defaulting upward to manual work," it explains M2 least well because M2 is a hardcoded SQL predicate defect in grading.py:27, and it explains M4's G1/G3 authority boundaries least well because authority explicitly documents "the department head signs its own grade-1 work" (# SECTION E-AUDIT M4 [UNCONFIRMED]) and G3 is intentionally reserved for the Chair (# SECTION C-LAW-INTENT, # SECTION E-AUDIT M4).
What it does not show:
Any causal link showing that M1 causes M2/M3/M4, that M3 causes M1/M2/M4, or that M2 causes all of M4 (390 includes 107 G3 rows and 71 non-improvement rows).
Why design-aesthetics has 1 unassigned repair stage despite holding steward, and what proportion of the 283 G2 rows are attributable solely to M2 vs. default_proposed = 2 / script-lane G2 floors: not in evidence.
Verdict: NOT IN EVIDENCE (for the asserted single causal fault; refuted by mechanism separation above — these are four distinct faults with only partial coupling from M2 into M4).
2. Verification of M1–M4 Diagnoses and Quoted Evidence
Finding 2.1 — M1 diagnosis (healing.incident_dept = executive blocks self-healing repair)
What the pack shows:
executive has 3 staff: Ava [head, planner], Uma [researcher], Vik [verifier] (# SECTION B-EVIDENCE measure.sh, [LIVE]).
8 employees hold steward — every staffed department head except executive (# SECTION B-EVIDENCE measure.sh, [LIVE]).
28 repair stages are ready and unassigned: 27 in executive, 1 in design-aesthetics (# SECTION B-EVIDENCE measure.sh, [LIVE]).
ops is one of the 11 live departments (# SECTION E-AUDIT Section 0) and is unstaffed (# SECTION E-AUDIT S6).
What it does not show (and figures contradicting the conclusion):
152 open incidents & unbounded queue claim: # SECTION E-AUDIT M1 claims executive lacking steward is "behind the 152 open incidents" and warns "The incident count grows without bound and the self-healing loop becomes a queue nobody drains." That conclusion is contradicted by # SECTION B-EVIDENCE ([LIVE]): the loop closed 268 incidents on 2026-11-23 against 248 opened ("so it is keeping up on volume"), and has 3,328 incidents ever closed. Further, 152 open incidents is less than one day's throughput and far exceeds the 27 unassigned repair stages in executive — leaving ~125 open incidents unexplained by an unassigned repair stage. (Also note a minor pack discrepancy: # SECTION B-EVIDENCE [LIVE] lists 5 daily numbers 32 / 50 / 34 / 84 / 248 under the label "last 4 days".)
28 unstaffed stages ("all 28"): # SECTION E-AUDIT M1 claims executive lacking steward is "the mechanism behind all 28 unstaffed stages." That fails for the 1 unassigned repair stage in design-aesthetics, whose head already holds steward (8 — every department head except executive, # SECTION B-EVIDENCE).
grep -rn "'ops'" returning nothing: Absence of hardcoded 'ops' in service.py, autonomy.py, org.py, doctor.py, and holon/bylaws/*.toml (# SECTION E-AUDIT M1 [UNCONFIRMED]) does not prove a wiring bug — # SECTION C-LAW-INTENT states "Every department... is a copy of the same bylaws", and # SECTION D-LAW-BREAKER makes routing configurable via [healing] incident_dept.
Unverified code/config details: Actual holon.toml value of healing.incident_dept, service.py:6463, ROLE_STAGES, ops's charter text, and the role of platform-ops (another live department listed in # SECTION E-AUDIT Section 0): not in evidence.
Verdict: PARTLY SUPPORTED (executive lacks steward and accounts for 27 unassigned repair stages; M1's attribution of all 28 stages, all 152 open incidents, and an undraining queue is contradicted by live closure figures).
Finding 2.2 — M2 diagnosis (verified_in_class is structurally unable to return non-zero for script-lane classes)
What the pack shows:
improvement has 537 done tasks, 0 verified execute outputs, 0 execute outputs of any kind, and output kinds plan 331 + research 206 (# SECTION B-EVIDENCE measure.sh, [LIVE]). Notice 331 + 206 = 537 (100% of improvement tasks produced plan or research outputs).
improvement accounts for 319 of 390 stuck approvals (# SECTION B-EVIDENCE measure.sh, [LIVE]).
# SECTION D-LAW-BREAKER confirms [grading] uses novelty_min_verified = 3 as a grade floor.
What it does not show (current absence vs. structural impossibility):
Structural impossibility is NOT established by the quoted evidence. Showing 537 done tasks and 0 execute outputs of any kind for one class (improvement) establishes only an empirical current absence in improvement, not a structural impossibility across script-lane classes:
The pack does not quote the source code of grading.verified_in_class() (grading.py:27), Kernel.run_script, or stage/output generation to prove that script-lane work can never insert a row into outputs with kind='execute' AND verified=1.
Conflation of improvement with script-lane work: All 537 improvement outputs are plan (331) and research (206), which are non-script planning/research pipeline stages (# SECTION E-AUDIT Section 1). The pack quotes no count of runs (script-lane or otherwise) for improvement, and no output/run data for any other script-lane class.
Without script-run counts for improvement, the evidence does not even prove M2's proposed query (runs.status='succeeded') would return >0 for improvement: not in evidence.
Verdict: PARTLY SUPPORTED (current absence of execute outputs in improvement is supported; structural impossibility for script-lane classes and script-lane attribution for the 537 improvement tasks are not established).
Finding 2.3 — M3 diagnosis (50 gates can never re-arm because [breaker] class_checks is unset)
What the pack shows:
50 rows in automation_gates have no check_id (# SECTION B-EVIDENCE measure.sh, [LIVE]).
# SECTION D-LAW-BREAKER ([breaker] class_checks.<failure_class>) confirms the default is *(unset)*, that enter_probing refuses a row with a blank check_id, that a gate created by a run failure has none, and that without this setting "every operational gate could only be cleared by holon lifecycle release."
Failure-class totals in runs: permission 367, command_error 173, no_output 83, missing_dependency 23, tools_refused 11 (# SECTION B-EVIDENCE measure.sh, [LIVE]).
What it does not show (figures not supporting the conclusion drawn):
Run failure counts ≠ gate counts: The 367 / 173 / 83 / 23 / 11 figures come from the runs table (657 failed runs), not from the 50 rows in automation_gates. Using permission = 367 runs to claim permission is the dominant gating class among the 50 gates is unsupported (e.g., one noisy template could produce hundreds of failed runs and 1 gate). The distribution of the 50 gates by failure_class is not in evidence.
Mode mismatch (operational vs. agent / efficacy): # SECTION E-AUDIT M3 states the 50 gates cover operational, agent, and efficacy modes, whereas # SECTION D-LAW-BREAKER restricts class_checks to operational gates from run failures (permission, missing_dependency, invalid_configuration, tools_refused, command_error). How many of the 50 gates are agent or efficacy (and whether class_checks can even re-arm them) is not in evidence.
Class-list mismatch: # SECTION D-LAW-BREAKER lists invalid_configuration (not in runs), while # SECTION B-EVIDENCE lists no_output (83 runs, not in BYLAWS.md's gating list).
Live breaker_enabled state and the 5 existing [checks.class] entries: Not independently verified in # SECTION B-EVIDENCE (BYLAWS.md default for breaker_enabled is false).
Verdict: PARTLY SUPPORTED (the 50 check_id-less gates blocking enter_probing is supported; permission dominance among the 50 gates, gate breakdown by class/mode, and applicability to agent/efficacy gates are not in evidence).
Finding 2.4 — M4 diagnosis (390 approvals sit above every employee ceiling)
What the pack shows:
390 distinct parent works have approvals above employee ceilings (283 G2, 107 G3; 319 improvement), while highest employee authority in authority is G1 (max = 1) (# SECTION B-EVIDENCE measure.sh, [LIVE]).
There are 11 live departments (# SECTION E-AUDIT Section 0), 2 of which (ops, pioneer) have no staff (# SECTION E-AUDIT S6), leaving 9 staffed heads (8 holding steward + Ava in executive, # SECTION B-EVIDENCE) — all capped at G1 (max = 1).
What it does not show (unsupported / contradictory claims):
"Two floors stack... adds another G2": # SECTION E-AUDIT M4 claims "script-lane work floors at G2, and the novelty surcharge (M2) adds another G2." # SECTION D-LAW-BREAKER explicitly defines [grading] settings (novelty_min_verified = 3, default_proposed = 2) as grade floors, and M2 describes grading.py:201 as "raises the floor to G2". Two G2 floors do not add together (max(G2, G2) = G2), and if script-lane work independently floors at G2, M2 is not why script-lane work reaches G2.
Growth figure 339 → 387 → 390 in one day (# SECTION E-AUDIT M4, [UNCONFIRMED]): Has no anchor in # SECTION B-EVIDENCE. It also clashes with graph.approval_stale = 63 (# SECTION B-EVIDENCE, [LIVE]), which # SECTION E-AUDIT S3 defines as approvals waiting 6+ hours: if 339+ un-signable approvals already existed a day earlier, why only 63 are approval_stale is unexplained (not in evidence).
Unsupported proportionality and governance claims: How many of the 283 G2 rows are routine read-only/cron tasks (only 2 unanchored examples are quoted) vs. real G2 work, how many of the 319 improvement rows are G2 vs. G3, and why the CEO (head of executive, sitting between HOD and Chair in HOD → CEO → Chair) is also capped at G1 are not in evidence. Furthermore, the unanchored reason string "the department head signs its own grade-1 work" (# SECTION E-AUDIT M4 [UNCONFIRMED]) actually supports G1 ceilings, not widening to G2.
Verdict: PARTLY SUPPORTED (the 390 G2/G3 approvals vs. G1 ceiling is supported; the "two G2 floors stack" mechanism, unanchored 339 → 387 → 390 growth, and novelty attribution across the 283 G2 rows are not).
Disagreements with Corrections Already Made by the Author
Disagree with Q2 cost: "set five config keys" → "five probe scripts" (# SECTION E-AUDIT Section 0 [UNCONFIRMED]):
Why: "five probe scripts" assumes a 1-to-1 match with the 5 failure classes in runs (# SECTION B-EVIDENCE). Neither # SECTION B-EVIDENCE nor # SECTION E-AUDIT measures how many distinct failure classes or modes actually appear in the 50 rows of automation_gates, and # SECTION D-LAW-BREAKER lists a different 5-class set (invalid_configuration instead of no_output) restricted to operational mode.
Figure to use instead: Not in evidence (exact count = count of distinct gating failure_class values in automation_gates where mode supports class_checks, unknown until queried; between 1 and 5+ operational classes, plus separate handling for agent/efficacy gates).
Flagged discrepancy on graph.approval_stale: ×10 → ×63 (# SECTION B-EVIDENCE, [LIVE]):
Why: If # SECTION E-AUDIT M4's [UNCONFIRMED] 339 → 387 → 390 in one day is accurate and all 390 are ready approvals waiting on the Chair, then at least 339 approvals are >24h old (>6h), making 63 incompatible with 339+. Conversely, if 63 is the true count of active 6h+ approvals, then ~327 of the 390 approvals in # SECTION B-EVIDENCE are either <6h old (contradicting 339 yesterday) or not active/ready in doctor's approval_stale predicate (meaning M4's active Chair queue is much smaller than 390). Neither SQL query is in the pack, so 63 stands as [LIVE] doctor output, while M4's 339 → 387 → 390 is rejected as [UNCONFIRMED]/contradicted.
Note on open incidents: 304 → 152 (# SECTION B-EVIDENCE): No evidence disputes 152 as the live SQL count of open incident work nodes, so 152 stands for count — but using 152 as the volume of incidents blocked by M1 is rejected (only 27 executive repair stages are unassigned).
3. Sufficiency and Minimality of Proposed Fixes
Finding 3.1 — M1 fix (healing.incident_dept = ops, staff ops, re-home 152 incidents)
What the pack shows:
# SECTION B-EVIDENCE (measure.sh, [LIVE]): design-aesthetics already has a steward (its head is one of the 8), yet still has 1 repair stage ready and unassigned (28 total = 27 executive, 1 design-aesthetics).
# SECTION E-AUDIT S6 states ops declares a profile demanding lead + maker + checker, while # SECTION E-AUDIT M1 staffs ops only with lead (head+steward) and maker (planner+executor) — omitting checker (verifier).
# SECTION D-LAW-BREAKER:
[healing] incident_repeat_threshold = 3 opens repair "in the department it keeps happening in" — not solely in incident_dept.
[healing] incident_dept is "excluded from smoke-incident routing."
[cadence] evolution_intake_every_min "refuses while the department has a live repair/retro/incident work."
[cadence] probation_days = 14 (# SECTION D-LAW-BREAKER, # SECTION C-LAW-INTENT) puts new hires on probation.
[budget] results_cap_blocks = true historically left executive with "109 ready stages waiting" (2026-11-16).
# SECTION E-AUDIT Section 0 lists platform-ops as an existing staffed live department (holding steward per # SECTION B-EVIDENCE), never evaluated in M1.
ROLE_STAGES binds both retro and repair to steward (# SECTION E-AUDIT M1 [UNCONFIRMED]).
Does re-routing alone move the blockage rather than removing it?
Yes — both re-routing alone AND M1's proposed partial staffing risk moving or recreating blockages:
Re-routing to an unstaffed ops moves unassigned stages from executive to ops.
Even with M1's proposed staffing (lead + maker), omitting checker (verifier) required by ops's own S6 profile (lead + maker + checker) moves the stall from repair (steward) to verify (checker).
Re-homing all 152 open incidents (when ~125 aren't blocked on repair and executive closes 268/day) to a brand-new department with probationary staff, G1 authority (until M4), and potential budget/breaker blocks risks stalling the ~125 incidents that are currently draining, while blocking ops's evolution intake (BYLAWS.md).
executive still lacks steward (for its own retro stages and executive-originating incident_repeat_threshold repairs), and the 1 unassigned repair in design-aesthetics proves having a steward alone does not prevent repair stages from stalling.
What it does not show: Why design-aesthetics's repair stage is unassigned, what platform-ops does, and whether ops's charter requires verifier/researcher: not in evidence.
Verdict: PARTLY SUPPORTED (insufficient and non-minimal as written: adding steward to executive — or investigating platform-ops + diagnosing design-aesthetics before moving 152 incidents — is smaller and avoids creating an incomplete ops department).
Finding 3.2 — M2 fix (count runs.status='succeeded' joined on task_id for the class)
What the pack shows:
improvement has 537 done tasks with outputs plan (331) and research (206), and 0 execute outputs (# SECTION B-EVIDENCE measure.sh, [LIVE]).
# SECTION D-LAW-BREAKER ([budget] max_results_per_dept_per_day) notes: "A body that ran and REPORTED a failure did its job" — showing a run can succeed at the driver level without producing a verified or successful work outcome.
What it does not show:
Whether improvement's 537 tasks have any runs with lane='script' and status='succeeded' (if they are plan/research stages with 0 script runs, counting succeeded script runs leaves improvement at 0; if it counts non-script plan/research runs, unverified proposals satisfy a novelty gate meant for verified executions).
Whether runs.status='succeeded' guarantees verification/checks passed: not in evidence.
Verdict: NOT IN EVIDENCE (sufficiency cannot be confirmed without grading.py and runs breakdown by lane/status for improvement).
Finding 3.3 — M4 fix and order (fix M2 → re-grade → widen heads to G2, weekly digest for 107 G3)
What the pack shows:
# SECTION E-AUDIT M4 orders (1) Fix M2 → (2) Re-grade the 283 → (3) Widen all nine department heads to G2 → (4) Weekly digest for 107 G3.
# SECTION B-EVIDENCE (measure.sh, [LIVE]): max employee authority is G1, 9 staffed heads exist (including Ava, CEO / head of executive), and 390 approvals are at G2 (283) and G3 (107).
# SECTION C-LAW-INTENT: CEO approves company-level work (HOD → CEO → Chair), and Earned authority (Org.earned_authority_change) ties approval rights to verified results.
# SECTION D-LAW-BREAKER: [grading] sets default_proposed = 2 (G2) (grade floors), and # SECTION E-AUDIT M4 notes routine read-only/cron examples hitting G2 via script-lane floor.
Is the order right, or does widening first prevent honest evaluation?
The proposed order (M2 → re-grade → evaluate → widen) is RIGHT. Widening all heads to G2 first immediately absorbs all 283 G2 rows into head authority, making it impossible to measure how many rows dropped due to fixing M2 + re-grading versus how many genuinely needed G2 authority — and masking M2 if it remains broken or over-counts.
However, step (3) ("widen all nine heads to G2") is neither minimal nor proven sufficient:
Widening all 9 heads ignores Org.earned_authority_change, gives the CEO the same G2 ceiling as every HOD (failing to restore a distinct HOD → CEO → Chair tier), and leaves any newly staffed ops head unaddressed.
If routine read-only checks and default_proposed = 2 are inflating G2 (as M4's own examples suggest), calibrating default_proposed / script-lane G2 floors (or widening only the CEO to G2 first) is smaller and preserves department-level governance.
A weekly digest for the 107 G3 rows does not drain them (especially while holon-notion.service S1 is dead).
What it does not show: How many of the 283 G2 rows actually drop below G2 after fixing M2 alone, and why default_proposed = 2 is set as a floor: not in evidence.
Verdict: PARTLY SUPPORTED (M2 → re-grade → widen evaluation order is SUPPORTED; widening all 9 heads indiscriminately is not minimal and leaves HOD = CEO = G2).
Finding 3.4 — M3 fix (one probe script per gating failure class, permission first)
What the pack shows:
# SECTION D-LAW-BREAKER: Under current code ([breaker] class_checks.<failure_class>), enter_probing refuses a blank check_id and requires a [checks.class] entry that exists because the heartbeat runs it; "An unset class binds nothing and keeps the Chair's release as the path" (holon lifecycle release).
# SECTION D-LAW-BREAKER and # SECTION C-LAW-INTENT already show existing instruments:
holon lifecycle release (built-in manual release for existing stale/agent/efficacy gates, # SECTION D-LAW-BREAKER, # SECTION E-AUDIT M3).
[smoke] (holon smoke, [[smoke.dept.<slug>.checks]]) — "a command proving the infrastructure a department runs on works", already scoped per department and refreshed every 30 min (# SECTION C-LAW-INTENT, # SECTION D-LAW-BREAKER).
[checks] ([checks.dept.<slug>]) and incident guard (# SECTION E-AUDIT S2 incident.guard) — per-work/per-department checks.
[secrets.dept.<slug>] and holon doctor (S5 isolation.broker_stale, code.dirty, S1 Notion 404).
Is a probe script per failure class the right instrument, or is there something cheaper?
A global probe script per failure class is NOT the right instrument (and cheaper instruments already exist in the pack):
Wrong granularity: permission (367 failed runs), command_error (173), and missing_dependency (23) are generic failure labels across heterogeneous subjects and 11 departments (e.g., S1 Notion 404 vs. [secrets.dept.<slug>] key permissions vs. [isolation] grants). One global permission probe either tests one narrow check (falsely re-arming unrelated broken gates, violating R3) or checks everything (blocking repaired departments whenever another department breaks).
Wrong mode/class coverage: M3 covers operational, agent, and efficacy gates (# SECTION E-AUDIT M3), whereas [breaker] class_checks only covers operational run-failure classes (# SECTION D-LAW-BREAKER). It is unclear what a deterministic probe script could even check for no_output (83) or tools_refused (11).
Cheaper path already in the pack: Auditing the 50 rows in automation_gates by mode and failure_class first, clearing stale/agent/efficacy/already-fixed gates via holon lifecycle release (plus fixing S5 isolation.broker_stale + code.dirty and S1), and leveraging existing department-scoped [smoke] checks (already built to test department infrastructure!) is far cheaper and properly scoped than authoring 5 global failure-class scripts — though reusing [smoke] for enter_probing automatically would require wiring breaker.py to accept smoke/subject checks if it currently only reads [checks.class].
What it does not show: What the 5 existing [checks.class] entries do, which of the 50 gates are operational vs. agent/efficacy, and whether breaker.py can target [smoke] without code edits: not in evidence.
Verdict: PARTLY SUPPORTED (under current BYLAWS.md constraints, enter_probing needs runnable [checks.class] commands to auto-re-arm operational gates; however, 1 global probe per failure class is poorly scoped, doesn't cover agent/efficacy, and skips cheaper existing mechanisms like holon lifecycle release and department [smoke] checks).
4. What the Audit Missed (Including "Settled" / "Not a Gap" States)
Every item in # SECTION E-AUDIT Section 5 ("Explicitly NOT gaps (accepted states — do not reopen)") and several downgraded/unquestioned items mask real operational defects visible in the pack:
Finding 4.1 — audit.chain kept permanently red in doctor (Section 5.1) + doctor_every_min = 30 feedback loop
What the pack shows:
# SECTION E-AUDIT Section 5.1 states: "audit.chain stays red by design. Event 1815 was attested by the Chair (event 3584); doctor deliberately keeps it an error and says the rows after the break are accepted."
# SECTION D-LAW-BREAKER sets [healing] doctor_every_min = 30: "how often the heartbeat runs holon doctor; each failing check opens an incident (0 = never)."
# SECTION B-EVIDENCE ([LIVE]) shows daily incident openings jumped to 248 (32 / 50 / 34 / 84 / 248) and code.dirty + isolation.broker_stale are both errors right now.
What the audit missed:
Keeping audit.chain as a permanent doctor error blinds integrity monitoring: any new chain break after event 3584 leaves audit.chain in the exact same "red" state and goes undetected.
By BYLAWS.md, doctor_every_min = 30 (48 runs/day) opens an incident for "each failing check." Leaving audit.chain plus S5 (code.dirty, isolation.broker_stale) and other persistent checks permanently red in doctor can continuously generate automated incidents (note arithmetic hypothesis: 48 runs/day × ~5 persistent failing checks = 240/day vs. 248 opened) — which incident_repeat_threshold = 3 (# SECTION D-LAW-BREAKER) then escalates into repair work!
What it does not show: Whether doctor_every_min deduplicates existing open incidents or whether audit.chain actually spawned any of the 248 incidents: not in evidence.
Verdict: SUPPORTED (structural blind spot on future chain breaks is directly proven by Section 5.1; incident amplification via doctor_every_min = 30 is a direct mechanism interaction in # SECTION D-LAW-BREAKER whose exact live share is not in evidence).
Finding 4.2 — Full test suite 18 F / 8 E dismissed as "NOT a gap" (Section 5.2)
What the pack shows:
# SECTION E-AUDIT Section 5.2 declares "The full suite's 18 F / 8 E are pre-existing or ordering artifacts; every suspect passes in isolation or fails identically without this work's changes" as "NOT a gap — do not reopen."
# SECTION E-AUDIT Section 0 shows the author literally conflated test fixture tests/helpers.py (eng) with the live instance.
# SECTION E-AUDIT Section 7 requires "Every must-fix row closed with a guard test", and # SECTION D-LAW-BREAKER notes "the heartbeat imports the working tree."
What the audit missed:
Accepting 26 persistent failures/errors (18 F / 8 E) disables full-suite CI regression gating (new regressions hide inside the baseline noise) and accepts shared-state / ordering pollution in the test suite of a kernel where service.py is 7,318 lines (L1 [UNCONFIRMED]). It does not even separate how many of the 26 are ordering leaks vs. permanently broken tests.
What it does not show: Which 26 tests fail/error or whether the 18 F / 8 E figures were independently verified in # SECTION B-EVIDENCE: not in evidence.
Verdict: SUPPORTED (accepting 26 red full-suite tests as a non-gap objectively breaks regression gating on the pack's own statements).
Finding 4.3 — Deferring N-2 (observe/act UID split) while code.dirty + isolation.broker_stale are active errors (Section 5.4 & S5)
What the pack shows:
# SECTION E-AUDIT Section 5.4 defers N-2 (observe/act UID split) on the assurance that "isolation already reports secrets=0 and dead dispatches 0."
Yet # SECTION B-EVIDENCE ([LIVE]) reports code.dirty (6 uncommitted changes live on next tick) and isolation.broker_stale (broker running a different tree) are both errors right now, and # SECTION D-LAW-BREAKER shows [planner] enforce_read_only = true (post-hoc working-directory diff) and [isolation] agent_user = "" (off) by default.
Meanwhile # SECTION E-AUDIT Section 6 ("Recommended order") puts M1–M4 and S1–S4 ahead of S5 (in fact omitting S5 from the numbered 1–6 rollout!).
What the audit missed:
An active trust-boundary split-brain (isolation.broker_stale + 6 uncommitted files live on every 2-minute tick) invalidates the premise that isolation is clean right now, and deploying M1–M4 edits onto an uncommitted, broker-desynced tree risks running mismatched kernel/broker code immediately.
What it does not show: What the 6 uncommitted changes in code.dirty are, or whether isolation.agent_user is enabled on live: not in evidence.
Verdict: SUPPORTED ([LIVE] errors in # SECTION B-EVIDENCE directly contradict treating isolation/runtime posture as clean and lower priority than M1–M4).
Finding 4.4 — Unchecked high-churn incident & observability failures (incident.guard ×1,304, S1 12-day blind dashboard, L3 lint math, platform-ops, and dossier deadlock)
What the pack shows:
# SECTION B-EVIDENCE ([LIVE]): incident.guard = 1,304 against 3,328 incidents ever closed (~39% closed with no guard or waiver); schedule.missed = 75; holon-notion.service hit start-limit-hit with 10,340 restarts and has been dark ~12 days (NotionError 404).
# SECTION D-LAW-BREAKER: 0 of 125 automations proved (dossier_per_tick), 0 runs carrying cost (cost_per_run, making metrics.unpriced ×9 un-capped), and evolution_intake_every_min = 0.
# SECTION E-AUDIT Section 0 lists platform-ops alongside ops; L3 claims 190 lint warnings while listing 117 record.status + 64 scrub.home + 32 record.topic = 213 (unreconciled overlap/sum).
What the audit missed:
Why the self-healing OS is churning ~248 incidents/day and closing 39% without guards (S2 proposes bulk-waiving 1,304 without regression protection!), why 10,340 service restarts over 12 days on holon-notion.service were never healed or escalated by Holon itself, why platform-ops isn't handling ops incidents (instead of creating ops from scratch), and why executive lacks steward for its own retro stages.
What it does not show: Root causes of the 248/day incident surge, the 75 missed schedules, and platform-ops's charter/staffing: not in evidence.
Verdict: SUPPORTED (all figures directly measured [LIVE] in # SECTION B-EVIDENCE and # SECTION D-LAW-BREAKER).
5. Impact ÷ Risk Ranking, Cost, and Top Item Failure Mode
Missing Quantitative Inputs & Stated Assumptions
The pack omits exact numerical values needed for strict arithmetic on impact ÷ risk:
(Absent #1) How many of the 283 G2 approvals drop below G2 solely from fixing M2 (vs. remaining G2 due to script-lane floor / default_proposed = 2).
(Absent #2) Exact breakdown of the 50 automation_gates by mode (operational / agent / efficacy) and failure_class (so the yield of permission first is unknown).
(Absent #3) Probabilities of bad actions executing under G2 authority or false gate releases.
Stated ranking criteria (derived from pack counts):
Impact = volume of currently blocked live items unblocked + diagnostic leverage over downstream fixes (measured against 390 stuck approvals, 50 unreleasable gates, 27/28 unassigned repair stages).
Risk = blast radius across governance/org topology + irreversibility + operational disruption (under the load assumption: 1 operator, 2-min heartbeat, ~30 staff, 11 depts, # SECTION B-EVIDENCE), assuming S5 (code.dirty + isolation.broker_stale) is stabilized first before applying any code change.
Ranking of M1–M4 by (Impact ÷ Risk)
Rank 1 — M2 (Fix grading.verified_in_class()):
What the pack shows: Targets the query blocking/inflating 319 of 390 (81.8%) stuck approvals (improvement = 537 done tasks, 0 verified execute outputs, # SECTION B-EVIDENCE [LIVE]). Single localized code change in grading.py:27 (# SECTION E-AUDIT M2/Section 6), testable before deploy, and the mandatory prerequisite to evaluate M4 honestly without widening authority blindly.
Verdict: PARTLY SUPPORTED as highest (impact ÷ risk) — lowest blast radius / highest diagnostic leverage, though exact net queue reduction from M2 alone is not in evidence.
Rank 2 — M4 (Re-grade 283 G2s after M2, then adjust authority / digest 107 G3s):
What the pack shows: Addresses 283 of 390 (72.6%) stuck approvals (# SECTION B-EVIDENCE, [LIVE]) and graph.approval_stale ×63, ~5.7× the item count of M3's 50 gates. Risk is moderate-to-high governance dilution if all 9 heads (and CEO) are widened indiscriminately to G2 (bypassing Org.earned_authority_change), though still lower structural churn than reorganizing departments or writing 5 heuristic global probes.
Verdict: PARTLY SUPPORTED (high raw impact; risk depends on narrowing authority widening after honest M2 re-grading).
Rank 3 — M3 (Probe + [breaker] class_checks, permission first, for 50 gates):
What the pack shows: Targets 50 unreleasable gates (# SECTION B-EVIDENCE, [LIVE]). Impact of permission first is unquantified (not in evidence), existing holon lifecycle release already provides a manual fallback, and global failure-class probes carry false-re-arm risk across disparate subjects/modes.
Verdict: PARTLY SUPPORTED (lower volume than M4, higher implementation uncertainty and scope mismatch than M2).
Rank 4 — M1 (Re-route incident_dept = ops, staff ops, re-home 152 incidents):
What the pack shows: Lowest verified incremental throughput impact (27 unassigned executive repair stages out of 28, while the loop already closed 268 incidents on 2026-11-23 and 3,328 ever, # SECTION B-EVIDENCE [LIVE]), paired with highest operational risk: creating/staffing a new dept with 14-day probationary hires, omitting checker (S6), mass-migrating 152 incidents (disabling ops evolution intake and altering smoke routing), ignoring platform-ops, and still leaving executive without steward for retro and design-aesthetics with 1 stuck repair.
Verdict: SUPPORTED as lowest (impact ÷ risk) among M1–M4 as specified.
Top Item (M2): What It Costs and Its Failure Mode
What M2 costs (# SECTION B-EVIDENCE, # SECTION D-LAW-BREAKER, # SECTION E-AUDIT):
Direct implementation & precondition cost: A query edit in grading.py:27 + unit/guard test (# SECTION E-AUDIT M2/Section 6), plus the operational precondition of clearing S5 (code.dirty 6 uncommitted files + isolation.broker_stale, # SECTION B-EVIDENCE [LIVE]) because "the heartbeat imports the working tree" (# SECTION D-LAW-BREAKER).
Follow-on cost: M2 alone does not remove script-lane G2 floors or default_proposed = 2 (# SECTION D-LAW-BREAKER), so M4's re-grade and authority/floor calibration are still required to clear residual G2 approvals.
M2's Failure Modes (dual):
False-positive / premature graduation (safety failure): Counting runs.status='succeeded' broadly without verifying actual execution/checks lets plan/research runs or runs that "ran and REPORTED a failure" (# SECTION D-LAW-BREAKER [budget]) satisfy novelty_min_verified = 3 — silently dropping unproven task classes from G2 to G0/G1 before any real execution is verified.
False-negative / zero-relief failure (no-op): Conversely, if the fix filters strictly to script-lane runs and improvement's 537 done tasks (which have 331 plan + 206 research outputs, # SECTION B-EVIDENCE) actually have 0 script runs — or still hit a separate script-lane G2 floor / default_proposed = 2 — then M2 returns 0 (or keeps G2), draining little or none of the 319 improvement approvals.
Verdict on Top Item Analysis: PARTLY SUPPORTED (M2's low risk, precondition dependency on S5, and dual failure modes follow directly from # SECTION B-EVIDENCE and # SECTION D-LAW-BREAKER; exact net approval reduction from M2 alone is not in evidence).

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Audit of Holon System Findings

69,790  tokens

 User 3:17 AM

# Reviewer prompt — the self-healing loop, graded work, and gate re-arm

You are auditing a **single-user agentic OS** called Holon. The pack is the only thing you know
about it. Do not assume facts about it that the pack does not state.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** The pack was written by the
same agent that built the system under review. Where a claim is not supported by the artefacts
quoted, say so. Where you cannot settle a question from the pack, the correct answer is
**"not in evidence"** — not an inference.

Answer from the pack alone. Do not search the web; nothing here turns on outside facts.

## What you are reviewing

Four findings, each with a proposed fix, plus the corrections the author already made to their own
figures. The author's hypothesis is that **one structural cause produces all four symptoms**, and
that hypothesis is asserted rather than proven.

## Questions, in priority order

1. **Is the single-cause hypothesis right, or are these four independent faults?** If one cause,
name it and say which of the four it explains least well. If more than one, separate them and
say which fix is load-bearing for which symptom.
1. **For each of M1–M4, is the diagnosis correct on the evidence quoted?** Name any figure that
does not support the conclusion drawn from it. Pay attention to M2's claim that
verified_in_class is structurally unable to return non-zero for script-lane classes — the
evidence is 537 done tasks and 0 execute outputs of any kind; say whether that establishes
structural impossibility or only a current absence.
1. **Is each proposed fix sufficient, and is it the smallest one that holds?** In particular:

  - M1 re-routes incidents to ops and staffs it. Does anything in the pack suggest re-routing
alone moves the blockage rather than removing it?
  - M4's order is fix M2 → re-grade → widen heads to G2. Is that order right, or does widening
first prevent the re-grade from ever being evaluated honestly?
  - M3 proposes one probe per failure class, permission first. Is a probe script the right
instrument, or is there something cheaper the pack already shows?
1. **What did the audit miss?** Name the gap the four findings do not cover. Look especially at
what the pack reports as settled or not a gap — an accepted state is where a real defect
hides best.
1. **Which single change buys the most, and what does it cost?** Rank M1–M4 by
(impact ÷ risk) and say what the top item's failure mode is.

## Output contract

- One section per question, numbered as above.
- For every finding: **what the pack shows**, **what it does not show**, and a verdict of
SUPPORTED, PARTLY SUPPORTED, or NOT IN EVIDENCE.
- Quote the artefact or figure you relied on. A verdict without a citation is not usable.
- If you disagree with a correction the author already made, say so and give the figure you would
use instead.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-24-self-healing-graded-work

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: # SECTION <NAME> or # FILE: <path> (lines a,b). A finding that rests on a figure
must name its anchor and keep the figure's evidence class ([LIVE], [CERT], [IN-SAMPLE],
[PRIOR], [UNCONFIRMED]). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.

# SECTION A-ASK

# FILE: research/audits/context-pack-2026-11-24-self-healing-graded-work/ASK.md (lines 1,25)

# ASK — the open decision

The subject is a single-user agentic OS (Holon) whose self-healing loop, grading, and breaker
mechanisms were audited on 2026-11-24. Four findings are proposed as must-fix. The operator has
settled the direction of each; what is open is whether the **diagnosis** is right and whether the
**prescribed fix** is the smallest one that holds.

The four:

1. **M1 — the self-healing loop routes to a department that cannot repair.** healing.incident_dept
is executive; ops (chartered "keep machines and services running") is referenced by no
mechanism. executive has three staff, none holding steward, and steward is what performs
repair. Proposed: re-route to ops and staff it.
1. **M2 — the novelty counter measures a signal script-lane work cannot produce.**
verified_in_class counts kind='execute' AND verified=1; script-lane work has no execute
stage. Proposed: count succeeded scr

**NOTE: the markdown read above is TRUNCATED** (it returned 4971 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.