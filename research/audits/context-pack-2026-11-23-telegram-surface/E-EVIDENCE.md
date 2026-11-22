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