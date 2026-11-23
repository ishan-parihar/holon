"""N-1 (watchdog half): an OUT-OF-TICK check that opens an incident when the clock has stopped.

THE DEFECT THIS GUARDS (Hydrogen B-1). `heartbeat.stale` and `_doctor` both run INSIDE `holon
tick`; the one instrument that could name a dead clock was the clock, so a tick that is wedged or
crash-looping reaches nobody. The live 2026-11-23 outage and the 568-minute silence of 2026-10-31
are the same shape: the thing that would have paged the Chair died with the thing it watched.

`Kernel.watchdog()` runs from an INDEPENDENT timer: it reads `.clock/last_tick` via the SAME
`doctor.heartbeat_age_minutes` rule the doctor uses (so it cannot disagree about "stale"), and when
the clock is stale or unreadable it opens the incident directly. Fail-safe: fresh clock -> silent;
absent stamp (young instance) -> silent; stale -> one incident (de-duped by `_incident`). These
tests pin all four states.
"""
from __future__ import annotations

import os
import time
import unittest
from pathlib import Path

from tests.helpers import KernelCase


class TheOutOfTickWatchdog(KernelCase):
    def _stamp(self, age_min: float):
        d = Path(self.k.home.root) / ".clock"
        d.mkdir(parents=True, exist_ok=True)
        (d / "last_tick").write_text(str(int(time.time() - age_min * 60)))

    def test_a_fresh_clock_is_silent(self):
        k = self.k
        self._stamp(age_min=1)
        out = k.watchdog()
        self.assertEqual(out["heartbeat"], "fresh")
        self.assertNotIn("incident", out)
        # no incident was opened
        n = k.wconn.execute("SELECT count(*) c FROM tasks WHERE task_class='incident'").fetchone()["c"]
        self.assertEqual(n, 0, "a fresh clock opens no incident")

    def test_a_stale_clock_opens_an_incident(self):
        k = self.k
        self._stamp(age_min=30)
        out = k.watchdog()
        self.assertEqual(out["heartbeat"], "stale")
        self.assertIn("incident", out)
        self.assertTrue(out["incident"].get("incident"), "a stale clock opens an incident")
        # the incident itself (an incident also spawns a downstream `plan:` stage row, as every
        # incident does -- count the exact incident title, not the whole pipeline it starts)
        n = k.wconn.execute(
            "SELECT count(*) c FROM tasks WHERE task_class='incident' AND status='open' "
            "AND title='Incident: the heartbeat has stopped'").fetchone()["c"]
        self.assertEqual(n, 1, "exactly one incident is opened")

    def test_the_watchdog_dedupes_a_repeatedly_stale_clock(self):
        k = self.k
        self._stamp(age_min=30)
        k.watchdog()
        out2 = k.watchdog()                       # the timer fires again, still stale
        # `_incident` de-dupes by title: the second call opens nothing new (returns no incident)
        self.assertFalse((out2.get("incident") or {}).get("incident"),
                         "a second watch of the same stale clock opens no NEW incident")
        n = k.wconn.execute(
            "SELECT count(*) c FROM tasks WHERE task_class='incident' AND status='open' "
            "AND title='Incident: the heartbeat has stopped'").fetchone()["c"]
        self.assertEqual(n, 1, "a repeatedly-stale clock leaves ONE incident, not one per tick")

    def test_an_absent_stamp_is_silent(self):
        k = self.k
        # no stamp written: a young instance that has never ticked
        out = k.watchdog()
        self.assertEqual(out["heartbeat"], "absent")
        self.assertNotIn("incident", out)

    def test_an_unreadable_stamp_opens_an_incident(self):
        k = self.k
        d = Path(k.home.root) / ".clock"
        d.mkdir(parents=True, exist_ok=True)
        (d / "last_tick").write_text("not-a-number")
        out = k.watchdog()
        self.assertEqual(out["heartbeat"], "unreadable")
        self.assertIn("incident", out)


if __name__ == "__main__":
    unittest.main()