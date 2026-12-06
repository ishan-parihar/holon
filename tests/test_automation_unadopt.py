"""Q3: `automation unadopt` detaches an adopted row WITHOUT touching the host unit.

The registry records units this estate does not run (systemd timers, crontab entries). Some are
pure host-OS or personal-hardware jobs that should never have been adopted. `unadopt` removes the
registry row only — the host's own systemd/cron unit is never disabled, stopped, edited or
removed — and refuses plugin-tier rows and native schedules (those have their own doors). Every
removal records an explicit reason in the hash-chained event log, never a silent delete.
"""

import unittest
from unittest import mock

from holon.execution import automations
from tests.helpers import KernelCase


class TheUnadoptDoor(KernelCase):

    def _adopt(self, unit="host-backup.timer", backend="systemd-user"):
        return automations.adopt(self.k, backend=backend, unit=unit,
                                 purpose="A host job this estate should not govern",
                                 owner="operator", cadence="0 3 * * *")

    def _refs(self):
        return {r["ref"] for r in automations.list_all(self.k)}

    def test_a_dry_run_changes_nothing(self):
        ref = self._adopt()["ref"]
        out = automations.unadopt(self.k, ref, reason="not ours", dry_run=True)
        self.assertTrue(out["dry_run"])
        self.assertTrue(out["host_unit_untouched"])
        self.assertEqual(out["would_remove"]["unit"], "host-backup.timer")
        self.assertIn(ref, self._refs(), "a dry run must not remove the row")

    def test_apply_removes_the_row_and_keeps_the_host_unit(self):
        ref = self._adopt()["ref"]
        # The host unit is represented by a real file the "systemctl" would act on; unadopt must
        # never call systemctl at all, so the file is still there afterwards.
        with mock.patch.object(automations, "_run") as run:
            out = automations.unadopt(self.k, ref, reason="personal hardware", dry_run=False)
            run.assert_not_called()
        self.assertTrue(out["unadopted"])
        self.assertTrue(out["host_unit_untouched"])
        self.assertNotIn(ref, self._refs(), "the registry row is gone")

    def test_the_removal_is_recorded_with_its_reason(self):
        ref = self._adopt()["ref"]
        automations.unadopt(self.k, ref, reason="personal hardware", dry_run=False)
        events = self.k.work.events(ref, 50)
        self.assertTrue(any("unadopted: personal hardware" in (e["note"] or "") for e in events),
                        "the reason must survive in the audit trail, not a silent delete")

    def test_a_plugin_row_is_refused(self):
        # plugin-tier rows are not adopted from the host; there is nothing to unadopt.
        with self.assertRaises(ValueError):
            automations.unadopt(self.k, "plugin:whatever", dry_run=True)

    def test_a_native_schedule_is_refused(self):
        s = self._schedule()
        with self.assertRaises(ValueError):
            automations.unadopt(self.k, s["id"], dry_run=True)

    def test_an_unknown_ref_is_refused(self):
        with self.assertRaises(ValueError):
            automations.unadopt(self.k, "sys:no-such.timer", dry_run=True)

    def _schedule(self):
        w = self.add("Native digest", dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1, lane="script",
                             command="true")
        plan_id = self.k.work.needs(approval["id"])[0]
        self.k.approve(approval["id"], note="ok", recurring=True)
        return self.k.schedules.add("recurring", "0 9 * * *", template_id=plan_id)


if __name__ == "__main__":
    unittest.main()