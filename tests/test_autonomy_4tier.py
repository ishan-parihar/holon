"""Sprint 4 Task 4.1/4.6 — the 4-tier approval router.

Two layers, deliberately separate:

* `ResolvePlanApproval` drives `autonomy.resolve_plan_approval` as a pure
  function — the full chair/hod/ceo/policy_auto matrix, including the
  fail-closed FINANCIAL_SPEND_BLOCKED and protected-gate paths.
* `FourTierLive` drives `Work.submit_plan` through a real Kernel under
  `[autonomy] mode = "contract_scoped"`: `policy_auto` must NOT park the work
  in `awaiting_approval` — the approve stage is minted already-decided with
  `decided_by="policy:process_autonomy"` (Law 4: the record names the policy,
  never a person who did not decide) and execute opens immediately; hod/ceo/
  chair routes retarget the approver to that altitude's queue.
"""

from __future__ import annotations

import unittest

from holon.core import vocab
from holon.execution.autonomy import (
    POLICY_AUTO_DECIDER,
    ApprovalDecision,
    resolve_plan_approval,
)
from tests.helpers import JD, KernelCase


def _ctx(**over):
    ctx = {
        "mode": "contract_scoped",
        "dept_slug": "eng",
        "actor_altitude": "emp",
        "task": {"task_class": None, "risk": "normal", "dept_id": "d1"},
        "plan": {"kind": "plan", "writes": ["scripts/x.py"],
                 "writes_fingerprint": "fp-test"},
        "grade": 2,
        "grade_cap": 3,
        "process_bound": True,
        "dept_domain": True,
    }
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(ctx.get(k), dict):
            ctx[k] = {**ctx[k], **v}
        else:
            ctx[k] = v
    return ctx


