# CONTEXT PACK — context-pack-2026-11-23-linkedin-profile

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION B-DELTA

# FILE: research/audits/context-pack-2026-11-23-linkedin-profile/B-DELTA.md (lines 1,90)

# DELTA — what the live LinkedIn profile actually contains, measured 2026-11-23

Read live from `linkedin.com/in/ishan-parihar/` while signed in as the owner, over
BrowserOS neo. Every line below is transcribed from the rendered page, not recalled.

## D1 — the headline, verbatim

```
Agentic AI Systems Engineer & Operator | I ship production agentic infrastructure via
AI-augmented architecture. | 48 public repos · 17 MCP servers · 1,190 tools ·
31,102 tests. | Outcomes over protocols.
```

Three numeric claims. Measured against `candidate-profile.yaml`:

| claim | headline | profile | verdict |
|---|---|---|---|
| public repos | 48 | `repos_public: 48` | **correct** |
| MCP servers | 17 | `mcp_servers_built: 21` | **understates by 4** |
| MCP tools | 1,190 | `mcp_tools_total: 1,379` | **stale** — superseded 2026-11-11 |

The 1,190 counted 17 repos' decorators on 2026-11-02. 1,379 is the published aggregate
over 21 of 76 repos. The same figure was found and fixed in all 11 résumé variants on
2026-11-23; the LinkedIn headline was not in that corpus and still carries it.

## D2 — the profile has no Experience, Education or Skills section

Measured by heading extraction on the rendered page. The complete list of `##`
headings on the profile is:

```
0 notifications
Activity
Profile language
Public profile & URL
0 notifications total
```

`hasExperience: false`, `hasEducation: false`, `hasSkills: false`. Confirmed by a
second read through the `overlay/about-this-profile/` route, which returns the same
33,719-character page.

**The only substantive content on the profile is one Activity post from ~5 months ago.**

## D3 — the current-position line contradicts the positioning

```
Design Aesthetics | Architecture and Interiors
```

That is the family architecture practice. The profile's own
`current_employment` reads:

```yaml
status: self-employed
title: Independent AI Infrastructure Builder
company: Self-Employed
since: 2023-07
```

A recruiter reading the profile sees an architecture-and-interiors practice as the
current position. The AI-infrastructure work appears nowhere except the headline.

## D4 — reach, measured

| metric | value |
|---|---|
| followers | 532 |
| connections | 469 |

## D5 — the "Open to work" signal is recruiter-only

```
Open to work · Recruiters only
Artificial Intelligence Engineer, Prompt Engineer, Machine Learning Engineer and
Software Engineer roles
```

Set to **recruiters only**, so it is invisible to everyone else — including the
hiring managers and founders the outreach pipeline targets.

## D6 — what the profile does NOT say

Verified absent from the rendered page:

- no visa / work-authorization statement
- no continent or region availability beyond "Noida, Uttar Pradesh, India"
- no remote-work statement
- no comp expectation (correct — comp is negotiated, never published)
- no MCP, agent or backend **project** entries with links

# SECTION A-ASK

# FILE: research/audits/context-pack-2026-11-23-linkedin-profile/A-ASK.md (lines 1,58)

# ASK — the decisions this round must settle

Six decisions, each blocking a different part of the profile. For each, the
reviewer should give a **finding** (what is wrong and what it costs), a
**recommendation** (the specific change), and the **evidence** in this pack.

## A1 — What is the headline for?

The current headline makes four claims in 220 characters and two are numerically
wrong. Is the headline a keyword surface for recruiter search, a positioning
statement for a human reader, or a credibility display? These are different jobs
and the current one does all three badly.

Deliverable: three distinct rewrites, each with a stated theory, plus what each
wins and loses.

## A2 — Does "AI-augmented" survive?

The profile says "via AI-augmented architecture" and "AI-augmented builder". Is
that a strength, a hedge, or a liability? Take a position and defend it against
the strongest counter-argument.

## A3 — What is the current position?

Three options, all defensible:

- (a) self-employed AI-infrastructure work as sole current, architecture practice
  dropped
- (b) both, architecture practice as a prior role
- (c) architecture practice current, AI work as a second current position

Pick one. Say what each costs. Note that the architecture practice is real, is the
family firm, and has run since 2019-08 — dropping it is not free.

## A4 — What goes in the About section?

There is none. Write one, under 200 words, that survives being read by a US
remote-first technical recruiter AND a Noida services recruiter. State the
tradeoff you made to serve both.

## A5 — What will this profile never convert?

Given no Experience, Education or Skills section, name the role families that will
never convert regardless of headline quality. This is the question whose answer
should reorder A1–A4.

## A6 — Which fixes are load-bearing?

Rank every recommendation by interviews gained per hour of work. Separate
load-bearing (the profile is broken without it) from cosmetic (it reads better).
Say which single change does the most work.

---

**The meta-question:** the subject has ~61 live, scored openings queued and has
sent **zero applications in 40 days**. Is LinkedIn profile optimisation the right
thing to be doing at all right now, or is it a displacement activity? Answer this
first. If the answer is "it is displacement", say so plainly and stop.

# SECTION C-LAW

# FILE: research/audits/context-pack-2026-11-23-linkedin-profile/C-LAW.md (lines 1,72)

# LAW — the binding constraints on any LinkedIn proposal

Verbatim from the operator's own rulings and the candidate profile. A proposal that
violates one of these is not a tradeoff, it is wrong.

