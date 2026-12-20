"""L2 telemetry/delta collector for `holon brief` v2 (Sprint 6, Task 6.1).

Layer: L2 (`holon.execution.brief_context`). `holon.capabilities.brief` is L1 and may
not import `execution`, so every live-state read the altitude templates need — run
stats, ProcessReports, DeptQA, dept lint, roster, automations, pending Chair items,
evolution counters, scoped memory, git freshness — is assembled HERE and handed to
`compile_brief_v2` as a plain `ctx` dict. Every collector is best-effort: a missing
shard, table or repo degrades to an empty value and the brief says `N/A`, never a
fabricated number and never a crash on an empty/v2-only home.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import tomllib
from pathlib import Path
from typing import Any

from holon.core.topology import TopologyPaths


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def _scope_label(slug: str | None, tp: TopologyPaths) -> str:
    """`venture:<slug>` / `service:<slug>` / `plugin:<slug>` / `holding` for shard routing."""
    if not slug:
        return "holding"
    if (tp.ventures / slug).is_dir():
        return f"venture:{slug}"
    if (tp.services / slug).is_dir():
        return f"service:{slug}"
    if (tp.plugins / slug).is_dir():
        return f"plugin:{slug}"
    return f"venture:{slug}"


def _repo_root(tp: TopologyPaths, slug: str | None) -> Path | None:
    if not slug:
        return tp.holding if tp.holding.is_dir() else None
    for cand in (tp.ventures / slug, tp.services / slug, tp.plugins / slug):
        if cand.is_dir():
            return cand
    return None


def _shard_conn(home: Path, scope_label: str):
    """One read-only shard connection for `scope_label`, or None."""
    from holon.core.shards import ShardRouter
    router = ShardRouter(home)
    if scope_label.startswith("venture:"):
        return router.venture_db(scope_label.split(":", 1)[1], readonly=True)
    if scope_label.startswith("service:"):
        return router.service_db(scope_label.split(":", 1)[1], readonly=True)
    return router.holding_db(readonly=True)


def _roster(conn, dept_slug: str | None) -> list[dict]:
    """Employees of one department via the `api_employees` view (fallback: raw join)."""
    if conn is None:
        return []
    try:
        rows = conn.execute(
            "SELECT id, name, title, department, status, driver, roles FROM api_employees"
        ).fetchall()
    except sqlite3.Error:
        try:
            rows = conn.execute(
                "SELECT e.id, e.name, e.title, d.slug, e.status, e.driver, e.roles "
                "FROM employees e JOIN departments d ON d.id = e.dept_id"
            ).fetchall()
        except sqlite3.Error:
            return []
    out = []
    for r in rows:
        dept = str(r[3] or "")
        if dept_slug and dept != dept_slug:
            continue
        out.append({
            "id": str(r[0]), "name": str(r[1] or ""), "title": str(r[2] or ""),
            "department": dept, "status": str(r[4] or ""),
            "driver": str(r[5] or ""), "roles": str(r[6] or ""),
        })
    return out


def _automations(conn, dept_slug: str | None) -> list[dict]:
    """Adopted automations + schedules on one shard, dept-filtered, for the anti-dup shield."""
    if conn is None:
        return []
    out: list[dict] = []
    try:
        dept_slug_of = {str(r[0]): str(r[1] or "") for r in conn.execute(
            "SELECT id, slug FROM departments")}
    except sqlite3.Error:
        dept_slug_of = {}
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(adopted_automations)")}
        has_dept = "dept_id" in cols
        sel = "unit, purpose, cadence" + (", dept_id" if has_dept else "")
        for row in conn.execute(f"SELECT {sel} FROM adopted_automations LIMIT 100"):
            if dept_slug and has_dept and dept_slug_of.get(str(row[3] or ""), "") != dept_slug:
                continue
            out.append({"kind": "automation", "unit": str(row[0] or ""),
                        "purpose": str(row[1] or ""), "cadence": str(row[2] or "")})
    except sqlite3.Error:
        pass
    try:
        emp_slug = {str(r[0]): str(r[1] or "") for r in conn.execute(
            "SELECT e.id, d.slug FROM employees e JOIN departments d ON d.id = e.dept_id")}
        for r in conn.execute("SELECT name, cron, employee_id, enabled FROM schedules LIMIT 100"):
            if dept_slug and emp_slug.get(str(r[2] or ""), "") != dept_slug:
                continue
            out.append({"kind": "schedule", "unit": str(r[0] or ""),
                        "purpose": f"cron={r[1]} emp={r[2]}", "cadence": str(r[3] or "")})
    except sqlite3.Error:
        pass
    return out


def _git_freshness(repo: Path | None) -> dict[str, Any]:
    if repo is None or not (repo / ".git").exists():
        return {"dirty": None, "last_commit": ""}
    st = _safe(lambda: subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain"],
        capture_output=True, text=True, timeout=10).stdout, "")
    dirty = len([ln for ln in str(st).splitlines() if ln.strip()])
    last = _safe(lambda: subprocess.run(
        ["git", "-C", str(repo), "log", "-1", "--format=%cI"],
        capture_output=True, text=True, timeout=10).stdout.strip())
    return {"dirty": dirty, "last_commit": last or ""}


def _contract_items(repo: Path | None) -> dict[str, Any]:
    """Draft/active EA clauses + contract status from `external_actions.contract.toml`."""
    out = {"contract_status": "", "clauses": [], "draft_clauses": 0, "active_clauses": 0}
    fp = (repo / "external_actions.contract.toml") if repo else None
    if not fp or not fp.is_file():
        return out
    try:
        data = tomllib.loads(fp.read_text(encoding="utf-8"))
    except Exception:
        return out
    out["contract_status"] = str(data.get("contract_status") or "")
    for c in data.get("clauses") or []:
        if isinstance(c, dict):
            st = str(c.get("status") or "draft")
            out["clauses"].append({"id": str(c.get("id") or ""), "status": st,
                                   "name": str(c.get("name") or "")})
            if st == "draft":
                out["draft_clauses"] += 1
            elif st == "active":
                out["active_clauses"] += 1
    return out


def _pending_objectives(graph) -> list[dict]:
    """Draft/proposed `OB-*` graph nodes — the Chair's queue, never auto-promoted."""
    out = []
    for n in sorted(graph.entities.values(), key=lambda x: x.qid):
        if n.kind == "objective" and str(getattr(n, "state", "")) in ("draft", "proposed"):
            out.append({"qid": n.qid, "title": n.title, "state": n.state})
    return out[:20]


