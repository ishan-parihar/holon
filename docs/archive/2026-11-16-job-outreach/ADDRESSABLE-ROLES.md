# The Three Addressable Roles — and Draft Applications

**Date:** 2026-11-16 · **Method:** live page reads (rendered, not HEAD) + structured
fields from the page JSON + the candidate's own profile.

Round 3 said 1 role was addressable. That was based on WorkAtAStartUp's meta description.
Reading the full rendered pages found **three**, at materially different risk levels.

---

## 1. The shortlist

### A. Tenor (YC S26) — Founding Engineer, Agent and Data Systems
**$150K–$200K + 0.50–1.50% equity · San Francisco · "Will sponsor" · 4-person seed, hiring #5**

| | |
|---|---|
| Experience asked | "Any (new grads ok)" — they explicitly value demonstrated ability over years |
| Skills | Distributed Systems, Software Architecture, Data Warehousing, ETL, Data Modeling, LLMs, Evals, AI Agents, ClickHouse |
|Visa | **US visa sponsorship + relocation support** |
| Fit | **Exceptional.** They want "agent harnesses… tool-use loops, evidence-driven learning, replay and simulation infrastructure, evaluation and promotion gates." That is `operant` and `holon` described almost line for line. |

> *"Concrete evidence of building and operating LLM-driven agent systems, beyond calling a
> chat API. Hands-on harness engineering experience, including tool execution, evals,
> replay, simulation, state, and observability."*

This is the single best match in the entire corpus — the role reads like a spec for the
candidate's own projects.

### B. Limrun (P26) — Founding Engineer
**$180K–$300K · San Francisco · "Will sponsor" · relocation support**

| | |
|---|---|
| Experience asked | 3+ years |
| Skills | Go, Kubernetes, Distributed Systems, Software Architecture |
| Visa | **Will sponsor**, relocation support |
| Fit | Strong. "Build the infrastructure behind agent-native mobile development… cloud coding agents build, run, and iterate." Agent infrastructure, on-call, production ownership. |
| Application ask | *"Send us your resume or profile and a short note about an engineering project you're proud of… what you personally owned, the decisions you made, and what improved. If AI contributed, tell us how you used it and checked the results."* |

**Highest band ($180–300K) of the three.** Requires Go + Kubernetes depth and on-call —
the one real gap to be honest about.

### C. Limrun (P26) — Founding Engineer, Istanbul
**$75K–$180K · Istanbul, Türkiye · hybrid · "US citizenship/visa not required"**

This is the **only non-US role** found, and it removes the visa problem entirely. The top
of the band clears $100k. But:
- It is **hybrid in Istanbul** — the candidate must relocate to Türkiye.
- **Türkiye is not in `target_markets`** (US, UK, UAE, GE, CA, AU, SG).

So this is a **profile decision**, not an automatic target. I am flagging it, not
recommending it: it depends on whether the "developed-market work culture" constraint
in `candidate-profile.yaml` extends to Türkiye. Worth a deliberate answer.

---

## 2. What the other 13 live roles have in common

Every other live posting is **US-only with no sponsorship statement**: Harnham, WorkOS,
Nexus Black, Motion, AI Technology Partners, TRM Labs, Crogl, UMATR, Realtor.com,
Provectus, Anthropic ×2, Limrun DevRel.

The pattern is consistent and important: **WorkAtAStartUp postings say "Will sponsor"
explicitly in a structured field; the others do not.** That field is the cheapest
addressability filter available, and the pipeline does not read it.

---

## 3. Draft applications (ready to send on approval)

Both are written to be **short, specific, and verifiable** — the opposite of the 35-word
mail-merge drafts currently in the KB. Every claim below traces to something in
`candidate-profile.yaml` or the public repos.

### 3A. Tenor

> **Subject: Agent harnesses, evals, replay — that's the system I've been building**
>
> Hi Tenor team,
>
> Your description of the role — tool-use loops, evidence-driven learning, replay and
> simulation infrastructure, evaluation and promotion gates — is a near-exact description
> of what I've spent the last two years building, so I'll be concrete rather than
> enthusiastic.
>
> **operant** is a local-first agent runtime in Rust: 17 crates, ~68 MCP tools, a ReAct
> loop with persistent memory and skills. The part relevant to you is the harness: tool
> dispatch is mediated, every tool call is journaled, and replay is deterministic — I can
> re-run an agent's exact trajectory against a changed tool and diff the outcome.
>
> **holon** is the organisational layer on top: a SQLite work graph where every state
> transition is hash-chained, so the audit trail is verifiable rather than asserted. That
> is the "evaluation and promotion gates" problem from the other direction — not scoring a
> model, but proving what an agent actually did.
>
> What I'd want to be judged on: I design first and choose the substrate per project
> rather than per habit (Rust for the runtime, Python for the glue, TypeScript for the
> surface). And I verify claims against reality — every number I publish comes from a
> command I can show you, and where I couldn't reproduce a figure I say so instead of
> rounding it up.
>
> Links: github.com/ishan-parihar/operant · github.com/ishan-parihar/holon ·
> ishanparihar.com
>
> I'm based in India and would need US visa sponsorship, which you offer — happy to
> discuss timing and relocation.
>
> — Ishan Parihar

