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
from holon.planes.evolution.briefs import compile_evolution_brief, dag_context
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


def _enqueue_due_evolutions(
    kernel: Any,
    due: list[Any],
    *,
    clusters: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Materialize each due trigger into 1 deduplicated `evolution`-lane task."""
    enqueued: list[dict[str, Any]] = []
    if kernel is None or getattr(kernel, "readonly", False):
        return enqueued
    for t in due:
        pref = f"evolution:{t.scope_key}"
        existing = kernel.wconn.execute(
            "SELECT id FROM tasks WHERE stage IS NULL AND task_class='evolution' "
            "AND project_ref=? AND status IN ('open','blocked','waiting','needs_input') LIMIT 1",
            (pref,),
        ).fetchone()
        if existing is not None:
            continue
        ctx: dict[str, Any] = {}
        if t.altitude == "ceo" and clusters:
            ctx["cross_venture_clusters"] = [
                f"{c['failure_class']} across {','.join(c['ventures'])} ({c['total_hits']} hits)"
                for c in clusters
            ]
        if t.altitude == "hod":
            home_root = getattr(getattr(kernel, "home", None), "root", None)
            if home_root is not None:
                ctx.update(dag_context(home_root, t.scope_id))
        brief_md = compile_evolution_brief(
            t.altitude,
            t.scope_id,
            ctx,
            cold_start=(t.mode == "cold_start"),
        )
        dept_arg: str | None = None
        if t.altitude in ("emp", "hod") and t.scope_id:
            cand = t.scope_id.split(":", 1)[0]
            try:
                kernel.org.dept(cand)
                dept_arg = cand
            except Exception:
                dept_arg = None
        w = kernel.work.add_work(
            f"Evolution: {t.scope_key} ({t.reason})",
            brief_md,
            dept=dept_arg,
            project_ref=pref,
            task_class="evolution",
            source="kernel",
            priority=1 if t.priority == "critical" else 2,
            lane="full",
            expand=True,
        )
        enqueued.append({
            "task_id": w["id"],
            "scope_key": t.scope_key,
            "altitude": t.altitude,
            "reason": t.reason,
            "mode": t.mode,
        })
    return enqueued


def run_control_plane_cycle(
    home: Path | str,
    *,
    total_slots: int = 10,
    operational_demand: int = 0,
    now: datetime | None = None,
    signals: dict[str, dict[str, Any]] | None = None,
    config_raw: dict[str, Any] | None = None,
    readonly: bool = True,
    enqueue_evolution: bool = False,
    enqueue_kernel: Any = None,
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

    # 6. Optional closed-loop evolution task materialization (never runs when readonly=True).
    enqueued: list[dict[str, Any]] = []
    if not readonly and enqueue_evolution and enqueue_kernel is not None and due:
        enqueued = _enqueue_due_evolutions(enqueue_kernel, due, clusters=clusters)

    return {
        "home": str(root),
        "evaluated_at": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "config_errors": cfg_errors,
        "demand": demand,
        "allocation": allocation,
        "enqueued": enqueued,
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
