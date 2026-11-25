# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Whole-Architecture Verdict & Ranked Findings
The kernel is currently stalled at the drain and governance boundaries, not by circuit-breaker mislabeling: 864 tasks sit ready while only 1 is claimed, and 370 of those 864 ready tasks (42.8%) are approve stages—211 (57.0%) routed to chair and 159 (43.0%) sitting silently on 7 un-notified employees (# FILE: src/MEASURED.txt (lines 4-6) [LIVE]). Meanwhile, 13 of 33 employees (39.4%: 12 probation, 1 paused) are barred from claiming work while still eligible to hold authority ceilings and approvals (# FILE: src/MEASURED.txt (line 9) [LIVE], # FILE: src/spawn-cap.py (lines 1,69) :4564-4577, # FILE: src/approver-chain.py (lines 1,41) :723-726).
Global Priority Ranking (Impact on Org Throughput, Governance, and Integrity)
Rank 1 (Throughput + Governance): approve queue starvation—no criticality key, no parent_id walk, no dept_id authority scope, no employee notification, no escalation SLA (211 on chair, 159 on un-notified employees) — CONFIRMED (routing gaps) / PLAUSIBLE (notification/stale-warning omission).
Rank 2 (Throughput): Queue drain is periodic 1-task-per-wake (foreground-gated) rather than ready-queue-driven, compounded by 27 schedules pointing at non-active (probation/paused) employees (494 non-approve ready tasks vs 1 claimed) — CONFIRMED (1-task signature, foreground gate, non-active wake skips) / REFUTED on the claim that claim blocks non-recurring tasks / PLAUSIBLE (ORDER BY ... LIMIT 1 tail & wake coverage).
Rank 3 (Split-Brain Org State): probation employees (12/33) are refused stage claims in _tick_locked yet counted as eligible approvers in resolve_approver and max_employee_grade — CONFIRMED.
Rank 4 (Liveness & Lost Work): _tick_locked writes .clock/last_tick last after sweeps/probes/spawns, take_due advances next_run_at before loop completion, and script_spawn_cap continues past due scripts and fails open to 0 on parse error — CONFIRMED (stamp order, take_due comment/cap conflict, fail-open return 0) / PLAUSIBLE (90s unit kill & 30s dossier subprocess timeout).
Rank 5 (Integrity Blind Spot — Q3): binding_resolves trusts instance [checks.class] declarations without verifying a runnable script in DIST, checks test files only via .is_file(), and ref.guard verifies test function names in text without checking runnability or [checks.class] falsifiers — CONFIRMED (binding_resolves, ref.guard head) / PLAUSIBLE (REGRESSION.md loop tail & pack_ad body).
Rank 6 (Observability Noise): _gated_modes only probes _stage or "execute" and "execute" (missing e.g. "verify" gates on :-prefixed keys); backed_off()/_refusal_sentence overlap — CONFIRMED (_gated_modes stage probe) / PLAUSIBLE (backed_off() tail, subject_keys_for, _refusal_sentence tail).
Rank 7–11 (Consolidation — Q2): Consolidate 4 refusal helpers (Rank 7, CONFIRMED/PLAUSIBLE), consolidate 15x outputs join (Rank 8, PLAUSIBLE), remove unread Claimant.is_head/is_ceo (Rank 9, PLAUSIBLE for service.py; query cost CONFIRMED in approver-chain.py), share one SQL max_employee_grade (Rank 10, CONFIRMED in dispatch-claim.py; twin PLAUSIBLE), prune .audit-tmp/ and verified-unused tools/ while keeping tools/invariants/*.sh (Rank 11, CONFIRMED hazard / PLAUSIBLE counts).
Q1 — Bottlenecks, Fragmentation, Integration Gaps
Finding Q1.1 (Rank 2 overall): Synchronous 1-task-per-wake polling + non-active wake skips starve non-approve work (494 ready non-approve tasks, 1 claimed)
Status: PARTIALLY REFUTED / CONFIRMED / PLAUSIBLE
REFUTED on # FILE: ASK.md (lines 17-19)'s assertion that "779 with no recurring parent, so no clock will ever fire for them": claim in # FILE: src/dispatch-claim.py (lines 1,87) (source lines 534-568) has no filter on recurring parents—any employee wake schedule can pull any ready task in the employee's stages/department pool.
CONFIRMED that claim handles only one task per call, employee wakes inside _tick_locked are gated by if foreground:, and non-active (probation/paused) wakes are refused.
PLAUSIBLE that the trailing SQL uses ORDER BY t.priority, t.created_at, t.rowid LIMIT 1 (cut off after line 572) and how often foreground=True ticks run.
Files, lines & quotes:
# FILE: src/dispatch-claim.py (lines 1,87) (523, 534, 552-555, 562-563):
def claim(...) -> tuple[dict, dict] | None:
q = f"SELECT t.* FROM tasks t WHERE t.status='ready' AND t.stage IN ({','.join('?' * len(stages))})"
pool = ("t.assignee IS NULL AND (t.dept_id=? OR (t.dept_id IS NULL AND ?) OR (t.stage='verify' AND ?))")
# FILE: src/spawn-cap.py (lines 1,69) (4558, 4569-4577):
if foreground: ... _emp = self.wconn.execute("SELECT status FROM employees WHERE id=?", (s["employee_id"],)).fetchone()
if _emp is not None and _emp["status"] != "active": ... self.record_dispatch(_did, "refused", f"{_emp['status']}: this employee cannot claim work...")
Measured cost: 864 ready tasks (494 non-approve, 779 without recurring parent), 788 open, and 1 claimed (# FILE: src/MEASURED.txt (lines 4,6,7) [LIVE]). 13/33 employees (12 probation, 1 paused, # FILE: src/MEASURED.txt (line 9) [LIVE]) cannot claim, causing 27 enabled wake schedules (# FILE: src/spawn-cap.py :4564 [PRIOR]) to emit continuous refusals instead of draining work.
Smallest fix:
Trigger an async/non-blocking worker dispatch (or while claim(...) up to an employee concurrency cap max_running) when a stage transitions to ready (Work._set, # FILE: LAW.md (line 7)), decoupled from _tick_locked.
Resolve the probation split-brain (either settle probation reviews or allow probation employees to claim routine non-critical pool tasks under HOD review) and disable schedules for paused/retired employees. (Tests first per # FILE: LAW.md (line 12).)
Finding Q1.2 (Rank 3 overall): probation employees are barred from claiming work yet eligible to approve plans
Status: CONFIRMED
Files, lines & quotes:
# FILE: src/spawn-cap.py (lines 1,69) (4569-4571): if _emp is not None and _emp["status"] != "active": (skips wake as refused; comment :4560 notes claim raises TransitionError for anyone not active).
# FILE: src/approver-chain.py (lines 1,41) (723, 726): if hod and hod["status"] in ("active", "probation"): and if ceo and ceo["status"] in ("active", "probation")
# FILE: src/dispatch-claim.py (lines 1,87) (338): "AND e.status IN ('active','probation')"
Measured cost: 12 of 33 employees (36.4%, # FILE: src/MEASURED.txt (line 9) [LIVE]) cannot execute tasks, yet resolve_approver can assign them approve stages (and max_employee_grade counts their ceilings as reachable!). Any probation HOD with an assigned approve task (potentially part of the 159 employee-assigned ready approvals, # FILE: src/MEASURED.txt (line 5) [LIVE]) receives work without being able to run normal wakes.
Smallest fix: Align status semantics in vocab.py (# FILE: LAW.md (line 8)): exclude probation from resolve_approver and max_employee_grade (status = 'active' only), OR allow probation employees to claim routine non-critical stages while barring probation from approve. Do not leave execution stricter than governance sign-off.
Finding Q1.3 (Rank 4 overall): Liveness stamped last; take_due advances before execution; script_spawn_cap drops due schedules and fails open to 0
Status: CONFIRMED (stamp order, take_due transaction comment vs continue, fail-open return 0, docstring/key mismatch) / PLAUSIBLE (90s systemd kill, 30s dossier subprocess duration, actual heartbeat.stale count).
Files, lines & quotes:
# FILE: src/tick-liveness.py (lines 1,42) (4394-4416, 4665-4676): runs _salvage(), automations.reconcile_if_due(self), dossier sweep, and schedule spawns (self._spawn(...)) before:
(clock_dir / "last_tick").write_text(str(int(datetime.now(timezone.utc).timestamp())))
# FILE: src/spawn-cap.py (lines 1,69) (4540-4548):
# ... take_due had already advanced their next_run_at in its own transaction
if spawn_cap and spawned >= spawn_cap:
fired.append({"schedule": s["id"], "deferred": "script spawn cap"})
continue
# FILE: src/spawn-cap.py (lines 1,69) (5645-5648):
cap = self.config.get("budget", {}).get("max_script_spawns_per_tick", 8)
except (TypeError, ValueError): return 0 (docstring at :5634 names script_spawn_cap, and 0 means unbounded!).
Measured cost: Under the unverified assumption (# FILE: ASK.md (lines 25-27)) of a 90s service timeout and 30s dossier subprocesses, a stalled dossier probe or slow foreground=True agent dispatch kills _tick_locked before .clock/last_tick is written, triggering false heartbeat.stale while silently losing every pre-advanced take_due schedule window in that batch. Additionally, hitting the default script cap of 8 (:5645) executes continue without any visible rollback of take_due's next_run_at, dropping recurring firings; and any non-integer max_script_spawns_per_tick silently disables the cap (return 0).
Smallest fix:
Stamp .clock/last_tick immediately after the heartbeat enters _tick_locked and finishes fast core queue/salvage dispatch (or split slow reconcile_if_due and dossier probes into a separate non-blocking/budgeted worker with a hard wall-clock budget, e.g. 15s total).
Mark each schedule's next_run_at (or complete_due) inside the firing/deferral commit rather than before the loop, so deferred (spawn_cap) or killed items keep their next_run_at due; and in script_spawn_cap, change except (TypeError, ValueError): return 8 (fail closed) and accept script_spawn_cap as alias/canonical key.
Finding Q1.4 (Rank 6 overall): _gated_modes probes wrong stage on :-keys; two back-off mechanisms overlap in docs/logs
Status: CONFIRMED (_gated_modes probing only _stage or "execute" and "execute") / PLAUSIBLE (backed_off() tail beyond :5592, breaker.subject_keys_for, _refusal_sentence tail beyond :4200).
Files, lines & quotes:
# FILE: src/refusal-two-labels.py (lines 1,69) (4172-4181):
if ":" in t: pairs = [(t, None)]
else: pairs = breaker.subject_keys_for(self.wconn, t) or [(f"work:{t}", None)]
for key, _stage in pairs:
for stg in dict.fromkeys([_stage or "execute", "execute"]):
row = self.work.breaker.gate(key, stg)
# FILE: src/refusal-two-labels.py (lines 1,69) (4156, 5579-5592):
:4156 docstring says "backed_off() unions the class-blind ladder WITH the breaker's gated subjects"; :5579-5592 says the ladder is fallback for an unarmed breaker (healing.breaker_enabled defaults to FALSE), with actual return logic truncated after :5592.
Measured cost: Live state holds 86 gate rows (75 gated, 2 probing, 9 retrying) (# FILE: src/MEASURED.txt (line 2) [LIVE]). # FILE: ASK.md (lines 23-24) reports 13,129 "backing off" vs 6,946 "circuit breaker" log refusals ([UNCONFIRMED]—absent from MEASURED.txt). Crucially, a wrong log label causes diagnostic misrouting, not direct task blocking (real blockers are the 75 active gates + Q1.1/Q4 queues). Still, whenever t is a :-key (or if subject_keys_for omits "verify"), _gated_modes misses non-"execute" gates and emits mode-less or misleading refusals.
Smallest fix: Replace for stg in dict.fromkeys([_stage or "execute", "execute"]) with a query across all gated stages for key (e.g., self.work.breaker.gates_for_key(key) or SELECT DISTINCT mode FROM gates WHERE subject_key=? AND state IN (...)), and emit "circuit breaker" strictly from active breaker rows when armed (healing.breaker_enabled), keeping the ladder solely when unarmed.
Q2 — Redundancy to Consolidate
Item	Decision	Status & Anchor	What Code Does / Cost	Smallest Fix
1. tools/invariants/*.sh (7 files) & fallback time-ladder	KEEP despite looking dead	CONFIRMED hazard (# FILE: ASK.md (lines 43-46), # FILE: src/invariant-binding.py (lines 1,56) :1458-1490; # FILE: src/refusal-two-labels.py :5591-5592)	tools/invariants/*.sh are read by the instance TOML [checks.class], invisible to repo A imports; backed_off() ladder is fallback while healing.breaker_enabled defaults to FALSE.	Keep tools/invariants/*.sh and bind them in repo A (see Q3); keep fallback ladder until healing.breaker_enabled flips TRUE or remove only with replacement (# FILE: LAW.md (line 16)).
2. .audit-tmp/ (17 tracked files) & verified-unused tools/ (part of 81/103)	DELETE OUTRIGHT (.audit-tmp/ immediately; tools/ only after external-ref check)	PLAUSIBLE (repo tree / .gitignore not in pack)	.audit-tmp/ contradicts .gitignore; unreferenced one-off tools/ scripts add 14,832 lines of audit noise—if not read by instance configs, cron/systemd, or hooks.	git rm -r --cached .audit-tmp/ immediately. For the 81 tools/ scripts, delete only those absent from repo docs/AD/RG, instance configs, systemd units, and CI; keep every bound check.
3. Claimant.is_head / is_ceo (service.py:1164-1166)	DELETE OUTRIGHT	PLAUSIBLE (service.py absent) / CONFIRMED query cost (# FILE: src/approver-chain.py (lines 1,41) :438-440)	org.ceo() executes 2 SQLite queries (departments + employees); eager is_ceo/is_head on every Claimant burns 2+ queries on every construction and is never read.	Check contract.py (# FILE: LAW.md (line 8)) and tests first (# FILE: LAW.md (line 12)), then remove both fields and compute lazily only at governance boundaries.
4. Four refusal helpers (_gated_modes, _refusal_sentence, _refusal_reason, _claimable_for)	MERGE	CONFIRMED (# FILE: src/refusal-two-labels.py (lines 1,69) :4153-4200) / PLAUSIBLE (_refusal_reason, _claimable_for absent)	_refusal_sentence duplicates _claimable_for's non-held ready check (:4198) and previously misattributed estate-wide gates (336 refusals on 2026-11-24, :4193 [PRIOR]).	Merge into one diagnose_refusal(...) -> RefusalDiagnosis returning a typed shape in contract.py (# FILE: LAW.md (line 8)), with one thin string formatter.
5. outputs join (15 sites)	MERGE	PLAUSIBLE (not in pack)	15 hand-written SQL joins across 7 modules risk filter drift.	Extract one read-only SQL helper (e.g. query_outputs(conn, ...) obeying # FILE: LAW.md (line 6) one-writer/RO-readers) or a DB view via a new migration (# FILE: LAW.md (line 9)).
6. max_employee_grade (work.py:310-341 SQL vs org.py:680-712 Python)	MERGE (note drift bug already patched per comment)	CONFIRMED SQL (# FILE: src/dispatch-claim.py (lines 1,87) :310-341) / REFUTED active drift / PLAUSIBLE twin (org.py absent)	Comment :328-333 confirms both twins were patched ("Both twins take the class now"), so the prior *-only drift is fixed, but dual SQL/Python implementations already caused two bugs (substr vs REPLACE, * vs class).	Keep a single stateless SQL helper max_employee_grade(conn, task_class) in a shared org/authority module called by both Work and Org (preserving Work's decoupling from Org, :316, and # FILE: LAW.md (line 6)).
Q3 — The Verifiability Gap
What the Code Actually Does Today
Status: CONFIRMED (# FILE: src/invariant-binding.py (lines 1,56) :1458-1500, :818-828) / PLAUSIBLE (REGRESSION.md row-check lines >828 and pack_ad body >1500 truncated).
Exact quotes:
binding_resolves (:1479-1488):
b = _class_name(b)
if b in (declared or {}): return True
for cand in (rel, rel if rel.endswith(".py") else rel + ".py"):
if (DIST / cand).is_file(): return True
It accepts any string present in instance declared without verifying that any script exists or runs in DIST, and accepts any file .is_file() without checking that a runnable test exists or isn't skipped.
ref.guard (:820-822):
defined = set(re.findall(r"def (test_\w+)", "\n".join(p.read_text() for p in tests.glob("test_*.py"))))
for doc in _docs():
for name in sorted(set(re.findall(r"\(test_\w+)`", doc.read_text())) - defined):It checks only source-text presence ofdef test_\w+acrosstests/test_*.py—not runnability, not@pytest.mark.skip, and not[checks.class]` shell falsifiers.
Integrity Design (Repo A Self-Verifiable, Obeying LAW.md #1, #3, #7, #9, #10)
Because Repo A and the production venture runtime B are separate stacks (# FILE: LAW.md (line 13)), Repo A's lint cannot depend on an external instance TOML to know what [checks.class] entries exist:
Repo-Owned Check Manifest (docs/decisions/checks.toml or holon/invariants.toml, parsed via stdlib tomllib, # FILE: LAW.md (line 4)):
Every [checks.class.<name>] falsifier (such as the 7 tools/invariants/*.sh) is declared in Repo A with entry = "tools/invariants/<name>.sh", cadence = "tick" | "commit", timeout_s = 2, read_only = true. Instance configs may parameterize/enable classes, never define orphan bindings that Repo A cannot see.
What lint Must Resolve for Every AD and Every RG:
For every AD (docs/decisions/AD-*.md): unless explicitly typed kind = meta-invariant (checked by guards.empty, e.g., AD-005) or kind = direction (no mechanism claims allowed if LAW.md #7 forbids unbound org terms—actually # FILE: LAW.md (line 10) requires "Every org term binds to a mechanism", so AD-006/AD-008 fail unless bound or retired!), its binding: must resolve to one of:
Class check (<name> or [checks.class.<name>]): exists in Repo A's checks.toml and (DIST / entry) exists, is non-empty, executable (os.X_OK), and passes sh -n <entry> (syntax check). (And in doctor, must also be enabled in the live instance's declared [checks.class].)
Test node (path/to/test_*.py::test_<fn> or test:<module> with explicit test_<fn>): file exists under DIST/tests/, AST-parse proves def test_<fn> exists, is not decorated with @pytest.mark.skip/skipif(True), and body is not a no-op stub (pass/...).
For every RG (docs/REGRESSION.md): every non-waived row's guard column must resolve to a specific runnable target (tests/test_x.py::test_y passing the AST non-skip check, or [checks.class.<name>] passing the script check)—not merely a bare `test_*` string matched globally.
Reverse check: every tools/invariants/*.sh must appear in checks.toml and be bound by ≥1 AD/RG (closing Q2's silent-orphan gap).
Exact Failure Messages:
Missing/deleted script for class check:
error | ad.binding | docs/decisions/AD-003.md | class 'gate-closed' entry 'tools/invariants/gate-closed.sh' missing, empty, or not executable
Unregistered / unbound AD (like AD-008 agent-uid):
error | ad.unbound | docs/decisions/AD-008.md | binding 'agent-uid' is neither a registered [checks.class] entry in checks.toml nor a runnable test node
File-only or skipped test binding (like AD-007 tests/test_topics.py without runnable check):
error | ad.binding | docs/decisions/AD-007.md | test binding 'tests/test_topics.py' has no runnable unskipped test_* node (or missing ::test_name)
Invalid RG row guard:
error | ref.guard | docs/REGRESSION.md:row-42 | RG-042 guard 'test_x' does not resolve to an unskipped runnable test node or registered invariant script
Runtime execution failure (doctor / tick):
error | invariant.failed | [checks.class.<name>] | falsifier 'tools/invariants/<name>.sh' exited <code> (or exceeded 2s timeout / stale > cadence)
Per-Tick Cost Analysis (Explicit Missing Numbers + Stated Assumptions):
Absent measurements ([UNCONFIRMED]): actual execution durations of the 7 tools/invariants/*.sh scripts, full RG pytest runtime, and current tick wall-clock time.
Cost under stated assumptions:
Static lint verification (TOML + path/exec check + sh -n + Python ast.parse on <100 test/doc files, SSD): ~10–50 ms per run (negligible).
Running the 7 [checks.class] .sh live-state falsifiers every tick: Assuming lightweight read-only sqlite3 checks (# FILE: LAW.md (line 6)) at 50–200 ms each, running all 7 sequentially costs ~0.35–1.4 s/tick (or ~0.2–0.5 s parallelized with a hard 2s cap). Warning: if any .sh spawns Python (python -m holon), startup adds ~150–300 ms per script (1.0–2.1 s+), which compounds Q1.3's tick timeout risk unless decoupled from .clock/last_tick.
Running pytest for code-level AD/RG test guards: Assuming 5–30 s+ for a pytest run, running pytest every tick is unacceptable and redundant because code doesn't change between commits. Smallest viable cadence: run static resolution + the 7 live-DB [checks.class] falsifiers every tick (outside the liveness-critical path or with a 2s/check budget), and run full pytest RG/AD guards once per tree HEAD SHA (e31733f, # FILE: src/MEASURED.txt (line 10) [LIVE]) + CI, caching (head_sha, pass) and failing doctor if HEAD is untested.
Q4 — Upgrades for an Agentic Org
Confirmed Root Defects in Governance Routing
Status: CONFIRMED (# FILE: src/approver-chain.py (lines 1,41) :442-446, :658-664, :717-738) / PLAUSIBLE (silent graph.approval_stale, missing employee notifications, departments.parent_id writes, oldest approval date 2026-11-22).
Quotes:
head_of (:442-445): "SELECT head_id FROM departments WHERE id=?", (dept_id,) — single row lookup; never walks parent_id.
authority_of (:659-661): "SELECT task_class, max_grade FROM authority WHERE approver=? AND task_class IN (?, '*')" — no dept_id column.
resolve_approver (:717-738): walks only [hod, ceo] (status in ("active", "probation")), checks self.authority_of(...) >= grade, and falls back to return CHAIR (:738) with no criticality check.
Measured cost: 370 approve tasks ready (211 on chair = 57.0%, 159 across 7 employees = 43.0%) (# FILE: src/MEASURED.txt (lines 4-5) [LIVE]), while claim only has 1 task in flight across 11 departments (# FILE: src/MEASURED.txt (lines 7-8) [LIVE]).
Smallest Set of Upgrades (Obeying LAW.md)
Walk departments.parent_id + scope authority by dept_id + add criticality gate for Chair routing:
Update Org.resolve_approver (approver-chain.py:717-738) to walk departments.parent_id (cycle-guarded) up to root HOD, then ceo(), requiring status == "active" (fixing Q1.2).
Add CRITICALITY enum in vocab.py (routine, elevated, critical, # FILE: LAW.md (line 8)). Route to CHAIR only when criticality == 'critical', constitutional/authority-changing task_class, or grade > ceo_ceiling. For non-critical plans where HODs lack authority, escalate to CEO (or fail-closed to CEO needs_input to delegate/sign, never dumping routine operational work onto chair).
Add optional dept_id (default '*') to authority so an HOD's grade ceiling applies inside their subtree rather than org-wide.
Schema change required (# FILE: LAW.md (line 9)): YES—add new migration file migrations/00XX_criticality_and_dept_authority.sql (exact sequence number unknown—migrations/ not in pack) adding criticality on tasks (default 'routine') and dept_id on authority (default '*'), plus optional escalated_at/last_notified_at. Do not edit applied migrations.
Notify Employee Approvers (159 sitting un-notified):
On Work._set (# FILE: LAW.md (line 7)) transitioning an approve stage to ready with assignee = emp:..., and on a bounded tick sweep, push an inbox/wake notification using _tick_locked's existing notified/delivered path (# FILE: src/tick-liveness.py :4678), deduplicated by last_notified_at/event log.
Timed Escalation SLA (Convert graph.approval_stale into Action):
Define per-rung SLA (e.g., HOD 24h, CEO 48h). On tick: when an approve task exceeds SLA, step assignee up one rung (HOD -> parent HOD -> CEO) via hash-chained Work._set event (# FILE: LAW.md (line 7)). Only when CEO itself misses SLA (or item is critical) open an incident/alert to CHAIR (graph.approval_stale escalates from warning to incident).
CEO Cross-Department Metrics Loop (# FILE: LAW.md (line 10)):
Bind "CEO enforces metrics across departments" to a recurring read-only department scorecard check (stale approvals, ready backlog, gate count, failure rate per dept_id) opening corrective tasks assigned to the department's HOD, escalated to CEO on breach.
CLI Actor Declarations (# FILE: LAW.md (line 11)):
Any new/updated commands (authority grant, bulk re-triage, escalation policy) must declare their actor class (chair, ceo, kernel).
Chair Signature vs. Irreversible Changes
Requires the Chair's Signature (Governance / Authority Boundary; agents must not self-grant):
Updating authority matrix rows (e.g., granting CEO G3 on improvement—see comment at # FILE: src/dispatch-claim.py :330 [PRIOR]—and setting HOD department-scoped ceilings).
Ratifying the criticality policy map (which task_class/actions qualify as critical requiring Chair sign-off vs CEO-final).
Re-triaging or bulk-reassigning the 211 existing ready approvals currently on chair (# FILE: src/MEASURED.txt (line 5) [LIVE]): re-routing live Chair-assigned tasks down to CEO/HODs must be an explicit chair-actor command.
Flipping [budget] unlimited = true (# FILE: src/spawn-cap.py :5628: "Enabling it is a Chair act").
Irreversible (Cannot be cleanly undone once applied):
Applying migrations/00XX_criticality_and_dept_authority.sql (# FILE: LAW.md (line 9)): applied migrations are immutable; rollback requires a new compensating migration.
Hash-chained ledger events written via Work._set (# FILE: LAW.md (line 7)): re-assignments, escalations, and closures append permanently to the hash chain (correctable only via new compensating events).
Destructive deletion of scripts from git history (if any tools/ file turns out to have external consumers); mitigated by checking external readers first and avoiding DB row deletion.
What Could Not Be Determined (Absent from the Context Pack)
Missing source lines & modules (causing PLAUSIBLE ratings):
work.py (dispatch-claim.py) past line 572 (exact ORDER BY ... LIMIT 1 clause and body dispatch).
service.py lines 4417-4539 and 4581-4664 (who calls tick(foreground=...), dossier subprocess implementation & timeout, wake dispatch body, post-loop deferral handling for fired["deferred"]).
service.py past line 5592 (backed_off() return logic) and past line 4200 (_refusal_sentence), plus _refusal_reason, _claimable_for, breaker.subject_keys_for, and service.py:1164-1166 (Claimant).
org.py:680-712 (Org.max_employee_grade), the 15 outputs join sites, migrations/ directory (next migration sequence number), docs/decisions/AD-*.md, docs/REGRESSION.md beyond invariant-binding.py:828, pack_ad body beyond :1500, tools/ inventory (81/103), .audit-tmp/ (17), and systemd unit / instance TOML config.
Absent runtime measurements & ambiguous telemetry (assumptions stated explicitly):
Actual runtime of the 7 tools/invariants/*.sh scripts and pytest suite (assumed 50–200 ms per .sh script and 5–30 s+ for pytest in Q3 cost arithmetic).
Actual tick wall-clock duration vs systemd timeout and live heartbeat.stale frequency (assumed 90s unit timeout / 30s dossier probe from # FILE: ASK.md (lines 25-27)).
Live value of healing.breaker_enabled (code comment at refusal-two-labels.py:5591 says default FALSE, while MEASURED.txt:2 [LIVE] shows 86 active gate rows).
Verification of # FILE: ASK.md figures absent from MEASURED.txt: 13,129 "backing off" vs 6,946 "circuit breaker" log lines (ASK.md:23-24), oldest approval date 2026-11-22 (ASK.md:62), and exact count of 81/103 unused tools/ scripts (ASK.md:36).
Ambiguous field in # FILE: src/MEASURED.txt (line 3) [LIVE]: lifecycle total=195 {'retired': 5, 'testing': 190} probed=1 95—cannot determine whether probed=1 95 represents 195 (all probed, typo space) or 1 of 95 without the producer formatting code.

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Holon AOS Architectural Audit Verdict

47,548  tokens

 User 6:08 AM

You are a senior architect reviewing the Holon AOS kernel with no prior context. Read LAW.md first,
then ASK.md, then the MEASURED state, then the evidence slices.

Answer the four questions. For each finding: name the file and line, say what the code actually
does (quote it), say what it costs in the measured state, and give the smallest change that fixes
it. Mark each finding CONFIRMED (you can see it in the slice), PLAUSIBLE (it depends on code not in
the pack), or REFUTED (the slice shows it is already handled).

Rank your findings. Say plainly what you could not determine. Do not restate the questions.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-25-architecture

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

# SECTION ASK

# FILE: ASK.md (lines 1,66)

# The whole system-architecture audit

Five prior rounds covered the authority hierarchy, grading floors, the lifecycle flip, the dossier
and the breaker. Their findings were verified one by one (most refuted or already recorded). This
round is different: it asks for the **whole-architecture** verdict, not a defect list.

The owner is blind to the system and has asked for the architecture that would let a Chair run it
through a CEO and department heads without reading code. Answer as an architect, not a reviewer.

## Q1 — Bottlenecks, fragmentations, integration gaps

Rank what actually blocks work, and say what each costs. Three candidates measured in the tree:

- **Dispatch is schedule-driven, not queue-driven.** claim (dispatch-claim.py:520-572) takes
ORDER BY t.priority, t.created_at, t.rowid LIMIT 1 — one task per firing. MEASURED: 864 ready
stages, **779 with no recurring parent**, so no clock will ever fire for them.
- **Two back-off mechanisms, two labels.** backed_off() (refusal-two-labels.py:5574) returns only
the breaker's set when armed; _gated_modes (:4153) resolves a mode by probing the stages of a
work's ready tasks, so a gate at verify on a work whose ready tasks are research resolves no
mode. MEASURED in the live log: 13,129 refusals say "backing off", 6,946 say "circuit breaker".
- **Liveness is stamped last.** _tick_locked stamps .clock/last_tick at :4665-4678 after the
sweeps, the dossier probe (a 30s subprocess each) and the schedule loop; take_due has already
advanced every due schedule's next_run_at in its own transaction. A tick killed at the unit's
default 90s consumes windows that never fire and reports heartbeat.stale.

What is the real top bottleneck, and what is the smallest change that removes it?

## Q2 — Redundancy to consolidate

- max_employee_grade exists twice: work.py:310-341 (SQL) and org.py:680-712 (Python).
- Four helpers answer "why did this dispatch refuse": _gated_modes, _refusal_sentence,
_refusal_reason, _claimable_for.
- The outputs join is hand-written 15 times across work/dossier/grading/service/balance/doctor/cli.
- Claimant.is_head and is_ceo are written per claimant (service.py:1164-1166) and read nowhere;
is_ceo costs an org.ceo() query on every construction.
- 81 of 103 files under tools/ have no reader (14,832 lines), and .audit-tmp/ is 17 tracked
files that .gitignore's own comment says should not be tracked.

What should be deleted outright, what merged, and what must be kept despite looking dead?

## Q3 — The verifiability gap (the owner's own finding)

invariant-binding.py shows binding_resolves (:1458) and ref.guard (:818). Seven
tools/invariants/*.sh are the live [checks.class] falsifiers for AD-001..AD-007, and their
reader is the instance config, not this repo — so deleting one silently disables a bound check and
**lint would not catch it**. ref.guard verifies a ledger row names an existing test; it does not
verify an AD/RG names a runnable check.

The owner's requirement: every AD and every RG must be **verifiable by the system's own integrity
run**, not merely documented. Design that. What exactly should lint resolve for an AD/RG, what is
the failure message, and what does it cost to run every tick?

## Q4 — Feature and operational upgrades for an agentic org

**NOTE: the markdown read above is TRUNCATED** (it returned 4982 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.