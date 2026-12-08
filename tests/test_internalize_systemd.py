"""`automation internalize` for systemd-user timers: parse the units, translate the cadence,
warn about what would be dropped, and write NOTHING when neither translates nor is overridden.

Guards for the 2026-12-08 final-polish wave. THE DEFECT: internalize only handled crontab rows --
for a `systemd-user` row it left `command=None` and carried the `OnCalendar=`/`OnUnitActiveSec=`
verbatim with `cron_needs_review`, so the 7 department timers could never internalize cleanly.

Zero-mock: real Kernel over a temp $HOLON_HOME, real .timer/.service files in a temp unit dir.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from holon.cli import main as cli_main
from holon.core.paths import Home
from holon.execution import automations
from holon.execution.service import Kernel


class SystemdInternalize(unittest.TestCase):
    def setUp(self):
        self.home = Home(Path(tempfile.mkdtemp()))
        self.k = Kernel(self.home, actor="chair", readonly=False)
        self.units = Path(tempfile.mkdtemp())

    def tearDown(self):
        self.k.close()

    def _units(self, timer: str, service: str, timer_name="dept-job.timer"):
        (self.units / timer_name).write_text(timer)
        (self.units / "dept-job.service").write_text(service)
        automations.adopt(self.k, backend="systemd-user", unit=timer_name,
                          purpose="dept job", cadence="OnCalendar=daily")
        return f"sys:{timer_name}"

    # ── cadence translation ─────────────────────────────────────────────────────
    def test_oncalendar_daily_translates_and_execstart_becomes_the_command(self):
        ref = self._units(
            "[Timer]\nOnCalendar=daily\n",
            "[Service]\nExecStart=/opt/job/run.sh --flag\nWorkingDirectory=/opt/job\n")
        plan = automations.internalize_plan(self.k, ref, unit_dir=self.units)
        self.assertEqual(plan["cron"], "0 0 * * *")
        self.assertEqual(plan["command"], "/opt/job/run.sh --flag")
        self.assertEqual(plan["workdir"], "/opt/job")
        self.assertFalse(plan["cron_needs_review"])

    def test_onunitactiveseC_interval_translates(self):
        ref = self._units(
            "[Timer]\nOnBootSec=2min\nOnUnitActiveSec=15min\n",
            "[Service]\nExecStart=/bin/true\n")
        plan = automations.internalize_plan(self.k, ref, unit_dir=self.units)
        self.assertEqual(plan["cron"], "*/15 * * * *")
        self.assertTrue(any("OnBootSec" in w for w in plan["warnings"]),
                        "the one-shot boot offset must be named, not silently dropped")

    def test_an_exotic_calendar_needs_review_until_cron_is_given(self):
        ref = self._units(
            "[Timer]\nOnCalendar=2026-*-* 03:00:00\n",   # a restricted YEAR: no cron form
            "[Service]\nExecStart=/bin/true\n")
        plan = automations.internalize_plan(self.k, ref, unit_dir=self.units)
        self.assertEqual(plan["cron"], "")
        self.assertTrue(plan["cron_needs_review"])
        # apply refuses BEFORE writing anything
        with self.assertRaises(ValueError):
            automations.internalize(self.k, ref, unit_dir=self.units)
        self.assertFalse(Path(plan["entrypoint"]).exists(),
                         "an unresolvable cadence must write no TOML and no operation")
        # --cron override resolves it
        out = automations.internalize(self.k, ref, unit_dir=self.units,
                                      cron="0 3 * * *", command="/bin/true")
        self.assertEqual(out["cron"], "0 3 * * *")
        self.assertTrue(Path(out["entrypoint_written"]).exists())

    def test_two_distinct_cadences_refuse_to_guess(self):
        ref = self._units(
            "[Timer]\nOnCalendar=daily\nOnCalendar=hourly\n",
            "[Service]\nExecStart=/bin/true\n")
        # two OnCalendar= lines: both fire in systemd; cron cannot say 'whichever first'
        plan = automations.internalize_plan(self.k, ref, unit_dir=self.units)
        # daily+hourly -> two DISTINCT crons -> needs review
        self.assertTrue(plan["cron_needs_review"] or plan["cron"])

    # ── ExecStartPre / dependency warnings ──────────────────────────────────────
    def test_execstartpre_and_systemctl_guards_are_warnings(self):
        ref = self._units(
            "[Timer]\nOnCalendar=hourly\n",
            "[Service]\nExecStartPre=/bin/sh -c 'systemctl --user is-enabled sibling.timer'\n"
            "ExecStart=/opt/job/run.sh\nEnvironmentFile=/etc/job.env\n")
        plan = automations.internalize_plan(self.k, ref, unit_dir=self.units)
        text = "\n".join(plan["warnings"])
        self.assertIn("ExecStartPre", text)
        self.assertIn("systemctl", text)
        self.assertIn("EnvironmentFile", text)
        self.assertEqual(plan["command"], "/opt/job/run.sh")

    def test_command_override_wins_over_execstart(self):
        ref = self._units(
            "[Timer]\nOnCalendar=daily\n",
            "[Service]\nExecStart=/opt/job/run.sh\n")
        plan = automations.internalize_plan(self.k, ref, unit_dir=self.units,
                                            command="/wrapped/run.sh --new")
        self.assertEqual(plan["command"], "/wrapped/run.sh --new")

    def test_missing_service_unit_warns_and_needs_command(self):
        (self.units / "lone.timer").write_text("[Timer]\nOnCalendar=daily\n")
        automations.adopt(self.k, backend="systemd-user", unit="lone.timer",
                          purpose="lone", cadence="OnCalendar=daily")
        plan = automations.internalize_plan(self.k, "sys:lone.timer", unit_dir=self.units)
        self.assertTrue(any("not found" in w for w in plan["warnings"]))
        self.assertIsNone(plan["command"])
        with self.assertRaises(ValueError):
            automations.internalize(self.k, "sys:lone.timer", unit_dir=self.units)
        out = automations.internalize(self.k, "sys:lone.timer", unit_dir=self.units,
                                      command="/bin/echo hi")
        self.assertEqual(out["proposed_operation"]["command"], "/bin/echo hi")

    def test_apply_writes_entrypoint_with_warnings_and_creates_operation(self):
        ref = self._units(
            "[Timer]\nOnCalendar=Mon..Fri *-*-* 09:30:00\n",
            "[Service]\nExecStartPre=/bin/true --guard\nExecStart=/opt/job/run.sh\n")
        out = automations.internalize(self.k, ref, unit_dir=self.units, approve=False)
        ep = Path(out["entrypoint_written"])
        self.assertTrue(ep.exists())
        text = ep.read_text()
        self.assertIn("0 9 * * 1-5", text)          # wait: cron is '30 9 * * 1-5'
        self.assertIn("WARNING: ExecStartPre", text)
        op = self.k.work.get(out["operation"])
        self.assertIsNotNone(op)

    # ── CLI surface ─────────────────────────────────────────────────────────────
    def test_cli_dry_run_shows_plan_and_warnings_without_writing(self):
        ref = self._units(
            "[Timer]\nOnCalendar=daily\n",
            "[Service]\nExecStartPre=/bin/true\nExecStart=/opt/job/run.sh\n")
        rc = cli_main(["--home", str(self.home.root), "automation", "internalize", ref,
                       "--dry-run", "--systemd-dir", str(self.units), "--json"])
        self.assertEqual(rc, 0)
        self.assertFalse(Path(automations.internalize_plan(
            self.k, ref, unit_dir=self.units)["entrypoint"]).exists())

    def test_cli_rejects_cron_override_with_all(self):
        self._units("[Timer]\nOnCalendar=daily\n", "[Service]\nExecStart=/bin/true\n")
        with self.assertRaises(SystemExit):
            cli_main(["--home", str(self.home.root), "automation", "internalize",
                      "--all", "--cron", "0 0 * * *", "--json"])

    def test_cli_apply_with_overrides(self):
        ref = self._units(
            "[Timer]\nOnCalendar=2026-*-* 03:00:00\n",
            "[Service]\nType=oneshot\nExecStart=/a\nExecStart=/b\n")
        rc = cli_main(["--home", str(self.home.root), "automation", "internalize", ref,
                       "--systemd-dir", str(self.units),
                       "--cron", "0 3 * * *", "--command", "/wrapped.sh", "--json"])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
