"""6-Check Deterministic Gap Validator & Alignment Scorer.

Layer: L1 (`holon.graph.validator`, stdlib-only, zero LLM calls, strictly read-only).

Checks:
  1. `GAP_COVERAGE`    — missing automation, broken process entries, blank EA clause, dangling cross-repo refs,
                         genome-v3 SMART bindings, mode drift, missing live automation
  2. `GAP_AMBIGUITY`   — SMART/first-principles/inverse omissions, vague words without numbers, missing KPI/risk, cycles
  3. `GAP_ORPHAN`      — active processes, schedules, live automations, or top-level scripts with zero path to any active objective
  4. `GAP_GUARD`       — unguarded active ADRs (no valid waiver), broken guard targets (`path::func`), unmitigated high/critical risks,
                         external-action processes without a contract clause
  5. `GAP_CRYSTALLIZE` — deterministic crystallization candidates from `ProcessTelemetry`
  6. `GAP_REPORT`      — active processes missing `report_path` or `telemetry_schema`
"""

from __future__ import annotations

import ast
import re
from datetime import date
from pathlib import Path
from typing import Iterable

from holon.graph import dag as dag_engine
from holon.graph.adr_normalize import parse_waiver_status
from holon.graph.models import (
    AlignmentScore,
    GapFinding,
    GapReport,
    GraphNode,
    ProcessTelemetry,
    WorkspaceGraph,
)

DEFAULT_VAGUE_WORDS: frozenset[str] = frozenset({
    "improve", "grow", "better", "optimize", "optimise", "scale",
    "more", "enhance", "fix", "increase", "boost", "streamline",
})

_NUMERIC_TARGET_RE = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:%|x|days?|hrs?|hours?|mins?|minutes?|weeks?|months?|leads?|users?|prs?|commits?|dollars?|inr|usd|eur|k|m)?|[$₹€]\s*\d+|[<>]=?\s*\d+)",
    re.IGNORECASE,
)

_ACTIVE_OBJ_STATES = frozenset({"approved", "active"})
_ACTIVE_PROC_STATES = frozenset({"active", "shadow", "crystallizing"})
_ACTIVE_INIT_STATES = frozenset({"chartered", "committed", "active"})

# genome v3 (schema_version = 3) field sets — mirrored from OB001–OB009 / PR001–PR007 in
# `holon/vendor/genome.py`. The graph layer re-checks them against the *federated* graph
# (cross-repo bindings, live automation) rather than duplicating record-local lint.
_V3_OB_SMART_FIELDS: tuple[str, ...] = (
    "metric", "baseline", "target", "unit", "deadline", "evidence_source",
)
_V3_OB_INVERSION_FIELDS: tuple[str, ...] = ("failure_modes", "anti_goals", "kill_criteria")
_V3_OB_MARKERS: frozenset[str] = frozenset(
    set(_V3_OB_SMART_FIELDS) | set(_V3_OB_INVERSION_FIELDS)
    | {"assumptions", "decomposes_from", "bound_processes", "board_approval_ref", "owner_repo"}
)
_V3_PROC_MARKERS: frozenset[str] = frozenset({
    "mode", "entrypoint", "step_kinds", "schedule_or_trigger", "telemetry_schema",
    "report_path", "contract_clause_id", "external_action", "objective_ids",
    "adr_ids", "guard_ids", "owner_role",
})
_AGENTIC_LANES: frozenset[str] = frozenset({"agent", "agentic", "fast", "full", "llm"})


def _is_truthy(val: object) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in ("true", "1", "yes")


def _non_empty(val: object) -> bool:
    return bool(str(val if val is not None else "").strip())


def _has_numeric_target(*texts: str) -> bool:
    return any(_NUMERIC_TARGET_RE.search(t or "") for t in texts)


def _find_vague_words(texts: Iterable[str], vague_words: frozenset[str]) -> list[str]:
    found: set[str] = set()
    for t in texts:
        for w in re.findall(r"[A-Za-z]+", (t or "").lower()):
            if w in vague_words:
                found.add(w)
    return sorted(found)


def _target_exists(repo_root: Path, target: str) -> tuple[bool, str]:
    """Verify `path` or `path::symbol` exists inside `repo_root` (read-only AST/regex check)."""
    raw = str(target or "").strip()
    if not raw:
        return False, "guard target is empty"
    if "::" in raw:
        rel_file, sym = raw.split("::", 1)
    else:
        rel_file, sym = raw, ""
    fp = repo_root / rel_file
    if not fp.is_file():
        return False, f"target file not found: {rel_file}"
    if not sym:
        return True, ""
    if fp.suffix == ".py":
        src = fp.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(src, filename=str(fp))
            names: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    names.add(node.name)
            if sym in names:
                return True, ""
            return False, f"symbol `{sym}` not found in {rel_file}"
        except SyntaxError:
            if re.search(rf"^\s*(?:async\s+)?(?:def|class)\s+{re.escape(sym)}\b", src, re.M):
                return True, ""
            return False, f"symbol `{sym}` not found in {rel_file} (syntax fallback)"
    text = fp.read_text(encoding="utf-8", errors="replace")
    if sym in text:
        return True, ""
    return False, f"symbol `{sym}` not found in {rel_file}"


