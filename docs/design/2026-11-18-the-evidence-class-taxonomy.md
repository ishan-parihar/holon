---
status: proposal
date: 2026-11-18
description: "Why the four journal genres do not generalise, what the evidence actually shows across all 41 Logbook streams, and the taxonomy that replaces them: evidence class (measured/mixed/narrated) as the parse mechanism, the reading plan (axis, line, unit, role) as a function of the stream, and genre demoted to a sub-vocabulary of narrated rows. Includes the complete 41-stream mapping, the schema delta, the code delta, and what is superseded."
tags: [life-os, taxonomy, evidence-class, genres, logbook, stage-diagnostics]
supersedes: []
relates_to: [2026-11-18-the-canonical-lifeos-model.md]
---

# The evidence-class taxonomy

**Status: proposal. Nothing here is ratified.** The canonical model
([the canonical lifeos model](2026-11-18-the-canonical-lifeos-model.md)) is untouched by this
document. Where the two disagree, the canonical model wins until the operator ratifies an
amendment (its §10), which takes a new `AD-NNN`. §6.3 is drafted in the form that amendment
would take.

**The question this answers.** The operator's: *"The current 4 genres types do not sound
generalizable for all the axes/drive geographical and level-hierarchical topology?"*

**The one-line answer: (c).** The genre concept is not wrong, it is **mis-scoped** — it is a
parse plan for prose, promoted to a parse plan for every row. The generalisation is to separate
the three slots a parse actually needs (evidence class, reading plan, narrative kind) and let the
**stream** own two of them, so the operator's single required choice disappears entirely.

**Coverage: 41 of 41 streams placed**, each to exactly one line, with a unit, a class and a
parse plan. §3 is the proof.

---

## 1 · The derivation

### 1.1 What a genre is for, stated precisely

The canonical model's own test (§4): a genre earns its place only if knowing it **changes the
parse** — which lines the entry is read against, or the unit the reading is counted in.

So a parse plan is a tuple, and the genre table is one column of it:

```
parse(reading) = ⟨ class        how the value is obtained   (arithmetic | interpretation)
                    lines        which capacities it feeds
                    unit         what the reading is counted in
                    directives   what it may NOT be read for
                    role         whether it owns rows or derives over other lines' rows ⟩
```

The four genres each set *some* of these. `review` sets `unit` (episode/day). `practice` sets a
**directive** (a `state` report is read for level; an `intention` is read for follow-through and
never scored as an attainment). `dream` and `relapse` set **directives** too. None of the four
sets `lines` — that is constant per genre — and none sets `role`.

That is the diagnosis in one line: **the four genres are four different slots of the parse,
welded into one single-select.** A welded slot forces every row to answer a question that only
applies to some rows, and it makes the categories overlap (a relapse entry is also a review;
a dream is also a review), which is why the guard needs a **precedence order** to be a function
at all.

### 1.2 Measurement 1 — the genre model's actual coverage of the Logbook is 2 rows in 4,871

| quantity | measured | how |
|---|---|---|
| streams in the Logbook | **41** | `_kernel/streams_snapshot.json` |
| rows across those streams | **4,871** | same file, summed |
| streams with zero rows | **16 of 41** | same file |
| rows in the **7 mind/spirit streams** (`Reflection`, `Frame revision`, `Mood`, `Dream`, `Decision`, `Friction`, `Practice`) | **2** (both `Dream`) | same file |
| **share of Logbook rows a genre can be applied to today** | **0.04%** | 2 / 4,871 |
| journal entries the genre set was derived from | 86 (75 real, 11 stubs) | `scripts/check_genre_coverage.py` |

The 16 empty streams are `Agent run`, `Build or audit`, `Community`, `Connection`, `Decision`,
`Frame revision`, `Friction`, `Milestone`, `Mood`, `Practice`, `Reflection`, `Skill`, `Symptom`,
`System build`, `Vitals`, `World`.

The five streams that hold the canonical genres' home material — `Reflection`, `Decision`,
`Friction`, `Practice`, `Frame revision` — are **all empty**. The journal corpus that produced
the 40/16/14/5 counts is a set of markdown files with `channel: mind`; those 86 entries are not
rows in those five streams. So the genre taxonomy was **induced from a corpus that is not in the
database it is supposed to parse**, and applied to a database where its home streams hold 2 rows.

That is the gap, measured: not "genres are wrong" but **genres are total over 75 prose files and
undefined over 4,869 rows**.

> **A note on the brief's own list.** The task named six narrative streams — *Reflection, Frame
> revision, Mood, Dream, Decision, Milestone*. The snapshot has **seven** mind/spirit streams:
> those six **plus `Friction`**, and `Milestone` is `Type: System, Dimension: systems`, i.e. an
> A4 stream, not a narrative one. The snapshot also carries three streams the brief's taxonomy of
> the Logbook does not list at all: `Chores` (214 rows), `Friction`, `World`. Measured, not
> assumed: the mapping in §3 is built from the snapshot's 41 names, because a hand-written list of
> 41 is exactly how a stream goes unmapped.

### 1.3 Measurement 2 — the streams are not narratives, and three are not even one class

Grouping all 41 streams by their `Type`/`Dimension` gives the shape of the actual corpus:

| class | streams | rows | share of rows |
|---|---|---|---|
| `measured` | **19** | **3,586** | 73.6% |
| `mixed` | **16** | **1,283** | 26.3% |
| `narrated` | **6** | **2** | 0.04% |
| total | 41 | 4,871 | 100% |

Class definitions and the boundary test are in §2.2; the per-stream assignment is §3.

Two things follow immediately.

**(i) The narrative side is 0.04% of the data.** Any taxonomy whose primary discriminator is
"narrative vs not" spends its whole vocabulary on 2 rows and says nothing about 4,869.

