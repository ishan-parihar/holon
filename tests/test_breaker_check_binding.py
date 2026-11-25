"""A gate whose `[breaker] class_checks` name resolves must be re-rearmable by that check.

THE THIRD LOCK. `doctor breaker.unreleasable` documents two reasons a gate cannot re-arm: a blank
`check_id` (because `[breaker] class_checks` is unset), and an empty `guards` table (because
`_register_guard` writes only from an incident's verified execute output carrying a `guard` field).
Both are real. There is a third, and it is the one that makes the first two worth fixing.

`enter_probing` has exactly ONE caller -- `_rearm_gated` -- and `_rearm_gated` is reached from
exactly one place: the heartbeat's `_guard_triggers` loop, which reads the `guards` table. So the
chain a class check must complete is:

    [breaker] class_checks.<class>  ->  a [checks.class] entry  ->  a GUARDS ROW naming it
                                                                   ->  the heartbeat runs it
                                                                   ->  _rearm_gated
                                                                   ->  enter_probing

A gate created by a RUN failure never has a guards row: guards are written from an incident's
verified execute output, and a run failure is not an incident with a fix. So binding the class and
registering the check is NOT sufficient -- the gate still has no row to run it from, and the
binding is decoration. This is the same shape as every other row in this ledger: a mechanism whose
arm has no caller.

WHAT THIS FILE PINS. That a bound class name resolves (so the binding is not decoration), and that
the resolution is the SAME rule `service.breaker_check_for` applies -- one rule, not two, because a
binding validated here and applied there is how a gate comes to name a check nothing runs.
"""
from __future__ import annotations

import unittest

from holon.execution.service import Kernel
from tests.helpers import KernelCase


class AClassCheckBindingResolves(KernelCase):
    def configure(self, toml: str):
        self.home.config_file.write_text(self.pipeline + "\n" + self.config + "\n" + toml)
        self.k.close()
        self.k = Kernel(self.home)

    def test_an_unset_breaker_binds_nothing(self):
        """The default: no binding, so every gate opens with no check and the Chair's release is it."""
        self.assertIsNone(self.k.breaker_check_for("permission"))

    def test_a_binding_for_an_unknown_check_resolves_to_nothing(self):
        """A name that is not a `[checks.class]` entry would re-arm on nothing -- refuse it."""
        self.configure('[breaker]\nclass_checks = { permission = "no-such-check" }\n'
                       '[checks.class.other]\ncommands = ["true"]\n')
        self.assertIsNone(self.k.breaker_check_for("permission"),
                          "a binding naming a check that does not exist must not resolve")

    def test_a_binding_for_a_real_check_resolves_to_it(self):
        """The happy path: the class names a real entry, and the same name comes back."""
        self.configure('[breaker]\nclass_checks = { permission = "reach" }\n'
                       '[checks.class.reach]\ncommands = ["true"]\n')
        self.assertEqual(self.k.breaker_check_for("permission"), "reach")

    def test_a_failure_class_with_no_binding_resolves_to_nothing(self):
        self.configure('[breaker]\nclass_checks = { permission = "reach" }\n'
                       '[checks.class.reach]\ncommands = ["true"]\n')
        self.assertIsNone(self.k.breaker_check_for("command_error"))
        self.assertIsNone(self.k.breaker_check_for(None))
        self.assertIsNone(self.k.breaker_check_for(""))

    def test_the_gate_a_run_failure_opens_carries_the_bound_check(self):
        """The end of the chain the binding exists for: the gate RECORDS the check name.

        If this fails, the binding resolved in `breaker_check_for` and was then dropped on the way
        to the row -- the gate would carry a NULL `check_id` and `enter_probing` would refuse it.
        """
        self.configure('[breaker]\nclass_checks = { permission = "reach" }\n'
                       '[checks.class.reach]\ncommands = ["true"]\n')
        # `breaker_enabled` defaults to false and the test fixture keeps it there, so the gate
        # table is driven through a Breaker built the way the kernel builds one -- one object, one
        # writer, the same code path the heartbeat uses.
        from holon.execution import breaker as bk
        b = bk.Breaker(self.k.wconn)
        b.record_failure("schedule:sch_test", "execute", "operational",
                         retry_after=60, check_id=self.k.breaker_check_for("permission"),
                         note="a permission failure")
        row = b.gate("schedule:sch_test", "execute")
        self.assertIsNotNone(row, "the failure must have opened a gate")
        self.assertEqual(row["check_id"], "reach",
                         "the gate must carry the bound check's name, or nothing can re-arm it")

    # B18: the guard above keeps `breaker_enabled` false and hand-builds the Breaker, so it proves
    # the BREAKER carries a bound check and never that the KERNEL passes one. The production caller
    # is `record_dispatch`'s `check_id=self.breaker_check_for(cls)`, and it was executed by no test:
    # dropping `check_id=` there left every test green and every gate at NULL, which
    # `enter_probing` refuses. This drives THAT call, and it is mutation-verified -- replacing
    # `check_id=self.breaker_check_for(cls)` with `check_id=None` fails it.
    def test_a_dispatch_crash_gates_carry_the_bound_check(self):
        self.configure('breaker_enabled = true\n[breaker]\n'
                       'class_checks = { permission = "reach" }\n'
                       '[checks.class.reach]\ncommands = ["true"]\n')
        k = Kernel(self.home)
        self.assertIsNotNone(k.work.breaker,
                             "the fixture must switch the breaker on for this to be a test")
        # a dispatch row the way the heartbeat writes one, then the reaper's own call
        k.wconn.execute(
            "INSERT INTO schedules (id, kind, cron, employee_id, enabled, created_at) "
            "VALUES ('sch_1','wake','0 * * * *',?,1,'2026-01-01T00:00:00.000000Z')",
            (self.hod,))
        k.wconn.execute(
            "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at) "
            "VALUES ('disp_1','sch_1',?,'execute','2020-01-01T00:00:00.000000Z')", (self.hod,))
        k.wconn.commit()
        k.record_dispatch("disp_1", "crashed", "Permission denied before the claim")
        row = k.wconn.execute(
            "SELECT check_id FROM automation_gates WHERE check_id IS NOT NULL").fetchone()
        self.assertIsNotNone(row,
                             "a dispatch crash must open a gate carrying its bound check")
        self.assertEqual("reach", row["check_id"])
