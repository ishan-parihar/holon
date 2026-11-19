# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Scope confirmation: This audit addresses Stack A (the Holon kernel) (holon/core/, holon/execution/, holon/capabilities/, holon/integrity/, adapters/, and $HOLON_HOME) per # SECTION A-STATE and Law 10 (# SECTION C-LAW).
Cross-pack audit baseline (claims audited before advising):
Law enforcement is partly unverified: # SECTION C-LAW lists 10 laws, yet # SECTION B-EVIDENCE (E6) references "laws 1–7 and 11" (undefined Law 11), states no law→mechanism map exists ([UNCONFIRMED]), confirms Law 9 (tests first) has no automated check, and Law 4 explicitly exempts Work.replan.
Lint pack counts conflict across the pack: docs/ARCHITECTURE.md (# SECTION A-STATE) cites 12 lint packs and a 2026-11-19 fix leaving 2 module-scope reverse import edges; # SECTION D-ANALYSIS (F2) cites 20 lint packs; E3 ([LIVE]) still reports 16 pack_imports warnings (1 cycle + 15 reverse edges); yet E1 ([LIVE], pristine git archive HEAD) sums to 105 warnings (64+11+11+7+12) with zero import.* warnings—meaning pack_imports is either omitted from --strict or E1 and E3 measured different configurations.
Test baseline is red and lacks seam coverage: E4 ([PRIOR 2026-11-19]) records 4 failures + 1 error in 1,902 tests, and E7 confirms zero cross-seam tests exist behind holon/execution/'s 14,366 authored lines (55.1% of codebase, # SECTION F-ANALYSIS §14.3).
R1 · D1 — Where does the Agape→Eros edge land?
Recommendation: Not fully in evidence as framed; split into two moves: (a) align the misnamed mechanism's name/verb in vocab.py now (low-cost vocabulary fix), and (b) defer automated repair → variation routing (W2.1/W2.2) until G0 is verified against vocab.py and the E6 loop/queue baselines are measured.
Reasoning:
# SECTION D-ANALYSIS (F1–F3, F8) establishes zero coupling objects (Record Manifest, Differentia, Assay, Graft have 0 hits in holon/), zero coupling edges, and states G0 (retro/repair split) is unbuilt as of 2026-11-18. Yet # SECTION E-ASK (R1, 2026-11-19) asserts repair opens on recurring integrity findings and variation receives candidate improvements (note: variation is absent from the prompt's stated work graph). # SECTION F-ANALYSIS (§14.6 D1) explicitly states D1 waits on §14 R4 (E6) denominators.
External practice: [FROM WEB] Formal verification of interacting MAPE-K autonomic loops warns that coupling fast reactive recovery (repair) directly to structural adaptation (variation) without loop-interference checks risks oscillation and metastable failures (Arcaini et al. 2015; Huang et al. 2022, cited in LLMs in Autonomic Computing Systems, read 2026-11-19)[1].
Reversibility & claim (L1/L2): Renaming a mechanism is easily reversible and claims only name-to-verb consistency (# SECTION G-LENSES L1). Automated cross-loop routing claims recurring integrity faults represent safe, non-duplicate evolution candidates.
Laws (L3): Preserves Law 5 (vocab.py owns enums), Law 7 (terms bind in INTENT/BYLAWS), and Law 9 (tests first for graph changes).
Defect-class trade (L6): Automated routing without deduplication reduces an integration gap (Agape never feeds Eros) by risking redundancy (duplicating the 15 unmeasured loops in service.py::triggers) and a bottleneck (extra tasks on unmeasured queues). Name alignment alone removes fragmentation with zero runtime seam added.
Reasoning gap: The pack does not name the "one mechanism" whose name disagrees with its verb, nor define W2.1/W2.2, nor resolve whether G0 and variation actually exist in vocab.py at HEAD. Automated routing would also rest on [UNCONFIRMED] E6 rows (loop redundancy across 15 service.py::triggers and queue depth at the 5 chokepoints) — choosing a target stage now without those is a preference. Settled by: inspecting vocab.py + service.py::triggers and running a read-only trigger-overlap and queue-depth sample over N ticks.
Confidence: High on deferring automated wiring; Low on specific routing target (W2.1/W2.2 missing from pack). Moves to high once the misnamed mechanism and E6 trigger/queue counts are supplied.
R2 · D2 — What is the arbiter's rule?
Recommendation: Two-stage rule: (a) keep balance.py (581 lines) observational and non-gating for an explicit observation period (# SECTION D-ANALYSIS §5 Item 2), and (b) replace [budget] 0 off-switches (max_running_per_dept = 0, max_runs_per_dept_per_day = 0) with explicit non-zero reserved floors for repair/scheduled vs exploration (# SECTION D-ANALYSIS §4.1) once baseline ticks of balance.py and E6 queues are observed. Do not arm Branch E gating (W2.2/W2.3) yet.
Reasoning:
# SECTION E-ASK (R2) reports balance.py computes four readings and only prints, while the plasticity cap (G11) was withdrawn leaving shared [budget] keys (0, 0, max_body_firings_per_day = 4) as an implicit off-switch/contention zone. # SECTION D-ANALYSIS (§1) cites a concrete starvation incident (2026-11-12: uncapped oss-growth ran 5 times with 0 results and starved 7 scheduled operations), while §5 explicitly warns against turning balance into a gate before observing a period ("the volatile-half mistake"). Moreover, # SECTION D-ANALYSIS (F1, F2, F6) shows Branch E has no intake, variation ledger, or assay yet—so there is no Branch E engine to throttle beyond novelty_slots=2.
External practice: [FROM WEB] SRE alerting practice stresses tuning SLIs for precision over an observation baseline before coupling them to automated actions/gates, because noisy or volatile low-traffic indicators cause alert fatigue and ignored controls (Google SRE Workbook — Prometheus Alerting, read 2026-11-19[2]; Sensu — Alert Fatigue, read 2026-11-19[3]).
Reversibility & claim (L1/L2): Keeping balance.py print-only is fully reversible; setting non-zero budget floors in config is reversible; gating autonomously on uncalibrated readings risks silently halting repair or exploration. Observational floors make the smallest defensible claim: prevent single-dept starvation without pretending we know the optimal Agape/Eros split.
Laws (L3): Preserves Law 7 (budget keys bound in BYLAWS) and decisions.py non-blocking safety design (# SECTION A-STATE).
Defect-class trade (L6): Non-zero floors reduce bottleneck starvation (oss-growth blocking scheduled work); keeping balance.py print-only avoids adding a false-red bottleneck while leaving the integration gap between the two drives open until Branch E (G0, Assay) is actually built.
Reasoning gap: Zero measured readings from balance.py exist in the pack, three of the "six ceilings in service.py" + [lanes] defaults are unspecified, and choosing any floor/ratio rule today rests directly on [UNCONFIRMED] E6 rows (chokepoint queue depths and 31/32 unmeasured unit outcomes)—making specific numeric thresholds a preference. Settled by: logging balance.py's four readings alongside E6 queue depths and unit outcomes over N heartbeat ticks.
Confidence: High on keeping balance.py non-gating now; Low on exact [budget] floor numbers until E6 baselines exist.
R3 · B7 — Ratify AD-007 superseding AD-006?
Recommendation: Conditional ratification: approve superseding AD-006 only after the Chair reviews and accepts AD-007's concrete text, binding, and falsifier (not present in this pack); reject minting a placeholder AD-007 solely to clear the linter. If AD-006's thesis is obsolete with no replacement needed, add a narrow genome withdrawal/tombstone mechanism rather than inventing active doctrine.
Reasoning:
# SECTION B-EVIDENCE (E1 [LIVE]) shows ad.bound on AD-006 is the sole error (1 error, 105 warnings) making holon lint --strict fail. # SECTION E-ASK (R3) notes records.mode is immutable, rec supersede --by AD-007 fails because AD-007 does not exist, and genome ad mints with Status: Active—so minting equals ratification. # SECTION F-ANALYSIS (§14.3 R2, §14.5) pairs B7 with D6 so lint --strict reaches 0 errors.
Reversibility & claim (L1/L2): Because records.mode is immutable, minting AD-007 is an append-only one-way record door—it cannot be edited later, only superseded again by AD-008. Clearing the lint error only needs AD-006 non-active; ratifying AD-007 makes a much larger claim that AD-007's architectural thesis and falsifier are valid.
Laws (L3): Preserves ad.bound, Law 7 (bindings), and record immutability (# SECTION F-ANALYSIS §14.2).
Defect-class trade (L6): Closes the integration gap blocking CI green status, at the risk of adding fragmentation/drift (rubber-stamped AD doctrine) if minted without reading AD-007's falsifier, or adding a small tooling change in vendored genome.py (# SECTION A-STATE warns against in-tree edits to holon/vendor/genome.py) if withdrawal-without-replacement is built.
Reasoning gap: Not in evidence: neither AD-006's full claim ("four axes + three-process thesis") nor AD-007's proposed content, binding, or falsifier is included in the pack. Settled by: presenting the full draft of AD-007 (with its ad.bound binding/falsifier) alongside AD-006 for Chair review.
Confidence: High on conditioning ratification on inspecting AD-007; Low on endorsing AD-007's substance without seeing it.
R4 · D6 — What does --strict mean?
Recommendation: Define --strict as "zero errors AND zero warnings on the universal kernel scope" (preserving AGENTS.md's standard), enforced immediately in CI only together with resolving AD-006 (R3), fixing the 12 non-overlay warnings outside docs/design/ (E1 [LIVE]), and removing/scoping the 93 historical overlay warnings (R15). Reject weakening --strict to ignore warnings globally.
Reasoning:
# SECTION B-EVIDENCE (E1 [LIVE]) shows 1 error / 105 warnings on a pristine archive, of which 93 belong to operator-overlay content AGENTS.md forbids editing (# SECTION E-ASK R4, # SECTION F-ANALYSIS §14.2), leaving 12 real warnings outside docs/design/ (genome.W006 ×5, genome.W014 ×5, two plan-topic pairs). Leaving --strict broken on untouchable history trains contributors to ignore it (# SECTION F-ANALYSIS §14.5 R2 falsifier).
External practice: [FROM WEB] Mature lint migrations baseline or isolate legacy findings explicitly rather than disabling warning enforcement on active code, preserving a deterministic zero-warning gate on active paths (ESLint Legacy Baseline Issue #280, read 2026-11-19[4]; --max-warnings 0 CI pattern, read 2026-11-19[5]).
Reversibility & claim (L1/L2): Relaxing --strict to ignore warnings is socially a one-way door (hard to re-tighten later; # SECTION G-LENSES L1: "changes what every future green means"). Scoped zero-tolerance claims "every universal kernel file and active spec passes zero errors and zero warnings."
Laws (L3): Preserves AGENTS.md's --strict integrity promise, Law 10 (universal kernel vs overlay boundary), and record immutability.
Defect-class trade (L6): Eliminates the integration gap of a non-blocking/untrusted gate; requires upfront cleanup of the 12 universal warnings + R15 separation (or adds a scope-boundary rule if overlay files remain in-repo).
Reasoning gap: The pack does not explain why E3's 16 pack_imports warnings did not appear in E1's 105 warnings, whether the 12 warnings outside docs/design/ are true defects or tool noise, or whether CI executes lint --strict today (not in evidence). Settled by: comparing lint.py --strict pack selection against E3 and inspecting the 12 non-docs/design/ warnings + CI config.
Confidence: High on scoped zero-tolerance; Medium on exact transition path until pack_imports vs --strict inclusion is verified.
R5 · D3 — Do record.* findings fail --strict on an overlay?
Recommendation: No — record.* (record.status, record.topic) must NOT fail --strict on an operator overlay for pre-project-genome or historical records (report as informational/advisory, or gate record.status only on newly created / frontmatter-bearing post-adoption records).
Reasoning:
# SECTION E-ASK (R5) and # SECTION F-ANALYSIS (§14.6 D3) report that 58 of the 64 record.status warnings (E1 [LIVE]) have no frontmatter because they predate project-genome, plus 6 off-vocabulary statuses and 7 record.topic warnings (historical dated records answering the same question). Because AGENTS.md forbids editing past a record's status line (# SECTION E-ASK R4), failing --strict on immutable pre-tool overlay history guarantees a permanently red gate ("the gate nobody reads").
Reversibility & claim (L1/L2): Easily reversible in lint.py. Exempting pre-tool/overlay history claims only "past un-frontmattered history is not retroactively schema-checked," without excusing schema drift in new universal specs.
Laws (L3): Preserves the overlay immutability rule and Law 10 (overlay vs universal kernel separation).
Defect-class trade (L6): Eliminates chronic noise/redundancy (64+7 unfixable findings masking real errors); adds minor fragmentation between legacy-exempt overlay records and strictly checked universal/new records (mitigated by checking frontmatter presence or an explicit adoption cutoff date).
Reasoning gap: Not in evidence: the project-genome adoption date, what the 6 off-vocabulary record.status entries contain, and whether any live $HOLON_HOME overlay workflow runs holon lint --strict (E7 omits live instance state). Settled by: inspecting the 6 off-vocabulary records, dating the 58 records, and checking overlay hooks/scripts.
Confidence: High (structural incompatibility with immutable history is established by E1 [LIVE] and AGENTS.md).
R6 · D4 — Do census and redundancy belong on the heartbeat?
Recommendation: No — do not run static census and redundancy checks on the 2-minute runtime heartbeat. Put static class/code census and redundancy on CI / post-commit or a daily doctor sweep; consider heartbeat scheduling only for live $HOLON_HOME orphan checks after confirming why census was disabled and verifying queue/hash-chain load.
Reasoning:
# SECTION E-ASK (R6) reports census is a 1.33 s walk [PRIOR] and is "deliberately off", while redundancy has no scheduled reader. # SECTION A-STATE states the heartbeat runs every 2 minutes, and # SECTION D-ANALYSIS (F2) notes 9 of 11 heartbeat loops are already Branch I integrity loops (incidents, guards, doctor, etc.). Running a static codebase census every 120 s when code changes only at commits wastes ~720 identical walks/day and, if findings emit incidents into work.db, serializes onto Work._set's hash chain (# SECTION A-STATE). # SECTION F-ANALYSIS (§14.3 R5) already defers census behind R1–R4.
Reversibility & claim (L1/L2): Config/scheduler toggle is easy to reverse, though recurring duplicate incidents written to work.db stay in the append-only hash chain. Daily/on-change cadence claims "orphans are caught within a day/commit" rather than claiming minute-by-minute structural mutation.
Laws (L3): Protects Law 3/4 hash-chain serialization headroom and respects lint (artifact check) vs doctor (live state) in # SECTION A-STATE.
Defect-class trade (L6): Putting census/redundancy on CI/daily doctor closes the integration gap (unscheduled redundancy reader) without adding redundancy (overlapping the 15 unmeasured service.py::triggers loops) or a hash-chain/incident bottleneck that a 2-minute loop risks.
Reasoning gap: The pack does not state why census was "deliberately off," whether census walks repo code vs live $HOLON_HOME, or the runtime of the redundancy check. Also depends on [UNCONFIRMED] E6 rows (incident queue depth, 15 triggers loop redundancy, hash chain write cost). Settled by: inspecting census/redundancy source + git history for why it was disabled, timing redundancy, and measuring E6 incident queue depth & hash-chain latency.
Confidence: Medium-High (high on keeping static code checks off a 2-min runtime heartbeat; medium pending the unknown reason census was disabled).
R7 · D5 / R3 — Must a migration require an explicit step rather than riding on DB open?
Recommendation: Yes — forbid db.py connect() from migrating on DB open; require an explicit holon migrate (plus explicit holon init inside cold-start setup) and fail fast on schema-version mismatch. Pair this with (a) an automatic pre-migration snapshot via integrity/backup.py, and (b) a lint / migration test checking vocab.py ↔ SQL CHECK parity.
Reasoning:
# SECTION E-ASK (R7) documents the 2026-11-18 live outage: migration 0032 rode in before its vocab.py update, allowing any writable kernel process over $HOLON_HOME to auto-upgrade work.db and break every kernel call for hours. # SECTION F-ANALYSIS (§14.3 R3, §14.5) sets "no SQLite connect path can migrate" as a hard prerequisite for R5 (holon onboard). Note also that explicit migrate stops accidental/implicit upgrades from uncoordinated processes, while vocab.py↔DDL parity checks are still needed to catch a mismatched 0032 before applying it.
External practice: [FROM WEB] Embedded SQLite schema guidance treats PRAGMA user_version as a strict compatibility contract: coordinate migrations through one designated migration step inside BEGIN IMMEDIATE transactions, and fail fast with a clear error whenever code and DB versions diverge (Embedded SQLite Schema Versioning, read 2026-11-19)[6].
Reversibility & claim (L1/L2): True one-way door in failure mode: implicit DDL on DB open causes irreversible live-DB schema mutation under Law 6 ("an edited applied migration fails lint"), whereas requiring explicit migrate is easily reversible in code. Smaller claim: DB open is strictly schema-read-safe.
Laws (L3): Preserves Law 6 (append-only migrations), reinforces Law 3 (stops non-orchestrator processes from stealth-writing DDL), and supports Law 5 (vocab.py parity). Trades cold-start convenience (# SECTION G-LENSES L3).
Defect-class trade (L6): Closes a severe integration gap (uncoordinated code/DB drift); adds an intentional operational seam (holon init / holon migrate step) that tests and holon onboard must invoke explicitly (# SECTION F-ANALYSIS §14.5 R3 falsifier).
Reasoning gap: The pack does not show whether backup.py already runs automatically around migrations, whether lint's schema pack already parses SQL CHECK constraints against vocab.py, or how many test fixtures depend on implicit migration on connect(). Settled by: auditing db.connect() callers and running the test suite with auto-migration disabled.
Confidence: High (confirmed live outage + explicit Law 6 constraint).
R8 · B8 — Does the kernel's --supervisor keep a shell?
Recommendation: No — drop shell=True immediately. Replace with shell=False and an explicit argv list / structured allowlisted command dispatch matching the fix already deployed on the dashboard side.
Reasoning:
# SECTION E-ASK (R8) confirms --supervisor conformance still uses shell=True, exposing an arbitrary shell execution path, even though the dashboard side already closed the identical vulnerability class. # SECTION F-ANALYSIS (§14.3 R3, §14.5) makes "no supervisor path can shell" a prerequisite for holon onboard.
External practice: [FROM WEB] CWE-78 / CISA Secure-by-Design guidance and Python's official subprocess documentation require shell=False with sequence (list) arguments so commands pass directly to OS exec without /bin/sh -c metacharacter interpretation (CWE-78 MITRE, read 2026-11-19[7]; CISA OS Command Injection Alert, read 2026-11-19[8]; Python subprocess docs, read 2026-11-19[9]; CodeGym shell=False comparison, read 2026-11-19[10]).
Reversibility & claim (L1/L2): One-way door in failure mode: an arbitrary-shell exploit/mishap can cause irreversible damage to $HOLON_HOME or host state. Dropping shell=True claims only that --supervisor does not spawn an OS shell; full isolation still depends on §14.3 R1 cross-seam runner/broker tests (E7).
Laws (L3): Protects isolation.py's trust boundary (# SECTION A-STATE), aligns with Law 8 (explicit Chair-owned command registry rather than arbitrary shell strings), and requires Law 9 (tests-first for security changes).
Defect-class trade (L6): Closes a security integration gap and fragmentation between dashboard and kernel command paths; adds a small adapter-contract update if any conformance fixture currently passes raw shell strings rather than argv lists.
Reasoning gap: Not in evidence: exact --supervisor command payloads and whether any harness adapter legitimately relies on shell pipelines/redirects. Settled by: auditing all --supervisor call sites and conformance.py specs under shell=False + argv.
Confidence: High (asymmetric security risk + dashboard precedent already proven).
R9 · B9 — Is holon.toml governance the instance's or the kernel's?
Recommendation: Split governance explicitly by layer (named alternative to a pure binary owner): the instance ($HOLON_HOME/holon.toml) owns the file and operational policy values; the kernel owns the config schema, valid key bindings (Law 7), safe defaults, and non-overridable safety invariants. If a single owner must be recorded for holon.toml itself, assign holon.toml to the instance under kernel-enforced schema validation.
Reasoning:
# SECTION A-STATE defines Holon as a kernel "that ships no state" running an organization inside $HOLON_HOME, while # SECTION D-ANALYSIS (F2, F4, F7) shows holon.toml holds instance-specific names and tuning ([healing] incident_dept, [budget], [memory] review_days). Yet # SECTION E-ASK (R9) observes both sides read the file with undeclared ownership, blocking holon onboard (# SECTION F-ANALYSIS §14.3 R3 → R5).
External practice: [FROM WEB] Standard vendor-vs-admin layering (e.g., systemd / UAPI hierarchy) separates immutable kernel/vendor defaults from local /etc or instance overrides, letting the software enforce schema and invariants while the instance overrides operational values (systemd configuration precedence, read 2026-11-19[11]; UAPI.9 Hierarchy, read 2026-11-19[12]).
Reversibility & claim (L1/L2): Moderate reversibility: once holon onboard generates $HOLON_HOME/holon.toml and instances customize it, changing path or precedence requires migration logic. Smaller claim: kernel validates keys/bounds; instance chooses policy values within bounds.
Laws (L3): Preserves ARCHITECTURE.md's stateless kernel rule, Law 7 (config.name / BYLAWS key binding), and Law 10 (universal kernel vs instance/overlay).
Defect-class trade (L6): Eliminates fragmentation (dual/ambiguous ownership) and unblocks holon onboard (integration gap); adds a lightweight merge/validation layer (kernel defaults + $HOLON_HOME/holon.toml override) rather than duplicating config files.
Reasoning gap: Not in evidence: where holon.toml currently sits on disk (repo root vs $HOLON_HOME), the full list of keys in holon.toml, and which keys represent non-negotiable kernel invariants vs instance policy. Settled by: inventorying every holon.toml reader and key in holon/ and classifying each key as kernel-invariant vs instance-tunable.
Confidence: High on layered instance-file / kernel-schema ownership; Medium on key-by-key boundary pending the key inventory.
R10–R12 · H27 — What is holon onboard's genesis? (three decisions: B10, B11, B12)
Recommendation: Not in evidence — defer substantive rulings on R10, R11, and R12 (B10–B12) until the H27 specification and the three named decision options are supplied; additionally, gate implementation behind §14.3 R1 (cross-seam tests) and §14.3 R3 (R7, R8, R9).
Reasoning:
# SECTION E-ASK (R10–R12) refers to "the three named decisions" (H27), # SECTION B-EVIDENCE (E5) lists H27 = the Chair's, and # SECTION F-ANALYSIS (§14.3, §14.6) labels them B10–B12 and explicitly places them in §14 R5, conditional on R1–R3 (cross-seam tests, clean gate, explicit migrations, shell=False, and holon.toml ownership).
Audit finding: Neither the H27 design record nor the text/options of B10, B11, or B12 appear anywhere in the pack. Moreover, E-ASK claims "every step derives from live state" for a "cold start" command—an internal tension that cannot be audited without H27. Guessing what B10–B12 ask would violate the audit contract.
Reversibility & claim (L1/L2): Cold-start genesis decisions are high-friction once organizations bootstrap on them. Deferring protects against premature lock-in before R7–R9 settle the underlying DB/config contracts.
Laws (L3): Cannot evaluate Law 3/5/7/8 compliance without H27's steps; sequencing behind §14.3 R1/R3 preserves Law 9 (tests first on security/drivers) and Law 6 (explicit schema init).
Defect-class trade (L6): Prematurely shipping holon onboard before R7/R9 would harden integration gaps (implicit migrations, ambiguous holon.toml ownership) into every fresh instance.
Reasoning gap: Total absence of H27 and B10–B12 definitions (not in evidence). Settled by: supplying the H27 record naming the exact three questions and candidate options for B10, B11, and B12.
Confidence: High on "not in evidence" and on conditioning execution on §14.3 R1–R3.
R13 · H11 residue — Bind an employee to jcode
Recommendation: Defer live production employee binding (H11) until §14.3 R1 real cross-seam tests (isolation.py → real runner, kernel → real broker) and end-to-end jcode conformance pass; then bind one operator-selected canary employee in $HOLON_HOME and instrument its outcome rate.
Reasoning:
# SECTION E-ASK (R13) confirms two run-token stdio MCP tests pass, while no employee is bound in $HOLON_HOME. However, E7 warns that real runner/broker/adapter cross-seam tests do not exist, E6 shows 31 of 32 units have [UNCONFIRMED] outcomes (and the one measured unit had 704 failed of 1,103 rows, [LIVE]), and # SECTION F-ANALYSIS (§14.3 R6) classifies H11's operator half as low-priority tail blocking nothing upstream.
Reversibility & claim (L1/L2): Unbinding an employee in $HOLON_HOME is reversible, though failed runs write permanent rows onto work.db's hash chain. Deferring claims only "passing two run-token unit tests is not yet end-to-end execution proof."
Laws (L3): Preserves Law 2 (jcode stays inside adapters/ + $HOLON_HOME, never in holon/) and Law 10 (hiring is operator/instance authority, E5: H11 = an operator hire).
Defect-class trade (L6): Binding immediately before §14.3 R1 reduces a telemetry integration gap by risking an unmonitored failure bottleneck; validating the runner/broker cross-seam first resolves the gap safely.
Reasoning gap: Not in evidence: whether jcode currently passes conformance.py against a real runner/broker, and which department/workload H11 serves (E7 omits live instance roster). Settled by: executing conformance.py + a real cross-seam test run (§14.3 R1) for adapters/jcode and confirming $HOLON_HOME staffing need.
Confidence: High on conditioning production binding on §14.3 R1 cross-seam verification.
R14 · H22 — The browser charter contradicts its own manifest
Recommendation: Not in evidence which document is authoritative; assign resolution to the Chair / instance owner (not a kernel maintainer) to inspect $HOLON_HOME/bylaws/units/browser.toml against the browser charter and reconcile one to the other, low priority (§14.3 R6 tail).
Reasoning:
# SECTION E-ASK (R14) states only category = "surface", tier = "core" from $HOLON_HOME/bylaws/units/browser.toml and notes maintainers deliberately left it to the instance. # SECTION B-EVIDENCE (E5) classifies H22 = an instance law, and # SECTION F-ANALYSIS (§14.3 R6) confirms it blocks nothing upstream.
Reversibility & claim (L1/L2): Reversible instance-local doc/TOML edit. Delegating to the instance owner preserves maintainer neutrality over $HOLON_HOME instance law.
Laws (L3): Preserves Law 7 (BYLAWS consistency) and Law 10 / # SECTION A-STATE boundary (maintainers govern kernel, Chair governs $HOLON_HOME instance law).
Defect-class trade (L6): Reconciling removes intra-unit fragmentation (charter vs manifest) without adding any kernel seam or maintainer coupling.
Reasoning gap: Not in evidence: neither the browser charter text nor the rest of browser.toml (nor what surface/core imply in bylaws) is in the pack. Settled by: diffing the browser charter against $HOLON_HOME/bylaws/units/browser.toml.
Confidence: High on "not in evidence" for direction of edit and on Chair-only ownership.
R15 — What happens to the 93 overlay-content warnings?
Recommendation: Option 1 — move the operator-assigned dated records out of the universal repo into the operator's overlay tree wholesale (retaining only canonical universal kernel specs—clean of scrub.home and properly frontmattered—with checked inbound links). Reject Option 2 (keep 93 permanent warnings) and reject Option 3 (exclude docs/design/ from --strict).
Reasoning:
# SECTION B-EVIDENCE (E1 [LIVE]) breaks down the 93 warnings inside docs/design/: record.status 64 (58 missing frontmatter, 6 off-vocab), scrub.home 11 (operator tooling paths), genome.W014/W006 11, record.topic 7. Option 3 ("amend the scrub's scope to exclude docs/design/") fails two audits: (a) scrub.home is only 11 of 93 warnings, and (b) excluding all lint packs on docs/design/ also blinds --strict on active universal kernel design docs living in docs/design/ (such as 2026-11-18-the-two-drives-in-tandem.md and 2026-11-19-outline-plan-remaining-gaps.md in this pack!) and lets personal paths (scrub.home) leak into public commits. Option 1 aligns physical repo layout with AGENTS.md ownership (# SECTION F-ANALYSIS §14.6 D3).
Reversibility & claim (L1/L2): File moves affect git paths and cross-references (ref pack), requiring a pre-move link audit; Option 3 is easy to tweak in lint.py but permanently weakens scrub.home hygiene. Option 1 defends the clean claim: the universal repo holds only universal artifacts.
Laws (L3): Simultaneously honors AGENTS.md's "zero errors and zero warnings" (--strict), "never edited past its status line", and Law 10 (separating universal repo from operator overlay).
Defect-class trade (L6): Eliminates fragmentation (operator history sitting inside the universal repo) and restores the broken CI gate (integration gap) without creating a permanent lint-exemption seam inside docs/design/.
Reasoning gap: Not in evidence: a file-by-file inventory distinguishing historical overlay records from universal kernel design docs in docs/design/ (notably the 2026-10-20 A-side boundary record cited in AGENTS.md Law 10), inbound ref links, and whether the target overlay destination path/repo is ready. Settled by: mapping every docs/design/ file's owner and running ref link checks before moving.
Confidence: High on Option 1 over Options 2 and 3; Medium on exact file split pending the docs/design/ inventory.
R16 · A3 — Does the dream engine run?
Recommendation: No — keep holon dream disabled (enabled = false, auto_commit = false) and do not schedule it while its report has no reader. Either keep it explicitly gated off behind its feature switch or close/archive it if no consumer (H19 or Chair review) is scheduled.
Reasoning:
# SECTION E-ASK (R16) confirms holon dream defaults enabled = false, auto_commit = false, and its six-tab reader surface is "deferred by design", leaving zero consumers for its output. Meanwhile # SECTION D-ANALYSIS (F4 [LIVE]) shows memory.db already holds 2,374 items of which 1,795 (76%) have never been recalled (uses=0) and only 43 (1.8%) were ever retired. Generating additional unread proposals worsens unconsumed accumulation.
Reversibility & claim (L1/L2): Keeping enabled = false is trivially reversible. Turning it on claims unattended proposals add value without any feedback/reading loop.
Laws (L3): Prevents unconsumed automated writes/artifacts (supporting Law 3 discipline and D-ANALYSIS anti-accretion invariant).
Defect-class trade (L6): Avoids redundancy (unread proposals piling up alongside 1,795 unread memory items) and human-attention bottleneck; acknowledges the existing integration gap (producer built before its consumer) safely by keeping the producer turned off.
Reasoning gap: Not in evidence: what target store/file holon dream writes proposals to, whether any live $HOLON_HOME overrides enabled = true (E7), and whether H19 ("the DSH console", E5) is the deferred six-tab surface. Settled by: inspecting holon dream's write target and checking live instance config.
Confidence: High (zero consumer + 76% unread memory baseline [LIVE]).
One-Way Door Ranking (L1: Cost-of-Being-Wrong × Difficulty-of-Undo)
Rank	Ruling	Door Class	Why (asymmetry of error vs undo)
1	R7 · D5/R3 (Explicit DB migrations)	True one-way door	Auto-migrate on connect() irreversibly mutates live SQLite DDL under Law 6 (already caused the 0032 outage); disabling implicit migrate is easily reversible.
2	R8 · B8 (--supervisor shell=True)	One-way failure door	shell=True exposes arbitrary OS command execution across a remote trust boundary (CWE-78) whose blast radius cannot be undone; dropping it is clean.
3	R3 · B7 (Ratify AD-007 vs AD-006)	One-way ledger door	records.mode is immutable; genome ad mints Active doctrine permanently into an append-only ledger (only future supersession can override).
4	R15 (93 overlay warnings disposition)	High-friction structural door	Moving files alters git paths and ref links; excluding docs/design/ creates a blind spot where personal paths (scrub.home) leak into public commits.
5	R4 · D6 (--strict contract)	High governance door	Weakening --strict to ignore warnings is practically irreversible culturally ("changes what every future green means").
6	R9 · B9 (holon.toml governance)	Medium-high structural door	Once holon onboard and live $HOLON_HOME instances anchor on config location/precedence, moving ownership requires instance migration.
7	R10–R12 · H27 (holon onboard genesis, 3 decisions)	Medium-high bootstrap door	Locks cold-start $HOLON_HOME layout/state; currently not in evidence (B10–B12 unquoted) and blocked behind §14.3 R1–R3.
8	R2 · D2 (Arbiter rule / balance.py)	Low if print-only; High if gated	Replacing 0 off-switches with floors is reversible; gating autonomously before E6 observation risks silent starvation.
9	R1 · D1 (Agape→Eros edge)	Low for rename; Medium if auto-wired	Renaming a stage/mechanism is trivial to undo; auto-routing loops without E6 trigger deduplication risks queue feedback storms.
10	R13 · H11 (jcode employee binding)	Low-medium operational door	Unbinding an employee is easy, but untested cross-seam failures pollute work.db's hash-chained audit trail.
11	R16 · A3 (holon dream enabled)	Low if off; Medium if auto-writing	Off-switch is free to flip later; unattended runs bloat unretired artifacts (memory.db retirement is only 1.8% [LIVE]).
12	R6 · D4 (Census/redundancy heartbeat)	Low-medium scheduler door	Toggle is trivial, unless 2-minute polling spams work.db incidents onto the hash chain.
13	R5 · D3 (record.* on overlays)	Low (two-way door)	Localized severity/cutoff rule in lint.py, cleanly reversible without touching stored history.
14	R14 · H22 (Browser charter vs manifest)	Lowest (two-way door)	Local instance-law reconciliation in $HOLON_HOME; blocks nothing upstream (§14.3 R6).
The three rulings that matter most, and why those three
R7 (D5 / R3 — Require explicit DB migrations rather than migrating on DB open): This is the highest-severity production-safety one-way door in the pack. Implicit migration on db.connect() already caused a multi-hour full-kernel outage on 2026-11-18 (0032), violates safe schema-vs-code version gating, and blocks §14.3 R3 and holon onboard (R10–R12). The Chair cannot safely defer preventing the next uncoordinated-commit outage.
R8 (B8 — Drop shell=True in kernel --supervisor): While the dashboard side already closed its equivalent trap, the kernel's Chair-owned remote path still leaves arbitrary OS command execution (shell=True, CWE-78) open across an untested trust boundary (E7). Like R7, its failure mode is irreversible and it gates §14.3 R3.
R4 (D6 — Define --strict semantics as scoped zero-errors-zero-warnings): Today "the gate is green" has no credible meaning (1 error / 105 warnings, 93 untouchable overlay history, 12 real non-overlay warnings, plus unresolved ambiguity over pack_imports in E1 vs E3). Settling R4 sets the verification contract that immediately governs R3 (AD-007), R5 (record.*), and R15 (93 overlay warnings), making CI enforcement truthful before any new capabilities (R10–R12, R1, R2) are built on top.
Sources
help
scribd.com
sre.google
sensu.io
github.com
dev.to
oneuptime.com
mitre.org
cisa.gov
python.org
codegym.cc
archlinux.org
uapi-group.org
Google Search Suggestions
Display of Search Suggestions is required when using Grounding with Google Search. Learn more
"schema_migrations" OR "PRAGMA user_version" SQLite startup fail fast vs auto-migrate
SRE error budget alert fatigue shadow mode dry run before gating
"MAPE-K" self-healing self-evolution feedback loop coupling autonomic computing
CI linter strict mode legacy code baseline suppress warnings vs zero warnings
Python subprocess shell=True CWE-78 command injection OWASP
Python subprocess.run shell=False list arguments documentation
"XDG Base Directory" OR "systemd" vendor defaults vs local instance configuration ownership

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Holon Kernel Ruling Analysis

76,491  tokens

 Model 8:00 PM Thoughts 

Expand to view model thoughts

**Scope confirmation:** This audit addresses **Stack A (the Holon kernel)** (holon/core/, holon/execution/, holon/capabilities/, holon/integrity/, adapters/, and $HOLON_HOME) per # SECTION A-STATE and Law 10 (# SECTION C-LAW).

**Cross-pack audit baseline (claims audited before advising):**

- **Law enforcement is partly unverified:** # SECTION C-LAW lists 10 laws, yet # SECTION B-EVIDENCE (E6) references "laws 1–7 and 11" (undefined Law 11), states **no law→mechanism map exists ([UNCONFIRMED])**, confirms Law 9 (tests first) has no automated check, and Law 4 explicitly exempts Work.replan.
- **Lint pack counts conflict across the pack:** docs/ARCHITECTURE.md (# SECTION A-STATE) cites **12** lint packs and a 2026-11-19 fix leaving 2 module-scope reverse import edges; # SECTION D-ANALYSIS (F2) cites **20** lint packs; E3 ([LIVE]) still reports **16** pack_imports warnings (1 cycle + 15 reverse edges); yet E1 ([LIVE], pristine git archive HEAD) sums to **105** warnings (64+11+11+7+12) with **zero** import.* warnings—meaning pack_imports is either omitted from --strict or E1 and E3 measured different configurations.
- **Test baseline is red and lacks seam coverage:** E4 ([PRIOR 2026-11-19]) records 4 failures + 1 error in 1,902 tests, and E7 confirms zero cross-seam tests exist behind holon/execution/'s 14,366 authored lines (55.1% of codebase, # SECTION F-ANALYSIS §14.3).

---

### R1 · D1 — Where does the Agape→Eros edge land?

1. **Recommendation:** **Not fully in evidence as framed; split into two moves:** (a) **align the misnamed mechanism's name/verb in vocab.py now** (low-cost vocabulary fix), and (b) **defer automated repair → variation routing (W2.1/W2.2)** until G0 is verified against vocab.py and the E6 loop/queue baselines are measured.
1. **Reasoning:**

  - # SECTION D-ANALYSIS (F1–F3, F8) establishes zero coupling objects (Record Manifest, Differentia, Assay, Graft have 0 hits in holon/), zero coupling edges, and states G0 (retro/repair split) is unbuilt as of 2026-11-18. Yet # SECTION E-ASK (R1, 2026-11-19) asserts repair opens on recurring integrity findings and variation receives candidate improvements (note: variation is absent from the prompt's stated work graph). # SECTION F-ANALYSIS (§14.6 D1) explicitly states D1 waits on §14 R4 (E6) denominators.
  - **External practice:** [FROM WEB] Formal verification of interacting MAPE-K autonomic loops warns that coupling fast reactive recovery (repair) directly to structural adaptation (variation) without loop-interference checks risks oscillation and metastable failures (Arcaini et al. 2015; Huang et al. 2022, cited in LLMs in Autonomic Computing Systems, read 2026-11-19)[1].
  - **Reversibility & claim (L1/L2):** Renaming a mechanism is easily reversible and claims only name-to-verb consistency (# SECTION G-LENSES L1). Automated cross-loop routing claims recurring integrity faults represent safe, non-duplicate evolution candidates.
  - **Laws (L3):** Preserves Law 5 (vocab.py owns enums), Law 7 (terms bind in INTENT/BYLAWS), and Law 9 (tests first for graph changes).
  - **Defect-class trade (L6):** Automated routing without deduplication reduces an **integration gap** (Agape never feeds Eros) by risking **redundancy** (duplicating the 15 unmeasured loops in service.py::triggers) and a **bottleneck** (extra tasks on unmeasured queues). Name alignment alone removes **fragmentation** with zero runtime seam added.
1. **Reasoning gap:** The pack **does not name** the "one mechanism" whose name disagrees with its verb, nor define W2.1/W2.2, nor resolve whether G0 and variation actually exist in vocab.py at HEAD. Automated routing would also rest on [UNCONFIRMED] E6 rows (**loop redundancy** across 15 service.py::triggers and **queue depth at the 5 chokepoints**) — choosing a target stage now without those is a **preference**. **Settled by:** inspecting vocab.py + service.py::triggers and running a read-only trigger-overlap and queue-depth sample over N ticks.
1. **Confidence:** **High** on deferring automated wiring; **Low** on specific routing target (W2.1/W2.2 missing from pack). Moves to high once the misnamed mechanism and E6 trigger/queue counts are supplied.

---

### R2 · D2 — What is the arbiter's rule?

1. **Recommendation:** **Two-stage rule:** (a) **keep balance.py (581 lines) observational and non-gating** for an explicit observation period (# SECTION D-ANALYSIS §5 Item 2), and (b) **replace [budget] 0 off-switches (max_running_per_dept = 0, max_runs_per_dept_per_day = 0) with explicit non-zero reserved floors** for repair/scheduled vs exploration (# SECTION D-ANALYSIS §4.1) once baseline ticks of balance.py and E6 queues are observed. **Do not arm Branch E gating (W2.2/W2.3) yet.**
1. **Reasoning:**

  - # SECTION E-ASK (R2) repo

**NOTE: the markdown read above is TRUNCATED** (it returned 4973 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.