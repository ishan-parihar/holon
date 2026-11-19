# REVIEWER PROMPT — the Holon kernel, agentic experience

You are auditing a system you have never seen. The pack is all you have.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where the pack says a
law is enforced, ask what enforces it and whether that enforcement ever runs. Where it
gives a number, ask what population and basis it rests on. If the pack does not contain
the evidence for something, say "not in evidence" — do not fill the gap from plausibility.

**The subject is the Holon kernel**: an agentic-organisation runtime with a work graph
(research → shape → plan → approve → execute → verify → retro), a Chair above it, 32 units
and 64 services, and eleven laws in `AGENTS.md` enforced by `holon lint`. Its modules are
`holon/core/`, `holon/execution/`, `holon/capabilities/`, `holon/integrity/`. If your
reply is about a job-outreach pipeline, a trading system, or any component not named in
this paragraph, you are auditing a different system — say so plainly and stop.

## What I want

The operator asks for the **bottlenecks, redundancies, fragmentations and integration
gaps** that an upgrade should remove, so the architecture serves an optimal agentic
experience. Answer in that frame.

**1. Bottlenecks.** L5 lists one Chair key, one agent UID, one broker, one heartbeat. For
each, say what queues behind it and whether the queue is load or design. Then name a
bottleneck the pack does not list.

**2. Redundancies.** The pack says generation prevents drift where it is used (schemas are
generated from the contract). L1 asks what else should be generated and is not. Name every
place two mechanisms enforce one property, so a change must be made twice.

**3. Fragmentation.** L7 asks what would tell you a unit should be merged, split or
deleted. Answer it, and say whether the eleven modules of `holon/execution/` are one
module split eleven ways or eleven that should be four. The pack has directory counts, not
a dependency graph — if the answer needs one, say so and name what to measure.

**4. Integration gaps.** The pack claims the strongest seam is the vocabulary seam,
because generated artefacts cannot disagree with their source. Test that claim: name a seam
where two sides can disagree and nothing fails. L4's rule is that an interface is done only
when one test crosses it with the other side's real artifact — name an interface whose
tests stub the far side.

**5. The upgrade question.** If you could remove one mechanism, merge two, or add one
check, which single change most improves the agentic experience? Name it, name what it
costs, and say what it does not fix.

**6. What is structurally invisible.** This is a batch runtime with a Chair in the loop.
What class of problem does that shape not see at all?

## Rules for your reply

- Every finding names the pack section it rests on.
- Every figure you use carries its population and basis, or you say it is missing.
- Separate three verdicts and never merge the first two: **your finding, verified against
  the pack**; **my finding, prompted by yours**; **unknown / not in evidence**.
- **Questions 1, 3, 5 and 6 are pack-only.** They are settled by the artefacts, and "not
  in evidence" is a correct answer. Questions 2 and 4 may draw on outside sources about
  agent runtime and software architecture — and every web-sourced finding must arrive with
  its URL and the date you read it, and say which findings came from a search rather than
  from the pack.
- L1–L7 are instruments, not vocabulary. Naming one earns nothing; the move it forces is
  the finding.

Do not rewrite the pack. Do not propose a new architecture. Find what is wrong, weak or
unproven in this one.

Begin with the single most important thing you found, in two sentences.