class ResolvePlanApproval(unittest.TestCase):
    def test_routes_vocab_is_the_law5_enum(self):
        self.assertEqual(vocab.APPROVAL_ROUTES,
                         ("policy_auto", "hod", "ceo", "chair"))

    def test_routine_bound_employee_work_is_policy_auto(self):
        d = resolve_plan_approval(_ctx())
        self.assertEqual(d.route, "policy_auto")
        self.assertEqual(d.decider_label, POLICY_AUTO_DECIDER)
        self.assertEqual(d.policy_rule, "policy_auto.owned_process")

    def test_supervised_mode_fails_closed_to_chair(self):
        d = resolve_plan_approval(_ctx(mode="supervised"))
        self.assertEqual(d.route, "chair")
        self.assertEqual(d.policy_rule, "chair.fail_closed")

    def test_objective_task_class_is_chair_business(self):
        d = resolve_plan_approval(_ctx(task={"task_class": "objective"}))
        self.assertEqual(d.route, "chair")
        self.assertEqual(d.policy_rule, "chair.objective_board_only")

    def test_writes_into_objectives_is_chair_business(self):
        d = resolve_plan_approval(_ctx(plan={"writes": ["objectives/OB-001.md"]}))
        self.assertEqual(d.route, "chair")
        self.assertEqual(d.policy_rule, "chair.objective_path")

    def test_spend_over_zero_is_financial_spend_blocked(self):
        d = resolve_plan_approval(_ctx(spend_usd=0.01))
        self.assertEqual(d.route, "chair")
        self.assertEqual(d.policy_rule, "chair.FINANCIAL_SPEND_BLOCKED")
        self.assertIn("FINANCIAL_SPEND_BLOCKED", d.reason)

    def test_external_action_without_verdict_fails_closed(self):
        d = resolve_plan_approval(_ctx(plan={"external_action": True}))
        self.assertEqual(d.route, "chair")
        self.assertEqual(d.policy_rule, "chair.external_action_unverified")

    def test_external_action_without_active_clause_is_chair(self):
        d = resolve_plan_approval(_ctx(
            plan={"external_action": True},
            ea={"allowed": False, "code": "CONTRACT_MISSING_OR_INACTIVE",
                "reason": "no contract"}))
        self.assertEqual(d.route, "chair")
        self.assertTrue(d.policy_rule.startswith("chair.external_action_"))

    def test_signed_external_action_clause_is_autonomous(self):
        d = resolve_plan_approval(_ctx(
            plan={"external_action": True, "clause_id": "EA-001"},
            ea={"allowed": True, "code": "OK", "reason": "clause active"}))
        self.assertEqual(d.route, "policy_auto")

    def test_uncovered_irreversible_risk_is_chair(self):
        d = resolve_plan_approval(_ctx(task={"risk": "irreversible"}))
        self.assertEqual(d.route, "chair")
        self.assertEqual(d.policy_rule, "chair.irreversible_uncovered")

    def test_covered_irreversible_risk_may_route_on(self):
        d = resolve_plan_approval(_ctx(
            task={"risk": "irreversible"},
            ea={"allowed": True, "code": "OK", "reason": "signed clause"}))
        self.assertNotEqual(d.route, "chair")

    def test_protected_gate_path_without_adr_is_chair(self):
        d = resolve_plan_approval(_ctx(
            plan={"writes": ["holon/execution/policy.py"]}))
        self.assertEqual(d.route, "chair")
        self.assertEqual(d.policy_rule, "chair.protected_gate")

    def test_all_six_protected_paths_are_chair_routed(self):
        from holon.planes.evolution.constitutional_gate import PROTECTED_GATE_PATHS
        self.assertEqual(len(PROTECTED_GATE_PATHS), 6)
        for path in PROTECTED_GATE_PATHS:
            d = resolve_plan_approval(_ctx(plan={"writes": [path]}))
            self.assertEqual(d.route, "chair", path)
            self.assertEqual(d.policy_rule, "chair.protected_gate", path)

    def test_department_creation_is_ceo_altitude(self):
        d = resolve_plan_approval(_ctx(task={"task_class": "department"}))
        self.assertEqual(d.route, "ceo")
        self.assertEqual(d.policy_rule, "ceo.org_shape")

    def test_kernel_mutation_proposal_is_ceo_altitude(self):
        d = resolve_plan_approval(_ctx(kernel_mutation=True))
        self.assertEqual(d.route, "ceo")

    def test_cross_department_work_is_ceo_altitude(self):
        d = resolve_plan_approval(_ctx(cross_dept=True))
        self.assertEqual(d.route, "ceo")

    def test_role_change_is_hod_altitude(self):
        d = resolve_plan_approval(_ctx(role_change=True))
        self.assertEqual(d.route, "hod")
        self.assertEqual(d.policy_rule, "hod.dept_governance")

    def test_dept_governance_writes_are_hod_altitude(self):
        for w in ("adrs/AD-001.md", "guards/checks.toml", "processes/PR-001.md"):
            d = resolve_plan_approval(_ctx(plan={"writes": [w]}))
            self.assertEqual(d.route, "hod", w)

    def test_grade_above_ceiling_is_hod_altitude(self):
        d = resolve_plan_approval(_ctx(grade=4, grade_cap=2))
        self.assertEqual(d.route, "hod")

    def test_guardrail_denied_writes_disqualify_policy_auto(self):
        d = resolve_plan_approval(_ctx(
            denied_writes=[("holon/x.py", "deny:holon/**", "employee may not write")]))
        self.assertEqual(d.route, "chair")
        self.assertEqual(d.policy_rule, "chair.fail_closed")

    def test_employee_below_grade_cap_still_policy_auto(self):
        d = resolve_plan_approval(_ctx(grade=2, grade_cap=2))
        self.assertEqual(d.route, "policy_auto")

    def test_missing_writes_fingerprint_is_hod_business_not_policy_auto(self):
        """C-02: `writes_fingerprint=None` fails `_stale` open — the zero-friction
        lane may not mint an execute stage whose writes nothing re-hashes."""
        d = resolve_plan_approval(_ctx(plan={"writes_fingerprint": None}))
        self.assertEqual(d.route, "hod")
        self.assertEqual(d.decider_label, "hod:eng")
        self.assertEqual(d.policy_rule, "policy_auto.missing_writes_fingerprint")
        self.assertIn("missing_writes_fingerprint", d.reason)

    def test_unfingerprintable_writes_are_hod_business(self):
        """Writes that are all non-path (URLs) fingerprint to None — same hole."""
        d = resolve_plan_approval(_ctx(
            plan={"writes": ["https://example.com/x"], "writes_fingerprint": None}))
        self.assertEqual(d.route, "hod")
        self.assertEqual(d.policy_rule, "policy_auto.missing_writes_fingerprint")

    def test_apply_plan_without_fingerprint_is_not_penalised(self):
        """`apply` plans never take the policy_auto lane (submit_plan checks), so
        the fingerprint gate must not retarget them to the HOD either."""
        d = resolve_plan_approval(_ctx(
            plan={"apply": True, "writes_fingerprint": None}))
        self.assertEqual(d.route, "policy_auto")

    def test_decision_is_frozen(self):
        d = resolve_plan_approval(_ctx())
        self.assertIsInstance(d, ApprovalDecision)
        with self.assertRaises(Exception):
            d.route = "chair"  # type: ignore[misc]


