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

### Atlas — `a624f4d9-7071-4366-9021-6f3f0cd50e04` — 78 rows, 22 props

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
`Area` relation→Areas · `Parent`/`Children`/`Uses`/`Used By` relation→Skills · `Last Reviewed` date ·
`Access` select `[Shared, Private, Sealed]`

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
