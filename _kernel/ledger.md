# Task Ledger — Trajectory re-architecture

Format: `N. [x] <unit> — done when: <observable check> — depends on: <#s> — premises: <intent rows>`

| # | Unit | Done when | Dep | Premises |
|---|---|---|---|---|
| 1 | [x] | Reachability of all 8 DBs confirmed; live schema + full row cache on disk | – | C3 |
| 2 | [x] | Terrain measured; every plan count reproduced or refuted; evidence in `_kernel/trajectory_terrain.txt` | 1 | C1 |
| 3 | [x] | Intent Table + this ledger + Claim Register written | 2 | C1 |
| 4 | [x] | Step 1: Trajectory description (3,367 chars) + 21 property descriptions + 5 Type option descriptions rewritten to the matrix | 3 | C2, C6 |
| 5 | [x] | Step 1: status options described and re-ordered to the documented scale; `default_option` proven read-only (4 spellings ignored) | 4 | C2 |
| 6 | [x] | Step 1: Trajectory."Distilled From" → "Driven By"; Profile."Related to Synthesis (Condenses Into)" → "Distilled From"; both verified, no values lost (both were empty) | 4 | C2 |
| 7 | [x] | Step 1: the two empty Skills reference pages filled (0 → 9,261 and 6,911 chars) | 4 | C3 |
| 8 | [x] | Step 2: `Metric`, `Writer`, `Logs` added; Writer carried from System on 1,069 rows; Logs dual relation created on both sides; Logbook.Project emptied (it was already empty) | 5,6 | C1, C2 |
| 9 | [x] | Step 2: Metric + Unit on the 15 Target goals — 3 with a Metric, 12 with `Unit = count` and no Metric | 8 | C4 |
| 10 | [x] | Step 3: 23 severed goals rewired — 18 given `Serves` from the parent's Key, 5 keeping the Serves they already had; Parent cleared | 8 | C1 |
| 11 | [x] | Step 3: 12 Inbox roadmap goals → Backlog | 8 | C6 |
| 12 | [x] | Step 3: 175 Active tasks settled — 20 into 2026-W45, 124 → Backlog, 31 → Inbox; Active non-task rows given a Cycle (20 projects + 9 campaigns → Q4, 4 goals → Year, 6 content → Week) | 8 | C4 |
| 13 | [x] | Step 3: Owner redefined — Agent iff the campaigns engine executes it; 492 Agent → Me, 114 stay Agent | 8 | C1 |
| 14 | [x] | Step 3: 5 Task→Task children flattened into parent bodies as to-do blocks, then retired | 8 | C1 |
| 15 | [x] | Step 3: Involves wired on the 6 live rows naming an Atlas person | 8 | C1 |
| 16 | [x] | Step 4 (separate calls): `System`, `Progress`, `Logbook.Project` dropped, each verified empty of unaccounted values | 8,9,10,13 | C2 |
| 17 | [x] | Verify: 41 checks green (`_kernel/verify_trajectory.txt`); the whole-workspace verifier re-run | 16 | C1 |
| 18 | [x] | Docs: Agent Spec rewritten and published; `lifeos_schema.md` regenerated; the skill package's references, verifier and SKILL.md updated; 4 protocols brought in line | 17 | C7 |
| 19 | [x] | Spec page published in Notion: the design, the parent proposal for 110 rows, the open items | 17 | C7 |
| 20 | [x] | Report: what changed, what was not done, what is open; the plan's four questions answered | 19 | C7 |

## Units deliberately not done

| Unit | Why not | Evidence |
|---|---|---|
| Apply parents to 30 Campaigns, 61 Content, 19 Projects | The plan says *propose*. A parent guessed from a title corrupts the tree as surely as a wrong Area. The proposal is published; nothing was guessed. | spec page, `_kernel/traj_proposals.txt` |
| Populate Logbook.Subtype / Value / Source (7,984 rows) | Needed before any Metric can be computed. Mass inference at that scale is not migration, it is fabrication. | A6, spec page open items |
| Change `Target` 10 → 10000 on the cashflow goal | The title says "10k" and the column says 10. Which is wrong is the user's call, not mine. A note in the goal's body records it. | `_kernel/settle_run.txt` |
| Seed Cadence weeks | 31 weeks exist, 25 of them ahead of 2026-W45. The "eight weeks ahead" rule is already satisfied. | `_kernel/trajectory_terrain.txt` |
| Set Area on rows with neither Area nor Parent | Needs a judgement call per row (which life domain does "Buy Deo" belong to). Left in the Inbox, which is what the Shape queue is for. | ledger 12 |
| Set the status default option to Inbox | The API accepts `default_option`, `default_option_id`, `default` (string) and `default` (object) and ignores all four. Read-only over the REST API; one click in the Notion UI. | `_kernel/ledger.md`, Agent Spec §8 |
| Drop the 12 Goals whose Target has no measurable meaning | Their Target is a bare count with no recorded meaning. They keep `Unit = count`, no Metric, and stay visible in the Measure queue. | `_kernel/claims.md` |
| Retire the 4 forge job leads that are still Active | They were settled with the rest of the Active set (past due dates, no parent → Backlog). Deciding that a lead is dead is the owner's call. | `_kernel/settle_run.txt` |
