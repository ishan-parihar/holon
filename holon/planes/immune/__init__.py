"""Immune Plane (`holon.planes.immune`) — native replacement for legacy `ops`.

Groups incident classification, healing policy verdicts, breaker summaries, doctor checks, and
stagnation visibility behind one acyclic L3 interface (ready for Phase 5 fingerprinted
`immune_incidents` storage without rewiring callers).
"""

from __future__ import annotations

from typing import Any

from holon.execution import breaker
from holon.execution.incident_cause import CHAIR_MESSAGE_KINDS, incident_cause
from holon.integrity import doctor, heal
from holon.planes.immune.incidents import (
    close_incident,
    compute_cause_hash,
    default_immune_db_path,
    detect_cross_venture_clusters,
    list_incidents,
    normalize_error_signature,
    record_failure,
)
from holon.planes.immune.lane_quota import LANES, LaneConfig, allocate_slots

PLANE = {
    "id": "immune",
    "replaces_dept": "ops",
    "layer": 3,
    "capabilities": (
        "incident_cause",
        "breaker_summary",
        "heal_verdicts",
        "doctor_check",
        "stagnation_summary",
        "immune_incidents",
        "lane_quota",
    ),
    "phase5_hook": "immune_incidents",
}


def heal_verdict_sets() -> dict[str, frozenset[str]]:
    """Return the active check-classification sets (including registered channel overrides)."""
    return {
        "agent": frozenset(heal.all_agent_checks()),
        "chair": frozenset(heal.all_chair_checks()),
        "setting": frozenset(heal.SETTING_CHECKS),
        "auto_capable": frozenset(heal.all_auto_restart_checks())
        | frozenset(heal.AUTO_RELOCATE_CHECKS)
        | frozenset(heal.AUTO_ISOLATION_CHECKS),
    }


def breaker_summary(k) -> list[dict[str, Any]]:
    """Read-only summary of all tripped or open breakers on the instance."""
    try:
        rows = k.wconn.execute(
            "SELECT * FROM circuit_breakers ORDER BY name"
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        return []


def doctor_check(k, **kwargs: Any) -> list[dict[str, Any]]:
    """Delegate live-state health verification to `holon.integrity.doctor.run`."""
    return doctor.run(k, **kwargs)


def stagnation_summary(k, *, limit: int = 50) -> dict[str, Any]:
    """Summarize open incidents grouped by normalized cause family."""
    rows = k.wconn.execute(
        "SELECT id, title, created_at FROM tasks "
        "WHERE stage IS NULL AND status='open' AND task_class='incident' "
        "ORDER BY created_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    by_cause: dict[str, int] = {}
    for r in rows:
        c = incident_cause(r["title"])
        by_cause[c] = by_cause.get(c, 0) + 1
    top = sorted(by_cause.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "open_incidents_sampled": len(rows),
        "causes": [{"cause": c, "count": n} for c, n in top],
    }


__all__ = [
    "CHAIR_MESSAGE_KINDS",
    "LANES",
    "LaneConfig",
    "PLANE",
    "allocate_slots",
    "breaker",
    "breaker_summary",
    "close_incident",
    "compute_cause_hash",
    "default_immune_db_path",
    "detect_cross_venture_clusters",
    "doctor_check",
    "heal",
    "heal_verdict_sets",
    "incident_cause",
    "list_incidents",
    "normalize_error_signature",
    "record_failure",
    "stagnation_summary",
]
