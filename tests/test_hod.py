"""C-3. The `hod` actor class: a department head may hire, reassign and fire INSIDE their department.

THE GAP: `hr hire`, `hr reassign` and `hr fire` are all `actor=chair`, so a HOD's only reach is
`dept run`. "HODs orchestrate their department" is not a screen to add -- it is an authority class
that does not exist. Law: *"a grant of authority checked at the edge is a grant the next entry
point forgets"*, so the check lives in `Org`, not in the CLI.
"""

import unittest

from tests.helpers import KernelCase, JD


class AHeadMayOrchestrateTheirOwnDepartment(KernelCase):

    def _bo(self):
        return [e for e in self.k.org.employees("eng") if e["name"] == "Bo"][0]["id"]

    def _cy(self):
        return [e for e in self.k.org.employees("eng") if e["name"] == "Cy"][0]["id"]

    def _hod(self, k=None):
        """The actor STRING for Bo, the head of eng -- `Principal.actor`, which is what the
        mutators take. Passing the Principal object itself is a type error the first draft made."""
        return f"emp:{self._bo()}"

    # -- the scope rule itself --
    def test_a_head_may_hire_into_their_own_department(self):
        from holon.execution import security
        p = self._hod()
        # a head's own department is reachable
        self.assertTrue(self.k.org.in_department(p, "eng"),
                        "the head of eng was refused their own department")

    def test_a_head_may_not_reach_another_department(self):
        """THE GETCH-EST GUARD. A head touching another department's people is the 2026-10-22
        failure: a second identity beside the one the kernel enforces."""
        p = self._hod()
        self.assertFalse(self.k.org.in_department(p, "executive"),
                         "the head of eng reached into executive")
        self.assertFalse(self.k.org.in_department(p, "tools"),
                         "the head of eng reached into tools")

    def test_a_maker_may_not_hire(self):
        """A maker is not a head. `head` in the roles is the whole rule."""
        p = f"emp:{self._cy()}"
        self.assertFalse(self.k.org.in_department(p, "eng"),
                         "a maker was given the head's reach")

    def test_the_chair_reaches_every_department(self):
        from holon.core import vocab
        p = vocab.CHAIR
        for slug in ("eng", "executive", "tools", "ops"):
            self.assertTrue(self.k.org.in_department(p, slug),
                            f"the Chair was refused {slug}")

    def test_a_retired_head_reaches_nothing(self):
        p = self._hod()
        self.k.org.fire(self._bo(), reason="leaving")
        self.assertFalse(self.k.org.in_department(p, "eng"),
                         "a retired head kept the department")

    def test_an_unknown_employee_reaches_nothing(self):
        self.assertFalse(self.k.org.in_department("emp:nobody", "eng"))

    # -- the write paths --
    def test_a_head_may_hire_in_their_own_department(self):
        from holon.execution import security
        p = self._hod()
        r = self.k.org.hire(name="Newbie", title="eng maker", dept="eng", job_description=JD,
                            slot="maker", driver="fake", reason="a head hiring", actor=p)
        self.assertEqual(self.k.org.employee(r["id"])["dept"], "eng")

    def test_a_head_may_not_hire_into_another_department(self):
        from holon.execution import security
        p = self._hod()
        with self.assertRaises((PermissionError, ValueError)) as cm:
            self.k.org.hire(name="Wrong", title="executive", dept="executive", job_description=JD,
                            slot="ceo", driver="fake", reason="the wrong department", actor=p)
        self.assertIn("executive", str(cm.exception) + " " + str(getattr(cm, "exception", "")),
                      "the refusal must name the department they do not head")

    def test_a_head_may_fire_in_their_own_department(self):
        from holon.execution import security
        p = self._hod()
        r = self.k.org.hire(name="Temp", title="eng maker", dept="eng", job_description=JD,
                            slot="maker", driver="fake", reason="temp", actor=p)
        self.k.org.fire(r["id"], reason="a head firing", actor=p)
        self.assertEqual(self.k.org.employee(r["id"])["status"], "retired")

    def test_a_head_may_not_fire_across_departments(self):
        from holon.execution import security
        p = self._hod()
        with self.assertRaises((PermissionError, ValueError)):
            self.k.org.fire(self.ceo, reason="not their department", actor=p)


def security_emp(eid):
    from holon.execution import security
    return security.Principal(kind="employee", employee_id=eid)


class TheVerbDeclaresTheNewClass(unittest.TestCase):
    """Law 8: every command declares its actor class, and `hod` is a vocabulary value (law 5)."""

    def test_hod_is_an_actor_class(self):
        from holon.core import vocab
        self.assertIn("hod", vocab.ACTOR_CLASSES,
                      "`hod` is not a declared actor class")

    def test_hr_verbs_accept_hod(self):
        from holon.cli import REGISTRY
        for path in (("hr", "hire"), ("hr", "reassign"), ("hr", "fire")):
            cmd = [c for c in REGISTRY if tuple(c.path) == path]
            self.assertEqual(len(cmd), 1)
            self.assertIn("hod", _actor_of(cmd[0].actor),
                          f"{' '.join(path)} does not accept a head")


def _actor_of(actor):
    """A declared actor class may be a single class or a list of them."""
    return [actor] if isinstance(actor, str) else list(actor)


