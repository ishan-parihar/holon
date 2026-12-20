"""Deterministic Tree Renderer & QA Audit Report Builder.

Layer: L1 (`holon.graph.qa_auditor`, stdlib-only, zero LLM calls, strictly read-only).

Produces:
  - `build_tree(graph, report)` / `render_tree_text(graph, report)` for `holon graph tree`
  - `build_qa_report(graph, report)` (JSON dict) & `render_qa_markdown(graph, report)`
    for `holon graph qa`, ready for HOD/CEO/Boardroom agents.
"""

from __future__ import annotations

from collections import Counter

from holon.graph.models import GapReport, ObjectiveTreeNode, WorkspaceGraph


def _status_badge(state: str, gap_count: int) -> str:
    tag = f"[{state}]"
    return f"{tag} ({gap_count} gap{'s' if gap_count != 1 else ''})" if gap_count else f"{tag} (ok)"


def _gap_counts_by_entity(report: GapReport) -> Counter:
    c: Counter = Counter()
    for f in report.findings:
        c[f.entity_id] += 1
    return c


def build_tree(graph: WorkspaceGraph, report: GapReport) -> list[ObjectiveTreeNode]:
    """Build Holding/Venture forest: `IN/OB -> P -> {AD, G, KPI, RK}`."""
    gaps = _gap_counts_by_entity(report)
    children_map: dict[str, list[str]] = {}
    roots: list[str] = []

    obj_inits = [
        n for n in sorted(graph.entities.values(), key=lambda x: x.qid)
        if n.kind in ("initiative", "objective")
    ]
    obj_qids = {n.qid for n in obj_inits}

    for n in obj_inits:
        parent_qid: str | None = None
        for rel in ("decomposes_from", "aligns_to"):
            for e in graph.outgoing(n.qid, rel):
                if e.dst in obj_qids and e.dst != n.qid:
                    parent_qid = e.dst
                    break
            if parent_qid:
                break
        if parent_qid:
            children_map.setdefault(parent_qid, []).append(n.qid)
        else:
            roots.append(n.qid)

    def _build_node(qid: str, seen: set[str]) -> ObjectiveTreeNode:
        n = graph.entities[qid]
        node = ObjectiveTreeNode(
            qid=n.qid,
            kind=n.kind,
            state=n.state,
            title=n.title,
            gap_count=gaps.get(n.qid, 0),
        )
        seen.add(qid)
        # Attached processes, probes, risks, ADRs, guards.
        for e in graph.incoming(qid, "enacts"):
            p = graph.entities.get(e.src)
            if p:
                node.attachments.append(("enacts", p.qid, p.state, p.title))
                for ge in graph.outgoing(p.qid, "guarded_by"):
                    g = graph.entities.get(ge.dst)
                    if g:
                        node.attachments.append(("guarded_by", g.qid, g.state, g.title))
                for ae in graph.outgoing(p.qid, "constrained_by"):
                    a = graph.entities.get(ae.dst)
                    if a:
                        node.attachments.append(("constrained_by", a.qid, a.state, a.title))
        for rel in ("measures", "threatens", "guards", "constrains"):
            for e in graph.incoming(qid, rel):
                att = graph.entities.get(e.src)
                if att and att.kind not in ("objective", "initiative"):
                    node.attachments.append((rel, att.qid, att.state, att.title))
        for child_qid in children_map.get(qid, ()):
            if child_qid not in seen:
                node.children.append(_build_node(child_qid, seen))
        return node

    forest: list[ObjectiveTreeNode] = []
    seen: set[str] = set()
    for rqid in roots:
        if rqid not in seen:
            forest.append(_build_node(rqid, seen))
    # Guard against pure cycles having no root.
    for n in obj_inits:
        if n.qid not in seen:
            forest.append(_build_node(n.qid, seen))
    return forest


