# CONTEXT PACK — context-pack-2026-11-23-linkedin-curation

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

# FILE: research/audits/context-pack-2026-11-23-linkedin-curation/B-DELTA.md (lines 1,80)

# DELTA — what changed since the 2026-11-23 profile round

## D1 — the prior round found three roles I had reported as absent `[LIVE]`

My first round claimed the profile had no Experience, Education or Skills section.
It was wrong: I read a lazy-loaded page. The prior reviewer caught the contradiction
and was right. The live `/details/` routes show:

| position | dates | duration | mode |
|---|---|---|---|
| Principal AI Agent Architect & Systems Engineer | Mar 2024 – Present | 2 yrs 9 mos | Hybrid |
| Creative Technologist & Algorithmic Systems Developer | Mar 2023 – Mar 2024 | 1 yr 1 mo | On-site |
| Lead Spatial Systems Designer & Architectural Project Manager | Aug 2019 – Mar 2023 | 3 yrs 8 mos | On-site |

Company line: `Design Aesthetics | Architecture and Interiors · Full-time · 7 yrs 4 mos · Noida`.

Education: IGNOU (BA Psychology Honours, Jul 2025 – Jun 2028), Sharda University
(B.Arch, Jul 2016 – Aug 2018), Rainbow English School (2003–2015).

Skills present: Artificial Intelligence, Rust, System Architecture, Model Context
Protocol, Multi-agent Systems, Agentic Workflows, Cognitive Architecture, Prompt
Engineering, Applied Machine Learning, LLM Evaluation.

## D2 — the tenure question, recomputed `[CERT]`

The operator challenged the 7-year claim: software work began in 2023, so 7 years
cannot be a software figure. That is correct.

| claim | anchor | elapsed to 2026-11-23 |
|---|---|---|
| professional practice (architecture + software) | 2019-08-01 | **7.31 yrs** |
| software / algorithmic development | 2023-03-01 | **3.73 yrs** |
| AI-titled agent work | 2024-03-01 | **2.73 yrs** |
| architecture-only span | 2019-08 → 2023-03 | **3.58 yrs** |

The profile records `years_total: 7` and `years_as_infra_builder: 3` — the latter
computed from 2023-07, which matches **no role date** on the live record.

## D3 — I published "7 yrs engineering" and it was wrong `[RETRACTED]`

After D2 I wrote `7 yrs engineering, 3 building agent systems` into the headline.
The operator objected: "engineering" reads as software engineering, so it imports
the exact confusion it was meant to avoid.

The headline now reads:

```
AI Infrastructure Engineer | Agent runtimes, MCP tooling & verifiable backend systems
(Rust, Python, TypeScript) | 3 yrs in software | Global Remote & Noida NCR
```

160 characters. The 7-year figure is deliberately **not** in the headline, because
LinkedIn already publishes it from the dates (`7 yrs 4 mos` on the company line) and
a headline claim that a visitor must reconcile against `2 yrs 9 mos` three lines
below is a liability.

## D4 — a live violation of the operator's own law `[CONFIRMED]`

The profile carries the title `Principal AI Agent Architect & Systems Engineer`,
live since Mar 2024. The operator's law L7, and Hydrogen's 2026-11-20 ruling, both
say Staff/Principal targeting is indefensible; the landing band is mid-level, or
entry-Senior on the 23.7% of postings admitting equivalents.

One résumé variant (`STAFF_ENGINEER_IC.md`) opens `Staff Engineer · AI
Infrastructure · Systems Architecture` — the same violation in the corpus.

## D5 — the source of truth is missing two roles `[CONFIRMED]`

`candidate-profile.yaml` `roles:` lists **one** role:

```yaml
- title: "Business Development & Infrastructure Lead"
  company: "Design Aesthetics"
  start: "2019-08"
  end: null
```

The live profile carries three. The Mar 2023 and Mar 2024 roles exist only on
LinkedIn, so the file every screen reads as the authority omits the two roles that
make the tenure defensible.

# SECTION A-ASK

# FILE: research/audits/context-pack-2026-11-23-linkedin-curation/A-ASK.md (lines 1,82)

# ASK — the curation decisions this round must settle

The profile sections exist and are populated. The question is no longer "what is
missing" — it is **what goes where, and what must not appear twice**.

## A1 — The tenure claim: what is the final wording?

Four candidate positions have been taken and rejected in turn:

| candidate | fate |
|---|---|
| `7 Yrs Exp` | rejected — true of the wrong thing; contradicted by `2 yrs 9 mos` below it |
| `7 yrs engineering, 3 building agent systems` | rejected — "engineering" imports the architecture/software confusion |
| `3 yrs in software` | current, unchallenged |
| no years figure at all | untested |

Settle it. Consider that LinkedIn computes tenure from dates regardless of the
headline, that a recruiter reads the headline and then scrolls, and that the
operator has now objected twice to a phrasing that overclaimed.

Deliverable: the exact final wording, and what it costs against each lane.

## A2 — Repo placement: which section owns which repository?

The same repository can appear in **four** places: About (bullet), Featured (card),
Projects (entry), Experience (bullet). Every duplicate is a line that must be
maintained twice and can drift.

Twelve `key_projects` exist. Decide the allocation:

- which three are **Featured** (and why those three)
- which go in **Projects**, and how many is too many
- which appear in the **About** bullets
- which appear in **Experience** bullets
- which appear in **none** of them

State the rule that governs placement, so a thirteenth project has an obvious home.

## A3 — About versus Experience: who says what?

The About and the Experience descriptions will both describe the same work. Where is
the line? Options:

