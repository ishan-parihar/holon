---
status: proposed
date: 2026-11-18
description: "The end-to-end Life-OS operating stack: eleven components with input/transformation/output/consumer/deletion-consequence, the five JSON contracts that cross every boundary, the stage-diagnostics algorithm (bounded rung search over an authored line ladder, with uninstrumented/unread/low as three distinct states and A5 as a class rather than a level), six command centres with their exclusion lists, the build sequence with Notion-blocked steps marked, and the five defined failure behaviours."
tags: [life-os, stack, stage-diagnostics, contracts, command-centres, architecture]
supersedes: []
---

# The Life-OS stack — capture to act, specified

**2026-11-18. Status: proposed.** This record owns one question: *what are the components,
what exactly crosses between them, and how is a stage computed.* It derives entirely from
[`2026-11-18-the-canonical-lifeos-model.md`](2026-11-18-the-canonical-lifeos-model.md), which
is canonical and is **not modified here**. Where this record and the canonical model disagree,
the canonical model wins and this record is stale.

**What this record is not.** It does not own the axis taxonomy, the line set, the genre set or
the rung ladder — the canonical model owns those. It does not own the command-centre inventory
as a Notion build plan (`2026-11-17-command-centres.md` owns the Notion-side build; this record
re-cuts the centres onto the canonical fifteen lines and adds the exclusion list that record
lacked). It does not author stage science: the canonical model §9 names *stage science per line
per rung* as unwritten and says **inventing it is the failure mode**, and this record holds to
that.

**Boundary against the Notion-side record.** [`2026-11-18-lifeos-schematics.md`](2026-11-18-lifeos-schematics.md)
is the sibling of this record and owns what gets *built in Notion*: the property set with its
options and conditional logic, the line registry, the minimum view set, and the dependency list.
This record owns the *pipeline*: components, contracts, the stage algorithm, and the centre
semantics. The two agree on the load-bearing points and are cross-checked:

| point | this record | that record | agree? |
|---|---|---|---|
| line count | **15** (§7.0) | **15**, flagged as its open decision D1 | yes |
| multi-select axes | axes derived at parse time; `Dimension` is advisory provenance (§2.1, §7.10) | `Axis` parsed; `Dimension` kept as the filing fact | yes |
| `Lesson Domain` | operator-set on any row; cannot resolve until the `Lines` database is rebuilt (§7.11) | relation → `Lines`, which must exist first (its A3) | yes |
| `Lesson Domain` is a property, not a genre | §2.1 | its R8 | yes |
| views need a decision | six centres, each with an exclusion list (§4) | every view names its decision | yes |

Where they must not diverge: the **line count**, the **genre set**, and the **axis derivation rule**.
If either changes, the other is stale until amended in a new record.

**The one-paragraph version.** Capture costs the operator one decision (genre). Everything else
is parsed, stored as JSON, synthesised per line and per axis, rendered into one of six command
centres, and acted on. **A stage is never computed from a single row**: it is a bounded search
over a per-line ladder of authored capacity statements, and where that ladder does not exist the
line reports `uninstrumented` — which today is **14 of the 15 lines**. The tool proposes; the
human confirms; and this record extends that law to a second place it was missing — **the tool
may not author the ladder either.**

---

## 0 · The design law, and the one place it needed extending

The load-bearing law, from `stage-diagnostics/src/lens.py` and the corpus it serves:

> **A reading is PROPOSED by the tool and CONFIRMED by a person. Nothing writes a stage claim
> on its own.**

I am **not** changing that law. I am extending it to a second object, because the extension is
the same law applied one level down and the current code has a hole where it belongs.

**The hole.** `lens.py:207` picks a line's candidate rung as *"the lowest rung whose cell names
a capacity"* and then scores that. The capacity statement it scores against is read from the
corpus — i.e. **the tool judges a person's life against a scale the tool did not author and no
human ratified for that line**. For the fifteen canonical lines the position is worse than
unratified: the scale does not exist at all (§7.1).

**The extension, stated as law.**

| # | law | status |
|---|---|---|
| **L1** | The tool proposes a stage; a human confirms it. | existing, unchanged |
| **L2** | **The tool may not author the capacity statement a stage is judged against.** The ladder is authored by a human (`lifeos ladder author`), one rung at a time, and is versioned. The tool may *import* a ladder and may *propose* wording, but a rung with no human-authored capacity is not a rung — it is absent. | **new here** |
| **L3** | **The tool may not infer a fact the operator was supposed to declare** (genre, lesson domain) without marking the row as inferred. An inferred row may be read; it may not silently set the unit a line is counted in. | **new here** |

L2 is why the build sequence starts with a ladder-authoring step rather than a parser. L3 is why
every parsed row carries `genre_inferred` and every reading carries the inferred share.

**Why this is the same law and not a new one.** The law's purpose is that no number about a
person's development enters the record without a person behind it. Today that is enforced for
the *reading*. It is not enforced for the *scale*, and a scale is where a wrong number is
cheapest to introduce and hardest to detect: a mis-ratified rung contaminates every reading ever
taken against it, and nothing in the record shows it. L2 closes that at the same cost as L1 —
one authoring action, recorded, versioned, attributable.

---

## 1 · The component map

### 1.1 The loop, and where each component sits

```
                    ┌──────────── the only operator decisions ────────────┐
                    │  genre (required)   ·   lesson domain (optional)     │
                    └────────────────────────┬──────────────────────────┘
                                             │
   CAPTURE  ────────────────────────────────┤
   (Notion Logbook, vault journals)          │
                                             ▼
   C1 ingest ──► rows/*.jsonl ──► C2 parse ──► parsed/*.jsonl
   (normalise,                    (genre rules,      │
    dedupe,                        axes multi-       │
    tombstone)                     select, line,     │
                                   drive, lesson)    │
                                                     ▼
   C10 ladder ◄── human authorship ──► ladder/*.json │
   (the scale;                            │          │
    no ladder ⇒ uninstrumented)          ▼          │
                              C5 stage core ◄───────┘
                              (bounded search,
                               per line, per period)
                                        │
                                        ▼
                              readings/<line>/<period>.json
                                        │
                                        ▼
                              C6 axis synthesis (+ A5 class)
                                        │
                                        ▼
                              synthesis/<period>.json
                                        │
                                        ▼
                              C7 centre renderer ──► views/<period>.<centre>.json
                                        │                     │
                                        ▼                     ▼
                              C8 confirm (HUMAN)      C1..C6 command centres
                              confirmations/*.json    (the operator acts)
                                        │
                                        ▼
                              C9 publish ──► Notion / goal-pipeline genome
                                        (blocked: API unreachable)

   C3 store      = the directory itself: one writer per file, append-only, atomic rename
   C4 contract   = contract/*.schema.json + `lifeos validate`
   C11 doctor    = the gates, including the design-law guard
```

### 1.2 The components

Every row names its **downstream consumer**. A component whose consumer column is empty is cut,
and §1.4 records the two that came closest.

| # | component | input | transformation | output | downstream consumer | what breaks if it is removed |
|---|---|---|---|---|---|---|
| **C1** | **ingest** (`lifeos ingest`) | Notion Logbook rows; vault `journals/*.md`; vault `activities|sleep|…` monthly files | read each source; normalise to the captured-row contract; derive `period` (ISO week) from `date`; compute `dedupe_key = sha256(date + normalised_title)[:16]`; mark a row absent from its source of record as `tombstoned` rather than deleting it | `rows/<period>.jsonl` | C2 parse | Only hand-copied rows exist; the 4,871-row Logbook and the 86 journal entries stay in two unreachable stores and no line ever receives evidence |
| **C2** | **parse** (`lifeos parse`) | captured rows | apply the genre's **parse plan** (canonical §4); assign `scope` / `form` where the genre requires it; assign `axes[]` (multi-select, across axes only); assign exactly one primary `line` plus optional `also_evidences`; assign `drive` cell or `null`; extract `lesson` when `lesson_domain` is set; set `genre_inferred` when the genre came from the default branch | `parsed/<period>.jsonl` | C5 stage core | Every row stays an undifferentiated blob; no line can be selected; the whole diagnostic has no subject. **This is the component the current system lacks entirely** |
| **C3** | **store** (`rows/`, `parsed/`, `readings/`, `synthesis/`, `views/`, `confirmations/`, `ladder/`, `_archive/`) | writes from C1, C2, C5, C6, C7, C8, C10 | one writer per file; append-only for `rows/`, `parsed/`, `confirmations/`; atomic write-then-rename for derived files; superseded artefacts moved to `_archive/` with a tombstone line, never deleted | the directory tree | every component | The four tools diverge again — which is the **present** condition: Notion holds rows, `lens` holds readings, `genome` holds initiatives, and no two share a field name |
| **C4** | **contract** (`contract/*.schema.json`, `lifeos validate`) | the five schemas in §2 | validate shape, types, enumerations, and the cross-field rules a JSON Schema cannot express (A5 has no stage key; a reading's `state` and `stage` agree; `axes` never repeats within an axis) | pass/fail + the offending path | C11 doctor; every writer at test time | Field names drift silently; the exact failure that produced two irreconcilable copies of the line→axis contract already |
| **C5** | **stage core** (`lifeos read`) | parsed rows; `ladder/<line>.json` | bounded rung search per line per period (§3); judge each probed rung's capacity against the period's evidence; compute floor/median/ceiling, first_break, gaps; compute `direction` over the measured history | `readings/<line>/<period>.json` | C6 axis synthesis | No stage is ever proposed, so the human has nothing to confirm. **The design law becomes vacuous** — a confirmation gate with nothing behind it |
| **C6** | **axis synthesis** (`lifeos synthesise`) | line readings for the period; the measured history | per axis: quorum over measured lines, floor/median/ceiling, `basis` and `absent[]`; then A5 classification over the four axis slopes (§3.8) | `synthesis/<period>.json` | C7 centre renderer | Fifteen line readings with no aggregation; **A5 cannot be computed at all** (it is defined over A1–A4); no comparative basis for a decision |
| **C7** | **centre renderer** (`lifeos view <centre>`) | `synthesis/<period>.json`; `readings/`; `confirmations/` | project one centre's view model (§2.5); enforce that centre's exclusion list; render text or JSON | `views/<period>.<centre>.json` + stdout | the operator (act) | The synthesis exists and nobody can act on it — **the present failure**: 11 filed readings, 0 judgements, 5 axis Goals at `un-attested` (snapshot 2026-11-12). Six centres replace 942 views |
| **C8** | **confirm** (`lifeos confirm <line> <stage> --human`) | a proposed line reading; the operator's act | the **only** writer of a stage claim: moves the reading to `confirmed`, records `confirmed_by`, supersedes the prior reading of that line (never deletes); refuses a reading with zero held capacity unless `--force` is passed with a recorded reason | `confirmations/<line>-<period>.json` | C9 publish; C6 (a confirmed stage becomes the next period's search anchor) | **Prohibited by law, not by dependency.** Removing it makes the tool the author of stage claims, which is exactly what L1 forbids |
| **C9** | **publish** (`lifeos publish`) | confirmed readings | project onto Notion (`Reading State`, `Current Stage` on the axis Goal) and the goal-pipeline genome (`axis`, `next_rung` on an initiative); idempotent | Notion pages; genome rows | the Notion surfaces; `goal-pipeline` | Nothing leaves the machine: Notion keeps no stage, and the genome's `stage-goals` view has nothing to read. **Blocked** — API unreachable (§5, Phase 6) |
| **C10** | **ladder authoring** (`lifeos ladder`) | a human's capacity statement per line per rung | validate against the 17-rung shape bands; version the ladder (`<line>@<date>`); refuse a rung with no `capacity` and no `failure_mode` | `ladder/<line>.json` | C5 stage core | **14 of 15 lines stay permanently `uninstrumented`.** No amount of capture fixes this; it is a scale gap, not a data gap |
| **C11** | **doctor** (`lifeos doctor`) | the whole store | run C4 validation, the coverage checks (§3.9), the disjointness check (§6.3), the A5-shape check, and **the design-law guard** (no stage claim without a confirmation id) | pass/fail + findings | the operator | Drift goes undetected and the design law is unenforced — the guard is the only thing that fails when the schema or the law is violated |

