"""R-1 (idempotent operation add): two `operation add` calls with the same title make ONE operation.

THE DEFECT THIS GUARDS (the duplicate-wake class). An operation is created through `work.propose`,
which is "idempotent by title while one is pending": a second `add_operation` with the same title
returns the existing approve-stage task instead of creating a second. The OTHER half of R-1 — a
single tick timer with `flock` — is covered by `test_the_tick_is_idempotent` (two ticks fire once).
Together they kill the class where re-running an import/bootstrap or a double-fired tick produces
duplicate operations that wake twice.

The `schedules` table has no natural unique key beyond `id`, so idempotency cannot be a DB
constraint — it lives at the propose layer, where operations are born. This test pins that
behaviour at the `add_operation` seam directly (the existing coverage was only the tick half), so a
change to `propose` that stopped deduping by title cannot land silently.
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from tests.helpers import KernelCase


class OperationAddIsIdempotentByTitle(KernelCase):
    def _add(self, k, title="nightly backup"):
        return k.add_operation(title, "do the backup", dept="eng", cron="0 3 * * *",
                               command="echo backup")

    def test_two_adds_of_the_same_title_return_one_task(self):
        k = self.k
        a = self._add(k)
        b = self._add(k)
        self.assertEqual(a["id"], b["id"],
                         "a second `operation add` with the same title returns the SAME task")
        # exactly one approve-stage task was created for it
        n = k.wconn.execute(
            "SELECT COUNT(*) c FROM tasks WHERE title='approve: Operation: nightly backup' "
            "AND stage='approve'").fetchone()["c"]
        self.assertEqual(n, 1, "one pending operation, not two")

    def test_two_adds_under_different_titles_are_two_operations(self):
        # the dedup is by title, not a blanket "one operation per instance": a genuinely different
        # operation is a second task, so the guard cannot be over-broad.
        k = self.k
        a = self._add(k, "nightly backup")
        b = self._add(k, "weekly report")
        self.assertNotEqual(a["id"], b["id"],
                            "different titles are different operations")


if __name__ == "__main__":
    unittest.main()