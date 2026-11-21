"""The command a body is handed must reach the kernel that prepared its run.

`briefs.holon_command` returned `shutil.which("holon")` unconditionally. An installed launcher is a
shim that hard-codes its own checkout and PREPENDS it to `PYTHONPATH`, so a body running it while
the kernel was imported from another tree talks to a different Holon.

Measured 2026-11-21: any worktree carrying a new memory migration failed
`tests.test_adapters.SupervisorConformance` with

    RuntimeError: this instance was migrated by a newer Holon
    (unknown memory migrations: 0011_dream_lease.sql)

The conformance body shells out to `holon` exactly as a real body does, so the defect was on the
production path and not only in the test. The guard compares the two roots rather than asserting a
literal command, because which form is correct depends on where the launcher points.
"""
import shutil
import unittest
from pathlib import Path
from unittest import mock

from holon.execution import briefs

REPO = Path(__file__).resolve().parent.parent


class TheKernelCommandReachesThisKernel(unittest.TestCase):

    def test_a_launcher_elsewhere_is_not_used(self):
        """A launcher that resolves to another tree would run another Holon."""
        elsewhere = "/somewhere/else/bin/holon"
        with mock.patch.object(briefs.shutil, "which", return_value=elsewhere):
            cmd = briefs.holon_command(mock.Mock(root="/h"))
        self.assertNotIn(elsewhere, cmd,
                         "the body was handed a launcher from another checkout: it would run "
                         "that Holon against this kernel's database")
        self.assertIn("-m holon", cmd, "and no fallback command was offered")

    def test_the_running_checkouts_own_launcher_is_used(self):
        """When the launcher IS this tree's, it stays -- no behaviour change on an install."""
        mine = str(REPO / "bin" / "holon")
        with mock.patch.object(briefs.shutil, "which", return_value=mine):
            cmd = briefs.holon_command(mock.Mock(root="/h"))
        self.assertIn(mine, cmd, "the tree's own launcher should still be preferred")

    def test_no_launcher_falls_back_to_the_module(self):
        with mock.patch.object(briefs.shutil, "which", return_value=None):
            cmd = briefs.holon_command(mock.Mock(root="/h"))
        self.assertIn("-m holon", cmd)

    def test_the_live_instance_agrees_with_itself(self):
        """The real environment: whatever this test run would hand a body must resolve to the
        tree the test is running from, or the conformance suite is red again."""
        import sys
        cmd = briefs.holon_command(mock.Mock(root="/h"))
        if "-m holon" in cmd:
            return                      # module form: PYTHONPATH decides, and kernel_env sets it
        root = Path(shlex_split_command(cmd)).resolve().parent.parent
        self.assertEqual(root, REPO,
                         f"the command reaches {root}, not this checkout ({REPO}): a body would "
                         f"run a different Holon against this kernel's database")


def shlex_split_command(cmd: str) -> str:
    import shlex
    return shlex.split(cmd)[0]
