---
status: proposed
date: 2026-11-18
description: "The Notion-side schematics derived from the canonical Life-OS model: the exact Logbook property set with its options and conditional logic, the line registry decision, the minimum view set per command centre with the decision each one serves, the dependency list, and what is refused. No Notion write is applied — the API was unreachable throughout."
tags: [life-os, notion, schematics, logbook, genre, lines, views, stage-diagnostics]
supersedes: []
derives-from: "2026-11-18-the-canonical-lifeos-model.md"
verified-by: "committed snapshots and local re-derivation only. The Notion API was unreachable this session, so nothing here is a live reading of the workspace. Every measured number below is labelled [snapshot] with its file, or [derived] with the script in Appendix A."
---

# The Life-OS schematics

2026-11-18. **Status: proposed — the operator ratifies the set, not the prose.** This record owns
one question: *what exactly gets built in Notion so the canonical model can run.* It does not own
the model (`2026-11-18-the-canonical-lifeos-model.md`, canonical) and it does not re-open the axes,
the lines or the genres. Where this document disagrees with the canonical one, it says so in §6
rather than diverging silently.

**Three rules this document is built under.**

1. **The capture budget is a hard constraint, not an aspiration.** The canonical §7.1 grants
   exactly **one required new operator choice** (Genre). Every property below is checked against
   that: either it is parsed, or optional, or derived by formula. §1.4 is the audit.
2. **Every view names its decision or it is not built.** The workspace's 942 Logbook views
   [snapshot: `_kernel/views_detail.txt`] are the failure mode this section exists to prevent — a
   view with no consumer is not a small cost, it is the reason five property retirements have been
   deferred for a year (`2026-11-17-command-centres.md` §5 R1). Each view in §3 carries the
   decision it supports and the question it answers; §3.3 lists the candidates I rejected.
3. **Nothing is deleted.** Every change is additive. Where a new property makes an old one
   redundant, the old one is named as superseded and archived, not removed. Two supersessions are
   proposed in §1.6; neither is executed here.

**The measured baseline every count below is stated against.**

| fact | value | source |
|---|---|---|
| Logbook rows | **7,984** | [snapshot] `_kernel/db_inventory.json` |
| rows with no subcategory (Stream empty) | **2,738** | the brief's live measurement, 2026-11-16 |
| rows with no `Stream` at all in the snapshot | 7,984 of 7,984 | [snapshot] `_kernel/streams/logbook_rows.json` — the snapshot predates the backfill |
| rows by Type | Activity 5,796 · Money 997 · Interaction 399 · **Mind 377** · Diet 290 · System 122 · Work 2 · Body 1 | [derived] Appendix A.1 |
| Logbook views | **942** | [snapshot] `_kernel/views_detail.txt` |
| Trajectory / Atlas / Synthesis / Profile / Cadence views | 10 / 6 / 5 / 5 / 3 | [snapshot] same |
| streams and their row counts | 41 declared; `Meditation` 248 · `Sleep` 610 · `Reels` 611 · `Expense` 744 · `Transfer` 181 · `Income` 71 · `Runway snapshot` 1 | [snapshot] `stage-diagnostics/_kernel/streams_snapshot.json` |
| money rows | Expense 744 · Transfer 181 · Income 71 · Runway snapshot 1 = **997** | [snapshot] same |
| Corpus `Stage Lines` database | **48 rows, verifier-locked** | [snapshot] `stage-diagnostics/_kernel/stage_library_dbs.json` |

---

## 1 · Property changes to the Logbook

### 1.1 The six, exactly

