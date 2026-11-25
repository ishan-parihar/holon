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
        """The whole defect: the child's answer survives the reaper."""
        self._dispatch()
        self.k.record_dispatch("disp_1", "dispatched", "the child took it")
        first = self._row()
        self.assertEqual(first["outcome"], "dispatched")
        # the reaper would now select nothing -- the row is finished -- but a row that was
        # finished between ITS select and this call is the case, and it is driven directly:
        out = self.k._reap_dead_dispatches()
        self.assertEqual([], [r for r in out if r.get("reaped")], "a finished row is not selected")
        self.assertEqual(self._row()["outcome"], "dispatched",
                         "and a recorded outcome is never replaced by 'crashed'")

    def test_record_dispatch_reports_that_the_row_was_already_finished(self):
        """The writer says so, rather than silently doing nothing.

        A caller that cannot tell "I closed this row" from "somebody else already did" cannot log
        the race, and a silent no-op is how the second writer's story stays invisible.
        """
        self._dispatch()
        self.k.record_dispatch("disp_1", "dispatched", "done")
        r = self.k.record_dispatch("disp_1", "crashed", "reaped")
        self.assertIsInstance(r, dict)
        self.assertFalse(r.get("recorded"),
                         "the second writer writes nothing and says so")
        self.assertEqual(self._row()["outcome"], "dispatched",
                         "and the original outcome stands")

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
        self.assertIn('run_id=COALESCE(?, run_id) WHERE id=? AND finished_at IS NULL',
                      src.replace('"\n                    "', ""),
                      "the writer must not close a row that is already closed")


if __name__ == "__main__":
    unittest.main()
