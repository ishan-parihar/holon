#!/usr/bin/env python3
"""A dual pair is one relation in two places: retiring one half removes the other.

Notion builds a dual (synced) relation as ONE relation with two named halves. So
retiring a property is not always retiring a property: it can be half of a pair, and
the other half goes away with it — later, silently, with nothing in the API telling
you why.

That happened here. I retired the Logbook's `Evidences` relation (0 rows, 0 readers,
and it pointed a raw log row straight at a Trajectory row). The Trajectory's `Logs`
was its twin. The Logbook half went away at 00:50; the Trajectory half disappeared at
some point before 04:44, and the only thing that told me was the verifier's schema
check firing two and a half hours later. The review had flagged exactly this class as
unchecked ("whether Drawn From and Distilled Into are dual relations") and I left it
unchecked.

So the pairs are declared, in one place, by the build that created them, and the guard
is that a retirement names the twin it breaks. This test reads the declaration, not
the live workspace, so it runs offline with the rest of the suite.
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"

spec = importlib.util.spec_from_file_location("verify_trajectory", TOOLS / "verify_trajectory.py")
V = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = V
if "notion_client" not in sys.modules:
    sys.modules["notion_client"] = type(sys)("notion_client")
    sys.modules["notion_client"].get = lambda *a, **k: {}
    sys.modules["notion_client"].query_data_source = lambda *a, **k: []
    sys.modules["notion_client"].plain_text = lambda x: ""
spec.loader.exec_module(V)


class TestADualPairRetiresTogether(unittest.TestCase):
    """The rule, and the guard that a future retirement will see its twin."""

    def test_the_pair_is_declared_where_it_was_built(self):
        """A pair is only visible where the build that made it names both halves."""
        source = (TOOLS / "step2_additive.py").read_text(encoding="utf-8")
        self.assertIn('"Logs"', source)
        self.assertIn('"synced_property_name"', source,
                      "the twin's name is in the declaration, not in someone's memory")

    def test_the_verifier_names_both_halves_of_the_retired_pair(self):
        """A check that expects one half is a check that can be half-satisfied."""
        source = (TOOLS / "verify_trajectory.py").read_text(encoding="utf-8")
        body = source.split("Trajectory.Logs (Logbook.Evidences' twin) is gone")[-1]
        body = body.split("def ")[0]
        self.assertIn("Evidences", body,
                      "the check names the twin it retired, not only the half that existed")

    def test_the_lesson_is_written_down_in_the_verifier(self):
        """The next agent needs the reason, or the twin surprise repeats."""
        source = (TOOLS / "verify_trajectory.py").read_text(encoding="utf-8")
        self.assertIn("dual", source)
        self.assertIn("synced", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
