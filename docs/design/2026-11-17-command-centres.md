---
status: proposed
date: 2026-11-17
description: "The command-control-centre architecture for the Life-OS: the work loop drawn with an owner per step, the inventory of every Notion page, database and view that could be identified from committed snapshots, nine proposed centres each with its decision, input, transformation, output and deletion consequence, the ranked gap analysis, the removal list, the build order, the falsifier and the open dependencies."
tags: [life-os, notion, command-centres, dashboards, views, architecture]
supersedes: []
verified-by: "committed snapshots only — the Notion API is unreachable from this session (`curl https://api.notion.com/v1/users` → 000, exit 7; `ntn whoami` → 'No auth token found'). Every live claim below is marked [snapshot] with its file, or [unverified] with the query that would settle it."
---

# The command centres

2026-11-17. **Status: proposed — the operator ratifies the set, not the prose.** This
record owns one question: *which dashboards, pages and database views does the Life-OS
need, and what does each one exist to decide.* It does not own the axis taxonomy
(`2026-11-17-the-ratified-axes-and-the-core-thesis.md`, `2026-11-17-sub-axes-for-ratification.md`)
and it does not own the ledger mechanics of the financial plan. Where a centre depends on
either, §8 says so.

**Method.** The atlas route's architecture half: draw the loop, give every element a
predecessor need and a downstream consumer, apply Ashby's variety gate (a label with no
unique response is not variety), compress for the human (delete any value whose loss breaks
no decision), then red-team each component by deletion. Every centre below carries its own
deletion test in its own section — that is the red-team, run per component rather than once
at the end.

**The standard each centre is held to.** Relevant (serves one of the four objectives,
visibly) · non-redundant (names what it replaces or extends) · operationalizable (changes
what the operator does next) · leverage (makes a recurring decision cheaper). §3 scores
itself against all four. §3.11 lists the centres that failed and were cut, with the reason.

---

## 1 · The work loop, drawn

The loop the operator actually runs, in the order it runs, with the system that owns each
step. Nothing here is proposed; each step exists in code or in a committed schema.

```
   ┌──────────────────────────────────────────────────────────────────────────┐
   │ 1  CAPTURE            owner: Life-OS (Notion Logbook)                    │
   │    a row: Type + Stream + Date + Value/Unit + Access                     │
   │    surfaces: Quick capture form · calendar · text entry · money schema   │
   └───────────────────────────────┬──────────────────────────────────────────┘
                                   │  7,984 rows, 7,898 still Captured
                                   ▼
   ┌──────────────────────────────────────────────────────────────────────────┐
   │ 2  CLOSE THE WEEK     owner: tools/weekly_filing_pass.py                 │
   │    Status Captured→Filed · Distilled Into → the reading                  │
   │    writes ONE Synthesis row per dimension per week, Status = Raw         │
   └───────────────────────────────┬──────────────────────────────────────────┘
                                   │  11 readings exist · 85 rows Filed
                                   ▼
   ┌──────────────────────────────────────────────────────────────────────────┐
   │ 3  ROLL UP            owner: tools/weekly_dimension_rollup.py            │
   │    the week's six dimension lines → the Cadence week's page body         │
   │    money per Money Class: income / expense / transfer(count+gross) / bal │
   └───────────────────────────────┬──────────────────────────────────────────┘
                                   │  5 weeks ever rolled up (W36,37,38,43,44)
                                   ▼
   ┌──────────────────────────────────────────────────────────────────────────┐
   │ 4  JUDGE              owner: THE OPERATOR  ← the loop stops here today   │
   │    Synthesis.Direction := invest | maintain | drain | unclear            │
   │    no Direction ⇒ un-attested, never zero                                │
   └───────────────────────────────┬──────────────────────────────────────────┘
                                   │  0 of 11 readings carry a Direction
                                   ▼
   ┌──────────────────────────────────────────────────────────────────────────┐
   │ 5  DIAGNOSE           owner: stage-diagnostics (lens)                    │
   │    filed readings per axis → a question per cell → floor/median/ceiling  │
   │    BLOCKED: parts 5 (per-line evidence resolver) and 6 (cell-question    │
   │    builder) unbuilt; the line→axis scaffold is void pending the rebuild  │
   └───────────────────────────────┬──────────────────────────────────────────┘
                                   ▼
   ┌──────────────────────────────────────────────────────────────────────────┐
   │ 6  CONFIRM            owner: THE OPERATOR, via `lens confirm --human`    │
   │    a person attests the rung; the machine may only propose               │
   │    0 confirmations ever executed live                                    │
   └───────────────────────────────┬──────────────────────────────────────────┘
                                   ▼
   ┌──────────────────────────────────────────────────────────────────────────┐
   │ 7  PUBLISH            owner: stage-diagnostics publish path              │
   │    Trajectory: Current Stage + Reading State on the axis Goal            │
   │    4 guards, never run against the live workspace · 5→4 axis migration   │
   │    outstanding (AX-006-physical exists in the genome, not yet in Notion) │
   └───────────────────────────────┬──────────────────────────────────────────┘
                                   ▼
   ┌──────────────────────────────────────────────────────────────────────────┐
   │ 8  PLAN               owner: goal-pipeline (genome) → Life-OS Trajectory │
   │    telos → eros → vector → initiative → Trajectory row (Status, Cycle)   │
   │    `genome wake` is the queue; `genome view eros-unspent` the drives     │
   └───────────────────────────────┬──────────────────────────────────────────┘
                                   │  235 Active · 12 of them carry a Cycle
                                   ▼
   ┌──────────────────────────────────────────────────────────────────────────┐
   │ 9  ACT                owner: the operator; evidence returns to step 1    │
   └───────────────────────────────┬──────────────────────────────────────────┘
                                   ▼
   ┌──────────────────────────────────────────────────────────────────────────┐
   │ 10 REVIEW THE PERIOD  owner: Life-OS (Cadence)                           │
   │    Cadence.Review Done ✓ · Summary · the week's page body                  │
   │    0 of 70 periods ticked [snapshot 2026-11-12]                          │
   └──────────────────────────────────────────────────────────────────────────┘
```

**Three owners, three authorities, one direction of copy each.**

| system | owns | may not |
|---|---|---|
| **Life-OS** (Notion) | the log, the readings, the cadence, the work rows, the relationships | define an axis or a rung |
| **goal-pipeline** (genome) | the telos, the eros, the vectors, the barriers, the findings | decide how work gets done, or write a Life-OS row (it holds `lifeos_key` only) |
| **stage-diagnostics** (lens) | the rung proposal, the confirmation gate, the publish, the verifier | judge a period — `Direction` is the operator's and only the operator's |

**Where the loop is actually broken.** Not at the capture (7,984 rows, 99.2% with text) and
not at the machinery (ten of twelve engine parts exist). It is broken at **step 4**, and step
4 is a *surface* problem before it is anything else: the operator has no page that puts a
reading in front of him with the judgement attached. That is what C1 exists to fix, and it is
why C1 is first in the build order (§6).

**A naming collision to avoid.** "Command Center" already names a different thing in this
repo: `adapters/deepseek-harness/dashboard/`, the Holon kernel's own operator console for
stack B (`docs/design/2026-11-05-the-command-center-management-surface.md`). Per AGENTS.md law
10 the two stacks share vocabulary and nothing else. This document's "command centre" means a
**Life-OS Notion page or view**, and never that dashboard. Where the older work is useful
prior art it is cited as such — its §"What a complete dashboard needs" item 1, *"a 'What needs
you' page … one page, no new data source, no hand-built views"*
(`docs/design/2026-10-16-agentic-os-red-team-audit.md:329`), is the same shape as C1 below.

---

## 2 · The inventory of what exists

### 2.1 What I could not verify, and why

**The Notion API is unreachable from this session.** Measured three ways:

| check | result |
|---|---|
| `curl -s -o /dev/null -w "%{http_code}" --max-time 8 https://api.notion.com/v1/users` | `000`, exit 7 (could not connect) |
| `ntn whoami` | `error: No auth token found for the current workspace.` |
| `env \| grep -i notion` | no `NOTION_API_TOKEN` set |

So **nothing below is a live reading.** Everything is one of:

- **[snapshot]** — read from a committed artefact, with its file named and its vintage
  stated. These are real measurements of the live workspace *on the day the snapshot was
  taken*.
- **[unverified]** — a claim I cannot check, with the exact query that would settle it.

**The three snapshot vintages, which do not agree with each other.** This matters, because
two of the repo's own snapshots contradict the third and a reader could take the oldest as
current:

| artefact | vintage | evidence for the dating |
|---|---|---|
| `_kernel/db_inventory.json` | **oldest** (pre-v2) | Logbook 21 props incl. `Amount`/`Subtype`/`Week Label`; Synthesis **797** rows; Trajectory 1,071 rows / 27 props; **no `Areas` database at all**; legacy tier (State/Days/Weeks/Months/Quarters/Years) still live under the Archive page |
| `_kernel/pages/*.jsonl`, `_kernel/views_*.txt` | **pre-v2 dumps** | Trajectory `Type` still carries `Annual-Goal`/`Quarterly-Goal`/`Value`; `System` not `Area`; Synthesis `Status` still `💡 Identified`; Cadence has `Focus`, no `Planned Work`; Atlas is still `People` with 33 legacy props |
| `_kernel/lifeos_schema.md` | **post-v2, pre-2026-11-11** | `Areas` exists (13 rows, 13 props); Trajectory 39 props incl. `Axis`/`Anchor`/`Measures`/`Next Rung`/`Current Stage`/`Reading State`; Atlas 77 rows, 22 props; **but** Logbook has 23 props and no `Dimension` formula, `Type` offers only 8 options (no `Resource`, no `Spirit`), Synthesis `Type` is Note\|Insight\|Reference with no `Weekly reading` and no `Direction` |
| the brief's property lists | **newest (2026-11-16, measured live by another session)** | Logbook 21 props with `Dimension` formula and no `Subtype`/`Amount`/`*Label`; Streams 41 with `Money Class`; Synthesis with `Direction` |