def _evolution_counters(home: Path, slug: str | None, process_id: str | None) -> dict[str, Any]:
    """N-ops evolution scope counters relevant to this brief's scope."""
    try:
        from holon.planes.evolution import intake as evo_intake
        status = evo_intake.intake_status(home)
    except Exception:
        return {"config": {}, "scopes": []}
    scopes = status.get("scopes") or []
    needles = [s for s in (slug, process_id) if s]
    matched = [s for s in scopes
               if any(nd in str(s.get("scope_id", "")) + str(s.get("scope_key", "")) for nd in needles)]
    return {"config": status.get("evolution_config") or {},
            "dispatch_today": status.get("dispatch_today") or {},
            "scopes": matched[:10]}


def _memory_lessons(home: Path, scope_label: str, query: str, limit: int = 6) -> list[dict]:
    """Scoped memory hits (`dept:<slug>`, `emp:*`) via the scope's own memory.db, read-only."""
    try:
        from holon.capabilities.memory import Memory
        from holon.core.shards import ShardRouter
        slug = scope_label.split(":", 1)[1] if ":" in scope_label else scope_label
        conn = ShardRouter(home).memory_db(slug, readonly=True)
        try:
            mem = Memory(conn)
            scopes = [f"dept:{slug}"] + ([f"emp:{slug}:{query}"] if query else [])
            hits = mem.search(query or slug, scopes=scopes, kinds=["lesson", "constraint"],
                              limit=limit)
            return [{"scope": h.get("scope", ""), "kind": h.get("kind", ""),
                     "content": str(h.get("content", ""))[:240]} for h in hits]
        finally:
            conn.close()
    except Exception:
        return []


