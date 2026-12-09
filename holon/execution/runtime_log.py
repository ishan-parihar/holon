"""Structured runtime logging and the live saturation snapshot (observability phase 1).

Two artifacts, both under `$HOLON_HOME/execution/runtime/`:

- `logs/runtime.jsonl` — one JSON object per line, bounded rotation (`runtime.N.jsonl`
  siblings, oldest dropped past `keep`). Producers are best-effort: a log that cannot
  be written must never be the reason the work it describes fails, so `emit` swallows
  its own errors after one attempt.
- `state.json` — the daemon's latest saturation snapshot, rewritten each supervision
  pass: pool depth, KernelWriter queue/latency, tick phases, DB/WAL sizes, write-lock
  contention. `holon supervisor status` and Phase-2 surfaces read THIS file; it is a
  cache of live counters, never the record of truth (the truth is `work.db` and the
  events chain).

Everything here is telemetry: no schema, no locks other than the filesystem's, and
never inside a run directory — the script lane's write-footprint scan must not see
kernel bookkeeping as a body's write.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

_STATE = "state.json"
_LOG = "runtime.jsonl"


def _home_root(home) -> Path:
    # `home` arrives as a Home (kernel paths) or a bare Path/str (the supervisor keeps
    # `k.home.root`). `Path.root` is the FILESYSTEM root — reading it as the instance
    # root silently pointed every runtime artifact at `/` (measured live 2026-12-09:
    # state.json never appeared until the distinction was made).
    if isinstance(home, (str, Path)):
        return Path(home)
    return Path(home.root)


def runtime_dir(home) -> Path:
    root = _home_root(home)
    try:
        from holon.core.paths import Home
        return Home(root).runtime_dir
    except Exception:
        return root / "execution" / "runtime"


def log_dir(home) -> Path:
    return runtime_dir(home) / "logs"


def state_path(home) -> Path:
    return runtime_dir(home) / _STATE


def _max_bytes(home) -> int:
    """Rotation threshold. `[runtime_log] max_mb` when configured, else 32 MiB — large
    enough that a chatty day fits, small enough that `runtime/` stays collectable."""
    try:
        from holon.core.paths import Home
        cfg = Home(_home_root(home)).config.get("runtime_log") or {}
        mb = float(cfg.get("max_mb", 32) or 32)
        if mb > 0:
            return int(mb * 1024 * 1024)
    except Exception:
        pass
    return 32 * 1024 * 1024


def _keep(home) -> int:
    try:
        from holon.core.paths import Home
        cfg = Home(_home_root(home)).config.get("runtime_log") or {}
        return max(1, int(cfg.get("keep", 8) or 8))
    except Exception:
        return 8


def _rotate_if_needed(path: Path, home) -> None:
    try:
        if not path.exists() or path.stat().st_size < _max_bytes(home):
            return
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        rotated = path.with_name(f"{path.stem}.{stamp}{path.suffix}")
        os.replace(path, rotated)
        siblings = sorted(log_dir(home).glob(f"{path.stem}.*{path.suffix}"))
        for old in siblings[: max(0, len(siblings) - _keep(home) + 1)]:
            try:
                old.unlink()
            except OSError:
                pass
    except OSError:
        pass


def emit(home, kind: str, **fields: Any) -> None:
    """Append one JSON line to the runtime log. Never raises, never blocks meaningfully."""
    try:
        d = log_dir(home)
        d.mkdir(parents=True, exist_ok=True)
        path = d / _LOG
        _rotate_if_needed(path, home)
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S.", time.gmtime())
               + f"{int((time.time() % 1) * 1000):03d}Z",
               "kind": kind}
        rec.update({k: v for k, v in fields.items() if v is not None})
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def write_state(home, snapshot: dict[str, Any]) -> None:
    """Atomically replace the live snapshot. `snapshot` is whatever the caller measured;
    this adds nothing but the timestamp and the write itself."""
    try:
        d = runtime_dir(home)
        d.mkdir(parents=True, exist_ok=True)
        path = state_path(home)
        payload = dict(snapshot)
        payload["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S.", time.gmtime()) \
            + f"{int((time.time() % 1) * 1000):03d}Z"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, default=str))
        os.replace(tmp, path)
    except Exception:
        pass


def read_state(home) -> dict[str, Any]:
    """The last snapshot the daemon wrote, or {} — a status read must never fail on it."""
    try:
        data = json.loads(state_path(home).read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def db_sizes(home) -> dict[str, int | None]:
    """work.db and its WAL, in bytes — the two numbers a saturated disk shows first."""
    out: dict[str, int | None] = {}
    try:
        from holon.core.paths import Home
        db = Home(_home_root(home)).work_db
    except Exception:
        db = runtime_dir(home) / "work.db"
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(db) + suffix)
        try:
            out[p.name] = p.stat().st_size
        except OSError:
            out[p.name] = None
    return out


def saturation(home, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """The cross-process half of the snapshot: DB sizes, write-lock contention, tick state.

    Pool/writer/IPC counters live in the daemon's memory and arrive via `extra` (the
    supervisor's own `state_fn`); everything measurable from a second process — file
    sizes, the last flushed contention counters, `.clock/tick_state.json` — is gathered
    here so `supervisor status` in a fresh process still answers honestly.

    The daemon's last written `state.json` is the base — it carries the in-memory
    counters (pool, writer) a second process cannot recompute — and every on-disk
    measurement below overwrites its stale copy, so the merged answer is as fresh as
    the files allow.
    """
    stored = read_state(home)
    snap: dict[str, Any] = dict(stored) if stored else {}
    snap["db_bytes"] = db_sizes(home)
    try:
        from holon.core import db as _db
        from holon.core.paths import Home
        conn = _db.connect(Home(_home_root(home)).work_db, readonly=True)
        try:
            snap["db_contention"] = _db.read_contention(conn)
        finally:
            conn.close()
    except Exception:
        pass
    try:
        from holon.execution import tick_state
        snap["tick"] = tick_state.read(home)
    except Exception:
        pass
    if extra:
        snap.update(extra)
    return snap
