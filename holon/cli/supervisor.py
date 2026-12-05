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


@command("supervisor run", "kernel", "run the single long-lived daemon that supervises the kernel's "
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


# The legacy per-automation host units the single daemon replaces. The watchdog is NOT
# here: it is the N-1 out-of-tick backstop and stays.
LEGACY_UNITS = ("holon-tick.service", "holon-tick.timer", "holon-broker.service")


def _systemd_user_dir() -> Path:
    return Path("~/.config/systemd/user").expanduser()


@command("supervisor install", "chair", "install the single host unit (adapters/systemd/holon.service) "
         "idempotently; keep holon-watchdog as the N-1 backstop. --dry-run prints what would be written",
         arg("--dry-run", action="store_true"), arg("--systemd-dir", path=True,
         help="where to write the unit (default ~/.config/systemd/user)"), mutates=True)
def cmd_supervisor_install(args, k):
    from holon.core.paths import distribution_root
    src = distribution_root() / "adapters" / "systemd" / "holon.service"
    dest = Path(args.systemd_dir).expanduser() if args.systemd_dir else _systemd_user_dir()
    target = dest / "holon.service"
    text = src.read_text().replace("Environment=HOLON_HOME=%h/holon",
                                   f"Environment=HOLON_HOME={k.home.root}")
    if args.dry_run:
        _out(args, {"unit": str(target), "source": str(src), "dry_run": True},
             f"would write {target} (from {src}); keep holon-watchdog as the N-1 backstop")
        return
    dest.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    _out(args, {"unit": str(target), "written": True},
         f"wrote {target}; enable it: systemctl --user enable --now holon.service")


@command("supervisor cutover", "chair", "plan (or, with --apply, perform) the transition off the legacy "
         "fragmented holon-* units onto the single holon.service: disable the legacy units once the "
         "daemon is enabled. Default is a dry-run plan; plugin-tier rows are never touched",
         arg("--apply", action="store_true", help="actually disable the legacy units (needs a real session)"),
         arg("--dry-run", action="store_true", help="plan only (the default); write nothing"),
         mutates=True)
def cmd_supervisor_cutover(args, k):
    import shutil
    do_apply = args.apply and not args.dry_run
    have_systemctl = bool(shutil.which("systemctl"))
    plan = []
    for unit in LEGACY_UNITS:
        step = {"unit": unit, "action": "disable --now",
                "cmd": f"systemctl --user disable --now {unit}"}
        if do_apply and have_systemctl:
            import subprocess
            r = subprocess.run(["systemctl", "--user", "disable", "--now", unit],
                               capture_output=True, text=True, timeout=15)
            step["result"] = "disabled" if r.returncode == 0 else f"could not: {r.stderr.strip()[:160]}"
        plan.append(step)
    out = {"dry_run": not do_apply, "systemctl_available": have_systemctl,
           "enable_daemon": "systemctl --user enable --now holon.service", "steps": plan}
    _out(args, out, "\n".join(
        [f"cutover {'PLAN' if not do_apply else 'APPLY'}: enable {out['enable_daemon']}"]
        + [f"  {s['cmd']}" + (f"  -> {s['result']}" if "result" in s else "") for s in plan]
        + ([] if have_systemctl else ["  (systemctl not on PATH: plan only)"])))


@command("supervisor status", "any", "the supervisor's host-unit state: is holon.service installed/enabled, "
         "and which legacy holon-* units remain -- the reversible read-back after a cutover",
         mutates=False)
def cmd_supervisor_status(args, k):
    import shutil
    have = bool(shutil.which("systemctl"))
    dest = _systemd_user_dir()
    installed = (dest / "holon.service").exists()
    legacy_present = [u for u in LEGACY_UNITS if (dest / u).exists()]
    rows = {"systemctl_available": have, "holon_service_installed": installed,
            "holon_service_unit": str(dest / "holon.service"),
            "legacy_units_present": legacy_present}
    _out(args, rows, "\n".join(
        [f"holon.service installed: {installed}  ({dest / 'holon.service'})",
         f"legacy units still present: {', '.join(legacy_present) or 'none'}",
         "systemctl not on PATH: file state only" if not have else "systemctl available"]))
