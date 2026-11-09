# Life-OS Agent Spec

The operating contract for anything — agent or human — working inside the Life-OS workspace. Eight databases, one dialect, and a set of rules that exist because something went wrong when they were absent.

**If you read nothing else, read this.** A row of intent lives in Trajectory, an event in Logbook, a thought in Synthesis, a person or thing in Atlas, a domain or venture in Areas, a belief about yourself in Profile, a time period in Cadence, and a procedure in Skills. One row, one home. Everything else in the workspace belongs to someone else and must never be written to. Capture with two fields, enrich within a day, and never write a row that is Sealed, a measured value on someone else's goal, or an identity statement.

---

## 1. The system in one page

| Database | Holds | One row is | Rows |
|---|---|---|---|
| **Areas** | the dimension everything is filed against | a life domain or a venture | 13 |
| **Profile** | who I am and what I stand for | a purpose, identity, vision, value, principle, trait or pattern | 22 |
| **Trajectory** | intent with an end | a goal, project, campaign, task or content piece | 1,071 |
| **Logbook** | what happened | one event | 7,984 |
| **Synthesis** | what I know | a note, an insight or a reference | 365 |
| **Atlas** | who and what exists | a person, organization, community or place | 77 |
| **Cadence** | the time spine and the review log | a week, month, quarter or year | 79 |
| **Skills** | how the work is done, as a bundle of skills | a collection, skill, reference, script, template or eval | 23 |

**The map of the workspace.** These eight are the Life-OS tier. Everything else is out of scope:

- **Parked under the Archive page** — nine retired databases that must never be written to: State, Days, Weeks, Months, Quarters, Years, Activity Types, Community, Notes Management.
- **Under Datahouse** — a separate vault: People, Knowledge Categories, Goods & Services, Documents.
- **Elsewhere in the workspace** — unrelated projects (Anime Watch List, Real Estate Evaluator, Paper Assets, Mutual Funds Analyzer, and others). Not yours. Not Life-OS.

**Where the pages are.** `Life-OS Home` is the dashboard. `Agent Spec` is this document. `Skills` is the database of procedures. `Archive` holds what was retired. The `DATABASES` toggle holds the databases.

---

## 2. The shared dialect

| Property | Meaning |
|---|---|
| `ID` | Notion's stable row id. Never re-used, never re-created. |
| `Name` | The title. Human-facing, renameable. |
| `Type` | What kind of row this is. The ladder differs per database (below). |
| `Status` | Lifecycle state. Where the database has one. |
| `Area` | A relation to an **Areas** row — a life domain or venture. |
| `Summary` | One sentence, under 200 characters. Derived from the body, not invented. |
| `Key` | A stable machine key. Written once, never changed, never renamed with the row. |
| `Access` | `Shared`, `Private` or `Sealed`. |
| `Parent` / `Children` | The containment hierarchy, where the database has one. |
| `Anchor` | The root Goal a row serves — why it exists. Never the same as Parent. |
| `Charter` | On Areas: the standing outcome the Area serves. |
| `Closed On` | The date a row reached Done or Dropped. |
| `Measured On` | The date a Goal's `Current` was last measured. |

### Type ladders

- **Areas**: `Domain` · `Venture`
- **Profile**: `Purpose` · `Identity` · `Vision` · `Value` · `Principle` · `Trait` · `Pattern`
- **Trajectory**: `Goal` · `Project` · `Campaign` · `Task` · `Content`
- **Logbook**: `Body` · `Diet` · `Mind` · `Activity` · `Work` · `Money` · `Interaction` · `System`
- **Synthesis**: `Note` · `Insight` · `Reference`
- **Atlas**: `Person` · `Organization` · `Community` · `Place`
- **Cadence**: `Week` · `Month` · `Quarter` · `Year`
- **Skills**: `Collection` · `Skill` · `Reference` · `Script` · `Template` · `Eval`

### Status ladders

