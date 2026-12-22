"""L2 bridge helpers for Phase 8B hook-inverted plane calls.

Layer: L2 (`holon.execution.plane_bridge`, stdlib-only).

NEVER imports `holon.planes.*` or `holon.graph.*`. All cross-layer calls flow
through `holon.core.runtime_hooks` (registered by `holon.planes.runtime_wiring`).
When hooks are not installed or the opt-in config flags are off, every helper
is a safe no-op preserving 100% legacy behavior.
"""

from __future__ import annotations

import os
import re
import shlex
from pathlib import Path
from typing import Any

from holon.core import runtime_hooks, vocab
from holon.core.db import write_txn
from holon.core.topology import TopologyPaths, layout_mode
from holon.execution import autonomy

BOARD_ONLY_ACTIONS: frozenset[str] = frozenset({
    "objective.approve",
    "objective.amend_active",
    "objective.retire",
    "objective.create_approved",
    "permit.sign",
    "spend.approve",
    "adr.waive",
})

_VERB_RE = re.compile(
    r"\b(" + "|".join(re.escape(v) for v in vocab.OUTSIDE_REACH_VERBS) + r")\b",
    re.IGNORECASE,
)
_TOOL_RE = re.compile(
    r"(?:^|[\s;|&(])(?:/\S*/)?(" + "|".join(re.escape(t) for t in vocab.COMMAND_REACH_TOOLS) + r")(?:\s|$|[;|&)])",
    re.IGNORECASE,
)


def is_control_plane_enabled(config: dict[str, Any] | None) -> bool:
    return bool(((config or {}).get("control_plane") or {}).get("enabled", False))


def is_enqueue_evolution_enabled(config: dict[str, Any] | None) -> bool:
    cp = (config or {}).get("control_plane") or {}
    return bool(cp.get("enabled", False)) and bool(cp.get("enqueue_evolution", False))


def gate_db_path(home_root: Path | str) -> Path:
    root = Path(home_root)
    if layout_mode(root) == "multi_repo":
        return TopologyPaths(root).holding_db
    return root / "var" / "db" / "holding.db"


def immune_db_path(home_root: Path | str) -> Path:
    root = Path(home_root)
    if layout_mode(root) == "multi_repo":
        return TopologyPaths(root).telemetry_db
    return root / "var" / "db" / "telemetry.db"


def kernel_incident_kwargs(shard_id, title: str, intent: str, *, source: str = "") -> dict[str, Any]:
    """The `immune.record_failure` arguments `KernelHousekeeping._incident`
    records under — ONE mapping, so the hash a sweep reports as "seen" can
    never drift from the hash the write computes (a drifted hash would let a
    live incident reconcile itself closed)."""
    return {"repo": str(shard_id or ""), "process_id": "", "failure_class": "incident",
            "error_text": f"{title}\n{intent}", "title": title,
            "evidence": intent[:500], "source": source}


def record_kernel_incident(shard_id, title: str, intent: str, db_path,
                           *, source: str = "") -> dict[str, Any] | None:
    """`Kernel._incident`'s immune-ledger write through the hook bus; None when
    the plane is not wired (same no-op contract as every bridge helper)."""
    rec = runtime_hooks.get("immune.record_failure")
    if rec is None:
        return None
    return rec(db_path, **kernel_incident_kwargs(shard_id, title, intent, source=source))


def kernel_incident_hash(shard_id, title: str, intent: str) -> str | None:
    """The `cause_hash` a kernel incident WOULD carry — what a sweep adds to its
    `seen_cause_hashes` before calling `_incident`, so reconcile can tell a
    still-failing check from a healed one."""
    fn = runtime_hooks.get("immune.cause_hash")
    if fn is None:
        return None
    kw = kernel_incident_kwargs(shard_id, title, intent)
    return fn(repo=kw["repo"], process_id=kw["process_id"],
              failure_class=kw["failure_class"], error_text=kw["error_text"])


