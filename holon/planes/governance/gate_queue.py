"""Deduplicated Board Gate Queue backed by SQLite (`WAL + synchronous=FULL`).

Layer: L3 (`holon.planes.governance.gate_queue`).

Repeated blocks on the same `(repo, action_kind, target_id, process_id, reason_code)`
collapse into a single row with an incremented `hit_count` instead of flooding the
Board with duplicate zombie `needs_input` tasks.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from holon.core.db import BUSY_TIMEOUT_MS, apply_pragmas
from holon.core.ids import ulid
from holon.core.topology import TopologyPaths, layout_mode

GATE_STATUSES: tuple[str, ...] = ("pending", "approved", "deferred", "rejected", "superseded")
DECISION_STATUSES: tuple[str, ...] = ("approved", "deferred", "rejected", "superseded")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS board_gate_requests (
    id TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL UNIQUE,
    repo TEXT NOT NULL,
    action_kind TEXT NOT NULL,
    target_id TEXT NOT NULL,
    process_id TEXT NOT NULL DEFAULT '',
    reason_code TEXT NOT NULL,
    summary TEXT NOT NULL,
    evidence_json TEXT NOT NULL DEFAULT '{}',
    requested_by TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    hit_count INTEGER NOT NULL DEFAULT 1,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    decided_by TEXT,
    decided_at TEXT,
    decision_note TEXT
);
"""


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def default_gate_db_path(home: Path | str) -> Path:
    """Return the canonical gate-queue DB path (`holding.db` in multi-repo mode)."""
    root = Path(home)
    if layout_mode(root) == "multi_repo":
        return TopologyPaths(root).holding_db
    return root / "var" / "db" / "holding.db"


def _connect(db_path: Path, *, readonly: bool = False) -> sqlite3.Connection:
    if readonly:
        conn = sqlite3.connect(
            f"file:{db_path.resolve()}?mode=ro",
            uri=True,
            timeout=BUSY_TIMEOUT_MS / 1000,
            isolation_level=None,
        )
    else:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            db_path,
            timeout=BUSY_TIMEOUT_MS / 1000,
            isolation_level=None,
        )
    conn.row_factory = sqlite3.Row
    apply_pragmas(conn, readonly=readonly)
    if not readonly:
        conn.execute(_SCHEMA)
    return conn


def compute_fingerprint(
    repo: str,
    action_kind: str,
    target_id: str,
    process_id: str,
    reason_code: str,
) -> str:
    """Compute a stable SHA-256 fingerprint for gate-request deduplication."""
    payload = json.dumps(
        [
            str(repo).strip(),
            str(action_kind).strip(),
            str(target_id).strip(),
            str(process_id).strip(),
            str(reason_code).strip(),
        ],
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def enqueue_request(
    db_path: Path | str,
    *,
    repo: str,
    action_kind: str,
    target_id: str,
    reason_code: str,
    summary: str,
    process_id: str = "",
    evidence: dict[str, Any] | None = None,
    requested_by: str = "",
) -> dict[str, Any]:
    """Insert or deduplicate a Board gate request (incrementing `hit_count` on duplicate)."""
    path = Path(db_path)
    fp = compute_fingerprint(repo, action_kind, target_id, process_id, reason_code)
    ev_json = json.dumps(evidence or {}, sort_keys=True)
    stamp = _iso_now()

    conn = _connect(path, readonly=False)
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT * FROM board_gate_requests WHERE fingerprint = ?", (fp,),
        ).fetchone()
        if existing is None:
            req_id = f"BGR-{ulid()}"
            conn.execute(
                "INSERT INTO board_gate_requests("
                "id, fingerprint, repo, action_kind, target_id, process_id, reason_code, "
                "summary, evidence_json, requested_by, status, hit_count, first_seen_at, last_seen_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 1, ?, ?)",
                (req_id, fp, repo, action_kind, target_id, process_id, reason_code,
                 summary, ev_json, requested_by, stamp, stamp),
            )
            row = conn.execute("SELECT * FROM board_gate_requests WHERE id = ?", (req_id,)).fetchone()
        else:
            conn.execute(
                "UPDATE board_gate_requests SET hit_count = hit_count + 1, "
                "last_seen_at = ?, summary = ?, evidence_json = ? WHERE fingerprint = ?",
                (stamp, summary, ev_json, fp),
            )
            row = conn.execute(
                "SELECT * FROM board_gate_requests WHERE fingerprint = ?", (fp,),
            ).fetchone()
        conn.execute("COMMIT")
        return dict(row)
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def list_requests(
    db_path: Path | str,
    *,
    status: str = "pending",
    readonly: bool = True,
) -> list[dict[str, Any]]:
    """List Board gate requests without creating the DB when `readonly=True`."""
    path = Path(db_path)
    if readonly and not path.is_file():
        return []
    conn = _connect(path, readonly=readonly)
    try:
        if status == "all":
            rows = conn.execute(
                "SELECT * FROM board_gate_requests ORDER BY last_seen_at DESC, hit_count DESC",
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM board_gate_requests WHERE status = ? "
                "ORDER BY last_seen_at DESC, hit_count DESC",
                (status,),
            ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def decide_request(
    db_path: Path | str,
    req_id: str,
    decision: str,
    note: str,
    *,
    actor_altitude: str,
) -> dict[str, Any]:
    """Record a Chair/Board decision on a gate request (strictly denies lower altitudes)."""
    alt = str(actor_altitude or "").strip().lower()
    if alt not in ("chair", "board"):
        raise PermissionError(
            f"decide_request denied for altitude {actor_altitude!r}; only chair/board may decide",
        )
    dec = str(decision or "").strip().lower()
    if dec not in DECISION_STATUSES:
        raise ValueError(f"invalid decision {decision!r}; expected one of {DECISION_STATUSES}")
    path = Path(db_path)
    if not path.is_file():
        raise FileNotFoundError(f"gate queue database not found: {path}")

    stamp = _iso_now()
    conn = _connect(path, readonly=False)
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT * FROM board_gate_requests WHERE id = ?", (req_id,)).fetchone()
        if existing is None:
            conn.execute("ROLLBACK")
            raise KeyError(f"board gate request not found: {req_id}")
        conn.execute(
            "UPDATE board_gate_requests SET status = ?, decided_by = ?, decided_at = ?, decision_note = ? "
            "WHERE id = ?",
            (dec, alt, stamp, str(note or "").strip(), req_id),
        )
        row = conn.execute("SELECT * FROM board_gate_requests WHERE id = ?", (req_id,)).fetchone()
        conn.execute("COMMIT")
        return dict(row)
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()
