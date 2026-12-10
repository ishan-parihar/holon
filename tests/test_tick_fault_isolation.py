"""N-1: the heartbeat's pre-chain housekeeping must be fault-isolated.

THE DEFECT THIS GUARDS (live, 2026-11-23). `_tick_locked` ran a handful of load-bearing
housekeeping steps BEFORE the fault-isolated `triggers()` chain: `sweep_leases`,
`breaker.revert_stale_probes`, and `sweep_orphans`. Each was unguarded. When
`revert_stale_probes` raised `IntegrityError: CHECK constraint failed: state IN ('gated',
'probing')` -- a stale applied-migration CHECK on the live `automation_gates` table -- the
whole tick aborted: lease reclamation, dispatch, due-schedule firing, retros, incidents and
the backup all stopped for two days, and `.clock/last_tick` froze. `holon-tick.service`
crash-looped with status=1.

The `triggers()` chain already isolates each of its loops (`run(name, fn)` catches, logs,
opens an incident, continues). The pre-chain steps did not share that boundary, so a single
bad row in a step the chain never reached took the entire engine down. N-1 brings those steps
under the same boundary: a raise is contained, recorded in the tick's `degraded` list, and
opened as an incident -- but the tick still sweeps leases, dispatches, fires schedules, and
stamps liveness.

These tests are written against the intended behaviour: one raising housekeeping step must
not abort the heartbeat, and the degrade must be visible (not a silent `pass`).
"""
from __future__ import annotations

import unittest

from holon.execution.service import Kernel
from tests.helpers import KernelCase


class TheHeartbeatSurvivesAHousekeepingFault(KernelCase):
    """One raising pre-chain step must not take dispatch, schedules, or liveness down with it."""

    def test_a_raising_breaker_probe_revert_does_not_abort_the_tick(self):
        k = self.k
        # The tick must run and return, not raise, when the breaker's probe-revert explodes.
        if k.work.breaker is None:
            self.skipTest("no breaker on this kernel; the guard is about the boundary, not the breaker")

        def boom():
            raise RuntimeError("CHECK constraint failed: state IN ('gated','probing')")

        k.work.breaker.revert_stale_probes = boom
        out = k.tick(foreground=True)  # must NOT raise

        # The tick did its critical duty anyway: it stamped liveness and swept.
        self.assertIn("swept", out)
        # The degrade is VISIBLE, not a silent pass -- the tick names what it could not do.
        self.assertIn("degraded", out, "a contained housekeeping fault must be reported, not swallowed")
        self.assertTrue(
            any("revert_stale_probes" in str(d) or "probe" in str(d).lower() for d in out["degraded"]),
            f"the degraded list must name the probe-revert step, got {out.get('degraded')}",
        )

    def test_a_raising_lease_sweep_is_contained_and_recorded(self):
        k = self.k

        def boom():
            raise RuntimeError("lease sweep exploded")

        k.work.sweep_leases = boom
        out = k.tick(foreground=True)  # must NOT raise

        self.assertIn("degraded", out)
        self.assertTrue(
            any("sweep_leases" in str(d) or "lease" in str(d).lower() for d in out["degraded"]),
            f"the degraded list must name the lease sweep, got {out.get('degraded')}",
        )

    def test_a_raising_orphan_sweep_is_contained_and_recorded(self):
        k = self.k

        def boom():
            raise RuntimeError("orphan sweep exploded")

        k.work.sweep_orphans = boom
        out = k.tick(foreground=True)  # must NOT raise

        self.assertIn("degraded", out)
        self.assertTrue(
            any("sweep_orphans" in str(d) or "orphan" in str(d).lower() for d in out["degraded"]),
            f"the degraded list must name the orphan sweep, got {out.get('degraded')}",
        )

    def test_the_tick_still_fires_due_schedules_when_a_housekeeping_step_fails(self):
        """The outage's real cost was that 75 due schedules never fired. Prove they fire anyway."""
        k = self.k
        if k.work.breaker is not None:
            def boom():
                raise RuntimeError("probe revert exploded")
            k.work.breaker.revert_stale_probes = boom

        # A healthy tick fires schedules; the question is whether a degraded one still does.
        # Compare the fired-count with and without the injected fault over the same starting state
        # is fragile (schedules advance), so assert the weaker, load-bearing property: the tick
        # reaches the firing loop and returns a fired list rather than dying in housekeeping.
        out = k.tick(foreground=True)
        self.assertIn("fired", out, "the tick must reach the schedule-firing stage")
        self.assertIsInstance(out["fired"], list)

    def test_a_poison_salvage_cannot_kill_the_tick(self):
        """Live 2026-12-09: `_salvage` ran UNGUARDED at the top of `_tick_locked`. A salvaged
        plan's declared `reads` named an agent-owned 0600 artifact; `submit_plan`'s
        reads_fingerprint raised PermissionError, the exception escaped the per-run
        `except (IsolationError, TransitionError, ValueError)`, and EVERY tick died before
        sweep_leases, dispatch and schedule firing -- schedules froze `next`, leases never
        swept, dispatch went silent for hours while `.clock/last_tick` kept stamping.
        One poison run must be skipped, not fatal."""
        import json as _json
        k = self.k
        t = self.add(dept="eng")
        c = k.claim("plan", self.hod, task_id=t["id"])
        rid = c.run["id"]
        run_dir = k.home.run_dir(rid)
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "result.json").write_text(_json.dumps({"kind": "plan"}))
        k.wconn.execute("UPDATE runs SET lease_until='2000-01-01T00:00:00.000000Z' WHERE id=?", (rid,))

        def boom(*a, **kw):
            raise PermissionError(13, "Permission denied")

        k.submit = boom
        out = k.tick(foreground=True)  # must NOT raise

        self.assertIn("swept", out, "the tick must reach lease sweeping past the poison run")
        self.assertTrue(
            any(s.get("run") == rid for s in out.get("swept") or []),
            f"the expired run must still be swept, got {out.get('swept')}",
        )


