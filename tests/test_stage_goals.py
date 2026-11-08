#!/usr/bin/env python3
"""A stage goal is an initiative whose `axis` names the axis and whose `next_rung` names the
target. An all-entry field pair is allowed to be empty, so the pair has to be CHECKED: a
`next_rung` with no `axis` reads as a claim on any axis at all, which is the shortest way to
a wrong goal."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
GENOME = os.path.join(ROOT, "scripts", "genome")
BP = os.path.join(ROOT, "genome", "blueprints", "goal-pipeline.toml")


class StageGoals(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="sg-test-")

    def g(self, *a, ok=(0,)):
        r = subprocess.run([sys.executable, GENOME, *a], cwd=self.home, capture_output=True,
                           text=True, env={**os.environ, "GENOME_AGENT_ID": "test"})
        self.assertIn(r.returncode, ok, f"genome {' '.join(a)}: {r.stderr[-260:]}")
        return r.stdout

    def id_of(self, kind, title_fragment):
        """The first live entity of a kind whose title matches, or None."""
        for line in self.g("find", kind, "--json").splitlines():
            try:
                for e in json.loads(line):
                    if title_fragment.lower() in e["title"].lower() \
                       and e["state"] != "superseded":
                        return e["id"]
            except Exception:
                pass
        return None

    def spine_ids(self):
        """serve→telos and moves→vector are required from `committed`, so link them."""
        return self.id_of("telos", "") or self.g("new", "telos", "--title", "the telos").split()[0], \
            self.id_of("vector", "") or self.g("new", "vector", "--title", "a vector").split()[0]

    def test_a_stage_goal_is_an_initiative_with_an_axis_and_a_rung(self):
        self.g("init", "--blueprint", BP)
        telos, vector = self.spine_ids()
        self.g("new", "initiative", "--title", "raise Social",
               "--set", "axis=axis-social", "--set", "next_rung=12",
               "--set", "lifeos_key=axis-social",
               "--link", f"serves={telos}", "--link", f"moves={vector}")
        out = self.g("view", "stage-goals")
        self.assertIn("axis-social", out, "a stage goal must appear in the view that lists them")
        self.assertIn("12", out)

    def test_an_unnamed_axis_with_a_rung_is_refused_by_the_view(self):
        """A rung with no axis is not a smaller goal; it is a goal that could be anything."""
        self.g("init", "--blueprint", BP)
        telos, vector = self.spine_ids()
        self.g("new", "initiative", "--title", "a rung aiming nowhere",
               "--set", "next_rung=12", "--link", f"serves={telos}", "--link", f"moves={vector}")
        out = self.g("view", "stage-goals")
        self.assertNotIn("nowhere", out,
                         "a next_rung without an axis must not read as a stage goal")


if __name__ == "__main__":
    unittest.main(verbosity=2)