class FourTierLive(KernelCase):
    """The router wired through `Work.submit_plan` on a contract_scoped org."""

    config = '[autonomy]\nmode = "contract_scoped"\n'

    def setUp(self):
        super().setUp()
        self.ed = self.k.org.hire(
            name="Ed", title="Engineer", dept="eng", job_description=JD,
            roles=["planner", "executor"], driver="fake", reason="capacity",
            status="active")["id"]

    def _plan_as(self, emp_id, work=None, **env_over):
        work = work or self.add(dept="eng")
        c = self.k.claim("plan", emp_id, task_id=work["id"])
        out = self.k.submit(c.run["id"], self.plan_env(**env_over))
        return work, out

    def _pending_approve(self, work_id):
        return self.k.work.latest(work_id, "approve", "ready")

    def test_policy_auto_never_parks_in_awaiting_approval(self):
        work, out = self._plan_as(self.ed)
        approval = out["approval"]
        self.assertEqual(approval["status"], "done",
                         "policy_auto mints the approve stage already-decided")
        self.assertEqual(approval["decided_by"], "policy:process_autonomy")
        self.assertIsNone(self._pending_approve(work["id"]),
                          "no approve stage may sit ready — that IS awaiting_approval")
        stages = [(s["stage"], s["status"]) for s in self.k.work.stages(work["id"])]
        self.assertIn(("execute", "ready"), stages,
                      f"execute must open immediately: {stages}")

    def test_policy_auto_event_names_the_policy_not_a_person(self):
        work, out = self._plan_as(self.ed)
        row = self.k.work.get(out["approval"]["id"])
        self.assertEqual(row["decided_by"], "policy:process_autonomy")
        self.assertIn("policy_auto", row["decision_note"] or "")

    def test_unsigned_external_action_routes_to_chair(self):
        work, out = self._plan_as(self.ed, external_effects=["posted to a public list"])
        approval = out["approval"]
        self.assertEqual(approval["status"], "ready")
        self.assertEqual(approval["approver"], vocab.CHAIR)

    def test_declared_spend_routes_to_chair(self):
        work, out = self._plan_as(self.ed, spend_usd=5.0)
        approval = out["approval"]
        self.assertEqual(approval["status"], "ready")
        self.assertEqual(approval["approver"], vocab.CHAIR)

    def test_objective_write_routes_to_chair(self):
        work, out = self._plan_as(self.ed, writes=["objectives/OB-001.md"])
        approval = out["approval"]
        self.assertEqual(approval["approver"], vocab.CHAIR)

    def test_dept_governance_write_routes_to_the_hod(self):
        work, out = self._plan_as(self.ed, writes=["adrs/AD-001.md"])
        approval = out["approval"]
        self.assertEqual(approval["approver"], f"emp:{self.hod}",
                         "dept-governance work queues at the department head, not the Chair")

    def test_unfingerprintable_plan_routes_to_the_hod_live(self):
        """C-02 end to end: `writes=[]` -> `writes_fingerprint=None` -> the approve
        stage parks at the HOD, never auto-decided by the policy."""
        work, out = self._plan_as(self.ed, writes=[])
        approval = out["approval"]
        self.assertEqual(approval["status"], "ready",
                         "an unfingerprintable plan must wait for a person, not auto-approve")
        self.assertEqual(approval["approver"], f"emp:{self.hod}")
        self.assertNotEqual(approval.get("decided_by"), "policy:process_autonomy")

    def test_department_task_class_routes_to_the_ceo(self):
        work = self.add(dept="eng", task_class="department")
        _, out = self._plan_as(self.ed, work=work)
        approval = out["approval"]
        self.assertEqual(approval["approver"], f"emp:{self.ceo}",
                         "org-shape work queues at the CEO, not the Chair")



class SupervisedPresetUnchanged(KernelCase):
    """Backwards compat: no [autonomy] mode => the router returns None and the
    legacy resolve_approver chain decides exactly as before Sprint 4."""

    def test_plan_still_parks_for_a_person(self):
        work = self.add(dept="eng")
        c = self.k.claim("plan", self.hod, task_id=work["id"])
        out = self.k.submit(c.run["id"], self.plan_env())
        approval = out["approval"]
        self.assertEqual(approval["status"], "ready")
        self.assertNotEqual(approval.get("decided_by"), "policy:process_autonomy")


if __name__ == "__main__":
    unittest.main()