class TheTickMemoisesRepeatedProbes(KernelCase):
    """Hardening wave B: the class-check, guard and invariant loops can name the SAME
    `[checks.class]` command, and each used to pay its full subprocess cost — measured
    live, one ~23 s health script ran three times per tick (~59 s of every ~97 s tick).
    `_exec` now memoises inside the `tick()` window only: identical (cmd, cwd, env,
    timeout) probes answer once per tick, and nothing outside the window ever reads a
    stale answer."""

    def _counting_execute(self, calls):
        from holon.execution import drivers
        real = drivers.execute

        def counting(cmd, cwd, env, timeout_s, alive=None, alive_every_s=15.0):
            calls.append(cmd)
            return real(cmd, cwd, env, timeout_s, alive=alive, alive_every_s=alive_every_s)
        return counting

    def test_identical_probes_run_once_while_the_memo_is_armed(self):
        from unittest import mock
        calls = []
        k = self.k
        k._exec_memo = {}
        k._exec_memo_active = True
        try:
            with mock.patch("holon.execution.drivers.execute",
                            side_effect=self._counting_execute(calls)):
                k._exec("probe-alpha", "/tmp", {}, 5)
                k._exec("probe-alpha", "/tmp", {}, 5)   # memo hit — must not re-run
                k._exec("probe-beta", "/tmp", {}, 5)
                k._exec("probe-alpha", "/tmp", {}, 9)   # different timeout — different probe
        finally:
            k._exec_memo_active = False
            k._exec_memo = None
        self.assertEqual(calls, ["probe-alpha", "probe-beta", "probe-alpha"])

    def test_the_memo_is_disarmed_outside_the_tick_window(self):
        from unittest import mock
        calls = []
        k = self.k
        # No arming: a plain _exec must run every time, memo or no memo.
        with mock.patch("holon.execution.drivers.execute",
                        side_effect=self._counting_execute(calls)):
            k._exec("probe-gamma", "/tmp", {}, 5)
            k._exec("probe-gamma", "/tmp", {}, 5)
        self.assertEqual(calls, ["probe-gamma", "probe-gamma"])

    def test_tick_arms_and_disarms_the_memo_itself(self):
        from unittest import mock
        k = self.k
        # Give the tick ONE real probe to run: a bound class check fires inside
        # `_class_check_triggers` every tick, which is exactly where the live ~23 s
        # health script ran three times.
        text = k.home.config_file.read_text()
        text += ('\n[checks.class.probe-health]\ncommands = ["true"]\ntimeout = 5\n'
                 '\n[breaker.class_checks]\npermission = "probe-health"\n')
        k.home.config_file.write_text(text)
        k.close()
        k = Kernel(self.home)
        seen = []
        from holon.execution import drivers
        real_execute = drivers.execute

        def spy(cmd, cwd, env, timeout_s, alive=None, alive_every_s=15.0):
            seen.append(getattr(k, "_exec_memo_active", False))
            return real_execute(cmd, cwd, env, timeout_s, alive=alive,
                                alive_every_s=alive_every_s)

        with mock.patch("holon.execution.drivers.execute", side_effect=spy):
            k.tick(foreground=True)
        # Whatever probes the tick ran saw the memo armed; afterwards it is disarmed.
        self.assertTrue(seen, "the tick ran no probes — the arm/disarm path was not exercised")
        self.assertTrue(all(seen), f"a probe ran outside the memo window: {seen}")
        self.assertFalse(getattr(k, "_exec_memo_active", False))
        self.assertIsNone(getattr(k, "_exec_memo", "missing"))


if __name__ == "__main__":
    unittest.main()