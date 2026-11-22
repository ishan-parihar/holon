# REVIEWER PROMPT — red-team the automation architecture before it is armed

You are auditing a system you have never seen. **The pack is all you have.** Treat every claim in it
as a **claim to audit, not as ground truth**. Where the pack says a law is enforced, ask what enforces
it and whether that enforcement ever runs. Where it gives a number, ask what population and basis it
rests on. **If the pack does not carry the evidence for something, say "not in evidence"** — do not
fill the gap from plausibility, and do not argue from a different system.

The subject is the **Holon kernel's automation architecture**: an agentic-organisation runtime whose
work graph runs research → shape → plan → approve → execute → verify → retro, driven by a heartbeat
that fires two scheduling tiers, an isolation boundary that fences agent bodies, a telemetry layer
that records why a run failed, post-execution audits (verification, rubric judge, lane breach),
post-pipeline audits (department retro, playbook refinement, evolution intake), self-healing loops
(doctor, incidents, backups, lease sweep) and a self-evolution branch (Differentia, Assay, promotion
gates). If your reply turns out to be about job outreach, a résumé, a trading system or any venture
runtime, you are auditing a different subject — **say so plainly and stop.**

## What I want: an exhaustive red team, not a review

The operator is about to **jump-start system-wide automation** and wants a green light or a fix list.
Answer `# SECTION B-ASK` in order, Q1 to Q7. For every finding:

- name the pack section or `# FILE:` line it rests on;
- give the figure's **population and basis** where one is used, or say it is missing;
- give a **falsifier** — the observation that would show the finding wrong;
- separate three verdicts and never merge the first two: **your finding, verified against the pack**;
  **my finding, prompted by yours**; **unknown / not in evidence**.

## The five things I most expect you to attack

1. **Q3 is the round's centre.** The tick's only ready-stage sweep is `lane='script'`; an agent-lane
   ready stage is reachable only when a schedule row names that employee and that stage, while
   `docs/CONTRACT.md` §1 reads as a general claim. Attack the framing: is that a defect, a design, or
   a documentation defect — and **which of the existing guards would break** if the sweep were added?
2. **Q5's telemetry.** A schedule that skips every firing records nothing and leaves `failure_streak`
   at 0; a script step beginning with a shell builtin (`cd`) is refused by `shutil.which`; a recurring
   schedule's dead command turns the row off. Which of those leaves **no durable trace at all**?
3. **Q4's seams.** The pack claims the vocabulary seam is the strongest because generated artefacts
   cannot disagree with their source. Test that claim, and name a seam the pack does not list.
4. **Q2's redundancy.** A doctor `run()` of 1,070 lines carrying 88 checks; a step DAG whose steps
   are never resolution-checked while the single `command` is. Say for each whether the second copy
   is **protective or parasitic** before proposing a merge.
5. **Q6's off-by-default evolution.** `evolution_intake_every_min` is 0 and `evolution_retry_days`
   is 0. Is that a ratchet with no pawl, or correct for one operator on one machine?

## The framing constraint, stated once and binding

**Do not recommend disarming, deleting, deferring or shrinking a capability** as the answer to an
integration gap — the plasticity budget is withdrawn by operator ruling, and a gap closed by removing
a capability is refused by definition rather than weighed. Likewise: **no second writer** for any
database (law 3), **no edited applied migration** (law 6), and **no borrowing from the operator's
other runtime** (law 10) — the pack's `[NOT-IN-EVIDENCE]` denominator is unproducible from this
repository, and that is a fact to work with, not a gap to close by cross-reading another system.

**The pack is at `783a5b4` with 51 dirty or untracked paths, and `holon doctor` reports `code.dirty`
as an error** — the heartbeat timer imports the working tree, so uncommitted code is live. Treat that
as a fact about the system, not as a reason to discount every figure.

## Your synthesis is what I want, not a verdict

For Q7, rank every condition that must hold before automation is armed by
**cost-of-being-wrong × difficulty-of-undo**, name the **cheapest falsifier** for each, and end with
the single finding that would change the system's behaviour most per hour spent. An item with no
falsifier is an opinion — say so.

Begin with the single most important thing you found, in two sentences. Do not rewrite the pack and
do not propose a new architecture: find what is wrong, weak, or unproven in **this** one.