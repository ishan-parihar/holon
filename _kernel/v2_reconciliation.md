# v1 (executed) vs v2 (the "Operational Schema" page) — reconciliation

Source: [Life-OS Re-architecture v2: Operational Schema](https://app.notion.com/p/collectiveinclusive/Life-OS-Re-architecture-v2-Operational-Schema-410c18ce5aab81ff8782eb32f70055e8)
(read via the signed-in browser — the page is **not shared with the LifeOS
integration**, so the API returns 404 for it)

v2 is *design only* ("No schema or row was changed in this pass") and was written
against the pre-migration state. The work executed under the v1 handoff has
already closed some of it and changed the shape of some of it.

---

## 0. The grounded inventory — v2's "6 databases, add a 7th" premise was wrong

v2 §4 decision 1 reads *"Add Areas as a 7th database"*. That count was taken
against a workspace that v1 had **already restructured**: the legacy tier
(State / Days / Weeks / Months / Quarters / Years) was parked under the Archive
page and left the live set. The real inventory, read from the page tree
(`tools/audit_databases.py` → `_kernel/db_inventory.json`):

### Live, mounted under the Life-OS toggle — 8 databases

| Database | Rows | Props | What it actually holds |
|---|---:|---:|---|
| Profile | 41 | 21 | identity, 19 Values, 19 **Area** rows, purpose/identity/vision |
| Trajectory | 1,071 | 27 | goals → projects → campaigns → tasks/content |
| Logbook | 7,984 | 21 | captures, one row per event |
| Synthesis | 797 | 15 | notes / insights / references (the knowledge store) |
| Context (→ **Atlas**) | 77 | 35 | 63 Person + 14 Community |
| Cadence | 70 | 10 | 31 weeks, 24 months, 12 quarters, 3 years |
| Activity Types | 14 | 7 | legacy habit taxonomy — **orphaned** |
| Community | 14 | 9 | legacy grouping — **its 14 rows are duplicated inside the Atlas** |

### Parked under the Archive page — 6 databases (still live, deliberately retired)

`State` (8) · `Days` (930) · `Weeks` (260) · `Months` (60) · `Quarters` (36) · `Years` (9)

### Adjacent, under the Datahouse page

`Knowledge Categories` (40) · `Notes Management` (275) · `People` (126) ·
`Goods & Services DB` (40) · `Documents DB` (13)

### Elsewhere in the workspace — not Life-OS, out of scope

`Anime Watch List` · `Real Estate Evaluator` · `Paper Assets` ·
`Mutual Funds Analyzer` · `Architecture Contacts` · `Roles and Designations` ·
`Engagement Strategy` · `Value Analyzer` · `Financial Strategies`

**So the counts are: 8 live Life-OS databases, 6 archived, 5 adjacent, 9
unrelated.** There was never a "6th database to add a 7th to": v1 retired six
databases *out* of the live set, which is exactly the subtraction v2's number
missed.

### Does an existing database already hold the Area dimension? **No.**

Every candidate was checked against its live schema and rows:

| Candidate | What it really is | Why it cannot host Areas |
|---|---|---|
| **Activity Types** | a habit taxonomy — Frequency, Duration (in hrs), target_per_week, Habit checkbox | it is the old vocabulary behind `Logbook.Type`, not a life dimension; no relation in or out of the new dialect (orphaned) |
| **Community** | a social-group list | its 14 rows are the same 14 names the Atlas now carries as Community rows, and it relates only to the Datahouse `People` DB — a duplicate, not a home for Areas |
| **Knowledge Categories** | a subject taxonomy (40 topics) | a topic ("Medical", "Legal System") is not a life domain, and it belongs to the Datahouse vault, not the operating system |
| **Cadence** | time — weeks, months, quarters, years | the *horizon* dimension, not the *domain* dimension; Areas would fight `Cycle` for the same rows |
| **Profile** | 19 rows with `Type = Area` | the Area dimension is already *in* Profile as rows, but a relation there cannot be restricted by Type, so the Area picker lists every identity row — v2's finding 5 |

**Conclusion:** v2's conclusion stands (a dedicated Areas database is the right
shape) but its *ordinal* does not. Once the two legacy vocabularies (Activity
Types, Community) are retired, the live core set is Profile, Trajectory, Logbook,
Synthesis, Atlas, Cadence = **6**, and Areas is the **7th** — the number v2
reached, by a different route. Before those retirements it would be the 9th
live Life-OS database, and the 15th database in the workspace.

