"""`GET /api/v1/events` — the real-time SSE push bus (Sprint 7 Task 7.4).

One poll thread per client tails the same read models the REST endpoints
serve: `AlertItem`s (deterministic ids), the newest run per shard, the
`sessions.jsonl` ledger and the events log seq. Named typed events let the
Svelte store invalidate exactly the views that changed instead of refetching
the estate every tick.

Auth is enforced UPSTREAM by the server gate — identically to `/api/v1/*`
(JWT cookie or verified Access identity; `?st=` carries the session token for
EventSource, which cannot set headers). `Last-Event-ID` resumes by alert id;
a stale cursor gets a `resync` event rather than a silent gap.
"""

from __future__ import annotations

import json
import socket
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from holon.ux import alerts as ux_alerts

from .projections import _connect_ro, shard_dbs

POLL_S = 3.0
HEARTBEAT_S = 15.0
MAX_CLIENTS = 16

def invalidate() -> None:
    """Drop the shared alert snapshot — called after a mutation so the next
    poll re-collects immediately instead of serving pre-act state."""
    with _alert_cache_lock:
        _alert_cache["at"] = 0.0
        _alert_cache["items"] = []


# One-shot typed events queued by mutations (e.g. `board.promote_objective`)
# and drained into every open SSE stream on its next poll — an explicit push
# channel on top of the poll-derived `pulse`/`alert` events.
_pending_events: list[tuple[str, dict]] = []
_pending_lock = threading.Lock()
_PENDING_MAX = 64


def emit_typed(event: str, data: dict) -> None:
    """Queue a named SSE event for all connected clients (best-effort, bounded)."""
    with _pending_lock:
        _pending_events.append((str(event), dict(data)))
        del _pending_events[:-_PENDING_MAX]


def _drain_pending() -> list[tuple[str, dict]]:
    with _pending_lock:
        out = list(_pending_events)
        _pending_events.clear()
    return out


# Shared alert snapshot: every SSE client polls the same estate, so one
# `collect_alerts` per ~2.5s serves all of them (the per-client full-shard
# scan at 3s × 16 clients would be the hot path the redesign exists to kill).
_alert_cache: dict[str, Any] = {"at": 0.0, "items": []}
_alert_cache_lock = threading.Lock()


def _alerts_now(home: Path, limit: int = 100):
    now_t = time.time()
    with _alert_cache_lock:
        if now_t - _alert_cache["at"] < 2.5:
            return _alert_cache["items"]
    items = ux_alerts.collect_alerts(home, limit=limit)
    with _alert_cache_lock:
        _alert_cache["at"] = now_t
        _alert_cache["items"] = items
    return items


def _fmt_sse(event: str, data: dict, eid: str | None = None) -> bytes:
    head = f"id: {eid}\n" if eid else ""
    return (f"{head}event: {event}\ndata: "
            f"{json.dumps(data, default=str, separators=(',', ':'))}\n\n").encode()


def _events_max_seq(home: Path) -> int:
    """Newest events.seq across shards (cheap MAX query per DB)."""
    best = 0
    for _scope, db_path in shard_dbs(home):
        conn = _connect_ro(db_path)
        if conn is None:
            continue
        try:
            row = conn.execute("SELECT MAX(seq) FROM events").fetchone()
            if row and row[0]:
                best = max(best, int(row[0]))
        except sqlite3.Error:
            pass
        finally:
            conn.close()
    return best


def _sessions_mtime(home: Path) -> float:
    try:
        return (Path(home) / "var" / "sessions" / "sessions.jsonl") \
            .stat().st_mtime
    except OSError:
        return 0.0


def _run_counters(home: Path) -> dict[str, int]:
    """Total finished runs per scope — the `run` event's change detector."""
    out: dict[str, int] = {}
    for scope, db_path in shard_dbs(home):
        conn = _connect_ro(db_path)
        if conn is None:
            continue
        try:
            row = conn.execute(
                "SELECT count(*) FROM runs WHERE status != 'running'").fetchone()
            out[scope] = int(row[0]) if row else 0
        except sqlite3.Error:
            out[scope] = 0
        finally:
            conn.close()
    return out


def _alert_event_name(item) -> str:
    cat = getattr(item, "category", "") or (item.get("category") if isinstance(item, dict) else "")
    return {
        "approval": "approval",
        "objective": "objective",
        "contract": "contract",
        "guardrail_breach": "guardrail_breach",
        "mode_drift": "evolution",
        "evolution": "evolution",
        "service_health": "pulse",
        "orphan_automation": "evolution",
    }.get(cat, "alert")