I use the brief's 2026-11-16 lists wherever they exist, the snapshots for anything the brief
does not cover, and I mark the seam.

**A correction that unblocks a year of "unsafe" findings.** Three separate records state that
the Notion API *cannot enumerate views*, and on that basis defer the property retirements and
the view audit: `stage-diagnostics/docs/design/2026-11-11-the-gap-closing-execution.md:52-57`,
`…2026-11-11-the-logbook-property-schema.md:43-47`, `…2026-11-12-the-round-2-execution.md:177-180`.
**That is false as of API version 2026-03-11, and this repo already proves it.**
`tools/v2_views.py:47` calls `GET /v1/views?data_source_id=…` with
`Notion-Version: 2026-03-11` and reads `v["id"]` from the results;
`_kernel/views_detail.txt` is its output and it contains **view names, types, sub-task
display modes and scopes**. The earlier failure was the *default* version in
`tools/notion_client.py:28` (`NOTION_API_VERSION`, default `2025-09-03`), not a limitation of
the API. The views are readable. Every "unsafe until the operator opens the UI" deferral in
the record can be discharged by a script.

### 2.2 The databases

Nine Life-OS databases plus the corpus projection, with the data-source id to query and what
each is for. Row counts are labelled by vintage.

| database | data source id | rows | props | what it is for |
|---|---|---|---|---|
| **Logbook** | `a1769af1-3ab6-4f77-bbd0-57f920c62311` | **7,984** (2026-11-16) | 21 | the event log. One row = one thing that happened. The only capture surface that matters |
| **Streams** | `cdda13f1…` (truncated in the snapshot) | **41** | ~20 | the per-kind template: `Type`, `Dimension`, `Shape`, `Unit`, `Value Means`, `Expected Every`, `Money Class`, `Default Area`, `Access`, `Needs Involves`, `Parent`/`Children`. **This is where the classification rule lives** |
| **Synthesis** | `2acc18ce-5aab-80e8-984d-000b92fd6b9c` | **365** [snapshot] · 797 [older snapshot] | 15 | readings and notes. Since U4 it also carries one **Weekly reading** row per dimension per week, with `Direction` |
| **Trajectory** | `38dc18ce-5aab-80a9-8913-000b1ef8286a` | **1,076** [snapshot] | 39 | the work graph: Goal > Project \| Campaign > Task \| Content, plus the five **axis Goal** rows that receive a published rung |
| **Cadence** | `3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9` | **79** [snapshot] · 70 [older] | 10 | the time spine: Week > Month > Quarter > Year. `Review Done` is the weekly ritual's checkbox. The rollup writes into the week's **page body** |
| **Areas** | `822de34f-9d0f-417d-a1f6-91970e27251c` | **13** | 13 | life domains and ventures. `Type` = Domain \| Venture; `Charter` points at the standing outcome the Area serves |
| **Atlas** | `581a7a3f-9068-4c8d-bd80-fce24ca83e21` | **77** | 22 | people, organisations, communities, places, accounts. `Reconnect By`, `Touch Every`, `Relationship Status`, `Desired Trajectory`, `Strategic Value` |
| **Profile** | `38dc18ce-5aab-8017-a266-000bb4e8dc30` | **22** [snapshot] · 41 [older] | 13 | the identity ladder: Purpose > Vision > Value > Principle. **Where the `telos` row must land and does not** |
| **Skills** | `934915f2-3d88-4dce-b83c-9d3a57a7e62a` | **23** | 18 | the skill bundles the Life-OS runs on: `Trigger`, `Operates On`, `Owner`, `Path`, `Status` |
| **Stage Ladder** | `c7dceb90-3e39-4207-8fea-d31446840ef6` | — | — | corpus projection: the 17 rungs (`_kernel/stage_library_dbs.json`) |
| **Lines** | `08a4c77d-9153-4251-83e3-e5ae55d1e16c` | 48 | — | the corpus's lines. **Void as an axis map** until rebuilt from the four ratified axes |
| **Cells** | `faf65ea1-cf3d-4a10-a610-b3fcdd06ec27` | 816 | — | one line at one rung: expression, failure mode, integrity markers, pathology markers, diagnostic cues |
| **Axes** | `574e86ab-bd66-49c0-8060-fd3c62097d19` | 5 → 4 | — | the corpus's axis rows. The 5→4 migration is outstanding |

Also in the workspace, from `_kernel/db_inventory.json` [snapshot]: a second content cluster
(`Knowledge Categories` 40 · `Notes Management` 275 · `Goods & Services DB` 40 ·
`Documents DB` 13 · `People` 126) and a **financial cluster** that the financial plan will
care about more than I do (`Paper Assets` 1 row / 60 props · `Mutual Funds Analyzer` 9 / 50 ·
`Real Estate Evaluator` 2 / 26 · `Financial Strategies` 29 / 11 · `Value Analyzer` 0 / 9 ·
`Engagement Strategy` 0 / 7), plus the **archived legacy tier** (`State` 8 · `Days` 930 ·
`Weeks` 260 · `Months` 60 · `Quarters` 36 · `Years` 9, all parented to the Archive page
`410c18ce-5aab-8193-b58a-ee7d74409281`). **Unverified whether the financial cluster still
exists in this shape** — it is the sibling agent's to confirm.

### 2.3 The views

This is the part of the inventory that has never been written down, because three records
assumed it could not be read. It can.

**View counts by database** [_kernel/views_before.txt, `_kernel/views_detail.txt`, snapshot
2026-11-12]:

| database | views | named in the snapshot |
|---|---|---|
| **Logbook** | **942** | `Last 7 days` (table) ×2 · `Quick capture` (**form**) |
| **Trajectory** | 10 | `Compass` (scope=parents, subtasks=show) · `Goals` · `Vision` · `Hierarchy` · `Actions` · `Today` · `Active by Area` · `Due this week` · `Inbox` · **`Inbox` (a second one)** |
| **Atlas** | 6 | `Reconnect Today` ×2 (+4 unnamed) |
| **Synthesis** | 5 | **none captured** — the detail pass inspected 0 |
| **Profile** | 5 | **none captured** — inspected 0 |
| **Cadence** | 3 | `Review due` ×2 |
| Areas · Streams · Skills | not enumerated | no snapshot exists |

**Four duplicate pairs** — two views, one logical view, in four databases:
`Trajectory.Inbox` (`40fc18ce-…-811c-a6dd`, `40fc18ce-…-8194-805d`) ·
`Atlas.Reconnect Today` (`40fc18ce-…-811e-a2b1`, `40fc18ce-…-818a-af9b`) ·
`Cadence.Review due` (`40fc18ce-…-811d-aa25`, `410c18ce-…-8188-8aef`) ·
`Logbook.Last 7 days` (`40fc18ce-…-8144-a682`, `410c18ce-…-8183-8546`).

**942 views on one database is the finding.** Not the number itself — the fact that no
inventory of them exists, that no two records agree on what they are, and that every
"retire this property" decision in the record has been deferred for want of a list that
`_kernel/views_detail.txt` proves is obtainable with one paginated GET. The enumeration is
build task **B0** in §6 and it gates §5's largest item.

### 2.4 The pages and the tooling

| artefact | path / id | what it is for |
|---|---|---|
| LifeOS Home | page `40fc18ce-5aab-8160-b8b4-d4f56a2598d6` | the root the databases are mounted under (`tools/audit_databases.py:28`) |
| DATABASES toggle | `c5fd9dc1-59df-4393-a076-50f87ee4bcef` | the workspace's own database list, read rather than hard-coded |
| Archive page | `410c18ce-5aab-8193-b58a-ee7d74409281` | where the retired legacy tier lives |
| the filing pass | `tools/weekly_filing_pass.py` | step 2. Patches only `Summary` + `Drawn From` on an update (U10) |
| the rollup | `tools/weekly_dimension_rollup.py` | step 3. Writes seven blocks into the Cadence week body, in dimension order (U12) |
| the rules module | `tools/lifeos_rules.py` | one copy of the property readers and the week rule (U14) |
| the verifier | `tools/verify_trajectory.py` | ratifications, the money basis, the current week. 3 failures, all operator-owned |
| the view repair | `tools/fix_views.py`, `tools/v2_views.py`, `tools/v2_views_finish.py` | rewrite filters onto canonical options; **reads the views API** |
| the guarded drop | `tools/drop_property_guarded.py` | retires a property only when no view references it — the tool built for a job that was never run |
| the lens | `stage-diagnostics/src/lens.py`, `scripts/holon_lens.py` | step 5. Starved by the two unbuilt parts |
| the goal-pipeline | `genome` CLI, `docs/playbooks/goal-pipeline.md` | step 8. `genome wake` is the queue; the Life-OS Trajectory owns the work |

---

## 3 · The proposed command centres

Nine centres. Each is scored against the four tests at the end of its own section, and each
carries its deletion consequence — the question the atlas route asks and the one the existing
record never asked of a view.

### 3.0 · Three rules this set is built under

**Rule 1 — the thesis is a lens, never a partition.** Healing, evolution and sophistication are
**questions asked of a centre**, not sections inside it, and not centres of their own. The
sub-axes record states the reason and I adopt it unchanged: *"made into sub-axes, every axis
would have three cells filled with the same rows and read by the same question — a direct
violation of H4 and of AD-006"* (`2026-11-17-sub-axes-for-ratification.md:59-66`). The same
argument applies one level up, to dashboards. A "Physical: Healing" centre and a "Physical:
Evolution" centre would read the same sleep rows and prompt the same decision, so by Ashby's
gate they are one centre wearing two names.