**(ii) There is a third class, and it is 26.3% of the data.** 1,283 rows sit in streams that
carry *both* a measured quantity and prose whose reading changes the line's answer —
`Socialize` (668), `Meditation` (248), `Meeting` (143), `Work session` (7), and 12 more. A
two-way split (the operator's option (b)) has no cell for them: they are neither "the value is
the measurement" nor "needs a parse plan". They need **both parse mechanisms, kept apart**.
That is why the answer is (c) and not (b) — see §2.6 for the full argument.

### 1.4 Measurement 3 — the unit of reading does not follow the axis, so (a) is false

Option (a) — one genre set per axis — requires the parse to be a function of the axis. It is
not, and the schema's own documentation says so. `Streams.Shape` is defined as:

> **Point** = An instant or a day (**a spend, a meal, a mood**). May only be counted.
> **Interval** = a span with a start and an end (**sleep, a work block**). May be summed.

Three axes in the first example (spend = A4, meal = A1, mood = A2), two in the second (sleep =
A1, a work block = A4). The same Shape — the same arithmetic — across axes. Meanwhile inside
**A1 alone**, the nine A1 streams need two different units of reading (`span` for `Sleep`, `Nap`,
`Sleep session`; `event` for the other six) and **four different `Unit`s** — minutes, kcal, a
clinical reading, a count — so the arithmetic differs four ways inside one axis while `Sleep`
(A1) and `Work session` (A4) share `span` + minutes across two. One axis is not a parse.

The mapping makes it exact:

| axis | streams | units used |
|---|---|---|
| A1 | 9 | `span` ×3, `event` ×6 |
| A2 | 16 | `event` ×8, `episode` ×6, `span` ×1, `day` ×1 |
| A3 | 4 | `span` ×2, `event` ×2 |
| A4 | 12 | `event` ×7, `span` ×4, `balance` ×1 |

**No axis has one unit and no unit belongs to one axis.** A per-axis genre set would be a
derived table — `f(stream) = axis` then `g(axis) = plans` — with no operator-facing distinction
anywhere in it. It multiplies the vocabulary by five and adds no information. **(a) is dead on
measurement, not on taste.**

### 1.5 Measurement 4 — the unit of reading is not derivable from the stream's dimension either

The Logbook's own `Dimension` formula maps `Type` → one of six dimensions. If axis were a
function of dimension, the mapping would be `body→A1, mind→A2, spirit→A2, social→A3,
resources→A4, systems→A4`, and no stream could ever disagree. **Ten streams do, holding 1,842
rows — 37.8% of the Logbook:**

| stream | dimension says | must be read as | rows | why |
|---|---|---|---|---|
| `Reels` `Videos` `Anime` `Series` `Gaming` `Social Media` `Media` | body → A1 | **A2** | 1,626 | they are `attention`'s **subtractor**, and `attention` is an A2 line (canonical §3.1 rule 3) |
| `Chores` | body → A1 | **A4** | 214 | 214 chores read as physical capacity would inflate `form`; as upkeep they are `operations` |
| `Sleep session` | systems → A4 | **A1** | 1 | its Value is a duration; if it is a system event and not a sleep span, the stream is mis-typed |
| `Learning` | systems → A4 | **A2** | 1 | `Learning` is a cognitive capacity, not a made system |

So **axis = f(stream)**, with `Dimension` as the *default* for a new stream and a published
override list. That is the first derived rule of §2, and it is the reason the stream table has
to exist as a real artifact rather than as a formula: a formula cannot represent a deliberate
override, and 37.8% of the rows need one.

### 1.6 Measurement 5 — the four genres are not a partition

Three independent signs, all from the guard and the corpus:

| sign | measured | what it means |
|---|---|---|
| the guard declares a **precedence order** | `dream > practice > relapse > review` (script docstring) | a partition needs no order; precedence exists only to make overlapping categories into a function |
| `review` is the **default** genre | **40 of 75** real entries = **53%** | a category that is "everything not otherwise marked" is a bin, not a class |
| `review`'s scope is **assumed**, not read | **34 episode / 6 day** = **85%** defaulted (guard, 2026-11-18) | A2's unit of reading is set by an opening-phrase heuristic, and the heuristic's own falsifier F7 says so |

The default share is the clearest single number. The guard's A1 check passes at a **75% ceiling**
with an actual 53% — meaning the guard would still pass a taxonomy that left three-fifths of the
corpus in the residual bin. A check that cannot fail for the defect it exists to catch is the
same vacuous-OK pattern the script was rewritten to remove (its own §"WHY IT WAS REWRITTEN").

And the published number is already stale: canonical §4.5 reports `day` on **10** of 40 reviews
and `episode` on 30; the guard today measures **6 / 34**. The document's measurement has drifted
from its own guard without either being updated. (The guard asserts genre *counts* in A6 but only
*reports* the scope split, so nothing fails.)

### 1.7 Measurement 6 — one line is defined as a difference, so "owns rows" is not universal

Canonical §3.1 rule 3 and §7.2: `attention`'s level comes from **deliberate focus**, and
media/capture rows are the **subtractor**. That makes `attention` the one line whose value is a
function of rows owned by *other* lines: `craft`'s work sessions are its numerator, the seven
media streams are its subtractor. Canonical §7.2 assigns work sessions to `craft` **and**
`attention`'s numerator at the same time — a direct violation of its own §3.1 rule 1
(*"No row feeds two lines"*).

The resolution is not to pick one, and it is not a new line. It is to distinguish two **roles**:

- **`owns`** — rows are read against this line and no other (14 lines).
- **`derives`** — the line reads rows owned by other lines and owns none itself
  (`attention`, and `A5` which reads rungs rather than rows).

Then rule 1 holds literally (each row has exactly one owner) and `attention` still has a
numerator. §2.4 R8 is that rule.

### 1.8 The boundary: the strip test

The class question is *does the value need interpretation?* — which is vague until it is
operational. The test that decides it, and which I applied to all 41 streams:

> **The strip test.** Remove the row's title and body, leaving only its properties
> (`Value`, `Unit`, `Duration`, `Involves`, `Date`). Ask whether its line still has a reading.
>
> - **Yes, fully** → `measured`. The value is the measurement.
> - **No, nothing survives** → `narrated`. The prose is the only evidence.
> - **Partly** — a quantity survives but the line's stage question is only half answered →
>   `mixed`.

Worked examples, all real streams:

| row | after stripping the prose | class |
|---|---|---|
| a sleep row, `Value 7.2 Unit min` | 7.2 h of sleep. `vitality`'s question (*recovering or degrading?*) is answerable from the series alone | `measured` |
| an expense row, `Value 480 Unit INR` | 480 out. `stewardship` is answerable | `measured` |
| a reflection row | nothing — no property carries a reading | `narrated` |
| a dream row | nothing | `narrated` |
| a `Socialize` row, `Involves 1 person, Duration 3 h` | who and how long; **not** *depth and repair*, which is what `bond` asks | `mixed` |
| a `Meditation` row, `Value 20 min` | 20 minutes of sitting; not what the sitting was *for*, which is what `meaning` asks | `mixed` |
| a `Workout` row, `Value 60 min` | load and duration; `form`'s question (*capacity rising or maintained?*) is answerable from the series | `mixed` — the prose supplies why, and this is the weakest `mixed` cell; see §8 |

Two properties of the test worth stating, because they are what make it a *rule* and not a
taxonomy:

1. **It is per (row, line), not per row.** Since §2.3 R6 gives each row exactly one line, it
   collapses to a property of the row. If R4 is ever relaxed, the class becomes per-reading and
   the parse plan must be selected per reading — which is the honest consequence, not a defect.
2. **It is checkable by someone other than its author.** Hand a reader the row with the prose
   deleted and ask what the line's reading is. No judgement about vibes required.

The measured split (19 / 16 / 6) is the result of applying it to all 41 streams; §3 is the
worksheet. **The class of the 16 `mixed` streams is the least secure part of this document** —
see §8.

### 1.9 What the corpus adds on the narrative side

From the 75 real journal entries (11 stubs excluded):

| measure | value | note |
|---|---|---|
| `channel` | **`mind` on 86 of 86** | the narrative corpus is entirely inside one dimension; it never exercises A1/A3/A4 |
| `entry_type` | `subjective` on 86 of 86 | same |
| mean length | 93 words (median 69, range 8–312) | matches the canonical §4.1 claim of 88–91 |
| self-reference | 8.6 per entry (mean) | matches the canonical §4.1 claim of ~8.5 |
| entries containing a digit | **24 of 75** | prose routinely carries quantities — *"for around 30 mins"*. They are **annotation**, never a value (N4) |
| entries carrying an evaluation word | 30 of 75 | *should / must / failed / worthless / guilt / discipline* |
| rows carrying a scalar (`mood:`, `energy:`) | **14 scalar fields, all inside the 11 test stubs; 0 on real entries** | the one attempt to put an instrument inside a journal row has **never been run on real data** |

The last row is the most useful thing in the table for §4. An optional numeric field added to the
narrative surface has been sitting there producing nothing but stubs. **Do not add another one
and expect it to be filled.**

### 1.10 The verdict on (a), (b), (c)

| option | verdict | the measurement that decides it |
|---|---|---|
| **(a)** extend genre to every axis | **false** | §1.4: no axis has one unit, no unit belongs to one axis; `sleep` (A1) and a work block (A4) share `Shape::Interval` in the schema's own examples |
| **(b)** replace genre with narrative vs instrumented | **half true, insufficient** | §1.3: a third class holds 26.3% of rows (1,283) and has its own parse rules; and (b) leaves the *unit of reading* — the one thing genre existed to supply — unassigned |
| **(c)** separate the slots; let the stream own the derivable ones | **adopted** | §1.2 + §1.5: axis, line and unit are all functions of the stream for 41 of 41 streams, so they are not operator decisions at all |

---

## 2 · The taxonomy

Rules, not prose. Every rule is checkable by a test (§5) or by reading §3.

### 2.1 The three slots

```
row ──► ⟨ evidence class ⟩  ──►  ⟨ reading plan ⟩  ──►  reading  ──►  (synthesis: axis, drive, stage)
          how the value is         axis, line, unit, role,
          obtained                 directives          │
                                                 narrative kind (narrated rows only)
```

| slot | values | who sets it | may it be a per-row operator choice? |
|---|---|---|---|
| **evidence class** | `measured` \| `mixed` \| `narrated` | derived — `f(stream, has_prose)` | **no** |
| **reading plan** | axis (4) · line (15) · unit (5) · role (2) | derived — `f(stream)` | **no** |
| **narrative kind** | `review` \| `dream` \| `relapse` \| `practice` | derived from the stream; **one operator flag** where no stream owns it | only `relapse` (§2.5) |

### 2.2 R1–R3 · the classes and their parse plans

**R1 — Evidence class.** Every row is exactly one of:

| class | test | parse mechanism | rows today |
|---|---|---|---|
| `measured` | the strip test returns the line's full reading | **arithmetic** | 3,586 |
| `mixed` | a quantity survives *and* the line's question is only half answered | **arithmetic + interpretation, kept apart** | 1,283 |
| `narrated` | nothing survives | **interpretation** | 2 |

**R2 — `measured`: plan P0.** The parse is arithmetic under four rules.

| # | rule |
|---|---|
| M1 | Sum only within one `Unit`. `INR`, `min`, `kcal` and a 1–5 score never enter one sum. |
| M2 | A **balance** is diffed against the prior balance. It is never summed with flows, and a balance row is never added to another balance row's amount. |
| M3 | A **counted-only** stream contributes a count and never an amount (`Transfer`). |
| M4 | A row feeds exactly one line — the line its stream declares (R6). A `derives` line (R8) may read another line's rows without owning them. |

**R3 — `mixed`: plan P1.** Both mechanisms run, and the result is a pair, never a blend.

| # | rule |
|---|---|
| X1 | The **field sets the level**; the prose supplies the **antecedent** and the **direction**. Neither substitutes for the other. |
| X2 | Never average, sum or otherwise merge the field and the prose into one score. A merged score is unfalsifiable: you cannot tell which half moved. |
| X3 | Field missing, prose present → the line reads **`unmeasured`**, never a low rung. An absent instrument and a bad reading call for opposite actions. |
| X4 | Prose missing, field present → the reading is **`partial`**: the level is known, the cause is not. `partial` is a distinct state from `unmeasured`. |

**R4 — `narrated`: plan P2.** Interpretation under five rules.

| # | rule |
|---|---|
| N1 | Read **only** against the lines the stream declares. Never against a line the stream does not name — this is what makes the dream's *"never for evaluation"* a structural property rather than a warning. |
| N2 | The unit comes from the row's `Unit Of Reading`. Absent → **`unscoped`**, counted in its own bucket, **never folded into `episode` or `day`**. (Canonical F7, and the reason `review`'s 85% default is a defect rather than a nuisance.) |
| N3 | Subtractive directives are absolute: a `dream` is never read for evaluation; a `relapse` is never read as narrative quality; a capture stream is never `attention`'s numerator. |
| N4 | A quantity inside prose is **annotation, never a value**. It may not enter an amount. (24 of 75 entries carry one.) |
| N5 | A `Frame revision` is readable **only paired** with a prior `meaning` reading in the same window; unpaired → `unpaired`. (Canonical §3.2 assigned frame-changes to A5 as slope; pairing is how one row serves both statements without owning two lines.) |

