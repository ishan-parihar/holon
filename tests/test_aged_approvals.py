"""A blocked approval was a TERMINAL state, so the estate re-raised the same incidents.

MEASURED LIVE 2026-11-26: the Chair's 23 ready approvals are all plans the CEO wrote, and the
self-approval rule sends them to the Chair — `holon hr reroute` moves NONE of them, so the rows are
correctly addressed, not frozen. The gap was one row deeper: **0 of the 23 had a repair stage behind
the blocked approval**, so a work nobody had signed sat `open` with no stage that said anything, and
18 of them were the estate's own "schedule X keeps failing" incidents, re-raised against a block
nothing acted on.

The fix asks rather than repairs: a repair stage would route the same dependency through a body
instead of the approver, and the information that unblocks it is the approver's decision. A
`needs_input` work names the wait on the Board, where `open` said nothing.
"""
import unittest
from datetime import datetime, timedelta, timezone

from tests.helpers import KernelCase


class AnAgedApprovalAsks(KernelCase):

    def _approval(self, old_hours: int):
        k = self.k
        w = k.work.add_work("chore", "aged fixture", dept="eng")
        stage = k.work._add_stage(w, "approve", [])
        with k.wconn:
            k.wconn.execute("UPDATE tasks SET status='ready', approver=?, grade=?, created_at=? "
                            "WHERE id=?", ("chair", 2,
                                           (datetime.now(timezone.utc)
                                            - timedelta(hours=old_hours))
                                           .strftime("%Y-%m-%dT%H:%M:%S.%fZ"), stage["id"]))
        return w, stage

    def test_an_approval_past_the_threshold_is_asked(self):
        w, stage = self._approval(9)
        out = self.k._aged_approvals()
        self.assertEqual(len(out), 1, "one aged approval is reported")
        self.assertEqual(self.k.work.get(w["id"])["status"], "needs_input",
                         "and the work stops reading as open work nobody is waiting on")
        self.assertIn("approval has waited", self.k.work.get(w["id"])["blocked_reason"],
                      "the ask names what is waited on, and by whom")

    def test_a_fresh_approval_is_not_asked(self):
        self._approval(1)
        self.assertEqual(self.k._aged_approvals(), [],
                         "an approval inside the threshold is still in the approver's queue")

    def test_one_ask_per_work_not_one_per_tick(self):
        w, _ = self._approval(9)
        self.k._aged_approvals()
        self.assertEqual(self.k._aged_approvals(), [],
                         "the second tick finds it already asking: a work does not ask twice")
        self.assertEqual(self.k.work.get(w["id"])["status"], "needs_input",
                         "and the state survives the second pass unchanged")


if __name__ == "__main__":
    unittest.main()
