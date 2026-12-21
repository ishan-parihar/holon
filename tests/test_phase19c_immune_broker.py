"""Phase 19C: standalone `broker` lock fencing + `immune_incidents` auto-resolve.

Two live reliability gaps, one commit:

  * A standalone `holon broker` took NO flock — only the socket claim stood
    between it and `@holon-broker-*`, and an orphaned squatter (PID 431811,
    2026-12-20) proved the socket alone is not enough. `serve_broker` now takes
    the SAME `var/locks/service-broker.lock` flock `ChildManager` holds for the
    supervised child: a contended lock refuses unless the holder is the
    broker's own ancestor (the daemon), which is the supervised-child case.

  * `immune_incidents` rows only ever OPENED: a doctor/watch_probe/kpi sweep
    that ran clean never closed the rows its earlier faults minted, so the live
    ledger accumulated 264 permanent `open` ghosts. `reconcile_resolved_incidents`
    closes `(source, repo)` rows a COMPLETE sweep no longer sees, and
    `resolve_process_incidents` closes a KPI's rows when it returns `ok`.
"""

import getpass
import os
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests.helpers import KernelCase

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LOCK_HOLDER = (
    "import fcntl, os, sys, time\n"
    "fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o644)\n"
    "fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
    "os.write(fd, str(os.getpid()).encode())\n"
    "print('held', flush=True)\n"
    "time.sleep(120)\n"
)


class BrokerLockFencing(KernelCase):
    """The real `python -m holon broker` subprocess against a real lock file."""

    def setUp(self):
        super().setUp()
        self.addr = f"@holon-19c-{secrets.token_hex(4)}"
        cfg = self.home.config_file
        cfg.write_text(cfg.read_text() + f'\n[isolation]\nagent_user = "{getpass.getuser()}"\n'
                                          f'broker = "{self.addr}"\n')
        from holon.execution.service import Kernel

        self.k.close()
        self.k = Kernel(self.home)
        self.lock = self.home.root / "var" / "locks" / "service-broker.lock"

    def _broker_argv(self):
        return [sys.executable, "-m", "holon", "--home", str(self.home.root), "broker"]

    def _broker_env(self):
        return {**os.environ, "PYTHONPATH": REPO, "HOLON_HOME": str(self.home.root)}

    def _start(self) -> subprocess.Popen:
        from holon.execution import isolation

        proc = subprocess.Popen(self._broker_argv(), cwd=REPO, env=self._broker_env(),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self._kill, proc)
        deadline = time.time() + 20
        while time.time() < deadline:
            if proc.poll() is not None:
                out, err = proc.communicate()
                self.fail(f"the broker exited at once: {out} {err}")
            try:
                s = isolation.connect(self.addr, timeout=0.2)
                s.close()
                return proc
            except (OSError, isolation.IsolationError):
                time.sleep(0.1)
        self.fail("the broker never bound its socket")

    @staticmethod
    def _kill(proc):
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)

    def _lock_holder(self) -> subprocess.Popen:
        """A process that flocks the broker lock and sleeps — a stand-in for a
        second supervisor or a stray broker that got there first."""
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen([sys.executable, "-c", LOCK_HOLDER, str(self.lock)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self._kill, proc)
        self.assertEqual(proc.stdout.readline().strip(), "held",
                         "the lock holder never took the flock")
        return proc

    def test_held_lock_refuses_a_standalone_broker_before_it_binds(self):
        """The 17B squat, fenced: while ANY non-ancestor holds
        `service-broker.lock`, `holon broker` exits non-zero naming the holder —
        and never reaches the socket."""
        from holon.execution import isolation

        holder = self._lock_holder()
        second = subprocess.run(self._broker_argv(), cwd=REPO, env=self._broker_env(),
                                capture_output=True, text=True, timeout=30)
        self.assertNotEqual(second.returncode, 0, "a broker started beside a held lock")
        blob = second.stdout + second.stderr
        self.assertIn("service-broker.lock", blob)
        self.assertIn(str(holder.pid), blob, "the refusal must name the holding pid")
        self.assertIn("holon service status", blob)
        with self.assertRaises((OSError, isolation.IsolationError)):
            isolation.connect(self.addr, timeout=1)

    def test_supervised_child_proceeds_when_its_ancestor_holds_the_lock(self):
        """No self-deadlock: this test process plays the daemon — it holds the
        flock, then spawns `holon broker` as a child. The child's ancestor check
        must recognise the parent and let it serve."""
        import fcntl

        self.lock.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.lock, os.O_RDWR | os.O_CREAT, 0o644)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.write(fd, f"{os.getpid()} test-daemon\n".encode())
        proc = self._start()   # must bind and serve, not refuse its own parent
        self.assertIsNone(proc.poll())

    def test_a_running_broker_holds_the_lock_and_refuses_a_second(self):
        """End to end: broker #1 takes the flock itself; broker #2 is refused —
        and because broker #1 is already SERVING, the refusal is the socket's
        own 'already served' (the Wave-2 contract test_broker_lifecycle keeps)."""
        self._start()
        second = subprocess.run(self._broker_argv(), cwd=REPO, env=self._broker_env(),
                                capture_output=True, text=True, timeout=30)
        self.assertNotEqual(second.returncode, 0)
        self.assertIn("already served", second.stdout + second.stderr)