### 2.3 R5–R7 · the reading plan is a function of the stream

**R5 — Axis.** `axis = f(stream)`. The `Dimension` formula is the default for a new stream; a
deliberate override is legal and must be listed in the stream table with a reason (four exist:
§3, flagged). **Axis is never chosen at capture and never parsed from prose.**

**R6 — Line.** `line = f(stream)`, one line per stream, never two (canonical §3.1 rule 1). Where
a stream's line depends on a row property rather than on the stream, the rule is written as a
function of that property and the property must already exist in the schema:

| stream | line rule |
|---|---|
| `Meeting` | `Involves` cardinality = 1 → `bond`; > 1 → `community` |

That is the only one of the 41 that needs a per-row discriminator, and it uses a property the
Logbook already has (`Involves`). No new capture field.

**R7 — Unit.** `unit = f(stream)`, one of five:

| unit | meaning | arithmetic | streams |
|---|---|---|---|
| `event` | one row = one data point | count | 23 |
| `span` | one row = a duration | sum, union overlapping spans | 10 |
| `episode` | one row = one episode of prose | count, **de-duplicated against the day row** | 6 |
| `day` | one row summarises a whole day | count; **collapses the episodes inside it** | 1 |
| `balance` | a stock at a time | diff, never sum | 1 |

