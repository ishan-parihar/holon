"""Sprint 6 Task 6.3 — CLI/MCP surface tiers + `[evolution]` key dedup.

`CLI_TIERS` lives in `vocab.py` (Law 5); `tier` is a VIEW, never a fence —
every command stays runnable. Default `holon help` leads with the `core`
tier, `--all` restores the full index, `--json` rows carry `tier`. Default
`holon mcp` publishes core-tier tools only; `--all-tools` the full agent
surface. Legacy `*_ops_n` warns and never silently overrides `*_every_ops`.
"""

from __future__ import annotations

import contextlib
import io
import os
import unittest
import warnings

import holon.cli as cli
from holon import mcp
from holon.core import vocab
from holon.planes.platform import control_config


def _capture(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli.main(argv)
    return rc, buf.getvalue()


class CliTiers(unittest.TestCase):
    def test_cli_tiers_enum_in_vocab(self):
        self.assertEqual(vocab.CLI_TIERS, ("core", "ops", "admin", "legacy"))

    def test_manifest_rows_carry_tier(self):
        rows = cli.manifest()
        self.assertTrue(rows)
        for r in rows:
            self.assertIn(r["tier"], vocab.CLI_TIERS, r["command"])
        # the ~20 daily families are core
        core_fams = {r["command"].split()[0] for r in rows if r["tier"] == "core"}
        for fam in ("brief", "status", "task", "claim", "submit", "enter",
                    "evolve", "contract", "board", "memory", "recall", "kb",
                    "policy", "whoami", "msg", "run", "approval", "dept",
                    "process", "graph", "lint"):
            self.assertIn(fam, core_fams, fam)

    def test_default_help_is_concise_core(self):
        rc, out = _capture(["help"])
        self.assertEqual(rc, 0)
        self.assertIn("core tier only", out)
        self.assertIn("--all", out)
        # concise: far fewer family lines than the full registry
        self.assertLess(out.count("\n"), 80)

    def test_help_all_shows_everything(self):
        rc, out_all = _capture(["help", "--all"])
        self.assertEqual(rc, 0)
        _, out_default = _capture(["help"])
        self.assertGreater(len(out_all), len(out_default))
        self.assertNotIn("core tier only", out_all)

    def test_help_json_has_tier_field(self):
        import json
        rc, out = _capture(["--json", "help"])
        self.assertEqual(rc, 0)
        data = json.loads(out)
        fams = data.get("families") if isinstance(data, dict) else data
        self.assertTrue(fams)
        for f in fams:
            # `_compact_payload` omits `tier` when it is the `ops` default (the
            # 7,200 B index budget); a missing key reads as `ops`, never as unset.
            self.assertIn(f.get("tier", "ops"), vocab.CLI_TIERS,
                          f.get("line") or f.get("command"))


class McpTiers(unittest.TestCase):
    def test_default_slim_core_all_tools_full(self):
        os.environ.pop("HOLON_MCP_ALL_TOOLS", None)
        slim = mcp.tools()
        os.environ["HOLON_MCP_ALL_TOOLS"] = "1"
        try:
            full = mcp.tools()
        finally:
            os.environ.pop("HOLON_MCP_ALL_TOOLS", None)
        self.assertLess(len(slim), len(full))
        slim_names = {t["name"] for t in slim}
        full_names = {t["name"] for t in full}
        self.assertTrue(slim_names < full_names)
        # core families are present in the slim surface
        self.assertIn("holon_status", slim_names | {n for n in slim_names})

    def test_call_refuses_non_core_under_default(self):
        # A non-core command name is not callable on the slim surface.
        os.environ.pop("HOLON_MCP_ALL_TOOLS", None)
        slim = {t["name"] for t in mcp.tools()}
        # find a registered non-core family tool name to prove the fence
        noncore = None
        for c in cli.REGISTRY:
            if cli.tier_of(c) != "core" and len(c.path) >= 2:
                noncore = "holon_" + "_".join(c.path)
                break
        self.assertIsNotNone(noncore)
        self.assertNotIn(noncore, slim)


class EvolutionKeyDedup(unittest.TestCase):
    def _validate(self, evo):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            cfg, errors = control_config.validate_control_config({"evolution": evo})
        return cfg, errors, caught

    def test_legacy_ops_n_alone_warns_deprecated(self):
        _, _, caught = self._validate({"emp_ops_n": 5})
        self.assertTrue(any(issubclass(w.category, DeprecationWarning)
                            and "emp_ops_n" in str(w.message) for w in caught))

    def test_every_ops_wins_over_divergent_ops_n(self):
        _, _, caught = self._validate({"emp_every_ops": 10, "emp_ops_n": 5})
        self.assertTrue(any("emp_every_ops" in str(w.message) and "wins" in str(w.message)
                            for w in caught))
        kw = control_config.evolution_policy_kwargs(
            {"emp_every_ops": 10, "emp_ops_n": 5})
        self.assertEqual(kw["emp_ops_n"], 10)

    def test_canonical_alone_no_warning(self):
        _, _, caught = self._validate({"emp_every_ops": 10})
        self.assertFalse(any("emp_ops_n" in str(w.message) or "emp_every_ops" in str(w.message)
                             for w in caught))
        kw = control_config.evolution_policy_kwargs({"emp_every_ops": 10})
        self.assertEqual(kw["emp_ops_n"], 10)

    def test_zero_every_ops_falls_back_and_warns(self):
        _, _, caught = self._validate({"emp_every_ops": 0, "emp_ops_n": 5})
        self.assertTrue(any(issubclass(w.category, DeprecationWarning)
                            and "emp_ops_n" in str(w.message) for w in caught))
        kw = control_config.evolution_policy_kwargs(
            {"emp_every_ops": 0, "emp_ops_n": 5})
        self.assertEqual(kw["emp_ops_n"], 5)   # legacy is the effective cadence


if __name__ == "__main__":
    unittest.main()
