# C-ASK — the question this round asks

**Is the sequencing in the subject's own plan the right one, and if not, what is the smallest ordered
set of changes that most improves the agentic experience?**

The plan under review is `docs/design/2026-11-19-outline-plan-remaining-gaps.md` §13, carried in
full at `# SECTION B-STATE`. It sorts the remaining work into three classes and argues an order.

The reviewer is asked to attack the order, not to restate it. Concretely:

1. **Which row is mis-ranked?** The plan puts "reconcile the register" first on the grounds that eight
   phantom rows distort every later estimate. Is that the highest-value first move, or is it
   bookkeeping that delays the thing that matters?
2. **Is "make L4 real" the right first engineering change?** The previous reviewer said it was the
   single change that most improves the agentic experience. This round asks whether that is correct
   *given* the rest of the plan, or whether something else dominates it.
3. **Where is the upgrade's actual critical path?** Not the dependency order the plan asserts, but
   the order in which a change makes later changes cheaper or more expensive.
4. **What is the plan structurally unable to see?** The previous round listed five classes of problem
   a staged batch graph cannot observe. Which of those does the *upgrade plan itself* also fail to
   see?

## What the reviewer must not do

- **Do not assume the two drives should be armed.** `[cadence] evolution_intake_every_min` is `0` by
  design and the Chair has not ruled on the edge's routing. A recommendation to "turn it on" is an
  answer to a question this round did not ask.
- **Do not treat a figure without an evidence class as ground truth.** Every figure in
  `# SECTION E-EVIDENCE` carries a class and an owner path. A figure whose class is `[PRIOR]` was
  measured before this round and may have moved.
- **Do not fill a gap from plausibility.** If the pack does not contain what a claim needs, say "not
  in evidence".

## The output wanted

A ranked list, longest lever first, where each item names:

- **the change**, in one sentence a maintainer could act on;
- **what it unblocks** — which other rows become cheaper, or which stop being guesswork;
- **its cost**, including what it makes slower;
- **what it does not fix** — the previous round was explicit about this and it was the useful part;
- **what would falsify it** — the measurement that would prove the item was the wrong priority.

An item with no falsifier is an opinion, and the reviewer should say so.