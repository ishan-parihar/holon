"""Decoupled Telegram Governance Alerts, Screens & Callback Router (Phase 7).

Stays strictly inside `adapters/telegram/` (Law 2: zero Telegram logic in core
`holon/`). Reads executive projections from `holon.ux.views` and executes only
Chair-gated actions via `holon.ux.act`.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path
from typing import Any

try:
    from holon.ux import act as _ux_act
    from holon.ux import views as _views
except ModuleNotFoundError:  # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from holon.ux import act as _ux_act
    from holon.ux import views as _views

_MD2_SPECIAL = re.compile(r"([_*\[\]()~`>#+\-=|{}.!\\])")

# Critical alert event kinds that PUSH immediately to Telegram.
PUSH_EVENT_KINDS = frozenset({
    "unsigned_external_action",
    "PIPELINE_HASH_DRIFT",
    "FINANCIAL_SPEND_BLOCKED",
    "kernel_rollback",
    "disk_low_alarm",
    "db_corrupt_alarm",
    "board_pack_ready",
})

# Routine / noisy event kinds that stay SILENT (digest/web only).
SUPPRESS_EVENT_KINDS = frozenset({
    "evolution_completed",
    "emp_evolution_completed",
    "hod_evolution_completed",
    "ceo_evolution_completed",
    "immune_deduplicated",
    "immune_suppressed",
    "healed",
    "gap_info",
    "crystallize_candidate",
    "janitor_drift",
})


def md2_escape(text: Any) -> str:
    """Escape plain text safely for Telegram MarkdownV2."""
    return _MD2_SPECIAL.sub(r"\\\1", str(text if text is not None else ""))


def cb_hash(value: str) -> str:
    """Stable 10-hex callback token matching Telegram's 64-byte callback_data limit."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:10]


def classify_alert(event: dict[str, Any]) -> dict[str, Any]:
    """Anti-noise filter deciding whether a neutral `chair_notify` payload pushes immediately."""
    kind = str(event.get("kind") or event.get("reason_code") or event.get("event") or "").strip()
    if kind in PUSH_EVENT_KINDS:
        return {"push": True, "priority": "critical" if kind != "board_pack_ready" else "high", "reason": kind}
    if kind == "slo_fail_streak" or "slo_fail_streak" in event:
        try:
            streak = int(event.get("slo_fail_streak") or event.get("streak") or event.get("value") or 0)
        except (TypeError, ValueError):
            streak = 0
        if streak >= 2:
            return {"push": True, "priority": "critical", "reason": f"slo_fail_streak>={streak}"}
        return {"push": False, "priority": "low", "reason": "slo_fail_streak_below_threshold"}
    if kind == "disk_low" and event.get("free_pct") is not None:
        try:
            if float(event["free_pct"]) < 10.0:
                return {"push": True, "priority": "critical", "reason": "disk_low_alarm"}
        except (TypeError, ValueError):
            pass
    if event.get("deduplicated") or event.get("action") in ("deduplicated", "suppressed"):
        return {"push": False, "priority": "low", "reason": "deduplicated_repeat"}
    if kind in SUPPRESS_EVENT_KINDS:
        return {"push": False, "priority": "low", "reason": kind}
    # Default: silent digest/web only unless explicitly marked critical
    return {"push": False, "priority": "low", "reason": kind or "unclassified_routine"}


def should_push_alert(event: dict[str, Any]) -> bool:
    """Boolean convenience wrapper around `classify_alert`."""
    return bool(classify_alert(event)["push"])


