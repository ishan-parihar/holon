"""Executive read-only projections for multi-repo agentic-os workspaces.

Pure read-only helpers backing both the Web Command Center and decoupled
channel adapters. Every helper accepts either a `Path`/`str` home, a `Home`
object, or a `Kernel` instance, and degrades gracefully with structured
empty/legacy-hint payloads when `layout_mode == "legacy_single"` or a home is
empty.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from holon.core.topology import TopologyPaths, layout_mode


def _resolve_home(home: Any) -> Path:
    if isinstance(home, Path):
        return home.expanduser()
    if isinstance(home, str):
        return Path(home).expanduser()
    inner = getattr(home, "home", None)
    if inner is not None:
        return _resolve_home(inner)
    root = getattr(home, "root", None)
    if root is not None:
        return Path(root).expanduser()
    return Path(str(home)).expanduser()


def _disk_stats(path: Path) -> dict[str, Any]:
    target = path if path.exists() else path.parent
    while not target.exists() and target != target.parent:
        target = target.parent
    try:
        usage = shutil.disk_usage(str(target))
        free_pct = round((usage.free / usage.total) * 100.0, 2) if usage.total else 0.0
        status = "ok" if free_pct >= 15.0 else ("warn" if free_pct >= 10.0 else "error")
        return {
            "total_bytes": usage.total,
            "used_bytes": usage.used,
            "free_bytes": usage.free,
            "free_pct": free_pct,
            "status": status,
        }
    except OSError as exc:
        return {"free_pct": None, "status": "unknown", "error": str(exc)}


def _read_minutes_tail(home: Path, max_lines: int = 25) -> str:
    p = TopologyPaths(home).board_packs.parent / "BOARD_MINUTES.md"
    if not p.is_file():
        return ""
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[-max_lines:])
    except OSError:
        return ""


def _read_sqlite_meta(db_path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": str(db_path),
        "exists": db_path.is_file(),
        "size_bytes": 0,
        "journal_mode": None,
        "synchronous": None,
        "busy_timeout": None,
    }
    if not db_path.is_file():
        return info
    try:
        info["size_bytes"] = db_path.stat().st_size
    except OSError:
        pass
    conn = None
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
        info["journal_mode"] = str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()
        info["synchronous"] = int(conn.execute("PRAGMA synchronous").fetchone()[0])
        info["busy_timeout"] = int(conn.execute("PRAGMA busy_timeout").fetchone()[0])
    except sqlite3.Error as exc:
        info["error"] = str(exc)
    finally:
        if conn is not None:
            conn.close()
    return info


def _load_telemetry_rows_ro(home: Path) -> list[dict[str, Any]]:
    tp = TopologyPaths(home)
    db_path = tp.telemetry_db
    if not db_path.is_file():
        return []
    conn = None
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
        conn.row_factory = sqlite3.Row
        tables = {
            str(r[0]) for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if "process_telemetry" in tables:
            return [dict(r) for r in conn.execute("SELECT * FROM process_telemetry").fetchall()]
        if "runs" in tables:
            cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(runs)").fetchall()}
            if {"lane", "process_id"}.issubset(cols):
                return [dict(r) for r in conn.execute("SELECT * FROM runs LIMIT 500").fetchall()]
    except sqlite3.Error:
        return []
    finally:
        if conn is not None:
            conn.close()
    return []


def board_overview(home: Any) -> dict[str, Any]:
    """Latest `BP-YYYY-WNN` summary, decision queue, FYI changes, and minutes tail."""
    root = _resolve_home(home)
    mode = layout_mode(root)
    if mode != "multi_repo":
        return {
            "layout_mode": mode,
            "legacy_hint": "Run Phase 2 migration (`tools/phase2_migrate_topology.py`) to enable Boardroom packs.",
            "latest_pack": None,
            "packs": [],
            "decision_queue": [],
            "autonomous_fyi": [],
            "board_pack_path": "",
            "prompt_cmd": "holon board prompt latest",
            "minutes_tail": "",
            "pending_decisions": 0,
        }

    from holon.planes.governance.board import list_board_packs, load_board_pack

    packs = list_board_packs(root)
    minutes_tail = _read_minutes_tail(root)
    if not packs:
        return {
            "layout_mode": mode,
            "latest_pack": None,
            "packs": [],
            "decision_queue": [],
            "autonomous_fyi": [],
            "board_pack_path": "",
            "prompt_cmd": "holon board pack",
            "minutes_tail": minutes_tail,
            "pending_decisions": 0,
        }

    latest_meta = packs[0]
    latest_id = str(latest_meta.get("pack_id") or "")
    loaded: dict[str, Any] = {}
    try:
        loaded = load_board_pack(root, latest_id)
    except Exception:
        loaded = {}
    pack_data = loaded.get("board_pack") if isinstance(loaded.get("board_pack"), dict) else {}
    pack_dir = Path(str(loaded.get("pack_dir") or latest_meta.get("path") or latest_meta.get("pack_dir") or ""))
    decision_queue = list(pack_data.get("decisions") or pack_data.get("decision_queue") or [])
    autonomous_fyi = list(pack_data.get("autonomous_fyi") or [])
    scorecard = dict(pack_data.get("scorecard") or {})
    if not autonomous_fyi and isinstance(pack_data.get("sections"), dict):
        sec5 = pack_data["sections"].get("autonomous_fyi")
        if isinstance(sec5, list):
            autonomous_fyi = sec5

    norm_queue: list[dict[str, Any]] = []
    for item in decision_queue:
        if not isinstance(item, dict):
            continue
        norm_queue.append({
            "id": str(item.get("id") or ""),
            "repo": str(item.get("repo") or ""),
            "kind": str(item.get("kind") or item.get("action_kind") or ""),
            "summary": str(item.get("summary") or item.get("title") or ""),
            "blast_radius": str(item.get("blast_radius") or "medium"),
            "recommendation": str(item.get("recommendation") or ""),
            "hit_count": int(item.get("hit_count") or 1),
            "status": str(item.get("status") or "pending"),
            "evidence_ref": str(item.get("evidence_ref") or ""),
            "gate_request_id": str(item.get("gate_request_id") or ""),
        })

    pending_count = sum(1 for d in norm_queue if d["status"] == "pending")
    return {
        "layout_mode": mode,
        "latest_pack": {
            "pack_id": latest_id,
            "created_at": str(pack_data.get("generated_at") or pack_data.get("created_at") or latest_meta.get("created_at") or ""),
            "scorecard": scorecard,
            "alignment_scores": dict(scorecard.get("alignment_scores") or pack_data.get("alignment_scores") or {}),
            "leverage": dict(scorecard.get("leverage") or pack_data.get("leverage") or {}),
        },
        "packs": [{"pack_id": str(p.get("pack_id") or ""), "created_at": str(p.get("created_at") or "")} for p in packs[:12]],
        "decision_queue": norm_queue,
        "autonomous_fyi": autonomous_fyi,
        "board_pack_path": str(pack_dir / "BOARD_PACK.md") if pack_dir else "",
        "prompt_cmd": f"holon board prompt {latest_id}",
        "minutes_tail": minutes_tail,
        "pending_decisions": pending_count,
    }


def objectives_and_gaps(home: Any, *, venture: str | None = None) -> dict[str, Any]:
    """Federated AlignmentScore, objective tree, 5-check gap summary, and process rows."""
    root = _resolve_home(home)
    mode = layout_mode(root)
    if mode != "multi_repo":
        return {
            "layout_mode": mode,
            "legacy_hint": "Multi-repo objective graphs live under holding/, ventures/*, and services/*.",
            "alignment_scores": {},
            "overall_score": None,
            "gap_counts": {
                "GAP_COVERAGE": 0,
                "GAP_AMBIGUITY": 0,
                "GAP_ORPHAN": 0,
                "GAP_GUARD": 0,
                "GAP_CRYSTALLIZE": 0,
            },
            "findings": [],
            "tree": [],
            "processes": [],
        }

    from holon.graph import dag as dag_engine
    from holon.graph.loader import load_workspace_graph
    from holon.graph.qa_auditor import build_qa_report, build_tree, render_tree_text
    from holon.graph.validator import validate_workspace

    graph = load_workspace_graph(root, venture=venture)
    report = validate_workspace(graph)
    dag_idx = dag_engine.build(graph)
    dag_cp = dag_engine.critical_path(dag_idx)
    dag_frontier = dag_engine.execution_frontier(dag_idx)
    dag_proposals = dag_engine.missing_process_proposals(dag_idx)
    qa = build_qa_report(graph, report)
    tree_nodes = build_tree(graph, report)

    gap_counts = {
        "GAP_COVERAGE": 0,
        "GAP_AMBIGUITY": 0,
        "GAP_ORPHAN": 0,
        "GAP_GUARD": 0,
        "GAP_CRYSTALLIZE": 0,
    }
    for f in report.findings:
        if f.code in gap_counts:
            gap_counts[f.code] += 1
        else:
            gap_counts[f.code] = gap_counts.get(f.code, 0) + 1

    scores_out: dict[str, dict[str, Any]] = {}
    uninit_repos: list[str] = []
    for repo_name, sc in sorted(report.scores.items()):
        d = sc.to_dict() if hasattr(sc, "to_dict") else dict(sc)
        scores_out[repo_name] = d
        if not d.get("initialized", True) or d.get("total") is None:
            uninit_repos.append(repo_name)

    vals = [
        s.get("total")
        for s in scores_out.values()
        if s.get("initialized", True) and isinstance(s.get("total"), (int, float))
    ]
    overall = round(sum(vals) / len(vals), 1) if vals else None

    def _tree_to_dict(node: Any) -> dict[str, Any]:
        return {
            "id": node.qid,
            "ns": node.qid.rsplit(":", 1)[0] if ":" in node.qid else "",
            "kind": node.kind,
            "title": node.title,
            "state": node.state,
            "gap_count": node.gap_count,
            "attachments": [
                {"rel": r, "qid": q, "state": s, "title": t}
                for r, q, s, t in (node.attachments or [])
            ],
            "children": [_tree_to_dict(c) for c in (node.children or [])],
        }

    return {
        "layout_mode": mode,
        "alignment_scores": scores_out,
        "overall_score": overall,
        "overall_label": f"{overall:.1f}/100" if overall is not None else "N/A (0 OB-*)",
        "uninitialized_repos": uninit_repos,
        "gap_counts": gap_counts,
        "findings": [f.to_dict() for f in report.findings],
        "tree": [_tree_to_dict(n) for n in tree_nodes],
        "tree_text": render_tree_text(graph, report),
        "processes": list(qa.get("processes") or qa.get("process_report") or []),
        "dag": {
            "critical_path": dag_cp,
            "top_bottlenecks": dag_engine.top_bottlenecks(dag_idx, limit=8),
            "frontier": dag_frontier["counts"],
            "missing_process_proposals": dag_proposals,
            "attainment": dag_engine.compute_attainment(dag_idx),
        },
    }


def permits_overview(home: Any) -> dict[str, Any]:
    """Per-repo contract status, `EA-*` clauses, rate meters, warnings, and gate queue."""
    root = _resolve_home(home)
    mode = layout_mode(root)
    if mode != "multi_repo":
        return {
            "layout_mode": mode,
            "legacy_hint": "External-action contracts (`external_actions.contract.toml`) are enabled in multi-repo mode.",
            "repos": [],
            "audit_findings": [],
            "gate_requests": [],
            "summary": {"repos": 0, "active_clauses": 0, "revoked_clauses": 0, "draft_clauses": 0, "pending_gates": 0},
        }

    from holon.planes.governance.contract_audit import audit_workspace_contracts
    from holon.planes.governance.contracts import load_contract
    from holon.planes.governance.gate_queue import default_gate_db_path, list_requests

    tp = TopologyPaths(root)
    repos_out: list[dict[str, Any]] = []
    active_n = revoked_n = draft_n = 0

    for group_name, entries in (
        ("venture", sorted(tp.ventures.iterdir()) if tp.ventures.is_dir() else []),
        ("service", sorted(tp.services.iterdir()) if tp.services.is_dir() else []),
    ):
        for repo_dir in entries:
            if not repo_dir.is_dir() or repo_dir.name.startswith("."):
                continue
            slug = repo_dir.name
            contract_path = repo_dir / "external_actions.contract.toml"
            if not contract_path.is_file():
                repos_out.append({
                    "repo": slug,
                    "group": group_name,
                    "contract_exists": False,
                    "contract_status": "missing",
                    "max_spend_usd": 0.0,
                    "clauses": [],
                })
                continue
            try:
                cdata = load_contract(contract_path)
            except Exception as exc:
                repos_out.append({
                    "repo": slug,
                    "group": group_name,
                    "contract_exists": True,
                    "contract_status": "invalid",
                    "error": str(exc),
                    "max_spend_usd": 0.0,
                    "clauses": [],
                })
                continue
            clauses_out: list[dict[str, Any]] = []
            for cl in (cdata.get("clauses") or []):
                st = str(cl.get("status") or "draft")
                if st == "active":
                    active_n += 1
                elif st == "revoked":
                    revoked_n += 1
                else:
                    draft_n += 1
                clauses_out.append({
                    "id": str(cl.get("id") or ""),
                    "name": str(cl.get("name") or ""),
                    "channel": str(cl.get("channel") or ""),
                    "status": st,
                    "max_per_day": int(cl.get("max_per_day") or 0),
                    "used_today": int(cl.get("used_today") or 0),
                    "max_spend_usd": float(cl.get("max_spend_usd") or 0.0),
                    "signed_by": str(cl.get("signed_by") or ""),
                    "has_signature": bool(cl.get("signature")),
                    "allowed_processes": list(cl.get("allowed_processes") or []),
                })
            repos_out.append({
                "repo": slug,
                "group": group_name,
                "contract_exists": True,
                "contract_status": str(cdata.get("contract_status") or "draft"),
                "max_spend_usd": float(cdata.get("max_spend_usd") or 0.0),
                "clauses": clauses_out,
            })

    audit_findings: list[dict[str, Any]] = []
    try:
        audit_report = audit_workspace_contracts(root)
        for f in audit_report.findings:
            audit_findings.append({
                "code": f.code,
                "severity": f.severity,
                "repo": f.repo,
                "target_id": f.target_id,
                "message": f.message,
                "owner_altitude": f.owner_altitude,
            })
    except Exception:
        pass

    gate_requests: list[dict[str, Any]] = []
    gate_db = default_gate_db_path(root)
    if gate_db.is_file():
        try:
            gate_requests = list_requests(gate_db, status="all", readonly=True)
        except Exception:
            gate_requests = []

    return {
        "layout_mode": mode,
        "repos": repos_out,
        "audit_findings": audit_findings,
        "gate_requests": gate_requests,
        "summary": {
            "repos": len(repos_out),
            "active_clauses": active_n,
            "revoked_clauses": revoked_n,
            "draft_clauses": draft_n,
            "pending_gates": sum(1 for r in gate_requests if r.get("status") == "pending"),
        },
    }


def evolution_and_leverage(home: Any) -> dict[str, Any]:
    """Autonomy leverage ratio, lane quota, immune clusters, due reviews, trials, kernel gate."""
    root = _resolve_home(home)
    mode = layout_mode(root)

    from holon.planes.evolution.constitutional_gate import (
        default_kernel_gate_db_path,
        list_mutations,
    )
    from holon.planes.evolution.crystallize import (
        autonomy_leverage_report,
        default_crystallize_db_path,
        list_trials,
    )
    from holon.planes.evolution.scheduler import (
        default_evolution_db_path,
        evaluate_due,
        list_scopes,
    )
    from holon.planes.immune.incidents import (
        default_immune_db_path,
        detect_cross_venture_clusters,
        list_incidents,
    )
    from holon.planes.immune.lane_quota import LaneConfig
    from holon.planes.platform.control_config import load_control_config

    cfg, _errs = load_control_config(root / "holon.toml")
    imm_cfg = cfg["immune"]
    lane_cfg = LaneConfig(
        operational_min_pct=int(imm_cfg["operational_min_pct"]),
        immune_max_pct=int(imm_cfg["immune_max_pct"]),
        evolution_min_pct=int(imm_cfg["evolution_min_pct"]),
    )

    imm_db = default_immune_db_path(root)
    open_incidents: list[dict[str, Any]] = []
    all_incidents: list[dict[str, Any]] = []
    clusters: list[dict[str, Any]] = []
    if imm_db.is_file():
        try:
            open_incidents = list_incidents(imm_db, status="open", readonly=True)
            all_incidents = list_incidents(imm_db, status="all", readonly=True)
            clusters = detect_cross_venture_clusters(imm_db, min_ventures=2, readonly=True)
        except Exception:
            pass

    evo_db = default_evolution_db_path(root)
    due_triggers: list[dict[str, Any]] = []
    scopes: list[dict[str, Any]] = []
    if evo_db.is_file():
        try:
            scopes = list_scopes(evo_db, readonly=True)
            for tr in evaluate_due(evo_db, readonly=True):
                due_triggers.append({
                    "altitude": tr.altitude,
                    "scope_id": tr.scope_id,
                    "reason": tr.reason,
                    "mode": tr.mode,
                    "priority": tr.priority,
                    "bypassed_cooldown": tr.bypassed_cooldown,
                })
        except Exception:
            pass

    crys_db = default_crystallize_db_path(root)
    trials: list[dict[str, Any]] = []
    if crys_db.is_file():
        try:
            trials = list_trials(crys_db, readonly=True)
        except Exception:
            pass

    tel_rows = _load_telemetry_rows_ro(root)
    graduated = [t for t in trials if t.get("status") == "graduated"]
    leverage = autonomy_leverage_report(tel_rows, graduated)

    kg_db = default_kernel_gate_db_path(root)
    mutations: list[dict[str, Any]] = []
    if kg_db.is_file():
        try:
            mutations = list_mutations(kg_db, readonly=True)
        except Exception:
            pass

    return {
        "layout_mode": mode,
        "leverage": leverage,
        "lane_quota": {
            "operational_min_pct": lane_cfg.operational_min_pct,
            "immune_max_pct": lane_cfg.immune_max_pct,
            "evolution_min_pct": lane_cfg.evolution_min_pct,
        },
        "immune": {
            "open_count": len(open_incidents),
            "suppressed_count": sum(1 for i in all_incidents if i.get("status") == "suppressed"),
            "cross_venture_clusters": clusters,
            "incidents": all_incidents[:50],
        },
        "evolution": {
            "scopes_count": len(scopes),
            "due_count": len(due_triggers),
            "due": due_triggers,
            "scopes": scopes[:50],
        },
        "crystallization": {
            "trials": trials,
            "by_status": {
                st: sum(1 for t in trials if t.get("status") == st)
                for st in ("detected", "drafted", "replayed", "shadow", "graduated", "rejected", "rolled_back")
            },
        },
        "kernel_mutations": mutations,
    }


def workspace_health(home: Any) -> dict[str, Any]:
    """Layout mode, per-repo git status, DB shard durability, disk %, janitor, harnesses."""
    root = _resolve_home(home)
    mode = layout_mode(root)
    tp = TopologyPaths(root)
    disk = _disk_stats(root)

    from holon.planes.platform.control_config import load_control_config
    from holon.planes.platform.git_sync import repo_status
    from holon.planes.platform.harnesses import probe_harnesses
    from holon.planes.platform.janitor import scan_workspace

    cfg, _errs = load_control_config(root / "holon.toml")
    max_blob_mb = float(cfg["janitor"]["max_git_blob_mb"])

    repos: list[dict[str, Any]] = []
    if mode == "multi_repo":
        candidates: list[tuple[str, Path]] = []
        if tp.holding.is_dir():
            candidates.append(("holding", tp.holding))
        for grp, base in (("venture", tp.ventures), ("service", tp.services), ("plugin", tp.plugins)):
            if base.is_dir():
                for d in sorted(base.iterdir()):
                    if d.is_dir() and not d.name.startswith("."):
                        candidates.append((grp, d))
        for grp, rdir in candidates:
            st = repo_status(rdir, max_git_blob_mb=max_blob_mb)
            repos.append({
                "group": grp,
                "name": rdir.name,
                "path": str(rdir),
                "is_git": bool(st.get("is_git")),
                "dirty": bool(st.get("dirty")),
                "dirty_count": len(st.get("dirty_files") or []),
                "oversized_blobs": list(st.get("oversized_blobs") or []),
                "secret_hits": list(st.get("secret_hits") or []),
            })

    shards_out: list[dict[str, Any]] = []
    shard_paths: list[Path] = []
    if tp.holding_db.is_file():
        shard_paths.append(tp.holding_db)
    if tp.telemetry_db.is_file():
        shard_paths.append(tp.telemetry_db)
    ventures_db_dir = tp.db_dir / "ventures"
    if ventures_db_dir.is_dir():
        shard_paths.extend(sorted(ventures_db_dir.glob("*.db")))
    if mode != "multi_repo":
        for legacy_name in ("work.db", "memory.db"):
            lp = root / legacy_name
            if lp.is_file():
                shard_paths.append(lp)
    for sp in shard_paths:
        shards_out.append(_read_sqlite_meta(sp))

    janitor_summary: dict[str, Any] = {"total_findings": 0, "by_category": {}, "findings": []}
    if mode == "multi_repo":
        try:
            plan = scan_workspace(root, max_git_blob_mb=max_blob_mb)
            by_cat: dict[str, int] = {}
            for f in plan.findings:
                by_cat[f.category] = by_cat.get(f.category, 0) + 1
            janitor_summary = {
                "total_findings": len(plan.findings),
                "by_category": by_cat,
                "repos_scanned": list(plan.repos_scanned),
            }
        except Exception as exc:
            janitor_summary["error"] = str(exc)

    harnesses_out: list[dict[str, Any]] = []
    try:
        harnesses_out = probe_harnesses(timeout_s=2.0)
    except Exception:
        harnesses_out = []

    return {
        "layout_mode": mode,
        "home": str(root),
        "disk": disk,
        "repos": repos,
        "shards": shards_out,
        "janitor": janitor_summary,
        "harnesses": harnesses_out,
    }


__all__ = [
    "board_overview",
    "evolution_and_leverage",
    "objectives_and_gaps",
    "permits_overview",
    "workspace_health",
]
