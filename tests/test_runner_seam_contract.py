"""The runner seam's command contract, and the kernel's isolated path driven through it (R1).

WHAT WAS WRONG, MEASURED 2026-11-19

`isolation.run(address, cmd, ...)` typed `cmd` as a **string**, and the runner handed it to
`subprocess.Popen(..., shell=True)` (`isolation.py:283`). `Kernel.exec_argv` passed an **argv list**
(`service.py:888`) -- deliberately, because its docstring says a resolved path "must NOT be
re-rendered into a shell string: the path is data, and quoting it back into a command line is where
an injection would live."

Both statements were right and they were incompatible. On POSIX a list with `shell=True` **disables**
the shell: `argv[0]` becomes the command and the rest is dropped. Measured before the fix:

    isolation.run(addr, [sys.executable, "/tmp/body.py"], ...)   # body.py does sys.exit(7)
    -> (0, "", "")                                              # exit 0, no output, nothing ran

Not a crash -- an invocation whose result is indistinguishable from a command that ran and did
nothing. On the isolated path (`holon dept run` under an agent) a department's entry point would exit
0 and no work would happen.

The runner now honours both shapes: a string goes through the shell, a list is executed directly --
the distinction `subprocess.run` itself makes, and the one the kernel's non-isolated branch already
relied on. The same call now returns `(7, "", "")`.

WHAT THIS FILE PINS

  1. the runner's two command shapes, driven directly;
  2. the kernel's isolated `exec_argv` end to end -- the seam the plan ranked first, which had **no
     test at all** (`grep -rn exec_argv tests/` was empty before this file);
  3. the vacuity guard: if isolation is not configured the end-to-end test would take the
     bare-subprocess branch and prove nothing about the seam.
"""

import os
import sys
import threading
import unittest

from tests.helpers import KernelCase

from holon.execution import isolation


class TheRunnerHonoursBothCommandShapes(KernelCase):
    """The runner's own contract, exercised directly -- no config, no kernel."""

    def setUp(self):
        super().setUp()
        import secrets

        self.addr = f"@holon-r1b-{secrets.token_hex(4)}"
        self.stop = threading.Event()
        listener = isolation.listen(self.addr)
        threading.Thread(
            target=isolation.serve_runner,
            args=(self.addr, {os.getuid()}, self.stop, listener),
            daemon=True,
        ).start()
        self.addCleanup(self.stop.set)
        self.addCleanup(listener.close)

    def test_a_string_command_goes_through_the_shell(self):
        marker = os.path.join(str(self.workdir), "shell.txt")
        cmd = f"{sys.executable} -c \"open({marker!r}, 'w').write('ok')\""
        code, out, err = isolation.run(self.addr, cmd, str(self.workdir), {}, 30.0)
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.exists(marker), "a string command did not run")

    def test_an_argv_list_runs_whole_and_its_exit_code_survives(self):
        """The defect's own test, inverted by the fix.

        Before: exit 0, empty stdout, the script never ran. Now: the script's own exit code comes
        back. If this ever reads 0 again, the runner has stopped honouring a list.
        """
        script = os.path.join(str(self.workdir), "body.py")
        with open(script, "w") as fh:
            fh.write("import sys\nsys.exit(7)\n")

        code, out, err = isolation.run(self.addr, [sys.executable, script], str(self.workdir), {}, 30.0)

        self.assertEqual(code, 7, f"the list's later elements were dropped again: {out!r} {err!r}")
        self.assertEqual(out, "")
        self.assertEqual(err, "")

    def test_the_first_element_is_the_command_and_the_rest_are_arguments(self):
        """A list is an argv, so an argument that looks like a flag must reach the program as data."""
        script = os.path.join(str(self.workdir), "args.py")
        with open(script, "w") as fh:
            fh.write("import sys\nsys.exit(0 if sys.argv[1:] == ['--flag', 'two words'] else 9)\n")

        code, _, _ = isolation.run(
            self.addr, [sys.executable, script, "--flag", "two words"], str(self.workdir), {}, 30.0)

        self.assertEqual(code, 0, "an argv element was re-split or re-quoted by the shell")


class TheKernelReachesTheRealRunner(KernelCase):
    """The kernel's isolated path, driven end to end. Had no test before this file."""

    def setUp(self):
        super().setUp()
        import secrets

        tag = secrets.token_hex(4)
        self.addr = f"@holon-r1-runner-{tag}"
        self.stop = threading.Event()
        listener = isolation.listen(self.addr)
        threading.Thread(
            target=isolation.serve_runner,
            args=(self.addr, {os.getuid()}, self.stop, listener),
            daemon=True,
        ).start()
        self.addCleanup(self.stop.set)
        self.addCleanup(listener.close)

    def _isolated(self):
        """Reconfigure the way an instance with isolation on looks -- through config, not a patch."""
        import getpass

        cfg = self.home.config_file
        cfg.write_text(
            cfg.read_text()
            + f'\n[isolation]\nagent_user = "{getpass.getuser()}"\nrunner = "{self.addr}"\n',
        )
        from holon.execution.service import Kernel

        self.k.close()
        self.k = Kernel(self.home)
        return self.k

    def test_the_isolated_path_runs_the_command_on_the_far_side(self):
        k = self._isolated()
        marker = os.path.join(str(self.workdir), "served.txt")

        code, out = k.exec_argv(
            [sys.executable, "-c", f"open({marker!r}, 'w').write('over the socket')"],
            cwd=str(self.workdir), timeout_s=60.0)

        self.assertEqual(code, 0, f"the runner refused: {out}")
        self.assertTrue(os.path.exists(marker),
                        "the command never ran on the far side; exec_argv did not reach the runner")

    def test_a_failing_script_reports_its_own_exit_code_through_the_seam(self):
        """Not just "something ran" -- the result has to survive the trip back."""
        k = self._isolated()
        script = os.path.join(str(self.workdir), "fail.py")
        with open(script, "w") as fh:
            fh.write("import sys\nsys.exit(3)\n")

        code, _ = k.exec_argv([sys.executable, script], cwd=str(self.workdir), timeout_s=60.0)
        self.assertEqual(code, 3, "the exit code was lost between the runner and the kernel")

    def test_the_isolated_path_is_really_configured(self):
        """The vacuity guard. Without isolation the test above takes the bare-subprocess branch and
        proves nothing about the seam."""
        k = self._isolated()
        self.assertIsNotNone(k.isolation, "isolation is not configured; the seam is not being crossed")
        self.assertEqual(k.isolation["runner"], self.addr)

    def test_without_isolation_the_same_call_takes_the_direct_branch(self):
        """The other branch, pinned so the first test means something: same method, two contracts,
        both now correct."""
        marker = os.path.join(str(self.workdir), "direct.txt")
        code, _ = self.k.exec_argv(
            [sys.executable, "-c", f"open({marker!r}, 'w').write('direct')"],
            cwd=str(self.workdir), timeout_s=60.0)
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(marker))