def reconcile_immune_sweep(source: str, shard_id, home_root,
                           seen_cause_hashes) -> Any:
    """`immune.reconcile` through the hook bus: close the `(source, repo)`
    incidents a COMPLETE sweep no longer sees. Callers pass
    `sweep_complete=True` semantics by only calling after a full run — the
    plane-side default is False and resolves nothing."""
    rec = runtime_hooks.get("immune.reconcile")
    if rec is None:
        return None
    return rec(immune_db_path(home_root), source=source,
               repo=str(shard_id or ""), seen_cause_hashes=seen_cause_hashes,
               sweep_complete=True)


def evolution_db_path(home_root: Path | str) -> Path:
    root = Path(home_root)
    if layout_mode(root) == "multi_repo":
        return TopologyPaths(root).holding_db
    return root / "var" / "db" / "holding.db"


def resolve_repo_root(home_root: Path | str, dept_slug: str | None) -> Path | None:
    root = Path(home_root)
    if not dept_slug:
        return root if (root / "holding").is_dir() else None
    if layout_mode(root) == "multi_repo":
        tp = TopologyPaths(root)
        for cand in (tp.venture(dept_slug), tp.service(dept_slug), tp.holding):
            if cand.is_dir() and (dept_slug == "holding" or cand.name == dept_slug):
                return cand
        return tp.venture(dept_slug)
    legacy = root / "departments" / dept_slug
    return legacy if legacy.is_dir() else None


def classify_action_kind(
    *,
    command: str = "",
    title: str = "",
    intent: str = "",
    external_action_clause: str | None = None,
    explicit_action_kind: str | None = None,
) -> str:
    """Classify an execution request as `process.execute_external` or `process.execute_internal`."""
    if explicit_action_kind:
        return str(explicit_action_kind).strip().lower()
    clause = str(external_action_clause or "").strip()
    if clause and clause.lower() != "internal":
        return "process.execute_external"
    if command and _TOOL_RE.search(command):
        return "process.execute_external"
    blob = " ".join(s for s in (command, title, intent) if s)
    if blob and _VERB_RE.search(blob):
        return "process.execute_external"
    return "process.execute_internal"


def infer_entry_rel_path(repo_root: Path | None, command: str) -> str | None:
    """Extract a repo-relative script path from a command string if resolvable."""
    if not repo_root or not command:
        return None
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = command.split()
    root = repo_root.resolve()
    for tok in tokens:
        if tok.startswith("-"):
            continue
        p = Path(tok)
        cand = p.resolve() if p.is_absolute() else (root / p).resolve()
        try:
            rel = cand.relative_to(root)
        except ValueError:
            continue
        if cand.is_file():
            return str(rel)
    return None


def actor_altitude_for(kernel: Any, actor: str | None = None, dept_id: str | None = None) -> str:
    """Map a kernel actor string (`chair`, `emp:<id>`, etc.) to governance altitude."""
    who = str(actor if actor is not None else getattr(kernel, "actor", "") or "").strip()
    if who in (vocab.CHAIR, "chair", "board"):
        return "board"
    if who == "ceo":
        return "ceo"
    if who.startswith("emp:"):
        emp_id = who.split(":", 1)[1]
        try:
            emp = kernel.org.employee(emp_id)
        except Exception:
            return "emp"
        if emp.get("dept") == vocab.EXECUTIVE or emp.get("role") == "ceo":
            return "ceo"
        if emp.get("is_head") or emp.get("role") == "head":
            return "hod"
        if dept_id:
            try:
                d = kernel.org.dept(dept_id)
                if d and d.get("head_id") == emp_id:
                    return "hod"
            except Exception:
                pass
        return "emp"
    return "emp"


