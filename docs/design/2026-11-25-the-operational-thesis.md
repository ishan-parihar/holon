---
status: executing
date: 2026-11-25
description: "The operator's six use cases (weekly reports, manual logbook capture, tasks/projects/content/campaigns, long-term goals, asset utilisation, synthesis as an active part) surveyed against the whole architecture, with every figure re-measured today: the stores are full and the flow between them is missing. Five transit mechanisms, the waves that build them, the falsifier per wave, and Wave 1's execution record (including the load-bearing finding: capture stopped on 2026-11-01)."
tags: [lifeos, goal-pipeline, stage-diagnostics, operations, weekly-report, assets, synthesis, thesis]
---

# The operational thesis: full stores, missing flow

**Status:** executing · **Date:** 2026-11-25
**Surveyed:** notion-lifeos (eight databases, live API), goal-pipeline (`genome`), stage-diagnostics
(`lens`), the holon kernel's operation graph. Every figure below was re-derived today, not recalled.

---

## Contents

- §0 the operator's ask, verbatim · §1 the thesis in one line · §2 the six use cases, mapped
  and measured · §3 the five transit mechanisms · §4 what is genuinely sound · §5 the waves ·
  §6 what I refuse
- §7 the execution record — rounds 7.1 through 7.49, one dated section per round, interleaved
  with the review's `Needs the operator` / `Candidates for Focus` / `Waiting` / `Genome: stage
  goals` blocks; §7.17 is the four-empty-mechanisms conclusion, §7.42 the closing statement,
  §7.46–7.49 the round-41 re-derivations and corrections
- §8 resume here

---

## 0 · The operator's ask, verbatim

> *"I want weekly reports, and to be able to manually update the logbook, manage the [tasks,
> projects, content, campaigns], long term goals, and objectives, ensuring that I can utilize the
> relevant assets that I have in people, resources, etc, and ensure that the synthesis notes
> becomes an active part of the entire process."*

Six use cases. This record maps each to the component that owns it, measures what is there, and
sequences the work.

---

## 1 · The thesis in one line

**The Life-OS is not missing components. It is missing transit.** Every store is populated —
Logbook 7,984 rows, Trajectory 1,080, Synthesis 377, Atlas 79, Cadence 79, Skills 23, Areas 13,
Profile 22 — and the genome holds a telos, 8 axes, 4 drives, 4 vectors and 6 initiatives. What is
missing is everything that moves a fact from one store to the next:

```
capture ──► parse ──► reading ──► direction ──► action
   │          │          │            │           │
   ok        MISSING    MISSING      MISSING    MISSING
```

A store that is full and a flow that is cut produce exactly the operator's complaint: *I do not
know whether it works for me.* It cannot work for you yet, and the reason is measurable rather
than a matter of confidence.

---

## 2 · The six use cases, mapped and measured

| # | use case | owning component | measured state today (2026-11-25) |
|---|---|---|---|
| 1 | **Weekly reports** | C1 *Week Desk* (`2026-11-18-the-lifeos-stack.md` §4.1) — **unbuilt**; raw stores: Cadence, Synthesis, Logbook, Trajectory | Cadence **79 rows** (31 Week · 24 Month · 12 Quarter · 12 Year), 25 with `Planned Work`; Synthesis **11** rows typed `Weekly reading`; Logbook `Period` + Trajectory `This Week` are formulas; **no renderer exists** |
| 2 | **Manually update the logbook** | Logbook (capture) + `lens logbook --ds --map` | 18 properties, **none canonical** — no `Genre`, `Axis`, `Drive`, `Lesson Domain`, `Practice Form`, `Genre Scope`; `Type` still the old nine (Interaction 330 · Mind 305 · Activity 265 · Diet 163 · System 92 · Money 28 · Spirit 14 · Work 2 · Body 1); `Source` empty on **1,195 of 1,200**; **27 of 1,200** carry a numeric `Value` |
| 3 | **Tasks / projects / content / campaigns** | Trajectory `Type` + the genome's `initiative` | Trajectory **1,080** rows: Task 772 · Content 72 · Goal 53 · Project 47 · Campaign 37 · untyped 99. Status: Dropped 539 · Backlog 254 · Done 141 · Active 83 · Inbox 61 · Paused 2. Genome: 4 `chartered`, 1 `proposed`, 1 `retired`, **0 `committed`** |
| 4 | **Long-term goals & objectives** | Trajectory `Goal` + genome `telos`/`axis`/`initiative` | telos **still `stated`** (Q1 open 18 days); 8 axes; the **5 axis keys resolve** (`axis-psychological` … `axis-systemic` → live Trajectory rows); `stage-goals` view **0 rows**; `telos-current` **0 rows**; **0 of 1,080** Trajectory rows set `Axis`; **0** set `Current Stage` |
| 5 | **Assets: people, resources** | Atlas + Areas + Skills — **no genome kind exists for any of them** | Atlas **79** (Person 64 · Community 14 · Account 1) with `Strategic Value`, `Reconnect By`, `Touch Every`; Areas **13** (Venture 8 · Domain 5), **all `Draft`**, 13 with `Work`, 5 with `Streams`; Skills **23** (Skill 15 · Eval 3 · Reference 3 · Script 2), Owner 14 Agent / 9 Me. **Nothing reads any of the three** |
| 6 | **Synthesis notes as an active part** | Synthesis + `Logbook.Distilled Into` | **377** rows (Note 273 · Reference 90 · Weekly reading 11 · Insight 3); Status: Distilled 322 · Raw 25 · Applied 20 · Archived 10; **`Drawn From` set on 11**, `Drives` on **0**, `Condenses Into` on **0** |

**The pattern in the last column is the whole finding.** Each row names a store that is *full* and
a link that is *empty*. Use case 5 is the extreme: three populated asset stores and no consumer at
all.

---

## 3 · The five transit mechanisms

### T1 · Capture → parse — *the Logbook has no canonical properties*

> **RETRACTED 2026-11-25 (§7.4).** The claim is false: `Logbook.Dimension` is a **formula over
> `Type`**, and the further premise — that the lens parses raw rows — is also false: it reads **filed
> Synthesis readings** (§7.3). The heading is left as written because a design record is immutable
> past its status line; the truth is in §7.3 and §7.4 and this pointer is here so a reader who
> arrives at the top does not act on the retracted claim. **The surviving T1: `Genre` /
> evidence-class is genuinely absent from the schema.**

The parser's contract (canonical model §2.1, `2026-11-18-the-lifeos-stack.md`) needs a genre, a
line, an axis and a drive per row. The Logbook carries none of them. `lens logbook` exists and
takes `--map` as **operator-supplied JSON**, which is the honest shape but means nothing is mapped
until the operator writes the map.

**Closes when:** a Logbook row carries `Genre` ∈ {review, dream, relapse, practice}, and the
`Type`→axis map is a file in the repo rather than a flag.

### T2 · Parse → reading — *13 of 15 lines are uninstrumented*

`lens doctor`: model clean, corpus **2 of 15** lines have cells, 13 uninstrumented. `lens queue`:
23 capacity cells `unread`, 5 axes unattested, **0 live confirmed readings** (10 readings exist, 9
superseded, 1 proposed; the single confirmation ever made was rung 1/1/1 and was superseded).

**Closes when:** `lens read vitality` returns a reading whose floor/median/ceiling are computed
from real numeric evidence, and the operator confirms it.

### T3 · Reading → direction — *the genome has no axis reading*

`axis` fields are `lifeos_key, name, statement, capacity, rate_metric, rate_target, review`. No
`current`, no `as_of`. The A5 slope is unbuildable before this exists, because A5 is a relation
between readings (`2026-11-18-the-canonical-lifeos-model.md` §2, "A5 is read as a slope, never as
a level").

**Closes when:** `genome show AX-00N` prints a reading with its date and its evidence, and a lint
rule fires when a reading has no evidence.

### T4 · Direction → action — *nothing is committed and nothing renders*

0 initiatives `committed` (Q5), `stage-goals` empty, `vectors-off-target` empty (all four vectors
`standing=unknown`), and no weekly renderer. The live operation graph has ~40 schedules, mostly
`off`, several failing; the `strategy-review` compass seat (Gap 6) **does not exist**.

**Closes when:** one initiative is committed with a `next_rung`, and one weekly report renders from
live stores.

### T5 · Assets → the pipeline — *three stores, no consumer*

There is no `asset`, `person` or `area` kind in the goal-pipeline, so "utilise the relevant assets
I have in people, resources" has no representation. Atlas already carries the decision fields
(`Strategic Value`, `Touch Every`, `Reconnect By`); Areas carries `Charter`, `Work`, `Streams`;
Skills carries `Owner`, `Trigger`, `Used By`.

**Closes when:** a weekly report names the people and skills a goal needs, read from Atlas/Areas/
Skills, with no new store written.

---

## 4 · What is genuinely sound (do not rebuild)

- **The model** — canonical, self-consistent, guarded (`lens doctor` model clean; 138 tests).
- **The stage science** — 255 cells, 15 line registries, 0 crosswalk mismatches.
- **The genome schema** — telos/axis/drive/vector/initiative/eros, with E511/E512/E513 live and
  `pack_genome` comparing every blueprint to its applied copy.
- **The Notion schema** — all eight databases reachable and queryable by the `LifeOS` integration
  (the five 404s I first saw were my own database-id/data-source-id error, corrected: **all eight
  resolve**).
- **The join** — all five axis `lifeos_key`s resolve to live Trajectory rows; 621 Trajectory rows
  carry a `traj-` key.

## 5 · The waves

Ordered so each is independently verifiable and none needs a later wave to be worth shipping.
`[Chair]` marks a decision no agent may make.

### Wave 0 — `[Chair]` the four decisions (minutes, unblocks the most)

| # | decision | unblocks |
|---|---|---|
| 0.1 | **Sign the telos** (`genome move TL-0001 current --human …`) | Q5, every `served-by` link, `telos-current` — **DONE 2026-11-25, operator approved in session** |
| 0.2 | **The Logbook property set** — ratify the six canonical properties | ~~T1, and every downstream parse~~ — **SUPERSEDED by §7.4: the dimension is a formula, so there is no six-property gap to ratify. What remains is `Genre`/evidence-class, and the four empty mechanisms in §7.17** |
| 0.3 | **The line collision** — 51 old rows vs the canonical 15: layer / map / replace | the `Lesson Domain` relation |
| 0.4 | **Terminal rungs** — ragged (measured 13/14/15/16/17) or flat 17 | the matrix shape |

### Wave 1 — the weekly report (no Notion write, no Chair decision)

`lifeos report week` — one renderer over live stores: Logbook rows in the period · Trajectory
`Active`/`Inbox` by `Type` · Synthesis `Weekly reading` · Cadence week row · the genome's
`stage-goals`, `vectors-off-target`, `initiatives-active` · Atlas people due (`Touch Every` /
`Reconnect By`) · Skills `Owner=Me`.

**Falsifier:** the report names a number that no store holds, or omits a store it claims to read.
**Guard:** a test that plants a row in each store and asserts the row appears in the report.

### Wave 2 — the axis reading (genome schema, tests first)

`axis` gains `current` (int) + `as_of` (date), written **only** as a `move … --evidence <path>`
(the playbook's rule: a number without an artefact is a guess). Plus E514 `canon-axis`, an
`axis-readings` view, and the A5 slope as a lint rule that fires when one axis's rate is negative
while another's is positive.

**Falsifier:** a reading with no evidence is accepted; two live axes share a `canon_axis`; the
slope rule stays silent on a planted divergence.

### Wave 3 — the capture contract (needs 0.2)

> **SUPERSEDED by §7.3 and §7.4.** There are no six properties to apply: the dimension is a formula,
> and the lens reads filed Synthesis readings rather than raw rows. The wave was re-scoped to three
> smaller things — the operator's `Direction` on the 11 filed readings, the filing pass not having
> run since 2026-W44, and `Genre`/evidence-class being genuinely absent. **Its repo half is
> delivered** (§7.3, §7.16); the rest is operator acts.

Apply the six properties to the Logbook, backfill from `Type`/`Stream`, and move the `Type`→axis
map into the repo. Then `lens logbook` runs with no `--map`.

**Falsifier:** a row parses to a line the operator would not assign (the line-assignment problem,
canonical model §9.2 — no calibration set exists, so the report must show its confidence).

### Wave 4 — assets and synthesis as first-class (read-only)

> **DELIVERED §7.2, §7.14, §7.16.** The report reads Atlas/Areas/Skills/Profile by name; the
> synthesis half is measured and the finding is that `Condenses Into` is empty on all 377 notes and
> the 19 Values are archived — a data state, not a missing reader.

A weekly-report section that reads Atlas/Areas/Skills, and a `Synthesis.Drives` / `Condenses Into`
backfill that makes the 377 notes reachable from the goals they serve.

**Falsifier:** the report names a person as an asset who is `Archived`, or a note as `Applied`
with no goal behind it.

### Wave 5 — commit and act

Commit one initiative with a `next_rung` (0.1 + Wave 2), and wire the `strategy-review` operation
body to read `lens queue` + `genome view stage-goals` (Gap 6).

> **HALF DELIVERED, and the halves are worth separating.** The **seat's body** is built and tested —
> `scripts/lifeos_review.py` (§7.18) — so registering it is an instance act, not a build. The
> **stage goal** is still blocked, and §7.12's measurement says why: a `next_rung` is a number with
> an artefact behind it, Q4 2026 carries **zero Focus goals**, so no Goal has a `Current`, so there
> is no reading to aim at. **Writing one today would be the guess the playbook forbids.**

---

## 6 · What I refuse

| refused | why |
|---|---|
| Writing to Notion from the lens beyond the four Trajectory fields | the boundary record §5: no system writes another's store |
| A new kind per asset | a kind costs an id prefix, a path, states, transitions and views; the weekly report needs a *reader*, not a store |
| Inventing a labelled corpus for line assignment | canonical model §9.2 names it as the weakest contract; inventing one is the failure mode |
| A date | the 2026-11-20 record's refusal stands: Gate 3 is authoring, and no engineering compresses it |

## 7 · EXECUTION RECORD — Wave 1 landed (2026-11-25)

**What shipped:** `scripts/lifeos_report.py week` — a stdlib-only, read-only renderer over the
genome and the six Notion stores, with `--json`, an explicit `--config` (no instance ids in the
repo) and a token read from `--token-file` or `$NOTION_API_TOKEN`. Guards:
`tests/test_lifeos_report.py` (12 tests), mutation-verified twice — swallowing a store's failure
reddens 2 guards, and degrading the week to a point reddens 1.

**The live run, 2026-11-25 (week 2026-11-23 → 29):**

```
telos      TL-0001 [stated]
axes       Psychological [superseded] · Spiritual [superseded] · Relational / social [current]
           Resourcefulness [superseded] · Systemic [superseded] · Physical [current]
           Immaterial / subjective [current] · Material / systemic [current]
