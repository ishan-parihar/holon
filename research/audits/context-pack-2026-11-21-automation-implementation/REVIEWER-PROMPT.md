# Reviewer prompt — does the implementation honour the recommendation?

You are reviewing an **implementation against its own design recommendation**. A previous round of
this review recommended a design for a failure-handling and autonomy subsystem. Five pieces of code
have since been written. Your job is to say whether the code does what the recommendation said, and
where it does not, what the consequence is.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** B-EVIDENCE states what the
implementation changed and what the live estate looks like; check it against the code slices in
F1–F9 rather than accepting it. Where a claim is unsupported by the artefacts, say so plainly —
**"not in evidence" is a valid and useful answer**, and a claim the pack makes that the code does
not support is exactly what this round exists to find.

The Chair's seven rulings (A-STATE, R1–R7) are **settled**. A recommendation that contradicts one of
them is a finding about the ruling, not about the code — say so explicitly if that is what you mean.

## The five questions

**Q1 — Does the breaker key on what actually fails?** The recommendation was to key on the SUBJECT,
because recurring work gets a new `parent_id` on every firing and a work-keyed counter therefore
resets forever. Trace whether every task shape reaches the right subject, and what happens to a
dispatch that fails before it claims work.

**Q2 — Does the phase-boundary classification cover the estate?** The claim is that a boundary is
populated on 100% of attempts while `failure_class` is NULL or `unknown` on 80%. Check that claim
against the code: which callers pass which boundary, and what happens to failures arriving with none.
There are **362 NULL and 253 `unknown`** failures already in the database — say whether anything
reclassifies them or whether they are permanently outside the scheme.

**Q3 — Is the ceiling disarm complete, and is it safe?** `unlimited()` short-circuits the three
department ceilings and the per-tick spawn bound. Look for a ceiling the switch does not reach, and
for a state where budgets are disarmed but something else still blocks work with nothing explaining
why.

**Q4 — Can an automation still get permanently stuck?** There is a release path (a passing `check_id`,
or a Chair release into one probe run). Name a sequence of events that leaves a subject gated with
**no** operator-visible way out. Consider the operator who is asleep, the `check_id` that never
passes, a gate whose stage is not `execute`, and a gate row whose work has been deleted.

**Q5 — What does this still get wrong that its own tests cannot see?** The suite is green and every
mutation tested has been caught. The live estate has **296 ready stages, 217 open works**, and a
refusal profile dominated by backoff. Name the three highest-value things that would still be wrong
after a full test pass, and for each, the observation that would settle it. A finding of the form
"the tests do not cover X" is only useful if you also say what X does in production.

## What to return

Five numbered sections, one per question: **verdict** (faithful / diverges / defective), **the line
it rests on**, **the consequence**, **what would change your mind**. Then a sixth section: **the three
highest-value things this implementation still gets wrong**, ranked, each with the observation that
would settle it.

Answer only from the pack. Every question turns on this repository's own code and measurements; an
answer from outside would audit a system you were not sent. If you need a fact the pack does not
carry, name the fact and say what it would change.

One thing worth your attention, offered as evidence rather than as a conclusion: the live estate
shows **173 refusals today against 4 dispatches**, with **112 of those refusals naming backoff** and
**zero runs completing**. If the implementation is working as designed, that is the design working.
If it is not, that is the finding. The pack gives you both the code and the numbers to decide which.