## L1 — Remote-first; relocation is not on the table

Operator ruling, 2026-11-21. The profile records:

```yaml
eligibility:
  remote_only: true
  visa_sponsorship_relocation: false
  willing_to_relocate_developed: false
```

Any proposal that implies willingness to relocate is void.

## L2 — Two market lanes, and they want different things

From `candidate-profile.yaml` `markets`:

| | international | noida |
|---|---|---|
| currency | USD | INR |
| floor | 100,000/yr | 80,000/month (9.6 LPA) |
| anchor | 140,000/yr + equity | 150,000/month (18 LPA) |
| work modes | remote only | onsite, hybrid, remote |
| relocation | not available | domestic only |
| countries | US, UK, UAE, GE, CA, AU, SG | India + 9 NCR cities |

A profile that serves one lane will under-serve the other. Any proposal must say
which lane it is written for.

## L3 — Comp is never published

Operator ruling. A profile that states a salary expectation is not a stronger
profile, it is a weaker negotiating position. If a proposal writes a number, it is
wrong.

## L4 — Every figure must be true and sourced

Two headline claims are already wrong (17 servers vs 21; 1,190 tools vs 1,379). The
profile records `mcp_tools_total: 1,379` as the published aggregate over 21 of 76
repos, and says explicitly that a per-server count is the sharper claim where one
exists.

## L5 — No CS degree, and no claim of one

```yaml
education:
  highest: B.A. Psychology (Honours) — In Progress
```

The profile's own résumé guidance says "does not claim one". Any proposal that
implies a CS degree, or that hides the education gap rather than positioning around
it, is void.

## L6 — The résumé corpus is 1 page, all 11 variants

Operator ruling, 2026-11-22: one page for everything. The LinkedIn profile is a
different surface with a different length budget, but it must not contradict the
résumés.

## L7 — Do not re-open settled rulings

- Design Aesthetics **is** the operator's architecture practice, real, running since
  2019-08. It is not a placeholder.
- The years figure is 7 total / 3 as an infrastructure builder. Both correct.
  Verified 2026-11-23 against arithmetic and 8/8 posted ranges.
- Staff/Principal titles are indefensible for this profile. Mid-level or
  entry-Senior only.

# SECTION E-STATE

# FILE: /home/ishanp/holon/capabilities/identity/sub-systems/professional/data/candidate-profile.yaml (lines 37,320)

  current_employment:
    status: "self-employed"
    title: "Independent AI Infrastructure Builder"
    company: "Self-Employed"
    since: "2023-07"

# ---------------------------------------------------------------------------
# Narrative (from resume-generation interview, 2026-08-07)
# ---------------------------------------------------------------------------

  narrative:
    throughline: "I build infrastructure for AI agents to operate at production scale."
    why_now: "Confident in competence, need income. Seeking roles that value output over appearance."
    differentiator: "Operator-mode delivery: I direct AI-augmented builds of production agentic infrastructure end-to-end — architect first, substrate chosen per project — and every claim the work makes carries its own verification, because knowing what the machine cannot check about itself is the operator's judgment. The psychology training is that judgment's foundation: understanding the humans the agents serve is the meta-skill of the agent era."
    target_archetype: "Systems that provide value, establish meaning, create impact, and support cultural development of the organization. Deep work and productive outcomes over staged appearances."
    boundaries: "Will not stake physical or mental well-being for the organization. Values deep-work and productive outcome, not box-timed attendances or staged appearances."
    hook: "Independent builder of AI-agent infrastructure whose proof ships with the work: measured test gates at pinned commits, deterministic systems, and governance that makes claims verifiable."
    education_story: "BArch to independent practice was an exploration of wide interests rather than hyper-specialization in an era where AI-agents can handle specialization. Chose to become a generalist AI-agents cannot replace. Pivot to psychology driven by understanding what differentiates humans and AI, personal interest in developmental psychology and sociology, desire to utilize AI-agents to create a better world."

# ---------------------------------------------------------------------------
# Eligibility & Work Authorization
# ---------------------------------------------------------------------------
# NUANCE: Ishan is an Indian citizen. For REMOTE roles he does NOT need
# sponsorship. For RELOCATION roles to developed countries, he DOES need
# visa sponsorship. The visa answer depends on the role type, not a flat "No".
# ---------------------------------------------------------------------------

  eligibility:
    visa_sponsorship_remote: false        # Remote roles: "No sponsorship needed"
    visa_sponsorship_relocation: false   # Chair 2026-11-21: relocation NOT pursued
    work_authorization_us: false          # Not authorized in US (need visa)
    work_authorization_eu: false          # Not authorized in EU (need visa)
    work_authorization_in: true           # Indian citizen — fully authorized (but see target_markets: NOT targeting Indian employment)
    work_authorization_uk: false          # Not authorized in UK (need visa)
    work_authorization_aus: false         # Not authorized in Australia (need visa)
    work_authorization_canada: false      # Not authorized in Canada (need visa)
    work_authorization_sg: false          # Not authorized in Singapore (need visa)
    work_authorization_uae: false         # Not authorized in UAE (need visa)
    willing_to_relocate_developed: false   # Chair 2026-11-21: relocation NOT pursued
    remote_only: true                     # Prefers remote but open to relocation with sponsorship
    eighteen_or_older: true

