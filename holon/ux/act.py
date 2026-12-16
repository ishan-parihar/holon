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
NEEDS_CONFIRM = {"plan-reject", "task-cancel", "triage"}

VERBS = (
    "plan-approve", "plan-reject",
    "task-answer", "task-cancel", "task-retry", "task-replan",
    "msg-reply", "msg-ack",
    "schedule-enable", "schedule-disable",
    "breaker-release", "triage",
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
    verb = str(verb or "").strip()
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
