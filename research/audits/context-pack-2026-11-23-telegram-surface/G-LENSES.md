# G-LENSES — the instruments this round must be read through

Each lens is a required pass, and each must produce **at least one named finding** or an explicit
"nothing found here, and this is what I checked". A lens that produces prose about the design
rather than a finding about an artefact has not been applied.

## L1 — Token identity, end to end

Trace one digest from the kernel's `[notify] command` to the HTTP request: which process runs it,
what `TELEGRAM_BOT_TOKEN` that process holds, which file the adapter would have read if it did
not, and which bot the `sendMessage` therefore addressed. Then name every place in the proposed
design where that chain can silently change bot again.

## L2 — Liveness and silence

For each failure class the surface can enter — no consumer, a stale consumer, a revoked token, a
dead unit, a stopped clock, a rate-limited API — name (a) the artefact that would say so, (b) the
artefact that stays silent, and (c) who is told. A design that adds a check must say which of
these silences it closes and which it leaves.

## L3 — Authority and the two-tap gate

Every mutating path on the phone today is: an approval (two taps), a rejection (two taps), or a
reply to an existing message (two steps). Name, for each verb the proposal adds, the actor check
that gates it (`chair-check`, the `employee` actor class, `--as`), whether it writes the work
graph, and whether it needs a second tap. A verb that writes with one tap is a finding unless the
design says why.

## L4 — Capability parity

Set the kernel's command surface beside the phone's verbs (`docs/COMMANDS.md` against
`holon_telegram.py`'s `_command` and `_callback`). Name every capability that has **no** phone
path and say, for each, whether the proposal adds it, deliberately omits it, or replaces it.
Silence about a capability is a finding.

## L5 — Regression risk against what is alive

The outbound digest is the only path measured working (`E3`). For each step in the proposed build
order, name what it changes in `deliver` or in the renderer's contract, and which existing test
would catch a break (`tests/test_telegram_surface.py`, `tests/test_tg_render.py`,
`tests/test_digest_readability.py`). A step with no guard is a finding.

## L6 — Law conformance

Check each recommendation against the ten laws in the LAW section: stdlib only under `holon/`, no
harness named under `holon/`, one writer per database, status changes through the work graph,
enums from `vocab.py`, new migrations as new files, org terms bound to mechanisms, actor classes
declared, tests first, two stacks never one system. Name the law a recommendation strains and how
it survives — or say it cannot.

## L7 — The operator's four verbs

The operator asked, in their words, to *understand*, *navigate*, *decide*, and *delegate*. For
each of the four, name the screen or verb that serves it today, and whether the proposal makes it
reachable from a phone without a laptop. A design that serves three of four and does not say which
one it dropped is a finding.

## L8 — Buildable order and honest omission

The proposal must be a sequence, not a destination. Name the first step, what it ships, what it
does not, and what the operator can do on day one that they cannot do today. Then name what the
design deliberately leaves undone and the reason.