"""The published answer contract, kept by every path that can answer.

`EXIT_CODES` (cli.py) is one declaration rendered by three surfaces: `holon help`, `holon help
--json`, and the generated reference in `docs/COMMANDS.md`. It promises exit **2** for a malformed
invocation -- "nothing ran; the usage text names the accepted form" -- and that promise had two
holes, both found by running the commands rather than reading them:

  1. `_parse` keeps it for argparse's own usage errors (29d0a80). A command that raised its own
     usage error did not: `holon dispatch` with no `--as` answered
     `{"error": "ValueError", "message": "--as <emp_id> is required"}` and exited **1**, the code
     that means "the command ran and failed". An agent branching on the code reads a typo in its
     own argv as a server-side fault.
  2. the declaration itself published two of five codes as JSON *strings* (`str(NOTHING)`,
     `str(FORBIDDEN)`), so one field had one type per row and `code == 3` was right or wrong
     depending on which row the caller read.

These guards run the real `main()` on a real initialized instance. They do not call the handler:
the defect is in the mapping from a raise to an exit code, and a test that called `cmd_dispatch`
directly would pass with the mapping still broken.
"""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from .helpers import KernelCase


class AUsageErrorRaisedByACommandIsExitTwo(KernelCase):
    """Finding 1: `dispatch` with no `--as` exited 1; the contract says 2."""

    def _cli(self, *argv):
        """`main()` RETURNS the exit code; only argparse raises SystemExit. Capturing one and not
        the other made a healthy command read as `None` while I wrote this."""
        from holon import cli
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = cli.main(["--home", str(self.home.root), *argv])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_dispatch_without_as_is_a_usage_error(self):
        code, out, _ = self._cli("--json", "dispatch")
        self.assertEqual(code, 2, "a missing required flag is usage: nothing ran")
        payload = json.loads(out)             # the defect also emptied this
        self.assertEqual(payload["error"], "usage",
                         "the caller keys on the error class, never the Python type")
        self.assertIn("--as", payload["message"])

    def test_the_plain_text_path_is_unchanged(self):
        code, out, err = self._cli("dispatch")
        self.assertEqual(code, 2)
        self.assertEqual(out, "", "a non-JSON usage error must not start writing to stdout")
        self.assertIn("--as", err)

    def test_a_lookup_failure_is_still_exit_one(self):
        """The other half of the fence: not every `ValueError` is a usage error.

        If the new class swallowed the generic bucket, every real failure -- a missed lookup, a
        write refused by a rule -- would start answering "your invocation was wrong" and exit 2,
        which is the same defect pointed the other way.
        """
        code, out, _ = self._cli("--json", "run", "log", "run_nope")
        self.assertEqual(code, 1, "a lookup that missed ran, and failed")
        self.assertNotEqual(json.loads(out).get("error"), "usage")


class ThePublishedCodesAreOneType(KernelCase):
    """Finding 3: `holon help --json` published 0,1,2 as ints and 3,4 as strings."""

    def test_every_code_is_an_int(self):
        from holon import cli
        kinds = {type(row[0]).__name__ for row in cli.EXIT_CODES}
        self.assertEqual(kinds, {"int"}, f"EXIT_CODES mixes code types: {kinds}")

    def test_the_codes_are_the_four_the_kernel_returns(self):
        from holon import cli
        self.assertEqual([row[0] for row in cli.EXIT_CODES],
                         [0, 1, 2, cli.NOTHING, cli.FORBIDDEN])

    def test_the_manifest_serves_them_as_numbers(self):
        """The declaration is only half the surface; `help --json` is the other half."""
        from holon import cli
        rows = {r["command"]: r for r in cli.manifest()}
        codes = rows["_globals"]["exit_codes"] if "_globals" in rows else None
        if codes is None:                     # globals are opt-in, and the manifest is the source
            codes = next(r for r in cli.manifest(include_globals=True)
                         if r["command"] == "_globals")["exit_codes"]
        self.assertEqual([type(c["code"]).__name__ for c in codes], ["int"] * len(codes))


if __name__ == "__main__":
    unittest.main()
