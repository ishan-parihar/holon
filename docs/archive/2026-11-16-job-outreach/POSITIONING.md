# Positioning: grounded project briefs and the marketing/sales schema

**Date:** 2026-11-17
**Author:** delegated analysis session
**Method.** Every claim below was read from a file on disk at the stated line. Where a number
could not be reproduced, it is labelled **UNVERIFIED** rather than quoted. Where two of the
operator's own documents disagree, both are shown and the disagreement is named as a defect,
because a buyer who finds it will discount everything else on the page.

**Scope note.** This document sits in the operator's private overlay
(`holon/docs/design/`). It is a design record, not a published surface. Nothing here was sent
to any employer.

---

# Part A. What the projects actually are

Seven projects are briefed. The selection rule was the one given: agent infrastructure,
developer tools, AI. Four of the seven are load-bearing for a job application; the last three
are included because a buyer who checks one repo will land on them.

## operant

- **What it actually is.** A runtime for AI agents that do real work on a real machine: it
  holds the tools, memory, schedule and permissions in one place so an agent can be pointed at
  a job and left to run it (`operant/docs/ARCHITECTURE.md:13-15`). It is a Rust workspace,
  version 0.3.0, edition 2024 (`docs/ARCHITECTURE.md:7`), organised as an agent loop plus an
  operating layer plus a capability-registration layer (`docs/ARCHITECTURE.md:21-33`).
- **Who it is for.** An engineer or operator who runs agents unattended on their own machine and
  refuses to give up control of the terminal: no telemetry, no account, any OpenAI-compatible
  endpoint (`README.md:53`). Secondarily, a CTO evaluating whether agent runtimes are
  production-shaped at all, because operant is one of very few that states its own limits in
  its architecture doc (`docs/ARCHITECTURE.md:151-152`).
- **The problem it removes.** The "script per task" pattern. One agent that can think, use
  tools and remember replaces a growing pile of one-off scripts, over a long-lived session or a
  scriptable one-shot (`README.md:44`, `README.md:37`).
- **What is genuinely novel or hard, with evidence.** Three things, in descending order of how
  well the docs support them.
  1. *Capability registration that can be undone.* A registering capability gets a handle back
     and unloading unwinds in reverse, so a misbehaving plugin is removed without restarting
     and losing in-flight work (`docs/ARCHITECTURE.md:81-84`). Replacement is all-or-nothing:
     the new version installs only if it initialises, and a counter distinguishes "the version
     I am looking at is the version I registered" from a concurrent swap
     (`docs/ARCHITECTURE.md:86-89`). This is a real distributed-systems concern applied inside
     one process, and it is the part least likely to be cargo-culted.
  2. *Late-binding requirements.* A capability declares what it needs before that thing exists
     and activates when the dependency appears; the doc names the alternative (fixed load order)
     as the cause of agent-system startup fragility (`docs/ARCHITECTURE.md:91-94`).
  3. *Compile-enforced crate boundaries.* `operant-api` holds contracts only, and an
     implementation crate reaching into another implementation crate fails the build rather
     than failing review (`docs/ARCHITECTURE.md:76-79`). Verified: the workspace has exactly
     seven members (`Cargo.toml:4-10`).
- **Maturity: what works today vs what is aspirational.** The doc is explicit, and this is the
  single most valuable sentence in the whole corpus for a buyer:
  > "**Not finished.** It is active development. A green gate is not a production-readiness
  > claim, and this document does not present it as one." (`docs/ARCHITECTURE.md:151-152`)

  Also disclaimed: it is not a kernel, that is holon, and the boundary is a public contract
  (`docs/ARCHITECTURE.md:148-150`); and it is not install-and-forget
  (`docs/ARCHITECTURE.md:153-154`). Working today, per `README.md:92-105`: the agent loop, the
  memory provider (`memory-wire`, in-process, panic-guarded, `README.md:49`), a JSON-schema tool
  registry that serves only `registered ∩ available ∩ not-disabled` (`README.md:51`), MCP client
  and server (`README.md:100`), seven channels (`README.md:101`), opt-in WASM plugins
  (`README.md:104`), and an opt-in persistent Python kernel that is **disabled by default**
  (`README.md:54`).
- **Proof points, each with the command that produces it.**

  | Figure | Value | Command or file |
  |---|---|---|
  | Crates in the workspace | **7** | `grep -A10 '\[workspace\]' Cargo.toml \| grep -c 'crates/'` → 7; matches `docs/ARCHITECTURE.md:21` |
  | Registered tool names | **88** | 65 in `builtin_tool_names()` (`crates/operant-core/src/tools/builtin.rs:299`) + 23 chained composites (`crates/operant-core/src/tools/sourcehound_composites.rs:138`) |
  | Skills in the repo pool | **100 on disk** | `find skills -name SKILL.md \| wc -l` → 100 |
  | Workspace version | **0.3.0** | `Cargo.toml:15`, `docs/ARCHITECTURE.md:7` |
  | Commits, of which iteration commits | 3,618 total; 2,875 matching `iter-` | `git log --oneline \| wc -l`; `git log --oneline \| grep -c "iter-"` |
  | Tests | **UNVERIFIED** | see below |

  On the test figure: `docs/ARCHITECTURE.md:134` claims "7,168 tests across 72 binaries, zero
  failures". I could not reproduce that. The only whole-suite log on disk,
  `.final-test.log`, ends `test result: FAILED. 2546 passed; 10 failed; 8 ignored` and its
  tail shows `error: test failed, to rerun pass '-p operant-cli --bin operant'`. Summing every
  `test result:` line in that file gives 2,546 passed and 10 failed, from one binary. So the
  honest position is: the doc's 7,168 is **UNVERIFIED and currently contradicted by the newest
  suite log present**, which is red. `docs/handoff/STATE.md:9` dates the prose to 2026-10-29 and
  `STATE.md:16` says the release line is `0.2.1`, while `Cargo.toml:15` says `0.3.0` and
  `ARCHITECTURE.md:7` says 0.3.0. Two of the operator's three top-level docs disagree about the
  version. That is a documentation defect, and it is exactly the kind a reviewer finds in ninety
  seconds.
- **What a sceptical senior engineer would doubt.** Four things.
  1. *"production-grade"* in `README.md:44` against *"Not finished ... not a production-readiness
     claim"* in `docs/ARCHITECTURE.md:151-152`. Both are the operator's own words. A reader who
     finds the README first will read the architecture doc as backpedalling; a reader who finds
     the architecture doc first will read the README as marketing. One of the two must be
     rewritten. My recommendation: keep the architecture doc, drop "production-grade".
  2. *"8 crates total"* (`README.md:83`) against seven crates on disk and "seven crates" in
     `docs/ARCHITECTURE.md:21`. The README's own crate map lists `operant-tools`, which does not
     exist as a directory. Git says why: commit `246d14cd` is
     `refactor(iter-1239): fold the one-module operant-tools crate into operant-core`. The README
     was not updated. Thirteen crate directories that once existed are visible in history
     (`operant-channels`, `operant-eval`, `operant-gateway`, `operant-tools`, and nine more), so
     a large historical crate count is where a stale "17" could come from, but 17 is not the
     current number and is not the historical maximum either.
  3. *"70+ JSON-schema tools"* (`README.md:16`, `README.md:95`) against 88 registered names
     counted above and against "94 tools" measured on the MCP wire in
     `docs/plans/plan-2026-10-28-native-capability-extension-mcp-cli-runtime-admission.md:35`.
     Three numbers, three scopes, no reconciliation. "70+" is defensible as a floor but reads as
     a number someone stopped updating.
  4. *Whether the test gate is green.* See above. Until a full-workspace run is pasted with its
     date and command, any test count is a claim, not a proof.
- **Source.** `agentic-harness/operant/docs/ARCHITECTURE.md:7-33,76-94,134,148-154`;
  `agentic-harness/operant/README.md:16,44,49-54,83,92-105,117`;
  `agentic-harness/operant/Cargo.toml:4-15`;
  `agentic-harness/operant/crates/operant-core/src/tools/builtin.rs:299`;
  `agentic-harness/operant/crates/operant-core/src/tools/sourcehound_composites.rs:138`;
  `agentic-harness/operant/docs/handoff/STATE.md:9,16`; `agentic-harness/operant/.final-test.log`.

### The disputed description, corrected

The description under test was: *"a local-first agent runtime in Rust with 17 crates and 68 MCP
tools."*

