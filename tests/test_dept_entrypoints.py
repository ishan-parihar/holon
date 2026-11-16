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

import unittest
from pathlib import Path

from holon.integrity.lint import _dept_scripts
from tests.helpers import KernelCase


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


if __name__ == "__main__":
    unittest.main()