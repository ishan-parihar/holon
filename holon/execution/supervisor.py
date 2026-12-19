"""The single-daemon supervisor: one long-lived process that replaces the per-tick
`holon-tick.service` oneshots and the fragmented per-automation host units.

Three subsystems, all pure stdlib (law 1):

  sd_notify         the `Type=notify` handshake (`READY=1`, `WATCHDOG=1`, `STATUS=`,
                    `STOPPING=1`) over a Unix datagram socket, degrading to a no-op
                    when `NOTIFY_SOCKET` is unset (containers, macOS, the test suite).
  ChildManager      supervises the kernel's long-running background services — today the
                    broker, when the isolation boundary is configured — as managed child
                    processes: per-child log capture, a health probe, exponential restart
                    backoff, and a restart circuit breaker so a crash-loop cannot spin
                    forever. The tick loop is NOT a child: it runs inline in the daemon
                    (`tick_fn`). Nor are the per-department and per-channel host units —
                    feed bridges, liveness probes, `instance-autocommit`, and the channel
                    adapters (channel plugins, web-console) are adopted automations or
                    channel surfaces, not kernel loops: `holon automation
                    internalize`/`unadopt` and `holon supervisor cutover` are their doors.
  WorkerPool        a bounded (20-50) pool that runs prepared dispatches in isolated
                    process groups (`start_new_session` / `os.killpg`), with per-run
                    cwd + `$HOLON_HOME` env isolation, a wall-clock timeout that
                    `killpg`s a hung body, and lease renewal while a body runs.

The `Supervisor` ties them together: it starts the children, runs the pool, stamps
the liveness clock, watches the code digest for a clean drift reload, and on
`SIGTERM`/`SIGINT` stops accepting new runs, drains the pool within a bounded
timeout, `killpg`s stragglers, checkpoints the WAL and emits `STOPPING=1`.

Nothing here is a daemon package: the whole thing is `subprocess`, `socket`,
`signal`, `threading` and `concurrent.futures` from the standard library.
"""

from __future__ import annotations

import collections
import concurrent.futures as _futures
import os
import queue
import signal
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field

from holon.execution.supervisor_units import LEGACY_UNITS, WATCHDOG_UNITS  # noqa: F401,E402
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

# ── sd_notify ─────────────────────────────────────────────────────────────────
def sd_notify(state: str) -> bool:
    """Send one `sd_notify` datagram to `$NOTIFY_SOCKET`. False when there is no socket.

    A no-op (returns False) whenever `NOTIFY_SOCKET` is unset or the platform has no
    `AF_UNIX` -- so the same code path runs under systemd (`Type=notify`) and in a
    container, on macOS, or in the test suite where nothing is listening. The socket
    may be an abstract `@name` (Linux) or a filesystem path; both are handled.
    """
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr or not hasattr(socket, "AF_UNIX"):
        return False
    payload = state.encode()
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            target = "\0" + addr[1:] if addr.startswith("@") else addr
            s.connect(target)
            s.send(payload)
        return True
    except OSError:
        return False


def notify_ready() -> None:
    sd_notify("READY=1")


def notify_watchdog() -> None:
    sd_notify("WATCHDOG=1")


def notify_status(text: str) -> None:
    sd_notify(f"STATUS={text}")


def notify_stopping() -> None:
    sd_notify("STOPPING=1")


# ── code digest (drift reload) ────────────────────────────────────────────────
def code_digest(code_root: str | Path) -> str:
    """A digest of the running code: its commit and whether the tree is dirty.

    The supervisor reloads its children when this changes AND the tree is CLEAN
    (`not code.dirty`): a half-finished edit that imports must not trigger a reload
    that puts untested code into production. A missing git tree (an installed
    package) digests to its own path, so a move is still a change worth reloading on.
    """
    root = Path(code_root)
    if not (root / ".git").exists():
        return f"pkg:{root}"
    head = "none"
    dirty = "clean"
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(root),
                           capture_output=True, text=True, timeout=15)
        if r.returncode == 0:
            head = r.stdout.strip()
        s = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                          cwd=str(root), capture_output=True, text=True, timeout=15)
        dirty = "dirty" if (s.returncode == 0 and s.stdout.strip()) else "clean"
    except (OSError, subprocess.SubprocessError):
        return f"nogit:{root}"
    return f"{head}:{dirty}"


def code_is_clean(code_root: str | Path) -> bool:
    return code_digest(code_root).endswith(":clean")


# ── child manager ─────────────────────────────────────────────────────────────
@dataclass
class ChildSpec:
    """One supervised background service. `name` is the log/probe key; `argv` is the
    command; `health` is an optional probe returning True while the child is healthy
    (default: the process is alive). `required` children that exhaust their restarts
    mark the supervisor degraded rather than silently absent."""

    name: str
    argv: list[str]
    env: dict[str, str] = field(default_factory=dict)
    cwd: str | None = None
    health: Callable[["Child"], bool] | None = None
    required: bool = True


@dataclass
class Child:
    spec: ChildSpec
    proc: subprocess.Popen | None = None
    log_path: Path | None = None
    restarts: int = 0
    consecutive_crashes: int = 0
    last_exit: int | None = None
    started_at: float = 0.0
    backoff_until: float = 0.0
    broken: bool = False           # circuit breaker open: do not restart
    last_health_ok: bool = True

    @property
    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None