- **Trajectory**: `Inbox` → `Backlog` → `Active` → (`Paused`) → `Done`, or `Dropped`
- **Synthesis**: `Raw` → `Distilled` → `Applied`, or `Archived` — this is the work queue agents poll
- **Profile**: `Draft` → `Active` → `Evolving` → `Archived`
- **Areas**: `Draft` → `Active` → `Dormant`
- **Atlas**: `Active` · `Inactive` · `Archived`
- **Skills**: `Draft` → `Testing` → `Active`, or `Archived`
- **Priority** (Trajectory only): `P1` · `P2` · `P3` · `P4`

### The 13 areas

**Domains** — `area-health` · `area-finance` · `area-mind` · `area-spirit` · `area-relationships`
**Ventures** — `area-job-engine` · `area-freelance-engine` · `area-quant-finance` · `area-design-aesthetics` · `area-research-engine` · `area-ai-consulting` · `area-content` · `area-lifeos`

Six themes were folded into their parents and must not be re-created: Capital & Leverage → Finance · Self-Mastery → Mind · Relational Ecosystem and Collective Development → Relationships · Strategic Intelligence → Research Engine · Infrastructure Sovereignty → LifeOS.

### Key conventions

| Database | Key |
|---|---|
| Profile | `val-…` · `principle-…` · `trait-…` · `purpose-purpose` · `identity-ishan-parihar` · `vision-policy` |
| Areas | `area-<slug>` |
| Trajectory | `traj-…`. The writer lives in `Writer` (`human`, `compass`, `forge`, `campaigns`, `logbook`), never in the Key. Legacy keys keep their old prefixes (`forge:…`, `campaigns:…`); new rows use `traj-<slug>` |
| Logbook | `log-<yyyymmdd>-<slug>`, or `sleep:YYYY-MM-DD`, or `cal:<eventId>` |
| Synthesis | `syn-<slug>`, or the URL hash when the row came from a link |
| Atlas | `atlas-<slug>` for a person, `org-<slug>` for an organization |
| Cadence | `2026-W45` · `2026-09` · `2026-Q4` · `2026` |
| Skills | `skill-<slug>` |

---

## 3. The relations are the spine

Titles are labels; relations are the truth. When two rows are the same thing, link them — never rely on a shared name.

| Relation | From → To | Twin on the other side |
|---|---|---|
| `Area` | Trajectory, Logbook, Synthesis, Atlas, Skills → Areas | Areas.`Work`, Areas.`Events`, Areas.`Knowledge`, Areas.`Entities`, Areas.`Skills` |
| `Charter` | Areas → Trajectory | Trajectory.`Chartered` |
| `Cycle` | Trajectory → Cadence | Cadence.`Planned Work` |
| `Involves` | Trajectory, Logbook → Atlas | Atlas.`Involved In`, Atlas.`Subject Of` |
| `Serves` | Trajectory → Profile | Profile.`Served By` |
| `Anchor` | Trajectory → Trajectory | Trajectory.`Anchored` |
| `Parent` / `Children` | within Trajectory | inverse |
| `Distilled From` | Profile → Synthesis | Synthesis.`Condenses Into` |
| `Driven By` | Trajectory → Synthesis | Synthesis.`Drives` |
| `Logs` | Trajectory ↔ Logbook | Logbook.`Logs` |
| `Referenced In` | Atlas ↔ Synthesis | Synthesis.`Referenced In` |

Every relation in the workspace is dual. A one-way relation is a hole in the spine: an agent
that reaches it from one side cannot walk back.

### The five coordinates

Every row is located by five fields, and nothing else is a coordinate. Read them
in this order and you know what a row is, how committed it is, when, why, and
where:

| Coordinate | Answers | Stored in |
|---|---|---|
| **Type** | what it is | `Type` — Goal · Project · Campaign · Task · Content |
| **Status** | how committed it is | `Status` — Inbox · Backlog · Active · Paused · Done · Dropped |
| **Cycle** | when it is committed | `Cycle` → Cadence; never cleared on Done |
| **Anchor** | why it exists | `Anchor` → the root Goal it serves |
| **Area** | where it belongs | `Area` → one Areas row |

