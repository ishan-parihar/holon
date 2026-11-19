# LENSES — the instruments, each required to name one finding

These are the auditor's instruments, not the subject's claims. Each lens must produce either one
finding the subject's own words cannot express, or an explicit "nothing here".

**L1 — Read every measure for what it would say if the number were wrong.** A reading that cannot
name its own failure mode is a decoration. For each of the four balance measures: what observation
would make it move, and would anything notice?

**L2 — Follow one autonomous act from trigger to reversal, end to end.** Pick a loop, read what it
writes, and read the code that would undo it. Ask whether the undo has ever been executed in
production rather than merely written.

**L3 — Find the arbiter.** The design withdraws a plasticity cap and replaces it with an arbiter over
four readings. Locate the code that shifts between the two floors. If it does not exist, say so and
name what makes the trade instead.

**L4 — Count the nulls.** The reading reports `null` with a reason where it cannot measure. For each
null: is the reason true, and is there a nearby number that is being passed off as the measurement?

**L5 — Separate what is declared from what is enforced.** The Record Manifest declares classes,
owners and fitness. The lint packs check some of it. For each declaration: is there a mechanism that
would notice if it were false?

**L6 — Look for the shape where a correct part is inert.** A mechanism that runs, reports, and
changes nothing is worse than a missing one, because the dashboard says it works. Two of the ten
findings were this shape.

**L7 — Ask what the operator would have to know to trust this unattended.** Not "is it correct" but
"is there anything here that would page someone at 3am, and is that the right set".

## Required output shape per lens

For each lens, one of:

- **Finding** — a sentence naming the file and the behaviour, then the case that produces the wrong
  result.
- **Nothing here** — one line saying what was checked and why it holds.

A lens that produces prose about the design's quality rather than a finding or a clearance is a
failed lens; say so.
