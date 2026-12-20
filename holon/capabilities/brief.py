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


# ══════════════════════════════════════════════════════════════════════════
# brief v2 — the 3-altitude context compiler (Sprint 6, Task 6.1)
# ══════════════════════════════════════════════════════════════════════════
#
# `compile_brief` above is the v1 packet (kept for compatibility). `compile_brief_v2`
# is the structured `BriefPayload` the Sprint-6 surfaces share: `holon brief`,
# `holon enter`, the MCP tools and the Sprint-7 dashboard all render the same
# sections. L1 stays clean: every live-state read (run stats, ProcessReports,
# DeptQA, lint, roster, contracts, evolution counters, memory) arrives in `ctx`,
# assembled by `holon.execution.brief_context` — this module never imports
# `holon.execution.*`.

BRIEF_V2_DEFAULT_BUDGETS = {"ceo": 16000, "hod": 14000, "employee": 10000}
_BRIEF_V2_ALIASES = {"emp": "employee", "board": "ceo"}
_BRIEF_V2_ALTITUDES = ("ceo", "hod", "employee")

# Fallback deny summary when the L2 collector didn't inject live globs — keeps
# the wall visible without duplicating `holon/execution/policy.py` (L1 must not
# import L2; session `policy.json` always carries the exact globs).
_DENY_FALLBACK = ("kernel/governance surfaces (`holon/`, `objectives/`, "
                  "`external_actions.contract.toml`, `signing_key*`, guard "
                  "weakening) — exact globs in session `policy.json`")


def _v2_altitude(alt: str | None) -> str:
    a = (alt or "ceo").strip().lower()
    a = _BRIEF_V2_ALIASES.get(a, a)
    if a not in _BRIEF_V2_ALTITUDES:
        raise ValueError(f"invalid altitude {alt!r}; expected one of {_BRIEF_V2_ALTITUDES}")
    return a


def _scope_label_for(root: Path, slug: str | None, explicit_scope: str | None) -> str:
    """`venture:<slug>`/`service:<slug>`/`plugin:<slug>`/`holding` for shard routing."""
    if explicit_scope:
        s = explicit_scope.strip()
        if s == "holding" or ":" in s:
            return s
        slug = slug or s
    if not slug:
        return "holding"
    tp = TopologyPaths(root)
    for prefix, cand in (("venture", tp.ventures / slug), ("service", tp.services / slug),
                         ("plugin", tp.plugins / slug)):
        if cand.is_dir():
            return f"{prefix}:{slug}"
    return f"venture:{slug}"


def _na(v) -> str:
    return "N/A" if v is None or v == "" else str(v)


def _pct(v) -> str:
    return "N/A" if v is None else f"{float(v) * 100:.0f}%"


def _find_process_node(graph, process_id: str | None):
    if not process_id or graph is None:
        return None
    want = process_id.strip()
    for n in graph.entities.values():
        if n.kind != "process":
            continue
        if n.id == want or n.qid == want or n.qid.endswith(":" + want):
            return n
    return None


def _process_spec_text(repo: Path | None, process_id: str | None, max_chars: int = 1800) -> str:
    """The owned `PR-*` spec: `processes/<id>.md` (or `<id>/SPEC.md`), read-only."""
    if not process_id or repo is None:
        return ""
    pdir = repo / "processes"
    for cand in (pdir / f"{process_id}.md", pdir / process_id / "SPEC.md",
                 pdir / process_id / "README.md"):
        if cand.is_file():
            try:
                text = cand.read_text(encoding="utf-8", errors="ignore").strip()
            except OSError:
                return ""
            if len(text) > max_chars:
                text = text[: max_chars - 3].rstrip() + "..."
            return text
    return ""


def _proc_report_for(ctx: dict, process_id: str | None) -> dict | None:
    if not process_id:
        return None
    want = process_id.strip()
    for p in (ctx.get("dept_report") or {}).get("processes") or []:
        pid = str(p.get("process_id") or "")
        if pid == want or pid.endswith(":" + want) or want.endswith(":" + pid):
            return p
    return None


