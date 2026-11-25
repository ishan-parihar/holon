"""The rollup's own guards — the week boundary, the money, and the section.

Three defects were found by running the rollup against the live workspace rather
than by reading it, and each is pinned here:

- **the week boundary was in the wrong timezone.** A server-side `Date on_or_after`
  filter is evaluated in UTC, so a row that starts at 00:00 or 01:00 IST on the
  Monday falls before the boundary and is dropped without a word. Measured on
  2026-W37: the filter returned 27 rows and the local rule 29 — a Reels row at 00:00
  and a Sleep row at 01:00 were invisible to their own week, and the first real
  rollup under-reported the body by two entries.
- **the money was summed across streams.** A single `net` adds an income, an
  expense, a movement and a balance, which is the class of error the retired Amount
  column died of. Each stream's own `Value Means` says what its number is, so the
  money is reported per stream.
- **the section was appended, not replaced.** Re-running the rollup inserted a
  second copy at the top of the page, and the operator's review — which lives in the
  same body — was never protected.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "tools" / "weekly_dimension_rollup.py"

spec = importlib.util.spec_from_file_location("weekly_dimension_rollup", TOOL)
R = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = R
if "lifeos_client" not in sys.modules:
    sys.modules["lifeos_client"] = type(sys)("lifeos_client")
spec.loader.exec_module(R)


NAMES = {"s-Income": "Income", "s-Expense": "Expense", "s-Transfer": "Transfer",
         "s-Runway snapshot": "Runway snapshot", "s-Chores": "Chores"}
# The Streams table declares what each money stream's number IS. The tool reads that
# declaration; it does not carry a second list of stream names.
CLASSES = {"s-Income": "income", "s-Expense": "expense", "s-Transfer": "transfer",
           "s-Runway snapshot": "balance"}


def row(name, start, end=None, access="", value=None, unit="", stream="", dim="body"):
    props = {
        "Name": {"type": "title", "title": [{"plain_text": name}]},
        "Date": {"type": "date", "date": {"start": start, "end": end}},
        "Access": {"type": "select", "select": {"name": access} if access else None},
        "Dimension": {"type": "formula", "formula": {"type": "string", "string": dim}},
    }
    if value is not None:
        props["Value"] = {"type": "number", "number": value}
        props["Unit"] = {"type": "select", "select": {"name": unit} if unit else None}
    if stream:
        props["Stream"] = {"type": "relation", "relation": [{"id": "s-" + stream}]}
    return {"id": name, "properties": props}


@contextlib.contextmanager
def patch_client(rows):
    """Point the tool's client at fake rows for the duration of one check."""
    original = R.L
    R.L = FakeClient(rows)
    try:
        yield
    finally:
        R.L = original


class FakeClient:
    """A client that answers with the rows it is given."""

    DS = {"Logbook": "lb", "Streams": "st", "Cadence": "cd"}

    def __init__(self, rows):
        self.rows = rows

    def query_data_source(self, ds, page_size=100, **kwargs):
        return list(self.rows)


class TestTheWeekBoundary(unittest.TestCase):
    def test_a_row_that_starts_at_midnight_on_the_monday_is_in_the_week(self):
        rows = [row("Reels", "2026-09-07T00:00:00.000+05:30", "2026-09-07T01:00:00.000+05:30")]
        with patch_client(rows):
            got = R.rows_between(dt.date(2026, 9, 7), dt.date(2026, 9, 13))
        self.assertEqual([r["id"] for r in got], ["Reels"])

    def test_a_sealed_row_is_excluded(self):
        rows = [row("Secret", "2026-09-08T10:00:00.000+05:30", access="Sealed"),
                row("Public", "2026-09-08T11:00:00.000+05:30")]
        with patch_client(rows):
            got = R.rows_between(dt.date(2026, 9, 7), dt.date(2026, 9, 13))
        self.assertEqual([r["id"] for r in got], ["Public"])

    def test_a_row_outside_the_week_is_not_in_it(self):
        rows = [row("Before", "2026-09-06T23:00:00.000+05:30"),
                row("After", "2026-09-14T00:00:00.000+05:30")]
        with patch_client(rows):
            got = R.rows_between(dt.date(2026, 9, 7), dt.date(2026, 9, 13))
        self.assertEqual(got, [])


