"""`holon graph` commands: read-only objective validation, tree, QA audit, scaffolding, ADR check.

Thin L4 CLI wiring delegating exclusively to `holon.graph.*` (L1).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from holon.cli._core import _out, arg, command
from holon.core.topology import TopologyPaths, validate_slug


def _load_and_validate(home: Path, *, venture: str | None = None):
    from holon.graph import loader, validator
    graph = loader.load_workspace_graph(home, venture=venture)
    report = validator.validate_workspace(graph)
    return graph, report


@command("graph validate", "any",
         "validate SMART objectives, processes, ADRs, guards, and orphan scripts (read-only)",
         arg("--venture", default=None, help="limit validation to one venture/service slug"),
         arg("--all", action="store_true", help="validate all repos across the workspace"),
         arg("--format", dest="fmt", choices=("text", "json", "md"), default="text",
             help="output format"),
         arg("--strict", action="store_true", help="exit non-zero if any error finding exists"),
         mutates=False, readonly=True)
def cmd_graph_validate(args, k):
    target_home = Path(k.home.root)
    venture = None if args.all else args.venture
    graph, report = _load_and_validate(target_home, venture=venture)
    if args.fmt == "json":
        text = json.dumps(report.to_dict(), indent=2)
    elif args.fmt == "md":
        from holon.graph import qa_auditor
        text = qa_auditor.render_qa_markdown(graph, report)
    else:
        ov = report.overall_score
        lines = [
            f"home: {report.home}",
            f"repos: {len(report.repos)}  entities: {len(graph.entities)}  edges: {len(graph.edges)}",
            f"score: {ov.total:.1f}/100 (cov={ov.coverage:.0f} smart={ov.smart_clarity:.0f} "
            f"guard={ov.guard_coverage:.0f} orphan={ov.zero_orphan:.0f} fresh={ov.freshness:.0f})",
            f"findings: {report.error_count} error(s), {report.warning_count} warning(s), {report.info_count} info",
        ]
        for f in report.findings:
            lines.append(f"  [{f.severity.upper()}] {f.code} {f.entity_id} ({f.owner_altitude}): {f.message}")
        text = "\n".join(lines)
    _out(args, report.to_dict(), text)
    if args.strict and report.error_count > 0:
        raise SystemExit(1)


@command("graph tree", "any",
         "render the holding/venture objective hierarchy (IN/OB -> P -> {AD, G, KPI, RK}) read-only",
         arg("--venture", default=None, help="limit tree to one venture/service slug"),
         arg("--all", action="store_true", help="render all repos across the workspace"),
         mutates=False, readonly=True)
def cmd_graph_tree(args, k):
    from holon.graph import qa_auditor
    venture = None if args.all else args.venture
    graph, report = _load_and_validate(Path(k.home.root), venture=venture)
    forest = qa_auditor.build_tree(graph, report)
    payload = {"home": report.home, "tree": [n.to_dict() for n in forest]}
    _out(args, payload, qa_auditor.render_tree_text(graph, report))


@command("graph qa", "any",
         "generate deterministic QA Audit & Process-Level Report (read-only)",
         arg("--venture", default=None, help="limit report to one venture/service slug"),
         arg("--all", action="store_true", help="report across all workspace repos"),
         arg("--format", dest="fmt", choices=("md", "json"), default="md",
             help="output format"),
         mutates=False, readonly=True)
def cmd_graph_qa(args, k):
    from holon.graph import qa_auditor
    venture = None if args.all else args.venture
    graph, report = _load_and_validate(Path(k.home.root), venture=venture)
    data = qa_auditor.build_qa_report(graph, report)
    text = json.dumps(data, indent=2) if args.fmt == "json" else qa_auditor.render_qa_markdown(graph, report)
    _out(args, data, text)


def _next_ob_id(obj_dir: Path) -> str:
    highest = 0
    if obj_dir.is_dir():
        for p in obj_dir.glob("OB-*.md"):
            m = re.match(r"^OB-(\d+)", p.stem)
            if m:
                highest = max(highest, int(m.group(1)))
    return f"OB-{highest + 1:03d}"


@command("graph scaffold-objective", "hod",
         "scaffold a new draft SMART objective markdown file (never auto-approved)",
         arg("--venture", required=True, help="target venture slug"),
         arg("--title", required=True, help="concise objective title"),
         arg("--level", choices=("unit", "strategic", "north_star"), default="unit",
             help="objective altitude"),
         arg("--horizon", choices=("daily", "weekly", "monthly", "quarterly", "annual"),
             default="monthly", help="review horizon"),
         arg("--dry-run", action="store_true", help="print content without writing file"))
def cmd_graph_scaffold_objective(args, k):
    slug = validate_slug(args.venture)
    paths = TopologyPaths(Path(k.home.root))
    repo = paths.venture(slug)
    if not repo.is_dir():
        raise ValueError(f"venture repo does not exist: {repo}")
    obj_dir = repo / "objectives"
    oid = _next_ob_id(obj_dir)
    file_slug = re.sub(r"[^a-z0-9]+", "-", args.title.lower()).strip("-")[:48] or "objective"
    dest = obj_dir / f"{oid}-{file_slug}.md"
    content = (
        "---\n"
        f"id: {oid}\n"
        "kind: objective\n"
        "state: draft\n"
        f'title: "{args.title}"\n'
        f"level: {args.level}\n"
        'specific: ""\n'
        'measurable: ""\n'
        'achievable_basis: ""\n'
        'relevant_to: ""\n'
        'time_bound: ""\n'
        f"horizon: {args.horizon}\n"
        'first_principles: ""\n'
        'inverse_failure: ""\n'
        "decomposition_mode: first_principles\n"
        "---\n\n"
        f"# {oid} — {args.title}\n\n"
        "Draft objective. Fill SMART fields and `inverse_failure` before proposing for human approval.\n"
    )
    if not args.dry_run:
        obj_dir.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    res = {"id": oid, "state": "draft", "path": str(dest), "dry_run": bool(args.dry_run)}
    _out(args, res, content if args.dry_run else f"scaffolded {oid} (state=draft) at {dest}")


def _dag_payload(graph, venture: str | None = None) -> dict:
    """Shared read-only DAG payload for `graph dag|impact|critical-path`."""
    from holon.graph import dag as dag_engine
    idx = dag_engine.build(graph)
    attainment = dag_engine.compute_attainment(idx)
    return {
        "idx": idx,
        "payload": {
            "repos": sorted(graph.repos),
            "nodes": len(graph.entities),
            "edges": len(graph.edges),
            "dag_edges": sum(len(v) for v in idx.deps.values()),
            "cycles": dag_engine.cycles(idx),
            "depth_violations": [
                {"qid": q, "depth": d} for q, d in dag_engine.depth_violations(idx)
            ],
            "critical_path": dag_engine.critical_path(idx),
            "top_bottlenecks": dag_engine.top_bottlenecks(idx),
            "frontier": dag_engine.execution_frontier(idx, scope=venture),
            "attainment": {
                q: {k: v for k, v in row.items()}
                for q, row in sorted(attainment.items())
            },
            "missing_process_proposals": dag_engine.missing_process_proposals(idx),
        },
    }


def _render_dag_text(p: dict) -> str:
    cp = p["critical_path"]
    lines = [
        f"dag: {p['nodes']} nodes, {p['dag_edges']} dependency edges across {len(p['repos'])} repos",
        f"cycles: {len(p['cycles'])}  depth_violations: {len(p['depth_violations'])}",
        f"critical_path ({cp['length']}): {' -> '.join(cp['chain'][:12])}"
        + (" ..." if len(cp["chain"]) > 12 else ""),
        "top_bottlenecks:",
    ]
    for b in p["top_bottlenecks"][:5]:
        lines.append(
            f"  {b['qid']} ({b['kind']}) unblocks {b['downstream_count']} node(s)"
            f" incl. {b['objectives_unlocked']} objective(s) across {len(b['repos_affected'])} repo(s)"
        )
    fr = p["frontier"]["counts"]
    lines.append(
        f"frontier: {fr['ready']} ready, {fr['missing_infra']} blocked_by_missing_infra,"
        f" {fr['waiting']} waiting_on_deps"
    )
    unmeasured = sum(1 for r in p["attainment"].values() if r["attainment"] is None)
    lines.append(
        f"attainment: {len(p['attainment']) - unmeasured} measured, {unmeasured} N/A (no KPI data)"
    )
    props = p["missing_process_proposals"]
    lines.append(f"missing_process_proposals: {len(props)}")
    for prop in props[:5]:
        lines.append(f"  {prop['objective_id']} [{prop['repo']}] -> {prop['suggested_lane']} lane")
    return "\n".join(lines)


@command("graph dag", "any",
         "cross-repo DAG view: cycles, depth, critical path, bottlenecks, frontier, attainment (read-only)",
         arg("--venture", default=None, help="limit to one venture/service/plugin slug"),
         arg("--all", action="store_true", help="include every repo in the workspace"),
         arg("--format", dest="fmt", choices=("text", "json"), default="text"),
         mutates=False, readonly=True)
def cmd_graph_dag(args, k):
    venture = None if args.all else args.venture
    graph, _report = _load_and_validate(Path(k.home.root), venture=venture)
    bundle = _dag_payload(graph, venture=venture)
    p = bundle["payload"]
    text = json.dumps(p, indent=2) if args.fmt == "json" else _render_dag_text(p)
    _out(args, p, text)


@command("graph critical-path", "any",
         "longest dependency chain across the federated objective DAG (read-only)",
         arg("--venture", default=None, help="limit to one venture/service/plugin slug"),
         arg("--all", action="store_true", help="include every repo in the workspace"),
         arg("--format", dest="fmt", choices=("text", "json"), default="text"),
         mutates=False, readonly=True)
def cmd_graph_critical_path(args, k):
    venture = None if args.all else args.venture
    graph, _report = _load_and_validate(Path(k.home.root), venture=venture)
    bundle = _dag_payload(graph, venture=venture)
    cp = bundle["payload"]["critical_path"]
    if args.fmt == "json":
        text = json.dumps(cp, indent=2)
    else:
        text = (
            f"critical_path length: {cp['length']}\n"
            + "\n".join(f"  {i + 1}. {q}" for i, q in enumerate(cp["chain"]))
            + (f"\ncycles: {cp['cycles']}" if cp["cycles"] else "")
        )
    _out(args, cp, text)


@command("graph impact", "any",
         "reverse-BFS blast radius of a node change across the federated DAG (read-only)",
         arg("id", help="node id (OB-001, P-002, ...) or qualified ns:ID"),
         arg("--venture", default=None, help="limit graph load to one venture/service/plugin slug"),
         arg("--all", action="store_true", help="include every repo in the workspace"),
         arg("--format", dest="fmt", choices=("text", "json"), default="text"),
         mutates=False, readonly=True)
def cmd_graph_impact(args, k):
    from holon.graph import dag as dag_engine
    venture = None if args.all else args.venture
    graph, _report = _load_and_validate(Path(k.home.root), venture=venture)
    idx = dag_engine.build(graph)
    res = dag_engine.impact_of(idx, args.id)
    if args.fmt == "json":
        text = json.dumps(res, indent=2)
    elif not res.get("found"):
        text = f"node `{args.id}` not found in federated graph"
    else:
        lines = [
            f"{res['node']} ({res['kind']}, {res['ns']}, {res['state']}): {res['count']} downstream node(s)",
            f"by_kind: {res['by_kind']}",
            f"by_repo: {res['by_repo']}",
        ]
        lines += [f"  {q}" for q in res["impacted"][:20]]
        if len(res["impacted"]) > 20:
            lines.append(f"  ... +{len(res['impacted']) - 20} more")
        text = "\n".join(lines)
    _out(args, res, text)


def _resolve_repo_dir(paths: TopologyPaths, repo: str) -> tuple[str, Path] | None:
    """Map a repo argument to (namespace, root): venture/service/plugin slug or `holding`."""
    repo = repo.strip().lower()
    if repo in ("holding", "holdco"):
        return "holding", paths.holding
    for prefix, getter in (("venture", paths.venture), ("service", paths.service), ("plugin", paths.plugin)):
        for form in (f"{prefix}:{repo}", f"{prefix}s/{repo}", repo):
            slug = form[len(prefix) + 1:] if form.startswith(prefix + ":") else form.rsplit("/", 1)[-1]
            try:
                cand = getter(slug)
            except Exception:
                continue
            if cand.is_dir():
                return f"{prefix}:{slug}", cand
    return None


@command("graph decompose", "hod",
         "scaffold a draft child objective under a parent OB (always state=draft)",
         arg("repo", help="venture/service/plugin slug, ns:slug, or `holding`"),
         arg("--id", dest="parent", required=True, help="parent objective id (OB-001 or ns:OB-001)"),
         arg("--title", required=True, help="child objective title"),
         arg("--model", choices=("first_principles", "inverse", "constraint"),
             default="first_principles", help="mental model tag"),
         arg("--priority", choices=("P0", "P1", "P2", "P3"), default=None),
         arg("--weight", default=None, help="rollup weight (float, default 1.0)"),
         arg("--dry-run", action="store_true", help="print content without writing"),
         mutates=True)
def cmd_graph_decompose(args, k):
    paths = TopologyPaths(Path(k.home.root))
    resolved = _resolve_repo_dir(paths, args.repo)
    if resolved is None:
        raise ValueError(f"unknown repo `{args.repo}` (expected venture/service/plugin slug or `holding`)")
    ns, repo = resolved
    if ns == "holding":
        raise ValueError(
            "holding uses IN-* initiatives, not OB-* objectives; "
            "decompose inside a venture/service/plugin repo instead"
        )
    from holon.graph import dag as dag_engine
    from holon.graph import loader
    graph = loader.load_workspace_graph(Path(k.home.root))
    idx = dag_engine.build(graph)
    parent_qid = dag_engine.resolve_node(graph, args.parent)
    if parent_qid is None:
        raise ValueError(f"parent objective `{args.parent}` not found in federated graph")
    parent = graph.entities[parent_qid]
    if parent.kind != "objective":
        raise ValueError(f"`{args.parent}` resolves to kind `{parent.kind}`, expected `objective`")
    obj_dir = repo / "objectives"
    oid = _next_ob_id(obj_dir)
    file_slug = re.sub(r"[^a-z0-9]+", "-", args.title.lower()).strip("-")[:48] or "objective"
    dest = obj_dir / f"{oid}-{file_slug}.md"
    parent_ref = parent_qid if parent.ns != ns else parent.id
    fm = [
        "---",
        f'id: {oid}',
        "kind: objective",
        "state: draft",
        f'title: "{args.title}"',
        "level: unit",
        'specific: ""',
        'measurable: ""',
        'achievable_basis: ""',
        'relevant_to: ""',
        'time_bound: ""',
        "horizon: monthly",
        'first_principles: ""',
        'inverse_failure: ""',
        "decomposition_mode: first_principles",
        f"mental_model: {args.model}",
        "required: true",
    ]
    if args.priority:
        fm.append(f"priority: {args.priority}")
    if args.weight:
        fm.append(f'weight: "{args.weight}"')
    fm += [
        "relations:",
        f"  decomposes_from:",
        f"    - {parent_ref}",
        "---",
        "",
        f"# {oid} — {args.title}",
        "",
        f"Draft child of `{parent_qid}` (mental_model=`{args.model}`). "
        "Fill SMART fields and `inverse_failure` before proposing for human approval.",
        "",
    ]
    content = "\n".join(fm)
    if not args.dry_run:
        obj_dir.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    res = {
        "id": oid, "state": "draft", "mental_model": args.model,
        "decomposes_from": parent_qid, "path": str(dest), "dry_run": bool(args.dry_run),
    }
    _out(args, res, content if args.dry_run else f"scaffolded {oid} (state=draft) at {dest}")


def _render_probe_text(report: dict) -> str:
    counts = report.get("counts") or {}
    lines = [
        f"kpi probes: {report.get('probes', 0)} evaluated, {report.get('measured', 0)} measured "
        f"({report.get('mode')} mode)",
        "counts: " + (", ".join(f"{k}={v}" for k, v in sorted(counts.items())) or "none"),
    ]
    for r in report.get("rows", []):
        actual = "N/A" if r.get("actual") is None else f"{r['actual']:g}"
        tgt = "N/A" if r.get("target") is None else f"{r['target']:g}"
        err = f" [{r['error_code']}: {r['error'][:80]}]" if r.get("error") else ""
        applied = " applied" if r.get("applied") else ""
        lines.append(
            f"  {r['repo']}:{r['kpi_id']:<10} {r['status']:<13} "
            f"actual={actual:<10} target={tgt:<10}{applied}{err}")
    return "\n".join(lines)


@command("graph probe", "any",
         "evaluate live KPI-* probes (dry-run by default; --record appends telemetry, "
         "--apply also rewrites probe frontmatter)",
         arg("--scope", default=None,
             help="limit to one repo namespace, e.g. venture:trading-ops or holding"),
         arg("--apply", action="store_true",
             help="persist kpi_actual/kpi_measured_at/kpi_status into probe frontmatter"),
         arg("--record", action="store_true",
             help="append measurement rows to var/telemetry/kpi_history.jsonl (no frontmatter)"),
         arg("--dry-run", action="store_true",
             help="evaluate only; zero writes (the default)"),
         arg("--include-paused", action="store_true",
             help="evaluate paused probes too (reported, never frontmatter-applied)"),
         mutates=False)
def cmd_graph_probe(args, k):
    from holon.graph import kpi_runner
    home = Path(k.home.root)
    dry_run = bool(args.dry_run) or not (args.apply or args.record)
    if not dry_run and getattr(args, "mode", None) == "ro":
        raise PermissionError(
            "--mode ro: probe recording/apply writes var/telemetry and probe "
            "frontmatter; pass --dry-run for a read-only evaluation")
    report = kpi_runner.run_kpi_probes(
        home, scope=args.scope, apply=bool(args.apply) and not args.dry_run,
        dry_run=dry_run, include_paused=bool(args.include_paused))
    _out(args, report, _render_probe_text(report))


@command("graph check-adr", "any",
         "check ADR frontmatter casing drift and waiver hygiene (read-only unless --fix)",
         arg("--path", default="docs/decisions", help="directory containing AD-*.md files"),
         arg("--fix", action="store_true", help="normalize non-canonical keys in place (chair only)"),
         mutates=False)
def cmd_graph_check_adr(args, k):
    from holon.graph.adr_normalize import check_adr_dir
    if args.fix:
        if getattr(args, "mode", None) == "ro":
            raise PermissionError("--mode ro: --fix modifies ADR frontmatter; drop --mode ro to write")
        principal = getattr(args, "principal", None)
        if principal is not None and getattr(principal, "kind", None) != "chair":
            raise PermissionError("`holon graph check-adr --fix` requires chair actor")
        actor = getattr(args, "actor", None) or getattr(args, "_actor", None)
        if actor not in (None, "chair"):
            raise PermissionError("`holon graph check-adr --fix` requires chair actor")
    target = Path(args.path)
    results = check_adr_dir(target, fix=bool(args.fix))
    bad = [r for r in results if not r.ok]
    payload = {
        "path": str(target),
        "checked": len(results),
        "issues_count": sum(len(r.issues) for r in results),
        "results": [r.to_dict() for r in results],
    }
    lines = [f"checked {len(results)} ADR file(s) in {target}; {len(bad)} with issue(s)"]
    for r in bad:
        lines.append(f"  {r.path.name}: {'; '.join(r.issues)}")
    _out(args, payload, "\n".join(lines))


def _scope_graph_and_report(home, scope: str | None):
    """Load the federated graph for `scope` (None = whole workspace) + validate."""
    from holon.graph import loader, validator
    from holon.integrity import dept_lint
    from holon.execution import process_report as pr
    snap = dept_lint.build_runtime_snapshot(home, scope)
    # GAP_COVERAGE checks (declared-vs-observed process mode) are only honest when the
    # validator can see the runs ledger — populate `run_stats` from the scope's shard.
    if scope:
        snap["run_stats"] = pr.run_stats_for_scope(home, scope)
    graph = loader.load_workspace_graph(home, scope=scope)
    report = validator.validate_workspace(graph, runtime_snapshot=snap)
    return graph, report


@command("process report", "any",
         "standardized process-level report for one PR-*/P-* process (read-only; --write persists "
         "JSON+Markdown under var/reports/processes/<scope>/)",
         arg("process_id", help="process id, e.g. PR-001 or P-042"),
         arg("--scope", default=None,
             help="holding|venture:<slug>|service:<slug>; default: autodetect across the workspace"),
         arg("--format", dest="fmt", choices=("json", "md"), default="json"),
         arg("--write", action="store_true", help="persist the report under var/reports/processes/"),
         mutates=False, readonly=True)
def cmd_process_report(args, k):
    from holon.execution import process_report as pr
    home = Path(k.home.root)
    graph, gap_report = _scope_graph_and_report(home, args.scope)
    rep = pr.collect_process_report(
        graph, args.process_id,
        scope=args.scope or "workspace",
        findings=gap_report.findings,
        run_stats=pr.run_stats_for_scope(home, args.scope),
    )
    if args.scope is None and rep.process_id != args.process_id:
        # Resolved to a qualified qid — report under the node's own namespace.
        node_ns = rep.process_id.split(":", 1)[0] if ":" in rep.process_id else rep.scope
        rep.scope = node_ns
    text = pr.render_json(rep) if args.fmt == "json" else pr.render_markdown(rep)
    written = None
    if args.write:
        jp, mp = pr.write_report(home, rep)
        written = {"json": str(jp), "md": str(mp)}
    _out(args, {**rep.to_dict(), "written": written}, text)
