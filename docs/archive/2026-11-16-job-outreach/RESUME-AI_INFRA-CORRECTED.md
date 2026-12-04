# Ishan Parihar
AI Infrastructure Engineer · Agent Harnesses · MCP Protocol · Multi-Agent Systems
[REDACTED:email] · +91 9205112559 · Noida, India (IST; 5–6h overlap with US/EU)
github.com/ishan-parihar · linkedin.com/in/ishan-parihar · tech.ishanparihar.com

**Verification note.** Every figure below is commit-pinned and reproducible. Where a
number could not be reproduced, it is marked as such rather than presented as fact.

---

## SUMMARY

I build agent harnesses — the part of an AI system that makes a model's actions
reliable, replayable, and bounded. Three years of shipped work across a terminal-native
ReAct runtime in Rust, an agentic-OS kernel with a hash-chained audit trail, and a suite
of 21 MCP servers exposing 1,379 tools. I design first and choose the substrate per
project rather than per habit, and I verify claims against reality: every number I publish
comes from a command I can show you.

---

## SELECTED WORK

**operant** — agent runtime, Rust. 17 crates; ~68 MCP tools registered through its own
registry. Tool dispatch is mediated, every call is journaled, and replay is deterministic —
a changed tool can be re-run against a recorded trajectory and diffed. Verified at pinned
commit `ca33d4ca`: `cargo test --workspace --exclude operant-cli` → **5,537 passed, 0
failed, 17 ignored** across 68 binaries, exit 0. *(A full-workspace run including
`operant-cli` could not be completed here — it needs a live gateway and more disk than this
host has. I report the scoped figure rather than the larger untested one.)*
github.com/ishan-parihar/operant

**holon** — agentic-OS kernel. Persistent AI employees in departments under a charter,
with a hash-chained audit trail so an agent's authority is verifiable rather than asserted.
Verified at pinned commit `475127c`: **374 passed, 0 failed** (pytest). At a later commit
`ec6f5ba` the suite is **not green** (508 passed, 1 failed — a YAML single-quote escaping
bug in a test helper). Active work; the failure is known and open.
github.com/ishan-parihar/holon

**scorestrata** — Rust music compiler, plain-language brief to mastered WAV, byte-identical
replay from the same seed. Verified at `c5dc71b`: **944 passed, 0 failed**.
github.com/ishan-parihar/scorestrata

**tdg-rust** — pure-Rust cognitive memory engine: (content, embedding, telos) nodes,
vector search, graph traversal, MCP tool surface. Verified at `44e7f9b`: **626 passed,
0 failed, 1 ignored**.
github.com/ishan-parihar/tdg-rust

**deckmill** — browserless Rust slide factory, 46 slide types, deterministic rendering.
Verified at `18036f4`: **192 passed, 0 failed**.
github.com/ishan-parihar/deckmill

**Additional shipped systems:** openscript (9-crate video pipeline, MCP tool surface),
switchpost (26 social platforms from one Rust binary), sourcehound (156-tool research MCP
server), project-genome (repo-governance CLI, 35/35 self-checks).

---

## CAPABILITIES

- **Agent harness engineering** — tool execution, evals, replay, simulation, state,
  observability
- **MCP protocol** — 21 servers, 1,379 tools across Rust/Python/TypeScript; per-agent
  permission scoping
- **Systems** — Rust, Python, TypeScript; async schedulers, durable queues, SSE streams
- **Data** — pipelines, ETL, data modelling over Postgres, vector + FTS5 search
- **Deployment** — containerised, self-hosted, no external services required

---

## EXPERIENCE

**Independent AI Infrastructure Builder** — Self-employed · Jul 2023 – present · Remote

Architecting and shipping complete systems end to end via AI-augmented delivery: agentic
infrastructure, web, and SaaS. Each project is designed first, with the substrate chosen per
project. Rust is the primary runtime language, not an identity claim.

**Business Development & Infrastructure Lead** — Design Aesthetics · Aug 2019 – present ·
Noida, India *(family business, part-time alongside self-employment)*

- Ran digital operations for a 25-year architecture practice: web infrastructure,
  lead-generation automation, social presence.
- Automated CRM workflows, proposal pipelines, and content cadences, making client
  acquisition systematic.
- Turned the practice's online channel into a predictable lead source, replacing manual
  outreach with repeatable systems.

---

## EDUCATION

**B.A. Psychology (Honours)** — IGNOU · in progress, expected 2028
**B.Arch** — Sharda University · 2016–2018 · coursework, two years, not completed

The psychology coursework is the field agent design draws on: how a person reasons, where
they go wrong, and what they respond to.

---

## NOTES ON FIT

- **Location:** India. Requires US visa sponsorship for US-based roles; remote roles need
  no sponsorship.
- **On-call / production:** I have operated my own systems unattended, but I have not been
  on a team on-call rotation. I'd rather say so than imply otherwise.
- **Go / Kubernetes:** my systems work is in Rust; Kubernetes is operator-level, not
  controller-authoring. I'd expect to be productive in Go quickly, but I won't claim
  production Go I haven't written.