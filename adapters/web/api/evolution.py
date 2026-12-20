"""`/api/v1/evolution` projection (Sprint 7 Task 7.2).

N-ops counters, crystallization/mode-drift candidates, missing-process
proposals, CEO kernel mutations, guardrail breaches, janitor summary and the
latest approval-triage manifest — all read-only, all in-process.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from holon.ux import alerts as ux_alerts

from .projections import _cached, _connect_ro, _rows, graph_report, shard_dbs


def _latest_triage_manifest(home: Path) -> dict | None:
    """Newest `var/reports/triage/approval-triage-*.json` summary."""
    tdir = Path(home) / "var" / "reports" / "triage"
    if not tdir.is_dir():
        return None
    files = sorted(tdir.glob("approval-triage-*.json"))
    if not files:
        return None
    try:
        doc = json.loads(files[-1].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"path": str(files[-1]), "error": "unreadable"}
    summary = doc.get("summary") or doc.get("totals") or {}
    # Real manifest shape: {evaluated_at, total_starved, totals:{class:n},
    # scopes:[{scope,total,counts,categories,db}]} — tolerate the older flat
    # summary/by_class shape too.
    by_class = doc.get("by_class") or doc.get("classes")
    if not by_class and isinstance(doc.get("scopes"), list):
        by_class = {str(s.get("scope")): s.get("counts") or {}
                    for s in doc["scopes"] if isinstance(s, dict)}
    return {
        "path": str(files[-1]),
        "generated_at": (doc.get("generated_at") or doc.get("evaluated_at")
                         or doc.get("at")),
        "summary": summary,
        "by_class": by_class or {},
        "total_items": (doc.get("total") or doc.get("total_starved")
                        or doc.get("total_items") or summary.get("total")),
    }


def _evo_counters(home: Path) -> dict:
    """Per-scope N-ops counters from shard `settings` + configured thresholds."""
    try:
        from holon.planes.platform.control_config import load_control_config
        cfg, errs = load_control_config(home / "holon.toml")
        evo = cfg.get("evolution") or {}
    except Exception:
        evo, errs = {}, []
    thresholds = {
        "emp": int(evo.get("emp_every_ops") or evo.get("emp_ops_n") or 10),
        "hod": int(evo.get("hod_every_ops") or evo.get("hod_ops_n") or 25),
        "ceo": int(evo.get("ceo_every_ops") or evo.get("ceo_ops_n") or 50),
    }
    # N-ops counters live in `evolution_ledger` — written by the evolution
    # scheduler into the holding shard (venture shards don't carry the table).
    scopes_out = []
    for scope, db_path in shard_dbs(home):
        conn = _connect_ro(db_path)
        if conn is None:
            continue
        try:
            rows = _rows(conn,
                "SELECT altitude, scope_id, total_ops, ops_since_review,"
                " reviews_completed, consecutive_failures, last_op_at"
                " FROM evolution_ledger")
        except Exception:
            rows = []
        finally:
            conn.close()
        if not rows:
            continue
        counters = {}
        for r in rows:
            alt = str(r["altitude"])
            counters[alt] = {
                "scope_id": r["scope_id"],
                "total_ops": r["total_ops"],
                "ops_since_review": r["ops_since_review"],
                "reviews_completed": r["reviews_completed"],
                "consecutive_failures": r["consecutive_failures"],
                "last_op_at": r["last_op_at"],
            }
        scopes_out.append({"scope": scope, "counters": counters})
    return {
        "thresholds": thresholds,
        "auto_dispatch_agentic_evo": bool(evo.get("auto_dispatch_agentic_evo")),
        "max_agentic_evo_per_day_dept": int(evo.get("max_agentic_evo_per_day_dept") or 0),
        "max_agentic_evo_per_day_ceo": int(evo.get("max_agentic_evo_per_day_ceo") or 0),
        "scopes": scopes_out,
        "config_errors": errs,
    }


def _crystallization(home: Path) -> dict:
    """Mode-drift + crystallization candidates from the graph validator."""
    def _build() -> dict:
        try:
            from holon.graph import qa_auditor
            graph, report = graph_report(home, ttl=45.0)
            by_code = report.findings_by_code()
            drift = [f.to_dict() for f in by_code.get("GAP_CRYSTALLIZE", [])]
            return {
                "mode_drift": drift,
                "crystallize_candidates": drift,
                "telemetry": {k: (v.to_dict() if hasattr(v, "to_dict") else v)
                              for k, v in (report.telemetry or {}).items()},
            }
        except Exception as exc:
            return {"error": f"{type(exc).__name__}: {exc}",
                    "mode_drift": [], "crystallize_candidates": []}
    return _cached("evo_crystallize", 45.0, _build)


def _missing_process_proposals(home: Path) -> dict:
    """DeptQA `missing_process_proposals` grouped by scope — ONE federated
    graph load + ONE validation for the whole estate (per-scope reloads made
    this endpoint the slowest read on the bus)."""
    out = []
    try:
        from holon.graph import qa_auditor
        graph, report = graph_report(home, ttl=45.0)
        qa = qa_auditor.build_dept_qa(graph, report)
        for p in (qa.get("missing_process_proposals") or [])[:200]:
            repo = str(p.get("repo") or p.get("ns") or "holding") \
                if isinstance(p, dict) else "holding"
            scope = repo if ":" in repo else ("holding" if repo == "holding"
                                               else f"venture:{repo}")
            out.append({"scope": scope, "proposal": p})
    except Exception:
        pass
    reports_dir = Path(home) / "var" / "reports"
    intake_briefs = sorted(reports_dir.glob("**/intake-*.json"))[-10:] \
        if reports_dir.is_dir() else []
    return {"proposals": out[:100], "count": len(out),
            "intake_reports": [str(p) for p in intake_briefs]}


def _guardrail_breaches(home: Path) -> dict:
    items = [a for a in ux_alerts.collect_alerts(home, limit=400)
             if a.category == "guardrail_breach"]
    breaches = []
    for a in items[:50]:
        entry = a.as_dict()
        # Safe read-only patch preview: list quarantined files for the session.
        sid = str(a.action_target or "")
        qdir = Path(home) / "var" / "sessions" / sid / "quarantine"
        preview = []
        if qdir.is_dir():
            preview = [str(p.relative_to(qdir)) for p in qdir.rglob("*") if p.is_file()][:50]
        entry["quarantine_files"] = preview
        breaches.append(entry)
    return {"count": len(items), "breaches": breaches}


def _janitor_summary(home: Path) -> dict:
    try:
        from holon.ux import exec_views
        doc = exec_views.workspace_health(home)
        return doc.get("janitor") or {}
    except Exception as exc:
        return {"error": str(exc)}


def _kernel_mutations(home: Path) -> dict:
    """CEO kernel worktree state + constitutional-gate results (read-only)."""
    out: dict[str, Any] = {}
    evo_dir = Path(home) / "evo"
    if evo_dir.is_dir():
        worktrees = [d.name for d in evo_dir.iterdir() if d.is_dir()]
        out["kernel_worktrees"] = worktrees[:20]
    gate_dir = Path(home) / "var" / "reports" / "constitutional-gate"
    if gate_dir.is_dir():
        out["gate_reports"] = sorted(p.name for p in gate_dir.glob("*.json"))[-10:]
    return out


def evolution(home: Path) -> dict:
    """The full evolution/QA/safety projection."""
    def _build() -> dict:
        try:
            from holon.planes.evolution import intake as evo_intake
            status = evo_intake.intake_status(home)
        except Exception as exc:
            status = {"error": f"{type(exc).__name__}: {exc}"}
        return {
            "as_of": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "intake_status": status,
            "nops": _evo_counters(home),
            "crystallization": _crystallization(home),
            "missing_process_proposals": _missing_process_proposals(home),
            "guardrail_breaches": _guardrail_breaches(home),
            "janitor": _janitor_summary(home),
            "kernel_mutations": _kernel_mutations(home),
            "approval_triage": _latest_triage_manifest(home),
        }
    return _cached("evolution", 60.0, _build)