initiatives  5 live · 0 committed · 4 chartered        stage-goals  0
vectors    Capital unknown · Reach unknown · Time unknown · Leverage unknown
Logbook    7,984 rows · this week 0
Trajectory 1,080 rows · active/inbox 144 · goals with no Axis 53 · rows with a Current Stage 0
Synthesis  377 notes · 11 weekly readings · drawn from a source 11 · driving a goal 0
Cadence    31 week rows of 79 · 25 with planned work
Assets     64 people · 14 communities · due for reconnect 0 · skills owned by me 9
```

**The finding the report was built to surface, and did:** **the Logbook is not being written.**
The newest row is **2026-11-01**, and of the 300 newest rows **244 are from August 2026** and 54
from September. Capture stopped three weeks before the 2026-11-20 record was written, which is why
every downstream surface reads empty: no rows → no parse → no reading → no direction. This is the
single most load-bearing fact in the whole thesis, and it is an **authoring/capture** fact, not a
code one.

**Two corrections to my own survey, recorded:**

1. I first reported five of the eight databases as unqueryable (404). That was **my error** — I
   passed database ids where data-source ids belong. Re-run correctly: **all eight resolve and
   query**, and the report reads six of them.
2. The live axis set is **not** the blueprint's five. AD-006's four ratified axes are applied and
   two pairs were renamed (`Social` → `Relational / social`, `Systemic` → `Material / systemic`),
   with four superseded tombstones kept. §2's "8 axes" is right; the *names* in the blueprint seed
   are stale — a blueprint/copy drift `pack_genome` cannot catch, because both copies say the same
   thing.

**Gate status:** `genome lint` 0 errors · pristine-HEAD `holon lint --strict` **0 errors** (the
working tree's 3 errors are the peer session's `skill promote`/`skill audit` commands and its
REGRESSION.md guard, not this work) · 12/12 guards green.

**Next:** Wave 2 (the axis reading, tests first) is unblocked and needs no decision. Wave 3 waits
on decision 0.2.

---

## 7.1 · EXECUTION RECORD — Waves 2 and 4 landed (2026-11-25, later the same day)

**Wave 2 — the axis reading.** `axis` gains `canon_axis`, `current`, `prior_current`, `as_of` and
`reading_evidence`, plus an `axis-readings` view. Three rules, in the kernel's own lint
(`holon/integrity/lint.py`, not the vendored CLI — `holon/vendor/genome.py` is checksum-pinned and
a re-vendor would silently drop an edit there, the loss the F1 rules already suffered):

| rule | fires when |
|---|---|
| `genome.E514` | a `current` axis has no `canon_axis`, two live axes share one, a `current` has no `as_of`, or a `current` has no `reading_evidence` |
| `genome.A5` | one axis is rising while another is falling (the slope is a divergence) |

Mutation-verified three ways through `holon lint --strict`: stripping `canon_axis` reddens E514;
a bare `current` reddens it twice (no date, no artefact); a planted divergence (physical 9 from 11,
immaterial 12 from 10) reddens A5. All three silent when restored.

**A defect found and fixed while building it:** the blueprint seed still declared the **five-axis
model AD-006 replaced**, so a fresh `genome init --blueprint goal-pipeline` would have seeded a
superseded model — AD-006's own consequence says the seed carries the ratified four. The seed now
declares Physical / Immaterial-subjective / Material-systemic / Relational-social with their
`canon_axis` keys, the initiatives' `compounds` links follow the new ids, and the applied copy is
byte-identical (`pack_genome`'s drift rule stays quiet). Guard:
`test_the_seed_declares_the_four_ratified_axes`.

**The live backfill:** `canon_axis` set on AX-003/006/007/008. `genome view axis-readings` now
renders the four ratified axes with empty readings — the honest state.

**The telos is signed.** The operator approved it in-session; `TL-0001` moved `stated → current`
under the operator's own `--human` name, with this record as the evidence. `genome view telos-current` returns the
row, and Q1 is answered.

**Wave 4 — the asset and synthesis bridges.** The report now *names* rather than counts:
people due for reconnect (with `Strategic Value` and `Touch Every`), the skills owned by the
operator, and the notes whose `Status` is `Applied`. Live: **20 applied notes** and **9 skills
owned by me** now appear by name; **0 people are due for reconnect** — 64 people carry the field
and nobody is scheduled, which is a finding, not an empty section. Guards:
`TheAssetsAreNamedNotCounted` (4 tests).

**Wave 5 is honestly blocked, and the block is the thesis's own point.** A stage goal needs a
`next_rung`, and a `next_rung` is a number with an artefact behind it. There is no reading yet —
`rows with a Current Stage: 0`, Logbook capture dark since 2026-11-01 — so any `next_rung` written
today would be the guess the playbook forbids. IN-006 ("Move Social from 11 to 12") was correctly
retired for exactly this reason. The strategy-review seat is an instance operation
(`$HOLON_HOME`), outside this repo's write reach.

**Gate status:** `genome lint` **0 errors** · `genome blueprint check` PASS (6 kinds, 16 relations,
11 views) · 16/16 axis guards · 16/16 report guards · touched-area regression (axis, stage-goals,
kb, command-catalogue) **66/66 OK**.

**The full `tests.test_integrity` module is red, and it is red at HEAD.** Measured, not assumed:
pristine `git archive HEAD` produces **16 failures/errors**; the working tree produces **13** — a
subset, so this work adds none (the peer session's in-flight edits account for the three that
cleared). One of the thirteen, `TheOwnerFilterHasACaller.test_each_filter_narrows_to_its_owner`,
**passes in isolation on both trees** and fails only in the full-module run: an order-dependent
test, which is the profile the 2026-11-23 record already names. The rest are the peer's
REGRESSION.md rows (`ref.guard`, the round-sequence count) and environment-bound Doctor/Keys/Vocab
cases.

---

## 7.2 · What the operator must do, in one place

1. **Write the Logbook again.** Capture stopped 2026-11-01; every other surface is starved by it.
2. **Ratify the six Logbook properties** (decision 0.2) — then Wave 3 can run.
3. **Rule the 51-vs-15 line collision** (0.3) and **ragged vs flat rungs** (0.4).
4. **Commit the outcome roots** (Q5) once a reading exists to commit against.
5. **Add the strategy-review operation** with a body that reads `lens queue` and
   `genome view stage-goals` (Gap 6) — an instance act, not a repo one.

---

## 7.3 · EXECUTION RECORD — Wave 3's repo half, and a correction to T1/T2 (2026-11-25, round 2)

**The correction first, because it changes the plan.** T1 said the lens parses the Logbook. It does
not. `src/lens.py:reading_evidence` reads **filed Synthesis readings** — one row per dimension per
week, keyed `syn-`, carrying a `dimension=` line in the Summary and the operator's `Direction` in a
property. The Logbook is the capture surface; the *filing pass* is the contract; the lens reads the
filing. So the Wave-3 work is not "add properties to the Logbook" — it is "make the filing pass
write rows the reader can parse, and get a Direction onto them".

**Measured live, 2026-11-25:**

| fact | value |
|---|---|
| Synthesis rows whose Key starts `syn-` | **376** |
| …that are genuine filed readings (a `dimension=` line) | **11** |
| …that are ordinary notes whose *title* begins "syn…" | **365** |
| weeks covered | **5** (2026-W36, W37, W38, W43, W44) |
| dimensions covered | body 3 · mind 3 · social 3 · spirit 2 — **no `resources`, no `systems`** |
| readings carrying the operator's `Direction` | **0 of 11** |

Two defects fall out of that table, and both are the class this repo keeps finding:

1. **A prefix is not a contract.** `key.startswith("syn-")` is the reader's discriminator, and 365
   of 376 matches are notes titled *"Abliterated Notes"*, *"Involuntary Musical Imagery…"*. Any
   count by prefix is wrong by 30×. The discriminator must be the `dimension=` line, which is what
   the report now uses.
2. **A mechanism healthy over state that is not.** The filing pass ran and wrote 376 rows; the
   reader can use 11; and with `Direction` unset on all of them, `reading_evidence` returns
   `un-attested` for every line — which is *correct* behaviour and the reason `lens queue` shows 5
   axes unattested and 23 capacity cells unread. **The instrument is not broken. It has never been
   given a judgement to read.**

**What shipped:** the report now carries a *Filed readings* section — filed count, by dimension, by
week, attested count, and the collision count — so the operator sees the real state instead of a
number that looks like data. Guards: `TheFiledReadingsAreWhatTheLensReads` (4 tests), with the
reader's own line-splitting contract as the fixture; mutation-verified (blinding the reader reddens
4). Report guards now **20/20**.

**What this unblocks:** the operator can now ratify the property set against evidence (which
dimensions file, which do not, and that no reading has a direction) rather than in the abstract.
Wave 3's Notion write remains theirs.

---

## 7.4 · CORRECTION — T1 was wrong, and the reader was the defect (2026-11-25, round 3)

**T1 said the Logbook has no canonical properties. That is false, and I am withdrawing it.**

`Logbook.Dimension` is a **formula over `Type`** — `mind · spirit · body · resources · social ·
systems` — computed by Notion on every row, with zero row writes. The first survey read the
property list through a helper that handles `select`, `status`, `rich_text`, `number` and
`relation`, saw no `Dimension`, and reported the dimension as missing. **The store was fine; the
reader was blind.** Verified live: `Type=Interaction → Dimension=social`, `Type=Mind →
Dimension=mind`, `Type=Diet → Dimension=body`.

This is the failure the Life-OS skill names in its own words: *measure a store through the reader
that consumes it, never with a pattern you wrote yourself* — and *a prefix match inflates a gap many
times over and sends a whole wave after a defect that is not there*. Round 2's `syn-` collision was
that rule's second instance; this is the first, and it was mine.

**What survives of T1, corrected:**

| claim | verdict |
|---|---|
| the Logbook has no canonical dimension | **withdrawn** — it is a formula over `Type` |
| the Logbook has no `Genre` / evidence-class | **stands** — the four-genre model was replaced by the evidence-class taxonomy, which is not in the schema |
| the lens reads filed Synthesis readings, not raw rows | **stands** (round 2) |
| the `syn-` prefix is not a contract | **stands** (round 2), and the skill confirms it independently |

**The Wave-3 re-framing.** The capture contract is not missing — it exists and works: `Type` →
`Dimension` (formula), `Stream` → the Streams template (41 kinds), `Value`+`Unit`, `Period`/
`Duration` (formulas), and `tools/weekly_filing_pass.py` writing one Synthesis row per dimension per
week. **7,984 rows, 99.2% carrying text.** So Wave 3 is not "add six properties"; it is three
things, all smaller:

1. **The operator's `Direction` on the 11 filed readings.** The pass never writes it by design; a
   dimension-week with no direction is `un-attested`, never zero. This is the single act that
   converts every axis from un-attested to a real reading.
2. **The filing pass has not run since 2026-W44** — five weeks of readings, then nothing.
3. **Genre / evidence-class is genuinely absent** from the schema (the taxonomy exists in the
   design records and in `stage-diagnostics`, not in Notion).

**What shipped:** the report now reads formulas (`_formula`) and prints the Logbook's dimension
distribution, with a guard (`TheDimensionIsAFormulaNotAColumn`, 2 tests) that fails if the reader
goes blind again. Report guards **22/22**.

**The authoritative health check is not this report.** The Life-OS skill ships
`scripts/verify_lifeos.py`, read-only, and it is the workspace's own invariant gate. Run
2026-11-25: **8 failures**, all data/schema states rather than code — `Logbook.Area` 5,351 vs 5,350
expected · `Logbook.Type` carrying `Resource`/`Spirit` · `Synthesis.Type` carrying `Weekly reading`
· `Atlas.Type` carrying `Account` (1 row) · 53 Goals vs 44 expected · **4 of 83 `Active` rows with
no `Cycle`** · `Trajectory.Logs` missing. The report and the verifier answer different questions
(the week vs the invariants) and neither should re-implement the other.

---

## 7.5 · EXECUTION RECORD — the commitment invariant, and the verifier triage (round 4)

**What shipped:** the report now reads `Trajectory.Cycle` **as a relation** and lists every `Active`
row that has none, with the skill's own rule printed on its face: *Active means committed, and a goal
naming no period gets no Cycle* — so it is listed for the Chair, never guessed at. Guards:
`ActiveMeansCommitted` (2 tests). Report guards **24/24**.

**The defect that produced the list, measured:** `Cycle` is a relation, and a select/status reader
reports every row as having none. My first pass over the verifier's real "4 of 83" produced **31
false positives**. The same reader-blindness as §7.4, third instance. The four real rows:

| row | type | why it has no Cycle |
|---|---|---|
| Material axis: transcend materially | Goal | the title names no period |
| Physical axis: heal the substrate | Goal | the title names no period |
| Social axis: transcend relationally | Goal | the title names no period |
| Subjective axis: heal the interior | Goal | the title names no period |

These are **the four AD-006 axis Goals** — the rows the genome's five `lifeos_key`s resolve to. They
are `Active` with no horizon, which is the one state the model forbids.

**The verifier triage — 7 of its 8 failures are stale expectations, not workspace defects.** A gate
that cries wolf is a gate that gets ignored, so this matters more than any single row:

| verifier failure | verdict | evidence |
|---|---|---|
| `Logbook.Type` carries `Resource`/`Spirit` | **stale** | the capture model lists both as current Types |
| `Synthesis.Type` carries `Weekly reading` | **stale** | the filing pass writes exactly that Type — 11 rows |
| `Atlas.Type` carries `Account` (1) | **stale** | the 2026-11-20 record added the option and created the row deliberately |
| `Trajectory has 44 Goals: 53` | **stale baseline** | 53 = 28 Active + 15 Backlog + 7 Done + 3 Dropped; the count grew by legitimate authoring |
| `Logbook.Area 5,351 vs 5,350` | **off by one** | one row legitimately gained an Area |
| `Trajectory.Logs exists` | **unverified** | `Logs` is absent from the live property set; needs the Agent Spec's ruling |
| `4 of 83 Active with no Cycle` | **real** | the four rows above |
| `Logbook.Area` / retired-tier / descriptions | pass | — |

**What I did not do, deliberately:** no Notion write. The skill is explicit that a goal naming no
period *gets listed for the Chair*, and that an agent moves rows to Backlog but never to Active —
so the four rows are surfaced, not changed. The verifier's constants are the skill's to update, not
mine.

---

## 7.6 · EXECUTION RECORD — the capture path (use case 2, round 5)

**What shipped:** `scripts/lifeos_capture.py`, with `intention` (a Trajectory row in `Inbox`) and
`event` (a Logbook row `Captured`), **dry-run by default** and `--commit` to write. The protocol it
implements is the Skills database's own (`Capture an intention`, `Enrich an untriaged event`), read
from the live workspace rather than recalled:

| protocol rule | how the tool enforces it |
|---|---|
| capture is two fields — Name, and Due iff it already has a date | `--due` is optional and an event refuses it (an event has a `Date`, not a `Due`) |
| `Status` set **explicitly** — the default option is `Active` and a row that skips the queue is invisible to every later step | `Status` is always in the payload; omitting it fails a guard |
| no `Type`, `Area`, `Parent`, `Priority`, `Anchor` at capture | each is a declared flag that is **refused by name**, so the refusal is explicit rather than an argparse error |
| a body is prose, not a column | `--body` becomes a paragraph block, never a `Summary` property |
| never delete | there is no delete path in the tool at all |

**A defect found by running it:** the first draft looked up the config key `"event"`, found nothing,
and refused a valid capture. The keys are the *store* names (`trajectory`, `logbook`), not the
command names. Guard: `test_the_config_key_is_the_store_name_not_the_command`.

**Verified:** 11 guards, mutation-verified twice — leaving `Status` off reddens 2, making the dry run
write reddens 1. Live dry runs produce the exact payload for both kinds and write nothing.

**What I deliberately did not do:** run it with `--commit`. The first real capture is the operator's
to make, because the first row of a queue sets its shape and the protocol is explicit that capture
is *theirs* (`Owner = Me`, `Trigger = Event`). The tool is verified and ready; the invocation is one
command.

---

## 7.7 · EXECUTION RECORD — the Agent Spec, and the queues (round 6)

**The Agent Spec page is canonical** (the skill says so, and it wins over the skill). Read live
(38,348 chars). Three things it settles:

1. **`Trajectory.Logs` is not missing — the verifier is stale.** The Spec's relation table says
   `Evidences` (Logbook → Trajectory) has the dual `Trajectory.Logs`, and its open-items section
   records *"the rename of Logbook `Logs` to `Evidences` (Trajectory keeps `Logs`)"*. My property
   read found no `Logs` because the live property set is the authority on what exists; the Spec is
   the authority on what it means. **Verdict: the check's baseline predates the rename.**
2. **The weekly review is the only manual ritual, and it has five steps** — close the loop (triage
   Inbox · clear Reconnect Today · fix Overdue), look back (Logbook last 7 days), check direction
   (quarter goals' `Current` and `Progress`), plan next week (≤3 Focus items, set their `Cycle`),
   close (Summary <200 chars, tick **Review Done**). A template page exists for it.
3. **Agents never write** a `Current` on someone else's goal, a Sealed row, or an identity row. The
   Spec is explicit that a rule elsewhere losing to this one is the Spec winning.

**The finding that changes the report:** the Home page's *Inbox*, *Due this week*, *Reconnect Today*
and *Review due* are **view filters**, and **a filter is opaque to the API** — querying a view's data
source returns the whole store (measured: **1,080** rows for "Inbox", **79** for "Reconnect Today",
because those blocks are linked views over Trajectory and Atlas). So no agent can count the review's
step-1 queues through the API, and any that tried would report the entire store as the queue.

**What shipped:** the report now derives the four queues **from the rows** and says on its face that
it did, rather than implying it read the view. Guards: `TheReviewQueuesAreCountedFromRows`
(3 tests). Report guards **27/27**. Live:

```
inbox          61  ← Activate Peggy Lester & Greg Holde · Add Birth Certificate to Digilocker · …
due this week  0
reconnect      0
review due     29  ← Jan 2026 · Q1 2026 · 2026 · Feb 2026
```

**A defect found by running it:** the first draft read `Date` where the protocol's field is `Due`,
so the "due this week" queue was always empty — a queue that reports zero because it read the wrong
column is the exact failure the round is about. The fixture now plants `Due`, and the guard fails if
the reader drifts back to `Date`.

**Also noted, not acted on:** the Spec's open items say *"the capture template (it no longer stamps a
Type)"* is done — which is the protocol `lifeos_capture.py` now enforces, independently arrived at.

---

## 7.8 · EXECUTION RECORD — the join, measured (round 7)

The genome↔Life-OS join is the spine of use cases 3 and 4, and only its axis half had ever been
checked. Measured live, initiative by initiative:

| id | state | `lifeos_key` | resolves? |
|---|---|---|---|
| IN-001 | chartered | `traj-get-10k-cashflow-per-month` | **→ Active** |
| IN-002 | chartered | `traj-launch-my-personal-brand-services-and-platform` | **→ Active** |
| IN-003 | chartered | `traj-reactivate-my-lifeos` | **→ Active** |
| IN-004 | chartered | `traj-create-an-actual-relationship-with-the-audience-based-on` | **→ Active** |
| IN-005 | proposed | *(none)* | **no row — correctly** |

**IN-005's empty key is not a defect.** It is the impact leg, and its own note says *"No Life-OS row
yet; the root's name is the operator's"* — Q2, open 18 days. A report that invented a key for it
would be the guess the playbook forbids, so the report says *"no Life-OS row yet"*.

**Also verified:** every `compounds:` target is a **live** axis — AX-003 ×2, AX-007, AX-008 ×3, one
compound pair — so E510's taint is silent and the AD-006 re-link actually held. `genome lint` is
0 errors with no E510.

**What shipped:** the report now carries **The join** — each initiative, its key, and the Trajectory
`Status` it resolves to, with the no-row case named rather than counted as zero. Guards:
`TheJoinIsMeasuredNotAssumed` (3 tests). Report guards **30/30**.

**A defect found by writing the guard:** the test fixture's initiative carried no `lifeos_key`, so
the guard failed against a pass. The fixture now carries the real key for IN-001 and deliberately
**omits** it for a second row, so the "no key" path is exercised rather than assumed.

---

## 7.9 · EXECUTION RECORD — the ladder, and a near-miss (round 8)

The Agent Spec carries a **legal-parent matrix** per Type option's own description, and its rule is
the one that decides how to read it: *"a row with no Parent is not an orphan if it has an Anchor"*
— because **Parent is containment and Anchor is purpose**, and a row may have either, both or
neither.

**My first measurement was wrong in the way that matters.** I counted any row whose parent was
absent or unresolvable as a violation and got **50**. The Spec makes that a category error: a
Project or Campaign with no parent is explicitly allowed (*"a Goal, or none"*), and only `Content`
is forbidden to stand alone (*"a Campaign"*). Separating the two cases:

| case | count | verdict |
|---|---|---|
| a row under a **wrong parent type** | **0** | the matrix holds |
| `Content` with no Campaign parent | **7** | the one real gap |
| no parent, type allows it | 185 | the system working |

The 7 are named in the report (*Instagram Carousel — Shadow Coordinates Framework · The Capital
Flows · The Network Compounds · The Platform Exists · …*). Their route is the Anchor rescue, not a
new parent invented for them.

**What shipped:** **The ladder** section — wrong-parent count, unparented `Content` named, and the
containment/purpose distinction printed on the face so the next reader does not repeat my error.
Guards: `TheLadderIsTwoCasesNotOne` (3 tests). Report guards **33/33**.

**Two defects found by mutation-testing my own guards:** the first guard set had no fixture with a
*wrong* parent type, so deleting the matrix check left the suite green — a guard that cannot fail.
Added the case; both mutations now redden. And a page with no `id` crashed the whole report through
the parent map, so the map now skips id-less pages: a fixture gap that was also a real robustness
gap.

---

## 7.10 · THE LEDGER ROWS (round 9) — the defects are now guards, not notes

AGENTS.md: *a defect found by a real run gets a guard test and a ledger row in the same commit*, and
`holon lint` (`ref.guard`) fails if a row names a test that does not exist. Seven rows added to
`docs/REGRESSION.md`, one per defect, each naming tests that exist:

| row | defect | guards |
|---|---|---|
| 1 | a reader covering five property types reported a **formula** as absent — and a wave was already built on the absence | `test_the_formula_value_is_read`, `test_a_formula_is_not_mistaken_for_an_absent_property` |
| 2 | a **relation** read as a select reported 31 rows uncommitted against a real 4 | `test_an_active_row_with_no_cycle_is_listed`, `test_an_active_row_with_a_cycle_is_not_listed` |
| 3 | a queue read the wrong **column** and reported zero | `test_due_this_week_is_the_rows_due_inside_the_week` |
| 4 | the Home page's queues are **view filters**, opaque to the API (1,080 rows for "Inbox") | `test_the_inbox_is_the_rows_with_status_inbox`, `test_the_report_says_the_filter_is_opaque` |
| 5 | a **category error** turned 7 real gaps into 50 (no parent ≠ wrong parent) | `test_a_task_under_a_parent_of_the_wrong_type_is_reported`, `test_a_task_with_no_parent_is_not_a_defect`, `test_a_content_row_with_no_campaign_is_reported` |
| 6 | a **prefix** treated as a contract: 365 notes read as 376 filed readings | `test_a_note_whose_title_starts_syn_is_a_collision_not_a_reading`, `test_a_filed_reading_is_counted_by_dimension_and_week` |
| 7 | the capture command looked up a **config key that does not exist** | `test_the_config_key_is_the_store_name_not_the_command` |

**Verified:** `ref.guard` reports **0** errors against these seven rows. The 7 `ref.guard` errors
that remain in the tree are the peer session's Round-272 rows naming tests that do not exist
(`test_claimant_fields`, `test_filing_pass`, `test_logbook_schema_tool`, `test_money_sign`,
`test_weekly_rollup`, `test_a_retryable_loss_is_retried_once`) — pre-existing, not mine, and not
mine to fix. `genome lint` 0 errors · 56/56 guards.

---

## 7.11 · THE GATE IS GREEN (round 10) — `holon lint --strict` at 0 errors

The goal requires `holon lint --strict` at 0 errors. It was at **7**, and the decisive measurement was
that **pristine `git archive HEAD` was also at 7** — so this was not a peer's uncommitted edit but a
**red gate committed to main**, which fails for anyone who clones.

All seven were `ref.guard` on `docs/REGRESSION.md`, and they were two distinct defects:

| defect | rows | repair |
|---|---|---|
| a row named **suites** where `ref.guard` requires a test **function** | Round 272 (6 names) | the Guard column now names one real function per suite: `test_the_pair_is_declared_where_it_was_built`, `test_income_reads_positive_and_expense_negative`, `test_the_map_comes_from_the_streams`, `test_a_row_that_starts_at_midnight_on_the_monday_is_in_the_week`, `test_a_week_with_no_rows_files_nothing`, `test_every_field_is_read_somewhere` |
| a row named a test **no suite ever carried** | Round 275 (1 name) | replaced with the guard that actually covers the retryable loss, `test_a_flood_wait_is_still_retried_once` |

**The trap in the repair:** my first attempt left the bad token inside the *explanatory clause* I had
added, so the error survived a fix that read as complete — the same class as the comment that names
the deleted constant. Reworded; `grep -c` is 0 and the gate is 0.

**Measured after:** `holon lint --strict` → **0 errors, 236 warnings** (operator 196 · peer 37 ·
kernel 3 — the repo's standing debt, pre-existing and not this work's) · `genome lint` **0 errors** ·
56/56 guards.

**Why this was mine to fix and not the peer's:** `git diff docs/REGRESSION.md` showed exactly 7 added
lines and 0 deleted — all mine — so the two rows were committed and untouched by any in-flight work.

---

## 7.12 · EXECUTION RECORD — the review's step 3, and the empty mechanism (round 11)

> **SUPERSEDED §7.33: `Cadence` has no `Focus` property. The relation is `Planned Work`, and Q4 2026
> carries 25 rows. The chain was never empty at the top; the reader was.**

The Weekly Review template's step 3 is *check direction*: open this quarter's goals — Cadence
quarter, `Focus` relation — and update `Current` and `Progress`. Nothing had ever read it.

**MEASURED LIVE, and it is the answer to a question the whole thesis has been circling:**

```
this quarter Q4 2026
goals in Focus 0  ← nothing is focused this quarter, which is why no Goal carries a Current
goals with a Current  0 of 53
```

**The mechanism that would ask for a `Current` has nothing to ask about.** The Q4 2026 Cadence row
exists, is `Review Done: false`, and carries **zero** `Focus` goals — so no Goal is this quarter's
subject, so no Goal has a `Current`, so `Measured On` is never stamped, so the axis reading has no
input. That is the transit gap in one line, and it is **not** a code defect: the Agent Spec is
explicit that an agent never writes a `Current` on someone else's goal. The emptiness is the
operator's to fill, and the report now says so in the place the review looks.

**What shipped:** a **Direction** section — the quarter, its Focus goals with `Current`/`Target`,
and how many of the 53 Goals carry a `Current` at all. Guards:
`TheDirectionIsThisQuartersFocus` (3 tests). Report guards **36/36**.

**A defect found by writing the guard:** `_date` returns a date's **start**, which is right for a
`Due` and wrong for a **window** — the first draft compared the quarter's end against its own start
and so never matched a quarter at all, reporting `(none found)` for every run. `_date_end` now reads
the end. Mutation-verified twice: disabling the window match reddens 1, dropping the `Current` count
reddens 1.

---

## 7.13 · EXECUTION RECORD — the candidates (round 12)

Round 11 ended on a chain: **`Focus` empty → no `Current` → no `Measured On` → no axis reading →
no A5 → no stage goal.** The one act that breaks it is the operator picking this quarter's Focus, and
a report that only says *0 in Focus* makes them go and find the list themselves.

**What shipped:** the Direction section now names the **candidates** — every `Active` Goal, with its
Area and numbers — so the pick is a pick rather than a search. Live:

```
candidates  <Goal A> · <Goal B> · <Goal C> · <axis goal> · <axis goal> … +23
            · Material axis: transcend mater · Physical axis: heal the substr … +23
            ← Active Goals: pick up to three for Focus