class TestTheMoney(unittest.TestCase):
    def test_each_stream_is_summed_under_its_own_rule(self):
        rows = [
            row("Pay", "2026-09-08T10:00:00.000+05:30", value=1000, unit="INR", stream="Income", dim="resources"),
            row("Rent", "2026-09-08T11:00:00.000+05:30", value=-500, unit="INR", stream="Expense", dim="resources"),
            row("Move", "2026-09-08T12:00:00.000+05:30", value=-200, unit="INR", stream="Transfer", dim="resources"),
            row("Balance", "2026-09-08T13:00:00.000+05:30", value=4200, unit="INR", stream="Runway snapshot", dim="resources"),
        ]
        cell = R.rollup(rows, NAMES, CLASSES)["resources"]
        # income and expense are summed, each with its own sign
        self.assertEqual(cell["money"]["Income"], 1000)
        self.assertEqual(cell["money"]["Expense"], -500)
        # a transfer is a movement: counted and measured gross, NEVER summed
        self.assertNotIn("Transfer", cell["money"])
        self.assertEqual(cell["transfers"], 1)
        self.assertEqual(cell["movement"], 200)
        # a balance is the latest snapshot, never a sum of snapshots
        self.assertNotIn("Runway snapshot", cell["money"])
        self.assertEqual(cell["balance"], 4200)
        # and there is no single net that adds them together
        self.assertNotIn("net", cell)

    def test_the_line_names_each_stream_with_its_own_total(self):
        rows = [row("Pay", "2026-09-08T10:00:00.000+05:30", value=1000, unit="INR", stream="Income", dim="resources"),
                row("Move", "2026-09-08T12:00:00.000+05:30", value=-200, unit="INR", stream="Transfer", dim="resources")]
        line = R.line_for("resources", R.rollup(rows, NAMES, CLASSES)["resources"], {})
        self.assertIn("Income 1,000", line)
        # the movement is reported as a count and a gross, never as a signed sum
        self.assertIn("moved between accounts 200 over 1 rows", line)
        self.assertNotIn("Transfer -200", line)

    def test_a_row_without_a_value_contributes_no_money(self):
        rows = [row("Walk", "2026-09-08T10:00:00.000+05:30", stream="Chores")]
        self.assertEqual(R.rollup(rows, NAMES, CLASSES)["body"]["money"], {})


class TestTheOrderTheOperatorReads(unittest.TestCase):
    """The order is the thing the operator reads, and the guard checked the count."""

    def test_the_lines_render_in_the_dimension_order(self):
        """Every block was written with the SAME anchor, so each landed above the last."""
        import types

        class BlockClient:
            """Records the blocks in the order the tool asks for them to be written."""

            def __init__(self):
                self.written = []
                self.blocks = [{"id": "h", "type": "heading_2",
                                "heading_2": {"rich_text": [{"plain_text": "The rollup"}]}}]

            def get(self, path, **kwargs):
                return {"results": list(self.blocks)}

            def patch(self, path, body):
                if "children" in body:
                    for child in body["children"]:
                        text = "".join(t.get("text", {}).get("content", "")
                                       for t in child["paragraph"]["rich_text"])
                        self.written.append((body.get("after"), text))
                        self.blocks.append({"id": f"b{len(self.written)}", "type": "paragraph",
                                            "paragraph": {"rich_text": [{"plain_text": text}]}})
                    return {"results": [{"id": f"b{len(self.written)}"}]}
                return {}

            def delete(self, path, **kwargs):
                return {}

        client = BlockClient()
        original = R.L
        R.L = client
        try:
            lines = ["  body        12 entries", "  mind         1 entries",
                     "  social      15 entries"]
            R.replace_section("page", lines)
        finally:
            R.L = original
        texts = [text for _, text in client.written]
        self.assertEqual(texts, ["body        12 entries", "mind         1 entries",
                                  "social      15 entries", R.ROLLUP_NOTE],
                         "the section must read in the order it was written, note last")
        # and each block is anchored after the one before it, not after the heading
        afters = [after for after, _ in client.written]
        self.assertEqual(afters[0], "h")
        self.assertNotEqual(afters[1], "h",
                            "the same anchor twice is what reversed the section")


class TestTheStreamsThatFired(unittest.TestCase):
    def test_the_line_names_the_streams_that_fired(self):
        """`Stream` is a RELATION: the name is in the target, not in the row.

        The rollup read the relation as text and found nothing, so the "the streams
        that fired" half of every line has been empty since the rollup was written —
        a feature that read as working because the line still had a count in it.
        """
        rows = [row("Scroll", "2026-09-08T10:00:00.000+05:30", stream="Chores")]
        line = R.line_for("body", R.rollup(rows, NAMES, CLASSES)["body"], {})
        self.assertIn("Chores ×1", line)

    def test_a_row_whose_stream_is_not_in_the_lookup_names_no_stream(self):
        rows = [row("Scroll", "2026-09-08T10:00:00.000+05:30", stream="Unknown")]
        line = R.line_for("body", R.rollup(rows, {})["body"], {})
        self.assertNotIn("×", line)


