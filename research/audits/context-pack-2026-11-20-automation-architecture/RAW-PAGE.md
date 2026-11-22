# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Armed as shipped, the kernel cannot autonomously advance any work item through its research → shape → plan → approve → execute (agent) → verify → retro pipeline—including its own self-healing and evolution work—because _tick_locked (# FILE: holon/execution/service.py (lines 3385,3395)) only sweeps stage='execute' AND lane='script' and forces every agent stage through static (employee_id, stage) wake crons whose own doctor guard (# FILE: holon/integrity/doctor.py (lines 1621,1625)) skips clock-less employees under a false premise. Worse, arming the 2-minute heartbeat right now executes a live, uncommitted, concurrently mutated working tree (51 dirty/untracked paths, an untracked variation/ package written mid-round, 6 lint errors / 226 warnings [LIVE]) via bin/holon, guaranteeing immediate code.dirty and rubric incident storms (doctor_every_min=30, lint_every_min=30) while silent error paths (automations.reconcile_if_due except Exception: pass, approved is None auto-disables, and unvalidated steps[] DAGs) mask broken automation.
Q1 — Bottlenecks
1. Single 2-minute heartbeat (holon tick) across both tiers
Anchors: # SECTION B-ASK (Q1.1), # SECTION A-DELTA, # SECTION E-HEARTBEAT (# FILE: holon/execution/service.py (lines 3307,3406)), # SECTION E-AUTOMATION (automations.py:288-308), # SECTION D-EVIDENCE (D3, D6).
Population & basis: 2 minutes systemd timer interval (premise in # SECTION B-ASK Q1.1; unit definition [NOT-IN-EVIDENCE]); 15 loops in triggers() ([LIVE], service.py:4480-4501, D5); 87 kernel schedules (# SECTION A-DELTA, basis/currency [NOT-IN-EVIDENCE]); _lint_health historical timing 34s -> over ten minutes ([PRIOR]/[UNCONFIRMED], comment at service.py:5188-5189, population/hardware basis missing); actual tick runtime and queue depth [NOT-IN-EVIDENCE] (D6).
What queues behind it: Every periodic and reactive action in both scheduling tiers—_salvage(), automations.reconcile_if_due(self), sweep_leases(), sweep_orphans(), all 15 triggers(), notify(), _deliver(), schedules.take_due(), held_checks(), and the script-lane ready sweep—runs under _tick_locked's single mutex (service.py:3307-3405).
Load vs. design: Primarily design—every stage transition waits in [0, 120s] polling quanta even when prior work completes immediately, and triggers() + OS-tier probes hold the lock synchronously ahead of schedule dispatch. Becomes load when tick wall-clock duration exceeds 120s (causing lock contention and skipped intervals).
Measurement to distinguish: Measure (a) per-phase wall-clock time inside _tick_locked (_salvage, reconcile_if_due, each of the 15 triggers(), take_due, script sweep) and (b) dispatch latency (dispatched_at - max(ready_at, scheduled_for)). If tick duration << 120s while dispatch latency clusters uniformly in [0, 120s], the bottleneck is design; if tick duration approaches/exceeds 120s or lock-wait > 0, it is load.
Falsifier: Observing sub-second end-to-end stage latency via an event-driven wake bypassing the 2-minute timer (disproving design latency), or observing zero lock wait and < 5s p99 tick runtime under peak schedule count (disproving live load saturation).
Verdicts:
Your finding, verified against the pack: Confirmed (service.py:3307-3405, D3): all heartbeat dispatch and reconciliation sits inside _tick_locked on a 2-minute timer, and tick queue depth is [NOT-IN-EVIDENCE] (D6).
My finding, prompted by yours: schedules.take_due() advances next_run_at in its own transaction before dispatch completes (service.py:3337-3339), and _fire_recurring(s) executes synchronously even in foreground=False (service.py:3333-3343 has no if foreground: branch). Thus, a slow pre-dispatch trigger or mid-tick failure silently consumes schedule windows whose next_run_at already moved forward.
Unknown / not in evidence: Live _tick_locked runtime, lock-wait time, systemd timer OnUnitActiveSec vs OnCalendar drift behavior, and automations.reconcile() probe latency.
2. Single ready-stage SQL sweep restricted to lane='script'
Anchors: # SECTION D-EVIDENCE (D3), # SECTION E-HEARTBEAT (service.py:3385-3395), # SECTION E-MISSED (doctor.py:1580-1582).
Population & basis: ready_sweeps_by_lane = ['script'] ([LIVE], service.py:3385-3386, D3); historical live snapshot 883 of 2,106 ready stages orphaned ([PRIOR], measured 2026-11-14, service.py:3323-3324); 39 research nodes and 22 plan nodes sitting ready ([PRIOR], measured 2026-11-12, doctor.py:1580-1582). Current live ready counts [NOT-IN-EVIDENCE] (D6).
What queues behind it: Two distinct queues: (i) all status='ready' AND stage='execute' AND lane='script' tasks queue behind one ORDER BY priority, created_at loop (service.py:3385-3395), and (ii) every status='ready' task where lane != 'script' OR stage != 'execute' queues indefinitely outside the sweep altogether.
Load vs. design: Design for all non-script/non-execute stages (excluded by the SQL WHERE clause) and for foreground=True serial execution (service.py:3389-3390); load only if non-backed-off script ready tasks saturate host execution or SQLite writes.
Measurement to distinguish: Query SELECT lane, stage, COUNT(*), MAX(now - created_at) FROM tasks WHERE status='ready' GROUP BY lane, stage. If lane='script', stage='execute' drains within 1 tick while other (lane, stage) buckets grow older across hours/days, it is design; if lane='script', stage='execute' remains backed up despite not being in backed_off(), it is load.
Falsifier: Observing lane='agent' or stage != 'execute' ready tasks transitioning to running without a matching wake schedule or manual holon dispatch.
Verdicts:
Your finding, verified against the pack: Verified (service.py:3385-3386, D3): _tick_locked contains exactly one status='ready' SQL sweep, restricted to stage='execute' AND lane='script'.
My finding, prompted by yours: Unlike dispatch() (service.py:3349-3350), the lane='script' loop has no LIMIT, no concurrency cap, and no department budget check (service.py:3385-3395). When foreground=False, N ready script tasks spawn N simultaneous holon run-script child processes in one tick, pushing unbounded load directly onto the SQLite single writer.
Unknown / not in evidence: Live ready-stage counts by (lane, stage) (D6), backed_off() implementation, and run_script() internal concurrency controls.
3. SQLite single writer + hash-chained event log (Work._set)
Anchors: # SECTION C-LAW (Laws 3, 4), # SECTION E-HEARTBEAT (service.py:3542-3578), # SECTION D-EVIDENCE (D6).
Population & basis: Queue depth behind SQLite writer [NOT-IN-EVIDENCE] (D6); write_txn retry/timeout settings [NOT-IN-EVIDENCE].
What queues behind it: Every mutation across wconn—both _tick_locked itself (sweep_leases, sweep_orphans, 15 triggers(), take_due, instantiate_recurring, begin_dispatch, settings) and every spawned child (_spawn_dispatch, post-execute, run-script) calling Work._set and record_dispatch. Because Work._set appends a globally hash-chained event (C-LAW Law 4), commits cannot be sharded per work item and must serialize on the tail hash of events.
Load vs. design: Design serialization (single-writer DB + linear global event hash chain + tick-boundary spawn bursts) that manifests as load contention (SQLITE_BUSY / lock wait) whenever spawned children overlap with each other or the next _tick_locked.
Measurement to distinguish: Instrument write_txn lock-acquire latency (p95, max), SQLITE_BUSY count, and error writes to runtime/dispatch.log. Near-zero lock-wait (< 5ms) with 0 SQLITE_BUSY under peak child spawns indicates purely a latent design ceiling; dispatch.log errors or > 100ms lock-wait spikes at tick boundaries indicate active load contention.
Falsifier: Zero SQLITE_BUSY errors and < 5ms write_txn p99 wait under maximum concurrent child spawns overlapping _tick_locked; or Work._set hash-chaining per-work instead of globally (would disprove global chain serialization, though B-ASK Q1.3 states global previous-hash chaining).
Verdicts:
Your finding, verified against the pack: Verified (C-LAW Laws 3 & 4; write_txn(self.wconn) across service.py); actual contention metrics are [NOT-IN-EVIDENCE] (D6).
My finding, prompted by yours: begin_dispatch (service.py:3547-3566) catches sqlite3.Error when INSERT INTO dispatches fails and falls back to self.work._event(...) inside except Exception: pass—writing to the exact same wconn SQLite database that just failed! Under SQLite lock contention or disk exhaustion, the fallback silently fails too and degrades to dispatch.log (which lines 3549-3553 identify as having no consumer), while record_dispatch (service.py:3576) does not even attempt _event.
Unknown / not in evidence: SQLite journal_mode (WAL vs rollback), busy_timeout, write_txn isolation level, and Work._set source code.
4. Scheduler cooldown (open-work skip, failure_streak unchanged)
Anchors: # SECTION B-ASK (Q1.4), # SECTION E-HEARTBEAT (service.py:3333-3343, 3520-3525), # SECTION C-LAW (schedule_failures_for_incident=3).
Population & basis: schedule_failures_for_incident = 3 ([CERT], C-LAW); live recurring skip counts and vocab.TERMINAL list [NOT-IN-EVIDENCE].
What queues behind it: Every subsequent cron window for a recurring template (requested_by = f"recurring:{plan['id']}") queues behind the open non-terminal work prev[0] (service.py:3520-3524). Because failure_streak is not incremented, a permanently stalled prev[0] (e.g., stuck in an un-woken agent stage per Q3 or awaiting approve) halts that recurring job indefinitely without opening a schedule-failure incident.
Load vs. design: Load (intended backpressure) when prev[0] is actively leased/running longer than the cron interval; design deadlock when prev[0] sits unclaimed in ready/open with 0 active leases (since sweep_leases() only expires active leases, not idle ready stages).
Measurement to distinguish: Measure age (now - prev.created_at and now - last_event_at) and (status, stage, lane, has_active_lease) of every blocking prev[0]. Active lease with completion < 3x cron interval = load; unclaimed ready/open age >> cron interval = design deadlock.
Falsifier: Observing an incident or auto-timeout clearing an unleased prev[0] stuck in ready/approve within one lease window.
Verdicts:
Your finding, verified against the pack: Verified (service.py:3520-3525, C-LAW): recurring schedules skip when any non-terminal work for recurring:{plan['id']} exists, leaving failure_streak untouched (_tick_locked executes continue at line 3337 without calling record_outcome).
My finding, prompted by yours: Notice service.py:3522-3524 does log self.work._event("schedule", s["id"], ..., f"skipped: {prev[0]} from the last firing is open", actor="kernel") (directly relevant to Q5's "(no event)" claim!), and because _tick_locked at line 3336 skips record_outcome, a recurring schedule blocked by a hung approve or Q3-unreachable stage neither fails (failure_streak=0) nor escalates via lease_expiries_for_incident=2 or run_failures_for_incident=3.
Unknown / not in evidence: Whether lines 3407-3466 inside _fire_recurring call record_outcome earlier, and exact contents of vocab.TERMINAL.
Unstated bottleneck (not listed in Q1)
Anchors: # SECTION E-HEARTBEAT (service.py:3310-3332, 3330), # SECTION E-INCIDENT (service.py:4466-4503), # SECTION E-EVOLUTION (service.py:5188-5190), # SECTION D-EVIDENCE (D4).
Finding: Synchronous pre-dispatch diagnostic/audit/reconciliation execution inside _tick_locked (reconcile_if_due + all 15 triggers()) ahead of schedules.take_due() and ready sweeps (service.py:3310-3332)—(amplified upstream of approve stages by notify(); _deliver() where fresh $HOLON_HOME reports telegram.buttons error, D4).
Population & basis: 15 trigger loops ([LIVE], D5); _lint_health previously regressed 34s -> over ten minutes ([PRIOR]/[UNCONFIRMED], service.py:5188-5189); live triggers() + reconcile_if_due() durations [NOT-IN-EVIDENCE] (D6).
What queues behind it: Every due schedule (take_due()), held_checks(), and script ready task queues behind _salvage(), host systemctl/crontab probes (reconcile_if_due), doctor (1,070 lines / 88 checks), lint, backup, and dept_retros under the tick lock—even in foreground=False async mode.
Load vs. design: Design ordering inside _tick_locked (audits/backups hold the dispatch mutex ahead of child spawning); manifests as load whenever doctor/lint/backup duration spikes.
Measurement: Log t_before_triggers, t_before_take_due, and per-trigger elapsed seconds; compare against 120s heartbeat period.
Falsifier: Moving triggers()/reconcile_if_due after take_due() or off the dispatch lock, or measuring p99(reconcile + triggers) < 2s under full production data.
Verdict: My finding, prompted by yours (the pack lists the 2-min heartbeat in Q1.1 and the 34s -> >10m regression at service.py:5188, without connecting that _tick_locked places reconcile_if_due and all 15 triggers() before take_due() under one lock).
Q2 — Redundancies and fragmentation
1. doctor.run() (1,070 lines, 88 checks) vs. holon lint vs. runtime gates (service.py)
Anchors: # SECTION D-EVIDENCE (D2, D4), # SECTION E-DOCTOR (doctor.py:1358-1383), # SECTION E-MISSED (doctor.py:1577-1650), # SECTION E-INCIDENT (service.py:4482-4496).
Population & basis: doctor.run() = 1,070 lines out of 1,899 total lines in doctor.py ([LIVE], AST walk, D2); 88 check IDs (52 error, 38 warning in source — note
52
+
38
=
90
≠
88
52+38=90

=88
, indicating either 2 check IDs emit both severities across multiple add() sites—as seen with schedule.nowake having two add("error", ...) calls at doctor.py:1612, 1644—or a census counting nuance; exact reconciliation [NOT-IN-EVIDENCE]).
Protective vs. parasitic:
Between doctor's schedule.dead (doctor.py:1358-1383), lint's ref.command, and _fire_recurring's _command_resolves (service.py:3482):
Protective as separate phase observers: lint checks static repo specs; doctor checks live DB/host $PATH every 30 min (doctor_every_min=30) ahead of cron fire so broken schedules don't waste a firing (doctor.py:1359-1363); _fire_recurring blocks execution if a binary vanishes between 30-min doctor passes. Merging away _fire_recurring exposes the 30-min gap; merging away doctor delays detection until cron due time.
Parasitic in predicate/query implementation: doctor.py:1365-1376 writes its own SQL LEFT JOIN outputs o ON o.task_id = p.id and json.loads(body_raw).get("command"), whereas service.py:3478-3482 calls self.work.approved_plan(source["id"]) and self._command_resolves(cmd) (note service.py:102-106 says command_resolves was made module-level for doctor because doctor has no Kernel, yet _fire_recurring calls self._command_resolves(cmd)!). Already drifted: doctor.py doesn't verify approve='done' while _fire_recurring did (service.py:3470-3477 admits _fire_recurring's own query was unreachable for an entire earlier lifecycle!).
Within doctor.run() (1,070 lines): Not two copies, but monolithic coupling lacking per-check exception containment (doctor.py:1358-1650 has no try/except around individual checks—unlike triggers() at service.py:4468-4484). One uncaught error in check #k aborts checks #k+1..88.
Falsifier: Finding per-check try/except wrappers in unquoted lines of doctor.run(), or showing doctor.py and service.py call a single shared approved_operation_commands() helper, or proving self._command_resolves doesn't exist/delegate differently.
Verdicts:
Your finding, verified against the pack: Verified (doctor.run() is 1,070 lines / 88 checks [LIVE]; schedule.dead and _fire_recurring both check command_resolves).
My finding, prompted by yours: (1) 52 + 38 = 90 vs 88 check IDs in D2 is unexplained in the pack; (2) doctor.py:1365-1367 queries outputs directly on template_id without checking approve='done', diverging from approved_plan(source["id"]) at service.py:3478; (3) doctor.run() shares mutable state across 1,070 lines without per-check error containment (run() in triggers() has it, doctor.run() does not in quoted slices); (4) service.py:102-106 defines module-level command_resolves "not a method", yet service.py:3482 calls self._command_resolves(cmd).
Unknown / not in evidence: Remaining ~790 unquoted lines of doctor.run(), census_automation.py exact count logic for 52/38/88, lint's ref.command implementation, and Kernel._command_resolves body.
2. Operation steps[] DAG vs. single command resolution pre-flight
Anchors: # SECTION B-ASK (Q2, Q4), # SECTION E-HEARTBEAT (service.py:3481-3489), # SECTION E-DOCTOR (doctor.py:1375-1383), # SECTION E-CONTROL (service.py:102-116).
Population & basis: 1 command field checked (body.get("command")), 0 steps[] fields checked in quoted pre-flights (service.py:3481, doctor.py:1376). Exact steps[] schema and run_script executor [NOT-IN-EVIDENCE].
Protective vs. parasitic: Neither protective redundancy nor duplicate enforcement—this is half-implemented / fragmented enforcement across two operation body formats (command vs steps[]). Even within command, service.py:102-116 (command_resolves) only checks parts[0] (shutil.which or /-path) and optional interpreter script parts[1], failing on shell builtins (cd) or shell syntax. Do not merge away either phase (lint, doctor, _fire_recurring)—unify what they parse into one extractor over both command and steps[].
Falsifier: Finding a steps[] traversal in unquoted service.py, doctor.py, or lint rules.
Verdicts:
Your finding, verified against the pack: Verified on quoted code (service.py:3481 and doctor.py:1376 only inspect body.get("command")).
My finding, prompted by yours: Even if steps[] were added to command_resolves, command_resolves itself (service.py:102-116) only checks naive cmd.split()[0] + parts[1]—so env-var prefixes (FOO=1 cmd), shell builtins (cd), or relative paths without / silently misclassify.
Unknown / not in evidence: Exact steps[] schema in contract.py and step execution in run_script().
3. Prose module map + 783a5b4 vs. live working tree (variation/ package & 51 dirty paths)
Anchors: # SECTION A-DELTA, # SECTION C-LAW ("Verify a change"), # SECTION D-EVIDENCE (D1, D2, D4).
Population & basis: variation.py (1 file, 918 lines at 783a5b4) vs. untracked variation/ (7 files, 1,036 lines, written 20:04 IST 2026-11-20, [LIVE]); 51 dirty/untracked paths; holon lint --strict 5 errors / 106 warnings on git archive HEAD vs. 6 errors / 226 warnings on working tree ([LIVE], D4).
Protective vs. parasitic:
Prose module map vs. disk layout: Purely parasitic drift (variation.py no longer exists on disk, yet docs and 783a5b4 describe it while bin/holon live-imports variation/).
doctor's code.dirty + holon lint: Protective double-check (lint checks static code/records; code.dirty warns that bin/holon runs uncommitted working-tree bytes before commit/CI). Removing code.dirty removes the only live warning that unreviewed concurrent edits (20:04 IST) are active in the heartbeat.
Falsifier: Finding variation/ already tracked in HEAD or documented in docs/, or proving bin/holon imports from an installed wheel rather than the working tree.
Verdicts:
Your finding, verified against the pack: Verified (A-DELTA, D1, D2, D4, C-LAW operational rule).
My finding, prompted by yours: The dirty working tree does not merely change variation—it introduces +1 lint error and +120 lint warnings (106 -> 226) over 783a5b4 (D4), all of which will hit _lint_health (30 min cadence) immediately upon arming.
Unknown / not in evidence: Functional diff of the 7-file variation/ refactor and test suite pass/fail status on it (D6).
4. Additional redundancies / fragmentations in the pack
Two scheduling tiers (schedules vs. adopted_automations) (# SECTION A-DELTA, # SECTION E-AUTOMATION, B-ASK Q4): Protective where OS timers must wake holon tick itself from outside the kernel; parasitic/fragmented where kernel-adjacent tasks live in cron/systemd and require reconcile_if_due + automation.mis-tiered to stay coherent. (Exact automations.py classifier [NOT-IN-EVIDENCE].)
Dispatch logging (dispatches table vs. events vs. dispatch.log) (service.py:3542-3578): Intended as protective fallback (dispatches -> events -> dispatch.log), degraded to parasitic/broken because events uses the same self.wconn DB as dispatches, and record_dispatch skips events completely.
Incomplete-handoff recovery (_salvage() vs. held_checks()) (service.py:3310, 3375-3381): Protective separation of two handoff gaps (expired leases with disk results vs. self-handed agent results), though exact boundary overlap is [NOT-IN-EVIDENCE].
Remediation loops (_recurring_findings vs. _department_retros vs. _evolution_intake) (service.py:4482-4499, 5165-5169): Protective multi-timescale triggers (incident recurrence vs. 7-day retro vs. experiment intake), with an explicit suppression guard added after _department_retros previously duplicated live repair work (service.py:5169).
Falsifier: Demonstrating dispatch.log has an active consumer/ingestor in unquoted code, or proving dispatches and events reside on separate SQLite files (which would touch Law 3).
Q3 — The autonomous-execution gap
1. Defect, design, or documentation defect?
Anchors: # FILE: holon/execution/service.py (lines 3344,3395), # FILE: holon/integrity/doctor.py (lines 1609,1650), # SECTION D-EVIDENCE (D3), # SECTION B-ASK (Q3).
Verdict: It is all three—an incomplete design turned into a live implementation defect and directly contradicted by both external docs and doctor.py's own comments:
Partial design intent: dispatch(employee_id, stage) carries LLM/budget ceilings, backoff, smoke blocks, and concurrency caps (service.py:3349-3350), explaining why agent runs were initially tied to paced wake schedules rather than unthrottled sweeps.
Implementation defect in doctor.py:1619-1626: Read doctor.py:1621-1625 verbatim: when at least one employee has a live wake schedule, schedule.nowake hits if not wakes: continue (line 1626) with the explicit comment: "A body with no schedule at all in this branch is NOT reported -- the kernel claims ready stages itself, so a clock-less body is not by itself unfireable." That claim is false in _tick_locked (service.py:3385-3386 only sweeps stage='execute' AND lane='script', and dispatch is called ONLY at service.py:3346, 3373 inside take_due()!). As a result, any clock-less employee—or any employee lacking a wake row for a specific downstream stage (research, shape, plan, verify, retro)—is silently dead with zero doctor warning or error!
Documentation & internal contradiction: docs/CONTRACT.md §1 claims the heartbeat "claims a stage for an employee" (reading as a general sweep), while doctor.py:1612 says "the kernel still claims ready stages by hand" and 11 lines later doctor.py:1623 claims "the kernel claims ready stages itself".
Population & basis: ready_sweeps_by_lane = ['script'] ([LIVE], D3); 2 dispatch call sites in _tick_locked (service.py:3346, 3373, [LIVE], D3); 39 research nodes and 22 plan nodes sitting ready with 19 wake schedules enabled ([PRIOR], 2026-11-12, doctor.py:1579-1582). Live graph [NOT-IN-EVIDENCE] (D6).
Falsifier: Finding a third dispatch call site outside service.py:3346, 3373 in unquoted service.py (contradicted by D3's [LIVE] census) or proving non-script ready tasks advance without schedules rows or manual CLI calls.
Verdicts:
Your finding, verified against the pack: Verified (service.py:3385-3386, D3, doctor.py:1612).
My finding, prompted by yours: doctor.py:1619-1626 (if not wakes: continue) contains an outright false-negative bug anchored in a contradictory comment (line 1623 claims the kernel auto-claims ready stages; line 1612 says it only happens by hand). Whenever one employee has a wake schedule, every other clock-less employee is silently ignored by schedule.nowake while completely unreachable by automation.
Unknown / not in evidence: Exact wording of docs/CONTRACT.md §1 beyond the quoted phrase, and current live count of stranded agent-lane ready stages (D6).
2. Smallest change to make an agent-lane ready stage reachable without a schedule row, and its cost
Anchors: # FILE: holon/execution/service.py (lines 3344,3395), # FILE: holon/execution/service.py (line 3542), # SECTION E-MISSED (doctor.py:1590).
Smallest change: Inside _tick_locked after take_due(), query status='ready' AND lane != 'script' (or lane='agent', excluding human-only stages like approve) ordered by (priority, created_at), match each stage to an active employee whose roles map to that stage via vocab.ROLE_STAGES (excluding backed-off tasks/employees and bounding in-tick spawn count to available concurrency/department headroom), and call self.dispatch(emp_id, stage) (foreground=True) or self._spawn_dispatch(emp_id, stage, None) (foreground=False—note begin_dispatch at service.py:3542 already types schedule_id: str | None!).
What it costs:
Immediate LLM/token spend velocity: Ready agent stages trigger within [0, 120s] instead of cron intervals (*/15), multiplying cost on repeated failure retries up to run_failures_for_incident=3 unless backoff/budget ceilings catch them before spawn.
Process/SQLite write burst: Every ready stage added to _spawn_dispatch adds concurrent subprocess writes competing on wconn + events hash chain (Q1.3).
Guard invalidation (see Q3.3).
Falsifier: Showing dispatch() requires a non-null schedule_id in unquoted code (contradicted by begin_dispatch(schedule_id: str | None, ...) at service.py:3542), or showing ROLE_STAGES does not map roles to stages (doctor.py:1590 shows vocab.ROLE_STAGES.get(r, ())).
Verdicts:
Your finding, verified against the pack: service.py:3542 confirms schedule_id is already optional (str | None), and doctor.py:1590 confirms vocab.ROLE_STAGES already maps roles to stages.
My finding, prompted by yours: Because _spawn_dispatch in foreground=False launches an async subprocess (service.py:3373), a naive loop over ready agent tasks without in-tick slot/department reservation will spawn N parallel Python processes before the first child acquires a lease or evaluates ceilings!
Unknown / not in evidence: Whether dispatch(emp_id, stage) can accept a target task_id or strictly claims highest-priority ready task in stage, and full vocab.ROLE_STAGES + lanes enumeration.
3. Which existing guards break if the sweep is added?
schedule.nowake (# SECTION E-MISSED, doctor.py:1609-1650) — BREAKS (false positives + incident storm): Both error branches assert "no clock can wake any of them, so nothing schedules work" / "cannot be dispatched by its clock". With a ready sweep active, an org with zero wake schedules executes autonomously yet fails schedule.nowake as an error, causing _doctor (30 min cadence) to open false-positive incidents every 30 min and _recurring_findings (threshold=3) to spawn bogus repair work in 90 min!
schedule.nowork (# SECTION E-MISSED, doctor.py:1577-1607) — SEMANTICALLY DEGRADED / NOISE AMPLIFIED: Checks only employees with live wake schedules (if not live: continue). It won't crash, but if legacy wake crons remain enabled alongside a 2-min ready sweep, the sweep drains ready tasks before cron wakes fire—causing schedule.nowork warnings to spike whenever wakes remain armed; if wakes are absent, schedule.nowork silently stops checking idle capacity.
graph.unstaffed (doctor.py:1647, B-ASK Q3.3) — [NOT-IN-EVIDENCE] in implementation, CRITICAL DEPENDENCY SHIFT: Source is not quoted in the pack. If graph.unstaffed checks active employees' ROLE_STAGES, it stays valid and becomes the primary liveness guard replacing schedule.nowake; if it checks wake schedules instead, it breaks identically to schedule.nowake.
Concurrency cap (service.py:3350) — BREAKS UNDER foreground=False SPAWNING: In foreground=True, sequential dispatch() calls see prior claims (service.py:3346). In foreground=False (service.py:3373), _spawn_dispatch launches child processes without locking/claiming a slot inside _tick_locked. Sweeping multiple ready tasks in one tick spawns N concurrent processes racing past the cap (at minimum creating wasted OS spawns and dispatches rows that refuse late; at worst violating the cap if dispatch()'s check isn't serialized inside BEGIN IMMEDIATE).
budget.max_running_per_dept (B-ASK Q3.3) — SAME TOCTOU RACE + PRIORITY STARVATION: Exact code is [NOT-IN-EVIDENCE] (referred to as "over its ceiling" in service.py:3350). Under foreground=False async spawning, N tasks in one department spawn simultaneously before max_running_per_dept updates; additionally, because take_due() (3332) runs before the ready sweep (3385), or if sweeps fill dept slots first, unprioritized work can starve critical tasks unless sorted globally and reserved pre-spawn.
Falsifier: Finding pre-spawn synchronous slot reservation inside _spawn_dispatch in unquoted service.py, or reading unquoted graph.unstaffed and budget.max_running_per_dept implementations.
Verdicts:
Your finding, verified against the pack: schedule.nowake (doctor.py:1609-1650) and schedule.nowork (1577-1607) are directly quoted and behave as analyzed; service.py:3346-3374 exposes the foreground=True vs foreground=False async split.
My finding, prompted by yours: The foreground=False async spawn TOCTOU race means concurrency cap and budget.max_running_per_dept break at spawn time unless _tick_locked performs slot reservation (or passes an in-tick reservation count) before calling _spawn_dispatch.
Unknown / not in evidence: Exact source of graph.unstaffed, budget.max_running_per_dept, and _spawn_dispatch.
4. Class of work that can never be automated under today's shape
Anchors: # FILE: holon/integrity/doctor.py (lines 1596,1626), # FILE: holon/execution/service.py (lines 3385,3395), # SECTION D-EVIDENCE (D3, D4).
Finding: Multi-stage agent-lane pipeline progression (research → shape → plan → approve → execute(agent) → verify → retro) for any work whose (employee_id, stage) lacks a pre-armed wake schedule—including clock-less employees' work (doctor.py:1621-1626) and self-generated incident/repair/retro/evolution work traversing stages outside a single static wake stage. Because each wake schedule binds ONE employee to ONE named stage (doctor.py:1596-1603: "the wake dispatches that body into that stage, and a body with plenty of research work and no plan work is still woken into an empty plan stage"), even staffed employees with live wakes leave every other stage they perform permanently stranded in ready—just as 39 research nodes and 22 plan nodes sat stranded on 2026-11-12 (doctor.py:1580-1582). (Furthermore, approve stages stall on fresh instances where telegram.buttons errors, D4.)
Population & basis: ready_sweeps_by_lane = ['script'] ([LIVE], D3); 39 research + 22 plan nodes ready ([PRIOR], 2026-11-12, doctor.py:1580-1582).
Falsifier: Observing an agent-lane stage claim and complete with no matching (employee_id, stage) row in schedules and no manual holon dispatch.
Verdicts:
Your finding, verified against the pack: Verified (service.py:3385-3386, doctor.py:1580-1603).
My finding, prompted by yours: Combining doctor.py:1596-1603 (1 wake = 1 stage) with doctor.py:1621-1626 (clock-less bodies ignored by nowake) and service.py:3520 (open prev freezes recurring schedules) means any recurring template whose pipeline passes through a single un-woken agent stage deadlocks permanently after its very first firing.
Q4 — Integration gaps: where can two sides disagree and nothing fails?
Test of the pack's claim: "the vocabulary seam is the strongest because generated artefacts cannot disagree with their source"
Anchors: # SECTION C-LAW (Law 5), # SECTION D-EVIDENCE (D4), # SECTION E-HEARTBEAT (service.py:3481, 3521, 3568-3572, 5177-5182), # SECTION E-GATES (gates.py:92), # SECTION A-DELTA.
Audit result: Overclaimed—strong only at live Python import vocab checks, falsified across persistence, JSON bodies, records, and dirty trees:
Where it holds: record_dispatch (service.py:3571) and promote (gates.py:92) actively raise ValueError against vocab.DISPATCH_OUTCOMES / vocab.PROMOTION_RUNGS.
Where it fails silently:
Existing records & DB rows: On pristine 783a5b4, holon lint --strict already flags 77 record.status warnings and 7 record.topic warnings (84 vocabulary disagreements on HEAD, [LIVE], D4), and on the working tree warnings jump to 226! Because holon lint is advisory (lint_every_min=30 opens incidents rather than halting holon tick), bad vocabulary in records/DB stays live.
Unchecked JSON payloads & contract.py optional fields: outputs.body (service.py:3481, doctor.py:1374) is raw JSON outside vocab.py enforcement; and contract.py repair fields (dimension, surface) can be omitted cleanly, causing _evolution_intake to emit 0 variations silently (service.py:5181-5182).
Prose/doc drift: Docs (variation.py vs variation/, CONTRACT.md §1) are not regenerated from code and silently contradict disk (A-DELTA, Q3).
Falsifier: Showing zero record.status/record.topic warnings on HEAD and showing DB CHECK constraints + schema validation reject every non-vocab payload at write time (already disproved by 77 + 7 [LIVE] warnings in D4).
Verdicts:
Your finding, verified against the pack: Law 5 holds at explicit runtime checks (service.py:3571, gates.py:92).
My finding, prompted by yours: D4 (77 record.status + 7 record.topic warnings on pristine 783a5b4, 226 warnings on working tree) and service.py:5181-5182 directly refute the claim that artefacts cannot disagree with vocab.py/contract.py.
The five listed seams
Approved steps[] DAG ↔ command-resolution pre-flight
Anchors: # SECTION E-HEARTBEAT (service.py:3481-3489), # SECTION E-DOCTOR (doctor.py:1375-1383), # SECTION E-CONTROL (service.py:102-116).
Can they disagree? Yes. Both doctor.py:1376 and service.py:3481 check only body.get("command").
What fails when they disagree? Nothing fails in doctor (schedule.dead stays green) or _fire_recurring (passes cleanly when cmd == "" or when cmd resolves while steps[i] fails). Failure only surfaces later inside run_script execution as repeated run failures (run_failures_for_incident=3).
Falsifier: Finding steps[] iteration inside doctor.py, lint, or _fire_recurring.
Verdicts: Your finding, verified against the pack (service.py:3481, doctor.py:1376); Unknown / not in evidence (steps[] executor inside run_script).
Adopted systemd unit's ExecStart ↔ tier boundary (automation.mis-tiered)
Anchors: # SECTION A-DELTA, # SECTION E-HEARTBEAT (service.py:3315-3319), # SECTION E-AUTOMATION (automations.py:288-308), # SECTION C-LAW (Law 3).
Can they disagree? Yes. OS systemd units execute independently of the kernel; automations.reconcile_if_due runs inside try/except Exception: pass (service.py:3318-3319) and skips ALL reconciliation whenever MAX(last_seen_at) across any row in adopted_automations is within UNSEEN_GRACE (automations.py:296-304).
What fails when they disagree? If reconcile_if_due fails (systemctl --user error, malformed unit, DB error), nothing fails and nothing is logged (pass). Even if doctor flags automation.mis-tiered, systemd continues running ExecStart—risking shadow scheduling or Law 3 second-writer DB contention if ExecStart mutates kernel state directly.
Falsifier: Showing automations.py (unquoted lines 1-287, 309-399) actively stops/disables mis-tiered systemd units or logs errors before raising.
Verdicts: Your finding, verified against the pack (tier boundary via automation.mis-tiered); My finding, prompted by yours (service.py:3318-3319 silently swallows all reconcile_if_due exceptions, and automations.py:296 checks MAX(last_seen_at) instead of MIN, letting one fresh unit mask staleness across all other adopted units); Unknown / not in evidence (automation.mis-tiered predicate and reconcile() body in automations.py).
_tick_locked's report (swept, triggered, fired) ↔ what actually advanced
Anchors: # FILE: holon/execution/service.py (lines 3307,3406), # SECTION D-EVIDENCE (D4).
Can they disagree? Yes, in four distinct ways, and nothing fails:
In foreground=False, _spawn_dispatch, held_checks, and run-script all append {"...: ... , "spawned": True} to fired (service.py:3374, 3381, 3393) before child execution—so refused dispatches (dispatched: False), immediate crashes, and OOMs all read as "fired".
In _fire_recurring, skips ("skipped": prev[0]), auto-disables ("disabled": ...), and errors ("error": ...) all append to fired (service.py:3336, 3342).
reconcile_if_due errors are caught by except Exception: pass and never enter trigger_failures (service.py:3318, 3405).
D4 shows holon tick prints "swept 0 expired leases; 9 triggers; fired 0 schedules", omitting orphaned (883/2,106 historically!), held_checks, script advances, and trigger_failures count from the CLI summary line.
Falsifier: Showing holon tick CLI formatter prints trigger_failures, orphaned, and dispatched: False exclusions separately and verifies child exit status synchronously (disproved by service.py:3372-3395 & D4 verbatim output).
Verdicts: My finding, prompted by yours (concrete mechanisms verified line-by-line against service.py:3333-3405 and D4).
Run's exit code ↔ grade floor (lane breach), where a run that succeeded is marked failed
Anchors: # SECTION B-ASK (Q4, Q5), # SECTION D-EVIDENCE (D2: 5 failure signatures), # SECTION E-HEARTBEAT (service.py:3375-3381, 3566-3576).
Can they disagree? Yes (by design, post-execution audit flips exit-0 to failed).
What fails silently when they disagree? (a) External/git/filesystem side effects already occurred before exit 0 and are not rolled back by marking the task failed; (b) the 5 failure signatures (route_timeout, permission, missing_dependency, invalid_configuration, tools_refused, [LIVE], D2) contain no lane_breach or grade_floor signature, so classification drops or misbuckets the cause; (c) schedule outcome (service.py:3355) and child record_dispatch (service.py:3566) can record dispatch success while post_execute later marks the work failed.
Falsifier: Finding a lane_breach failure signature and rollback hook in unquoted post_execute() / vocab.py (contradicted by D2's exhaustive [LIVE] 5-signature list).
Verdicts: Your finding, verified against the pack (D2 confirms 5 signatures omit lane_breach; service.py:3355 confirms schedule outcome tracks dispatch, not post-execute); Unknown / not in evidence (source of post_execute(), rubric judge, and lane-breach checker).
Post-pipeline audit (department retro, evolution intake) ↔ healing loops that feed it
Anchors: # SECTION E-EVOLUTION (service.py:5151-5211), # SECTION E-INCIDENT (service.py:4480-4501), # SECTION C-LAW.
Can they disagree? Yes—nothing errors when completely severed:
With evolution_intake_every_min = 0 (C-LAW, D5), healing loops open incidents/repairs indefinitely while _evolution_intake returns [] every tick (service.py:5192-5195) with zero alerts.
Even if armed, _evolution_intake suppresses opening experiments whenever any live repair, retro, or incident exists in that department (service.py:5165-5169), so noisy healing loops (code.dirty, 6 lint errors every 30 min) silently starve evolution indefinitely.
Repairs missing dimension or surface in contract.py silently produce 0 variations (service.py:5181-5182) without failing lint or raising.
Falsifier: Observing _evolution_intake log an alert/incident when evolution_intake_every_min == 0 or when dimension/surface are missing on steward repairs.
Verdicts: Your finding, verified against the pack (intake off at 0); My finding, prompted by yours (repair-load starvation from code.dirty/lint storms + silent zero-variation drop on un-annotated repairs at service.py:5165-5182).
Unstated seam (not listed in Q4)
Primary seam: gates.py:revert undo text ↔ live filesystem (holon/skills/, holon/bylaws/, holon/playbooks/) (# FILE: holon/execution/variation/gates.py (lines 84,90)):
promote() checks only if not _text(revert): raise Irreversible(...) and explicitly states "this function does not run it, because the undo of a graft into holon/skills/ or holon/bylaws/ is a change to a tree the kernel does not own." Any arbitrary non-empty string passes promote()—or a valid co

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Red-Teaming Holon Automation Architecture

80,240  tokens

 User 9:04 PM

# REVIEWER PROMPT — red-team the automation architecture before it is armed

You are auditing a system you have never seen. **The pack is all you have.** Treat every claim in it
as a **claim to audit, not as ground truth**. Where the pack says a law is enforced, ask what enforces
it and whether that enforcement ever runs. Where it gives a number, ask what population and basis it
rests on. **If the pack does not carry the evidence for something, say "not in evidence"** — do not
fill the gap from plausibility, and do not argue from a different system.

The subject is the **Holon kernel's automation architecture**: an agentic-organisation runtime whose
work graph runs research → shape → plan → approve → execute → verify → retro, driven by a heartbeat
that fires two scheduling tiers, an isolation boundary that fences agent bodies, a telemetry layer
that records why a run failed, post-execution audits (verification, rubric judge, lane breach),
post-pipeline audits (department retro, playbook refinement, evolution intake), self-healing loops
(doctor, incidents, backups, lease sweep) and a self-evolution branch (Differentia, Assay, promotion
gates). If your reply turns out to be about job outreach, a résumé, a trading system or any venture
runtime, you are auditing a different subject — **say so plainly and stop.**

## What I want: an exhaustive red team, not a review

The operator is about to **jump-start system-wide automation** and wants a green light or a fix list.
Answer # SECTION B-ASK in order, Q1 to Q7. For every finding:

- name the pack section or # FILE: line it rests on;
- give the figure's **population and basis** where one is used, or say it is missing;
- give a **falsifier** — the observation that would show the finding wrong;
- separate three verdicts and never merge the first two: **your finding, verified against the pack**;
**my finding, prompted by yours**; **unknown / not in evidence**.

## The five things I most expect you to attack

1. **Q3 is the round's centre.** The tick's only ready-stage sweep is lane='script'; an agent-lane
ready stage is reachable only when a schedule row names that employee and that stage, while
docs/CONTRACT.md §1 reads as a general claim. Attack the framing: is that a defect, a design, or
a documentation defect — and **which of the existing guards would break** if the sweep were added?
1. **Q5's telemetry.** A schedule that skips every firing records nothing and leaves failure_streak
at 0; a script step beginning with a shell builtin (cd) is refused by shutil.which; a recurring
schedule's dead command turns the row off. Which of those leaves **no durable trace at all**?
1. **Q4's seams.** The pack claims the vocabulary seam is the strongest because generated artefacts
cannot disagree with their source. Test that claim, and name a seam the pack does not list.
1. **Q2's redundancy.** A doctor run() of 1,070 lines carrying 88 checks; a step DAG whose steps
are never resolution-checked while the single command is. Say for each whether the second copy
is **protective or parasitic** before proposing a merge.
1. **Q6's off-by-default evolution.** evolution_intake_every_min is 0 and evolution_retry_days
is 0. Is that a ratchet with no pawl, or correct for one operator on one machine?

## The framing constraint, stated once and binding

**Do not recommend disarming, deleting, deferring or shrinking a capability** as the answer to an
integration gap — the plasticity budget is withdrawn by operator ruling, and a gap closed by removing
a capability is refused by definition rather than weighed. Likewise: **no second writer** for any
database (law 3), **no edited applied migration** (law 6), and **no borrowing from the operator's
other runtime** (law 10) — the pack's [NOT-IN-EVIDENCE] denominator is unproducible from this
repository, and that is a fact to work with, not a gap to close by cross-reading another system.

**The pack is at 783a5b4 with 51 dirty or untracked paths, and holon doctor reports code.dirty
as an error** — the heartbeat timer imports the working tree, so uncommitted code is live. Treat that
as a fact about the system, not as a reason to discount every figure.

## Your synthesis is what I want, not a verdict

For Q7, rank every condition that must hold before automation is armed by
**cost-of-being-wrong × difficulty-of-undo**, name the **cheapest falsifier** for each, and end with
the single finding that would change the system's behaviour most per hour spent. An item with no
falsifier is an opinion — say so.

Begin with the single most important thing you found, in two sentences. Do not rewrite the pack and
do not propose a new architecture: find what is wrong, weak, or unproven in **this** one.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-20-automatio

**NOTE: the markdown read above is TRUNCATED** (it returned 4962 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.