"""Deterministic ($0) N-ops evolution intake — 3-tier brief & proposal compiler.

Layer: L3 (`holon.planes.evolution.intake`).

Sprint 5 (Task 5.2): wires the existing N-ops scheduler (`scheduler.py`),
brief compiler (`briefs.py`), and control-plane cycle into ONE deterministic
intake that runs with **zero LLM calls**:

  - `emp` tier: on N completed ops for an owned process, compiles a fresh-init
    self-review brief from the process's ProcessReport slice, recent
    `failure_class`es, token cost, and friction/guardrail breaches — strictly
    read-only context scoped to that process.
  - `hod` tier: consumes employee evolution digests + `qa_auditor.build_dept_qa`
    + `dag.missing_process_proposals`, and materializes missing-process
    proposals as `PR-*` records with `state="proposed"` (never activated).
  - `ceo` tier: holding-wide delta review, cross-dept immune clusters,
    autonomy-leverage, pending `OB-*`/`EA-*` items, and the kernel-gate
    reminder (kernel edits still route through `constitutional_gate.py`).

Cost circuit breakers ([evolution] in holon.toml):
  - `auto_dispatch_agentic_evo` (default false): when false the intake NEVER
    spawns agentic evolution work — briefs/proposals accumulate at $0.
  - `max_agentic_evo_per_day_dept` / `max_agentic_evo_per_day_ceo`: hard daily
    caps on agentic evolution dispatches, tracked in the evolution ledger DB.
"""

from __future__ import annotations

import re
import sqlite3
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from holon.core.topology import TopologyPaths
from holon.planes.evolution.briefs import compile_evolution_brief, dag_context
from holon.planes.evolution.scheduler import (
    EvolutionPolicy,
    EvolutionTrigger,
    default_evolution_db_path,
    evaluate_due,
    list_scopes,
    record_review_completed,
)
from holon.planes.immune import (
    default_immune_db_path,
    detect_cross_venture_clusters,
    list_incidents,
)
from holon.planes.platform.control_config import (
    evolution_policy_kwargs,
    load_control_config,
)

_DISPATCH_SCHEMA = """
CREATE TABLE IF NOT EXISTS evolution_dispatch_daily (
    day_utc TEXT NOT NULL,
    bucket TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day_utc, bucket)
);
"""


def intake_reports_dir(home: Path | str) -> Path:
    return Path(TopologyPaths(Path(home)).var) / "reports" / "evolution"


