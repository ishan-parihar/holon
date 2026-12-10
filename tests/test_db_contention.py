"""Wave 1: 3-phase classify_failures, DB contention, WAL, dispatch archival.

Zero-mock guards for the database-contention and retention work:
  * classify_failures must NOT hold the write lock across slow log I/O (the 3-phase split),
  * the doctor's `db.lock_contention` check must fire on the configured threshold,
  * terminal dispatch archival must preserve active and recent rows.
"""

import json
import sqlite3
import unittest
from datetime import datetime, timedelta, timezone

from tests.helpers import KernelCase


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class ClassifyDoesNotHoldTheLockAcrossIO(KernelCase):
    """Phase 2 (file I/O) runs OUTSIDE any write transaction."""

    def _log(self, name: str, text: str) -> str:
        d = self.workdir / "logs"
        d.mkdir(exist_ok=True)
        p = d / name
        p.write_text(text)
        return str(p)

    def _failed_run(self, log_path):
        from holon.execution.work import Claimant
        k = self.k
        w = k.add_script_work("w", "do it", "echo x", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        k.work._close_run(got[1]["id"], "failed", 1)
        k.wconn.execute("UPDATE runs SET log_path=?, failure_class=NULL WHERE id=?",
                        (log_path, got[1]["id"]))

    def test_no_write_lock_is_held_while_the_log_is_read(self):
        from holon.execution import failure as failure_mod
        log = self._log("x.log", "hi\n--- stderr ---\ndriver timed out after 3600s\n")
        self._failed_run(log)
        db_file = self.k.wconn.execute("PRAGMA database_list").fetchone()[2]
        observed = {}
        real = failure_mod.classify_log

        def slow(path, **kw):
            # during the (simulated) slow read, a separate writer must be able to take the lock
            c = sqlite3.connect(db_file, timeout=0.3, isolation_level=None)
            try:
                c.execute("BEGIN IMMEDIATE")
                observed["free"] = True
                c.execute("ROLLBACK")
            except sqlite3.OperationalError:
                observed["free"] = False
            finally:
                c.close()
            return real(path, **kw)

        failure_mod.classify_log = slow
        try:
            out = self.k.work.classify_failures()
        finally:
            failure_mod.classify_log = real
        self.assertGreaterEqual(out["classified"], 1)
        self.assertTrue(observed.get("free"),
                        "the sweep held a write lock across slow log I/O")


class DbLockContentionCheck(KernelCase):
    """The doctor warns when the flushed contention counters cross the threshold."""

    def _write_contention(self, **snap):
        from holon.core.db import now
        with self.k.wconn:
            self.k.wconn.execute(
                "INSERT OR REPLACE INTO settings VALUES ('db_contention', ?)",
                (json.dumps(snap),))

    def _findings(self):
        from holon.integrity import doctor
        return [f for f in doctor.run(self.k) if f["check"] == "db.lock_contention"]

    def test_a_long_single_wait_is_a_finding(self):
        self._write_contention(busy_events=0, max_wait_ms=5000.0, total_wait_ms=5000.0)
        found = self._findings()
        self.assertTrue(found, "a 5s lock wait must warn")
        self.assertIn("5000", found[0]["message"])

    def test_below_threshold_is_silent(self):
        self._write_contention(busy_events=0, max_wait_ms=10.0, total_wait_ms=10.0)
        self.assertEqual(self._findings(), [])

    def test_too_many_busy_writes_is_a_finding(self):
        self._write_contention(busy_events=500, max_wait_ms=5.0, total_wait_ms=100.0)
        self.assertTrue(self._findings(), "500 busy writes must warn")


class DispatchArchivalPreservesActiveAndRecent(KernelCase):
    """Terminal dispatch archival keeps active (unfinished) and recent rows."""

    def _dispatch(self, did, spawned_at, finished_at):
        self.k.wconn.execute(
            "INSERT INTO dispatches (id, spawned_at, finished_at) VALUES (?,?,?)",
            (did, spawned_at, finished_at))

    def test_only_old_terminal_rows_are_archived(self):
        old = _iso(datetime.now(timezone.utc) - timedelta(days=30))
        recent = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
        self._dispatch("d_old_done", old, old)        # old + terminal -> archived
        self._dispatch("d_old_active", old, None)     # old + ACTIVE -> kept
        self._dispatch("d_recent_done", recent, recent)  # recent -> kept
        self.k.config["retention"]["dispatches_days"] = 1
        from holon.integrity import gc
        p = gc.plan(self.k)
        self.assertEqual(p["dispatches"], 1, "only the old terminal row is a candidate")
        gc.apply(self.k, p, force=True)
        left = {r[0] for r in self.k.wconn.execute("SELECT id FROM dispatches")}
        self.assertEqual(left, {"d_old_active", "d_recent_done"})


if __name__ == "__main__":
    unittest.main()