def _lint_top(ctx: dict, limit: int = 6) -> list[str]:
    lint = ctx.get("lint") or {}
    counts = lint.get("counts") or {}
    lines = [f"dept_lint: {counts.get('errors', 0)} errors / "
             f"{counts.get('warnings', 0)} warnings / {counts.get('info', 0)} info"]
    for f in (lint.get("findings") or [])[:limit]:
        if f.get("severity") in ("error", "warning"):
            lines.append(f"- [{f.get('severity')}] {f.get('rule_id')}: "
                         f"{str(f.get('message') or '')[:140]}")
    return lines


def _qa_hotspots(ctx: dict, limit: int = 6) -> list[str]:
    """QA/ambiguity/missing-process hotspots from the L2 `dept_qa` report
    (`qa_auditor.build_dept_qa` shape) plus dept_lint's own finding stream."""
    lines: list[str] = []
    qa = ctx.get("dept_qa") or {}
    for m in (qa.get("missing_process_proposals") or [])[:limit]:
        title = m.get("title") or m.get("objective_id") or str(m)[:80]
        lane = m.get("suggested_lane")
        lines.append(f"- missing-process proposal `{m.get('objective_id') or '?'}`: "
                     f"{str(title)[:110]}" + (f" (lane={lane})" if lane else ""))
    for u in (qa.get("unguarded_adrs") or [])[:3]:
        lines.append(f"- unguarded ADR: {str(u.get('entity') or u.get('message') or '')[:120]}")
    for f in (qa.get("ambiguity_findings") or [])[:limit]:
        lines.append(f"- ambiguity `{f.get('entity') or '?'}`: "
                     f"{str(f.get('message') or '')[:120]}")
    for f in (qa.get("orphan_findings") or [])[:3]:
        lines.append(f"- orphan: {str(f.get('message') or f.get('entity') or '')[:120]}")
    for f in (qa.get("mode_drift") or [])[:3]:
        lines.append(f"- mode drift: {str(f.get('entity') or f.get('message') or '')[:120]}")
    # dept_lint carries the duplicate-script-stem and guardrail findings QA does not.
    lint = ctx.get("lint") or {}
    for f in (lint.get("findings") or []):
        if len(lines) >= limit * 2:
            break
        if f.get("severity") == "error":
            lines.append(f"- lint [{f.get('rule_id')}]: {str(f.get('message') or '')[:120]}")
    return lines[: limit * 2]


def _evo_line(ctx: dict) -> str:
    evo = ctx.get("evolution") or {}
    cfg = evo.get("config") or {}
    parts = []
    for tier in ("emp", "hod", "ceo"):
        n = cfg.get(f"{tier}_every_ops") or cfg.get(f"{tier}_ops_n")
        if n:
            parts.append(f"{tier} every {n} ops")
    if evo.get("dispatch_today"):
        d = evo["dispatch_today"]
        parts.append(f"agentic dispatches today: {d}")
    for s in (evo.get("scopes") or [])[:4]:
        parts.append(f"`{s.get('scope_id') or s.get('scope_key')}` "
                     f"ops_since_review={s.get('ops_since_review', '?')}")
    return "; ".join(parts) if parts else "no evolution counters recorded"


def _roster_lines(ctx: dict, limit: int = 12) -> list[str]:
    out = []
    for e in (ctx.get("roster") or [])[:limit]:
        roles = str(e.get("roles") or "")
        out.append(f"- `{e['id']}` {e.get('name') or ''} — {e.get('title') or ''} "
                   f"[{e.get('status', '')}]" + (f" roles={roles}" if roles else ""))
    return out


def _automation_lines(ctx: dict, limit: int = 10) -> list[str]:
    out = []
    for a in (ctx.get("automations") or [])[:limit]:
        purpose = str(a.get("purpose") or "")[:80]
        out.append(f"- `{a.get('unit')}` ({a.get('kind')}) {purpose}"
                   + (f" cadence={a['cadence']}" if a.get("cadence") else ""))
    return out


def _pending_lines(ctx: dict) -> list[str]:
    out = []
    for o in (ctx.get("pending_objectives") or [])[:10]:
        out.append(f"- `{o['qid']}` [{o['state']}] {o.get('title') or ''}")
    c = ctx.get("contract") or {}
    if c.get("contract_status"):
        out.append(f"- contract `{c['contract_status']}`: "
                   f"{c.get('draft_clauses', 0)} draft / {c.get('active_clauses', 0)} active EA clauses")
    for cl in (c.get("clauses") or [])[:8]:
        if cl.get("status") == "draft":
            out.append(f"  - draft clause `{cl.get('id')}` {cl.get('name') or ''}")
    return out


