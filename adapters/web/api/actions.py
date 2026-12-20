"""`POST /api/v1/act` — allowlisted, audited mutations (Sprint 7 Task 7.3).

The browser sends action TOKENS, never argv, paths or shell fragments. Each
token maps to one audited kernel path; every call requires the Chair session
(verified upstream by the server gate) AND `confirm: true` in the payload —
the same two-tap rule `holon/ux/web_console.py` documents. Mutations emit a
hash-chained `ux.act`-style event where the underlying verb writes one, and
the SSE bus picks the change up on its next tick.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from holon.core import vocab

# token -> (handler name, needs scope?, needs confirm?)
ACTIONS: dict[str, dict[str, Any]] = {
    "board.promote_objective": {"scope": True, "confirm": True,
                                "desc": "promote draft OB-* to approved|active "
                                        "(SMART/inversion gate fails closed)"},
    "contract.revoke": {"scope": True, "confirm": True,
                        "desc": "revoke an EA-* clause (kill-switch only, "
                                "never grants)"},
    "approval.decide": {"scope": True, "confirm": True,
                        "desc": "approve or reject a ready approval task"},
    "evolution.run_intake": {"scope": False, "confirm": True,
                             "desc": "run one deterministic $0 N-ops intake pass"},
    "report.refresh": {"scope": True, "confirm": False,
                       "desc": "regenerate the dept process report for a scope"},
}


class ActError(Exception):
    """Structured refusal: `code` maps to an HTTP status."""

    def __init__(self, code: str, message: str, fix_hint: str = "",
                 status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.fix_hint = fix_hint
        self.status = status


def _err(status: int, code: str, message: str, fix_hint: str = "") -> ActError:
    return ActError(code, message, fix_hint, status)


def _scope_of(payload: dict) -> str:
    scope = str(payload.get("scope") or "holding").strip()
    if scope in ("", "holding"):
        return "holding"
    return scope


def _shard_id_for(scope: str) -> str:
    """`venture:x` → `venture:x`; `holding` → `holding`; bare slug → venture."""
    if ":" in scope:
        return scope
    if scope == "holding":
        return "holding"
    return f"venture:{scope}"


def _kernel_for_scope(home: Path, scope: str):
    """One writable Kernel bound to the scope's shard DB — cheaper than a
    KernelPool (which opens every shard) for a single mutation."""
    from holon.core.paths import Home
    from holon.core.topology import TopologyPaths
    from holon.execution.service import Kernel
    tp = TopologyPaths(home)
    role, _, slug = scope.partition(":")
    if role in ("venture", "service") and slug:
        db = tp.venture_db(slug) if role == "venture" else tp.service_db(slug)
        return Kernel(Home(home), actor=vocab.CHAIR, work_db_path=db,
                      shard_id=scope)
    return Kernel(Home(home), actor=vocab.CHAIR,
                  work_db_path=tp.holding_db, shard_id="holding")


def _act_board_promote(home: Path, payload: dict) -> dict:
    from holon.cli.board import (_objective_gate, _parse_objective_ref,
                                 _rewrite_objective_state)
    from holon.graph import loader as gloader
    objective_ref = str(payload.get("objective_id") or payload.get("objective") or "")
    to_state = str(payload.get("to") or "approved").strip().lower()
    if to_state not in ("approved", "active"):
        raise _err(400, "bad_target", "`to` must be 'approved' or 'active'")
    if not objective_ref:
        raise _err(400, "missing_field", "objective_id is required",
                   "e.g. holding:OB-001 or venture:oss-growth:OB-001")
    scope, obj_id = _parse_objective_ref(objective_ref)
    graph = gloader.load_workspace_graph(home, scope=scope)
    node = None
    for n in graph.entities.values():
        if n.kind == "objective" and (n.id == obj_id or n.qid.endswith(":" + obj_id)):
            node = n
            break
    if node is None:
        raise _err(404, "not_found", f"no objective {obj_id!r} in scope {scope!r}")
    if node.state not in ("draft", "proposed"):
        raise _err(409, "invalid_state",
                   f"{node.qid} is already '{node.state}' — promotion is "
                   "draft -> approved|active only")
    blockers, warnings = _objective_gate(graph, node)
    if blockers:
        raise _err(422, "gate_failed",
                   "promotion REFUSED (fail-closed): " + "; ".join(blockers[:5]),
                   "fix the SMART/first-principles/inversion gaps, then retry")
    repo_root = graph.repos.get(node.ns)
    path = (repo_root / node.path) if repo_root else None
    if path is None or not path.is_file():
        raise _err(404, "not_found", f"objective record missing: {node.ns}:{node.path}")
    from holon.core.db import now as _now
    import re as _re
    approval_ref = f"BOARD-{_now()[:10].replace('-', '')}-{obj_id}"
    stamp = _now()
    note = (f"- {stamp} — chair promoted `{node.id}` {node.state} -> {to_state} "
            f"({approval_ref})")
    _rewrite_objective_state(path, to_state, approval_ref, note)
    # Hash-chained event on the holding shard (same as the CLI verb).
    try:
        from holon.core.paths import Home
        from holon.core.topology import TopologyPaths
        from holon.execution.service import Kernel
        k = Kernel(Home(home), actor=vocab.CHAIR,
                   work_db_path=TopologyPaths(home).holding_db, shard_id="holding")
        k.work._event("objective", node.id, node.state, to_state,
                      f"web act board.promote_objective {approval_ref}: {path}",
                      actor=vocab.CHAIR)
        k.close()
    except Exception:
        pass
    return {"objective": node.qid, "from": node.state, "to": to_state,
            "board_approval_ref": approval_ref, "warnings": warnings,
            "path": str(path)}


def _act_contract_revoke(home: Path, payload: dict) -> dict:
    from holon.ux import act as ux_act
    repo_slug = str(payload.get("repo") or payload.get("scope") or "")
    clause_id = str(payload.get("clause_id") or payload.get("objective_id") or "")
    if ":" in repo_slug and not clause_id:
        repo_slug, clause_id = repo_slug.split(":", 1)
    if not repo_slug or not clause_id:
        raise _err(400, "missing_field",
                   "contract.revoke needs repo slug and clause id",
                   "e.g. scope='oss-growth', clause_id='EA-003'")
    try:
        return ux_act.permit_revoke(
            home, repo_slug.strip(), clause_id.strip(),
            reason=str(payload.get("note") or "revoke via web console"))
    except Exception as exc:
        raise _err(409, "revoke_failed", str(exc))


def _act_approval_decide(home: Path, payload: dict) -> dict:
    scope = _scope_of(payload)
    task_id = str(payload.get("task_id") or payload.get("target") or "").strip()
    decision = str(payload.get(vocab.DIGEST_DECISION) or "").strip().lower()
    note = str(payload.get("note") or "").strip()
    if not task_id:
        raise _err(400, "missing_field", "task_id is required")
    if decision not in ("approve", "reject"):
        raise _err(400, "bad_decision", "decision must be 'approve' or 'reject'")
    shard_id = _shard_id_for(scope)
    db_map = dict(__import__("holon.ux.alerts", fromlist=["x"]).iter_shard_dbs(home))
    if shard_id not in db_map:
        raise _err(404, "scope_not_found",
                   f"no shard for scope {scope!r}",
                   "check /api/v1/topology for live scopes")
    k = _kernel_for_scope(home, shard_id)
    try:
        if decision == "approve":
            out = k.approve(task_id, note or None)
        else:
            if not note:
                raise _err(400, "missing_field",
                           "reject needs a note: a rejection without a reason "
                           "teaches the planner nothing")
            out = k.reject(task_id, note)
        return {"task_id": task_id, vocab.DIGEST_DECISION: decision, "scope": scope,
                "result": out if isinstance(out, dict) else {"out": str(out)}}
    finally:
        try:
            k.close()
        except Exception:
            pass


def _act_evolution_intake(home: Path, payload: dict) -> dict:
    scope = str(payload.get("scope") or "").strip() or None
    try:
        from holon.planes.evolution import intake as evo_intake
        result = evo_intake.run_intake(home, scope=scope, dry_run=False)
    except Exception as exc:
        raise _err(500, "intake_failed", f"{type(exc).__name__}: {exc}")
    return {"scope": scope or "*", "intake": result}


def _act_report_refresh(home: Path, payload: dict) -> dict:
    scope = _scope_of(payload)
    try:
        from holon.graph import loader as gloader, validator as gvalidator
        from holon.execution import process_report as pr
        from holon.integrity import dept_lint
        slug = scope.split(":", 1)[1] if ":" in scope else scope
        repo, _ = dept_lint.scope_root(home, f"dept:{slug}" if scope != "holding" else "holding")
        ns = ("venture:" if repo.parent.name == "ventures" else
              "service:" if repo.parent.name == "services" else "holding") + repo.name \
            if repo.name != "holding" else "holding"
        graph = gloader.load_workspace_graph(home, venture=slug if scope != "holding" else None)
        report = gvalidator.validate_workspace(graph)
        stats = pr.run_stats_for_scope(home, scope)
        data = pr.build_dept_report(graph, scope, ns=ns, run_stats=stats, report=report)
        d = pr.report_dir(home, scope)
        d.mkdir(parents=True, exist_ok=True)
        import json as _json
        safe = scope.replace(":", "-")
        jp, mp = d / f"dept-{safe}.json", d / f"dept-{safe}.md"
        jp.write_text(_json.dumps(data, indent=2, default=str), encoding="utf-8")
        for p in pr.scope_process_reports(graph, scope, ns=ns, findings=report.findings):
            pr.write_report(home, p)
        return {"scope": scope, "report": str(jp), "processes": len(data.get("processes") or [])}
    except Exception as exc:
        raise _err(500, "report_failed", f"{type(exc).__name__}: {exc}")


_HANDLERS = {
    "board.promote_objective": _act_board_promote,
    "contract.revoke": _act_contract_revoke,
    "approval.decide": _act_approval_decide,
    "evolution.run_intake": _act_evolution_intake,
    "report.refresh": _act_report_refresh,
}


def dispatch(home: Path, token: str, payload: dict) -> dict:
    """Resolve one allowlisted action token. Raises `ActError` on refusal."""
    spec = ACTIONS.get(str(token or "").strip())
    if spec is None:
        raise _err(404, "unknown_action",
                   f"unknown action token {token!r}",
                   "allowed: " + ", ".join(sorted(ACTIONS)))
    if spec["confirm"] and not payload.get("confirm"):
        raise _err(409, "confirm_required",
                   f"{token} mutates the estate; resend with confirm=true",
                   "the UI's two-step ConfirmModal sets this")
    handler = _HANDLERS[token]
    started = time.time()
    try:
        result = handler(home, payload)
    except ActError:
        raise
    except ValueError as exc:
        raise _err(422, "invalid_record", str(exc),
                   "the target record failed validation; fix it and retry")
    except Exception as exc:
        raise _err(500, "action_failed", f"{type(exc).__name__}: {exc}")
    return {
        "ok": True,
        "action": token,
        "scope": payload.get("scope") or "holding",
        "duration_s": round(time.time() - started, 3),
        "result": result,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def list_actions() -> list[dict]:
    return [{"token": t, "confirm": s["confirm"], "scope": s["scope"],
             "desc": s["desc"]} for t, s in sorted(ACTIONS.items())]