**Why this works:** it answers their literal requirement list (harness, tool execution,
evals, replay, simulation, state, observability) with named artifacts, and it pre-empts the
"years of experience" screen with evidence instead of adjectives.

### 3B. Limrun (SF, $180–300K)

> **Subject: A reliability problem I solved: an agent runtime that can prove what it did**
>
> Hi Limrun team,
>
> You asked for a short note on a project and what I personally owned. Here's the honest
> version.
>
> I built **operant**, a local-first agent runtime in Rust (17 crates, ~68 MCP tools). The
> hard problem wasn't the ReAct loop — it was making an agent's behaviour *debuggable*.
>
> What I owned end to end: the tool-dispatch layer, the journal format, and the replay
> path. What improved: a class of bug I'd been chasing by re-running conversations by hand
> became reproducible from a journal — same inputs, same tool responses, same divergence.
> That turned "it happened once" into something I could fix.
>
> Where I'd be straight with you: you want Go and Kubernetes controller depth. My systems
> work is in Rust, and my Kubernetes is operator-level rather than controller-authoring.
> I've built the distributed-systems fundamentals underneath it — state machines, durable
> queues, hash-chained audit — and I'd expect to be productive in Go quickly, but I'm not
> going to claim I've written production controllers when I haven't.
>
> The reason I'm drawn to Limrun specifically: sandboxed remote execution for cloud coding
> agents is the same problem shape as an agent runtime — isolation, scheduling, observability
> — and it's being applied to something I use daily.
>
> Links: github.com/ishan-parihar/operant · ishanparihar.com
>
> I'm in India and would need sponsorship/relocation, which you offer.
>
> — Ishan Parihar

**Why this works:** it follows their exact requested structure (project → what you owned →
decisions → what improved → how you used AI and checked it), and it names the Go/K8s gap
instead of hiding it. Limrun explicitly says they care about work and responsibility over
titles; a candid gap is more credible than a bluffed one.

---

## 4. The resume to send — and why the existing one must not be sent as-is

**Send `RESUME-AI_INFRA-CORRECTED.md`** (in this directory), not the existing
`AI_INFRASTRUCTURE_ENGINEER.pdf`.

The existing variant fails verification on its central claims:

| claim in AI_INFRASTRUCTURE_ENGINEER.pdf | profile record | verdict |
|---|---|---|
| "1,190 tools" | `mcp_tools_total: "1,379"` | **stale** — superseded 2026-11-11 |
| "7,168 tests" (operant) | verified: **5,537** passed | **could not be reproduced** |
| "31,102 test markers" | no such field exists | **unsupported** |
| "spanning 503,009 lines" | no such field exists | **unsupported** |
| "holon 509 at HEAD" | NOT GREEN at `ec6f5ba` (1 failed) | **contradicted** |
| B.Arch "2016–2018" | status: `incomplete`, "Coursework, 2 years" | reads as conferred |
| Design Aesthetics | family business, part-time | **undisclosed** |

Every replacement figure in the corrected resume was cross-checked against
`candidate-profile.yaml` — 21 servers, 1,379 tools, 5,537 / 374 / 944 / 626 / 192 tests,
and the four pinned commits — and all six stale figures were removed.

The corrected resume is Markdown. Converting it to PDF is a one-line `pandoc` or
`weasyprint` job once you've reviewed the content.

---

## 5. What I need from you

1. **Approval to send 3A (Tenor) and/or 3B (Limrun).** Both are acquisition-stage
   applications to public postings — no email/DM gate involved. I will not send without
   your explicit yes.
2. **A decision on 3C (Limrun Istanbul).** Is Türkiye acceptable under your target-market
   constraint? If yes, that role removes the visa problem entirely and its band reaches
   $180K.
3. **Confirmation on the resume figures** so the application doesn't carry a claim that
   collapses under checking.

---

## 6. What this changes about the pipeline

The systemic finding is unchanged but now sharper: **the pipeline captures US-only roles
because it never reads the `sponsorsVisa` field that WorkAtAStartUp publishes in
structured form.** One field would have surfaced Tenor and Limrun and suppressed 13
unaddressable roles. That is a one-line addition to the item schema and the scorer, and it
is worth more than any amount of extra sourcing volume.

I've written the schema change in `LIVE-VERIFICATION.md` §5; the patches for the plumbing
are in `PHASE-0-PATCHES.md`.