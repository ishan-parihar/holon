# Reviewer brief — the Chair's decision surface

You have NO session history. The pack is the whole of what you know. Audit the SYSTEM, not my
prose: where a claim and the code disagree, the code is the evidence.

## The system

`holon` is a stdlib-only Python kernel for an "organization runtime": work nodes move through
stages (plan → approve → execute → verify → retro), employees hold roles and a numeric APPROVAL
AUTHORITY (grade), and a breaker stops subjects that keep failing. The goal this pack serves is:
"every automation operationalizes itself without regressions" — five clauses, and a success
condition of **zero human interventions with zero silent failures**, measured over an unattended
window.

The live estate currently reads: `awaiting Chair 259, gated 8, incidents 98, stuck schedules 1,
unexplained refusals 0`. Every clause has been measured green this session (see F-EVIDENCE).

## What I want from you

**The remaining blocker is `awaiting Chair 259`** — 182 at grade 2 and 77 at grade 3, against
approval authority that only the Chair holds (employees hold grade 1 or none). Section A-ASK
records the four candidate decisions and what each would unblock. Do NOT re-derive that.

Instead, find what I have not:

1. **A surface that tells a reader the wrong thing.** This session fixed three already —
   `digest` said "nothing needs you" while 259 decisions waited; `queues` said "254 waiting on the
   Chair" when 252 were the Chair's and 2 belonged to employees; `lifecycle.coverage` appended
   "declare them" advice to a line about proved dossiers when 0 were undeclared. Look for the
   FOURTH, in `status`, `incident`, `lifecycle list`, the telegram dashboard renderer, `doctor`,
   or any other surface the pack shows or names.
2. **A count, gate or state that can never change** — a flag written once and never revisited, a
   detector whose condition cannot fire, a remedy no mechanism performs. E-GATES is the sharpest
   place to look: 8 gates are open and NONE has a `check_id`, so only the Chair's `release()`
   clears them. Is that right, or is a gate with no bound check a gate that can never legitimately
   close?
3. **A decision that is presented as the Chair's but is actually derivable** — i.e. the kernel
   could compute the answer and the queue exists only because nothing asks. Say plainly if you
   think `autonomy.mode = delegated` is wrong, and why.
4. **Anything in the five clauses that the pack shows is NOT actually met**, with the line that
   proves it.

## How to answer

- Cite the SECTION and the line or symbol you mean (`# C-SURFACE`, `cmd_queues`). A finding
  without a location is not a finding.
- Label each: **CONFIRMED** (the pack shows it) or **PLAUSIBLE** (needs the tree to check).
- Rank by what it costs the success condition, worst first.
- If a section's premise is sound and I am wrong to worry, say that too — a round that only
  confirms is still worth the read, and I would rather know which of my worries to drop.
- Do not propose a mechanism the pack's own LAW section forbids, and do not re-open a decision
  the pack records as already taken.
