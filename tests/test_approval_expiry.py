"""`holon approval expire-stale` and the `[graph] approval_stale_ttl_h` sweep (Q5).

`aged_approvals` escalates a stale approval's WORK to `needs_input`, but the approval ROW stays
`ready` forever — the rot `graph.approval_stale` keeps reporting and `plan queue` keeps listing.
Expiry retires the row: the approve stage is cancelled with a recorded reason (the hash-chained
event, never a silent delete) and a non-terminal work moves to `needs_input` for a fresh plan.

STRICTLY DELEGATED: only `emp:`-routed approvals are eligible. An approval waiting on the Chair is
the Chair's own queue — ageing there is a fact to report, not rot to clear — and a `claimed`
approval has a body on it.
"""
import unittest
from datetime import datetime, timedelta, timezone

from holon.execution import digest
from tests.helpers import KernelCase


def _aged(hours: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _approval(k, approver="emp:ceo", old_hours=48, status="ready"):
    w = k.work.add_work("chore", "expiry fixture", dept="eng")
    stage = k.work._add_stage(w, "approve", [], approver=approver, grade=2)
    with k.wconn:
        k.wconn.execute("UPDATE tasks SET status=?, created_at=? WHERE id=?",
                        (status, _aged(old_hours), stage["id"]))
    return w, stage


class ApprovalExpiry(KernelCase):

    def test_a_stale_delegated_approval_is_cancelled_with_a_reason(self):
        w, stage = _approval(self.k)
        out = digest.expire_stale_approvals(self.k, 24)
        self.assertEqual(len(out["expired"]), 1)
        row = self.k.work.get(stage["id"])
        self.assertEqual(row["status"], "cancelled")
        self.assertIn("expired", row["decision_note"] or "")
        self.assertEqual(self.k.work.get(w["id"])["status"], "needs_input",
                         "the work returns to the Chair's queue for a fresh plan")

    def test_a_dry_run_lists_but_writes_nothing(self):
        w, stage = _approval(self.k)
        out = digest.expire_stale_approvals(self.k, 24, dry_run=True)
        self.assertEqual(len(out["candidates"]), 1)
        self.assertEqual(out["expired"], [])
        self.assertEqual(self.k.work.get(stage["id"])["status"], "ready")
        self.assertEqual(self.k.work.get(w["id"])["status"], "open")

    def test_a_fresh_delegated_approval_is_untouched(self):
        _, stage = _approval(self.k, old_hours=1)
        out = digest.expire_stale_approvals(self.k, 24)
        self.assertEqual(out["expired"], [])
        self.assertEqual(self.k.work.get(stage["id"])["status"], "ready")

    def test_a_chair_routed_approval_is_never_expired(self):
        _, stage = _approval(self.k, approver="chair", old_hours=240)
        out = digest.expire_stale_approvals(self.k, 24)
        self.assertEqual(out["expired"], [],
                         "awaiting_chair is the Chair's queue: reported, never cleared")
        self.assertEqual(self.k.work.get(stage["id"])["status"], "ready")

    def test_a_claimed_approval_is_left_to_its_body(self):
        _, stage = _approval(self.k, status="claimed", old_hours=240)
        out = digest.expire_stale_approvals(self.k, 24)
        self.assertEqual(out["expired"], [])
        self.assertEqual(self.k.work.get(stage["id"])["status"], "claimed")

    def test_a_terminal_work_is_not_reopened(self):
        w, stage = _approval(self.k, old_hours=240)
        self.k.work._set(w["id"], "cancelled", "fixture", "kernel")
        digest.expire_stale_approvals(self.k, 24)
        self.assertEqual(self.k.work.get(w["id"])["status"], "cancelled",
                         "expiry retires the approval row, it does not resurrect the work")

    def test_a_non_positive_window_is_refused(self):
        with self.assertRaises(ValueError):
            digest.expire_stale_approvals(self.k, 0)
        with self.assertRaises(ValueError):
            digest.expire_stale_approvals(self.k, -5)


class TheConfiguredSweep(KernelCase):
    config = "[graph]\napproval_stale_ttl_h = 24\n"

    def test_the_ttl_sweep_expires_on_a_cadence(self):
        _, stage = _approval(self.k, old_hours=48)
        out = self.k._approval_expiry()
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["expired"], 1)
        self.assertEqual(self.k.work.get(stage["id"])["status"], "cancelled")


class TheSweepOffByDefault(KernelCase):

    def test_no_ttl_means_no_expiry(self):
        _, stage = _approval(self.k, old_hours=480)
        self.assertEqual(self.k._approval_expiry(), [],
                         "0 is the file's convention for an unnamed window: expiry is a Chair act")
        self.assertEqual(self.k.work.get(stage["id"])["status"], "ready")


if __name__ == "__main__":
    unittest.main()