**`week` is not a unit and no stream needs it (measured: 0 of 41).** A unit is a property of a
row; a week is a *window* a reading is taken over. The Logbook already computes the window:
`Period` is `formatDate(dateStart(prop("Date")), "GGGG-[W]WW")`, matching `Cadence.Key` for
`Type=Week`.
Conflating them is how "per week" ends up as a per-row choice nobody can make.

### 2.4 R8–R9 · roles, and the one line that owns nothing

**R8 — Role.** Each line is `owns` or `derives`.

| role | meaning | lines |
|---|---|---|
| `owns` | rows are read against this line and no other | 14 |
| `derives` | reads rows owned by other lines; owns none | `attention`, and `A5` (reads rungs) |

**R9 — Consequence.** `attention`'s plan is not P0/P1/P2 but **PA**: numerator = the spans of the
lines that own focus rows (`craft`, and `cognition` where a session is chosen focus); subtractor
= the seven capture streams; the result is floored at 0 and is `unreadable` when the numerator
is 0 (canonical §3.1 rule 3, already implemented as `lens_model.attention`). Which lines count as
the numerator is a synthesis-layer choice; what this document fixes is that the capture streams
are **never** in it.

### 2.5 R10–R12 · narrative kinds: what survives of genre

**R10 — The four names survive, demoted.** They are the sub-vocabulary of rows whose reading has
a prose component (`narrated` + `mixed` — a `measured` row has no kind and `narrative_kind_of`
returns `None`), and they are **not** a partition of the Logbook:

| kind | discriminator | reads | directive |
|---|---|---|---|
| `review` | **scope**: `episode` \| `day` | `emotion`, `cognition`, `meaning` | the unit *is* the discriminator (R7) |
| `dream` | — | `meaning` (+ `attention` as annotation) | never evaluation (N3) |
| `relapse` | — | `conation` | counted as **frequency + antecedent**, never as narrative quality (N3) |
| `practice` | **evidence**: `state` \| `intention` | state → `meaning`; intention → `conation` | an intention is never scored as an attainment |

**R11 — Kind is derived from the stream.** `Reflection`, `Mood`, `Decision`, `Friction` →
`review`. `Dream` → `dream`. `Practice` → `practice`. `Frame revision` → `review` with the
pairing rule N5. `Meditation` → `practice` (state).

**R12 — The one unstreamable kind is `relapse`.** There is **no `Relapse` stream among the 41**
(measured), and `tools/classify_streams.py`'s Mind rules contain **no relapse marker**
(`dream`, `mood`, `energy`, `conflict`, `shadow`, `audit`, `decision`, `friction`, `journal`,
`subjective`, `observation`, `rumination`, `realign`) with `Mind → Reflection` as the default —
so a relapse row is **silently filed as `review`** and its count is lost into A2's episode
reading. This is the single place where an operator decision is genuinely load-bearing, so it is
the single operator field the taxonomy keeps:

> **`Counts, not read`** (checkbox, optional, narrated/mixed rows only). Set → the row is a
> `relapse`: counted as frequency + antecedent against `conation`, excluded from A2's episode
> count.

The alternative — mint a `Relapse` stream — is cleaner and is the recommended follow-up (§6.4);
the flag is what is implementable without a schema migration, and it is one checkbox on a subset
of rows rather than one required select on all of them.

### 2.6 R13 · why (b) is not enough, precisely

The operator's (b) is right that the primary discriminator is narrative vs instrumented, and
this document keeps that as R1. It fails as a *replacement* for genre in three specific ways:

1. **It has no cell for `mixed`** — 16 streams, 1,283 rows, 26.3% of the Logbook. Under (b)
   they must be forced into one class, and whichever they go into produces a wrong reading:
   as `instrumented` their prose is ignored (`bond` becomes "duration with people", which is
   not depth); as `narrative` their duration is ignored (`vitality` from a sleep *story*).
2. **It does not supply the unit of reading** — the one thing genre existed to supply. (b)
   says "define the parse plan only for the narrative side", but the instrumented side still
   needs M2 (balance vs flow), M3 (counted-only) and R8 (`owns` vs `derives`). Those are parse
   rules, not arithmetic. The arithmetic is already fully determined by `Shape` + `Unit`;
   ownership is not.
3. **It treats the parse as one thing.** The evidence shows the parse has ≥3 independent slots,
   and the genre model's actual defect is that one select was carrying all of them. A
   two-class replacement keeps the same shape of error with different labels.

### 2.7 R14 · what must never enter the parse

Three candidate inputs, each refuted by the topology the operator named:

| input | verdict | why |
|---|---|---|
| **Drive** (eros/agape × agency/communion) | **never in the parse** | A drive is *why the movement happens*; it selects an **action**, not a reading. If it entered the parse, one row would yield two readings from one evidence set — the same defect as multi-line ownership. The drive layer is also uninstrumented (canonical §9, F3 unwatched): a parse rule keyed on an unmeasured value is an assumption inside the reading. Drive belongs on the **Synthesis** row, where a judgement about a period is already recorded (`Direction`). |
| **Stage / rung** | **never in the parse** | A rung is a function of the reading, never an input to it. If it were an input, A5 — defined as the slope *of rungs* — would be circular. Also measured: 14 of 15 lines have no stage science, so a parse that needed a rung could not run at all. |
| **Axis geography** | **never in the parse** | §1.4: no axis determines a unit. The axis is an *output* of the reading plan, not an input to it. |

This is the direct answer to *"does it generalise across the geographical and level-hierarchical
topology?"*: **it must not, and the reason is that both are downstream of the parse.** Geography
(axis) is where a reading lands; level (rung) is how far it got. A discriminator that varies by
destination or by magnitude is not a discriminator, it is a coordinate.

---

## 3 · The complete stream mapping

Every stream in `_kernel/streams_snapshot.json`, in axis order. `rows` is measured from the
snapshot. The class column is the strip test (§1.8). `role` is R8. The last column flags the
cells that rest on a judgement rather than a measurement (§8).