- About carries the **narrative** (what I build, for whom), Experience carries the
  **evidence** (dates, repos, counts) — no overlap by construction
- About carries the **pitch**, Experience carries the **job description** — overlap
  tolerated because they are read at different depths
- some other split

Pick one and say what it forbids you from writing in each.

## A4 — Skills: how many, which three pinned?

LinkedIn allows 50, pins 3, weights the first 10. The profile currently carries 10+
skills including `Prompt Engineering`, which the prior round advised dropping.

Decide: the pinned three, the first ten in order, the total count, and whether
`Prompt Engineering` goes. Consider that a skill list is also a claim — every entry
invites "where did you use that?"

## A5 — The anti-redundancy audit

Given A2–A4, name **every place the same fact appears more than once** and rule on
each: keep both because the audiences differ, or cut one because it will drift.

This is the load-bearing question. A profile where the headline, About, Featured,
Projects and Experience all say "7,168 tests at ca33d4c" is five copies of one
number, and the day it changes, four of them are lies.

## A6 — What does the profile still structurally fail at?

Given three roles, one of them architecture, a non-CS degree, and 2 yrs 9 mos of
AI-titled work: which role families will still not convert, and is that acceptable
or does it need a different move (different title, different lane emphasis, a
deliberate omission)?

---

**Output contract.** For each of A1–A6: a **finding** (what is wrong and what it
costs), a **recommendation** (the exact wording or placement), and the **evidence in
this pack**. End with the single change that does the most work, and a list of what
to leave alone.

# SECTION C-LAW

# FILE: research/audits/context-pack-2026-11-23-linkedin-curation/C-LAW.md (lines 1,62)

# LAW — binding constraints, verbatim

## L1 — Remote-first; relocation is not on the table

Operator ruling, 2026-11-21. Profile: `remote_only: true`,
`visa_sponsorship_relocation: false`, `willing_to_relocate_developed: false`.
Any proposal implying willingness to relocate is void.

## L2 — Two market lanes, and they want different things

| | international | noida |
|---|---|---|
| currency | USD | INR |
| floor | 100,000/yr | 80,000/month (9.6 LPA) |
| anchor | 140,000/yr + equity | 150,000/month (18 LPA) |
| work modes | remote only | onsite, hybrid, remote |
| relocation | not available | domestic only |
| countries | US, UK, UAE, GE, CA, AU, SG | India + 6 NCR cities |

A proposal must say which lane it is written for. Note: 6 NCR cities (Noida,
Greater Noida, Ghaziabad, Gurugram, Faridabad, Delhi) plus Bengaluru, Hyderabad,
Pune — which are not NCR.

## L3 — Comp is never published

Not in the headline, not in the About, not in a project card. Comp is negotiated.

## L4 — Every figure must be true and sourced

Published aggregates are **not** publishable: `21` MCP servers and `1,379` tools are
computed over 74/76 repos, while the public GitHub surface is **48** repos. A
reviewer cannot verify the former against the latter. Per-server counts are the
sharper claim and the profile says so.

`31,102 tests` has **zero** hits in the profile and no row in the provenance
register. It is unsourced and must not appear.

## L5 — No CS degree, and no claim of one

`education.highest: B.A. Psychology (Honours) — In Progress`. IGNOU, Jul 2025 –
Jun 2028. Also Sharda University, B.Arch coursework, Jul 2016 – Aug 2018.

## L6 — One page, all 11 résumé variants

Operator ruling, 2026-11-22. The LinkedIn profile must not contradict the résumés.

## L7 — Titles: Staff and Principal are indefensible

Hydrogen, 2026-11-20: Staff/Founding targeting is indefensible. The landing band is
mid-level, or entry-Senior on the 23.7% of postings that admit equivalents. The live
profile has claimed `Principal` since Mar 2024 — a live violation.

## L8 — Settled by the prior round, do not re-litigate

- The profile **has** Experience, Education and Skills sections (three roles, three
  education entries, 10+ skills). My earlier claim that they were absent was wrong.
- `Design Aesthetics` is real employment since 2019-08, family firm, est. 1997.
- The years figures are 7.31 total / 3.73 software / 2.73 AI-titled. All three
  correct, different questions.
- `"AI-augmented"` is cut. It reads as a euphemism beside an architecture practice.
- `Open to work` is set to Recruiters-only; the founder-visibility gap is solved in
  the About copy, not with the green frame.

# SECTION E-PROFILE

# FILE: /home/ishanp/holon/capabilities/identity/sub-systems/professional/data/candidate-profile.yaml (lines 197,320)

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

# SECTION E-PRIOR

# FILE: research/audits/context-pack-2026-11-23-linkedin-curation/../context-pack-2026-11-23-linkedin-profile/RESPONSE.md (lines 1,224)

### 0. Meta-Question First — Is LinkedIn Optimisation a Displacement Activity Right Now?

**Verdict: Yes — LinkedIn *optimisation* is textbook displacement activity. A strict 60-minute *defect triage* is the only defensible work before sending applications.**

