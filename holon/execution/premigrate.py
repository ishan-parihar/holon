"""Pre-start schema catch-up for `holon supervisor run` (Phase 24A).

MEASURED LIVE 2026-12-22, twice in one day (migrations 0050 and 0051): a deploy
landed migrations while `holon.service` was running; on the next start every
writable `Kernel`/`KernelPool` open hit `db.SchemaBehind` — R7's deliberate
refusal — the process exited non-zero, and `Restart=always` crash-looped the
whole daemon until the shards were migrated by hand. The refusal is correct;
the missing piece was that NOTHING in the start path performed the deliberate
act `holon migrate` exists for.

`ensure(home)` is that act, scoped to the one entrypoint that owns the fleet:
before `supervisor run` builds its Kernel it snapshots every shard that is
behind (`var/backups/pre-migrate/<ts>/`, mode 0700, last 5 kept), applies the
pending migrations through `db.migrate` (the same lock + per-file transactions
`holon migrate` uses), and verifies `PRAGMA quick_check`. A shard that cannot
be backed up or migrated fails the start CLOSED — one `db_migrate_failed`
record, one non-zero exit — rather than crash-looping silently inside the
supervisor's children.

Opt-out: `[supervisor] prestart_migrate = false` in `holon.toml`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Any

from holon.core import db
from holon.core.paths import Home
from holon.core.topology import TopologyPaths, layout_mode

_KEEP_SNAPSHOTS = 5
_SAFE_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


def _enabled(home: Home) -> bool:
    """`[supervisor] prestart_migrate`, default on. Read the raw file — the Kernel
    that would load it is exactly what this guard runs BEFORE."""
    try:
        import tomllib
        if not home.config_file.is_file():
            return True
        cfg = tomllib.loads(home.config_file.read_text())
        return bool((cfg.get("supervisor") or {}).get("prestart_migrate", True))
    except Exception:
        return True


def _targets(home: Home) -> list[tuple[str, Path, str]]:
    """`(label, db_path, schema)` for every database a `supervisor run` opens:
    the whole `work` shard fleet in `multi_repo` (holding + ventures + services
    + plugins, the same set `KernelPool` fans out to), the resolved `work_db`
    (the legacy path wins in a half-finished migration), and `memory.db`."""
    out: list[tuple[str, Path, str]] = []
    seen: set[Path] = set()

    def add(label: str, path: Path, schema: str) -> None:
        rp = Path(path)
        if rp not in seen:
            seen.add(rp)
            out.append((label, rp, schema))

    if layout_mode(home.root) == "multi_repo":
        from holon.execution.pool import _discover_shards
        for sid, path in _discover_shards(home.root):
            add(sid, path, "work")
    add("work", home.work_db, "work")
    add("memory", home.memory_db, "memory")
    return out


def _snapshot_dir(home: Home) -> Path:
    root = TopologyPaths(home.root).backups_dir / "pre-migrate"
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    d = root / ts
    n = 2
    while d.exists():
        d = root / f"{ts}-{n}"
        n += 1
    d.mkdir(mode=0o700)
    os.chmod(d, 0o700)
    return d


def _prune(root: Path, keep: int = _KEEP_SNAPSHOTS) -> None:
    dirs = sorted((d for d in root.iterdir() if d.is_dir()), key=lambda p: p.name)
    for d in dirs[:-keep] if len(dirs) > keep else []:
        shutil.rmtree(d, ignore_errors=True)


def _quick_check_ok(conn: sqlite3.Connection) -> bool:
    row = conn.execute("PRAGMA quick_check").fetchone()
    return bool(row) and str(row[0]).lower() == "ok"


def _emit(home: Home, kind: str, **fields: Any) -> None:
    try:
        from holon.execution import runtime_log
        runtime_log.emit(home, kind, **fields)
    except Exception:
        pass


def _record_failure(home: Home, report: dict[str, Any]) -> None:
    """The fail-closed record: a `db_migrate_failed` event in the runtime log AND
    a durable JSON file beside the snapshots, so the alert survives log rotation."""
    _emit(home, "db_migrate_failed", shard=report.get("shard"), db=report.get("db"),
          error=report.get("error"))
    try:
        root = TopologyPaths(home.root).backups_dir / "pre-migrate"
        root.mkdir(parents=True, exist_ok=True)
        os.chmod(root, 0o700)
        tmp = root / "last_failure.json.tmp"
        tmp.write_text(json.dumps(report, indent=2, default=str))
        os.chmod(tmp, 0o600)
        os.replace(tmp, root / "last_failure.json")
    except OSError:
        pass


def ensure(home: Home) -> dict[str, Any]:
    """Snapshot + migrate every behind shard before the supervisor starts.

    Returns a report dict; `ok` False means the caller must refuse to start.
    Never raises: every failure is reported through the return value, the
    runtime log and `last_failure.json`.
    """
    report: dict[str, Any] = {"ok": True, "migrated": []}
    if not _enabled(home):
        report["skipped"] = "prestart_migrate disabled"
        return report
    snap_root: Path | None = None
    for label, path, schema in _targets(home):
        if not path.is_file():
            continue                     # a fresh shard initialises on Kernel open
        conn: sqlite3.Connection | None = None
        try:
            conn = db.connect(path)
            pending = db.pending(conn, schema)
            if not pending:
                continue
            if snap_root is None:
                snap_root = _snapshot_dir(home)
            snap = snap_root / f"{_SAFE_NAME.sub('_', label)}.db"
            dest = sqlite3.connect(str(snap))
            try:
                conn.backup(dest)        # the online backup API: consistent under WAL
            finally:
                dest.close()
            applied = db.migrate(conn, schema)
            if not _quick_check_ok(conn):
                raise RuntimeError(f"PRAGMA quick_check failed after migrating {label}")
            report["migrated"].append({
                "shard": label, "db": str(path), "schema": schema,
                "pending": pending, "applied": applied, "snapshot": str(snap)})
        except Exception as exc:
            report.update({"ok": False, "shard": label, "db": str(path),
                           "error": f"{type(exc).__name__}: {exc}"})
            _record_failure(home, report)
            return report
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
    if report["migrated"]:
        _emit(home, "db_pre_migrate", migrated=report["migrated"],
              snapshot_dir=str(snap_root))
        if snap_root is not None:
            _prune(snap_root.parent)
    return report