| stream | dimension | rows | axis | line | unit | class | role | note |
|---|---|---|---|---|---|---|---|---|
| `Sleep` | body | 610 | A1 | `vitality` | `span` | `measured` | owns | — |
| `Nap` | body | 78 | A1 | `vitality` | `span` | `measured` | owns | — |
| `Sleep session` | systems | 1 | A1 | `vitality` | `span` | `mixed` | owns | FLAG dimension=systems |
| `Workout` | body | 192 | A1 | `form` | `event` | `measured` | owns | — |
| `Meal` | body | 1 | A1 | `vitality` | `event` | `mixed` | owns | — |
| `Vitals` | body | 0 | A1 | `vitality` | `event` | `measured` | owns | — |
| `Symptom` | body | 0 | A1 | `vitality` | `event` | `mixed` | owns | — |
| `Recreation` | body | 70 | A1 | `rest` | `event` | `measured` | owns | — |
| `Travel` | body | 13 | A1 | `rest` | `event` | `measured` | owns | — |
| `Chores` | body | 214 | A4 | `operations` | `span` | `mixed` | owns | FLAG dimension=body |
| `Reels` | body | 611 | A2 | `attention` | `event` | `measured` | derives | subtractor |
| `Videos` | body | 195 | A2 | `attention` | `event` | `measured` | derives | subtractor |
| `Anime` | body | 358 | A2 | `attention` | `event` | `measured` | derives | subtractor |
| `Series` | body | 69 | A2 | `attention` | `event` | `measured` | derives | subtractor |
| `Gaming` | body | 364 | A2 | `attention` | `event` | `measured` | derives | subtractor |
| `Social Media` | body | 28 | A2 | `attention` | `event` | `measured` | derives | subtractor |
| `Media` | body | 1 | A2 | `attention` | `event` | `measured` | derives | subtractor |
| `Mood` | mind | 0 | A2 | `emotion` | `day` | `mixed` | owns | — |
| `Reflection` | mind | 0 | A2 | `cognition` | `episode` | `narrated` | owns | — |
| `Learning` | systems | 1 | A2 | `cognition` | `span` | `mixed` | owns | FLAG dimension=systems |
| `Decision` | mind | 0 | A2 | `conation` | `episode` | `narrated` | owns | — |
| `Friction` | mind | 0 | A2 | `conation` | `episode` | `narrated` | owns | — |
| `Practice` | spirit | 0 | A2 | `conation` | `episode` | `narrated` | owns | `state` or `intention` |
| `Meditation` | spirit | 248 | A2 | `meaning` | `event` | `mixed` | owns | state |
| `Dream` | mind | 2 | A2 | `meaning` | `episode` | `narrated` | owns | — |
| `Frame revision` | spirit | 0 | A2 | `meaning` | `episode` | `narrated` | owns | paired before/after |
| `Socialize` | social | 668 | A3 | `bond` | `span` | `mixed` | owns | — |
| `Connection` | social | 0 | A3 | `bond` | `event` | `mixed` | owns | — |
| `Meeting` | social | 143 | A3 | `bond` | `span` | `mixed` | owns | Involves=1 bond, >1 community |
| `Community` | social | 0 | A3 | `community` | `event` | `mixed` | owns | — |
| `Income` | resources | 71 | A4 | `earning` | `event` | `measured` | owns | — |
| `Expense` | resources | 744 | A4 | `stewardship` | `event` | `measured` | owns | flow |
| `Transfer` | resources | 181 | A4 | `stewardship` | `event` | `measured` | owns | counted only, never summed |
| `Runway snapshot` | resources | 1 | A4 | `stewardship` | `balance` | `measured` | owns | stock: diffed, never summed |
| `Skill` | resources | 0 | A4 | `craft` | `event` | `measured` | owns | — |
| `Work session` | systems | 7 | A4 | `craft` | `span` | `mixed` | owns | — |
| `Build or audit` | systems | 0 | A4 | `craft` | `span` | `mixed` | owns | — |
| `Milestone` | systems | 0 | A4 | `craft` | `event` | `mixed` | owns | — |
| `System build` | systems | 0 | A4 | `operations` | `span` | `mixed` | owns | — |
| `Agent run` | systems | 0 | A4 | `operations` | `event` | `measured` | owns | — |
| `World` | systems | 0 | A4 | `operations` | `event` | `mixed` | owns | — |

### 3.1 Coverage proof

| check | result |
|---|---|
| streams in the snapshot | **41** |
| streams placed in the table | **41** (0 unplaced, 0 placed twice) |
| every stream maps to exactly one line | **yes** — `line = f(stream)` is a function |
| every line exists in the canonical 15 | **yes** — verified: `axis_of_line(line) == axis` for all 41 |
| every unit is one of the five in R7 | **yes** — `event` 23, `span` 10, `episode` 6, `day` 1, `balance` 1 |
| every class is one of the three in R1 | **yes** — `measured` 19, `mixed` 16, `narrated` 6 |
| lines that own rows | 14 of 15 (`attention` derives) |
| lines with **no stream at all** | **1** — `audience` → reports `unreadable`, which is correct, not a defect |
| lines whose streams exist but hold **0 rows** | **3** — `emotion` (`Mood`), `conation` (`Decision`, `Friction`, `Practice`), `community` (`Community`) |
| rows by axis | A1 965 · A2 1,877 · A3 811 · A4 1,218 |
| rows by class | `measured` 3,586 · `mixed` 1,283 · `narrated` 2 |

Four lines have nothing to read — three with empty streams (`emotion`, `conation`, `community`)
and one with no stream at all (`audience`). All four read **`unreadable`**, never a low stage
(§2.2 X3, canonical rule 3). That is not a gap in the taxonomy — it is the taxonomy correctly
refusing to score an empty instrument.

### 3.2 The three flagged overrides

| stream | override | if the operator disagrees, the row that changes |
|---|---|---|
| `Chores` (214 rows) | body → **A4 `operations`** | if chores are read as physical capacity, they go to `form` (A1) and `form` gains 214 rows of low-intensity activity — which would inflate it |
| `Sleep session` (1 row) | systems → **A1 `vitality`** | if it is a system event and not a sleep span, it goes to `operations` and the stream is mis-typed |
| `Learning` (1 row) | systems → **A2 `cognition`** | if it is a resource/inventory row, it goes to `craft` |

Each is one row in the table; none changes the structure.

---

## 4 · What this changes in the Logbook schema

### 4.1 Starting point, measured

`schema_articulation.json` describes the Logbook with these properties: `Status`, `Date`,
`Period`, `Area`, `Dimension`, `Unit`, `ID`, `Type`, `Summary`, `Involves`, `Source`, `Stream`,
`Value`, `Duration`, `Key`, `Distilled Into`, `Access`, `Name`.

**None of the canonical model's six additions exists yet** — no `Axis`, no `Genre`, no
`Genre Scope`, no `Practice Form`, no `Lesson Domain`, no `Drive`. §7.3 of the canonical model is
a plan, not a description. So this section is a delta against *the plan*, and it is smaller than
the plan.

### 4.2 The delta

