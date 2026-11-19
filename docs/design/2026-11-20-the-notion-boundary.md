---
status: proposed
date: 2026-11-20
description: "Normative boundary: the Notion workspace holds 155 databases and exactly eight are Life-OS. Names every near-miss - the ontology prototypes, the six stage-model duplicates, the relation targets, and the 130+ content databases - so no agent can mistake one for the other. Supersedes the integration contract."
tags: [notion, lifeos, boundary, canonical, databases, agent-safety, decoys]
---

# The Notion boundary: what is Life-OS and what is not

**Status:** normative · **Date:** 2026-11-20 · **Supersedes:** every prior description of the
Notion surface.

**The Notion workspace holds 155 databases. Exactly eight are Life-OS.** This file draws the line
so that no agent can mistake one for the other, and names every near-miss explicitly.

---

## 1 · The eight

Closed list. An agent that needs a ninth is wrong, not thorough.

| # | database | id | rows | what it holds |
|---|---|---|---|---|
| 1 | **Profile** | `38dc18ce-5aab-80ed-9946-ff7f7680a897` | 22 | who you are — traits, values, principles, purpose, identity, vision |
| 2 | **Synthesis** | `2acc18ce-5aab-80f8-b13b-f5e18b1b5272` | 377 | what you distilled from reading, meetings, agent runs |
| 3 | **Trajectory** | `38dc18ce-5aab-8079-b805-ec3c476260b6` | 1,076 | what you are moving toward — goals, projects, campaigns, tasks, content |
| 4 | **Logbook** | `0baacff9-75c7-43b0-9449-efd5011c0afc` | 7,984 | what happened — the dated event stream |
| 5 | **Cadence** | `4f66d24d-000b-4e36-9f31-f2afc3cbd6d4` | 79 | the review clock — weeks, months, quarters, years |
| 6 | **Atlas** | `a624f4d9-7071-4366-9021-6f3f0cd50e04` | 78 | who and what you are connected to — people, orgs, communities, places |
| 7 | **Areas** | `7e744eab-3d08-4a4e-b0f6-f99de208103f` | 13 | the domains and ventures you operate in |
| 8 | **Skills** | `932367b0-bb6c-464e-9362-2e51644c908f` | 23 | the capabilities and references you run |

Counts measured 2026-11-20 by paginating to exhaustion. **A single `page_size: 100` query returns a
lower bound** — Logbook, Trajectory and Synthesis all exceed 100 and read as exactly 100.

---

## 2 · The near-misses, and why each is not Life-OS

Every one of these *looks* like it belongs. Each is listed with what it holds, so that finding it
is a **recognition**, not a discovery.

### 2.1 Ontology prototypes — superseded by the canonical model

| database | id | rows | what it is | why not Life-OS |
|---|---|---|---|---|
| `Axes` | `487313f6-779e-4d90-912b-0f8d5305386d` | 5 | the first axes prototype | **Load-bearing as a relation target only** (§3). Not the model. |
| `Axes` (2nd) | `3aca7782-61df-45fa-9636-2aa1910ded01` | **0** | a duplicate, empty | empty duplicate |
| `Quadrants` | `4ea252b9-9d06-499d-b496-cf1ce66c21be` | 4 | UL/UR/LL/LR as rows | the quadrant model lives in the canon, not here |
| `Drives` | `463c7d05-2481-418d-965e-1411798cadc4` | 4 | Agape/Eros/Communion/Agency | **The drive layer is canon + `lens_model`, not a Notion table.** Prototype. |
| `Levels` | `7fa28a78-a7a9-44f9-af01-2416662ea059` | 8 | 8 levels | **Wrong ontology.** The model has 17 rungs, not 8 levels. |
| `Lines of Development` | `d13daec7-c551-4d69-9cdf-cf3d915ff5ee` | 51 | the old corpus lines (Somatic, Cognitive, Spiritual, Morals…) | **Deferred by decision, 2026-11-20.** Not read, not extended, not migrated. |
| `Roles and Designations` | `d0cfd6a1-52b1-45bb-989e-a1b308bff6bd` | 3 | roles | not in the eight |
| `UL:` / `UR:` / `LL:` / `LR:` | `3f53e6a0…` `2b98f86d…` `b1e082b6…` `b0702e18…` | 2–3 | quadrant-named prototypes | four more prototypes of the same idea |

### 2.2 The stage-model family — Notion holds **no** stage authority

| database | id | rows | why not Life-OS |
|---|---|---|---|
| `Stage Cells` | `3db0a707-162f-49a1-8440-fd344527a8a2` | **100+** | the stage model lives in `LifeOS/stage-science/` (255 cells) and `lens_model.REGISTRY` |
| `Stage Cells` (2nd) | `d5dabe2b-4117-4441-a91e-95a62ce5298d` | 37 | duplicate, fewer rows |
| `Stage Lines` | `a4b9d0cc-8cdf-46cd-b337-5119c45ae300` | 48 | duplicate |
| `Stage Lines` (2nd) | `f561b4b5-e629-4c1c-870d-c930e7bf2450` | 48 | duplicate — **identical count, so neither is authoritative** |
| `Stage Ladder` | `dd3a78f9-cfff-453d-9cce-cffc2d1cd65d` | 17 | duplicate |
| `Stage Ladder` (2nd) | `bb7ca2fd-12c3-4fff-bd4b-00e4f004eb18` | 17 | duplicate — **identical count** |