def _iso_day(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _safe(callable_, default=None):
    """Best-effort context gather: any failure degrades to `default`, never raises."""
    try:
        return callable_()
    except Exception:
        return default


def _repo_scope_for_slug(root: Path, slug: str) -> tuple[str, Path] | None:
    """Resolve a dept/venture/service slug to (graph scope, repo root)."""
    paths = TopologyPaths(root)
    s = str(slug or "").strip()
    if not s:
        return None
    if paths.venture(s).is_dir():
        return f"venture:{s}", paths.venture(s)
    if paths.service(s).is_dir():
        return f"service:{s}", paths.service(s)
    if s == "holding" or paths.holding.is_dir():
        return "holding", paths.holding
    return None


def _graph_qa(root: Path, scope: str | None) -> tuple[Any, Any]:
    """Load the federated graph + GapReport for `scope` (read-only, best-effort)."""
    from holon.graph import loader, validator
    from holon.integrity import dept_lint

    snap = dept_lint.build_runtime_snapshot(root, scope)
    graph = loader.load_workspace_graph(root, scope=scope)
    report = validator.validate_workspace(graph, runtime_snapshot=snap)
    return graph, report


# ── tier context builders (all deterministic, all read-only) ─────────────────

def _emp_context(root: Path, kernel: Any, trigger: EvolutionTrigger) -> dict[str, Any]:
    """Employee tier: one owned process's runs, failures, cost, and breaches."""
    dept, _, proc = str(trigger.scope_id).partition(":")
    ctx: dict[str, Any] = {"dept": dept, "process": proc}
    wconn = getattr(kernel, "wconn", None) if kernel is not None else None
    if wconn is not None:
        try:
            rows = wconn.execute(
                """
                SELECT r.id AS run_id, r.status, r.kind, r.failure_class,
                       r.tokens_in, r.tokens_out, r.cost, r.duration_s, r.started_at,
                       t.project_ref, substr(t.title, 1, 90) AS title
                  FROM runs r JOIN tasks t ON t.id = r.task_id
                 WHERE (t.project_ref = ? OR r.employee_id = ? OR t.id = ?)
                 ORDER BY r.started_at DESC LIMIT 25
                """,
                (proc, proc, proc),
            ).fetchall()
        except sqlite3.Error:
            rows = []
        runs = [dict(r) for r in rows]
        ctx["runs"] = runs
        ctx["run_count"] = len(runs)
        ctx["failure_classes"] = sorted(
            {str(r["failure_class"]) for r in runs if r.get("failure_class")},
        )
        ctx["total_tokens"] = sum(
            int(r.get("tokens_in") or 0) + int(r.get("tokens_out") or 0) for r in runs
        )
        ctx["total_cost_usd"] = round(
            sum(float(r.get("cost") or 0.0) for r in runs), 6
        )
        try:
            breaches = wconn.execute(
                """
                SELECT count(*) AS n FROM events e
                  JOIN runs r ON r.id = e.entity_id
                  JOIN tasks t ON t.id = r.task_id
                 WHERE e.entity = 'run'
                   AND (e.note LIKE '%guardrail%' OR e.note LIKE 'policy refusal%')
                   AND (t.project_ref = ? OR r.employee_id = ?)
                """,
                (proc, proc),
            ).fetchone()
            ctx["guardrail_breaches"] = int(breaches["n"]) if breaches else 0
        except sqlite3.Error:
            ctx["guardrail_breaches"] = 0

    # ProcessReport slice for the owned PR-*/P-* (graph read; best-effort).
    def _proc_report():
        from holon.execution import process_report as pr

        resolved = _repo_scope_for_slug(root, dept)
        if resolved is None:
            return None
        scope, _repo = resolved
        graph, report = _graph_qa(root, scope)
        rep = pr.collect_process_report(graph, proc, scope=scope,
                                        findings=getattr(report, "findings", None))
        return rep.to_dict()

    rep = _safe(_proc_report)
    if rep:
        ctx["process_report"] = {
            "process_id": rep.get("process_id"),
            "mode_declared": rep.get("mode_declared"),
            "mode_observed": rep.get("mode_observed"),
            "run_count": rep.get("run_count"),
            "success_rate": rep.get("success_rate"),
            "guard_status": rep.get("guard_status"),
            "crystallization_score": rep.get("crystallization_score"),
        }

    # Crystallization candidacy from the trials ledger.
    from holon.planes.evolution.crystallize import (
        default_crystallize_db_path,
        list_trials,
    )

    trials = _safe(
        lambda: list_trials(default_crystallize_db_path(root), readonly=True), []
    )
    cand = [
        t for t in trials
        if str(t.get("process_id")) == proc or str(t.get("repo")) == dept
    ]
    if cand:
        ctx["crystallization_candidate"] = cand[0]["id"]
        ctx["crystallization_status"] = cand[0]["status"]
    return ctx


def _hod_context(root: Path, kernel: Any, trigger: EvolutionTrigger) -> dict[str, Any]:
    """HOD tier: dept QA report + missing-process proposals + emp digests."""
    slug = str(trigger.scope_id)
    ctx: dict[str, Any] = {"dept": slug}
    resolved = _repo_scope_for_slug(root, slug)
    scope = resolved[0] if resolved else None

    def _qa():
        from holon.graph import qa_auditor

        graph, report = _graph_qa(root, scope)
        return qa_auditor.build_dept_qa(graph, report)

    qa = _safe(_qa) or {}
    ctx["dept_qa_summary"] = qa.get("summary") or {}
    ctx["gaps"] = [
        f"{f.get('entity')}: {f.get('message')}"[:160]
        for f in (qa.get("coverage_findings") or [])[:10]
    ]
    ctx["missing_process_proposals"] = qa.get("missing_process_proposals") or []
    ctx["unguarded_adrs"] = [
        f"{g.get('entity')}: {g.get('message')}"[:160]
        for g in (qa.get("unguarded_adrs") or [])[:10]
    ]
    # dag_context filters proposals by substring on the proposal's repo ns —
    # pass the bare slug so both `oss-growth` and `venture:oss-growth` match.
    ctx.update(dag_context(root, slug))

    # Employee evolution digests under this dept (ledger rows, read-only).
    evo_db = default_evolution_db_path(root)
    emp_scopes = _safe(
        lambda: [
            s for s in list_scopes(evo_db, altitude="emp", readonly=True)
            if str(s.get("scope_id", "")).partition(":")[0] == slug
        ],
        [],
    )
    ctx["emp_evolutions"] = [
        f"{s['scope_id']}: ops_since_review={s['ops_since_review']} "
        f"reviews={s['reviews_completed']} last={s.get('last_review_at') or '-'}"
        for s in sorted(emp_scopes, key=lambda s: s["scope_key"])[:10]
    ]

    imm_db = default_immune_db_path(root)
    inc = _safe(
        lambda: list_incidents(imm_db, status="open", repo=slug, readonly=True), []
    )
    ctx["immune_clusters"] = [
        f"{i['id']} [{i['failure_class']}] {i['title']} (hits={i['hit_count']})"
        for i in inc[:10]
    ]
    return ctx


def _ceo_context(root: Path, kernel: Any, trigger: EvolutionTrigger) -> dict[str, Any]:
    """CEO tier: holding delta, cross-dept clusters, leverage, pending gates."""
    ctx: dict[str, Any] = {"scope": "holding"}
    from holon.planes.evolution.crystallize import (
        autonomy_leverage_report,
        default_crystallize_db_path,
        list_trials,
    )
    from holon.planes.evolution.constitutional_gate import default_kernel_gate_db_path, list_mutations
    from holon.planes.governance.gate_queue import default_gate_db_path, list_requests
    from holon.planes.immune import detect_cross_venture_clusters, list_incidents

    imm_db = _safe(lambda: __import__(
        "holon.planes.immune.incidents", fromlist=["default_immune_db_path"]
    ).default_immune_db_path(root))
    clusters = _safe(
        lambda: detect_cross_venture_clusters(imm_db, readonly=True), []
    ) if imm_db else []
    ctx["cross_venture_clusters"] = [
        f"{c['failure_class']} across {','.join(c['ventures'])} ({c['total_hits']} hits)"
        for c in clusters[:10]
    ]
    ctx["pending_board_gates"] = len(_safe(
        lambda: list_requests(default_gate_db_path(root), status="pending", readonly=True), []
    ))
    trials = _safe(lambda: list_trials(default_crystallize_db_path(root), readonly=True), [])
    ctx["autonomy_leverage"] = autonomy_leverage_report([], trials)
    muts = _safe(lambda: list_mutations(default_kernel_gate_db_path(root), readonly=True), [])
    ctx["kernel_mutations"] = {
        "total": len(muts),
        "active": sum(1 for m in muts if m.get("status") in ("prepared", "checking", "passed")),
    }

    # Holding-wide work delta (last 7d) — read-only kernel conn when present.
    wconn = getattr(kernel, "wconn", None) if kernel is not None else None
    if wconn is not None:
        try:
            since = (datetime.now(timezone.utc) - timedelta(days=7)).strftime(
                "%Y-%m-%dT%H:%M:%S"
            )
            delta = wconn.execute(
                """
                SELECT status, count(*) AS n FROM tasks
                 WHERE created_at >= ? GROUP BY status
                """,
                (since,),
            ).fetchall()
            ctx["holding_delta_7d"] = {r["status"]: r["n"] for r in delta}
            needs = wconn.execute(
                "SELECT count(*) AS n FROM tasks WHERE status='needs_input'"
            ).fetchone()
            ctx["needs_input_total"] = int(needs["n"]) if needs else 0
        except sqlite3.Error:
            pass

    # Pending OB-*/EA-* items: draft objectives in the holding graph + draft clauses.
    def _pending_items():
        graph, _report = _graph_qa(root, "holding")
        drafts = [
            n.qid for n in graph.entities.values()
            if n.kind in ("objective", "initiative")
            and str(getattr(n, "state", "")) in ("draft", "proposed")
        ]
        return drafts[:20]

    ctx["pending_objectives"] = _safe(_pending_items, [])
    ctx["pending_ea_clauses"] = _count_draft_clauses(root)
    return ctx


def _count_draft_clauses(root: Path, limit: int = 50) -> int:
    """Count draft EA-* clauses across holding + venture/service contract files."""
    paths = TopologyPaths(root)
    roots = [paths.holding, *paths.ventures.glob("*"), *paths.services.glob("*")]
    n = 0
    for repo in roots:
        cp = repo / "external_actions.contract.toml"
        if not cp.is_file():
            continue
        try:
            contract = tomllib.loads(cp.read_text(encoding="utf-8"))
        except Exception:
            continue
        for c in contract.get("clauses") or []:
            if isinstance(c, dict) and str(c.get("status", "draft")) == "draft":
                n += 1
                if n >= limit:
                    return n
    return n


def _tier_context(root: Path, kernel: Any, trigger: EvolutionTrigger) -> dict[str, Any]:
    if trigger.altitude == "emp":
        return _emp_context(root, kernel, trigger)
    if trigger.altitude == "hod":
        return _hod_context(root, kernel, trigger)
    return _ceo_context(root, kernel, trigger)


# ── missing-process proposal materialization (HOD tier) ──────────────────────

def _next_pr_id(processes_dir: Path) -> str:
    mx = 0
    if processes_dir.is_dir():
        for p in processes_dir.glob("PR-*.md"):
            m = re.match(r"PR-(\d+)", p.name)
            if m:
                mx = max(mx, int(m.group(1)))
    return f"PR-{mx + 1:03d}"


def _slugify(text: str, limit: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return (s[:limit].rstrip("-") or "process")


def _propose_missing_processes(
    root: Path, proposals: list[dict[str, Any]], *, dry_run: bool = False
) -> list[dict[str, Any]]:
    """Materialize `missing_process_proposals` as `state="proposed"` PR-* records.

    Never activates anything: the record is a draft proposal for the HOD/Board,
    exactly like a hand-authored `processes/PR-NNN-*.md`. Idempotent — a
    proposal whose objective is already referenced by an existing PR file is
    reported `already_proposed` and skipped.
    """
    paths = TopologyPaths(root)
    out: list[dict[str, Any]] = []
    for prop in proposals:
        if not isinstance(prop, dict):
            continue
        ns = str(prop.get("repo") or "")
        resolved = _repo_scope_for_slug(root, ns.split(":")[-1] if ":" in ns else ns)
        if resolved is None:
            out.append({"proposal": prop, "action": "skipped_unresolved_repo",
                        "repo": ns})
            continue
        _scope, repo_root = resolved
        obj_qid = str(prop.get("objective_id") or "")
        obj_local = obj_qid.split(":")[-1]
        proc_dir = repo_root / "processes"
        existing = ""
        if proc_dir.is_dir():
            for p in proc_dir.glob("PR-*.md"):
                try:
                    if obj_local and obj_local in p.read_text(encoding="utf-8"):
                        existing = p.name
                        break
                except OSError:
                    continue
        if existing:
            out.append({"proposal": prop, "action": "already_proposed",
                        "file": existing})
            continue
        lane = str(prop.get("suggested_lane") or "agent")
        mode = "deterministic" if lane == "script" else "agentic"
        pr_id = _next_pr_id(proc_dir)
        title = str(prop.get("title") or obj_local or "missing process")
        fname = f"{pr_id}-{_slugify(title)}.md"
        entry = {
            "proposal": prop,
            "action": "created" if not dry_run else "would_create",
            "repo": str(repo_root),
            "file": str(proc_dir / fname),
            "process_id": pr_id,
            "objective_id": obj_local,
            "mode": mode,
        }
        if not dry_run:
            proc_dir.mkdir(parents=True, exist_ok=True)
            rationale = str(prop.get("rationale") or "").replace('"', "'")
            body = (
                "---\n"
                f'id: "{pr_id}"\n'
                'kind: "process"\n'
                'state: "proposed"\n'
                f'title: "{title.replace(chr(34), chr(39))}"\n'
                'owner_role: "hod"\n'
                f'objective_ids: ["{obj_local}"]\n'
                f'mode: "{mode}"\n'
                'entrypoint: ""\n'
                'step_kinds: []\n'
                'schedule_or_trigger: ""\n'
                'telemetry_schema: ""\n'
                'report_path: ""\n'
                'contract_clause_id: ""\n'
                'external_action: false\n'
                'adr_ids: []\n'
                'guard_ids: []\n'
                "---\n\n"
                f"# {pr_id} — {title}\n\n"
                "Proposed by HOD evolution intake "
                f"(missing_process_proposals, DAG leaf objective `{obj_qid}`).\n\n"
                f"Rationale: {rationale}\n"
            )
            (proc_dir / fname).write_text(body, encoding="utf-8")
        out.append(entry)
    return out


# ── agentic dispatch circuit breaker ─────────────────────────────────────────

def _dispatch_counts(evo_db: Path) -> dict[str, int]:
    day = _iso_day(_utcnow())
    try:
        conn = sqlite3.connect(f"file:{evo_db.resolve()}?mode=ro", uri=True)
        rows = conn.execute(
            "SELECT bucket, count FROM evolution_dispatch_daily WHERE day_utc=?",
            (day,),
        ).fetchall()
        conn.close()
        return {r[0]: int(r[1]) for r in rows}
    except sqlite3.Error:
        return {}


def _bump_dispatch(evo_db: Path, bucket: str) -> None:
    day = _iso_day(_utcnow())
    evo_db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(evo_db), timeout=30, isolation_level=None)
    try:
        conn.execute(_DISPATCH_SCHEMA)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT INTO evolution_dispatch_daily (day_utc, bucket, count) VALUES (?,?,1) "
            "ON CONFLICT(day_utc, bucket) DO UPDATE SET count = count + 1",
            (day, bucket),
        )
        conn.execute("COMMIT")
    finally:
        conn.close()


