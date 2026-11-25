"""The axis reading, the canon axis, and the A5 slope — the genome's missing number.

Three records name this as the rate-limiting gap (`2026-11-18-telos-and-the-four-drives.md` §3.2,
`2026-11-20-operational-state.md` §2, `2026-11-25-the-operational-thesis.md` T3): the genome can
say what an axis *is* and cannot say where the operator *stands* on it, so the case the telos was
asked about — "the substrate is failing while ambition rises" — is structurally unreportable.

The guards here are about the three ways that gap gets papered over:

  1. a reading with no artefact behind it (the playbook: a number without evidence is a guess),
  2. two live axes claiming the same canonical axis (the drift AD-006 replaced),
  3. a slope rule that stays silent when one axis is falling and another rising.
"""

import re
import unittest
from pathlib import Path

from holon.integrity import lint


def axis(name, state="current", canon=None, current=None, as_of=None, evidence=None):
    """An axis entity in the shape pack_genome reads from the goal-pipeline."""
    e = {"id": name, "state": state, "fields": {}}
    if canon is not None:
        e["fields"]["canon_axis"] = canon
    if current is not None:
        e["fields"]["current"] = str(current)
    if as_of is not None:
        e["fields"]["as_of"] = as_of
    if evidence is not None:
        e["fields"]["reading_evidence"] = evidence
    return e


class CanonAxisIsOneToOne(unittest.TestCase):
    """E514: every live axis names its canonical axis, and no two live axes share one."""

    def test_a_live_axis_with_no_canon_axis_is_reported(self):
        found = lint.genome_axis_problems([axis("AX-006")])
        self.assertEqual(1, len(found))
        self.assertEqual("AX-006", found[0][0], "the finding names the axis it is about")
        self.assertIn("E514", found[0][1])

    def test_a_live_axis_with_a_canon_axis_is_quiet(self):
        self.assertEqual([], lint.genome_axis_problems([axis("AX-006", canon="axis-physical")]))

    def test_two_live_axes_sharing_one_canon_axis_are_reported(self):
        found = lint.genome_axis_problems([
            axis("AX-006", canon="axis-social"),
            axis("AX-003", canon="axis-social"),
        ])
        self.assertEqual(1, len(found), found)
        self.assertIn("E514", found[0][1])

    def test_a_superseded_axis_does_not_occupy_the_canon(self):
        """Supersede, never delete: a tombstone must not make the rule fire."""
        self.assertEqual([], lint.genome_axis_problems([
            axis("AX-001", state="superseded", canon="axis-social"),
            axis("AX-003", state="current", canon="axis-social"),
        ]))


class AReadingNamesItsArtefact(unittest.TestCase):
    """A number with no evidence is a guess, and the report must not carry it."""

    def test_a_reading_with_no_evidence_is_reported(self):
        found = lint.genome_axis_problems([axis("AX-006", canon="axis-physical", current=11)])
        self.assertTrue(any("evidence" in p for _, p in found), found)

    def test_a_reading_with_evidence_and_a_date_is_quiet(self):
        self.assertEqual([], lint.genome_axis_problems([
            axis("AX-006", canon="axis-physical", current=11, as_of="2026-11-25",
                 evidence="lens/readings/RD-011-vitality-11.md"),
        ]))

    def test_a_current_with_no_as_of_is_reported(self):
        found = lint.genome_axis_problems([
            axis("AX-006", canon="axis-physical", current=11, as_of=None,
                 evidence="lens/readings/RD-011-vitality-11.md"),
        ])
        self.assertTrue(any("as_of" in p for _, p in found), found)

    def test_a_current_with_no_evidence_is_reported(self):
        found = lint.genome_axis_problems([
            axis("AX-006", canon="axis-physical", current=11, as_of="2026-11-25"),
        ])
        self.assertTrue(any("reading_evidence" in p for _, p in found), found)


