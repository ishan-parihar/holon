"""A8: the dispatch reaper must not overwrite an outcome the child already wrote.

THE DEFECT. `reap_stale_dispatches` selects `finished_at IS NULL` rows, and then calls
`record_dispatch(..., "crashed")` on each. `record_dispatch`'s UPDATE carries no
`AND finished_at IS NULL` guard, so a child that reports its OWN outcome between the reaper's
SELECT and its UPDATE has that outcome replaced by `crashed`. The reaper also raises the breaker
on the schedule subject for `crashed`, so a schedule that just succeeded is gated -- and
`enter_probing` refuses a blank `check_id` (Round 120 measured 48 gates, 0 with one), so only the
Chair's `release()` clears it.

The window is per row and the reaper runs a `_subject_succeeded_since` query in between, so it is
milliseconds wide and 200 rows long. That is exactly the shape a check-then-write race hides in:
the existing guards (younger than the threshold isn't reaped, a superseded subject is skipped) are
correct about the SELECT, and neither can see a write that lands during the SELECT's lifetime.

WHY THE GUARD BELONGS IN THE WRITER. `record_dispatch` has several callers -- the child's own
death report, the reaper, and the command surface. Putting the guard in the reaper alone leaves
every other caller free to overwrite; putting it in the writer means the loser of any race is the
second writer, by construction, whatever it is.
"""

from __future__ import annotations

import unittest

from tests.helpers import KernelCase


class ADeadDispatchIsNotOverwritten(KernelCase):
    def _dispatch(self, schedule_id="sch_1"):
        self.k.wconn.execute(
            "INSERT INTO schedules (id, kind, cron, employee_id, enabled, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (schedule_id, "wake", "0 * * * *", self.hod, 1, "2026-01-01T00:00:00.000000Z"))
        self.k.wconn.execute(
            "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at) "
            "VALUES (?,?,?,?,?)",
            ("disp_1", schedule_id, self.hod, "execute", "2020-01-01T00:00:00.000000Z"))
        self.k.wconn.commit()

    def _row(self):
        return dict(self.k.wconn.execute(
            "SELECT id, finished_at, outcome, why FROM dispatches WHERE id='disp_1'").fetchone())

    def test_an_outcome_already_written_is_not_overwritten(self):
        """The whole defect: the child's CONCLUSION survives the reaper.

        `dispatched` is not a conclusion -- `_dispatch` records it before it runs the body, so a
        harness that then dies must be able to refine the row to `crashed`. The outcome that must
        survive is a real one, and `refused` is the clearest: the dispatch never ran at all.
        """
        self._dispatch()
        self.k.record_dispatch("disp_1", "refused", "the employee is paused")
        first = self._row()
        self.assertEqual(first["outcome"], "refused")
        # the reaper would now select nothing -- the row is finished -- but a row that was
        # finished between ITS select and this call is the case, and it is driven directly:
        out = self.k._reap_dead_dispatches()
        self.assertEqual([], [r for r in out if r.get("reaped")], "a finished row is not selected")
        self.assertEqual(self._row()["outcome"], "refused",
                         "and a recorded conclusion is never replaced by 'crashed'")

    def test_record_dispatch_reports_that_the_row_was_already_finished(self):
        """The writer says so, rather than silently doing nothing.

        A caller that cannot tell "I closed this row" from "somebody else already did" cannot log
        the race, and a silent no-op is how the second writer's story stays invisible.
        """
        self._dispatch()
        self.k.record_dispatch("disp_1", "refused", "the employee is paused")
        r = self.k.record_dispatch("disp_1", "crashed", "reaped")
        self.assertIsInstance(r, dict)
        self.assertFalse(r.get("recorded"),
                         "the second writer writes nothing and says so")
        self.assertEqual(self._row()["outcome"], "refused",
                         "and the original conclusion stands")

    def test_an_open_row_is_still_closed(self):
        """The other direction: a row nobody has closed is the reaper's to close."""
        self._dispatch()
        r = self.k.record_dispatch("disp_1", "crashed", "reaped: died before it could report")
        self.assertTrue(r.get("recorded"), "an open row is closed")
        self.assertEqual(self._row()["outcome"], "crashed")

    def test_the_update_is_guarded(self):
        """A source-level guard: the UPDATE must carry the predicate, not the caller.

        `test_an_outcome_already_written_is_not_overwritten` drives the reaper, which filters on
        `finished_at IS NULL` before it calls. Only the writer's own guard protects every OTHER
        caller, so the guard is asserted where it must live.
        """
        import inspect
        src = inspect.getsource(self.k.record_dispatch)
        # the UPDATE's own predicate, not the SELECT's: the string continuation carries it, so a
        # slice between two markers would cut at whichever `WHERE id=?` came first -- and this
        # method has one in the rowcount fallback read
        self.assertIn("finished_at IS NULL OR outcome = 'dispatched'",
                      src.replace('"\n                    "', ""),
                      "the writer must not replace a conclusion, but must refine a provisional "
                      "'dispatched' row -- that is how a crash is recorded at all")


class AProvisionalDispatchCanStillBeRefined(KernelCase):
    """The other half of A8, found by the existing suite rather than by the audit.

    The first cut of the `finished_at IS NULL` guard refused EVERY second write, which broke a
    transition the kernel does by design: `_dispatch` records `dispatched` BEFORE it runs the body
    (`service.py`: "the outcome is recorded BEFORE the body runs: a dispatch that dies inside the
    harness still has a row saying it claimed work"), and the crash handler then refines that row to
    `crashed`. With the strict guard the row stayed `dispatched` and the harness's death was
    invisible -- `tests/test_aos_resilience.py::test_a_dispatch_that_dies_leaves_a_row_saying_so`
    went red, which is the only reason this was caught.

    So the guard distinguishes a CONCLUSION from a provisional state: `refused`, `spawn_failed` and
    a reaper's `crashed` are final and must not be replaced; `dispatched` is a claim that work
    started and a later writer may say how it ended.
    """

    def _dispatch(self):
        self.k.wconn.execute(
            "INSERT INTO schedules (id, kind, cron, employee_id, enabled, created_at) "
            "VALUES ('sch_1','wake','0 * * * *',?,1,'2026-01-01T00:00:00.000000Z')", (self.hod,))
        self.k.wconn.execute(
            "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at) "
            "VALUES ('disp_1','sch_1',?,'execute','2020-01-01T00:00:00.000000Z')", (self.hod,))
        self.k.wconn.commit()

    def test_a_dispatched_row_is_refined_to_crashed(self):
        self._dispatch()
        self.k.record_dispatch("disp_1", "dispatched", None, "run_1")
        r = self.k.record_dispatch("disp_1", "crashed", "RuntimeError: the harness died")
        self.assertTrue(r.get("recorded"), "a provisional row is refined, not refused")
        row = dict(self.k.wconn.execute(
            "SELECT outcome, why FROM dispatches WHERE id='disp_1'").fetchone())
        self.assertEqual("crashed", row["outcome"])
        self.assertIn("the harness died", row["why"])

    def test_a_conclusion_is_never_replaced(self):
        self._dispatch()
        self.k.record_dispatch("disp_1", "spawn_failed", "the binary is missing")
        r = self.k.record_dispatch("disp_1", "crashed", "reaped")
        self.assertFalse(r.get("recorded"), "a conclusion stands")
        self.assertEqual("spawn_failed", self.k.record_dispatch(
            "disp_1", "crashed", "reaped")["existing"])



if __name__ == "__main__":
    unittest.main()
