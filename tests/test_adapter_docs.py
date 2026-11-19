"""The docs' adapter claims must match what the tree actually ships (audit A1/A2; register H24).

The README said "any of the four below works the same way" above a SIX-row table, and `install.py`'s
runbook said "all four are public" while omitting `adapters/deepseek-harness`. Both are cold-start
defects in the strict sense: a reader who trusts the prose counts four installers, finds six rows,
and cannot tell which of them has an `install.py` at all.

The fix is the docs. This is the guard that keeps them true: the prose count, the table, and the
installer files are read from the tree and compared, so adding an adapter without updating the
sentence fails here rather than in a person's first ten minutes.
"""

import re
import unittest
from pathlib import Path

DIST = Path(__file__).resolve().parents[1]


def _installers() -> set[str]:
    return {p.parent.name for p in (DIST / "adapters").glob("*/install.py")}


def _drivers() -> set[str]:
    return {p.parent.name for p in (DIST / "adapters").glob("*/driver.toml")}


class TheProseMatchesTheTree(unittest.TestCase):
    def setUp(self):
        self.readme = (DIST / "README.md").read_text()
        self.install = (DIST / "install.py").read_text()

    def test_the_readme_names_every_installer(self):
        for name in sorted(_installers()):
            self.assertIn(f"adapters/{name}", self.readme,
                          f"{name} ships an installer and the README never names it")

    def test_the_readme_states_the_installer_count_and_it_is_right(self):
        # "Five of the six ship an installer" -- the digits are read from the sentence, the truth
        # from the tree, and the two must agree.
        m = re.search(r"(\w+) of the (\w+) ship an installer", self.readme)
        self.assertIsNotNone(m, "the README must say how many adapters install and how many exist")
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
                 "seven": 7, "eight": 8, "nine": 9, "ten": 10}
        claimed_installers = words.get(m.group(1).lower(), int(m.group(1)) if m.group(1).isdigit() else -1)
        claimed_total = words.get(m.group(2).lower(), int(m.group(2)) if m.group(2).isdigit() else -1)
        self.assertEqual(claimed_installers, len(_installers()),
                         f"the README says {m.group(1)} install, the tree has {len(_installers())}")
        self.assertEqual(claimed_total, len(_drivers()),
                         f"the README says {m.group(2)} adapters, the tree has {len(_drivers())}")

    def test_no_row_claims_an_installer_that_does_not_exist(self):
        """The one-directional form of the defect this file exists for.

        A row that says "installer + driver" for an adapter with no `install.py` tells the reader to
        run a file that is not there. The reverse is fine: a row that says only "driver only" for an
        adapter that also ships an installer is merely terse, and the sentence above the table names
        the five anyway.
        """
        for line in self.readme.splitlines():
            if not line.startswith("| `adapters/"):
                continue
            name = line.split("`adapters/")[1].split("`")[0]
            if "installer + driver" in line:
                self.assertIn(name, _installers(),
                              f"{name}: the table says it installs, but there is no install.py")

    def test_the_runbook_lists_every_installer(self):
        for name in sorted(_installers()):
            self.assertIn(f"adapters/{name}/install.py", self.install,
                          f"{name} has an installer and the runbook's first step omits it")

    def test_the_runbook_states_the_count_and_it_is_right(self):
        m = re.search(r"\((\w+) ship an installer", self.install)
        self.assertIsNotNone(m, "the runbook must say how many adapters install")
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
        claimed = words.get(m.group(1).lower(), -1)
        self.assertEqual(claimed, len(_installers()),
                         f"the runbook says {m.group(1)}, the tree has {len(_installers())}")

    def test_the_runbook_does_not_claim_a_number_it_never_defined(self):
        """'all four are public' was the original wording: a number with no sentence behind it."""
        self.assertNotRegex(self.install, r"all four are public",
                            "a bare count that drifts is worse than no count")