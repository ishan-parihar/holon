# B-ASK — the question this round asks

**Is this architecture built for an optimal agentic experience — or is it a correct
collection of parts whose integration cost grows with every part added?**

The operator's framing, in their words: find the *bottlenecks, redundancies,
fragmentations and integration gaps* that an upgrade should remove.

The kernel has 32 units, 64 services, 15 scheduled loops, and a five-laws constitution
enforced by `holon lint`. Every one of those is defensible alone. The question is whether
they compose, or whether each new mechanism adds a seam that a later mechanism must
reconcile.

Specifically open:

1. **Fragmentation.** `holon/execution/` holds eleven modules; `holon/capabilities/`
   holds five; `holon/integrity/` four. Which of those boundaries is a real seam and
   which is a directory that grew?
2. **Redundancy.** Laws 1–11 are enforced by `holon lint`, `holon doctor` and the tests.
   Where do two mechanisms enforce the same property, so a change must be made twice?
3. **Integration gaps.** The kernel's own docs say a law binds to a mechanism "in the
   INTENT and BYLAWS tables". Which laws have a mechanism that exists but is never run?
4. **Bottlenecks.** One Chair key, one agent UID, one broker. What serialises that should
   not?