It is wrong on the crate count, wrong on the tool count, imprecise on "local-first", and
incomplete on what the thing is. The corrections, each with the file that settles it:

| Claim | Verdict | Evidence |
|---|---|---|
| "17 crates" | **Wrong. It is 7.** | `Cargo.toml:4-10` lists seven members; `docs/ARCHITECTURE.md:21` says "A Rust workspace of seven crates"; `ls crates/` returns seven directories. The README's "8 crates total" (`README.md:83`) is itself stale, and `operant-tools` was folded into `operant-core` at commit `246d14cd` (iter-1239). |
| "68 MCP tools" | **Wrong. 88 tool names are registered** (65 builtin + 23 sourcehound composites), and the operator's own MCP wire capture measured 94. | `builtin.rs:299` (65 entries), `sourcehound_composites.rs:138` (23 specs), `docs/plans/plan-2026-10-28-...:35` ("94 tools = 75,016 B"). Separately, `docs/ORG-AUTHORITY-DESIGN-REVIEW.md:167` corrects a *test* total to 68, which is a plausible origin for the number: 68 is an org-test count, not a tool count. |
| "local-first" | **True but not the distinguishing property.** | `README.md:53`: no telemetry, no account, bring any OpenAI-compatible endpoint. This is a deployment property, not an architectural one. |
| "agent runtime in Rust" | **True, and the runtime half matters.** | `docs/ARCHITECTURE.md:13-15`, `:148-150`. It is the runtime; holon is the kernel that governs it. Calling it just "a runtime" drops the part that is actually hard (reversible capability registration, late binding, compile-enforced boundaries). |

The corrected one-sentence description I would defend in a room: *a Rust agent runtime whose
distinguishing property is that capability registration is reversible and late-binding, so a
long-running agent can gain and lose tools without a restart, with crate boundaries enforced by
the compiler rather than by review.*

---

## sourcehound

- **What it actually is.** One Rust binary that is simultaneously an MCP server
  (`sourcehound mcp`) and a CLI (`sourcehound <command>`), with no service to deploy and no
  required API key: fetch, search, browser rendering, NLP and persistence all run in-process
  (`sourcehound/docs/ARCHITECTURE.md:3-6`). It is an intelligence-gathering system: news from many
  feeds, keyless web search, scrape/crawl behind a stealth browser engine, and a local SQLite
  insight store that finds cross-domain connections (`README.md:11`).
