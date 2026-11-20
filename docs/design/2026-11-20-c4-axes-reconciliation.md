---
status: proposed
date: 2026-11-20
description: "C4 — genome's 8 axes against Notion's 5 prototype rows. Measured: zero of 1,076 Trajectory rows set Axis, so the redundancy is inert rather than load-bearing, and the decision changes shape from a migration to a ratification."
tags: [notion, genome, axes, redundancy, consolidate, lifeos]
---

# C4 — the axes redundancy

## The two representations

| | genome | Notion `Axes` (`487313f6`) |
|---|---|---|
| rows | **8** | **5** |
| current | AX-003 Social · AX-006 Physical · AX-007 Immaterial/subjective · AX-008 Material/systemic | — none are marked |
| superseded | AX-001 Psychological · AX-002 Spiritual · AX-004 Resourcefulness · AX-005 Systemic | all five present |
| stage fields | none (`next_rung` is per-initiative) | `Current Stage`, `Next Rung` — **both null on all 5** |
| relations | the genome graph | `Lines` → `Stage Lines` (`a4b9d0cc`, prototype) · `Strategic Rows` → `Trajectory` |

**Notion's five are exactly genome's four superseded plus AX-003.** It has no row for the three
current axes the canon actually uses (Physical, Immaterial/subjective, Material/systemic).

## The measurement that changes the decision

**Zero of 1,076 Trajectory rows set `Axis`.** Not one. The relation exists on the schema and on the
`Axes` side (`Strategic Rows` → `Trajectory`), and nothing fills it.

So the blast radius of reconciling the two is **zero rows**, not a migration.

## What that means

**This is not C4 as the plan stated it.** The plan assumed two live representations disagreeing. What
is actually there is:

- genome: the **live** model — 8 axes, 4 current, and the one `lens` and the telos both read
- Notion `Axes`: a **complete prototype** — fully wired, entirely unused, carrying the pre-
  rearchitecture five

**The redundancy is inert.** It costs nothing today and lies quietly. It becomes a defect the moment
anything reads it — which is exactly what would happen if an agent, told "query Notion for the
axes", found five rows and used them.

## The decision

Three options, and the boundary file already implies the answer.

| | option | consequence |
|---|---|---|
| **(a)** | **leave it, and let the boundary file name it a decoy** | zero work. The boundary file already lists `Axes` ×2 among the near-misses. The risk is an agent querying Notion for axes and finding a plausible five. |
| **(b)** | add the three current axes to Notion, mark the four superseded | makes Notion's table agree with genome, but creates a **second live representation** that must be kept in sync — the defect C4 was meant to remove |
| **(c)** | leave the five, add a note on the database saying it is a prototype | zero schema change; the note travels with the table an agent would query |

**Recommendation: (a) + (c).** Name it in the boundary file (already done for the id) and put a
sentence on the database itself, so the warning is where the query lands rather than only in a
document an agent may not read.

**Why not (b).** Two representations of the axes is the redundancy, not the resolution. Genome is
the live one because `lens`, the telos, and every initiative read it; Notion's would be a mirror
with no reader, and a mirror with no reader is how the two drift.

## What would change this

**If any Trajectory row ever sets `Axis`, this becomes a migration.** The moment one row points at
Notion's five, an agent resolving that row gets `Psychological` — a superseded axis — and the answer
is wrong. **That is the tripwire:** one row with `Axis` set, and (a)+(c) is no longer sufficient.

**The measurement to run before that happens:** count Trajectory rows with `Axis` set. It is zero
today. It should be re-run as part of any Notion write pass, because a well-meaning agent filling in
"Axis" on a goal row would silently create the divergence this file exists to prevent.
