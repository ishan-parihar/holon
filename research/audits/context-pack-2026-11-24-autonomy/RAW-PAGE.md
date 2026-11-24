# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Pack Baseline & Anchor Reconciliation
Two snapshots appear in this pack and are kept distinct below:
# FILE: src/MEASURED.txt (lines 1,3) [LIVE] (2026-11-24T17:12:50.223904+00:00): automation_lifecycle rows=192 proved=95 at_production=0; gates (gated+probing)=77.
# SECTION ASK / # FILE: ASK.md (lines 1,53) [PRIOR]: earlier snapshot cited in the questions (187 of 192 with dossiers, 68 probed=1, 0 at production; 57 gate rows — 42 gated, 15 retrying — across 56 subjects with empty check_id and [breaker] class_checks unset; 6,906 refused vs 755 dispatched in 24h).
All code findings below apply to the excerpts in # SECTION EVIDENCE. Where controlling callers, helpers, or live sample tables are absent from the pack, findings are marked PLAUSIBLE or explicitly could not determine.
Q1 — The dossier and the twice-run probe (Clause 2)
1. Is the dossier's "load-bearing" content genuinely measured, or does part rest on self-declaration?
What is verified sound (CONFIRMED — no defect in the counting queries):
measured_writes (src/dossier-measured-writes.py:1-37) reads kernel tables via k.wconn (src/dossier-measured-writes.py:8), not self-declared metadata:
outputs and by_kind are counted directly from outputs joined to runs (and dispatches for d.schedule_id) (src/dossier-measured-writes.py:16-25, 28-31).
runs_seen and has_run come from SELECT count(*) ... on runs (src/dossier-measured-writes.py:26-27, 32-33), deliberately separating "never ran" (has_run=False) from "ran and wrote nothing" (has_run=True, outputs=0) (src/dossier-measured-writes.py:4-5).
probe_from_own_runs (src/dossier-probe.py:32-35, 49-50, 69-71) likewise reads runs.status and runs.started_at from k.wconn and stamps "source": "own_runs" plus an explicit "limits" field (src/dossier-probe.py:75, 93-96).
Defect in measured_writes for adopted units (CONFIRMED):
When pop is None (adopted unit), src/dossier-measured-writes.py:10 comments # An adopted unit: no runs, and the reason is stated rather than a zero being reported., yet src/dossier-measured-writes.py:11-12 returns {"outputs": 0, "by_kind": {}, "has_run": False, "runs_seen": 0, "tokens": _token_summary(k, subject)} with no "reason" key (unlike src/dossier-probe.py:29, which returns {"ran": False, "reason": _NO_RUNS_NOTE}). That makes an adopted unit identical in measured_writes to a scheduled automation with total_runs == 0 (src/dossier-measured-writes.py:29-37).
Smallest fix: Include "reason": _NO_RUNS_NOTE (matching contract.py per LAW.md #5) in the pop is None dict at src/dossier-measured-writes.py:11-12.
Guard test: test_measured_writes_distinguishes_adopted_unit_from_unrun_schedule — call measured_writes on an adopted unit (_population returns None) and on a schedule with 0 runs; assert the adopted dict contains a non-empty "reason" key while the unrun schedule reports has_run is False, runs_seen == 0 without the adopted-unit reason.
What could not be determined (PLAUSIBLE / outside pack):
_token_summary (src/dossier-measured-writes.py:12, 36) is not in the pack; the comment at src/dossier-measured-writes.py:34-35 notes [IN-SAMPLE] only 6 runs in 1,074 carry harness usage blocks, so token cost is mostly unmeasured, and how _token_summary surfaces missing usage (as None/unknown vs 0) cannot be verified here.
_population, the outer dossier builder (any declared schedule/unit fields), and how outputs rows or runs.status are written are absent from the pack.
2. What stops a self-supplied probe command that always passes, and would anything notice?
Commanded probe (regression_probe / --probe '<command>') — could not determine (PLAUSIBLE):
Neither regression_probe (src/dossier-probe.py:4) nor the CLI/flip-gate code is in the pack. The comment at src/dossier-probe.py:87-96 implies a commanded probe compares two runs' outputs for equality/determinism ("no output equality was checked"). If regression_probe checks only exit-code 0 and identical outputs across two invocations, a trivial command (e.g., true or echo ok) would pass identically and nothing in that check alone would catch it; whether regression_probe enforces non-empty work/side-effect checks or restricts who supplies the command cannot be determined without that file.
Own-runs fallback (probe_from_own_runs) — two defects in the code that IS in the pack (CONFIRMED):
Regressed automation still returns "ran": True (src/dossier-probe.py:72-82):
When _newest["status"] != "succeeded", _regressed is True (src/dossier-probe.py:72), and lines 78-79 warn: # A Regressed subject is NOT proved... a boolean probed=1 on it would tell the Chair a failing automation may be flipped. Yet src/dossier-probe.py:74 still returns "ran": True. Every other unproved case — including failing runs with total > 0 (src/dossier-probe.py:29, 52, 55) — returns "ran": False. Because the caller setting probed=1 is not in the pack, whether it checks not probe.get("regressed") or only probe.get("ran") is PLAUSIBLE; returning "ran": True here leaves that hazard live.
Interleaved failures between two successes pass as "succeeded twice" (src/dossier-probe.py:32-35, 69-72):
Query 1 (src/dossier-probe.py:32-35) filters AND r.status = 'succeeded' before LIMIT 2, and Query 2 (src/dossier-probe.py:69-71) inspects only the single newest run (LIMIT 1). A history [succeeded (old), failed, succeeded (newest)] yields len(rows) == 2, _regressed = False, "ran": True, and "verdict": "succeeded twice" (src/dossier-probe.py:80-81) — hiding the intervening failure.
Smallest fix (src/dossier-probe.py:32-35, 69-82): Check the newest times runs overall (ORDER BY r.started_at DESC LIMIT ?) so "ran" is True (and "regressed" is False) only when all times newest runs have status == 'succeeded'. When _regressed is True (newest failed) or an intervening failure sits within the newest times runs, return "ran": False, "regressed": True, and a "verdict" naming the regression/unconsecutive history while preserving "runs" and "newest". (Also verify in the out-of-pack caller that probed=1 checks ran and not regressed.)
Guard test: test_own_runs_probe_rejects_regression_and_interleaved_failure — feed [succeeded, succeeded, failed] and [succeeded, failed, succeeded]; assert in both cases res["ran"] is False, res["regressed"] is True, and res["verdict"] != "succeeded twice". Feed [failed, succeeded, succeeded]; assert res["ran"] is True, res["regressed"] is False, res["verdict"] == "succeeded twice".
3. What does the heartbeat's sweep produce, and does an unproved dossier read differently from a proved one?
Historical vs current sweep path (CONFIRMED in docstring / PLAUSIBLE on live wiring):
Previously (2026-11-23 [PRIOR], src/dossier-probe.py:6-13), the sweep lacked a command and emitted {"ran": false, "reason": "no probe command was supplied"}, leaving 125 automations with 0 probed.
probe_from_own_runs (src/dossier-probe.py:15-27) was added to prove automations from their own real runs without a command. Live proved count rose from 0 ([PRIOR]) to 68 (ASK.md [PRIOR]) to 95 of 192 (src/MEASURED.txt:2 [LIVE]), though the heartbeat sweep function itself is not in the pack (PLAUSIBLE that the sweep invokes probe_from_own_runs and that the remaining 97 unproved rows include adopted units, the [IN-SAMPLE] 33 never-run wakes and 7 < 2-success wakes noted at src/dossier-probe.py:46-47, and regressed rows).
How unproved vs proved read to a decision-maker (CONFIRMED in probe_from_own_runs):
Adopted unit: {"ran": False, "reason": _NO_RUNS_NOTE} (src/dossier-probe.py:29).
Never run (total == 0): {"ran": False, "seen": 0, "succeeded": 0, "reason": "it has never run..."} (src/dossier-probe.py:51-54).
Failing (0 < total, < 2 successes): {"ran": False, "seen": total, "succeeded": len(rows), "reason": "... FAILING, not unexercised ..."} (src/dossier-probe.py:55-58).
Proved (_regressed == False): {"ran": True, "source": "own_runs", "verdict": "succeeded twice", "regressed": False, "limits": ...} (src/dossier-probe.py:73-96).
Exception (the two defects in Q1.2): a regressed subject still carries "ran": True (src/dossier-probe.py:74), and an interleaved-failure subject reads identically ("verdict": "succeeded twice", "regressed": False) to a cleanly proved one. How the outer dossier formatter and Chair flip-gate UI render these dicts is absent from the pack (could not determine).
Q2 — The breaker (Clause 3)
1. With every gate lacking check_id, what releases a gate, and who decides? Trace the release path.
What releases it & who decides (CONFIRMED in pack / PLAUSIBLE on auth enforcement & completion):
src/breaker-disposition.py:20-21, 42-44 confirms: a gate must not open on a clock, and when check_id is None (failure_class absent or [breaker] class_checks unset), enter_probing refuses it, so only an operator / Chair release opens it.
Release path trace (src/breaker-probe-release.py:3-26):
Breaker.release(self, subject: str, stage: str, *, by: str = "chair") -> bool (src/breaker-probe-release.py:3) loads row = self.gate(subject, stage) (line 10).
If row is None or row["state"] not in ("gated", "probing"), it returns False (src/breaker-probe-release.py:11-12).
Otherwise it executes UPDATE automation_gates SET state='probing', probe_at=?, note=coalesce(note,'')||' released by '||? WHERE subject_key=? AND stage=? (src/breaker-probe-release.py:13-15) and returns True (line 16).
If the subsequent probe run fails, record_probe_failure (src/breaker-probe-release.py:18-26) sets state='gated', probe_at=NULL, gated_at=_now() without refunding retries/streak (lines 19-22, verified sound — stops flapping automations from regaining full retry budgets).
Two gaps / unverified edges on the release path:
Breaker.release does not verify by == "chair" (src/breaker-probe-release.py:3, 13-15); whether the CLI/command registry enforces Chair-only authority (LAW.md #8) is outside the pack (PLAUSIBLE).
release() always sets state='probing' (src/breaker-probe-release.py:14), never opening/deleting the row. Lines 6-8 explain probing is allowed in release() for cases including "work deleted, dispatch crashed before it created a run, schedule retired meanwhile". If work was deleted or a schedule retired, no probe run will ever occur to clear 'probing' (and record_probe_success / is_gated / retire are absent from the pack — PLAUSIBLE contributor to gates (gated+probing)=77 in src/MEASURED.txt:3 [LIVE]).
2. Is the disposition genuinely class-aware, or does one class dominate in practice?
disposition_for code is class-aware inside execution (CONFIRMED — no defect in disposition_for):
Checked every branch of src/breaker-disposition.py:11-52:
Unknown boundary raises ValueError (lines 11-13).
dispatch crashes get ("operational", 1) (lines 14-26; operational refusals do not enter disposition_for at all, lines 24-25).
contract_rubric -> ("rubric", max(0, vocab.BREAKER_THRESHOLDS["rubric"] - 1)) (lines 27-28); verification_efficacy -> ("efficacy", 0) (lines 29-30).
execution (lines 31-52): operational classes (permission, missing_dependency, invalid_configuration, tools_refused) -> ("operational", 0) (lines 33-34); command_error -> ("efficacy", 0) (lines 35-38); transient classes (route_timeout, deadline, no_output) -> ("agent", max(0, BREAKER_THRESHOLDS["agent"] - 1)) (lines 39-40); None/"unknown" -> ("agent", 1) (lines 48-49); other named classes -> ("agent", max(0, BREAKER_THRESHOLDS["agent"] - 1)) (lines 50-52).
One bucket dominates in practice — upstream classifier & config, not disposition_for (CONFIRMED in comment / PLAUSIBLE upstream):
Per src/breaker-disposition.py:4-5, 44-45 ([IN-SAMPLE]), 615 of 758 failed runs (81.1%) arrive with failure_class absent (None/unknown), collapsing 81.1% of failures into the single ("agent", 1) fallback (lines 48-49). (vocab.BREAKER_THRESHOLDS and the upstream classifier are outside the pack.)
Furthermore, because [breaker] class_checks is unset (ASK.md [PRIOR]), even the remaining 18.9% classified failures receive an empty check_id (57/57 gate rows).
Note on 6,906 refusals (ASK.md [PRIOR]): refusals are dispatch-time outcomes, not run failures routed through disposition_for (src/breaker-disposition.py:24-25).
3. "A gate with no bound check is a gate nothing can clear." True? And daily cost of the 42-subject gated population?
"Nothing can clear it" — False as stated, True for automatic re-arming (CONFIRMED):
Chair/operator Breaker.release() (src/breaker-probe-release.py:3-16) moves any gated row to probing regardless of check_id. What cannot run when check_id is empty ([breaker] class_checks unset or failure_class NULL) is automatic enter_probing (src/breaker-disposition.py:42-44), forcing manual Chair release on every gate (42 gated / 57 total in ASK.md [PRIOR]; 77 gated+probing in src/MEASURED.txt:3 [LIVE]).
Daily cost of the 42-subject gated population — missing numbers stated explicitly:
Direct harness token/compute cost: $0/day (gated work is refused before dispatch; moreover token usage is only reported on 6 / 1,074 runs anyway, src/dossier-measured-writes.py:35 [IN-SAMPLE], and no unit dollar/token rates are in the pack).
Blocked task backlog & daily refusal/opportunity cost (numbers absent from pack):
Absent numbers: (1) firing cadence (runs/day) and business value per missed run of the 42 gated subjects, (2) Chair release labor minutes/gate, (3) exact share of the 6,906 daily refusals (ASK.md [PRIOR]) caused by those 42 gated subjects vs idle queues/probation/paused employees (note src/refusal-sentence.py:6-9 [IN-SAMPLE] shows 336 refusals in 30 min were falsely blamed on 37 gates!), and (4) heartbeat polling period.
Conditional estimates under stated assumptions:
Blocked tasks: Using the in-pack snapshot 37 gated subjects holding 244 tasks (src/refusal-sentence.py:6 [IN-SAMPLE], mean 244 / 37 ≈ 6.59 tasks/subject) and assuming uniform density, 42 gated subjects (ASK.md [PRIOR]) hold ~277 tasks (or ~508 tasks across 77 gated+probing rows in src/MEASURED.txt:3 [LIVE]).
Refusal churn bound: Assuming a 2-minute tick (720 ticks/day, per ASK.md Q3) and 1 refusal/tick per active gated wake/employee slot, just k continuously-gated wake slots generate 720 × k refusal records/day (e.g., k = 10 accounts for 7,200/day, matching the 6,906/day magnitude). Exact attribution requires per-refusal logs absent from the pack.
Q3 — Refusals (Clause 5)
1. Sample the refusal population: actionable causes vs same unactionable thing?
Live refusal sample is absent from the pack — could not sample directly (src/MEASURED.txt has only 3 summary counters).
What IS verified in src/refusal-sentence.py:
What was fixed (CONFIRMED — no defect in the _without empty-queue guard):
Previously (2026-11-24 [IN-SAMPLE], src/refusal-sentence.py:5-10), 37 gated subjects holding 244 tasks caused 336 refusals in 30 minutes across 9 probation and paused employees to all say "the only work it could claim is held by the circuit breaker", even while 439 tasks were claimable. Now src/refusal-sentence.py:18, 26-31, 36-49 compares narrowed (with backed_now) against _without (with set()), so empty queues no longer blame the breaker and return f"{why}; no ready {stage or 'requested'} stage is free for this employee" (line 49).
Two remaining defects in _refusal_sentence (CONFIRMED):
Estate-wide modes reported on a per-employee refusal (src/refusal-sentence.py:16-17, 34): backed_now = set(self.backed_off()) is the estate-wide gated set (line 5, 16), and gated_now = self._gated_modes(backed_now) (line 17) takes no employee_id or stage. Line 34 prints all of sorted(gated_now) in "the only work it could claim is held by the circuit breaker (...)". If unrelated subjects elsewhere hold "rubric"/"operational" gates while this employee's task is held only by "agent", the refusal names modes that did not block this employee.
Caller's why is silently discarded when a gate holds work (src/refusal-sentence.py:31-35): Unlike line 49 (f"{why}; ..."), line 33 drops why completely (return "the only work it could claim is held by the circuit breaker (...)"). If a caller passes a specific primary gate in why (e.g., "employee on probation" or "paused"), _refusal_sentence overwrites the true gate with the breaker (LAW.md defect shape #4; note emp at line 1 is also unused).
Smallest fix (src/refusal-sentence.py:16-17, 31-35, 49-50):
Scope the modes formatted in line 34 to the gates holding employee_id/stage's own claimable work rather than estate-wide _gated_modes(backed_now); preserve non-empty why on lines 31-35 (or prepend f"{why}; " when why is not generic/redundant) instead of overwriting it; and fall back safely if why.strip() is empty on lines 49-50.
Guard test: test_refusal_sentence_scopes_modes_and_preserves_nonempty_why — (1) seed estate gates [(subj_A, "operational"), (subj_B, "rubric")] where emp only has ready work on subj_A, and assert the returned string contains "operational" and not "rubric"; (2) call with why="employee paused" and a breaker-held task, and assert "employee paused" is preserved; (3) call with why="" and narrowed=True, and assert the output is non-empty.
2. Is any refusal recorded with no reason at all?
Could not determine from live rows or Kernel.record_dispatch (neither live refusal rows nor the refusal persistence code is in the pack; src/breaker-disposition.py:24-25 only confirms that operational refusals are not recorded in the breaker).
Inside _refusal_sentence (CONFIRMED): When narrowed is truthy (src/refusal-sentence.py:50), or when "circuit breaker" in why (src/refusal-sentence.py:32, 35), _refusal_sentence returns why verbatim — so an empty why == "" is returned empty (""), and on line 49 (not narrowed) why == "" yields "; no ready ..." with a dangling semicolon. (Whether any caller passes why="" is PLAUSIBLE / unverified without callers.)
3. 6,906 refusals vs 755 dispatches (9.15×): healthy system explaining itself or a 2-minute loop? How to tell from the data?
Rate arithmetic (ASK.md [PRIOR] & src/refusal-sentence.py:6-8 [IN-SAMPLE]):
6,906 / 755 = 9.15× in 24h (287.8/hour = 4.80 refusals/min).
The in-pack measurement (src/refusal-sentence.py:6-8) recorded 336 identical refusals in 30 minutes (11.2 refusals/min) across just 9 probation and paused employees (37.3 refusals per employee in 30 min) — directly showing a polling loop logging the same refusal repeatedly.
Because _refusal_sentence (src/refusal-sentence.py:1-50) is stateless and has no deduplication, and 10 permanently-refused slots on a 2-minute heartbeat (720 ticks/day) produce 7,200 identical refusals/day, it is PLAUSIBLE that the 6,906 figure is dominated by a per-tick loop (LAW.md defect shape #2), though cannot be confirmed without the 24h refusal table.
How to tell definitively from the live refusal table:
Run-length / transition ratio: Order refusal rows by timestamp partitioned by (employee_id, stage) (or subject_key) and count state transitions (reason != prev_reason) vs total rows. A healthy system logs ~1 row per state transition or legitimate schedule miss; a loop shows total_rows >> transitions with long runs of identical reasons at constant Δt (e.g., ~120s).
Concentration & reason breakdown: Group count(*) and median(Δt) by (employee_id, reason). If a small cohort (e.g. ~10 paused/probation/idle employees or the 42 gated subjects) accounts for the majority of the 6,906 at fixed tick cadence — especially repeating "no ready ... stage is free" or identical breaker holds — it is a tick loop rather than distinct actionable work refusals.
Smallest Upgrade Set (Ordered by Clause & Verification Status)
(Per LAW.md, each confirmed code fix requires its guard test, a row in docs/REGRESSION.md, and zero errors/warnings under holon lint --strict.)
Clause 2 — Fix regressed and non-consecutive probe passes (src/dossier-probe.py:32-35, 69-82) [CONFIRMED]:
Require the newest times runs overall (ORDER BY r.started_at DESC LIMIT ?) to all be 'succeeded' for "ran": True and "regressed": False; return "ran": False, "regressed": True whenever the newest run failed or an intervening failure sits inside the newest times runs. (Plus verify out-of-pack caller sets probed=1 only when ran and not regressed — PLAUSIBLE.)
Guard test: test_own_runs_probe_rejects_regression_and_interleaved_failure (assert ran is False, regressed is True on [succeeded, succeeded, failed] and [succeeded, failed, succeeded], and ran is True, regressed is False on [failed, succeeded, succeeded]).
Clause 2 — Add "reason" on adopted units in measured_writes (src/dossier-measured-writes.py:9-12) [CONFIRMED]:
Return "reason": _NO_RUNS_NOTE when pop is None so adopted units are distinct from unrun schedules (total_runs == 0).
Guard test: test_measured_writes_distinguishes_adopted_unit_from_unrun_schedule (assert adopted unit dict has non-empty "reason" while unrun schedule has has_run is False, runs_seen == 0 without the adopted-unit reason).
Clause 5 — Scope breaker modes to employee work and preserve/guard why (src/refusal-sentence.py:16-17, 31-35, 49-50) [CONFIRMED]:
Compute breaker modes only for the gates holding (employee_id, stage)'s claimable tasks rather than estate-wide self._gated_modes(backed_now), preserve non-empty caller why on lines 31-35, and prevent empty why passthrough on lines 49-50.
Guard test: test_refusal_sentence_scopes_modes_and_preserves_nonempty_why (assert only the employee's blocking gate mode appears, why="employee paused" is retained when a task is gated, and why="" never returns "").
Clause 3 — Enable automatic re-arming & reduce unclassified fallback ([breaker] class_checks config + upstream classifier + stale-probing retirement check; outside pack) [PLAUSIBLE]:
Configure [breaker] class_checks for classified failure classes so check_id is populated for enter_probing, classify upstream failures beyond the current 18.9% (615/758 unclassified at src/breaker-disposition.py:44), and audit out-of-pack is_gated/retirement paths for probing gates whose work/schedule was deleted (src/breaker-probe-release.py:6-8).
Clause 5 — Deduplicate steady-state refusals per transition edge (out-of-pack dispatch/refusal recorder) [PLAUSIBLE]:
Record refusal explanations once per (employee_id, stage, reason) state change rather than re-logging unchanged empty-queue, paused, or gated refusals every tick (LAW.md defect shape #2; src/refusal-sentence.py:6-8; ASK.md 6,906 vs 755).
Clause 2 — Verify commanded probe oracle in regression_probe (out-of-pack) [PLAUSIBLE]:
Inspect regression_probe (src/dossier-probe.py:4) and gate checks so an automation cannot clear the probe gate with a vacuous self-supplied command (true / echo ok).

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Reviewing System Autonomy Machinery

60,629  tokens

 User 10:51 PM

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

# FILE: LAW.md (lines 1,5

**NOTE: the markdown read above is TRUNCATED** (it returned 4981 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.