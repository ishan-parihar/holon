"""Phase 24A: the pre-start `SchemaBehind` migrate guard.

MEASURED LIVE 2026-12-22, twice in one day: migrations 0050 and 0051 landed while
`holon.service` ran; on the next start every writable open of a behind shard raised
`db.SchemaBehind` (R7's deliberate refusal), the process exited, and `Restart=always`
crash-looped the daemon until the shards were migrated by hand. `holon/execution/
premigrate.py` is the deliberate act `holon migrate` always was, scoped to the one
entrypoint that owns the fleet: `supervisor run` snapshots each behind shard to
`var/backups/pre-migrate/<ts>/` (0700, last 5 kept), migrates it, quick-checks it,
and refuses the start — one `db_migrate_failed` record, non-zero exit — rather
than looping.
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from holon.core import db
from holon.execution import premigrate


class PreStartMigrateGuardCase(unittest.TestCase):
    """A multi_repo scratch home with one genuinely-behind venture shard."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-premigrate-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _home(self):
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        from holon.planes.platform import topology_scaffold
        root = self.tmp / "home"
        topology_scaffold.init_workspace(root, init_git=False)
        topology_scaffold.scaffold_venture(root, "acme-labs", init_git=False)
        home = Home(root)
        k = Kernel(home, actor="chair")
        self.addCleanup(k.wconn.close)
        self.addCleanup(k.mconn.close)
        return home, k

    def _behind_shard(self, home):
        """A venture shard migrated only through the second-to-last file: genuinely behind."""
        from holon.core.topology import TopologyPaths
        tp = TopologyPaths(home.root)
        path = tp.venture_db("acme-labs")
        conn = db.connect(path)
        files = db.migration_files("work")
        with mock.patch.object(db, "migration_files", return_value=files[:-1]):
            db.init_or_check(conn, "work")
        conn.close()
        return path

    def _snapshot_root(self, home):
        return home.root / "var" / "backups" / "pre-migrate"


class ABehindShardIsSnapshottedAndMigrated(PreStartMigrateGuardCase):

    def test_pending_shard_is_snapshotted_then_migrated(self):
        home, _k = self._home()
        shard = self._behind_shard(home)
        conn = db.connect(shard, readonly=True)
        self.assertTrue(db.pending(conn, "work"), "fixture shard must start behind")
        conn.close()

        report = premigrate.ensure(home)

        self.assertTrue(report["ok"], report)
        self.assertEqual(1, len(report["migrated"]), report)
        mig = report["migrated"][0]
        self.assertEqual("venture:acme-labs", mig["shard"])
        self.assertTrue(mig["applied"], "the pending migration must actually be applied")
        snap = Path(mig["snapshot"])
        self.assertTrue(snap.is_file(), "the pre-migration snapshot must exist")
        self.assertEqual(0o700, snap.parent.stat().st_mode & 0o777,
                         "the snapshot dir is operator-only")
        # the snapshot preserves the PRE-migration state: it is itself behind
        sconn = db.connect(snap, readonly=True)
        self.assertTrue(db.pending(sconn, "work"),
                        "the snapshot must be the behind database, not the migrated one")
        sconn.close()
        # and the live shard is current afterwards
        conn = db.connect(shard, readonly=True)
        self.assertEqual([], db.pending(conn, "work"))
        conn.close()

    def test_a_current_fleet_is_a_noop(self):
        home, _k = self._home()
        report = premigrate.ensure(home)
        self.assertTrue(report["ok"], report)
        self.assertEqual([], report["migrated"])
        self.assertFalse(self._snapshot_root(home).exists(),
                         "no pending migrations must mean no snapshot directory at all")

    def test_snapshots_prune_to_the_last_five(self):
        home, _k = self._home()
        shard = self._behind_shard(home)
        root = self._snapshot_root(home)
        for i in range(6):
            d = root / f"2026010{i}T000000Z"
            d.mkdir(parents=True)
            (d / "old.db").write_bytes(b"x")
        report = premigrate.ensure(home)
        self.assertTrue(report["ok"], report)
        dirs = [d for d in root.iterdir() if d.is_dir()]
        self.assertLessEqual(len(dirs), 5, f"prune keeps last 5, got {len(dirs)}")
        self.assertTrue(any(d.name.startswith("2026") for d in dirs))
        conn = db.connect(shard, readonly=True)
        self.assertEqual([], db.pending(conn, "work"))
        conn.close()

    def test_disabled_by_config_is_a_noop(self):
        home, _k = self._home()
        self._behind_shard(home)
        home.config_file.write_text("[supervisor]\nprestart_migrate = false\n")
        report = premigrate.ensure(home)
        self.assertTrue(report["ok"], report)
        self.assertIn("skipped", report)
        self.assertEqual([], report["migrated"])
        self.assertFalse(self._snapshot_root(home).exists())


