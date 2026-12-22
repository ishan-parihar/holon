"""Boardroom Pack Engine & Session Protocol (`holon.planes.governance.board`).

Layer: L3 (`holon.planes.governance.board`).

Deterministically (`$0` tokens) compiles immutable weekly Boardroom snapshots under
`$HOLON_HOME/holding/board/packs/<BP-YYYY-WNN>/` aggregating Phase 3 objective gaps,
Phase 4 signed contract audits & deduplicated `board_gate_requests`, and Phase 5
immune clusters, crystallization leverage, and CEO kernel mutation history.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from holon.core.secrets import is_sensitive_path
from holon.core.topology import TopologyPaths, layout_mode
from holon.graph import dag as dag_engine
from holon.graph import loader as graph_loader
from holon.graph import qa_auditor
from holon.graph import validator as graph_validator
from holon.graph.models import ProcessTelemetry
from holon.planes.evolution.constitutional_gate import (
    default_kernel_gate_db_path,
    list_mutations,
)
from holon.planes.evolution.crystallize import (
    autonomy_leverage_report,
    default_crystallize_db_path,
    list_trials,
)
from holon.planes.governance.contract_audit import (
    ContractAuditReport,
    audit_workspace_contracts,
)
from holon.planes.governance.gate_queue import (
    decide_request,
    default_gate_db_path,
    list_requests,
)
from holon.planes.immune.incidents import (
    default_immune_db_path,
    detect_cross_venture_clusters,
    list_incidents,
)

BOARD_DECISIONS: tuple[str, ...] = ("approve", "defer", "reject", "amend")
_DECISION_TO_GATE: dict[str, str] = {
    "approve": "approved",
    "defer": "deferred",
    "reject": "rejected",
    "amend": "deferred",
}
_FM_STATE_RE = re.compile(r"^(state\s*:\s*)(['\"]?)([A-Za-z0-9_-]+)(['\"]?)([ \t]*)$", re.MULTILINE)
_FM_BLOCK_RE = re.compile(r"^---\r?\n(.*?)\r?\n---(\r?\n|$)", re.DOTALL)


def _iso_now(now: datetime | None = None) -> str:
    dt = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _board_root(home: Path) -> Path:
    return TopologyPaths(home).holding / "board"


def _packs_dir(home: Path) -> Path:
    return TopologyPaths(home).board_packs


def _decisions_log_path(home: Path) -> Path:
    return _board_root(home) / "decisions.jsonl"


def _minutes_path(home: Path) -> Path:
    return _board_root(home) / "BOARD_MINUTES.md"


def _default_pack_id(now: datetime) -> str:
    iso_year, iso_week, _ = now.isocalendar()
    return f"BP-{iso_year}-W{iso_week:02d}"


def _unique_pack_id(packs_dir: Path, base_id: str) -> str:
    """Return an unused immutable pack ID, auto-suffixing `-02`, `-03`, ... if needed."""
    if not (packs_dir / base_id).exists():
        return base_id
    seq = 2
    while (packs_dir / f"{base_id}-{seq:02d}").exists():
        seq += 1
    return f"{base_id}-{seq:02d}"


def _load_previous_pack(packs_dir: Path) -> dict[str, Any] | None:
    if not packs_dir.is_dir():
        return None
    candidates = sorted(
        (p for p in packs_dir.iterdir() if p.is_dir() and (p / "board_pack.json").is_file()),
        key=lambda p: p.name,
    )
    if not candidates:
        return None
    try:
        return json.loads((candidates[-1] / "board_pack.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _read_tail_lines(path: Path, max_lines: int = 30) -> str:
    if not path.is_file():
        return ""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-max_lines:]).strip()


def _disk_health(home: Path) -> dict[str, Any]:
    target = home if home.exists() else home.parent
    try:
        usage = shutil.disk_usage(target)
        free_pct = round((usage.free / usage.total * 100.0) if usage.total else 0.0, 2)
        level = "error" if free_pct < 10.0 else ("warning" if free_pct < 15.0 else "ok")
        return {"free_pct": free_pct, "free_gb": round(usage.free / (1024**3), 2), "level": level}
    except OSError as exc:
        return {"free_pct": None, "level": "unknown", "error": str(exc)}


def _shared_service_roi(home: Path) -> list[dict[str, Any]]:
    tp = TopologyPaths(home)
    services: dict[str, dict[str, Any]] = {}
    if tp.services.is_dir():
        for child in sorted(tp.services.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            spec: dict[str, Any] = {}
            spec_file = child / "service.toml"
            if spec_file.is_file():
                try:
                    spec = tomllib.loads(spec_file.read_text(encoding="utf-8"))
                except Exception:
                    spec = {}
            raw_feeds = spec.get("feeds", [])
            feed_names = [
                f.get("name", str(f)) if isinstance(f, dict) else str(f)
                for f in (raw_feeds if isinstance(raw_feeds, list) else [])
            ]
            services[child.name] = {
                "service": child.name,
                "feeds": feed_names,
                "subscribers": [],
            }
    if tp.ventures.is_dir():
        for child in sorted(tp.ventures.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            vt_file = child / "venture.toml"
            if not vt_file.is_file():
                continue
            try:
                vt = tomllib.loads(vt_file.read_text(encoding="utf-8"))
            except Exception:
                continue
            subs = vt.get("subscribed_services", [])
            if isinstance(subs, list):
                for s in subs:
                    sname = s.get("service", "") if isinstance(s, dict) else str(s)
                    if sname in services and child.name not in services[sname]["subscribers"]:
                        services[sname]["subscribers"].append(child.name)
    return list(services.values())


def _rag_badge(score: float, errors: int) -> str:
    if errors > 0 or score < 60.0:
        return "RED"
    if score < 85.0:
        return "AMBER"
    return "GREEN"


def _telemetry_objects(rows: list[dict[str, Any]]) -> list[ProcessTelemetry]:
    by_proc: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        pid = str(r.get("process_qid") or r.get("process_id") or "").strip()
        if pid:
            by_proc.setdefault(pid, []).append(r)
    out: list[ProcessTelemetry] = []
    for pid, grp in sorted(by_proc.items()):
        runs = sum(max(1, int(r.get("runs", 1) or 1)) if "runs" in r else 1 for r in grp)
        passed = sum(
            (max(1, int(r.get("runs", 1) or 1)) if "runs" in r else 1)
            for r in grp
            if str(r.get("status", "ok")).lower() in ("ok", "done", "passed", "success")
        )
        toks = sum(float(r.get("tokens_in", 0) or 0) for r in grp)
        cost = sum(float(r.get("cost_usd", r.get("cost", 0)) or 0) for r in grp)
        out.append(ProcessTelemetry(
            process_qid=pid,
            runs=runs,
            pass_rate=(passed / runs) if runs else 0.0,
            avg_tokens_in=(toks / runs) if runs else 0.0,
            avg_cost=(cost / runs) if runs else 0.0,
        ))
    return out


def _build_decision_queue(
    pack_id: str,
    *,
    pending_gates: list[dict[str, Any]],
    graph: Any,
    audit_report: ContractAuditReport,
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    idx = 1

    def _add(item: dict[str, Any]) -> None:
        nonlocal idx
        did = f"D-{idx:02d}"
        idx += 1
        item["id"] = did
        item["command"] = f'holon board decide {pack_id} {did} approve "reviewed"'
        items.append(item)

    for req in pending_gates:
        _add({
            "source": "gate_queue",
            "kind": req.get("action_kind", "external_action"),
            "repo": req.get("repo", ""),
            "target_id": req.get("target_id", ""),
            "gate_request_id": req.get("id", ""),
            "process_id": req.get("process_id", ""),
            "reason_code": req.get("reason_code", ""),
            "hit_count": int(req.get("hit_count", 1) or 1),
            "summary": req.get("summary", ""),
            "context": (
                f"Blocked {req.get('hit_count', 1)}x ({req.get('reason_code', 'unknown')}) "
                f"on process `{req.get('process_id') or '-'}`."
            ),
            "blast_radius": "external" if "external" in str(req.get("action_kind", "")) else "governance",
            "recommendation": "Verify clause/script hash and approve or defer with rationale.",
            "evidence_ref": "evidence/gate_queue.json",
        })

    for node in sorted(graph.entities.values(), key=lambda n: n.qid):
        if node.kind == "objective" and node.state in ("draft", "proposed"):
            repo_root = graph.repos.get(node.ns)
            obj_abs = ""
            if node.path:
                cand = Path(node.path)
                if cand.is_absolute():
                    obj_abs = str(cand)
                elif repo_root is not None:
                    obj_abs = str((repo_root / cand).resolve())
            _add({
                "source": "objective",
                "kind": "objective_approval",
                "repo": node.ns,
                "target_id": node.qid,
                "objective_qid": node.qid,
                "objective_path": obj_abs,
                "summary": f"Approve {node.state} objective {node.qid}: {node.title}",
                "context": (
                    f"Level={node.fields.get('level', 'unit')}, "
                    f"horizon={node.fields.get('horizon') or node.fields.get('time_bound') or 'unset'}."
                ),
                "blast_radius": "objective_scope",
                "recommendation": "Approve if SMART fields and inverse_failure are falsifiable; else amend.",
                "evidence_ref": "evidence/gap_report.json",
            })

    for f in audit_report.findings:
        if f.code == "GAP_SPEND_POLICY":
            _add({
                "source": "spend_exception",
                "kind": "spend_approval",
                "repo": f.repo,
                "target_id": f.entity_id,
                "summary": f.message,
                "context": f.remediation,
                "blast_radius": "financial",
                "recommendation": "Keep constitutional max_spend_usd = 0.0 unless ROI is proven.",
                "evidence_ref": "evidence/gap_report.json",
            })

    return items


def _clip_markdown(sections: list[tuple[str, str, int]], budget_chars: int) -> str:
    """Assemble markdown sections obeying `budget_chars`, trimming lowest-priority tails first.

    Each tuple is `(title, body, priority)` where lower priority number = higher importance.
    Never drops section headers or Decision Queue before verbose diagnostics are trimmed.
    """
    full = "\n\n".join(body for _, body, _ in sections).rstrip() + "\n"
    if len(full) <= budget_chars:
        return full

    # Iteratively truncate lowest-priority (highest priority integer) sections.
    mutable = [[title, body, prio] for title, body, prio in sections]
    order = sorted(range(len(mutable)), key=lambda i: -mutable[i][2])
    notice = "\n... (truncated to fit board pack budget; inspect evidence/*.json)"

    for idx in order:
        current = "\n\n".join(item[1] for item in mutable).rstrip() + "\n"
        overflow = len(current) - budget_chars
        if overflow <= 0:
            break
        body = mutable[idx][1]
        header = body.splitlines()[0] if body else f"## {mutable[idx][0]}"
        min_keep = min(len(body), len(header) + len(notice) + 1)
        new_len = max(min_keep, len(body) - overflow - len(notice) - 1)
        if new_len < len(body):
            cut = body[:new_len].rsplit("\n", 1)[0]
            if len(cut) < len(header):
                cut = header
            mutable[idx][1] = cut + notice

    out = "\n\n".join(item[1] for item in mutable).rstrip() + "\n"
    if len(out) > budget_chars:
        out = out[: max(0, budget_chars - 16)].rstrip() + "\n... (clipped)\n"
    return out


def generate_board_pack(
    home: Path | str,
    *,
    pack_id: str | None = None,
    budget_chars: int = 24000,
    now: datetime | None = None,
    telemetry_rows: list[dict[str, Any]] | None = None,
    slo_snapshot: dict[str, Any] | None = None,
    write_files: bool = True,
) -> dict[str, Any]:
    """Compile an immutable Boardroom Pack under `$HOLON_HOME/holding/board/packs/<pack_id>/`."""
    root = Path(home)
    dt = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    stamp = _iso_now(dt)

    packs_dir = _packs_dir(root)
    base_id = str(pack_id).strip() if pack_id else _default_pack_id(dt)
    resolved_id = _unique_pack_id(packs_dir, base_id) if write_files else base_id
    prev_pack = _load_previous_pack(packs_dir)

    rows = list(telemetry_rows or [])
    tel_objs = _telemetry_objects(rows)

    # Read-only pulls across Phases 3, 4, and 5.
    graph = graph_loader.load_workspace_graph(root)
    gap_report = graph_validator.validate_workspace(graph, telemetry=tel_objs)
    qa_data = qa_auditor.build_qa_report(graph, gap_report)
    audit_report = audit_workspace_contracts(root, now_dt=dt)

    gate_db = default_gate_db_path(root)
    pending_gates = list_requests(gate_db, status="pending", readonly=True)

    immune_db = default_immune_db_path(root)
    all_incidents = list_incidents(immune_db, status="all", readonly=True)
    clusters = detect_cross_venture_clusters(
        immune_db, min_ventures=2, include_closed=False, readonly=True,
    )

    crys_db = default_crystallize_db_path(root)
    all_trials = list_trials(crys_db, status=None, readonly=True)
    graduated_trials = [t for t in all_trials if t.get("status") == "graduated"]
    leverage = autonomy_leverage_report(rows, graduated_trials)

    kg_db = default_kernel_gate_db_path(root)
    mutations = list_mutations(kg_db, status=None, readonly=True)

    service_roi = _shared_service_roi(root)
    disk = (slo_snapshot or {}).get("disk") or _disk_health(root)
    total_cost = round(sum(float(r.get("cost_usd", r.get("cost", 0)) or 0) for r in rows), 4)
    prev_align = ((prev_pack or {}).get("scorecard") or {}).get("overall_alignment")
    uninit_repos = sorted(ns for ns, sc in gap_report.scores.items() if not getattr(sc, "initialized", True))
    align_now = (
        round(float(gap_report.overall_score.total), 1)
        if gap_report.overall_score.total is not None
        else None
    )
    align_label = f"{align_now}/100" if align_now is not None else "N/A (0 OB-*)"
    align_delta = (
        f"{align_now - float(prev_align):+.1f}"
        if (align_now is not None and prev_align is not None)
        else ("baseline" if align_now is not None else "n/a")
    )

    decisions = _build_decision_queue(
        resolved_id,
        pending_gates=pending_gates,
        graph=graph,
        audit_report=audit_report,
    )

    # Compute per-repo error counts for R/A/G table.
    repo_errs: dict[str, int] = {}
    for f in gap_report.findings:
        if f.severity == "error":
            repo_errs[f.repo] = repo_errs.get(f.repo, 0) + 1
    for f in audit_report.findings:
        if f.severity == "error":
            repo_errs[f.repo] = repo_errs.get(f.repo, 0) + 1

    # Section 1: Executive Delta & SLO Scorecard
    s1_lines = [
        f"# Board Pack `{resolved_id}`",
        "",
        f"Generated: `{stamp}` | Layout: `{layout_mode(root)}` | Budget: `{budget_chars}` chars",
        "",
        "## 1. Executive Delta & SLO Scorecard",
        "",
        "| Metric | Current | Delta / Target |",
        "|---|---|---|",
        f"| Overall Alignment | {align_label} | {align_delta} |",
        f"| Total Runs (window) | {leverage['total_runs']} | det={leverage['deterministic_runs']} / agent={leverage['agentic_runs']} |",
        f"| Autonomy Leverage | {leverage['leverage_pct']:.1f}% | est saved=${leverage['est_cost_saved_usd']:.4f} |",
        f"| Window Spend (USD) | ${total_cost:.4f} | cap=$0.00 default |",
        f"| Open Immune Incidents | {sum(1 for i in all_incidents if i.get('status') in ('open', 'investigating'))} | clusters={len(clusters)} |",
        f"| Pending Board Decisions | {len(decisions)} | gate_queue={len(pending_gates)} |",
        f"| Disk Free | {disk.get('free_pct', 'n/a')}% | status={disk.get('level', 'unknown')} |",
    ]
    if slo_snapshot:
        s1_lines.append(
            f"| SLO Snapshot | doctor_err={slo_snapshot.get('doctor_err', 0)} "
            f"| err_rate={slo_snapshot.get('error_rate', 0.0)} tick_s={slo_snapshot.get('tick_s', 'n/a')} |"
        )
    if prev_pack:
        s1_lines.append(f"\n_Compared against previous pack `{prev_pack.get('pack_id', '?')}`._")

    # Section 2: Holding Objective Tree Status
    s2_lines = ["## 2. Holding Objective Tree Status", ""]
    obj_rows = [
        n for n in sorted(graph.entities.values(), key=lambda x: x.qid)
        if n.kind in ("initiative", "objective")
    ]
    if obj_rows:
        s2_lines.append("| ID | Repo | Kind | State | R/A/G | Title |")
        s2_lines.append("|---|---|---|---|---|---|")
        for n in obj_rows:
            sc_obj = gap_report.scores.get(n.ns, gap_report.overall_score)
            rag = _rag_badge(sc_obj.total if sc_obj.total is not None else 0.0, repo_errs.get(n.ns, 0))
            s2_lines.append(f"| `{n.qid}` | `{n.ns}` | {n.kind} | {n.state} | {rag} | {n.title} |")
    else:
        s2_lines.append("No initiatives or objectives indexed yet.")

    # Section 3: Alignment & Gap Matrix
    by_code = gap_report.findings_by_code()
    s3_lines = [
        "## 3. Alignment & Gap Matrix",
        "",
        "| Repo | Score | Cov | SMART | Guard | Zero-Orphan | Errors | Warnings |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for ns, sc in sorted(gap_report.scores.items()):
        errs = sum(1 for f in gap_report.findings if f.repo == ns and f.severity == "error")
        warns = sum(1 for f in gap_report.findings if f.repo == ns and f.severity == "warning")
        score_str = f"{sc.total:.1f}" if sc.total is not None else "N/A (0 OB-*)"
        s3_lines.append(
            f"| `{ns}` | {score_str} | {sc.coverage:.0f} | {sc.smart_clarity:.0f} | "
            f"{sc.guard_coverage:.0f} | {sc.zero_orphan:.0f} | {errs} | {warns} |"
        )
    s3_lines.append("")
    s3_lines.append(
        f"Gap counts: COVERAGE={len(by_code.get('GAP_COVERAGE', ()))}, "
        f"AMBIGUITY={len(by_code.get('GAP_AMBIGUITY', ()))}, "
        f"ORPHAN={len(by_code.get('GAP_ORPHAN', ()))}, "
        f"GUARD={len(by_code.get('GAP_GUARD', ()))}, "
        f"CRYSTALLIZE={len(by_code.get('GAP_CRYSTALLIZE', ()))}, "
        f"CONTRACT_AUDIT_ERR={audit_report.error_count}, WARN={audit_report.warning_count}."
    )
    if gap_report.findings or audit_report.findings:
        s3_lines.append("")
        for f in sorted(gap_report.findings, key=lambda x: (x.severity != "error", x.code, x.entity_id))[:12]:
            s3_lines.append(f"- `[{f.severity.upper()} {f.code}]` `{f.repo}` `{f.entity_id}`: {f.message}")
        for cf in audit_report.findings[:6]:
            s3_lines.append(f"- `[{cf.severity.upper()} {cf.code}]` `{cf.repo}` `{cf.entity_id}`: {cf.message}")

    # DAG engine view (Phase 13B): critical path, bottlenecks, frontier, proposals.
    dag_idx = dag_engine.build(graph)
    dag_cp = dag_engine.critical_path(dag_idx)
    dag_bottlenecks = dag_engine.top_bottlenecks(dag_idx, limit=8)
    dag_frontier = dag_engine.execution_frontier(dag_idx)
    dag_attainment = dag_engine.compute_attainment(dag_idx)
    dag_proposals = dag_engine.missing_process_proposals(dag_idx)
    dag_measured = sum(1 for r in dag_attainment.values() if r["attainment"] is not None)
    dag_unmeasured = len(dag_attainment) - dag_measured

    # Phase 23A KPI honesty view: probe-state census, 7d series deltas, and the
    # OB track split (outcome vs hygiene/reliability). All read-only; the series
    # DB is a derived store, so a missing file simply yields zero trends.
    from holon.graph import kpi_runner as _kpi_runner  # L1, lazy: no import cycle

    kpi_health: dict[str, int] = {
        "ok": 0, "miss": 0, "stale": 0, "unmeasured": 0,
        "error": 0, "paused": 0, "unconfigured": 0,
    }
    probe_nodes = sorted(
        (n for n in graph.entities.values() if n.kind == "probe"),
        key=lambda n: (n.ns, n.id))
    for p in probe_nodes:
        s = dag_engine.kpi_probe_status(p)
        kpi_health[s] = kpi_health.get(s, 0) + 1
    kpi_trends: list[tuple[Any, dict[str, Any]]] = []
    for p in probe_nodes:
        tr = _kpi_runner.get_kpi_trend(root, p.ns, p.id, window_days=7)
        if tr["samples"]:
            kpi_trends.append((p, tr))
    unmeasured_gaps = [f for f in gap_report.findings if f.code == "GAP_UNMEASURED"]
    ob_tracks: dict[str, list[Any]] = {"outcome": [], "hygiene": [], "reliability": []}
    for n in graph.entities.values():
        if n.kind == "objective" and n.state in dag_engine.NON_TERMINAL_STATES:
            ob_tracks.setdefault(dag_engine.objective_track(n), []).append(n)

    # Section 4: Decision Queue (highest priority — human-gated ONLY)
    s4_lines = ["## 4. Decision Queue (Human-Gated Only)", ""]
    if decisions:
        for d in decisions:
            s4_lines.append(f"### `{d['id']}` — {d['summary']}")
            s4_lines.append(f"- Repo: `{d['repo']}` | Target: `{d['target_id']}` | Blast radius: `{d['blast_radius']}`")
            s4_lines.append(f"- Context: {d['context']}")
            s4_lines.append(f"- Recommendation: {d['recommendation']} (evidence: `{d['evidence_ref']}`)")
            s4_lines.append(f"- Command: `{d['command']}`")
            s4_lines.append("")
    else:
        s4_lines.append("Queue clear — no human-gated decisions pending.")

    # Section 3b: DAG Critical Path & Missing-Process Proposals
    s3b_lines = [
        "## 3b. DAG Critical Path & Missing-Process Proposals",
        "",
        f"- Critical path: **{dag_cp['length']}** node(s)"
        + (f" — `{' -> '.join(dag_cp['chain'][:10])}`" + (" ..." if len(dag_cp["chain"]) > 10 else "")
           if dag_cp["chain"] else " — (empty DAG)"),
        (
            f"- Frontier: {dag_frontier['counts']['ready']} ready | "
            f"{dag_frontier['counts']['missing_infra']} blocked_by_missing_infra | "
            f"{dag_frontier['counts']['waiting']} waiting_on_deps"
        ),
        f"- Attainment: {dag_measured} measured / {dag_unmeasured} N/A (no KPI data) "
        f"| Cycles: {len(dag_cp.get('cycles') or [])} | Depth violations: {len(dag_engine.depth_violations(dag_idx))}",
        "",
        "Top bottlenecks (building/fixing unblocks the most downstream work):",
    ]
    if dag_bottlenecks:
        s3b_lines.append("| Node | Kind | Repo | Unblocks | Objectives | Repos |")
        s3b_lines.append("|---|---|---|---|---|---|")
        for b in dag_bottlenecks[:8]:
            s3b_lines.append(
                f"| `{b['qid']}` | {b['kind']} | `{b['ns']}` | {b['downstream_count']} | "
                f"{b['objectives_unlocked']} | {len(b['repos_affected'])} |"
            )
    else:
        s3b_lines.append("- (no bottleneck nodes)")
    s3b_lines.append("")
    s3b_lines.append(f"Missing-process proposals ({len(dag_proposals)} leaf OB-* with 0 enacting P-*):")
    if dag_proposals:
        for prop in dag_proposals[:10]:
            s3b_lines.append(
                f"- `{prop['objective_id']}` [{prop['repo']}] {prop['title']} "
                f"→ `{prop['suggested_lane']}` lane (model={prop['mental_model']}, "
                f"blocks {prop['blocking_downstream_count']} downstream)"
            )
        if len(dag_proposals) > 10:
            s3b_lines.append(f"- ... +{len(dag_proposals) - 10} more (see `evidence/dag.json`)")
    else:
        s3b_lines.append("- (none — every leaf objective has an enacting process)")

    # KPI Health Summary + 7d deltas + GAP_UNMEASURED + OB track split (23A).
    s3b_lines.append("")
    s3b_lines.append(
        "- KPI health: "
        f"ok={kpi_health['ok']} miss={kpi_health['miss']} stale={kpi_health['stale']} "
        f"unmeasured={kpi_health['unmeasured']} error={kpi_health['error']}"
        + (f" paused={kpi_health['paused']}" if kpi_health["paused"] else "")
        + (f" unconfigured={kpi_health['unconfigured']}" if kpi_health["unconfigured"] else ""))
    if kpi_trends:
        s3b_lines.append("- 7d KPI deltas (`var/telemetry/kpi_series.db`):")
        for p, tr in kpi_trends[:10]:
            latest, prev = tr.get("latest") or {}, tr.get("prev") or {}
            delta = tr.get("delta")
            if delta is not None:
                s3b_lines.append(
                    f"  - `{p.id}` ({p.ns}): Δ7d={delta:+.2f} "
                    f"({prev.get('actual')} → {latest.get('actual')}, n={tr['samples']})")
            else:
                s3b_lines.append(
                    f"  - `{p.id}` ({p.ns}): 7d n={tr['samples']} (delta n/a)")
        if len(kpi_trends) > 10:
            s3b_lines.append(f"  - ... +{len(kpi_trends) - 10} more")
    if unmeasured_gaps:
        ids = ", ".join(f"`{f.entity_id}`" for f in unmeasured_gaps[:10])
        s3b_lines.append(
            f"- GAP_UNMEASURED ({len(unmeasured_gaps)}): {ids}"
            + (" ..." if len(unmeasured_gaps) > 10 else ""))
    track_parts = []
    for t in ("outcome", "hygiene", "reliability"):
        obs = ob_tracks.get(t) or []
        if not obs:
            continue
        meas = sum(1 for n in obs
                   if (dag_attainment.get(n.qid) or {}).get("attainment") is not None)
        track_parts.append(f"{t}={len(obs)} ({meas} measured)")
    if track_parts:
        s3b_lines.append("- OB tracks: " + " | ".join(track_parts))

    # Section 5: Autonomous Changes FYI
    s5_lines = ["## 5. Autonomous Changes FYI (No Approval Needed)", ""]
    s5_lines.append(
        f"- Crystallized scripts graduated: **{len(graduated_trials)}** "
        f"(est tokens saved={leverage['est_tokens_saved']}, est cost saved=${leverage['est_cost_saved_usd']:.4f})."
    )
    for tr in graduated_trials[:6]:
        s5_lines.append(
            f"  - `{tr.get('id')}` `{tr.get('repo')}` `{tr.get('process_id')}` -> script (fallback=agent)"
        )
    promoted = [m for m in mutations if m.get("status") == "promoted"]
    rolled = [m for m in mutations if m.get("status") == "rolled_back"]
    s5_lines.append(f"- CEO kernel mutations: promoted={len(promoted)}, rolled_back={len(rolled)}, total={len(mutations)}.")
    for m in mutations[:6]:
        tag = m.get("rollback_tag") or "-"
        s5_lines.append(f"  - `{m.get('id')}` [{m.get('status')}] branch=`{m.get('branch')}` tag=`{tag}`")

    # Section 6: Cross-Venture Leverage & Shared-Service ROI
    s6_lines = ["## 6. Cross-Venture Leverage & Shared-Service ROI", ""]
    if service_roi:
        s6_lines.append("| Service | Feeds | Subscribing Ventures |")
        s6_lines.append("|---|---|---|")
        for s in service_roi:
            subs = ", ".join(s["subscribers"]) if s["subscribers"] else "(none)"
            feeds = ", ".join(s["feeds"]) if s["feeds"] else "(none)"
            s6_lines.append(f"| `{s['service']}` | {feeds} | {subs} |")
    else:
        s6_lines.append("No shared services detected under `services/`.")
    s6_lines.append("")
    if clusters:
        s6_lines.append(f"Cross-venture immune clusters ({len(clusters)}):")
        for cl in clusters[:6]:
            repos = ", ".join(cl.get("repos", ()))
            s6_lines.append(
                f"- `{cl.get('failure_class')}` across `{repos}` (hits={cl.get('total_hits', 0)}): {cl.get('normalized_sig', '')}"
            )
    else:
        s6_lines.append("Cross-venture immune clusters: none.")

    sections = [
        ("Executive Delta", "\n".join(s1_lines), 1),
        ("Objective Tree", "\n".join(s2_lines), 4),
        ("Alignment Matrix", "\n".join(s3_lines), 3),
        ("DAG Critical Path", "\n".join(s3b_lines), 3),
        ("Decision Queue", "\n".join(s4_lines), 0),
        ("Autonomous FYI", "\n".join(s5_lines), 2),
        ("Shared-Service ROI", "\n".join(s6_lines), 5),
    ]
    markdown = _clip_markdown(sections, budget_chars)

    evidence = {
        "gap_report.json": {
            "gap_report": gap_report.to_dict(),
            "qa_summary": qa_data.get("summary", {}),
            "contract_audit": audit_report.to_dict(),
        },
        "gate_queue.json": {"pending": pending_gates},
        "immune_clusters.json": {"clusters": clusters, "total_incidents": len(all_incidents)},
        "autonomy_leverage.json": {"leverage": leverage, "graduated_trials": graduated_trials},
        "kernel_mutations.json": {"mutations": mutations},
        "dag.json": {
            "critical_path": dag_cp,
            "top_bottlenecks": dag_bottlenecks,
            "frontier": dag_frontier,
            "attainment": dag_attainment,
            "missing_process_proposals": dag_proposals,
            "kpi_health": kpi_health,
            "kpi_trends": [
                {"kpi_id": p.id, "ns": p.ns, **{k: tr[k] for k in
                 ("samples", "delta", "latest", "prev", "consecutive_misses")}}
                for p, tr in kpi_trends
            ],
            "unmeasured_gaps": [f.to_dict() for f in unmeasured_gaps],
            "depth_violations": [
                {"qid": q, "depth": d} for q, d in dag_engine.depth_violations(dag_idx)
            ],
        },
    }

    pack_json: dict[str, Any] = {
        "schema_version": 1,
        "pack_id": resolved_id,
        "generated_at": stamp,
        "home": str(root),
        "layout_mode": layout_mode(root),
        "budget_chars": budget_chars,
        "markdown_chars": len(markdown),
        "scorecard": {
            "overall_alignment": align_now,
            "alignment_label": align_label,
            "uninitialized_repos": uninit_repos,
            "alignment_delta": align_delta,
            "total_runs": leverage["total_runs"],
            "deterministic_runs": leverage["deterministic_runs"],
            "agentic_runs": leverage["agentic_runs"],
            "leverage_pct": leverage["leverage_pct"],
            "est_tokens_saved": leverage["est_tokens_saved"],
            "est_cost_saved_usd": leverage["est_cost_saved_usd"],
            "window_cost_usd": total_cost,
            "open_incidents": sum(1 for i in all_incidents if i.get("status") in ("open", "investigating")),
            "cross_venture_clusters": len(clusters),
            "pending_decisions": len(decisions),
            "contract_errors": audit_report.error_count,
            "contract_warnings": audit_report.warning_count,
            "disk": disk,
        },
        "decisions": decisions,
        "autonomous_fyi": {
            "graduated_trials": len(graduated_trials),
            "mutations_total": len(mutations),
            "mutations_promoted": len(promoted),
            "mutations_rolled_back": len(rolled),
        },
        "shared_services": service_roi,
        "dag": {
            "critical_path_length": dag_cp["length"],
            "critical_path": dag_cp["chain"],
            "cycles": dag_cp.get("cycles") or [],
            "frontier": dag_frontier["counts"],
            "attainment_measured": dag_measured,
            "attainment_unmeasured": dag_unmeasured,
            "kpi_health": kpi_health,
            "unmeasured_gaps": len(unmeasured_gaps),
            "top_bottlenecks": dag_bottlenecks[:5],
            "missing_process_proposals": len(dag_proposals),
        },
        "evidence_files": sorted(evidence.keys()),
    }

    pack_dir = packs_dir / resolved_id
    if write_files:
        ev_dir = pack_dir / "evidence"
        ev_dir.mkdir(parents=True, exist_ok=True)
        (pack_dir / "BOARD_PACK.md").write_text(markdown, encoding="utf-8")
        (pack_dir / "board_pack.json").write_text(json.dumps(pack_json, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        for fname, data in evidence.items():
            (ev_dir / fname).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return {
        "pack_id": resolved_id,
        "pack_dir": str(pack_dir),
        "markdown": markdown,
        "board_pack": pack_json,
        "evidence": evidence,
    }


def list_board_packs(home: Path | str) -> list[dict[str, Any]]:
    """List generated Boardroom Packs (newest first, strictly read-only)."""
    packs_dir = _packs_dir(Path(home))
    if not packs_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for child in sorted(packs_dir.iterdir(), key=lambda p: p.name, reverse=True):
        if not child.is_dir():
            continue
        meta_file = child / "board_pack.json"
        if not meta_file.is_file():
            continue
        try:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        out.append({
            "pack_id": data.get("pack_id", child.name),
            "generated_at": data.get("generated_at", ""),
            "overall_alignment": (data.get("scorecard") or {}).get("overall_alignment"),
            "pending_decisions": (data.get("scorecard") or {}).get("pending_decisions", 0),
            "markdown_chars": data.get("markdown_chars", 0),
            "pack_dir": str(child),
        })
    return out


def load_board_pack(home: Path | str, pack_id: str) -> dict[str, Any]:
    """Load one immutable Boardroom Pack (strictly read-only)."""
    pack_dir = _packs_dir(Path(home)) / pack_id
    if not pack_dir.is_dir():
        raise FileNotFoundError(f"board pack not found: {pack_id}")
    md_path = pack_dir / "BOARD_PACK.md"
    json_path = pack_dir / "board_pack.json"
    return {
        "pack_id": pack_id,
        "pack_dir": str(pack_dir),
        "markdown": md_path.read_text(encoding="utf-8") if md_path.is_file() else "",
        "board_pack": json.loads(json_path.read_text(encoding="utf-8")) if json_path.is_file() else {},
    }


def render_boardroom_prompt(pack_dir: Path | str, *, minutes_tail_lines: int = 25) -> str:
    """Compile the cold-start Boardroom session prompt from `pack_dir`."""
    pdir = Path(pack_dir)
    md_path = pdir / "BOARD_PACK.md"
    json_path = pdir / "board_pack.json"
    if not md_path.is_file():
        raise FileNotFoundError(f"BOARD_PACK.md not found in {pdir}")
    pack_md = md_path.read_text(encoding="utf-8")
    meta = json.loads(json_path.read_text(encoding="utf-8")) if json_path.is_file() else {}
    pack_id = meta.get("pack_id", pdir.name)
    minutes_file = pdir.parent.parent / "BOARD_MINUTES.md"
    minutes_tail = _read_tail_lines(minutes_file, max_lines=minutes_tail_lines)

    decisions = meta.get("decisions", [])
    cmd_lines = [
        f"- `{d['id']}`: `holon board decide {pack_id} {d['id']} <approve|defer|reject|amend> \"<note>\"`"
        for d in decisions
    ]
    parts = [
        "# Holon Boardroom Session (Cold-Start Protocol)",
        "",
        "You are chairing the Holding Boardroom review. Review only the pack below and",
        "prior minutes tail. Record each ruling using the explicit decision commands.",
        "Do NOT approve spend > $0.00 or unverified external actions without evidence.",
        "",
    ]
    if minutes_tail:
        parts.extend(["## Prior Board Minutes (Tail)", "", minutes_tail, ""])
    parts.extend([pack_md.rstrip(), "", "## Decision Recording Commands", ""])
    if cmd_lines:
        parts.extend(cmd_lines)
    else:
        parts.append("No pending decisions require commands in this pack.")
    return "\n".join(parts).rstrip() + "\n"


def _refuse_sensitive(path: Path, root: Path | None = None) -> None:
    """Defense-in-depth (`E315` parity): refuse to read/inline sensitive or `.env` files."""
    rel = path.name
    if root is not None:
        try:
            rel = path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel = path.as_posix()
    hit, reason = is_sensitive_path(rel)
    if hit:
        raise PermissionError(f"E315 refused sensitive file in board pack ({reason}): {rel}")


def _transition_objective_state(obj_path: Path, new_state: str) -> tuple[bool, str]:
    """Safely transition a draft/proposed objective markdown file's frontmatter `state`."""
    _refuse_sensitive(obj_path)
    if not obj_path.is_file():
        return False, f"objective file not found: {obj_path}"
    text = obj_path.read_text(encoding="utf-8")
    m = _FM_BLOCK_RE.match(text)
    if not m:
        return False, f"missing YAML frontmatter in {obj_path}"
    fm = m.group(1)
    sm = _FM_STATE_RE.search(fm)
    if not sm:
        return False, f"missing `state:` field in frontmatter of {obj_path}"
    old_state = sm.group(3).strip().lower()
    if old_state not in ("draft", "proposed"):
        return False, f"objective state is {old_state!r}, expected draft/proposed"
    new_fm = _FM_STATE_RE.sub(lambda mm: f"{mm.group(1)}{mm.group(2)}{new_state}{mm.group(4)}{mm.group(5)}", fm, count=1)
    updated = text[: m.start(1)] + new_fm + text[m.end(1) :]
    obj_path.write_text(updated, encoding="utf-8")
    return True, f"{old_state} -> {new_state}"


