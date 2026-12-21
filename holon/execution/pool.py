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

from holon.core import runtime_hooks, vocab
from holon.core.db import BUSY_TIMEOUT_MS, SchemaBehind, apply_pragmas, write_txn
from holon.core.paths import Home
from holon.core.topology import TopologyPaths, layout_mode, validate_slug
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
    if tp.plugins.is_dir():
        for entry in sorted(tp.plugins.iterdir(), key=lambda p: p.name):
            if entry.is_dir() and not entry.name.startswith("."):
                shards.append((f"plugin:{entry.name}", tp.plugin_db(entry.name)))
    # Include pre-existing venture/service/plugin DB files even if their repo dir is absent.
    seen = {sid for sid, _ in shards}
    for kind, dbs_dir, mk in (("venture", tp.db_dir / "ventures", tp.venture_db),
                              ("service", tp.db_dir / "services", tp.service_db),
                              ("plugin", tp.db_dir / "plugins", tp.plugin_db)):
        if not dbs_dir.is_dir():
            continue
        for db_file in sorted(dbs_dir.glob("*.db"), key=lambda p: p.name):
            sid = f"{kind}:{db_file.stem}"
            if sid not in seen:
                shards.append((sid, db_file))
                seen.add(sid)
    return shards


def _scope_db(home_root: Path, scope: str) -> Path | None:
    """Resolve a scope label (`holding`, `venture:<slug>`, ...) to its shard DB path.

    Returns None for an unparseable or unknown scope — callers decide whether an
    unknown scope is a usage error (CLI) or a skipped delegation (pool sync).
    """
    tp = TopologyPaths(home_root)
    if scope == "holding":
        return tp.holding_db
    kind, sep, slug = str(scope).partition(":")
    if not sep or not slug:
        return None
    try:
        slug = validate_slug(slug)
    except ValueError:
        return None
    if kind == "venture":
        return tp.venture_db(slug)
    if kind == "service":
        return tp.service_db(slug)
    if kind == "plugin":
        return tp.plugin_db(slug)
    return None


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
        actor: str = CHAIR,
        readonly: bool = False,
    ) -> None:
        self.home = home
        self.shards = shards
        self.mode = mode
        self.errors: dict[str, str] = dict(errors or {})
        self.alarms: list[dict[str, str]] = list(alarms or [])
        self._on_alarm = on_alarm
        self._actor = actor
        self._readonly = readonly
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
            return cls(h, shards, mode="legacy_single", errors=errors, alarms=alarms,
                       on_alarm=on_alarm, actor=actor, readonly=readonly)

        for shard_id, db_path in _discover_shards(h.root):
            if readonly and not db_path.is_file():
                # A repo with no shard DB yet has nothing a read-only pool can
                # answer from; opening it would only raise FileNotFoundError and
                # page a db_corrupt_alarm for a database that was never corrupt.
                continue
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

        return cls(h, shards, mode="multi_repo", errors=errors, alarms=alarms,
                   on_alarm=on_alarm, actor=actor, readonly=readonly)

    def get(self, shard_id: str) -> Any | None:
        return self.shards.get(shard_id)

    # ── cross-shard delegation (C-04) ─────────────────────────────────────
    #
    # A delegation is TWO rows on TWO shards plus hash-chained events on both:
    # the ORIGIN shard keeps a tracking stub (`target_shard` set,
    # `delegation_status='delegated'`, status `waiting` — never expanded, so it
    # spawns no stages of its own), and the TARGET shard gets the executable
    # child (`origin_shard`/`origin_task_id` set, `delegation_status='in_progress'`,
    # first stage `ready` via the ordinary `_expand` path). `sync_delegations`
    # walks every shard's children and mirrors terminal/escalation states back
    # onto the origin stub; it is idempotent and runs inside `tick_all`.

    def _ensure_kernel(self, scope: str) -> Any | None:
        """The shard's Kernel, opened on demand when discovery never reached it
        (a plugin repo scaffolded after the pool booted, a scope named directly)."""
        if scope in self.shards:
            return self.shards[scope]
        if scope in self.errors:
            return None  # already failed integrity/open once; do not re-alarm every tick
        if self.mode != "multi_repo":
            return self.shards.get("legacy") if scope in ("holding", "legacy") else None
        db_path = _scope_db(self.home.root, scope)
        if db_path is None:
            return None
        ok, verdict = _quick_check_ok(db_path)
        if not ok:
            msg = f"shard {scope} failed integrity check ({verdict}): {db_path}"
            self._emit_alarm("db_corrupt_alarm", scope, msg)
            return None
        from holon.execution.service import Kernel
        try:
            k = Kernel(self.home, actor=self._actor, readonly=self._readonly,
                       work_db_path=db_path, shard_id=scope)
        except (sqlite3.Error, OSError, SchemaBehind) as exc:
            msg = f"shard {scope} failed to open: {type(exc).__name__}: {exc}"
            self._emit_alarm("db_corrupt_alarm", scope, msg)
            return None
        self.shards[scope] = k
        return k

    def delegate_task(self, origin_scope: str, target_scope: str, title: str, intent: str, *,
                      objective_id: str | None = None, process_id: str | None = None,
                      risk: str = "normal", actor: str = "ceo") -> dict:
        """Delegate work from `origin_scope` to `target_scope` (C-04).

        Creates the tracking stub on the origin shard and the executable child on
        the target shard, with a hash-chained event on each. `process_id` rides
        the event notes (there is no tasks column for it); `objective_id` binds
        the child the way `task add --objective` does. Returns both rows.
        """
        if self.mode != "multi_repo":
            raise ValueError("delegation requires a multi_repo workspace "
                             "(holding + venture/service/plugin shards)")
        if self._readonly:
            raise ValueError("a read-only pool cannot delegate work")
        origin_scope, target_scope = str(origin_scope), str(target_scope)
        if origin_scope == target_scope:
            raise ValueError(f"cannot delegate within the same scope `{origin_scope}`")
        from holon.core.topology import known_scopes
        known = known_scopes(self.home.root)
        for scope in (origin_scope, target_scope):
            if scope not in known:
                raise ValueError(f"unknown scope `{scope}` "
                                 f"(known: {', '.join(sorted(known)) or 'holding'})")
        origin_k, target_k = self._ensure_kernel(origin_scope), self._ensure_kernel(target_scope)
        if origin_k is None or target_k is None:
            raise ValueError("a delegation endpoint shard failed to open; see pool.errors")
        proc_note = f" under process {process_id}" if process_id else ""
        # 1. The origin stub: a work row that never expands — its only job is to
        #    carry the delegation until sync_delegations settles it.
        stub = origin_k.work.add_work(
            title, intent, expand=False, source=vocab.CHAIR, requested_by=actor,
            risk=risk, objective_id=objective_id)
        # 2. The target child: ordinary intake, so `_expand` queues its first
        #    stage `ready` exactly like `task add` does on that shard.
        child = target_k.work.add_work(
            title, intent, source=vocab.CHAIR, requested_by=actor,
            risk=risk, objective_id=objective_id)
        with write_txn(origin_k.work.conn):
            origin_k.work._set(
                stub["id"], "waiting",
                f"delegated to {target_scope}{proc_note}; child {child['id']}",
                actor, target_shard=target_scope, delegation_status="delegated",
                external_assignee_ref=child["id"])
        with write_txn(target_k.work.conn):
            target_k.work._set(
                child["id"], child["status"],
                f"delegated from {origin_scope} (stub {stub['id']}){proc_note}",
                actor, origin_shard=origin_scope, origin_task_id=stub["id"],
                delegation_status="in_progress", external_assignee_ref=stub["id"])
        return {"origin_scope": origin_scope, "target_scope": target_scope,
                "stub": origin_k.work.get(stub["id"]), "child": target_k.work.get(child["id"]),
                "process_id": process_id}

    _DELEGATION_MAP = {"done": ("done", "completed"), "failed": ("failed", "failed"),
                       "cancelled": ("cancelled", "cancelled"),
                       "needs_input": ("needs_input", "needs_input")}

    def sync_delegations(self) -> dict:
        """Propagate delegated-child states back to their origin stubs. Idempotent.

        For every shard, children are the work rows carrying `origin_task_id`.
        A child that reached a terminal status or `needs_input` updates its origin
        stub's `delegation_status` (and status) exactly once; repeated calls are
        no-ops. A stub the Chair already closed is never resurrected.
        """
        if self._readonly:
            return {"synced": []}
        synced: list[dict] = []
        for shard_id, _db in _discover_shards(self.home.root):
            child_k = self._ensure_kernel(shard_id)
            if child_k is None or getattr(child_k, "readonly", False):
                continue
            try:
                rows = child_k.work.conn.execute(
                    "SELECT id, status, outcome, blocked_reason, origin_shard, origin_task_id "
                    "FROM tasks WHERE origin_task_id IS NOT NULL AND stage IS NULL").fetchall()
            except sqlite3.Error:
                continue
            for r in rows:
                mapped = self._DELEGATION_MAP.get(r["status"])
                if mapped is None:
                    continue  # still in flight: nothing to propagate yet
                stub_status, del_status = mapped
                origin_k = self._ensure_kernel(str(r["origin_shard"] or ""))
                if origin_k is None or getattr(origin_k, "readonly", False):
                    continue
                try:
                    stub = origin_k.work.get(r["origin_task_id"])
                except Exception:
                    continue  # stub gone (shard reset?): the child stands alone
                if stub["status"] in vocab.TERMINAL:
                    continue  # a closed stub stays closed — sync never resurrects it
                if (stub.get("delegation_status") == del_status
                        and stub.get("status") == stub_status):
                    continue  # already propagated: idempotent
                note = (f"delegated work {r['id']} on {shard_id} is {r['status']}"
                        + (f": {r['outcome']}" if r["outcome"] else ""))
                cols: dict[str, Any] = {"delegation_status": del_status}
                if stub_status == "needs_input" and r["blocked_reason"]:
                    cols["blocked_reason"] = str(r["blocked_reason"])[:500]
                try:
                    with write_txn(origin_k.work.conn):
                        origin_k.work._set(stub["id"], stub_status, note, "kernel", **cols)
                except Exception:
                    continue  # a racing close or a schema skew must not stall the sweep
                synced.append({"stub": stub["id"], "child": r["id"],
                               "origin_shard": r["origin_shard"], "shard": shard_id,
                               "delegation_status": del_status})
        return {"synced": synced}

    def tick_all(
        self,
        *,
        foreground: bool = False,
        global_max_slots: int = 10,
    ) -> dict[str, Any]:
        """Tick every healthy shard round-robin with fault isolation and shared slot cap."""
        # Delegation sync rides the tick: a child that finished (or escalated) on
        # its shard since the last sweep settles the origin stub now, so the
        # holding side learns about venture outcomes on the same cadence it
        # learns about everything else. A sync fault is recorded, never fatal —
        # one broken delegation must not stall every shard's tick.
        try:
            self.sync_delegations()
        except Exception as exc:
            self.errors["__delegations__"] = f"{type(exc).__name__}: {exc}"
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
