"""Sprint 1 Task 1.3 — git-first incremental backups for `multi_repo` homes.

`mode="auto"` picks `incremental` on a multi_repo home and `full` on a
legacy_single one; `full`/`incremental` force the shape. The incremental copy
carries repo bundles + dirty patches, SQLite online snapshots of every
`var/db/**.db` plus the kernel's work/memory connections, and the non-repo
instance trees — and `restore` round-trips the databases and trees while
leaving git history as a deliberate operator step.
"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from holon.core.paths import Home
from holon.core.topology import TopologyPaths
from holon.execution.service import Kernel
from holon.integrity import backup as B
from holon.planes.platform import topology_scaffold


def _git_commit_all(repo: Path) -> None:
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "init"], cwd=repo, check=True, capture_output=True)


def _multi_repo_kernel(root: Path) -> tuple[Home, Kernel]:
    topology_scaffold.init_workspace(root, init_git=True)
    topology_scaffold.scaffold_venture(root, "acme-labs", init_git=True)
    # `init_git` only runs `git init` — the bundle needs at least one commit.
    for repo in (root / "holding", root / "ventures" / "acme-labs"):
        _git_commit_all(repo)
    home = Home(root)
    return home, Kernel(home)


class IncrementalBackupTests(unittest.TestCase):
    def test_auto_mode_picks_incremental_on_multi_repo(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "home"
            home, k = _multi_repo_kernel(root)
            try:
                with tempfile.TemporaryDirectory() as bd:
                    out = B.backup(k, bd, mode="auto")
                    self.assertEqual(out.get("mode"), "incremental")
                    man = __import__("json").loads(
                        (Path(out["path"]) / "manifest.json").read_text())
                    self.assertEqual(man["mode"], "incremental")
                    self.assertTrue(man["complete"], man["failures"])
            finally:
                k.close()

    def test_auto_mode_keeps_full_on_legacy_single(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "home"
            root.mkdir(parents=True)
            (root / "holon.toml").write_text("[instance]\nname='t'\n")
            (root / "departments").mkdir()
            home = Home(root)
            k = Kernel(home)
            try:
                with tempfile.TemporaryDirectory() as bd:
                    out = B.backup(k, bd, mode="auto")
                    self.assertNotEqual(out.get("mode"), "incremental")
                    man = __import__("json").loads(
                        (Path(out["path"]) / "manifest.json").read_text())
                    self.assertEqual(man.get("mode"), "full")
                    self.assertTrue((Path(out["path"]) / "work.db").exists())
            finally:
                k.close()

    def test_incremental_carries_bundles_dbs_and_round_trips(self):
        with tempfile.TemporaryDirectory() as td:
            src_root = Path(td) / "src"
            home, k = _multi_repo_kernel(src_root)
            try:
                # A marker row in the holding shard and a file in a non-repo tree.
                k.wconn.execute("CREATE TABLE IF NOT EXISTS sprint1_marker(x TEXT)")
                k.wconn.execute("INSERT INTO sprint1_marker VALUES ('held')")
                (src_root / "capabilities" / "notes").mkdir(parents=True, exist_ok=True)
                (src_root / "capabilities" / "notes" / "keep.txt").write_text("carry me\n")
                bd = Path(td) / "bk"
                bd.mkdir()
                out = B.backup(k, str(bd), mode="incremental")
                self.assertTrue(out["complete"], out["failures"])
                bdir = Path(out["path"])
                man = __import__("json").loads((bdir / "manifest.json").read_text())
                # Every scaffolded repo with commits produced a bundle.
                for ns in ("holding", "venture:acme-labs"):
                    self.assertIn(ns, man["repos"])
                    self.assertTrue(man["repos"][ns]["bundle"].endswith(".bundle"))
                    bundle = bdir / man["repos"][ns]["bundle"]
                    self.assertTrue(bundle.is_file())
                    v = subprocess.run(["git", "bundle", "verify", str(bundle)],
                                       capture_output=True, text=True)
                    self.assertEqual(v.returncode, 0, v.stderr)
                # DB snapshots cover the holding shard and memory store.
                self.assertIn("var/db/holding.db", man["dbs"])
                self.assertTrue((bdir / "dbs" / "var" / "db" / "holding.db").is_file())
                # Non-repo tree carried; .git and var/db raw files were not.
                self.assertTrue((bdir / "capabilities" / "notes" / "keep.txt").is_file())
                self.assertFalse((bdir / "var" / "db" / "holding.db").exists())
                self.assertFalse((bdir / "holding" / ".git").exists())
            finally:
                k.close()

            # Round-trip into a fresh multi_repo home.
            dst_root = Path(td) / "dst"
            _, k2 = _multi_repo_kernel(dst_root)
            try:
                r = B.restore(k2, out["path"])
                self.assertEqual(r["mode"], "incremental")
                self.assertIn("var/db/holding.db", r["dbs"])
                row = k2.wconn.execute("SELECT x FROM sprint1_marker").fetchone()
                self.assertEqual(row[0], "held")
                self.assertTrue((dst_root / "capabilities" / "notes" / "keep.txt").is_file())
                # Bundles are reported, not auto-applied.
                self.assertIn("venture:acme-labs", r["repos"])
            finally:
                k2.close()

    def test_zero_commit_repo_warns_cleanly_not_fails(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "home"
            topology_scaffold.init_workspace(root, init_git=True)
            # A repo dir with .git but no commits.
            empty = root / "ventures" / "empty-repo"
            empty.mkdir(parents=True)
            subprocess.run(["git", "init", "-q"], cwd=empty, check=True)
            home = Home(root)
            k = Kernel(home)
            try:
                with tempfile.TemporaryDirectory() as bd:
                    out = B.backup(k, bd, mode="incremental")
                    man = __import__("json").loads(
                        (Path(out["path"]) / "manifest.json").read_text())
                    self.assertIn("venture:empty-repo", man["repos"])
                    self.assertIn("warning", man["repos"]["venture:empty-repo"])
                    self.assertTrue(out["complete"], out["failures"])
            finally:
                k.close()

    def test_incremental_carries_runtime_aux_stores_and_with_runs(self):
        """Sprint 2: the git-first copy must not lose what `full` carries.

        `execution/` is a runtime tree, so incremental mode skipped it whole —
        including the AOS aux stores (budgets / claims / commands /
        validation_cache) the full mode snapshots by name, and `--with-runs`
        was silently ignored. Both are parity defects, guarded here.
        """
        import sqlite3
        with tempfile.TemporaryDirectory() as td:
            src_root = Path(td) / "src"
            home, k = _multi_repo_kernel(src_root)
            try:
                rt = src_root / "execution" / "runtime"
                rt.mkdir(parents=True, exist_ok=True)
                for name in ("budgets.sqlite3", "claims.sqlite3"):
                    c = sqlite3.connect(rt / name)
                    c.execute("CREATE TABLE t(x TEXT)")
                    c.execute("INSERT INTO t VALUES ('aux')")
                    c.commit()
                    c.close()
                run_dir = rt / "runs" / "run-1"
                run_dir.mkdir(parents=True)
                (run_dir / "result.txt").write_text("ran\n")
                bd = Path(td) / "bk"
                bd.mkdir()
                out = B.backup(k, str(bd), mode="incremental", with_runs=True)
                self.assertTrue(out["complete"], out["failures"])
                bdir = Path(out["path"])
                man = __import__("json").loads((bdir / "manifest.json").read_text())
                self.assertIn("execution/runtime/budgets.sqlite3", man["dbs"])
                self.assertIn("execution/runtime/claims.sqlite3", man["dbs"])
                self.assertTrue((bdir / "dbs" / "execution" / "runtime"
                                 / "budgets.sqlite3").is_file())
                self.assertTrue((bdir / "execution" / "runtime" / "runs"
                                 / "run-1" / "result.txt").is_file())
            finally:
                k.close()

            dst_root = Path(td) / "dst"
            _, k2 = _multi_repo_kernel(dst_root)
            try:
                r = B.restore(k2, out["path"])
                self.assertIn("execution/runtime/budgets.sqlite3", r["dbs"])
                c = sqlite3.connect(dst_root / "execution" / "runtime"
                                    / "budgets.sqlite3")
                try:
                    self.assertEqual(c.execute("SELECT x FROM t").fetchone()[0],
                                     "aux")
                finally:
                    c.close()
            finally:
                k2.close()

    def test_forced_full_still_works_on_multi_repo(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "home"
            home, k = _multi_repo_kernel(root)
            try:
                with tempfile.TemporaryDirectory() as bd:
                    out = B.backup(k, bd, mode="full")
                    man = __import__("json").loads(
                        (Path(out["path"]) / "manifest.json").read_text())
                    self.assertEqual(man.get("mode"), "full")
            finally:
                k.close()


if __name__ == "__main__":
    unittest.main()
