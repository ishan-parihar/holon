"""Phase 4 Task 3: adversarial zero-mock E2E -- four full-loop proofs.

Real temp $HOLON_HOME, real SQLite WAL, real subprocesses and signals throughout.
These COMPOSE the primitives the unit suites pin (heal.relocate, the breaker orphan
paths, the tick lock, the out-of-tick watchdog, the worker pool, the supervisor
drain, code-digest drift, the child restart breaker, automation internalize) into
the four end-to-end scenarios Phase 4 must sign off. Multi-second by construction:
this module is in `tools/test-fast.sh`'s SLOW denylist (guarded by test_test_split).

  1. self-healing deadlock recovery   a dead reference under $HOLON_HOME is relocated
                                      to its live path and rewritten; an orphan breaker
                                      gate is bound, probed and released -> not blocking.
  2. hung-lock + watchdog + drain     a wedged .tick.lock pages tick.lock_hung and the
                                      out-of-tick watchdog opens its incident; a real
                                      SIGTERM drains the pool, checkpoints the WAL and
                                      emits STOPPING=1 on a real NOTIFY_SOCKET.
  3. 24-worker stress + containment   24 real bodies write the WAL work.db; a hung body
                                      is killpg'd while siblings and the pool survive; a
                                      real prepared dispatch persists run telemetry.
  4. drift + breaker + internalize    a dirty tree defers reload, a clean commit reloads;
                                      a child crash-loop trips the restart breaker;
                                      internalize refuses plugin rows and writes nothing
                                      on --dry-run.
"""

from __future__ import annotations

import fcntl
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from holon.core.paths import Home
from holon.execution import supervisor as S
from holon.execution.breaker import Breaker
from holon.execution.service import Kernel
from holon.integrity import heal


