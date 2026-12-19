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
