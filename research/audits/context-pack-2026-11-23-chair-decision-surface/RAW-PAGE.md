# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Audit Summary
The system cannot reach zero human interventions with zero silent failures via autonomy.mode = delegated, nor are the five clauses actually green. Below are all findings ranked worst-first by cost to the success condition, followed by which worries can safely be dropped.
Ranked Findings (Worst Cost to Success Condition First)
1. autonomy.mode = delegated is wrong, and the 259 Chair queue contains derivable/infra-blocked work — CONFIRMED (mechanism/figures) / PLAUSIBLE (retroactive re-routing)
Where: # SECTION A-ASK (docs/design/2026-11-21-automation-rearchitecture.md, lines 3687–3750); # SECTION F-EVIDENCE (docs/REGRESSION.md, Rounds 80, 82, 86, 90, 91); # SECTION G-LAW (AGENTS.md, Law 10).
Plain verdict on autonomy.mode = delegated: It is the wrong decision for five reasons shown in the pack:
Fails the success condition by arithmetic: Clearing only the 182 G2 rows ([LIVE], # SECTION A-ASK) leaves 77 G3 rows ([LIVE], # SECTION A-ASK) on the Chair (77 > 0), plus all future G3 plans. (Note: the grading reasons generating those 77 G3 items are absent from the pack [UNCONFIRMED].)
Does not widen employees or existing tasks: The delegated preset sets ceo_initial_max = 2 (# SECTION A-ASK), not employee initial authority (9 active employees hold 1, 20 hold -1, [LIVE], # SECTION A-ASK). Per # SECTION F-EVIDENCE (Round 82, org.py:277), ceo_initial_max is written into the authority table at hire time (Ava was hired 2026-10-21 at 1), and all 182 queued rows already store approver = 'chair'. Without retroactive table migration and re-running resolve_approver over existing rows (PLAUSIBLE, needs org.py/work.py), flipping the mode clears 0 of the 182 G2 items.
Creates a single-person bottleneck and self-approval loop on Ava: Round 80 (# SECTION F-EVIDENCE) shows Ava holds ceo head+planner in Executive Office, and Round 82 notes resolve_approver enforces "nobody approves their own plan." Any plan Ava authors still bounces back to the Chair, while all non-Ava G2 plans funnel onto one CEO because auto_promote_cap = 3 requires promote_after = 10 verified successes (# SECTION A-ASK), which item 2 proves is unreachable (Milo has 4, [LIVE]).
Weakens governance (widen_approver = ceo) to route around broken verification: Round 91 (# SECTION F-EVIDENCE) proves classes stay stuck below novelty_min_verified = 3 (# SECTION A-ASK) because verify fails 26 of 45 times (58% [LIVE] at R91), leaving only 9 of 226 (4% [LIVE]) execute outputs verified and 1 ([LIVE]) in a classed task.
Root cause violates Law 10: Round 91 (# SECTION F-EVIDENCE) traces the active verify failure to /home/ishanp/organism/organism/ventures/architectural-leads not existing / /home/ishanp/organism denying listing (--x). That is a Stack B (Hermes organism / ventures) path (# SECTION G-LAW, Law 10: "A's work never waits on B"), yet Stack A's verify stages are waiting on it and failing, pinning novelty floors at G2.
Decisions presented as the Chair's that are actually derivable ("queue exists only because nothing asks"):
Recurring proved operations pinned at G2 (# SECTION A-ASK; # SECTION F-EVIDENCE Rounds 86, 90, 91): 35 automations ([LIVE], R97) have already proven two successful runs (probed=1), and 11 [PRIOR] recon schedules repeatedly sit at [research done, plan done, approve READY] (R86), yet grading.verified_in_class ignores runs / probed history and keeps flooring recurring plans at G2 -> Chair. (Whether production status or probed=1 can lift script/novelty G2 floors without touching Chair-only lifecycle promote is PLAUSIBLE, needs grading.py.)
Gates from stale dispatches after healthy runs (# SECTION E-GATES; # SECTION F-EVIDENCE Round 87): 5 [PRIOR] gates were opened at 02:05 by reaping 2-day-old dispatches even though runs on those same schedules had already SUCCEEDED (01:45, 02:01), yet they remain Chair release() items because nothing attaches or runs a verification check.
Resolved backup/run-failure incidents (# SECTION F-EVIDENCE Rounds 94–95): the scheduled backup failed (2026-10-31) sits open despite 3 complete, failures=0 ([PRIOR] at R94) because _resolve_incidents only queries Incident: doctor reports % and never checks backup health.
2. Counts, gates, and states that can never change without human intervention — CONFIRMED
Where: # SECTION E-GATES (holon/execution/breaker.py, lines 364–372); # SECTION F-EVIDENCE (docs/REGRESSION.md, Rounds 80, 87, 88, 89, 90, 93, 94, 95, 96); # SECTION G-LAW (Law 4).
E-GATES verdict (breaker.py, lines 364–372):
Lines 369–372 (if not check_passed: return False; bound = (row["check_id"] or "").strip(); if not bound: return False) are RIGHT. Auto-rearming a gate when no check was bound would open on arbitrary/unrelated signals and re-introduce silent failures.
HOWEVER, the system around E-GATES creates permanent gates: Because all 8 of 8 [LIVE] open gates have no check_id, and schedule_gated() + gated_task_ids() (Round 93) halt both future wakes and pending tasks for that subject, no post-fix run or check can ever happen automatically. Every breaker trip requires Chair release(). Observed monotonic climb in # SECTION F-EVIDENCE: 5 (R87, [PRIOR]) → 6 (R88, [PRIOR]) → 7 (R93, [PRIOR]) → 8 (R96 / [LIVE]). (Gate-opening code in breaker.py lines 1–363 is PLAUSIBLE, not in pack.)
Terminal failed-work incidents (# SECTION F-EVIDENCE Rounds 94–95; # SECTION G-LAW Law 4): _incidents opens Incident: runs keep failing on <task> whenever w.status = 'failed' has >= 2 failed runs. By Law 4, failed is terminal (only Chair Work.replan transitions out). After Round 94 closed 91 [PRIOR] incidents, _incidents re-opened 84 ([LIVE] burst at 04:42:07, R95). Round 95 removed failed from _resolve_run_failure_incidents, leaving 0 of 125 [PRIOR] live run-failure incidents auto-closable. Likewise 24 [PRIOR] schedule keeps failing and 1 [PRIOR] backup incidents have no resolver.
Unclaimable repair/retro stages (# SECTION F-EVIDENCE Round 80): Executive Office's charter (steward) slot is vacant (and Pioneer/Operations have 0 staff across all 7 stages). Because only steward can claim repair/retro, every Executive repair stage (including doctor incident repairs such as graph.unstaffed) is stuck forever until Chair hiring/reassignment.
Sticky probed=1 flag (# SECTION F-EVIDENCE Rounds 89–90): _sweep_dossiers(refresh_probed=True) revisits only attached-but-unproved (probed=0) rows. Once probe_from_own_runs writes probed=1 from any 2 historical succeeded runs, subsequent failures never clear it—proved by company-kb-regrade, which simultaneously has probed=1 (R90) and failure_streak=4 / stuck_schedules=1 ([LIVE], R89).
3. Clauses of the 5-clause goal that are NOT actually met — CONFIRMED
Where: # SECTION F-EVIDENCE (Rounds 77, 80, 89, 90, 91, 93, 96, 97); # SECTION B-STATE (window.py, lines 60–90, 189–196, 206–219); # SECTION C-SURFACE (cmd_queues, line 3781).
Clause 1 (Operationalizes itself up to Chair-only flip): Unmet. 0 in production of 178 [LIVE] (R96), awaiting Chair 259, gated 8, incidents 98 [LIVE], plus vacant steward blocking self-repair (R80).
Clause 2 (Dossiers + twice-run regression probe; claimed end-to-end in R97): Unmet.
Round 97 claims 35 of 35 qualifying automations are proved, yet Round 90 confirms 35 includes company-kb-regrade (currently stuck_schedules=1 at failure_streak=4, R89), and Round 90 explicitly admits probe_from_own_runs checks no output equality—contradicting Round 77's rule ("two show it works the same way twice").
143 of 178 (80% [LIVE], R97) remain probed=0, and R96's 53 newly adopted wakes waited behind dossier_per_tick=2 (125 attached [PRIOR] vs 178 after full sweep; live post-R96 attachment count absent [UNCONFIRMED]).
Clause 3 (Class-aware breaker replaces class-blind ladder): Unmet. Round 93 explicitly reports backed_off() still unions the flat min(10min * 2^(n-n0), 1 day) ladder with breaker.gated_task_ids(). Meanwhile company-kb-regrade sits at failure_streak=4 without being gated (stuck_schedules=1 [LIVE], R89 — PLAUSIBLE whether script breaker threshold > 4 or command_error bypassed gating).
Clause 5 (Zero silent failures / refusals explain themselves): Unmet.
Live estate has stuck schedules 1 ([LIVE], making silent failures >= 1 > 0 in window.brief()). Round 96 audited only unexplained_refusals ("on the dispatch path").
window.py (# SECTION B-STATE, _scalar, _rows, _row_dicts, _awaiting, lines 60–90, 229) swallows all Exceptions and returns 0 / [], silently converting DB/SQL failures into a green 0 reading.
Round 91 confirms workdir.missing is only a WARNING (opens no incident), so un-verifiable works reach nobody.
cmd_queues (# SECTION C-SURFACE, lines 3781–3783) confirms broker_requests are not persisted and 64 services across 32 units have no invocation counter; Round 93 confirms strict lint fails on 2 surface.vocab errors in adapters/telegram/{holon_telegram,render}.py (violating Law 5).
Clause 4 (Lifecycle applied to all operations, wakes, adopted units): Mostly met (178 rows: 62 operation, 79 wake, 37 adopted [LIVE], R96), though 0 have progressed past testing.
4. Surfaces telling a reader the wrong thing (the 4th+ surfaces) — CONFIRMED (code in pack) / PLAUSIBLE (named unquoted files)
Multiple surfaces in the pack still tell the reader the wrong thing:
window.read() & window.brief() (# SECTION B-STATE, holon/execution/window.py, lines 60–90, 206–219, 254–266) — CONFIRMED:
Mixes two unwindowed totals (awaiting_chair 259, gated 8, [LIVE]) with a 24h-windowed incidents (AND created_at >= ?, 98 [LIVE]) inside human interventions. With 155 open incidents reported at R95 ([PRIOR]), older open incidents (~57, derived from 155 [PRIOR] - 98 [LIVE], exact live delta [UNCONFIRMED]) vanish from human interventions after 24h while remaining unresolved.
Swallows SQL/DB exceptions as 0 (_scalar, _rows, _row_dicts). Also calls k.work.awaiting_approval(vocab.CHAIR) unguarded on line 206 while wrapping the duplicate call in _awaiting() on line 229, and omits incidents from human.samples.
cmd_queues (# SECTION C-SURFACE, holon/cli.py, lines 3741–3752, 3798) — CONFIRMED:
incidents_by_class is tautological: WHERE task_class = 'incident' ... GROUP BY COALESCE(task_class, '(none)') can only ever return [('incident', 98)] ([LIVE]), repeating the total rather than breaking incidents down.
_emp_approve mixes incompatible queries: Subtracts len(awaiting_approval(vocab.CHAIR)) (which JOINs parent work, R98) from an unjoined SELECT COUNT(*) FROM tasks WHERE stage = 'approve' AND status IN ('ready', 'claimed'). Any orphaned/excluded approve stage is misreported as "more with employees, who sign their own" (contrast cmd_status, which uses k.work.awaiting_approval(None)).
outcomes_by_department text slice: Truncates at outcomes[:12] (line 3798) directly beneath a note saying starved departments (low counts, 0 successes) are the signal—silently hiding low-volume starved departments.
cmd_lifecycle_list & cmd_lifecycle_show (# SECTION D-LIFECYCLE, holon/cli.py, lines 2354–2389) — CONFIRMED:
cmd_lifecycle_list prints proved <- PROVED, may be flipped for company-kb-regrade despite failure_streak = 4 (stuck_schedules = 1 [LIVE], R89/R90); its comment names lifecycle set instead of lifecycle promote (line 2387); and the decorator omits mutates=False.
cmd_lifecycle_show omits probed completely from text output.
cmd_status (# SECTION C-SURFACE, holon/cli.py, lines 715–756) — CONFIRMED:
Actor class is "any", yet prints the Chair's queue as "awaiting YOUR approval" and "needs your input".
Labels all approver != vocab.CHAIR rows as "awaiting CEO/HOD approval", even though the 2 [LIVE] employee approvals are G1 employees signing their own work (# SECTION A-ASK, R98), not CEO/HOD (and would include approver=None if any).
Omits open incidents (98/155) and breaker gates (8) from "what needs you".
cmd_digest (# SECTION C-SURFACE, holon/cli.py, lines 764–800) — CONFIRMED:
_tail states "`holon digest --all` shows what you have not seen"—backwards: --all (since=0) shows everything owed including already-seen rows (506, [PRIOR] at R97); default digest shows what has not been seen since notify_seq.
When rows is non-empty (e.g., 1 new notice), if not rows: does not run, hiding all 259 waiting decisions again; --json also still returns [] when no new rows exist.
doctor (workdir.missing, lifecycle.coverage) & Telegram renderer (adapters/telegram/{holon_telegram,render}.py) — CONFIRMED (behavior/lint in R91–R93) / PLAUSIBLE (exact source):
workdir.missing justifies being a WARNING on the claim "the run falls back to the run directory and still works" (R91), which R91 disproved for verify (58% failure). lifecycle.coverage emits a WARNING even when undeclared/orphaned are 0 (R92) and counts broken probed=1 rows as ready to flip.
adapters/telegram/{holon_telegram,render}.py has 2 surface.vocab lint errors (R93, Law 5 copy drift) and relies on cursor-gated digest_rows ([] once notified, R97).
Worries You Can Drop (Sound Premises Verified)
Do not weaken # SECTION E-GATES (breaker.py, lines 364–372): Refusing to auto-rearm when check_id is empty is sound; fix the upstream gate-openers/check-binders instead.
# SECTION A-ASK checked item 1: Queue is not self-feeding from authority promotions (0 "Widen authority:" rows [LIVE]).
# SECTION A-ASK checked item 3: company-kb-regrade's HOME failure (2026-11-22T07:42:36Z) predates commit 04378aa (12:56:34Z), with 0 command_error runs since [LIVE].
# SECTION A-ASK checked item 4 & # SECTION B-STATE SQLite logic: wake schedules legitimately have template_id IS NULL (0 missing templates [LIVE]), window.py handles 'template:' || NULL safely in NOT EXISTS, _cutoff avoids SQLite's %S.%f formatting bug, and awaiting_approval(vocab.CHAIR) alignment across status/digest/queues/window is solid.
Keep lifecycle promote (# SECTION D-LIFECYCLE) Chair-only: Objective 1's Chair gate is sound and must stay.

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Auditing The Holon Kernel State

78,736  tokens

 User 11:09 AM

# Reviewer brief — the Chair's decision surface

You have NO session history. The pack is the whole of what you know. Audit the SYSTEM, not my
prose: where a claim and the code disagree, the code is the evidence.

## The system

holon is a stdlib-only Python kernel for an "organization runtime": work nodes move through
stages (plan → approve → execute → verify → retro), employees hold roles and a numeric APPROVAL
AUTHORITY (grade), and a breaker stops subjects that keep failing. The goal this pack serves is:
"every automation operationalizes itself without regressions" — five clauses, and a success
condition of **zero human interventions with zero silent failures**, measured over an unattended
window.

The live estate currently reads: awaiting Chair 259, gated 8, incidents 98, stuck schedules 1, unexplained refusals 0. Every clause has been measured green this session (see F-EVIDENCE).

## What I want from you

**The remaining blocker is awaiting Chair 259** — 182 at grade 2 and 77 at grade 3, against
approval authority that only the Chair holds (employees hold grade 1 or none). Section A-ASK
records the four candidate decisions and what each would unblock. Do NOT re-derive that.

Instead, find what I have not:

1. **A surface that tells a reader the wrong thing.** This session fixed three already —
digest said "nothing needs you" while 259 decisions waited; queues said "254 waiting on the
Chair" when 252 were the Chair's and 2 belonged to employees; lifecycle.coverage appended
"declare them" advice to a line about proved dossiers when 0 were undeclared. Look for the
FOURTH, in status, incident, lifecycle list, the telegram dashboard renderer, doctor,
or any other surface the pack shows or names.
1. **A count, gate or state that can never change** — a flag written once and never revisited, a
detector whose condition cannot fire, a remedy no mechanism performs. E-GATES is the sharpest
place to look: 8 gates are open and NONE has a check_id, so only the Chair's release()
clears them. Is that right, or is a gate with no bound check a gate that can never legitimately
close?
1. **A decision that is presented as the Chair's but is actually derivable** — i.e. the kernel
could compute the answer and the queue exists only because nothing asks. Say plainly if you
think autonomy.mode = delegated is wrong, and why.
1. **Anything in the five clauses that the pack shows is NOT actually met**, with the line that
proves it.

## How to answer

- Cite the SECTION and the line or symbol you mean (# C-SURFACE, cmd_queues). A finding
without a location is not a finding.
- Label each: **CONFIRMED** (the pack shows it) or **PLAUSIBLE** (needs the tree to check).
- Rank by what it costs the success condition, worst first.
- If a section's premise is sound and I am wrong to worry, say that too — a round that only
confirms is still worth the read, and I would rather know which of my worries to drop.
- Do not propose a mechanism the pack's own LAW section forbids, and do not re-open a decision
the pack records as already taken.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-23-chair-decision-surface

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

# FILE: docs/design/2026-11-21-automation-rearchitecture.md (lines 3687,3750)

## 5bi. Round 99: the Chair's queue, the exact decision, and why it is the Chair's

The remaining term of the success condition is awaiting Chair 259. This round measured it precisely
and established that nothing under the kernel's own authority can reduce it.

### The queue, measured

Code

```
grade 1  approver emp:…  1     (employees DO sign their own G1 work)
grade 1  approver emp:…  1
grade 2  approver chair  182
grade 3  approver chair  77
```

So all 259 are grades no employee can reach. 9 active employees hold authority 1; 20 hold -1 (none).

### Why the work is G2 (round 91's chain, re-confirmed)

task class 'X' has fewer than 3 verified successes (novel work): floor G2. verified_in_class needs
three works with an execute output at verified=1; only

**NOTE: the markdown read above is TRUNCATED** (it returned 4967 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.