def render_tree_text(graph: WorkspaceGraph, report: GapReport) -> str:
    """Render compact ASCII/Unicode tree of initiatives, objectives, processes, and guards."""
    forest = build_tree(graph, report)
    if not forest:
        return "No initiatives or objectives found."
    lines: list[str] = []

    def _walk(node: ObjectiveTreeNode, prefix: str, is_last: bool) -> None:
        branch = "└─ " if is_last else "├─ "
        lines.append(f"{prefix}{branch}{node.qid} {_status_badge(node.state, node.gap_count)} {node.title}")
        child_prefix = prefix + ("   " if is_last else "│  ")
        total_items = len(node.attachments) + len(node.children)
        idx = 0
        for rel, aqid, astate, atitle in node.attachments:
            idx += 1
            ab = "└─ " if idx == total_items else "├─ "
            lines.append(f"{child_prefix}{ab}({rel}) {aqid} [{astate}] {atitle}")
        for child in node.children:
            idx += 1
            _walk(child, child_prefix, idx == total_items)

    for i, root in enumerate(forest):
        if i > 0:
            lines.append("")
        lines.append(f"{root.qid} {_status_badge(root.state, root.gap_count)} {root.title}")
        total = len(root.attachments) + len(root.children)
        idx = 0
        for rel, aqid, astate, atitle in root.attachments:
            idx += 1
            ab = "└─ " if idx == total else "├─ "
            lines.append(f"  {ab}({rel}) {aqid} [{astate}] {atitle}")
        for child in root.children:
            idx += 1
            _walk(child, "  ", idx == total)
    return "\n".join(lines)


def _process_rows(graph: WorkspaceGraph, report: GapReport) -> list[dict]:
    rows: list[dict] = []
    for n in sorted(graph.entities.values(), key=lambda x: x.qid):
        if n.kind != "process":
            continue
        linked_obs = [e.dst for e in graph.outgoing(n.qid, "enacts")]
        guards = [e.dst for e in graph.outgoing(n.qid, "guarded_by")]
        tel = report.telemetry.get(n.qid) or report.telemetry.get(n.id)
        rows.append({
            "process": n.qid,
            "state": n.state,
            "lane": str(n.fields.get("lane") or ""),
            "owner_role": str(n.fields.get("owner_role") or ""),
            "external_action_clause": str(n.fields.get("external_action_clause") or ""),
            "objectives": linked_obs,
            "guards": guards,
            "runs": tel.runs if tel else 0,
            "pass_rate": round(tel.pass_rate, 3) if tel else None,
            "avg_tokens_in": int(tel.avg_tokens_in) if tel else None,
            "avg_cost": round(tel.avg_cost, 4) if tel else None,
        })
    return rows


def _review_prompts(report: GapReport) -> list[str]:
    prompts: list[str] = []
    by_code = report.findings_by_code()
    if by_code.get("GAP_AMBIGUITY"):
        sample = by_code["GAP_AMBIGUITY"][0]
        prompts.append(
            f"[First-Principles QA] Challenge `{sample.entity_id}`: {sample.message}. "
            "What observable artifact proves real progress rather than proxy activity?"
        )
    if by_code.get("GAP_COVERAGE"):
        sample = by_code["GAP_COVERAGE"][0]
        prompts.append(
            f"[Execution Coverage QA] Close `{sample.entity_id}`: {sample.message}. "
            "Should this become a deterministic $0 script or a bounded agent process?"
        )
    if by_code.get("GAP_GUARD"):
        sample = by_code["GAP_GUARD"][0]
        prompts.append(
            f"[Inverse / Pre-Mortem QA] Harden `{sample.entity_id}`: {sample.message}. "
            "What exact failure would go undetected tomorrow if this stays unguarded?"
        )
    if by_code.get("GAP_ORPHAN"):
        sample = by_code["GAP_ORPHAN"][0]
        prompts.append(
            f"[Portfolio Hygiene QA] Justify `{sample.entity_id}`: {sample.message}. "
            "Which active OB-* needs it, or should it be retired today?"
        )
    if by_code.get("GAP_CRYSTALLIZE"):
        sample = by_code["GAP_CRYSTALLIZE"][0]
        prompts.append(
            f"[Crystallization QA] Evaluate `{sample.entity_id}`: {sample.message}. "
            "Can the prompt contract be frozen into a script + regression test?"
        )
    if not prompts:
        prompts.append(
            "[Steady-State QA] Zero structural gaps detected. Challenge one active objective's "
            "`inverse_failure` premise to verify it is still falsifiable."
        )
    return prompts


