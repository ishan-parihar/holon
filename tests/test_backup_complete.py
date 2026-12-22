"""Wave-1 Track 3 — the backup P0 holes, guarded.

The 2026-12 audit measured a restore that could not sign as the Chair, could not
reach the dashboard, and silently lost five of six runtime aux stores plus every
database no fixed list named (`trajectory.db`, `ad/index.db`, venture-internal
stores). These tests pin the fix: all six aux stores, discovered DBs, the
`~/.config/holon/` + `web_auth.json` secrets bundle at 0700/0600, `var/reports/`,
and a clean `restore` round-trip — in BOTH backup modes.
"""

from __future__ import annotations

import json
import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path

from holon.core.paths import Home
from holon.execution.service import Kernel
from holon.integrity import backup as B
from holon.planes.platform import topology_scaffold

from tests.test_backup_incremental import _git_commit_all, _multi_repo_kernel


def _legacy_kernel(root: Path) -> tuple[Home, Kernel]:
    root.mkdir(parents=True, exist_ok=True)
    (root / "holon.toml").write_text("[instance]\nname='t'\n")
    (root / "departments").mkdir()
    # A full-mode backup reports "carried nothing" for an EMPTY tree — give the
    # fixture trees a file each so `complete` means what the test asserts.
    (root / "departments" / "dept.toml").write_text("[dept]\nname='d'\n")
    home = Home(root)
    k = Kernel(home)
    cfg = root / "config"
    if cfg.is_dir():
        (cfg / "seed.txt").write_text("cfg\n")
    return home, k