**Anchor is not Parent.** `Parent` is containment — what is inside what.
`Anchor` is purpose — which outcome the work serves. A row may have both, one,
or neither; a row with no Parent is not an orphan if it has an Anchor. Reading
"why" is therefore one read: the row's `Anchor` points at a Goal, and that
Goal's `Serves` points at the Profile Value.

**Every live row resolves to an Anchor.** How it resolves:

1. the topmost Goal in its containment tree (its own Anchor if it is a root Goal);
2. otherwise the **Charter** of its Area — the standing outcome that Area serves;
3. otherwise it is not shaped yet, and it waits in the Inbox.

An Area with no Charter leaves its standalone work unanchored, so every Area
carries one. The 13 Areas are chartered onto the four outcome roots, so
standalone work resolves without anyone guessing a parent for it.

**Area is inherited, not copied.** A row with no Area takes its Parent's Area;
a row with neither takes the Charter's area. One Area, no more: it routes, and
it never overrides `Type`, `Status` or `Access`.

**The legal-parent matrix.** The ladder is `Goal > Project | Campaign > Task | Content`. The
matrix says what may sit above what, and it is carried by each `Type` option's own
description, so the schema itself is the spec:

| Type | Parent | Cycle | Required before Active | Done means |
|---|---|---|---|---|
| Goal | a Goal, or nothing; depth capped at 3 (Anchor > Year > Quarter) | Year or Quarter | `Serves` if it is a root; Metric, Target and Unit if it is measurable | `Current` ≥ `Target` with `Measured On`, or every child is Done; `Closed On` set |
| Project | a Goal, or none | Quarter | an Anchor that resolves | every child is Done; `Closed On` set |
| Campaign | a Goal, or none | Quarter | an Anchor that resolves; `Start Date` and `Due` carry the window | the window ended; `Closed On` set |
| Task | a Project or a Campaign, or nothing when `Area` is set | Week | an Anchor that resolves | the work is done; `Closed On` set |
| Content | a Campaign, or a Project for a one-off, or none | Week | an Anchor that resolves; `Due` is the publish date, `Channel` is where | `Link` is set; `Closed On` set |

- Subtasks are **checklists in the page body**, not rows.
- `Serves` is required on a root Goal and inherited below it: walk `Parent` to the root
  Goal and read the Value there.
- `Status = Active` means committed, so an Active row always carries a `Cycle`.
- `Due` is an external deadline or a publish date. It is not a commitment — `Cycle` is.
- `Closed On` is stamped at the moment a row reaches Done or Dropped, never afterwards.
  `Measured On` is stamped when a Goal's `Current` is written.

**A dual relation is one relation under two names.** Dropping one side deletes the twin *and every value on it*. That is why `Profile.Area` was renamed rather than dropped when the Area dimension moved to its own database — dropping it would have destroyed 6,085 values in one call.

**Where an entity lives.** An entity lives in the Atlas. A row that used to be filed in Trajectory keeps a `Dropped` placeholder there so its backlinks survive; the placeholder's `Involves` points at the Atlas row.

---

## 4. Three speeds

**Human capture — two fields.** Name, and optionally a Due date. The row lands in Inbox. Nothing else is required to record something; every additional field is a chance to not record it.

**Agent enrichment — within 24 hours.** Type, Area, Parent, Priority, Summary, Key, Link, Involves. An agent that finds an un-enriched row fills it in rather than asking.

**Agents never write.** A `Progress` number — the column no longer exists, and the value was never true. A `Current` number on someone else's goal — that is the weekly review's job. Sealed rows. Identity rows. If a rule elsewhere and this rule disagree, this rule wins.

