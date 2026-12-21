"""C.1 / C-09: the canonical memory.db migration to `var/db/memory/` and the
built-in 60-day floor for memory's append-only telemetry logs.

The migration is an online `.backup()` verified table-by-table; the legacy
`capabilities/memory/memory.db` is never touched. Retention defaults prune
`usage_log`/`recall_log`/`context_log` only — `items`, `episodes` and `links`
are not in any window.
"""
import sqlite3
import unittest
from pathlib import Path

from tests.helpers import KernelCase

from holon.capabilities import memory as mem
from holon.integrity import gc as gc_mod

OLD = "2020-01-01T00:00:00.000000Z"


class MemoryMigrateV2(KernelCase):
    def _seed(self):
        k = self.k
        k.memory.add_item("eng", "fact",
                          "the migration sentinel: frobnicate the flux capacitor twice",
                          "test:seed")
        k.memory.add_episode("eng", "an episode about frobnicate migration")
        k.mconn.execute(
            "INSERT INTO usage_log (item_id, run_id, ts) VALUES ('it_x','r_x',?)",
            (mem.now(),))
        k.mconn.commit()
        return k

    def test_dry_run_reports_and_writes_nothing(self):
        k = self._seed()
        src = mem.legacy_memory_path(self.home)
        before = src.read_bytes()
        out = mem.migrate_to_v2(self.home, apply=False)
        self.assertEqual(out["status"], "dry_run")
        self.assertTrue(out["source_integrity_ok"])
        self.assertIn("items", out["source_tables"])
        self.assertIn("items_fts", out["source_tables"])
        self.assertTrue(out["source_fts"]["items_fts"])
        self.assertFalse(out["source_fts"].get("match_error"))
        self.assertFalse(mem.v2_memory_path(self.home).exists(),
                         "a dry run must not create the shard")
        self.assertEqual(src.read_bytes(), before, "the legacy file is untouched")

    def test_apply_copies_verifies_and_preserves_legacy(self):
        k = self._seed()
        src = mem.legacy_memory_path(self.home)
        sconn = mem._open_ro(src)
        try:
            src_counts = mem.memory_table_counts(sconn)
        finally:
            sconn.close()
        out = mem.migrate_to_v2(self.home, apply=True)
        self.assertEqual(out["status"], "migrated")
        self.assertTrue(out["verified"], out.get("verification"))
        dst = mem.v2_memory_path(self.home)
        self.assertTrue(dst.is_file())
        # the shard answers the same questions: exact counts and a live FTS MATCH
        conn = mem._open_ro(dst)
        try:
            self.assertEqual(mem.memory_table_counts(conn), src_counts)
            row = conn.execute(
                "SELECT rowid FROM items_fts WHERE items_fts MATCH ? LIMIT 1",
                ('"frobnicate"',)).fetchone()
            self.assertIsNotNone(row, "the FTS index survived the copy")
        finally:
            conn.close()
        # legacy stays as the quarantine copy — byte-identical, never deleted
        self.assertTrue(src.is_file())
        sconn = mem._open_ro(src)
        try:
            self.assertEqual(mem.memory_table_counts(sconn), src_counts)
        finally:
            sconn.close()
        # idempotent re-run: verifies, never re-copies
        again = mem.migrate_to_v2(self.home, apply=True)
        self.assertEqual(again["status"], "already_present")
        self.assertTrue(again["verified"])

    def test_nothing_to_migrate_on_a_home_without_legacy_db(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            out = mem.migrate_to_v2(Path(td), apply=True)
            self.assertEqual(out["status"], "nothing_to_migrate")
            self.assertFalse((Path(td) / "var").exists())

    def test_home_memory_db_prefers_the_shard_once_it_exists(self):
        """In a multi_repo home the v2 shard wins `Home.memory_db`; in
        legacy_single the property is unchanged (the shard is still written,
        the layout decides who reads it)."""
        k = self._seed()
        (self.home.root / "ventures").mkdir()
        self.assertEqual(self.home.memory_db, mem.legacy_memory_path(self.home),
                         "before migration, multi_repo still reads the legacy file")
        mem.migrate_to_v2(self.home, apply=True)
        self.assertEqual(self.home.memory_db, mem.v2_memory_path(self.home),
                         "after migration the kernel reads the v2 shard")


class MemoryRetentionFloor(KernelCase):
    """C-09: with NO `[memory] log_retention_d` and no `[retention] *_days` named,
    the three telemetry logs get the built-in 60-day window; episodes, items
    and links are never in a window."""

    def _seed_logs(self):
        mc = self.k.mconn
        mc.execute("INSERT INTO usage_log (item_id, run_id, ts) VALUES ('it_old','r',?)",
                   (OLD,))
        mc.execute("INSERT INTO usage_log (item_id, run_id, ts) VALUES ('it_new','r',?)",
                   (mem.now(),))
        mc.execute("INSERT INTO recall_log (id, ts, question, items) VALUES ('rc_old',?,'q',1)",
                   (OLD,))
        mc.execute("INSERT INTO recall_log (id, ts, question, items) VALUES ('rc_new',?,'q',1)",
                   (mem.now(),))
        mc.execute("INSERT INTO context_log (run_id, ts, chars, budget, sections)"
                   " VALUES ('run_old',?,10,100,'{}')", (OLD,))
        mc.execute("INSERT INTO context_log (run_id, ts, chars, budget, sections)"
                   " VALUES ('run_new',?,10,100,'{}')", (mem.now(),))
        mc.execute("INSERT INTO episodes (id, scope, ts, digest) VALUES ('ep_old','s',?,'d')",
                   (OLD,))
        mc.commit()

    def test_builtin_floor_prunes_logs_and_spares_episodes_items(self):
        from holon.integrity import gc
        self._seed_logs()
        item_count = self.k.mconn.execute("SELECT count(*) FROM items").fetchone()[0]
        p = gc.plan(self.k)
        ml = p["memory_logs"]
        self.assertEqual(ml["usage_log"]["days"], mem.BUILTIN_LOG_RETENTION_D)
        self.assertEqual(ml["recall_log"]["days"], mem.BUILTIN_LOG_RETENTION_D)
        self.assertEqual(ml["context_log"]["days"], mem.BUILTIN_LOG_RETENTION_D)
        self.assertEqual(ml["episodes"]["days"], 0,
                         "episodes is knowledge, not telemetry — never in the built-in floor")
        self.assertEqual(ml["usage_log"]["rows"], 1)
        self.assertEqual(ml["recall_log"]["rows"], 1)
        self.assertEqual(ml["context_log"]["rows"], 1)
        self.assertEqual(ml["episodes"]["rows"], 0)
        (self.k.home.root / "backups").mkdir(parents=True, exist_ok=True)
        self.k.config["retention"]["backup_max_age_days"] = 0
        out = gc.apply(self.k, p, force=True)
        self.assertEqual(out["memory_logs"]["usage_log"]["rows"], 1)
        mc = self.k.mconn
        self.assertEqual(mc.execute(
            "SELECT count(*) FROM usage_log WHERE item_id='it_old'").fetchone()[0], 0)
        self.assertEqual(mc.execute(
            "SELECT count(*) FROM usage_log WHERE item_id='it_new'").fetchone()[0], 1)
        self.assertEqual(mc.execute(
            "SELECT count(*) FROM episodes WHERE id='ep_old'").fetchone()[0], 1,
            "the old episode survives: no window covers it")
        self.assertEqual(mc.execute("SELECT count(*) FROM items").fetchone()[0],
                         item_count, "items are never pruned")

    def test_explicit_log_retention_d_opts_out_of_the_floor(self):
        from holon.integrity import gc
        self._seed_logs()
        text = self.home.config_file.read_text()
        text += "\n[memory]\nlog_retention_d = 0\n"
        self.home.config_file.write_text(text)
        p = gc.plan(self.k)["memory_logs"]
        self.assertEqual(p["usage_log"]["days"], 0,
                         "an explicit log_retention_d = 0 is the operator owning "
                         "the windows — the built-in floor stays out")
        self.assertEqual(p["episodes"]["days"], 0)

    def test_per_table_window_still_wins_over_the_floor(self):
        from holon.integrity import gc
        self._seed_logs()
        self.k.config["retention"]["usage_log_days"] = 90
        p = gc.plan(self.k)["memory_logs"]
        self.assertEqual(p["usage_log"]["days"], 90)
        self.assertEqual(p["recall_log"]["days"], mem.BUILTIN_LOG_RETENTION_D,
                         "unnamed slots still get the floor")


if __name__ == "__main__":
    unittest.main()
