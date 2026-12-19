"""Focused regression and contract tests for Phase 8 red-team hardening."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from holon import cli
from holon.core.paths import Home, HomeNotSet, _discover_enclosing_v2_home
from holon.execution.drivers import Driver
from holon.integrity import doctor as doc, imports


class Phase8HardeningTests(unittest.TestCase):
    def test_upward_holon_home_discovery_finds_enclosing_v2_root(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            (root / "holon.toml").write_text("[instance]\nname = 'v2'\n", encoding="utf-8")
            nested = root / "ventures" / "career-pipeline" / "scripts"
            nested.mkdir(parents=True)
            (root / "holding").mkdir()
            (root / "services" / "opportunity-recon").mkdir(parents=True)
            (root / "plugins" / "lifeos").mkdir(parents=True)

            self.assertEqual(_discover_enclosing_v2_home(nested), root)
            self.assertEqual(_discover_enclosing_v2_home(root / "holding"), root)
            self.assertEqual(_discover_enclosing_v2_home(root / "services" / "opportunity-recon"), root)
            self.assertEqual(_discover_enclosing_v2_home(root / "plugins" / "lifeos"), root)

            old_cwd = os.getcwd()
            try:
                os.chdir(nested)
                with mock.patch.dict(os.environ, {}, clear=True):
                    self.assertEqual(Home.resolve().root, root)
                # Explicit env var wins over upward discovery.
                other = root / "explicit"
                other.mkdir()
                with mock.patch.dict(os.environ, {"HOLON_HOME": str(other)}, clear=True):
                    self.assertEqual(Home.resolve().root, other.resolve())
            finally:
                os.chdir(old_cwd)

    def test_upward_discovery_ignores_stray_holon_toml_without_v2_marker(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            (root / "holon.toml").write_text("[instance]\nname = 'stray'\n", encoding="utf-8")
            sub = root / "random" / "dir"
            sub.mkdir(parents=True)
            self.assertIsNone(_discover_enclosing_v2_home(sub))
            old_cwd = os.getcwd()
            try:
                os.chdir(sub)
                with mock.patch.dict(os.environ, {}, clear=True):
                    with self.assertRaises(HomeNotSet):
                        Home.resolve()
            finally:
                os.chdir(old_cwd)

    def test_bin_holon_discovers_enclosing_v2_home(self):
        repo_root = Path(__file__).resolve().parents[1]
        bin_holon = repo_root / "bin" / "holon"
        with tempfile.TemporaryDirectory() as td:
            v2 = Path(td).resolve()
            (v2 / "holon.toml").write_text("[instance]\nname = 'v2'\n", encoding="utf-8")
            nested = v2 / "ventures" / "trading-ops"
            nested.mkdir(parents=True)
            env = {k: v for k, v in os.environ.items() if k != "HOLON_HOME"}
            proc = subprocess.run(
                [str(bin_holon), "help", "--json"],
                cwd=str(nested),
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertIn("families", payload)

    def test_web_console_wrapper_exports_instance_web_config(self):
        from tools import web_console as wc
        self.assertTrue(callable(wc._instance_web_config))

    def test_driver_schema_accepts_phase6_optional_keys(self):
        raw = (
            'name = "sample"\n'
            'command = ["true"]\n'
            'instruction_file = "CLAUDE.md"\n'
            'binary = "sample-bin"\n'
            'dormant = false\n'
            'boardroom_capable = true\n'
        )
        d = Driver.from_toml(raw, "sample.toml")
        self.assertEqual(d.instruction_file, "CLAUDE.md")
        self.assertEqual(d.binary, "sample-bin")
        self.assertFalse(d.dormant)
        self.assertTrue(d.boardroom_capable)

    def test_channel_uptime_helper_reads_started_epoch(self):
        self.assertEqual(doc._channel_uptime_h({}, now=1000.0), 0.0)
        self.assertAlmostEqual(doc._channel_uptime_h({"started": 1000.0}, now=8200.0), 2.0, places=4)

    def test_compact_cli_index_has_headroom_under_10kb(self):
        full = cli.manifest(include_globals=True)
        compact = cli._compact_manifest(full)
        blob = json.dumps(compact, ensure_ascii=False, default=str, separators=(",", ":"))
        self.assertLess(len(blob), 9_500, f"compact index grew to {len(blob)} bytes")

    def test_import_graph_remains_acyclic(self):
        self.assertEqual(imports.runtime_sccs(), [])
        self.assertEqual(imports.findings(), [])


if __name__ == "__main__":
    unittest.main()