class ImmuneAutoResolve(unittest.TestCase):
    """`reconcile_resolved_incidents` / `resolve_process_incidents` / `resolve_stale`."""

    def setUp(self):
        from holon.planes.immune import incidents

        self.incidents = incidents
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-19c-immune-"))
        self.db = incidents.default_immune_db_path(self.tmp)

    def _record(self, *, repo, source, failure_class="incident",
                process_id="", error_text="boom", title="Incident: t"):
        return self.incidents.record_failure(
            self.db, repo=repo, process_id=process_id, failure_class=failure_class,
            error_text=error_text, title=title, evidence=error_text, source=source)

    def _hash(self, *, repo, failure_class="incident",
              process_id="", error_text="boom"):
        return self.incidents.cause_hash_for(repo, process_id, failure_class, error_text)

    def _status(self, inc_id):
        import sqlite3
        conn = sqlite3.connect(self.db)
        try:
            return conn.execute("SELECT status, resolved_reason FROM immune_incidents WHERE id=?",
                                 (inc_id,)).fetchone()
        finally:
            conn.close()

    def test_complete_sweep_resolves_only_the_unseen(self):
        a = self._record(repo="repoX", source="watch_probe", error_text="err A", title="A")
        b = self._record(repo="repoX", source="watch_probe", error_text="err B", title="B")
        seen = {self._hash(repo="repoX", error_text="err A")}
        out = self.incidents.reconcile_resolved_incidents(
            self.db, source="watch_probe", repo="repoX",
            seen_cause_hashes=seen, sweep_complete=True)
        self.assertEqual(out["count"], 1)
        self.assertEqual(out["resolved"], [b["id"]])
        self.assertEqual(self._status(b["id"]), ("resolved", "check_passed"))
        self.assertEqual(self._status(a["id"])[0], "open", "the still-failing row must stay open")

    def test_incomplete_sweep_resolves_zero_rows(self):
        a = self._record(repo="repoX", source="watch_probe", error_text="err A")
        b = self._record(repo="repoX", source="watch_probe", error_text="err B")
        out = self.incidents.reconcile_resolved_incidents(
            self.db, source="watch_probe", repo="repoX",
            seen_cause_hashes=set(), sweep_complete=False)
        self.assertEqual(out["count"], 0)
        self.assertEqual(out["sweep_complete"], False)
        self.assertEqual(self._status(a["id"])[0], "open")
        self.assertEqual(self._status(b["id"])[0], "open")

    def test_reconcile_never_crosses_source_or_repo(self):
        wp_x = self._record(repo="repoX", source="watch_probe", error_text="wp x")
        dr_x = self._record(repo="repoX", source="doctor",
                            error_text="Incident: doctor reports x\nwhy", title="doc x")
        wp_y = self._record(repo="repoY", source="watch_probe", error_text="wp y")
        out = self.incidents.reconcile_resolved_incidents(
            self.db, source="watch_probe", repo="repoX",
            seen_cause_hashes=set(), sweep_complete=True)
        self.assertEqual(out["resolved"], [wp_x["id"]])
        self.assertEqual(self._status(dr_x["id"])[0], "open")
        self.assertEqual(self._status(wp_y["id"])[0], "open")

    def test_resolve_stale_is_a_read_only_dry_run(self):
        a = self._record(repo="repoX", source="watch_probe", error_text="err A")
        b = self._record(repo="repoX", source="watch_probe", error_text="err B")
        seen = {self._hash(repo="repoX", error_text="err A")}
        stale = self.incidents.resolve_stale(self.db, source="watch_probe", repo="repoX",
                                             seen_cause_hashes=seen)
        self.assertEqual([d["id"] for d in stale], [b["id"]])
        self.assertEqual(self._status(a["id"])[0], "open")
        self.assertEqual(self._status(b["id"])[0], "open", "the dry run must not write")

    def test_kpi_miss_to_ok_resolves_only_that_kpis_rows(self):
        from holon.planes.runtime_wiring import install_plane_hooks, uninstall_plane_hooks
        from holon.graph import kpi_runner

        install_plane_hooks(force=True)
        self.addCleanup(uninstall_plane_hooks)
        k1 = self._record(repo="r1", source="kpi_runner", process_id="KPI-1",
                          failure_class="kpi_miss", error_text="KPI-1 probe miss: low",
                          title="KPI KPI-1 miss")
        k2 = self._record(repo="r1", source="kpi_runner", process_id="KPI-2",
                          failure_class="kpi_error", error_text="KPI-2 probe error: x",
                          title="KPI KPI-2 error")
        dr = self._record(repo="r1", source="doctor", process_id="",
                          error_text="Incident: doctor reports y\nz", title="doc y")
        row = kpi_runner.ProbeRow(repo="r1", kpi_id="KPI-1", path="p.md",
                                  status="ok", measured="2026-12-21T00:00:00.000Z")
        kpi_runner._resolve_immune_ok(self.tmp, [row])
        self.assertEqual(self._status(k1["id"]), ("resolved", "check_passed"))
        self.assertEqual(self._status(k2["id"])[0], "open")
        self.assertEqual(self._status(dr["id"])[0], "open")


if __name__ == "__main__":
    unittest.main()
