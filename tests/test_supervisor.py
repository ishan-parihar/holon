"""Phase 3 Task 1: the single-daemon `holon supervisor` core.

Zero-mock, real processes and real sockets throughout (TMPDIR is a writable scratch):

    sd_notify         a real AF_UNIX datagram listener receives READY / WATCHDOG /
                      STATUS / STOPPING; with no NOTIFY_SOCKET it is a clean no-op.
    ChildManager      a real child that exits is captured, restarted with backoff,
                      and after the threshold the breaker opens (no infinite spin).
    drift reload      a real code-root git digest change on a CLEAN tree reloads the
                      children; a DIRTY tree defers.
    graceful shutdown a real SIGTERM to the supervisor drains the pool and stops the
                      children within the bounded timeout.
"""

import concurrent.futures as futures
import json
import os
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from holon.core.db import write_txn
from holon.execution import supervisor as S
from tests.helpers import KernelCase


class SdNotify(unittest.TestCase):
    def test_ready_reaches_a_real_listener(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "notify.sock")
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        srv.bind(path)
        srv.settimeout(2.0)
        os.environ["NOTIFY_SOCKET"] = path
        try:
            S.notify_ready()
            data, _ = srv.recvfrom(4096)
            self.assertEqual(data, b"READY=1")
        finally:
            os.environ.pop("NOTIFY_SOCKET", None)
            srv.close()

    def test_all_states_serialize(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "n.sock")
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        srv.bind(path)
        srv.settimeout(2.0)
        os.environ["NOTIFY_SOCKET"] = path
        got = []
        try:
            for fn, want in ((S.notify_watchdog, b"WATCHDOG=1"),
                             (S.notify_stopping, b"STOPPING=1")):
                fn()
                got.append(srv.recvfrom(4096)[0])
            S.notify_status("draining")
            got.append(srv.recvfrom(4096)[0])
        finally:
            os.environ.pop("NOTIFY_SOCKET", None)
            srv.close()
        self.assertEqual(got, [b"WATCHDOG=1", b"STOPPING=1", b"STATUS=draining"])

    def test_no_socket_is_a_clean_noop(self):
        os.environ.pop("NOTIFY_SOCKET", None)
        self.assertFalse(S.sd_notify("READY=1"))   # must not raise


def _py(code: str) -> list[str]:
    import sys
    return [sys.executable, "-c", code]


