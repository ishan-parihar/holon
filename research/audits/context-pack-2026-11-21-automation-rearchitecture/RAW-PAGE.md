# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

1. Q1 — The Failure Taxonomy
Recommendation.
Implement the Chair's four disposition modes (agent, operational, efficacy, rubric) in holon/core/vocab.py (FAILURE_MODES) rather than five—dropping unknown as a separate mode—and classify every failed attempt by boundary first, mechanism second: (1) map dispatches.outcome = 'spawn_failed', pre-claim dispatches.outcome = 'crashed', F5 unresolvable commands, and runs.status = 'failed' with failure_class ∈ {permission, missing_dependency, invalid_configuration, tools_refused} to operational (0 automatic retries; immediate gate); (2) map runs.status = 'timeout', post-claim dispatches.outcome = 'crashed', and runs.status = 'failed' with failure_class ∈ {route_timeout, no_output, deadline} to agent (bounded backoff retry up to K_agent = 3 [ASSUMPTION], then gate); (3) map runs.status = 'failed' when failure_class IS NULL or failure_class = 'unknown' directly into agent with a strict probe cap of K_unknown = 1 retry (10 min backoff) [ASSUMPTION], gating on the 2nd consecutive failure into an explicit blocked_unknown halt state rather than reclassifying it into operational or waiting on a nonexistent check id; (4) map runs.status = 'succeeded' failing contract validation or rubric judge to rubric (bounded feedback retry up to K_rubric = 2 [ASSUMPTION], then escalate to efficacy); and (5) map runs.status = 'succeeded' failing verification, grade floor, or R5's twice-run probe to efficacy (0 same-stage retries; transition to rework). Simultaneously add a new schema migration (NOT NULL or defaulted 'unknown' for new terminal failed/timeout runs) and classify failures at the adapter boundary (adapters/) for harness errors and in generic OS/exit-status hooks in holon/ (never naming a harness under holon/), recording raw exit code and truncated error signal so unclassified failures stop entering as NULL.
Reasons.
The 80% blind spot and uncounted timeouts (# SECTION B-EVIDENCE, B2 [LIVE]; # SECTION F1-BACKOFF, # FILE: holon/execution/service.py (lines 4149,4169)): Out of 711 failed runs [LIVE], 351 (49.4%) have failure_class IS NULL and 217 (30.5%) have 'unknown', totaling 568 (79.9%). D-ASK's table (# SECTION D-ASK, Q1) omits failure_class IS NULL completely and also omits the 47 runs [LIVE] with runs.status = 'timeout' (# SECTION B-EVIDENCE, B2), which backed_off() (# FILE: holon/execution/service.py (lines 4149,4169)) currently ignores because it filters WHERE r.status='failed'. Moreover, 5 of the 8 FAILURE_CLASSES (route_timeout, missing_dependency, invalid_configuration, tools_refused, deadline) have 0 rows in the live DB (# SECTION B-EVIDENCE, B2 [LIVE]).
Why Q1's unknown -> agent -> operational chain breaks (# SECTION D-ASK, Q1, Q3, Q4): Reclassifying unknown (or NULL) into operational after 1 retry forces it onto Q4's check_id/smoke repair gate. Because no check_id corresponds to unknown or NULL, this guarantees Q4's falsifier: permanent silent wedging if no check exists, or immediate premature re-arm if a generic smoke check passes. Routing NULL/'unknown' to K_unknown = 1 [ASSUMPTION] then halting as blocked_unknown survives transient blips without fabricating an operational check id or looping infinitely under R3 (# SECTION A-STATE, R3).
Missing producer evidence & C-LAW compliance (# SECTION C-LAW, #2, #5, #6, #9; # SECTION F3-CLASSES, # FILE: holon/core/vocab.py (lines 151,170)): Why 351 runs have NULL vs 217 'unknown' (e.g., legacy rows vs current run_script failures vs harness failures) and what percentage of post-run outputs fail rubric vs efficacy is not in evidence ([UNCONFIRMED]). Note also that FAILURE_CLASSES comments in vocab.py (# FILE: holon/core/vocab.py (lines 151,170)) only model harness/model failures despite F4/F5 running headless script-lane operations (operation_commands, run_script), and C-LAW #2 forbids naming any harness under holon/.
What would prove it wrong.
Measuring the next 100 [ASSUMPTION] failed runs after adapter classification fixes and observing either: (a) >15% of NULL/unknown runs are transient errors that would succeed on attempt 3+ (proving K_unknown = 1 prematurely halts recoverable work), (b) >10% of operational (permission/tools_refused) halts resolve spontaneously without intervention if retried once, or (c) >20% of new non-legacy failures remain unknown because script-lane non-zero exits lack a deterministic code-defect mechanism class.
What it costs the common path.
On the 389 succeeded dispatches (# SECTION B-EVIDENCE, B1 [LIVE]) and 316 succeeded runs (B2 [LIVE]), failure_class mapping runs zero extra logic—only the post-run verification/rubric evaluation already mandated by # SECTION A-STATE (R2, R5). On failure paths, setting failure_class occurs inside the existing single-writer run-completion transaction (# SECTION C-LAW, #3).
2. Q2 — The Ladder: Key and Numbers
Recommendation.
Key the consecutive-failure streak on (subject_key, stage)—where subject_key is ("template", template_id) (or ("schedule", schedule_id)) for recurring/scheduled operations (# SECTION F5-FIRE), ("work", work_id) only for one-off ad-hoc work, and ("dispatch_target", employee_id or schedule_id) for pre-claim spawn_failed/crashed dispatches—and do not split the streak counter by mode ((work, stage, mode)). Keep a separate per-work feedback counter on (work_id, stage) solely for rubric retries (K_rubric = 2 [ASSUMPTION] before escalating to efficacy). Replace backed_off()'s t.status='ready' filter and 1 day infinite cap (# SECTION F1-BACKOFF) with a persistent gate state written via Work._set / work._event (# SECTION C-LAW, #4) and finite streak caps across both runs.status IN ('failed', 'timeout') and pre-claim dispatch failures: operational gates at 1 (K=0); NULL/unknown retries once after 10 min and gates at 2; agent retries on 10 min, 20 min, 40 min (min(10m * 2**(streak-1), 40m)) and hard-gates at 4 (opening an incident at n0 = 3) [ASSUMPTION]; and efficacy halts the work on 1 failure while gating the recurring schedule after 2 consecutive efficacy firings in production (1 in testing) [ASSUMPTION]. Both _fire_recurring and the dispatch claim query skip gated or wait_until > now targets before spawning a child process, and only a fully verified succeeded run resets streak = 0.
Reasons.
Why (work, stage) fails on recurring work (# SECTION F1-BACKOFF, # FILE: holon/execution/service.py (lines 4149,4169); # SECTION F2-RETRY, # FILE: holon/execution/work.py (lines 919,927); # SECTION F5-FIRE, # FILE: holon/execution/service.py (lines 3540,3644)): In _fire_recurring, once a previous recurring work hits a terminal state (such as failed after max_attempts in _retry_or_fail), prev no longer matches status NOT IN TERMINAL, so the next tick calls instantiate_recurring and creates a brand-new work (parent_id). Because backed_off() groups by (t.parent_id, t.stage) with t.status='ready', recurring failures reset to 0 on every firing and never engage backoff or reach n0.
Why pre-claim dispatches cannot use (work, stage, mode) (# SECTION F3-CLASSES, # FILE: holon/core/vocab.py (lines 151,170); # SECTION F5-FIRE): begin_dispatch(schedule_id, employee_id, stage) inserts the dispatch row before claiming work and has no work_id. On spawn_failed or pre-claim crashed, there is no work to key on.
Why (..., mode) fragmentation + R3 create unbounded loops (# SECTION A-STATE, R3; # SECTION D-ASK, Q2 falsifier): Splitting counters by mode means alternating failures (no_output → unknown → NULL) stay at 1, 1, 1 and never trip n0 = 3. Furthermore, keeping Q2's min(10 min * 2^(n-n0), 1 day) ladder for agent after R3 disarms run ceilings (# SECTION F4-Ceilings, # FILE: holon/execution/service.py (lines 416,428)) permits a deterministically failing agent job to execute once per day forever (70 min total retry window then hard gate closes that loop).
Why in-place gating cures the refusal flood (# SECTION B-EVIDENCE, B1 [LIVE]): Today, backed-off tasks stay t.status='ready', causing wake schedules to attempt claims every tick and log refused rows (~1,000+ mentions in the last day; 17,205 refused vs 389 dispatched all-time [LIVE]).
What would prove it wrong.
If a recurring automation processes heterogeneous independent inputs (e.g., distinct items in career-pipeline or freelance-agency seen in # SECTION B-EVIDENCE, B1 [LIVE]) and gating at (template, stage) blocks healthy item B because item A failed (>5% [ASSUMPTION] false-block rate across consecutive distinct inputs on efficacy/agent streaks), then efficacy and agent streaks must key on (work, stage) with a higher cross-work circuit threshold (M distinct failing work items on (template, stage)) while substrate/operational stays keyed on (template/dispatch_target, stage).
What it costs the common path.
For every normal succeeded dispatch (389 all-time [LIVE]), checking gate state adds one indexed SQL predicate (WHERE gate_state IS NULL ...) in _fire_recurring and the claim query, plus resetting streak = 0 only when streak > 0. In exchange, it eliminates the majority of the ~1,000+ daily backoff-refusal dispatch spawns (# SECTION B-EVIDENCE, B1 [LIVE]), reducing SQLite write contention (# SECTION C-LAW, #3).
3. Q3 — Escalation: Which Modes May Ever Be Silent
Recommendation.
Adopt a strict "no silent gates" rule where only active intra-budget retries still inside their bounded window may defer opening an incident: agent attempts 1–2 (<= 30 min elapsed) and unclassified (NULL/unknown) attempt 1 (<= 10 min elapsed) are logged in runs, schedules.failure_streak, and the R5 dossier, while rubric attempts 1–2 log on the work stage (C-LAW #4) and become loud on exhaustion (efficacy). Every gated or terminal state surfaces within 1 tick: operational (and spawn_failed) opens/attaches an incident at n0 = 1, deduplicated by (failure_class, check_id or target_scope) so shared outages coalesce onto one open incident rather than flooding the Chair; agent opens an incident at n0 = 3 and updates it to halted on hard gate at 4; unclassified opens an incident at gate (n = 2); and efficacy (including exhausted rubric) cannot remain dossier-only—in production (# SECTION A-STATE, R4) it opens an immediate replan/efficacy attention incident in the Chair's queue, and in testing (R2, R4) it marks schedules.health / adopted.health as failing_efficacy and surfaces in holon doctor and the Chair's review queue. Concurrently, wire schedules.failure_streak to increment on every run/dispatch failure owned by that schedule (resetting only on verified success) and add holon doctor checks for adopted.health IS NULL, dead-daemon crontabs, and enabled next_run_at IS NULL schedules.
Reasons.
Audit of B3's claim against F6 (# SECTION B-EVIDENCE, B3 [LIVE]; # SECTION F6-DUE, # FILE: holon/execution/schedules.py (lines 338,395)): Both B3 and D-ASK Q3 cite "failure_streak is 0 on all 88 schedules while 22 carry missed" ([LIVE]) as proof that failure_streak is broken. Auditing F6 shows missed measures heartbeat downtime (at - armed >= _MISS_FLOOR of 10 min), not failed runs—so missed <> 0 with failure_streak = 0 is an invalid comparison. What actually proves silent failure is 711 failed runs + 47 timeouts (B2 [LIVE]) alongside failure_streak = 0 on all 88 schedules (B3 [LIVE]), health = NULL on all 37 adopted automations plus 3 dead-daemon crontabs and 5 unregistered user timers (B4 [LIVE]), 15 schedules with next_run_at IS NULL (B3 [LIVE]), and F1's own comment that max_attempts = 2 < n0 = 3 finished jobs silently (# FILE: holon/execution/service.py (lines 4154,4158)).
Why Q3's silent efficacy fails R4 and L3 (# SECTION A-STATE, R4, R5): Leaving efficacy solely inside an unpolled per-automation dossier creates the exact same "log file with no consumer" bug documented in F5 (# FILE: holon/execution/service.py (lines 3585,3594)): an unattended production automation can stall indefinitely without alerting the operator.
Volume evidence for operational at n0 = 1 (# SECTION B-EVIDENCE, B2 [LIVE]): All-time permission runs total 69 (with 0 missing_dependency, invalid_configuration, tools_refused, and 0 spawn_failed [LIVE]). The count of distinct (automation, stage) pairs behind those 69 rows is not in evidence ([UNCONFIRMED]), but immediate gating at n0 = 1 + deduplication by (failure_class, scope) ensures each broken permission/config produces 1 incident instead of repeating 69 times.
What would prove it wrong.
Observing over a 14-day / 200-run window ([ASSUMPTION]) either: (a) >20% of n0 = 1 operational incidents self-recover if given one delayed retry (indicating transient seat/lock glitches mislabelled permission/tools_refused), (b) deduplicated production incidents exceed Chair triage capacity (e.g., >5/day), or (c) any automation fails twice or misses verification while still showing failure_streak = 0, health = NULL, or zero findings in holon doctor / incident queue.
What it costs the common path.
Zero cost on 316 [LIVE] succeeded runs when failure_streak == 0 (no DB write if already 0 and healthy). Updating failure_streak and deduplicated incidents occurs only on failures or state transitions inside the existing single-writer transaction (# SECTION C-LAW, #3, #4).
4. Q4 — Re-arm: What Releases a Gated Failure
Recommendation.
Replace both wall-clock backoff expiration and Q4's "next firing producing fresh work" loophole with a two-step half-open circuit breaker (gated -> probing -> clear | gated) logged via Work._set / work._event (# SECTION C-LAW, #4): (1) an operational gate records (failure_class, check_id, gated_at) and transitions to probing only when either its explicitly bound check_id passes with checked_at > gated_at (e.g., _command_resolves for missing_dependency, config/lint validation for invalid_configuration, targeted seat/path pre-flight for permission/tools_refused) or an operator runs holon incident resolve / holon gate release—never on a generic department smoke check when check_id is absent or unbound; (2) an efficacy gate (or exhausted rubric) transitions to probing only when approved_plan(source["id"]) (# FILE: holon/execution/service.py (lines 3560,3566)) advances to a new plan id/hash (holon task replan) or on explicit operator release—and _fire_recurring must skip instantiation while the schedule's template is gated; (3) exhausted agent (streak = 4) and unclassified (blocked_unknown, streak = 2) gates release to probing only via explicit operator release/incident resolution (or a registered route-health recovery after gated_at for route_timeout); and (4) probing allows at most 1 run: if it succeeds and passes verification/rubric, streak resets to 0 (clear), whereas if it fails for any reason, it re-locks immediately into gated without restarting the K-retry budget.
Reasons.
Q4's efficacy loophole destroys the gate (# SECTION D-ASK, Q4; # SECTION F5-FIRE, # FILE: holon/execution/service.py (lines 3540,3644)): Q4 proposes releasing efficacy "on the next firing producing fresh work". Under _fire_recurring, every cron tick instantiates fresh work (instantiate_recurring) once the prior work is terminal, so a broken recurring job would automatically clear its own efficacy gate on every cadence and run unboundedly under R3 (# SECTION A-STATE, R3).
Check-ID mapping is currently unimplemented (# SECTION D-ASK, Q4 falsifier; # SECTION F5-FIRE, # SECTION F6-DUE): Only dispatch.dead, schedule.missed, and schedule.stalled appear in the code slices (F5, F6); no mapping between FAILURE_CLASSES (F3) and holon doctor check IDs or smoke checks is in evidence ([UNCONFIRMED]). Relying on department smoke as a catch-all either never matches a per-automation fault (false pass → infinite loop) or deadlocks when no check_id exists (Q4's falsifier).
Half-open probing bounds false-positive repair signals (# SECTION E-LENSES, L2; # SECTION A-STATE, R5): Even if a doctor check or operator mistakenly clears an incident before the root cause is fixed, capping probing at 1 attempt before re-gating limits worst-case waste to 1 run instead of restarting a 3–4 run failure cascade. Note also that F5 already disables schedules via set_enabled(s["id"], False) on unresolvable commands (# FILE: holon/execution/service.py (lines 3574,3580)); routing that through operational gating keeps missing commands re-armable when the binary returns.
What would prove it wrong.
Auditing holon doctor and existing department smoke checks (not in pack) and finding either: (a) <50% of real operational faults map to an automated targeted check_id, causing manual gate release toil (>3 manual unblocks/day [ASSUMPTION]), OR (b) probing passes once on a flaky fault and immediately fails again on the next real run (>25% [ASSUMPTION] flap rate, indicating probing should require 2 consecutive successes or R5's twice-run probe before returning to clear).
What it costs the common path.
Zero cost on un-gated (clear) paths (389 dispatched / 316 succeeded [LIVE]). Only gated targets evaluate check_id / approved_plan id comparisons, and _fire_recurring already calls approved_plan(source["id"]) (# FILE: holon/execution/service.py (line 3560)).
5. Q5 — Is the Five-Mode Split the Right Axis?
Recommendation.
No—replace the flat five-mode split (agent, operational, efficacy, rubric, unknown) with a two-axis separation of Phase Boundary (observable on 100% of attempts) from Mechanism (FAILURE_CLASSES as repair-owner metadata) driving only three breaker dispositions (retry_then_gate, gate_for_repair, gate_for_rework): (1) every attempt first lands deterministically on one of four 100%-populated boundaries—dispatch (spawn_failed/pre-claim crashed), execution (runs.status ∈ {'failed', 'timeout'}), contract_rubric (post-run schema/judge failure), or verification_efficacy (post-run verification/grade/twice-run probe failure); (2) FAILURE_CLASSES (vocab.py) never acts as the primary breaker bucket key—instead, inside execution it only selects the retry budget (K = 0 deterministic environmental → gate_for_repair [operational]; K = 3 transient harness/timeout → retry_then_gate [agent]; K = 1 unclassified NULL/unknown → retry_then_gate then blocked_unknown) while preserving the four Chair-mandated R6 labels (agent, operational, rubric, efficacy) for incidents and the R5 dossier; and (3) extend FAILURE_CLASSES in vocab.py (# SECTION C-LAW, #5) for script-lane deterministic faults (e.g., command_error / non-zero script exit vs LLM harness routes) so non-harness operations (# SECTION F4-Ceilings, # SECTION F5-FIRE) stop defaulting into NULL/unknown.
Reasons.
Catching the 80% + 47 timeouts without inventing a 5th mode (# SECTION A-STATE, R6; # SECTION B-EVIDENCE, B2 [LIVE]): Notice that A-STATE R6 names four distinctions (agent, operational, efficacy, rubric)—the proposer added unknown as a 5th breaker mode only because runs.failure_class is NULL (351) or 'unknown' (217) on 568 / 711 failed runs ([LIVE]). By keying the breaker on Boundary (which has 0% NULLs across all 1,074 runs and 17,600 dispatches [LIVE]) and treating FAILURE_CLASSES strictly as intra-execution mechanism metadata, 100% of NULL, 'unknown', and 47 'timeout' runs are deterministically governed without fragmenting streak counters.
Script-lane blind spot in FAILURE_CLASSES (# SECTION F3-CLASSES, # FILE: holon/core/vocab.py (lines 151,170); # SECTION F4-Ceilings, # FILE: holon/execution/service.py (lines 416,428); # SECTION F5-FIRE): Every comment in FAILURE_CLASSES assumes an LLM harness (route_timeout, tools_refused, invalid_configuration, no_output: "the harness...", "the model route..."). Yet F4/F5 show an entire script lane (max_script_spawns_per_tick: 8, operation_commands) running commands "with no body". A Python traceback or shell exit code 2 has no valid class in FAILURE_CLASSES except unknown (or NULL), and retrying a syntax/logic error 3 times as agent wastes runs.
Mechanism vs Disposition separation respects C-LAW (# SECTION C-LAW, #2, #5, #7): Keeping FAILURE_CLASSES as mechanism metadata in vocab.py (populated by adapters under adapters/ for harness errors and by exit/errno hooks in holon/ for generic faults) avoids coupling the kernel's state machine to harness semantics while making R5 dossier breakdowns (failures by class) and repair assignment (who fixes it) richer than a single 4-word mode column.
What would prove it wrong.
A breakdown of the 568 NULL/unknown runs in B2 (not in evidence) showing that (a) virtually all NULL/unknown runs are simply pre-classifier legacy rows and 100% of post-fix current runs cleanly populate the existing 8 FAILURE_CLASSES with <5% residual unknown, OR (b) script-lane failures are negligible (<5% of runs) and existing FAILURE_CLASSES (invalid_configuration/missing_dependency/no_output) already distinguish deterministic vs transient failures without needing a new class.
What it costs the common path.
Negligible—zero extra classification work on succeeded dispatches (389 [LIVE]), and a single boundary enum check (dispatch / execution / rubric / efficacy) already determined by the step the kernel just executed. Adding one enum (FAILURE_MODES) and one FAILURE_CLASSES member in vocab.py + BYLAWS.md (# SECTION C-LAW, #5, #7) adds zero runtime overhead.
6. Three Highest-Value Things This Design Still Gets Wrong (Ranked)
The recurring-operation reset bug, timeout blindness, and ready-task refusal spin remain unfixed beneath the taxonomy (# SECTION B-EVIDENCE, B1, B2 [LIVE]; # SECTION F1-BACKOFF; # SECTION F2-RETRY; # SECTION F5-FIRE).
Even with a better taxonomy, the kernel's actual execution plumbing breaks R3 (# SECTION A-STATE, R3) in three compounding ways: (a) backed_off() only checks r.status='failed' (F1), missing all 47 timeout runs (B2 [LIVE]); (b) once a recurring job hits max_attempts (F2), _fire_recurring (F5) spawns a brand-new work (parent_id) on the next cadence, resetting backed_off()'s (t.parent_id, t.stage) count to 0 forever; and (c) while a task IS in backed_off(), it stays t.status='ready', causing wake schedules to hit it repeatedly and write ~1,000+ daily refused dispatches (17,205 refused vs 389 dispatched all-time, B1 [LIVE]).
Observation that settles it: Run a read-only SQL join across runs (failed + timeout), tasks (requested_by, parent_id, status), and dispatches (why) over the last 14 days on the live DB to measure: (i) how many recurring template_ids failed repeatedly across distinct work_ids without ever tripping backed_off(), and (ii) what exact share of the 17,205 [LIVE] refused dispatches hit ready tasks already in backed_off() vs no claimable work vs ceilings.
Two entire automation populations mandated by R7—the 37 adopted units (+ 8 orphan/dead host jobs) and headless script-lane runs—fall outside the runs/dispatches breaker substrate (# SECTION A-STATE, R7; # SECTION B-EVIDENCE, B4 [LIVE]; # SECTION F3-CLASSES; # SECTION F4-Ceilings).
R7 requires lifecycle, R5 dossiers, and zero silent failures across all three classes: operations (62), wake schedules (26), and adopted automations (37 rows in a separate registry: 34 systemd-user, 3 crontab, all 37 with health = NULL, plus 5 unregistered user timers and 3 crontab jobs whose daemon is dead, B4 [LIVE]). Yet Q1–Q4 operate solely on runs + dispatches + tasks, leaving those 37 + 8 host automations completely unmonitored—while FAILURE_CLASSES (F3) models only LLM harnesses, ignoring run_script (F4/F5).
Observation that settles it: Inspect the adopted_automations schema/collector (not in pack) and cross-tab the 568 NULL/unknown runs (B2 [LIVE]) by execution lane (script vs employee/harness) and timestamp (before vs after the 2026-11-12 dispatch-ledger change in F5) to establish what fraction of live failures come from script-lane vs harness-lane vs untracked adopted units.
Disarming all ceilings (R3) while migrating all 50 enabled schedules and 37 adopted units into live-work testing (R4, R7) without connecting R5's mandatory twice-run probe, measured-writes check, or a real check_id registry (# SECTION A-STATE, R2–R5, R7; # SECTION B-EVIDENCE, B2–B4 [LIVE]; # SECTION D-ASK, Q4).
R4 mandates that testing runs on the real cadence against real work (no shadow mode), and R7 defaults every existing unreviewed row (27 enabled recurring + 23 enabled wake + 37 adopted [LIVE]) into testing simultaneously while R3 sets run/budget ceilings to 0 (F4). Historically, 70.6% of runs did not succeed (711 failed + 47 timeout of 1,074 [LIVE], B2). Yet D-ASK provides no integration between testing gating and R5's load-bearing twice-run regression probe / measured-writes audit, no efficacy/rubric baseline measurements (not in evidence), and no verified mapping from FAILURE_CLASSES to holon doctor check IDs (Q4). Turning ceilings off across 87 live-firing automations before those verification gates and check_id registries exist invites unbounded real-world waste and side effects before the Chair ever reviews a dossier.
Observation that settles it: Audit all 50 enabled schedules (B3 [LIVE]) and 37 adopted units (B4 [LIVE]) against existing holon doctor check IDs, smoke checks, and approved_plan verification hooks (not in pack) to count: (i) how many FAILURE_CLASSES actually have a working automated check_id today, and (ii) how many enabled automations have external write side effects without an automated post-run verification or R5 twice-run probe before ceilings are set to 0.

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Reviewing Automation Re-Architecture Decisions

55,689  tokens

 User 6:04 AM

# Reviewer prompt — the automation re-architecture's open decisions

You are reviewing a design decision, not a piece of work in progress. Five decisions are open (D-ASK).
A proponent has written a proposal for each, with its reasons and the evidence that would prove it
wrong. Your job is to recommend — to say what should be built, not to approve what is proposed.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** A-STATE is the one exception: it
is the Chair's settled rulings, and the round is not asking you to re-open them. Everything in
B-EVIDENCE is a measurement with a named producer, and you should check it against the code slices in
F1–F6 rather than take it on trust. Where a claim is unsupported by the artefacts, say so plainly —
**"not in evidence" is a valid and useful answer**, and a proposal that rests on an unmeasured
assumption is exactly what this round exists to catch.

The kernel's own laws (C-LAW) are constraints on the answer, not background: stdlib only, no harness
named anywhere under holon/, enumerations in vocab.py, schema changes as new migration files, and
a guard test plus a ledger row for every defect a real run finds.

## What is being decided

**Q1 — the taxonomy.** Five failure modes (agent, operational, efficacy, rubric, unknown), each with a
different retry disposition. The reasoning is that R3 disarms the budget ceilings, so the breaker
becomes the only brake, and a breaker that cannot tell a broken environment from a wrong approach will
either spin forever or stop legitimate work.

**Q2 — the ladder.** Key the breaker on (work, stage, mode) instead of (work, stage), with
different numbers per mode.

**Q3 — escalation.** Which modes may ever be silent. The operator's success condition is zero silent
failures, and the pack shows the estate already has a health column reading zero over 22 missed
windows.

**Q4 — re-arm.** What releases a gated failure: a repair signal rather than a clock.

**Q5 — the axis.** Whether the five-mode split is the right axis at all, given that FAILURE_CLASSES
names a mechanism and the modes name a retry disposition, and given that **568 of 711 failed runs
carry no usable class**. This is the question with the highest ceiling: if a different split catches
the unclassified majority, say so.

## The single fact that should shape your answer

B2: of 711 failed runs, **351 have no failure_class at all** and **217 say unknown**. Eighty per
cent of failures carry no usable mechanism. Any rule written against runs.failure_class is blind on
four cases in five. D-ASK flags this as Q1's falsifier, and it is the sharpest test of whether the
proposal is implementable. Do not answer Q1 without saying what your recommendation does when the
class is absent.

## What to return

Five numbered sections, one per question. For each: **recommendation** (one paragraph, decidable
enough to implement), **reasons** (citing the pack by section letter), **what would prove it wrong**,
and **what it costs the common path** — remember that 389 dispatches succeeded all-time against 17,205
refused, so whatever you recommend must not make the working path slower or more fragile.

Then a sixth section: **the three highest-value things this design still gets wrong**, ranked, each
with the observation that would settle it.

Answer only from the pack. Do not search the web — every question here turns on this repository's own
code and measurements, and an outside answer would audit a system you were not sent. If you find
yourself wanting a fact the pack does not carry, name the fact and say what it would change; that is
more useful than assuming it.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-21-automation-rearchitecture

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

# SECTION A-STATE

# FILE: research/audits/context-pack-2026-11-21-automation-rearchitecture/A-STATE.md (lines 1,42)

# A-STATE — the operator's settled rulings for this re-architecture

These are the Chair's own decisions, given in a grilling sessio

**NOTE: the markdown read above is TRUNCATED** (it returned 4970 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.