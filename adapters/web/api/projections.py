"""In-process read projections for `/api/v1/*` — facade + deck/objectives/
contracts/alerts/brief (Sprint 8 split).

Topology/drill-down lives in `proj_topology.py`, run/session/event reads in
`proj_runs.py`, and the shared TTL cache + shard helpers in `_shared.py`.
Every function is a pure read: shard DBs open `mode=ro`, the graph loader and
`dept_lint` are read-only by contract, and `compile_brief_v2` assembles its L2
context through `brief_context.collect_brief_context` (also read-only). No
`subprocess.run("holon ...")` appears on any GET path — the old console paid a
CLI spawn per pane; these pay a SQLite query.

Results are TTL-cached per endpoint (with stale-while-revalidate refresh) so
the SSE `pulse` tick and a dashboard refresh share one estate scan instead of N.
"""

from __future__ import annotations

import time
from pathlib import Path

from holon.core.topology import TopologyPaths, layout_mode
from holon.ux import alerts as ux_alerts
from adapters.web.api._shared import (  # noqa: F401
    _cached, _connect_ro, _rows, clear_cache, shard_dbs,
)
from adapters.web.api.proj_runs import recent_runs  # noqa: F401
from adapters.web.api.proj_topology import (  # noqa: F401
    estate_kpis, graph_report, topology, topology_scope,
)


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
        from adapters.web.api.proj_topology import _repo_for_scope, _scope_list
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


# ── alerts / brief ───────────────────────────────────────────────────────────

def alerts(home: Path, *, since: str | None = None, limit: int = 200) -> list[dict]:
    items = ux_alerts.collect_alerts(home, since_ts=since, limit=limit)
    return [a.as_dict() for a in items]


def brief(home: Path, *, altitude: str = "ceo", dept: str | None = None,
          process: str | None = None, budget: int | None = None) -> dict:
    """Live BriefPayload JSON — the same compiler `holon brief`/`holon enter` use."""
    from holon.capabilities.brief import _scope_label_for, compile_brief_v2
    from holon.execution.brief_context import collect_brief_context
    alt = altitude if altitude in ("ceo", "hod", "employee") else "ceo"
    # Same shard label `holon brief` computes (`venture:<slug>` etc.) — a
    # `dept:` label made `run_stats_for_scope` miss the shard and report
    # runs=0 where every other surface reported the real count (Sprint 8).
    scope_label = _scope_label_for(home, dept, None)
    ctx = collect_brief_context(home, altitude=alt, scope_label=scope_label,
                                dept_slug=dept, process_id=process)
    return compile_brief_v2(home, altitude=alt, dept=dept, process=process,
                            budget_chars=budget, ctx=ctx)
