---
status: proposed
date: 2026-11-18
description: "The drive layer: eros/agape (direction) crossed with agency/communion (scope), mapped against the four quadrants — interior/exterior x individual/collective — which are the four axes. 16 diagnostic cells, with A5 as the vertical. Also fixes the practice/lesson collusion by making lesson a property, not a genre."
tags: [life-os, drives, quadrants, axes, stage-diagnostics]
---

# The drive layer — and the practice/lesson fix

2026-11-18. Adds the layer the operator named:

> *"the teleological/eros and the imminence/agape drives are apparent in the lines we chose. We
> have A5 for teleological/transcendence, but we also need imminence/integration drive balancing,
> along with our tendency for agency/wholeness-drive (be a whole), and communion/partness-drive
> (be a part of a larger whole)."*
> *"These drives coupled with the dimensions gives us all we need to operationalize and diagnose
> the dimensions of interior and exterior, individual and collective realities."*

---

## 1 · The quadrants are the axes — a bijection

The operator's earlier assignments were *"body is UR and social LL"*. Read as a grid, they are
exact:

| | **individual** | **collective** |
|---|---|---|
| **interior** | **A2** immaterial/subjective | **A3** relational |
| **exterior** | **A1** physical | **A4** material/systemic |

**This is the operator's own distinction** — *"the collective interior (relational) and the
collective exterior (systemic)"* — and it is a **bijection**: four quadrants, four axes, nothing
left over, nothing doubled.

| quadrant | axis | what it holds |
|---|---|---|
| interior-individual | **A2** immaterial/subjective | what it is like to be me |
| exterior-individual | **A1** physical | what my body is doing |
| interior-collective | **A3** relational | the inside of the groups I belong to |
| exterior-collective | **A4** material/systemic | the structures I act through |

**A5 stands outside the grid.** It is not a fifth quadrant — there is no *"interior-exterior ×
individual-collective"* cell left over. It is the **vertical**: the movement between quadrants.
That is the same conclusion the red team reached (A5 is a slope, not a measurement), now reached
from a second direction.

---

## 2 · The two drive pairs are orthogonal

The four drives are **two pairs on two different questions**, not one list of four:

| pair | question | poles |
|---|---|---|
| **eros / agape** | **which direction?** | *eros* = transcend, reach beyond the current state · *agape* = integrate, make the substrate work, heal what is here |
| **agency / communion** | **what scope?** | *agency* = wholeness, become a whole · *communion* = partness, become part of a larger whole |

**Why this matters:** read as a list of four, they are four labels. Read as **two orthogonal
axes**, they cross into **four drive-cells**, and each cell is a distinguishable motivational
state:

| | **eros** (transcend) | **agape** (integrate) |
|---|---|---|
| **agency** (wholeness) | *becoming a whole, beyond the current self* | *healing the self into a working whole* |
| **communion** (partness) | *transcending the group I am part of* | *healing the group I belong to* |

**These four cells are not decorative.** They are the difference between *"I am fixing my sleep
because my body is broken"* (agape-agency) and *"I am fixing my sleep because I want to train
harder"* (eros-agency) — **the same line, the same stage, a different drive, and a different
intervention.** A stage reading without the drive cannot tell those apart, and they need opposite
responses: one needs rest, the other needs load.

---

## 3 · The 16 diagnostic cells

Crossing the four quadrants against the four drive-cells gives the operational grid:

| quadrant | axis | eros-agency | eros-communion | agape-agency | agape-communion |
|---|---|---|---|---|---|
| interior-individual | **A2** | transcending my own frame | reaching beyond my bonds | healing my inner state | healing my relationships |
| exterior-individual | **A1** | pushing the body past its limit | training for others | restoring the body | recovering to be present |
| interior-collective | **A3** | lifting the group's vision | transcending belonging itself | repairing a tie | restoring the group |
| exterior-collective | **A4** | building new systems | scaling what we run | fixing the machinery | maintaining what we share |

**Every cell names a different action.** That is the test — if two cells in a row called for the
same response, the row would collapse. None do.

**How to read it:** a week's evidence lands in cells, not just axes. `A1 physical` + `agape-agency`
is a *recovery* week. The same `A1` + `eros-agency` is an *overload* week. **Same line, same
stage, opposite prescription.**

