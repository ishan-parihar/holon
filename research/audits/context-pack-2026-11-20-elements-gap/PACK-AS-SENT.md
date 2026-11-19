# CONTEXT PACK — context-pack-2026-11-20-elements-gap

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


# SECTION A-DELTA

# FILE: research/audits/context-pack-2026-11-20-elements-gap/A-DELTA.md (lines 1,143)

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

## D2 — Twenty-eight near-miss databases, named, so finding one is a recognition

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
| Skill | 11 | `Run the weekly review`, `Distill a note`, `Triage the inbox`, `Plan a quarter` |
| Eval | 3 | `A note and an idea`, `Log a workout`, `Rename an option` |
| Script | 2 | `The Life-OS health check`, `The Life-OS client` |
| Reference | 6 | `Protocols, and how to author them`, `Notion API traps`, `The Life-OS data model` |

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

# SECTION B-ASK

# FILE: research/audits/context-pack-2026-11-20-elements-gap/B-ASK.md (lines 1,85)

# B-ASK — the architectural gap this round is about

## The question, in the operator's words

> "These are general typology or areas of these elements. For example, for earning, I have several
> systems, and lanes, going, I have several existing skill, and capacities."

And, earlier the same session:

> "There are two types of standing/trajectory/milestone; general and specific. General are the
> ontological structural science, and the epistemological lens required for stage-diagnostics, and
> trajectory operationalization, whereas the specific correlate to the elements within those
> dimensions that have to go through their stages of complexity, order, coherence, and
> harmonization. The elements need to be extracted for each line so that we can map it into ALTAS,
> PROFILE, TRAJECTORY or relevant DB for tracking, standing, and operationalizing it through
> lifeos."

## The gap, stated precisely

**The model has fifteen lines. The operator has elements. There is no representation of an
element anywhere in the system, and no rule for which database receives one.**

Concretely, four failures at once:

### G1 — `Skills` is the wrong shape for a capacity

`Skills` holds 23 rows and **every one names something the agent does** — `Run the weekly review`,
`Distill a note`, `Triage the inbox`. The operator's "existing skill, and capacities" are not there.
`Skills.Type` offers `Collection · Skill · Reference · Script · Template · Eval` — **no value for a
human capacity.** `Skills.Area` is empty on 22 of 23.

So the one database whose name matches the word "skills" is about *agent* skills, and cannot hold the
operator's.

### G2 — Only `Trajectory` has stage fields, and none is ever written

`Current Stage` is `null` on all 1,076 rows (`# SECTION A-DELTA` D3). The four fields exist —
`Stage Line`, `Current Stage`, `Next Rung`, `Reading State` — and nothing writes them.

**No other database has a stage property at all.** So a staged element can only be placed in
Trajectory, and Trajectory is *goals*.

### G3 — "Systems and lanes" has no type anywhere

The operator says of `earning`: several **systems**, several **lanes**. Neither word exists as a type
or property in any of the eight databases. `Trajectory.Type` offers
`Goal · Project · Campaign · Task · Content`. `Areas.Type` offers `Domain · Venture`. Nothing offers
*system* or *lane*.

### G4 — The boundary is documented, the elements are not

`docs/design/2026-11-20-the-notion-boundary.md` now draws the line: 155 databases, eight core,
twenty-eight near-misses named. That closes the *divergence* risk.

What it does **not** do is say **where an element goes**. An agent reading it knows what to ignore;
it does not know what to write, or where.

## What a good answer must do

1. Say **what an element is** — with enough precision that two agents would extract the same list.
2. Say **which database each kind of element lands in**, and **which property carries its stage**.
3. Not create a ninth database without saying why eight cannot hold it.
4. Not make `Skills` carry human capacities by overloading it — or, if it must, say what breaks.
5. Say what the stage fields on Trajectory are *for* if only Trajectory has them.

## What is out of scope this round

- **Do not** re-litigate the boundary. Eight databases, ruled 2026-11-20.
- **Do not** re-litigate `Lines of Development`. Deferred by decision.
- **Do not** re-derive the stage model. It is 255 cells and 15 registries, complete.
- **Do not** propose editing Notion. This round is about the *architecture*, not a migration.

