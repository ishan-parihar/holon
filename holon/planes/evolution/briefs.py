"""Deterministic ($0) fresh-init evolution brief compiler.

Layer: L3 (`holon.planes.evolution.briefs`, pure stdlib).

Compiles zero-carryover, cold-start briefs for `emp` (office setup + N=5 evolution),
`hod` (venture/service alignment + immune clusters), and `ceo` (holding scorecard +
autonomy leverage + Constitutional Gate reminder).
"""

from __future__ import annotations

from typing import Any


def _clip(text: str, max_chars: int) -> str:
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text
    suffix = "\n\n... [truncated to brief budget]"
    keep = max(0, max_chars - len(suffix))
    # Trim cleanly at a line boundary when possible.
    head = text[:keep]
    nl = head.rfind("\n")
    if nl > keep // 2:
        head = head[:nl]
    return head + suffix


def _fmt_bullets(items: list[str], empty_label: str = "- (none)") -> str:
    if not items:
        return empty_label
    return "\n".join(f"- {item}" for item in items)


def _emp_cold_start_brief(scope_id: str, ctx: dict[str, Any]) -> str:
    scripts = [str(s) for s in (ctx.get("existing_scripts") or [])]
    folders = [str(f) for f in (ctx.get("process_folders") or [])]
    objectives = ctx.get("objectives") or []
    permits = [str(p) for p in (ctx.get("signed_permits") or [])]
    obj_lines = []
    for ob in objectives:
        if isinstance(ob, dict):
            obj_lines.append(
                f"{ob.get('id', '?')}: {ob.get('title', '')} "
                f"| inverse_failure: {ob.get('inverse_failure', '(unset)')}"
            )
        else:
            obj_lines.append(str(ob))
    return "\n".join([
        f"# Fresh-Init Office Setup Brief — `emp:{scope_id}`",
        "",
        "Mode: **cold_start** (0 completed ops; set up your office before first run).",
        "",
        "## Existing Repo Scripts & Tools (Anti-Duplication Catalog)",
        _fmt_bullets(scripts, "- (no existing scripts registered)"),
        "",
        "## Canonical Process Folder Paths",
        _fmt_bullets(folders, "- processes/<process-slug>/"),
        "",
        "## Linked Objectives & Pre-Mortem (`inverse_failure`)",
        _fmt_bullets(obj_lines, "- (no objectives linked yet — request HOD binding)"),
        "",
        "## Signed External-Action Boundaries (`EA-*`)",
        _fmt_bullets(permits, "- internal only (no external action permit signed)"),
        "",
        "## First-Run Checklist",
        "- [ ] Confirm existing scripts above before writing any new helper.",
        "- [ ] Verify input/output schema and golden fixture path under process folder.",
        "- [ ] Confirm fail-closed external-action boundary (`internal` vs signed `EA-*`).",
        "- [ ] Record dry-run output and baseline latency/token usage on op #1.",
    ])


def _emp_evolution_brief(scope_id: str, ctx: dict[str, Any]) -> str:
    # Freeze ONE canonical slice so header count and rendered table rows can NEVER contradict.
    runs: list[dict[str, Any]] = [dict(r) for r in (ctx.get("runs") or [])]
    n_runs = len(runs)
    total_tokens = sum(int(r.get("tokens_in", 0) or 0) + int(r.get("tokens_out", 0) or 0) for r in runs)
    total_cost = sum(float(r.get("cost_usd", 0.0) or 0.0) for r in runs)
    passed = sum(1 for r in runs if str(r.get("status", "")).lower() in ("ok", "done", "passed", "success"))
    failed = n_runs - passed

    table_rows: list[str] = []
    for r in runs:
        rid = str(r.get("run_id", r.get("id", "?")))
        st = str(r.get("status", "unknown"))
        tok_in = int(r.get("tokens_in", 0) or 0)
        tok_out = int(r.get("tokens_out", 0) or 0)
        cost = float(r.get("cost_usd", 0.0) or 0.0)
        note = str(r.get("error", r.get("note", ""))).replace("|", "/").strip()[:60]
        table_rows.append(f"| {rid} | {st} | {tok_in} | {tok_out} | ${cost:.4f} | {note} |")

    assert len(table_rows) == n_runs, "emp evolution brief row count must equal frozen run count"

    clusters = [str(c) for c in (ctx.get("failure_clusters") or [])]
    cryst = ctx.get("crystallization_candidate")
    cryst_line = (
        f"Candidate ready: {cryst}" if cryst else "No crystallization candidate flagged yet."
    )

    lines = [
        f"# Fresh-Init Evolution Brief — `emp:{scope_id}`",
        "",
        f"Window: **{n_runs} runs** ({passed} passed, {failed} failed) "
        f"| Tokens: **{total_tokens}** | Cost: **${total_cost:.4f}**",
        "",
        f"## Run Trace Slice ({n_runs} rows)",
        "| run_id | status | tokens_in | tokens_out | cost_usd | note |",
        "|---|---|---:|---:|---:|---|",
    ]
    if table_rows:
        lines.extend(table_rows)
    else:
        lines.append("| (none) | - | 0 | 0 | $0.0000 | no runs in slice |")
    lines.extend([
        "",
        "## Failure Clusters",
        _fmt_bullets(clusters, "- (no failure clusters in window)"),
        "",
        "## Crystallization Check",
        f"- {cryst_line}",
        "",
        "## First-Principles / Red-Team / Inverse Prompts",
        "- First-principles: Which step in these runs is pure deterministic transform that can drop to a script?",
        "- Inverse thinking: What single silent failure could pass checks yet violate the linked objective?",
        "- Red-team: Which assumption in the prompt or fixture breaks on the next unseen input?",
    ])
    return "\n".join(lines)


