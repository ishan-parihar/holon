# CONTEXT PACK — context-pack-2026-11-23-telegram-surface

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-DELTA

# FILE: research/audits/context-pack-2026-11-23-telegram-surface/A-DELTA.md (lines 1,114)

# A-DELTA — what changed since the last audit of this subject

The previous artefact on this subject is the internal record
`docs/design/2026-11-20-telegram-two-surface-audits.md` (two read-only audits, merged). It is
**not** a context-pack round: of the six most recent rounds under `research/audits/`, zero
mentions of `telegram` occur in any of them (measured: `grep -roi telegram <round>` → 0 hits
in `context-pack-2026-11-22-round-55`, `-round-40`, `-round-35`, `-round-32`,
`context-pack-2026-11-21-gap-delta`, `context-pack-2026-11-19-agentic-experience`). This is the
first round on this subject.

Everything below is measured on the live instance at 2026-11-22 22:28 UTC (2026-11-23 03:58
IST). The producer is `measure_surface.py`, kept beside this file; its raw output is
`E-MEASURED.txt`.

## D1 — both inbound pollers are dead, and have been for ~43 hours

| fact | value | owner |
|---|---|---|
| `holon-telegram-dashboard.service` journal ends | `Nov 21 09:43:47`, last line `holon-telegram: getUpdates failed: The read operation timed out` | `journalctl --user -u holon-telegram-dashboard.service` |
| `holon-tick.service` journal ends | `Nov 21 09:16:14`, with `Unit process <pid> remains running after unit stopped` for eleven pids | `journalctl --user -u holon-tick.service` |
| `$HOLON_HOME/telegram-offset` mtime | 2026-11-21 08:56:45, age 43.0 h | `measure_surface.py` |
| poller probe, conversational token | empty `getUpdates`, no `409 Conflict` → **no consumer** | `measure_surface.py` |
| poller probe, agenticos token | empty `getUpdates`, no `409 Conflict` → **no consumer** | `measure_surface.py` |

Telegram answers `409 Conflict` to a second `getUpdates` consumer while one is long-polling.
Neither token produces one. Both bots therefore accept messages that nothing reads.

## D2 — the clock moved to one owner, and the digest's bot changed with it

| fact | value | owner |
|---|---|---|
| `.clock/last_tick` | fresh (2026-11-23 03:53:48 IST) | `measure_surface.py` |
| operant gateway log, `holon clock organ` | `tick every 2 minutes, home: $HOLON_HOME` | `~/.operant/logs/gateway.log` |
| gateway process environment | `TELEGRAM_BOT_TOKEN` = the **agenticos** token (`@ip_holon_bot`) | `~/.operant/.env`, `~/.operant/operant.toml` |
| adapter token precedence | env `TELEGRAM_BOT_TOKEN` wins over every file | `adapters/telegram/holon_telegram.py::_config` |
| `[notify] command` | `python3 <checkout>/adapters/telegram/holon_telegram.py deliver --message {message} --digest-json {digest_json}` | `$HOLON_HOME/holon.toml` |
| notify events | 2,116 `notify:chair` rows; newest `2026-11-22T22:21:42Z` note `'2 items'` | `work.db` `events` |
| `settings.notify_ts` | `2026-11-22T22:27:43Z` | `work.db` `settings` |

The 2026-11-20 record described this as "TWO tickers race on one cursor" (its item 2). On the
live instance today there is **one** ticker, because the systemd timer stopped on 2026-11-21.
The consequence it named — a nondeterministic sending bot — is still true, but for a different
reason: the surviving ticker is the gateway's, and the gateway's environment names the other bot.

## D3 — the doctor fired on this surface and the finding was waived

| fact | value | owner |
|---|---|---|
| `telegram.serve` incidents in `settings` | two waived rows (`tsk_01M7VEBM6XYAS0FS81WPXYD6MS`, `tsk_01M8034KZEXHVV3KRXPBX7XYRJ`) | `work.db` `settings` |
| waiver text | `the doctor check \`telegram.serve\` has no [checks.class] entry, so no command-decidable guard can exist` | same |
| `doctor_ts` | `2026-11-22T22:00:11Z` (doctor runs on the heartbeat) | `work.db` `settings` |
| what `telegram.serve` compares | `/proc/<pid>/stat` start time vs `holon_telegram.py` mtime, only when `systemctl --user show … MainPID` is a digit | `holon/integrity/doctor.py::_telegram_surface` |
| what `telegram.buttons` compares | `systemctl --user is-active holon-telegram-dashboard.service != "active"` | same |

## D4 — work already in flight inside the AOS on this exact subject

| task | stage/status | title |
|---|---|---|
| `tsk_01M82MFC5DE9B8AJPQ` | approve / ready | `approve#2: Declare and probe the two Telegram surfaces; resolve chair-notify's presence-only health` |
| `tsk_01M82JQPVNE64M1QTH` | retro / ready | `retro: Declare and probe the two Telegram surfaces; resolve chair-notify's presence-only health` |
| `tsk_01M7VBDR4KQGEQBCWG` | repair / **failed** | `Harden Telegram escalation, two-tap feedback, and digest consistency` |
| `tsk_01M82KVBSYEMJF9FAQ` | verify / done | `verify#2: Harden Telegram escalation, two-tap feedback, and digest consistency` |

