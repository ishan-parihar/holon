"""Compact budgeted objective compass for cold-start agent injection.

Layer: L1 (`holon.graph.context_inject`, stdlib-only).
Ready for Phase 6 `holon brief` injection.
"""

from __future__ import annotations

from holon.graph.models import GapReport


def render_objective_compass(
    report: GapReport,
    altitude: str = "emp",
    scope: str | None = None,
    max_chars: int = 2400,
) -> str:
    """Render a compact, budgeted objective alignment compass for `altitude`/`scope`."""
    alt = str(altitude or "emp").lower()
    score = report.scores.get(scope) if scope and scope in report.scores else report.overall_score
    relevant = [
        f for f in report.findings
        if (scope is None or f.repo == scope)
        and (alt in ("ceo", "board") or f.owner_altitude == alt or f.severity == "error")
    ]
    sev_order = {"error": 0, "warning": 1, "info": 2}
    relevant.sort(key=lambda f: (sev_order.get(f.severity, 9), f.code, f.entity_id))

    align_label = (
        score.display()
        if hasattr(score, "display")
        else (f"{score.total:.1f}/100" if isinstance(score.total, (int, float)) else "N/A (0 OB-*)")
    )
    lines = [
        f"## Objective Compass ({score.scope}, altitude={alt})",
        (
            f"Alignment: {align_label} "
            f"[cov={score.coverage:.0f} smart={score.smart_clarity:.0f} "
            f"guard={score.guard_coverage:.0f} orphan={score.zero_orphan:.0f} fresh={score.freshness:.0f}]"
        ),
        f"Open gaps in view: {len(relevant)} (total errors={report.error_count}, warnings={report.warning_count})",
    ]
    if relevant:
        lines.append("Top priorities:")
        for f in relevant:
            entry = f"- [{f.severity.upper()} {f.code}] {f.entity_id}: {f.message}"
            cand = "\n".join(lines + [entry])
            if len(cand) > max_chars:
                if len("\n".join(lines + ["... (truncated)"])) <= max_chars:
                    lines.append("... (truncated)")
                break
            lines.append(entry)
    out = "\n".join(lines)
    return out[:max_chars]
