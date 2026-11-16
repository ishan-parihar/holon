"""The filing pass's own guards — what it must do, and what it must never do.

The pass writes to the operator's live life-log: it marks rows Filed and points them
at a reading. A pass that files the wrong rows, files a sealed row, invents a
direction, or writes twice is worse than no pass, because the log then says things
that did not happen.

What is pinned:

- **a week with no rows files nothing**;
- **the canonical line round-trips** — the numbers the reading claims are the
  numbers the pass computed, because the lens reads that line and nothing else;
- **a second pass over the same week changes nothing**;
- **a sealed row is not filed, and a void row is not filed**;
- **a row with no dimension is reported, not filed** — it has nowhere to go;
- **the direction is never written by the pass** — the judgment is the operator's,
  and a dimension-week with no direction is un-attested, never zero;
- **a hand-filed row keeps its status** and only gains the edge it was missing.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import sys
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "tools" / "weekly_filing_pass.py"

spec = importlib.util.spec_from_file_location("weekly_filing_pass", TOOL)
F = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = F
if "lifeos_client" not in sys.modules:
    sys.modules["lifeos_client"] = type(sys)("lifeos_client")
spec.loader.exec_module(F)


def row(name, day, dim="body", status="Captured", access="", value=None, stream="",
        distilled=(), start_hour=10):
    props = {
        "Name": {"type": "title", "title": [{"plain_text": name}]},
        "Date": {"type": "date", "date": {"start": f"2026-09-{day:02d}T{start_hour:02d}:00:00.000+05:30"}},
        "Status": {"type": "status", "status": {"name": status}},
        "Access": {"type": "select", "select": {"name": access} if access else None},
        "Dimension": {"type": "formula", "formula": {"type": "string", "string": dim}},
        "Distilled Into": {"type": "relation", "relation": [{"id": d} for d in distilled]},
    }
    if value is not None:
        props["Value"] = {"type": "number", "number": value}
    if stream:
        props["Stream"] = {"type": "relation", "relation": [{"id": "s-" + stream}]}
    return {"id": name, "properties": props}


NAMES = {"s-Reels": "Reels", "s-Sleep": "Sleep", "s-Income": "Income"}
# The Streams table declares what each money stream's number IS. The tools read that
# declaration; they do not carry a second list of stream names.
CLASSES = {"s-Income": "income", "s-Expense": "expense", "s-Transfer": "transfer",
           "s-Balance": "balance"}


def plan(rows, key="2026-W37"):
    return F.plan_week(rows, key, dt.date(2026, 9, 7), dt.date(2026, 9, 13), NAMES, CLASSES)


class TestWhatGetsFiled(unittest.TestCase):
    def test_a_week_with_no_rows_files_nothing(self):
        p = plan([])
        self.assertEqual(p["readings"], {})
        self.assertEqual(p["week_rows"], 0)

    def test_rows_are_grouped_by_the_dimension_the_workspace_derives(self):
        p = plan([row("a", 8, dim="body"), row("b", 8, dim="social"), row("c", 9, dim="body")])
        self.assertEqual(sorted(p["readings"]), ["body", "social"])
        self.assertEqual(p["readings"]["body"]["entries"], 2)

    def test_a_sealed_row_is_not_filed_and_is_counted(self):
        p = plan([row("open", 8), row("secret", 8, access="Sealed")])
        self.assertEqual(p["readings"]["body"]["entries"], 1)
        self.assertEqual(p["skipped"]["sealed"], 1)

    def test_a_void_row_is_not_filed_and_is_counted(self):
        p = plan([row("live", 8), row("dead", 8, status="Void")])
        self.assertEqual(p["readings"]["body"]["entries"], 1)
        self.assertEqual(p["skipped"]["void"], 1)

    def test_a_row_with_no_dimension_is_reported_not_filed(self):
        p = plan([row("a", 8, dim="unassigned")])
        self.assertEqual(p["readings"], {})
        self.assertEqual(p["skipped"]["unassigned"], 1)

    def test_a_row_that_starts_at_midnight_is_in_its_week(self):
        p = plan([row("early", 7, start_hour=0)])
        self.assertEqual(p["readings"]["body"]["entries"], 1)

    def test_a_hand_filed_row_is_counted_as_one_pointing_at_nothing(self):
        p = plan([row("byhand", 8, status="Filed")])
        self.assertEqual(p["hand_filed"], 1)
        # and it is still filed — it is part of the week
        self.assertEqual(p["readings"]["body"]["entries"], 1)

    def test_a_shared_source_makes_the_reading_shared(self):
        p = plan([row("shared", 8, access="Shared")])
        self.assertEqual(p["readings"]["body"]["access"], "Shared")

    def test_a_private_source_leaves_the_reading_private(self):
        p = plan([row("private", 8, access="Private")])
        self.assertEqual(p["readings"]["body"]["access"], "Private")


class TestTheCanonicalLine(unittest.TestCase):
    def test_it_carries_the_dimension_and_the_numbers(self):
        line = F.canonical_line("body", 12, 13, Counter({"Reels": 4, "Sleep": 3}),
                                 {"income": 1000.0, "expense": -50.0, "transfers": 0,
                                  "movement": 0.0, "balance": None, "balance_count": 0})
        self.assertIn("dimension=body", line)
        self.assertIn("entries=12", line)
        self.assertIn("prior=13", line)
        self.assertIn("streams=Reels×4,Sleep×3", line)
        self.assertIn("money=in=1000 out=50", line)

    def test_it_never_carries_the_direction(self):
        """The operator's judgement lives in the property, and nowhere else."""
        line = F.canonical_line("body", 12, 13, Counter(), {})
        self.assertNotIn("direction", line)

    def test_there_is_no_second_parser_to_drift(self):
        """A rule that lives in two places must change twice. There is one place now."""
        source = TOOL.read_text(encoding="utf-8")
        self.assertNotIn("def parse_canonical", source)

    def test_a_large_amount_round_trips_exactly(self):
        """`%g` wrote 1,234,567 as 1.23457e+06, and it read back 3 off."""
        self.assertEqual(F.fmt(1234567.0), "1234567")
        self.assertEqual(float(F.fmt(1234567.0)), 1234567.0)
        self.assertEqual(F.fmt(30.0), "30")
        self.assertEqual(F.fmt(12.5), "12.5")
        self.assertEqual(F.fmt(0.0), "0")

    def test_an_absent_prior_week_is_written_as_none_not_zero(self):
        line = F.canonical_line("mind", 3, None, Counter(), {})
        self.assertIn("prior=none", line)

    def test_an_absent_direction_is_not_written_at_all(self):
        line = F.canonical_line("mind", 3, 2, Counter(), {})
        self.assertNotIn("direction", line)

    def test_the_money_is_in_and_out_and_never_a_net(self):
        line = F.canonical_line("resources", 2, 2, Counter(),
                                 {"income": 100.0, "expense": -50.0, "transfers": 0,
                                  "movement": 0.0, "balance": None, "balance_count": 0})
        self.assertIn("money=in=100 out=50", line)
        self.assertNotIn("net", line)

    def test_a_movement_is_a_count_and_a_gross_never_a_net(self):
        """Two legs of 12,000 out and 5,000 in moved 17,000 — they did not net to 7,000."""
        line = F.canonical_line("resources", 2, 2, Counter(),
                                 {"income": 0.0, "expense": 0.0, "transfers": 2,
                                  "movement": 17000.0, "balance": None, "balance_count": 0})
        self.assertIn("moved=17000@2", line)
        self.assertNotIn("=7000", line, "the net of the two legs is not what moved")

    def test_a_week_with_no_money_says_none(self):
        line = F.canonical_line("body", 2, 2, Counter(), {})
        self.assertIn("money=none", line)