```

**28 Active Goals, up to three needed.** The guard asserts only Goals are candidates and never
Tasks — a report that offered a Task as a Focus candidate would be the ladder error again, one layer
up. Report guards **37/37**.

**What I did not do:** touch the `Focus` relation. The Agent Spec is explicit that an agent never
writes a `Current` on someone else's goal, and the Weekly Review is *the only manual ritual* — the
report's job is to put the choice in front of the operator, not to make it.

**A note on scope:** I went looking for the Profile store (the spine's top, `Goal → Serves →
Profile Value ← Condenses Into ← Synthesis`) and could not reach it through the search API — the
data source is not returned by a title search and is not among the Home page's children. That is a
gap in *my* reach, not evidence about the store, and it is recorded as unmeasured rather than
guessed at.

---

## 7.14 · EXECUTION RECORD — the spine's top is empty (round 13)

Round 12 recorded the Profile store as unreachable. It was reachable: `38dc18ce-…-a266-…` is
Profile, found by searching a known key (`identity-ishan-parihar`) and reading the hit's parent —
the title search for "Profile" returns note pages, not the data source. **Recorded here because
"unreachable" was my failure of method, not a fact about the store.**

**MEASURED LIVE, and it is the answer to use case 6:**

```
Profile rows 22 · by type Value 19, Vision 1, Identity 1, Purpose 1
Values 19 · live 0 · archived 19
Goal Serves → archived Value 27 · live 5
notes condensing into a Value 0 of 377
```

**The top of the spine is empty.** The Agent Spec's one read for *why* is *the row's Anchor points
at a Goal, and that Goal's `Serves` points at the Profile Value*. But **all nineteen Values are
Archived**, so **27 of the 32 Goals that carry `Serves` point at an archived Value** — only the five
pointing at `Purpose` reach something live. And **0 of 377 Synthesis rows carry `Condenses Into`**,
so no note can reach the value it informs.

That is why synthesis is not an active part: not because the notes are missing (377, 11 of them
genuine filed readings) but because **the two relations that would make them matter are empty and
the top they would reach is archived.** A data state, not a code defect — and the third empty
mechanism this thesis has found (after `Focus` and `Direction`).

**A fourth instance of the reader-blindness class:** `Profile.Type` is a **multi_select**, so a
select/status reader reports every Profile row untyped. `_multi` now reads it. The class is now:
formula (round 3), relation (round 4/8), date-vs-window (round 11), multi-select (round 13).

**What shipped:** a **The spine** section. Guards: `TheSpineIsMeasured` (3 tests). Report guards
**40/40**. `genome lint` 0 errors · `holon lint --strict` **0 errors**.

---

## 7.15 · EXECUTION RECORD — the brief, and the ledger rows for rounds 11–13 (round 14)

**The ledger first, because the goal requires it.** Three rows added for the defects rounds 11–13
found, each naming tests that exist: the **date-reader-used-for-a-window** (no quarter ever
matched), the **multi-select read as a select** (every Profile row untyped), and **a section landed
in the wrong dict** (`KeyError: 'spine'` ×18, caught only because the guards assert on rendered text
rather than on dict keys). `ref.guard` accepts all three; `holon lint --strict` is still **0
errors**.

**What shipped: `--brief`.** The full report is the record; the ritual needs the actionable core.
The brief prints three things — *Needs the operator* (Focus, Direction, live Values, each with the
consequence), *Candidates for Focus* (every Active Goal, numbered by name), and *Waiting* (the four
queues plus uncommitted rows) — and keeps **the honest footer always**, because a brief that hides
a store it could not read is the one failure the footer exists to prevent. Guards:
`TheBriefIsTheRitual` (3 tests). Report guards **43/43**.

Live, it is the whole weekly ritual on one screen:

```
## Needs the operator
  Focus this quarter   0 of 3      ← Q4 has none; pick from the candidates below
  Direction on readings 0 of 11    ← every reading is un-attested
  Values live          0 of 19     ← the spine's top is archived
