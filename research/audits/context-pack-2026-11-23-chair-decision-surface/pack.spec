# CONTEXT PACK — 2026-11-23 — the Chair's decision surface, reviewed as ONE system
#
# Question: the kernel is measured and mostly green, but the goal's success condition is
# "zero human interventions with zero silent failures" and the estate reads
# `awaiting Chair 259, gated 8, stuck schedule 1`. Do the surfaces a human actually reads —
# status, digest, queues, lifecycle list, the incident generator, the telegram dashboard —
# tell ONE consistent story about what needs a decision and who can make it, and where does a
# reader get a WRONG cause, a stale remedy, or a count that names the wrong owner?

[A-ASK] the decision that is open, and the exact options measured
docs/design/2026-11-21-automation-rearchitecture.md "@## 5bi. Round 99..@EOF"

[B-STATE] what the instance believes about its own chokepoints, and what counts as a human
holon/execution/window.py "@WHAT COUNTS AS A HUMAN..@EOF"

[C-SURFACE] the three Chair surfaces and the derivation each uses — the premise that they agree
holon/cli.py "715,756"
holon/cli.py "764,800"
holon/cli.py "3709,3802"

[D-LIFECYCLE] the lifecycle's own surface, incl. what may be flipped and who flips it
holon/cli.py "2354,2400"

[E-GATES] what a gate is, when it opens without a check, and the only path out
holon/execution/breaker.py "@NO CHECK BOUND..@THE NAME MUST MATCH"

[F-EVIDENCE] the ledger of this session's verified findings, so a known defect is not re-found as new
docs/REGRESSION.md "609,631"

[G-LAW] the rules a proposal must survive
AGENTS.md "@## Laws (enforced by..@## Verify a change"
