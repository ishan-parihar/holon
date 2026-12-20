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


if __name__ == "__main__":
    unittest.main()
