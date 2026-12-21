"""Shared read-projection plumbing for `/api/v1/*` (Sprint 8 split).

TTL cache with single-flight + stale-while-revalidate, read-only shard
connections, and row helpers — the pieces every `proj_*` module and the
`projections` facade share. No endpoint logic lives here.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from holon.ux import alerts as ux_alerts

_CACHE: dict[str, tuple[float, Any]] = {}
_CACHE_LOCK = threading.Lock()
_INFLIGHT: dict[str, Any] = {}


def _refresh_async(key: str, ttl_s: float, fn, gate) -> None:
    """Daemon-thread stale-while-revalidate recompute (dies with the process,
    so server shutdown needs no explicit join)."""
    def _run() -> None:
        try:
            value = fn()
            with _CACHE_LOCK:
                _CACHE[key] = (time.time() + ttl_s, value)
        except Exception:
            pass  # keep serving stale; the next request retries the refresh
        finally:
            with _CACHE_LOCK:
                _INFLIGHT.pop(key, None)
            gate.set()
    threading.Thread(target=_run, daemon=True, name=f"holon-cache-{key}").start()


def _cached(key: str, ttl_s: float, fn):
    """TTL cache with single-flight + stale-while-revalidate.

    Cold misses compute synchronously under a per-key gate (concurrent tabs
    share one 15-25s estate scan). Once a value exists, TTL expiry returns the
    stale value immediately and refreshes in a daemon thread — the Sprint-7
    cold-scan latency (janitor sweep ~18s) is paid once at boot warm-up, never
    on a request path."""
    now_t = time.time()
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit is not None and now_t < hit[0]:
            return hit[1]
        gate = _INFLIGHT.get(key)
        if gate is None:
            gate = threading.Event()
            _INFLIGHT[key] = gate
            owner = True
        else:
            owner = False
        if hit is not None:
            # Expired but present: serve stale, refresh in background.
            if owner:
                _refresh_async(key, ttl_s, fn, gate)
            return hit[1]
    if not owner:
        gate.wait(timeout=120)
        with _CACHE_LOCK:
            hit = _CACHE.get(key)
            if hit is not None:
                return hit[1]
        return fn()  # compute died — fall through and retry ourselves
    try:
        value = fn()
        with _CACHE_LOCK:
            _CACHE[key] = (now_t + ttl_s, value)
            while len(_CACHE) > 128:
                oldest = min(_CACHE, key=lambda kk: _CACHE[kk][0])
                del _CACHE[oldest]
        return value
    finally:
        with _CACHE_LOCK:
            _INFLIGHT.pop(key, None)
        gate.set()


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def _connect_ro(db_path: Path) -> sqlite3.Connection | None:
    if not db_path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True,
                               timeout=10)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error:
        return None


def shard_dbs(home: Path) -> list[tuple[str, Path]]:
    out = list(ux_alerts.iter_shard_dbs(home))
    # Plugin shards postdate `approval_triage.shard_dbs` (which `iter_shard_dbs`
    # re-exports): append `plugin:<slug>` for every plugin the topology knows —
    # registry member, repo dir, or an existing `var/db/plugins/<slug>.db` — so
    # `/api/v1/topology` sees the same fleet `KernelPool._discover_shards` does.
    seen = {s for s, _ in out}
    try:
        from holon.core.topology import TopologyPaths, load_registry, validate_slug
        tp = TopologyPaths(home)
        plugins: set[str] = set()
        try:
            plugins |= set(load_registry(home).members("plugins"))
        except Exception:
            pass
        if tp.plugins.is_dir():
            for d in tp.plugins.iterdir():
                if d.is_dir() and not d.name.startswith("."):
                    try:
                        plugins.add(validate_slug(d.name))
                    except ValueError:
                        pass
        pdbs = tp.db_dir / "plugins"
        if pdbs.is_dir():
            for f in pdbs.glob("*.db"):
                try:
                    plugins.add(validate_slug(f.stem))
                except ValueError:
                    pass
        for slug in sorted(plugins):
            scope = f"plugin:{slug}"
            if scope not in seen:
                out.append((scope, tp.plugin_db(slug)))
                seen.add(scope)
    except Exception:
        pass
    return out


def _rows(conn: sqlite3.Connection, sql: str, args=()) -> list[dict]:
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    except sqlite3.Error:
        return []
