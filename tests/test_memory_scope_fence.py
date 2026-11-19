"""The read-side scope fence (HOLON-MEM v2 G1; audit `2026-11-18-holon-mem-v2-grounded-upgrade-plan.md`).

The write side has always been fenced: `dept:B` steering is one department's binding law. The READ side
was not -- `memory search` with no `--scope` returned every scope, so an employee in dept A could read
dept B's `constraint` rows by asking for anything that matched. The bundle path filtered steering kinds
(`context.TRANSFERABLE_KINDS`); the CLI doors did not.

The rule, and it is deliberately the bundle's rule imported rather than restated:

    readable = (item.scope in MY scopes) OR (item.kind in TRANSFERABLE_KINDS)

so an employee's own `emp:`/`dept:`/`org` scopes are fully readable, and another department's STEERING
kinds (constraint, decision, preference) are not -- while its `fact` rows still are, because a fact is
context and not law. A Chair principal is not fenced: it is the operator.
"""

import io
import types
import unittest
from contextlib import redirect_stdout

from tests.helpers import JD, KernelCase


class TheFenceOnTheReadDoors(KernelCase):
    def setUp(self):
        super().setUp()
        self.k.org.create_dept("alpha", "Alpha", "the first department")
        self.k.org.create_dept("beta", "Beta", "the second department")
        self.mine = self.k.org.hire(name="Al", title="Alpha hand", dept="alpha", job_description=JD,
                                    roles=["steward"], driver="fake", reason="the fence test",
                                    status="active")["id"]
        # four rows: mine, theirs-but-law, theirs-but-context, and the whole org's
        self.own = self.k.memory.add_item("dept:alpha", "constraint", "alpha must use the blue route",
                                          "fence:own")
        self.theirs_law = self.k.memory.add_item("dept:beta", "constraint", "beta must use the red route",
                                                 "fence:theirs-law")
        self.theirs_fact = self.k.memory.add_item("dept:beta", "fact", "beta runs on a Tuesday",
                                                  "fence:theirs-fact")
        self.org_fact = self.k.memory.add_item("org", "fact", "the org has one Chair", "fence:org")

    def _args(self, **kw):
        base = {"as_": None, "json": True, "home": None, "token": None, "mode": "rw", "help": False,
                "principal": types.SimpleNamespace(kind="employee", employee_id=self.mine),
                "scope": None, "limit": 20, "query": "", "item_id": None}
        base.update(kw)
        return types.SimpleNamespace(**base)

    def _search(self, **kw):
        from holon import cli

        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.cmd_memory_search(self._args(**kw), self.k)
        import json

        return json.loads(buf.getvalue() or "[]")

    def test_an_employee_searches_across_scopes_without_read_another_depts_law(self):
        ids = {i["id"] for i in self._search(query="route")}
        self.assertIn(self.own["id"], ids, "its own constraint is readable")
        self.assertNotIn(self.theirs_law["id"], ids,
                         "dept B's constraint is law, and an employee in dept A may not read it")

    def test_an_employee_still_reads_another_depts_context(self):
        ids = {i["id"] for i in self._search(query="Tuesday")}
        self.assertIn(self.theirs_fact["id"], ids,
                      "a fact is context, not law: the fence hides steering, not the world")

    def test_org_scope_is_readable_by_everyone(self):
        ids = {i["id"] for i in self._search(query="Chair")}
        self.assertIn(self.org_fact["id"], ids)

    def test_show_refuses_an_out_of_scope_law_row(self):
        from holon import cli

        with self.assertRaises(PermissionError):
            cli.cmd_memory_show(self._args(item_id=self.theirs_law["id"]), self.k)

    def test_show_serves_an_out_of_scope_fact_row(self):
        from holon import cli

        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.cmd_memory_show(self._args(item_id=self.theirs_fact["id"]), self.k)
        self.assertIn("beta runs on a Tuesday", buf.getvalue())

    def test_an_explicit_scope_an_employee_may_not_read_is_refused_not_silently_filtered(self):
        """A silent empty result would look like 'nothing there'. A refusal says why."""
        from holon import cli

        with self.assertRaises(PermissionError):
            cli.cmd_memory_search(self._args(query="route", scope="dept:beta"), self.k)

    def test_the_chair_is_not_fenced(self):
        from holon import cli

        args = self._args(query="route")
        args.principal = types.SimpleNamespace(kind="chair", employee_id=None)
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.cmd_memory_search(args, self.k)
        import json

        ids = {i["id"] for i in json.loads(buf.getvalue() or "[]")}
        self.assertIn(self.theirs_law["id"], ids, "the operator reads everything")