## Rulings this round must produce

Each ruling: a recommendation, the pack facts that carry it, the one measurement that would settle
it, and confidence.

| id | the ruling |
|---|---|
| **A-1** | What **is** an element? A type, an instance, or a typed record? |
| **A-2** | Which database holds an element, by element-kind? |
| **A-3** | Which property carries an element's stage — `Trajectory.Current Stage`, or something else? |
| **A-4** | Do human capacities belong in `Skills` (overloaded), in `Atlas` (wrong shape), or in a ninth database? |
| **A-5** | What are "systems" and "lanes", and where do they live? |
| **A-6** | What is the minimum change that makes standing readable, given `Current Stage` is null on 1,076 of 1,076? |

# SECTION C-LAW

# FILE: research/audits/context-pack-2026-11-20-elements-gap/C-LAW.md (lines 1,71)

# C-LAW — the rules a proposal must survive, verbatim

## L1 — The boundary, ruled by the operator 2026-11-20

From `docs/design/2026-11-20-the-notion-boundary.md`:

> **If it is not in §1, it is not Life-OS.** It is a prototype, a duplicate, a relation target, or
> your content — and in every case an agent leaves it alone.

> **When two Notion surfaces disagree, §1 decides which is real — and if neither is in §1, neither is
> real.** Querying Notion to *learn the model* is always the wrong move; the model is in
> `docs/design/2026-11-18-the-canonical-lifeos-model.md` and in `stage-diagnostics/src/lens_model.py`.

The eight, verbatim from that file: Profile · Synthesis · Trajectory · Logbook · Cadence · Atlas ·
Areas · Skills.

## L2 — `Lines of Development` is deferred

> "`Lines of Development` is deferred by decision. The 51-row database is out of scope: not to be
> read, not to be extended, and not to be migrated."

From the canon §8.9. The operator's words: *"Defer working on the notions lines of development
database."*

## L3 — Two layers, general and specific

The operator, verbatim:

> "There are two types of standing/trajectory/milestone; general and specific. General are the
> ontological structural science, and the epistemological lens required for stage-diagnostics, and
> trajectory operationalization, whereas the specific correlate to the elements within those
> dimensions that have to go through their stages of complexity, order, coherence, and
> harmonization."

## L4 — Compounding is the telos's mechanism, per line

The operator, verbatim:

> "Take it from the understanding that how assets compound increasing cashflow that result in the
> expansion and increasing sophistication in the assets. Similarly, it would be happening at each
> system across each dimension."

## L5 — Top-down, not inferred from data

The operator, verbatim:

> "it is a general structural-architecture, therefore it must not be inferred from the existing
> ground-data. It would form the first-principle basis of what we track, do and operationalize. We
> are working from a top-down manner right now."

## L6 — The eight are closed

The operator, verbatim:

> "Our core database system only includes the DATABASES: Profile · Synthesis · Trajectory · Logbook ·
> Cadence · Atlas · Areas · Skills"

## L7 — Nothing is deleted, superseded

Standing rule from earlier in the programme: nothing is deleted; it is superseded or archived. A
proposal that removes a database or a row is out of scope.

## L8 — No fabricated precision

Standing rule: label every claim verified / derived / reported / guessed. A proposal resting on an
`[UNCONFIRMED]` row is a preference and must be named as one.

## L9 — No Notion writes this round

The operator's constraint, and this round's scope: the round is about **architecture**, not a
migration. Nothing here should be written to Notion as a consequence of this round alone.

# SECTION D-EVIDENCE

# FILE: research/audits/context-pack-2026-11-20-elements-gap/D-EVIDENCE.md (lines 1,154)

# D-EVIDENCE — every schema and figure, with its class, population, basis and owner

All `[LIVE]` unless marked. Population is stated per row. Owner is the API call or file that
produced it; a reviewer with no session history can re-derive every number here from Notion.

---

## E1 — The eight databases, property by property

