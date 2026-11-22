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