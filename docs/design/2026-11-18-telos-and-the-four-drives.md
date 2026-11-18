---
status: proposed
date: 2026-11-18
description: "Where the four drive cells live relative to the telos: a `drive` kind as a coordinate on work rather than a level in the chain, the eight-axis drift stated correctly (four live axes already match A1–A4; A5 has no row and must not get one), and the migration that makes the drift lint-visible."
tags: [goal-pipeline, drives, telos, axes, genome, life-os]
supersedes: []
---

# The telos and the four drives

**The operator's question, verbatim:**

> *"The telos would be integrated with the goal-pipeline. Telos covers eros, what would cover the remaining three drives?"*

Answer in one line: **the telos does not cover eros — it *names* eros and agape as two of its three
processes, and the fourth cell is already encoded in the axis set.** The pipeline is missing exactly
one distinction (direction), and it needs it in two places: on the axis that is the site of the
movement, and on the initiative that enacts it. The other three drives need **no new entity each** —
they need the one field the genome has never had.

This record proposes; it changes nothing. Every command below was run in a scratch genome or is
marked read-only against the live one.

---

## 0 · What is actually there, measured

Read-only, 2026-11-18, at `main 5f21efc`.

| kind | rows | live state |
|---|---|---|
| `telos` | 1 | **TL-0001 at `stated`, not `current`** — Q1 has been open 11 days |
| `axis` | **8** | AX-003/006/007/008 `current` · AX-001/002/004/005 `superseded` |
| `eros` | 4 | ER-001 Wealth · ER-002 Power · ER-003 Impact · ER-004 Understanding — **all `raw`** |
| `vector` | 4 | all `named`, all `standing=unknown`, **no `current`, no `target`** |
| `initiative` | 6 | IN-001..004 `chartered` · IN-005 `proposed` · IN-006 `retired` |

Four facts that decide the design, each measured rather than assumed:

1. **The telos already names both directions.** `goal-pipeline/telos/TL-0001-systemic-impact.md:6`
   names three processes *in order*: `HEALING (agape)`, `EVOLUTION (eros)`, `SOPHISTICATION`. So
   agape is **in the telos statement** and has **no entity anywhere in the genome**. Eros has an
   entity — but the `eros` kind holds *objects*, not the drive (see §1).
2. **The four `eros` rows are isolated.** `genome graph neighbors ER-001` → `(isolated)`. Nothing
   in the pipeline reads them. `eros-unspent` lists them, and that is the whole of their use.
3. **The genome's only "is it working" surface is dark.** `vectors-off-target` is empty because all
   four vectors are `standing=unknown` with no `current` and no `target`; `stage-goals` is empty
   because no initiative carries `next_rung`; **no axis carries `capacity`, `rate_metric` or
   `rate_target`** (`grep` across all eight axis files: none set). `telos-current` is empty too,
   because TL-0001 sits at `stated`.
4. **Four of the five live initiatives compound a superseded axis.** IN-001→AX-004, IN-003→AX-001,
   IN-004→AX-003+AX-004, IN-005→AX-005. `initiative.compounds` carries no `taint`, so `genome lint`
   reports **0 errors**. The drift is real and the schema is silent about it.

---

## 1 · The structural question

### 1.1 The four cells are two pairs, not four things

The canonical model (§2, ratified R5) is explicit that the drives are **two orthogonal pairs**:

| pair | question | poles |
|---|---|---|
| eros / agape | **which direction?** | transcend · integrate |
| agency / communion | **what scope?** | wholeness · partness |

Read as a list, four labels. Read as two axes, **four cells**. The drive layer record says exactly
this, and warns that a list "is four labels" — which is why the shape of the answer matters more than
its name.

### 1.2 The genome already encodes one of the two pairs

This is the finding that reduces the problem.

| canonical | genome |
|---|---|
| **agency** — wholeness, become a whole | **individual** quadrant → **A1** (AX-006), **A2** (AX-007) |
| **communion** — partness, become part of a larger whole | **collective** quadrant → **A3** (AX-003), **A4** (AX-008) |

The scope pair is **the individual/collective split that already defines the axis set**. It is not a
new dimension to add; it is a property the four current axes already have and do not declare.

So the genome is missing **one** distinction — `eros` vs `agape` — and it needs it at the two places
where a *choice* is made: which drive an axis is the site of, and which drive an initiative enacts.
Everything else follows.

