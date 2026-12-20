"""R7: a schema change is a deliberate act, not a side effect of opening a database.

MEASURED 2026-11-18. Migration 0032 rode in before its `vocab.py` update, so any writable
process that opened the instance upgraded `work.db` and every kernel call broke for hours with
`RuntimeError: this instance was migrated by a newer Holon`. Nothing had asked for the migration;
`Kernel.__init__` calling `db.migrate` was the request. There was no snapshot to go back to.

The rule this file guards has three parts, and each fails differently if it is lost:

1. a NEW database is still initialised on construction (there is nothing to lose);
2. an ESTABLISHED database that is behind REFUSES, naming `holon migrate`;
3. `holon migrate` is the only thing that applies a pending migration to a database with data.
"""
import sqlite3
import types
import unittest
from pathlib import Path
from unittest import mock

from holon.core import db


class AnExplicitMigrationIsNotASideEffect(unittest.TestCase):

    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-migrate-"))
        self.path = self.tmp / "work.db"

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _conn(self):
        return db.connect(self.path)

    def test_a_new_database_is_initialised_on_construction(self):
        c = self._conn()
        applied = db.init_or_check(c, "work")
        self.assertTrue(applied, "a fresh database is migrated, not refused")
        self.assertEqual([], db.pending(c, "work"), "and it is current afterwards")
        c.close()

    def test_an_established_database_that_is_behind_refuses(self):
        c = self._conn()
        db.init_or_check(c, "work")
        c.close()
        # a migration this checkout ships and the database has not applied
        shipped = db.migration_files("work")
        fake = types.SimpleNamespace(name="9999_pending.sql",
                                     read_text=lambda: "SELECT 1;")
        with mock.patch.object(db, "migration_files", return_value=list(shipped) + [fake]):
            c = self._conn()
            with self.assertRaises(db.SchemaBehind) as cm:
                db.init_or_check(c, "work")
            c.close()
        msg = str(cm.exception)
        self.assertIn("holon migrate", msg, "the refusal must name the command that fixes it")
        self.assertIn("holds data", msg, "and say why it is refusing rather than initialising")

    def test_a_current_database_is_left_alone(self):
        c = self._conn()
        db.init_or_check(c, "work")
        c.close()
        c = self._conn()
        self.assertEqual([], db.init_or_check(c, "work"),
                         "a current database must not be re-migrated or refused")
        c.close()

    def test_0048_slo_snapshots_is_applied_and_queryable(self):
        """A scheduled SLO check must land in the ledger, not only in JSON sidecars."""
        c = self._conn()
        db.init_or_check(c, "work")
        self.assertIn("slo_snapshots", {r[0] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")})
        cols = {r[1] for r in c.execute("PRAGMA table_info(slo_snapshots)")}
        for col in ("checked_at", "verdict", "doctor_err", "unowned_gt24h",
                    "ready_total", "verified_artifacts_7d", "report_json"):
            self.assertIn(col, cols, f"slo_snapshots carries the SLO field {col}")
        c.close()

    def test_a_read_only_open_of_a_stale_database_refuses(self):
        """A read-only door must not write, and must not quietly read a schema it does not match."""
        c = self._conn()
        db.init_or_check(c, "work")
        c.close()
        shipped = db.migration_files("work")
        fake = types.SimpleNamespace(name="9999_pending.sql", read_text=lambda: "SELECT 1;")
        with mock.patch.object(db, "migration_files", return_value=list(shipped) + [fake]):
            ro = db.connect(self.path, readonly=True)
            with self.assertRaises(db.SchemaBehind):
                db.init_or_check(ro, "work")
            ro.close()

    def test_pending_names_what_migrate_would_do(self):
        """The command prints pending BEFORE snapshotting, so `pending` must not conflate
        "nothing to do" with "read-only" -- `migrate()` returning [] means both."""
        c = self._conn()
        self.assertEqual(len(db.pending(c, "work")), len(db.migration_files("work")),
                         "an unledgered database has everything pending")
        db.init_or_check(c, "work")
        self.assertEqual([], db.pending(c, "work"))
        c.close()

    def test_the_unknown_migration_check_still_fires(self):
        """The other direction: a database migrated by a NEWER checkout must fail fast, because
        reading it with older code is how a schema gets misread."""
        c = self._conn()
        c.execute("CREATE TABLE IF NOT EXISTS schema_migrations "
                  "(name TEXT PRIMARY KEY, applied_at TEXT, checksum TEXT)")
        c.execute("INSERT INTO schema_migrations VALUES ('9999_from_the_future.sql', 'x', 'y')")
        c.commit()
        with self.assertRaises(RuntimeError) as cm:
            db.init_or_check(c, "work")
        self.assertIn("newer Holon", str(cm.exception))
        c.close()


class TheRecoveryCommandCanOpenItsOwnVictimCase(unittest.TestCase):
    """`holon migrate` must be able to open the database that is refusing every other command.

    MEASURED LIVE 2026-11-23. `Kernel.__init__` calls `db.init_or_check`, which raises
    `SchemaBehind` on any writable open of a database with a pending migration -- and `cmd_migrate`
    is handed an ALREADY-CONSTRUCTED Kernel. So the one command whose entire purpose is to resolve
    that state refused to run, naming itself in its own refusal:

        holon: SchemaBehind: ... Run `holon migrate` -- it snapshots first.

    Every command on such an instance is dead until someone edits the database by hand. No test
    caught it, because the suite proves the REFUSAL (above) and never runs the recovery. This is
    the round-73 shape -- a documented mechanism with no reachable caller -- applied to the escape
    hatch itself.
    """

    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-recover-"))
        self.path = self.tmp / "work.db"

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _conn(self):
        return db.connect(self.path)

    def _behind(self):
        from holon.core import db as _db
        shipped = _db.migration_files("work")
        fake = types.SimpleNamespace(name="9999_pending.sql", read_text=lambda: "SELECT 1;")
        return mock.patch.object(_db, "migration_files",
                                 return_value=list(shipped) + [fake])

    def test_a_writable_open_still_refuses(self):
        """The gate is untouched for every path that is not the recovery."""
        from holon.core import db as _db
        c = self._conn(); _db.init_or_check(c, "work"); c.close()
        with self._behind():
            c = self._conn()
            with self.assertRaises(_db.SchemaBehind):
                _db.init_or_check(c, "work")
            c.close()

    def test_the_kernel_flag_opens_a_behind_database(self):
        """A real scratch HOME, not a bare db file: the Kernel needs a home to resolve, and the
        point is the whole construction path, which is where the refusal actually happened."""
        import tempfile
        from holon.core import db as _db
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        tmp = Path(tempfile.mkdtemp(prefix="holon-behind-"))
        try:
            home = Home(tmp)
            k = Kernel(home, actor="chair")          # a fresh home initialises itself
            k.wconn.close()
            with self._behind():
                k2 = Kernel(home, allow_behind=True, actor="chair")
                self.assertTrue(k2.wconn is not None,
                                "the recovery command's kernel must open a behind database")
                k2.wconn.close()
                with self.assertRaises(_db.SchemaBehind):
                    Kernel(home, actor="chair")      # and every other path still refuses
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_flag_is_not_default(self):
        """A default-on flag would be the 2026-11-18 outage: any writable process opening an
        instance would migrate it as a side effect."""
        import inspect
        from holon.execution.service import Kernel
        sig = inspect.signature(Kernel.__init__)
        self.assertIs(sig.parameters["allow_behind"].default, False,
                      "allow_behind must be opt-in, never the default")

    def test_only_the_migrate_verb_passes_it(self):
        import inspect
        from holon import cli
        # W1-3 split `cli` into a package; the flag now lives in `cli._dispatch.main`, so the
        # source under test is that module rather than the package's own `__init__`.
        import holon.cli._dispatch as dispatch
        src = inspect.getsource(dispatch)
        self.assertIn('getattr(cmd, "path", None) == ("migrate",)', src,
                      "the flag must be derived from the command path, so no other verb can reach it")


class MigrateCoversEveryShardCase(unittest.TestCase):
    """`holon migrate` must reach every `work`-schema shard, not just holding.

    MEASURED LIVE 2026-12-20: migration 0049 applied to `var/db/holding.db` only;
    the seven venture/service shards stayed at 0048, `KernelPool` opened the first
    behind shard, `SchemaBehind` (a RuntimeError the pool did not catch) killed the
    supervisor, and `holon.service` crash-looped until the shards were migrated by
    hand. The fleet shares one `work` migration set, so the recovery command has to
    cover the fleet.
    """

    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-shard-migrate-"))

    def tearDown(self):
        import shutil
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
        from holon.core import db as _db
        from holon.core.topology import TopologyPaths
        tp = TopologyPaths(home.root)
        path = tp.venture_db("acme-labs")
        conn = _db.connect(path)
        files = _db.migration_files("work")
        with mock.patch.object(_db, "migration_files", return_value=files[:-1]):
            _db.init_or_check(conn, "work")
        conn.close()
        return path

    def test_migrate_applies_pending_to_venture_shards(self):
        import argparse
        from io import StringIO
        from contextlib import redirect_stdout
        from holon.cli.knowledge import cmd_migrate
        from holon.core import db as _db
        home, k = self._home()
        shard = self._behind_shard(home)
        # sanity: the shard really is behind before the command runs
        conn = _db.connect(shard, readonly=True)
        self.assertTrue(_db.pending(conn, "work"), "fixture shard must start behind")
        conn.close()
        args = argparse.Namespace(to="both", yes=True)
        buf = StringIO()
        with redirect_stdout(buf):
            cmd_migrate(args, k)
        out = buf.getvalue()
        self.assertIn(str(shard), out + "", "migrate must name the shard it applied")
        conn = _db.connect(shard, readonly=True)
        self.assertEqual([], _db.pending(conn, "work"),
                         "the venture shard must be current after `holon migrate`")
        conn.close()

    def test_pool_survives_a_behind_shard_instead_of_crash_looping(self):
        """SchemaBehind is a RuntimeError; the fault-isolated pool must alarm, not die."""
        from holon.core import db as _db
        from holon.execution.pool import KernelPool
        home, k = self._home()
        self._behind_shard(home)
        pool = KernelPool.for_home(home, actor="chair")
        self.assertIn("holding", pool.shards, "the healthy shard still opens")
        self.assertNotIn("venture:acme-labs", pool.shards)
        self.assertTrue(any("acme-labs" in e for e in pool.errors.values()),
                        f"the behind shard is reported, got {pool.errors}")
