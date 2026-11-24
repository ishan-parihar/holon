# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Evidence & Snapshot Reconciliation
Before answering Q1–Q3, note that the pack contains two snapshots from 2026-11-24:
# FILE: src/MEASURED.txt (lines 1,3) (2026-11-24T18:25:54.452805+00:00) [LIVE]: automation_lifecycle rows=192 proved=95, gates (gated+probing)=77.
# FILE: ASK.md (lines 1,53) (lines 10-11, 24-28, 36) [PRIOR]: 187 of 192 rows with dossiers, 68 with probed=1, 0 at production; 57 gate rows (42 gated, 15 retrying, 56 distinct subjects, all 57 with empty check_id, [breaker] class_checks unset); 6906 refused vs 755 dispatched in 24h. (These figures predate MEASURED.txt, or cover fields absent from MEASURED.txt.)
Q1 — The dossier and the twice-run probe (Clause 2)
1. Is the dossier's "load-bearing" content genuinely measured, or does part rest on what the automation says about itself?
Measured parts verified — CONFIRMED (# FILE: src/dossier-measured-writes.py (lines 1,39), # FILE: src/dossier-probe.py (lines 1,99)):
measured_writes (src/dossier-measured-writes.py:16-33) counts outputs grouped by o.kind and runs_seen (total_runs) directly from kernel SQLite tables (outputs, runs, dispatches) via _population(subject), not from declared manifests. It cleanly separates has_run from outputs == 0 (src/dossier-measured-writes.py:4-5, 32-33). No defect found in the SQL output/run counting path itself (caveat: _population and _token_summary are absent from the pack; inline note at src/dossier-measured-writes.py:35 reports harness token usage was only present on 6 runs in 1,074 [PRIOR]).
probe_from_own_runs (src/dossier-probe.py:33-36, 50-51, 70-72) likewise reads kernel runs rows and r.status directly.
Defect in measured_writes for adopted units — CONFIRMED (src/dossier-measured-writes.py:9-12):
Line 10 comments # An adopted unit: no runs, and the reason is stated rather than a zero being reported., yet lines 11-12 return {"outputs": 0, "by_kind": {}, "has_run": False, "runs_seen": 0, "tokens": ...} with no "reason" field (unlike probe_from_own_runs at src/dossier-probe.py:30, which returns {"ran": False, "reason": _NO_RUNS_NOTE}).
Smallest fix: Return "reason": _NO_RUNS_NOTE (matching contract.py shape per Law 5) in the pop is None branch (src/dossier-measured-writes.py:11-12).
Could not determine — PLAUSIBLE / Absent from pack:
The full dossier assembler, holon lifecycle dossier renderer, _population, and _token_summary are not in the pack, so we cannot verify whether other dossier sections outside measured_writes and probe_from_own_runs pull self-declared text from unit/operation definitions, or whether automations perform external side effects not written to outputs.
2. The probe is a command the automation itself supplies. What stops a probe that always passes, and would anything notice?
For commanded probes (regression_probe / --probe '<command>') — PLAUSIBLE / Absent from pack:
regression_probe is referenced only in docstrings/notes (src/dossier-probe.py:5-9, 96-97); its implementation is not in the pack. Nothing visible in these files validates what --probe '<command>' executes. If regression_probe only executes the supplied command twice and checks exit status 0 + output equality, a trivial command like true or echo ok passes deterministically without exercising the automation.
Because measured_writes is measured separately from runs/outputs, a human Chair reviewing the dossier at the Clause-1 flip gate could notice outputs: 0 alongside probed=1, if the dossier presents both and if the flip gate isn't satisfied blindly by probed=1. Without regression_probe and the dossier/flip-gate code, we cannot confirm whether the command string itself is stored in the dossier or checked.
For probe_from_own_runs (the automatic fallback when no command is supplied) — CONFIRMED defects (src/dossier-probe.py:21-22, 33-36, 70-85):
Interleaved failures hidden: src/dossier-probe.py:33-36 filters AND r.status = 'succeeded' before ORDER BY r.started_at DESC LIMIT ? (times=2), and _newest (lines 70-72) inspects only the single latest run (LIMIT 1). A flaky automation with history [run1: succeeded, run2: failed, ..., runN: succeeded] (or [newest: succeeded, prev: failed, prev2: succeeded]) gets "verdict": "succeeded twice", "regressed": False (lines 81-83) with zero failure count reported—contradicting lines 21-22 ("a failure or a timeout in the history is reported rather than hidden").
Regressed subjects still return "ran": True: When _regressed is True (line 73), line 75 still returns "ran": True alongside "regressed": True (line 83). Lines 79-80 note a regressed automation must not get probed=1, but the caller setting probed is not in the pack (PLAUSIBLE risk if the caller only inspects probe["ran"]).
In-flight run edge case: line 73 (_newest["status"] != "succeeded") flags a currently 'running' run as regressed.
Smallest fix: In probe_from_own_runs (src/dossier-probe.py:33-85), read the newest times terminal runs (ORDER BY r.started_at DESC, r.id DESC LIMIT ? without pre-filtering status = 'succeeded'), set _regressed = len(recent) < times or any(r["status"] != "succeeded" for r in recent), include "seen" and "failed" counts from the full {where} population so historical failures are never hidden, and verify the caller sets probed = int(bool(probe.get("ran") and not probe.get("regressed"))).
3. 187 dossiers exist but only 68 probes. What does the heartbeat's sweep produce, and does a swept (unproved) dossier read any differently from a proved one to someone deciding on autonomy?
Timeline & cause of the unproved gap:
Originally (2026-11-23 [PRIOR], src/dossier-probe.py:13-14), the sweep had no probe command (to avoid side effects) and attached {"ran": False, "reason": "no probe command was supplied"} (lines 5-9), leaving 125 dossiers and 0 probed.
Adding probe_from_own_runs raised proved counts to 68 (ASK.md:10 [PRIOR]) and 95 of 192 (src/MEASURED.txt:2 [LIVE]).
Remaining unproved rows (192 - 95 = 97 [LIVE]) correspond to subjects where probe_from_own_runs cannot prove twice-run success:
Adopted units (pop is None): src/dossier-probe.py:26-30 returns {"ran": False, "reason": _NO_RUNS_NOTE} (no kernel runs exist; cf. the 5 adopted units noted at src/mis-tiered-predicate.py:5-6 [PRIOR]).
Never ran (total == 0): e.g. 33 wakes (src/dossier-probe.py:47 [PRIOR]) -> ran: False, seen: 0, succeeded: 0.
Failing (total > 0, succeeded < 2): e.g. 7 wakes (src/dossier-probe.py:47-48 [PRIOR]) -> ran: False, seen: total, succeeded: len(rows).
Regressed (>= 2 historical successes, newest failed): regressed: True, verdict: "regressed since: the newest run did not succeed" (src/dossier-probe.py:73-83).
Does a swept (unproved) dossier read differently? — CONFIRMED inside probe_from_own_runs, PLAUSIBLE at caller/CLI:
Inside probe_from_own_runs (src/dossier-probe.py:26-98), every unproved state carries a distinct reason/verdict, and proved own_runs results explicitly include "limits" warning that two real firings are not a determinism check (lines 94-97).
Exceptions / unverified boundaries: (a) measured_writes omits "reason" on adopted units (src/dossier-measured-writes.py:11-12, CONFIRMED); (b) "ran": True on _regressed=True (src/dossier-probe.py:75) could mislead if the unseen caller only inspects ran; (c) why 5 of 192 rows lacked a dossier in ASK.md:10 ([PRIOR]), and how the CLI summary table formats dossier + probed for the Chair, cannot be verified because the sweep caller and CLI formatter are absent from the pack (PLAUSIBLE).
(Verified clean on Clause 4 tiering: _runs_a_holon_command at # FILE: src/mis-tiered-predicate.py (lines 1,12) line 11 correctly avoids matching .../holon/departments/... script paths; no fix warranted.)
Q2 — The breaker (Clause 3)
1. If every gate lacks a check_id, what releases a gate, and who decides? Trace the release path.
Trace in visible code — CONFIRMED (# FILE: src/breaker-disposition.py (lines 1,56), # FILE: src/breaker-probe-release.py (lines 1,34)):
Automatic recovery (enter_probing, referenced at src/breaker-disposition.py:43) requires a check_id bound via [breaker] class_checks. Because [breaker] class_checks is unset (ASK.md:25 [PRIOR]) and "a gate must not open on a clock" (src/breaker-disposition.py:21), no automated mechanism can move any of the 57 ([PRIOR]) / 77 ([LIVE]) gates out of gated.
The only release path when check_id is empty is manual operator release via Breaker.release(subject, stage, by="chair") (src/breaker-probe-release.py:3-16):
row = self.gate(subject, stage) (line 10).
Rejects (return False) if missing or state not in ("gated", "probing") (lines 11-12; thus 'retrying' rows — 15 in ASK.md:24 [PRIOR] — are untouched).
Updates automation_gates to state='probing', probe_at=_now(), appending ' released by ' || by to note (lines 13-15). (Allowing 'probing' as input lets an operator refresh probe_at if a prior probe never ran; lines 6-8.)
From 'probing':
If the probe run fails, Breaker.record_probe_failure (src/breaker-probe-release.py:18-26) sets state='gated', probe_at=NULL, gated_at=_now() without resetting retry streak, preventing retry-budget refunds on flapping subjects (lines 19-22). No defect found in release or record_probe_failure.
Could not determine (PLAUSIBLE / absent from pack): record_probe_success (what opens/clears 'probing' upon success), enter_probing, is_gated/backed_off (including whether 'probing' blocks concurrent claims and why MEASURED.txt:3 [LIVE] aggregates gates (gated+probing)=77), and the CLI actor-class check enforcing Chair-only authority on release (Law 8) are not in this pack.
2. Is the disposition genuinely class-aware, or does one class dominate in practice? (6906 refused vs 755 dispatched in 24h)
At retry-budget / mode selection (disposition_for) — CONFIRMED class-aware (src/breaker-disposition.py:1-56):
disposition_for genuinely branches on boundary (lines 11-30) and inside execution branches on failure_class (lines 32-55):
"permission", "missing_dependency", "invalid_configuration", "tools_refused" → ("operational", 0) (lines 33-34)
"command_error" → ("efficacy", 0) (lines 35-38)
"route_timeout", "deadline", "no_output" (and any other named class) → ("agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)) (lines 39-40, 53-55)
None / "unknown" → ("agent", 1) (lines 51-52), protecting unclassified runs (now only 19 of 912 = 2.1% vs 615 of 758 = 81.1% on 2026-11-20 [PRIOR], lines 44-46).
Minor note: docstring lines 4-5 says the class only picks the budget inside execution, though lines 33-55 pick both mode and budget; and line 53-54 says "keeps the class's own budget" while line 55 uses vocab.BREAKER_THRESHOLDS["agent"].
At gate recovery (check_id) — CONFIRMED class-blind in practice (ASK.md:24-25 [PRIOR]):
Because [breaker] class_checks is unset in instance config, every gated row regardless of failure_class has an empty check_id (57 of 57 [PRIOR]). Thus the recovery half of the breaker is completely class-blind.
Which class dominates & relation to 6906 refused — PLAUSIBLE / Absent from pack:
Neither vocab.py (BREAKER_THRESHOLDS), the class breakdown of the 912 failed runs (97.9% classified [PRIOR]), nor the per-class breakdown of the 57 ([PRIOR]) / 77 ([LIVE]) gates is in the pack, so we cannot confirm whether one failure class dominates the breaker.
Note also that 6906 refused (ASK.md:27 [PRIOR]) is not a measure of breaker inputs: src/breaker-disposition.py:25 confirms dispatch refusals are deliberately never routed to disposition_for (only crashes are).
3. A gate with no bound check is a gate nothing can clear. Is that true here, and what does the 42-subject gated population cost per day?
Is nothing able to clear it?
Strictly false, autonomously true (CONFIRMED): A human/Chair can clear it via Breaker.release (src/breaker-probe-release.py:3-15) followed by a successful probe run. However, nothing automated can clear it (src/breaker-disposition.py:21, 42-43), and the live gate population grew from 57 (42 gated + 15 retrying, ASK.md:24 [PRIOR]) to 77 (gated+probing, src/MEASURED.txt:3 [LIVE]).
Daily cost of the 42-subject gated population — Missing numbers & stated-assumption arithmetic:
Absent numbers needed: (1) current count of tasks held behind the 42 gated subjects; (2) wake/poll cadence and schedule frequencies of those 42 subjects; (3) share of the 6906 daily refusals caused by those 42 subjects vs non-breaker causes; (4) harness token/dollar cost per run or per blocked output (token usage is known on only 6 of 1,074 runs, src/dossier-measured-writes.py:35 [PRIOR]; dispatch refusals likely execute before harness launch, though record_dispatch is absent).
What is known + stated assumptions:
Stalled throughput: Prior snapshot (src/refusal-sentence.py:6-7 [PRIOR]) recorded 37 gated subjects holding 244 blocked tasks (244 / 37 = 6.59 tasks/subject). Under a stated linear assumption (6.59 × 42), 42 gated subjects block roughly ~277 tasks [ASSUMPTION] until manually released.
Chair toil: 42 ([PRIOR]) to 77 ([LIVE]) manual Breaker.release triage/release actions.
Polling/refusal noise: Under a stated 2-minute heartbeat assumption (ASK.md:41 → 720 ticks/day [ASSUMPTION]), even ~10 unclaimable/paused/gated subjects evaluated per tick yield 7,200 refusals/day (same order as 6,906 [PRIOR]).
Q3 — Refusals (Clause 5)
1. Sample the refusal population. Does every refusal name a cause a person can act on, or does a large share say the same unactionable thing?
Confirmed historical/prior misattribution & unactionable pattern (# FILE: src/refusal-sentence.py (lines 1,50)):
We do not have the live 6906-row refusal sample in the pack (UNCONFIRMED for the current 24h distribution).
However, src/refusal-sentence.py:5-10 documents a 2026-11-24 [PRIOR] measurement: 336 refusals in 30 minutes across nine probation and paused employees all falsely read "the only work it could claim is held by the circuit breaker", while 439 tasks were claimable once gates were subtracted. Similarly, empty-queue refusals previously appended "once the circuit breaker's holds are subtracted" (lines 39-45). Both sent operators to the breaker for refusals the breaker did not cause.
Confirmed remaining defects in _refusal_sentence (src/refusal-sentence.py:16-50):
Although lines 26-30 and 49 fixed the empty-queue false blame (_without = self._claimable_for(employee_id, stage, set())), two actionable-cause defects remain:
Estate-wide modes instead of specific blocking gate (src/refusal-sentence.py:16-17, 31-34): When the breaker did block work (gated_now and not narrowed and _without), gated_now = self._gated_modes(backed_now) (line 17) reads the entire estate's backed_off() set (57 [PRIOR] / 77 [LIVE] gates). Reporting "held by the circuit breaker ({', '.join(sorted(gated_now))})" (lines 33-34) dumps all gated modes estate-wide without identifying which subject/stage gate blocked this employee.
Overwriting why (src/refusal-sentence.py:32-34): If "circuit breaker" not in why, lines 33-34 discard why completely. If _refusal_sentence is called for a paused/probation employee (why="probation...") whose stage tasks happen to be held by a gate, the operator still loses the employee-level cause.
Smallest fix: Compute the blocking gate subject(s)/mode(s) specifically for (employee_id, stage) (comparing _claimable_for(..., set()) against _claimable_for(..., backed_now)), name those specific subject(s)/mode(s), and append to non-empty why rather than overwriting why.
2. Is any refusal recorded with no reason at all?
Could not determine (UNCONFIRMED): Neither the refusal table/sample nor the refusal recorder (Kernel.record_dispatch, referenced at src/breaker-disposition.py:25) nor _refusal_sentence's callers are in this pack.
Confirmed hazard in _refusal_sentence (src/refusal-sentence.py:49-50): _refusal_sentence does not guard against an empty why (""). If a caller passes why="", line 49 produces "; no ready <stage> stage is free for this employee" and line 50 returns "" (silent refusal). Smallest fix: normalize empty why before formatting so _refusal_sentence never returns an empty string or leading "; ".
3. A refusal count 9× the dispatch count could be a healthy system explaining itself, or a loop saying the same thing every two minutes. Which is it here, and how would you tell from the data?
Diagnosis: 6906 / 755 = 9.15× (ASK.md:27, 36 [PRIOR]). The evidence in src/refusal-sentence.py:6-9 (336 refusals in 30 minutes = 11.2 refusals/min across nine probation and paused employees [PRIOR]) confirms at least a large portion came from a polling loop repeating the same refusal every tick (LAW.md defect shape #2: "A loop that says the same thing every tick instead of once"). Under an [ASSUMPTION] of a 2-minute tick (720 ticks/day, ASK.md:41), 9 perpetually ineligible employees produce 9 × 720 = 6,480 refusals/day—nearly matching the 6,906 total (6,906 / 720 = 9.59 refusals/tick). Because the live refusal rows and dispatch scheduler are absent from the pack, the exact proportion of 6,906 attributable to that loop today is PLAUSIBLE rather than measured.
How to tell from the data:
Group the 24h refusal log (n = 6906) by (employee_id, normalized_reason): compute count, distinct (employee_id, reason) pairs, and inter-arrival gap Δt per pair. A healthy event-driven system has high tuple diversity and irregular Δt; a 2-minute loop concentrates most of 6906 in a handful of pairs with count ≈ 720 and median Δt ≈ 120s (low variance).
Check consecutive identical (employee_id, reason) rows with zero intermediate state changes (same authority/paused status, same automation_gates snapshot, same ready-task set).
Smallest Upgrade Set (Ordered, with Clauses & Guard Tests)
(All code changes under holon/ must stay stdlib-only per Law 1, use vocab.py/contract.py per Law 5, add a docs/REGRESSION.md row, and pass holon lint --strict.)
Configure [breaker] class_checks in instance config and bind check_id on matching gated rows — Clause 3
Why: Unblocks automated enter_probing for checkable operational/transient classes without adding a prohibited time-based auto-open (assuming unseen enter_probing / record_probe_success behave as commented). Leave uncheckable/rework classes (command_error, None, unknown) unbound so they still require rework or Chair Breaker.release.
Guard test: Create gates for checkable (missing_dependency, route_timeout) and uncheckable (command_error, None) classes under instance config; assert checkable gates have non-empty check_id and transition via enter_probing, while uncheckable gates remain gated until Breaker.release(..., by="chair"). (Fails currently because [breaker] class_checks is unset.)
Fix probe_from_own_runs (src/dossier-probe.py:33-85) to inspect the newest times consecutive terminal runs and expose failure counts, and verify caller rejects regressed=True for probed=1 — Clause 2
Why: Stops interleaved failures from returning "succeeded twice", regressed=False and prevents regressed subjects from falsely passing as proved.
Guard test: Record [run1: succeeded, run2: failed, run3: succeeded] for a subject and call probe_from_own_runs(k, subject, times=2); assert res["regressed"] is True, res["verdict"] != "succeeded twice", and res["failed"] == 1 (plus seen == 3). Fails without fix because pre-filtering status='succeeded' skips run2 and _newest only checks run3.
Include "reason": _NO_RUNS_NOTE in measured_writes (src/dossier-measured-writes.py:9-12) when pop is None — Clause 2 & Clause 4
Why: Matches its own docstring and probe_from_own_runs so adopted units in the dossier explain why outputs and runs_seen are 0.
Guard test: Call measured_writes(k, adopted_subject) where _population returns None; assert res["has_run"] is False and bool(res.get("reason")). Fails without fix (KeyError / absent "reason").
Narrow _refusal_sentence (src/refusal-sentence.py:16-17, 31-35, 49-50) to name only the blocking gate subject(s)/mode(s) for (employee_id, stage), preserve why, and guard empty why — Clause 5
Why: Eliminates estate-wide gate mode leaks, stops hiding employee-level causes like probation/paused, and prevents silent "" or "; ..." refusals.
Guard test: Seed two gated subjects—sub_other (efficacy) unrelated to employee E, and sub_mine (agent) holding E's only ready stage task—and call _refusal_sentence(emp, E, stage, "employee paused"); assert sub_mine/agent and "employee paused" appear in the output while efficacy does not; also assert _refusal_sentence(emp, E, stage, "") returns a non-empty string not starting with ";". Fails without fix (efficacy leaks via sorted(gated_now) and "employee paused" is overwritten).
Unverified dependency check before modifying dispatch logging (PLAUSIBLE — unseen code): Inspect the 24h 6906 refusal rows (Δt and (employee_id, reason) cardinality) and Kernel.record_dispatch / wake loop; if confirmed to be repeating unchanged tick refusals, deduplicate unchanged consecutive refusals per (employee_id, reason) at the recorder rather than silencing refusals — Clause 5 (and inspect unseen regression_probe to ensure the probe command string/outputs are persisted in the dossier under Clause 2).

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Reviewing Autonomy Dossier And Probe

58,113  tokens

 User 11:56 PM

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