**The arithmetic and behavioral evidence:**
- **Funnel state:** `~61` live, scored openings queued `[IN-SAMPLE]` (`# SECTION A-ASK`, line 53); `0` applications sent in `40` days `[IN-SAMPLE]` (`# SECTION A-ASK`, line 54); stated urgency: `"Confident in competence, need income"` (`# SECTION E-STATE`, line 56).
- **Conversion arithmetic:** $\text{Interviews} = N_{\text{applied}} \times P(\text{screen} \mid \text{applied})$. At $N_{\text{applied}} = 0$, every hour spent lifting $P(\text{screen})$ yields **0 interviews**. Meanwhile, live engineering roles decay continuously (*assumption, not in evidence*: typical active hiring window is 2–6 weeks), meaning 40 days of non-submission has likely already cost real openings from the 61-role queue.
- **Documented avoidance trail inside this pack:** Between `2026-10-25` and `2026-11-23` (29 days inside the 40-day zero-send window), the operator executed at least eight internal truth-hygiene and schema cycles—re-running test suites, re-ruling fork definitions (`116 → 123 → 116 → 115`), auditing PyPI 404s, rewriting MCP regex detectors (`17 → 21`, `1,190 → 1,379`), refactoring `markets` YAML, rebuilding 11 one-page résumés, and assembling this multi-file LinkedIn audit pack (`# SECTION E-STATE`, lines 234–310; `# SECTION B-DELTA`, lines 26–28; `# SECTION C-LAW`, line 56). Commissioning multi-round LinkedIn positioning refinement is a continuation of that exact avoidance loop.

**Why I am still delivering the one-pass triage specification below (and the hard stopping rule):**
When you send applications from the 61-role queue, recruiters immediately cross-check your LinkedIn against your 1-page résumé. Right now, your live profile actively contradicts your résumés (`Design Aesthetics` as sole visible current role; stale/unsourced headline numbers; potentially empty Experience/Education/Skills). Burning warm applications on a broken verification page is avoidable in **≤60 minutes once**.

- **Hard Stopping Rule:** Spend **at most 60 minutes today** applying ONLY the Load-Bearing Tier-1 fixes in Section 7 below, then submit **≥10 applications from the 61-role queue within 24 hours**. Do not edit LinkedIn, `candidate-profile.yaml`, or the 11 résumés again until **≥20–30 applications** are out.
- **Falsifier:** If ≥20–30 targeted applications generate measurable LinkedIn profile views (*baseline view count is not in evidence*) with `<5%` screen conversion (*assumption*), *then* LinkedIn conversion is the active bottleneck and a second optimization pass is justified. Until then, application volume is the sole bottleneck.

---

### Pre-Audit: Pack Claims That Do Not Survive Scrutiny

Before designing fixes, four defects in the pack itself must be flagged (`CLAIMS TO AUDIT, not ground truth`):

1. **D2 vs. D3 structural contradiction (`[UNCONFIRMED]`):** `# SECTION B-DELTA` (lines 32–48, D2) claims `hasExperience: false, hasEducation: false, hasSkills: false` from `##` heading extraction on a 33,719-character page, yet D3 (`# SECTION B-DELTA`, lines 50–54) transcribes `Design Aesthetics | Architecture and Interiors` as the live current-position line. On LinkedIn's data model, the top-card current-position pill is populated by foreign key from an active Experience entry—it cannot exist with zero Experience entries. Moreover, `/overlay/about-this-profile/` is a modal over the base profile DOM, so returning an identical 33,719-character capture proves the scraper read the same un-scrolled/lazy-loaded viewport twice (evidenced by nav chrome `## 0 notifications` in the heading dump, lines 37–43), not that sections are empty.
   - **What settles it (60-second check):** Visit `/details/experience/`, `/details/education/`, and `/details/skills/` directly while signed in, and view `linkedin.com/in/ishan-parihar/` logged out.
