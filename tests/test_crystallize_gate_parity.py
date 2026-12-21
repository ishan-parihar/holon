"""B.5 / C-12 — `cap graduate`'s autonomous auditor may not approve an executable
candidate (script, automation) past the crystallization engine's replay-equivalence
and shadow-parity gates without either a graduated trial on record or an explicit,
audit-logged force_override_reason."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.helpers import KernelCase  # noqa: E402

from holon.execution import graduation, workspace  # noqa: E402
from holon.planes.evolution import crystallize  # noqa: E402


def _cand(kind="script", name="eng/regrade", **kw):
    c = {"kind": kind, "name": name, "departments": ["eng"], "reuse": 2, "files": 1,
         "proposed": f"holon/departments/eng/scripts/{name.split('/')[-1]}.py",
         "portable": True, "blockers": [], "parametrized": 0,
         "runs": 5, "score": 10.0}
    c.update(kw)
    return c


class TheGateIsReal(KernelCase):
    def _queue(self, cand, **item_kw):
        info = {"repo": cand["proposed"], "branch": f"graduate/{cand['kind']}/{cand['name']}",
                "commit": "", "work_id": None, "kind": "graduation",
                "candidate": cand, "note": "test"}
        info.update(item_kw)
        return workspace.queue_merge_audit(self.k.home.runtime_dir, info)

    def _script_source(self):
        p = self.k.home.root / "departments" / "eng" / "scripts" / "regrade.py"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("print('regrade')\n")

    def test_a_script_candidate_with_no_trial_is_held_not_approved(self):
        self._script_source()
        item = self._queue(_cand())
        rep = graduation.audit(self.k)
        self.assertEqual(rep["approved"], [])
        self.assertEqual(len(rep["held"]), 1)
        self.assertIn("no crystallization trial", rep["held"][0]["reason"])
        row = workspace.list_merge_audits(self.k.home.runtime_dir)[0]
        self.assertEqual(row["status"], "pending")

    def test_a_graduated_trial_passes_the_gate(self):
        self._script_source()
        db = crystallize.default_crystallize_db_path(self.k.home.root)
        crystallize.create_trial(db, repo="eng", process_id="PR-1",
                                script_path="scripts/regrade.py", status="graduated")
        item = self._queue(_cand())
        rep = graduation.audit(self.k)
        self.assertEqual(len(rep["approved"]), 1, rep)
        row = workspace.list_merge_audits(self.k.home.runtime_dir)[0]
        self.assertEqual(row["status"], "approved")
        self.assertIn("crystallize trial", row["note"])

    def test_a_shadow_trial_has_not_passed_parity_so_it_holds(self):
        self._script_source()
        db = crystallize.default_crystallize_db_path(self.k.home.root)
        crystallize.create_trial(db, repo="eng", process_id="PR-1",
                                script_path="scripts/regrade.py", status="shadow")
        item = self._queue(_cand())
        rep = graduation.audit(self.k)
        self.assertEqual(rep["approved"], [])
        self.assertEqual(len(rep["held"]), 1)
        self.assertIn("none graduated", rep["held"][0]["reason"])

    def test_another_processs_trial_does_not_cover_this_candidate(self):
        self._script_source()
        db = crystallize.default_crystallize_db_path(self.k.home.root)
        crystallize.create_trial(db, repo="eng", process_id="PR-9",
                                script_path="scripts/other.py", status="graduated")
        item = self._queue(_cand())
        rep = graduation.audit(self.k)
        self.assertEqual(rep["approved"], [])
        self.assertEqual(len(rep["held"]), 1)

    def test_force_override_reason_approves_and_is_audited(self):
        self._script_source()
        item = self._queue(_cand(), force_override_reason="Chair: proven equivalent by hand audit 2026-12-20")
        rep = graduation.audit(self.k)
        self.assertEqual(len(rep["approved"]), 1, rep)
        row = workspace.list_merge_audits(self.k.home.runtime_dir)[0]
        self.assertEqual(row["status"], "approved")
        self.assertIn("force_override_reason", row["note"])
        ev = self.k.wconn.execute(
            "SELECT * FROM events WHERE entity='merge_audit' AND entity_id=?",
            (item["id"],)).fetchall()
        self.assertTrue(ev, "the override must land on the hash-chained record")
        self.assertTrue(any("force_override_reason" in (e["note"] or "") for e in ev))

    def test_a_skill_candidate_is_exempt(self):
        for dept in ("eng", "ops"):
            d = self.k.home.root / "skills" / f"@{dept}" / "triage" 
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text("---\nname: triage\n---\n# Triage\n")
        item = self._queue(_cand(kind="skill", name="triage",
                                 proposed="skills/triage",
                                 reuse=2))
        rep = graduation.audit(self.k)
        self.assertEqual(len(rep["approved"]), 1, rep)

    def test_an_unreadable_trial_store_fails_closed(self):
        self._script_source()
        # A directory where the db file should be: list_trials(readonly) answers
        # [] rather than raising, which must read as "no evidence", not "passed".
        db = crystallize.default_crystallize_db_path(self.k.home.root)
        db.parent.mkdir(parents=True, exist_ok=True)
        db.mkdir(exist_ok=True)
        item = self._queue(_cand())
        rep = graduation.audit(self.k)
        self.assertEqual(rep["approved"], [])
        self.assertEqual(len(rep["held"]), 1)
        self.assertIn("no crystallization trial", rep["held"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
