"""Fingerprinted `immune_incidents` ledger with exponential cooldown & altitude escalation.

Layer: L3 (`holon.planes.immune.incidents`).

Replaces raw incident task spam with durable SHA-256 cause-hash deduplication backed by
SQLite (`WAL + synchronous=FULL + busy_timeout=30000`). Evidence samples are stored in a
bounded ring buffer (max 5 sanitized entries per incident) so rows never grow unbounded.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from holon.core.db import BUSY_TIMEOUT_MS, apply_pragmas, iso
from holon.core.ids import ulid
from holon.core.secrets import redact_secrets
from holon.core.topology import TopologyPaths, layout_mode

INCIDENT_STATUSES: tuple[str, ...] = (
    "open",
    "investigating",
    "healed",
    "suppressed",
    "resolved",
)
ACTIVE_STATUSES: frozenset[str] = frozenset({"open", "investigating"})
CLOSED_STATUSES: frozenset[str] = frozenset({"healed", "suppressed", "resolved"})
ALTITUDE_ORDER: tuple[str, ...] = ("emp", "hod", "ceo")
MAX_EVIDENCE_SAMPLES = 5
MAX_SAMPLE_CHARS = 500
MAX_COOLDOWN_H = 168.0  # 7 days

# Volatile-token scrubbers for stable error signatures.
_ISO_TS_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b")
_PREF_ULID_RE = re.compile(r"\b(?:tsk|pln|run|itm|eps|msg|emp|dept|sch|out|rec|dsp|auto|ver|drg|mut|inc|evo|cry|km)_[0-9A-HJKMNP-TV-Z]{16,32}\b", re.IGNORECASE)
_ULID_RE = re.compile(r"\b[0-7][0-9A-HJKMNP-TV-Z]{25}\b")
_UUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE)
_TMP_PATH_RE = re.compile(r"(?:/var/tmp|/tmp)/[^\s'\"):\]]+")
_PID_RE = re.compile(r"\b(?:pid|tid|ppid)\s*[:=]\s*\d+\b", re.IGNORECASE)
_LINE_COL_RE = re.compile(r"\bline\s+\d+(?:,?\s*col(?:umn)?\s+\d+)?\b", re.IGNORECASE)
_FILE_LINE_RE = re.compile(r"(\.[a-z]{1,6}):\d+(?::\d+)?\b", re.IGNORECASE)
_HEX_ADDR_RE = re.compile(r"\b0x[0-9a-f]{4,}\b", re.IGNORECASE)
_LONG_HEX_RE = re.compile(r"\b[0-9a-f]{12,}\b", re.IGNORECASE)
_UNIX_TS_RE = re.compile(r"\b1\d{9}(?:\.\d+)?\b")
_WS_RE = re.compile(r"\s+")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS immune_incidents (
    id TEXT PRIMARY KEY,
    cause_hash TEXT NOT NULL UNIQUE,
    repo TEXT NOT NULL DEFAULT '',
    process_id TEXT NOT NULL DEFAULT '',
    failure_class TEXT NOT NULL,
    normalized_sig TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    hit_count INTEGER NOT NULL DEFAULT 1,
    suppressed_hits INTEGER NOT NULL DEFAULT 0,
    reopen_count INTEGER NOT NULL DEFAULT 0,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    quiet_until TEXT,
    evidence_samples_json TEXT NOT NULL DEFAULT '[]',
    owner_altitude TEXT NOT NULL DEFAULT 'emp',
    source TEXT NOT NULL DEFAULT '',
    resolved_at TEXT,
    resolved_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_immune_incidents_status ON immune_incidents(status);
CREATE INDEX IF NOT EXISTS idx_immune_incidents_cluster ON immune_incidents(failure_class, normalized_sig);
"""

