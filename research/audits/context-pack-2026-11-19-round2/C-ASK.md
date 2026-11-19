# ASK — the decision open, and who owns it

One owner: the operator (the Chair). The round does not make the decision; it prices it.

## The question

**Is the Holon architecture architected, or accumulated?**

Concretely: does the design's own claim survive contact with the code? The claim is that Holon is
a *two-stack, one-writer, kernel-only* organisation runtime whose rules are **enforced by gates
that cannot be silently bypassed**, not a script with organoleptic ambition.

## What "effectively architected" means here — so the reviewer can disagree precisely

1. **The layers hold.** `core/` (enumerations, contracts, db) ← `execution/` (work graph, org,
   kernel) ← `capabilities/` (memory, kb, context, skills, decisions) ← `integrity/` (lint,
   doctor, backup) ← `cli.py`/`mcp.py`. If the code imports against that direction, the claim
   fails.
2. **State ownership is one-writer per store, everywhere.** `Work` writes `work.db`; `Memory`
   writes `memory.db`; `kb/` has its own writer; the audit trail is the hash-chained event log.
   A new capability reaching into another's store is the failure mode the design names.
3. **The gates are load-bearing, not decoration.** Every enumeration is a `vocab.py` member;
   every status change goes through `Work._set`; every command is actor-class asserted. Are they
   actually closed?
4. **The trust boundary is honest about being off by default**, and the tooling tells the truth
   about what it measures (`doctor` vs `lint` are split by purpose; read-only has labelled
   caches).
5. **The review test is fit for purpose.** The repo's claim "the tests are the specification"
   — is that true of *this* system's actual failure modes, or is it true of the easy ones?
6. **The boundaries the design refuses are real.** Two stacks, never one (this repository is A;
   the Hermes/Paperclip/organisism runtime is B). A reviewer must not import A's problems into B
   or vice versa.

## Non-goals

- Not "is the product the right product" — product judgement stays with the Chair.
- Not a line-review of any file; the pack carries a census, not 14k lines of code.
- Not "judge the 2026-11-18 repair programme's deliverables" — its own red-team closed them.

## What would change the answer

If the reviewer finds the architecture *accumulated* — i.e., the layers and one-writer invariants
are one aspiration the code approximates but the gates do not actually hold — say so and name the
smallest set of changes that would make them load-bearing.