# ---------------------------------------------------------------------------
# Target Markets — HARD CONSTRAINT (2026-08-15)
# ---------------------------------------------------------------------------
# Ishan targets ONLY developed-country employment/contracts, remote OR with
# relocation sponsorship. He does NOT seek work in the Indian domestic market.
# This is a quality-of-work-culture decision, not a skills one: developed
# markets (US/UK/UAE/GE/CA/AU/SG) treat engineers as professionals with
# well-being protections; the Indian market's work culture and dignity norms
# are non-negotiable deal-breakers for him.
#
# Applies to: job search, outreach, proposals, resume targeting, platform
# filters. Every platform/location filter must include at least one of these
# markets and EXCLUDE India-based employers.
# ---------------------------------------------------------------------------

  # MARKETS -- one list, each block self-contained.
  #
  # A screen names ONE block by its `tag`. No block inherits from another and no
  # block is a default: inheritance is how two lanes would silently cross-
  # contaminate, and a default is how a forgotten tag would quietly score Noida
  # against a dollar floor.
  #
  # This replaces the former `target_markets:` mapping (removed 2026-11-22). That
  # block had ZERO code readers -- fit.py's geography rule was a hardcoded
  # `country == "IN"` test and its message merely CITED target_markets -- so it
  # was a declaration operators would edit while nothing read it. The campaigns
  # that named it in a rule string are all status:planning and no Python evaluates
  # that string.
  #
  # Each comp block is in its OWN currency. Rs 18 LPA and $140k are different
  # markets with different economics; converting one into the other would be a
  # silent judgement call, and the tiers in opportunity-recon/core/fit.py
  # (COMP_TIERS) are keyed by currency for exactly that reason.
  markets:
    - tag: international
      # The standing lane. Remote-first for developed-country employers.
      countries: [US, UK, UAE, GE, CA, AU, SG]
      cities: []
      excludes: [IN]
      work_modes: [remote]
      remote_only: true
      relocation_ok: false          # Chair 2026-11-21: remote-first, relocation NOT pursued
      sponsorship_ok: false
      currency: USD
      comp:
        anchor: 140000              # internal negotiation anchor -- NEVER printed
        floor: 100000               # first-offer acceptance floor, Chair-ruled
      compensation_basis: "developed-country (location-adjusted) market rates"

    - tag: noida
      # Chair 2026-11-22: a parallel domestic lane, where the candidate lives.
      # On-site, hybrid and remote are all acceptable -- the inverse of the
      # international lane's remote-only rule, which is the whole point of the tag.
      countries: [IN]
      cities: [Noida, Greater Noida, Ghaziabad, Gurugram, Faridabad, Delhi,
               Bengaluru, Hyderabad, Pune]
      excludes: []
      work_modes: [onsite, hybrid, remote]
      remote_only: false
      relocation_ok: true           # domestic NCR only -- NOT international
      sponsorship_ok: false         # no visa needed domestically
      currency: INR
      comp:
        monthly_floor: 80000        # Chair: "any package above 80k/month"
        annual_floor: 960000        # 80000 * 12 = Rs 9.6 LPA
        monthly_anchor: 150000      # Chair: "anchor is 1.5 INR LPM"
        annual_anchor: 1800000      # 150000 * 12 = Rs 18.0 LPA
        work_week_days: 5           # Chair: "5 days a week"
      compensation_basis: "Noida / Delhi NCR market rates"

  # Retained as a DERIVED view of markets[tag=international], because several
  # documents and rules still name it. It is not a second source: change the
  # international block above and this must be regenerated with it. A guard test
  # asserts the two agree, so the day they drift is a red test rather than a
  # silent contradiction.
  target_markets:
    countries:
      - {code: "US"}
      - {code: "UK"}
      - {code: "UAE"}
      - {code: "GE"}
      - {code: "CA"}
      - {code: "AU"}
      - {code: "SG"}
    employment_scope: "developed-country employers only"
    excludes: ["IN"]
    remote_ok: true
    relocation_ok: false
    sponsorship_ok: false
    currency: USD
    comp:
      anchor: 140000
      floor: 100000
    compensation_basis: "developed-country (location-adjusted) market rates"
    derived_from: "markets[tag=international]"

# ---------------------------------------------------------------------------
# Education
# ---------------------------------------------------------------------------

  education:
    highest: "B.A. Psychology (Honours) — In Progress"
    institutions:
      - name: "IGNOU"
        degree: "B.A. Psychology (Honours)"
        start: 2025
        end: 2028
        status: "in_progress"
      - name: "Sharda University"
        degree: "B.Arch (Coursework, 2 years)"
        start: 2016
        end: 2018
        status: "incomplete"

