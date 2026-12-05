"""`holon supervisor`: the single long-lived daemon (Phase 3).

`holon supervisor` builds the supervised child set from `[supervisor]` config, a
bounded `WorkerPool`, and a `Supervisor` whose in-daemon sweep is `Kernel.tick`,
then runs until `SIGTERM`/`SIGINT`. The sweep fires due schedules; instead of a
cold detached `python -m holon dispatch` per firing, the daemon routes each
dispatch through its OWN bounded worker pool (prepare + submit + finish) via the
kernel's `_spawn_override` seam -- the pool is the executor. The long-running
services (the broker, when the isolation boundary is configured) are supervised
children. `holon supervisor install` / `cutover` / `status` (Task 3) manage the
host unit and the transition off the legacy per-automation units.
"""

from __future__ import annotations

import sys
from pathlib import Path

from holon.cli._core import arg, command, _out


def default_children(k, home: Path, cfg: dict) -> list:
    """The long-running background services the daemon supervises.

    The tick runs INLINE in the daemon (a bounded sweep that feeds the pool), so it
    is not a child. The broker is added when the isolation boundary is configured (it
    is the agents' only door). A channel adapter is added per configured channel
    entry. Each child is a `ChildSpec` with its own process group.
    """
    from holon.execution.supervisor import ChildSpec
    children = []
    iso = k.isolation or {}
    if iso.get("broker"):
        children.append(ChildSpec(name="broker",
                                  argv=[sys.executable, "-m", "holon", "--home", str(home), "broker"],
                                  required=True))
    return children


def _make_spawn_override(k, pool):
    """A `_spawn_override` that runs a dispatch through the pool: prepare the body,
    submit it to the pool, and finish the run with its exit code when it completes.

    The kernel's `_spawn_dispatch` calls this in place of the detached spawn; the
    dispatch row (`did`) is already written, and `finish_run` records the outcome and
    runs what follows (checks, the judge) -- preserving run_skills/run_capabilities.
    """
    def override(employee_id, stage, schedule_id, did):
        prepared = k.prepare_dispatch(employee_id, stage)
        if prepared is None:
            return
        run_id = prepared["run"]

        def _beat():
            k.work.heartbeat(run_id)

        dept = (k.org.employee(employee_id) or {}).get("dept_slug")
        fut = pool.submit(prepared, dept=dept, heartbeat=_beat)

        def _finish(f):
            try:
                outcome = f.result()
                k.finish_run(run_id, outcome.exit_code)
            except Exception as e:
                k._dispatch_log(f"pool dispatch {did} failed to finish: {e}")

        fut.add_done_callback(_finish)
    return override


@command("supervisor", "kernel", "run the single long-lived daemon that supervises the kernel's "
         "background services and a bounded dispatch pool (the one host unit that replaces the "
         "per-tick oneshots and the per-automation units); SIGTERM/SIGINT drains and stops cleanly",
         arg("--max-seconds", type=float, default=0.0,
             help="run for this many seconds then exit (0 = forever; tests use a bounded value)"),
         mutates=True)
def cmd_supervisor(args, k):
    from holon.execution.supervisor import (ChildManager, Supervisor, WorkerPool,
                                            install_signal_handlers)
    home = k.home.root
    cfg = dict(k.config.get("supervisor", {}))
    cm = ChildManager(home,
                      backoff_base=float(cfg.get("restart_backoff_s", 1)),
                      backoff_max=float(cfg.get("restart_backoff_max_s", 60)),
                      breaker_threshold=int(cfg.get("restart_breaker", 5)))
    for spec in default_children(k, home, cfg):
        cm.add(spec)
    pool = WorkerPool(max_workers=int(cfg.get("max_workers", 24)),
                      per_dept_fairness=int(cfg.get("per_dept_fairness", 0)))
    # the daemon's sweep runs inline and routes each dispatch through the pool
    k._spawn_override = _make_spawn_override(k, pool)
    sup = Supervisor(home, child_manager=cm, pool=pool, tick_fn=k.tick,
                     code_root=str(_code_root(k)), tick_every_s=float(cfg.get("tick_every_s", 120)),
                     drain_timeout_s=float(cfg.get("drain_timeout_s", 30)),
                     drift_check_s=float(cfg.get("drift_check_s", 10)),
                     watchdog_every_s=float(cfg.get("watchdog_every_s", 0)))
    install_signal_handlers(sup)
    try:
        out = sup.run(max_seconds=args.max_seconds or None)
    finally:
        k._spawn_override = None
    _out(args, out, f"supervisor stopped: {len(out['children'])} children, "
                    f"{out['reloads']} reload(s), {out.get('dispatched', 0)} pool run(s)"
                    + (f"; BROKEN: {', '.join(out['broken'])}" if out["broken"] else ""))


def _code_root(k) -> str:
    """The running code root the drift watcher follows: the `code_root` setting when
    set, else the distribution checkout the kernel imports from."""
    root = k._setting("code_root") if hasattr(k, "_setting") else None
    if root:
        return root
    from holon.core.paths import distribution_root
    return str(distribution_root())
