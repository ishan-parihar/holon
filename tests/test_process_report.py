"""Sprint 3 Task 3.3/3.4 — ProcessReport: honest N/A on zero runs, telemetry math,
lane distribution, mode drift, JSON/MD persistence under var/reports/."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from holon.execution import process_report as pr
from holon.graph import loader
from holon.graph.models import ProcessTelemetry
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


_PR = """---
id: PR-001
kind: process
state: active
title: Weekly OSS scan
mode: deterministic
entrypoint: scripts/scan.py
objective_ids:
  - OB-001
telemetry_schema: process/v1
report_path: var/reports/pr-001.json
---
Body.
"""

_OB = """---
id: OB-001
kind: objective
state: active
title: Grow OSS contributions
metric: merged_prs
baseline: 0
target: 10
unit: prs
deadline: 2026-03-31
evidence_source: var/reports/oss.json
assumptions:
  - Weekly scans surface mergeable work
failure_modes:
  - Scanner rots
anti_goals: []
kill_criteria:
  - Zero merges in 8 weeks
bound_processes:
  - PR-001
board_approval_ref: board:2026-01-05
---
Body.
"""


def _home(tmp: Path) -> Path:
    init_workspace(tmp, init_git=False)
    scaffold_venture(tmp, "oss-growth", init_git=False)
    v = tmp / "ventures" / "oss-growth"
    _w(v / "genome.toml", '[genome]\nschema_version = 3\nmodules = ["core", "objective", "dept"]\n')
    _w(v / "objectives" / "OB-001.md", _OB)
    _w(v / "processes" / "PR-001.md", _PR)
    _w(v / "scripts" / "scan.py", "print('scan')\n")
    return tmp


class ProcessReportHonest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))
        self.graph = loader.load_workspace_graph(self.home)

    def tearDown(self):
        self._td.cleanup()

    def test_zero_runs_reports_na_not_fake(self):
        rep = pr.collect_process_report(self.graph, "PR-001", scope="venture:oss-growth")
        d = rep.to_dict()
        self.assertEqual(d["run_count"], 0)
        self.assertIsNone(d["success_rate"])
        self.assertIsNone(d["avg_duration_s"])
        self.assertIsNone(d["deterministic_ratio"])
        self.assertEqual(d["last_run_at"], "N/A")
        self.assertTrue(any("run_count = 0" in n for n in d["notes"]))

    def test_populated_telemetry_math(self):
        tel = [ProcessTelemetry(process_qid="PR-001", runs=20, pass_rate=0.95,
                                avg_tokens_in=8000.0, avg_cost=0.01)]
        stats = {"PR-001": {
            "runs": 20, "lane_distribution": {"deterministic": 18, "agent": 2},
            "success_rate": 0.9, "failure_classes": ["timeout"],
            "avg_duration_s": 12.5, "avg_tokens": 8000, "last_run_at": "2026-12-20T00:00:00Z",
            "attainment_delta": 0.4,
        }}
        rep = pr.collect_process_report(
            self.graph, "PR-001", scope="venture:oss-growth",
            telemetry=tel, run_stats=stats)
        d = rep.to_dict()
        self.assertEqual(d["run_count"], 20)
        self.assertEqual(d["success_rate"], 0.9)
        self.assertEqual(d["lane_distribution"], {"deterministic": 18, "agent": 2})
        self.assertAlmostEqual(d["deterministic_ratio"], 0.9)
        self.assertEqual(d["failure_classes"], ["timeout"])
        self.assertEqual(d["avg_duration_s"], 12.5)
        self.assertEqual(d["attainment_delta"], 0.4)
        self.assertIsNotNone(d["crystallization_score"])

    def test_mode_drift_note(self):
        stats = {"PR-001": {"runs": 5, "lane": "agent"}}
        rep = pr.collect_process_report(
            self.graph, "PR-001", scope="venture:oss-growth", run_stats=stats)
        self.assertTrue(any("mode drift" in n for n in rep.notes))
        self.assertEqual(rep.mode_observed, "agent")

    def test_objective_ids_and_guard_status(self):
        rep = pr.collect_process_report(self.graph, "PR-001", scope="venture:oss-growth")
        self.assertTrue(any("OB-001" in o for o in rep.objective_ids))
        self.assertEqual(rep.mode_declared, "deterministic")

    def test_missing_process_honest_note(self):
        rep = pr.collect_process_report(self.graph, "PR-999", scope="venture:oss-growth")
        self.assertTrue(any("not found" in n for n in rep.notes))
        self.assertEqual(rep.run_count, 0)

    def test_write_report_persists_json_and_md(self):
        rep = pr.collect_process_report(self.graph, "PR-001", scope="venture:oss-growth")
        jp, mp = pr.write_report(self.home, rep)
        self.assertTrue(jp.is_file() and mp.is_file())
        self.assertIn("var/reports/processes", str(jp))
        data = json.loads(jp.read_text())
        self.assertEqual(data["process_id"], rep.process_id)
        self.assertIn("Process Report", mp.read_text())
        # Reports live under var/, never inside the venture repo.
        self.assertFalse(str(jp).startswith(str(self.home / "ventures")))


class DeptReport(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))
        self.graph = loader.load_workspace_graph(self.home)

    def tearDown(self):
        self._td.cleanup()

    def test_dept_report_rollup(self):
        from holon.graph import validator
        gap = validator.validate_workspace(self.graph)
        data = pr.build_dept_report(self.graph, "venture:oss-growth",
                                    ns="venture:oss-growth", report=gap)
        self.assertEqual(data["process_count"], 1)
        self.assertEqual(data["with_runs"], 0)
        self.assertIn("qa", data)
        self.assertTrue(data["qa"].get("summary"))


if __name__ == "__main__":
    unittest.main()
