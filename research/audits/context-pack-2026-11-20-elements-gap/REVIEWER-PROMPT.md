# REVIEWER PROMPT — the Life-OS element architecture

You are advising on a system you have never seen, using a pack that is all you have. You are asked
for **recommendations on six architectural rulings**, not for an audit — though you should audit the
pack's claims on the way, because several of them have been wrong before.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where it says a database has no
stage field, check the property list in `# SECTION D-EVIDENCE`. Where it gives a count, check the
population it claims. If the pack does not contain what a claim needs, say **"not in evidence"** —
that is a complete answer, not a failure.

**The subject is Life-OS**: a personal operating system built on Notion, with three parts —
`notion-lifeos` (eight Notion databases), `goal-pipeline` (a `genome` store of telos/axes/eros/
vectors/initiatives), and `stage-diagnostics` (a model of fifteen developmental lines, each with
seventeen rungs). The model is complete; the question is where its **elements** live. If your reply
is about a trading system, a hiring pipeline, a jobs-outreach project, or any subject not named in
`# SECTION A-DELTA`, **it is about the wrong subject — say so and stop.**

## The output contract — follow it exactly

For **each** of the six rulings in `# SECTION B-ASK` (A-1 … A-6), produce four things:

1. **Recommendation** — one of that ruling's options, or a named alternative with its claim.
2. **Reasoning** — which facts in the pack carry it, cited by anchor (`# SECTION …`).
3. **Reasoning gap** — what the pack does not settle, and **the one measurement that would settle
   it**. If your recommendation rests on an `[UNCONFIRMED]` row, say so plainly: the operator needs
   to know which of these answers is a preference rather than a finding.
4. **Confidence** — high / medium / low, and what would move it.

**Two sentences make this contract real:**

- A ruling you answer *"not in evidence — here is what would settle it"* is a **complete answer**.
- A ruling you answer with a confident recommendation the pack cannot support is a **defect in your
  reply**.

## Then rank, do not just answer

After the six rows, rank them by **cost-of-being-wrong × difficulty-of-undo** (lens L1), separating
*structural* undo difficulty (persisted rows, a new database, a schema change) from *conventional*
difficulty (a config value nobody has revisited). Name the three that matter most with the reason.
A reply that treats six rulings as equal has not advised anyone.

## The request's own test

The request behind this round asks for the bottlenecks, redundancies, fragmentations and integration
gaps to be identified "holistically". Treat that as a test, not a slogan: for every candidate
architecture in `# SECTION E-ANALYSIS`, name **which defect class it reduces and which it adds**
(lens L2). All three candidates trade one for another — say which trade is cheapest, and why.

## What the pack alone must settle, and what it need not

- **The pack alone must settle:** every ruling's recommendation, and whether the reasoning rests on
  a measured figure or an `[UNCONFIRMED]` one.
- **You may draw on outside sources** for general software architecture and data-modelling practice.
  Every outside claim must carry its URL, the date you read it, and the marker `[FROM WEB]`, so the
  operator can weigh it apart from the pack's evidence. **Do not let a searchable question stand in
  for a question about this system** — the pack's facts about the eight databases are the subject.

## Two things to be careful about

- **The pack contains one published correction of my own** (`# SECTION A-DELTA` D1): I reported
  "Trajectory 22 rows" and it is Profile; Trajectory is 1,076. If you find another figure that
  looks wrong, say so with the evidence.
- **A count from one query is a lower bound.** The pack says so in several places. If a number looks
  like it came from a single page, say so.

## Output shape

1. The six rulings, each with the four required parts.
2. The ranking, with the top three named.
3. Lens L7: one thing in the pack that is **written but never read** by any of the three systems.
4. One short closing section: **what you would do first if this were your system**, and why that
   over the ruling you ranked above it.