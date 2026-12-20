"""Multi-shard `KernelPool` router (`holon.execution.pool`).

Layer: L2 (`holon.execution.pool`, stdlib-only).

In `legacy_single` mode, wraps the single `Kernel(home.work_db)` under key `"legacy"`.
In `multi_repo` mode, discovers `holding.db`, `var/db/ventures/<slug>.db`, and
`var/db/services/<slug>.db`, isolating corrupt/locked shards with a `db_corrupt_alarm`
callback so a single broken shard never stalls any other shard.
"""

from __future__ import annotations

import importlib
import sqlite3
from pathlib import Path
from typing import Any, Callable

from holon.core import runtime_hooks
from holon.core.db import BUSY_TIMEOUT_MS, SchemaBehind, apply_pragmas
from holon.core.paths import Home
from holon.core.topology import TopologyPaths, layout_mode
from holon.core.vocab import CHAIR

AlarmCallback = Callable[[str, str, str], None]


def _quick_check_ok(db_path: Path) -> tuple[bool, str]:
    """Verify an existing shard DB passes `PRAGMA quick_check` before opening a Kernel."""
    if not db_path.is_file():
        return True, "new"
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(
            f"file:{db_path.resolve()}?mode=ro",
            uri=True,
            timeout=BUSY_TIMEOUT_MS / 1000,
            isolation_level=None,
        )
        apply_pragmas(conn, readonly=True)
        row = conn.execute("PRAGMA quick_check(1)").fetchone()
        verdict = str(row[0]) if row else "unknown"
        return (verdict.lower() == "ok"), verdict
    except sqlite3.Error as exc:
        return False, f"{type(exc).__name__}: {exc}"
    finally:
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass


def _discover_shards(home_root: Path) -> list[tuple[str, Path]]:
    """Return ordered `(shard_id, db_path)` pairs for a `multi_repo` workspace."""
    tp = TopologyPaths(home_root)
    shards: list[tuple[str, Path]] = [("holding", tp.holding_db)]
    if tp.ventures.is_dir():
        for entry in sorted(tp.ventures.iterdir(), key=lambda p: p.name):
            if entry.is_dir() and not entry.name.startswith("."):
                shards.append((f"venture:{entry.name}", tp.venture_db(entry.name)))
    if tp.services.is_dir():
        for entry in sorted(tp.services.iterdir(), key=lambda p: p.name):
            if entry.is_dir() and not entry.name.startswith("."):
                shards.append((f"service:{entry.name}", tp.service_db(entry.name)))
    # Include pre-existing venture/service DB files even if their repo dir is absent.
    venture_dbs_dir = tp.db_dir / "ventures"
    if venture_dbs_dir.is_dir():
        seen = {sid for sid, _ in shards}
        for db_file in sorted(venture_dbs_dir.glob("*.db"), key=lambda p: p.name):
            sid = f"venture:{db_file.stem}"
            if sid not in seen:
                shards.append((sid, db_file))
    return shards


