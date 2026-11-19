---
status: proposed
date: 2026-11-20
description: "Normative: the Notion side of Life-OS is eight databases -- Profile, Synthesis, Trajectory, Logbook, Cadence, Atlas, Areas, Skills -- with their ids, row counts, the decoys named so an agent recognises a dead end, the property contracts agents get wrong, and how the three systems join."
tags: [notion, lifeos, integration, contract, canonical, databases, agent-safety]
---

# Notion-LifeOS: the canonical integration contract

**Status:** normative · **Date:** 2026-11-20 · **Supersedes:** every earlier description of the
Notion surface, including any database list in `docs/design/`.

**This document is the authority for what the Notion side of Life-OS *is*.** Where any other file,
skill, agent memory, or prior design record disagrees with it, this wins and the other is stale.

---

## 0 · Read this first, or an agent will go the wrong way

**The Notion workspace contains more than one hundred databases.** Most of them are *not* part of
Life-OS. An agent that searches Notion for "lines", "stages", "drives", "quadrants" or "streams"
will find several plausible-looking databases and can build an entire integration on the wrong one.

**The core system is eight databases. Nothing else is core.** The list is closed:

| # | database | what it holds |
|---|---|---|
| 1 | **Profile** | who you are: traits, values, principles, purpose, identity, vision, patterns |
| 2 | **Synthesis** | what you have distilled from reading, meetings and agent runs |
| 3 | **Trajectory** | what you are moving toward: goals, projects, campaigns, tasks, content |
| 4 | **Logbook** | what happened: the dated event stream |
| 5 | **Cadence** | the review clock: weeks, months, quarters, years |
| 6 | **Atlas** | who and what you are connected to: people, organizations, communities, places |
| 7 | **Areas** | the domains and ventures you operate in |
| 8 | **Skills** | the capabilities and references you run |

If a task needs something not in these eight, **stop and ask**. Do not improvise a ninth.

### 0.1 The decoys, named

These exist in the workspace and are **out of scope**. They are listed so that finding one is
recognisably a dead end rather than a discovery:

| database | why it looks relevant | why it is not |
|---|---|---|
| `Lines of Development` (51 rows) | the word "lines" | the old corpus taxonomy. **Deferred by decision, 2026-11-20.** Not core, not to be read, not to be migrated. |
| `Axes` ×2 · `Levels` · `Stage Cells` ×2 · `Stage Lines` ×2 · `Stage Ladder` ×2 | the stage model | **prototypes.** The stage model lives in `LifeOS/stage-science/` as markdown and in `stage-diagnostics` as code. Notion holds no stage authority. |
| `Drives` · `Quadrants` · `LL:` `LR:` `UL:` `UR:` | the quadrant model | **prototypes**, superseded by the canonical model in `docs/design/2026-11-18-the-canonical-lifeos-model.md`. |
| `Streams` (41 rows) | the Logbook points at it | **retained as a Logbook relation target only.** Not a core database. See §3.4. |
| ~80 others (Clients, Payments, Real Estate Evaluator, Mutual Funds Analyzer, Prompt Database, Therapies, Enneagram…) | domain content | **not Life-OS infrastructure.** Leave alone. |

**Rule:** a database not in §0 is *content*, *prototype*, or *someone else's*. It is never the
integration surface.

---

## 1 · The eight, with their real identifiers

Recorded so no agent has to search and guess. **Notion ids are stable; page ids are not.**

| database | id | rows | properties |
|---|---|---|---|
| Profile | `38dc18ce-5aab-80ed-9946-ff7f7680a897` | 22 | 13 |
| Synthesis | `2acc18ce-5aab-80f8-b13b-f5e18b1b5272` | 377 | 16 |
| Trajectory | `38dc18ce-5aab-8079-b805-ec3c476260b6` | 1,076 | 38 |
| Logbook | `0baacff9-75c7-43b0-9449-efd5011c0afc` | 7,984 | 18 |
| Cadence | `4f66d24d-000b-4e36-9f31-f2afc3cbd6d4` | 79 | 10 |
| Atlas | `a624f4d9-7071-4366-9021-6f3f0cd50e04` | 78 | 23 |
| Areas | `7e744eab-3d08-4a4e-b0f6-f99de208103f` | 13 | 13 |
| Skills | `932367b0-bb6c-464e-9362-2e51644c908f` | 23 | 18 |

