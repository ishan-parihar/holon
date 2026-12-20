"""Sprint 1 Task 1.1 — the two-home path cure.

Before the cure, `Home.work_db` was ALWAYS `execution/runtime/work.db`, even on a
`multi_repo` home whose real work store is the `var/db/holding.db` shard. The CLI
dispatch papered over it with `_use_holding`, but every other caller — a bare
`Kernel(home)`, `KernelPool`'s legacy arm, `Home.ensure()` — still resolved the
ghost path, which is how `~/holon/execution/runtime/work.db` grew beside the live
shard and how a checkout home accumulated instance state.

These tests pin:
  * multi_repo `work_db`/`memory_db` resolve under `var/db/`;
  * `legacy_single` paths are preserved exactly;
  * a populated legacy DB is never orphaned by an uninitialized shard;
  * a writable `Kernel` hard-refuses a kernel-checkout `HOLON_HOME`.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from holon.core.paths import Home, KernelCheckoutHomeError, looks_like_kernel_checkout


def _multi_repo_home(root: Path) -> Path:
    """The minimum a `layout_mode() == "multi_repo"` home needs."""
    (root / "holding" / "holding.toml").parent.mkdir(parents=True, exist_ok=True)
    (root / "holding" / "holding.toml").write_text(
        '[holding]\nname = "t"\nlayout = "multi_repo"\n')
    (root / "holon.toml").write_text("[instance]\nname = 't'\n")
    return root


def _legacy_home(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "holon.toml").write_text("[instance]\nname = 't'\n")
    (root / "departments").mkdir(exist_ok=True)
    return root


def _touch_db(path: Path, *, migrations: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS t(x INT)")
        if migrations:
            conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations(name TEXT)")
        conn.commit()
    finally:
        conn.close()


class MultiRepoResolutionTests(unittest.TestCase):
    def test_work_db_and_memory_db_resolve_under_var_db(self):
        with tempfile.TemporaryDirectory() as td:
            root = _multi_repo_home(Path(td) / "home")
            root.mkdir(parents=True, exist_ok=True)
            home = Home(root)
            self.assertEqual(home.work_db, root / "var" / "db" / "holding.db")
            self.assertEqual(home.memory_db, root / "var" / "db" / "memory" / "memory.db")

    def test_ensure_creates_no_ghost_work_db_or_legacy_memory_dir(self):
        with tempfile.TemporaryDirectory() as td:
            root = _multi_repo_home(Path(td) / "home")
            root.mkdir(parents=True, exist_ok=True)
            home = Home(root)
            home.ensure()
            self.assertFalse((root / "execution" / "runtime" / "work.db").exists(),
                             "multi_repo ensure() must not plant the ghost work.db")
            self.assertFalse((root / "capabilities" / "memory").exists(),
                             "multi_repo memory_db lives under var/db/, not capabilities/")
            # The shard parents the kernel actually needs are the ones created.
            self.assertTrue((root / "var" / "db" / "memory").is_dir())

    def test_initialized_shard_wins_over_legacy_work_db(self):
        """The live shape: var/db/holding.db migrated, ghost work.db still on disk."""
        with tempfile.TemporaryDirectory() as td:
            root = _multi_repo_home(Path(td) / "home")
            root.mkdir(parents=True, exist_ok=True)
            _touch_db(root / "var" / "db" / "holding.db", migrations=True)
            _touch_db(root / "execution" / "runtime" / "work.db", migrations=True)
            home = Home(root)
            self.assertEqual(home.work_db, root / "var" / "db" / "holding.db")

    def test_uninitialized_shard_does_not_orphan_legacy_work_db(self):
        """A half-migration (shard exists, never migrated; legacy holds the rows)
        must keep answering the legacy file — opening the empty shard would hide
        every row the organization has."""
        with tempfile.TemporaryDirectory() as td:
            root = _multi_repo_home(Path(td) / "home")
            root.mkdir(parents=True, exist_ok=True)
            _touch_db(root / "var" / "db" / "holding.db", migrations=False)
            legacy = root / "execution" / "runtime" / "work.db"
            _touch_db(legacy, migrations=True)
            home = Home(root)
            self.assertEqual(home.work_db, legacy)

    def test_legacy_work_db_wins_while_shard_absent(self):
        with tempfile.TemporaryDirectory() as td:
            root = _multi_repo_home(Path(td) / "home")
            root.mkdir(parents=True, exist_ok=True)
            legacy = root / "execution" / "runtime" / "work.db"
            _touch_db(legacy)
            home = Home(root)
            self.assertEqual(home.work_db, legacy)

    def test_existing_legacy_memory_db_wins_until_shard_exists(self):
        """The live shape: the 166 MB memory.db is still at capabilities/memory/."""
        with tempfile.TemporaryDirectory() as td:
            root = _multi_repo_home(Path(td) / "home")
            root.mkdir(parents=True, exist_ok=True)
            legacy_mem = root / "capabilities" / "memory" / "memory.db"
            _touch_db(legacy_mem)
            home = Home(root)
            self.assertEqual(home.memory_db, legacy_mem)
            # Once the store moves under var/db/memory/, the shard path wins.
            _touch_db(root / "var" / "db" / "memory" / "memory.db")
            self.assertEqual(home.memory_db, root / "var" / "db" / "memory" / "memory.db")


class LegacySinglePreservedTests(unittest.TestCase):
    def test_legacy_paths_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            root = _legacy_home(Path(td) / "home")
            root.mkdir(parents=True, exist_ok=True)
            home = Home(root)
            self.assertEqual(home.work_db, root / "execution" / "runtime" / "work.db")
            self.assertEqual(home.memory_db,
                             root / "capabilities" / "memory" / "memory.db")


class KernelCheckoutRefusalTests(unittest.TestCase):
    def _fake_checkout(self, root: Path) -> Path:
        """The three markers `looks_like_kernel_checkout` requires."""
        (root / "holon" / "migrations").mkdir(parents=True)
        (root / "holon" / "__init__.py").write_text("")
        (root / "pyproject.toml").write_text("[project]\nname='holon'\n")
        return root

    def test_looks_like_kernel_checkout_shape(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertTrue(looks_like_kernel_checkout(self._fake_checkout(Path(td) / "co")))
            self.assertFalse(looks_like_kernel_checkout(Path(td) / "instance"))

    def test_writable_kernel_refuses_checkout_home(self):
        from holon.execution.service import Kernel
        with tempfile.TemporaryDirectory() as td:
            root = self._fake_checkout(Path(td) / "co")
            root.mkdir(parents=True, exist_ok=True)
            with self.assertRaises(KernelCheckoutHomeError):
                Kernel(Home(root))
            # The refusal is a HomeNotSet subclass: the CLI answers exit 2.
            from holon.core.paths import HomeNotSet
            self.assertTrue(issubclass(KernelCheckoutHomeError, HomeNotSet))
            # And nothing was created inside the "checkout".
            self.assertFalse((root / "execution").exists())
            self.assertFalse((root / "capabilities").exists())

    def test_readonly_kernel_may_probe_checkout_home(self):
        from holon.execution.service import Kernel
        with tempfile.TemporaryDirectory() as td:
            root = self._fake_checkout(Path(td) / "co")
            root.mkdir(parents=True, exist_ok=True)
            # readonly=True skips ensure/migrations; db.connect(mode=ro) fails on a
            # missing file, so give it empty DBs to open — the point is the guard
            # does not fire for probes.
            _touch_db(root / "var" / "db" / "holding.db")
            _touch_db(root / "capabilities" / "memory" / "memory.db")
            k = Kernel(Home(root), readonly=True,
                       work_db_path=root / "var" / "db" / "holding.db")
            try:
                self.assertTrue(k.readonly)
            finally:
                k.close()

    def test_env_flag_lifts_refusal_for_tempfile_copies(self):
        from holon.execution.service import Kernel
        with tempfile.TemporaryDirectory() as td:
            root = self._fake_checkout(Path(td) / "co")
            root.mkdir(parents=True, exist_ok=True)
            with mock.patch.dict(os.environ, {"HOLON_ALLOW_CHECKOUT_HOME": "1"}):
                k = Kernel(Home(root))
                try:
                    self.assertFalse(k.readonly)
                finally:
                    k.close()


if __name__ == "__main__":
    unittest.main()
