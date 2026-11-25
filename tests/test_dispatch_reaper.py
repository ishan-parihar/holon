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


class AStaleRowIsNotACrashedChild(KernelCase):
    """A dead dispatch superseded by a success is history, not a live failure.

    MEASURED LIVE 2026-11-23, and it cost five gates. Five dispatches spawned 2026-11-21T14:01 sat
    `finished_at IS NULL` for ~36 HOURS and were all reaped at 02:05 on 11-23 -- while every one of
    those schedules had run SUCCEEDED many times since (02:01, 01:45, 01:15, ...). `record_dispatch`
    drives the breaker on the schedule subject, so reaping a 36-hour-old row GATED five working
    schedules, and only the Chair's `release()` clears a gate with no bound check.

    The reaper's job is to close a child that died on the way to `claim` -- not to judge a row that
    has been superseded. Two conditions, tested separately below.
    """

    def _schedule(self, slug="reaper-test"):
        d = self.k.org.dept(slug) if any(x["slug"] == slug for x in self.k.org.depts()) else None
        return d["id"] if d else None

    def _work_with_schedule(self):
        """A work whose template a schedule fires -- the join the reaper reads.

        Written as a raw row rather than through `schedules.add`, which refuses a recurring schedule
        without an approved `--recurring` plan. That approval is a whole other mechanism and this
        fixture is about the reaper's SQL, not about how a schedule is created.
        """
        w = self.k.work.add_work("fixture: reaper subject", "fixture",
                                 dept="eng", source="kernel", requested_by="kernel")["id"]
        sid = "sch_reaper_" + w[-6:]
        self.k.wconn.execute(
            "INSERT INTO schedules (id, kind, cron, template_id, enabled, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (sid, "recurring", "*/15 * * * *", w, 1, _iso_now()))
        self.k.wconn.commit()
        return w, sid

    def _succeeded_run(self, sid, at, task_id):
        """A succeeded run and the dispatch that carried it -- what proves a schedule is alive.

        `task_id` is NOT NULL, so the run must name the stage it was for; a synthetic row would be
        a schema shortcut that makes the fixture illegal rather than stubby.
        """
        self.k.wconn.execute(
            "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at) "
            "VALUES (?,?,?,?,?,?)",
            ("run_ok_" + sid[-6:], task_id, "execute", "succeeded", at, at))
        self.k.wconn.execute(
            "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at, finished_at, outcome, run_id) "
            "VALUES (?,?,?,?,?,?,?,?)",
            ("dsp_ok_" + sid[-6:], sid, None, "execute", at, at, "dispatched",
             "run_ok_" + sid[-6:]))
        self.k.wconn.commit()

    def test_a_dispatch_the_schedule_has_succeeded_since_is_not_reaped(self):
        k = self.k
        w, sid = self._work_with_schedule()
        old = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        _insert_dispatch(k.wconn, "dsp_superseded", old, schedule_id=sid)
        k.wconn.commit()
        stage = self.k.wconn.execute(
            "SELECT id FROM tasks WHERE parent_id=? AND stage='execute'", (w,)).fetchone()
        self._succeeded_run(sid, _iso_now(), stage["id"] if stage else w)
        self.assertEqual(k._reap_dead_dispatches(), [],
                         "a schedule that has succeeded since must not be gated by a stale row")
        row = k.wconn.execute("SELECT finished_at FROM dispatches WHERE id='dsp_superseded'").fetchone()
        self.assertIsNone(row["finished_at"], "the superseded row is left for dispatch.dead to report")

    def test_a_row_past_the_ceiling_is_left_for_the_doctor(self):
        """Not reaped even when the schedule never succeeded: at 36 hours the row is a bookkeeping
        artefact, and closing it as a crash would blame the schedule for a stale fact."""
        k = self.k
        _w, sid = self._work_with_schedule()
        ancient = (datetime.now(timezone.utc) - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        _insert_dispatch(k.wconn, "dsp_ancient", ancient, schedule_id=sid)
        k.wconn.commit()
        self.assertEqual(k._reap_dead_dispatches(), [])
        row = k.wconn.execute("SELECT finished_at FROM dispatches WHERE id='dsp_ancient'").fetchone()
        self.assertIsNone(row["finished_at"], "a row past the ceiling is the doctor's finding, not a crash")

    def test_a_fresh_dead_dispatch_is_still_reaped(self):
        """The control. The reaper must keep doing its actual job: a child that died on the way to
        claim, recently, on a subject with no success behind it."""
        k = self.k
        _w, sid = self._work_with_schedule()
        old = (datetime.now(timezone.utc) - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        _insert_dispatch(k.wconn, "dsp_real_dead", old, schedule_id=sid)
        k.wconn.commit()
        out = k._reap_dead_dispatches()
        self.assertTrue(out, "a fresh dead dispatch with no success behind it is still reaped")
        row = k.wconn.execute("SELECT outcome FROM dispatches WHERE id='dsp_real_dead'").fetchone()
        self.assertEqual(row["outcome"], "crashed")

    def test_a_child_reporting_between_the_select_and_the_update_wins(self):
        """A8's second half: the reaper must not gate a schedule on a dispatch that already
        reported. MEASURED: the reaper selects `finished_at IS NULL` and calls
        `record_dispatch(..., "crashed")`; a child that reports between the two has its real
        outcome replaced by `crashed`, and the breaker then gates the `schedule:` subject, whose
        only exit is the Chair's `release()`. The guard is in the WRITER (`AND finished_at IS
        NULL`), so the loser of the race is the second writer whatever it is -- and the early
        return skips the breaker block, which is the half that stops the gate.

        Driven without a real race: the first call is the child's report, the second is the
        reaper's, and the assertion is that the second changes nothing and raises nothing.
        """
        k = self.k
        w, sid = self._work_with_schedule()
        old = (datetime.now(timezone.utc) - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        _insert_dispatch(k.wconn, "dsp_race", old, schedule_id=sid)
        k.wconn.commit()
        # The child reports a CONCLUSION first. `dispatched` is provisional by design
        # (`fa8537d`): the crash handler must be able to refine it, so it is the wrong shape for
        # this test. `refused` is a conclusion, and it is what the reaper must not replace.
        first = k.record_dispatch("dsp_race", "refused", "over its ceiling")
        self.assertTrue(first.get("recorded", True), "the child's own report is recorded")
        # the reaper arrives second, with the outcome it would have written
        second = k.record_dispatch("dsp_race", "crashed", "reaped")
        self.assertEqual(second.get("recorded"), False,
                         "the second writer must be told it lost")
        row = k.wconn.execute(
            "SELECT outcome, why FROM dispatches WHERE id='dsp_race'").fetchone()
        self.assertEqual(row["outcome"], "refused",
                         "the child's real outcome survives the reaper")
        self.assertIsNone(k.work.breaker.gate(f"schedule:{sid}", "execute")
                          if k.work.breaker is not None else None,
                          "and no gate is opened on a schedule that just reported")


if __name__ == "__main__":
    unittest.main()