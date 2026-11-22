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