def check_contract_scoped(
    kernel: Any,
    *,
    dept_slug: str | None,
    action_kind: str,
    actor_altitude: str = "emp",
    process_id: str = "",
    owned_processes: list[str] | tuple[str, ...] | None = None,
    repo_root: Path | None = None,
    channel: str = "",
    entry_rel_path: str | None = None,
    clause_id: str | None = None,
    spend_usd: float = 0.0,
    guard_results: dict[str, bool] | None = None,
    key_file: str | Path | None = None,
    consume: bool = True,
    task_id: str | None = None,
    work_id: str | None = None,
    target_id: str | None = None,
    summary: str = "",
    requested_by: str = "",
) -> dict[str, Any] | None:
    """Enforce `contract_scoped` authority when enabled & hook-bound.

    Returns `None` when inactive (legacy autonomy mode or hooks uninstalled),
    else a dict with `allowed`, `code`, `reason`, and optional `gate_request`.
    """
    if not autonomy.is_contract_scoped(kernel.config, dept_slug):
        return None
    auth_fn = runtime_hooks.get("governance.authorize")
    if auth_fn is None:
        return None

    venture = dept_slug or "holding"
    resolved_root = repo_root or resolve_repo_root(kernel.home.root, dept_slug)
    proc = str(process_id or "").strip()
    owned = [str(p).strip() for p in (owned_processes or ()) if str(p).strip()]
    if not owned and proc:
        owned = [proc]

    kf = key_file or os.environ.get("HOLON_CHAIR_KEY") or None
    ctx: dict[str, Any] = {
        "actor_venture": venture,
        "target_venture": venture,
        "target_process": proc,
        "owned_processes": owned,
        "repo_root": resolved_root,
        "channel": channel,
        "entry_rel_path": entry_rel_path,
        "clause_id": clause_id,
        "spend_usd": float(spend_usd or 0.0),
        "guard_results": guard_results,
        "key_file": kf,
        "rate_db_path": gate_db_path(kernel.home.root),
        "consume": consume,
    }
    decision = auth_fn(actor_altitude, action_kind, ctx)

    if decision.code == "ALLOW_WITH_GATE":
        return {
            "allowed": False,
            "code": "ALLOW_WITH_GATE",
            "reason": decision.reason,
            "requires_constitutional_gate": True,
            "remediation": "Run `holon evolve kernel-mutate --id <id> --repo <path> ...`",
        }

    if decision.allowed:
        return {"allowed": True, "code": decision.code, "reason": decision.reason}

    # Fail closed: record hash-chained event + deduplicated board gate request.
    event_target = work_id or task_id
    if event_target and not getattr(kernel, "readonly", False):
        try:
            with write_txn(kernel.wconn):
                kernel.work._event(
                    "task",
                    event_target,
                    None,
                    None,
                    f"contract_denied: {decision.code} — {decision.reason}"[:500],
                    actor="kernel",
                )
        except Exception:
            pass

    gate_row = None
    enqueue_fn = runtime_hooks.get("governance.enqueue_gate")
    if enqueue_fn is not None and (decision.requires_board_queue or action_kind == "process.execute_external"):
        try:
            gate_row = enqueue_fn(
                gate_db_path(kernel.home.root),
                repo=venture,
                action_kind=action_kind,
                target_id=str(target_id or clause_id or proc or event_target or venture),
                process_id=proc,
                reason_code=decision.code,
                summary=summary or f"{action_kind} blocked ({decision.code}): {decision.reason}",
                evidence={
                    "task_id": task_id,
                    "work_id": work_id,
                    "channel": channel,
                    "entry_rel_path": entry_rel_path,
                    "spend_usd": float(spend_usd or 0.0),
                },
                requested_by=requested_by or str(getattr(kernel, "actor", "") or "kernel"),
            )
        except Exception:
            gate_row = None

    return {
        "allowed": False,
        "code": decision.code,
        "reason": decision.reason,
        "gate_request": gate_row,
        "requires_board_queue": bool(decision.requires_board_queue),
    }


def classify_dispatch_lane(task_class: str | None, title: str = "") -> str:
    """Partition ready work into `operational`, `immune`, or `evolution`."""
    tc = str(task_class or "").strip().lower()
    t = str(title or "").strip()
    if tc in ("incident", "repair", "defect") or t.startswith("Incident:"):
        return "immune"
    if tc in ("improvement", "skill-refinement", "evolution", "crystallize") or t.startswith(
        ("Refine skill:", "Evolution:")
    ):
        return "evolution"
    return "operational"


