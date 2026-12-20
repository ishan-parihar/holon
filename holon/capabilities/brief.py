"""Unified Cold-Start Context Compiler (`holon.capabilities.brief`).

Layer: L1 (`holon.capabilities.brief`, stdlib-only, `$0` deterministic, strictly read-only).

Assembles one priority-budgeted Markdown/JSON context packet for any altitude (`board`,
`ceo`, `hod`, `emp`) so cold-start sessions never duplicate scripts, violate write-path
contracts, or lose sight of their objective's SMART target and `inverse_failure`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from holon.core.secrets import is_sensitive_path
from holon.core.topology import TopologyPaths
from holon.graph import context_inject, dag as dag_engine
from holon.graph import loader as graph_loader, validator as graph_validator

_MARKER_RE = re.compile(
    r"<!--\s*genome:begin\s+([A-Za-z0-9_.:-]+)\s*-->\n?(.*?)<!--\s*genome:end\s+\1\s*-->",
    re.DOTALL,
)


def _extract_compiled_block(repo_root: Path, rel_path: str, block_name: str, *, max_chars: int = 1200) -> str:
    """Read a compiled `<!-- genome:begin <block> -->` summary safely (`E315` sensitive guard)."""
    hit, _reason = is_sensitive_path(rel_path)
    if hit:
        return ""
    fp = repo_root / rel_path
    if not fp.is_file():
        return ""
    try:
        text = fp.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    for m in _MARKER_RE.finditer(text):
        if m.group(1) == block_name:
            body = m.group(2).strip()
            if len(body) > max_chars:
                body = body[: max_chars - 3].rstrip() + "..."
            return body
    return ""


def _resolve_brief_repo(home: Path, slug: str | None) -> Path | None:
    tp = TopologyPaths(home)
    if slug:
        for cand in (tp.ventures / slug, tp.services / slug, tp.plugins / slug):
            if cand.is_dir():
                return cand
        return None
    return tp.holding if tp.holding.is_dir() else None

_ROLE_CHARTERS: dict[str, tuple[str, str, str]] = {
    "board": (
        "Approve/amend/retire `OB-*`, sign/revoke `EA-*`, approve financial spend > $0, waive ADRs.",
        "Direct script editing or process execution (delegate to CEO/HOD/EMP).",
        "Use `holon board pack` / `holon board decide` for all rulings.",
    ),
    "ceo": (
        "Create/retire ventures & services, manage holding, promote org graduations, revoke `EA-*`, propose kernel mutations.",
        "Approving/retiring `OB-*`, signing `EA-*`, approving spend > $0 without Board.",
        "`kernel.mutate` requires the Constitutional Gate (`evo/kernel/<id>` worktree + 6 checks + `pre-evo-*` tag).",
    ),
    "hod": (
        "Hire/reassign roles, create/amend `AD-*`, `G-*`, `P-*`, draft/propose `OB-*`, draft `EA-*`, graduate crystallized scripts.",
        "Approving/retiring `OB-*`, signing `EA-*`, mutating core kernel, approving spend > $0.",
        "Keep every active `OB-*` enacting at least one `P-*` and every `AD-*` guarded by `G-*`.",
    ),
    "emp": (
        "Execute owned internal processes, refactor owned scripts/prompts, draft crystallization candidates with zero friction.",
        "Foreign ventures/processes, approving `OB-*`, signing `EA-*`, hiring/firing, mutating core kernel, spend > $0.",
        "External actions require a signed `EA-*` clause matching live `entry_sha256`.",
    ),
}


def detect_altitude_from_cwd(home: Path | str, cwd: Path | str) -> tuple[str, str]:
    """Infer `(altitude, scope)` deterministically from `cwd` relative to `$HOLON_HOME`."""
    root = Path(home).resolve()
    cur = Path(cwd).resolve()
    try:
        rel = cur.relative_to(root)
    except ValueError:
        return ("ceo", "holding")

    parts = rel.parts
    if not parts:
        return ("ceo", "holding")
    if parts[0] == "holding":
        if len(parts) >= 2 and parts[1] == "board":
            return ("board", "holding")
        return ("ceo", "holding")
    if parts[0] in ("ventures", "services") and len(parts) >= 2:
        slug = parts[1]
        if len(parts) >= 4 and parts[2] == "processes":
            return ("emp", f"{slug}:{parts[3]}")
        return ("hod", slug)
    if parts[0] == "plugins" and len(parts) >= 2:
        return ("hod", parts[1])
    return ("ceo", "holding")


def _parse_scope(scope: str | None) -> tuple[str | None, str | None]:
    """Split `<slug>:<P-xxx>` into `(slug, process_id)`."""
    if not scope or scope == "holding":
        return None, None
    s = scope.strip()
    if s.startswith(("venture:", "service:", "plugin:")):
        s = s.split(":", 1)[1]
    if ":" in s:
        slug, proc = s.split(":", 1)
        return slug.strip() or None, proc.strip() or None
    return s, None


def _collect_inventory(home: Path, slug: str | None) -> dict[str, list[str]]:
    tp = TopologyPaths(home)
    scripts: list[str] = []
    processes: list[str] = []
    skills: list[str] = []
    services: list[str] = []

    if tp.services.is_dir():
        services = sorted(p.name for p in tp.services.iterdir() if p.is_dir() and not p.name.startswith("."))

    targets: list[tuple[str, Path]] = []
    if slug:
        for prefix, cand in (("venture", tp.ventures / slug), ("service", tp.services / slug), ("plugin", tp.plugins / slug)):
            if cand.is_dir():
                targets.append((slug, cand))
    else:
        for ns, repo_root in sorted(tp.all_repos().items()):
            targets.append((ns, repo_root))

    for label, repo_root in targets:
        sdir = repo_root / "scripts"
        if sdir.is_dir():
            for f in sorted(sdir.rglob("*.py")):
                if "__pycache__" not in f.parts:
                    scripts.append(f"{label}:scripts/{f.relative_to(sdir).as_posix()}")
        pdir = repo_root / "processes"
        if pdir.is_dir():
            for p in sorted(pdir.iterdir()):
                if not p.name.startswith("."):
                    processes.append(f"{label}:processes/{p.name}")
        skdir = repo_root / "skills"
        if skdir.is_dir():
            for p in sorted(skdir.iterdir()):
                if not p.name.startswith("."):
                    skills.append(f"{label}:skills/{p.name}")

    return {"scripts": scripts, "processes": processes, "skills": skills, "services": services}


def _collect_live_delta(home: Path, altitude: str) -> dict[str, Any]:
    delta: dict[str, Any] = {
        "pending_gates": 0,
        "open_incidents": 0,
        "cross_venture_clusters": 0,
        "due_evolutions": 0,
        "leverage_pct": 0.0,
    }
    try:
        from holon.planes.governance import gate_queue
        pending = gate_queue.list_requests(gate_queue.default_gate_db_path(home), status="pending", readonly=True)
        delta["pending_gates"] = len(pending)
    except Exception:
        pass
    try:
        from holon.planes.immune import incidents as immune_incidents
        idb = immune_incidents.default_immune_db_path(home)
        open_inc = immune_incidents.list_incidents(idb, status="open", readonly=True)
        clusters = immune_incidents.detect_cross_venture_clusters(idb, min_ventures=2, readonly=True)
        delta["open_incidents"] = len(open_inc)
        delta["cross_venture_clusters"] = len(clusters)
    except Exception:
        pass
    try:
        from holon.planes.evolution import crystallize, scheduler
        due = scheduler.evaluate_due(
            scheduler.default_evolution_db_path(home),
            altitude=altitude if altitude in ("emp", "hod", "ceo") else None,
            readonly=True,
        )
        delta["due_evolutions"] = len(due)
        trials = crystallize.list_trials(crystallize.default_crystallize_db_path(home), status="graduated", readonly=True)
        lev = crystallize.autonomy_leverage_report([], trials)
        delta["leverage_pct"] = float(lev.get("leverage_pct", 0.0))
        delta["graduated_trials"] = len(trials)
    except Exception:
        pass
    return delta


def _objective_details(graph: Any, slug: str | None, proc_id: str | None) -> list[str]:
    lines: list[str] = []
    nodes = list(graph.entities.values())
    if slug:
        nodes = [n for n in nodes if n.ns.endswith(f":{slug}") or n.ns == slug]
    objs = sorted((n for n in nodes if n.kind == "objective"), key=lambda x: x.qid)
    if proc_id:
        linked_targets = {
            e.dst for e in graph.edges
            if e.rel == "enacts" and (e.src.endswith(f":{proc_id}") or e.src == proc_id)
        }
        prioritized = [n for n in objs if n.qid in linked_targets]
        if prioritized:
            objs = prioritized
    for o in objs[:6]:
        smart = o.fields.get("measurable") or o.fields.get("specific") or "(unspecified)"
        inv = o.fields.get("inverse_failure") or "(missing inverse_failure!)"
        lines.append(f"- `{o.qid}` [{o.state}] **{o.title}** | target: {smart} | inverse: {inv}")
    return lines


def _assemble_budgeted(
    sections: list[tuple[str, str, int]],
    budget_chars: int,
) -> str:
    """Assemble priority-ordered sections strictly within `budget_chars`.

    Higher priority number = trimmed FIRST. Priority 0 (Authority) and Priority 1..3
    (Objectives, Anti-Duplication, Write Paths) are preserved while verbose tails trim first.
    """
    full = "\n\n".join(body for _, body, _ in sections).rstrip() + "\n"
    if len(full) <= budget_chars:
        return full

    mutable = [[t, b, p] for t, b, p in sections]
    order = sorted(range(len(mutable)), key=lambda i: -mutable[i][2])
    suffix = "\n... (trimmed)"

    for idx in order:
        current = "\n\n".join(m[1] for m in mutable).rstrip() + "\n"
        overflow = len(current) - budget_chars
        if overflow <= 0:
            break
        body = mutable[idx][1]
        lines = body.splitlines()
        head = "\n".join(lines[: min(2, len(lines))])
        target_len = max(len(head), len(body) - overflow - len(suffix))
        if target_len < len(body):
            clipped = body[:target_len].rsplit("\n", 1)[0]
            if len(clipped) < len(head):
                clipped = head
            mutable[idx][1] = clipped + suffix

    out = "\n\n".join(m[1] for m in mutable).rstrip() + "\n"
    if len(out) > budget_chars:
        out = out[: max(0, budget_chars - 14)].rstrip() + "\n... (trimmed)\n"
    return out


def compile_brief(
    home: Path | str,
    *,
    altitude: str | None = None,
    scope: str | None = None,
    budget_chars: int = 16000,
    cwd: Path | str | None = None,
    task_hint: str | None = None,
) -> dict[str, Any]:
    """Compile a deterministic cold-start brief strictly obeying `budget_chars`."""
    root = Path(home)
    if cwd is not None and (not altitude or not scope):
        det_alt, det_scope = detect_altitude_from_cwd(root, cwd)
        alt = (altitude or det_alt).strip().lower()
        resolved_scope = scope or det_scope
    else:
        alt = (altitude or "ceo").strip().lower()
        resolved_scope = scope or "holding"
    if alt not in _ROLE_CHARTERS:
        raise ValueError(f"invalid altitude {alt!r}; expected one of {tuple(_ROLE_CHARTERS)}")

    slug, proc_id = _parse_scope(resolved_scope)
    allowed, denied, note = _ROLE_CHARTERS[alt]

    # L1 read-only graph load & validation.
    graph = graph_loader.load_workspace_graph(root, venture=slug)
    report = graph_validator.validate_workspace(graph)
    graph_scope = None
    if slug:
        for ns in graph.repos:
            if ns.endswith(f":{slug}") or ns == slug:
                graph_scope = ns
                break
    compass = context_inject.render_objective_compass(
        report,
        altitude=alt,
        scope=graph_scope,
        max_chars=max(300, min(2400, budget_chars // 3)),
    )
    obj_lines = _objective_details(graph, slug, proc_id)
    inv = _collect_inventory(root, slug)
    delta = _collect_live_delta(root, alt)

    # 1. Role Charter & Authority Boundary (priority 0 — never drop!)
    s1 = "\n".join([
        f"# Holon Cold-Start Brief ({alt.upper()} · `{resolved_scope}`)",
        "",
        "## 1. Role Charter & Authority",
        f"- **Allowed:** {allowed}",
        f"- **Denied:** {denied}",
        f"- **Gate:** {note}",
        *(["- **Task focus:** " + task_hint.strip()] if task_hint else []),
    ])

    # 2. Objective Compass (priority 1)
    s2_parts = ["## 2. Objective Compass", compass]
    if obj_lines:
        s2_parts.append("Linked objectives:\n" + "\n".join(obj_lines))
    s2 = "\n".join(s2_parts)

    # 3. Existing Infrastructure Inventory (priority 2 — anti-duplication shield!)
    s3_parts = ["## 3. Existing Infrastructure (Reuse Before Creating)"]
    if inv["scripts"]:
        s3_parts.append("- Scripts: " + ", ".join(f"`{s}`" for s in inv["scripts"][:20]))
    else:
        s3_parts.append("- Scripts: (none)")
    if inv["processes"]:
        s3_parts.append("- Processes: " + ", ".join(f"`{p}`" for p in inv["processes"][:20]))
    if inv["skills"]:
        s3_parts.append("- Skills: " + ", ".join(f"`{sk}`" for sk in inv["skills"][:15]))
    if inv["services"]:
        s3_parts.append("- Shared services: " + ", ".join(f"`{sv}`" for sv in inv["services"]))
    try:
        from holon.capabilities import cap_dirs as _cap_dirs, plugins as _plugins
        from holon.core.paths import Home as _Home
        plug_lines = _plugins.summary_lines(_Home(root), limit=5)
        cap_lines = _cap_dirs.summary_lines(root, dept=slug, limit=8)
        if plug_lines:
            s3_parts.append("- Installed plugins:\n" + "\n".join(f"  {ln}" for ln in plug_lines))
        if cap_lines:
            s3_parts.append("- Native capabilities:\n" + "\n".join(f"  {ln}" for ln in cap_lines))
    except Exception:
        pass
    s3 = "\n".join(s3_parts)

    # 4. Canonical Write-Path Contract (priority 3 — upstream Janitor!)
    brief_repo = _resolve_brief_repo(root, slug)
    compiled_typology = _extract_compiled_block(brief_repo, "AGENTS.md", "typology_map") if brief_repo else ""
    compiled_progress = _extract_compiled_block(brief_repo, "docs/PROGRESS.md", "state_rollup") if brief_repo else ""
    if compiled_typology:
        s4 = "\n".join([
            "## 4. Canonical Write Paths (compiled from `AGENTS.md`)",
            compiled_typology,
            "- Never drop `.tmp`/`.bak`/loose `report*.md`/secrets into repo root or git!",
        ])
    else:
        s4 = "\n".join([
            "## 4. Canonical Write Paths",
            "- Scripts → `scripts/` | Processes → `processes/` | Skills → `skills/`",
            "- Objectives → `objectives/` (Board approves) | ADRs → `adrs/` | Guards → `guards/`",
            "- Scratch/temp/reports → `var/tmp/`, `var/reports/` | Media/DBs → `var/media/<slug>/`",
            "- Never drop `.tmp`/`.bak`/loose `report*.md`/secrets into repo root or git!",
        ])

    # 5. Live Operational Delta (priority 4 — trims first under tight budget)
    align_score_obj = report.scores.get(graph_scope, report.overall_score) if graph_scope else report.overall_score
    align = align_score_obj.total
    align_label = align_score_obj.display() if hasattr(align_score_obj, "display") else (
        f"{align:.1f}/100" if isinstance(align, (int, float)) else "N/A (0 OB-*)"
    )
    uninit_repos = sorted(ns for ns, sc in report.scores.items() if not getattr(sc, "initialized", True))

    # DAG frontier + bottleneck + missing-process proposals (read-only, honest N/A).
    dag_idx = dag_engine.build(graph)
    frontier = dag_engine.execution_frontier(dag_idx, scope=graph_scope)
    bottlenecks = dag_engine.top_bottlenecks(dag_idx, limit=3)
    proposals = dag_engine.missing_process_proposals(dag_idx)
    next_cmds = {
        "board": "`holon board pack`, `holon board list`, `holon board decide`",
        "ceo": "`holon graph validate --all`, `holon evolve due --altitude ceo`, `holon board pack`",
        "hod": "`holon graph qa --venture " + (slug or "<slug>") + "`, `holon permit audit --all`, `holon evolve due --altitude hod`",
        "emp": "`holon graph validate --venture " + (slug or "<slug>") + "`, `holon permit status --all`, `holon evolve due --altitude emp`",
    }
    s5_lines = [
        "## 5. Live Operational Delta",
        (
            f"- Alignment: {align_label} | Errors: {report.error_count} | Warnings: {report.warning_count} "
            f"| Autonomy Leverage: {delta['leverage_pct']:.1f}%"
        ),
        (
            f"- Pending gates: {delta['pending_gates']} | Open incidents: {delta['open_incidents']} "
            f"(clusters={delta['cross_venture_clusters']}) | Due evolutions: {delta['due_evolutions']}"
        ),
        (
            f"- DAG frontier: {frontier['counts']['ready']} ready | "
            f"{frontier['counts']['missing_infra']} need process infra | "
            f"{frontier['counts']['waiting']} waiting on deps | "
            f"missing-process proposals: {len(proposals)}"
        ),
        *(
            [f"- Top bottleneck: `{bottlenecks[0]['qid']}` unblocks "
             f"{bottlenecks[0]['downstream_count']} node(s)"]
            if bottlenecks else []
        ),
        f"- Next commands: {next_cmds[alt]}",
    ]
    if compiled_progress:
        s5_lines.extend(["", "### Compiled Progress Rollup (`docs/PROGRESS.md`)", compiled_progress])
    s5 = "\n".join(s5_lines)

    markdown = _assemble_budgeted(
        [
            ("Authority", s1, 0),
            ("Objectives", s2, 1),
            ("Inventory", s3, 2),
            ("Write Paths", s4, 3),
            ("Delta", s5, 4),
        ],
        budget_chars,
    )

    return {
        "home": str(root),
        "altitude": alt,
        "scope": resolved_scope,
        "budget_chars": budget_chars,
        "markdown_chars": len(markdown),
        "alignment_score": round(float(align), 1) if isinstance(align, (int, float)) else None,
        "alignment_label": align_label,
        "uninitialized_repos": uninit_repos,
        "dag": {
            "frontier": frontier["counts"],
            "top_bottlenecks": bottlenecks,
            "missing_process_proposals": len(proposals),
            "critical_path_length": dag_engine.critical_path(dag_idx)["length"],
        },
        "inventory": inv,
        "delta": delta,
        "markdown": markdown,
    }


__all__ = ["compile_brief", "detect_altitude_from_cwd"]