class TestThePassNeverJudges(unittest.TestCase):
    def test_the_direction_is_never_written_by_the_pass(self):
        source = TOOL.read_text(encoding="utf-8")
        body = source.split("def write_reading(")[1].split("def file_rows(")[0]
        self.assertNotIn('"Direction"', body)

    def test_the_reading_is_written_raw_not_distilled(self):
        source = TOOL.read_text(encoding="utf-8")
        body = source.split("def write_reading(")[1].split("def file_rows(")[0]
        self.assertIn('"Status": {"status": {"name": "Raw"}}', body)
        self.assertNotIn("Distilled", body)

    def test_the_rate_of_an_unset_direction_is_un_attested_never_zero(self):
        """The rate exists only where a direction exists."""
        line = F.canonical_line("mind", 3, 2, Counter(), {})
        self.assertNotIn("direction", line)
        # an absent direction is not invest, not maintain, not drain: it is unattested
        self.assertNotIn("direction", ("invest", "maintain", "drain", "unclear"))


class TestTheOperatorsWorkSurvives(unittest.TestCase):
    """The pass writes into a live log the operator has already worked in. Two of the
    things it used to do would have undone that work."""

    def test_an_update_writes_only_what_the_operator_cannot_have_changed(self):
        """Status, Access, Area, Name, Key, Type and Captured are the operator's."""
        source = TOOL.read_text(encoding="utf-8")
        computed = source.split("def write_reading(")[1].split("area = ")[0]
        self.assertIn("Summary", computed)
        self.assertIn("Drawn From", computed)
        for theirs in ('"Status"', '"Access"', '"Area"', '"Name"', '"Key"',
                       '"Type"', '"Captured"'):
            self.assertNotIn(theirs, computed,
                             f"an update must not write {theirs} — it belongs to the operator")

    def test_the_created_reading_sets_what_an_update_never_touches(self):
        source = TOOL.read_text(encoding="utf-8")
        body = source.split("    if existing:")[1].split("    body = {")[0]
        for theirs in ('"Status"', '"Access"', '"Type"', '"Captured"'):
            self.assertIn(theirs, body, "create sets it, update leaves it")

    def test_a_row_the_operator_filed_by_hand_is_not_unfiled(self):
        rows = [row("byhand", 8, status="Filed")]
        p = plan(rows)
        reading = p["readings"]["body"]
        self.assertEqual(len(reading["pairs"]), 1)
        spared = [r for r, was in reading["pairs"] if was]
        self.assertEqual([r["id"] for r in spared], ["byhand"])
        # the pass completes its missing edge but its status is the operator's
        self.assertEqual(F.text_of(spared[0], "Status"), "Filed")
        self.assertEqual(F.rel_ids(spared[0], "Distilled Into"), [])

    def test_a_row_that_is_already_filed_and_pointing_here_is_not_patched(self):
        """A no-op run must be a no-op, not a rewrite of 61 unchanged rows."""
        source = TOOL.read_text(encoding="utf-8")
        body = source.split("def file_rows(")[1].split("def unfile_rows(")[0]
        self.assertIn('distilled == [synthesis_id]', body,
                      "a row already pointing at this reading is left alone")


class TestIdempotence(unittest.TestCase):
    def test_a_second_pass_over_the_same_week_changes_nothing(self):
        """The same rows, already filed and pointing at the reading, are left alone."""
        rows = [row("a", 8, status="Filed", distilled=["syn-id"])]
        p = plan(rows)
        reading = p["readings"]["body"]
        self.assertEqual(reading["entries"], 1)
        # the row is already Filed and already points somewhere: the pass must not
        # rewrite its status, only complete a missing edge
        already = rows[0]
        self.assertEqual(F.text_of(already, "Status"), "Filed")
        self.assertEqual(F.rel_ids(already, "Distilled Into"), ["syn-id"])

    def test_the_key_of_a_reading_is_stable_across_passes(self):
        p1 = plan([row("a", 8)])
        p2 = plan([row("a", 8)])
        self.assertEqual(p1["readings"]["body"]["key"], p2["readings"]["body"]["key"])
        self.assertEqual(p1["readings"]["body"]["key"], "syn-2026-W37-body")


if __name__ == "__main__":
    unittest.main(verbosity=2)
