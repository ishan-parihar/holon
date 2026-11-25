"""A wake asks the CLAIM's own precondition, and does not restate it.

THE SPLIT-BRAIN. `Kernel.claimant` -- the one gate that raises `TransitionError` -- accepts
`('active','probation')`, and has since P1.5 (`bdc82cc`, 2026-10-12). The tick's wake arm
(added 2026-11-24, `72e9e50`) restated the precondition as `status != 'active'` and skipped
every probation employee. So a probation head was an ELIGIBLE APPROVER (`resolve_approver`
admits probation) whose approvals could never be dispatched: the row was minted to a body the
wake would not wake, with no message and no reminder. Hydrogen's round-4 review named it the
probation split-brain and measured 12 of 33 refused claims against approvers who were eligible
on paper.

The 27 crashing wakes that motivated `72e9e50` were 25 probation and 2 paused. The 2 paused
were a real status refusal; the 25 were a DIFFERENT `TransitionError` -- `Kernel.claim` raises
"has no role that performs the '<stage>' stage" when the employee's roles do not cover the
stage -- misdiagnosed as a status problem and papered over by skipping a whole status class.

So the arm asks `claimant` instead of restating it: one predicate, and the refusal carries the
claim's own words rather than a paraphrase that can drift.
"""
import unittest

from tests.helpers import KernelCase


class AWakeAsksTheClaimCase(KernelCase):
    config = "breaker_enabled = true\n"

    def _wake(self, emp, stage="execute"):
        s = self.k.schedules.add("wake", "*/15 * * * *", employee_id=emp, stage=stage)
        sid = s["id"] if isinstance(s, dict) else s
        self.k.wconn.execute(
            "UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (sid,))
        return sid

    def _fired(self, sid):
        out = self.k.tick(foreground=True)
        return [f for f in out["fired"] if f.get("schedule") == sid]

    def _probation_executor(self):
        return self.k.org.hire(name="Ed", title="Engineer", dept="eng", job_description="JD",
                               roles=["executor"], driver="fake", reason="capacity",
                               status="probation")["id"]

    def test_the_claim_really_does_accept_probation(self):
        """The guard on the guards: if `claimant` refused probation, the rest would be vacuous."""
        emp = self._probation_executor()
        who, row = self.k.claimant(emp)
        self.assertEqual(row["status"], "probation")
        self.assertEqual(who.id, emp)

    def test_a_probation_employees_wake_is_not_skipped(self):
        emp = self._probation_executor()
        sid = self._wake(emp)
        mine = self._fired(sid)
        self.assertTrue(mine, "the schedule fired")
        self.assertNotIn("skipped", mine[0],
                         f"a probation employee may claim, so the wake must not be skipped: {mine[0]}")

    def test_a_retired_employees_wake_is_refused_with_the_claims_own_words(self):
        emp = self._probation_executor()
        sid = self._wake(emp)          # the schedule is created while they may still be woken
        self.k.org.set_status(emp, "retired", "left")
        mine = self._fired(sid)
        self.assertTrue(mine, "the schedule fired")
        self.assertIn("skipped", mine[0], f"a retired employee cannot claim: {mine[0]}")
        self.assertIn("retired", str(mine[0].get("skipped")),
                      "and the reason is the claim's own word for it")

    def test_the_skip_is_still_visible_to_the_doctor(self):
        """A refusal row is a fact about one firing; `schedule.skipping` counts EVENTS. The skip
        was added because 73 schedules refused 108 times each while the doctor reported 5 rows."""
        emp = self._probation_executor()
        sid = self._wake(emp)
        self.k.org.set_status(emp, "retired", "left")
        self._fired(sid)
        ev = self.k.wconn.execute(
            "SELECT note FROM events WHERE entity='schedule' AND entity_id=? AND note LIKE 'skipped:%'",
            (sid,)).fetchone()
        self.assertIsNotNone(ev, "the skip is on the schedule's own trail")

    def test_the_arm_asks_claimant_and_does_not_restate_the_status(self):
        """A source-level guard, because the defect IS a restatement: two lists of who may claim
        cannot stay in agreement, and the one that drifts is the one nobody edits."""
        import inspect
        from holon.execution.service import Kernel
        src = inspect.getsource(Kernel._tick_locked)
        self.assertIn("claimant(", src,
                      "the wake arm must ask the claim's own precondition")
        self.assertNotIn('!= "active"', src,
                         "and must not restate it as a status comparison")


if __name__ == "__main__":
    unittest.main()