The failed repair's own record says: `verification failed: Verdict fail, scoped: the three code
defects are genuinely fixed and guarded, but one acceptance criterion …`.

## D5 — which of the 2026-11-20 findings still hold in the code

Verified against the working tree at `main 849efee` (43 dirty paths at session start).

| finding (2026-11-20 record) | state today | evidence |
|---|---|---|
| A2 four send paths ship raw kernel JSON | **fixed** | `_command` routes `/status`, `/board`, `/approvals` through `self._screen(...)` (`holon_telegram.py:549-557`) |
| A3 `_nav_row()` builds a flat keyboard | **fixed** | one nav builder, `_render._nav_rows()` (`render.py:115`) |
| A4 `parse_mode` set on exactly one send | **fixed** | `parse_mode: "MarkdownV2"` at both send sites (`:480`, `:578`) |
| P1 the same item renders twice | **fixed** | `body = text if rows else message` (`:470`) |
| B6 two chunkers, the live one weaker | **still open** | `render.chunk` still defined (`render.py:346`); `_fit` still the live path (`holon_telegram.py:305`) |
| P5 two button vocabularies, zero shared code | **still open, and by design** (law 10: the gateway is the other stack) | `approval:`/`choice:`/`skill:` in `agentic-harness/operant/…/gateway/telegram.rs`; `nav:`/`act:`/`open:` here |
| A5 partial delivery re-sends the whole digest | **not re-measured this round** | `deliver` returns a failed-send count (`:486`); no per-chat sent marker was found, but the live digest is 2-item sized today, so the duplicate class is not being exercised |
| A6 the heartbeat flock holds through Telegram | **not re-measured this round** | the kernel-side `notify()` is outside this adapter |
| B12 `telegram_dm_topics_enabled` declared, threaded, discarded | **not re-measured** (gateway side) | `~/.operant/operant.toml` still carries `telegram_dm_topics_enabled = false` |

## D6 — what the operator reported, and what this round adds to it

The operator's report for this round, verbatim in substance: *"there is no interactivity, and I
have never felt whole and complete in using this surface area to understand and navigate our aos
… the conversational side does not work effectively. It does not operationalize the agent-level
interaction with the staff, nor do I have the identifiers or interaction surface area for it.
Sending messages does nothing for it. There are a lot of operational gaps."*

D1 is the mechanism for "sending messages does nothing": no process is reading either bot.
D2 is the mechanism for "two telegram surface areas": one bot per stack, and which one carries
the digest is decided by which process happens to tick.

## D7 — the packaged unit of this surface carries the operator's home path, and the scrub gate does not read `adapters/`

| fact | value | owner |
|---|---|---|
| `adapters/telegram/holon-telegram.service:16` | `Environment=HOME=/home/<operator>` — a literal absolute home path in a **tracked** file of a public repository | `git ls-files adapters/telegram/` (tracked), file contents |
| the scrub law's scan set | `SCRUB_PATHS = (("ARCHIVE", "archive"), ("DOCS", "docs"), ("TESTS", "tests"), ("TOOLS", "tools"), ("KERNEL", "_kernel"))` — `adapters/` is absent | `holon/integrity/lint.py:2251` |

This is why the file is **not packed** in this round: it is the only tracked artefact of this
surface that carries operator context, and sending it to a third party would break the law the
round is asking the reviewer to respect (AGENTS.md, "Instance specifics stay out of the repo").
The live unit on the host is instance state and is described in B-STATE instead of packed.

## Excluded from this pack

Instance specifics are excluded by law (AGENTS.md: hosts, chat ids, keys): **no bot token, no
chat id, and no numeric bot id appears in this round.** Bot usernames appear because they are the
only stable public handle. Operator-private state is excluded: `~/.operant/` beyond the two
token locations, `~/.config/holon/loo.env` (community lanes), the instance's `holon.toml` beyond
the two rows quoted above, and every run directory. The reviewer is not being asked about the
gateway's own codebase, which is the other stack (law 10).

# SECTION B-STATE

# FILE: research/audits/context-pack-2026-11-23-telegram-surface/B-STATE.md (lines 1,116)

# B-STATE — the Telegram interaction layer as it is today

Two bot surfaces reach one human. They belong to **two different stacks** that share a
vocabulary and nothing else (AGENTS.md law 10). This section describes what exists, not what it
should be; every claim names the file or the measurement it comes from.

## B1 — the two surfaces

| | surface A | surface B |
|---|---|---|
| bot (Telegram username) | `@ip_holonc_bot` — Telegram name `Holon Conversational` | `@ip_holon_bot` — Telegram name `Holon AgenticOS` |
| whose code | this repo, `adapters/telegram/` | `agentic-harness/operant`, `crates/operant-core/src/gateway/telegram.rs` |
| token location | `~/.config/holon/telegram.json` (mode 0600) | `~/.operant/.env` and `~/.operant/operant.toml` (`telegram_token`), mode 0600 |
| `$HOLON_HOME/telegram.json` | **absent** | — |
| inbound consumer | `holon-telegram-dashboard.service` → `holon_telegram.py serve` | the gateway's Telegram adapter |
| outbound consumer | `[notify] command` → `holon_telegram.py deliver`, and the same `serve` | the gateway's own delivery |
| inbound alive? | **no** — no poller (`measure_surface.py`; journal ends 2026-11-21 09:43) | **no** — no poller; the adapter's last log line is 2026-11-20 23:03 |
| outbound alive? | yes, when the ticking process resolves the token to this bot | yes — the ticking process today is the gateway, so **this** is the bot the digest leaves on |
| operator has an open chat | yes (`getChat` → private chat, `first_name` = the operator's) | yes |

Token resolution is the adapter's own (`holon_telegram.py::_config`, lines 904-954), in this
order: environment `TELEGRAM_BOT_TOKEN` → `$HOLON_HOME/telegram.json` →
`~/.config/holon/telegram.json` → the checkout's `adapters/telegram/telegram.json` (a tracked,
tokenless placeholder). **The environment wins**, so a process that inherits a token decides
which bot speaks, regardless of what the instance config says.

## B2 — the org on the other side of the glass (measured 2026-11-22 22:28 UTC)

| fact | value |
|---|---|
| departments | 11 (one closed) |
| employees, non-retired | 29 (24 `active`, 5 `probation`) |
| tasks | 5,256: `done` 2,580 · `cancelled` 1,803 · `ready` **339** · `failed` 279 · `open` 255 |
| ready, by stage | `plan` 133 · `retro` 88 · `research` 54 · `approve` **31** · `repair` 29 · `shape` 3 · `verify` 1 |
| messages | 1,433: `proposal` 1,367 · `request` 31 · `channel` 14 · `question` 12 · `dm` 5 · `answer` 4 |
| messages unacknowledged, by target | `dept:executive` 489 · `dept:freelance-agency` 274 · `dept:career-pipeline` 260 · `dept:platform-ops` 41 · `dept:tools` 30 · `dept:oss-growth` 27 |
| schedules | 103 enabled, 38 disabled; newest `last_run_at` = 2026-11-22T22:15:37Z |
| notify | 2,116 `notify:chair` events; newest 2026-11-22T22:21:42Z, `'2 items'` |

Population note: `work.db` was read `mode=ro&immutable=1` (no WAL replay), so these counts are
**lower bounds**; the basis is "rows present in the main database file at that moment".

## B3 — what surface A can do today

Inbound (`holon_telegram.py::Bot`), gated on `holon chair-check telegram:<user id>`; a sender
the kernel does not answer gets *"I can't reach the organization right now"*, and a sender who is
not the Chair gets *"This channel is not the Chair's."*

| the operator types or taps | the kernel runs | source |
|---|---|---|
| `/start`, `/help` | renders the module docstring + nav | `:545-548` |
| `/status` | `holon status` → summary lines | `:549-553` |
| `/board` | `holon task list --stages --status ready --limit 15` → bullets, **read-only** | `:554-555` |
| `/approvals` | `holon plan queue --approver all` | `:556-557` |
| `/digest` | `holon digest --all` | `:558-563` |
| `/msg <id> <text>` | `holon msg reply <id> <text>` | `:564-565` |
| anything else typed | *"Send /help to see what I can do."* | `:534-538` |
| a nav button | one of: Status, Inbox, Approvals, Incidents, People, Health | `render.py:115-124` |
| an item's **Show** | `holon task show <id>` (a read; never arms the confirm gate) | `:627-632` |
| an **Answer** button | arms a two-step prompt, then `msg reply` | `:633-…` |
| an **Approve** button | first tap asks, second tap runs `holon plan approve <id>` | `:596-605` |

Screens the renderer owns (`render.py`): `home`, `inbox`, `incidents`, `approvals`, `item`,
`people`, `health`, plus `back` and `refresh`.

**What the People screen carries** (`holon_telegram.py:739-756` + `render.py:632-670`): name,
title, status, grouped under department, with a per-department button. It carries **no employee
id and no way to address a person** — the row is text.

## B4 — the kernel's communication surface, and what of it the phone can reach

`holon msg …` exists and is complete (`holon/cli.py:2608-2670`, `docs/COMMANDS.md`
"the Chair's surface" + "communication"):

| command | actor class | accepts |
|---|---|---|
| `holon msg inbox` | employee | `--as` |
| `holon msg reply` | employee | message id + body |
| `holon msg send` | employee | `emp:<id>` \| `dept:<slug>` \| `org` \| `chair` |
| `holon msg thread` | employee | any message id |
| `holon msg request` | employee | a department + intent/acceptance → work there |

The actor class `employee` includes "the Chair acting `--as` an employee" (AGENTS.md / CLI
docstring), and `_sender()` (`cli.py:2609-2611`) defaults to `chair` when no `--as` is given.
So the Chair **can** message any employee from the command line today. Surface A exposes exactly
one of the five (`msg reply`, and only with a message id the operator must already have).

## B5 — the health checks that watch this surface

`holon/integrity/doctor.py::_telegram_surface` (lines 445-613) raises:

| check | severity | what makes it fire |
|---|---|---|
| `telegram.token` | error | no token in the instance's config paths, or `getMe` rejects it |
| `telegram.unreachable` | warning | `getMe` raised (network) |
| `telegram.buttons` | error | `systemctl --user is-active holon-telegram-dashboard.service` ≠ `active` |
| `telegram.serve` | error | the serve's process started before `holon_telegram.py`'s mtime |
| `telegram.contract` | error | `tests/test_tg_render.py` missing or failing |

What no check asserts: that the token verified by `telegram.token` is the token the next `[notify]`
run will actually use; that any process is consuming either bot's updates; that the inbound
surface answers at all when the unit file is absent (the check reads `is-active` and reports
`telegram.buttons`, which is an error — so this one is covered while the unit exists).

## B6 — the code map, for orientation

| path | role |
|---|---|
| `adapters/telegram/holon_telegram.py` | both directions: `deliver` (the `[notify]` command) and `serve` (the long-poll loop). Holds the Chair's key seat by running as the kernel user; contains no auth code. |
| `adapters/telegram/render.py` | state → message: budgets, pagination, the inline keyboard, the nine-button nav, the absence states. Restates kernel enums as data (it cannot import `holon`). |
| `adapters/telegram/holon-telegram.service` | the packaged system unit (points at `<dist>`/`<home>` placeholders) |
| `holon/integrity/doctor.py::_telegram_surface` | the five checks in B5 |
| `tests/test_telegram_surface.py`, `tests/test_tg_render.py` | the cross-seam tests (the surface against a fake Bot API; the renderer against kernel vocabulary) |
| `~/.config/systemd/user/holon-telegram-dashboard.service` | the **live** unit on this host; binds `TELEGRAM` nothing, `HOLON_HOME` explicitly, `Restart=always` |
| `~/.config/systemd/user/holon-tick.service` + `.timer` | the packaged heartbeat (stopped 2026-11-21 09:16) |
| `~/.config/systemd/user/operant-gateway.service` | the other stack's gateway, which today runs the only clock organ |

# SECTION C-ASK

# FILE: research/audits/context-pack-2026-11-23-telegram-surface/C-ASK.md (lines 1,99)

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

# SECTION D-LAW

# FILE: AGENTS.md (lines 52,78)

## Laws (enforced by `holon lint`, `holon doctor`, the tests, and -- for law 9 -- CI)

Measured 2026-11-19 (`research/audits/context-pack-2026-11-19-round1/MEASURED-LAWS.md`): nine of the
ten below have a *running* mechanism — a lint rule, a doctor check, or a test that carries them.
**Law 9 has none, and cannot have one in the kernel**: it is a property of the commit, not the tree.
It is enforced in CI by `tools/tests_first_gate.py`, which fails a change under `holon/`,
`adapters/`, `install.py` or `tools/` that brings no change under `tests/`.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is `Work.replan`, which reopens a **terminal** work (`failed` → `open`): `_set` refuses every transition out of `done`/`failed`/`cancelled` and a Chair replan is exactly that transition, so it writes the row and its event directly. That is deliberate and load-bearing — the alternative is a failed work the Chair cannot reopen — but it means the hash-chained event for a reopen is written by hand rather than by the primitive, so anything asserting on the chain must not assume `_set` is the only writer.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** This repository — the `holon` kernel, this overlay and the
    `project-genome` skill — is **A**. The Chair's production venture runtime (Paperclip, ZeroClaw,
    the Hermes organism, the VPS) is **B**. They share vocabulary ("departments", "operations",
    "employees", "ventures") and **nothing else**. A finding about one is never evidence about the
    other: a gap in A is A's to close, an outage in B is B's, and A's work never waits on B. The
    bridge between them (the ventures import) is a **separate, Chair-gated program**, not A's
    critical path. Read the dated `docs/design/` records in your own overlay — the operator's
    2026-10-20 A-side boundary record is where the scope statement and the gap list live — before
    reporting anything about "the organism", "the ventures" or "the migration".


# FILE: docs/BYLAWS.md (lines 25,51)

## 1. Roles and stages

| Role | Stage(s) | Posture | Skill | Mechanism |
|---|---|---|---|---|
| head | shape, approve | observe | `holon-head` | `execution.work.Work.submit_shape`, `execution.work.Work.decide` |
| researcher | research | observe | `holon-researcher` | `execution.work.Work.submit_research` |
| planner | plan | observe | `holon-planner` | `execution.work.Work.submit_plan` |
| executor | execute | act | `holon-executor` | `execution.work.Work.submit_execute` |
| verifier | verify | observe | `holon-verifier` | `execution.work.Work.verify` |
| steward | retro | observe | `holon-steward` | `execution.work.Work.submit_retro` |

An employee may claim a stage only if one of its roles performs it. Approve stages are claimable
only by their approver, and verify stages never by the employee who executed the work.

**Task classes narrow the claim further.** `[classes]` names the classes a department's work may
carry (`org` plus the department's own; empty = any). An employee's record may name a subset of
them (`holon hr hire --task-classes`; a name the taxonomy does not carry is refused): such an
employee may *pick up* a stage whose work carries one of *their* classes, and not one that carries
another — work that names no class is anyone's. An employee whose record names no class is not
narrowed.

The gate narrows what an employee **chooses**, never what the Chair **directs**: work assigned to
an employee stays theirs whatever its class, or it would strand — nobody else may claim assigned
work. The gate is in the claim query, so it is atomic: two employees racing for the same stage
cannot both win it. `holon doctor` reports a stage whose class no employee in reach holds
(`classes.unstaffed`) rather than leaving it waiting forever.


# FILE: docs/BYLAWS.md (lines 124,237)

## 6. `holon.toml` reference

| Section | Key | Default | Meaning |
|---|---|---|---|
| `[context]` | `budget_chars` | 24000 | size of a stage's context bundle |
| `[context]` | `recall_floor_chars` | 3600 | chars of the bundle budget reserved for cross-scope recall (KB-1): sections render in priority order and the recall family is not crowded out by large stage material |
| `[context]` | `unread_cap` | 3 | how many unread messages an employee's brief carries (M1, 2026-10-24): the section renders right after `Your role`, acks on render, and the rest is a count plus the `msg inbox` pointer; 0 turns the join off (and then it acks nothing) |
| `[planner]` | `enforce_read_only` | true | fail observe-stage runs that change the working directory |
| `[planner]` | `trust_harness_read_only` | false | skip that check for drivers declaring `read_only_enforced` |
| `[planner]` | `guard_ignore` | [] | paths (globs relative to the workdir, `dir/**` for a tree) that other processes write, which the read-only check skips; commits by another process never count |
| `[grading]` | `novelty_min_verified`, `default_proposed`, `sensitive_paths` | 3, 2, [] | grade floors (see the planner skill's grading reference) |
| `[autonomy]` | `mode` and the keys above; `[autonomy.dept.<slug>]` per department | supervised | §5 |
| `[dept.<slug>]` | `entrypoints`, `undeclared` | `{}` | what a department RUNS, the other half of its reach (`holon scope`). `entrypoints` maps a name to a script the department declares; `holon dept run <slug> <name>` executes it with the department's alignment context injected and refuses a path outside the department's `[scope.dept.<slug>]` roots -- a declaration is configuration, not a grant. `undeclared` marks an entry point the operator knows is still ad hoc. A department whose scripts are all undeclared is invisible to `holon dept entrypoints`, which is the point: the section is how a department becomes addressable rather than merely described |
| `[pipeline]` | `research`, `shape`, `retro` | auto | §3 |
| `[memory]` | `promotion_threshold` | 2 | colleagues who must learn a lesson before it is promoted |
| `[memory]` | `review_days` | 0 (off) | days a `fact` or an `open_question` may live before it is due for review (M-7); written into `items.review_by` at write time, and `0` leaves the field empty. A lesson or a decision is ratified when it is written and never decays. **Off by default** — the window is a judgment about how fast this organization's world moves, so the machinery ships and the Chair names the number |
| `[memory]` | `steering_slots` | 25 | the reachability budget: how many constraint/decision/preference items one brief's "follow these" section may carry (M-5). Selection is the only thing that increments `uses`, so ordering that section by popularity alone locks it: measured 2026-11-16, the 25th executive item had 150 uses against 268 steering items, and every item written after it was mute. The slots are spent in order — ratified, then task-relevant, then never-surfaced, then the incumbents |
| `[memory]` | `expire_days` | 0 (keep) | days before the heartbeat quarantines aged decaying memory items (`fact`, `open_question`) that are unpinned and have never been recalled. 0 = keep everything. Quarantine, never deletion: the item is superseded and `Memory.restore` lifts it. Ratified kinds (lesson, decision, constraint, preference) are never expired |
| `[memory]` | `novelty_slots` | 2 | of `steering_slots`, how many are reserved for items selection has never surfaced (M-5). This is the exploration term: without it any ranking that reads `uses` converges to a monoculture, and an item that was never surfaced is not evidence either way. Set to 0 to restore the pure-popularity ordering |
| `[memory]` | `steering_chars` | 6000 | characters the whole "Constraints, decisions, preferences" section may render (R1). `steering_slots` alone is not a budget: a live item renders at ~445 chars with its `mem:` provenance, so 25 slots is ~11,100 chars — 46% of a 24,000-char bundle — and reserving that size starved the plan, the knowledge bases and the gold standard while memory was truncated anyway. Ratified (pinned) items are exempt from the cap; `0` restores the slots-only behaviour |
| `[memory]` | `rules_enabled` | false | whether stage/path/playbook-scoped rules are appended to a brief's constraints (G5); off by default because it changes what every brief says |
| `[dream]` | `enabled` | false | whether the heartbeat runs the offline hindsight pass at all (0/false = off, the convention every ceiling uses) |
| `[dream]` | `auto_commit` | false | whether an approved-pass may commit without a reader; separate from `enabled` because an unattended write to memory is the thing the pass exists to avoid |
| `[dream]` | `limit` | 200 | most runs one pass will read, newest watermark first |
| `[dream]` | `lease_s` | 900 | how long a pass holds its scope. A pass that dies is reclaimed after this, so a crash costs one interval instead of the mechanism; it is about CONCURRENCY, not approval -- holding the scope while proposals wait on a reader would make the dream hostage to approval latency |
| `[healing]` | `incident_dept` | *(none)* | department that receives incident work, and the one excluded from smoke-incident routing; a value that names no department is a lint error (`config.name`), never a silent substitution. Empty means no spare -- every department is eligible, which is what the old default `"it"` accidentally did, because no department is called `it` |
| `[healing]` | `lease_expiries_for_incident` | 2 | expired runs of one stage before an incident opens |
| `[healing]` | `schedule_failures_for_incident` | 3 | consecutive schedule failures before an incident opens |
| `[healing]` | `doctor_every_min` | 30 | how often the heartbeat runs `holon doctor`; each failing check opens an incident (0 = never) |
| `[healing]` | `backup_every_h` | 24 | how often the heartbeat takes `holon backup` (0 = never); a failure opens an incident |
| `[healing]` | `backup_to` | `$HOLON_HOME/backups` | where scheduled backups go; point it at another disk or a synced mount, or a dead disk takes the backups too |
| `[census]` | `config_backups_keep` | 3 | how many `holon.toml.*` backups to keep beside the live config when `holon census --scope instance --prune` runs. The live `holon.toml` is never a candidate. The instance root carried 15 of them on 2026-11-18, in two naming families, and no gate counted either |
| `[healing]` | `lint_every_min` | 30 | how often the heartbeat runs the rubric (`holon lint`) and opens one incident per failing RULE; 0 = off. The rubric was a gate someone remembered to run, not a sensor -- three defects sat in the tree while the heartbeat ran clean. Same cadence shape as `doctor_every_min` |
| `[healing]` | `dossier_per_tick` | 2 | how many automations the heartbeat gives a quality dossier on each tick; 0 = off (dossiers are only built when the Chair runs `holon lifecycle dossier`). A dossier is BUILT from the database -- measured writes, run history, the twice-run regression probe -- so it means nothing unless something keeps it current: measured live 2026-11-23, `dossier.build` and `Lifecycle.set_dossier` both existed and **0 of 125** automations had one, because the only caller was the manual command. Bounded per tick so a whole estate is covered over minutes rather than in one long stall, and only dossier-less rows are touched -- an existing dossier is the Chair's to refresh |
| `[healing]` | `incident_repeat_threshold` | 3 | how many times ONE cause may open an incident before the recurrence itself becomes work: the next occurrence opens a `repair` in the department it keeps happening in, instead of another incident saying the same thing. 0 = off. This is the edge that turns an integrity finding into evolution work |
| `[healing]` | `promotion_successes` | 3 | how many **independent** successes a variation needs before it may be grafted **past the skill rung** of the promotion ladder (skill → playbook → bylaw → law). A success is a distinct experiment `work_id` with a complete, improving Assay, so three attempts of one work are one success and three works are three. The count is derived from the assays and never stored. Reaching it also needs `[cadence] evolution_retry_days`, which is off by default -- until an operator sets a retry window the gate refuses, honestly, for want of successes rather than for a structural reason |
| `[healing]` | `build_regression_samples`, `build_regression_drop` | 10, 0.25 | judgments a harness build needs (per department) before its pass rate counts, and the drop from the previous build that opens incident work; 0 turns the check off (H10) |
| `[retention]` | `runs_days` | 0 (keep) | days after a work closes before `holon gc` collects its run directories; a gold standard's or a judged run's `result.json` and `trajectory.json` are kept (H-14) |
| `[retention]` | `messages_days` | 0 (keep) | days before `holon gc` prunes old messages |
| `[retention]` | `dispatches_days` | 0 (keep) | days before `holon gc` prunes the dispatch ledger — the rows that say what every wake did and why it refused. **Off by default** (0). The window is a whole number of days, so **one day is the smallest it can express** — and one day covers the doctor's 2-hour crash window, so the liveness check never loses the evidence it reads |
| `[retention]` | `episodes_days` | 0 (keep) | days before `holon gc` prunes `episodes` — the rows behind "earlier runs of this work" (M-4). Off by default, like every window here: memory's own logs grew on every run with no collection policy, and at the measured rate that is ~1,500 rows a month |
| `[retention]` | `recall_log_days` | 0 (keep) | days before `holon gc` prunes `recall_log` — the recall sensor (M-2). Keep this long enough to see a stretch of zero-hit recalls; that stretch is the ranking defect's only symptom |
| `[retention]` | `context_log_days` | 0 (keep) | days before `holon gc` prunes `context_log` — one row per compiled bundle, carrying the sections kept and what was degraded |
| `[retention]` | `usage_log_days` | 0 (keep) | days before `holon gc` prunes `usage_log` — the item→reader edge written by migration 0007 (M-5's evidence, and the only thing that makes a ranking change measurable). Keep it at least as long as `context_log_days`: a reader edge whose query is gone explains nothing |
| `[retention]` | `backup_max_age_days` | 7 | `holon gc --apply` refuses without a backup newer than this; `--force` overrides |
| `[retention]` | `backup_keep` | 3 | backups kept past `gc --apply`; the heartbeat prunes the rest, so the newest three survive a failure run |
| `[pilot]` | `depts` | [] | pilot departments: anything the grade floor puts at G3 (outside reach) floors at G4 instead — the Chair approves each job, one by one; imported outside-reach operations also start disabled (I1) |
| `[secrets.dept.<slug>]` | `<ENV VAR>` = path | (none) | a department's secrets (G8): each key names an environment variable and points at a 0600 key file, resolved into the run's environment at claim — the value never lives in config; a key file that cannot be read refuses the run, never runs it with an empty string |
| `[intake.dept.<slug>]` | `grade_floor`, `task_classes` | G1, any | G4, the Chair-key-free external intake: a department's intake key may file work into **that department only**, at or below `grade_floor` (G0–G4) and only in the named `task_classes`. The key is issued by `holon intake key <dept>` and lives with the scanner; only its hash is stored. It can file and nothing else: it never approves, never decides, and reaches no other command |
| `[breaker]` | `class_checks.<failure_class>` | *(unset)* | the `[checks.class]` entry whose passing re-arms a gate for that failure class. `enter_probing` refuses a row with a blank `check_id`, and a gate a RUN failure creates has none, so without this every operational gate could only be cleared by `holon lifecycle release` — which makes R3's "a gate opens when a repair is verified, never because time passed" unreachable for the classes that actually gate (`permission`, `missing_dependency`, `invalid_configuration`, `tools_refused`, `command_error`). The name must resolve to a `[checks.class]` entry that EXISTS: the heartbeat runs it, and a name nothing runs would leave the gate un-re-armable again. An unset class binds nothing and keeps the Chair's release as the path |
| `[healing]` | `breaker_enabled` | `false` | whether the per-subject circuit breaker is live. It keys on the SUBJECT (`template:`/`work:`/`employee:`/`schedule:`) rather than on the work, because recurring work gets a new work id on every firing — measured live 2026-11-21, one template had 286 works and 151 failed runs while its schedule read `failure_streak=0`, so a breaker keyed on the work could never engage. Off by default because the heartbeat imports the working tree: a gate that starts refusing claims on upgrade is a gate nobody tested. Thresholds live in `vocab.BREAKER_THRESHOLDS` (law 5), not here |
| `[healing]` | `run_failures_for_incident` | 3 | runs of one stage that ended without a valid result before an incident opens; past it the stage waits 10 min before the next try, doubling per failure (at most a day) |
| `[cadence]` | `dept_retro_days` | 7 | how often a department retro may run over pending proposals |
| `[cadence]` | `dept_retro_min_proposals` | 1 | proposals needed before a department retro is due |
| `[metrics]` | `min_samples` | 5 | samples a rate needs before its bound counts |
| `[metrics]` | `verify_pass_rate_min`, `rework_rate_max`, `rejection_rate_max` | 0.5 each | a rate past its bound makes the department retro due (every `dept_retro_days`) without proposals, and the retro is told which; `_min = 0` / `_max = 1` turns a bound off. A rate's own maximum is 1.0, so `_max = 1` is off for a rate; `_max = 0` is the REAL bound "none allowed", not an off switch |
| `[metrics]` | `agent_share_max` | 1.0 (off) | the share of a department's work **in a body-waking lane**. The kernel does not know what a department is FOR: a department whose work is judgement work legitimately runs near 1.0, and a work that was proposed but never ran still counts. So the bound is **off by default** (`_max = 1` — a rate cannot exceed 1) and is the operator's dial; the metric is measured and shown either way |
| `[metrics]` | `cost_per_verified_result_max` | 0 (no cap) | the cost of one verified result: every run's cost in the window over the verified results. **Off by default** — the kernel does not know the price of a body run on this instance's model, so it cannot pick a ceiling for the operator. `0` is the repo's "no cap" value for a maximum, as in `[budget]`; set it to the price this organization will not exceed. Note the population: the numerator is every run (a full-lane work is three: plan, execute, verify) and the denominator is one verified result |
| `[metrics]` | `repeat_count_max` | 30 | how many times the department did its **single most frequent body-waking kind of job**. That repetition is the signal that the job is a command, not a judgement — the retro it opens is told the task class, so the steward can draft it (`holon bylaws draft`). An operation's own firings do not count: they share the operation's task class by construction, and the answer to an operation that fires all day is to move ITS lane to script |
| `[cadence]` | `dept_retro_breach_days` | 1 | days that must pass after a department retro before a **metric breach** may open another one. A breach opens a retro without waiting for the weekly `dept_retro_days` — a department out of bounds is reviewed within the day — but it is rate-limited on its own clock: a breach that persists would otherwise open a retro on every heartbeat, and a retro is work with a body behind it |
| `[cadence]` | `evolution_retry_days` | 0 (off) | days after a failed experiment before the Branch E intake may open another against the **same stated shortfall**. 0 = one experiment per shortfall, which is the default because a retry opens a body and the operator has not said a shortfall is worth three; setting it is what makes `promotion_successes` reachable. The intake also refuses while the department has a live `repair`/`retro`/`incident` work, so exploration happens where repair load is low |
| `[cadence]` | `evolution_intake_every_min` | 0 (off) | how often the Branch E intake reads its sources (a metric breach, a repeated manual workaround, a proposal a body routed to its steward, a stalled objective, a recurring incident cause), records them in the variation ledger, and opens an experiment where none is in flight. **0 = off, the only default in this table that is not on**: every other cadence here buys a reading, and this one buys bodies. The ledger, the Assay and the three retention gates work with it off -- set it once an operator has read a few assays and decided the spend is worth it how often the Branch E intake reads its sources (a metric breach, a repeated manual workaround, a proposal a body routed to its steward, a stalled objective, a recurring incident cause) and records them in the variation ledger. 0 = off. It is a cadence rather than a per-tick run because every source except the incident count costs a `metrics()` pass per department, and `_department_retros` already pays that every tick; the ledger stays readable at any time with `holon variation list`, so the cadence costs freshness and nothing else|
| `[cadence]` | `probation_days` | 14 | days before a new hire's confirmation goes to their head |
| `[budget]` | `unlimited` | `false` | **disarm every ceiling at once** (R3, 2026-11-21). The Chair's ruling was that nothing may be capped: the infrastructure can remain, but everything must be limitless and autonomous. `0` already means no cap for each ceiling, so an instance that declares nothing is already unlimited — but a real instance declares NUMBERS, and disarming it meant editing the global block AND every `[budget.dept.<slug>]` override. This one flag reaches all of them: `over_budget()` returns nothing and `max_script_spawns_per_tick` reads as 0, while every declared value is left in place so re-arming a single ceiling is still a value edit rather than a code change. Off by default, because a kernel upgrade must not silently disarm a ceiling the Chair set |
| `[budget]` | `max_running_per_dept` | 0 (no cap) | runs a department may have in flight; `[budget.dept.<slug>]` overrides |
| `[notify]` | `command` | "" (off) | run on each heartbeat that finds something new for the Chair; `{message}` is the text (an adapter fills this in, e.g. a chat CLI) |
| `[notify]` | `dropped_marker` | "" (off) | text the command prints when it had nowhere to deliver. Exit 0 is the contract's proof of delivery, but a command that treats "nothing is configured" as a successful no-op exits 0 having delivered nothing. Name that text here and the heartbeat records a failed send and retries the digest instead of advancing its cursor. |
| `[events]` | `cooldown_s` | 300 | an event operation (`operation add --on event:<pattern>`) fires at most once per this many seconds; the runtime that saw a matching event calls `holon operation fire` |
| `[chair]` | `channels` | [] | `<platform>:<user id>` refs whose channel messages are the Chair's (H8); a runtime that fronts a channel may run Chair commands only for one of these — the broker still forbids agents every Chair command |
| `[budget]` | `max_runs_per_dept_per_day` | 0 (no cap) | runs a department may START in 24 hours; its stages wait on the board beyond it. This is the runaway bound: a department in a failure loop cannot spin for ever |
| `[budget]` | `max_results_per_dept_per_day` | 0 (falls back to `max_runs_per_dept_per_day`) | runs a department may DELIVER in 24 hours — only runs that produced a result count. This is the budget of work, and it is separate from the attempt ceiling above because the two answer different questions. Measured live 2026-11-12: `oss-growth` had 5 runs and 0 results in 24h (4 crashed, 1 timed out) while its seven scheduled operations could not start, because the failures had spent the allowance the operations needed. A body that ran and REPORTED a failure did its job; a body that died produced nothing and must not be charged for work nobody received |
| `[budget]` | `results_cap_blocks` | `true` | whether the **results** ceiling stops work. `true` is the behaviour every instance had before the key existed. `false` keeps the ceiling as a thing to REPORT and takes it out of `over_budget()`, so a department that has delivered its allowance keeps working; the concurrency and attempt ceilings are unaffected either way, because those are runaway bounds and the results ceiling is not. Measured live 2026-11-16: `executive` sat at 12 of 12 delivered with **109 ready stages waiting**, and `community-loo` at 40 of 12 with 52 — two departments shut out of their own work by their own success |
| `[budget]` | `tokens_per_run` | 0 (no cap) | per-run token cap compiled into `policy.json` (H5); `[budget.dept.<slug>]` then `[budget.employee.<id>]` override, last wins. **It binds only where the driver declares a `usage_line`** — that regex is the only thing that records `tokens_in`/`tokens_out` on a run, and `drivers.execute` expects a harness that ran out of budget to be killed with the reason on stderr. On a driver with no `usage_line` nothing measures the tokens, so the cap cannot stop anything and this dial is advisory. Measured live 2026-11-16: 781 runs across the four drivers in use, **not one carrying a cost**, while the one adapter that does declare it was not in use. `holon lint` reports `adapters.usage_line` for any adapter that neither declares it nor says why not |
| `[budget]` | `cost_per_run` | 0.0 (no cap) | per-run cost cap in the invoice currency. Same overrides, and **a stronger precondition than `tokens_per_run`**: reporting *tokens* is not enough -- the harness must also print a cost figure (`total_cost_usd` or `cost` in its JSON summary) for the kernel to record. `usage_from_lines`, the per-call path a driver's `usage_line` takes, always yields `cost = None`, so a driver that reports tokens through a usage line still records no cost. Measured live 2026-11-16: `execute` and `verify` runs carry 218K and 474K tokens between them and **not one row in the table has a cost** -- the harnesses in use write `learnings`/`summary`/`proposals` in `result.json` and no cost field at all. Until one does, this dial cannot bind and is advisory |
| `[scope]` | `roots` | [] | paths every employee may work in beyond its work's workdir; `[scope.dept.<slug>]` adds a department's own (§8) |
| `[scope]` | `commands` | [] | extra shell commands every stage may use (a sandboxing harness grants them) |
| `[scope]` | `act_commands` | [] | extra commands for the execute stage only |
| `[checks]` | `commands` | [] | commands the kernel runs in the workdir after every execute; `[checks.dept.<slug>]` and `[checks.class.<task_class>]` add their own (§9) |
| `[checks]` | `timeout_s` | 600 | per check command |
| `[lanes]` | `fast` | true | allow the fast lane (§10); off sends all work through the full pipeline |
| `[lanes]` | `script_timeout_s` | 600 | how long the kernel lets a script operation run |
| `[lanes]` | `max_body_firings_per_day` | 4 | how many times a day an operation may fire before a body-waking lane is refused. A body on every firing is the most expensive mistake the system can make: a `*/5` job is 288 sessions a day. The bound is the arithmetic, not the classifier's opinion, so it holds whether or not a decision model is configured; `--why` is the escape |
| `[lanes]` | `external_p_max` | 0.5 | the decision model's probability that a job reaches outside the organization above which intake runs it full and an operation is floored at G3 |
| `[classifier]` | `url`, `model`, `key_file` | "" (off) | the decision endpoint, the model for choice and yes/no questions, and the 0600 file its key is read from (§10) |
| `[classifier]` | `noul_model` | "" | an optional cheaper yes/no-only model, used when every question is yes/no (the rubric judge) |
| `[classifier]` | `key_var` | "" | the variable name to read from a key file that holds MANY pairs, so an unrelated provider's token is not sent: the one named pair wins, and a single-pair file is taken as itself |
| `[classifier]` | `timeout_s` | 15 | per decision call; a timeout is "no opinion" and takes the safe default |
| `[classifier]` | `min_confidence` | 0.8 | below it, a lane or routing choice falls back to the safe default (full, or the executive) |
| `[classifier]` | `pass_p` | 0.85 | the probability every rubric criterion must reach for a result to close without a verifier |
| `[classifier]` | `pass_p_by_model` | {} | per-model thresholds, consulted instead of `pass_p` when the model that ANSWERED is a key here (exact id, or the stem if the id carries a tag). Two models' probabilities are not on one scale (the live instance pins pplx-flash-v13-q4 at 0.62 and d3-nano at 0.5) — so reusing the primary's bar moves every boundary on the day the fallback starts serving. Unknown model takes `pass_p`; a judge that raises closes no work, so an unresolvable threshold must not become a second outage |
| `[metrics]` | `rubric_agreement_min` | 0.8 | the share of rubric-passed results a sampled verifier also passes; below it the department retro is due |
| `[isolation]` | `agent_user` | "" (off) | the Unix user agents run as (§11); off, they run as the kernel's user and `holon doctor` warns |
| `[isolation]` | `broker`, `runner` | `@holon-broker-<instance>`, `@holon-runner-<instance>` | the abstract Unix socket names of the broker and the runner |
| `[isolation]` | `grants` | [] | trees the agent user may write beyond the departments' `[scope]` roots (workdirs, harness homes) |
| `[isolation]` | `reads` | [] | trees it may only read (beyond the kernel distribution and the drivers' binaries) |
| `[classifier]` | `fallback_url`, `fallback_model`, `fallback_key_file`, `fallback_timeout_s` | "", "", "", 330 | a second decision endpoint for decisions that can wait (the rubric judge, inside a dispatch), tried when the first fails; never on the Chair's terminal or the heartbeat |
| `[smoke]` | `checks` | [] | `[[smoke.checks]]` tables (`name`, `cmd`, `critical`, `timeout`, `reason`) for everyone; `[[smoke.dept.<slug>.checks]]`, or `[smoke.dept.<slug>] file` (a TOML file of `[[checks]]` kept with the department's code), per department (§13) |
| `[smoke]` | `every_min` | 30 | how long smoke results stay fresh; `holon doctor` re-runs them after that |
| `[smoke]` | `timeout_s` | 60 | per check, unless it sets `timeout` |
| `[playbooks]` | `refine_after` | 5 | runs on one playbook version before its refinement is due anyway (§12) |
| `[playbooks]` | `min_judged` | 2 | judged results a criterion needs before a low average makes refinement due |
| `[playbooks]` | `class_after` | 3 | verified results in a department's task class before its first playbook is written |
| `[objectives]` | `review_every_days` | 7 | an objective is reviewed when its pool finishes a cycle, and at least this often while anything moves |
| `[classes]` | `org`, `<dept slug>` | (any) | the task classes work may carry, organization-wide and per department; agents proposing work with another class breach the contract, `holon doctor` warns about open work outside it. Track records (novelty floors, earned authority, sampling) accrue per class, so a small shared taxonomy is what lets trust grow |

**Reading and changing it.** `holon config show` publishes every key above with its effective
value and whether `holon.toml` sets it or the kernel's default applies, plus the keys the file
carries that the kernel does not read (a typo, or a setting from another version).
`holon config set SECTION KEY VALUE` changes one: the value is typed by the value already in
force (so `budget_chars` cannot become a string), the file's comments and every other key survive,
and a change that would not parse is refused rather than written. Nested tables
(`[scope.dept.<slug>]`, `[budget.employee.<id>]`) are read but not set here: they travel with a
department's archive (`holon dept export`/`import`).


# SECTION E-EVIDENCE

# FILE: research/audits/context-pack-2026-11-23-telegram-surface/E-EVIDENCE.md (lines 1,94)

# E-EVIDENCE — what has been measured, by what, and what it bounds

Every row names its producer. The producer script is `measure_surface.py` in this directory; its
raw output is `E-MEASURED.txt`. Evidence classes: **`[LIVE]`** read from the running instance or
the live provider during this round; **`[CODE]`** read from the working tree at `main 849efee`;
**`[LOG]`** read from a service's own journal or log file; **`[UNMEASURED]`** named as not
measured, so no recommendation is calibrated to it.

## E1 — bot identity and inbound liveness `[LIVE]`

| measurement | value | population / basis | owner |
|---|---|---|---|
| `@ip_holonc_bot` `getMe` | `ok=true`, name `Holon Conversational`, `can_join_groups=true` | one call per token | `measure_surface.py` |
| `@ip_holon_bot` `getMe` | `ok=true`, name `Holon AgenticOS`, `can_join_groups=true` | one call per token | `measure_surface.py` |
| webhook, both bots | `url=''`, `pending_update_count=0` | one `getWebhookInfo` per token | `measure_surface.py` |
| poller probe, conversational | empty result, **no `409 Conflict`** | one `getUpdates` with an offset past every update; Telegram answers 409 to a second consumer while one polls | `measure_surface.py` |
| poller probe, agenticos | empty result, **no `409 Conflict`** | same probe | `measure_surface.py` |
| private chat with the operator | exists on both (`type=private`) | one `getChat` per token | `measure_surface.py` |

**What this bounds:** neither bot has an inbound consumer *at the moment of measurement*. It does
not bound whether one ran earlier — E2 is that evidence — and it does not bound delivery: an
outbound `sendMessage` needs no consumer.

## E2 — when each consumer stopped `[LOG]`

| measurement | value | owner |
|---|---|---|
| dashboard unit's last journal line | `Nov 21 09:43:47 omarchy python3[<pid>]: holon-telegram: getUpdates failed: The read operation timed out` | `journalctl --user -u holon-telegram-dashboard.service` |
| dashboard unit's journal tail | 15 consecutive `getUpdates failed: The read operation timed out` lines, 09:10:00 → 09:43:47 | same |
| heartbeat unit's last journal line | `Nov 21 09:16:14 … holon-tick.service: Consumed 5.530s CPU time over 13.711s wall clock time` | `journalctl --user -u holon-tick.service` |
| same journal, immediately before | ten `Unit process <pid> (python3) remains running after unit stopped` lines | same |
| `$HOLON_HOME/telegram-offset` | mtime `2026-11-21 08:56:45`, value `286936118`, age 43.0 h | `measure_surface.py` |
| gateway log, last Telegram lines | `2026-11-20T23:03:12Z ERROR Telegram poll failed — the bot token may be revoked` (4th occurrence all-time); adapter start lines end `2026-11-20T02:39:42Z` | `~/.operant/logs/gateway.log` |
| gateway log, still live | cron jobs executing and delivering at `2026-11-22T22:20:00Z` | same |

**What this bounds:** the process died, not the credential — E1 shows both tokens still answer
`getMe`. The gateway's `poll failed — the bot token may be revoked` line is the gateway's own
wording for a failed poll; the live `getMe` in E1 contradicts the "revoked" reading.

## E3 — the clock and the sending path `[LIVE]` `[CODE]`

| measurement | value | owner |
|---|---|---|
| `.clock/last_tick` | fresh (same minute as measurement) | `measure_surface.py` |
| who ticks | `operant-gateway` — its log: `holon clock organ: tick every 2 minutes, home: $HOLON_HOME` | `~/.operant/logs/gateway.log` |
| that process's token | the agenticos token (`~/.operant/.env`: `TELEGRAM_BOT_TOKEN`; `operant.toml`: `telegram_token`) | `measure_surface.py` |
| adapter precedence | env → `$HOLON_HOME/telegram.json` → `~/.config/holon/telegram.json` → checkout placeholder | `holon_telegram.py::_config` `[CODE]` |
| `$HOLON_HOME/telegram.json` | **absent** | `measure_surface.py` |
| `[notify] command` | `python3 <checkout>/adapters/telegram/holon_telegram.py deliver --message {message} --digest-json {digest_json}` | `$HOLON_HOME/holon.toml` |
| `[chair] channels` | one entry, `telegram:<user id>` (value withheld from this pack) | same |
| notify events | 2,116 rows; newest `2026-11-22T22:21:42Z` note `'2 items'` | `work.db` `events` |
| `settings.notify_ts` | `2026-11-22T22:27:43Z` | `work.db` `settings` |

**What this bounds:** the digest is being produced and recorded as sent every few minutes, on
whichever bot the ticking process's environment names. It does not bound whether the phone
received it — no read receipt exists on either side.

## E4 — the organisation the surface would show `[LIVE]`

Population: `work.db` at `~/holon/execution/runtime/work.db`, opened `mode=ro&immutable=1`; no
WAL replay, so **every count is a lower bound**. Basis: rows present in the main file at
2026-11-22 22:28 UTC. Selection constraint: none beyond the file itself.

| measurement | value |
|---|---|
| tasks by status | `done` 2,580 · `cancelled` 1,803 · `ready` 339 · `failed` 279 · `open` 255 |
| ready by stage | `plan` 133 · `retro` 88 · `research` 54 · `approve` 31 · `repair` 29 · `shape` 3 · `verify` 1 |
| departments | 11 (10 active, 1 closed) |
| employees | 29 non-retired (24 `active`, 5 `probation`) |
| messages by kind | `proposal` 1,367 · `request` 31 · `channel` 14 · `question` 12 · `dm` 5 · `answer` 4 |
| unacknowledged by target | `dept:executive` 489 · `dept:freelance-agency` 274 · `dept:career-pipeline` 260 · `dept:platform-ops` 41 · `dept:tools` 30 · `dept:oss-growth` 27 |
| schedules | 103 enabled / 38 disabled; newest `last_run_at` `2026-11-22T22:15:37Z` |

## E5 — the health checks and what they fired `[CODE]` `[LIVE]`

| measurement | value | owner |
|---|---|---|
| checks in `_telegram_surface` | `telegram.token` (error), `telegram.unreachable` (warning), `telegram.buttons` (error), `telegram.serve` (error), `telegram.contract` (error) | `holon/integrity/doctor.py:445-613` `[CODE]` |
| `telegram.buttons` implementation | `systemctl --user is-active holon-telegram-dashboard.service` — no assertion that any consumer exists | same |
| waived `telegram.serve` incidents | 2 (`tsk_01M7VEBM6XYAS0FS81WPXYD6MS`, `tsk_01M8034KZEXHVV3KRXPBX7XYRJ`) | `work.db` `settings` `[LIVE]` |
| waiver text | `the doctor check \`telegram.serve\` has no [checks.class] entry, so no command-decidable guard can exist` | same |
| `doctor_ts` | `2026-11-22T22:00:11Z` | same |
| doctor runnable in this round | **no** — the round ran inside a read-only sandbox and `holon doctor` aborts with `OperationalError: unable to open database file`, so no fresh doctor verdict is packed | this round |