def _sqlite_db(path: Path, table: str = "t", value: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute(f"CREATE TABLE IF NOT EXISTS {table}(v TEXT)")
        conn.execute(f"INSERT INTO {table} VALUES (?)", (value,))
        conn.commit()
    finally:
        conn.close()


def _seed_instance_extras(root: Path) -> None:
    """The stores the audit found outside every snapshot."""
    rt = root / "execution" / "runtime"
    rt.mkdir(parents=True, exist_ok=True)
    for name in B.RUNTIME_AUX_STORES:
        _sqlite_db(rt / name, "aux", name)
    _sqlite_db(root / "capabilities" / "strategy" / "sub-systems" / "trajectory"
               / "data" / "trajectory.db", "traj", "traj-row")
    _sqlite_db(root / "ad" / "index.db", "ad", "ad-row")
    _sqlite_db(root / "ventures" / "acme-labs" / "kb" / "company_index.db",
               "venture", "venture-row")
    _sqlite_db(root / "var" / "db" / "extra_shard.db", "shard", "shard-row")
    (root / "var" / "reports").mkdir(parents=True, exist_ok=True)
    (root / "var" / "reports" / "weekly.md").write_text("report\n")
    (root / "web_auth.json").write_text(json.dumps({"users": {"chair": {"hash": "x"}}}))


def _seed_secrets_home(sec_home: Path) -> None:
    keys = sec_home / "keys"
    keys.mkdir(parents=True)
    os.chmod(keys, 0o700)
    (sec_home / "chair.key").write_text("hck_test\n")
    os.chmod(sec_home / "chair.key", 0o600)
    (sec_home / "model.key").write_text("model-secret\n")
    (sec_home / "loo.env").write_text("LOO_TOKEN=x\n")
    (keys / "inst.chair").write_text("hck_emp\n")
    os.chmod(keys / "inst.chair", 0o600)


class BackupCompleteFullTests(unittest.TestCase):
    """`mode="full"` on a legacy_single home carries everything the audit missed."""

    def test_full_backup_carries_aux_dbs_secrets_reports(self):
        with tempfile.TemporaryDirectory() as td:
            src_root = Path(td) / "src"
            home, k = _legacy_kernel(src_root)
            sec_src = Path(td) / "sec-src"
            try:
                _seed_instance_extras(src_root)
                _seed_secrets_home(sec_src)
                bd = Path(td) / "bk"
                bd.mkdir()
                out = B.backup(k, str(bd), mode="full", secrets_home=sec_src)
                self.assertTrue(out["complete"], out["failures"])
                bdir = Path(out["path"])
                man = json.loads((bdir / "manifest.json").read_text())
                self.assertEqual(man["secrets_bundle_mode"],
                                 "local-0700-unencrypted")
                # All six aux stores at the backup root.
                for name in B.RUNTIME_AUX_STORES:
                    self.assertTrue((bdir / name).is_file(), name)
                # Discovered DBs under dbs/ at home-relative paths.
                for rel in ("execution/runtime/budgets.sqlite3",
                            "capabilities/strategy/sub-systems/trajectory/data/trajectory.db",
                            "ad/index.db",
                            "ventures/acme-labs/kb/company_index.db",
                            "var/db/extra_shard.db"):
                    snap = bdir / "dbs" / rel
                    if rel.startswith("execution/runtime/"):
                        # aux stores are discovered too? no — prefix-skipped; the
                        # root copy is their carrier in full mode
                        continue
                    self.assertTrue(snap.is_file(), rel)
                    self.assertIn(rel, man["dbs"])
                # Secrets bundle: dir 0700, files 0600.
                sec = bdir / "secrets"
                self.assertTrue(sec.is_dir())
                self.assertEqual(stat.S_IMODE(sec.stat().st_mode), 0o700)
                for rel in ("config/holon/chair.key",
                            "config/holon/keys/inst.chair",
                            "config/holon/loo.env",
                            "web_auth.json"):
                    p = sec / rel
                    self.assertTrue(p.is_file(), rel)
                    self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o600, rel)
                # var/reports rode the var tree.
                self.assertTrue((bdir / "var" / "reports" / "weekly.md").is_file())
            finally:
                k.close()

            # Round-trip into a fresh legacy home + fresh secrets home.
            dst_root = Path(td) / "dst"
            _, k2 = _legacy_kernel(dst_root)
            sec_dst = Path(td) / "sec-dst"
            try:
                r = B.restore(k2, out["path"], secrets_home=sec_dst)
                self.assertFalse(r["partial"], r["failures"])
                # Aux stores restored at runtime dir.
                rt = dst_root / "execution" / "runtime"
                for name in B.RUNTIME_AUX_STORES:
                    p = rt / name
                    self.assertTrue(p.is_file(), name)
                    conn = sqlite3.connect(p)
                    try:
                        self.assertEqual(
                            conn.execute("SELECT v FROM aux").fetchone()[0], name)
                    finally:
                        conn.close()
                # Discovered DBs restored at their home-relative paths.
                conn = sqlite3.connect(
                    dst_root / "capabilities" / "strategy" / "sub-systems"
                    / "trajectory" / "data" / "trajectory.db")
                try:
                    self.assertEqual(conn.execute("SELECT v FROM traj")
                                     .fetchone()[0], "traj-row")
                finally:
                    conn.close()
                conn = sqlite3.connect(dst_root / "ad" / "index.db")
                try:
                    self.assertEqual(conn.execute("SELECT v FROM ad")
                                     .fetchone()[0], "ad-row")
                finally:
                    conn.close()
                # work.db / memory.db came back through the kernel connections.
                self.assertEqual(k2.wconn.execute(
                    "SELECT name FROM schema_migrations LIMIT 1").fetchone() is not None,
                    True)
                # Secrets restored: config tree + web_auth at instance root.
                self.assertEqual((sec_dst / "chair.key").read_text(), "hck_test\n")
                self.assertTrue((sec_dst / "keys" / "inst.chair").is_file())
                self.assertEqual(stat.S_IMODE(
                    (sec_dst / "chair.key").stat().st_mode), 0o600)
                self.assertTrue((dst_root / "web_auth.json").is_file())
                self.assertTrue((dst_root / "var" / "reports" / "weekly.md").is_file())
            finally:
                k2.close()

    def test_no_secrets_flag_excludes_bundle(self):
        with tempfile.TemporaryDirectory() as td:
            src_root = Path(td) / "src"
            home, k = _legacy_kernel(src_root)
            sec_src = Path(td) / "sec-src"
            try:
                _seed_instance_extras(src_root)
                _seed_secrets_home(sec_src)
                bd = Path(td) / "bk"
                bd.mkdir()
                out = B.backup(k, str(bd), mode="full", include_secrets=False,
                               secrets_home=sec_src)
                bdir = Path(out["path"])
                man = json.loads((bdir / "manifest.json").read_text())
                self.assertEqual(man["secrets_bundle_mode"], "excluded")
                self.assertFalse((bdir / "secrets").exists())
                self.assertFalse((bdir / "secrets.tar.gpg").exists())
            finally:
                k.close()