class AFailedMigrationFailsClosed(PreStartMigrateGuardCase):

    def test_migrate_failure_keeps_the_snapshot_and_refuses(self):
        home, _k = self._home()
        shard = self._behind_shard(home)
        with mock.patch.object(db, "migrate",
                               side_effect=RuntimeError("simulated migration failure")):
            report = premigrate.ensure(home)
        self.assertFalse(report["ok"], "a failed migration must refuse the start")
        self.assertEqual("venture:acme-labs", report["shard"])
        # the snapshot taken BEFORE the failed migrate is intact and still behind
        snaps = list(self._snapshot_root(home).glob("*/*.db"))
        self.assertEqual(1, len(snaps), "exactly one snapshot, taken before the failure")
        sconn = db.connect(snaps[0], readonly=True)
        self.assertTrue(db.pending(sconn, "work"))
        sconn.close()
        # the live shard is untouched: still behind, still openable
        conn = db.connect(shard, readonly=True)
        self.assertTrue(db.pending(conn, "work"))
        conn.close()
        # the durable fail-closed record exists
        rec = self._snapshot_root(home) / "last_failure.json"
        self.assertTrue(rec.is_file(), "db_migrate_failed must leave a durable record")
        data = json.loads(rec.read_text())
        self.assertFalse(data["ok"])
        self.assertIn("simulated migration failure", data["error"])

    def test_a_corrupt_shard_refuses_without_a_snapshot(self):
        home, _k = self._home()
        shard = self._behind_shard(home)
        shard.write_bytes(b"this is not a sqlite database")
        report = premigrate.ensure(home)
        self.assertFalse(report["ok"])
        self.assertEqual(str(shard), report["db"])
        self.assertTrue((self._snapshot_root(home) / "last_failure.json").is_file())


class TheGuardRunsBeforeTheSupervisorKernel(unittest.TestCase):
    """The wiring, not just the mechanism: `supervisor run` must call the guard
    BEFORE `Kernel(...)` is constructed — that ordering is the whole fix, since
    the Kernel's R7 refusal is what used to kill the process."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-premigrate-wire-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _home(self):
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        from holon.planes.platform import topology_scaffold
        root = self.tmp / "home"
        topology_scaffold.init_workspace(root, init_git=False)
        home = Home(root)
        k = Kernel(home, actor="chair")
        self.addCleanup(k.wconn.close)
        self.addCleanup(k.mconn.close)
        return home

    def test_supervisor_run_calls_the_guard_before_kernel(self):
        from holon.cli import _dispatch
        home = self._home()
        with mock.patch("holon.execution.premigrate.ensure",
                        return_value={"ok": True}) as guard, \
             mock.patch("holon.execution.service.Kernel",
                        side_effect=RuntimeError("sentinel: kernel constructed")):
            rc = _dispatch.main(["--home", str(home.root), "supervisor", "run",
                                 "--max-seconds", "1"])
        self.assertTrue(guard.called, "supervisor run must run the pre-start guard")
        self.assertEqual(1, rc, "the sentinel Kernel failure is what ended the run")

    def test_a_failed_guard_never_reaches_the_kernel(self):
        from holon.cli import _dispatch
        home = self._home()
        with mock.patch("holon.execution.premigrate.ensure",
                        return_value={"ok": False, "shard": "holding",
                                      "error": "boom"}), \
             mock.patch("holon.execution.service.Kernel") as kern:
            rc = _dispatch.main(["--home", str(home.root), "supervisor", "run",
                                 "--max-seconds", "1"])
        self.assertEqual(1, rc, "a failed guard exits non-zero")
        kern.assert_not_called(), "fail-closed: the Kernel is never constructed"

    def test_other_commands_do_not_run_the_guard(self):
        from holon.cli import _dispatch
        home = self._home()
        with mock.patch("holon.execution.premigrate.ensure",
                        return_value={"ok": True}) as guard, \
             mock.patch("holon.execution.service.Kernel",
                        side_effect=RuntimeError("sentinel")):
            _dispatch.main(["--home", str(home.root), "doctor", "--json"])
        guard.assert_not_called(), "the guard is scoped to supervisor run only"


if __name__ == "__main__":
    unittest.main()