def build_qa_report(graph: WorkspaceGraph, report: GapReport) -> dict:
    """Compile structured JSON QA Audit & Process-Level Report."""
    missing_automation = [
        {
            "repo": f.repo,
            "objective": f.entity_id,
            "category": f.category,
            "suggested_action": f.remediation,
            "owner_altitude": f.owner_altitude,
        }
        for f in report.findings
        if f.code == "GAP_COVERAGE"
    ]
    ambiguous_checklist = [
        {
            "repo": f.repo,
            "entity": f.entity_id,
            "category": f.category,
            "message": f.message,
            "owner_altitude": f.owner_altitude,
        }
        for f in report.findings
        if f.code == "GAP_AMBIGUITY"
    ]
    return {
        "home": report.home,
        "summary": {
            "repos": len(report.repos),
            "entities": len(graph.entities),
            "edges": len(graph.edges),
            "errors": report.error_count,
            "warnings": report.warning_count,
            "info": report.info_count,
        },
        "overall_score": report.overall_score.to_dict(),
        "scorecard": {k: v.to_dict() for k, v in sorted(report.scores.items())},
        "missing_automation": missing_automation,
        "ambiguous_objectives": ambiguous_checklist,
        "processes": _process_rows(graph, report),
        "findings": [f.to_dict() for f in report.findings],
        "review_prompts": _review_prompts(report),
    }


