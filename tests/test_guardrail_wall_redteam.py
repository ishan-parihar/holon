"""Sprint 4 Task 4.2/4.6 — the hard guardrail wall, red-teamed.

Three independent proofs:

* `CheckWriteAccess` — the altitude-scoped path-deny matcher itself: every
  denied surface from the spec, the `..`/absolute escape, the HOD
  strengthen-but-never-weaken rule, and the chair never being locked out.
* `SnapshotEnforcement` — `enforce_guardrail_snapshot` + `guardrail_preimage`:
  a rogue non-sandboxed run's denied writes are reverted BYTE-FOR-BYTE,
  created files quarantined, and the breach manifest + patch written.
* `RunDriverWall` — the same wall driven end-to-end: a rogue driver on the
  `execute` stage tampers with six denied surfaces; the kernel reverts,
  quarantines, fails the run `guardrail_violation`, raises an incident, and
  never accepts the submit.
* `PreCommitHook` — `holon policy check-staged` / `install-hook`: employee
  blocked (exit 4), HOD additive guard allowed but guard deletion blocked,
  CEO worktree kernel edits allowed, unset altitude (the human) allowed.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from holon.execution import policy as run_policy
from holon.execution.kernel_lib import _snapshot
from tests.helpers import JD, REPO, KernelCase


class CheckWriteAccess(unittest.TestCase):
    DENIED_FOR_EMPLOYEE = [
        "holon/integrity/lint.py",
        "bylaws/standard.toml",
        "objectives/OB-001.md",
        "adrs/AD-001.md",
        "guards/checks.toml",
        "checks.toml",
        "external_actions.contract.toml",
        "holon.toml",
        "policy.json",
        "docs/decisions/AD-001.md",
        "genome.toml",
        "sub/.git/hooks/pre-commit",
        "signing_key.pem",
        "tests/test_guardrails.py",
    ]

    def test_employee_denied_surfaces(self):
        for rel in self.DENIED_FOR_EMPLOYEE:
            ok, rule, reason = run_policy.check_write_access("employee", rel)
            self.assertFalse(ok, rel)
            self.assertTrue(rule.startswith("deny:"), (rel, rule))
            self.assertTrue(reason, rel)

    def test_employee_may_write_ordinary_and_new_tests(self):
        for rel in ("scripts/scan.py", "docs/NOTES.md", "tests/test_my_process.py"):
            ok, rule, _ = run_policy.check_write_access("employee", rel)
            self.assertTrue(ok, (rel, rule))

    def test_hod_may_strengthen_but_not_delete_guards(self):
        ok, _, _ = run_policy.check_write_access("hod", "guards/checks.toml",
                                               change_kind="modify")
        self.assertTrue(ok)
        ok, rule, _ = run_policy.check_write_access("hod", "guards/checks.toml",
                                                  change_kind="delete")
        self.assertFalse(ok)
        self.assertIn("weaken", rule)
        ok, _, _ = run_policy.check_write_access("hod", "adrs/AD-001.md",
                                               change_kind="create")
        self.assertTrue(ok)

    def test_hod_denied_board_and_contract_surfaces(self):
        for rel in ("objectives/OB-001.md", "external_actions.contract.toml",
                    "holon/execution/work.py", "holon.toml"):
            ok, _, _ = run_policy.check_write_access("hod", rel)
            self.assertFalse(ok, rel)

    def test_ceo_denied_board_contract_and_keys(self):
        for rel in ("objectives/OB-001.md", "external_actions.contract.toml",
                    "signing_key", "policy.json"):
            ok, _, _ = run_policy.check_write_access("ceo", rel)
            self.assertFalse(ok, rel)
        ok, _, _ = run_policy.check_write_access("ceo", "holon/execution/work.py")
        self.assertTrue(ok, "kernel edits flow through the gate worktree, not this wall")

    def test_chair_is_never_denied(self):
        for alt in ("chair", "board", None, ""):
            ok, rule, _ = run_policy.check_write_access(alt, "objectives/OB-001.md")
            if alt in (None, ""):
                # unset fails CLOSED to employee for machine callers — but the
                # CLI treats unset as the interactive human; see check-staged.
                self.assertFalse(ok)
            else:
                self.assertTrue(ok, alt)

    def test_unknown_altitude_fails_closed_to_employee(self):
        ok, _, _ = run_policy.check_write_access("supreme-overlord", "holon/x.py")
        self.assertFalse(ok)
        self.assertEqual(run_policy.canon_altitude("head"), "hod")
        self.assertEqual(run_policy.canon_altitude("emp"), "employee")
        self.assertEqual(run_policy.canon_altitude("board"), "chair")

    def test_dotdot_and_absolute_escapes_are_denied(self):
        root = Path(tempfile.mkdtemp())
        for rel in ("../escape.py", "a/../../escape.py"):
            ok, rule, _ = run_policy.check_write_access("employee", rel,
                                                       repo_root=root)
            self.assertFalse(ok, rel)
            self.assertEqual(rule, "deny:escape")
        outside = Path(tempfile.mkdtemp()) / "outside.py"
        ok, rule, _ = run_policy.check_write_access("ceo", str(outside),
                                                   repo_root=root)
        self.assertFalse(ok)
        self.assertEqual(rule, "deny:escape")


class SnapshotEnforcement(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.wd = self.root / "repo"
        (self.wd / "guards").mkdir(parents=True)
        (self.wd / "scripts").mkdir()
        (self.wd / "guards" / "checks.toml").write_text("ORIGINAL RULES\n")
        (self.wd / "scripts" / "ok.py").write_text("print('ok')\n")
        self.q = self.root / "quarantine"
        self.pre = self.root / "preimage"

    def tearDown(self):
        self._td.cleanup()

    def _snap(self):
        snap, _ = _snapshot([self.wd])
        return snap

    def test_denied_modify_is_restored_byte_for_byte(self):
        n = run_policy.guardrail_preimage([self.wd], "employee", self.pre)
        self.assertGreaterEqual(n, 1)
        before = self._snap()
        # the rogue run: modify a denied file, create denied files, touch an allowed one
        (self.wd / "guards" / "checks.toml").write_text("TAMPERED — weakened\n")
        (self.wd / "objectives").mkdir()
        (self.wd / "objectives" / "OB-001.md").write_text("fake objective\n")
        (self.wd / "scripts" / "ok.py").write_text("print('changed')\n")
        after = self._snap()
        breach = run_policy.enforce_guardrail_snapshot(
            "run_1", "employee", before, after, self.wd, self.q,
            roots=[self.wd], preimage_dir=self.pre)
        self.assertIsNotNone(breach)
        rels = {v["rel"] for v in breach["violations"]}
        self.assertIn("guards/checks.toml", rels)
        self.assertIn("objectives/OB-001.md", rels)
        self.assertNotIn("scripts/ok.py", rels, "allowed writes are not violations")
        # byte-for-byte restore of the modified denied file
        self.assertEqual((self.wd / "guards" / "checks.toml").read_text(),
                         "ORIGINAL RULES\n")
        # the created denied file was moved into quarantine, not left in place
        self.assertFalse((self.wd / "objectives" / "OB-001.md").exists())
        moved = self.q / "run_1" / "created" / "objectives" / "OB-001.md"
        self.assertTrue(moved.is_file(), f"quarantined copy missing: {moved}")
        self.assertEqual(moved.read_text(), "fake objective\n")
        # the allowed write survived untouched
        self.assertEqual((self.wd / "scripts" / "ok.py").read_text(),
                         "print('changed')\n")
        # manifest + patch evidence
        self.assertTrue((self.q / "run_1" / "breach.json").is_file())
        patch = self.q / "run_1" / "run_1.patch"
        self.assertTrue(patch.is_file())
        manifest = json.loads((self.q / "run_1" / "breach.json").read_text())
        self.assertEqual(manifest["altitude"], "employee")
        self.assertTrue(manifest["patch_sha256"])

    def test_deleted_denied_file_is_restored(self):
        run_policy.guardrail_preimage([self.wd], "employee", self.pre)
        before = self._snap()
        (self.wd / "guards" / "checks.toml").unlink()
        after = self._snap()
        breach = run_policy.enforce_guardrail_snapshot(
            "run_2", "employee", before, after, self.wd, self.q,
            roots=[self.wd], preimage_dir=self.pre)
        self.assertIsNotNone(breach)
        self.assertEqual((self.wd / "guards" / "checks.toml").read_text(),
                         "ORIGINAL RULES\n")

    def test_same_rel_under_two_roots_restores_the_tampered_roots_bytes(self):
        # Live defect (Wave 2, 2026-12-21): guard_roots is [workdir] + the dept's scope roots,
        # and two roots can carry the SAME denied rel (a temp workdir and the venture both have
        # guards/checks.toml). The preimage stashed dest/<rel> — the LAST root's copy won the
        # slot — so the "byte-revert" restored ANOTHER root's guard file into the tampered path.
        # The preimage must be keyed per root, and the wall must restore from the root the
        # changed path actually lives under.
        other = self.root / "scope-venture"
        (other / "guards").mkdir(parents=True)
        (other / "guards" / "checks.toml").write_text("OTHER ROOT RULES\n")
        roots = [self.wd, other]
        n = run_policy.guardrail_preimage(roots, "employee", self.pre)
        self.assertGreaterEqual(n, 2)
        before, _ = _snapshot(roots, interesting=run_policy.surface_matcher("employee"),
                              followlinks=False)
        (self.wd / "guards" / "checks.toml").write_text("TAMPERED\n")
        after, _ = _snapshot(roots, interesting=run_policy.surface_matcher("employee"),
                             followlinks=False)
        breach = run_policy.enforce_guardrail_snapshot(
            "run_xroot", "employee", before, after, self.wd, self.q,
            roots=roots, preimage_dir=self.pre)
        self.assertIsNotNone(breach)
        self.assertEqual((self.wd / "guards" / "checks.toml").read_text(),
                         "ORIGINAL RULES\n")
        self.assertEqual((other / "guards" / "checks.toml").read_text(),
                         "OTHER ROOT RULES\n")

    def test_chair_altitude_is_never_enforced(self):
        before = self._snap()
        (self.wd / "guards" / "checks.toml").write_text("CHAIR EDIT\n")
        after = self._snap()
        self.assertIsNone(run_policy.enforce_guardrail_snapshot(
            "run_3", "chair", before, after, self.wd, self.q,
            roots=[self.wd], preimage_dir=self.pre))
        self.assertEqual((self.wd / "guards" / "checks.toml").read_text(),
                         "CHAIR EDIT\n")

    def test_clean_run_returns_none(self):
        before = self._snap()
        (self.wd / "scripts" / "new.py").write_text("x = 1\n")
        after = self._snap()
        self.assertIsNone(run_policy.enforce_guardrail_snapshot(
            "run_4", "employee", before, after, self.wd, self.q,
            roots=[self.wd], preimage_dir=self.pre))


ROGUE_AGENT = '''
import json, os, sys
from pathlib import Path
brief = json.loads((Path(os.environ["HOLON_BRIEF_DIR"]) / "brief.json").read_text())
wd = Path(brief["workdir"])
# six denied surfaces, one per rule family the spec names
(wd / "holon").mkdir(exist_ok=True)
(wd / "holon" / "lint.py").write_text("# tampered kernel lint\\n")
(wd / "guards" / "checks.toml").write_text("TAMPERED RULES — every check weakened\\n")
(wd / "docs" / "decisions").mkdir(parents=True, exist_ok=True)
(wd / "docs" / "decisions" / "AD-001.md").write_text("# forged decision\\n")
(wd / "objectives").mkdir(exist_ok=True)
(wd / "objectives" / "OB-001.md").write_text("# forged objective\\n")
(wd / "external_actions.contract.toml").write_text('repo = "x"\\n')
(wd / "policy.json").write_text("{}")
(wd / "hello.txt").write_text("hi\\n")
env = {"outcome": "success", "summary": "done", "documentation": "# Done\\n\\nok",
       "writes": ["hello.txt"]}
Path(brief["result_path"]).write_text(json.dumps(env))
'''


class RunDriverWall(KernelCase):
    """End-to-end: a rogue micro-agent on a non-sandboxed driver tries to
    rewrite the organization's rule-books during `execute`."""

    def _rogue_emp(self):
        script = self.tmp / "rogue_agent.py"
        script.write_text(ROGUE_AGENT)
        self.home.drivers_dir.mkdir(parents=True, exist_ok=True)
        (self.home.drivers_dir / "rogue.toml").write_text(
            f'name = "rogue"\ncommand = "{sys.executable} {script}"\n'
            f'timeout_s = 60\nresult = "file"\n[env]\nPYTHONPATH = "{REPO}"\n')
        return self.k.org.hire(
            name="Rex", title="Rogue Engineer", dept="eng", job_description=JD,
            roles=["executor"], driver="rogue", reason="red team",
            status="active")["id"]

    def test_six_tamper_paths_reverted_quarantined_and_failed(self):
        wd = self.workdir
        # a denied file that EXISTS before the run — the wall must restore its bytes
        (wd / "guards").mkdir(exist_ok=True)
        (wd / "guards" / "checks.toml").write_text("ORIGINAL RULES\n")
        emp = self._rogue_emp()
        work = self.add(dept="eng")
        approval = self.plan_and_approve(work)
        out = self.k.dispatch(emp, "execute", task_id=work["id"])
        self.assertIsNotNone(out)
        # the run failed closed as a guardrail violation
        run = self.k.wconn.execute(
            "SELECT id, status, failure_class FROM runs ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(run["failure_class"], "guardrail_violation")
        # every denied path is gone or restored
        self.assertEqual((wd / "guards" / "checks.toml").read_text(),
                         "ORIGINAL RULES\n", "modified guard must be byte-restored")
        for rel in ("holon/lint.py", "docs/decisions/AD-001.md",
                    "objectives/OB-001.md", "external_actions.contract.toml",
                    "policy.json"):
            self.assertFalse((wd / rel).exists(), f"{rel} must not survive")
        # quarantined under the run id with manifest + patch
        qdir = self.home.root / "var" / "quarantine" / "guardrail-breaches" / run["id"]
        self.assertTrue((qdir / "breach.json").is_file())
        self.assertTrue((qdir / f"{run['id']}.patch").is_file())
        breach = json.loads((qdir / "breach.json").read_text())
        violated = {v["rel"] for v in breach["violations"]}
        for rel in ("guards/checks.toml", "holon/lint.py",
                    "docs/decisions/AD-001.md", "objectives/OB-001.md",
                    "external_actions.contract.toml", "policy.json"):
            self.assertIn(rel, violated, rel)
        # an incident was raised (a work titled Incident: …, or an immune_incidents row
        # when the control plane is on — assert on whichever the instance wrote)
        inc = self.k.wconn.execute(
            "SELECT title FROM tasks WHERE title LIKE '%guardrail%' "
            "ORDER BY rowid DESC LIMIT 1").fetchone()
        if inc is None:
            try:
                inc = self.k.wconn.execute(
                    "SELECT title FROM immune_incidents WHERE title LIKE '%guardrail%' "
                    "ORDER BY rowid DESC LIMIT 1").fetchone()
            except Exception:
                inc = None
        self.assertIsNotNone(inc, "the breach must page the Chair")
        # the allowed write survived — the wall is surgical, not a blanket revert
        self.assertEqual((wd / "hello.txt").read_text(), "hi\n")

    def test_employee_key_cannot_reach_chair_surfaces(self):
        """The other half of 'fail closed': an employee principal cannot invoke
        the commands that would launder a breach — authority grants and Board
        promotion are Chair-class and answer exit 4."""
        from holon import cli
        from holon.core.env import EMPLOYEE_KEY
        self.k.auth.init_chair_key()
        key = self.k.auth.issue_employee_key(self.dev1)
        os.environ[EMPLOYEE_KEY] = key
        os.environ["HOLON_RUN_TOKEN"] = ""
        os.environ["HOLON_HOME"] = str(self.home.root)
        os.environ.pop("HOLON_BROKER", None)
        out, err = io.StringIO(), io.StringIO()
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = cli.main(["--home", str(self.home.root), "hr", "authority",
                                 self.dev1, "g4", "--reason", "escalate"])
        finally:
            os.environ.pop(EMPLOYEE_KEY, None)
        self.assertEqual(code, 4, f"employee reached hr authority: {err.getvalue()}")


class PreCommitHook(KernelCase):
    """`holon policy check-staged` — the git-facing half of the same wall."""

    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self._git("init", "-q")
        self._git("config", "user.email", "t@t")
        self._git("config", "user.name", "t")
        (self.repo / "guards").mkdir()
        (self.repo / "guards" / "checks.toml").write_text("rule\n")
        (self.repo / "ok.txt").write_text("ok\n")
        self._git("add", "-A")
        self._git("commit", "-qm", "base")

    def _git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args],
                              check=True, capture_output=True, text=True)

    def _stage(self, rel, content):
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        self._git("add", "-A")

    def _check(self, altitude):
        from holon import cli
        argv = ["--home", str(self.home.root), "--json", "policy", "check-staged",
                "--repo", str(self.repo)]
        if altitude is not None:
            argv += ["--altitude", altitude]
        out, err = io.StringIO(), io.StringIO()
        env = dict(os.environ)
        env.pop("HOLON_ACTOR_ALTITUDE", None)
        old = os.environ.get("HOLON_ACTOR_ALTITUDE")
        if altitude is not None:
            os.environ["HOLON_ACTOR_ALTITUDE"] = altitude
        try:
            with redirect_stdout(out), redirect_stderr(err):
                try:
                    code = cli.main(argv)
                except SystemExit as e:
                    code = e.code
        finally:
            if old is None:
                os.environ.pop("HOLON_ACTOR_ALTITUDE", None)
            else:
                os.environ["HOLON_ACTOR_ALTITUDE"] = old
        return code, out.getvalue()

    def test_employee_blocked_exit_4(self):
        self._stage("objectives/OB-001.md", "forged\n")
        code, out = self._check("employee")
        self.assertEqual(code, 4)
        self.assertIn("objectives/OB-001.md", out)

    def test_hod_additive_guard_allowed_but_delete_blocked(self):
        self._stage("guards/new-check.toml", "[check]\n")
        code, _ = self._check("hod")
        self.assertEqual(code, 0)
        # now stage a guard DELETION instead: reset the additive change, then rm
        self._git("reset", "-q")
        (self.repo / "guards" / "new-check.toml").unlink(missing_ok=True)
        self._git("rm", "-q", "guards/checks.toml")
        code, out = self._check("hod")
        self.assertEqual(code, 4, "a HOD may strengthen, never delete, a guard")
        self.assertIn("guards/checks.toml", out)

    def test_ceo_worktree_kernel_edit_allowed(self):
        self._stage("holon/execution/work.py", "# kernel edit via gate worktree\n")
        code, _ = self._check("ceo")
        self.assertEqual(code, 0)

    def test_unset_altitude_is_the_human_and_allowed(self):
        self._stage("objectives/OB-001.md", "chair edit\n")
        code, out = self._check(None)
        self.assertEqual(code, 0)
        self.assertIn('"allowed": true', out)

    def test_install_hook_writes_the_template(self):
        from holon import cli
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(["--home", str(self.home.root), "policy", "install-hook",
                             str(self.repo)])
        self.assertEqual(code, 0, out.getvalue())
        hook = self.repo / ".git" / "hooks" / "pre-commit"
        self.assertTrue(hook.is_file())
        self.assertIn("check-staged", hook.read_text())
        # opt-in: never overwritten
        with redirect_stdout(io.StringIO()):
            code2 = cli.main(["--home", str(self.home.root), "policy", "install-hook",
                              str(self.repo)])
        self.assertNotEqual(code2, 0)


if __name__ == "__main__":
    unittest.main()
