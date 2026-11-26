"""A `__main__` block with a definition below it drops that definition when the file runs itself.

D1, measured at HEAD. `python3 tests/test_demotion_reroute.py` ran **4** tests while
`python3 -m unittest tests.test_demotion_reroute` ran **8**: the `unittest.main()` sat at line 153,
between the demotion-half class and the grant-half class, so the four guards for the grant-side
frozen-snapshot rule -- the half that had no caller and shipped 392 of 392 rows still naming the
Chair after the CEO reached G3 -- died in the file's own invocation mode, and nobody noticed,
because discovery's 8 stayed green.

The same shape was live in 34 of ~130 test files. The predicate is narrow on purpose: an ordinary
`unittest.main()` mid-file leaves nothing below it, so this fires only where a definition is
actually being lost.
"""
import pathlib
import subprocess
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent


class TheMainBlockIsTheLastThingInTheFile(unittest.TestCase):
    MAIN = 'if __name__ == "__main__":'

    def _dropped_below_main(self, p):
        """The line numbers of every definition that a direct run of `p` never reaches.

        THE FIRST `__main__` BLOCK IS THE ONE THAT EXITS. `unittest.main()` calls
        `sys.exit()`, so a direct run stops at the first one and everything below it --
        including any later `__main__` block -- never executes. My first version read the
        LAST block, and MEASURED on `tests/test_variation.py` it was blind: the file carried
        two blocks (lines 646 and 1171) with 9 classes between them, and the guard reported
        clean on a file where 21 of 71 tests were unreachable. Fixing the population made
        direct run 71 against discovery's 71.
        """
        lines = p.read_text().split("\n")
        hits = [i for i, l in enumerate(lines) if self.MAIN in l]
        if not hits:
            return []
        j = hits[0] + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if lines[j].strip() == "import unittest":
            j += 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if lines[j].strip() == "unittest.main()" or lines[j].strip().startswith("unittest.main("):
            j += 1
        return [k for k, l in enumerate(lines[j:], start=j + 1)
                if l.startswith("class ") or l.startswith("def ")]

    def test_no_definition_sits_below_a_main_block(self):
        offenders = []
        for p in sorted((REPO / "tests").glob("test_*.py")):
            dropped = self._dropped_below_main(p)
            if dropped:
                offenders.append(f"{p.name}: {len(dropped)} definition(s) below the __main__ block, "
                                 f"first at line {dropped[0]}")
        self.assertEqual(offenders, [],
                         "a definition below a __main__ block never runs when the file is executed: "
                         + "; ".join(offenders))

    def test_the_file_that_was_hit_runs_both_modes_alike(self):
        """The behavioural half, on the file the defect was measured in.

        THE INVARIANT IS THE COUNT, NOT THE COUNT'S VALUE. This asserted `"Ran 8 tests"`, the
        number measured when the defect was found -- and a hardcoded expectation is a guard that
        goes RED THE DAY THE DEFECT IS FIXED, which is exactly what happened: the mid-file block
        was moved out of `tests/test_demotion_reroute.py`, direct runs went 8 -> 12, and this guard
        failed on a healthy tree. Self-derive both counts and compare them, because "direct runs
        everything discovery runs" is the property and 8 was only ever a sample of it.
        """
        p = REPO / "tests" / "test_demotion_reroute.py"
        import os
        import re
        env = dict(os.environ, PYTHONPATH=str(REPO))
        direct = subprocess.run([sys.executable, str(p)], capture_output=True, text=True,
                                cwd=str(REPO), env=env)
        # unittest writes its results to STDERR by default, so the count is on the wrong stream
        # unless you know that -- and a guard that reads the wrong stream fails on a green run.
        got = [l for l in (direct.stdout + direct.stderr).split("\n") if l.startswith("Ran ")]
        listed = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(REPO / "tests"),
                                 "-t", str(REPO), "-p", p.name], capture_output=True, text=True,
                                cwd=str(REPO), env=env)
        found = [l for l in (listed.stdout + listed.stderr).split("\n") if l.startswith("Ran ")]

        def _n(lines):
            m = re.search(r"Ran (\d+) test", "\n".join(lines))
            self.assertIsNotNone(m, f"no test count in the run's own output: {lines}")
            return int(m.group(1))
        self.assertGreater(_n(found), 0, "the file has tests, so discovery must report some")
        self.assertEqual(_n(got), _n(found),
                         f"direct invocation must run every test discovery runs: {got} vs {found}")


if __name__ == "__main__":
    unittest.main()