---

## 1. v2's 12 findings, now

| # | v2 finding | Status after the executed work |
|---|---|---|
| 1 | Capture too heavy; Last 7 days returns 1 event | **OPEN** — needs the 3-speed capture contract, a "Needs enrichment" Logbook view, and Trajectory `Today` filtering on a due date |
| 2 | Identity lives in the wrong database | **FIXED** — 22 identity rows now live in Profile; `Serves` links 17 intent rows to Profile Values; the 22 Trajectory placeholders keep `Status=Dropped` and are being cleared of their Type |
| 3 | "Annual goal" is not a horizon | **DECIDED** — collapse `Annual-Goal` + `Quarterly-Goal` into `Goal` (44 rows), horizon read from `Cycle`; backfill where derivable, leave empty otherwise |
| 4 | Goals carry no context | **FIXED** — Summary, Key, Area, Owner, Serves, Priority now populated on every Trajectory row |
| 5 | Area is overloaded and polluted | **OPEN** — the 19 Areas are still inside Profile, mixing 5 domains / 8 ventures / 6 misfiled themes; no existing database can host them (see §0) |
| 6 | Daily views are not date-aware | **OPEN** — `Today` still filters `Status = Active` only; 395 rows carry `End Date` |
| 7 | Computed fields unreadable through the connector | **DECIDED** — retire `Context YAML` (4 DBs) and `Agent Card` (Atlas) |
| 8 | Duplicate and one-way links | **PARTLY FIXED** — 4 dead relations + the stray Context twin removed; reverse lenses still missing, `Atlas.Referenced In` still one-way, `Logbook.Source Project` not yet renamed `Project` |
| 9 | Provenance expressed three ways | **OPEN** — v2 wants `Trajectory.Key` = `writer:id`, `Logbook.Source`, `Synthesis.Source` |
| 10 | Atlas is a person-psychology schema | **DECIDED** — drop all 8 lens fields + the 5 empty removal fields (measured 0/63 Person rows for every one of them) |
| 11 | Synthesis is a document store | **OPEN** — `Status` is still the emoji lifecycle; `Capture Method`/`Date` unrenamed; `Drives` not created; `Priority` removal approved (45 values discarded) |
| 12 | Docs drift | **FIXED** — 6 database descriptions rewritten; stray Context twin deleted; the database is renamed **Context → Atlas** |

## 2. v2's 10 decisions, with live evidence and what was chosen

| # | Decision | Live evidence | Choice |
|---|---|---|---|
| 1 | Add Areas as a 7th database | 6,085 Area relations point at 19 Profile rows; 9 of those 19 have **zero** references; **no existing database can host them** (§0) | create it — with the corrected ordinal (7th live *after* the two legacy vocabularies are retired) |
| 2 | Move identity from Trajectory to Profile | **Done.** 22 rows copied; originals kept as `Dropped` placeholders with canonical `val-*` keys | done |
| 3 | Collapse Annual-Goal + Quarterly-Goal into `Goal` | 44 goal-like rows; 13 carry `Cycle`; 31 do not | **collapse, backfill `Cycle` where derivable** — quarter from `Q<n> <year>` in the title, year from `Year <n>` (Year 1 = 2026); ~10 goals with no horizon keep an empty `Cycle` and are listed for the Chair |
| 4 | Confirm the 19 → 13 Area mapping | the 6 misfiled themes are near-unreferenced: Capital & Leverage 0, Self-Mastery 0, Relational Ecosystem 0, Collective Development 0, Infrastructure Sovereignty 0, Strategic Intelligence 3 | **re-checked against the existing databases first**, then confirmed |
| 5 | State / Pattern lens fields in Profile | `Archetype Role`, `Complex`, `Drive Activation`, `Shadow Pattern` are **0/41** populated; there are **no** `Pattern` rows at all | **drop all 4** |
| 6 | Atlas lens fields | all 8 lens fields **0/63** Person rows; all 5 fields v2 lists for removal are also **0/63** | **drop all 13** |
| 7 | Computed fields | `Context YAML` on Profile/Trajectory/Synthesis/Atlas; `Agent Card` on Atlas; nothing in the stack reads them — formula/rollup outputs arrive as `formulaResult://` references | **retire both** |
| 8 | Name: Atlas or Context | the live database is titled **Context**; the v2 map calls it **Atlas**; the stray empty Context twin is now deleted | **rename Context → Atlas** |
| 9 | Merge Spawns and Revises into `Drives` | both were verified 0-populated and are already deleted; `Synthesis.Drives → Trajectory` still has to be **created** | to do |
| 10 | Notes Management duplicates Synthesis | 275 rows, **267 are exact title duplicates** of Synthesis rows; only **8 unique** | **the content gap is fixed first** — see §3 |

