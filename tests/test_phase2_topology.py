"""Phase 2 tests: multi-repo topology, shards, git_sync, scaffolding, kb federation, migration."""

from __future__ import annotations

import importlib.util
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from holon.capabilities import kb
from holon.core.shards import ShardRouter
from holon.core.topology import TopologyPaths, layout_mode, resolve_goal_pipeline_dir
from holon.planes.platform import git_sync, topology_scaffold

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_tool(rel: str):
    path = REPO_ROOT / rel
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TopologyAndShardsTests(unittest.TestCase):
    def test_layout_mode_detection(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            self.assertEqual(layout_mode(home), "legacy_single")
            (home / "departments").mkdir()
            self.assertEqual(layout_mode(home), "legacy_single")
            topology_scaffold.init_workspace(home, init_git=False)
            self.assertEqual(layout_mode(home), "multi_repo")

    def test_goal_pipeline_resolution_order(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            repo = Path(td) / "repo"
            explicit = Path(td) / "explicit"
            (repo / "goal-pipeline").mkdir(parents=True)
            self.assertEqual(resolve_goal_pipeline_dir(home=home, repo_root=repo), repo / "goal-pipeline")
            (home / "holding" / "goal-pipeline").mkdir(parents=True)
            self.assertEqual(resolve_goal_pipeline_dir(home=home, repo_root=repo), home / "holding" / "goal-pipeline")
            self.assertEqual(
                resolve_goal_pipeline_dir(home=home, repo_root=repo, explicit=explicit),
                explicit,
            )

    def test_shard_router_pragmas_and_isolation(self):
        with tempfile.TemporaryDirectory() as td:
            router = ShardRouter(Path(td))
            trading = router.venture_db("trading-ops")
            career = router.venture_db("career-pipeline")
            try:
                for conn, slug in ((trading, "trading-ops"), (career, "career-pipeline")):
                    self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
                    self.assertEqual(conn.execute("PRAGMA synchronous").fetchone()[0], 2)
                    self.assertGreaterEqual(conn.execute("PRAGMA busy_timeout").fetchone()[0], 30000)
                    self.assertTrue(router.assert_isolated(conn, "venture", slug))
                self.assertFalse(router.assert_isolated(trading, "venture", "career-pipeline"))
                trading.execute("CREATE TABLE t(x INT)")
                trading.execute("INSERT INTO t VALUES (42)")
                ro = router.venture_db("trading-ops", readonly=True)
                try:
                    self.assertEqual(ro.execute("SELECT x FROM t").fetchone()[0], 42)
                    with self.assertRaises(sqlite3.OperationalError):
                        ro.execute("INSERT INTO t VALUES (99)")
                finally:
                    ro.close()
            finally:
                trading.close()
                career.close()


class GitSyncAndBackupTests(unittest.TestCase):
    def test_sync_blocks_secrets_and_oversized_blobs(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            topology_scaffold.init_workspace(home, init_git=True)
            repo = topology_scaffold.scaffold_venture(home, "community-loo", init_git=True)

            # .env is gitignored so it must never be committed; secret content in a tracked-eligible file blocks sync
            (repo / ".env").write_text("SECRET=abc\n")
            leak = repo / "data" / "notes.txt"
            leak.write_text("token = ghp_abcdefghijklmnopqrstuvwxyz123456\n")
            res = git_sync.sync_repo(repo, dry_run=False)
            self.assertEqual(res["status"], "blocked_secret")
            leak.unlink()

            # Oversized blob blocks sync
            (repo / "data" / "video.bin").write_bytes(b"x" * (2 * 1024 * 1024))
            res2 = git_sync.sync_repo(repo, max_git_blob_mb=1.0, dry_run=False)
            self.assertEqual(res2["status"], "blocked_oversized")
            self.assertEqual(res2["oversized"][0]["path"], "data/video.bin")
            (repo / "data" / "video.bin").unlink()

            # Clean repo commits
            res3 = git_sync.sync_repo(repo, max_git_blob_mb=1.0, dry_run=True)
            self.assertEqual(res3["status"], "would_commit")
            res4 = git_sync.sync_repo(repo, max_git_blob_mb=1.0, dry_run=False)
            self.assertEqual(res4["status"], "committed")
            self.assertTrue(res4.get("sha"))
            # Verify .env was NOT committed into Git history
            committed = subprocess.run(
                ["git", "show", "--name-only", "--pretty=format:", res4["sha"]],
                cwd=repo, capture_output=True, text=True, check=True,
            ).stdout.splitlines()
            self.assertNotIn(".env", committed)

    def test_checkpoint_shards_disk_gate_and_retention(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            topology_scaffold.init_workspace(home, init_git=False)
            router = ShardRouter(home)
            c = router.holding_db()
            c.execute("CREATE TABLE notes(id INT)")
            c.execute("INSERT INTO notes VALUES (1)")
            c.close()

            with mock.patch("holon.planes.platform.git_sync._disk_free_pct", return_value=4.0):
                blocked = git_sync.checkpoint_shards(home, min_free_pct=10.0, dry_run=False)
                self.assertEqual(blocked["status"], "blocked_low_disk")

            with mock.patch("holon.planes.platform.git_sync._disk_free_pct", return_value=50.0):
                ok = git_sync.checkpoint_shards(home, keep=1, min_free_pct=10.0, dry_run=False)
                self.assertEqual(ok["status"], "ok")
                self.assertTrue(Path(ok["backup_dir"]).is_dir())
                self.assertEqual(len(ok["shards"]), 1)

    def test_legacy_mode_skipped_by_default(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / "departments").mkdir()
            self.assertEqual(git_sync.sync_all(home)["status"], "skipped_legacy_layout")
            self.assertEqual(git_sync.checkpoint_shards(home)["status"], "skipped_legacy_layout")


class ScaffoldingAndFeedsTests(unittest.TestCase):
    def test_scaffold_service_feed_contract_and_isolated_offsets(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            topology_scaffold.init_workspace(home, init_git=False)
            svc_dir = topology_scaffold.scaffold_service(home, "opportunity-recon", init_git=False)
            v1 = topology_scaffold.scaffold_venture(
                home, "career-pipeline", subscribed_services=("opportunity-recon",), init_git=False,
            )
            svc_cfg = tomllib.loads((svc_dir / "service.toml").read_text())
            v_cfg = tomllib.loads((v1 / "venture.toml").read_text())
            self.assertEqual(topology_scaffold.validate_feed_contract(svc_cfg), [])
            self.assertEqual(
                topology_scaffold.validate_service_subscriptions(v_cfg, {"opportunity-recon": svc_cfg}),
                [],
            )
            contract = tomllib.loads((v1 / "external_actions.contract.toml").read_text())
            self.assertEqual(contract["schema_version"], 1)
            self.assertEqual(contract["repo"], "career-pipeline")
            self.assertEqual(contract["contract_status"], "draft")
            self.assertEqual(contract["max_spend_usd"], 0.0)

            # Consumer offsets are isolated per venture
            topology_scaffold.write_consumer_offset(home, "career-pipeline", "opportunity-recon", "jobs", "c1")
            topology_scaffold.write_consumer_offset(home, "freelance-agency", "opportunity-recon", "jobs", "c9")
            self.assertEqual(
                topology_scaffold.read_consumer_offset(home, "career-pipeline", "opportunity-recon", "jobs"),
                "c1",
            )
            self.assertEqual(
                topology_scaffold.read_consumer_offset(home, "freelance-agency", "opportunity-recon", "jobs"),
                "c9",
            )

            # Lifeos unified manifest parses cleanly
            manifest = tomllib.loads(topology_scaffold.render_lifeos_plugin_manifest())
            self.assertEqual(manifest["plugin"]["name"], "lifeos")


class FederationBridgeTests(unittest.TestCase):
    def test_kb_federate_workspace_graphs_read_only(self):
        with tempfile.TemporaryDirectory() as td:
            h = Path(td) / "holding"
            v = Path(td) / "venture"
            for r in (h, v):
                (r / ".genome").mkdir(parents=True)
            for db, ents, edges in (
                (h / ".genome" / "index.db", [("OB-001", "objective", "active", "Goal", "o.md")], []),
                (v / ".genome" / "index.db", [("IN-001", "initiative", "active", "Work", "i.md")],
                 [("IN-001", "serves", "holding:OB-001", "i.md")]),
            ):
                c = sqlite3.connect(db)
                c.execute("CREATE TABLE ent(id TEXT PRIMARY KEY, kind TEXT, state TEXT, title TEXT, path TEXT)")
                c.execute("CREATE TABLE edges(src TEXT, rel TEXT, dst TEXT, path TEXT)")
                c.executemany("INSERT INTO ent VALUES (?,?,?,?,?)", ents)
                c.executemany("INSERT INTO edges VALUES (?,?,?,?)", edges)
                c.commit()
                c.close()

            b_h = (h / ".genome" / "index.db").read_bytes()
            b_v = (v / ".genome" / "index.db").read_bytes()
            g = kb.federate_workspace_graphs({"holding": h, "venture": v})
            self.assertEqual(len(g["cross_repo_edges"]), 1)
            self.assertEqual(g["dangling_refs"], [])
            self.assertEqual(g["reverse_deps"]["holding:OB-001"][0]["src"], "venture:IN-001")
            self.assertEqual((h / ".genome" / "index.db").read_bytes(), b_h)
            self.assertEqual((v / ".genome" / "index.db").read_bytes(), b_v)


class FourAxesParamTests(unittest.TestCase):
    def test_four_axes_accepts_goal_pipeline_flag(self):
        mod = _load_tool("tools/invariants/four-axes-current.py")
        with tempfile.TemporaryDirectory() as td:
            gp = Path(td) / "goal-pipeline"
            axes = gp / "axes"
            axes.mkdir(parents=True)
            for i, title in enumerate(
                ("Physical", "Immaterial / Subjective", "Material / Systemic", "Social"), 1,
            ):
                (axes / f"AX-00{i}.md").write_text(
                    f'---\nid: "AX-00{i}"\nstate: "current"\ntitle: "{title}"\n---\n'
                )
            self.assertEqual(mod.main(["--goal-pipeline", str(gp)]), 0)


class MigrationEngineTests(unittest.TestCase):
    def _build_fixture(self, root: Path) -> tuple[Path, Path]:
        home = root / "legacy_home"
        kernel = root / "kernel"
        (home / "departments" / "oss-growth").mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=home / "departments" / "oss-growth", check=True)
        (home / "departments" / "oss-growth" / "README.md").write_text("oss")

        (home / "departments" / "community-loo" / "media").mkdir(parents=True)
        (home / "departments" / "community-loo" / "media" / "big.mp4").write_bytes(b"0" * (2 * 1024 * 1024))
        (home / "departments" / "community-loo" / "notes.md").write_text("small note")
        (home / "departments" / "community-loo" / ".env").write_text("TOKEN=secret\n")

        (home / "departments" / "opportunity-recon").mkdir(parents=True)
        (home / "departments" / "opportunity-recon" / "jobs.md").write_text("jobs")
        (home / "departments" / "lifeos-ops").mkdir(parents=True)
        (home / "departments" / "lifeos-ops" / "plan.md").write_text("lifeos")
        (home / "departments" / "ops").mkdir(parents=True)
        (home / "departments" / "noida-lane").mkdir(parents=True)

        # Synthetic work.db
        conn = sqlite3.connect(home / "work.db")
        conn.execute("CREATE TABLE departments(id TEXT PRIMARY KEY, name TEXT)")
        conn.execute("CREATE TABLE tasks(id TEXT PRIMARY KEY, dept_id TEXT, title TEXT)")
        conn.execute("CREATE TABLE runs(id TEXT PRIMARY KEY)")
        conn.executemany("INSERT INTO departments VALUES (?,?)", [
            ("d_oss", "oss-growth"),
            ("d_ops", "ops"),
            ("d_pio", "pioneer"),
        ])
        conn.executemany("INSERT INTO tasks VALUES (?,?,?)", [
            ("t1", "d_oss", "oss task"),
            ("t2", "d_ops", "ops task"),
            ("t3", "d_pio", "pioneer task"),
        ])
        conn.commit()
        conn.close()

        # Synthetic kernel repo
        (kernel / "goal-pipeline" / "axes").mkdir(parents=True)
        (kernel / "goal-pipeline" / "axes" / "AX-001.md").write_text("axis")
        (kernel / "genome" / "blueprints").mkdir(parents=True)
        (kernel / "genome" / "blueprints" / "goal-pipeline.toml").write_text("[kinds]\n")
        (kernel / "scripts").mkdir(parents=True)
        (kernel / "scripts" / "lifeos_report.py").write_text("# report\n")
        (kernel / "tools").mkdir(parents=True)
        (kernel / "tools" / "notion_client.py").write_text("# notion\n")
        return home, kernel

    def test_dry_run_is_read_only_and_apply_migrates_safely(self):
        mod = _load_tool("tools/phase2_migrate_topology.py")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home, kernel = self._build_fixture(root)
            target = root / "holon_v2"
            before_db = (home / "work.db").read_bytes()

            dry = mod.run_migration(home, kernel, target=target, max_blob_mb=1.0, apply=False)
            self.assertEqual(dry["mode"], "dry_run")
            self.assertFalse(target.exists())
            self.assertEqual(dry["ventures"]["community-loo"]["oversized"][0]["path"], "media/big.mp4")
            self.assertEqual(dry["absorbed"]["ops"]["db_tasks"], 1)
            self.assertEqual(dry["archived"]["pioneer"]["db_tasks"], 1)
            self.assertEqual(dry["lifeos"]["total_consolidated_files"], 3)

            res = mod.run_migration(home, kernel, target=target, max_blob_mb=1.0, apply=True)
            self.assertEqual(res["mode"], "apply")
            tp = TopologyPaths(target)
            # Preserved oss-growth .git
            self.assertTrue((tp.venture("oss-growth") / ".git").is_dir())
            # Quarantined big media and skipped .env
            self.assertTrue((tp.media("community-loo") / "media" / "big.mp4").is_file())
            self.assertFalse((tp.venture("community-loo") / "media" / "big.mp4").exists())
            self.assertFalse((tp.venture("community-loo") / ".env").exists())
            # Exported venture shard without mutating legacy work.db
            self.assertEqual((home / "work.db").read_bytes(), before_db)
            self.assertEqual(res["applied"]["shards"]["oss-growth"]["tasks"], 1)
            # Unified lifeos bundle & goal-pipeline staged (kernel repo untouched)
            self.assertTrue((tp.plugin("lifeos") / "holon.plugin.toml").is_file())
            self.assertTrue((tp.plugin("lifeos") / "scripts" / "lifeos_report.py").is_file())
            self.assertTrue((kernel / "scripts" / "lifeos_report.py").is_file())
            self.assertTrue((tp.goal_pipeline / "axes" / "AX-001.md").is_file())
            self.assertTrue((kernel / "goal-pipeline" / "axes" / "AX-001.md").is_file())
            self.assertTrue(Path(res["manifest_path"]).is_file())
            # Idempotent second run
            res2 = mod.run_migration(home, kernel, target=target, max_blob_mb=1.0, apply=True)
            self.assertEqual(res2["applied"]["shards"]["oss-growth"]["tasks"], 1)

    def test_copy_tree_skips_pycache_and_unreadable_files(self):
        mod = _load_tool("tools/phase2_migrate_topology.py")
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            dst = Path(td) / "dst"
            (src / "scripts" / "__pycache__").mkdir(parents=True)
            (src / "scripts" / "ok.py").write_text("x = 1\n")
            (src / "scripts" / "__pycache__" / "ok.cpython-314.pyc").write_bytes(b"\x00\x01")
            (src / "scripts" / "stray.pyc").write_bytes(b"\x00\x02")
            res = mod._copy_tree_filtered(src, dst, None, 1024 * 1024)
            self.assertTrue((dst / "scripts" / "ok.py").is_file())
            self.assertFalse((dst / "scripts" / "__pycache__").exists())
            self.assertFalse((dst / "scripts" / "stray.pyc").exists())
            self.assertEqual(res["copied"], 1)
            self.assertEqual(res["skipped_unreadable"], [])


if __name__ == "__main__":
    unittest.main()