**The status scale is a commitment scale.** `Inbox` — captured, Name only. `Backlog` — shaped
(Type, Area or Parent, Summary) but unscheduled. `Active` — committed, so it carries a Cycle;
the weekly plan is what makes a row Active. `Paused` — held, with the reason in the body.
`Done` and `Dropped` — terminal. Agents move rows Inbox → Backlog. The human moves rows to
Active, and that is the only thing that makes `Active` mean anything.

---

## 5. The Skills database — where the procedures live

The architecture is here; the procedures are in the **Skills** database, one row per skill.
A skill is a *bundle*: a tree of rows whose `Path` says where each piece sits inside the
bundle, so a bundle can be exported as a folder and imported back.

**Two kinds of link.** `Parent` / `Children` is containment — the tree. A Reference, Script,
Template or Eval hangs under the Skill that uses it; a Skill hangs under a Collection, or
stands alone. `Uses` / `Used By` is dependency — the graph: a skill that calls another skill,
or reads a reference that lives under a different parent.

**Loading order — progressive disclosure.** Scan `Name`, `Summary` and `When to use` on Skill
rows and nothing else; that is the metadata level, and it says the situation rather than the
steps. Open the body of the one skill that matches — that is the SKILL.md level. Open a child
row only when the body says to; children are bundled resources, loaded one at a time. Then
read `Operates On` and load only those database schemas before acting.

**`Trigger` says how a skill is invoked.** `Queue` — polled (Trajectory Inbox, Logbook
unfiled, Synthesis Raw). `Schedule` — on a rhythm (the weekly review, the quarterly plan).
`Event` — when something happens (a capture). `Request` — asked for.

**The current bundle.** "Work with the Life-OS workspace" is the root skill, with three
Reference children (the data model, the API traps, how to author skills), two Script children
(the paced client, the health check) and three Eval children. The fourteen life protocols
stand beside it: capture a life event · capture an intention · triage the inbox · log a note ·
distill a note · enrich an untriaged event · run the weekly review · plan a quarter · maintain
an entity · maintain a life area · keep an identity row true · archive a row or database ·
write or improve a skill · change a schema safely.

**Rules of the bundle.** One skill per class of work, named at the class level. A skill body
stays under about 500 lines; a reference over about 300 lines starts with a table of contents
or splits into child references. Steps live in the page body, never in a column. A skill's
`Key` is written once; a child's key is `<parent-key>.<slug>`. A Reference, Script, Template
or Eval with no Parent is misfiled — knowledge about the world rather than a skill's input
belongs in Synthesis. A skill never repeats this document: point at the Agent Spec and keep
only what the procedure adds.

## 6. Reading the system

**Cold start** loads, in this order: Profile (non-Sealed rows) · the 13 Areas and their Charters ·
the current Cadence week and quarter · Active Goals, Projects and Campaigns · Tasks whose `Cycle`
is the current Week · Trajectory Inbox. Everything else is fetched on demand, by `Anchor` or
`Parent`, because a cold start that reads 9,625 rows has stopped being a cold start.

**Polling queues** — the questions an agent asks on a schedule. Every one is a filter on a
stored field, never on a computed one: a computed field does not come through the connector.
Each of them is also a **view**, so the human sees the same queue the agent works.

| Queue | Where | View |
|---|---|---|
| What was captured and not shaped? | Trajectory `Status = Inbox` | `Inbox` |
| What is live but not wired to an outcome? | live rows with no `Anchor` | `Needs wiring` |
| What is shaped but unscheduled? | `Status = Backlog`, P1–P2, no `Cycle` | `Plan` |
| What has gone stale? | `Status = Active`, not edited in 30 days | — |
| What should be measured and is not? | Goals with a `Metric` and an empty or old `Current` | `Measure` |
| What is committed for this week? | `Cycle` = the current week | `This Week` |
| What is committed and the week has ended? | `Status = Active`, `Cycle` in the past | — (Roll) |
| What happened but was never filed? | Logbook `Area` empty (the "Needs enrichment" view) | — |
| What was captured and never worked over? | Synthesis `Status = Raw` | — |
| Who am I overdue to reconnect with? | Atlas `Reconnect By` due | — |

