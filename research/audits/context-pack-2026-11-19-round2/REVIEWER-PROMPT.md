# Reviewer prompt — round 2, 2026-11-19, Hydrogen venue

You are auditing a system that is *inside* this repository. Everything you know about it is in
the attached pack. No other files exist for you.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where the artefacts do not
settle a question, the correct answer is **"not in evidence"** — a phrase that is a valid and
useful answer to every question below, and a review that never uses it has not audited anything.

## The subject, in one paragraph

Holon is a source distribution (the "kernel") that runs an organisation inside an instance
(`$HOLON_HOME`; SQLite + the Chair's key). One process at a time writes any database. Agents
are bodies: they run as their own Unix user, through a runner, reached by their harness. The
kernel's laws are enforced by tooling (`lint`, `doctor`), not by discipline. This is a
**single-operator, single-machine** system, not a cluster or a multi-tenant service.

## The pack-only questions (the pack alone settles these; do not answer them from the web)

1. **Does the dependency direction hold?** The layers are, from the top: `cli.py`/`mcp.py` →
   `execution/` → `core/` and `capabilities/`; `execution/` → `integrity/`. If you find an arrow
   in the wrong direction, name it. If the pack does not carry it, say `not in evidence`.
2. **Is the one-writer-per-store rule enforced, or only asserted?** Which mechanisms make a
   stray writer impossible, and which make it merely visible? Where is the weakest such point?
3. **Which gates can be silenced?** Give one concrete input that passes a check while the
   property it claims is false. If you cannot find one, say `not in evidence`.
4. **Is `holon/vendor/genome.py` (8,645 lines, per the census) architecturally placed, or
   architecturally odoured?** Name the cost of removing it and of leaving it.
5. **Where does the evaluator come from when the evaluator is wrong?** The kernel judges agent
   work with rubrics/spot-checks/playbooks. Is any of that self-graded, and which part?
6. **Does the trust boundary's default state (off) have a loud, unavoidable reading?** What tells
   the operator every day, and what tells them only in an audit?

## The outside question (permitting the web, this venue only)

7. **How does this architecture compare with the known designs for agent-organisation runtimes**
   (e.g. frameworks that schedule agent work over shared state, task graphs, or actor models)?
   Name the closest analogue you can find and the one place Holon is structurally unlike it.
   Every outside claim carries its URL inline, and the date you read it.

## Evidence rules

- Every figure carries its **population, basis, and selection constraint** inline — the same
  three attributes the pack applies to its own figures. A number without a basis is an
  assumption; label it one.
- Cite the pack by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`.
- Evidence classes survive the citation: `[LIVE]`, `[PRIOR]`, `[UNCONFIRMED]`. Do not convert one
  into another.

## Response format

Findings, numbered, most severe first, at most 20. For each finding:

1. **What it is** — one sentence.
2. **Anchor** — the pack anchor it rests on.
3. **Wrong-result case** — the concrete state in which the defect bites.
4. **Smallest fix** — the least that closes it.
5. **Verdict bin** — *from the pack* / *from a cited source (URL, date read)* / *your inference* /
   *not in evidence*.

End with exactly one line:

`Verdict: <architected|accumulated|mixed>, because <one sentence>.`

Then, if you used the web: a list of every URL read and the date it was read.
