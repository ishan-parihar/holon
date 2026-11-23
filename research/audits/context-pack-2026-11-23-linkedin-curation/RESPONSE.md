### Pre-Audit: Pack Claims That Fail Scrutiny

Before making curation rulings, three claims in this pack do not survive inspection against `# SECTION E-PROFILE` and `# SECTION B-DELTA`:

1. **`"Twelve projects exist; nine are public and verified"` (`REVIEWER-PROMPT.md`) — UNSUPPORTED (`not in evidence`):** Auditing all 12 `key_projects` in `# SECTION E-PROFILE` (`candidate-profile.yaml`, lines 234–293) shows:
   - **5** have commit-pinned green test suites (`operant` scoped `5,537/0` [note: inherited `7,168` is unconfirmed], `scorestrata` `944/0`, `tdg-rust` `626/0` [marked `"Legacy"`], `deckmill` `192/0`, `project-genome` `35/35`).
   - **2** have verified non-test claims (`openscript` `113` MCP tools via runnable `tool_definitions()`, line 296; `switchpost` public non-fork + README line 111 `"26 platforms"`, lines 269–277).
   - **1** is **NOT GREEN at HEAD** (`holon` at `ec6f5ba`: `508 passed / 1 FAILED`, line 239).
   - **1** is a **public fork** and **unpublished on PyPI** (`linkedin-lyr`, `fork:true`, 404 on PyPI, lines 280–289).
   - **3** (`mysterium`, `mindstrata`, `c-suite-agents`) have **zero** verification or test evidence in the pack.
   Only **7** are non-fork with any verified claim, and only **5** have green test suites (4 non-legacy).
