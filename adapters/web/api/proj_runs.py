"""Run/session/event projections for `/api/v1/*` (Sprint 8 split).

`recent_runs` (kind=runs|sessions|events) across shard DBs — read-only,
newest-first, scope-filterable.
"""

from __future__ import annotations

from pathlib import Path

from holon.ux import alerts as ux_alerts
from adapters.web.api._shared import _connect_ro, _rows, shard_dbs


def recent_runs(home: Path, *, limit: int = 25, offset: int = 0,
                scope: str | None = None, kind: str | None = None) -> list[dict]:
    """Runs across shards (newest first) + `holon enter` sessions when
    `kind=sessions`; `kind=events` tails the hash-chained events log."""
    if kind == "sessions":
        return ux_alerts.load_sessions(home, limit=limit * 4)[-limit:]
    if kind == "events":
        return _events_tail(home, scope=scope, limit=limit, offset=offset)
    out: list[dict] = []
    targets = [(scope, dict(shard_dbs(home)).get(scope))] if scope else shard_dbs(home)
    for sc, db_path in targets:
        if db_path is None:
            continue
        conn = _connect_ro(db_path)
        if conn is None:
            continue
        try:
            rows = _rows(conn,
                "SELECT r.id, r.task_id, r.kind, r.status, r.started_at, r.ended_at,"
                " r.duration_s, r.tokens_in, r.tokens_out, r.cost, r.exit_code,"
                " r.failure_class, t.lane, t.title, t.project_ref, t.task_class"
                " FROM runs r LEFT JOIN tasks t ON t.id=r.task_id"
                " ORDER BY r.started_at DESC LIMIT ? OFFSET ?",
                (int(limit), int(offset)))
            for r in rows:
                r["scope"] = sc
            out.extend(rows)
        finally:
            conn.close()
    out.sort(key=lambda r: str(r.get("started_at") or ""), reverse=True)
    return out[:limit]


def _events_tail(home: Path, *, scope: str | None, limit: int, offset: int) -> list[dict]:
    db_map = dict(shard_dbs(home))
    targets = [(scope, db_map.get(scope))] if scope else shard_dbs(home)
    out: list[dict] = []
    for sc, db_path in targets:
        if db_path is None:
            continue
        conn = _connect_ro(db_path)
        if conn is None:
            continue
        try:
            rows = _rows(conn,
                "SELECT seq, ts, entity, entity_id, from_status, to_status,"
                " actor, note, prev_hash, hash FROM events"
                " ORDER BY seq DESC LIMIT ? OFFSET ?",
                (int(limit), int(offset)))
            for r in rows:
                r["scope"] = sc
            out.extend(rows)
        finally:
            conn.close()
    out.sort(key=lambda r: (str(r.get("ts") or ""), int(r.get("seq") or 0)),
             reverse=True)
    return out[:limit]
