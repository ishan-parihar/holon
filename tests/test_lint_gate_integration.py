"""Wave-3 lint gate wire-in — `execute` acceptance diffs `dept_lint` post-run.

`kernel_lifecycle.claim` snapshots the work scope's `dept_lint` error set into
`run_dir/lint_baseline.json` for repo-backed execute stages, and `submit`
re-lints after promotion: a NEW error rewrites the result to a bounded-retry
failure carrying `{rule_id, path, why, fix_hint}` evidence, while errors that
pre-date the run — and departments with no repo behind them — pass untouched.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from holon.core.paths import Home
from holon.execution.pool import KernelPool
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture
from tests.helpers import FAKE_AGENT, JD, MINIMAL, REPO

CHECKS = """\
[[checks]]
id = "required-note"
kind = "file_exists"
paths = ["NEEDED.md"]
"""


class LintGateIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-lintgate-int-"))
        self._env = {k: os.environ.get(k) for k in
                     ("HOLON_CHAIR_KEY_FILE", "HOLON_SYSTEMD_USER_DIR")}
        self.keydir = self.tmp / "keys"
        self.keydir.mkdir(mode=0o700)
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(self.keydir / "chair.key")
        self.systemd_user = self.tmp / "systemd-user"
        self.systemd_user.mkdir()
        os.environ["HOLON_SYSTEMD_USER_DIR"] = str(self.systemd_user)

        self.root = self.tmp / "ws"
        init_workspace(self.root, init_git=False)
        self.repo = scaffold_venture(self.root, "alpha", init_git=False)
        (self.repo / "checks.toml").write_text(CHECKS)
        (self.root / "holon.toml").write_text(MINIMAL + "\n")
        self.home = Home(self.root)
        self.home.drivers_dir.mkdir(parents=True, exist_ok=True)
        (self.home.drivers_dir / "fake.toml").write_text(
            f'name = "fake"\ncommand = "{sys.executable} {FAKE_AGENT}"\ntimeout_s = 60\n'
            f'result = "file"\n[env]\nFAKE_MODE = "ok"\nPYTHONPATH = "{REPO}"\n')
        self.workdir = self.tmp / "work"
        self.workdir.mkdir()

        self.pool = KernelPool.for_home(self.home)
        self.addCleanup(self.pool.close)
        self.k = self.pool.get("holding")
        o = self.k.org
        o.create_dept("alpha", "Alpha", "the alpha venture")
        o.create_dept("eng", "Engineering", "no repo behind this one")
        self.ceo = o.hire(name="Ada", title="CEO", dept="executive", job_description=JD,
                          slot="ceo", driver="fake", reason="founding CEO",
                          status="active")["id"]
        self.hod = o.hire(name="Bo", title="Head of Alpha", dept="alpha", job_description=JD,
                          roles=["head", "planner", "verifier"], driver="fake",
                          reason="founding HOD", status="active")["id"]
        self.dev1 = o.hire(name="Cy", title="Engineer", dept="alpha", job_description=JD,
                           roles=["executor"], driver="fake", reason="capacity",
                           status="active")["id"]
        self.dev2 = o.hire(name="Di", title="Engineer", dept="eng", job_description=JD,
                           roles=["executor"], driver="fake", reason="capacity",
                           status="active")["id"]

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ── helpers ──────────────────────────────────────────────────────────
    def _work(self, dept="alpha"):
        return self.k.work.add_work(
            "Touch the venture repo", "make a repo change",
            dept=dept, workdir=str(self.workdir),
            acceptance="the repo still lints clean", max_attempts=1)

    def _to_execute(self, w):
        c = self.k.claim("plan", self.hod, task_id=w["id"])
        out = self.k.submit(c.run["id"], {
            "kind": "plan", "findings": "empty", "steps": ["edit the repo"],
            "writes": ["NEEDED.md"]})
        self.k.approve(out["approval"]["id"])
        node = self.k.work.latest(w["id"], "execute")
        return self.k.claim("execute", self.dev1, task_id=node["id"])

    def _exec_env(self):
        return {"outcome": "success", "summary": "edited the repo",
                "documentation": "# Result\n\ndone",
                "learnings": [{"content": "repos lint via checks.toml"}]}

    def _execute_output(self, c):
        node = self.k.work.get(c.node["id"])
        return self.k.work.output(node["id"])

    # ── the gate ─────────────────────────────────────────────────────────
    def test_a_new_dept_lint_error_fails_the_execute_with_evidence(self):
        (self.repo / "NEEDED.md").write_text("# needed\n")   # baseline: clean
        w = self._work()
        c = self._to_execute(w)
        base_file = self.home.run_dir(c.run["id"]) / "lint_baseline.json"
        self.assertTrue(base_file.is_file(), "claim must snapshot the lint baseline")
        base = json.loads(base_file.read_text())
        self.assertEqual(base["scope"], "dept:alpha")
        self.assertEqual(base["errors"], [], "fixture sanity: baseline is clean")

        (self.repo / "NEEDED.md").unlink()                    # the "run" breaks the check
        out = self.k.submit(c.run["id"], self._exec_env())

        result = self._execute_output(c)
        body = result["body"]
        self.assertEqual(body["outcome"], "failure")
        gate = body.get("lint_gate") or {}
        self.assertFalse(gate.get("passed"), "the diff must report the new error")
        rules = {e["rule_id"] for e in gate.get("new_errors", [])}
        self.assertIn("dept.alpha.check.required-note", rules)
        blocker = " ".join(body.get("blockers") or [])
        self.assertIn("lint gate", blocker)
        self.assertIn("dept.alpha.check.required-note", blocker)
        self.assertIn("NEEDED.md", blocker)
        # bounded retry: max_attempts=1 -> the work fails rather than looping
        self.assertEqual(out["work"]["status"], "failed")
        self.assertFalse(any(s["stage"] == "verify" and s["status"] != "done"
                             for s in self.k.work.stages(w["id"])),
                         "a lint-gate failure must not reach verification")

    def test_pre_existing_errors_do_not_block_the_execute(self):
        # NEEDED.md is absent BEFORE the run: the error is in the baseline.
        w = self._work()
        c = self._to_execute(w)
        base = json.loads(
            (self.home.run_dir(c.run["id"]) / "lint_baseline.json").read_text())
        self.assertTrue(base["errors"], "fixture sanity: baseline carries the error")

        out = self.k.submit(c.run["id"], self._exec_env())   # the run changes nothing

        self.assertEqual(self._execute_output(c)["body"]["outcome"], "success")
        self.assertEqual(out["work"]["status"], "open")
        verify = self.k.work.latest(w["id"], "verify")
        self.assertIsNotNone(verify, "a clean diff still advances to verify")

    def test_a_department_with_no_repo_carries_no_baseline(self):
        w = self._work(dept="eng")
        hod_eng = self.k.org.hire(name="Ed", title="Head of Eng", dept="eng",
                                  job_description=JD, roles=["head", "planner"],
                                  driver="fake", reason="capacity",
                                  status="active")["id"]
        c = self.k.claim("plan", hod_eng, task_id=w["id"])
        out = self.k.submit(c.run["id"], {
            "kind": "plan", "findings": "empty", "steps": ["edit"], "writes": []})
        self.k.approve(out["approval"]["id"])
        node = self.k.work.latest(w["id"], "execute")
        c = self.k.claim("execute", self.dev2, task_id=node["id"])
        self.assertFalse(
            (self.home.run_dir(c.run["id"]) / "lint_baseline.json").exists(),
            "dept:eng has no repo — the gate must stay off, not fail")
        out = self.k.submit(c.run["id"], self._exec_env())
        self.assertEqual(self._execute_output(c)["body"]["outcome"], "success")


if __name__ == "__main__":
    unittest.main()