2. **Unreconciled employer structure between Live LinkedIn (`# SECTION B-DELTA`, D1 `[LIVE]`) and `candidate-profile.yaml` (`# SECTION E-PROFILE`, lines 205–225):** Live LinkedIn nests all three sequential roles—including `Principal AI Agent Architect & Systems Engineer` (`Mar 2024 – Present`, Hybrid)—under a single employer line: `Design Aesthetics | Architecture and Interiors · Full-time · 7 yrs 4 mos · Noida`. Meanwhile, `candidate-profile.yaml` records `current_role: "Independent AI Infrastructure Builder"` (from `2023-07`) concurrent with a single `Design Aesthetics` role (`Business Development & Infrastructure Lead`, `2019-08 – null`). Which structure matches factual employment and the 11 one-page résumés (**L4**, **L6**) is **not in evidence** and must be resolved by the operator.
3. **Zero verified public Python or TypeScript green repos in `key_projects`:** Every verified green non-fork project in `# SECTION E-PROFILE` is **Rust** (`operant`, `openscript`, `scorestrata`, `tdg-rust`, `deckmill`; `switchpost` also uses a `"trait-based registry"`, i.e., Rust, line 275; `project-genome`'s language is `not in evidence`). `holon` (Python) is red at HEAD, `linkedin-lyr` (Python) is a fork, and `mysterium` (SvelteKit/TS) is unverified.

---

### 1. The Tenure Wording (A1)

#### Finding
The current live headline (`160` chars, `# SECTION B-DELTA`, D3) carries `| 3 yrs in software`. It fails on four counts:
1. **Imminent drift (redundancy failure):** Software/algorithmic work started `2023-03-01`, giving **`3.73 yrs`** elapsed as of `2026-11-23` (`[CERT]`, `# SECTION B-DELTA`, D2). In **98 days** (`2027-03-01`), it crosses `4.00 yrs`, making `3 yrs in software` stale unless manually edited—while LinkedIn Experience already auto-computes tenure (`3 yrs 9 mos` inclusive across the Mar 2023 + Mar 2024 roles; `7 yrs 4 mos` total) with zero maintenance.
2. **Visual contradiction:** A visitor reading top-to-bottom sees **`3 yrs in software`** (headline), **`7 yrs 4 mos`** (company rollup), and **`2 yrs 9 mos`** (current role)—three conflicting figures within two scroll lengths.
3. **Self-down-leveling:** Rounding `3.73 yrs` down to `3 yrs` surrenders nearly 9 months of real software tenure right above the fold, weakening positioning for both the `$100k–$140k` international lane (**L2**) and the `23.7%` entry-Senior band (**L7**).
4. **Redundancy violation:** Experience dates already own tenure. Repeating a decaying integer in the headline violates single-owner-per-fact.

#### Recommendation
**Drop all years figures from the headline (and from About). Let LinkedIn Experience dates be the sole owner of tenure.**

**Exact final headline (`140` chars; `128` chars if `TypeScript` is cut per Item 4):**
```
AI Infrastructure Engineer | Agent runtimes, MCP tooling & verifiable backend systems (Rust, Python, TypeScript) | Global Remote & Noida NCR
```

**What omitting a headline years figure costs against each lane (`# SECTION C-LAW`, L2 `[CERT]`):**
- **International Remote lane (`$100k` floor / `$140k + equity` anchor):** **Net positive (near-zero cost).** Technical founders, CTOs, and AI startup hiring managers screen on stack + shipped proof (`Featured`) and check Experience dates for chronology; LinkedIn Recruiter YoE filters parse structured Experience dates rather than headline prose *(assumption, not in evidence)*. Removing `"3 yrs"` stops voluntarily signaling junior/lower-mid before proof is seen.
- **Noida / Delhi NCR lane (`₹80k/mo` floor / `₹1.5 LPM` anchor):** **Minor scan friction, low cost.** High-volume NCR agency sourcers sometimes skim headline YoE to bucket `3–5 YOE` vs. `7+ YOE`; without it, they must glance at Experience (`3 yrs 9 mos` software/AI, `3 yrs 8 mos` architecture). That minor friction is strictly cheaper than either (a) triggering an overclaim rejection (`7 yrs` when 3.58 yrs was architecture) or (b) capping comp negotiations early with `"3 yrs"`.

#### Evidence in This Pack
- `# SECTION B-DELTA` (D1 `[LIVE]`, D2 `[CERT]`, D3 `[RETRACTED]`/`[LIVE]`): exact elapsed figures (`7.31` / `3.73` / `2.73` / `3.58` yrs), live Experience durations (`7 yrs 4 mos`, `2 yrs 9 mos`, `1 yr 1 mo`, `3 yrs 8 mos`), and live `160`-char headline.
- `# SECTION C-LAW` (L2, L4, L7 `[CERT]`): dual-lane comp targets, truth requirement, mid-level / entry-Senior (`23.7%`) landing band.

---

### 2. Repo Placement (A2)

#### Finding
`# SECTION E-PRIOR` (Section 5 & 7) duplicated the same repositories across **three** sections simultaneously (About bullets, Featured cards, and Experience bullets—e.g., `operant` + `5,537` tests in both About and Featured). Adding a `Projects` section creates a fourth drift point. Worse, `# SECTION E-PROFILE` shows that 9 of the 12 `key_projects` fail at least one of: green HEAD verification, non-fork status, non-legacy status, lane relevance, or non-redundancy.

#### Recommendation
**Use Featured (strictly 3 cards) as the sole home for public OSS repositories and their commit-pinned verification figures. Delete/omit the LinkedIn `Projects` section entirely. Put zero OSS repo slugs in About or Experience.**

| Section | Count | Assigned Repos | Justification |
|---|---|---|---|
| **Featured** | **3** | `operant`, `openscript`, `scorestrata` | Above-the-fold, clickable proof cards. Sole owner of OSS repo slugs and commit-pinned counts. |
| **Projects** | **0 (DELETE)** | *None* | Low-visibility section below Education; all remaining 9 repos are either red at HEAD, unverified, legacy, forked, off-lane, or redundant with Featured Rust proof. **How many is too many:** any count `>0` here while Featured holds 3 (and strictly `>2` even if future non-Rust repos qualify, or `>5` total). |
| **About** | **0** | *None* | Featured sits directly below About; naming repos in About duplicates links and counts within 150 vertical pixels. |
| **Experience** | **0 (of the 12 OSS repos)** | *None* | Experience owns dates, employer scope, and the non-OSS commercial deliverable `designaesthetics.co.in`—never Featured OSS slugs/metrics. |
| **None (GitHub only)** | **9** *(+1 outside list)* | `holon`, `tdg-rust`, `deckmill`, `project-genome`, `switchpost`, `mysterium`, `linkedin-lyr`, `mindstrata`, `c-suite-agents` *(and `instagram-lyr`)* | See disposition below. |

**One-axis justification for each Featured pick (what a stranger can verify in one click):**
1. **`operant`** (`https://github.com/ishan-parihar/operant`) — **One-click proof:** Largest verified agent runtime and MCP client/server in the portfolio (`5,537` passing tests / `0` failed across 68 binaries via `cargo test --workspace --exclude operant-cli` at commit `ca33d4ca`; **do not** cite the unconfirmed inherited `7,168`).
2. **`openscript`** (`https://github.com/ishan-parihar/openscript`) — **One-click proof:** Largest inspected MCP tool registry (`113` MCP tools across 9 Rust crates, verifiable directly in `openscript-mcp/src/tools.rs` via `tool_definitions()`), satisfying **L4**'s preference for sharp per-server counts over unpublishable aggregates.
3. **`scorestrata`** (`https://github.com/ishan-parihar/scorestrata`) — **One-click proof:** Clean, zero-failure full-workspace `cargo test --workspace` (`944` passed / `0` failed / `0` ignored at `c5dc71b`), proving deterministic systems engineering beyond LLM glue code.

**Disposition of the 9 excluded `key_projects` (all → None / GitHub only):**
- `holon`: **NOT GREEN at HEAD** (`ec6f5ba`: `508 passed / 1 FAILED`, YAML reader bug). First candidate to displace a Featured card *only after* HEAD is green (adds missing Python proof).
- `tdg-rust`: Explicitly marked `"Legacy but working"`—do not advertise legacy code.
- `deckmill`: Verified green (`192/0`), deterministic Rust—redundant with `scorestrata` (`944/0`).
- `switchpost`: Public non-fork (`26` platforms, CLI/REST/MCP), but has no commit-pinned test gate in the pack and uses a Rust trait-based registry (redundant language).
- `project-genome`: Small internal meta-governance skill (`35/35`), niche vocabulary (`charter`, `mutability classes`) that does not convert external infra recruiters.
- `mysterium`, `mindstrata`, `c-suite-agents`: Zero verification/test evidence in the pack; `mysterium` and `mindstrata` are off-lane (reinforce non-CS hobbyist bias), and `c-suite-agents` triggers generic "agent wrapper" skepticism.
- `linkedin-lyr`: **`fork:true`**, unpublished on PyPI (404), and displaying a LinkedIn automation CLI *on LinkedIn* invites ToS scrutiny.
- *(Outside the 12: `instagram-lyr` in `published_packages` is a social-media CLI—off-lane for AI Infrastructure/Backend → None.)*

**Governing Placement Rule (for Project #13 and beyond):**
A repository appears on LinkedIn **if and only if** it passes all five gates:
1. **Public, owned, non-fork** (`private: false`, `fork: false`).
2. **Verified green at current HEAD** with a reproducible, commit-pinned count (zero failing tests, zero unconfirmed inherited figures, **L4**).
3. **On-lane** (AI infrastructure, agent runtimes, MCP, or production backend/systems).
4. **Non-legacy and orthogonal** (adds a proof axis—e.g., Python/TS production backend or distinct systems surface—not already covered).
5. **Strict 1-in, 1-out cap on Featured (max 3); `Projects` stays deleted (0).** A qualifying 13th project (such as a fixed, green `holon`) enters Featured only by **displacing** the weakest incumbent (`scorestrata` or `openscript`); the displaced repo lives exclusively on GitHub.

#### Evidence in This Pack
- `# SECTION E-PROFILE` (`candidate-profile.yaml`, lines 234–309): all 12 `key_projects` descriptions, verification states, commit hashes, fork/PyPI status, `openscript` `113` tools, `instagram-lyr`.
- `# SECTION C-LAW` (L4 `[CERT]`): prohibition on 74/76-repo aggregates and unsourced metrics; preference for per-server verified counts.

---

### 3. About versus Experience (A3)

#### Finding
Allowing About to carry a repo-and-metrics pitch while Experience carries job descriptions guarantees drift: test counts, tenure integers, employer deliverables, and skill lists end up duplicated across two to four sections (exactly as happened in `# SECTION E-PRIOR`, Section 5). Furthermore, live Experience currently carries a **live L7 violation** (`Principal AI Agent Architect & Systems Engineer`, `# SECTION B-DELTA`, D4 `[CONFIRMED]`) and contradicts `candidate-profile.yaml` (`# SECTION B-DELTA`, D5 `[CONFIRMED]`).

#### Recommendation
**Adopt Strict Functional Partition (Zero Overlap by Construction):**
- **About owns:** Engineering philosophy, target domain, neutral career-arc bridge (zero numbers), and explicit dual-lane availability/work-authorization (solving the `Open to Work` Recruiters-only founder gap per **L8**).
- **Experience owns:** Structured chronology (dates/tenure), employer identity, truthful L6/L7-compliant titles, role scope, architectural responsibilities, and commercial employer deliverables (`designaesthetics.co.in`, digital channels, inbound enquiry automations).
- **Featured owns:** Clickable OSS repo slugs and commit-pinned verification counts.

**What each section is FORBIDDEN from saying:**

| Section | Strictly Forbidden |
|---|---|
| **About** | Any date or year count (`7 yrs`, `3 yrs`, `2019`, `2023`); any OSS repo name or test/tool count (`operant`, `5,537`, `113`, `48 repos`); any employer name or client URL (`Design Aesthetics`, `designaesthetics.co.in`); any `Core stack:` keyword dump; `"AI-augmented"` (**L8**); comp (**L3**); Staff/Principal (**L7**); CS-degree claims (**L5**). |
| **Experience** | Any Featured OSS repo slug or commit-pinned metric (`operant`, `openscript`, `scorestrata`, `5,537`, `113`, `944`); any availability / remote / visa / target-role pitch; any unverified commercial metric (revenue, headcount, client count — `# SECTION E-PROFILE`, line 225); Staff/Principal titles (**L7**); `21`/`1,379`/`31,102` (**L4**). |

**Exact About Copy (`96` words — zero dates, zero repo slugs, zero metrics, zero employer names, zero stack dump, L1–L8 compliant):**
> I design and build agent runtimes, Model Context Protocol (MCP) tooling, and deterministic backend systems—prioritizing verifiable execution, automated test gates, and reproducible builds over fragile glue code.
>
> My background bridges architectural project systems and full-time software engineering, bringing strict specification discipline to multi-agent orchestration and developer infrastructure. Inspectable code and verification counts are pinned in Featured below; full role chronology is in Experience.
>
> Open to mid-level and entry-senior AI Infrastructure, Backend, and Systems Engineering roles: global remote (no visa sponsorship required; no international relocation) and Noida / Delhi NCR (remote, hybrid, or onsite).

**Experience Restructuring Rules (exact résumé strings `not in evidence` — must match the 11 résumés character-for-character per L6):**
1. **Immediately strip `Principal`** from the `Mar 2024 – Present` role (**L7**). Retitle to `AI Infrastructure Engineer` or `AI Systems Engineer` (matching the 11 résumés, and simultaneously strip `Staff Engineer` from `STAFF_ENGINEER_IC.md` per `# SECTION B-DELTA`, D4 `[CONFIRMED]`).
2. **Resolve the factual employer split (`not in evidence`):** Confirm whether `Mar 2023 – Present` was factually performed inside `Design Aesthetics` or as an independent practice, then make LinkedIn, `candidate-profile.yaml` (`roles:`), and all 11 résumés tell the exact same employer/date story (**L4**, **L6**).
3. **Scope bullets cleanly:** Software/AI roles describe system responsibilities (`agent runtime architecture, MCP server/client design, deterministic backend pipelines, automated testing` — pointing once to `"Public code linked in Featured"` without copying slugs or numbers). The `Design Aesthetics` commercial/architecture scope lists only verified deliverables (`designaesthetics.co.in`, digital channels, inbound enquiry automations, and `2019–2023` spatial/architectural project delivery).

#### Evidence in This Pack
- `# SECTION B-DELTA` (D1 `[LIVE]`, D4 `[CONFIRMED]`, D5 `[CONFIRMED]`): live three-role table, `Principal` violation, `STAFF_ENGINEER_IC.md` violation, `candidate-profile.yaml` mismatch.
- `# SECTION C-LAW` (L1–L8 `[CERT]`): remote/no-relocation, dual-lane availability, no comp, sourced figures, no CS claim, résumé alignment, no Staff/Principal, founder-visibility gap solved in About.
- `# SECTION E-PROFILE` (lines 211–226): verified `Design Aesthetics` deliverables and explicit ban on unverified revenue/headcount/client counts.

---

### 4. Skills (A4)

#### Finding
The live Skills section (`# SECTION B-DELTA`, D1 `[LIVE]`) carries 10+ entries, of which **four either down-level the candidate or fail the `"where did you use that?"` interview audit**:
- `Prompt Engineering` actively down-levels the profile to non-engineer prompt work (prior round already ruled to drop it).
- `Cognitive Architecture` reinforces non-CS academic/hobbyist bias alongside `B.A. Psychology` (**L5**) and is backed only by legacy `tdg-rust`.
- `Applied Machine Learning` and `LLM Evaluation` have **zero verifiable project backing** in `# SECTION E-PROFILE` (`not in evidence` — calling Whisper in `openscript` and Rust `cargo test` unit tests are neither ML model training nor LLM evaluation harnesses).
- `Artificial Intelligence` and `Agentic Workflows` are generic/redundant noise while verified core engineering filters (`Python`, `Backend Development`, `Automated Testing`, `REST APIs`, `CLI`) are missing from the top 10.

#### Recommendation
**Total count: `12` skills** (100% defensible, zero unverified cloud/DB/ML claims). **Cut `Prompt Engineering` permanently**, along with `Cognitive Architecture`, `Applied Machine Learning`, `LLM Evaluation`, `Artificial Intelligence`, and `Agentic Workflows`.

**Pinned 3 + Ordered Top 10 (+ 2 Tail Filters) with `"Where did you use that?"` Defense:**

| Rank | Skill | Pin? | Interview Defense (`# SECTION E-PROFILE`) |
|---|---|---|---|
| **1** | **Rust** | **Pinned #1** | `operant` (`5,537` scoped tests), `scorestrata` (`944` tests), `openscript` (9 crates), `deckmill` (`192` tests). |
| **2** | **Model Context Protocol (MCP)** | **Pinned #2** | `openscript` (`113` tools), `operant` (MCP client/server), `switchpost` (`26` platforms), `tdg-rust`. |
| **3** | **System Architecture** | **Pinned #3** | Multi-crate Rust runtime (`operant`, `openscript`), deterministic compiler (`scorestrata`), triple-interface design (`switchpost`). |
| **4** | **Python** | Top 10 | `holon` (`pytest`, `holon/mcp.py`), `instagram-lyr` (PyPI `uvx instagram-lyr`). *(Fix `holon`'s 1 YAML test before showcasing.)* |
| **5** | **TypeScript** *(conditional)* | Top 10 | Claimed in live Headline (`B-DELTA` D3); pack mentions SvelteKit (`mysterium`) and TS MCP SDK patterns (`E-PROFILE`, line 296). **Audit gate:** verify 1 clean public TS repo before keeping; **no verified green TS repo is in evidence**—if none is interview-ready, delete `TypeScript` from **both** Skills and Headline. |
| **6** | **Multi-agent Systems** | Top 10 | `operant` (ReAct runtime, skills, persistent memory), `holon` (chartered multi-department kernel). |
| **7** | **Backend Development** | Top 10 | `switchpost` (REST/CLI/MCP), `operant` (runtime/gateway), `openscript` (pipeline), `designaesthetics.co.in` automations. |
| **8** | **Automated Testing** | Top 10 | Commit-pinned green suites across `operant` (`5,537` scoped), `scorestrata` (`944`), `tdg-rust` (`626`), `deckmill` (`192`), `project-genome` (`35/35`). |
| **9** | **REST APIs** | Top 10 | `switchpost` (triple interface: CLI, REST, MCP) and `Design Aesthetics` web/campaign automation infrastructure. |
| **10** | **Command Line Interface (CLI)** | Top 10 | `operant` (terminal-native runtime), `switchpost`, `project-genome` (stdlib CLI), `instagram-lyr`. |
| **11** | **Browser Automation** | Tail | `operant` (CDP browser control). |
| **12** | **Workflow Automation** | Tail | `Design Aesthetics` inbound enquiry/campaign automations and `switchpost` (26-platform orchestration). |

Do **not** add `Docker`, `Kubernetes`, `AWS`, `PostgreSQL`, `PyTorch`, or `Next.js`—none are evidenced in this pack (`not in evidence`).

#### Evidence in This Pack
- `# SECTION B-DELTA` (D1 `[LIVE]`): current live 10+ skills list including `Prompt Engineering`, `Cognitive Architecture`, `Applied Machine Learning`, `LLM Evaluation`.
- `# SECTION E-PROFILE` (lines 219–309): verified language, protocol, test, CDP, REST, CLI, and automation provenance.
- `# SECTION E-PRIOR` (Sections 1, 5, 7 `[PRIOR]`): prior ruling to remove `Prompt Engineering`.

---

### 5. The Anti-Redundancy Audit (A5)

#### Finding
Under the prior layout (`# SECTION E-PRIOR`) and live draft (`# SECTION B-DELTA`), **six fact families** appeared in two to five sections simultaneously: tenure years, repo names, test/tool metrics, employer deliverables, the GitHub root URL, and stack tag lists. Even under our stripped-down architecture in Items 1–4, **four fact families** still legitimately appear in more than one place—each must be explicitly justified on non-overlapping audience/UI grounds or cut.

#### Recommendation — Ruling on Every Remaining Multi-Section Fact

1. **Core Languages (`Rust, Python, TypeScript`):** Appears in **Headline** + **Skills**.
   - **Rule: KEEP BOTH; CUT from About and Experience prose.**
   - *Why:* Headline serves 2-second human scan in recruiter search lists; Skills feeds structured LinkedIn Recruiter Boolean filters. Languages do not decay monthly like test counts or tenure integers.
2. **Core Domain Terms (`Agent runtimes`/`Multi-agent Systems`, `MCP`/`Model Context Protocol`, `Backend`/`Systems`):** Appears in **Headline** + **About** (conceptual prose) + **Skills** (tags).
   - **Rule: KEEP functional split; CUT keyword-tag dumps from About.**
   - *Why:* Search card, human narrative, and structured ATS tags serve three non-substitutable reading contexts, with zero numerical drift.
3. **Geography & Work Mode (`Noida`, `Global Remote`, `no relocation`, `no sponsorship`):** Appears across **Top Card** (`Noida, Uttar Pradesh, India`), **Headline** (`Global Remote & Noida NCR`), **Open to Work** (Recruiters only), and **About** (`no visa sponsorship; no international relocation; Noida remote/hybrid/onsite`).
   - **Rule: KEEP non-duplicative split.** Each surface carries a distinct detail the others cannot (Top Card = required physical city; Headline = 2-second lane signal; About = authorization/mode terms visible to founders who cannot see `Open to Work`, per **L8**).
4. **Target Role Family (`AI Infrastructure`, `Backend`, `Systems Engineer`):** Appears in **Headline** (primary identity), **Open to Work** (Recruiter-seat filter), **About** (explicit level & founder visibility per **L8**), and **Experience** (current role title).
   - **Rule: KEEP audience split; align exact role title with L6/L7.** Removing `Principal` ensures Experience does not contradict About's `mid-level and entry-senior` targeting.
5. **Everything Else (tenure years, repo slugs, test/tool counts, repo totals, employer deliverables, GitHub root URL):** **STRICTLY ONE OWNER ONLY** (see Redundancy Table at end).

#### Evidence in This Pack
- `# SECTION A-ASK` (A5) & `REVIEWER-PROMPT.md`: single-owner-per-fact curation standard.
- `# SECTION C-LAW` (L4, L8 `[CERT]`): truth/drift prevention and founder-visibility gap in `Open to Work`.
- `# SECTION E-PRIOR` (Section 5 `[PRIOR]`): prior draft demonstrating multi-section duplication (`operant`, `5,537`, `Design Aesthetics`, `Core stack:` repeated across sections).

---

### 6. What Still Structurally Fails (A6)

#### Finding
Even after executing Items 1–5 cleanly, the profile carries four permanent structural constraints: (1) `3.73 yrs` total software / `2.73 yrs` AI-titled work (`# SECTION B-DELTA`, D2 `[CERT]`), (2) `3.58 yrs` prior architectural practice at a family firm, (3) non-CS degree (`B.A. Psychology — In Progress`, **L5**), and (4) zero salaried external tech-company engineering tenure or multi-team production scale in evidence, plus hard remote-only / no-relocation (**L1**).

Six role families will still fail to convert:

| Non-Converting Role Family | Why It Still Fails | Acceptable, or Needs a Move? |
|---|---|---|
| **1. Staff / Principal / Founding Architect (both lanes)** | `2.73 yrs` AI-titled + solo/family-firm scale provides zero org-level or multi-team proof (**L7**). | **Acceptable.** Mandatory move already specified: strip `Principal` (LinkedIn) and `Staff` (`STAFF_ENGINEER_IC.md`). |
| **2. Degree-Gated Corporate / Indian IT Services / GCCs (Noida/NCR)** | Automated ATS degree gates reject `B.A. Psychology (In Progress)` (**L5**); HR rubrics discount family-firm tenure. | **Acceptable.** Do not distort profile for services firms; Noida conversion comes exclusively from code-first AI/product startups (`₹9.6–18 LPA`). |
| **3. Senior Distributed Backend / High-Scale Infra at Series C+ & Big Tech (`$140k+` US remote)** | `3.73 yrs` software misses standard 5+ yr Senior filters (leaving only the `23.7%` admitting equivalents, **L7**), and solo repos lack multi-engineer production QPS/on-call/SLA provenance. | **Partially acceptable — requires two moves:** (a) reconcile whether `Mar 2023–Present` is independent vs. nested under `Design Aesthetics | Architecture and Interiors` (nesting an AI systems engineer under an interiors firm causes avoidable rejections); (b) calibrate international anchor expectations toward **`$100k–$125k` mid-level / Seed–Series B AI Infra & DevTools startups** *(market expectation assumption, not in evidence)* rather than mature-scaleup Senior Infra. |
| **4. ML Research / Training / Data Science / LLM Eval** | Zero model-training, dataset, or eval-harness provenance in pack. | **Acceptable — deliberate omission.** Cutting `Applied Machine Learning` and `LLM Evaluation` from Skills cleanly exits this lane. |
| **5. Full-Stack TypeScript / Frontend Product Engineering** | Featured is 100% Rust (`operant`, `openscript`, `scorestrata`); zero verified green TS repo in `key_projects`. | **Needs an explicit choice (not copy polish):** Either accept non-conversion here (and drop `TypeScript` from Headline/Skills if unbacked), **or** verify 1 public green TS repo + fix `holon`'s 1 Python YAML test *after* shipping the first batch of applications. |
| **6. International On-Site / Hybrid / Visa-Sponsored Roles** | Binding constraint **L1** (`remote_only: true`, no relocation/sponsorship). | **Acceptable.** Non-negotiable law. |

#### Recommendation
Accept failures #1, #2, #4, and #6 completely—optimizing for them actively damages conversion with the **only buyer cohort that converts this profile**: technical founders, CTOs, and engineering managers at Seed–Series B remote-first AI/DevTools startups and code-evaluating Noida/NCR product teams. Execute only two targeted structural moves: (1) resolve the `Principal` + `Design Aesthetics` employer/title alignment across LinkedIn, `candidate-profile.yaml`, and the 11 résumés (**L4, L6, L7**), and (2) verify whether `TypeScript` has a public green proof repo (if not, drop it). Then stop curating and ship applications from the `~61` queued openings (`# SECTION E-PRIOR`, Section 0 `[IN-SAMPLE]`).

#### Evidence in This Pack
- `# SECTION B-DELTA` (D1 `[LIVE]`, D2 `[CERT]`, D4–D5 `[CONFIRMED]`): exact tenure splits, live employer nesting, L7 violations.
- `# SECTION C-LAW` (L1, L2, L5, L6, L7 `[CERT]`): relocation ban, dual-lane comp floors/anchors, non-CS degree, `23.7%` Senior-equivalents ceiling.
- `# SECTION E-PRIOR` (Section 0 & Section 6 `[IN-SAMPLE]`/`[PRIOR]`): `~61` queued openings, `0` applications sent in `40` days, permanent conversion boundaries.

---

### Single Change That Does the Most Work

**Fix the live Experience block: remove `Principal` from the `Mar 2024 – Present` role (ending the live L7 violation), reconcile the employer/date structure across LinkedIn, `candidate-profile.yaml`, and all 11 résumés (ending the L4/L6/D5 mismatch), and strip `Staff Engineer` from `STAFF_ENGINEER_IC.md`.**
- *Why this single move beats every copy edit:* Every outbound application triggers an immediate résumé-to-LinkedIn cross-check. A `Principal AI Agent Architect` title sitting under `Design Aesthetics | Architecture and Interiors`—contradicting `candidate-profile.yaml` and violating **L7**—breaks trust in under 5 seconds regardless of how clean the Headline or About copy is.

---

### What to Leave Alone

1. **Education (`IGNOU B.A. Psychology Honours`, `Sharda University B.Arch 2016–2018`)** — Honest and L5-compliant; at most append `(Coursework)` to Sharda B.Arch if needed so 2 years does not imply a completed 5-year degree, otherwise do not touch.
2. **`Open to Work` visibility (`Recruiters only`)** — Already settled (**L8**); founder visibility is solved cleanly in the final paragraph of About without the green banner.
3. **Follower count (`532`), connections (`469`), and Activity feed** — Negligible impact on outbound application conversion (`# SECTION E-PRIOR`, Sections 1 & 7); posting is displacement activity while `~61` openings sit unapplied.
4. **The `Projects` section** — Leave empty/deleted; Featured (3 cards) + GitHub root link cover 100% of inspectable proof with zero drift.
5. **The `9` excluded `key_projects` (including `holon`'s 1 failing YAML test and `candidate-profile.yaml`'s `48` vs `74`/`76` repo denominators)** — Do not touch until `≥20–30` applications are sent; excluding `holon` and omitting aggregates avoids every L4 trap immediately.
6. **Headline wording after removing `| 3 yrs in software`** — Do not spend another cycle A/B-testing headline variants without live post-application view/screen data (`# SECTION E-PRIOR`, Section 0).

---

### Redundancy Table

| Fact | Sections It Appeared In (Live / Prior Draft / Risk) | The One Section That Keeps It |
|---|---|---|
| **Tenure / years (`7 yrs`, `3 yrs in software`, `2 yrs 9 mos`)** | Headline, About (`E-PRIOR`), Experience | **Experience** *(auto-computed from dates; zero drift)* |
| **OSS repo slugs (`operant`, `openscript`, `scorestrata`)** | Headline (Rewrite 2), About (`E-PRIOR`), Featured, Projects, Experience | **Featured** *(3 cards only)* |
| **Commit-pinned repo counts (`5,537` tests, `113` MCP tools, `944` tests)** | Headline, About (`E-PRIOR`), Featured, Projects, Experience | **Featured** *(inside each repo's single card)* |
| **Unsourced / aggregate counts (`31,102`, `21`, `1,379`, unconfirmed `7,168`)** | Prior live headline, `candidate-profile.yaml` | **NONE** *(deleted everywhere per L4)* |
| **Public repo count (`48 repos`)** | Prior live headline, Rewrite 2 | **NONE on LinkedIn** *(GitHub profile header owns live count)* |
| **Employer name & deliverables (`Design Aesthetics`, `designaesthetics.co.in`, automations)** | About (`E-PRIOR`), Experience | **Experience** *(Design Aesthetics entry only)* |
| **GitHub root URL (`https://github.com/ishan-parihar`)** | Top Card Contact/Website, About (`E-PRIOR`), Experience | **Top Card Contact / Website link** *(Featured cards link to individual repos)* |
| **Non-featured secondary repos (`tdg-rust`, `switchpost`, `instagram-lyr`, etc.)** | About (`E-PRIOR`), Projects | **NONE on LinkedIn** *(GitHub profile owns full catalog)* |
| **Stack tag dump (`Core stack: Rust, Python, ...`)** | Headline, About (`E-PRIOR`), Skills | **Skills** *(with top 3 languages kept in Headline for 2-second scan — intentional exception)* |
| **Remote / no-sponsorship / no-relocation / Noida modes** | Headline (`Global Remote & Noida NCR`), Top Card (`Noida`), About (auth & modes), Open to Work | **Split by distinct detail — About owns work-auth/mode rules** *(Headline keeps 4-word lane tag; Top Card keeps physical city)* |
| **Target role level & founder availability (`Mid / entry-Senior`)** | Open to Work (Recruiters only), About | **About** *(for founders/CTOs; Open to Work mirrors titles structurally for Recruiter seats per L8)* |