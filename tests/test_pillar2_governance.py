"""Pillar 2: the autonomous governance layer — merge-audit auditor, bounded authority
demotions, policy-gated internal approvals, and approve-stage claim priority.

Zero-mock over temp `$HOLON_HOME` + work.db, same KernelCase fixture as the rest of the
suite. Each test drives the real code path the heartbeat drives.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from holon.execution import graduation, workspace
from tests.helpers import KernelCase


class GraduationItemsDecideWithoutGit(KernelCase):
    """A `kind: graduation` review has no branch to land; the verdict is the whole decision."""

    def _item(self, **cand):
        candidate = {"kind": "unit", "name": "browser", "departments": [], "reuse": 1,
                     "files": 1, "proposed": "holon/bylaws/units/browser.toml",
                     "portable": True, "blockers": [], "runs": 100, "score": 15, **cand}
        return workspace.queue_merge_audit(self.home.runtime_dir, {
            "repo": candidate["proposed"], "branch": f"graduate/{candidate['kind']}/{candidate['name']}",
            "commit": "", "work_id": None, "kind": "graduation", "candidate": candidate,
            "note": "test"})

    def test_approve_records_a_verdict_and_never_touches_git(self):
        item = self._item()
        out = workspace.decide_merge_audit(self.home.runtime_dir, item["id"], approve=True,
                                           actor="auditor:graduation", note="bar met")
        self.assertEqual(out["status"], "approved")
        self.assertEqual(out["result"]["review"], "approved")
        self.assertFalse(out["result"]["promoted"])

    def test_reject_records_a_verdict(self):
        item = self._item()
        out = workspace.decide_merge_audit(self.home.runtime_dir, item["id"], approve=False,
                                           actor="auditor:graduation", note="noise")
        self.assertEqual(out["status"], "rejected")

    def test_a_decided_item_cannot_be_decided_twice(self):
        item = self._item()
        workspace.decide_merge_audit(self.home.runtime_dir, item["id"], approve=True,
                                     actor="auditor:graduation")
        with self.assertRaises(Exception):
            workspace.decide_merge_audit(self.home.runtime_dir, item["id"], approve=False,
                                         actor="auditor:graduation")


class TheAuditorDecidesPendingGraduations(KernelCase):
    config = "[governance]\ngraduate_min_runs = 3\ngraduate_min_score = 8\n" \
             "graduate_min_reuse = 2\ngraduate_recurring_runs = 50\n"

    def _skill(self, name="release-checklist", depts=("ops", "eng")):
        for d in depts:
            s = self.home.root / "skills" / f"@{d}" / name
            s.mkdir(parents=True, exist_ok=True)
            (s / "SKILL.md").write_text(f"---\nname: {name}\n---\n\nDo the thing.\n")

    def _queue(self, cand):
        return workspace.queue_merge_audit(self.home.runtime_dir, {
            "repo": cand["proposed"], "branch": f"graduate/{cand['kind']}/{cand['name']}",
            "commit": "", "work_id": None, "kind": "graduation", "candidate": cand,
            "note": "test"})

    def _cand(self, **kw):
        base = {"kind": "skill", "name": "release-checklist", "departments": ["ops", "eng"],
                "reuse": 2, "files": 2, "proposed": "holon/skills/release-checklist",
                "portable": True, "blockers": [], "runs": 10, "score": 12}
        base.update(kw)
        return base

    def test_a_clean_cross_department_skill_is_approved_and_promoted(self):
        self._skill()
        self._queue(self._cand())
        rep = graduation.audit(self.k)
        self.assertEqual(len(rep["approved"]), 1, rep)
        self.assertEqual(len(rep["promoted"]), 1, rep)
        # the org-wide layer now resolves the skill without a department scope
        self.assertTrue((self.home.root / "skills" / "release-checklist" / "SKILL.md").is_file())
        # the department layers are untouched
        self.assertTrue((self.home.root / "skills" / "@ops" / "release-checklist" / "SKILL.md").is_file())

    def test_low_signal_noise_is_rejected(self):
        self._skill()
        self._queue(self._cand(runs=1, score=4))
        rep = graduation.audit(self.k)
        self.assertEqual(len(rep["rejected"]), 1, rep)
        self.assertIn("runs", rep["rejected"][0]["reason"])
        rows = workspace.list_merge_audits(self.home.runtime_dir)
        self.assertEqual(rows[0]["status"], "rejected")
        self.assertEqual(rows[0]["decided_by"], "auditor:graduation")

    def test_a_vanished_source_is_rejected(self):
        self._queue(self._cand())  # no skill files on disk at all
        rep = graduation.audit(self.k)
        self.assertEqual(len(rep["rejected"]), 1, rep)
        self.assertIn("no longer exists", rep["rejected"][0]["reason"])

    def test_kernel_core_proposals_are_held_for_the_chair(self):
        self._queue(self._cand(kind="script", name="ops/tidy",
                               proposed="holon/execution/scripts/tidy.py", reuse=1, runs=500))
        rep = graduation.audit(self.k)
        self.assertEqual(len(rep["held"]), 1, rep)
        self.assertIn("kernel-core", rep["held"][0]["reason"])
        rows = workspace.list_merge_audits(self.home.runtime_dir)
        self.assertEqual(rows[0]["status"], "pending", "a held item stays pending for the Chair")

    def test_a_scrub_regression_since_queueing_is_rejected(self):
        self._skill()
        # the candidate was clean at queue time; the file has since grown a scrub shape that
        # survives parametrization (a stringified Home/PosixPath repr — the pack_scrub shape)
        (self.home.root / "skills" / "@ops" / "release-checklist" / "SKILL.md").write_text(
            "---\nname: release-checklist\n---\n\nx = Home(root=PosixPath('/x'))\n")
        self._queue(self._cand())
        rep = graduation.audit(self.k)
        self.assertEqual(len(rep["rejected"]), 1, rep)
        self.assertIn("scrub", rep["rejected"][0]["reason"])

    def test_single_scope_low_recurring_is_rejected_but_proven_recurring_passes(self):
        self._skill(depts=("ops",))
        self._queue(self._cand(reuse=1, departments=["ops"], runs=10, score=12))
        rep = graduation.audit(self.k)
        self.assertEqual(len(rep["rejected"]), 1, rep)
        self.assertIn("single-scope", rep["rejected"][0]["reason"])
        # same single-scope skill, but with proven recurring stability, approves (verdict only:
        # reuse < min_reuse means no org-wide promotion)
        item2 = self._queue(self._cand(name="other-skill", reuse=1, departments=["ops"],
                                       runs=500, score=15))
        (self.home.root / "skills" / "@ops" / "other-skill").mkdir(parents=True, exist_ok=True)
        (self.home.root / "skills" / "@ops" / "other-skill" / "SKILL.md").write_text(
            "---\nname: other-skill\n---\n\nStable.\n")
        rep2 = graduation.audit(self.k)
        approved = [a for a in rep2["approved"] if "other-skill" in a["candidate"]]
        self.assertEqual(len(approved), 1, rep2)
        self.assertFalse((self.home.root / "skills" / "other-skill").exists(),
                         "a single-scope approval must not move files org-wide")

    def test_instance_home_paths_are_parametrized_before_the_scrub(self):
        # Regression guard: the auditor once scrubbed RAW bytes, so every candidate carrying
        # the instance's own paths was rejected. The verdict must run the same
        # parametrize-then-scrub pipeline `scan` does.
        self._skill()
        (self.home.root / "skills" / "@ops" / "release-checklist" / "SKILL.md").write_text(
            f"---\nname: release-checklist\n---\n\nROOT = '{self.home.root}/work'\n")
        self._queue(self._cand())
        rep = graduation.audit(self.k)
        self.assertEqual(len(rep["approved"]), 1, rep)
        self.assertEqual(rep["rejected"], [])

    def test_a_preexisting_org_wide_layer_holds_instead_of_overwriting(self):
        self._skill()
        dest = self.home.root / "skills" / "release-checklist"
        dest.mkdir(parents=True)
        (dest / "SKILL.md").write_text("---\nname: release-checklist\n---\n\nOrg version.\n")
        self._queue(self._cand())
        rep = graduation.audit(self.k)
        self.assertEqual(len(rep["held"]), 1, rep)
        self.assertIn("conflict", rep["held"][0]["reason"])
        self.assertIn("Org version", (dest / "SKILL.md").read_text())


class EarnedDemotionsExpire(KernelCase):
    def _authority(self, approver, task_class, grade, updated_at, reason):
        self.k.wconn.execute(
            "INSERT OR REPLACE INTO authority (approver, task_class, max_grade, updated_at, reason)"
            " VALUES (?,?,?,?,?)", (approver, task_class, grade, updated_at, reason))
        self.k.wconn.commit()

    def test_an_old_demoted_row_expires_and_the_wildcard_applies_again(self):
        approver = f"emp:{self.hod}"
        self._authority(approver, "*", 3, "2026-01-01T00:00:00.000000Z", "chair grant")
        self._authority(approver, "improvement", 1, "2020-01-01T00:00:00.000000Z",
                        "demoted: 2 failed verification(s), 0 audit disagreement(s)")
        before = self.k.org.authority_of(approver, "improvement")
        self.assertEqual(before, 1, "the per-class row shadows the wildcard")
        expired = self.k.org.sweep_authority(168)
        self.assertEqual(len(expired), 1, expired)
        self.assertEqual(self.k.org.authority_of(approver, "improvement"), 3,
                         "the wildcard ceiling applies again")
        # the wildcard row itself is untouched
        self.assertEqual(self.k.org.authority_of(approver, "repair"), 3)

    def test_a_fresh_demoted_row_and_a_chair_row_both_survive(self):
        approver = f"emp:{self.hod}"
        self._authority(approver, "*", 3, "2026-01-01T00:00:00.000000Z", "chair grant")
        self._authority(approver, "improvement", 1, "2999-01-01T00:00:00.000000Z",
                        "demoted: 2 failed verification(s), 0 audit disagreement(s)")
        self._authority(approver, "automation", 1, "2020-01-01T00:00:00.000000Z",
                        "the Chair set this by hand")
        expired = self.k.org.sweep_authority(168)
        self.assertEqual(expired, [], "nothing old enough, and the Chair's row is not the kernel's")
        self.assertEqual(self.k.org.authority_of(approver, "automation"), 1)

    def test_ttl_zero_is_off(self):
        approver = f"emp:{self.hod}"
        self._authority(approver, "improvement", 1, "2020-01-01T00:00:00.000000Z", "demoted: x")
        self.assertEqual(self.k.org.sweep_authority(0), [])
        self.assertEqual(self.k.org.authority_of(approver, "improvement"), 1)


class ApproveStagesClaimFirst(KernelCase):
    """The one-band claim boost: an approver's ready approval beats same-band routine work."""

    def test_an_approve_stage_claims_before_a_same_priority_other_stage(self):
        # Bo (eng head) holds approve and shape; give him a routine shape stage and an approval
        # at the same priority and confirm the approval is what a claim returns.
        work = self.k.work.add_work("routine thing", "do it", dept="eng", source="agent",
                                    requested_by="test")
        routine = self.k.work._add_stage(work, "shape", [])
        plan_work = self.k.work.add_work("plan work", "plan it", dept="eng", source="agent",
                                         requested_by="test")
        plan = self.k.work._add_stage(plan_work, "plan", [])
        self.k.work._output(plan["id"], None, "plan",
                            {"kind": "plan", "findings": "x", "steps": ["s"], "writes": [],
                             "author": None}, "plan it")
        self.k.work._set(plan["id"], "done", "planned", "kernel", outcome="plan")
        approval = self.k.work._add_stage(plan_work, "approve", [plan["id"]],
                                          approver=f"emp:{self.hod}", grade=1)
        self.k.wconn.execute("UPDATE tasks SET priority=3 WHERE id IN (?,?)",
                             (routine["id"], approval["id"]))
        self.k.wconn.commit()
        got = self.k.claim(stage=["shape", "approve"], employee_id=self.hod)
        self.assertIsNotNone(got)
        self.assertEqual(got.node["stage"], "approve", "the approval claims before the routine stage")


