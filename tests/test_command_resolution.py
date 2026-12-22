"""A command body runs through a SHELL, so a leading builtin names no missing program.

THE MEASURED DEFECT (2026-11-18). `command_resolves` asked `shutil.which` about the first
token of a command. Step 1 of the community facilitator cycle is a multi-line shell script
whose first word is `cd`, and `shutil.which("cd")` is `None` -- no PATH entry can ever satisfy
it, because `cd` is a builtin the shell runs itself. The step was refused as "its command does
not resolve on this machine: cd", the schedule that owned it was turned off with that reason,
and the on-failure branch opened a step-3 repair task that then stood open, so every later
firing skipped the cycle.

These tests hold both halves: the builtin-led command RESOLVES, and a program that is genuinely
absent is still refused -- including one hiding behind a builtin, which the old first-token-only
rule could not see at all.
"""

import sys
import tempfile
import unittest
from pathlib import Path

from holon.execution import service as svc
from tests.helpers import KernelCase

SCRIPTED = "[grading]\nnovelty_min_verified = 0\n[autonomy]\nverify_sample_rate = 0\n"


class ResolutionCase(unittest.TestCase):
    """The rule itself, with no instance behind it."""

    def test_a_leading_builtin_is_not_a_missing_program(self):
        # The measured shape. `cd /opt && ls` was refused; the shell runs it.
        self.assertTrue(svc.command_resolves("cd /opt && ls"))
        self.assertTrue(svc.command_resolves("cd /tmp"))
        self.assertTrue(svc.command_resolves("export A=1; echo hi"))
        self.assertTrue(svc.command_resolves("for f in *.txt; do echo $f; done"))

    def test_a_program_that_is_really_missing_is_still_refused(self):
        # The guard is not weakened: every one of these names a program that does not exist.
        self.assertFalse(svc.command_resolves("/no/such/binary --flag"))
        self.assertFalse(svc.command_resolves("holon-no-such-binary-12345"))
        self.assertFalse(svc.command_resolves(""))
        self.assertIsNotNone(svc.unresolved_command_token("holon-no-such-binary-12345"))

    def test_a_program_missing_behind_a_builtin_is_caught(self):
        """The old rule could not see this: it never looked past the first token.

        A builtin-led body is now walked command position by command position, so the missing
        program is named instead of the builtin in front of it.
        """
        self.assertFalse(svc.command_resolves("cd /tmp && /no/such/binary --flag"))
        self.assertEqual(svc.unresolved_command_token("cd /tmp && /no/such/binary --flag"),
                         "/no/such/binary")

    def test_an_interpreters_script_argument_is_still_checked(self):
        # `python3 /gone/script.py` resolved and then failed at fire time; the script beside the
        # interpreter is the argument the command cannot run without.
        self.assertFalse(svc.command_resolves(f"{sys.executable} /gone/script.py"))
        self.assertEqual(svc.unresolved_command_token(f"{sys.executable} /gone/script.py"),
                         "/gone/script.py")
        self.assertTrue(svc.command_resolves(f"{sys.executable} -c 'print(1)'"))

    def test_a_cd_moves_what_a_relative_path_resolves_against(self):
        """The half the builtin fix alone left standing: the gate's cwd is not the command's.

        `cd <dir> && python3 tools/x.py` names a script under `<dir>`. Resolving it against the
        kernel's own cwd refused commands whose files exist -- the facilitator's own step 1 did
        exactly this.
        """
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            (app / "tools").mkdir(parents=True)
            (app / "tools" / "x.py").write_text("print('ok')\n")
            (app / "go.sh").write_text("#!/bin/sh\n")
            self.assertTrue(svc.command_resolves(f"cd {app} && python3 tools/x.py"))
            self.assertTrue(svc.command_resolves(f"cd {app} && ./go.sh"))
            # ... and a relative path that really is gone is still refused, against the cd target.
            self.assertFalse(svc.command_resolves(f"cd {app} && python3 tools/gone.py"))
            self.assertEqual(svc.unresolved_command_token(f"cd {app} && python3 tools/gone.py"),
                             "tools/gone.py")
            self.assertFalse(svc.command_resolves(f"cd {app} && ./gone.sh"))

    def test_a_prefixing_assignment_names_the_program_after_it(self):
        self.assertTrue(svc.command_resolves("PATH=/usr/bin:/bin ls -l"))
        self.assertFalse(svc.command_resolves("PATH=/usr/bin:/bin holon-no-such-binary-12345"))

    def test_the_safety_valves_accept_rather_than_guess(self):
        """A gate whose false positives cancel work must bail on anything it cannot read cleanly.

        A redirection, an unbalanced quote, and a `$(...)` substitution all
        resolve to "the shell decides", not to a refusal.
        """
        for cmd in ("echo hi > /tmp/holon-resolution-probe.txt",
                    "echo hi 2>&1",
                    "echo $(date)"):
            self.assertIsNone(svc.unresolved_command_token(cmd), cmd)

    def test_a_quoted_program_path_is_checked_honestly(self):
        """v2.1.2 narrowed the quote valve: `shlex` reads the segment the way the shell will,
        so a quoted absolute program is a real path check, not an automatic 'shell decides'.
        A quoted path that EXISTS resolves; one that does not is named, like its unquoted twin.
        """
        with tempfile.TemporaryDirectory() as tmp:
            prog = Path(tmp) / "prog with space"
            prog.write_text("#!/bin/sh\n")
            self.assertTrue(svc.command_resolves(f'"{prog}" --flag'))
        self.assertEqual(svc.unresolved_command_token('"/path with space/prog" --flag'),
                         "/path with space/prog")


