"""The tick's truthful liveness record: `.clock/tick_state.json`.

`.clock/last_tick` says when the last tick STARTED looking alive — the supervisor stamped it
before `tick_fn` ran, so a tick that died mid-sweep still left a fresh stamp and the half-dead
outage (`9cf1682`) read as healthy for as long as the ticks kept failing. This module records
the split the stamp could not: when the last tick STARTED, when one last COMPLETED OK, how long
it took, what it died on, and where the time went.

Three writers, all best-effort (telemetry must never be the reason a tick fails):

- `mark_started` — top of `Kernel.tick`, under the tick lock;
- `mark_completed` — the tick returned;
- `mark_failed` — the tick raised (the daemon's `tick_fault` path calls it for a non-kernel
  `tick_fn` too);
- `mark_phase` — each phase boundary inside the tick, so an out-of-tick reader can tell a
  slow tick (phase stamp advancing) from a dead one (frozen). Read by the external watcher;
  in-tick doctor never needed it.

`started` also records `pid` and `phase`/`phase_at`, so a reader can prove the holder is the
process it thinks it is and see how far the tick got before it froze.

Readers: `doctor.heartbeat_age_minutes` (the completed stamp is the liveness truth) and doctor's
`heartbeat.tick` check (a `started` that keeps advancing while `completed_ok` freezes, or an
error that persists, is the outage shape the single stamp could not see).
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

_STATE = "tick_state.json"


def _path(home) -> Path:
    # Same Home-vs-Path trap as runtime_log._home_root: a bare Path's `.root` is the
    # filesystem root, not the instance — the supervisor passes `k.home.root` itself.
    if isinstance(home, (str, Path)):
        root = Path(home)
    else:
        root = Path(home.root)
    return root / ".clock" / _STATE


def _read(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path: Path, state: dict[str, Any], home) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, separators=(",", ":")))
        os.replace(tmp, path)
    except OSError:
        try:
            from holon.core import runtime_hooks
            _note = runtime_hooks.get("runtime_log.note_error")
            if _note is not None:
                _note(home, "tick_state")
        except Exception:
            pass


def read(home) -> dict[str, Any]:
    """The last recorded tick state, or {} when none exists / it is unreadable."""
    return _read(_path(home))


def mark_started(home, *, monotonic: float | None = None) -> None:
    """A tick is beginning. Keeps the previous completion record — the whole point is that
    `completed_ok_at` does NOT move here. Records the holder's pid and clears the phase
    stamp, so an out-of-tick reader can prove liveness of the holder, not just the file."""
    path = _path(home)
    state = _read(path)
    state["started_at"] = time.time()
    state["started_mono"] = monotonic if monotonic is not None else time.monotonic()
    state["pid"] = os.getpid()
    state["phase"] = "started"
    state["phase_at"] = state["started_at"]
    _write(path, state, home)


def mark_phase(home, phase: str) -> None:
    """A tick crossed a phase boundary. Best-effort like every stamp here: a read of the
    state file that races the writer must never fail the tick. The external watcher reads
    `phase_at` advancing to separate a slow tick from a dead one."""
    try:
        path = _path(home)
        state = _read(path)
        state["phase"] = phase
        state["phase_at"] = time.time()
        _write(path, state, home)
    except Exception:
        pass


def mark_completed(home, phases: dict[str, float] | None = None,
                   duration_ms: float | None = None,
                   loops: dict[str, float] | None = None,
                   doctor: dict[str, float] | None = None) -> None:
    """A tick finished its sweep. `phases` maps phase name -> milliseconds; `loops`
    is the per-`triggers()`-loop breakdown (all ~25 of them — `loops_ms` alone could
    not say WHICH loop owned a 500-900 s tick); `doctor` is `doctor.run`'s
    per-section breakdown when the doctor loop ran this tick."""
    path = _path(home)
    state = _read(path)
    now = time.time()
    state["completed_ok_at"] = now
    state["completed_mono"] = time.monotonic()
    state["phase"] = "completed"
    state["phase_at"] = now
    state.setdefault("pid", os.getpid())
    if duration_ms is not None:
        state["duration_ms"] = round(duration_ms, 1)
    state["error"] = None
    if phases:
        state["phases"] = {k: round(float(v), 1) for k, v in phases.items()}
    if loops:
        state["loops"] = {k: round(float(v), 1) for k, v in loops.items()}
    if doctor:
        state["doctor_checks"] = {k: round(float(v), 1) for k, v in doctor.items()}
    _write(path, state, home)


def mark_failed(home, error: BaseException | str) -> None:
    """A tick raised. `completed_ok_at` stays where it was — that is the signal."""
    path = _path(home)
    state = _read(path)
    state["started_at"] = state.get("started_at") or time.time()
    state["error"] = f"{type(error).__name__}: {error}" if not isinstance(error, str) else error[:500]
    state["failed_at"] = time.time()
    _write(path, state, home)
