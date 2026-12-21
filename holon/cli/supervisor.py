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

import os
import sys
from pathlib import Path

from holon.cli._core import arg, command, _out


def _armed_watchdog_s() -> float:
    """The ping cadence an armed systemd watchdog demands, else 0.

    The shipped `holon.service` sets `WatchdogSec`, so systemd exports
    `WATCHDOG_USEC` and kills the daemon when `WATCHDOG=1` does not arrive inside
    the window. A configured `watchdog_every_s` of 0 means "off" for a bare
    `supervisor run`, but under an armed watchdog "off" is a guaranteed kill every
    window -- so an armed watchdog pings at a quarter of its own period instead.
    """
    try:
        usec = int(os.environ.get("WATCHDOG_USEC", ""))
    except ValueError:
        return 0.0
    return usec / 4e6 if usec > 0 else 0.0


def default_children(k, home: Path, cfg: dict) -> list:
    """The long-running background services the daemon supervises.

    The tick runs INLINE in the daemon (a bounded sweep that feeds the pool), so it
    is not a child. The set is now DECLARATIVE (Phase 16A): the broker — when the
    isolation boundary is configured — plus every enabled `service.toml` discovered
    under `adapters/*/` and merged with `$HOLON_HOME/config/services.toml`, resolved
    through the `services.child_specs` runtime hook so `holon/` never names an
    adapter. Channel surfaces and per-department units are NOT children: they are
    adopted automations or channel surfaces with their own doors.
    """
    from holon.core import runtime_hooks
    from holon.execution.supervisor import ChildSpec
    children = []
    iso = k.isolation or {}
    if iso.get("broker"):
        children.append(ChildSpec(name="broker",
                                  argv=[sys.executable, "-m", "holon", "--home", str(home), "broker"],
                                  required=True))
    spec_fn = runtime_hooks.get("services.child_specs")
    if spec_fn is not None:
        try:
            children.extend(spec_fn(home) or [])
        except Exception:
            # A manifest that cannot be honoured must not keep the daemon down:
            # the broker and the tick still run, and `holon service list` shows
            # the validation error.
            pass
    return children


def _make_spawn_override(k, pool, writer):
    """A `_spawn_override` that runs a dispatch through the pool: prepare the body,
    submit it to the pool, and hand the finished run to the `KernelWriter`.

    The kernel's `_spawn_dispatch` calls this in place of the detached spawn; the
    dispatch row (`did`) is already written. Neither the lease heartbeat nor
    `finish_run` may touch `k`'s sqlite connections from a pool thread — they are
    bound to the thread that opened them — so both are queued for the writer's own
    kernel, which also keeps `submit`'s checks-and-judge off the supervision loop.
    """
    def override(employee_id, stage, schedule_id, did):
        emp = k.org.employee(employee_id)
        try:
            prepared = k.prepare_dispatch(employee_id, stage)
        except Exception as e:
            # `dispatch()` records a raise as a crashed dispatch; the pool path
            # owes the ledger the same row.
            k.record_dispatch(did, "crashed", f"{type(e).__name__}: {e}")
            if schedule_id:
                k.schedules.record_outcome(schedule_id, False)
            raise
        if prepared is None:
            # The detached `holon dispatch` child recorded this refusal itself;
            # the pool path must write the same row or the dispatch sits open
            # until the reaper calls it a crash. Measured live on cutover: every
            # pool dispatch was reaped `crashed` — runs that had succeeded.
            why = k._refusal_reason(emp, employee_id, stage)
            why = k._refusal_sentence(emp, employee_id, stage, why)
            k.record_dispatch(did, "refused", why)
            if schedule_id:
                k.work._event("schedule", schedule_id, None, None,
                              f"skipped: {why or 'the dispatch was refused'}", actor="kernel")
                k.schedules.record_outcome(schedule_id, True)
                # THE POOL PATH IS THE ONE THAT RUNS IN PRODUCTION: `holon tick` under the
                # supervisor never reaches `cmd_dispatch`, so without this the wake's refusal
                # answer never moved its cadence and `take_due` kept serving every window.
                k.wake_cadence(schedule_id, False)
            return
        run_id = prepared["run"]
        # Recorded BEFORE the body runs, exactly as `_dispatch` does: a dispatch
        # that dies inside the harness still has a row saying it claimed work.
        k.record_dispatch(did, "dispatched", None, run_id)
        if schedule_id:
            # A wake that claimed work earns its authored cron back.
            k.wake_cadence(schedule_id, True)

        def _beat():
            writer.heartbeat(run_id)

        dept = (emp or {}).get("dept_slug")
        fut = pool.submit(prepared, dept=dept, heartbeat=_beat)

        def _finish(f):
            try:
                outcome = f.result()
            except Exception as e:
                msg = f"{type(e).__name__}: {e}"
                k._dispatch_log(f"pool dispatch {did} failed to finish: {msg}")

                def _crashed(wk, _msg=msg):
                    wk.record_dispatch(did, "crashed", _msg)
                    if schedule_id:
                        wk.schedules.record_outcome(schedule_id, False)
                writer.call(_crashed)
                return
            writer.finish(run_id, outcome.exit_code, dispatch_id=did,
                          schedule_id=schedule_id, output=outcome.output)

        fut.add_done_callback(_finish)
    return override


