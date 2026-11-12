"""The script lane's lifecycle: the command the kernel is running, and what the organization does to it.

A script stage is done by a COMMAND the kernel runs itself — no body, no tokens. Two measured
defects in that lifecycle, both OPERATIONAL: they leave work unattended with no owner.

1. `holon task cancel` on a script work whose command is running did NOT stop the command. The
   command kept running (its marker file was written AFTER the cancel was issued), the run was
   closed 'abandoned', and the result was DISCARDED — `TransitionError: run ... is 'abandoned'
   (late result after lease expiry is discarded)`, raised out of the tick that was running it. The
   work's record showed only `execute [cancelled]`: no output, no exit code, no trace that the
   command ever ran.

2. A script run's lease was fixed at claim time (`now + LEASE_S['execute']`, 3600 s) and never
   renewed. The BODY path renews it from the driver's heartbeat (`drivers.run`'s `alive()` calls
   `Work.heartbeat`); the script runner never called it. So a lease sweep could reclaim the stage
   while the command was still running, `_retry_or_fail` queued it again, and the tick ran the
   SAME COMMAND A SECOND TIME, concurrently. Reproduced with the execute lease shortened
   in-process: START-17 / START-22 / END-17 / END-22, the first result discarded with
   "run ... is 'timeout'".

Three things the brief asked to CONFIRM rather than assume are measured here too: a cancel with the
approval still PENDING, a plain two-tick race (the claim is atomic), and a daemonized child
(`setsid ... &`) that outlives the run — the kill is by process group, so a detached child is out
of its reach.
"""

import threading
import time

from holon.core import vocab
from holon.execution.service import Kernel
from tests.helpers import KernelCase

# a job the kernel would otherwise wake a body for: no novelty floor, no sampling
FREE = "[grading]\nnovelty_min_verified = 0\n[autonomy]\nverify_sample_rate = 0\n"