2. **D1 missed a fourth numeric claim in the live headline — and it violates L4 (`[UNCONFIRMED]`):** `# SECTION B-DELTA` (lines 16–24) states *"Three numeric claims"* and audits `48`, `17`, and `1,190`, completely missing **`31,102 tests.`** (`# SECTION B-DELTA`, line 14). That number appears **nowhere** in `candidate-profile.yaml` (`not in evidence`). Summing every verified green test gate recorded in `# SECTION E-STATE` (lines 234–261) gives:
   $$5{,}537\text{ (operant scoped)} + 374\text{ (holon @ 475127c)} + 944\text{ (scorestrata)} + 626\text{ (tdg-rust)} + 192\text{ (deckmill)} + 35\text{ (project-genome)} = 7{,}708$$
   (or `9,339` using `operant`'s unconfirmed inherited `7,168`; note `holon` at head `ec6f5ba` is **not green**, `508 passed / 1 FAILED`, line 239). Keeping `31,102 tests` violates **L4**.
3. **Three unreconciled repo denominators in `candidate-profile.yaml`:** `# SECTION E-STATE` records `repos_public: 48` (non-fork owned, measured `2026-10-30`, line 295), `mcp_servers_built: "21"` over `"74 published repos"` (line 296), and `mcp_tools_total: "1,379"` over `"21 of 76 repos"` (line 297)—and cites `sourcehound` in the tools comment even though line 233 labels `sourcehound` a **private repo**. A technical reviewer inspecting 48 public GitHub repos cannot verify aggregates computed over 74 or 76 repos. Do not publish `21`/`1,379` as public-GitHub aggregates until the public-only subset is separated; cite per-repo verified counts instead (which L4 already endorses, `# SECTION C-LAW`, lines 40–41).
4. **Stale constraint collisions in `candidate-profile.yaml` and `C-LAW`:** `# SECTION E-STATE` lines 85 and 88–100 still state `"open to relocation with sponsorship"` and `"EXCLUDE India-based employers"`, contradicting L1 (`2026-11-21`) and L2 (`noida` lane, `2026-11-22`). Also, `# SECTION C-LAW` L2 (line 26) labels the `noida` city list `"9 NCR cities"`, whereas `# SECTION E-STATE` (lines 135–136) lists 6 NCR cities plus Bengaluru, Hyderabad, and Pune (not NCR).

---

### 1. Diagnosis as a Conversion Surface (10-Second Recruiter Read)

#### Finding
A recruiter landing on `linkedin.com/in/ishan-parihar/` experiences an immediate **verification collapse**:
- **Seconds 0–2 (Top Card):** Sees `Noida, Uttar Pradesh, India` (`[LIVE]`, `# SECTION B-DELTA`, line 82), current employer badge **`Design Aesthetics | Architecture and Interiors`** (`[LIVE]`, line 52), and the un-truncated first ~80 characters of the headline: `Agentic AI Systems Engineer & Operator | I ship production agentic infrastructur` (`[LIVE]`, lines 11–14). Immediate cognitive collision: *"AI-augmented architecture"* sitting beside *"Architecture and Interiors"* makes the subject look like an interior-firm marketer dabbling in AI tools.
- **Seconds 2–5 (Headline Tail & Open-to-Work):** Reads unverified volume claims (`48 repos · 17 MCP servers · 1,190 tools · 31,102 tests`) that contradict the résumé corpus (`21` / `1,379`), plus the hollow aphorism `Outcomes over protocols` (which literally contradicts bragging about Model Context **Protocol** two words earlier). Recruiters with Recruiter seats see `Prompt Engineer` listed in Open-to-Work (`[LIVE]`, line 74), actively down-leveling the profile; founders and hiring managers see no availability signal at all (`[LIVE]`, lines 78–79).
- **Seconds 5–10 (Below the Fold):** No About section (`[LIVE]`, `# SECTION A-ASK`, line 33), no clickable GitHub/project links (`[LIVE]`, `# SECTION B-DELTA`, line 85), no remote/work-authorization clarity (`[LIVE]`, lines 81–83), one 5-month-old Activity post (`[LIVE]`, line 48), and—if D2 is confirmed—no Experience, Education, or Skills sections (`[UNCONFIRMED]`, lines 32–47).

**Single strongest reason a recruiter will NOT shortlist him:** **Identity and proof failure.** The only visible organization is an architecture/interiors firm, zero verifiable software-engineering work history or clickable GitHub repos appear on the surface, and the headline contradicts his own résumé while pattern-matching to an unverified solo "vibe-coder."

**Defects ranked by lost interviews (not ease of fix):**
1. **Wrong primary current position (`Design Aesthetics`) + missing/unstructured Experience & Skills** — kills 100% of inbound Recruiter search indexing (if D2 holds) and breaks outbound résumé verification.
2. **Broken headline (stale/unsourced numbers, `"AI-augmented"`, `"Operator"`, zero core stack keywords, `"Outcomes over protocols"` self-contradiction)** — destroys both search click-through and technical credibility.
3. **Zero clickable proof (`Featured`/Projects GitHub URLs), no About section, and no remote/no-sponsorship statement** — forces a 10-second recruiter to hunt for code (they won't) and lets US/EU recruiters auto-reject `"Noida, India"` on assumed visa friction.
4. **Open-to-Work misconfiguration (`Prompt Engineer` tag; invisible to hiring managers/founders) + missing Education** — taints targeting and makes the profile look abandoned rather than intentionally non-traditional.
5. **Low reach (`532` followers / `469` connections) and stale Activity (1 post ~5 months ago)** — negligible lost interviews for outbound applications.

#### Recommendation
Treat LinkedIn strictly as a **verifiable landing page that mirrors the 1-page résumé**: invert the top-card position to AI infrastructure, populate/verify Experience + Skills + Education + 3 clickable Featured GitHub repos, replace the headline with clean truthful copy, and declare global-remote (no sponsorship) + Noida NCR availability in About. Ignore posting and follower growth entirely until active applications generate funnel data.

#### Evidence
- `# SECTION B-DELTA` (lines 11–86): live headline `[LIVE]`, D2 heading dump `[UNCONFIRMED]`, D3 current position `[LIVE]`, D4 reach `[LIVE]`, D5 Open-to-Work `[LIVE]`, D6 absences `[LIVE]`.
- `# SECTION E-STATE` (lines 203–297): verified roles, dates, and per-repo proof counts `[IN-SAMPLE]` / `[CERT]`.

---

### 2. Headline Rewrites (Three Distinct Theories)

#### Finding
The current 204-character headline attempts four jobs simultaneously and fails all four: it omits core searchable stack tokens (`Rust`, `Python`, `TypeScript`, `Backend`), carries two stale numbers (`17`, `1,190`) and one unsourced number (`31,102`, violating **L4**), wastes 71 characters on `"I ship production agentic infrastructure via AI-augmented architecture."`, and ends with `"Outcomes over protocols."` immediately after bragging about MCP (Model Context **Protocol**).

#### Recommendation
Below are three distinct, L1–L7-compliant rewrites (all `<220` chars, zero comp, zero CS claim, zero relocation implication, zero Staff/Principal inflation). **Default pick for immediate deployment: Rewrite 3** (best dual-lane outbound verification surface while sending the 61 queued applications). Switch to **Rewrite 2** only if pausing the Noida lane to focus solely on international DevTools/AI startups.

| Option | Theory | Exact Copy (Verified Char Count) | Lane Served | Wins | Loses |
|---|---|---|---|---|---|
| **Rewrite 1** | **Recruiter Search / Boolean Keyword Surface** — maximizes hits on LinkedIn Recruiter title + stack + YoE + location queries. | `AI Infrastructure & Backend Engineer \| Rust · Python · TypeScript \| MCP Servers, Multi-Agent Runtimes, LLM Tooling & APIs \| 7 Yrs Exp (3 Yrs AI Systems) \| Remote (Global) & Noida` **(178 chars)** | Dual-lane (strongest for Noida + agency/in-house sourcers) | Applied AI, AI Platform, Backend/AI Systems Engineer (Mid/entry-Senior) across NCR & remote sourcers. | Differentiation among technical founders/CTOs; reads like keyword soup; no concrete proof artifact above the fold. |
| **Rewrite 2** | **Technical Credibility / Verifiable Artifact Display** — treats LinkedIn as a 5-second proof check for outbound applications using L4's sharper per-repo counts. | `AI Systems & Infrastructure Engineer (Rust, Python, TS) \| Builder of operant (ReAct runtime, 5,537 verified tests) & openscript (113 MCP tools) \| 48 Public Repos \| Remote (Global, No Sponsorship Needed)` **(202 chars)** | International remote (primary); AI-native NCR startups (secondary) | Seed–Series B US/UK/EU/SG AI-native & DevTools startups, CTO-led hiring where GitHub code overrides pedigree. | Non-technical Noida recruiters (don't recognize `operant`/`ReAct`, may infer unavailable for Noida hybrid/onsite, misses `7 Yrs Exp`). *Check `48` is still live on GitHub before publishing.* |
| **Rewrite 3 *(Recommended)*** | **Human Positioning Statement** — tells a hiring manager in one breath what you build, in what stack, at what tenure, and where you work—zero hype, zero vanity stats. | `AI Infrastructure Engineer \| Building Agent Runtimes, MCP Tooling & Verifiable Backend Systems (Rust, Python, TypeScript) \| 7 Yrs Exp \| Global Remote & Noida NCR` **(161 chars)** | Balanced dual-lane (International remote + Noida NCR product teams) | Engineering managers, AI Platform / Systems / Backend leads in both remote startups and NCR product teams; zero L4 risk or buzzword recoil. | Exact-match Boolean searches for `"Software Engineer"` or `"LLM Engineer"` (must be covered in Skills/Experience); defers hard repo metrics to Featured/About. |

#### Evidence
- `# SECTION B-DELTA` (lines 11–29): verbatim headline and numeric staleness `[LIVE]`.
- `# SECTION C-LAW` (lines 8–67): L1 (no relocation), L2 (dual-lane declaration), L3 (no comp), L4 (sourced per-server counts preferred), L7 (`7 yrs` / `3 yrs`, Mid/entry-Senior only) `[CERT]`.
- `# SECTION E-STATE` (lines 203–204, 236, 295–296): `7`/`3` years `[CERT]`, `operant` `5,537` scoped verified tests `[IN-SAMPLE]`, `openscript` `113` MCP tools `[IN-SAMPLE]`, `48` public non-fork repos (`2026-10-30`) `[IN-SAMPLE]`, Rust/Python/TS stack `[IN-SAMPLE]`.

---

### 3. Settling the `"AI-Augmented"` Question

#### Finding
**Position: Cut `"AI-augmented architecture"` and `"AI-augmented builder"` completely from the headline and titles. Keep the *discipline* (architecture ownership + deterministic verification), expressed in engineering-native language, inside About and technical interviews.**

**Strongest counter-argument (the steelman for keeping it):**
1. *Market alignment in late 2026:* Lean, AI-native Seed–Series B startups actively prize engineers who orchestrate coding agents to achieve multi-language 5–10× delivery velocity rather than hand-typing boilerplate.
2. *Honesty & interview pre-qualification:* A self-employed, non-CS candidate claiming 48 repos across Rust, Python, and TypeScript will trigger LLM-usage suspicion anyway; declaring the workflow upfront filters out whiteboard-from-memory shops where he would fail a live coding round and selects for teams that evaluate shipped architecture and verification rigor (`# SECTION E-STATE`, lines 57, 207).

**Why the phrase still fails on balance—and fatally on *this* profile:**
1. *Commodity signaling:* By November 2026, almost every software engineer uses coding agents. Putting `"via AI-augmented architecture"` in a headline advertises the commodity input (prompting) while making you sound like a non-engineer trying to dress up vibe-coding in architectural jargon.
2. *Bayesian compounding with existing risk factors:* Paired with (a) no CS degree, (b) no prior salaried software-engineering employer on LinkedIn, and (c) huge solo volume claims (`48 repos`, `31,102 tests`), `"AI-augmented"` collapses a senior engineer's prior straight to **"prompt-generated repo farm with zero production debugging depth"**—killing the screen *before* they ever inspect `operant` or `scorestrata`.
3. *Local semantic collision:* Right next to `Design Aesthetics | Architecture and Interiors` (`# SECTION B-DELTA`, line 52), `"AI-augmented architecture"` momentarily reads as building-design software.

#### Recommendation
- **Delete** `"via AI-augmented architecture"` and `"AI-augmented builder"` from all public LinkedIn headings.
- **Reframe the real differentiator** around what senior engineers actually value: **deterministic systems, automated test gates, and verifiable production contracts** (already present in `narrative.hook`, `# SECTION E-STATE`, line 60).
- Save transparency about agent-assisted coding workflows for **technical screens and READMEs**—after you have earned the conversation, not as a self-handicapping warning label in your headline.

#### Evidence
- `# SECTION B-DELTA` (lines 11–14, 52): headline phrasing + visual collision with Design Aesthetics `[LIVE]`.
- `# SECTION E-STATE` (lines 57, 60, 181–193, 207): operator's intended `delivery_model`, `differentiator`, `hook`, and non-CS education `[CERT]`.

---

### 4. Solving the Current-Position Problem

#### Finding
Evaluating the three options against LinkedIn's actual UI mechanics, **L4** (truth), **L6** (résumé consistency), and **L7** (Design Aesthetics is real since `2019-08`; `7` total / `3` infra years):

- **Option (a) — Sole current AI role; drop Design Aesthetics entirely:** **Unacceptable.** Cuts visible tenure from `7.3` years to `3.3` years (breaking L7), opens a fatal **5-year unexplained gap** between leaving Sharda University (`2018`, `# SECTION E-STATE`, line 191) and `2023-07`, removes the candidate's *only* non-self-employed commercial organization, and violates **L6** against résumés that list Design Aesthetics or 7 years total experience.
- **Option (b) — Keep both; Design Aesthetics as a *prior* role (`2019-08 – 2023-06/07`), AI work as sole *current* role (`2023-07 – Present`):** **Strongest conversion optics, conditional on factual truth.** Eliminates hiring managers' moonlighting/split-focus objection ("will he run his family firm's marketing during our sprint?"), keeps all `7.3` continuous years intact, and presents a clean linear arc (4 yrs commercial web/automation infrastructure → 3+ yrs full-time AI infrastructure). **Constraint check:** `# SECTION E-STATE` currently records `end: null`, `status: "concurrent with independent practice"` (lines 215–216). Fabricating a `2023` end date if active operational employment continues would violate **L4** and **L6**.
- **Literal Option (c) — Keep Design Aesthetics as primary current, AI work as second current:** **Broken.** Leaves `Design Aesthetics | Architecture and Interiors` in the 2-second top-card slot, preserving the single worst mismatch on the profile.

#### Recommendation
1. **First, verify one factual question with yourself (`not in evidence`):** Did full-time/active operational employment at Design Aesthetics effectively end in `2023-07` (leaving only occasional unpaid/lightweight family site upkeep)?
   - **If YES → Choose Option (b):** Close Design Aesthetics at `2023-07` across LinkedIn, `candidate-profile.yaml`, and all 11 résumés simultaneously (preserving **L4** and **L6**).
   - **If NO (ongoing concurrent work is genuinely active) → Execute Modified Option (c) with Primary-Slot Inversion:**
     - List **`Independent AI Infrastructure Builder`** (`Self-Employed`, `Jul 2023 – Present`) **first** AND explicitly select it in LinkedIn's **Edit Intro → Current Position** dropdown so it replaces Design Aesthetics on the top card.
     - List **`Business Development & Infrastructure Lead`** — `Design Aesthetics` (`Aug 2019 – Present`) **second**, explicitly scoped in its description as **ongoing part-time/maintenance web & automation infrastructure** (`designaesthetics.co.in`, inbound lead automation) so employers do not assume full-time moonlighting. Do not claim unverified revenue, headcount, or client counts (`# SECTION E-STATE`, line 225).
2. **Exact-title alignment check (`not in evidence`):** Confirm the exact role title strings used on your 11 one-page résumés before saving so LinkedIn and the résumés match character-for-character (**L6**).

#### Evidence
- `# SECTION B-DELTA` (lines 50–65): live current-position contradiction `[LIVE]`.
- `# SECTION C-LAW` (lines 36–41, 55–67): L4, L6, L7 `[CERT]`.
- `# SECTION E-STATE` (lines 37–42, 189–226): dates (`2019-08`, `2023-07`, `end: null`), verified deliverables, and Sharda exit `2018` `[CERT]`.

---

### 5. Section Architecture & About Section (<200 Words)

#### Finding
The profile lacks the four conversion modules that make a non-CS, self-employed candidate credible in 10 seconds: (1) an **About** section establishing stack, proof, and work-authorization/location clarity, (2) clickable **Featured/Projects** GitHub links, (3) structured **Experience + Skills** matching recruiter filters, and (4) an honest **Education** section that owns the non-CS path without defensive rhetoric. Additionally, `Open to Work` currently signals `Prompt Engineer` (`[LIVE]`, `# SECTION B-DELTA`, line 74) and hides availability from non-Recruiter founders/CTOs (`lines 78–79`).

#### Recommendation

**A. Minimal Load-Bearing Section Architecture (in profile order):**
1. **Top Card / Intro:** Rewrite 3 headline; top-card Current Position = `Independent AI Infrastructure Builder`; Location = `Noida, Uttar Pradesh, India`; Contact/Website link = `https://github.com/ishan-parihar` (plus portfolio site if live—URL `not in evidence`).
2. **Open to Work:** Remove `Prompt Engineer`; set to `AI Infrastructure Engineer`, `AI Engineer`, `Backend Engineer`, `Systems Engineer`, `Software Engineer`. Keep LinkedIn's banner set to **Recruiters only** (avoid the green photo frame's adverse signal among US startup founders) and solve D5's founder-visibility gap by declaring availability explicitly in the final lines of **About**.
3. **About:** Exact copy below (`166` words).
4. **Featured (3 clickable proof cards):** Pin (1) `github.com/ishan-parihar/operant`, (2) `github.com/ishan-parihar/openscript`, (3) `github.com/ishan-parihar/scorestrata`. *(Do **not** pin `holon` until the failing YAML test at `ec6f5ba` is fixed, `# SECTION E-STATE`, line 239.)*
5. **Experience:** Two entries per Section 4 (`Independent AI Infrastructure Builder` with 4 bulleted repo deliverables + GitHub URLs; `Design Aesthetics` with strictly verified deliverables: `designaesthetics.co.in`, digital channels, inbound automation).
6. **Skills (verified from pack only — do not add unverified cloud/Docker certs unless true):** `Rust`, `Python`, `TypeScript`, `SvelteKit`, `Model Context Protocol (MCP)`, `AI Agents`, `Multi-Agent Systems`, `Backend Development`, `Systems Architecture`, `REST APIs`, `CLI Tooling`, `Vector Search`, `Browser Automation`, `Automated Testing`, `Pytest`, `Web Development`, `Workflow Automation`.
7. **Education (L5-compliant, non-defensive):** `Indira Gandhi National Open University (IGNOU)` — `B.A. Psychology (Honours)` (`2025 – 2028`, In Progress); optionally `Sharda University` — `B.Arch (Coursework, 2 years)` (`2016 – 2018`) to keep 2016–2019 transparent without claiming completion.