def _find_decomposition_cycles(graph: WorkspaceGraph) -> list[list[str]]:
    """Detect cycles in `decomposes_from` edges via iterative/recursive DFS."""
    adj: dict[str, list[str]] = {}
    for e in graph.edges:
        if e.rel == "decomposes_from":
            adj.setdefault(e.src, []).append(e.dst)
    color: dict[str, int] = {}
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen_sets: set[frozenset[str]] = set()

    def _dfs(u: str) -> None:
        color[u] = 1
        stack.append(u)
        for v in sorted(adj.get(u, ())):
            c = color.get(v, 0)
            if c == 1:
                idx = stack.index(v)
                cyc = stack[idx:] + [v]
                sig = frozenset(cyc)
                if sig not in seen_sets:
                    seen_sets.add(sig)
                    cycles.append(cyc)
            elif c == 0:
                _dfs(v)
        stack.pop()
        color[u] = 2

    for node in sorted(adj):
        if color.get(node, 0) == 0:
            _dfs(node)
    return cycles


def _reachable_to_active_goal(graph: WorkspaceGraph) -> set[str]:
    """Return every entity qid with a path to an active objective or initiative."""
    goal_qids = {
        n.qid for n in graph.entities.values()
        if (n.kind == "objective" and n.state in _ACTIVE_OBJ_STATES)
        or (n.kind == "initiative" and n.state in _ACTIVE_INIT_STATES)
    }
    rev: dict[str, set[str]] = {}
    rel_allow = {
        "enacts", "decomposes_from", "aligns_to", "constrains",
        "guards", "measures", "threatens", "mitigates",
        "mitigated_by", "enforced_by",
    }
    for e in graph.edges:
        if e.rel in rel_allow:
            rev.setdefault(e.dst, set()).add(e.src)
            if e.rel in ("constrains", "mitigated_by"):
                rev.setdefault(e.src, set()).add(e.dst)
    # genome v3 bindings count as goal paths for orphan detection. `objective_ids`/
    # `adr_ids`/`guard_ids` run child→parent (same direction as `enacts`); the
    # `bound_*`/`child_ids` conveniences run parent→child, so they are reversed here.
    for e in graph.edges:
        if e.rel in ("objective_ids", "adr_ids", "guard_ids"):
            rev.setdefault(e.dst, set()).add(e.src)
        elif e.rel in ("bound_processes", "bound_objectives", "bound_guards",
                       "bound_adrs", "child_ids"):
            rev.setdefault(e.src, set()).add(e.dst)
    visited = set(goal_qids)
    queue = list(goal_qids)
    while queue:
        cur = queue.pop(0)
        for nxt in rev.get(cur, ()):
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return visited


def _has_active_enacting_process(graph: WorkspaceGraph, obj_qid: str) -> bool:
    for e in graph.incoming(obj_qid, "enacts"):
        proc = graph.entities.get(e.src)
        if proc and proc.kind == "process" and proc.state in _ACTIVE_PROC_STATES:
            return True
    for e in graph.outgoing(obj_qid, "enacted_by"):
        proc = graph.entities.get(e.dst)
        if proc and proc.kind == "process" and proc.state in _ACTIVE_PROC_STATES:
            return True
    # genome v3: `bound_processes:` on an OB-* binds PR-* records directly.
    for e in graph.outgoing(obj_qid, "bound_processes"):
        proc = graph.entities.get(e.dst)
        if proc and proc.kind == "process" and proc.state in _ACTIVE_PROC_STATES:
            return True
    return False


def _is_v3_objective(node: GraphNode, v3_repos: frozenset[str] = frozenset()) -> bool:
    if node.kind != "objective":
        return False
    if any(k in node.fields for k in _V3_OB_MARKERS):
        return True
    # A marker-less OB-* in a schema_version>=3 repo is still a v3 record:
    # sparse drafts omit optional fields but the repo opted into the contract.
    return node.ns in v3_repos and str(node.id).upper().startswith("OB-")


def _is_v3_process(node: GraphNode, v3_repos: frozenset[str] = frozenset()) -> bool:
    if node.kind != "process":
        return False
    if any(k in node.fields for k in _V3_PROC_MARKERS):
        return True
    return node.ns in v3_repos and str(node.id).upper().startswith("PR-")


def _schema3_repos(graph: WorkspaceGraph) -> frozenset[str]:
    """Namespaces whose genome.toml declares schema_version >= 3."""
    import tomllib
    out: set[str] = set()
    for ns, root in graph.repos.items():
        cfg = root / "genome.toml"
        if not cfg.is_file():
            continue
        try:
            data = tomllib.loads(cfg.read_text(encoding="utf-8"))
            if int((data.get("genome") or {}).get("schema_version") or 0) >= 3:
                out.add(ns)
        except Exception:
            continue
    return frozenset(out)


def _field_text(node: GraphNode, *names: str) -> str:
    for n in names:
        v = node.fields.get(n)
        if v is not None and str(v).strip():
            return str(v).strip()
    return ""


def _field_list(node: GraphNode, name: str) -> list[str]:
    v = node.fields.get(name)
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    s = str(v).strip()
    if not s:
        return []
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1]
    return [p.strip().strip('"').strip("'") for p in s.split(",") if p.strip()]


def _norm_name(s: str) -> str:
    base = s.replace("\\", "/").rsplit("/", 1)[-1]
    for suf in (".py", ".sh", ".toml", ".md"):
        if base.endswith(suf):
            base = base[: -len(suf)]
    return base.strip().lower()