class ChildManagerLifecycle(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.cm = S.ChildManager(self.home, backoff_base=0.05, backoff_max=0.2,
                                 breaker_threshold=3, breaker_window_s=100.0)

    def _drive(self, seconds: float):
        """Poll the manager for `seconds`, collecting events."""
        end = time.monotonic() + seconds
        events = []
        while time.monotonic() < end:
            events += self.cm.poll()
            time.sleep(0.02)
        return events

    def test_a_child_that_exits_is_captured_and_restarted(self):
        # a child that exits immediately: captured, restarted with backoff
        self.cm.add(S.ChildSpec(name="flapper", argv=_py("import sys; sys.exit(7)")))
        self.cm.start_all()
        events = self._drive(0.5)
        child = self.cm.children["flapper"]
        self.assertIn("exited", [e["event"] for e in events], events)
        self.assertEqual(child.last_exit, 7)
        self.assertGreaterEqual(child.restarts, 1, "a dead child must be restarted")

    def test_the_circuit_breaker_opens_after_the_threshold(self):
        self.cm.add(S.ChildSpec(name="storm", argv=_py("import sys; sys.exit(1)")))
        self.cm.start_all()
        events = self._drive(2.0)
        child = self.cm.children["storm"]
        self.assertTrue(child.broken, "a crash-loop past the threshold must trip the breaker")
        self.assertIn("breaker_open", [e["event"] for e in events], events)
        # once broken, no further restarts
        restarts = child.restarts
        self._drive(0.3)
        self.assertEqual(child.restarts, restarts, "a broken child is not restarted again")

    def test_a_healthy_child_is_left_alone(self):
        self.cm.add(S.ChildSpec(name="steady", argv=_py("import time; time.sleep(30)")))
        self.cm.start_all()
        events = self._drive(0.3)
        child = self.cm.children["steady"]
        self.assertTrue(child.alive)
        self.assertEqual(child.restarts, 0)
        self.assertFalse(child.broken)
        self.cm.stop_all(grace_s=2.0)
        self.assertFalse(child.alive, "stop_all must end a healthy child")

    def test_restart_ends_the_old_child_and_the_next_poll_brings_a_new_one(self):
        self.cm.add(S.ChildSpec(name="svc", argv=_py("import time; time.sleep(30)")))
        self.cm.start_all()
        child = self.cm.children["svc"]
        old_pid = child.proc.pid
        self.assertTrue(child.alive)
        self.assertTrue(self.cm.restart("svc"))
        self.assertIsNone(child.proc, "a heal restart is not a crash: poll must not count one")
        self._drive(0.5)
        self.assertTrue(child.alive)
        self.assertNotEqual(child.proc.pid, old_pid)
        self.assertFalse(child.broken)
        self.assertFalse(self.cm.restart("nonexistent"))
        self.cm.stop_all(grace_s=2.0)

    def test_a_failed_health_probe_marks_the_child_unhealthy(self):
        self.cm.add(S.ChildSpec(name="wedged", argv=_py("import time; time.sleep(30)"),
                                health=lambda c: False))
        self.cm.start_all()
        events = self._drive(0.3)
        self.assertIn("unhealthy", [e["event"] for e in events], events)
        self.cm.stop_all(grace_s=2.0)


class DriftReload(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.code = Path(tempfile.mkdtemp())
        # a real git tree so code_digest reads a commit + dirty state
        import subprocess
        (self.code / "seed.txt").write_text("seed")
        for cmd in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"],
                    ["git", "config", "user.name", "t"], ["git", "add", "-A"],
                    ["git", "commit", "-qm", "init"]):
            subprocess.run(cmd, cwd=str(self.code), capture_output=True)

    def test_a_clean_digest_change_reloads(self):
        cm = S.ChildManager(self.home)
        cm.add(S.ChildSpec(name="svc", argv=_py("import time; time.sleep(30)")))
        sup = S.Supervisor(self.home, child_manager=cm, code_root=self.code,
                           drift_check_s=0.0, tick_every_s=999)
        sup._maybe_reload()  # no change yet
        self.assertEqual(sup.reloads, 0)
        # commit a change -> clean digest moves
        import subprocess
        (self.code / "f.txt").write_text("x")
        for cmd in (["git", "add", "-A"], ["git", "commit", "-qm", "c2"]):
            subprocess.run(cmd, cwd=str(self.code), capture_output=True)
        sup._maybe_reload()
        self.assertEqual(sup.reloads, 1, "a clean digest change must reload")
        self.assertIn("drift_reload", [e["event"] for e in sup.events], sup.events)

    def test_a_dirty_tree_defers_the_reload(self):
        cm = S.ChildManager(self.home)
        sup = S.Supervisor(self.home, child_manager=cm, code_root=self.code, drift_check_s=0.0)
        # modify a TRACKED file so the tree is dirty (an untracked file is ignored by the digest)
        (self.code / "seed.txt").write_text("uncommitted change")
        before = sup.digest
        sup._maybe_reload()
        self.assertEqual(sup.reloads, 0, "a dirty tree must not reload")
        self.assertEqual(sup.digest, before)
        self.assertIn("drift_deferred", [e["event"] for e in sup.events], sup.events)


class GracefulShutdown(unittest.TestCase):
    def test_sigterm_drains_and_stops_within_the_timeout(self):
        self.home = Path(tempfile.mkdtemp())
        cm = S.ChildManager(self.home)
        cm.add(S.ChildSpec(name="svc", argv=_py("import time; time.sleep(30)")))
        pool = S.WorkerPool(max_workers=2)
        sup = S.Supervisor(self.home, child_manager=cm, pool=pool, tick_every_s=999,
                           drift_check_s=0.0, drain_timeout_s=2.0)
        S.install_signal_handlers(sup)
        # run in a thread, then deliver a real SIGTERM to this process
        result = {}
        t = threading.Thread(target=lambda: result.update(sup.run(max_seconds=30)))
        t.start()
        time.sleep(0.4)
        self.assertTrue(cm.children["svc"].alive, "the child should be up before shutdown")
        os.kill(os.getpid(), 15)  # SIGTERM -> request_stop -> graceful drain
        t.join(timeout=6.0)
        self.assertFalse(t.is_alive(), "the supervisor must exit after SIGTERM")
        self.assertFalse(cm.children["svc"].alive, "the child must be stopped on shutdown")

    def test_the_whole_shutdown_shares_one_drain_budget(self):
        """pool drain + child SIGTERM grace + writer flush cannot sum past
        `drain_timeout_s` -- before the shared deadline they were bounded
        separately (30 + 30 + 120 = 180 s) and `holon.service` ate SIGKILL at the
        unit's 90 s `TimeoutStopSec` (measured live 2026-12-07)."""
        self.home = Path(tempfile.mkdtemp())
        cm = S.ChildManager(self.home)
        # a child that IGNORES SIGTERM: only the grace expiry + SIGKILL ends it,
        # so the stop_all stage really does consume its share of the budget
        cm.add(S.ChildSpec(name="stubborn", argv=_py(
            "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(30)")))
        sup = S.Supervisor(self.home, child_manager=cm, tick_every_s=999,
                           drift_check_s=0.0, drain_timeout_s=1.5)
        result = {}
        t = threading.Thread(target=lambda: result.update(sup.run(max_seconds=30)))
        t.start()
        time.sleep(0.4)
        t0 = time.time()
        sup.request_stop()
        t.join(timeout=8.0)
        elapsed = time.time() - t0
        self.assertFalse(t.is_alive(), "shutdown must finish inside the shared budget")
        self.assertLess(elapsed, 4.0,
                        f"drain+stop took {elapsed:.1f}s; the budget is 1.5s shared, not per-stage")
        self.assertFalse(cm.children["stubborn"].alive, "SIGKILL must end the stubborn child")
        self.assertLessEqual(sup.shutdown_remaining_s(), 1.5)

    def test_stopping_status_is_emitted(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "n.sock")
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        srv.bind(path)
        srv.settimeout(3.0)
        os.environ["NOTIFY_SOCKET"] = path
        self.home = Path(tempfile.mkdtemp())
        cm = S.ChildManager(self.home)
        sup = S.Supervisor(self.home, child_manager=cm, tick_every_s=999, drift_check_s=0.0)
        states = []
        try:
            t = threading.Thread(target=lambda: sup.run(max_seconds=30))
            t.start()
            time.sleep(0.3)
            sup.request_stop()
            t.join(timeout=5.0)
            while True:
                try:
                    states.append(srv.recvfrom(4096)[0])
                except socket.timeout:
                    break
        finally:
            os.environ.pop("NOTIFY_SOCKET", None)
            srv.close()
        self.assertIn(b"READY=1", states, states)
        self.assertIn(b"STOPPING=1", states, states)


class WatchdogThread(unittest.TestCase):
    """The systemd `WATCHDOG=1` ping rides its own thread: a `tick_fn` sweep that
    runs longer than `WatchdogSec` must not read as a dead daemon (the in-loop
    ping used to queue behind the tick and the unit was killed every window)."""

    def test_pings_continue_while_a_tick_blocks(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "n.sock")
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        srv.bind(path)
        srv.settimeout(0.5)
        os.environ["NOTIFY_SOCKET"] = path
        home = Path(tempfile.mkdtemp())
        cm = S.ChildManager(home)
        sup = S.Supervisor(home, child_manager=cm, tick_every_s=0.3,
                           watchdog_every_s=0.2,
                           tick_fn=lambda: time.sleep(1.2))
        states = []
        try:
            t = threading.Thread(target=lambda: sup.run(max_seconds=30))
            t.start()
            time.sleep(0.4)
            sup.request_stop()
            t.join(timeout=10.0)
            while True:
                try:
                    states.append(srv.recvfrom(4096)[0])
                except socket.timeout:
                    break
        finally:
            os.environ.pop("NOTIFY_SOCKET", None)
            srv.close()
        self.assertGreaterEqual(states.count(b"WATCHDOG=1"), 2, states)


class KernelWriterRouting(unittest.TestCase):
    """The writer's contract: producers only enqueue; the consumer applies each item
    on its OWN thread against its OWN kernel — the pool threads must never touch the
    daemon kernel's sqlite connections (same-thread rule; measured live as every
    pool finish crashing and the runs being reaped as dispatch crashes)."""

    def _writer(self, factory=None):
        errors = []
        return S.KernelWriter(tempfile.mkdtemp(), kernel_factory=factory,
                              on_error=errors.append), errors

    @staticmethod
    def _stub_kernel(calls):
        class _W:
            def heartbeat(self, rid):
                calls.append(("heartbeat", rid, threading.get_ident()))

            def get_run(self, rid):
                return {"status": "running"}

        class _K:
            work = _W()

            def finish_run(self, rid, code, driver_output=None):
                calls.append(("finish", rid, code, threading.get_ident()))

            def close(self):
                calls.append(("close",))
        return _K()

    def _wait_for(self, pred, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if pred():
                return True
            time.sleep(0.02)
        return False

    def test_items_run_on_the_writer_thread_and_stop_flushes_and_closes(self):
        calls = []
        w, errors = self._writer(lambda: self._stub_kernel(calls))
        main_ident = threading.get_ident()
        w.start()
        try:
            w.heartbeat("run_1")
            w.finish("run_1", 0)
            self.assertTrue(self._wait_for(lambda: len(calls) >= 2))
        finally:
            w.stop()
        self.assertEqual(errors, [])
        self.assertEqual(w.processed, 2)
        self.assertEqual(w.errors, 0)
        hb, fin = calls[0], calls[1]
        self.assertEqual(hb[:2], ("heartbeat", "run_1"))
        self.assertEqual(fin[:3], ("finish", "run_1", 0))
        self.assertNotEqual(hb[-1], main_ident)
        self.assertNotEqual(fin[-1], main_ident)
        self.assertIn(("close",), calls)

    def test_a_failing_item_is_logged_and_the_writer_survives(self):
        calls = []

        class _W:
            def heartbeat(self, rid):
                calls.append(rid)
                if rid == "bad":
                    raise RuntimeError("boom")

        class _K:
            work = _W()

            def finish_run(self, rid, code):
                pass

            def close(self):
                pass

        kernel = _K()
        w, errors = self._writer(lambda: kernel)
        w.start()
        try:
            w.heartbeat("bad")
            w.heartbeat("good")
            self.assertTrue(self._wait_for(lambda: w.processed >= 1))
        finally:
            w.stop()
        self.assertEqual(w.errors, 1)
        self.assertEqual(w.processed, 1)
        self.assertEqual(calls, ["bad", "good"])
        self.assertTrue(any("boom" in e for e in errors))


class KernelWriterLive(KernelCase):
    """Against a real kernel on a real home: the writer's own connections do the work
    the pool threads cannot — a lease renewal lands, and a finish closes the run."""

    def test_a_heartbeat_lands_and_a_finish_closes_the_run(self):
        work = self.add(dept="eng")
        claimed = self.k.claim("plan", self.hod, task_id=work["id"])
        run_id = claimed.run["id"]
        errors = []
        w = S.KernelWriter(self.home, actor=self.k.actor, on_error=errors.append)
        w.start()
        try:
            before = self.k.work.get_run(run_id)["heartbeat_at"]
            w.heartbeat(run_id)
            deadline = time.time() + 10
            while time.time() < deadline:
                if self.k.work.get_run(run_id)["heartbeat_at"] != before:
                    break
                time.sleep(0.05)
            self.assertNotEqual(self.k.work.get_run(run_id)["heartbeat_at"], before)
            w.finish(run_id, 0)
            deadline = time.time() + 10
            while time.time() < deadline:
                if self.k.work.get_run(run_id)["status"] != "running":
                    break
                time.sleep(0.05)
            self.assertNotEqual(self.k.work.get_run(run_id)["status"], "running")
        finally:
            w.stop()
        self.assertEqual(errors, [])


class PoolDispatchLedger(KernelCase):
    """The pool path writes the same dispatch ledger the detached `holon dispatch`
    child did. Measured live on the single-daemon cutover: the spawn override never
    called `record_dispatch`, so every pool dispatch sat `finished_at IS NULL` until
    the reaper closed it `crashed` ("never claimed a run") — 50 `dispatch.crashed`
    findings for runs that had in fact succeeded."""

    @staticmethod
    def _pool(result=None, exc=None):
        class _Pool:
            def submit(self, prepared, *, dept=None, heartbeat=None):
                if result is not None:
                    rp = Path(prepared["result_path"])
                    rp.parent.mkdir(parents=True, exist_ok=True)
                    rp.write_text(json.dumps(result))
                fut = futures.Future()
                if exc is not None:
                    fut.set_exception(exc)
                else:
                    fut.set_result(S.RunOutcome(run=prepared["run"], exit_code=0,
                                                 timed_out=False, pid=0,
                                                 started_at=time.time(),
                                                 finished_at=time.time()))
                return fut
        return _Pool()

    def _fire(self, employee_id, stage, schedule_id, pool):
        from holon.cli.supervisor import _make_spawn_override
        errors = []
        writer = S.KernelWriter(self.home, actor=self.k.actor, on_error=errors.append)
        writer.start()
        self.addCleanup(writer.stop)
        override = _make_spawn_override(self.k, pool, writer)
        did = self.k.begin_dispatch(schedule_id, employee_id, stage)
        override(employee_id, stage, schedule_id, did)
        return did, errors

    def _row(self, did):
        return dict(self.k.wconn.execute(
            "SELECT outcome, why, run_id, finished_at FROM dispatches WHERE id=?",
            (did,)).fetchone())

    def _streak(self, sid):
        return self.k.wconn.execute(
            "SELECT failure_streak FROM schedules WHERE id=?", (sid,)).fetchone()[0]

    def _wait(self, pred, timeout=15.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if pred():
                return True
            time.sleep(0.05)
        return False

    def test_a_claimed_dispatch_is_a_dispatched_row_carrying_its_run(self):
        self.add(dept="eng")
        sid = self.k.schedules.add("wake", "*/15 * * * *",
                                   employee_id=self.hod, stage="plan")["id"]
        with write_txn(self.k.wconn):
            self.k.wconn.execute("UPDATE schedules SET failure_streak=5 WHERE id=?", (sid,))
        did, errors = self._fire(self.hod, "plan", sid, self._pool(result=self.plan_env()))
        row = self._row(did)
        self.assertEqual(row["outcome"], "dispatched")
        self.assertIsNotNone(row["run_id"])
        self.assertIsNotNone(row["finished_at"])
        run_id = row["run_id"]
        self.assertTrue(self._wait(
            lambda: self.k.work.get_run(run_id)["status"] != "running"))
        # the schedule's outcome is written by the finish: a clean submit resets
        # the streak the way the detached child's `record_outcome(True)` did
        self.assertTrue(self._wait(lambda: self._streak(sid) == 0))
        self.assertEqual(errors, [])

    def test_a_refusal_is_a_refused_row_with_its_reason(self):
        sid = self.k.schedules.add("wake", "*/15 * * * *",
                                   employee_id=self.dev1, stage="execute")["id"]
        did, errors = self._fire(self.dev1, "execute", sid, self._pool())
        row = self._row(did)
        self.assertEqual(row["outcome"], "refused")
        self.assertIsNone(row["run_id"])
        self.assertTrue(row["why"])
        self.assertEqual(self._streak(sid), 0)
        self.assertEqual(errors, [])

    def test_a_refused_wake_backs_off_and_a_dispatched_one_restores(self):
        # The pool override is the production dispatch path: `holon tick` under the
        # supervisor never reaches `cmd_dispatch`, so the cadence lever has to live here
        # or every refused wake keeps polling at its authored cron forever. Measured live
        # 2026-12-09: 87 wakes, ~2.7k refused dispatches/day, backoff column untouched.
        sid = self.k.schedules.add("wake", "*/15 * * * *",
                                   employee_id=self.dev1, stage="execute")["id"]
        did, _ = self._fire(self.dev1, "execute", sid, self._pool())
        self.assertEqual(self._row(did)["outcome"], "refused")
        self.assertEqual(self.k.schedules.get(sid)["backoff"], 1)
        did2, _ = self._fire(self.dev1, "execute", sid, self._pool())
        self.assertEqual(self.k.schedules.get(sid)["backoff"], 2)
        # a wake that claims work earns its authored cron back
        self.add(dept="eng")
        sid2 = self.k.schedules.add("wake", "*/15 * * * *",
                                    employee_id=self.hod, stage="plan")["id"]
        self.k.schedules.set_backoff(sid2, 3)
        did3, _ = self._fire(self.hod, "plan", sid2, self._pool(result=self.plan_env()))
        self.assertEqual(self._row(did3)["outcome"], "dispatched")
        self.assertEqual(self.k.schedules.get(sid2)["backoff"], 0)

    def test_a_pool_fault_crashes_the_dispatch_and_the_schedule(self):
        self.add(dept="eng")
        sid = self.k.schedules.add("wake", "*/15 * * * *",
                                   employee_id=self.hod, stage="plan")["id"]
        did, errors = self._fire(self.hod, "plan", sid,
                                 self._pool(exc=RuntimeError("body died")))
        self.assertTrue(self._wait(lambda: self._row(did)["outcome"] == "crashed"))
        row = self._row(did)
        self.assertIn("RuntimeError", row["why"])
        self.assertTrue(self._wait(lambda: self._streak(sid) == 1))


class ArmedWatchdog(unittest.TestCase):
    """`holon.service` ships `WatchdogSec`, so systemd exports `WATCHDOG_USEC` and
    kills the daemon without a `WATCHDOG=1` inside the window. A configured
    `watchdog_every_s` of 0 must not leave an armed watchdog unanswered: the
    daemon pings at a quarter of the armed period instead."""

    def test_unset_or_invalid_means_off(self):
        from holon.cli.supervisor import _armed_watchdog_s
        os.environ.pop("WATCHDOG_USEC", None)
        self.assertEqual(_armed_watchdog_s(), 0.0)
        os.environ["WATCHDOG_USEC"] = "not-a-number"
        try:
            self.assertEqual(_armed_watchdog_s(), 0.0)
        finally:
            os.environ.pop("WATCHDOG_USEC", None)

    def test_armed_window_pings_at_a_quarter_period(self):
        from holon.cli.supervisor import _armed_watchdog_s
        os.environ["WATCHDOG_USEC"] = str(120 * 1_000_000)  # WatchdogSec=120
        try:
            self.assertEqual(_armed_watchdog_s(), 30.0)
        finally:
            os.environ.pop("WATCHDOG_USEC", None)

class SelfReloadOnCleanDrift(unittest.TestCase):
    """Hardening wave A: children reloading onto new code while the daemon's own
    `tick_fn`/`Kernel` stayed stale was the self-drift hole. On a clean digest change the
    supervisor now drains, checkpoints, and re-execs itself; the `reexec` hook is the
    seam tests use (production arms `os.execve`)."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.code = Path(tempfile.mkdtemp())
        import subprocess
        (self.code / "seed.txt").write_text("seed")
        for cmd in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"],
                    ["git", "config", "user.name", "t"], ["git", "add", "-A"],
                    ["git", "commit", "-qm", "init"]):
            subprocess.run(cmd, cwd=str(self.code), capture_output=True)

    def _commit_change(self):
        import subprocess
        (self.code / "f.txt").write_text("x")
        for cmd in (["git", "add", "-A"], ["git", "commit", "-qm", "c2"]):
            subprocess.run(cmd, cwd=str(self.code), capture_output=True)

    def test_a_clean_drift_calls_reexec_after_the_drain(self):
        cm = S.ChildManager(self.home)
        pool = S.WorkerPool(max_workers=1)
        sup = S.Supervisor(self.home, child_manager=cm, pool=pool, code_root=self.code,
                           drift_check_s=0.0, tick_every_s=999, drain_timeout_s=2.0)
        calls = []
        sup.reexec = lambda: calls.append("reexec")
        self._commit_change()
        sup._maybe_reload()
        self.assertEqual(calls, ["reexec"],
                         "a clean drift must re-exec the daemon itself, not only its children")
        events = [e["event"] for e in sup.events]
        self.assertIn("drift_reload", events)
        self.assertIn("drift_self_reload", events)
        self.assertTrue(sup._stop.is_set(),
                        "after reexec the run loop must exit through its normal finally")

    def test_a_dirty_tree_never_reaches_reexec(self):
        cm = S.ChildManager(self.home)
        sup = S.Supervisor(self.home, child_manager=cm, code_root=self.code,
                           drift_check_s=0.0, tick_every_s=999)
        calls = []
        sup.reexec = lambda: calls.append("reexec")
        (self.code / "seed.txt").write_text("uncommitted")
        sup._maybe_reload()
        self.assertEqual(calls, [])
        self.assertFalse(sup._stop.is_set())

    def test_a_stop_already_requested_never_reaches_reexec(self):
        """Live 2026-12-20: SIGTERM landed mid-iteration; the same pass still ran
        `_maybe_reload`, execv'd a fresh image whose signal state knew nothing of
        the consumed SIGTERM, and systemd SIGKILLed at TimeoutStopSec."""
        cm = S.ChildManager(self.home)
        sup = S.Supervisor(self.home, child_manager=cm, code_root=self.code,
                           drift_check_s=0.0, tick_every_s=999)
        calls = []
        sup.reexec = lambda: calls.append("reexec")
        self._commit_change()
        sup.request_stop()
        sup._maybe_reload()
        self.assertEqual(calls, [])
        self.assertNotIn("drift_reload", [e["event"] for e in sup.events])

    def test_a_stop_during_the_drain_aborts_before_reexec(self):
        """SIGTERM can also land while `_maybe_reload`'s own drain runs — the
        pre-execv re-check is what closes that window."""
        cm = S.ChildManager(self.home)
        sup = S.Supervisor(self.home, child_manager=cm, code_root=self.code,
                           drift_check_s=0.0, tick_every_s=999, drain_timeout_s=2.0)
        calls = []
        sup.reexec = lambda: calls.append("reexec")
        self._commit_change()
        sup._checkpoint_wal = lambda: sup.request_stop()
        sup._maybe_reload()
        self.assertEqual(calls, [])
        self.assertIn("drift_reload_aborted_stopping",
                      [e["event"] for e in sup.events])

    def test_the_reexec_path_never_sends_stopping(self):
        """Live 2026-12-20: the drift self-reload sent sd_notify STOPPING=1 before
        os.execv. The service was not stopping — same PID, same unit — so systemd
        refused the new image's READY=1 ('must stop after STOPPING=1'), marked the
        unit stop-sigterm, and SIGKILLed at TimeoutStopSec. A reload must not
        notify STOPPING; only run()'s real shutdown may."""
        import unittest.mock as mock
        cm = S.ChildManager(self.home)
        sup = S.Supervisor(self.home, child_manager=cm, code_root=self.code,
                           drift_check_s=0.0, tick_every_s=999, drain_timeout_s=2.0)
        sup.reexec = lambda: None
        self._commit_change()
        with mock.patch.object(S, "notify_stopping") as ns:
            sup._maybe_reload()
        ns.assert_not_called()

    def test_control_plane_gets_the_raw_toml_not_merged_defaults(self):
        """Live 2026-12-20: `control_plane_fn` passed `k.config` — DEFAULT_CONFIG
        merged over holon.toml — into `validate_control_config`, whose [evolution]
        dedup warning then saw the deprecated `*_ops_n` keys as if the operator
        had written them and warned about divergence every cycle. The seam must
        hand the cycle the file as written."""
        import types
        from holon.cli.supervisor import _raw_config_file
        home = Path(tempfile.mkdtemp())
        (home / "holon.toml").write_text(
            '[evolution]\nemp_every_ops = 10\nhod_every_ops = 25\nceo_every_ops = 50\n')
        k = types.SimpleNamespace(home=types.SimpleNamespace(config_file=home / "holon.toml"))
        raw = _raw_config_file(k)
        evo = (raw or {}).get("evolution") or {}
        self.assertEqual(evo.get("emp_every_ops"), 10)
        self.assertNotIn("emp_ops_n", evo,
                         "merged defaults must never reach the validator as if written")
        # a missing file answers None so the cycle falls back to its own load
        k2 = types.SimpleNamespace(home=types.SimpleNamespace(
            config_file=home / "absent.toml"))
        self.assertIsNone(_raw_config_file(k2))

    def test_no_reexec_hook_keeps_the_child_only_reload(self):
        """In-process embedders (tests, one-shot ticks) have no execv: without the hook the
        old child-restart path still runs and the loop stays alive."""
        cm = S.ChildManager(self.home)
        cm.add(S.ChildSpec(name="svc", argv=_py("import time; time.sleep(30)")))
        sup = S.Supervisor(self.home, child_manager=cm, code_root=self.code,
                           drift_check_s=0.0, tick_every_s=999)
        self._commit_change()
        sup._maybe_reload()
        self.assertEqual(sup.reloads, 1)
        self.assertFalse(sup._stop.is_set(), "no hook: the daemon keeps running")
        self.assertIn("drift_reload", [e["event"] for e in sup.events])
        self.assertNotIn("drift_self_reload", [e["event"] for e in sup.events])

class ShutdownSignalHandler(unittest.TestCase):
    """The SIGTERM/SIGINT handler must never start a thread: on Python 3.14
    `Thread.start()` waits for the new thread's first schedule, so a handler
    that spawns the hard-stop Timer can block on the main thread itself and
    freeze the daemon until systemd's SIGKILL (measured live 2026-12-20/21)."""

    def test_the_handler_never_starts_a_thread(self):
        import signal
        import unittest.mock as mock
        home = Path(tempfile.mkdtemp())
        sup = S.Supervisor(home, child_manager=S.ChildManager(home))
        old_term = signal.getsignal(signal.SIGTERM)
        old_int = signal.getsignal(signal.SIGINT)
        try:
            S.install_signal_handlers(sup, hard_stop_s=60.0)
            handler = signal.getsignal(signal.SIGTERM)
            with mock.patch.object(S.threading.Thread, "start",
                                   side_effect=AssertionError(
                                       "thread started inside the signal handler")):
                handler(signal.SIGTERM, None)
            self.assertTrue(sup._stop.is_set())
        finally:
            signal.signal(signal.SIGTERM, old_term)
            signal.signal(signal.SIGINT, old_int)


if __name__ == "__main__":
    unittest.main()
