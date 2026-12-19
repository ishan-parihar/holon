"""Control-Plane Cycle Coordinator (`holon.planes.evolution.cycle`).

Layer: L3 (`holon.planes.evolution.cycle`).

Composes `lane_quota`, `immune_incidents`, `evolution_ledger`, `kernel_gate` status, and
Board pack freshness checks into one deterministic, read-only-safe tick helper ready for
Phase 7 daemon cutover without disturbing legacy `kernel_dispatch.py`.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from holon.core.topology import TopologyPaths
from holon.planes.evolution.constitutional_gate import (
    default_kernel_gate_db_path,
    list_mutations,
)
from holon.planes.evolution.scheduler import (
    EvolutionPolicy,
    default_evolution_db_path,
    evaluate_due,
)
from holon.planes.immune.incidents import (
    default_immune_db_path,
    detect_cross_venture_clusters,
    list_incidents,
)
from holon.planes.immune.lane_quota import LaneConfig, allocate_slots
from holon.planes.platform.control_config import (
    load_control_config,
    validate_control_config,
)


def _board_pack_freshness(home: Path, now: datetime, freshness_days: int) -> dict[str, Any]:
    packs_dir = TopologyPaths(home).board_packs
    if not packs_dir.is_dir():
        return {"has_pack": False, "latest_pack_id": None, "age_days": None, "stale": True}
    packs = sorted(
        (p for p in packs_dir.iterdir() if p.is_dir() and (p / "board_pack.json").is_file()),
        key=lambda p: p.name,
    )
    if not packs:
        return {"has_pack": False, "latest_pack_id": None, "age_days": None, "stale": True}
    latest = packs[-1]
    try:
        meta = json.loads((latest / "board_pack.json").read_text(encoding="utf-8"))
        gen_raw = str(meta.get("generated_at") or "").replace("Z", "+00:00")
        gen_dt = datetime.fromisoformat(gen_raw) if gen_raw else None
        if gen_dt is not None and gen_dt.tzinfo is None:
            gen_dt = gen_dt.replace(tzinfo=timezone.utc)
        age_days = round(max(0.0, (now - gen_dt).total_seconds() / 86400.0), 2) if gen_dt else None
    except Exception:
        age_days = None
    stale = age_days is None or age_days >= float(freshness_days)
    return {
        "has_pack": True,
        "latest_pack_id": latest.name,
        "age_days": age_days,
        "stale": stale,
    }


def run_control_plane_cycle(
    home: Path | str,
    *,
    total_slots: int = 10,
    operational_demand: int = 0,
    now: datetime | None = None,
    signals: dict[str, dict[str, Any]] | None = None,
    config_raw: dict[str, Any] | None = None,
    readonly: bool = True,
) -> dict[str, Any]:
    """Evaluate one deterministic control-plane cycle snapshot (zero side effects when `readonly=True`)."""
    root = Path(home)
    dt = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    cfg, cfg_errors = (
        validate_control_config(config_raw)
        if config_raw is not None
        else load_control_config(root / "holon.toml")
    )

    imm_cfg = cfg["immune"]
    evo_cfg = cfg["evolution"]
    brd_cfg = cfg["board"]

    # 1. Immune ledger snapshot (read-only).
    immune_db = default_immune_db_path(root)
    open_incidents = list_incidents(immune_db, status="open", readonly=readonly)
    clusters = detect_cross_venture_clusters(
        immune_db, min_ventures=2, include_closed=False, readonly=readonly,
    )

    # 2. Evolution scheduler due triggers.
    evo_policy = EvolutionPolicy(
        emp_ops_n=int(evo_cfg["emp_ops_n"]),
        emp_fail_streak=int(evo_cfg["emp_fail_streak"]),
        emp_cooldown_m=int(evo_cfg["emp_cooldown_m"]),
        hod_emp_evolutions_n=int(evo_cfg["hod_emp_evolutions_n"]),
        hod_ops_n=int(evo_cfg["hod_ops_n"]),
        hod_cooldown_h=int(evo_cfg["hod_cooldown_h"]),
        ceo_hod_audits_n=int(evo_cfg["ceo_hod_audits_n"]),
        ceo_ops_n=int(evo_cfg["ceo_ops_n"]),
        ceo_cooldown_h=int(evo_cfg["ceo_cooldown_h"]),
        staleness_days=int(evo_cfg["staleness_days"]),
    )
    evo_db = default_evolution_db_path(root)
    merged_signals = dict(signals or {})
    if clusters:
        ceo_sig = dict(merged_signals.get("ceo:holding") or {})
        ceo_sig.setdefault("cross_venture_clusters", len(clusters))
        merged_signals["ceo:holding"] = ceo_sig
    due = evaluate_due(
        evo_db,
        now=dt,
        signals=merged_signals,
        policy=evo_policy,
        readonly=readonly,
    )

    # 3. Anti-starvation lane slot allocation.
    lcfg = LaneConfig(
        operational_min_pct=int(imm_cfg["operational_min_pct"]),
        immune_max_pct=int(imm_cfg["immune_max_pct"]),
        evolution_min_pct=int(imm_cfg["evolution_min_pct"]),
    )
    demand = {
        "operational": max(0, int(operational_demand)),
        "immune": len(open_incidents),
        "evolution": len(due),
    }
    allocation = allocate_slots(total_slots, demand, config=lcfg)

    # 4. CEO Constitutional Kernel Gate status.
    kg_db = default_kernel_gate_db_path(root)
    mutations = list_mutations(kg_db, status=None, readonly=readonly)
    active_mutations = [m for m in mutations if m.get("status") in ("prepared", "checking", "passed")]
    rolled_back = [m for m in mutations if m.get("status") == "rolled_back"]

    # 5. Board pack freshness check (pure filesystem read — zero cycle with governance.board).
    freshness = _board_pack_freshness(root, dt, int(brd_cfg["freshness_days"]))

    return {
        "home": str(root),
        "evaluated_at": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "config_errors": cfg_errors,
        "demand": demand,
        "allocation": allocation,
        "immune": {
            "open_incidents": len(open_incidents),
            "cross_venture_clusters": len(clusters),
        },
        "evolution": {
            "due_count": len(due),
            "due": [
                {
                    "altitude": t.altitude,
                    "scope_id": t.scope_id,
                    "reason": t.reason,
                    "mode": t.mode,
                    "priority": t.priority,
                    "bypassed_cooldown": t.bypassed_cooldown,
                }
                for t in due
            ],
        },
        "kernel_gate": {
            "total_mutations": len(mutations),
            "active_mutations": len(active_mutations),
            "rolled_back_mutations": len(rolled_back),
        },
        "board_pack": freshness,
        "ok": len(cfg_errors) == 0,
    }


__all__ = ["run_control_plane_cycle"]
