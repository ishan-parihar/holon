"""Phase 16B/24A: the enrollment draft generator's cron translator + dispositions.

The first dry-run emitted `cron: null` for EVERY timer (the old regex only
recognised strings that already looked like cron) and left five timers
UNCLASSIFIED; worse, the pioneer-qf `@reboot` crontab line parsed as
`cron="@reboot sleep 90 && cd"` and drafted as ABSORB_AS_NATIVE_SCHEDULE — a
Plane-B unit queued for A-side enrollment (law 10). These tests pin the
translator, the dispositions and the plane-B exclusion.
"""
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location(
        "phase16b_enroll_timers", REPO / "scripts" / "phase16b_enroll_timers.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P16B = _load()


class OnCalendarToCron(unittest.TestCase):
    """Every OnCalendar form the live host actually carries must translate."""

    CASES = {
        "*:0/15": "*/15 * * * *",                    # trading-ops-ledger-sync
        "*:00/5": "*/5 * * * *",                     # trading-ops-pull
        "*-*-* 08:30:00": "30 8 * * *",              # career-metrics
        "Sun *-*-* 03:00:00": "0 3 * * 0",           # lifeos-notion-backup
        "*-*-* 00,06,12,18:20:00": "20 0,6,12,18 * * *",  # lifeos-refresh-snapshot
        "*-*-* 06:00:00": "0 6 * * *",               # loo-quote@day-start
        "*-*-* 21:00:00": "0 21 * * *",              # loo-quote@day-end
        "*:17": "17 * * * *",                        # skills-backup
        "daily": "0 0 * * *",                        # opencode-plugin-update
        "Mon..Fri *-*-* 22:30:00 UTC": "30 22 * * 1-5",   # p14-shadow-parity-daily
        "*:*:00": "* * * * *",                       # memory-wire-watchdog
        "*-*-* *:00/30:00": "*/30 * * * *",          # loo-snapshot-refresh
        "*-*-* 09,18:00:00": "0 9,18 * * *",         # inbox-scanner
        "11:00": "0 11 * * *",                       # daily-apply-digest
        "06:45": "45 6 * * *",                       # holon-feed-bridge
        "Mon *-*-* 06:20:00": "20 6 * * 1",          # resume-variant
        "Mon *-*-* 06:40:00": "40 6 * * 1",          # resume-figures
        "hourly": "0 * * * *",
        "weekly": "0 0 * * 1",                       # systemd weekly = Monday
        "monthly": "0 0 1 * *",
        "Tue,Thu *-*-* 09:00": "0 9 * * 2,4",
    }

    def test_supported_expressions_translate(self):
        for expr, want in self.CASES.items():
            with self.subTest(expr=expr):
                cron, err = P16B.oncalendar_to_cron(expr)
                self.assertIsNone(err, f"{expr} should be supported: {err}")
                self.assertEqual(want, cron)

    def test_unsupported_expressions_are_flagged_not_silent(self):
        for expr in ("*-*-* *:*:30",        # sub-minute
                     "2025-*-* 00:00:00",   # year-qualified: cron has no year
                     "secondly",            # every second
                     "Fri..Mon *-*-* 00:00",  # wrapping weekday range
                     ""):
            with self.subTest(expr=expr):
                cron, err = P16B.oncalendar_to_cron(expr)
                self.assertIsNone(cron)
                self.assertTrue(err, "an unsupported schedule must NAME why")

    def test_a_nonnumeric_step_is_unsupported(self):
        cron, err = P16B.oncalendar_to_cron("*-*-* *:00/x:00")
        self.assertIsNone(cron)
        self.assertTrue(err)


class MissedPolicyFollowsTheCron(unittest.TestCase):

    def test_daily_or_slower_coalesces_probes_skip(self):
        self.assertEqual("coalesce_one", P16B._missed_policy("30 8 * * *"))
        self.assertEqual("coalesce_one", P16B._missed_policy("0 9,18 * * *"))
        self.assertEqual("coalesce_one", P16B._missed_policy("40 6 * * 1"))
        self.assertEqual("skip", P16B._missed_policy("*/15 * * * *"))
        self.assertEqual("skip", P16B._missed_policy("* * * * *"))
        self.assertEqual("skip", P16B._missed_policy("17 * * * *"))
        self.assertEqual("skip", P16B._missed_policy(None))


class DispositionsAndDrafts(unittest.TestCase):

    def _drafts(self, unit_dir: Path) -> list[dict]:
        buf = io.StringIO()
        with mock.patch.object(P16B, "_cron_drafts", return_value=[]), \
                redirect_stdout(buf):
            rc = P16B.main(["--home", str(unit_dir), "--unit-dir", str(unit_dir),
                            "--json"])
        self.assertEqual(0, rc)
        return json.loads(buf.getvalue())["drafts"]

    def _write_timer(self, d: Path, name: str, oncalendar: str, exec_start: str):
        (d / name).write_text(
            "[Timer]\nOnCalendar=%s\n\n[Install]\nWantedBy=timers.target\n" % oncalendar)
        (d / (name[:-6] + ".service")).write_text(
            "[Service]\nExecStart=%s\n" % exec_start)

    def test_the_five_formerly_unclassified_timers_are_classified(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            cases = {
                "trading-ops-ledger-sync.timer": "*:0/15",
                "career-metrics.timer": "*-*-* 08:30:00",
                "lifeos-notion-backup.timer": "Sun *-*-* 03:00:00",
                "lifeos-refresh-snapshot.timer": "*-*-* 00,06,12,18:20:00",
                "loo-quote@day-start.timer": "*-*-* 06:00:00",
                "loo-quote@day-end.timer": "*-*-* 21:00:00",
            }
            for name, cal in cases.items():
                self._write_timer(d, name, cal, "/bin/true")
            drafts = {x["unit"]: x for x in self._drafts(d)}
            for name in cases:
                with self.subTest(unit=name):
                    self.assertEqual("ABSORB_AS_NATIVE_SCHEDULE",
                                     drafts[name]["disposition"])
                    self.assertIsNotNone(drafts[name]["schedule_draft"]["cron"],
                                         "a supported schedule must emit a real cron")

    def test_template_instances_inherit_the_template_disposition(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._write_timer(d, "loo-quote@.timer", "*-*-* 06:00:00", "/bin/true")
            self._write_timer(d, "loo-quote@day-start.timer", "*-*-* 06:00:00",
                              "/bin/true")
            drafts = {x["unit"]: x for x in self._drafts(d)}
            self.assertEqual("ABSORB_AS_NATIVE_SCHEDULE",
                             drafts["loo-quote@day-start.timer"]["disposition"])

    def test_supported_schedules_never_emit_a_null_cron(self):
        # real classified timer names + the live OnCalendar forms they carry
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for name, cal in {
                "trading-ops-pull.timer": "*:00/5",
                "trading-ops-ledger-sync.timer": "*:0/15",
                "career-metrics.timer": "*-*-* 08:30:00",
                "lifeos-notion-backup.timer": "Sun *-*-* 03:00:00",
                "lifeos-refresh-snapshot.timer": "*-*-* 00,06,12,18:20:00",
                "loo-snapshot-refresh.timer": "*-*-* *:00/30:00",
                "memory-wire-watchdog.timer": "*:*:00",
                "resume-variant.timer": "Mon *-*-* 06:20:00",
                "daily-apply-digest.timer": "11:00",
            }.items():
                self._write_timer(d, name, cal, "/bin/true")
            drafts = self._drafts(d)
            absorb = [x for x in drafts
                      if x["disposition"] == "ABSORB_AS_NATIVE_SCHEDULE"]
            self.assertTrue(absorb)
            for x in absorb:
                sd = x["schedule_draft"]
                self.assertIsNotNone(sd["cron"],
                                     f"{x['unit']} ({x['cadence']}) must translate")
                self.assertNotIn("unsupported", sd)

    def test_an_interval_timer_is_flagged_not_silent(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "loo-events-notify.timer").write_text(
                "[Timer]\nOnBootSec=2min\nOnUnitActiveSec=10min\n")
            (d / "loo-events-notify.service").write_text(
                "[Service]\nExecStart=/bin/true\n")
            drafts = {x["unit"]: x for x in self._drafts(d)}
            sd = drafts["loo-events-notify.timer"]["schedule_draft"]
            self.assertIsNone(sd["cron"])
            self.assertIn("OnUnitActiveSec", sd["unsupported"])



class CrontabDrafts(unittest.TestCase):

    def _crontab(self, text: str):
        return mock.patch.object(subprocess, "run",
                                 return_value=subprocess.CompletedProcess(
                                     ["crontab"], 0, stdout=text, stderr=""))

    PIONEER = ("@reboot sleep 90 && cd /srv/estate/pioneer-qf && "
               "/usr/bin/python3 -m Shared.resilience resume >> logs/jobs/resume.log "
               "2>&1 # PQF-AD-032 rdjob auto-resume")

    def test_reboot_pioneer_qf_is_plane_b_and_never_absorbed(self):
        with self._crontab(self.PIONEER + "\n"):
            drafts = P16B._cron_drafts()
        self.assertEqual(1, len(drafts))
        d = drafts[0]
        self.assertEqual("BRIDGE_EXTERNAL_PLANE_B", d["disposition"])
        self.assertIsNone(d["cron"], "@reboot has no cron schedule")
        self.assertIn("@reboot", d["unsupported"])
        self.assertIn("pioneer-qf", d["command"],
                      "the full command must survive — the old parse ate its head")

    def test_cron_keyword_lines_map_and_still_respect_dispositions(self):
        line = "@daily /srv/estate/holon/scripts/lifeos_report.py week\n"
        with self._crontab(line):
            drafts = P16B._cron_drafts()
        self.assertEqual(1, len(drafts))
        self.assertEqual("0 0 * * *", drafts[0]["cron"])
        self.assertEqual("ABSORB_AS_NATIVE_SCHEDULE", drafts[0]["disposition"])

    def test_five_field_cron_lines_pass_through(self):
        line = "*/10 * * * * /srv/estate/holon/scripts/inbox_scanner.py\n"
        with self._crontab(line):
            drafts = P16B._cron_drafts()
        self.assertEqual("*/10 * * * *", drafts[0]["cron"])
        self.assertEqual("ABSORB_AS_NATIVE_SCHEDULE", drafts[0]["disposition"])

    def test_non_domain_lines_are_still_skipped(self):
        with self._crontab("0 0 * * * /usr/bin/vacuum\n" + self.PIONEER + "\n"):
            drafts = P16B._cron_drafts()
        self.assertEqual(1, len(drafts))
        self.assertEqual("BRIDGE_EXTERNAL_PLANE_B", drafts[0]["disposition"])


if __name__ == "__main__":
    unittest.main()
