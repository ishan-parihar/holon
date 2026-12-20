"""Sprint 5 Task 5.1: unified Evidence-Gated Crystallization Engine.

Proves the canonical lifecycle round-trip
(`candidate -> fixture_replay -> shadow_parity -> promoted_script_lane ->
ea_resign_pending -> rolled_back`), the draft-only EA permit re-sign request,
and that `execution.graduation` remains a working, non-duplicated concern.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from holon.planes.evolution import crystallize as cry
from holon.planes.evolution.crystallize import (
    CrystallizationPolicy,
    LIFECYCLE_STAGES,
    create_trial,
    emit_permit_resign_request,
    graduate_trial,
    lifecycle_stage,
    list_trials,
    promote_to_shadow,
    record_replay,
    record_shadow_observation,
    rollback_trial,
    verify_equivalence,
)


class CrystallizeUnifiedTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="holon-s5-cry-")
        root = self._tmp.name
        self.tmp = Path(root)
        self.db = self.tmp / "holding.db"
        self.repo = self.tmp / "demo-venture"
        (self.repo / "scripts").mkdir(parents=True)
        (self.repo / "scripts" / "score.py").write_text(
            "import json, sys\n"
            "d = json.load(sys.stdin)\n"
            "print(json.dumps({'ok': d['x'] * 2}, sort_keys=True))\n",
            encoding="utf-8",
        )
        self.spec = self.repo / "process.toml"
        self.spec.write_text('id = "PR-009"\nlane = "agent"\n', encoding="utf-8")
        self.golden = [
            {"input": {"x": i}, "expected": {"ok": i * 2}} for i in range(1, 6)
        ]
        self.pol = CrystallizationPolicy(shadow_min_runs=3, shadow_min_agreement=1.0)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _drive_to_shadow(self):
        rep = verify_equivalence(self.repo, "scripts/score.py", self.golden)
        self.assertTrue(rep.passed)
        trial = create_trial(self.db, repo="demo-venture", process_id="PR-009",
                             script_path="scripts/score.py")
        self.assertEqual(lifecycle_stage(trial), "candidate")
        rec = record_replay(self.db, trial["id"], rep, policy=self.pol)
        self.assertEqual(rec["status"], "replayed")
        self.assertEqual(lifecycle_stage(rec), "fixture_replay")
        sh = promote_to_shadow(self.db, trial["id"], policy=self.pol)
        self.assertEqual(sh["status"], "shadow")
        self.assertEqual(lifecycle_stage(sh), "shadow_parity")
        for _ in range(3):
            record_shadow_observation(self.db, trial["id"], agreed=True)
        return trial["id"]

    def test_full_round_trip_and_rollback(self) -> None:
        tid = self._drive_to_shadow()
        grad = graduate_trial(self.db, tid, self.spec, actor_altitude="hod", policy=self.pol)
        self.assertEqual(grad["status"], "graduated")
        self.assertEqual(lifecycle_stage(grad), "promoted_script_lane")
        self.assertIn('lane = "script"', self.spec.read_text())
        self.assertIn('fallback_lane = "agent"', self.spec.read_text())

        # SLO/parity regression -> automatic rollback to agent lane.
        rb = rollback_trial(self.db, tid, self.spec, reason="shadow disagreement spike")
        self.assertEqual(rb["status"], "rolled_back")
        self.assertEqual(lifecycle_stage(rb), "rolled_back")
        spec_text = self.spec.read_text()
        self.assertIn('lane = "agent"', spec_text)
        self.assertNotIn("fallback_lane", spec_text)

    def test_external_action_emits_draft_resign_never_signed(self) -> None:
        tid = self._drive_to_shadow()
        resign = emit_permit_resign_request(
            self.repo, clause_id="EA-RESIGN-1", entry_path="scripts/score.py",
            channel="script-lane", processes=["PR-009"],
        )
        self.assertTrue(resign["created"])
        self.assertEqual(resign["status"], "draft")
        self.assertFalse(resign["signed"])
        self.assertEqual(resign["max_spend_usd"], 0.0)

        # The clause on disk is draft/unsigned/$0 — idempotent replay is a no-op.
        contract = (self.repo / "external_actions.contract.toml").read_text()
        self.assertIn('status = "draft"', contract)
        self.assertNotIn("signature", contract)
        again = emit_permit_resign_request(
            self.repo, clause_id="EA-RESIGN-1", entry_path="scripts/score.py",
        )
        self.assertFalse(again["created"])

        grad = graduate_trial(
            self.db, tid, self.spec, actor_altitude="hod",
            has_external_action_clause=True,
            external_action_clause_id="EA-RESIGN-1",
            policy=self.pol, resign_request=resign,
        )
        self.assertEqual(grad["status"], "graduated")
        self.assertTrue(grad["requires_permit_resign"])
        self.assertEqual(grad["resign_request"]["status"], "draft")
        # Canonical stage for a graduated external-action trial is ea_resign_pending.
        self.assertEqual(lifecycle_stage(grad), "ea_resign_pending")

    def test_lifecycle_stage_covers_all_statuses(self) -> None:
        self.assertEqual(len(LIFECYCLE_STAGES), 6)
        for status, stage in (
            ("detected", "candidate"), ("drafted", "candidate"),
            ("replayed", "fixture_replay"), ("shadow", "shadow_parity"),
            ("graduated", "promoted_script_lane"),
            ("ea_resign_pending", "ea_resign_pending"),
            ("rejected", "rolled_back"), ("rolled_back", "rolled_back"),
        ):
            self.assertEqual(lifecycle_stage({"status": status}), stage, status)
        self.assertEqual(
            lifecycle_stage({"status": "graduated", "requires_permit_resign": True}),
            "ea_resign_pending",
        )

    def test_graduation_module_is_capability_not_trial_engine(self) -> None:
        """`execution.graduation` keeps its merge-audit API; no trial duplication."""
        from holon.execution import graduation
        for fn in ("scan", "telemetry", "queue", "sweep", "audit"):
            self.assertTrue(callable(getattr(graduation, fn)), fn)
        # It must not grow crystallization trial functions.
        for absent in ("create_trial", "verify_equivalence", "graduate_trial"):
            self.assertFalse(hasattr(graduation, absent), absent)


if __name__ == "__main__":
    unittest.main()
