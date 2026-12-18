"""The two-plane trust law: an adopted automation's disposition, the internalize credential
preflight, and the dual-pair guard that keeps one job from firing on two clocks.

Guards for the 2026-12-08 final-polish wave. THE DEFECT THIS CLOSES: `internalize` could be
pointed at a unit whose job REQUIRES the operator's credentials — the 2026-11-15 failure class
(157 native fires, every one `missing --account`) — and a native schedule could be lit beside
the adopted unit still running the same script, so one job fired twice.

Zero-mock: real Kernel over a temp $HOLON_HOME, real unit files in a temp unit dir
(HOLON_SYSTEMD_USER_DIR), the host-state probe stubbed only where systemd itself is the seam.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from holon.cli import main as cli_main
from holon.execution import automations, lifecycle
from tests.helpers import KernelCase


class TrustDisposition(KernelCase):
    def setUp(self):
        super().setUp()
        self.units = Path(tempfile.mkdtemp(prefix="holon-units-"))
        patcher = mock.patch.dict(os.environ, {"HOLON_SYSTEMD_USER_DIR": str(self.units)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.units, True)

    # ── fixtures ────────────────────────────────────────────────────────────────
    def _unit(self, name="job.timer", service_extra="", timer_extra="",
              exec_start="/opt/job/run.sh"):
        (self.units / name).write_text(f"[Timer]\nOnCalendar=daily\n{timer_extra}")
        (self.units / (name[:-6] + ".service")).write_text(
            f"[Service]\nExecStart={exec_start}\n{service_extra}")
        return automations.adopt(self.k, backend="systemd-user", unit=name,
                                 purpose="the job", cadence="OnCalendar=daily")

    def _recurring(self, title="Job", command=None):
        w = self.add(title, dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1,
                             lane="script" if command else None,
                             **({"command": command} if command else {}))
        plan_id = self.k.work.needs(approval["id"])[0]
        self.k.approve(approval["id"], note="ok", recurring=True)
        return self.k.schedules.add("recurring", "0 9 * * *", template_id=plan_id)

    # ── classify ────────────────────────────────────────────────────────────────
    def test_classify_records_the_decision_and_its_reason(self):
        row = self._unit()
        out = automations.classify(self.k, row["ref"], "permanent-systemd",
                                   reason="needs the operator's channel token")
        self.assertEqual(out["disposition"], "permanent-systemd")
        self.assertEqual(out["disposition_reason"], "needs the operator's channel token")
        self.assertTrue(out["disposition_at"])
        with self.assertRaises(ValueError):
            automations.classify(self.k, row["ref"], "internalize-candidate", reason="")

    def test_classify_refuses_a_bad_disposition_a_missing_reason_and_a_bad_ref(self):
        row = self._unit()
        with self.assertRaises(ValueError):
            automations.classify(self.k, row["ref"], "permanent-ish", reason="x")
        with self.assertRaises(ValueError):
            automations.classify(self.k, row["ref"], "permanent-systemd", reason="  ")
        with self.assertRaises(ValueError):
            automations.classify(self.k, "sys:nope.timer", "permanent-systemd",
                                 reason="x")
        # and nothing was written by the refused calls
        self.assertEqual(automations.show(self.k, row["ref"])["disposition"],
                         "internalize-candidate")

    def test_cli_classify(self):
        row = self._unit()
        rc = cli_main(["--home", str(self.home.root), "automation", "classify",
                       row["ref"], "--disposition", "permanent-watchdog",
                       "--reason", "the N-1 survivor", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(automations.show(self.k, row["ref"])["disposition"],
                         "permanent-watchdog")

    # ── internalize refuses the recorded plane ──────────────────────────────────
    def test_internalize_refuses_a_permanent_disposition_by_name(self):
        row = self._unit()
        automations.classify(self.k, row["ref"], "permanent-systemd",
                             reason="operator keyring only")
        with self.assertRaises(ValueError) as cm:
            automations.internalize_plan(self.k, row["ref"], unit_dir=self.units)
        self.assertIn("permanent-systemd", str(cm.exception))
        self.assertIn("operator keyring only", str(cm.exception))
        with self.assertRaises(ValueError):
            automations.internalize(self.k, row["ref"], unit_dir=self.units)

    # ── the credential preflight ────────────────────────────────────────────────
    def test_preflight_blocks_an_env_file_outside_the_agent_reach(self):
        # outside self.tmp on purpose: the chair key's grandparent sweep declares every file
        # under the case tmp a kernel secret, which would test the 'secret' verdict instead
        outside_dir = Path(tempfile.mkdtemp(prefix="holon-outside-"))
        self.addCleanup(shutil.rmtree, outside_dir, True)
        outside = outside_dir / "outside.env"
        outside.write_text("TOKEN=x\n")
        row = self._unit(service_extra=f"EnvironmentFile={outside}\n")
        plan = automations.internalize_plan(self.k, row["ref"], unit_dir=self.units)
        self.assertTrue(plan["preflight_blocks"], "an unreadable declared input must block")
        self.assertTrue(any("unreadable" in b or "read reach" in b
                            for b in plan["preflight_blocks"]))
        with self.assertRaises(ValueError) as cm:
            automations.internalize(self.k, row["ref"], unit_dir=self.units)
        self.assertIn(str(outside), str(cm.exception))
        # dry-run still only reports: nothing was written
        self.assertFalse(Path(plan["entrypoint"]).exists())

    def test_preflight_blocks_a_declared_kernel_secret(self):
        row = self._unit(service_extra=f"EnvironmentFile={self.k.home.work_db}\n")
        plan = automations.internalize_plan(self.k, row["ref"], unit_dir=self.units)
        self.assertTrue(any("secret" in b for b in plan["preflight_blocks"]))
        with self.assertRaises(ValueError):
            automations.internalize(self.k, row["ref"], unit_dir=self.units)

    def test_preflight_passes_an_input_inside_the_read_reach(self):
        kb = self.home.root / "kb"
        kb.mkdir(parents=True, exist_ok=True)
        shared = kb / "shared.env"
        shared.write_text("FLAG=1\n")
        row = self._unit(service_extra=f"EnvironmentFile={shared}\n")
        plan = automations.internalize_plan(self.k, row["ref"], unit_dir=self.units)
        self.assertEqual(plan["preflight_blocks"], [])
        out = automations.internalize(self.k, row["ref"], unit_dir=self.units)
        self.assertTrue(Path(out["entrypoint_written"]).exists())

    # ── the dual-pair guard ─────────────────────────────────────────────────────
    def test_dual_pairs_names_a_native_schedule_and_an_adopted_unit_on_one_script(self):
        self._unit(exec_start="/opt/job/feed_bridge.py")
        self._recurring("Bridge", command="python3 /opt/job/feed_bridge.py --go")
        self._recurring("Other", command="/opt/job/unrelated.sh")
        pairs = automations.dual_pairs(self.k, unit_dir=self.units)
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]["script"], "/opt/job/feed_bridge.py")
        self.assertTrue(pairs[0]["native"].startswith("sch_"))

    def test_schedule_add_refuses_to_light_a_native_twin_of_a_permanent_unit(self):
        row = self._unit(exec_start="/opt/job/feed_bridge.py")
        automations.classify(self.k, row["ref"], "permanent-systemd",
                             reason="operator plane by decision")
        w = self.add("Twin", dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1, lane="script",
                             command="python3 /opt/job/feed_bridge.py")
        plan_id = self.k.work.needs(approval["id"])[0]
        self.k.approve(approval["id"], note="ok", recurring=True)
        with self.assertRaises(ValueError) as cm:
            self.k.schedules.add("recurring", "0 9 * * *", template_id=plan_id)
        self.assertIn("double-fire", str(cm.exception))
        self.assertIn("permanent-systemd", str(cm.exception))

    def test_schedule_enable_refuses_while_the_host_unit_is_active(self):
        row = self._unit(exec_start="/opt/job/feed_bridge.py")
        s = self._recurring("Twin", command="python3 /opt/job/feed_bridge.py")
        # This guard tests the active-unit rule, so the fixture must first clear the
        # independent roster's testing→production proof gate introduced with admission control.
        lc = lifecycle.Lifecycle(self.k.wconn)
        if lc.state_of("operation", s["id"]) != "testing":
            lc.set_state("operation", s["id"], "testing", actor="chair")
        lc.set_state("operation", s["id"], "production", actor="chair", dossier="d", probed=True)
        # an internalize-candidate only blocks while its host unit is still ACTIVE —
        # the host probe is the seam, stubbed here because systemd is not under test
        with mock.patch.object(automations, "host_state", return_value="active"):
            with self.assertRaises(ValueError) as cm:
                self.k.schedules.set_enabled(s["id"], True)
        self.assertIn("ACTIVE host unit", str(cm.exception))
        # the same row with the host unit gone is free to light
        with mock.patch.object(automations, "host_state", return_value="inactive"):
            self.k.schedules.set_enabled(s["id"], True)
        # and the Chair's --force is always the escape
        with mock.patch.object(automations, "host_state", return_value="active"):
            self.k.schedules.set_enabled(s["id"], True, force=True)

    def test_an_unrelated_command_is_not_shadowed(self):
        self._unit(exec_start="/opt/job/feed_bridge.py")
        s = self._recurring("Other", command="/opt/job/unrelated.sh")
        self.assertEqual(self.k.schedules.get(s["id"])["enabled"], 1)

    def test_same_script_different_args_is_a_review_shape_not_a_double_fire(self):
        """MEASURED LIVE 2026-12-08: a native preflight ran `daily_apply_digest.py
        --check-forge-tag` beside the timer's bare `daily_apply_digest.py`. Same file, different
        invocation — `same_args` separates the certain double-fire from the shape only a human
        can clear, and doctor grades it warning, not error."""
        from holon.integrity import doctor
        self._unit(exec_start="/opt/job/digest.py")
        self._recurring("Preflight", command="python3 /opt/job/digest.py --check-tag")
        pairs = automations.dual_pairs(self.k, unit_dir=self.units)
        self.assertEqual(len(pairs), 1)
        self.assertFalse(pairs[0]["same_args"], "different flags are a different invocation")
        with mock.patch.object(automations, "host_state", return_value="active"):
            found = doctor.run(self.k)
        pair = [f for f in found if f["check"] == "automation.dual_pair"]
        self.assertEqual(len(pair), 1)
        self.assertEqual(pair[0]["severity"], "warning",
                         "a different-mode invocation is reviewed, not declared a double-fire")
        self.assertIn("--check-tag", pair[0]["message"], "the finding shows both arg tails")

    # ── doctor sees the pair and the untracked timer ────────────────────────────
    def test_doctor_reports_the_dual_pair_and_the_untracked_timer(self):
        from holon.integrity import doctor
        # the native half is lit FIRST: the shadow guard refuses to create a twin of a
        # permanent-* adopted row, so the pair doctor reports is the pre-existing shape
        self._recurring("Bridge", command="python3 /opt/job/feed_bridge.py")
        row = self._unit(name="holon-dupe.timer", exec_start="/opt/job/feed_bridge.py")
        automations.classify(self.k, row["ref"], "permanent-systemd", reason="operator plane")
        (self.units / "holon-lonely.timer").write_text("[Timer]\nOnCalendar=hourly\n")
        with mock.patch.object(automations, "host_state", return_value="active"):
            found = doctor.run(self.k)
        pair = [f for f in found if f["check"] == "automation.dual_pair"]
        self.assertEqual(len(pair), 1)
        self.assertEqual(pair[0]["severity"], "error")
        self.assertIn("feed_bridge.py", pair[0]["message"])
        untracked = [f for f in found if f["check"] == "automation.untracked_timer"]
        self.assertEqual(len(untracked), 1)
        self.assertIn("holon-lonely.timer", untracked[0]["message"])


if __name__ == "__main__":
    unittest.main()
