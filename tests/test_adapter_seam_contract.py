"""The adapter seam: a real driver.toml, rendered, run, and its argv inspected.

WHY THIS FILE EXISTS
--------------------
`holon adapter test <driver>` is the conformance suite, and it spends real model calls: it runs a
harness through four stages of actual work. That is the right tool for *is this harness honoring the
contract* and the wrong one for *is the kernel's own adapter path correct*, because the second
question must be answerable in a unit test with no model and no network.

What sat between the two, untested, was the whole adapter command path:

    adapters/<name>/driver.toml   ->  drivers.render()  ->  a shell string  ->  drivers.execute()

The kernel->runner direction got its seam test first (`tests/test_runner_seam_contract.py`, after
`exec_argv` turned out to hand an argv list to `Popen(shell=True)`, which on POSIX disables the
shell and silently dropped every argument after the first). The *adapter* direction had none: the
templates are the only place where a harness's command line is assembled out of kernel data, and
that data includes a **brief** -- the identity card plus the work order, arbitrary markdown with
every quote, dollar and backtick an author likes.

So this file takes each adapter's REAL `driver.toml` (not a fixture that imitates one), substitutes
only the leading binary for a stub that records its own argv, and asserts what the far side would
actually receive:

  1. every placeholder resolves -- a typo'd `{pacman}` would reach the harness as literal text;
  2. the hostile parts of the brief arrive as ONE argument each, unsplit and unexpanded;
  3. the exit code and the harness's stdout survive the trip, since `result = "stdout-json"`
     drivers are graded on the JSON they print;
  4. each driver's declared read-only posture reaches the command line it claims to enforce.

Run: python3 -m unittest tests.test_adapter_seam_contract -v
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tempfile
import unittest
from pathlib import Path

from holon.execution import drivers

DIST = Path(__file__).resolve().parents[1]

# The hostile values. Every one of these is a thing a real brief or a real install path can hold,
# and every one is a way a shell string can go wrong: a space splits an argument, a quote ends one,
# a dollar and a backtick expand, a newline ends a line, a semicolon starts a command.
HOSTILE = "line one with 'single' \"double\" $dollar `backtick` ; semicolon\nline two"

# The adapters that ship a driver.toml. `systemd` is a timer, not a harness, and has none; a new
# adapter with a driver is picked up here automatically, which is the point -- the seam test should
# widen itself rather than be remembered.
ADAPTERS_WITH_DRIVERS = sorted(p.parent.name for p in (DIST / "adapters").glob("*/driver.toml"))


def _stub(tmp: Path) -> Path:
    """A stand-in for the harness binary: records its argv and env, prints a result envelope."""
    stub = tmp / "stub-harness.py"
    stub.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "rec = {'argv': sys.argv[1:], 'holon_env': sorted(\n"
        "    k for k in os.environ if k.startswith('HOLON'))}\n"
        "open(os.environ['STUB_RECORD'], 'w').write(json.dumps(rec))\n"
        # stdout-json drivers are graded on the last JSON object printed
        "print(json.dumps({'ok': True, 'summary': 'the stub did the work'}))\n"
    )
    stub.chmod(0o755)
    return stub


def _brief(tmp: Path) -> dict:
    """A brief pointing at hostile paths and a hostile body."""
    (tmp / "brief.md").write_text(HOSTILE)
    (tmp / "identity.md").write_text(HOSTILE)
    (tmp / "context.md").write_text(HOSTILE)
    (tmp / "work dir").mkdir(exist_ok=True)
    return {
        "stage": "execute",
        "brief_md": str(tmp / "brief.md"),
        "context_md": str(tmp / "context.md"),
        "identity_md": str(tmp / "identity.md"),
        "result_path": str(tmp / "result.json"),
        "workdir": str(tmp / "work dir"),
        "run_id": "run_1", "task_id": "task_1",
        "holon": "/usr/local/bin/holon",
        "employee_id": "emp_1", "employee_slug": "emp1", "employee_name": "Test Employee",
        "scope": {"name": "career"},
    }


def _load(name: str, stub: Path | None = None) -> drivers.Driver:
    """The REAL template, with only its leading binary replaced by the stub.

    Two kinds of adapter template ship in this tree, and the difference matters:

      * **render-time** (claude-code, deepseek-harness, hermes, jcode, zeroclaw) -- every
        placeholder it names is one `drivers.render` knows.
      * **install-time** (operant) -- `{operant}` and `{ohome}` are substituted by
        `adapters/operant/install.py:254` when the driver is written into the instance, because the
        posture configs live in the install home. `drivers.render` refuses an unknown placeholder,
        correctly, so the test performs the install step first -- the same two replacements
        `tests/test_adapters.py:460` already makes.

    The stub swap happens on the command string, not through a placeholder: inventing one would be
    exactly the typo `render` exists to catch. Dropping the first token and prepending the stub
    keeps every real flag, every real placeholder and the template's own quoting.
    """
    text = (DIST / "adapters" / name / "driver.toml").read_text()
    if name == "operant":  # install-time template; see above
        text = text.replace("{operant}", "/usr/local/bin/operant").replace(
            "{ohome}", str(DIST / "adapters" / "operant" / "home"))
    d = drivers.Driver.from_toml(text, f"adapters/{name}/driver.toml")
    if stub is not None:
        # A command may lead with shell setup (`umask 0077; exec hermes …`), so the
        # swap targets the declared `binary` token when the template names one,
        # else the first token as before.
        target = d.binary or d.command.partition(" ")[0]
        d.command = re.sub(rf"(?<!\S){re.escape(target)}(?!\S)", str(stub), d.command, count=1)
    return d


class EveryAdapterTemplateResolves(unittest.TestCase):
    """Clause 1: a rendered command carries no leftover placeholder and no dead quoting."""

    def test_every_adapter_is_discovered(self):
        # A guard that silently finds nothing is the failure this asserts against: if the glob
        # breaks, every other test in this file passes vacuously.
        self.assertGreaterEqual(len(ADAPTERS_WITH_DRIVERS), 4, ADAPTERS_WITH_DRIVERS)
        for name in ("hermes", "claude-code", "jcode", "zeroclaw"):
            self.assertIn(name, ADAPTERS_WITH_DRIVERS)

    def test_no_placeholder_survives_rendering(self):
        for name in ADAPTERS_WITH_DRIVERS:
            with self.subTest(adapter=name):
                cmd, _ = drivers.render(_load(name), _brief(Path(tempfile.mkdtemp())))
                left = [tok for tok in shlex.split(cmd) if tok.startswith("{")]
                self.assertEqual(left, [], f"{name} rendered a literal placeholder: {left}")

    def test_every_placeholder_a_template_names_is_one_render_knows(self):
        """A typo'd placeholder is the silent version: `render` leaves it, the harness sees it."""
        import re
        for name in ADAPTERS_WITH_DRIVERS:
            with self.subTest(adapter=name):
                d = _load(name)
                named = set(re.findall(r"\{(\w+)\}", d.command))
                tmp = Path(tempfile.mkdtemp())
                cmd, _ = drivers.render(d, _brief(tmp))
                unresolved = {p for p in named if "{" + p + "}" in cmd}
                self.assertEqual(unresolved, set(), f"{name}: {sorted(unresolved)}")


