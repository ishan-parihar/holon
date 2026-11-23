"""IG-3 (pre-claim reaper): a dispatch that started and never reported is closed, not left open.

THE DEFECT THIS GUARDS (live, 2026-11-23). The heartbeat writes a dispatch row BEFORE it spawns
the child, so a child that dies on the way to `claim` (an OOM kill, a SIGKILL, a crash in the
interpreter itself) leaves a row with `finished_at IS NULL` forever. `doctor dispatch.dead` COUNTS
those rows but nothing CLOSED them, so the count only ever grew -- the live instance carried 28 --
and any schedule slot a dead dispatch wedged stayed wedged. A ledger that can only grow is a
ledger nobody can read a trend from.

The fix is a reaper in the tick's pre-chain (the same place as `sweep_leases` / `revert_stale_probes`):
it finds `finished_at IS NULL` dispatches older than a threshold and closes each as `crashed` via
the SAME `record_dispatch` path the child's own death-report would have used, so the outcome
vocabulary stays closed, the breaker sees the failure (schedule subject), and the dead count stops
growing. These tests pin: (a) a dead dispatch is reaped and closed as crashed; (b) a RECENT
unfinished dispatch is NOT reaped (it may be mid-claim); (c) an already-finished dispatch is left.
"""
from __future__ import annotations

import sqlite3
import unittest
from datetime import datetime, timedelta, timezone

from tests.helpers import KernelCase


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _insert_dispatch(conn, did, spawned_at, finished_at=None, outcome=None, schedule_id=None):
    conn.execute(
        "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at, finished_at, outcome) "
        "VALUES (?,?,?,?,?,?,?)",
        (did, schedule_id, None, "execute", spawned_at, finished_at, outcome))


class TheHeartbeatReapsDeadDispatches(KernelCase):
    def test_a_dead_dispatch_is_reaped_and_closed_as_crashed(self):
        k = self.k
        old = (datetime.now(timezone.utc) - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        _insert_dispatch(k.wconn, "dsp_dead1", old)          # started 30 min ago, never finished
        k.wconn.commit()
        out = k._reap_dead_dispatches()
        # the row is now closed as crashed
        row = k.wconn.execute("SELECT outcome, finished_at FROM dispatches WHERE id='dsp_dead1'").fetchone()
        self.assertEqual(row["outcome"], "crashed", "a dead dispatch is reaped as crashed")
        self.assertIsNotNone(row["finished_at"], "the reaped row is finished, not left open")
        self.assertTrue(any("dead" in str(x).lower() or "reap" in str(x).lower() for x in out),
                        f"the reaper reports what it reaped; got {out}")

    def test_a_recent_unfinished_dispatch_is_not_reaped(self):
        k = self.k
        recent = _iso_now()                                   # just now -- may be mid-claim
        _insert_dispatch(k.wconn, "dsp_fresh", recent)
        k.wconn.commit()
        k._reap_dead_dispatches()
        row = k.wconn.execute("SELECT finished_at, outcome FROM dispatches WHERE id='dsp_fresh'").fetchone()
        self.assertIsNone(row["finished_at"], "a fresh unfinished dispatch must NOT be reaped")
        self.assertIsNone(row["outcome"])

    def test_a_finished_dispatch_is_left_alone(self):
        k = self.k
        old = (datetime.now(timezone.utc) - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        _insert_dispatch(k.wconn, "dsp_done", old, finished_at=_iso_now(), outcome="dispatched")
        k.wconn.commit()
        k._reap_dead_dispatches()
        row = k.wconn.execute("SELECT outcome FROM dispatches WHERE id='dsp_done'").fetchone()
        self.assertEqual(row["outcome"], "dispatched", "an already-finished dispatch is not reaped")


if __name__ == "__main__":
    unittest.main()