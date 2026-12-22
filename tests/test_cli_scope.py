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


class RunScopeEnvTests(unittest.TestCase):
    """HOLON_SCOPE: the shard a scoped run lives on, stamped into the body's env.

    Measured live 2026-12-22: every `holon`/`holon_submit` call an isolated venture body
    made resolved its run token against the HOLDING shard only, so `whoami`, `submit` and
    every MCP tool answered `run token is unknown or its run has ended` — and an approve
    run, which cannot write result.json under its lockdown seat, failed outright.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-run-scope-"))
        self._old = os.environ.get("HOLON_CHAIR_KEY_FILE")
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(self.tmp / "keys" / "chair.key")
        (self.tmp / "keys").mkdir()
        from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture
        init_workspace(self.tmp / "ws", init_git=False)
        scaffold_venture(self.tmp / "ws", "alpha", init_git=False)
        (self.tmp / "ws" / "holon.toml").write_text(
            '[healing]\ndoctor_every_min = 0\nallow_unisolated_exec = true\n')
        self.home = Home(self.tmp / "ws")
        self.tp = TopologyPaths(self.home.root)
        self._scope_env = os.environ.get("HOLON_SCOPE")
        os.environ.pop("HOLON_SCOPE", None)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("HOLON_CHAIR_KEY_FILE", None)
        else:
            os.environ["HOLON_CHAIR_KEY_FILE"] = self._old
        if self._scope_env is None:
            os.environ.pop("HOLON_SCOPE", None)
        else:
            os.environ["HOLON_SCOPE"] = self._scope_env

    def cli(self, *argv) -> int:
        from holon.cli import main
        return main(["--home", str(self.home.root), *argv])

    def _brief(self, shard):
        return {"run_id": "run_1", "task_id": "tsk_1", "stage": "approve",
                "brief_md": str(self.home.run_dir("run_1") / "BRIEF.md"),
                "result_path": str(self.home.run_dir("run_1") / "result.json"),
                "shard": shard}

    def test_run_env_stamps_scope_for_scoped_shard(self):
        from holon.execution import drivers
        env = drivers.run_env(self.home, self._brief("venture:alpha"), token="hrt_t")
        self.assertEqual(env.get("HOLON_SCOPE"), "venture:alpha")

    def test_run_env_omits_scope_for_holding_and_legacy(self):
        from holon.execution import drivers
        for shard in (None, "holding", "legacy"):
            with self.subTest(shard=shard):
                brief = self._brief(shard)
                if shard is None:
                    brief.pop("shard")
                env = drivers.run_env(self.home, brief, token="hrt_t")
                self.assertNotIn("HOLON_SCOPE", env)

    def test_holon_scope_env_redirects_writes_to_the_shard(self):
        os.environ["HOLON_SCOPE"] = "venture:alpha"
        rc = self.cli("task", "add", "Via env scope", "--intent", "i", "--json")
        self.assertEqual(rc, 0)
        vdb, hdb = self.tp.venture_db("alpha"), self.tp.holding_db
        self.assertEqual(_rows(vdb, "SELECT COUNT(*) FROM tasks WHERE title='Via env scope'")[0][0], 1)
        holding = (_rows(hdb, "SELECT COUNT(*) FROM tasks WHERE title='Via env scope'")[0][0]
                   if hdb.exists() else 0)
        self.assertEqual(holding, 0)

    def test_explicit_scope_flag_beats_the_env(self):
        os.environ["HOLON_SCOPE"] = "venture:alpha"
        rc = self.cli("--scope", "holding", "task", "add", "Flag wins",
                      "--intent", "i", "--json")
        self.assertEqual(rc, 0)
        hdb = self.tp.holding_db
        self.assertEqual(_rows(hdb, "SELECT COUNT(*) FROM tasks WHERE title='Flag wins'")[0][0], 1)

    def test_broker_argv_carries_holon_scope(self):
        from holon.execution import isolation
        os.environ["HOLON_SCOPE"] = "venture:alpha"
        self.assertEqual(isolation._scope_argv(["task", "list"]),
                         ["--scope", "venture:alpha", "task", "list"])
        # an explicit selector — flag or command-owned --scope — is never overridden
        for argv in (["--scope", "venture:beta", "task", "list"],
                     ["task", "list", "--shard=venture:beta"],
                     ["permit", "propose", "--scope", "dept-x"]):
            with self.subTest(argv=argv):
                self.assertEqual(isolation._scope_argv(list(argv)), list(argv))
        os.environ.pop("HOLON_SCOPE")
        self.assertEqual(isolation._scope_argv(["task", "list"]), ["task", "list"])

    # ── the detached dispatch child inherits the spawning shard's scope ──
    def _spawn_env(self, shard_id, work_db):
        """The env `_spawn` hands its detached `holon dispatch` child, Popen stubbed."""
        from unittest import mock
        from holon.execution.service import Kernel
        k = Kernel(self.home, work_db_path=work_db, shard_id=shard_id)
        self.addCleanup(k.close)
        captured = {}

        class _Popen:
            def __init__(self, cmd, **kw):
                captured["cmd"], captured["env"] = cmd, kw.get("env")

            def poll(self):
                return 0

        with mock.patch("holon.execution.kernel_dispatch.subprocess.Popen", _Popen):
            self.assertTrue(k._spawn(["python3", "-m", "holon", "dispatch"]))
        return captured

    def test_detached_dispatch_child_carries_shard_scope(self):
        """Measured live 2026-12-22: `KernelPool.tick_all` ticks every shard kernel, but
        `_spawn` forked a bare `holon dispatch` with no scope — the child resolved
        holding.db while its dispatch row lived on the venture shard. Synced employees
        exist on both sides, so the child did not fail fast: it claimed HOLDING work
        under a venture schedule's dispatch-id, the shard row was reaped `crashed`,
        and the venture got nothing."""
        out = self._spawn_env("venture:alpha", self.tp.venture_db("alpha"))
        self.assertEqual(out["env"].get("HOLON_SCOPE"), "venture:alpha")

    def test_detached_dispatch_child_leaves_holding_unscoped(self):
        for shard_id, db in (("holding", self.tp.holding_db), (None, self.tp.holding_db)):
            with self.subTest(shard_id=shard_id):
                out = self._spawn_env(shard_id, db)
                self.assertNotIn("HOLON_SCOPE", out["env"])


if __name__ == "__main__":
    unittest.main()