class BackupCompleteIncrementalTests(unittest.TestCase):
    """`mode="incremental"` on a multi_repo home: bundles + all six aux + discovered."""

    def test_incremental_carries_everything_and_round_trips(self):
        with tempfile.TemporaryDirectory() as td:
            src_root = Path(td) / "src"
            home, k = _multi_repo_kernel(src_root)
            sec_src = Path(td) / "sec-src"
            try:
                _seed_instance_extras(src_root)
                _seed_secrets_home(sec_src)
                bd = Path(td) / "bk"
                bd.mkdir()
                out = B.backup(k, str(bd), mode="incremental",
                               secrets_home=sec_src)
                self.assertTrue(out["complete"], out["failures"])
                bdir = Path(out["path"])
                man = json.loads((bdir / "manifest.json").read_text())
                # Git bundles for every scaffolded repo.
                self.assertIn("holding", man["repos"])
                self.assertIn("venture:acme-labs", man["repos"])
                for ns, entry in man["repos"].items():
                    if entry.get("is_git"):
                        self.assertTrue(
                            (bdir / entry["bundle"]).is_file(), ns)
                # All six aux stores under dbs/ at home-relative paths.
                for name in B.RUNTIME_AUX_STORES:
                    rel = f"execution/runtime/{name}"
                    self.assertIn(rel, man["dbs"], rel)
                    self.assertTrue((bdir / "dbs" / "execution" / "runtime"
                                     / name).is_file(), rel)
                # Discovered DBs.
                for rel in ("capabilities/strategy/sub-systems/trajectory/data/trajectory.db",
                            "ad/index.db",
                            "ventures/acme-labs/kb/company_index.db",
                            "var/db/extra_shard.db"):
                    self.assertIn(rel, man["dbs"], rel)
                # Secrets + reports.
                self.assertEqual(man["secrets_bundle_mode"],
                                 "local-0700-unencrypted")
                self.assertTrue((bdir / "secrets" / "config" / "holon"
                                 / "chair.key").is_file())
                self.assertTrue((bdir / "var" / "reports" / "weekly.md").is_file())
            finally:
                k.close()

            dst_root = Path(td) / "dst"
            _, k2 = _multi_repo_kernel(dst_root)
            sec_dst = Path(td) / "sec-dst"
            try:
                r = B.restore(k2, out["path"], secrets_home=sec_dst)
                self.assertFalse(r["partial"], r["failures"])
                rt = dst_root / "execution" / "runtime"
                for name in B.RUNTIME_AUX_STORES:
                    p = rt / name
                    self.assertTrue(p.is_file(), name)
                    conn = sqlite3.connect(p)
                    try:
                        self.assertEqual(
                            conn.execute("SELECT v FROM aux").fetchone()[0], name)
                    finally:
                        conn.close()
                conn = sqlite3.connect(dst_root / "ad" / "index.db")
                try:
                    self.assertEqual(conn.execute("SELECT v FROM ad")
                                     .fetchone()[0], "ad-row")
                finally:
                    conn.close()
                conn = sqlite3.connect(
                    dst_root / "ventures" / "acme-labs" / "kb" / "company_index.db")
                try:
                    self.assertEqual(conn.execute("SELECT v FROM venture")
                                     .fetchone()[0], "venture-row")
                finally:
                    conn.close()
                # Holding shard round-tripped through the kernel connection.
                self.assertIsNotNone(k2.wconn.execute(
                    "SELECT name FROM schema_migrations LIMIT 1").fetchone())
                self.assertEqual((sec_dst / "chair.key").read_text(), "hck_test\n")
                self.assertTrue((dst_root / "web_auth.json").is_file())
            finally:
                k2.close()


