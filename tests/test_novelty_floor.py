"""The novelty floor must not surcharge a class whose work cannot produce an execute output.

WHAT THE FLOOR IS FOR. `grade_plan` raises a plan to G2 when its task class has fewer than
`novelty_min_verified` (default 3) VERIFIED execute outputs, because a class with no track record
is novel work and novel work gets a second pair of eyes. That is a sound rule.

WHY IT CANNOT FIRE FOR SOME CLASSES. The counter is `verified_in_class`: it counts `outputs` with
`kind='execute' AND verified=1`. A class whose work never has an execute stage therefore scores 0
forever -- not because it is unproven, but because the thing the counter counts is not part of that
class's pipeline. Measured on the live instance 2026-11-24:

    improvement   537 done tasks | 0 execute outputs of ANY kind | outputs: plan 331, research 206
    incident      (opened as work, never executed)
    repair, maintenance, check, daily-quotes, automation, operation

119 of the 283 approvals stuck above every employee's ceiling carried the novelty reason, and
110 of those were `improvement` -- the contract's catch-all proposal class, which by construction
has no execute stage. The floor was permanently, structurally true of it.

WHAT THE FIX MUST PRESERVE. For a class that CAN execute, the floor must still fire while the
count is low. The rule is "no verified successes", and a class with zero execute stages has none by
construction -- so the honest reading is that novelty is unevaluated for it, not that it failed.
Silencing the floor for a real class with a thin record would be a regression, not a fix.
"""
from __future__ import annotations

import sqlite3
import unittest

from holon.execution.grading import grade_plan, verified_in_class


def _db(rows: list[tuple]) -> sqlite3.Connection:
    """A minimal work store: tasks with a task_class, and outputs that may or may not be execute.

    `rows` is (task_id, parent_id, task_class, kind, verified). A None `kind` means the task has no
    output row at all -- which is what a class with no execute stage looks like from here.
    """
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript("""
        CREATE TABLE tasks (id TEXT, parent_id TEXT, task_class TEXT, stage TEXT);
        CREATE TABLE outputs (task_id TEXT, kind TEXT, verified INTEGER);
    """)
    for tid, pid, cls, kind, ver in rows:
        # An output row IS a stage row in the real store: the output's kind is the stage that
        # produced it. A task with no output row never reached a stage the counter can see.
        c.execute("INSERT INTO tasks VALUES (?,?,?,?)", (tid, pid, cls, kind))
        if kind is not None:
            c.execute("INSERT INTO outputs VALUES (?,?,?)", (tid, kind, ver))
    return c


class TheCounterCountsOnlyWhatItClaims(unittest.TestCase):
    def test_a_class_with_no_execute_outputs_scores_zero(self):
        c = _db([("o1", "p1", "improvement", "plan", 1),
                 ("o2", "p1", "improvement", "research", 1)])
        self.assertEqual(verified_in_class(c, "improvement"), 0)

    def test_a_verified_execute_output_counts(self):
        c = _db([("o1", "p1", "greeting", "execute", 1)])
        self.assertEqual(verified_in_class(c, "greeting"), 1)

    def test_an_unverified_execute_output_does_not_count(self):
        c = _db([("o1", "p1", "greeting", "execute", 0)])
        self.assertEqual(verified_in_class(c, "greeting"), 0)

    def test_no_task_class_scores_zero(self):
        c = _db([("o1", "p1", None, "execute", 1)])
        self.assertEqual(verified_in_class(c, None), 0)


class AClassThatCannotExecuteIsNotSurcharged(unittest.TestCase):
    """The floor must distinguish 'no verified successes' from 'cannot have any'."""

    def setUp(self):
        self.cfg = {"novelty_min_verified": 3, "default_proposed": 2, "sensitive_paths": []}

    def _floor_for(self, c, task_class):
        task = {"id": "t1", "task_class": task_class, "task_class": task_class}
        g = grade_plan(c, task, {"grade": "G0"}, self.cfg)
        return g["floor"], g["reasons"]

    def test_a_class_with_no_execute_stage_is_not_surcharged(self):
        c = _db([("o1", "p1", "improvement", "plan", 1)])
        floor, reasons = self._floor_for(c, "improvement")
        self.assertLess(floor, 2, f"a class that cannot execute is not novel: {reasons}")
        self.assertFalse(any("novel" in r for r in reasons), reasons)

    def test_a_class_that_can_execute_but_has_no_record_is_surcharged(self):
        """The regression guard: a real class with a thin record still gets the floor.

        The class HAS an execute stage (so it can execute) but none of its outputs is a verified
        success, so novelty is a true judgement about it and the floor must fire.
        """
        c = _db([("o1", "p1", "greeting", "execute", 0)])
        floor, reasons = self._floor_for(c, "greeting")
        self.assertEqual(floor, 2, f"a real class with no verified success is still novel: {reasons}")
        self.assertTrue(any("novel" in r for r in reasons), reasons)

    def test_a_class_with_enough_verified_successes_is_not_surcharged(self):
        c = _db([("o1", f"p{i}", "greeting", "execute", 1) for i in range(3)])
        self.assertEqual(verified_in_class(c, "greeting"), 3)
        floor, reasons = self._floor_for(c, "greeting")
        self.assertLess(floor, 2, f"three verified successes is a track record: {reasons}")


if __name__ == "__main__":
    unittest.main()