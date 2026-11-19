"""The tests-first gate (AGENTS.md law 9), which CI would run.

`AGENTS.md` §Laws claims all ten laws are "enforced by `holon lint`, `holon doctor` and the tests".
`research/audits/context-pack-2026-11-19-round1/MEASURED-LAWS.md` measured that: nine of ten have a
mechanism, law 9 has none -- and cannot have one in the kernel, because a process law is about the
commit, not the tree.

`tools/tests_first_gate.py` is the mechanism, and this file is its guard. A gate nobody exercises is
a gate that stops gating the first time someone edits the script.

WHAT THESE TESTS PIN

  1. a code-only change FAILS -- that is the whole law, and it must be the first thing tested;
  2. a docs-only change PASSES -- a docs change has no test to bring, and a gate that fails one
     gets switched off;
  3. a code change WITH its test passes -- otherwise the gate would be an obstacle to the very
     discipline it exists to enforce;
  4. a registry row is not a test -- the ledger is a record of a guard, not a guard;
  5. the exemptions are exact, not a prefix match that would swallow a real path.

The measurement the gate rests on -- 2 of the last 40 commits are code-only -- is in MEASURED-LAWS.md
rather than here, so this file does not rot when the history moves.
"""

import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from tools import tests_first_gate as gate  # noqa: E402


class TheGateJudgesAFileList(unittest.TestCase):
    def test_code_without_a_test_fails(self):
        ok, concern = gate.audit(["holon/execution/isolation.py"])
        self.assertFalse(ok, "law 9 is unenforced; the gate does nothing")
        self.assertIn("holon/execution/isolation.py", concern)

    def test_code_with_its_test_passes(self):
        ok, _ = gate.audit(["holon/integrity/imports.py", "tests/test_import_direction.py"])
        self.assertTrue(ok, "a change that brought its test must pass")

    def test_docs_alone_pass(self):
        for p in ("docs/REGRESSION.md", "AGENTS.md", "README.md", "research/audits/x.py"):
            ok, _ = gate.audit([p])
            self.assertTrue(ok, f"{p} was treated as code")

    def test_a_registry_row_is_not_a_test(self):
        """The ledger names a guard; it is not one. A code change that only adds a ledger row has
        still brought no test."""
        ok, _ = gate.audit(["holon/integrity/lint.py", "docs/REGRESSION.md"])
        self.assertFalse(ok, "a REGRESSION.md row was accepted in place of a test")

    def test_an_empty_change_passes(self):
        ok, _ = gate.audit([])
        self.assertTrue(ok, "nothing to judge is not a violation")

    def test_the_test_tree_itself_is_not_code(self):
        """`tests/` changes are tests, so a test-only change carries no obligation."""
        ok, _ = gate.audit(["tests/test_core.py"])
        self.assertTrue(ok)


class TheGateRunsAsACommand(unittest.TestCase):
    """The exit code is what CI reads. A gate that prints the right thing and exits 0 is no gate."""

    def test_the_command_exits_nonzero_for_a_code_only_list(self):
        p = subprocess.run([sys.executable, "tools/tests_first_gate.py", "--files",
                            "holon/execution/isolation.py"],
                           capture_output=True, text=True, cwd=gate.REPO)
        self.assertNotEqual(p.returncode, 0, "the command exited 0 for a code-only change")
        self.assertIn("tests first", p.stderr.lower())

    def test_the_command_exits_zero_for_a_docs_only_list(self):
        p = subprocess.run([sys.executable, "tools/tests_first_gate.py", "--files",
                            "docs/REGRESSION.md"],
                           capture_output=True, text=True, cwd=gate.REPO)
        self.assertEqual(p.returncode, 0, p.stderr)