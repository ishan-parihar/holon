"""`holon ux act`: the audited command router every operator surface shares.

One place a surface resolves "the Chair tapped X on item Y" into the kernel verb
that does it — `plan approve`, `task answer`, `msg reply`, `schedule disable`,
`breaker release`, batch `triage`. Every verb lands on the same audited
`Work`/`Org`/`Schedules`/`Breaker` methods the CLI commands call, with the
principal's actor patched on by dispatch, so the hash-chained event log cannot
tell which surface pulled the trigger — and cannot be told a different story.

Destructive and batch verbs require `confirm=True`: the surface's two-tap gate
(the kernel decides WHO may act, the surface decides whether the person MEANT
it — the same division `tools/web_console.py` documents).
"""

from __future__ import annotations

from holon.core import vocab
from holon.core.db import now

# Verbs that wipe, close or bulk-act need the caller's explicit confirm. The
# set is deliberately short and named: an approval or an answer is a decision,
# a cancel/reject/triage is a destruction.
NEEDS_CONFIRM = {"plan-reject", "task-cancel", "triage", "permit-revoke"}

VERBS = (
    "plan-approve", "plan-reject",
    "task-answer", "task-cancel", "task-retry", "task-replan",
    "msg-reply", "msg-ack",
    "schedule-enable", "schedule-disable",
    "breaker-release", "triage",
    "board-decide", "permit-revoke", "board-pack-generate", "janitor-scan",
)


class ActRefused(ValueError):
    """The verb ran its checks and refused: unknown verb, missing confirm, bad args."""


def _audit(k, verb: str, target: str, detail: str = "") -> None:
    """One `ux.act` event row per routed command, beside the domain events the
    verb itself writes — the router's own record that a surface asked, separate
    from what the kernel did about it."""
    try:
        k.work._event("ux", "act", None, verb,
                      f"{target} {detail}".strip()[:400], actor=k.actor or vocab.CHAIR)
    except Exception:
        pass


def _require_confirm(verb: str, confirm: bool, apply: bool = True) -> None:
    # `triage` is destructive only when it writes: the dry run is a read and must
    # not demand the confirm its own `--apply` exists to gate.
    if verb in NEEDS_CONFIRM and not (verb == "triage" and not apply) and not confirm:
        raise ActRefused(
            f"`ux act {verb}` is destructive/batch: re-run with --confirm once the "
            "surface's own confirm step has been shown")


def run(k, verb: str, target: str = "", text: str = "", *,
        note: str = "", confirm: bool = False, apply: bool = False,
        force: bool = False, stage: str = "execute",
        older_than_hours: float | None = None, failure_class: str | None = None) -> dict:
    """Route one audited action. Returns the kernel's own result plus the verb
    that produced it; raises `ActRefused` (a ValueError) on a bad call."""
    verb = str(verb or "").strip().replace("_", "-")
    target = str(target or "").strip()
    if verb not in VERBS:
        raise ActRefused(
            f"unknown ux act verb {verb!r}; one of: {', '.join(VERBS)}")
    _require_confirm(verb, confirm, apply=apply)

    if verb == "plan-approve":
        out = k.approve(target, note or None)
    elif verb == "plan-reject":
        if not note:
            raise ActRefused("plan-reject needs --note: a rejection without a reason "
                             "teaches the planner nothing")
        out = k.reject(target, note)
    elif verb == "task-answer":
        if not text:
            raise ActRefused("task-answer needs the answer text")
        out = k.answer(target, text)
    elif verb == "task-cancel":
        out = k.work.cancel(target, note or "cancelled from the ux surface")
    elif verb == "task-retry":
        out = k.work.retry(target)
    elif verb == "task-replan":
        out = k.work.replan(target, note or "replan from the ux surface")
    elif verb == "msg-reply":
        if not text:
            raise ActRefused("msg-reply needs the reply text")
        out = {"id": k.work.reply(target, vocab.CHAIR, text)}
    elif verb == "msg-ack":
        k.work.ack([target])
        out = {"id": target, "acked": True}
    elif verb == "schedule-enable":
        out = k.schedules.set_enabled(target, True, force=force, _cap_only=True)
    elif verb == "schedule-disable":
        out = k.schedules.set_enabled(target, False, reason=note or None)
    elif verb == "breaker-release":
        from holon.execution.breaker import Breaker
        b = getattr(k.work, "breaker", None) or Breaker(k.wconn)
        ok = b.release(target, stage, by=vocab.CHAIR)
        if not ok:
            raise ActRefused(f"{target} is not gated at {stage}; nothing to release")
        out = {"ref": target, "stage": stage, "state": "probing"}
    elif verb == "triage":
        out = _triage(k, target, older_than_hours=older_than_hours,
                      failure_class=failure_class, apply=apply, note=note)
    elif verb == "board-decide":
        out = _board_decide(k, target, text, note=note)
    elif verb == "permit-revoke":
        out = _permit_revoke(k, target, text, note=note)
    elif verb == "board-pack-generate":
        from holon.planes.governance.board import generate_board_pack
        home_root = _home_root(k)
        out = generate_board_pack(home_root)
    elif verb == "janitor-scan":
        from holon.planes.platform.janitor import scan_workspace
        home_root = _home_root(k)
        plan = scan_workspace(home_root)
        out = {
            "repos_scanned": list(plan.repos_scanned),
            "findings_count": len(plan.findings),
            "findings": [
                {"category": f.category, "repo": f.repo, "rel_path": f.rel_path, "reason": f.reason}
                for f in plan.findings[:100]
            ],
        }
    else:  # pragma: no cover - guarded by VERBS above
        raise ActRefused(f"unrouted verb {verb!r}")

    _audit(k, verb, target, note or text or "")
    return {"verb": verb, "target": target, "applied": True,
            "at": now(), "result": out}


