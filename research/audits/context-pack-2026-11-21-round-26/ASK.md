# What this round asks

The Holon automation re-architecture is 25 rounds in. Five objectives are implemented, the tree is
green (239 tests, 0 lint errors). Two config flags are the Chair's to set; everything else is code.

The question: **what is still wrong that I cannot see from inside the loop?**

## The pattern I keep finding, and whether it is still present

Rounds 12 through 25 each found one of two shapes:

1. **A reader that consults the wrong population.** The sweep excluded `'unknown'` (12), the
   incident dedupe filtered `stage IS NULL` so it saw half the estate (13), the lifecycle rule
   queried `state_of("operation", work["id"])` when an operation is keyed by `sch_…` (19), and the
   automation-state resolver governed one of three populations (20).

2. **A rule that was documented and never implemented.** `check_id` was printed by the CLI and
   written by nothing (17), the Chair-only flip required a dossier in prose and nothing enforced it
   (16), `_retired_automations()` was defined and never called (14), and the dispatch-boundary hook
   existed in the breaker and was wired nowhere (11).

Both shapes are about **the distance between what a mechanism says and what it does**. Is that
distance still there? Where?

## Four specific things I cannot check from here

- **The breaker's budgets.** Four modes with per-mode retry budgets: `agent` 4, `operational` 1,
  `efficacy` 1, `rubric` 2. A budget of 1 means the *second* failure gates. On a real estate where a
  dependency flaps for ten minutes, is `operational: 1` going to gate a healthy automation and stop
  work it should be doing? Is any budget wrong in a way that makes the breaker either useless or
  over-eager?

- **Whether `testing` now means anything.** The lifecycle state now forces full verification, so a
  `testing` automation never has its verification sampled out. Is that a *meaningful* difference
  from `production`, or is the flip still cosmetic? What would make it real?

- **The first tick after the Chair sets both flags.** The live instance has run with
  `unlimited=false` and `breaker_enabled=false` for its whole life. The moment both flip: ceilings
  disarm, the breaker starts gating on phase boundaries, and 125 lifecycle rows sit at `testing`.
  What breaks first?

- **What the ledger's own shape hides.** Every row names a guard test and `ref.guard` checks it.
  Is there a class of defect this ledger cannot express — one where the test passes and the defect
  is real?