## E6 — what is explicitly NOT measured

| item | why it matters |
|---|---|
| whether the operator's phone received the last digest | no delivery receipt exists on either side; only `returncode == 0` from the sender |
| A5 partial-delivery duplication | today's digest is 2 items; the 202-row case that produced it is not present, so the class is not exercised |
| A6 (the heartbeat flock held through Telegram) | kernel-side, outside this adapter; not traced this round |
| B12 (`telegram_dm_topics_enabled` declared then discarded) | gateway-side; the key is still present in `operant.toml` |
| the gateway's own poll loop | other stack (law 10); read only far enough to establish that it stopped |
| end-to-end tap round trip | would require starting a poller, which is a write to the live system and was not done |

# FILE: research/audits/context-pack-2026-11-23-telegram-surface/E-MEASURED.txt (lines 1,33)

== bot identity and inbound liveness ==================================
[holon-conversational:~/.config/holon/telegram.json]
   token    : present (46 chars, value withheld)
   getMe    : ok=True @ip_holonc_bot name='Holon Conversational'
   webhook  : url='' pending=0
   inbound  : NO poller (empty, no conflict)
[holon-conversational:$HOLON_HOME/telegram.json] no token present at that location
[holon-agenticos:~/.operant/.env]
   token    : present (46 chars, value withheld)
   getMe    : ok=True @ip_holon_bot name='Holon AgenticOS'
   webhook  : url='' pending=0
   inbound  : NO poller (empty, no conflict)
[environment:TELEGRAM_BOT_TOKEN] no token present at that location

== instance state =====================================================
[$HOLON_HOME/telegram-offset] mtime=2026-11-21 08:56:45 value='286936118' age=43.0 h
[systemd unit] holon-telegram-dashboard.service present=True
[work.db] read-only, immutable=1 (no WAL replay; counts are lower bounds)
[tasks by status] done=2580, cancelled=1803, ready=339, failed=279, open=255
[tasks ready by stage] plan=133, retro=88, research=54, approve=31, repair=29, shape=3, verify=1
[departments] 11  [employees non-retired] 29
[messages by kind] proposal=1367, request=31, channel=14, question=12, dm=5, answer=4
[messages unacked by target] dept:executive=489, dept:freelance-agency=274, dept:career-pipeline=260, dept:platform-ops=41, dept:tools=30, dept:oss-growth=27
[schedules] enabled=103 disabled=38
[schedules] newest last_run_at=2026-11-22T22:15:37.038588Z (now=2026-11-22T22:28:45+00:00)
[settings] notify_ts=2026-11-22T22:27:43.479579Z
[events] notify rows total=2116 (entity='notify', entity_id='chair')
   2026-11-22T22:21:42.875629Z note='2 items'
   2026-11-22T22:19:40.932671Z note='4 items'
   2026-11-22T22:17:42.019910Z note='6 items'
   2026-11-22T22:11:37.907223Z note='2 items'
   2026-11-22T22:09:46.890036Z note='1 items'
[tasks whose title mentions telegram] failed/None, done/verify, ready/approve, done/plan, done/execute, ready/retro

# SECTION F-ANALYSIS

# FILE: adapters/telegram/holon_telegram.py (lines 1,958)