**B. About Section Copy (`166` words — strictly `<200` words, zero first-person throat-clearing, zero `"passionate about"`, L1–L7 compliant):**

> Production agent infrastructure, MCP tooling, and deterministic backend systems across Rust, Python, and TypeScript—backed by 7 years of professional work (3 years building AI infrastructure).
>
> Selected public repositories (github.com/ishan-parihar):
> • operant: Terminal-native ReAct agent runtime in Rust with persistent memory, CDP browser control, and MCP client/server (5,537 passing tests across 68 verified binaries).
> • openscript: AI-directed video pipeline across 9 Rust crates with 113 MCP tools and post-render verification.
> • scorestrata & tdg-rust: Deterministic Rust music compiler (944 passing tests) and Rust cognitive memory engine with MCP surface (626 passing tests).
> • switchpost & instagram-lyr: 26-platform automation (CLI, REST, MCP) and PyPI-published tooling.
>
> Commercial delivery: Built and maintain web infrastructure (designaesthetics.co.in), digital channels, and inbound enquiry automations for Design Aesthetics (est. 1997).
>
> Core stack: Rust, Python, TypeScript, SvelteKit, MCP, multi-agent orchestration, REST APIs, CLI architecture, vector search, automated testing.
>
> Target roles: Mid-to-Senior AI Infrastructure, Backend, or Systems Engineer. Open to global remote roles (no visa sponsorship required; no international relocation) and Noida / Delhi NCR teams (remote, hybrid, or onsite).