class PolicyGatedInternalApprovals(KernelCase):
    config = "[governance]\ninternal_approve_max_grade = 2\n" \
             "internal_approve_classes = [\"improvement\", \"incident\"]\n"

    def _improvement_approval(self, grade=1, **body_extra):
        """A ready approve row in the improvement class, plan body clean of side effects."""
        work = self.k.work.add_work("improve the thing", "make it better", dept="eng",
                                    source="agent", requested_by="test", task_class="improvement")
        plan = self.k.work._add_stage(work, "plan", [])
        self.k.work._output(plan["id"], None, "plan",
                            {"kind": "plan", "findings": "x", "steps": ["s"], "writes": [],
                             "author": "emp_x", **body_extra}, "intent")
        self.k.work._set(plan["id"], "done", "planned", "kernel", outcome="plan")
        return self.k.work._add_stage(work, "approve", [plan["id"]],
                                      approver="chair", grade=grade)

    def test_the_sweep_decides_a_routine_g2_improvement_and_names_the_policy(self):
        appr = self._improvement_approval(grade=2)
        self.k._efficiency_audit()
        row = self.k.work.get(appr["id"])
        self.assertEqual(row["status"], "done", row)
        self.assertEqual(row["decided_by"], "policy:internal_approve")

    def test_a_g3_plan_is_not_the_policys_to_decide(self):
        appr = self._improvement_approval(grade=3)
        self.k._efficiency_audit()
        self.assertEqual(self.k.work.get(appr["id"])["status"], "ready")

    def test_a_plan_carrying_an_apply_payload_is_held(self):
        appr = self._improvement_approval(grade=1, apply={"kind": "operation"})
        self.k._efficiency_audit()
        self.assertEqual(self.k.work.get(appr["id"])["status"], "ready",
                         "an apply payload is a kernel side effect — never auto-decided")

    def test_off_by_default(self):
        # KernelCase.config is per-class; this case inherits the ON config, so assert the
        # DEFAULT_CONFIG value itself is off for instances that never name the key.
        from holon.execution.kernel_lib import DEFAULT_CONFIG
        self.assertEqual(DEFAULT_CONFIG["governance"]["internal_approve_max_grade"], 0)

    def test_payload_rows_do_not_starve_a_newer_clean_row(self):
        """Old rows[:25] pre-slicing: 25 payload rows ahead of a clean row meant the clean row
        never reached the window, however clean it was. The sweep scans until it DECIDES."""
        for _ in range(25):
            self._improvement_approval(grade=1, apply={"kind": "operation"})
        clean = self._improvement_approval(grade=1)
        self.k._efficiency_audit()
        self.assertEqual(self.k.work.get(clean["id"])["status"], "done",
                         "a clean row behind held payload rows must still reach the sweep")


if __name__ == "__main__":
    unittest.main()