# ---------------------------------------------------------------------------
# Experience
# ---------------------------------------------------------------------------

  experience:
    # 2019-08 -> 2026-11 = 7.3 years of professional work, not 3. The 3 counted only the
    # independent AI practice (from 2023-07) and omitted Design Aesthetics entirely, so every
    # screen reading this file saw a third of the real record. Corrected 2026-11-21.
    years_total: 7
    years_as_infra_builder: 3
    current_role: "Independent AI Infrastructure Builder"
    domain: "AI Infrastructure, MCP, Multi-Agent Systems, Agentic Automation, SaaS"
    delivery_model: "AI-augmented builder — architects and ships complete systems (agentic infra, webdev, SaaS) via AI augmentation; repos carry the proof. Rust is one delivery stack among several, chosen per project — not an identity claim."
    # EMPLOYMENT, not a project. Three resume variants carried this role for months while the
    # profile -- the authority every screen reads -- had no record of it, so `years_total` said 3
    # against a 7.3-year record. A fact present in the corpus but absent from the source of truth
    # reads as verified everywhere and is verified nowhere. Confirmed by the operator 2026-11-21.
    roles:
      - title: "Business Development & Infrastructure Lead"
        company: "Design Aesthetics"
        company_note: "25-year-old architecture practice (est. 1997), Delhi NCR + Aligarh; family firm"
        start: "2019-08"
        end: null
        status: "concurrent with independent practice"
        location: "Noida, India"
        scope: >
          Owns the practice's business development and technical infrastructure: built and
          maintains its website (designaesthetics.co.in), created and runs its social-media
          presence, and designs the automations and campaigns that turn its online channel
          into inbound enquiries.
        verified_deliverables:
          - "designaesthetics.co.in -- built and maintained"
          - "social-media presence created and operated"
          - "automations and campaign infrastructure"
        # NOT claimed, because nothing evidences it: revenue, headcount, client count.
        # A figure goes here only when the practice's own records can source it.
    key_projects:
      # Order IS the outreach proof priority: opportunity-recon's brief
      # builder takes the top 3 in declared order when a posting has no
      # keyword match (core/outreach.py _pick_proof), and every link here is
      # published verbatim as a proof URL. Measured, linkable systems lead;
      # figures are only the proof-set ledger's commit-pinned ones. Entries
      # removed from this list (sourcehound — private repo, dead public
      # link) stay internal capability evidence elsewhere.
      - name: "operant"
        description: "Terminal-native ReAct agent runtime in Rust — persistent memory, skills, CDP browser, MCP client/server. Strongest measured gate in the portfolio. Two readings, recorded side by side 2026-10-25 because they disagree and neither is silently authoritative: the INHERITED figure is 7,168 tests passing / 0 failed at pinned commit ca33d4ca (this pool's other suites read the inherited figure as the profile's stated source of truth, so it is kept in its original form), but it COULD NOT BE REPRODUCED on 2026-10-25 — a full `cargo test --workspace` at that commit cannot compile operant-cli here (Disk quota exceeded at 19.1 GiB of a 24 GiB tmpfs, and its credential tests block on a live gateway run); the VERIFIED scoped measurement at that same commit is `cargo test --workspace --exclude operant-cli` = 68 binaries, 5,537 passed, 0 failed, 17 ignored, exit 0. Zero failures is verified on every binary that can run here; the inherited 7,168 is unrefuted and unconfirmed. Active development."
        link: "https://github.com/ishan-parihar/operant"
      - name: "holon"
        description: "Agentic-OS kernel — persistent AI employees in departments under a charter, governed and Chair-supervised. The flagship Agentic-OS proof set with project-genome. Re-derived directly 2026-10-25 at the pinned commits: GREEN at 475127c (374 passed / 0 failed, pytest); NOT GREEN at ec6f5ba (508 passed / 1 FAILED, pytest) — the failing test is a mini-YAML reader bug, tests/test_bridge_m4.py::YamlReader::test_it_reads_every_pools_yaml_the_way_a_yaml_library_does, where _mini_yaml strips backslashes that are literal inside YAML single-quoted scalars. Published public 2026-10-25."
        link: "https://github.com/ishan-parihar/holon"
      - name: "scorestrata"
        description: "Rust music compiler — plain-language brief to mastered, byte-identical WAV replay. Verified 2026-10-25 by `cargo test --workspace` at the pinned commit c5dc71b: 944 passed / 0 failed / 0 ignored (summed over 27 test result lines)."
        link: "https://github.com/ishan-parihar/scorestrata"
      - name: "tdg-rust"
        description: "Pure-Rust cognitive memory engine — (Content, Embedding, Telos) nodes, vector search, graph traversal, MCP tool surface. Verified 2026-10-25 by `cargo test --workspace` at the pinned commit 44e7f9b: 626 passed / 0 failed / 1 ignored (summed over 12 test result lines; counts identical across two runs). Legacy but working."
        link: "https://github.com/ishan-parihar/tdg-rust"
      - name: "deckmill"
        description: "Browserless Rust slide factory — 46 slide types, deterministic rendering with no browser dependency. Verified 2026-10-25 by `cargo test --workspace` at the pinned commit 18036f4: 192 passed / 0 failed / 0 ignored (1 test result line)."
        link: "https://github.com/ishan-parihar/deckmill"
      - name: "project-genome"
        description: "Repository governance as a skill — owned document roles, mutability classes, and a stdlib CLI (wake/ask/close) that checks them. 35/35 self-check cases. Published public 2026-10-25."
        link: "https://github.com/ishan-parihar/project-genome"
      - name: "openscript"
        description: "AI-directed video editing pipeline — MCP tool surface across 9 Rust crates, Hinglish Whisper transcription, post-render verification."
        link: "https://github.com/ishan-parihar/openscript"
      - name: "mysterium"
        description: "Developmental assessment engine — CLI + SvelteKit, 64-cell module architecture."
        link: "https://github.com/ishan-parihar/mysterium"
      # RENAMED, not deleted (corrected 2026-10-30 23:45 IST). This entry's
      # `name` was `social-forge` while its `link:` already pointed at
      # `ishan-parihar/switchpost`, so the profile described a repo by a name
      # that 301s away. Measured: github.com/ishan-parihar/social-forge is HTTP
      # 301 -> https://github.com/ishan-parihar/switchpost, private:false,
      # fork:false, pushed 2026-10-30T22:08:53Z. The registry (data/projects.yaml
      # and data/PROJECTS.md) already used the new slug exclusively, so this is
      # the profile catching up to its own registry. The corpus does not print
      # this slug (rewrite_resumes.py REMOVED_SLUGS), so no resume prose moves.
      # The `description` keeps "26 platforms", re-verified against the renamed
      # repo's own README line 111: "26 platforms (12 Tier-1 + 14 Tier-2), one
      # trait-based registry".
      - name: "switchpost"
        description: "Unified multi-platform social orchestration — MCP tool surface across 26 platforms, triple interface (CLI, REST, MCP)."
        link: "https://github.com/ishan-parihar/switchpost"
      # NOT PUBLISHED, and this is measured rather than inferred (2026-10-31).
      # pypi.org/pypi/linkedin-lyr/json, .../linkedin_lyr/json and
      # .../linkedin-lyr-server/json all return 404, as do both /simple/
      # endpoints, and the local clone has no dist/ artefact. The REPOSITORY is
      # public and pushes today (api.github.com 200, fork:true, private:false,
      # 2026-10-30T13:23:50Z) and pyproject.toml declares a [project.scripts]
      # entrypoint with 46 version tags to v5.1.0 -- built and versioned for
      # publication, not published. A 404 FROM the index is definitive, so this
      # entry is recorded as un-published rather than removed: the work exists
      # and only the availability claim was false.
      - name: "linkedin-lyr"
        description: "Agent-native LinkedIn CLI — AXI-compliant TOON output, packaged but not in the PyPI index."
        link: "https://github.com/ishan-parihar/linkedin-lyr"
      - name: "mindstrata"
        description: "Deterministic human-society simulation engine — byte-identical replay from seed."
        link: "https://github.com/ishan-parihar/mindstrata"
      - name: "c-suite-agents"
        description: "Multi-agent corporate runtime — role-based agent orchestration."
        link: "https://github.com/ishan-parihar/c-suite-agents"
    repos_total: 115        # 48 public non-fork + 67 private = 115 total OWNED non-fork (gh api graphql, isFork:false, ownerAffiliations: OWNER, affiliations: [OWNER], measured 2026-11-02T20:20Z, the same filter portfolio-ownership.json uses; re-verified 2026-11-01 against the same source with the definition stated). CORRECTED 2026-11-01: this field was briefly re-ruled to 123 on the theory that 116 had silently excluded the 7 public forks while its comment claimed to count everything. The theory was WRONG and the re-rule is reverted. 116 is right: the field's definition has always been TOTAL OWNED NON-FORK (48 + 68 = 116), which is the same definition the portfolio site's evidence.ts R24 row carries, and 123 is a different quantity (fork-inclusive) that this field does not claim to hold. Two numbers circulating under one label is the defect this field's comments exist to prevent, so the definition is now stated on the line rather than inferred. CORRECTED 2026-11-02: private moved from 68 to 67 -- one private repo left the account between 2026-11-01 and 2026-11-02, and the account now reads 119 repos total (115 non-fork + 4 forks) against yesterday's 123 nodes. The 123 detour is therefore not the only thing that moved this cell: the cell itself moved, and the earlier claim that private held at 68 across every measurement date was false. If a fork-inclusive total is ever wanted, it is a NEW field with its own name, never a re-ruling of this one. If a fork-inclusive total is ever wanted, it is a NEW field with its own name, never a re-ruling of this one.
    repos_public: 48       # 48 public non-fork, 2026-10-30, same single-source rule as repos_total above (authenticated REST cross-check reads 55 public INCLUDING forks, 48 excluding — the fork/ex-fork difference is the reason two numbers circulate). NUMBER-FAMILIES row 7 carries the dated measurement; cite the row and the date. This field was 69, then 67, then 67 — it has now moved in both directions, which is why the comment carries the rule rather than a bare number
    mcp_servers_built: "21"   # MEASURED 2026-11-11, superseding the "17" of 2026-11-02 (which in turn superseded the "20+" that cited only the README's MCP sections). A server is a process that SPEAKS the protocol, so the evidence is an entrypoint serving a transport: rust `impl ServerHandler` or `.serve(<transport>)`, python `FastMCP(` plus `mcp.run(`, typescript `new McpServer(` from the official SDK. Source files only -- a first pass that also matched an agent-session transcript under `.contexty/sessions/` counted pasted source as a server and has been fixed. Population is the 74 published repos. CORRECTED 2026-11-11: the 17 was FAITHFUL TO ITS OWN METHOD AND THE METHOD WAS BLIND. The engine's `MCP_TOOL_PATTERNS` matched only attribute-style registrations (the rust attribute `#[tool(`, the python decorator `@mcp.tool`, the typescript `registerTool(`), and a server that builds its tool list as DATA matched none of them. Four servers serve a real transport and register through their own registry, and every one of them measured 0: openscript 113 (`openscript-mcp/src/tools.rs` static array plus `hf::tool_definitions()`, 113 confirmed by running the repo's own `tool_definitions()`), holon 59 (`holon/mcp.py` `tools()`, stdio), artificial-route 13 (`ar-mcp`'s `Tool::ALL` plus `ar_tool_search`, its own `transport.rs` test asserts 13), memory-wire 4 (`crate::mcp`'s four `Tool::new` calls, mounted on stdio and HTTP). 17 + 4 = 21, and the count now comes from the detector reading each server's own registry rather than from a hand list. The 2026-10-28 audit's 5 remains correct for ITS population, the 18-row corpus registry; two numbers under one label is the defect these comments exist to prevent, so the population is named.
    mcp_tools_total: "1,379"   # `@.tool` decorators plus the four registry-shaped registrations, PUBLISHED population, engine row 2026-11-11T17:20:44Z, reported by 21 of 76 repos. Supersedes the "1,190" of 2026-11-02 (which counted 17 repos' decorators only). The 189 added are openscript 113, holon 59, artificial-route 13 and memory-wire 4. Per-server registry counts remain the sharper claim where they exist: sourcehound's own registry reads 156 at the current head, not the 23 a 2026-10-25 `sourcehound call --list` returned before the tool surface expanded. Cite a specific server's measured count when one is available, and the aggregate only with its reporting count.
    published_packages:
      # `published_` is the operative word and the list is read as a claim, so a
      # package that is not in the index may not sit in it. `linkedin-lyr` was
      # here with an `install:` row a reader would run and 404 on. Measured
      # 2026-10-31: absent from the PyPI index under every normalisation, and
      # no dist/ artefact locally. It is removed from THIS list and recorded on
      # the repos list above as un-published, because the corpus convention is
      # dating rather than deletion -- the work exists, the availability claim
      # did not.
      - name: "instagram-lyr"
        platform: "PyPI"
        install: "uvx instagram-lyr"

  # -----------------------------------------------------------------------
  # Federation knowledge base — cross-tree references for future correlation.
  # The my-projects docs tree is the MEASURED authority for proof claims: its
  # proof-set ledger pins every per-project test gate to a commit, and the
  # figures in key_projects above must agree with that ledger, not with any
  # README badge. Cross-tree paths are absolute with the tree named in prose
  # (the seam convention of that tree's IDENTITY-FEED.md rule 2). Read-only:
  # this store never copies KB content (RG-028 analog — one owner per fact).
  # -----------------------------------------------------------------------