*(If Option (b) is factually confirmed, change `"Built and maintain"` to `"Built and operated"`.)*

**Tradeoff Made to Serve Both Audiences (L2):**
- *Traded away for the US remote-first technical recruiter:* Long-form architectural voice (governance/charters, `holon`'s Agentic-OS thesis) and pure "global open-source Rust specialist" focus—spent ~50 words instead on a scannable `Core stack` block, commercial Design Aesthetics credibility, and Noida hybrid/onsite availability.
- *Traded away for the Noida services recruiter:* Enterprise services buzzwords (Java/.NET/enterprise cloud/Agile team-size/SLA metrics—none of which are in evidence) and conventional corporate tenure framing; kept Rust/MCP public repositories front and center because verifiable code is this candidate's sole unfair advantage.

#### Evidence
- `# SECTION E-STATE` (lines 74–86, 118–148, 181–310): all project metrics, stack, eligibility, Design Aesthetics deliverables, and `instagram-lyr` PyPI status `[CERT]` / `[IN-SAMPLE]`.
- `# SECTION C-LAW` (lines 8–67): L1–L7 constraints `[CERT]`.

---

### 6. What This Profile Structurally Cannot Convert — And How That Reorders A1–A4

#### Finding
Two layers of role families will **never** convert regardless of headline or About copy:

**Layer 1 — Structurally Unconvertible *While* Experience, Education, and Skills Are Absent (if D2 is confirmed `[UNCONFIRMED]`):**
1. **All inbound LinkedIn Recruiter sourcing pipelines** (every role family): Recruiter boolean searches filter on structured `Skills`, Experience-computed `Years of Experience`, `Current Title`, and `Education`. Without them, the profile does not appear in search results.
2. **Corporate, Enterprise, & India GCC Engineering Roles** (FAANG, Fortune 500, Tier-1 product MNCs, large banks): Require verifiable structured employment dates and employer progression to clear HR screening.
3. **Structured Series B+ Scale-Ups with Dedicated Recruiting Ops:** Coordinators screen against rubric checklists before an engineering manager ever opens a GitHub link.

**Layer 2 — Structurally Unconvertible *Even After* All Sections Are Populated (Permanent Constraints from L1, L5, L7, and `E-STATE`):**
1. **Degree-gated roles (hard B.Tech / B.E. / MCA / CS degree filters):** **Tier-1/Tier-2 Noida & Indian IT services / outsourcing firms** (TCS, Infosys, Wipro, HCL, Cognizant, Accenture, body-shop consultancies), government/defense, and regulated enterprise ATS gates. `B.A. Psychology (In Progress)` (**L5**) fails automated degree screens regardless of copy.
2. **International On-Site / Hybrid / Visa-Sponsored Roles** (US, UK, EU, CA, AU, SG): Structurally excluded by **L1** (`willing_to_relocate_developed: false`, `work_authorization_* = false`).
3. **Staff / Principal / Large-Scale Distributed Core-Infra Roles:** Solo repositories plus a family architecture practice supply zero evidence of multi-team systems ownership, production high-concurrency on-call SLAs, or org-level leadership (already ruled out by **L7**).
4. **ML Research / Foundation-Model Training Scientist Roles:** No graduate research pedigree, publications, or training-cluster work in evidence (`not in evidence`); the portfolio is applied agentic/MCP systems engineering.
5. **Enterprise Client-Delivery Tech Lead Roles (Noida Services):** No evidenced engineering team management, enterprise client billing, or revenue/headcount metrics (`# SECTION E-STATE`, line 225).

#### Recommendation — How This Reorders A1–A4 (and Resolves L2's Dual-Lane Tension)
Look at the *only* buyer cohorts that **do** convert this profile: **technical founders, CTOs, and engineering managers at Seed–Series B remote-first AI/DevTools/SaaS startups (international, `$100k–$140k`) and product-minded AI engineering teams in Noida/NCR (`₹9.6–18 LPA`) who hire on inspectable code.**

Note the economics (`# SECTION C-LAW`, lines 20–24): assuming `~₹84–85/USD` (*FX rate not in evidence*), the international floor (`$100k` ≈ `₹84–85 LPA`) is **~4.7× the Noida anchor (`₹18 LPA`) and ~8.8× the Noida floor (`₹9.6 LPA`)**. And because traditional Noida *services* firms structurally reject non-CS self-employed candidates anyway (Layer 2 #1 & #5), **do not distort the profile to chase Noida services recruiters.** The Noida roles that *will* convert (NCR AI/product startups) want the exact same verifiable systems proof as US startups.

Accordingly, **A5 strictly reorders A1–A4 by conversion dependency:**
1. **A3 FIRST (Current Position + Experience/Skills/Education):** Without fixing the `Design Aesthetics` top-card contradiction and structured Experience/Skills, even founder-led outbound checks fail.
2. **A4 SECOND (About + Clickable Featured GitHub Proof):** Once a founder clicks from your application, one-click inspectable code (`operant`, `openscript`, `scorestrata`) and explicit `no sponsorship needed for remote` copy drive the screen invite.
3. **A2 THIRD (Cutting `"AI-augmented"`):** Removes the #1 technical-founder disqualifier ("vibe-coder") from the exact cohort that converts.
4. **A1 FOURTH / LAST (Headline Theory Choice):** Once false/unsourced metrics, `"AI-augmented"`, and `"Outcomes over protocols"` are removed, choosing between Rewrite 1, 2, or 3 is low-leverage compared to shipping applications.

#### Evidence
- `# SECTION B-DELTA` (lines 32–48): missing structured sections `[UNCONFIRMED]`.
- `# SECTION C-LAW` (lines 8–67): L1, L2 comp tables, L5 non-CS degree, L7 Mid/entry-Senior `[CERT]`.
- `# SECTION E-STATE` (lines 74–86, 181–193, 211–226): work authorization, education, and unevidenced commercial metrics `[CERT]`.

---

### 7. Ranked Fix List (Interviews Gained per Hour of Work: Load-Bearing vs. Cosmetic)

*Stated assumption:* Expected interviews/hour below assumes the candidate follows the stopping rule and submits **≥30–61 applications** immediately afterward. At `0` applications sent, every LinkedIn item has `0` interviews/hour.

#### Prerequisite Outside LinkedIn (Highest Leverage of All)
- **Rank 0 — Ship applications to the ~61 live scored openings (start with top 10 within 24 hours).** Moving $N_{\text{applied}}$ from `0 → 10+` is the only action that creates nonzero expected interviews.

#### Load-Bearing Fixes (Profile Is Actively Broken Without These — Execute in ≤60 Minutes Total Today)
1. **#1 — SINGLE CHANGE THAT DOES THE MOST WORK (`~20 min`, Load-Bearing):** Run the 60-second live check on `/details/experience/`, `/details/education/`, `/details/skills/` to resolve D2 vs. D3; add/fix **Experience** (`Independent AI Infrastructure Builder`, `Jul 2023 – Present`, with 4 bulleted repo links; `Design Aesthetics`, `Aug 2019 – Present` [or `Jul 2023` if Option b is factually confirmed]); and **invert the top-card Current Position dropdown** so `Independent AI Infrastructure Builder` replaces `Design Aesthetics | Architecture and Interiors`.
   - *Why #1:* Eliminates the #1 2-second rejection mismatch on every outbound résumé check, restores the verified 7-year tenure (**L7**), and enables LinkedIn title/YoE indexing.
2. **#2 (`~5 min`, Load-Bearing — highest ROI per *minute*):** Replace the headline with **Rewrite 3** (`161` chars), immediately eliminating stale/unsourced L4 violations (`17`, `1,190`, `31,102`), `"AI-augmented architecture"`, `"Operator"`, and `"Outcomes over protocols"`.
3. **#3 (`~25 min`, Load-Bearing):** Add the `166`-word **About** section (explicitly stating global remote / no sponsorship / no relocation + Noida NCR), pin 3 clickable **Featured** GitHub repos (`operant`, `openscript`, `scorestrata`), add the 17 verified **Skills**, and add honest **Education** (`IGNOU — B.A. Psychology (Honours), 2025–2028`).
4. **#4 (`~2 min`, Load-Bearing micro-fix):** Edit **Open to Work** target titles—delete `Prompt Engineer`, add `AI Infrastructure Engineer` / `Backend Engineer` / `Systems Engineer`.

#### Cosmetic / Displacement Right Now (Do NOT Touch Until ≥20–30 Applications Are Sent)
5. **Cosmetic / Deferred:** Debating or A/B-testing Rewrite 1 vs. Rewrite 2 vs. Rewrite 3 past 5 minutes without live recruiter click/view data.
6. **Cosmetic / Deferred:** Fixing `holon`'s failing YAML test (`ec6f5ba`) or reconciling the `48` vs. `74` vs. `76` repo denominators in `candidate-profile.yaml` (simply do not pin `holon` or cite `74`/`76` publicly right now).
7. **Pure Displacement:** Publishing LinkedIn posts, growing beyond `532` followers / `469` connections, designing banners, writing a long psychology-to-AI essay, or commissioning another profile-audit round while `~61` live openings sit unapplied.