def _memory_lines(ctx: dict, limit: int = 6) -> list[str]:
    out = []
    for m in (ctx.get("memory") or [])[:limit]:
        out.append(f"- [{m.get('kind')}] ({m.get('scope')}) {m.get('content')}")
    return out


def _write_paths_block(ctx: dict, brief_repo: Path | None, employee: bool) -> str:
    compiled = _extract_compiled_block(brief_repo, "AGENTS.md", "typology_map") if brief_repo else ""
    if compiled:
        body = compiled
    else:
        body = ("- Scripts → `scripts/` | Processes → `processes/` | Skills → `skills/`\n"
                "- Objectives → `objectives/` | ADRs → `adrs/` | Guards → `guards/`\n"
                "- Scratch/reports → `var/tmp/`, `var/reports/` | Media/DBs → `var/media/<slug>/`")
    lines = ["## Write paths (canonical)", body,
             "- Never drop `.tmp`/`.bak`/loose `report*.md`/secrets into repo root or git!"]
    denied = ctx.get("denied_write_globs") or []
    if denied:
        lines.append("- Denied to this altitude: " + ", ".join(f"`{g}`" for g in denied[:14]))
    return "\n".join(lines)


def _cmd_cheatsheet(alt: str) -> str:
    base = ("`holon status` · `holon brief --auto-detect-cwd .` · `holon task list` · "
            "`holon claim` · `holon submit` · `holon run show <id>` · `holon msg inbox` · "
            "`holon memory search <q>` · `holon recall <q>` · `holon kb list` · "
            "`holon dept report <slug>` · `holon process report <PR>` · `holon lint`")
    if alt == "ceo":
        return ("`holon board list|pack|decide` · `holon dept report <slug>` · "
                "`holon evolve status|intake` · `holon approval triage` · `holon contract status` · "
                + base)
    if alt == "hod":
        return ("`holon dept report <slug>` · `holon process report <PR>` · "
                "`holon graph qa --venture <slug>` · `holon evolve status` · `holon hr list` · "
                + base)
    return ("`holon task show <ref>` · `holon run show <id>` · `holon process report <PR>` · "
            "`holon memory context` · `holon skill list` · " + base)


def _scorecard_lines(graph, gap_report, ctx: dict) -> list[str]:
    """CEO §2: OB-* attainment scorecard, holding + per-venture, honest N/A."""
    lines = []
    objs = [n for n in graph.entities.values() if n.kind == "objective"] \
        if graph is not None else []
    by_ns: dict[str, list] = {}
    for o in objs:
        by_ns.setdefault(o.ns or "holding", []).append(o)
    gap_counts: dict[str, dict[str, int]] = {}
    if gap_report is not None:
        for f in getattr(gap_report, "findings", []) or []:
            code = str(getattr(f, "code", "") or "")
            if code.startswith("GAP_"):
                ent = str(getattr(f, "entity_id", "") or "")
                ns = ent.split(":")[0] if ":" in ent else "holding"
                gap_counts.setdefault(ns, {})[code] = gap_counts.setdefault(ns, {}).get(code, 0) + 1
    for ns in sorted(by_ns):
        states: dict[str, int] = {}
        for o in by_ns[ns]:
            states[o.state] = states.get(o.state, 0) + 1
        state_s = ", ".join(f"{k}={v}" for k, v in sorted(states.items())) or "none"
        gaps = gap_counts.get(ns) or {}
        gap_s = ", ".join(f"{k}×{v}" for k, v in sorted(gaps.items())) or "no GAP_*"
        lines.append(f"- `{ns}`: {len(by_ns[ns])} objective(s) [{state_s}] | {gap_s} | "
                     f"attainment N/A (no metric feed wired)")
    if not lines:
        lines.append("- No `OB-*` objectives in the federated graph (schema_version=2 repos "
                     "carry none until the Board promotes them).")
    return lines[:24]


