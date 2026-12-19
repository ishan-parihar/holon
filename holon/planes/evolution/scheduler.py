"""N-Ops fresh-init self-evolution scheduler backed by SQLite (`WAL + synchronous=FULL`).

Layer: L3 (`holon.planes.evolution.scheduler`).

Tracks completed operations, sub-altitude reviews, consecutive failures, and cooldowns
across `emp` (process), `hod` (venture/service), and `ceo` (holding/kernel) altitudes.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from holon.core.db import BUSY_TIMEOUT_MS, apply_pragmas, iso
from holon.core.topology import TopologyPaths, layout_mode

ALTITUDES: tuple[str, ...] = ("emp", "hod", "ceo")
CRITICAL_CEO_INTERRUPTS: tuple[str, ...] = (
    "disk_low_alarm",
    "db_corrupt_alarm",
    "kernel_rollback",
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS evolution_ledger (
    scope_key TEXT PRIMARY KEY,
    altitude TEXT NOT NULL,
    scope_id TEXT NOT NULL,
    total_ops INTEGER NOT NULL DEFAULT 0,
    ops_since_review INTEGER NOT NULL DEFAULT 0,
    sub_reviews_since_review INTEGER NOT NULL DEFAULT 0,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    reviews_completed INTEGER NOT NULL DEFAULT 0,
    last_op_at TEXT,
    last_review_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_evolution_ledger_altitude ON evolution_ledger(altitude);
"""


@dataclass(frozen=True)
class EvolutionPolicy:
    """Configurable N-ops cadence, cooldown floors, and interrupt thresholds."""

    emp_ops_n: int = 5
    emp_fail_streak: int = 2
    emp_cooldown_m: float = 15.0

    hod_emp_evolutions_n: int = 5
    hod_ops_n: int = 25
    hod_cooldown_h: float = 6.0
    hod_unhealed_clusters: int = 2
    hod_new_coverage_gaps: int = 1

    ceo_hod_audits_n: int = 6
    ceo_ops_n: int = 100
    ceo_cooldown_h: float = 24.0
    ceo_cross_venture_clusters: int = 1
    ceo_slo_fail_streak: int = 2

    staleness_days: float = 7.0


@dataclass(frozen=True)
class EvolutionTrigger:
    """A due evolution review emitted by `evaluate_due`."""

    altitude: str
    scope_id: str
    scope_key: str
    reason: str
    mode: str  # "cold_start" | "evolution" | "interrupt" | "staleness"
    priority: str  # "critical" | "high" | "normal" | "low"
    bypassed_cooldown: bool = False
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "altitude": self.altitude,
            "scope_id": self.scope_id,
            "scope_key": self.scope_key,
            "reason": self.reason,
            "mode": self.mode,
            "priority": self.priority,
            "bypassed_cooldown": self.bypassed_cooldown,
            "details": self.details,
        }


def default_evolution_db_path(home: Path | str) -> Path:
    """Return canonical evolution ledger DB path (`holding.db` in multi-repo mode)."""
    root = Path(home)
    if layout_mode(root) == "multi_repo":
        return TopologyPaths(root).holding_db
    return root / "var" / "db" / "holding.db"


def make_scope_key(altitude: str, scope_id: str) -> str:
    if altitude not in ALTITUDES:
        raise ValueError(f"invalid altitude {altitude!r}; expected one of {ALTITUDES}")
    sid = str(scope_id or "").strip()
    if not sid:
        raise ValueError("scope_id must be non-empty")
    return f"{altitude}:{sid}"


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
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            conn.close()
            raise
    return conn


def _ensure_row(conn: sqlite3.Connection, altitude: str, scope_id: str, now_iso: str) -> str:
    key = make_scope_key(altitude, scope_id)
    conn.execute(
        """
        INSERT OR IGNORE INTO evolution_ledger (
            scope_key, altitude, scope_id, total_ops, ops_since_review,
            sub_reviews_since_review, consecutive_failures, reviews_completed,
            last_op_at, last_review_at, created_at, updated_at
        ) VALUES (?, ?, ?, 0, 0, 0, 0, 0, NULL, NULL, ?, ?)
        """,
        (key, altitude, scope_id, now_iso, now_iso),
    )
    return key


