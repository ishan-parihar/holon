"""`holon trace` and `holon observe`: the phase-2 debugging and live-monitoring surface.

`trace` resolves any id an operator might be holding — a work, a stage task, a run,
a dispatch, an event seq — to the work's `trace_id` and prints the whole causal
story: the task graph, every run with its telemetry and failure digest, the
dispatch attempts and refusals, the audit events (with hash-chain verification on
the traced window), and the matching `runtime.jsonl` records. `--db` adds the
SQLite/WAL snapshot for the window.

`observe` is the live dashboard in six views — summary, tick, runs, notify, pool,
evolution — all reads over the phase-1 artifacts (`tick_state.json`,
`runtime/state.json`, `logs/runtime.jsonl`, `runs.telemetry`,
`runs.failure_digest`, the notify cursor and the efficiency ledger). Every command
is `any`/read-only: a diagnostic must never be the thing that mutates what it
diagnoses.
"""

from __future__ import annotations

from holon.cli._core import arg, command, _out
from holon.execution import diagnostics


@command("trace", "any", "the causal story of one unit of work, resolved from any id: a work/task "
         "(tsk_…), run (run_…), dispatch (dsp_…), schedule (sch_…) or event seq — stages, runs with "
         "telemetry + failure digests, dispatches, audit events with hash-chain verification, and "
         "matching runtime.jsonl records",
         arg("id", help="work/task/run/dispatch/schedule id, or an events.seq number"),
         arg("--since", help="ISO timestamp: only events/runtime records at or after it"),
         arg("--until", help="ISO timestamp: only events/runtime records at or before it"),
         arg("--db", action="store_true",
             help="include the SQLite/WAL snapshot (sizes + write contention) for the window"),
         arg("--limit", type=int, default=1000, metavar="N",
             help="cap on audit events included (default 1000; middle-trimmed when exceeded)"),
         mutates=False, readonly=True)
def cmd_trace(args, k):
    try:
        data = diagnostics.trace(k, args.id, since=args.since, until=args.until,
                                 include_db=args.db, event_limit=args.limit)
    except diagnostics.TraceNotFound as e:
        # NotFound (a LookupError) -> exit 1 with the message; the JSON envelope names the kind.
        from holon.execution.work import NotFound
        raise NotFound(str(e)) from e
    _out(args, data, diagnostics.trace_text(data))


@command("observe summary", "any", "live observability dashboard: two-plane health, tick liveness, "
         "pool/DB saturation, notify health, top refusal causes and the evolution ROI summary — one "
         "call, every dimension", arg("--days", type=int, default=7, metavar="N",
         help="evolution window in days (default 7)"), mutates=False, readonly=True)
def cmd_observe(args, k):
    data = diagnostics.observe_summary(k)
    data["evolution_7d"] = diagnostics._evolution_view(k, days=args.days)
    _out(args, data, diagnostics.observe_summary_text(data))


@command("observe tick", "any", "tick liveness in detail: tick_state.json (started vs completed_ok, "
         "per-phase ms, last error), the .clock stamp, and recent runtime.jsonl tick records",
         mutates=False, readonly=True)
def cmd_observe_tick(args, k):
    data = diagnostics._tick_view(k)
    _out(args, data, diagnostics.observe_tick_text(data))


@command("observe runs", "any", "recent runs joined with runs.telemetry (context budget/truncation, "
         "KB + memory hits, guard blocks, policy refusals) and runs.failure_digest",
         arg("--dept", help="only this department's runs (slug or dept id)"),
         arg("--driver", help="only this driver's runs"),
         arg("--failed-only", action="store_true", help="only failed/timeout/crashed/abandoned"),
         arg("--hours", type=float, default=None, metavar="H",
             help="only runs started within the last H hours"),
         arg("--limit", type=int, default=20, metavar="N", help="row cap (default 20)"),
         mutates=False, readonly=True)
def cmd_observe_runs(args, k):
    rows = diagnostics.observe_runs(k, dept=args.dept, driver=args.driver,
                                    failed_only=args.failed_only, limit=args.limit,
                                    hours=args.hours)
    _out(args, {"count": len(rows), "runs": rows}, diagnostics.observe_runs_text(rows))


@command("observe notify", "any", "notification health: notify_seq vs max(events.seq), lag, last-send "
         "age, consecutive-failure streak, pending-for-Chair count and briefing timestamps",
         mutates=False, readonly=True)
def cmd_observe_notify(args, k):
    data = diagnostics._notify_view(k)
    _out(args, data, diagnostics.observe_notify_text(data))


@command("observe pool", "any", "runtime saturation: WorkerPool occupancy, KernelWriter queue + flush "
         "latency, SQLITE_BUSY contention, work.db/WAL sizes, and runtime.jsonl event counts",
         mutates=False, readonly=True)
def cmd_observe_pool(args, k):
    data = diagnostics._pool_view(k)
    _out(args, data, diagnostics.observe_pool_text(data))


@command("observe evolution", "any", "self-healing & self-evolution ROI: auto-heals, breaker probe "
         "recoveries, efficiency backoffs + optimize tasks, skill/playbook upgrades "
         "(measured/reverted/quarantined), merge-audit graduations and stagnation findings",
         arg("--days", type=int, default=7, metavar="N", help="window in days (default 7)"),
         mutates=False, readonly=True)
def cmd_observe_evolution(args, k):
    data = diagnostics._evolution_view(k, days=args.days)
    _out(args, data, diagnostics.observe_evolution_text(data))
