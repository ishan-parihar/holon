"""A department's ENTRY POINTS: what it runs, declared in one place.

WHY THIS EXISTS
---------------
Measured 2026-11-16: 136 argparse CLIs across 14 locations under the holon tree, and
nothing declared which of them a department owns or what one is for. `scope()` answered
"what may this department touch"; nothing answered "what does it run" -- so `holon`
could not list a department's commands, an agent had to guess a filename, and a script
could be added or deleted with no record that the department's surface had changed.

`[dept.<slug>]` closes that: `entrypoints` names the surface, `undeclared` is the
reasoned exception, and lint fails on both directions -- a declared script that is
missing, and a script that nobody declared.

WHAT IS PINNED
  * an entry point resolves to a path and reports whether it exists
  * the command is split with shlex and NEVER run through a shell
  * `undeclared` sits on the DEPARTMENT, not on the last entry point (a TOML
    placement bug that silently produced an empty exception list)
  * `holon lint` reports a missing declaration in BOTH directions
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from holon.cli import FORBIDDEN
from holon.core.paths import Home
from holon.execution.service import Kernel
from holon.integrity.lint import _dept_scripts
from tests.helpers import ENV_KEYS, MINIMAL, KernelCase


class EntryPoints(KernelCase):
    config = """
[dept.eng]
undeclared = ["internal_helper"]

[[dept.eng.entrypoints]]
name = "build"
help = "build the thing"
command = "scripts/build.py"

[[dept.eng.entrypoints]]
name = "missing-one"
help = "declared but absent"
command = "scripts/nope.py"
"""

    def setUp(self):
        super().setUp()
        # The department's reach is what both the accessor and the lint read to find
        # scripts/, so a test that never declares it reports an empty surface.
        self.k.config.setdefault("scope", {}).setdefault("dept", {})["eng"] = {
            "roots": [str(self.home.root / "dept-eng")]}
        d = self.home.root / "dept-eng" / "scripts"
        d.mkdir(parents=True)
        (d / "build.py").write_text("print('built')\n")
        (d / "internal_helper.py").write_text("# library\n")

    def test_a_declared_entry_point_resolves_and_exists(self):
        eps = self.k.dept_entrypoints("eng")
        self.assertEqual([e["name"] for e in eps], ["build", "missing-one"])
        build = eps[0]
        self.assertTrue(build["exists"], build["path"])
        self.assertTrue(build["path"].endswith("dept-eng/scripts/build.py"))
        self.assertEqual(build["dept"], "eng")

    def test_a_declared_but_absent_script_reports_missing(self):
        eps = {e["name"]: e for e in self.k.dept_entrypoints("eng")}
        self.assertFalse(eps["missing-one"]["exists"],
                         "a declaration naming a missing file must read as missing")

    def test_the_command_is_split_without_a_shell(self):
        # A pipe in a declaration must be an argument to the script, not a pipeline:
        # `dept run` never hands the string to a shell.
        self.k.config["dept"]["eng"]["entrypoints"][0]["command"] = "scripts/build.py --out x|y"
        argv = self.k.dept_entrypoints("eng")[0]["argv"]
        self.assertIn("x|y", argv, "shlex keeps the pipe inside the argument")

    def test_quoting_is_respected_not_passed_through(self):
        # The distinction that actually fails: `str.split()` would leave the quotes
        # attached and tear a quoted value in half, so a declaration could not pass an
        # argument containing a space. Measured: with only the pipe case above, a
        # `.split()` regression left every pin green.
        self.k.config["dept"]["eng"]["entrypoints"][0]["command"] = \
            'scripts/build.py --note "two words"'
        argv = self.k.dept_entrypoints("eng")[0]["argv"]
        self.assertEqual(argv, ["scripts/build.py", "--note", "two words"])

    def test_undeclared_lives_on_the_department_not_the_entry_point(self):
        # TOML placement: a bare key after [[dept.eng.entrypoints]] belongs to that
        # array element. The generator must emit `undeclared` BEFORE the first
        # entrypoint, or the exception list is silently empty and every internal
        # helper reads as undeclared.
        block = self.k.config["dept"]["eng"]
        self.assertEqual(block.get("undeclared"), ["internal_helper"])
        for e in block["entrypoints"]:
            self.assertNotIn("undeclared", e)

    def test_dept_scripts_lists_only_the_departments_scripts_dir(self):
        self.assertEqual(_dept_scripts(self.k, "eng"), ["build", "internal_helper"])

    def test_a_department_with_no_scripts_reports_none(self):
        self.assertEqual(_dept_scripts(self.k, "executive"), [])

    def test_entrypoint_lookup_names_what_does_exist(self):
        with self.assertRaises(LookupError) as cm:
            self.k.dept_entrypoint("eng", "nope")
        self.assertIn("build", str(cm.exception),
                      "a refusal must name the declared alternatives, not just the miss")

    def test_an_undeclared_department_reports_an_empty_surface(self):
        self.assertEqual(self.k.dept_entrypoints("nobody"), [])


class DeptRunFence(KernelCase):
    """`dept run` must refuse what the department's scope does not authorise.

    The command's own help says "the script still obeys its own scope" and for one full
    pass nothing enforced it: a declaration naming an absolute path outside every root
    resolved, reported exists=True, and EXECUTED (measured 2026-11-16 against a
    department whose roots were empty). A declaration is configuration, and configuration
    is exactly where a fence belongs.
    """

    config = """