def enforce_execute_claim_gate(kernel: Any, who: Any, node: dict, work: dict, run: dict) -> bool:
    """Enforce `contract_scoped` authority on an `execute` claim (`consume=False`).

    Returns `True` when allowed (or inactive), `False` when denied and blocked.
    """
    dept_slug = kernel._dept_slug(node["dept_id"])
    plan_body = ((kernel.work.approved_plan(work["id"]) or {}).get("output") or {}).get("body") or {}
    clause = str(plan_body.get("external_action_clause") or "").strip()
    explicit_ak = plan_body.get("action_kind")
    if not clause and not explicit_ak:
        return True
    cmd = str(plan_body.get("command") or "")
    ak = classify_action_kind(
        command=cmd,
        title=work.get("title") or "",
        intent=work.get("intent") or "",
        external_action_clause=clause,
        explicit_action_kind=explicit_ak,
    )
    alt = actor_altitude_for(kernel, getattr(who, "ref", None) or kernel.actor, node["dept_id"])
    proc = str(plan_body.get("process_id") or work.get("project_ref") or "").strip()
    rroot = resolve_repo_root(kernel.home.root, dept_slug)
    gate = check_contract_scoped(
        kernel,
        dept_slug=dept_slug,
        action_kind=ak,
        actor_altitude=alt,
        process_id=proc,
        owned_processes=plan_body.get("owned_processes"),
        repo_root=rroot,
        channel=str(plan_body.get("channel") or ""),
        entry_rel_path=plan_body.get("entry_rel_path") or infer_entry_rel_path(rroot, cmd),
        clause_id=(clause if clause.startswith("EA-") else plan_body.get("clause_id")),
        spend_usd=float(plan_body.get("spend_usd") or 0.0),
        guard_results=plan_body.get("guard_results"),
        consume=False,
        task_id=node["id"],
        work_id=work["id"],
        target_id=clause or proc or work["id"],
        summary=f"{ak} claim blocked on {work.get('title') or work['id']}",
        requested_by=getattr(who, "ref", None) or kernel.actor,
    )
    if gate is not None and not gate["allowed"]:
        why = f"contract_denied ({gate['code']}): {gate['reason']}"
        if gate.get("remediation"):
            why += f" — {gate['remediation']}"
        kernel.work.block_for_gate(run["id"], why, blocked_reason=why)
        return False
    return True


def enforce_script_run_gate(kernel: Any, node: dict, run: dict, cmd: str) -> dict[str, Any] | None:
    """Enforce `contract_scoped` authority before launching a script subprocess.

    Returns `None` when allowed (or inactive), or the blocked denial dict when refused.
    """
    dept_slug = kernel._dept_slug(node["dept_id"])
    plan_body = ((kernel.work.approved_plan(node["parent_id"]) or {}).get("output") or {}).get("body") or {}
    parent_work = kernel.work.get(node["parent_id"])
    ak = classify_action_kind(
        command=cmd,
        title=parent_work.get("title") or "",
        intent=parent_work.get("intent") or "",
        external_action_clause=plan_body.get("external_action_clause"),
        explicit_action_kind=plan_body.get("action_kind"),
    )
    repo_root = resolve_repo_root(kernel.home.root, dept_slug)
    clause = str(plan_body.get("external_action_clause") or "").strip()
    proc_id = str(plan_body.get("process_id") or parent_work.get("project_ref") or "").strip()
    gate = check_contract_scoped(
        kernel,
        dept_slug=dept_slug,
        action_kind=ak,
        actor_altitude="emp",
        process_id=proc_id,
        owned_processes=plan_body.get("owned_processes"),
        repo_root=repo_root,
        channel=str(plan_body.get("channel") or ""),
        entry_rel_path=plan_body.get("entry_rel_path") or infer_entry_rel_path(repo_root, cmd),
        clause_id=(clause if clause.startswith("EA-") else plan_body.get("clause_id")),
        spend_usd=float(plan_body.get("spend_usd") or 0.0),
        guard_results=plan_body.get("guard_results"),
        consume=True,
        task_id=node["id"],
        work_id=parent_work["id"],
        target_id=clause or proc_id or parent_work["id"],
        summary=f"{ak} on {parent_work.get('title') or node['parent_id']}",
        requested_by="kernel:script",
    )
    if gate is None or gate["allowed"]:
        return None
    rdir = kernel.home.run_dir(run["id"])
    rdir.mkdir(parents=True, exist_ok=True)
    why = f"contract_denied ({gate['code']}): {gate['reason']}"
    if gate.get("remediation"):
        why += f" — {gate['remediation']}"
    (rdir / "driver.log").write_text(f"$ {cmd}\nREFUSED: {why}\n")
    kernel.work.set_run_paths(run["id"], str(rdir), str(rdir / "driver.log"))
    blocked_work = kernel.work.block_for_gate(run["id"], why, blocked_reason=why)
    return {
        "work": blocked_work,
        "stage": "execute",
        "contract_denied": True,
        "code": gate["code"],
        "reason": gate["reason"],
        "gate_request": gate.get("gate_request"),
    }