## 3. The Notes Management → Synthesis content gap (found 2026-11-06)

The Chair reported the move as *"only copied the page names not the page
content"*. The live state was worse than that, and the cause is now known:

* the migration was **run more than once** (2026-07-02 and again on 2026-07-03);
* it created **718** Synthesis rows for **275** Notes Management rows — 520 of
  them with **no body at all** — and wrote the body for only **55**;
* so 265 titles existed two to six times over, and the Notes Management content
  — up to 433,108 characters in one note — sat nowhere in Synthesis.

The fix, executed on 2026-11-06 (`tools/apply_notes_migration.py`):

1. every Notes Management row with content now has **one** canonical Synthesis
   row, with the body copied as **markdown** so headings, quotes, code fences
   and lists survive (the markdown endpoint reports `truncated: false` even at
   504 KB);
2. the **3** rows with no Synthesis counterpart at all were created;
3. **435** duplicate rows with no unique content were trashed — none of them was
   referenced by any row in any database (checked across every live and
   archived database before deleting);
4. **10** rows held back rather than deleted: they are earlier revisions of the
   same note, differing by one or two lines. Their body is untouched and their
   Summary now says which copy is canonical. They are listed in
   `_kernel/notes_migration_assignment.json` under `review`.

Two titles existed **twice in Notes Management itself** (`Fractured Realities…`),
so canonical rows are assigned one-to-one, never by title alone.

## 4. Where v2 and the executed work conflict

- **v2 removes `Profile.Logs` / `Work` / `Knowledge`.** Those are the **dual twins** of `Logbook.Area` / `Trajectory.Area` / `Synthesis.Area` — one relation under two names. Dropping the Profile side deletes the Area side and every value on it. This is exactly what happened during Phase 4 (6,085 values lost) and has been **restored and verified**: the Profile side was **renamed** instead of dropped — `Logbook Entries`, `Trajectory Items`, `Synthesis Notes` — and the verifier now proves each twin mirrors its source side exactly, page by page.
- **v2 removes `Synthesis.Priority`.** 45 rows carry P1–P4 values that will be lost. They were remapped in Phase 3 precisely so the scale could be retired cleanly; removing the property discards them. **Approved.**
- **v2 removes `Logbook.Content`** (875 rows populated) and `Trajectory.Description` (55 rows populated). Both are v2's "move to the page body" items — the body copy has to happen first, or the text is lost.
- **v2 wants `Profile.Type` as a single select** of identity types only. It is currently a multi-select, and 22 identity rows now depend on it.
- **v2's database count** — corrected in §0 above.

## 5. Execution order that respects the risk

- **E0 (done)** — v2's Phase A: descriptions, stray Context deleted, legacy properties and option scales removed.
- **E1 (done)** — restore the Area dimension lost to the Phase 4 regression; rename the Profile twins; assert the mirror in the verifier (61 checks green).
- **E2 (done)** — v2's Phase B, schema-first and reversible: create the **Areas** database and its seeds; point the four Area relations at it; create `Synthesis.Drives`; add `Atlas.Touch Every` / `Reconnect By`; rename `End Date → Due`, `Output URL → Link`, `Focus → Planned Work`; add `Trajectory.Goal`; add Synthesis status values `Raw / Distilled / Applied / Archived`; rename `Date → Captured`, `Capture Method → Source`; drop the `None` priority option and the `Account` / `Financial-Account` Atlas options; **drop the 17 lens fields**; **retire `Context YAML` and `Agent Card`**; **rename Context → Atlas**.
- **E3 (done)** — migrate the values: Area relations Profile → Areas; goal types → `Goal` with `Cycle` backfilled; Synthesis status + type; Atlas type; Logbook `Source Project → Project`; clear the 22 identity Trajectory types; **remove `Synthesis.Priority`**.
- **E4 (done, except `Trajectory.System`)** — remove what is now empty: the old Profile Area twins went with the Area relations; `Logbook.Content` (875 rows) and `Trajectory.Description` (55 rows) were moved into the page bodies first — every one of the 930 bodies was empty beforehand, so the text was copied, not duplicated — and then both columns were dropped. **`Trajectory.System` is deliberately kept**: 1,069 rows carry their writer in it (`forge` 398, `human` 416, `campaigns` 114, `compass` 94, and 47 venture-tagged), and v2's plan to move the writer into the Key prefix is a **Key reissue**, not a column drop.
- **E5 (done)** — views: `Today` now filters on Due, the identity-exclusion filters are gone, `Goals` and `Active by Area` point at the collapsed type, Logbook gained "Needs enrichment", Atlas gained "Reconnect By due", Profile's views were renamed to the types that survived (Values, Principles, Traits, Patterns), and the dead "Financial-Accounts" view became "Organizations".
- **E6 (done)** — the Agent Spec was rewritten for the v2 operating contract (seven databases, three speeds, key conventions, cold start, polling queues) and published; all seven database descriptions were rewritten to match; the Home page index now names the seven databases.