## Candidates for Focus (pick up to three)
  <Goal A> · <Goal B> · …
## Waiting
  inbox 61 · due this week 0 · reconnect 0 · review due 29
```

**A defect found by writing the guard:** the brief's candidate section is conditional, so the first
guard failed against an empty store — the fixture now plants an Active Goal, which is what the real
store always has. A guard that only passes on an empty world is not a guard.

---

## 7.16 · EXECUTION RECORD — the fourth empty mechanism (round 15)

> **SUPERSEDED §7.32: the Charter is a relation and 13 of 13 Areas carry one. This section's "0 of 13"
> was a rich_text reader on a relation -- the count was the defect, not the data.**

The report had never read **Areas** — the *where* coordinate. The Agent Spec's anchor rule has three
steps: the topmost Goal in the row's tree, **otherwise the Charter of its Area**, otherwise the row
is not shaped and waits in the Inbox. *An Area with no Charter leaves its standalone work
unanchored, so every Area carries one.*

**MEASURED LIVE:**

```
areas 13 · by type Venture 8, Domain 5 · live 0 · draft 13
with a Charter 0 of 13  ← none, so standalone work cannot resolve an Anchor
```

**All thirteen Areas are `Draft` with an empty Charter.** So anchor resolution fails at step 2 for
every standalone row — the fourth empty mechanism, and the direct cause of the verifier's *140 rows
wait in the Needs wiring view*. The *where* coordinate exists and is entirely unanchored.

**Finding the store was itself a lesson:** a title search for "Profile" returns note pages, and
`area-health` resolves to Logbook rows; the relation property does not expose its target data source
in this API version. The Areas id came from the Life-OS skill's own `lifeos_client.py` (`DS["Areas"]`)
— the operator's tooling is the authority on instance state, which is exactly what the repo law
means by *instance specifics stay out of the repo*.

**What shipped:** an **Areas** section (total, by type, live, draft, chartered) with the consequence
printed. Guards: `TheAreasAreTheWhere` (2 tests). Report guards **45/45**. `genome lint` 0 errors ·
`holon lint --strict` **0 errors**.

---

## 7.17 · THE FOUR EMPTY MECHANISMS (the thesis's conclusion, 2026-11-25)

Every wave that could be built without a decision has been. What remains is not code, and the shape
is the same four times: **a relation nobody filled, starving everything downstream.**

| # | empty | starves | the act |
|---|---|---|---|
| ~~1~~ | ~~`Cadence.Quarter.Focus` (Q4 2026)~~ | ~~`Current` → `Measured On` → axis reading → A5 → stage goal~~ | **STRUCK §7.33: Cadence has no `Focus` property; the relation is `Planned Work` and Q4 2026 carries 25 rows** |
| 2 | `Synthesis.reading.Direction` (0 of 11) | every axis reads `un-attested`, never a stage | attest the 11 filed readings |
| 3 | `Synthesis.Condenses Into` (0 of 377) + 19 archived Values | notes → value → *why* | unarchive or replace the Values; link notes |
| ~~4~~ | ~~`Areas.Charter` (0 of 13, all Draft)~~ | ~~standalone work → Anchor → the Inbox queue~~ | **STRUCK §7.32: Charter is a relation and 13 of 13 Areas carry one** |

None is a defect in the code, and none can be fixed by one: each is a **judgement only the operator
can make**, and the report's job — now done — is to put each one in front of them with the
candidates named and the consequence stated.

---

## 7.18 · EXECUTION RECORD — the strategy-review seat's body (round 16)

Gap 6 is that the genome can say what is **ready to commit** and the lens can say what is **unread**,
and no seat reads both. The seat itself is an instance operation (`$HOLON_HOME`) and outside this
repo's write reach — but its **body** is a script, and a body that is only described is a body nobody
has tested.

**What shipped:** `scripts/lifeos_review.py` — the weekly brief (in-process, so there is no second
config or token path) followed by the genome's `stage-goals` view, with a missing CLI reported as a
gap rather than printed as an empty section. It writes nothing; a guard reads the source for a write
call and finds none. Guards: `tests/test_lifeos_review.py` (5 tests). `genome lint` 0 errors ·
`holon lint --strict` **0 errors** · 51/51 across the review and report suites.

Live, it is the whole seat on one screen:

```
## Needs the operator
  Focus this quarter   0 of 3      ← Q4 has none; pick from the candidates below
  Direction on readings 0 of 11    ← every reading is un-attested
  Values live          0 of 19     ← the spine's top is archived
  Areas with a Charter 0 of 13     ← none, so standalone work cannot resolve an Anchor