#!/usr/bin/env python3
"""Holon ⇄ Telegram: the Chair's phone as a control surface (docs/design/2026-10-23).

Two directions, one process, and it holds the Chair's key seat:

  **out.** the kernel's heartbeat shells `[notify] command` with `{message}` and
  `{digest_json}` substituted. This is that command: it renders the digest as a Telegram
  message with one inline button per row, so a Chair reads "what needs me" and presses it
  instead of answering a wall of hashes.

  **in.** a `getUpdates` long-poll loop answers slash commands and `callback_query`
  button presses. There is **no new auth in here**: an inbound update is offered to the
  kernel's own `holon chair-check <telegram:id>`, and the actor gate is enforced where the
  command RUNS (`security.principal()` on the process, which is this process — outside
  every sandbox, holding the Chair key).

Law 2 is why none of this lives under `holon/`: Telegram is a harness, and the kernel
names no harness. This adapter is to the kernel what `adapters/notion/` is — a sibling
that speaks a platform and knows nothing about Holon's internals beyond its CLI.

## Why a placeholder bot, and the one thing only you can do

A Telegram bot **cannot start a conversation** with a human: `getUpdates` returns nothing
until you send it `/start` once. The token below is a placeholder (`<bot-token>` from
`telegram.json`), so this file is complete and tested against a FAKE api (see
`adapters/telegram/README.md`) long before any token exists. When you create a bot with
@BotFather and put its token in `telegram.json`, send `/start` to it once and the surface
is live — with no code change.

## What you can do with it

| You press | The kernel runs | What you get |
|---|---|---|
| `/status` | `holon status` | how the organisation is: work, stages, what awaits you |
| `/board` | `holon task list --stages --status ready` | the ready stages, grouped, with a button each |
| `/approvals` | `holon plan queue` | every plan awaiting your yes/no, with **Approve** and **Reject** buttons |
| `/digest` | `holon --json notify`-shaped rows | what needs you now, with a button per row |
| `/msg <id> <text>` | `holon msg reply <id> <text>` | an answer to a body that asked |
| `/board`, then a row's **Show** | `holon task show <id>` | that one row in full |
| an **Approve** button | `holon plan approve <id>` | the plan is approved; the message edits to say so |
| a **Reply** button on a question | a two-step prompt, then `holon msg reply` | your answer reaches the body that asked |

### Modals: there is no such thing in Telegram, and here is the honest equivalent

There are no modal dialogs in the Bot API. There is `answerCallbackQuery` with
`text` (a 200-character toast), and there is `editMessageText` (the message rewrites
itself in place). Those two are equivalent to a modal for everything this surface does:
a press toasts "approve this? tap again to confirm" and the second press does it, which
is the second gate a destructive action needs (finding R4 in the
2026-10-24 red-team audit) and it is the reason EVERY mutating action takes two taps.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import time
import tomllib
from pathlib import Path

# ── make this runnable from ANY working directory ────────────────────────────
# This file is a script inside the checkout, not an installed module: when it runs as
# `python3 <path>/holon_telegram.py`, sys.path[0] is the adapter's own directory, so
# `import holon` fails unless the caller happens to set PYTHONPATH. It runs from two places
# that do not -- a systemd unit and the kernel's own `[notify]` subprocess -- and both
# failed with ModuleNotFoundError until this bootstrap existed. The checkout root is two
# levels up (adapters/telegram/ -> adapters/ -> root); it is added only if import fails, so
# an installed package and a test that already has the path are unaffected.
try:
    from holon.core import vocab
except ModuleNotFoundError:                                   # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from holon.core import vocab

# The renderer is a sibling module, and it is imported by PATH rather than by name. A plain
# `import render` works only when this file is run as a script (sys.path[0] is then the
# adapter directory); it fails the moment anything imports this file as a module -- which is
# exactly what the tests do, and what a future `holon adapter` entry point would. Loading the
# file next to this one needs no path at all.
def _load_renderer():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holon_telegram_render", Path(__file__).resolve().parent / "render.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_render = _load_renderer()
from urllib.error import URLError
from urllib.request import Request, urlopen

# Telegram's API is IPv4-only FROM HOSTS LIKE THIS ONE. The Wi-Fi router advertises an
# IPv6 default route (RA) the ISP does not carry: getaddrinfo returns the AAAA record
# first, the SYN leaves and never comes back, and urlopen's connect sits in SYN-SENT until
# its timeout. Measured 2026-11-20: the serve spent every poll cycle waiting out a 30 s
# IPv6 connect, so its sends (including the two-tap confirmations) failed or arrived
# minutes late while the process read "active" and the offset never moved -- taps went
# unanswered with no trace anywhere. Filter to IPv4 here: this adapter's whole job is
# speaking to one API, and the holon CLI subprocess it spawns makes no network calls of
# its own.
import socket as _socket
_orig_getaddrinfo = _socket.getaddrinfo


def _ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    return _orig_getaddrinfo(host, port, _socket.AF_INET, type, proto, flags)


_socket.getaddrinfo = _ipv4_getaddrinfo

# The distribution the adapter serves, resolved from where it was installed rather than
# pinned: an adapter that named a checkout would die when the checkout moved, which is
# the 2026-10-21 rule applied to a second place. `PYTHONPATH=<dist>` is how the kernel's
# own launcher is meant to be imported from anywhere.
HERE = Path(__file__).resolve().parent
# Runtime state (the poll offset) lives in the INSTANCE, never in this tracked checkout.
OFFSET = Path(os.environ.get("HOLON_HOME") or Path.home() / "holon") / "telegram-offset"
DIST_ROOT = HERE.parent.parent            # <dist>/adapters/telegram → <dist>
if str(DIST_ROOT) not in sys.path:
    sys.path.insert(0, str(DIST_ROOT))

CFG = HERE / "telegram.json"               # {"bot_token": "...", "timeout_s": 25}

# The two-tap rule. EVERY mutating action — an approve, a reject, a reply — asks for a
# second tap, because a single mis-tap on a phone destroys work and there is no undo.
# Measured: this is the whole of finding R4, and the second tap is the cheapest fix for it.


# ── the transport, injectable for tests ────────────────────────────────────────

class FakeApi:
    """What the tests use: records the calls instead of sending them."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict]] = []
        self.updates: list[dict] = []

    def call(self, method: str, payload: dict) -> dict:
        self.sent.append((method, payload))
        if method == "getUpdates":
            return {"ok": True, "result": self.updates}
        return {"ok": True, "result": {"message_id": len(self.sent)}}

    def send(self, method: str, payload: dict) -> dict:
        return self.call(method, payload)


class Telegram:
    """The real Bot API, and the only place this file speaks HTTP."""

    def __init__(self, token: str, timeout_s: int = 30) -> None:
        self.token, self.timeout = token, timeout_s

    def _post(self, method: str, payload: dict) -> dict:
        body = json.dumps(payload).encode()
        req = Request(f"https://api.telegram.org/bot{self.token}/{method}", data=body,
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode())
        except (URLError, OSError, ValueError) as e:
            # A network failure is not a reason to take the AOS down with it, and it is
            # not a reason to lie either: the caller sees `ok: False` and the digest stays
            # owed. Measured live 2026-11-12: four sends failed in a row with "Network
            # error" and the kernel's own retry (OS-5) held the cursor — the adapter does
            # not have to.
            #
            # But a silent failure is its own defect: measured 2026-11-20, the serve could
            # not reach the API (an IPv6 black hole) and every send returned ok:False with
            # no trace, so the Chair's taps went unanswered and nothing anywhere said why.
            # One stderr line -- the journal carries it, and `journalctl -u
            # holon-telegram-dashboard` is where the next reader looks.
            sys.stderr.write(f"holon-telegram: {method} failed: {e}\n")
            return {"ok": False, "description": str(e)}

    def call(self, method: str, payload: dict) -> dict:
        if method == "getUpdates":
            payload = {**payload, "timeout": self.timeout}
        return self._post(method, payload)

    def send(self, method: str, payload: dict) -> dict:
        """The transport, addressed the way the caller compares it.

        `deliver` reads `.get("ok")` off the result, so this returns the answer rather than
        None. It used to return None because the class only defined `call`: every outbound
        send from `deliver` raised AttributeError before it could report anything, which is
        the same "the digest is owed and nobody is told" defect in a different coat.
        """
        return self.call(method, payload)


# ── the kernel seam ───────────────────────────────────────────────────────────

class Holon:
    """Every Holon call is a CLI subprocess, run as this process's kernel user.

    That is deliberate and it is the whole trust story: `security.principal()` resolves
    the process holding the Chair key, so an adapter that runs as the kernel's user
    outside every sandbox speaks AS the Chair, and a body (which runs as the sandboxed
    agent user, holding a run token) never can. No auth code here means no auth to get
    wrong here.
    """

    def __init__(self, home: str | None = None, api=None) -> None:
        self.home = home or os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
        self.api = api      # injected by tests; the real path uses subprocess

    def run(self, *argv: str) -> str:
        cmd = [sys.executable, "-m", "holon", "--home", self.home, "--json", *map(str, argv)]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=str(DIST_ROOT),
                           env={**os.environ, "PYTHONPATH": str(DIST_ROOT)})
        # A NON-ZERO EXIT IS NOT ALWAYS A FAILURE. `holon doctor` exits 1 when it has findings --
        # that is its whole job -- so treating returncode as "no answer" threw away the report
        # exactly when there was the most to report. Measured live 2026-11-18: `doctor` exited 1
        # with 23 errors and 1288 guard warnings, `run()` returned "holon doctor failed:", and the
        # [Health] screen read "Nothing needs you. No findings right now." -- a surface that says
        # healthy BECAUSE the system is sick, which is the worst inversion available.
        #
        # The rule: a command that produced parseable JSON on stdout answered, whatever it exited
        # with. Only a stdout that is not JSON is a failure, and then the stderr is the report.
        if p.stdout.strip().startswith(("{", "[")):
            return p.stdout
        return f"holon {argv[0] if argv else '?'} failed (exit {p.returncode}): {(p.stderr or p.stdout or '')[:800]}"

    def json(self, *argv: str):
        try:
            return json.loads(self.run(*argv))
        except (ValueError, Exception):
            return {}

    def actor(self, identity: str) -> str | None:
        """Who this channel identity is, per the kernel's ONE rule (R5).

        None means THE KERNEL DID NOT ANSWER -- a different fact from "you are not the
        Chair", and the two must not render the same. The old code returned "anonymous" for
        both, so an outage told the operator their channel was not the Chair's: a failure
        that accuses the reader instead of reporting itself. `chair-check` also publishes a
        `chair` boolean (cli.py:526); it is not used here because the actor string is what
        every caller compares, and the boolean is the kernel's answer to the same question.
        """
        try:
            raw = self.run("chair-check", identity)
        except Exception:
            return None
        try:
            return json.loads(raw).get("actor") or None
        except ValueError:
            return None


# ── rendering: a row becomes a button ─────────────────────────────────────────

def render_digest(rows: list[dict]) -> tuple[str, list[list[dict]]]:
    """`digest_rows()` -> Telegram text + inline keyboard.

    THE RENDERER LIVES IN `render.py` AND THIS IS ITS ONLY CALLER. Two renderers for one
    surface is how a fix lands on the path nobody uses: this function used to build the
    whole digest itself, and it was the copy the live unit ran while the better one sat in a
    design document. It now delegates, so there is one place where a row becomes a line.

    What it keeps, because only the adapter knows it: the kernel's grouping order and the
    callback namespace the rest of this file routes on. Everything about *shape* -- budgets,
    pagination, the array-of-rows keyboard, plain language, the absence states -- belongs to
    the renderer and is tested there (`tests/test_tg_render.py`).
    """
    return _render.screen("inbox", rows)




def _escape_markdown(text: str) -> str:
    """Make kernel text safe to send with `parse_mode=MarkdownV2`.

    The escape set below IS MarkdownV2's special-character set, and `deliver` sends with that
    parse mode. The two have to agree: this escaped for V2 while the send said `Markdown`
    (legacy, which consumes only the five characters `* _ ` [`), so every backslash this
    escaped in front of a dash, a bracket or a full stop reached the operator as itself, and
    the digest showed a stray backslash in every other line. The mode is what makes an escape
    an escape.

    The renderer's own headings use `*emphasis*, and those must stay live. Everything else
    arrives from the kernel -- a title, an intent, a failure reason -- and can contain any of
    Telegram's Markdown characters. One unbalanced backtick is enough: the live digest carried
    `` `holon doctor` `` and the API refused the whole message with
    "can't parse entities: Can't find end of the entity starting at byte offset 609", which is
    a silent loss from the reader's side and a failed send from ours.

    Rather than escape the content and then un-escape the renderer's markup, this escapes
    everything and then restores the renderer's own heading markers, which are the only
    intentional markup in a digest: a line that begins and ends with `*`. V2 reads such a pair
    as bold, so the heading survives the mode it is sent under.
    """
    escaped = re.sub(r"([_*`\[\]()~>#+\-=|{}.!])", r"\\\1", str(text or ""))
    # the renderer's section headings: a whole line wrapped in single asterisks. The escape
    # pass above turned those markers into `\*`, so restore the PAIR on any line that is
    # nothing but an emphasised phrase -- the only intentional markup in a digest.
    return re.sub(r"(?m)^\\?\*(.+?)\\?\*$", r"*\1*", escaped)


def _fit(text: str, key_rows: list[list[dict]]) -> list[tuple[str, list[list[dict]]]]:
    """Split one message into Telegram-sized pieces, keeping every button.

    Buttons are never dropped: a row whose buttons do not fit starts a new message, and a
    message's nav row is repeated on each piece so the reader can always move. Text is cut on a
    line boundary, because a subject cut mid-word is worse than a subject cut short.
    """
    out: list[tuple[str, list[list[dict]]]] = []
    lines = text.split("\n")
    # key_rows is parallel to the non-nav rows the renderer emitted; the nav rows are appended
    # last, and THERE MAY BE MORE THAN ONE (the renderer's `_with_nav` emits a paging row and a
    # home row). Stripping only the last one made a nav row look like content, so it was
    # distributed among the bullets and a real row lost its place -- which is how the button
    # count came out short. Strip every trailing nav row.
    def _is_nav(row: list[dict]) -> bool:
        return bool(row) and all(b.get("callback_data", "").startswith("nav:")
                                 for b in row)

    nav: list[list[dict]] = []
    while key_rows and _is_nav(key_rows[-1]):
        nav.insert(0, key_rows.pop())
    content = list(key_rows)
    # THE LINE/ROW MAP IS NOT 1:1. `render_digest` once emitted exactly one button row per
    # bullet line, and `_fit` relied on that. The renderer does not: the incidents screen emits
    # one row per GROUP and one per ITEM beneath it, so 6 bullet lines carried 12 rows and half
    # the buttons were silently dropped -- `sum` counted 18 produced and 7 delivered. So the
    # rows are distributed by PROPORTION of the lines that carry bullets, and any remainder is
    # appended to the last piece, where the subject it belongs to already sits.
    bullet_idx = [i for i, l in enumerate(lines) if l.startswith("• ")]
    per_line: dict[int, list[list[dict]]] = {}
    if bullet_idx and content:
        # rows that belong to a bullet line, in order; a screen with more rows than bullets
        # gives each bullet the rows its position implies and leaves the rest to the tail.
        base, extra = divmod(len(content), len(bullet_idx))
        at = 0
        for n, li in enumerate(bullet_idx):
            take = base + (1 if n < extra else 0)
            per_line[li] = content[at:at + take]
            at += take
        # whatever the proportion did not place (a screen that emits trailing rows with no
        # bullet at all) goes to the last bullet line rather than vanishing.
        if at < len(content) and bullet_idx:
            per_line[bullet_idx[-1]] = per_line[bullet_idx[-1]] + content[at:]

    ki = 0
    cur: list[str] = []
    cur_keys: list[list[dict]] = []
    size = 0

    def flush():
        nonlocal cur, cur_keys, size
        if not cur:
            return
        out.append(("\n".join(cur), cur_keys + nav))
        cur, cur_keys, size = [], [], 0

    for line_no, line in enumerate(lines):
        cost = len(line) + 1
        # a line that belongs to a row with buttons takes that row's buttons with it
        row_keys = per_line.get(line_no, [])
        # `inline_keyboard` is an ARRAY OF ROWS: [[button, ...], [button, ...]]. A row is
        # appended whole, never spliced in -- extending here produced [btn, btn, [nav]] for
        # every input, which is a bare button where Telegram requires an array, and it
        # rejected every real digest. Proven by running _fit on three rendered rows.
        row_buttons = len(row_keys)
        # The budgets belong to the renderer and live there; reading them from this module's
        # globals raised NameError on the first real `deliver`, which no test caught because
        # every test that exercises `_fit` imports it through a path that also loaded render.py.
        if cur and (size + cost > _render.MAX_MESSAGE_CHARS
                    or sum(len(r) for r in cur_keys) + row_buttons > _render.MAX_BUTTONS):
            flush()
        cur.append(line)
        # `row_keys` is a LIST OF ROWS, and `cur_keys` is a list of rows -- so it extends. The
        # earlier `append` nested a list inside the keyboard (`[[btn, btn]]` became
        # `[[[btn, btn]]]`) and made the button budget count rows as one button each, which is
        # the other half of why the count came out short.
        if row_keys:
            cur_keys.extend(row_keys)
        size += cost
    flush()
    return out or [("Nothing needs you.", nav)]

# ── the session: what a press does ────────────────────────────────────────────

