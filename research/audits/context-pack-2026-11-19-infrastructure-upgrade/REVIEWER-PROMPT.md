# REVIEWER PROMPT — sequencing the Holon kernel's infrastructural upgrade

You are auditing a system you have never seen, and a plan for changing it. The pack is all you have.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where the pack says a law is
enforced, ask what enforces it and whether that enforcement ever runs. Where it gives a number, ask
what population and basis it rests on. If the pack does not contain the evidence for something, say
"not in evidence" — do not fill the gap from plausibility.

**The subject is the Holon kernel (stack A)**: an agentic-organisation runtime with a work graph
(research → shape → plan → approve → execute → verify → retro), a Chair above it, and ten laws in
`AGENTS.md` enforced by `holon lint`. Its layers are `holon/core/`, `holon/execution/`,
`holon/capabilities/`, `holon/integrity/`. If your reply is about a job-outreach pipeline, a trading
system, a browser stack, or any component not named in `# SECTION F-ANALYSIS`, it is about the wrong
system — say so and stop.

**On "job-outreach"**: that phrase names a *tenant* of this runtime, not the runtime. A department
that runs a job-search pipeline is one organisation's use of the kernel; the kernel is what this round
is about. If a finding only holds for one department's pipeline, mark it as a tenant finding rather
than a kernel finding — the distinction decides whether it belongs in this upgrade at all.

**This round is about SEQUENCE, not about architecture in the abstract.** A previous round audited
the architecture and produced findings. This round asks whether the plan's ORDER is right. Your
output is a ranking, not a survey.

## What the pack contains

- `# SECTION A-DELTA` — what changed since the previous round, including **two figures the previous
  pack carried as `[LIVE]` that re-derivation falsified** (it said 11 modules where there are 21; it
  said five laws in one place and eleven in another where there are 10).
- `# SECTION B-STATE` — the plan under review, verbatim: three classes of work, the rows, and its
  own argument for the order.
- `# SECTION E-EVIDENCE` — every figure with a class (`[LIVE]`, `[CERT]`, `[PRIOR]`, `[UNCONFIRMED]`),
  a population, a basis and an owner path.
- `# SECTION F-ANALYSIS` — the shape: the layers and their measured direction, five single points of
  serialisation, the seam inventory, and what the plan schedules no work for.

## The four questions, in priority order

1. **Which row in `# SECTION B-STATE` is mis-ranked, and on what evidence?** The plan puts
   "reconcile the register" first, arguing that eight phantom rows distort every later estimate. It
   puts a cross-seam test second. Attack the order: name the row that should move, and say what it is
   currently blocking by being where it is.

2. **Is "make the cross-seam test real" the highest-value engineering change?** The previous reviewer
   called it the single change that most improves the agentic experience, because static lint plus
   stubbed tests produce false-green confidence. `# SECTION F-ANALYSIS` F4 lists eight seams and
   which of them have a test that crosses with the other side's real bytes. Two have none. Is that
   the dominant problem, or is something else — the single-writer chain, the absent merge/split
   mechanism, the prose drift — bigger?

3. **Where is the actual critical path?** Not the dependency order the plan asserts, but the order in
   which a change makes later changes cheaper. A change that makes three later rows cheaper outranks
   one that unblocks a single row, even if the plan lists it second.

4. **What can neither the plan nor the previous round see?** The previous round listed five classes
   of problem a staged batch graph cannot observe. Find one the *upgrade plan itself* also fails to
   see — a thing that will still be unmeasured a year after this plan is executed.

## Rules for your reply

- **Every figure you cite must come from `# SECTION E-EVIDENCE`** and keep its class. A figure with
  no class is an assumption: label it one.
- **For each item you rank, give its falsifier** — the measurement that would prove it was the wrong
  priority. An item without one is an opinion; say so.
- **Say what each item does not fix.** The previous round did this and it was the useful part.
- **Do not recommend arming the evolution drive.** `[cadence] evolution_intake_every_min` is `0` by
  design and the edge's routing is an open decision the pack does not contain. If your answer depends
  on it, say that the answer is conditional and stop there.
- **Cite by anchor**: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`.
- **The pack's figures have been wrong before.** If a number in `# SECTION E-EVIDENCE` looks
  inconsistent with another, say which and re-derive what you can from the pack alone.

## What to produce

A ranked list, longest lever first. For each: the change in one sentence a maintainer could act on;
what it unblocks; its cost, including what it makes slower; what it does not fix; and its falsifier.

Then one short section: **the one thing you would do first if it were your system**, and why that
over the item you ranked above it.