"""A3: a run whose result landed did not fail, and the row must say so.

THE DEFECT. `result_landed` was added to `vocab.FAILURE_CLASSES` for "the harness reported that the
run's result was ALREADY IN when it tried to stop. Not a failure at all: the result landed, and
what failed is the driver's bookkeeping -- it then reported the run as failed, so the kernel wrote
a failed row for work that SUCCEEDED."

But the class only names the CONDITION; nothing acts on it. `disposition_for` has no arm for it,
so it falls through the catch-all and returns `("agent", 3)` -- which means four such firings gate
the automation that WORKED, and `enter_probing` refuses a blank `check_id` (Round 120 measured 48
gates, 0 with one), so only the Chair's `release()` clears it.

MEASURED LIVE 2026-11-25: **154 of 969 failures (15.9%)** carry `result_landed`.

THE FIX IS AT THE WRITER. `_close_run` receives the harness's claim that the run failed and then
classifies the log. When the log says the result landed, the harness's claim is wrong about the
run's fate, so the row closes as `succeeded`. That is `_close_run`'s own job: it is the one writer
of `runs.status`, and every downstream reader (the breaker, the windows, the dossier) then sees a
run that succeeded.

WHY NOT A BUDGET. `disposition_for` returns `(mode, retry_budget)` and `record_failure` computes
`limit = budget + 1`, so a budget of 0 means "gate on the FIRST failure" -- the opposite of the
intent. The budget cannot express "this is not a failure"; only the status can.

The 154 existing rows are deliberately left alone (a Chair ruling): a data migration is a schema
change for a bookkeeping artefact, and the original classification stands as the record of what the
classifier saw at the time.
"""

from __future__ import annotations

import unittest

from tests.helpers import KernelCase


class ARunWhoseResultLandedSucceeded(KernelCase):
    def _log(self, text: str) -> str:
        d = self.workdir / "logs"
        d.mkdir(exist_ok=True)
        p = d / "run.log"
        p.write_text(text)
        return str(p)

    def _closed_run(self, log: str, status: str = "failed", exit_code: int = 1):
        """A run the kernel closes, with `log_path` already set as `set_run_paths` would set it."""
        from holon.execution.work import Claimant
        w = self.k.add_script_work("w", "do it", "echo x", dept="eng",
                                   workdir=str(self.workdir), author="emp:" + self.hod)
        self.k.work.decide(w["approval"]["id"], "approve", "fine")
        node = self.k.work.latest(w["work"]["id"], "execute")
        got = self.k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        self.k.wconn.execute("UPDATE runs SET log_path=? WHERE id=?", (log, got[1]["id"]))
        self.k.work._close_run(got[1]["id"], status, exit_code)
        return self.k.work.get_run(got[1]["id"])

    def test_a_log_saying_the_result_landed_closes_as_succeeded(self):
        row = self._closed_run(self._log("wrote it\nresult was already in\n"))
        self.assertEqual(row["status"], "succeeded",
                         "a run whose result landed did not fail")
        self.assertEqual(row["failure_class"], "result_landed",
                         "and the class still says why")

    def test_a_real_failure_still_closes_as_failed(self):
        row = self._closed_run(self._log("boom\nPermission denied\n"))
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["failure_class"], "permission")

    def test_a_script_that_simply_failed_still_closes_as_failed(self):
        row = self._closed_run(self._log("boom\n[exit] 3\n"))
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["failure_class"], "command_error")

    def test_the_class_is_written_either_way(self):
        """The class is the record of what the classifier saw, whatever the status ends up being.

        A row that closes `succeeded` with no class would be indistinguishable from a run that
        succeeded cleanly, and the 154 such runs on the live estate are exactly the population
        someone will want to count.
        """
        row = self._closed_run(self._log("wrote it\nresult was already in\n"))
        self.assertIn("result_landed", row["failure_class"] or "")
        self.assertTrue(row["failure_evidence"], "and the evidence is kept beside it")

    def test_a_timeout_run_is_not_rescued(self):
        """Only the bookkeeping class reopens; a genuine timeout is still a timeout."""
        # a SCRIPT lane classifies a non-zero exit as command_error (the script lane had no class
        # until 2026-11-21); the point here is only that the status is untouched
        row = self._closed_run(self._log("driver timed out after 3600s\n"), status="timeout")
        self.assertEqual(row["status"], "timeout")
        self.assertIn(row["failure_class"], ("deadline", "command_error"))


if __name__ == "__main__":
    unittest.main()
