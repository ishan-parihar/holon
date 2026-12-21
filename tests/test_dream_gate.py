"""B.5 — the dream pass is WIRED but GATED: `[dream] enabled` (default false) is the
only key that decides whether the heartbeat runs it, `auto_commit` is a separate
default-false key, and the BYLAWS §6 table documents both. Empty `dream_runs` /
`dream_mutations` on a default instance is the gate holding, not a broken mechanism."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.helpers import KernelCase  # noqa: E402

from holon.execution.kernel_lib import DEFAULT_CONFIG  # noqa: E402


class TheGateIsTheConfig(KernelCase):
    def test_enabled_ships_false_and_auto_commit_ships_false(self):
        self.assertIs(DEFAULT_CONFIG["dream"]["enabled"], False)
        self.assertIs(DEFAULT_CONFIG["dream"]["auto_commit"], False)

    def test_a_disabled_dream_never_runs_off_the_heartbeat(self):
        # Even with runs in the estate to review, `_dream_if_due` answers None:
        # the tables stay empty because the gate is closed, and that is correct.
        self.assertIsNone(self.k._dream_if_due())
        n = self.k.mconn.execute("SELECT count(*) FROM dream_runs").fetchone()[0]
        self.assertEqual(n, 0)

    def test_enabling_runs_a_pass_but_still_refuses_auto_commit(self):
        self.k.config["dream"]["enabled"] = True
        self.k.config["dream"]["auto_commit"] = False
        out = self.k._dream_if_due()
        # A pass may legitimately find nothing to review on a fresh estate; what
        # matters is the gate let it run and it did not commit unattended.
        self.assertIsNotNone(out)
        self.assertNotEqual(out.get("status"), "committed")

    def test_the_bylaws_table_documents_the_gate(self):
        doc = (Path(__file__).resolve().parents[1] / "docs" / "BYLAWS.md").read_text()
        for key in ("`[dream]` | `enabled`", "`[dream]` | `auto_commit`",
                    "`[dream]` | `limit`", "`[dream]` | `lease_s`"):
            self.assertIn(key, doc, f"BYLAWS §6 lost the {key} row")


if __name__ == "__main__":
    unittest.main()
