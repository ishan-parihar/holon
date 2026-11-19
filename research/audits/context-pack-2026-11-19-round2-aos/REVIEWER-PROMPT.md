# Reviewer prompt — round 1, 2026-11-19

You are auditing a system you have never seen. Everything you know about it is in the attached pack.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** The pack was written by the
people who built the system. Where it says something works, your job is to decide whether the
artefacts in the pack actually show that. Where the artefacts do not settle a question, the correct
answer is **"not in evidence"** — that phrase is a valid and useful answer to every question below,
and a review that never uses it has not audited anything.

## What the subject is

An "agentic operating system": a Python kernel that keeps a work graph in SQLite, wakes agent
processes when a stage of work is ready, and runs fifteen feedback loops on a two-minute heartbeat.
Its distinguishing claim is that it has **two drives in tension** — one that preserves integrity
(audit, quarantine, expire, prune, repair) and one that explores (vary, assay, graft, promote,
rollback) — and that an *arbiter* over four measurements keeps them balanced without a hard cap on
either.

## The question

**Is this architecture correctly built — not merely fully built?**

The specification's seven items are all implemented. An audit has already found ten defects in the
result and closed nine. So "is anything missing" is settled, and "does the code work" is settled by
the suites. What is open is whether the *shape* is right: whether the mechanisms the design names
actually compose into two drives, or whether they are seven correct parts that do not add up to the
whole.

Take "correctly built" to mean, and attack each of these:

1. **The two drives are separable in code, not only in prose.** Can you tell Agape from Eros by what
   a mechanism reads and writes, without using the documents' own labels?
2. **The arbiter is the only place the trade is made.** The design withdraws a hard plasticity cap
   and replaces it with an arbiter over repair load, integrity debt, exploration rate and exploration
   debt. If any other component makes that trade implicitly, the arbiter is decorative.
3. **The measurements are honest about their gaps.** Several report `null` with a reason. Is the set
   of nulls the *right* set — is anything presented as measured actually a proxy?
4. **Every autonomous act has a reversal that has been executed, not merely described.** This
   property broke twice.
5. **One operator can run it unattended.** The design's own constraint: the operator sets it up, and
   it then runs itself.

## The lenses

Work through every lens in the pack's final section (they are numbered; take the count from the file,
not from this prompt -- a number written here is a number that drifts). Each must produce either one finding
naming a file and a behaviour, with the case that produces the wrong result, or an explicit "nothing
here". A lens that produces an opinion about the design's quality rather than a finding or a
clearance has failed — say so and move on.

## Figures

Every figure you rely on must come from the pack's EVIDENCE section, which names the script that
produces it. If you compute something yourself, show the arithmetic. If a figure's population, basis
or selection constraint is not stated in the pack, say that — a number without its basis is not
admissible.

## Which questions are pack-only, and which may use outside sources

**Pack-only** (settled by the artefacts; answer "not in evidence" if they are not): questions 1–5
above, every lens, and anything about whether the code has the shape claimed.

**Open to outside sources**: exactly one question — *does this architecture omit a mechanism that is
standard in comparable self-healing or self-evolving systems?* If you answer it from a search, give
the URL and the date you read it. A web-sourced finding without a URL is not admissible. Do not let
the licence to search widen the round into a general comparison.

## What to avoid

- Do not restate the design records. They are in the pack and you would be adding nothing.
- Do not propose a rewrite. Name the smallest change that would fix a defect you find.
- Do not be agreeable. A round that produces no finding and rejects nothing was wasted, and the pack
  says so about itself.

## Output shape

For each finding: one sentence naming the file and the behaviour, then the concrete case where it
produces a wrong result, then the smallest fix. Then a short list of what you checked and found
sound. Then, separately, anything you could not determine from the pack — and be specific about what
was missing.

If you conclude the architecture is correctly built, say so plainly and name the checks that justify
the claim. A clearance is a finding too.
