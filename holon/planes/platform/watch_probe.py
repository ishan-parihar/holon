"""Inline multi-shard integrity probe (`holon.planes.platform.watch_probe`, Phase 16A).

Replaces the dead `holon-watch-probe.timer`: the old probe checked the LEGACY
`execution/runtime/work.db` husk in `multi_repo` mode — corruption-blind exactly
where it mattered. This probe runs INSIDE `holon.service` on its own thread
(`[supervisor] watch_probe_interval_s`, default 300 s, 0 = off) so it still reports
while the tick loop is wedged — a frozen clock is one of the things it exists to
name.

Checks, all read-only:

  clock.stale / clock.missing   `.clock/last_tick` older than `[supervisor]
                                max_tick_stale_s` (or absent entirely)
  db.<shard>                    `PRAGMA quick_check` + `journal_mode=wal` +
                                `synchronous=FULL` on `var/db/holding.db` and EVERY
                                `var/db/{ventures,services}/*.db` shard — in
                                `legacy_single` mode the live `work.db` instead.
                                The `execution/runtime/work.db` husk is NEVER probed
                                in multi_repo mode: it is not a database anything
                                reads.
  unit.<name>                   `[watch_probe] external_units` — passive
                                `systemctl is-active` observer for genuinely
                                external host units (`BRIDGE_EXTERNAL_SYSTEM`),
                                in BOTH the user and system scopes (the runner
                                unit is a system unit): the probe REPORTS, it
                                never manages them.
  service.<id>                  the daemon's own `state.json` `services` snapshot:
                                a `broken` child or one whose readiness probe has
                                been failing is a finding, not a restart statistic.

Alerts go to `alert_fn(title, detail)` — the CLI wires it to `Kernel._incident`,
which routes through `[notify]` and `immune_incidents` when the control plane is
enabled. ZERO direct Telegram/`urllib` calls live here (law: no adapter names in
`holon/`).
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from holon.core.db import BUSY_TIMEOUT_MS, apply_pragmas
from holon.core.topology import TopologyPaths, layout_mode

AlertFn = Callable[[str, str], None]


def _shard_dbs(root: Path) -> list[tuple[str, Path]]:
    """(label, db_path) for every LIVE database of this instance — never the
    `execution/runtime/work.db` husk in multi_repo mode."""
    if layout_mode(root) != "multi_repo":
        return [("work", root / "execution" / "runtime" / "work.db")]
    tp = TopologyPaths(root)
    out = [("holding", tp.holding_db)]
    for sub, prefix in (("ventures", "venture"), ("services", "service")):
        d = tp.db_dir / sub
        if d.is_dir():
            for db in sorted(d.glob("*.db")):
                out.append((f"{prefix}:{db.stem}", db))
    return out


def _check_db(label: str, path: Path, findings: list[dict]) -> None:
    """`PRAGMA quick_check` + WAL + `synchronous=FULL` on one shard, read-only.
    A missing file is fine (a shard that was never opened); a present-but-bad one
    is the corruption the dead husk-probe could never see."""
    if not path.is_file():
        return
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True,
                               timeout=BUSY_TIMEOUT_MS / 1000, isolation_level=None)
        apply_pragmas(conn, readonly=True)
        row = conn.execute("PRAGMA quick_check(1)").fetchone()
        verdict = str(row[0]) if row else "unknown"
        if verdict.lower() != "ok":
            findings.append({"check": f"db.{label}", "severity": "error",
                             "detail": f"{path}: quick_check={verdict}"})
            return
        journal = str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()
        sync = conn.execute("PRAGMA synchronous").fetchone()[0]
        if journal != "wal":
            findings.append({"check": f"db.{label}", "severity": "warn",
                             "detail": f"{path}: journal_mode={journal}, expected wal"})
        if int(sync) != 2:  # synchronous=FULL — the durability invariant
            findings.append({"check": f"db.{label}", "severity": "warn",
                             "detail": f"{path}: synchronous={sync}, expected FULL(2)"})
    except sqlite3.Error as e:
        findings.append({"check": f"db.{label}", "severity": "error",
                         "detail": f"{path}: {type(e).__name__}: {e}"})
    finally:
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass


def _check_clock(root: Path, stale_s: float, findings: list[dict], now: float) -> None:
    path = root / ".clock" / "last_tick"
    try:
        ts = int(path.read_text().strip())
    except (OSError, ValueError):
        findings.append({"check": "clock.missing", "severity": "error",
                         "detail": f"{path} absent or unreadable — no tick has ever "
                                   "completed on this instance"})
        return
    age = now - ts
    if age > stale_s:
        findings.append({"check": "clock.stale", "severity": "error",
                         "detail": f".clock/last_tick is {int(age)}s old "
                                   f"(bound {int(stale_s)}s) — the tick loop is down "
                                   "or wedged"})


def _unit_states(unit: str) -> list[tuple[str, str, int]]:
    """`(scope, state, rc)` for every systemd scope that HAS the unit.

    `is-active` answers `inactive` for a unit the scope does not have at all,
    so the scope is settled first: `cat` loads the fragment only where the unit
    exists. The isolation runner is a SYSTEM unit (`/etc/systemd/system/
    holon-runner.service`, written by `isolation plan`'s root script) — a
    `--user`-only probe read `inactive` for it on every sweep and opened
    `unit.holon-runner.service` incidents against a runner that was up
    (measured live: `systemctl is-active` = active, `--user` = inactive,
    user scope has no such unit)."""
    out: list[tuple[str, str, int]] = []
    for prefix, scope in ((["systemctl", "--user"], "user"), (["systemctl"], "system")):
        try:
            if subprocess.run(prefix + ["cat", unit], capture_output=True,
                              timeout=10).returncode != 0:
                # `cat` reads fragments; a generated/transient unit has none —
                # `list-units` still names it while it is loaded.
                loaded = subprocess.run(prefix + ["list-units", "--all", "--no-legend", unit],
                                        capture_output=True, text=True, timeout=10)
                if not (loaded.stdout or "").strip():
                    continue
        except (OSError, subprocess.SubprocessError):
            continue
        try:
            r = subprocess.run(prefix + ["is-active", unit],
                               capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            continue
        state = (r.stdout or "").strip() or (r.stderr or "").strip()
        out.append((scope, state, r.returncode))
    return out


def _check_unit(unit: str, findings: list[dict]) -> None:
    """Passive observer for an EXTERNAL host unit (`BRIDGE_EXTERNAL_SYSTEM`):
    `is-active` only — the probe reports state, it never starts/stops anything.
    A unit that exists in NEITHER scope is still a finding: the declaration
    names automation that is not running anywhere."""
    try:
        states = _unit_states(unit)
    except (OSError, subprocess.SubprocessError):
        return   # no systemd on this host: nothing to observe, not a finding
    if not states:
        findings.append({"check": f"unit.{unit}", "severity": "error",
                         "detail": f"external unit {unit} is not loaded in the "
                                   "user or system scope — declared automation "
                                   "is not running anywhere"})
        return
    for scope, state, rc in states:
        if rc == 0 and state == "active":
            continue
        if state in ("failed", "inactive"):
            findings.append({"check": f"unit.{unit}", "severity": "error",
                             "detail": f"external {scope} unit {unit} is {state} — an outside "
                                       "automation is down (managed by its own unit, "
                                       "not by holon.service)"})


def _check_services(root: Path, findings: list[dict]) -> None:
    """The daemon's own child-service snapshot (`state.json` → `services`): broken
    breakers and failing readiness probes are findings — the same facts `poll`
    escalates, readable by a second process."""
    try:
        from holon.execution import runtime_log
        state = runtime_log.read_state(root)
    except Exception:
        return
    services = (state or {}).get("services") or {}
    if not isinstance(services, dict):
        return
    for name in sorted(services):
        s = services[name] or {}
        if s.get("broken"):
            findings.append({"check": f"service.{name}", "severity": "error",
                             "detail": f"supervised child '{name}' breaker is OPEN "
                                       f"(last_exit={s.get('last_exit')})"})
        elif s.get("alive") and s.get("health_ok") is False:
            findings.append({"check": f"service.{name}", "severity": "warn",
                             "detail": f"supervised child '{name}' is alive but its "
                                       f"readiness probe is failing "
                                       f"({int(s.get('unhealthy_s') or 0)}s)"})


def probe(home_root, *, config: dict | None = None,
          now: float | None = None) -> list[dict]:
    """Run every check once; return the findings (empty = healthy). Pure reads —
    no writes, no spawns beyond `systemctl is-active`."""
    root = Path(home_root)
    config = config or {}
    sup = config.get("supervisor") or {}
    wp = config.get("watch_probe") or {}
    now = float(now if now is not None else time.time())
    stale_s = float(sup.get("max_tick_stale_s", 300) or 300)
    findings: list[dict] = []
    _check_clock(root, stale_s, findings, now)
    for label, db_path in _shard_dbs(root):
        _check_db(label, db_path, findings)
    for unit in wp.get("external_units") or []:
        _check_unit(str(unit), findings)
    _check_services(root, findings)
    return findings


def run_once(home_root, *, config: dict | None = None,
             alert_fn: AlertFn | None = None, now: float | None = None) -> dict:
    """`probe` + alert routing: each finding becomes one `alert_fn(title, detail)`
    call — the daemon wires that to `Kernel._incident` (`[notify]` +
    `immune_incidents`). Dedup is the incident path's job (`_incident_open`), so a
    persistent fault alerts once, not every interval."""
    findings = probe(home_root, config=config, now=now)
    alerted = 0
    if alert_fn is not None:
        for f in findings:
            try:
                alert_fn(f"watch probe {f['check']}", f["detail"])
                alerted += 1
            except Exception:
                pass
    return {"findings": findings, "alerted": alerted, "ok": not findings}


__all__ = ["probe", "run_once"]
