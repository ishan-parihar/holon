# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Pack & Evidence Audit (Before Accepting Any Premises)
Row 2 (A2) in # SECTION B-STATE is NOT an L4 cross-seam test — contradicting # SECTION F-ANALYSIS F4.
# SECTION F-ANALYSIS F4 defines a cross-seam test as running the far side's real artifact (isolation runner, broker, runtime files) and claims "it is the distinction the plan's second row rests on." Yet in # SECTION B-STATE §3, row 2 (A2) only widens static tests/test_core.py::NoDeadVocabulary scanning to adapters/ and install.py — work §2 already marks functionally closed by pack_surface (H30). # SECTION F-ANALYSIS F5 confirms the plan schedules "the vocabulary guard's reach" and schedules nothing for the two no [LIVE] runtime seams in # SECTION E-EVIDENCE E5 (kernel → isolation runner, kernel → broker), non-DeepSeek adapters, or hand-declared holon/mcp.py schemas (# SECTION F-ANALYSIS F4).
# SECTION E-EVIDENCE E3 has an accounting gap of 27 warnings and conflicts with # SECTION A-DELTA D6.
E3 ([LIVE]) reports 1 error (ad.bound on docs/decisions/AD-006) and 132 warnings on a pristine archive (git archive HEAD), then lists record.status 77 + scrub.home 10 + genome.* 11 + record.topic 7 = 105 warnings (27 warnings unaccounted for). E3 also reports 199 warnings on the working tree — a 67-warning delta over pristine (199 - 132), which contradicts # SECTION A-DELTA D6's claim that the nine untracked operator records carry 105 record.status / 69 scrub.home warnings (174 > 67), as well as # SECTION B-STATE §4 B6's unclassed 223 warnings.
# SECTION E-EVIDENCE E6 mislabels its 4 open rows.
E6 lists 4 rows as "genuinely open and agent-executable after reconciliation" ([LIVE], citing # SECTION B-STATE §13). Re-auditing # SECTION B-STATE §2–§3 and §6 shows that of the 12 [LIVE] TODO.md rows open before this round, 8 ([LIVE]) are closed/half-closed, leaving 4 TODO.md rows (H11, H22, H20, H27) — of which 2 are Class C (outside this repo) and 2 are Chair-gated (# SECTION B-STATE §6 explicitly states "the register's 4 real open rows are all Chair-gated"), so zero remaining TODO.md rows are agent-executable engineering. Meanwhile, Class A (A1–A4) consists of 4 newly formulated rows, one of which (A3) is "a request for a decision about cadence", not code engineering, and the 3 blocked rows (H2, H3, H6) sit outside the 4 + 12 + 3 = 19 table in # SECTION B-STATE §1.
Law enforcement across AGENTS.md is [UNCONFIRMED].
# SECTION D-LAW claims all 10 ([CERT], # SECTION E-EVIDENCE E2) laws are "enforced by holon lint, holon doctor and the tests", yet # SECTION E-EVIDENCE E2 and E7 mark how many have a running mechanism as [UNCONFIRMED]. By the pack alone, Law 9 ("tests first") fails G-LENSES L1 (nothing enforces test-before-code order, and isolation.py/drivers.py shipped without L4 seam tests in E5), and Law 5 (contract.py single source for result shapes) is bypassed at holon/mcp.py, whose tool schemas are hand-declared (# SECTION F-ANALYSIS F4).
Unclassed figures kept separate from [LIVE] evidence.
32 units (31 of 32 unmeasured in E7 [UNCONFIRMED]), 64 services, 15 loops, 5 single points of serialisation (# SECTION F-ANALYSIS F2), 11 departments (# SECTION F-ANALYSIS F0), 2 module-scope upward edges (# SECTION F-ANALYSIS F1), and 180/180 actor-class commands (# SECTION B-STATE §9) have no [LIVE]/[CERT] class in # SECTION E-EVIDENCE and are treated below as unclassed pack claims / assumptions where referenced.
Answers to the Four Questions (in Priority Order)
1. Which row in # SECTION B-STATE is mis-ranked, and on what evidence?
Both top slots in # SECTION B-STATE §3 (A1 at #1, A2 at #2) and two Class B dependencies in §6 (B7 before B6, plus omitting B5/B8 from §6) are mis-ranked:
A1 (reconcile TODO.md) at #1 and A2 (NoDeadVocabulary over adapters/) at #2 are bookkeeping and duplicate polish blocking real critical-path engineering. # SECTION B-STATE §2 has already reconciled TODO.md in prose (8 closed [LIVE], 2 Class C, 2 Chair-gated). Yet §6 makes A1 a root node (A1 --> A2, A1 --> A4) and demands quiescing concurrent writers ("do this in one pass on a quiet tree") to update markdown checkboxes. Meanwhile, A2 duplicates pack_surface on an already-closed row (H30, # SECTION B-STATE §2) before anyone has even run A2's own 5-minute falsifier test (§7 #2). By sitting at #1 and #2 (and being mistaken by # SECTION F-ANALYSIS F4 for cross-seam testing), A1 and A2 crowd out the unscheduled L4 real-artifact tests (# SECTION E-EVIDENCE E5) and delay confronting the permanently red holon lint --strict gate (1 error on AD-006, [LIVE] E3).
Inside Class B, # SECTION B-STATE §6 puts B7 (AD-007) before B6 (--strict contract), and omits B5 (DB migration on open) and B8 (--supervisor shell=True) entirely. Section 4 B6 itself notes that AD-006 "has no ruling to sit under" and holon lint --strict has 132 pristine / 199 working-tree warnings ([LIVE] E3). Clearing 1 error (B7) without settling warning semantics (B6 + B3) leaves --strict ambiguous or still failing on warnings. Worse, leaving B5 (any writable key triggers schema migrations on DB open) and B8 (shell=True in --supervisor) out of §6 allows B10–B12 (holon onboard) or A3 (dream run) to widen an outage and command-execution blast radius.
2. Is "make L4 real" the highest-value engineering change — or do serialisation, merge/split/delete, or prose drift dominate?
Yes — making L4 real (kernel → isolation runner, kernel → broker, remaining adapters/*, plus generating holon/mcp.py schemas from core/contract.py) is the highest-leverage engineering change, provided holon lint --strict (B6+B7) is made readable. Compare the four contenders on pack evidence:
Why L4 real-artifact testing dominates: holon/execution/ is 21 modules and 14,366 lines ([LIVE] E1) — 55.1% of the 26,070 lines across the four authored kernel layers (core/ 1,447 + execution/ 14,366 + capabilities/ 3,193 + integrity/ 7,064, [LIVE] E1) — guarded by 103 test files / 37,912 lines ([LIVE] E1). Yet # SECTION E-EVIDENCE E5 proves kernel → isolation runner = no [LIVE], kernel → broker = no [LIVE], and adapter ↔ kernel = partial (16 tests for DeepSeek only), while holon/mcp.py hand-declares schemas outside contract.py (# SECTION F-ANALYSIS F4). Every agent run crosses the isolation runner and broker (# SECTION F-ANALYSIS F2, F4); stubbed confidence invalidates downstream verification of --supervisor (B8), holon onboard (B10–B12), and any future execution/ work.
Why the five single-writer / serialisation points (# SECTION F-ANALYSIS F2) do NOT dominate right now: The sequential hash chain (Work._set + Work.replan, Law 4) and single Chair/UID/broker/heartbeat locks are verified deliberate design (# SECTION A-DELTA D1), and queue depth behind all five is [UNCONFIRMED] (# SECTION E-EVIDENCE E7). Rewriting tamper-evidence serialisation with zero measured contention risks destroying an invariant before proving a queue exists (G-LENSES L3).
Why absent unit merge/split/delete (G-LENSES L7) does NOT dominate right now: Per-unit invocation and outcome counts for 31 of 32 units are [UNCONFIRMED] (# SECTION E-EVIDENCE E7), and import DAG/SCCs / co-change coupling (# SECTION B-STATE §9) has not been measured yet. Building merge/split/delete before instrumenting unit usage and proving runtime seams works inverts baseline-then-refactor.
Why prose drift (A1, A4, BYLAWS text) splits in two: Passive TODO.md staleness (A1) did not stop 8 rows from getting built (# SECTION B-STATE §2); it is low-leverage paperwork. Only gate-breaking or dual-source drift (AD-006 breaking --strict, holon/mcp.py violating Law 5, B6 warning policy) competes with L4 — and clearing B6/B7 is a short Chair decision, not a multi-module engineering lever.
3. Where is the actual critical path (order that makes later changes cheaper)?
Unblock the gate (B6 + B3 ruling alongside B7 AD-007 ratification) — makes CI enforcement truthful for every subsequent commit (L4 tests, B8, B10–B12, W5.6, A1, A2).
Make L4 seams real + unify holon/mcp.py schema generation (E5, F4) — agent-executable today without waiting on the Chair; makes B8 (--supervisor), B10–B12 (holon onboard), H19 manifest/MCP alignment, and future execution/ or variation.py work (35 functions [LIVE], E4) dramatically cheaper and safer.
Close B5 (explicit DB migration) + B8 (--supervisor shell=True) + B9 (holon.toml ownership) — prevents holon onboard (B10–B12) or service restarts from spreading startup schema outages and shell-injection exposure.
Instrument the [UNCONFIRMED] E7 baselines (5 serialisation queue depths, 32-unit invocations/outcomes, 10-law active-enforcement map, import DAG/SCC, plus A2's pack_surface falsifier) — grounds B1/B2 (balance.py arbiter), B4 (heartbeat census), A3 (dream cadence), unit merge/split/delete (L7), and whether F2 serialisation needs redesign.
Only then build B10–B12 (holon onboard), conditional B4/B1/B2 (never arming evolution_intake_every_min = 0 [CERT] E4), and asynchronously close A1–A4 bookkeeping.
4. What can neither the plan nor the previous round see?
The previous round missed the Agape/Eros asymmetry (# SECTION A-DELTA D5) and trusted two falsified [LIVE] counts (# SECTION A-DELTA D2). Even a year after executing 100% of # SECTION B-STATE §13 (A1–A4, B1–B12, including D1/D2/D4 and W2.1–W2.3), the upgrade plan itself will STILL fail to see or measure:
Live contention, Chair bottlenecking, and drive throughput under the 5 serialisation chokepoints (# SECTION F-ANALYSIS F2, # SECTION E-EVIDENCE E7): Roughly two-thirds of the plan itself (12 Class B + A3 cadence + 3 blocked rows) queues behind one Chair, and at runtime all replans and doctor incidents queue behind one Chair key, one UID, one broker, one heartbeat, and one sequential SQLite hash chain (# SECTION F-ANALYSIS F2). Neither D4 (static class census) nor D1/D2 (balance.py reading()/brief(), which compute static state ratios) measures queue depth, lock wait latency, approval backlog, 31/32 unit utilization, or Agape-vs-Eros runtime throughput ([UNCONFIRMED], E7). At 10× load (G-LENSES L3), the kernel can silently starve behind the Chair key or Work._set lock with zero warning telemetry.
Semantic / behavioral divergence behind passing checks (# SECTION F-ANALYSIS F4, # SECTION E-EVIDENCE E5, E2/E7): Because # SECTION B-STATE scheduled A2 (NoDeadVocabulary over adapters/) and A4 (ref.guard + test-passes check) instead of L4 real-artifact tests or bidirectional law audits: (a) isolation runner, broker, non-DeepSeek adapters, and holon/mcp.py schemas remain unproven/unpaired; (b) bind.* and ref.guard remain one-directional (# SECTION A-DELTA D1, F4), blind to silent new mechanisms added in holon/execution/ (which already grew from 13 documented to 21 [LIVE] files before the prior audit caught it) and blind to changed meanings in BYLAWS.md config keys (F4); and (c) whether all 10 laws ([CERT] E2) actually have running enforcement checks remains [UNCONFIRMED] (E7).
Unit merge/split/delete (G-LENSES L7): Though # SECTION B-STATE §9 notes the prior round's signal "belongs beside A2 in this plan", no row for it exists anywhere in §3, §4, or §6 — leaving unit sprawl unaddressed a year out.
Ranked Upgrade Sequence (Longest Lever First)
(Note on Eros: [cadence] evolution_intake_every_min is 0 by design ([CERT], # SECTION E-EVIDENCE E4), and D1/D2 routing is undecided. Nothing below recommends arming the evolution intake.)
1. Make L4 cross-seam tests real and eliminate hand-declared holon/mcp.py schemas (E5, F4)
Change: Add real-artifact integration tests that run isolation.py through the actual isolation runner and actual broker process plus conformance suites for every adapter under adapters/, and generate holon/mcp.py tool schemas directly from holon/core/contract.py.
What it unblocks / makes cheaper: Converts the two no [LIVE] runtime seams and partial adapter seam (# SECTION E-EVIDENCE E5) plus holon/mcp.py dual-source drift (# SECTION F-ANALYSIS F4) from stubbed assumptions into [LIVE] proof across holon/execution/ (21 modules, 14,366 lines [LIVE], E1). Makes B8 (--supervisor), B10–B12 (holon onboard), H19 manifest alignment, and future execution/ or variation.py (35 functions [LIVE], E4) work materially cheaper and non-speculative.
Cost (including what it makes slower): Slows pytest execution (spawning real isolation processes, broker IPC, and per-adapter conformance fixtures), adds harness test-env maintenance, and will break any holon/mcp.py tool caller relying on schemas that currently drift from core/contract.py. (Adopt incrementally per G-LENSES L5: one isolation → runner → broker smoke test first, then one adapter and MCP generation.)
What it does not fix: Does not clear AD-006 (1 error on holon lint --strict, [LIVE] E3), does not resolve B6 warning policy or B5 DB migration on open, does not measure queue depths (E7) or unit merge/split/delete (L7), and does not verify bind.config prose meaning drift (F4).
Falsifier: Running real isolation runner, broker, and non-DeepSeek adapter tests plus diffing holon/mcp.py against core/contract.py exposes 0 interface, protocol, or schema bugs, while subsequent regressions in B8 and B10–B12 occur solely inside intra-module unit logic already caught by the 103 existing test files ([LIVE] E1).
2. Batch Chair decisions B6 + B3 alongside B7 (AD-007) to fix the --strict gate (E3)
Change: Have the Chair rule first on --strict warning and overlay semantics (B6, B3) and immediately execute genome ad + genome rec supersede AD-006 --by AD-007 (B7) so holon lint --strict reaches 0 errors with unambiguous warning rules.
What it unblocks / makes cheaper: Clears the sole committed error (ad.bound on AD-006, [LIVE] E3), resolves W5.6, gives AD-006 the standing rule # SECTION B-STATE §4 B6 admits it lacks, and restores holon lint --strict as a reliable CI gate for every engineering step (Rank 1, B8, B10–B12, A1, A2).
Cost (including what it makes slower): Consumes Chair decision bandwidth (agents are barred from editing AD-006 or closing Class B rows, # SECTION A-DELTA D3 & # SECTION B-STATE §4). If B6 rules that all 132 pristine / 199 working-tree warnings ([LIVE] E3) fail --strict, all commits stall until dated-record sweeps (77 record.status, 10/69 scrub.home, plus 27 unaccounted in E3) are resolved or exempted (B3); if B6 rules "zero errors", warnings stay non-blocking until W5.6.
What it does not fix: Does not test any runtime seam (E5), does not fix B5 (DB open auto-migration) or B8 (shell=True), does not reconcile the 27-warning gap in E3 or TODO.md (A1), and does not measure E7 telemetry.
Falsifier: After B6+B7 land, holon lint --strict passes on HEAD yet catches 0 real errors over the next cycle because contributors keep --strict non-blocking on warnings or never trigger error-level rules outside dated records.
3. Gate safety & ownership before onboarding: B5 (explicit DB migrations), B8 (remove --supervisor shell=True), and B9 (holon.toml ownership)
Change: Have the Chair rule on B5, B8, and B9, then enforce an explicit DB migration command (disabling schema migration on DB open) and replace shell=True in --supervisor before implementing holon onboard (B10–B12).
What it unblocks / makes cheaper: Removes the startup schema-outage class (B5) and kernel command-execution trap (B8), enforces Laws 3 and 6 mechanically across DB open paths, and fixes the holon.toml kernel-vs-instance boundary (B9) before holon onboard (B10–B12) propagates config and creates new instances.
Cost (including what it makes slower): Slows cold-start and upgrade workflows (requiring an explicit migration step), may break tests inside the 103 test files ([LIVE] E1) that rely on implicit migration on DB open, breaks any --supervisor caller depending on shell expansion, and waits on three Chair rulings (B5, B8, B9).
What it does not fix: Does not prove isolation runner or broker runtime integration (E5), does not clear AD-006 (E3), does not establish E7 runtime baselines, and does not solve D1/D2 (B1/B2).
Falsifier: Auditing all SQLite connect paths and --supervisor call sites proves (a) only one single-writer startup entrypoint can trigger migrations under Law 3 and (b) --supervisor only receives static kernel-authored argv with zero external input — making B5 and B8 non-blockers for B10–B12.
4. Instrument the [UNCONFIRMED] E7 + §9 observability baselines (and run A2's falsifier) before policy or taxonomy engineering
Change: Add read-only instrumentation and static audits measuring queue depth/wait time across the 5 serialisation chokepoints (# SECTION F-ANALYSIS F2), per-unit invocation/outcome counts (32 units, E7), active enforcement per AGENTS.md law (10 laws [CERT], E2/E7), holon/execution/ import DAG/SCCs (# SECTION B-STATE §9), and pack_surface coverage of dropped adapter vocab readers (# SECTION B-STATE §7 #2).
What it unblocks / makes cheaper: Supplies the missing empirical denominators for B1/B2 (balance.py arbiter floors), B4 (heartbeat census value), A3 (dream cadence), unit merge/split/delete (G-LENSES L7), any future evaluation of F2 serialisation saturation (G-LENSES L3), and proves whether A2 is redundant (pack_surface test).
Cost (including what it makes slower): Adds lightweight metric emission / SQLite timing checks (must stay asynchronous or off the Work._set critical write lock so it does not worsen single-writer contention) and expends agent cycles on observability rather than user-facing features.
What it does not fix: Does not fix any queue bottleneck, dead unit, or unenforced law it uncovers; does not clear AD-006 (E3); does not arm evolution_intake_every_min (0 [CERT], E4); and does not add L4 seam tests (E5).
Falsifier: A measurement window shows all 5 serialisation queues stay at depth 0–1 (<5% lock wait), >80% of the 32 units have clear static invocation/dead status without runtime logs, and all 10 laws map 1:1 to an already-executed lint/test check — proving telemetry changed zero downstream designs.
5. Chair-gated capabilities (B10–B12 holon onboard, B4 census, and conditional B1/B2 balance.py policy — without arming Eros)
Change: After Ranks 1, 3, and 4 establish tested seams, safe DB/supervisor defaults, and baseline telemetry, implement holon onboard (B10–B12) and execute Chair rulings on B4 and B1/B2 (wiring balance.py's proportional ceiling logic while keeping evolution_intake_every_min = 0 [CERT], E4).
What it unblocks / makes cheaper: Closes the two genuinely open kernel TODO.md capabilities (H27 holon onboard and W2.1–W2.2 design readiness) and transitions balance.py from print-only (cli.py:725-726, [LIVE] E4) to policy-ready logic (W2.1–W2.2).
Cost (including what it makes slower): Requires 6 Chair rulings (B1, B2, B4, B10–B12), slows holon onboard startup via explicit B5 migrations and real driver checks, and remains partially dormant because evolution_intake_every_min = 0 ([CERT], E4; service.py:5149 returns [] [LIVE]).
What it does not fix: Does not arm or measure live Eros evolution throughput (conditional on an external Chair decision not in evidence, # SECTION C-ASK), does not close external blocked rows (H2/H3/H6) or Class C (H19 console, H11 operational, H22 instance law), and does not update TODO.md (A1).
Falsifier: holon onboard touches zero E5 seams or DB/supervisor paths (B5/B8), or Rank 4 telemetry confirms variation.py (35 functions [LIVE], E4) has no scheduled activation path in Stack A, making B1/B2 dead policy work.
6. Demoted register housekeeping & conditional lint (A1, A2, A3, A4 in # SECTION B-STATE §3)
Change: Run A2's falsifier (# SECTION B-STATE §7 #2) and A4's dry-run hit count (# SECTION B-STATE §3) first, then run scripts/genome status once (A1) to update TODO.md asynchronously without pausing Ranks 1–5, deferring A3 unless an instance elects unattended dream runs (enabled = false, §7 #4).
What it unblocks / makes cheaper: Drops TODO.md's raw open count from 12 to 4 ([LIVE] E6; noting none of those 4 are agent engineering) so future tooling reading TODO.md directly stops inheriting 8 closed rows, and avoids building redundant A2/A4 lint if falsifiers trigger.
Cost (including what it makes slower): A1 requires quiescing concurrent edits to TODO.md; blindly executing A2 or A4 without their falsifier checks adds duplicate doc/lint noise (G-LENSES L2).
What it does not fix: Fixes 0 runtime failures, 0 unproven E5 seams, 0 E3 lint errors, 0 F2 serialisation risks, and 0 E7 blind spots.
Falsifier: Tracking engineering PRs shows agents repeatedly duplicating already-built work because they read TODO.md raw and ignored # SECTION B-STATE §2, or deleting an adapter's vocab usage passes pack_surface silently (§7 #2).
The One Thing I Would Do First If It Were My System
I would execute Rank 2 (B6 + B3 warning contract ruling + B7 minting AD-007 to supersede AD-006) first — ahead of Rank 1 (L4 real-artifact cross-seam testing), even though Rank 1 is the longer engineering lever.
Why Rank 2 first over Rank 1:
If it is my system, I hold the Chair key, eliminating the organizational blocker that bars an agent from touching Class B (# SECTION B-STATE §4). Settling the --strict warning rule (B6/B3) and running genome ad + genome rec supersede AD-006 --by AD-007 takes minutes; building real-artifact isolation runner + broker + multi-adapter L4 tests + holon/mcp.py schema generation (Rank 1) is a multi-day engineering campaign.
Never build a verification campaign behind a permanently broken gate. Today holon lint --strict exits 1 on a pristine archive (1 error on AD-006, 132 pristine / 199 working-tree warnings [LIVE], E3). Fixing the broken smoke alarm before rewiring the seams guarantees that every L4 seam test and contract fix landed in Rank 1 is enforced by a real, unambiguous green-or-red holon lint --strict gate from commit one — instead of landing past "the gate nobody reads" (# SECTION B-STATE §4 B3). (If acting strictly as an agent without Chair authority, start Rank 1's first isolation → runner → broker smoke test immediately rather than stalling on A1.)

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Auditing Holon Kernel Upgrade Sequence

68,104  tokens

 User 5:54 PM

# REVIEWER PROMPT — sequencing the Holon kernel's infrastructural upgrade

You are auditing a system you have never seen, and a plan for changing it. The pack is all you have.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where the pack says a law is
enforced, ask what enforces it and whether that enforcement ever runs. Where it gives a number, ask
what population and basis it rests on. If the pack does not contain the evidence for something, say
"not in evidence" — do not fill the gap from plausibility.

**The subject is the Holon kernel (stack A)**: an agentic-organisation runtime with a work graph
(research → shape → plan → approve → execute → verify → retro), a Chair above it, and ten laws in
AGENTS.md enforced by holon lint. Its layers are holon/core/, holon/execution/,
holon/capabilities/, holon/integrity/. If your reply is about a job-outreach pipeline, a trading
system, a browser stack, or any component not named in # SECTION F-ANALYSIS, it is about the wrong
system — say so and stop.

**On "job-outreach"**: that phrase names a tenant of this runtime, not the runtime. A department
that runs a job-search pipeline is one organisation's use of the kernel; the kernel is what this round
is about. If a finding only holds for one department's pipeline, mark it as a tenant finding rather
than a kernel finding — the distinction decides whether it belongs in this upgrade at all.

**This round is about SEQUENCE, not about architecture in the abstract.** A previous round audited
the architecture and produced findings. This round asks whether the plan's ORDER is right. Your
output is a ranking, not a survey.

## What the pack contains

- # SECTION A-DELTA — what changed since the previous round, including **two figures the previous
pack carried as [LIVE] that re-derivation falsified** (it said 11 modules where there are 21; it
said five laws in one place and eleven in another where there are 10).
- # SECTION B-STATE — the plan under review, verbatim: three classes of work, the rows, and its
own argument for the order.
- # SECTION E-EVIDENCE — every figure with a class ([LIVE], [CERT], [PRIOR], [UNCONFIRMED]),
a population, a basis and an owner path.
- # SECTION F-ANALYSIS — the shape: the layers and their measured direction, five single points of
serialisation, the seam inventory, and what the plan schedules no work for.

## The four questions, in priority order

1. **Which row in # SECTION B-STATE is mis-ranked, and on what evidence?** The plan puts
"reconcile the register" first, arguing that eight phantom rows distort every later estimate. It
puts a cross-seam test second. Attack the order: name the row that should move, and say what it is
currently blocking by being where it is.
1. **Is "make the cross-seam test real" the highest-value engineering change?** The previous reviewer
called it the single change that most improves the agentic experience, because static lint plus
stubbed tests produce false-green confidence. # SECTION F-ANALYSIS F4 lists eight seams and
which of them have a test that crosses with the other side's real bytes. Two have none. Is that
the dominant problem, or is something else — the single-writer chain, the absent merge/split
mechanism, the prose drift — bigger?
1. **Where is the actual critical path?** Not the dependency order the plan asserts, but the order in
which a change makes later changes cheaper. A change that makes three later rows cheaper outranks
one that unblocks a single row, even if the plan lists it second.
1. **What can neither the plan nor the previous round see?** The previous round listed five classes
of problem a staged batch graph cannot observe. Find one the upgrade plan itself also fails to
see — a thing that will still be unmeasured a year after this plan is executed.

## Rules for your reply

- **Every figure you cite must come from # SECTION E-EVIDENCE** and keep its class. A figure with
no class is an assumption: label it one.
- **For each item you rank, give its falsifier** — the measurement that would prove it was the wrong
priority. An item without one is an opinion; say so.
- **Say what each item does not fix.** The previous round did this and it was the useful part.
- **Do not recommend arming the evolution drive.** [cadence] evolution_intake_every_min is 0 by
design and the edge's routing is an open decision the pack does not contain. If your answer depends
on it, say that the answer is conditional and stop there.
- **Cite by anchor**: # SECTION <NAME> or # FILE: <path> (lines a,b).
- **The pack's figures have been wrong before.** If a number in # SECTION E-EVIDENCE looks
inconsistent with another, say which and re-derive what you can from the pack alone.

## What to produce

A ranked list, longest lever first. For each: the change in one se

**NOTE: the markdown read above is TRUNCATED** (it returned 4962 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.