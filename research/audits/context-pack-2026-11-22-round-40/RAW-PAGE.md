# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

1. Does a twelfth instance of the reader-vs-writer shape exist?
Yes. Tracing # FILE: holon/execution/breaker.py (lines 1,544) and # FILE: holon/execution/lifecycle.py (lines 1,232) end to end shows two remaining instances of a reader asking about a different set than its writer records—one introduced by Round 38, and one left half-closed by Round 37.
Instance 12 (confirmed): Breaker.sweep_orphans queries adopted_automations.id, while subject_key_for keys adopted: on adopted_automations.unit
Locations:
# FILE: holon/execution/lifecycle.py (lines 1,232) — subject_key_for
# FILE: holon/execution/breaker.py (lines 1,544) — Breaker.sweep_orphans
The mismatch:
lifecycle.subject_key_for explicitly defines adopted: keys by unit, not row id:
"Adopted units are named by their unit, not by a row id."
"the unit name is the identity, because the row id is the kernel's bookkeeping."
row = conn.execute("SELECT unit FROM adopted_automations WHERE id=?", (ref,)).fetchone()
return breaker.subject_key("adopted", row["unit"])
Yet Breaker.sweep_orphans checks adopted: gates against t.id:
code
Python
download
content_copy
expand_less
for key, table, col, prefix, n in (
("schedule", "schedules", "id", "schedule:", 10),
("adopted", "adopted_automations", "id", "adopted:", 9)):
generating WHERE t.id = substr(g.subject_key, 9).
Consequence: Whenever adopted_automations.unit != adopted_automations.id (the normal case; lifecycle.py cites id values like auto_nope while unit is the timer/crontab name), NOT EXISTS (SELECT 1 FROM adopted_automations t WHERE t.id = <unit>) evaluates true for every live adopted automation. Since sweep_orphans runs on the heartbeat (2-minute cadence per Breaker.revert_stale_probes docstring, # FILE: holon/execution/breaker.py (lines 1,544)), it deletes gated, probing, and retrying rows for live adopted units—letting broken adopted automations run un-gated and erasing their streaks/gates from holon lifecycle gates and is_gated.
Falsifier: This is falsified if the external writer of adopted: rows in automation_gates actually keys them by adopted:<adopted_automations.id> instead of adopted:<adopted_automations.unit>, or if id and unit are always identical strings. Note that if a writer did key by id, lifecycle.subject_key_for (which returns adopted:<unit>) would instead be the broken half of the pair; either way, the two functions in these two files directly contradict each other.
Instance 13 (confirmed on probe failure; plausible on boundary-stage success): subject_keys_for / record_run_outcome inspect and write only t.stage, while gated_task_ids matches at ANY stage
Locations:
# FILE: holon/execution/breaker.py (lines 1,544) — gated_task_ids, subject_keys_for, record_run_outcome, Breaker.is_probing
The mismatch:
gated_task_ids (the claim-path reader) matches automation_gates where state='gated' and subject_key IN ('template:<T>', 'work:<w.id>') (or 'work:<w.id>' for non-recurring) with no g.stage filter—so a gate at execute or at a boundary stage (dispatch, contract_rubric, verification_efficacy in disposition_for) stops every ready stage (plan, execute, verify) of that work.
Round 37 widened record_run_outcome via subject_keys_for to return both template:<T> and work:<w.id>, but subject_keys_for still emits only (key, t.stage)—even though its own docstring claims Round 33 widened gated_task_ids to "EITHER template:<id> or work:<id>, at ANY stage" and references "the (work:w, ...) or boundary-stage row".
Consequence (applies to both recurring and non-recurring work):
Probe failure across stages (confirmed, lets broken work run): Suppose (template:T, 'execute') or (work:w, 'execute')—or a boundary-stage row such as 'contract_rubric' or 'verification_efficacy'—is released to 'probing'. Because gated_task_ids ignores 'probing', all ready stages of the work are claimable. If another stage of the work (e.g. plan) runs and fails (or times out), record_run_outcome checks [b.is_probing(k, st) for k, st in subjects] where st == 'plan'. is_probing returns False, misses the active 'probing' row at 'execute' or the boundary stage, and opens a new 'retrying' streak on (k, 'plan'). The probe row stays 'probing', so broken work keeps running (execute and/or subsequent firings) until revert_stale_probes catches it (15 minutes / 900s default).
Boundary-stage success (plausible, stops healthy work): If a boundary-stage gate on template:T or work:w (such as contract_rubric or verification_efficacy, which have no matching task stage t.stage) is 'probing' and the work's task succeeds, record_run_outcome(..., 'succeeded', ...) only deletes (k, t.stage). Unless an unseen caller outside these two files explicitly calls Breaker.record_success(k, boundary), the boundary row stays 'probing' and revert_stale_probes re-locks it 15 minutes later, blocking healthy work. (Note: plan succeeding should not clear an 'execute' gate, so the fix on success is specific to boundary/post-execution resolution, whereas on probe failure any failing stage of the work proves the probe failed.)
Falsifier:
The probe-failure defect is falsified only if a probing work can never execute/fail a task whose t.stage differs from the probing row's stage (which contradicts gated_task_ids's own comment about plan/execute/verify and dispatch boundary stages).
The boundary-stage success defect is falsified if kernel.py clears contract_rubric / verification_efficacy gates via direct Breaker.record_success calls outside record_run_outcome.
Answers to the three specific probes in # SECTION B-ASK
Do subject_keys_for, record_run_outcome, and gated_task_ids agree in every case, including non-recurring work?
On subject keys (work:w vs template:T + work:w): Yes for normal recurring and non-recurring work (subject_keys_for returns [('work:<w.id>', stage)] for non-recurring; gated_task_ids's ELSE 'work:' || w.id matches 'work:<w.id>'). Minor edge divergences (confirmed in SQL/Python):
If t.stage is NULL or "", subject_keys_for returns [] (record_run_outcome returns None), while gated_task_ids still excludes t if its parent work is gated.
If w.requested_by == "recurring:" (empty template id), subject_keys_for skips template: (if template:), while gated_task_ids checks 'template:' alongside 'work:<w.id>'.
SQLite LIKE 'recurring:%' in gated_task_ids is case-insensitive by default, while Python startswith("recurring:") in subject_keys_for is case-sensitive.
On stages: No, for both recurring and non-recurring work, as detailed in Instance 13 above.
Also note subject_for (# FILE: holon/execution/breaker.py (lines 1,544)) remains in breaker.py returning only a single (key, stage) (template: OR work:); no function in breaker.py or lifecycle.py calls it, but any external caller in kernel.py still using it will disagree with gated_task_ids.
sweep_orphans: is there a population it wrongly covers, or a fourth it should cover?
Wrongly covers (confirmed): adopted: — checks adopted_automations.id instead of adopted_automations.unit, sweeping live adopted gates (Instance 12). (Note: # SECTION E-LEDGER lists test_a_live_adopted_gate_is_kept; that test could pass only if its fixture keyed the gate as adopted:<id> or set id == unit, analogous to the Round 38 guard noted in # SECTION A-STATE.)
Should cover — employee: (plausible): SUBJECT_KINDS (# FILE: holon/execution/breaker.py (lines 1,544)) lists "employee" alongside "template", "work", "schedule", and "adopted", and the module docstring explicitly names employee:. sweep_orphans ignores employee: without either sweeping retired/deleted employees or documenting why they are retained. (Falsified if nothing writes employee: gates or there is no employee table/lifecycle.)
Should cover — orphaned template: gates (confirmed leak / plausible policy question): template: gates are kept unconditionally so live operations between firings do not lose their gates. However, once a recurring schedule is deleted (sch_x in # SECTION A-STATE) and/or its template task is missing or cancelled/done, is_gated('operation', 'sch_x') returns False (Round 39) while template:<tpl_id> stays in automation_gates and Breaker.gated_subjects() forever. (Falsified if a template: gate is intentionally permanent across deletion/recreation of schedules referencing the same template task.)
Audit bug in sweep_orphans (confirmed): return len(gone) (# FILE: holon/execution/breaker.py (lines 1,544)) only counts deleted work: keys and omits deleted schedule: and adopted: keys, contradicting the docstring "Returns the count dropped."
gated_subject_keys returning [] for unresolvable refs: Covered directly in Question 2 below.
2. Strictness rule (naming a key is strict; asking about one is lenient)
The Round 39 rule (# SECTION A-STATE) fixed holon lifecycle list crashing on stale Lifecycle.all() rows whose schedule had been deleted, but "naming vs asking" draws the boundary in the wrong place. The real boundary is (a) iterating historical Lifecycle rows vs querying/enforcing a single explicit ref, and (b) a deleted schedule row vs a live schedule row with corrupt/missing template_id.
Callers where lenient ([] / False) hides a real problem
Direct single-automation queries / CLI / pre-promotion or pre-flight checks (is_gated(kind, ref) with an unknown or typoed ref) (plausible on unseen callers; confirmed via # SECTION E-LEDGER Round 39 test test_an_unknown_ref_is_not_gated_either):
Returning False for an unknown ref makes "typoed / nonexistent automation" indistinguishable from "known automation that is not gated."
That violates lifecycle.py's own rule (subject_key_for, # FILE: holon/execution/lifecycle.py (lines 1,232)): "A wrong id must not look like a right one."
Falsifier: Falsified if every caller of is_gated first verifies Lifecycle.row(kind, ref) or schedule existence, and never treats is_gated == False on a user-supplied id as health evidence.
A live 'operation' schedule whose schedules.template_id is NULL or empty (confirmed in subject_key_for; plausible on Kernel.gated_subject_keys):
In # FILE: holon/execution/lifecycle.py (lines 1,232), subject_key_for("operation", ref) runs:
code
Python
download
content_copy
expand_less
row = conn.execute("SELECT template_id FROM schedules WHERE id=?", (ref,)).fetchone()
template = row["template_id"] if row else None
if not template:
raise ValueError(...)
It raises the exact same ValueError whether row is None (schedule deleted) or row is not None with template_id null/blank (corrupt live schedule).
If Kernel.gated_subject_keys treats every ValueError from subject_key_for as "no such automation -> return []", a live schedule missing template_id degrades to is_gated(...) == False—even hiding a live schedule:<ref> dispatch gate if gated_subject_keys bails out before including schedule:<ref>.
Falsifier: Falsified if Kernel.gated_subject_keys inspects schedules directly or always includes schedule:<ref> before calling subject_key_for, or if schedules.template_id has a NOT NULL constraint for recurring operations.
Deleted adopted_automations row while external unit still runs (plausible):
Unlike a deleted schedules row (which cannot be dispatched by the kernel), an adopted systemd timer/crontab exists outside the DB. Degrading is_gated('adopted', ref) to False when its registry row is gone reports "not gated" for an external unit that may still be running and previously gated.
Falsifier: Falsified if deleting an adopted_automations row always uninstalls/stops the external timer or crontab unit.
Callers where strict (subject_key_for raising ValueError) crashes a path that should continue
Fleet-wide audit / dossier / diagnostic reports iterating Lifecycle.all() or Lifecycle.by_state('retired') (confirmed reachability in lifecycle.py; plausible for callers outside these two files):
As # SECTION A-STATE documents, Lifecycle.declare does not verify schedule existence and deleting a schedule leaves the automation_lifecycle row behind as audit history.
subject_key_for's docstring (# FILE: holon/execution/lifecycle.py (lines 1,232)) notes it is used to join dossiers, breaker gates, and windows. Any fleet-wide status, dossier-coverage, or window-summary pass over Lifecycle.all() that needs the subject key for each row will crash with ValueError on the first stale/retired row whose schedule or adopted unit was deleted, aborting output for every healthy row behind it.
Falsifier: Falsified if no batch/audit loop over Lifecycle.all() or Lifecycle.by_state calls subject_key_for without catching ValueError.
Stale-gate cleanup or lookup starting from a stale 'operation' lifecycle row (confirmed):
Because sweep_orphans never sweeps template: (# FILE: holon/execution/breaker.py (lines 1,544)), an operator or cleanup routine trying to resolve the template: key of a deleted operation from its Lifecycle row via subject_key_for('operation', sch_x) gets ValueError.
Falsifier: Falsified if cleanup only ever reads automation_gates directly via Breaker.gated_subjects() and never resolves from Lifecycle rows.
3. Rank what is left (stops healthy work > lets broken work run > audit)
Challenge to the prior round's balance
Round 37 closed the highest-frequency stops healthy work defect (record_run_outcome leaving work: gated after a template: success on recurring tasks, causing revert_stale_probes to re-lock healthy work 15 minutes later). Round 39 closed the status-surface crash. As a result, the center of gravity of confirmed defects has shifted from stops healthy work to lets broken work run: both confirmed 12th/13th-instance code defects directly allow broken work to keep running.
Ranked remaining items
[Stops healthy work] Boundary-stage gates/probes left open on record_run_outcome(..., 'succeeded', ...) (plausible)
Where: # FILE: holon/execution/breaker.py (lines 1,544) — subject_keys_for, record_run_outcome.
Mechanism: If a boundary-stage gate (contract_rubric, verification_efficacy) is 'probing' on template:T or work:w, task completion only clears (k, t.stage), so revert_stale_probes re-locks the boundary row 15 minutes later and stops healthy work.
Falsifier: kernel.py calls Breaker.record_success(subject, boundary) directly when those boundaries pass.
[Lets broken work run] Breaker.sweep_orphans deletes live adopted: gates on every heartbeat (confirmed)
Where: # FILE: holon/execution/breaker.py (lines 1,544) — Breaker.sweep_orphans vs # FILE: holon/execution/lifecycle.py (lines 1,232) — subject_key_for.
Mechanism: Sweeps adopted_automations by id instead of unit, wiping every live adopted unit's gated/probing/retrying row every ~2 minutes.
Falsifier: adopted: gate writers key by adopted:<id> (which would simultaneously break subject_key_for) or id == unit always.
[Lets broken work run] record_run_outcome / subject_keys_for misses 'probing' rows at other task or boundary stages (confirmed)
Where: # FILE: holon/execution/breaker.py (lines 1,544) — subject_keys_for, record_run_outcome, gated_task_ids.
Mechanism: When plan fails while execute (or a boundary stage) on template:T or work:w is 'probing', is_probing(k, t.stage) misses it, writes a new 'retrying' row on plan, and leaves 'probing' un-excluded in gated_task_ids for up to 15 minutes.
Falsifier: A work with a 'probing' gate can never run/fail a task whose t.stage differs from the probing stage.
[Lets broken work run] Lenient is_gated / gated_subject_keys masking corrupt live operation rows or typoed refs (plausible)
Where: # FILE: holon/execution/lifecycle.py (lines 1,232) — subject_key_for (and Round 39 Kernel.gated_subject_keys).
Mechanism: subject_key_for raises the same ValueError for a deleted schedule and a live schedule with template_id IS NULL; degrading all ValueErrors to []/False hides missing template_id and wrong ids.
Falsifier: Kernel.gated_subject_keys checks row presence separately from template_id, and no enforcement/CLI check treats is_gated == False on an unverified ref as healthy.
[Audit] Breaker.sweep_orphans returns an understated deletion count (confirmed)
Where: # FILE: holon/execution/breaker.py (lines 1,544) — Breaker.sweep_orphans (return len(gone)).
Mechanism: Counts only work: deletions; returns 0 even when schedule: or adopted: gates are dropped.
Falsifier: None (direct in breaker.py; only harmless if no caller logs or asserts on the count).
[Audit] Un-swept orphaned template: gates after schedule deletion / template cancellation (confirmed leak) and missing employee: handling (plausible)
Where: # FILE: holon/execution/breaker.py (lines 1,544) — Breaker.sweep_orphans, SUBJECT_KINDS.
Mechanism: template: rows persist in gated_subjects() after sch_x is deleted even while is_gated('operation', 'sch_x') returns False; employee: in SUBJECT_KINDS is neither swept nor explicitly exempted.
Falsifier: template: persistence across deleted schedules is deliberate and employee: gates are never written (or employees cannot be retired/deleted).
[Audit] Minor lifecycle.py input/state hygiene (confirmed) and unused subject_for (confirmed dead locally)
Where: # FILE: holon/execution/lifecycle.py (lines 1,232) — Lifecycle.set_state, Lifecycle.set_dossier, _ALLOWED; # FILE: holon/execution/breaker.py (lines 1,544) — subject_for.
Mechanism:
Lifecycle.set_state checks (dossier or "").strip() for the flip guard, then passes (dossier or None) to COALESCE(?, dossier)—so a whitespace-only string dossier=" " passes when a prior dossier exists and overwrites the stored dossier path with whitespace.
Lifecycle.set_dossier does not validate kind or reject blank/whitespace path, allowing a caller to blank out the dossier pointer on an already-production row.
_ALLOWED["testing"] still lists "testing" contrary to its comment (blocked earlier by if current == state).
subject_for remains beside subject_keys_for as a single-key trap for any external caller.
Falsifier: CLI/callers strip all dossier/path inputs before calling Lifecycle, and no external caller invokes subject_for.

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Reviewing Lifecycle And Breaker Consistency

87,092  tokens

 User 2:44 AM

# Reviewer prompt

This is the FOURTH round on the same two files. Rounds one to three found eleven defects between
them; all eleven are closed. The last three rounds closed the final four.

Your job is narrower than before, and Question 1 is the whole point.

**Eleven instances of one shape have been closed. The shape is: a reader asking about a different set
than its writer records.** Read breaker.py and lifecycle.py END TO END. Answer one question:
does a twelfth instance exist?

- If yes, name it with file and function. That is worth more than anything else in this review.
- If no, say so plainly. A clean answer is a real result and I will record it as one. Do not
manufacture a finding to avoid an empty answer; a false positive costs me a round.

The eleven, so you can see what "closed" means here and judge whether the fixes are real
(a fuller account with dates is in # SECTION A-STATE):

1. lifecycle rows keyed by schedule id, queried by work id (five rounds, earlier)
1. subject_key_for('adopted', missing) fabricated a key (round 30)
1. subject_key_for('wake', missing) fabricated a key (round 33)
1. schedule_gated read one key while two are written (round 31)
1. gated_task_ids joined on stage, so a gate held one task and not the work (round 33)
1. record_run_outcome wrote one key while the reader matched two (round 37)
1. sweep_orphans tested row deletion while law 4 sets a status (round 38)
1. sweep_orphans covered work: only (round 38)
1. a deleted schedule crashed is_gated through a stale lifecycle row (round 39)
1. _retired_automations read retired only, so proposed automations ran
1. an unclassified failure froze the estate on strike one

Question 2 asks whether the strictness rule is right: **naming a key is strict; asking about one is
lenient.** Name a caller where that split is wrong.

Question 3 asks what is left, ranked by who it hurts: stops healthy work > lets broken work run >
audit.

Rules: cite file and function; label each finding confirmed or plausible; name what would falsify it.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-22-round-40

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

# FILE: research/audits/context-pack-2026-11-22-round-40/FIXES.md (lines 1,86)

## 5f. Round 37: the eighth instance, made by the fix for the seventh

The third review, recovered by re-sending the pack, answered its own first question -- is the
reader-vs-writer shape gone? -- with **no**, and named why:

Code

```
round 33:  gated_task_ids  widened to  template: OR work:,  ANY stage
           record_run_outcome still resolved ONE key, ONE stage, via subject_for
```

Reproduced both directions:

Code

```
a SUCCESS   -> record_success('template:T', 'execute')  -> 0 rows -> gate stands
               a healthy automation stays blocked; the reverter re-locks it 15 min later
a FAILED probe -> is_probing(primary, stage) misses the work: probe
               -> record_failure opens a NEW retrying streak beside it
               -> the probe row stays 'probing', which gated_task_ids ignores
               -> broken work runs until the reverter catches it
```

The fix is subject_keys_for, which returns every (key, stage) the reader can match, and a writer
that acts on all of them.

### What this costs, stated plainly

Seven rounds of closing this shape produced an eighth instance, and the eighth was made by the fix
for the seventh. That is not bad luck; it is the shape. **Every fix is a new pair of readers and
writers, and a fix that widens one side without the other manufactures the next defect.**

The durable rule, which I should have written in round 20: when a key set widens on the read side,
the write side must widen in the same change -- and the test must drive BOTH, because a test that
only checks the reader passes with a broken writer.

## 5g. Round 38: the sweep that could not sweep, and a guard that encoded it

Finding 1B of the third review, and larger than reported.

Code

```
sweep_orphans asked:  does the tasks ROW exist?
law 4 says:           status cha

**NOTE: the markdown read above is TRUNCATED** (it returned 4994 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.