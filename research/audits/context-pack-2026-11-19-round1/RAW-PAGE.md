# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Verdict
Not in evidence at the kernel level; not correctly built at the department level documented in the pack.
Two structural issues block a clearance:
The pack does not contain the kernel architecture described in the prompt. context-pack-2026-11-19-round1 contains five Markdown summaries for one department (career-pipeline) and zero source-code files, SQL schemas, kernel telemetry outputs, or lenses (# SECTION A-STATE through # SECTION E-ANALYSIS). Questions 1–2 and the kernel portions of Questions 3–5 cannot be settled from these artefacts.
Even within the career-pipeline artefacts provided, the pack's own claims fail audit. Arithmetic across EVIDENCE.md does not reconcile (13 ledger rows missing from status totals; 98 blocker entries across 97 matched / 84 non-ready items), live submission counts (141 submitted) conflict with "no live submit has ever run", the single-writer invariant is broken by kb.py lacking its own lock, smoke suites report 82/82 and 30/30 while three subsystems are actively failing, and the pack omits evidence-class tags ([LIVE], [CERT], [IN-SAMPLE], [PRIOR], [UNCONFIRMED]) required by READING CONTRACT (making all pack figures [UNCONFIRMED] transcriptions without attached raw command output).
Architecture Audit: Questions 1–5 and the Eight Lenses (Pack-Only)
Two drives (Agape vs. Eros) separable in code: Not in evidence. Neither the Python kernel, nor the fifteen feedback loops, nor any Agape (audit, quarantine, expire, prune, repair) or Eros (vary, assay, graft, promote, rollback) code appears in the pack. (In the career-pipeline summary that is present, # SECTION E-ANALYSIS (ANALYSIS.md lines 20–30) shows mixed read/write boundaries: kb/items/*.md is mutated by both acquisition/variant writers and cleanup/liveness writers, and applications.jsonl is read by both invariant repair and opportunity-recon/core/apply.py.)
Arbiter is the only place the plasticity trade is made: Not in evidence. Neither the arbiter, nor the withdrawn plasticity cap, nor the four measurements (repair load, integrity debt, exploration rate, exploration debt) appears anywhere in the pack. (Locally in career-pipeline, rate/safety limits are hardcoded outside any arbiter: mass_apply.py limit=20, outbound_gate.py --assert-closed, lint_resumes.py 97% density cap, and wall-clock systemd timers in STATE.md lines 25–30, 89–96 and ASK.md lines 8–26.)
Measurements honest about their gaps (null with reason vs. proxies): Kernel null-reporting telemetry is not in evidence. For career-pipeline measurements in the pack, no — gaps are hidden rather than reported as null: daily_apply_digest.py prints reply counts from an inbox-scanner that has never succeeded on this host (ANALYSIS.md lines 89–91; ASK.md lines 32–34); application_log.py report omits 13 of 1,103 rows and mixes 141 submitted legacy/hand-entered rows with gated runs despite 0 approved live submits (EVIDENCE.md E4–E6, lines 23–29); holon smoke (82 ok) and holon.toml (30/30) report green while inbox-scanner, lint_resumes.py (9/11 failing), and opportunity-recon/tests/test_apply_stage.py (11 failing) are broken (EVIDENCE.md E7–E8; ASK.md lines 8–9, 32–38); ~96–97% baseline résumé density (ASK.md line 13) has no owner command (assumption/unanchored); and E1–E14 omit evidence classes.
Every autonomous act has an executed reversal (and the two breakages): Kernel reversals and the two cited breakages are not in evidence. For the autonomous acts documented in career-pipeline, no: live bos_apply.py submits have never executed (ASK.md lines 23–25; EVIDENCE.md line 23); resume-figures.timer mutates .md sources and renders PDFs before lint_resumes.py fails 9/11, leaving unshippable PDFs on disk with no rollback (STATE.md lines 74–82, 93; ASK.md lines 8–9); daily_apply_digest.py leaves sending … stranded on mid-send crash (STATE.md lines 60–63); and kb.py / holon-liveness overwrite whole .md files and lifecycle status (367 items to stale) with no documented reversal (STATE.md lines 11–19; ANALYSIS.md lines 77–81).
One operator can run it unattended: Kernel unattended operation is not in evidence; career-pipeline unattended operation is falsified by the pack. Live sends require manual --approval --reason per action (LAW.md lines 12–14; ASK.md line 23), 13 queued rows require manual_linkedin_session and 34 ledger rows sit in needs-human (EVIDENCE.md E3, E5), inbox-scanner fails twice daily awaiting manual Gmail OAuth setup (ASK.md lines 32–34), resume-figures fails weekly awaiting manual prose edits or policy change (ASK.md lines 8–18), and bylaws/units/*.toml changes require manual holon bylaws sync (STATE.md lines 105–109).
The eight lenses in the pack's final section: Not in evidence / absent from pack. The pack's final section is # SECTION E-ANALYSIS (ANALYSIS.md lines 1–92), which contains Sections A–E (dependency chain, one-writer table, four non-enforced controls, load-bearing controls, five structural observations) and defines zero lenses (as anticipated by READING CONTRACT: "Lens families, where the pack carries them..."). None of the eight lenses can be run against this pack.
Findings (from context-pack-2026-11-19-round1)
Note: Because EVIDENCE.md omits [LIVE]/[CERT]/[IN-SAMPLE]/[PRIOR]/[UNCONFIRMED] tags and raw outputs, all cited pack figures carry class [UNCONFIRMED].
Finding 1 — Unguarded kb.py writes and multi-writer convention violate one-writer invariant
File & behaviour: departments/career-pipeline/kb/kb.py rewrites whole kb/items/*.md files with no lock of its own while five other scripts (resume_variant.py, classify_outcomes.py, liveness.py, adaptive_recover.py, holon-feed-bridge) also mutate kb/items/*.md under a voluntary flock on ~/.local/state/holon-kb.lock (# FILE: research/audits/context-pack-2026-11-19-round1/STATE.md (lines 8,19) and (line 94); # FILE: research/audits/context-pack-2026-11-19-round1/ANALYSIS.md (lines 22,30)).
Wrong-result case: Running kb.py concurrently with holon-liveness (06:32), holon-feed-bridge (06:45), or resume-variant (Mon 06:20) bypasses holon-kb.lock because kb.py holds no lock, silently overwriting concurrent status/variant updates and violating LAW §6 (L3: one writer per database); additionally, ANALYSIS.md §B contradicts itself by listing kb.py + 4 guarded writers (5 total) in the table vs. "five other scripts" (6 total) in the next paragraph.
Smallest fix: Acquire ~/.local/state/holon-kb.lock (plus atomic write-temp + os.replace) inside kb.py itself and restrict the other five scripts to calling kb.py's write API rather than editing .md files directly.
Finding 2 — application_log.py report drops 13 rows and conflates unapproved history with live attempts
File & behaviour: capabilities/outreach-ops/application_log.py (reading departments/career-pipeline/data/applications.jsonl) reports four status counts as covering all 1,103 rows and exposes 141 submitted (137 with confirmation) without distinguishing schema version or provenance (# SECTION D-EVIDENCE E4–E6, lines 23–29; # FILE: research/audits/context-pack-2026-11-19-round1/STATE.md (lines 45,53)).
Wrong-result case: The reported counts in E5 sum to
704
+
211
+
141
+
34
=
1,090
704+211+141+34=1,090
, leaving
1,103
−
1,090
=
13
1,103−1,090=13
rows (1.18%) completely unaccounted for under population "the 1,103 rows"; simultaneously, report displays 141 submitted (137 with confirmation) even though ASK.md (lines 23–25) and EVIDENCE.md (line 23) state 0 approvals and 0 live submits have ever run, mixing 164 pre-schema-1 rows (14.9%, lacking at) and hand-entered history with live executor attempts.
Smallest fix: Add an explicit other/unknown bucket in application_log.py report so totals always reconcile to 1,103, and group/filter counts by schema and source (live vs. legacy/imported).
Finding 3 — mass_apply.build_queue blocker counts contradict ready/matched totals and limit=20 hides ready work
File & behaviour: capabilities/outreach-ops/mass_apply.py (build_queue) reports blockers_seen across "the 97 matched rows" and sorts high-scoring blocked items ahead of ready items under default limit=20 (# FILE: research/audits/context-pack-2026-11-19-round1/STATE.md (lines 21,29); # SECTION D-EVIDENCE E2, E3; # FILE: research/audits/context-pack-2026-11-19-round1/ANALYSIS.md (line 82)).
Wrong-result case: With 97 matched rows and 13 ready (E2), at most
97
−
13
=
84
97−13=84
rows are non-ready, yet E3 lists 83 + 13 + 2 = 98 blockers (exceeding both 97 matched rows and 84 non-ready rows by at least 14 overlaps, or implying ready overlaps with manual_linkedin_session); further, calling build_queue() with default limit=20 surfaces only 2 of 13 ready items (
2
/
13
=
15.4
%
2/13=15.4%
), hiding 11 actionable items behind blocked rows.
Smallest fix: Emit mutually exclusive row counts (ready + primary-blocker counts summing to 97) separately from multi-label tag totals, and filter to unblocked/ready items before applying limit=20 (or default limit=0).
Finding 4 — daily_apply_digest.py strands sending … on crash and displays unmeasured reply counts
File & behaviour: scripts/daily_apply_digest.py writes a sending … marker before calling gog (leaving it in place if the process crashes mid-send) and embeds reply counts sourced from inbox-scanner (# FILE: research/audits/context-pack-2026-11-19-round1/STATE.md (lines 57,66); # FILE: research/audits/context-pack-2026-11-19-round1/ASK.md (lines 32,34); # FILE: research/audits/context-pack-2026-11-19-round1/ANALYSIS.md (lines 89,91)).
Wrong-result case: A crash or SIGKILL during gog send leaves sending … on disk so subsequent runs abort with "was in flight (may not have sent)", permanently dropping that day's digest (or all future digests if the marker is not date-keyed); meanwhile every daily digest renders stale/zero reply counts instead of reporting null despite inbox-scanner failing twice daily with Token file not found.
Smallest fix: Key the sent-marker by YYYY-MM-DD (recording PID/timestamp for bounded reconciliation) and render reply_counts: null (inbox-scanner failed: missing OAuth token) whenever inbox-scanner has no current success marker.
Finding 5 — resume-variant and resume-figures timers execute out of order and overwrite PDFs before failing lint_resumes.py
File & behaviour: resume-variant runs Monday at 06:20 before resume-figures (measure.py → sync_engine_figures.py → render → lint_resumes.py) runs at 06:40, and sync_engine_figures.py skips lines containing at the kernel or at HEAD (# FILE: research/audits/context-pack-2026-11-19-round1/STATE.md (lines 72,82) and (lines 89,96); # FILE: research/audits/context-pack-2026-11-19-round1/ASK.md (lines 8,18); # SECTION D-EVIDENCE E12, E13).
Wrong-result case: Weekly variants at 06:20 read week-old figures 20 minutes before 06:40 updates them; then sync and render overwrite .md and PDF files in place before lint_resumes.py fails 9 of 11 PDFs at 97.5–99.5% density (> 97%), leaving failed unshippable PDFs on disk with no rollback (while at HEAD/at the kernel lines skip sync).
Smallest fix: Schedule resume-variant after resume-figures (07:00), stage synced .md/rendered PDFs in a temporary directory, and promote them only when lint_resumes.py passes all 12 checks.
Finding 6 — bos_apply.py / bos sticky page.pin is global and unvalidated after act/upload
File & behaviour: scripts/bos_apply.py via ~/.local/bin/bos persists a single global browser tab pin at ~/.local/share/bos/page.pin and clears it only on an error response, while bos-remote.py's stale-page recovery excludes act and upload (# FILE: research/audits/context-pack-2026-11-19-round1/STATE.md (lines 31,41)).
Wrong-result case: If an apply exits in dry-run or needs-human, is killed before returning an error response, runs concurrently with a second process, or executes an act/upload on a navigated/stale page without an explicit error, the next bos_apply.py invocation reuses the prior posting's pinned browser tab.
Smallest fix: Scope page.pin to the posting/process ID (or clear it in a finally: block on bos_apply.py exit) and assert expected tab ID/URL before act and upload.
Finding 7 — Smoke suites (E7, E8) contradict execution user and report green while pipeline components are broken
File & behaviour: holon.toml ([smoke.dept.career-pipeline].checks) is documented as running as ishanp while bylaws/units/*.toml [[services]].health runs as the agent user (# FILE: research/audits/context-pack-2026-11-19-round1/STATE.md (lines 100,104); # FILE: research/audits/context-pack-2026-11-19-round1/ANALYSIS.md (lines 85,88)), yet E8 claims 30 / 30 with basis run as the agent user (# SECTION D-EVIDENCE E7, E8).
Wrong-result case: Either E8's basis misstates the executing user (ishanp vs. agent user) or the 30 checks skip /home/ishanp-dependent paths that fail in the kernel; simultaneously, E7 (82 ok / 0 warn / 0 fail) and E8 (30 / 30) report 0 failures while inbox-scanner fails twice daily (ASK.md line 32), 9/11 résumés fail lint_resumes.py (E12), and pool member departments/opportunity-recon/tests/test_apply_stage.py has 11 failing decision-boundary assertions ('fallback' != 'refused', ASK.md lines 35–38).
Smallest fix: Run both smoke paths as the agent user after removing /home/ishanp dependencies (LAW §10), and wire inbox-scanner health, lint_resumes.py, and opportunity-recon's test_apply_stage.py into holon smoke --dept career-pipeline.
Finding 8 — kb/items/*.md conflates verification age (stale) with job lifecycle status
File & behaviour: liveness.py / holon-liveness writes stale into the same status field used for lifecycle state (new, applied, closed-lost), while application_status mixes gate rejections and employer decisions (# FILE: research/audits/context-pack-2026-11-19-round1/STATE.md (line 12); # FILE: research/audits/context-pack-2026-11-19-round1/ANALYSIS.md (lines 77,81)).
Wrong-result case: Marking 367 of 574 items (63.9%) as status: stale erases whether those postings were new, applied, or email-fallback, corrupting both pipeline state reporting and OPEN_STATUSES queue selection (E2).
Smallest fix: Move liveness freshness to an orthogonal liveness_status / verified_at field in vocab.py via a new migration (LAW §7 / L5–L6), preserving lifecycle status.
Finding 9 — bylaws/units/*.toml silently diverges from unit_services in execution/runtime/work.db
File & behaviour: The running kernel reads service health probes from unit_services in execution/runtime/work.db, whose sole writer is manual holon bylaws sync (# FILE: research/audits/context-pack-2026-11-19-round1/STATE.md (lines 105,109); # FILE: research/audits/context-pack-2026-11-19-round1/ANALYSIS.md (lines 49,51)).
Wrong-result case: Editing bylaws/units/*.toml leaves the running kernel executing stale probe definitions from work.db until a human remembers to run holon bylaws sync, which already caused three probes to warn across two rounds.
Smallest fix: Check bylaws/units/*.toml content hashes against unit_services on holon tick / holon smoke and either auto-sync or fail loudly on drift.
Standard Mechanism Omitted (Outside-Source Question)
For the unseen kernel loops: Not in evidence (kernel implementation is absent from the pack).
For the architecture documented in the pack: It omits level-triggered declarative reconciliation — a continuous observe actual state -> diff against declared spec -> apply idempotent convergence -> persist observed status loop, as used in Kubernetes controllers (https://kubernetes.io/docs/concepts/architecture/controller/, read 2026-11-19)[1][2][3]. Instead, configuration/state propagation relies on manual or edge-triggered steps: bylaws/units/*.toml never reconciles into work.db's unit_services table without manual holon bylaws sync (STATE.md lines 105–109), daily_apply_digest.py leaves a stuck sending … marker after an interrupted run (STATE.md lines 60–63), and resume-figures.timer mutates outputs prior to gating without reconciling back to a valid state (ANALYSIS.md lines 72–76).
Checked and Found Sound (Qualified by Prose-Only Pack)
outbound_gate.py --assert-closed refusal path (ANALYSIS.md lines 57–60; ASK.md lines 23–25): Consistent across sections — 0 live submits have been approved on this host, and a real gate refusal was verified to route bos_apply.py to needs-human (source code not in pack).
mass_apply.build_queue(items=...) pure-function deduplication (STATE.md lines 22–23, 64–65): Passing items= removes the digest's former monkeypatch so daily_apply_digest.py and mass_apply share one queue calculation.
Superset ledger row schema (STATE.md lines 42–43; ANALYSIS.md lines 61–63): Emitting both schema-1 and legacy fields (url, timestamp) preserves compatibility with reconcile.py and repair_state_invariants.py in a single append.
kb/items/*.md named-status subtotal arithmetic (STATE.md lines 11–14): Named counts sum to
367
+
67
+
51
+
27
+
15
+
13
=
540
367+67+51+27+15+13=540
, leaving
574
−
540
=
34
574−540=34
items across the remaining
14
−
6
=
8
14−6=8
statuses (
≤
72
≤72
for single digits), which is arithmetically consistent.
Canonical ledger consolidation (STATE.md lines 52–54; EVIDENCE.md E14): Archiving 5 older log files (1,839 rows) into backups/pre-canonical-log-20261119/ leaves a single live ledger path (applications.jsonl).
Could Not Be Determined from the Pack (Specific Missing Artefacts)
Kernel & drive implementation: Python kernel source, SQLite work.db schema (beyond unit_services), the 15 feedback loops, Agape/Eros mechanism boundaries, the arbiter, the four balance measurements, the withdrawn plasticity cap, and the two historical reversal breakages.
Telemetry null-reporting code and schema: Any measurement schemas/outputs emitting null with a reason.
The eight lenses: Absent from # SECTION E-ANALYSIS and the entire pack.
Department source code & tests: Code for kb.py, mass_apply.py, bos_apply.py, bos shim, application_log.py, daily_apply_digest.py, outbound_gate.py, grounding.py, lint_proposal.py, measure.py, sync_engine_figures.py, lint_resumes.py, vocab.py (OPEN_STATUSES definition and exact status list), opportunity-recon/tests/test_apply_stage.py, and the 4 guard files in E9.
Raw command outputs, evidence-class tags, and provenance data: Verbatim outputs and [LIVE]/[CERT]/[IN-SAMPLE]/[PRIOR]/[UNCONFIRMED] tags for E1–E14; pre-2026-11-19 density baseline behind ~96–97% (ASK.md line 13); which 13 rows in applications.jsonl are missing from E5; how 1,839 archived ledger rows mapped to 1,103 canonical rows (E14); and whether daily_apply_digest.py's sending … marker is date-scoped or global.
Sources
help
kubernetes.io
kbytechnologies.com
kubebuilder.io
Google Search Suggestions
Display of Search Suggestions is required when using Grounding with Google Search. Learn more
"kubernetes.io/docs/concepts/architecture/controller/" reconciliation

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Auditing Agentic Operating System Architecture

43,942  tokens

 User 5:31 AM

# Reviewer prompt — round 1, 2026-11-19

You are auditing a system you have never seen. Everything you know about it is in the attached pack.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** The pack was written by the
people who built the system. Where it says something works, your job is to decide whether the
artefacts in the pack actually show that. Where the artefacts do not settle a question, the correct
answer is **"not in evidence"** — that phrase is a valid and useful answer to every question below,
and a review that never uses it has not audited anything.

## What the subject is

An "agentic operating system": a Python kernel that keeps a work graph in SQLite, wakes agent
processes when a stage of work is ready, and runs fifteen feedback loops on a two-minute heartbeat.
Its distinguishing claim is that it has **two drives in tension** — one that preserves integrity
(audit, quarantine, expire, prune, repair) and one that explores (vary, assay, graft, promote,
rollback) — and that an arbiter over four measurements keeps them balanced without a hard cap on
either.

## The question

**Is this architecture correctly built — not merely fully built?**

The specification's seven items are all implemented. An audit has already found ten defects in the
result and closed nine. So "is anything missing" is settled, and "does the code work" is settled by
the suites. What is open is whether the shape is right: whether the mechanisms the design names
actually compose into two drives, or whether they are seven correct parts that do not add up to the
whole.

Take "correctly built" to mean, and attack each of these:

1. **The two drives are separable in code, not only in prose.** Can you tell Agape from Eros by what
a mechanism reads and writes, without using the documents' own labels?
1. **The arbiter is the only place the trade is made.** The design withdraws a hard plasticity cap
and replaces it with an arbiter over repair load, integrity debt, exploration rate and exploration
debt. If any other component makes that trade implicitly, the arbiter is decorative.
1. **The measurements are honest about their gaps.** Several report null with a reason. Is the set
of nulls the right set — is anything presented as measured actually a proxy?
1. **Every autonomous act has a reversal that has been executed, not merely described.** This
property broke twice.
1. **One operator can run it unattended.** The design's own constraint: the operator sets it up, and
it then runs itself.

## The lenses

Work through the eight lenses in the pack's final section. Each must produce either one finding
naming a file and a behaviour, with the case that produces the wrong result, or an explicit "nothing
here". A lens that produces an opinion about the design's quality rather than a finding or a
clearance has failed — say so and move on.

## Figures

Every figure you rely on must come from the pack's EVIDENCE section, which names the script that
produces it. If you compute something yourself, show the arithmetic. If a figure's population, basis
or selection constraint is not stated in the pack, say that — a number without its basis is not
admissible.

## Which questions are pack-only, and which may use outside sources

**Pack-only** (settled by the artefacts; answer "not in evidence" if they are not): questions 1–5
above, every lens, and anything about whether the code has the shape claimed.

**Open to outside sources**: exactly one question — does this architecture omit a mechanism that is
standard in comparable self-healing or self-evolving systems? If you answer it from a search, give
the URL and the date you read it. A web-sourced finding without a URL is not admissible. Do not let
the licence to search widen the round into a general comparison.

## What to avoid

- Do not restate the design records. They are in the pack and you would be adding nothing.
- Do not propose a rewrite. Name the smallest change that would fix a defect you find.
- Do not be agreeable. A round that produces no finding and rejects nothing was wasted, and the pack
says so about itself.

## Output shape

For each finding: one sentence naming the file and the behaviour, then the concrete case where it
produces a wrong result, then the smallest fix. Then a short list of what you checked and found
sound. Then, separately, anything you could not determine from the pack — and be specific about what
was missing.

If you conclude the architecture is correctly built, say so plainly and name the checks that justify
the claim. A clearance is a finding too.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-19-round1

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted h

**NOTE: the markdown read above is TRUNCATED** (it returned 4974 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.