class ChildManager:
    """Supervises a set of `ChildSpec`s: starts them, captures their output, restarts
    a crashed child with exponential backoff, and trips a circuit breaker after
    `breaker_threshold` consecutive crashes so a crash-loop cannot spin forever.

    `backoff_base`/`backoff_max` bound the exponential delay; `breaker_threshold`
    consecutive crashes (a crash before the child stayed up `breaker_window_s`)
    open the breaker and the child is left stopped with `broken=True`.
    """

    def __init__(self, home: Path, *, backoff_base: float = 1.0, backoff_max: float = 60.0,
                 breaker_threshold: int = 5, breaker_window_s: float = 30.0,
                 log_dir: Path | None = None):
        self.home = Path(home)
        self.backoff_base = backoff_base
        self.backoff_max = backoff_max
        self.breaker_threshold = breaker_threshold
        self.breaker_window_s = breaker_window_s
        self.log_dir = Path(log_dir) if log_dir else self.home / "supervisor" / "logs"
        self.children: dict[str, Child] = {}
        self._lock = threading.Lock()

    def add(self, spec: ChildSpec) -> Child:
        child = Child(spec=spec)
        with self._lock:
            self.children[spec.name] = child
        return child

    def start_all(self) -> list[str]:
        started = []
        for name in list(self.children):
            if self._start(name):
                started.append(name)
        return started

    def _log_file(self, name: str) -> Path:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        return self.log_dir / f"{name}.log"

    def _start(self, name: str) -> bool:
        child = self.children[name]
        if child.broken or child.alive:
            return child.alive
        log = self._log_file(name)
        child.log_path = log
        env = {**os.environ, **child.spec.env}
        try:
            fh = open(log, "ab")
            child.proc = subprocess.Popen(
                child.spec.argv, cwd=child.spec.cwd, env=env,
                stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                start_new_session=True)
            fh.close()
            child.last_health_ok = True
            child.started_at = time.monotonic()
            child.last_exit = None
            return True
        except (OSError, ValueError):
            child.proc = None
            return False

    def _trip_if_needed(self, child: Child) -> None:
        """Count a crash and open the breaker past the threshold."""
        child.consecutive_crashes += 1
        if child.consecutive_crashes >= self.breaker_threshold:
            child.broken = True

    def poll(self) -> list[dict]:
        """One supervision pass: reap dead children, restart with backoff, probe health.

        Returns a list of state-change records (for the caller to log / route into the
        failure classifier). A child that crashed increments the crash counter and is
        restarted after `backoff_base * 2**(restarts-1)` seconds (capped); a child that
        stayed up past `breaker_window_s` resets its crash counter.
        """
        events: list[dict] = []
        now = time.monotonic()
        for name, child in list(self.children.items()):
            if child.broken:
                continue
            if child.proc is not None and child.proc.poll() is None:
                # alive: health probe (a wedged child is restarted like a dead one)
                if child.spec.health is not None:
                    try:
                        ok = bool(child.spec.health(child))
                    except Exception:
                        ok = False
                    if not ok and child.last_health_ok:
                        child.last_health_ok = False
                        events.append({"child": name, "event": "unhealthy"})
                continue
            # the child is not running: a fresh crash, or waiting out a backoff
            if child.proc is not None and child.last_exit is None:
                child.last_exit = child.proc.returncode
                # a child that stayed up past the window is not a crash-loop: reset the counter.
                # one that died young is a crash: count it toward the breaker.
                if time.monotonic() - child.started_at >= self.breaker_window_s:
                    child.consecutive_crashes = 0
                else:
                    self._trip_if_needed(child)
                events.append({"child": name, "event": "exited", "code": child.last_exit})
                child.proc = None
            if child.broken:
                events.append({"child": name, "event": "breaker_open"})
                continue
            if now < child.backoff_until:
                continue
            if self._start(name):
                child.restarts += 1
                # exponential backoff until the child proves it can stay up
                delay = min(self.backoff_max, self.backoff_base * (2 ** (child.restarts - 1)))
                child.backoff_until = now + delay
                events.append({"child": name, "event": "started", "restarts": child.restarts})
        return events

    def restart(self, name: str, grace_s: float = 5.0) -> bool:
        """Restart one child now: SIGTERM its process group, SIGKILL a survivor, and
        clear the backoff so the next `poll()` brings it straight back.

        This is the heal path's `isolation.broker_stale` repair under the daemon:
        the broker is a CHILD here, and restarting `holon-broker.service` would
        start a second broker outside the supervisor. A heal-initiated restart is
        not a crash, so the proc is cleared before `poll()` can count one. Returns
        False when there is no such child or it is not running.
        """
        child = self.children.get(name)
        if child is None or child.broken or child.proc is None or not child.alive:
            return False
        try:
            os.killpg(os.getpgid(child.proc.pid), signal.SIGTERM)
        except (OSError, ProcessLookupError):
            pass
        deadline = time.monotonic() + grace_s
        while child.proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        if child.proc.poll() is None:
            try:
                os.killpg(os.getpgid(child.proc.pid), signal.SIGKILL)
            except (OSError, ProcessLookupError):
                pass
            try:
                child.proc.wait(timeout=5)
            except subprocess.SubprocessError:
                pass
        child.last_exit = child.proc.returncode
        child.proc = None
        child.backoff_until = 0.0
        return True

    def stop_all(self, sig: int = signal.SIGTERM, grace_s: float = 5.0) -> None:
        """Signal every child's process group, then `SIGKILL` the survivors."""
        for child in self.children.values():
            if child.alive and child.proc is not None:
                try:
                    os.killpg(os.getpgid(child.proc.pid), sig)
                except (OSError, ProcessLookupError):
                    pass
        deadline = time.monotonic() + grace_s
        while time.monotonic() < deadline and any(c.alive for c in self.children.values()):
            time.sleep(0.05)
        for child in self.children.values():
            if child.alive and child.proc is not None:
                try:
                    os.killpg(os.getpgid(child.proc.pid), signal.SIGKILL)
                except (OSError, ProcessLookupError):
                    pass
        # SIGKILL is prompt but not synchronous: reap the survivors so "stopped" means
        # stopped, not "a kill was sent". Bounded -- a child in uninterruptible sleep
        # must not hold the daemon's exit either.
        reap_deadline = time.monotonic() + 2.0
        while time.monotonic() < reap_deadline and any(c.alive for c in self.children.values()):
            time.sleep(0.05)