# Columns added after the table shipped: `CREATE TABLE IF NOT EXISTS` cannot
# widen a live `telemetry.db`, so `_connect` ALTERs them in idempotently (the
# `schema_migrations.checksum` pattern in core/db.py). `source` names the sweep
# that owns the row (`doctor`, `watch_probe`, `kpi_runner`, `kernel`); the
# resolved_* pair is the audit trail `reconcile_resolved_incidents` leaves.
_EXTRA_COLUMNS = (
    ("source", "TEXT NOT NULL DEFAULT ''"),
    ("resolved_at", "TEXT"),
    ("resolved_reason", "TEXT"),
)

# One-time backfill for rows written before `source` existed: the title prefix
# is the sweep's own signature, and `kpi_*` failure classes name theirs.
# Idempotent — it only touches rows whose source is still ''.
_SOURCE_BACKFILL = """
UPDATE immune_incidents SET source = CASE
    WHEN failure_class LIKE 'kpi_%' THEN 'kpi_runner'
    WHEN title LIKE 'Incident: doctor reports %' THEN 'doctor'
    WHEN title LIKE 'watch probe %' THEN 'watch_probe'
    ELSE 'kernel' END
WHERE source = ''
"""

# Phase 21: kernel incidents that belong to a named sweep are retagged so that
# sweep's reconcile can own them. Rows written before the tag existed carry
# `source='kernel'` (the backfill's ELSE arm); the title prefix is the sweep's
# own signature — the same rule `_SOURCE_BACKFILL` already applies. Idempotent:
# only 'kernel' rows are touched, so rows already carrying a sweep's name are
# stable, and a retagged row reconciles under its own source from then on.
_SOURCE_RETAG = """
UPDATE immune_incidents SET source = CASE
    WHEN title LIKE 'Incident: the rubric fails %'
      OR title LIKE 'Incident: the rubric could not run%' THEN 'rubric'
    WHEN title LIKE 'Incident: the % housekeeping step failed' THEN 'housekeeping'
    ELSE source END
WHERE source = 'kernel'
"""


def default_immune_db_path(home: Path | str) -> Path:
    """Return canonical immune ledger DB path (`telemetry.db` in multi-repo mode)."""
    root = Path(home)
    if layout_mode(root) == "multi_repo":
        return TopologyPaths(root).telemetry_db
    return root / "var" / "db" / "telemetry.db"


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
        conn.execute("BEGIN IMMEDIATE")
        try:
            for stmt in _SCHEMA.strip().split(";"):
                s = stmt.strip()
                if s:
                    conn.execute(s)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(immune_incidents)")}
            for name, decl in _EXTRA_COLUMNS:
                if name not in cols:
                    conn.execute(f"ALTER TABLE immune_incidents ADD COLUMN {name} {decl}")
            conn.execute(_SOURCE_BACKFILL)
            conn.execute(_SOURCE_RETAG)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            conn.close()
            raise
    return conn


def _parse_ts(ts: str | None) -> datetime | None:
    if not ts:
        return None
    s = str(ts).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _now_dt(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    return now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc)


def sanitize_sample(text: str, *, max_chars: int = MAX_SAMPLE_CHARS) -> str:
    """Strip control chars, redact secret-like tokens, and bound sample length."""
    cleaned = _CTRL_RE.sub(" ", str(text or "")).strip()
    cleaned = redact_secrets(cleaned)
    cleaned = _WS_RE.sub(" ", cleaned)
    if len(cleaned) > max_chars:
        return cleaned[: max_chars - 3] + "..."
    return cleaned


def normalize_error_signature(text: str) -> str:
    """Normalize an error string by stripping volatile ULIDs, UUIDs, PIDs, timestamps, lines & tmp paths."""
    s = str(text or "").strip()
    s = _ISO_TS_RE.sub("<ts>", s)
    s = _PREF_ULID_RE.sub("<id>", s)
    s = _UUID_RE.sub("<uuid>", s)
    s = _ULID_RE.sub("<ulid>", s)
    s = _TMP_PATH_RE.sub("<tmp>", s)
    s = _PID_RE.sub("pid=<pid>", s)
    s = _LINE_COL_RE.sub("line <n>", s)
    s = _FILE_LINE_RE.sub(r"\1:<n>", s)
    s = _HEX_ADDR_RE.sub("<hex>", s)
    s = _LONG_HEX_RE.sub("<hex>", s)
    s = _UNIX_TS_RE.sub("<epoch>", s)
    s = _WS_RE.sub(" ", s).strip().lower()
    return s