class Bot:
    """Long-poll, route, render. No state beyond the poll offset and the two-tap gate."""

    def __init__(self, api, holon: Holon, offset_file: Path) -> None:
        self.api, self.k, self.offset_file = api, holon, offset_file
        # A press is either CONFIRM (tap the same button again) or INPUT (type the answer).
        # They are different modes because they ask different things of the same person, and
        # a telegram message carries either a button press or typed text, never both.
        self.pending: dict[int, dict] = self._load_pending()
        # A nav stack per chat: every screen you visit is remembered, so `back` means the
        # screen you came from rather than a second Home button. One list of names, one entry
        # per visit, no persistence across restart -- a chat that loses its stack re-enters at
        # home, which is where a first message goes anyway.
        self._nav_stack: dict[int, list[str]] = {}

    # ── the pending state, across a restart ─────────────────────────────────
    #
    # An armed confirmation used to live only in memory, so a unit restart between the
    # first and second tap silently discarded it: the Chair pressed [Approve], the service
    # restarted, they pressed it again and got "Press again to confirm" instead of an
    # approval -- with no explanation and no way to tell a lost tap from a slow one.
    #
    # It rides beside the offset (one small JSON file in $HOLON_HOME, mode 0600 by
    # construction because the offset's own directory is private) and is written on every
    # change to `pending`. A corrupt or unreadable file means "nothing is armed", which is
    # the same state as a fresh start and therefore safe to fall back to.
    def _pending_file(self) -> Path:
        return self.offset_file.with_name(self.offset_file.name + "-pending")

    def _load_pending(self) -> dict:
        try:
            raw = json.loads(self._pending_file().read_text())
            if isinstance(raw, dict):
                return {int(k): v for k, v in raw.items() if isinstance(v, dict)}
        except (OSError, ValueError, TypeError):
            pass
        return {}

    def _save_pending(self) -> None:
        try:
            self._pending_file().write_text(json.dumps(
                {str(k): v for k, v in self.pending.items()}))
        except OSError:
            # Losing the arming is recoverable (the Chair taps again); raising here would
            # take the whole poll loop down for a cache write.
            pass

    # ── outbound ──
    def deliver(self, message: str, digest_json: str) -> int:
        """The `[notify] command`: one message to every Chair channel, with its buttons.

        Returns the number of sends that FAILED, and `main` turns that into the exit code.

        WHY THE COUNT AND NOT A BARE RETURN. The kernel runs this as `[notify] command` and
        reads `returncode == 0` as "the digest was delivered", then advances its cursor so the
        rows are never offered again (service.notify). This function used to swallow every
        failure -- an empty channel list, an unreachable API, a 4096-character overflow -- and
        return None, so the Chair silently stopped receiving the digest while the audit trail
        said it was sent. Measured 2026-11-17: the live 191-row digest renders 43,152 characters
        and 194 buttons against Telegram's caps of 4,096 and 100, so this is not hypothetical.
        A send that did not happen must not be recorded as one that did.
        """
        try:
            rows = json.loads(digest_json) if digest_json else []
        except ValueError:
            rows = []
        text, keys = render_digest(rows)
        channels = (self.k.json("chair-channels").get("channels") or [])
        if not channels:
            print("telegram: no Chair channel is configured ([chair] channels); nothing was "
                  "delivered", file=sys.stderr)
            return 1
        failed = 0
        for chat in channels:
            chat_id = chat.rsplit(":", 1)[-1]
            # THE RENDERER'S TEXT, NOT THE PROSE PLUS THE RENDERER'S TEXT. `message` is the
            # kernel's own narrative -- unfiltered, so it carries the incidents too -- and the
            # renderer's view is the filtered one (what is owed: decisions and questions).
            # Sending both made the operator read every item twice, in two formats, one of them
            # the raw list the renderer exists to replace. The prose survives only where the
            # renderer has nothing to show at all.
            body = text if rows else message
            # The body is KERNEL text, and the renderer's own headings use Markdown for
            # emphasis. Telegram parses the whole message as MarkdownV2 -- the parse mode
            # `_escape_markdown` escapes for -- so a single backtick in an incident subject
            # (`holon doctor`, which the kernel emits) opens a code span that never closes and
            # the API rejects the ENTIRE message: 400 "can't parse entities". Measured on the
            # live digest, 202 rows, byte offset 609. Content-derived text is escaped; only the
            # renderer's own markers stay live.
            for chunk, chunk_keys in _fit(_escape_markdown(body), keys):
                res = self.api.send("sendMessage", {
                    "chat_id": chat_id, "text": chunk, "parse_mode": "MarkdownV2",
                    **({"reply_markup": {"inline_keyboard": chunk_keys}} if chunk_keys else {})})
                if not (res or {}).get("ok", True):
                    failed += 1
                    print(f"telegram: send to {chat_id} failed: "
                          f"{str(res.get('description'))[:200]}", file=sys.stderr)
        return failed

    # ── inbound ──
    def poll_once(self) -> None:
        res = self.api.call("getUpdates", {"offset": self._offset(), "timeout": 25})
        for u in res.get("result", []):
            # THE OFFSET ADVANCES AFTER THE UPDATE IS HANDLED, not before. It used to be the
            # first statement in the loop, which is at-most-once delivery: a crash anywhere below
            # -- a raise in `_callback`, the unit restarting mid-batch -- lost that update
            # permanently, because Telegram will not resend it and the offset on disk already
            # says it was consumed. The Chair's tap then vanished with no trace on any surface.
            # Advancing last means a crash REPLAYS the update instead, which for this surface is
            # safe: every handler is idempotent (a confirm that was already confirmed reports
            # done; an answer already sent is re-asked).
            msg = u.get("message") or {}
            cb = u.get("callback_query") or {}
            chat = (msg.get("chat") or cb.get("from", {}).get("chat") or {}).get("id") \
                or cb.get("message", {}).get("chat", {}).get("id")
            if not chat:
                self._offset(u["update_id"] + 1)
                continue
            identity = f"telegram:{msg.get('from', {}).get('id') or cb.get('from', {}).get('id')}"
            who = self.k.actor(identity)
            if who is None:
                # The kernel did not answer. Say THAT, and do not touch pending state --
                # an outage must not silently cancel a confirmation the Chair armed.
                self.api.send("sendMessage", {
                    "chat_id": chat,
                    "text": "I can't reach the organization right now.\n"
                            "This is about the connection, not about you.\n"
                            "Try again in a moment."})
                continue
            if who != vocab.CHAIR:
                self.api.send("sendMessage", {"chat_id": chat, "text": "This channel is not the Chair's."})
                continue
            text = (msg.get("text") or "").strip()
            # /cancel is the ONE slash command that must reach the pending handler first.
            # Routing it through _command made it answer "I don't know that one" AND leave
            # the confirmation armed, so the next unrelated message was eaten as a cancel.
            if text.lower() == "/cancel" and chat in self.pending:
                self._second_tap(chat, text)
            elif cb:
                self._callback(chat, cb)
            elif text.startswith("/"):
                self._command(chat, text)
            elif chat in self.pending:
                self._second_tap(chat, text)
            else:
                # A message with nothing pending used to get NO reply at all. Say what is
                # available rather than leaving the operator typing into silence.
                self.api.send("sendMessage", {
                    "chat_id": chat,
                    "text": "Send /help to see what I can do."})
            # handled: only now is the update consumed
            self._offset(u["update_id"] + 1)

    def _command(self, chat: int, text: str) -> None:
        parts = text.split()
        cmd, args = parts[0].lower(), parts[1:]
        if cmd in ("/start", "/help"):
            # One nav vocabulary for every message: the renderer's two rows (nine buttons),
            # the same the screens carry. /help had its own [Status][Approvals] pair.
            body, keys = __doc__.split("## What you can do with it")[-1], _render._nav_rows()
        elif cmd == "/status":
            # These three used to answer with `k.run` stdout -- raw kernel JSON on the
            # phone (measured: /status 5,875 B cut mid-JSON, /board 22,782 B). They take
            # the same screens the nav buttons serve: one renderer, one vocabulary.
            body, keys = self._screen("status")
        elif cmd == "/board":
            body, keys = self._screen("board")
        elif cmd == "/approvals":
            body, keys = self._screen("approvals")
        elif cmd == "/digest":
            # `--all`, because the notify cursor moves when a digest is SENT -- and a Chair
            # who asks "what needs me" wants what is still unanswered, not what has not been
            # announced. The two are different facts and the cursor tracks the second one.
            rows = self.k.json("digest", "--all")
            body, keys = render_digest(rows) if isinstance(rows, list) else ("Nothing needs you.", None)
        elif cmd == "/msg" and len(args) >= 2:
            body, keys = self.k.run("msg", "reply", args[0], " ".join(args[1:])), None
        else:
            body, keys = "I don't know that one. /help lists what I can do.", None
        # One send path, one dialect: the escape set is MarkdownV2's, so the mode must be too
        # (the same rule as deliver's send). The cut is on a line boundary and drops a dangling
        # escape half, so a long /status cannot split a `\X` pair into a 400.
        text = _escape_markdown(body)
        if len(text) > 3900:
            text = text[:3900].rsplit("\n", 1)[0] or text[:3900]
            if text.endswith("\\") and not text.endswith("\\\\"):
                text = text[:-1]
        self.api.send("sendMessage", {"chat_id": chat,
                                      "text": text,
                                      "parse_mode": "MarkdownV2",
                                      **({"reply_markup": {"inline_keyboard": keys}} if keys else {})})

    def _callback(self, chat: int, cb: dict) -> None:
        data, msg_id = cb.get("data", ""), (cb.get("message") or {}).get("message_id")
        # callback data is `namespace:action:id` -- THREE parts, and splitting it into two
        # silently turns "act:reply:msg_01M…" into the action "reply" with the id "msg_01M…"
        # glued to it, which is how a reply button ends up answering the wrong message.
        parts = data.split(":", 2)
        ns = parts[0]
        action = parts[1] if len(parts) > 1 else ""
        rid = parts[2] if len(parts) > 2 else ""
        if ns == "nav":
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            body, keys = self._screen(action, chat_key=chat)
            self.api.send("editMessageText", {"chat_id": chat, "message_id": msg_id, "text": body[:3900],
                                              **({"reply_markup": {"inline_keyboard": keys}} if keys else {})})
            return
        # EVERY mutating action takes two taps. The first one asks; the second one does.
        # (finding R4: a single mis-tap on a phone destroys work and there is no undo)
        wait = self.pending.get(chat)
        if wait and wait.get("mode") == "confirm" and wait.get("data") == data:
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "done"})
            self.pending.pop(chat, None)
            self._save_pending()
            body = self._act(data)
            self.api.send("editMessageText", {"chat_id": chat, "message_id": msg_id, "text": body[:3900]})
            return
        if ns == "open":
            # A GROUP button: "Open · 85" opens the incidents in one failure class. It has to be
            # routed BEFORE the confirm gate -- a read is not a change, and the old fall-through
            # turned it into `holon task show "doctor reports"`, which is not a task id and
            # shows nothing. That was the only way into the 216 incidents in the digest.
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            kind, key = action, rid
            if kind == "incidents":
                rows = [r for r in (self.k.json("digest", "--all", "--json") or [])
                        if _render.failure_class(r) == key]
                body, keys = _render.screen("incidents", rows, page=0)
                self.api.send("sendMessage", {"chat_id": chat, "text": body[:3900],
                                              **({"reply_markup": {"inline_keyboard": keys}}
                                                 if keys else {})})
                return
            self.api.send("sendMessage", {"chat_id": chat,
                                          "text": f"I don't know how to open {kind}."})
            return
        # A READ is not a change: `act:show` opens one item and must never arm the two-tap gate.
        # The old code sent it through the confirm branch, so "Read" asked
        # "Press again to confirm -- this changes work" about opening a document.
        if ns == "act" and action == "show":
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            body = self._act(data)
            self.api.send("editMessageText", {"chat_id": chat, "message_id": msg_id,
                                              "text": body[:3900]})
            return
        # A question wants an ANSWER, not a confirmation: the second step is typing it.
        # The renderer emits `act:answer`; this checked `action == "reply"`, a name render.py
        # stopped emitting. So every Answer button fell through to the confirm gate and then
        # to `task show` -- tapping Answer asked "Press again to confirm" and then showed the
        # item instead of asking the question. tests/test_telegram_surface.py documents the
        # rename while the handler still read the old name; that is exactly the kind of
        # cross-seam drift the button contract test now catches.
        if ns == "act" and action in ("answer", "reply"):
            self.pending[chat] = {"mode": "input", "verb": action, "id": rid}
            self._save_pending()
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"],
                                                  "text": "Send your answer."})
            self.api.send("sendMessage", {"chat_id": chat,
                                          "text": "What is your answer? Type it here (or /cancel)."})
            return
        self.pending[chat] = {"mode": "confirm", "data": data, "verb": action, "id": rid,
                              "message_id": msg_id}
        self._save_pending()
        self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"],
                                              "text": "Press again to confirm — this changes work."})
        # THE FIRST TAP MUST CHANGE THE MESSAGE YOU TAPPED. This only sent a NEW text, so on
        # a phone the tap looked dead: the screen scrolled on by one line and the button you
        # pressed still read "Approve", inviting a third tap that did nothing. Measured
        # 2026-11-20: the Chair pressed Approve and reported "nothing changed or worked".
        # Editing the tapped message in place is the one signal that cannot be scrolled past.
        confirm_text = (f"Confirm: {action} {rid}. Press the same button again, or type /cancel.")
        res = self.api.send("editMessageText", {"chat_id": chat, "message_id": msg_id,
                                                "text": confirm_text[:3900]})
        if not (res or {}).get("ok", True):
            # A message too old to edit, or already edited: say it as a new message rather
            # than leaving the tap looking dead.
            self.api.send("sendMessage", {"chat_id": chat, "text": confirm_text[:3900]})

    def _second_tap(self, chat: int, text: str) -> None:
        """A typed message either ANSWERS a pending question or CANCELS a pending tap.

        It never guesses: an answer is sent only where an answer was asked for, and
        anything else typed while a confirmation is pending cancels it.
        """
        wait = self.pending.pop(chat, None)
        self._save_pending()
        if not wait:
            self.api.send("sendMessage", {"chat_id": chat, "text": "Nothing is waiting for an answer."})
            return
        if text.strip().lower() == "/cancel":
            self.api.send("sendMessage", {"chat_id": chat, "text": "Cancelled."})
            return
        if wait.get("mode") == "input":
            body = self.k.run("msg", "reply", wait["id"], text.strip())
            self.api.send("sendMessage", {"chat_id": chat, "text": body[:3900]})
            return
        self.api.send("sendMessage", {"chat_id": chat, "text": f"Cancelled: {wait.get('verb')} {wait.get('id')}"})

    def _act(self, data: str) -> str:
        parts = data.split(":", 2)
        action = parts[1] if len(parts) > 1 else ""
        rid = parts[2] if len(parts) > 2 else ""
        if action == "approve":
            return self.k.run("plan", "approve", rid)
        if action == "reject":
            return self.k.run("plan", "reject", rid)
        return self.k.run("task", "show", rid)

    def _screen(self, name: str, page: int = 0,
                chat_key: int | None = None) -> tuple[str, list[list[dict]]]:
        """Every screen the renderer's nav row can ask for, served by the renderer.

        THE DEFECT THIS REPLACES. `_screen` handled four names -- board, approvals, digest,
        status -- and fell through to `holon status` for everything else. The renderer emits
        nine: home, inbox, incidents, approvals, people, health, back, details, refresh. So
        eight of nine buttons the reader actually taps showed a status screen, including
        [Incidents] -- the only way into the 216 incidents that make up most of the digest.
        A nav row is a promise, and eight of the nine promises were lies.

        It now asks the renderer, which owns every screen, and the kernel's rows are the only
        input: `tests/test_tg_render.py` guards what each screen renders, so this function has
        one job per screen -- fetch the rows -- and no rendering left of its own.
        """
        # remember where we are, so `back` has somewhere to go
        if chat_key is not None and name not in ("back", "refresh", "details"):
            hist = self._nav_stack.setdefault(chat_key, [])
            if not hist or hist[-1] != name:
                hist.append(name)
        if name == "digest" or name == "inbox":
            return render_digest(self.k.json("digest", "--all", "--json") or [])
        if name == "incidents":
            return _render.screen("incidents", self.k.json("digest", "--all", "--json") or [],
                                  page=int(page or 0))
        if name == "approvals":
            # The plan queue, ALL approvers -- not only the Chair-routed digest rows. The
            # screen used to read `digest --all` rows filtered to DECISION, so an approval
            # routed to a department head (the first employee with authority >= grade) was
            # invisible here while `plan queue` showed it: measured 2026-11-20, the screen
            # said "Nothing needs you" with two emp-routed approvals owed. The renderer's
            # rows are digest-shaped, so the queue rows are mapped: id/grade/title/approver.
            # The kind is the renderer's own constant, never a restated literal (surface.vocab).
            q = self.k.json("plan", "queue", "--approver", "all")
            rows = []
            for a in (q if isinstance(q, list) else []):
                if not isinstance(a, dict):
                    continue
                rows.append({
                    "text": f"G{a.get('grade')} · {a.get('work_title') or a.get('id')} "
                            f"→ {a.get('approver')}",
                    "id": a.get("id"), "kind": _render.DECISION, "action": None})
            return _render.screen("approvals", rows, page=int(page or 0))
        if name == "people":
            # `holon --json org` returns departments with their employees nested. The renderer
            # reads a FLAT list of people rows, so this is the one place the nesting is undone
            # -- the renderer must not know the kernel's shape and the kernel must not know the
            # renderer's.
            rows = []
            org = self.k.json("org")
            for dept in (org if isinstance(org, list) else []):
                for emp in ((dept or {}).get("employees") or []):
                    # The renderer reads `department` and `name` (render.py's _ROW_FIELDS).
                    # Writing `dept` here grouped every person under "Other" -- a field-name
                    # drift between two modules, which is the class of bug the button
                    # contract test exists to catch.
                    rows.append({"name": emp.get("name"), "title": emp.get("title"),
                                 "role": emp.get("title"),
                                 "department": dept.get("name") or dept.get("slug"),
                                 "status": emp.get("status")})
            return _render.screen("people", rows, page=int(page or 0))
        if name == "health":
            # `holon --json doctor` returns {"errors": n, "findings": [...]}. The real seam
            # returns `{}` on any failure, so this is normally a dict -- but a caller may hand
            # a bare list, and a screen that raises takes the whole poll loop's exception
            # handler with it. Read whichever shape arrived.
            raw = self.k.json("doctor")
            findings = raw.get("findings") if isinstance(raw, dict) else raw
            # The renderer reads `severity`/`text`; `holon --json doctor` emits
            # `severity`/`check`/`message`, and its severities are `error`/`warning` where the
            # renderer knows `critical`/`high`/`medium`/`low`/`info`. Unmapped, every finding
            # rendered as "an unnamed finding" under a grey glyph -- a health screen that says
            # nothing while 22 errors sit behind it. The adapter is the only side that knows both
            # vocabularies, so the translation belongs here rather than in the renderer.
            sev_map = {"error": "high", "warning": "medium"}
            rows = []
            for f in (findings or []):
                if not isinstance(f, dict):
                    continue
                sev = str(f.get("severity") or "").strip().lower()
                rows.append({
                    "severity": sev_map.get(sev, sev or "info"),
                    "text": f"{f.get('check') or 'finding'}: {f.get('message') or ''}".strip(),
                })
            return _render.screen("health", rows, page=int(page or 0))
        if name == "back":
            # `back` means the screen you came from. A nav row with no stack makes it a second
            # Home button, which is decoration -- two names for one screen. The stack is one
            # list per chat, pushed on every nav that is not `back`, and the stub that folded
            # `back` into `home` is what made the two identical.
            history = self._nav_stack.setdefault(chat_key, [])
            if history:
                history.pop()
                return self._screen(history[-1] if history else "home", page=page)
            return self._screen("home", page=page)
        if name in ("refresh", "details"):
            # `refresh` re-renders the current screen: it exists so a reader can poll without
            # losing their place, so it re-asks for the SAME screen rather than resetting.
            history = self._nav_stack.get(chat_key) if chat_key else None
            return self._screen(history[-1] if history else "home", page=page)
        if name == "home":
            # The home screen's "Teams · n" is derived from the digest rows' department field,
            # and digest rows carry none -- so it read "Teams · 0" for an organisation of ten
            # departments. The renderer takes the count as a kwarg for exactly this reason; the
            # adapter is the only side that can ask the kernel.
            org = self.k.json("org")
            teams = len(org) if isinstance(org, list) else 0
            return _render.screen("home", self.k.json("digest", "--all", "--json") or [],
                                  page=int(page or 0), teams=teams)
        if name == "board":
            # The board is the ready work as a LIST, not a JSON dump. These two screens were
            # the last raw `k.run` output on the surface: the operator read `{"work":
            # {"cancelled": 138...` on the phone -- the migration covered seven of nine
            # screens and left these two as kernel stdout. `--stages` is a BOOLEAN flag
            # (show stage nodes); the old code passed "ready" as its value, so the query
            # was a usage error whose error-dict rendered as an empty board.
            raw = self.k.json("task", "list", "--stages", "--status", vocab.STAGE_READY,
                              "--limit", "15")
            rows = raw if isinstance(raw, list) else []
            if not rows:
                return "Nothing is ready right now.", _render._nav_rows()
            lines = []
            for r in rows[:15]:
                if not isinstance(r, dict):
                    continue
                who = r.get("assignee") or "unclaimed"
                lines.append(f"• [{r.get('stage') or '?'}] {r.get('title') or r.get('id')}"
                             f" ({who})")
            return "Ready now\n" + "\n".join(lines), _render._nav_rows()
        if name == "status":
            # The status screen is a SUMMARY the reader can read, not the kernel's --json
            # stdout. Same defect as board: /status shipped 5,875 bytes of JSON cut at 3900.
            s = self.k.json("status")
            if not isinstance(s, dict):
                return ("I can't reach the organization right now.\n"
                        "This is about the connection, not about you.", _render._nav_rows())
            w = s.get("work") or {}
            rs = s.get("ready_stages") or {}
            lines = [f"Holon · {w.get('open', 0)} open · {w.get('waiting', 0)} waiting · "
                      f"{w.get('failed', 0)} failed"]
            if rs:
                ready = " · ".join(f"{v} {k}" for k, v in sorted(rs.items(),
                                  key=lambda kv: -kv[1]) if v)
                lines.append(f"Ready: {ready}")
            if s.get("awaiting_chair"):
                lines.append(f"{s['awaiting_chair']} item(s) need you")
            if s.get("awaiting_delegated"):
                lines.append(f"{s['awaiting_delegated']} awaiting a delegate")
            lines.append(f"{s.get('employees', 0)} employees · {s.get('departments', 0)} departments")
            return "\n".join(lines), _render._nav_rows()
        # An UNKNOWN screen name is reported, not silently served as status. A screen that does
        # not exist is a bug in the renderer or a typo in a callback, and both are real
        # findings -- rendering status here is how eight of nine buttons went unnoticed.
        return (f"I don't know a screen called {name}. This is a bug -- send /help to see what "
                f"I do know.", _render._nav_rows())

    # ── the offset, so a restart does not replay the whole history ──
    def _offset(self, next_: int | None = None) -> int:
        if next_ is not None:
            self._n = next_
            try:
                self.offset_file.write_text(str(next_))
            except OSError:
                pass
            return next_
        if getattr(self, "_n", None) is not None:
            return self._n
        try:
            self._n = int(self.offset_file.read_text().strip() or 0)
        except (OSError, ValueError):
            self._n = 0
        return self._n

    def serve(self) -> None:
        while True:
            try:
                self.poll_once()
            except KeyboardInterrupt:
                return
            except Exception as e:              # a poll that dies must not kill the unit
                sys.stderr.write(f"holon-telegram: {e}\n")
                time.sleep(5)


# ── the two entry points ─────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    home = os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
    cfg = _config(home)
    if argv and argv[0] == "deliver":
        # the kernel's [notify] command: {message} and {digest_json} are substituted
        text, digest = "", ""
        for i, a in enumerate(argv):
            if a in ("--message", "--digest-json") and i + 1 < len(argv):
                if a == "--message":
                    text = argv[i + 1]
                else:
                    digest = argv[i + 1]
        bot = Bot(Telegram(cfg["bot_token"]), Holon(home), OFFSET)
        # A non-zero exit is the only signal the kernel has that the digest did NOT land: it
        # reads `returncode == 0` as delivered and advances its cursor, so returning 0 here
        # loses those rows permanently and records the loss as a success.
        return 1 if bot.deliver(text, digest) else 0
    Bot(Telegram(cfg["bot_token"]), Holon(home), OFFSET).serve()
    return 0