def _snapshot_names(runtime_snapshot: dict) -> set[str]:
    """Normalized names of live adopted automations + schedules for orphan matching."""
    names: set[str] = set()
    for coll in ("adopted_automations", "schedules"):
        for item in runtime_snapshot.get(coll) or ():
            if isinstance(item, str):
                names.add(_norm_name(item))
            elif isinstance(item, dict):
                for key in ("name", "unit", "entrypoint", "script", "command", "id", "slug"):
                    v = item.get(key)
                    if v:
                        names.add(_norm_name(str(v)))
    return names


def _run_stats_for(node: GraphNode, run_stats: dict) -> dict | None:
    """Best-effort lookup of observed run stats for a process node."""
    if not run_stats:
        return None
    keys = [node.qid, node.id, _field_text(node, "entrypoint", "entry", "name")]
    keys += [_norm_name(str(k)) for k in keys if k]
    for key in keys:
        if not key:
            continue
        hit = run_stats.get(key) or run_stats.get(_norm_name(str(key)))
        if isinstance(hit, dict):
            return hit
    return None


def _process_match_names(node: GraphNode) -> set[str]:
    names = {_norm_name(node.id), _norm_name(node.qid)}
    for f in ("entrypoint", "entry", "name", "schedule_or_trigger"):
        v = _field_text(node, f)
        if v:
            names.add(_norm_name(v))
    return {n for n in names if n}


def _has_child_objective(graph: WorkspaceGraph, obj_qid: str) -> bool:
    for e in graph.incoming(obj_qid, "decomposes_from"):
        child = graph.entities.get(e.src)
        if child and child.kind == "objective" and child.state not in ("retired",):
            return True
    # genome v3 inverse convenience: `child_ids:` on a parent lists its children.
    for e in graph.outgoing(obj_qid, "child_ids"):
        child = graph.entities.get(e.dst)
        if child and child.kind == "objective" and child.state not in ("retired",):
            return True
    return False


def _clamp_score(val: float) -> float:
    return round(max(0.0, min(100.0, val)), 1)


def _compute_score(
    scope: str,
    findings: list[GapFinding],
    has_missing_index: bool = False,
    *,
    objective_count: int | None = None,
) -> AlignmentScore:
    cov_pen = 0.0
    smart_pen = 0.0
    guard_pen = 0.0
    orphan_pen = 0.0
    fresh_pen = 8.0 if has_missing_index else 0.0

    for f in findings:
        w = 20.0 if f.severity == "error" else (8.0 if f.severity == "warning" else 2.0)
        if f.code == "GAP_COVERAGE":
            cov_pen += w
        elif f.code == "GAP_AMBIGUITY":
            smart_pen += w
        elif f.code == "GAP_GUARD":
            guard_pen += w
            if "expired" in f.category:
                fresh_pen += 15.0
        elif f.code == "GAP_ORPHAN":
            orphan_pen += w
        elif f.code == "GAP_CRYSTALLIZE":
            fresh_pen += 2.0
        elif f.code == "GAP_REPORT":
            fresh_pen += w

    coverage = _clamp_score(100.0 - cov_pen)
    smart_clarity = _clamp_score(100.0 - smart_pen)
    guard_coverage = _clamp_score(100.0 - guard_pen)
    zero_orphan = _clamp_score(100.0 - orphan_pen)
    freshness = _clamp_score(100.0 - fresh_pen)
    if objective_count is not None and objective_count == 0:
        return AlignmentScore(
            scope=scope,
            total=None,
            coverage=0.0,
            smart_clarity=0.0,
            guard_coverage=0.0,
            zero_orphan=zero_orphan,
            freshness=freshness,
            objective_count=0,
            initialized=False,
        )
    total = round(
        0.30 * coverage
        + 0.25 * smart_clarity
        + 0.20 * guard_coverage
        + 0.15 * zero_orphan
        + 0.10 * freshness,
        1,
    )
    return AlignmentScore(
        scope=scope,
        total=total,
        coverage=coverage,
        smart_clarity=smart_clarity,
        guard_coverage=guard_coverage,
        zero_orphan=zero_orphan,
        freshness=freshness,
        objective_count=int(objective_count or 0),
        initialized=True,
    )


