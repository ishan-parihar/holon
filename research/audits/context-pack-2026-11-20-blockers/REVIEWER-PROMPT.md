# REVIEWER PROMPT — nine rulings blocking the Holon kernel's upgrade

You are advising on a system you have never seen, using a pack that is all you have. You are asked for
**recommendations on nine open decisions**, not for an audit — though you should audit the pack's claims
on the way, because several of them have been wrong before.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where it says a law is enforced,
ask what enforces it. Where it gives a figure, ask what population and basis it rests on. If the pack
does not contain what a claim needs, say **"not in evidence"** — that is a complete answer, not a
failure.

**The subject is the Holon kernel (stack A):** an agentic-organisation runtime with a staged work graph
(`research → shape → plan → approve → execute → verify → retro → repair`), a Chair above it, ten laws in
`AGENTS.md`, and modules in `holon/core/`, `holon/execution/`, `holon/capabilities/`,
`holon/integrity/`. If your reply is about a life-sciences canon, a browser stack, a trading system, or
any component not named in `# SECTION E-ANALYSIS`, **it is about the wrong subject — say so and stop.**

## The output contract — follow it exactly

For **each** row of `# SECTION B-RULINGS`, produce four things:

1. **Recommendation** — one of that row's options (named by letter), or a named alternative with its claim.
2. **Reasoning** — which facts in the pack carry it, cited by anchor (`# SECTION …`).
3. **Reasoning gap** — what the pack does not settle, and **the one measurement that would settle it**.
   If your recommendation rests on an `[UNCONFIRMED]` row, say so plainly: the operator needs to know
   which of these answers is a preference rather than a finding.
4. **Confidence** — high / medium / low, and what would move it.

**Two sentences make this contract real:**

- A row you answer *"not in evidence — here is what would settle it"* is a **complete answer**.
- A row you answer with a confident recommendation the pack cannot support is a **defect in your reply**.

## Then rank, do not just answer

After the nine rows, rank them by **cost-of-being-wrong × difficulty-of-undo** (lens L1), and name the
three that matter most with the reason. A reply that treats nine rulings as equal has not advised anyone:
reversible decisions can be deferred indefinitely, irreversible ones cannot, and that ordering *is* the
advice.

## The request's own test

The request behind this round asks for the bottlenecks, redundancies, fragmentations and integration gaps
to be closed "holistically". Treat that as a test, not a slogan: for every recommendation, name **which
defect class it reduces and which it adds** (lens L3). A change that removes a bottleneck by adding a
seam is a trade, and the operator should see the trade.

## What the pack alone must settle, and what it need not

- **The pack alone must settle:** every ruling's recommendation, and whether the reasoning rests on a
  measured figure or an `[UNCONFIRMED]` one.
- **You may draw on outside sources** for general engineering practice — but every outside claim must
  carry its URL, the date you read it, and the marker `[FROM WEB]`, so the operator can weigh it apart
  from the pack's evidence. Do not let a searchable question stand in for a question about this system.

## Two things to be careful about

- **Two claims in the pack's own delta section contradict an earlier round.** `# SECTION A-DELTA` D1
  names them. Check whether the correction is right; if you think the correction is wrong, say so with
  the evidence.
- **The figures have been wrong before.** Lens L7 asks you to pick one figure from
  `# SECTION D-EVIDENCE`, recompute it from the pack alone, and say whether it holds.

## Output shape

1. The nine rulings, each with the four required parts.
2. The ranking, with the top three named.
3. One short closing section: **what you would do first if this were your system**, and why that over
   the ruling you ranked above it.