"""Sprint 4 Task 4.4/4.6 — `holon board promote-objective`, the Chair funnel.

The command is actor-class `chair` ONLY: employee/hod/ceo principals get
exit 4 FORBIDDEN before the handler ever runs. The Chair's own call fails
closed on incomplete SMART/first-principles/inversion records and succeeds
on a valid draft `OB-*`, writing `state`, `board_approval_ref` and a
`## History` ledger entry.
"""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from holon import cli
from holon.core.env import EMPLOYEE_KEY
from holon.core.paths import Home
from holon.execution.service import Kernel
from holon.planes.platform.topology_scaffold import init_workspace
from tests.helpers import JD

_OB_DRAFT = """---
id: OB-001
kind: objective
state: "draft"
title: Grow qualified OSS contributions
metric: merged_prs
baseline: 0
target: 10
unit: prs
deadline: 2026-06-30
evidence_source: var/reports/oss.json
assumptions:
  - Weekly scans surface mergeable work
failure_modes:
  - Scanner rots and reports stale candidates
anti_goals: []
kill_criteria:
  - Zero merges after 8 weeks
owner_repo: holding
owner_role: ceo
board_approval_ref: ""
---
Body.
"""

_OB_INCOMPLETE = """---
id: OB-002
kind: objective
state: "draft"
title: Vague aspiration with no SMART fields
---
Body.
"""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class BoardObjectiveGate(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = Path(self._td.name)
        init_workspace(self.home, init_git=False)
        holding = self.home / "holding"
        _write(holding / "genome.toml",
               '[genome]\nschema_version = 3\nmodules = ["core", "records", "objective", "dept"]\n')
        _write(holding / "objectives" / "OB-001.md", _OB_DRAFT)
        _write(holding / "objectives" / "OB-002.md", _OB_INCOMPLETE)
        (self.home / "holon.toml").write_text(
            "[pipeline]\nresearch = \"never\"\nshape = \"never\"\nretro = \"never\"\n")

    def tearDown(self):
        self._td.cleanup()

    def _cli(self, *argv, employee_key=None):
        out, err = io.StringIO(), io.StringIO()
        old = os.environ.get(EMPLOYEE_KEY)
        if employee_key is None:
            os.environ.pop(EMPLOYEE_KEY, None)
        else:
            os.environ[EMPLOYEE_KEY] = employee_key
        try:
            with redirect_stdout(out), redirect_stderr(err):
                try:
                    home_dir = self.home
                    code = cli.main(["--home", str(home_dir), *argv])
                except SystemExit as e:
                    code = e.code
        finally:
            if old is None:
                os.environ.pop(EMPLOYEE_KEY, None)
            else:
                os.environ[EMPLOYEE_KEY] = old
        return code, out.getvalue(), err.getvalue()

    def _employee_key(self, roles):
        # the hire gate refuses an unconfigured driver — install the fake one
        d = self.home / "config" / "drivers"
        d.mkdir(parents=True, exist_ok=True)
        (d / "fake.toml").write_text(
            'name = "fake"\ncommand = "true"\ntimeout_s = 5\nresult = "file"\n')
        k = Kernel(Home(self.home), actor="chair")
        try:
            e = k.org.hire(name="T", title="T", dept="executive", job_description=JD,
                           roles=roles, driver="fake", reason="test", status="active")
            return k.auth.issue_employee_key(e["id"])
        finally:
            k.close()

    # ── the actor fence: only the Chair may promote ──────────────────────
    def test_employee_gets_exit_4(self):
        code, _, err = self._cli("board", "promote-objective", "holding:OB-001",
                                 employee_key=self._employee_key(["executor"]))
        self.assertEqual(code, 4, err)

    def test_hod_gets_exit_4(self):
        code, _, err = self._cli("board", "promote-objective", "holding:OB-001",
                                 employee_key=self._employee_key(["head", "planner"]))
        self.assertEqual(code, 4, err)

    def test_ceo_gets_exit_4(self):
        code, _, err = self._cli("board", "promote-objective", "holding:OB-001",
                                 employee_key=self._employee_key(["head"]))
        self.assertEqual(code, 4, err)

    # ── the Chair's own gate: fail closed, then succeed ──────────────────
    def test_chair_fails_closed_on_incomplete_objective(self):
        code, out, _ = self._cli("--json", "board", "promote-objective",
                                 "holding:OB-002")
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertFalse(payload["promoted"])
        self.assertTrue(payload["blockers"])
        # and the file was NOT touched
        text = (self.home / "holding" / "objectives" / "OB-002.md").read_text()
        self.assertIn('state: "draft"', text)
        self.assertNotIn("board_approval_ref", text)

    def test_chair_promotes_a_valid_objective(self):
        code, out, _ = self._cli("--json", "board", "promote-objective",
                                 "holding:OB-001")
        self.assertEqual(code, 0, out)
        payload = json.loads(out)
        self.assertTrue(payload["promoted"])
        self.assertTrue(payload["board_approval_ref"].startswith("BOARD-"))
        text = (self.home / "holding" / "objectives" / "OB-001.md").read_text()
        self.assertIn('state: "approved"', text)
        self.assertIn(payload["board_approval_ref"], text)
        self.assertIn("## History", text)
        self.assertIn("chair promoted", text)

    def test_already_terminal_state_is_refused(self):
        code, _, _ = self._cli("board", "promote-objective", "holding:OB-001")
        self.assertEqual(code, 0)
        code2, _, err = self._cli("board", "promote-objective", "holding:OB-001")
        self.assertNotEqual(code2, 0, "a second promotion must refuse")


class CanonicalPromoteVerb(unittest.TestCase):
    """C-08: ONE verb in `holon.ux.board_ops` shared by CLI and web act."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = Path(self._td.name)
        init_workspace(self.home, init_git=False)
        holding = self.home / "holding"
        _write(holding / "genome.toml",
               '[genome]\nschema_version = 3\nmodules = ["core", "records", "objective", "dept"]\n')
        _write(holding / "objectives" / "OB-001.md", _OB_DRAFT)
        (self.home / "holon.toml").write_text(
            "[pipeline]\nresearch = \"never\"\nshape = \"never\"\nretro = \"never\"\n")

    def tearDown(self):
        self._td.cleanup()

    def test_cli_and_module_share_one_function(self):
        from holon.cli import board as cli_board
        from holon.ux import board_ops
        self.assertIs(cli_board.promote_objective, board_ops.promote_objective)

    def test_web_act_delegates_to_same_verb(self):
        """The /api/v1/act handler contains no promote logic of its own —
        it calls `board_ops.promote_objective` and maps the result."""
        import inspect
        from adapters.web.api import actions
        src = inspect.getsource(actions._act_board_promote)
        self.assertIn("board_ops.promote_objective", src)
        self.assertNotIn("_rewrite_objective_state", src)
        self.assertNotIn("_objective_gate", src)

    def test_promote_calls_notify_for_cache_invalidation(self):
        from holon.ux import board_ops
        seen = []
        out = board_ops.promote_objective(
            self.home, "holding:OB-001", "approved",
            notify=lambda p: seen.append(p))
        self.assertTrue(out["promoted"])
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["board_approval_ref"], out["board_approval_ref"])

    def test_genome_lock_refuses_cleanly(self):
        """A held `.genome-lock` on the OB record refuses the promotion with a
        clear message — no half-written state, no swallowed error."""
        import fcntl
        from holon.ux import board_ops
        ob = self.home / "holding" / "objectives" / "OB-001.md"
        lock = ob.with_name(ob.name + ".genome-lock")
        fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            with self.assertRaises(board_ops.ObjectivePromoteError) as cm:
                board_ops.promote_objective(self.home, "holding:OB-001")
            self.assertIn("locked", str(cm.exception))
            self.assertIn("genome-lock", str(cm.exception))
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
        # and the record is untouched
        self.assertIn('state: "draft"', ob.read_text())

    def test_event_failure_is_loud_and_rolls_back(self):
        """A hash-chained `_event` failure must NOT be swallowed: the promote
        raises and the record bytes are restored."""
        from holon.ux import board_ops

        class _BadWork:
            @staticmethod
            def _event(*a, **kw):
                raise RuntimeError("audit chain is down")

        class _BadKernel:
            work = _BadWork()

        ob = self.home / "holding" / "objectives" / "OB-001.md"
        before = ob.read_bytes()
        with self.assertRaises(board_ops.ObjectivePromoteError) as cm:
            board_ops.promote_objective(self.home, "holding:OB-001",
                                        kernel=_BadKernel())
        self.assertIn("audit chain", str(cm.exception))
        self.assertEqual(ob.read_bytes(), before,
                         "record bytes must roll back when the event fails")

    def test_git_commit_contains_only_the_ob_file(self):
        """In a git repo the promotion commits ONLY OB-*.md with the board
        message — unrelated staged work stays staged and uncommitted."""
        import subprocess
        holding = self.home / "holding"
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q"], cwd=holding, env=env, check=True)
        (holding / "objectives" / "OB-001.md").write_text(_OB_DRAFT)
        (holding / "unrelated.txt").write_text("keep me staged\n")
        subprocess.run(["git", "add", "unrelated.txt"], cwd=holding,
                       env=env, check=True)
        from holon.ux import board_ops
        out = board_ops.promote_objective(self.home, "holding:OB-001")
        self.assertTrue(out["promoted"])
        git = out["git"]
        self.assertTrue(git["committed"], git)
        self.assertIn("board(objective): promote", git["message"])
        self.assertIn("holding:OB-001", git["message"])
        self.assertIn("approved", git["message"])
        self.assertIn("BOARD-", git["message"])
        # the commit touched exactly one file
        names = subprocess.run(
            ["git", "show", "--name-only", "--format=", "HEAD"],
            cwd=holding, env=env, capture_output=True, text=True).stdout.split()
        self.assertEqual(names, ["objectives/OB-001.md"])
        # unrelated staged work was NOT swept into the commit — it is still
        # sitting in the index, and the OB file is clean.
        staged = subprocess.run(["git", "diff", "--cached", "--name-only"],
                                cwd=holding, env=env,
                                capture_output=True, text=True).stdout.split()
        self.assertIn("unrelated.txt", staged)
        self.assertNotIn("objectives/OB-001.md", staged)
        dirty = subprocess.run(["git", "status", "--porcelain", "--",
                                "objectives/OB-001.md"],
                               cwd=holding, env=env,
                               capture_output=True, text=True).stdout.strip()
        self.assertEqual(dirty, "", f"OB file should be committed clean: {dirty}")

    def test_commit_failure_rolls_back_file_bytes(self):
        """A failing git commit restores the original OB bytes and raises —
        never a promoted file with no commit and no error."""
        import subprocess
        from holon.ux import board_ops
        holding = self.home / "holding"
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q"], cwd=holding, env=env, check=True)
        hook = holding / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        ob = holding / "objectives" / "OB-001.md"
        before = ob.read_bytes()
        with self.assertRaises(board_ops.ObjectivePromoteError) as cm:
            board_ops.promote_objective(self.home, "holding:OB-001")
        self.assertIn("git commit failed", str(cm.exception))
        self.assertEqual(ob.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
