# G-LENSES — instruments, each required to name one finding

A lens earns nothing by being named. Each one below forces a move, and the move is the finding.

**L1 — Delete test.** Take each law in `# SECTION D-LAW` and delete it. What breaks that nothing else
catches? A law whose deletion changes no behaviour is prose. The prior round ran this and reported
that Law 9's deletion changed nothing observable — test that claim against this pack, do not inherit
it.

**L2 — Single source.** For every property enforced in two places (a schema and a doc, a key and its
description, a status and its chain event), name the place that would drift silently. A property with
two enforcers has one that is decoration.

**L3 — Queue depth.** For each single point of serialisation in `# SECTION F-ANALYSIS`, name what
queues behind it and what the queue's depth would be at ten times the current load. A bottleneck with
no queue behind it is a design choice; one with an unbounded queue is an outage.

**L4 — Real artifact.** For each seam in `# SECTION F-ANALYSIS`, name the test that crosses it with
the other side's actual bytes — not a stub, not a fixture that imitates the far side. If no such test
exists, the seam is unproven and every claim resting on it is `[UNCONFIRMED]`.

**L5 — Smallest reversible step.** For each proposed change, name the smallest version of it that
would still teach you something if it failed. A change that cannot be done small is a change whose
cost is being understated.

**L6 — Population check.** Every count in `# SECTION E-EVIDENCE` names its population. Ask whether
the population is the one the argument needs: "21 modules" is a file count, not a coupling count;
"10 laws" is a list length, not an enforcement count. Where a count is being asked to carry an
argument it cannot carry, say which argument.

**L7 — The absent mechanism.** Name one thing the plan schedules no work for and no measurement of,
which would still be true in a year. The prior round's answer was the merge/split/delete mechanism for
units. Find a different one, or verify that one against `# SECTION B-STATE`.