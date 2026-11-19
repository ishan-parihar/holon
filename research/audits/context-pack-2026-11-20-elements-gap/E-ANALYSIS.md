# E-ANALYSIS — the candidate architecture under review

**This is my proposal, not the operator's.** It is here to be attacked. Every claim is mine.

## The proposal in one paragraph

An **element** is a *typed record of a thing the operator has, whose position on a line's ladder is
a fact about it*. Each element lands in one of the eight databases, chosen by what it **is**, not by
what line it belongs to. Its stage is carried in **one** place — currently `Trajectory.Current
Stage`, because that is the only stage field that exists.

## The three candidate architectures

### Candidate 1 — elements are Trajectory rows

Every element becomes a `Trajectory` row with `Stage Line` set and `Current Stage` set.

- **For:** zero schema change. The four stage fields already exist.
- **Against:** Trajectory is *goals* — `Type` is `Goal/Project/Campaign/Task/Content`, `Status` runs
  `Inbox→Backlog→Active→Paused→Done→Dropped`. A sleep habit is not a goal. 1,076 rows would become
  thousands. `Dropped` (415 already) would become the resting state of most elements.
- **Fails A-5:** "systems and lanes" are not Trajectory types.

### Candidate 2 — elements are a typed row in their natural database

- a **tie** → Atlas (it is a Person)
- a **membership** → Atlas (Community)
- a **venture/domain** → Areas
- a **capacity/skill** → Skills
- a **commitment** → Trajectory
- an **event** → Logbook
- a **value/trait** → Profile

- **For:** no new database; each element sits where its kind already lives.
- **Against:** **only Trajectory has a stage field.** Atlas, Areas, Skills, Profile, Logbook have
  none. So this candidate places elements correctly and then cannot record their stage — the
  `Skills` capacity at rung 9 and rung 13 look identical.
- **Fails A-3**, which is the whole question.

### Candidate 3 — elements are rows in a ninth database

One `Elements` database: `Name` · `Line` (select, 15) · `Element Type` · `Stage Line` ·
`Current Stage` · `Next Rung` · `Reading State` · `Lives In` (relation to whichever of the eight
holds the real thing).

- **For:** one place for stage; one place to see standing across all fifteen lines; the eight stay
  untouched.
- **Against:** **it is a ninth database**, and the operator ruled eight on 2026-11-20.
- **The counter-argument, which is mine:** the ruling was about *what is Life-OS* — a boundary
  against 147 databases of content. A ninth database created by the model it serves is a different
  act from adopting a pre-existing one. But that is an interpretation, and the operator should make
  it, not me.

## What each candidate costs

| | schema change | where standing lives | can see all 15 lines | violates the eight |
|---|---|---|---|---|
| 1 · Trajectory rows | none | `Trajectory.Current Stage` | no | no |
| 2 · natural database | **stage field on 5 more DBs** | five places | no | no |
| 3 · ninth DB | one new DB | one place | **yes** | **yes** |

## The four defects this proposal is trying not to add

From this skill's own guidance and this session's record:

1. **Don't add a bottleneck.** Candidate 1 makes Trajectory the single write path for everything,
   so every element write contends on one 1,076-row database.
2. **Don't add redundancy.** Candidate 2 writes the same stage into five databases, so five can
   disagree.
3. **Don't add fragmentation.** Candidate 1 puts elements where their kind does not belong, so a
   capacity hides among goals.
4. **Don't add an integration gap.** Candidate 3 fixes standing and *creates* a seam: `Elements`
   must be kept in sync with the eight.

**Every candidate trades one for another. That is the finding, and the round should say which trade
is cheapest.**

## What I do not know

- Whether the operator's "systems" and "lanes" are **Trajectory Projects** under another name, or
  something the model has no slot for. `[UNCONFIRMED]` — I have not asked.
- Whether `genome.initiative.lifeos_key` resolves to real Trajectory rows. `[UNCONFIRMED]`.
- Whether the 415 `Dropped` tasks are **retired** or **abandoned** — the status is one value for two
  different facts.
- What the 99 Trajectory rows with **no `Type` at all** are. `[UNCONFIRMED]`.