def _dispatch_bucket(trigger: EvolutionTrigger) -> str:
    if trigger.altitude == "ceo":
        return "ceo"
    dept = str(trigger.scope_id).partition(":")[0]
    return f"dept:{dept}"


def _dispatch_cap(evo_cfg: dict[str, Any], trigger: EvolutionTrigger) -> int:
    if trigger.altitude == "ceo":
        return int(evo_cfg.get("max_agentic_evo_per_day_ceo") or 0)
    return int(evo_cfg.get("max_agentic_evo_per_day_dept") or 0)


def _try_agentic_dispatch(
    root: Path,
    kernel: Any,
    trigger: EvolutionTrigger,
    brief_md: str,
    evo_cfg: dict[str, Any],
    evo_db: Path,
    *,
    dry_run: bool,
) -> dict[str, Any]:
    """Decide whether this due trigger may spawn agentic evolution work.

    Deterministic intake NEVER pays for an LLM: with
    `auto_dispatch_agentic_evo=false` (the default) the answer is always
    `brief_only_disabled`. When armed, the daily per-dept / CEO caps are
    enforced against `evolution_dispatch_daily` and excess triggers are
    reported `cap_blocked` with the exact reason.
    """
    if not bool(evo_cfg.get("auto_dispatch_agentic_evo")):
        return {"action": "brief_only_disabled",
                "reason": "auto_dispatch_agentic_evo=false — $0 deterministic intake"}
    if kernel is None or getattr(kernel, "readonly", False):
        return {"action": "brief_only_no_kernel",
                "reason": "no writable kernel — brief artifact only"}
    bucket = _dispatch_bucket(trigger)
    cap = _dispatch_cap(evo_cfg, trigger)
    used = _dispatch_counts(evo_db).get(bucket, 0)
    if cap <= 0 or used >= cap:
        return {"action": "cap_blocked", "bucket": bucket, "cap": cap, "used": used,
                "reason": f"daily agentic evolution cap reached for {bucket} "
                          f"({used}/{cap})"}
    if dry_run:
        return {"action": "would_dispatch", "bucket": bucket, "cap": cap, "used": used}

    pref = f"evolution:{trigger.scope_key}"
    existing = kernel.wconn.execute(
        "SELECT id FROM tasks WHERE stage IS NULL AND task_class='evolution' "
        "AND project_ref=? AND status IN ('open','blocked','waiting','needs_input') LIMIT 1",
        (pref,),
    ).fetchone()
    if existing is not None:
        return {"action": "already_queued", "task_id": existing["id"], "bucket": bucket}
    dept_arg = None
    if trigger.altitude in ("emp", "hod") and trigger.scope_id:
        cand = trigger.scope_id.split(":", 1)[0]
        try:
            kernel.org.dept(cand)
            dept_arg = cand
        except Exception:
            dept_arg = None
    w = kernel.work.add_work(
        f"Evolution: {trigger.scope_key} ({trigger.reason})",
        brief_md,
        dept=dept_arg,
        project_ref=pref,
        task_class="evolution",
        source="kernel",
        priority=1 if trigger.priority == "critical" else 2,
        lane="full",
        expand=True,
    )
    _bump_dispatch(evo_db, bucket)
    return {"action": "dispatched", "task_id": w["id"], "bucket": bucket,
            "used_after": used + 1, "cap": cap}


