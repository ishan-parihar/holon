"""Guards for the Notion mirror's ledger repair (`tools/repair_mirror_ledger.py`).

The defect this tool repairs: the mirror's ledger lost the page_ids for most of what it had
pushed, so `push()` -- which decides "new or update" by joining on `(entity, holon_id)` --
read a missing row as NEW and would have created a **second** page for each of 1,144 live
Work pages, taking the database from 1,676 to 2,820 pages with no way to tell the pairs apart.
Measured 2026-11-27T08:00 IST.

Every guard here is about what the repair must REFUSE to do, because the failure mode is
silent: a wrong repair writes duplicates into a live workspace and nothing reports it.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from tools import repair_mirror_ledger as R  # noqa: E402


def page(pid: str, hid: str | None, edited: str = "2026-11-27T00:00:00") -> dict:
    return {"id": pid, "last_edited_time": edited,
            "properties": {"Holon ID": {"type": "rich_text",
                                        "rich_text": [{"plain_text": hid}] if hid else []}}}


class TheRepairRefusesWhatItCannotMeasure(unittest.TestCase):
    """A repair writes to a live database. It must refuse anything that is a judgement."""

    def test_a_holon_id_the_ledger_tracks_is_neither_missing_nor_ambiguous(self):
        """Already tracked: the join is correct, so there is nothing to repair. Choosing again
        would be the tool second-guessing a ledger row that is already right."""
        d = R.drift([page("p1", "tsk_A")], {"tsk_A": "p1"})
        self.assertEqual(d["missing"], {})
        self.assertEqual(d["ambiguous"], {})

    def test_two_pages_for_a_tracked_holon_id_is_the_twin_not_a_judgement(self):
        """A create whose reply was lost and was retried leaves two pages for one holon id, and
        the ledger tracks one of them. Measured 2026-11-27: 144 of the live 145 such cases were
        exactly this. The ledger has already resolved them; the repair must not second-guess it."""
        live = [page("p-kept", "tsk_A"), page("p-twin", "tsk_A")]
        d = R.drift(live, {"tsk_A": "p-kept"})
        self.assertEqual(d["ambiguous"], {}, "the ledger resolved it, so it is not ambiguous")
        self.assertEqual(d["missing"], {})

    def test_two_pages_edited_at_the_same_instant_are_refused(self):
        """A tie no rule can break is the one case the repair must not touch: choosing would be a
        judgement, and a judgement is not this tool's to make."""
        live = [page("p-a", "tsk_GHOST", "2026-11-25T14:01:00"),
                page("p-b", "tsk_GHOST", "2026-11-25T14:01:00")]
        d = R.drift(live, {})
        self.assertIn("tsk_GHOST", d["ambiguous"])
        self.assertNotIn("tsk_GHOST", d["missing"])

    def test_two_pages_edited_a_minute_apart_are_resolved_by_measurement(self):
        live = [page("p-a", "tsk_GHOST", "2026-11-25T14:01:00"),
                page("p-b", "tsk_GHOST", "2026-11-25T14:02:00")]
        d = R.drift(live, {})
        self.assertNotIn("tsk_GHOST", d["ambiguous"], "a rule separates them, so it is not a judgement")
        self.assertEqual(d["missing"]["tsk_GHOST"], "p-b")

    def test_a_page_with_no_holon_id_ignores_itself(self):
        live = [page("p-noid", None)]
        d = R.drift(live, {})
        self.assertEqual(d["missing"], {}, "no holon id means we cannot tell whose it is")

    def test_an_empty_live_set_is_a_no_op(self):
        d = R.drift([], {})
        self.assertEqual(d["missing"], {})
        self.assertEqual(d["ambiguous"], {})


class TheTieBreakNamesItsRule(unittest.TestCase):
    """When two pages share a holon id and neither is tracked, the MAINTANED one wins -- the page
    the mirror kept writing. Measured 2026-11-27 on the single live case: one page was created
    and never edited while the other was edited an hour later."""

    def test_the_page_the_mirror_kept_writing_is_the_one_repaired(self):
        live = [page("p-dead", "tsk_X", "2026-11-25T14:01:00"),
                page("p-live", "tsk_X", "2026-11-25T15:07:00")]
        d = R.drift(live, {})
        self.assertEqual(d["missing"]["tsk_X"], "p-live",
                         "the page edited later is the one the mirror maintained")

    def test_a_page_never_edited_is_not_chosen_over_a_maintained_one(self):
        live = [page("p-new-but-dead", "tsk_Y", "2026-11-25T14:03:00"),
                page("p-old-but-live", "tsk_Y", "2026-11-25T15:00:00")]
        d = R.drift(live, {})
        self.assertEqual(d["missing"]["tsk_Y"], "p-old-but-live")


class TheRepairWritesOnlyTheLedger(unittest.TestCase):
    def test_query_all_paginates_until_has_more_is_false(self):
        class Fake:
            def __init__(self):
                self.calls = 0
            def request(self, method, path, body):
                self.calls += 1
                if self.calls == 1:
                    return {"results": [page("p1", "tsk_1")], "has_more": True,
                            "next_cursor": "c1"}
                return {"results": [page("p2", "tsk_2")], "has_more": False}
        fake = Fake()
        real = R.nc.request
        R.nc.request = fake.request
        try:
            out = R.query_all("ds-1")
        finally:
            R.nc.request = real
        self.assertEqual(len(out), 2, "every page is fetched, not just the first page")
        self.assertEqual(fake.calls, 2)

    def test_an_empty_page_terminates_the_pagination(self):
        class Fake:
            def request(self, method, path, body):
                return {"results": [], "has_more": False}
        real = R.nc.request
        R.nc.request = Fake().request
        try:
            self.assertEqual(R.query_all("ds-1"), [])
        finally:
            R.nc.request = real


if __name__ == "__main__":
    unittest.main()