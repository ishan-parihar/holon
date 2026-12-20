"""Sprint 1 Task 1.2 — `shared_registry.toml` as the dynamic topology authority.

`CANONICAL_*` are bootstrap seeds for a brand-new home, not an allowlist: a
venture named `acme-labs` that no kernel constant knows must load, resolve its
shard DB, and scaffold identically to a built-in slug.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from holon.core.topology import (
    CANONICAL_VENTURES,
    TopologyPaths,
    load_registry,
    validate_slug,
)
from holon.core.shards import ShardRouter
from holon.planes.platform import topology_scaffold


class LoadRegistryTests(unittest.TestCase):
    def test_missing_registry_falls_back_to_canonical_seeds(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            reg = load_registry(home)
            self.assertEqual(reg.ventures, CANONICAL_VENTURES)
            self.assertIn("opportunity-recon", reg.services)
            self.assertIn("lifeos", reg.plugins)

    def test_custom_slug_loads_and_resolves_shard_db(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / "holding").mkdir(parents=True)
            (home / "holding" / "shared_registry.toml").write_text(
                "[registry]\nversion = 1\n"
                'ventures = ["acme-labs", "career-pipeline"]\n'
                'services = []\nplugins = []\narchived = []\n'
                "\n[planes]\nops = \"holon.planes.immune\"\n")
            reg = load_registry(home)
            self.assertEqual(reg.ventures, ("acme-labs", "career-pipeline"))
            self.assertEqual(reg.services, ())
            self.assertEqual(reg.planes, {"ops": "holon.planes.immune"})
            # The custom slug resolves a shard path identically to a built-in one.
            paths = TopologyPaths(home)
            self.assertEqual(paths.venture_db("acme-labs"),
                             paths.db_dir / "ventures" / "acme-labs.db")
            router = ShardRouter(home)
            conn = router.venture_db("acme-labs")
            try:
                self.assertTrue(router.assert_isolated(conn, "venture", "acme-labs"))
            finally:
                conn.close()
            # And it passes the same slug validation built-ins do.
            self.assertEqual(validate_slug("acme-labs"), "acme-labs")

    def test_present_but_empty_registry_is_not_reseeded(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / "holding").mkdir(parents=True)
            (home / "holding" / "shared_registry.toml").write_text(
                "[registry]\nversion = 1\nventures = []\nservices = []\n"
                "plugins = []\narchived = []\n")
            reg = load_registry(home)
            self.assertEqual(reg.ventures, ())
            self.assertNotEqual(reg.ventures, CANONICAL_VENTURES)

    def test_invalid_slug_in_registry_fails_loudly(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / "holding").mkdir(parents=True)
            (home / "holding" / "shared_registry.toml").write_text(
                "[registry]\nversion = 1\nventures = [\"Bad_Slug\"]\n")
            with self.assertRaises(ValueError):
                load_registry(home)


class ScaffoldRegistersSlugTests(unittest.TestCase):
    def test_scaffold_venture_registers_custom_slug(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            topology_scaffold.init_workspace(home, init_git=False)
            repo = topology_scaffold.scaffold_venture(home, "acme-labs", init_git=False)
            self.assertTrue(repo.is_dir())
            reg = load_registry(home)
            self.assertIn("acme-labs", reg.ventures)
            # Built-ins seeded by init_workspace are preserved.
            self.assertIn("career-pipeline", reg.ventures)
            # Re-scaffolding the same slug does not duplicate the entry.
            topology_scaffold.scaffold_venture(home, "acme-labs", init_git=False)
            reg2 = load_registry(home)
            self.assertEqual(reg2.ventures.count("acme-labs"), 1)

    def test_scaffold_service_registers_custom_slug(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            topology_scaffold.init_workspace(home, init_git=False)
            topology_scaffold.scaffold_service(home, "acme-feed", init_git=False)
            reg = load_registry(home)
            self.assertIn("acme-feed", reg.services)
            self.assertIn("opportunity-recon", reg.services)

    def test_planes_section_survives_upsert(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            topology_scaffold.init_workspace(home, init_git=False)
            topology_scaffold.scaffold_venture(home, "acme-labs", init_git=False)
            text = (home / "holding" / "shared_registry.toml").read_text()
            self.assertIn("[planes]", text)
            self.assertIn('ops = "holon.planes.immune"', text)
            reg = load_registry(home)
            self.assertEqual(reg.planes.get("platform-ops"), "holon.planes.platform")


if __name__ == "__main__":
    unittest.main()