def record_evolution_progress(
    kernel: Any, work: dict, run: dict, stage: str, env: dict, out: dict, exit_code: int | None
) -> None:
    """Update the N-ops `evolution_ledger` on terminal completion (no-op when disabled)."""
    if not is_control_plane_enabled(kernel.config) or getattr(kernel, "readonly", False):
        return
    rec_op = runtime_hooks.get("evolution.record_op")
    rec_done = runtime_hooks.get("evolution.record_review_completed")
    rec_sub = runtime_hooks.get("evolution.record_sub_review")
    if rec_op is None and rec_done is None:
        return
    evo_db = evolution_db_path(kernel.home.root)
    dept_slug = kernel._dept_slug(work.get("dept_id")) or str(getattr(kernel, "shard_id", None) or "holding")
    succeeded = (
        (exit_code in (0, None))
        and str(env.get("outcome") or "").lower() not in ("failure", "fail")
        and str(env.get("verdict") or "").lower() != "fail"
    )
    tc = str(work.get("task_class") or "").strip().lower()
    pref = str(work.get("project_ref") or "").strip()

    if tc == "evolution" and pref.startswith("evolution:"):
        w_status = str(((out.get("work") or {}).get("status")) or work.get("status") or "").lower()
        if w_status == "done" or stage in ("execute", "verify", "retro"):
            parts = pref.split(":", 2)
            if len(parts) == 3:
                alt, scope_id = parts[1], parts[2]
                if rec_done is not None:
                    rec_done(evo_db, alt, scope_id)
                if rec_sub is not None:
                    if alt == "emp":
                        parent_scope = scope_id.split(":", 1)[0] if ":" in scope_id else dept_slug
                        rec_sub(evo_db, "hod", parent_scope)
                    elif alt == "hod":
                        rec_sub(evo_db, "ceo", "holding")
        return

    if rec_op is not None and stage in ("execute", "retro", "repair"):
        proc = pref or (run.get("employee_id") or work.get("id") or "default")
        rec_op(evo_db, "emp", f"{dept_slug}:{proc}", succeeded=succeeded)


_SECRET_FLAG_RE = re.compile(
    r"^(?:--?)(?:token|key|secret|password|passwd|api[-_]?key|auth|bearer|credential)(?:=.*)?$",
    re.IGNORECASE,
)


def _redact_args(extra_args: list[str] | tuple[str, ...] | None) -> list[str]:
    out: list[str] = []
    redact_next = False
    for raw in (extra_args or ()):
        s = str(raw)
        if redact_next:
            out.append("[REDACTED]")
            redact_next = False
            continue
        if _SECRET_FLAG_RE.match(s):
            if "=" in s:
                out.append(s.split("=", 1)[0] + "=[REDACTED]")
            else:
                out.append(s)
                redact_next = True
            continue
        out.append(s[:120])
    return out