def register_scope(
    db_path: Path | str,
    altitude: str,
    scope_id: str,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Ensure a scope exists in `evolution_ledger` (idempotent; enables cold-start triggers)."""
    now_iso = iso(_now_dt(now))
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        key = _ensure_row(conn, altitude, scope_id, now_iso)
        conn.execute("COMMIT")
        return dict(conn.execute(
            "SELECT * FROM evolution_ledger WHERE scope_key = ?", (key,)
        ).fetchone())
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def record_op(
    db_path: Path | str,
    altitude: str,
    scope_id: str,
    *,
    succeeded: bool = True,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Record one completed operation for `altitude:scope_id`."""
    now_iso = iso(_now_dt(now))
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        key = _ensure_row(conn, altitude, scope_id, now_iso)
        if succeeded:
            conn.execute(
                """
                UPDATE evolution_ledger
                   SET total_ops = total_ops + 1,
                       ops_since_review = ops_since_review + 1,
                       consecutive_failures = 0,
                       last_op_at = ?,
                       updated_at = ?
                 WHERE scope_key = ?
                """,
                (now_iso, now_iso, key),
            )
        else:
            conn.execute(
                """
                UPDATE evolution_ledger
                   SET total_ops = total_ops + 1,
                       ops_since_review = ops_since_review + 1,
                       consecutive_failures = consecutive_failures + 1,
                       last_op_at = ?,
                       updated_at = ?
                 WHERE scope_key = ?
                """,
                (now_iso, now_iso, key),
            )
        conn.execute("COMMIT")
        return dict(conn.execute(
            "SELECT * FROM evolution_ledger WHERE scope_key = ?", (key,)
        ).fetchone())
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def record_sub_review(
    db_path: Path | str,
    altitude: str,
    scope_id: str,
    *,
    count: int = 1,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Record completed child-altitude reviews (e.g. `emp` evolutions toward `hod`)."""
    inc = max(1, int(count))
    now_iso = iso(_now_dt(now))
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        key = _ensure_row(conn, altitude, scope_id, now_iso)
        conn.execute(
            """
            UPDATE evolution_ledger
               SET sub_reviews_since_review = sub_reviews_since_review + ?,
                   updated_at = ?
             WHERE scope_key = ?
            """,
            (inc, now_iso, key),
        )
        conn.execute("COMMIT")
        return dict(conn.execute(
            "SELECT * FROM evolution_ledger WHERE scope_key = ?", (key,)
        ).fetchone())
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def record_review_completed(
    db_path: Path | str,
    altitude: str,
    scope_id: str,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Mark an evolution review completed, resetting counters and starting cooldown."""
    now_iso = iso(_now_dt(now))
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        key = _ensure_row(conn, altitude, scope_id, now_iso)
        conn.execute(
            """
            UPDATE evolution_ledger
               SET ops_since_review = 0,
                   sub_reviews_since_review = 0,
                   consecutive_failures = 0,
                   reviews_completed = reviews_completed + 1,
                   last_review_at = ?,
                   updated_at = ?
             WHERE scope_key = ?
            """,
            (now_iso, now_iso, key),
        )
        conn.execute("COMMIT")
        return dict(conn.execute(
            "SELECT * FROM evolution_ledger WHERE scope_key = ?", (key,)
        ).fetchone())
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def list_scopes(
    db_path: Path | str,
    *,
    altitude: str | None = None,
    readonly: bool = True,
) -> list[dict[str, Any]]:
    """List scopes tracked in `evolution_ledger` (read-only safe)."""
    path = Path(db_path)
    if readonly and not path.is_file():
        return []
    conn = _connect(path, readonly=readonly)
    try:
        if altitude:
            rows = conn.execute(
                "SELECT * FROM evolution_ledger WHERE altitude = ? ORDER BY scope_key",
                (altitude,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM evolution_ledger ORDER BY altitude, scope_key"
            ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def _cooldown_for(altitude: str, policy: EvolutionPolicy) -> timedelta:
    if altitude == "emp":
        return timedelta(minutes=policy.emp_cooldown_m)
    if altitude == "hod":
        return timedelta(hours=policy.hod_cooldown_h)
    return timedelta(hours=policy.ceo_cooldown_h)


def _eval_row(
    row: dict[str, Any],
    *,
    now_dt: datetime,
    sig: dict[str, Any],
    policy: EvolutionPolicy,
) -> EvolutionTrigger | None:
    alt = row["altitude"]
    sid = row["scope_id"]
    key = row["scope_key"]
    total_ops = int(row["total_ops"])
    ops_since = int(row["ops_since_review"])
    sub_since = int(row["sub_reviews_since_review"])
    fail_streak = int(row["consecutive_failures"])
    reviews_done = int(row["reviews_completed"])
    last_rev_dt = _parse_ts(row.get("last_review_at"))
    anchor_dt = last_rev_dt or _parse_ts(row.get("created_at"))
    cooldown = _cooldown_for(alt, policy)
    in_cooldown = last_rev_dt is not None and (now_dt - last_rev_dt) < cooldown
    stale = (
        ops_since >= 1
        and anchor_dt is not None
        and (now_dt - anchor_dt) >= timedelta(days=policy.staleness_days)
    )

    if alt == "ceo":
        critical_hits = [name for name in CRITICAL_CEO_INTERRUPTS if bool(sig.get(name))]
        if critical_hits:
            return EvolutionTrigger(
                altitude=alt,
                scope_id=sid,
                scope_key=key,
                reason=f"critical_safety:{','.join(critical_hits)}",
                mode="interrupt",
                priority="critical",
                bypassed_cooldown=in_cooldown,
                details={"interrupts": critical_hits},
            )
        if in_cooldown:
            return None
        cv_clusters = int(sig.get("cross_venture_clusters", 0) or 0)
        slo_streak = int(sig.get("slo_fail_streak", 0) or 0)
        if cv_clusters >= policy.ceo_cross_venture_clusters:
            return EvolutionTrigger(
                altitude=alt, scope_id=sid, scope_key=key,
                reason=f"cross_venture_clusters={cv_clusters}",
                mode="interrupt", priority="high",
                details={"cross_venture_clusters": cv_clusters},
            )
        if slo_streak >= policy.ceo_slo_fail_streak:
            return EvolutionTrigger(
                altitude=alt, scope_id=sid, scope_key=key,
                reason=f"slo_fail_streak={slo_streak}",
                mode="interrupt", priority="high",
                details={"slo_fail_streak": slo_streak},
            )
        if sub_since >= policy.ceo_hod_audits_n:
            return EvolutionTrigger(
                altitude=alt, scope_id=sid, scope_key=key,
                reason=f"hod_audits={sub_since}/{policy.ceo_hod_audits_n}",
                mode="evolution", priority="normal",
                details={"sub_reviews_since_review": sub_since},
            )
        if ops_since >= policy.ceo_ops_n:
            return EvolutionTrigger(
                altitude=alt, scope_id=sid, scope_key=key,
                reason=f"holding_ops={ops_since}/{policy.ceo_ops_n}",
                mode="evolution", priority="normal",
                details={"ops_since_review": ops_since},
            )
        if stale:
            return EvolutionTrigger(
                altitude=alt, scope_id=sid, scope_key=key,
                reason=f"staleness>={policy.staleness_days}d",
                mode="staleness", priority="low",
                details={"ops_since_review": ops_since},
            )
        return None

    if in_cooldown:
        return None

    if alt == "hod":
        unhealed = int(sig.get("unhealed_clusters", 0) or 0)
        gaps = int(sig.get("new_coverage_gaps", 0) or 0)
        if unhealed >= policy.hod_unhealed_clusters:
            return EvolutionTrigger(
                altitude=alt, scope_id=sid, scope_key=key,
                reason=f"unhealed_clusters={unhealed}",
                mode="interrupt", priority="high",
                details={"unhealed_clusters": unhealed},
            )
        if gaps >= policy.hod_new_coverage_gaps:
            return EvolutionTrigger(
                altitude=alt, scope_id=sid, scope_key=key,
                reason=f"new_coverage_gaps={gaps}",
                mode="interrupt", priority="high",
                details={"new_coverage_gaps": gaps},
            )
        if sub_since >= policy.hod_emp_evolutions_n:
            return EvolutionTrigger(
                altitude=alt, scope_id=sid, scope_key=key,
                reason=f"emp_evolutions={sub_since}/{policy.hod_emp_evolutions_n}",
                mode="evolution", priority="normal",
                details={"sub_reviews_since_review": sub_since},
            )
        if ops_since >= policy.hod_ops_n:
            return EvolutionTrigger(
                altitude=alt, scope_id=sid, scope_key=key,
                reason=f"dept_ops={ops_since}/{policy.hod_ops_n}",
                mode="evolution", priority="normal",
                details={"ops_since_review": ops_since},
            )
        if stale:
            return EvolutionTrigger(
                altitude=alt, scope_id=sid, scope_key=key,
                reason=f"staleness>={policy.staleness_days}d",
                mode="staleness", priority="low",
                details={"ops_since_review": ops_since},
            )
        return None

    # emp altitude
    if total_ops == 0 and reviews_done == 0:
        return EvolutionTrigger(
            altitude=alt, scope_id=sid, scope_key=key,
            reason="cold_start_setup",
            mode="cold_start", priority="normal",
            details={"total_ops": 0},
        )
    if fail_streak >= policy.emp_fail_streak:
        return EvolutionTrigger(
            altitude=alt, scope_id=sid, scope_key=key,
            reason=f"consecutive_failures={fail_streak}",
            mode="interrupt", priority="high",
            details={"consecutive_failures": fail_streak},
        )
    if ops_since >= policy.emp_ops_n:
        return EvolutionTrigger(
            altitude=alt, scope_id=sid, scope_key=key,
            reason=f"process_ops={ops_since}/{policy.emp_ops_n}",
            mode="evolution", priority="normal",
            details={"ops_since_review": ops_since},
        )
    if stale:
        return EvolutionTrigger(
            altitude=alt, scope_id=sid, scope_key=key,
            reason=f"staleness>={policy.staleness_days}d",
            mode="staleness", priority="low",
            details={"ops_since_review": ops_since},
        )
    return None


def evaluate_due(
    db_path: Path | str,
    *,
    now: datetime | None = None,
    signals: dict[str, dict[str, Any]] | None = None,
    policy: EvolutionPolicy | None = None,
    altitude: str | None = None,
    readonly: bool = True,
) -> list[EvolutionTrigger]:
    """Return all currently due evolution triggers ordered by priority."""
    pol = policy or EvolutionPolicy()
    now_dt = _now_dt(now)
    sig_map = signals or {}
    rows = list_scopes(db_path, altitude=altitude, readonly=readonly)
    triggers: list[EvolutionTrigger] = []
    for row in rows:
        sig = sig_map.get(row["scope_key"]) or sig_map.get(row["scope_id"]) or {}
        trig = _eval_row(row, now_dt=now_dt, sig=sig, policy=pol)
        if trig is not None:
            triggers.append(trig)
    prio_rank = {"critical": 0, "high": 1, "normal": 2, "low": 3}
    triggers.sort(key=lambda t: (prio_rank.get(t.priority, 9), t.altitude, t.scope_id))
    return triggers