## 6. The execution record (2026-11-06 → 2026-11-07)

**What the workspace holds now** — seven live databases (Areas, Profile, Trajectory,
Logbook, Synthesis, Atlas, Cadence), nine retired databases parked under the
Archive page, and 9,935 migrated rows.

| | Before | After |
|---|---|---|
| Databases | 8 live (+6 archived) | **7 live** (+9 archived) |
| Area dimension | 19 rows in Profile | **13 rows in Areas** (5 domains, 8 ventures), 6 themes folded |
| Area relations | 6,085 → Profile | 6,085 → **Areas** (Trajectory 735, Logbook 5,350) |
| Trajectory types | 10 options incl. two goal types | **5 options**, horizon read from `Cycle` |
| Goals with a horizon | 13 | **33** (Cadence gained Year rows 2029–2037) |
| Atlas types | 5 incl. Account | **4**; 16 lens fields dropped, `Touch Every` added |
| Synthesis | 797 rows, 444 with no status | **365 rows**, all in the Raw/Distilled/Applied/Archived queue |
| Columns holding prose | Logbook.Content 875, Trajectory.Description 55 | **0** — both moved into page bodies |
| Notes Management | 275 rows, bodies never copied | **365 Synthesis rows carry the bodies**; source archived |

**Verification** — `tools/verify_final.py` re-reads the live workspace and
passes **79 checks** (`_kernel/verify_final.txt`): the seven databases, the Area
dimension and its 6,085 relations, every type ladder, the retired values, the
goal horizons, the synthesis queue, the nine parked databases, all seven
descriptions, 974 views scanned for filters that name a retired option, and a
sample of the moved bodies.

## 7. The documentation and the Skills database (2026-11-07)

The v2 page's correction is not enough on its own: an agent that lands on the workspace
needs the *architecture* and the *procedures* in one place, and both need to be checkable
against the live workspace.

**The Agent Spec page** was rewritten for that reader - eleven sections: the system in one
page, the shared dialect, the relations as the spine, the three speeds, the Skills
database, reading the system, writing the system, the API mechanics (with every trap that
cost data), the retirement map, the open items, and where the evidence lives.

**The Skills database** was created to hold the procedures - the architecture says what
the system is; a skill says what to do. Fourteen protocols, one row each, with the trigger
in a property and the steps in the body. `Skills.Domain -> Areas` carries the reverse
relation `Areas.Protocols`, so "which protocols serve this area of my life" is a click.

**A local skill package** (`~/.agents/skills/life-os-notion`) gives an agent the same
understanding without the workspace round trip: a lean SKILL.md, three references routed by
task, and two scripts - a paced client carrying the two safe operations (`rename_option`,
`repoint_relation`) and a read-only verifier.

**Verification** now covers eight databases: 89 checks green
(`_kernel/verify_final.txt`).

**What was deliberately not done**

- `Trajectory.System` was kept (see E4).
- `Profile.Type` stays a **multi-select**: every row carries exactly one value,
  so the single-select conversion is cosmetic, and Notion's conversion would
  need every row rewritten for no gain.
- The 11 Goals without a horizon were left empty rather than given an invented
  one. They are listed in `_kernel/goals_without_horizon.json` and in the Agent
  Spec.
- The 13 Areas stay `Draft` pending the Chair's confirmation of their names.
- **Areas is mounted under the Life-OS Home page, not the Life-OS toggle**:
  the API accepts only `page_id` or `workspace` as a database's parent, on
  create *and* on move, so a database cannot be mounted under a toggle by API.
  One drag in the Notion UI puts it beside the other six.
