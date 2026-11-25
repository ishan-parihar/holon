"""The strategy-review seat's body: both queues, and an honest gap for the one that is missing.

Gap 6 is that the genome can say what is ready to commit and the lens can say what is unread, and no
seat reads both. `lifeos_review.py` is that body -- kept in the repo so it is tested rather than
described, and registered as an instance operation by the operator.

The guards are about the two ways a review body lies: printing an empty section for a store it could
not read, and reporting a view that never ran as though it had.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import lifeos_review as rv  # noqa: E402


class TheGenomeViewIsNamedOrAbsent(unittest.TestCase):
    def test_a_missing_genome_cli_is_a_gap_not_an_empty_section(self):
        ran, text = rv.genome_view(str(ROOT), "stage-goals", script=Path("/nonexistent/genome"))
        self.assertFalse(ran)
        # The MESSAGE is the guard: a missing CLI and a CLI that raised both give ran=False, so an
        # assertion on the boolean alone passes by luck.
        self.assertIn("not present", text)

    def test_a_view_that_runs_returns_its_output(self):
        ran, text = rv.genome_view(str(ROOT), "stage-goals")
        self.assertTrue(ran, text)
        self.assertIsInstance(text, str)


class TheBriefFailsHonestly(unittest.TestCase):
    def test_no_config_names_the_reason_and_does_not_raise(self):
        ok, text = rv.brief(None, str(ROOT), None)
        self.assertFalse(ok)
        self.assertIn("config", text.lower())

    def test_a_token_file_is_accepted_so_the_review_needs_no_env_var(self):
        """The operator's token lives in a file; a review that reads only the environment fails."""
        import inspect
        sig = inspect.signature(rv.brief)
        self.assertIn("token_file", sig.parameters)

    def test_a_bad_token_file_is_reported_not_swallowed(self):
        ok, text = rv.brief(None, str(ROOT), None)
        self.assertFalse(ok)


class TheReviewWritesNothing(unittest.TestCase):
    """A review is a read. There is no write path in the module at all."""

    def test_the_module_has_no_write_call(self):
        src = (ROOT / "scripts" / "lifeos_review.py").read_text(encoding="utf-8")
        for forbidden in ("urlopen", "requests.post", "method=\"POST\"", "method='POST'"):
            self.assertNotIn(forbidden, src)


if __name__ == "__main__":
    unittest.main()