### 1.3 The options, weighed

| | shape | verdict |
|---|---|---|
| **(a)** | new `drive` kind, four rows, below the telos as its motivational field | **viable, with one correction** — see §1.4 |
| **(b)** | the drives are the telos's **polarities**, a `pole` kind | **refused.** A pole names half a pair; you would need two edges to name a cell, and the cell is what the canonical model calls the diagnostic unit. Same cost as (a), less said. |
| **(c)** | properties of the telos — one row, four fields | **refused.** The drives are not properties of *one* telos: a superseded telos would have to re-declare them, and nothing can link to a field. It also puts the motivation on the *end* rather than on the work, which is backwards — the telos is the end, not the reason. |
| **(d)** | widen `eros` to carry the four cells; ER-001..004 become objects of one | **refused, and it is the most damaging option.** It destroys the only clean means/object distinction in the pipeline. `eros-unspent` (wake=true) and operator question Q3 both become ambiguous — acknowledge *which* kind of drive? And the two readings disagree about spending: an object can be `spent` (its whole lifecycle), a cell never is. Overloading makes both readings lies. |

### 1.4 The choice: (a), corrected — a `drive` kind as a **coordinate on work**, not a level in the chain

**Pick (a), with the correction that the drives do not sit *below* the telos as a motivational field.
They sit *across* the chain.** The canonical model is explicit that *"the diagnostic unit is the
cell, not the axis"* — `(quadrant × drive × line)` at a stage. A drive is therefore **a coordinate
every node carries**, not a level the chain passes through.

Concretely, three relations and nothing else:

| relation | from → to | what it says |
|---|---|---|
| `motivates` | `drive` → `telos \| axis` | this cell is what the telos or the axis is *for* |
| `motivated-by` | `axis` → `drive` | (inverse) the site where the drive is enacted |
| `drives` | `initiative` → `drive` (max 2) | this work enacts this cell |

**Four rows, not two.** The cell is the unit the canonical model names, so the cell must be
referenceable — a two-row pole kind would leave the cell unnameable and force a cross-join to express
"agape-agency". Four rows make the cell an id.

**The orthogonality is checkable, which is the point.** Because each row carries
`direction ∈ {eros, agape}` and `scope ∈ {agency, communion}`, the four rows are a **closed set**:
one row per pair, no duplicates. That is a lint check (§5.4), and it is what stops the four
degenerating into "a list of four labels" — the exact failure the drive layer record warns about and
falsifier F4 would confirm.