**So each centre carries a `thesis test` column naming which of the three tests it is the
primary evidence for**, and the closure rule is on the *axis*, not the centre: every axis must
have a surface somewhere that can answer all three. That is a coverage check over the set
(§3.12), not a template applied nine times.

**Rule 2 — every centre names the sub-axis cells it serves.** The eleven cells of
`2026-11-17-sub-axes-for-ratification.md` §3 are the grid. A centre that serves no cell is cut;
a cell served by no centre is a gap in §4. The mapping is in the table below and re-checked in
§3.12.

**Rule 3 — any centre that reports "what the log is made of" uses the classified denominator.**
The consumption block (media + aesthetic + narrative = **3,692 rows**) is **46% of all 7,984
rows** and **70% of the 5,246 classified rows**, because **2,738 rows carry no subcategory at
all** (`2026-11-17-sub-axes-for-ratification.md:263-269`). The first number understates the
share of the log the frame is actually asked to read; the second is the one a decision turns on.
Every composition figure in this document uses **5,246 as its denominator and says so**, and C1's
rollup block and C9's composition line must do the same.

The centres divide by the decision they own, not by the database they read:

| # | centre | the decision | serves objective | cells served | thesis test | status |
|---|---|---|---|---|---|---|
| **C1** | The Week Desk | is last week's reading judged, and is this week closed? | all four (it is the loop's gate) | all eleven (it is where a cell gets its `Direction`) | all three — it is the gate, not a test | **new** |
| **C2** | The Axis Board | where do I stand on each axis, and what is the next rung? | all four | all eleven — one card per axis, its cells inside | all three, per card | **new** (blocked) |
| **C3** | The Commitment Board | what am I actually committed to this period? | material, relational | `mat-operations`, `rel-collective` | **evolution** — is throughput rising | **re-scoped** |
| **C4** | The Cashflow Room | did income exceed expense, and through which stream? | material | `mat-flow` | **healing** — is the rate covering the drain | **new** (blocked) |
| **C5** | The ALM Room | what do I own, what do I owe, and does the structure mismatch? | material | `mat-stock` | **healing** — is the residue positive and solvent | **new** (blocked) |
| **C6** | The Deadweight Ledger | what do I kill this period? | material, immaterial | `mat-operations`, `imm-field` | **sophistication** — the manual becoming automated | **new** |
| **C7** | The Relationship Floor | who have I not reached, and which ties are decaying? | relational | `rel-bonds`, `rel-collective` | **healing** — are the closest ties intact | **re-scoped** |
| **C8** | The Measure Queue | which goal's number is stale, and what re-measures it? | material, physical | `phy-capacity`, `mat-operations` | **evolution** — can it take more than last period | **re-scoped** |
| **C9** | The Substrate | is the body's rhythm holding, and what replaced what? | physical | `phy-substrate`, `phy-capacity`, `phy-rhythm` | **healing** + **sophistication** (see C9) | **new** |

**Cells with no centre, stated rather than hidden:** `imm-field` is served only by C1 (its
reading) and C6 (its deadweight) — the immaterial axis has **one** coordinate by the operator's
deliberate choice, so there is nothing finer for a centre to serve. `rel-network` and
`rel-standing` are **deferred cells with no stream** (`…sub-axes-for-ratification.md:141-142`);
C7 names them as the honest limit of what a relationship centre can read today, and §3.12
records that two of eleven cells are unservable until a stream exists.

**Totals: 6 new · 3 re-scoped · 0 built from scratch as replacements** — but two of the
re-scoped centres retire a duplicate view pair (C1 retires `Cadence.Review due` ×2, C7 retires
`Atlas.Reconnect Today` ×2), and §5 retires the remaining two duplicate pairs outright. Counted
as the operator will experience it: **nine centres replace an unnavigable field of 971 views in
the six databases that were ever enumerated — 942 of them on one database — with nine entry
points.**

---

### C1 · The Week Desk

**The decision.** *Is last period's reading judged, and is this period closed?* One page, one
sitting, under ten minutes. If the operator does one thing in the Life-OS each week, it is
this.

**Input.**

