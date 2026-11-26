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

from holon.execution.org import approver_ref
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

class TheCeilingIsReadAtTheTasksOwnClass(KernelCase):
    """The ceiling and the routing rule must consult ONE population.

    `max_employee_grade()` read `authority_of(ref, None)` -- the `*` row only -- while
    `authority_of` itself reads the per-class row FIRST and falls back to `*`. So the two disagreed
    the moment a per-class row existed.

    MEASURED LIVE 2026-11-24: three per-class rows exist, all LOWER than their `*` row (the CEO
    holds G3 `*` but G2 on `improvement`). The ceiling reported 3, and **96 ready G3 approvals sat
    named to the CEO at task_class=improvement** -- each unsignable by its named approver, while the
    warning that exists to catch exactly this stayed silent because it compared against the `*` row.
    `resolve_approver` would have sent all 96 to the Chair, and the queue reads the row, so the row
    and the rule disagreed and only the row was consulted.

    R2.3 of the round-149 Hydrogen review named the mismatch; the live rows are what made it urgent.
    """

    def test_a_per_class_row_lowers_the_ceiling_at_that_class(self):
        k = self.k
        head = k.org.head_of(k.org.ceo()["dept_id"]) if k.org.ceo() else None
        ceo = k.org.ceo()
        k.org.set_authority(approver_ref(ceo["id"]), "novel", 1, "a narrow class grant")
        self.assertEqual(k.org.max_employee_grade("novel"), 1,
                         "the ceiling at a class must read that class's row")
        self.assertGreaterEqual(k.org.max_employee_grade(None), 1,
                                "and the `*` ceiling is unaffected by a class row")

    def test_a_grade_above_the_class_ceiling_is_warned_at_mint(self):
        """The whole point: the mint-time warning must see the class ceiling, not the `*` one."""
        k = self.k
        ceo = k.org.ceo()
        k.org.set_authority(approver_ref(ceo["id"]), "novel", 1, "a narrow class grant")
        # a G2 plan at `novel` is above the class ceiling of 1 but at or below the `*` ceiling
        before = k.wconn.execute(
            "SELECT count(*) FROM events WHERE note LIKE '%over-grade approval%'").fetchone()[0]
        k.work.propose(title="novel grade two", intent="x", steps="one step",
                       apply={"kind": "employee_status"}, approver="chair", grade=2,
                       task_class="novel")
        after = k.wconn.execute(
            "SELECT count(*) FROM events WHERE note LIKE '%over-grade approval%'").fetchone()[0]
        self.assertGreater(after, before,
                           "a plan above its CLASS ceiling must be warned even when the `*` "
                           "ceiling would allow it")

    def test_the_sql_twin_and_the_python_twin_agree(self):
        """Two computations of one number is how a warning and a finding part company."""
        k = self.k
        ceo = k.org.ceo()
        for cls, g in (("novel", 1), ("other", 2)):
            k.org.set_authority(approver_ref(ceo["id"]), cls, g, "fixture")
        for cls in (None, "novel", "other", "unlisted"):
            self.assertEqual(k.org.max_employee_grade(cls),
                             k.work.max_employee_grade(cls),
                             f"the SQL and Python ceilings disagree at {cls!r}")


class AWideningIsRefusedAtThePrimitive(KernelCase):
    """A8: the "only the Chair may widen" rule belongs in the primitive, not at one caller.

    `Org.set_authority` -- the shared primitive every authority write goes through -- enforced only
    `-1 <= max_grade <= 4` and its docstring said so: *"Callers decide whether a widening needed
    approval (service.Kernel)"*. The rule that a widening needs the Chair, and that nobody approves
    their own widening, lived in `Kernel.set_authority`, a different function on a different class.
    So every sibling entry point that constructed an `Org` skipped the gate, and one already did:
    `holon/integrity/conformance.py:169` and `supervisor_conformance.py:173` called
    `o.set_authority(f"emp:{ceo}", "*", 4, "conformance: the CEO approves everything here")` -- a G4
    wildcard widen with no Chair route and no proposal.

    A grant of authority checked at the edge is a grant the next entry point forgets. The rule moves
    into the primitive, so a new caller inherits it instead of re-implementing it.
    """

    def _org_as(self, actor: str):
        from holon.execution.org import Org
        from holon.core.paths import Home
        return Org(self.k.wconn, actor, self.k.config, Home(self.k.home.root))

    def test_a_non_chair_cannot_widen_through_the_primitive(self):
        before = self.k.org.authority_of(approver_ref(self.hod), "novel")
        o = self._org_as(f"emp:{self.hod}")          # a body widening ITS OWN authority
        with self.assertRaises(Exception) as caught:
            o.set_authority(approver_ref(self.hod), "novel", before + 1,
                            "the defect: a non-chair widening reached the table")
        self.assertIn("widen", str(caught.exception).lower(),
                      "the refusal must name the WIDENING, so the caller knows what to fix")
        self.assertEqual(before, self.k.org.authority_of(approver_ref(self.hod), "novel"),
                         "and the table must be unchanged")

    def test_the_chair_can_still_widen_through_the_primitive(self):
        before = self.k.org.authority_of(approver_ref(self.hod), "novel")
        self._org_as("chair").set_authority(approver_ref(self.hod), "novel", before + 1,
                                            "the Chair's own grant")
        self.assertEqual(before + 1, self.k.org.authority_of(approver_ref(self.hod), "novel"))

    def test_a_demotion_is_not_a_widening_and_goes_through(self):
        """The rule is about the DIRECTION. A demotion must never be caught by it."""
        ceo = approver_ref(self.hod)
        self.k.org.set_authority(ceo, "novel", 3, "start high")
        o = self._org_as(f"emp:{self.hod}")
        o.set_authority(ceo, "novel", 1, "a demotion, which needs no widening approval")
        self.assertEqual(1, self.k.org.authority_of(ceo, "novel"))

    def test_the_kernel_still_routes_a_widening_to_a_proposal(self):
        """The primitive refuses; the Kernel still offers the sanctioned policy route."""
        before = self.k.org.authority_of(approver_ref(self.hod), "novel")
        out = self.k.set_authority(approver_ref(self.hod), "novel", before + 1,
                                   "a body asking to widen", requested_by=f"emp:{self.hod}")
        self.assertFalse(out.get("applied"), "a non-chair widening must not apply directly")
        self.assertIn("proposal", out, "it must become a proposal, which is the sanctioned route")




if __name__ == "__main__":
    unittest.main()