| property | canonical plan | this proposal | why |
|---|---|---|---|
| `Axis` | **changed** to multi-select, parsed | **added as derived** (formula from `Stream`) | 41 of 41 streams determine it (§1.5). A parsed axis is a second way to be wrong. See the objection in §4.4 about ratified R2. |
| `Genre` | added, single-select (4), **operator, required** | → **`Narrative Kind`**, single-select (4), **optional**, narrated/mixed rows only, defaulted from the stream | required on every row is required on the 4,869 rows that have no genre (§1.2) |
| `Genre Scope` | added, `episode` \| `day`, parsed | → **`Unit Of Reading`**, `episode` \| `day` \| `event` \| `span` \| `balance`, **optional**, defaulted from the stream, absent → `unscoped` | the unit is derivable from the stream for all 41; only the six prose streams carry a real `episode`/`day` choice, and F7 is the measured reason a parser may not make it |
| `Practice Form` | added, `state` \| `intention`, parsed | **removed from the schema**; becomes a parse-time output | `Practice` has **0 rows** and the one attempt at an instrumented field inside prose produced 14 stubs and 0 real values (§1.9). A parsed field with no rows is a property nobody reads. |
| `Lesson Domain` | added, optional relation → line | **unchanged** | the one genuinely orthogonal property in the plan; keep it exactly as specified |
| `Drive` | added, select (4), parsed | **moved to the Synthesis row** (the weekly reading), not the Logbook row | R14: a drive must never change the parse. The weekly reading already carries the operator's `Direction`; the drive is a judgement about a period, which is where it belongs. |
| — | — | **`Counts, not read`** (checkbox, optional) **added** | R12: the only operator-set bit in the taxonomy, because no stream owns `relapse` |
| `Evidence Class` | — | **not added** | derived from `f(stream, has_prose)`; a stored copy is a second answer to a question with one right answer |

### 4.3 The capture budget

| | canonical §7.1 | this proposal |
|---|---|---|
| required at capture | **1** (`Genre`, every row) | **0** |
| optional at capture | 1 (`Lesson Domain`) | 2 (`Lesson Domain`, `Counts, not read`) — the second on narrated/mixed rows only |
| properties the parser must fill | 4 (`Axis`, `Genre Scope`, `Practice Form`, `Drive`) | 2 (`Axis`, `Unit Of Reading`) — `Evidence Class` is derived at read time and stored nowhere |
| rows for which the required field is even meaningful | 2 of 4,871 | — |

The canonical model's justification for one required choice is AD-003/AD-006: *"any additional
required choice is a tax on the habit"*, with 2,738 of 7,984 rows already carrying no
subcategory. That argument applies **more** strongly to a field that is meaningless on 99.96% of
rows: a required select with no valid answer on 4,869 rows is not a decision, it is a validation
defect — the property will be empty on those rows and every downstream check will either ignore
it or fail.

**The proposal is strictly cheaper than the plan it replaces, and it removes the only item the
canonical model itself flagged as a fired falsifier (F7).** The 85%-assumed scope becomes
`unscoped` and is counted in its own bucket, which `lens_model.review_units` already implements.

### 4.4 Objection to take to the operator (I do not resolve it here)

Ratified **R2** says *multi-select axes: a row may carry several axes; each is synthesised
separately*, with the felt-state example *"I slept badly and feel awful" carries A1 and A2*.

That is **inconsistent with canonical §3.1 rule 1** (*no row feeds two lines*) once the axis is a
function of the line: a row with one line has one axis. The example only works if either

- (i) the row is **split at ingest** — the sleep clause becomes a `Sleep` row, the felt clause a
  `Reflection` row — after which each row has one axis and R2 is satisfied at the *synthesis*
  layer where several rows combine; or
- (ii) a row may feed two lines, which contradicts rule 1 and the stock/flow discipline the
  canonical model is built on.

I have assumed (i). It preserves both R2 (multi-axis *synthesis*) and rule 1 (single-line *rows*)
and it is what §2.3 R6 implements. **But R2 as ratified is a row-level statement, and I am
narrowing it to a synthesis-level one. That needs the operator's ratification and I have not
presumed it.** Recorded as falsifier F9 (§7).

---

## 5 · What this changes in stage-diagnostics

Code-level, in `src/lens_model.py` unless stated. Every item names the test that catches it
breaking; all new tests go in `tests/test_canonical_model.py` (47 tests today).

### 5.1 The defect today, measured

| function | today | what it proves |
|---|---|---|
| `genre_of(entry)` | raises `KeyError` for any entry without a genre | **the model cannot represent a sleep row at all.** `genre_of({})` → `KeyError: None is not a genre; have review, practice, dream, relapse`. The model is total over 75 prose files and undefined over the other 4,869 rows. |
| `EVIDENCE_OF_LINE` | 3 entries (`craft`, `earning`, `stewardship`) | `line_for('sleep rows')` → `KeyError`. The disjoint-evidence mechanism covers **3 of 15 lines**; 12 lines have no declared evidence kind. |
| `UNINSTRUMENTED` | `{audience, community, rest}` | **2 of the 3 have streams.** `rest` is fed by `Recreation` (70) + `Travel` (13) = **83 real rows**, and `read_line('rest', evidence, rung)` returns `unreadable` because of the hardcoded set — 83 rows are discarded by a set that conflates "no stream" with "thin evidence". `audience` is the only line with no stream. |
| `selfcheck()` | returns `[]` | the model's own invariants **pass** while it covers 3 of 15 lines and discards 83 rows. The same vacuous-OK pattern the guard script was rewritten to remove. |
| `scope_of(entry)` | raises `ValueError` when a `review` has no scope | correct for a review; wrong as a general entry point, because 35 of 41 streams have no scope and must not raise |
| `review_units(entries)` | `{episode, day, unscoped}` | right shape, wrong name — it is the only unit-aware function in the model |
| `lens.reading_evidence(...)` | `return {l: picked for l in want_lines}` | **every line gets identical evidence.** This is the code-level form of "the model has no stream→line function": a per-line evidence selection is impossible, so the placeholder hands every line the same list. |

### 5.2 The change

| # | change | returns | caught by |
|---|---|---|---|
| C1 | `GENRES` → split into `NARRATIVE_KINDS` (4, each with `reads`, `discriminator`, `directive`), `EVIDENCE_CLASSES` (3), `UNITS` (5), `ROLES` (2) | the same data, four dicts, so a kind can no longer be asked to answer a class question | `test_the_four_genres_are_now_a_sub_vocabulary` |
| C2 | **new `STREAMS`**: 41 entries → `{axis, line, unit, cls, role, directive?}`, transcribed from §3 | the table | `test_every_stream_is_placed` (41/41), `test_no_stream_feeds_two_lines` |
| C3 | `line_for(evidence_kind)` → `line_for_stream(stream)`; `EVIDENCE_OF_LINE` **derived** from `STREAMS` | one line per stream, or a refusal | `test_line_for_is_total_over_the_streams` |
| C4 | `genre_of(entry)` → `narrative_kind_of(entry)`; returns **`None`** for a non-narrated row instead of raising | the kind or `None` | `test_a_measured_row_has_no_genre` (the old `KeyError`, inverted) |
| C5 | `scope_of(entry)` → `unit_of(entry)`; returns one of `UNITS` or `"unscoped"`, and **never raises** for a measured row | the unit | `test_a_measured_rows_unit_comes_from_its_stream` |
| C6 | `review_units(entries)` → `reading_units(rows)` over all five units + `unscoped`; the no-`total` rule kept | the per-unit counts | `test_reading_units_never_totalled` |
| C7 | `UNINSTRUMENTED = {"audience"}`; new `streams_of_line(line)`; `readable()` consults `streams_of_line` instead of a hardcoded set | `unreadable` only when a line has no stream | **`test_rest_with_83_rows_is_not_unreadable`** — the regression guard for the discarded rows |
| C8 | `selfcheck()` + 6 invariants: 41 streams; every line valid and its axis matching; no line owns two streams' readings; `attention` and `A5` own none; every kind's `reads` ⊆ `LINES`; every unit in `UNITS` | broken claims | `test_the_model_declares_no_broken_claim` (already exists, now with teeth) |
| C9 | `lens.reading_evidence(...)` selects per line via `streams_of_line(line)` and returns `{}` for a line with no streams | per-line evidence | `test_two_lines_do_not_get_identical_evidence` |

