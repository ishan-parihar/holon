"""Cold-start: `@file` resolution and an idempotent genesis (audit A1/A3; register H25).

Two failures a real first run produced, both on a machine that has never run Holon:

  (a) `hr hire --jd @jd/ceo.md` -- the runbook's FIRST command -- raised FileNotFoundError, because
      `@path` resolved cwd-relative and the file lives under the instance root.
  (b) a replayed genesis created a second employee for every non-head slot, because `hire(slot=...)`
      derived the roles from the slot and then threw the slot away: nothing could ask whether a slot
      was already filled.

Both are cold-start defects in the strict sense: the system works on the machine that wrote its docs
and fails on the one reading them.
"""

import os
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import KernelCase


class TheAtFileResolvesTwoWays(KernelCase):
    def setUp(self):
        super().setUp()
        # a file that exists under the INSTANCE root and not under the cwd -- the runbook's shape
        self.jd_dir = Path(self.home.root) / "jd"
        self.jd_dir.mkdir(parents=True, exist_ok=True)
        self.jd = self.jd_dir / "ceo.md"
        self.jd.write_text("# Chief Executive\n\nRuns the company.\n")

    def test_a_relative_path_under_the_instance_root_resolves(self):
        from holon import cli

        with mock.patch.dict(os.environ, {"HOLON_HOME": str(self.home.root)}):
            out = cli._read("jd/ceo.md")
        self.assertIn("Chief Executive", out,
                      "the runbook's first @file must resolve on a cold machine")

    def test_the_working_directory_still_wins(self):
        from holon import cli

        elsewhere = Path(self.workdir)
        elsewhere.mkdir(parents=True, exist_ok=True)
        (elsewhere / "jd").mkdir(exist_ok=True)
        (elsewhere / "jd" / "ceo.md").write_text("# Local copy\n")
        cwd = os.getcwd()
        os.chdir(elsewhere)
        try:
            with mock.patch.dict(os.environ, {"HOLON_HOME": str(self.home.root)}):
                out = cli._read("jd/ceo.md")
        finally:
            os.chdir(cwd)
        self.assertIn("Local copy", out,
                      "an explicit file in the working directory must not be shadowed by the home")

    def test_a_missing_file_names_both_places_it_looked(self):
        from holon import cli

        with mock.patch.dict(os.environ, {"HOLON_HOME": str(self.home.root)}):
            with self.assertRaises(FileNotFoundError) as cm:
                cli._read("jd/nobody.md")
        msg = str(cm.exception)
        self.assertIn("jd/nobody.md", msg)
        self.assertIn("$HOLON_HOME", msg, "a refusal must say where it looked")

    def test_no_home_set_says_so(self):
        from holon import cli

        env = {k: v for k, v in os.environ.items() if k != "HOLON_HOME"}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(FileNotFoundError) as cm:
                cli._read("jd/nobody.md")
        self.assertIn("HOLON_HOME", str(cm.exception))


class TheGenesisIsIdempotent(KernelCase):
    def setUp(self):
        super().setUp()
        from tests.helpers import JD

        self.jd = JD
        self.driver = self._driver()
        self.dept = "eng"

    def _driver(self) -> str:
        self.install_fake_driver("fake")
        return "fake"

    def _hire(self, **kw):
        return self.k.org.hire(name=kw.pop("name", "Pat"), title=kw.pop("title", "Engineer"),
                               dept=kw.pop("dept", self.dept), job_description=kw.pop("jd", self.jd),
                               driver=kw.pop("driver", self.driver), reason=kw.pop("reason", "genesis"),
                               roles=kw.pop("roles", ["executor"]), **kw)

    def test_a_replayed_hire_returns_the_same_employee(self):
        first = self._hire(slot="maker", if_not_exists=True)
        second = self._hire(name="Someone Else", slot="maker", if_not_exists=True)
        self.assertEqual(first["id"], second["id"],
                         "the same slot asked for twice is one employee, not two")
        # count the SLOT, not the department: the fixture already has a head and a few colleagues
        holders = self.k.wconn.execute(
            "SELECT count(*) FROM employees e JOIN departments d ON d.id=e.dept_id "
            "WHERE d.slug=? AND e.slot='maker' AND e.status<>'retired'", (self.dept,)).fetchone()[0]
        self.assertEqual(holders, 1, f"{holders} employees hold the maker slot")

    def test_without_the_flag_a_second_hire_is_a_second_employee(self):
        """The flag is opt-in: ordinary hiring must not silently dedupe on a slot."""
        self._hire(slot="maker")
        other = self._hire(name="Another", slot="maker")
        self.assertNotEqual(other["id"], self._hire(name="Third", slot="maker")["id"])

    def test_the_slot_is_stored_so_the_question_can_be_asked(self):
        e = self._hire(slot="maker")
        self.assertEqual(e["slot"], "maker",
                         "the slot was derived into roles and discarded before 0036")

    def test_a_roles_only_hire_has_no_slot(self):
        e = self._hire(roles=["executor"], slot=None)
        self.assertIsNone(e["slot"], "a roles hire occupies no slot")

    def test_a_retired_holder_does_not_block_the_slot(self):
        first = self._hire(slot="maker", if_not_exists=True)
        self.k.wconn.execute("UPDATE employees SET status='retired' WHERE id=?", (first["id"],))
        second = self._hire(name="Successor", slot="maker", if_not_exists=True)
        self.assertNotEqual(first["id"], second["id"],
                            "a retired holder has vacated the slot")

    def test_the_command_exposes_the_flag(self):
        from holon import cli

        cmd = next(c for c in cli.REGISTRY if c.path == ("hr", "hire"))
        # `arg("--if-not-exists", ...)` declares (("--if-not-exists",), {...}); a positional declares
        # (("item_id",), {}). Only the `--` form is a switch.
        switches = {names[0] for names, _ in cmd.args if names and names[0].startswith("--")}
        self.assertIn("--if-not-exists", switches,
                      "an idempotency flag nobody can pass is a fixture, not a door")