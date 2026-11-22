# F — lenses, each required to name one finding

Apply these in any order. Each must produce **at least one named finding**; a lens that produces none
must say why.

**L1 — Trace one value end to end.** Pick any figure in `D-EVIDENCE`. Follow it from the line that
produces it to the line that acts on it. Name every point where the value is *available* and nothing
consumes it.

**L2 — Ask what an empty default does when it becomes non-empty.** The lint's own advisory says
"warnings nobody will read"; `key_var`'s default is `""`. Where else does an empty mean "ungoverned"
today and "governed" after a single operator edit?

**L3 — Separate the three verdicts.** For each of `E-OWNERSHIP`'s rows, say whether the finding is
*the content's owner's to fix*, *the kernel's*, or *not a finding at all*. Do not merge the first two.

**L4 — Read the gate against the tree, not the run.** `bind.config` is absent from pristine HEAD and
present in the working tree. Which other findings would disappear if the working tree were clean, and
what does that imply about using `--strict` on a tree with uncommitted peer work?

**L5 — Find the join with no caller.** Follow the drives' both directions. For each place a value is
written, name the reader. A write with no reader is a finding; a read with no writer is a stronger one.

**L6 — Measure the thing before recommending its replacement.** `doctor` was measured three times with
three answers. Which number in `D-EVIDENCE` would change a recommendation, and what is the cheapest
measurement that settles it?

**L7 — Name the falsifier.** For each recommendation, state what observation would show it wrong.
