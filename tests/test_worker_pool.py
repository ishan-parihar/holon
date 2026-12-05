"""Phase 3 Task 2: the bounded subprocess worker pool (20-50 concurrent workers).

Zero-mock, real processes and a real SQLite WAL throughout:

    25 concurrent workers   a 25-wide pool runs 25 real bodies in parallel (wall-clock
                            ~one body, not 25x), each in its own process group.
    hung-worker containment  a body that hangs is `killpg`ed on its own timeout; the
                            pool and a sibling job survive, the exit is captured.
    per-dept fairness        a per-department semaphore caps one department's
                            concurrency below the global bound.
    WAL contention          20 workers each write the real work.db under WAL; none
                            starves, none is lost.
    real prepared dispatch   one real `Kernel.prepare_dispatch` body runs through the
                            pool and `finish_run`, the run succeeding with its
                            skill/capability instrumentation intact.
"""

import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from holon.execution import supervisor as S


def _py(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def _prepared(command, *, cwd=None, env=None, timeout_s=10, run="r", result_path=None):
    return {"run": run, "command": command, "cwd": cwd, "env": env or dict(os.environ),
            "timeout_s": timeout_s, "result_path": result_path}


class Concurrency(unittest.TestCase):
    def test_twenty_five_workers_run_in_parallel(self):
        d = Path(tempfile.mkdtemp())
        pool = S.WorkerPool(max_workers=25)
        # each body writes a file and sleeps 0.3s: 25 in a 25-wide pool finish in ~0.3s
        bodies = [_prepared(_py(f"import time; open({str(d / f'w{i}')!r},'w').write('x'); time.sleep(0.3)"),
                            run=f"r{i}") for i in range(25)]
        start = time.monotonic()
        futs = [pool.submit(b) for b in bodies]
        outcomes = [f.result(timeout=10) for f in futs]
        elapsed = time.monotonic() - start
        pool.shutdown()
        self.assertEqual(len(outcomes), 25)
        self.assertTrue(all(o.exit_code == 0 for o in outcomes), outcomes)
        # parallel, not serial: 25 * 0.3s serial would be 7.5s; a 25-wide pool is ~0.3-1.5s
        self.assertLess(elapsed, 4.0, f"25 bodies took {elapsed:.1f}s -- not running in parallel")
        self.assertEqual(len(list(d.glob("w*"))), 25, "every body must have run")

    def test_a_hung_worker_is_killpged_and_the_pool_survives(self):
        d = Path(tempfile.mkdtemp())
        pool = S.WorkerPool(max_workers=4)
        hung = pool.submit(_prepared(_py("import time; time.sleep(300)"), timeout_s=1, run="hung"))
        ok = pool.submit(_prepared(_py(f"open({str(d / 'ok')!r},'w').write('done')"), run="ok"))
        ho = hung.result(timeout=10)
        oo = ok.result(timeout=10)
        # the pool is still usable after a killpg
        after = pool.submit(_prepared(_py("pass"), run="after")).result(timeout=10)
        pool.shutdown()
        self.assertTrue(ho.timed_out, "a hanging body must be timed out")
        self.assertNotEqual(ho.exit_code, 0)
        self.assertEqual(oo.exit_code, 0, "a sibling job must be unaffected")
        self.assertTrue((d / "ok").exists())
        self.assertEqual(after.exit_code, 0, "the pool must accept new work after a killpg")

    def test_per_dept_fairness_caps_one_department(self):
        pool = S.WorkerPool(max_workers=10, per_dept_fairness=2)
        # 6 bodies of dept "a", each 0.3s. With fairness=2 they run 2-at-a-time -> 3
        # waves -> ~0.9s; without the cap (10-wide) all 6 run at once -> ~0.3s.
        start = time.monotonic()
        futs = [pool.submit(_prepared(_py("import time; time.sleep(0.3)"), run=f"a{i}"), dept="a")
                for i in range(6)]
        for f in futs:
            self.assertEqual(f.result(timeout=10).exit_code, 0)
        elapsed = time.monotonic() - start
        pool.shutdown()
        self.assertGreaterEqual(elapsed, 0.7,
                                f"6x0.3s at fairness=2 should take ~0.9s, took {elapsed:.2f}s -- the cap did not bind")


class WalContention(unittest.TestCase):
    def test_twenty_workers_write_the_real_work_db_under_wal(self):
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        home = Home(Path(tempfile.mkdtemp()))
        k = Kernel(home, actor="chair", readonly=False)
        db = str(home.work_db)
        k.close()
        # 20 workers each open the WAL db and insert a row; none starves, none is lost
        pool = S.WorkerPool(max_workers=20)
        ins = _py(
            "import sqlite3,sys\n"
            f"db={db!r}\n"
            "c=sqlite3.connect(db,timeout=30)\n"
            "c.execute('PRAGMA journal_mode=WAL')\n"
            "c.execute('CREATE TABLE IF NOT EXISTS pool_probe (i INTEGER)')\n"
            "c.execute('INSERT INTO pool_probe VALUES (1)')\n"
            "c.commit(); c.close()\n")
        futs = [pool.submit(_prepared(ins, run=f"w{i}"), dept="eng") for i in range(20)]
        outcomes = [f.result(timeout=30) for f in futs]
        pool.shutdown()
        self.assertTrue(all(o.exit_code == 0 for o in outcomes),
                        [(o.run, o.exit_code) for o in outcomes if o.exit_code])
        c = sqlite3.connect(db)
        try:
            n = c.execute("SELECT count(*) FROM pool_probe").fetchone()[0]
        finally:
            c.close()
        self.assertEqual(n, 20, "every worker's write must land")


class RealPreparedDispatch(unittest.TestCase):
    """One real Kernel.prepare_dispatch body, run through the pool and handed back with
    finish_run -- the integration seam the supervisor uses in production."""

    FIXTURE = (
        "import json,os\n"
        "from pathlib import Path\n"
        "stage=os.environ.get('HOLON_STAGE','')\n"
        "rd=Path(os.environ['HOLON_RUN_DIR'])\n"
        "wd=Path.cwd()\n"
        "def result(env): (rd/'result.json').write_text(json.dumps(env))\n"
        "if stage=='plan':\n"
        "    result({'kind':'plan','findings':'fixture','steps':['write ok'],'writes':['ok']})\n"
        "elif stage=='approve':\n"
        "    result({'decision':'approve','note':'fixture'})\n"
        "elif stage=='verify':\n"
        "    result({'verdict':'pass','note':'fixture'})\n"
        "else:\n"
        "    (wd/'fx-ok').write_text('ok')\n"
        "    result({'outcome':'success','summary':'pool fixture ok','documentation':'pool fixture'})\n")

    def test_a_real_prepared_dispatch_runs_through_the_pool(self):
        from holon.core import vocab
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        scratch = Path(tempfile.mkdtemp())
        home = Home(scratch / "home")
        home.root.mkdir(parents=True)
        home.drivers_dir.mkdir(parents=True)
        fixture = scratch / "fx.py"
        fixture.write_text(self.FIXTURE)
        (home.drivers_dir / "pool-fixture.toml").write_text(
            f'name = "pool-fixture"\ncommand = "{sys.executable} {fixture}"\n'
            f'cwd = "{{workdir}}"\ntimeout_s = 8\nresult = "file"\n')
        home.config_file.write_text(
            '[pipeline]\nresearch = "never"\nshape = "never"\nretro = "never"\n'
            "[grading]\nnovelty_min_verified = 0\n[healing]\nallow_unisolated_exec = true\n")
        k = Kernel(home, actor="chair", readonly=False)
        jd = "Pool fixture body."
        try:
            o = k.org
            ceo = o.hire(name="P CEO", title="CEO", dept=vocab.EXECUTIVE, job_description=jd,
                         slot="ceo", driver="pool-fixture", reason="pool", status="active")["id"]
            o.create_dept("pool", "Pool", "Pool the dispatch seam")
            lead = o.hire(name="P Lead", title="Head", dept="pool", job_description=jd,
                          roles=["head", "planner", "verifier"], driver="pool-fixture",
                          reason="pool", status="active")["id"]
            maker = o.hire(name="P Maker", title="Maker", dept="pool", job_description=jd,
                           roles=["executor"], driver="pool-fixture", reason="pool",
                           status="active")["id"]
            o.set_authority(f"emp:{ceo}", "*", 4, "pool: the CEO approves here")
            work = scratch / "work"
            work.mkdir()
            w = k.work.add_work("Pool work", f"Create ok in {work}.", dept="pool",
                                task_class="pool", risk="low", workdir=str(work),
                                acceptance="ok exists", assignee=None)
            if k.dispatch(lead, "plan") is None or k.dispatch(ceo, "approve") is None:
                self.fail("the fixture pipeline stalled before execute")
            prepared = k.prepare_dispatch(maker, "execute")
            self.assertIsNotNone(prepared, "no execute stage was claimable")
            assert prepared is not None  # for the type checker
            run_id = prepared["run"]

            def _beat():
                k.work.heartbeat(run_id)

            pool = S.WorkerPool(max_workers=4)
            outcome = pool.submit(prepared, dept="pool", heartbeat=_beat).result(timeout=15)
            pool.shutdown()
            self.assertEqual(outcome.exit_code, 0, outcome)
            self.assertFalse(outcome.timed_out)
            k.finish_run(prepared["run"], outcome.exit_code)
            run = k.work.get_run(prepared["run"])
            self.assertEqual(run["status"], "succeeded", run)
            self.assertTrue((work / "fx-ok").exists(), "the body never ran in its workdir")
        finally:
            k.close()


class SupervisorPoolIntegration(unittest.TestCase):
    """The daemon claims + prepares ready dispatches each tick and runs them through
    its own pool -- the Task 2 integration seam."""

    def test_the_supervisor_runs_prepared_dispatches_through_its_pool(self):
        d = Path(tempfile.mkdtemp())
        # a dispatch_fn that yields two prepared bodies; the daemon submits each to
        # its pool and records the outcomes.
        bodies = [_prepared(_py(f"import time; open({str(d / f's{i}')!r},'w').write('x'); time.sleep(0.1)"),
                            run=f"s{i}") for i in range(3)]
        calls = {"n": 0}

        def dispatch_fn():
            calls["n"] += 1
            return list(bodies) if calls["n"] == 1 else []

        cm = S.ChildManager(d)
        pool = S.WorkerPool(max_workers=5)
        sup = S.Supervisor(d, child_manager=cm, pool=pool, tick_fn=lambda: {},
                           dispatch_fn=dispatch_fn, tick_every_s=0.05, drift_check_s=0.0)
        out = sup.run(max_seconds=1.0)
        self.assertEqual(out["dispatched"], 3, out)
        self.assertEqual(len(list(d.glob("s*"))), 3, "every prepared body must have run in the pool")


class SpawnOverrideSeam(unittest.TestCase):
    """The kernel's `_spawn_dispatch` routes through `_spawn_override` when set (the
    supervisor's pool hook), and falls back to the detached spawn when it is None."""

    def test_spawn_dispatch_calls_the_override_instead_of_spawning(self):
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        home = Home(Path(tempfile.mkdtemp()))
        k = Kernel(home, actor="chair", readonly=False)
        try:
            calls = []
            k._spawn_override = lambda emp, stage, sid, did: calls.append((emp, stage, sid, did))
            spawned = []
            k._spawn = lambda cmd: spawned.append(cmd)  # must NOT be called
            k.begin_dispatch = lambda sid, emp, stage: "disp_test"
            k._spawn_dispatch("emp1", "execute", "sch1")
            self.assertEqual(calls, [("emp1", "execute", "sch1", "disp_test")], calls)
            self.assertEqual(spawned, [], "the detached spawn must be bypassed when the override is set")
        finally:
            k.close()


if __name__ == "__main__":
    unittest.main()