Basis: `GET /v1/databases/{id}`, property list verbatim. Population: the whole database.

### Profile — `38dc18ce-5aab-80ed-9946-ff7f7680a897` — 22 rows, 13 props

`Name` title · `ID` unique_id · `Summary` rich_text · `Key` rich_text ·
`Type` **multi_select** `[Trait, Value, Principle, Purpose, Identity, Vision, Pattern]` ·
`Status` **status** `[Draft, Active, Evolving, Archived]` ·
`Parent` relation→Profile · `Children` relation→Profile · `Served By` relation→Profile ·
`Distilled From` relation→Synthesis · `Review Cadence` select `[Monthly, Quarterly, Annual, Event-driven]` ·
`Access` select `[Shared, Private, Sealed]` · `Last Updated` date

**Note the absence:** no number, no stage, no rung, no measure. A Profile row is a *statement about
the operator*, not a thing with a level.

Observed rows: `Strategic-Ideal` (Type=Vision) · `Identity (Ishan Parihar)` (Type=Identity) ·
`Purpose` (Type=Purpose).

### Synthesis — `2acc18ce-5aab-80f8-b13b-f5e18b1b5272` — 377 rows, 16 props

`Name` title · `ID` · `Key` rich_text · `Summary` rich_text · `Source URL` url ·
`Type` **select** `[Note, Insight, Reference, Weekly reading]` ·
`Status` **status** `[Raw, Distilled, Applied, Archived]` ·
`Source` select `[Me, Web Clip, Voice, Agent, Import]` ·
`Direction` select `[invest, maintain, drain, unclear]` ·
`Area` relation→Areas · `Drives` relation→Profile · `Condenses Into` relation→Profile ·
`Referenced In` relation→Atlas · `Drawn From` relation→Logbook ·
`Access` select · `Captured` date

### Trajectory — `38dc18ce-5aab-8079-b805-ec3c476260b6` — 1,076 rows, 38 props

**The only database with stage fields.**

`Name` title · `ID` · `Key` rich_text · `Summary` rich_text · `Link` url
`Type` **select** `[Goal, Project, Campaign, Task, Content]` ·
`Status` **status** `[Inbox, Backlog, Active, Paused, Done, Dropped]` ·
`Priority` select `[P1, P2, P3, P4]` · `Owner` select `[Me, Agent]` ·
`Writer` select `[human, compass, forge, campaigns, logbook]` ·
`Channel` select `[LinkedIn, Instagram, YouTube, Substack, Newsletter, Blog, X, Podcast, Medium, Other]` ·
`Reading State` select `[un-attested, proposed, confirmed, stale]`
**`Stage Line` rich_text** · **`Current Stage` number** · **`Next Rung` number** ·
`Current` number · `Target` number · `Unit` rich_text · `Metric` rich_text ·
`Measured On` date · `Closed On` date · `Due` date · `Start Date` date ·
`This Week` **formula** · `Cycle Key` **rollup** ·
`Area` relation→Areas · `Chartered` relation→Areas · `Axis` relation→**Axes (`487313f6`)** ·
`Serves` relation→Profile · `Anchored` relation→Profile · `Anchor` relation→Profile ·
`Parent` relation→Trajectory · `Children` relation→Trajectory ·
`Involves` relation→Atlas · `Measures` relation→**Streams (`8c87cf6a`)** ·
`Driven By` relation→Synthesis · `Cycle` relation→Cadence · `Access` select

**No `System`. No `Lane`. No `Capacity`. No `Element`.**

### Logbook — `0baacff9-75c7-43b0-9449-efd5011c0afc` — 7,984 rows, 18 props

`Name` title · `ID` · `Key` rich_text · `Summary` rich_text ·
`Type` select `[Activity, Diet, Body, Mind, Money, Interaction, System, Work, Resource, Spirit]` ·
`Status` **status** `[Captured, Filed, Void]` ·
`Unit` select `[INR, USD, kcal, min, hours, score 1-5, kg, mg, count]` ·
`Value` number · `Duration` **formula** · `Period` **formula** · `Dimension` **formula** ·
`Date` date · `Source` select `[Me, Agent, Calendar, Import, Legacy]` ·
`Area` relation→Areas · `Stream` relation→**Streams (`8c87cf6a`)** ·
`Involves` relation→Atlas · `Distilled Into` relation→Synthesis · `Access` select