class ScriptLifecycle(KernelCase):
    config = FREE

    def setUp(self):
        super().setUp()
        self.workdir = self.tmp / "work"
        self.workdir.mkdir(exist_ok=True)

    # ── helpers ──────────────────────────────────────────────────────────
    def script_work(self, title="Count the inbox", command="wc -l < in.txt", **kw):
        kw.setdefault("dept", "eng")
        kw.setdefault("workdir", str(self.workdir))
        kw.setdefault("author", "emp:" + self.hod)
        return self.k.add_script_work(title, "count the lines", command, **kw)

    def approved_script(self, command, **kw):
        """A script work whose command a person approved: the stage is ready to run."""
        r = self.script_work(command=command, **kw)
        self.k.work.decide(r["approval"]["id"], "approve", "the command is fine")
        stage = self.k.work.latest(r["work"]["id"], "execute")
        self.assertIsNotNone(stage, "the approved command has an execute stage")
        return r, stage

    def elsewhere(self, fn):
        """Run `fn(kernel)` where the kernel has its OWN connections, on another thread.

        A SQLite connection belongs to the thread that opened it, and the heartbeat that runs a
        script is its own process in production (`holon run-script`, spawned by the tick). This is
        that process, in-process.
        """
        box: dict = {}

        def target():
            k = Kernel(self.home)
            try:
                box["out"] = fn(k)
            except BaseException as e:          # the heartbeat must not die on a cancel
                box["error"] = e
            finally:
                k.close()
        t = threading.Thread(target=target)
        t.start()
        return t, box

    def wait_for_run(self, status="running", timeout=20.0):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            row = self.k.wconn.execute("SELECT status FROM runs ORDER BY started_at DESC LIMIT 1").fetchone()
            if row and row[0] == status:
                return True
            time.sleep(0.02)
        return False

    def trail(self, node_id):
        return [r["note"] or "" for r in self.k.wconn.execute(
            "SELECT note FROM events WHERE entity='task' AND entity_id=? ORDER BY seq", (node_id,)).fetchall()]

    def starts(self, log):
        return log.read_text().count("START") if log.exists() else 0

    # ── defect 1: a cancel must stop the command it was waiting for ──────
    def test_a_cancelled_script_is_stopped_and_its_result_is_recorded(self):
        """`holon task cancel` on a running command: the command is stopped, and the record says so.

        BEFORE the fix: the command kept running (the marker file was written after the cancel),
        the run was closed 'abandoned', and the tick that was running it raised
        `TransitionError: run ... is 'abandoned' (late result after lease expiry is discarded)` —
        so the work read `execute [cancelled]` with no output, no exit code and no trace that the
        command ever ran.
        """
        marker = self.tmp / "marker"
        r, stage = self.approved_script(f"sh -c 'sleep 2; touch {marker}'")
        t, box = self.elsewhere(lambda k: k.tick(foreground=True))
        try:
            self.assertTrue(self.wait_for_run("running"), "the command is running")
            self.k.work.cancel(r["work"]["id"], "the chair cancelled the work while its command ran")
        finally:
            t.join(timeout=30)
        self.assertFalse(t.is_alive(), "the tick that was running the command finished")
        self.assertFalse(marker.exists(), "the cancelled command kept running and wrote its marker")
        self.assertNotIn("error", box, f"a cancel must not kill the heartbeat: {box.get('error')}")
        run = self.k.wconn.execute("SELECT id, status FROM runs ORDER BY started_at DESC LIMIT 1").fetchone()
        self.assertEqual(run["status"], "abandoned", "the run is closed by the cancel")
        self.assertEqual(self.status(r["work"]), "cancelled")
        notes = self.trail(stage["id"])
        self.assertTrue(any("its run was closed" in n for n in notes),
                        f"the work's record says nothing about the command that ran: {notes}")

    # ── defect 2: a running command keeps its lease, and runs once ───────
    def test_a_running_script_keeps_its_lease_and_runs_once(self):
        """The same command must not run twice at once: a live script renews its lease.

        The execute lease is shortened in-process (the prior audit's measurement: 20 s), so the
        sweep that runs while the command is still running is the one under test. BEFORE the fix
        the script runner never called `Work.heartbeat`, so the lease stood at its claim-time
        value: the sweep reclaimed the live stage, `_retry_or_fail` queued it again, and the tick
        ran the SAME COMMAND A SECOND TIME, concurrently (START / START / END / END).
        """
        old = vocab.LEASE_S["execute"]
        vocab.LEASE_S["execute"] = 2
        self.addCleanup(vocab.LEASE_S.__setitem__, "execute", old)
        log = self.tmp / "runs.log"
        r, stage = self.approved_script(f"sh -c 'echo START >> {log}; sleep 6; echo END >> {log}'")
        t, box = self.elsewhere(lambda k: k.run_script(stage["id"]))
        time.sleep(3.5)                                  # past the shortened lease; the command runs on
        self.k.tick(foreground=True)                     # the heartbeat's own sweep, then its next run
        t.join(timeout=30)
        self.assertFalse(t.is_alive(), "the command finished")
        self.assertEqual(self.starts(log), 1,
                         "the same command ran twice, concurrently: the lease was not renewed "
                         "while the first run was still going")
        self.assertNotIn("error", box, f"the first run's result was discarded: {box.get('error')}")
        runs = self.k.wconn.execute("SELECT count(*) FROM runs").fetchone()[0]
        self.assertEqual(runs, 1, "the work has one run, not a reclaimed one and a retry")

    # ── confirmations the brief asked for, not assumed ───────────────────
    def test_a_cancel_before_the_approval_leaves_nothing_running(self):
        """A cancel with the approval still PENDING: clean. Nothing ran, and nothing can run."""
        marker = self.tmp / "marker"
        r = self.script_work(command=f"sh -c 'touch {marker}'")
        self.assertEqual(r["approval"]["status"], "ready", "the approval is still pending")
        self.assertIsNone(self.k.work.latest(r["work"]["id"], "execute"),
                          "an unapproved command has no stage to run")
        self.k.work.cancel(r["work"]["id"], "the chair withdrew it before it was approved")
        self.assertEqual(self.status(r["work"]), "cancelled")
        out = self.k.tick(foreground=True)
        self.assertFalse([f for f in out["fired"] if f.get("script")], "nothing ran")
        self.assertEqual(self.k.wconn.execute("SELECT count(*) FROM runs").fetchone()[0], 0, "no run")
        self.assertFalse(marker.exists(), "the command never ran")

    def test_two_ticks_claim_the_script_once(self):
        """A plain two-tick race: clean, because the claim is atomic."""
        log = self.tmp / "runs.log"
        r, stage = self.approved_script(f"sh -c 'echo START >> {log}'")
        t, box = self.elsewhere(lambda k: k.run_script(stage["id"]))
        self.k.run_script(stage["id"])                  # the same stage, claimed at the same time
        t.join(timeout=30)
        self.assertFalse(t.is_alive())
        self.assertEqual(self.starts(log), 1, "the command ran once")
        self.assertEqual(self.k.wconn.execute("SELECT count(*) FROM runs").fetchone()[0], 1, "one run")

    def test_a_detached_child_outlives_the_run(self):
        """The kill is by PROCESS GROUP: a child that detaches (`setsid`) is out of its reach.

        This is the honest boundary of the cancel fix, kept as a guard so nobody claims more than
        the kernel does. A detached child survives the run; covering it needs a cgroup or a pid
        file the kernel owns, not a process-group signal.
        """
        orphan = self.tmp / "orphan"
        r, stage = self.approved_script(f"setsid sh -c 'sleep 3; touch {orphan}' >/dev/null 2>&1 &")
        self.k.tick(foreground=True)
        self.assertEqual(self.status(r["work"]), "done", "the command finished and the work closed")
        self.assertFalse(orphan.exists(), "the detached child is already gone")
        time.sleep(4)
        self.assertTrue(orphan.exists(), "a detached child outlives the run: the kill is by process group")