def gate_tool_invocation(
    kernel: Any,
    *,
    event_kind: str,
    target_name: str,
    action: str,
    extra_args: list[str] | tuple[str, ...] | None = None,
    declared_clause: str | None = None,
    repo_root: Path | None = None,
    dept_slug: str | None = None,
    entry_rel_path: str | None = None,
    execute_fn: Any,
) -> dict[str, Any]:
    """Gate and audit `plugin call` / `cap invoke` through `runtime_hooks` (RT-12).

    Evaluates `external_action_clause` and `OUTSIDE_REACH_VERBS` / `COMMAND_REACH_TOOLS`.
    Under `contract_scoped`, blocks undeclared or unauthorized external calls, writes a
    hash-chained `events` row (`contract_denied`), and deduplicates into `board_gate_requests`.
    """
    import time

    redacted = _redact_args(extra_args)
    clause = str(declared_clause or "").strip()
    cmd_hint = " ".join([target_name, action, *redacted])
    action_kind = classify_action_kind(
        command=cmd_hint,
        title=f"{event_kind}:{target_name}:{action}",
        external_action_clause=clause or None,
    )
    is_external = action_kind == "process.execute_external" or (bool(clause) and clause.lower() != "internal")
    actor_str = str(getattr(kernel, "actor", "") or "anonymous")
    alt = actor_altitude_for(kernel, actor=actor_str, dept_id=dept_slug)
    scope = dept_slug or str(getattr(kernel, "shard_id", None) or "holding")

    def _log_event(note: str) -> None:
        if getattr(kernel, "readonly", False):
            return
        wconn = getattr(kernel, "wconn", None)
        work = getattr(kernel, "work", None)
        if wconn is None or work is None:
            return
        try:
            with write_txn(wconn):
                work._event(
                    event_kind,
                    f"{target_name}:{action}",
                    None,
                    None,
                    note[:500],
                    actor=actor_str,
                )
        except Exception:
            pass

    if is_external and autonomy.is_contract_scoped(getattr(kernel, "config", None), dept_slug):
        gate = check_contract_scoped(
            kernel,
            dept_slug=dept_slug,
            action_kind="process.execute_external",
            actor_altitude=alt,
            process_id=f"{event_kind}:{target_name}:{action}",
            repo_root=repo_root,
            entry_rel_path=entry_rel_path,
            clause_id=(clause if clause and clause.lower() != "internal" else None),
            target_id=f"{target_name}:{action}",
            summary=f"{event_kind} {target_name} {action} blocked under contract_scoped",
            requested_by=actor_str,
        )
        if gate is None:
            # Fail-closed when contract_scoped is active but governance hook is missing.
            reason = "governance.authorize hook is unavailable under contract_scoped"
            _log_event(f"{event_kind} contract_denied args={redacted} code=HOOK_UNAVAILABLE reason={reason}")
            return {
                "ok": False,
                "blocked": True,
                "code": "HOOK_UNAVAILABLE",
                "reason": reason,
                "rc": 4,
                "stderr": reason,
                "stdout": "",
                "target": target_name,
                "action": action,
            }
        if not gate.get("allowed"):
            code = str(gate.get("code") or "CONTRACT_DENIED")
            reason = str(gate.get("reason") or "external action denied by contract")
            _log_event(
                f"{event_kind} contract_denied args={redacted} code={code} "
                f"scope={scope} reason={reason}"
            )
            return {
                "ok": False,
                "blocked": True,
                "code": code,
                "reason": reason,
                "gate_request": gate.get("gate_request"),
                "rc": 4,
                "stderr": f"contract_denied ({code}): {reason}",
                "stdout": "",
                "target": target_name,
                "action": action,
            }

    t0 = time.monotonic()
    res = execute_fn()
    dur_ms = int((time.monotonic() - t0) * 1000)
    rc = int(res.get("rc", 0 if res.get("ok") else 1) or 0)
    _log_event(
        f"{event_kind} ok={bool(res.get('ok'))} rc={rc} dur_ms={dur_ms} "
        f"args={redacted} action_kind={action_kind}"
    )
    if isinstance(res, dict):
        res.setdefault("duration_ms", dur_ms)
        res.setdefault("action_kind", action_kind)
    return res
