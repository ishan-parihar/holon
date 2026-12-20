# adapters/systemd — the heartbeat and the broker as user units

**Phase 16A note:** the per-automation units this directory used to canonize
(`holon-tick.*`, `holon-watchdog.*`, `holon-broker.service`,
`holon-instance-autocommit.*`, the telegram/web poller units) are retired — see
[`DEPRECATED.md`](DEPRECATED.md). The single canonical unit is `holon.service`
(`holon supervisor run`); every long-lived child is declared by a `service.toml`
manifest and supervised inside it. Genuinely external units (`BRIDGE_EXTERNAL_SYSTEM`)
stay systemd-managed and are observed passively by the daemon's inline watch probe.

Two units and a timer, installed by `install.py` when a machine becomes an instance. They are the
only adapter that is not a harness: there is no driver, no installer and no identity sync, because
what it adapts is the **init system** rather than an agent runtime.

## `holon-tick.timer` → `holon-tick.service`

The heartbeat. It runs `holon tick` every two minutes (`OnUnitActiveSec=2min`), which is the cadence
`[healing] doctor_every_min` and `[cadence]` are measured against — a loop whose own period is
shorter than its work is a loop that skips, so the tick takes an exclusive lock
(`.tick.lock`, `flock(LOCK_EX|LOCK_NB)`) and exits `{"busy": true}` rather than queueing.

`holon tick` is also the process that opens incidents, runs retros and takes the backup. That is why
`AGENTS.md` says an uncommitted edit is live in production on the next tick: the timer runs whatever
is on disk.

## `holon-broker.service`

The broker: the organization, for agents running as `[isolation] agent_user`. It serves agents'
`holon` calls on an abstract Unix socket, authenticating each by its run token or employee key —
**never by the Chair key**. `Restart=always` with a five-second backoff, because an agent's call
failing because the broker was restarting is indistinguishable from a refusal.

## Why there is no driver

Every other adapter answers "how does this harness run a body". This one answers "how does the
machine keep the kernel alive", which is a different question with a different owner: `install.py`
writes these units, and `holon doctor` reads them back (`scope.drift` when the installer's inputs
moved and the units were not re-run).

## What is deliberately not here

- **No `holon-broker.socket` unit.** The broker binds an abstract socket from Python
  (`isolation.listen`), which systemd cannot pass in; socket activation would need a second seam for
  no gain.
- **No `holon-doctor.service`.** The doctor runs *inside* the tick, not beside it. A second timer
  would race the tick's own lock and produce two answers to "is this instance healthy".
- **No `ExecStartPre` guard.** A unit that refuses to start when `holon` is missing would take the
  heartbeat down with it, and the heartbeat is the thing that reports the loss.