class TheSlopeIsWhereItPoints(unittest.TestCase):
    """A5 is a relation between readings, never a level (canonical model §2)."""

    def test_one_axis_falling_while_another_rises_is_reported(self):
        found = lint.genome_slope_problems([
            axis("AX-006", canon="axis-physical", current=9, as_of="2026-11-25"),
            axis("AX-007", canon="axis-immaterial-subjective", current=12, as_of="2026-11-25"),
        ], previous={"AX-006": 11, "AX-007": 10})
        self.assertEqual(1, len(found), found)
        self.assertIn("A5", found[0])

    def test_every_axis_moving_the_same_way_is_quiet(self):
        self.assertEqual([], lint.genome_slope_problems([
            axis("AX-006", canon="axis-physical", current=9, as_of="2026-11-25"),
            axis("AX-007", canon="axis-immaterial-subjective", current=8, as_of="2026-11-25"),
        ], previous={"AX-006": 11, "AX-007": 10}))

    def test_a_first_reading_has_no_slope_and_is_quiet(self):
        self.assertEqual([], lint.genome_slope_problems([
            axis("AX-006", canon="axis-physical", current=11, as_of="2026-11-25"),
        ], previous={}))


class TheBlueprintCarriesTheRatifiedModel(unittest.TestCase):
    """AD-006's own consequence: a fresh init must seed four axes, not the superseded five."""

    def test_the_seed_declares_the_four_ratified_axes(self):
        import re
        from pathlib import Path
        bp = Path(__file__).resolve().parent.parent / "genome" / "blueprints" / "goal-pipeline.toml"
        seed = bp.read_text(encoding="utf-8")
        keys = set(re.findall(r'lifeos_key = "(axis-[a-z-]+)"', seed))
        self.assertEqual(
            {"axis-physical", "axis-immaterial-subjective", "axis-material-systemic", "axis-social"},
            keys,
            "the seed must declare AD-006's four ratified axes and no other",
        )

class TheSlopeRuleSaysWhatItNeeds(unittest.TestCase):
    """B16: A5 cannot fire in this checkout, and the reason is a property, not an oversight.

    `genome_slope_problems` is called by NO production code -- `grep` returns its definition and
    these tests. That is deliberate and the pack's own comment says so: a slope needs the PREVIOUS
    reading, previous readings live in the lens's own store, and that store is not in this
    checkout. Calling it with an empty dict would make it quiet forever, which is the unreachable-
    code defect, so it stays a library the lens's reading pass calls.

    What was missing is the crossing: no test drove the rule with the shape the LENS produces, so
    the contract between them was asserted nowhere. These pin that contract from both sides.
    """

    def test_no_axis_file_in_this_checkout_carries_a_level(self):
        """The rule is quiet HERE by construction, and this says so rather than leaving it implied.

        If a future axis file gains `current:`, this fails and the reader must decide whether the
        pack should start feeding the rule -- which is the decision the comment defers.
        """
        root = Path(__file__).resolve().parents[1] / "goal-pipeline" / "axes"
        axes = sorted(root.glob("*.md"))
        self.assertTrue(axes, "the fixture needs the real axis files to be a test")
        with_level = [p.name for p in axes
                      if re.search(r"^current:", p.read_text(encoding="utf-8"), re.M)]
        self.assertEqual([], with_level,
                         "an axis file now carries a level; the pack must decide whether to feed A5")

    def test_the_rule_reads_the_shape_the_lens_would_supply(self):
        """The crossing: `fields["current"]` and a `previous` keyed by axis id.

        The lens's reading pass builds `{id: float}` from its own store; this is that shape, built
        from the same field the pack's `_axis_entities` reads, so a rename on either side fails.
        """
        a = axis("AX-006", canon="axis-physical", current=9)
        b = axis("AX-007", canon="axis-immaterial-subjective", current=12)
        previous = {a["id"]: 11.0, b["id"]: 10.0}
        self.assertEqual({"AX-006": 11.0, "AX-007": 10.0}, previous)
        found = lint.genome_slope_problems([a, b], previous=previous)
        self.assertEqual(1, len(found), found)
        self.assertIn("AX-006", found[0])
        self.assertIn("AX-007", found[0])

    def test_a_superseded_axis_is_skipped_even_with_a_level(self):
        """The other guard in the loop: a superseded axis is history, not a slope."""
        old = axis("AX-006", canon="axis-physical", current=1)
        old["state"] = "superseded"
        new = axis("AX-007", canon="axis-immaterial-subjective", current=9)
        self.assertEqual([], lint.genome_slope_problems(
            [old, new], previous={"AX-006": 11.0, "AX-007": 2.0}),
            "a superseded axis falling is not the slope")



if __name__ == "__main__":
    unittest.main()