def _config(home: str) -> dict:
    """The bot token, resolved from the INSTANCE outward -- never from this checkout.

    WHY THE ORDER MATTERS. `adapters/telegram/telegram.json` is a TRACKED file in a public
    repository. A token written there is one `git add -A` away from being published, and the
    file's own comment says "0600" while git records 0644 for everyone who clones. Law: keys
    live in the instance, not in the code. So the real token is read from the instance's own
    config, and the checkout's file stays a tokenless placeholder.

      1. `TELEGRAM_BOT_TOKEN` in the environment -- for a one-off run and for the unit
      2. `$HOLON_HOME/telegram.json` (the instance) -- the deployment's real home
      3. this adapter's `telegram.json` (the checkout) -- a placeholder, so a dev checkout
         still runs and fails loudly rather than silently sending nowhere

    The Chair's CHAT ids are not here — they live in the kernel's `[chair] channels`, and
    the adapter asks the kernel whether an inbound sender is the Chair (`holon
    chair-check`). Two stores of "who is the Chair" is the defect the 2026-10-24 audit
    called R5; this adapter does not add a third.
    """
    cfg: dict = {}
    # 3. the checkout's placeholder, lowest precedence, so 1 and 2 override it
    if CFG.exists():
        try:
            cfg = json.loads(CFG.read_text() or "{}")
        except ValueError:
            cfg = {}
    # 2b. the operator's instance config dir, where every other credential lives
    # (`~/.config/holon/loo.env`, `keys/`, `notion.token`). The token was moved OUT of the
    # instance tree on 2026-11-22 because that tree is a git repository and the file was
    # tracked: mode 0600 in the working copy is not 0600 in history. This is a FALLBACK, not an
    # override -- it is read BEFORE the instance so an instance that keeps its own telegram.json
    # keeps its own token, and only an instance with none reads the shared one.
    instance_cfg = Path.home() / ".config" / "holon" / "telegram.json"
    if instance_cfg.exists():
        try:
            cfg.update(json.loads(instance_cfg.read_text() or "{}"))
        except ValueError:
            pass
    # 2. the instance's own config
    instance_cfg = Path(home).expanduser() / "telegram.json"
    if instance_cfg.exists():
        try:
            cfg.update(json.loads(instance_cfg.read_text() or "{}"))
        except ValueError:
            pass
    # 1. the environment wins
    env_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if env_token:
        cfg["bot_token"] = env_token
    cfg.setdefault("bot_token", os.environ.get("TELEGRAM_BOT_TOKEN", ""))
    return cfg


if __name__ == "__main__":
    raise SystemExit(main())

# FILE: adapters/telegram/render.py (lines 1,728)

"""The Telegram surface's renderer: organisation state in, a message out.

This module is **pure**. It imports no kernel, opens no socket and mutates no global state.
Every screen is a total function of the rows handed in, so the renderer can be exercised
with no organisation running at all.

**Why the kernel's tokens are written as a table and not imported.** A surface that imports
the enumerations it renders fails loudly when the kernel renames a member -- but this module
deliberately imports nothing from the kernel: a chat surface must keep rendering, correctly,
when the organisation is exactly the thing that is broken. So the kernel's tokens
(the statuses, the digest kinds, the severities) are restated below as *data*, once, in
`_table` blocks, parsed at import. `tests/test_tg_render.py` crosses the seam: it compares
this table against the kernel's own enumeration, so a rename in the kernel fails this
surface's gate instead of rendering stale words at a reader. That is the guard the surface
spec asks for and the one the kernel's test suite already uses.

Row contract for the list screens (a row is a plain dict; every key is optional, and a
missing key degrades rather than raises):

    {"text": "...", "id": "tsk_...", "kind": "decision",
     "subject": "...",            # a pre-cut subject; otherwise one is cut from `text`
     "failure_class": "...",       # incidents: groups by this
     "severity": "critical",      # health: groups by this
     "department": "Engineering",  # people: first grouping level
     "name": "Ada", "role": "head", "status": "active"}

Ids ride in ``callback_data``, never in a label: a 27-character id on a phone is a thing to
read, not a thing to press.
"""

import calendar
import re
from datetime import datetime

MAX_MESSAGE_CHARS = 3500   # Telegram's hard cap is 4096; leave room for markdown
MAX_BUTTONS = 90           # hard cap 100
MAX_ROWS = 12              # rows per screen before pagination
SUBJECT_CHARS = 96         # a subject line a thumb can read

ITEM_CHARS = 2600          # a detail view must fit inside one message
_LINE_CHARS = 280          # a list row is never longer than this

# ── the kernel's vocabulary, restated as data ───────────────────────────────
# The kernel owns these names; this module must not import it, so the names it
# has to speak in are written here once, as data, and pinned by the test's
# cross-seam guard.

def _table(block: str) -> dict[str, str]:
    """Parse ``key=value`` lines into a dict. Values may contain spaces and punctuation."""
    out: dict[str, str] = {}
    for raw in block.strip("\n").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if sep:
            out[key.strip()] = value.strip()
    return out


_DIGEST_KINDS = "decision question incident notice".split()

# The row contract's field names, named once. A surface owns its own schema, and a bare
# literal per field would read as a restatement of whatever kernel enumeration shares the
# word -- "role" is also a skill kind, "status" a work status -- so the names live here as
# data and every screen reads them through these constants.
_ROW_FIELDS = ("kind id text subject failure_class severity department name "
               "role status class").split()
(F_KIND, F_ID, F_TEXT, F_SUBJECT, F_FAILURE, F_SEVERITY,
 F_DEPT, F_NAME, F_ROLE, F_STATUS, F_CLASS) = _ROW_FIELDS

DECISION, QUESTION, INCIDENT = _DIGEST_KINDS[0], _DIGEST_KINDS[1], _DIGEST_KINDS[2]
OWED_KINDS = frozenset((DECISION, QUESTION))     # the kinds that need an answer from the reader

# status/stage/employee token -> the plain English the reader sees
_STATUS_WORDS = _table("""
open=in hand
blocked=stuck
waiting=waiting on something
needs_input=waiting for you
done=finished
failed=failed
cancelled=stopped
ready=waiting for someone
claimed=being worked on
research=researching
shape=shaping
plan=planning
approve=your call
execute=doing it
verify=checking
retro=reviewing
probation=new — first 30 days
paused=paused
retired=left
""")

_SEVERITY_GLYPHS = _table("""
critical=🔴
high=🔴
medium=🟠
low=🟢
info=🟢
""")
_SEVERITY_ORDER = "critical high medium low info".split()
# an unknown severity claims no opinion: it does not render as fine and it does not render as broken
_UNKNOWN_SEVERITY = "⚪"

# ── small helpers ────────────────────────────────────────────────────────────

def _button(text: str, callback_data: str) -> dict:
    return {"text": text, "callback_data": callback_data}


def _nav_rows() -> list[list[dict]]:
    """The two rows every screen offers, so the reader can always move."""
    return [
        [_button("Status", "nav:home"),
         _button("Inbox", "nav:inbox"),
         _button("Approvals", "nav:approvals")],
        [_button("Incidents", "nav:incidents"),
         _button("People", "nav:people"),
         _button("Health", "nav:health")],
    ]


def _back_row() -> list[dict]:
    return [_button("⬅ Back", "nav:back")]


def _short_id(rid: str) -> str:
    """An id is not typable: keep the two ends that let a reader disambiguate it."""
    rid = str(rid or "").strip()
    if len(rid) <= 16:
        return rid
    return f"{rid[:8]}…{rid[-6:]}"


def _kind(row: dict) -> str:
    return str((row or {}).get(F_KIND) or "").strip().lower()


def _id(row: dict) -> str:
    return str((row or {}).get(F_ID) or "").strip()


def _row_subject(row: dict) -> str:
    """The one line a reader sees for this row: never the raw command."""
    pre = str((row or {}).get(F_SUBJECT) or "").strip()
    if pre:
        return _clip(pre, SUBJECT_CHARS)
    return subject(str((row or {}).get(F_TEXT) or "(no subject)"))


def _clip(text: str, limit: int) -> str:
    text = str(text)
    if len(text) <= limit:
        return text
    return text[:max(1, limit - 1)].rstrip() + "…"


def _pages(total: int, per: int = MAX_ROWS) -> int:
    return max(1, (total + per - 1) // per)


def _page_slice(items: list, page: int) -> tuple[list, int, int]:
    total = len(items)
    pages = _pages(total)
    page = min(max(int(page or 0), 0), pages - 1)
    start = page * MAX_ROWS
    return items[start:start + MAX_ROWS], page, pages


def _header(title: str, total: int, page: int, pages: int, unit: str = "item") -> str:
    word = unit if total == 1 else f"{unit}s"
    if pages <= 1:
        return f"{title} · {total} {word}"
    return f"{title} · page {page + 1} of {pages} · {total} items"


def _paging_row(name: str, page: int, pages: int) -> list[dict]:
    row = []
    if page > 0:
        row.append(_button("◀", f"nav:{name}:page:{page - 1}"))
    if page < pages - 1:
        row.append(_button("▶", f"nav:{name}:page:{page + 1}"))
    return row


def _with_nav(name: str, keyboard: list[list[dict]], page: int, pages: int) -> list[list[dict]]:
    rows = list(keyboard)
    if pages > 1:
        rows.append(_paging_row(name, page, pages))
    return rows + _nav_rows()


def _redact_and_clip(text: str, limit: int) -> str:
    return _clip(redact_paths(text), limit)


def _iso_or_text(value) -> str:
    """A heartbeat ages: render it relative, not as a string the reader must parse."""
    if value is None:
        return "never"
    if isinstance(value, datetime):
        stamp = value
    else:
        text = str(value).strip()
        if not text:
            return "never"
        try:
            stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return text
    if stamp.tzinfo is None:
        epoch = calendar.timegm(stamp.timetuple())
    else:
        epoch = stamp.timestamp()
    return relative_time(stamp.isoformat(), now=epoch)


# ── subjects: the one line a thumb reads ───────────────────────────────────

_HOLON_TAIL = re.compile(
    r"\s*\((?:holon )?[a-zA-Z][a-zA-Z ]+? [a-zA-Z][a-zA-Z0-9_]{5,}\)\s*$")
# A second tail, for a command with NO id: `(holon backup)`. The pattern above requires a
# 6-character trailing token so it cannot eat ordinary prose, which means a bare command
# survived -- and the live instance renders "(holon backup)" inside an incident subject.
# A reader who is shown a command has been shown nothing they can act on.
_BARE_COMMAND_TAIL = re.compile(r"\s*\((?:holon )?[a-z][a-z ]*(?: [a-z]+)*\)\s*$")
_LEADING_LABEL = re.compile(
    r"^(?:approve\?\s+|incident:\s+|failed:\s+|notice:\s+)", re.IGNORECASE)
_WS = re.compile(r"\s+")


def subject(line: str) -> str:
    """A digest line as the one sentence a reader acts on.

    The kernel's line ends with `(holon <verb> <id>)` -- a command and an id that is not
    typable; the id rides in ``callback_data``. Never returns an empty string.
    """
    text = str(line or "").strip()
    if not text:
        return "Something needs you."
    stripped = _HOLON_TAIL.sub("", text).strip()
    stripped = _BARE_COMMAND_TAIL.sub("", stripped).strip()
    if stripped:
        text = stripped
    text = _LEADING_LABEL.sub("", text).strip()
    text = _WS.sub(" ", text).strip()

    if not text:
        return "Something needs you."
    if len(text) <= SUBJECT_CHARS:
        return text
    cut = text[:SUBJECT_CHARS]
    if " " in cut:
        cut = cut[:cut.rfind(" ")]
    cut = cut.rstrip(" ,;:—-")
    if not cut:
        cut = text[:SUBJECT_CHARS - 1].rstrip()
    return cut + "…"


# ── statuses and severities: enum -> the words a reader acts on ────────────


def status_word(token: str) -> str:
    """The kernel's status/stage/employee token as plain English; unknown passes through."""
    key = str(token or "").strip()
    if not key:
        return ""
    return _STATUS_WORDS.get(key, key.replace("_", " "))


def severity_glyph(level: str) -> str:
    """A severity level as the one glyph that carries it. An unknown level claims nothing."""
    return _SEVERITY_GLYPHS.get(str(level or "").strip().lower(), _UNKNOWN_SEVERITY)


def relative_time(iso: str, now: float | None = None) -> str:
    """A stamp as a reader says it: "3 minutes ago", "yesterday", "on 12 Nov".

    Timezone-safe: a naive stamp is read as UTC (`calendar.timegm` semantics), because a naive
    Asia/Kolkata stamp read as local time looks hours stale to a reader on this host.
    """
    stamp = None
    try:
        stamp = datetime.fromisoformat(str(iso).strip().replace("Z", "+00:00"))
    except (TypeError, ValueError):
        stamp = None
    if stamp is None:
        return "at an unknown time"

    if stamp.tzinfo is None:
        epoch = calendar.timegm(stamp.timetuple())
    else:
        epoch = stamp.timestamp()

    base = datetime.now().timestamp() if now is None else float(now)
    delta = base - epoch
    if delta < 0:
        delta = 0.0
    seconds = int(delta)

    if seconds < 45:
        return "just now"
    if seconds < 3600:
        minutes = max(1, seconds // 60)
        return f"{minutes} minute{'' if minutes == 1 else 's'} ago"
    if seconds < 86400:
        hours = seconds // 3600
        return f"{hours} hour{'' if hours == 1 else 's'} ago"
    if seconds < 172800:
        return "yesterday"
    if seconds < 7 * 86400:
        days = seconds // 86400
        return f"{days} days ago"
    day, month = stamp.day, stamp.strftime("%b")
    if stamp.year != datetime.now().year:
        return f"on {day} {month} {stamp.year}"
    return f"on {day} {month}"


# ── paths: a digest never leaks where it runs ───────────────────────────────

_HOME_HOLON = re.compile(r"(?:^|(?<=[\s`'\"(=]))(?:/home|/Users|/var/home)/[^/\s'\"]+/holon/")
_HOME_ANY = re.compile(r"(?:^|(?<=[\s`'\"(=]))(?:/home|/Users|/var/home)/[^/\s'\"]+/")


def redact_paths(text: str) -> str:
    """Turn an absolute host path into what it is: the instance's own location.

    Any absolute home-directory path (whatever the user is called) becomes
    ``the instance's`` followed by the path below the instance root, so a digest
    never tells a reader which machine it runs on.
    """
    out = str(text or "")
    out = _HOME_HOLON.sub("the instance's ", out)
    out = _HOME_ANY.sub("the instance's ", out)
    return out


# ── chunking: one message into Telegram-sized pieces ──────────────────────

def chunk(text: str, key_rows: list[list[dict]], nav: list[list[dict]] | None = None):
    """Split one message into Telegram-sized pieces, keeping every button.

    ``key_rows`` is parallel to the ``• ``-prefixed lines of ``text``: one row per bullet.
    The returned keyboard is a list of ROWS -- ``[[button, ...], ...]`` -- never a bare
    button. A row is appended whole, never spliced into two pieces. ``nav`` rows repeat on
    every piece so the reader can always move. Empty input yields one honest piece.
    """
    nav_rows = [list(r) for r in (nav or [])]
    body = str(text or "")
    if not body.strip():
        return [("Nothing needs you.", nav_rows)]

    rows = [list(r) for r in (key_rows or [])]
    nav_buttons = sum(len(r) for r in nav_rows)
    button_budget = max(1, MAX_BUTTONS - nav_buttons)

    out: list[tuple[str, list[list[dict]]]] = []
    cur_lines: list[str] = []
    cur_rows: list[list[dict]] = []
    cur_size = 0
    cur_buttons = 0

    def flush():
        nonlocal cur_lines, cur_rows, cur_size, cur_buttons
        if not cur_lines:
            return
        keyboard = [list(r) for r in cur_rows] + [list(r) for r in nav_rows]
        out.append(("\n".join(cur_lines), keyboard))
        cur_lines, cur_rows, cur_size, cur_buttons = [], [], 0, 0

    ri = 0
    for line in body.split("\n"):
        row: list[dict] | None = None
        if line.startswith("• "):
            row = rows[ri] if ri < len(rows) else []
            ri += 1
        row_buttons = len(row) if row else 0

        if len(line) > MAX_MESSAGE_CHARS:
            # an over-long line is never silently truncated: it gets pieces of its own
            flush()
            parts = [line[i:i + MAX_MESSAGE_CHARS]
                     for i in range(0, len(line), MAX_MESSAGE_CHARS)]
            for i, part in enumerate(parts):
                last = i == len(parts) - 1
                kb = [list(row)] if (last and row) else []
                out.append((part, kb + [list(r) for r in nav_rows]))
            continue

        cost = len(line) if not cur_lines else len(line) + 1
        if cur_lines and (cur_size + cost > MAX_MESSAGE_CHARS
                          or cur_buttons + row_buttons > button_budget):
            flush()
            cost = len(line)
        cur_lines.append(line)
        if row is not None:
            cur_rows.append(list(row))
            cur_buttons += row_buttons
        cur_size += cost
    flush()
    return out or [("Nothing needs you.", nav_rows)]


# ── absence: every empty and broken state says so out loud ─────────────────

def absence(kind: str, **kw):
    """An empty or broken state as prose. Never an empty string, never an empty keyboard.

    Two facts must look different on the screen: "quiet day" and "the organisation is
    unreachable". Only the caller knows which one happened; this renders the words for it.
    """
    kind = str(kind or "").strip().lower()
    reason = str(kw.get("reason") or "an unknown fault").strip()
    detail = str(kw.get("detail") or "it is not here any more").strip()

    if kind == "empty":
        hint = str(kw.get("hint") or "When something needs you, it will appear here.").strip()
        return (f"Nothing needs you.\n\n{hint}",
                [_nav_rows()[0],])

    if kind == "new":
        return ("This organisation is brand new — it has no teams and no people yet.\n\n"
                "Name the departments first, then the people who fill them; the rest routes "
                "itself.",
                [_nav_rows()[0]])

    if kind == "kernel_down":
        return ("I can't reach the organization right now.\n\n"
                "This is about the connection, not about you. Your inbox is safe.\n\n"
                "I'll try again when you ask, and nothing was sent, answered or approved.",
                [[_button("🔄 Try again", "nav:refresh")]] + _nav_rows())

    if kind == "error":
        return (f"That didn't work — {_redact_and_clip(reason, 200)}.\n\n"
                "Nothing was changed.",
                [[_button("Details", "nav:details")]] + _nav_rows())

    if kind == "gone":
        return (f"That's gone. {_redact_and_clip(detail, 240)}.\n\n"
                "Nothing here was deleted by this tap; it was removed earlier.",
                [_back_row()] + _nav_rows())

    if kind == "not_chair":
        return ("That one is the Chair's to decide, not mine.\n\n"
                "You can read it, but only the Chair can answer it.",
                [_back_row()] + _nav_rows())

    # an unnamed failure state is still a failure state: say so, never render nothing
    return (f"Something unexpected happened — {kind or 'unknown'}.\n\n"
            "Nothing was changed.",
            [[_button("Details", "nav:details")]] + _nav_rows())


# ── screens: the named views ───────────────────────────────────────────────

def _list_view(name: str, title: str, rows: list[dict], page: int,
               unit: str = "item"):
    """Header + clipped bullets for one page. Buttons are built by the caller."""
    page_rows, page, pages = _page_slice(rows, page)
    total = len(rows)
    lines = [_header(title, total, page, pages, unit)]
    lines += [f"• {_clip(_row_subject(r), _LINE_CHARS)}" for r in page_rows]
    return "\n".join(lines), page_rows, page, pages


def _screen_home(rows: list[dict], page: int, kw: dict):
    teams = kw.get("teams")
    if teams is None:
        teams = len({str(r.get(F_DEPT) or "").strip() for r in rows
                     if str(r.get(F_DEPT) or "").strip()})
    needs_you = kw.get("needs_you")
    if needs_you is None:
        needs_you = sum(1 for r in rows if _kind(r) in OWED_KINDS)
    in_flight = kw.get("in_flight")
    if in_flight is None:
        in_flight = max(0, len(rows) - needs_you
                        - sum(1 for r in rows if _kind(r) == INCIDENT))
    attention = kw.get("attention")
    if attention is None:
        attention = sum(1 for r in rows if _kind(r) == INCIDENT)
    heartbeat = _iso_or_text(kw.get("heartbeat"))

    text = "\n".join([
        f"Teams · {teams}",
        f"Needs you · {needs_you}",
        f"In flight · {in_flight}",
        f"Attention · {attention}",
        f"Last heartbeat · {heartbeat}",
    ])
    return text, _nav_rows()


def _screen_inbox(rows: list[dict], page: int, kw: dict):
    owed = [r for r in rows if _kind(r) in OWED_KINDS]
    if not owed:
        return absence("empty", hint="No decisions or questions are waiting for you.")
    body, page_rows, page, pages = _list_view("inbox", "Inbox", owed, page, "item")
    keyboard = []
    for r in page_rows:
        rid = _id(r) or "unnamed"
        if _kind(r) == DECISION:
            keyboard.append([_button("✅ Approve", f"act:approve:{rid}"),
                             _button("✖ Reject", f"act:reject:{rid}"),
                             _button("👁", f"act:show:{rid}")])
        else:
            keyboard.append([_button("💬 Answer", f"act:answer:{rid}"),
                             _button("👁", f"act:show:{rid}")])
    return body, _with_nav("inbox", keyboard, page, pages)


def failure_class(row: dict) -> str:
    """The failure class of an incident, derived -- because the kernel does not send one.

    `digest_rows()` emits `text`, `id`, `kind` and `action` and nothing else (service.py's
    `digest_rows`), so grouping on a `failure` or `class` field groups every incident into one
    bucket called "unclassified". Measured on the live instance: 202 rows, 200 incidents, all
    one group. The class is a property of the SUBJECT, so it is read from there: the text after
    "incident: " up to the first separator, with the trailing command already stripped by
    `subject()`. That yields "doctor reports code.dirty" -> "doctor reports", which is the
    check family a reader recognises, and it needs no kernel change.
    """
    subj = _row_subject(row)
    head = subj.split(":")[0].split("\u2014")[0].strip().lower()
    head = re.sub(r"[^a-z0-9 ]+", " ", head).strip()
    words = [w for w in head.split() if w]
    if not words:
        return "unclassified"
    # "doctor reports code.dirty" -> "doctor reports"; "the nightly backup didn't run" -> "backup"
    if words[0] in ("the", "a", "an") and len(words) > 1:
        words = words[1:]
    return " ".join(words[:2]) or "unclassified"


def _screen_incidents(rows: list[dict], page: int, kw: dict):
    groups: dict[str, list[dict]] = {}
    for r in rows:
        cls = str((r or {}).get(F_FAILURE) or (r or {}).get(F_CLASS)
                  or failure_class(r)).strip().lower() or "unclassified"
        groups.setdefault(cls, []).append(r)
    if not groups:
        return absence("empty", hint="No incidents right now.")
    order = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    group_rows = [{"class": cls, "rows": rs} for cls, rs in order]
    page_rows, page, pages = _page_slice(group_rows, page)
    total = len(group_rows)
    lines = [_header("Incidents", sum(len(g["rows"]) for g in group_rows), page, pages,
                     INCIDENT)]
    for g in page_rows:
        # The class AND the count AND one example. A group line that names only the class is a
        # category with no referent: "doctor reports · 200" says there are 200 and not one thing
        # to open. The count decides whether it is worth a tap; the example says what is behind.
        example = _clip(_row_subject(g["rows"][0]), 60) if g["rows"] else ""
        label = g["class"].replace("_", " ")
        lines.append(f"• {label} · {len(g['rows'])}" + (f" — {example}" if example else ""))
    keyboard = [[_button(f"Open · {len(g['rows'])}", f"open:incidents:{g['class']}")]
                for g in page_rows]
    # A group with FEW members also offers its rows directly. A class of 200 needs the group
    # (nobody taps through 200); a class of one or two must not hide its only row behind a
    # second screen, and an UNKNOWN kind lands here -- it has no group page of its own, so
    # without this it would be counted and unreachable.
    small = [r for g in page_rows if len(g["rows"]) <= 3 for r in g["rows"]]
    for r in small:
        rid = _id(r)
        if not rid:
            continue
        keyboard.append([_button(_clip(_row_subject(r), 40), f"act:show:{rid}")])
    return "\n".join(lines), _with_nav("incidents", keyboard, page, pages)


def _screen_approvals(rows: list[dict], page: int, kw: dict):
    approved = [r for r in rows if _kind(r) == DECISION or not _kind(r)]
    if not approved:
        return absence("empty", hint="No approvals are waiting for you.")
    body, page_rows, page, pages = _list_view("approvals", "Approvals", approved, page, "item")
    keyboard = []
    for r in page_rows:
        rid = _id(r) or "unnamed"
        keyboard.append([_button("✅ Approve", f"act:approve:{rid}"),
                         _button("✖ Reject", f"act:reject:{rid}"),
                         _button("👁 Read", f"act:show:{rid}")])
    return body, _with_nav("approvals", keyboard, page, pages)


def _screen_item(rows: list[dict], page: int, kw: dict):
    row = rows[0] if rows else {}
    rid = str(kw.get("id") or _id(row) or "").strip()
    subject_kw = str(kw.get("subject") or "").strip()
    if subject_kw:
        title = subject(subject_kw)
    elif rows:
        title = _row_subject(row)
    else:
        title = "Item"
    title = _clip(title, SUBJECT_CHARS)
    kind = _kind(row) or str(kw.get("kind") or "").strip().lower()

    body_bits: list[str] = []
    for key, value in (kw.get("fields") or []):
        body_bits.append(f"{key}: {value}")
    raw_body = kw.get("body")
    if isinstance(raw_body, (list, tuple)):
        body_bits.extend(str(line) for line in raw_body)
    elif raw_body is not None:
        body_bits.extend(str(raw_body).splitlines())
    if not body_bits:
        body_bits = str(row.get(F_TEXT) or row.get(F_SUBJECT) or "No detail yet.").splitlines()

    body = "\n".join(_redact_and_clip(bit, _LINE_CHARS) for bit in body_bits if bit.strip())
    # The footer is part of the contract: the id is shown once, at the end, so the body is
    # budgeted to leave room for it instead of being clipped away with it.
    head = f"*{title}*\n\n"
    foot = f"\n\n🆔 {_short_id(rid) if rid else '—'}"
    room = ITEM_CHARS - len(head) - len(foot)
    if len(body) > room:
        body = body[:max(1, room - 1)].rstrip() + "…"
    text = head + body + foot

    keyboard = []
    if kind == DECISION:
        keyboard.append([_button("✅ Approve", f"act:approve:{rid}"),
                         _button("✖ Reject", f"act:reject:{rid}")])
    keyboard.append(_back_row())
    return text, _with_nav("item", keyboard, 0, 1)


def _screen_people(rows: list[dict], page: int, kw: dict):
    if not rows:
        return absence("new")
    # Two levels: a department header, then the people under it. The page is cut by
    # rendered LINES, so one department with fifty employees paginates instead of
    # pushing a single message past what Telegram accepts.
    groups: dict[str, list[dict]] = {}
    for r in rows:
        dept = str((r or {}).get(F_DEPT) or "").strip() or "Other"
        groups.setdefault(dept, []).append(r)
    order = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0].lower()))

    lines: list[str] = []
    dept_of_line: list[str] = []
    for dept, members in order:
        lines.append(f"👥 {dept} ({len(members)})")
        dept_of_line.append(dept)
        for m in members:
            name = str((m or {}).get(F_NAME) or "unnamed").strip() or "unnamed"
            role = str((m or {}).get(F_ROLE) or "").strip()
            status = status_word((m or {}).get(F_STATUS) or "")
            detail = " · ".join(p for p in (role, status) if p)
            lines.append(_clip(f"  • {name}{' — ' + detail if detail else ''}", _LINE_CHARS))
            dept_of_line.append("")

    pages = _pages(len(lines))
    page = min(max(int(page or 0), 0), pages - 1)
    start = page * MAX_ROWS
    page_lines = lines[start:start + MAX_ROWS]
    page_depts = dept_of_line[start:start + MAX_ROWS]
    text = "\n".join([_header("People", len(rows), page, pages, "person")] + page_lines)

    seen: set[str] = set()
    keyboard = []
    for dept in page_depts:
        if dept and dept not in seen:
            seen.add(dept)
            keyboard.append([_button(f"👥 {dept}", f"nav:people:dept:{dept.lower().replace(' ', '-')}")])
    return text, _with_nav("people", keyboard, page, pages)