def _raw_config_file(k) -> dict | None:
    """The operator's `holon.toml` as written — NOT `k.config`.

    `k.config` is `DEFAULT_CONFIG` merged over the file, so its `[evolution]`
    table always carries the deprecated `*_ops_n` keys as defaults;
    `validate_control_config`'s dedup warning cannot tell a default from an
    operator's line and fired a false divergence warning every control-plane
    cycle on the live instance (measured 2026-12-20). `validate_control_config`
    re-merges its own defaults, so the raw file is the honest input; a missing
    or unparseable file answers None and the cycle falls back to loading it.
    """
    import tomllib
    try:
        return tomllib.loads(k.home.config_file.read_text())
    except (OSError, tomllib.TOMLDecodeError):
        return None


@command("supervisor run", "kernel", "run the single long-lived daemon that supervises the kernel's "
         "background services and a bounded dispatch pool (the one host unit that replaces the "
         "per-tick oneshots and the per-automation units); SIGTERM/SIGINT drains and stops cleanly",
         arg("--max-seconds", type=float, default=0.0,
             help="run for this many seconds then exit (0 = forever; tests use a bounded value)"),
         mutates=True)
def cmd_supervisor(args, k):
    from holon.execution.supervisor import (ChildManager, KernelWriter, Supervisor,
                                            WorkerPool, install_signal_handlers)
    home = k.home.root
    from holon.planes.runtime_wiring import install_plane_hooks
    install_plane_hooks()
    cfg = dict(k.config.get("supervisor", {}))
    cm = ChildManager(home,
                      backoff_base=float(cfg.get("restart_backoff_s", 1)),
                      backoff_max=float(cfg.get("restart_backoff_max_s", 60)),
                      breaker_threshold=int(cfg.get("restart_breaker", 5)),
                      unhealthy_escalate_s=float(cfg.get("unhealthy_escalate_s", 300)),
                      # A broken or persistently unhealthy child is an INCIDENT,
                      # never a silent Restart=always mask: route it through the
                      # kernel's incident path (immune plane when control-plane is on).
                      incident_fn=lambda name, detail: k._incident(
                          f"service {name}: {detail}",
                          f"supervised child '{name}' needs the Chair: {detail}"))
    for spec in default_children(k, home, cfg):
        cm.add(spec)
    # under the daemon the broker is a supervised CHILD: the heal path's
    # isolation.broker_stale repair must restart the child, not the retired
    # holon-broker.service unit (a `systemctl restart` there would start a second
    # broker outside the supervisor). Standalone `holon broker` keeps the unit.
    if "broker" in cm.children:
        k._broker_restarter = lambda: {"unit": "supervisor:broker",
                                       "active": cm.restart("broker")}
    pool = WorkerPool(max_workers=int(cfg.get("max_workers", 24)),
                      per_dept_fairness=int(cfg.get("per_dept_fairness", 1)))
    # the daemon's sweep runs inline and routes each dispatch through the pool;
    # lease renewals and finishes go through the writer's own kernel — the pool
    # threads must never touch this process's sqlite connections
    writer = KernelWriter(k.home, actor=k.actor, on_error=k._dispatch_log)
    k._spawn_override = _make_spawn_override(k, pool, writer)
    writer.start()
    # Self-reload on clean drift: armed ONLY for the unbounded daemon entrypoint —
    # `--max-seconds` is the bounded form tests and manual runs drive, and an execv
    # there would replace the caller's process. The hook re-execs `python -m holon`
    # with the same argv tail onto the drifted tree (PYTHONPATH pinned to the
    # package's own root so `-m` resolves the checkout, not whatever is installed).
    reexec = None
    if not args.max_seconds:
        def reexec():
            import holon as _holon_pkg
            pkg_root = str(Path(_holon_pkg.__file__).resolve().parent.parent)
            env = dict(os.environ)
            env["PYTHONPATH"] = pkg_root + (os.pathsep + env["PYTHONPATH"]
                                            if env.get("PYTHONPATH") else "")
            os.execve(sys.executable, [sys.executable, "-m", "holon"] + sys.argv[1:], env)
    control_plane_fn = None
    cp_cfg = dict(k.config.get("control_plane") or {})
    if bool(cp_cfg.get("enabled", False)):
        enqueue_evo = bool(cp_cfg.get("enqueue_evolution", False))

        def control_plane_fn():
            from holon.planes.evolution.cycle import run_control_plane_cycle
            return run_control_plane_cycle(
                k.home.root,
                config_raw=_raw_config_file(k),
                readonly=not enqueue_evo,
                enqueue_evolution=enqueue_evo,
                enqueue_kernel=k if enqueue_evo else None,
            )

    from holon.execution.pool import KernelPool
    from holon.core.topology import layout_mode as _layout_mode
    kpool = None
    tick_fn = k.tick
    if _layout_mode(home) == "multi_repo":
        kpool = KernelPool.for_home(k.home, actor=k.actor)
        tick_fn = lambda: kpool.tick_all(
            global_max_slots=int(cfg.get("max_workers", 24) or 24)
        )
    # The inline integrity probe (Phase 16A): replaces the dead `holon-watch-probe`
    # timer — it runs on its OWN thread so it still reports while `tick_fn` is
    # wedged. Alerts route through the kernel's incident path (`[notify]` +
    # `immune_incidents` when the control plane is on); ZERO adapter names here.
    probe_fn = None
    if float(cfg.get("watch_probe_interval_s", 300) or 0) > 0:
        def probe_fn():
            from holon.planes.platform import watch_probe
            from holon.core import runtime_hooks
            from holon.execution import plane_bridge as _pb
            # Same reconcile contract as the doctor sweep: every finding's
            # incident is recorded under source="watch_probe" and its hash joins
            # the seen set; after run_once returns (ALL checks ran — a raise
            # skips reconcile entirely) the rows it no longer sees resolve.
            cp = _pb.is_control_plane_enabled(k.config)
            seen: set = set()

            def _alert(title, detail):
                if cp:
                    h = _pb.kernel_incident_hash(getattr(k, "shard_id", None), title, detail)
                    if h:
                        seen.add(h)
                k._incident(title, detail, source="watch_probe")

            watch_probe.run_once(k.home.root, config=k.config, alert_fn=_alert)
            if cp:
                rec = runtime_hooks.get("immune.reconcile")
                if rec is not None:
                    try:
                        rec(_pb.immune_db_path(k.home.root), source="watch_probe",
                            repo=str(getattr(k, "shard_id", None) or ""),
                            seen_cause_hashes=seen, sweep_complete=True)
                    except Exception:
                        pass
    sup = Supervisor(home, child_manager=cm, pool=pool, tick_fn=tick_fn,
                     code_root=str(_code_root(k)), tick_every_s=float(cfg.get("tick_every_s", 120)),
                     drain_timeout_s=float(cfg.get("drain_timeout_s", 30)),
                     drift_check_s=float(cfg.get("drift_check_s", 10)),
                     watchdog_every_s=float(cfg.get("watchdog_every_s", 0))
                     or _armed_watchdog_s(),
                     state_fn=lambda: {"writer": writer.stats()},
                     tick_extras=k.tick_report,
                     control_plane_fn=control_plane_fn,
                     reexec=reexec,
                     max_tick_stale_s=float(cfg.get("max_tick_stale_s", 300)),
                     probe_fn=probe_fn,
                     probe_every_s=float(cfg.get("watch_probe_interval_s", 300) or 0))
    install_signal_handlers(sup, hard_stop_s=float(cfg.get("shutdown_hard_s", 75)))
    try:
        out = sup.run(max_seconds=args.max_seconds or None)
    finally:
        if kpool is not None:
            kpool.close()
        k._spawn_override = None
        k._broker_restarter = None
        # finishes already queued (the pool drained above) still get their checks
        # and judge -- but only what is LEFT of the one shutdown budget: drain +
        # children + this flush share `drain_timeout_s`, so the unit's
        # `TimeoutStopSec` is never the thing that ends the stop (the 2026-12-07
        # live SIGKILL: 30 + 30 + 120 = 180 s against 90 s).
        writer.stop(timeout=max(1.0, sup.shutdown_remaining_s()))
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


