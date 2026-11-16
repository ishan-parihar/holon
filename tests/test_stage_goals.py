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

    def axis_id(self, lifeos_key):
        """The axis whose `lifeos_key` is this -- the value an initiative's `axis` field names.

        The blueprint seeds five axes, each carrying a `lifeos_key` (`axis-social` and
        friends). An initiative's `axis` field holds that key, so the field is only
        checkable against a real axis if the test resolves the same way a reader would.
        """
        for line in self.g("find", "axis", "--json").splitlines():
            try:
                for e in json.loads(line):
                    if (e.get("fields") or {}).get("lifeos_key") == lifeos_key \
                       and e["state"] != "superseded":
                        return e["id"]
            except Exception:
                pass
        return None

    def spine_ids(self):
        """An AXIS and a VECTOR, which is what `compounds` and `moves` require (min 1 each).

        This used to return the telos and link it with `serves=`. Two things were wrong with
        that, and both are the blueprint's own: `serves` is an AXIS relation (axis → telos),
        not an initiative one, so the write was refused; and the design is explicit that the
        chain is `telos ← axis ← initiative`, "never a direct hop to the telos" -- an
        initiative that serves the telos directly has skipped the axis that is the whole point
        of the spine. So the test now walks the chain it is asserting.
        """
        telos = self.id_of("telos", "") \
            or self.g("new", "telos", "--title", "the telos").split()[0]
        axis = self.axis_id("axis-social") \
            or self.g("new", "axis", "--title", "Social",
                      "--set", "lifeos_key=axis-social",
                      "--link", f"serves={telos}").split()[0]
        vector = self.id_of("vector", "") \
            or self.g("new", "vector", "--title", "a vector").split()[0]
        return axis, vector

    def test_a_stage_goal_is_an_initiative_with_an_axis_and_a_rung(self):
        self.g("init", "--blueprint", BP)
        axis, vector = self.spine_ids()
        self.g("new", "initiative", "--title", "raise Social",
               "--set", "axis=axis-social", "--set", "next_rung=12",
               "--set", "lifeos_key=axis-social",
               "--link", f"compounds={axis}", "--link", f"moves={vector}")
        out = self.g("view", "stage-goals")
        self.assertIn("axis-social", out, "a stage goal must appear in the view that lists them")
        self.assertIn("12", out)

    def test_an_unnamed_axis_with_a_rung_is_refused_by_the_view(self):
        """A rung with no axis is not a smaller goal; it is a goal that could be anything."""
        self.g("init", "--blueprint", BP)
        axis, vector = self.spine_ids()
        self.g("new", "initiative", "--title", "a rung aiming nowhere",
               "--set", "next_rung=12", "--link", f"compounds={axis}",
               "--link", f"moves={vector}")
        out = self.g("view", "stage-goals")
        self.assertNotIn("nowhere", out,
                         "a next_rung without an axis must not read as a stage goal")

    def test_the_rung_without_an_axis_is_reported_by_lint(self):
        """Excluding it from the list is only half the rule.

        `stage-goals` filters on `axis!=""`, so an unnamed rung is absent from the list --
        and a thing absent from a list is indistinguishable from a thing that does not exist.
        The design asks for a measure, not merely a filter: the pair has to be CHECKED,
        because an all-entry field pair is allowed to be empty. So `genome lint` reports it
        (E512), and this asserts both directions: the malformed row is named, and a
        well-formed stage goal is not.
        """
        self.g("init", "--blueprint", BP)
        axis, vector = self.spine_ids()
        self.g("new", "initiative", "--title", "a rung aiming nowhere",
               "--set", "next_rung=12", "--link", f"compounds={axis}",
               "--link", f"moves={vector}")
        linted = self.g("lint", ok=(0, 1, 2))
        # lint names the entity by id and slug, not by the display title -- the row it
        # prints is the path of the entity's own file, which is what an operator opens.
        self.assertIn("a-rung-aiming-nowhere", linted,
                      "a rung with no axis is reported, not merely left out of the list")
        self.assertIn("E512", linted, "and it is named as the cross-field rule it is")
        # the other direction: a stage goal with both fields is not a defect
        self.g("new", "initiative", "--title", "raise Social",
               "--set", "axis=axis-social", "--set", "next_rung=12",
               "--link", f"compounds={axis}", "--link", f"moves={vector}")
        linted = self.g("lint", ok=(0, 1, 2))
        self.assertNotIn("raise-Social", linted,
                         "a stage goal with both fields is not a defect")


if __name__ == "__main__":
    unittest.main(verbosity=2)
