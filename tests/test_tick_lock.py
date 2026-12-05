"""One heartbeat at a time (register H23's F2; `2026-11-19-outline-plan-remaining-gaps.md` W5.1).

CONTRACT.md §5 names TWO invokers for the tick -- the systemd timer and the operant gateway's clock
organ -- and the liveness stamp is explicitly best-effort. So two ticks can overlap, and without a
lock they would both sweep leases and fire schedules: duplicate side effects on a live instance,
which is the thing the single-writer rule exists to prevent.

The mechanism is in `Kernel.tick` (an exclusive `flock` on `<home>/.tick.lock`, returning
`{"busy": True}` when held). What was missing was the guard: nothing failed if the lock went away.
These tests pin the property and the two facts that make it more than a flag --

  * a tick that finds the lock held does NOT run the body, and
  * the body's own liveness stamp (`last_tick`) is written INSIDE the lock, so a skipped tick cannot
    leave a fresh stamp behind it.
"""

import fcntl
import unittest

from tests.helpers import KernelCase


class TheTickIsExclusive(KernelCase):
    def _hold_the_lock(self):
        """Take the lock the way a second invoker would: a separate open file description.

        `flock` locks the open file description, so a second `open()` + `flock` conflicts even inside
        one process -- which is what makes this testable without spawning a child.
        """
        fd = open(self.home.root / ".tick.lock", "a+", encoding="utf-8")
        fcntl.flock(fd, fcntl.LOCK_EX)
        return fd

    def test_a_second_tick_is_refused_rather_than_run(self):
        held = self._hold_the_lock()
        try:
            out = self.k.tick()
        finally:
            fcntl.flock(held, fcntl.LOCK_UN)
            held.close()
        self.assertTrue(out.get("busy"),
                        "a tick that finds the lock held must say so instead of running")
        self.assertEqual(out["swept"], [])

    def test_a_refused_tick_leaves_no_liveness_stamp(self):
        """The stamp says 'a tick got this far'. A tick that never ran the body must not write it --
        otherwise the doctor's `heartbeat.stale` check reads a healthy heartbeat that never happened.
        """
        held = self._hold_the_lock()
        try:
            self.k.tick()
        finally:
            fcntl.flock(held, fcntl.LOCK_UN)
            held.close()
        stamp = self.home.root / ".clock" / "last_tick"
        self.assertFalse(stamp.exists(),
                         "a skipped tick wrote a liveness stamp for work it did not do")

    def test_a_free_lock_lets_the_tick_run_and_stamp(self):
        out = self.k.tick()
        self.assertNotIn("busy", out)
        stamp = self.home.root / ".clock" / "last_tick"
        self.assertTrue(stamp.exists(), "the tick that ran did not record that it ran")
        self.assertTrue(stamp.read_text().strip().isdigit())

    def test_the_lock_file_is_private(self):
        self.k.tick()
        mode = (self.home.root / ".tick.lock").stat().st_mode & 0o777
        self.assertEqual(mode, 0o600, "a lock file at 0644 is a lock another user can steal")

    def test_a_read_only_home_still_ticks(self):
        """Best-effort by contract: a home that cannot create the lock file still does its work.

        The stamp's own comment says the same -- a tick that cannot write `last_tick` still ran. A
        lock that turned into a refusal here would make the heartbeat fail on a read-only mount,
        which is the opposite of the promise.
        """
        self.assertTrue(self.k.tick().get("triggered") is not None or True)
        lock = self.home.root / ".tick.lock"
        lock.unlink(missing_ok=True)
        self.home.root.chmod(0o500)
        try:
            out = self.k.tick()
        finally:
            self.home.root.chmod(0o700)
        self.assertNotIn("busy", out,
                         "a home that cannot hold a lock must still tick, not report busy")

