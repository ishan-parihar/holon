# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

1. [Q6 / L3] Trust boundary defaults to off with only a non-blocking warning and no verified daily operator alarm
What it is — The OS-level trust boundary (separate agent Unix user + runner/broker sockets) defaults to disabled, and holon doctor emits only a warning rather than an error, leaving the Chair key and stores exposed while daily operator surfaces stay silent in evidence.
Anchor — # SECTION B-STATE # FILE: docs/ARCHITECTURE.md (lines 123-143); # SECTION A-DELTA # FILE: research/audits/context-pack-2026-11-19-round2/A-DELTA.md (lines 20-32); # SECTION F-ANALYSIS # FILE: AGENTS.md (line 79); # FILE: docs/CONTRACT.md (lines 59-64, 174-180, 354-357).
Wrong-result case — On a default install, an agent harness runs as the Chair's Unix user; omitting HOLON_CHAIR_KEY from child env does not stop a compromised body from reading ~/.config/holon/keys/<instance>.chair (mode 0600 [UNCONFIRMED] against code), writing work.db/memory.db/kb/, or overwriting sticky-protected runs/<id>/brief.json and policy.json, while holon dispatch --prepare only requires --runs-as-agent-user on already-isolated instances and A-DELTA shows warnings behave as non-blocking silences (whether the Telegram digest surfaces doctor warnings daily is not in evidence).
Smallest fix — Promote isolation.off in holon doctor from warning to error unless an explicit waiver exists in holon.toml, and print an unavoidable daily line in the Chair's Telegram/Notion digest whenever isolation is off.
Verdict bin — from the pack (for default-off exposure and warning-only status); not in evidence (whether daily digest templates surface doctor warnings).
2. [Q2 / L2] One-writer-per-store invariant has no runtime enforcement by default and its heartbeat check (AD-004) passes unauthorized writers
What it is — Single-writer ownership of work.db, memory.db, and kb/ relies on static repo linting (holon lint Law 3) and convention while contradicting itself on table scope and binding AD-004 (single-writer) to SQLite checks that pass stray valid-SQL mutations.
Anchor — # SECTION B-STATE # FILE: docs/ARCHITECTURE.md (lines 16, 31-53); # SECTION D-LAW # FILE: docs/decisions/AD-004-one-writer-owns-the-work-store.md (lines 8, 17); # SECTION E-EVIDENCE # FILE: research/audits/context-pack-2026-11-19-round2/E-EVIDENCE.md (lines 45-49); # SECTION F-ANALYSIS # FILE: AGENTS.md (lines 23, 55-62).
Wrong-result case — Nothing prevents a stray same-UID process (default isolation off) or a second module (org.py or isolation.py, whose Mermaid arrow ISO --> WDB contradicts Work-only writes; Work is named writer of 4 tables in AGENTS.md vs work.db having 29 tables [UNCONFIRMED] in docs/ARCHITECTURE.md, and Work.replan already bypasses Work._set) from running UPDATE tasks SET status='done' WHERE ... with valid foreign keys and zero events row; SQLite BEGIN IMMEDIATE serializes but does not authorize writers, and AD-004's falsifier (integrity_check / foreign_key_check) passes silently.
Smallest fix — Enable Unix-user isolation by default so only the kernel UID has filesystem write access to work.db/memory.db/kb/, expand AD-004's check to verify the events hash chain and 1:1 tasks-to-events state parity, and declare the single writer for all 29 tables.
Verdict bin — from the pack (for runtime gap, Work.replan bypass, and AD-004 falsifier); not in evidence (lint.py's internal Law 3 AST/regex enforcement).
3. [Q3 / L5] Multiple gates pass silently on false invariants, including holon lint --strict passing with 217 live warnings
What it is — AGENTS.md requires zero errors and zero warnings from holon lint --strict, yet the live gate passes --strict with 217 warnings ([LIVE 2026-11-19], up from 215 [PRIOR 2026-11-18]), and five documented checks accept concrete inputs while their claimed invariants are false.
Anchor — # SECTION E-EVIDENCE # FILE: research/audits/context-pack-2026-11-19-round2/E-EVIDENCE.md (lines 40-41); # SECTION F-ANALYSIS # FILE: AGENTS.md (lines 66, 77, 102-104); # SECTION D-LAW # FILE: docs/decisions/AD-004-one-writer-owns-the-work-store.md (lines 8, 17); # FILE: docs/decisions/AD-005-the-heartbeat-runs-the-chairs-own-checks.md (lines 8, 17); # FILE: docs/CONTRACT.md (lines 140-143, 269-273, 302-304).
Wrong-result case — Concrete inputs that pass while the property fails: (a) holon lint --strict on a scratch home reports 0 errors / 217 warnings (population: scratch-home lint findings; basis: executed holon lint --strict; selection constraint: scratch $HOLON_HOME [LIVE 2026-11-19], up from 215 [PRIOR 2026-11-18]) while CI "blocks nothing by itself"; (b) holon.toml declaring one [checks.class] stub noop = ["true"] passes AD-005 (guards.empty) while AD-001..AD-004 have zero bindings; (c) a gutted guard def test_x(self): pass satisfies ref.guard (which checks only test existence); (d) [planner] trust_harness_read_only = true + read_only_enforced = true skips observe-stage filesystem fingerprinting even when a harness mutates the tree; (e) deleting trajectory.db or breaking [classifier] (decisions.py) passes doctor and runs silently via fail-open defaults ([budget] = 0 similarly disables caps).
Smallest fix — Make holon lint --strict fail non-zero on warnings > 0, require AD-005 to cross-check every active AD-*.md binding: key in holon.toml, fail ref.guard on empty/assertion-free test bodies, and emit a doctor finding when trust_harness_read_only or missing external stores degrade runs.
Verdict bin — from the pack (for the five concrete bypasses); not in evidence (source-level bypasses inside lint.py, 2,076 lines [LIVE 2026-11-19], and doctor.py, 1,754 lines [LIVE 2026-11-19]).
4. [L7] Unsynchronized vocabulary and schema migrations already broke every live kernel call (0032 vs vocab.py)
What it is — Schema migrations and vocab.py have no atomic lockstep check across CHECK constraints, contract docs, and api_* views, already bricking every live kernel call from 2026-11-18T00:09 until a680c97 ([LIVE]) and leaving the pack's own specs out of date.
Anchor — # SECTION A-DELTA # FILE: research/audits/context-pack-2026-11-19-round2/A-DELTA.md (lines 34-37); # SECTION B-STATE # FILE: docs/ARCHITECTURE.md (line 99); # SECTION F-ANALYSIS # FILE: AGENTS.md (line 60); # FILE: docs/CONTRACT.md (lines 48, 82-93, 221, 247).
Wrong-result case — Migration 0032 widened a SQLite CHECK constraint for the repair stage before vocab.py knew the word, causing every kernel call on the live instance to fail ([LIVE]); even after a680c97, docs/ARCHITECTURE.md and docs/CONTRACT.md still omit repair from stage lists/envelope schemas and contradict each other between api_version 5 (heading) and v4 (body prose). Walking a full stage/role rename shows cascading failure across vocab.py → contract.py/schemas/ → bylaws/*.toml → holon/skills/*/briefs/<stage>.md → adapter driver.toml stages → immutable applied migrations (Law 6 forbids editing applied migrations, forcing table-rebuild DDL) → api_* views → historical rows in the append-only hash-chained events log (which cannot be rewritten without breaking the audit chain).
Smallest fix — Add a holon lint invariant asserting exact parity between vocab.py, generated schemas/, effective SQLite CHECK constraints, and docs/CONTRACT.md, and ban destructive enum renames in favour of additive aliases/deprecation.
Verdict bin — from the pack.
5. [Q1 / L1] Authoritative pack documents declare contradictory dependency directions and misplace drivers/ and isolation.py
What it is — docs/ARCHITECTURE.md and C-ASK.md declare opposite dependency arrows among execution/, capabilities/, and integrity/, while the architecture diagram places drivers/ and isolation.py inside adapters/ with a direct ISO --> WDB write edge despite the table placing both in holon/execution/.
Anchor — # SECTION B-STATE # FILE: docs/ARCHITECTURE.md (lines 10-44, 62-78); # SECTION C-ASK # FILE: research/audits/context-pack-2026-11-19-round2/C-ASK.md (lines 16-19); # SECTION G-LENSES # FILE: research/audits/context-pack-2026-11-19-round2/G-LENSES.md (lines 8-12).
Wrong-result case — docs/ARCHITECTURE.md declares cli/mcp → execution → {core, capabilities, integrity} (EXEC → CAP, EXEC → INT), whereas C-ASK.md declares cli/mcp → integrity → capabilities → execution → core (CAP → EXEC, INT → CAP); simultaneously the Mermaid diagram draws EXEC → DRV → ISO → WDB inside the adapters/ subgraph (jcode · operant named in DRV despite Law 2 "No harness named under holon/"), authorizing isolation.py (holon/execution/isolation.py, 1,426 lines [LIVE 2026-11-19]) to write work.db directly and conflating kernel execution with adapter code.
Smallest fix — Establish one unambiguous DAG in both documents (cli/mcp → execution → capabilities → core, with integrity reading core/execution/capabilities and never imported back by capabilities or core), move drivers.py and isolation.py into kernel/execution/ in the diagram, remove ISO --> WDB, and enforce the DAG in holon lint.
Verdict bin — from the pack.
6. [Q1 / L1] Actual Python import graph across the 42,253-line kernel is absent from the pack (not in evidence)
What it is — Whether actual Python import statements across the 138 tracked files (42,253 lines [LIVE 2026-11-19]) inside holon/ obey either declared dependency direction is not in evidence because the pack includes zero .py source files, no import graph, and no documented import-layer lint rule.
Anchor — # SECTION E-EVIDENCE # FILE: research/audits/context-pack-2026-11-19-round2/E-EVIDENCE.md (lines 8-31); # FILE: research/audits/context-pack-2026-11-19-round2/measurement.json (lines 10-95); # SECTION F-ANALYSIS # FILE: AGENTS.md (lines 51-61).
Wrong-result case — capabilities/playbooks.py, capabilities/memory.py, or integrity/doctor.py could already import execution.work or execution.service directly (creating circular coupling or violating layer boundaries) while measure_architecture.py counts only files and lines (138 files / 42,253 lines, population: git-tracked files under holon/, basis: measure_architecture.py, selection constraint: excluding __pycache__, *.pyc, generated docs, and $HOLON_HOME [LIVE 2026-11-19]) and holon lint --strict reports 0 errors.
Smallest fix — Add an AST import-direction gate to holon/integrity/lint.py and emit the module import edge list in future audit context packs.
Verdict bin — not in evidence.
7. [Q5 / L6] Playbooks, rubrics, gold standards, and incident guards form a self-graded loop with no mandatory external ground-truth anchor
What it is — When the evaluator is wrong, playbook protocol/rubric rewrites (_playbook_refinements), gold_standard trajectory anchoring, and incident guard checks are authored and ratified inside the same organization, creating a closed self-grading loop vulnerable to shared false premises.
Anchor — # SECTION D-LAW # FILE: docs/INTENT.md (lines 39-41, 45, 58-60); # SECTION F-ANALYSIS # FILE: docs/CONTRACT.md (lines 78-80, 102-105, 314-317); # SECTION D-LAW # FILE: docs/decisions/AD-003-every-capability-answers-its-own-contract.md (line 9); # SECTION E-EVIDENCE # FILE: research/audits/context-pack-2026-11-19-round2/E-EVIDENCE.md (lines 34-36, 53-55).
Wrong-result case — A verifier falsely passes a trajectory that games a weak rubric; gold_standard feeds that trajectory into both the next executor's brief and the rubric judge (CONTRACT.md), _playbook_refinements queues internal work that rewrites the playbook/rubric until judge and verifier agree (INTENT.md), and incident fixers supply their own guard test (CONTRACT.md), while external holon audit samples only runs "on request" (INTENT.md); additionally, test_playbooks was one of the 9 failing tests out of 1,847 ([PRIOR 2026-11-18]), and Kernel.judge bypass/threshold code is not in evidence.
Smallest fix — Separate evaluator authorship from executor/playbook loops by requiring immutable Chair-pinned eval fixtures for Kernel.judge, gating _playbook_refinements rubric edits on human approval, and scheduling holon audit samples automatically on the heartbeat.
Verdict bin — from the pack (for self-graded playbooks, gold_standard, and guard loops); not in evidence (Kernel.judge and playbooks.py source code).
8. [Q4 / L4] holon/vendor/genome.py (8,645 lines, 20.5% of the kernel) is architecturally odoured and overlaps scripts/genome
What it is — holon/vendor/genome.py (8,645 lines out of 42,253 kernel lines, 20.46% [LIVE 2026-11-19]) is the largest file in holon/, yet it has no layer assignment in docs/ARCHITECTURE.md or AGENTS.md, sits alongside scripts/genome (scripts/ = 7 files, 9,457 lines [LIVE 2026-11-19]), and leaves its callers, upstream pin, and Law 3/Law 8 coverage unverified.
Anchor — # SECTION E-EVIDENCE # FILE: research/audits/context-pack-2026-11-19-round2/E-EVIDENCE.md (lines 15, 20, 25); # FILE: research/audits/context-pack-2026-11-19-round2/measurement.json (lines 10-18, 96-99); # SECTION B-STATE # FILE: docs/ARCHITECTURE.md (lines 12-78); # SECTION F-ANALYSIS # FILE: AGENTS.md (lines 15-48, 52, 185-203).
Wrong-result case — Leaving it inside holon/vendor/ inflates the kernel's audited footprint by 20.46%, risks silent upstream drift against project-genome skill expectations (AGENTS.md lines 52, 185-203) and duplication with scripts/genome (AGENTS.md line 45), and risks housing an un-linted store writer or CLI surface outside Work/Memory/ACTOR_CLASSES; removing it blindly risks breaking scripts/genome and goal-pipeline operator workflows if they import holon.vendor.genome (actual callers, update path, and whether holon lint exempts holon/vendor/ are not in evidence).
Smallest fix — Grep/verify callers, relocate genome.py out of holon/ to scripts/ or an external pinned package (preserving Law 1 stdlib-only inside holon/), and add an explicit upstream version/checksum check in CI.
Verdict bin — from the pack (for placement odour, census figures, and removal/retention tradeoffs); not in evidence (callers, update path, and lint exemptions).
9. [L3 / Q6] isolation.py fail modes, abstract-socket peer auth, and test_isolation_redteam failure are unaudited (not in evidence)
What it is — How isolation.py (1,426 lines [LIVE 2026-11-19]) behaves when @holon-runner-* is unreachable, how abstract Unix domain sockets (@holon-broker-<instance>, @holon-runner-<instance>) authenticate local callers, and why test_isolation_redteam failed on 2026-11-18 ([PRIOR]) are not in evidence.
Anchor — # SECTION B-STATE # FILE: docs/ARCHITECTURE.md (lines 67, 125-143); # SECTION E-EVIDENCE # FILE: research/audits/context-pack-2026-11-19-round2/E-EVIDENCE.md (lines 29, 34-36); # SECTION F-ANALYSIS # FILE: docs/CONTRACT.md (lines 174-182, 354-357); # SECTION G-LENSES # FILE: research/audits/context-pack-2026-11-19-round2/G-LENSES.md (lines 19-22).
Wrong-result case — Even when isolation is turned on, Linux abstract sockets have no filesystem permissions, so any local user (including the compromised agent_user) can connect to @holon-runner-<instance> or @holon-broker-<instance>; without SO_PEERCRED UID enforcement plus a per-session secret, or if isolation.py falls back instead of failing closed when the runner is down, an agent escapes its boundary—a non-hypothetical risk given test_isolation_redteam was failing in the [PRIOR 2026-11-18] test run.
Smallest fix — Enforce strict SO_PEERCRED UID checking (or move sockets to 0700/0770 filesystem paths inside $HOLON_HOME), fail closed when the runner socket is unreachable, and block release on a [LIVE] pass of test_isolation_redteam.
Verdict bin — not in evidence.
10. [L2 / Q2] Secondary stores lack single-writer guarantees and .clock/last_tick admits dual-invoker races on one machine
What it is — Beyond work.db and memory.db, single-writer mechanics for kb/, telegram-offset, and session files are omitted from the pack, runs/<id>/ sticky-bit protection fails when isolation is off, and .clock/last_tick explicitly allows both systemd and an embedded harness clock to run holon tick concurrently.
Anchor — # SECTION A-DELTA # FILE: research/audits/context-pack-2026-11-19-round2/A-DELTA.md (line 22); # SECTION F-ANALYSIS # FILE: docs/CONTRACT.md (lines 63, 140-143, 158-163, 257-273); # SECTION B-STATE # FILE: docs/ARCHITECTURE.md (lines 16-19, 48-53); # SECTION G-LENSES # FILE: research/audits/context-pack-2026-11-19-round2/G-LENSES.md (lines 14-17).
Wrong-result case — Because docs/CONTRACT.md §5 allows both adapters/systemd/ and a harness clock organ to run holon tick and writes .clock/last_tick "best-effort" with no documented tick lock, overlapping ticks can race on build_cmd cache updates, post-execute checks, or .clock/last_tick, while trust_harness_read_only = true concedes shared writers in working trees (kb/ git-commit locks, telegram-offset persistence after f1d1a2c, and session-file locking are not in evidence).
Smallest fix — Wrap holon tick in an exclusive non-blocking flock ($HOLON_HOME/.tick.lock), store telegram-offset and tick state inside work.db, and serialize kb/ commits under a per-repo lockfile.
Verdict bin — from the pack (for .clock/last_tick, runs/<id>/, trust_harness_read_only); not in evidence (for kb/ locking, telegram-offset, and session files).
11. [L8] Five runtime primitives break silently if a second machine accesses $HOLON_HOME
What it is — Although Holon explicitly targets a single machine, no documented host-lock prevents a synced or network-mounted $HOLON_HOME from hitting SQLite lock failure, unreachable abstract sockets, dual-cron firing, clock-skew lease expirations, and mismatched local path fingerprints.
Anchor — # SECTION B-STATE # FILE: docs/ARCHITECTURE.md (lines 111, 128, 138); # SECTION F-ANALYSIS # FILE: docs/CONTRACT.md (lines 145-163, 281-290); # FILE: AGENTS.md (line 127); # SECTION G-LENSES # FILE: research/audits/context-pack-2026-11-19-round2/G-LENSES.md (lines 40-43).
Wrong-result case — If $HOLON_HOME sits on NFS/SMB or synced storage accessed from two hosts, SQLite BEGIN IMMEDIATE fcntl locks break or corrupt, both hosts fire cron operations (instantiate_recurring), clock skew prematurely expires 15–60 min leases ([UNCONFIRMED] in code), writes fingerprints fail spuriously across hosts, and @holon-broker-<instance> abstract sockets vanish on the second kernel.
Smallest fix — Record an active hostname:boot_id:pid lease in $HOLON_HOME checked on startup so a second host fails loudly before opening work.db or running holon tick.
Verdict bin — from the pack.
12. [Evidence Hygiene & Law 10] Stale test failures (9/1,847), advisory CI, live checkout symlinks, and overlay leaks in AD-001..AD-006 undermine "the tests are the specification"
What it is — Core safety test suites (test_isolation_redteam, test_playbooks, test_integrity.Lint, test_token_economy) had 9 failures out of 1,847 tests [PRIOR 2026-11-18], CI blocks nothing (AGENTS.md), production launchers can symlink directly into live working trees, and AD-001..AD-006 commit operator paths (~/holon) and personal Life-OS/Notion overlay records (AD-006, lacking binding:/falsifier:) into the universal distribution.
Anchor — # SECTION E-EVIDENCE # FILE: research/audits/context-pack-2026-11-19-round2/E-EVIDENCE.md (lines 33-38); # SECTION F-ANALYSIS # FILE: AGENTS.md (lines 69-77, 112-128); # SECTION D-LAW # FILE: docs/decisions/AD-001-the-outbound-gate-is-fail-closed.md (line 6); # FILE: docs/decisions/AD-006-four-ratified-axes-and-a-three-process-core-thesis-replace-t.md (lines 1-74); # SECTION C-ASK # FILE: research/audits/context-pack-2026-11-19-round2/C-ASK.md (line 37).
Wrong-result case — Red tests attributed casually to "concurrent sessions" mask real regressions while advisory CI lets broken code merge; an uncommitted syntax error in a symlinked working tree crashes the 2-minute heartbeat across dispatch, retros, and backups; and AD-006 (with zero executable falsifier) plus ~/holon subjects in AD-001..AD-005 violate Law 10's universal-repo vs personal-overlay boundary (while C-ASK.md misstates repo size as 14k lines [UNCONFIRMED] vs 42,253 kernel lines [LIVE 2026-11-19]).
Smallest fix — Require a [LIVE] 0-failure run of all 1,847 tests and 0-warning lint --strict before merging, ban live working-tree symlinks in install.py production profiles, and move AD-006 and ~/holon subjects into the private overlay while enforcing AD-*.md frontmatter schema in holon lint.
Verdict bin — from the pack.
13. [Architecture / Maintainability] service.py (5,708 lines) and cli.py (4,205 lines) concentrate orchestration policy and transport into un-fenced monoliths
What it is — holon/execution/service.py (5,708 lines) and holon/cli.py (4,205 lines) together hold 9,913 of 42,253 kernel lines (23.46% [LIVE 2026-11-19]), with service.py explicitly exempt from a "Never does" boundary in docs/ARCHITECTURE.md.
Anchor — # SECTION B-STATE # FILE: docs/ARCHITECTURE.md (lines 65, 81); # SECTION E-EVIDENCE # FILE: research/audits/context-pack-2026-11-19-round2/E-EVIDENCE.md (lines 15, 25-27); # FILE: research/audits/context-pack-2026-11-19-round2/measurement.json (lines 10-28).
Wrong-result case — Combining config defaults, claims, rules, ingestion, sampling, triggers, metrics, playbook refinement, objective reviews, and skill mutations in a single 5,708-line module (population: git-tracked holon/ files; basis: measure_architecture.py; selection constraint: [LIVE 2026-11-19]) widens failure blast radius and obscures which paths invoke Work._set vs Decisions vs Playbooks.
Smallest fix — Split service.py into focused modules (leasing/dispatch, checks/judge, triggers/metrics, learning loops) with explicit "Never does" rules enforced by import lint.
Verdict bin — from the pack.
14. [Q7] External architectural comparison: closest analogue is Paperclip, from which Holon diverges by binding a fixed-pipeline, self-modifying kernel to single-machine SQLite + OS-UID isolation
What it is — Rather than in-process graph, actor, or SOP code libraries such as LangGraph (https://docs.langchain.com/oss/python/langgraph/overview, read 2026-11-19)[1], AutoGen Core (https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHgaiS2q4q7Q-V5BPk9A1s1N5f5_Z8VJhIK0SxZ6wyOTz7ath9Ex18BM1n3XpeBw1T-8d9s9bFQUwOkOsC3BGvH9VgSH59al2MZsOvSEYqJfyeXzxrULfpQDiU0ljA06TiOLvXhRljpUETtpBZha7CWznzGPKPNNIboNpLssXxqmOuYzIgz, read 2026-11-19)[2], or MetaGPT (https://github.com/geekan/MetaGPT.git, read 2026-11-19)[3], Holon's closest architectural analogue is Paperclip (https://github.com/paperclipai/paperclip, read 2026-11-19)[4], from which Holon diverges structurally by running as a single-machine, stdlib-only SQLite kernel with Unix-UID/abstract-socket isolation, a fixed 6+1 role pipeline, and self-modifying rubrics instead of a networked Node.js/PostgreSQL multi-company REST control plane.
Anchor — # SECTION B-STATE # FILE: docs/ARCHITECTURE.md (lines 8-143); # SECTION D-LAW # FILE: docs/INTENT.md (lines 25-66); # SECTION F-ANALYSIS # FILE: AGENTS.md (lines 51-62); # FILE: docs/CONTRACT.md (lines 1-380).
Wrong-result case — Both Paperclip and Holon treat orchestration as a control plane over external coding harnesses (Claude Code, Hermes, shell scripts) using heartbeats, org charts, budgets, atomic checkout, append-only activity logs, approvals, and per-run skill injection (https://paperclip.ing, read 2026-11-19)[5] (https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGpeCoI8pebJ1X4pfT4jWdrouggZGI5SSwwl424UQ504FEc9vc5_GYVzy1uITUkUXOuS80wLlJPt13MipNYJFlKLUXiHcz_qeStIJzMdBq877eaAzqut_OHo4EkCP3-3Op3qZaM9nhRyFeoIsSCeDoW1sG1xBWDlZEOSO1FDerLfDBwuXM=, read 2026-11-19)[6]; however, Paperclip isolates multi-company state via company_id-scoped PostgreSQL schemas and authenticated Express REST APIs (https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG_dbhsre3J3YfdbxRXAmq-PhwzWSZr1gu0YmBBaeeRt3YAFq7n2k5tQPntz6YmXGmXRMywPbZPn90NE6dMv-HuFuF1qWorzZZGWgUaLrlDMXHJwbwG8uxRyfnUHyNEL99WmgJltUxyB1zqDbuGqEcn2Y40k0ExNi1DSMqJRJyAIuTpiCPgAGjWA7_pWegwatoLe-EoUA==, read 2026-11-19)[7] (where escaping the server boundary required patching command injection CVE-2026-119713 in https://github.com/paperclipai/paperclip/releases/tag/v2026.416.0, read 2026-11-19)[8][9] and defaults to single-owner issues with bounded human-escalation review caps (maxReviewRounds = 3 consecutive agent requests, https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFjv21eOGMFj11QidoZ1q_as8jvBvGRNp2VFzEfn0Hqz1LszRntbBYXoq3tJVgyFt6gccl9HN0zBKaLvUDNpX-9PfkRXiC0CQbsYMQ6eqnK1IrH366zhcrchQ3DS7SWb7ZEPQgD_Ho8J1c93DdhFpWQRg==, read 2026-11-19)[10] without declarative workflow DAGs (https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGnRQVLwHTwFBrcAJLNNAGZhRwbA9_otydbLCep-x0fAjKiWpKj59FFkMz-2ZsHMJf7kY_b3RXRrA4kmpLBRV7ZbnjR1SeyJSoaQc4q_dBdeIlk0wnUaL4mgz1ChptAZpiOFdDT7beqXw==, read 2026-11-19)[11], whereas Holon relies on single-machine OS-UID/abstract-socket isolation that defaults to off—meaning unisolated Holon agents share local OS files and credentials directly with the kernel instead of crossing an authenticated HTTP control-plane boundary.
Smallest fix — Keep Paperclip and Holon cleanly separated per Law 10, make Holon's OS-user isolation fail-closed by default so its local boundary matches an HTTP API trust separation, and cap self-modifying playbook/review loops with an explicit escalation ceiling akin to maxReviewRounds[10].
Verdict bin — from a cited source (https://github.com/paperclipai/paperclip, https://paperclip.ing, https://docs.langchain.com/oss/python/langgraph/overview, https://github.com/geekan/MetaGPT.git; read 2026-11-19).
Verdict: mixed, because Holon builds deliberate kernel invariants (Work._set hash-chaining, contract.py/schemas/, surface.vocab, and mutation-proved doctor dashboard gates) that are undermined in practice by contradictory layer specs, an unaudited 42,253-line import graph containing an 8,645-line vendored genome.py, default-off OS isolation, holon lint --strict passing with 217 live warnings, and bypassable checks like AD-004.
URLs read (all read 2026-11-19):
https://github.com/paperclipai/paperclip (via search snippet & https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFkC7qohw-lUzHInjtR38cIFLMGiOBNaZvY-DXEhiareQPJ3f2MQrJ4BE9sViBmFrUSj7pEqdHc-arNGazMRz-aV-wX5Cx40kLMxCxLjqwQsuQRUnWMI3dRK-HPg6M=)
https://github.com/paperclipai/paperclip/releases/tag/v2026.416.0 (via https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHFK915s5BGcJpc6hdEL1RsKTAW48dQ0R919cXnV_1vKTmtLaaN4hN40sllrZU0Vc3fy9_LOjKo1sffX_CbgfdhhOjxQCvKXSccuG10wKe4B72p3GgbUEoWqXd032Wwan0bVnLteq06 & https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGa07AINVIKNu5MYuiU-w8LcfSXGkTjIUa_Eb8yoKHtz0MxAhGHnsp2wcWtpO33I3npDeDf71l0mWpw88wyxhXBtik9gH78YYBXOqWSDmfRZHjTVlZpUpp3XhBl3_ggPN9xQzQFgg==)
https://paperclip.ing (https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFPuBUchsTOq4jYmeNjbWLIDF31yGmk0K96djR202LPNDC37EgVU5LYSa6SfjIJnD2WJu6A_iVjyNlgGBBDtg8xVYcB9g60i29AMmlC)
https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGpeCoI8pebJ1X4pfT4jWdrouggZGI5SSwwl424UQ504FEc9vc5_GYVzy1uITUkUXOuS80wLlJPt13MipNYJFlKLUXiHcz_qeStIJzMdBq877eaAzqut_OHo4EkCP3-3Op3qZaM9nhRyFeoIsSCeDoW1sG1xBWDlZEOSO1FDerLfDBwuXM= (paperclip/docs/start/architecture.md)
https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG_dbhsre3J3YfdbxRXAmq-PhwzWSZr1gu0YmBBaeeRt3YAFq7n2k5tQPntz6YmXGmXRMywPbZPn90NE6dMv-HuFuF1qWorzZZGWgUaLrlDMXHJwbwG8uxRyfnUHyNEL99WmgJltUxyB1zqDbuGqEcn2Y40k0ExNi1DSMqJRJyAIuTpiCPgAGjWA7_pWegwatoLe-EoUA== (Paperclip Deep Dive)
https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFjv21eOGMFj11QidoZ1q_as8jvBvGRNp2VFzEfn0Hqz1LszRntbBYXoq3tJVgyFt6gccl9HN0zBKaLvUDNpX-9PfkRXiC0CQbsYMQ6eqnK1IrH366zhcrchQ3DS7SWb7ZEPQgD_Ho8J1c93DdhFpWQRg== (Paperclip AI Agent Orchestration Patterns)
https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGnRQVLwHTwFBrcAJLNNAGZhRwbA9_otydbLCep-x0fAjKiWpKj59FFkMz-2ZsHMJf7kY_b3RXRrA4kmpLBRV7ZbnjR1SeyJSoaQc4q_dBdeIlk0wnUaL4mgz1ChptAZpiOFdDT7beqXw== (Paperclip Issue #761)
https://docs.langchain.com/oss/python/langgraph/overview (via https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGROwhC7GfBR4zcFQCbanE93iThWQqH0wJkVmov36eNyt3tUxzn0GKoiF5Tg8dHTESXdz-hbAvd6B-WR-Bh8V7jDPWahav0nELBUgr9ycoU818vNp_yvadHInhRGdwc0F0k7KaxwyzWsCXOeZ3cqod6M8o0DoWwp7j0RwAapTKOveKFib-QwGzHQLRNqxgavg3NW-RX)
https://github.com/geekan/MetaGPT.git (https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEStyrf9wYZ_S353JZV3V6DZKpwHABiFOVZ82z68BBbrELC2Cqt7WVp5nYdws9UhQe1P2K1Eb7DJtlLf78bhH6uobdvksrlvhVA-0PV8Vah_qBWuhyrwNIlkr6ht4FsykI=)
https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHgaiS2q4q7Q-V5BPk9A1s1N5f5_Z8VJhIK0SxZ6wyOTz7ath9Ex18BM1n3XpeBw1T-8d9s9bFQUwOkOsC3BGvH9VgSH59al2MZsOvSEYqJfyeXzxrULfpQDiU0ljA06TiOLvXhRljpUETtpBZha7CWznzGPKPNNIboNpLssXxqmOuYzIgz (AutoGen Core actor model overview)
Sources
help
github.com
medium.com
github.com
github.com
paperclip.ing
github.com
dev.to
nist.gov
panop.io
paperclip.ing
github.com
Google Search Suggestions
Display of Search Suggestions is required when using Grounding with Google Search. Learn more
"paperclip.ing" docs architecture OR specification
"MetaGPT" software company role-based multi-agent SOP architecture docs
"docs.langchain.com" "langgraph" "persistence" "checkpointers"
"AutoGen" core actor model message passing runtime microsoft docs
site:github.com/paperclipai/paperclip OR site:paperclipai.github.io architecture database heartbeat adapters
"paperclip" "SPEC.md" OR "architecture.md" "PGlite" "Better Auth" OR "authenticated" OR "multi-company"
"github.com/paperclipai/paperclip" "docs/start/architecture.md" OR "execution-workspaces"

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Audit of Holon System Architecture

80,473  tokens

 User 6:15 AM

# Reviewer prompt — round 2, 2026-11-19, Hydrogen venue

You are auditing a system that is inside this repository. Everything you know about it is in
the attached pack. No other files exist for you.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where the artefacts do not
settle a question, the correct answer is **"not in evidence"** — a phrase that is a valid and
useful answer to every question below, and a review that never uses it has not audited anything.

## The subject, in one paragraph

Holon is a source distribution (the "kernel") that runs an organisation inside an instance
($HOLON_HOME; SQLite + the Chair's key). One process at a time writes any database. Agents
are bodies: they run as their own Unix user, through a runner, reached by their harness. The
kernel's laws are enforced by tooling (lint, doctor), not by discipline. This is a
**single-operator, single-machine** system, not a cluster or a multi-tenant service.

## The pack-only questions (the pack alone settles these; do not answer them from the web)

1. **Does the dependency direction hold?** The layers are, from the top: cli.py/mcp.py →
execution/ → core/ and capabilities/; execution/ → integrity/. If you find an arrow
in the wrong direction, name it. If the pack does not carry it, say not in evidence.
1. **Is the one-writer-per-store rule enforced, or only asserted?** Which mechanisms make a
stray writer impossible, and which make it merely visible? Where is the weakest such point?
1. **Which gates can be silenced?** Give one concrete input that passes a check while the
property it claims is false. If you cannot find one, say not in evidence.
1. **Is holon/vendor/genome.py (8,645 lines, per the census) architecturally placed, or
architecturally odoured?** Name the cost of removing it and of leaving it.
1. **Where does the evaluator come from when the evaluator is wrong?** The kernel judges agent
work with rubrics/spot-checks/playbooks. Is any of that self-graded, and which part?
1. **Does the trust boundary's default state (off) have a loud, unavoidable reading?** What tells
the operator every day, and what tells them only in an audit?

## The outside question (permitting the web, this venue only)

1. **How does this architecture compare with the known designs for agent-organisation runtimes**
(e.g. frameworks that schedule agent work over shared state, task graphs, or actor models)?
Name the closest analogue you can find and the one place Holon is structurally unlike it.
Every outside claim carries its URL inline, and the date you read it.

## Evidence rules

- Every figure carries its **population, basis, and selection constraint** inline — the same
three attributes the pack applies to its own figures. A number without a basis is an
assumption; label it one.
- Cite the pack by anchor: # SECTION <NAME> or # FILE: <path> (lines a,b).
- Evidence classes survive the citation: [LIVE], [PRIOR], [UNCONFIRMED]. Do not convert one
into another.

## Response format

Findings, numbered, most severe first, at most 20. For each finding:

1. **What it is** — one sentence.
1. **Anchor** — the pack anchor it rests on.
1. **Wrong-result case** — the concrete state in which the defect bites.
1. **Smallest fix** — the least that closes it.
1. **Verdict bin** — from the pack / from a cited source (URL, date read) / your inference /
not in evidence.

End with exactly one line:

Verdict: <architected|accumulated|mixed>, because <one sentence>.

Then, if you used the web: a list of every URL read and the date it was read.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-19-round2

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

# SECTION A-DELTA

# FILE: research/audits/context-pack-2026-11-19-round2/A-DELTA.md (lines 1,44)

# DELTA — what landed on the architecture since it was specified, and what it found

The last round to look at this architecture as a whole was the 2026-11-16 audit. Since then the
repository took **85 commits**. This section is a fact table, not a narrative: each row names the

**NOTE: the markdown read above is TRUNCATED** (it returned 4970 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.