**`Type` contains `System` — but as an event type, not the operator's "systems".**

### Cadence — `4f66d24d-000b-4e36-9f31-f2afc3cbd6d4` — 79 rows, 10 props

`Name` title · `ID` · `Key` · `Summary` · `Dates` date · `Review Done` checkbox ·
`Type` select `[Week, Month, Quarter, Year]` ·
`Planned Work` relation→Trajectory · `Parent`/`Children` relation→Cadence

### Atlas — `a624f4d9-7071-4366-9021-6f3f0cd50e04` — 78 rows, 23 props

`Name` title · `Key` · `Summary` ·
`Type` select `[Person, Organization, Community, Place]` ·
`Status` select `[Active, Inactive, Archived]` ·
`Relationship Status` select `[Family Member, Mentor, Close Friend, Close Acquaintance, Coworker, Acquaintance]` ·
`Networking Profile` select `[Key Ally, Active Collaborator, Mentor/Advisor, Protégé/Mentee, Peer/Sounding Board]` ·
`Strategic Value` select `[Core, Supporting, Peripheral]` ·
`Desired Trajectory` select `[Deepen, Maintain, Activate, Graceful Exit, Inactive]` ·
`Community Type` select `[Professional, Personal, Spiritual, Creative, Investment, Mastermind]` ·
`Touch Every` select `[Weekly, Fortnightly, Monthly, Quarterly, Never]` ·
`City` select `[Noida, Janakpuri, Delhi, Greater Noida, Gurgaon, Ghaziabad, Faridabad, Meerut, Aligarh, Varanasi]` ·
`Timezone` select `[IST, EST, PST, GMT, GST]` ·
`Professional Domain` rich_text · `Reconnect By` date ·
`Area` relation→Areas · `Involved In` relation→Trajectory · `Subject Of` relation→Logbook ·
`Referenced In` relation→Synthesis · `Parent`/`Children` relation→Atlas · `Access` select

**`Strategic Value: Core/Supporting/Peripheral` is the closest thing anywhere to a standing — but it
is a three-value judgement about a person, not a stage.**

### Areas — `7e744eab-3d08-4a4e-b0f6-f99de208103f` — 13 rows, 13 props

`Name` title · `Key` · `Summary` · `Type` select `[Domain, Venture]` ·
`Status` **status** `[Draft, Active, Dormant]` ·
`Charter` relation→Trajectory · `Work` relation→Trajectory · `Knowledge` relation→Synthesis ·
`Skills` relation→Skills · `Streams` relation→**Streams (`8c87cf6a`)** ·
`Entities` relation→Atlas · `Events` relation→Logbook · `Access` select

Observed: `LifeOS` (Venture) · `Content` (Venture) · `AI Consulting` (Venture).

### Skills — `932367b0-bb6c-464e-9362-2e51644c908f` — 23 rows, 18 props

`Name` title · `ID` · `Key` · `Summary` · `Path` rich_text · `When to use` rich_text ·
`Type` select `[Collection, Skill, Reference, Script, Template, Eval]` ·
`Status` **status** `[Draft, Testing, Active, Archived]` ·
`Trigger` select `[Queue, Schedule, Event, Request]` · `Owner` select `[Me, Agent]` ·
`Operates On` **multi_select** `[Areas, Profile, Trajectory, Logbook, Streams, Synthesis, Atlas, Cadence, Skills, Workspace]` ·
`Area` relation→Areas · `Parent`/`Children`/`Uses`/`Used By` relation→Skills · `Last Reviewed` date

**`Type` has no value for a human capacity. `Operates On` lists what the skill touches, not what the
operator can do.**