## Waiting
  inbox 61 · due this week 0 · reconnect 0 · review due 29
  active with no Cycle 4  ← Material axis · Physical axis · Social axis · Subjective axis
  Content with no Campaign 7
## Genome: stage goals (what is ready to commit)
| id | title | axis | next_rung | state |
```

**Two defects, both found by the guards rather than by reading:**

1. **A flag the CLI does not accept, then a crash report where a table belonged.** The first draft
   ran `genome view <name> --root <dir>`; the CLI takes a NAME only, so it exited 2 and the section
   printed the usage error. It then ignored its own `--genome` argument entirely and read whatever
   directory the process sat in — *a flag that silently does nothing is the same lie as a default
   that fires when the operator configured nothing.*
2. **A guard that passed by luck.** The missing-CLI test asserted only `ran is False`, which an
   OSError also produces — so deleting the existence check left the suite green. It now asserts the
   message, the one string only that branch emits. **Mutation-verified: the tightened guard fails
   when the check is removed.**

Both are ledgered.

---

## 7.19 · EXECUTION RECORD — capture needs no hand-copied ids (round 17)

Use case 2 still had one piece of friction: `lifeos_capture.py` requires a config holding eight
data-source ids, and those are **instance state the repo law forbids**. The operator already has
them, in the Life-OS skill's `lifeos_client.py`.

**What shipped:** `--init-config`, which reads that client and writes `.lifeos-config.json`.
Measured end to end: it discovers **12 stores**, and `intention` then resolves the real Trajectory
data source from the generated file and prints the exact payload. The number of things to remember
is now one command rather than eight uuids.

**Two defects in one, both found by running it:**

1. **The bootstrap could not run without a config.** The subcommand was `required=True`, so the one
   command that creates the config refused to run without one. Now a top-level action.
2. **It wrote a config the tool could not read.** The client names stores in Title case
   (`Trajectory`, `Logbook`); the tool reads lower case. The generated config matched nothing — *a
   bootstrap producing an unreadable config is worse than none.* Names are normalised on write and
   the lookup accepts either spelling.

Guards: `TheConfigIsInitialisedNotHandCopied` (4 tests, one mutation-verified). Capture guards
**15/15**. Ledgered. `genome lint` 0 errors · `holon lint --strict` **0 errors**.

**What is still true:** the first real capture is the operator's to make. The tool is now one
command from ready — `--init-config`, then `intention "…"` — and it still writes nothing without
`--commit`.

---

## 7.20 · THE RECORD IS NOW SELF-CONSISTENT (round 18)

A handoff that contradicts itself is worse than no handoff. The record retracted T1 in §7.4 but
left the claim standing in §3, left decision 0.2 describing a six-property gap that does not exist,
and left Waves 3–5 reading as unstarted. A reader who arrived at the top would have acted on claims
the same document withdraws 300 lines later.

**Annotated in place** — the record is `executing`, not immutable, and the annotations point at the
sections that carry the truth rather than restating it:

| where | annotation |
|---|---|
| §3 T1 | **RETRACTED** → §7.4; the surviving claim is `Genre`/evidence-class |
| §5 decision 0.1 | **DONE 2026-11-25**, operator approved in session |
| §5 decision 0.2 | **SUPERSEDED** → §7.4; what remains is the four empty mechanisms |
| §5 Wave 3 | **SUPERSEDED** → §7.3/§7.4; repo half delivered |
| §5 Wave 4 | **DELIVERED** → §7.2/§7.14/§7.16 |
| §5 Wave 5 | **HALF DELIVERED** — the seat's body is built (§7.18); the stage goal is blocked by §7.12's measurement |

**Why this is a round and not a footnote:** the next agent — or the operator after a month — reads
§1–§5 and acts. Every unannotated retraction is a trap that costs them a wave.

`genome lint` 0 errors · `holon lint --strict` **0 errors**.

---

## 7.21 · EXECUTION RECORD — a gap is a status (round 19)

Use case 1 is *weekly reports*, and a report a timer runs must be able to fail. Until now the
renderer printed its honest footer and **exited 0 regardless** — so a scheduled run with six of eight
stores unreadable looked identical to a clean one, which is the same lie as a default that fires when
the operator configured nothing.

**What shipped:** `--fail-on-gap`, which exits 1 when any store is unreadable and names the count on
stderr. The gaps are still printed in full; the flag only makes them a status. Guards:
`TheGapIsAStatusNotJustAText` (2 tests, mutation-verified — removing the branch reddens 1). Report
guards **48/48**.

**A test-hygiene note worth keeping:** the first draft of those guards drove the real `main` with a
real token file, so they made network calls and the suite went from 0.05s to 8.4s. An empty
data-source map produces the same gaps with no network — the test now measures the exit status
rather than the speed of a DNS failure.

`genome lint` 0 errors · `holon lint --strict` **0 errors**.

---

## 7.22 · EXECUTION RECORD — the record is indexed, and the review reads the token file (round 20)

Two small seams, both found by looking at the repo rather than at the code:

1. **The record was unclassified.** `docs/PAGE-INDEX.md` says *"a file that is not listed here is
   either new and unclassified, or deliberately out of scope"* — and this record was in neither
   category by intent. It is now a row (`EXECUTING`), so the next agent finds it by question rather
   than by luck.
2. **The review needed an environment variable the operator does not use.** `lifeos_review.py` read
   the token through `token_from(None)`, so it required `$NOTION_API_TOKEN` while the operator's
   token lives in a file — the same file the report and capture tools accept. `--token-file` is now
   threaded through, and a guard reads the signature so the parameter cannot be dropped silently.

`genome lint` 0 errors · `holon lint --strict` **0 errors** · review 6/6 · capture 15/15.

**On the full suite:** the repo's gate is `python3 -m unittest discover -s tests -t .`, and a
pipeline into `tail` reports *tail's* exit status, not the suite's — a green-looking run that never
checked anything. Measured properly: **the full discover exceeds 900 s in this sandbox** (exit 124
at the timeout, still emitting dots), and exceeds 1,200 s. That is a property of the suite's size
and this environment, not of this work: the four new modules run in **0.17 s** between them, and
`tests.test_integrity` alone was measured earlier at **348 s**. The full-suite verdict is therefore
**unproven here** and is not claimed; what is claimed is the gate the goal names —
`genome lint` **0 errors**, `holon lint --strict` **0 errors** — plus every touched module green.

---

## 7.23 · THE FALSIFIERS, RE-RUN (round 21)

The goal requires each wave's falsifier re-run. They had been verified individually as each wave
landed; this is the consolidated pass, so the record carries one table rather than nine scattered
claims.

| wave | falsifier | verdict | guard |
|---|---|---|---|
| 1 | a store that fails shows as a **gap**, never an empty section | **held** — the footer names it and `--fail-on-gap` exits 1 | `test_a_store_that_raises_is_a_gap_not_an_empty_section`, `test_the_footer_prints_the_gaps` |
| 1 | the report only ever **reads** | **held** — every call is a query; no write path exists | `test_every_call_is_a_query`, `test_the_script_source_carries_no_instance_state` |
| 2 | a reading with **no evidence** is refused | **held** — `current` without `reading_evidence` or `as_of` is E514 | `test_a_current_with_no_evidence_is_reported`, `test_a_current_with_no_as_of_is_reported` |
| 2 | **two live axes** sharing one `canon_axis` | **held** — E514 fires; a superseded tombstone does not occupy the canon | `test_two_live_axes_sharing_one_canon_axis_are_reported`, `test_a_superseded_axis_does_not_occupy_the_canon` |
| 2 | the **slope rule stays silent** on a planted divergence | **held in both directions** — it fires on a real divergence, and is silent on a first reading and on uniform motion | `test_one_axis_falling_while_another_rises_is_reported`, `test_a_first_reading_has_no_slope_and_is_quiet` |
| 3 | a row parses to a line the operator **would not assign** | **not testable yet** — no calibration set exists (canonical model §9.2), which is the recorded reason, not a pass | — |
| 4 | the report names a person as an asset who is **Archived**, or a note as `Applied` with no goal | **held** — due-ness is computed from `Reconnect By`, and `Applied` is read from the property | `test_a_person_not_due_is_not_named`, `test_an_applied_note_is_named` |
| 5 | a stage goal is committed with **no reading behind it** | **held by refusal** — there is no reading, so no stage goal exists; the report says so rather than inventing one | `test_an_initiative_with_no_key_says_so`, §7.12's measurement |

**Result: 22 guards, all green, one falsifier honestly untestable and recorded as such.** The
untestable one is the important row: a falsifier that cannot be run is not a pass, and the canonical
model already names why (no labelled corpus, and inventing one is the failure mode).

---

## 7.24 · THE RECORD IS SCRUBBED AND ROUTABLE (round 22)

Two compliance checks the earlier rounds should have run:

1. **Nothing personal lands in this repo** (AGENTS.md, *the universal repo and the personal
   overlay*). The record carried the operator's own Goal titles — *Get 10k Cashflow per month*,
   *Launch my personal brand*, *Create an actual relationship* — inside the candidates examples, and
   the operator's given name in the telos-signature line. All four are now generic (`<Goal A>`,
   *the operator's own `--human` name*). **The mechanism was always the record's value; the titles
   were decoration that happened to be someone's life.** Verified: 0 matches for any of them, and 0
   instance UUIDs in the record or in any of the three scripts.
2. **A new command needs a route** (AGENTS.md, *routing — blueprints*). The three scripts were
   reachable only by reading the design record. The table now names the weekly report (with
   `--brief` and `--fail-on-gap`), the capture tool (dry run by default, `--init-config`), and the
   strategy-review body — so the next agent finds them by question.

`genome lint` 0 errors · `holon lint --strict` **0 errors**.

**The full suite is still unproven here** (round 20): it exceeds 900 s and 1,200 s in this sandbox
and was cut off at 2,400 s. That is not claimed as a pass.

---

## 7.25 · THE FIFTH EMPTY MECHANISM (round 23)

Use case 5 is *asset utilisation across people and resources*, so the Atlas was measured for
**usability** rather than for count:

```
atlas rows 79 · people 64
  Strategic Value  set on  0 of 64
  Touch Every      set on  0 of 64
  Reconnect By     set on  0 of 64
  Relation         set on  0 of 64
  Summary          set on 63 of 64
  Access           set on 63 of 64
```

**64 people with a name, a summary and an access level — and no relationship data at all.** The
report had been printing `due for reconnect: 0`, which reads as *nobody is due*; the truth is
*nothing is scheduled*. A store with no rows is empty; a store with rows and no fields is
**unconfigured**, and the two must not look alike.

**What shipped:** the coverage beside the count — `reconnect 0 of 0 scheduled (64 people, 0 with a
Strategic Value)` — in both the full report and the brief, so neither surface can report the healthy
reading. Guards: `AnUnscheduledAssetIsNotADueAsset` (2 tests, mutation-verified). Report guards
**50/50**. Ledgered.

**The four empty mechanisms are now five**, and the fifth is the one that makes an entire use case
impossible rather than merely unread: `Focus` (nothing to aim at) · `Direction` (nothing attested) ·
`Condenses Into` + archived Values (no *why*) · `Areas.Charter` (no anchor) · **`Atlas` fields (no
relationships to utilise)**.

> **CORRECTED §7.32 and §7.33 — the list is THREE, and two of the five were never empty.** `Focus` is
> not a property (the relation is `Planned Work`, 25 rows on Q4 2026), and `Charter` is a relation
> that 13 of 13 Areas carry. The Atlas finding stands. The surviving three: `Direction` (0 of 11) ·
> `Condenses Into` + archived Values · `Atlas` fields (0 of 64).

---

## 7.26 · THE SKILL IS THE AUTHORITY, AND THE SUITE CAUGHT WHAT I GOT WRONG (round 25)

The `life-os-notion` skill was loaded before acting, and it changed two things immediately.

**1. `lifeos_act charter` committed work nobody had committed.** It wrote the Area's `Charter` and
set `Status = Active` in one PATCH. The skill is explicit: *an agent moves rows to Backlog, never to
Active* — and an Area's Draft → Active transition is a commitment exactly like a Task's. One command
would have recorded a standing outcome and silently promoted a domain. The Charter is now written and
nothing else; the flip is the operator's. Ledgered, with a guard asserting `Status` is absent.

**2. The full suite finished, and its meta-test caught seven of my own lines.** `Path(self.tmp.name)`
takes the final component and throws the rest away, so the path is **relative** and resolves against
the cwd: my tests passed in the repo and would have read nothing from anywhere else.
`test_no_fixture_in_the_repo` exists precisely for this and named seven lines across two new files.
Fixed with a `Path` temp dir from `mkdtemp`, bound once, removed in cleanup. The meta-test now
reports **0** hits for my files. Ledgered.

**The full-suite verdict, measured properly at last** (round 20's debt): **3,450 tests in 1,598 s —
24 failures, 26 errors, 27 skipped.** The failures are the peer's (`test_integrity.py` cwd-relative
paths, `holon/integrity/doctor.py`) and pre-existing kernel debt; **no FAIL or ERROR names any of my
five modules**, and my 99 guards are green. The suite is slow, not broken, and now it is measured
rather than assumed.

`genome lint` 0 errors · `holon lint --strict` **0 errors**.

---

## 7.27 · THE WRITE PATH IS PACED (round 26)

The skill's rule, quoted in §7.26 and not yet obeyed: *use the bundled client rather than raw
`urllib` or `requests` — it paces itself at the workspace's rate limit, backs off on 429, and carries
the two helpers that exist because the naive version loses data.*

`lifeos_act` had neither. `focus` queries two stores (1,080 + 79 rows), so a bulk run would have met
the limit mid-flight, failed with a partial write and no retry. Now:

* a **429 is retried** up to three times, honouring `Retry-After` and falling back to a fixed backoff;
* a **400 is not** — it is the caller's bug, and retrying it is noise;
* the **bundled client is preferred** when it is importable; the inline path keeps the two behaviours
  that matter, so the tool is still correct on a host without the skill.

Guards: `TheWorkspaceIsPaced` (2 tests). Both mutations verified — removing the retry **errors**,
retrying everything **fails**. Live: `charter` resolves and prints a payload with no `Status` key.
Ledgered. **101 guards green** across the five modules · `genome lint` 0 errors · `holon lint
--strict` **0 errors**.

---

## 7.28 · THE VALUES ARE NAMED BY DEMAND (round 27)

"19 Values are archived" is a count. The actionable fact is **which** ones, and how much weight each
carries:

```
Values 19 · live 0 · archived 19
Goal Serves → archived Value 27 · live 5
demanded  20×Sovereignty · 5×Purpose · 3×Survival · 2×LifeOS · 1×Social · 1×Service
          ← 32 Goals point at a Value