**All six are prototypes.** Two pairs have *identical* row counts, so neither copy can be preferred.
**If a stage reading disagrees with `LifeOS/stage-science/`, the markdown wins and Notion is stale.**

### 2.3 Relation targets — not core, but must exist

| database | id | rows | status |
|---|---|---|---|
| `Streams` | `8c87cf6a-aea6-467d-9c6d-1a7e382be21b` | 41 | **Logbook's `Stream` and Areas' `Streams` relations resolve here.** Do not delete, do not reorganise, do not treat as core. |

### 2.4 `State` / `States` — a name collision, not a system

| database | id | rows | why not Life-OS |
|---|---|---|---|
| `State` | `37ec18ce-5aab-81b4-a206-fc058e2504fa` | 8 | **Not "state" in the stage sense.** Its id shares the `37ec18ce` prefix with Profile by coincidence of creation batch. Nothing to do with the model. |
| `States` | `32706bce-9246-480c-9b4f-9a7cde1e8054` | 5 | a smaller duplicate |

### 2.5 Everything else — 130+ databases that are content, not infrastructure

Clients, Payments, Real Estate Evaluator, Mutual Funds Analyzer, Value Analyzer, Prompt Database,
Therapies, Enneagram, Cognitive Biases, Content Pipeline, Product Category, Vendors, Weeks, Months,
Quarters, Years, Days, Anime Watch List, 50 Hook Library…

**These are your content and your projects. They are not Life-OS.** An agent touching them is
touching something outside its remit — leave them alone.

---

## 3 · The two loads that leave the eight

Seven of the eight point at each other. Two relations leave the core:

| from | relation | to | core? |
|---|---|---|---|
| Trajectory | `Axis` | `487313f6` **Axes** | **no — prototype** |
| Logbook | `Stream` | `8c87cf6a` **Streams** | **no — relation target** |
| Areas | `Streams` | `8c87cf6a` **Streams** | **no — relation target** |

**These three relations are load-bearing.** Deleting either target breaks them. But neither target
is part of the eight, and neither is to be treated as the model.

---

## 4 · The rule, in one line

> **If it is not in §1, it is not Life-OS.** It is a prototype, a duplicate, a relation target, or
> your content — and in every case an agent leaves it alone.

And the corollary that matters most:

> **When two Notion surfaces disagree, §1 decides which is real — and if neither is in §1, neither
> is real.** Querying Notion to *learn the model* is always the wrong move; the model is in
> `docs/design/2026-11-18-the-canonical-lifeos-model.md` and in `stage-diagnostics/src/lens_model.py`.

---

## 5 · How the systems join

| system | writes | reads |
|---|---|---|
| **notion-lifeos** | the eight | the eight |
| **goal-pipeline** (`genome`) | genome only | genome only |
| **stage-diagnostics** (`lens`) | **nothing in Notion** | `LifeOS/stage-science/` markdown; `lens_model` |

**No system writes another's store.** The joins are keys, not writes:

1. `genome.initiative.lifeos_key` == `Trajectory.Key`
2. genome's four current axes ↔ `Trajectory.Axis` (via the prototype `Axes`)
3. `lens` → `Trajectory` by key: `Stage Line` · `Current Stage` · `Next Rung` · `Reading State`
4. `lens` → `Logbook` by `Stream` — **not yet mapped** (no stream is bound to a line)

### 5.1 The only Notion surface stage-diagnostics owns

Four fields on Trajectory: `Stage Line` (text) · `Current Stage` (number) · `Next Rung` (number) ·
`Reading State` (select: `un-attested` / `proposed` / `confirmed` / `stale`).

**Nothing else in Notion is written by `lens`.**

---

## 6 · Rules

1. **Read this before touching Notion.** A database not in §1 is out of scope.
2. **Never create a database.** Eight exist. If a ninth seems needed, that is a question, not a decision.
3. **Never treat a Notion database as the model.** The model is in the canon and in `lens_model`.
4. **Read the property type before writing.** `status` vs `select` vs `multi_select` differ; a wrong
   type fails or silently coerces.
5. **Do not widen `Access`** (on seven of the eight: `Shared` / `Private` / `Sealed`).
6. **Do not delete.** Void, archive, supersede.
7. **Do not sum money rows** — `Balance` is a stock; twelve rows are wrongly signed.
8. **A count from one query is a lower bound.**
9. **Do not write the four stage fields by hand.** §5.1.
10. **When in doubt, leave it and ask.** A row not written is recoverable; a row written to the
    wrong database is a divergence someone later has to find.

---

## 7 · Open

| # | gap |
|---|---|
| 1 | `Streams` (41 rows) has no documented relationship to the 15 lines |
| 2 | 2,738 Logbook rows unclassified; a 375-row gap (7,984 − 2,738 ≠ 4,871) unattributed |
| 3 | Twelve wrong-signed money rows un-fixed |
| 4 | The `Axes` prototype (`487313f6`) is load-bearing for `Trajectory.Axis` |
| 5 | No Notion surface implements the evidence-class taxonomy |
| 6 | Two pairs of duplicates (`Stage Lines`, `Stage Ladder`) with identical counts — neither authoritative |