# ── worker pool ────────────────────────────────────────────────────────────────
@dataclass
class RunOutcome:
    run: str
    exit_code: int
    timed_out: bool
    pid: int
    started_at: float
    finished_at: float
    output: dict | None = None      # drivers.collect_output's record: envelope, usage, tails


def _spawn_body(prepared: dict) -> tuple[int, str, str, bool, int]:
    """Run the prepared body to completion and return (exit_code, stdout, stderr,
    timed_out, pid).

    THE ISOLATION HALF IS THE WHOLE POINT. `prepared["isolation"]` names the runner the
    detached `holon dispatch` path would have used; a pool that spawned `command` directly
    ran every body as the SUPERVISOR's user — the operator — measured live 2026-12-09: agent
    work held the kernel's whole filesystem reach (the Chair key included), and session
    directories it created were operator-owned 0700, which the agent user then could not
    even list (`EACCES mkdir sessions/…` on every later run). With a runner configured the
    body goes through `isolation.run` exactly as `drivers.run` sends it: agent user, run
    env only, runner-side timeout. Without one, the pool's own process group + killpg is
    the boundary, same as before.
    """
    iso = prepared.get("isolation") or {}
    runner = iso.get("runner")
    command = prepared["command"]
    cwd = prepared.get("cwd")
    env = prepared.get("env", {})
    timeout_s = float(prepared.get("timeout_s") or 0) or None
    if runner:
        from holon.execution import isolation as iso_mod
        try:
            code, out, err = iso_mod.run(runner, command, cwd, env,
                                         timeout_s or 3600.0)
        except (iso_mod.IsolationError, OSError) as e:
            # A runner that does not answer is a failed body, not a crashed pool thread:
            # the run still finishes and the ledger says why.
            code, out, err = 127, "", f"runner unreachable: {type(e).__name__}: {e}"
        return code, out, err, code == 124, 0
    shell = isinstance(command, str)
    try:
        proc = subprocess.Popen(
            command, cwd=cwd, env=env, shell=shell,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        return 127, "", f"{type(e).__name__}: {e}", False, 0
    pid = proc.pid
    timed_out = False
    try:
        out, err = proc.communicate(timeout=timeout_s)
        code = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except (OSError, ProcessLookupError):
            pass
        out, err = proc.communicate()
        code = 124
        err = (err or "") + f"\ndriver timed out after {timeout_s}s"
    return code, out, err, timed_out, pid


def run_prepared(prepared: dict, *, heartbeat: Callable[[], None] | None = None,
                 heartbeat_s: float = 5.0) -> RunOutcome:
    """Run one prepared dispatch body to completion, renewing the lease via `heartbeat`
    on a thread while it runs (CONTRACT §12 lease clause).

    `prepared` is the dict `Kernel.prepare_dispatch` returns: `command`, `cwd`,
    `env`, `timeout_s`, `run`. The body's stdout/stderr are captured and handed to
    `drivers.collect_output` — the same post-body record `drivers.run` produces — so a
    pool run leaves driver.log, the resolved envelope and the measured usage exactly as
    the detached path does.
    """
    run = prepared["run"]
    started_wall = time.time()
    started_mono = time.monotonic()
    # One structured line per body, start and finish: the runtime log's run-level view
    # joins on trace_id/run without parsing driver.log (observability phase 1).
    from holon.execution import runtime_log
    _home = prepared.get("home")
    if _home:
        runtime_log.emit(_home, "run_started", run=run, trace_id=prepared.get("trace_id"),
                         dept=prepared.get("dept"))
    stop = threading.Event()

    def _beat():
        while not stop.wait(heartbeat_s):
            if heartbeat is not None:
                try:
                    heartbeat()
                except Exception:
                    pass

    ticker = threading.Thread(target=_beat, daemon=True)
    ticker.start()
    try:
        exit_code, stdout, stderr, timed_out, pid = _spawn_body(prepared)
    finally:
        stop.set()
    output = None
    if _home:
        try:
            from holon.core.paths import Home
            from holon.execution import drivers
            # `prepared["home"]` is the root as a STRING (prepare_dispatch's contract);
            # `Home(...)` stores its argument verbatim, so a bare str root breaks every
            # path property — resolve it the way every other caller does.
            drv = drivers.get(Home.resolve(_home), prepared["driver"])
            result_path = prepared.get("result_path") or ""
            log_path = (Path(result_path).parent / "driver.log") if result_path else None
            if log_path is not None:
                log_path.parent.mkdir(parents=True, exist_ok=True)
            output = drivers.collect_output(
                drv, result_path=result_path, log_path=log_path, cmd=prepared["command"],
                cwd=prepared.get("cwd") or "", exit_code=exit_code, stdout=stdout,
                stderr=stderr, started=started_mono)
        except Exception as e:
            # The body's own record must never take the pool down with it; the run still
            # finishes and `finish_run` reports the exit code it actually had. A prepared
            # dict with no `home` cannot resolve its driver at all — the run finishes
            # without an output record rather than printing into the process's cwd.
            try:
                runtime_log.emit(_home, "run_output_error",
                                 run=run, trace_id=prepared.get("trace_id"),
                                 error=f"{type(e).__name__}: {e}")
            except Exception:
                pass
    if _home:
        runtime_log.emit(_home, "run_finished", run=run, trace_id=prepared.get("trace_id"),
                         dept=prepared.get("dept"), exit_code=exit_code, timed_out=timed_out,
                         duration_s=round(time.time() - started_wall, 3), pid=pid)
    return RunOutcome(run=run, exit_code=exit_code, timed_out=timed_out, pid=pid,
                      started_at=started_wall, finished_at=time.time(), output=output)


class WorkerPool:
    """A bounded pool of 20-50 workers, each running one prepared dispatch at a time
    in an isolated process group. Concurrency is capped by `max_workers`; an optional
    per-department semaphore enforces fairness so one department cannot starve the rest.

    `submit(prepared)` returns a `Future[RunOutcome]`; `drain(timeout)` waits for the
    in-flight runs to finish (the graceful-shutdown path). A hung worker is `killpg`ed
    by `run_prepared` on its own timeout and never takes the pool -- or the supervisor
    -- down with it.
    """

    def __init__(self, max_workers: int = 24, *, per_dept_fairness: int = 0):
        self.max_workers = max(1, int(max_workers))
        self.per_dept_fairness = max(0, int(per_dept_fairness))
        self._ex = _futures.ThreadPoolExecutor(max_workers=self.max_workers)
        self._dept_sems: dict[str, threading.Semaphore] = {}
        self._sem_lock = threading.Lock()
        self._inflight: set[_futures.Future] = set()
        self._inflight_lock = threading.Lock()
        # Saturation counters (observability phase 1): submitted/completed/failed/
        # timed_out are cumulative for the daemon's life; `active`/`max_active` are the
        # pool's real occupancy. `queued` is derived — submitted minus everything the
        # pool has already resolved or is running.
        self._stats_lock = threading.Lock()
        self._active = 0
        self._stats = {"submitted": 0, "completed": 0, "failed": 0, "timed_out": 0,
                       "max_active": 0}

    def _dept_sem(self, dept: str) -> threading.Semaphore | None:
        if not self.per_dept_fairness:
            return None
        with self._sem_lock:
            return self._dept_sems.setdefault(dept, threading.Semaphore(self.per_dept_fairness))

    def stats(self) -> dict:
        """The pool's live counters for `runtime/state.json` and `supervisor status`."""
        with self._stats_lock:
            s = dict(self._stats)
            active = self._active
        resolved = s["completed"] + s["failed"]
        s.update({"active": active, "queued": max(0, s["submitted"] - resolved - active),
                  "max_workers": self.max_workers})
        return s

    def submit(self, prepared: dict, *, dept: str | None = None,
               heartbeat: Callable[[], None] | None = None) -> "_futures.Future":
        sem = self._dept_sem(dept) if dept else None

        def _run():
            with self._stats_lock:
                self._active += 1
                self._stats["max_active"] = max(self._stats["max_active"], self._active)
            try:
                if sem is not None:
                    with sem:
                        outcome = run_prepared(prepared, heartbeat=heartbeat)
                else:
                    outcome = run_prepared(prepared, heartbeat=heartbeat)
                with self._stats_lock:
                    self._stats["completed"] += 1
                    self._stats["timed_out"] += 1 if outcome.timed_out else 0
                return outcome
            except Exception:
                with self._stats_lock:
                    self._stats["failed"] += 1
                raise
            finally:
                with self._stats_lock:
                    self._active -= 1

        with self._stats_lock:
            self._stats["submitted"] += 1
        fut = self._ex.submit(_run)
        with self._inflight_lock:
            self._inflight.add(fut)
        fut.add_done_callback(lambda f: self._inflight.discard(f))
        return fut

    def drain(self, timeout: float | None = None) -> list[RunOutcome]:
        """Wait for every in-flight run, up to `timeout` seconds. Returns the outcomes
        that finished; a run still going at the deadline is left to its own timeout."""
        with self._inflight_lock:
            pending = list(self._inflight)
        done, not_done = _futures.wait(pending, timeout=timeout)
        out = []
        for f in done:
            try:
                out.append(f.result())
            except Exception:
                pass
        return out

    def shutdown(self, wait: bool = False) -> None:
        self._ex.shutdown(wait=wait)


# ── kernel writer ──────────────────────────────────────────────────────────────
class KernelWriter:
    """A second `Kernel` on its own thread, fed by a FIFO queue.

    The daemon's pool workers finish dispatches on THEIR threads, but the kernel's
    sqlite connections are bound to the thread that opened them — a `finish_run`
    or lease `heartbeat` issued from a pool thread raises `sqlite3.ProgrammingError`
    ("objects created in a thread can only be used in that same thread"). Measured
    live on the cutover: every pool finish crashed that way and the reaper counted
    each run as a dispatch crash. Routing the work through this writer gives it the
    isolation the old detached `holon dispatch` process had — its own connections —
    without putting `submit`'s checks-and-judge on the supervision loop's main
    thread, where a promotion or a judge call would stall every tick behind it.

    Producers (`heartbeat`, `finish`) are safe from any thread: they only `put`.
    The single consumer builds the `Kernel` lazily on first use and closes it on
    `stop`, which also flushes everything already queued (FIFO) before the sentinel.
    """

    _STOP = object()

    def __init__(self, home, *, actor: str | None = None, kernel_factory=None,
                 on_error: Callable[[str], None] | None = None):
        self.home = home
        self.actor = actor
        self._factory = kernel_factory
        self._on_error = on_error
        self._q: "queue.Queue" = queue.Queue()
        self._kernel = None
        self._home_obj = None
        self._thread: threading.Thread | None = None
        self.processed = 0
        self.errors = 0
        # Flush telemetry (observability phase 1): per-item wall time on the consumer
        # thread, kept as a bounded reservoir so p50/p95 are honest without storing
        # every sample forever.
        self._latencies: "collections.deque[float]" = collections.deque(maxlen=512)
        self._lat_max_ms = 0.0
        self._stats_lock = threading.Lock()

    # producers — any thread
    def heartbeat(self, run_id: str) -> None:
        """Queue a lease renewal for `run_id` (the pool's `_beat` calls this)."""
        self._q.put(("heartbeat", run_id))

    def finish(self, run_id: str, exit_code: int, *,
               dispatch_id: str | None = None, schedule_id: str | None = None,
               output: dict | None = None) -> None:
        """Queue `finish_run` for a body whose process has exited, with the ledger
        writes the detached `holon dispatch` child made itself: the schedule's
        outcome, and a `crashed` override if the finish itself raises. `output` is
        `drivers.collect_output`'s record — measured usage and the resolved envelope —
        so a pool finish records what the detached `run_driver` path would have."""
        self._q.put(("finish", run_id, exit_code, dispatch_id, schedule_id, output))

    def call(self, fn: Callable) -> None:
        """Queue one kernel call for the writer thread — the ledger writes a pool
        thread must not make itself (a refusal row, a schedule outcome)."""
        self._q.put(("call", fn))

    # lifecycle — the daemon's main thread
    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="holon-kernel-writer",
                                        daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 120.0) -> None:
        """Flush the queue, then stop the thread. Items already queued are honoured
        before the sentinel is read (FIFO); `timeout` bounds the wait for a finish
        still running its checks and judge."""
        self._q.put(self._STOP)
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        if self._kernel is not None:
            try:
                self._kernel.close()
            except Exception:
                pass
            self._kernel = None

    # the consumer
    def _home(self):
        if self._home_obj is None:
            from holon.core.paths import Home
            self._home_obj = self.home if isinstance(self.home, Home) else Home(self.home)
        return self._home_obj

    def _ensure_kernel(self):
        if self._kernel is None:
            if self._factory is not None:
                self._kernel = self._factory()
            else:
                from holon.execution.service import Kernel
                self._kernel = Kernel(self._home(), actor=self.actor or "kernel", readonly=False)
        return self._kernel

    def stats(self) -> dict:
        """Queue depth and flush latency for `runtime/state.json` / `supervisor status`."""
        lat = sorted(self._latencies)

        def _pct(p: float) -> float | None:
            if not lat:
                return None
            return round(lat[min(len(lat) - 1, int(len(lat) * p))], 1)

        return {"queue_depth": self._q.qsize(), "processed": self.processed,
                "errors": self.errors, "flush_p50_ms": _pct(0.50),
                "flush_p95_ms": _pct(0.95), "flush_max_ms": round(self._lat_max_ms, 1) or None}

    def _loop(self) -> None:
        while True:
            item = self._q.get()
            if item is self._STOP:
                return
            kind = item[0]
            _t0 = time.monotonic()
            try:
                k = self._ensure_kernel()
                if kind == "heartbeat":
                    k.work.heartbeat(item[1])
                elif kind == "finish":
                    self._finish(k, item[1], item[2], item[3], item[4], item[5])
                elif kind == "call":
                    item[1](k)
                else:
                    raise ValueError(f"unknown kernel work {kind!r}")
                self.processed += 1
            except Exception as e:
                self.errors += 1
                self._log(f"kernel writer {kind} {item[1:]} failed: {e}")
            finally:
                ms = (time.monotonic() - _t0) * 1000.0
                with self._stats_lock:
                    self._latencies.append(ms)
                    self._lat_max_ms = max(self._lat_max_ms, ms)

    @staticmethod
    def _finish(k, run_id: str, exit_code: int,
                dispatch_id: str | None, schedule_id: str | None,
                output: dict | None = None) -> None:
        """Close a finished body and write the ledger rows the detached dispatch
        child wrote: the schedule's outcome, and `crashed` if the finish raises.

        A body that submitted itself already (pull-in-push) has nothing to finish —
        `run_driver` returns early on the same check — so a non-running run is a
        success, not a crash.
        """
        from holon.execution.work import TransitionError
        try:
            if k.work.get_run(run_id)["status"] == "running":
                k.finish_run(run_id, exit_code, driver_output=output)
        except TransitionError as e:
            if "nothing to finish" in str(e):
                pass
            else:
                KernelWriter._finish_crashed(k, dispatch_id, schedule_id, e)
                raise
        except Exception as e:
            KernelWriter._finish_crashed(k, dispatch_id, schedule_id, e)
            raise
        if schedule_id:
            k.schedules.record_outcome(schedule_id, True)

    @staticmethod
    def _finish_crashed(k, dispatch_id: str | None, schedule_id: str | None, e: Exception) -> None:
        if dispatch_id:
            k.record_dispatch(dispatch_id, "crashed", f"{type(e).__name__}: {e}")
        if schedule_id:
            k.schedules.record_outcome(schedule_id, False)

    def _log(self, line: str) -> None:
        if self._on_error is not None:
            try:
                self._on_error(line)
                return
            except Exception:
                pass
        try:
            from holon.execution import runtime_log
            stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            runtime_log.append(self._home(), "dispatch.log", f"{stamp} {line}\n")
        except Exception:
            pass