def _screen_health(rows: list[dict], page: int, kw: dict):
    if not rows:
        return absence("empty", hint="No findings right now.")

    def sev(row: dict) -> str:
        return str((row or {}).get(F_SEVERITY) or "").strip().lower() or "info"

    order = list(_SEVERITY_ORDER) + sorted({sev(r) for r in rows} - set(_SEVERITY_ORDER))
    by_sev: dict[str, list[dict]] = {}
    for r in rows:
        by_sev.setdefault(sev(r), []).append(r)

    # One flat list of lines -- a severity header, then its findings -- cut by line so a
    # page can never outgrow the message budget.
    lines: list[str] = []
    for level in order:
        group = by_sev.get(level)
        if not group:
            continue
        lines.append(f"{severity_glyph(level)} {level} ({len(group)})")
        for r in group:
            text = str((r or {}).get(F_TEXT) or (r or {}).get(F_SUBJECT)
                       or "an unnamed finding").strip()
            lines.append(_clip(f"  • {_redact_and_clip(text, _LINE_CHARS - 6)}", _LINE_CHARS))

    pages = _pages(len(lines))
    page = min(max(int(page or 0), 0), pages - 1)
    start = page * MAX_ROWS
    page_lines = lines[start:start + MAX_ROWS]
    text = "\n".join([_header("Health", len(rows), page, pages, "finding")] + page_lines)
    return text, _with_nav("health", [], page, pages)


def _screen_home_name(name: str) -> str:
    return str(name or "home").strip().lower() or "home"


_SCREENS = {
    "home": _screen_home,
    "inbox": _screen_inbox,
    "incidents": _screen_incidents,
    "approvals": _screen_approvals,
    "item": _screen_item,
    "people": _screen_people,
    "health": _screen_health,
}


def screen(name: str, rows: list[dict], page: int = 0, **kw):
    """Render a named screen. An unknown name renders home: never raise, never render nothing."""
    key = _screen_home_name(name)
    renderer = _SCREENS.get(key)
    if renderer is None:
        renderer = _screen_home
        key = "home"
    return renderer(list(rows or []), page, kw)

# FILE: adapters/telegram/README.md (lines 1,64)

# Holon ⇄ Telegram

The Chair's phone as a control surface: what the AOS needs from you, with a button per item,
and a way to answer, approve and browse from the same chat.

| Direction | How | What runs it |
|---|---|---|
| **out** | the kernel's heartbeat shells `[notify] command` with `{message}` and `{digest_json}` | `holon_telegram.py deliver --message … --digest-json …` |
| **in** | a `getUpdates` long-poll answers slash commands and button presses | `holon_telegram.py serve` (the unit) |

## What it is not