def validate_workspace(
    graph: WorkspaceGraph,
    *,
    telemetry: Iterable[ProcessTelemetry] = (),
    vague_words: frozenset[str] = DEFAULT_VAGUE_WORDS,
    min_runs: int = 10,
    min_pass_rate: float = 0.90,
    min_avg_tokens_in: float = 5000.0,
    max_output_variance: float | None = None,
    today: date | None = None,
    runtime_snapshot: dict | None = None,
) -> GapReport:
    """Run all 6 deterministic checks across `graph` without mutating any file.

    `runtime_snapshot` is an optional read-only dict assembled by an L2 caller:
      - `adopted_automations`: list of live automation names/entrypoints (str or dict)
      - `schedules`: list of live schedule names/entrypoints (str or dict)
      - `run_stats`: {process_key: {"lane": ..., "runs": ..., ...}} observed telemetry
    When omitted, the live-backed sub-checks (mode drift, missing automation,
    orphan live automation) are skipped rather than guessed.
    """
    findings: list[GapFinding] = []
    ref_today = today or date.today()
    snap = runtime_snapshot or {}
    snap_names = _snapshot_names(snap) if snap else set()
    snap_run_stats = snap.get("run_stats") or {}
    snap_present = bool(snap)
    tel_map: dict[str, ProcessTelemetry] = {}
    for t in telemetry:
        tel_map[t.process_qid] = t

    has_holding_initiatives = any(
        n.ns == "holding" and n.kind == "initiative" for n in graph.entities.values()
    )
    reachable_goal = _reachable_to_active_goal(graph)
    v3_repos = _schema3_repos(graph)

    # Track script/process paths referenced by active entities (for orphan detection).
    referenced_paths: dict[str, set[str]] = {ns: set() for ns in graph.repos}
    for n in graph.entities.values():
        if n.kind == "process" and n.state in _ACTIVE_PROC_STATES:
            entry = str(n.fields.get("entry") or "").strip()
            if entry:
                referenced_paths.setdefault(n.ns, set()).add(entry.replace("\\", "/"))
        elif n.kind == "guard" and n.state == "active":
            tgt = str(n.fields.get("target") or "").strip().split("::", 1)[0]
            if tgt:
                referenced_paths.setdefault(n.ns, set()).add(tgt.replace("\\", "/"))

    def _emit(code: str, sev: str, cat: str, repo: str, eid: str, msg: str, why: str, rem: str, alt: str) -> None:
        findings.append(GapFinding(code, sev, cat, repo, eid, msg, why, rem, alt))

    # 1. Cycle check in decomposes_from (GAP_AMBIGUITY)
    for cyc in _find_decomposition_cycles(graph):
        first = graph.entities.get(cyc[0])
        _emit(
            "GAP_AMBIGUITY", "error", "objective_cycle", first.ns if first else "workspace", cyc[0],
            f"cycle detected in decomposes_from: {' -> '.join(cyc)}",
            "Circular objectives break top-down accountability and make leaf coverage undecidable.",
            f"Remove the backward decomposes_from link among {', '.join(cyc[:-1])}.", "hod",
        )

    # 2. Check cross-repo & local dangling edges (GAP_COVERAGE)
    _BINDING_RELS = {
        "aligns_to", "consumes_feed", "bound_processes", "bound_objectives",
        "bound_guards", "bound_adrs", "objective_ids", "adr_ids", "guard_ids",
        "decomposes_from", "child_ids",
    }
    for e in graph.edges:
        if e.rel in ("aligns_to", "consumes_feed") and e.dst not in graph.entities:
            _emit(
                "GAP_COVERAGE", "error", f"dangling_{e.rel}", e.ns, e.src,
                f"dangling {e.rel} target `{e.dst}` (not found in federated workspace graph)",
                "Broken cross-repo alignment or feed links silently decouple strategy from execution.",
                f"Verify `{e.dst}` exists in its owning repo or update `{e.src}`.{e.rel}.",
                "ceo" if e.rel == "aligns_to" else "hod",
            )
        elif e.rel in _BINDING_RELS and e.rel not in ("aligns_to", "consumes_feed") \
                and e.dst not in graph.entities:
            _emit(
                "GAP_COVERAGE", "error", f"dangling_{e.rel}", e.ns, e.src,
                f"dangling {e.rel} target `{e.dst}` (not found in federated workspace graph)",
                "A v3 binding that resolves to nothing leaves the objective/process pair unmoored.",
                f"Create the missing record or fix `{e.rel}` on `{e.src}` so `{e.dst}` resolves.",
                "hod",
            )

    # 3. Inspect every entity node
    for node in sorted(graph.entities.values(), key=lambda x: x.qid):
        repo_root = graph.repos.get(node.ns)
        if node.kind == "objective" and node.state in _ACTIVE_OBJ_STATES:
            level = str(node.fields.get("level") or "unit").strip().lower()
            is_leaf = not _has_child_objective(graph, node.qid)
            alt_strat = "board" if level == "north_star" else "hod"

            # GAP_COVERAGE: missing enacting process on leaf objective
            if is_leaf and not _has_active_enacting_process(graph, node.qid):
                _emit(
                    "GAP_COVERAGE", "error" if level == "unit" else "warning", "missing_process",
                    node.ns, node.qid,
                    f"active {level} objective `{node.id}` has 0 active enacting processes",
                    "An objective without an enacting process is wishful thinking with no execution loop.",
                    f"Create `processes/P-xxx.md` with `enacts: {node.id}` and wire its entry script or agent op.",
                    "hod",
                )

            # GAP_AMBIGUITY: SMART + first_principles + inverse_failure
            for fname in ("specific", "measurable", "inverse_failure"):
                if not _non_empty(node.fields.get(fname)):
                    findings.append(GapFinding(
                        code="GAP_AMBIGUITY",
                        severity="error",
                        category=f"missing_{fname}",
                        repo=node.ns,
                        entity_id=node.qid,
                        message=f"active objective `{node.id}` is missing `{fname}`",
                        why_it_matters=f"Without `{fname}`, agents cannot tell whether work succeeds, fails, or games the metric.",
                        remediation=f"Populate `{fname}` in `{node.path}` before executing work against `{node.id}`.",
                        owner_altitude=alt_strat,
                    ))
            if not _non_empty(node.fields.get("time_bound")) and not _non_empty(node.fields.get("horizon")):
                findings.append(GapFinding(
                    code="GAP_AMBIGUITY",
                    severity="error",
                    category="missing_time_bound",
                    repo=node.ns,
                    entity_id=node.qid,
                    message=f"active objective `{node.id}` is missing both `time_bound` and `horizon`",
                    why_it_matters="Unbounded objectives cannot be scheduled, reviewed, or closed on cadence.",
                    remediation=f"Add `time_bound` (date/deadline) or `horizon` (daily|weekly|monthly|quarterly|annual) to `{node.path}`.",
                    owner_altitude=alt_strat,
                ))
            if level in ("strategic", "unit") and not _non_empty(node.fields.get("first_principles")):
                findings.append(GapFinding(
                    code="GAP_AMBIGUITY",
                    severity="warning",
                    category="missing_first_principles",
                    repo=node.ns,
                    entity_id=node.qid,
                    message=f"active {level} objective `{node.id}` omits `first_principles` hypothesis",
                    why_it_matters="Without a causal hypothesis, teams optimize vanity actions instead of root leverage.",
                    remediation=f"Add `first_principles:` explaining why the chosen mechanism moves `{node.id}`.",
                    owner_altitude="hod",
                ))

            # GAP_AMBIGUITY: vague/unfalsifiable words without numeric target
            spec_text = str(node.fields.get("specific") or "")
            meas_text = str(node.fields.get("measurable") or "")
            vague = _find_vague_words((node.title, spec_text, meas_text), vague_words)
            if vague and not _has_numeric_target(node.title, spec_text, meas_text):
                findings.append(GapFinding(
                    code="GAP_AMBIGUITY",
                    severity="warning",
                    category="vague_language",
                    repo=node.ns,
                    entity_id=node.qid,
                    message=f"objective `{node.id}` uses vague term(s) {vague} with no numeric target or unit",
                    why_it_matters="Unfalsifiable wording lets agents declare victory without measurable progress.",
                    remediation=f"Replace {vague} with a concrete metric, numeric threshold, and artifact/unit in `{node.path}`.",
                    owner_altitude=alt_strat,
                ))

            # GAP_AMBIGUITY: active unit objective lacking KPI probe or inverse RK risk
            if level == "unit":
                has_probe = any(
                    (e.rel == "measures" and graph.entities.get(e.src, GraphNode("", "", "", "", "", "", "")).kind == "probe")
                    for e in graph.incoming(node.qid, "measures")
                )
                if not has_probe:
                    findings.append(GapFinding(
                        code="GAP_AMBIGUITY",
                        severity="warning",
                        category="missing_kpi_probe",
                        repo=node.ns,
                        entity_id=node.qid,
                        message=f"active unit objective `{node.id}` has 0 linked KPI-* probes",
                        why_it_matters="Unit objectives need an automated or repeatable probe to track reality vs expectation.",
                        remediation=f"Create `objectives/probes/KPI-xxx.md` with `measures: {node.id}`.",
                        owner_altitude="hod",
                    ))
                has_risk = any(
                    (e.rel == "threatens" and graph.entities.get(e.src, GraphNode("", "", "", "", "", "", "")).kind == "risk")
                    for e in graph.incoming(node.qid, "threatens")
                )
                if not has_risk:
                    findings.append(GapFinding(
                        code="GAP_AMBIGUITY",
                        severity="warning",
                        category="missing_inverse_risk",
                        repo=node.ns,
                        entity_id=node.qid,
                        message=f"active unit objective `{node.id}` has 0 linked RK-* inverse risks",
                        why_it_matters="Pre-mortems only bite when explicit failure modes are tracked as risk entities.",
                        remediation=f"Create `objectives/risks/RK-xxx.md` with `threatens: {node.id}`.",
                        owner_altitude="hod",
                    ))

            # GAP_AMBIGUITY: unaligned objective
            has_parent = bool(graph.outgoing(node.qid, "decomposes_from")) or bool(graph.outgoing(node.qid, "aligns_to"))
            if not has_parent and (level != "north_star" or has_holding_initiatives):
                findings.append(GapFinding(
                    code="GAP_AMBIGUITY",
                    severity="warning",
                    category="unaligned_objective",
                    repo=node.ns,
                    entity_id=node.qid,
                    message=f"active {level} objective `{node.id}` has no `decomposes_from` or `aligns_to` parent",
                    why_it_matters="Unaligned objectives drift away from holding-level priorities.",
                    remediation=f"Link `{node.id}` via `decomposes_from:` (parent OB-*) or `aligns_to: holding:IN-xxx`.",
                    owner_altitude="ceo" if level == "north_star" else "hod",
                ))

            # --- genome v3 (schema_version = 3) objective checks -----------------
            # Mirror OB001–OB009 at graph scope: SMART fields, first-principles
            # assumptions, inversion failure_modes, board approval. Draft records
            # are exempt — the Board has not ratified them yet.
            if _is_v3_objective(node, v3_repos):
                for fname in _V3_OB_SMART_FIELDS:
                    val = node.fields.get(fname)
                    if fname == "baseline" and _non_empty(val) and str(val).strip().lower() == "none-yet":
                        continue  # explicit baseline-capture flag is a legal v3 value
                    if not _non_empty(val):
                        findings.append(GapFinding(
                            code="GAP_AMBIGUITY",
                            severity="error",
                            category=f"missing_v3_{fname}",
                            repo=node.ns,
                            entity_id=node.qid,
                            message=f"v3 objective `{node.id}` is missing `{fname}`",
                            why_it_matters="SMART fields are what make an objective falsifiable; without them attainment is unfalsifiable.",
                            remediation=f"Populate `{fname}` in `{node.path}` (baseline may be `none-yet` with a capture plan).",
                            owner_altitude=alt_strat,
                        ))
                if not _field_list(node, "assumptions") and not _non_empty(node.fields.get("assumptions")):
                    findings.append(GapFinding(
                        code="GAP_AMBIGUITY",
                        severity="error",
                        category="missing_v3_assumptions",
                        repo=node.ns,
                        entity_id=node.qid,
                        message=f"v3 objective `{node.id}` has no `assumptions`",
                        why_it_matters="First-principles objectives name the causal assumptions they bet on; hiding them hides the risk.",
                        remediation=f"Add a non-empty `assumptions:` list to `{node.path}`.",
                        owner_altitude=alt_strat,
                    ))
                for fname in ("failure_modes", "kill_criteria"):
                    if not _field_list(node, fname) and not _non_empty(node.fields.get(fname)):
                        findings.append(GapFinding(
                            code="GAP_AMBIGUITY",
                            severity="error",
                            category=f"missing_v3_{fname}",
                            repo=node.ns,
                            entity_id=node.qid,
                            message=f"v3 objective `{node.id}` has no `{fname}`",
                            why_it_matters="Inversion/pre-mortem fields are the kill switch; an objective without them can only fail expensively.",
                            remediation=f"Add a non-empty `{fname}:` list to `{node.path}` (`anti_goals:` may be empty only if explicitly declared).",
                            owner_altitude=alt_strat,
                        ))
                if not _non_empty(node.fields.get("board_approval_ref")):
                    findings.append(GapFinding(
                        code="GAP_AMBIGUITY",
                        severity="error",
                        category="missing_v3_board_approval",
                        repo=node.ns,
                        entity_id=node.qid,
                        message=f"active/approved v3 objective `{node.id}` lacks `board_approval_ref`",
                        why_it_matters="Objectives above draft require a Board approval reference before they can steer execution.",
                        remediation=f"Record the Board approval ref in `{node.path}` or return the record to `draft`.",
                        owner_altitude="board",
                    ))

        elif node.kind == "process" and node.state in _ACTIVE_PROC_STATES:
            entry = _field_text(node, "entry", "entrypoint")
            if not entry or (repo_root is not None and not (repo_root / entry).is_file()):
                findings.append(GapFinding(
                    code="GAP_COVERAGE",
                    severity="error",
                    category="missing_entry",
                    repo=node.ns,
                    entity_id=node.qid,
                    message=f"active process `{node.id}` entry file does not exist: `{entry or '<empty>'}`",
                    why_it_matters="A process pointing to a missing entrypoint fails at runtime or silently no-ops.",
                    remediation=f"Restore `{entry or 'scripts/<name>.py'}` or update `entry:` in `{node.path}`.",
                    owner_altitude="hod",
                ))
            ea = str(node.fields.get("external_action_clause") or "").strip()
            if not ea or (ea != "internal" and not ea.startswith("EA-")):
                findings.append(GapFinding(
                    code="GAP_COVERAGE",
                    severity="warning",
                    category="missing_external_action_clause",
                    repo=node.ns,
                    entity_id=node.qid,
                    message=f"active process `{node.id}` has invalid/blank `external_action_clause`: `{ea or '<empty>'}`",
                    why_it_matters="Phase 4 external-action contracts require every process to declare `internal` or `EA-*`.",
                    remediation=f"Set `external_action_clause: internal` or `EA-xxx` in `{node.path}`.",
                    owner_altitude="hod",
                ))
            if not _is_truthy(node.fields.get("shared_util")) and node.qid not in reachable_goal:
                findings.append(GapFinding(
                    code="GAP_ORPHAN",
                    severity="warning",
                    category="orphan_process",
                    repo=node.ns,
                    entity_id=node.qid,
                    message=f"active process `{node.id}` has 0 path to any active objective",
                    why_it_matters="Orphan processes consume tokens, quota, and attention without advancing a ratified goal.",
                    remediation=f"Link `{node.id}` via `enacts: OB-xxx`, mark `shared_util: true`, or deprecate it.",
                    owner_altitude="hod",
                ))

            # --- genome v3 (schema_version = 3) process checks ------------------
            if _is_v3_process(node, v3_repos):
                mode = _field_text(node, "mode").lower()
                ext_action = _is_truthy(node.fields.get("external_action"))
                clause = _field_text(node, "contract_clause_id", "external_action_clause")
                if ext_action and not clause:
                    findings.append(GapFinding(
                        code="GAP_GUARD",
                        severity="error",
                        category="missing_contract_clause",
                        repo=node.ns,
                        entity_id=node.qid,
                        message=f"process `{node.id}` has `external_action = true` with blank `contract_clause_id`",
                        why_it_matters="External actions without a contract clause are unbounded side effects.",
                        remediation=f"Set `contract_clause_id:` (or `external_action_clause: internal|EA-*`) in `{node.path}`.",
                        owner_altitude="hod",
                    ))
                # GAP_REPORT: active processes must declare where reports land and
                # which telemetry schema they emit.
                if not _non_empty(node.fields.get("report_path")) or not _non_empty(node.fields.get("telemetry_schema")):
                    findings.append(GapFinding(
                        code="GAP_REPORT",
                        severity="warning",
                        category="missing_process_report_contract",
                        repo=node.ns,
                        entity_id=node.qid,
                        message=(
                            f"active process `{node.id}` missing "
                            f"{'report_path' if not _non_empty(node.fields.get('report_path')) else ''}"
                            f"{' and ' if not _non_empty(node.fields.get('report_path')) and not _non_empty(node.fields.get('telemetry_schema')) else ''}"
                            f"{'telemetry_schema' if not _non_empty(node.fields.get('telemetry_schema')) else ''}"
                        ),
                        why_it_matters="Without a report path and telemetry schema, process health is unmeasurable and dept reports go blind.",
                        remediation=f"Populate `report_path:` and `telemetry_schema:` in `{node.path}`.",
                        owner_altitude="hod",
                    ))
                # GAP_COVERAGE live-backed checks (only with a runtime snapshot).
                if snap_present:
                    stats = _run_stats_for(node, snap_run_stats)
                    observed_lane = str((stats or {}).get("lane") or "").strip().lower()
                    if mode == "deterministic" and observed_lane in _AGENTIC_LANES:
                        findings.append(GapFinding(
                            code="GAP_COVERAGE",
                            severity="error",
                            category="mode_drift",
                            repo=node.ns,
                            entity_id=node.qid,
                            message=(
                                f"process `{node.id}` declares `mode: deterministic` but observed runs "
                                f"execute in agentic lane `{observed_lane}`"
                            ),
                            why_it_matters="Declared-deterministic processes silently burning agent tokens are the exact drift the spine exists to catch.",
                            remediation=f"Either crystallize `{node.id}` into a real deterministic entrypoint or update `mode:` to match reality.",
                            owner_altitude="hod",
                        ))
                    sched = _field_text(node, "schedule_or_trigger")
                    if sched:
                        pnames = _process_match_names(node)
                        if not (pnames & snap_names):
                            findings.append(GapFinding(
                                code="GAP_COVERAGE",
                                severity="warning",
                                category="missing_live_automation",
                                repo=node.ns,
                                entity_id=node.qid,
                                message=(
                                    f"scheduled process `{node.id}` (`{sched}`) has 0 matching "
                                    f"adopted_automations/schedules rows in the live snapshot"
                                ),
                                why_it_matters="A schedule that exists only on paper never fires; the objective it serves silently stalls.",
                                remediation=f"Adopt the automation (`holon adopt`/schedule registration) or fix `schedule_or_trigger`/`entrypoint` in `{node.path}`.",
                                owner_altitude="hod",
                            ))

            # GAP_CRYSTALLIZE: agentic process eligible for deterministic conversion
            lane = str(node.fields.get("lane") or "").strip().lower()
            tel = tel_map.get(node.qid) or tel_map.get(node.id)
            if lane == "agent" and tel is not None:
                var_ok = (
                    max_output_variance is None
                    or tel.output_variance is None
                    or tel.output_variance <= max_output_variance
                )
                if tel.runs >= min_runs and tel.pass_rate >= min_pass_rate and tel.avg_tokens_in >= min_avg_tokens_in and var_ok:
                    findings.append(GapFinding(
                        code="GAP_CRYSTALLIZE",
                        severity="info",
                        category="crystallize_candidate",
                        repo=node.ns,
                        entity_id=node.qid,
                        message=(
                            f"agent process `{node.id}` is ready to crystallize "
                            f"(runs={tel.runs}, pass={tel.pass_rate:.0%}, avg_tokens_in={int(tel.avg_tokens_in)})"
                        ),
                        why_it_matters="Reliable high-token agent workflows can be replaced by $0 deterministic scripts.",
                        remediation=f"Extract `{node.id}` into a deterministic script, move state to `crystallizing`, and add a G-* test guard.",
                        owner_altitude="emp",
                    ))

        elif node.kind == "adr" and node.state == "active":
            linked_guards = [
                e for e in graph.outgoing(node.qid, "enforced_by")
                if (graph.entities.get(e.dst) and graph.entities[e.dst].state == "active")
            ] + [
                e for e in graph.incoming(node.qid, "guards")
                if (graph.entities.get(e.src) and graph.entities[e.src].state == "active")
            ]
            waiver_ok, waiver_issues = parse_waiver_status(
                {k: str(v) for k, v in node.fields.items()},
                today=ref_today,
            )
            if any("expired" in x for x in waiver_issues):
                findings.append(GapFinding(
                    code="GAP_GUARD",
                    severity="error",
                    category="expired_waiver",
                    repo=node.ns,
                    entity_id=node.qid,
                    message=f"active ADR `{node.id}` has an expired waiver ({'; '.join(waiver_issues)})",
                    why_it_matters="Expired waivers leave architectural invariants silently unenforced.",
                    remediation=f"Attach an executable `G-*` guard or renew `waiver_expires` with Chair approval.",
                    owner_altitude="hod",
                ))
            elif not linked_guards and not waiver_ok:
                findings.append(GapFinding(
                    code="GAP_GUARD",
                    severity="error",
                    category="unguarded_adr",
                    repo=node.ns,
                    entity_id=node.qid,
                    message=f"active ADR `{node.id}` has 0 executable guards and no valid waiver",
                    why_it_matters="Decisions without executable checks decay silently on future edits.",
                    remediation=f"Create `guards/G-xxx.md` with `guards: {node.id}` or record a dated `waiver` + `waiver_expires`.",
                    owner_altitude="hod",
                ))

        elif node.kind == "guard" and node.state == "active":
            target = str(node.fields.get("target") or "").strip()
            if repo_root is not None:
                ok, reason = _target_exists(repo_root, target)
                if not ok:
                    findings.append(GapFinding(
                        code="GAP_GUARD",
                        severity="error",
                        category="broken_guard_target",
                        repo=node.ns,
                        entity_id=node.qid,
                        message=f"active guard `{node.id}` target invalid: {reason}",
                        why_it_matters="A broken guard gives false assurance while enforcing nothing.",
                        remediation=f"Fix `target:` in `{node.path}` or restore the missing file/test function.",
                        owner_altitude="emp",
                    ))

        elif node.kind == "risk" and node.state == "open":
            sev_level = str(node.fields.get("severity") or "").strip().lower()
            if sev_level in ("high", "critical"):
                mitigators = [
                    e for e in graph.outgoing(node.qid, "mitigated_by")
                    if e.dst in graph.entities and graph.entities[e.dst].state not in ("retired", "deprecated")
                ] + [
                    e for e in graph.incoming(node.qid, "mitigates")
                    if e.src in graph.entities and graph.entities[e.src].state not in ("retired", "deprecated")
                ]
                if not mitigators:
                    findings.append(GapFinding(
                        code="GAP_GUARD",
                        severity="error",
                        category="unmitigated_risk",
                        repo=node.ns,
                        entity_id=node.qid,
                        message=f"{sev_level} open risk `{node.id}` has 0 mitigating guards or processes",
                        why_it_matters="Unmitigated high/critical risks represent known failure modes left exposed.",
                        remediation=f"Link a `G-*` guard or `P-*` process via `mitigated_by:` in `{node.path}`.",
                        owner_altitude="hod",
                    ))

    # 4. Unregistered disk artifacts (scripts/*.py, schedules/*, processes/*.toml) -> GAP_ORPHAN
    for art in graph.disk_artifacts:
        if art.shared_util or art.deprecated:
            continue
        norm_rel = art.rel_path.replace("\\", "/")
        if norm_rel in referenced_paths.get(art.ns, set()):
            continue
        findings.append(GapFinding(
            code="GAP_ORPHAN",
            severity="warning",
            category=f"orphan_{art.artifact_kind}",
            repo=art.ns,
            entity_id=f"{art.ns}:{norm_rel}",
            message=f"unregistered {art.artifact_kind} `{norm_rel}` is not linked to any active process or objective",
            why_it_matters="Shadow scripts and schedules drift invisibly and accumulate operational maintenance debt.",
            remediation=f"Register `{norm_rel}` as `entry:` of a `processes/P-xxx.md` linked to an OB-*, mark `# shared_util: true`, or retire it.",
            owner_altitude="hod",
        ))

    # 4a. Live automations with zero path to any active objective (runtime snapshot only)
    if snap_present and snap_names:
        linked_names: set[str] = set()
        for n in graph.entities.values():
            if n.kind == "process" and n.state in _ACTIVE_PROC_STATES:
                linked_names |= _process_match_names(n)
        for raw in sorted(snap_names):
            if raw in linked_names:
                continue
            findings.append(GapFinding(
                code="GAP_ORPHAN",
                severity="warning",
                category="orphan_live_automation",
                repo="runtime",
                entity_id=f"runtime:{raw}",
                message=f"live automation/schedule `{raw}` has 0 path to any active objective or process",
                why_it_matters="Unlinked live automation keeps spending quota and tokens on work nobody can trace to a goal.",
                remediation=f"Register `{raw}` as a process entrypoint bound to an OB-*, or retire the automation.",
                owner_altitude="hod",
            ))

    # 4b. Cross-repo DAG integrity & mental-model checks (Phase 13B, read-only)
    dag_idx = dag_engine.build(graph)
    findings.extend(dag_engine.dag_findings(dag_idx))

    # 5. Scores per repo & overall (honestly exclude 0 OB-* repos from aggregate total)
    scores: dict[str, AlignmentScore] = {}
    missing_set = set(graph.missing_indexes)
    for ns in sorted(graph.repos):
        ns_findings = [f for f in findings if f.repo == ns]
        ob_count = sum(
            1 for n in graph.entities.values()
            if n.ns == ns and n.kind in ("objective", "initiative")
        )
        scores[ns] = _compute_score(
            ns,
            ns_findings,
            has_missing_index=(ns in missing_set),
            objective_count=ob_count,
        )
    init_scores = [sc for sc in scores.values() if sc.initialized and sc.total is not None]
    if init_scores:
        total_obs = sum(sc.objective_count for sc in init_scores)
        overall = AlignmentScore(
            scope="workspace",
            total=round(sum(sc.total for sc in init_scores) / len(init_scores), 1),
            coverage=round(sum(sc.coverage for sc in init_scores) / len(init_scores), 1),
            smart_clarity=round(sum(sc.smart_clarity for sc in init_scores) / len(init_scores), 1),
            guard_coverage=round(sum(sc.guard_coverage for sc in init_scores) / len(init_scores), 1),
            zero_orphan=round(sum(sc.zero_orphan for sc in init_scores) / len(init_scores), 1),
            freshness=round(sum(sc.freshness for sc in init_scores) / len(init_scores), 1),
            objective_count=total_obs,
            initialized=True,
        )
    else:
        overall = _compute_score(
            "workspace",
            findings,
            has_missing_index=bool(missing_set),
            objective_count=0,
        )

    return GapReport(
        home=str(graph.home),
        repos=sorted(graph.repos),
        findings=findings,
        scores=scores,
        overall_score=overall,
        telemetry=tel_map,
    )