**The tradeoff, stated plainly.** Four rows with a composite of two fields is a small denormalisation:
the pair is stored twice (once as two fields, once implicitly as the row's identity). The genome has
no uniqueness constraint, so nothing *stops* a fifth row `eros-agency (2)` from being created; the
lint check is what names it. Accept that, or store two rows per pair and lose the cell id. I take the
cell id, because a cell that cannot be linked to cannot be *enacted*, and enactment is the whole
question.

**What breaks under (a).** Four things, in order of severity:

1. **Five initiatives cannot be `committed` until each names a drive.** `drives` with
   `required_in = ["committed"]` refuses the move — verified:
   `genome: IN-001 → committed is refused: IN-001.enacts needs at least 1 target(s) in state 'committed'`.
   That is five operator-visible writes (IN-001..IN-005), each an attribution the operator should
   make rather than an agent. **This is the load-bearing cost.** If the operator will not make five
   attributions, drop `required_in` and say so — but then the drive layer is decoration, which is
   exactly what falsifier F3 would prove.
2. **`eros-unspent` becomes ambiguous.** Two kinds now answer "what is driving it". The name and the
   rows stay (the blueprint's `routes` and `AGENTS.md`'s routing table both cite
   `genome view eros-unspent`, and renaming breaks both); the route text gains one clause saying it
   lists **objects**, and a new `drives` view lists **cells**.
3. **The blueprint version goes 1 → 2** and the applied copy in `genome/kinds/010-goal-pipeline.toml`
   is re-synced. Verified: `genome blueprint check` **PASSes at v2** — 6 kinds, 15 relations, 24
   states, 1 taint probe, 10 views, 104 CLI calls, wake 1580 bytes.
4. **A stateless kind prints `[]` for state.** `DV-003  drive  []  agape-agency`. Cosmetic, and
   inherited from the existing precedent — `venture-pipeline`'s `contact` kind is declared "No
   state." for the same reason. I keep it stateless anyway: a hand-set `dormant` state would be a
   guess that can drift from the graph, and the genome's own law is that a number without an
   artefact behind it is a guess. Whether a cell has an outlet is a **graph fact**
   (`genome show DV-00n`), not a stored one.

---

## 2 · The mapping — who serves whom

### 2.1 The chain, before and after

**Before** (the blueprint's spine, and the discipline it enforces — `telos ← axis ← initiative`,
never a direct hop):

```
TL-0001 ──served-by──────────────► AX-001..AX-008        (8 rows, 4 live)
   ▲                                   ▲
   │ operated-through                  │ compounds (min 1)
   │                                   │
   └── VC-001..VC-004 ◄──moves──────── IN-001..IN-006
   ▲                                    
   └── proposed-by ──── ER-001..ER-004  (isolated: no reader)
```

**After** (add the drives; nothing is removed):

```
                     ┌──────────── TL-0001 ────────────┐
              motivated-by │        operated-through    │ proposed-by
                     │       │            │             │
              DV-001..004  VC-001..004   │        ER-001..004
                     ▲                      │
              drives │ (max 2, req.        │
              at committed)                │
                     │                      │
              IN-001..006 ──compounds──────┘
                                │
                     motivated-by ▼
                     DV-001..004   ◄── AX-001..AX-008
```

Read it as four sentences:

- **The telos is served by axes; it always was.** The telos stays the end. It gains no new relation of
  its own — the drives attach to it through `drive.motivates`, so the telos does not have to declare
  them one by one.
- **An axis is the *site* of a drive.** `AX-006 Physical` is where `agape-agency` happens (restore the
  body) and also where `eros-agency` happens (push past limits). The axis does not choose; it hosts.
- **An initiative enacts a drive.** This is the new, load-bearing edge. It is what makes the drive
  layer answerable against work rather than against prose.
- **An `eros` row is still an object.** Wealth, Power, Impact, Understanding are *what* eros is spent
  on; `channels-into → vector` already says where. Nothing in this design touches the `eros` kind.

### 2.2 The sixteen cells fall out; none is stored

| quadrant | axis | eros-agency | eros-communion | agape-agency | agape-communion |
|---|---|---|---|---|---|
| int-ind | **A2** AX-007 | DV-001 | DV-002 | DV-003 | DV-004 |
| ext-ind | **A1** AX-006 | DV-001 | DV-002 | DV-003 | DV-004 |
| int-col | **A3** AX-003 | DV-001 | DV-002 | DV-003 | DV-004 |
| ext-col | **A4** AX-008 | DV-001 | DV-002 | DV-003 | DV-004 |

The **cell** is the pair (an initiative's `drives` target) × (the quadrant of the axis it
`compounds`). Sixteen cells, four rows, eight axis rows. **This is the reduction the question was
asking for**: "what covers the remaining three drives" is answered by one kind with four rows, not by
three new kinds.

### 2.3 The commands

Declared in §5. Once the kind exists (all four rows, one batch, all-or-nothing):

```sh
# the four cells — one batch, so a bad line writes nothing
genome new --batch - <<'JSON'
{"kind":"drive","title":"eros-agency","set":{"direction":"eros","scope":"agency","gloss":"becoming a whole, beyond the current self"}}
{"kind":"drive","title":"eros-communion","set":{"direction":"eros","scope":"communion","gloss":"transcending the group I am part of"}}
{"kind":"drive","title":"agape-agency","set":{"direction":"agape","scope":"agency","gloss":"healing the self into a working whole"}}
{"kind":"drive","title":"agape-communion","set":{"direction":"agape","scope":"communion","gloss":"healing the group I belong to"}}
JSON
```

Then, per axis and per initiative:

```sh
genome link AX-006 motivated-by DV-001,DV-003   # Physical hosts both directions
genome link AX-007 motivated-by DV-003,DV-004   # Immaterial/subjective hosts agape
genome link IN-003 drives DV-003                # "Reactivate my LifeOS" enacts agape-agency
genome link IN-002 drives DV-001                # "Launch my brand" enacts eros-agency
```

`required_in` is a **move gate, not a creation gate** — verified: an initiative can be drafted and
chartered with no drive; `committed` refuses without one. That puts the requirement exactly where the
operator's authority already sits, and it leaves the five existing chartered rows untouched until the
operator chooses to commit them.

---

## 3 · What agape, agency and communion would *do*

### 3.1 The concrete case

> The operator's substrate is failing — sleep has been 5 h for a fortnight, resting heart rate is up,
> the training block has stalled — while ambition is rising: two new initiatives chartered this month
> (a personal brand, a systemic-impact leg) and a third proposed.

Trace it through the proposed structure.

| step | command | what it reports |
|---|---|---|
| 1 | `genome wake` | QUEUE: `initiatives-to-commit` 4 · `drives` 4 · **empty: `telos-current`, `initiatives-active`, `vectors-off-target`, `stage-goals`** |
| 2 | `genome show DV-003` (agape-agency) | `motivates → TL-0001` and **no `driven-by` line** — agape-agency has no outlet |
| 3 | `genome view drives` | the four cells, sorted by direction — agape rows first, eros rows after |
| 4 | `genome show DV-001` (eros-agency) | `driven-by ← IN-002, IN-005` — both eros cells have outlets |
| 5 | `genome find initiative --where drives=DV-003` | **0 initiative** (relations are not fields; `show` is the surface) |
| 6 | `genome show AX-006` | the substrate axis, and **no number on it** |

### 3.2 What it usefully says — and what it does not

**It says one genuinely useful thing, and it is the thing the question is really about:** *the
pipeline is running entirely on eros and has no agape outlet at all.* Step 2 and step 4 together
convert a silent imbalance into a **nameable, attributable** one. Today that fact is invisible —
`eros-unspent` lists four objects and cannot say which direction they serve.

**It does not report the case as asked.** The question is "substrate failing while ambition rises",
which is a **conflict between two readings**, and the genome has no readings:

| needed | present? | evidence |
|---|---|---|
| a reading on A1 (the substrate) | **no** | `axis` fields are `lifeos_key, name, statement, capacity, rate_metric, rate_target, review`. There is no `current`, no `reading`, no `as_of`. |
| `rate_metric` / `rate_target` filled | **no** | `grep` across all eight axis files: **none set** |
| `vectors-off-target` able to fire | **no** | all four vectors `standing=unknown`; no `current`, no `target` |
| `stage-goals` able to fire | **no** | no initiative carries `next_rung` |
| the A5 slope (is A1 falling while A4 rises?) | **no** | the canonical model §9: *"A5's measurement — specified as a slope; no implementation yet"* |

So the honest answer to *"if it reports nothing useful, say so"* is: **it reports something useful,
but not the thing asked.** The drive layer turns an unnameable imbalance into a nameable one; the
*conflict detection* needs axis readings and a slope, which is a separate build upstream of drives.
Building a `drive` kind does not move that needle, and claiming it would is the exact overreach the
canonical model's own §3.1 rule 2 warns about: **uninstrumented is not zero, and it is not a
diagnosis either.**

**The minimum that would make the case reportable**, in dependency order:

1. `axis.current` (a reading) and `axis.as_of` (when) — the fields do not exist yet.
2. `rate_metric` / `rate_target` filled on AX-006 and AX-008 — declared, empty.
3. A view or lint check that fires when one axis's rate is negative while another's is positive.
   That is A5 as a slope, and it is the same object whether or not drives exist.
4. *Then* the drive layer adds the prescription: `A1 + agape-agency` needs rest, `A1 + eros-agency`
   needs load. **Same line, same stage, opposite prescription** — which is the canonical model's own
   statement of why the drive is load-bearing, and its falsifier F3.

I refuse to build 1–3 in this record (§6). They are a different program, and they are the
rate-limiting one.

---

## 4 · The eight-axis drift

### 4.1 The discrepancy, stated correctly

The brief puts it as **eight genome axes vs five canonical**. Measured, that is not the shape of it:

| | genome rows | canonical |
|---|---|---|
| live (`current`) | **4** — AX-006 Physical · AX-007 Immaterial/subjective · AX-003 Relational/social · AX-008 Material/systemic | **A1 · A2 · A3 · A4** |
| archived (`superseded`) | **4** — AX-001 Psychological · AX-002 Spiritual · AX-004 Resourcefulness · AX-005 Systemic | the pre-AD-006 five-axis model |
| vertical | **0** | **A5** |

**The four live axes already match A1–A4 one to one.** The correspondence is exact and needs no
arbitration:

| canonical | quadrant | genome | evidence |
|---|---|---|---|
| **A1** physical | exterior-individual | **AX-006** Physical | *"the body as the substrate"* |
| **A2** immaterial/subjective | interior-individual | **AX-007** Immaterial/subjective | *"the inner life as one field"* |
| **A3** relational | interior-collective | **AX-003** Relational/social | *"stand in real relationship with other people and with the collective"* |
| **A4** material/systemic | exterior-collective | **AX-008** Material/systemic | *"the material realm and the systems that move it"* |

So **the drift is not 8-vs-5.** It is two narrower defects:

- **D1 — the correspondence is prose only.** No axis row declares which canonical axis it is. The
  mapping above is a reading of statements, not data. Nothing can check it, so nothing prevents the
  next axis from being added as a sixth peer.
- **D2 — four live initiatives point at superseded axes, and lint is silent.** IN-001→AX-004,
  IN-003→AX-001, IN-004→AX-003+AX-004, IN-005→AX-005. `initiative.compounds` has no `taint`, so
  `genome lint` reports **0 errors**. Verified by adding the taint in a scratch copy: E510 fires
  immediately.

And one thing that is **not** a defect: **A5 has no row, and must not get one.** Making it `AX-009`
would violate the canonical model's central claim (§1: *"A5 cannot be a fifth quadrant because no
cell remains"*), and would re-create the exact drift this section is closing. A5 is the slope of
A1–A4; its home is a computed reading, not an entity.

### 4.2 Which system is authoritative

**The canonical model**, and this is not a close call:

- Its own §10: *"This file is canonical… where any other document in this repository disagrees with
  this one, this file wins."*
- `docs/STATUS.md` §3, standing decision of 2026-11-18: *"The Life-OS model is canonical… five axes —
  four quadrants plus A5 as the vertical, not a fifth peer."* Standing decisions are not to be
  reopened.
- The genome's own four live rows **already agree with it**. There is no conflict to arbitrate — only
  a labelling gap (D1) and a stale-link defect (D2).

For the pipeline specifically: **the canonical model is authoritative for what the axes *are*; the
blueprint is authoritative for how the pipeline *runs*.** Neither overrides the other, because they
answer different questions.

### 4.3 The migration — supersede and archive, nothing deleted

Project law (R7, and `AGENTS.md`): nothing is deleted; supersede and archive. The four tombstones
are already archived *by state*. The migration therefore adds labels and repairs links; it removes
nothing.

| # | step | command / change | verified |
|---|---|---|---|
| 1 | declare the canonical coordinate on the axis kind | `canon_axis = "enum:A1\|A2\|A3\|A4"` in `[kinds.axis] fields` | lint clean |
| 2 | label the four live axes | `genome set AX-006 canon_axis=A1` (and AX-007=A2, AX-003=A3, AX-008=A4) | — |
| 3 | leave the four tombstones unlabelled | no command; absence *is* the archive marker | — |
| 4 | make the drift lint-visible | `compounds = { to = "axis", min = 1, taint = ["superseded"], inverse = "compounded-by" }` | **E510 fires on IN-001 and IN-003** in a scratch copy |
| 5 | preview the cascade, read-only | `genome impact AX-004 --to superseded` | `hop 1  IN-001 → genome move IN-001 stale --evidence AX-004` |
| 6 | repair each flagged initiative | `genome unlink IN-001 compounds AX-004` then `genome link IN-001 compounds AX-008` — Resourcefulness merged into Material/systemic per AD-006 | — |
| 7 | guard the label | a lint check (E513-shaped): every `current` axis must carry `canon_axis`, and no two live axes may carry the same one | **not yet written** |

**The `superseded` state is terminal.** `[kinds.axis] transitions` has
`current = ["superseded"]` and no `superseded = [...]`. Verified: `genome move AX-005 current` →
*`current → superseded is not allowed`*. So the four tombstones **cannot be revived**, and no future
five-axis model may re-use them — a returning model needs new rows. That is the archive doing its
job, and it is why step 6 repairs by **re-linking** rather than by un-superseding.

**Two traps in the migration, both verified:**

1. **`genome lint --only core` does not run kind checks.** `run_lint` calls `lint_kinds` only
   `if only is None`. A migration guarded with `--only core` passes vacuously while E510 is live.
   The gate is plain `genome lint`.
2. **`genome impact` previews; it does not change.** Step 5 is safe to run any time. Step 6 is five
   writes and five attributions, and they are the operator's to make.

---

## 5 · The build

### 5.1 The blueprint block

Add to `genome/blueprints/goal-pipeline.toml`, and re-sync `genome/kinds/010-goal-pipeline.toml`
(the applied copy). Bump `version = "1"` → `"2"`. Declared **before** `[kinds.vector]` so that
`genome blueprint check` finds drives in its entity pool when it reaches initiatives.

```toml
# THE DRIVE LAYER. Four cells, because the canonical model's diagnostic unit is the cell and a cell
# that cannot be an id cannot be enacted. Two fields carry the orthogonality (direction × scope), so
# the four rows are a closed set -- one row per pair, no duplicates -- and the drive layer cannot
# degenerate into "a list of four labels". That closure is a lint check (5.4), not a hope.
#
# STATELESS ON PURPOSE. Whether a cell has an outlet is a graph fact (`genome show DV-00n` prints the
# `driven-by` inverse), not a hand-set state that can drift from the graph. `venture-pipeline`'s
# `contact` kind is the precedent: "No state."
[kinds.drive]
path = "goal-pipeline/drives"
id = "DV-{n:03}"
fields = { direction = "enum:eros|agape!", scope = "enum:agency|communion!", gloss = "text" }

[kinds.drive.relations]
# a cell is what a telos OR an axis is for. The telos does not declare the drives one by one: they
# attach to it through this edge, so adding a fifth cell later is one row and one link.
motivates = { to = "telos|axis", inverse = "motivated-by" }
```

Two relations on existing kinds:

```toml
[kinds.axis.relations]
# an axis is the SITE of a drive, not its chooser: AX-006 hosts both agape-agency (restore the body)
# and eros-agency (push past limits). The scope half of the cell is the axis's own quadrant.
motivated-by = { to = "drive", inverse = "motivates" }
serves = { to = "telos", min = 1, inverse = "served-by" }

[kinds.initiative.relations]
# THE LOAD-BEARING EDGE. `required_in` makes this a move gate, not a creation gate: a chartered
# initiative may have no drive, a committed one may not. That puts the requirement exactly where the
# operator's authority already sits (`human_only = ["committed"]`), and it leaves the five existing
# chartered rows untouched until the operator commits them.
drives = { to = "drive", max = 2, required_in = ["committed"], inverse = "driven-by" }
compounds = { to = "axis", min = 1, taint = ["superseded"], inverse = "compounded-by" }
```

The view:

```toml
[views.drives]
kind = "drive"
columns = ["id", "title", "direction", "scope"]
sort = "direction"
wake = true
```

### 5.2 Verification already run

```
genome blueprint check genome/blueprints/goal-pipeline.toml
PASS goal-pipeline: 6 kinds, 15 relations, 24 states (43 moves), 1 taint probe(s),
                    10 views; 104 CLI calls; wake 1580 bytes (~395 tokens)
```

(Baseline v1: 5 kinds, 12 relations, 24 states, 0 taint probes, 9 views, 86 CLI calls, 1531 bytes.)
The check initialises a scratch genome and drives the real CLI over every kind, relation, state, taint
edge and view — so this is a green gate, not an assertion.

### 5.3 The commands, in order

```sh
# 0. read-only preview of the whole migration
genome impact AX-001 --to superseded      # and AX-002, AX-004, AX-005
genome graph neighbors TL-0001 --depth 2

# 1. the blueprint (edit genome/blueprints/goal-pipeline.toml, then)
genome blueprint check genome/blueprints/goal-pipeline.toml

# 2. apply to the live genome (deep-merges kinds; seeds are title-guarded so nothing duplicates)
genome init --blueprint goal-pipeline

# 3. the four cells
genome new --batch - <drives.jsonl        # the four rows from 2.3

# 4. the axes that host them
genome link AX-006 motivated-by DV-001,DV-003
genome link AX-007 motivated-by DV-003,DV-004
genome link AX-003 motivated-by DV-002,DV-004
genome link AX-008 motivated-by DV-001,DV-002

# 5. the initiatives that enact them (operator's attribution; required before `committed`)
genome link IN-001 drives DV-001          # 10k cashflow — eros-agency
genome link IN-002 drives DV-001          # launch brand — eros-agency
genome link IN-003 drives DV-003          # reactivate LifeOS — agape-agency
genome link IN-004 drives DV-002          # audience relationship — eros-communion
genome link IN-005 drives DV-002          # systemic impact — eros-communion

# 6. the axis labels (D1)
genome set AX-006 canon_axis=A1
genome set AX-007 canon_axis=A2
genome set AX-003 canon_axis=A3
genome set AX-008 canon_axis=A4

# 7. repair the stale links the taint now flags (D2)
genome unlink IN-001 compounds AX-004 && genome link IN-001 compounds AX-008
genome unlink IN-003 compounds AX-001 && genome link IN-003 compounds AX-007
genome unlink IN-004 compounds AX-004
genome unlink IN-005 compounds AX-005 && genome link IN-005 compounds AX-008

# 8. gate
genome lint                                # NOT --only core: kind checks only run with no --only
genome close
```

### 5.4 The two checks the build still needs

Neither exists. Both are lint checks, in `lint_kinds`, alongside E512.

| check | rule | why a field declaration cannot express it |
|---|---|---|
| **E513** `drive-closure` | the four `drive` rows must be exactly one per `(direction, scope)` pair — a fifth `eros-agency` is an error, and a missing pair is an error | `fields` cannot say "this pair is unique"; there is no uniqueness constraint |
| **E514** `canon-axis` | every `current` axis must carry `canon_axis`, and no two live axes may carry the same value | an all-entry field may be empty by design, and a where-clause cannot express "this field is blank" — the same wall E512 hit |

E514 is the guard that would have caught D1. E513 is the guard that keeps the drive layer from
becoming the list of four labels it is meant not to be.

---

## 6 · What I refuse

Named so the design stays small enough to be wrong about.

| refused | why |
|---|---|
| **A5 as an axis row** (`AX-009`) | violates the canonical model's central claim; re-creates the drift §4 closes. A5 is a slope. |
| **A `pole` kind** (option b) | names half a pair; the cell is the unit and would need a cross-join to name. Same cost, less said. |
| **The drives as fields on the telos** (option c) | they are not properties of one telos; nothing can link to a field; a superseded telos would re-declare them. |
| **Widening `eros`** (option d) | destroys the means/object distinction; makes `eros-unspent` and Q3 ambiguous; the two readings disagree about spending. |
| **A drive state machine** | a hand-set `dormant` can drift from the graph. Outlet is `genome show DV-00n`, which cannot lie. |
| **`eros.object-of → drive`** | `channels-into → vector` already says where an object goes. A second reading is a second thing to keep true. |
| **Per-drive budgets, quotas or caps** | the operator **withdrew** the plasticity cap by ruling (`2026-11-18-the-two-drives-in-tandem.md` §1). A per-drive cap is that cap by another name. |
| **A new `stage-line` kind** | already refused by the blueprint's own comment: a kind costs an id prefix, a path, states, transitions and views, and `axis` + `next_rung` carries the meaning. |
| **Axis readings (`axis.current`, `as_of`)** | the real blocker for §3.2, and a separate program. Named here as the dependency, not built here. |
| **The A5 slope implementation** | canonical §9: specified, not implemented. Not this record's job. |
| **Any Notion write** | the operator's constraint for this session; all properties here are proposed and unapplied. |
| **Any change to the telos statement** | the operator's own words, ratified. TL-0001 is quoted, never reworded. |
| **Rewording the playbook's prose** | only the `eros-unspent` route line changes, to say it lists objects. Everything else in `docs/playbooks/goal-pipeline.md` stands. |
| **Reviving AX-001/002/004/005** | `superseded` is terminal — verified. A returning model needs new rows. |

---

## 7 · What would prove this wrong

The canonical model's falsifier **F3** is the one that decides the drive layer, and this design does
nothing to protect against it: if `A1 + agape-agency` and `A1 + eros-agency` turn out to call for the
same action, the four cells are decoration and this whole kind should be cut. That needs real
entries coded for drive, which do not exist.

A cheaper, local falsifier for *this* record: **if no initiative ever carries more than one distinct
`drives` value, the drive layer is a label and not a coordinate.** `genome view drives` plus five
`genome show` calls answers it in a minute, and if it fires, the honest move is to delete the kind
rather than defend it.