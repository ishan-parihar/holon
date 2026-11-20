# A-DELTA — what changed since the blockers round (2026-11-20, ~03:00 → 04:30)

Everything below is `[LIVE]` measured this session unless marked otherwise. Owner path is given for
every figure.

## D1 — The Notion workspace holds **155 databases**. Eight are Life-OS.

Measured by paginating `POST /v1/search` filtered to `database` to exhaustion (`has_more: false`).
`[LIVE]` — producer: this round's own session, no script kept because the count is one API call.

**Ruled by the operator this session:** the core system is exactly eight — Profile · Synthesis ·
Trajectory · Logbook · Cadence · Atlas · Areas · Skills. `Lines of Development` is **deferred**.

`[LIVE]` row counts, paginated to exhaustion:

| database | id (prefix) | rows |
|---|---|---|
| Profile | `38dc18ce` | 22 |
| Synthesis | `2acc18ce` | 377 |
| Trajectory | `38dc18ce-…-b805` | 1,076 |
| Logbook | `0baacff9` | 7,984 |
| Cadence | `4f66d24d` | 79 |
| Atlas | `a624f4d9` | 78 |
| Areas | `7e744eab` | 13 |
| Skills | `932367b0` | 23 |

**Correction to an earlier figure I published this session:** I reported "Trajectory 22 rows". That
is **Profile**. Trajectory is **1,076**. My id map had `38dc18ce-…a897` as Trajectory; it is Profile.

## D2 — Eighteen near-miss databases, named, so finding one is a recognition

`[LIVE]` counts by query. All are **out of scope**; each is listed with why.

| database | rows | why it is not Life-OS |
|---|---|---|
| `Axes` (`487313f6`) | 5 | prototype; **load-bearing** as `Trajectory.Axis` relation target |
| `Axes` (2nd, `3aca7782`) | 0 | empty duplicate |
| `Quadrants` (`4ea252b9`) | 4 | prototype of the quadrant model |
| `Drives` (`463c7d05`) | 4 | prototype; the drive layer is canon + `lens_model` |
| `Levels` (`7fa28a78`) | 8 | **wrong ontology** — 8 levels, not 17 rungs |
| `Lines of Development` (`d13daec7`) | 51 | deferred by decision |
| `Roles and Designations` (`d0cfd6a1`) | 3 | not in the eight |
| `Stage Cells` (`3db0a707`) | **100+** | stage authority is markdown + code |
| `Stage Cells` (2nd, `d5dabe2b`) | 37 | duplicate |
| `Stage Lines` (`a4b9d0cc`) | 48 | duplicate |
| `Stage Lines` (2nd, `f561b4b5`) | **48** | **identical count — neither authoritative** |
| `Stage Ladder` (`dd3a78f9`) | 17 | duplicate |
| `Stage Ladder` (2nd, `bb7ca2fd`) | **17** | **identical count — neither authoritative** |
| `Streams` (`8c87cf6a`) | 41 | **load-bearing**: `Logbook.Stream`, `Areas.Streams` |
| `State` (`37ec18ce-…-81b4`) | 8 | name collision; shares a creation-batch id prefix with Profile |
| `States` (`32706bce`) | 5 | smaller duplicate |
| four quadrant-named DBs (`UL:` `UR:` `LL:` `LR:`) | 2–3 | prototypes |
| 130+ content DBs | — | the operator's content and projects, not infrastructure |

## D3 — `Trajectory.Current Stage` is `null` on **all 1,076 rows**

`[LIVE]` — counted every row by paginating the query to exhaustion. Distribution of
`Current Stage`: `{None: 1076}`.

The four stage fields exist on Trajectory — `Stage Line` (rich_text), `Current Stage` (number),
`Next Rung` (number), `Reading State` (select) — and **no row has ever had one written**.

