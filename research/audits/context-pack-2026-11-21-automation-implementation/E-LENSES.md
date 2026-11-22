# E-LENSES — what each answer must produce

**L1 — Cite the line.** A verdict without a line number is a preference. Every claim below must name
the function it rests on, so it can be checked against the slice rather than taken on trust.

**L2 — Trace one value end to end.** Pick a single failure — a script exiting non-zero — and follow
it: where it is recorded, which class it gets, which boundary, which disposition, which gate row,
what the operator sees, and how it gets out. If any hop is missing, that is the finding.

**L3 — Separate "not covered" from "wrong".** A behaviour no test asserts may be correct. Say which
it is. "The tests do not cover X" is only useful with a statement of what X does in production.

**L4 — Price the common path.** 392 dispatches succeeded all-time against 17,334 refused. Whatever
you recommend must not make the successful path slower or more fragile. Say what it costs.

**L5 — Judge against the Chair's rulings, not against your priors.** R1–R7 in A-STATE are settled.
A recommendation that contradicts one of them is a finding about the ruling, not the code — say so
explicitly if that is what you mean.

# Output contract

Five numbered sections, one per question in D-ASK, then a sixth: **the three highest-value things
this implementation still gets wrong**, ranked, each with the observation that would settle it.

Treat the pack's claims as **CLAIMS TO AUDIT, not as ground truth**. Where a claim is unsupported by
the artefacts, say so and say what evidence is missing — "not in evidence" is a valid and useful
answer.

Answer only from the pack. Every question here turns on this repository's own code and measurements;
an answer from outside would audit a system you were not sent. If you need a fact the pack does not
carry, name the fact and say what it would change.