"""Atomic `incident.guard` at close, and the legacy-waiver migration path (Phase 1, item 0.5).

A closed incident must leave something that re-checks the fix -- a registered guard or a recorded
waiver -- or the regression returns silently. Enforced at the close (`Work._finish`): a hand close
without one is REFUSED, the kernel's own sweep (actor="kernel") is exempt because it records the
guard/waiver itself, and `waive_legacy_unguarded` is the deterministic bulk path for the backlog.
"""

import unittest

from holon.execution.work import TransitionError
from tests.helpers import KernelCase


class AtomicIncidentClose(KernelCase):
    def _incident(self, title: str) -> str:
        return self.k._incident(title, "the cause")["incident"]

    def _status(self, wid: str) -> str:
        return self.k.wconn.execute("SELECT status FROM tasks WHERE id=?", (wid,)).fetchone()[0]

    def test_a_hand_close_without_a_guard_or_waiver_is_refused(self):
        inc = self._incident("Incident: atomic guard refused")
        with self.assertRaises(TransitionError):
            self.k.work._finish(self.k.work.get(inc), "done", "closed by hand", actor="chair")
        self.assertNotEqual(self._status(inc), "done", "the unguarded close must not take")

    def test_a_recorded_waiver_lets_the_close_through(self):
        inc = self._incident("Incident: atomic guard waived")
        self.k.auth._put_raw(f"incident:{inc}:waived", "no command-decidable re-check exists")
        self.k.work._finish(self.k.work.get(inc), "done", "closed by hand", actor="chair")
        self.assertEqual(self._status(inc), "done")

    def test_a_registered_guard_lets_the_close_through(self):
        inc = self._incident("Incident: atomic guard guarded")
        from holon.core.db import now, write_txn
        with write_txn(self.k.wconn):
            self.k.wconn.execute("INSERT OR REPLACE INTO guards VALUES (?,?,?,?,?)",
                                 (inc, "doctor reports atomic", "code.root", 300, now()))
        self.k.work._finish(self.k.work.get(inc), "done", "closed by hand", actor="chair")
        self.assertEqual(self._status(inc), "done")

    def test_the_kernel_sweep_close_is_exempt(self):
        # the sweep records the guard/waiver itself, so its own close is not refused
        inc = self._incident("Incident: atomic guard sweep exempt")
        self.k.work._finish(self.k.work.get(inc), "done", "doctor reports it clean again", actor="kernel")
        self.assertEqual(self._status(inc), "done")

    def test_waive_legacy_clears_the_backlog_and_is_idempotent(self):
        inc = self._incident("Incident: atomic guard legacy backlog")
        self.k.work._finish(self.k.work.get(inc), "done", "closed by the sweep", actor="kernel")
        # it is closed with no guard and no waiver: the legacy backlog
        first = self.k.waive_legacy_unguarded()
        self.assertIn(inc, [r["incident"] for r in first])
        second = self.k.waive_legacy_unguarded()
        self.assertEqual(second, [], "a second sweep finds nothing to waive")


if __name__ == "__main__":
    unittest.main()