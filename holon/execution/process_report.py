"""Standardized process-level report (Sprint 3 spine, Task 3.3).

Layer: L2 (`holon.execution.process_report`). Reads the federated objective
graph (L1) plus caller-supplied telemetry/run stats and emits one canonical
`ProcessReport` per `PR-*`/`P-*` process — honest `None`/`"N/A"` when
`run_count == 0`, never a fabricated 0% or 100%.

Reports persist under `<HOLON_HOME>/var/reports/processes/<scope>/<id>.{json,md}`
— runtime output, never committed to a repo.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from holon.graph.models import GapFinding, ProcessTelemetry, WorkspaceGraph


@dataclass
class ProcessReport:
    process_id: str
    scope: str
    objective_ids: list[str] = field(default_factory=list)
    mode_declared: str = ""
    mode_observed: str = ""
    lane_distribution: dict[str, int] = field(default_factory=dict)
    run_count: int = 0
    success_rate: float | None = None
    failure_classes: list[str] = field(default_factory=list)
    avg_duration_s: float | None = None
    avg_tokens: float | None = None
    deterministic_ratio: float | None = None
    last_run_at: str = ""
    attainment_delta: float | None = None
    guard_status: str = "unknown"
    qa_findings: list[dict] = field(default_factory=list)
    crystallization_score: float | None = None
    report_generated_at: str = ""
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "process_id": self.process_id,
            "scope": self.scope,
            "objective_ids": self.objective_ids,
            "mode_declared": self.mode_declared or "N/A",
            "mode_observed": self.mode_observed or "N/A",
            "lane_distribution": self.lane_distribution or {},
            "run_count": self.run_count,
            "success_rate": self.success_rate,
            "failure_classes": self.failure_classes,
            "avg_duration_s": self.avg_duration_s,
            "avg_tokens": self.avg_tokens,
            "deterministic_ratio": self.deterministic_ratio,
            "last_run_at": self.last_run_at or "N/A",
            "attainment_delta": self.attainment_delta,
            "guard_status": self.guard_status,
            "qa_findings": self.qa_findings,
            "crystallization_score": self.crystallization_score,
            "report_generated_at": self.report_generated_at,
            "notes": self.notes,
        }


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _find_process(graph: WorkspaceGraph, process_id: str):
    want = process_id.strip()
    for n in graph.entities.values():
        if n.kind != "process":
            continue
        if n.id == want or n.qid == want or n.qid.endswith(":" + want):
            return n
    return None


def _objective_ids(graph: WorkspaceGraph, qid: str) -> list[str]:
    ids: list[str] = []
    for rel in ("objective_ids", "enacts"):
        for e in graph.outgoing(qid, rel):
            if e.dst not in ids:
                ids.append(e.dst)
    return ids


def _guard_status(graph: WorkspaceGraph, qid: str) -> str:
    for e in graph.outgoing(qid, "guarded_by"):
        g = graph.entities.get(e.dst)
        if g is not None and g.state == "active":
            return "guarded"
    return "unguarded"


def _telemetry_for(node, telemetry: Iterable[ProcessTelemetry] | None) -> ProcessTelemetry | None:
    if not telemetry:
        return None
    for t in telemetry:
        if t.process_qid in (node.qid, node.id):
            return t
    return None


def _crystallization_score(tel: ProcessTelemetry | None, mode: str) -> float | None:
    """0–100 readiness to crystallize an agentic process into a deterministic one."""
    if tel is None or tel.runs <= 0:
        return None
    score = 0.0
    score += min(tel.runs / 10.0, 1.0) * 40.0
    score += min(max(tel.pass_rate, 0.0), 1.0) * 40.0
    score += min(tel.avg_tokens_in / 5000.0, 1.0) * 20.0
    if mode in ("agentic", "agent", "hybrid"):
        score = min(score, 100.0)
    return round(score, 1)


def collect_process_report(
    graph: WorkspaceGraph,
    process_id: str,
    *,
    scope: str,
    telemetry: Iterable[ProcessTelemetry] | None = None,
    run_stats: dict | None = None,
    findings: Iterable[GapFinding] | None = None,
) -> ProcessReport:
    """Assemble one ProcessReport. `run_stats` keys: runs, lane (str) or
    lane_distribution (dict), success_rate, failure_classes, avg_duration_s,
    avg_tokens, last_run_at, attainment_delta, deterministic_runs."""
    node = _find_process(graph, process_id)
    rep = ProcessReport(
        process_id=process_id,
        scope=scope,
        report_generated_at=_now(),
    )
    if node is None:
        rep.notes.append(f"process `{process_id}` not found in the federated graph for scope `{scope}`")
        return rep
    rep.process_id = node.qid
    rep.objective_ids = _objective_ids(graph, node.qid)
    rep.mode_declared = str(node.fields.get("mode") or node.fields.get("lane") or "").strip()
    rep.guard_status = _guard_status(graph, node.qid)

    tel = _telemetry_for(node, telemetry)
    stats = (run_stats or {}).get(node.qid) or (run_stats or {}).get(node.id) or {}

    if tel is not None:
        rep.run_count = int(tel.runs or 0)
        rep.avg_tokens = float(tel.avg_tokens_in) if tel.avg_tokens_in else None
        if rep.run_count > 0:
            rep.success_rate = round(float(tel.pass_rate), 4)
    if stats:
        rep.run_count = int(stats.get("runs") or rep.run_count or 0)
        if stats.get("lane"):
            rep.mode_observed = str(stats["lane"])
        if stats.get("lane_distribution"):
            rep.lane_distribution = {str(k): int(v) for k, v in stats["lane_distribution"].items()}
        elif stats.get("lane"):
            rep.lane_distribution = {str(stats["lane"]): rep.run_count or 1}
        if stats.get("success_rate") is not None and rep.run_count:
            rep.success_rate = round(float(stats["success_rate"]), 4)
        rep.failure_classes = [str(c) for c in stats.get("failure_classes") or []]
        rep.avg_duration_s = stats.get("avg_duration_s")
        rep.avg_tokens = stats.get("avg_tokens", rep.avg_tokens)
        rep.last_run_at = str(stats.get("last_run_at") or "")
        rep.attainment_delta = stats.get("attainment_delta")
        if rep.lane_distribution and rep.run_count:
            det = int(stats.get("deterministic_runs") or rep.lane_distribution.get("deterministic", 0))
            rep.deterministic_ratio = round(det / rep.run_count, 4)
    if rep.run_count == 0:
        rep.notes.append("run_count = 0: success_rate/avg_* honestly reported as null (N/A), not 0%")
    if rep.mode_declared == "deterministic" and rep.mode_observed in ("agent", "agentic", "fast", "full"):
        rep.notes.append(f"mode drift: declared `deterministic`, observed lane `{rep.mode_observed}`")
    if tel is not None:
        rep.crystallization_score = _crystallization_score(tel, rep.mode_declared or rep.mode_observed)

    if findings is not None:
        for f in findings:
            if f.entity_id in (node.qid, node.id):
                rep.qa_findings.append(f.to_dict())
    return rep


def scope_process_reports(
    graph: WorkspaceGraph,
    scope: str,
    *,
    ns: str | None = None,
    telemetry: Iterable[ProcessTelemetry] | None = None,
    run_stats: dict | None = None,
    findings: Iterable[GapFinding] | None = None,
) -> list[ProcessReport]:
    """Reports for every active process node in `ns` (default: whole graph)."""
    reports: list[ProcessReport] = []
    for n in sorted(graph.entities.values(), key=lambda x: x.qid):
        if n.kind != "process" or n.state in ("retired", "deprecated"):
            continue
        if ns and n.ns != ns:
            continue
        reports.append(collect_process_report(
            graph, n.id, scope=scope, telemetry=telemetry,
            run_stats=run_stats, findings=findings,
        ))
    return reports


def render_json(report: ProcessReport) -> str:
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)


def render_markdown(report: ProcessReport) -> str:
    d = report.to_dict()
    lines = [
        f"# Process Report — `{d['process_id']}`",
        "",
        f"- **Scope:** `{d['scope']}`",
        f"- **Objectives:** {', '.join(d['objective_ids']) or '—'}",
        f"- **Mode:** declared `{d['mode_declared']}` / observed `{d['mode_observed']}`",
        f"- **Lane distribution:** {d['lane_distribution'] or 'N/A'}",
        f"- **Runs:** {d['run_count']}",
        f"- **Success rate:** {d['success_rate'] if d['success_rate'] is not None else 'N/A'}",
        f"- **Failure classes:** {', '.join(d['failure_classes']) or '—'}",
        f"- **Avg duration:** {d['avg_duration_s'] if d['avg_duration_s'] is not None else 'N/A'}s",
        f"- **Avg tokens:** {d['avg_tokens'] if d['avg_tokens'] is not None else 'N/A'}",
        f"- **Deterministic ratio:** {d['deterministic_ratio'] if d['deterministic_ratio'] is not None else 'N/A'}",
        f"- **Last run:** {d['last_run_at']}",
        f"- **Attainment delta:** {d['attainment_delta'] if d['attainment_delta'] is not None else 'N/A'}",
        f"- **Guard status:** `{d['guard_status']}`",
        f"- **Crystallization score:** {d['crystallization_score'] if d['crystallization_score'] is not None else 'N/A'}",
        f"- **Generated:** {d['report_generated_at']}",
        "",
    ]
    if d["notes"]:
        lines += ["## Notes", ""] + [f"- {n}" for n in d["notes"]] + [""]
    if d["qa_findings"]:
        lines += ["## QA Findings", ""]
        for f in d["qa_findings"]:
            lines.append(f"- [{f.get('severity', '?').upper()}] {f.get('code')} {f.get('category')}: {f.get('message')}")
        lines.append("")
    return "\n".join(lines)


def report_dir(home: Path | str, scope: str) -> Path:
    safe = scope.replace(":", "-").replace("/", "-")
    return Path(home) / "var" / "reports" / "processes" / safe


def write_report(home: Path | str, report: ProcessReport) -> tuple[Path, Path]:
    """Persist JSON + Markdown under var/reports/. Returns (json_path, md_path)."""
    d = report_dir(home, report.scope)
    d.mkdir(parents=True, exist_ok=True)
    safe_id = report.process_id.replace(":", "-").replace("/", "-")
    jp = d / f"{safe_id}.json"
    mp = d / f"{safe_id}.md"
    jp.write_text(render_json(report) + "\n", encoding="utf-8")
    mp.write_text(render_markdown(report), encoding="utf-8")
    return jp, mp


def build_dept_report(
    graph: WorkspaceGraph,
    scope: str,
    *,
    ns: str | None = None,
    telemetry: Iterable[ProcessTelemetry] | None = None,
    run_stats: dict | None = None,
    report=None,
) -> dict[str, Any]:
    """Dept-level rollup: every process report + graph QA summary for the scope.

    `report` is an optional `GapReport` (from `validator.validate_workspace`);
    when given, its findings feed both the per-process QA lists and the DeptQA
    rollup without re-validating.
    """
    from holon.graph import qa_auditor

    findings = report.findings if report is not None else None
    procs = scope_process_reports(
        graph, scope, ns=ns, telemetry=telemetry, run_stats=run_stats, findings=findings,
    )
    qa = qa_auditor.build_dept_qa(graph, report) if report is not None else {}
    return {
        "scope": scope,
        "ns": ns,
        "processes": [p.to_dict() for p in procs],
        "process_count": len(procs),
        "with_runs": sum(1 for p in procs if p.run_count > 0),
        "mode_drift": [
            p.process_id for p in procs
            if p.notes and any("mode drift" in n for n in p.notes)
        ],
        "qa": qa,
        "generated_at": _now(),
    }