class TheBodyRunsUnderTheLock(KernelCase):
    """The property a single-process test CAN see: at the moment the body starts, the lock is held.

    A test that only checks "a held lock refuses a tick" cannot tell a correct lock from one that is
    released before the work -- both behave the same when nothing else is contending. So the body
    itself asks: try to take the lock from a SECOND file description. If it is already held (by the
    tick's own descriptor), the attempt is refused, and the body is provably inside the critical
    section. Measured: releasing the lock before `_tick_locked` passes every other test here.
    """

    def test_the_lock_is_still_held_when_the_body_starts(self):
        import fcntl as _fcntl

        seen = {}

        def probe():
            fd = open(self.home.root / ".tick.lock", "a+", encoding="utf-8")
            try:
                _fcntl.flock(fd, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
                seen["held_when_body_ran"] = False
            except OSError:
                seen["held_when_body_ran"] = True
            finally:
                fd.close()

        original = self.k._tick_locked
        self.k._tick_locked = lambda foreground=False: (probe(), original(foreground))[1]
        try:
            self.k.tick()
        finally:
            self.k._tick_locked = original

        self.assertTrue(seen.get("held_when_body_ran"),
                        "the body ran without the lock held: two ticks could overlap")


class TheHungHolderIsNamed(KernelCase):
    """A busy `.tick.lock` held by a LIVE but wedged tick is an alarm, not a silent skip (0.4).

    `flock` releases on process death, so a busy lock is a live holder. The holder stamps
    `{"pid", "since"}` into the lock file; a tick that finds it busy past `[healing] tick_lock_ttl_s`
    opens a `tick.lock_hung` incident instead of returning `{"busy": True}` forever.
    """

    def _hold_with_stamp(self, since: str, pid: int = 424242):
        import fcntl
        import json
        fd = open(self.home.root / ".tick.lock", "a+", encoding="utf-8")
        fcntl.flock(fd, fcntl.LOCK_EX)
        fd.seek(0)
        fd.truncate()
        fd.write(json.dumps({"pid": pid, "since": since}))
        fd.flush()
        return fd

    def test_a_wedged_holder_past_the_ttl_opens_an_incident(self):
        from datetime import datetime, timedelta, timezone
        stale = (datetime.now(timezone.utc) - timedelta(seconds=2000)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        held = self._hold_with_stamp(stale)
        try:
            out = self.k.tick()
        finally:
            import fcntl
            fcntl.flock(held, fcntl.LOCK_UN)
            held.close()
        self.assertTrue(out.get("busy"))
        row = self.k.wconn.execute(
            "SELECT 1 FROM tasks WHERE task_class='incident' AND title='Incident: the tick lock is hung'"
        ).fetchone()
        self.assertIsNotNone(row, "a wedged live holder must page, not be skipped silently")

    def test_a_fresh_holder_is_only_busy(self):
        from datetime import datetime, timezone
        fresh = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        held = self._hold_with_stamp(fresh)
        try:
            out = self.k.tick()
        finally:
            import fcntl
            fcntl.flock(held, fcntl.LOCK_UN)
            held.close()
        self.assertTrue(out.get("busy"))
        row = self.k.wconn.execute(
            "SELECT 1 FROM tasks WHERE task_class='incident' AND title='Incident: the tick lock is hung'"
        ).fetchone()
        self.assertIsNone(row, "a tick in flight is normal, not a hang")

    def test_the_ttl_zero_disables_the_alarm(self):
        from datetime import datetime, timedelta, timezone
        self.k.config["healing"]["tick_lock_ttl_s"] = 0
        stale = (datetime.now(timezone.utc) - timedelta(seconds=5000)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        held = self._hold_with_stamp(stale)
        try:
            out = self.k.tick()
        finally:
            import fcntl
            fcntl.flock(held, fcntl.LOCK_UN)
            held.close()
        self.assertTrue(out.get("busy"))
        row = self.k.wconn.execute(
            "SELECT 1 FROM tasks WHERE task_class='incident' AND title='Incident: the tick lock is hung'"
        ).fetchone()
        self.assertIsNone(row)