### 1.3 The store layout

One directory. No database. Chosen because the whole store stays diffable, archivable and
reviewable, and because "one writer per file" is a stronger invariant than a schema.

```
$LIFEOS_HOME/
  contract/       captured.schema.json  parsed.schema.json  line-reading.schema.json
                  axis-synthesis.schema.json  centre-view.schema.json
                  confirmation.schema.json
  rows/           2026-W46.jsonl          # captured, append-only
  parsed/         2026-W46.jsonl          # one parsed row per captured row
  ladder/         attention.json  conation.json  ...   # human-authored, versioned
  readings/       attention/2026-W46.json conation/2026-W46.json
  synthesis/      2026-W46.json
  confirmations/  attention-2026-W46.json
  views/          2026-W46.week.json  2026-W46.axes.json ...
  _archive/       <superseded artefact>.json  +  INDEX.md   # never deleted
  doctor.json
```

**One writer per file, absolutely:** `ingest`→`rows/`, `parse`→`parsed/`, `read`→`readings/`,
`synthesise`→`synthesis/`, `view`→`views/`, `confirm`→`confirmations/`, `ladder`→`ladder/`.
Derived files (`views/`) are regenerable and are written atomically (tmp + `os.replace`).

**Nothing is deleted.** A corrected parse writes a new parsed row with `supersedes: <old row_id>`
and moves the old one to `_archive/`. A corrected reading supersedes. A re-authored ladder
supersedes with a new version string. `doctor` fails if any `_archive/` tombstone lacks an
`INDEX.md` row.

### 1.4 What is deliberately *not* a component

- **A scheduler.** The loop is run by the operator or by one `cron` line calling
  `lifeos read && lifeos synthesise && lifeos view week`. A scheduler component would have one
  consumer (itself) and no decision.
- **A separate "aggregator".** Axis synthesis is C6; folding it into C5 would put A5's
  cross-axis classification inside the per-line search, where it cannot see across lines.
- **A Notion mirror component.** C9 is a projection. If the operator's surface becomes the JSON
  renderer, C9 is deleted (§9.1).

---

## 2 · The data contracts

**Notation.** `type` is one of `string | int | number | bool | null | enum<…> | array<T> |
object`. `?` means the key may be absent; absent and `null` are different and `doctor` treats a
missing required key as a failure and an explicit `null` as a declared absence. Timestamps are
RFC 3339 with offset. Periods are ISO week keys (`2026-W46`), matching the Logbook's `Period`
formula exactly so the two join without a translation table.

### 2.1 Captured row — what the operator writes

The operator writes **title, body, date, genre** and optionally **lesson domain**. Everything
else in this contract is carried from the source store or derived, and is marked as such.

```json
{
  "row_id": "vault:2025-12-24-subjective-001",
  "source": "enum<vault|notion>",
  "source_ref": "journals/2025-12.md#2025-12-24-subjective-001",
  "dedupe_key": "9f2a1c7b40e8d3a5",
  "date": "2025-12-24",
  "period": "2025-W52",
  "captured_at": "2025-12-24T06:30:00+05:30",
  "title": "My meditations have been becoming better and better…",
  "body": "My meditations have been becoming better and better. Thanks to watching the anime…",
  "body_words": 141,

  "operator": {
    "genre": "enum<review|practice|dream|relapse>",
    "lesson_domain": "enum<vitality|form|rest|attention|emotion|cognition|conation|meaning|bond|community|audience|craft|earning|stewardship|operations>?",
    "review_scope": "enum<episode|day>?",
    "practice_form": "enum<state|intention>?"
  },

  "source_props": {
    "notion_type": "enum<Activity|Diet|Mind|Work|Money|Interaction|System|Body>?",
    "stream": "string?",
    "dimension": "enum<mind|spirit|body|resources|social|systems>?",
    "value": "number?", "unit": "enum<INR|kcal|min|hours|count|score>?",
    "status": "enum<Captured|Filed|Void>?",
    "key": "string?"
  },

  "ingest": { "at": "…", "tool": "lifeos/0.1", "body_sha256": "…", "supersedes": "string?" },
  "tombstoned": false
}
```

**Rules the contract enforces.**

1. `operator.genre` is **required and single-select** — the only required operator decision
   (canonical §7.1). A row with no genre fails validation; it is not defaulted.
2. `operator.review_scope` is required **iff** `genre == "review"`; `practice_form` is required
   **iff** `genre == "practice"`. Conditional-required is checked by `lifeos validate`, not by
   JSON Schema.
3. `source_props.*` is **advisory**. The Logbook's `Dimension` is a single-valued formula from
   `Type`, so it cannot carry the multi-select axis rule (canonical §1.1, ratified R2); the axes
   are derived at parse time from `body` + the parse plan and this field is kept only as
   provenance. `doctor` reports the disagreement rate between `source_props.dimension` and the
   parsed `axes[]` as a finding, never as an error.
4. `body_words` is stored so the parser's evidence budget (§3.4) is reproducible without
   re-tokenising.
5. `dedupe_key` is the cross-store join for the *same real-world row* (canonical open item:
   which store is authoritative — Notion 7,984 rows vs the vault). `doctor` reports rows whose
   `dedupe_key` appears in both stores with differing `body_sha256`, and does not choose.

**Worked example (real, from the corpus).** `vault:2025-12-24-subjective-001` — the Yin/Yang
entry the canonical doc itself cites at §4.3. Operator sets `genre: "practice"`, and
`lesson_domain: "meaning"`. 141 words, `period: "2025-W52"`.

### 2.2 Parsed row — what the parser emits

```json
{
  "row_id": "vault:2025-12-24-subjective-001",
  "captured_sha256": "c41e…",
  "parser": "lifeos/0.1",
  "parsed_at": "2026-11-18T06:30:00+05:30",
  "supersedes": null,

  "genre": {
    "value": "practice",
    "inferred": false,
    "rule": "operator",
    "discriminator": { "form": "state" }
  },

  "axes": ["A2"],
  "axes_basis": [
    "genre=practice → A2 (canonical §4: state → A2 level)",
    "lesson_domain=meaning → A2"
  ],

  "lines": [
    { "line": "meaning",   "role": "enum<primary|also>", "basis": "practice/state read for level; lesson domain" },
    { "line": "attention", "role": "also",              "basis": "meditation as chosen focus" }
  ],

  "drive": {
    "cell": "enum<eros-agency|eros-communion|agape-agency|agape-communion>|null",
    "confidence": 0.55,
    "basis": "restorative framing: 'relaxation and rejuvenation of my mind'"
  },

  "lesson": {
    "present": true,
    "domain": "meaning",
    "quote": "I follow a principle of alternating cycles of Yin (relaxation and rejuvenation of my mind) and Yang (active and conscious pursuit of my mind complex's functionalities)"
  },

  "flags": ["multi_line"],
  "overflow": []
}
```

**Field rules.**