def _dept_health_lines(ctx: dict) -> list[str]:
    """CEO §3 / HOD §3 helpers: per-scope operational health rows."""
    lines = []
    reports = ctx.get("dept_reports") or {}
    repos = {r["scope"]: r for r in (ctx.get("repos") or [])}
    for label in sorted(reports):
        dr = reports[label] or {}
        procs = dr.get("processes") or []
        runs = sum(int(p.get("run_count") or 0) for p in procs)
        succ = [p.get("success_rate") for p in procs if p.get("success_rate") is not None]
        det = [p.get("deterministic_ratio") for p in procs if p.get("deterministic_ratio") is not None]
        drift = dr.get("mode_drift") or []
        qa_sum = ((dr.get("qa") or {}).get("summary")) or {}
        lint_counts = {"errors": qa_sum.get("errors", "?"),
                       "warnings": qa_sum.get("warnings", "?")}
        g = repos.get(label) or {}
        lines.append(
            f"- `{label}`: PR active={sum(1 for p in procs)}/{len(procs)} "
            f"runs={runs} success={_pct(sum(succ)/len(succ) if succ else None)} "
            f"det={_pct(sum(det)/len(det) if det else None)} "
            f"drift={','.join(str(d) for d in drift[:3]) or '0'} "
            f"lint E/W={lint_counts.get('errors','?')}/{lint_counts.get('warnings','?')} "
            f"dirty={_na(g.get('dirty'))} last={str(g.get('last_commit') or 'N/A')[:10]}")
    if not lines:
        dr = ctx.get("dept_report") or {}
        procs = dr.get("processes") or []
        runs = sum(int(p.get("run_count") or 0) for p in procs)
        lines.append(f"- scope `{ctx.get('scope_label', 'holding')}`: "
                     f"{len(procs)} process(es), runs={runs}, "
                     f"with_runs={dr.get('with_runs', 0)}, mode_drift={len(dr.get('mode_drift') or [])}")
    return lines


def _proc_matrix_lines(ctx: dict, limit: int = 14) -> list[str]:
    """HOD §3: the Process Report Matrix — honest N/A everywhere unmeasured."""
    lines = []
    for p in ((ctx.get("dept_report") or {}).get("processes") or [])[:limit]:
        pid = str(p.get("process_id") or "")
        lines.append(
            f"- `{pid}` mode {p.get('mode_declared') or 'N/A'}/{p.get('mode_observed') or 'N/A'} "
            f"runs={p.get('run_count', 0)} succ={_pct(p.get('success_rate')) if p.get('run_count') else 'N/A'} "
            f"dur={_na(p.get('avg_duration_s'))}s tok={_na(p.get('avg_tokens'))} "
            f"det={_pct(p.get('deterministic_ratio')) if p.get('run_count') else 'N/A'} "
            f"guard={p.get('guard_status', 'unknown')} cryst={_na(p.get('crystallization_score'))}")
    return lines or ["- No `PR-*` process nodes in scope."]


def _objective_lines(graph, slug: str | None, proc_id: str | None) -> list[str]:
    lines: list[str] = []
    nodes = list(graph.entities.values()) if graph is not None else []
    if slug:
        nodes = [n for n in nodes if n.ns.endswith(f":{slug}") or n.ns == slug]
    objs = sorted((n for n in nodes if n.kind == "objective"), key=lambda x: x.qid)
    if proc_id:
        linked = {e.dst for e in graph.edges
                  if e.rel == "enacts" and (e.src.endswith(f":{proc_id}") or e.src == proc_id)} \
            if graph is not None else set()
        pri = [n for n in objs if n.qid in linked]
        if pri:
            objs = pri
    for o in objs[:8]:
        metric = o.fields.get("measurable") or o.fields.get("specific") or "(unspecified)"
        inv = o.fields.get("inverse_failure") or "(missing inverse_failure!)"
        anti = o.fields.get("anti_goals") or o.fields.get("anti_goal") or ""
        lines.append(f"- `{o.qid}` [{o.state}] **{o.title}** | target: {metric} | "
                     f"inverse: {inv}" + (f" | anti-goals: {anti}" if anti else ""))
    return lines


