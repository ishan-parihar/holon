# G-LENSES — instruments, each required to force one move per ruling

Naming a lens earns nothing. Each must force a move, and each move is a recommendation with its
reasoning and its gap.

**L1 — reversibility.** For each ruling, rank the options by cost-of-being-wrong × difficulty-of-
undo. An architect who cannot undo a decision prices it differently; say which rulings are one-way
doors. R7 (explicit migrations) and R8 (`shell=True`) change what a *failure* looks like; R1 (the
edge's location) changes a name; R4 (`--strict`) changes what every future green means.

**L2 — the smaller claim.** For each ruling, name the smallest claim the option must defend. If the
recommendation is not the option whose claim is smallest, say what buys the larger one. A ruling that
buys a bigger claim for the same evidence is where an architecture spends its credibility.

**L3 — the invariant it must keep.** Which of the ten laws does each option preserve, and which does
it trade away? R4 and R15 trade the law's promise for the tree's readability, or the reverse; R7
trades convenience (DB open migrates) for safety. An option that breaks a law must name the
stronger law it serves, or say it breaks one.

**L4 — what the pack cannot see.** For each ruling, name the measurement (E6) that would change the
answer, and say how badly it would change it. A recommendation whose basis is an `[UNCONFIRMED]`
row is a preference dressed as an analysis; label it as such.

**L5 — the reviewer's own bias.** Where this round's recommendation could be an artifact of what
the pack emphasized (the plan's own ranking, the census's recency, the two-drives design's framing),
say so and price the alternative. The plan re-sorted its order once already (§14 supersedes §13's
ordering); assume the second sort is also wrong somewhere.

**L6 — the integration test.** The operator's words: recommendations must *integrate and transcend*
the four defect classes — bottlenecks, redundancies, fragmentations, integration gaps. For each
recommendation, say which class it reduces and which it adds: a ruling that removes a bottleneck by
adding a seam is a trade, not a win. R1's cross-seam tests add a test surface to remove an
integration gap; say whether that trade is net-positive and why.

## The two the pack-only answers must rest on

The Hydrogen venue can search the web. Two questions are **pack-only** — settle them from the
artefacts or say `not in evidence`:

1. **Every row of E-ASK's facts** — the figures, what each mechanism does today, what each unblocks.
2. **Which laws a ruling preserves or trades** (L3), from `# SECTION C-LAW`.

The remaining questions (the recommendation itself, what outside practice says about self-healing /
self-evolving loop coupling, gate semantics, config ownership) are open to the web with a URL and a
read date, and are advisory — the pack is the evidence of record.