| field | type | rule |
|---|---|---|
| `genre.value` | enum<4> | from `operator.genre`, or from the parse plan's default branch with `inferred: true` |
| `genre.discriminator.form` | enum<state\|intention> | required iff `genre.value == "practice"` |
| `genre.discriminator.scope` | enum<episode\|day> | required iff `genre.value == "review"` (carried as `genre.discriminator`) |
| `axes` | array<enum<A1..A5>>, **min 1** | multi-select **across** axes; the parser **must not** emit two axes that are the same axis; `A5` may appear here but is never read as a level (§3.8) |
| `lines` | array<object>, **exactly one `role: "primary"`** | the primary line is the only one the stage core reads; `also` lines are searchable but **never move a stage** (§6.3) |
| `drive.cell` | enum<4> \| null | `null` is the default and means `undetermined`; it is **not** a failure and never counted as a cell |
| `lesson.present` | bool | true iff `operator.lesson_domain` is set |
| `flags` | array<enum<`inferred_genre`,`multi_line`,`sparse_body`,`noncanonical_genre`,`lesson_without_domain`>> | every flag is reported by the centre that shows the row's period |

**Why `lines` is one primary plus `also`.** The canonical law is *"no row feeds two lines"*
(§3.1 rule 1). Real prose violates it constantly — "I shipped the feature and got paid" is craft
*and* earning. Rather than force a false choice or break the law, the parser names one primary
(which the stage core reads) and any number of `also` (which only widen search). The disjointness
check in §6.3 verifies the *primary* assignment is disjoint per line and raises
`evidence_overlap` when a pair of lines shares too many rows.

### 2.3 Line reading — per line, per period

```json
{
  "line": "conation",
  "axis": "A2",
  "period": "2026-W46",
  "generated_at": "2026-11-18T06:30:00+05:30",
  "parser": "lifeos/0.1",
  "ladder": { "authored": true, "rungs": 17, "revision": "conation@2026-11-15" },

  "state": "enum<measured|unread|uninstrumented>",
  "state_reason": null,

  "stage": { "floor": 5, "median": 6, "ceiling": 7 } ,
  "integrity": "enum<integrated|gapped|unknown>",

  "first_break": { "rung": 8, "verdict": "enum<strained|failing>", "score": 0.41, "capacity": "…" },
  "gaps": [],

  "probes": [
    { "rung": 6, "verdict": "enum<holds|strained|failing|unread>", "score": 0.68, "capacity_sha": "…" },
    { "rung": 7, "verdict": "holds",    "score": 0.71, "capacity_sha": "…" },
    { "rung": 9, "verdict": "strained", "score": 0.40, "capacity_sha": "…" }
  ],
  "budget": { "max": 5, "used": 3 },

  "evidence": {
    "rows": 14,
    "window": { "from": "2026-10-01", "to": "2026-11-15", "days": 45 },
    "genre_mix": { "relapse": 3, "review": 11 },
    "inferred_genre_share": 0.18,
    "excluded_also_evidences": 2
  },

  "direction": {
    "value": "enum<rising|falling|flat|insufficient>",
    "rungs_per_period": 0.5,
    "periods": 3,
    "basis": ["2026-W43", "2026-W44", "2026-W46"],
    "reason": null
  },

  "provisional": false,
  "overlap": [],
  "proposed_at": "2026-11-18T06:30:00+05:30",
  "confirmed": null
}
```

**The four rules that make this contract do work.**

1. **`stage` exists iff `state == "measured"`.** For `unread` and `uninstrumented`, `stage` is
   `null` and `state_reason` is non-null. There is no encoding in which a non-measurement
   produces a number. `doctor` fails on any other combination.
2. **`floor`/`median`/`ceiling` are a distribution over *held rungs of one line*, not over
   different lines.** This is the correction to the existing `lens.py:238-241`, which takes the
   candidate rungs of *different lines* and reports their min/median/max — so with the current
   "lowest articulated rung" candidate, all three collapse to the same number and the spread
   carries no information.