Six new properties. Not one more is required by the canonical model. Names are the canonical's own
(§7.3) and are **frozen on creation** — an option rename is a schema edit that silently empties
every view filtering on the old name, which is the entire reason `tools/fix_views.py` exists
(`fix_views.py:1-14`: retired option names left views "silently empty (equals) or silently changed
meaning (does_not_equal)"). Choose the strings once.

| # | name | Notion type | exact options / target | who sets it | conditional on |
|---|---|---|---|---|---|
| 1 | **`Axis`** | multi_select | `A1 physical` · `A2 subjective` · `A3 relational` · `A4 material` — **4 options, no A5** | parsed | always (never empty) |
| 2 | **`Genre`** | select | `review` · `practice` · `dream` · `relapse` — **4 options** | **operator**, or inherited (§1.5, AM-1) | `Type` = `Mind` only |
| 3 | **`Genre Scope`** | select | `episode` · `day` — **2 options** | parsed | `Genre` = `review` only |
| 4 | **`Practice Form`** | select | `state` · `intention` — **2 options** | parsed | `Genre` = `practice` only |
| 5 | **`Lesson Domain`** | relation → **Lines** (§2) | one row | operator, optional | any row, any genre |
| 6 | **`Drive`** | select | `eros-agency` · `eros-communion` · `agape-agency` · `agape-communion` — **4 options** | parsed | `Type` = `Mind` and `Genre` ≠ `dream` |

**A5 is deliberately absent from `Axis`.** The canonical §1 is explicit: *"A5 is read as a slope,
never as a level"* and *"A5 cannot be a fifth quadrant because no cell remains."* A row that could
carry `A5` would be a row claiming a level on the vertical, which is precisely the category error
the canonical forbids. A5 has no per-row representation at all — see §5, refusal R1.

### 1.2 The conditional logic, exactly

Notion cannot express "required if". There is no conditional-required field, and a select cannot be
made to hide itself based on another property's value. So each conditional below is stated as the
**invariant a checker enforces**, plus the **surface behaviour** that makes it cheap for the human.
The gate is `Status`, not Notion.

| # | condition | invariant the checker enforces | surface behaviour |
|---|---|---|---|
| C1 | `Type` ≠ `Mind` | `Genre` **must be empty** | the `Capture` form hides `Genre`; the row is filed without it |
| C2 | `Type` = `Mind` and `Stream` is empty | `Genre` **must be set** before `Status` may reach `Filed` | `Genre` is the first field on the `Capture` form; the row stays in `Parse queue` |
| C3 | `Type` = `Mind` and `Stream` is set | `Genre` **must equal** the stream's declared genre (AM-1) or be empty if AM-1 is rejected | form hides `Genre` and shows the inherited value read-only |
| C4 | `Genre` ≠ `review` | `Genre Scope` **must be empty** | field not shown |
| C5 | `Genre` = `review` | `Genre Scope` ∈ {`episode`, `day`} before `Filed`; empty is legal and means **unreadable for A2**, never guessed | shown with both options, no default |
| C6 | `Genre` ≠ `practice` | `Practice Form` **must be empty** | field not shown |
| C7 | `Genre` = `practice` | `Practice Form` ∈ {`state`, `intention`} before `Filed`; empty is legal and means unreadable | shown with both options, no default |
| C8 | any row | `Drive` **must be empty** unless `Type` = `Mind` **and** `Genre` ≠ `dream` | shown only on review / practice / relapse rows |
| C9 | any row | `Axis` is **never empty** and never contains `A5` | not shown; parsed |

**Why C5 and C7 allow empty rather than defaulting.** The canonical §4.2's failure mode is a
morning plan scored as an attainment. Defaulting `Practice Form` to `state` would reproduce that
failure silently at scale; defaulting to `intention` would under-report attainment. An empty value
is the only honest state, and §3's `Missing genre` view plus the check L4/L5 make the backlog
visible rather than invisible. **The same rule the canonical states as "uninstrumented is not
zero" (§3.1 rule 2), applied to a property instead of a line.**

**Why C1 matters more than it looks.** 7,607 of 7,984 rows (95.3%) are not `Mind` [derived:
7,984 − 377]. If `Genre` were shown on every row, the operator's one required choice would become
a required choice on 95% of rows that have no genre — the tax the canonical §7.1 exists to prevent,
reintroduced through the back door. C1 is what makes §7.1 true.

### 1.3 The one derived addition: `This Week`

One further property, a **formula**, added because every "this week" view would otherwise be wrong.

| name | Notion type | expression | why it is not a 7th choice |
|---|---|---|---|
| **`This Week`** | formula → checkbox | `formatDate(prop("Date"), "GGGG-[W]WW") == formatDate(now(), "GGGG-[W]WW")` | a formula is not an operator decision and not a parsed value; it costs nothing at capture |

**Why it is needed.** `Logbook.Period` already computes the ISO week key [snapshot:
`stage-diagnostics/_kernel/schema_articulation.json`, `Period`], but a **view filter cannot compare
a formula to the current week** — Notion's relative date options are rolling (`past_week`), not
calendar-aligned. A rolling 7-day window and `Period` disagree at every week boundary, so the
"this week's evidence" surface would silently include last week's Sunday and exclude this week's
Monday. This is the same shape as `Trajectory.This Week` [snapshot: `_kernel/lifeos_schema.md`,
formula `vFPL`], which already exists for exactly this reason; the Logbook simply never got one.

### 1.4 The capture-budget audit

The canonical §7.1 grants one required new operator choice. Checked property by property:

| property | operator decision at capture? | why it is inside the budget |
|---|---|---|
| `Axis` | **no** | parsed; and already 100% derivable from `Type` via `Dimension` (Appendix A.1) |
| `Genre` | **yes — the one** | required only on `Type` = `Mind` rows with no stream: **~127 rows in the whole 7,984-row log** [derived: 377 Mind rows − 250 in a Mind stream] |
| `Genre Scope` | no | parsed; may legitimately stay empty |
| `Practice Form` | no | parsed; may legitimately stay empty |
| `Lesson Domain` | optional | explicitly optional in §7.1; costs nothing if unused |
| `Drive` | no | parsed; empty until a drive parser exists (§6.4) |
| `This Week` | no | formula |

**Verdict: no violation of canonical §7.1.** The design makes exactly **one** field required, on
exactly the rows that have a genre, and on **1.6%** of the log (127 / 7,984). If AM-1 (§1.5) is
ratified, even that falls to zero for streamed rows and the capture budget is *undershot*, not
merely respected.

### 1.5 AM-1 — a proposed amendment: genre is inherited from the stream when the stream fixes it

**This is my one substantive departure from the canonical, and it needs the operator's
ratification.** I am not applying it; §3 and §1.2 are written so they work either way.

**The problem, measured.** The canonical treats `Genre` (a parse plan, §4) and `Stream` (a filing
kind, `schema_articulation.json`) as orthogonal. In fact they **collide on exactly the rows that
have a genre**:

| stream | `Type` | rows [snapshot] | the genre it implies |
|---|---|---|---|
| `Meditation` | Mind | **248** | `practice` |
| `Dream` | Mind | **2** | `dream` |
| `Reflection` | Mind | **0** | `review` |
| `Mood` | Mind | 0 (Draft) | — |
| **total Mind rows in a Mind stream** | | **250 of 377** | |

So for **66% of the subjective log**, the genre is already determined by a field the operator set
at filing. Making the operator choose it again creates two homes for one fact that can disagree —
and the disagreement is not cosmetic: a `Meditation` row marked `Genre = practice` +
`Practice Form = state` reads as an attainment, while the same row with `intention` reads as a
promise. Canonical §4.2's exact failure mode, reachable through a dropdown.

**The proposal.**

| change | where | effect |
|---|---|---|
| add `Default Genre` (select, same 4 options, **plus empty**) | **Streams**, not Logbook | the stream declares the genre its events carry |
| populate it on the three Mind streams | data | `Meditation`→`practice`, `Dream`→`dream`, `Reflection`→`review` |
| `Genre` on Logbook becomes required **only** when `Type` = `Mind` **and** `Stream` is empty | §1.2 C2/C3 | the operator's one choice survives only where nothing else can make it |
| `Capture` form shows `Genre` read-only with the inherited value when a stream is set | surface | the operator sees what will be used and can override |

**What it costs.** One property on Streams (not Logbook), one data fill on three rows, and a
conditional in the `Capture` form that Notion can only partly express (the field can be shown
read-only; it cannot be hidden by a stream's value). **What it buys:** the genre cannot disagree
with the stream on 250 rows, and the required-choice count drops from ~127 to ~127 minus however
many of those are unstreamed.

**If the operator rejects AM-1:** §1.2 C3 becomes "`Genre` is an operator choice on every `Type` =
`Mind` row", `Streams.Default Genre` is not created, and everything else in this document stands
unchanged. The cost of rejection is one extra dropdown choice on Mind rows and a standing
possibility of genre/stream disagreement that check L2b (§4) reports monthly.

### 1.6 What each new property supersedes

Nothing is deleted (canonical R7). Two supersessions are recorded here; neither is executed.

| new | supersedes | status of the old | note |
|---|---|---|---|
| `Axis` | nothing directly — but it makes `Dimension` a **filing** fact rather than a reading | `Dimension` stays, unchanged, and remains the fallback that makes `Axis` 100% derivable | `Axis` and `Dimension` are **not** the same fact: `Dimension` has 6 values (filing bins), `Axis` has 4 (reading quadrants). AD-006 is explicit: *"the axis merge does not touch the capture surface."* Anyone who maps them 1:1 has made an error |
| `Lesson Domain` | the **`lesson` genre** proposed in `2026-11-18-genre-and-the-operational-model.md` §3 and withdrawn in `2026-11-18-the-drive-layer.md` §4 | already withdrawn on paper; nothing in Notion was ever built | recorded so nobody re-adds a fifth genre |
| `Lines` database (§2) | `Trajectory.Stage Line` (rich_text) | **proposed for archive once `Lines` exists and no view reads `Stage Line`** | `Stage Line` holds corpus vocabulary ("cognitive, emotional-interpersonal"); the canonical §3 lines are a different set. Two homes for "which line does this measure" is the drift class. Verify with the view enumeration (B0) before archiving — a one-way relation's reader may be a rollup |

**One trap to name, because it looks like a retirement and is not:** `Logbook.Dimension` is a
formula over `Type` and `Axis` is a parsed multi-select over the same rows. They will appear to be
duplicates. They are not — `Dimension` answers *where a row was filed*, `Axis` answers *which
reading it enters*. Retiring either breaks the other's derivation. Do not "fix" this.

---

## 2 · The line registry

### 2.1 The decision

**A new database, `Lines`, holding one row per line.** This is tier (d) and is justified below.

### 2.2 The candidates, with the tradeoff

| option | what it is | what it costs | verdict |
|---|---|---|---|
| **(a) a select on Logbook** | `Lesson Domain` becomes a 15-option select | option lists are **global**: a new line is a schema edit that rewrites a live property, and per `fix_views.py` every rename risks silently emptying views · **a select cannot be a relation target**, so no rollup from events to a line is possible · a line's stage has nowhere to live (a line's `Current Stage` is not a property of any one row) · 15 strings duplicated into every row's filter | **rejected** |
| **(b) rows in an existing table** | the corpus's `Stage Lines` database (`08a4c77d-9153-4251-83e3-e5ae55d1e16c`, 48 rows) | **verifier-locked**: `verify_stage_library.py` asserts *"every corpus key is present and **nothing extra**"*, so 15 added rows **fail the guard** · the corpus owns that database (`stage_library_sync.py` is its only writer, at a pinned commit) · the 48 KosmOS lines are explicitly **not inherited** (canonical §3.2, AD-006: *"not inherited from the corpus's 48"*) · mixing two owners in one table violates one-writer-per-database | **rejected** |
| **(c) rows in `Areas` or `Profile`** | reuse a people/areas table | `Areas` = life domains and ventures; `Profile` = the identity ladder and *"Trait absorbs Capacity and Asset"* — a line **is** a capacity, so `Profile` has a plausible claim and would silently conflate identity with capacity · both are read by other centres | **rejected** |
| **(d) a new database `Lines`** | 15 rows, own schema, own views | one more database (the workspace already has 4 corpus DBs, so the count is not the objection); a name collision risk with `Stage Lines` | **chosen** |

**The justification, in one paragraph.** A relation needs a target, and the canonical makes
`Lesson Domain` a relation (§7.3) — so a select is not merely inferior, it is **non-conformant**.
Beyond that, a line is required to carry per-line state that no event row can carry: its axis, its
current rung, its next rung, its reading state, and the disjoint evidence rule that names which
streams feed it and which subtract from it (canonical §3.1 rule 1, §7.2). The only existing table
that could hold those rows is verifier-locked to a *different* 48-line taxonomy owned by an
external corpus. So the tier-(d) trigger is met on both counts: no existing table can hold the
rows without breaking another owner's contract, and a select cannot hold them at all.

**Naming, to avoid the collision:** the database is titled **`Lines`**; its `Key` prefix is
`lifeos-line-`. The corpus's is `Stage Lines` with keys `line-<slug>`. Distinct title, distinct
key namespace, and `verify_stage_library.py` continues to pass because it only reads its own four
data sources.

### 2.3 The `Lines` schema

15 rows (§6.1 for why 15 and not 14). Eleven properties:

| property | type | values / target | who sets it | note |
|---|---|---|---|---|
| `Name` | title | `Vitality` … `Operations` | operator | one row per line, created once |
| `Key` | rich_text | `lifeos-line-vitality` … | operator | stable; the upsert key |
| `Axis` | select | `A1 physical` · `A2 subjective` · `A3 relational` · `A4 material` | operator | **same 4 strings as `Logbook.Axis`** — frozen together |
| `Definition` | rich_text | the canonical §3 one-liner | operator | e.g. *"usable energy"* |
| `Reads From` | relation → **Streams** | one or more | operator | the disjoint evidence rule, declared per line |
| `Subtracts` | relation → **Streams** | zero or more | operator | `attention` only: capture streams are the subtractor (§3.1 rule 3) |
| `Current Stage` | number | 1–17, empty = un-attested | **parsed, then human-confirmed** | never written by a tool without confirmation (the lens law) |
| `Next Rung` | number | 1–17 | operator | mirrors `Trajectory.Next Rung` |
| `Reading State` | select | `un-attested` · `proposed` · `confirmed` · `stale` | parsed → operator | same 4 values as `Trajectory.Reading State`, deliberately |
| `Last Read` | date | — | parsed | drives the `Line readings` view |
| `Status` | select | `Draft` · `Active` · `Retired` | operator | `Retired` = superseded, kept for history |

**Why `Axis` is a select here and a multi-select on Logbook.** A line belongs to exactly one axis —
that is what makes the axis a *reading* over several lines. A row may touch several axes. Same
vocabulary, different cardinality, and that difference is the model, not an inconsistency.

**`Current Stage` on `Lines`, not on `Logbook`.** The canonical §6 makes the diagnostic unit
*(quadrant × drive × line) at a stage* — a per-line-per-period reading, not a per-row property.
Putting a stage on a row would produce 7,984 stage claims and re-create the "every row is a
trajectory row" failure the red-team already caught (canonical §3.2, `self-revision` cut). The
per-period reading series belongs in `Synthesis` (§3, view V7); `Lines.Current Stage` is the latest
value, and `Reading State` says whether it is attested.

### 2.4 The 15 rows, verbatim

| # | `Name` | `Key` | `Axis` |
|---|---|---|---|
| 1 | Vitality | `lifeos-line-vitality` | A1 physical |
| 2 | Form | `lifeos-line-form` | A1 physical |
| 3 | Rest | `lifeos-line-rest` | A1 physical |
| 4 | Attention | `lifeos-line-attention` | A2 subjective |
| 5 | Emotion | `lifeos-line-emotion` | A2 subjective |
| 6 | Cognition | `lifeos-line-cognition` | A2 subjective |
| 7 | Conation | `lifeos-line-conation` | A2 subjective |
| 8 | Meaning | `lifeos-line-meaning` | A2 subjective |
| 9 | Bond | `lifeos-line-bond` | A3 relational |
| 10 | Community | `lifeos-line-community` | A3 relational |
| 11 | Audience | `lifeos-line-audience` | A3 relational |
| 12 | Craft | `lifeos-line-craft` | A4 material |
| 13 | Earning | `lifeos-line-earning` | A4 material |
| 14 | Stewardship | `lifeos-line-stewardship` | A4 material |
| 15 | Operations | `lifeos-line-operations` | A4 material |

**No A5 row.** A5 is the slope over these four axes' series; a row for it would be a level where
the model says there is only a relation between levels.

---

## 3 · Views per command centre

### 3.0 The centres, and the rule

The canonical §7 names the loop: **capture → parse → store → synthesise → read → act**. Six
stages, not nine — the nine centres of `2026-11-17-command-centres.md` are *pages* that group
views, and this document does not re-open that set. What follows is the **minimum view set** that
makes each of the six stages operable, one or two views per stage where a decision exists.

**The rule, stated so it can be applied to a candidate I have not thought of:** *a view is built
iff naming it changes what the operator does next, and no existing view already produces that
change.* A view whose removal breaks no decision is not built (§3.3 lists eight I rejected on this
rule).

### 3.1 The ten views

Filters are given as the Notion filter object; property names resolve to ids at build time via
`GET /v1/data_sources/<ds>` (the pattern in `fix_views.py:prop_ids`, which indexes both the
URL-encoded id the schema reports and the decoded form a filter uses — a trap worth keeping).

---

**V1 · `Capture`** — centre: **capture** · Logbook · type `form`

| | |
|---|---|
| filter | none (a form has no filter) |
| sort | n/a |
| properties shown, in order | `Name` · `Date` · `Type` · `Stream` · **`Genre`** · `Lesson Domain` · `Value` · `Unit` · `Access` |
| `Genre` | **required**, first after `Stream` |
| decision | *"what is this row, and — if it is a subjective row — which parse plan applies?"* |

Re-targets the existing `Quick capture` form [snapshot: `_kernel/views_detail.txt`,
`40fc18ce-…-81f9-8c2d`]. One form, not two: Notion cannot hide `Genre` by `Type`, so the field is
shown always and the operator rule (C1: leave it empty unless `Type` = `Mind`) is written into the
form's own description. **A second journal-only form was considered and rejected** — two capture
surfaces is how the 942-view pile starts, and the cost of one always-visible optional field is one
glance.

---

**V2 · `Parse queue`** — centre: **parse** · Logbook · type `table`

| | |
|---|---|
| filter | `{"property":"Status","status":{"equals":"Captured"}}` |
| sort | `Date` ascending (oldest first) |
| properties shown | `Name` · `Date` · `Type` · `Stream` · `Genre` · `Summary` · `Key` |
| decision | *"which row does the parser take next, and is the backlog growing or shrinking?"* |

Oldest-first deliberately: a queue sorted newest-first is never drained. **Measured: 7,898 of
7,984 rows are `Captured`** [snapshot: `2026-11-17-command-centres.md` §1], so this view starts as
the largest single worklist in the workspace — which is the honest state, not a reason to hide it.

---

**V3 · `Missing genre`** — centre: **parse** · Logbook · type `table`

| | |
|---|---|
| filter | `{"and":[{"property":"Type","select":{"equals":"Mind"}},{"property":"Genre","select":{"is_empty":true}}]}` |
| sort | `Date` descending |
| properties shown | `Name` · `Date` · `Stream` · `Summary` · `Access` |
| decision | *"which subjective rows are invisible to A2's readings, and does the operator owe a genre choice?"* |

**This is the view that makes C2 enforceable.** Without it, "Genre is required on Mind rows" is a
prose rule with no worklist. **Measured starting size: 377 Mind rows, of which ~250 sit in a
stream that can supply the genre** (AM-1) — so the true operator worklist is ~127 rows, and this
view shows the whole 377 until AM-1 lands.

---

**V4 · `Sign defects`** — centre: **store** · Logbook · type `table`

| | |
|---|---|
| filter | `{"or":[{"and":[{"property":"Stream","relation":{"equals":"<Income page id>"}},{"property":"Value","number":{"less_than":0}}]},{"and":[{"property":"Stream","relation":{"equals":"<Expense page id>"}},{"property":"Value","number":{"greater_than":0}}]}]}` |
| sort | `Value` descending |
| properties shown | `Name` · `Date` · `Stream` · `Value` · `Unit` · `Summary` |
| decision | *"which rows misstate money in and money out, and therefore which figures are wrong until they are fixed?"* |

**Twelve rows, one number.** Measured [snapshot: `2026-11-17-the-financial-subsystem.md` §2.2]:
11 expense rows carry **+27,259.00** and 1 income row carries **−1,700.00**, because the migration
read `Value` from the title tail. Reported money-in and money-out are therefore **nets**, and the
all-time net understates the drain by exactly **25,559.00**. The guard already exists —
`tools/verify_trajectory.py:347` calls `lifeos_rules.sign_ok` — and the guard's failure *is* this
view's contents. **Nothing downstream (earning, stewardship, the ALM room) is readable until this
view is empty.**

*Maintenance seam, stated:* a view cannot filter on a relation's property, so this view names the
two streams instead of reading `Money Class`. `Streams.Money Class` remains the authority
(`lifeos_rules.sign_ok`); the view is a projection of it. **A new money stream must be added to
this filter by hand**, and the guard is the thing that catches the omission.

---

**V5 · `Value without unit`** — centre: **store** · Logbook · type `table`

| | |
|---|---|
| filter | `{"and":[{"property":"Value","number":{"is_not_empty":true}},{"property":"Unit","select":{"is_empty":true}}]}` |
| sort | `Date` descending |
| properties shown | `Name` · `Date` · `Stream` · `Value` · `Summary` |
| decision | *"which stored numbers can be neither summed nor counted, and are therefore unusable in any reading?"* |

A number with no unit is not a small number — it is an unsummable one, and the canonical's whole
stock/flow discipline (L5) rests on the unit. Cheap, bounded, and it is the only place this class
of defect is visible.

---

**V6 · `This week`** — centre: **synthesise** · Logbook · type `table`

| | |
|---|---|
| filter | `{"property":"This Week","checkbox":{"equals":true}}` |
| sort | `Date` descending, then `Type` |
| properties shown | `Name` · `Date` · `Type` · `Stream` · `Genre` · `Axis` · `Value` · `Unit` · `Involves` |
| decision | *"what did this ISO week actually contain, before I judge it?"* |

Replaces the two duplicate `Last 7 days` views [snapshot: `_kernel/views_detail.txt`], which are a
rolling window and disagree with `Period` at every boundary. **The whole synthesis step begins by
looking at one true week**; without this view the operator judges a window whose edges move.

---

**V7 · `Readings without Direction`** — centre: **synthesise / read** · Synthesis · type `table`

| | |
|---|---|
| filter | `{"and":[{"property":"Type","select":{"equals":"Weekly reading"}},{"property":"Direction","select":{"is_empty":true}}]}` |
| sort | `Captured` descending |
| properties shown | `Name` · `Captured` · `Summary` · `Drawn From` · `Direction` |
| decision | *"which reading is un-attested, i.e. which judgement is the operator withholding?"* |

**Measured: 0 of 11 readings carry a `Direction`**, and `2026-11-17-command-centres.md` §4 ranks
this **G1, "highest"** — *"the loop's only human gate."* No Notion schema work is needed for this
view beyond confirming `Synthesis.Type` offers `Weekly reading` and `Direction` exists [the
2026-11-16 brief confirms both; every snapshot predates them]. This is the single highest-value
view in the set and it costs one `POST /v1/views`.

---

**V8 · `Line readings`** — centre: **read** · **Lines** · type `table`

| | |
|---|---|
| filter | `{"property":"Status","select":{"does_not_equal":"Retired"}}` |
| sort | `Reading State` ascending (`un-attested` first), then `Axis` |
| properties shown | `Name` · `Axis` · `Current Stage` · `Next Rung` · `Reading State` · `Last Read` · `Reads From` · `Subtracts` |
| decision | *"where does each line stand, and which lines are unreadable rather than low?"* |

The read centre's whole surface. `un-attested` sorts first so the honest gaps are the top of the
list rather than a footnote. This is the only view on the new database and it is justified: the
canonical's read step is per line, and there is no other place a per-line stage can be seen.

---

**V9 · `Committed this cycle`** — centre: **act** · Trajectory · type `table`

| | |
|---|---|
| filter | `{"and":[{"property":"Status","select":{"equals":"Active"}},{"property":"Cycle","relation":{"is_empty":false}}]}` |
| sort | `Priority` ascending (P1 first), then `Due` ascending |
| properties shown | `Name` · `Type` · `Area` · `Cycle` · `Due` · `Current` · `Target` · `Unit` · `Owner` |
| decision | *"what am I actually committed to this period, and which commitment has no number?"* |

**Replaces `Today` and `Due this week`**, which filter on `Due` — a property the command-centres
record measured as **set on 0 of 1,071 rows** [snapshot]. Caveat carried forward from that record:
verify `Due`'s population before retiring either; if `Due` is populated, the item is void and the
views stay. The real distortion this view surfaces is the 223 `Active` rows with no period.

---

**V10 · `Review due`** — centre: **act** · Cadence · type `table`

| | |
|---|---|
| filter | `{"and":[{"property":"Type","select":{"equals":"Week"}},{"property":"Review Done","checkbox":{"equals":false}},{"property":"Dates","date":{"on_or_before":"today"}}]}` |
| sort | `Dates` descending |
| properties shown | `Name` · `Dates` · `Summary` · `Review Done` |
| decision | *"which week is still open, i.e. which week do I close next?"* |

**Measured: 0 of 70 Cadence rows have `Review Done` ticked** [snapshot]. This view is the thing
that will tick it. It retires both `Review due` duplicates [snapshot: `_kernel/views_detail.txt`].

---

### 3.2 What the ten retire

| retired | replaced by | why |
|---|---|---|
| `Logbook: Last 7 days` ×2 | **V6** | rolling window vs the true ISO week; two copies, one filter |
| `Trajectory: Today`, `Due this week` | **V9** | filter on a property set on 0 rows (verify first) |
| `Cadence: Review due` ×2 | **V10** | two views, one filter, one operator |
| `Quick capture` (form) | **V1** | retargeted, not replaced |

Four duplicate pairs collapse into four views. That is 6 views removed for 10 added — and the 10
each name a decision, which is the part that matters. **The 942 Logbook views are not touched
here.** Their enumeration is build task **B0** in `2026-11-17-command-centres.md` §6 and it gates
every "retire this property" decision in that record; this document adds ten views to a database
that already has 942 and therefore *depends* on B0 landing first (§4).

### 3.3 Rejected views, with the reason

Each of these was a plausible candidate. Each is rejected by the rule in §3.0.

| candidate | why it is not built |
|---|---|
| `A5 slope` | **there is nothing to compute it from.** No per-axis-per-week numeric series exists in Notion: the rollup writes markdown into a Cadence page body (`weekly_dimension_rollup.py`), and a page body cannot be queried. A view over an uncomputable slope is a view with no decision. A5 needs a numeric substrate first (§6.5) |
| `Lines: unreadable` | duplicates `V8`'s `Reading State` sort. A second view over the same 15 rows so one column can be a filter is the 942 failure in miniature |
| `Readings: this week` | duplicates `V7` with a date window. A narrower date filter is something the operator applies, not a view |
| `Lessons: last 90 days` | duplicates `V3`/`V7`; and `Lesson Domain`'s usage rate is a **falsifier** (canonical F6) measured by a monthly count, not by a view |
| `Streams: Active` | a picker. Notion's relation dropdown already is the picker, and it is better at it |
| `Money: per stream` | the per-stream statement is the financial subsystem's tool output (`2026-11-17-the-financial-subsystem.md` §8 step 5), not a view. A view cannot do the stock/flow split |
| `Logbook: all rows` | the default table already is this view. The workspace has 942 views partly because someone built it |
| `Trajectory: axis Goals by rung` | duplicates `V8` for the four axes and adds no decision the lines view does not already carry |

---

## 4 · What must be true before this can be built

Ordered by what blocks what. **Nothing in this section is done.**

### 4.1 Blocked on the API returning

Every Notion write. Measured this session: `curl https://api.notion.com/v1/users` → `000`.
Nothing below is applied.

| # | prerequisite | blocks | note |
|---|---|---|---|
| A1 | **Two API versions in one build.** Views require `Notion-Version: 2026-03-11` (`tools/fix_views.py`, `tools/v2_views.py`, `tools/phaseD_views.py`); data-source and database writes use the client default `2025-09-03` (`tools/notion_client.py:28`). A single script must switch the header per call | all view work; the `Lines` database | the precedent exists and works — this is a solved problem, not a risk |
| A2 | **B0: enumerate all 942 Logbook views** (`GET /v1/views?data_source_id=a1769af1-…&page_size=100`, paginated) | §3.2's retirements; every "verify no view reads this" claim in §1.6 | without it, adding 10 views to 942 is adding to the pile |
| A3 | `Lines` database created + 15 rows + `Axis`/`Reads From`/`Subtracts` wired | `Lesson Domain` (V8) | a relation needs its target to exist first — `stage_library_sync.py:ensure_dbs` makes the same two-pass point for the same reason |
| A4 | `Streams.Default Genre` (AM-1) populated on `Meditation`/`Dream`/`Reflection` | AM-1's capture saving | optional: everything works without it |
| A5 | `Logbook.This Week` formula added | V6 | one `PATCH /v1/data_sources/<Logbook ds>` |
| A6 | The 12 sign-defect rows repaired (`Value` sign per the stream's declared `Money Class`) | every earning/stewardship reading; V4 is the worklist | the guard exists (`verify_trajectory.py:347`); the **repair** does not |
| A7 | `Synthesis.Type` confirmed to offer `Weekly reading` and `Synthesis.Direction` to exist | V7 | both per the 2026-11-16 brief, neither in any snapshot |

### 4.2 Blocked on a decision, not on code

| # | decision | owner | blocks |
|---|---|---|---|
| D1 | **14 lines or 15?** The canonical says 14; its own §3 and §6 tables enumerate **15** (A1 3 + A2 5 + A3 3 + A4 4). Same error in `2026-11-18-the-lines-red-teamed.md` §5, whose "14 lines" table also lists 15. If 14 is held, one line must be cut and the registry row count changes | **operator** | the `Lines` row count; V8; `Lesson Domain`'s option set |
| D2 | **AM-1 ratified or rejected** (§1.5) | **operator** | `Streams.Default Genre`; the size of the required-choice worklist (127 rows vs 377) |
| D3 | **The 4 axes vs the corpus's 5.** `Trajectory.Axis` points at the corpus `Axes` database (`574e86ab-…`, 5 rows); AD-006 replaced those with 4 and its Notion migration is blocked. Until it lands, `Logbook.Axis` (4 values) and `Trajectory.Axis` (5 corpus values) are **two different vocabularies under one name** | operator + a new AD-NNN | V8's `Axis` column means two things; any cross-database rollup |
| D4 | The 5→4 axis migration itself needs a new `AD-NNN` (canonical §10: an amendment that changes an axis requires operator ratification and a new AD) | operator | D3 |

### 4.3 Blocked on parsing work that does not exist

| # | prerequisite | measured state |
|---|---|---|
| P1 | **A genre classifier over Notion bodies.** The only classifier in the repo is `scripts/check_genre_coverage.py`, which reads the **vault markdown corpus** (`/home/ishanp/Documents/knowledge-base/LifeOS/Self/Logbook/journals`, 11 files, 75 real entries), not Notion | re-derived this session [derived, Appendix A.2]: over the 377 Mind rows' **names+keys**, only **21% resolve** (dream 46 · meditation 21 · relapse 12 · practice 2 · unresolved 296). Name-only parsing is not a parse plan; it is a guess |
| P2 | **A parse for `Axis` beyond the Type→Dimension map.** `Dimension` already yields exactly one axis for **7,984 of 7,984 rows** (Appendix A.1) — so the multi-select's only new information is the *second* value on cross-axis rows, and **no measurement shows such a row exists** | this is the riskiest assumption in the document (§7) |
| P3 | A parse for `Genre Scope` and `Practice Form` | neither has any rule anywhere in the repo. `Genre Scope` decides the unit of A2's reading; `Practice Form` decides whether conation reads an attainment or a promise. Both are load-bearing and both are unbuilt |
| P4 | A parse for `Drive` | **no drive vocabulary exists in any row.** The canonical §2 says so itself: *"Status: proposed and uninstrumented. No log has ever been read for drive."* The 4 cells have no lexical markers to parse |
| P5 | A numeric per-axis-per-week series | does not exist (§3.3, `A5 slope`) |

**What this means for sequencing.** The schematics can be *built* as soon as the API returns; they
cannot *do anything* until P1–P4 exist. The honest order is: schema (A3, A5) → views (V1–V10) →
backfill the 127 Mind rows by hand (V3) → *then* write the parsers. Building parsers first is
backwards: there is nothing to parse until the fields exist.

---

## 5 · What I refuse to design

Each refusal names what would be built instead and why it is not required. "Not required" means the
canonical model does not need it; where the model *does* need it, it appears above.

| # | refused | why |
|---|---|---|
| **R1** | **A5 as a property, a row, or a view** | A5 is a slope, not a level (canonical §1). A property would be a level; a view would need a series that does not exist (§3.3). A5 stays unimplemented until P5 exists — and an unimplemented A5 that says "unreadable" is honest, whereas a fabricated one is the failure mode §5 warns about |
| **R2** | **A `Stage` property on Logbook** | A row is evidence, not a stage claim. A stage on a row produces 7,984 claims and re-creates the "every row is a trajectory row" error (canonical §3.2). Stage lives per line per period, in `Synthesis` + `Lines.Current Stage` |
| **R3** | **A `Quadrant` property** | Derivable from `Axis` (int-ind = A2, ext-ind = A1, int-col = A3, ext-col = A4). One fact, one home; a second column is a drift risk with no new decision |
| **R4** | **A per-row `Line` multi-select on Logbook** | The evidence→line mapping is a property of the **stream** (`Lines.Reads From`), not of the row. A per-row line picker would be a second required choice (violating §7.1) *and* would duplicate `Lesson Domain`. `Lesson Domain` is the only per-row line pointer, and it means "this row carries a transferable principle", not "this row is evidence for" |
| **R5** | **A `Direction` property on Logbook** | Direction is a per-reading judgement (Synthesis), not a per-row one. A per-row direction would be 7,984 judgements nobody makes |
| **R6** | **A numeric mood/feeling scale** | The `Measures` database exists for that and the canonical does not ask for it. Adding a 1–5 affect column to Logbook creates a second, non-comparable affect series beside the `review` genre |
| **R7** | **The 15th and 16th lines** | `regulation`, `evaluation`, `ultimate`, `self-revision`, `identity`, `time` were each cut for a stated reason (canonical §3.2). `identity` in particular was **refused on evidence** — ~4 real cases in 75 entries. Re-adding any of them requires new evidence, not a schema edit |
| **R8** | **A fifth genre** | The `lesson` genre was withdrawn because `Lesson Domain` expresses it without forcing a false choice (`2026-11-18-the-drive-layer.md` §4). A fifth genre would re-create that choice |
| **R9** | **A mapping table from the corpus's 48 lines to the 15** | AD-006: the lines are **not inherited** from the corpus. A mapping table would imply they are, and would be wrong in most cells. `verify_stage_library.py` owns the corpus's four databases and this must not touch them |
| **R10** | **Notion automations, database buttons, or scheduled agents** | Not expressible through the API in any case, and the canonical makes the operator the only required decision-maker. The loop in §7 is a person's loop with parsed inputs |
| **R11** | **Per-line rollups on `Lines`** | `Current Stage` + `Reading State` + `Last Read` carry the read. A rollup per line needs the `Reads From` relation to be populated first, and no line has a declared `Reads From` today. Build it when a line has one |
| **R12** | **The 16-cell drive grid as a Notion object** | It is a diagnostic frame (canonical §6.1), not a dataset. Materialising 16 rows would be a table with nothing in it — the canonical's own warning about a ladder nobody can reach |
| **R13** | **Any change to `Measures`, `Projects`, `Areas`, or `Profile`** | Not required by the canonical model. `Profile` in particular has a live claim on "Capacity" as a `Trait` that collides with the lines; naming that collision is in §6.3, changing `Profile` is not mine to do |
| **R14** | **The 942-view cleanup itself** | Owned by `2026-11-17-command-centres.md` §5 R1 and gated on B0. This document specifies what to *add*; deleting 932 views is a separate, larger, and better-evidenced job |

---

## 6 · Objections to the canonical model

Offered explicitly, as instructed, rather than silently diverging. Each is a defect in the document,
not a disagreement with the model.

### 6.1 The line count is wrong: 14 vs 15

**What the canonical says:** "The fourteen lines" (title of §3), "14 lines" (§3.2 closing line,
§5 table, §6 table).

**What its own tables enumerate:**

| axis | lines in §3 / §5 / §6 | count |
|---|---|---|
| A1 physical | `vitality` · `form` · `rest` | 3 |
| A2 imm/subj | `attention` · `emotion` · `cognition` · `conation` · `meaning` | 5 |
| A3 relational | `bond` · `community` · `audience` | 3 |
| A4 material | `craft` · `earning` · `stewardship` · `operations` | 4 |
| | **total** | **15** |

**The error is inherited, not local.** `2026-11-18-the-lines-derived.md` §4 enumerates **17**
lines (3 + 6 + 3 + 4 + 1) while titled "The 16 lines"; `2026-11-18-the-lines-red-teamed.md` §5
says "14 lines" while listing the same 15. The arithmetic has been wrong at every step, so this is
a counting defect propagated by copy, not a considered cut.

**Why it blocks the build.** A relation target needs a row count. §2.4 builds **15 rows** because
that is what the canonical's own tables name; if the operator holds "14", one line must be named
for removal and it cannot be chosen on the canonical's own rules — every line it lists is
justified, and the three with thin evidence (`audience`, `community`, `rest`) are protected by
§3.1 rule 2 (*uninstrumented is not zero*). **I did not pick one.** This is D1.

### 6.2 The genre counts in §4.4 do not reproduce

**What the canonical says:** *"`review` 44 · `dream` 16 · `relapse` 15 — reproduced by
`scripts/check_genre_coverage.py`."*

**What that script actually outputs** (run this session, Appendix A.2):

```
dream 16 · meditation 2 · practice 3 · relapse-log 14 · day-review 10 · reflection 30   = 75
```

Collapsing under the canonical's own pairing (reflection + day-review → `review`; practice +
meditation → `practice`) gives **`review` 40 · `practice` 5 · `dream` 16 · `relapse` 14 = 75**.

**The tell:** 44 + 16 + 15 = 75 with **no `practice` at all**. That is a 3-genre run with the five
practice entries folded into review — i.e. the numbers predate the four-genre set the same section
defines. The total is right; the split is from an older model.

**Why it blocks the build.** The `Genre` option list is frozen on creation (§1.1) because renames
silently empty views. Freezing it against counts that do not reproduce means freezing it against a
genre that may not exist at the volume claimed. **The script must be re-run and §4.4 restated
before V1 is built.** The script's own marker set is also still the 6-genre set, so it needs the
merge applied — a two-line change.

### 6.3 `Lesson Domain` names a relation target the canonical never specifies

§7.3 says *"relation → line"*. §3 names 15 lines. **Nowhere does it say what holds them** — and the
only existing table that could (`Stage Lines`, 48 rows) is owned by an external corpus and locked
by a verifier that fails on extra rows. As written, the property cannot be created. §2 is this
document's answer.

**Related, and worth the operator's attention:** `Profile.Type` includes `Trait`, and the
`Profile` description says *"Trait absorbs Capacity and Asset"* [snapshot: `_kernel/lifeos_schema.md`].
A line **is** a capacity. So there are now three candidate homes for "a capacity that develops" —
`Profile.Trait`, the corpus's `Stage Lines`, and this document's `Lines`. I chose `Lines` and gave
the reasons; but the collision is real and `Profile`'s claim should be explicitly released or
withdrawn, or the next agent will put the lines there.

### 6.4 `Drive` is specified as parsed, but nothing can parse it

§7.3: *"`Drive` | select: 4 drive-cells | parsed"*. §2: *"Status: proposed and uninstrumented. No
log has ever been read for drive."*

Both cannot be true in the same document. "Parsed" implies a parser and a lexical signal; there is
no drive vocabulary in any row, and the four cells have no markers. **As written the property is
buildable but permanently empty**, and every claim that depends on it — the 16 cells (§6.1), and
falsifier F3 ("the one to watch") — is unfalsifiable.

I still specify it (§1.1 #6) because an empty select that a future parser fills is honest and cheap,
and because its presence is what makes F3 testable later. But it should be read as
**uninstrumented**, not as parsed, and no reading should ever treat an empty `Drive` as evidence
of anything.

### 6.5 A5 has no numeric substrate, so it is not computable from Notion

§7.2: *"`A5` | (slope) | A1–A4 across drives | compounding or decaying?"* and *"4 slopes → one
trajectory reading"*.

A slope needs a series. **There is no per-axis-per-week number in Notion:**

- `Logbook` stores events, not per-week aggregates.
- `Cadence` has **no numeric property at all** [snapshot: `_kernel/lifeos_schema.md` — `Children`,
  `Dates`, `Focus`, `ID`, `Key`, `Name`, `Parent`, `Review Done`, `Summary`, `Type`].
- The weekly rollup writes **markdown into a page body** (`weekly_dimension_rollup.py`), and a page
  body cannot be queried, filtered, or rolled up.

So A5 is computable today only by a human reading prose. That may be acceptable — the rollup is
explicitly *"a rollup, not a review. The judgment is yours."* — but it means **A5 must not be
described as implemented**, and the minimum substrate (one `Synthesis` row per axis per week
carrying a number, or numeric properties on `Cadence`) is a prerequisite nobody has scoped.

### 6.6 "The only required new decision" is not expressible in Notion

§7.1 makes `Genre` required. Notion has no conditional-required field, and a form's "required" flag
applies to the whole form, not to rows matching a condition. **As written the requirement is
unenforceable at the schema level.** §1.2 is the buildable form: required *where it applies*,
enforced by a `Status` gate plus a worklist view (V3) plus a check. The difference matters — the
canonical implies the schema enforces it, and the schema cannot.

### 6.7 Genre and Stream collide on the subjective rows

Covered as AM-1 in §1.5. The short form: `Meditation`, `Dream` and `Reflection` are **streams**
(type `Mind`) and also **genres**, and they cover **250 of the 377** Mind rows. Two homes for one
fact that can disagree, on the majority of the rows that have a genre. The canonical treats them as
orthogonal layers; in the data they are the same layer twice.

---

## 7 · The single riskiest assumption

> **`Axis` is worth being a parsed multi-select — that is, that any row genuinely carries two axes.**

**Why it is the riskiest.** `Axis` is derivable from `Type` through `Dimension` for **7,984 of
7,984 rows**, with **zero** unassigned (Appendix A.1: A1 6,087 · A2 377 · A3 399 · A4 1,121). The
`Type` select is single-valued, so the derivation yields **exactly one axis per row, always**.

That means the *only* new information a multi-select can carry is the **second** value on a
cross-axis row — the canonical R2's own example, *"I slept badly and feel awful"* → `A1` + `A2`.
And **no measurement in either repo shows that such a row exists.** The example is a hypothetical
sentence, not an observed row.

If no row ever carries two axes:

- `Axis` is a **formula over `Type`**, not a parsed property, and costs nothing at all;
- **R2 is unexercised** — a ratified decision with no instance;
- the canonical's claim that *"the felt-state boundary that looked hard under a one-axis-per-row
  rule dissolves"* (§1.1) is true of the model and untested against the log.

**The exposure.** Not the property itself — that is cheap. The exposure is that `Axis` is the join
key between the capture surface and every reading: 4 views (V6, V8, and any future per-axis
rollup), the `Lines` registry, and A5's slope all key on it. If `Axis` is wrong or redundant, the
join is either doing nothing (a formula would do) or doing something unreproducible (a parse nobody
can audit).

**The cheap test, which I recommend building instead of assuming.** Ship `Axis` as the **formula**
over `Dimension` (single value, 100% coverage on day one, zero parse risk), and add one optional
multi-select `Axis Also` that only the parser may populate when it finds a second axis in the body.
Then:

- If `Axis Also` stays empty for 90 days → R2 has no instance, `Axis Also` is archived, and `Axis`
  remains a formula. **Nothing is lost.**
- If `Axis Also` fills → R2 is exercised, and `Axis` + `Axis Also` are merged into the single
  multi-select the canonical specifies, with a backfill from the formula.

This is strictly cheaper than the canonical's version (it is correct on day one rather than after a
backfill), it is reversible in both directions, and it turns the riskiest assumption into a
measurement. **It does add one property beyond the canonical's six** — a formula and an optional
multi-select — so it needs ratification alongside D1/D2. I am flagging it rather than applying it.

---

## Appendix A · The derivations

Stdlib only; no Notion. Each script reads committed snapshots, so it runs offline today and against
live dumps later.

### A.1 Axis is 100% derivable from `Type`

The map is `Type → Dimension → Axis`. The `Dimension` step is the live formula
[ snapshot: `stage-diagnostics/_kernel/schema_articulation.json`, `Logbook.Dimension` ]; the axis
step is AD-006's merge (mind + spirit → A2; resources + systems → A4).

```
Activity    → body      → A1   5,796
Body        → body      → A1       1
Diet        → body      → A1     290
Mind        → mind      → A2     377
Money       → resources → A4     997
Interaction → social    → A3     399
System      → systems   → A4     122
Work        → systems   → A4       2
                                   ----
                    A1 6,087 · A2 377 · A3 399 · A4 1,121 · unassigned 0
                    total 7,984 of 7,984
```

**Read:** `Axis` needs no parser to be correct on every row that exists. Only a *second* value
needs one. That is §7.

### A.2 The genre counts, re-derived

```
$ python3 scripts/check_genre_coverage.py
entries : 86   real: 75   test stubs: 11
  dream           16
  meditation       2
  practice         3
  relapse-log     14
  day-review      10
  reflection      30
```

Collapsed onto the canonical's four genres:

| genre | rows | from |
|---|---|---|
| `review` | **40** | reflection 30 + day-review 10 |
| `practice` | **5** | practice 3 + meditation 2 |
| `dream` | **16** | dream |
| `relapse` | **14** | relapse-log |
| | **75** | |

vs the canonical §4.4's `review` 44 · `dream` 16 · `relapse` 15 (= 75, **no `practice`**). §6.2.

### A.3 Genre is not parseable from names

Over the 377 `Mind` rows in `_kernel/streams/logbook_rows.json`, matching the script's own markers
against `Key + Name`:

```
dream 46 · meditation 21 · relapse 12 · practice 2 · UNRESOLVED 296   → 21% resolved
```

The unresolved rows are the ordinary ones: `journal — Appreciating Rani's stage-theory work…`,
`mood-snapshot — Mid-afternoon check-in…`, `shadow-note — Noticed I avoid conflict…`. A parser
would have to read the **body**, and no body text is in any snapshot. §4.3 P1.

---

## Appendix B · The checks

Eleven invariants. Each is a `verify_trajectory.py`-style assertion with a stated failure, so a
schema drift is caught by a run rather than by a reader.

| # | invariant | fails when | why it exists |
|---|---|---|---|
| **L1** | every row's `Axis` is non-empty and contains no `A5` | any row has an empty `Axis`, or an option outside the 4 | the 4-vs-5 axis collision (D3) is silent otherwise |
| **L2** | no row with `Type` ≠ `Mind` carries a `Genre` | any Activity/Money/Interaction/Diet/System/Work row has a genre | C1; 95.3% of rows would otherwise pay the tax |
| **L2b** | rows with `Type` = `Mind` and empty `Genre`: **reported monthly, not failed** | — | a count, not a gate: this is the AM-1 worklist |
| **L3** | `Genre Scope` non-empty ⇒ `Genre` = `review` | any other combination | C4 |
| **L4** | `Practice Form` non-empty ⇒ `Genre` = `practice` | any other combination | C6 |
| **L5** | `Drive` non-empty ⇒ `Type` = `Mind` and `Genre` ≠ `dream` | any other combination | C8 |
| **L6** | every `Lesson Domain` target exists in `Lines` and is not `Retired` | a dangling or retired target | relation integrity is Notion's job; the *retired* half is not |
| **L7** | every `Income` row's `Value` > 0 and every `Expense` row's `Value` < 0, per `Money Class` | the 12 known rows, and any new one | already `verify_trajectory.py:347` via `lifeos_rules.sign_ok`; restated here as a schematics invariant |
| **L8** | `Value` non-empty ⇒ `Unit` non-empty | any stored number with no unit | V5's contents |
| **L9** | no Logbook property named `Stage`, `Quadrant`, `Line`, or `Direction` exists | someone builds one of R2/R3/R4/R5 | the refusals, made enforceable |
| **L10** | no Logbook property is added that an operator must set, other than `Genre` | a 7th manual field | the capture budget, made enforceable |
| **L11** | each database carries **≤ 12 views** | 942 again | the ratchet against the failure this document exists to prevent |

**L11 is the one I would guard first.** It is the only check here that prevents the schematics from
recreating the problem they were written to solve: ten views added to a database with no ceiling is
how 942 happened, and a ceiling is the only thing that makes the next agent ask whether a view has
a consumer.

---

## Appendix C · What was not checked

- **Nothing live.** The Notion API returned `000` all session. Every workspace claim is a snapshot
  with its file named, and three snapshots disagree with each other (`2026-11-17-command-centres.md`
  §2.1 tabulates the vintages). The brief's 2026-11-16 property list is the newest and is used
  where it exists.
- **`Logbook.Time`, `Logbook.Body`, `Logbook.Diet`, `Logbook.Sleep`.** The brief names these; no
  snapshot contains them. Either they postdate every dump or they do not exist. **A fresh
  `dump_schema.py` run is a prerequisite for the first build step** — if they exist, `This Week` and
  the view property lists must be re-checked against them.
- **`Streams` has no snapshot of its own.** The 41 streams and their row counts come from
  `stage-diagnostics/_kernel/streams_snapshot.json`; `Money Class`, `Dimension` and `Expected Every`
  are empty in the older `_kernel/streams/streams_rows.json` (33 rows) and populated in the newer
  one. AM-1's `Default Genre` does not exist in either.
- **The 127-row figure** (377 Mind − 250 in a Mind stream) assumes the stream row counts are
  current and that every `Meditation`/`Dream` row is `Type` = `Mind`. Both are snapshot-derived.
- **Whether `Meditation` rows are `practice` states or intentions.** The canonical's own worry
  (§4.2) and AM-1's whole premise. Measured: 248 `Meditation` rows, and the vault corpus has 2
  meditation entries — so the split cannot be measured from the corpus and has never been measured
  from Notion.
- **The 15 line definitions** are the canonical's one-liners; no `Reads From` / `Subtracts` mapping
  has been drafted per line, because that mapping is a reading rule (canonical §7.2) and inventing
  it is the failure mode §5 R11 defers.