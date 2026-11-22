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
