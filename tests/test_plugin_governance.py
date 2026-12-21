"""Wave-3 C-06 — `plugin:<slug>` as a first-class governed scope.

A plugin repo under `plugins/<slug>/` (with or without a shard DB yet) must
pass `dept_lint.scope_root`/`lint_scope`/`lint_all`, appear in the pool's shard
discovery, and surface in the web topology projections with honest `N/A`
metrics when `var/db/plugins/<slug>.db` does not exist yet.
"""
import os
import tempfile
import unittest
from pathlib import Path

from holon.core.paths import Home
from holon.core.topology import TopologyPaths, known_scopes
from holon.execution.pool import KernelPool, _discover_shards
from holon.integrity import dept_lint
from holon.planes.platform.topology_scaffold import init_workspace


def _home(root: Path) -> Home:
    init_workspace(root, init_git=False)
    tp = TopologyPaths(root)
    # A repo-only plugin: present on disk, registered by the bootstrap registry,
    # and deliberately NO var/db/plugins/lifeos.db — the "zero DB" case C-06 names.
    plugin = tp.plugin("lifeos")
    plugin.mkdir(parents=True, exist_ok=True)
    (plugin / "holon.plugin.toml").write_text(
        '[plugin]\nname = "lifeos"\nversion = 1\n', encoding="utf-8")
    # A second plugin known only by its repo dir (not in shared_registry.toml).
    other = tp.plugin("extra-plugin")
    other.mkdir(parents=True, exist_ok=True)
    (other / "holon.plugin.toml").write_text(
        '[plugin]\nname = "extra-plugin"\nversion = 1\n', encoding="utf-8")
    (root / "holon.toml").write_text(
        '[healing]\ndoctor_every_min = 0\nallow_unisolated_exec = true\n')
    return Home(root)


class PluginGovernanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-plugin-"))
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

    # ── scope resolution ─────────────────────────────────────────────────
    def test_plugin_scope_is_known(self):
        known = known_scopes(self.home.root)
        self.assertIn("plugin:lifeos", known)
        self.assertIn("plugin:extra-plugin", known)  # repo-dir discovery
        self.assertIn("holding", known)

    def test_scope_root_resolves_plugin(self):
        repo, slug = dept_lint.scope_root(self.home.root, "plugin:lifeos")
        self.assertEqual(repo, self.tp.plugin("lifeos"))
        self.assertEqual(slug, "lifeos")
        # dept:<slug> falls through to the plugin repo when no venture/service matches
        repo2, slug2 = dept_lint.scope_root(self.home.root, "dept:extra-plugin")
        self.assertEqual(repo2, self.tp.plugin("extra-plugin"))
        self.assertEqual(slug2, "extra-plugin")

    # ── dept_lint ────────────────────────────────────────────────────────
    def test_lint_scope_and_lint_all_cover_plugin(self):
        res = dept_lint.lint_scope(self.home.root, "plugin:lifeos", run_genome=False)
        self.assertEqual(res["scope"], "plugin:lifeos")
        self.assertEqual(res["slug"], "lifeos")
        self.assertTrue(res["repo"].endswith("plugins/lifeos"))
        all_res = dept_lint.lint_all(self.home.root, run_genome=False)
        scopes = {s["scope"] for s in all_res["scopes"]}
        # lint_all follows shared_registry.toml (the topology authority): the
        # registered plugin is linted; a repo-dir-only slug is discovered by
        # known_scopes/pool but, like an unregistered venture, is not linted.
        self.assertIn("plugin:lifeos", scopes)
        self.assertNotIn("plugin:extra-plugin", scopes)

    # ── pool discovery ───────────────────────────────────────────────────
    def test_discover_shards_includes_plugins(self):
        shards = dict(_discover_shards(self.home.root))
        self.assertIn("plugin:lifeos", shards)
        self.assertEqual(shards["plugin:lifeos"], self.tp.plugin_db("lifeos"))
        self.assertIn("plugin:extra-plugin", shards)

    def test_readonly_pool_skips_db_less_plugin_without_crashing(self):
        # No plugin DB exists yet: a read-only pool must not page a
        # db_corrupt_alarm for a database that was never corrupt.
        pool = KernelPool.for_home(self.home, readonly=True)
        try:
            self.assertNotIn("plugin:lifeos", pool.shards)
            self.assertFalse(any(a["shard_id"] == "plugin:lifeos"
                                 for a in pool.alarms))
        finally:
            pool.close()
        # A writable pool opens the plugin shard on demand (its DB is created).
        pool2 = KernelPool.for_home(self.home)
        try:
            self.assertIn("plugin:lifeos", pool2.shards)
            self.assertTrue(self.tp.plugin_db("lifeos").is_file())
        finally:
            pool2.close()

    # ── web projections ──────────────────────────────────────────────────
    def test_shared_shard_dbs_lists_plugins(self):
        from adapters.web.api._shared import shard_dbs
        dbs = dict(shard_dbs(self.home.root))
        self.assertIn("plugin:lifeos", dbs)
        self.assertEqual(dbs["plugin:lifeos"], self.tp.plugin_db("lifeos"))

    def test_topology_lists_plugin_with_honest_na_shard(self):
        from adapters.web.api import proj_topology
        doc = proj_topology.topology(self.home.root)
        row = next((r for r in doc["repos"] if r["scope"] == "plugin:lifeos"), None)
        self.assertIsNotNone(row, "plugin:lifeos missing from /api/v1/topology")
        self.assertEqual(row["group"], "plugin")
        # No shard DB yet -> honest N/A, not an "unreadable" error.
        self.assertEqual(row["shard"].get("state"), "no_shard_db")
        self.assertIsNone(row["shard"].get("db"))

    def test_topology_scope_drilldown_answers_for_plugin(self):
        from adapters.web.api import proj_topology
        detail = proj_topology.topology_scope(self.home.root, "plugin:lifeos")
        self.assertIsNotNone(detail)
        self.assertEqual(detail["scope"], "plugin:lifeos")
        self.assertIn("lint", detail)
        self.assertEqual(detail["lint"].get("scope"), "plugin:lifeos")
        # unknown scope still 404s
        self.assertIsNone(proj_topology.topology_scope(self.home.root, "plugin:nope"))


if __name__ == "__main__":
    unittest.main()