| from | what |
|---|---|
| Synthesis | the last completed week's reading rows: `Name`, `Summary` (the seven numbers and the money line), `Direction` (**empty**), `Drawn From`, `Captured` |
| Cadence | the current ISO week's row by `Key`; `Dates`; `Review Done`; `Summary` |
| Logbook | count of rows whose `Period` = the current week (the closure signal); count with `Status = Captured` (the un-filed backlog) |
| Trajectory | rows whose `Cycle` is the current week (`This Week` formula, or `Cycle Key` rollup = the week's `Key`) |
| Streams | `Expected Every` — to say which expected stream did not fire this week |

**Transformation.** Four blocks, in this order: (1) *last week, awaiting your judgement* —
one row per reading, its `Direction` editable inline, the rollup's numbers beside it;
(2) *this week, unclosed* — the row count, the un-filed count, and the one action that closes
it; (3) *this week's commitments* — the Active rows carrying this Cycle; (4) *the debt* — how
many readings across all periods still carry no `Direction` (currently **11**), as a number
and never as a list.

**One seam to state, because it looks like a defect and is not.** The reading is written **per
dimension** (six: mind, spirit, body, resources, social, systems) while the cells belong to
**axes** (eleven cells across four). The two do not nest, and neither should they: the ratified
record keeps the six dimensions as the capture frame and the four axes as the reading frame
precisely so that a cell may draw on more than one dimension
(`2026-11-17-the-ratified-axes-and-the-core-thesis.md:111-114`). **So `Direction` is judged on
the dimension reading and the cell reading is derived at C2**, never the reverse. C1's job is to
get the six judgements made; it must not ask the operator to judge eleven cells, which would be
eleven decisions where six carry the same information.

**Composition figures use 5,246, not 7,984** (§3.0 Rule 3), with the denominator named wherever a
share is printed.

**Output.** A `Direction` on a reading (or `unclear`, which is a judgement and is recorded as
one) · `Cadence.Review Done` ticked · the next week's rollup has an attested predecessor.

**What breaks if it is removed.** Everything downstream of step 4 has no input, permanently.
The lens reads `Direction` from the property (U9); with no surface that puts the property in
front of the operator, all eleven readings stay `un-attested`, no axis reading is ever more
than a proposal, the publish path is never run for real, and the four ratified axes remain
where they are today: five rows in `Backlog` with no `Current Stage`. **This centre is not one
option among nine; it is the one without which the other eight are dashboards.**

**Replaces / extends.** Replaces the two duplicate `Cadence.Review due` views (neither of which
can show a reading, and **0 of 70 periods were ever ticked** [snapshot]). Extends the Cadence
week **page body**, which the rollup already writes into. Absorbs the *filing* question that
7,898 `Captured` rows raise — the operator's action there is to close the week, not to file
7,898 rows by hand.

**Score.** Relevant: it is the gate for all four objectives. Non-redundant: no view in any
database joins a reading to its `Direction`. Operationalizable: it ends in a property write, not
a reading. Leverage: it converts a recurring decision the operator currently cannot make into
one that takes a minute.

---

### C2 · The Axis Board

**The decision.** *Where do I stand on each of the four axes, and what rung am I reaching for
next?* And, once a proposal exists: *do I attest this rung?*

**Input.**

| from | what |
|---|---|
| Trajectory | the four axis Goal rows: `Name`, `Key` (`axis-physical`, `axis-immaterial-subjective`, `axis-material-systemic`, `axis-social`), `Reading State`, `Current Stage`, `Next Rung`, `Stage Line` |
| Trajectory (children) | rows whose `Axis` relation points at each axis Goal — the work pointed at that axis. **Measured: empty on 1,071 of 1,071 rows** [snapshot], so today every card would read "no work" |
| stage-diagnostics | the proposal: floor / median / ceiling, with the readings behind it and their `Direction` |
| Cells | the failure mode, integrity markers and pathology cues for the proposed rung — the question the operator is actually answering |
| goal-pipeline | `genome view eros-unspent`, `genome view vectors-off-target` — the drive and the means behind each axis |

**Transformation.** Four cards, one per axis, never a table of five. **Each card carries its
sub-axis cells as rows inside it** — `phy-substrate` / `phy-capacity` / `phy-rhythm` under
physical, `imm-field` alone under immaterial, `mat-stock` / `mat-flow` / `mat-operations` under
material, `rel-bonds` / `rel-network` / `rel-standing` / `rel-collective` under relational —
because the cell is what is staged and the axis is only where the reading is held. A cell with no
evidence prints `un-attested` and names what would attest it; it is never blank and never zero.

Each card then shows: current rung (or `un-attested`) · the proposal with its evidence · **the
work pointed at this axis** · the next rung · the confirm action. A card with no work pointed at
it is the finding, and it is printed as the finding rather than hidden.

**The three tests appear on the card as three questions, not three sections.** Per card: *is
entropy falling* (its healing cells) · *is throughput rising* (its evolution cells) · *did the
subject become an object* (its sophistication cells). Physical will show two of the three and say
so — the physical axis has no sophistication cell by the operator's ratification, and the card
states that rather than inventing a third row
(`2026-11-17-sub-axes-for-ratification.md:166-173`).

**Output.** `Reading State: proposed → confirmed` · `Current Stage` · `Next Rung` on the axis
Goal. The publish path's four guards run here for the first time.

**What breaks if it is removed.** The axis layer is invisible. A rung exists only in the lens's
own genome and in a design record; the operator has no place to see one, attest one, or notice
that three of the four axes have no work pointed at them. The ratified four-axis model would
exist on paper (`2026-11-17-the-ratified-axes-and-the-core-thesis.md`) and nowhere the operator
looks.

**Replaces / extends.** New. Extends the axis Goal rows that already exist in Trajectory
(`axis-psychological`, `-spiritual`, `-social`, `-resourcefulness`, `-systemic` — all five
`Backlog` / `un-attested` / no `Current Stage`), and is the reason `Trajectory.Goals` cannot
stay a flat list of 1,076 rows.

**Blocked on.** §8 — the 5→4 migration, the sub-axis ratification, and the lines rebuild.
**Building this before those land is how a wrong frame gets hardened**, which is the exact
failure the foundation record was written to prevent
(`stage-diagnostics/docs/design/2026-11-12-the-foundation-for-operationalization.md`, atlas
route step 7).

**Score.** Relevant: it is the only centre that reads the axes. Non-redundant: nothing joins
axis → rung → work. Operationalizable: it ends in an attestation. Leverage: it is the only
place the compounding thesis becomes a number per axis.

---

### C3 · The Commitment Board

**The decision.** *What am I actually committed to this period* — and, harder, *which rows say
Active while being committed to nothing?*

**Input.** Trajectory: `Status`, `Type`, `Cycle`, `Cycle Key`, `Area`, `Priority`, `Owner`,
`Due`, `Start Date`, `Parent`, `Children`, `Closed On`, `Summary`.

**Transformation.** Three lists and one number.

1. **Committed** — `Status = Active` **and** `Cycle` = the current or next period. Measured:
   **12 rows** [snapshot].
2. **Claiming Active, committed to nothing** — `Status = Active` with an empty `Cycle`.
   Measured: **223 rows** [snapshot, derived: 235 Active − 12 with a Cycle]. Each row gets
   exactly one action: give it a period, move it to `Backlog`, or drop it.
3. **Blocked by age** — `Status = Active`, `Start Date` older than a period, no `Closed On`,
   no children moving.
4. The number: **Dropped + Done = 671 of 1,071 (62.7%)** [snapshot]. Printed as the base rate
   the operator is planning against, not as a scold.

**Output.** `Cycle` set on rows that were lying · rows moved to `Backlog` or `Dropped` ·
`Cadence.Planned Work` populated so the period page shows real work.

**What breaks if it is removed.** The word "Active" carries no information, and every other
centre inherits the lie. C1's fourth block reads `Cycle`; C2's cards read `Axis`; C8 reads
`Target`. With 223 rows claiming Active and 12 actually scheduled, a view filtered on Status is
worse than no view — it is a false picture that looks like a real one. The existing
`Trajectory.Active by Area` view has this defect now.

**Replaces / extends.** **Re-scopes** `Trajectory: Active by Area`, `Actions` and `Compass`.
`Compass` is the closest existing thing (scope = parents) and becomes the top of this board
rather than a separate view. `Today` and `Due this week` are **retired into C1** — measured,
`Due` is empty on all 1,071 rows [snapshot], so both views are structurally incapable of
showing anything; they filter on a property nobody writes.

**Score.** Relevant: material and relational objectives are pursued through committed work.
Non-redundant: no view distinguishes Active-with-a-period from Active-without.
Operationalizable: three explicit actions per row. Leverage: it makes "what should I do now"
answerable in one glance instead of 235 rows.

---

### C4 · The Cashflow Room

**The decision.** *Did income exceed expense this period, through which streams, and which
stream moved against me?*

**Scope boundary.** I own this surface — the page and its views. **The ledger mechanics are the
financial-plan sibling's**, and §8 records the dependency. What follows is the *shape* the
surface must have to make their mechanics usable, not a second ledger design.

**Input.** Logbook rows whose `Stream` resolves to a stream with `Money Class` ∈
{income, expense, transfer} · `Value`, `Unit`, `Date`/`Period`, `Area`, `Status`, `Access` ·
Streams `Money Class`, `Value Means` (the sign rule, per stream) · Areas (which domain the
spend belongs to).

**Transformation.** Per period (week and month, side by side because they answer different
questions): income as a signed sum · expense as a signed sum · **transfer as a count and a gross
magnitude, never a net** (U11's rule, which is the Streams table's own prose: *"Never summed
into Expense or Income"*) · the surplus · the savings rate · the streams that fired, with their
totals · the same figures for the prior period under the *same* week rule (U11), so a trend is
not an artefact of a changed filter.

**Output.** A period verdict on money · a named stream to raise or cut · the input to C6's
recurring-outflow list.

**What breaks if it is removed.** The operator's largest objective — material success — is the
one with the most rows (**997 money rows**) and no reading point. Today the money is legible
only inside a Synthesis reading's `Summary` text, which is one line of prose in one row per
dimension per week. Remove this centre and the money stays a paragraph.

**Replaces / extends.** New surface. Extends the money line the rollup already computes and
writes into the Cadence page body — the numbers exist, they are just trapped in a page body
nobody opens. **Does not** touch the financial cluster in §2.2 (`Paper Assets`,
`Mutual Funds Analyzer`, `Real Estate Evaluator`, `Financial Strategies`) — whether those
survive, merge, or become the ALM Room's inputs is the sibling's call.

**Score.** Relevant: material. Non-redundant: no view filters Logbook by `Money Class` today.
Operationalizable: it names a stream. Leverage: the monthly money question stops being an
archaeology exercise over 997 rows.

---

### C5 · The ALM Room

**The decision.** *What do I own, what do I owe, and does the structure mismatch — is my
runway shorter than my obligations?*

**Input.** Assets and liabilities — **whose representation is the sibling's open question**
(Areas? Atlas `Type = Account`? `Runway snapshot` rows? the financial cluster?). What I can
state from the committed evidence: `Streams` carries a `Runway snapshot` stream with
**1 row**, and `Money Class` includes `balance` — so a snapshot mechanism was designed and
essentially never used. Atlas carries `Type = … | Account` with the description *"Account =
Financial-Account (legacy option, both valid until the Phase 3 remap)"*, and `Access` whose
description names *"Sealed for Financial-Account balances"* — so **the workspace already
anticipates accounts living in Atlas with sealed balances**.

**Transformation.** Stock against flow: net worth (stock) beside this period's surplus (flow),
runway in months, liability schedule against asset maturity, and the one mismatch that matters
— obligations falling due before the asset that funds them.

**Output.** A placement decision (hold / add / reduce) · a runway number that C3's commitments
can be tested against · the asset and liability rows the next period updates.

**What breaks if it is removed.** ALM does not happen at all. The operator's own words name it
as half the requirement, and nothing in the current architecture reads a balance: the Logbook
is an event log, and the only `balance` class stream has one row. Cashflow without a stock is
a treadmill — you can run a surplus every month and still be insolvent.

**Replaces / extends.** New. **Blocked on the sibling's ledger and on a decision I do not own**
(where a liability lives). I deliberately propose no new database here.

**Score.** Relevant: material. Non-redundant: nothing computes a stock. Operationalizable: it
ends in a placement or a refinance. Leverage: it is the only centre that answers "can I afford
this commitment" — which is exactly the question C3 never asks.

---

### C6 · The Deadweight Ledger

**The decision.** *What do I kill this period?* The sophistication process — *negate the
redundancies and deadweight, keep the rungs that were earned* — expressed as one recurring
decision with one output: a list of things that stop.

**Input.**

| from | what | measured |
|---|---|---|
| Streams | rows with `Expected Every` ≠ "On demand" and no events | **15 of 41 streams have zero rows**; 5 more have exactly one (`Learning`, `Meal`, `Media`, `Runway snapshot`, `Sleep session`) — **20 of 41 (49%) effectively unused** [snapshot `_kernel/streams_snapshot.json`] |
| Trajectory | `Status = Dropped` or `Paused` with no successor; `Active` with no `Cycle` (feeds C3) | **530 Dropped of 1,071** [snapshot] |
| Logbook | rows with `Money Class = expense` in a stream that fires every period — the recurring outflow | 744 expense rows [snapshot] |
| Profile | rows whose `Review Cadence` has lapsed against `Last Updated` | 22 rows, unmeasured per-row |
| Synthesis | `Status = Archived` with a live `Drives` link — an insight still pointing work at something dead | unmeasured |

**Transformation.** One list, sorted by *what it costs per period* (money, hours, attention),
each row carrying the single action that removes it: archive the stream · drop the row · cancel
the outflow · clear the link. Nothing here is advisory — a row with no removal action is not on
the list.

**Output.** Streams archived to `in_trash` (never deleted — the audit's rule, with rows
re-pointed first) · Trajectory rows `Dropped` with `Closed On` set · cancellations ·
`Profile.Review Cadence` reset.

**What breaks if it is removed.** The system can only accrete. Evidence: 942 Logbook views,
530 dropped work rows, 20 unused streams, five properties in the pre-v2 schema retired only
after a dedicated audit, and a 62.7% drop rate nobody was watching. Without a centre whose
*output is subtraction*, the sophistication process exists in the thesis and nowhere in the
operation — and the cost is not cosmetic: every unused stream is a choice at capture time, and
every stale view is a wrong answer someone will eventually read as a right one.

**Replaces / extends.** New. It is also the **retirement mechanism for §5**: the removal list
is executed through this centre, on a cadence, rather than as a one-off project that leaves the
accretion rate unchanged.

**Score.** Relevant: material and immaterial (deadweight is what both objectives pay for).
Non-redundant: no view anywhere asks "what stops". Operationalizable: its output is
cancellation and archival. Leverage: it is the only centre that makes future periods cheaper
rather than merely clearer.

---

### C7 · The Relationship Floor

**The decision.** *Who have I not reached past the point I set, and which ties are decaying?*

**Input.** Atlas: `Name`, `Type`, `Relationship Status`, `Desired Trajectory`, `Strategic Value`,
`Touch Every`, `Reconnect By`, `Last Contact`, `Last Interaction Sentiment`,
`Value Exchange Balance`, `Networking Profile`, `Involved In`, `Referenced In`. Logbook:
`Interaction` rows with `Involves` set (the contact evidence).

**Transformation.** Three lists: **due** (`Reconnect By` ≤ today) · **overdue by class**
(the same rows grouped by `Strategic Value`, so a Core tie gone quiet outranks a Peripheral
one) · **one-sided** (`Value Exchange Balance` or reciprocity read against `Interaction` rows
with `Involves`). Plus the count of rows with no `Reconnect By` at all, which is the real
finding.

**The honest limit, stated on the centre's face.** `rel-bonds` carries **811 rows** (Socialize
668, Meeting 143) and **has no corpus line** — the corpus has no line for companionship
(`2026-11-17-sub-axes-for-ratification.md:140`, and the foundation record's own finding). So
this centre cannot borrow a corpus-backed metric for its primary cell, and it must not pretend
to: there is no `Cells` row to read a capacity or a failure mode from. What it has instead is
the operator's own declared test from `five_axes.md:59` — *"the relationships in the Atlas are
not a list: each has a `Reconnect By` that gets honoured, and at least one is a real
collaboration rather than an audience."* **That sentence is this centre's rubric**, and the
second half of it (a real collaboration, not an audience) is the part no view can compute — so
the centre asks it as a question with a yes/no, once per period, rather than reporting a number
that would be fake precision.

**Cells `rel-network` and `rel-standing` are printed as unavailable**, with the reason the
sub-axes record gives — no stream separates reach from depth, and no stream reads reputation
(`…sub-axes-for-ratification.md:141-142`). A centre that silently omitted them would look
complete.

**Output.** `Reconnect By` set · a contact made · `Desired Trajectory` revised where a tie has
quietly become `Graceful Exit` by inaction · the once-a-period answer to the collaboration
question.

**What breaks if it is removed.** The relational objective has no reading point, and the
existing view is a fiction. **Measured: `Reconnect By` is populated on 0 of 126 rows**
[snapshot, `_kernel/pages/People.jsonl`]. The `Atlas.Reconnect Today` view therefore cannot
return a single row — and `five_axes.md:59` makes exactly this the social axis's test: *"each
has a `Reconnect By` that gets honoured."* A test whose instrument is never written to is not a
test. This centre's first job is to make its own view non-empty.

**Replaces / extends.** **Re-scopes** and de-duplicates the two `Atlas.Reconnect Today` views
into one. Extends `Atlas.Touch Every`, which is the cadence half of the same fact and is a
separate property that no view reads.

**Score.** Relevant: relational. Non-redundant: the property exists, the view exists, the
join between them does not. Operationalizable: it ends in a message sent. Leverage: it turns
"reach out to people" from a vague guilt into a list of names with dates.

---

### C8 · The Measure Queue

**The decision.** *Which goal's number is stale, and what re-measures it?*

**Input.** Trajectory rows with `Type = Goal`: `Current`, `Target`, `Unit`, `Measures`
(stream), `Metric` (the retired free-text twin), `Measured On`, `Cycle`, `Status`, `Area`.

**Transformation.** A queue ordered by staleness: `Current` empty with `Target` set · `Measured
On` older than the goal's `Cycle` · `Measures` pointing at a stream with no events in the
period (the goal is unmeasurable as written) · `Target` set with no `Unit`.

**Output.** `Current` re-measured · `Measures` re-pointed at a stream that fires · a goal
rewritten or dropped because it cannot be measured.

**What breaks if it is removed.** Goals become unfalsifiable. A `Target` nobody re-measures is
a wish with a number attached, and the whole compounding thesis depends on a rate — which
needs a current value and a date.

**Honest caveat, and the weakest centre in the set.** The measurements I hold are pre-v2 and
`Current`, `Target`, `Measured On`, `Measures` are all v2 additions, so **I have no measured
population for any of them.** What I do have: `Target` carried a number on ~30 rows and
`Progress` was set on 29 of 1,071 in the older dump, and `Anchor`/`Measures`/`Axis` are
described in the current schema as required-on-Goal — which is a contract, not a fact. **If by
build time fewer than five Goals carry a `Target`, cut this centre** and fold its one useful
view (`Goals` with `Target` set and `Measured On` empty) into C3.

**Replaces / extends.** **Re-scopes** `Trajectory: Goals` and `Hierarchy`, which today list
every row of every type in one table. Also retires `Trajectory.Metric` (§5, R4) — one fact,
two homes, is the drift the record already caught once
(`2026-11-12-the-round-2-execution.md:143-150`).

**Score.** Relevant: material and physical (a body metric is a goal too). Non-redundant:
`Goals` lists, it does not queue by staleness. Operationalizable: it ends in a re-measurement.
Leverage: moderate, and contingent — see the caveat.

---

### C9 · The Substrate

**The decision.** *Is the body's rhythm holding this period — and which expected stream has
lapsed?*

**Why this centre exists at all, and why it is cheap.** The ratified frame's own reasoning is
that the physical axis is *a reading point over what is already logged*, not a new capture
surface: *"the existing capture surface (diet, activity, sleep, workout) already covers the
aspect … No new streams are required"*
(`2026-11-17-the-ratified-axes-and-the-core-thesis.md:36-39`). And the mechanism is already
declared in the schema: `Streams.Expected Every` — *"How often this stream is expected to get
an event. Drives the Overdue streams view"* — and `Streams.Last Logged`, *"View-only rollup:
the latest Date among this stream's events … Drives the Overdue view for the human."*
(`_kernel/schema_articulation.json`, `Streams.Expected Every` and `Streams.Last Logged`.)
**The schema promises a view that was never built.** This is that view.

**Input.** Streams: `Name`, `Type`, `Dimension`, `Expected Every`, `Last Logged`, `Shape`,
`Unit` · Logbook: the period's rows by `Stream` and `Value`/`Unit` (minutes for `Sleep`,
`Workout`; kcal for `Meal`; `score` for `Mood`).

**Transformation.** Per period: the streams that met their `Expected Every` · the streams that
lapsed, with days since `Last Logged` · the countable measures that exist (sleep hours from
`Sleep` rows, workout minutes) · the note that everything else has no measure, because
`Value` is populated on **money rows only** (measured 2026-11-11: *"`Value` is populated on
996 of 997 Money rows and on zero rows of every other Type"*
`stage-diagnostics/docs/design/2026-11-11-the-gap-closing-execution.md:36-42`). **The measure
slot is the standing gap and this centre's job is to make it visible weekly rather than
annually.**

**Three cells, three different questions — and the third one is not a trend.**
`phy-substrate` reads repair (sleep, nutrition, illness, recovery) and answers *depleted or
damaged*, because the interventions are opposite. `phy-capacity` reads load tolerance and
answers *under-recovery or de-training*, which the sub-axes record calls *"the single most
common misreading of a tired week"* (`…sub-axes-for-ratification.md:106`). `phy-rhythm` reads
regularity of timing, and two people with identical totals and different regularity need
opposite interventions — so the centre **must show the replacement, not the trend**:

> A rhythm line that records only "sleep averaged 6.2 h, down from 7.0" is a `phy-substrate`
> line wearing a `phy-rhythm` label. What `phy-rhythm` exists to show is **a rhythm that was
> deliberately replaced by another rhythm** — the bedtime moved and stayed moved, the training
> slot moved from morning to evening — with the old and new pattern both named and the date of
> the switch. That is the physical axis's only sophistication evidence: *the subject of the
> previous stage becomes the object of the next* is, on the body, the moment a pattern one was
> living becomes a pattern one is choosing. The sub-axes record is explicit that the physical
> axis has no sophistication cell for exactly this reason
> (`2026-11-17-sub-axes-for-ratification.md:166-173`); the centre's obligation is to make that
> sentence checkable rather than decorative.

**The composition line uses the classified denominator.** Any statement of the form "the log is
X% consumption / body / money" divides by **5,246**, not 7,984, and says which — because
2,738 rows carry no subcategory and including them understates every share by roughly a third
(§3.0 Rule 3).

**Output.** A lapsed stream re-started or retired (into C6) · a period verdict on the
substrate, separated into depleted / detrained / desynchronised · a **named rhythm replacement**
when one happened, with the date · the pressure that makes widening `Value`/`Unit` worth doing.

**What breaks if it is removed.** 1,832 evidenced body rows have no reading point — the exact
gap the axis audit found and the ratification closed on paper
(`2026-11-16-the-axis-and-line-audit.md:28`). A stream with no `Last Logged` check is a stream
that silently dies, which is how 20 of 41 streams reached zero rows without anyone deciding
anything.

**Replaces / extends.** New. The only centre that reads `Expected Every` and `Last Logged` —
two properties that currently have **no consumer at all**.

**Score.** Relevant: physical. Non-redundant: nothing reads the cadence properties. 
Operationalizable: it restarts or retires a stream. Leverage: it is the cheapest early warning
in the system, and the substrate is what every other axis spends.

---

### 3.11 Centres considered and cut

Recorded because a proposal that cannot say no is not a proposal.

| candidate | why it is not a centre |
|---|---|
| **The Filing Desk** (a page for the 7,898 `Captured` rows) | The operator's action on an un-filed row is *nothing* — filing is the pass's job, and the operator closing the week is the whole of his part. Folded into C1's second block. A page listing 7,898 rows would be a guilt dashboard with no action. |
| **The Attestation Queue** (the 11 un-attested readings as their own page) | Same decision as C1, different vintage. Two centres for one decision is the variety failure — one label, two responses, neither unique. The count appears on C1 as *the debt*. |
| **The Capture Surface** (a redesigned quick-capture) | Already exists and works: `Logbook.Quick capture` is a form view, and 7,984 rows with 99.2% carrying text is the best-performing part of the whole system. Touching it is the highest-risk, lowest-return change available. |
| **The Corpus Explorer** (browse 816 cells, 48 lines) | No recurring decision. It is a reference, and it belongs to the lines rebuild, which the operator deferred. Reading the corpus is step 5's input, not the operator's weekly act. |
| **The Skills Register** (23 rows) | No decision turns on it this period. Revisit when `Skills.Operates On` predicts something. |
| **A unified "Life Score"** | Explicitly forbidden by the foundation record: the quadrant rates are *"never summed into a single life score — that would be a dimension conflation"* (`2026-11-11-the-lifos-metric-matrix.md:207-208`). |
| **An "Insights" centre over Synthesis** | 3 of 797 rows are `Insight` [snapshot]. A centre over three rows is a centre over nothing. When the count is three digits, revisit. |

### 3.12 · The coverage check — cells × centres

The closure rule is on the **axis**, not the centre (§3.0 Rule 1): every axis needs a surface
that can answer all three tests. This is that check, run.

| cell | thesis test | served by | cell has evidence? |
|---|---|---|---|
| `phy-substrate` | healing | **C9** (C1 for its reading) | yes — `physical-vitality` 951, `somatic` 880, `health` 1 |
| `phy-capacity` | evolution | **C9**, **C8** | partial — ⊂ `physical-vitality`, per-stream split not in the published aggregates |
| `phy-rhythm` | healing | **C9** | capturable but unused — Sleep 610, Nap 78; no reading computes regularity |
| `imm-field` | sophistication (healing read as fragmentation falling) | **C1** (reading) · **C6** (deadweight) · **C2** (attestation) | yes — 21 of 48 lines, incl. the consumption block |
| `mat-stock` | healing | **C5** | effectively no — `Runway snapshot` = **1 row** |
| `mat-flow` | healing | **C4** | yes — `economic-systems` 997 |
| `mat-operations` | evolution | **C3**, **C6**, **C8** | yes — `pragmatic` 235, `strategic` 7, `knowledge-systems` 1 |
| `rel-bonds` | healing | **C7** | yes — 811 rows, **no corpus line** (§C7) |
| `rel-network` | evolution | **none — no centre can** | **no stream** separates reach from depth |
| `rel-standing` | sophistication | **none — no centre can** | **no stream** reads reputation |
| `rel-collective` | evolution | **C3**, **C7** | yes — `culture` 811, `social-systems` 143 |

**The axis-level result, which is the one that matters:**

| axis | healing | evolution | sophistication | verdict |
|---|---|---|---|---|
| physical | C9 ✓ | C9 / C8 ✓ | **C9's rhythm replacement** ✓ (not a trend line — §C9) | closed |
| immaterial / subjective | C1 / C2 ✓ | C2 ✓ | C6 / C2 ✓ | closed |
| material / systemic | C4 + C5 ✓ | C3 / C8 ✓ | C6 ✓ | closed |
| relational / social | C7 ✓ | C3 / C7 ✓ | **no surface — `rel-standing` has no stream** | **OPEN** |

**The open cell is stated, not papered over.** The relational axis's sophistication test — *"is
what was done by hand now what one is trusted for?"* (`…sub-axes-for-ratification.md:163`) — has
no centre because it has no instrument: `rel-standing` is deferred with no stream, and
`Meeting` 143 is explicitly *"not a proxy"*. **A dashboard cannot close a capture gap.** The
honest options are the operator's: accept a relational axis that answers two of three tests, or
name a stream that records what others attest. Until then, C2's relational card prints
`sophistication: unservable — no stream` rather than a blank that reads as a zero.

**Two centres vying for one cell is not a defect here**, and the distinction matters: C3, C6 and
C8 all touch `mat-operations` but ask different questions of it (is it committed? is it dead?
is it measured?). The variety test is on the *action*, not the cell. If two of them ever prompt
the same action on the same row, §7's falsifier 2 fires and they merge.

---

## 4 · The gap analysis

What the operator currently cannot see or do that the four objectives require, ranked by
leverage. Leverage = (decisions unlocked) × (frequency) ÷ (cost to build).

| # | gap | the objective it blocks | evidence | centre | leverage |
|---|---|---|---|---|---|
| **G1** | **No surface carries `Direction`.** The judgement exists as a property, the lens reads it from the property, and no page puts it in front of the operator. | all four — it is the loop's only human gate | 0 of 11 readings attested; 0 of 5 axis Goals with a `Current Stage`; publish path never run | C1 | **highest.** Unblocks step 4 and therefore steps 5–8. Everything else is downstream of this |
| **G2** | **Nothing reads the four axes or their eleven cells.** No page, no view, no card. The ratified model lives in a design record. | immaterial, material | 5 axis rows `Backlog`, `un-attested`, no stage; `Trajectory.Axis` empty on 1,071/1,071 [snapshot] | C2 | **highest, but blocked** on the 5→4 migration, the sub-axis ratification and the lines |
| **G3** | **223 rows say `Active` and are committed to no period.** `Due` is empty on every row, so `Today` and `Due this week` cannot ever return a row. | material, relational | 235 Active vs 12 with a `Cycle`; `Due` 0/1,071 [snapshot] | C3 | **high.** Until this is fixed, every other centre reads a distorted work graph |
| **G4** | **No stock, only flow.** The Logbook is an event log; the only `balance` stream has one row. ALM is unrepresentable. | material | `Runway snapshot` = 1 row; `Money Class` has `balance` but nothing writes it | C5 | **high, blocked** on the sibling's ledger + where a liability lives |
| **G5** | **Money is legible only as prose.** 997 money rows, one line in a weekly reading's `Summary`. | material | no Logbook view filters by `Money Class`; the rollup's money line lives in a page body | C4 | **high.** The mechanics exist (U11); only the surface is missing |
| **G6** | **20 of 41 streams are dead or near-dead** and nothing notices. A dead stream is a wrong option at capture time. | physical, immaterial | 15 streams 0 rows, 5 with 1 row | C6, C9 | **high, cheap.** Buildable today from committed data |
| **G7** | **`Reconnect By` is written by nobody.** The social axis's own test is unperformable. | relational | 0 of 126 rows [snapshot] | C7 | **medium-high, cheap.** The property and the view both exist |
| **G8** | **The measure slot is money-only.** Every non-financial metric in the matrix reads a field the log does not carry. | physical, immaterial | `Value` on 996/997 money rows, 0 elsewhere | C9 | **medium.** A capture-path change, not a view change; C9 makes the cost visible weekly |
| **G9** | **942 Logbook views, no inventory.** The field the operator actually navigates is unaccounted for, and four duplicate pairs are certain. | all four (it is the navigation layer) | `_kernel/views_detail.txt` | §5 / B0 | **medium, and it gates §5.** Cheap now that the API version is known |
| **G10** | **No goal is re-measured.** `Current` / `Measured On` / `Measures` are v2 additions with no measured population. | material, physical | unknown — marked unverified | C8 | **low today**, rising as goals are shaped |
| **G11** | **The corpus cannot be read against the life.** The line→axis scaffold is void, the resolver and question-builder are unbuilt. | immaterial | `2026-11-12-the-foundation-for-operationalization.md` §4 parts 5–6 | — (not a centre; an engine gap) | **not addressable by a dashboard.** Named here so it is not mistaken for one |
| **G12** | **The relational axis cannot answer its own sophistication test.** `rel-standing` — *"is what was done by hand now what one is trusted for?"* — has no stream, and `Meeting` 143 is explicitly not a proxy. | relational | `…sub-axes-for-ratification.md:142, 163` | none possible | **low as a dashboard, high as a capture decision.** No centre can close it; only a stream can. Recorded so it is not "fixed" by inventing a metric |
| **G13** | **The immaterial axis is one coordinate over 21 of 48 lines**, including a consumption block that is 70% of classified rows. Any reading of it is coarse by construction. | immaterial | `…sub-axes-for-ratification.md:250-252, 263-269` | C1, C2, C6 | **medium, deferred by the operator's own instruction.** The centre must not pretend to a resolution the axis does not have — hence C2 prints one card row, not five |

**The ranking's shape.** The top three gaps are not measurement gaps — they are *surface* gaps
over data that already exists and is already correct. G1, G3, G5, G6, G7 are all buildable from
committed properties with no schema change and no new database. That is the good news and it is
the argument for building the cheap ones first rather than waiting on the blocked ones.

---

## 5 · The removal list

Specific, with the reason and the evidence. **Nothing here is a guess about a property's
readers** — where I cannot measure readers I say so and mark the item as needing the view
enumeration (B0) first.

### R1 · 942 Logbook views, unenumerated — the largest single compression available

**Reason.** No record in either repo contains a list of them. Every "retire this property"
decision in the record has been deferred for want of one
(`2026-11-12-the-round-2-execution.md:177-180`: *"The API cannot read them, so every
view-dependent column … is invisible here"*). That premise is false (§2.1), and the deferral
is the most expensive thing in this document: it has kept five retired properties and eighteen
zero-populated ones alive for want of a paginated GET.

**Action.** Enumerate, then delete in three classes: (a) views whose filter references a
retired select option — `fix_views.py` already knows the retired sets: Logbook Type
`Financial`/`Relational`/`Subjective`/`Systemic`/`Strategic`, Trajectory Status
`Ideation`/`Future`/`Cancelled`, Priority `Critical`/`High`/`Medium`/`Low`; (b) views with no
filter and no sort, which are the same view as the default table; (c) duplicates by
(filter, sort, layout).

**Guard.** `drop_property_guarded.py` exists for exactly this and has never been run.

**Do not** delete on my count. 942 is the API's own number from a 2026-11-12 snapshot and it is
not a per-view verdict.

### R2 · Four duplicate view pairs

| database | the two views | keep |
|---|---|---|
| Trajectory | `Inbox` (`40fc18ce-…-811c-a6dd`) · `Inbox` (`40fc18ce-…-8194-805d`) | one; verify the filters agree first |
| Atlas | `Reconnect Today` (`40fc18ce-…-811e-a2b1`) · `Reconnect Today` (`40fc18ce-…-818a-af9b`) | one — and it becomes C7, not either of these |
| Cadence | `Review due` (`40fc18ce-…-811d-aa25`) · `Review due` (`410c18ce-…-8188-8aef`) | neither — replaced by C1 |
| Logbook | `Last 7 days` (`40fc18ce-…-8144-a682`) · `Last 7 days` (`410c18ce-…-8183-8546`) | one |

**Reason.** Two views, one filter, one operator. A duplicate is not redundancy in storage — it
is a divergence risk: fix one and the other keeps showing the old answer.

### R3 · `Trajectory: Today` and `Trajectory: Due this week`

**Reason.** Both filter on `Due`. **Measured: `Due` is set on 0 of 1,071 rows** [snapshot]. A
view over a property no row carries is not a view; it is an empty box with a name that implies
the operator is on top of his deadlines. Retire both; the commitment question moves to C3, where
the actual distortion (223 Active rows with no period) is visible.

**Caveat, stated.** The snapshot is pre-v2 and `Due` is a v2 property. **Verify `Due`'s
population before retiring** — if it is populated, this item is void and the views stay.

### R4 · Trajectory properties that encode "what this serves", with no rows behind them

Five properties across two databases, all describing the same fact — *why this row exists* — and
none of them measurable as populated:

| property | on | description says | measured |
|---|---|---|---|
| `Anchor` | Trajectory | "The root Goal this row serves" | v2 addition; **no population in evidence** |
| `Anchored` | Trajectory | *(no description in the snapshot)* | v2 addition; **no population in evidence** |
| `Chartered` | Trajectory | *(no description)* → Areas | v2 addition; **no population in evidence** |
| `Serves` | Trajectory | "The Profile Value this row serves … REQUIRED on a top-level Goal" | 17 of 1,071 [snapshot] |
| `Charter` | Areas | "A row with no Parent resolves its Anchor through here" | unmeasured |

**Reason.** One fact, five homes. This is the exact class the record already caught and fixed
once — `Systemic (channel: mind)` stated in prose against its own map
(`2026-11-12-the-round-2-execution.md:143-150`) — and the fix then was to delete the copy. The
glossary's own law: *"one fact, one owner, one direction of copy."*

**Action.** Keep `Serves` (the only one with a description that makes it a contract and a
population that is non-zero). Decide the resolver chain once — the description implies
row → `Anchor` → Goal → `Serves` → Profile Value → `Parent` → root Goal — and delete the
properties that are not on it. **Do not delete `Anchored` or `Chartered` until the view
enumeration (B0) clears them**, because a one-way relation's reader may be a rollup.

### R5 · `Trajectory.Metric` beside `Trajectory.Measures`

**Reason.** `Measures` is described as *"Goal only. The Logbook stream whose events measure this
goal … **Replaces the free-text Metric**. One stream."* `Metric` is the free text. Both are in
the live 39-property schema. Two fields, one fact, and the older record's `Metric` values
(`money:income`, `interaction:connection`, `system:milestone`) are a vocabulary that no
longer exists.

**Action.** Retire `Metric`. Verify no view filters or sorts on it (B0).

### R6 · `Logbook` properties already retired in the live workspace but still in the snapshots

`Subtype` · `Amount` · `Week Label` · `Month Label` · `Quarter Label` · `Evidences`.

**Reason.** Retirement is recorded as executed:
`2026-11-11-the-logbook-property-schema.md:312` (*"Retired: `Subtype`, `Amount`, `Week Label`,
`Month Label`, `Quarter Label`"*) and `2026-11-11-the-gap-closing-execution.md:172`
(*"`Evidences` is retired (0 rows, 0 readers)"*). The brief's 2026-11-16 property list confirms
it: 21 properties, none of the six.

**Why it is on this list anyway.** `_kernel/lifeos_schema.md` still shows 23 Logbook properties
including all six. Anyone reading the snapshots — as I did — will conclude they are live and
build against them. **Action: refresh `_kernel/lifeos_schema.md` or date-stamp it**, so the
oldest snapshot stops being readable as the current one. This is a documentation removal, not a
Notion one, and it costs nothing.

### R7 · `Profile.Context YAML`

**Reason.** A whole-document YAML blob stored inside a Notion rich-text property, on a database
whose other twelve properties say the same things in a form Notion can filter, sort, roll up and
formula over. A copy that no view can read and no query can check — the drift class again, in
its purest form. `Profile` also carries `Summary` and `Synthesis Notes` beside it: three text
stores for one row's meaning.

**Caveat.** `Context YAML` may be the input to an export path. Check `Skills.Path` /
the skill-bundle exporter before dropping it.

### R8 · Do not remove — recorded so nobody "fixes" them

Three properties look like removal candidates and are not:

| property | why it stays |
|---|---|
| `Logbook.Period` | *"the week label the weekly loop and the views use"* — the join between a row and a Cadence week. Load-bearing for C1 |
| `Logbook.Duration` | Non-zero on 5,981 rows; the only time measure the log has. The plan to rename it to `Span` waits on a view check, not on a deletion |
| `Atlas.Reconnect By` | Empty on 0 of 126 rows, which looks like a dead property and is the opposite: it is C7's entire input and the social axis's declared test. **The finding is that it is unwritten, not that it is unneeded** |
| `Cadence.Review Done` | 0 of 70 ticked. C1 is the thing that will tick it |

### R9 · The archived legacy tier — leave it archived

`State` (8) · `Days` (930) · `Weeks` (260) · `Months` (60) · `Quarters` (36) · `Years` (9),
all parented to the Archive page `410c18ce-5aab-8193-b58a-ee7d74409281`. Already handled. The
only action: do not let a new view or a new tool reference them, and note that `Days` (930 rows)
is a *second* daily surface beside the Logbook — a fork waiting to be re-opened by anyone who
finds it.

---

## 6 · The build order

The order is set by one rule: **build the centre that produces the missing input before the
centres that consume it, and build the unblocked ones while the blocked ones wait.**

```
  WAVE 0  (no Notion write; prerequisite for §5)
  B0  Enumerate every view in every data source.
      GET /v1/views?data_source_id=<ds>&page_size=100   [Notion-Version: 2026-03-11]
      → one file per database. Gates R1, R2, R4, R5 and every "verify no view uses it".

  WAVE 1  (unblocked; each builds a habit the later waves assume)
  1. C1  The Week Desk          ← produces the first attested reading in the system's history
  2. C6  The Deadweight Ledger  ← the only centre whose output is subtraction; funds the rest
  3. C3  The Commitment Board   ← fixes the 223-row lie that every other centre reads through

  WAVE 2  (unblocked, cheap, high signal)
  4. C9  The Substrate          ← 1,832 rows with no reading point; uses two dead properties
  5. C7  The Relationship Floor ← one property to write, and a view that currently returns ∅
  6. C8  The Measure Queue      ← build it thin; cut it if <5 Goals carry a Target

  WAVE 3  (blocked — build only when the dependency clears)
  7. C2  The Axis Board         ← needs 5→4 + sub-axes + lines (sibling A, §8)
  8. C4  The Cashflow Room      ← needs the ledger (sibling B, §8)
  9. C5  The ALM Room           ← needs the ledger + a home for a liability (sibling B, §8)
```

**Why C1 first, and not C2.** C2 is the centre the ratified frame is *about*, and it is
blocked on three things that are not mine. C1 is unblocked, costs one page and three linked
views, and it is the only centre that moves the system off a state it has been stuck in since
2026-11-12: eleven readings, no judgements, five axis Goals at `un-attested`, no `telos` row,
and **zero rows logged in the current week**. A dashboard over an empty week teaches nothing;
closing a week is what makes any dashboard worth reading.

**Why C6 second.** It is the only centre that is fully buildable from committed data (streams
with zero rows, dropped work, recurring expenses) *and* the only one whose output makes every
later period cheaper. It also creates the habit the whole architecture lacks: the operator
deciding to end something. A system that has never deleted anything will not sustain nine new
surfaces.

**Why C3 third.** Because C1's fourth block and C2's cards both read `Cycle` and `Axis`, and
both are lies today. Fixing the work graph before pointing dashboards at it is the difference
between a control centre and a mirror.

**What Wave 1 costs.** One page (C1), one page (C6), three re-scoped views (C3). No new
database. No new property on any database. That is the whole of the first deliverable, and it is
deliberately small enough to finish in a session.

---

## 7 · The falsifier

**This set of centres is wrong if any of these is observed.**

1. **A centre nobody opens.** Measurable without page-view telemetry: *a centre's primary
   property stays empty for three consecutive periods after the centre ships.* Concrete:
   `Direction` still unset on every reading three weeks after C1 ships · `Reconnect By` still
   empty 30 days after C7 ships · `Cycle` still unset on Active rows after two periods of C3 ·
   no stream restarted or retired after two periods of C6/C9. Notion does not expose view counts
   through the API I can reach, so this is the honest proxy: **the property the centre exists to
   write is the centre's own audit log.**

2. **Two centres produce the same action for the same row.** If C4 and C6 both say "cancel this
   subscription", they are one centre and the split was taxonomy, not variety. If C1 and C3 both
   prompt "give this row a Cycle", C3 is a view of C1 and not a centre.

3. **A decision no centre changes.** The sharpest one: **the Dropped count and the unused-stream
   count are unchanged two periods after C6 ships.** If the Deadweight Ledger produces a list
   that is never acted on, it is a guilt dashboard, and it should be deleted rather than
   improved — which is the same test the unified-logbook plan set for the weekly synthesis:
   *"The weekly synthesis does not change a decision → it is a dashboard, and the dimension it
   serves should be dropped rather than measured"*
   (`stage-diagnostics/docs/design/2026-11-11-the-unified-logbook-plan.md:222-223`).

4. **The loop costs more than ten minutes a week.** The plan's own falsifier, adopted here
   unchanged. If the Week Desk takes longer than that, C1 has too many blocks and the fix is to
   cut blocks, not to build more centres.

5. **The compression carries no information.** The foundation record's sharpest falsifier,
   which applies to this set directly: *if the output for one week is not distinguishable from
   the output for a different week with the same counts, the compression carries no information
   and the ladder is decoration.*

6. **A centre is built and the operator still cannot make its decision.** If, after C2 ships, the
   operator cannot say what rung he stands on for a given axis without opening the lens, the
   card is showing the wrong thing — a proposal without its evidence, or evidence without the
   proposal.

7. **The thesis leaks back into the structure.** If the operator finds himself opening three
   places to answer one axis's period — a healing page, an evolution page, a sophistication page —
   then the processes have become sections despite §3.0 Rule 1, and the set has to be re-cut by
   decision rather than by process. The observable: **a question the operator asks about a period
   that no single centre answers**, where the question names a process rather than a subject.

8. **A composition figure misleads because of its denominator.** If the operator reads "70% of
   the log is consumption" as a statement about his life rather than about his *classified*
   life, the denominator rule has failed and the number is doing harm. The observable: the same
   share quoted against 7,984 in one centre and 5,246 in another, with no denominator named.

**The single observable I would watch first.** `Synthesis.Direction` populated on ≥1 reading
within seven days of C1 shipping. It is the smallest possible signal, it is unambiguous, and it
is the first time the human half of this architecture will have ever run.

---

## 8 · What must be true that is not yet

### 8.1 On the operator

| # | dependency | blocks | status |
|---|---|---|---|
| 1 | **Ratify this set** — or strike centres from it. A centre built without ratification is the failure mode the foundation record names: *"an implementation refactor layered on an unratified foundation hardens whatever frame that foundation still carries"* | all | open |
| 2 | **Log something in W46.** Four days, zero rows at the last measurement; the verifier's third failure | C1, C9, everything | open |
| 3 | **Set a `Direction` on one reading.** Any of the eleven. This is the first real run of the publish path, whose four guards have never executed live | C1 → C2 | open |
| 4 | **Create the `telos` row** (in Profile, which owns Purpose > Vision > Value > Principle). The verifier names its absence; nothing can be ratified into it | C2, C3, C8 | open |
| 5 | **Write `Reconnect By`** on the Atlas rows that matter. Until then C7's main list is empty by construction, exactly as its view is today | C7 | open |
| 6 | **Rule on the 16 capturable-but-unused streams and the 17 deferred lines** | C6, C9 | open, and now entangled with the lines rebuild |
| 7 | **Confirm the scaffold**, or its replacement once the lines are rebuilt from the four axes | C2 | open |
| 8 | **Settle which store is authoritative** — Notion (7,984 rows) or the vault (6,869 entries) | any centre that reports a count | open since round 1 |
| 9 | **Grant a Notion session** (network + token). Every write in this document is blocked on it | all | blocked; `curl` → 000, `ntn whoami` → no token |

### 8.2 On the sibling agents

**Sibling A — the axis / sub-axis taxonomy.** This is the sibling whose output most changes what
I can build, so the dependencies are named individually. The sibling finished and its record is
`docs/design/2026-11-17-sub-axes-for-ratification.md`; what follows is what my set assumes from
it, and what breaks if an assumption is wrong.

| # | what I depend on | why a centre depends on it | if it changes |
|---|---|---|---|
| A1 | **The eleven cells stay the grid** — physical 3, immaterial 1, material 3, relational 4 | C2 renders one card per axis with its cells as rows; the table in §3.0 and the check in §3.12 are both keyed to these eleven names | any cell added, merged or renamed re-cuts C2's cards and §3.12; **the count nine does not change**, because cells are rows inside a card, not centres |
| A2 | **The thesis stays a lens** — three questions per centre, never three sections | §3.0 Rule 1 and §7 falsifier 7 | if the operator ratifies process-as-section, this document must be re-cut before it is built, not after |
| A3 | **The four axis Goal rows exist in Notion**, not only in the genome (`goal-pipeline/axes/AX-006-physical.md` exists as an untracked file; the Notion side is blocked) | C2 renders one card per axis. Five cards for four axes is a wrong board | C2 stays blocked; C1, C3, C6, C7, C9 do not |
| A4 | **`imm-field` stays one cell** | C2 prints one row, not five; inventing feeling/thought/motive sub-rows would pre-empt the operator's deferred partition | if the partition lands, C2's immaterial card gains rows and nothing else changes |
| A5 | **The physical axis has no sophistication cell**, and `phy-rhythm` carries the replacement instead | C9 is built to show a *named replacement with a date*, not a trend | if the operator names a sophistication cell, C9 gains a fourth question; its rhythm block still stands |
| A6 | **`rel-bonds` has no corpus line** | C7 cannot borrow a corpus metric and uses the `five_axes.md` test as its rubric (§C7) | if a companionship line is later named, C7 gains a real rubric and the yes/no question goes |
| A7 | **`rel-network` and `rel-standing` stay unservable** (no stream) | §3.12 prints them as unavailable; C7 names them as its limit | a stream for either converts an honest gap into a centre feature |
| A8 | **The five readings' keys are dimension-keyed, not axis-keyed** | C1's debt count (11 un-attested readings) assumes the 5→4 migration does not orphan them | if the migration orphans them, C1's opening number is wrong on day one — verify before building C1 |
| A9 | **The consumption block's denominator** — 3,692 rows = 46% of 7,984 but **70% of 5,246 classified** (2,738 rows carry no subcategory) | §3.0 Rule 3; C1's rollup block and C9's composition line both print shares | if the unclassified rows get subcategorised, the two numbers converge and the rule simplifies — until then, dividing by 7,984 understates every share by roughly a third |
| A10 | **The classification rule text stays the authority** (`_kernel/schema_articulation.json`) | every centre's "input" column names properties whose meaning is defined there | a change to `Streams.Dimension` or `Money Class` re-cuts C4 and C6 |

**Sibling B — the financial plan.**

| what I need | why a centre depends on it |
|---|---|
| The **ledger shape**: does an asset or a liability live as a Logbook row (`Money Class = balance`), an Atlas `Type = Account` row, or an Area? | C5 cannot be built without it, and I deliberately did not guess |
| The **ALM rules** — what mismatch is being managed, over what horizon | C5's transformation is undefined without them |
| Whether the **financial cluster** (`Paper Assets` 60 props, `Mutual Funds Analyzer` 50, `Real Estate Evaluator` 26, `Financial Strategies` 11, `Value Analyzer` 0, `Engagement Strategy` 0) survives, merges, or is retired | C4 and C5 both risk duplicating it. **If the sibling's plan already contains an expense-review surface, C6's money half must defer to it** — I would rather merge than ship two |
| Confirmation that **C4's surface is not already in their plan** | non-redundancy is a property of the pair of proposals, not of either alone |

### 8.3 On the environment

| what | why | how to settle it |
|---|---|---|
| **Network + token** | nothing can be written | `curl -s -o /dev/null -w "%{http_code}" https://api.notion.com/v1/users` must return `200`; `ntn login` |
| **A views-capable API version** | R1 and every "no view uses it" guard | `GET /v1/views?data_source_id=a1769af1-3ab6-4f77-bbd0-57f920c62311&page_size=100` with `Notion-Version: 2026-03-11`. `tools/v2_views.py:47` proves the shape; re-run it |
| **Whether a Cadence row exists for the current week** | C1's first block has no anchor without it | query Cadence where `Type = Week` and `Key` = the current ISO week. `_kernel/pages/Cadence.jsonl` has 31 Week rows for 70 periods [snapshot], and W38–W45 were rolled up while the weeks before W36 have no review surface at all |
| **`Due`'s population** | R3 depends on it | query Trajectory where `Due` is not empty |
| **`Current` / `Target` / `Measured On` population** | C8 may not be worth building | query Trajectory where `Type = Goal` |

---

## 9 · The one-paragraph version

Nine centres, not thirty, and **not three per axis**: the thesis's three processes are questions
each centre is asked, never sections inside it — so **a Week Desk** that puts one reading and one
`Direction` in front of the operator · **an Axis Board** that is the only place the four axes and
their eleven cells are visible, three questions per card · **a Commitment Board** that stops 223
rows from claiming `Active` while committed to nothing · **a Cashflow Room** and **an ALM Room**
that give the material objective a surface instead of a line of prose · **a Deadweight Ledger**
whose output is subtraction · **a Relationship Floor** that makes the social axis's own declared
test performable, and says plainly that it has no corpus line to stand on · **a Measure Queue**
that stops goals being unfalsifiable · **a Substrate** view that shows a rhythm *replaced* rather
than a trend, for the 1,832 body rows and the two dead cadence properties the schema already
promises a view for. Six are new, three re-scope what exists, none needs a new database, and the
first three are buildable today from properties that are already populated — because the binding
constraint on this system is not data and not machinery, it is that **the operator has never had
a page that asks him a question.**