class TestTheSection(unittest.TestCase):
    def test_the_rollup_heading_is_the_one_it_writes(self):
        self.assertEqual(R.ROLLUP_HEADING, "The rollup")

    def test_the_old_section_is_replaced_and_the_review_below_is_kept(self):
        """A page with the rollup and then the operator's review: the review stays."""
        blocks = [
            {"id": "h", "type": "heading_2", "heading_2": {"rich_text": [{"plain_text": "The rollup"}]}},
            {"id": "o1", "type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "old line"}]}},
            {"id": "o2", "type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "another old line"}]}},
            {"id": "r", "type": "heading_2", "heading_2": {"rich_text": [{"plain_text": "The review"}]}},
            {"id": "rev", "type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "my judgement"}]}},
        ]
        deleted = []

        def fake_blocks_of(page_id):
            return blocks

        def fake_delete(block_id):
            deleted.append(block_id)

        appended = []

        def fake_append(page_id, text, after):
            appended.append((text, after))

        original = (R.blocks_of, R._delete, R._append_paragraph)
        R.blocks_of, R._delete, R._append_paragraph = fake_blocks_of, fake_delete, fake_append
        try:
            n_deleted, n_written = R.replace_section("p", ["  body  12 entries"])
        finally:
            R.blocks_of, R._delete, R._append_paragraph = original
        self.assertEqual(deleted, ["o1", "o2"])
        self.assertNotIn("rev", deleted)
        self.assertEqual(n_written, 2)
        self.assertEqual(appended[0][0], "body  12 entries",
                         "the section reads in the order it was written, the note last")


class TestOneDefinitionPerName(unittest.TestCase):
    """A4: a fix committed above the old body is overridden by it, silently.

    `stream_of`, `week_bounds`, `cadence_week` and `rows_between` were each defined TWICE in this
    one module (68/111, 76/119, 81/124, 90/133). Python keeps the last definition, so the first
    block was dead -- and the dead copy was the CORRECT one: it delegated to
    `lifeos_rules.week_rows`, which drops Sealed, Void AND unassigned, while the live copy at :133
    was the older hand-rolled loop that drops only Sealed.

    Its own docstring said "Sealed rows are excluded" while the dead copy's explained that dropping
    only sealed "is how one week came to have two numbers, one on the Cadence page and one in the
    reading." The fix was written, committed above the old body, and silently overridden by it.

    WHY THE EXISTING GUARDS MISSED IT. `test_a_sealed_row_is_excluded` pins the ONE kind both
    copies drop. A test that only covers the population where the two implementations agree passes
    with the defect wide open -- so the guard below pins the other two kinds, and the AST check
    pins the structural property no behavioural test can see.
    """

    def _rows(self):
        rows = [
            row("Sealed", "2026-09-08T10:00:00.000+05:30", access="Sealed", dim="A1"),
            row("Kept", "2026-09-08T12:00:00.000+05:30", dim="A1"),
        ]
        # the `row` helper has no Status property, so the withdrawn row is built here
        void = row("Void", "2026-09-08T10:30:00.000+05:30", dim="A1")
        void["properties"]["Status"] = {"type": "select", "select": {"name": "Void"}}
        rows.append(void)
        # and "unassigned" is a formula returning nothing, which `text_of` reads as ""
        unassigned = row("Unassigned", "2026-09-08T11:00:00.000+05:30")
        unassigned["properties"]["Dimension"] = {
            "type": "formula", "formula": {"type": "string", "string": ""}}
        rows.append(unassigned)
        return rows

    def test_a_void_row_is_excluded(self):
        with patch_client(self._rows()):
            got = R.rows_between(dt.date(2026, 9, 7), dt.date(2026, 9, 13))
        self.assertNotIn("Void", [r["id"] for r in got],
                         "a withdrawn row is not in the week")

    def test_an_unassigned_row_is_excluded(self):
        with patch_client(self._rows()):
            got = R.rows_between(dt.date(2026, 9, 7), dt.date(2026, 9, 13))
        self.assertNotIn("Unassigned", [r["id"] for r in got],
                         "a row with no dimension has nowhere to go")

    def test_only_the_kept_row_survives(self):
        with patch_client(self._rows()):
            got = R.rows_between(dt.date(2026, 9, 7), dt.date(2026, 9, 13))
        self.assertEqual([r["id"] for r in got], ["Kept"],
                         "the rollup and the Cadence page must have ONE rule")

    def test_no_name_is_defined_twice(self):
        """The structural property: a duplicate definition is dead code that reads as live.

        Asserted on the AST rather than on behaviour, because the two copies AGREE on the sealed
        case -- which is why a behavioural suite stayed green through the defect.
        """
        import ast
        names: dict[str, list[int]] = {}
        for n in ast.parse(TOOL.read_text()).body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names.setdefault(n.name, []).append(n.lineno)
        dupes = {k: v for k, v in names.items() if len(v) > 1}
        self.assertEqual({}, dupes, f"these names are defined more than once: {dupes}")



if __name__ == "__main__":
    unittest.main(verbosity=2)