from holon.execution.supervisor import LEGACY_UNITS, WATCHDOG_UNITS  # noqa: F401,E402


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
    # The watchdog is the N-1 survivor: report whether its units are present so an
    # install never silently leaves the daemon without an out-of-tick backstop.
    watchdog_present = [u for u in WATCHDOG_UNITS if (dest / u).exists()]
    watchdog_ok = len(watchdog_present) == len(WATCHDOG_UNITS)
    survivor = ("holon-watchdog N-1 survivor present"
                if watchdog_ok else
                "WARN: holon-watchdog units absent -- the daemon has no out-of-tick "
                "backstop; re-run the heartbeat install")
    text = src.read_text().replace("Environment=HOLON_HOME=%h/holon",
                                   f"Environment=HOLON_HOME={k.home.root}")
    if args.dry_run:
        _out(args, {"unit": str(target), "source": str(src), "dry_run": True,
                    "n1_survivor": "holon-watchdog", "watchdog_units_present": watchdog_present},
             f"would write {target} (from {src}); {survivor}")
        return
    dest.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    _out(args, {"unit": str(target), "written": True, "n1_survivor": "holon-watchdog",
                "watchdog_units_present": watchdog_present},
         f"wrote {target}; enable it: systemctl --user enable --now holon.service; {survivor}")