# ── the supervisor ─────────────────────────────────────────────────────────────
class Supervisor:
    """The long-lived daemon. It owns a `ChildManager` (the background services) and
    a `WorkerPool` (the dispatch runners), stamps the liveness clock each pass, and
    reloads the children on a clean code-digest change.

    `tick_fn` is the kernel's own sweep (`Kernel.tick`), called once per `tick_every_s`
    to fire due schedules and recover dead runs -- the work the oneshot
    `holon-tick.service` used to do every two minutes, now done inside the daemon.

    The run loop is `run(max_seconds=...)`, which returns a summary dict; tests drive
    it for a bounded number of seconds and assert on the captured events.
    """

    def __init__(self, home: str | Path, *, child_manager: ChildManager,
                 pool: WorkerPool | None = None, tick_fn: Callable[[], dict] | None = None,
                 dispatch_fn: Callable[[], list] | None = None,
                 code_root: str | Path | None = None, tick_every_s: float = 120.0,
                 drain_timeout_s: float = 30.0, drift_check_s: float = 10.0,
                 watchdog_every_s: float = 0.0, state_fn: Callable[[], dict] | None = None,
                 tick_extras: Callable[[], dict] | None = None,
                 control_plane_fn: Callable[[], dict] | None = None,
                 reexec: Callable[[], None] | None = None):
        self.home = Path(home)
        self.cm = child_manager
        self.pool = pool or WorkerPool()
        self.tick_fn = tick_fn
        self.dispatch_fn = dispatch_fn
        self.control_plane_fn = control_plane_fn
        self.code_root = str(code_root) if code_root else str(self.home)
        self.tick_every_s = tick_every_s
        self.drain_timeout_s = drain_timeout_s
        self.drift_check_s = drift_check_s
        self.watchdog_every_s = watchdog_every_s
        self.digest = code_digest(self.code_root)
        self.events: list[dict] = []
        self.dispatched: list[RunOutcome] = []
        self._stop = threading.Event()
        self._last_tick = 0.0
        self._last_drift = 0.0
        self.reloads = 0
        self._shutdown_deadline: float | None = None
        self._run_finished = False
        # `state_fn` contributes daemon-local counters the snapshot cannot see from a
        # second process (the KernelWriter's queue/flush latency) — `supervisor status`
        # merges it with the on-disk half in `runtime_log.saturation`.
        self.state_fn = state_fn
        self._last_state = 0.0
        # `tick_extras` contributes the tick's own telemetry (phases, per-loop timings)
        # to the `tick` record `run()` emits — the kernel knows what it measured, the
        # supervisor only knows how long `tick_fn` took.
        self.tick_extras = tick_extras
        # `reexec` performs the clean-drift self-reload (os.execv in production, a
        # recorded hook in tests). None disables self-reload: children still cycle.
        self.reexec = reexec

    def request_stop(self) -> None:
        self._stop.set()

    def _stamp_clock(self) -> None:
        """The liveness stamp the out-of-tick watchdog reads (`.clock/last_tick`)."""
        try:
            clock = self.home / ".clock"
            clock.mkdir(exist_ok=True)
            (clock / "last_tick").write_text(str(int(datetime.now(timezone.utc).timestamp())))
        except OSError:
            pass

    def _remaining_s(self) -> float:
        """Seconds left in the shutdown budget. During normal operation (no deadline
        armed, e.g. a drift reload's drain) this is the full `drain_timeout_s`."""
        if self._shutdown_deadline is None:
            return self.drain_timeout_s
        return max(0.0, self._shutdown_deadline - time.monotonic())

    def shutdown_remaining_s(self) -> float:
        """What is left of the ONE shutdown budget after `run()`'s own drain — the
        caller's `KernelWriter.stop` gets this and nothing more, so drain + children +
        writer flush can never sum past `drain_timeout_s` and past the unit's
        `TimeoutStopSec`. Measured live 2026-12-07: the three stages were each bounded
        separately (30 + 30 + 120 = 180 s) and `holon.service` ate SIGKILL at 90 s."""
        return self._remaining_s()

    def _drain_active(self) -> None:
        """Stop accepting new runs and drain the pool within the remaining budget."""
        notify_status("draining")
        self.pool.drain(timeout=self._remaining_s())

    def _watchdog_loop(self) -> None:
        """Answer systemd's watchdog on its own thread.

        The pings must not ride the main loop: a `tick_fn` sweep can legitimately
        run longer than `WatchdogSec`, and a ping queued behind it reads as a dead
        daemon (the shipped unit was SIGABRT'd every window on a healthy tick).
        Work progress is the N-1 `holon-watchdog` timer's job (`.clock/last_tick`),
        not this one's -- this ping proves the daemon's notify path is alive.
        """
        notify_watchdog()
        while not self._stop.wait(self.watchdog_every_s):
            notify_watchdog()

    def run(self, max_seconds: float | None = None) -> dict:
        """The supervision loop. Runs until `request_stop()` (SIGTERM/SIGINT) or, when
        `max_seconds` is set, that long -- the bounded form the tests drive."""
        started = self.cm.start_all()
        self._shutdown_deadline = None
        self._run_finished = False
        self.events.append({"event": "started_children", "children": started})
        # No liveness stamp here: `.clock/last_tick` means "a tick COMPLETED", and none has —
        # stamping at boot is the same lie the pre-sweep stamp told (observability phase 1).
        self._last_tick = time.monotonic()
        notify_ready()
        notify_status(f"supervising {len(self.cm.children)} children")
        if self.watchdog_every_s:
            threading.Thread(target=self._watchdog_loop,
                             name="holon-watchdog-ping", daemon=True).start()
        deadline = (time.monotonic() + max_seconds) if max_seconds else None
        try:
            while not self._stop.is_set():
                now = time.monotonic()
                for ev in self.cm.poll():
                    self.events.append(ev)
                if self.tick_fn is not None and now - self._last_tick >= self.tick_every_s:
                    self._last_tick = now
                    # TRUTHFUL HEARTBEAT: the liveness stamp moves only after `tick_fn`
                    # returns — stamping BEFORE it is what let a tick that died mid-sweep
                    # read as alive (`.clock/tick_state.json` records the same split inside
                    # the kernel; this covers a `tick_fn` that is not `Kernel.tick`).
                    try:
                        _t0 = time.monotonic()
                        self.tick_fn()
                        self._stamp_clock()
                        try:
                            from holon.execution import runtime_log
                            fields: dict = {"ok": True,
                                            "duration_ms": round((time.monotonic() - _t0) * 1000, 1)}
                            if self.tick_extras is not None:
                                try:
                                    fields.update(self.tick_extras() or {})
                                except Exception:
                                    pass
                            runtime_log.emit(self.home, "tick", **fields)
                        except Exception:
                            pass
                    except Exception as e:  # a tick fault must not kill the daemon
                        try:
                            from holon.execution import tick_state, runtime_log
                            tick_state.mark_failed(self.home, e)
                            runtime_log.emit(self.home, "tick", ok=False, error=str(e)[:300])
                        except Exception:
                            pass
                        self.events.append({"event": "tick_fault", "error": str(e)})
                    # Opt-in Phase 7 control-plane cycle (only when explicitly wired).
                    if self.control_plane_fn is not None:
                        try:
                            cp_out = self.control_plane_fn()
                            self.events.append({"event": "control_plane", "summary": cp_out})
                        except Exception as e:
                            self.events.append({"event": "control_plane_fault", "error": str(e)})
                    # claim + prepare ready dispatches and run them through the pool
                    if self.dispatch_fn is not None:
                        try:
                            for prepared in self.dispatch_fn():
                                fut = self.pool.submit(
                                    prepared, dept=prepared.get("dept"),
                                    heartbeat=prepared.get("heartbeat"))
                                fut.add_done_callback(self._record_dispatch)
                        except Exception as e:
                            self.events.append({"event": "dispatch_fault", "error": str(e)})
                if self.drift_check_s and now - self._last_drift >= self.drift_check_s:
                    self._last_drift = now
                    self._maybe_reload()
                if now - self._last_state >= 5.0:
                    self._last_state = now
                    self._write_state()
                if deadline is not None and now >= deadline:
                    break
                self._stop.wait(0.2)
        finally:
            self._stop.set()
            # ONE budget for the whole shutdown: the pool drain and the children's
            # SIGTERM grace share `drain_timeout_s`, and the caller's writer flush
            # gets only what is left (`shutdown_remaining_s`). Before this the three
            # stages were bounded separately and could sum to 180 s against a 90 s
            # `TimeoutStopSec` -- the live SIGKILL of 2026-12-07.
            self._shutdown_deadline = time.monotonic() + self.drain_timeout_s
            self._drain_active()
            self.cm.stop_all(grace_s=self._remaining_s())
            self.pool.shutdown(wait=False)
            self._checkpoint_wal()
            notify_stopping()
            self._run_finished = True
        return {"children": list(self.cm.children), "events": self.events,
                "reloads": self.reloads, "dispatched": len(self.dispatched),
                "broken": [n for n, c in self.cm.children.items() if c.broken]}

    def _write_state(self) -> None:
        """Refresh `execution/runtime/state.json`: pool + writer counters (daemon-local)
        merged with the on-disk half (DB/WAL sizes, contention, tick phases) that a second
        process can also read. Best-effort — a snapshot must never fault the loop."""
        try:
            from holon.execution import runtime_log
            extra: dict = {"pool": self.pool.stats()}
            if self.state_fn is not None:
                try:
                    got = self.state_fn() or {}
                    extra.update(got)
                except Exception:
                    pass
            runtime_log.write_state(self.home, runtime_log.saturation(self.home, extra=extra))
        except Exception:
            pass

    def _record_dispatch(self, fut: "_futures.Future") -> None:
        """A pool worker finished: capture its outcome (the run's exit is recorded)."""
        try:
            self.dispatched.append(fut.result())
        except Exception as e:
            self.events.append({"event": "dispatch_worker_fault", "error": str(e)})

    def _maybe_reload(self) -> None:
        new = code_digest(self.code_root)
        if new == self.digest:
            return
        # only reload onto a CLEAN tree: an untested edit must not go live by reload
        if not new.endswith(":clean"):
            self.events.append({"event": "drift_deferred", "digest": new})
            return
        self.events.append({"event": "drift_reload", "from": self.digest, "to": new})
        self.digest = new
        self.reloads += 1
        self._drain_active()
        if self.reexec is not None:
            # SELF-RELOAD, not just child reload: restarting the children left the
            # daemon's OWN `tick_fn`/`Kernel` on the old code until an external
            # `systemctl restart` — the drift the digest watcher existed to close.
            # Order matters: drain the pool, stop the children cleanly, checkpoint
            # the WAL, THEN re-exec. `os.execv` never returns in production (systemd
            # `Restart=` brings the new image up); a test hook returns, and the stop
            # event lets `run()` exit through its normal finally instead of looping
            # on a drained pool.
            self.events.append({"event": "drift_self_reload"})
            self._shutdown_deadline = time.monotonic() + self.drain_timeout_s
            self.cm.stop_all(grace_s=self._remaining_s())
            self.pool.shutdown(wait=False)
            self._checkpoint_wal()
            notify_stopping()
            try:
                self.reexec()
            finally:
                self._stop.set()
            return
        for name in list(self.cm.children):
            child = self.cm.children[name]
            child.broken = False
            child.consecutive_crashes = 0
            child.backoff_until = 0.0
            if child.alive and child.proc is not None:
                try:
                    os.killpg(os.getpgid(child.proc.pid), signal.SIGTERM)
                except (OSError, ProcessLookupError):
                    pass
            child.proc = None
        self.cm.start_all()
        # No stamp on reload either: children restarting is not a completed tick.

    def _checkpoint_wal(self) -> None:
        """Checkpoint the work.db WAL back into the main file on shutdown."""
        try:
            from holon.core import db as _db
            conn = _db.connect(self.home / "execution" / "runtime" / "work.db")
            try:
                _db.wal_checkpoint(conn)
            finally:
                _db.close(conn)
        except Exception:
            pass


def install_signal_handlers(sup: Supervisor, hard_stop_s: float = 75.0) -> None:
    """Route `SIGTERM`/`SIGINT` to a clean `request_stop()` (the graceful drain).

    `hard_stop_s` arms a last-resort escape: the signal handler can only set the stop
    event, and a `tick_fn` sweep already running cannot be interrupted -- so a stop
    requested mid-tick used to wait out the whole sweep and then the whole drain,
    blowing `TimeoutStopSec` into a SIGKILL (measured live 2026-12-07). The daemon
    timer exits the process if `run()` has not finished `hard_stop_s` after the
    signal; the WAL makes an abrupt exit durable, and `sup._run_finished` keeps a
    stray timer in a test process from killing it after a clean stop.
    """
    def _handler(signum, frame):
        sup.request_stop()
        if hard_stop_s and hard_stop_s > 0:
            def _hard():
                if not sup._run_finished:
                    os._exit(0)
            t = threading.Timer(hard_stop_s, _hard)
            t.daemon = True
            t.start()
    signal.signal(signal.SIGTERM, _handler)
    signal.signal(signal.SIGINT, _handler)
