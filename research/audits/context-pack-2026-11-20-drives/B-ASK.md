# B-ASK — the integration gaps, and the upgrade question

## What is being asked

The two drives are being built **progressively and deliberately**. Agape (integrity: audit,
quarantine, supersede, expire, prune, repair) and Eros (evolution: vary, assay, graft, promote,
rollback) are both meant to operate autonomously, in tandem, each retaining system integrity, with
the two drives balancing and internalizing into each other.

**The request is to find the integration gaps and the architectural upgrade that would let that
happen — not to unwind what exists.** A recommendation that amounts to deleting, deferring or
disarming a capability is an answer to a different question and will be discarded.

## The four questions, in priority order

**Q1 — Where do the parts that exist fail to meet?**
Four of the five mechanisms in `# SECTION A-DELTA` D1 have code behind them; the fifth -- the
Agape-to-Eros edge -- has nothing. Name the **joins** that are missing, not the parts. A join is a
place where two things exist and nothing carries a value between them. `# SECTION E-ANALYSIS` states
the candidates; find the ones it missed.

**Q2 — What is the smallest change that connects them?**
For each join, the smallest change that would make the connection real — not the full mechanism, the
*first* one. A join made real by one write beats a mechanism designed in full and never wired.

**Q3 — What is the architectural upgrade, and what does it cost?**
If a join requires a new substrate (a new table, a new record class, a new artifact type), say so and
price it: what it adds to the generated surface, what it makes harder to reverse, and what it makes
possible that nothing else can.

**Q3b — Architectural fragmentation.** The request asks about it specifically, so it is its own
question. `# SECTION E-ANALYSIS` E6 measures it in four parts: the code is **not** fragmented (the
census found a DAG — 21 modules, zero non-trivial SCCs); the **drives are asymmetric in the tree**
(Agape is a 14-module directory, Eros is two files of 21); the **map** gives `holon/execution/` one
table row for eight concerns; and **59 of 134** design records have no status field. Say which of the
four is the real fragmentation, which is a symptom, and which is not fragmentation at all.

**Q4 — What breaks if the two drives are joined?**
Name the failure modes the separation currently prevents. A join is a trade: Agape reaching into
Eros means an integrity finding can cause an evolution, which means a *wrong* finding can cause one
too. What stops that?

## The output contract

For each question, a ranked list. For each item:

1. **The join or upgrade**, in one sentence a maintainer could act on.
2. **What exists on each side already** — cite `# SECTION E-ANALYSIS`. A proposal that rebuilds a
   part which exists is a defect.
3. **What it makes possible** that nothing can do today.
4. **What it costs**, including what it makes harder to reverse.
5. **What it breaks** — the failure mode the current separation prevents.
6. **Its falsifier** — the measurement that would prove it was the wrong join.

## Two sentences that make this real

- A question you answer **"not in evidence — here is what would settle it"** is a complete answer.
- A recommendation whose reasoning the pack cannot support is a **defect in the reply**.

## What not to do

- **Do not recommend disarming, deleting or deferring a capability** as the answer to an integration
  gap. If a capability genuinely should not run, say what would have to be true instead.
- **Do not propose a ninth stage** (`variation`) as the home for the Agape→Eros edge without first
  answering `# SECTION A-DELTA` D3's argument that the edge is a write to a different substrate, not
  a passage through the work graph.
- **Do not fill a gap from plausibility.** Every figure in `# SECTION D-EVIDENCE` carries a class;
  where the pack says `[UNCONFIRMED]`, the gap is real and named.