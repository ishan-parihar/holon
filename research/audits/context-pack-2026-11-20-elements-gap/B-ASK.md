# B-ASK — the architectural gap this round is about

## The question, in the operator's words

> "These are general typology or areas of these elements. For example, for earning, I have several
> systems, and lanes, going, I have several existing skill, and capacities."

And, earlier the same session:

> "There are two types of standing/trajectory/milestone; general and specific. General are the
> ontological structural science, and the epistemological lens required for stage-diagnostics, and
> trajectory operationalization, whereas the specific correlate to the elements within those
> dimensions that have to go through their stages of complexity, order, coherence, and
> harmonization. The elements need to be extracted for each line so that we can map it into ALTAS,
> PROFILE, TRAJECTORY or relevant DB for tracking, standing, and operationalizing it through
> lifeos."

## The gap, stated precisely

**The model has fifteen lines. The operator has elements. There is no representation of an
element anywhere in the system, and no rule for which database receives one.**

Concretely, four failures at once:

### G1 — `Skills` is the wrong shape for a capacity

`Skills` holds 23 rows and **every one names something the agent does** — `Run the weekly review`,
`Distill a note`, `Triage the inbox`. The operator's "existing skill, and capacities" are not there.
`Skills.Type` offers `Collection · Skill · Reference · Script · Template · Eval` — **no value for a
human capacity.** `Skills.Area` is empty on 22 of 23.

So the one database whose name matches the word "skills" is about *agent* skills, and cannot hold the
operator's.

### G2 — Only `Trajectory` has stage fields, and none is ever written

`Current Stage` is `null` on all 1,076 rows (`# SECTION A-DELTA` D3). The four fields exist —
`Stage Line`, `Current Stage`, `Next Rung`, `Reading State` — and nothing writes them.

**No other database has a stage property at all.** So a staged element can only be placed in
Trajectory, and Trajectory is *goals*.

### G3 — "Systems and lanes" has no type anywhere

The operator says of `earning`: several **systems**, several **lanes**. Neither word exists as a type
or property in any of the eight databases. `Trajectory.Type` offers
`Goal · Project · Campaign · Task · Content`. `Areas.Type` offers `Domain · Venture`. Nothing offers
*system* or *lane*.

### G4 — The boundary is documented, the elements are not

`docs/design/2026-11-20-the-notion-boundary.md` now draws the line: 155 databases, eight core,
twenty-eight near-misses named. That closes the *divergence* risk.

What it does **not** do is say **where an element goes**. An agent reading it knows what to ignore;
it does not know what to write, or where.

## What a good answer must do

1. Say **what an element is** — with enough precision that two agents would extract the same list.
2. Say **which database each kind of element lands in**, and **which property carries its stage**.
3. Not create a ninth database without saying why eight cannot hold it.
4. Not make `Skills` carry human capacities by overloading it — or, if it must, say what breaks.
5. Say what the stage fields on Trajectory are *for* if only Trajectory has them.

## What is out of scope this round

- **Do not** re-litigate the boundary. Eight databases, ruled 2026-11-20.
- **Do not** re-litigate `Lines of Development`. Deferred by decision.
- **Do not** re-derive the stage model. It is 255 cells and 15 registries, complete.
- **Do not** propose editing Notion. This round is about the *architecture*, not a migration.

## Rulings this round must produce

Each ruling: a recommendation, the pack facts that carry it, the one measurement that would settle
it, and confidence.

| id | the ruling |
|---|---|
| **A-1** | What **is** an element? A type, an instance, or a typed record? |
| **A-2** | Which database holds an element, by element-kind? |
| **A-3** | Which property carries an element's stage — `Trajectory.Current Stage`, or something else? |
| **A-4** | Do human capacities belong in `Skills` (overloaded), in `Atlas` (wrong shape), or in a ninth database? |
| **A-5** | What are "systems" and "lanes", and where do they live? |
| **A-6** | What is the minimum change that makes standing readable, given `Current Stage` is null on 1,076 of 1,076? |
