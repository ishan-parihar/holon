"""C-8: every department with employees has a head, and there is a verb to make it so.

`dept list` reported `ops head=-` while Rook, Ada, Ves and Juno all sat in it. The head is set at
HIRE time when the slot contains `head` (`Org.hire`, line 275) and by `fire` (the successor), and
by nothing else -- so a department that lost its head, or was created without one, had no way back.
That is a Chair decision the data could not express.

Ruled 2026-11-24: Rook heads `ops` as well as `platform-ops`.
"""

import unittest

from tests.helpers import KernelCase, JD


class EveryDepartmentWithPeopleHasAHead(KernelCase):

    def test_setting_a_head_works(self):
        """The verb exists and it moves the head."""
        # Bo is the FIXTURE head, so pick someone who is not -- Cy is a dev1 in eng.
        cy = [e for e in self.k.org.employees("eng") if e["name"] == "Cy"][0]["id"]
        self.assertNotEqual(self.k.org.dept("eng")["head_id"], cy,
                            "Cy is the fixture head; pick someone who is not")
        self.k.org.set_head("eng", cy, reason="ruled 2026-11-24")
        self.assertEqual(self.k.org.dept("eng")["head_id"], cy)

    def test_the_head_must_be_in_the_department(self):
        """A head from another department is not a head of this one -- the 2026-10-22 failure of a
        second identity beside the one the kernel enforces."""
        eng = self.k.org.dept("eng")
        from tests.helpers import KernelCase as _K  # noqa: F401
        with self.assertRaises(ValueError) as cm:
            self.k.org.set_head("eng", self.ceo, reason="wrong department")
        self.assertIn("executive", str(cm.exception).lower() + eng["slug"])

    def test_a_retired_employee_cannot_be_made_head(self):
        eng = self.k.org.dept("eng")
        cy = [e for e in self.k.org.employees("eng") if e["name"] == "Cy"][0]["id"]
        self.k.org.fire(cy, reason="leaving")
        with self.assertRaises(ValueError):
            self.k.org.set_head("eng", cy, reason="retired")

    def test_a_ghost_cannot_be_made_head(self):
        with self.assertRaises(ValueError):
            self.k.org.set_head("eng", "emp_ghost", reason="no such person")

    def test_removing_a_head_is_explicit(self):
        eng = self.k.org.dept("eng")
        self.assertTrue(self.k.org.clear_head("eng", reason="vacating"))
        self.assertIsNone(self.k.org.dept("eng")["head_id"])

    def test_the_write_is_logged(self):
        eng = self.k.org.dept("eng")
        bo = [e for e in self.k.org.employees("eng") if e["name"] == "Bo"][0]["id"]
        before = self.k.org.conn.execute(
            "SELECT count(*) FROM events WHERE entity='dept'").fetchone()[0]
        self.k.org.set_head("eng", bo, reason="ruled")
        after = self.k.org.conn.execute(
            "SELECT count(*) FROM events WHERE entity='dept'").fetchone()[0]
        self.assertGreater(after, before, "the head change left no event")


class TheDoctorNoticesAHeadlessDepartment(KernelCase):
    """A department with people and no head is a roster gap, not a routing bug."""

    def test_the_doctor_reports_it(self):
        """A department with people and no head is a roster gap, not a routing bug.

        Driven through the doctor rather than asserted by grepping its source: a source check
        prints 3,000 lines of doctor.py on failure, and a rule that exists but is never reached
        reads identically to one that does not exist -- which is the whole finding of the
        2026-11-24 audit.
        """
        from holon.integrity import doctor
        found = [f for f in doctor.run(self.k) if f["check"] == "dept.headless"]
        # The fixture's `eng` has a head (Bo) and `executive` has Ada, so the only way this
        # fires is a department that genuinely has none.
        self.assertEqual(found, [], "a department with a head was reported headless")

    def test_a_headless_department_with_staff_is_reported(self):
        from holon.integrity import doctor
        eng = self.k.org.dept("eng")
        self.k.org.clear_head("eng", reason="vacating for the test")
        found = [f for f in doctor.run(self.k) if f["check"] == "dept.headless"]
        self.assertTrue(found, "a department with employees and no head was not reported")
        self.assertIn("eng", found[0]["message"])

    def test_a_headless_department_with_nobody_is_not_an_error(self):
        """A department with no staff and no head is a profile choice, not a defect -- the same
        rule the slots check already applies to vacancies."""
        from holon.integrity import doctor
        self.k.org.create_dept("quiet", "Quiet", "Nobody here")
        self.k.org.clear_head("quiet", reason="never had one")
        found = [f for f in doctor.run(self.k) if f["check"] == "dept.headless"]
        self.assertFalse([f for f in found if "quiet" in f["message"]],
                         "an empty department was reported as headless")


class TheHeadlessRemediationNamesWhoMustAct(KernelCase):
    """A-5. `dept.headless` printed a chair-only command to a reader who cannot run it.

    The check is right and the loop it opens is closed to the surface that reports it: `dept
    set-head` is `actor=chair`, and the phone has no equivalent. The message said "Set one:
    `holon dept set-head <slug> <emp>`" to a Chair reading from Telegram.
    """

    def test_the_message_names_the_chair_as_the_one_who_must_act(self):
        from holon.integrity import doctor
        self.k.org.clear_head("eng", reason="vacating for the test")
        hit = [f for f in doctor.run(self.k) if f["check"] == "dept.headless"]
        self.assertTrue(hit)
        msg = hit[0]["message"]
        self.assertIn("Chair", msg,
                      f"the remediation does not say who must act: {msg}")

    def test_the_message_still_names_the_command(self):
        """Not one or the other: an operator at a terminal needs the command, and a reader who
        cannot run it needs to be told so."""
        from holon.integrity import doctor
        self.k.org.clear_head("eng", reason="vacating for the test")
        hit = [f for f in doctor.run(self.k) if f["check"] == "dept.headless"]
        self.assertIn("dept set-head", hit[0]["message"])
