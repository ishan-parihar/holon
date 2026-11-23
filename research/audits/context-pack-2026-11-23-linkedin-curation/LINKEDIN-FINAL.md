# LINKEDIN — the exact edits, top to bottom

**Written 2026-24-11. Supersedes `LINKEDIN-UPDATE.md` (2026-11-23), which predates the
tenure ruling, the curation round and the 3-role profile.**

Everything below is settled: sourced from the live profile audit, the curation review
round, and `candidate-profile.yaml` after its 2026-11-23 corrections. Where a value
comes from a repo, the repo is named. Where something is a judgement, it says so.

**Order matters.** Do the sections in this order — Headline first because it is the
only field a recruiter reads before deciding to scroll.

**Time:** ~25 minutes. Nothing here needs a code change.

---

## The five things that must change

| # | field | now | to |
|---|---|---|---|
| 1 | Headline | `7 yrs engineering…` variants | drop all years figures |
| 2 | Experience | `Principal AI Agent Architect & Systems Engineer` | `AI Infrastructure Engineer` |
| 3 | About | missing entirely | the 93-word block below |
| 4 | Featured | 3 links, holon/linkedin-lyr among them | operant · openscript · scorestrata |
| 5 | Skills | 10+, includes `Prompt Engineering` | 12, drop 6 |

---

## Step 1 — Headline

**Replace the whole headline with:**

```
AI Infrastructure Engineer | Agent runtimes, MCP tooling & verifiable backend systems (Rust, Python, TypeScript) | Global Remote & Noida NCR
```

**Why no years figure.** Four candidates were tried across this session and three were
rejected: `7 Yrs Exp` (true of the wrong thing — 3.58 of those years were
architecture), `7 yrs engineering` (reads as *software* engineering, importing the
confusion it was meant to avoid), `3 yrs in software` (defensible, but LinkedIn
Experience already renders the durations from dates, so it is a decaying integer you
must hand-edit). Experience is now the sole owner of tenure.

LinkedIn already publishes the true breakdown from your dates: **7 yrs 4 mos** on the
company line, **2 yrs 9 mos** on the current role, **1 yr 1 mo** on the bridge role.

**If you cut TypeScript** (see Step 7), remove it from the headline too.

---

## Step 2 — Experience

Three positions. **All three under the same employer, Design Aesthetics** — the Chair
ruled this on 2026-11-23, and it matches the live profile.

### 2.1 The title that must change

| | |
|---|---|
| **now** | `Principal AI Agent Architect & Systems Engineer` |
| **to** | `AI Infrastructure Engineer` |
| dates | Mar 2024 – Present |
| employment type | Full-time |
| location | Noida, India · Hybrid |

**Why.** Your own law (L7) and Hydrogen's 2026-11-20 audit both rule Staff/Principal
targeting indefensible — the landing band is mid-level, or entry-Senior on the 23.7%
of postings that admit equivalents. This title has been live 20 months on the surface
every application points at. It also contradicts `candidate-profile.yaml`, which now
reads `AI Infrastructure Engineer`.

**Description** (paste):

```
Agent runtime engineering in Rust, Python and TypeScript: MCP clients and servers,
persistent memory, deterministic verification gates, and CDP browser automation.

Public work: github.com/ishan-parihar
```

### 2.2 The missing role — add it

LinkedIn already has this. The *profile file* was missing it until 2026-11-23, so this
is here to confirm the live entry matches:

| | |
|---|---|
| title | `Creative Technologist & Algorithmic Systems Developer` |
| employer | Design Aesthetics |
| dates | Mar 2023 – Mar 2024 (1 yr 1 mo) |
| type | Full-time · On-site |

**Description:**

```
The bridge between architectural practice and software: algorithmic systems,
computational design tooling, and the first agent infrastructure.
```

This role is what makes the transition read as an arc rather than a gap. Do not delete
it.

### 2.3 The original role

