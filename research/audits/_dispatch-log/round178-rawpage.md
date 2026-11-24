# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Here is the review of the autonomy slice in the pack. All claims cite exact file:line coordinates and pack anchors (# FILE: ...), and figures retain their evidence classes ([LIVE], [PRIOR], [IN-SAMPLE], [ASSUMPTION]). Where an answer requires code or live breakdowns absent from the pack, I state what could not be determined.
Q1 — The dossier and the twice-run probe (Clause 2)
1. Is the load-bearing content genuinely measured, or declared?
CONFIRMED — The excerpted dossier primitives read kernel execution tables, not self-declarations:
measured_writes queries outputs joined to runs (and dispatches for schedules) via k.wconn, summing outputs by o.kind and counting total_runs (src/dossier-measured-writes.py:8,16-33; # FILE: src/dossier-measured-writes.py (lines 1,39)).
probe_from_own_runs queries runs (r.id, r.started_at, r.status) via k.wconn (src/dossier-probe.py:32-36,49-50; # FILE: src/dossier-probe.py (lines 1,80)).
CONFIRMED (defect) — measured_writes reports bare zeros with no reason for adopted units:
Its comment states "no runs, and the reason is stated rather than a zero being reported" (src/dossier-measured-writes.py:10), yet pop is None returns {"outputs": 0, "by_kind": {}, "has_run": False, "runs_seen": 0, "tokens": _token_summary(k, subject)} with no "reason" key (src/dossier-measured-writes.py:9-12). In measured_writes output, an adopted unit looks identical to an unrun operation or wake.
Additionally, if where.startswith("d.schedule_id"): hardcodes "WHERE d.schedule_id = ?" (src/dossier-measured-writes.py:16-20), whereas total_runs uses the full where (src/dossier-measured-writes.py:26-27), and the else branch slices join[len("FROM runs r "):] (src/dossier-measured-writes.py:24). Whether _population ever triggers a mismatch cannot be determined because _population is not in the pack.
Cost (tokens) delegates to _token_summary and depends on harness-reported usage blocks, present on only 6 runs in 1,074 ([IN-SAMPLE] comment, src/dossier-measured-writes.py:34-36).
Could not determine (outside pack): How the full dossier assembler composes measured_writes + probe (and whether declared metadata sits alongside them), how outputs and runs.status are populated/validated, and the implementations of _population and _token_summary.
2. What stops a probe that always passes, and would anything notice?
Could not determine (regression_probe absent from pack): The commanded probe runner regression_probe (referenced at src/dossier-probe.py:5 and holon lifecycle dossier <ref> --probe '<command>' at src/dossier-probe.py:77), probe-command storage, and the flip-gate check are not in the pack. We cannot verify what stops a trivially passing --probe command (e.g., true or echo ok, which exits 0 and yields identical output on both runs even under a determinism comparison—only PLAUSIBLE from the docstring note at src/dossier-probe.py:68-69,75-77).
CONFIRMED — Nothing in the excerpted code validates probe commands, and probe_from_own_runs fails to notice regressions:
measured_writes (src/dossier-measured-writes.py:1-39) and probe_from_own_runs (src/dossier-probe.py:1-80) never inspect any supplied probe command (probe_from_own_runs is only for when no command is supplied, src/dossier-probe.py:2,19).
Major defect in probe_from_own_runs (src/dossier-probe.py:21-23,33-64): The docstring asserts "a failure or a timeout in the history is reported rather than hidden" (src/dossier-probe.py:22), but the query filters AND r.status = 'succeeded' before LIMIT ? (times=2) (src/dossier-probe.py:33-36). Whenever an automation has at least 2 historical 'succeeded' runs, len(rows) < times (src/dossier-probe.py:37) is False, so lines 49-58 never run: all subsequent failures and timeouts—even an unbroken streak of recent failures—are hidden, and probe_from_own_runs returns {"ran": True, "source": "own_runs", "verdict": "succeeded twice", ...} (src/dossier-probe.py:59-64).
3. 187 dossiers vs 68 probes: what the sweep produces and whether unproved reads differently
Live accounting (# FILE: src/MEASURED.txt (lines 3,14)): Total lifecycle rows = 37 + 2 + 63 + 3 + 87 = 192 [LIVE]; testing rows = 37 + 63 + 87 = 187 [LIVE]; retired rows = 5 [LIVE]. 187 rows carry a dossier [LIVE], 68 have a proved probe [LIVE] (119 dossiers are unproved), 0 are at production [LIVE], and 0 lifecycle events are in the audit chain [LIVE].
By structure in probe_from_own_runs, all 37 adopted units [LIVE] (pop is None) always return {"ran": False, "reason": _NO_RUNS_NOTE} (src/dossier-probe.py:25-30), leaving at most 63 + 87 = 150 runnable testing automations (82 unproved). A code comment notes 33 wakes have never run at all, and 7 have run and still have fewer than two successes ([IN-SAMPLE]/[PRIOR] 2026-11-24, src/dossier-probe.py:46-47).
PLAUSIBLE (sweep caller absent from pack): Historically on 2026-11-23 (125 automations, 125 dossiers, 0 probed, 0 in production [PRIOR], src/dossier-probe.py:13-14), the heartbeat sweep attached {"ran": False, "reason": "no probe command was supplied"} (src/dossier-probe.py:6-9). Because probe_from_own_runs now exists and live proved probes jumped from 0 [PRIOR] to 68 [LIVE], it is PLAUSIBLE the sweep now calls probe_from_own_runs (cannot confirm without the sweep caller).
CONFIRMED — How proved vs unproved differs in probe_from_own_runs, and two ways it misleads:
Unproved outputs explicitly set "ran": False and distinguish adopted (src/dossier-probe.py:30), never-run (seen: 0, src/dossier-probe.py:51-54), and < 2 successes (src/dossier-probe.py:55-58), while proved own_runs sets "ran": True, source: "own_runs", runs, "verdict": "succeeded twice", and "limits" (src/dossier-probe.py:59-79). (How the UI/CLI renders probed=1 vs probed=0 and how the flip gate checks probed are outside the pack.)
Confirmed Defect A (false "FAILING" on 1 success): If an automation ran once and succeeded (total=1, len(rows)=1, 0 failures), len(rows) < 2 is True and not total is False, so src/dossier-probe.py:55-58 falsely tells the decision-maker "this automation is FAILING, not unexercised -- read its failed runs".
Confirmed Defect B (regressed automation reads as proved): As shown in Q1.2, a currently failing automation with 2 old successes returns "ran": True, "verdict": "succeeded twice" (src/dossier-probe.py:33-36,59-64), reading identically to a healthy automation.
Q2 — The breaker (Clause 3)
1. With all 57 gates lacking check_id, what releases a gate, and who decides?
CONFIRMED — Release path in Breaker (# FILE: src/breaker-probe-release.py (lines 1,34)):
An operator calls Breaker.release(subject, stage, by="chair") (src/breaker-probe-release.py:3-16).
release checks row is None or row["state"] not in ("gated", "probing") (src/breaker-probe-release.py:10-12); it never inspects check_id.
It does not clear/delete the row—it moves state to 'probing', sets probe_at=_now(), and appends ' released by '||by to note (src/breaker-probe-release.py:13-15).
If the subsequent probe run fails, record_probe_failure re-locks state='gated', clears probe_at=NULL, updates gated_at, and leaves the failure streak untouched so retries are not refunded (src/breaker-probe-release.py:18-26). If the probe run never starts, release accepts "probing" so it can re-arm probe_at (src/breaker-probe-release.py:6-11).
Could not determine / PLAUSIBLE (outside pack):
Who decides: Breaker.release itself only defaults by: str = "chair" (src/breaker-probe-release.py:3) without validating caller role; whether the CLI/registry enforces Chair-only access (as claimed in src/breaker-disposition.py:44) is outside the pack.
Automated check path & probe-success clearing: enter_probing is not in the pack; per comment (src/breaker-disposition.py:42-44), enter_probing refuses a gate when check_id is None (PLAUSIBLE). Likewise, the probing -> cleared success handler and the run-to-subject join (commented at src/breaker-probe-release.py:28-33) are omitted from the pack, so we cannot verify from code whether a passing probe run clears a check_id-less gate after Breaker.release.
2. Is the disposition genuinely class-aware, or does one class dominate?
CONFIRMED (no defect found in disposition_for itself) — disposition_for is class-aware inside execution:
I verified src/breaker-disposition.py:1-54 (# FILE: src/breaker-disposition.py (lines 1,54)): unknown boundaries raise ValueError (lines 13-15); "dispatch" returns ("operational", 1) (lines 16-27, handling crashes while refusals are not recorded in the breaker via Kernel.record_dispatch, lines 24-26); "contract_rubric" returns "rubric" (lines 28-29); "verification_efficacy" returns ("efficacy", 0) (lines 30-31). Inside "execution" (lines 32-53), failure_class routes to:
("permission", "missing_dependency", "invalid_configuration", "tools_refused") → ("operational", 0) (lines 34-35)
"command_error" → ("efficacy", 0) (lines 36-39)
("route_timeout", "deadline", "no_output") → ("agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)) (lines 40-41)
None or "unknown" → ("agent", 1) (lines 49-50)
any other class → ("agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)) (line 53).
(Exact threshold integers in vocab.BREAKER_THRESHOLDS are absent because vocab.py is not in the pack.)
In practice, unclassified failures dominate intake, and empty class_checks leaves all 57 gates without checks:
Code comments show 615 of 758 failed runs (81.1%) had None/'unknown' failure_class ([PRIOR] Round-32, src/breaker-disposition.py:44-45), funneling most failures into ("agent", 1) (lines 49-50) rather than distinct class tracks, and noting "a NULL class has no [breaker] class_checks key, so check_id is None" (lines 42-43).
Live today, [breaker] class_checks is unset (# FILE: ASK.md (lines 29,30) [LIVE]) and all 57 of 57 automation_gates rows have empty check_id (# FILE: src/MEASURED.txt (line 21) [LIVE]).
Could not determine: src/MEASURED.txt does not break down the 57 gate rows by boundary, mode, or failure_class, nor the 6,906 daily refused outcomes (# FILE: src/MEASURED.txt (line 25) [LIVE]) by cause, so live class share among those 57 rows cannot be confirmed directly.
3. "A gate with no bound check is a gate nothing can clear" — true, and daily cost of the 42-subject gated population?
CONFIRMED — False as an absolute; true for automated self-clearing:
Breaker.release ignores check_id and transitions gated -> probing (src/breaker-probe-release.py:3-16), so manual operator release can still open the probe path. What is blocked without check_id (per src/breaker-disposition.py:42-44, PLAUSIBLE) is automated enter_probing; currently 0 rows are in probing (42 gated, 15 retrying, # FILE: src/MEASURED.txt (lines 18,20) [LIVE]).
Count clarification (# FILE: src/MEASURED.txt (lines 17,22)): 57 rows (42 gated + 15 retrying) span 56 distinct gated subjects [LIVE]. Since 42 rows cannot span 56 distinct subjects, 56 is the distinct subject_key count across all 57 rows (one subject has 2 stage rows); the 42 gated rows represent 41 or 42 distinct subjects, not 56.
Daily cost of the 42 gated rows — absent numbers and bounded arithmetic:
Absent numbers: (1) current queued tasks held behind the 42 gated rows, (2) scheduled daily run rate of those 42 gates, (3) share of the 6,906 [LIVE] 24h refusals caused by those 42 gates vs non-breaker causes, and (4) per-run token cost (unreported on 1,068/1,074 runs [IN-SAMPLE], src/dossier-measured-writes.py:35).
Costs under stated assumptions:
Direct LLM/harness spend while gated: 0 tokens for the gated subjects themselves, since gated blocks dispatch.
Blocked backlog / missed runs: Under the [ASSUMPTION] that task density equals the earlier 2026-11-24 snapshot (244 tasks across 37 gated subjects = 6.59 tasks/subject [IN-SAMPLE], # FILE: src/refusal-sentence.py (lines 6,7)), 42 gated rows hold ~277 tasks (42 × 244 / 37) idle; under an [ASSUMPTION] of ≥1 firing/day per gated automation, at least 42 missed runs/day plus manual Chair triage/release toil across 42 rows (and up to 15 retrying rows).
Refusal churn: Bounded between 0 and 6,906 refusals/day (# FILE: src/MEASURED.txt (line 25) [LIVE]), though the 2026-11-24 [IN-SAMPLE] snapshot shows 336 refusals in 30 minutes were actually 9 probation/paused employees while 439 tasks remained claimable (src/refusal-sentence.py:6-9), so not all 6,906 are caused by the 42 gates.
Q3 — Refusals (Clause 5)
1. Sample the refusal population: actionable causes or one unactionable message?
Could not determine from live counts: # FILE: src/MEASURED.txt (line 25) provides only the aggregate refused 6906 [LIVE] (against 755 dispatched [LIVE], line 26), with no refusal rows or per-reason histogram. We cannot directly sample the 6,906 rows.
What the pack evidences:
Earlier on 2026-11-24, 336 refusals in 30 minutes all said "the only work it could claim is held by the circuit breaker", blaming the breaker for 9 probation and paused employees while 439 tasks were claimable ([IN-SAMPLE], # FILE: src/refusal-sentence.py (lines 6,10)).
CONFIRMED (defects still present in _refusal_sentence, # FILE: src/refusal-sentence.py (lines 1,30)):
False breaker blame when queue/stage is already empty (LAW.md:43): narrowed = self._claimable_for(employee_id, stage, backed_now) (src/refusal-sentence.py:18) is never compared against _claimable_for(employee_id, stage, set()). Whenever not narrowed for any non-breaker reason (empty stage queue, dependency-blocked, etc.) and any unrelated subject anywhere in the estate is gated (gated_now truthy—always true with 42 gated rows [LIVE]), lines 19-22 discard why and return "the only work it could claim is held by the circuit breaker (...)".
Unactionable estate-wide modes instead of held subject_keys: gated_now = self._gated_modes(backed_now) (src/refusal-sentence.py:17) aggregates modes across the entire estate (backed_off()), so lines 21-22 print e.g. (agent, operational) without naming which subject_key or task/stage blocked this employee.
False hold suffix when backed_now is empty: When backed_now (and gated_now) is empty and not narrowed, lines 24-28 still emit "; no ready ... stage is free for this employee once the circuit breaker's holds are subtracted".
2. Is any refusal recorded with no reason at all?
Could not determine from live data / upstream callers: MEASURED.txt gives no count of NULL/empty refusal reasons, and upstream refusal builders / Kernel.record_dispatch are not in the pack.
CONFIRMED (src/refusal-sentence.py:2,24-29): _refusal_sentence does not validate why. If narrowed is truthy (line 29), an empty why ("") is returned unchanged (silent refusal); if not narrowed and not gated_now (lines 24-28), empty why yields "; no ready ...".
3. 9× refusal-to-dispatch ratio: healthy explanation or 2-minute loop, and how to tell?
Observed ratio and rate: 6906 / 755 = 9.15× (287.75 refusals/hour, 4.80/min; # FILE: src/MEASURED.txt (lines 25,26) [LIVE]). Under an [ASSUMPTION] of a 2-minute poll tick (720 ticks/24h), 6906 / 720 = 9.59 refusals per tick across 24 hours.
Evidence of a loop in the pack ([IN-SAMPLE]): In the 30-minute snapshot (# FILE: src/refusal-sentence.py (lines 6,9)), 336 refusals (11.2/min) named just 9 probation and paused employees—37.3 refusals per employee in 30 minutes (~1.24/min each), directly matching LAW.md:40 ("A loop that says the same thing every tick instead of once"). Because MEASURED.txt lacks per-actor/per-reason 24h series, we cannot determine what exact fraction of the 6,906 is looping vs distinct triggers across the full day.
How to tell from the data (falsifiers):
Skew / cardinality: Group 24h refusals by (employee_id/subject, reason). A loop concentrates thousands of rows (~720/day at 2-min cadence or ~1440/day at 1-min cadence per stuck actor) in a handful of (actor, reason) pairs; healthy explanation shows low repeat count per pair correlated with distinct trigger events.
Inter-arrival periodicity (Δt): Partition timestamps by (actor, reason) and measure ts - prev_ts. A loop spikes sharply at the scheduler/heartbeat interval (e.g., 60s or 120s) with near-zero jitter.
Zero state-delta firing: Join consecutive identical refusals against tasks/employees/automation_gates updates—a loop repeats even when zero state changed between ticks.
Reason validity check: Test "held by the circuit breaker" refusals against _claimable_for(emp, stage, set()) (must be non-empty) and _claimable_for(emp, stage, backed_now) (must be empty).
Smallest upgrade set (ordered, clause-mapped)
Per LAW.md:47-50, each code change must ship with its guard test (mutation-verified), a row in docs/REGRESSION.md, and zero errors/warnings under holon lint --strict.
Clause 5 — Guard breaker attribution and empty why in _refusal_sentence (src/refusal-sentence.py:16-29)
Change: Normalize empty/whitespace why to an explicit fallback; when not narrowed, call self._claimable_for(employee_id, stage, set()) only if backed_now is non-empty. Blame the circuit breaker (lines 19-22) only when backed_now is non-empty and _claimable_for(..., set()) was truthy (backed_now actually removed all ready work). Omit "once the circuit breaker's holds are subtracted" (lines 27-28) whenever not backed_now or not _claimable_for(..., set()). (Refining lines 21-22 to list the specific held subject_keys instead of estate gated_now depends on inspecting _claimable_for's element shape and the out-of-pack task→subject join noted at src/breaker-probe-release.py:28-33.)
Guard test:
With backed_off() -> {"s1"}, _gated_modes(...) -> {"agent"}, _claimable_for(..., set()) -> [], _claimable_for(..., {"s1"}) -> [], why="employee is paused": assert "circuit breaker" not in out and "employee is paused" in out.
With backed_off() -> set(), _claimable_for(...) -> [], why="no work": assert "circuit breaker" not in out.
With _claimable_for(..., set()) -> ["t1"], _claimable_for(..., {"s1"}) -> []: assert "circuit breaker" in out.
With why="", _claimable_for(...) -> ["t1"]: assert out.strip() != "".
Clause 2 — Inspect recent runs and failure counts in probe_from_own_runs (src/dossier-probe.py:33-64)
Change: Query total runs, non-succeeded runs (r.status != 'succeeded'), and the times most recent runs (ORDER BY r.started_at DESC LIMIT ?, without AND r.status = 'succeeded'). Require the latest times runs to all be 'succeeded' to return "ran": True; report "seen" and "failed" when prior failures exist so history is never hidden (line 22). When < times runs succeeded and failed == 0 (e.g., 1 run, 1 success), report unexercised/needs-more-runs rather than "FAILING" (lines 55-58).
Guard test:
Seed 2 older 'succeeded' runs followed by 1 newer 'failed' run: assert res["ran"] is False and failure count/regression is reported.
Seed 1 'succeeded' run and 0 failures: assert res["ran"] is False, "FAILING" not in res["reason"], res["seen"] == 1, res["succeeded"] == 1.
Clause 3 — Populate [breaker] class_checks in instance configuration (ASK.md:29-30)
Change: Configure [breaker] class_checks in the instance config for the classified execution failure classes handled in src/breaker-disposition.py:34-41 so new gates receive a check_id instead of remaining empty (57/57 [LIVE]). (Note: per src/breaker-disposition.py:42-45 [PRIOR], 81.1% of failed runs had None/'unknown' class which has no class_checks key; verify out-of-pack enter_probing, probe-success clearing, and the failure classifier alongside config rollout.)
Guard test: Trigger a classified failure (e.g. boundary="execution", failure_class="missing_dependency") with [breaker] class_checks set and assert the resulting automation_gates row has a non-empty check_id matching config (fails when [breaker] class_checks is unset).
Clause 2 — Include explicit "reason" for adopted units in measured_writes (src/dossier-measured-writes.py:9-12)
Change: Add "reason" (matching _NO_RUNS_NOTE / adopted-unit explanation) to the pop is None return dictionary so adopted units do not report bare zeros indistinguishable from unrun operations/wakes.
Guard test: Call measured_writes(k, adopted_subject) where _population(adopted_subject) returns None; assert res["has_run"] is False and "reason" in res and bool(res["reason"]) (fails without the fix).

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Autonomy Machinery And Dossier Review

61,994  tokens

 User 2:00 PM

You are reviewing a small slice of a working system. Answer the three questions in ASK.md.

Read every file in this pack before answering. The MEASURED file is live state read from the
running instance earlier today; treat it as evidence about behaviour, not intent.

For every claim about code cite file:line. Label each finding CONFIRMED or PLAUSIBLE.

The interesting answers name a cause, a smallest fix, and — where no fix is warranted — what was
checked and why the code is right. "No defect found, here is what I verified" is a complete and
useful answer. A finding you cannot support from these files is worse than none.

Do not propose mechanisms the five clauses in LAW.md do not ask for. Where a change is warranted,
name the guard test that would prove it and say what you would assert.

End with the smallest upgrade set: the ordered changes, each with the clause it serves.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-24-autonomy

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

# FILE: ASK.md (lines 1,53)

# Three questions on the autonomy machinery

The previous review round covered the authority hierarchy, the grading floors and the lifecycle
flip; all ten of its findings were verified (5 fixed, 4 refuted, 1 rejected). This round covers the
three clauses it did **not** touch.

## Q1 — The dossier and the twice-run probe (objective clause 2)

Clause 2 says a quality dossier is generated per automation, and its load-bearing parts are what it
**actually wrote** (measured, not declared), plus a **twice-run regression probe**.

Live state: 187 of 192 lifecycle rows carry a dossier, but only **68** have a probed=1 row.
Nothing is at production, so the gate has never been exercised.

- Is the dossier's "load-bearing" content genuinely measured, or does part rest on what the
automation says about itself?
- The probe is a command the automation itself supplies. What stops a probe that always passes, and
would anything notice?
- 187 dossiers exist but only 68 probes. What does the heartbeat's sweep produce, and does a swept
(unproved) dossier read any differently from a proved one to someone deciding on autonomy?

## Q2 — The breaker (objective clause 3)

Clause 3 says a **class-aware** backoff/circuit-breaker replaces the class-blind time ladder.
Live state: 57 gate rows, 42 gated and 15 retrying, across 56 distinct subjects — and **all 57
have an empty check_id**. [breaker] class_checks is unset in the instance config.

- If every gate lacks a check_id, what releases a gate, and who decides? Trace the release path.
- Is the disposition genuinely class-aware, or does one class dominate in practice? The measured
dispatch outcomes are 6906 refused against 755 dispatched in 24 hours.
- A gate with no bound check is a gate nothing can clear. Is that true here, and what does the
42-subject gated population cost per day?

## Q3 — Refusals (objective clause 5)

Clause 5 says every refusal is **explained** rather than silent. 6906 refusals were recorded in 24
hours against 755 dispatches.

- Sample the refusal population. Does every refusal name a cause a person can act on, or does a
large share say the same unactionable thing?
- Is any refusal recorded with no reason at all?
- A refusal count 9× the dispatch count could be a healthy system explaining itself, or a loop
saying the same thing every two minutes. Which is it here, and how would you tell from the data?

## Rules for your answer

- Cite file:line for every claim about code. Label each finding **CONFIRMED** (you read the code
and the control flow supports it) or **PLAUSIBLE** (it depends on something not in this pack).
- Do not propose machinery the objective does not ask for. The objective's five clauses are the
scope; "while I was here" additions are out of scope.
- Say what you could not determine. A finding you cannot support is worse than no finding.
- Prefer the smallest change that fixes the cause. If the honest answer is "no defect", say so and
say what you checked.

# SECTION LAW

# FILE: LAW.md (lines 1,

**NOTE: the markdown read above is TRUNCATED** (it returned 4981 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.