- **Who it is for.** An AI agent that needs current information, and the engineer operating that
  agent, who does not want to pay per call to Tavily or Firecrawl or send their queries to a
  third party (`README.md:11`: "no service to deploy, no per-call pricing, and no data leaving
  the machine").
- **The problem it removes.** Per-call pricing and data egress for agent web access, plus the
  integration tax of stitching search, scrape, render and analysis from four vendors.
- **What is genuinely novel or hard, with evidence.**
  1. *CLI and MCP cannot drift, by construction.* One dispatch path:
     `SourcehoundMcpServer::dispatch_value` is what MCP `tools/call`, workflow steps and the
     generic `sourcehound call <tool>` verb all go through, and the last of those re-spawns the
     binary in server mode and speaks JSON-RPC to it (`docs/ARCHITECTURE.md:36-41`). This is the
     correct answer to a real failure mode in agent tooling, and it is verifiable by reading one
     function.
  2. *The tool count is a test, not a claim.* `src/tools/registry.rs:464-477` asserts
     `total_tool_count() == 145` with a comment naming the auditing surfaces that list the number
     and the arithmetic behind it (154 − 12 superseded + 1 + 2). A number that fails CI when it
     drifts is the strongest form of this claim available.
  3. *Result handles instead of payload round-trips.* Every payload over ~1 KB is stored and its
     `rid` written into what the caller sees; `from: "<rid>"` feeds it straight into the next
     tool, so a fetched payload never round-trips through the model (`docs/ARCHITECTURE.md:56-62`).
     This is an agent-context-cost optimisation, and it is the kind of thing only someone who has
     actually paid for tokens builds.
  4. *A removed substrate stays removed.* `engine: in-process` is not a silent fallback; asking
     for it is a configuration error that names the fix, and the code path is not compiled
     (`docs/ARCHITECTURE.md:81-83`). The browser is an external `obscura serve` sidecar the
     binary manages and supervises (`docs/ARCHITECTURE.md:63-70`), versioned separately from the
     binary, with the mismatch reported rather than hidden (`docs/ARCHITECTURE.md:86-89`).
- **Maturity.** More settled than operant and less claimed. Version 1.9.0
  (`README.md:14` badge, `README.md:28` status output). `sourcehound status` reports the engine
  as `sidecar`, `unavailable`, or its version, and `doctor` reports a missing or stale binary
  instead of letting every browser operation fail with the same opaque error
  (`docs/ARCHITECTURE.md:83-85`). The honest caveat a buyer should see: the free plan gates 58 of
  154 tools on the operator's own machine (`README.md:28`, "Tools: 58 enabled / 96 disabled
  (safe_profile=true)"), while `README.md:226` says all 145 are available on the free plan. Those
  two statements are about different things (a local safe-profile default versus plan
  entitlement) but the README does not say so, and a reader will read them as a contradiction.
- **Proof points.**

  | Figure | Value | Command or file |
  |---|---|---|
  | MCP tools | **145** | asserted at `src/tools/registry.rs:471`; `docs/ARCHITECTURE.md:27` ("26 groups / 145 tools"); `README.md:226` |
  | Tool groups | **26** | `docs/ARCHITECTURE.md:27` |
  | News sources | **454 total, 421 active** | reproduced independently: `python3 -c "import yaml;d=yaml.safe_load(open('config/sources.yml'));s=d['sources'];print(len(s),len([x for x in s if x.get('is_active',True)]))"` → `454 421`. Matches `README.md:11` exactly. |
  | Rust source files | **95** | `find src -name '*.rs' \| wc -l` → 95 |
  | License | MIT OR Apache-2.0 | `README.md:15` badge |
  | Tests | **UNVERIFIED as a count** | `docs/VERIFICATION.md` of the technical-authority site records 291 *static* test markers for sourcehound and explicitly warns these are attribute counts, not runner output (`webdev/technical-authority/docs/VERIFICATION.md:6-8`) |

  Note the discrepancy worth knowing before quoting anything: the operator's portfolio
  measurement records **156** MCP tools for sourcehound
  (`ishan-parihar/portfolio-measurements.json`, `repos.sourcehound.mcp_tools`), while the repo's
  own CI-enforced registry says **145**. The portfolio counts regex matches over source text
  (`ishan-parihar/scripts/measure_repos.py:289` defines `MCP_TOOL_DEC`, applied at `:449-450`),
  so it over-counts by 11 relative to the registry. Both numbers are "true" under their own
  definitions. Only one of them survives a reader who runs the test.
- **What a sceptical senior engineer would doubt.**
  1. *Whether the stealth browser is legal or durable.* The whole tier-2 story rests on an
     external `obscura` sidecar pinned to `SOURCEHOUND_OBSCURA_REF` with a provenance SHA
     (`docs/ARCHITECTURE.md:70-79`). That is good engineering hygiene, and it also means the
     hardest component is a third-party binary the candidate does not own. A reviewer will ask
     what happens when upstream disappears. The docs answer the versioning question
     (`docs/ARCHITECTURE.md:86-89`) but not the continuity question.
  2. *Whether 145 tools are 145 tools.* Twenty-three of the operant-side composites are
     documented as superseding twelve granular routes (`src/tools/registry.rs:466-468`), which
     means the count is partly a consolidation artefact. A reader comparing "145 tools" against
     a competitor's "40 tools" is comparing different units.
  3. *"Replaces Tavily and Firecrawl"* (`README.md:9`). That is a claim about two funded
     companies, made by a project with no external users evidenced in the files I read. It is
     defensible as a feature comparison and indefensible as a market claim. I would cut it.
- **Source.** `agentic-utility/internet/sourcehound/docs/ARCHITECTURE.md:3-6,27,36-41,56-62,63-93`;
  `agentic-utility/internet/sourcehound/src/tools/registry.rs:464-477`;
  `agentic-utility/internet/sourcehound/README.md:9,11,14,28,226`;
  `agentic-utility/internet/sourcehound/config/sources.yml`.

---

## holon

- **What it actually is.** An agentic operating system that runs as an organisation: persistent
  AI employees in departments under heads, led by a CEO, governed by a charter, supervised by a
  human Chair (`holon/docs/INTENT.md:3-7`). It is explicitly *not* a task runner that hires
  anonymous contractors who vanish, because contractors add nothing up while employees keep an
  identity, roles, a memory, a record, colleagues and a manager (`docs/INTENT.md:9-11`).
- **Who it is for.** An operator who is running many agents for months, not one agent for an
  afternoon, and who needs to answer "who authorised that, and what did they know when they did
  it". The Chair is the human principal who owns the charter (`docs/INTENT.md:32`).
- **The problem it removes.** Unaccountable agent action. Every status change goes through one
  writer that logs a hash-chained event, so authority is verifiable rather than asserted
  (`holon/AGENTS.md:56`, law 4; `docs/INTENT.md:43`).
- **What is genuinely novel or hard, with evidence.**
  1. *"Every word is a mechanism."* Each organisational term in the intent tables binds to a
     named mechanism, and a term with no mechanism is deleted or marked planned
     (`docs/INTENT.md:28`, design law 3 at `:82-83`). This is checked mechanically by
     `holon lint`. Most agent frameworks use organisational vocabulary as metaphor; this one
     refuses to, and the refusal is enforced.
  2. *Earned authority.* Approval rights grow with verified results and shrink on failures
     (`docs/INTENT.md:41`), implemented as `execution.org.Org.earned_authority_change`.
  3. *Harness-agnostic by law, not by intention.* The kernel names no harness, `holon lint`
     enforces it, and adapters pass `holon adapter test` (`docs/INTENT.md:79-80`,
     `AGENTS.md` law 2).
  4. *A trust boundary with real isolation.* Agents run as their own Unix user and reach the
     organisation only through a broker (`docs/INTENT.md:56`), which is a stronger claim than
     most "sandboxed agent" designs make.
  5. *Learning that is measured, not narrated.* Promotion, reviews and retros use counted
     evidence, each metric paired with a counter-metric (`docs/INTENT.md:84-85`).
- **Maturity.** Kernel source with 57 Python modules under `holon/`
  (`find holon -name '*.py' | wc -l` → 57), stdlib-only by law (`AGENTS.md:53`, law 1), deployed as
  a heartbeat timer running `holon tick` every two minutes (`AGENTS.md:42`, map table). The
  `genome wake` state block for this checkout reports 8 open register items and 14 dirty files,
  which is the honest picture: in active development, with a live instance. It is not a
  shrinkwrap product and does not claim to be.
- **Proof points.**

  | Figure | Value | Command or file |
  |---|---|---|
  | Python modules in the kernel | **57** | `find holon -name '*.py' \| wc -l` |
  | Dependencies | **0** (stdlib only) | `README.md:13` badge; `AGENTS.md:53`, law 1 |
  | Departments/roles/stages | enumerated in one place | `holon/core/vocab.py` (`AGENTS.md:23`, map table) |
  | Tests | see below | `python3 -m unittest discover -s tests -t .` |

  The corrected resume already on file states holon at **374 passed, 0 failed** at commit
  `475127c`, and **508 passed, 1 failed** at a later commit `ec6f5ba`
  (`holon/docs/design/2026-11-16-job-outreach/RESUME-AI_INFRA-CORRECTED.md:35-37`). I started a
  fresh run in this session; it exceeded the wait window without producing a summary line, so I
  am reporting the resume's figure as *its* claim with its stated commit, not as my measurement.
  **Treated as UNVERIFIED here.**
- **What a sceptical senior engineer would doubt.**
  1. *"Self-evolving"* (`docs/INTENT.md:4`, `:87`). This is the word most likely to read as
     hype. The mechanism behind it is narrow and defensible: retros whose actions become work
     that changes skills, staffing and bylaws (`docs/INTENT.md:88`), all through the same
     approval pipeline (design law 6, `:86`). Recommend saying "retros that produce approved
     work items", not "self-evolving".
  2. *The two-stacks law is a liability in a job interview.* `docs/INTENT.md:90-99` states that
     a finding about holon is never evidence about the operator's production venture runtime,
     and that a document describing holon as the OS for those ventures is "a proposal awaiting a
     decision". A screener skimming for "does this person run things at scale" will read that as
     "the big thing is not real". It is an honest and unusual piece of discipline. It needs a
     one-line gloss wherever it appears outside the repo.
  3. *Whether "agentic operating system" is a category or a name.* Compare against
     `docs/architecture/against-a-task-runner.md`, which exists precisely because the
     distinction needs arguing. A reviewer who has not read it will pattern-match to "another
     agent orchestrator".
- **Source.** `holon/docs/INTENT.md:3-11,28,32,41,56,79-90`;
  `holon/README.md:6,13,17,30`; `holon/AGENTS.md:42,53-56,168`.

---

## project-genome

- **What it actually is.** A documentation-governance system: documentation roles with owners and
  mutability classes, plus a stdlib CLI that checks them. One call orients a fresh agent
  (`wake`), one finds the answer (`ask`), one closes the session (`close`)
  (`project-genome/README.md:3-7`).
- **Who it is for.** Any engineer whose project has outgrown "read the README", and specifically
  teams running parallel AI agents against one repository, where the failure mode is two
  documents answering one question and drifting apart (`README.md:3-4`).
- **The problem it removes.** Documentation rot and agent context waste: state that rots because
  nothing declares its mutability, frozen evidence that gets edited, and every agent reading
  everything because nothing routes a question to its owner (`README.md:4-6`).
- **What is genuinely novel or hard, with evidence.**
  1. *Mutability classes as a first-class concept.* LIVE / APPEND-ONLY / IMMUTABLE /
     DATED-FROZEN / TOMBSTONE / GENERATED, enforced by lint. The operant docs map at
     `operant/docs/INDEX.md:5-40` is a working instance: every active doc names the question it
     owns *and* the question it is not for, and `genome lint` (E301) fails when a doc in an owner
     location is missing from the map.
  2. *The staleness check as a mechanical gate.* `genome wake` reports
     `stale state: docs/handoff/STATE.md names 5402846c, HEAD is 2b5bde1a`
     (`README.md:11-16`), which is the exact failure that makes documentation untrustworthy.
  3. *Federation without copying.* Per-project genomes exchange typed cards so a portfolio of
     repos answers questions as one (`README.md:27`).
  4. *Zero dependencies, self-testing.* Stdlib only, Python ≥ 3.11, nothing to resolve or
     compile; `scripts/test_genome.py` runs 38 independent cases against a scratch copy and
     never writes the project (`README.md:24-25`, `:189`).
- **Maturity.** Working and in use: this very checkout carries a `genome.toml` and the session
  context was seeded from `genome wake` output. Modules scale from a small app (`core`) to a
  multi-year R&D programme with research evidence, ops gates and multi-agent boards
  (`README.md:26`). It is a tool, not a platform, and it does not claim otherwise.
- **Proof points.** 38 self-check cases (`README.md:25`, `:189`); Python ≥ 3.11, stdlib only
  (`README.md:24`); the live `genome wake` block in this session's context reports 8 open
  register items for this checkout, which is the tool reporting on itself.
- **What a sceptical senior engineer would doubt.** That a documentation convention needs a
  whole CLI. The honest answer is that the convention alone demonstrably failed: the operant
  docs disagree with each other on version and crate count, and `STATE.md:6-9` records that the
  prose "was found naming three CLOSED rows as open, a GREEN corpus that is RED at 56 drifts".
  The tool exists because the convention did not hold. That is a good answer, and it should be
  told that way rather than as an abstract governance pitch.
- **Source.** `project-genome/README.md:3-7,11-16,24-27,189`;
  `agentic-harness/operant/docs/INDEX.md:5-40`; `agentic-harness/operant/docs/handoff/STATE.md:6-9`.

---

## oss-growth (the credibility engine)

- **What it actually is.** The open-source growth department's pool: the operator's goal, the
  protocols that drive it, and thin shims that call a universal credibility engine living in the
  holon distribution (`oss-growth/README.md:3-6`). The engine **reads** public surfaces and never
  writes to them: "this is an instrument, not an actor"
  (`holon/tools/credibility/README.md:3-5`).
- **Who it is for.** An open-source maintainer who wants contributors and cannot buy attention,
  and, read the other way, a job candidate who needs a stranger to verify their claims in ten
  minutes.
- **The problem it removes.** Unverifiable self-promotion. It produces a `reviewer-packet.md`
  that is "the same truth as a stranger can check it in ten minutes"
  (`tools/credibility/README.md:35`) and a `gap-report.md` that says where you stand, how far
  off, and why anything is unmeasured (`:34`).
- **What is genuinely novel or hard, with evidence.** The six laws with mechanical guards
  (`holon/docs/architecture/the-credibility-engine.md:190-215`), of which three matter here:
  1. *Law 1, nothing is asserted that can be measured.* A claim in the reviewer packet carries
     its collector's reading and timestamp or it does not appear; the renderer refuses any value
     not produced by a collector (`:194-196`).
  2. *Law 2, no manufactured engagement*, not configurable, with the reasoning that a bought star
     count is worse than none because it converts a true statement into a false one
     (`:197-201`, `:272-274`).
  3. *Law 5, the reviewer's ten minutes.* The packet is ordered by what a stranger checks first,
     and every claim is one link from its proof; a claim without a verifiable URL is a lint
     finding (`:208-209`).
  Plus law 3, readiness before reach: distribution refuses to fire for a repository that has not
  passed the readiness floor, and the operation exits non-zero (`:202-204`; `README.md:43-46`).
- **Maturity.** The engine exists and runs (`measure.py`, `readiness.py`, `collectors.py`,
  `ledger.py` under `holon/tools/credibility/`). Four routines: `measure`, `readiness`, `gate`,
  `health` (`oss-growth/README.md:8-13`). Constraints are documented honestly: unauthenticated
  GitHub search allows ~10 requests/minute, so responses are cached on disk and a stale copy is
  served rather than hammering the surface (`tools/credibility/README.md:51-54`).
- **Proof points.** Three output artefacts plus a readiness matrix (`README.md:31-37`); a gate
  whose exit code *is* the answer (`:41-46`); the six laws each naming their guard
  (`the-credibility-engine.md:190-215`).
- **What a sceptical senior engineer would doubt.** That a self-built instrument can certify the
  thing it measures. The engine's answer is structural and correct: it only reports readings from
  named collectors, so it certifies "GitHub's API returned this number at this time", not "this
  project is good". Law 2 and the "will not" list at
  `the-credibility-engine.md:268-282` exist to keep the gap visible. A reviewer should be told
  the scope in those terms before they find the gap themselves.
- **Source.** `oss-growth/README.md:3-13`; `holon/tools/credibility/README.md:1-5,31-46,51-54`;
  `holon/docs/architecture/the-credibility-engine.md:190-215,268-282`.

---

## ishan-parihar (the portfolio repository)

Included because it is the surface a buyer actually lands on, and because it contains the one
number most likely to break under scrutiny.

- **What it actually is.** A profile README plus a measurement harness. The stated rule is: "I
  build and operate production agentic infrastructure... Every figure on this page is measured
  from the repositories it describes, and each carries the command and the date that produced
  it." (`ishan-parihar/README.md:1`).
- **Who it is for.** A hiring manager or recruiter at a US company, arriving from a job
  application, who has about ten minutes and no context.
- **The problem it removes.** The verification burden. The buyer does not have to trust; they
  have to check.
- **What is genuinely novel or hard, with evidence.** The measurement harness itself:
  `scripts/measure_repos.py` derives LOC, test markers, MCP tool hits, CLI subcommands and a
  detected surface class per repository, and `portfolio-measurements.json` carries the snapshot
  with `measured_at: 2026-11-11T17:45:08Z` plus a per-metric list of repositories that reported
  null. That last field is the honest part: it names the 17 repositories that could not report a
  test count rather than averaging them away (`portfolio-measurements.json`,
  `aggregates.published.test_markers.repos_null`).
- **Maturity.** Live and public-facing. Measured snapshot dated 2026-11-11.
- **Proof points.**

  | Figure | Value | Command or file |
  |---|---|---|
  | Member repositories | **76** | `portfolio-measurements.json` → `aggregates.published.members` |
  | Total LOC | **3,331,208** across 76 reporting repos | `aggregates.published.loc` |
  | Test markers | **31,964** across 59 reporting repos (17 null) | `aggregates.published.test_markers` |
  | MCP tools (headline) | **1,379** across 59 reporting repos (17 null) | `aggregates.published.mcp_tools` |
  | Catalog size as advertised | 56 ranked + 1 struck + 6 web sites | `README.md:22`, `:283` |

- **What a sceptical senior engineer would doubt.** The headline. **1,379 MCP tools is not a
  count of tools that exist.** It is a sum of regex matches over source text
  (`scripts/measure_repos.py:289` defines the pattern, `:449-450` applies it), aggregated across
  only the 59 repositories that reported, and it disagrees with the repos' own audited counts:

  | Repo | Portfolio says | Repo's own authoritative count | Source |
  |---|---|---|---|
  | sourcehound | 156 | **145**, asserted in a test | `portfolio-measurements.json`; `sourcehound/src/tools/registry.rs:471` |
  | operant | **0** | **88** registered names | `portfolio-measurements.json` (`repos.operant.mcp_tools = 0`); `builtin.rs:299` + `sourcehound_composites.rs:138` |

  Operant scoring **0** is the clearest evidence that the metric measures a coding pattern
  (`#[tool(...)]`, `@mcp.tool(`, `add_tool(`, `registerTool(`) rather than a capability. Operant
  registers its tools through its own registry API, so the regex finds nothing. A reader who
  clones operant and counts will get 88, not 0. **The 1,379 badge is the single weakest public
  claim in the portfolio** and it should be either withdrawn or relabelled with its method.
  The rest of the page is in better shape: the LOC and test-marker figures carry their null
  lists, and the README states the measurement date.
- **Source.** `ishan-parihar/README.md:1,22,283`; `ishan-parihar/portfolio-measurements.json`
  (`measured_at`, `aggregates.published.*`); `ishan-parihar/scripts/measure_repos.py:289,449-450`.

---

## webdev/technical-authority

- **What it actually is.** The public proof and monetisation surface for the
  "Agentic AI Systems Engineer & Operator" positioning: one site, four revenue routes (jobs,
  freelance, products, education), behind a single "proof ladder" where every page either shows
  evidence or invites conversion (`webdev/technical-authority/docs/ARCHITECTURE.md:22-31`).
- **Who it is for.** Four audiences. The jobs route targets `ai-infra-hiring-managers` and
  remote recruiters (`docs/ARCHITECTURE.md:27`), and the persona projection names what those
  archetypes demand: "Case studies with numbers, clear operator identity, honest failure
  accounts, shipped-artifact evidence" and "Verification signals (test counts, repo activity,
  MCP tool counts), role-fit clarity" (`personas/INDEX.md:35-37`).
- **The problem it removes.** Context assembly for the buyer. The site is the resume, the
  portfolio and the product shelf at once (`docs/ARCHITECTURE.md:31`).
- **What is genuinely novel or hard, with evidence.** The persona gate. Personas are owned
  elsewhere and gated; a card without all five required fields fails the gate, and the rule is
  "never crash on persona lookup failure, render an explicit `missing`"
  (`personas/INDEX.md:6-24`). Editorially this is unusual discipline: most personal sites write
  personas as vibes, this one makes an incomplete persona a build failure.
- **Maturity.** "Foundation ratified, build initialized": Phase 0 substrate (decisions,
  personas, verification, design system) done, SvelteKit + Cloudflare Pages build in progress
  (`README.md:19-20`). Route weights are explicitly provisional and held pending evidence:
  freelance 30, jobs 25, builder 20, education 15 (candidate), products 10 (deferred)
  (`docs/ARCHITECTURE.md:57-59`).
- **Proof points.** 14 grounded archetypes across 11 audiences, all passing the gate
  (`personas/INDEX.md:27`); three jobs-route audiences named with their demands
  (`personas/INDEX.md:35-37`); a verification doc that states its own method limits before any
  number (`docs/VERIFICATION.md:6-8`).
- **What a sceptical senior engineer would doubt.** `docs/VERIFICATION.md:9-11` warns that its
  own test counts are "static attribute counts... not runtime counts from a test runner" and that
  Cargo and Vitest may differ. That is honest, and it also means the numbers on that page are not
  yet the numbers a reviewer would reproduce. It also records that the Hermes harness LOC totals
  "include vendored and generated files" and must not be cited until filtered to first-party
  source (`docs/VERIFICATION.md:45-46`). Both caveats are correct and both need to stay attached
  to the numbers.
- **Source.** `webdev/technical-authority/docs/ARCHITECTURE.md:22-31,57-59`;
  `webdev/technical-authority/personas/INDEX.md:6-24,27,35-37`;
  `webdev/technical-authority/docs/VERIFICATION.md:6-11,45-46`;
  `webdev/technical-authority/README.md:19-20`.

---

## stage-diagnostics

Listed for completeness and because its state is itself a finding.

- **What it actually is.** **Undetermined from its own documentation.** The README's opening line
  is the template placeholder: "One paragraph: what this is and who it is for."
  (`stage-diagnostics/README.md:3`). The `## Install` section is empty (`:5-6`). The docs
  directory contains substantive design records (a logbook property schema, a unified logbook
  plan, a LIFO metric matrix, a lens synthesis review pipeline), so there is real work here, but
  the front door does not say what the project is.
- **Who it is for / problem removed.** Cannot be stated from the files without inventing it.
- **Maturity.** Design-stage. The design records are dated 2026-11-08 to 2026-11-12 and several
  are marked withdrawn or superseded (`README.md:12-13`). **Treat as prototype.**
- **Proof points.** None reproducible; the repo reports null for both LOC-adjacent metrics and
  test markers in the portfolio snapshot (`portfolio-measurements.json`,
  `aggregates.published.test_markers.repos_null` includes `stage-diagnostics`).
- **What a sceptical engineer would doubt.** Everything, because nothing is claimed. This is the
  one repository where the honest move is to leave it out of any application narrative until the
  README's first paragraph exists. Its design records are good; its front door is absent.
- **Source.** `stage-diagnostics/README.md:1-13`; `ishan-parihar/portfolio-measurements.json`.

---

## Part A summary: the three defects to fix before any application goes out

These are ordered by how much damage they do, and all three are in the operator's own files.

1. **operant's tool and crate counts are stated three ways and none of them is reconciled.**
   Crate count: 7 on disk, 7 in the architecture doc, 8 in the README. Tool count: 88 by
   registry, 94 by wire capture, "70+" in the README, 0 in the portfolio measurement. A buyer
   who checks one number and finds it wrong will assume the rest are wrong too. Fix: one number,
   one command, one place.
2. **The portfolio's 1,379 MCP-tools badge is a regex sum, not a tool count.** It reports
   operant as having zero tools when operant has 88 registered. Withdraw it or relabel it with
   the method in the same line. (`ishan-parihar/scripts/measure_repos.py:289,449-450` versus
   `sourcehound/src/tools/registry.rs:471`.)
3. **operant says "production-grade" in one file and "not a production-readiness claim" in
   another.** Keep the architecture doc. Cut the adjective. (`README.md:44` versus
   `docs/ARCHITECTURE.md:151-152`.)

---

# Part B. The marketing and sales schema

## 1. The situation, classified

**Atlas route.** I ran the selection protocol rather than pattern-matching a playbook, because
no playbook's first family fires: playbook 2 ("a key hiring decision") is written from the
employer's side of the table and this is the candidate's side; the situation index row "who
should I hire / is this candidate senior" (`references/cross-domain-playbooks.md:35`) describes
the reader's question, not the actor whose move is being designed. Per
`references/cross-domain-playbooks.md:295-300`, when no playbook's first family fires, stop
scanning and classify by layer.

Two selection questions route, per `references/selection-protocol.md` §A:

- **Q4, how many agents are involved?** Two or more strategic actors whose choices interact →
  `agents-and-institutions/game-theory` (`selection-protocol.md:56`, Q4). A hiring manager choosing
  whether to spend thirty minutes is a strategic actor with a payoff, not a passive reader.
- **Q8, is the information complete and symmetric?** No: it is asymmetric, and "a number is doing
  the hiding" → `foundations/epistemology` plus
  `language-and-measure/measurement-and-metrics` (`selection-protocol.md:77`, Q8). This is literally true here: the
  candidate's own portfolio publishes a number (1,379) that a knowledgeable reader can
  falsify.

**In the atlas's terms, this situation is:** *a sender choosing what to reveal about themselves
to a receiver who cannot observe their type, under a costly-attention constraint, where the
candidate's own strongest-looking signal is partly a cheap one.* That is `Signaling and
screening` (`references/agents-and-institutions/game-theory/references/cards.md:468`), whose
"When to deploy" is: "Choosing what to reveal about yourself" (`:496`).

**The scarce resource, named precisely.** Not the work. The work is abundant and checkable.
What is scarce is *credible attention*: the reader has one pass, a reference class of hundreds
of similar claims, and a job to do that is not reading this application. Three facts from the
operator's own research fix the exchange rate:

- "Zero employment history means the candidate is screened out before comp is discussed at most
  US employers" (`holon/docs/design/2026-11-16-job-outreach/SALARY-FLOOR-RESEARCH.md:7`).
- The screening is not about competence, it is about *legibility*: nothing in a resume tells a
  stranger which of 76 repositories to open.
- The visa layer makes the attention even more expensive: under the wage-weighted lottery, a
  Level I registration has a 15.3% selection chance against 61.2% at Level IV
  (`SALARY-FLOOR-RESEARCH.md:7`, `:149`). An employer deciding whether to spend attention on a
  no-history candidate is also deciding whether to buy a lottery ticket at the worst price. So
  the attention must be spent on a role already priced at Level II or above, which the
  prevailing-wage table makes concrete: San Francisco Level I is $137,093 and Level II is
  $165,131 (`:96-120`, `:149`).

## 2. The frameworks (three, one line each)

1. **`## Signaling and screening`** (`game-theory/references/cards.md:468`). The whole problem
   is which of the candidate's signals are costly to fake and which are cheap, because only the
   costly ones separate him from the pool of applicants who claim the same things.
2. **`## Proxy variables and the validity chain`**
   (`language-and-measure/measurement-and-metrics/references/cards.md:243`). Every claim on the
   page is a proxy for an unobservable construct ("can this person build and run agent
   infrastructure"), and the chain from construct to reading breaks at a specific link, which
   the candidate can locate and repair rather than restating louder.
3. **`## Signal versus noise`**
   (`foundations/information-theory/references/cards.md:42`). The reader's attention is a
   saturated channel; information is surprise relative to the reader's reference class, so the
   ordering is decided by what a competent stranger would *not* have predicted, not by what is
   largest or most expensive to produce.

Three, not more. Zero would be wrong: this is a textbook asymmetric-information sender problem
and refusing the lens would leave the candidate choosing signals by taste.

## 3. The applied move per framework (one move each, not a summary)

### Move 1, from Signaling and screening: sort every claim by the cost of faking it, then delete the cheap half

The card's mechanism: "a signal carries information only when producing it is more expensive for
the type you are trying to detect. Costly signals separate; cheap signals pool, since both types
produce them and the action reveals nothing" (`cards.md:478-481`). Its named failure mode is
"Building a signal the high type can also produce cheaply, so it separates nobody" (`:490-492`).

**Applied:** the candidate's current portfolio contains both kinds, and they are not separated
anywhere. Sorting them:

| Claim | Cost to fake for a weak candidate | Verdict |
|---|---|---|
| A README that says "production-grade" | Zero. Anyone types it. | **Cheap. Pools. Delete.** |
| "1,379 MCP tools" | Zero. It is a badge. And it is wrong (Part A). | **Cheap *and* false. Delete.** |
| "17 crates" | Zero. Nobody counts. And it is wrong (7). | **Cheap *and* false. Delete.** |
| LOC totals (3,331,208) | Low. Generated code inflates it. | **Cheap. Demote.** |
| A test that asserts the tool count and fails CI when it drifts (`sourcehound/src/tools/registry.rs:464-477`) | High. The weak candidate has no registry to assert against. | **Costly. Promote to first position.** |
| A repo a stranger can clone and run one command against (`sourcehound`, `operant`) | High. Requires the thing to actually work. | **Costly. This is the product.** |
| "I have not been on a team on-call rotation" (`RESUME-AI_INFRA-CORRECTED.md:105-106`) | Costs the candidate the job. A weak candidate would never say it. | **Costly in the strong sense. Keep it, and place it where it buys credibility for the adjacent claim.** |

The move's concrete instruction: **the ordering of the artifact is by faking cost, descending.
The single most persuasive thing available is a number that is enforced by a test the reader can
run.** Nothing else in the portfolio has that property.

### Move 2, from Proxy variables and the validity chain: run the four-link break-test on each claim and attach the fallback at the broken link

The card's mechanism is a four-link chain (construct → operationalization → instrument →
reading) with a named break-test at each link, and the observation that "validity is a property of
the whole chain rather than of the instrument" and that "the break is usually not where people
look" (`cards.md:253-256`). Its most useful line for this situation: "Take the last three
movements in the number and ask whether a real world event explains each one" (`:279-282`).

**Applied:** run it on the candidate's actual claims and the failure points fall out mechanically.

| Claim | Construct (what is really being claimed) | Operationalization | Instrument | Reading | Where it breaks | Fallback evidence at that link |
|---|---|---|---|---|---|---|
| "1,379 MCP tools" | breadth of agent-tooling experience | count regex hits in source | `measure_repos.py:289,449-450` | "he has built a lot of tool surface" | **Operationalization**: the pattern matches `#[tool(`/`@mcp.tool(`/`add_tool(`, so any repo registering tools by any other path scores 0. Operant scores 0 with 88 tools. | The registry count, per repo, with its asserting test: sourcehound 145 (`registry.rs:471`). Drop the aggregate. |
| "operant, 17 crates" | architectural decomposition skill | count workspace members | `Cargo.toml` | "he decomposes systems well" | **Instrument/reading**: the instrument is fine, the number was copied from a stale README. | `grep -A10 '\[workspace\]' Cargo.toml` → 7, plus `docs/ARCHITECTURE.md:21` which already says seven. |
| "production-grade runtime" | production readiness | none | none | "safe to deploy" | **Operationalization is empty.** No specification of what counts as production-ready exists, so the claim is unfalsifiable. | The architecture doc's own list of what it is *not*, plus the seven crates that hold the boundary (`ARCHITECTURE.md:148-154`). |
| "7,168 tests, 72 binaries" | correctness under change | count `test result:` lines | `cargo test --workspace --no-fail-fast` | "the suite is green" | **Instrument**: the newest suite log on disk is red (`2546 passed, 10 failed`). | Run it, paste the tail with date and commit, or cut the number. The honest current statement is "a red suite with 10 known failures in `operant-cli`", which is a *stronger* signal than a green one nobody can reproduce. |
| "agentic operating system" | organisational reliability, not orchestration | none stated | none | "he can run agents at organisational scale" | **Construct**: the phrase pattern-matches to "another agent orchestrator" before any evidence is read. | One sentence of mechanism: employees keep identity, memory and record, so work compounds (`holon/docs/INTENT.md:9-11`), plus the trust boundary (agents as their own Unix user, `:56`). |

The move's concrete instruction: **for every claim, name the link that would break and print the
fallback evidence next to it, in the artifact.** This is exactly holon's credibility law 5, "every
claim is one link from its proof" (`holon/docs/architecture/the-credibility-engine.md:208-209`).
The candidate already built the mechanism that enforces this. The schema below is that law applied
to a job application instead of a repository.

### Move 3, from Signal versus noise: order by surprise against the reader's reference class, not by size

The card's mechanism: "A measurement carries information in inverse proportion to how well you
could have predicted it beforehand... the largest, most expensive, most accurate numbers in a
dataset are often the least informative, because a large expected value predicts them"
(`cards.md:53-54`). Two commitments ride on it: the reference class must be written down, and the
filter must be run twice, once by expected surprise and once by asking what a competent outsider
with a different reference class would flag (`:62-64`).

**Applied.** The reader's reference class is *applicants for agent-infrastructure roles who have
public repos*. Against that class:

| Observation | Predicted? | Information content |
|---|---|---|
| A Rust agent runtime with a tool registry | Yes. Every candidate has one. | ~Zero |
| LOC in the hundreds of thousands | Yes, and inflated by generated code. | ~Zero, possibly negative |
| A test count | Yes, everyone claims tests. | Low |
| **A tool count that is asserted in a test which fails CI when it drifts** | **No.** Almost nobody does this. | **High.** This is the residual. |
| **A doc that says its own project is not production-ready and does not present it as one** | **No.** Candidates hide this. | **High.** |
| **A doc that says the operator has not been on a team on-call rotation** | **No.** | **High, and it is the cheapest credibility available.** |
| A candidate who published their own measurement method, including the repos that reported null | No. | High. |

The move's concrete instruction: **the first thing the reader sees must be the observation with
the highest surprise and the lowest faking cost simultaneously.** In this corpus that is the
CI-enforced count plus the volunteered limitation, not the runtime, not the LOC, not the tool
badge. The second run of the filter ("what would a competent outsider flag?") is what produced
the Part A findings: a reader who clones operant finds 7 crates, not 17, and 88 tools, not 68 or
1,379. Every one of those is a credibility loss that the current ordering walks them into.

## 4. The falsifier

One question, and it must be answerable by observation:

> **If a hiring manager who has read the artifact still cannot say, unprompted, which single
> repository to open and what command to run in it, then the framework selection was wrong: the
> binding constraint is not signal cost or signal surprise but packaging, and the correct move is
> one artifact with one command, not a schema of claims.**

Two supporting observations that would also falsify it, named because the atlas asks for the
observable result rather than the feeling:

1. **The screening claim is wrong, not the signal design.** If applications that lead with the
   work-sample-first form (repo + short technical note + live demo) do not measurably outperform
   resume-first applications with the same underlying evidence, then the "no employment history"
   filter documented at `SALARY-FLOOR-RESEARCH.md:7` is not the binding constraint, and all three
   frameworks are aimed at the wrong link. The prediction from `SALARY-FLOOR-RESEARCH.md:179` is
   that work-sample-first *does* outperform, because it removes the filter rather than arguing
   with it.
2. **The costly signals are not being read.** If the CI-enforced count and the volunteered
   limitations are present in the artifact and response rates do not move, then the reader is not
   reaching the second paragraph at all, and the constraint is upstream: addressability (which
   roles sponsor) rather than persuasiveness.

---

## 5. The complete schema

This is the artifact. Every cell is filled. Axes are named and levelled; artifacts are rows.

### 5.1 Axis definitions and levels

**Axis A. Belief (what the buyer must come to hold).** Six levels, derived from the reader's
actual decision rather than from a generic "trust" idea. The ordering is the order in which the
beliefs become load-bearing.

| Level | Belief | Why it is load-bearing at this position |
|---|---|---|
| **A1** | This is a role-shaped person, not a generalist | The reader's first filter is category, not quality. `personas/INDEX.md:35-37` says the hiring archetype demands "clear operator identity" and "role-fit clarity". |
| **A2** | The claims are literally true | Nothing downstream survives a false number. A single falsified figure discounts every other figure (Part A, operant counts). |
| **A3** | The work is hard, not voluminous | Volume is predicted by the reference class; difficulty is not. (Move 3.) |
| **A4** | He personally authored and operates it | The gap between "wrote a repo" and "ran it unattended for months" is the gap between a contractor and an employee, and employees are the whole thesis (`holon/docs/INTENT.md:9-11`). |
| **A5** | He is honest about limits | Volunteered limitation is the cheapest costly signal available (Move 1). It is also what the hiring persona explicitly asks for: "honest failure accounts" (`personas/INDEX.md:35-37`). |
| **A6** | This employer can actually hire him | Visa addressability. A belief that costs the employer nothing to verify and everything to get wrong: "nobody sponsors a no-experience candidate at Level I" (`SALARY-FLOOR-RESEARCH.md:7`). |

**Axis B. Evidence type (the faking-cost ladder).** Five levels. This is the atlas Move 1
operationalised, and it is the spine of the schema.

| Level | Evidence type | Cost for a weak candidate to produce | Separates? |
|---|---|---|---|
| **E0** | Assertion in prose ("production-grade", "1,379 tools") | Zero | No. Pools. Never load-bearing. |
| **E1** | Reproducible command + its output, commit-pinned | Low but non-zero (the thing must actually run) | Weakly. |
| **E2** | Inspectable artifact: repo, diff, README, design record | Medium (the artifact must survive reading) | Yes. |
| **E3** | Live demonstration: the system runs while the reader watches | High (it must work now, on their machine or a call) | Strongly. |
| **E4** | Third-party-controlled state: CI status, upstream merged PR, DOL wage table, court docket, a test that fails the build | Very high (someone else holds the pen) | Strongest available. |

The rule that follows, and which every row below obeys: **no claim may be carried by E0 alone.**
Where a cell would be E0-only, the row says so and names the repair.

**Axis C. Failure link (where the claim breaks).** The four links from Move 2, plus a fifth the
atlas's card does not name but this situation needs.

| Level | Failure link | Signature |
|---|---|---|
| **C1** | Construct | The claim is true and irrelevant, or pattern-matches to the wrong category ("agentic operating system" → "another orchestrator"). |
| **C2** | Operationalization | The number measures something other than what it is presented as measuring (1,379 = regex hits; operant = 0). |
| **C3** | Instrument | The number is stale, unreproducible, or contradicted by a newer run (7,168 tests vs a red log; 17 crates vs 7). |
| **C4** | Reading | The reader draws the inference the number does not support ("many crates" → "senior architect"). |
| **C5** | Addressability | The claim is sound and the reader cannot act on it: no sponsorship, wrong wage level, wrong location, no reachable human. (`SALARY-FLOOR-RESEARCH.md:7`, `:149`) |

**Axis D. Encounter order.** Four positions. This is Move 3 as an ordering rule: by descending
surprise-per-unit-faking-cost, with the constraint that a reader who stops at position 1 must
still be able to act.

| Position | What it must accomplish | Why here |
|---|---|---|
| **1st** | Category + the one reproducible command | Category is the reader's first filter (A1); the command is the highest-surprise, highest-cost signal available (Move 3). |
| **2nd** | Difficulty evidence, one claim deep | A3. One worked example beats a catalog. |
| **3rd** | Authorship and operation over time | A4. Commit history, iterations, unattended operation. |
| **4th** | Limits, addressability, and the ask | A5 + A6. The volunteered limitation and the visa/level fact, in the same breath as the request. |

### 5.2 The full matrix: belief × evidence type

Each cell states the evidence type that *satisfies* that belief, per the five-level ladder. A
cell marked with a level the row cannot actually reach is a defect, and the artifact rows in 5.3
say how each is repaired.

| Belief ↓ / Evidence → | **E1** reproducible command | **E2** inspectable artifact | **E3** live demo | **E4** third-party state |
|---|---|---|---|---|
| **A1** role-shaped, not generalist | `operant --version`; `sourcehound status` | A one-page README whose first line is the role, not the stack list (`ishan-parihar/README.md:1`) | A 3-minute screen-share: clone, one command, tool list appears | Not reachable, and not needed. |
| **A2** claims are literally true | The 88-name count from `builtin.rs:299` + `sourcehound_composites.rs:138` | The two docs that disagree, shown side by side with the fix | Live `operant mcp serve` handshake showing the real list | **The asserting test**: `sourcehound/src/tools/registry.rs:464-477` fails CI on drift. This is the strongest cell in the matrix. |
| **A3** the work is hard, not voluminous | `git log --oneline \| grep -c "iter-"` → 2,875 iteration commits | The reversible-registration section (`operant/docs/ARCHITECTURE.md:81-94`) and the design records under `holon/docs/design/` | Live unload/reload of a capability without restart | Upstream merged PRs into projects he does not own (the credibility engine already collects this: `holon/tools/credibility/README.md:70-74`) |
| **A4** authored and operated it | Commit history at a pinned sha (`RESUME-AI_INFRA-CORRECTED.md:24-37`) | The regression ledger: every defect a real run found, with its guard test (`holon/AGENTS.md:168`, regression ledger) | An unattended system that has been running: `holon tick` on a 2-minute timer (`holon/AGENTS.md:42`, map table) | CI history across many repos; the portfolio snapshot with its null lists (`portfolio-measurements.json`) |
| **A5** honest about limits | The corrected resume's verification note (`RESUME-AI_INFRA-CORRECTED.md:6-8`) | `operant/docs/ARCHITECTURE.md:146-154` ("What this is not") and `RESUME-AI_INFRA-CORRECTED.md:103-108` (on-call, Go/Kubernetes) | Saying the number out loud in the call, before being asked | Not reachable. This belief is produced by volunteering, not by proof. |
| **A6** this employer can hire him | The DOL prevailing-wage lookup by metro and level (`SALARY-FLOOR-RESEARCH.md:96-120`) | The posting's own sponsorship field (the addressability gate: `2026-11-16-job-outreach/README.md`, "the addressability gate" section) | A named human at the company who has agreed to take the referral | **OFLC wage data and the lottery selection rates** (`SALARY-FLOOR-RESEARCH.md:7`, `:149`). Third-party, dated, and it decides whether the other five beliefs matter at all. |

### 5.3 The artifact rows

One row per artifact. Every cell filled. "Carries" names the belief levels; "Cannot carry"
names what must not be attempted there.

| Artifact | Carries | Evidence level it actually reaches | Where it fails (link) | Fallback evidence | Encounter position | Must never claim |
|---|---|---|---|---|---|---|
| **Resume / CV** (1 page) | A1, A2 (weakly), A5 | **E1-E2.** It is an assertion surface; it can point at E4 but cannot be one. | **C3 and C4**: this is where "17 crates" and "68 tools" currently live (`RESUME-AI_INFRA-CORRECTED.md:24`), and where the reader infers seniority from counts. | Each figure replaced by a command + sha, or deleted. The corrected resume already models this (`:6-8`). | Not first. The resume is the thing that gets a candidate screened out before comp (`SALARY-FLOOR-RESEARCH.md:7`). | Any number without a command. "17 crates". "68 MCP tools". "Production-grade". A headcount, a revenue figure, a user count. |
| **Portfolio README** (`ishan-parihar`) | A1, A2, A3 | **E2**, with E4 links | **C2**: the 1,379 badge is a regex sum, and operant reads 0. This is the single highest-damage cell in the corpus. | Per-repo registry counts with their asserting tests. Keep the null lists; they are an asset (`portfolio-measurements.json`, `repos_null`). | 1st, but only after the badge is fixed. It is the landing page. | The aggregate MCP-tool number, in any form, until the method sentence sits in the same line. |
| **Project README** (`operant`, `sourcehound`, `holon`) | A1, A2, A3, A4 | **E2 → E1.** A README plus one runnable command is the cheapest path to E1. | **C1**: "agentic operating system" pattern-matches to "orchestrator" (`holon/docs/architecture/against-a-task-runner.md` exists for this reason). **C3**: stale crate/tool counts. | The architecture doc's "What this is not" section, promoted into the README's first screen. For sourcehound, the asserting test. | 1st. This is where the reader lands from the resume. | "Production-grade" (operant `README.md:44`). Crate counts that disagree with `Cargo.toml`. Tool counts that disagree with the registry. |
| **Live demo** (recorded or on a call) | A2, A3, A4 | **E3.** The only surface that reaches it. | **C3**: it must run on the day. A demo that needs a gateway, disk, or a live endpoint will fail in front of the reader, which is worse than no demo. | A recorded run with the command visible, plus the pinned sha; a scoped subset that runs on a clean machine. `operant`'s own docs warn the install "is a real job with real requirements" (`ARCHITECTURE.md:153-154`). | 2nd or 3rd, never 1st: it costs the reader time, so it must be earned by position 1. | That it is production. That it is unattended. Anything the scoped demo does not show. |
| **Benchmark / verification report** | A2, A3 | **E4.** The only artifact that is natively third-party. | **C2/C3**: it must state its own method limits or it becomes the 1,379 problem again. The existing example does this correctly (`webdev/technical-authority/docs/VERIFICATION.md:6-11`). | The asserting test's output, the CI badge, the dated snapshot with nulls. | 2nd, immediately after the first claim. This is the highest-surprise surface (Move 3). | A test count that is a static attribute count presented as a runner count. A green suite that is red on disk. |
| **Proposal / application note** (per role) | A1, A5, A6 | **E1-E2**, plus the role's own text as E4 | **C1**: it must be about their problem, not the candidate's catalog. The existing drafts already do this: Tenor's ask reads "like a spec for the candidate's own projects" (`ADDRESSABLE-ROLES.md:21`). | A scoped work sample: one small piece of their actual problem, done. The strongest available fallback, and it is E3-adjacent. | 1st, in the work-sample-first form recommended at `SALARY-FLOOR-RESEARCH.md:179`. | Any claim the named role did not ask for. Any implication of employment history. |
| **LinkedIn / profile surface** | A1 only | **E0-E1.** It is a search surface, not a proof surface. | **C2**: it is where unverifiable numbers travel furthest, because nobody checks a profile badge. | Point everything to the portfolio README and stop. | Never first. It is the path *to* position 1. | Every number that is not already proven elsewhere. The badge. |
| **Reference / attestation** | A4, A5 | **E4.** The strongest cell for authorship, and the only one the candidate does not control. | **C5**: an unavailable referee is worse than none, because the reader discounts the claim that needed one. | Upstream merged PRs (checkable without a referee), and the operator's own published measurement method. | 4th. | A referee who has not agreed. An employer that does not exist. The family business, presented as employment (see 5.5). |

### 5.4 The ordering, stated as a sequence

The reader must encounter, in this order:

1. **First: the category and one command.** "I build agent infrastructure. Here is the repo, here
   is the one command, here is what it prints." The command must be the one whose output is
   enforced by a test (sourcehound's 145), because that single fact carries A1, A2 and A3 at once
   and is the highest-surprise observation available (Move 3). *Do not open with the runtime's
   feature list, the LOC total, or the tool badge.*
2. **Second: one worked difficulty, one claim deep.** The reversible-registration design
   (`operant/docs/ARCHITECTURE.md:81-94`) or the "CLI and MCP cannot drift by construction"
   dispatch path (`sourcehound/docs/ARCHITECTURE.md:36-41`). One, not five. Depth is the signal;
   breadth is noise against this reference class.
3. **Third: evidence of operation over time.** 2,875 iteration commits in operant; a regression
   ledger where every row names the guard test that catches it again (`holon/AGENTS.md:168`,
   regression ledger); a heartbeat running every two minutes. This is what converts "wrote a repo"
   into "runs systems", which is the employee/contractor distinction the whole holon thesis rests
   on.
4. **Fourth: the limits and the addressability, together.** "I have not been on a team on-call
   rotation" and "this role must be filed at Level II or above, and here is the DOL number for
   your metro" (`RESUME-AI_INFRA-CORRECTED.md:103-108`;
   `SALARY-FLOOR-RESEARCH.md:96-120`). Putting the limitation and the ask in the same paragraph
   is the move: it makes the honesty legible as confidence rather than as weakness, and it gives
   the reader something to *do* with the visa fact rather than something to worry about.

A reader who stops after position 1 can still act. A reader who reaches position 4 has been told
the truth about the candidate's limits by the candidate, which is the only claim in this schema
that a competitor cannot copy cheaply.

### 5.5 What must never be claimed, and why

Each row names the claim, the reason, and the file that proves the reason. This is the axis with
the least tolerance for error, because every item here is a claim the reader can falsify in
under a minute, and one falsification discounts the rest.

| Never claim | Why | Evidence |
|---|---|---|
| **"17 crates"** (or any crate count that is not 7) | It is false. The workspace has seven members, and the README's own "8" is already stale because `operant-tools` was folded into `operant-core`. | `Cargo.toml:4-10`; `operant/docs/ARCHITECTURE.md:21`; `README.md:83`; commit `246d14cd` (iter-1239) |
| **"68 MCP tools"** or "~68 tools" | It is false, and its likely origin is a *test* count in a different document, which is worse: it means the number was copied across contexts without being read. | 88 registered names (`builtin.rs:299` + `sourcehound_composites.rs:138`); the 68 correction is about org tests at `operant/docs/ORG-AUTHORITY-DESIGN-REVIEW.md:167` |
| **"1,379 MCP tools"** as a capability count | It is a regex sum over 59 of 76 repos and reports operant as having zero tools when it has 88. It is the weakest public claim in the portfolio. | `portfolio-measurements.json` (`repos.operant.mcp_tools = 0`); `measure_repos.py:289,449-450`; `sourcehound/src/tools/registry.rs:471` |
| **"production-grade"** applied to operant | The project's own architecture doc says the opposite and says it deliberately. | `operant/README.md:44` versus `operant/docs/ARCHITECTURE.md:151-152` |
| **Any test count that has not been run today, at a named commit** | The newest suite log on disk is red, and the doc's figure is 2.8× the largest observed pass count. A reviewer who runs it finds a different number. | `operant/docs/ARCHITECTURE.md:134`; `operant/.final-test.log` (2,546 passed, 10 failed) |
| **Employment history that does not exist** | The candidate has none, and the visa analysis is built on that fact being handled openly rather than concealed. Concealment converts a survivable filter into a disqualifying lie. | `SALARY-FLOOR-RESEARCH.md:7`; `RESUME-AI_INFRA-CORRECTED.md:73-77` (self-employed, dated from Jul 2023) |
| **"US citizen" / "no sponsorship needed"** | The candidate is in Noida, India and requires sponsorship for US roles. Any implication otherwise ends the conversation at the first HR screen. | `RESUME-AI_INFRA-CORRECTED.md:1`, `:103-104` |
| **Production Go or Kubernetes depth** | The resume already refuses this claim, correctly: "Kubernetes is operator-level, not controller-authoring." Limrun asks for Go and Kubernetes and is the highest-paying target; claiming it would fail the interview. | `RESUME-AI_INFRA-CORRECTED.md:107-108`; `ADDRESSABLE-ROLES.md:41-42` |
| **That a target company will sponsor, without checking** | 6 of a 22-item ready queue were dead, and of 29 sourced jobs with a stated visa policy 17 explicitly exclude a candidate who needs sponsorship while only 2 will sponsor. The addressability field is stored `true` for 206 queue items with only 39 having any evidence. | `holon/docs/design/2026-11-16-job-outreach/README.md:63-65` (the addressability gate); `SOURCING-AT-SCALE.md:21-22` |
| **"Replaces Tavily and Firecrawl"** as a market claim | No external adoption evidence appears in any file read. It is defensible as a feature comparison and indefensible as a market statement. | `sourcehound/README.md:9` |
| **"Self-evolving"**, unglossed | It reads as hype and invites the reader to discount the narrow, real mechanism behind it. Say "retros that produce approved work items". | `holon/docs/INTENT.md:4`, `:86-88` |
| **That the big production venture runtime is running today** | The operator's own law says a document describing holon as the OS for those ventures "is a proposal awaiting a decision, never a fact about what is running today". Breaking this law in an interview would be the operator contradicting their own published rule. | `holon/docs/INTENT.md:90-99` |
| **Any number whose collection method is not stated in the same line** | This is the rule the operator's own credibility engine already enforces as law 1 and law 5, and it is the single habit that makes every other row in this table unnecessary. | `holon/docs/architecture/the-credibility-engine.md:194-196`, `:208-209` |

### 5.6 The one-line version of the schema

For each belief the buyer must hold, name the *most expensive to fake* evidence that satisfies it,
put that evidence first, and print the faking cost beside the claim so the reader never has to
guess which of your numbers is the load-bearing one. The candidate has already built the machine
that enforces this (`holon/tools/credibility/`); the schema is that machine pointed at a job
application instead of a repository.

---

## Appendix: what I did not verify

Named explicitly, because the task asked for uncertainty to be stated rather than hedged.

1. **operant's 7,168 test claim.** Could not reproduce. The only whole-suite log present is red
   (2,546 passed, 10 failed) and covers one binary. `docs/ARCHITECTURE.md:134` is UNVERIFIED.
2. **holon's test count.** The resume states 374 passed at `475127c` and 508 passed / 1 failed at
   `ec6f5ba` (`RESUME-AI_INFRA-CORRECTED.md:35-37`). I started a fresh run; it exceeded the wait
   window without emitting a summary. Reported as the resume's claim, not my measurement.
3. **sourcehound's test count.** The technical-authority verification doc records 291 static test
   markers and explicitly says they are not runner output (`docs/VERIFICATION.md:6-11`).
   UNVERIFIED as a runtime figure.
4. **All LOC and aggregate portfolio figures.** Taken from
   `ishan-parihar/portfolio-measurements.json`, measured 2026-11-11T17:45:08Z. I did not
   re-derive 3,331,208 lines across 76 repositories. The figures are internally consistent and
   carry their null lists, but they are the operator's measurement, not mine.
5. **The visa and prevailing-wage figures.** Taken from
   `holon/docs/design/2026-11-16-job-outreach/SALARY-FLOOR-RESEARCH.md`, which cites DOL OFLC
   Wage Year 2026-27 and the H-1B selection rates. I did not re-download the OFLC file or verify
   the lottery percentages against USCIS. They are load-bearing for section 5.1 A6 and should be
   re-checked before any application relies on them.
6. **stage-diagnostics.** Its README does not say what it is. I have not invented a description.