def _incident_class(title: str) -> str:
    """`digest.incident_cause` — the one cause-family derivation every surface shares."""
    from holon.execution import digest
    return digest.incident_cause(title)


def _triage(k, target: str, *, older_than_hours, failure_class, apply, note) -> dict:
    """Batch-triage aged/duplicate incident causes.

    `target` names the cause class (`_incident_class` of the group, e.g. the
    inbox's `incidents[].cause`); `--older-than-hours` bounds the age. Without
    `--apply` this is a dry run that lists exactly what would be cancelled —
    the same contract `approval expire-stale` keeps.
    """
    hours = float(older_than_hours if older_than_hours is not None else 24)
    if hours <= 0:
        raise ActRefused("triage needs a positive --older-than-hours")
    from datetime import datetime, timedelta, timezone
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ")
    rows = [dict(r) for r in k.wconn.execute(
        "SELECT id, title FROM tasks WHERE stage IS NULL AND status='open' "
        "AND task_class='incident' AND created_at < ?", (cutoff,))]
    if target:
        rows = [r for r in rows if _incident_class(r["title"]) == target]
    if failure_class:
        rows = [r for r in rows if _incident_class(r["title"]) == failure_class]
    plan = [{"id": r["id"], "title": r["title"]} for r in rows]
    out = {"older_than_hours": hours, "cause": target or failure_class or "*",
           "dry_run": not apply, "candidates": plan, "cancelled": []}
    if not apply:
        return out
    reason = note or (f"batch triage: incident cause open >{hours:g}h; "
                      "cancelled by the Chair from the ux surface")
    for r in plan:
        k.work.cancel(r["id"], reason)
        out["cancelled"].append(r["id"])
    return out


def _home_root(k):
    from pathlib import Path
    if isinstance(k, (str, Path)):
        return Path(k).expanduser()
    h = getattr(k, "home", None)
    if h is not None:
        return Path(getattr(h, "root", h)).expanduser()
    return Path(getattr(k, "root", ".")).expanduser()


def _board_decide(k, target: str, decision: str, *, note: str = "") -> dict:
    """Chair-gated board decision (`target` = `<pack_id>:<item_id>`)."""
    if ":" not in target:
        raise ActRefused("board-decide target must be '<pack_id>:<item_id>'")
    pack_id, item_id = target.split(":", 1)
    dec = str(decision or "").strip().lower()
    if dec not in ("approve", "defer", "reject", "amend"):
        raise ActRefused("board-decide decision must be approve, defer, reject, or amend")
    from holon.planes.governance.board import record_board_decision
    return record_board_decision(
        _home_root(k),
        pack_id.strip(),
        item_id.strip(),
        dec,
        note or f"{dec} via executive surface",
        actor_altitude=vocab.CHAIR,
    )


def _permit_revoke(k, target: str, clause_id: str, *, note: str = "") -> dict:
    """Emergency kill-switch (`target` = `<repo_slug>`, `text` = `<clause_id>` or `<slug>:<EA-xxx>`).

    Never signs or grants permits — removal of authority only.
    """
    from holon.core.topology import TopologyPaths
    from holon.planes.governance.contracts import revoke_clause
    if ":" in target and not clause_id:
        repo_slug, clause_id = target.split(":", 1)
    else:
        repo_slug = target
    repo_slug = repo_slug.strip()
    cid = str(clause_id or "").strip()
    if not repo_slug or not cid:
        raise ActRefused("permit-revoke needs repo slug and clause id")
    tp = TopologyPaths(_home_root(k))
    repo_dir = tp.ventures / repo_slug
    if not repo_dir.is_dir():
        repo_dir = tp.services / repo_slug
    if not repo_dir.is_dir():
        raise ActRefused(f"no venture or service repo {repo_slug!r}")
    return revoke_clause(
        repo_dir,
        cid,
        note or "emergency revoke via executive surface",
        actor_altitude=vocab.CHAIR,
    )


def board_decide(home, pack_id: str, item_id: str, decision: str, note: str = "") -> dict:
    """Direct helper for web/channel surfaces calling `record_board_decision` as Chair."""
    from holon.planes.governance.board import record_board_decision
    return record_board_decision(
        _home_root(home), pack_id, item_id, decision,
        note or f"{decision} via executive surface",
        actor_altitude=vocab.CHAIR,
    )


def permit_revoke(home, venture: str, clause_id: str, reason: str = "") -> dict:
    """Direct emergency kill-switch helper for web/channel surfaces (never grants)."""
    return _permit_revoke(home, venture, clause_id, note=reason)


def board_pack_generate(home) -> dict:
    """Direct `$0` deterministic board pack builder."""
    from holon.planes.governance.board import generate_board_pack
    return generate_board_pack(_home_root(home))


def janitor_scan(home) -> dict:
    """Strictly read-only janitor scan refresh."""
    from holon.planes.platform.janitor import scan_workspace
    plan = scan_workspace(_home_root(home))
    return {
        "repos_scanned": list(plan.repos_scanned),
        "findings_count": len(plan.findings),
        "findings": [
            {"category": f.category, "repo": f.repo, "rel_path": f.rel_path, "reason": f.reason}
            for f in plan.findings[:100]
        ],
    }