def compile_brief_v2(home: Path | str, *, altitude: str | None = None,
                     scope: str | None = None, dept: str | None = None,
                     process: str | None = None,
                     budget_chars: int | None = None,
                     cwd: Path | str | None = None,
                     task_hint: str | None = None,
                     ctx: dict | None = None) -> dict[str, Any]:
    """Compile the structured 3-altitude cold-start brief (Sprint 6 Task 6.1).

    Returns a `BriefPayload` dict: `markdown` (budget-trimmed), `payload` (the same
    sections as structured data for `--format json`, `holon enter`, MCP and the
    Sprint-7 dashboard), plus provenance (`altitude`, `scope`, `budget_chars`,
    `markdown_chars`). `ctx` carries L2 telemetry assembled by
    `holon.execution.brief_context.collect_brief_context`; pass `{}`/None on an
    empty home — every section then reports honest `N/A`.
    """
    root = Path(home)
    ctx = dict(ctx or {})

    # Altitude: explicit flag wins; else cwd auto-detect; `process` implies employee.
    proc_flag = (process or "").strip() or None
    det_slug = det_proc = None
    if cwd is not None and (not altitude or not (scope or dept)):
        det_alt, det_scope = detect_altitude_from_cwd(root, cwd)
        alt = _v2_altitude(altitude or det_alt)
        det_slug, det_proc = _parse_scope(det_scope)
    else:
        alt = _v2_altitude(altitude or ("employee" if proc_flag else "ceo"))
    if proc_flag:
        alt = "employee"

    # Scope resolution, in precedence order: explicit --scope > --dept > cwd detect > ctx.
    slug, proc_id = det_slug, det_proc
    if dept:
        d_slug, d_proc = _parse_scope(dept)
        slug = d_slug or slug
        proc_id = proc_id or d_proc
    if scope:
        s_slug, s_proc = _parse_scope(scope)
        slug = s_slug or slug
        proc_id = s_proc or proc_id
    proc_id = proc_flag or (proc_id if alt == "employee" else None)
    if slug is None:
        slug = slug_from_ctx(ctx)
    scope_label = _scope_label_for(root, slug, scope)

    budget = int(budget_chars or BRIEF_V2_DEFAULT_BUDGETS[alt])

    graph = ctx.get("graph")
    gap_report = ctx.get("gap_report")
    if graph is None:
        graph = graph_loader.load_workspace_graph(root, venture=slug)
        gap_report = graph_validator.validate_workspace(graph)
    brief_repo = _resolve_brief_repo(root, slug)

    inv = _collect_inventory(root, slug)
    delta = _collect_live_delta(root, {"ceo": "ceo", "hod": "hod", "employee": "emp"}[alt])
    compass = context_inject.render_objective_compass(
        gap_report, altitude={"employee": "emp"}.get(alt, alt),
        scope=_graph_scope(graph, slug), max_chars=max(300, min(2400, budget // 3)))

    sections: list[tuple[str, str, int]] = []  # (title, body, trim_priority)

    # ── §1 identity + authority (priority 0 — never dropped) ──────────────
    if alt == "ceo":
        s1 = [
            f"# Holon Brief v2 — CEO · `{scope_label}`",
            "",
            "## 1. Identity & governance wall",
            "- Altitude `ceo`, scope `holding`: create/retire ventures & services, manage the "
            "holding, propose kernel mutations.",
            "- Board-only: `OB-*` promote/retire, spend > $0. Chair-only: `EA-*` sign/revoke. "
            "Kernel evolution flows through `evo/kernel/<id>` + the 6 protected paths "
            "(`holon policy check-staged` enforces).",
        ]
    elif alt == "hod":
        denied = ", ".join(f"`{g}`" for g in (ctx.get("denied_write_globs") or [])[:10]) or _DENY_FALLBACK
        s1 = [
            f"# Holon Brief v2 — HOD · `{slug or scope_label}`",
            "",
            "## 1. Identity, scope & guard rule",
            f"- Altitude `hod`, scope `{scope_label}`: hire/reassign inside the department, "
            "draft `OB-*`/`EA-*`/`AD-*`, graduate crystallized scripts.",
            "- Additive guard rule: you may strengthen `adrs/`, `guards/`, `checks.toml`, "
            "`processes/` — never delete/weaken them without a waiver + CEO/Board record.",
            f"- Denied paths: {denied}",
        ]
    else:
        node = _find_process_node(graph, proc_id)
        spec = _process_spec_text(brief_repo, proc_id)
        denied = ", ".join(f"`{g}`" for g in (ctx.get("denied_write_globs") or [])[:12]) or _DENY_FALLBACK
        s1 = [
            f"# Holon Brief v2 — EMPLOYEE · `{proc_id or scope_label}`",
            "",
            "## 1. Identity, owned process & writable surface",
            f"- Altitude `employee`, scope `{scope_label}`"
            + (f", owned process `{proc_id}`" if proc_id else " (no --process given)"),
            f"- Hard denied paths: {denied}",
        ]
        if node is not None:
            s1.append(f"- Process node `{node.qid}` [{node.state}]: {node.title}")
        if spec:
            s1 += ["", "### Owned process spec", "", spec]
    if task_hint:
        s1 += ["", f"- Task focus: {task_hint.strip()}"]
    sections.append(("Identity", "\n".join(s1), 0))

    # ── altitude-specific middle sections ────────────────────────────────
    if alt == "ceo":
        sections.append(("Scorecard", "## 2. Objective attainment scorecard\n\n"
                         + "\n".join(_scorecard_lines(graph, gap_report, ctx)), 1))
        sections.append(("DeptHealth", "## 3. Cross-dept operational health & delta\n\n"
                         + "\n".join(_dept_health_lines(ctx)), 2))
        hotspots = _qa_hotspots(ctx) + _lint_top(ctx, 4)
        sections.append(("Hotspots", "## 4. QA / ambiguity / missing-process hotspots\n\n"
                         + ("\n".join(hotspots) if hotspots else "- none recorded"), 3))
        sections.append(("ChairQueue", "## 5. Pending Chair items & structural deltas\n\n"
                         + ("\n".join(_pending_lines(ctx)) or "- none"), 3))
        sections.append(("Cheatsheet", "## 6. Command cheatsheet (core tier)\n\n"
                         + _cmd_cheatsheet("ceo") + "\n\n" + _evo_line(ctx), 4))
    elif alt == "hod":
        obj_lines = _objective_lines(graph, slug, None)
        sections.append(("Objectives", "## 2. Department objectives & GAP findings\n\n"
                         + (compass if compass else "- no objective compass") + "\n\n"
                         + ("\n".join(obj_lines) if obj_lines else "- no OB-* in scope"), 1))
        sections.append(("ProcMatrix", "## 3. Process report matrix\n\n"
                         + "\n".join(_proc_matrix_lines(ctx)), 2))
        inv_lines = []
        if inv["scripts"]:
            inv_lines.append("- Scripts: " + ", ".join(f"`{s}`" for s in inv["scripts"][:15]))
        if inv["processes"]:
            inv_lines.append("- Processes: " + ", ".join(f"`{p}`" for p in inv["processes"][:15]))
        inv_lines += _automation_lines(ctx, 8)
        if not inv_lines:
            inv_lines.append("- (no scripts/processes/automations recorded — reuse check: N/A)")
        sections.append(("Inventory", "## 4. Existing scripts & automations (anti-duplicate shield)\n\n"
                         + "\n".join(inv_lines), 1))
        qa_lines = _qa_hotspots(ctx, 5) + _lint_top(ctx, 5)
        sections.append(("DeptQA", "## 5. DeptQA / lint findings\n\n"
                         + ("\n".join(qa_lines) if qa_lines else "- clean"), 3))
        roster = _roster_lines(ctx)
        sections.append(("Roster", "## 6. Employee roster & evolution\n\n"
                         + ("\n".join(roster) if roster else "- no roster rows on this shard")
                         + "\n\n" + _evo_line(ctx), 3))
        sections.append(("WritePaths", _write_paths_block(ctx, brief_repo, False), 3))
        sections.append(("Cheatsheet", "## 8. Command cheatsheet (core tier)\n\n"
                         + _cmd_cheatsheet("hod"), 4))
    else:  # employee
        obj_lines = _objective_lines(graph, slug, proc_id)
        sections.append(("Objective", "## 2. Target objective (why this process exists)\n\n"
                         + (compass if compass else "- no objective compass") + "\n\n"
                         + ("\n".join(obj_lines) if obj_lines else
                            "- no linked OB-* found (process may be unlinked — check `holon graph qa`)"), 1))
        inv_lines = []
        if inv["scripts"]:
            inv_lines.append("- Scripts: " + ", ".join(f"`{s}`" for s in inv["scripts"][:15]))
        if inv["processes"]:
            inv_lines.append("- Processes: " + ", ".join(f"`{p}`" for p in inv["processes"][:15]))
        inv_lines += _automation_lines(ctx, 6)
        sections.append(("Reuse", "## 3. Existing scripts / tools / playbooks — REUSE BEFORE WRITING\n\n"
                         + ("\n".join(inv_lines) if inv_lines else "- (none recorded)"), 1))
        rep = _proc_report_for(ctx, proc_id)
        if rep:
            rc = rep.get("run_count") or 0
            body = [
                f"- runs={rc} success={_pct(rep.get('success_rate')) if rc else 'N/A'} "
                f"det={_pct(rep.get('deterministic_ratio')) if rc else 'N/A'} "
                f"avg_tok={_na(rep.get('avg_tokens'))} guard={rep.get('guard_status', 'unknown')} "
                f"cryst={_na(rep.get('crystallization_score'))}",
                f"- failure_classes: {', '.join(rep.get('failure_classes') or []) or '—'}",
                f"- mode: declared `{rep.get('mode_declared') or 'N/A'}` / "
                f"observed `{rep.get('mode_observed') or 'N/A'}`",
            ]
            evo_scopes = (ctx.get("evolution") or {}).get("scopes") or []
            for s in evo_scopes:
                if proc_id and proc_id in str(s.get("scope_id", "")):
                    cfg = (ctx.get("evolution") or {}).get("config") or {}
                    n = cfg.get("emp_every_ops") or cfg.get("emp_ops_n") or "?"
                    body.append(f"- ops_since_review={s.get('ops_since_review', '?')} / emp_every_ops={n}")
                    break
            sections.append(("Baseline", "## 4. Latest process baseline\n\n" + "\n".join(body), 2))
        else:
            sections.append(("Baseline", "## 4. Latest process baseline\n\n"
                             "- no ProcessReport telemetry for this process yet (runs=0 → N/A)", 2))
        mem = _memory_lines(ctx)
        sections.append(("Memory", "## 5. Scoped lessons & memory\n\n"
                         + ("\n".join(mem) if mem else "- no scoped lessons recorded"), 3))
        sections.append(("WritePaths", _write_paths_block(ctx, brief_repo, True), 3))
        sections.append(("Cheatsheet", "## 7. Command cheatsheet (core tier)\n\n"
                         + _cmd_cheatsheet("employee") + "\n\n" + _evo_line(ctx), 4))

    # CEO also gets write paths + cheatsheet ordering per spec §6 — cheatsheet already added.
    markdown = _assemble_budgeted(sections, budget)

    payload_sections = [{"id": title.lower(), "title": title, "priority": pri, "body": body}
                        for title, body, pri in sections]
    return {
        "version": 2,
        "altitude": alt,
        "scope": scope_label,
        "dept": slug,
        "process_id": proc_id,
        "budget_chars": budget,
        "markdown_chars": len(markdown),
        "markdown": markdown,
        "payload": {
            "altitude": alt,
            "scope": scope_label,
            "dept": slug,
            "process_id": proc_id,
            "sections": payload_sections,
            "inventory": inv,
            "delta": delta,
            "alignment_score": (gap_report.overall_score.total
                                if gap_report is not None and hasattr(gap_report.overall_score, "total")
                                else None),
        },
        "provenance": {
            "graph_repos": len(getattr(graph, "repos", {}) or {}),
            "processes_reported": (ctx.get("dept_report") or {}).get("process_count"),
            "lint_counts": (ctx.get("lint") or {}).get("counts"),
            "roster_size": len(ctx.get("roster") or []),
            "automations": len(ctx.get("automations") or []),
            "evolution": ctx.get("evolution") or {},
        },
    }


def slug_from_ctx(ctx: dict) -> str | None:
    return (ctx or {}).get("dept_slug")


def _graph_scope(graph, slug: str | None) -> str | None:
    if not slug or graph is None:
        return None
    for ns in getattr(graph, "repos", {}) or {}:
        if ns.endswith(f":{slug}") or ns == slug:
            return ns
    return None


__all__ = ["compile_brief", "compile_brief_v2", "detect_altitude_from_cwd",
           "BRIEF_V2_DEFAULT_BUDGETS"]
