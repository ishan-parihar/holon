# Deprecated host units — Phase 16A unified supervisor

Phase 16A replaced the fragmented per-automation systemd layout with ONE long-lived
`holon.service` daemon (`holon supervisor run`) that owns the tick loop, the dispatch
pool, and every long-lived child declared by a `service.toml` manifest. The units
below are **canon-retired**: they stay in this directory as reference until Phase 16B
removes the live copies from `~/.config/systemd/user/` — do NOT delete host files yet.

| Unit(s) | Was | Now |
|---|---|---|
| `holon-tick.{service,timer}` | `holon tick` every 2 min as a oneshot | the supervisor's inline tick loop (`[supervisor] tick_every_s`) |
| `holon-watchdog.{service,timer}` | N-1 liveness backstop reading `.clock/last_tick` | TICK-COUPLED `WATCHDOG=1` inside `holon.service` (`WatchdogSec` + `max_tick_stale_s`); a wedged daemon now actually restarts |
| `holon-broker.service` | second, unsupervised broker spawn path | the `broker` child of `holon.service` (isolation boundary configured ⇒ supervised child) |
| `holon-instance-autocommit.{service,timer}` | per-instance autocommit timer | a native `schedules` row or adopted automation inside the daemon |
| `holon-telegram-conversational.service` (in `adapters/telegram/`) | standalone poller unit | `tg-conversational` child via `adapters/telegram/service.conversational.toml` |
| `holon-telegram-dashboard.service` (in `adapters/telegram/`) | standalone poller unit | `tg-dashboard` child via `adapters/telegram/service.dashboard.toml` |
| any `holon-web-console.service` / hand-run `holon_web.py` | ad-hoc console process | `web-console` child via `adapters/web/service.toml` |
| `holon-watch-probe.timer` | external probe of the DEAD `execution/runtime/work.db` husk | inline `planes/platform/watch_probe` inside the daemon (`watch_probe_interval_s`) probing holding + every shard |

## What survives as `BRIDGE_EXTERNAL_SYSTEM`

Genuinely external host units — remote/privileged work that cannot live inside
`holon.service` (e.g. `holon-runner.service` on a remote executor, `trading-ops`
system-scope units needing root) — stay systemd-managed and are observed PASSIVELY by
the inline watch probe (`[watch_probe] external_units`). The probe reports; it never
manages them.

## The canonical unit

`holon.service` in this directory is the single host unit. `install.py` /
`holon supervisor install` owns writing it to `~/.config/systemd/user/`; everything
else above is legacy.