Counts measured 2026-11-20 by paginating each query to exhaustion. **Any figure quoted from a
single `page_size: 100` query is a lower bound, not a count** — Logbook, Trajectory and Synthesis
all exceed 100 and will read as exactly 100 to a careless query.

### 1.1 The relation target ids these point at

Seven of the eight point at each other and at two non-core databases. The mapping:

| short id | what it is | core? |
|---|---|---|
| `38dc18ce` | Profile | **yes** |
| `2acc18ce` | Synthesis | **yes** |
| `7e744eab` | Areas | **yes** |
| `0baacff9` | Logbook | **yes** |
| `4f66d24d` | Cadence | **yes** |
| `a624f4d9` | Atlas | **yes** |
| `932367b0` | Skills | **yes** |
| `487313f6` | **Axes** | **no — prototype, see §0.1** |
| `8c87cf6a` | **Streams** | **no — Logbook relation target only** |

**The `487313f6` (Axes) and `8c87cf6a` (Streams) targets are the two places where a core database
reaches outside the core.** They are load-bearing and must not be deleted, but they are not
themselves part of the eight. Trajectory's `Axis` relation and Logbook's `Stream` relation both
resolve there.

---

## 2 · The direction of flow

One direction. Capture rises into distillation, distillation rises into direction.

```
        Logbook ──Distilled Into──► Synthesis ──Condenses Into──► Profile
           │                          │
           │ Drawn From               │ Drives
           ▼                          ▼
      (events)                  (Profile: Purpose/Value rows)
           
   Logbook ──Area──► Areas ◄──Chartered── Trajectory ──Serves──► Profile
                       │                      │
                       │                      ├── Measures ──► Streams (non-core)
                       │                      └── Cycle ──► Cadence
                       │
                       ├── Entities ──► Atlas
                       ├── Knowledge ──► Synthesis
                       └── Skills ──► Skills
```

**Reading rules that follow from the shape:**

- **Profile is the root.** `Served By` / `Serves` point *at* it. Nothing in Profile points outward
  except `Distilled From` (provenance) and `Parent`/`Children` (its own hierarchy).
- **Logbook is the only append surface.** It is written by capture, never edited after `Filed`.
  `Status: Void` is the correction path; rows are not deleted.
- **Synthesis is the only promotion surface.** A Logbook row becomes knowledge only by producing a
  Synthesis row via `Distilled Into`.
- **Trajectory is the only commitment surface.** Nothing is "being worked on" unless a Trajectory
  row exists with `Status: Active`.
- **Cadence is read-only from the agent side.** It is the clock; agents read it to know what review
  is due and write only `Review Done`.

---

## 3 · Property contracts that agents get wrong

### 3.1 `Access` is on seven of the eight — and it is not decoration

`Shared` · `Private` · `Sealed` appears on Profile, Synthesis, Trajectory, Logbook, Atlas, Areas,
Skills (not Cadence). **An agent must never write a row with a wider `Access` than the row it read
from.** Sealed rows are not to be summarised into Shared rows.

### 3.2 `Status` is a `status` type, not `select`

Profile, Synthesis, Logbook, Areas, Skills, Trajectory use Notion's `status` property type. It has
groups and cannot be written with a bare select value. Writing `{"select": ...}` to a status
property **fails**. Agents writing rows must read the property's type first.

### 3.3 Trajectory's 38 properties are mostly *not* for agents

The full set is in §1. Most are either rollups (`Cycle Key`), formulas (`This Week`), or
specialist (money: `Current`, `Target`, `Unit`, `Metric`, `Measured On`; content: `Channel`,
`Writer`). **The general-purpose minimum for creating a Trajectory row is:** `Name`, `Type`,
`Status`, `Area`, `Serves`. Everything else is optional and most should be left unset rather than
guessed.

`Reading State` (`un-attested` · `proposed` · `confirmed` · `stale`) and `Current Stage` /
`Next Rung` / `Stage Line` are **stage-model fields**. They are written only by `stage-diagnostics`
(see §4). An agent must not set them by hand.

### 3.4 `Streams` is not core but Logbook needs it

Every Logbook row has a `Stream` relation, and `Areas` has a `Streams` relation. **`Streams` must
exist and must keep its id (`8c87cf6a`)** or both relations break. It is a *relation target*, not
part of the eight, and it is not to be extended or reorganised as if it were.

### 3.5 Money rows

