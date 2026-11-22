# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

1. Q1 — Does the breaker key on what actually fails?
Verdict: defective
The lines it rests on:
subject_for() — # SECTION F3-JOIN / # FILE: holon/execution/breaker.py (lines 201,248) (lines 201–222)
record_run_outcome() — # SECTION F3-JOIN / # FILE: holon/execution/breaker.py (lines 201,248) (lines 225–247)
subject_key() — # SECTION F1-KEY / # FILE: holon/execution/breaker.py (lines 42,94) (lines 42–53)
_record_automation_outcome() — # SECTION F4-CLOSE / # FILE: holon/execution/work.py (lines 594,667) (lines 628–667, specifically lines 645–647 and 660–667)
measured_writes(), _token_summary(), runs_summary() — # SECTION F7-DOSSIER / # FILE: holon/execution/dossier.py (lines 53,180) (lines 53–141)
# SECTION B-EVIDENCE (B2, B3) and # SECTION F9-MEASURED / # FILE: research/audits/context-pack-2026-11-21-automation-implementation/census.json (lines 1,124)
Audit & Consequence:
Recurring operations (template:) work only for _fire_recurring children; other shapes map to None or the wrong (ephemeral) key:
subject_for() (breaker.py:209–222) inner-joins tasks t JOIN tasks w ON w.id = t.parent_id. Any standalone/root task (t.parent_id IS NULL), orphan task whose parent work was deleted, or task with an empty/NULL stage returns None (breaker.py:212–216), and record_run_outcome() (breaker.py:237–238) silently drops it.
subject_for() maps to template:<template> only when w.requested_by starts with 'recurring:' (breaker.py:217–221). Any other recurring work — notably the 26 wake schedules and 37 adopted units in automation_lifecycle (# SECTION B-EVIDENCE B2 [LIVE], R7) or child sub-works — falls through to return f"work:{row['work_id']}", stage (breaker.py:222) unless their spawners also write 'recurring:<id>' onto parent works (whether wake/adopted spawners write 'recurring:' is not in evidence; work.py:630, 660 and breaker.py:204 describe 'recurring:' specifically as what _fire_recurring writes). Whenever a new work_id is minted per firing without 'recurring:', the breaker key resets on every firing — reproducing the exact defect the breaker was built to replace.
Furthermore, automation_lifecycle keys operations by sch_... (census.json:13 [LIVE]), while subject_for() keys them by template:tsk_... (census.json:109 [LIVE]). And dossier.py (lines 61–73, 86–95, 111–116) only queries w.requested_by = 'recurring:<ref>' for kind == "template" and t.parent_id = <ref> otherwise, returning zero runs/outputs if queried with operation:sch_..., wake:..., or adopted:....
Wake-schedule dispatches failing before claiming work:
record_run_outcome() (breaker.py:236–247) takes a task_id and is only called from _close_run (work.py:625, 657) after a run row exists. A wake-schedule dispatch that fails before claiming work (such as the 6 crashed dispatches [LIVE], census.json:64) has no run and no task_id for subject_for(). Nowhere in F1–F8 is there any caller constructing schedule: or passing "dispatch" to disposition_for(). Whether an unshown dispatch handler in holon/execution/service.py calls Breaker.record_failure(subject_key("schedule", ...), ...) is not in evidence.
Is employee: ever actually reachable?
Not in the slices in evidence (unreachable from the run/task pipeline). Note also that SUBJECT_KINDS itself (lines 1–41 of breaker.py) is absent from the pack (not in evidence), though # SECTION D-ASK Q1 states it includes employee:. subject_for() never reads employee_id and can only ever return template: or work: (breaker.py:221–222). dossier.py (lines 53–141) likewise treats any non-template subject as t.parent_id = ref. Whether an omitted caller in service.py constructs subject_key("employee", ...) directly is not in evidence.
Hidden defect in B3 (schedules.failure_streak):
# SECTION B-EVIDENCE B3 claims failure_streak = 0 ([LIVE], census.json:70) is "a correct zero, not a dead one" only because no run ended since 2026-11-20. Auditing _record_automation_outcome() (work.py:645–667) disproves that reasoning on two counts: (a) line 645 returns early if self.breaker is None: before updating schedules.failure_streak, so [healing] breaker_enabled = false (B-EVIDENCE B2 [LIVE]) disables failure_streak updates too; (b) lines 660–667 query SELECT requested_by FROM tasks WHERE id=? using run["task_id"] (the child stage task t), not its parent work t.parent_id (w.requested_by) as breaker.py:210 and dossier.py:64 do! Unless stage creation copies w.requested_by onto child stage tasks (not in evidence, and contradicted by breaker.py:196–197, 204–206), failure_streak will remain permanently dead at 0 even after runs close and breaker_enabled is switched on.
Common-path cost (L4): _record_automation_outcome() (work.py:647–660) calls subject_for(self.conn, run["task_id"]) and discards the return value, then record_run_outcome() (breaker.py:236) calls subject_for() a second time, and line 660 queries tasks a third time on the same task_id (plus re-reading runs.failure_class at line 655 when _close_run already holds cls at line 619). It runs in the caller's single SQLite transaction (honouring breaker.py:98–99), so it adds no second DB lock, but executes 3–4 redundant SQL statements on every closed run.
What would change my mind:
Showing the omitted service.py / work.py dispatch and stage-creation code proving that: (a) wake and adopted parent works write requested_by = 'recurring:<id>' and child stage tasks inherit requested_by, (b) pre-claim wake/dispatch failures directly call Breaker.record_failure(subject_key("schedule"|"employee", ...), ...) with boundary "dispatch", and (c) dossier.py is extended beyond template: / t.parent_id.
2. Q2 — Does the phase-boundary classification cover the estate?
Verdict: defective
The lines it rests on:
disposition_for() — # SECTION F1-KEY / # FILE: holon/execution/breaker.py (lines 42,94) (lines 56–88)
record_run_outcome() — # SECTION F3-JOIN / # FILE: holon/execution/breaker.py (lines 201,248) (lines 225–247, specifically line 246)
Breaker.record_failure() — # SECTION F2-STATE / # FILE: holon/execution/breaker.py (lines 95,200) (lines 131–154, specifically line 143)
_close_run() — # SECTION F4-CLOSE / # FILE: holon/execution/work.py (lines 594,667) (lines 594–626, specifically lines 608–622)
runs_summary() — # SECTION F7-DOSSIER / # FILE: holon/execution/dossier.py (lines 53,180) (lines 103–133)
# SECTION B-EVIDENCE (B4) and # SECTION F9-MEASURED / # FILE: research/audits/context-pack-2026-11-21-automation-implementation/census.json (lines 1,124) (lines 71–101)
Audit & Consequence:
"Boundary populated on 100% of attempts" is NOT IN EVIDENCE (and "rubric"/"dispatch"/"verification_efficacy" have zero callers in the slices):
# SECTION B-EVIDENCE B4 claims phase boundary is 100% populated ([UNCONFIRMED]), and breaker.py:60 asserts "the boundary never is [absent]". Neither claim is supported by F1–F9:
_close_run() (work.py:598–622) writes no boundary column to runs.
Breaker.record_failure() (breaker.py:146–153) writes no boundary column to automation_gates.
census.json (F9-MEASURED) contains no boundary counts (failures_by_class only).
Across all code slices F1–F8, record_run_outcome() (breaker.py:246) is the sole caller of disposition_for(), and it hardcodes "execution". Zero callers pass "dispatch", "contract_rubric", or "verification_efficacy" (so "rubric" under R6 is completely unreachable in the slices). Whether service.py or verification modules call disposition_for() with those three boundaries is not in evidence.
Any failure arriving with no boundary (None, "", or an unrecognised string) is not defaulted or captured — disposition_for() (breaker.py:66–68) raises ValueError. And pre-run dispatch failures (6 crashed dispatches [LIVE], census.json:64) bypass _close_run() (work.py:594) entirely.
The retry_budget for NULL/unknown inside "execution" is thrown away:
disposition_for("execution", failure_class) (breaker.py:85–88) carefully distinguishes NULL/"unknown" from "route_timeout"/"deadline"/"no_output", returning ("agent", 1) instead of ("agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)) (breaker.py:83–84) specifically so that the 80% unclassified failures stop after one probe rather than burning three runs (breaker.py:85–87).
Yet record_run_outcome() (breaker.py:246) executes mode, _ = disposition_for("execution", failure_class), discarding the 1, and Breaker.record_failure() (breaker.py:143) checks only n >= vocab.BREAKER_THRESHOLDS[mode]! Because vocab.py is absent from the pack (not in evidence), the exact integer value of BREAKER_THRESHOLDS["agent"] cannot be read, but lines 83–88 prove it exceeds 1 retry — meaning record_run_outcome() silently nullifies the 1-probe cap on NULL/unknown failures!
What happens to the 362 (null) and 253 unknown failures already in the DB (615 / 758 = 81.1% [LIVE]):
They are permanently outside the scheme. _close_run() (work.py:602–622) only classifies transitions out of status == 'running', and record_run_outcome() only runs from _close_run(). No migration (0037/0038 SQL is omitted from the pack, and census.json:71–91 taken after migration 0038 still shows 362 (null) + 253 unknown [LIVE]) or helper reclassifies historical runs rows, and automation_gates has 0 rows ([LIVE], census.json:3). Furthermore, per work.py:610–612, gc deletes closed run directories, destroying logs that lack failure_evidence. dossier.runs_summary() (dossier.py:118–121) will permanently report those 615 historical failures as (none) and unknown.
End-to-end trace of one failure — a script exiting non-zero (L2):
Hop 1 — Recording (_close_run, work.py:594–622): runs.status is set to 'failed', exit_code to e.g. 7 (work.py:598–601). failure.classify_log(log_path) returns "unknown" for a bare script exit (work.py:608, 616–617). Lines 619–620 rewrite cls to "command_error" when cls == "unknown" and driver == "script" and exit_code not in (0, None) (caveat: if classify_log ever returned None instead of "unknown", line 619 would miss it). runs.failure_class is stored as 'command_error' (work.py:621–622).
Hop 2 — Hook & Key (_record_automation_outcome -> subject_for, work.py:645–657, breaker.py:201–222): Missing/blocked hop in live estate: line 645 returns immediately if self.breaker is None (which matches [healing] breaker_enabled = false in # SECTION B-EVIDENCE B2 [LIVE]), halting the trace before any gate row or failure_streak update is written. Assuming breaker is enabled: subject_for() yields ("template:<tsk>", stage) for recurring: parent works, ("work:<wrk>", stage) for non-recurring: works (wrong ephemeral key for wake/adopted if they don't write recurring:), or None if parent_id or stage is missing (dropped hop).
Hop 3 — Boundary & Disposition (record_run_outcome -> disposition_for, breaker.py:246, 79–82): Hardcodes boundary "execution" -> disposition_for("execution", "command_error") returns ("efficacy", 0).
Hop 4 — Gate row (Breaker.record_failure, breaker.py:131–154): record_run_outcome() discards the 0 budget and calls b.record_failure(key, stage, "efficacy", note="failed: command_error") (check_id=None). Assuming vocab.BREAKER_THRESHOLDS["efficacy"] == 1 (unverified — vocab.py is absent from the pack), streak 1 >= 1 writes state='gated', mode='efficacy', streak=1, check_id=NULL.
Hop 5 — Claim block (service.py): Missing from pack (not in evidence). No code slice in F1–F8 shows the claim path checking Breaker.is_gated() / is_probing() or emitting dispatches.why.
Hop 6 — Operator visibility (cmd_lifecycle_gates, cli.py:2360–2374): Prints efficacy <subject_key> <stage> streak=1, reason: failed: command_error, and re-arms when: the Chair releases it (`holon lifecycle release`) (broken CLI hint if stage != "execute", omitting --stage, and subject_key template:tsk_... differs from automation_lifecycle's sch_...).
Hop 7 — Exit path (cmd_lifecycle_release -> record_success / record_failure, cli.py:2380–2388, breaker.py:156–182, 241–247): Because check_id is NULL (and enter_probing has no caller in the slices), only holon lifecycle release <subject_key> --stage <stage> moves state to 'probing'. While 'probing', it vanishes from holon lifecycle gates. On subsequent success, record_success() deletes the row; on subsequent failure, record_run_outcome() calls record_failure() (never record_probe_failure()), setting state='gated', streak=2; if the work is deleted or probe dispatch crashes before _close_run, it stays stuck in 'probing' invisibly forever.
What would change my mind:
Seeing (a) service.py / verification code calling disposition_for() on "dispatch", "contract_rubric", and "verification_efficacy" across 100% of failure paths plus a boundary column/census proving 100% population, (b) record_run_outcome() passing retry_budget to Breaker.record_failure() (or vocab.BREAKER_THRESHOLDS["agent"] == 2 matching 1 retry — though that would contradict line 83's "Not three"), and (c) a backfill job reclassifying the 362 (null) + 253 unknown rows.
3. Q3 — Is the ceiling disarm complete, and is it safe?
Verdict: diverges (with core claim completeness not in evidence in F5-DISARM)
The lines it rests on:
unlimited(), script_spawn_cap() — # SECTION F5-DISARM / # FILE: holon/execution/service.py (lines 4216,4235)
# SECTION A-STATE (R3)
# SECTION B-EVIDENCE (B1, B5, B6.2)
Audit & Consequence:
Code completeness is NOT IN EVIDENCE in F5-DISARM:
# SECTION F5-DISARM (service.py:4216–4235) shows only the definitions of unlimited() and script_spawn_cap(). It omits over_budget(), budget(), _tick_locked(), smoke_blocked(), backed_off(), and [budget.dept.*] override resolution.
Given # SECTION B-EVIDENCE B5 (3 vacuous tests passing without runs in flight [UNCONFIRMED]) and B6.2 (script_spawn_cap() was previously dead code while _tick_locked recomputed the cap inline), the slices in the pack do not prove that over_budget() honours unlimited(), that _tick_locked() now calls script_spawn_cap(), or whether a fourth numeric ceiling (e.g. full/fast lane per-tick spawn caps — 215 full and 1 fast ready stages [LIVE], B1 — global concurrency caps, or [budget.dept.oss-growth] overrides) bypasses unlimited().
Also note script_spawn_cap() (service.py:4231–4233) returns 0 for "no cap". If any caller in the omitted _tick_locked() treats cap == 0 literally as "0 spawns allowed" rather than "unlimited", setting [budget] unlimited = true would halt script-lane spawning completely (80 ready script stages [LIVE]).
Interaction with smoke_blocked() and backed_off():
Because over_budget(), smoke_blocked(), backed_off(), and the dispatches.why builder are absent from F5-DISARM, the exact coupling is not in evidence, creating one of two live failure modes depending on where unlimited() sits:
If unlimited() short-circuits over_budget() before smoke_blocked() / backed_off() are checked inside over_budget(), disarming budgets accidentally disarms smoke-check protection too (community-loo's smoke checks are failing [LIVE], B1).
If smoke_blocked() / backed_off() run separately ("elsewhere"), then disarming budgets leaves work silently or persistently blocked: indeed, # SECTION B-EVIDENCE B1 ([LIVE]) shows 112 dispatches blocked solely by backing off after repeated failures and 1 by smoke checks (and all 173 refusals carry …backing off), while F8-SURFACE (cli.py:2362–2363) only surfaces breaker gates — nothing in cli.py explains smoke_blocked()/backed_off() refusals if dispatches.why doesn't report them separately from over_budget().
Live estate diverges from R3 (# SECTION A-STATE):
R3 requires "no run ceiling and no active budget enforcement". Yet # SECTION B-EVIDENCE B1 ([LIVE]) records 60 budget-ceiling refusals today (24 for freelance-agency at 40/40, 24 for career-pipeline at 40/40, 12 for executive at 12/12) plus 112 backoff refusals (173 total refusals vs 4 dispatches, 0 runs completing). Either [budget] unlimited is still false in the live config (omitted from the pack) or over_budget() is not honouring it; either way, R3 is not active in production.
What would change my mind:
Seeing over_budget(), _tick_locked(), smoke_blocked(), backed_off(), and live config [budget] in service.py showing: (a) unlimited() disarms only the numeric ceilings (including any full/fast/dept/global caps) without bypassing smoke_blocked(), (b) _tick_locked() calls script_spawn_cap() and treats 0 as unbounded, (c) smoke_blocked() always populates dispatches.why, and (d) live dispatches.why shows 0 daily-ceiling refusals.
4. Q4 — Can an automation still get permanently stuck?
Verdict: defective
The lines it rests on:
Breaker.gated_subjects(), list_gates(), record_failure(), record_success(), enter_probing(), release(), record_probe_failure() — # SECTION F2-STATE / # FILE: holon/execution/breaker.py (lines 95,200) (lines 114–192)
record_run_outcome() — # SECTION F3-JOIN / # FILE: holon/execution/breaker.py (lines 201,248) (lines 225–247)
cmd_lifecycle_gates(), cmd_lifecycle_release() — # SECTION F8-SURFACE / # FILE: holon/cli.py (lines 2360,2389)
# SECTION F9-MEASURED / # FILE: research/audits/context-pack-2026-11-21-automation-implementation/census.json (lines 1,124) (line 64)
Audit & Consequence:
Yes. Multiple realistic sequences leave a subject gated or probing with no operator-visible way out via the CLI/API:
Sequence 1 — Stuck & invisible in 'probing' (probe never closes, or work deleted):
Subject enters state='gated', then Chair runs holon lifecycle release (cli.py:2380–2388) -> Breaker.release() (breaker.py:175–182) sets state='probing'.
Before _close_run reaches succeeded/failed/timeout, the probe work/task is deleted or cancelled, OR the dispatch crashes before creating/closing a run (6 crashed dispatches [LIVE], census.json:64).
Result: the row stays in state='probing' permanently. holon lifecycle gates calls b.gated_subjects() (cli.py:2367, breaker.py:122–124), which queries WHERE state='gated', so 'probing' rows are completely invisible ("nothing is gated"). Breaker.list_gates() (breaker.py:126–128) has no CLI command in F8-SURFACE. Both release() (breaker.py:177) and enter_probing() (breaker.py:166) check if not self.is_gated(subject, stage): return False, rejecting 'probing' rows, and there is no delete/reset/clear gate command.
Sequence 2 — Gate row whose work has been deleted:
A work:<work_id> gate (or defunct template:) has no foreign-key cascade or cleanup hook in F2-STATE/F6-LIFECYCLE. While state='gated', deleting the work leaves the gate stranded; running holon lifecycle release transitions it to state='probing', where no run can ever execute or call record_success() (breaker.py:156–158, the only DELETE), permanently sticking and hiding the row.
Sequence 3 — check_id never passes + operator asleep + failed probe wipes check_id:
There is no caller of enter_probing() anywhere in F1–F8, and record_run_outcome() (breaker.py:247) passes check_id=None. While the operator is asleep, "Time is not a repair" (breaker.py:164) means even transient operational/efficacy glitches (retry_budget = 0, breaker.py:69–70, 73–74, 77–82) stay locked until the Chair wakes up — and a check_id that never passes blocks automated re-entry indefinitely. Worse, if the Chair releases a check-bound gate and the probe fails, record_run_outcome() calls b.record_failure(..., check_id=None) (breaker.py:247) instead of b.record_probe_failure() (breaker.py:184–192, which has zero callers in the pack), overwriting check_id with NULL via ON CONFLICT DO UPDATE SET ... check_id=excluded.check_id (breaker.py:149–151).
Sequence 4 — Non-execute stage UX / ID mismatch:
cmd_lifecycle_gates (cli.py:2372) tells the operator to run literally `holon lifecycle release` omitting --stage {r['stage']}, while cmd_lifecycle_release defaults --stage to "execute" (cli.py:2380). Running the printed hint on any non-execute stage fails ("not gated at execute"); passing --stage <stage> explicitly does work, provided the operator also translates automation_lifecycle's sch_... ID to template:tsk_.... (Note: whether @command commits k.wconn when mutates=False is omitted is not in evidence from F8-SURFACE.)
What would change my mind:
Seeing (a) holon lifecycle gates exposing 'probing' rows via list_gates() plus a clear/reset CLI command and work-deletion gate cleanup, (b) record_run_outcome() calling record_probe_failure() when b.is_probing(key, stage) so check_id and streak semantics are preserved, and (c) active enter_probing() wiring in service.py / checks.
5. Q5 — What does this design still get wrong that its own tests cannot see?
Verdict: defective
The lines it rests on:
# SECTION B-EVIDENCE (B1, B2, B3, B5, B6) & # SECTION F9-MEASURED (census.json)
disposition_for(), subject_for(), record_run_outcome() — # SECTION F1-KEY / # SECTION F3-JOIN / # FILE: holon/execution/breaker.py (lines 85–88, 217–222, 246–247)
_record_automation_outcome() — # SECTION F4-CLOSE / # FILE: holon/execution/work.py (lines 594,667) (lines 645–667)
Breaker.gated_subjects(), release(), record_probe_failure() — # SECTION F2-STATE / # FILE: holon/execution/breaker.py (lines 122–124, 175–192)
Lifecycle.set_state(), set_dossier() — # SECTION F6-LIFECYCLE / # FILE: holon/execution/lifecycle.py (lines 60,154) (lines 110–153)
_token_summary(), regression_probe() — # SECTION F7-DOSSIER / # FILE: holon/execution/dossier.py (lines 53,180) (lines 83–100, 143–180)
cmd_lifecycle_gates(), cmd_lifecycle_release() — # SECTION F8-SURFACE / # FILE: holon/cli.py (lines 2360,2389)
Audit & Consequence (separating "not covered" from "wrong", L3):
Note: test files (test_breaker.py, test_lifecycle.py, test_dossier.py, test_unlimited.py) are not included in the pack, so 304 tests / 1,109 lines / "every mutation caught" (# SECTION A-STATE, # SECTION B-EVIDENCE B5) are [UNCONFIRMED] claims from the pack. What is wrong (not merely uncovered) when placed against the live estate (296 ready stages, 217 open works, 173 refusals / 4 dispatches / 0 completed runs [LIVE]):
Wrong (not merely uncovered):
Live production throughput is still frozen (173 refusals vs 4 dispatches, 112 pure backed_off() refusals, 60 daily budget refusals, 0 completed runs [LIVE]), because legacy backed_off() and active budget ceilings still control dispatch while [healing] breaker_enabled = false disables both automation_gates and _record_automation_outcome's failure_streak write (work.py:645).
record_run_outcome() (breaker.py:246) throws away disposition_for()'s retry_budget = 1 for NULL/unknown (615/758 = 81.1% of live failures [LIVE]), work.py:660 queries requested_by on the child stage task instead of the parent work (keeping schedules.failure_streak dead at 0), and subject_for() / dossier.py ignore non-recurring: wake (26) and adopted (37) units ([LIVE]).
'probing' gates vanish from holon lifecycle gates and cannot be un-stuck on work deletion or dispatch crash (breaker.py:122–124, 177, cli.py:2367, 2384), while record_run_outcome() never calls record_probe_failure() and wipes check_id (breaker.py:247).
Two R4/R5 governance defects in lifecycle.py and dossier.py (L5): Lifecycle.set_state() (lifecycle.py:110) sets actor: str = CHAIR as the default parameter, so any caller invoking set_state(kind, ref, "production") without explicitly passing actor=... impersonates the Chair and bypasses the R4 guard; set_dossier() is uncoupled from the flip (lifecycle.py:135–150); _token_summary() (dossier.py:86–100) uses count(*) instead of counting non-null usage rows, falsely setting "known": True for runs with NULL token telemetry (1,068 of 1,074 runs per dossier.py:77); and regression_probe() (dossier.py:163–177) checks identical only on stdout (ignoring differing exit_codes, stderr, and filesystem/DB side-effects without isolating state between the two runs).
Not covered / not in evidence (cannot be confirmed wrong from slices alone): service.py's over_budget(), _tick_locked(), smoke_blocked(), backed_off(), claim-path breaker check, and 0037/0038 SQL schemas.
What would change my mind:
Post-activation live telemetry (unlimited = true, breaker_enabled = true) demonstrating ready stages draining without legacy backed_off() lockups, schedules.failure_streak incrementing on stage failures, NULL/unknown halting after 1 probe, and zero rows orphaned in state='probing'.
6. The three highest-value things this implementation still gets wrong (ranked)
1. The live estate remains throttled to zero completed runs by the legacy backed_off() ladder and active [budget] ceilings — while breaker_enabled = false bypasses the breaker and failure_streak, and service.py enforcement wiring is unverified
Anchors: # SECTION B-EVIDENCE (B1, B2, B5, B6.2), # SECTION F9-MEASURED (census.json lines 3, 53–66), # SECTION F4-CLOSE (holon/execution/work.py:645), # SECTION F5-DISARM (holon/execution/service.py:4216–4235), # SECTION A-STATE (R3, R6).
Why tests miss it & what it does in production: Scratch tests run on empty DBs with explicit config overrides (including 3 vacuous unlimited tests noted in B5 and an uncalled script_spawn_cap() noted in B6.2). In production (2026-11-21T02:05Z [LIVE]), 173 of 177 dispatches were refused, 0 runs are in flight, 0 runs ended today, and 296 ready stages sit stranded across 217 open works: 60 refusals came from active daily ceilings (violating R3) and 112 came solely from the work it could claim is backing off after repeated failures (class-blind ladder, violating R6, with …backing off appearing in all 173 refusals). Meanwhile [healing] breaker_enabled = false keeps automation_gates at 0 rows and causes _record_automation_outcome() (work.py:645) to return before updating schedules.failure_streak. Even after turning [budget] unlimited = true and breaker_enabled = true on, if backed_off() remains active on the claim path in service.py (omitted from F5-DISARM), existing backoff on the 217 open works will continue starving the 296 ready stages regardless of the breaker.
Observation that would settle it: Read [budget] unlimited, [healing] breaker_enabled, and over_budget() / _tick_locked() / claim gating in holon/execution/service.py, then enable unlimited = true and breaker_enabled = true for one heartbeat and tally dispatches.why: if the 60 daily-ceiling refusals vanish while backing off after repeated failures continues refusing the 296 ready stages (or script spawns stay capped / 0), legacy backed_off() or unhooked unlimited()/script_spawn_cap() is actively blocking production.
2. Breaker retry budgets are truncated on 81.1% of failures (NULL/unknown), schedules.failure_streak queries the child stage task instead of the parent work, and wake/adopted automations are un-keyed across firings and invisible to dossier.py
Anchors: # SECTION F1-KEY (holon/execution/breaker.py:85–88), # SECTION F3-JOIN (holon/execution/breaker.py:217–222, 246), # SECTION F4-CLOSE (holon/execution/work.py:660–667), # SECTION F7-DOSSIER (holon/execution/dossier.py:61–121), # SECTION F9-MEASURED (census.json lines 10–45, 71–101), # SECTION B-EVIDENCE (B2, B3).
Why tests miss it & what it does in production: Unit tests pass synthetic failure_class values (command_error, permission) or flat task rows and don't verify BREAKER_THRESHOLDS["agent"] end-to-end across wake/adopted lifecycles. In production, once the breaker is enabled:
record_run_outcome() (breaker.py:246) discards disposition_for()'s retry_budget = 1 (mode, _ = ...) so Breaker.record_failure() (breaker.py:143) applies BREAKER_THRESHOLDS["agent"] to NULL/unknown (362 + 253 = 615 of 758 failed+timeout runs = 81.1% [LIVE]), multiplying unclassified failure retries instead of stopping after 1 probe (breaker.py:85–87).
_record_automation_outcome() (work.py:660–667) queries tasks.requested_by on run["task_id"] (stage task t) rather than t.parent_id (work w, where _fire_recurring stores recurring:<template_id> per breaker.py:204–211), keeping schedules.failure_streak stuck at 0 even when runs fail and close (contradicting B3's "correct zero" claim).
subject_for() (breaker.py:217–222) and dossier.py (lines 61–121) only aggregate w.requested_by = 'recurring:<tsk_...>', so the 26 wake and 37 adopted units (50.4% of automation_lifecycle [LIVE]) fall back to per-firing work:<work_id> keys (resetting streaks on every firing) and operation:sch_... IDs produce 0-run dossiers.
Observation that would settle it: (a) Run record_run_outcome() twice on a recurring: stage task with failure_class=None (checking whether state is still 'retrying' rather than 'gated'); (b) query work.db for SELECT count(*) FROM tasks WHERE parent_id IS NOT NULL AND requested_by LIKE 'recurring:%' and SELECT DISTINCT requested_by FROM tasks WHERE id IN (SELECT parent_id FROM tasks WHERE stage IS NOT NULL) to confirm whether stage tasks lack recurring: and how wake/adopted works set requested_by; and (c) close one failed recurring stage run with breaker_enabled=true and check whether schedules.failure_streak stays 0.
3. Gates released to 'probing' become permanently invisible and unrecoverable on work deletion or dispatch crash, failed probes wipe check_id, and Lifecycle / dossier allow unguarded or mismeasured testing → production promotion
Anchors: # SECTION F2-STATE (holon/execution/breaker.py:122–128, 149–151, 166–192), # SECTION F3-JOIN (breaker.py:247), # SECTION F8-SURFACE (holon/cli.py:2367, 2372, 2380–2386), # SECTION F6-LIFECYCLE (holon/execution/lifecycle.py:110, 135–153), # SECTION F7-DOSSIER (holon/execution/dossier.py:86–100, 163–177), # SECTION F9-MEASURED (census.json:64).
Why tests miss it & what it does in production: Scratch tests exercise gated -> probing -> succeeded or call record_probe_failure() directly without simulating work deletion, crashed dispatches (6 all-time [LIVE]), missing actor arguments, or NULL-token runs. In production:
Any gate moved to state='probing' whose work is deleted or whose probe dispatch crashes before _close_run() disappears from holon lifecycle gates (gated_subjects() filters state='gated'), is rejected by release()/enter_probing() (is_gated() is False), and has no CLI list_gates or clear path — permanently locking the subject out with zero operator visibility.
Probe failures route through record_run_outcome() -> record_failure(..., check_id=None) rather than record_probe_failure(), erasing any bound check_id to NULL (breaker.py:149–151, 247), while enter_probing() has no caller in the slices.
Lifecycle.set_state() defaults actor: str = CHAIR (lifecycle.py:110), allowing any caller that omits actor to promote testing → production without Chair authorization (R4) or an attached dossier (lifecycle.py:135–150), while _token_summary() (dossier.py:86–100) reports known=True via count(*) even when token columns are NULL (1,068 of 1,074 runs per dossier.py:77) and regression_probe() (dossier.py:163–177) marks runs identical=True when stdout matches despite differing exit_codes or side effects (R5).
Observation that would settle it: On a scratch or staging DB, release one gate with holon lifecycle release, delete its pending work (or simulate a pre-run dispatch crash), and run holon lifecycle gates followed by holon lifecycle release: gates outputs "nothing is gated", release exits "is not gated", while SELECT * FROM automation_gates WHERE state='probing' shows the stranded row. Simultaneously inspect Lifecycle.set_state("operation", ref, "production") without actor= and _token_summary() on a NULL-token run in work.db to confirm the unguarded Chair default and false "known": True report.

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Implementation Design Audit Review

76,026  tokens

 User 7:42 AM

# Reviewer prompt — does the implementation honour the recommendation?

You are reviewing an **implementation against its own design recommendation**. A previous round of
this review recommended a design for a failure-handling and autonomy subsystem. Five pieces of code
have since been written. Your job is to say whether the code does what the recommendation said, and
where it does not, what the consequence is.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** B-EVIDENCE states what the
implementation changed and what the live estate looks like; check it against the code slices in
F1–F9 rather than accepting it. Where a claim is unsupported by the artefacts, say so plainly —
**"not in evidence" is a valid and useful answer**, and a claim the pack makes that the code does
not support is exactly what this round exists to find.

The Chair's seven rulings (A-STATE, R1–R7) are **settled**. A recommendation that contradicts one of
them is a finding about the ruling, not about the code — say so explicitly if that is what you mean.

## The five questions

**Q1 — Does the breaker key on what actually fails?** The recommendation was to key on the SUBJECT,
because recurring work gets a new parent_id on every firing and a work-keyed counter therefore
resets forever. Trace whether every task shape reaches the right subject, and what happens to a
dispatch that fails before it claims work.

**Q2 — Does the phase-boundary classification cover the estate?** The claim is that a boundary is
populated on 100% of attempts while failure_class is NULL or unknown on 80%. Check that claim
against the code: which callers pass which boundary, and what happens to failures arriving with none.
There are **362 NULL and 253 unknown** failures already in the database — say whether anything
reclassifies them or whether they are permanently outside the scheme.

**Q3 — Is the ceiling disarm complete, and is it safe?** unlimited() short-circuits the three
department ceilings and the per-tick spawn bound. Look for a ceiling the switch does not reach, and
for a state where budgets are disarmed but something else still blocks work with nothing explaining
why.

**Q4 — Can an automation still get permanently stuck?** There is a release path (a passing check_id,
or a Chair release into one probe run). Name a sequence of events that leaves a subject gated with
**no** operator-visible way out. Consider the operator who is asleep, the check_id that never
passes, a gate whose stage is not execute, and a gate row whose work has been deleted.

**Q5 — What does this still get wrong that its own tests cannot see?** The suite is green and every
mutation tested has been caught. The live estate has **296 ready stages, 217 open works**, and a
refusal profile dominated by backoff. Name the three highest-value things that would still be wrong
after a full test pass, and for each, the observation that would settle it. A finding of the form
"the tests do not cover X" is only useful if you also say what X does in production.

## What to return

Five numbered sections, one per question: **verdict** (faithful / diverges / defective), **the line
it rests on**, **the consequence**, **what would change your mind**. Then a sixth section: **the three
highest-value things this implementation still gets wrong**, ranked, each with the observation that
would settle it.

Answer only from the pack. Every question turns on this repository's own code and measurements; an
answer from outside would audit a system you were not sent. If you need a fact the pack does not
carry, name the fact and say what it would change.

One thing worth your attention, offered as evidence rather than as a conclusion: the live estate
shows **173 refusals today against 4 dispatches**, with **112 of those refusals naming backoff** and
**zero runs completing**. If the implementation is working as designed, that is the design working.
If it is not, that is the finding. The pack gives you both the code and the numbers to decide which.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-21-automation-implementation

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: # SECTION <NAME> or # FILE: <path> (lines a,b). A finding that rests on a figure
must name its anchor and keep the figure's evidence class ([LIVE], [CERT], [IN-SAMPLE],
[PRIOR], [UNCONFIRMED]). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumptio

**NOTE: the markdown read above is TRUNCATED** (it returned 4972 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.