# Reviewer prompt — the automation re-architecture's open decisions

You are reviewing a design decision, not a piece of work in progress. Five decisions are open (D-ASK).
A proponent has written a proposal for each, with its reasons and the evidence that would prove it
wrong. Your job is to recommend — to say what should be built, not to approve what is proposed.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** A-STATE is the one exception: it
is the Chair's settled rulings, and the round is not asking you to re-open them. Everything in
B-EVIDENCE is a measurement with a named producer, and you should check it against the code slices in
F1–F6 rather than take it on trust. Where a claim is unsupported by the artefacts, say so plainly —
**"not in evidence" is a valid and useful answer**, and a proposal that rests on an unmeasured
assumption is exactly what this round exists to catch.

The kernel's own laws (C-LAW) are constraints on the answer, not background: stdlib only, no harness
named anywhere under `holon/`, enumerations in `vocab.py`, schema changes as new migration files, and
a guard test plus a ledger row for every defect a real run finds.

## What is being decided

**Q1 — the taxonomy.** Five failure modes (agent, operational, efficacy, rubric, unknown), each with a
different retry disposition. The reasoning is that R3 disarms the budget ceilings, so the breaker
becomes the only brake, and a breaker that cannot tell a broken environment from a wrong approach will
either spin forever or stop legitimate work.

**Q2 — the ladder.** Key the breaker on `(work, stage, mode)` instead of `(work, stage)`, with
different numbers per mode.

**Q3 — escalation.** Which modes may ever be silent. The operator's success condition is *zero silent
failures*, and the pack shows the estate already has a health column reading zero over 22 missed
windows.

**Q4 — re-arm.** What releases a gated failure: a repair signal rather than a clock.

**Q5 — the axis.** Whether the five-mode split is the right axis at all, given that `FAILURE_CLASSES`
names a *mechanism* and the modes name a *retry disposition*, and given that **568 of 711 failed runs
carry no usable class**. This is the question with the highest ceiling: if a different split catches
the unclassified majority, say so.

## The single fact that should shape your answer

B2: of 711 failed runs, **351 have no `failure_class` at all** and **217 say `unknown`**. Eighty per
cent of failures carry no usable mechanism. Any rule written against `runs.failure_class` is blind on
four cases in five. D-ASK flags this as Q1's falsifier, and it is the sharpest test of whether the
proposal is implementable. Do not answer Q1 without saying what your recommendation does when the
class is absent.

## What to return

Five numbered sections, one per question. For each: **recommendation** (one paragraph, decidable
enough to implement), **reasons** (citing the pack by section letter), **what would prove it wrong**,
and **what it costs the common path** — remember that 389 dispatches succeeded all-time against 17,205
refused, so whatever you recommend must not make the working path slower or more fragile.

Then a sixth section: **the three highest-value things this design still gets wrong**, ranked, each
with the observation that would settle it.

Answer only from the pack. Do not search the web — every question here turns on this repository's own
code and measurements, and an outside answer would audit a system you were not sent. If you find
yourself wanting a fact the pack does not carry, name the fact and say what it would change; that is
more useful than assuming it.