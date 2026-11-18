"""No test may open a WRITE kernel on a path outside this repository.

Two production outages in one session had the same cause: `tests/test_rule_coupling.py` built a
WRITABLE kernel over the operator's live instance path in `setUp`. `Kernel` defaults to read-write, `connect`
runs `migrate`, and `migrate` executes DDL and stamps the database -- so running the suite migrated
the operator's LIVE instance to whatever schema the checkout happened to carry. The heartbeat then
refused to open its own database and exited 1 every two minutes: no dispatch, no retros, no
incidents, no backup, twice.

Every guard added after the fact tells an agent "use a throwaway home". A guard that READS is the
only kind that survives an agent in a hurry, so this one is static: it scans the suite for the
shape, and fails on the next copy rather than on the next outage.
"""

import re
import unittest
from pathlib import Path

import holon

TESTS = Path(holon.__file__).resolve().parent.parent / "tests"

# `Kernel(Home(<anything absolute>))` without `readonly=True` on the same call.
WRITE_ON_ABSOLUTE = re.compile(r"Kernel\(\s*Home\(\s*(?:Path\(\s*)?[\"'](/[^\"']+)[\"']")

# A home built from a variable is fine: `mktemp` homes are the point.
ALLOWED_HINTS = ("mktemp", "tmp", "self.home", "case.home")


class NoWriteProbe(unittest.TestCase):
    def test_no_test_opens_a_write_kernel_on_an_absolute_path(self):
        offenders = []
        for py in sorted(TESTS.glob("test_*.py")):
            text = py.read_text()
            for lineno, line in enumerate(text.splitlines(), 1):
                for m in WRITE_ON_ABSOLUTE.finditer(line):
                    # read-only is the whole distinction: a reader may look at the live instance
                    window = line[m.end():m.end() + 60]
                    if "readonly=True" in line or "readonly=True" in window:
                        continue
                    offenders.append(f"{py.name}:{lineno}: {line.strip()[:100]}")
        self.assertEqual([], offenders,
                         "a test opens a WRITABLE kernel on an absolute path, so running the suite "
                         "migrates whatever lives there:\n" + "\n".join(offenders))

    def test_the_live_instance_reader_is_the_only_nomination(self):
        """The one legitimate exception, named so it cannot grow silently."""
        text = (TESTS / "test_rule_coupling.py").read_text()
        self.assertIn("readonly=True", text,
                      "the live-instance suite must stay a reader")
        self.assertIn("skipUnless", text,
                      "and must skip cleanly on a machine with no live instance")


if __name__ == "__main__":
    unittest.main()