def _client_gone(sock) -> bool:
    """True when the peer closed: a readable socket whose peek is empty.

    SSE clients send nothing after connect, so readability means FIN/RST —
    the only write that would notice is the next heartbeat, up to
    `heartbeat_s` away. Peeking keeps any stray client bytes unread.
    """
    if sock is None:
        return False
    try:
        import select
        r, _, _ = select.select([sock], [], [], 0)
        if not r:
            return False
        return sock.recv(1, socket.MSG_PEEK | getattr(socket, "MSG_DONTWAIT", 0)) == b""
    except (OSError, ValueError):
        return True
    except Exception:
        return False


def stream(home: Path, wfile, *, last_event_id: str | None = None,
           poll_s: float = POLL_S, heartbeat_s: float = HEARTBEAT_S,
           max_s: float = 300.0, sock=None) -> None:
    """Write SSE frames to `wfile` until the client disconnects or `max_s`.

    Blocking loop owned by the request handler thread; exits cleanly on
    BrokenPipe/ConnectionReset so worker threads never leak. `Last-Event-ID`
    replays alerts after the cursor; a cursor that matches nothing gets a
    `resync` pulse (the client refetches REST state). `sock` (the accepted
    connection) lets a silent peer's close free its slot within `poll_s`
    instead of waiting for the next heartbeat write to fail.
    """
    deadline = time.time() + max_s
    next_ping = time.time() + heartbeat_s
    try:
        _stream_body(home, wfile, last_event_id=last_event_id,
                     poll_s=poll_s, heartbeat_s=heartbeat_s,
                     deadline=deadline, next_ping=next_ping, sock=sock)
    except (BrokenPipeError, ConnectionResetError, OSError):
        return


def _stream_body(home: Path, wfile, *, last_event_id, poll_s, heartbeat_s,
                 deadline: float, next_ping: float, sock=None) -> None:

    # Initial state snapshot — emitted as `hello` so the client knows the bus
    # is live and learns the current cursors.
    alerts = _alerts_now(home, limit=100)
    alert_ids = {a.id for a in alerts}
    last_alert_id = last_event_id
    if last_event_id:
        if last_event_id in alert_ids:
            missed = ux_alerts.alerts_since(home, since_id=last_event_id, limit=100)
            for a in missed:
                wfile.write(_fmt_sse(_alert_event_name(a), a.as_dict(), a.id))
            wfile.flush()
        else:
            wfile.write(_fmt_sse("resync", {"reason": "cursor_stale"}))
            wfile.flush()
    wfile.write(_fmt_sse("hello", {
        "alerts": len(alerts),
        "events_seq": _events_max_seq(home),
        "sessions_mtime": _sessions_mtime(home),
    }))
    wfile.write(b"retry: 3000\n\n")
    wfile.flush()

    seen_alert_ids = set(alert_ids)
    last_events_seq = _events_max_seq(home)
    last_runs = _run_counters(home)
    last_sessions_mtime = _sessions_mtime(home)

    while time.time() < deadline:
        time.sleep(poll_s)
        if _client_gone(sock):
            return
        try:
            # Alerts: emit new ids only (deterministic ids = natural dedup).
            current = _alerts_now(home, limit=100)
            for a in current:
                if a.id not in seen_alert_ids:
                    seen_alert_ids.add(a.id)
                    wfile.write(_fmt_sse(_alert_event_name(a), a.as_dict(), a.id))
            # Runs counter advance → `run` pulse per changed scope.
            runs_now = _run_counters(home)
            for scope, n in runs_now.items():
                if n != last_runs.get(scope):
                    wfile.write(_fmt_sse("run", {"scope": scope, "runs": n}))
            last_runs = runs_now
            # Sessions ledger append → `pulse` (session records carry breaches).
            smtime = _sessions_mtime(home)
            if smtime != last_sessions_mtime:
                last_sessions_mtime = smtime
                wfile.write(_fmt_sse("pulse", {"sessions_changed": True}))
            # Events seq advance → `pulse` with the new high-water mark.
            seq = _events_max_seq(home)
            if seq != last_events_seq:
                last_events_seq = seq
                wfile.write(_fmt_sse("pulse", {"events_seq": seq}))
            # Mutation-pushed typed events (promotions, revokes, ...).
            for ev_name, ev_data in _drain_pending():
                wfile.write(_fmt_sse(ev_name, ev_data))
            # Heartbeat comment keeps proxies from idling the stream out.
            if time.time() >= next_ping:
                wfile.write(b": heartbeat\n\n")
                next_ping = time.time() + heartbeat_s
            wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            return