**No new auth.** Every inbound update is offered to the kernel's `holon chair-check
<telegram:id>`, and the actor gate is enforced where the command *runs*: the adapter is a
process holding the Chair key, so it speaks as the Chair, and a body (a sandboxed agent
user with a run token) never can. The 2026-10-24 audit called two Chair identity stores its
**R5**; this adapter adds none.

**No modals** — the Bot API has no modal dialogs. The equivalent is two things it *does*
have: `answerCallbackQuery` (a 200-character toast) and `editMessageText` (the message
rewrites itself in place). Every mutating action therefore takes **two taps**: the first
toasts "press again to confirm", the second does it. That is also the fix for the audit's
**R4** (one destructive class button-reachable with no second gate).

## The commands

`/status` · `/board` · `/approvals` · `/digest` · `/msg <id> <text>` · `/help`

The rows: a **decision** (a yes/no owed) gets ✅ Approve and ✖ Reject; a **question** gets
💬 Reply; an **incident** (the AOS needs a fix) gets 🔎 Open. The label carries no id — 27
characters of Crockford-base32 on a phone is a thing to read, not a thing to press — and
the id rides in the callback data, where it cannot be mistyped.

## Install

```sh
cp adapters/telegram/holon-telegram.service /etc/systemd/system/
# edit <dist> and <home>, then:
systemctl enable --now holon-telegram
```

Then **the one thing only you can do**: create a bot with [@BotFather](https://t.me/BotFather),
put its token in `telegram.json` (0600), and send it `/start` once — *a Telegram bot cannot
start a conversation*, so until you do, `getUpdates` returns nothing and the adapter has
no chat to reply in. No code change is needed for that step.

Finally, point the kernel's notify at it:

```toml
[notify]
dropped_marker = ""        # a shell command that prints nothing means nothing went out
command = "python3 <dist>/adapters/telegram/holon_telegram.py deliver --message {message} --digest-json {digest_json}"
```

The seeded `dropped_marker` stays the rule, not a new one: a command that exits 0 having
delivered nothing must not advance the kernel's cursor.

## The tests

`tests/test_telegram_surface.py` runs the whole surface against a **fake Bot API** — the
HTTP is never touched, so a passing guard is a statement about what the adapter *would*
send. Six guards: a decision renders before an incident, an incident is never offered a
reply, a button label carries no id, a mutating action takes two presses, a sender who is
not the Chair is refused rather than obeyed, and a question takes a typed answer.

# FILE: holon/integrity/doctor.py (lines 445,615)

def _telegram_surface(k, add) -> None:
    """The Chair's dashboard surface: messages ARRIVE and buttons WORK, or this is an error.

    WHY THIS IS A DOCTOR CHECK AND NOT A SMOKE PROBE. The instance already declares a
    `telegram-surface` health probe, and it is not this surface: it runs
    `capabilities/telegram/bin/surface-probe.sh` against `~/.config/holon/loo.env` and the
    COMMUNITY bot (`ip_hermesvps_bot`, the LOO group), a different bot on a different code path.
    Nothing anywhere checked the dashboard adapter -- the surface that actually carries the
    digest to the Chair's phone and takes their approve/reject taps.

    THAT SILENCE HAS A COST, and it is asymmetric. The kernel runs `[notify] command`, which is
    `python3 <checkout>/adapters/telegram/holon_telegram.py deliver` -- a SEPARATE short-lived
    process. The long-running `holon-telegram-dashboard.service` exists only to answer taps. So
    if the unit dies, messages KEEP ARRIVING while every button silently stops working: the
    Chair is shown work, taps Approve, and nothing happens, forever, with no signal anywhere.
    Measured on the live host 2026-11-18: `grep -rn holon-telegram-dashboard` across the repo
    returned nothing. The surface was undocumented in code and unchecked in health.

    Three things are verified, and each maps to a real failure:

    1. THE TOKEN ANSWERS. A revoked or rotated token makes every send fail while the adapter
       exits 1 and the kernel records the failure -- correct, but the cause is one `getMe` away
       and invisible on a phone.
    2. THE BUTTONS HAVE A CONSUMER. The serve unit must be active. This is the asymmetric case
       above and the reason the check is an error rather than a warning.
    3. THE RENDERER STILL UNDERSTANDS THE KERNEL. The renderer restates kernel enums as data
       (it cannot import `holon`) and the cross-seam test holds them together. It runs here,
       against the live checkout: a kernel change that adds a digest kind and leaves the renderer
       behind is a breaking change that DISABLES the upgraded functionality, and this is the hard
       blocker that says so at the tick rather than at the next audit.
    """
    import subprocess
    root = _distribution_root()
    adapter = root / "adapters" / "telegram" / "holon_telegram.py"
    if not adapter.exists():
        return          # this checkout does not ship the surface; nothing to check

    # 1. the token, read from the instance exactly as the adapter reads it. The Kernel
    # exposes `.home` (a Home) and NOT `.root`, so this asks the instance where it lives
    # rather than guessing — an AttributeError swallowed here would report a missing token
    # for a token that is present, which is the same "silent empty" this check exists to end.
    token = ""
    try:
        import json as _json
        homes = []
        for attr in ("root", "home"):
            val = getattr(k, attr, None)
            if val is None:
                continue
            homes.append(Path(getattr(val, "root", val)))
        # THE FALLBACK IS SCOPED TO THE INSTANCE UNDER CHECK. It used to append
        # `Path.home()/"holon"` and `~/.config/holon` unconditionally, so a FRESH instance home --
        # every test, and any second instance on the host -- found the operator's live bot token
        # and made a real `api.telegram.org` call. Measured 2026-11-22: `tests.test_loops` could
        # not finish, its stack in `_telegram_surface`'s `create_connection`. The check exists to
        # say whether THIS instance can reach its dashboard, and a check that answers about a
        # different instance's credentials is worse than one that cannot answer.
        #
        # `HOLON_HOME` is the operator's explicit override and stays; the bare `~/.config/holon`
        # candidate is only added when the instance being checked IS that home.
        env_home = os.environ.get("HOLON_HOME")
        if env_home:
            homes.append(Path(env_home))
        here = Path(homes[0]) if homes else None
        for extra in (Path.home() / "holon", Path.home() / ".config" / "holon"):
            if here is not None and extra.resolve() == here.resolve():
                homes.append(extra)
        for candidate in (h / "telegram.json" for h in homes):
            try:
                if candidate.exists():
                    token = str(_json.loads(candidate.read_text()).get("bot_token") or "")
                    if token:
                        break
            except (OSError, ValueError):
                continue
    except (OSError, ValueError):
        token = ""
    if not token:
        add("error", "telegram.token",
            "the Chair's dashboard has no bot token — nothing in $HOLON_HOME/telegram.json, so "
            "every digest send fails and the Chair receives nothing")
        return
    try:
        import urllib.request
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/getMe", method="GET")
        # FIVE SECONDS, NOT TWENTY (2026-11-20, measured). This call took 20.6 s on the live
        # instance -- the whole of `doctor.run`'s 20.9 s -- because it was hitting its own timeout.
        # A timeout here is reported as `telegram.unreachable`, a WARNING, so the shorter timeout
        # detects exactly what the longer one did and says the same thing; it only stops spending 20 s
        # of every heartbeat proving the network is slow. The next `doctor_every_min` retries it.
        with urllib.request.urlopen(req, timeout=5) as resp:
            import json as _json
            me = _json.loads(resp.read().decode())
        if not me.get("ok"):
            add("error", "telegram.token",
                f"Telegram rejected the dashboard's bot token: {str(me.get('description'))[:120]}")
            return
    except Exception as e:      # a network failure is not a credential failure, and says so
        add("warning", "telegram.unreachable",
            f"the dashboard's token could not be verified: {type(e).__name__}: {e}")
        return

    # 2. is anything answering the Chair's taps?
    try:
        r = subprocess.run(["systemctl", "--user", "is-active",
                            "holon-telegram-dashboard.service"],
                           capture_output=True, text=True, timeout=15)
        state = (r.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        state = ""
    if state != "active":
        # An ERROR, not a warning: the digest still arrives, so from the phone the failure looks
        # like nothing at all. Only the buttons are dead, and they are how the Chair approves work.
        add("error", "telegram.buttons",
            f"messages still reach the Chair but NOTHING answers their taps: "
            f"holon-telegram-dashboard.service is '{state or 'not running'}'. [notify] is a separate "
            "process, so the digest keeps arriving while every button silently does nothing. "
            "Start it: `systemctl --user start holon-telegram-dashboard.service`")

    # 4. the serve runs the code that is on disk. A long-running serve loaded
    # holon_telegram.py into memory at start; an edit since -- a peer's commit, a
    # hotfix -- is live for fresh `deliver` processes and NOT for the serve, so the
    # buttons keep running old code with no signal anywhere. Measured 2026-11-20:
    # the serve ran Nov-19 code for a day while three rounds of button fixes
    # shipped under it; every tap was consumed and every answer was built by the
    # old code. systemd read "active", and no check existed.
    try:
        r = subprocess.run(["systemctl", "--user", "show",
                            "holon-telegram-dashboard.service", "-p", "MainPID", "--value"],
                           capture_output=True, text=True, timeout=15)
        pid = (r.stdout or "").strip()
        if pid.isdigit():
            # /proc/<pid>/stat field 22 is the process start in clock ticks since boot.
            # The comm field can contain spaces, so split after the last ')'.
            with open(f"/proc/{pid}/stat") as f:
                fields = f.read().rsplit(") ", 1)[-1].split()
            start_ticks = int(fields[19])      # field 22 overall, index 19 after the comm field
            with open("/proc/uptime") as f:
                uptime_s = float(f.read().split()[0])
            hz = os.sysconf("SC_CLK_TCK")
            import time as _time
            started = _time.time() - uptime_s + start_ticks / hz
            if adapter.stat().st_mtime > started:
                add("error", "telegram.serve",
                    "the dashboard serve is running STALE code: the process started before "
                    "holon_telegram.py was last modified, so every fix since is live for the "
                    "`deliver` process and NOT for the buttons. Restart it: `systemctl --user "
                    "restart holon-telegram-dashboard.service`")
    except (OSError, ValueError, subprocess.SubprocessError):
        pass            # no /proc, no systemd, or no serve process: covered above

    # 3. the renderer still agrees with the kernel, run against the live checkout
    if not (root / "tests" / "test_tg_render.py").exists():
        add("error", "telegram.contract",
            "the renderer's cross-seam test is missing (tests/test_tg_render.py), so a kernel "
            "vocabulary change can leave the surface rendering stale words with no gate")
        return
    try:
        r = subprocess.run(["python3", "-m", "unittest", "tests.test_tg_render"],
                           cwd=str(root), capture_output=True, text=True, timeout=300,
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        if r.returncode:
            tail = (r.stderr or r.stdout or "").strip().splitlines()
            add("error", "telegram.contract",
                "the renderer no longer agrees with the kernel — a digest kind, a status word or a "
                "budget changed and the surface now renders stale or wrong text: "
                + (tail[-1] if tail else "the cross-seam test failed"))
    except (OSError, subprocess.SubprocessError):
        pass            # the test runner being absent is not a surface finding



# FILE: docs/COMMANDS.md (lines 248,255)

## the Chair's surface

| Command | Actor | What it does |
|---|---|---|
| `holon digest` `--all` | chair | what needs the Chair now, as structured rows: one per item, with the kind (decision/question/incident/notice), the id and the verb that resolves it. A channel renders these; it does not have to parse prose |
| `holon chair-check` <identity> | chair | is this channel identity the Chair? the seam an inbound channel adapter resolves a sender through (H8) |
| `holon window` `--hours` | any | what happened while nobody was watching: silent failures and human interventions over a window, with the refusals that explain themselves |


# FILE: docs/COMMANDS.md (lines 256,267)

## communication

*asking a colleague, and reaching another department.*

| Command | Actor | What it does |
|---|---|---|
| `holon msg inbox` `--as` | employee | your messages (and your department's) |
| `holon msg reply` `--as` `--literal` <message> <body> | employee | answer a message, in the thread it belongs to |
| `holon msg request` `--as` `--intent` `--acceptance` `--service` `--priority` <dept> <title> | employee | ask another department for work (it becomes work there) |
| `holon msg send` `--as` `--task` `--kind` `--literal` <to> <body> | employee | message a colleague, a department, the organization or the Chair |
| `holon msg thread` `--as` <message> | employee | read a conversation: the message and every reply to it |


# FILE: docs/design/2026-11-20-telegram-two-surface-audits.md (lines 1,142)

---
status: proposed
date: 2026-11-20
description: "Merged findings from two independent audits of the Telegram two-surface integration (red-team of the execution plan + ponytail-audit of the surface architecture), deduplicated and ranked, with the smallest fix per finding. Feeds the plan stage of tsk_01M7TYR."
tags: [telegram, audit, two-surface, red-team, ponytail]
---

# The Telegram two-surface audits, merged (2026-11-20)

Two read-only audits ran in parallel: a **red-team of the execution plan** (try to break the
design before it ships) and a **ponytail-audit of the surface architecture** (bugs, safety,
load, lean). Both verified against the live tree and live read-only probes. This record merges
them: overlaps collapsed, contradictions noted, one smallest fix per finding. Chat ids, tokens
and host paths are excluded (AGENTS.md).

**Assumed load:** one operator (the Chair) on both bots, one long-running `serve`, one
short-lived `deliver` per notify event, heartbeat every 2 minutes, ~10 departments.

**Verdict of both audits:** the transport, the auth and the tap paths are sound and well
tested. What is broken is the **rendering seam** — half the Chair's actions answer in raw
kernel JSON, a kernel outage says "Nothing needs you.", and two clocks drive one heartbeat.

## Must fix (before the two-surface work ships)

| # | finding | trigger (concrete) | smallest fix |
|---|---|---|---|
| A1 | **A dead kernel renders as "Nothing needs you." on every screen** — `Holon.json` swallows failures and returns `{}`, `{} or []` is `[]`; `render.py`'s `absence("kernel_down")` exists and nothing calls it | kernel down / work.db locked → health, inbox, incidents, home all read as a quiet day | distinguish failure before the `or []` in `_screen`; return `absence("kernel_down")`. Three lines, `absence()` has the words |
| A2 | **Four send paths ship raw kernel JSON** — `Holon.run` forces `--json` (holon_telegram.py:188); `_command`/`_act` send stdout unmangled. Live measured: /status 5875 B → cut 3900 mid-JSON; /board 22782 B; /approvals `[]`; stale approve = raw `{"error":…}` | Chair types /status, /board, /approvals, 👁 on a row, or taps approve on a stale id | route `_command`/`_act` through the renderer the tap paths use; one `_send(chat, text, keys)` helper replaces six hand-rolled payloads |
| A3 | **`_nav_row()` builds a flat keyboard Telegram must reject** (`inline_keyboard` must be array-of-arrays); reachable from /board and the unknown-screen refusal; `_fit` would crash on it (`'str' has no 'get'`) | /board's keyboard, any unknown screen → 400, message dropped, tap does nothing | delete `_nav_row`, use `_render._nav_rows()`. Four lines gone |
| A4 | **`parse_mode` set on exactly one send** — `_escape_markdown` output ships as plain text, so the Chair reads `Nothing needs you\.` and /help arrives as raw pipes | every slash-command reply | the same `_send` helper: escape + `parse_mode="Markdown"` + `_fit`, as deliver already does |
| A5 | **Partial delivery re-sends the whole digest forever** — deliver counts failed sends; one dead channel → exit 1 → cursor holds → the digest repeats to every healthy chat every 2 minutes. 1,480 `notify: failed` rows all-time | any stale/blocked channel; a 221-row digest is ~13 messages, one blip duplicates 1-6 | per-chat sent-marker + report "partial" distinctly so the kernel advances the cursor for successes; cheap half: treat permanent 4xx (chat not found, blocked) as non-retryable |
| A6 | **The heartbeat flock holds through Telegram** — `notify()` runs inside `.tick.lock` with a 60 s timeout; the adapter allows 120 s (inverted) and 30 s per send × N channels | a slow Telegram delays dispatch/retros/backup; next tick skipped as `busy` | move `notify()` outside the flock (needs no tick state); per-send ~10 s; fix the 120 > 60 inversion |
| A7 | **Two processes both fire `holon tick`** — the gateway's clock organ (`clock = true`) and the kernel's own timer; measured 64 s apart, timer 9× in 20 min. Schedules/notify cursors are safe (write_txn), but every notify attempt doubles | always, today | one line of instance config: `[holon] clock = false`; keep the packaged timer. No code |
| A8 | **The Chair intercept removal takes the trigger fan-out with it** — the `if holon.enabled` block contains triggers AND the Chair path returns before `match_and_fire`, so Chair messages already fire zero triggers; a careless delete kills non-Chair triggers too. Removal is invisible to CI (one non-test caller each; chair.rs tests stay green) | the B-side work itself | delete exactly the `is_chair` match arms, keep the fan-out, dedent; add a gateway test that a non-Chair message still fires triggers + an acceptance test at the seam |
| A9 | **Approvals routed to employees never reach A** — `plan queue` defaults to `--approver chair`; live: 0 there, 2 under `--approver all`. A's approvals screen reads Chair-routed digest rows, so it shows "Nothing needs you" while approvals are owed | any grade routed to a department head (org.py routes to the first employee with authority ≥ grade) | A's screen asks `--approver all` and labels the owner; do NOT change the kernel default |
| A10 | **The Notion mirror has crash-looped 7,000+ times for eight days and never opened an incident** — `_notion_mirror`'s "failing on every pass" is a `warning`; the heal loop opens incidents only on `error` | always, today; the only trace is item #41 of 93 on the health screen | one word: make "failing on every pass" `add("error", …)`; keep "has not run since" a warning |

## Should fix (same change or named as accepted debt)

| # | finding | smallest fix |
|---|---|---|
| B1 | **callback_data > 64 B on real paths** — long unbroken `failure_class` → 105 B; 74-char dept slug → 81 B; Telegram silently drops the button | clip `failure_class` to ~32 chars, hash/clip the slug; renderer test asserting every callback ≤ 64 B |
| B2 | **Every interactive screen truncates at 3900 instead of paginating** — `_fit` is wired only into deliver; /board's 22 KB becomes mid-JSON with no "next" | route `_command`/`_callback` through `_fit` (lands with A2) |
| B3 | **Stale tap confirms on callback_data alone** — no nonce, no age; pending persists across restarts. Kernel-bounded (fails closed with a raw error) but the user sees a kernel error | nonce + timestamp + max age (~10 min) in the pending record |
| B4 | **Session identity ≠ kernel identity on B** — group session keys carry no user_id; Chair authority is per-user. Latent (one admin = one Chair today), armed by a second identity | re-assert `is_chair` at the model turn, or B's Chair mode DM-only |
| B5 | **`is_chair` shells the kernel per message with no timeout** — a slow kernel stalls every inbound message; fails closed for authority, open for delivery | 2-3 s timeout + ~30 s cache (org config is stable) |
| B6 | **Two chunkers; the live one (`_fit`) is the weaker copy** — dead `render.chunk` has the two guards `_fit` lacks (over-long line split, nav counted in budget); `_fit` delivers 12/12 buttons where chunk delivers 6/12 | delete `render.chunk` + its tests (-62 lines), port its two guards into `_fit`; do NOT switch deliver to render.chunk |
| B7 | **The slash-command path has no test** — every test stubs the kernel, so the `--json` shape is never seen; that is why A1-A4 are invisible to the suite | one test: every command renders, under MAX_MESSAGE_CHARS, not starting with `{`/`[`, parse_mode when Markdown |
| B8 | **Doctor checks the surface is alive, never that a reply is readable** — live doctor: 22 errors, 71 warnings, zero telegram findings, while /status ships JSON | extend `_telegram_surface` to run `tests.test_telegram_surface` where it runs `test_tg_render` |
| B9 | **Nobody can prove from the audit trail WHO approved** — `decided_by='chair'`, `decision_note=NULL`; the chat id is verified then discarded | one line in `_act`: `--note f"telegram:{chat_id}"` |
| B10 | **On B, one message approves — no second tap** (`chair.rs` matches a leading verb and dispatches). A's whole mutating design is two-tap; the same authority on B is one-tap | B's to fix: echo the ref + subject, dispatch only on an exact-ref follow-up |
| B11 | **On B, every other Chair message is a classifier JSON blob** — `classify` stdout returned verbatim; no session | route through `human_row()` or one sentence naming the classification |
| B12 | **`telegram_dm_topics_enabled` is declared, threaded through three layers, discarded** (`_dm_topics_enabled` unused) — the flag lies | delete the field + threadings + parameter (YAGNI); wiring is much larger |
| B13 | **`operant org holon notify` is a live second sender with no Chair gate** — any process that can run operant can post into the Chair's trusted DM; the `chair-notify` bylaws unit still points at it with a `command -v operant` probe that tests a binary exists | delete the `chair-notify` service block (the live seam is `[notify].command`), or restate it pointing at the dashboard adapter with a real probe; add the one-line `is_chair` gate if the code path stays |
| B14 | **`[notify].dropped_marker` can no longer match anything** — the marker is the old operant string; the live adapter prints a different one and exits 1 anyway | delete the key from instance config; keep the kernel's generic support |

## Nice to have

| # | finding | smallest fix |
|---|---|---|
| C1 | Armed tap never expires; a day-old 💬 Answer eats the next unrelated message. The file-mode comment is wrong (0644, not 0600 — the content is a chat id, not a secret) | store `ts`, ignore entries older than ~10 min, fix the comment |
| C2 | `/msg <id>` with no text answers "I don't know that one" and /help doesn't list the arity | one `elif` arm: "usage: /msg <id> <text>" |
| C3 | Six ad-hoc `[:3900]` cuts bypass the renderer's budget (3500) — the number is written six times | the same `_send` helper (lands with A2); zero literals |

## Lean

**-76 lines, -0 dependencies:** 62 in `render.py`'s dead `chunk` (+ ~58 test lines), 4 in
`_nav_row`, 10 in the six truncations, plus the `dropped_marker` line and ~8 lines of operant
config plumbing if the peer takes B12.

## Verified clean (do not re-audit)

Markdown escape on the one parse-mode path (deliver escapes first); A survives B being stopped;
no double-firing under the flock; token revocation covered by doctor (live: zero telegram
findings); no write conflict between the B-side edit targets and the peer's dirty operant files;
`render.py`'s budgets read by `_fit` from the renderer's own constants (no drift); schedules and
notify cursors safe under the double tick (one `write_txn`); all four tap send paths have tests;
`chair-check` live and correct; `pending` bounded by chat count.

## Open questions the audits could not close

1. Whether B's clock organ actually ticks (its log line never appears in the journal) — verify
   before relying on either answer.
2. Whether the bot titles get fixed in BotFather (Chair action, one minute, most of the "they're
   the same" perception).
3. The Notion 404's root cause (which data source is gone) — read the traceback only.
4. Operant was read-only throughout (peer's dirty WIP branch): no build, no tests, no restart.
---

## Addendum — live-architecture audits (2026-11-20, second round)

Two fresh read-only audits targeted the **live bots** (not the plan) with the operator's
actual messages as primary evidence. Both verified against the running code.

### The operator's two messages, root-caused (both audits agree)

1. **The `\-` `\(` soup (dashboard):** `deliver()` escapes the MarkdownV2 set
   (`holon_telegram.py:264`) and sends legacy `parse_mode: "Markdown"` (`:446`), which
   consumes only `` ` `` and `*` — every other backslash prints literally. Verified by both
   audits with a recording fake transport. NOT double-escaping, NOT missing parse_mode.
2. **The digest on the conversational bot:** TWO tickers race on one cursor. The gateway's
   clock organ (`clock = true`) fires `holon tick` inheriting `TELEGRAM_BOT_TOKEN` from
   `~/.operant/.env` (verified present); `deliver()` resolves env-first
   (`holon_telegram.py:796-840`), so the gateway-clock tick sends via @ip_holon_bot and
   the systemd tick (clean env) via @ip_holonc_bot. Proof: `notify_ts` exactly matches the
   gateway's `.clock/last_tick`. Nondeterministic surface. Dead buttons on B ride along
   (its router handles only `approval:`/`choice:`/`skill:`).
3. **The dispatch.crashed incident:** REAL — the ledger shows my shape dispatch to Juno
   (TransitionError: no shape role) recorded as a *crashed dispatch*; the doctor is correct
   that the schedule counter never saw it (direct claim, not schedule-fired). The kernel
   question: a role-mismatch refusal is recorded as a crash instead of a clean refusal.

### Where the audits disagree — the escaping fix

- **Red-team:** one line — `"Markdown"` → `"MarkdownV2"` (the escaper already emits the V2 set).
- **Ponytail:** delete the escaper and the parse_mode entirely (-19 lines, plain text).
  Their argument: legacy Markdown V1 has no intra-word `_` rule, the escaper and Telegram's
  parser are two implementations that must agree forever, and the file's own docstring
  records this already fired in production. A single new metacharacter or one kernel
  backslash defeats the escape and the digest retries forever.
- **Recommendation:** MarkdownV2 is the one-line fix that keeps the digest's bold headings;
  plain text is the delete-the-class fix that loses them. Either closes the operator's
  complaint. The plan stage should pick one and record why.

### New findings from the ponytail audit (not in round one)

| # | finding | fix |
|---|---|---|
| P1 | **The same item renders twice** — deliver prepends unfiltered prose to the filtered render (`body = f"{message}\n\n{text}"`, `:442`); the operator reads the item in two formats, the escaped one and the clean one | `body = text if rows else message` — one line |
| P2 | **B's `no_markdown()` is a lie on Telegram** — `telegram.rs` never reads `parse_markdown` (zero matches; every other gateway honours it); B unconditionally sends HTML, so a kernel digest with `<`/`>`/`&` arrives HTML-escaped | honour the flag in `send_telegram_inner` (~4 lines) or delete the flag |
| P3 | **Parse-rejection indistinguishable from network error** — `deliver` counts both as failed; the kernel retries a permanently-unparseable digest every 2 minutes forever | plain text (or #1) removes the 400 class; else classify on "can't parse entities" |
| P4 | **No test asserts the wire format** — the escaper tests assert the escaping HAPPENS, so they pass on the operator's bug and would fail under the fix | one fake-transport test: parse_mode absent, no `\` in text |
| P5 | **Two button builders, two vocabularies, zero shared code** (A `nav:`/`act:` vs B `approval:`/`choice:`/`skill:`) — by design across repos (law 10); the "similar infrastructure" is a coincidence of both using reply_markup | none — record it so nobody hunts for a shared module |
| P6 | **`_fit`'s row-to-bullet map is a heuristic** — one button row per item vs one per group on the incidents screen means leftover buttons attach to the last bullet; the code's own comment records 6 lines carrying 12 buttons | renderer returns `(line_no, buttons)` — real change |

### Verdict of the second round

The transport/auth/tap paths remain sound; the **rendering seam** is the defect, now with
live evidence: one parse_mode/escaper mismatch, one dual-ticker token leak, one
double-render. The two one-line fixes (MarkdownV2 or plain text; `clock = false`) plus
P1's one-liner close the operator's complaint. All of it feeds the plan stage of
`tsk_01M7TYR`; none of it was applied mid-plan (one-writer rule).

# SECTION G-LENSES

# FILE: research/audits/context-pack-2026-11-23-telegram-surface/G-LENSES.md (lines 1,62)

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
