# G-LENSES — four instruments, each required to name a finding

A lens that names nothing has not been applied. Each one below is a real method with a pass
condition, and the reviewer must report its result inside its own section, by name.

---

## L1 · The coverage lens — *what is the reachable share of the system?*

The measured fact: **198 registered commands, 93 agent tools, 8 slash commands on the phone (4.0%).**

Apply it to the whole surface, not to the four asks:

1. Enumerate every capability class the kernel exposes (not every verb — every *class*: read,
   write, intervene, configure, direct, introduce).
2. Against each, say which are on the phone, which are on the phone but crippled, and which are absent.
3. **The finding required:** name the class whose absence most blocks "run the organisation from
   the phone", and say whether it is absent because the phone lacks the feature or because the
   kernel lacks it.

---

## L2 · The seam lens — *where does a new feature have to touch this code?*

`F-ANALYSIS` named six signatures a thread model must enter (`_send`, `_edit`, `deliver`,
`poll_once`, `_callback`, `_second_tap`) and one dict key that must change
(`self.pending` from `int` to `tuple[int, int]`).

Apply it to each of the four asks:

1. List the functions a change must touch.
2. For each, ask: **is this function the right place, or is it now doing two jobs?** A signature
   that acquires a fifth keyword is the signal.
3. **The finding required:** name the one place this design is wrong in a way that adding the
   feature will not fix — a seam that should move before the feature goes through it.

---

## L3 · The contradiction lens — *what does this system say that its own evidence refutes?*

Measured contradictions in the pack, and the one that must be checked:

| claim | evidence |
|---|---|
| `doctor` says `telegram.buttons` = **error** | the adapter's heartbeat is 15 s old, 0 errors, live pid |
| `/help` says `/msg` answers a body | the routing card (`F-3`) answers with a menu instead |
| `metric` says `rubric_agreement` and `cost_per_verified_result` are `None` with `n=0` | they render as "free" and "in agreement" if shown without the denominator |
| `ASk-1` says "port the code directly" | the source is 91,674 LOC with a 505-line channel layer |

Apply it to the whole pack:

1. Find every place a claim and a measurement disagree.
2. **The finding required:** pick the contradiction that would cost the operator the most to
   discover from the phone, and say what the honest rendering of it is.

---

## L4 · The dependency lens — *which of the four asks, if answered, unblocks the rest?*

Four asks: **hermes port** (ASK-1), **topic model** (ASK-2), **direct answers** (ASK-3),
**trajectory dashboard** (ASK-4). They are not independent — several consume each other's output.

Apply the lens as a graph, not a list:

1. Draw the dependency: which ask consumes another's output?
2. Apply the **bottleneck test**: *which ask, if it is the wrong answer, invalidates the most work
   behind it?* (A cheap ask that blocks an expensive one is still first.)
3. **The finding required:** name the bottleneck and rank the remaining three behind it. Then
   state, separately, **the answer to ASK-1 that would make the cheapest build the wrong one** —
   because that is the single risk in this pack that cannot be re-derived later.

---

## What every lens must respect

- **Law 10 is load-bearing here.** `hermes-agent` sits under `agentic-harness`, the operator's
  Stack B. A finding that treats A's gap as B's to close — or B's artefact as A's evidence — has
  answered a question this repo does not ask.
- **Law 2 forbids the obvious fix to ASK-3.** A model inside `holon/` or inside this adapter is
  refused by name. If the instrument that would answer the operator's question cannot live there,
  the instrument has to move, not the law.
- **`--mode ro` is the evidence standard.** Every figure a reviewer accepts here must be
  re-derivable with `measure_pack.py`, against the same home and HEAD, or it is a claim.