def _hod_brief(scope_id: str, ctx: dict[str, Any]) -> str:
    alignment = ctx.get("alignment_score")
    align_str = f"{alignment}/100" if alignment is not None else "n/a"
    gaps = [str(g) for g in (ctx.get("gaps") or [])]
    emp_digests = [str(d) for d in (ctx.get("emp_evolutions") or [])]
    incidents = [str(i) for i in (ctx.get("immune_clusters") or [])]
    scoreboard = ctx.get("process_scoreboard") or []
    staffing = [str(s) for s in (ctx.get("staffing_notes") or [])]
    board_esc = [str(b) for b in (ctx.get("board_escalations") or [])]

    sb_lines = [
        "| process_id | lane | runs | pass_rate | cost_usd |",
        "|---|---|---:|---:|---:|",
    ]
    for p in scoreboard:
        if isinstance(p, dict):
            sb_lines.append(
                f"| {p.get('process_id', '?')} | {p.get('lane', '?')} | "
                f"{int(p.get('runs', 0) or 0)} | {float(p.get('pass_rate', 0.0) or 0.0):.0%} | "
                f"${float(p.get('cost_usd', 0.0) or 0.0):.4f} |"
            )
    if len(sb_lines) == 2:
        sb_lines.append("| (none) | - | 0 | 0% | $0.0000 |")

    return "\n".join([
        f"# Fresh-Init HOD Evolution Brief — `hod:{scope_id}`",
        "",
        f"Alignment Score: **{align_str}** | Open Gaps: **{len(gaps)}** "
        f"| Top Immune Clusters: **{len(incidents)}**",
        "",
        "## Gap Report (Missing Processes / Orphans / Unguarded ADRs)",
        _fmt_bullets(gaps, "- (no gaps reported)"),
        "",
        "## Recent Employee Evolution Digests",
        _fmt_bullets(emp_digests, "- (no employee evolutions in window)"),
        "",
        "## Top Clustered `immune_incidents`",
        _fmt_bullets(incidents, "- (no clustered incidents)"),
        "",
        "## Process Scoreboard",
        *sb_lines,
        "",
        "## Staffing & Role Notes",
        _fmt_bullets(staffing, "- (no staffing changes proposed)"),
        "",
        "## Board-Escalation Candidates",
        _fmt_bullets(board_esc, "- (none)"),
    ])


def _ceo_brief(scope_id: str, ctx: dict[str, Any]) -> str:
    ventures = ctx.get("ventures") or []
    lev = ctx.get("autonomy_leverage") or {}
    lev_pct = lev.get("leverage_pct")
    lev_str = f"{float(lev_pct):.1f}%" if lev_pct is not None else "n/a"
    tokens_saved = int(lev.get("est_tokens_saved", 0) or 0)
    cost_saved = float(lev.get("est_cost_saved_usd", 0.0) or 0.0)
    clusters = [str(c) for c in (ctx.get("cross_venture_clusters") or [])]
    svc_roi = [str(s) for s in (ctx.get("shared_service_roi") or [])]
    hod_audits = [str(h) for h in (ctx.get("hod_audits") or [])]
    pending_gates = int(ctx.get("pending_board_gates", 0) or 0)

    v_lines = [
        "| venture | alignment | slo_ok | cost_usd |",
        "|---|---:|---|---:|",
    ]
    for v in ventures:
        if isinstance(v, dict):
            v_lines.append(
                f"| {v.get('slug', '?')} | {v.get('alignment', 'n/a')} | "
                f"{'yes' if v.get('slo_ok', True) else 'NO'} | "
                f"${float(v.get('cost_usd', 0.0) or 0.0):.4f} |"
            )
    if len(v_lines) == 2:
        v_lines.append("| (none) | - | - | $0.0000 |")

    return "\n".join([
        f"# Fresh-Init CEO Evolution Brief — `ceo:{scope_id}`",
        "",
        f"Autonomy Leverage Ratio: **{lev_str}** "
        f"(est. saved: {tokens_saved} tokens / ${cost_saved:.4f}) "
        f"| Pending Board Gate Requests: **{pending_gates}**",
        "",
        "## Cross-Venture Alignment / SLO / Cost",
        *v_lines,
        "",
        "## Cross-Venture Immune Clusters",
        _fmt_bullets(clusters, "- (no cross-venture clusters)"),
        "",
        "## Shared-Service ROI",
        _fmt_bullets(svc_roi, "- (no shared-service metrics provided)"),
        "",
        "## Recent HOD Audits",
        _fmt_bullets(hod_audits, "- (no recent HOD audits)"),
        "",
        "## Kernel Mutation Reminder",
        "- Core kernel edits require `holon.planes.evolution.constitutional_gate` "
        "(isolated `evo/kernel/<id>` worktree, protected-gate tamper check, py311 syntax, "
        "DAG zero-cycle check, test suite, SLO canary, and `pre-evo-<id>` rollback tag).",
    ])


def compile_evolution_brief(
    altitude: str,
    scope_id: str,
    context: dict[str, Any] | None = None,
    *,
    cold_start: bool = False,
    max_chars: int = 16000,
) -> str:
    """Compile a deterministic, budgeted fresh-init Markdown brief for `emp`, `hod`, or `ceo`."""
    ctx = context or {}
    if altitude == "emp":
        body = _emp_cold_start_brief(scope_id, ctx) if cold_start else _emp_evolution_brief(scope_id, ctx)
    elif altitude == "hod":
        body = _hod_brief(scope_id, ctx)
    elif altitude == "ceo":
        body = _ceo_brief(scope_id, ctx)
    else:
        raise ValueError(f"invalid altitude {altitude!r}; expected 'emp', 'hod', or 'ceo'")
    return _clip(body, max_chars)
