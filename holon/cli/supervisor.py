"""`holon supervisor`: the single long-lived daemon (Phase 3).

`holon supervisor` builds the supervised child set from `[supervisor]` config, a
bounded `WorkerPool`, and a `Supervisor` whose in-daemon sweep is `Kernel.tick`,
then runs until `SIGTERM`/`SIGINT`. The tick itself runs as its OWN child process
(`holon supervisor _run-tick-loop`) so a wedged tick is killed and restarted
without taking the daemon down -- the isolation the oneshot `holon-tick.service`
never had. `holon supervisor install` / `cutover` / `status` (Task 3) manage the
host unit and the transition off the legacy per-automation units.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from holon.cli._core import arg, command, _out


def _tick_loop_child(home: Path, tick_every_s: float):
    """The argv of the in-daemon tick child: a separate process that sweeps on a
    cadence, so a wedged tick dies and is restarted without killing the daemon."""
    return [sys.executable, "-m", "holon", "--home", str(home), "supervisor-tick-loop",
            "--every", str(tick_every_s)]


def default_children(k, home: Path, cfg: dict) -> list:
    """The background services the daemon supervises, from config + isolation.

    The tick loop is always present (it is the heartbeat). The broker is added when
    the isolation boundary is configured (it is the agents' only door). A channel
    adapter is added per configured `[conversational]`/channel entry. Each child is
    a `ChildSpec` with its own process group; the supervisor owns their lifecycle.
    """
    from holon.execution.supervisor import ChildSpec
    every = float(cfg.get("tick_every_s", 120))
    children = [ChildSpec(name="tick", argv=_tick_loop_child(home, every), required=True)]
    iso = k.isolation or {}
    if iso.get("broker"):
        children.append(ChildSpec(name="broker",
                                  argv=[sys.executable, "-m", "holon", "--home", str(home), "broker"],
                                  required=True))
    return children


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
    # the daemon does NOT tick inline: the tick is its own supervised child, so a
    # wedged sweep is restarted in isolation rather than blocking the supervisor.
    sup = Supervisor(home, child_manager=cm, pool=pool, tick_fn=None,
                     code_root=str(_code_root(k)), tick_every_s=float(cfg.get("tick_every_s", 120)),
                     drain_timeout_s=float(cfg.get("drain_timeout_s", 30)),
                     drift_check_s=float(cfg.get("drift_check_s", 10)),
                     watchdog_every_s=float(cfg.get("watchdog_every_s", 0)))
    install_signal_handlers(sup)
    out = sup.run(max_seconds=args.max_seconds or None)
    _out(args, out, f"supervisor stopped: {len(out['children'])} children, "
                    f"{out['reloads']} reload(s)"
                    + (f"; BROKEN: {', '.join(out['broken'])}" if out["broken"] else ""))


def _code_root(k) -> str:
    """The running code root the drift watcher follows: the `code_root` setting when
    set, else the distribution checkout the kernel imports from."""
    root = k._setting("code_root") if hasattr(k, "_setting") else None
    if root:
        return root
    from holon.core.paths import distribution_root
    return str(distribution_root())


@command("supervisor-tick-loop", "kernel", "the daemon's own tick child: sweep on a cadence "
         "in its own process group (internal; started by `holon supervisor`)",
         arg("--every", type=float, default=120.0), mutates=True)
def cmd_supervisor_tick_loop(args, k):
    """A child process that calls `Kernel.tick` every `--every` seconds until killed."""
    every = max(1.0, float(args.every))
    while True:
        try:
            k.tick(foreground=True)
        except Exception as e:  # a tick fault is logged, never fatal to the child loop
            print(f"tick fault: {type(e).__name__}: {e}", file=sys.stderr)
        time.sleep(every)