class ScratchStepCase(KernelCase):
    """THE PROOF: a step whose body begins with `cd` RUNS, in a temp dir, instead of being refused."""

    config = SCRIPTED

    def test_a_cd_leading_script_step_runs(self):
        command = f"cd {self.workdir} && pwd"
        r = self.k.add_script_work("scratch", "prove the builtin fix", command, dept="eng",
                                   workdir=str(self.workdir), author="emp:" + self.hod)
        self.k.work.decide(r["approval"]["id"], "approve", "fine")
        out = self.k.tick(foreground=True)
        fired = [f for f in out.get("fired", []) if f.get("script")]
        self.assertTrue(fired, out)
        stage_id = fired[0]["script"]
        # The stage ran: a run exists, its exit code is the body's own, and the log carries no
        # refusal. A refused step writes `REFUSED: its command does not resolve` and exits 2.
        runs = self.k.wconn.execute(
            "SELECT log_path, exit_code FROM runs WHERE task_id=?", (stage_id,)).fetchall()
        self.assertTrue(runs, "the script stage produced a run")
        log_path, exit_code = runs[-1][0], runs[-1][1]
        self.assertEqual(exit_code, 0, log_path)
        log = Path(log_path).read_text()
        self.assertNotIn("REFUSED", log)
        self.assertIn(str(self.workdir), log, "the body ran and printed its own cwd")


class QuotedPipesAreNotPipes(unittest.TestCase):
    """A `|` inside a quoted argument is data, not a shell pipe.

    Measured live 2026-11-24: design-aesthetics gate work:tsk_01M82ZQVFC2NC3YY5HPN8SKAXG
    was refused because a printf argument held a markdown table's pipes. The splitter broke
    on them, the fragments became bogus command positions, and `command_resolves` returned
    False for a body that exits 0. The refusal message named `mkdir`, which was innocent.
    """

    def test_a_pipe_inside_single_quotes_is_not_a_separator(self):
        # The whole printf is ONE segment, and the safety valve DROPS a segment holding a
        # quote -- "the shell decides" -- so there are no positions to resolve. What matters
        # is that the fragments are gone: they were what the gate refused.
        cmd = "printf '%s\\n' '# Ledger' '| msg_id | title |' '|---|---|---|---|' > /tmp/l.md"
        self.assertEqual(svc._command_positions(cmd), [],
                         "one quoted segment, dropped whole -- no bogus fragments")

    def test_a_pipe_inside_double_quotes_is_not_a_separator(self):
        self.assertEqual(svc._command_positions('printf "%s" "a | b" > /tmp/x.md'), [])

    def test_the_quoted_command_resolves(self):
        """The gate must not refuse a command that runs."""
        self.assertTrue(svc.command_resolves("printf '%s\\n' 'a | b' > /tmp/_q14.md"))

    def test_a_real_pipe_still_splits(self):
        """The other half: a fix that stops splitting everywhere is worse."""
        self.assertEqual(len(svc._command_positions("a.py | b.py")), 2)
        self.assertEqual(len(svc._command_positions("x.py && y.py")), 2)
        self.assertEqual(len(svc._command_positions("p.py; q.py")), 2)

    def test_an_escaped_quote_does_not_end_the_string(self):
        self.assertEqual(svc._command_positions(r"printf '%s' 'it\'s a | b' > /tmp/x.md"), [])


if __name__ == "__main__":
    unittest.main()