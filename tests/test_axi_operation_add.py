"""Phase 4 Task 1c: `operation add` validates --entrypoint vs --command cleanly.

Zero-mock over a real temp $HOLON_HOME. A flag conflict and a malformed address
are usage errors (exit 2) whose message names the exact flag to keep or drop --
not a bare "pass one" that sends a cold agent back to the docs.
"""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from holon import cli
from holon.core.paths import Home
from holon.execution.service import Kernel


def _cli(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = cli.main(list(args))
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 0
    return rc, out.getvalue(), err.getvalue()


class OperationAddValidation(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Home(Path(tempfile.mkdtemp()))
        self.k = Kernel(self.home, actor="chair", readonly=False)
        self.k.auth.init_chair_key()
        self.base = ["--home", str(self.home.root), "operation", "add", "nightly",
                     "--intent", "do the thing", "--dept", "eng"]

    def tearDown(self) -> None:
        self.k.close()

    def test_conflict_names_the_flag_to_keep(self) -> None:
        rc, _out, err = _cli(*self.base, "--entrypoint", "eng:build", "--command", "echo hi")
        self.assertEqual(rc, 2, "a flag conflict is a usage error")
        blob = err + _out
        self.assertIn("--entrypoint", blob)
        self.assertIn("--command", blob)
        self.assertIn("drop", blob.lower(), "the message must say which flag to drop")

    def test_malformed_entrypoint_names_the_form(self) -> None:
        rc, _out, err = _cli(*self.base, "--entrypoint", "no-colon-here")
        self.assertEqual(rc, 2)
        blob = err + _out
        self.assertIn("<dept>:<name>", blob, "the message must state the accepted form")
        self.assertIn("entrypoint", blob)


if __name__ == "__main__":
    unittest.main()