"""Platform Plane (`holon.planes.platform`) — native replacement for legacy `platform-ops`.

Groups supervisor unit cohorts, isolation boundary checks, backup status, disk-space guardrails,
read-only SQLite durability checks, and runtime telemetry snapshots behind one acyclic L3 facade.
"""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path
from typing import Any

from holon.core import db as core_db
from holon.core.paths import Home
from holon.execution import isolation, runtime_log
from holon.execution.supervisor_units import LEGACY_UNITS, WATCHDOG_UNITS
from holon.integrity import backup
from holon.planes.platform import control_config, harnesses, janitor
from holon.planes.platform.control_config import (
    DEFAULT_CONTROL_CONFIG,
    load_control_config,
    validate_control_config,
)
from holon.planes.platform.harnesses import (
    discover_harnesses,
    probe_harnesses,
    render_harness_shims,
)
from holon.planes.platform.janitor import (
    apply_janitor_plan,
    rollback_janitor_batch,
    scan_workspace,
)

PLANE = {
    "id": "platform",
    "replaces_dept": "platform-ops",
    "layer": 3,
    "capabilities": (
        "supervisor_units",
        "isolation_probe",
        "isolation_reach",
        "disk_status",
        "db_health",
        "runtime_snapshot",
        "backup_status",
    ),
}

DISK_WARN_PCT = 15.0
DISK_ERROR_PCT = 10.0


def disk_status(home: Home | Path | str) -> dict[str, Any]:
    """Non-blocking disk free percentage check on `$HOLON_HOME`."""
    root = home.root if isinstance(home, Home) else Path(home)
    usage = shutil.disk_usage(root)
    free_pct = (usage.free / usage.total * 100.0) if usage.total else 0.0
    level = "ok"
    if free_pct < DISK_ERROR_PCT:
        level = "error"
    elif free_pct < DISK_WARN_PCT:
        level = "warning"
    return {
        "path": str(root),
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "free_bytes": usage.free,
        "free_pct": round(free_pct, 2),
        "level": level,
    }


def db_health(db_path: Path | str) -> dict[str, Any]:
    """Read-only durability probe for one SQLite database file."""
    p = Path(db_path)
    if not p.is_file():
        return {"path": str(p), "exists": False}
    conn = core_db.connect(p, readonly=True)
    try:
        sync = conn.execute("PRAGMA synchronous").fetchone()[0]
        jmode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        busy = conn.execute("PRAGMA busy_timeout").fetchone()[0]
        qc = conn.execute("PRAGMA quick_check(1)").fetchone()[0]
        return {
            "path": str(p),
            "exists": True,
            "synchronous": int(sync),
            "journal_mode": str(jmode),
            "busy_timeout_ms": int(busy),
            "quick_check": str(qc),
            "ok": str(qc).lower() == "ok",
        }
    except sqlite3.DatabaseError as e:
        return {"path": str(p), "exists": True, "ok": False, "error": f"{type(e).__name__}: {e}"}
    finally:
        core_db.close(conn)


def runtime_snapshot(home: Home | Path | str) -> dict[str, Any]:
    """Return the latest non-mutating runtime saturation snapshot."""
    return runtime_log.snapshot(home)


def isolation_probe(k) -> dict[str, Any]:
    """Probe the configured agent isolation runner."""
    return isolation.probe(k)


def isolation_reach(k) -> dict[str, Any]:
    """Compute the configured agent user's read/write reach."""
    return isolation.reach(k)


def backup_status(k) -> dict[str, Any]:
    """Inspect latest backup metadata without mutating snapshots."""
    return {"backups_dir": str(backup.backups_dir(k.home)) if hasattr(backup, "backups_dir") else str(k.home.root / "backups")}


__all__ = [
    "DEFAULT_CONTROL_CONFIG",
    "DISK_ERROR_PCT",
    "DISK_WARN_PCT",
    "LEGACY_UNITS",
    "PLANE",
    "WATCHDOG_UNITS",
    "apply_janitor_plan",
    "backup",
    "backup_status",
    "control_config",
    "db_health",
    "discover_harnesses",
    "disk_status",
    "harnesses",
    "isolation",
    "isolation_probe",
    "isolation_reach",
    "janitor",
    "load_control_config",
    "probe_harnesses",
    "render_harness_shims",
    "rollback_janitor_batch",
    "runtime_snapshot",
    "scan_workspace",
    "validate_control_config",
]
