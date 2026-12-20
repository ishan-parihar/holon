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


def _find_process(graph: WorkspaceGraph, process_id: str, ns: str | None = None):
    want = process_id.strip()
    # Scoped callers (dept reports) must resolve within their own namespace:
    # bare ids like `PR-003` exist in every repo, and the unscoped suffix
    # match below used to return the alphabetically-first repo's node —
    # attributing another scope's process (and its mode drift) to this row.
    if ns:
        for n in graph.entities.values():
            if (n.kind == "process" and n.ns == ns
                    and (n.id == want or n.qid == want)):
                return n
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
    ns: str | None = None,
) -> ProcessReport:
    """Assemble one ProcessReport. `run_stats` keys: runs, lane (str) or
    lane_distribution (dict), success_rate, failure_classes, avg_duration_s,
    avg_tokens, last_run_at, attainment_delta, deterministic_runs."""
    node = _find_process(graph, process_id, ns=ns)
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
    if process_mode_drift(rep.mode_declared, rep.mode_observed):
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
            run_stats=run_stats, findings=findings, ns=n.ns,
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


# Observed-mode vocabulary: the work lane maps onto the process `mode:` vocabulary the
# reports compare against. `script` is the kernel running a command with no body —
# deterministic execution; `fast`/`full` wake an agent — agentic. This is the same split
# the validator's `_AGENTIC_LANES` applies, so a declared-deterministic process observed
# running agentic bodies surfaces as drift rather than silence.
_LANE_TO_MODE = {"script": "deterministic", "fast": "agentic", "full": "agentic"}


def load_run_stats(conn) -> dict[str, dict]:
    """Observed per-process run stats from one shard's `runs` table (read-only).

    Keys are the plan body's `process_id`, falling back to the work's `project_ref` —
    the same identifiers `collect_process_report` looks up by `node.id`/`node.qid`.
    Until Sprint 5's first live runs this function had no caller: `dept report` and
    `process report` accepted `run_stats`/`telemetry` parameters that nothing populated,
    so every process reported `run_count = 0` / `N/A` forever regardless of the ledger.
    """
    try:
        rows = conn.execute(
            "SELECT r.status, r.duration_s, r.tokens_in, r.tokens_out, r.ended_at, r.failure_class,"
            " t.root_id, w.lane, w.project_ref"
            " FROM runs r JOIN tasks t ON t.id = r.task_id JOIN tasks w ON w.id = t.root_id"
        ).fetchall()
    except Exception:
        return {}
    plan_stmt = ("SELECT o.body FROM outputs o JOIN tasks p ON p.id = o.task_id "
                 "WHERE p.root_id = ? AND p.stage = 'plan' AND o.kind = 'plan' "
                 "AND coalesce(o.superseded, 0) = 0 ORDER BY o.created_at DESC LIMIT 1")
    pid_for_root: dict[str, str] = {}

    def _pid(root_id: str, project_ref) -> str:
        if root_id not in pid_for_root:
            pid = ""
            try:
                r = conn.execute(plan_stmt, (root_id,)).fetchone()
                if r:
                    pid = str((json.loads(r[0] or "{}") or {}).get("process_id") or "").strip()
            except Exception:
                pid = ""
            pid_for_root[root_id] = pid
        return pid_for_root[root_id] or str(project_ref or "").strip()

    agg: dict[str, dict] = {}
    for status, dur, tin, tout, ended, fclass, root_id, lane, pref in rows:
        pid = _pid(str(root_id or ""), pref)
        if not pid:
            continue
        a = agg.setdefault(pid, {"runs": 0, "succeeded": 0, "lanes": {}, "det": 0,
                                 "failures": set(), "dur": [], "tok": [], "last": ""})
        a["runs"] += 1
        if status == "succeeded":
            a["succeeded"] += 1
        mode = _LANE_TO_MODE.get(str(lane or ""), str(lane or "unknown"))
        a["lanes"][mode] = a["lanes"].get(mode, 0) + 1
        if mode == "deterministic":
            a["det"] += 1
        if fclass:
            a["failures"].add(str(fclass))
        if dur is not None:
            a["dur"].append(float(dur))
        toks = (tin or 0) + (tout or 0)
        if toks:
            a["tok"].append(float(toks))
        if ended and str(ended) > a["last"]:
            a["last"] = str(ended)

    out: dict[str, dict] = {}
    for pid, a in agg.items():
        lane_dist = a["lanes"]
        dominant = max(lane_dist.items(), key=lambda kv: kv[1])[0] if lane_dist else ""
        out[pid] = {
            "runs": a["runs"],
            "succeeded": a["succeeded"],
            "success_rate": round(a["succeeded"] / a["runs"], 4) if a["runs"] else None,
            "lane": dominant,
            "lane_distribution": lane_dist,
            "deterministic_runs": a["det"],
            "failure_classes": sorted(a["failures"]),
            "avg_duration_s": round(sum(a["dur"]) / len(a["dur"]), 3) if a["dur"] else None,
            "avg_tokens": round(sum(a["tok"]) / len(a["tok"]), 1) if a["tok"] else None,
            "last_run_at": a["last"],
        }
    return out


# Observed agentic lanes — the same vocabulary the validator's `_AGENTIC_LANES`
# applies to `stats["lane"]` (which `load_run_stats` has already mapped through
# `_LANE_TO_MODE`, so "agentic" is the dominant-mode spelling that reaches here).
_OBSERVED_AGENTIC = frozenset({"agent", "agentic", "fast", "full"})


