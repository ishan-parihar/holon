"""`cd "$HOLON_HOME/<dept>" && python3 scripts/x.py` must resolve against the LIVE home.

THE MEASURED DEFECT (v2.1.2, live `schedule.dead` x3). The command-resolution gate dropped any
segment containing a quote, so `cd "$HOLON_HOME/departments/career-pipeline"` never moved the
cwd; the following `python3 scripts/daily_apply_digest.py` was then checked against the wrong
directory and three enabled career-pipeline schedules read dead on scripts that exist. The gate
now parses quoted segments with `shlex` and expands `$HOLON_HOME`/`${HOLON_HOME}` against the
home the caller holds — while a genuinely missing script still fails closed.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from holon.core.paths import Home
from holon.execution import service as svc


def _dept_home(tmp: str) -> Home:
    """A minimal instance root carrying the career-pipeline script shape."""
    dept = Path(tmp) / "departments" / "career-pipeline" / "scripts"
    dept.mkdir(parents=True)
    (dept / "daily_apply_digest.py").write_text("print('ok')\n")
    (dept / "reply_joiner.py").write_text("print('ok')\n")
    return Home(root=Path(tmp))


class HolonHomeExpansionCase(unittest.TestCase):
    """The rule itself, with a temp instance behind it."""

    def test_the_measured_command_resolves(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = _dept_home(tmp)
            cmd = ('cd "$HOLON_HOME/departments/career-pipeline" && '
                   "python3 scripts/daily_apply_digest.py")
            self.assertTrue(svc.command_resolves(cmd, home))
            self.assertIsNone(svc.unresolved_command_token(cmd, home))

    def test_the_brace_form_and_single_quotes_resolve_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = _dept_home(tmp)
            for cmd in (
                'cd "${HOLON_HOME}/departments/career-pipeline" && python3 scripts/reply_joiner.py',
                "cd '$HOLON_HOME/departments/career-pipeline' && python3 scripts/reply_joiner.py",
                'cd "$HOLON_HOME/departments/career-pipeline" && python3 scripts/daily_apply_digest.py',
            ):
                self.assertTrue(svc.command_resolves(cmd, home), cmd)

    def test_a_missing_script_still_fails_closed(self):
        """The fix must not weaken the gate: a script that is not there is still refused,
        and the refusal names the script, resolved under the expanded cd target."""
        with tempfile.TemporaryDirectory() as tmp:
            home = _dept_home(tmp)
            cmd = ('cd "$HOLON_HOME/departments/career-pipeline" && '
                   "python3 scripts/gone.py")
            self.assertFalse(svc.command_resolves(cmd, home))
            self.assertEqual(svc.unresolved_command_token(cmd, home), "scripts/gone.py")

    def test_a_missing_program_behind_the_quoted_cd_is_still_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = _dept_home(tmp)
            cmd = 'cd "$HOLON_HOME/departments/career-pipeline" && /no/such/binary --flag'
            self.assertFalse(svc.command_resolves(cmd, home))
            self.assertEqual(svc.unresolved_command_token(cmd, home), "/no/such/binary")

    def test_the_env_fallback_resolves_when_no_home_is_threaded(self):
        """`home=None` reads HOLON_HOME from the process env — the doctor/CLI path."""
        with tempfile.TemporaryDirectory() as tmp:
            _dept_home(tmp)
            cmd = ('cd "$HOLON_HOME/departments/career-pipeline" && '
                   "python3 scripts/daily_apply_digest.py")
            with mock.patch.dict(os.environ, {"HOLON_HOME": tmp}):
                self.assertTrue(svc.command_resolves(cmd))

    def test_an_unexpandable_cd_leaves_relative_paths_to_the_shell(self):
        """`cd "$SOMEWHERE_ELSE/x"` cannot be read: the cwd is UNKNOWN, so a relative script
        is not guessed at — but an absolute missing program is still refused."""
        cmd = 'cd "$UNSET_VAR_9F3K/x" && python3 scripts/anything.py'
        self.assertTrue(svc.command_resolves(cmd))
        cmd2 = 'cd "$UNSET_VAR_9F3K/x" && /no/such/binary'
        self.assertFalse(svc.command_resolves(cmd2))

    def test_a_quoted_path_with_spaces_is_one_argument(self):
        with tempfile.TemporaryDirectory() as tmp:
            dept = Path(tmp) / "departments" / "career pipeline" / "scripts"
            dept.mkdir(parents=True)
            (dept / "tool.py").write_text("print('ok')\n")
            home = Home(root=Path(tmp))
            cmd = 'cd "$HOLON_HOME/departments/career pipeline" && python3 scripts/tool.py'
            self.assertTrue(svc.command_resolves(cmd, home))

    def test_existing_rules_still_hold(self):
        """Regression rail: nothing the old gate caught may slip through."""
        self.assertTrue(svc.command_resolves("cd /opt && ls"))
        self.assertFalse(svc.command_resolves("cd /tmp && /no/such/binary --flag"))
        self.assertFalse(svc.command_resolves(f"{sys.executable} /gone/script.py"))
        self.assertIsNone(svc.unresolved_command_token("echo hi > /tmp/x"))
        self.assertIsNone(svc.unresolved_command_token("echo $(date)"))


if __name__ == "__main__":
    unittest.main()
