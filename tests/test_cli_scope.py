"""Wave-3 C-05 — universal `--scope`/`--shard` across the operational CLI.

Proves a scoped invocation opens the TARGET shard's work DB (never holding.db
by accident), that reads and writes both work, that the `--shard` alias and
the flag's position after the subcommand both resolve, and that an unknown or
malformed scope fails closed with exit 2.
"""
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from holon.cli import main
from holon.core.paths import Home
from holon.core.topology import TopologyPaths
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture


def _home(root: Path) -> Home:
    init_workspace(root, init_git=False)
    scaffold_venture(root, "alpha", init_git=False)
    (root / "holon.toml").write_text(
        '[healing]\ndoctor_every_min = 0\nallow_unisolated_exec = true\n')
    return Home(root)


def _rows(db: Path, sql: str, args=()) -> list[tuple]:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


class CliScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-scope-"))
        self._old = os.environ.get("HOLON_CHAIR_KEY_FILE")
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(self.tmp / "keys" / "chair.key")
        (self.tmp / "keys").mkdir()
        self.home = _home(self.tmp / "ws")
        self.tp = TopologyPaths(self.home.root)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("HOLON_CHAIR_KEY_FILE", None)
        else:
            os.environ["HOLON_CHAIR_KEY_FILE"] = self._old

    def cli(self, *argv) -> int:
        return main(["--home", str(self.home.root), *argv])

    # ── writes land on the target shard ──────────────────────────────────
    def test_task_add_writes_venture_shard_not_holding(self):
        rc = self.cli("--scope", "venture:alpha", "task", "add", "Scoped work",
                      "--intent", "prove the shard", "--json")
        self.assertEqual(rc, 0)
        vdb, hdb = self.tp.venture_db("alpha"), self.tp.holding_db
        self.assertEqual(_rows(vdb, "SELECT COUNT(*) FROM tasks WHERE stage IS NULL")[0][0], 1)
        holding_works = (_rows(hdb, "SELECT COUNT(*) FROM tasks WHERE stage IS NULL")[0][0]
                         if hdb.exists() else 0)
        self.assertEqual(holding_works, 0)

    def test_task_list_reads_venture_shard(self):
        self.cli("--scope", "venture:alpha", "task", "add", "On alpha",
                 "--intent", "i", "--json")
        self.cli("task", "add", "On holding", "--intent", "i", "--json")
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.cli("--json", "task", "list", "--scope", "venture:alpha")
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("On alpha", out)
        self.assertNotIn("On holding", out)

    # ── reads across families ────────────────────────────────────────────
    def test_readonly_families_on_scope(self):
        for argv in (["emp", "list"], ["events"], ["schedule", "list"],
                     ["approval", "triage"], ["observe", "summary"],
                     ["window"], ["digest"], ["plan", "queue"]):
            with self.subTest(argv=argv):
                self.assertEqual(self.cli(*argv, "--scope", "venture:alpha"), 0)

    # ── spellings and positions ──────────────────────────────────────────
    def test_shard_alias_and_post_subcommand_flag(self):
        self.assertEqual(self.cli("--shard", "venture:alpha", "emp", "list"), 0)
        self.assertEqual(self.cli("emp", "list", "--shard", "venture:alpha"), 0)
        self.assertEqual(self.cli("emp", "list", "--scope", "venture:alpha"), 0)

    def test_default_stays_holding(self):
        self.assertEqual(self.cli("task", "add", "Holding work", "--intent", "i", "--json"), 0)
        hdb = self.tp.holding_db
        self.assertEqual(_rows(hdb, "SELECT COUNT(*) FROM tasks WHERE title='Holding work'")[0][0], 1)
        vdb = self.tp.venture_db("alpha")
        on_venture = (_rows(vdb, "SELECT COUNT(*) FROM tasks WHERE title='Holding work'")[0][0]
                      if vdb.exists() else 0)
        self.assertEqual(on_venture, 0)

    # ── fail closed ──────────────────────────────────────────────────────
    def test_unknown_scope_exit_2(self):
        self.assertEqual(self.cli("task", "list", "--scope", "venture:nope"), 2)
        self.assertEqual(self.cli("task", "list", "--scope", "bogus"), 2)
        self.assertEqual(self.cli("task", "list", "--scope", "venture:BAD SLUG"), 2)

    def test_scope_on_legacy_single_home_refused(self):
        legacy = self.tmp / "legacy"
        legacy.mkdir()
        home = Home(legacy)
        home.config_file.write_text('[healing]\ndoctor_every_min = 0\n')
        from holon.execution.service import Kernel
        k = Kernel(home)
        k.close()
        rc = main(["--home", str(legacy), "task", "list", "--scope", "venture:alpha"])
        self.assertEqual(rc, 2)

    def test_readonly_mode_on_scope(self):
        self.cli("--scope", "venture:alpha", "task", "add", "RO check",
                 "--intent", "i", "--json")
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.cli("--mode", "ro", "task", "list", "--scope", "venture:alpha", "--json")
        self.assertEqual(rc, 0)
        self.assertIn("RO check", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
