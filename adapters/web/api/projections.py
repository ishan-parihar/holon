"""In-process read projections for `/api/v1/*` (Sprint 7 Task 7.2).

Every function is a pure read: shard DBs open `mode=ro`, the graph loader and
`dept_lint` are read-only by contract, and `compile_brief_v2` assembles its L2
context through `brief_context.collect_brief_context` (also read-only). No
`subprocess.run("holon ...")` appears on any GET path — the old console paid a
CLI spawn per pane; these pay a SQLite query.

Results are TTL-cached per endpoint so the SSE `pulse` tick and a dashboard
refresh share one estate scan instead of N.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from holon.core.topology import TopologyPaths, layout_mode, load_registry
from holon.ux import alerts as ux_alerts

_CACHE: dict[str, tuple[float, Any]] = {}
_CACHE_LOCK = threading.Lock()
_INFLIGHT: dict[str, Any] = {}


def _refresh_async(key: str, ttl_s: float, fn, gate) -> None:
    """Daemon-thread stale-while-revalidate recompute (dies with the process,
    so server shutdown needs no explicit join)."""
    def _run() -> None:
        try:
            value = fn()
            with _CACHE_LOCK:
                _CACHE[key] = (time.time() + ttl_s, value)
        except Exception:
            pass  # keep serving stale; the next request retries the refresh
        finally:
            with _CACHE_LOCK:
                _INFLIGHT.pop(key, None)
            gate.set()
    threading.Thread(target=_run, daemon=True, name=f"holon-cache-{key}").start()


def _cached(key: str, ttl_s: float, fn):
    """TTL cache with single-flight + stale-while-revalidate.

    Cold misses compute synchronously under a per-key gate (concurrent tabs
    share one 15-25s estate scan). Once a value exists, TTL expiry returns the
    stale value immediately and refreshes in a daemon thread — the Sprint-7
    cold-scan latency (janitor sweep ~18s) is paid once at boot warm-up, never
    on a request path."""
    now_t = time.time()
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit is not None and now_t < hit[0]:
            return hit[1]
        gate = _INFLIGHT.get(key)
        if gate is None:
            gate = threading.Event()
            _INFLIGHT[key] = gate
            owner = True
        else:
            owner = False
        if hit is not None:
            # Expired but present: serve stale, refresh in background.
            if owner:
                _refresh_async(key, ttl_s, fn, gate)
            return hit[1]
    if not owner:
        gate.wait(timeout=120)
        with _CACHE_LOCK:
            hit = _CACHE.get(key)
            if hit is not None:
                return hit[1]
        return fn()  # compute died — fall through and retry ourselves
    try:
        value = fn()
        with _CACHE_LOCK:
            _CACHE[key] = (now_t + ttl_s, value)
            while len(_CACHE) > 128:
                oldest = min(_CACHE, key=lambda kk: _CACHE[kk][0])
                del _CACHE[oldest]
        return value
    finally:
        with _CACHE_LOCK:
            _INFLIGHT.pop(key, None)
        gate.set()


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def _connect_ro(db_path: Path) -> sqlite3.Connection | None:
    if not db_path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True,
                               timeout=10)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error:
        return None


def shard_dbs(home: Path) -> list[tuple[str, Path]]:
    return ux_alerts.iter_shard_dbs(home)


def _rows(conn: sqlite3.Connection, sql: str, args=()) -> list[dict]:
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    except sqlite3.Error:
        return []


def _repo_for_scope(tp: TopologyPaths, scope: str) -> Path | None:
    if scope == "holding":
        return tp.holding
    kind, _, slug = scope.partition(":")
    if kind == "venture":
        return tp.venture(slug)
    if kind == "service":
        return tp.service(slug)
    return None


def _scope_list(home: Path) -> list[str]:
    """holding + every registered venture/service scope label."""
    scopes = ["holding"]
    try:
        reg = load_registry(home)
        scopes += [f"venture:{s}" for s in reg.members("ventures")]
        scopes += [f"service:{s}" for s in reg.members("services")]
    except Exception:
        tp = TopologyPaths(home)
        if tp.ventures.is_dir():
            scopes += [f"venture:{d.name}" for d in sorted(tp.ventures.iterdir()) if d.is_dir()]
        if tp.services.is_dir():
            scopes += [f"service:{d.name}" for d in sorted(tp.services.iterdir()) if d.is_dir()]
    return scopes


# ── health ───────────────────────────────────────────────────────────────────

def health(home: Path) -> dict:
    """Minimal liveness — NO org data (the one unauthenticated route)."""
    return {"ok": True, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


# ── deck ─────────────────────────────────────────────────────────────────────

def deck(home: Path) -> dict:
    """Command Deck: pulse + needs-judgment counts + estate KPIs + alerts + runs."""
    def _build() -> dict:
        items = ux_alerts.collect_alerts(home, limit=50)
        counts: dict[str, int] = {}
        for a in items:
            if a.requires_chair:
                counts[a.category] = counts.get(a.category, 0) + 1
        kpis = estate_kpis(home)
        recent = recent_runs(home, limit=10)
        pulse = _pulse_cached(home)
        return {
            "as_of": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "pulse": pulse,
            "needs_judgment": {
                "draft_objectives": counts.get("objective", 0),
                "draft_or_drifted_contracts": counts.get("contract", 0),
                "chair_escalations": (pulse or {}).get("needs_you", {}).get("total", 0),
                "guardrail_breaches": counts.get("guardrail_breach", 0),
                "by_category": counts,
            },
            "kpis": kpis,
            "alerts": [a.as_dict() for a in items[:10]],
            "recent_runs": recent,
        }
    return _cached("deck", 8.0, _build)


def _pulse_cached(home: Path) -> dict:
    """`holon.ux.views.pulse` needs a holding-shard Kernel; build it lazily and
    cache the Kernel (read-only) on the projections instance via module state."""
    def _build() -> dict:
        try:
            from holon.core.paths import Home
            from holon.execution.service import Kernel
            from holon.ux import views
            tp = TopologyPaths(home)
            k = Kernel(Home(home), actor="web", readonly=True,
                       work_db_path=tp.holding_db, shard_id="holding")
            return views.pulse(k)
        except Exception as exc:
            return {"error": f"{type(exc).__name__}: {exc}"}
    return _cached("pulse", 15.0, _build)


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


def graph_report(home: Path, *, ttl: float = 60.0):
    """(WorkspaceGraph, GapReport) — the federated graph + 5-check validator,
    loaded ONCE per TTL and shared by objectives/evolution/topology reads
    (each used to pay its own full estate scan)."""
    def _build():
        from holon.graph import loader as graph_loader, validator as graph_validator
        graph = graph_loader.load_workspace_graph(home)
        return graph, graph_validator.validate_workspace(graph)
    return _cached("graph_report", ttl, _build)


# ── objectives ───────────────────────────────────────────────────────────────

def objectives(home: Path) -> dict:
    """Federated OB-*/PR-*/G-*/AD-* tree with GAP_* badges per scope."""
    def _build() -> dict:
        graph, report = graph_report(home, ttl=30.0)
        gaps_by_entity: dict[str, list[dict]] = {}
        for f in report.findings:
            gaps_by_entity.setdefault(f"{f.repo}:{f.entity_id}", []).append(f.to_dict())
            gaps_by_entity.setdefault(str(f.entity_id), []).append(f.to_dict())

        def _node(n) -> dict:
            children = []
            for e in graph.outgoing(n.qid, "decomposes_into") + \
                     graph.outgoing(n.qid, "decomposed_into"):
                child = graph.entities.get(e.dst)
                if child is not None and child.kind in ("objective", "process", "guard", "adr"):
                    children.append(_node(child))
            # dedupe children by qid
            seen, uniq = set(), []
            for c in children:
                if c["qid"] not in seen:
                    seen.add(c["qid"])
                    uniq.append(c)
            attach = []
            for rel in ("enacts", "enacted_by", "guarded_by", "guards",
                        "bound_processes", "bound_guards", "bound_adrs"):
                for e in graph.outgoing(n.qid, rel):
                    t = graph.entities.get(e.dst)
                    if t is not None:
                        attach.append({"rel": rel, "qid": t.qid,
                                       "kind": t.kind, "state": t.state,
                                       "title": t.title})
            gaps = gaps_by_entity.get(n.qid, []) + gaps_by_entity.get(n.id, [])
            return {
                "qid": n.qid, "id": n.id, "ns": n.ns, "kind": n.kind,
                "state": n.state, "title": n.title, "path": n.path,
                "fields": {k: v for k, v in (n.fields or {}).items()
                           if k in ("target", "metric", "baseline", "deadline",
                                    "assumptions", "failure_modes", "anti_goals",
                                    "kill_criteria", "board_approval_ref",
                                    "mode", "lane", "entrypoint", "level")},
                "gaps": gaps[:12],
                "gap_codes": sorted({g["code"] for g in gaps}),
                "attachments": attach[:20],
                "children": uniq[:40],
            }

        roots = []
        for n in sorted(graph.entities.values(), key=lambda x: x.qid):
            if n.kind == "objective" and n.state in ("active", "draft", "approved"):
                roots.append(_node(n))
        return {
            "as_of": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "layout_mode": layout_mode(home),
            "scores": {s: sc.to_dict() for s, sc in (report.scores or {}).items()},
            "overall_score": report.overall_score.to_dict() if report.overall_score else None,
            "summary": {"errors": report.error_count, "warnings": report.warning_count,
                        "info": report.info_count, "total": len(report.findings)},
            "objectives": roots,
        }
    return _cached("objectives", 60.0, _build)


# ── contracts ────────────────────────────────────────────────────────────────

def contracts(home: Path) -> dict:
    """Every EA-* clause across the estate with drift + daily-cap state."""
    def _build() -> dict:
        from holon.planes.governance import contracts as _contracts
        tp = TopologyPaths(home)
        out = []
        for scope in _scope_list(home):
            repo = _repo_for_scope(tp, scope)
            if repo is None:
                continue
            path = repo / "external_actions.contract.toml"
            if not path.is_file():
                continue
            try:
                doc = _contracts.load_contract(path)
            except Exception as exc:
                out.append({"scope": scope, "repo": str(repo), "error": str(exc),
                            "clauses": []})
                continue
            clauses = []
            for cl in doc.get("clauses") or []:
                if not isinstance(cl, dict):
                    continue
                entry = str(cl.get("entrypoint") or "")
                live = ""
                try:
                    live = _contracts.compute_entry_sha256(repo, entry) if entry else ""
                except Exception:
                    live = ""
                pinned = str(cl.get("entry_sha256") or cl.get("sha256") or "")
                clauses.append({
                    "id": cl.get("id"), "status": cl.get("status"),
                    "channel": cl.get("channel"),
                    "entrypoint": entry,
                    "pinned_sha256": pinned, "live_sha256": live,
                    "drifted": bool(pinned and live and pinned != live),
                    "max_per_day": cl.get("max_per_day"),
                    "used_today": cl.get("used_today", cl.get("daily_used")),
                    "max_spend_usd": cl.get("max_spend_usd"),
                    "summary": cl.get("summary") or cl.get("purpose"),
                })
            out.append({"scope": scope, "repo": str(repo),
                        "contract_version": doc.get("version") or doc.get("contract_version"),
                        "clauses": clauses})
        return {"as_of": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "repos": out}
    return _cached("contracts", 45.0, _build)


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
            scope = f"{repo.get('group', '')}:{repo.get('name', '')}".replace("venture:", "venture:")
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
        # Dept lint findings for this scope.
        try:
            from holon.integrity import dept_lint
            lint_scope_key = f"dept:{slug}" if scope != "holding" else "holding"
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


# ── runs / sessions / events ─────────────────────────────────────────────────

def recent_runs(home: Path, *, limit: int = 25, offset: int = 0,
                scope: str | None = None, kind: str | None = None) -> list[dict]:
    """Runs across shards (newest first) + `holon enter` sessions when
    `kind=sessions`; `kind=events` tails the hash-chained events log."""
    if kind == "sessions":
        return ux_alerts.load_sessions(home, limit=limit * 4)[-limit:]
    if kind == "events":
        return _events_tail(home, scope=scope, limit=limit, offset=offset)
    out: list[dict] = []
    targets = [(scope, dict(shard_dbs(home)).get(scope))] if scope else shard_dbs(home)
    for sc, db_path in targets:
        if db_path is None:
            continue
        conn = _connect_ro(db_path)
        if conn is None:
            continue
        try:
            rows = _rows(conn,
                "SELECT r.id, r.task_id, r.kind, r.status, r.started_at, r.ended_at,"
                " r.duration_s, r.tokens_in, r.tokens_out, r.cost, r.exit_code,"
                " r.failure_class, t.lane, t.title, t.project_ref, t.task_class"
                " FROM runs r LEFT JOIN tasks t ON t.id=r.task_id"
                " ORDER BY r.started_at DESC LIMIT ? OFFSET ?",
                (int(limit), int(offset)))
            for r in rows:
                r["scope"] = sc
            out.extend(rows)
        finally:
            conn.close()
    out.sort(key=lambda r: str(r.get("started_at") or ""), reverse=True)
    return out[:limit]


def _events_tail(home: Path, *, scope: str | None, limit: int, offset: int) -> list[dict]:
    db_map = dict(shard_dbs(home))
    targets = [(scope, db_map.get(scope))] if scope else shard_dbs(home)
    out: list[dict] = []
    for sc, db_path in targets:
        if db_path is None:
            continue
        conn = _connect_ro(db_path)
        if conn is None:
            continue
        try:
            rows = _rows(conn,
                "SELECT seq, ts, entity, entity_id, from_status, to_status,"
                " actor, note, prev_hash, hash FROM events"
                " ORDER BY seq DESC LIMIT ? OFFSET ?",
                (int(limit), int(offset)))
            for r in rows:
                r["scope"] = sc
            out.extend(rows)
        finally:
            conn.close()
    out.sort(key=lambda r: (str(r.get("ts") or ""), int(r.get("seq") or 0)),
             reverse=True)
    return out[:limit]


# ── alerts / brief ───────────────────────────────────────────────────────────

def alerts(home: Path, *, since: str | None = None, limit: int = 200) -> list[dict]:
    items = ux_alerts.collect_alerts(home, since_ts=since, limit=limit)
    return [a.as_dict() for a in items]


def brief(home: Path, *, altitude: str = "ceo", dept: str | None = None,
          process: str | None = None, budget: int | None = None) -> dict:
    """Live BriefPayload JSON — the same compiler `holon brief`/`holon enter` use."""
    from holon.capabilities.brief import compile_brief_v2
    from holon.execution.brief_context import collect_brief_context
    alt = altitude if altitude in ("ceo", "hod", "employee") else "ceo"
    scope_label = f"dept:{dept}" if dept else ("holding" if alt == "ceo" else "")
    ctx = collect_brief_context(home, altitude=alt, scope_label=scope_label or "holding",
                                dept_slug=dept, process_id=process)
    return compile_brief_v2(home, altitude=alt, dept=dept, process=process,
                            budget_chars=budget, ctx=ctx)