**Sealed means invisible.** A row whose `Access` is `Sealed` never enters an agent context payload. An empty `Access` is *not* sealed. 116 Logbook rows are sealed: symptom logs, mood snapshots, physiological logs and one clinical entry.

**Follow relations, not titles.** `Area` resolves a row to a domain, `Serves` resolves intent to a value, `Involves` resolves an event to an entity, `Cycle` resolves intent to a period.

**Key beats Name** when you need to find the same thing in two databases. One thing, one key.

---

## 7. Writing the system

1. **Never rename a `Key`.** Write it once. If the row is renamed, the key stays. The one exception already taken is the Key convention itself, reissued once in a migration and never again.
2. **Never delete a row.** Set `Status = Dropped` (Trajectory), `Archived` (Synthesis, Atlas, Profile, Skills) or `Dormant` (Areas). Deleting breaks backlinks; dropping preserves them.
3. **Never delete a database.** Move it under the Archive page.
4. **Never write to an archived database.** Use Cadence for time and Areas for domains.
5. **Never guess an entity's location.** An entity lives in the Atlas.
6. **Prose lives in the page body.** Columns hold values an agent can group and filter. `Logbook.Content` and `Trajectory.Description` were removed for exactly this reason — their text was moved into the bodies first, because it existed nowhere else.
7. **Summary is derived, not invented.** The first sentence of the body, under 200 characters. Where the body is empty, the Name is used.
8. **Area is a routing hint.** It groups a row into a domain or venture. It never overrides `Type`, `Status` or `Access`. A missing Area is an enrichment candidate; a *wrong* Area is worse, because the area rollups are the shape of the week.
9. **A horizon lives in `Cycle`, not in a type name.** A Goal points at a Cadence Quarter or Year row. If no horizon is known, create the Goal without one and list it — never label it with a horizon that was invented.
10. **A one-off request to a person is a Task, not an entity.** "Call X on Friday" is a Trajectory Task with `Involves` pointing at the person. The Atlas carries the standing rhythm (`Touch Every`, `Reconnect By`), not the one-offs.
11. **Active means committed.** A row with `Status = Active` carries a `Cycle`: a Task or Content row in a Week, a Project or Campaign in a Quarter, a Goal in a Year or Quarter. An agent does not promote a row to Active — that is the human's weekly plan, and the only thing that makes Active mean "now".
12. **A top-level Goal serves a Value.** `Serves` points at the Profile database, not at a Trajectory placeholder. Everything below inherits it: walk `Parent` to the root Goal and read the Value there.
13. **Writer is provenance; Owner is execution.** `Writer` says who produced the row (`human`, `compass`, `forge`, `campaigns`, `logbook`). `Owner` says who does the work: `Me` for the human, `Agent` only where an agent does the work itself — the campaigns engine publishing. An agent that captures, drafts or proposes leaves `Owner = Me`.
14. **A Goal is measured by a metric.** `Metric` names the Logbook `Type:Subtype` that evidences it (`money:income`, `interaction:connection`, `system:milestone`); `Unit` is required once `Target` is set; `Current` is the measured value, written at the weekly review and never guessed.
15. **One Area.** A row is filed against one life domain or venture. `Area` routes; it never overrides `Type`, `Status` or `Access`.
16. **A subtask is a checklist.** A Task under a Task becomes a to-do block in the parent's body; the row is retired, not deleted.
17. **Every live row resolves to an Anchor.** When a row is shaped, set its `Anchor`: the topmost Goal in its tree, or — when it stands alone — the Charter of its Area. A row with no Anchor is not shaped, and the `Needs wiring` view is where it waits.
18. **Re-anchor a subtree when its root changes.** The Anchor is a stored pointer, so moving a Goal means moving the pointers under it. An agent that re-parents a row re-anchors what is below it.
19. **Stamp the dates when they happen.** `Closed On` at Done or Dropped; `Measured On` when a Goal's `Current` is written. A date written afterwards is a guess, and a guess in a history column is worse than an empty one.

