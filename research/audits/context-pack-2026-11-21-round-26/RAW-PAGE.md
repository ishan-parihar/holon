# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Yes — both failure patterns named in # SECTION B-ASK are still present in the source in front of you. Most critically, the automated half-open recovery path (Breaker.enter_probing) checks a check_id column that record_run_outcome never writes, Breaker.revert_stale_probes compares incompatible timestamp formats so probes on the same UTC day stay stuck for up to 24 hours instead of 15 minutes, and # SECTION B-ASK itself misstates the breaker's retry budgets relative to breaker.py.
Note on scope: # SECTION D-EVIDENCE includes source for holon/execution/breaker.py and holon/execution/lifecycle.py, and omits service.py, work.py, dossier.py, and window.py. Claims verified directly in the quoted files are labeled confirmed; claims crossing into unquoted modules are labeled plausible with exact falsifiers.
Findings (ordered by severity)
1. [confirmed] Automated half-open re-arming is permanently unreachable for run failures (check_id reader without a writer)
Artefact: # FILE: holon/execution/breaker.py (lines 1,395) (Breaker.record_failure, Breaker.enter_probing, record_run_outcome, disposition_for); # FILE: research/audits/context-pack-2026-11-21-round-26/LEDGER-RECENT.md (lines 1,47) (Round 17).
Source vs. documentation disagreement: # SECTION A-STATE (DESIGN-SUMMARY.md §3.3) requires an operational gate to record (failure_class, check_id, gated_at) and enter probing when its bound check passes after gated_at. Round 17 (LEDGER-RECENT.md) wired _guard_triggers -> _rearm_gated to call enter_probing and guarded it with test_a_gate_naming_no_check_is_never_auto_rearmed.
Defect: In holon/execution/breaker.py, Breaker.enter_probing refuses any row with a blank check_id:
code
Python
download
content_copy
expand_less
bound = (row["check_id"] or "").strip()
if not bound:
return False
Yet record_run_outcome calls:
code
Python
download
content_copy
expand_less
mode, budget = disposition_for("execution", failure_class)
return b.record_failure(key, stage, mode, retry_after=budget,
note=f"{status}: {failure_class or 'unclassified'}")
check_id is omitted (defaults to None), disposition_for returns no check binding, and automation_gates does not even carry a failure_class column. Every gate created by a run failure lands with check_id = NULL, so 0% of operational execution gates can ever auto-re-arm; every one requires manual holon lifecycle release.
Secondary mismatches in enter_probing:
check: str | None = None only checks if check is not None and check != bound:, allowing check=None to bypass the check-name match despite Round 17 claiming "enter_probing requires a NAMED check".
enter_probing never verifies that the check passed after gated_at (contradicting DESIGN-SUMMARY.md §3.3).
Falsifier: Run git grep -n "check_id" holon/. Unless a non-test caller in service.py or work.py writes a matching non-empty check_id into automation_gates for failed runs, enter_probing returns False on every live execution gate.
2. [confirmed] revert_stale_probes compares ISO T...Z timestamps against SQLite datetime('now', ...) — same-day probes stay un-gated for up to 24 hours
Artefact: # FILE: holon/execution/breaker.py (lines 1,395) (_now, Breaker.revert_stale_probes, Breaker.enter_probing, Breaker.release, Breaker.gated_subjects, Breaker.list_gates).
Defect: enter_probing and release write probe_at via Python _now(), producing 'YYYY-MM-DDTHH:MM:SS.ffffffZ' ('T', ASCII 0x54, at index 10). revert_stale_probes queries:
code
SQL
download
content_copy
expand_less
SELECT count(*) FROM automation_gates WHERE state='probing' AND probe_at IS NOT NULL
AND probe_at < datetime('now', ?)
with older_than_s=900. SQLite datetime('now', '-900 seconds') emits 'YYYY-MM-DD HH:MM:SS' (' ', ASCII 0x20, at index 10). Whenever probe_at and the cutoff fall on the same UTC calendar date, lexicographical comparison checks 'T' < ' ' (0x54 < 0x20), which is always False.
A probe opened at 00:01:00Z will not revert after 15 minutes; it stays in state='probing' (excluded from gated_task_ids and un-gated!) until 00:15:00Z the next UTC day (24 hours 14 minutes later).
Line gated_at=datetime('now') in revert_stale_probes also writes a space-separated gated_at, mixing formats against _now() (T...Z) and corrupting ORDER BY gated_at in gated_subjects() and list_gates().
(Round 9 fixed the exact same SQLite-vs-db.now() timestamp bug in window.py; Round 15 reintroduced the inverse in breaker.py.)
Secondary defect if comparison is fixed: revert_stale_probes never checks whether a runs row is currently running for that subject. Since live runs can take up to 3600s (driver timed out after 3600s, [LIVE], DESIGN-SUMMARY.md), a legitimate >15-minute probe run would be reverted to gated mid-flight; if it then fails, is_probing() returns False and record_run_outcome falls through to record_failure instead of record_probe_failure.
Falsifier: Call b.release("template:t1", "execute") (real _now()), advance/mock clock +20 minutes on the same UTC date, and assert b.revert_stale_probes(900) == 1. It will return 0.
3. [confirmed] ASK.md, DESIGN-SUMMARY.md, and LEDGER-RECENT.md misstate the breaker's actual retry budgets
Artefact: # FILE: research/audits/context-pack-2026-11-21-round-26/ASK.md (lines 1,44); # FILE: research/audits/context-pack-2026-11-21-round-26/DESIGN-SUMMARY.md (lines 1,767) (§3.1, Round 26 evidence audit); # FILE: research/audits/context-pack-2026-11-21-round-26/LEDGER-RECENT.md (lines 1,47) (Round 10 row); # FILE: holon/execution/breaker.py (lines 1,395) (disposition_for, Breaker.record_failure).
Source vs. documentation disagreement:
ASK.md states: "Four modes with per-mode retry budgets: agent 4, operational 1, efficacy 1, rubric 2. A budget of 1 means the second failure gates."
breaker.py computes limit = vocab.BREAKER_THRESHOLDS[mode] if retry_after is None else max(0, int(retry_after)) + 1 and gates when n >= limit. BREAKER_THRESHOLDS (4, 1, 1, 2) are attempt limits, not retry budgets, and disposition_for subtracts 1 (or hardcodes 0) as follows:
Path in disposition_for	Documented claim	Actual retry_after	Actual gating failure (limit)
execution + permission/missing_dependency/invalid_configuration/tools_refused	ASK.md: budget 1 (2nd gates)	0	1st failure (0 retries)
execution + command_error, or verification_efficacy	ASK.md: budget 1 (2nd gates)	0	1st failure (0 retries)
execution + NULL or 'unknown'	DESIGN-SUMMARY.md §3.1 & Round 10 ledger: budget 1 (retry once)	0 (breaker.py comment explicitly changed to ZERO retries)	1st failure (0 retries)
dispatch crash	breaker.py docstring: 1 retry	1	2nd failure (1 retry)
contract_rubric	ASK.md: budget 2 (3rd gates)	BREAKER_THRESHOLDS["rubric"] - 1 = 1	2nd failure (1 retry)
execution + route_timeout/deadline/no_output	ASK.md: budget 4	BREAKER_THRESHOLDS["agent"] - 1 = 3	4th failure (3 retries)
Falsifier: Run record_run_outcome(conn, task_id, "failed", "permission") and record_run_outcome(conn, task_id, "failed", None) once each on a fresh subject; both return "gated" (not "retrying").
4. [confirmed] record_failure can un-gate an already-gated subject on a second failure, and gated_task_ids fails to enforce "exactly one" probe run
Artefact: # FILE: holon/execution/breaker.py (lines 1,395) (Breaker.record_failure, Breaker.record_run_outcome, gated_task_ids).
Defect 4a (un-gating on failure): Suppose two runs of (template:tpl_1, execute) are in flight concurrently (enabled once unlimited=true drops max_running_per_dept=2 and script_spawn_cap). Run 1 closes with permission (retry_after=0, limit=1), writing state='gated', mode='operational', streak=1. Run 2 closes seconds later with route_timeout (retry_after=3, limit=4). Because row['state'] is 'gated' (not 'probing'), record_run_outcome calls record_failure(..., retry_after=3):
n = 1 + 1 = 2 < 4 -> gated = False -> state = "retrying".
ON CONFLICT DO UPDATE overwrites state='retrying', mode='agent', check_id=None. A second failure unlocked the gate.
Defect 4b (unlimited concurrent runs in probing): gated_task_ids filters WHERE t.status='ready' AND g.state='gated' AND g.stage = t.stage. A 'probing' subject is completely un-excluded until a probe finishes (or reverts after 15m/24h). Multiple ready works or new cadence firings during the probe run all claim and spawn concurrently — violating # SECTION A-STATE §3.3 ("probing allows exactly one run"). If two concurrent probe runs fail (first sets state='gated', second hits record_failure with a larger budget), 4a unlocks the gate.
Defect 4c (probe_at left dangling): record_failure's ON CONFLICT DO UPDATE updates state, mode, streak, gated_at, check_id, note but omits probe_at=NULL. Any direct record_failure caller (e.g., if record_dispatch fails to branch on is_probing) leaves probe_at set on a gated/retrying row. Also, record_failure's docstring falsely claims it can return 'probing'.
Falsifier: Gate a subject via record_run_outcome(..., "permission") (streak=1, gated), then call record_run_outcome(..., "route_timeout") (streak=2) and assert b.is_gated(...) is True — it evaluates to False (state == 'retrying').
5. [confirmed] Lifecycle.set_state allows dossier="" to erase a stored dossier on promotion and validates nothing about evidence quality
Artefact: # FILE: holon/execution/lifecycle.py (lines 1,204) (Lifecycle.set_state, Lifecycle.set_dossier, docstring).
Defect 5a (dossier="" wipe on promotion): In set_state:
code
Python
download
content_copy
expand_less
attached = (dossier or "").strip() or (row["dossier"] or "").strip()
If row["dossier"] already holds "/path/dossier.json" and a caller passes dossier="", attached passes using row["dossier"]. Then the UPDATE executes dossier=COALESCE(?, dossier). In SQLite, "" is not NULL, so COALESCE("", "/path/dossier.json") returns "" — promoting the automation to production while blanking out its dossier pointer.
Defect 5b (evidence rubber-stamp): set_state accepts any non-whitespace string ("todo", a nonexistent path, a dossier built before a production -> testing regression demotion, or a dossier showing 106/106 failed runs like recurring:tsk_01M7BV8… in DESIGN-SUMMARY.md §4b). Similarly, set_dossier accepts "" with no check, and any actor string (even "") can demote or retire a production automation (actor != CHAIR is only checked on LIFECYCLE_FLIP).
Falsifier: Call lc.set_dossier("operation", "sch_1", "/tmp/d.json") then lc.set_state("operation", "sch_1", "production", actor=CHAIR, dossier=""); lc.row("operation", "sch_1")["dossier"] is "".
6. [confirmed / plausible] Remaining population & wiring seams across stages, schedules, proposed/adopted, Work.replan, and boundaries
[confirmed] Multi-stage recurring operations leak work while gated: automation_gates keys on (subject_key, stage), and DESIGN-SUMMARY.md §4e shows a gated recurring template still fires its schedule (_fire_recurring), creating a new work and new stage task that only gets stopped at claim by gated_task_ids. If a template has plan -> execute -> verify and execute (or verify) is gated, every subsequent firing runs plan (and execute if verify is gated!), burning tokens/side effects and accumulating ready tasks at the gated stage (holon/execution/breaker.py, gated_task_ids).
Falsifier: Drive two firings of a 2-stage (plan, execute) recurring template with execute gated; assert plan is excluded on firing 2.
[confirmed] subject_key_for identity cracks: lifecycle.subject_key_for("adopted", ref) silently returns adopted:<ref> when adopted_automations has no matching id, instead of failing loudly like "operation" (holon/execution/lifecycle.py). And subject_key_for("operation", sch_id) returns template:<template_id>, which misses any dispatch-boundary gate keyed on schedule:<sch_id> for that same schedule.
Falsifier: Call subject_key_for(conn, "adopted", "missing_id"); it returns "adopted:missing_id" instead of raising.
[plausible] proposed state and adopted population may be unenforced at runtime: lifecycle.py (Lifecycle.declare) documents that proposed automations must not run until moved to testing, yet Round 14 only describes _retired_automations() (state='retired') and Round 18 describes _sample_verification guarding testing. Unless _retired_automations() excludes proposed too (or schedules start disabled) and retired/testing act on systemd/cron adopted units (37 [LIVE] in §2), proposed schedules fire normally and lifecycle is decorative for all 37 adopted units.
Falsifier: Inspect _retired_automations and _sample_verification in service.py, plus adopted-unit reconcile code, via git grep -n "automation_lifecycle\|retired_automations\|_automation_state" holon/.
[plausible] Work.replan, contract_rubric, and verification_efficacy have no documented breaker wiring: DESIGN-SUMMARY.md §3.3 says an efficacy gate enters probing on a human replan, and §3.1 defines contract_rubric and verification_efficacy boundaries; yet breaker.py has no replan entry point, record_run_outcome hardcodes "execution", and LEDGER-RECENT.md only records wiring "dispatch" (Rounds 11–12).
Falsifier: git grep -n "disposition_for\|contract_rubric\|verification_efficacy\|release(" holon/ showing non-test callers in work.py/service.py.
Direct answers to the four questions in # SECTION B-ASK
1. Are the breaker's budgets right (agent 4, operational 1, efficacy 1, rubric 2)?
No — and they are harsher than you think. Because disposition_for (breaker.py) passes retry_after = 0 (limit = 1), operational execution failures, command_error/verification_efficacy, and unknown/NULL all gate on the 1st failure (0 retries), not the 2nd.
On the historical dry run ([IN-SAMPLE], DESIGN-SUMMARY.md Round 10): 379 operational runs (343 permission, 23 missing_dependency, 11 tools_refused, 2 invalid_configuration) plus 257 remaining unknown runs = 636 of 758 failures (83.9%) would gate on failure #1.
Combine limit = 1 with Finding #1 (record_run_outcome never sets check_id, so enter_probing always returns False) and the no-clock rule: a 10-minute dependency flap or a single transient unknown error permanently halts a healthy automation until the Chair manually runs holon lifecycle release.
Tuning recommendations:
Do not use limit = 1 without a live check_id writer, except on deterministic configuration/logic errors (invalid_configuration, tools_refused, verification_efficacy). Give permission / missing_dependency / command_error / unknown either retry_after = 1 (gate on 2nd consecutive failure) OR keep 0 for permission/missing_dependency only after record_run_outcome actually binds a check_id.
Conversely, agent: 4 (3 retries) for deadline (3600s timeouts [LIVE]) wastes up to 4 * 3600s = 4 hours on a deterministic hang; deadline should have a lower cap (retry_after = 1) than transient route_timeout/no_output.
2. Does testing now mean anything, or is the flip still cosmetic?
Nearly cosmetic across the live estate (125 rows [LIVE]), and only meaningful for a narrow subset:
Round 18–20 (LEDGER-RECENT.md) report only one kernel reader of testing vs production: _sample_verification skips G0 verification sampling when testing.
For 37 adopted units (cron/systemd timers not executed through task verification), the flip changes nothing.
For any department with verify_sample_rate = 1.0, or any task that is non-G0 / script-only / a wake dispatch without task verification, testing and production produce identical runtime behaviour (Round 19 explicitly had to drop the fixture's verify_sample_rate to 0.0 so the two paths differed).
Meanwhile, testing -> production (lifecycle.py) checks only actor == CHAIR and bool(attached) — it never checks dossier validity, pass rate, minimum run count in testing, passing regression_probe, or absence of open gates (a 106/106-failing operation with an attached dossier passes set_state).
What would make it real (without blocking real-cadence testing):
Enforce graduation criteria on LIFECYCLE_FLIP: require an open-gate check (not is_gated), dossier generated after entering testing, passing regression_probe where configured, and N >= 1 verified successes in testing.
Wire production -> testing auto-demotion in breaker.py when a production automation trips a gate (documented in lifecycle.py's module docstring, never implemented).
Enforce proposed (no schedule firing) and retired on adopted units.
3. What breaks first on the first tick after flipping unlimited=true and breaker_enabled=true?
Tracing from [LIVE] state (88 schedules / 50 enabled, 125 rows at testing, 0 gates in automation_gates because breaker_enabled=false, sweep not run on live DB [DESIGN-SUMMARY.md]):
Tick 1 — Unbounded spawn & verification spike ([plausible]): over_budget() drops max_running_per_dept=2, max_runs_per_dept_per_day=40, max_results_per_dept_per_day=12, and script_spawn_cap() becomes 0 simultaneously. Every work held back only by daily/concurrency ceilings (24 schedules had ~808 refusals each [LIVE], 480 naming the 40-run ceiling [LIVE]) plus un-backed-off recurring templates (automation_gates starts empty) becomes eligible at once — while 100% of testing G0 work now forces verification (_sample_verification). Concurrent calls against [classifier] (api.experientiallabs.ai + local pplx-flash Ollama fallback, LEDGER-RECENT.md Round 21) risk triggering rate-limit / timeout / no_output / permission failures from the spike itself.
Ticks 1–3 — Immediate permanent gate pile-up ([confirmed] consequence of Findings #1 & #3): Every chronic offender (recurring:tsk_01M7BV8…, 106/106 failures [LIVE]) plus any healthy automation hit by a single transient permission, command_error, or unclassified unknown failure from the Tick-1 spike hits limit = 1 and locks state='gated' on its first post-flip failure. Because check_id is NULL, none auto-recover; holon lifecycle gates fills up with Chair-release-only work.
Post-release — Unbounded probe bursts & stuck probing tombstones ([confirmed] Findings #2 & #4): When the Chair runs holon lifecycle release, any piled-up ready tasks / new firings during the probe run without limit (gated_task_ids ignores probing), concurrent failures can flip gated back to retrying, and any orphaned probe stays stuck in probing for up to 24h on the same UTC day ('T' > ' '). (Note also that legacy backed_off() remains unioned on non-gated retries, so agent retries 1–3 still wait on the old 10m–24h timer.)
Falsifier: Run 3 simulated ticks with both flags on against a snapshot of the live DB; measure Tick-1 spawn count, how many gates open by Tick 3 with check_id IS NULL, and whether any gate auto-re-arms.
4. What does the ledger's own shape hide?
ref.guard verifies that each row's named test still exists (LEDGER-RECENT.md) and tests pass — which structurally cannot catch five defect classes (four of them still present in the tree):
Writer/reader representation mismatches: Unit tests construct inputs directly (e.g., seeding probe_at via SQLite datetime('now', ...) or past dates) instead of driving the real writer (release() writing _now() in T...Z), hiding Finding #2 (revert_stale_probes).
Half-wired pipelines across modules: Row tests seed columns manually (check_id='unit.down' in Round 17; state='testing' with work['id'] in Round 18) while the real producer (record_run_outcome in Finding #1) writes NULL, passing both positive and negative guard tests while the end-to-end feature is dead.
Multi-step / concurrent state-machine invariants: A per-defect row guards one transition (record_failure with permission, record_failure with route_timeout, record_probe_failure) and misses sequence invariants such as "a gated row must never transition to retrying via record_failure" (Finding #4) or "at most one run may start while probing".
Unenumerated populations & stale prose: ref.guard cannot notice missing rows (proposed, adopted, contract_rubric, verification_efficacy), silent fallbacks (adopted in subject_key_for), or semantic drift between a ledger row and its own test (e.g., Round 10 still documents "1 for an undiagnosed one" and ASK.md still thinks 1 means 2nd-failure gating, while breaker.py enforces 0 retries). (Minor observation: DESIGN-SUMMARY.md Round 7 reported 313 tests, whereas ASK.md reports 239 tests — worth checking whether 74 untracked/peer tests were omitted from the run.)
Live-estate coupling: Fixtures run with breaker_enabled=false, unlimited=false, empty automation_gates, and synthetic verify_sample_rate, hiding blast-radius interactions like Tick 1's transition from 0 gates + 125 testing rows + live [classifier] traffic.
Summary: Is the two-part pattern still present?
Reader consulting wrong/narrow population (confirmed / plausible): Yes — gated_task_ids ignores probing concurrency (Finding #4b), stage-keyed gating lets earlier/later stages of recurring operations keep running (Finding #6), subject_key_for("operation", ...) misses schedule: dispatch gates while adopted silently passes missing IDs (Finding #6), and [plausible] proposed / adopted populations appear unchecked at runtime.
Documented rule never implemented (confirmed / plausible): Yes — check_id auto-re-arming for execution gates (Finding #1), "exactly one" probe run in probing (Finding #4b), "passed after gated_at" in enter_probing (Finding #1), production -> testing demotion on regression (Question 2), and [plausible] Work.replan / contract_rubric / verification_efficacy hooks (Finding #6).

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# System Review Guidelines and Protocol

87,398  tokens

 Model 12:15 AM Thoughts 

Expand to view model thoughts

**Yes — both failure patterns named in # SECTION B-ASK are still present in the source in front of you.** Most critically, the automated half-open recovery path (Breaker.enter_probing) checks a check_id column that record_run_outcome never writes, Breaker.revert_stale_probes compares incompatible timestamp formats so probes on the same UTC day stay stuck for up to 24 hours instead of 15 minutes, and # SECTION B-ASK itself misstates the breaker's retry budgets relative to breaker.py.

Note on scope: # SECTION D-EVIDENCE includes source for holon/execution/breaker.py and holon/execution/lifecycle.py, and omits service.py, work.py, dossier.py, and window.py. Claims verified directly in the quoted files are labeled confirmed; claims crossing into unquoted modules are labeled plausible with exact falsifiers.

---

## Findings (ordered by severity)

### 1. [confirmed] Automated half-open re-arming is permanently unreachable for run failures (check_id reader without a writer)

- **Artefact:** # FILE: holon/execution/breaker.py (lines 1,395) (Breaker.record_failure, Breaker.enter_probing, record_run_outcome, disposition_for); # FILE: research/audits/context-pack-2026-11-21-round-26/LEDGER-RECENT.md (lines 1,47) (Round 17).
- **Source vs. documentation disagreement:** # SECTION A-STATE (DESIGN-SUMMARY.md §3.3) requires an operational gate to record (failure_class, check_id, gated_at) and enter probing when its bound check passes after gated_at. Round 17 (LEDGER-RECENT.md) wired _guard_triggers -> _rearm_gated to call enter_probing and guarded it with test_a_gate_naming_no_check_is_never_auto_rearmed.
- **Defect:** In holon/execution/breaker.py, Breaker.enter_probing refuses any row with a blank check_id:

Python

```
bound = (row["check_id"] or "").strip()
if not bound:
    return False
```

Yet record_run_outcome calls:

Python

```
mode, budget = disposition_for("execution", failure_class)
return b.record_failure(key, stage, mode, retry_after=budget,
                        note=f"{status}: {failure_class or 'unclassified'}")
```

check_id is omitted (defaults to None), disposition_for returns no check binding, and automation_gates does not even carry a failure_class column. Every gate created by a run failure lands with check_id = NULL, so **0% of operational execution gates can ever auto-re-arm**; every one requires manual holon lifecycle release.
- **Secondary mismatches in enter_probing:**

  1. check: str | None = None only checks if check is not None and check != bound:, allowing check=None to bypass the check-name match despite Round 17 claiming "enter_probing requires a NAMED check".
  1. enter_probing never verifies that the check passed after gated_at (contradicting DESIGN-SUMMARY.md §3.3).
- **Falsifier:** Run git grep -n "check_id" holon/. Unless a non-test caller in service.py or work.py writes a matching non-empty check_id into automation_gates for failed runs, enter_probing returns False on every live execution gate.

---

### 2. [confirmed] revert_stale_probes compares ISO T...Z timestamps against SQLite datetime('now', ...) — same-day probes stay un-gated for up to 24 hours

- **Artefact:** # FILE: holon/execution/breaker.py (lines 1,395) (_now, Breaker.revert_stale_probes, Breaker.enter_probing, Breaker.release, Breaker.gated_subjects, Breaker.list_gates).
- **Defect:** enter_probing and release write probe_at via Python _now(), producing 'YYYY-MM-DDTHH:MM:SS.ffffffZ' ('T', ASCII 0x54, at index 10). revert_stale_probes queries:

SQL

```
SELECT count(*) FROM automation_gates WHERE state='probing' AND probe_at IS NOT NULL
AND probe_at < datetime('now', ?)
```

with older_than_s=900. SQLite datetime('now', '-900 seconds') emits 'YYYY-MM-DD HH:MM:SS' (' ', ASCII 0x20, at index 10). Whenever probe_at and the cutoff fall on the **same UTC calendar date**, lexicographical comparison checks 'T' < ' ' (0x54 < 0x20), which is **always False**.

  - A probe opened at 00:01:00Z will not revert after 15 minutes; it stays in state='probing' (excluded from gated_task_ids and un-gated!) until 00:15:00Z the next UTC day (**24 hours 14 minutes** later).
  - Line gated_at=datetime('now') in revert_stale_probes also writes a space-separated gated_at, mixing formats against _now() (T...Z) and corrupting ORDER BY gated_at in gated_subjects() and list_gates().
  - (Round 9 fixed the exact same SQLite-vs-db.now() timestamp bug in window.py; Round 15 reintroduced the inverse in breaker.py.)
- **Secondary defect if comparison is fixed:** revert_stale_probes never checks whether a runs row is currently running for that subject. Since live runs can take up to 3600s (driver timed out after 3600s, [LIVE], DESIGN-SUMMARY.md), a legitimate >15-minute probe run would be reverted to gated mid-flight; if it then fails, is_probing(

**NOTE: the markdown read above is TRUNCATED** (it returned 4992 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.