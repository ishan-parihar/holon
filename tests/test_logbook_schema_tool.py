"""The Logbook schema tool's own guards — run offline, against fakes, on every push.

The migration tool writes a formula into the operator's live workspace, and a formula
that is wrong is wrong on 7,984 rows at once. Two defects were found by running it
rather than by reading it, and both are pinned here:

- **the formula carried four Type names the select does not offer.** `Subjective`,
  `Relational`, `ScreenTime` and `Sleep` were synonyms from an earlier vocabulary, left
  in the expression as dead text. Dead branches read as healthy: the formula evaluated
  correctly for every row and still disagreed with the map it was generated from.
- **the `formulas` phase would have resurrected the retired `Amount` column.** Amount
  was retired because it disagreed with the stored `Value` on 829 of 997 money rows;
  re-running the phase that set it would have put the disagreement back.

What is pinned:

- the formula names exactly the Types the map in force names, and nothing else;
- the formula is generated from the map, so a Type name appears in the generated text
  and nowhere in the generator's source;
- the map has one home — the workspace's Streams — and the fallback literal is only
  used when no streams were read, and says so;
- the `formulas` phase never writes a retired property.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "tools" / "migrate_logbook_schema.py"


def load_tool():
    """The migration tool, imported without touching the network."""
    spec = importlib.util.spec_from_file_location("migrate_logbook_schema", TOOL)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    # The client is imported at module load and wants a token; a fake is enough,
    # because every function under test takes its data as an argument.
    if "lifeos_client" not in sys.modules:
        sys.modules["lifeos_client"] = type(sys)("lifeos_client")
    spec.loader.exec_module(mod)
    return mod


M = load_tool()


def stream_row(name, type_, dimension):
    """One Streams row, shaped the way the tool reads it."""
    return {"properties": {
        "Name": {"type": "title", "title": [{"plain_text": name}]},
        "Type": {"type": "select", "select": {"name": type_}},
        "Dimension": {"type": "select", "select": {"name": dimension}},
    }}


class TestTheMapHasOneHome(unittest.TestCase):
    def test_the_map_comes_from_the_streams(self):
        streams = {"Sleep": stream_row("Sleep", "Activity", "body"),
                   "Income": stream_row("Income", "Money", "resources")}
        self.assertEqual(M.load_type_map(streams), {"Activity": "body", "Money": "resources"})

    def test_there_is_no_fallback_map_any_more(self):
        """The literal carried four dead Type names; a quiet failure used it."""
        self.assertFalse(hasattr(M, "TYPE_TO_DIMENSION"),
                         "the map has one home — the Streams — and no second copy")
        with self.assertRaises(ValueError):
            M.type_map({})

    def test_a_conflicting_pair_is_refused_not_resolved_by_query_order(self):
        """Two streams, one Type, two Dimensions: the tool must not pick one."""
        streams = {"a": stream_row("a", "Mind", "mind"),
                   "b": stream_row("b", "Mind", "spirit")}
        with self.assertRaises(ValueError) as caught:
            M.load_type_map(streams)
        self.assertIn("Mind", str(caught.exception))

    def test_a_stream_with_no_type_or_no_dimension_does_not_become_a_mapping(self):
        streams = {"x": stream_row("x", "Activity", ""),
                   "y": stream_row("y", "", "body")}
        self.assertEqual(M.load_type_map(streams), {})


class TestTheFormula(unittest.TestCase):
    def test_it_names_exactly_the_types_the_map_names(self):
        tmap = {"Activity": "body", "Mind": "mind"}
        expression = M.dimension_formula(tmap)
        named = M.formula_type_names(expression)
        self.assertEqual(sorted(set(named)), ["Activity", "Mind"])

    def test_a_type_name_appears_in_the_generated_text_and_nowhere_in_the_generator(self):
        """The map has one home: the generator's source holds no Type literal."""
        source = TOOL.read_text(encoding="utf-8")
        body = source.split("def dimension_formula(")[1].split("def formula_type_names(")[0]
        self.assertNotIn('"Activity"', body)
        self.assertNotIn('"Money"', body)
        self.assertNotIn('"Mind"', body)

    def test_every_dimension_in_the_map_gets_a_branch(self):
        tmap = {"Activity": "body", "Mind": "mind", "Spirit": "spirit",
                "Money": "resources", "Interaction": "social", "Work": "systems"}
        expression = M.dimension_formula(tmap)
        for dim in M.DIMENSIONS:
            self.assertIn(f'"{dim}"', expression)

    def test_a_type_outside_the_six_dimensions_is_not_silently_dropped(self):
        """An unmapped Type lands in 'unassigned' rather than in another dimension."""
        expression = M.dimension_formula({"Activity": "body"})
        self.assertTrue(expression.endswith('"unassigned"' + ")" * len(M.DIMENSIONS)))

    def test_the_formula_is_deterministic(self):
        tmap = {"Activity": "body", "Diet": "body"}
        self.assertEqual(M.dimension_formula(tmap), M.dimension_formula(dict(tmap)))


class TestTheFormulasPhaseDoesNotResurrectRetiredColumns(unittest.TestCase):
    def test_the_phase_writes_only_the_dimension(self):
        source = TOOL.read_text(encoding="utf-8")
        phase = source.split("def phase_formulas(")[1].split("def phase_")[2] \
            if "def phase_formulas(" in source else ""
        body = source.split("def phase_formulas(")[1].split("\n# ---")[0]
        self.assertNotIn('"Amount"', body)
        self.assertIn('"Dimension"', body)

    def test_amount_is_not_in_the_live_schema_and_must_not_be_written(self):
        """Amount was retired; the phase that used to set it must not set it again."""
        body = TOOL.read_text(encoding="utf-8").split("def phase_formulas(")[1].split("\n# ---")[0]
        self.assertNotIn("Amount", body.replace("Amount is RETIRED", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