3. **`gaps` is the pathology signal.** A rung below the ceiling judged `failing` means a
   foundation was skipped (the corpus's `dark-allergy`). It does not lower the median; it sets
   `integrity: "gapped"` and blocks confirmation without `--force`.
4. **`confirmed` is null or an object naming a human.** The stage core writes `proposed_at` and
   **never** writes `confirmed`. `doctor` greps for any stage-bearing object with
   `confirmed == null` and `state == "confirmed"` → failure.

### 2.4 Axis synthesis — per axis, plus the A5 slope

One file per period. `axes` holds A1–A4. `a5` holds the vertical.

```json
{
  "period": "2026-W46",
  "generated_at": "2026-11-18T06:30:00+05:30",
  "parser": "lifeos/0.1",

  "axes": {
    "A1": {
      "name": "physical",
      "state": "enum<measured|unreadable|uninstrumented>",
      "state_reason": null,
      "stage": { "floor": 5, "median": 6, "ceiling": 7 },
      "basis": ["vitality", "form"],
      "absent": [
        { "line": "rest", "state": "uninstrumented", "reason": "no ladder authored" }
      ],
      "quorum": { "required": 2, "measured": 2, "met": true },
      "lines": {
        "vitality": { "state": "measured", "median": 6, "direction": "rising" },
        "form":     { "state": "measured", "median": 6, "direction": "flat" }
      }
    },
    "A2": { "…": "…" },
    "A3": { "…": "…" },
    "A4": { "…": "…" }
  },

  "a5": {
    "class": "enum<compounding|local-growth|decaying|mixed|stalled|unreadable>",
    "reason": null,
    "slopes": { "A1": 0.5, "A2": 0.0, "A3": -0.25, "A4": null },
    "rising": ["A1"],
    "falling": ["A3"],
    "flat": ["A2"],
    "flat_band": 0.25,
    "window_periods": 4,
    "f8_single_axis_determines": false
  },

  "drives": {
    "cells": { "agape-agency": 9, "eros-agency": 0, "agape-communion": 2, "eros-communion": 0 },
    "undetermined": 3,
    "thin_cells": ["agape-communion"],
    "min_cell_rows": 3,
    "forks": [
      { "line": "vitality", "if_agape_agency": "rest", "if_eros_agency": "load" }
    ]
  }
}
```

**A5's structural guarantee.** The `a5` object **has no `stage`, `floor`, `median`, `ceiling`
or `rung` key**, and `doctor` fails if one appears. A5 is a **class** plus the four slopes that
justify it. This is the mechanism that keeps A5 a slope and never a level (canonical §1), enforced
by the contract rather than by convention.

**`slopes` values are `null`, not 0, when an axis has fewer than two measured periods.**
`null` and `0.0` are different claims: `0.0` says *measured, flat*; `null` says *not measured*.
Any consumer that coerces `null` to `0` will read "stalled" where the truth is "unknown".

**`f8_single_axis_determines`** is the routine form of canonical falsifier F8: recompute the
classification with each axis dropped in turn; if the class never changes, one axis is carrying
A5 and the finding is emitted to the Constraint centre rather than fixed silently.

### 2.5 Centre view model — what a command centre receives

Every centre renders from one envelope. The `blocks` are centre-specific; the envelope and the
`exclusions` list are not.

```json
{
  "centre": "enum<week|axes|drive|constraint|instrument|ladder>",
  "period": "2026-W46",
  "generated_at": "2026-11-18T06:30:00+05:30",
  "source": { "synthesis": "synthesis/2026-W46.json", "readings": 14, "confirmations": 2 },
  "exclusions": ["stage", "lines", "trend"],
  "headline": { "state": "enum<ok|attention|unreadable>", "text": "3 lines unread, 5 uninstrumented" },
  "actions": [
    { "kind": "enum<confirm|close_week|set_lesson_domain|author_ladder|capture|reparse>", "ref": "conation", "label": "…" }
  ],
  "blocks": [ "…centre-specific…" ]
}
```

**The `exclusions` key is load-bearing and is not documentation.** It is the machine-readable
form of "what this centre does not show", and `lifeos doctor` fails a centre whose rendered
output contains a key from its own exclusion list. That is how the 942-view problem is kept from
recurring: a new surface must name a *decision* and an *exclusion list*, and a surface that
cannot name what it excludes is not a surface.

The six centres and their blocks are in §4.

### 2.6 Confirmation record — the human's act

```json
{
  "confirmation_id": "conf-attention-2026-W46-01",
  "line": "attention",
  "axis": "A2",
  "period": "2026-W46",
  "stage": 7,
  "human": "Ishan",
  "confirmed_at": "2026-11-18T07:02:00+05:30",
  "reading_sha256": "8b1d…",
  "supersedes": "conf-attention-2026-W43-01",
  "evidence": "readings/attention/2026-W46.json",
  "forced": false,
  "force_reason": null,
  "note": "…"
}
```

`human` is a **record, not authentication** — the same rule the goal-pipeline playbook states.
`forced: true` is only legal with a non-empty `force_reason`, and it is printed on the Axis
Board for as long as that reading stands.

---

## 3 · The stage-diagnostics core

### 3.1 The four states, kept apart

The canonical model says `unread` is a first-class state and *"uninstrumented is not zero"*.
Those are two different absences, and there is a third. Collapsing any two of them is the failure
the whole design exists to prevent.

| state | means | is it structural? | contributes to an axis stage? | how it is rendered |
|---|---|---|---|---|
| **`uninstrumented`** | the line has **no ladder** — no human-authored capacity statement exists at any rung | **yes** — changes only when C10 authors one | **no** | "cannot be read — no scale authored" + a link to the Ladder Room |
| **`unread`** | the ladder exists; **no evidence rows** fell in this line's window (or the judge was unavailable) | no — changes week to week | **no** | "no evidence this period" + the window that would be needed |
| **`low`** (i.e. `measured` with a low median) | evidence was read and the capacity is **failing** at the probed rung | no | **yes** | a stage, with its floor/median/ceiling and its gaps |
| `measured` | evidence read, capacity holds | no | yes | a stage |

**Today's distribution, measured.** 14 of 15 lines are `uninstrumented` (§7.1). Of the 15, the
lines whose *evidence* is also effectively absent are `audience`, `community`, `rest`,
`operations`, `conation`. The first honest output of this system is therefore:

> **A1 unreadable · A2 unreadable · A3 unreadable · A4 unreadable · A5 unreadable — because no
> line on any axis has an authored scale.**

**That is the design working, not failing.** The alternative — a number — would be invented. The
first real diagnostic milestone is not a stage; it is **the first authored ladder and the first
measured line** (§5, B1.2).

### 3.2 The line ladder as data, not code

`ladder/<line>.json` — human-authored, versioned, one file per line.

```json
{
  "line": "conation",
  "axis": "A2",
  "revision": "conation@2026-11-15",
  "authored_by": "Ishan",
  "authored_at": "2026-11-15T00:00:00+05:30",
  "supersedes": "conation@2026-10-02",
  "entry_rung": 3,
  "top_rung": 12,
  "probe_order": [6, 7, 5, 8, 4],
  "window_days": 45,
  "rungs": {
    "1": { "capacity": "…", "failure_mode": "…", "cue": "…" },
    "2": { "capacity": "…", "failure_mode": "…", "cue": "…" }
  }
}
```

**Rules.**

1. **A rung with an empty `capacity` does not exist.** `doctor` reports the ladder's authored
   rung count; a gap in the middle is legal (a line may be authored only where the operator can
   name the capacity), and the stage core treats an unauthored rung as `unread`, not as `failing`.
2. **`entry_rung`** is where the search starts. It is the operator's statement of where this line
   plausibly sits, or 1.
3. **`top_rung`** is where the ladder stops. The canonical model keeps rungs 13–17 on the scale
   but says no line claims them without evidence; a ladder authored to 12 stops at 12, and the
   stage core reports `ceiling: 12` with `first_break: null` and a flag
   `ladder_exhausted: true` rather than pretending the line is at the top.
4. **`window_days`** is per line because stocks and flows move at different speeds: `rest` and
   `vitality` need ~7 days, `stewardship` needs ~30 (balances are monthly), `bond` ~14.
5. **A ladder import never sets `authored_by` to a human.** The KosmOS import (§5 B1.1) produces
   `authored_by: "kosmos-import"` and therefore **does not make a line instrumented** under L2. A
   line becomes instrumented only when a human authors or ratifies a rung.

### 3.3 The evidence window

For a line `L` and period `P` (ISO week):

```
window_end   = P.end (Sunday 23:59:59 local)
window_start = window_end - ladder[L].window_days
rows         = [r for r in parsed if r.lines.primary == L
                                 and window_start <= r.date <= window_end
                                 and r.supersedes is None
                                 and r.tombstoned is False]
```

Recency weighting is applied **only** to the evidence text handed to the judge, not to the
arithmetic: the most recent `min(len(rows), 6)` rows are concatenated newest-first into a single
evidence string capped at 2,400 characters, with a `;[+N more]` marker. This mirrors the existing
`lens.py` cap so behaviour is comparable, and it is deterministic — the same store always
produces the same evidence string, which is what makes a reading reproducible and disputable.

**`evidence_count` is `len(rows)`, unweighted.** It is the number the centre shows, because it
is the number the operator can check against their own memory of the period.

### 3.4 The stage algorithm

One function. Deterministic given the store and the judge. Stdlib-only except the single
judge call, which is the existing `lens_decide.ask`.

```
read_line(line, period, cfg):

  ladder = load_ladder(line)
  if ladder is None:
      return reading(line, period, state="uninstrumented",
                     state_reason="no ladder authored for this line")

  rows = evidence_rows(line, period, ladder.window_days)
  if not rows:
      return reading(line, period, state="unread",
                     state_reason="no_capture" if period_has_no_rows(period)
                                  else "no_rows_for_this_line")

  anchor = last_confirmed_stage(line) or ladder.entry_rung
  probes = {}
  budget = cfg.max_probes_per_line                  # default 5

  # --- probe the anchor ------------------------------------------------------
  probes[anchor] = judge(ladder, anchor, rows)
  budget -= 1

  if probes[anchor] == "holds":
      # gallop UP: 1, 2, 4, 8 … until a break, the top, or the budget
      hi, step = anchor, 1
      while budget > 0:
          r = min(hi + step, ladder.top_rung)
          if r in probes: break
          probes[r] = judge(ladder, r, rows); budget -= 1
          if probes[r] in ("strained", "failing"):
              break                                  # ceiling found
          hi = r
          step *= 2
          if hi >= ladder.top_rung: break
  else:
      # walk DOWN to find the highest rung that does hold
      step = 1
      while budget > 0 and anchor - step >= 1:
          r = anchor - step
          probes[r] = judge(ladder, r, rows); budget -= 1
          if probes[r] == "holds": break
          step += 1

  # --- derive the reading ----------------------------------------------------
  held   = sorted(r for r, v in probes.items() if v == "holds")
  broken = sorted(r for r, v in probes.items() if v in ("strained", "failing"))

  if not held:
      return reading(line, period, state="measured",
                     stage={"floor":0,"median":0,"ceiling":0},
                     integrity="gapped",
                     first_break={"rung": min(broken) if broken else None, …},
                     provisional=True)          # nothing held at or below the anchor

  floor   = held[0]
  median  = median(held)
  ceiling = held[-1]
  first_break = min((r for r in broken if r > ceiling), default=None)
  gaps    = [r for r in broken if r < ceiling]    # dark-allergy: skipped foundation

  return reading(line, period, state="measured",
                 stage={"floor":floor,"median":median,"ceiling":ceiling},
                 integrity="gapped" if gaps else "integrated",
                 first_break=first_break, gaps=gaps,
                 provisional=(inferred_genre_share(rows) > 0.5),
                 direction=direction(line, cfg))
```

**The judge.** For rung `r` and evidence text `E`:

```
text, questions = lens_decide.capacity_questions(ladder.rungs[r].capacity, E)
answer          = lens_decide.ask(model, text, questions)
p               = answer["capacity"]["probability"]      # None ⇒ judge unavailable
verdict         = holds     if p >= 0.66
                  strained  if p >= 0.34
                  failing   otherwise
                  unread    if p is None
```

The 0.66 / 0.34 thresholds are the **existing** `lens.py:226-228` thresholds, kept deliberately:
changing them without a validation set would be inventing calibration, which is the same error as
inventing stage science. `doctor` reports how many readings sit within ±0.05 of either threshold,
because those are the readings a small threshold change would flip — the honest signal that the
thresholds are uncalibrated.

**Why this shape and not a linear scan of all 17 rungs.** 15 lines × 17 rungs = 255 judge calls
per period; the measured rate limits (`lens_decide.py:8`, jev 429s after ~5 calls) make that
impossible synchronously. Galloping from a known-good anchor costs 1–5 calls, and every rung it
did not reach is `unread` — never silently `failing`.

**`require_held_below`** is retained from `lens.py:73` and given teeth: a `gaps` entry means a
rung below the ceiling is failing, so the ladder is not integrated. The reading is still emitted,
with `integrity: "gapped"`, and `lifeos confirm` refuses it without `--force`.

### 3.5 Integrity, first_break, and what the ceiling means

| field | definition | why the operator needs it |
|---|---|---|
| `floor` | lowest probed rung judged `holds` | how far down the capacity is actually evidenced |
| `median` | median of the held rungs | the centre of gravity — the single number a centre may print |
| `ceiling` | highest probed rung judged `holds` | what is reached *now*, not what is hoped |
| `first_break` | lowest probed rung **above** the ceiling judged `strained` or `failing` | the growth edge: what the next rung costs |
| `gaps` | probed rungs **below** the ceiling judged `failing` | a skipped foundation (`dark-allergy`); blocks confirmation |
| `integrity` | `integrated` if `gaps` is empty, else `gapped` | whether the ceiling is safe to stand on |

A line reading of `floor 5 · median 6 · ceiling 7 · first_break 8 (strained) · gaps []` says:
*capacity is evidenced from 5 to 7, the centre is 6, rung 8 is within reach and currently
strained, and there is no hole underneath.* That sentence cannot be produced by the existing
implementation, because the existing one reports one candidate rung per line.

### 3.6 How a week's reading aggregates

The unit of storage is **(line, period)**. A period's reading is computed over the line's
trailing window ending at that period's end (§3.3), so a period's reading already reflects more
than seven days where the line needs more.

Across periods, nothing is merged: `readings/<line>/` is a time series, one file per period.
Aggregation happens in two places only:

1. **Axis synthesis** (§3.7) — across lines, within one period.
2. **Direction** (§3.6.1) — across periods, within one line.

A period with **no rows at all** produces `state: "unread"`, `state_reason: "no_capture"`, and
`stage: null` for every line, and `unreadable` for every axis. It does **not** produce zeros, and
it does **not** get interpolated (§6.5).

#### 3.6.1 Direction

```
direction(line, cfg):
    hist = [r for r in measured_readings(line) if r.state == "measured"]
    hist = hist[-cfg.direction_periods:]                 # default 4
    if len(hist) < 2:
        return { value: "insufficient", periods: len(hist) }

    # x = elapsed periods, so a gap is visible as a wider step
    xs = [period_ordinal(r.period) for r in hist]
    ys = [r.stage.median for r in hist]

    if any(xs[i+1] - xs[i] > cfg.max_gap_periods for i in range(len(xs)-1)):
        return { value: "insufficient", reason: "gap",
                 basis: [r.period for r in hist] }     # do not slope across a silence

    s = ols_slope(xs, ys)                                # rungs per period
    value = "rising"  if s >  cfg.flat_band
            "falling" if s < -cfg.flat_band
            "flat"    otherwise
    return { value, rungs_per_period: round(s, 2), periods: len(hist),
             basis: [r.period for r in hist] }
```

`cfg.flat_band` defaults to **0.25 rungs per period**: a line oscillating inside one rung reads
flat rather than "rising 0.3 rungs/period".

**Direction is computed from stages, never from row counts.** A week with 40 rows and a week with
4 rows can both be `rising`; row volume measures how much the operator wrote, and the canonical
model §4.1 is explicit that the week's reading must be weighted by *what happened*, not by *how
much was written*.

### 3.7 Axis synthesis and the quorum

```
synthesise(period, cfg):
  for axis in ("A1","A2","A3","A4"):
      lines    = LINES[axis]                            # canonical §3
      measured = [l for l in lines if reading(l, period).state == "measured"]
      required = max(2, ceil(cfg.quorum_fraction * len(lines)))   # 0.6
      if len(measured) < required:
          axes[axis] = { state: "unreadable",
                         state_reason: "quorum_not_met"
                                       if any(ladder(l) for l in lines)
                                       else "no_line_instrumented",
                         stage: null, basis: measured, absent: [...] }
      else:
          axes[axis] = { state: "measured",
                         stage: { floor: min(floor of measured),
                                  median: median(medians of measured),
                                  ceiling: max(ceiling of measured) },
                         basis: measured, absent: [...], quorum: {...} }

  a5 = classify_a5(axes, cfg)                            # §3.8
```

`required = max(2, ceil(0.6 × len(lines)))` gives A1 (3 lines) → 2, A2 (5) → 3, A3 (3) → 2,
A4 (4) → 3. The `0.6` is a stated, tunable parameter with a visible consequence — it is the
second-weakest contract in this design (§9.2) — and `doctor` prints the quorum each axis needed
and met, every period, so a change to it is visible in the record rather than buried.

**The axis median is a median of line medians**, not of all rungs. A line that is `gapped` still
contributes its median; the gap is reported beside it, because dropping it would hide the
pathology and promoting it would double-count.

### 3.8 A5 without ever being a level

```
classify_a5(axes, cfg):
    slopes = {}
    for a in ("A1","A2","A3","A4"):
        slopes[a] = ols_slope(period_ordinals, axis_medians(a), cfg.a5_periods)  # None if <2
    measured = {k: v for k, v in slopes.items() if v is not None}
    if len(measured) < 2:
        return { class: "unreadable", reason: "fewer_than_two_axes_measurable", slopes }

    rising  = [k for k, v in measured.items() if v >  cfg.flat_band]
    falling = [k for k, v in measured.items() if v < -cfg.flat_band]
    flat    = [k for k, v in measured.items() if abs(v) <= cfg.flat_band]

    if len(rising) >= 3:                        cls = "compounding"
    elif len(falling) >= 3:                     cls = "decaying"
    elif len(rising) == 1 and not falling:      cls = "local-growth"
    elif not rising and not falling:            cls = "stalled"
    else:                                       cls = "mixed"

    # F8: does dropping any single axis change the class?
    loo = { k: classify_without(measured, k, cfg) for k in measured }
    return { class: cls, slopes, rising, falling, flat,
             flat_band: cfg.flat_band, window_periods: cfg.a5_periods,
             f8_single_axis_determines: len(set(loo.values())) == 1 }
```

**The six classes and what each means.**

| class | condition | the reading |
|---|---|---|
| `compounding` | ≥3 of 4 axes rising | growth is structural — it is carrying across quadrants |
| `local-growth` | exactly 1 rising, none falling | **one axis is moving and the rest are flat**: growth, but not compounding |
| `decaying` | ≥3 of 4 falling | decline across the board |
| `stalled` | all measured axes flat | nothing is moving |
| `mixed` | some rising, some falling, no majority | contradictory; the Constraint centre names the falling axis |
| `unreadable` | fewer than 2 axes measurable | **the honest default today** |

`local-growth` is the class the canonical model singles out (§1: *"one axis rising while the rest
are flat is local growth, not compounding, and must never be averaged into a single number"*). It
is a distinct class here precisely so it can never be reported as `compounding`.

**Four guarantees, enforced by `doctor`:**

1. no `a5` object contains a numeric stage key;
2. `a5.class` is never derived from a single axis when ≥2 are measurable (the `loo` check runs
   every period);
3. a `null` slope is never coerced to `0` anywhere in the pipeline (grep + a unit fixture);
4. `class == "compounding"` requires ≥3 rising axes and no `null` among them.

### 3.9 Coverage checks (`doctor`)

| check | rule | severity |
|---|---|---|
| `contract.shape` | every artefact validates against its schema (C4) | error |
| `contract.disjoint_lines` | no row has two `primary` lines; the craft/earning/stewardship triple shares no primary row | error |
| `contract.a5_no_level` | no `a5` object carries `stage`/`floor`/`median`/`ceiling`/`rung` | error |
| `contract.state_stage_agree` | `stage != null` iff `state == "measured"` | error |
| `law.no_unconfirmed_claim` | no artefact asserts a stage without a `confirmation_id` | **error** |
| `law.ladder_human_authored` | no rung has `authored_by` in the machine set (`kosmos-import`, `parser`) | **error** |
| `law.confirm_requires_human` | every `confirmations/*.json` has non-empty `human` | **error** |
| `law.forced_requires_reason` | `forced: true` ⇒ non-empty `force_reason` | error |
| `archive.tombstones` | every `_archive/` artefact has an `INDEX.md` row | error |
| `ladder.coverage` | report: N of 15 lines with a ladder, M with ≥1 authored rung | info |
| `evidence.distribution` | report per-line `state` counts for the period | info |
| `evidence.threshold_margin` | report readings within ±0.05 of 0.66/0.34 | warning |
| `evidence.gaps` | report `integrity: "gapped"` readings | warning |
| `provenance.source_disagreement` | report `source_props.dimension` vs parsed `axes[]` mismatch rate | info |

---

## 4 · The command centres

### 4.0 Why six, and the rule that keeps it six

The 942 Logbook views exist because views were built per **property**, not per **decision**. The
structural fix is not a better view; it is a rule:

> **A surface is admitted only if it names (a) one recurring decision, and (b) an exclusion list
> — what it will not show. A surface that cannot name what it excludes is a view, and views are
> what got us 942.**

Six centres, each with a decision, and each with its exclusions rendered *in the view model*
(§2.5) and *enforced by doctor*. Every centre shows its exclusions on its face — the operator
should be able to see what a page is not telling them.

### 4.1 C1 · The Week Desk

| | |
|---|---|
| **Decision** | *Is last period judged, and is this one closed?* One sitting, under ten minutes. |
| **Axes / lines shown** | **none.** No stage, no line, no trend. |
| **Blocks** | (1) last period: rows captured, readings produced, confirmations outstanding; (2) this period: rows so far, days elapsed, `no_capture` warning if zero; (3) the attestation debt — readings proposed and unconfirmed, as a number; (4) un-filed backlog if the Logbook is reachable. |
| **Does NOT show** | `stage`, `lines`, `trend`, `direction`, `drive`. Enforced: a `stage` key in a `week` view model fails doctor. |
| **Why it is first** | It is the gate for the other five. A dashboard over an unclosed week teaches nothing. |

### 4.2 C2 · The Standing Board

| | |
|---|---|
| **Decision** | *Where do I stand on each axis, and do I attest this rung?* |
| **Axes / lines shown** | **A1–A4, all 15 lines.** Per axis: state, floor/median/ceiling, quorum met/not, `basis`, `absent[]`. Per line: state, median, direction, `gaps`, `first_break`, and the confirm action. |
| **Blocks** | one card per axis; inside it one row per line; a card with unmet quorum prints `unreadable` and names the missing lines; the confirm action per line; `--force`d readings labelled. |
| **Does NOT show** | `drive` cells, money detail, journal text, raw rows, A5 as a number (A5 appears only as its class + slopes on the Constraint centre). |
| **Why** | It is the only place a stage is attested. Every other centre is downstream of an attestation or independent of one. |

### 4.3 C3 · The Drive Ledger

| | |
|---|---|
| **Decision** | *Am I acting from the drive I chose — and is this a recovery period or an overload one?* |
| **Axes / lines shown** | the **4 × 4 grid**: A1–A4 × {eros-agency, eros-communion, agape-agency, agape-communion}. Per cell: row count, `thin` flag (<3), undetermined share. Per line with a fork: the two prescriptions side by side. |
| **Blocks** | the grid; `undetermined` count; `thin_cells`; `forks` (line, if-agape, if-eros); the running F3 measurement — *did any line this period produce different actions under different drives?* |
| **Does NOT show** | **any stage number at all.** Drive is orthogonal to stage (canonical §2, §6); a drive cell with a stage in it would be a category error. Enforced. |
| **Why it exists even though uninstrumented** | It is the **only** surface that can falsify the drive layer. Cutting it would make canonical falsifier F3 unmeasurable, and the drive layer would be permanently "proposed and uninstrumented" by default rather than by evidence. |
| **Defined behaviour when the drive is wrong** | §6.4 — a thin cell renders `thin` and never produces a prescription; every fork is shown as a fork. |

### 4.4 C4 · The Constraint

| | |
|---|---|
| **Decision** | *What is the ONE thing to move this period?* |
| **Axes / lines shown** | **one line.** Chosen as `argmax((ceiling − median) × evidence_weight)` over measured lines, with `evidence_weight = min(1, rows / 10)`. Plus: A5's `class` and the four slopes; the gap to that line's `first_break`; its `direction`. |
| **Blocks** | the named constraint with its reading; the A5 class + slopes; the runner-up line (one only); the concrete next action (from `first_break.capacity`). |
| **Does NOT show** | all 15 lines as a list, history beyond the window, other lines' detail, any axis stage. Enforced: a `lines` array with length > 2 fails doctor. |
| **Why** | The failure it prevents is the flat list of fifteen readings that produces no action. One constraint, named, with its evidence. |

### 4.5 C5 · The Instrument Queue

| | |
|---|---|
| **Decision** | *Which lines can I not read, and what would make each readable?* |
| **Axes / lines shown** | every line whose state is `uninstrumented` or `unread`, plus streams with zero rows in the period. Per line: which of the two, and the specific remedy. |
| **Blocks** | `uninstrumented` list → "author a ladder" (links to C6); `unread` list → the window that would be needed and the streams that would fill it; thin streams with row counts. |
| **Does NOT show** | any stage, any score, any judgement. There is nothing to judge. Enforced. |
| **Why** | Fourteen of fifteen lines are `uninstrumented` today. Without this centre that fact is invisible and the system looks merely quiet rather than unbuilt. It is the centre that makes the canonical §9 open item *visible weekly instead of annually*. |

### 4.6 C6 · The Ladder Room

| | |
|---|---|
| **Decision** | *What does the next rung on this line actually require — and can I name the capacity at the rung I am on?* |
| **Axes / lines shown** | **one line at a time, all 17 rungs.** Per rung: `capacity`, `failure_mode`, `cue`, authored vs absent, and the shape band from canonical §5. |
| **Blocks** | the 17-rung table; which rungs are authored; the authoring action for the next absent rung; the line's current reading beside it. |
| **Does NOT show** | **any person's data.** No rows, no period, no score, no reading. This centre is about the scale, not about a life. Enforced. |
| **Why** | It is the mechanism that closes the 13-of-14 gap. It is also where L2 lives: a rung becomes real when a human authors it here. Without it the system can never diagnose 13 lines, no matter how much is captured. |

### 4.7 Coverage check — 15 lines × 6 centres

| line | axis | C1 | C2 | C3 | C4 | C5 | C6 |
|---|---|---|---|---|---|---|---|
| `vitality` `form` `rest` | A1 | — | ✓ | ✓ (grid) | maybe | if unreadable | ✓ |
| `attention` `emotion` `cognition` `conation` `meaning` | A2 | — | ✓ | ✓ | maybe | if unreadable | ✓ |
| `bond` `community` `audience` | A3 | — | ✓ | ✓ | maybe | if unreadable | ✓ |
| `craft` `earning` `stewardship` `operations` | A4 | — | ✓ | ✓ | maybe | if unreadable | ✓ |

Every line is readable or explicitly unreadable on C2; every line has a ladder surface on C6; every
line participates in the drive grid on C3. No line is orphaned, and no centre is a
"line dashboard" — which is the difference between six centres and fifteen views.

### 4.8 Centres considered and cut

| candidate | why it is not a centre |
|---|---|
| **An A2 interior centre** (emotion / cognition / conation / meaning as their own page) | There is one instrument for all four — the journal — and one action: read the period and attest. Four centres over one instrument is the 942-view failure in miniature. They are rows on C2. |
| **A "Life Score"** | Forbidden by the canonical model's own logic and by the foundation record: quadrant readings are never summed into one number. Also forbidden by A5: a single number cannot carry a class. |
| **An Insights centre over Synthesis** | Same failure as the 2026-11-17 record's cut: a centre over three rows is a centre over nothing. |
| **A per-axis centre (four centres, one per axis)** | C2's cards already are per-axis. Four centres would differ only in which card you open first, which is not a decision. |
| **A Trends centre** | `direction` already lives on the line reading and renders on C2 and C4. A separate trends page is a view of a field, not a decision. |

---

## 5 · The build sequence

**Rule.** Each step is independently verifiable by a command whose output is checkable without
the next step. Steps that need the Notion API are marked **[BLOCKED]** and are all in Phase 6;
every step in Phases 0–5 is buildable and verifiable **today**, with the API at `000`.

**Status at time of writing.** **B0.1 is done** (`767c1e8`, landed during this record's
research). Everything else is unbuilt. The ordering is unchanged: the guard had to be right before
anything could be measured against it, and it now is.

### Phase 0 — the contract and the guard (no Notion)

| # | step | verification |
|---|---|---|
| **B0.1** | ~~Fix `scripts/check_genre_coverage.py` to the canonical four~~ — **DONE in `767c1e8`.** | `python3 scripts/check_genre_coverage.py` now reports `review 40 · dream 16 · relapse 14 · practice 5 = 75`, asserts them as a baseline (A6), and prints the scope split (`episode` 30 / `day` 10) with the F7 note. Canonical §4.4 is corrected to match. Kept here as the first *verifiable* step because it is the one that proves the corpus is measurable at all. |
| **B0.2** | Write the five schemas in `contract/` and `lifeos validate`. | Validator accepts every worked example in §2; rejects six named malformed cases (missing genre; `axes: ["A2","A2"]`; `stage` on an `uninstrumented` reading; an `a5` object with a `stage` key; a confirmation with empty `human`; two primary lines in one parsed row). |
| **B0.3** | `lifeos ingest --source vault` (journals + monthly logbook files). | `rows/` contains 86 captured rows; 75 real, 11 stubs flagged `tombstoned: false` but `flags: ["sparse_body"]`; every `period` matches the entry's date. |

### Phase 1 — the ladder (no Notion)

| # | step | verification |
|---|---|---|
| **B1.1** | `lifeos ladder import` from the KosmOS manifest (816 cells, 48 lines). | It reports **0 of 15** canonical lines with a ladder, names all 48 corpus lines as unmapped, writes no `ladder/*.json` for a canonical line, and exits 0. This step exists to *prove* the gap, not to paper over it. |
| **B1.2** | `lifeos ladder author --line rest --rung 3 --capacity "…" --failure-mode "…"`. | `ladder/rest.json` exists with one authored rung, `authored_by: "Ishan"`; `lifeos read --line rest` returns a state other than `uninstrumented`; `doctor` `law.ladder_human_authored` passes. |
| **B1.3** | Author one full ladder for the line with the best evidence (`vitality` — 610 sleep rows). | 17 rungs or an explicit `top_rung` with the remainder absent; `read --line vitality` returns `measured` on the vault corpus. |

### Phase 2 — parse (no Notion)

| # | step | verification |
|---|---|---|
| **B2.1** | `lifeos parse` over `rows/`. | 0 unplaced of 75; every row has `genre.value` and the discriminator its genre requires; `genre_inferred` share reported; `axes[]` multi-select present on ≥1 row; `drive.cell` null-rate reported (expected high). |
| **B2.2** | The disjointness check (`contract.disjoint_lines`). | No line has two rows claiming it as primary from the same `dedupe_key`; the craft/earning/stewardship triple shares no primary row; any violation is **reported with the row ids**, not silently reassigned. |

### Phase 3 — read and synthesise (no Notion)

| # | step | verification |
|---|---|---|
| **B3.1** | `lifeos read --period 2026-W46`. | On fixtures: a line with a full ladder and rows → `measured`; a line with a ladder and no rows → `unread` with `state_reason`; a line with no ladder → `uninstrumented`. **Three distinct states, asserted, none of them 0.** |
| **B3.2** | The bounded search. | `budget.used ≤ 5` for every line; unprobed rungs appear as `unread` in `probes` where they were probed, and are absent otherwise; no rung is reported `failing` without a probe. |
| **B3.3** | `lifeos synthesise --period …`. | A5 has no stage key; quorum withholding produces `unreadable` with `state_reason` on an axis whose lines are mostly uninstrumented; a `null` slope stays `null`. |

### Phase 4 — centres (no Notion)

| # | step | verification |
|---|---|---|
| **B4.1** | `lifeos view week\|axes\|drive\|constraint\|instrument\|ladder` (JSON). | Each view model contains exactly the keys its centre allows; `doctor` fails on any key from that centre's exclusion list. |
| **B4.2** | The text renderer. | Each centre prints its exclusions on its face, in words, at the foot of the output. |

### Phase 5 — confirm and doctor (no Notion)

| # | step | verification |
|---|---|---|
| **B5.1** | `lifeos confirm <line> <stage> --human <name>` + the design-law guard. | `lifeos read` alone creates **no** object with a non-null `stage` and a null `confirmed`; `confirm` refuses without `--human`; refuses a reading with zero held capacity; `--force` requires and records `force_reason`; the prior reading of that line moves to `_archive/` with a tombstone. |
| **B5.2** | `lifeos doctor` over the whole store. | Fails on each planted violation: an `a5.stage` key; an unconfirmed `confirmed` reading; a rung with `authored_by: "kosmos-import"`; a tombstone with no `INDEX.md` row. |

### Phase 6 — blocked on the Notion API

All six steps below require `curl -s -o /dev/null -w "%{http_code}" https://api.notion.com/v1/users`
to return `200`. Measured this session: **`000`, exit 7.** No step here is attempted until it does.

| # | step | why it is blocked | verification when unblocked |
|---|---|---|---|
| **B6.1** | `lifeos ingest --source notion` (Logbook `a1769af1-…`, 7,984 rows). | API unreachable | row count reconciles with the vault on `dedupe_key`; `Void` rows tombstoned, never deleted. |
| **B6.2** | Write the five Logbook properties: `Genre` (single-select, 4), `Genre Scope`, `Practice Form`, `Lesson Domain` (relation), `Drive`. | API unreachable; the operator must ratify the property set | schema read-back shows all five with the canonical option sets. |
| **B6.3** | The four axis Goal rows + `Current Stage` / `Reading State` in Trajectory (`38dc18ce-…`). | API unreachable; the 5→4 axis migration (AD-006) is outstanding | `lifeos publish` is idempotent: re-publishing the same rung writes nothing. |
| **B6.4** | Rebuild the `Lines` database 48 → 14 so `Lesson Domain` can resolve. | API unreachable | every `lesson_domain` value resolves to a row; `doctor` reports 0 dangling. |

**What is verifiable before Notion returns:** the entire pipeline from capture to a confirmed
stage, on the vault corpus, with the four axis Goals replaced by the JSON store. That is not a
partial deliverable — it is the whole loop with a different store, and it is what makes the
Notion steps a projection rather than a dependency.

---

## 6 · The failure modes

Each has a **defined behaviour**, not an exception. The rule throughout: a failure produces a
labelled state and a visible finding, never a fabricated number and never silence.

### 6.1 A genre is misassigned

**What breaks.** The row is read against the wrong parse plan, so it feeds the wrong lines, so a
line's stage moves for the wrong reason. This is the highest-frequency failure because genre is
the one required operator decision and the one the parser may default.

**Defined behaviour.**

1. The parser records `genre.inferred: true` and `rule: "default-branch"` whenever the genre came
   from anything other than `operator.genre`.
2. The line reading carries `evidence.inferred_genre_share` = the fraction of its evidence rows
   that are inferred.
3. If that share is **> 0.5**, the reading sets `provisional: true`.
4. A `provisional` reading **may be confirmed only with `--force`**, and the confirmation records
   `forced: true` plus the reason. It is printed as provisional on C2 for as long as it stands.
5. **Correction is a first-class event, not an edit.** `lifeos reparse --row <id> --genre <g>
   --human <name>` writes a new parsed row with `supersedes: <old row_id>` and moves the old row
   to `_archive/`. The correction is attributable and the old parse remains readable.
6. The `week` view's headline reports the inferred share, so a period built mostly on defaults
   reads as provisional before anyone acts on it.

**Why not just re-ask the operator per row?** Because that is a tax on the capture habit, which
the canonical model §7.1 and AD-003/AD-006 forbid. The cost is paid at the *reading*, where it
is visible, not at capture, where it would stop the habit.

### 6.2 A line has no evidence

**Three cases, three behaviours.** Conflating them is the single most damaging thing this system
could do, because each implies a different action.

| case | state | `stage` | what the operator sees | the action it implies |
|---|---|---|---|---|
| no ladder authored | `uninstrumented` | `null` | "cannot be read — no scale authored", link to C6 | author a ladder (C6) |
| ladder, no rows in window | `unread` + `state_reason: "no_capture"` or `"no_rows_for_this_line"` | `null` | "no evidence this period", the window that would be needed, the streams that would fill it | capture, or wait (C5) |
| ladder, rows, capacity failing | `measured` with a low median | a number | a stage, with `gaps` and `first_break` | act on the constraint (C4) |

**Non-negotiables.** `uninstrumented` and `unread` **never** contribute to an axis stage or to
A5. No arithmetic anywhere coerces them to `0`. `doctor` fails on any artefact where
`state != "measured"` and `stage != null`. A week in which every line is `unread` produces an
axis synthesis of `unreadable` — which is a statement about *evidence*, not about the person.

### 6.3 Two lines' evidence overlaps

**What breaks.** The canonical law says no row feeds two lines. Reality: a row often genuinely
bears on two ("I shipped it and got paid"). If both read it, the same fact moves two stages and
the system agrees with itself — the exact failure the red-team record (§4.2) identified for
craft/earning/stewardship.

**Defined behaviour.**

1. The parser assigns **one primary** line and any number of `also_evidences`. Only the primary
   is read by the stage core.
2. `also_evidences` rows are **searchable but never stage-moving**. They widen a search; they do
   not shift a median.
3. The stage core computes an **overlap matrix** per period: for every pair of lines, the fraction
   of one's evidence that is the other's primary or `also` evidence. Any pair above **0.20** sets
   `overlap: [<other line>]` on both readings, and the reading is still emitted.
4. The **craft / earning / stewardship triple is checked every period** as a hard gate: a row
   whose primary is one of the three and which also feeds another is a `contract.disjoint_lines`
   failure, not a warning.
5. Resolution is the operator's and is recorded: either reparse the row to a different primary, or
   declare the pair `jointly-evidenced` — which requires a **new AD**, because it changes the
   disjointness law in canonical §3.1. The system does not grant itself that exception.

### 6.4 The drive is wrong

**What breaks.** The drive flips the prescription: canonical §2's own example — *the same line at
the same stage with opposite prescriptions*, rest versus load. A wrong drive therefore produces a
confidently wrong action, and nothing in a stage reading would reveal it.

**Defined behaviour.**

1. **`drive.cell: null` is the default**, meaning `undetermined`. It is not a failure and is never
   counted as a grid cell. A row with no drive cue gets `null`.
2. **A cell with fewer than 3 rows in a period renders `thin`** and produces **no prescription**.
   The Drive Ledger prints the `undetermined` count beside the grid so the silence is quantified.
3. **Every prescription is rendered as a fork, not a verdict.** Where a line has both
   `agape-agency` and `eros-agency` evidence, C3 prints: *"if agape: rest · if eros: load"* —
   so a wrong drive is visible as an unresolved fork rather than an error.
4. **A drive claim is never the sole basis for an action.** The action requires the line reading
   (the stage) and the drive; if either is absent the action is withheld.
5. **F3 is measured every period.** C3 reports whether `A1 + agape-agency` and `A1 + eros-agency`
   produced *different* actions this period. If they never do across a period, the centre says so,
   and canonical falsifier F3 ("the drive layer is decoration — cut it") has a routine measurement
   instead of a one-off argument.

### 6.5 A week has no rows at all

**This is the live case**, not a hypothetical: the 2026-11-17 record measured zero rows logged in
W46 with four days elapsed, and the verifier's third failure is exactly this.

**What breaks.** Two opposite errors are available and both are wrong. Reading the silence as
*low* fabricates a decline. Interpolating across the gap fabricates a trend.

**Defined behaviour.**

1. Every line reads `state: "unread"`, `state_reason: "no_capture"`, `stage: null`. Every axis is
   `unreadable`. A5 is `unreadable` with `reason: "fewer_than_two_axes_measurable"`.
2. **A zero-row week breaks the slope rather than being interpolated.** `direction()` returns
   `insufficient` with `reason: "gap"` when the elapsed periods between two measured readings
   exceeds `max_gap_periods` (default 1). The baseline resets; a new trend needs two fresh
   measured periods.
3. **Three consecutive zero-row periods raise `capture_gap`** to the Week Desk, with a capture
   action — because three weeks of silence is a *capture* problem, not a diagnostic finding, and
   treating it as a finding would be diagnosing an absence of data as a fact about a life.
4. The Week Desk shows the gap as **days since the last row**, never as a stage or a zero.

---

## 7 · What in the canonical model cannot be implemented as written

Each item is measured, not asserted. None of these is a reason to change the canonical model;
they are the places where an engineer following it literally would produce a wrong number.

### 7.0 The canonical model says "fourteen lines" and enumerates fifteen

Before any of the below can be acted on, this has to be settled, because it changes what gets
built: the line registry's row count, `Lesson Domain`'s option set, and every "N of M" coverage
figure in this record.

**Measured.** The canonical model's §3 table enumerates, by axis:

| axis | lines | count |
|---|---|---|
| A1 physical | `vitality` · `form` · `rest` | **3** |
| A2 imm/subj | `attention` · `emotion` · `cognition` · `conation` · `meaning` | **5** |
| A3 relational | `bond` · `community` · `audience` | **3** |
| A4 material | `craft` · `earning` · `stewardship` · `operations` | **4** |
| **enumerated total** | | **15** |

while the same document's heading, its §Provenance ("fourteen lines"), §3.2 ("the resulting set —
14 lines") and §6 ("line — 14") all say **fourteen**.

**Where the error enters.** `2026-11-18-the-lines-derived.md` §4 enumerates **17** lines
(A1 3 + A2 6 + A3 3 + A4 4 + A5 1) while its own abstract and §3 say "sixteen". The red-team
record then cuts four (`regulation`, `evaluation`, `ultimate`, `self-revision`) and adds one
(`rest`): 17 − 4 + 1 = **14**. So "fourteen" is arithmetically reachable *only* if the starting
count is corrected from 16 to 17 first — but the corrected enumeration is 15, not 14, because
`evaluation` + `ultimate` collapse **into** `meaning` (a merge that adds a line rather than only
removing two).

**What I did about it.** This record uses **fifteen** throughout, because the enumeration is the
construct and the count is its shadow. Every "N of M" figure here is against 15. The quorum
arithmetic is unaffected (it is per axis: A1 3→2, A2 5→3, A3 3→2, A4 4→3).

**What it blocks.** The line registry row count, `Lesson Domain`'s option set, and the `Lines`
database rebuild (B6.4) all need one number. **This is an operator decision, not an engineering
one**, and it is the same decision the Notion-side record raises as its D1. Until it is taken,
nothing that enumerates the lines should be built.

### 7.1 Fourteen of the fifteen lines have no stage science, and the ladder is the corpus's, not the lines'

The canonical model §5 keeps the 17-rung ladder as "the corpus's contribution" and says line
boundaries are not inherited. Correct as far as it goes — but the corpus's cells are keyed to its
**own 48 lines**, which map to the superseded five axes (`psychological`, `spiritual`, `social`,
`resourcefulness`, `systemic` — `_kernel/stage_library_manifest.json`, `axis_of_line`).

Measured against the canonical fifteen:

| check | result |
|---|---|
| canonical lines present in the corpus line set | **1 of 15** (`meaning`) |
| …and that one is the same construct | **no** — corpus `meaning` is `culture · LL`, "symbolic and hermeneutic meaning-making"; canonical `meaning` is A2, "what is held as worth wanting and as final". A false friend. |
| canonical lines with ≥1 cell at ≥1 rung | **0 of 15** |

So §7.2's "read from" column describes a reading that is available for **no line**. This is why
the build sequence opens with ladder authoring (B1.2), and why `uninstrumented` is a structural
state rather than an edge case.

### 7.2 `attention`'s reading rule has no minuend

§3.1 rule 3: the level comes from **deliberate focus**; media/capture rows are the **subtractor**.
The rule is sound and the subtractor exists and is large. The deliberate-focus side does not:

| side | streams | rows |
|---|---|---|
| subtrahend (capture) | Reels 611 · Gaming 364 · Anime 358 · Videos 195 · Series 69 · Social Media 28 · Media 1 | **1,626** |
| minuend (chosen focus) | Work session 7 · Learning 1 | **8** |

An 8:1,626 ratio is not a stage signal; it is a statement that the chosen-focus stream has never
been used. Until a deliberate-focus stream exists, `attention` can report its capture load but not
its level, and must read `uninstrumented` (or `unread`) rather than a ratio.

### 7.3 `stewardship` is declared a stock-and-flow line with one stock row

§3.1 rule 1 and §7.2: `stewardship` reads **balances vs flows**. Measured: `Expense` 744 rows,
`Runway snapshot` **1** row. A stock/flow discipline with n=1 stock is not computable, and
canonical §9 does list it as thin — but §7.2 still presents it as a live read. The honest state is
`uninstrumented` for the stock leg.

### 7.4 `community` is not thin — its declared stream is empty and its apparent evidence is another line's

§7.2 reads `community` from "group events". The `Community` stream has **0 rows**. The 811 rows
that look like community evidence are `Socialize` (668) + `Meeting` (143), which are one-to-one
ties — i.e. **`bond`**. Reading `community` from them would make `bond` and `community` agree with
each other by construction, which is canonical falsifier 1 for the A1 pair generalised.

### 7.5 `craft`'s evidence is two orders of magnitude smaller than stated

`2026-11-18-the-lines-derived.md` §4 gives `craft` "work sessions (700+)". The `Work session`
stream holds **7 rows**; the whole `systems` dimension holds **9**. The 700+ figure does not exist
in either store. `craft` is uninstrumented on current evidence.

### 7.6 The genre counts did not reproduce, and the guard cited for them tested a superseded taxonomy — **both fixed in `767c1e8`**

**Status: closed.** This was found during this record's research, independently confirmed by the
operator, and fixed in commit `767c1e8` while this record was being written. It is recorded here
because the *shape* of the defect is the reason B0.1 exists as a step, and because a reader must not
re-derive the old numbers.

**What was wrong.** `scripts/check_genre_coverage.py` declared six genres
(`dream / meditation / practice / relapse-log / day-review / reflection`) — the set the canonical
model **superseded** — and passed all four of its own checks. It printed `OK` while testing nothing
about the canonical four: a **vacuous pass** that manufactured false confidence, because anyone
running it would conclude the genre layer was verified. Mapped onto the canonical four its output
was **review 40, practice 5, dream 16, relapse 14**, against canonical §4.4's published
**review 44, dream 16, relapse 15** — figures carried over from a three-genre collapse and never
recomputed.

**What it is now.** The guard declares the canonical four with precedence
`dream > practice > relapse > review`, carries the `scope` and `form` discriminators, and asserts
the corrected counts as a baseline (its A6) so corpus growth breaks the guard rather than silently
staling the table. Canonical §4.4 now reads **review 40 · dream 16 · relapse 14 · practice 5 = 75**
and says so with the correction recorded in place.

**Why it is still in this list.** Because it is the worked example of the failure this whole record
guards against: *a check that passes while measuring the wrong thing is worse than no check*. B0.1
is the step that keeps it fixed.

### 7.7 Falsifier F7 has fired — and is now ratified in the canonical model

**Status: ratified.** Canonical §4.5 now records it.

F7 says: if `review` scope cannot be reliably assigned at write time, A2's unit of reading is
undefined. Measured on the 40 review entries: the rule assigns `scope=day` to **10** and
`scope=episode` to **30** — the default absorbs 75%. The discriminator is the opening phrase, not
the content: canonical §4.5's own table shows *"A great day. Life has been out of tune…"* and
*"I had been feeling exhausted the whole day"* both landing on `episode` despite summarising a whole
day. Same content, opposite unit of reading, decided by wording.

**The consequence, which this record implements.** `Genre Scope` is an **operator field with a
parser-proposed default** (canonical §4.5), and a row whose scope was defaulted carries
`genre_inferred: true` (§2.1) so the reading can be marked `provisional` and forced only with a
recorded reason (§6.1). An opening-phrase heuristic never silently sets the unit A2 is counted in.

### 7.8 A5 is specified as a slope over quantities that do not yet exist

§1 and §5.3 define A5 as whether A1–A4 are rising together. With 14 of 15 lines uninstrumented,
no axis has a stage, so there are no slopes, so A5 is `unreadable` — permanently, until ladders are
authored. That is the correct behaviour and it is what §3.8 implements, but an engineer reading
§7.2's table would expect to compute a slope and would have to invent one.

### 7.9 "One ladder for every line" is numerically true and substantively false

The 17 rungs are shared, but the corpus's cell content behind them is written for the corpus's
lines. The rung *names* (Prehension, Irritability, … Meta-cross Violet) and the shape bands
(§5) transfer; the *capacity statements* do not. §3.2's ladder files are where the 15 lines get
their own capacity statements, authored one rung at a time.

### 7.10 Multi-select axes (R2) cannot be stored in the Logbook as currently shaped

`Logbook.Dimension` is a **single-valued formula** derived from `Type`
(`if(prop("Type")=="Activity" or … "body", …)`). A row that is genuinely both A1 and A2 — *"I
slept badly and feel awful"*, the canonical model's own §1.1 example — is `Type = Activity` →
`body` and cannot also be `mind`. R2 requires either a Notion schema change or, as here, deriving
axes at parse time from `body` + the parse plan and treating `Dimension` as advisory provenance.

### 7.11 `Lesson Domain` cannot resolve until the Lines database is rebuilt

§7.3 makes `Lesson Domain` a Notion **relation to a line**. The Lines database holds the corpus's
48 lines, none of which is `conation` or `stewardship`. Until B6.4 runs, the property has nothing
valid to point at.

---

## 8 · What I deliberately left out

| left out | why |
|---|---|
| **Stage science content** — the 15 × 17 capacity statements | The canonical model §9 names it as unwritten and says inventing it is the failure mode. This record specifies the *mechanism* (C10) and the file shape (§3.2), not the content. |
| **Notion schema migration steps** (property types, option sets, view filters) | Blocked on the API and on the operator's ratification of a property set. Specified as B6.2, not as a migration script. |
| **The decision-model prompts** | `lens_decide.capacity_questions` already owns them; this record fixes the *contract* (rung capacity + evidence → probability) and keeps the existing thresholds. |
| **Any UI beyond text + JSON** | Six centres render to stdout and to `views/*.json`. A Notion or web surface is a projection of those view models and is not specified here. |
| **Multi-tenancy, auth, sync, scale** | One person, by constraint. |
| **Scheduling infrastructure** | One `cron` line, or the operator runs it. |
| **The genome's internal schema** | I specify the seam (`lifeos_key`, `axis`, `next_rung`, the `stage-goals` view) and leave goal-pipeline's own kinds alone. |
| **Parser calibration** — a labelled corpus for genre/line assignment | None exists. B0.1 makes the genre counts checkable; a labelled set for *line assignment* is the missing instrument and I did not invent one. Flagged as the weakest contract (§9.2). |
| **The financial cluster / ALM** | Only `stewardship`'s stock-leg problem (§7.3) is in scope. Whether the Notion financial cluster survives is another record's decision. |
| **Retro / repair loops for this stack** | Holon's own kernel concern, not the Life-OS's. |

---

## 9 · Honest limits

### 9.1 The component most likely to be unnecessary: **C9 publish**

**The argument for cutting it.** The JSON store is authoritative (§1.3). Every centre renders from
it. Notion is a *projection* — and a projection that has **never successfully run**:
`lens.py:_publish_to_lifeos` exists, is idempotent, has four guards, and the 2026-11-17 record
measures **0 confirmations ever executed live**. Meanwhile the operator's actual surfaces are the
Notion pages, and the goal-pipeline genome joins to them by `lifeos_key`.

**Why I kept it.** Because the genome's `stage-goals` view and the axis Goal rows are where the
operator's *work* lives, and the whole point of a stage is to change what work is committed to. If
C9 is cut, the stage stays a local artefact and the "act" in *capture → parse → store → synthesise
→ read → act* has no path back into the work graph. It is last in the build order (Phase 6) for
exactly this reason: it is the first thing to drop if the JSON renderer becomes the surface the
operator actually reads, and it must never be more than a projection — no write-back path, ever.

### 9.2 The weakest contract: **the parsed row's line assignment**

`lines[]` with one `primary` is where model judgement enters with **no calibration set at all**.

- There is no labelled corpus for "which line does this row feed". The genre guard exists (and is
  itself broken, §7.6); nothing equivalent exists for line assignment.
- The canonical disjointness law is normative and real prose violates it constantly. Forcing one
  primary is a compromise, and the `also_evidences` escape hatch means the parser's error is
  invisible: the row still parses, the line still reads, nothing fails.
- Every downstream claim inherits it. A misassignment moves a stage, which moves an axis, which
  moves A5 — and nothing in the record shows where it entered.
- The overlap matrix (§6.3) detects *systematic* overlap between a pair of lines, but a single
  misassigned row is below its threshold by construction.

**What would make it stronger.** A few hundred rows hand-labelled with a primary line, held out,
and a reported agreement rate on `lifeos doctor` — the same discipline the corpus-classification
skill applies before anything downstream consumes a classifier. I did not build it because
inventing a labelled set is the same error as inventing stage science.

**Second weakest, for the record:** the axis quorum (`max(2, ceil(0.6 × len(lines)))`, §3.7). It
is a stated, tunable parameter with a visible consequence, printed every period — arbitrary, but
*legibly* arbitrary, which is the difference between it and the line assignment.

### 9.3 What I would watch first

Not a stage. **`ladder.coverage` on `doctor` moving from 0 of 15 to 1 of 15** (B1.2). That single
number is the first honest evidence that the system can read anything at all, and until it moves
every other number in this design is a mechanism with nothing behind it.