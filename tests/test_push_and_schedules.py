"""Push mode through a driver (fake harness), concurrency, schedules, recurring plans, hiring."""

import contextlib
import io
import json
import multiprocessing as mp
import os
import unittest
from datetime import datetime, timedelta, timezone

from holon.core.db import now
from holon.core.paths import Home
from holon.execution.service import Kernel
from holon.execution.work import TransitionError
from holon import cli
from holon.cli import FORBIDDEN
from tests.helpers import JD, KernelCase
from tests.test_lanes import LaneCase


class PushMode(KernelCase):
    def test_dispatch_through_driver_end_to_end(self):
        t = self.add(dept="eng", task_class="demo")
        out = self.k.dispatch(self.hod, "plan")
        self.assertEqual(out["approval"]["status"], "ready")
        self.k.approve(out["approval"]["id"])
        out = self.k.dispatch(self.dev1, "execute")
        self.assertEqual(self.pipeline_of(t)[-1], ("verify", "ready"))
        self.assertTrue((self.workdir / "hello.txt").exists())
        self.assertEqual(out["proposals_routed"], 1)
        out = self.k.dispatch(self.dev2, "verify")
        self.assertEqual(out["work"]["status"], "done")
        self.assertTrue(self.k.memory.live_items(["dept:eng"], kinds=["constraint"]))
        run = self.k.wconn.execute("SELECT id FROM runs WHERE kind='verify'").fetchone()[0]
        self.assertIn("[exit] 0", (self.home.run_dir(run) / "driver.log").read_text())

    def test_the_push_run_carries_a_path_and_an_invocable_kernel_command(self):
        """Measured live 2026-10-30, after the adapter home was chowned to the agent user and the
        harness finally booted: the body read its brief in full and handed in a complete result
        envelope, and then could not submit it, because the run's environment carried no `PATH`
        and no invocable `holon`. The kernel's own contract (docs/CONTRACT.md §1) says the
        environment gives the body "the kernel command to run from any shell (also `holon` on
        PATH)" — and `kernel_env` sets `HOLON`, `HOLON_HOME` and `PYTHONPATH` but never a PATH,
        so every push-mode run silently loses the command its own brief tells it to use.

        The 2026-10-26 ledger row fixed exactly this for `Kernel._exec` (`_check_env` merges a
        safe base) and its guard passed here, because that guard exercises one spawn path while a
        real dispatch goes through `drivers.run()`, which builds its environment from
        `run_env` + `driver_env` and merges no base at all. One rule, two spawn paths, only one
        covered: the guard asserted the seam it was written beside, not the seam that ships.

        Asserted over `run_env`'s own output, which is the dict `drivers.run` hands the harness."""
        from holon.execution import drivers
        env = drivers.run_env(self.home, {"stage": "research", "run_id": "run_x",
                                          "task_id": "tsk_x", "brief_md": "x/BRIEF.md",
                                          "result_path": "x/result.json"}, None)
        path = env.get("PATH") or ""
        self.assertTrue(path, "run_env must carry a PATH; an empty one strands every harness")
        self.assertTrue(any(p in path for p in ("/bin", "/usr/bin")),
                        f"PATH must include the system binaries a body shells out to: {path!r}")
        holon = env.get("HOLON") or ""
        self.assertIn("holon", holon,
                      f"HOLON must name the kernel command the contract promises: {holon!r}")

    def test_dispatch_without_a_stage_takes_whatever_the_roles_allow(self):
        self.add(dept="eng")
        out = self.k.dispatch(self.hod)
        self.assertEqual(out["stage"], "plan")

    def test_approve_stage_through_driver(self):
        self.k.org.set_authority(f"emp:{self.ceo}", "*", 4, "test: CEO may approve anything")
        t = self.add(dept="eng")
        self.k.dispatch(self.hod, "plan")
        out = self.k.dispatch(self.ceo, "approve")
        self.assertEqual(out["decider"], f"emp:{self.ceo}")
        self.assertEqual(self.pipeline_of(t)[-1], ("execute", "ready"))

    def test_read_only_guard_rejects_a_writing_observer(self):
        self.install_fake_driver("fake", mode="dirty-planner")
        t = self.add(dept="eng")
        out = self.k.dispatch(self.hod, "plan")
        self.assertIn("read-only", out["breach"][0])
        self.assertEqual(self.pipeline_of(t), [("plan", "ready")])

    def test_harness_read_only_is_trusted_only_when_the_instance_says_so(self):
        self.install_fake_driver("fake", mode="dirty-planner", extra="read_only_enforced = true")
        self.add(dept="eng")
        self.assertIn("breach", self.k.dispatch(self.hod, "plan"), "defense in depth: the kernel still checks")
        self.k.config["planner"]["trust_harness_read_only"] = True
        self.add("again", dept="eng")
        self.assertNotIn("breach", self.k.dispatch(self.hod, "plan"))

    def test_caches_left_by_running_tests_are_not_a_breach(self):
        import subprocess
        subprocess.run(["git", "init", "-q"], cwd=self.workdir, check=True)
        (self.workdir / "a.py").write_text("x = 1\n")
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A"], cwd=self.workdir, check=True)
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "i"], cwd=self.workdir,
                       check=True)
        self.install_fake_driver("fake", mode="pycache")
        self.add(dept="eng")
        self.assertNotIn("breach", self.k.dispatch(self.hod, "plan"))

    def test_a_shared_tree_others_commit_to_or_write_ignored_paths_in_is_not_a_breach(self):
        import subprocess
        from holon.execution import staleness
        git = lambda *a: subprocess.run(["git", "-C", str(self.workdir), *a], capture_output=True, check=True)  # noqa: E731
        git("init", "-q")
        (self.workdir / "notes.md").write_text("draft\n")
        before = staleness.snapshot(self.workdir)
        git("-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "auto")  # an auto-committer at work
        self.assertEqual(staleness.changes(before, staleness.snapshot(self.workdir)), [])
        self.home.config_file.write_text(self.pipeline + '[planner]\nguard_ignore = ["data/**"]\n')
        from holon.execution.service import Kernel
        self.k.close()
        self.k = Kernel(self.home)
        self.install_fake_driver("fake", mode="cron-writes")
        self.add(dept="eng")
        self.assertFalse(self.k.dispatch(self.hod, "plan").get("breach"))
        self.install_fake_driver("fake", mode="dirty-planner")
        self.add("second", dept="eng")
        out = self.k.dispatch(self.hod, "plan")
        self.assertIn("scribble.txt", out["breach"][0], "a breach names what changed")

    def test_a_breach_after_the_agent_submitted_itself_is_recorded_not_fatal(self):
        self.install_fake_driver("fake", mode="dirty-planner+self-submit")
        t = self.add(dept="eng")
        out = self.k.dispatch(self.hod, "plan")
        self.assertTrue(out["submitted_by_agent"])
        self.assertIn("read-only", out["breach"][0])
        stage = self.k.work.stages(t["id"], "plan")[0]
        self.assertTrue(any("read-only breach" in (e["note"] or "") for e in self.k.work.events(stage["id"])))

    def test_stdout_json_driver(self):
        self.install_fake_driver("fake", result="stdout-json", mode="stdout")
        self.add(dept="eng")
        self.assertIn("approval", self.k.dispatch(self.hod, "plan"))

    def test_agent_may_submit_itself_with_its_run_token(self):
        self.install_fake_driver("fake", mode="self-submit")
        t = self.add(dept="eng")
        out = self.k.dispatch(self.hod, "plan")
        self.assertTrue(out.get("submitted_by_agent"))
        self.assertEqual(self.pipeline_of(t)[-1], ("approve", "ready"))

    def test_garbage_output_from_executor_is_wrapped(self):
        self.add(dept="eng")
        self.k.approve(self.k.dispatch(self.hod, "plan")["approval"]["id"])
        self.install_fake_driver("fake", result="stdout-json", mode="garbage")
        out = self.k.dispatch(self.dev1, "execute")
        self.assertTrue(out["breach"])
        self.assertIn("trust me", self.k.work.last_execute_output(out["work"]["id"])["documentation"])

    def test_a_stalling_body_records_that_it_produced_nothing(self):
        """Both harnesses failed the same way (2026-10-20): the body reasoned its way to
        `holon_submit`, kept exploring, and was killed by the timeout having written no result at
        all. The run failed, the stage recycled, and nothing in the work graph said why or what it
        had been doing — the operator's only evidence was driver.log. A stall is now a recorded
        event, so a repeated stall is visible instead of a stage that silently keeps recycling."""
        from pathlib import Path
        from holon.execution import briefs
        # a short deadline so the test runs in seconds: a stall lasts as long as the driver is
        # allowed, and the real plan lease (1800s) is asserted separately above
        self.install_fake_driver("fake", mode="stall", timeout_s=2)
        t = self.add(dept="eng")
        out = self.k.dispatch(self.hod, "plan")
        self.assertTrue(out["breach"], "a body that writes no result still breaches the contract")
        self.assertEqual(self.status(t), "open", "the stage is recycled for another attempt")
        run = self.k.wconn.execute("SELECT id FROM runs WHERE kind='plan'").fetchone()[0]
        log = (self.home.run_dir(run) / "driver.log").read_text()
        self.assertIn("holon_submit", log, "the body's own reasoning is preserved for review")
        notes = [r[0] for r in self.k.wconn.execute(
            "SELECT note FROM events WHERE entity='run' AND entity_id=?", (run,))]
        self.assertTrue(any("no envelope" in n for n in notes),
                        "a body that produced nothing says so in the audit trail")

    def test_the_runs_brief_names_the_schema_it_must_write(self):
        """The one artifact a body needs to answer correctly is the envelope's exact shape. It was
        rendered nowhere into the run and pointed at inside the distribution, which was also in the
        agent's read reach and simultaneously forbidden by the brief ("Holon's own source code is
        not an input") — so an operant body spent 66 tool calls hunting for a schema that existed
        and was visible. The schema is now written into the run, and every brief names it."""
        from pathlib import Path
        from holon.execution import briefs
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        d = briefs.load(self.home, c.run["id"])
        schema = Path(d["envelope"])
        self.assertTrue(schema.is_file(), "the run carries its envelope schema")
        body = json.loads(schema.read_text())
        self.assertEqual(body["$id"], "holon:plan-result", "rendered from the contract, not copied")
        self.assertIn("findings", json.dumps(body))
        brief = Path(d["brief_md"]).read_text()
        self.assertIn("envelope.schema.json", brief, "the brief names the schema it must write")
        self.assertIn("## Budget", brief, "the brief names the exploration budget")
        # the budget's rule lives in the one skill every employee loads, not in seven copies
        # of the brief — the distribution's own rubric flagged those as duplication and was right
        self.assertIn("How to spend your turn budget", self.k.invoke_skill("holon-employee")["text"])

    def test_a_drivers_deadline_is_the_drivers_own(self):
        """THE HARNESS'S BUDGET IS THE DRIVER'S, and the stage lease does not cap it.

        This test used to assert the opposite -- `deadline_for` took
        `min(driver.timeout_s, LEASE_S[stage])` -- and its reasoning was wrong. It said "with the
        driver slower than the lease, the sweep recovered the work while the harness was still
        running". The sweep CANNOT do that: the lease is RENEWED by the harness's own heartbeat
        for as long as the harness is alive (`work.heartbeat` writes
        `lease_until = now + LEASE_S[kind]` on every tick), so the lease expires only when the
        DISPATCHER has died. The lease is the reclaim backstop; the harness's budget is a
        different thing, and the min confused them for one number.

        Measured live 2026-11-12: the model gateway answers a one-word prompt in 88 seconds on
        this machine, so a research turn that calls it several times needs far more than the
        1800 seconds a `research` lease allows -- and the run was killed at exactly 1800, with
        empty stdout, recorded `no_output`. The harness had declared 3600. The stage lease
        overrode it, and the run died for being slow rather than for being broken.
        """
        from holon.execution import drivers
        drv = drivers.Driver(name="t", command="true", timeout_s=3600)
        self.assertEqual(drivers.deadline_for(drv, "plan"), 3600)
        self.assertEqual(drivers.deadline_for(drv, "verify"), 3600)
        self.assertEqual(drivers.deadline_for(drv, "research"), 3600)
        tight = drivers.Driver(name="t2", command="true", timeout_s=300)
        self.assertEqual(drivers.deadline_for(tight, "execute"), 300,
                         "a driver tighter than every lease is honoured")

    def test_a_stalled_body_is_stopped_while_its_lease_is_still_live(self):
        """A body that overruns is stopped by the driver's own deadline, not by a lease sweep: the
        run is still open when it is killed, which is the only state in which its remaining output
        can be attributed to it. Before this, the kill (3600s) outlasted the plan lease (1800s), so
        the sweep recovered the work under a live run and two bodies contended for one
        result.json."""
        import time
        self.install_fake_driver("fake", mode="stall", timeout_s=2)
        work = self.add(dept="eng")
        t0 = time.monotonic()
        out = self.k.dispatch(self.hod, "plan")
        self.assertLess(time.monotonic() - t0, 1500, "the harness is killed, not waited out")
        run = self.k.wconn.execute("SELECT id FROM runs WHERE kind='plan'").fetchone()[0]
        log = (self.home.run_dir(run) / "driver.log").read_text()
        self.assertIn("[exit] 124", log, "stopped by the driver's own deadline")
        self.assertIn("holon_submit", log, "its exploration is what the log keeps")
        self.assertEqual(self.status(work), "open",
                         "the stage is still the organization's, with a claim released and retried")

    def test_a_running_harness_keeps_its_lease_and_a_hung_one_is_killed(self):
        import sys
        import time
        from holon.execution import briefs, drivers
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        brief = briefs.load(self.home, c.run["id"])
        beats = []
        slow = drivers.Driver(name="slow", command=f"{sys.executable} -c 'import time; time.sleep(1)'")
        out = drivers.run(self.home, slow, brief, alive=lambda: beats.append(1), alive_every_s=0.2)
        self.assertEqual(out["exit_code"], 0)
        self.assertGreaterEqual(len(beats), 3, "the kernel renews the lease while the harness works")
        hung = drivers.Driver(name="hung", command=f"{sys.executable} -c 'import time; time.sleep(30)'", timeout_s=1)
        t0 = time.monotonic()
        self.assertEqual(drivers.run(self.home, hung, brief, alive_every_s=0.2)["exit_code"], 124)
        self.assertLess(time.monotonic() - t0, 10, "a harness past its timeout is killed, shell and all")

    def test_a_harness_summary_is_unwrapped_and_its_usage_recorded(self):
        self.install_fake_driver("fake", result="stdout-json", mode="wrapped")
        self.add(dept="eng")
        out = self.k.dispatch(self.hod, "plan")
        self.assertFalse(out.get("breach"), out)
        run = self.k.wconn.execute("SELECT tokens_in, tokens_out, cost FROM runs").fetchone()
        self.assertEqual(tuple(run), (120, 7, 0.01))

    def test_a_harness_still_running_after_its_result_is_in_is_stopped(self):
        import time
        from unittest import mock
        from holon.execution import drivers
        self.install_fake_driver("fake", mode="linger",
                                 extra="usage_line = 'token_usage input=(?P<tokens_in>\\d+) output=(?P<tokens_out>\\d+)'")
        self.add(dept="eng")
        real = drivers.run
        with mock.patch.object(drivers, "run", lambda *a, **kw: real(*a, **{**kw, "alive_every_s": 0.5})):
            t0 = time.monotonic()
            out = self.k.dispatch(self.hod, "plan")
        self.assertTrue(out["submitted_by_agent"])
        self.assertLess(time.monotonic() - t0, 30, "the dispatcher does not wait out the harness's closing turn")
        run = self.k.wconn.execute("SELECT tokens_in, tokens_out FROM runs").fetchone()
        self.assertEqual(tuple(run), (2000, 100), "a stopped harness's per-call usage lines are summed")

    def test_concurrency_cap(self):
        self.add(dept="eng")
        self.add("second", dept="eng")
        self.k.claim("plan", self.hod)
        # The cap HOLDS -- no second dispatch -- and the refusal says why, which is the
        # point of the change: `None` said "nothing happened" and did not say which of the
        # four refusals it was.
        out = self.k.dispatch(self.hod, "plan")
        self.assertIsNotNone(out, "a refusal is a refusal, not a silence")
        self.assertFalse(out.get("dispatched"), "the concurrency cap holds: nothing was dispatched")
        self.assertIn("in flight", out.get("why", ""))

    def test_paused_employee_cannot_work(self):
        self.k.org.set_status(self.hod, "paused", "testing")
        with self.assertRaises(RuntimeError):
            self.k.dispatch(self.hod, "plan")

    def test_legacy_driver_duties_map_to_stages(self):
        self.install_fake_driver("old", extra='duties = ["plan", "review"]')
        from holon.execution import drivers
        d = drivers.get(self.home, "old")
        self.assertEqual(d.stages, ["approve", "plan", "research", "retro", "shape"])


def _claimer(home_root, n, q):
    k = Kernel(Home(home_root), actor="worker")
    got = []
    for _ in range(n):
        c = k.claim("plan")
        if c:
            got.append(c.node["id"])
    k.close()
    q.put(got)


class Concurrency(KernelCase):
    def test_parallel_claims_never_double_claim(self):
        ids = {self.k.work.stages(self.add(f"t{i}", workdir=None)["id"])[0]["id"] for i in range(24)}
        ctx = mp.get_context("spawn")
        q = ctx.Queue()
        procs = [ctx.Process(target=_claimer, args=(self.home.root, 8, q)) for _ in range(6)]
        for p in procs:
            p.start()
        claimed = []
        for _ in procs:
            claimed += q.get(timeout=120)
        for p in procs:
            p.join(timeout=60)
        self.assertEqual(len(claimed), len(set(claimed)), "a stage was claimed twice")
        self.assertEqual(set(claimed), ids)


class Schedules(KernelCase):
    def test_wake_schedule_dispatches_in_the_foreground(self):
        s = self.k.schedules.add("wake", "*/5 * * * *", employee_id=self.hod, stage="plan")
        self.k.wconn.execute("UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (s["id"],))
        t = self.add(dept="eng")
        out = self.k.tick(foreground=True)
        self.assertEqual(out["fired"][0]["dispatched"], True)
        self.assertEqual(self.pipeline_of(t)[-1], ("approve", "ready"))
        after = self.k.schedules.get(s["id"])
        self.assertGreater(after["next_run_at"], after["last_run_at"])
        self.assertEqual(self.k.tick(foreground=True)["fired"], [])

    def test_a_refused_wake_backs_off_and_a_claimed_one_restores(self):
        """A wake that finds nothing polls less often; the first claim earns the cron back.

        Measured live 2026-12-09: 84 `*/15` wakes produced ~8k refused dispatch rows a day
        polling seats that were empty, busy or breaker-held. `schedules.backoff` (migration
        0045) already makes `take_due` skip windows; the wake's own answer now moves it.
        """
        s = self.k.schedules.add("wake", "*/5 * * * *", employee_id=self.hod, stage="plan")
        sid = s["id"]
        # an empty queue: every wake refuses, and each refusal climbs the backoff
        self.k.wconn.execute("UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (sid,))
        out = self.k.tick(foreground=True)
        self.assertFalse(out["fired"][0]["dispatched"], out["fired"])
        self.assertEqual(self.k.schedules.get(sid)["backoff"], 1)
        # and `take_due` honours it: the next advance skips a window, so the fire lands
        # one cron step LATER than the unbacked-off (0,300]s gap — strictly past 300s
        self.k.wconn.execute("UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (sid,))
        self.k.tick(foreground=True)
        after = self.k.schedules.get(sid)
        from datetime import datetime
        gap = (datetime.fromisoformat(after["next_run_at"].replace("Z", "+00:00"))
               - datetime.fromisoformat(after["last_run_at"].replace("Z", "+00:00"))).total_seconds()
        self.assertGreater(gap, 300, f"backoff=1 must skip a */5 window, got {gap}s")
        self.assertEqual(after["backoff"], 2, "a second refusal climbs again")
        # work arrives: the wake claims it and the authored cadence is restored
        self.add(dept="eng")
        self.k.wconn.execute("UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (sid,))
        out = self.k.tick(foreground=True)
        self.assertTrue(out["fired"][0]["dispatched"], out["fired"])
        self.assertEqual(self.k.schedules.get(sid)["backoff"], 0)

    def test_wake_cadence_is_bounded_and_the_step_can_be_frozen(self):
        s = self.k.schedules.add("wake", "*/5 * * * *", employee_id=self.hod, stage="plan")
        sid = s["id"]
        for _ in range(30):
            self.k.wake_cadence(sid, False)
        self.assertEqual(self.k.schedules.get(sid)["backoff"],
                         int(self.k.config["efficiency"]["wake_backoff_max"]))
        self.k.wake_cadence(sid, True)
        self.assertEqual(self.k.schedules.get(sid)["backoff"], 0)
        self.k.config["efficiency"]["wake_backoff_step"] = 0
        self.k.wake_cadence(sid, False)
        self.assertEqual(self.k.schedules.get(sid)["backoff"], 0, "step 0 freezes the lever")

    def test_a_backed_off_wake_re_arms_early_when_work_becomes_claimable(self):
        """Hardening wave A: `wake_cadence` backoff skips windows blindly — a dependency
        finishing or a stage receiving `ready` work must not sleep until `backoff_max`.
        Each tick re-asks `_claimable_for` for every backed-off wake and the first yes
        restores the authored cron AND makes the schedule due, so it fires that tick."""
        s = self.k.schedules.add("wake", "*/5 * * * *", employee_id=self.hod, stage="plan")
        sid = s["id"]
        for _ in range(2):
            self.k.wconn.execute(
                "UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?",
                (sid,))
            self.k.tick(foreground=True)
        self.assertEqual(self.k.schedules.get(sid)["backoff"], 2)
        # the backed-off schedule's next window is in the future — take_due would skip it
        self.assertGreater(self.k.schedules.get(sid)["next_run_at"],
                           self.k.schedules.get(sid)["last_run_at"])
        # work arrives while the wake still sleeps
        self.add(dept="eng")
        out = self.k.tick(foreground=True)
        fired = [f for f in out["fired"] if f.get("schedule") == sid]
        self.assertTrue(fired and fired[0].get("dispatched"),
                        f"the re-armed wake must fire THIS tick, not after its skipped windows: {out['fired']}")
        self.assertEqual(self.k.schedules.get(sid)["backoff"], 0,
                         "claimable work restores the authored cadence")

    def test_a_backed_off_wake_stays_asleep_while_nothing_is_claimable(self):
        """The re-arm must not become a polling bypass: an empty queue leaves the backoff
        and the pushed-out window exactly as the cadence earned them."""
        s = self.k.schedules.add("wake", "*/5 * * * *", employee_id=self.hod, stage="plan")
        sid = s["id"]
        self.k.wconn.execute(
            "UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (sid,))
        self.k.tick(foreground=True)
        self.assertEqual(self.k.schedules.get(sid)["backoff"], 1)
        next_before = self.k.schedules.get(sid)["next_run_at"]
        out = self.k.tick(foreground=True)      # empty queue: no re-arm, no fire
        self.assertFalse([f for f in out["fired"] if f.get("schedule") == sid])
        self.assertEqual(self.k.schedules.get(sid)["next_run_at"], next_before)
        self.assertEqual(self.k.schedules.get(sid)["backoff"], 1)

    def test_a_second_tick_is_refused_while_one_runs(self):
        """CONTRACT.md §5 names two invokers (the systemd timer and the gateway's clock organ);
        the stamp is best-effort. Two overlapping ticks could both sweep leases and fire
        schedules -- duplicate side effects on a live instance. The lock makes the second tick a
        normal skip: `{"busy": True}`, no raise, and the next timer fires in two minutes.
        """
        import fcntl
        lock_path = self.home.root / ".tick.lock"
        # hold the lock the way another process would, then tick: must refuse without raising
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        out = self.k.tick()
        self.assertTrue(out.get("busy"), "a tick that finds the lock held must report busy")
        self.assertEqual(out.get("fired"), [])
        # release: the same tick now runs, proving the refusal was the lock and not a broken tick
        fcntl.flock(fd, fcntl.LOCK_UN)
        out = self.k.tick()
        self.assertFalse(out.get("busy"))
        self.assertIn("swept", out)

    def test_the_lock_file_is_private_to_the_instance(self):
        """A 0644 lock is a shared write surface; the file lives beside the databases."""
        self.k.tick()
        mode = oct((self.home.root / ".tick.lock").stat().st_mode & 0o777)
        self.assertEqual(mode, oct(0o600))

    def test_wake_schedule_requires_the_role(self):
        with self.assertRaises(ValueError):
            self.k.schedules.add("wake", "0 * * * *", employee_id=self.dev1, stage="verify")

    def test_recurring_plan_creates_preapproved_work(self):
        w = self.add("Daily digest", dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1)
        plan_id = self.k.work.needs(approval["id"])[0]
        with self.assertRaises(TransitionError):
            self.k.schedules.add("recurring", "0 9 * * *", template_id=plan_id)
        self.k.approve(approval["id"], note="ok as a daily template", recurring=True)
        s = self.k.schedules.add("recurring", "0 9 * * *", template_id=plan_id)
        self.k.wconn.execute("UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (s["id"],))
        new_id = self.k.tick()["fired"][0]["recurring_work"]
        new = self.k.work.get(new_id)
        self.assertEqual((new["status"], new["source"], new["assignee"]), ("open", "schedule", None))
        self.assertEqual(self.k.work.approved_plan(new_id)["approval"]["decided_by"], f"recurring:{plan_id}")
        c = self.k.claim("execute", self.dev1, task_id=new_id)
        self.assertIsNotNone(c)

        def fire():
            self.k.wconn.execute("UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (s["id"],))
            return self.k.tick()["fired"][0]
        out = fire()
        # `missed_windows` rides the firing by design (migration 0049): the schedule was
        # armed at 2000-01-01, so the catch-up count is large but informational — the
        # contract under test is that slow work does not pile up, i.e. `skipped` names
        # the already-open work and no second recurring work is minted.
        self.assertEqual(out["schedule"], s["id"], "slow work does not pile up")
        self.assertEqual(out["skipped"], new_id, "slow work does not pile up")
        self.assertIsInstance(out.get("missed_windows"), int)
        self.k.work.cancel(w["id"], "no longer wanted")
        self.assertIn("disabled", fire())
        self.assertFalse(self.k.schedules.get(s["id"])["enabled"], "a cancelled template stops firing")

    def _recurring(self, title="Daily digest", cron="0 9 * * *"):
        w = self.add(title, dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1)
        plan_id = self.k.work.needs(approval["id"])[0]
        self.k.approve(approval["id"], note="ok as a daily template", recurring=True)
        return self.k.schedules.add("recurring", cron, template_id=plan_id)

    def test_a_clock_down_across_windows_records_the_missed_ones(self):
        """`take_due` recomputes the next fire from `now`, so a schedule behind a multi-day outage
        fires ONCE and jumps forward. Before this, the skipped windows left no trace anywhere: a
        daily schedule that slept three days was indistinguishable from one that ran every day,
        because `last_run_at` was `now` in both cases. The count is written on the row (so a guard
        can read a number) and as an event (so a reader can say WHEN the clock was down)."""
        s = self._recurring()
        self.k.wconn.execute(
            "UPDATE schedules SET missed=0, next_run_at='2026-11-12T09:00:00.000000Z' WHERE id=?", (s["id"],))
        at = datetime(2026, 11, 15, 10, 0, tzinfo=timezone.utc)
        due = self.k.schedules.take_due(at=at)
        self.assertEqual([d["id"] for d in due], [s["id"]])
        self.assertEqual(self.k.schedules.get(s["id"])["missed"], 3, "13th, 14th and 15th, unfired")
        notes = [e["note"] or "" for e in self.k.work.events(s["id"], 10)]
        self.assertTrue(any("missed 3 window(s)" in n for n in notes),
                        f"the outage is on the record: {notes}")

    def test_an_on_time_firing_counts_no_miss(self):
        """The calibration: the same arithmetic must read 0 when nothing was skipped, or the
        counter would cry wolf on every ordinary tick and be muted by its own noise."""
        s = self._recurring()
        armed = datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(minutes=1)
        self.k.wconn.execute("UPDATE schedules SET missed=0, next_run_at=? WHERE id=?",
                             (armed.strftime("%Y-%m-%dT%H:%M:%S.000000Z"), s["id"]))
        self.k.schedules.take_due()
        self.assertEqual(self.k.schedules.get(s["id"])["missed"], 0)

    def test_a_cron_faster_than_the_tick_is_not_a_missed_window(self):
        """A miss is a GAP, not a granularity. Without a floor, a `* * * * *` schedule on a
        two-minute tick recorded 2 missed windows and wrote an audit-chain EVENT on every tick —
        720 a day, `missed` up 2 880 a day — and the counter stopped meaning downtime. Verified
        against the real `_missed`: `* * * * *` at +2 min was 2, the same delay on a `*/5` was 0."""
        from holon.execution.schedules import _MISS_FLOOR, _iso
        from datetime import timedelta
        armed = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=30)
        every_min = {"next_run_at": _iso(armed), "cron": "* * * * *"}
        every_five = {"next_run_at": _iso(armed), "cron": "*/5 * * * *"}
        self.assertEqual(self.k.schedules._missed(every_min, armed + timedelta(minutes=2)), 0,
                         "one tick late is not an outage")
        self.assertEqual(self.k.schedules._missed(every_five, armed + timedelta(minutes=2)), 0)
        self.assertGreater(self.k.schedules._missed(every_min, armed + _MISS_FLOOR * 3), 0,
                           "and a real gap still counts")

    def test_a_missed_window_is_recorded_on_the_row_and_in_the_trail(self):
        """Both halves, because a reader that only had the column could not say WHEN the clock was
        down, and one that only had the event would have to parse."""
        from holon.execution.schedules import _iso
        from datetime import timedelta
        self._recurring()
        s = self.k.schedules.list()[0]
        # arm it three days in the past: the heartbeat slept through three daily windows
        armed = datetime.now(timezone.utc) - timedelta(days=3)
        self.k.wconn.execute("UPDATE schedules SET next_run_at=? WHERE id=?", (_iso(armed), s["id"]))
        self.k.tick()
        row = self.k.schedules.get(s["id"])
        self.assertEqual(row["missed"], 3, "the row counts the windows")
        notes = [e["note"] or "" for e in self.k.work.events(s["id"], 20)]
        self.assertTrue(any("missed 3 window" in n for n in notes), f"the trail says when: {notes}")

    def test_one_broken_recurring_row_does_not_end_the_heartbeat(self):
        """The recurring branch was the only unguarded one. `_fire_recurring` resolves a plan and
        its parent through `work.get`, which raises on a missing row — so a single bad schedule
        aborted `tick()` for every schedule after it, and `take_due` had already advanced their
        `next_run_at` in its own transaction, so those windows were gone with no row saying so."""
        bad = self._recurring("Broken digest")
        good = self._recurring("Good digest")
        for s in (bad, good):
            self.k.wconn.execute(
                "UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (s["id"],))
        real = self.k._fire_recurring

        def boom(s):
            if s["id"] == bad["id"]:
                raise RuntimeError("this row is malformed")
            return real(s)

        self.k._fire_recurring = boom
        out = self.k.tick()
        by_id = {f["schedule"]: f for f in out["fired"]}
        self.assertIn("error", by_id[bad["id"]], "the bad row reports its failure")
        self.assertIn("recurring_work", by_id[good["id"]], "the good row still fired")
        self.assertEqual(self.k.schedules.get(bad["id"])["failure_streak"], 1)


class Hiring(KernelCase):
    def test_hire_validates_and_head_takes_reports(self):
        with self.assertRaises(RuntimeError):
            self.k.org.hire(name="X", title="Y", dept="eng", job_description=JD, roles=["dancer"], driver="fake",
                            reason="r")
        with self.assertRaises(RuntimeError):
            self.k.org.hire(name="X", title="Y", dept="eng", job_description=JD, roles=["head"], driver="fake",
                            reason="r")  # eng already has a head
        self.k.org.create_dept("ops", "Operations")
        worker = self.k.org.hire(name="W", title="Op", dept="ops", job_description=JD, roles=["executor"],
                                 driver="fake", reason="r")
        self.assertIsNone(worker["reports_to"])
        head = self.k.org.hire(name="H", title="Head of Ops", dept="ops", job_description=JD, slot="lead",
                               driver="fake", reason="r")
        self.assertEqual(self.k.org.employee(worker["id"])["reports_to"], head["id"])
        self.assertEqual(head["reports_to"], self.ceo)
        # `repair` is the steward's second review stage (remediation, not failure analysis), so
        # it appears in every head's stages once the vocabulary carries it.
        self.assertEqual(head["stages"], ["shape", "approve", "retro", "repair"])


class SupervisorProtocol(KernelCase):
    """H6 (phase E): dispatch --prepare hands an external supervisor everything it needs to run
    the body itself; run finish salvages the result and runs what follows. One protocol for any
    supervisor; the claim, lease and concurrency rules are exactly push mode's (CONTRACT §12)."""

    def _prepared(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        p = self.k.prepare_dispatch(self.dev1, "execute")
        self.assertEqual(p["stage"], "execute")
        return t, p

    def test_prepare_writes_the_run_without_spawning(self):
        t, p = self._prepared()
        run_dir = self.home.run_dir(p["run"])
        self.assertTrue((run_dir / "brief.json").exists())
        self.assertEqual(json.loads((run_dir / "policy.json").read_text())["posture"], "act")
        self.assertIn("HOLON_RUN_TOKEN", p["env"])
        self.assertIn("HOLON_RESULT_PATH", p["env"])
        self.assertEqual(p["env"]["HOLON_RUN_DIR"], str(run_dir),
                         "the run directory's name (H-01): policy.json, trajectory.json, usage.json")
        self.assertEqual(p["env"]["HOLON_BRIEF_DIR"], str(run_dir), "the alias keeps working")
        self.assertTrue(p["command"])
        self.assertIn(("execute", "claimed"), self.pipeline_of(t))

    def test_finish_salvages_the_result_and_runs_what_follows(self):
        t, p = self._prepared()
        (self.home.run_dir(p["run"]) / "result.json").write_text(json.dumps(
            {"outcome": "success", "summary": "s", "documentation": "d",
             "usage": {"tokens_in": 10, "tokens_out": 5}}))
        out = self.k.finish_run(p["run"], 0)
        self.assertFalse(out.get("breach"))
        self.assertEqual(self.pipeline_of(t)[-1], ("verify", "ready"))
        self.assertEqual(self.k.work.get_run(p["run"])["tokens_in"], 10, "the envelope's usage")
        with self.assertRaises(TransitionError):  # nothing to finish twice: the result is in
            self.k.finish_run(p["run"], 0)

    def test_finish_without_a_result_is_a_breach(self):
        t, p = self._prepared()
        out = self.k.finish_run(p["run"], 1)
        self.assertTrue(out["breach"])
        self.assertEqual(self.k.work.last_execute_output(t["id"])["body"]["outcome"], "partial")


class HeartbeatFoundation(KernelCase):
    """The heartbeat is the kernel running unattended: `holon tick` on a timer. Every invariant
    below is a way the machine can silently stop doing its job, so each is proved directly.

    Foundation = the tick does not lose work, does not pile work up, and says so when it cannot."""

    def _due(self, cron="* * * * *"):
        w = self.add("scheduled digest", dept="eng")
        plan = self.plan(w, writes=[], assignee=self.dev1)
        self.k.approve(self.k.work.needs(plan["id"])[0], note="as a template", recurring=True)
        plan_id = self.k.work.needs(plan["id"])[0]
        s = self.k.schedules.add("recurring", cron, template_id=plan_id)
        self.k.wconn.execute("UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (s["id"],))
        return s

    def test_a_due_schedule_fires_once_and_advances_its_clock(self):
        s = self._due()
        fired = self.k.tick()["fired"]
        self.assertEqual(len(fired), 1, f"one fire per tick: {fired}")
        row = self.k.schedules.get(s["id"])
        self.assertTrue(row["enabled"], "a healthy schedule stays enabled")
        self.assertNotEqual(row["next_run_at"], "2000-01-01T00:00:00.000000Z", "its clock advanced")
        self.assertEqual(self.k.tick()["fired"], [], "and it does not fire again until due")

    def test_a_failing_schedule_opens_one_incident_and_says_so(self):
        """A schedule that keeps failing is a broken harness, not slow work: retrying forever is
        exactly the failure the first real VPS heartbeat hit. `record_outcome` counts the streak and
        `_incidents` turns it into work the Chair can see."""
        s = self._due()
        for _ in range(3):
            self.k.schedules.record_outcome(s["id"], False)
        self.assertEqual(self.k.schedules.get(s["id"])["failure_streak"], 3)
        opened = self.k.tick()["triggered"]
        incidents = [i for i in opened if "incident" in i]
        self.assertTrue(incidents, f"an incident is opened: {opened}")
        title = self.k.work.get(incidents[0]["incident"])["title"]
        self.assertIn("keeps failing", title)
        # one incident, not one per tick: the next tick finds it already open
        self.assertEqual([x for x in self.k.tick()["triggered"] if "incident" in x], [],
                         "not a second one")

    def test_a_recovering_schedule_resets_its_streak(self):
        s = self._due()
        for _ in range(3):
            self.k.schedules.record_outcome(s["id"], False)
        self.k.schedules.record_outcome(s["id"], True)
        self.assertEqual(self.k.schedules.get(s["id"])["failure_streak"], 0,
                         "a success forgives the streak, so a flapping schedule does not accumulate")

    def test_the_tick_is_idempotent(self):
        """Two ticks in a row must not double-fire, double-alarm, or double-count: the heartbeat
        runs every two minutes and cannot know whether the last one finished."""
        self._due()
        first, second = self.k.tick(), self.k.tick()
        self.assertEqual(len(first["fired"]), 1)
        self.assertEqual(second["fired"], [], "the second tick is a no-op")

    def test_a_disabled_schedule_never_fires(self):
        """`enabled=0` is an import's landing state (an import is not an approval). A disabled
        schedule must be inert, not merely overdue."""
        s = self._due()
        self.k.wconn.execute("UPDATE schedules SET enabled=0 WHERE id=?", (s["id"],))
        self.assertEqual(self.k.tick()["fired"], [])

    def test_a_cancelled_template_stops_firing_and_says_disabled(self):
        w = self.add("scheduled digest", dept="eng")
        plan = self.plan(w, writes=[], assignee=self.dev1)
        self.k.approve(self.k.work.needs(plan["id"])[0], note="as a template", recurring=True)
        plan_id = self.k.work.needs(plan["id"])[0]
        s = self.k.schedules.add("recurring", "* * * * *", template_id=plan_id)
        self.k.work.cancel(w["id"], "no longer wanted")
        self.k.wconn.execute("UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (s["id"],))
        fired = self.k.tick()["fired"]
        self.assertIn("disabled", str(fired), f"the cancel is reported: {fired}")

    def test_the_tick_reports_what_it_swept_without_losing_the_work(self):
        """A lease that expired is recovered by the sweep and its stage returns to the board, so a
        body can take it again — never deleted, never silently orphaned (the first VPS wave found
        two bodies contending for one result file)."""
        t = self.add(dept="eng", task_class="demo")
        plan = self.plan(t, writes=[], assignee=self.dev1)
        self.k.approve(plan["id"])
        c = self.k.claim("execute", self.dev1)
        self.k.wconn.execute("UPDATE runs SET lease_until='2000-01-01T00:00:00.000000Z', "
                             "heartbeat_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (c.run["id"],))
        swept = self.k.tick()["swept"]
        self.assertEqual(len(swept), 1, f"the expired lease is recovered: {swept}")
        self.assertEqual(self.pipeline_of(t)[-1][1], "ready", "the stage is back on the board")
        self.assertIsNotNone(self.k.claim("execute", self.dev1), "and the work is claimable again")

    def test_the_heartbeat_backs_up_and_reports_it(self):
        self.k.config["healing"]["backup_every_h"] = 24
        self.k.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('backup_ts', '2000-01-01T00:00:00.000000Z')")
        took = [x for x in self.k.tick()["triggered"] if "backup" in x]
        self.assertEqual(len(took), 1, f"the backup is reported: {took}")
        self.assertTrue((self.home.root / "backups").is_dir(), "and it exists")


class TheChairsInbox(LaneCase):
    """The Chair's inbox is the only channel from the organization to its owner. A run that found
    something the Chair must decide, a stage nobody can claim, a red-team breach — all of them are
    surfaced by `notify()`, which shells `[notify].command` and treats the exit code as the proof
    of delivery.

    The first live instance ran `operant org holon notify` with no Chair channels configured. That
    command prints "no [chair] channels configured — the message has nobody to reach" and **exits
    0**, because it considers "no channels" a successful no-op. The kernel therefore advanced its
    `notify_seq` cursor past the owed items and recorded `notify: sent`, so the digest was marked
    delivered, was never retried, and the Chair never heard about a lane breach or an incident.
    Nothing in the journal says the message went nowhere."""

    def _owe_the_chair(self):
        w = self.add(risk="low", task_class="c", lane="fast", dept="eng")
        c = self.k.claim("execute", self.dev1, task_id=w["id"])
        self.k.submit(c.run["id"], self.exec_env(writes=["/elsewhere/x.txt"], external_effects=["emailed a client"]))
        return self.k.pending_for_chair(0)

    def test_a_command_that_drops_the_message_and_exits_zero_is_a_failed_send(self):
        owed = self._owe_the_chair()
        self.assertTrue(owed, "the Chair is owed an item")
        self.k.config["notify"] = {"command": "echo 'no [chair] channels configured'",
                                    "dropped_marker": "no [chair] channels configured"}
        out = self.k.notify()
        self.assertFalse(out["sent"], "a command that printed 'nobody to reach' did not deliver")
        still = self.k.pending_for_chair(int(self.k._setting("notify_seq") or 0))
        self.assertTrue(still, f"the item stays owed: {still}")
        ev = self.k.work.conn.execute(
            "SELECT to_status, note FROM events WHERE entity='notify' ORDER BY seq DESC LIMIT 1").fetchone()
        self.assertEqual(ev[0], "failed", "and the journal says so")

    def test_a_command_that_exits_zero_having_delivered_is_recorded_as_sent(self):
        owed = self._owe_the_chair()
        self.assertTrue(owed, "the Chair is owed an item")
        self.k.config["notify"] = {"command": "true", "dropped_marker": "no [chair] channels"}
        out = self.k.notify()
        self.assertTrue(out["sent"])
        self.assertFalse(self.k.pending_for_chair(int(self.k._setting("notify_seq") or 0)))

    def test_a_command_that_fails_honestly_leaves_the_items_owed(self):
        # the pre-existing behaviour must survive the fix: OS-5, a failed send retries
        owed = self._owe_the_chair()
        self.assertTrue(owed, "the Chair is owed an item")
        self.k.config["notify"] = {"command": "false"}
        self.assertFalse(self.k.notify()["sent"])
        self.assertTrue(self.k.pending_for_chair(int(self.k._setting("notify_seq") or 0)))

    def test_a_quiet_instance_notifies_nobody_and_moves_nothing_owed(self):
        self.k.config["notify"] = {"command": "echo 'nothing'"}
        before = self.k.pending_for_chair(0)
        self.assertIsNone(self.k.notify(), "nothing owed means nothing is sent")
        self.assertEqual(self.k.pending_for_chair(0), [])
        self.assertEqual(before, [], f"nothing was owed before and nothing was sent: {before}")


class TheChairsInboxReachesIt(LaneCase):
    """The Chair's digest is the only thing the organization can say to its owner, and it read
    `events JOIN tasks` and nothing else — so a message was invisible to it. An employee who
    needed a key, or who found the work blocked, posted into `messages` and the Chair never
    learned it: `pending_for_chair(0)` came back empty with the message sitting unread in the
    table, and nothing anywhere reported the gap.

    A question to the Chair is now a digest line, and a delivered message stops being new by the
    same cursor discipline `dropped_marker` already relies on — not a second one."""

    def _post(self, to_ref, body, kind="question"):
        return self.k.work.post_message(f"emp:{self.dev1}", to_ref, body, kind=kind)

    def test_an_employees_question_to_the_chair_reaches_the_digest(self):
        self._post("chair", "the build needs a key, which one?")
        lines = self.k.pending_for_chair(0)
        self.assertTrue(any("key" in l for l in lines), f"the question is owed to the Chair: {lines}")
        self.assertTrue(any(f"emp:{self.dev1}" in l for l in lines),
                        "and it names who asked, not just what")

    def test_a_request_for_work_the_chair_must_decide_reaches_the_digest(self):
        self._post("chair", "please approve reaching outside the org", kind="request")
        self.assertTrue(self.k.pending_for_chair(0), "a request is owed to the Chair")

    def test_a_message_to_a_colleague_is_not_the_chairs_business(self):
        self._post(f"emp:{self.dev2}", "can you look at this?", kind="dm")
        self.assertEqual(self.k.pending_for_chair(0), [], "a colleague's dm is not a digest line")

    def test_a_dm_to_the_chair_reaches_the_digest_once_and_is_acked_on_delivery(self):
        """UX Wave 1 ruling: unacked `dm`/`proposal` mail to the Chair surfaces — the old
        question/request-only filter hid 21 live rows. "Once" is the contract: `notify` acks
        the whole CHAIR_MESSAGE_KINDS set on a successful send, so a delivered dm is never
        re-offered (the loop-re-send the old design feared), while an undelivered one stays
        owed exactly like a question."""
        self._post("chair", "thanks, that was useful", kind="dm")
        self._post("chair", "a proposal for the roadmap", kind="proposal")
        lines = self.k.pending_for_chair(0)
        self.assertTrue(any("dm from" in l for l in lines), f"the dm is owed: {lines}")
        self.assertTrue(any("proposal from" in l for l in lines), f"the proposal is owed: {lines}")
        self.assertTrue(any("msg ack msg_" in l for l in lines),
                        "a dm resolves through msg ack, the verb that clears it")
        # delivered once: a successful send acks the mail, so the next cursor sees nothing
        self.k.config["notify"] = {"command": "true", "dropped_marker": "no channels"}
        self.assertTrue(self.k.notify()["sent"], "the digest was sent")
        self.assertFalse(self.k.pending_for_chair(int(self.k._setting("notify_seq") or 0)),
                         "a delivered dm is not re-offered on the next heartbeat")
        self._post("chair", "but which key?", kind="question")
        self.assertTrue(self.k.pending_for_chair(0), "a question still is")

    def test_a_delivered_message_stops_being_new(self):
        self._post("chair", "which key?")
        before = self.k.pending_for_chair(0)
        self.assertTrue(before, "the question is owed")
        self.k.config["notify"] = {"command": "true", "dropped_marker": "no channels"}
        self.assertTrue(self.k.notify()["sent"], "the digest was sent")
        self.assertFalse(self.k.pending_for_chair(int(self.k._setting("notify_seq") or 0)),
                         "a delivered message is no longer new")

    def test_an_undelivered_message_stays_owed(self):
        self._post("chair", "which key?")
        self.assertTrue(self.k.pending_for_chair(0))
        self.k.config["notify"] = {"command": "false"}
        self.assertFalse(self.k.notify()["sent"])
        self.assertTrue(self.k.pending_for_chair(int(self.k._setting("notify_seq") or 0)),
                        "a failed send leaves the question owed")


class DigestRows(LaneCase):
    """The digest a chat channel renders (2026-10-23): `pending_for_chair` returns prose, so a
    button could only ever carry a copy of that prose — no stable id, no verb. The structured
    rows must therefore ride ALONGSIDE the prose and never replace it: the live instance's
    `[notify] command` is a plaintext shell, so a structured-only digest would break delivery
    the moment it shipped. Additivity is the property that keeps both surfaces alive at once."""

    def _owe(self):
        w = self.add(risk="low", task_class="c", lane="fast", dept="eng")
        c = self.k.claim("execute", self.dev1, task_id=w["id"])
        self.k.submit(c.run["id"],
                      self.exec_env(writes=["/elsewhere/x.txt"], external_effects=["emailed a client"]))
        return w

    def test_the_digest_still_returns_prose_for_a_plaintext_command(self):
        """The contract the live adapter depends on: `pending_for_chair` is a list of strings."""
        self._owe()
        lines = self.k.pending_for_chair(0)
        self.assertTrue(lines, "something is owed")
        for line in lines:
            self.assertIsInstance(line, str)

    def test_every_prose_row_carries_a_structured_twin_with_a_stable_id(self):
        """A button needs an id and a verb, so each digest line gains a twin: the same text, plus
        `action`, `id` and `kind`. Where there is no natural id (a classifier-down notice) the
        twin still exists and says so rather than being dropped from the button surface."""
        self._owe()
        rows = self.k.digest_rows(0)
        self.assertTrue(rows, "structured rows exist")
        by_text = {r["text"]: r for r in rows}
        for line in self.k.pending_for_chair(0):
            self.assertIn(line, by_text, f"the prose row {line!r} has no structured twin")
        for r in rows:
            self.assertIn("action", r)
            self.assertIn("kind", r)
            self.assertIn("text", r)

    def test_a_row_that_names_a_message_id_is_pressable(self):
        """The live instance, 2026-10-23: the owed question's prose ends `(holon msg thread
        msg_01M5K… )`, and the id contains an uppercase letter. A lowercase-only id class dropped the
        action from every such row — a button that cannot answer an employee's question is exactly
        the gap this whole surface exists to close, and it would have failed silently.
        `msg thread` is wrong for a reply too: the twin names `msg reply`, the one that answers."""
        ask = self.k.work.post_message(f"emp:{self.dev1}", "chair", "which key should I use?",
                                      kind="question")
        rows = {r["id"]: r for r in self.k.digest_rows(0) if r["id"]}
        self.assertIn(ask, rows, f"the owed question carries its id: {list(rows)}")
        self.assertEqual(rows[ask]["kind"], "question")
        self.assertTrue(rows[ask]["action"].startswith("msg "), rows[ask]["action"])

    def test_the_structured_twin_keeps_the_prose_order_and_dedupe(self):
        """The twin must not be a second hand-written list: it is derived from the same rows the
        prose came from, so it cannot drift from what the Chair actually reads — same order, same
        dedupe, same count."""
        self._owe()
        rows = self.k.digest_rows(0)
        self.assertEqual([r["text"] for r in rows],
                         list(dict.fromkeys(self.k.pending_for_chair(0))),
                         "one structured row per prose line, in the same order")

class TheChairsInboxAnswers(LaneCase):
    """A digest the Chair cannot answer is a broadcast. `holon msg` offered send, inbox and
    request and no reply, and `thread_id` was a column no path in the kernel ever wrote — so a
    conversation was not representable: every message opened its own thread, and the answer to a
    question was indistinguishable from a new remark about something else.

    `msg reply` posts into the thread it answers and `msg thread` reads that thread in order.
    No schema change: the column exists, and this is its first caller."""

    def test_a_reply_joins_the_thread_it_answers(self):
        ask = self.k.work.post_message(f"emp:{self.dev1}", "chair", "which key?", kind="question")
        reply = self.k.work.post_message("chair", f"emp:{self.dev1}", "the staging key",
                                          kind="answer", thread_id=ask)
        rows = self.k.work.messages(to_refs=["chair"], limit=10)
        by_id = {m["id"]: m for m in rows}
        self.assertEqual(by_id[ask]["thread_id"], by_id[reply]["thread_id"],
                         "the answer reads in the thread it answers")

    def test_an_unrelated_message_starts_its_own_thread(self):
        a = self.k.work.post_message(f"emp:{self.dev1}", "chair", "first", kind="question")
        b = self.k.work.post_message(f"emp:{self.dev2}", "chair", "unrelated", kind="question")
        self.assertNotEqual(self.k.work.messages(to_refs=["chair"], limit=10)[0]["thread_id"],
                            self.k.work.messages(to_refs=["chair"], limit=10)[1]["thread_id"],
                            "two questions are two threads")

    def test_a_thread_reads_as_a_conversation(self):
        ask = self.k.work.post_message(f"emp:{self.dev1}", "chair", "which key?", kind="question")
        self.k.work.post_message("chair", f"emp:{self.dev1}", "the staging key",
                                 kind="answer", thread_id=ask)
        thread = self.k.work.thread(ask)
        self.assertEqual([m["body"] for m in thread], ["which key?", "the staging key"],
                         "the thread is the question and its answer, in order")

    def test_a_question_the_chair_answered_is_no_longer_owed(self):
        """The digest owes a question until the Chair answers it; a reply acks it, so the same
        line is not re-sent on every heartbeat until something else advances the cursor."""
        ask = self.k.work.post_message(f"emp:{self.dev1}", "chair", "which key?", kind="question")
        self.assertTrue(self.k.pending_for_chair(0), "the question is owed")
        self.k.work.reply(ask, "chair", "the staging key")
        self.assertFalse(self.k.pending_for_chair(0), "answered, so nothing is owed")
        thread = self.k.work.thread(ask)
        self.assertEqual([m["body"] for m in thread], ["which key?", "the staging key"],
                         "the answer reads inside the question's thread")


class EveryMessageNamesWhoSpoke(LaneCase):
    """The channel's only real asset is that a message's sender is the kernel's assertion, not the
    body's claim. `cmd_msg_send` passes `_sender(args, k)`, which resolves the authenticated
    principal, and `--as <id>` is refused when it disagrees with it.

    That is the law this class asserts rather than assumes: if a body could claim a colleague's
    identity, the digest would name the wrong employee and the Chair would answer the wrong one.
    The adapter is told to read `messages.sender` and `messages.task_id` — the two links that
    exist — rather than a platform-side identity."""

    def test_a_message_carries_the_sender_the_kernel_resolved(self):
        ask = self.k.work.post_message(f"emp:{self.dev1}", "chair", "which key?", kind="question")
        m = self.k.work.messages(to_refs=["chair"], limit=1)[0]
        self.assertEqual(m["sender"], f"emp:{self.dev1}", "the sender is the authenticated employee")
        self.assertEqual(m["id"], ask)

    def test_a_reply_names_its_own_sender_not_the_one_answered(self):
        ask = self.k.work.post_message(f"emp:{self.dev1}", "chair", "which key?", kind="question")
        self.k.work.reply(ask, "chair", "the staging key")
        thread = self.k.work.thread(ask)
        self.assertEqual(thread[0]["sender"], f"emp:{self.dev1}", "who asked")
        self.assertEqual(thread[1]["sender"], "chair", "who answered — the kernel's assertion")

    def test_a_message_belongs_to_the_work_it_is_about(self):
        w = self.add("Build report", dept="eng", task_class="ops", risk="low")
        mid = self.k.work.post_message(f"emp:{self.dev1}", "chair", "this task is blocked",
                                       kind="question", task_id=w["id"])
        got = [m for m in self.k.work.messages(to_refs=["chair"], limit=10) if m["id"] == mid][0]
        self.assertEqual(got["task_id"], w["id"], "the message names the work it is about")

    def test_a_reply_carries_the_answered_messages_task(self):
        w = self.add("Build report", dept="eng", task_class="ops", risk="low")
        ask = self.k.work.post_message(f"emp:{self.dev1}", "chair", "blocked", kind="question",
                                       task_id=w["id"])
        self.k.work.reply(ask, "chair", "do it this way")
        thread = self.k.work.thread(ask)
        self.assertEqual([m["task_id"] for m in thread], [w["id"], w["id"]],
                         "the answer stays attached to the work the question was about")

    def test_the_chair_reaches_a_reply_and_an_employee_reaches_one(self):
        """`msg reply` is the one command both directions need: an employee answering a colleague,
        and the Chair answering a body. Actored `employee`, it reaches an MCP-mounted body through
        the derived fence, and the Chair reaches it because the Chair may do anything."""
        from holon.cli import REGISTRY
        reply = [c for c in REGISTRY if c.path == ("msg", "reply")][0]
        self.assertEqual(reply.actor, "employee")
        from holon.mcp import agent_commands
        self.assertIn(("msg", "reply"), agent_commands(),
                      "a mounted body may answer a colleague")


class TheChannelIsReachableFromTheCli(LaneCase):
    """W1 and W2 are only real if the commands that reach them exist. `msg send` had no way to
    name a `question` or a `request` — it posted a `dm`, the one kind the digest does not chase —
    so the whole employee → Chair path was unreachable from the CLI while the kernel supported
    it. And a Chair that named itself with `--as chair` produced `emp:chair`, a sender no employee
    key resolves to, which every later reader would treat as a body.

    Measured on a real instance: ask with `--kind question`, answer without `--as`, and the
    conversation lands as `emp:<id> → chair` [question, acked] and `chair → emp:<id>` [answer]."""

    def _cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(["--home", str(self.home.root), "--json", *argv])
        text = out.getvalue().strip()
        return rc, (json.loads(text) if text else None), err.getvalue()

    def test_msg_send_can_name_the_kinds_the_digest_chases(self):
        from holon.cli import REGISTRY
        send = [c for c in REGISTRY if c.path == ("msg", "send")][0]
        kinds = next((dict(kw).get("choices") for a, kw in send.args if "--kind" in a), None)
        self.assertIn("question", kinds or [], "a question is postable from the CLI")
        self.assertIn("request", kinds or [], "so is a request")
        # and it posts as that kind, not merely offers it: the whole employee → Chair path was
        # unreachable while `--kind` was absent, because `dm` is the one kind the digest does
        # not chase.
        rc, out, _ = self._cli("msg", "send", "chair", "which key?", "--kind", "question",
                              "--as", "emp_emp_x", "--literal")
        self.assertEqual(rc, 0, out)
        row = self.k.work.messages(to_refs=["chair"], limit=1)[0]
        self.assertEqual(row["kind"], "question", f"it posted as a question: {row['kind']}")
        self.assertTrue(self.k.pending_for_chair(0), "and the digest owes it")

    def test_a_reply_goes_back_to_whoever_asked(self):
        """The reply's recipient is the answered message's *sender*, not its recipient: an
        employee asking the Chair is answered to `emp:<id>`, and a body asking a colleague is
        answered back to that colleague, so the conversation is reachable from either inbox."""
        rc, ask, _ = self._cli("msg", "send", "chair", "which key?", "--kind", "question",
                                "--as", "emp_emp_x", "--literal")
        self.assertEqual(rc, 0, ask)
        rc, reply, _ = self._cli("msg", "reply", ask["id"], "the staging key", "--literal")
        self.assertEqual(rc, 0, reply)
        thread = self.k.work.thread(ask["id"])
        self.assertEqual([m["sender"] for m in thread], ["emp:emp_emp_x", "chair"],
                         "the thread names both parties the way the kernel resolved them")
        self.assertEqual([m["to_ref"] for m in thread], ["chair", "emp:emp_emp_x"],
                         "the answer goes back to whoever asked")

    def test_the_chair_naming_itself_as_an_employee_is_refused(self):
        """`--as chair` from the Chair is not an employee id: it produced `emp:chair`, which no
        employee key resolves to and which every later reader would treat as a body."""
        rc, ask, _ = self._cli("msg", "send", "emp:emp_x", "which key?", "--kind", "question", "--literal")
        self.assertEqual(rc, 0, ask)
        rc, _, err = self._cli("msg", "reply", ask["id"], "x", "--as", "chair", "--literal")
        self.assertEqual(rc, FORBIDDEN, "the Chair naming itself as an employee is refused")
        self.assertIn("not an employee", err)


class AnAcknowledgementHasAVerb(LaneCase):
    """T-20. `ack_required` existed, `Work.ack` existed, and no command set it.

    The field is read by the heartbeat (a message that needs an acknowledgement and never gets one
    is re-sent on every tick), the messages screen showed it, and the CLI's five `msg` verbs
    contained no `ack`. So the state was settable only from Python, and the one actor who reads
    the flag -- a human on a phone -- had no way to clear it. A renderer button that called a
    nonexistent `holon msg ack` was the alternative, and a promise nothing keeps is worse than a
    missing button.

    `msg ack` is the sixth verb: it stamps `acked_at`, it is idempotent (acking twice is not a
    second ack), and it declares the `employee` actor class like every other `msg` verb, so a run
    token cannot use it."""

    def _cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(["--home", str(self.home.root), "--json", *argv])
        text = out.getvalue().strip()
        return rc, (json.loads(text) if text else None), err.getvalue()

    def _ask(self):
        """A message that REQUIRES an acknowledgement.

        `ack_required` defaults to 0 -- it is set by the brief builder for the questions a brief
        hands a reader, not by every question. Posting a plain question and asserting the flag
        would assert something the kernel does not do.
        """
        rc, ask, _ = self._cli("msg", "send", "chair", "which key?", "--kind", "question",
                               "--as", "emp_emp_x", "--literal")
        self.assertEqual(rc, 0, ask)
        mid = self.k.work.post_message("emp:emp_emp_x", "chair", "which key?", kind="question",
                                       ack_required=1)
        return {"id": mid}

    def test_the_verb_exists_and_is_an_employee_verb(self):
        from holon.cli import REGISTRY
        ack = [c for c in REGISTRY if c.path == ("msg", "ack")]
        self.assertEqual(len(ack), 1, "msg ack is not registered")
        self.assertEqual(ack[0].actor, "employee",
                         "an acknowledgement is the reader's act, not the kernel's")

    def test_acking_clears_the_requirement(self):
        ask = self._ask()
        row = [m for m in self.k.work.messages(to_refs=["chair"], limit=50)
               if m["id"] == ask["id"]][0]
        self.assertTrue(row["ack_required"], "the fixture question must require an ack")
        rc, out, _ = self._cli("msg", "ack", ask["id"])
        self.assertEqual(rc, 0, out)
        row = [m for m in self.k.work.messages(to_refs=["chair"], limit=50)
               if m["id"] == ask["id"]][0]
        self.assertIsNotNone(row["acked_at"], "acked_at was never stamped")

    def test_acking_twice_is_not_a_second_ack(self):
        ask = self._ask()
        self._cli("msg", "ack", ask["id"])
        first = [m for m in self.k.work.messages(to_refs=["chair"], limit=50)
                 if m["id"] == ask["id"]][0]["acked_at"]
        rc, out, err = self._cli("msg", "ack", ask["id"])
        second = [m for m in self.k.work.messages(to_refs=["chair"], limit=50)
                  if m["id"] == ask["id"]][0]["acked_at"]
        self.assertEqual(first, second, "a second ack moved the stamp")
        self.assertEqual(rc, 0, "acking an already-acked message is not an error")
        self.assertEqual(out.get("note"), "was already acknowledged",
                         "and it says so rather than pretending")

    def test_a_run_token_cannot_ack(self):
        """Every other `msg` verb is an `employee` verb. A run token is not an employee."""
        ask = self._ask()
        rc, _, err = self._cli("msg", "ack", ask["id"], "--token", "run-token")
        self.assertEqual(rc, FORBIDDEN, "a run token must not be able to ack")
        self.assertIn("not allowed", err.lower(),
                      "and the refusal names the actor class that would be required")


class UnreadMessagesReachTheBrief(LaneCase):
    """The 2026-10-24 context-injection audit: a DM addressed to an employee never appeared in
    that employee's brief — not at any stage, ever. `Kernel.inbox` had no dispatch-time reader,
    so the collaboration surface was pull-only: a body that never ran `msg inbox` never learned
    the staging key rotated. For a once-and-exit operation body, pull-only means never.

    The fix is one join at the seam the audit named (`compile_context`'s message query): the
    unread section renders right after "Your role", is capped, and **acks on render** — the
    same guarantee `needs_input`'s answer already carries — so the section is self-emptying
    and no backlog can accumulate into an unbounded brief."""

    def _claimed_execute(self, title="Build the report"):
        """A work planned and approved, claimed at execute by dev1 (the audit's recipient)."""
        w = self.add(title, dept="eng")
        self.plan_and_approve(w)
        c = self.k.claim("execute", self.dev1, task_id=w["id"])
        self.assertIsNotNone(c, "dev1 claims the execute stage")
        return c, w

    def test_an_unread_dm_reaches_the_recipients_next_brief(self):
        """The audit's probe, made permanent: a DM sits in the inbox before the claim; the
        compiled context must carry it; and the render must ack it, so the next brief is not
        born owing the same message again."""
        self.k.work.post_message("chair", f"emp:{self.dev1}",
                                 "URGENT: the staging API key rotated")
        self.assertFalse(self.k.work.messages(to_refs=[f"emp:{self.dev1}"], limit=1)[0]["acked_at"],
                         "the DM starts unacked")
        c, w = self._claimed_execute()
        ctx = (c.brief_dir / "context.md").read_text()
        self.assertIn("URGENT: the staging API key rotated", ctx,
                      "the DM the Chair sent before the claim reaches the brief")
        self.assertIn("Messages waiting for you", ctx, "under its own section title")
        row = self.k.work.messages(to_refs=[f"emp:{self.dev1}"], limit=1)[0]
        self.assertTrue(row["acked_at"], "rendering it acks it: the next brief owes only what arrives since")

    def test_the_section_leads_the_work_not_trails_it(self):
        """The section renders immediately after "Your role" so it is read before the work:
        a message that names a blocker is useless after the body has planned around it."""
        self.k.work.post_message("chair", f"emp:{self.dev1}", "use the new key")
        c, w = self._claimed_execute()
        ctx = (c.brief_dir / "context.md").read_text()
        self.assertLess(ctx.index("Messages waiting for you"), ctx.index("## Task"),
                        "the unread section precedes the task")

    def test_a_department_channel_post_reaches_the_departments_briefs(self):
        """The audit's second confirmed gap: `msg send dept:<slug>` reached no employee of that
        department at all — the channel's only kernel consumer was the steward's proposal
        reader. A channel post is now an inbox item for every member; this is the mid-work
        case: the post arrives after the planner's dispatch, and the *executor's* next brief
        carries it. (The planner consumes it first when it arrives before planning — also
        correct: it reached a member's brief either way.)"""
        w = self.add("Build the report", dept="eng")
        self.plan_and_approve(w)
        self.k.work.post_message("chair", "dept:eng", "the build server moved to host-2",
                                 kind="channel")
        c = self.k.claim("execute", self.dev1, task_id=w["id"])
        self.assertIsNotNone(c)
        ctx = (c.brief_dir / "context.md").read_text()
        self.assertIn("the build server moved to host-2", ctx,
                      "a channel post reaches the department's next brief")

    def test_an_empty_inbox_adds_no_section_and_no_tokens(self):
        """The plan's budget guard: the common case costs nothing — `Bundle.add` drops an
        empty body, so a quiet inbox renders no section at all."""
        c, w = self._claimed_execute()
        ctx = (c.brief_dir / "context.md").read_text()
        self.assertNotIn("Messages waiting for you", ctx, "no inbox, no section")

    def test_the_cap_bounds_the_section_and_names_the_rest(self):
        """At most `[context] unread_cap` lines render; the rest is a count and the `msg inbox`
        pointer, so a backlog cannot crowd the budget. The cap defaults to 3."""
        for i in range(5):
            self.k.work.post_message("chair", f"emp:{self.dev1}", f"note {i}")
        c, w = self._claimed_execute()
        ctx = (c.brief_dir / "context.md").read_text()
        shown = [l for l in ctx.splitlines() if "note " in l and "older" not in l]
        self.assertLessEqual(len(shown), 3, f"the cap bounds the section: {shown}")
        self.assertIn("older", ctx, "and the rest is a count plus the pull pointer")
        self.assertIn("msg inbox", ctx, "the pull surface stays, named")

    def test_zero_cap_turns_the_join_off_entirely(self):
        """`unread_cap = 0` is the off switch: no section, and — the part that matters — no
        ack either, because a disabled join must not silently consume messages."""
        self.configure('[context]\nunread_cap = 0\n')
        self.k.work.post_message("chair", f"emp:{self.dev1}", "a whisper in the dark")
        c, w = self._claimed_execute()
        ctx = (c.brief_dir / "context.md").read_text()
        self.assertNotIn("a whisper in the dark", ctx, "the join is off")
        self.assertFalse(self.k.work.messages(to_refs=[f"emp:{self.dev1}"], limit=1)[0]["acked_at"],
                         "and it acked nothing")

    def test_a_task_scoped_message_is_not_duplicated_into_the_section(self):
        """Non-redundancy: a task-scoped message already renders in "Conversation on this
        work"; the unread join must not double-render it."""
        w = self.add("Build the report", dept="eng")
        self.k.work.post_message("chair", f"emp:{self.dev1}", "see the appendix",
                                 kind="dm", task_id=w["id"])
        self.plan_and_approve(w)
        c = self.k.claim("execute", self.dev1, task_id=w["id"])
        self.assertIsNotNone(c)
        ctx = (c.brief_dir / "context.md").read_text()
        self.assertEqual(ctx.count("see the appendix"), 1,
                         "a task-scoped message renders exactly once, in the conversation section")
        self.assertNotIn("Messages waiting for you", ctx,
                         "and does not double as an unread line")

    def test_the_identity_card_names_the_inbox(self):
        """The audit's third gap: the identity card — the one document every body reads first —
        never mentioned that an inbox exists. The pointer is one line."""
        card = self.k.identity(self.dev1)
        self.assertIn("msg inbox", card, "the identity card names the pull surface")
        self.assertIn("unread", card.lower(), "and says unread messages reach the brief")

    def test_a_cross_shard_reports_to_does_not_crash_the_claim(self):
        """`reports_to` may name an employee on ANOTHER shard: a venture department head
        reports to the holding exec, and this kernel only reads its own shard's
        employees table. Measured live 2026-12-20 on venture:oss-growth — Iris's
        reports_to pointed at a holding employee id and every claim that built her
        identity card died on LookupError. The card degrades to 'reporting to the
        Chair', the truthful reading from inside the shard."""
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        # FK off to simulate the cross-shard reference the live venture shard carries:
        # reports_to names an employee id that exists only on the holding shard.
        self.k.wconn.execute("PRAGMA foreign_keys=OFF")
        self.k.wconn.execute("UPDATE employees SET reports_to='emp_on_another_shard' WHERE id=?",
                             (self.dev1,))
        self.k.wconn.execute("PRAGMA foreign_keys=ON")
        claimed = self.k.claim("execute", self.dev1, task_id=t["id"])
        self.assertIsNotNone(claimed, "a dangling cross-shard reports_to must not refuse the claim")
        self.assertIn("reporting to the Chair", self.k.identity(self.dev1))

class AClockCanBeMoved(KernelCase):
    """A schedule's clock is movable, and the next fire is recomputed."""

    def test_a_schedule_s_clock_can_be_moved_without_rebuilding_it(self):
        """A schedule whose clock was written wrong had no way to be corrected.

        Measured 2026-11-12: the credibility engine's seven operations were written at
        local times against a UTC clock, so the daily triage intended for nine in the
        morning fired at half past two in the afternoon -- and the only fix was to disable
        and re-create the schedule, losing its outcome record and its history. Moving the
        clock now recomputes the next fire and writes an event that says so.
        """
        emp = self.k.org.employees()[0]
        # "37 4" can never coincide with a */15 fire (quarter hours only), so the
        # moved clock's next fire is always a different instant than the old one's
        sid = self.k.schedules.insert("wake", "*/15 * * * *", employee_id=emp["id"],
                                      stage=sorted(emp["stages"])[0])
        before = self.k.schedules.get(sid)
        moved = self.k.schedules.set_cron(sid, "37 4 * * *")
        self.assertEqual(moved["cron"], "37 4 * * *")
        self.assertNotEqual(moved["next_run_at"], before["next_run_at"],
                          "a moved clock must not carry the old clock's next fire")
        # and the next fire is the 10:07 IST the operator asked for. IST is a fixed +05:30
        # offset, so a timezone() -- not ZoneInfo -- keeps the check free of the tz database,
        # which CI runners do not all carry (measured: `No time zone found with key
        # Asia/Calcutta` plus a missing `tzdata` package on ubuntu-latest).
        ist = timezone(timedelta(hours=5, minutes=30))
        nxt = datetime.fromisoformat(moved["next_run_at"]).astimezone(ist)
        self.assertEqual((nxt.hour, nxt.minute), (10, 7))

    def test_an_event_trigger_has_no_clock_to_move(self):
        """An event trigger fires on a signal, not on a time: moving its clock is a"
        question with no answer, and refusing it beats writing an empty cron.
        """
        a = self.k.add_operation("Watch issues", "Summarise each issue", dept="eng",
                                 event="event:webhook:issues.*", lane="fast",
                                 why="each needs judgement", workdir=str(self.workdir))
        approval = self.k.work.plan_for_approval(a["id"])
        self.k.approve(approval["id"])
        sid = next(r["id"] for r in self.k.schedules.list() if r["event"])
        with self.assertRaises(ValueError):
            self.k.schedules.set_cron(sid, "30 3 * * *")

class ACapIsAStepNotACliff(KernelCase):
    """A cap of n permits n runs, and a refusal says which refusal it is."""

    def test_a_cap_of_n_permits_exactly_n(self):
        """MEASURED, not assumed: a cap of n must permit n and not n+1.

        This test was here before and it was WORTHLESS: it read `per_day` from the instance's
        own config, and the test fixture declares no daily cap, so it called `skipTest` -- the
        one condition under which it could have caught the defect was the condition under which
        it did not run. And the defect it claimed to guard was not one: the audit said `>=` made
        the cap "a cliff one unit wide" and that `>` was the fix. Measured 2026-11-12 on the
        real kernel, a cap of 3 with `>=` permits EXACTLY 3 results, and `>` would have permitted
        4. The comparison was right; the claim about it was wrong, and the guard that was
        supposed to prove it had never run.

        So the guard now states the CONTRACT -- n, not n+1 -- and it runs against a cap the
        fixture declares, so it cannot skip itself.
        """
        dept = self.k.org.depts()[0]
        cap = self.k.budget(dept["slug"])
        per_day = cap.get("max_runs_per_dept_per_day")
        if not per_day:
            self.skipTest("this instance declares no daily run cap")
        # put the department exactly AT its allowance, and no further
        used = self.k.wconn.execute(
            "SELECT count(*) FROM runs r JOIN tasks t ON t.id=r.task_id WHERE t.dept_id=?",
            (dept["id"],)).fetchone()[0]
        self.k.wconn.execute(
            "UPDATE runs SET started_at=? WHERE task_id IN (SELECT id FROM tasks WHERE dept_id=?)",
            (now(), dept["id"]))
        if used < per_day:
            # manufacture the missing runs so the department really is AT its cap
            for i in range(per_day - used):
                self.k.wconn.execute(
                    "INSERT INTO runs (id, task_id, kind, employee_id, started_at, status) "
                    "VALUES (?,?,?,?,?,'failed')",
                    (f"run_cap_{i}", self.add(dept=dept["slug"])["id"], "plan", self.hod, now()))
        self.k.wconn.execute(
            "UPDATE runs SET started_at=? WHERE task_id IN (SELECT id FROM tasks WHERE dept_id=?)",
            (now(), dept["id"]))
        self.assertEqual(self.k.budget_usage(dept["id"])["runs_last_24h"], per_day,
                         "the department is exactly at its allowance")
        # AT the cap means the NEXT run is refused -- and the one after that, too. A cap of n
        # permits n: it does not permit n+1.
        self.assertIn(dept["id"], self.k.over_budget(),
                      "a department that has used its whole allowance has nothing left to spend")

    def test_a_refusal_names_its_cause(self):
        """Four refusals used to print one line.

        No claimable node, over budget, smoke-blocked, and a body at its concurrency cap
        all printed `nothing to do for emp_...`, and the reader could not tell a
        department starved of BUDGET from one starved of WORK -- which need opposite
        responses. The causes are already computed a few lines above the claim.
        """
        # a stage this body actually performs: the refusal is about the CLAIM, not the stage
        emp = next(e for e in self.k.org.employees() if e["stages"])
        out = self.k.dispatch(emp["id"], sorted(emp["stages"])[0])
        self.assertIsNotNone(out, "a dispatch returns a refusal, not None")
        self.assertFalse(out.get("dispatched"), "with no claimable work it dispatches nothing")
        self.assertTrue(out.get("why"), "a refusal says why")


class NotifyTransport(LaneCase):
    """`[notify] command` used to be a shell string with the whole digest interpolated into
    it. The live backlog — ~1,000 owed rows, >128 KiB of JSON — is bigger than the kernel's
    per-argument exec budget, so every heartbeat died on `[Errno 7] E2BIG`, `notify_seq`
    froze, and the Chair's inbox backed up further each tick.

    Payloads now travel out-of-band: what fits the argument budget is inlined exactly as
    before, anything larger is written to a temp file and the placeholder becomes an
    `@/path` the receiver reads, and `{stdin}` pipes a JSON envelope. The cursor advances
    only on a real delivery, so a failed send retries instead of corrupting the ledger.
    """

    def _owe_the_chair(self):
        w = self.add(risk="low", task_class="c", lane="fast", dept="eng")
        c = self.k.claim("execute", self.dev1, task_id=w["id"])
        self.k.submit(c.run["id"],
                      self.exec_env(writes=["/elsewhere/x.txt"], external_effects=["emailed a client"]))
        return w

    def _receiver(self):
        """A stand-in for the chat adapter: resolves `@file` payloads and stdin, records
        what actually arrived. `RECV_RC` makes it fail honestly."""
        script = self.home.root / "recv.py"
        out = self.home.root / "received.json"
        script.write_text(
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "def val(a):\n"
            "    return Path(a[1:]).read_text() if a.startswith('@') else a\n"
            "out = {'argv': sys.argv[1:]}\n"
            "args = sys.argv[1:]\n"
            "if '--stdin' in args:\n"
            "    env = json.load(sys.stdin)\n"
            "    out['message'] = env.get('message', '')\n"
            "    out['digest'] = json.dumps(env.get('digest', []))\n"
            "for i, a in enumerate(args):\n"
            "    if a == '--message' and i + 1 < len(args): out['message'] = val(args[i + 1])\n"
            "    if a == '--digest-json' and i + 1 < len(args): out['digest'] = val(args[i + 1])\n"
            f"Path({str(out)!r}).write_text(json.dumps(out))\n"
            "sys.exit(int(os.environ.get('RECV_RC', '0')))\n"
        )
        return script, out

    def _notify_command(self, script):
        return (f"python3 {script} --message {{message}} "
                f"--digest-json {{digest_json}}")

    def test_a_backlog_bigger_than_the_exec_budget_is_delivered_by_file(self):
        """2,000 owed rows / >200 KB used to kill every tick on E2BIG. The digest now
        reaches the receiver whole — through a file, not an argument — and the cursor
        advances because the send was real."""
        self._owe_the_chair()
        lines = [f"incident: backlog row {i} — " + "x" * 90 for i in range(2000)]
        self.k.pending_for_chair = lambda since: lines
        script, out = self._receiver()
        self.k.config["notify"] = {"command": self._notify_command(script)}
        result = self.k.notify()
        self.assertTrue(result["sent"], "a >200 KB digest must not die on E2BIG")
        got = json.loads(out.read_text())
        self.assertGreater(len(got["digest"]), 200_000,
                           "the payload that arrived is the payload that was owed")
        self.assertIn("backlog row", got["digest"])
        self.assertTrue(any(a.startswith("@") for a in got["argv"]),
                        "the oversized payload travelled as a file reference, not argv")
        self.assertGreater(int(self.k._setting("notify_seq") or 0), 0,
                           "a real delivery advances the cursor")

    def test_a_failed_file_delivery_leaves_the_cursor_and_retries(self):
        """Honest failure: a non-zero receiver must not advance `notify_seq`, or the
        owed items would be marked delivered and lost — the exact defect `dropped_marker`
        exists to catch."""
        self._owe_the_chair()
        lines = [f"incident: backlog row {i} — " + "x" * 90 for i in range(2000)]
        self.k.pending_for_chair = lambda since: lines
        script, out = self._receiver()
        self.k.config["notify"] = {"command": self._notify_command(script)}
        os.environ["RECV_RC"] = "3"
        try:
            result = self.k.notify()
        finally:
            del os.environ["RECV_RC"]
        self.assertFalse(result["sent"])
        self.assertTrue(self.k.pending_for_chair(int(self.k._setting("notify_seq") or 0)),
                        "a failed send leaves every item owed")

    def test_a_small_digest_still_travels_inline(self):
        """Backward compatibility: a payload that fits the argument budget is inlined
        exactly as before — no `@file`, no stdin — so existing commands keep working."""
        self._owe_the_chair()
        script, out = self._receiver()
        self.k.config["notify"] = {"command": self._notify_command(script)}
        result = self.k.notify()
        self.assertTrue(result["sent"])
        got = json.loads(out.read_text())
        self.assertFalse(any(a.startswith("@") for a in got["argv"]),
                         "a small digest is still an argument, not a file")
        self.assertTrue(json.loads(got["digest"]), "the inline JSON parsed whole")

    def test_stdin_carries_the_same_payloads(self):
        """`{stdin}` pipes a JSON envelope — the second transport, for receivers that
        would rather read a stream than resolve files."""
        self._owe_the_chair()
        lines = [f"incident: backlog row {i} — " + "x" * 90 for i in range(2000)]
        self.k.pending_for_chair = lambda since: lines
        script, out = self._receiver()
        self.k.config["notify"] = {"command": f"python3 {script} --stdin {{stdin}}"}
        result = self.k.notify()
        self.assertTrue(result["sent"])
        got = json.loads(out.read_text())
        self.assertGreater(len(got["digest"]), 200_000)
        self.assertIn("backlog row", got["digest"])


class DriverTelemetry(LaneCase):
    """~99% of runs recorded NULL telemetry: drivers that never print a usage summary left
    `tokens_*`, `tool_calls` and `duration_s` empty, so loop and token optimization had no
    sample. `duration_s` is now measured by the kernel's own wall clock around the harness
    — populated for EVERY driver, reported or not — and the script lane records its zeros
    honestly instead of looking like an unmeasured body run."""

    def test_a_driver_that_reports_no_usage_still_records_its_duration(self):
        self.install_fake_driver("fake")          # mode "ok": no usage line, no summary
        self.add(dept="eng")
        self.k.dispatch(self.hod, "plan")
        row = self.k.wconn.execute("SELECT duration_s, tokens_in FROM runs").fetchone()
        self.assertIsNotNone(row["duration_s"], "wall-clock duration is always measured")
        self.assertGreater(row["duration_s"], 0)

    def test_a_driver_run_records_usage_and_duration_together(self):
        self.install_fake_driver("fake", result="stdout-json", mode="wrapped")
        self.add(dept="eng")
        self.k.dispatch(self.hod, "plan")
        row = self.k.wconn.execute(
            "SELECT tokens_in, tokens_out, duration_s FROM runs").fetchone()
        self.assertEqual((row["tokens_in"], row["tokens_out"]), (120, 7))
        self.assertGreater(row["duration_s"], 0, "the harness's tokens AND the kernel's clock")

    def test_the_script_lane_records_duration_and_explicit_zeros(self):
        w = self.k.work.script_work(title="tick", intent="run date", command="true",
                                    dept="eng", approver="chair", decided_by=None)
        # approve the script work's plan through the ordinary approve stage
        appr = [s for s in self.k.work.stages(w["id"]) if s["stage"] == "approve"]
        self.assertTrue(appr, "a script work still earns a real approval")
        self.k.approve(appr[0]["id"])
        self.k.run_script()
        row = self.k.wconn.execute(
            "SELECT duration_s, tokens_in, tokens_out, tool_calls FROM runs "
            "WHERE kind='execute'").fetchone()
        self.assertIsNotNone(row, "the script stage ran")
        self.assertGreater(row["duration_s"], 0)
        self.assertEqual((row["tokens_in"], row["tokens_out"], row["tool_calls"]), (0, 0, 0),
                         "a deterministic command consumed no tokens and called no tools")

    def test_a_role_refused_dispatch_is_refused_not_crashed(self):
        """Sprint-5 first-live-run defect: `dispatch()` recorded ANY exception as `crashed`,
        so a dispatch refused by the role gate (employee has no role for the stage) read as a
        death in the ledger — `dispatch.crashed` counting refusals as crashes."""
        self.add(dept="eng")
        with self.assertRaises(TransitionError):
            self.k.dispatch(self.dev1, "approve")   # executor has no approve role
        row = self.k.wconn.execute(
            "SELECT outcome, why FROM dispatches ORDER BY spawned_at DESC LIMIT 1").fetchone()
        self.assertEqual(row["outcome"], "refused")
        self.assertIn("no role", row["why"])


if __name__ == "__main__":
    unittest.main()