### 5.3 The guard scripts

| script | change |
|---|---|
| `scripts/check_genre_coverage.py` | **demoted, not deleted** (R7). It remains the corpus guard for the four narrative kinds. A1's ceiling tightens 75% → 40% (a marker set that sorts under 60% is not sorting); A6's counts stay as the published baseline; **new A8** asserts the guard's `GENRES` and `lens_model.NARRATIVE_KINDS` are the same four names, so the two copies cannot drift (they already drifted once — the script's own docstring records it). Also: publish the scope split as a *measured* number and stop letting canonical §4.5 hold a stale one (10/30 published vs 6/34 measured). |
| **new** `scripts/check_stream_coverage.py` | the real coverage guard: loads `_kernel/streams_snapshot.json`, asserts every stream name appears in `lens_model.STREAMS` and vice versa, asserts each maps to one line whose axis matches, and **fails when a new stream appears unmapped**. Same shape as the existing snapshot-plus-guard pattern. This is what makes §3 a maintained artifact instead of a table that goes stale the first time a stream is added — which is exactly how §4.5 rotted. |

### 5.4 What is deliberately not changed

- `stage_of`, `slope`, `attention`, `read_line`'s signature — all already correct, and R14 depends
  on them staying outside the parse.
- The 17-rung ladder and the stage library — untouched; this document makes no claim about rungs.
- No new database, no new schema version, no Notion write.

---

## 6 · What to delete

Project law (R7): **nothing is deleted — supersede and archive.** So this section names what is
superseded, what survives verbatim, and where the superseded text goes. Per canonical §10, an
amendment that changes a genre needs the operator's ratification and a new `AD-NNN`; I cannot do
either, so §6.3 is a draft for the operator.

### 6.1 Superseded (archive with a tombstone; do not edit past the status line)

| # | superseded | where it lives | why |
|---|---|---|---|
| S1 | **"Genre is the parse plan"** as the *general* discriminator — the §7 diagram's `capture → genre (1 choice) → parse` spine | canonical §4, §7 | genre is one slot (§2.1); axis/line/unit are functions of the stream |
| S2 | **`review` as a genre** | canonical §4 table | it is the residual bin: 40/75 = 53% of the corpus, 85% of its scope assumed. It survives as a *kind* of narrated row with an explicit unit slot (R10) |
| S3 | **the precedence order** `dream > practice > relapse > review` | `check_genre_coverage.py` docstring | a precedence exists only to make a non-partition into a function. Kind is derived from the stream (R11); the one unstreamable kind is a flag (R12) |
| S4 | **`Genre Scope`** as a property name | canonical §7.3 | becomes `Unit Of Reading` with five values (R7); `episode`/`day` are two of them, not the whole space |
| S5 | **`Practice Form`** as a schema property | canonical §7.3 | `Practice` has 0 rows; the one instrumented field ever put inside prose produced 14 stubs and no data (§1.9). It becomes a parse output, and per canonical F6 logic it is cut if unused in three months |
| S6 | **"Genre is the only required new decision"** | canonical §7.1, §7.3 | required on 4,869 rows where it has no meaning (§4.3). The proposal requires **zero** |
| S7 | **`UNINSTRUMENTED = {audience, community, rest}`** | `lens_model.py` | 2 of 3 have streams; `rest` has 83 rows behind it and reports `unreadable` anyway (§5.1) |
| S8 | **A1's 75% ceiling** | `check_genre_coverage.py` | it passes a taxonomy that leaves 53% in the residual bin; tightened to 40% |
| S9 | **canonical §4.5's `day` 10 / `episode` 30** | canonical §4.5 | stale: the guard measures **6 / 34** today. The number must be regenerated, not edited |

### 6.2 Survives verbatim

| survives | why it is untouched |
|---|---|
| The four **names** `review`, `dream`, `relapse`, `practice` | R10 keeps them, with their directives intact; only their *scope* changes (a sub-vocabulary of rows with a prose component, not a partition of the Logbook) |
| The **parse-plan test** — *a genre earns its place only if knowing it changes the parse* | now applied per stream (R5–R7) instead of per genre; the test itself is the strongest thing in §4 and this document is built on it |
| **`Lesson Domain`** as an optional relation on any row | orthogonal to kind, exactly as §4.3 argues |
| **Falsifier F7** and the `genre_inferred` / `unscoped` device | the proposal is what F7 asks for: the unit becomes a declared field, and an undeclared one is counted as `unscoped` rather than defaulted |
| The **drive layer** as a synthesis-level reading | R14 keeps it out of the parse and puts it on the weekly reading, where it is a judgement about a period |
| The **17-rung ladder**, the axis bijection, the fifteen lines | no change proposed to any of them |

### 6.3 The amendment, in the form the operator would ratify

> **AD-NNN — the parse plan is a function of the stream.**
>
> 1. The four journal genres are **demoted**: they are the sub-vocabulary of rows with a prose
>    component (`Narrative Kind`), not a partition of the Logbook.
> 2. A row's **axis, line and unit** are derived from its **Stream**, never chosen or parsed at
>    capture. `Dimension` is the default for a new stream; a deliberate override is listed in the
>    stream table with a reason.
> 3. Every row carries an **evidence class** — `measured`, `mixed`, `narrated` — which selects the
>    parse mechanism (P0 / P1 / P2). `mixed` is a class, not a fallback.
> 4. The single required capture choice is **removed**. The one operator-set bit is the optional
>    `Counts, not read` flag on narrated/mixed rows, which exists because no stream owns `relapse`.
> 5. `attention` and `A5` are **derived** lines: they read rows owned by other lines and own none.
> 6. **Drive and stage never enter the parse.** They are synthesis-layer readings.
> 7. Supersedes canonical §4, §7.1, §7.3 and the `Genre`/`Genre Scope`/`Practice Form` additions.
>    R7 applies: archived, not deleted.

### 6.4 Recommended follow-up (not part of this proposal)