---

## 4 · The practice / lesson collusion — resolved

> *"I approve 5 genres for the subjective-journal, just with a tweak regarding practice which
> might collude with lesson."*

The collusion is real. A meditation entry can contain a transferable principle — *"in my
meditations I follow a principle of alternating cycles of Yin and Yang"* (2025-12-24, actual
entry) is **both** a practice state-report **and** a lesson. Two genres cannot both own it.

**The fix: `lesson` is not a genre. It is a property that any entry may carry.**

| | before | after |
|---|---|---|
| genres | review · practice · dream · relapse · **lesson** | review · practice · dream · relapse |
| lesson | a fifth kind of entry | **`Lesson Domain`** — a relation to the line it came from, settable on **any** entry |

**Why this is correct rather than a compromise:** a lesson's *presence* is **orthogonal** to the
entry's *kind*. A lesson can arrive in a review (from a conversation), a practice (from
meditation), a dream (from the subconscious), or a relapse (from the trigger). Making it a genre
forced a false choice; making it a **flag with a domain** lets the parser read *any* entry for
transferable content without asking the operator to decide which of two true things it is.

**It also fixes the parse:** the parser reads an entry against its genre (the parse plan) **and**,
if `Lesson Domain` is set, against that line as well. Two readings, both correct, no either/or.

**Genres become four:** `review` (scope: episode|day) · `practice` (evidence: state|intention) ·
`dream` · `relapse`.

---

## 5 · What this adds to the logbook

| property | type | who sets it | note |
|---|---|---|---|
| `Axis` | multi-select (approved) | parsed | which quadrants the row touches |
| `Genre` | single-select (4) | **operator** | the parse plan |
| `Genre Scope` | select: episode \| day | parsed | `review` only |
| `Practice Form` | select: state \| intention | parsed | `practice` only |
| **`Lesson Domain`** | relation → line | **operator, optional** | any genre; the transferable-principle flag |
| **`Drive`** | select: eros-agency \| eros-communion \| agape-agency \| agape-communion | parsed | which of the 4 drive-cells the entry evidences |

**Two operator decisions now, not one:** genre, plus an optional `Lesson Domain`. The drive is
parsed. That is still inside the capture budget — `Lesson Domain` is optional, so a quick entry
costs one choice.

---

## 6 · The full operational stack

Five layers, each answering a different question:

| layer | question | values |
|---|---|---|
| **quadrant** | where? | interior/exterior × individual/collective = **4** |
| **axis** | which reading? | the 4 quadrants, one each (**A1–A4**) |
| **drive** | why move? | eros-agency, eros-communion, agape-agency, agape-communion = **4** |
| **line** | what capacity? | **14** lines |
| **stage** | how far? | the 17-rung ladder |

**The diagnostic unit is the cell, not the axis:** (quadrant × drive × line) at a stage.

**A5 is the vertical** — the slope of A1–A4 across the drives. It answers *"is this compounding?"*
and cannot be read from any single cell.

---

## 7 · Falsifiers

1. **The bijection breaks** — if a fifth axis is needed that is not the vertical, the quadrant
   mapping is wrong and one quadrant holds two axes.
2. **Drive pairs collapse** — if eros and agape always co-occur in the same entries, they are one
   axis and the 4 cells become 2.
3. **Drive does not change the prescription** — if `A1 + agape-agency` and `A1 + eros-agency`
   call for the same action, the drive layer is decoration and should be cut.
4. **`Lesson Domain` goes unused** — if after three months no entry carries it, the property is
   cut and lessons live inside `review`.

---

## 8 · Not checked

- **The drive layer is uninstrumented.** No log has ever been read for drive; the 4 cells are
  derived, not calibrated. Falsifier 3 is the one that decides it, and it needs real entries
  coded for drive.
- **`Lesson Domain` is untested** — 2 of 75 entries match domain+lesson, both spiritual, none
  physical.
- **No Notion write.** The API was unreachable throughout; all properties here are proposed.
- **The 16-cell grid is a diagnostic frame, not a dataset** — no evidence yet populates it.