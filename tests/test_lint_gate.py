"""`holon/integrity/lint_gate.py` — the post-run dept_lint diff gate (Wave-3 C.3).

The gate's whole contract is the diff: errors that were already there are not
the run's fault, and an error that appears during the run is. These tests pin
all three arms — ignored pre-existing, failing new, cleanly reported resolved —
against a real `dept_lint.lint_scope` over a scratch holding repo, so the gate
is exercised through the same code path the Wave-3 wire-in will call.
"""

import tempfile
import unittest
from pathlib import Path

from holon.integrity import lint_gate

CHECKS = """\
[[checks]]
id = "required-readme"
kind = "file_exists"
paths = ["REQUIRED.md"]
"""


def _home(with_checks: bool = True, with_file: bool = False) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="holon-lintgate-"))
    home = tmp / "home"
    repo = home / "holding"
    repo.mkdir(parents=True)
    if with_checks:
        (repo / "checks.toml").write_text(CHECKS)
    if with_file:
        (repo / "REQUIRED.md").write_text("# required\n")
    return home


class LintGate(unittest.TestCase):
    def test_a_pre_existing_error_does_not_fail_the_gate(self):
        home = _home(with_file=False)          # the error is already there
        base = lint_gate.capture_lint_baseline(home, "holding")
        self.assertEqual(base.error_count, 1, "fixture sanity: one lint error exists")
        diff = lint_gate.diff_lint_post_run(home, "holding", base)
        self.assertTrue(diff.passed)
        self.assertEqual(diff.new_errors, [])
        self.assertEqual(diff.pre_existing_count, 1)
        self.assertEqual(diff.post_error_count, 1)

    def test_a_newly_introduced_error_fails_closed_with_context(self):
        home = _home(with_file=True)           # baseline: clean
        base = lint_gate.capture_lint_baseline(home, "holding")
        self.assertEqual(base.error_count, 0)
        (home / "holding" / "REQUIRED.md").unlink()   # the run deletes it
        diff = lint_gate.diff_lint_post_run(home, "holding", base)
        self.assertFalse(diff.passed)
        self.assertEqual(len(diff.new_errors), 1)
        f = diff.new_errors[0]
        self.assertEqual(f["rule_id"], "dept.holding.check.required-readme")
        self.assertEqual(f["path"], "REQUIRED.md")
        self.assertTrue(f["why"], "the failure must say why")
        self.assertTrue(f["fix_hint"], "the failure must say how to fix it")
        self.assertIn("context_refs", f, "the envelope carries context_refs (possibly empty)")

    def test_a_resolved_error_is_reported_and_passes(self):
        home = _home(with_file=False)          # baseline: one error
        base = lint_gate.capture_lint_baseline(home, "holding")
        (home / "holding" / "REQUIRED.md").write_text("# restored\n")
        diff = lint_gate.diff_lint_post_run(home, "holding", base)
        self.assertTrue(diff.passed, "fixing a pre-existing error is not a gate event")
        self.assertEqual(diff.new_errors, [])
        self.assertEqual(diff.resolved_errors,
                         [("dept.holding.check.required-readme", "REQUIRED.md")])
        self.assertEqual(diff.post_error_count, 0)

    def test_diff_lint_accepts_a_bare_key_set_and_a_dict_baseline(self):
        home = _home(with_file=True)
        base = lint_gate.capture_lint_baseline(home, "holding")
        # the wire-in may hold the baseline across a process boundary: dict form
        diff = lint_gate.diff_lint(home, "holding", base.to_dict())
        self.assertTrue(diff.passed)
        # ...or a caller may hand the raw key set the snapshot produced
        keys = {tuple(e) for e in base.to_dict()["errors"]}
        diff2 = lint_gate.diff_lint_post_run(home, "holding", keys)
        self.assertTrue(diff2.passed)
        self.assertEqual(diff2.pre_existing_count, 0)

    def test_no_baseline_fails_closed_on_every_existing_error(self):
        home = _home(with_file=False)
        diff = lint_gate.diff_lint(home, "holding")   # pre_errors=None -> empty baseline
        # capture-then-diff in one call still sees the error as pre-existing
        self.assertTrue(diff.passed)
        # but a caller that passes an EMPTY set explicitly gets the fail-closed answer
        diff2 = lint_gate.diff_lint_post_run(home, "holding", set())
        self.assertFalse(diff2.passed)
        self.assertEqual(len(diff2.new_errors), 1)


if __name__ == "__main__":
    unittest.main()
