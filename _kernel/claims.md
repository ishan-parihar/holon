# Claim Register — Trajectory re-architecture

`[V]` verified against the live API · `[D]` derived from verified data · `[R]` reported by the
plan, not independently confirmed · `[G]` a judgement call, named as such.

| Claim | Tag | Source | Unit |
|---|---|---|---|
| 1,071 Trajectory rows; 530 Dropped, 141 Done, 400 non-terminal | V | `GET /v1/data_sources/…/query`, full pagination | 1 |
| The plan's live-row table reproduces exactly (Goal 44/42/17/33/0/7 …) | V | `_kernel/trajectory_terrain.txt` | 2 |
| 23 live Goals are parented to Dropped identity mirrors (Sovereignty ×20, Service/Survival/Systemic ×1 each) | V | same | 2 |
| All 23 parent mirrors have a Key that matches a Profile row's Key (23/23) | V | same | 2 |
| 17 rows use Serves in total; 7 of them are Goals | V | same | 2 |
| `status.default_option` is "Active" — a new row skips Inbox | V | raw `GET /v1/data_sources/{traj}` | 2 |
| `Logbook.Project` is populated on 0 of 7,984 rows | V | full Logbook cache | 2 |
| `Synthesis.Drives` is populated on 0 of 365 rows; Trajectory."Distilled From" on 0 rows | V | full cache | 2 |
| All 47 venture-tagged rows already carry the matching Area | V | tag→area mapping over the cache | 2 |
| `Logbook.Subtype` empty on 7,984/7,984; `Logbook.Value` empty on 997/997 Money; `Logbook.Source` empty on all | V | full cache | 2 |
| 99 Dropped rows have no Type: 22 Profile mirrors, 77 Atlas entity mirrors | V | key prefixes + Atlas catalogue | 2 |
| 29 rows carry a manual Progress: 28 zeros, 1 ×100 on a `SYNC-PROOF-TEST` row | V | cache | 2 |
| 5 live Task→Task parent rows, all with empty bodies | V | `settle_run.txt` | 2 |
| 175 Active tasks: 0 with Cycle, 4 with Due | V | cache | 2 |
| Cadence holds 31 weeks (2026-W36 → 2027-W13) and 12 quarters; ≥8 weeks ahead already | V | cache | 2 |
| The Skills-DB `life-os-notion.architecture` and `.protocols` reference pages have 0 blocks | V | `GET /v1/blocks/{id}/children` | 2 |
| The Agent plan's "Status defaults to Active" is right; the API field is `default_option` | V | raw schema | 2 |
| Owner = Agent iff the campaigns engine executes the work (System = campaigns) | G | reading of the plan's rule against the writer column | 13 |
| The 4 forge rows still Active are un-screened job leads (due Sept 2026, no parent) | D | cache: 376 of 398 forge rows were Dropped, the 22 live ones include 4 leads | 20 |
| forge does not screen leads before creating rows | D | 398 forge rows created, 376 later dropped — screening is a status change, not a gate | 20 |
| A task is "committed this week" iff it is a recurring daily habit, or P1 with a live parent and an Area | G | stated settle rule; the only signal available in the data | 12 |
| 31 Active tasks with neither Area nor Parent are unshaped and belong in Inbox, not Backlog | D | the Backlog definition requires Type + (Area or Parent) + Summary | 12 |
| Moving a database drops the integration share | V | observed in the prior session | — |
| The status default option cannot be set over the REST API | V | four key spellings accepted and ignored; `default_option` stayed `Active` | 5 |
| A property description must travel with its type config, and is capped at 280 characters | V | two 400s, then success once the type config was included and the text shortened | 4 |
| A relation's description needs the whole relation payload, twin included | V | `single_property`/`dual_property` demanded by the validator | 4 |
| A relation's cardinality limit cannot be added after creation | V | `Area` still reads `limit: null` after a patch that asked for 1 | 4 |
| 23 goals rewired; 18 got a new `Serves`, 5 kept the one they had | V | live read after the write | 10 |
| Profile now carries 37 goal links across 6 Values (20 to Sovereignty) | V | live read | 10 |
| The Active set is 79 rows, all with a Cycle; the current week holds 26 | V | live read | 12 |
| 49 Project/Campaign rows await a parent (plus 61 Content) | V | live read | 19 |
| The 5 Task→Task children were flattened and retired | V | live read: 5 dropped children with a Task parent | 14 |
| `Logbook.Subtype` is empty on all 7,984 rows and `Logbook.Value` on all 997 Money rows | V | live read | 9 |
| 6 live rows name an Atlas person; the other 77 `Involves` holders are the dropped placeholders | V | live read (83 rows) | 15 |
| A goal's Target 10 with title "10k Cashflow" means 10,000 INR | G | title vs column; flagged to the user, not applied | 9 |
| The 12 goals with a bare-count Target have no measurable metric | G | no other reading of a bare integer is available | 9 |
| An Active content piece is "in production" and belongs to the current week | G | 6 rows, each with a live parent or an unfinished sequence | 12 |
| forge does not screen leads before creating rows | D | 398 forge rows created, 376 later dropped — screening was a status change, not a gate | 20 |
| 28 of the 30 orphan Campaigns carry an Area — my published proposal said they did not | V | live read; the spec page now carries the correction | C8 |
| Years 2 and 3 carry five Goals each, not two: three Route scenarios, one plan, one review checkpoint | V | live read | C11 |
| The Route A/B/C rows are mutually exclusive scenarios for the same year | D | each names a different strategy (platform traction / vertical wedge / strategic capital) and all are Active | C11 |
| `Year 2: Traction` serves Survival while the Year-2 Routes serve Sovereignty, so it is a second outcome's view of one horizon, not a duplicate | V | Serves read live | C11 |
| 399 live rows resolve to an Anchor; 136 do not, and every one of those has neither an Area nor a live Goal above it | V | live read | 10 |
| No live row is anchored to a finished Goal | V | live read | 10 |
| The 13 Areas' Charters resolve standalone work onto the four outcome roots | V | live read; 13 of 13 chartered | 4 |
| The `This Week` formula marks exactly the rows whose stored Cycle is the current week | V | live read: 26 = 26 | 6 |
| `==` does not compare a rollup string to a formula string; `contains()` does | V | both spellings tested on the live schema | 6 |
| A linked-database block on a page cannot be bound to a named view through the API | V | the block id is not a view id (404); renaming a view does not move the block | 13 |
| `configuration.subtasks.display_mode` is API-settable (`show`/`hidden`/`collapsed`), so the native tree is not UI-only | V | patched and read back | 13 |
| The markdown endpoint's `insert_content` lifts a `<database>` element out of its toggle and leaves an untitled block behind | V | observed on the Home page; repaired by `replace_content` with the original text | 13 |
| A relation write takes `[{"id": ...}]` objects; a list of bare id strings fails the whole patch | V | 58 writes failed with that error, then succeeded in the same shape | 11 |
| 996 Money rows classify as income / expense / transfer from the amount in the title; the sign is the fact and the words decide the kind | D | the rule is stated; the residual (payment apps, people the Atlas does not name) is listed as reclassifiable | 12 |
| The 399 Interaction rows read as research notes and the 122 System rows as sleep markers | V | live read of the summaries | 12 |
| The 53 Done Content rows carry no URL anywhere — their bodies are empty | V | live read of all 53 bodies | C11 |
