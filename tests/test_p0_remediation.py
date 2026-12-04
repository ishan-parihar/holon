"""P0 remediation guards (zero-mock): deterministic auto-heal on WARN, honest schedule
diagnostics, and a start-limited tick unit.

Each test drives the real kernel on a temporary HOLON_HOME (KernelCase) or the real pure
functions -- no stubbed seams.
"""

import unittest
from datetime import datetime, timedelta, timezone

from holon.integrity import heal, doctor
from tests.helpers import KernelCase, REPO


class HealPlanSeverity(unittest.TestCase):
    def test_deterministic_auto_fires_on_a_warning(self):
        # code.root is a FACT repair: a stale record is wrong at any severity.
        got = heal.plan([{"severity": "warning", "check": "code.root",
                          "subject": "code", "message": "stale record"}], [])
        autos = [a for a in got if a["kind"] == "auto" and a["check"] == "code.root"]
        self.assertTrue(autos, f"a WARN code.root must still buy an auto act: {got}")

    def test_a_warning_non_auto_is_still_gated(self):
        # The spend-gate is intact: a warning that is not a deterministic auto buys no body.
        got = heal.plan([{"severity": "warning", "check": "isolation.reach",
                          "subject": "x", "message": "m"}], [])
        self.assertEqual(got, [], f"a non-auto warning must stay gated: {got}")

    def test_error_auto_still_fires(self):
        got = heal.plan([{"severity": "error", "check": "code.root", "message": "stale"}], [])
        self.assertTrue(any(a["kind"] == "auto" for a in got))

    def test_watchdog_present_is_a_chair_act(self):
        # Installing a host unit is an operator act, not an agent repair (which would starve).
        self.assertEqual(heal.classify({"check": "watchdog.present"}), "chair")


class ScheduleDiagnostics(unittest.TestCase):
    """A schedule row with cumulative `missed` must not be reported as a dead clock when the
    clock is current; a live refusal must name its cause from the dispatch ledger."""

    def _kernel_with_schedule(self):
        case = KernelCase()
        case.setUp()
        self.addCleanup(case.tearDown)
        w = case.add("Daily digest", dept="eng", task_class="digest")
        approval = case.plan(w, writes=[], assignee=case.dev1)
        plan_id = case.k.work.needs(approval["id"])[0]
        case.k.approve(approval["id"], note="ok as a daily template", recurring=True)
        sid = case.k.schedules.add("recurring", "0 9 * * *", template_id=plan_id)
        if isinstance(sid, dict):
            sid = sid["id"]
        return case, sid

    @staticmethod
    def _iso(dt):
        return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    def test_refused_schedule_names_the_cause_not_a_dead_clock(self):
        case, sid = self._kernel_with_schedule()
        now = datetime.now(timezone.utc)
        case.k.wconn.execute(
            "UPDATE schedules SET missed=5, last_run_at=?, next_run_at=? WHERE id=?",
            (self._iso(now), self._iso(now + timedelta(days=1)), sid))
        case.k.wconn.execute(
            "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at, outcome, why) "
            "VALUES (?,?,?,?,?,?,?)",
            ("dsp_test_1", sid, case.dev1, "execute", self._iso(now), "refused",
             "smoke checks are failing; no ready execute stage is free"))
        case.k.wconn.commit()
        findings = doctor.run(case.k)
        refused = [f for f in findings if f["check"] == "schedule.refused"]
        self.assertTrue(refused, f"a live refusal must surface as schedule.refused: {findings}")
        self.assertIn("smoke checks are failing", refused[0]["message"])
        for f in findings:
            if f["check"].startswith("schedule."):
                self.assertNotIn("heartbeat was not ticking", f["message"])

    def test_past_downtime_is_not_reported_as_a_dead_clock(self):
        case, sid = self._kernel_with_schedule()
        now = datetime.now(timezone.utc)
        case.k.wconn.execute(
            "UPDATE schedules SET missed=5, last_run_at=?, next_run_at=? WHERE id=?",
            (self._iso(now), self._iso(now + timedelta(days=1)), sid))
        case.k.wconn.commit()
        findings = doctor.run(case.k)
        missed = [f for f in findings if f["check"] == "schedule.missed"]
        self.assertTrue(missed, f"the cumulative missed windows must still be reported: {findings}")
        self.assertIn("clock is current", missed[0]["message"])
        self.assertNotIn("was not ticking", missed[0]["message"])


class TickUnit(unittest.TestCase):
    def test_tick_template_has_a_start_limit(self):
        text = (REPO / "adapters/systemd/holon-tick.service").read_text()
        self.assertIn("StartLimitIntervalSec=", text,
                      "a wedged tick must hit a start limit and reach the watchdog, not loop forever")
        self.assertIn("StartLimitBurst=", text)


if __name__ == "__main__":
    unittest.main()