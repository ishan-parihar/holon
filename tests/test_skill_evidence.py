"""OPEN-3 / F7: skills and stage briefs have an evidence->revision loop.

The sibling of the playbook loop (`tests/test_playbooks.py`). The chain these tests walk,
with no mock of the seam:

    brief compile (briefs.build resolves the skill set)
      -> _record_skills persists run_skills rows
      -> runs accumulate telemetry keyed by skill
      -> skill_evidence(name, dept) computes real evidence from those rows
      -> `holon skill evidence <name>` renders it
      -> _skill_refinements opens a skill-refinement task when thresholds trip

A guard nothing runs is the same defect class as a test that asserts nothing: each step is
asserted on the real artifact the previous step produced.
"""

import io
from contextlib import redirect_stdout

from holon import cli
from tests.test_lanes import LaneCase


class SkillEvidence(LaneCase):
    def setUp(self):
        super().setUp()
        self.fake.choose(lane="fast", external=0.02)

    def _run_execute(self, verify=None):
        """One full-pipeline execute run; the brief compile is where skills get recorded."""
        w = self.add(risk="low", task_class="c", dept="eng")
        self.plan_and_approve(w, planner=self.hod, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1, task_id=w["id"])
        out = self.k.submit(c.run["id"], self.exec_env())
        if verify:
            self.k.verify(w["id"], verify, "verifier says the brief's guidance was wrong")
        return w, out

    # ── 1. compile persists the resolved skill set ───────────────────────────────────
    def test_brief_compile_persists_the_resolved_skills_on_the_run(self):
        w, out = self._run_execute()
        run_id = out["run"]["id"]
        rows = self.k.wconn.execute(
            "SELECT skill, dept FROM run_skills WHERE run_id=? ORDER BY skill", (run_id,)).fetchall()
        self.assertTrue(rows, "a run that compiled a brief recorded no skills")
        skills = {r[0] for r in rows}
        # the stage's own role skill is always among what a run loads
        self.assertIn("holon-executor", skills, skills)
        # the brief.json and the rows agree -- one artifact, two readers
        import json
        brief = json.loads((self.home.run_dir(run_id) / "brief.json").read_text())
        self.assertEqual(set(brief["resolved_skills"]), skills)

    # ── 2. runs accumulate telemetry keyed by skill ──────────────────────────────────
    def test_runs_accumulate_under_the_skill_they_loaded(self):
        for _ in range(2):
            self._run_execute()
        ev = self.k.skill_evidence("holon-executor", "eng")
        self.assertGreaterEqual(ev["runs"], 2, ev)
        self.assertEqual(ev["done"], ev["runs"], "fast-lane runs succeed")

    # ── 3. skill_evidence computes real evidence (verify failures) ───────────────────
    def test_skill_evidence_counts_a_verify_failure_on_a_loaded_skill(self):
        self._run_execute(verify="fail")
        ev = self.k.skill_evidence("holon-executor", "eng")
        self.assertGreaterEqual(ev["runs"], 1, ev)
        self.assertEqual(len(ev["verify_fails"]), 1, ev)
        self.assertIn("the brief's guidance was wrong", ev["verify_fails"][0]["note"], ev)

    # ── 4. `holon skill evidence` renders cleanly ────────────────────────────────────
    def test_the_skill_evidence_command_renders_the_computed_evidence(self):
        self._run_execute(verify="fail")
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--home", str(self.home.root), "skill", "evidence", "holon-executor", "--dept", "eng"])
        text = buf.getvalue()
        self.assertIn("holon-executor", text, text)
        self.assertIn("verify fail", text, text)

    def test_the_skill_evidence_command_says_no_evidence_not_a_clean_bill(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--home", str(self.home.root), "skill", "evidence", "holon-nobody-loaded-this", "--dept", "eng"])
        self.assertIn("no run", buf.getvalue().lower(), buf.getvalue())

    # ── 5. refinement triggers when thresholds trip ──────────────────────────────────
    def test_enough_verify_failures_open_a_skill_refinement(self):
        # the configured bar is refine_after_failures (default 3); one failure is below it
        self._run_execute(verify="fail")
        out = [t for t in self.k.triggers() if t.get("skill")]
        self.assertEqual(out, [], "one failure is below the refinement bar")
        # trip the bar
        self._run_execute(verify="fail")
        self._run_execute(verify="fail")
        out = [t for t in self.k.triggers() if t.get("skill")]
        skills = [o["skill"] for o in out]
        self.assertIn("holon-executor", skills, skills)
        ref = self.k.work.get(next(o["refinement"] for o in out if o["skill"] == "holon-executor"))
        self.assertEqual(ref["task_class"], "skill-refinement")
        self.assertIn("failed verification", ref["intent"])
        # a second pass opens no duplicate refinement for a skill already being refined
        self._run_execute(verify="fail")
        again = [t for t in self.k.triggers() if t.get("skill")]
        self.assertEqual(again, [], "a skill with an open refinement gets no second one")


if __name__ == "__main__":
    import unittest
    unittest.main()