**Mint a `Relapse` stream.** It is the only kind with no stream, and the reason a checkbox exists
at all. A stream costs one row in the Streams table and removes the last operator judgment from
the parse; the checkbox can then be retired. This also fixes the silent misfiling measured in R12
(`classify_streams.py` has no relapse marker, so relapse rows default to `Reflection`).

---

## 7 · Falsifiers — what would show this taxonomy wrong

| # | if observed | then |
|---|---|---|
| F9 | the operator ratifies R2 as a **row-level** multi-select (one row, two axes) | §4.4's resolution (i) is rejected; rule 1 must be relaxed and the class becomes per-reading rather than per-row. The taxonomy still works but §2.2's "exactly one class per row" becomes "one class per reading" |
| F10 | the operator declines to set `Counts, not read` on more than half the relapses a keyword scan finds | the flag is decoration; promote `relapse` to a stream immediately (6.4) |
| F11 | two streams in different axes are found to need the same unit **and** the same directives such that merging them loses nothing | my axis assignment is over-split for those two; the parse is indifferent to the axis between them (which is the point of §1.4, but it would mean the axis is not load-bearing for the *parse* in that pair) |
| F12 | `mixed` exceeds 50% of rows after the streams are filled in | the three-class split is not a split; collapse to `measured`/`narrated` with prose as optional annotation, and P1's four rules become advisory |
| F13 | a `mixed` row's two readings are found to always agree (the prose never contradicts the field) | X2's separation is unnecessary ceremony; P1 collapses into P0 |
| F14 | a stream is added whose axis cannot be derived from its Type or its subject | R5's "default from Dimension" is insufficient; the stream table becomes the only authority and must be ratified per stream |

**F9 is the live one.** It is a ratified-decision conflict, not a technical gap, and it is the
operator's to resolve (§4.4).

---

## 8 · The weakest part of this taxonomy

Stated before it is found, in order of how much damage it does.

1. **The class of the 16 `mixed` streams is inferred, not measured.** I had **no Notion token in
   this session** (`NOTION_API_TOKEN` unset; the read client raises before the first request), so
   I could not open a single Logbook row. Everything in §1.3 and §3 about *rows* is measured from
   `_kernel/streams_snapshot.json` (counts) and from `schema_articulation.json` (what each stream's
   fields mean) — **never from row content.** The strip test was applied by me, from stream names
   and field semantics. A reader with row access should re-run it on a sample of `Socialize`,
   `Meeting`, `Meditation` and `Work session` before ratifying. If `Sleep` rows turn out to carry
   prose that changes `vitality`'s reading, `Sleep` is `mixed` and my count is wrong by 610 rows.
   This is the single largest hole in the document, and it is a hole in *evidence*, not in
   reasoning: the structure survives the correction, the numbers do not.
2. **The stream→line table is my judgement, not a ratified mapping.** Fourteen of the fifteen
   lines are assigned by me. Canonical §10 requires ratification for a change to *a line*; a
   stream→line map changes *what evidence feeds* a line without renaming it, and I have treated
   that as inside my remit. A reviewer who disagrees with `Chores → operations` or
   `Learning → cognition` disagrees with a cell, not a structure — but the cells are the coverage
   proof, so they matter.
3. **`Meal` and `Symptom` are 1 row and 0 rows.** `Meal` is `mixed` on the grounds that a meal row
   with no kcal has no reading once the title is stripped. That is an inference from the field
   semantics, not an observation. Both cells are cheap to fix and expensive to be wrong about,
   because they are the kind of cell a reader checks first.
4. **The `mixed` class could be a bin in disguise.** It holds 26.3% of rows. My defence is that it
   is defined by a positive test (§1.8) and has four rules of its own (X1–X4), unlike `review`,
   which was defined as "not otherwise marked". But 26.3% is close enough to the 53% that made
   `review` a bin that a hostile reader will call it one. F12 is the falsifier.
5. **`Counts, not read` is a boolean standing in for a missing stream.** It is one checkbox
   because it is implementable without a migration, and it is the only operator judgment left in
   the parse. A boolean whose two states mean "a kind" and "not that kind" is exactly the shape
   that rots into a default. 6.4 retires it; until then it is the weakest *design* element here.
6. **Every number in §1 will rot.** §4.5 of the canonical model is already stale (10/30 published
   vs 6/34 measured) and §4.4's counts are asserted by a guard that passes at a 75% ceiling. My
   table is a snapshot; `scripts/check_stream_coverage.py` (§5.3) is the artifact. If only one
   thing from this document is built, build the guard.

---

## 9 · Reproducing the measurements

```
# 1. the corpus guard (genres, scope split, A6 counts)
python3 scripts/check_genre_coverage.py

# 2. the streams (41 names, dimensions, types, row counts)
python3 -c "import json;s=json.load(open('../stage-diagnostics/_kernel/streams_snapshot.json'));\
print(len(s), sum(v['rows'] for v in s.values()))"

# 3. the schema (what properties the Logbook actually has)
python3 -c "import json;print(sorted(json.load(open(\
'../stage-diagnostics/_kernel/schema_articulation.json'))['Logbook']))"

# 4. the model's coverage today (3 of 15 lines; genre_of refuses a non-entry)
cd ../stage-diagnostics/src && python3 -c "import lens_model as M;\
print(len(M.EVIDENCE_OF_LINE), M.UNINSTRUMENTED, M.selfcheck())"

# 5. the journal corpus shape (channels, words, digits, stubs)
python3 - <<'EOF'
import re,pathlib,statistics,collections
C=pathlib.Path('/home/ishanp/Documents/knowledge-base/LifeOS/Self/Logbook/journals')
E=[m.group(4).strip() for f in sorted(C.glob('*.md')) for m in
   re.finditer(r"^## (\S+) — (.+?)\n```yaml\n(.*?)\n```\n(.*?)(?=^## |\Z)", f.read_text(), re.S|re.M)]
R=[b for b in E if b.lower() not in {"test","final test","regression test"} and len(b)>40]
print(len(E),len(R),round(statistics.mean(len(b.split()) for b in R),1),
      sum(1 for b in R if re.search(r'\b\d',b)))
EOF
```

Absolute paths appear once, here, because they are instance paths and AGENTS.md keeps them out of
the repository's prose. Everything above the line is repo-relative.

---

## 10 · What I am asking the operator to decide

| # | decision | my recommendation |
|---|---|---|
| 1 | Ratify AD-NNN (§6.3) or reject it | ratify; the capture budget goes down and F7 closes |
| 2 | The three flagged overrides (§3.2) | accept as listed; each is one cell |
| 3 | R2 row-level vs synthesis-level (§4.4, F9) | synthesis-level; split the row at ingest |
| 4 | `Counts, not read` now, or mint `Relapse` first | mint the stream; retire the checkbox |
| 5 | Whether `mixed` is a class or a fallback (§8.4) | a class; hold it to F12 |
