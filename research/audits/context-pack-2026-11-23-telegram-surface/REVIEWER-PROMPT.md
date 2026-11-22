# REVIEWER PROMPT — the Telegram interaction layer of holon-aos

## What you are being asked to do

You are reviewing the **Telegram interaction layer** of an agentic operating system: the surface
through which one human (the Chair) reaches an organisation of 29 software employees in 11
departments, and through which that organisation reaches them. There are **two** bot surfaces,
owned by **two different stacks** that share a vocabulary and nothing else (law 10 in
`# SECTION D-LAW`). The operator reports that the surface is not interactive, does not let them
navigate or understand the organisation, cannot address staff, and that messages they send do
nothing.

Your job is **not** to judge whether the system is sound. It is to answer: *what should this
surface be, and in what order should it be built, so that nothing that works today regresses and
the missing capability arrives?* The operator will build from your answer.

## The pack's claims are CLAIMS TO AUDIT, not ground truth

Treat every statement in the pack — including its measured figures and its "fixed / still open"
table — as a claim to audit against the artefacts quoted in `# SECTION F-ANALYSIS`. Where you
cannot confirm a claim from what is packed, say so: **"not in evidence."** Do not fill a gap with
a plausible value. A finding that names what is absent is worth more than a paragraph that
restates what is present.

Each finding you make must carry: the anchor it rests on (`# SECTION <NAME>` or
`# FILE: <path> (lines a,b)`), the artefact that contradicts or confirms it, and one sentence on
what breaks if it is ignored.

## The questions, in priority order

1. **Which surface should carry which conversation?** Two bots exist because two stacks exist, and
   Telegram permits only one `getUpdates` consumer per token. Decide the intended split (or the
   intended merger), and say what the operator sees on their phone as a result. The pack's `C-ASK`
   R1 states the choice; do not treat the current split as given.

2. **Why does the token decide the bot, and how should it stop?** Token resolution is
   environment-first (`holon_telegram.py::_config`), and the process that ticks today inherits the
   *other* bot's token from its environment — so the digest leaves on `@ip_holon_bot` while the
   health check verifies `@ip_holonc_bot`. Name the smallest change that makes the token on the
   wire provable, and the guard that keeps it provable.

3. **What does "the surface is up" have to mean?** Both inbound pollers were dead for ~43 hours
   (`E-MEASURED.txt`), the digest kept being recorded as `sent` (2,116 `notify` events; newest
   `2026-11-22T22:21:42Z`), and the two `telegram.serve` incidents that did fire were waived for
   want of a decision class (`E-EVIDENCE` E5). Design the liveness contract: what is probed, what
   each failure opens, and who is told. Say explicitly which silence you are closing and which you
   are accepting.

4. **How should the Chair address staff?** `holon msg send` accepts
   `emp:<id> | dept:<slug> | org | chair` under the `employee` actor class, which includes the
   Chair acting `--as` an employee (`B-STATE` B4) — and none of it is reachable from a chat. The
   People screen renders name, title and status with **no id and no message button**
   (`holon_telegram.py:739-756`, `render.py:632-670`). Design the identity model: what the
   operator taps, what it resolves to, and what guards a write that originates on a phone.

5. **What is the interaction model for text that is not a command?** Today such a message answers
   "Send /help to see what I can do." Choose between a strict verb surface, a bounded
   natural-language front end, and a routed inbox — and justify it against the two-tap rule the
   surface runs on (every mutating action takes two taps).

6. **What does the surface do with a backlog?** It would render 339 `ready` tasks (133 at `plan`,
   88 at `retro`, 31 at `approve`), 279 `failed`, and 1,367 proposals — 489 of them
   unacknowledged in `dept:executive` and 274 in `dept:freelance-agency` alone (`E-EVIDENCE` E4). Say whether the design shows
   this honestly and uselessly, filters it, or drains it — and what the operator does on day one.

7. **In what order should it be built?** A sequence, not a destination. For each step: what ships,
   what it changes in `deliver` or in the renderer's contract, and **which existing test would
   catch a break** (`tests/test_telegram_surface.py`, `tests/test_tg_render.py`,
   `tests/test_digest_readability.py`). The outbound digest is the only path measured alive; a
   step that risks it without a guard is a defect in the proposal.

## Output contract

Answer in this shape. A section that says "no finding" must name what you checked.

- **VERDICT** — three sentences: what the surface is, what it structurally cannot do, and what the
  first build step should be.
- **FINDINGS** — numbered, each with anchor + artefact + consequence. Mark each
  **confirmed** (you verified it against a packed artefact) or **plausible** (it rests on
  something not packed — say what would settle it).
- **RULINGS R1–R7** — one per decision in `C-ASK`: your recommendation, the reason, the
  alternative you rejected, and **the condition that would change your answer**.
- **TARGET SURFACE** — the verbs, the screens, the identity model, which bot carries what, and
  what each screen shows.
- **BUILD ORDER** — numbered steps, each independently shippable, each with its guard and its
  non-goal.
- **REGRESSIONS** — every current behaviour your proposal would change, and how the suite or a new
  test would catch the break.
- **DELIBERATE OMISSIONS** — what you would not build, and why.
- **NOT IN EVIDENCE** — every claim in the pack you could not confirm, and the artefact that
  would settle it.

## Constraints on the answer

- **Lenses.** Apply every lens in `# SECTION G-LENSES` and attribute findings to the lens that
  forced them. Naming a lens is not a finding.
- **Law.** Every recommendation must survive the ten laws in `# SECTION D-LAW`. Name the law a
  recommendation strains; if it cannot survive, say so instead of proposing it.
- **Two stacks.** The gateway's codebase is not packed and is not yours to redesign (law 10). A
  recommendation that requires changing it must say so and be framed as a boundary contract
  between the stacks, not as a change to one.
- **Figures.** Use the pack's figures with their evidence class. If you need a number that is not
  packed, say which one — do not estimate it.
- **Length.** Be as long as the design needs and no longer. A build order the operator can start
  tomorrow is worth more than an architecture essay.