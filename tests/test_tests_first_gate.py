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

class TheGateSaysWhenItCouldNotLookCase(unittest.TestCase):
    """A gate that is green when it could not read git is worse than one that fails.

    MEASURED LIVE 2026-11-23: `python3 tools/tests_first_gate.py --commit HEAD~9999` -- a ref that
    does not exist -- printed **"tests-first: ok (0 files checked)"** and exited **0**. The cause:
    `changed_files` returned `[]` on the git error, and `audit([])` answers True because no code was
    touched. A human running the gate before believing law 9 held got the same sentence as a real
    pass.

    This is the shape the ledger keeps finding, in its purest form: a tool that reports success for
    a refusal. The fix separates the two answers -- None means "git could not answer", [] means "the
    commit touched nothing" -- and exits 2 for the first, so a caller that treats any nonzero as
    failure is right and one that prints the message knows which to print.
    """

    def test_a_ref_git_cannot_resolve_is_not_a_pass(self):
        self.assertIsNone(gate.changed_files("HEAD~99999"),
                          "an unreadable ref must be None, not an empty file list")
        self.assertIsNone(gate.changed_files("no-such-ref-at-all"))

    def test_the_command_exits_two_when_git_cannot_answer(self):
        p = subprocess.run([sys.executable, "tools/tests_first_gate.py", "--commit", "HEAD~99999"],
                           capture_output=True, text=True, cwd=gate.REPO)
        self.assertEqual(p.returncode, 2,
                         "2 means 'the question was not asked'; 0 would read as a pass")
        self.assertNotIn("ok", p.stdout, "a refusal must never print the pass line")
        self.assertIn("could not read", p.stderr)

    def test_a_real_commit_still_passes_and_names_itself(self):
        p = subprocess.run([sys.executable, "tools/tests_first_gate.py", "--commit", "HEAD"],
                           capture_output=True, text=True, cwd=gate.REPO)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("ok", p.stdout)
        self.assertIn("HEAD", p.stdout, "the output must say WHAT was checked, not only that it passed")

    def test_an_explicit_list_is_labelled_as_one(self):
        p = subprocess.run([sys.executable, "tools/tests_first_gate.py", "--files", "docs/REGRESSION.md"],
                           capture_output=True, text=True, cwd=gate.REPO)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("explicit list", p.stdout,
                      "a bare run checks HEAD; a human asking about uncommitted work must see which")
