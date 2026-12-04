"""Guard for the fast-suite split (Wave 1): the script exists, runs, and its denylist is real.

`tools/test-fast.sh` is the <30s suite; the full E2E suite stays `unittest discover`. This guard
keeps the denylist honest -- a name that is not a real module would silently skip nothing and
hide the rot -- without running the (slow) fast suite itself.
"""

import os
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "test-fast.sh"


class TestSplit(unittest.TestCase):
    def test_script_exists_and_is_executable(self):
        self.assertTrue(SCRIPT.is_file(), "tools/test-fast.sh is missing")
        self.assertTrue(os.access(SCRIPT, os.X_OK), "tools/test-fast.sh is not executable")

    def test_slow_denylist_names_only_real_modules(self):
        m = re.search(r'^SLOW="([^"]*)"', SCRIPT.read_text(), re.M)
        self.assertIsNotNone(m, "the SLOW denylist line is missing")
        names = m.group(1).split()
        self.assertTrue(names, "the denylist is empty")
        for mod in names:
            self.assertTrue((REPO / "tests" / f"{mod}.py").is_file(),
                            f"denylisted module {mod!r} is not a real test file")


if __name__ == "__main__":
    unittest.main()