@command("supervisor cutover", "chair", "plan (or, with --apply, perform) the transition off the legacy "
         "fragmented holon-* units onto the single holon.service: disable the legacy units once the "
         "daemon is enabled. holon-watchdog is the N-1 survivor and is KEPT, never disabled. Default "
         "is a dry-run plan; plugin-tier rows are never touched",
         arg("--apply", action="store_true", help="actually disable the legacy units (needs a real session)"),
         arg("--dry-run", action="store_true", help="plan only (the default); write nothing"),
         mutates=True)
def cmd_supervisor_cutover(args, k):
    import shutil
    do_apply = args.apply and not args.dry_run
    have_systemctl = bool(shutil.which("systemctl"))
    dest = _systemd_user_dir()
    watchdog_present = [u for u in WATCHDOG_UNITS if (dest / u).exists()]
    watchdog_ok = len(watchdog_present) == len(WATCHDOG_UNITS)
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
    # The survivor is KEPT: an explicit no-op step so the plan shows the watchdog is
    # preserved, and a warning line when it is missing (the cutover must not drop it).
    survivor_step = {"unit": "holon-watchdog", "action": "keep (N-1 survivor)",
                     "present": watchdog_ok}
    out = {"dry_run": not do_apply, "systemctl_available": have_systemctl,
           "enable_daemon": "systemctl --user enable --now holon.service",
           "n1_survivor": "holon-watchdog", "watchdog_units_present": watchdog_present,
           "steps": plan, "survivor": survivor_step}
    warn = ([] if watchdog_ok else
            ["  WARN: holon-watchdog units absent -- re-run the heartbeat install before cutover"])
    _out(args, out, "\n".join(
        [f"cutover {'PLAN' if not do_apply else 'APPLY'}: enable {out['enable_daemon']}",
         f"  keep holon-watchdog (N-1 survivor): {'present' if watchdog_ok else 'ABSENT'}"]
        + [f"  {s['cmd']}" + (f"  -> {s['result']}" if "result" in s else "") for s in plan]
        + warn
        + ([] if have_systemctl else ["  (systemctl not on PATH: plan only)"])))