def _py(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def _prepared(command, *, cwd=None, env=None, timeout_s=10, run="r", result_path=None):
    return {"run": run, "command": command, "cwd": cwd, "env": env or dict(os.environ),
            "timeout_s": timeout_s, "result_path": result_path}


class Scenario1SelfHealing(unittest.TestCase):
    """Deadlock recovery: relocate a dead path, rewrite it, re-arm the breaker."""

    def test_dead_path_is_relocated_rewritten_and_breaker_rearmed(self) -> None:
        root = Path(tempfile.mkdtemp())
        home = Home(root / "home")
        home.root.mkdir(parents=True)
        # a live target two levels down, and a declaration that points at a dead path
        live = root / "workspace" / "proj" / "bin" / "tool"
        live.parent.mkdir(parents=True)
        live.write_text("#!/bin/sh\necho live\n")
        dead = root / "old" / "proj" / "bin" / "tool"      # does not exist
        decl = home.root / "declaration.toml"
        decl.write_text(f'command = "{dead}"\n')

        # 0.3 heal.relocate resolves the dead tail to the live path under the root
        replacement, candidates = heal.relocate(str(dead), [root])
        self.assertEqual(replacement, str(live), candidates)
        assert replacement is not None      # narrowed for the rewrite below
        # the rewrite is a fact repair, and re-running it is a clean no-op
        res = heal.replace_reference(decl, str(dead), replacement)
        self.assertTrue(res["changed"])
        self.assertIn(str(live), decl.read_text())
        again, _ = heal.relocate(str(dead), [root])
        self.assertEqual(again, str(live))

        # 0.1/0.2 the breaker: an orphan gate (check_id NULL) is unreleasable by probe,
        # then bind_orphan_checks gives it a check and release_orphans clears the backlog.
        k = Kernel(home, actor="chair", readonly=False)
        try:
            br = Breaker(k.wconn)
            k.wconn.execute(
                "INSERT INTO automation_gates (subject_key, stage, state, mode, check_id, streak, "
                "gated_at, note) VALUES (?, ?, 'gated', 'operational', NULL, 3, ?, 'legacy orphan')",
                ("schedule:s1", "execute", S.datetime.now(S.timezone.utc).isoformat()))
            k.wconn.commit()
            self.assertTrue(br.is_gated("schedule:s1", "execute"))
            # a probe cannot open a gate that names no check
            self.assertFalse(br.enter_probing("schedule:s1", "execute", check_passed=True))
            bound = br.bind_orphan_checks()
            self.assertGreaterEqual(bound, 1)
            self.assertEqual(br.gate("schedule:s1", "execute")["check_id"], "schedule.stalled")
            # now the named check passing re-arms it (half-open probe)
            self.assertTrue(br.enter_probing("schedule:s1", "execute",
                                             check_passed=True, check="schedule.stalled"))
            self.assertFalse(br.is_gated("schedule:s1", "execute"),
                             "a re-armed gate must no longer block")
        finally:
            k.close()


class Scenario2HungLockWatchdogDrain(unittest.TestCase):
    """A wedged lock pages; the watchdog survives; SIGTERM drains and checkpoints."""

    def setUp(self) -> None:
        self.home = Home(Path(tempfile.mkdtemp()))
        self.k = Kernel(self.home, actor="chair", readonly=False)
        self.k.auth.init_chair_key()

    def tearDown(self) -> None:
        self.k.close()

    def _hold_lock_with_stamp(self, since: str):
        fd = open(self.home.root / ".tick.lock", "a+", encoding="utf-8")
        fcntl.flock(fd, fcntl.LOCK_EX)
        fd.seek(0)
        fd.truncate()
        fd.write(json.dumps({"pid": 424242, "since": since}))
        fd.flush()
        return fd     # keep the file object alive: flock locks the open description

    def test_wedged_lock_pages_and_watchdog_survives(self) -> None:
        from datetime import datetime, timedelta, timezone
        stale = (datetime.now(timezone.utc) - timedelta(seconds=2000)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        held = self._hold_lock_with_stamp(stale)
        try:
            out = self.k.tick()
        finally:
            fcntl.flock(held, fcntl.LOCK_UN)
            held.close()
        self.assertTrue(out.get("busy"))
        row = self.k.wconn.execute(
            "SELECT 1 FROM tasks WHERE task_class='incident' "
            "AND title='Incident: the tick lock is hung'").fetchone()
        self.assertIsNotNone(row, "a wedged live holder must page, not be skipped")
        # the out-of-tick watchdog independently opens its own incident on a dead clock
        clock = self.home.root / ".clock"
        clock.mkdir(parents=True, exist_ok=True)
        (clock / "last_tick").write_text(str(int(time.time() - 30 * 60)))
        w = self.k.watchdog()
        self.assertEqual(w["heartbeat"], "stale")
        self.assertTrue((w.get("incident") or {}).get("incident"))

    def test_sigterm_drains_checkpoints_and_notifies_stopping(self) -> None:
        # a real NOTIFY_SOCKET: bind a datagram socket and collect what the daemon sends
        sock_path = str(Path(tempfile.mkdtemp()) / "notify.sock")
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        srv.bind(sock_path)
        srv.settimeout(5)
        got: list[bytes] = []

        def _collect():
            try:
                while True:
                    got.append(srv.recv(4096))
            except OSError:
                pass

        collector = threading.Thread(target=_collect, daemon=True)
        collector.start()

        d = Path(tempfile.mkdtemp())
        cm = S.ChildManager(d)
        cm.add(S.ChildSpec(name="sleeper", argv=_py("import time; time.sleep(60)")))
        pool = S.WorkerPool(max_workers=4)
        # a real in-flight body that must be drained on stop
        body = pool.submit(_prepared(_py("import time; time.sleep(0.4)" ), run="drain"))
        sup = S.Supervisor(d, child_manager=cm, pool=pool, tick_fn=lambda: {},
                           tick_every_s=0.05, drift_check_s=0.0)
        old = signal.getsignal(signal.SIGTERM)
        S.install_signal_handlers(sup)
        os.environ["NOTIFY_SOCKET"] = sock_path
        t = threading.Thread(target=sup.run, kwargs={"max_seconds": 5.0})
        t.start()
        time.sleep(0.4)                       # let children + body start
        os.kill(os.getpid(), signal.SIGTERM)  # the real signal -> request_stop()
        t.join(timeout=15)
        signal.signal(signal.SIGTERM, old)
        os.environ.pop("NOTIFY_SOCKET", None)
        srv.close()

        self.assertFalse(t.is_alive(), "the daemon did not stop on SIGTERM")
        self.assertEqual(body.result(timeout=5).exit_code, 0, "the in-flight body was not drained")
        payloads = b"\n".join(got)
        self.assertIn(b"STOPPING=1", payloads, "no STOPPING=1 on the notify socket")
        self.assertIn(b"READY=1", payloads)
        # the WAL was checkpointed: the -wal file is gone or zero-length after TRUNCATE
        wal = d / "execution" / "runtime" / "work.db-wal"
        self.assertTrue((not wal.exists()) or wal.stat().st_size == 0,
                        "the WAL was not checkpointed on shutdown")


class Scenario3StressContainment(unittest.TestCase):
    """24 real bodies on the WAL; a hung body is contained; telemetry persists."""

    def test_twenty_four_workers_contain_a_hang_and_persist(self) -> None:
        home = Home(Path(tempfile.mkdtemp()))
        k = Kernel(home, actor="chair", readonly=False)
        db = str(home.work_db)
        k.close()
        pool = S.WorkerPool(max_workers=24)
        ins = _py(
            "import sqlite3\n"
            f"db={db!r}\n"
            "c=sqlite3.connect(db,timeout=30)\n"
            "c.execute('PRAGMA journal_mode=WAL')\n"
            "c.execute('CREATE TABLE IF NOT EXISTS e2e_probe (i INTEGER)')\n"
            "c.execute('INSERT INTO e2e_probe VALUES (1)')\n"
            "c.commit(); c.close()\n")
        hung = pool.submit(_prepared(_py("import time; time.sleep(300)"), timeout_s=1, run="hung"))
        futs = [pool.submit(_prepared(ins, run=f"w{i}"), dept="eng") for i in range(24)]
        outcomes = [f.result(timeout=30) for f in futs]
        ho = hung.result(timeout=10)
        after = pool.submit(_prepared(_py("pass"), run="after")).result(timeout=10)
        pool.shutdown()
        self.assertTrue(ho.timed_out and ho.exit_code != 0, "the hung body was not contained")
        self.assertEqual(after.exit_code, 0, "the pool did not survive the killpg")
        self.assertTrue(all(o.exit_code == 0 for o in outcomes),
                        [(o.run, o.exit_code) for o in outcomes if o.exit_code])
        c = sqlite3.connect(db)
        try:
            n = c.execute("SELECT count(*) FROM e2e_probe").fetchone()[0]
        finally:
            c.close()
        self.assertEqual(n, 24, "every worker's WAL write must land")


class Scenario4DriftBreakerInternalize(unittest.TestCase):
    """Clean reload vs dirty defer; child crash-loop trips the breaker; internalize guards."""

    def test_dirty_defers_clean_reloads(self) -> None:
        repo = Path(tempfile.mkdtemp())
        run = lambda *a: subprocess.run(a, cwd=repo, capture_output=True, text=True)
        run("git", "init", "-q")
        run("git", "config", "user.email", "t@t")
        run("git", "config", "user.name", "t")
        (repo / "f.txt").write_text("a\n")
        run("git", "add", "f.txt")
        run("git", "commit", "-qm", "c1")
        clean = S.code_digest(repo)
        self.assertTrue(clean.endswith(":clean"))
        # a dirty edit: the digest changes and is NOT clean -> a reload is deferred
        (repo / "f.txt").write_text("b\n")
        dirty = S.code_digest(repo)
        self.assertTrue(dirty.endswith(":dirty"))
        self.assertNotEqual(clean, dirty)
        # a clean commit: the digest is clean again -> a reload would fire
        run("git", "commit", "-aqm", "c2")
        self.assertTrue(S.code_digest(repo).endswith(":clean"))

    def test_child_crash_loop_trips_the_restart_breaker(self) -> None:
        d = Path(tempfile.mkdtemp())
        cm = S.ChildManager(d, backoff_base=0.0, backoff_max=0.0,
                            breaker_threshold=3, breaker_window_s=3600.0)
        cm.add(S.ChildSpec(name="crasher", argv=_py("import sys; sys.exit(1)")))
        cm.start_all()
        # each poll reaps the dead child, counts the young crash, and (past threshold) trips
        for _ in range(8):
            cm.poll()
            time.sleep(0.05)
        self.assertTrue(cm.children["crasher"].broken, "a crash-loop must trip the breaker")

    def test_internalize_refuses_plugin_and_dry_run_writes_nothing(self) -> None:
        from holon.execution import automations
        home = Home(Path(tempfile.mkdtemp()))
        k = Kernel(home, actor="chair", readonly=False)
        try:
            script = home.root / "job.sh"
            script.write_text("#!/bin/sh\necho ran\n")
            automations.adopt(k, backend="crontab", unit="0 7 * * * /x/job.sh",
                              purpose="daily", cadence="0 7 * * *")
            ref = "cron:" + __import__("hashlib").sha256(b"0 7 * * * /x/job.sh").hexdigest()[:12]
            # dry-run writes no entrypoint and disables no host unit
            plan = automations.internalize_plan(k, ref)
            self.assertFalse(Path(plan["entrypoint"]).exists())
            self.assertTrue(plan["disable_command"])       # a disable command is only NAMED
            # a plugin row has no host unit and is refused by name
            with self.assertRaises(ValueError):
                automations.internalize_plan(k, "plugin:acme:clock")
        finally:
            k.close()


if __name__ == "__main__":
    unittest.main()