**No other database in the eight has a stage field at all.** Verified property-by-property for all
eight: Profile 13 props, Synthesis 16, Trajectory 38, Logbook 18, Cadence 10, Atlas 22, Areas 13,
Skills 18 — the string "stage" appears in the property set of **Trajectory only**.

## D4 — Trajectory by (Type, Status): 79 rows are `Active`

`[LIVE]` — full enumeration of 1,076 rows.

| Type | Status | rows |
|---|---|---|
| Task | Dropped | 415 |
| Task | Backlog | 219 |
| (no Type) | Dropped | 99 |
| Task | Done | 69 |
| Content | Done | 53 |
| Task | Inbox | 49 |
| **Goal** | **Active** | **24** |
| Campaign | Backlog | 20 |
| **Task** | **Active** | **20** |
| **Project** | **Active** | **20** |
| Goal | Backlog | 15 |
| Project | Done | 12 |
| Project | Dropped | 11 |
| Content | Inbox | 9 |
| **Campaign** | **Active** | **9** |
| Campaign | Dropped | 7 |
| Goal | Done | 7 |
| **Content** | **Active** | **6** |
| Content | Dropped | 4 |
| Goal | Dropped | 3 |
| Project | Paused | 2 |
| Project | Inbox | 2 |
| Campaign | Inbox | 1 |

**79 Active** (24 Goal + 20 Task + 20 Project + 9 Campaign + 6 Content). **I nearly reported zero
Active** from a single `page_size: 100` query whose first page held only Dropped/Backlog. That is the
`POPULATION` failure mode in this skill's own table, and it is why every count here is paginated.

**415 of 1,076 tasks (39%) are `Dropped`.** 219 are `Backlog`, 49 `Inbox`.

## D5 — Skills holds **agent automation**, not the operator's capacities

`[LIVE]` — all 23 rows, with their `Type`.

| Type | count | examples |
|---|---|---|
| Skill | **15** | `Run the weekly review`, `Distill a note`, `Triage the inbox`, `Plan a quarter` |
| Eval | 3 | `A note and an idea`, `Log a workout`, `Rename an option` |
| Script | 2 | `The Life-OS health check`, `The Life-OS client` |
| Reference | **3** | `Protocols, and how to author them`, `Notion API traps`, `The Life-OS data model` |

**CORRECTED 2026-11-20 (Hydrogen round, lens L5):** I first published **11 Skill / 6 Reference**.
Re-queried and counted: **15 Skill / 3 Reference**, total 23. The two numbers were transposed, and
the 15-name list in E1 was right while its label said 11.

**Every row names something the agent does.** None names a capacity the operator has.
`Skills.Area` is a relation to `Areas`; it is **empty on 22 of 23 rows**.

The operator's words this session, which this section exists to test:

> "These are general typology or areas of these elements. For example, for earning, I have several
> systems, and lanes, going, I have several existing skill, and capacities."

## D6 — Areas holds 13 rows, all ventures or domains

`[LIVE]` — Types observed: `Venture` (`LifeOS`, `Content`, `AI Consulting`) and `Domain`.

## D7 — The genome pipeline state, unchanged this session

`[LIVE]` via `scripts/genome`:

- 1 telos (`TL-0001`) at **`[stated]`** — never signed. `genome q list` Q1 open.
- 8 axes (4 `current`, 4 `superseded` tombstones). **No `current`/`as_of` reading on any.**
- 4 eros rows (objects of eros, not drive cells)
- 4 vectors, all `standing=unknown`
- 6 initiatives: IN-001..004 `chartered`, IN-005 `proposed`, IN-006 `retired`
- **`genome find drive` → `no kind 'drive'`** — the drive layer has no genome representation
- Q1–Q5 open, Q6 ruled

## D8 — stage-diagnostics state

`[LIVE]`: 138 tests pass · `tools/check_registry.py` → "registry agrees: 15 lines checked", exit 0 ·
mutations 4/4 (registry) and 3/3 (instrumentation) caught.

Corpus cells: **14 of 15 lines have zero** — the tool is correct and unexercised.