def _last_decision_hash(log_path: Path) -> str:
    if not log_path.is_file():
        return "0" * 64
    lines = [ln for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return "0" * 64
    try:
        return str(json.loads(lines[-1]).get("record_hash", "0" * 64))
    except json.JSONDecodeError:
        return "0" * 64


def record_board_decision(
    home: Path | str,
    pack_id: str,
    item_id: str,
    decision: str,
    note: str,
    *,
    actor_altitude: str = "chair",
    signing_key: bytes | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Record a Chair/Board decision on a pack item, updating gate queue, OB state & audit chain."""
    alt = str(actor_altitude or "").strip().lower()
    if alt not in ("chair", "board"):
        raise PermissionError(
            f"record_board_decision denied for altitude {actor_altitude!r}; only chair/board may decide",
        )
    dec = str(decision or "").strip().lower()
    if dec not in BOARD_DECISIONS:
        raise ValueError(f"invalid decision {decision!r}; expected one of {BOARD_DECISIONS}")

    root = Path(home)
    loaded = load_board_pack(root, pack_id)
    decisions = (loaded.get("board_pack") or {}).get("decisions", [])
    item = next((d for d in decisions if d.get("id") == item_id), None)
    if item is None:
        raise KeyError(f"decision item {item_id!r} not found in pack {pack_id!r}")

    stamp = _iso_now(now)
    note_clean = str(note or "").strip()
    effects: dict[str, Any] = {}

    gate_req_id = str(item.get("gate_request_id") or "").strip()
    if gate_req_id:
        gate_db = default_gate_db_path(root)
        gate_note = f"AMEND: {note_clean}" if dec == "amend" else note_clean
        updated_req = decide_request(
            gate_db,
            gate_req_id,
            _DECISION_TO_GATE[dec],
            gate_note,
            actor_altitude=alt,
        )
        effects["gate_request"] = {"id": gate_req_id, "status": updated_req["status"]}

    obj_path_raw = str(item.get("objective_path") or "").strip()
    if item.get("source") == "objective" and obj_path_raw:
        if dec == "approve":
            ok, detail = _transition_objective_state(Path(obj_path_raw), "approved")
            effects["objective_transition"] = {"path": obj_path_raw, "ok": ok, "detail": detail}
        else:
            effects["objective_transition"] = {"path": obj_path_raw, "ok": True, "detail": "unchanged"}

    # Append hash-chained record to holding/board/decisions.jsonl.
    log_path = _decisions_log_path(root)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    prev_hash = _last_decision_hash(log_path)
    record_body: dict[str, Any] = {
        "prev_hash": prev_hash,
        "pack_id": pack_id,
        "item_id": item_id,
        "source": item.get("source", ""),
        "repo": item.get("repo", ""),
        "target_id": item.get("target_id", ""),
        "decision": dec,
        "note": note_clean,
        "decided_by": alt,
        "decided_at": stamp,
        "effects": effects,
    }
    canon = json.dumps(record_body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    record_hash = hashlib.sha256(canon.encode("utf-8")).hexdigest()
    record_body["record_hash"] = record_hash
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record_body, sort_keys=True) + "\n")

    # Update BOARD_MINUTES.md.
    minutes_file = _minutes_path(root)
    if not minutes_file.is_file():
        minutes_file.write_text(
            "# Board Minutes\n\n| Timestamp | Pack | Item | Target | Decision | By | Note |\n|---|---|---|---|---|---|---|\n",
            encoding="utf-8",
        )
    safe_note = note_clean.replace("|", "\\|").replace("\n", " ")
    row = f"| `{stamp}` | `{pack_id}` | `{item_id}` | `{item.get('target_id', '')}` | **{dec}** | `{alt}` | {safe_note} |\n"
    with minutes_file.open("a", encoding="utf-8") as fh:
        fh.write(row)

    _ = signing_key  # reserved for optional external signature attachment
    return record_body


__all__ = [
    "BOARD_DECISIONS",
    "generate_board_pack",
    "list_board_packs",
    "load_board_pack",
    "record_board_decision",
    "render_boardroom_prompt",
]