`Logbook.Type: Money` rows carry `Value` in `Unit: INR` and follow the money-sign rule (income
positive, expense negative, transfer as written, balance unsigned). **`Balance` rows are a stock
and must never be summed with flows.** Twelve historically wrong-signed rows exist and are
un-fixed; an agent computing a total must exclude `Type: Money` rows whose sign it has not verified.

### 3.6 Two `Axes` databases, two `Stage Cells`, two `Stage Lines`, two `Stage Ladder`

Duplicates exist. **Neither copy is authoritative.** Do not query them to learn the model. The
model is in `docs/design/2026-11-18-the-canonical-lifeos-model.md` and in
`stage-diagnostics/src/lens_model.py`.

---

## 4 · How the three systems join

| system | writes | reads |
|---|---|---|
| **notion-lifeos** | Logbook, Synthesis, Trajectory, Cadence, Atlas, Areas, Skills, Profile | all eight |
| **goal-pipeline** (`genome`) | its own store — telos, axes, eros, vectors, initiatives | genome only |
| **stage-diagnostics** (`lens`) | nothing in Notion | `LifeOS/stage-science/` markdown; `Logbook` via the Stream relation |

**No system writes to another's store.** The joins are:

1. **genome → Logbook** by key. `initiative.lifeos_key` (e.g. `traj-get-10k-cashflow-per-month`)
   is the Trajectory row's `Key`. That string is the join.
2. **genome → Trajectory** by `Axis`. The genome's four current axes (`AX-006` Physical · `AX-007`
   Emotional · `AX-003` Social · `AX-008` Material) correspond to Trajectory's `Axis` relation,
   which points at the non-core `Axes` database.
3. **stage-diagnostics → Trajectory** by key. `Stage Line` (text) + `Current Stage` / `Next Rung`
   (numbers) + `Reading State`.
4. **stage-diagnostics → Logbook** by `Stream`, when a stream is mapped to a line. **No stream is
   mapped yet** — the mapping is `Line ↔ Stream`, and it is open work.

### 4.1 The stage fields are the only Notion surface stage-diagnostics owns

`Trajectory.Stage Line` · `Current Stage` · `Next Rung` · `Reading State`. Four fields. **If a
stage reading disagrees with the markdown in `LifeOS/stage-science/`, the markdown wins and the
Notion field is stale.**

---

## 5 · What is deliberately *not* in Notion

- **The stage model.** 255 cells and 15 line registries live as markdown in
  `LifeOS/stage-science/`, and as `REGISTRY` in `stage-diagnostics/src/lens_model.py`. Notion holds
  four *readings* on Trajectory rows, not the model.
- **The drive model.** eros/agape × agency/communion is in the canonical model and in `lens_model`.
  The `Drives` database is a prototype.
- **The line taxonomy.** Deferred by decision, 2026-11-20. The 51-row `Lines of Development`
  database is not to be read, extended, or migrated.
- **Genre / evidence class.** The evidence-class taxonomy is a design record; no Notion property
  implements it yet.

---

## 6 · Rules for an agent working here

1. **Read this file before touching Notion.** If a task names a database not in §0, it is out of
   scope until a human adds it.
2. **Never create a database.** Eight exist. If a ninth seems necessary, that is a question for the
   operator, not a decision for an agent.
3. **Read the property type before writing.** Status vs select vs multi_select behave differently;
   a wrong type fails or, worse, silently coerces.
4. **Do not widen `Access`.** Ever.
5. **Do not delete.** Void, archive, supersede — the store is append-mostly.
6. **Do not sum money.** See §3.5.
7. **Do not write stage fields by hand.** §4.1.
8. **A count from one query is a lower bound.** Paginate or say "≥N".
9. **If two Notion surfaces disagree, this file decides which is real** — and if neither is in §0,
   neither is real.
10. **When in doubt, leave it and ask.** A row not written is recoverable; a row written to the
    wrong database is a divergence someone later has to find.

---

## 7 · Open items in this contract

| # | gap | owner |
|---|---|---|
| 1 | `Streams` has 41 rows and no documented relationship to the 15 lines | open |
| 2 | 2,738 Logbook rows unclassified; a 375-row gap (7,984 − 2,738 ≠ 4,871) unattributed | open |
| 3 | Twelve wrong-signed money rows un-fixed | open |
| 4 | The `Axes` relation target (`487313f6`) is a prototype yet load-bearing | open |
| 5 | No Notion surface implements the evidence-class taxonomy | open |
| 6 | Two duplicate `Axes`/`Stage Cells`/`Stage Lines`/`Stage Ladder` pairs, neither authoritative | open |