@command("supervisor status", "any", "the supervisor's host-unit state: is holon.service installed/enabled, "
         "is the holon-watchdog N-1 survivor present, which supervised child subsystems the daemon runs, "
         "and which legacy/adapter holon-* units remain -- the reversible read-back with zero blind spots",
         mutates=False)
def cmd_supervisor_status(args, k):
    import shutil
    have = bool(shutil.which("systemctl"))
    dest = _systemd_user_dir()
    installed = (dest / "holon.service").exists()
    watchdog_present = [u for u in WATCHDOG_UNITS if (dest / u).exists()]
    legacy_present = [u for u in LEGACY_UNITS if (dest / u).exists()]
    # supervised child subsystems the daemon would run (broker when the isolation
    # boundary is configured) -- read from the same default_children the daemon uses.
    children = []
    try:
        children = [s.name for s in default_children(k, k.home.root, dict(k.config.get("supervisor", {})))]
    except Exception as e:      # a status read must never fail on child enumeration
        children = [f"(could not enumerate: {type(e).__name__})"]
    rows = {"systemctl_available": have, "holon_service_installed": installed,
            "holon_service_unit": str(dest / "holon.service"),
            "n1_survivor": "holon-watchdog",
            "watchdog_units_present": watchdog_present,
            "watchdog_ok": len(watchdog_present) == len(WATCHDOG_UNITS),
            "supervised_children": children,
            "legacy_units_present": legacy_present}
    # The live saturation snapshot (observability phase 1): pool occupancy, KernelWriter
    # queue/flush latency, tick phases, DB/WAL sizes and write-lock contention — the
    # daemon's own `state.json` when it is running, the on-disk half regardless. A
    # status read must never fail on it, so every source degrades to absent, not error.
    try:
        from holon.execution import runtime_log
        rows["runtime"] = runtime_log.saturation(k.home)
    except Exception as e:
        rows["runtime"] = {"error": f"{type(e).__name__}: {e}"}
    rt = rows["runtime"]
    pool = rt.get("pool") or {}
    writer = rt.get("writer") or {}
    tick = rt.get("tick") or {}
    dbb = rt.get("db_bytes") or {}
    _le = rt.get("log_errors") or {}
    logerr_line = (f"log write errors (swallowed): {_le}" if _le.get("total") else "")
    _out(args, rows, "\n".join(x for x in [
        f"holon.service installed: {installed}  ({dest / 'holon.service'})",
         f"holon-watchdog N-1 survivor: {'present' if rows['watchdog_ok'] else 'ABSENT'}"
         f"  ({', '.join(watchdog_present) or 'none'})",
         f"supervised child subsystems: {', '.join(children) or 'none'}",
         f"legacy units still present: {', '.join(legacy_present) or 'none'}",
         (f"pool: {pool.get('active', '?')}/{pool.get('max_workers', '?')} active, "
          f"{pool.get('queued', '?')} queued, {pool.get('timed_out', 0)} timeouts"
          if pool else "pool: no live snapshot (daemon not running or state not yet written)"),
         (f"writer: {writer.get('queue_depth', '?')} queued, "
          f"flush p95 {writer.get('flush_p95_ms', '?')}ms"
          if writer else "writer: no live snapshot"),
         (f"tick: last ok {tick.get('completed_ok_at')}, "
          f"duration {tick.get('duration_ms', '?')}ms"
          + (f", error: {str(tick.get('error'))[:80]}" if tick.get("error") else "")
          if tick.get("completed_ok_at") or tick.get("error") else "tick: none recorded"),
         logerr_line,
         (f"db: work.db {dbb.get('work.db')}B, wal {dbb.get('work.db-wal')}B"
          if dbb.get("work.db") is not None else "db: sizes unavailable"),
         "systemctl not on PATH: file state only" if not have else "systemctl available"]
        if x))
