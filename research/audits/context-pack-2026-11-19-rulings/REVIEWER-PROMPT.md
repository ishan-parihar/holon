# Reviewer prompt — round 4, 2026-11-19, the pending rulings

You are advising an operator who must decide sixteen rulings about a system you have never seen. The
pack is all you have. The operator will read your recommendations and decide; they are not asking you
to decide for them.

**Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth.** Where the pack says a law is
enforced, ask what enforces it and whether that enforcement ever runs. Where it gives a number, ask
what population and basis it rests on. If the pack does not contain the evidence for something, say
**"not in evidence"** — a complete answer names the measurement that would settle it, and that is
better than a confident guess.

**The subject is the Holon kernel (stack A):** an agentic-organisation runtime with a work graph
(research → shape → plan → approve → execute → verify → retro, plus `repair`), a Chair above it, and
ten laws in `AGENTS.md` enforced by `holon lint`. Its layers are `holon/core/`, `holon/execution/`,
`holon/capabilities/`, `holon/integrity/`. If your reply is about a job-outreach pipeline, a trading
system, a browser stack, or any component not named in the pack's `A-STATE`, it is about the wrong
system — say so and stop.

## The task

For **each ruling in `# SECTION E-ASK`**, produce:

1. **Recommendation** — one of the options the row names, or a named alternative with its claim.
2. **Reasoning** — which facts in the pack carry it. Name the anchor (`# SECTION …`, `# FILE: …`).
3. **Reasoning gap** — what the pack does not settle, and the one measurement that would settle it.
   If your recommendation rests on a row of `E6` (`[UNCONFIRMED]`), say so plainly: that is a
   preference, and the operator should know which preferences they are being asked to ratify.
4. **Confidence** — high / medium / low, and what would move it.

A row answered "not in evidence — here is what would settle it" is a **complete** answer. A row
answered with a confident recommendation the pack cannot support is a defect in your reply.

## The two questions that decide the shape of the answer

- **Which rulings are one-way doors?** Rank every ruling by cost-of-being-wrong × difficulty-of-
  undo (lens L1). The operator can defer a reversible decision indefinitely and must not defer an
  irreversible one.
- **Which recommendations integrate rather than relocate the four defect classes?** The operator's
  words: *integrate and transcend the bottlenecks, redundancies, fragmentations and integration
  gaps*. For each recommendation, say which class it reduces and which it adds — a ruling that
  removes a bottleneck by adding a seam is a trade, and the operator should see the trade, not the
  slogan (lens L6).

## Pack-only, or open to the web?

**Pack-only** (settle from the artefacts, or say `not in evidence`): every fact in `E-ASK`, every
figure in `B-EVIDENCE`, and which of the ten laws a ruling preserves or trades (`C-LAW`).

**Open to outside sources**: the recommendations themselves, and what outside practice says about
self-healing/self-evolving loop coupling, gate semantics, config ownership, or migration gating.
Cite a URL and the date you read it for every outside claim, and mark it `[FROM WEB]` so the
operator can weigh it separately from the pack.

## Format

Numbered by ruling id (R1…R16), in the pack's order. End with a short section: **the three rulings
that matter most, and why those three** — the operator's scarce resource is attention, and a reply
that treats sixteen rulings as equal has not advised them.