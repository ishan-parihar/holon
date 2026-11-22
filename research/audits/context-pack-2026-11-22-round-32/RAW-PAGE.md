# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Executive Summary
The four closed fixes and three Round 27 self-repaired bugs are directionally sound in intent, but they are incomplete on the exact shape Question 2 asks about—and two fixes introduced or left behind concrete defects verifiable directly in # SECTION D-EVIDENCE:
The reader-vs-writer population shape is NOT gone. Three additional confirmed instances (plus one plausible instance across unprinted callers) remain in holon/execution/breaker.py and holon/execution/lifecycle.py:
gated_task_ids (# FILE: holon/execution/breaker.py (lines 1,452)) still joins on g.stage = t.stage and omits schedule: keys—Round 31 fixed schedule_gated and walked past the function Round 27 finding (d) originally named.
subject_key_for('operation', ...) (# FILE: holon/execution/lifecycle.py (lines 1,223)) maps an operation exclusively to template:<id>, hiding schedule:<id> dispatch gates that schedule_gated now stops on.
subject_key_for('wake', ...) (# FILE: holon/execution/lifecycle.py (lines 1,223)) still fabricates schedule:<ref> with no database lookup—Round 30 fixed adopted and walked straight past wake in the next if branch above it.
(Plausible) _retired_automations() vs _sample_verification invert blacklist vs whitelist semantics (FIXES.md §4w vs LEDGER-NEW.md Round 32) on schedules without a lifecycle row and on adopted rows.
Defects introduced or exposed inside the changed code:
Lifecycle.set_state (# FILE: holon/execution/lifecycle.py (lines 1,223)) passes (dossier or None) without .strip(), so whitespace (dossier=" ") defeats Round 27's blank-dossier guard and erases a stored dossier on promotion to production.
Breaker.record_failure (# FILE: holon/execution/breaker.py (lines 1,452)) protects state == "gated" (already_gated) but ignores state == "probing", overwrites check_id, gated_at, and note even when already_gated is True, and leaves disposition_for gating permanently on strike 1 for NULL/'unknown' (81.1% of prior failed runs [PRIOR]) and verification_efficacy with no auto-re-arm path—stopping healthy work after a single unclassified hiccup.
(Note on pack coverage: # SECTION D-EVIDENCE includes full source only for holon/execution/breaker.py and holon/execution/lifecycle.py. Claims touching schedule_gated, _retired_automations, _sample_verification, Kernel.record_dispatch, holon.core.vocab.BREAKER_THRESHOLDS, or CLI/service.py callers rest on # SECTION A-STATE / # SECTION E-LEDGER and are labelled plausible rather than confirmed.)
Severity Ordering (Stops Healthy Work > Lets Broken Work Run > Audit / Phantom Identity)
Rank	Severity	Impact class	Status	Locator (File & Function)
1	S1 (Critical)	Stops healthy work on 1 unclassified/efficacy blip (no auto-re-arm path)	confirmed (code)	holon/execution/breaker.py: disposition_for, Breaker.record_failure, Breaker.enter_probing
2	S1 (High)	Stops healthy work if Chair-released dispatch gate reverts after clean run	plausible (dispatch writer absent)	holon/execution/breaker.py: record_run_outcome, Breaker.revert_stale_probes (Kernel.record_dispatch)
3	S2 (High)	Lets broken/gated work run: multi-stage works & boundary gates bypass claim exclusion (Shape #5)	confirmed	holon/execution/breaker.py: gated_task_ids
4	S2 (High)	Silent split-brain: stopped operation (schedule:<id>) looks healthy to subject_key_for (Shape #6)	confirmed	holon/execution/lifecycle.py: subject_key_for; holon/execution/breaker.py: is_gated_at_any_stage
5	S2 (Medium)	Un-gates failed probe / drops check_id / concurrent probe flood / concurrent success clears operational gate	confirmed	holon/execution/breaker.py: Breaker.record_failure, Breaker.record_success, record_run_outcome
6	S3 (Medium-High)	Grants production without evidence: dossier=" " blanks stored path; set_dossier allows blanking	confirmed	holon/execution/lifecycle.py: Lifecycle.set_state, Lifecycle.set_dossier
7	S3 (Medium)	Blacklist/whitelist mismatch on un-declared schedules & adopted rows; dangling rows crash loops (Shape #8)	plausible / confirmed	holon/execution/lifecycle.py: Lifecycle.all, subject_key_for (_retired_automations, _sample_verification)
8	S3 (Medium)	Phantom key fabricated for missing wake IDs (Shape #7)	confirmed	holon/execution/lifecycle.py: subject_key_for
9	S4 (Low-Medium)	Silent R3 opt-out & command_error mode mismatch in [breaker] class_checks.<class>	confirmed (mode/guard) / plausible (config)	holon/execution/breaker.py: disposition_for, Breaker.enter_probing
Question 1: Are the fixes right, and did any introduce or miss a defect?
1.1 record_failure now refuses to un-gate (# FILE: holon/execution/breaker.py (lines 1,452))
Direct answer to the prompt's worry: Refusing to un-gate inside Breaker.record_failure cannot stop "even if the next three runs would have succeeded." Runs that succeed route through record_run_outcome (status == "succeeded") to Breaker.record_success, which unconditionally deletes the (subject_key, stage) gate row. A second failure is never evidence that a subject recovered. The Round 27 invariant (already_gated = bool(row) and row["state"] == "gated", preserving state="gated" and row["mode"]) is right.
What IS broken or introduced around this fix:
confirmed — NULL/'unknown' (limit=1) + no class_checks IS what stops healthy work (S1):
disposition_for gives retry_after = 0 (limit = 1) to verification_efficacy (("efficacy", 0)), execution + command_error (("efficacy", 0)), and execution + NULL/'unknown' (("agent", 0)—which carries 615 of 758 failed runs, 81.1% [PRIOR]/[IN-SAMPLE], # FILE: holon/execution/breaker.py (lines 1,452)).
Before Round 27, a concurrent/subsequent route_timeout/deadline/no_output failure (agent, retry_after = 3, limit = 4 [IN-SAMPLE], # FILE: research/audits/context-pack-2026-11-22-round-32/FIXES.md (lines 1,176)) inadvertently reset a 1-strike gate back to retrying. With that bug closed, a single transient unclassified failure (NULL/'unknown') or verification_efficacy hiccup permanently freezes the automation with check_id = None (since no [checks.class] repair check corresponds to "unknown"), refusing enter_probing and requiring manual holon lifecycle release.
Falsifier: Call record_run_outcome(conn, task_id, "failed", None); the row immediately enters state='gated' with check_id=NULL and enter_probing(..., check_passed=True) returns False.
confirmed — Breaker.record_failure does not protect state == "probing" (S2):
already_gated checks only row["state"] == "gated". While record_run_outcome intercepts b.is_probing(key, stage) before calling record_failure, record_failure is a public Breaker method used by non-execution boundaries (dispatch, contract_rubric, verification_efficacy). If any caller invokes record_failure while row["state"] == "probing" and n < limit (e.g., if BREAKER_THRESHOLDS["rubric"] > 2; exact rubric threshold absent from # SECTION D-EVIDENCE), record_failure writes state = 'retrying' over 'probing' and clears probe_at—un-gating a failing probe. Even when n >= limit, it overwrites mode and increments streak, violating record_probe_failure's contract ("streak is deliberately untouched").
Falsifier: Set automation_gates row (subj, stg) to state='probing', streak=1, mode='operational', probe_at=_now(), then call Breaker(conn).record_failure(subj, stg, "agent", retry_after=3); state becomes 'retrying' and probe_at becomes NULL.
confirmed — already_gated preserves mode but overwrites check_id, gated_at, and note (S2):
In Breaker.record_failure, if already_gated: mode = row["mode"], yet bound = check_id if (check_id or "").strip() else (row["check_id"] if row else None) and gated_at = _now() and note = excluded.note still execute. If Run 1 gated operational with check_id='chk.dep', and concurrent Run 2 fails with a class mapped in class_checks to 'chk.net' (e.g., route_timeout), the gate stays mode='operational' while its check_id silently mutates to 'chk.net' and its note mutates to Run 2's failure—allowing 'chk.net' passing to auto-re-arm an unresolved dependency failure.
Falsifier: Call record_failure(s, "execute", "operational", retry_after=0, check_id="chk.dep", note="missing bin"), then record_failure(s, "execute", "agent", retry_after=3, check_id="chk.net", note="timeout"); mode remains 'operational', check_id becomes 'chk.net', and note becomes 'timeout'.
confirmed — Two concurrency asymmetries (S2):
Probe flood: is_gated, is_gated_at_any_stage, and gated_task_ids all check state == 'gated'. Once released to 'probing', nothing restricts the subject to "exactly one probe run" (enter_probing docstring): every ready task and 2-minute schedule tick can run concurrently until one finishes.
Concurrent success erases an operational gate: In record_run_outcome, if Run 1 fails missing_dependency (operational, gated with check_id) while Run 2 (already in flight under unlimited) succeeds, Breaker.record_success unconditionally deletes the gate without check_id ever passing.
Falsifier: Gate (template:T, 'execute') with check_id='chk.dep'; call record_run_outcome(conn, ready_task_id, 'succeeded', None); the row in automation_gates is deleted.
1.2 schedule_gated now consults schedule:<id> and template:<id> at ANY stage (# FILE: holon/execution/breaker.py (lines 1,452), # FILE: research/audits/context-pack-2026-11-22-round-32/FIXES.md (lines 1,176))
Does one broken operation stop its neighbours?
Distinct operations (template_A vs template_B): No (confirmed via subject_for and subject_key_for—each operation keys on its own template:<task_id>). (Plausible caveat outside # SECTION D-EVIDENCE: if schedule_gated constructs f"template:{template_id}" without checking if template_id:, a wake schedule with template_id=None would query "template:None", though nothing valid writes "template:None" because breaker.subject_key rejects empty ref.)
Two schedules sharing one template_id: Yes, both stop on a run failure because _fire_recurring stamps requested_by = 'recurring:<template_id>' rather than schedule_id (subject_for docstring, # FILE: holon/execution/breaker.py (lines 1,452)), so both share the template:<id> gate—which is consistent if the shared template itself is broken—while a dispatch crash on schedule:<id> stops only that schedule.
Defects this fix walked past:
confirmed — gated_task_ids still keys on g.stage = t.stage (S2, Shape #5): Detailed in Question 2.
confirmed — subject_key_for('operation', ...) hides schedule:<id> dispatch gates (S2, Shape #6): Detailed in Question 2.
plausible — Chair-released dispatch gate can re-lock healthy operations after 15 minutes (S1): record_run_outcome only clears (template:<id>, stage) (or (work:<id>, stage)), never ('schedule:<id>', 'dispatch'). Unless Kernel.record_dispatch (absent from # SECTION D-EVIDENCE) calls Breaker.record_success('schedule:<id>', 'dispatch') on a successful dispatch, releasing a dispatch gate lets the operation run cleanly while leaving ('schedule:<id>', 'dispatch') in state='probing', until revert_stale_probes flips it back to 'gated' 15 minutes later (# FILE: holon/execution/breaker.py (lines 1,452)).
Falsifier: Inspect Kernel.record_dispatch in the tree; if it does not clear ('schedule:<id>', 'dispatch') via record_success, release a dispatch gate, run a successful dispatch + execution, and invoke revert_stale_probes(older_than_s=0).
1.3 subject_key_for('adopted', missing) now raises (# FILE: holon/execution/lifecycle.py (lines 1,223))
Raising on missing IDs is strictly safer than fabricating phantom subject keys (adopted:<id>).
Defects walked past (confirmed):
subject_key_for('wake', missing) still returns 'schedule:<ref>' with no DB lookup (S3, Shape #7): Detailed in Question 2.
Orphaned automation_lifecycle rows break bulk readers (S3): Breaker.sweep_orphans (# FILE: holon/execution/breaker.py (lines 1,452)) deletes only orphaned work:% gates. If a row in adopted_automations is deleted or schedules.template_id is cleared while its automation_lifecycle row persists, any caller iterating Lifecycle.all() or Lifecycle.by_state() and invoking subject_key_for aborts the whole iteration with ValueError.
Falsifier: Insert automation_lifecycle(kind='adopted', ref='auto_gone', state='testing', ...) with no row in adopted_automations, then call [subject_key_for(conn, r['kind'], r['ref']) for r in Lifecycle(conn).all()]; it raises ValueError.
1.4 Round 27 dossier fix (# FILE: holon/execution/lifecycle.py (lines 1,223))
confirmed — Whitespace dossier=" " still defeats the Round 27 guard (S3):
Lifecycle.set_state checks attached = (dossier or "").strip() or (row["dossier"] or "").strip(), correctly treating whitespace as absent.
Two lines later, the UPDATE passes (dossier or None) without .strip(). Because " " is truthy in Python, COALESCE(" ", dossier) writes " " over a real stored dossier path—producing a production row with a blank dossier, the exact failure Round 27 fixed for "".
Additionally, Lifecycle.set_dossier has no blank-path check, allowing an already-production row's dossier to be overwritten with "" or " ".
Falsifier: On a testing row with dossier="/tmp/ok.md", call Lifecycle(conn).set_state("operation", "sch_1", "production", actor="chair", dossier=" "); the row transitions to production with dossier == " ".
1.5 _retired_automations now holds proposed too (# FILE: research/audits/context-pack-2026-11-22-round-32/FIXES.md (lines 1,176))
Blocking proposed in _retired_automations() is the right default for R1 (declared, never run) and matches Lifecycle.declare (# FILE: holon/execution/lifecycle.py (lines 1,223)), and FIXES.md §4w reports the tick output explicitly names proposed vs retired.
Gap (plausible, outside # SECTION D-EVIDENCE): _retired_automations() is described as "the tick's only 'do not fire' list" and reads state IN ('proposed', 'retired'). That leaves schedules missing an automation_lifecycle row able to fire (see Shape #8 below), and leaves proposed/retired unenforced for adopted units (external systemd/cron units not fired by tick) or any non-tick manual invocation unless separate guards check Lifecycle.state_of.
Falsifier: Inspect _retired_automations() and any non-tick execution / adopted runner paths in the tree for whether they query state IN ('proposed', 'retired') vs state NOT IN ('testing', 'production').
1.6 [breaker] class_checks.<class> new config (# FILE: research/audits/context-pack-2026-11-22-round-32/FIXES.md (lines 1,176), # FILE: holon/execution/breaker.py (lines 1,452))
Binding None at runtime rather than inventing a check is right (inventing a check would open gates without verifying repair).
Three defects / tensions (confirmed in breaker.py, plausible on config/checks):
Silent opt-out (S4): When [breaker] class_checks.<class> is absent in holon.toml, operational gates (permission, missing_dependency, invalid_configuration, tools_refused) silently bind check_id=None and can never auto-re-arm. holon doctor should warn when operational classes have no configured check mapping.
command_error mode/story mismatch (confirmed in breaker.py): FIXES.md §4x and LEDGER-NEW.md Round 29 group command_error as an operational gate fixed by class_checks, whereas disposition_for (# FILE: holon/execution/breaker.py (lines 1,452)) returns ("efficacy", 0). Because Breaker.enter_probing gates on check_id without inspecting mode, configuring class_checks.command_error does auto-re-arm an efficacy gate—which means an environment check can re-arm a broken command/prompt.
Global per-class key vs per-operation fault + check=None loophole (confirmed in breaker.py): class_checks maps one check to an entire failure class regardless of which template failed (risking instant 2-minute re-arm loops if the global check passes while one operation's dependency is missing, or blocking unrelated operations if the global check tests everything). Also, Breaker.enter_probing writes if check is not None and check != bound: return False, allowing a caller passing check=None to bypass check-name matching.
Falsifier: Run holon doctor with no [breaker] class_checks.* keys; inspect disposition_for("execution", "command_error") returning ("efficacy", 0); call enter_probing(subj, stage, check_passed=True) with check=None on a gate bound to "chk.x" (returns True).
Question 2: What did the fixes miss? Is the reader-vs-writer shape gone?
No — the shape is NOT gone. You closed the four instances reported in the last round, and three new confirmed instances (plus one plausible instance across unprinted modules) remain in the same two files:
Instance #5 (confirmed, High): gated_task_ids still queries g.stage = t.stage and omits schedule: keys
Writer / sibling reader: disposition_for + record_failure write gates at both task stages (execute, plan) and boundary stages (dispatch, contract_rubric, verification_efficacy — # FILE: holon/execution/breaker.py (lines 1,452)), and schedule_gated now reads is_gated_at_any_stage on both schedule:<id> and template:<id> (FIXES.md §4z).
Divergent reader: gated_task_ids (# FILE: holon/execution/breaker.py (lines 1,452)) still filters AND g.stage = t.stage and computes only template: and work: keys—despite Round 27 finding (d) explicitly naming gated_task_ids (FIXES.md §4v).
What still breaks:
Multi-stage one-off work:<id> (never touched by schedule_gated) gated at execute still has ready plan / review / sibling tasks claimed and executed.
Any gate at a boundary stage (dispatch, contract_rubric, verification_efficacy) on work:<id> or template:<id> never satisfies g.stage = t.stage, so gated_task_ids excludes zero ready tasks.
Already-instantiated recurring tasks (template:<id>) at stages other than the gated stage, or queued under a schedule gated at schedule:<id>, are still claimed.
Key normalization edge divergence: subject_for uses case-sensitive req.startswith("recurring:") and falls back to work:<id> when requested_by == "recurring:" (empty suffix); gated_task_ids uses SQLite LIKE 'recurring:%' (case-insensitive for ASCII) and computes 'template:' when requested_by == 'recurring:'.
Falsifier: Create a one-off parent work w with ready task t1 (stage='plan') and gated (work:<w>, 'execute', state='gated')—or a template:<tpl> gate at stage='verification_efficacy' with a ready task at 'execute'—and call gated_task_ids(conn): the ready task is not returned.
Instance #6 (confirmed, High): subject_key_for('operation', sch_id) sees only template:<id>, blind to schedule:<id> gates enforced by schedule_gated
Writer / tick reader: Dispatch crashes write subject_key = 'schedule:<sch_id>', stage = 'dispatch', and schedule_gated (Round 31) now stops the operation when either schedule:<sch_id> or template:<tpl_id> is gated (# FILE: holon/execution/breaker.py (lines 1,452), # FILE: research/audits/context-pack-2026-11-22-round-32/FIXES.md (lines 1,176)).
Divergent translator: subject_key_for(conn, 'operation', sch_id) (# FILE: holon/execution/lifecycle.py (lines 1,223))—documented in FIXES.md §4y as the single place "every reader asks ... instead of inventing a lookup"—returns only template:<tpl_id>. Any dossier, status check, or lifecycle command keyed via subject_key_for sees a healthy, un-gated operation while schedule_gated has halted it.
Falsifier: Gate ('schedule:sch_1', 'dispatch') for an operation sch_1 (template_id='tsk_1'); is_gated_at_any_stage('schedule:sch_1') is True, while subject_key_for(conn, 'operation', 'sch_1') returns 'template:tsk_1', for which is_gated_at_any_stage is False.
Instance #7 (confirmed, Medium): subject_key_for('wake', missing_id) fabricates 'schedule:<ref>' with no DB lookup
Sibling branches: subject_key_for('operation', ref) queries schedules and raises ValueError; subject_key_for('adopted', ref) queries adopted_automations and raises ValueError (# FILE: holon/execution/lifecycle.py (lines 1,223)).
Divergent branch: if kind == "wake": return breaker.subject_key("schedule", ref) performs zero database verification—even though FIXES.md §4y printed wake -> any string -> schedule:<ref> right above adopted and claimed "The rule is now uniform: an id that resolves to no row is an error, not a name." It also accepts an operation schedule ID passed with kind='wake' instead of rejecting it.
Falsifier: Call subject_key_for(conn, "wake", "sch_missing"); it returns "schedule:sch_missing" instead of raising ValueError.
Instance #8 (plausible, Medium-High): _retired_automations() (blacklist) vs _sample_verification (whitelist) disagree on undeclared schedules and adopted rows
Basis in pack: # FILE: research/audits/context-pack-2026-11-22-round-32/FIXES.md (lines 1,176) (§4w) and # FILE: research/audits/context-pack-2026-11-22-round-32/LEDGER-NEW.md (lines 1,11) (Rounds 28 & 32); full source of _retired_automations and _sample_verification is outside # SECTION D-EVIDENCE.
Population mismatch: _retired_automations() excludes state IN ('proposed', 'retired') (blacklist), whereas _sample_verification enforces 100% verification only when state == "testing" (whitelist). If any schedule exists in schedules with no row in automation_lifecycle, _retired_automations() fires it, while _sample_verification (None == "testing" -> False) treats it like production and samples out verification. Likewise, if a proposed or retired run executes outside the tick, _sample_verification treats != "testing" as sampled production.
Falsifier: Inspect _retired_automations() and _sample_verification() in the tree; run a tick and verification sampler for a schedules row that has no automation_lifecycle row.
Question 2b: Is proposed the only stateful distinction, or do all four states have distinct behaviour?
Across holon/execution/lifecycle.py (# FILE: holon/execution/lifecycle.py (lines 1,223)) and # FILE: research/audits/context-pack-2026-11-22-round-32/LEDGER-NEW.md (lines 1,11) (Rounds 28 & 32):
First, Round 32's ledger claim ("exactly ONE line in the kernel changes behaviour on automation_lifecycle.state -- _sample_verification's == 'testing' rule") slightly undercounts: Round 28's _retired_automations() also reads state IN ('proposed', 'retired').
However, at runtime the four states collapse to three behavioural buckets (not four, and not two):
{proposed, retired} — Identical runtime firing behaviour: Both stop the schedule from firing in _retired_automations(). Their only differences are the tick report's reason label and the one-way graph edge in _ALLOWED (proposed -> retired is legal; retired -> proposed is not; both must pass through testing to reach production).
{testing}: Fires in tick and receives 100% verification (state == "testing").
{production}: Fires in tick and receives sampled verification (verify_sample_rate = 0.2 after trusted_after = 10 [LIVE], LEDGER-NEW.md Round 32), protected by actor == CHAIR and non-blank dossier in Lifecycle.set_state.
(Minor cleanup in holon/execution/lifecycle.py: _ALLOWED["testing"] includes "testing" in ("production", "retired", "testing"), which is dead code only because if current == state: rejects self-transitions first.)
Question 2c: Are any of the four breaker modes / budgets now wrong given non-ungating?
Evaluating disposition_for (# FILE: holon/execution/breaker.py (lines 1,452)):
(Absent from pack: vocab.BREAKER_THRESHOLDS exact integer values for "rubric" and "agent"—we only observe retry_after = 3, limit = 4 for agent in breaker.py and FIXES.md §4v [IN-SAMPLE].)
agent (NULL / 'unknown') — WRONG / TOO SEVERE (retry_after = 0, limit = 1):
agent actually applies two contradictory budgets: retry_after = 3 (limit = 4) for {route_timeout, deadline, no_output} vs retry_after = 0 (limit = 1) for NULL/'unknown' (81.1% of failed runs [PRIOR]/[IN-SAMPLE]).
Prior to Round 27, a concurrent timeout failure accidentally bumped a 1-strike unknown gate back to retrying. Now that record_failure refuses to un-gate, limit = 1 permanently halts healthy automations on a single transient unclassified run with check_id = None and no [checks.class] repair path. If the 4-try cost (758 -> 2000+) prohibits limit = 4, retry_after = 1 (limit = 2, matching dispatch) bounds worst-case volume at 2x without freezing healthy work on strike 1.
efficacy (verification_efficacy and command_error, retry_after = 0, limit = 1):
verification_efficacy gates on strike 1 with no [checks.class] auto-re-arm path; one noisy/flaky efficacy failure permanently halts work until manual Chair release().
command_error sits in mode="efficacy" (limit = 1) while Round 29 treats it as an operational class wired to [breaker] class_checks.command_error. Either command_error belongs in mode="operational" (if environment checks verify repair) or it is an efficacy defect that should not auto-re-arm via a generic [checks.class] check.
operational (dispatch retry_after = 1; execution operational classes retry_after = 0):
Budgets are sound only when [breaker] class_checks.<class> is actually populated (and Kernel.record_dispatch clears schedule:<id> on successful dispatch); otherwise 0-retry operational gates degrade into permanent manual-only locks.
rubric (contract_rubric, max(0, BREAKER_THRESHOLDS["rubric"] - 1)):
Sound assuming BREAKER_THRESHOLDS["rubric"] >= 2; exact threshold cannot be verified because holon/core/vocab.py is not in # SECTION D-EVIDENCE.
Concrete Next Checks / Falsifiers Summary
Verify gated_task_ids (holon/execution/breaker.py): Replace g.stage = t.stage (or restrict boundary-stage/multi-stage works properly) and include schedule:<id> gates if instantiated tasks can belong to a schedule gate.
Verify Kernel.record_dispatch (outside pack): Confirm whether successful dispatch clears ('schedule:<id>', 'dispatch') via Breaker.record_success, and align subject_key_for('operation', ...) with schedule:<id> dispatch gates.
Verify subject_key_for('wake', ...) and Lifecycle.set_state (holon/execution/lifecycle.py): Check schedules existence (and absence of template_id) for 'wake', and change (dossier or None) to (dossier or "").strip() or None.
Verify _retired_automations() & _sample_verification() (outside pack): Confirm how schedules without an automation_lifecycle row and adopted rows in proposed/retired are handled.

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# System Fix Audit and Review

72,822  tokens

 User 1:16 AM

# Reviewer prompt

You are reviewing the FIXES to a system, not the system from scratch. A prior round of yours found
four defects; all four are closed. The pack holds the design record's account of each fix (A-STATE),
the questions this round asks (B-ASK), the laws (C-LAW), the two changed mechanisms as source
(D-EVIDENCE), and the ledger rows for the fix rounds (E-LEDGER).

Answer the questions in B-ASK. Rules that make the answer usable:

- **A fix is a change, and a change can be wrong.** Do not assume a closed finding means a correct
fix. The most valuable thing you can do is find a defect the fix INTRODUCED, or a second defect
the fix walked past.
- **Cite the artefact.** File and function for every claim. A finding without a locator cannot be
verified and will not be adopted.
- **Label each finding confirmed or plausible.** Confirmed means you traced it in the source in
front of you.
- **Name what would falsify it.** The next round verifies against the tree.
- **Question 2 is the one I care most about.** The prior round's sharpest finding was a shape: a
reader consulting a different population than its writer. I found four instances across four
rounds and closed them. Tell me whether the shape is gone or whether I have only closed the
instances I happened to look at. If you can find a fifth instance, that is worth more than a
comment on any of the four fixes.
- **Be specific about severity.** A defect that stops healthy work outranks a defect that lets
broken work run one more time.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-22-round-32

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

# FILE: research/audits/context-pack-2026-11-22-round-32/FIXES.md (lines 1,176)

## 4v. Round 27: the external review, and three defects it found that I had written

Round 26 built the pack and could not send it (a stale composer in the tool's own tab). Round 27 sent
it -- 135,699 characters to Hydrogen at xhigh -- and got 21,296 characters back. Three of its
findings reproduced against the tree on the first try, and **all three were in code I had written and
tested myself.**

Code

```
(1) record_failure un-gated a gated subject
    Two runs in flight; the first closes operational (limit 1, gates), the second agent
    (retry_after 3, limit 4). n = 2 < 4, so state = 'retrying' was written OVER the gate.
    A second failure unlocked the breaker. The mode went with it, and a caller naming no
    check_id erased the binding that says what repairs the subject.

(2) revert_stale_probes compared 'T' against ' '
    probe_at is written by _now() as 'YYYY-MM-DDTHH:MM:SS.ffffffZ'; the cutoff was built by
    SQLite's datetime('now', ?) as 'YYYY-MM-DD HH:MM:SS'. Index 10 is 'T' (0x54) against ' '
    (0x20), so on the same UTC date the comparison is always False. A probe opened at 00:01Z
    would not revert until the next UTC day: 24 hours, not fifteen minutes. The same method
    wrote gated_at with datetime('now'), a space-separated stamp into a column _now() fills
    with 'T...Z'.

(3) the dossier rule I added in round 16 was defeated by dossier=""
    The guard accepted the STORED path when the argument was blank -- right -- and then
    COALESCE(?, dossier) wrote that blank over it, because SQLite returns the empty string
    rather than NULL. Promoting produced a production row with no dossier, which is the exact
    state the rule exists to prevent.
```

### Why my own tests missed all three

Each has the same shape: **the test asserted the property I believed the code had, not the property
the code could lose.**

Code

```
(1) no test ran two failures of DIFFERENT classes against one subject. Every test used one
    class, so the budget never disagreed with the mode.
(2) the stale-probe test used probe_at='2020-01-01T00:00:00Z'. A timestamp so old the year
    decides, where the format never matters. The reviewer's falsifier -- a real _now()
    timestamp, twenty minutes ago, same UTC date -- is the case that runs.
(3) the dossier test asserted that a flip with NO dossier is refused, and

**NOTE: the markdown read above is TRUNCATED** (it returned 4994 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.