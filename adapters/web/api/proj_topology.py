"""Topology/estate projections for `/api/v1/*` (Sprint 8 split).

`topology`, `topology_scope`, `estate_kpis`, and the shared federated
`graph_report` — everything that answers "what does the estate look like".
Read-only by contract; results ride the `_shared` TTL cache.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from holon.core.topology import TopologyPaths, layout_mode, load_registry
from adapters.web.api._shared import _cached, _connect_ro, _rows, shard_dbs


def _repo_for_scope(tp: TopologyPaths, scope: str) -> Path | None:
    if scope == "holding":
        return tp.holding
    kind, _, slug = scope.partition(":")
    if kind == "venture":
        return tp.venture(slug)
    if kind == "service":
        return tp.service(slug)
    if kind == "plugin":
        return tp.plugin(slug)
    return None


def _scope_list(home: Path) -> list[str]:
    """holding + every registered venture/service/plugin scope label."""
    scopes = ["holding"]
    try:
        reg = load_registry(home)
        scopes += [f"venture:{s}" for s in reg.members("ventures")]
        scopes += [f"service:{s}" for s in reg.members("services")]
        scopes += [f"plugin:{s}" for s in reg.members("plugins")]
    except Exception:
        tp = TopologyPaths(home)
        if tp.ventures.is_dir():
            scopes += [f"venture:{d.name}" for d in sorted(tp.ventures.iterdir()) if d.is_dir()]
        if tp.services.is_dir():
            scopes += [f"service:{d.name}" for d in sorted(tp.services.iterdir()) if d.is_dir()]
        if tp.plugins.is_dir():
            scopes += [f"plugin:{d.name}" for d in sorted(tp.plugins.iterdir()) if d.is_dir()]
    return scopes


def _ns_for_scope(graph, scope: str) -> str | None:
    """Graph repo namespace for a scope label (`venture:oss-growth` → the
    `graph.repos` entry ending `:oss-growth`; `holding` → `holding`)."""
    slug = scope.split(":", 1)[1] if ":" in scope else scope
    for n_ in getattr(graph, "repos", []) or []:
        if scope == "holding" and n_ == "holding":
            return n_
        if n_.endswith(f":{slug}") or n_ == slug:
            return n_
    return None


def graph_report(home: Path, *, ttl: float = 60.0):
    """(WorkspaceGraph, GapReport) — the federated graph + 5-check validator,
    loaded ONCE per TTL and shared by objectives/evolution/topology reads
    (each used to pay its own full estate scan)."""
    def _build():
        from holon.graph import loader as graph_loader, validator as graph_validator
        graph = graph_loader.load_workspace_graph(home)
        return graph, graph_validator.validate_workspace(graph)
    return _cached("graph_report", ttl, _build)


def estate_kpis(home: Path) -> dict:
    """Cross-shard run telemetry — aggregated through
    `holon.execution.process_report.run_rollup`/`drifted_processes`, the SAME
    canonical helpers `brief`, `dept report` and `process report` use, so every
    surface reports identical `total_runs`/`success_rate`/
    `deterministic_ratio`/`mode_drift_count` (Sprint 8 Task 8.1)."""
    def _build() -> dict:
        from holon.execution import process_report as pr
        active_pr = 0
        total_runs = 0
        succeeded = 0
        deterministic = 0
        per_scope_stats: dict[str, dict] = {}
        scopes: list[str] = []
        for scope, db_path in shard_dbs(home):
            conn = _connect_ro(db_path)
            if conn is None:
                continue
            try:
                active_pr += len(_rows(conn,
                    "SELECT id FROM tasks WHERE task_class='process'"
                    " AND status IN ('open','ready','claimed','needs_input')"))
                stats = pr.load_run_stats(conn)
            finally:
                conn.close()
            per_scope_stats[scope] = stats
            scopes.append(scope)
            roll = pr.run_rollup(stats)
            total_runs += roll["total_runs"]
            succeeded += roll["succeeded"]
            deterministic += roll["deterministic_runs"]
        mode_drift = 0
        try:
            graph, _report = graph_report(home)
            for scope in scopes:
                ns = _ns_for_scope(graph, scope)
                if ns is None:
                    continue
                mode_drift += len(pr.drifted_processes(
                    graph, per_scope_stats.get(scope), ns=ns))
        except Exception:
            mode_drift = 0
        try:
            from holon.planes.platform.control_config import load_control_config
            cfg, _ = load_control_config(home / "holon.toml")
            evo = cfg.get("evolution") or {}
            auto_agentic = bool(evo.get("auto_dispatch_agentic_evo"))
            cap_dept = int(evo.get("max_agentic_evo_per_day_dept") or 0)
            cap_ceo = int(evo.get("max_agentic_evo_per_day_ceo") or 0)
        except Exception:
            auto_agentic, cap_dept, cap_ceo = False, 0, 0
        return {
            "active_processes": active_pr,
            "total_runs": total_runs,
            "success_rate": round(succeeded / total_runs, 4) if total_runs else None,
            "deterministic_ratio": round(deterministic / total_runs, 4) if total_runs else None,
            "mode_drift_count": mode_drift,
            "auto_dispatch_agentic_evo": auto_agentic,
            "agentic_evo_cap": {"dept_per_day": cap_dept, "ceo_per_day": cap_ceo},
        }
    return _cached("kpis", 10.0, _build)


# ── topology ─────────────────────────────────────────────────────────────────

def topology(home: Path) -> dict:
    """Per-repo health rows across the estate (workspace_health + shard stats)."""
    def _build() -> dict:
        from holon.ux import exec_views
        health_doc = exec_views.workspace_health(home)
        lint_doc = _lint_all_cached(home)
        lint_by_scope = {r.get("scope"): r for r in lint_doc.get("scopes") or []}
        # Federated graph (TTL-shared with objectives/evolution/estate_kpis) —
        # needed for canonical per-scope mode-drift counts.
        graph = None
        try:
            graph, _report = graph_report(home)
        except Exception:
            graph = None
        rows = []
        tp = TopologyPaths(home)
        for repo in health_doc.get("repos") or []:
            scope = {"venture": "venture", "service": "service",
                     "plugin": "plugin"}.get(repo.get("group"), "holding")
            scope = scope if repo.get("group") == "holding" else f"{repo.get('group')}:{repo.get('name')}"
            shard_stats = _shard_stats_for(home, scope, graph=graph)
            lint_row = lint_by_scope.get(scope) or lint_by_scope.get(f"dept:{repo.get('name')}") or {}
            counts = lint_row.get("counts") or {}
            rows.append({
                "scope": scope, "group": repo.get("group"), "name": repo.get("name"),
                "path": repo.get("path"), "is_git": repo.get("is_git"),
                "dirty": repo.get("dirty"), "dirty_count": repo.get("dirty_count"),
                "shard": shard_stats,
                "lint": {"errors": counts.get("errors", 0),
                         "warnings": counts.get("warnings", 0)},
            })
        # holding row even when workspace_health omits it
        if not any(r["scope"] == "holding" for r in rows):
            rows.insert(0, {"scope": "holding", "group": "holding", "name": "holding",
                            "path": str(tp.holding), "is_git": True, "dirty": None,
                            "dirty_count": 0, "shard": _shard_stats_for(home, "holding", graph=graph),
                            "lint": {"errors": 0, "warnings": 0}})
        return {
            "as_of": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "layout_mode": health_doc.get("layout_mode"),
            "disk": health_doc.get("disk"),
            "janitor": health_doc.get("janitor"),
            "harnesses": health_doc.get("harnesses"),
            "repos": rows,
        }
    return _cached("topology", 60.0, _build)


def _lint_all_cached(home: Path) -> dict:
    def _build() -> dict:
        from holon.integrity import dept_lint
        try:
            return dept_lint.lint_all(home)
        except Exception as exc:
            return {"scopes": [], "error": str(exc)}
    return _cached("lint_all", 60.0, _build)


def _shard_stats_for(home: Path, scope: str, graph=None) -> dict:
    """Run telemetry for one scope's shard DB — via the canonical
    `process_report.scope_run_rollup`/`drifted_processes` helpers so the
    topology row agrees exactly with `brief`/`dept report`/`process report`
    (Sprint 8 Task 8.1)."""
    from holon.execution import process_report as pr
    db_map = dict(shard_dbs(home))
    db_path = db_map.get(scope)
    if db_path is None:
        return {"db": None, "runs": 0}
    if not db_path.is_file():
        # A repo-only plugin (or any scope whose shard was never opened) has no
        # DB yet — that is a fact to report, not an unreadable database.
        return {"db": None, "runs": 0, "state": "no_shard_db"}
    conn = _connect_ro(db_path)
    if conn is None:
        return {"db": str(db_path), "runs": 0, "error": "unreadable"}
    try:
        size = db_path.stat().st_size if db_path.is_file() else 0
        stats = pr.load_run_stats(conn)
        roll = pr.run_rollup(stats)
        procs = _rows(conn,
            "SELECT count(*) AS total,"
            " coalesce(sum(status IN ('open','ready','claimed','needs_input')),0) AS active"
            " FROM tasks WHERE task_class='process'")
        p = procs[0] if procs else {}
        drift_n = 0
        if graph is not None:
            ns = _ns_for_scope(graph, scope)
            if ns is not None:
                drift_n = len(pr.drifted_processes(graph, stats, ns=ns))
        return {
            "db": str(db_path), "db_bytes": size,
            "runs": roll["total_runs"],
            "succeeded": roll["succeeded"],
            "success_rate": roll["success_rate"],
            "deterministic_ratio": roll["deterministic_ratio"],
            "processes_total": int(p.get("total") or 0),
            "processes_active": int(p.get("active") or 0),
            "mode_drift": drift_n,
        }
    finally:
        conn.close()


def topology_scope(home: Path, scope: str) -> dict | None:
    """Drill-down: live hod brief + process cards + lint findings + roster."""
    if scope not in _scope_list(home):
        return None
    slug = scope.split(":", 1)[1] if ":" in scope else scope

    def _build() -> dict:
        out: dict[str, Any] = {"scope": scope, "slug": slug}
        # Live brief (the same compiler `holon brief` and `holon enter` use).
        try:
            from holon.capabilities.brief import compile_brief_v2
            from holon.execution.brief_context import collect_brief_context
            dept = slug if scope != "holding" else None
            ctx = collect_brief_context(home, altitude="hod",
                                        scope_label=scope, dept_slug=dept or None)
            out["brief"] = compile_brief_v2(
                home, altitude="hod", dept=dept, scope=scope, ctx=ctx)
        except Exception as exc:
            out["brief"] = {"error": f"{type(exc).__name__}: {exc}"}
        # Dept lint findings for this scope. `plugin:` scopes lint under their
        # own label (scope_root resolves them directly); venture/service keep
        # the historical `dept:<slug>` spelling their findings were namespaced with.
        try:
            from holon.integrity import dept_lint
            lint_scope_key = (scope if scope == "holding" or scope.startswith("plugin:")
                              else f"dept:{slug}")
            out["lint"] = dept_lint.lint_scope(home, lint_scope_key)
        except Exception as exc:
            out["lint"] = {"error": str(exc), "findings": []}
        # Process report cards from the federated graph + run stats.
        try:
            from holon.graph import loader as graph_loader
            from holon.execution import process_report as pr
            graph = graph_loader.load_workspace_graph(home, venture=slug or None)
            stats = pr.run_stats_for_scope(home, scope)
            ns = None
            for n_ in graph.repos:
                if n_.endswith(f":{slug}") or n_ == slug or (scope == "holding" and n_ == "holding"):
                    ns = n_
                    break
            out["processes"] = [r.to_dict() for r in
                                pr.scope_process_reports(graph, scope, ns=ns,
                                                         run_stats=stats)]
        except Exception as exc:
            out["processes"] = []
            out["processes_error"] = str(exc)
        # Employee roster from the shard DB.
        conn = _connect_ro(dict(shard_dbs(home)).get(scope, Path("/nonexistent")))
        if conn is not None:
            try:
                out["roster"] = _rows(conn,
                    "SELECT e.id, e.name, e.title, e.status, e.driver, d.slug AS dept"
                    " FROM employees e LEFT JOIN departments d ON d.id=e.dept_id"
                    " ORDER BY e.status, e.name")
            finally:
                conn.close()
        return out
    return _cached(f"scope:{scope}", 45.0, _build)