| | |
|---|---|
| title | `Lead Spatial Systems Designer & Architectural Project Manager` |
| employer | Design Aesthetics |
| dates | Aug 2019 – Mar 2023 (3 yrs 8 mos) |

Keep as is. Do not add revenue, headcount or client-count claims — nothing evidences
them.

### 2.4 What Experience must NOT say

- No repo slugs (`operant`, `scorestrata`, …) — Featured owns those.
- No test counts or MCP tool counts — Featured owns those.
- No comp figure, ever.

Those rules are what stop the same fact appearing in five places and drifting.

---

## Step 3 — About

LinkedIn has no About section on this profile. Add one.

**Paste exactly this (93 words):**

```
I design and build agent runtimes, Model Context Protocol (MCP) tooling, and deterministic backend systems—prioritizing verifiable execution, automated test gates, and reproducible builds over fragile glue code.

My background bridges architectural project systems and full-time software engineering, bringing strict specification discipline to multi-agent orchestration and developer infrastructure. Inspectable code and verification counts are pinned in Featured below; full role chronology is in Experience.

Open to mid-level and entry-senior AI Infrastructure, Backend, and Systems Engineering roles: global remote (no visa sponsorship required; no international relocation) and Noida / Delhi NCR (remote, hybrid, or onsite).
```

**Why this shape.** About owns the *narrative and availability*; Experience owns
*chronology and scope*; Featured owns *repositories and numbers*. That is the split
the curation round settled, and naming what each section is forbidden from saying is
what makes it hold rather than drift.

Note the last paragraph does the founder-visibility job that the green "Open to work"
frame cannot — you have it set to *Recruiters only*, which is correct.

---

## Step 4 — Featured

**Three cards. Replace whatever is there.**

| order | repo | why this one |
|---|---|---|
| 1 | `github.com/ishan-parihar/operant` | green suite, commit-pinned; the flagship agent runtime |
| 2 | `github.com/ishan-parihar/openscript` | 113 MCP tools, verifiable via a runnable `tool_definitions()` |
| 3 | `github.com/ishan-parihar/scorestrata` | deterministic compiler, green suite |

**Remove `holon` and `linkedin-lyr`.** Both were considered and both fail a one-click
test:

- **holon** — the kernel repo. Green at HEAD as of 2026-11-23, but it is a private
  instance's operating kernel and the public repo is not the thing you want a
  recruiter reading first.
- **linkedin-lyr** — it is a **fork** of `stickerdaniel/linkedin-mcp-server` (904
  upstream commits against 129 yours). Presenting a fork as your flagship invites the
  one question you do not want.

**Do not use `tdg-rust`** — it is marked "Legacy but working". **`switchpost`** is
solid but ranks below the three.

**Featured is the ONLY place repo names and numbers belong.** Not About, not
Experience, not the headline.

---

## Step 5 — Skills

**Total: 12. Pin the first three.**

| # | skill | pin |
|---|---|---|
| 1 | Rust | **PIN** |
| 2 | Model Context Protocol (MCP) | **PIN** |
| 3 | System Architecture | **PIN** |
| 4 | Python | |
| 5 | TypeScript | ← see the audit gate below |
| 6 | Multi-agent Systems | |
| 7 | Backend Development | |
| 8 | Automated Testing | |
| 9 | REST APIs | |
| 10 | Command Line Interface (CLI) | |
| 11 | Browser Automation | |
| 12 | Workflow Automation | |

**Remove these six:**

| skill | why |
|---|---|
| `Prompt Engineering` | down-levels you to non-engineer prompt work |
| `Cognitive Architecture` | reinforces the non-CS read; backed only by legacy `tdg-rust` |
| `Applied Machine Learning` | **no verifiable backing anywhere in your profile** |
| `LLM Evaluation` | **no verifiable backing** |
| `Artificial Intelligence` | generic; every rejected résumé had it |
| `Agentic Workflows` | generic |

