# Claim Register

Source tags: **[V]** verified from live Notion · **[D]** derived from live data by a stated rule ·
**[R]** reasoned judgement, stated explicitly · **[G]** guess (none used for writes).

| # | Claim | Tag | Source | Unit |
|---|-------|-----|--------|------|
| 1 | Logbook holds 7984 rows; Type = Activity 5794, Financial 946, Relational 399, Subjective 376, Diet 289, Systemic 122, Money 51, Strategic 1, empty 6 | V | live query `_kernel/pages/Logbook.jsonl` | 0 |
| 2 | Trajectory holds 1071 rows; Status = Cancelled 431, Active 334, Done 141, Future 121, Ideation 42, Paused 2 | V | live query | 0 |
| 3 | Trajectory Priority legacy values: Critical 101, High 126, Medium 61, Low 32 | V | live query | 0 |
| 4 | Profile holds exactly 19 rows, all Type=Area, Status=Draft, keys `area-*` | V | live query | 0 |
| 5 | Atlas (Context, ds 581a7a3f) holds 83 rows: Person 63, Community 14, 6 untyped+Archived | V | live query | 0 |
| 6 | Context twin (ds 91c5eada) holds 0 rows and 1 property | V | live query | 0 |
| 7 | 77 of the 90 untyped Trajectory rows have an exact-title Atlas counterpart (63 Person + 14 Community) | V | title-set intersection | 3 |
| 8 | The remaining 13 untyped Trajectory rows are strategy/intent items, not contacts | V | titles + sibling types + empty page bodies | 3 |
| 9 | Logbook `Subtype` is empty on all 7984 rows and no row has Type=Body, so the sealing rule must key on clinical markers | V | live query | 5 |
| 10 | 116 Logbook rows match the clinical markers (mood-snapshot, symptom-log, Physiological Log, Skin Diagnosis) | D | CLINICAL_TITLE regex | 5 |
| 11 | Notion's select-option duplicate check is case-insensitive (lowercase `work` blocked the canonical `Work`) | V | HTTP 400 "duplicates not allowed: Work" | 2 |
| 12 | Owner = Agent for System in {forge, campaigns, compass}; 606 rows | D | System property; the handoff's Key-prefix rule alone would mislabel 180 rows whose Key is empty | 9 |
| 13 | 22 Profile rows (19 Value, 1 Purpose, 1 Identity-Statement, 1 Vision-Statement) copied from Trajectory; originals kept and set Dropped | D | target architecture + the Serves backfill requirement | 9 |
| 14 | Logbook Area = 5350/7984 (67%) via type ladder + high-confidence keyword map; entertainment titles left unlinked | D | LOGBOOK_AREA_BY_TYPE + LOGBOOK_LEXICAL | 9 |
| 15 | Trajectory Area = 735/1071 (69%) via System mapping, campaigns-prefix refinement and a lexical rule for `human` rows | D | SYSTEM_AREA_KEY + TRAJ_LEXICAL | 9 |
| 16 | Synthesis = 3 Insight + 261 Reference + 533 Note under the user-approved extended rule | D | SYN_INSIGHT / SYN_REFERENCE | 9 |
| 17 | The 13 intent rows were typed Annual-Goal x2, Quarterly-Goal x1, Project x4, Content x5, Campaign x1 | R | sibling rung + title semantics (user-approved Plan needed no further gate) | 3 |
| 18 | The "32 archived Metric rows in Profile" no longer exist; Profile holds only the 19 Area rows | V | live query | 16 |
| 19 | Legacy DBs State/Days/Weeks/Months/Quarters/Years sit under the LifeOS and Review Cycles toggles; an Archive toggle does not yet exist | V | block inspection | 13 |
| 20 | The "Holon (local test)" page is not findable by search; it lives inside a Synthesis row body, so it is left untouched | V | search + scope decision | 17 |
| 21 | The "API Keys" page exists in Notes Management (24ec18ce-5aab-8029-b483-d56209178b24) and is out of scope; it is reported, not touched | V | live query | 17 |
| 22 | No Notion bulk page-update endpoint exists; `/v1/agents/batch` manages Notion AI agents, not page properties | V | `ntn api ls` + endpoint docs | 2 |

## Cross-session findings worth carrying

| # | Finding | Tag | Consequence |
|---|---|---|---|
| 23 | One page PATCH (`6bb0d0bd…`, Logbook "Social Media") returned HTTP 200 and was checkpointed, but did **not** apply — `last_edited_time` stayed at 2026-07-02. It was caught only by the post-migration re-query, and a single re-PATCH fixed it. | V | A bulk write MUST be re-read from the API and re-checked; success responses are not proof of application. |
| 24 | Notion's select-option duplicate check is case-insensitive: a dormant lowercase `work` option blocks adding `Work`. | V | Add a canonical option only after confirming no case-insensitive twin exists. |
| 25 | Data-source descriptions live on the **database** (`PATCH /v1/databases`); the API rejects `description` on a data source. | V | Descriptions must be written at the database level. |
| 26 | `PATCH /v1/databases` accepts only `page_id` parents, so a database cannot be parked under a toggle block via the API. | V | Legacy DBs are archived under an Archive **page**; the workaround is stated on the page itself. |
| 27 | Property deletion is `{"properties": {"<name>": null}}`; it is confirmed by re-reading the schema. | V | Every dropped property is verified absent, not assumed. |
| 28 | The views API (Notion-Version `2026-03-11`) exposes `subtasks.display_mode` (`disabled`) and `quick_filters`, so the "manual UI action" is fully doable in the API. | V | Both the sub-item toggle and the view quick filters were repaired programmatically. |
| 29 | Property ids are URL-encoded in the schema response (`%40C%3DY`) but decoded in view filters (`@C=Y`), so a view-filter rewrite must index both spellings. | V | First pass silently skipped 2 views; the corrected map caught them. |
| 30 | `POST /v1/blocks/{id}/children` is not an endpoint — appending children uses `PATCH`. | V | The Archive toggle was created with PATCH. |
