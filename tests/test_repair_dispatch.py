"""0.1: authorized repair-stage dispatch bypasses subject-level breaker holds.

A subject-level operational/efficacy gate raised on a schedule or work would otherwise
exclude the very `repair` stage opened to clear it -- the self-sealing deadlock. These
guards prove the bypass is scoped to AUTHORIZED remediation (the heal pass's `heal key:`
marker), that a hand-made repair is still held, that the bounded repair-concurrency cap
holds, and that a smoke-blocked department still claims its repair (S1).
"""

import unittest

from tests.helpers import KernelCase


class RepairDispatchBypass(unittest.TestCase):
    def setUp(self):
        self.case = KernelCase()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.k = self.case.k
        # `steward` is the role whose stages are ('retro', 'repair').
        self.steward = self.k.org.hire(name="Cy", title="Steward", dept="eng",
                                       job_description="repair the estate", roles=["steward"],
                                       driver="fake", reason="repair capacity",
                                       status="active")["id"]
        self.who, _ = self.k.claimant(self.steward)

    def _repair_work(self, intent):
        w = self.k.work._add_work("Heal: x", intent, dept="eng", source="kernel",
                                  requested_by="kernel", task_class="repair", expand=False)
        self.k.work._add_stage(w, "repair", [])
        stage = [s for s in self.k.work.stages(w["id"]) if s["stage"] == "repair"][0]
        return w, stage["id"]

    def _claim(self, exclude_tasks, cap=2, smoke_depts=None):
        return self.k.work.claim(self.who, ["repair"], None, None, None,
                                 exclude_tasks=exclude_tasks, smoke_depts=smoke_depts,
                                 max_repair_in_flight=cap)

    def test_authorized_repair_bypasses_a_breaker_hold(self):
        _w, tid = self._repair_work("heal key: abc\nFINDING: something broke")
        got = self._claim(exclude_tasks=[tid])
        self.assertIsNotNone(got, "an authorized repair held by the breaker must still claim")
        self.assertEqual(got[0]["id"], tid)

    def test_a_handmade_repair_is_still_held(self):
        _w, tid = self._repair_work("just a repair, no heal marker")
        self.assertIsNone(self._claim(exclude_tasks=[tid]),
                          "a repair without the heal marker is held like any other work")

    def test_repair_concurrency_cap_bounds_authorized_repairs(self):
        _w, _tid = self._repair_work("heal key: abc")
        got1 = self._claim(exclude_tasks=[], cap=1)
        self.assertIsNotNone(got1, "the first authorized repair claims under cap=1")
        _w2, _tid2 = self._repair_work("heal key: def")
        self.assertIsNone(self._claim(exclude_tasks=[], cap=1),
                          "past the repair-concurrency cap the next authorized repair waits")

    def test_smoke_blocked_department_still_claims_repair(self):
        _w, _tid = self._repair_work("heal key: abc")
        got = self._claim(exclude_tasks=[], smoke_depts=[self.k.org.employee(self.steward)["dept_id"]])
        self.assertIsNotNone(got, "a smoke-blocked department must still claim its own repair")


if __name__ == "__main__":
    unittest.main()