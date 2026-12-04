"""Deterministic, timing-excluded offline-verifiable run receipts.

`build_run_receipt` walks the hash chain first (`db.walk_chain`), projects events with
all timing fields (`ts`, `created_at`, etc.) excluded so equivalent runs produce a
canonical `projection_digest`, and seals the payload with `receipt_digest`.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from holon.core.db import walk_chain

_TIMING_FIELDS = frozenset({
    "ts",
    "created_at",
    "updated_at",
    "started_at",
    "finished_at",
    "claimed_at",
    "heartbeat_at",
    "superseded_at",
    "duration_s",
})


def _canonical_json(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _strip_timing(row: dict) -> dict:
    return {k: v for k, v in row.items() if k not in _TIMING_FIELDS}


def _project_events(
    conn: sqlite3.Connection,
    *,
    work_id: str | None = None,
    run_id: str | None = None,
) -> list[dict]:
    conn.row_factory = sqlite3.Row
    clauses: list[str] = []
    params: list[object] = []
    entity_ids = [eid for eid in (work_id, run_id) if eid]
    if entity_ids:
        placeholders = ",".join("?" for _ in entity_ids)
        clauses.append(f"entity_id IN ({placeholders})")
        params.extend(entity_ids)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT seq, entity, entity_id, from_status, to_status, actor, note, prev_hash, hash "
        f"FROM events {where} ORDER BY seq ASC",
        params,
    ).fetchall()
    return [_strip_timing(dict(r)) for r in rows]


def _tree_code_digest() -> str:
    pkg_root = Path(__file__).resolve().parents[1]
    h = hashlib.sha256()
    for p in sorted(pkg_root.rglob("*.py")):
        rel = p.relative_to(pkg_root).as_posix()
        h.update(rel.encode())
        h.update(b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def build_run_receipt(
    conn: sqlite3.Connection,
    home=None,
    *,
    work_id: str | None = None,
    run_id: str | None = None,
) -> dict:
    """Build a deterministic receipt after verifying the database audit chain."""
    chain = walk_chain(conn, stop_at_first=False)
    events = _project_events(conn, work_id=work_id, run_id=run_id)
    projection_digest = hashlib.sha256(_canonical_json(events).encode()).hexdigest()

    body = {
        "schema_version": 1,
        "home": str(getattr(home, "root", home or "")),
        "work_id": work_id,
        "run_id": run_id,
        "chain_checked": chain["checked"],
        "chain_breaks": chain["break_count"],
        "chain_last_ok_seq": chain["last_ok_seq"],
        "code_digest": _tree_code_digest(),
        "events": events,
        "projection_digest": projection_digest,
    }
    receipt_digest = hashlib.sha256(_canonical_json(body).encode()).hexdigest()
    return {**body, "receipt_digest": receipt_digest}


def verify_run_receipt(receipt: dict, conn: sqlite3.Connection | None = None) -> dict:
    """Verify a receipt offline (hash/projection/chain_breaks) and optionally against a DB."""
    errors: list[str] = []
    if not isinstance(receipt, dict):
        return {"ok": False, "errors": ["receipt is not a mapping"]}

    events = receipt.get("events")
    if not isinstance(events, list):
        errors.append("missing events list")
        events = []
    else:
        for ev in events:
            if not isinstance(ev, dict) or (_TIMING_FIELDS & set(ev)):
                errors.append("timing field present inside canonical events")
                break
        recomputed_proj = hashlib.sha256(_canonical_json(events).encode()).hexdigest()
        if recomputed_proj != receipt.get("projection_digest"):
            errors.append("projection_digest mismatch")

    if int(receipt.get("chain_breaks", -1)) != 0:
        errors.append(f"receipt records non-zero chain_breaks={receipt.get('chain_breaks')!r}")

    body = {k: v for k, v in receipt.items() if k != "receipt_digest"}
    expected_digest = hashlib.sha256(_canonical_json(body).encode()).hexdigest()
    if expected_digest != receipt.get("receipt_digest"):
        errors.append("receipt_digest mismatch")

    if conn is not None:
        chain = walk_chain(conn, stop_at_first=False)
        if chain["break_count"] != 0:
            errors.append(f"live DB has {chain['break_count']} chain break(s)")
        live_events = _project_events(
            conn,
            work_id=receipt.get("work_id"),
            run_id=receipt.get("run_id"),
        )
        live_proj = hashlib.sha256(_canonical_json(live_events).encode()).hexdigest()
        if live_proj != receipt.get("projection_digest"):
            errors.append("live DB events differ from receipt projection_digest")

    return {"ok": not errors, "errors": errors}
