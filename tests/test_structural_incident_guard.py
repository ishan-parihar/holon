"""A structural incident must not raise `incident.guard`; a work-class one must.

WHY THIS EXISTS. `incident.guard` asks whether a closed incident's fix left something that
re-checks it. For an incident whose SUBJECT is the loop itself -- "runs keep failing on tsk_…",
"doctor reports aos.up", "the 14:00 loop failed" -- there is no fix to guard: the loop is the
guard. Measured on the live instance 2026-11-24, classifying by the mechanism that OPENED each
incident rather than by a title substring:

    runs keep failing / keep dying   2,962
    doctor reports                     285
    housekeeping / loop / backup        38
    schedule … keeps failing            47   (a failing schedule is the loop noticing itself)
    work-class (a real fix)              0

So the check fired on ~3,332 rows that can never satisfy it, and the report carried 1,304 of them
on every heartbeat -- noise that trains the reader to skip the check entirely.

WHAT THE FIX MUST NOT DO. It must not silence a REAL incident. The 38 invariant/rubric rows name a
fix (an invariant was violated; a rubric stopped parsing), so they keep raising. And a work-class
incident -- one a person or an agent opened about their own work -- must still raise, because that
is exactly the case where a missing guard means a regression will come back silently.
"""
from __future__ import annotations

import unittest

from holon.execution.service import Kernel
from holon.integrity import doctor
from tests.helpers import KernelCase


class StructuralIncidentsDoNotRaiseAGuardFinding(KernelCase):
    def _closed_incident(self, title: str) -> str:
        """Open an incident and close it, the way the loop does, and return its id."""
        w = self.add(title, intent="a mechanism noticed something",
                      source="kernel", requested_by="kernel", priority=1,
                      task_class="incident",
                      acceptance="the cause is fixed and the failing path works again")
        self.k.work._finish(w, "done", "closed by the test", actor="kernel")
        return w["id"]

    def _guard_findings(self) -> list[dict]:
        return [f for f in doctor.run(self.k) if f["check"] == "incident.guard"]

    def test_a_runs_keep_failing_incident_raises_nothing(self):
        """The largest structural family (2,962 live rows): the loop is the guard."""
        self._closed_incident("Incident: runs keep failing on tsk_01M5V0ZHEK9S0JFH014GS8XMBE")
        self.assertEqual(self._guard_findings(), [],
                         "a loop noticing its own failing runs leaves no fix to guard")

    def test_a_doctor_reports_incident_raises_nothing(self):
        """The second family (285 live rows), same argument."""
        self._closed_incident("Incident: doctor reports aos.up")
        self.assertEqual(self._guard_findings(), [])

    def test_a_schedule_keeps_failing_incident_raises_nothing(self):
        """47 live rows: a schedule that keeps failing IS the loop noticing itself."""
        self._closed_incident("Incident: schedule sch_01M6NGN9S4GH2B62JQBFQ5BSXH keeps failing")
        self.assertEqual(self._guard_findings(), [])

    def test_a_loop_failure_incident_raises_nothing(self):
        self._closed_incident("Incident: the feedback loop failed")
        self.assertEqual(self._guard_findings(), [])

    def test_a_work_class_incident_still_raises(self):
        """The case the check exists for: a real incident whose fix must leave a re-check.

        If this stops raising, the check has been deleted rather than scoped.
        """
        wid = self._closed_incident("Incident: the ledger writer dropped a row")
        found = self._guard_findings()
        self.assertEqual(len(found), 1, "a work-class incident with no guard is still reported")
        self.assertIn("ledger writer", found[0]["message"])

    def test_an_invariant_violation_still_raises(self):
        """The 38 other-mechanism rows name a real fix, so they keep the finding."""
        self._closed_incident("Incident: invariant single-writer violated")
        found = self._guard_findings()
        self.assertEqual(len(found), 1, "an invariant violation names a fix that must be guarded")
        self.assertIn("single-writer", found[0]["message"])

    def test_a_registered_guard_satisfies_a_work_class_incident(self):
        """The original contract, unchanged: a guard on the work silences the finding."""
        wid = self._closed_incident("Incident: the ledger writer dropped a row")
        self.k.wconn.execute(
            "INSERT INTO guards (work_id, name, \"check\", timeout, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (wid, "the ledger writer leaves a row behind", "some-class", 60,
             "2026-11-24T00:00:00Z"))
        self.k.wconn.commit()
        self.assertEqual(self._guard_findings(), [],
                         "a registered guard is exactly what the finding asks for")

    def test_a_waived_work_class_incident_is_silent(self):
        """And the escape hatch still works for the rows a person has judged."""
        wid = self._closed_incident("Incident: the ledger writer dropped a row")
        self.k.wconn.execute("INSERT INTO settings (key, value) VALUES (?, ?)",
                             (f"incident:{wid}:waived", "true"))
        self.k.wconn.commit()
        self.assertEqual(self._guard_findings(), [])


if __name__ == "__main__":
    unittest.main()