# E-LENSES — what each answer must produce

Each lens is an instrument, not a topic. A finding that does not come through one of these is not in
scope for this round.

**L1 — Implementability against the 80%.** For every proposed rule: what does it do on a run whose
`failure_class` is NULL or `unknown`? A rule with no answer for the commonest case is a rule that will
not be written. The proposal must state the behaviour, not imply it.

**L2 — Does the bound actually bound?** R3 removes ceilings and keeps backoff as the only brake. For
each mode, name the worst case: what sequence of events makes this automation consume unbounded
resources, and which line stops it. If the answer is "a human notices", the design has failed its own
success condition.

**L3 — Can the operator see it?** For each mode, what does a human see, where, and how long after it
starts? The estate already has a column (`failure_streak`) that reads zero over 22 missed windows; a
proposal that adds a new invisible counter has repeated that mistake with different spelling.

**L4 — What does it cost the normal case?** 389 dispatches succeeded all-time against 17,205 refused.
Whatever is proposed must not make the *successful* path slower, more fragile, or more likely to be
refused. Say what the common path pays.

**L5 — Does it survive the kernel's own laws?** Check each proposal against C-LAW: stdlib only, no
harness named, enumerations in `vocab.py`, schema changes as new migrations, tests first, a guard test
and a ledger row per defect.

**L6 — What would falsify the recommendation?** For each recommendation, name the observation that
would prove it wrong. A recommendation with no falsifier is a preference.

# Output contract

Answer in five numbered sections, one per question in D-ASK.

For each: **recommendation** (one paragraph, decidable), then **reasons** (what in A/B/C/D it rests
on, cited by section letter), then **what would prove it wrong**, then **what it costs the common
path**.

Then a sixth section: **the three highest-value things this design still gets wrong**, ranked, each
with the evidence that would settle it.

Treat the pack's claims as **CLAIMS TO AUDIT, not as ground truth**. Where a claim is unsupported by
the artefacts, say so and say what evidence is missing — "not in evidence" is a valid and useful
answer. Do not restate the proposal back in different words; the round is only worth sending if it
returns something the proposer did not already think.