# SECTION E-EDU

# FILE: /home/ishanp/holon/capabilities/identity/sub-systems/professional/data/candidate-profile.yaml (lines 180,320)

    highest: "B.A. Psychology (Honours) — In Progress"
    institutions:
      - name: "IGNOU"
        degree: "B.A. Psychology (Honours)"
        start: 2025
        end: 2028
        status: "in_progress"
      - name: "Sharda University"
        degree: "B.Arch (Coursework, 2 years)"
        start: 2016
        end: 2018
        status: "incomplete"

# ---------------------------------------------------------------------------
# Experience
# ---------------------------------------------------------------------------

  experience:
    # 2019-08 -> 2026-11 = 7.3 years of professional work, not 3. The 3 counted only the
    # independent AI practice (from 2023-07) and omitted Design Aesthetics entirely, so every
    # screen reading this file saw a third of the real record. Corrected 2026-11-21.
    years_total: 7
    years_as_infra_builder: 3
    current_role: "Independent AI Infrastructure Builder"
    domain: "AI Infrastructure, MCP, Multi-Agent Systems, Agentic Automation, SaaS"
    delivery_model: "AI-augmented builder — architects and ships complete systems (agentic infra, webdev, SaaS) via AI augmentation; repos carry the proof. Rust is one delivery stack among several, chosen per project — not an identity claim."
    # EMPLOYMENT, not a project. Three resume variants carried this role for months while the
    # profile -- the authority every screen reads -- had no record of it, so `years_total` said 3
    # against a 7.3-year record. A fact present in the corpus but absent from the source of truth
    # reads as verified everywhere and is verified nowhere. Confirmed by the operator 2026-11-21.
    roles:
      - title: "Business Development & Infrastructure Lead"
        company: "Design Aesthetics"
        company_note: "25-year-old architecture practice (est. 1997), Delhi NCR + Aligarh; family firm"
        start: "2019-08"
        end: null
        status: "concurrent with independent practice"
        location: "Noida, India"
        scope: >
          Owns the practice's business development and technical infrastructure: built and
          maintains its website (designaesthetics.co.in), created and runs its social-media
          presence, and designs the automations and campaigns that turn its online channel
          into inbound enquiries.
        verified_deliverables:
          - "designaesthetics.co.in -- built and maintained"
          - "social-media presence created and operated"
          - "automations and campaign infrastructure"
        # NOT claimed, because nothing evidences it: revenue, headcount, client count.
        # A figure goes here only when the practice's own records can source it.
    key_projects:
      # Order IS the outreach proof priority: opportunity-recon's brief
      # builder takes the top 3 in declared order when a posting has no
      # keyword match (core/outreach.py _pick_proof), and every link here is
      # published verbatim as a proof URL. Measured, linkable systems lead;
      # figures are only the proof-set ledger's commit-pinned ones. Entries
      # removed from this list (sourcehound — private repo, dead public
      # link) stay internal capability evidence elsewhere.
      - name: "operant"
        description: "Terminal-native ReAct agent runtime in Rust — persistent memory, skills, CDP browser, MCP client/server. Strongest measured gate in the portfolio. Two readings, recorded side by side 2026-10-25 because they disagree and neither is silently authoritative: the INHERITED figure is 7,168 tests passing / 0 failed at pinned commit ca33d4ca (this pool's other suites read the inherited figure as the profile's stated source of truth, so it is kept in its original form), but it COULD NOT BE REPRODUCED on 2026-10-25 — a full `cargo test --workspace` at that commit cannot compile operant-cli here (Disk quota exceeded at 19.1 GiB of a 24 GiB tmpfs, and its credential tests block on a live gateway run); the VERIFIED scoped measurement at that same commit is `cargo test --workspace --exclude operant-cli` = 68 binaries, 5,537 passed, 0 failed, 17 ignored, exit 0. Zero failures is verified on every binary that can run here; the inherited 7,168 is unrefuted and unconfirmed. Active development."
        link: "https://github.com/ishan-parihar/operant"
      - name: "holon"
        description: "Agentic-OS kernel — persistent AI employees in departments under a charter, governed and Chair-supervised. The flagship Agentic-OS proof set with project-genome. Re-derived directly 2026-10-25 at the pinned commits: GREEN at 475127c (374 passed / 0 failed, pytest); NOT GREEN at ec6f5ba (508 passed / 1 FAILED, pytest) — the failing test is a mini-YAML reader bug, tests/test_bridge_m4.py::YamlReader::test_it_reads_every_pools_yaml_the_way_a_yaml_library_does, where _mini_yaml strips backslashes that are literal inside YAML single-quoted scalars. Published public 2026-10-25."
        link: "https://github.com/ishan-parihar/holon"
      - name: "scorestrata"
        description: "Rust music compiler — plain-language brief to mastered, byte-identical WAV replay. Verified 2026-10-25 by `cargo test --workspace` at the pinned commit c5dc71b: 944 passed / 0 failed / 0 ignored (summed over 27 test result lines)."
        link: "https://github.com/ishan-parihar/scorestrata"
      - name: "tdg-rust"
        description: "Pure-Rust cognitive memory engine — (Content, Embedding, Telos) nodes, vector search, graph traversal, MCP tool surface. Verified 2026-10-25 by `cargo test --workspace` at the pinned commit 44e7f9b: 626 passed / 0 failed / 1 ignored (summed over 12 test result lines; counts identical across two runs). Legacy but working."
        link: "https://github.com/ishan-parihar/tdg-rust"
      - name: "deckmill"
        description: "Browserless Rust slide factory — 46 slide types, deterministic rendering with no browser dependency. Verified 2026-10-25 by `cargo test --workspace` at the pinned commit 18036f4: 192 passed / 0 failed / 0 ignored (1 test result line)."
        link: "https://github.com/ishan-parihar/deckmill"
      - name: "project-genome"
        description: "Repository governance as a skill — owned document roles, mutability classes, and a stdlib CLI (wake/ask/close) that checks them. 35/35 self-check cases. Published public 2026-10-25."
        link: "https://github.com/ishan-parihar/project-genome"
      - name: "openscript"
        description: "AI-directed video editing pipeline — MCP tool surface across 9 Rust crates, Hinglish Whisper transcription, post-render verification."
        link: "https://github.com/ishan-parihar/openscript"
      - name: "mysterium"
        description: "Developmental assessment engine — CLI + SvelteKit, 64-cell module architecture."
        link: "https://github.com/ishan-parihar/mysterium"
      # RENAMED, not deleted (corrected 2026-10-30 23:45 IST). This entry's
      # `name` was `social-forge` while its `link:` already pointed at
      # `ishan-parihar/switchpost`, so the profile described a repo by a name
      # that 301s away. Measured: github.com/ishan-parihar/social-forge is HTTP
      # 301 -> https://github.com/ishan-parihar/switchpost, private:false,
      # fork:false, pushed 2026-10-30T22:08:53Z. The registry (data/projects.yaml
      # and data/PROJECTS.md) already used the new slug exclusively, so this is
      # the profile catching up to its own registry. The corpus does not print
      # this slug (rewrite_resumes.py REMOVED_SLUGS), so no resume prose moves.
      # The `description` keeps "26 platforms", re-verified against the renamed
      # repo's own README line 111: "26 platforms (12 Tier-1 + 14 Tier-2), one
      # trait-based registry".
      - name: "switchpost"
        description: "Unified multi-platform social orchestration — MCP tool surface across 26 platforms, triple interface (CLI, REST, MCP)."
        link: "https://github.com/ishan-parihar/switchpost"
      # NOT PUBLISHED, and this is measured rather than inferred (2026-10-31).
      # pypi.org/pypi/linkedin-lyr/json, .../linkedin_lyr/json and
      # .../linkedin-lyr-server/json all return 404, as do both /simple/
      # endpoints, and the local clone has no dist/ artefact. The REPOSITORY is
      # public and pushes today (api.github.com 200, fork:true, private:false,
      # 2026-10-30T13:23:50Z) and pyproject.toml declares a [project.scripts]
      # entrypoint with 46 version tags to v5.1.0 -- built and versioned for
      # publication, not published. A 404 FROM the index is definitive, so this
      # entry is recorded as un-published rather than removed: the work exists
      # and only the availability claim was false.
      - name: "linkedin-lyr"
        description: "Agent-native LinkedIn CLI — AXI-compliant TOON output, packaged but not in the PyPI index."
        link: "https://github.com/ishan-parihar/linkedin-lyr"
      - name: "mindstrata"
        description: "Deterministic human-society simulation engine — byte-identical replay from seed."
        link: "https://github.com/ishan-parihar/mindstrata"
      - name: "c-suite-agents"
        description: "Multi-agent corporate runtime — role-based agent orchestration."
        link: "https://github.com/ishan-parihar/c-suite-agents"
    repos_total: 115        # 48 public non-fork + 67 private = 115 total OWNED non-fork (gh api graphql, isFork:false, ownerAffiliations: OWNER, affiliations: [OWNER], measured 2026-11-02T20:20Z, the same filter portfolio-ownership.json uses; re-verified 2026-11-01 against the same source with the definition stated). CORRECTED 2026-11-01: this field was briefly re-ruled to 123 on the theory that 116 had silently excluded the 7 public forks while its comment claimed to count everything. The theory was WRONG and the re-rule is reverted. 116 is right: the field's definition has always been TOTAL OWNED NON-FORK (48 + 68 = 116), which is the same definition the portfolio site's evidence.ts R24 row carries, and 123 is a different quantity (fork-inclusive) that this field does not claim to hold. Two numbers circulating under one label is the defect this field's comments exist to prevent, so the definition is now stated on the line rather than inferred. CORRECTED 2026-11-02: private moved from 68 to 67 -- one private repo left the account between 2026-11-01 and 2026-11-02, and the account now reads 119 repos total (115 non-fork + 4 forks) against yesterday's 123 nodes. The 123 detour is therefore not the only thing that moved this cell: the cell itself moved, and the earlier claim that private held at 68 across every measurement date was false. If a fork-inclusive total is ever wanted, it is a NEW field with its own name, never a re-ruling of this one. If a fork-inclusive total is ever wanted, it is a NEW field with its own name, never a re-ruling of this one.
    repos_public: 48       # 48 public non-fork, 2026-10-30, same single-source rule as repos_total above (authenticated REST cross-check reads 55 public INCLUDING forks, 48 excluding — the fork/ex-fork difference is the reason two numbers circulate). NUMBER-FAMILIES row 7 carries the dated measurement; cite the row and the date. This field was 69, then 67, then 67 — it has now moved in both directions, which is why the comment carries the rule rather than a bare number
    mcp_servers_built: "21"   # MEASURED 2026-11-11, superseding the "17" of 2026-11-02 (which in turn superseded the "20+" that cited only the README's MCP sections). A server is a process that SPEAKS the protocol, so the evidence is an entrypoint serving a transport: rust `impl ServerHandler` or `.serve(<transport>)`, python `FastMCP(` plus `mcp.run(`, typescript `new McpServer(` from the official SDK. Source files only -- a first pass that also matched an agent-session transcript under `.contexty/sessions/` counted pasted source as a server and has been fixed. Population is the 74 published repos. CORRECTED 2026-11-11: the 17 was FAITHFUL TO ITS OWN METHOD AND THE METHOD WAS BLIND. The engine's `MCP_TOOL_PATTERNS` matched only attribute-style registrations (the rust attribute `#[tool(`, the python decorator `@mcp.tool`, the typescript `registerTool(`), and a server that builds its tool list as DATA matched none of them. Four servers serve a real transport and register through their own registry, and every one of them measured 0: openscript 113 (`openscript-mcp/src/tools.rs` static array plus `hf::tool_definitions()`, 113 confirmed by running the repo's own `tool_definitions()`), holon 59 (`holon/mcp.py` `tools()`, stdio), artificial-route 13 (`ar-mcp`'s `Tool::ALL` plus `ar_tool_search`, its own `transport.rs` test asserts 13), memory-wire 4 (`crate::mcp`'s four `Tool::new` calls, mounted on stdio and HTTP). 17 + 4 = 21, and the count now comes from the detector reading each server's own registry rather than from a hand list. The 2026-10-28 audit's 5 remains correct for ITS population, the 18-row corpus registry; two numbers under one label is the defect these comments exist to prevent, so the population is named.
    mcp_tools_total: "1,379"   # `@.tool` decorators plus the four registry-shaped registrations, PUBLISHED population, engine row 2026-11-11T17:20:44Z, reported by 21 of 76 repos. Supersedes the "1,190" of 2026-11-02 (which counted 17 repos' decorators only). The 189 added are openscript 113, holon 59, artificial-route 13 and memory-wire 4. Per-server registry counts remain the sharper claim where they exist: sourcehound's own registry reads 156 at the current head, not the 23 a 2026-10-25 `sourcehound call --list` returned before the tool surface expanded. Cite a specific server's measured count when one is available, and the aggregate only with its reporting count.
    published_packages:
      # `published_` is the operative word and the list is read as a claim, so a
      # package that is not in the index may not sit in it. `linkedin-lyr` was
      # here with an `install:` row a reader would run and 404 on. Measured
      # 2026-10-31: absent from the PyPI index under every normalisation, and
      # no dist/ artefact locally. It is removed from THIS list and recorded on
      # the repos list above as un-published, because the corpus convention is
      # dating rather than deletion -- the work exists, the availability claim
      # did not.
      - name: "instagram-lyr"
        platform: "PyPI"
        install: "uvx instagram-lyr"

  # -----------------------------------------------------------------------
  # Federation knowledge base — cross-tree references for future correlation.
  # The my-projects docs tree is the MEASURED authority for proof claims: its
  # proof-set ledger pins every per-project test gate to a commit, and the
  # figures in key_projects above must agree with that ledger, not with any
  # README badge. Cross-tree paths are absolute with the tree named in prose
  # (the seam convention of that tree's IDENTITY-FEED.md rule 2). Read-only:
  # this store never copies KB content (RG-028 analog — one owner per fact).
  # -----------------------------------------------------------------------
