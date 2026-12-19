"""`holon ux`: the shared operator surface — one projection set and one audited
command router for the Web Command Center, registered channel surfaces and the push
briefing (`holon/ux/`).

Reads are `any`/`readonly`: a surface asking "what needs me" can never be the
thing that mutates what it reports. `ux act` is `chair` and routes through the
same audited kernel methods the domain verbs call; destructive and batch verbs
need `--confirm` (the surface's two-tap gate).
"""

from __future__ import annotations

from holon.cli._core import arg, command, _out
from holon.execution.work import NotFound
from holon.ux import act as ux_act
from holon.ux import views

_TRACE_ARGS = (
    arg("--since", help="ISO timestamp: only events/runtime records at or after it"),
    arg("--until", help="ISO timestamp: only events/runtime records at or before it"),
    arg("--db", action="store_true", help="include the SQLite/WAL snapshot for the window"),
    arg("--limit", type=int, default=1000, metavar="N",
        help="cap on audit events included (default 1000)"),
)


@command("ux pulse", "any", "the reconciled operator pulse: the needs-you breakdown "
         "(approvals, questions, unacked chair messages, criticals), daemon/tick/notify "
         "health, and a TTL-cached doctor summary ([ux] doctor_cache_ttl_s)",
         arg("--fresh-doctor", action="store_true",
             help="run the full doctor pass now instead of serving the cached "
                  "summary (default; a read never pays the ~30s pass)"),
         mutates=False, readonly=True)
def cmd_ux_pulse(args, k):
    data = views.pulse(k, fresh_doctor=bool(getattr(args, "fresh_doctor", False)))
    _out(args, data, views.pulse_text(data))


@command("ux inbox", "any", "the unified decision & attention queue: pending approvals, "
         "needs_input questions, unacked chair messages (dm/proposal/question/request), "
         "cause-grouped open incidents, stagnation findings and merge audits — every item "
         "carries its resolve_verb and id", mutates=False, readonly=True)
def cmd_ux_inbox(args, k):
    data = views.inbox(k)
    _out(args, data, views.inbox_text(data))


@command("ux dept-scorecard", "any", "per-department outcomes over a window: works by "
         "status, failure rate, run token/cost summary (unpriced runs named, never read as "
         "free), routine/schedule health, objectives and pooled genome units",
         arg("--dept", help="one department slug or id (default: all)"),
         arg("--days", type=int, default=7, metavar="N", help="window in days (default 7)"),
         mutates=False, readonly=True)
def cmd_ux_dept_scorecard(args, k):
    try:
        data = views.dept_scorecard(k, days=args.days, dept=args.dept)
    except NotFound as e:
        raise NotFound(str(e)) from e
    _out(args, data, views.dept_scorecard_text(data))


@command("ux evolution", "any", "autonomous ROI over a window: auto-heals by class, "
         "policy-decided approvals, efficiency upgrades/verdicts/rollbacks, schedule "
         "backoffs, stagnation findings and graduations",
         arg("--days", type=int, default=7, metavar="N", help="window in days (default 7)"),
         mutates=False, readonly=True)
def cmd_ux_evolution(args, k):
    from holon.execution import diagnostics
    data = views.evolution(k, days=args.days)
    _out(args, data, diagnostics.observe_evolution_text(data))


@command("ux trace", "any", "the causal story of one unit of work — a thin delegate over "
         "`holon trace` so every surface resolves ids identically",
         arg("id", help="work/task/run/dispatch/schedule id, or an events.seq number"),
         *_TRACE_ARGS, mutates=False, readonly=True)
def cmd_ux_trace(args, k):
    from holon.execution import diagnostics
    try:
        data = views.trace(k, args.id, since=args.since, until=args.until,
                           include_db=args.db, event_limit=args.limit)
    except diagnostics.TraceNotFound as e:
        raise NotFound(str(e)) from e
    _out(args, data, diagnostics.trace_text(data))


@command("ux act", "chair", "the audited command router: one verb per canonical action, "
         "resolved by the surface and executed through the kernel's own methods. "
         "Verbs: plan-approve, plan-reject (--note), task-answer <text>, task-cancel, "
         "task-retry, task-replan, msg-reply <text>, msg-ack, schedule-enable, "
         "schedule-disable, breaker-release [--stage], triage (batch incident causes; "
         "dry-run unless --apply). Destructive/batch verbs need --confirm.",
         arg("verb", help="one of: " + ", ".join(ux_act.VERBS)),
         arg("target", nargs="?", default="", help="the ref the verb acts on (plan/work/message/schedule id, or a triage cause class)"),
         arg("text", nargs="?", default="", help="the answer/reply text for task-answer and msg-reply"),
         arg("--note", default="", help="the reason recorded on the audit trail"),
         arg("--confirm", action="store_true",
             help="the surface's confirm step was shown (required by destructive/batch verbs)"),
         arg("--apply", action="store_true",
             help="triage: actually cancel the candidates (default is a dry run)"),
         arg("--force", action="store_true",
             help="schedule-enable: override the unstaffed-lane refusal"),
         arg("--stage", default="execute", help="breaker-release: the gated stage (default execute)"),
         arg("--older-than-hours", type=float, default=None, metavar="H",
             help="triage: only incidents open longer than H hours (default 24)"),
         arg("--class", dest="failure_class", default=None, metavar="CLS",
             help="triage: restrict to one incident cause class"))
def cmd_ux_act(args, k):
    try:
        out = ux_act.run(k, args.verb, args.target, args.text, note=args.note,
                         confirm=args.confirm, apply=args.apply, force=args.force,
                         stage=args.stage, older_than_hours=args.older_than_hours,
                         failure_class=args.failure_class)
    except ux_act.ActRefused as e:
        from holon.cli._core import UsageError
        raise UsageError(str(e)) from e
    applied = bool((out.get("result") or {}).get("cancelled") or out.get("applied"))
    _out(args, out, f"{args.verb} {args.target or ''}: "
                    + (f"cancelled {len(out['result']['cancelled'])} incident(s)"
                       if args.verb == "triage" and args.apply
                       else "applied" if out.get("applied") else "refused"))
    return 0 if out.get("applied") or (args.verb == "triage" and not args.apply) else 1
