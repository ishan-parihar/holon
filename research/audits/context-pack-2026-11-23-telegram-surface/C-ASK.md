# C-ASK — what is open, and what the reviewer is asked to decide

The operator's request for this round, in their words:

> *"Audit the entire telegram interaction layer of holon-aos … there is no interactivity, and I
> have never felt whole and complete in using this surface area to understand and navigate our
> aos … the conversational side does not work effectively. It does not operationalize the
> agent-level interaction with the staff, nor do I have the identifiers or interaction surface
> area for it. Sending messages does nothing for it. There are a lot of operational gaps. The
> agentic-os can do a lot more, and it has a huge lot of capacity, and potential, but nothing can
> be operationalized from the surface areas available … I want recommendations to create the
> entire surface area of the infrastructure effectively, that does not have any operational
> regressions, while having the missing feature/functionalities."*

So this is a **design round, not a verdict round**: the direction is in doubt, not a number.
The answer wanted is a target surface and a build order that (a) does not regress what works —
above all the outbound digest, which is the one path measured alive today — and (b) adds what is
missing.

Seven decisions block that design. Each is open; no artefact in this pack settles any of them.

## R1 — One bot or two, permanently?

Two bots exist because two stacks exist: `@ip_holonc_bot` (this repo's adapter) and
`@ip_holon_bot` (the gateway). Telegram permits **one `getUpdates` consumer per token**, so "both
bots answer everything" is not available. Which split is intended: bot-per-stack forever, one bot
as the org surface with the other demoted to gateway traffic, or one bot for the operator with
the second retired? **What would change the answer:** whether the operator experiences the two
bots as one surface or two.

## R2 — Which token is authoritative, and who is allowed to leak one into a child process?

Token resolution is environment-first (`holon_telegram.py::_config`), and the process that ticks
today is the gateway, whose environment names the *other* bot. Nothing asserts that the token
`telegram.token` verifies is the token `[notify]` will use. **What would change the answer:** a
ruling on whether the instance's config is the single source (and the gateway must not export a
token into the tick's environment), or the environment is deliberately authoritative.

## R3 — What must "the surface is up" mean, and what does the system do when it is not?

Today: `telegram.buttons` fires when the dashboard unit is not `active`; `telegram.serve` fires
when it runs stale code; **nothing fires when nothing consumes either bot's updates** — measured
2026-11-22: both pollers dead for ~43 h while the digest kept being recorded as `sent`. And the
two `telegram.serve` incidents that did fire were waived for want of a decision class. **What
would change the answer:** the operator's tolerance for a silent surface versus a noisy one, and
whether a failed liveness probe should open work by itself.

## R4 — May the phone originate work, or only decide it?

Every mutating path today is an approval or a reply to something that already exists. The
kernel's communication surface is larger than the phone's: `holon msg send` accepts
`emp:<id> | dept:<slug> | org | chair` under the `employee` actor class, which includes the Chair
acting `--as` an employee — and none of it is reachable from a chat. **What would change the
answer:** whether the operator wants to *delegate from the phone* (which writes to the work graph
and to employees' inboxes) or keep the phone a decision surface.

## R5 — What is the interaction model for a message that is not a command?

Today a free-text message with nothing armed answers *"Send /help to see what I can do."* The
operator's report says the conversational side "does not work effectively". Options: a strict
command surface; a natural-language front end over a bounded verb set; or a routed inbox where
text becomes a message to a named employee. **What would change the answer:** R4, and whether the
operator wants to type commands or sentences on a phone.

## R6 — How do staff become addressable?

The People screen renders name, title and status, with **no id and no message button**, while the
kernel addresses people as `emp:<id>` and departments as `dept:<slug>`. **What would change the
answer:** whether employees are addressed by name (and the surface resolves it), by short id, or
by tapping a person.

## R7 — What is in scope for this rebuild, given the backlog the surface would expose?

Measured today: 339 tasks `ready` (133 of them at `plan`, 88 at `retro`, 31 at `approve`), 279
`failed`, and 1,367 proposals, with 489 unacknowledged in `dept:executive` and 274 in
`dept:freelance-agency` alone. A
surface that renders this faithfully is honest and unusable; one that hides it is a lie. **What
would change the answer:** whether the rebuild is expected to include a triage/draining model, or
only to stop lying about the state.

## What a good answer looks like

1. A **target surface**: the verbs, the screens, the identity model, and which bot carries what —
   stated so that it can be built without further interpretation.
2. A **build order** in which no step regresses the outbound digest (the only path measured
   alive), and each step is independently shippable and testable against the existing suite
   (`tests/test_telegram_surface.py`, `tests/test_tg_render.py`).
3. For each step, **the guard that would catch its failure** — the protocol this repo already
   runs on (`docs/REGRESSION.md`: a defect a real run found gets a guard test and a ledger row).
4. An explicit list of **what it deliberately does not do**, and why.
5. Each recommendation marked with the law it must survive (AGENTS.md's ten, in the LAW section).

## What the reviewer should NOT spend the round on

- The gateway's own codebase (the other stack; law 10 — a finding about one is never evidence
  about the other).
- Re-deriving the measurements: `E-EVIDENCE.md` and `E-MEASURED.txt` are the evidence; the
  producer script is in the round.
- Operator-private state: excluded from this pack by name (A-DELTA's last section).