All 23 rows, with Type: 11 `Skill` (Run the weekly review, Distill a note, Triage the inbox, Plan a
quarter, Enrich an untriaged event, Log a note, Capture an intention, Capture a life event, Work with
the Life-OS workspace, Change a schema safely, Write or improve a skill, Archive a row or database,
Keep an identity row true, Maintain a life area, Maintain an entity) · 3 `Eval` · 2 `Script` ·
6 `Reference`. **`Area` is empty on 22 of 23.**

---

## E2 — The join keys, and where they break

| join | left | right | state |
|---|---|---|---|
| `genome.initiative.lifeos_key` = `Trajectory.Key` | genome | Trajectory | IN-001..004 carry `lifeos_key`; **unverified whether the target rows exist** |
| genome axis ↔ `Trajectory.Axis` | genome | Axes (`487313f6`, 5 rows) | genome has 8 axes; Notion has 5 rows in a **prototype** database |
| `lens` → Trajectory by key | lens | Trajectory | writes `Stage Line`, `Current Stage`, `Next Rung`, `Reading State` — **all null today** |
| `lens` → Logbook by `Stream` | lens | Streams (41) | **no stream is mapped to a line** |

**The `lifeos_key` join is the only one that could already work, and it is unverified.** Genome's
initiatives name keys like `traj-get-10k-cashflow-per-month`; no query has confirmed a Trajectory row
with that `Key` exists.

---

## E3 — The stage model, for reference (not under review)

`[CERT]` — 255 cells (15 lines × 17 rungs), 15 registry files, crosswalk clean, 138 tests, registry
gate green. Held in `LifeOS/stage-science/` and `stage-diagnostics/src/lens_model.py`. **Notion holds
no copy that anyone treats as authoritative** — six stage databases exist and all are prototypes
(`# SECTION A-DELTA` D2).

Terminal rungs, per line: 17 `craft` `earning` `operations` · 16 `rest` · 15 `emotion` `cognition`
`conation` `meaning` · 14 `vitality` `form` · 13 `attention` `bond` `community` `audience`
`stewardship`.

# SECTION E-ANALYSIS

# FILE: research/audits/context-pack-2026-11-20-elements-gap/E-ANALYSIS.md (lines 1,85)

# E-ANALYSIS — the candidate architecture under review

**This is my proposal, not the operator's.** It is here to be attacked. Every claim is mine.

## The proposal in one paragraph

An **element** is a *typed record of a thing the operator has, whose position on a line's ladder is
a fact about it*. Each element lands in one of the eight databases, chosen by what it **is**, not by
what line it belongs to. Its stage is carried in **one** place — currently `Trajectory.Current
Stage`, because that is the only stage field that exists.

## The three candidate architectures

### Candidate 1 — elements are Trajectory rows

Every element becomes a `Trajectory` row with `Stage Line` set and `Current Stage` set.

- **For:** zero schema change. The four stage fields already exist.
- **Against:** Trajectory is *goals* — `Type` is `Goal/Project/Campaign/Task/Content`, `Status` runs
  `Inbox→Backlog→Active→Paused→Done→Dropped`. A sleep habit is not a goal. 1,076 rows would become
  thousands. `Dropped` (415 already) would become the resting state of most elements.
- **Fails A-5:** "systems and lanes" are not Trajectory types.

### Candidate 2 — elements are a typed row in their natural database

- a **tie** → Atlas (it is a Person)
- a **membership** → Atlas (Community)
- a **venture/domain** → Areas
- a **capacity/skill** → Skills
- a **commitment** → Trajectory
- an **event** → Logbook
- a **value/trait** → Profile

- **For:** no new database; each element sits where its kind already lives.
- **Against:** **only Trajectory has a stage field.** Atlas, Areas, Skills, Profile, Logbook have
  none. So this candidate places elements correctly and then cannot record their stage — the
  `Skills` capacity at rung 9 and rung 13 look identical.
- **Fails A-3**, which is the whole question.

### Candidate 3 — elements are rows in a ninth database

One `Elements` database: `Name` · `Line` (select, 15) · `Element Type` · `Stage Line` ·
`Current Stage` · `Next Rung` · `Reading State` · `Lives In` (relation to whichever of the eight
holds the real thing).