---

## 8. Operating on this workspace through the API

Everything below was learned by doing it and watching it fail. The full details are in the **"Change a schema safely"** playbook in the Skills database.

**Basics.** Notion API `2025-09-03` for data, pages and databases; `2026-03-11` for the views endpoint. The integration token is the `LifeOS` bot. The database ids and data-source ids are in the local schema dump (`_kernel/lifeos_schema.md`) and are stable — a row id never changes.

**The traps.**

- **Renaming a select or status option in place clears the values.** The API accepts the request, keeps the old name, and resets every row that held it to the default option. 335 Synthesis rows were lost this way and restored from a dump. Add the new option, move the rows, then remove the old one.
- **Option names match case-insensitively.** Renaming `import` to `Import` needs a stop-over name (`Imported`), or the old name stays.
- **A relation's target cannot be changed.** Rename the property, create a new relation against the new database, write the values, then drop the old property — dropping it is what removes the twin.
- **A database's parent must be a `page_id` or the workspace.** A toggle block is refused on create *and* on move, so only the Notion UI can mount a database under a toggle. Areas and Skills therefore sit on the Home page.
- **`POST /v1/databases` ignores everything but the title** in `properties`. Patch the rest onto the data source afterwards.
- **Moving a page or database drops the integration's share.** Notion's sharing is per-object and does not survive a move; the API then answers `404 object_not_found` for objects that plainly exist. Re-share the page that now holds them (… → More → Connections → add `LifeOS`).
- **Relation values truncate at 25.** A page's relation property shows at most 25 ids; read the rest through `GET /v1/pages/{id}/properties/{property_id}` and take `results[i].relation.id` — the item's own top-level `id` is the *property* id, not the page id.
- **Views are not checked for you.** A filter naming a retired option shows nothing forever and reports nothing. A view can be renamed and re-filtered through the API, but not moved to another database.
- **A property description must travel with its type.** `PATCH /v1/data_sources/{id}` rejects a description on its own: the body must also carry the type config (`select`, `status`, `relation`, …). A description is a plain string, capped at 280 characters; a rich-text array is refused.
- **A status group's default option is read-only.** `default_option`, `default_option_id`, `default` as a string and `default` as an object are all accepted and all ignored. Only the Notion UI can set it — so an agent writes `Status = Inbox` explicitly when it creates a row.
- **A relation's description needs the whole relation payload**, including `dual_property` (or `single_property`) and the synced property's id. Send it with the ids you already have, and the twin survives.
- **A relation's cardinality limit cannot be raised on an existing property.** `Parent` carries `limit: 1`; `Area` does not, and the API would not add one after the fact. The rule ("one Area") lives in the description instead.
- **Checkpoint keys must be namespaced.** Two phases that share one key silently skip each other's work — 11 goals were typed and never linked this way.
- **A relation write takes objects, not strings.** `{"relation": [{"id": "..."}]}`. A list of bare id strings is refused, and the whole patch fails with it.
- **A formula will not compare a rollup string to a formula string.** `prop("Cycle Key") == formatDate(now(), …)` returns false even when both sides read the same. `contains(prop("Cycle Key"), formatDate(now(), …))` works. `==` is the wrong operator for a rollup; reach for `contains`.
- **A view is created with both ids.** `POST /v1/views` wants `database_id` *and* `data_source_id`; its filter names properties by **id**, not by name. And `configuration.subtasks.display_mode` is `"show"`, `"hidden"` or `"collapsed"` — the native sub-item tree is API-settable, not UI-only.
- **The markdown endpoint moves a `<database>` element.** An `insert_content` that carries a `<database url=…>` lifts that database out of its toggle and leaves a fresh, untitled block behind; a `replace_content` that omits one refuses, and says it would delete the database. Edit a page's embedded views through the views API, not through markdown.
- **Rate limit.** About 3 requests a second. Back off on 429 and honour `Retry-After`; run bulk work with 5 workers, not 50.
- **Data-source queries need `page_size` in the body.** A POST with `{}` is rejected.