class KernelPool:
    """Fault-isolated router over one legacy `Kernel` or many `multi_repo` shard `Kernel`s."""

    def __init__(
        self,
        home: Home,
        shards: dict[str, Any],
        *,
        mode: str,
        errors: dict[str, str] | None = None,
        alarms: list[dict[str, str]] | None = None,
        on_alarm: AlarmCallback | None = None,
    ) -> None:
        self.home = home
        self.shards = shards
        self.mode = mode
        self.errors: dict[str, str] = dict(errors or {})
        self.alarms: list[dict[str, str]] = list(alarms or [])
        self._on_alarm = on_alarm
        self._cursor = 0

    def _emit_alarm(self, kind: str, shard_id: str, detail: str) -> None:
        record = {"kind": kind, "shard_id": shard_id, "detail": detail}
        self.alarms.append(record)
        self.errors[shard_id] = detail
        if self._on_alarm is not None:
            try:
                self._on_alarm(kind, shard_id, detail)
            except Exception:
                pass

    @classmethod
    def for_home(
        cls,
        home: Home | Path | str,
        *,
        actor: str = CHAIR,
        readonly: bool = False,
        on_alarm: AlarmCallback | None = None,
        install_hooks: bool = True,
    ) -> "KernelPool":
        """Open a `KernelPool` matching `home`'s layout (`legacy_single` or `multi_repo`)."""
        if install_hooks and not runtime_hooks.plane_hooks_installed():
            importlib.import_module("holon.planes.runtime_wiring").install_plane_hooks()

        from holon.execution.service import Kernel

        h = home if isinstance(home, Home) else Home(Path(home))
        mode = layout_mode(h.root)
        shards: dict[str, Any] = {}
        errors: dict[str, str] = {}
        alarms: list[dict[str, str]] = []

        if mode != "multi_repo":
            shards["legacy"] = Kernel(h, actor=actor, readonly=readonly)
            return cls(h, shards, mode="legacy_single", errors=errors, alarms=alarms, on_alarm=on_alarm)

        for shard_id, db_path in _discover_shards(h.root):
            ok, verdict = _quick_check_ok(db_path)
            if not ok:
                msg = f"shard {shard_id} failed integrity check ({verdict}): {db_path}"
                errors[shard_id] = msg
                alarms.append({"kind": "db_corrupt_alarm", "shard_id": shard_id, "detail": msg})
                if on_alarm is not None:
                    try:
                        on_alarm("db_corrupt_alarm", shard_id, msg)
                    except Exception:
                        pass
                continue
            try:
                k = Kernel(
                    h,
                    actor=actor,
                    readonly=readonly,
                    work_db_path=db_path,
                    shard_id=shard_id,
                )
                shards[shard_id] = k
            except (sqlite3.Error, OSError, SchemaBehind) as exc:
                msg = f"shard {shard_id} failed to open: {type(exc).__name__}: {exc}"
                errors[shard_id] = msg
                alarms.append({"kind": "db_corrupt_alarm", "shard_id": shard_id, "detail": msg})
                if on_alarm is not None:
                    try:
                        on_alarm("db_corrupt_alarm", shard_id, msg)
                    except Exception:
                        pass

        return cls(h, shards, mode="multi_repo", errors=errors, alarms=alarms, on_alarm=on_alarm)

    def get(self, shard_id: str) -> Any | None:
        return self.shards.get(shard_id)

    def tick_all(
        self,
        *,
        foreground: bool = False,
        global_max_slots: int = 10,
    ) -> dict[str, Any]:
        """Tick every healthy shard round-robin with fault isolation and shared slot cap."""
        ids = list(self.shards.keys())
        if not ids:
            return {"mode": self.mode, "results": {}, "errors": dict(self.errors), "alarms": list(self.alarms)}

        # Round-robin rotation so no single shard permanently gets first claim on the budget.
        start = self._cursor % len(ids)
        ordered = ids[start:] + ids[:start]
        self._cursor = (start + 1) % len(ids)

        results: dict[str, Any] = {}
        remaining_slots = max(1, int(global_max_slots))
        for sid in ordered:
            if remaining_slots <= 0:
                break
            k = self.shards[sid]
            try:
                out = k.tick(foreground=foreground)
                results[sid] = out
                fired = (out or {}).get("fired") or []
                remaining_slots = max(0, remaining_slots - len(fired))
            except sqlite3.DatabaseError as exc:
                self._emit_alarm("db_corrupt_alarm", sid, f"{type(exc).__name__}: {exc}")
                results[sid] = {"error": str(exc), "alarm": "db_corrupt_alarm"}
            except Exception as exc:
                self.errors[sid] = f"{type(exc).__name__}: {exc}"
                results[sid] = {"error": str(exc)}

        return {
            "mode": self.mode,
            "ticked": len(results),
            "results": results,
            "errors": dict(self.errors),
            "alarms": list(self.alarms),
        }

    def close(self) -> None:
        for k in self.shards.values():
            try:
                k.close()
            except Exception:
                pass


__all__ = ["KernelPool"]