- **For:** one place for stage; one place to see standing across all fifteen lines; the eight stay
  untouched.
- **Against:** **it is a ninth database**, and the operator ruled eight on 2026-11-20.
- **The counter-argument, which is mine:** the ruling was about *what is Life-OS* — a boundary
  against 147 databases of content. A ninth database created by the model it serves is a different
  act from adopting a pre-existing one. But that is an interpretation, and the operator should make
  it, not me.

## What each candidate costs

| | schema change | where standing lives | can see all 15 lines | violates the eight |
|---|---|---|---|---|
| 1 · Trajectory rows | none | `Trajectory.Current Stage` | no | no |
| 2 · natural database | **stage field on 5 more DBs** | five places | no | no |
| 3 · ninth DB | one new DB | one place | **yes** | **yes** |

## The four defects this proposal is trying not to add

From this skill's own guidance and this session's record:

1. **Don't add a bottleneck.** Candidate 1 makes Trajectory the single write path for everything,
   so every element write contends on one 1,076-row database.
2. **Don't add redundancy.** Candidate 2 writes the same stage into five databases, so five can
   disagree.
3. **Don't add fragmentation.** Candidate 1 puts elements where their kind does not belong, so a
   capacity hides among goals.
4. **Don't add an integration gap.** Candidate 3 fixes standing and *creates* a seam: `Elements`
   must be kept in sync with the eight.

**Every candidate trades one for another. That is the finding, and the round should say which trade
is cheapest.**

## What I do not know

- Whether the operator's "systems" and "lanes" are **Trajectory Projects** under another name, or
  something the model has no slot for. `[UNCONFIRMED]` — I have not asked.
- Whether `genome.initiative.lifeos_key` resolves to real Trajectory rows. `[UNCONFIRMED]`.
- Whether the 415 `Dropped` tasks are **retired** or **abandoned** — the status is one value for two
  different facts.
- What the 99 Trajectory rows with **no `Type` at all** are. `[UNCONFIRMED]`.

# SECTION F-LENSES

# FILE: research/audits/context-pack-2026-11-20-elements-gap/F-LENSES.md (lines 1,32)

# F-LENSES — instruments the reply must use

Each lens must name **one finding the pack's own words cannot express**. A lens that only restates
the pack has not been used.

**L1 — Rank, do not list.** Rank the six rulings by **cost-of-being-wrong × difficulty-of-undo**,
and separate *structural* undo difficulty (persisted rows, a new database, a schema change) from
*conventional* difficulty (a config value nobody has revisited). Name the three that matter most.

**L2 — Name the trade per candidate.** For each of the three candidate architectures, say which of
the four defects in `# SECTION E-ANALYSIS` it **reduces** and which it **adds**. A candidate that
removes a bottleneck by adding a seam is a trade; the operator should see the trade, not a verdict.

**L3 — Find what the eight cannot express at all.** Name one thing the operator said this session
("several systems, and lanes") that **no property in any of the eight databases can hold**. If you
think it can be held, name the property.

**L4 — Price the smallest change.** Given `Current Stage` is `null` on 1,076 of 1,076 rows, what is
the **smallest** change that makes standing readable? Not the best architecture — the smallest.

**L5 — Audit the pack.** Pick one figure in `# SECTION D-EVIDENCE` and re-derive it from the pack
alone. Say whether it holds. If it does not, say which number is wrong.

**L6 — Say what the model structurally does not see.** This model has fifteen lines and no element.
What does a system built this way **not** notice about the operator's life? Name one thing.

**L7 — The absent-reader test.** Name one thing in the pack that is *written but never read* by any
of the three systems (notion-lifeos, goal-pipeline, stage-diagnostics). Candidates: `Skills.Operates
On`, `Atlas.Strategic Value`, `Trajectory.Reading State`, `Synthesis.Direction`.

**Six rulings must be answered (A-1..A-6 in `# SECTION B-ASK`).** If you find a seventh the sheet
should have carried, name it and say why it was missing.