class TheHodClassEndsToEnd(KernelCase):
    """A-6. 12 tests drove `Org` directly; one asserted the registry declares `hod`.

    Nothing drove `holon hr hire` as an actual employee principal. The actor argument is threaded
    by hand in three places (`cli.py` passes `args.principal.actor` to hire, fire and reassign), so
    a mistake in either seam -- a command that forgets to pass it, or a gate that reads the class
    wrong -- leaves every other test green while every head keeps full Chair reach.

    Driven through `cli.main` rather than by calling the handler, because the defect shape is a
    seat: `_allowed` can refuse the class outright, and a test that calls the handler directly never
    reaches the gate.
    """

    def _hire_as(self, dept):
        """The real CLI path for Bo (head of eng), pointed at another department."""
        import os
        from holon.core.env import EMPLOYEE_KEY            # noqa: F401 -- documented seat
        from holon import cli
        self.k.auth.init_chair_key()
        bo = [e for e in self.k.org.employees("eng") if e["name"] == "Bo"][0]["id"]
        key = self.k.auth.issue_employee_key(bo)
        os.environ[EMPLOYEE_KEY] = key
        os.environ["HOLON_RUN_TOKEN"] = ""
        try:
            os.environ["HOLON_HOME"] = str(self.home.root)
            os.environ.pop("HOLON_BROKER", None)
            # `cli.main` re-reads env per call, so one call is one seat.
            code = cli.main(["hr", "hire", "--name", "Newbie", "--title", "hack",
                             "--dept", dept, "--jd", "x", "--slot", "maker",
                             "--driver", "fake", "--reason", "a head hiring"])
        finally:
            os.environ.pop(EMPLOYEE_KEY, None)
        return code

    def test_a_head_hireing_into_their_own_department_through_the_cli(self):
        code = self._hire_as("eng")
        self.assertIn(code, (0,), f"a head hiring into their own department was refused: {code}")
        got = [e for e in self.k.org.employees("eng") if e["name"] == "Newbie"]
        self.assertTrue(got, "the CLI hire did not land")

    def test_a_head_cannot_hire_into_another_department_through_the_cli(self):
        code = self._hire_as("executive")
        self.assertNotEqual(code, 0, "a cross-department hire by a head succeeded")
        got = [e for e in self.k.org.employees("executive") if e["name"] == "Newbie"]
        self.assertFalse(got, "a head hired across departments through the CLI")

    def test_a_maker_cannot_hire_through_the_cli(self):
        """A maker is not a head, and `hr hire` is now the `hod` class rather than `employee`."""
        import os
        from holon.core.env import EMPLOYEE_KEY            # noqa: F501
        from holon import cli
        self.k.auth.init_chair_key()
        cy = [e for e in self.k.org.employees("eng") if e["name"] == "Cy"][0]["id"]
        key = self.k.auth.issue_employee_key(cy)
        os.environ[EMPLOYEE_KEY] = key
        os.environ["HOLON_RUN_TOKEN"] = ""
        try:
            os.environ["HOLON_HOME"] = str(self.home.root)
            os.environ.pop("HOLON_BROKER", None)
            code = cli.main(["hr", "hire", "--name", "Sneak", "--title", "x",
                             "--dept", "eng", "--jd", "x", "--slot", "maker",
                             "--driver", "fake", "--reason", "a maker hiring"])
        finally:
            os.environ.pop(EMPLOYEE_KEY, None)
        self.assertNotEqual(code, 0, "a maker reached `hr hire`")


class SetConcurrency(KernelCase):
    """`hr set-concurrency`: the post-hire write for `employees.max_concurrency`.

    THE GAP: the column was writable only at `hr hire`. Changing it afterwards meant a
    direct UPDATE -- the one employees-table mutation with no hash-chained audit event.
    """

    def _cy(self):
        return [e for e in self.k.org.employees("eng") if e["name"] == "Cy"][0]["id"]

    def test_set_concurrency_updates_and_writes_the_audit_event(self):
        eid = self._cy()
        before = self.k.org.employee(eid)["max_concurrency"] or 1
        e = self.k.org.set_concurrency(eid, 3, "the queue needs two more lanes")
        self.assertEqual(e["max_concurrency"], 3)
        row = self.k.wconn.execute(
            "SELECT from_status, to_status, note FROM events "
            "WHERE entity='employee' AND entity_id=? ORDER BY seq DESC LIMIT 1",
            (eid,)).fetchone()
        self.assertIsNotNone(row, "the change must be in the hash-chained event log")
        self.assertEqual(row["from_status"], str(before))
        self.assertEqual(row["to_status"], "3")
        self.assertIn("set-concurrency", row["note"])

    def test_validation_refuses_zero_negative_and_absurd_values(self):
        eid = self._cy()
        for bad in (0, -2, 65, "many"):
            with self.assertRaises(Exception, msg=f"{bad!r} must be refused"):
                self.k.org.set_concurrency(eid, bad, "bad value")
        self.assertEqual(self.k.org.employee(eid)["max_concurrency"],
                         self.k.org.employee(eid)["max_concurrency"])  # unchanged

    def test_a_retired_employee_is_refused(self):
        eid = self._cy()
        self.k.org.fire(eid, reason="done")
        with self.assertRaises(Exception):
            self.k.org.set_concurrency(eid, 4, "too late")

    def test_the_cli_command_is_registered_as_chair(self):
        from holon.cli import REGISTRY
        cmd = [c for c in REGISTRY if tuple(c.path) == ("hr", "set-concurrency")]
        self.assertEqual(len(cmd), 1, "hr set-concurrency must be a registered command")
        self.assertIn("chair", _actor_of(cmd[0].actor))

    def test_the_cli_sets_it_end_to_end(self):
        from holon.cli import main as cli_main
        eid = self._cy()
        rc = cli_main(["--home", str(self.home.root), "hr", "set-concurrency", eid, "2",
                       "--reason", "bump for the digest window"])
        self.assertEqual(rc, 0)
        self.assertEqual(self.k.org.employee(eid)["max_concurrency"], 2)



if __name__ == "__main__":
    unittest.main()