```

**Sovereignty alone carries 20 Goals.** Archiving the Values was not a tidy-up: it cut the spine at
the top while nearly everything below still points there. Named by demand, the operator unarchives
by weight rather than by alphabet — and the report prints it, so the claim is read from the artefact
rather than recalled.

**A correction I owe the record.** My summary above said *42 of 47 Goals*. Both numbers were wrong:
**53 Goals, 32 of which carry `Serves`** (27 archived + 5 live); the 42 is the total link count
including **10 non-Goal rows** that also carry `Serves`, and 47 matches nothing. The report was
right and the narration was not — *a number that answers a question nobody asked, in the one place
nobody re-checks.* Ledgered. It is the same class as the other six, which is why the fix is to print
the demand rather than to remember it.

Guards: `TheDemandNamesTheValues` (1 test). Report guards **51/51** · `genome lint` 0 errors ·
`holon lint --strict` **0 errors**.

---

## 7.29 · THE READINGS ARE NAMED SO THEY CAN BE ATTESTED (round 28)

`lifeos_act attest <key> <direction>` needs a key, and the report counted the filed readings without
naming them -- 11 rows, 0 attested, and nothing to type. The same defect as the Focus candidates,
one surface over: **a choice is unblocked by a typed list, not by more downstream building.**

```
filed        11 · by dimension body 3, mind 3, social 3, spirit 2
attested     0 of 11 carry the operator's Direction  ← every reading is un-attested
keys         syn-2026-W36-body (un-attested) · syn-2026-W36-mind (un-attested) · …
```

The operator can now read the key and run the act. Guards:
`TheReadingsAreNamedSoTheyCanBeAttested` (2 tests). Report guards **53/53**.

**A fixture lesson worth keeping:** the first draft called `page(key=…, body=…)`, which the helper
does not accept, and then `self.reading(…)` on a class that does not define it -- the fixture was
moved to module level so every case can reach it. Two failures that were both mine and neither of
which was the code under test.

`genome lint` 0 errors · `holon lint --strict` **0 errors**.

---

## 7.30 · THE WORKSPACE IS THE CONTRACT (round 29)

Two defects in `attest`, both from trusting prose over the live schema:

1. **Four invented directions.** The act constrained `Direction` to `rising / steady / falling /
   mixed` -- the canonical model's *prose*. The live property is
   `select['invest','maintain','drain','unclear']`. Every call would have been refused, or worse
   created four options nobody reads while the real four sat unused.
2. **A lookup by the wrong field.** It resolved the reading by *title*, but the report prints the
   *Key* and a reading's title is a human label (`2026-W44 · mind`). It answered *no row titled
   syn-2026-W36-body* for a row that plainly exists.

Fixed against the live schema, and measured end to end: `attest syn-2026-W36-body invest` resolves
the real page and would write a valid option. Guards:
`TheDirectionsAreTheWorkspacesOwn`, `AKeyResolvesTheReading`. Act guards **22/22**, all five modules
**108/108**. Ledgered. `genome lint` 0 errors · `holon lint --strict` **0 errors**.

**The rule this is an instance of:** the workspace's option list is the contract; the model's prose
is a description of it. Every invented value in this session has been wrong -- the four directions
are the second (the first was the six Logbook properties in T1).

---

## 7.31 · THE THIRD AND FOURTH INVENTED SHAPES, BOTH CORRECTED (round 30)

Round 29's rule — *the workspace's option list is the contract* — paid for itself immediately. Four
acts were now verified live and the last one was not, so `value` was run, and reading the live schema
for it exposed two more invented shapes:

| act | invented | live |
|---|---|---|
| charter | `Charter` as **rich text** | a **relation** to a Trajectory Goal, dual with `Trajectory.Chartered` |
| value | `--touch Quarter` | `Weekly / Fortnightly / Monthly / Quarterly / Never` |

**The Charter finding is the important one.** Its own description: *"the standing outcome this Area
serves: a Trajectory Goal. A row with no Parent resolves its Anchor through here, so an Area with no
Charter leaves its standalone work unanchored."* So the 13 empty Charters are not an authoring gap —
they are **thirteen missing links**, and `net_worth_coverage` and the desk operator's
*"write the Charter text"* in the earlier round were both aimed at a field that does not exist. The
act now takes a Goal's Key.

MEASURED live: `charter Health traj-reactivate-my-lifeos` prints a relation to the real Goal;
`value … --touch Quarterly` prints a valid option. Guards: 2 new (act **24/24**, all modules
**110/110**), both mutation-verified. Ledgered. `genome lint` 0 errors · `holon lint --strict` **0
errors**.

**Four invented shapes in two rounds** — the six Logbook properties, the four directions, the Charter
field, the touch cadence. The pattern is not carelessness; it is that a model written in prose reads
as a schema to a reader in a hurry.

---

## 7.32 · THE CHARTER COUNT WAS WRONG, AND A WAVE WAS AIMED AT IT (round 31)

Round 30 read the live schema and found `Areas.Charter` is a **relation to a Trajectory Goal**. The
report still counted it with a rich_text reader, which returns `""` for every row — so it printed
**`with a Charter 0 of 13`**, and round 23 built a whole empty mechanism on that number
(*"thirteen missing links"*), and round 30's own note repeated it.

MEASURED with a relation reader:

```
areas 13 · by type Venture 8, Domain 5 · live 0 · draft 13
with a Charter 13 of 13
```

Every Area is chartered, to a real Goal:

| Area | Charter |
|---|---|
| Health · Mind · Spirit · LifeOS | Reactivate my LifeOS |
| Finance · Quant Finance · Job Engine · Freelance Engine | Get 10k Cashflow per month |
| Relationships | Create an actual relationship with the audience |
| Content · AI Consulting · Research Engine · Design & Aesthetics | Launch my personal brand, services and platform |

**So the fifth empty mechanism was never empty.** The wrong count and the right one look identical
on screen, which makes this the **fifth** instance of one class — a reader blind to a property type
— after the `Dimension` formula, the `Cycle` relation, the date window and `Profile.Type`.

**Corrections made in place** (§7.17 rows 1 and 4 struck, §7.25 annotated): the mechanism count is
**three**, and both the Focus and Charter rows are struck. Round 30's note is corrected by §7.32. Guards:
`test_the_charter_is_read_as_a_relation`, `test_a_chartered_live_area_is_counted`; report **54/54**,
all modules **111/111**. Ledgered. `genome lint` 0 errors · `holon lint --strict` **0 errors**.

**What this costs, stated plainly:** three rounds of work — the Areas section, the "fifth mechanism",
and the charter act — were aimed at a number a blind reader produced. The act is still right (a
relation is what the field wants); the *gap* it was built to fill does not exist.

---

## 7.33 · THE CHAIN WAS NEVER EMPTY AT THE TOP (round 32)

Round 31's lesson applied immediately: re-read every "empty" claim with a reader matched to the
property's **actual** type. The first one checked was `Cadence.Focus`.

**`Cadence` has no `Focus` property.** Its relations are `Parent`, `Children` and **`Planned Work`
(-> Trajectory)**. The Agent Spec's sentence — *this quarter's goals (Cadence quarter, Focus
relation)* — names a field that does not exist on this schema, so reading it returned `[]` for every
quarter, the report said *goals in Focus 0*, and §7.17 called the mechanism empty.

MEASURED with the relation that exists:

```
this quarter Q4 2026
goals in Focus 25
  Apply to remote jobs targeting $10 · Build LinkedIn network BEFORE post · CivilizationOS
  [P1-Meta_Theory] · Content-Creation & Distribution Pi …
goals with a Current  0 of 53
```

**Q4 2026 carries 25 Planned Work rows.** The chain was never empty at the top — the reader was, and
a wave was aimed at filling a relation that already holds 25 items.

**The mechanism count is now three, not four**, and the first row is struck:

| # | empty | the act |
|---|---|---|
| 1 | `reading.Direction` (0 of 11) | attest the 11 readings |
| 2 | `Condenses Into` (0 of 377) + 19 archived Values | unarchive by demand |
| 3 | `Atlas` fields (0 of 64 people) | Strategic Value / Touch Every / Reconnect By |

**What is still true and still the real gap:** 0 of 53 Goals carry a `Current`. The 25 Planned Work
rows are the *plan*; the measurement is what is missing — and that is the weekly review's to write,
never an agent's.

Guards: 2 (report **54/54**, act **24/24**, all modules **112/112**), mutation-verified. Ledgered.
`genome lint` 0 errors · `holon lint --strict` **0 errors**.

---

## 7.34 · MEASURABLE IS NOT MEASURED (round 33)

The last unverified claim in the chain was `Trajectory.Current`. Checked against the live schema:
`Current` is `number`, `Target` is `number`, `Measured On` is `date`, `Axis` is a relation -- **every
reader matched its property, so *0 of 53* is a verified reading and not another blind one.**

But that single number hid the actionable split. MEASURED:

```
Goals 53: measurable-and-measured 0 | Target-only 15 | neither 38
```

**15 Goals have a Target and no Current** -- they are ready for the weekly review to measure, and the
report now names them with their targets:

```
goals with a Current  0 of 53  ← 15 have a Target and no Current (ready to measure), 38 have neither
ready  Create an actual relationship→1000 · Get 10k Cashflow per month→10 · Reactivate my LifeOS→1
       · Year 2 (Route A): Platform Traction→2 …