def filter_alerts(events: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split incoming neutral events into `(push_now, suppressed)`."""
    push_now: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []
    for ev in events:
        if should_push_alert(ev):
            push_now.append(ev)
        else:
            suppressed.append(ev)
    return push_now, suppressed


def render_alert_md2(event: dict[str, Any]) -> str:
    """Render one pushable governance alert in MarkdownV2."""
    verdict = classify_alert(event)
    kind = verdict["reason"]
    repo = str(event.get("repo") or "holding")
    summary = str(event.get("summary") or event.get("message") or kind)
    icon = "🚨" if verdict["priority"] == "critical" else "📋"
    lines = [
        f"{icon} *{md2_escape(kind)}*",
        f"Scope: {md2_escape(repo)}",
        md2_escape(summary[:500]),
    ]
    cmd = str(event.get("command") or "")
    if cmd:
        lines.append(f"Action: `{cmd}`")
    return "\n".join(lines)


def render_alert_item_md2(item: Any) -> str:
    """Render a `holon.ux.alerts.AlertItem` in MarkdownV2 — the SAME wording the
    web SSE rail shows (`title`/`detail`/`scope`), so Telegram pushes and the
    dashboard can never diverge into two alert projections (Sprint 7 §7.1).

    Accepts the dataclass or its `as_dict()`/`as_event()` shape; fields fall
    back to the neutral event dict `as_event()` produces."""
    if hasattr(item, "as_dict"):
        d = item.as_dict()
    elif hasattr(item, "as_event"):
        d = item.as_event()
    else:
        d = dict(item or {})
    sev = str(d.get("severity") or "medium")
    icon = "🚨" if sev in ("critical", "high") else "📋"
    scope = str(d.get("scope") or "holding")
    title = str(d.get("title") or d.get("summary") or d.get("kind") or "alert")
    detail = str(d.get("detail") or d.get("summary") or "")
    lines = [
        f"{icon} *{md2_escape(title[:120])}*",
        f"Scope: {md2_escape(scope)}",
    ]
    if detail and detail != title:
        lines.append(md2_escape(detail[:500]))
    verb = str(d.get("action_verb") or "")
    target = str(d.get("action_target") or "")
    if verb or target:
        lines.append(f"Action: `{md2_escape((verb + ' ' + target).strip())}`")
    return "\n".join(lines)


def alert_item_to_event(item: Any) -> dict[str, Any]:
    """Normalize an `AlertItem` (or dict) into the neutral event shape
    `classify_alert`/`render_alert_md2` already understand — the shared payload
    contract between the web alert bus and this adapter."""
    if hasattr(item, "as_event"):
        return item.as_event()
    if hasattr(item, "as_dict"):
        return item.as_dict()
    return dict(item or {})


def render_board_screen(home: Path | str, *, hash_map: dict[str, dict[str, str]] | None = None) -> tuple[str, list[list[dict[str, str]]]]:
    """Compact `/board` MarkdownV2 screen with inline Approve/Defer buttons."""
    b = _views.board_overview(home)
    evo = _views.evolution_and_leverage(home)
    lev = evo.get("leverage") or {}
    lp = b.get("latest_pack") or {}
    pack_id = str(lp.get("pack_id") or "")
    scores = lp.get("alignment_scores") or {}

    lines = [f"*Boardroom Pack* — {md2_escape(pack_id or 'none')}"]
    if b.get("layout_mode") != "multi_repo":
        lines.append(md2_escape(b.get("legacy_hint") or "Multi-repo mode not enabled yet."))
        return "\n".join(lines), []

    if scores:
        score_bits = []
        for k, v in sorted(scores.items())[:6]:
            ov = v.get("overall", v) if isinstance(v, dict) else v
            score_bits.append(f"{k}={ov}")
        lines.append("Alignment: " + md2_escape(", ".join(score_bits)))
    lines.append(
        f"Autonomy Leverage: {md2_escape(lev.get('leverage_pct', 0))}% · "
        f"Pending D\\-items: {md2_escape(b.get('pending_decisions', 0))}"
    )

    buttons: list[list[dict[str, str]]] = []
    dq = [d for d in (b.get("decision_queue") or []) if d.get("status") == "pending"]
    if dq:
        lines.append("")
        lines.append("*Pending Decisions:*")
        for item in dq[:6]:
            did = str(item.get("id") or "")
            summary = str(item.get("summary") or "")[:90]
            blast = str(item.get("blast_radius") or "medium")
            lines.append(f"• *{md2_escape(did)}* \\({md2_escape(blast)}\\): {md2_escape(summary)}")
            if pack_id and did:
                tok = cb_hash(f"dec:{pack_id}:{did}")
                if hash_map is not None:
                    hash_map[tok] = {"pack_id": pack_id, "item_id": did}
                buttons.append([
                    {"text": f"✅ Approve {did}", "callback_data": f"gov:approve:{tok}"},
                    {"text": f"⏸ Defer {did}", "callback_data": f"gov:defer:{tok}"},
                ])
    else:
        lines.append("\nNo pending human\\-gated decisions\\.")

    lines.append(f"\nFull boardroom: `{md2_escape(b.get('prompt_cmd') or 'holon board prompt latest')}`")
    return "\n".join(lines), buttons


def render_leverage_screen(home: Path | str) -> tuple[str, list[list[dict[str, str]]]]:
    """Compact `/leverage` MarkdownV2 screen."""
    data = _views.evolution_and_leverage(home)
    lev = data.get("leverage") or {}
    imm = data.get("immune") or {}
    evo = data.get("evolution") or {}
    lq = data.get("lane_quota") or {}

    cost_saved = f"{float(lev.get('est_cost_saved_usd', 0.0) or 0.0):.2f}"
    lines = [
        "*Autonomy Leverage & Evolution*",
        f"Deterministic: {md2_escape(lev.get('leverage_pct', 0))}% "
        f"\\({md2_escape(lev.get('deterministic_runs', 0))}/{md2_escape(lev.get('total_runs', 0))} runs\\)",
        f"Saved: {md2_escape(lev.get('est_tokens_saved', 0))} tok · "
        f"${md2_escape(cost_saved)}",
        f"Quota \\(Op/Imm/Evo\\): "
        f"{md2_escape(lq.get('operational_min_pct', 60))}/"
        f"{md2_escape(lq.get('immune_max_pct', 25))}/"
        f"{md2_escape(lq.get('evolution_min_pct', 15))}",
        f"Immune: {md2_escape(imm.get('open_count', 0))} open · "
        f"{md2_escape(imm.get('suppressed_count', 0))} suppressed · "
        f"{md2_escape(len(imm.get('cross_venture_clusters') or []))} cross\\-venture",
        f"Due N\\-ops reviews: {md2_escape(evo.get('due_count', 0))}",
    ]
    for d in (evo.get("due") or [])[:5]:
        lines.append(
            f"• {md2_escape(d.get('altitude'))}:{md2_escape(d.get('scope_id'))} "
            f"\\({md2_escape(d.get('reason'))}\\)"
        )
    return "\n".join(lines), []


def render_permits_screen(home: Path | str, *, hash_map: dict[str, dict[str, str]] | None = None) -> tuple[str, list[list[dict[str, str]]]]:
    """Compact `/permits` MarkdownV2 screen with two-step Revoke kill-switch buttons."""
    data = _views.permits_overview(home)
    sm = data.get("summary") or {}
    lines = [
        "*External\\-Action Permits*",
        f"Active: {md2_escape(sm.get('active_clauses', 0))} · "
        f"Draft: {md2_escape(sm.get('draft_clauses', 0))} · "
        f"Revoked: {md2_escape(sm.get('revoked_clauses', 0))} · "
        f"Pending gates: {md2_escape(sm.get('pending_gates', 0))}",
    ]
    if data.get("layout_mode") != "multi_repo":
        lines.append(md2_escape(data.get("legacy_hint") or "Multi-repo mode not enabled yet."))
        return "\n".join(lines), []

    buttons: list[list[dict[str, str]]] = []
    for repo in (data.get("repos") or []):
        rname = str(repo.get("repo") or "")
        for cl in (repo.get("clauses") or []):
            cid = str(cl.get("id") or "")
            st = str(cl.get("status") or "draft")
            if st == "active":
                meter = f"{cl.get('used_today', 0)}/{cl.get('max_per_day', 0)}"
                lines.append(
                    f"• *{md2_escape(rname)}:{md2_escape(cid)}* "
                    f"\\({md2_escape(cl.get('channel'))}, {md2_escape(meter)}\\)"
                )
                tok = cb_hash(f"rev:{rname}:{cid}")
                if hash_map is not None:
                    hash_map[tok] = {"repo": rname, "clause_id": cid}
                buttons.append([
                    {"text": f"🛑 Revoke {rname}:{cid}", "callback_data": f"gov:revoke:{tok}"},
                ])
    if not buttons:
        lines.append("No active EA clauses to revoke\\.")
    return "\n".join(lines), buttons


def handle_governance_callback(
    home: Path | str,
    data: str,
    *,
    actor_is_chair: bool,
    confirmed: bool = False,
    hash_map: dict[str, dict[str, str]] | None = None,
) -> tuple[str, list[list[dict[str, str]]], bool]:
    """Handle `gov:<action>:<token>` callbacks with strict Chair-only & confirm gates.

    Returns `(md2_text, buttons, ok)`.
    """
    if not actor_is_chair:
        return md2_escape("Denied: governance actions require the Chair allowlist."), [], False

    parts = str(data or "").split(":", 2)
    if len(parts) != 3 or parts[0] != "gov":
        return md2_escape("Invalid governance callback."), [], False

    action, tok = parts[1], parts[2]
    meta = (hash_map or {}).get(tok)
    if meta is None:
        return md2_escape("Button expired; re-run /board or /permits to refresh."), [], False

    if action in ("approve", "defer"):
        pack_id = meta.get("pack_id", "")
        item_id = meta.get("item_id", "")
        try:
            _ux_act.board_decide(home, pack_id, item_id, action, note=f"{action} via telegram")
        except Exception as exc:
            return md2_escape(f"Decision failed: {exc}"), [], False
        return md2_escape(f"Recorded {action} for {pack_id}:{item_id}."), [], True

    if action == "revoke":
        repo = meta.get("repo", "")
        cid = meta.get("clause_id", "")
        if not confirmed:
            return (
                md2_escape(f"Confirm emergency revoke of {repo}:{cid}? Tap again to execute."),
                [[{"text": f"⚠️ Confirm Revoke {repo}:{cid}", "callback_data": f"gov:revoke_confirm:{tok}"}]],
                True,
            )
        try:
            _ux_act.permit_revoke(home, repo, cid, reason="emergency revoke via telegram")
        except Exception as exc:
            return md2_escape(f"Revoke failed: {exc}"), [], False
        return md2_escape(f"Revoked {repo}:{cid}."), [], True

    if action == "revoke_confirm":
        if not confirmed:
            return handle_governance_callback(
                home, f"gov:revoke:{tok}", actor_is_chair=True, confirmed=True, hash_map=hash_map
            )
        repo = meta.get("repo", "")
        cid = meta.get("clause_id", "")
        try:
            _ux_act.permit_revoke(home, repo, cid, reason="emergency revoke via telegram")
        except Exception as exc:
            return md2_escape(f"Revoke failed: {exc}"), [], False
        return md2_escape(f"Revoked {repo}:{cid}."), [], True

    return md2_escape(f"Unknown governance action: {action}"), [], False


def help_addendum() -> str:
    """Short `/help` section for Phase 7 governance commands."""
    return (
        "\n\nGovernance:\n"
        "- `/board` — latest BP-YYYY-WNN pack, alignment scores, inline Approve/Defer\n"
        "- `/leverage` — Autonomy Leverage %, tokens/$ saved, immune clusters, due N-ops\n"
        "- `/permits` — active EA-* clauses + two-step confirmed Revoke kill-switch\n"
        "- Boardroom session (hermes-agent): `holon board prompt latest`"
    )


__all__ = [
    "PUSH_EVENT_KINDS",
    "SUPPRESS_EVENT_KINDS",
    "alert_item_to_event",
    "cb_hash",
    "classify_alert",
    "filter_alerts",
    "handle_governance_callback",
    "help_addendum",
    "md2_escape",
    "render_alert_item_md2",
    "render_alert_md2",
    "render_board_screen",
    "render_leverage_screen",
    "render_permits_screen",
    "should_push_alert",
]
