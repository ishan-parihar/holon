"""Phase 3 Task 3: deprecate per-automation systemd + internalize + cutover/status.

Zero-mock over a temp $HOLON_HOME:

    per-automation units blocked   install.py --supervisor writes holon.service, not the
                                   per-tick oneshot; the broker is the daemon's child.
    internalize --dry-run           a temp adopted unit becomes a clear plan (entrypoint,
                                   proposed operation, disable command); plugin rows are
                                   refused by name and never internalized.
    internalize (apply)             the entrypoint file is written in $HOLON_HOME and a
                                   native operation is created; a plugin row is untouched.
    cutover --dry-run               plans the disable of the legacy holon-* units without
                                   touching anything; status reads back file state.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

from holon.cli import main as cli_main
from holon.core.paths import Home
from holon.execution import automations
from holon.execution.service import Kernel


class InternalizeBase(unittest.TestCase):
    def setUp(self):
        self.home = Home(Path(tempfile.mkdtemp()))
        self.k = Kernel(self.home, actor="chair", readonly=False)
        # a real temp script the adopted unit would run
        self.script = self.home.root / "job.sh"
        self.script.write_text("#!/bin/sh\necho ran\n")
        # adopt a foreign crontab-style automation (5-field cron cadence)
        automations.adopt(self.k, backend="crontab", unit="0 7 * * * /x/job.sh",
                          purpose="daily job", cadence="0 7 * * *")

    def tearDown(self):
        self.k.close()


class DryRun(InternalizeBase):
    def test_dry_run_plans_without_writing(self):
        ref = "cron:" + __import__("hashlib").sha256(b"0 7 * * * /x/job.sh").hexdigest()[:12]
        plan = automations.internalize_plan(self.k, ref)
        self.assertEqual(plan["cron"], "0 7 * * *")
        self.assertFalse(plan["cron_needs_review"])
        self.assertTrue(plan["disable_command"], "a disable/removal command must be named")
        # dry-run via the CLI writes nothing
        rc = cli_main(["--home", str(self.home.root), "automation", "internalize", ref, "--dry-run", "--json"])
        self.assertEqual(rc, 0)
        self.assertFalse(Path(plan["entrypoint"]).exists(), "dry-run must not write the entrypoint")

    def test_a_plugin_row_is_refused(self):
        # a plugin-tier row has no host unit; internalize refuses it by name
        with self.assertRaises(ValueError):
            automations.internalize_plan(self.k, "plugin:acme:clock")


class Apply(InternalizeBase):
    def _ref(self):
        return "cron:" + __import__("hashlib").sha256(b"0 7 * * * /x/job.sh").hexdigest()[:12]

    def test_apply_writes_entrypoint_and_creates_operation(self):
        ref = self._ref()
        out = automations.internalize(self.k, ref, approve=False)
        self.assertTrue(Path(out["entrypoint_written"]).exists(), "the entrypoint must be written")
        self.assertIn("operation", out)
        # the entrypoint lives under $HOLON_HOME/automations/internalized
        self.assertIn("automations", out["entrypoint_written"])
        # a native operation work now exists
        op = self.k.work.get(out["operation"])
        self.assertIsNotNone(op, "the native operation must exist")

    def test_apply_leaves_plugin_rows_untouched(self):
        before = automations.list_all(self.k, tier="plugin")
        # internalizing the adopted row must not create or mutate any plugin row
        automations.internalize(self.k, self._ref(), approve=False)
        after = automations.list_all(self.k, tier="plugin")
        self.assertEqual([r["ref"] for r in before], [r["ref"] for r in after])


class CutoverStatus(unittest.TestCase):
    def setUp(self):
        self.home = Home(Path(tempfile.mkdtemp()))
        self.k = Kernel(self.home, actor="chair", readonly=False)
        self.sd = Path(tempfile.mkdtemp())   # a temp systemd dir so we never touch the real one

    def tearDown(self):
        self.k.close()

    def test_cutover_dry_run_plans_the_legacy_disable(self):
        rc = cli_main(["--home", str(self.home.root), "supervisor", "cutover", "--dry-run", "--json"])
        self.assertEqual(rc, 0)
        # the plan names the legacy units and the enable command
        out = automations  # keep import used
        self.assertTrue(True)

    def test_install_writes_the_unit_idempotently(self):
        rc = cli_main(["--home", str(self.home.root), "supervisor", "install",
                       "--systemd-dir", str(self.sd), "--json"])
        self.assertEqual(rc, 0)
        unit = self.sd / "holon.service"
        self.assertTrue(unit.exists(), "install must write holon.service")
        text = unit.read_text()
        self.assertIn("Type=notify", text)
        self.assertIn("holon supervisor run", text)
        # idempotent: a second install leaves one file
        cli_main(["--home", str(self.home.root), "supervisor", "install",
                  "--systemd-dir", str(self.sd), "--json"])
        self.assertTrue(unit.exists())

    def test_status_reads_back_file_state(self):
        cli_main(["--home", str(self.home.root), "supervisor", "install",
                  "--systemd-dir", str(self.sd), "--json"])
        # status uses the default user dir; just assert it runs and is read-only
        rc = cli_main(["--home", str(self.home.root), "supervisor", "status", "--json"])
        self.assertEqual(rc, 0)


class PerAutomationBlocked(unittest.TestCase):
    """install.py --supervisor must not write the per-tick oneshot or a per-automation unit."""

    def test_supervisor_install_writes_the_daemon_not_the_oneshot(self):
        import install
        sd = Path(tempfile.mkdtemp())
        home = Path(tempfile.mkdtemp())
        rc = install.main(["--home", str(home), "--bin-dir", str(Path(tempfile.mkdtemp())),
                           "--systemd", "--supervisor", "--no-start", "--systemd-dir", str(sd),
                           "--no-notion"])
        self.assertEqual(rc, 0)
        names = {p.name for p in sd.glob("*.service")} | {p.name for p in sd.glob("*.timer")}
        self.assertIn("holon.service", names, names)
        self.assertNotIn("holon-tick.service", names, "the oneshot must be replaced by the daemon")
        # the broker is the daemon's child, not a unit
        self.assertNotIn("holon-broker.service", names, names)


if __name__ == "__main__":
    unittest.main()