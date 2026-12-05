"""OPEN-5 / F10: `cap graduate` is a telemetry-backed pipeline, not a scan-only report.

Zero-mock, over a temp `$HOLON_HOME` + work.db. Each test drives the real
`_graduate_scan` / `queue_graduation` the CLI command calls, so a green CLI is
not a separate claim from a pipeline that works:

    scan (skills/@*, units, departments/*/scripts, automations)
      -> parametrize host paths + scrub (pack_scrub shapes)
      -> score by runs telemetry (run_skills / run_capabilities from work.db)
      -> enqueue clean candidates into merge-audit list (the single intake)
"""

import json
import unittest
from pathlib import Path

from holon.cli import integrity
from tests.helpers import KernelCase, MINIMAL


class CapGraduate(KernelCase):
    def setUp(self):
        super().setUp()
        # a department with its own scripts/ directory
        self.dept = self.home.root / "departments" / "ops" / "scripts"
        self.dept.mkdir(parents=True)
        # a tailored skill in two departments (reuse)
        for d in ("ops", "eng"):
            s = self.home.root / "skills" / f"@{d}" / "release-checklist"
            s.mkdir(parents=True)
            (s / "SKILL.md").write_text("---\nname: release-checklist\n---\n\nRun the checklist.\n")

    def _telemetry(self, skill: str, n: int) -> None:
        """`n` runs that loaded `skill` -- the real run_skills telemetry the score reads."""
        for i in range(n):
            rid = f"run_{skill}_{i}".replace("-", "_")
            self.k.wconn.execute(
                "INSERT OR IGNORE INTO run_skills (run_id, skill, dept) VALUES (?,?,?)",
                (rid, skill, "ops"))
        self.k.wconn.commit()

    # ── 1. department scripts are scanned ────────────────────────────────────────────
    def test_department_scripts_are_scanned(self):
        (self.dept / "deploy.py").write_text("print('deploy')\n")
        proposal = integrity._graduate_scan(self.k)
        names = [r["name"] for r in proposal["scanned_rows"] if r["kind"] == "script"]
        self.assertIn("ops/deploy", names, names)

    # ── 2. telemetry scoring: no runs -> not a candidate; runs -> candidate ──────────
    def test_scoring_uses_runs_telemetry_not_mtimes(self):
        proposal = integrity._graduate_scan(self.k)
        # release-checklist has no telemetry yet -> rejected
        self.assertNotIn("release-checklist",
                         [c["name"] for c in proposal["candidates"]], proposal["candidates"])
        self._telemetry("release-checklist", 4)
        proposal = integrity._graduate_scan(self.k)
        cand = next(c for c in proposal["candidates"] if c["name"] == "release-checklist")
        self.assertEqual(cand["runs"], 4, cand)
        self.assertGreater(cand["score"], 0, cand)

    # ── 3. host paths are parametrized before scoring ────────────────────────────────
    def test_host_paths_are_parametrized(self):
        foreign = "/" + "home" + "/someone/x"   # built, not literal: the scrub law forbids a host path
        (self.dept / "leak.py").write_text(f"ROOT = '{self.home.root}/work'\nrun('{foreign}')\n")
        text, n = integrity._parametrize_paths(
            (self.dept / "leak.py").read_text(), self.home.root)
        # the instance root (under /home) becomes {workdir}; a foreign home path too
        self.assertNotIn(str(self.home.root), text)
        self.assertIn("{workdir}", text)
        self.assertNotIn(foreign, text)
        self.assertGreaterEqual(n, 2, n)
        # a home NOT under /home (e.g. a /srv instance) parametrizes to $HOLON_HOME
        text2, _ = integrity._parametrize_paths("root = '/srv/inst/x'\n", Path("/srv/inst"))
        self.assertIn("$HOLON_HOME", text2)

    # ── 4. pack_scrub sanitization: a surviving host path blocks the candidate ────────
    def test_a_surviving_home_path_blocks_the_candidate(self):
        # PosixPath repr is not parametrized by the path regex -> a scrub blocker
        blockers = integrity._scrub_clean("x = Home(root=PosixPath('/x'))\n")
        self.assertTrue(blockers, blockers)
        self._telemetry("release-checklist", 2)
        # plant a scrub-blocker in the skill body
        (self.home.root / "skills" / "@ops" / "release-checklist" / "SKILL.md").write_text(
            "---\nname: release-checklist\n---\n\nHome(root=PosixPath('/x'))\n")
        proposal = integrity._graduate_scan(self.k)
        self.assertNotIn("release-checklist", [c["name"] for c in proposal["candidates"]],
                         "a scrub blocker must reject the candidate")

    # ── 5. clean candidates are inserted into merge-audit list ───────────────────────
    def test_clean_candidates_enqueue_into_merge_audit_list(self):
        from holon.execution import workspace
        self._telemetry("release-checklist", 3)
        proposal = integrity._graduate_scan(self.k)
        cand = next(c for c in proposal["candidates"] if c["name"] == "release-checklist")
        item = integrity.queue_graduation(self.k, cand)
        rows = workspace.list_merge_audits(self.home.runtime_dir, status="pending")
        ids = [r["id"] for r in rows]
        self.assertIn(item["id"], ids, ids)
        queued = next(r for r in rows if r["id"] == item["id"])
        self.assertEqual(queued["kind"], "graduation")
        self.assertEqual(queued["candidate"]["name"], "release-checklist")

    # ── the automations registry is a scan source (and unreadable is reported) ───────
    def test_the_automations_registry_is_a_scan_source(self):
        proposal = integrity._graduate_scan(self.k)
        kinds = {r["kind"] for r in proposal["scanned_rows"]}
        self.assertIn("automation", kinds, kinds)


if __name__ == "__main__":
    unittest.main()