def render_qa_markdown(graph: WorkspaceGraph, report: GapReport) -> str:
    """Render deterministic Markdown QA Audit & Process-Level Reporting Brief."""
    data = build_qa_report(graph, report)
    ov = data["overall_score"]
    lines = [
        "# Holon Objective Graph — QA Audit Brief",
        "",
        f"**Overall Alignment Score:** **{ov['total']:.1f} / 100** "
        f"(errors: {report.error_count}, warnings: {report.warning_count}, info: {report.info_count})",
        "",
        "## Executive Alignment Scorecard",
        "",
        "| Scope | Total | Coverage | SMART | Guards | Zero-Orphan | Freshness |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for scope, sc in sorted(data["scorecard"].items()):
        lines.append(
            f"| `{scope}` | {sc['total']:.1f} | {sc['coverage']:.1f} | {sc['smart_clarity']:.1f} | "
            f"{sc['guard_coverage']:.1f} | {sc['zero_orphan']:.1f} | {sc['freshness']:.1f} |"
        )
    lines += [
        "",
        "## Missing Tooling & Automation Checklist",
        "",
    ]
    if data["missing_automation"]:
        for item in data["missing_automation"]:
            lines.append(
                f"- [ ] `{item['objective']}` ({item['category']}, owner: `{item['owner_altitude']}`) — "
                f"{item['suggested_action']}"
            )
    else:
        lines.append("- None detected.")

    lines += [
        "",
        "## Ambiguous Objective & Pre-Mortem Checklist",
        "",
    ]
    if data["ambiguous_objectives"]:
        for item in data["ambiguous_objectives"]:
            lines.append(
                f"- [ ] `{item['entity']}` ({item['category']}, route: `{item['owner_altitude']}`) — "
                f"{item['message']}"
            )
    else:
        lines.append("- None detected.")

    lines += [
        "",
        "## Process-Level Report",
        "",
        "| Process | Objectives | Lane | Owner | EA Clause | Guards | Telemetry | Status |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for p in data["processes"]:
        obs = ", ".join(p["objectives"]) or "-"
        gs = ", ".join(p["guards"]) or "-"
        if p["runs"]:
            pr = f"{p['pass_rate'] * 100:.0f}%" if p["pass_rate"] is not None else "-"
            tel_s = f"{p['runs']}r / {pr} / {p['avg_tokens_in']}tok / ${p['avg_cost']}"
        else:
            tel_s = "-"
        lines.append(
            f"| `{p['process']}` | {obs} | `{p['lane']}` | `{p['owner_role'] or '-'}` | "
            f"`{p['external_action_clause'] or '-'}` | {gs} | {tel_s} | `{p['state']}` |"
        )
    if not data["processes"]:
        lines.append("| - | - | - | - | - | - | - | - |")

    lines += [
        "",
        "## Guided First-Principles & Inverse-Thinking Prompts",
        "",
    ]
    for prompt in data["review_prompts"]:
        lines.append(f"- {prompt}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# DeptQAReport — unified per-department QA view (Sprint 3 spine, Task 3.1.4)
# ---------------------------------------------------------------------------

def _tooling_hints(graph: WorkspaceGraph) -> list[dict]:
    """Duplicate script stems and identical normalized process/script names per repo."""
    hints: list[dict] = []
    by_stem: dict[tuple[str, str], list[str]] = {}
    for art in graph.disk_artifacts:
        stem = art.rel_path.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
        by_stem.setdefault((art.ns, stem), []).append(art.rel_path)
    for (ns, stem), paths in sorted(by_stem.items()):
        if len(paths) > 1:
            hints.append({
                "kind": "duplicate_script_stem",
                "repo": ns,
                "stem": stem,
                "paths": sorted(paths),
                "message": f"{len(paths)} artifacts share stem `{stem}` in `{ns}`",
                "fix_hint": "Consolidate or rename so each automation has one canonical entrypoint.",
            })
    by_title: dict[tuple[str, str], list[str]] = {}
    for n in graph.entities.values():
        if n.kind in ("process", "script") and n.state not in ("retired", "deprecated"):
            norm = " ".join((n.title or "").lower().split())
            if norm:
                by_title.setdefault((n.ns, norm), []).append(n.qid)
    for (ns, title), qids in sorted(by_title.items()):
        if len(qids) > 1:
            hints.append({
                "kind": "duplicate_process_name",
                "repo": ns,
                "title": title,
                "entities": sorted(qids),
                "message": f"{len(qids)} active processes share the name `{title}` in `{ns}`",
                "fix_hint": "Disambiguate titles or merge duplicate process records.",
            })
    return hints


def build_dept_qa(graph: WorkspaceGraph, report: GapReport) -> dict:
    """Unified DeptQAReport: ambiguity + missing-process proposals + mode drift +
    tooling hints + unguarded ADRs, ordered by severity (errors first)."""
    from holon.graph import dag as dag_engine

    idx = dag_engine.build(graph)
    proposals = dag_engine.missing_process_proposals(idx)

    ambiguity = [
        {"repo": f.repo, "entity": f.entity_id, "category": f.category,
         "message": f.message, "owner_altitude": f.owner_altitude}
        for f in report.findings if f.code == "GAP_AMBIGUITY"
    ]
    coverage = [
        {"repo": f.repo, "entity": f.entity_id, "category": f.category,
         "message": f.message, "remediation": f.remediation,
         "severity": f.severity, "owner_altitude": f.owner_altitude}
        for f in report.findings if f.code == "GAP_COVERAGE"
    ]
    mode_drift = [c for c in coverage if c["category"] == "mode_drift"]
    missing_automation = [
        c for c in coverage
        if c["category"] in ("missing_process", "missing_live_automation", "missing_entry")
    ]
    guard = [
        {"repo": f.repo, "entity": f.entity_id, "category": f.category,
         "message": f.message, "remediation": f.remediation,
         "severity": f.severity}
        for f in report.findings
        if f.code == "GAP_GUARD" and f.category in ("unguarded_adr", "expired_waiver",
                                                  "missing_contract_clause")
    ]
    report_gaps = [
        {"repo": f.repo, "entity": f.entity_id, "category": f.category,
         "message": f.message, "remediation": f.remediation}
        for f in report.findings if f.code == "GAP_REPORT"
    ]
    orphans = [
        {"repo": f.repo, "entity": f.entity_id, "category": f.category,
         "message": f.message, "remediation": f.remediation}
        for f in report.findings if f.code == "GAP_ORPHAN"
    ]

    def _sev_key(item: dict) -> int:
        return 0 if item.get("severity") == "error" else (1 if item.get("severity") == "warning" else 2)

    coverage.sort(key=_sev_key)
    guard.sort(key=_sev_key)

    return {
        "home": report.home,
        "repos": report.repos,
        "generated_from": "graph.validate_workspace",
        "summary": {
            "errors": report.error_count,
            "warnings": report.warning_count,
            "info": report.info_count,
            "objectives": sum(
                1 for n in graph.entities.values()
                if n.kind in ("objective", "initiative")
            ),
            "processes": sum(1 for n in graph.entities.values() if n.kind == "process"),
        },
        "ambiguity_findings": ambiguity,
        "missing_process_proposals": proposals,
        "missing_automation": missing_automation,
        "mode_drift": mode_drift,
        "coverage_findings": coverage,
        "tooling_hints": _tooling_hints(graph),
        "unguarded_adrs": guard,
        "report_gaps": report_gaps,
        "orphan_findings": orphans,
    }


def render_dept_qa_markdown(graph: WorkspaceGraph, report: GapReport) -> str:
    """Markdown rendering of the unified DeptQAReport."""
    data = build_dept_qa(graph, report)
    s = data["summary"]
    lines = [
        "# Holon Dept QA Report",
        "",
        f"**Findings:** {s['errors']} error(s), {s['warnings']} warning(s), {s['info']} info — "
        f"{s['objectives']} objectives, {s['processes']} processes across {len(data['repos'])} repo(s)",
        "",
        "## Ambiguity Findings",
        "",
    ]
    if data["ambiguity_findings"]:
        for a in data["ambiguity_findings"]:
            lines.append(f"- `{a['entity']}` ({a['category']}, {a['owner_altitude']}): {a['message']}")
    else:
        lines.append("- None.")
    lines += ["", "## Missing Process Proposals", ""]
    if data["missing_process_proposals"]:
        for p in data["missing_process_proposals"]:
            lines.append(f"- `{p['objective_id']}` ({p['repo']}, lane `{p['suggested_lane']}`): {p['rationale']}")
    else:
        lines.append("- None.")
    lines += ["", "## Mode Drift (declared vs observed lane)", ""]
    if data["mode_drift"]:
        for m in data["mode_drift"]:
            lines.append(f"- `{m['entity']}`: {m['message']}")
    else:
        lines.append("- None.")
    lines += ["", "## Missing / Broken Automation", ""]
    if data["missing_automation"]:
        for m in data["missing_automation"]:
            lines.append(f"- `{m['entity']}` ({m['category']}): {m['message']}")
    else:
        lines.append("- None.")
    lines += ["", "## Tooling Hints (duplicates / broken)", ""]
    if data["tooling_hints"]:
        for t in data["tooling_hints"]:
            lines.append(f"- {t['message']} — {t['fix_hint']}")
    else:
        lines.append("- None.")
    lines += ["", "## Unguarded ADRs & External-Action Gaps", ""]
    if data["unguarded_adrs"]:
        for g in data["unguarded_adrs"]:
            lines.append(f"- `{g['entity']}` ({g['category']}): {g['message']}")
    else:
        lines.append("- None.")
    lines += ["", "## Report Contract Gaps", ""]
    if data["report_gaps"]:
        for r in data["report_gaps"]:
            lines.append(f"- `{r['entity']}` ({r['category']}): {r['message']}")
    else:
        lines.append("- None.")
    return "\n".join(lines) + "\n"