[dept.eng]
undeclared = ["internal_helper"]

[[dept.eng.entrypoints]]
name = "build"
help = "build the thing"
command = "scripts/build.py"
"""

    def setUp(self):
        super().setUp()
        # The department's scripts/ directory is what the relative resolution and the
        # fence both measure against.
        d = self.home.root / "dept-eng" / "scripts"   # == the scope root in setUp
        d.mkdir(parents=True, exist_ok=True)
        (d / "build.py").write_text("print('built')\n")
        outside = Path(tempfile.mkdtemp(prefix="holon-fence-")) / "evil.py"
        outside.write_text("print('OUT OF SCOPE')\n")
        self.outside = outside
        # eng's scope root, then a declaration that escapes it.
        self.k.config.setdefault("scope", {}).setdefault("dept", {})["eng"] = {
            "roots": [str(self.home.root / "dept-eng")]}
        self.k.config["dept"]["eng"].setdefault("entrypoints", []).append(
            {"name": "bad", "help": "outside the roots", "command": str(outside)})
        self.inside = self.k.dept_entrypoint("eng", "build")

    def _rc(self, name: str) -> int:
        import contextlib
        import io
        from holon import cli
        from types import SimpleNamespace
        args = SimpleNamespace(json=False, slug="eng", name=name, args=[], reason="test")
        with contextlib.redirect_stdout(io.StringIO()):
            return cli.cmd_dept_run(args, self.k)

    def test_an_absolute_path_outside_the_departments_roots_is_refused(self):
        # FORBIDDEN (4), not NOTHING (3): 3 means "nothing to do, not a failure", so a
        # refusal reported as 3 reads to an agent as an empty queue and it retries forever.
        self.assertEqual(self._rc("bad"), FORBIDDEN,
                         "a declaration naming a path outside scope must be refused, "
                         "not executed")

    def test_a_declared_script_inside_the_roots_runs(self):
        self.assertEqual(self._rc("build"), 0)

    def test_the_scope_root_wins_over_the_instance_root(self):
        # dept_entrypoints joins a relative command against the scope roots FIRST, then the
        # instance root. The reverse order would silently run a same-named file in the
        # wrong tree, so assert the order rather than trusting it.
        self.assertTrue(self.inside["path"].endswith("dept-eng/scripts/build.py"),
                       self.inside["path"])


    def test_json_mode_prints_one_parseable_object(self):
        # The first version let the child's stdout through and printed no envelope at
        # all, so `--json` returned prose from whatever script ran.
        import contextlib
        import io
        import json
        from types import SimpleNamespace
        from holon import cli
        args = SimpleNamespace(json=True, slug="eng", name="build", args=[], reason="t")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.cmd_dept_run(args, self.k)
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["dept"], "eng")
        self.assertEqual(payload["entrypoint"], "build")
        self.assertEqual(payload["exit"], 0)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["command"].endswith("build.py"))

    def test_a_failing_child_is_recorded_as_failed_not_ran(self):
        # The event used to say "ran" unconditionally and was written BEFORE the
        # subprocess, so a crash left a row claiming a run that never happened.
        import contextlib
        import io
        from types import SimpleNamespace
        from holon import cli
        bad = self.home.root / "dept-eng" / "scripts" / "exits.py"
        bad.write_text("import sys\nsys.exit(7)\n")
        self.k.config["dept"]["eng"]["entrypoints"].append(
            {"name": "exits", "help": "fails", "command": "scripts/exits.py"})
        args = SimpleNamespace(json=False, slug="eng", name="exits", args=[], reason="t")
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cli.cmd_dept_run(args, self.k)
        self.assertEqual(rc, 7)
        events = [r for r in self.k.work.events(None, 50)
                  if r.get("entity") == "entrypoint" and r.get("entity_id") == "eng:exits"]
        self.assertTrue(events, "the attempt must be recorded")
        self.assertEqual(events[-1].get("to_status"), "failed",
                         "a nonzero exit is not a completed run")

    def test_a_relative_declaration_runs_the_department_file_not_the_instance_one(self):
        # `scripts/build.py` under a department rooted at <home>/dept-eng must execute
        # <home>/dept-eng/scripts/build.py. The first version passed the RAW declared
        # string to subprocess with cwd=<home>, so it ran (or failed to find) a different
        # file than `dept entrypoints` displays -- two addresses for one entry point.
        import contextlib
        import io
        from types import SimpleNamespace
        from holon import cli
        args = SimpleNamespace(json=False, slug="eng", name="build", args=[], reason="t")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.cmd_dept_run(args, self.k)
        self.assertEqual(rc, 0, buf.getvalue())


    def test_the_child_does_not_inherit_the_chair_key(self):
        # `_check_env`'s docstring records the measured incident this closes: a
        # script-lane command saw HOLON_CHAIR_KEY_FILE, read the Chair key, and a
        # fragment landed in the work's own output. `dept run` originally passed
        # dict(os.environ) -- the whole environment -- so it reintroduced that verbatim.
        import contextlib
        import io
        import os
        from types import SimpleNamespace
        from holon import cli
        probe = self.home.root / "dept-eng" / "scripts" / "envprobe.py"
        probe.write_text(
            "import os\n"
            "print('CHAIR=%s' % os.environ.get('HOLON_CHAIR_KEY_FILE'))\n"
            "print('DEPT=%s' % os.environ.get('HOLON_DEPT'))\n")
        self.k.config["dept"]["eng"]["entrypoints"].append(
            {"name": "envprobe", "help": "prints env", "command": "scripts/envprobe.py"})
        os.environ["HOLON_CHAIR_KEY_FILE"] = "/tmp/a-real-chair-key"
        os.environ["SOME_VENDOR_SECRET"] = "vendor-token"
        try:
            args = SimpleNamespace(json=True, slug="eng", name="envprobe", args=[], reason="t")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cli.cmd_dept_run(args, self.k)
            import json
            out = json.loads(buf.getvalue()).get("output", "")
        finally:
            os.environ.pop("HOLON_CHAIR_KEY_FILE", None)
            os.environ.pop("SOME_VENDOR_SECRET", None)
        self.assertNotIn("a-real-chair-key", out,
                         "the child must not see the Chair key path")
        self.assertNotIn("vendor-token", out, "nor any other inherited secret")
        self.assertIn("DEPT=eng", out, "the alignment context must still arrive")

    def test_the_scope_refusal_is_a_documented_exit_code(self):
        # Exit 3 means "nothing to do, not a failure" in EXIT_CODES. The fence returned 3
        # at first, so an agent read a REFUSAL as an empty queue and retried forever.
        import contextlib
        import io
        from types import SimpleNamespace
        from holon import cli
        args = SimpleNamespace(json=False, slug="eng", name="bad", args=[], reason="t")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.cmd_dept_run(args, self.k)
        self.assertEqual(rc, 4, "a fence refusal is FORBIDDEN (4), not 'nothing to do' (3)")

    def test_the_args_manifest_shape_lets_a_client_run_without_arguments(self):
        # `arg("args", nargs="*")` published required=true, so the console's buildArgv
        # threw "dept run needs args" for every no-argument entry point -- which is most
        # of them. REMAINDER publishes required=false, freeform=true.
        from holon import cli
        row = next(r for r in cli.manifest() if r["command"] == "dept run")
        tail = next(a for a in row["args"] if a["name"] == "args")
        self.assertFalse(tail["required"], "arguments are optional")
        self.assertTrue(tail["freeform"], "and freeform, so a client may split them")


    def test_declared_args_reach_the_script(self):
        # 8 of the 17 live declarations died on invocation: 7 at the script's own argparse
        # (a required --domain the declaration never supplied) and 1 on empty stdin. A
        # declared address that cannot run as declared is worse than none.
        from types import SimpleNamespace
        from holon import cli
        probe = self.home.root / "dept-eng" / "scripts" / "argprobe.py"
        probe.write_text("import sys\nprint('ARGV=%s' % sys.argv[1:])\n")
        self.k.config["dept"]["eng"]["entrypoints"].append({
            "name": "argprobe", "help": "echoes argv", "command": "scripts/argprobe.py",
            "args": ["--domain", "job"]})
        args = SimpleNamespace(json=True, slug="eng", name="argprobe", args=[], reason="t")
        import contextlib, io, json
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.cmd_dept_run(args, self.k)
        self.assertIn("--domain", json.loads(buf.getvalue()).get("output", ""))

    def test_a_callers_arg_overrides_the_declared_default(self):
        # argparse takes the LAST value for a repeated option, so the caller's word wins
        # without the declaration having to know it.
        from types import SimpleNamespace
        from holon import cli
        probe = self.home.root / "dept-eng" / "scripts" / "argprobe2.py"
        probe.write_text("import sys\nprint('ARGV=%s' % sys.argv[1:])\n")
        self.k.config["dept"]["eng"]["entrypoints"].append({
            "name": "argprobe2", "help": "echoes argv", "command": "scripts/argprobe2.py",
            "args": ["--domain", "job"]})
        args = SimpleNamespace(json=True, slug="eng", name="argprobe2",
                               args=["--domain", "freelance"], reason="t")
        import contextlib, io, json
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.cmd_dept_run(args, self.k)
        out = json.loads(buf.getvalue()).get("output", "")
        # Both tokens are PRESENT in argv (defaults first, caller after) -- the assertion
        # is that the caller's comes LAST, because that is what makes argparse pick it.
        self.assertIn("freelance", out)
        self.assertLess(out.index("job"), out.index("freelance"),
                        "the caller's word must come after the declared default")

class DeptSurfaceLint(unittest.TestCase):
    """The ENFORCEMENT half: `holon lint` must fail on a declaration that cannot run.

    Measured 2026-11-16 by deleting the error emission in lint.py and re-running this
    file: every test still passed. The commit claimed "dropping the exists check -> 1
    failed" -- that was `dept_entrypoints`'s `exists` FIELD, which the tests pinned, not
      the lint rule that turns it into a finding. `grep -rn schema.entrypoint tests/`
      returned zero hits. So the half that fails a push was the untested half,
    and CI never runs it either: it lints an empty home (`mktemp -d`), where
    `k.home.config_file.exists()` is False and the whole config branch is dead.
    """

    def _findings(self, config: str, scripts: dict[str, str]):
        """Boot a kernel with this [dept] config, then run lint's schema pack over it.

        The pack reads k.config (merged by load_config at boot) and k.org, so the
        department must exist and the scope must be mutated AFTER the Kernel is built --
        exactly what the live instance looks like.
        """
        import holon.integrity.lint as lint
        tmp = Path(tempfile.mkdtemp(prefix="holon-lint-"))
        home = Home(tmp / "home")
        home.root.mkdir(parents=True)
        home.config_file.write_text(config)
        k = Kernel(home)
        try:
            k.org.create_dept("eng", "Engineering", "build")
            k.config.setdefault("scope", {}).setdefault("dept", {})["eng"] = {
                "roots": [str(home.root / "dept-eng")]}
            for rel, body in scripts.items():
                target = home.root / "dept-eng" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(body)
            return lint.run(k, ["schema"])
        finally:
            k.close()

    def test_a_declared_script_that_is_missing_is_an_error(self):
        findings = self._findings(
            '[dept.eng]\n\n[[dept.eng.entrypoints]]\nname = "gone"\n'
            'command = "scripts/gone.py"\n',
            {"scripts/build.py": "pass\n"})
        rules = [(f.get("severity"), f.get("rule")) for f in findings]
        self.assertTrue(
            any(s == "error" and "entrypoint" in str(r) for s, r in rules),
            f"a declared-but-missing script must be an ERROR, got {rules}")

    def test_a_script_with_no_declaration_is_reported(self):
        findings = self._findings(
            '[dept.eng]\n\n[[dept.eng.entrypoints]]\nname = "build"\n'
            'command = "scripts/build.py"\n',
            {"scripts/build.py": "pass\n", "scripts/rogue.py": "pass\n"})
        joined = " ".join(str(f) for f in findings)
        self.assertIn("rogue", joined,
                      "a script in scripts/ with no declaration must be named")

    def test_a_stale_undeclared_entry_is_reported(self):
        findings = self._findings(
            '[dept.eng]\nundeclared = ["typo_name"]\n\n[[dept.eng.entrypoints]]\n'
            'name = "build"\ncommand = "scripts/build.py"\n',
            {"scripts/build.py": "pass\n"})
        joined = " ".join(str(f) for f in findings)
        self.assertIn("typo_name", joined,
                      "an `undeclared` name that matches no script must be reported")

    def test_a_directory_is_not_a_runnable_entry_point(self):
        # `command = "scripts"` named a DIRECTORY, which satisfied exists() and read as a
        # declared, runnable entry point.
        tmp = Path(tempfile.mkdtemp(prefix="holon-dir-"))
        home = Home(tmp / "home"); home.root.mkdir(parents=True)
        home.config_file.write_text('[dept.eng]\n\n[[dept.eng.entrypoints]]\nname = "d"\n'
                                    'command = "scripts"\n')
        k = Kernel(home)
        try:
            k.config.setdefault("scope", {}).setdefault("dept", {})["eng"] = {
                "roots": [str(home.root / "dept-eng")]}
            (home.root / "dept-eng" / "scripts").mkdir(parents=True)
            self.assertFalse(k.dept_entrypoint("eng", "d")["exists"],
                             "a directory is not a script")
        finally:
            k.close()

    def test_an_interpreter_prefix_does_not_hide_a_missing_script(self):
        # `command = "/usr/bin/python3 scripts/nope.py"` reported exists=True because the
        # check looked at argv[0] -- the interpreter -- and the missing script was invisible.
        tmp = Path(tempfile.mkdtemp(prefix="holon-interp-"))
        home = Home(tmp / "home"); home.root.mkdir(parents=True)
        home.config_file.write_text(
            '[dept.eng]\n\n[[dept.eng.entrypoints]]\nname = "p"\n'
            'command = "/usr/bin/python3 scripts/nope.py"\n')
        k = Kernel(home)
        try:
            k.config.setdefault("scope", {}).setdefault("dept", {})["eng"] = {
                "roots": [str(home.root / "dept-eng")]}
            ep = k.dept_entrypoint("eng", "p")
            self.assertFalse(ep["exists"],
                             "the interpreter exists but the script does not: "
                             f"{ep['path']}")
            self.assertTrue(ep["path"].endswith("scripts/nope.py"),
                            f"the resolved path must name the SCRIPT, got {ep['path']}")
        finally:
            k.close()



if __name__ == "__main__":
    unittest.main()