**The shape of a safe migration.** Measure → add → migrate → verify → remove. Each step is reversible until the removal, and the removal is a separate call from the creation, so a crash can never leave the workspace without a value.

**Verification.** `tools/verify_trajectory.py` re-reads the live workspace through the API and trusts nothing it did not read: the eight databases, the row counts (nothing was lost), the new schema, the renamed relations, the fact that every relation in the spine is dual, the status and type ladders with their descriptions, the identity chain, the rule that every Active row carries a Cycle, the parent matrix, `Writer` against the writer it replaced, the measurement spine, the flattened subtasks, the contract text and the two Skills reference pages. Run it after any change to Trajectory. `tools/verify_final.py` still checks the whole workspace.

---

## 9. What was retired, and where it went

| Retired | Went to |
|---|---|
| Logbook `Type`: Financial, Relational, Subjective, Systemic, Strategic | Money, Interaction, Mind, System, Work |
| Trajectory `Status`: Cancelled, Future, Ideation | Dropped, Backlog, Inbox |
| Trajectory `Priority`: Critical, High, Medium, Low, None | P1–P4 |
| Synthesis `Priority` (45 values) | Removed, by decision — the queue carries the order now |
| Trajectory `Type`: Annual-Goal, Quarterly-Goal | `Goal`, with the horizon read from `Cycle` |
| Trajectory `Type`: Value, Purpose, Identity-Statement, Vision-Statement | Profile (the Trajectory originals are `Dropped` placeholders) |
| 77 contact rows filed in Trajectory | The Atlas (63 Person, 14 Community); the Trajectory originals are `Dropped` placeholders |
| The 19 Profile `Area` rows | The Areas database — 13 rows, the 6 misfiled themes folded in |
| Profile `Category`, `Target Value`, `Current Value`, `Informs Goal`, `Closes Gap For` | Deleted — all empty or dead |
| The person-psychology lens fields in Profile and Atlas (16) | Deleted — measured at zero use; the knowledge lives in page bodies |
| `Context YAML` (4 databases), `Agent Card` (Atlas) | Deleted — computed fields an agent cannot read through the connector |
| `Logbook.Content` (875 rows), `Trajectory.Description` (55 rows), `Synthesis.Raw Content` (3 rows) | The page bodies — the text existed nowhere else |
| Synthesis `Date`, `Capture Method`; Trajectory `End Date`, `Output URL`; Cadence `Focus` | `Captured`, `Source`, `Due`, `Link`, `Planned Work` |
| Trajectory `System` (1,069 writers, 6 venture tags) | Trajectory `Writer`; the venture tags were already in `Area` |
| Trajectory `Progress` (29 manual values) | Removed — a computed percentage; the values were 28 zeros and one 100 on a test row |
| Trajectory `Audience` (empty on all 1,071 rows) | Removed — an audience is a person or a community, so it belongs in the Atlas and is reached through `Involves` |
| Trajectory `Channel` (free text, empty) | A select: LinkedIn, Instagram, YouTube, Substack, Newsletter, Blog, X, Podcast, Medium, Other |
| Logbook `Project` (one-way, empty) | The dual `Logs` relation |
| Trajectory `Distilled From` | `Driven By` — it read backwards |
| Profile `Related to Synthesis (Condenses Into)` | `Distilled From` |
| Logbook `Involves` and Atlas `Subject Of` (both empty, unlinked) | One dual relation |
| Atlas `Referenced In` (one-way, no twin) | A dual relation with a Synthesis side |
| The views `Compass` and `Identity (see Profile)` | Removed — the first showed everything, the second duplicated `Goals` |
| Three roadmap Goals that duplicated a committed one | Retired to `Dropped` with `Closed On`, their text preserved in the committed counterpart's body |
| The database named `Context` | Renamed **Atlas** |
| State, Days, Weeks, Months, Quarters, Years, Activity Types, Community, Notes Management | The Archive page |

