"""Phase 4 Task 1b: compact `holon doctor` (repeat collapsing) + merge-audit graduation.

Zero-mock: the real CLI in-process over a real temp $HOLON_HOME, with
`doctor.run` patched to a fixed finding set (the rendering under test, not the
checks). The merge-audit half queues a real graduation item and reads it back.

    doctor default   repeats collapse to one 'N× check' line; --detail/--full
                     restore per-finding lines; --json is the full structure.
    merge-audit      a kind:graduation item reads as a GRADUATION REVIEW, never
                     as an empty '0 path(s)' git merge.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from holon import cli
from holon.cli import main as cli_main
from holon.core.paths import Home
from holon.execution import workspace
from holon.execution.service import Kernel
from holon.integrity import doctor


def _cli(*args: str) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        try:
            rc = cli.main(list(args))
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 0
    return rc, buf.getvalue()


class DoctorCollapse(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Home(Path(tempfile.mkdtemp()))
        self.k = Kernel(self.home, actor="chair", readonly=False)
        self.k.auth.init_chair_key()
        # 3 of one check, 1 of another: the collapse must fold the first, keep the second.
        self.findings = [
            {"severity": "warning", "check": "schedule.skipping", "message": "skip A"},
            {"severity": "warning", "check": "schedule.skipping", "message": "skip B"},
            {"severity": "warning", "check": "schedule.skipping", "message": "skip C"},
            {"severity": "error", "check": "code.dirty", "message": "tree is dirty"},
        ]

    def tearDown(self) -> None:
        self.k.close()

    def _run(self, *extra: str) -> str:
        with mock.patch.object(doctor, "run", lambda k: list(self.findings)):
            rc, out = _cli("--home", str(self.home.root), "doctor", *extra)
        self.assertEqual(rc, 1, "an error finding must exit 1")
        return out

    def test_default_collapses_repeats_with_a_count(self) -> None:
        out = self._run()
        self.assertIn("schedule.skipping", out)
        self.assertIn("×3", out, "three skips must collapse to one counted line")
        # the folded messages do not each get their own line
        self.assertEqual(out.count("skip A") + out.count("skip B") + out.count("skip C"), 1,
                         "the default printed the repeats instead of collapsing them")
        self.assertIn("fix:", out, "a check with a known remedy must name it")
        self.assertIn("code.dirty", out)

    def test_detail_restores_one_line_per_finding(self) -> None:
        out = self._run("--detail")
        self.assertIn("skip A", out)
        self.assertIn("skip B", out)
        self.assertIn("skip C", out)
        self.assertNotIn("×3", out, "--detail must not collapse")

    def test_full_is_the_most_verbose_text_form(self) -> None:
        out = self._run("--full")
        self.assertIn("skip A", out)
        self.assertIn("skip C", out)

    def test_info_findings_do_not_print_as_errors(self) -> None:
        """Measured live 2026-12-08: nine `smoke.retired` rows (severity `info`) collapsed into a
        line printed `ERR smoke.retired ×9` — the group severity was WARN-only-if-all-warning,
        so informational findings wore the error marker. Info is not an error and must not
        render as one."""
        self.findings = [
            {"severity": "info", "check": "smoke.retired", "message": "retired A"},
            {"severity": "info", "check": "smoke.retired", "message": "retired B"},
        ]
        with mock.patch.object(doctor, "run", lambda k: list(self.findings)):
            rc, out = _cli("--home", str(self.home.root), "doctor")
        self.assertEqual(rc, 0, "info findings are not errors")
        line = next(l for l in out.splitlines() if "smoke.retired" in l)
        self.assertTrue(line.startswith("INFO"), f"info group must not print ERR: {line!r}")

    def test_json_is_the_full_structure(self) -> None:
        with mock.patch.object(doctor, "run", lambda k: list(self.findings)):
            rc, out = _cli("--home", str(self.home.root), "doctor", "--json")
        self.assertEqual(rc, 1)
        payload = json.loads(out)
        self.assertEqual(payload["errors"], 1)
        self.assertEqual(len(payload["findings"]), 4)


class MergeAuditGraduation(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Home(Path(tempfile.mkdtemp()))
        self.k = Kernel(self.home, actor="chair", readonly=False)
        self.k.auth.init_chair_key()

    def tearDown(self) -> None:
        self.k.close()

    def test_graduation_item_reads_as_a_review_not_an_empty_merge(self) -> None:
        workspace.queue_merge_audit(self.k.home.runtime_dir, {
            "repo": "skill:acme/reporter", "branch": "graduate/skill/reporter",
            "commit": "", "work_id": None, "kind": "graduation",
            "candidate": {"kind": "skill", "name": "reporter", "score": 0.9,
                          "runs": 12, "proposed": "skill:acme/reporter"},
            "note": "cap graduate: skill reporter score=0.9 runs=12"})
        rc, out = _cli("--home", str(self.home.root), "merge-audit", "list")
        self.assertEqual(rc, 0, out)
        self.assertIn("GRADUATION REVIEW", out)
        self.assertIn("reporter", out)
        self.assertNotIn("0 path(s)", out,
                         "a graduation review must not render as an empty git merge")


if __name__ == "__main__":
    unittest.main()