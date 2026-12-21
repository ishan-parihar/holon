"""Sharded SQLite router for multi-repo Holding/Venture isolation.

Layer: L0 (depends only on `holon.core.db` and `holon.core.topology`).

Every writable connection enforces `journal_mode=WAL`, `synchronous=FULL`,
`foreign_keys=ON`, and `busy_timeout=30000` via `holon.core.db.apply_pragmas`.
Read-only connections use SQLite URI `mode=ro`.
"""

from __future__ import annotations

import sqlite3
import urllib.parse
from pathlib import Path

from holon.core.db import BUSY_TIMEOUT_MS, apply_pragmas, now
from holon.core.topology import TopologyPaths, validate_slug

_SHARD_SCHEMA = """
CREATE TABLE IF NOT EXISTS shard_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _open_sqlite(path: Path, *, readonly: bool = False,
                 busy_timeout_ms: int = BUSY_TIMEOUT_MS) -> sqlite3.Connection:
    if readonly:
        if not path.is_file():
            raise FileNotFoundError(f"shard database not found: {path}")
        encoded = urllib.parse.quote(str(path.resolve()), safe="/")
        conn = sqlite3.connect(f"file:{encoded}?mode=ro", uri=True,
                               timeout=busy_timeout_ms / 1000, isolation_level=None)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=busy_timeout_ms / 1000, isolation_level=None)
    conn.row_factory = sqlite3.Row
    apply_pragmas(conn, readonly=readonly, busy_timeout_ms=busy_timeout_ms)
    return conn


def ensure_shard_schema(conn: sqlite3.Connection, role: str, scope: str = "") -> None:
    """Create minimal idempotent `shard_meta` table identifying this shard."""
    conn.execute(_SHARD_SCHEMA)
    conn.execute(
        "INSERT OR IGNORE INTO shard_meta(key, value) VALUES ('role', ?)", (role,),
    )
    if scope:
        conn.execute(
            "INSERT OR IGNORE INTO shard_meta(key, value) VALUES ('scope', ?)", (scope,),
        )
    conn.execute(
        "INSERT OR IGNORE INTO shard_meta(key, value) VALUES ('created_at', ?)", (now(),),
    )


def attached_main_file(conn: sqlite3.Connection) -> Path | None:
    """Return the resolved filesystem path of the `main` database attached to `conn`."""
    for row in conn.execute("PRAGMA database_list"):
        name = row[1]
        file_path = row[2]
        if name == "main" and file_path:
            return Path(file_path).resolve()
    return None


class ShardRouter:
    """Routes Holding, Venture, Service, Memory, and Telemetry DB connections cleanly."""

    def __init__(self, home: Path | str) -> None:
        self.paths = TopologyPaths(Path(home))

    def shard_path(self, role: str, scope: str | None = None) -> Path:
        if role == "holding":
            return self.paths.holding_db
        if role == "telemetry":
            return self.paths.telemetry_db
        if role == "venture":
            return self.paths.venture_db(validate_slug(scope or ""))
        if role == "service":
            return self.paths.service_db(validate_slug(scope or ""))
        if role == "plugin":
            return self.paths.plugin_db(validate_slug(scope or ""))
        if role == "memory":
            return self.paths.memory_db(validate_slug(scope or ""))
        raise ValueError(f"unknown shard role: {role!r}")

    def _open(self, role: str, scope: str | None = None, *, readonly: bool = False,
              init: bool = True) -> sqlite3.Connection:
        path = self.shard_path(role, scope)
        conn = _open_sqlite(path, readonly=readonly)
        if not readonly and init:
            ensure_shard_schema(conn, role, scope or "")
        return conn

    def holding_db(self, *, readonly: bool = False, init: bool = True) -> sqlite3.Connection:
        return self._open("holding", readonly=readonly, init=init)

    def venture_db(self, slug: str, *, readonly: bool = False, init: bool = True) -> sqlite3.Connection:
        return self._open("venture", slug, readonly=readonly, init=init)

    def service_db(self, slug: str, *, readonly: bool = False, init: bool = True) -> sqlite3.Connection:
        return self._open("service", slug, readonly=readonly, init=init)

    def plugin_db(self, slug: str, *, readonly: bool = False, init: bool = True) -> sqlite3.Connection:
        return self._open("plugin", slug, readonly=readonly, init=init)

    def telemetry_db(self, *, readonly: bool = False, init: bool = True) -> sqlite3.Connection:
        return self._open("telemetry", readonly=readonly, init=init)

    def memory_db(self, scope: str, *, readonly: bool = False, init: bool = True) -> sqlite3.Connection:
        return self._open("memory", scope, readonly=readonly, init=init)

    def assert_isolated(self, conn: sqlite3.Connection, expected_role: str,
                        expected_scope: str | None = None) -> bool:
        """Verify `conn` is attached exclusively to its own shard file (no cross-venture bleed)."""
        rows = list(conn.execute("PRAGMA database_list"))
        if len(rows) != 1:
            return False
        expected = self.shard_path(expected_role, expected_scope).resolve()
        actual = attached_main_file(conn)
        return actual == expected

    def existing_shards(self) -> list[Path]:
        """List every `.db` file currently present under `var/db/`."""
        if not self.paths.db_dir.is_dir():
            return []
        return sorted(p for p in self.paths.db_dir.rglob("*.db") if p.is_file())