---

## 10. Open items

- **136 live rows have no Anchor yet** — the `Needs wiring` view. They have no Area and no Goal above them, so nothing says which outcome they serve. That is the Shape queue's work, and it is the one thing the model cannot derive.
- **109 rows still have no Parent** (30 Campaigns, 60 Content, 19 Projects). The proposal, with the basis for each, is in the *Trajectory re-architecture* spec page; none was guessed. Under the new model a missing Parent is no longer fatal — the Anchor resolves the purpose — but containment is still what the plan and the quarter views read.
- **Three Route scenarios per year are all Active.** Years 2 and 3 each carry Routes A, B and C — platform traction, vertical wedge, strategic capital. They are mutually exclusive by construction, so two of each are not current. Which one is the plan is the owner's call, and the workspace should say so.
- **The content engine writes no evidence.** 53 Content rows are Done with no `Link`, no `Channel` and empty bodies; the campaigns engine must write all three on publish. Until it does, "Done" for content is a claim rather than a record.
- **The Home dashboard still runs on the old clock.** Its "Due this week" view filters on `Due`, which catches nothing: `Due` is set on 12 Tasks and 0 Content rows. The views that work now exist — `This Week`, `Overdue`, `This Quarter`, `Needs wiring`, `Plan`, `Measure` — but a linked-database block on a page cannot be bound to a named view through the API, so the dashboard's views are a five-second drag in the Notion UI.
- **399 Logbook rows are filed as `Interaction` but read as research notes**, and 122 as `System` but read as sleep markers. Both populations need a typing decision, not a `Subtype` fill, so neither was given one.
- **The money spine is classified by rule, not by audit.** 996 Money rows now carry `Subtype` (income / expense / transfer), `Value` and `Unit`, parsed from the amount in the title. The sign is the fact; the words decide whether a movement was earned, spent, or moved between accounts. It is a rule, and a handful of rows (payments from people the Atlas does not name, payment apps) can be reclassified by the owner.
- **The status default option is still `Active` in the Notion UI.** The API accepts four spellings of `default_option` and ignores all four. One click in the property menu fixes it; until then, agents write `Status = Inbox` explicitly.
- **`'Get 10k Cashflow per month'` holds `Target` 10 against a title that says 10k.** `Unit` is INR. Confirm which number is right.
- **12 Goals carry a `Target` with no `Metric`.** The number is a bare count whose meaning is not recorded anywhere.
- The 13 Areas are `Draft` pending confirmation of their names.
- 2,634 Logbook rows have no `Area`; 36 Logbook rows have neither a title nor a body.
- `Profile.Type` remains a multi-select. Every row carries exactly one value, so converting it is cosmetic.

---

## 11. Where the rest of the evidence lives

- `_kernel/v2_reconciliation.md` — the grounded inventory of every database in the workspace, the twelve findings, the decisions with their evidence, and the execution record.
- `_kernel/lifeos_schema.md` — the live schema, regenerated from the API: every property, its type, its options, and where each relation points.
- `_kernel/trajectory_terrain.txt` — the measured terrain of Trajectory before the re-architecture: every count, every type × status cell, and the six findings that drove it.
- `_kernel/review_audit.txt` — the second audit, claim by claim: what a reviewer measured against the live workspace, what held, and what did not.
- `_kernel/verify_trajectory.txt` — the 57 checks that verify the five-coordinate model against the live workspace.
- `_kernel/ledger.md` — what was done, and the API lessons that cost something.
- `_kernel/verify_final.txt` — the last whole-workspace verification run.
- `tools/` — the scripts: `verify_trajectory.py`, `verify_final.py`, `dump_schema.py`, and the appliers for every migration.
