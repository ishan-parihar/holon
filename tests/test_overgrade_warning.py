"""G1(b): a grade no active employee can sign is WARNED at mint time, not discovered at 385.

THE DEFECT THIS GUARDS (measured live 2026-11-23). `doctor approvals.unreachable` reported **385
ready approvals** sitting at grades no active employee can sign (G2 280, G3 105), against a highest
active authority of G1 -- and it said so in the present tense: *"the queue grows without bound and no
code path can clear it."* Between two measurements the same day the number went 339 -> 385. The
condition is not a backlog that arrived; it is a queue that ACCRUES, one approval at a time, and
nothing at the moment of minting says so.

This is NOT the roster-vs-floor decision (widening an employee's authority, or lowering the floor,
is the Chair's). It is the bounded half: **make the gap visible when it is created.** A warning at
mint time names the work and the ceiling, so an operator sees the queue forming instead of reading
a count that has already outgrown the organization.

A warning, not a refusal: the grade is correct (the floor is right), and refusing would strand the
work. `Work.propose` records an event on the work row -- hash-chained, visible in `holon work show`
-- so nothing new is needed to carry it and no schema changes (law 6).
"""
from __future__ import annotations

import unittest

from tests.helpers import KernelCase


class AnUnsignableGradeIsNamedAtMintTime(KernelCase):
    def _mint(self, k, grade, *, title="kernel proposal", task_class="novel"):
        return k.work.propose(title=title, intent="do the thing", steps="one step",
                              apply={"kind": "employee_status"}, approver="chair", grade=grade,
                              task_class=task_class)

    def test_the_ceiling_is_the_highest_authority_any_active_employee_holds(self):
        # the rule `doctor` reports, now callable in one place: max over active/probation of
        # `authority_of(emp, None)`. If the two ever disagree, the warning and the finding describe
        # different worlds.
        from holon.execution.org import approver_ref
        k = self.k
        ceilings = [k.org.authority_of(approver_ref(e["id"]), None)
                    for e in k.wconn.execute(
                        "SELECT id FROM employees WHERE status IN ('active','probation')")]
        self.assertEqual(k.org.max_employee_grade(), max(ceilings) if ceilings else -1)

    def test_org_and_work_compute_the_same_ceiling(self):
        # TWO READERS OF ONE RULE. `doctor` reports `org`'s answer and `propose` warns against
        # `work`'s; if they ever differ, the count an operator reads and the warning a proposal emits
        # describe different worlds. This pins the identity rather than trusting it.
        k = self.k
        self.assertEqual(k.org.max_employee_grade(), k.work.max_employee_grade(),
                         "the warning's ceiling and the finding's ceiling must be one number")

    def test_an_empty_roster_has_no_ceiling(self):
        # -1, not 0: a grade of 0 is signable by someone who holds G0, and nobody holds anything.
        from holon.execution import service as svc
        k = self.k
        with k.wconn:
            k.wconn.execute("UPDATE employees SET status='retired'")
        self.assertEqual(k.org.max_employee_grade(), -1)

    def test_a_grade_above_the_ceiling_records_a_warning_event(self):
        k = self.k
        ceiling = k.org.max_employee_grade()
        approval = self._mint(k, ceiling + 1)
        work_id = approval["parent_id"]
        events = k.work.events(work_id, 20)
        warned = [e for e in events if "sign" in str(e.get("note", "")).lower()]
        self.assertTrue(warned,
                        f"a G{ceiling + 1} proposal with a G{ceiling} ceiling must be named; "
                        f"events: {[e.get('kind') for e in events]}")

    def test_a_grade_at_or_below_the_ceiling_is_silent(self):
        k = self.k
        ceiling = k.org.max_employee_grade()
        approval = self._mint(k, max(ceiling, 0), title="signable proposal")
        work_id = approval["parent_id"]
        events = k.work.events(work_id, 20)
        warned = [e for e in events if "sign" in str(e.get("note", "")).lower()]
        self.assertEqual(warned, [],
                         "a grade somebody can sign is not a warning -- a gate that cries wolf "
                         "is a gate that gets muted")

    def test_the_warning_names_the_grade_and_the_ceiling(self):
        k = self.k
        ceiling = k.org.max_employee_grade()
        approval = self._mint(k, ceiling + 1)
        work_id = approval["parent_id"]
        bodies = " ".join(str(e.get("note", "")) for e in k.work.events(work_id, 20))
        self.assertIn(f"G{ceiling + 1}", bodies, "the message names the grade it is about")
        self.assertIn(f"G{ceiling}", bodies, "and the ceiling it exceeds")

    def test_the_proposal_is_still_created(self):
        # A WARNING, NOT A REFUSAL. The grade is correct (the floor is right); refusing would
        # strand the work. The proposal must exist and be ready for its approver.
        k = self.k
        ceiling = k.org.max_employee_grade()
        approval = self._mint(k, ceiling + 1)
        self.assertEqual(approval["stage"], "approve")
        self.assertEqual(approval["grade"], ceiling + 1)


if __name__ == "__main__":
    unittest.main()