def process_mode_drift(mode_declared: str, observed_lane: str) -> bool:
    """The ONE drift rule every surface shares (Sprint 8 Task 8.1):
    a process declaring `mode: deterministic` whose dominant observed lane is
    agentic. `brief`, `dept report`, `process report`, `/api/v1/deck` and
    `/api/v1/topology` must all count drift through this predicate — the web
    projection previously invented its own (and silently counted 0)."""
    if str(mode_declared or "").strip().lower() != "deterministic":
        return False
    return str(observed_lane or "").strip().lower() in _OBSERVED_AGENTIC


def _stats_for_node(node, run_stats: dict | None) -> dict | None:
    """Best-effort run_stats lookup for a graph process node — the same key
    set `collect_process_report` and the validator's `_run_stats_for` try."""
    if not run_stats:
        return None
    keys = [node.qid, node.id,
            str(node.fields.get("entrypoint") or ""),
            str(node.fields.get("entry") or ""),
            str(node.fields.get("name") or "")]
    for key in keys:
        key = str(key or "").strip()
        if not key:
            continue
        hit = run_stats.get(key) or run_stats.get(key.lower())
        if isinstance(hit, dict):
            return hit
    return None


def drifted_processes(graph, run_stats: dict | None, *, ns: str | None = None) -> list[str]:
    """QIDs of processes in `ns` (default: whole graph) currently in mode drift
    — declared `deterministic`, observed dominant lane agentic."""
    out: list[str] = []
    for n in sorted(graph.entities.values(), key=lambda x: x.qid):
        if n.kind != "process" or n.state in ("retired", "deprecated"):
            continue
        if ns and n.ns != ns:
            continue
        mode = str(n.fields.get("mode") or n.fields.get("lane") or "").strip()
        stats = _stats_for_node(n, run_stats)
        observed = str((stats or {}).get("lane") or "")
        if process_mode_drift(mode, observed):
            out.append(n.qid)
    return out


def run_rollup(stats: dict | None) -> dict:
    """Scope/estate-level rollup aggregated FROM `load_run_stats` output, so
    `brief`, `dept report`, `process report` and the web projections all agree
    on `total_runs`/`success_rate`/`deterministic_ratio` by construction.

    Canonical definitions (the ones `load_run_stats` already implements):
    - `total_runs`: every ledger run attributed to a declared process
      (plan-body `process_id`, falling back to `project_ref`).
    - `success_rate`: `succeeded / total_runs` — `abandoned`/`running` rows
      count in the denominator (they consumed the slot); the old web KPI
      excluded them and reported a flattering 1.0.
    - `deterministic_ratio`: runs whose root-task lane maps to `deterministic`
      via `_LANE_TO_MODE`, over `total_runs`.
    """
    stats = stats or {}
    total = sum(int(s.get("runs") or 0) for s in stats.values())
    succ = sum(int(s.get("succeeded") or 0) for s in stats.values())
    det = sum(int(s.get("deterministic_runs") or 0) for s in stats.values())
    return {
        "total_runs": total,
        "succeeded": succ,
        "success_rate": round(succ / total, 4) if total else None,
        "deterministic_runs": det,
        "deterministic_ratio": round(det / total, 4) if total else None,
        "processes_with_runs": sum(1 for s in stats.values() if s.get("runs")),
    }


def scope_run_rollup(conn) -> dict:
    """`run_rollup(load_run_stats(conn))` — one call for web projections."""
    return run_rollup(load_run_stats(conn))


def run_rollup_for_scope(home, scope: str | None) -> dict:
    """`scope_run_rollup` over the shard `scope` names; `{}`-rollup (all zero,
    rates None) when the shard is missing — same honesty as `run_stats_for_scope`."""
    try:
        from holon.core.shards import ShardRouter
        scope = scope or "holding"
        role, slug = "holding", None
        if scope.startswith("venture:"):
            role, slug = "venture", scope.split(":", 1)[1]
        elif scope.startswith("service:"):
            role, slug = "service", scope.split(":", 1)[1]
        router = ShardRouter(Path(home))
        conn = (router.venture_db(slug, readonly=True) if role == "venture"
                else router.service_db(slug, readonly=True) if role == "service"
                else router.holding_db(readonly=True))
        try:
            return scope_run_rollup(conn)
        finally:
            conn.close()
    except Exception:
        return run_rollup({})


def run_stats_for_scope(home, scope: str | None) -> dict[str, dict]:
    """`load_run_stats` over the shard `scope` names (`venture:`/`service:`/holding).

    Read-only connections only — a report must never mint a shard. A missing or
    unreadable shard degrades to `{}` (the report then says N/A, honestly).
    """
    try:
        from holon.core.shards import ShardRouter
        scope = scope or "holding"
        role, slug = "holding", None
        if scope.startswith("venture:"):
            role, slug = "venture", scope.split(":", 1)[1]
        elif scope.startswith("service:"):
            role, slug = "service", scope.split(":", 1)[1]
        router = ShardRouter(Path(home))
        conn = (router.venture_db(slug, readonly=True) if role == "venture"
                else router.service_db(slug, readonly=True) if role == "service"
                else router.holding_db(readonly=True))
        try:
            return load_run_stats(conn)
        finally:
            conn.close()
    except Exception:
        return {}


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
