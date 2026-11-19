# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Subject verification: This review applies strictly to the Holon kernel (Stack A) — holon/core/, holon/execution/, holon/capabilities/, holon/integrity/, the 8-stage work graph (research → shape → plan → approve → execute → verify → retro → repair), the Chair, and the ten laws in AGENTS.md (# SECTION C-LAW, # SECTION D-EVIDENCE D3). Stack B (Paperclip, ZeroClaw, Hermes organism, VPS) and docs/design/2026-11-18-the-canonical-lifeos-model.md are excluded (# SECTION C-LAW Law 10, # SECTION A-DELTA D7).
Audit of Pack Claims (# SECTION A-DELTA D1, Law Enforcement, and Lens L7)
Before issuing rulings, four structural checks on the pack itself:
Audit of # SECTION A-DELTA D1 — Claim 1 (Adapter tests): partly right, overstated in the correction.
Prior claim: "five of nine adapter trees have zero test references (claude-code, hermes, jcode, systemd, zeroclaw)".
Pack's correction: Claims all nine have test files by name (systemd 10, jcode 9, hermes 5, zeroclaw 3, claude-code 2), so only the narrower "no test names the adapter directory" holds (# SECTION A-DELTA D1).
Audit verdict: The correction overclaims. # SECTION E-ANALYSIS E4.3(2) states that those tests name the five adapters "in prose, none that name the tree". A prose mention (comment, docstring, or mock string) in a test file is not a test exercising the adapter tree adapters/<name>/. Moreover, neither # SECTION A-DELTA D1 nor # SECTION D-EVIDENCE D5 names the other four adapters, gives the query used for the name counts, or rules out dynamic path construction (adapters/{name}). Conversely, grep -rl 'adapters/<name>' tests/ only checks literal path strings. So "no test names the adapter directory" is [LIVE], while "all nine have test files" does not prove all nine adapter trees are actually tested (not in evidence).
Audit of # SECTION A-DELTA D1 — Claim 2 (DB migrations): half right, half unverified.
Prior claim: "the 2026-11-18 outage class is live; any writable kernel migrates on DB open" + fix "fail fast on a DB whose schema version is NEWER than the kernel's".
Pack's correction: holon/core/db.py:153 already raises RuntimeError ("this instance was migrated by a newer Holon"), leaving only the explicit step and pre-migration snapshot missing.
Audit verdict: Only the newer-DB fail-fast fix half is falsified — and with two caveats. First, "any writable kernel migrates on DB open" is true, not false (# SECTION B-RULINGS R-D5 confirms Kernel.__init__ calls migrate() at holon/execution/service.py:771-772). Second, the pack never quotes db.py before line 153 to prove the check executes on read-only opens (contrast db.py's docstring no such table: departments incident on a read-only Kernel), nor does the pack ever describe what caused the 2026-11-18 outage (not in evidence). Whether that outage class is closed or still live cannot be verified from the pack alone.
Audit of Law Enforcement (# SECTION C-LAW, # SECTION D-EVIDENCE D2):
The pack claims 9 of 10 laws had a running mechanism ([CERT]) and Law 9 now has tools/tests_first_gate.py in CI (5a3a17f). However:
Law 9 ("Tests first"): tools/tests_first_gate.py checks commit co-occurrence (a change under holon/, adapters/, install.py, or tools/ also touches something under tests/), not chronological test-first order and not semantic test coverage of the changed module.
Laws 1, 2, 4, 8, 10: The specific mechanisms enforcing them are not named in the pack (only surface.vocab for Law 5 in # SECTION E-ANALYSIS E2.1, migration-edit lint in # SECTION C-LAW Law 6, 4 readonly-capable opens for Law 3 in # SECTION D-EVIDENCE D2, and ad.bound partially relating to binding). Law 4 explicitly allows a hand-written bypass (Work.replan), and what prevents unrecorded direct status writes elsewhere is not in evidence.
Minor pack contradictions: # SECTION E-ANALYSIS E5 argues "for R1 over everything else in the sheet", even though R1 was omitted from # SECTION B-RULINGS as agent work; # SECTION E-ANALYSIS E4.2 cites "56" tests in the other direction with no anchor or class; and # SECTION F-LENSES L1 refers to "ten rulings" whereas # SECTION B-RULINGS contains nine.
Lens L7 — Re-derivation from # SECTION D-EVIDENCE D1 (105 warnings and docs/design/ sub-counts):
Location split (# SECTION D-EVIDENCE D1): 93 (inside docs/design/) + 12 (outside) = 105 — holds.
Rule split (# SECTION D-EVIDENCE D1): 76 (record.status) + 11 (scrub.home) + 11 (genome.*) + 7 (record.topic) = 105 — holds.
Cross-check with # SECTION A-DELTA D4 (outside = 12: genome.W006 ×5, genome.W014 ×5, "two plan-topic pairs"): 10 genome.* outside leaves 11 - 10 = 1 genome.* inside docs/design/. For outside to sum to 12, "two plan-topic pairs" must mean 2 warnings (not 4), leaving 7 - 2 = 5 record.topic inside docs/design/ and 0 record.status / scrub.home outside. Check inside sum: 76 + 11 + 1 + 5 = 93 — holds only under that reading.
What fails to reconcile: All 76 record.status warnings sit inside docs/design/, yet # SECTION D-EVIDENCE D1 reports 58 design records with no frontmatter (grep -L '^status:' on 130 docs/design/*.md files). That leaves an 18-warning gap (76 - 58 = 18) unexplained by the pack (either 18 files with a ^status: line also fail record.status, e.g., non-frontmatter status: or invalid values, or docs/design/ contains files outside docs/design/*.md). The 105 total holds arithmetically across splits, but the 76 record.status count cannot be recomputed from 58 and 130 in the pack alone.
1. The Nine Rulings
R-AD7 — Ratify AD-007, superseding AD-006
Recommendation: (a) — Mint AD-007 superseding AD-006 (recording that the four axes live operator-side rather than in kernel code, with an explicit binding: and falsifier:), gated on a dry-run check verifying that the draft AD-007 actually passes ad.bound before invoking genome ad (which immediately mints Status: Active and locks it under records.mode = immutable), then supersede and tombstone AD-006.
Reasoning:
ad.bound on docs/decisions/AD-006 is the sole error in holon lint --strict across both git archive HEAD and the working tree (# SECTION D-EVIDENCE D1 [LIVE], # SECTION B-RULINGS R-AD7). All in-place shortcuts are mechanically blocked (docs/decisions/README.md, records.mode is immutable).
Option (b) weakens the pack_ad rule and docs/decisions/README.md to rescue one unratifiable prose AD, eroding architectural binding checks across future ADs; (c) leaves CI permanently red (# SECTION B-RULINGS R-AD7).
Lens L3 (Defect trade): Reduces an integration gap (restores 0 lint errors so ad.bound and holon lint have an active reader/enforcer instead of an ignored permanent red error, Lens L5) and clears stale active decision redundancy via tombstoning. Adds redundancy (archived AD-006 alongside AD-007) and a cross-boundary documentation seam if operator-side axes are still narrated in universal repo A (watch Law 10, # SECTION C-LAW).
Reasoning gap: The pack quotes neither AD-006's operative ruling nor pack_ad's exact acceptance rules for binding:/falsifier: ([UNCONFIRMED]), so whether the candidate prose/fields in (a) (e.g., referencing the three-process core or declaring an unratifiable operator-side dimension) pass ad.bound without triggering a new error is not proven. Also, clearing this 1 error does not turn --strict green while the 105 warnings remain (# SECTION D-EVIDENCE D1, D8).
One measurement (Lens L4): Run the ad.bound check in pack_ad against the draft AD-007 file/frontmatter in scratch before minting (genome ad), confirming 0 errors on AD-007.
Confidence: Medium-high — High on choosing (a) over loosening pack_ad (b) or ignoring (c); Medium on the exact AD-007 binding:/falsifier: syntax until ad.bound confirms 0 errors on the draft.
R-D6 — What holon lint --strict means
Recommendation: (a) — Scoped zero-tolerance (--strict requires 0 on authored surfaces and keeps scrub.home and errors enforced everywhere, while legacy docs/design/ record warnings are classified separately), with the authored-surface scope explicitly audited to include any authored non-code docs (such as docs/plans/, docs/decisions/, install.py) where the 12 outside-docs/design/ warnings live.
Reasoning:
Of 105 warnings on pristine HEAD (200 on the working tree), 93 sit inside docs/design/, where 58 of 130 dated records have no ^status: frontmatter (# SECTION D-EVIDENCE D1 [LIVE]) and AGENTS.md forbids universal-repo edits past a record's status line (# SECTION B-RULINGS R-D6).
Option (b) requires rewriting forbidden records or blinding warnings; (d) keeps contributors and sync-public.sh (# SECTION C-LAW) ignoring red gates; (c) requires a full 130-file ownership inventory and cross-repo git churn between main and the overlay personal branch without even eliminating overlay lint friction (R-D3).
Preserving scrub.home (11 hits on HEAD, # SECTION D-EVIDENCE D1 [LIVE]) as a hard failure inside docs/design/ directly honors the verified caution in # SECTION B-RULINGS R-D6.
Lens L3 (Defect trade): Reduces an integration gap (restores CI and sync-public.sh as a real, read gate per Lens L5). Adds fragmentation (two lint regimes: authored vs dated/overlay records) and a boundary risk if files outside (holon/, adapters/, tests/, tools/) fall into an un-gated dead zone.
Reasoning gap: This rests directly on two [UNCONFIRMED] facts (# SECTION D-EVIDENCE D8): (i) whether a --strict gate on authored surfaces alone would be green today [UNCONFIRMED], and (ii) which files hold the 12 warnings outside docs/design/ (genome.W006 ×5, genome.W014 ×5, two plan-topic pairs, # SECTION A-DELTA D4).
One measurement (Lens L4): Run holon lint on git archive HEAD grouped by (top-level directory, rule_id) to verify authored code surfaces have 0 warnings and locate all 12 outside-docs/design/ warnings.
Confidence: Medium — moves to High as soon as the (directory, rule_id) breakdown confirms authored surfaces are clean (or trivially fixable) and scrub.home remains fatal across docs/design/.
R-D5 — Explicit migrations
Recommendation: (a) — Require an explicit holon migrate step plus a pre-migration snapshot (using SQLite-safe online backup semantics), and make plain Kernel(...) fail fast rather than migrating on open.
Reasoning:
Kernel.__init__ calls migrate() on every non-readonly open (holon/execution/service.py:771-772, # SECTION B-RULINGS R-D5), turning ordinary runtime startup or tooling calls into silent, forward-only schema mutations (Law 6, # SECTION C-LAW). While holon/core/db.py:153 already rejects newer DBs (# SECTION A-DELTA D1), closing a connection cannot roll back an unexpected upgrade, and (b)/(c) leave silent migrate-on-open live.
Option (a) also unblocks R3 (DB/supervisor safety) and safe holon onboard (# SECTION B-RULINGS R-D5).
Lens L3 (Defect trade): Reduces an integration gap (removes implicit DDL side-effects at the runtime-open seam and adds rollback safety). Adds an integration gap / bottleneck (explicit precondition seam: unmigrated DBs and legacy test/CLI callers fail on open until updated to run holon migrate, plus snapshot storage/latency overhead).
Reasoning gap: Two critical unknowns are [UNCONFIRMED] / not in evidence: (i) how many callers/tests depend on migrate-on-open (the pack cites one documented no such table: departments failure in db.py's docstring, # SECTION B-RULINGS R-D5, without counting all call sites), and (ii) whether db.py:153 runs on read-only opens and whether migrate() covers one DB or all 4 capability DB opens (# SECTION D-EVIDENCE D2). (Also note the 2026-11-18 outage root cause is not in evidence.)
One measurement (Lens L4): Audit all Kernel(...) instantiation sites (grep/AST) and run the full tests/ suite (103 files, # SECTION D-EVIDENCE D3) with service.py:771-772 auto-migrate replaced by fail-fast to count the exact number of broken callers/fixtures.
Confidence: Medium-high — High on needing pre-migration snapshots and separating migration from normal boot; Medium on rollout friction until broken caller count is measured.
R-D1 — Where the Agape→Eros edge lands
Recommendation: (a) — Fix the naming/contract mismatch first and defer live Agape→Eros routing (keep evolution_intake_every_min = 0 disarmed until the contract and R-D2 arbiter denominators exist) — with the caveat that choosing between (b) (repair) and (c) (adding variation to vocab.STAGES) is not in evidence in the pack.
Reasoning:
holon/core/vocab.py's STAGES has 8 members and no variation member (# SECTION D-EVIDENCE D4 [LIVE], # SECTION A-DELTA D6). Under Law 5 and # SECTION E-ANALYSIS E2.1, vocab.py and contract.py generate schemas/, validators, and MCP stage schemas (holon/mcp.py:114, # SECTION E-ANALYSIS E2.2).
Picking (c) blindly bakes a 9th stage into generated schemas and persisted work-graph/hash-chain records; picking (b) blindly may orphan holon/execution/variation.py (35 functions, # SECTION D-EVIDENCE D4 [LIVE]). Meanwhile evolution_intake_every_min = 0 (service.py:333, returning [] at :5149 [LIVE]) means live routing is currently a no-op anyway (# SECTION D-EVIDENCE D4).
Lens L3 (Defect trade): Reduces an integration gap (halts around a broken design-vs-code vocabulary seam before two sides silently disagree, # SECTION E-ANALYSIS E5). Adds a temporary integration gap / redundancy (leaves Agape→Eros unwired and variation.py's 35 functions disconnected from a stage consumer, Lens L5).
Reasoning gap: The pack contains zero lines of holon/execution/variation.py (35 functions) and zero lines of the design verb table (not in evidence / [UNCONFIRMED]), so whether task_class='variation' is meant to be a vocab.STAGES member, a separate task_class enum distinct from STAGES, or a misnamed alias for repair cannot be determined from the pack.
One measurement (Lens L4): Inspect variation.py and grep all task_class and STAGES consumers across holon/ to measure how many functions/validators equate task_class with vocab.STAGES vs treating it as an independent axis.
Confidence: High on deferring live routing (a) while the intake is disarmed (0); Low on whether the eventual naming fix should be repair (b) or a new stage/field (c) (literally not in evidence).
R-D2 — The arbiter's rule
Recommendation: (a) — Do not rule yet; keep evolution_intake_every_min = 0 (service.py:333) and instrument the unmeasured operational denominators first.
Reasoning:
holon/integrity/balance.py exposes reading() (:509) and brief() (:539) and gates nothing; its sole caller holon/cli.py:725-726 only prints them (# SECTION D-EVIDENCE D4 [LIVE], Lens L5 absent operational consumer).
Arming Eros under (b) (proportional allocation + floors + integrity-debt freeze) or (c) (Agape strict priority) without baseline queue depths or loop contention risks either starving evolution or saturating the single-writer SQLite + sequential hash chain (Work._set), which # SECTION E-ANALYSIS E1.1 identifies as the widest-blast-radius bottleneck.
Lens L3 (Defect trade): Reduces bottleneck contention risk on Work._set, the single Chair key, and the single broker. Adds redundancy / integration gap (keeps balance.py as an unconsumed reporting pipeline alongside variation.py per # SECTION E-ANALYSIS E2.3, and keeps Eros disarmed).
Reasoning gap: This recommendation rests entirely on [UNCONFIRMED] telemetry (# SECTION D-EVIDENCE D8): queue depth at all 5 chokepoints, per-unit invocation/outcome counts, overlap/contention across the 15 scheduled loops, and relative drive throughput are all unmeasured ([UNCONFIRMED]). Choosing (b) or (c) from the pack alone would be an ungrounded preference.
One measurement (Lens L4): Instrument Work._set lock wait/write rate, broker request queue depth, Chair approval latency, and overlap/duration across the 15 scheduled loops over a live operating window (while Eros stays off) to establish baseline Agape headroom before choosing an allocation law.
Confidence: High on deferring (b)/(c) until denominators exist; Low on which rule (b) vs (c) will be optimal once measured.
R-D3 — Do record.* findings fail --strict on an overlay
Recommendation: Named alternative (a-scoped) (narrowed (a)): No for record.* warnings only — do NOT drop --strict globally on the overlay. Exempt record.* warnings (record.status, record.topic) on legacy/overlay records from failing --strict, while keeping --strict fatal on scrub.home, errors (ad.bound), and authored-surface violations in scripts/sync-public.sh.
Reasoning:
Working-tree --strict warnings jump from 105 to 200 (# SECTION D-EVIDENCE D1 [LIVE]), and AGENTS.md forbids rewriting historical dated records (# SECTION B-RULINGS R-D6), making (b) keep sync-public.sh (# SECTION C-LAW) permanently blocked.
Critical audit catch on raw (a): Option (a) as written proposes to "drop --strict for the overlay's lint and raise overlay violations as explicit warnings." Dropping --strict wholesale on the overlay directly contradicts # SECTION B-RULINGS R-D6's verified caution ("excluding docs/design/ from --strict would blind scrub.home on exactly the records that carry operator paths"): 11 scrub.home warnings already exist on HEAD (# SECTION D-EVIDENCE D1 [LIVE]), and dropping --strict in sync-public.sh would allow private path leaks to push cleanly. Scoping the exemption strictly to record.* prevents false reds without disabling security/path checks.
Lens L3 (Defect trade): Reduces an integration gap (keeps sync-public.sh as a live push blocker that actually gets read, Lens L5, without false-failing on legacy frontmatter). Adds fragmentation (a rule-specific exemption between overlay record.* and universal authored records).
Reasoning gap: The pack gives the total working-tree warning count (200, # SECTION D-EVIDENCE D1 [LIVE]) but not the per-rule breakdown of the 95 overlay-only warnings (200 - 105), nor does it quote scripts/sync-public.sh (which lives in the overlay repo, # SECTION C-LAW) to verify its exact holon lint flags ([UNCONFIRMED]).
One measurement (Lens L4): Run holon lint grouped by rule ID on the overlay personal checkout (and inspect scripts/sync-public.sh's lint command) to confirm whether the non-record.* overlay findings (especially scrub.home and genome.*) are 0 or actionable before enforcing --strict with only record.* exempted.
Confidence: Medium-high — High that record.* must not fail overlay --strict AND that scrub.home must remain fatal; Medium on whether any non-record.* warning rules besides scrub.home fire on the 95 overlay-only findings.
R-S8 — Drop shell=True
Recommendation: (a) — Sequence it: arg-listify the driver build command (holon/execution/service.py:1384) immediately as a pure precursor, then replace shell=True at harness launch (holon/execution/drivers.py:362) behind a verified driver-template parser and adapter conformance tests.
Reasoning:
Leaving shell=True (c) exposes both build and agent/template-driven harness commands to shell metacharacter interpretation (# SECTION B-RULINGS R-S8) and risks repeating the silent execution bug just found in isolation.py:284 (c74941e, # SECTION A-DELTA D2, # SECTION E-ANALYSIS E4.2 — where passing an argv list to Popen(shell=True) silently dropped arguments and returned (0, "", "")).
Conversely, dropping shell=True everywhere at once (b) across drivers.py:362 is unsafe today because 5 of 9 adapters (claude-code, hermes, jcode, systemd, zeroclaw) have no test naming adapters/<name> (# SECTION D-EVIDENCE D5 [LIVE]) and only prose mentions (# SECTION E-ANALYSIS E4.3(2)). Changing launch semantics without adapter conformance tests risks silent breakage on untested adapters.
Lens L3 (Defect trade): Reduces an integration gap (eliminates shell-quoting hazards and list-vs-string Popen mismatches). Temporarily adds fragmentation (two launch patterns while service.py:1384 uses argv lists and drivers.py:362 remains shell=True) and introduces a new parser seam between driver templates and subprocess once drivers.py:362 is converted.
Reasoning gap: The pack does not quote drivers.py:362, service.py:1384, any of the 9 adapter launch templates (4 adapters aren't even named), or confirm whether any other shell=True calls exist in holon/ or adapters/ ([UNCONFIRMED]). Whether drivers.py:362 actually needs a complex parser or whether all 9 templates already split cleanly via shlex / structured argv lists is not in evidence.
One measurement (Lens L4): grep -rn 'shell=True' holon/ adapters/ and inspect all 9 adapter launch templates to count how many rely on shell syntax (|, &&, redirects, inline env vars, subshells) vs plain tokenizable arguments.
Confidence: Medium-high — High on removing shell=True in sequence rather than leaving (c) or rushing blind (b); Medium on the complexity required for drivers.py:362's template parser until all 9 adapter templates are inspected.
R-OWN9 — holon.toml ownership
Recommendation: (a) — Layered ownership: instance owns values and policy dials; kernel owns key names, types, defaults, and unknown-key policy; runtime kernel never writes an existing instance holon.toml (restricting holon onboard to creating an initial file only when absent or writing only on explicit operator confirmation).
Reasoning:
Option (b) lets kernel upgrades overwrite operator-configured values (breaking overlay/instance separation under Law 10); option (c) makes config typos silent (for instance, misspelling evolution_intake_every_min silently leaves default 0, # SECTION D-EVIDENCE D4) — creating the exact "two sides can disagree and nothing fails" defect (# SECTION E-ANALYSIS E5).
Layered ownership matches the generated schema/validator pattern in holon/core/contract.py (# SECTION E-ANALYSIS E2.1) and unblocks holon onboard (H27, # SECTION B-RULINGS R-OWN9).
Lens L3 (Defect trade): Reduces an integration gap (eliminates silent config key drift and accidental overwrites of instance settings). Adds an integration gap / upgrade friction (strict unknown-key rejection can turn deprecated or operator-custom keys into upgrade failures unless staged with deprecation warnings or config migration checks).
Reasoning gap: Neither the instance config parser in holon/execution/ (# SECTION E-ANALYSIS E3.2) nor existing live holon.toml files are shown in the pack ([UNCONFIRMED]), so current unknown-key behavior and whether any live instances carry legacy/unknown keys are not in evidence.
One measurement (Lens L4): Run the kernel's proposed holon.toml schema validator across all existing instance holon.toml files (and inspect the config loader in holon/execution/) to count unknown/deprecated keys before turning on strict rejection.
Confidence: High on layered ownership (a); Medium on whether unknown-key policy should start as warn-then-fail until existing holon.toml files are checked.
R-DREAM — Does the dream engine run
Recommendation: (a) — Keep holon dream off, requiring both a concrete consumer for dream-proposed rows and a measured lift in memory uses before enabling — and set a deprecation/removal review trigger toward (c) if no reader lands.
Reasoning:
In the live store (~/holon/capabilities/memory/memory.db, opened mode=ro), 2,285 of 2,962 items (77 %) have uses=0 OR uses IS NULL, and only 68 (2.3 %) are superseded (# SECTION D-EVIDENCE D7 [LIVE]). Between the prior round (2,374 items, 1,795 unused) and now, 588 new items arrived and 490 of them (83.3 %) have uses=0 (# SECTION A-DELTA D5 [LIVE]) — while holon dream has no reader at all (# SECTION B-RULINGS R-DREAM, Lens L5 canonical absent-reader defect).
Enabling (b) writes unread synthetic rows into an already-underused SQLite store under single-writer constraints (Law 3). Deleting immediately (c) throws away holon/capabilities/ module work before measuring whether a consumer is planned or whether non-dream retrieval is broken.
Lens L3 (Defect trade): Reduces redundancy and write-path bottleneck pressure (avoids generating unread rows). Adds redundancy / fragmentation (keeps dormant, unconsumed capability code inside holon/capabilities/'s 3,193 lines until either a reader is built or (c) retires it).
Reasoning gap: The pack does not measure how many of the 2,962 rows in memory.db are dream-proposed vs regular rows, the code/test size of holon dream within holon/capabilities/, or why 77 % of existing items have uses=0 despite +98 items (677 - 579) showing uses > 0 since the prior round ([UNCONFIRMED]).
One measurement (Lens L4): Query memory.db grouped by (item_source/status, age_bucket) for uses > 0 rates, and measure holon dream's line/test count, to verify whether existing recall works on non-dream items and what maintenance drag keeping dream dormant creates.
Confidence: High on keeping it off (a) vs turning it on (b); Medium on (a) vs eventual removal (c) pending code-size and consumer-roadmap checks.
2. Ranking by Cost-of-Being-Wrong × Difficulty-of-Undo (Lenses L1, L2 & L6)
Ranked from highest cost × undo to lowest, explicitly distinguishing structural undo difficulty (immutable records, persisted schemas, runtime side-effects) from conventional undo difficulty (code/lint config nobody has revisited):
Rank	Ruling	Cost of being wrong	Difficulty of undo (Lens L2)	Why it sits here
1	R-D5 (Explicit migrations)	Very High	Very High — Structural	Persisted SQLite schemas + forward-only Law 6 migrations + db.py:153 rejection of older kernels make accidental auto-migration on open hard to reverse without data loss; conversely, flipping to explicit migrate without fixing callers breaks live opens (departments incident).
2	R-S8 (Drop shell=True)	Very High	High — Structural (side-effects) / Conventional (code)	Arbitrary shell metacharacter execution across agent/build boundaries and silent arg-drop failures (isolation.py c74941e precedent) produce irreversible host/runtime side effects across 5 adapters lacking adapters/<name> tests.
3	R-D1 (Agape→Eros edge / vocab.STAGES)	High	High — Structural (if variation added to vocab)	vocab.STAGES feeds contract.py → schemas/ → MCP schemas (holon/mcp.py) and persisted work/hash-chain records; adding a bad stage enum is structurally painful to strip from persisted DBs and schemas later (deferring under (a) avoids locking it prematurely).
4	R-AD7 (Ratify AD-007)	Medium-High	High — Structural	records.mode = immutable and active-on-mint semantics prevent edits once AD-007 is minted (must supersede with AD-008); choosing (b) structurally weakens pack_ad across future ADs. Lower runtime blast radius than #1–#3.
5	R-D2 (Arbiter's rule)	Medium-High (if armed blindly)	Low — Conventional	Arming (b)/(c) without denominators could flood Work._set SQLite + hash chain, yet the rule itself sits in conventional code (balance.py) and config (evolution_intake_every_min = 0).
6	R-D6 (--strict scoping)	Medium (High only if scrub.home blinded or (c) moves 130 files)	Low — Conventional (under (a))	Scoped lint rules are cheap to adjust; only physical cross-repo file moves (c) or leaking paths via blinded scrub.home create structural git-history pain.
7	R-D3 (record.* on overlay)	Medium (High only if scrub.home dropped)	Low — Conventional	Same gate policy from the overlay side; trivial to tune provided (a) is narrowed strictly to record.* so scrub.home stays enforced in sync-public.sh.
8	R-OWN9 (holon.toml ownership)	Low-Medium	Low — Conventional	Explicitly low-cost and reversible before holon onboard ships widely (# SECTION B-RULINGS R-OWN9); conventional config-schema policy.
9	R-DREAM (Dream engine)	Low (under (a))	Very Low — Conventional	Keeping it off (a) has zero operational cost and is trivially reversible; only turning it on (b) without a reader creates cleanup debt in memory.db.
The Three That Matter Most
R-D5 (Explicit migrations): Highest product because SQLite schema changes are structurally forward-only (Law 6) and Kernel.__init__ currently mutates schema silently as a side effect of opening a writable kernel (service.py:771-772), with no pre-migration snapshot.
R-S8 (Drop shell=True): Security and silent-failure boundary (c74941e proved how Popen(shell=True) fails silently with exit 0) sitting directly over 5 adapters that lack adapters/<name> directory test references.
R-D1 (Agape→Eros edge / vocab.STAGES): Touches the root enumeration (vocab.py → contract.py → generated schemas + persisted work rows). Choosing (b) or (c) without reading variation.py risks baking an irreversible stage mismatch into the kernel's core contract.
What the Plan Cannot See a Year Out (Lens L6)
Verifying # SECTION D-EVIDENCE D8: queue depth at all five chokepoints will still be unmeasured a year after executing these nine rulings, because R-D2(a) defers the arbiter pending R4 instrumentation and R4 instrumentation was omitted from # SECTION B-RULINGS as agent work. A second distinct blind spot: contention and overlap across the 15 scheduled loops (# SECTION D-EVIDENCE D8) alongside non-dream memory recall utility (# SECTION D-EVIDENCE D7) — even with R-DREAM off, memory.db added 588 items in ~1 day with 83.3 % at uses=0 (# SECTION A-DELTA D5), and none of the nine rulings instruments whether scheduled loops collide on Work._set or why three-quarters of stored memory is never recalled.
3. What I Would Do First If This Were My System (and Why Over #1 R-D5)
I would execute R-AD7 (after a scratch dry-run against ad.bound) together with R-D6 + R-D3(a-scoped) first — ranked #4 / #6 / #7 — ahead of #1 R-D5 (while running the cheap diagnostic measurements for #1 R-D5 and #2 R-S8 and adding only the non-breaking pre-migration snapshot safety net).
Why fix #4/#6/#7 before touching #1 R-D5:
#1 R-D5 (Kernel(...) refusing to migrate) is a breaking runtime change with known broken callers (no such table: departments in db.py's docstring) and an unmeasured caller population (Kernel(...) sites). Landing the highest-blast-radius runtime change while holon lint --strict and scripts/sync-public.sh are broken by 1 permanent ad.bound error and 105/200 warnings means flying without an operational CI/sync safety gate.
R-AD7 + R-D6 + R-D3(a-scoped) modify zero runtime SQLite or subprocess code, require minimal verification (ad.bound dry-run + directory-by-rule holon lint grouping), and immediately turn --strict and sync-public.sh into an honest green gate without blinding scrub.home.
Once the gate is trustworthy (and before flipping the breaking Kernel.__init__ refusal in R-D5), you have a clean baseline to add the zero-breakage pre-migration snapshot, measure the Kernel(...) caller blast radius (R-D5), and audit the 9 adapter launch templates (R-S8). You repair the smoke alarm before rewiring the main breaker.

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Recommendations for Holon Kernel Rulings

68,469  tokens

 User 1:42 AM

# REVIEWER PROMPT — nine rulings blocking the Holon kernel's upgrade

You are advising on a system you have never seen, using a pack that is all you have. You are asked for
**recommendations on nine open decisions**, not for an audit — though you should audit the pack's claims
on the way, because several of them have been wrong before.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where it says a law is enforced,
ask what enforces it. Where it gives a figure, ask what population and basis it rests on. If the pack
does not contain what a claim needs, say **"not in evidence"** — that is a complete answer, not a
failure.

**The subject is the Holon kernel (stack A):** an agentic-organisation runtime with a staged work graph
(research → shape → plan → approve → execute → verify → retro → repair), a Chair above it, ten laws in
AGENTS.md, and modules in holon/core/, holon/execution/, holon/capabilities/,
holon/integrity/. If your reply is about a life-sciences canon, a browser stack, a trading system, or
any component not named in # SECTION E-ANALYSIS, **it is about the wrong subject — say so and stop.**

## The output contract — follow it exactly

For **each** row of # SECTION B-RULINGS, produce four things:

1. **Recommendation** — one of that row's options (named by letter), or a named alternative with its claim.
1. **Reasoning** — which facts in the pack carry it, cited by anchor (# SECTION …).
1. **Reasoning gap** — what the pack does not settle, and **the one measurement that would settle it**.
If your recommendation rests on an [UNCONFIRMED] row, say so plainly: the operator needs to know
which of these answers is a preference rather than a finding.
1. **Confidence** — high / medium / low, and what would move it.

**Two sentences make this contract real:**

- A row you answer "not in evidence — here is what would settle it" is a **complete answer**.
- A row you answer with a confident recommendation the pack cannot support is a **defect in your reply**.

## Then rank, do not just answer

After the nine rows, rank them by **cost-of-being-wrong × difficulty-of-undo** (lens L1), and name the
three that matter most with the reason. A reply that treats nine rulings as equal has not advised anyone:
reversible decisions can be deferred indefinitely, irreversible ones cannot, and that ordering is the
advice.

## The request's own test

The request behind this round asks for the bottlenecks, redundancies, fragmentations and integration gaps
to be closed "holistically". Treat that as a test, not a slogan: for every recommendation, name **which
defect class it reduces and which it adds** (lens L3). A change that removes a bottleneck by adding a
seam is a trade, and the operator should see the trade.

## What the pack alone must settle, and what it need not

- **The pack alone must settle:** every ruling's recommendation, and whether the reasoning rests on a
measured figure or an [UNCONFIRMED] one.
- **You may draw on outside sources** for general engineering practice — but every outside claim must
carry its URL, the date you read it, and the marker [FROM WEB], so the operator can weigh it apart
from the pack's evidence. Do not let a searchable question stand in for a question about this system.

## Two things to be careful about

- **Two claims in the pack's own delta section contradict an earlier round.** # SECTION A-DELTA D1
names them. Check whether the correction is right; if you think the correction is wrong, say so with
the evidence.
- **The figures have been wrong before.** Lens L7 asks you to pick one figure from
# SECTION D-EVIDENCE, recompute it from the pack alone, and say whether it holds.

## Output shape

1. The nine rulings, each with the four required parts.
1. The ranking, with the top three named.
1. One short closing section: **what you would do first if this were your system**, and why that over
the ruling you ranked above it.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-20-blockers

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: # SECTION <NAME> or # FILE: <path> (lines a,b). A finding that rests on a figure
must name its anchor and keep the figure's evidence class ([LIVE], [CERT], [IN-SAMPLE],
[PRIOR], [UNCONFIRMED]). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
judged on structure, arithmetic and falsifiers, not on filling gaps with

**NOTE: the markdown read above is TRUNCATED** (it returned 4954 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.