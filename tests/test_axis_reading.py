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

import unittest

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


if __name__ == "__main__":
    unittest.main()