**Do not add** `Docker`, `Kubernetes`, `AWS`, `PostgreSQL`, `PyTorch` or `Next.js`.
None is evidenced.

### The TypeScript audit gate — one open decision

Your headline and skills claim TypeScript. **The verified green test suites are 100%
Rust.** `mysterium` (SvelteKit) has a real `vitest` suite but is not verified in the
proof set.

**Either** run `mysterium`'s suite and pin a commit, then keep TypeScript — **or**
delete `TypeScript` from both the headline and this list. Claiming a language with no
green public repo is the same defect class as the `1,190` figure: a claim that reads
as verified because a file states it.

---

## Step 6 — Open to Work

| field | value |
|---|---|
| visibility | **Recruiters only** (keep — the green frame costs founder visibility) |
| job titles | AI Infrastructure Engineer · Backend Engineer · Systems Engineer · Platform Engineer |
| locations | Noida, Delhi, Gurugram, Ghaziabad · Remote |
| employment type | Full-time |

Do **not** add "Actively looking" to the headline — it burns founder reach, and the
About's last paragraph already does the work.

---

## Step 7 — Education

Leave exactly as it is. Three entries: IGNOU (BA Psychology Honours, 2025–2028, in
progress), Sharda University (B.Arch coursework, 2016–2018), Rainbow English School.

**Do not imply a CS degree and do not hide the in-progress BA.** It is true, it is
dated, and a recruiter who finds it hidden trusts the rest less.

---

## Step 8 — Leave these alone

| field | why |
|---|---|
| Public URL | already clean |
| Contact info | already correct |
| Banner / photo | not a bottleneck |
| Connections | 469; growth is a separate activity |
| Followers | 532 |

---

## Step 9 — Do NOT do these

| don't | why |
|---|---|
| Don't add a comp figure anywhere | comp is negotiated |
| Don't write `7 years` or `7+ years` | 3.58 of those years are architecture; it is the overclaim that gets a candidate rejected in screen |
| Don't add revenue / headcount / client counts for Design Aesthetics | nothing evidences them |
| Don't claim a Staff or Principal band | L7; indefensible at 2.73 years |
| Don't publish `1,379 MCP tools` or `21 servers` | computed over 74–76 repos; the public surface is 48 |
| Don't add `31,102 tests` | unsourced — corrected to 34,017 in the résumés only |
| Don't list `sourcehound` | private repo, public link is 404 |

---

## Step 10 — After you finish, verify

1. Headline shows no year count.
2. Experience shows three positions, **all under Design Aesthetics**, and none says
   "Principal".
3. About is present and reads the 93 words above.
4. Featured shows exactly three: operant, openscript, scorestrata.
5. Skills shows 12, with Rust / MCP / System Architecture pinned.
6. The company line still reads **7 yrs 4 mos** and the current role **2 yrs 9 mos** —
   those are LinkedIn's own arithmetic from your dates and they are correct.

---

## The arithmetic, so you can defend any of it

| claim | anchor | at 2026-11-24 |
|---|---|---|
| professional practice | 2019-08 | **7.32 yrs** |
| software / algorithmic | 2023-03 | **3.73 yrs** |
| AI-titled | 2024-03 | **2.73 yrs** |
| architecture-only span | 2019-08 → 2023-03 | **3.58 yrs** |

If anyone asks "seven years?", the answer is: *seven in practice, of which three
building software and two and a half building agent systems — the first three and a
half were architectural design and project delivery.* Every number there is
re-derivable from the dates on the profile.

---

## One thing to be clear-eyed about

This document makes the profile honest and searchable. It does not make the
applications happen. The last earned submission was 2026-10-14; there are **64
actionable roles** queued (14 international live, 50 Noida live, all with a name, a
URL and a score) and the apply layer drafts them for you to click.

Do these 25 minutes of edits, then send applications. The profile is no longer the
bottleneck.