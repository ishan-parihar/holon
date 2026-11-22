# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Up-front verdict on --prune-orphans: DO NOT RUN — IT DESTROYS DATA
Finding 0 (confirmed) — holon/cli.py :: cmd_lifecycle_adopt (# SECTION C-NEW, # FILE: research/audits/context-pack-2026-11-22-round-55/NEW-code-cli-adopt.py (lines 1,83)) vs. holon/execution/lifecycle.py :: subject_key_for (# SECTION D-SEAM, # FILE: holon/execution/lifecycle.py (lines 1,232))
--prune-orphans issues a raw DELETE FROM automation_lifecycle WHERE kind=? AND ref=? against an orphans query that treats operation rows as keyed by tasks.id, whereas subject_key_for (# SECTION D-SEAM) explicitly defines operation rows as keyed by schedules.id (sch_…) and translates them via SELECT template_id FROM schedules WHERE id=? into template:<template_id>.
On the measured database (62 [LIVE] operation rows keyed by schedule IDs, 0 of which exist in tasks; # SECTION B-NEW, # FILE: research/audits/context-pack-2026-11-22-round-55/NEW-code-doctor-coverage.py (lines 1,80)), holon lifecycle adopt --apply --prune-orphans classifies all 62 live, valid operation lifecycle rows as orphans and permanently deletes them — erasing their state, since, changed_by, note, and dossier pointers — while inserting 58 [LIVE] tasks.id rows (tsk_…) for which subject_key_for("operation", ref) raises ValueError.
This is Instance 13 of the exact reader-vs-writer mismatch (and specifically the mirror of Round 40's Instance 12 in holon/execution/breaker.py :: Breaker.sweep_orphans, # SECTION E-BASE, where joining against adopted_automations.id instead of .unit would have deleted 37 of 37 [LIVE] valid adopted gates).
Even for genuine orphans, raw SQL DELETE in holon/cli.py violates Lifecycle's single-writer rule and erases governance history with no actor or note.
Falsifier: Show that subject_key_for (# SECTION D-SEAM) is obsolete dead code and that both the unseen runtime lifecycle reader and subject_key_for were intended to key operation by tasks.id (even then, subject_key_for in # SECTION D-SEAM would first have to be rewritten and the 62 sch_… rows migrated rather than deleted, so running --prune-orphans as written is still wrong).
1. The coverage check (holon/integrity/doctor.py :: _lifecycle_coverage)
Anchors: # SECTION B-NEW, # FILE: research/audits/context-pack-2026-11-22-round-55/NEW-code-doctor-coverage.py (lines 1,80) against # SECTION D-SEAM and # SECTION E-BASE.
1a. Do the queries ask what their comments claim, and do the joins match subject_key_for and gated_task_ids?
operation — Mismatch + false comment (confirmed):
_lifecycle_coverage's comment claims: "An OPERATION's ref is the recurring TASK's id -- subject_key_for resolves it to the template through it." That claim about subject_key_for is false.
subject_key_for (holon/execution/lifecycle.py :: subject_key_for, # SECTION D-SEAM) explicitly documents that automation_lifecycle keys operation by schedules.id (sch_…) and resolves it via SELECT template_id FROM schedules WHERE id=? to template:<template_id>.
gated_task_ids (holon/execution/breaker.py :: gated_task_ids, # SECTION E-BASE) resolves ready tasks via parent work w.requested_by LIKE 'recurring:%' to automation_gates.subject_key = 'template:' || substr(w.requested_by, 11). Thus subject_key_for and gated_task_ids agree on template:<template_id>, and subject_key_for bridges automation_lifecycle to automation_gates only if automation_lifecycle.ref is schedules.id.
_lifecycle_coverage instead joins automation_lifecycle.ref to tasks.id (t.recurring=1 for undeclared; t.id=l.ref without t.recurring=1 for orphaned). Notice _lifecycle_coverage's docstring also asserts "A recurring task asks for its state and gets None" — if an unseen reader in the kernel really queries state_of("operation", task_id) (unverifiable inside this pack: [UNCONFIRMED]), then that unseen reader + _lifecycle_coverage + cmd_lifecycle_adopt disagree with subject_key_for + the 62 [LIVE] DB rows. Either the unseen reader used the wrong key (tasks.id instead of schedules.id), or the codebase migrated half of operation to tasks.id and left subject_key_for (# SECTION D-SEAM) and the 62 live rows on schedules.id.
Falsifier: Produce the unseen lifecycle reader showing operation was moved to tasks.id everywhere and show that subject_key_for in # SECTION D-SEAM is unused/stale (note: even then, the comment's claim about subject_key_for in # SECTION D-SEAM remains false).
wake — Undeclared join is sound; orphan join is asymmetric (confirmed):
_lifecycle_coverage checks schedules s WHERE s.kind='wake' for undeclared and schedules s WHERE s.id=l.ref (missing AND s.kind='wake') for orphaned.
subject_key_for joins schedules WHERE id=? (also without filtering kind='wake') and produces schedule:<ref>. gated_task_ids does not join wake / schedule: gates directly (schedule: gates are checked outside gated_task_ids, as noted in breaker.py :: is_gated_at_any_stage, # SECTION E-BASE).
Sound: schedules.id is the correct key table/column for wake lifecycle rows. Defect: omitting AND s.kind='wake' in the orphan query (and in subject_key_for) lets a wake row pointing to a non-wake schedule (e.g., an operation schedule) pass as valid.
Falsifier: A DB constraint guaranteeing automation_lifecycle rows with kind='wake' can only reference schedules rows with kind='wake'.
adopted — Sound (confirmed):
_lifecycle_coverage joins both undeclared and orphaned on adopted_automations.id (l.ref = a.id).
This agrees with subject_key_for (SELECT unit FROM adopted_automations WHERE id=?), which translates id to adopted:<unit> (which in turn agrees with breaker.py :: Breaker.sweep_orphans, # SECTION E-BASE, querying adopted_automations.unit against automation_gates where 37 of 37 [LIVE] rows have id != unit). gated_task_ids does not check adopted units.
Falsifier: Any reader of automation_lifecycle with kind='adopted' querying by unit instead of id.
1b. Is warning the right severity?
Conditional verdict (confirmed): Whether warning is right depends on whether the §5o lifecycle enforcement flags are enabled (absent from pack: [UNCONFIRMED]), and _lifecycle_coverage fails to inspect that state:
While enforcement is OFF (fail-open; None runs): _lifecycle_coverage's docstring calls it a pre-migration readiness check before flipping the §5o flags. In that regime, warning would be defensible if the check actually measured schedules correctly instead of misclassifying 62 [LIVE] rows.
If enforcement is ON (fail-closed) or once rows are proposed: Any missing/proposed operation stops healthy work (the highest tier in Question 3: stops healthy work > lets broken work run > audit). Note a precision detail vs. # SECTION A-ASK: per holon/execution/lifecycle.py (# SECTION D-SEAM) and cmd_lifecycle_adopt (# SECTION C-NEW), automations run in testing (testing is real work on the real cadence) and production; they only fail to fire at proposed (or retired, or None once §5o enforces). Emitting "warning" with the reassuring message "nothing broke" after enforcement is enabled — or emitting nothing once adopt --apply leaves 58 rows at proposed — under-reports a live outage.
Falsifier: Show that doctor.py has a separate error-level check when §5o flags are active or when proposed rows block active schedules.
1c. Blind spots: what _lifecycle_coverage does NOT count that it should
Because counts are the only thing that catches missing or mismatched sets, these blind spots in holon/integrity/doctor.py :: _lifecycle_coverage (# SECTION B-NEW) are high-value:
Operation schedules and broken schedules.template_id hops (confirmed):
_lifecycle_coverage never queries schedules for operations (note 62 [LIVE] schedule-keyed operation rows vs. 58 [LIVE] tasks.recurring=1 rows — 62 != 58). Multiple schedules sharing a template task, operation schedules whose template_id has recurring=0, and schedules with template_id IS NULL or pointing to a missing/cancelled task (which cause subject_key_for to raise ValueError) are all invisible.
Falsifier: A 1-to-1 FK invariant ensuring every tasks WHERE recurring=1 has exactly one operation schedule and every operation schedule has a non-null template_id with recurring=1.
Declared rows at state='proposed' (stopped healthy work) and state='retired' with still-active backing objects (confirmed):
_lifecycle_coverage only checks NOT EXISTS, so the moment holon lifecycle adopt --apply runs without --then-testing, all 58 [LIVE] operations sit at proposed (stopped!) and _lifecycle_coverage reports 0 undeclared, 0 orphaned — clean.
Conversely, if a retired lifecycle row still has an active tasks.recurring=1, wake schedule, or adopted_automations row, it is counted as covered even though the backing automation may still be active; and if an operator retires an orphan instead of deleting it, _lifecycle_coverage counts it as orphaned forever because it doesn't filter state != 'retired'.
Falsifier: Another doctor check explicitly counts proposed / still-active retired automations.
Law 4 terminal task statuses (cancelled / done) and non-recurring operation refs (confirmed):
As holon/execution/breaker.py :: Breaker.sweep_orphans (# SECTION E-BASE) documents: "Law 4 sends status changes through Work._set, which sets status='cancelled' -- it does not delete the task."
_lifecycle_coverage checks tasks t WHERE t.recurring=1 without filtering out t.status IN ('cancelled', 'done'), so cancelled recurring tasks are counted as live undeclared automations. And its operation orphan check (SELECT 1 FROM tasks t WHERE t.id=l.ref) checks neither t.status nor t.recurring=1, so an operation row pointing to a cancelled or non-recurring task is never counted as orphaned. (Whether schedules also has an enabled/active column is absent from the pack: [UNCONFIRMED].)
Falsifier: Recurring template tasks are hard-deleted rather than set to cancelled/done via Work._set, or recurring is cleared to 0 on cancellation (even then, the orphan query still omits t.recurring=1).
Rows in automation_lifecycle with unknown kind, empty/null ref, or adopted_automations.unit empty (confirmed):
Queries filter l.kind IN ('operation','wake','adopted') individually. Any row with a bad kind or empty ref is invisible to both counts. Any adopted_automations row with null/empty unit passes _lifecycle_coverage yet makes subject_key_for raise ValueError.
Falsifier: SQLite CHECK constraints enforcing kind IN (...), ref != '', and adopted_automations.unit != ''.
Silent collapse of orphan checks when schedules / adopted_automations are absent, and global except Exception: return (confirmed):
If automation_lifecycle contains wake or adopted rows on a schema missing schedules or adopted_automations, if "schedules" in tables: skips their orphan count. Worse, tasks has no table-existence guard, so a missing tasks table or missing column (e.g., recurring) hits except Exception: return and silently emits 0 findings for all six queries (contrast Breaker.sweep_orphans, # SECTION E-BASE, which catches sqlite3.OperationalError per query and continues).
Falsifier: Schema creation guarantees tasks always exists and errors are surfaced by a separate check.
Unchecked orphan template: gates (plausible):
Breaker.sweep_orphans (# SECTION E-BASE) intentionally skips template: gates ("template: gates are kept unconditionally"). If a recurring operation is retired or its template is cancelled/deleted, its template: gate lingers forever unless lifecycle/doctor audits automation_gates against live operations.
Falsifier: Another doctor check audits orphaned template: gates in automation_gates.
Misleading merged count & remediation command (confirmed):
undeclared and orphaned are summed across all three kinds without per-kind breakdown (hiding that 62 of 62 [LIVE] orphans are operation schedule refs), and the message always tells the operator to run holon lifecycle testing <ref> --kind <kind> even when undeclared == 0 and only orphans exist.
Falsifier: None; visible directly in lines 73–80 of # SECTION B-NEW.
2. The adopt command (holon/cli.py :: cmd_lifecycle_adopt)
Anchor: # SECTION C-NEW, # FILE: research/audits/context-pack-2026-11-22-round-55/NEW-code-cli-adopt.py (lines 1,83).
2a. Law 4 and the raw DELETE FROM automation_lifecycle
Wrong on three counts (confirmed):
Destroys 62 [LIVE] valid operation rows because its orphans query uses tasks.id instead of schedules.id (see Verdict above).
Violates Lifecycle's single-writer invariant (# SECTION D-SEAM): Lifecycle's docstring states "The lifecycle table, read and written through one object... A second writer would be a second chance to get the flip wrong." Removing a lifecycle row erases governance state (including production grants, dossier, changed_by, note). cmd_lifecycle_adopt instantiates lc = _lifecycle(k) and then bypasses it with raw k.wconn.execute("DELETE FROM ..."), recording no actor, timestamp, or note, and performing no check that the row isn't production or still referenced.
Law 4 alignment: In this codebase (breaker.py line 345, # SECTION E-BASE), Law 4 keeps entity rows via status transitions (Work._set -> cancelled; Lifecycle.set_state -> retired) rather than deleting them, whereas operational cache/breaker rows (Breaker.sweep_orphans) are deleted inside the Breaker writer. If true dead-ref lifecycle rows are ever pruned rather than retired, that operation belongs on Lifecycle (e.g., lc.prune_orphan(...) gated on actor == CHAIR and matched to the exact same key rules as subject_key_for), not as raw SQL in holon/cli.py. (And if retired is used instead of DELETE, _lifecycle_coverage must exclude state='retired' from orphans.)
Falsifier: A design rule explicitly exempting automation_lifecycle orphan cleanup from Lifecycle (even then, the tasks.id join still deletes 62 valid rows).
2b. chair actor — should it be?
Command-level @command("lifecycle adopt", "chair", ...) and actor=vocab.CHAIR on declare/set_state("testing"): Sound in principle (confirmed):
While only testing -> production requires CHAIR inside Lifecycle.set_state (# SECTION D-SEAM), adopt --apply (without --then-testing) halts every newly declared live automation by putting it at proposed, and --prune-orphans deletes lifecycle rows fleet-wide. Restricting this command to chair prevents an employee or unattended kernel tick from causing a fleet outage or pruning governance rows.
Recording actor=vocab.CHAIR on declare + set_state("testing") accurately logs that the Chair authorized bulk adoption, and Lifecycle.set_state's note=COALESCE(?, note) cleanly preserves declare's note when set_state passes note=None. (Whether @command's "chair" parameter strictly enforces caller identity in the CLI dispatcher is outside the pack: [UNCONFIRMED].)
Gap (confirmed): --prune-orphans performs a raw DELETE, so chair is never recorded for deletions.
Falsifier: Show that adopt --apply --then-testing is intended to be invoked unattended by the kernel actor.
2c. Run twice / interrupted halfway / two run at once
Run twice:
Dry-run twice: Sound (read-only, deterministic ORDER BY). Note minor UX omission: --prune-orphans without --apply safely returns without deleting, though JSON output omits would_prune.
--apply --then-testing twice (clean first run): pending is empty on run 2 (NOT EXISTS), so it writes nothing — however, because of the operation key bug, run 1 wrote 58 [LIVE] broken tsk_… rows and left the 62 [LIVE] sch_… rows in orphans.
--apply followed by --apply --then-testing (confirmed bug): pending queries NOT EXISTS (SELECT 1 FROM automation_lifecycle ...). Run 1 without --then-testing puts all items at proposed (stopping them). Run 2 with --then-testing sees 0 rows in pending, declares 0, and leaves every newly declared automation stranded at proposed (stopped)! Compare _lifecycle_coverage's docstring, which notes that holon lifecycle testing moves an existing proposed row to testing — adopt --apply --then-testing does not.
Interrupted halfway (confirmed risk, transaction mode [UNCONFIRMED]):
cmd_lifecycle_adopt contains no explicit BEGIN, COMMIT, or SAVEPOINT. k.wconn's isolation_level and CLI commit behavior are outside the pack ([UNCONFIRMED]).
If k.wconn autocommits (isolation_level=None): interrupting halfway leaves a partial subset declared, orphans unpruned, and an interrupt between lc.declare(...) and lc.set_state(..., "testing") strands that automation at proposed, where a re-run with --then-testing will skip it (NOT EXISTS is now false).
If k.wconn runs in a single outer transaction rolled back on uncaught exceptions: an external SIGINT/KeyboardInterrupt rolls back cleanly — except if set_state raises a caught Exception after declare succeeded, except Exception: swallows it without a SAVEPOINT rollback and lets the outer commit persist a stranded proposed row.
Two run at once (confirmed TOCTOU race):
pending and orphans are materialized upfront (lines 29–50) before any write lock is acquired.
Two concurrent --apply runs fetch identical pending and orphans snapshots: Process B either hits LifecycleError("... already has a lifecycle row") (if Process A committed before B's self.row check), sqlite3.IntegrityError (PK collision if A committed between B's self.row check and INSERT), or sqlite3.OperationalError: database is locked.
Process B catches all of those inside except Exception as e:, appends "error" entries into declared (misreporting them, see 2d), and proceeds to --prune-orphans, deleting against a stale orphans snapshot (including rows already deleted by Process A, yet incrementing pruned += 1 anyway, or deleting rows fixed in the interim because DELETE doesn't re-verify NOT EXISTS).
Falsifier: Show that CLI command dispatch wraps every command in BEGIN IMMEDIATE and rolls back the whole connection whenever any item in declared has an "error" entry.
2d. Accuracy of reporting when declare (or set_state) raises
Inaccurately reports failures as successes (confirmed):
On any exception in lc.declare or lc.set_state, except Exception as e: appends {"kind": kd, "ref": rf, "error": str(e)} to the declared list.
The summary string uses len(declared):
f"declared {len(declared)} ({sum(1 for d in declared if d.get('state') == 'testing')} at testing), pruned {pruned} orphan(s)"
If all 58 [LIVE] declare() calls fail, the CLI prints "declared 58 (0 at testing), pruned ..." (or appends "-- they are at PROPOSED..."), hiding all errors from text output and falsely claiming 58 declarations succeeded.
Partial-step failure hidden: If lc.declare succeeds (proposed) and lc.set_state(..., "testing") raises, "state" is absent from declared[-1] — masking that the automation is now persisted at proposed (stopped!).
Misleading pruned count & non-halting failure: pruned += 1 does not check cur.rowcount, and errors in declared neither halt --prune-orphans nor raise/set non-zero exit status here.
Falsifier: A downstream _out() wrapper that inspects "error" keys inside "declared" and overrides both the summary message and process exit code (even then, the formatted string passed into _out() on line 80 is wrong).
3. Rank what is left (stops healthy work > lets broken work run > audit)
(Note per Reading Contract: the prior round's remaining-issues list is absent from this pack [ABSENT / UNCONFIRMED]. The ranking below orders every unresolved issue in Sections B–E and shows how Rounds 51–54 shifted the balance — introducing new Tier-1 outages/data-loss hazards that did not exist before Round 51/54.)
Tier 1 — Stops healthy work (highest; newly introduced by Rounds 51–54)
holon lifecycle adopt --apply --prune-orphans deletes all 62 [LIVE] operation lifecycle rows, and --apply inserts 58 [LIVE] tasks.id rows that break subject_key_for (confirmed — # SECTION B-NEW, # SECTION C-NEW, # SECTION D-SEAM): Destroys existing governance rows/dossiers and makes subject_key_for("operation", ref) raise ValueError for every adopted operation.
cmd_lifecycle_adopt --apply without --then-testing, or partial failure / recovery re-run (confirmed — # SECTION C-NEW): Strands live operations at proposed (stopped), and a follow-up --apply --then-testing skips them because NOT EXISTS finds the proposed row.
_lifecycle_coverage emits only "warning" regardless of §5o enforcement state and goes silent on proposed rows (confirmed — # SECTION B-NEW): If §5o fails closed, or after --apply leaves rows at proposed, stopped healthy operations produce at most a warning (or complete silence).
Tier 2 — Lets broken work run
The underlying operation key-space split-brain (schedules.id in # SECTION D-SEAM & 62 [LIVE] rows vs. tasks.id in # SECTION B-NEW, # SECTION C-NEW, and allegedly the unseen task reader) (confirmed / reader [UNCONFIRMED]): While readers and writers disagree on tasks.id vs schedules.id, state_of returns None ("not governed" pre-§5o) and subject_key_for cannot bridge operations to automation_gates (template:<id>).
_lifecycle_coverage ignores retired lifecycle rows whose backing task/schedule/adopted unit still runs, wake rows pointing to non-wake schedules, and broken schedules.template_id / empty adopted_automations.unit rows (confirmed — # SECTION B-NEW, # SECTION D-SEAM): Coverage reads clean while retired units stay active or subject_key_for crashes on bad bindings.
Law 4 cancelled/done task blind spot in _lifecycle_coverage and cmd_lifecycle_adopt (confirmed — # SECTION B-NEW, # SECTION C-NEW, # SECTION E-BASE): Cancelled recurring tasks (t.recurring=1, t.status='cancelled') are adopted as live operations, and cancelled operation refs are never flagged as orphans.
Tier 3 — Audit & integrity hygiene
cmd_lifecycle_adopt false success reporting on exceptions, unrecorded deletions (DELETE bypasses Lifecycle), pruned ignoring rowcount, missing table guards, and concurrent TOCTOU / missing transaction boundaries (confirmed — # SECTION C-NEW).
_lifecycle_coverage global except Exception: return, absent-table orphan skip, unknown kind blind spot, merged kind-less counts, and orphan remediation text (confirmed — # SECTION B-NEW).
Minor existing-base audit items in # SECTION D-SEAM & # SECTION E-BASE (confirmed):
Breaker.sweep_orphans() (# SECTION E-BASE) deletes schedule: and adopted: orphan gates properly, but returns len(gone), under-reporting the total dropped count (counts only work: gates).
Breaker.sweep_orphans() keeps template: gates unconditionally even if a recurring operation is permanently cancelled/retired.
subject_key_for (# SECTION D-SEAM) checks schedules WHERE id=? for wake without AND kind='wake', and does not verify schedules.template_id exists in tasks for operation.
Summary of mechanisms verified as sound
Lifecycle state machine (holon/execution/lifecycle.py, # SECTION D-SEAM): single-writer design, CHAIR guard on LIFECYCLE_FLIP, non-empty dossier enforcement on testing -> production with (dossier or None) in COALESCE, and subject_key_for's operation (schedules.id -> template:<template_id>), wake, and adopted (adopted_automations.id -> adopted:<unit>) mappings — sound (except the minor wake kind='wake' check).
Breaker reader/writer parity (holon/execution/breaker.py, # SECTION E-BASE): gated_task_ids, subject_keys_for, record_run_outcome, revert_stale_probes (Python UTC cutoff), and sweep_orphans (adopted_automations.unit join) — sound (aside from len(gone) return under-counting).
Coverage/adopt adopted join & wake undeclared join (# SECTION B-NEW, # SECTION C-NEW), plus dry-run default and @command(..., "chair", ...) gating (# SECTION C-NEW): sound.

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Fifth Re-Architecture Code Audit

62,236  tokens

 User 7:28 AM

# Reviewer prompt

This is the FIFTH round on this re-architecture. Rounds one to four found twelve instances of one
shape -- a reader asking about a different set than its writer records -- and all twelve were
closed. Rounds 41-54 then changed code nobody outside this session has seen.

Sections B and C are that code, extracted whole. Read them against D and E, which are the seam the
keys must agree with.

Section A has the three questions. The third asks you to rank what is left.

Two things I want from you that a diff review usually misses:

1. **The coverage check is a count, and counts are the only thing that catches a missing item.**
Every per-item check in this repo was blind to the 62 orphan rows. If you think the check's own
queries have a blind spot, that is the highest-value thing you can find here.
1. **The adopt command writes.** Report-only by default, but --prune-orphans issues a raw DELETE.
If that is wrong, say so before anything else -- it is the one line in this pack that destroys
data.

Rules: cite file and function; label each finding confirmed or plausible; name what would falsify
it. If a mechanism is sound, say so -- that is a result I will record.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-22-round-55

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

# SECTION A-ASK

# FILE: research/audits/context-pack-2026-11-22-round-55/ASK.md (lines 1,48)

# What this round asks

Four prior reviews found twelve instances of one shape: **a reader asking about a different set
than its writer records.** All twelve were closed. Rounds 41-54 then changed code that no external
reviewer has seen. This round reviews only that.

## 1. The coverage check (_lifecycle_coverage)

It exists because the live estate was measured ungoverned:

Code

```
125 lifecycle rows, all `testing`
62 operation rows keyed by SCHEDULE ids, 0 of which exist as tasks
58 recurring tasks with no lifecycle row
```

Each of those 62 rows was individually valid; none governed anything. Every other doctor check
validates an item, so none could see a missing one.

Read the code and answer:

- Does each query ask exactly what its comment claims? An operation's ref is the recurring
TASK's id; a wake row's ref is a schedule id; an adopted row's ref is an adopted id. Are
the three joins right, and are they the same joins subject_key_for and gated_task_ids make?
- It is a WARNING. Is that the right severity given the consequence -- 58 operations that will
not fire until promoted?
- What does it NOT count that it should?

## 2. The adopt command (holon lifecycle adopt)

Report-only by default; --apply declares; --then-testing prevents the pause;
--prune-orphans deletes rows whose ref no longer resolves.

- --prune-orphans issues a raw DELETE FROM automation_lifecycle. Law 4 says status changes go
through a writer. Is a lifecycle row a status change, and is a raw DELETE here correct?
- It is chair actor. Should it be?
- What happens if it is run twice? If it is interrupted halfway? If two run at once?
- Does it report what it did accurately when a declare raises?

## 3. Rank what is left

Order by who it hurts: stops healthy work > lets broken work run > audit. The prior round's
ordering was accepted; challenge it if the newer code changed the balance.

## Rules

- Cite file and function. A finding without a locator cannot be verified.
- Label each confirmed (traced in the source in front of you) or plausible.
- Name what would falsify it.
- Say plainly if a mechanism is sound. That is a real answer and I will record it as one.

# SECTION B-NEW

# FILE: research/audits/context-pack-2026-11-22-round-55/NEW-code-doctor-coverage.py (lines 1,80)

# EXTRACT: holon/integrity/doctor.py :: _lifecycle_coverage (round 51, unreviewed)

def _lifecycle_coverage(k, add) -> None:
"""Every automation this instance runs has a lifecycle row -- and every row's ref resolves.

Code

```
MEASURED LIVE 2026-11-22: 125 lifecycle rows, all `testing`, and

    62 operation rows  keyed by SCHEDULE ids, of which 0 exist as tasks
    58 recurring tasks w

**NOTE: the markdown read above is TRUNCATED** (it returned 4994 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.