class BackupLiveDefects(unittest.TestCase):
    """Defects the 2026-12-21 live DR drill found, each with its guard.

    1. 38 ephemeral unix sockets under the archived `.test-tmp` flipped a whole
       backup to `complete: false` — a socket is not state and must be skipped,
       not counted `denied`.
    2. WAL-mode snapshots carried `-wal`/`-shm` sidecars, and a restore's
       read-WRITE open checkpointed them into the main file AFTER the manifest
       hashed it — the next `verify` reported the backup corrupt. Snapshots
       must be self-contained and restore must open them read-only.
    3. `mkdir(parents=True)` left restored secrets dirs at the umask — a
       restored `keys/` read 0755. The bundle's contract is 0700 dirs.
    """

    def test_a_socket_in_a_carried_tree_does_not_fail_the_backup(self):
        import socket as _socket
        with tempfile.TemporaryDirectory() as td:
            src_root = Path(td) / "src"
            home, k = _multi_repo_kernel(src_root)
            try:
                _seed_instance_extras(src_root)
                sock_path = src_root / "var" / "reports" / "notify.sock"
                s = _socket.socket(_socket.AF_UNIX)
                try:
                    s.bind(str(sock_path))
                finally:
                    s.close()
                bd = Path(td) / "bk"
                bd.mkdir()
                out = B.backup(k, str(bd), mode="incremental")
                self.assertTrue(out["complete"], out["failures"])
                man = json.loads((Path(out["path"]) / "manifest.json").read_text())
                denied_paths = [d.get("path", "") for d in man.get("denied", [])]
                self.assertFalse(any("notify.sock" in p for p in denied_paths))
                self.assertFalse((Path(out["path"]) / "var" / "reports"
                                  / "notify.sock").exists())
            finally:
                k.close()

    def test_wal_snapshots_are_self_contained_and_restore_never_mutates(self):
        with tempfile.TemporaryDirectory() as td:
            src_root = Path(td) / "src"
            home, k = _multi_repo_kernel(src_root)
            sec_src = Path(td) / "sec-src"
            try:
                _seed_instance_extras(src_root)
                _seed_secrets_home(sec_src)
                # A WAL-mode discovered DB: the snapshot must carry it whole.
                wal_db = (src_root / "ventures" / "acme-labs" / "kb"
                          / "wal_store.db")
                conn = sqlite3.connect(wal_db)
                try:
                    conn.execute("PRAGMA journal_mode=WAL")
                    conn.execute("CREATE TABLE w(v TEXT)")
                    conn.execute("INSERT INTO w VALUES ('wal-row')")
                    conn.commit()
                finally:
                    conn.close()
                bd = Path(td) / "bk"
                bd.mkdir()
                out = B.backup(k, str(bd), mode="incremental",
                               secrets_home=sec_src)
                self.assertTrue(out["complete"], out["failures"])
                bdir = Path(out["path"])
                snap_dir = bdir / "dbs"
                sidecars = [p.name for p in snap_dir.rglob("*")
                            if p.name.endswith(("-wal", "-shm", "-journal"))]
                self.assertEqual(sidecars, [])
            finally:
                k.close()

            dst_root = Path(td) / "dst"
            _, k2 = _multi_repo_kernel(dst_root)
            sec_dst = Path(td) / "sec-dst"
            try:
                r = B.restore(k2, out["path"], secrets_home=sec_dst)
                self.assertFalse(r["partial"], r["failures"])
                # The restore opened every snapshot — the backup must be
                # byte-identical afterwards: no sidecars appeared beside the
                # snapshots and `verify` still passes.
                sidecars = [p.name for p in snap_dir.rglob("*")
                            if p.name.endswith(("-wal", "-shm", "-journal"))]
                self.assertEqual(sidecars, [])
                self.assertEqual(B.verify(out["path"])["corrupt"], [])
                conn = sqlite3.connect(
                    dst_root / "ventures" / "acme-labs" / "kb" / "wal_store.db")
                try:
                    self.assertEqual(conn.execute("SELECT v FROM w")
                                     .fetchone()[0], "wal-row")
                finally:
                    conn.close()
            finally:
                k2.close()

    def test_restored_secrets_dirs_are_0700(self):
        with tempfile.TemporaryDirectory() as td:
            src_root = Path(td) / "src"
            home, k = _multi_repo_kernel(src_root)
            sec_src = Path(td) / "sec-src"
            try:
                _seed_instance_extras(src_root)
                _seed_secrets_home(sec_src)
                bd = Path(td) / "bk"
                bd.mkdir()
                out = B.backup(k, str(bd), mode="incremental",
                               secrets_home=sec_src)
            finally:
                k.close()
            dst_root = Path(td) / "dst"
            _, k2 = _multi_repo_kernel(dst_root)
            sec_dst = Path(td) / "sec-dst"
            try:
                B.restore(k2, out["path"], secrets_home=sec_dst)
                self.assertEqual(stat.S_IMODE(sec_dst.stat().st_mode), 0o700)
                self.assertEqual(stat.S_IMODE(
                    (sec_dst / "keys").stat().st_mode), 0o700)
                self.assertEqual(stat.S_IMODE(
                    (sec_dst / "chair.key").stat().st_mode), 0o600)
            finally:
                k2.close()

    def test_agent_owned_harness_caches_are_foreign_unreadable_not_denied(self):
        """`var/harnesses/<h>/` holds agent-owned caches the backup user cannot
        open BY DESIGN. Measured live 2026-12-22: 27 denied paths under one
        harness's `skills/` dirs flipped the backup to `complete: false`
        forever — the files are ephemeral and re-fetched, so they are recorded
        as `foreign_unreadable`, never `denied`. An unreadable dir anywhere
        ELSE still denies: that is what `complete: false` exists to say."""
        with tempfile.TemporaryDirectory() as td:
            src_root = Path(td) / "src"
            home, k = _multi_repo_kernel(src_root)
            try:
                _seed_instance_extras(src_root)
                locked_harness = (src_root / "var" / "harnesses" / "fixture"
                                  / "skills" / "web")
                locked_harness.mkdir(parents=True)
                (locked_harness / "SKILL.md").write_text("cache\n")
                locked_harness.chmod(0)
                bd = Path(td) / "bk"
                bd.mkdir()
                out = B.backup(k, str(bd), mode="incremental")
                self.assertTrue(out["complete"], out["failures"])
                man = json.loads((Path(out["path"]) / "manifest.json").read_text())
                self.assertEqual(man.get("denied"), [])
                foreign = man.get("foreign_unreadable") or []
                self.assertTrue(any("harnesses/fixture" in f.get("path", "")
                                    for f in foreign), foreign)
            finally:
                k.close()
                os.chmod(locked_harness, 0o755)

    def test_an_unreadable_dir_outside_harness_homes_still_denies(self):
        """The foreign exemption is scoped to `var/harnesses/`: the same
        PermissionError under `var/reports/` is a file the backup user SHOULD
        reach, so it stays `denied` and fails `complete`."""
        with tempfile.TemporaryDirectory() as td:
            src_root = Path(td) / "src"
            home, k = _multi_repo_kernel(src_root)
            try:
                _seed_instance_extras(src_root)
                locked = src_root / "var" / "reports" / "locked"
                locked.mkdir(parents=True)
                (locked / "state.json").write_text("{}\n")
                locked.chmod(0)
                bd = Path(td) / "bk"
                bd.mkdir()
                out = B.backup(k, str(bd), mode="incremental")
                self.assertFalse(out["complete"])
                man = json.loads((Path(out["path"]) / "manifest.json").read_text())
                denied_paths = [d.get("path", "") for d in man.get("denied", [])]
                self.assertTrue(any("reports/locked" in p for p in denied_paths),
                                denied_paths)
                self.assertFalse(man.get("foreign_unreadable"))
            finally:
                k.close()
                os.chmod(locked, 0o755)


if __name__ == "__main__":
    unittest.main()