class TheFarSideReceivesWhatTheKernelMeant(unittest.TestCase):
    """Clauses 2-3: the stub's own argv, and the result the driver is graded on."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.stub = _stub(self.tmp)
        self.record = self.tmp / "argv.json"

    def _run(self, name: str, stage: str = "execute"):
        d = _load(name, self.stub)
        brief = _brief(self.tmp)
        brief["stage"] = stage
        cmd, cwd = drivers.render(d, brief)
        env = {"PATH": os.environ["PATH"], "STUB_RECORD": str(self.record)}
        code, out, err = drivers.execute(cmd, cwd, env, 60)
        return code, out, err

    def test_the_brief_arrives_as_one_argument(self):
        """The whole point: arbitrary markdown crosses the shell as ONE argv element."""
        for name in ADAPTERS_WITH_DRIVERS:
            with self.subTest(adapter=name):
                if self.record.exists():
                    self.record.unlink()
                code, _, _ = self._run(name)
                self.assertEqual(code, 0, f"{name} exited {code}")
                argv = json.loads(self.record.read_text())["argv"]
                # the brief (or its prompt form) must be present, unsplit, unexpanded
                hits = [a for a in argv if HOSTILE in a]
                self.assertTrue(hits, f"{name}: the brief did not arrive intact; argv={argv!r}")
                # and the hostile text must not have been word-split into separate arguments
                self.assertNotIn("`backtick`", argv, f"{name}: backticks expanded")

    def test_the_exit_code_and_stdout_survive(self):
        for name in ADAPTERS_WITH_DRIVERS:
            with self.subTest(adapter=name):
                if self.record.exists():
                    self.record.unlink()
                code, out, _ = self._run(name)
                self.assertEqual(code, 0, f"{name}: exit {code}")
                payload = json.loads(out.strip().splitlines()[-1])
                self.assertEqual(payload["summary"], "the stub did the work")

    def test_the_observed_stage_carries_its_read_only_posture(self):
        """`read_only` is what the kernel substitutes for an observe stage; a driver that declares
        it must show it on the command line, or the posture is a claim."""
        for name in ADAPTERS_WITH_DRIVERS:
            with self.subTest(adapter=name):
                d = _load(name, self.stub)
                if not d.read_only:
                    continue  # zeroclaw enforces by alias, not by flag (read_only_enforced)
                if self.record.exists():
                    self.record.unlink()
                brief = _brief(self.tmp)
                brief["stage"] = "research"  # an observe stage
                cmd, cwd = drivers.render(d, brief)
                argv = shlex.split(cmd)
                self.assertIn(d.read_only.split()[0], argv,
                              f"{name}: read_only posture {d.read_only!r} not on the command line")


class TheResultContractHolds(unittest.TestCase):
    """Clause 4: the two result modes a driver declares both survive the trip."""

    def test_stdout_json_drivers_need_no_file(self):
        """A stdout-json driver whose harness printed its result needs no result.json."""
        tmp = Path(tempfile.mkdtemp())
        stub = _stub(tmp)
        d = _load("hermes", stub)
        brief = _brief(tmp)
        cmd, cwd = drivers.render(d, brief)
        env = {"PATH": os.environ["PATH"], "STUB_RECORD": str(tmp / "argv.json")}
        code, out, _ = drivers.execute(cmd, cwd, env, 60)
        self.assertEqual(code, 0)
        self.assertFalse((tmp / "result.json").exists(),
                         "the stub wrote no result.json; a stdout-json driver must not need one")
        self.assertIn("the stub did the work", out)


if __name__ == "__main__":
    unittest.main()