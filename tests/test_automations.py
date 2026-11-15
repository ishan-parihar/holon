"""One registry over every automation on the machine, whatever clock runs it.

The kernel already owned the clock for anything that is work. What it did not own was the other
estate — the systemd timers and crontab entries — so an agent asked "what runs here?" needed two
schedulers, three formats and a manual join, and a job that existed in BOTH at once (a Holon
schedule failing a hundred times beside the unit that replaced it) read as two healthy rows.

These guards hold the registry's three rules: a native row is derived and never copied, an adopted
row records an observation rather than assuming one, and a foreign unit that is really WORK is
reported as mis-tiered rather than quietly adopted.
"""

import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from holon.execution import automations
from holon.integrity import doctor
from tests.helpers import KernelCase


class TheRegistry(KernelCase):
    def _recurring(self, title="Daily digest", command=None):
        w = self.add(title, dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1, lane="script" if command else None,
                             **({"command": command} if command else {}))
        plan_id = self.k.work.needs(approval["id"])[0]
        self.k.approve(approval["id"], note="ok", recurring=True)
        return self.k.schedules.add("recurring", "0 9 * * *", template_id=plan_id)

    def test_every_schedule_is_a_row_with_no_second_store(self):
        """The native half is DERIVED. A copy would drift from `schedules` on the first change, which
        is the failure the whole registry exists to end."""
        s = self._recurring("Native digest")
        rows = automations.list_all(self.k)
        row = next(r for r in rows if r["ref"] == s["id"])
        self.assertEqual(row["tier"], "native")
        self.assertEqual(row["title"], "Native digest")
        self.assertEqual(row["state"], "on")
        # and it follows the source: disable the schedule, the registry says so on the next call
        self.k.schedules.set_enabled(s["id"], False)
        again = next(r for r in automations.list_all(self.k) if r["ref"] == s["id"])
        self.assertEqual(again["state"], "off", "no cached copy to go stale")

    def test_an_adopted_unit_round_trips_through_the_registry(self):
        r = automations.adopt(self.k, backend="systemd-user", unit="unit-a.timer",
                              purpose="Backs up the thing", owner="ishanp", cadence="0 3 * * *")
        self.assertEqual(r["tier"], "adopted")
        self.assertEqual(r["backend"], "systemd-user")
        self.assertEqual(r["state"], "unknown", "nothing has observed it yet")
        again = automations.show(self.k, "sys:unit-a.timer")
        self.assertEqual(again["purpose"], "Backs up the thing")
        self.assertEqual(again["owner"], "ishanp")
        self.assertIn("journalctl --user -u unit-a.timer", again["log"],
                      "the log destination is NAMED, not faked: the kernel does not read journald")

    def test_a_crontab_ref_is_derived_from_its_text(self):
        """A crontab entry has no name, so an edited cronline must be a DIFFERENT automation — never
        a silent overwrite of the old one's record."""
        a = automations.adopt(self.k, backend="crontab", unit="*/5 * * * * docker exec x y",
                              purpose="Fires the routines")
        b = automations.adopt(self.k, backend="crontab", unit="*/6 * * * * docker exec x y",
                              purpose="Fires the routines")
        self.assertNotEqual(a["ref"], b["ref"])
        self.assertTrue(a["ref"].startswith("cron:"))

    def test_an_adopt_without_a_purpose_is_refused(self):
        """A row with no purpose is a name in a table. The purpose is the whole point of adopting."""
        with self.assertRaises(ValueError):
            automations.adopt(self.k, backend="systemd-user", unit="u.timer", purpose="   ")
        with self.assertRaises(ValueError):
            automations.adopt(self.k, backend="at", unit="u", purpose="x")

    def test_reconcile_observes_and_writes_what_it_saw(self):
        automations.adopt(self.k, backend="systemd-user", unit="unit-b.timer", purpose="Watches a disk")
        with mock.patch.object(automations, "_systemctl_show", return_value="active"), \
             mock.patch.object(automations, "_cron_daemon_running", return_value=False):
            out = automations.reconcile(self.k)
        self.assertEqual(out["observed"], 1)
        row = automations.show(self.k, "sys:unit-b.timer")
        self.assertEqual(row["state"], "active")
        self.assertIsNotNone(row["last_seen_at"])

    def test_a_unit_that_cannot_be_reached_keeps_its_previous_answer(self):
        """One failed probe is not a dead unit. Marking it dead on a transient failure is how a
        registry trains its reader to ignore it."""
        automations.adopt(self.k, backend="systemd-user", unit="unit-c.timer", purpose="Flaky probe")
        with mock.patch.object(automations, "_systemctl_show", return_value="active"):
            automations.reconcile(self.k)
        with mock.patch.object(automations, "_systemctl_show", return_value=None):
            automations.reconcile(self.k)
        row = automations.show(self.k, "sys:unit-c.timer")
        self.assertEqual(row["state"], "unknown", "it says it does not know, not that it is dead")


class TheDoctorsEstateChecks(KernelCase):
    def test_a_never_observed_row_is_reported(self):
        automations.adopt(self.k, backend="systemd-user", unit="never-seen.timer", purpose="Unwatched")
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.unseen"]
        self.assertEqual(len(found), 1, "the registry must not report an assumption as a fact")
        self.assertIn("never-seen.timer", found[0]["message"])
        self.assertIn("reconcile", found[0]["message"], "the finding names the fix")

    def test_a_recently_observed_row_is_silent(self):
        """The calibration: the same check must stay quiet on a row it has just seen, or it cries
        wolf on every heartbeat and is muted by its own noise."""
        automations.adopt(self.k, backend="systemd-user", unit="fresh.timer", purpose="Watched")
        with mock.patch.object(automations, "_systemctl_show", return_value="active"):
            automations.reconcile(self.k)
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.unseen"
                 and "fresh.timer" in f["message"]]
        self.assertEqual(found, [])

    def test_two_automations_with_one_purpose_are_reported(self):
        """The exact shape the registry exists to catch: the same job in two schedulers, each
        looking healthy in its own."""
        automations.adopt(self.k, backend="systemd-user", unit="dupe-a.timer", purpose="The same job")
        automations.adopt(self.k, backend="systemd-user", unit="dupe-b.timer", purpose="The same job")
        found = [f for f in doctor.run(self.k) if f["check"] == "automation.duplicate"]
        self.assertEqual(len(found), 1, "one purpose, two automations, one finding")
        self.assertIn("dupe-a.timer", found[0]["message"])
        self.assertIn("dupe-b.timer", found[0]["message"])

    def test_work_parked_in_a_unit_file_is_reported_as_mis_tiered(self):
        """A systemd unit that calls the kernel is an operation wearing a unit file: no approval, no
        ledger, no isolation. It is work, and the registry says so instead of adopting it quietly."""
        from pathlib import Path
        d = Path.home() / ".config" / "systemd" / "user"
        made = False
        if d.is_dir():
            unit = d / "zz-doctest-holon.timer"
            try:
                unit.write_text("[Timer]\n# runs /home/ishanp/bin/holon tick\n")
                made = True
            except OSError:
                made = False
        if not made:
            self.skipTest("no writable user unit directory in this environment")
        try:
            automations.adopt(self.k, backend="systemd-user", unit=unit.name, purpose="Parked work")
            found = [f for f in doctor.run(self.k) if f["check"] == "automation.mis-tiered"
                     and unit.name in f["message"]]
            self.assertEqual(len(found), 1)
            self.assertIn("kernel's tier", found[0]["message"])
        finally:
            unit.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()