# ASK — the decision that is open, and who owns it

## The question

**Is this architecture correctly built — not merely fully built?**

The seven specified items are implemented, and an audit has already closed nine of ten defects it
found in the result. The question this round asks is not "is anything missing" (a checklist question,
already answered) and not "does the code work" (settled by the suites). It is whether the *shape* is
right: whether the mechanisms the design names actually compose into the two drives the design says
they are, or whether they are seven correct parts that do not add up to the whole.

## What "correctly built" means here, so the reviewer can disagree with it precisely

1. **The two drives are distinguishable in the code, not only in the prose.** Agape (integrity:
   audit, quarantine, supersede, expire, prune, repair) and Eros (evolution: vary, assay, graft,
   promote, rollback) should be separable by what a mechanism reads and writes, not by which document
   describes it.
2. **The arbiter is the only place a trade is made.** The design withdraws the plasticity cap and
   replaces it with an arbiter over four readings (repair load, integrity debt, exploration rate,
   exploration debt). If any other component makes that trade implicitly, the arbiter is decorative.
3. **The measurement is honest about its own gaps.** Several measures report `null` with a reason
   rather than a number. That is deliberate. The question is whether the set of nulls is the *right*
   set — whether something is reported as measured that is in fact a proxy.
4. **Every autonomous act has a reversal that has been executed, not merely described.** This is the
   property two of the ten findings broke.
5. **The whole is operable by one operator.** The design's own constraint is that the Chair
   architectures and the system then runs itself.

## What is NOT being asked

- Whether the code is clean, fast, or idiomatic. Another audit did that.
- Whether any specific number is right. Each is settled by the artefact named beside it.
- Whether to keep or abandon the approach. The approach is ratified.

## Who owns the answer

The operator (the Chair). The reviewer's output is a set of findings the operator adopts, rejects, or
files; it is not itself a decision.

## The one thing that would make this round worthless

A review that paraphrases the design records back. The prompt says so explicitly: the pack's claims
are claims to audit, and "not in evidence" is an admissible answer to every question.
