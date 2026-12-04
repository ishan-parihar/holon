"""Breaker orphan-gate binding + bulk release (0.2): the unreleasable legacy population.

A gate with `check_id IS NULL` cannot be opened by `enter_probing` (correctly -- a gate that
opens on nothing is the old clock-ladder), so pre-binding gates were releasable only one
`lifecycle release` at a time. These guards prove the two deterministic clean-up paths.
"""

import unittest

from holon.execution.breaker import Breaker
from tests.helpers import KernelCase


class BreakerOrphanGates(unittest.TestCase):
    def setUp(self):
        self.case = KernelCase()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.b = Breaker(self.case.k.wconn)

    def _add_gate(self, subject, stage="execute", check_id=None, state="gated"):
        self.case.k.wconn.execute(
            "INSERT INTO automation_gates "
            "(subject_key,stage,state,mode,streak,gated_at,check_id,note,probe_at) "
            "VALUES (?,?,?,?,?,?,?,?,NULL)",
            (subject, stage, state, "operational", 1,
             "2026-01-01T00:00:00.000000Z", check_id, "legacy"))
        self.case.k.wconn.commit()

    def test_bind_binds_schedule_and_adopted_only(self):
        self._add_gate("schedule:s1")
        self._add_gate("adopted:u1")
        self._add_gate("work:w1")
        n = self.b.bind_orphan_checks()
        self.assertEqual(n, 2, "schedule and adopted gates bind; work does not")
        self.assertEqual(self.b.gate("schedule:s1", "execute")["check_id"], "schedule.stalled")
        self.assertEqual(self.b.gate("adopted:u1", "execute")["check_id"], "unit.failed")
        self.assertIsNone(self.b.gate("work:w1", "execute")["check_id"])

    def test_release_orphans_releases_only_unbound(self):
        self._add_gate("work:w1")
        self._add_gate("schedule:s1", check_id="schedule.stalled")  # bound -> untouched
        released = self.b.release_orphans()
        self.assertEqual(released, ["work:w1"])
        self.assertEqual(self.b.gate("work:w1", "execute")["state"], "probing")
        self.assertEqual(self.b.gate("schedule:s1", "execute")["state"], "gated",
                         "a gate that names a check is left for the probe path")

    def test_release_orphans_is_idempotent(self):
        self._add_gate("work:w1")
        self.assertEqual(self.b.release_orphans(), ["work:w1"])
        # second run: same end state (probing), no error -- safe to re-run on a timer
        self.b.release_orphans()
        self.assertEqual(self.b.gate("work:w1", "execute")["state"], "probing")

    def test_a_bound_gate_still_releases_through_the_probe_path(self):
        # the bound schedule gate is releasable by enter_probing once its check passes
        self._add_gate("schedule:s1", check_id="schedule.stalled")
        self.assertFalse(self.b.enter_probing("schedule:s1", "execute",
                                              check_passed=True, check="unit.failed"))
        self.assertTrue(self.b.enter_probing("schedule:s1", "execute",
                                             check_passed=True, check="schedule.stalled"))
        self.assertEqual(self.b.gate("schedule:s1", "execute")["state"], "probing")


if __name__ == "__main__":
    unittest.main()