# ── the intake entry point ────────────────────────────────────────────────────

def _scope_matches(trigger: EvolutionTrigger, scope: str | None) -> bool:
    if not scope:
        return True
    s = str(scope).strip()
    if not s or s == "all":
        return True
    return (s == trigger.altitude or s in trigger.scope_key
            or s in trigger.scope_id or s == trigger.scope_id)


def run_intake(
    home: Path | str,
    *,
    scope: str | None = None,
    dry_run: bool = False,
    kernel: Any = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """One deterministic N-ops intake pass. $0 LLM by construction.

    For every due evolution trigger (respecting `[evolution]` N-ops cadences
    and cooldowns via `scheduler.evaluate_due`):
      1. compile the tier-appropriate fresh-init brief with real context,
      2. persist it under `var/reports/evolution/` (content-deduped),
      3. for HOD triggers, materialize missing-process `PR-*` proposals,
      4. decide agentic dispatch under the daily caps (default: never),
      5. mark the review completed so cooldowns apply (skipped on dry-run).
    """
    root = Path(home)
    cfg, cfg_errors = load_control_config(root / "holon.toml")
    evo_cfg = cfg["evolution"]
    policy = EvolutionPolicy(**evolution_policy_kwargs(evo_cfg))
    evo_db = default_evolution_db_path(root)

    # Cross-venture immune clusters feed the CEO tier (same merge as cycle.py).
    signals: dict[str, dict[str, Any]] = {}
    imm_db = default_immune_db_path(root)
    clusters = _safe(
        lambda: detect_cross_venture_clusters(imm_db, min_ventures=2,
                                               include_closed=False, readonly=True),
        [],
    )
    if clusters:
        signals["ceo:holding"] = {"cross_venture_clusters": len(clusters)}

    due = evaluate_due(evo_db, now=now, signals=signals, policy=policy, readonly=True)
    due = [t for t in due if _scope_matches(t, scope)]

    reports_dir = intake_reports_dir(root)
    briefs: list[dict[str, Any]] = []
    proposals_out: list[dict[str, Any]] = []
    dispatch_out: list[dict[str, Any]] = []
    day = _iso_day(now or _utcnow())

    for trig in due:
        ctx = _tier_context(root, kernel, trig)
        cold = trig.mode == "cold_start"
        brief_md = compile_evolution_brief(
            trig.altitude, trig.scope_id, ctx, cold_start=cold,
        )
        safe_scope = re.sub(r"[^A-Za-z0-9_.-]+", "-", trig.scope_key)
        brief_path = reports_dir / f"{day}-{safe_scope}.md"
        changed = True
        if brief_path.is_file():
            try:
                changed = brief_path.read_text(encoding="utf-8") != brief_md
            except OSError:
                changed = True
        entry: dict[str, Any] = {
            "scope_key": trig.scope_key,
            "altitude": trig.altitude,
            "scope_id": trig.scope_id,
            "reason": trig.reason,
            "mode": trig.mode,
            "priority": trig.priority,
            "cold_start": cold,
            "brief_path": str(brief_path),
            "brief_bytes": len(brief_md.encode("utf-8")),
            "brief_changed": changed,
        }
        if not dry_run and changed:
            reports_dir.mkdir(parents=True, exist_ok=True)
            brief_path.write_text(brief_md, encoding="utf-8")
        entry["brief_written"] = bool(not dry_run and changed)
        briefs.append(entry)

        if trig.altitude == "hod":
            proposals = ctx.get("missing_process_proposals") or []
            if proposals:
                proposals_out.extend(
                    _propose_missing_processes(root, proposals, dry_run=dry_run)
                )

        disp = _try_agentic_dispatch(
            root, kernel, trig, brief_md, evo_cfg, evo_db, dry_run=dry_run,
        )
        disp["scope_key"] = trig.scope_key
        dispatch_out.append(disp)

        if not dry_run:
            record_review_completed(evo_db, trig.altitude, trig.scope_id, now=now)

    return {
        "home": str(root),
        "evaluated_at": (now or _utcnow()).astimezone(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "scope_filter": scope,
        "dry_run": bool(dry_run),
        "config_errors": cfg_errors,
        "evolution_config": {
            "emp_ops_n": policy.emp_ops_n,
            "hod_ops_n": policy.hod_ops_n,
            "ceo_ops_n": policy.ceo_ops_n,
            "emp_cooldown_m": policy.emp_cooldown_m,
            "hod_cooldown_h": policy.hod_cooldown_h,
            "ceo_cooldown_h": policy.ceo_cooldown_h,
            "auto_dispatch_agentic_evo": bool(evo_cfg.get("auto_dispatch_agentic_evo")),
            "max_agentic_evo_per_day_dept": int(evo_cfg.get("max_agentic_evo_per_day_dept") or 0),
            "max_agentic_evo_per_day_ceo": int(evo_cfg.get("max_agentic_evo_per_day_ceo") or 0),
        },
        "due_count": len(due),
        "briefs": briefs,
        "process_proposals": proposals_out,
        "dispatch": dispatch_out,
        "llm_calls": 0,
    }


def intake_status(home: Path | str, *, scope: str | None = None) -> dict[str, Any]:
    """Read-only intake/evolution status snapshot for `holon evolve status`."""
    root = Path(home)
    cfg, cfg_errors = load_control_config(root / "holon.toml")
    evo_cfg = cfg["evolution"]
    evo_db = default_evolution_db_path(root)
    scopes = list_scopes(evo_db, readonly=True)
    if scope:
        scopes = [s for s in scopes if scope in s.get("scope_key", "")
                  or scope in s.get("scope_id", "")]
    reports = intake_reports_dir(root)
    briefs_on_disk = sorted(p.name for p in reports.glob("*.md"))[-20:] if reports.is_dir() else []
    return {
        "evolution_config": {
            "emp_ops_n": evo_cfg.get("emp_ops_n"),
            "hod_ops_n": evo_cfg.get("hod_ops_n"),
            "ceo_ops_n": evo_cfg.get("ceo_ops_n"),
            "emp_every_ops": evo_cfg.get("emp_every_ops"),
            "hod_every_ops": evo_cfg.get("hod_every_ops"),
            "ceo_every_ops": evo_cfg.get("ceo_every_ops"),
            "auto_dispatch_agentic_evo": bool(evo_cfg.get("auto_dispatch_agentic_evo")),
            "max_agentic_evo_per_day_dept": int(evo_cfg.get("max_agentic_evo_per_day_dept") or 0),
            "max_agentic_evo_per_day_ceo": int(evo_cfg.get("max_agentic_evo_per_day_ceo") or 0),
        },
        "config_errors": cfg_errors,
        "tracked_scopes": len(scopes),
        "scopes": scopes[:50],
        "dispatch_today": _dispatch_counts(evo_db),
        "briefs_on_disk": briefs_on_disk,
    }


__all__ = [
    "intake_reports_dir",
    "intake_status",
    "run_intake",
]