def compute_cause_hash(
    repo: str,
    process_id: str,
    failure_class: str,
    normalized_sig: str,
) -> str:
    """Deterministic SHA-256 cause hash for one failure signature inside a repo/process."""
    payload = json.dumps(
        [
            str(repo).strip().lower(),
            str(process_id).strip(),
            str(failure_class).strip().lower(),
            str(normalized_sig).strip(),
        ],
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _escalated_altitude(current: str, reopen_count: int) -> str:
    """Escalate `emp -> hod -> ceo` on repeated reopens without ever downgrading."""
    target = "emp"
    if reopen_count >= 4:
        target = "ceo"
    elif reopen_count >= 2:
        target = "hod"
    cur_idx = ALTITUDE_ORDER.index(current) if current in ALTITUDE_ORDER else 0
    tgt_idx = ALTITUDE_ORDER.index(target)
    return ALTITUDE_ORDER[max(cur_idx, tgt_idx)]


def _append_sample(raw_json: str, sample: str) -> str:
    try:
        items = json.loads(raw_json or "[]")
        if not isinstance(items, list):
            items = []
    except json.JSONDecodeError:
        items = []
    if sample:
        items.append(sanitize_sample(sample))
    if len(items) > MAX_EVIDENCE_SAMPLES:
        items = items[-MAX_EVIDENCE_SAMPLES:]
    return json.dumps(items, ensure_ascii=True)


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    try:
        d["evidence_samples"] = json.loads(d.get("evidence_samples_json") or "[]")
    except json.JSONDecodeError:
        d["evidence_samples"] = []
    return d


def cause_hash_for(repo: str, process_id: str, failure_class: str,
                   error_text: str) -> str:
    """The `cause_hash` `record_failure` will compute for these arguments —
    the pure half of the write, so a sweep can report the hashes it SAW
    without recording anything (the reconcile contract)."""
    return compute_cause_hash(repo, process_id, failure_class,
                              normalize_error_signature(error_text))


def record_failure(
    db_path: Path | str,
    *,
    repo: str = "",
    process_id: str = "",
    failure_class: str,
    error_text: str,
    title: str | None = None,
    evidence: str | None = None,
    owner_altitude: str = "emp",
    source: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Record a failure event with deduplication, cooldown suppression, and reopen escalation."""
    if owner_altitude not in ALTITUDE_ORDER:
        raise ValueError(f"invalid owner_altitude {owner_altitude!r}; expected one of {ALTITUDE_ORDER}")
    fc = str(failure_class or "").strip() or "unknown"
    norm = normalize_error_signature(error_text)
    chash = compute_cause_hash(repo, process_id, fc, norm)
    sample = evidence if evidence is not None else error_text
    now_dt = _now_dt(now)
    now_iso = iso(now_dt)
    clean_title = sanitize_sample(title or f"{fc}: {norm[:120]}", max_chars=200)

    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM immune_incidents WHERE cause_hash = ?",
            (chash,),
        ).fetchone()

        if row is None:
            inc_id = f"inc_{ulid()}"
            samples_json = _append_sample("[]", sample)
            conn.execute(
                """
                INSERT INTO immune_incidents (
                    id, cause_hash, repo, process_id, failure_class, normalized_sig,
                    title, status, hit_count, suppressed_hits, reopen_count,
                    first_seen_at, last_seen_at, quiet_until, evidence_samples_json,
                    owner_altitude, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'open', 1, 0, 0, ?, ?, NULL, ?, ?, ?)
                """,
                (inc_id, chash, repo, process_id, fc, norm, clean_title,
                 now_iso, now_iso, samples_json, owner_altitude, source),
            )
            conn.execute("COMMIT")
            out = _row_to_dict(conn.execute(
                "SELECT * FROM immune_incidents WHERE id = ?", (inc_id,)
            ).fetchone())
            out["action"] = "opened"
            return out

        status = row["status"]
        samples_json = _append_sample(row["evidence_samples_json"], sample)
        if status in ACTIVE_STATUSES:
            conn.execute(
                """
                UPDATE immune_incidents
                   SET hit_count = hit_count + 1,
                       last_seen_at = ?,
                       evidence_samples_json = ?
                 WHERE id = ?
                """,
                (now_iso, samples_json, row["id"]),
            )
            conn.execute("COMMIT")
            out = _row_to_dict(conn.execute(
                "SELECT * FROM immune_incidents WHERE id = ?", (row["id"],)
            ).fetchone())
            out["action"] = "deduplicated"
            return out

        quiet_dt = _parse_ts(row["quiet_until"])
        if quiet_dt is not None and now_dt < quiet_dt:
            conn.execute(
                """
                UPDATE immune_incidents
                   SET suppressed_hits = suppressed_hits + 1,
                       last_seen_at = ?,
                       evidence_samples_json = ?
                 WHERE id = ?
                """,
                (now_iso, samples_json, row["id"]),
            )
            conn.execute("COMMIT")
            out = _row_to_dict(conn.execute(
                "SELECT * FROM immune_incidents WHERE id = ?", (row["id"],)
            ).fetchone())
            out["action"] = "suppressed"
            return out

        new_reopens = int(row["reopen_count"]) + 1
        new_alt = _escalated_altitude(row["owner_altitude"], new_reopens)
        conn.execute(
            """
            UPDATE immune_incidents
               SET status = 'open',
                   hit_count = hit_count + 1,
                   reopen_count = ?,
                   owner_altitude = ?,
                   quiet_until = NULL,
                   last_seen_at = ?,
                   evidence_samples_json = ?
             WHERE id = ?
            """,
            (new_reopens, new_alt, now_iso, samples_json, row["id"]),
        )
        conn.execute("COMMIT")
        out = _row_to_dict(conn.execute(
            "SELECT * FROM immune_incidents WHERE id = ?", (row["id"],)
        ).fetchone())
        out["action"] = "reopened"
        return out
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def close_incident(
    db_path: Path | str,
    inc_id: str,
    *,
    status: str = "resolved",
    base_cooldown_h: float = 6.0,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Close/suppress an incident with exponential backoff `quiet_until` (capped at 168h)."""
    if status not in CLOSED_STATUSES:
        raise ValueError(f"invalid close status {status!r}; expected one of {sorted(CLOSED_STATUSES)}")
    if base_cooldown_h < 0:
        raise ValueError("base_cooldown_h must be >= 0")
    now_dt = _now_dt(now)
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM immune_incidents WHERE id = ?", (inc_id,)).fetchone()
        if row is None:
            conn.execute("ROLLBACK")
            raise KeyError(f"immune incident not found: {inc_id!r}")
        reopens = int(row["reopen_count"])
        cooldown_h = min(float(base_cooldown_h) * (2 ** min(reopens, 5)), MAX_COOLDOWN_H)
        quiet_until = iso(now_dt + timedelta(hours=cooldown_h))
        conn.execute(
            """
            UPDATE immune_incidents
               SET status = ?,
                   quiet_until = ?,
                   last_seen_at = ?
             WHERE id = ?
            """,
            (status, quiet_until, iso(now_dt), inc_id),
        )
        conn.execute("COMMIT")
        out = _row_to_dict(conn.execute(
            "SELECT * FROM immune_incidents WHERE id = ?", (inc_id,)
        ).fetchone())
        out["cooldown_h"] = cooldown_h
        return out
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def list_incidents(
    db_path: Path | str,
    *,
    status: str = "open",
    repo: str | None = None,
    readonly: bool = True,
) -> list[dict[str, Any]]:
    """List incidents filtered by status (`open`, `all`, or exact status) and optional repo."""
    path = Path(db_path)
    if readonly and not path.is_file():
        return []
    conn = _connect(path, readonly=readonly)
    try:
        clauses: list[str] = []
        params: list[Any] = []
        if status == "open":
            clauses.append("status IN ('open', 'investigating')")
        elif status != "all":
            clauses.append("status = ?")
            params.append(status)
        if repo:
            clauses.append("repo = ?")
            params.append(repo)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM immune_incidents {where} ORDER BY hit_count DESC, last_seen_at DESC",
            params,
        ).fetchall()
        return [_row_to_dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def detect_cross_venture_clusters(
    db_path: Path | str,
    *,
    min_ventures: int = 2,
    include_closed: bool = False,
    readonly: bool = True,
) -> list[dict[str, Any]]:
    """Detect systemic failure patterns shared across multiple distinct repos/ventures."""
    path = Path(db_path)
    if readonly and not path.is_file():
        return []
    conn = _connect(path, readonly=readonly)
    try:
        where = "WHERE repo != ''"
        if not include_closed:
            where += " AND status IN ('open', 'investigating')"
        rows = conn.execute(
            f"SELECT id, repo, failure_class, normalized_sig, title, hit_count, status "
            f"FROM immune_incidents {where}"
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()

    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows:
        key = (r["failure_class"], r["normalized_sig"])
        g = groups.setdefault(
            key,
            {
                "failure_class": r["failure_class"],
                "normalized_sig": r["normalized_sig"],
                "ventures": set(),
                "incident_ids": [],
                "total_hits": 0,
                "sample_title": r["title"],
            },
        )
        g["ventures"].add(r["repo"])
        g["incident_ids"].append(r["id"])
        g["total_hits"] += int(r["hit_count"])

    clusters: list[dict[str, Any]] = []
    for g in groups.values():
        if len(g["ventures"]) >= min_ventures:
            clusters.append({
                "failure_class": g["failure_class"],
                "normalized_sig": g["normalized_sig"],
                "ventures": sorted(g["ventures"]),
                "venture_count": len(g["ventures"]),
                "incident_ids": sorted(g["incident_ids"]),
                "total_hits": g["total_hits"],
                "sample_title": g["sample_title"],
            })
    clusters.sort(key=lambda c: (-c["venture_count"], -c["total_hits"], c["failure_class"]))
    return clusters


# ── sweep reconciliation: a clean sweep closes what it no longer sees ────
def _db_target(home_or_conn) -> tuple["Path | sqlite3.Connection", bool]:
    """Accept a home root, a `.db` path, or an open connection. Returns
    `(target, owned)` — owned means this call must close what `_connect` opens."""
    if isinstance(home_or_conn, sqlite3.Connection):
        return home_or_conn, False
    p = Path(home_or_conn)
    if p.suffix == ".db":
        return p, True
    return default_immune_db_path(p), True


def reconcile_resolved_incidents(
    home_or_conn,
    *,
    source: str,
    repo: str,
    seen_cause_hashes,
    sweep_complete: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Close the `(source, repo)` incidents a COMPLETE sweep no longer reports.

    `seen_cause_hashes` is the set of `cause_hash_for(...)` values the sweep
    emitted this run (the faults it still sees). Every ACTIVE row for
    `(source, repo)` whose hash is NOT in that set is resolved with
    `resolved_reason='check_passed'` — the deterministic half of incident
    hygiene: a check that reads clean closes its own ghost rows, and the
    fingerprint/audit history (`hit_count`, `reopen_count`, evidence ring)
    stays intact for cross-venture clustering.

    FAIL-SAFE: `sweep_complete=False` — a skipped, errored or partial sweep —
    resolves ZERO rows and writes nothing. A sweep that could not run every
    check has not earned the right to say "not seen".
    """
    if not sweep_complete:
        return {"resolved": [], "count": 0, "sweep_complete": False}
    seen = {str(h) for h in (seen_cause_hashes or set())}
    target, owned = _db_target(home_or_conn)
    now_iso = iso(_now_dt(now))
    conn = _connect(Path(target)) if owned else target
    began = False
    try:
        try:
            conn.execute("BEGIN IMMEDIATE")
            began = True
        except sqlite3.OperationalError:
            pass   # a caller-owned connection may already be in a transaction
        rows = conn.execute(
            "SELECT id, cause_hash FROM immune_incidents "
            "WHERE status IN ('open', 'investigating') AND source = ? AND repo = ?",
            (str(source), str(repo)),
        ).fetchall()
        victims = [r for r in rows if str(r[1]) not in seen]
        for r in victims:
            conn.execute(
                "UPDATE immune_incidents SET status = 'resolved', resolved_at = ?, "
                "resolved_reason = 'check_passed', last_seen_at = ? WHERE id = ?",
                (now_iso, now_iso, r[0]),
            )
        if began:
            conn.execute("COMMIT")
        return {"resolved": [r[0] for r in victims], "count": len(victims),
                "sweep_complete": True}
    except Exception:
        if began:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
        raise
    finally:
        if owned:
            conn.close()


def resolve_stale(home_or_conn, *, source: str | None = None,
                  repo: str | None = None,
                  seen_cause_hashes=None,
                  limit: int = 1000) -> list[dict[str, Any]]:
    """READ-ONLY dry run: the active incidents `reconcile_resolved_incidents`
    would close for `(source, repo)` — pass the same `seen_cause_hashes` a real
    sweep produced to preview its exact resolution set. Phase 19D verifies the
    count here before any live reconciliation; this function never writes."""
    target, owned = _db_target(home_or_conn)
    path = Path(target)
    if owned and not path.is_file():
        return []
    conn = _connect(path, readonly=True) if owned else target
    try:
        clauses = ["status IN ('open', 'investigating')"]
        params: list[Any] = []
        if source is not None:
            clauses.append("source = ?")
            params.append(str(source))
        if repo is not None:
            clauses.append("repo = ?")
            params.append(str(repo))
        rows = conn.execute(
            f"SELECT * FROM immune_incidents WHERE {' AND '.join(clauses)} "
            "ORDER BY last_seen_at DESC LIMIT ?",
            (*params, int(limit)),
        ).fetchall()
        out = [_row_to_dict(r) for r in rows]
        if seen_cause_hashes is not None:
            seen = {str(h) for h in seen_cause_hashes}
            out = [d for d in out if str(d["cause_hash"]) not in seen]
        return out
    except sqlite3.OperationalError:
        return []
    finally:
        if owned:
            conn.close()


def resolve_process_incidents(
    db_path: Path | str,
    *,
    repo: str,
    process_id: str,
    failure_classes=None,
    reason: str = "check_passed",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Resolve the active incidents ONE process owns — the KPI runner's
    miss→ok transition: `(repo, kpi_id)` came back `ok` on a complete scope
    run, so its `kpi_miss`/`kpi_error`/`kpi_stale` rows close with the same
    `resolved_reason='check_passed'` audit trail. Other processes' rows and
    other repos are untouched by construction."""
    now_iso = iso(_now_dt(now))
    conn = _connect(Path(db_path))
    began = False
    try:
        try:
            conn.execute("BEGIN IMMEDIATE")
            began = True
        except sqlite3.OperationalError:
            pass
        clauses = ["status IN ('open', 'investigating')", "repo = ?", "process_id = ?"]
        params: list[Any] = [str(repo), str(process_id)]
        if failure_classes:
            clauses.append("failure_class IN (" + ",".join("?" * len(failure_classes)) + ")")
            params.extend(str(c) for c in failure_classes)
        rows = conn.execute(
            f"SELECT id FROM immune_incidents WHERE {' AND '.join(clauses)}", params
        ).fetchall()
        for r in rows:
            conn.execute(
                "UPDATE immune_incidents SET status = 'resolved', resolved_at = ?, "
                "resolved_reason = ?, last_seen_at = ? WHERE id = ?",
                (now_iso, str(reason), now_iso, r[0]),
            )
        if began:
            conn.execute("COMMIT")
        return {"resolved": [r[0] for r in rows], "count": len(rows)}
    except Exception:
        if began:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
        raise
    finally:
        conn.close()
