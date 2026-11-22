# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Round 35 Review: breaker.py and lifecycle.py
1. Is the reader-vs-writer shape gone?
No — it is not gone. Reading # FILE: holon/execution/breaker.py (lines 1,466) and # FILE: holon/execution/lifecycle.py (lines 1,232) end to end shows two confirmed instances inside these two files (one introduced by Round 33's widening of gated_task_ids, one in sweep_orphans vs work lifecycle statuses), plus one residual mismatch in lifecycle.py already partially worked around outside the pack in Round 34, and one plausible cross-file mismatch depending on callers outside the pack.
Finding 1A (8th instance) — gated_task_ids reads (template|work, ANY stage), while record_run_outcome / subject_for writes and clears only (single_key, t.stage) [confirmed]
Locators: # FILE: holon/execution/breaker.py (lines 1,466) — gated_task_ids, subject_for, record_run_outcome, Breaker.record_success, Breaker.is_probing, Breaker.record_probe_failure, Breaker.revert_stale_probes; # SECTION A-STATE, # FILE: research/audits/context-pack-2026-11-22-round-35/FIXES.md (lines 1,63) (§5b(i)); # SECTION E-LEDGER, # FILE: research/audits/context-pack-2026-11-22-round-35/LEDGER-NEW.md (lines 1,4) (Round 33).
Mechanism: Round 33 widened gated_task_ids along two axes so it excludes ready tasks of work w whenever automation_gates has state = 'gated' matching:
either 'template:' || substr(w.requested_by, 11) or 'work:' || w.id for a recurring work (w.requested_by LIKE 'recurring:%'); and
any stage (the g.stage = t.stage filter was removed so gates on other task stages or on boundaries like 'dispatch' stop the work).
Meanwhile, record_run_outcome (the run-completion writer/clearer) still resolves task_id via subject_for(conn, task_id), which returns only one (key, stage):
strictly 'template:' + template (never 'work:' + work_id) when w.requested_by starts with 'recurring:'; and
strictly t.stage (never a boundary such as 'dispatch', 'contract_rubric', or 'verification_efficacy', nor another stage).
Then record_run_outcome calls b.record_success(key, stage) (DELETE FROM automation_gates WHERE subject_key=? AND stage=?) on success, or b.is_probing(key, stage) / b.record_probe_failure(key, stage) on failure/timeout.
Consequence (hurts both sides): Take a recurring work blocked by ('work:' + w.id, t.stage) (explicitly named in FIXES.md §5b(i) and matched by gated_task_ids), or any work blocked at a boundary stage like 'dispatch' (LEDGER-NEW.md Round 33, test_a_gate_at_the_dispatch_boundary_excludes_the_work) or 'contract_rubric' / 'verification_efficacy' (disposition_for), and release it to 'probing' (Breaker.release or Breaker.enter_probing):
On task success (stops healthy work): record_run_outcome deletes (template:T, t.stage) — 0 rows — and returns "cleared", leaving the 'probing' gate row untouched. After older_than_s=900 seconds (Breaker.revert_stale_probes), that gate reverts to 'gated', and gated_task_ids blocks the healthy automation again.
On task failure/timeout (lets broken work run): b.is_probing(key, t.stage) returns False, so b.record_probe_failure is never called. Instead b.record_failure opens a new 'retrying' streak on (template:T, t.stage) while the original row remains 'probing' (which gated_task_ids ignores), letting broken work run for up to 15 minutes until revert_stale_probes catches it.
(Note on multi-stage works): When ('template:T', 'execute') is 'probing' and t_plan runs first and succeeds, t_plan should not clear 'execute'; however, if t_plan fails, is_probing('template:T', 'plan') is False, so 'execute' likewise remains 'probing' for 15 minutes without re-locking.
Falsifier: For work:<id> on recurring works, falsified only if nothing can ever insert a work:<id> gate row for a recurring work (contradicting FIXES.md §5b(i) and Round 33's gated_task_ids SQL). For boundary gates (dispatch, contract_rubric, verification_efficacy), falsified if callers outside breaker.py [NOT IN PACK] (e.g., Kernel.record_dispatch) directly invoke Breaker.record_success(subject, boundary) and Breaker.record_probe_failure(subject, boundary) on probe resolution rather than relying on record_run_outcome.
Finding 1B (9th instance) — Breaker.sweep_orphans queries row deletion in tasks, while Work._set writes terminal statuses (cancelled, done) [confirmed]
Locators: # FILE: holon/execution/breaker.py (lines 1,466) — Breaker.sweep_orphans, gated_task_ids, Breaker.gated_subjects; # SECTION C-LAW, # FILE: AGENTS.md (lines 52,78) — Law 4.
Mechanism: Breaker.sweep_orphans states its job as dropping work: gates when "a one-off work can be cancelled, replanned or garbage-collected" and "gated_task_ids() finds no ready task to exclude... while holon lifecycle gates lists it forever". Yet its query tests only physical row deletion:
WHERE g.subject_key LIKE 'work:%' AND NOT EXISTS (SELECT 1 FROM tasks t WHERE t.id = substr(g.subject_key, 6)).
Per Law 4 (AGENTS.md), Work._set sets terminal statuses 'done', 'failed', 'cancelled' on the tasks row (Work.replan reopens 'failed' -> 'open' directly on the row) — cancelling or completing a work does not delete its tasks row.
Consequence: gated_task_ids (WHERE t.status='ready') stops consulting gates on cancelled or done works, whereas sweep_orphans never deletes them. They stay in automation_gates and Breaker.gated_subjects() (holon lifecycle gates) permanently; any Chair release puts them into 'probing' until revert_stale_probes returns them to 'gated' 15 minutes later. (By contrast, 'failed' works should not be swept before replan/release if a replan reuses the work id, or should only be cleared deliberately).
Falsifier: Falsified if cancelling or completing a work in this codebase physically DELETEs the parent row from tasks rather than setting status='cancelled' / 'done' via Work._set (which would contradict Law 4).
Finding 1C (residual from Round 34 + external caller gap) — lifecycle.subject_key_for still returns one key for operation, and gated_task_ids ignores schedule: gates [confirmed in lifecycle.py; plausible across pack boundary]
Locators: # FILE: holon/execution/lifecycle.py (lines 1,232) — subject_key_for; # FILE: holon/execution/breaker.py (lines 1,466) — gated_task_ids; # SECTION A-STATE, # FILE: research/audits/context-pack-2026-11-22-round-35/FIXES.md (lines 1,63) (§5c); # SECTION E-LEDGER, # FILE: research/audits/context-pack-2026-11-22-round-35/LEDGER-NEW.md (lines 1,4) (Round 34).
Mechanism:
Inside lifecycle.py [confirmed]: subject_key_for(conn, 'operation', ref) still returns only template:<template_id>, even though dispatch crashes for an operation are recorded under schedule:<ref> (LEDGER-NEW.md Round 34) and its docstring still asserts "This is the one place the three are translated, so no caller has to know which it holds." Round 34 wrapped around it in Kernel.gated_subject_keys / Kernel.is_gated [NOT IN PACK], leaving subject_key_for single-keyed for any other caller (e.g., dossier generation or CLI gate release/inspection if still calling subject_key_for).
In breaker.py vs schedule:<id> [plausible, touches unseen schema/callers [NOT IN PACK]]: When an operation sch_1 (template_id = tsk_1) has a ('schedule:sch_1', 'dispatch') gate, Kernel.is_gated('operation', 'sch_1') and schedule_gated('sch_1') report it gated, but gated_task_ids (breaker.py) checks only template: and work: — never joining schedules to check schedule:. Ready tasks from an earlier firing of sch_1 remain claimable. (Note: if multiple schedules can share one template_id, joining template_id -> schedule_id without schedule_id on tasks would over-block healthy sibling schedules, which is why schema and Kernel.record_dispatch [NOT IN PACK] are needed to confirm).
Falsifier: Falsified if (a) every gate-reading/releasing caller in Kernel, CLI, and dossier uses Kernel.gated_subject_keys instead of subject_key_for, and (b) schedule:<id> dispatch gates are intentionally scoped solely to blocking new ticks in schedule_gated, while task-level dispatch crashes record under template:<id> / work:<id>.
2. Are the new readers right?
2a. gated_task_ids excluding the whole work on any stage gate and accepting work:<id> + template:<id>
Status: confirmed for the sequential work pattern in the pack; plausible caveat for unseen orchestrators [NOT IN PACK].
Assessment (# FILE: holon/execution/breaker.py (lines 1,466) — gated_task_ids; # FILE: research/audits/context-pack-2026-11-22-round-35/FIXES.md (lines 1,63) §5b(i)):
Within breaker.py and FIXES.md, the only multi-stage pattern shown is a single firing's sequential pipeline (t_plan -> t_exec -> t_ver). Breaker.is_gated_at_any_stage already treats a gate at any stage/boundary as gating the entire subject (schedule_gated stops the whole schedule regardless of stage). Letting plan or verify keep claiming on a work whose execute stage is gated was the exact bug Round 33 fixed; no legitimate per-stage-while-gated pattern exists inside breaker.py or lifecycle.py.
Accepting both work:<id> and template:<id> on the read side (gated_task_ids) is sound only if record_run_outcome / subject_for resolves the same keys (see Finding 1A).
Where the new rule would break a legitimate pattern (plausible, [NOT IN PACK]): If any caller outside the pack spawns independent parallel tasks under one parent_id w (fan-out) or attaches a ready recovery/cleanup child task under w meant to run after execute gates, whole-work exclusion blocks all of them.
Falsifier: A task graph / orchestrator [NOT IN PACK] that intentionally places independent parallel subtasks or an automated post-gate cleanup task as ready children of the same parent_id w.
2b. Kernel.gated_subject_keys(kind, ref) returning two keys for operation and Kernel.is_gated(kind, ref) returning a bool
Status: confirmed from breaker.py's gate schema/API; plausible for specific callers [NOT IN PACK].
Assessment (# FILE: holon/execution/breaker.py (lines 1,466) — Breaker.record_failure, Breaker.enter_probing, Breaker.release, Breaker.gate; # SECTION E-LEDGER, Round 34 [NOT IN PACK]):
Yes, bool from is_gated is lossy in a way that matters for diagnosis, dossiers, and operator recovery:
Every mutation/inspection in Breaker (release, enter_probing, gate) requires the exact (subject_key, stage).
Breaker.record_failure explicitly preserves mode because "the mode that gated is the mode that names the repair: operational means fix a dependency, efficacy means the prompt or the criterion" (breaker.py), and check_id stores which check auto-re-arms it.
For an operation, schedule:<id> (dispatch) and template:<id> (plan/execute/verify) point to completely different failure modes and repairs. A caller using is_gated alone knows the operation is stopped, not which key/stage is gated, which mode/check_id/note explains why, or what (subject_key, stage) to pass to release. Worse, if a dossier [NOT IN PACK] displays is_gated(...) -> True from Kernel.is_gated while still querying gate details or run metrics via lifecycle.subject_key_for (which returns only template:<id>), a schedule:<id> dispatch gate will show gated=True with no gate row/reason attached.
Falsifier: Inspection of Kernel, dossier, and CLI code [NOT IN PACK] showing is_gated is used solely for boolean health flags/filters, while all diagnostic, dossier, and release paths enumerate Kernel.gated_subject_keys(kind, ref) against automation_gates without calling subject_key_for.
2c. subject_key_for raising ValueError for any missing row (operation, wake, adopted)
Status: confirmed in lifecycle.py (Lifecycle.all() / Lifecycle.by_state() vs subject_key_for); plausible as to which external callers [NOT IN PACK] hit it without catching ValueError.
Assessment (# FILE: holon/execution/lifecycle.py (lines 1,232) — Lifecycle.declare, Lifecycle.all, Lifecycle.by_state, subject_key_for; # FILE: holon/execution/breaker.py (lines 1,466) — Breaker.sweep_orphans, Breaker.gated_subjects):
Neither breaker.py nor lifecycle.py calls subject_key_for, so exact call sites live outside the pack [NOT IN PACK]. Inside lifecycle.py, however, a structural contradiction is confirmed:
automation_lifecycle rows explicitly persist beyond active use ('retired' is a first-class state for audit history: "so 'who trusted this, and when' is answerable from the row"), Lifecycle.declare does not verify existence in schedules or adopted_automations, and nothing in lifecycle.py deletes lifecycle rows when a schedule or adopted unit is deleted.
Therefore, any caller iterating Lifecycle.all() or Lifecycle.by_state(...) (such as a lifecycle status table, audit check, or dossier batch sweep [NOT IN PACK]) legitimately holds (kind, ref) pairs for deleted wake schedules (newly broken in Round 33), deleted adopted units (broken since Round 30), deleted operation schedules, or proposed operations whose schedules.template_id is still NULL. Calling subject_key_for(conn, row['kind'], row['ref']) raises ValueError and aborts the sweep unless every caller catches it.
Orphan gate trap: Breaker.sweep_orphans only sweeps work:%, never schedule:% or adopted:%. If a wake schedule sch_w is deleted while ('schedule:sch_w', 'dispatch') is gated in automation_gates, Lifecycle.all() still lists ('wake', 'sch_w') and Breaker.gated_subjects() still lists 'schedule:sch_w', but subject_key_for(conn, 'wake', 'sch_w') (and Kernel.is_gated('wake', 'sch_w') if it delegates to subject_key_for) now raises ValueError, making the automation un-inspectable and un-releasable via (kind, ref) CLI lookups.
Falsifier: Code [NOT IN PACK] showing that deleting a row from schedules or adopted_automations atomically deletes/purges its automation_lifecycle and automation_gates rows, and that all callers of subject_key_for (including Kernel.gated_subject_keys and any Lifecycle.all() / by_state() consumers) either catch ValueError or query only active schedules/adopted_automations.
3. What is next, ranked by who it hurts?
Challenging the severity ordering: stops healthy work > lets broken work run > audit
The current flat ordering worked when the estate was being frozen on single unclassified hiccups (615 of 758 failed runs, 81.1% [LIVE], # FILE: holon/execution/breaker.py (lines 1,466) disposition_for), because stopping healthy work silently stalled the whole system. As a general rule, however, it is wrong on three counts:
Production blast radius and cost invert the top two: Per # FILE: holon/execution/lifecycle.py (lines 1,232), production automations run unattended with real side effects ("autonomy is granted"). Letting broken work run unboundedly (e.g., "286 works and 151 failed runs" with failure_streak=0 [LIVE], # FILE: holon/execution/breaker.py (lines 1,466) module docstring) burns budget and repeats harmful side effects, whereas stopping healthy work fails safe (it is recoverable via release).
Persistence separates severity more than direction: A permanent false gate (budget 0, no check_id) beats 1 extra retry; conversely, an un-re-lockable probe that lets broken work run repeatedly beats a transient pause.
"Audit" defects that corrupt recovery or autonomy evidence collapse into the top two: In lifecycle.py, R5 dossiers gate testing -> production (LIFECYCLE_FLIP), and in breaker.py, gated_subjects() feeds Chair release(). An audit bug that makes a gated operation report healthy (Round 34) or hides/blocks release causes broken autonomy or permanent stalls.
Better ordering: unbounded/un-backed-off broken work in production ≈ permanent estate-wide false stops > reversible false stops on healthy work > audit bugs that blind recovery or corrupt production evidence > cosmetic audit clutter.
Ranked next items (with locators)
Rank 1 (Both stops healthy work and lets broken work run) — holon/execution/breaker.py: record_run_outcome / subject_for vs gated_task_ids [confirmed]
Probes released from work:<id> gates on recurring works — and from boundary gates (dispatch, contract_rubric, verification_efficacy) if resolved through record_run_outcome — cannot clear on success (re-gating healthy work 15 min later via revert_stale_probes) and cannot re-lock on failure (letting broken work run up to 15 min on a fresh retry streak).
Fix direction: Have record_run_outcome check/clear/re-lock matching probing gates across (template:<id>, work:<id>) and resolve boundary probes (dispatch, etc.) explicitly at their boundary or on completion as designed.
Falsifier: Same as Finding 1A.
Rank 2 (Crashes lifecycle callers & traps orphaned schedule: / adopted: gates) — holon/execution/lifecycle.py: subject_key_for raising on deleted schedules/adopted_automations rows (and returning one key for operation) [confirmed in lifecycle.py; callers plausible]
Crashes any Lifecycle.all() / by_state() sweep (retired rows) or Kernel.is_gated('wake'|'adopted'|'operation', ref) call on a deleted row, and blocks (kind, ref)-based inspection/release of leftover gates. (Plus callers still using subject_key_for('operation', ref) miss schedule:<ref>).
Falsifier: Same as Finding 1C & §2c.
Rank 3 (Audit pollution & futile probe cycles) — holon/execution/breaker.py: Breaker.sweep_orphans [confirmed]
Sweeps only deleted tasks rows (NOT EXISTS), leaving work: gates on cancelled and done works (Work._set, Law 4) permanently in Breaker.gated_subjects() (holon lifecycle gates) and bouncing between probing and gated if released. (Similarly leaves schedule: / adopted: gates whose source row was deleted).
Falsifier: Same as Finding 1B.
Rank 4 (Audit / R5 evidence integrity in lifecycle.py) — holon/execution/lifecycle.py: Lifecycle.set_state and Lifecycle.set_dossier whitespace/blank dossier erasure [confirmed]
In Lifecycle.set_state (# FILE: holon/execution/lifecycle.py (lines 1,232)), the LIFECYCLE_FLIP guard strips dossier ((dossier or "").strip() or (row["dossier"] or "").strip()), but the UPDATE binds (dossier or None) unstripped. Passing dossier=" " when row["dossier"] already holds a valid path passes the guard and overwrites the stored dossier with " ", leaving a production row with a blank dossier — the exact bug Round 26 fixed for "". Likewise Lifecycle.set_dossier(kind, ref, "") (or " ") can clear the dossier on an already-production row (and skips _check_kind).
Falsifier: Falsified if CLI/API entrypoints strip/reject whitespace dossier inputs before calling Lifecycle.set_state and Lifecycle.set_dossier.
Rank 5 (Check external callers [NOT IN PACK]) — Kernel.record_dispatch, Kernel.is_gated callers, and gated_task_ids vs schedule:<id> [plausible, [NOT IN PACK]]
Verify whether schedule:<id> dispatch crashes on an operation should also block already-queued ready tasks in gated_task_ids, and whether any dossier/CLI caller still reads is_gated (bool) or subject_key_for where it needs gated_subject_keys + automation_gates.
Falsifier: Inspecting Kernel, dossier, and CLI modules [NOT IN PACK].

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Final Code Audit and Validation

70,508  tokens

 User 2:16 AM

# Reviewer prompt

This is the THIRD round on the same two files. Rounds one and two found seven defects between them;
rounds 33-34 closed the last three. Your job is narrow and specific.

**Question 1 is the important one.** The recurring defect across all seven was a reader asking about
a different population than its writer recorded -- a gate keyed on one thing, read as another; a
lifecycle row keyed by a schedule id, queried by a work id. I have now closed seven instances. Read
breaker.py and lifecycle.py END TO END and tell me whether the shape is gone. If you find an
eighth instance, that is worth more than any comment on the fixes.

**Question 2 asks about the fixes themselves.** Two of them changed semantics in ways that could be
wrong:

- the claim join now excludes a whole work when one stage is gated, and accepts two subject keys;
- subject_key_for now raises for any missing row.

Name a caller that breaks, or a legitimate pattern the new rule forbids, if one exists.

**Question 3 asks what is next**, ranked by who it hurts. The ordering I have been using is:
stops healthy work > lets broken work run > audit. Challenge it if it is wrong.

Rules: cite file and function; label each finding confirmed or plausible; name what would falsify it.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-22-round-35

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

# FILE: research/audits/context-pack-2026-11-22-round-35/FIXES.md (lines 1,63)

## 5b. Round 33: the gate stopped one task and called the automation stopped

Two of the three findings the second review left. Both confirmed by driving the real code rather than
reading it, which is the only way either was visible.

### (i) gated_task_ids joined on the stage

Code

```
gate on (template:t, execute)
  t_exec    excluded   <- the one task at that stage
  t_plan    CLAIMABLE  <- same firing, still runs
  t_ver     CLAIMABLE  <- same firing, still runs
```

The gate said "this automation is stopped" and two-thirds of its work ran. Two further gaps in the
same join: a gate recorded at the dispatch BOUNDARY is not a task stage and could never match, and a
work:<id> gate on a RECURRING work missed, because that work's tasks resolve to template:<id>.

The join now resolves each task to its subject and tests the subject alone, accepting either key.
A gate on a subject stops every ready task of the work that produced it.

### (iii) wake fabricated its key

subject_key_for was fixed for adopted in round 30. The wake branch -- one if above it, the
same shape, no lookup at all -- went on returning schedule:<ref> for an id nothing held. The second
review named it. **I fixed the branch I was editing and did not read the one above it**, which is the
most ordinary way for a shape to survive a fix.

### The lesson, stated for the fourth time

Rounds 19, 28, 30 and 33 are one lesson: a fix is a change to a file, and a shape lives in the file.
Fixing an instance does not fix the shape unless the whole file is read. The reviewer who found these
had not been in the code before; I had been in it for five rounds.

## 5c. Round 34: the split brain, and the shape closed

Finding (ii): schedule_gated reads two keys; subject_key_for names one. Measured:

Code

```
schedule_gated('sch_1')        -> True     the tick stopped it
is_gated('operation','sch_1')  -> False    its own dossier says healthy
```

An automation is its schedule and its template together. Asking about one and answering for both is
how a stopped operation reports healthy.

Code

```
Kernel.gated_subject_keys(kind, ref) -> every key the automation answers to
Kernel.is_gated(kind, ref)           -> the question across all of them
```

Narrow: an ungated neighbour stays clean.

### All three of the second review's findings are now closed

Code

```
(i)   gated_task_ids joined on stage        -> round 33
(ii)  operation named one key               -> round 34
(iii) wake fabricated its key               -> round 33
```

### What the two review rounds were worth

The first found four defects I

**NOTE: the markdown read above is TRUNCATED** (it returned 4993 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.