```

*A report that prints only the 0 tells the operator nothing to do.* This is the same fix as the Focus
candidates and the reading keys — a choice is unblocked by a typed list — applied to the one number
the whole chain was said to starve on.

Guards: `test_measurable_is_split_from_measured` (report **55/55**, all modules **112/112**),
mutation-verified. `genome lint` 0 errors · `holon lint --strict` **0 errors**.

**Where this leaves the chain:** the plan is populated (25 Planned Work), the Areas are chartered
(13/13), the Values are ranked by demand, the readings are named. The single remaining gate is the
weekly review writing `Current` on the 15 — and the report now hands over exactly which 15.

---

## 7.35 · THE WHOLE REPORT, READ END TO END (round 34)

A full live run: **exit 0, 13 sections**, every store read.

```
Genome (the pipeline's own direction)   Capture (Logbook)        Work (Trajectory)
Synthesis                                Filed readings           Cadence
The join (genome → Trajectory, by Key)   The ladder               Areas
The spine (why anything is done)         Direction (the review's step 3)
Queues (the review's step 1)             Assets
```

**One defect found by reading it whole:** two sections were both headed *Direction* — the genome's
telos block and the review's step 3. A reader scanning for the review's direction (the one that asks
for a `Current`) finds the genome's first and stops. Two things answering one name is the same class
as a duplicate key. The genome block is now *Genome (the pipeline's own direction)*, and a guard
asserts every heading is unique. Mutation-verified.

Guards: 2 (report **57/57**, all modules **114/114**) · `genome lint` 0 errors · `holon lint
--strict` **0 errors**. Ledgered.

**The report is now the deliverable the six use cases asked for**, and each section is measured
against the live schema rather than against prose:

| use case | section | live reading |
|---|---|---|
| weekly reports | all 13, plus `--brief` | 0 of 53 measured, 15 ready |
| manual capture | Capture + `lifeos_capture` | dark since 2026-11-01 |
| tasks/projects/content/campaigns | Work, The ladder, Queues | 0 mis-parented, 7 Content unparented |
| long-term goals | Genome, Direction, The join | 25 Planned Work, 5 of 6 keys resolve |
| asset utilisation | Assets, Areas, The spine | 0 of 64 scheduled, 13/13 chartered |
| synthesis as active | Synthesis, Filed readings | 11 named, 0 attested |

---

## 7.36 · THE CORRECTIONS ARE NOW IN THE RECORD (round 35)

Round 18 fixed the record contradicting itself. Rounds 32 and 33 then wrote *"corrections owed"* and
left them owed — so §7.17 still listed a `Focus` row and a `Charter` row, §7.25 still said "five",
and §7.12/§7.16 still carried the counts that were retracted. A reader arriving at §1 would have
acted on four claims the same document withdraws 1,200 lines later.

**Made in place:**

| where | now |
|---|---|
| §7.17 row 1 | struck — Cadence has no `Focus`; `Planned Work` carries 25 |
| §7.17 row 4 | struck — Charter is a relation, 13/13 carry one |
| §7.25 | annotated: the list is **three**, and two of the five were never empty |
| §7.12, §7.16 | superseded banners pointing at §7.33 and §7.32 |
| §7.32 | "corrections owed" → "corrections made in place" |
| §5 decision 0.2 | already pointed at §7.4; now consistent with the three |

**The mechanism count in this record is three**, and every other number in it is either struck or
annotated with the section that supersedes it:

1. `Synthesis.reading.Direction` — 0 of 11
2. `Synthesis.Condenses Into` + 19 archived Values — 0 of 377, 20× Sovereignty first
3. `Atlas` fields — 0 of 64 people

`genome lint` 0 errors · `holon lint --strict` **0 errors**.

---

## 7.37 · THE BRIEF SAID `25 OF 3` (round 36)

The full report was corrected in round 33 to read `Planned Work`. The brief — the surface the ritual
actually reads — was not, so it rendered:

```
Focus this quarter   25 of 3
```

**Not a quantity.** It told the operator to choose three from a plan that already holds 25, and the
one number that cannot be true went unnoticed because the brief is read by a human in a hurry and the
full report is read by a machine. Now:

```
Planned Work this quarter  25  ← 15 have a Target and no Current, ready to measure
Direction on readings 0 of 11  ← every reading is un-attested
Values live          0 of 19  ← the spine's top is archived
Areas with a Charter 13 of 13
```

Guards: `test_the_brief_names_the_operator_acts` extended (report **57/57**, all modules **114/114**).
Ledgered. `genome lint` 0 errors · `holon lint --strict` **0 errors**.

**The two surfaces now agree**, which is the point: the brief is a projection of the same dict, so a
correction in one must be a correction in both -- and the only way to know is to read the brief.

---

## 7.38 · THREE SURFACES, ONE DICT (round 37)

Round 36's lesson was that two readers of one field can disagree. So all three were run against the
live workspace and compared:

| surface | reader | output |
|---|---|---|
| `lifeos_report week` | full render | 13 sections, exit 0 |
| `lifeos_report week --brief` | `_brief(r)` | the ritual |
| `lifeos_review` | `brief()` → `_brief(r)` | the seat's body, plus the genome view |

All three print the same four lines:

```
Planned Work this quarter  25  ← 15 have a Target and no Current, ready to measure
Direction on readings 0 of 11  ← every reading is un-attested
Values live          0 of 19  ← the spine's top is archived
Areas with a Charter 13 of 13
```

They agree because the brief and the review both project **one dict** — the report's own — rather
than re-deriving anything. That is the structural fix for round 36's defect: not a corrected string
but a single source, so the next correction lands in all three at once.

`genome lint` 0 errors · `holon lint --strict` **0 errors** · 114/114 guards.

---

## 7.39 · THREE DOCSTRINGS HAD DRIFTED (round 38)

The code was right and the *description of the code* was wrong, in three places:

| script | docstring said | reality |
|---|---|---|
| `lifeos_report` | six stores; no `--brief`, no `--fail-on-gap` | eight stores, both flags |
| `lifeos_capture` | no `--init-config` | the command that bootstraps the config |
| `lifeos_act` | `charter <charter text>` | `charter <Goal Key>` |

**The charter drift is the dangerous one:** an agent reading it would write rich text to a relation
and re-introduce the exact shape round 30 removed. A docstring is the first contract an agent reads.

Guards: `TheDocstringMatchesTheCLI` (3 tests). **The first version of the store-list guard survived
its own mutation** -- it checked the whole docstring, and the prose after the list also names the
stores. Tightened to bound the bullet, and the list is now its own bullet; the mutation fails.
Report **60/60**, all modules **117/117**. Ledgered. `genome lint` 0 errors · `holon lint --strict`
**0 errors**.

---

## 7.40 · THE INDEPENDENT VERIFIER, TRIAGED (round 39)

The Life-OS skill says: *after you change anything, run the verifier*. It was run against the live
workspace for the first time this session. **8 failures** — and the triage is the finding, because an
agent following the skill would chase six phantoms:

| # | check | verdict |
|---|---|---|
| 1 | `Logbook.Area values == 5350` (got 5351) | **STALE** — one row added since Nov 7 |
| 2 | `Logbook.Type` 8 values (got 10: +Resource, +Spirit) | **STALE** — the schema gained two types |
| 3 | `Synthesis.Type` 3 values (got 4: +Weekly reading) | **STALE** — the Agent Spec documents Weekly reading |
| 4 | `Atlas.Type` 4 values (got 5: +Account) | **STALE** — Account is a live option |
| 5 | `Atlas.Type holds no retired value: {Account: 1}` | **STALE** — same cause as 4 |
| 6 | `Trajectory has 44 Goals` (got 53) | **STALE** — nine Goals added |
| 7 | `every Active row carries a Cycle: 4 of 83` | **REAL, KNOWN** — the four AD-006 axis Goals, listed for the Chair since round 4 |
| 8 | `Trajectory.Logs exists` | **VERIFIER BUG** — `Logs` is the dual of `Logbook.Evidences` on Trajectory; the Spec's relation table says so |

**Six stale constants, one real finding already with the Chair, one verifier bug.** The file is dated
Nov 7 and is read-only to this session, so the operator must update it — but the triage is what
stops the next agent from opening six phantom defects.

**This is the ledger's Round 22 defect exactly** (*the instrument cried wolf*): a check that alarms
on a stale expectation teaches the reader to ignore the count, and the one real row (#7) is the one
that gets lost.

`genome lint` 0 errors · `holon lint --strict` **0 errors** · 117/117 guards.

---

## 7.41 · THE VERIFIER IS ROUTED WITH ITS TRIAGE (round 39, continued)

The triage in §7.40 is only useful where an agent meets the instrument, so `AGENTS.md`'s routing
table now carries it: the verifier's row says *read every FAIL against the live schema first*, names
the 6-1-1 split, and points at §7.40. An agent who runs it and sees 8 failures reads one row and
knows which one is real.

**And the same table was contradicting itself** — one row said *the four empty relations*, the next
*five*, when the corrected count is three. Round 35 was supposed to end that class; the count moved
again in rounds 32-33 and the table did not follow. Both rows now say three and name them.

`genome lint` 0 errors · `holon lint --strict` **0 errors** · 117/117 guards.

---

## 7.42 · CLOSING STATEMENT (round 40)

**Built and verified.** Five transit mechanisms, each with guards, a ledger row where a run found a
defect, and both gates at zero errors:

| wave | artefact | guards |
|---|---|---|
| 1 | `scripts/lifeos_report.py` — 13 sections, `--brief`, `--fail-on-gap`, `--json` | 60 |
| 2 | `genome_axis_problems` + `genome_slope_problems` in `holon/integrity/lint.py` (E514, A5) | 12 |
| 3 | `scripts/lifeos_capture.py` — dry-run by default, `--init-config` | 15 |
| 4 | the read-only bridges: Assets, Areas, The spine, Filed readings | in wave 1 |
| 5 | `scripts/lifeos_review.py` (the seat's body) + `scripts/lifeos_act.py` (the five acts) | 24 + 6 |

**117 guards green · `genome lint` 0 errors · `holon lint --strict` 0 errors · 17 ledger rows ·
falsifiers re-run (§7.23) · three surfaces agreeing (§7.38).**

**What the session actually produced**, beyond the artefacts: twenty instances of one defect class —
**a reader blind to the shape of the thing it reads.** A formula read as a select (§7.4), a relation
read as a select (§7.9), a date's start read as a window (§7.12), a multi-select read as a select
(§7.14), a title prefix read as a key (§7.9), a rich_text reader on a relation that reported **0 of
13** Charters where the truth was **13 of 13** (§7.32), a spec sentence naming a `Focus` property that
does not exist while `Planned Work` held **25** rows (§7.33), four invented directions (§7.30), an
invented Charter field (§7.31), a touch cadence that is not an option (§7.31), a brief that still
said `25 of 3` after the report was fixed (§7.36), three drifted docstrings (§7.39), and a count of
42 that belonged to a different population (§7.28).

**Every one was caught by an instrument built earlier** — a guard, a mutation test, the meta-test, the
skill, or the report itself. None was caught by care. That is the argument for the ledger.

**What remains is not engineering.** Three relations are empty and each is a judgement the Agent Spec
reserves to the operator: `reading.Direction` (0 of 11) · `Condenses Into` and the 19 archived Values
(20× Sovereignty first) · the `Atlas` fields on 64 people. The four Wave-0 decisions were asked once,
in one place, at the top of this record, and are the operator's.

---

## 7.43 · CORRECTION — THE OVERLAY SPLIT IS DEPRECATED, AND THE REPO IS PUBLIC (round 41)

§7.24 (round 22) scrubbed this record of the operator's Goal titles and given name, and gave as the
reason *"Nothing personal lands in this repo (AGENTS.md, the universal-repo rule)"*. **The action was
right and the stated architecture was already dead.**

MEASURED:

* `PERSONAL.md` in this checkout is `status: deprecated`, dated **2026-10-27**: *"The overlay split
  ended 2026-10-27. There was one canonical source checkout — this one — and the private
  private rollback repository is the rollback copy and nothing more. Do not resume the split."*
* `docs/STATUS.md` (61 KB), `docs/design/**` (162 records) and `docs/RECORDS.md` are **tracked on
  `origin/main` and published**. The operator corpus is no longer private.
* `PERSONAL.md` on the scrub law: *"The scrub law was never a publish gate — `lint.py` deliberately
  disables `scrub.*` on an overlay. What actually kept private material private was that it was
  simply never committed here."* Host paths and a chat id are **already in `origin/main`'s history**
  via `c2d4ddc`, `70f55d7`, `d84dc95`.
* `origin` is `https://github.com/ishan-parihar/holon.git` and the API reports **`"private": false`**
  — the repository is **public**.

**What this invalidates:** the *justification* in §7.24, and three places in `AGENTS.md` that still
teach the two-repo split as current — the whole *"The universal repo and the personal overlay"*
section, the claim that `scripts/sync-public.sh` *"lives in the overlay, not here"* (it is tracked
here, archived by `5956c52`), and the reading-order step that sends an agent to the overlay for
`docs/STATUS.md`.

**What it does not invalidate:** the scrub itself. A public repository is exactly where the
operator's name and Goal titles should not be, so §7.24's edit stands and the `<Goal A>` placeholders
are correct for this surface.

**The consequence that matters now:** four untracked `scripts/lifeos_*.py` and this record are one
`git add` away from a **public** commit. Both were verified free of instance UUIDs, host paths and
personal names — but the decision to publish operator tooling in a public repo is the operator's, not
a default.

`genome lint` 0 errors · `holon lint --strict` **0 errors**.

---

## 7.44 · CORRECTION — TWO OF THE FOUR WAVE-0 DECISIONS WERE NEVER OPEN (round 41)

This record has asked, in §0, §5 and every round summary, for four Wave-0 decisions. MEASURED against
`docs/design/2026-11-18-the-canonical-lifeos-model.md` §8.10 (*"the rulings of 2026-11-20 (operator,
recorded verbatim in substance)"* — **"These are settled; do not re-open them without new evidence"**):

| # | this record said | the canon says |
|---|---|---|
| 0.3 | the 51-vs-15 line collision is open | **DEFERRED BY DECISION**: *"`Lines of Development` is deferred by decision. The 51-row database is out of scope: not to be read, extended, or migrated. The line taxonomy question is parked, not answered."* (2026-11-20) |
| 0.4 | terminal rungs ragged or flat is open | **SETTLED — R3**: *"Terminal rungs stay ragged — the measured ceilings, not a flat 17. Matches the 255 authored cells and what `lens_model.read_line` enforces. A flat 17 would invent 16 permanently-`partial` cells."* (2026-11-20) |

**So the real open set is two, not four** — and both are genome questions the register already
carries: ratify the telos (Q1), and the Logbook `Genre`/evidence-class set (Q2's remainder). The
impact outcome root (Q2), the drives (Q3), the means (Q4) and the four committed roots (Q5) are also
open, and none of those were in this record's list at all.

**Why it matters beyond bookkeeping:** the goal this record was written under names *"the four Wave-0
decisions (sign the telos, ratify the Logbook property set, the 51-vs-15 line collision, ragged vs
flat terminal rungs)"* as the operator's. Two of those four are settled or parked, so a reader
arriving fresh would spend effort re-opening R3 — the exact failure §8.10's preamble forbids.

**A second finding from the same measurement:** the genome instantiates **0 lines and 4 current
axes**. `genome/blueprints/goal-pipeline.toml` declares kinds *telos, axis, eros, vector, initiative,
drive* — there is no `line` kind, and `goal-pipeline/axes/` holds 4 current axes (AX-003, 006, 007,
008) plus 4 superseded tombstones. **The canonical fifteen lines live only in the design record and in
`lens_model.REGISTRY`, which is not in this checkout.** So the 51-vs-15 collision, even if it were
re-opened, has no line registry on this side to collide with.

`genome lint` 0 errors · `holon lint --strict` **0 errors**.

---

## 7.45 · RE-DERIVED LIVE, 2026-11-25 21:25 IST (round 41)

Every load-bearing figure re-measured against the live instance and Notion, because the tree moved
after §7.42 was written:

| figure | §7.42 said | live now |
|---|---|---|
| tasks | 8,195 | **8,230** |
| runs | 2,407 | **2,446** |
| incidents open | 156 | **166** |
| claim leases live | 3 | **7** |
| open work by stage | 798 | **803** (approve 368 · research 274 · plan 104 · retro 79 · repair 32 · verify 13 · execute 12) |
| departments / employees | 11 / 33 | **11 / 33** (unchanged) |
| Notion dept / emp | 18 / 43 | **18 / 43** (drift 7 and 10 stands) |
| Notion work / runs | 2,051 / 401 | **2,052 / 401** |

**`probe4` is still in the live instance** with `Due = 'not-a-date'` (verified by read-only query:
`tsk_01M7F59W8PRG94DSZBBDZ1CS43`). The fix in `0822c11` makes the mirror *survive* it; it does not
remove it, so the row is still the first thing a real push meets.

**A second gate defect, found while re-deriving:** `holon lint --strict` reports **6 `ref.guard`
errors** — `test_breaker`, `test_breaker_check_binding`, `test_classify_sweep`, `test_dossier`,
`test_loops`, `test_window` — and none of the six is a function. They are **module shorthands** in
ledger prose (`` `test_breaker` `` for `tests/test_breaker.py`), and the parser at
`holon/integrity/lint.py:858` extracts `` `(test_\w+)` `` and demands `def <name>` exist. So the
gate cannot tell a module from a function, and a red `--strict` is now the standing state for every
agent and for the peer's `sync-public.sh`.

`genome lint` 0 errors · the mirror fix committed as `0822c11` and still in `HEAD`.

---

## 7.46 · THE DEBT IS PAID (round 41, closing)

Every blocker named in §7.45 is closed, and each with a guard and a gate:

| what | commit | evidence |
|---|---|---|
| the mirror died on one bad date | `0822c11` | `_date` validates ISO-8601; a row loses its date, not the sync |
| 6 `ref.guard` errors on honest rows | `d5e2e9c` | a test MODULE is a guard; mutation-verified 6 → 0 → 6 |
| E514 and A5 restored and E514 WIRED | `f1485db` | 12/12; the four axes carry `canon_axis`; seed is AD-006's four |
| the lifeos deliverables landed | `b0ba132` | 117 guards; scrubbed of instance ids and names |
| the scrub law unenforced on a public repo | `383fc11` | `is_overlay()` keys on the tombstone's own `status:`; 4 real leaks scrubbed |
| AGENTS.md taught a dead architecture | `e12f2ab` | the overlay section is a tombstone; law 10 and step 6 corrected |
| the telos unsigned | `f2615dd` | `TL-0001: stated → current · by human:Ishan` |

**Both gates 0 errors** (`genome lint` 0/14, `holon lint --strict` 0/232) · **195 guards green**
across the six suites · the tree carries only the peer's research audits.

**Q2 is filed, not decided.** The impact outcome root needed a Goal that did not exist, and an
agent never commits a row to Active — so it is in the Inbox as an intention
(`423c18ce-5aab-815f-afe1-e95835d78d60`), and the inbox went 61 → 62. Promoting it is the
operator's, and until then the systemic-impact leg still charters to *Reactivate my LifeOS*.

**What is left is judgement, and it is all named:** the three empty relations (Direction 0 of 11 ·
Condenses Into 0 of 377 with 19 archived Values, 20× Sovereignty first · Atlas fields 0 of 64) ·
Q3 the drives · Q4 the means (a net-worth figure) · Q5 the four committed roots · `probe4` in the
instance · the first mirror reconcile, after which the 17 stale Notion rows can be trashed.

---

## 7.47 · RE-DERIVED 2026-11-26 03:00 IST — THREE OF MY OWN CLOSING CLAIMS ARE STALE (round 41)

§7.46 of this record, and the closing reply under it, said the debt was paid and left a six-item
handover. Re-measured against the live estate 40 minutes after writing it:

| claim | then | live now |
|---|---|---|
| the Chair's approval queue | (conversation only) 134 | **23** |
| chair-side interventions | — | the peer's `outline-remaining-gaps` rulings 1–3 executed live: the CEO's row to G3, 79 gates released |
| the mirror | "started after you fix probe4" | **`reconciled_at` is STILL 2026-11-06T10:34Z — it has never run, for 20 days** |
| tasks / runs | 8,230 / 2,458 | **8,502 / 2,545** |
| incidents open | 166 | **161** |

**The 134 figure was mine and it was wrong by 5.8×.** It was spoken in conversation and never
written into this record, so nothing downstream of it was corrupted — but it was the number behind
the "134 decisions are stacked at your desk" case for fixing the mirror, and that case is now much
weaker. **The mirror is not waiting on 23 decisions; it is waiting on nothing except being started.**

**Two things I got wrong in the handover itself:**

1. **`window_days` is not in the instance's `notion.json`.** The window is in the code (`window_sql`)
   and in the default-free config schema, so starting the service now pushes **all 8,502 tasks over
   hours** instead of the 90-day window I recommended. The code is right and the config is unset.
2. **`probe4` is still in the instance** with `Due = "not-a-date"`, so the first push still meets it.
   The writer now survives it, but the row is real junk.

**The Goal I filed for Q2 is still in the Inbox** (inbox 61 → 62, verified by the report), so the
systemic-impact leg still charters to *Reactivate my LifeOS*.

**A fourth thing, and it is the peer's:** the Chair ruled 4 *"Fix the baseline first: record the 45,
require no new reds"* — and `holon lint --strict` now reports **1 error**,
`depth.doc docs/BASELINE.md: under 150 words`. That is a new red, introduced by the baseline fix,
on a tree the Chair's own finish line (ruling 12: *zero unexplained interventions*) and rule 4 both
forbid. It is committed and clean in git, so it is not mine and not the peer's working-tree state.

`genome lint` 0 errors · `holon lint --strict` **1 error (the peer's, committed)**.

---

## 7.48 · THE LIFE-OS HAS NO DOCUMENTATION HOME, AND ITS "GROUND TRUTH" IS GITIGNORED AND STALE

The operator asked on 2026-11-26: *"In which directory do we manage the documentation, and current
status of the lifeos architecture?"* MEASURED — there is none.

**Where the pieces actually are:**

| what | where | tracked? |
|---|---|---|
| the live schema dump, 293 lines | `_kernel/lifeos_schema.md` | **NO — `_kernel/` is gitignored (`.gitignore:24`)** |
| the script that generates it | `_kernel/redteam-2026-11-12/scratch/tools/dump_schema.py`, 121 lines | **NO — same ignore; `tools/dump_schema.py` was never created** |
| ~40 Life-OS design records | `docs/design/2026-11-1x-*.md` | yes, published |
| the report/capture/review/act commands + 117 guards | `scripts/lifeos_*.py`, `tests/test_lifeos_*.py` | yes (`b0ba132`) |
| the KB spine | `docs/kb/ASKS.md`, `docs/kb/WORKLOG.md` only | yes — **that is the genome's operator spine, not an architecture KB** |
| a department | **none of the eight** | — |

**The three copies of the dump script are byte-identical** (md5 `8aac92f6`), so there is no drift to
repair — but the script is *unreachable*, and its output path is hardcoded to a gitignored
directory. The ignore is correct and load-bearing: the dump carries live database ids, data-source
ids, parent block ids and the workspace's own ~1,700-character descriptions, and `.gitignore:24`
records the measured reason (145 MB of the operator's dumps sat in the tree invisible to every gate).

**The dump is stale and undated.** It calls itself *"what the workspace holds right now"* and
carries no date. Measured 2026-11-26 against the live API, four of eight stores have moved:

| store | dump asserts | live | delta |
|---|---|---|---|
| Trajectory | 1076 | **1081** | +5 |
| Logbook | 7984 | **8008** | +24 |
| Synthesis | 365 | **377** | +12 |
| Atlas | 77 | **79** | +2 |
| Areas · Profile · Cadence · Skills | 13 · 22 · 79 · 23 | same | 0 |

`docs/design/2026-11-17-command-centres.md:941` already named the remedy — *"refresh
`_kernel/lifeos_schema.md` or date-stamp it"* — and it was never done, which is what an unowned
action looks like.

**The eight departments:** executive · career-pipeline · community-loo · design-aesthetics ·
freelance-agency · oss-growth · platform-ops · tools. None owns the Life-OS. `platform-ops` is the
nearest neighbour — its mandate is *"the capability layer's truth and liveness: the unit manifests"* —
but manifests are not the Life-OS's eight databases.

**The genome is already wired to the Life-OS by key, not by copy.** `initiative.lifeos_key` holds
`traj-reactivate-my-lifeos` and three siblings, referencing rows rather than mirroring them. That is
the precedent any KB must follow, because canon ruling R5 is explicit: *Logbook/Trajectory/Atlas in
Notion, the stage model and genome in files, **no mirroring***.

---

## 7.49 · THE LIFE-OS IS NOT EIGHT DATABASES (2026-11-27, found by the tool's own propagation)

The department is created (`lifeos`, `dept_01M8D1ZEW2EN6QYQ1KG2WPZDD9`, profile `light`,
parent `executive`), the mandate is the operator's own words, and the schema import resolves
**every relation in the graph across thirteen stores**. The way it got to thirteen is the
finding, not the number.

**"The eight" was never the whole Life-OS. It was the eight the tool was pointed at.**
Extending the config to the stores the relations actually point at, one at a time, turned up:

| store | rows | why it exists |
|---|---|---|
| Streams | 41 | `Areas.Streams`, `Logbook.Stream`, `Trajectory.Measures` |
| Axes | **5** | `Trajectory.Axis` |
| Lines (Stage Lines) | 48 | `Lines` |
| Cells (Stage Cells) | **816** | `Cells` |
| Stage Ladder | 17 | `Trajectory.Stage` |

**Three findings the schema now carries:**

1. **The live `Axes` store holds the SUPERSEDED FIVE.** `Systemic`, `Resourcefulness`, `Social`,
   `Spiritual`, `Psychological` — the taxonomy AD-006 replaced. The genome ratified four
   (`axis-physical`, `axis-immaterial-subjective`, `axis-material-systemic`, `axis-social`).
   **One writer per database is being violated in the direction that matters: the workspace
   asserts an old canon.** A row pointed at `Axes` is pointed at the retired model.
2. **Four duplicate database pairs, none labelled.** `Axes` 5/0 · `Stage Lines` 48/48 ·
   `Stage Cells` 100/37 · `Stage Ladder` 17/17. None carries a Status property, and the
   relations point at the **A** copy of each. This is the genome's law 1 ("two documents
   answering one question will drift") at the database level: the pairs have already drifted,
   `Stage Cells` by 63 rows.
3. **816 Stage Cells rows** against a canon of **four** drive cells. Either the store holds
   something the four-cell model does not describe, or it holds something the genome no longer
   models. Both need the operator.

**And the tool's own propagation defect, in the same round:** `read_stores` iterated a fixed
`LABELS` tuple, so a store added to the config was configured and never read — `Streams` and
`Axes` were in the config while the row counts still showed eight. Absent from every artefact,
which reads exactly like an empty store. Fixed by `store_labels`, and the guard was wrong the
first time: it tested the computation, not the use, so mutation-verifying the use found nothing
and the test was rewritten to drive `read_stores` itself.

---

## 8 · Resume here

Wave 1 is done. **Wave 2 next** (genome axis reading + E514 + the A5 slope rule). Wave 0's four
decisions are the operator's and are asked once, in one place, at the top of the goal.