def collect_brief_context(home: Path | str, *, altitude: str, scope_label: str,
                          dept_slug: str | None = None, process_id: str | None = None,
                          graph=None, gap_report=None) -> dict[str, Any]:
    """Assemble every L2/L3 read the brief v2 templates render. Read-only, best-effort."""
    home_p = Path(home)
    tp = TopologyPaths(home_p)
    slug = dept_slug
    ctx: dict[str, Any] = {"scope_label": scope_label, "dept_slug": slug}

    # Federated graph + gap report (shared with brief.py when provided).
    if graph is None:
        try:
            from holon.graph import loader as graph_loader, validator as graph_validator
            graph = graph_loader.load_workspace_graph(home_p, venture=slug)
            gap_report = graph_validator.validate_workspace(graph)
        except Exception:
            graph, gap_report = None, None
    ctx["graph"] = graph
    ctx["gap_report"] = gap_report

    # Process telemetry: run stats + full dept process matrix + DeptQA.
    stats = _safe(lambda: __import__("holon.execution.process_report", fromlist=["x"])
                  .run_stats_for_scope(home_p, scope_label), {})
    ctx["run_stats"] = stats or {}
    if graph is not None:
        try:
            from holon.execution import process_report as pr
            ns = None
            if slug:
                for n_ in graph.repos:
                    if n_.endswith(f":{slug}") or n_ == slug:
                        ns = n_
                        break
            ctx["dept_report"] = pr.build_dept_report(
                graph, scope_label, ns=ns, run_stats=ctx["run_stats"], report=gap_report)
        except Exception:
            ctx["dept_report"] = {}
        try:
            from holon.graph import qa_auditor
            ctx["dept_qa"] = qa_auditor.build_dept_qa(graph, gap_report) if gap_report else {}
        except Exception:
            ctx["dept_qa"] = {}
    else:
        ctx["dept_report"] = {}
        ctx["dept_qa"] = {}

    # Dept lint (repo-file rules + live runtime snapshot) — the E/W counts and
    # missing-process/orphan findings the templates quote.
    try:
        from holon.integrity import dept_lint
        snap = dept_lint.build_runtime_snapshot(home_p, scope_label)
        ctx["runtime_snapshot"] = snap
        lint_scope = f"dept:{slug}" if slug else "holding"
        ctx["lint"] = dept_lint.lint_scope(home_p, lint_scope, runtime_snapshot=snap)
    except Exception:
        ctx["lint"] = {}
        ctx["runtime_snapshot"] = {}

    # Shard-local reads: roster + adopted automations/schedules.
    conn = _safe(lambda: _shard_conn(home_p, scope_label))
    try:
        ctx["roster"] = _roster(conn, slug)
        ctx["automations"] = _automations(conn, slug)
    finally:
        _safe(lambda: conn.close() if conn else None)

    # Anti-duplicate-script inventory extras beyond the L1 file scan.
    ctx["automations_count"] = len(ctx.get("automations") or [])

    # Pending Chair items + contract posture.
    repo = _repo_root(tp, slug)
    ctx["pending_objectives"] = _pending_objectives(graph) if graph is not None else []
    ctx["contract"] = _contract_items(repo)
    ctx["git"] = _git_freshness(repo)
    if altitude == "ceo":
        repos = []
        for label, root_ in sorted(tp.all_repos().items()):
            g = _git_freshness(root_)
            c = _contract_items(root_)
            repos.append({"scope": label, "dirty": g["dirty"], "last_commit": g["last_commit"],
                          "contract_status": c["contract_status"],
                          "draft_clauses": c["draft_clauses"], "active_clauses": c["active_clauses"]})
        ctx["repos"] = repos

    # The guardrail wall's deny list for this altitude — injected, never re-declared in L1.
    try:
        from holon.execution.policy import denied_write_globs
        ctx["denied_write_globs"] = denied_write_globs(altitude)
    except Exception:
        ctx["denied_write_globs"] = []

    # N-ops evolution counters scoped to this brief.
    ctx["evolution"] = _evolution_counters(home_p, slug, process_id)

    # CEO altitude: a per-scope rollup so the cross-dept table is real data, not N/A.
    ctx["dept_reports"] = {}
    if altitude == "ceo" and graph is not None:
        try:
            from holon.execution import process_report as pr
            for label, root_ in sorted(tp.all_repos().items()):
                if ":" not in label:
                    continue
                role_, slug_ = label.split(":", 1)
                if role_ not in ("venture", "service", "plugin"):
                    continue
                st = _safe(lambda l=label: pr.run_stats_for_scope(home_p, l), {})
                ns_ = next((n_ for n_ in graph.repos
                            if n_.endswith(f":{slug_}") or n_ == slug_), None)
                ctx["dept_reports"][label] = pr.build_dept_report(
                    graph, label, ns=ns_, run_stats=st or {}, report=gap_report)
        except Exception:
            ctx["dept_reports"] = {}

    # Scoped memory lessons for employee/hod briefs.
    if altitude in ("employee", "hod"):
        query = process_id or (slug or "")
        ctx["memory"] = _memory_lessons(home_p, scope_label, query)
    else:
        ctx["memory"] = []

    return ctx


__all__ = ["collect_brief_context"]
