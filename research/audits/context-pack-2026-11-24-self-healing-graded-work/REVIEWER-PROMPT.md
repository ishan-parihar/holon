# Reviewer prompt — the self-healing loop, graded work, and gate re-arm

You are auditing a **single-user agentic OS** called Holon. The pack is the only thing you know
about it. Do not assume facts about it that the pack does not state.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** The pack was written by the
same agent that built the system under review. Where a claim is not supported by the artefacts
quoted, say so. Where you cannot settle a question from the pack, the correct answer is
**"not in evidence"** — not an inference.

Answer from the pack alone. Do not search the web; nothing here turns on outside facts.

## What you are reviewing

Four findings, each with a proposed fix, plus the corrections the author already made to their own
figures. The author's hypothesis is that **one structural cause produces all four symptoms**, and
that hypothesis is asserted rather than proven.

## Questions, in priority order

1. **Is the single-cause hypothesis right, or are these four independent faults?** If one cause,
   name it and say which of the four it explains *least* well. If more than one, separate them and
   say which fix is load-bearing for which symptom.

2. **For each of M1–M4, is the diagnosis correct on the evidence quoted?** Name any figure that
   does not support the conclusion drawn from it. Pay attention to M2's claim that
   `verified_in_class` is *structurally* unable to return non-zero for script-lane classes — the
   evidence is 537 done tasks and 0 execute outputs of any kind; say whether that establishes
   structural impossibility or only a current absence.

3. **Is each proposed fix sufficient, and is it the smallest one that holds?** In particular:
   - M1 re-routes incidents to `ops` and staffs it. Does anything in the pack suggest re-routing
     alone moves the blockage rather than removing it?
   - M4's order is fix M2 → re-grade → widen heads to G2. Is that order right, or does widening
     first prevent the re-grade from ever being evaluated honestly?
   - M3 proposes one probe per failure class, `permission` first. Is a probe script the right
     instrument, or is there something cheaper the pack already shows?

4. **What did the audit miss?** Name the gap the four findings do not cover. Look especially at
   what the pack reports as *settled* or *not a gap* — an accepted state is where a real defect
   hides best.

5. **Which single change buys the most, and what does it cost?** Rank M1–M4 by
   (impact ÷ risk) and say what the top item's failure mode is.

## Output contract

- One section per question, numbered as above.
- For every finding: **what the pack shows**, **what it does not show**, and a verdict of
  `SUPPORTED`, `PARTLY SUPPORTED`, or `NOT IN EVIDENCE`.
- Quote the artefact or figure you relied on. A verdict without a citation is not usable.
- If you disagree with a correction the author already made, say so and give the figure you would
  use instead.
