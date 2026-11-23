"""K-1: doctor must catch an applied migration the shipped file no longer matches.

THE DEFECT THIS GUARDS (live, 2026-11-23). `automation_gates` migration 0037 was applied to the
live work.db with a two-state CHECK ('gated','probing'); the shipped file later carried a
three-state CHECK ('retrying','gated','probing'). The applied checksum (32881d1...) no longer
matched the shipped file (b32ee9b...). `holon lint` would have caught it -- it compares recorded
vs shipped checksums -- but lint reads a checkout, not $HOLON_HOME, so the live instance ran the
edited migration's code against the stale constraint and `holon tick` crash-looped for two days
while `holon doctor` reported the schema clean.

K-1 moves the checksum comparison into one shared rule (db.edited_applied_migrations) that BOTH
lint and doctor call, and doctor runs it against the live databases. These tests are written
against the intended behaviour: doctor fails loud on an edited applied migration.

The rule itself (db.edited_applied_migrations) is tested here directly too, so the shared helper
is proven to detect a mismatch and to ignore the legitimate NULL-checksum baseline case.
"""
from __future__ import annotations

import unittest

from holon.core.db import checksum, edited_applied_migrations, migration_files
from tests.helpers import KernelCase


class TheSharedChecksumRule(unittest.TestCase):
    """db.edited_applied_migrations: the one rule, tested at its own seam."""

    def setUp(self):
        import sqlite3
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            "CREATE TABLE schema_migrations (name TEXT PRIMARY KEY, applied_at TEXT, checksum TEXT)")

    def tearDown(self):
        self.conn.close()

    def test_a_matching_checksum_is_not_a_mismatch(self):
        f = migration_files("work")[0]
        self.conn.execute("INSERT INTO schema_migrations VALUES (?,?,?)",
                          (f.name, "now", checksum(f.read_text())))
        self.assertEqual(edited_applied_migrations(self.conn, "work"), [])

    def test_a_null_checksum_is_not_a_mismatch(self):
        # applied before checksums existed: migrate() adopts the shipped baseline, not a mismatch
        f = migration_files("work")[0]
        self.conn.execute("INSERT INTO schema_migrations VALUES (?,?,?)", (f.name, "now", None))
        self.assertEqual(edited_applied_migrations(self.conn, "work"), [])

    def test_an_edited_checksum_is_a_mismatch(self):
        f = migration_files("work")[0]
        self.conn.execute("INSERT INTO schema_migrations VALUES (?,?,?)",
                          (f.name, "now", "deadbeef" * 8))  # not the shipped file's checksum
        got = edited_applied_migrations(self.conn, "work")
        self.assertEqual([n for n, _ in got], [f.name])

    def test_no_ledger_is_not_a_mismatch(self):
        # a fresh connection with no schema_migrations table: nothing applied, nothing edited
        import sqlite3
        bare = sqlite3.connect(":memory:")
        try:
            self.assertEqual(edited_applied_migrations(bare, "work"), [])
        finally:
            bare.close()


class DoctorCatchesAnEditedAppliedMigration(KernelCase):
    """The live-outage class: doctor must report schema.migration on an edited applied migration."""

    def test_doctor_reports_an_edited_applied_migration(self):
        from holon.integrity import doctor
        k = self.k
        # Corrupt the recorded checksum of an applied migration in the live work.db, so the
        # recorded checksum no longer matches the shipped file -- exactly the live defect.
        f = migration_files("work")[0]
        k.wconn.execute("UPDATE schema_migrations SET checksum=? WHERE name=?",
                        ("deadbeef" * 8, f.name))
        k.wconn.commit()
        findings = doctor.run(k)
        hits = [x for x in findings
                if x.get("check") == "schema.migration" and f.name in str(x.get("message", ""))]
        self.assertTrue(hits, f"doctor must flag the edited applied migration {f.name}; "
                              f"got checks: {sorted({x.get('check') for x in findings})}")
        self.assertTrue(any(x.get("severity") == "error" for x in hits),
                        "an edited applied migration is an error (it crashes code that writes the new shape)")

    def test_doctor_is_silent_on_a_clean_schema(self):
        from holon.integrity import doctor
        k = self.k
        findings = doctor.run(k)
        hits = [x for x in findings if x.get("check") == "schema.migration"]
        self.assertEqual(hits, [], f"a clean schema must raise no schema.migration; got {hits}")


if __name__ == "__main__":
    unittest.main()