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


class LoadRunStats(unittest.TestCase):
    """`load_run_stats` reads a shard's runs ledger into the run_stats shape the
    reports/validator consume — the wiring Sprint 5's first live run proved was
    missing (every process reported run_count=0/N-A forever)."""

    def _conn(self):
        import sqlite3
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
        CREATE TABLE runs (id TEXT, task_id TEXT, status TEXT, duration_s REAL,
                           tokens_in INTEGER, tokens_out INTEGER, ended_at TEXT,
                           failure_class TEXT);
        CREATE TABLE tasks (id TEXT, root_id TEXT, stage TEXT, lane TEXT,
                            project_ref TEXT);
        CREATE TABLE outputs (task_id TEXT, kind TEXT, body TEXT,
                              superseded INTEGER, created_at TEXT);
        """)
        return conn

    def test_script_lane_run_maps_to_deterministic(self):
        conn = self._conn()
        conn.execute("INSERT INTO tasks VALUES ('w1','w1',NULL,'script','PR-001')")
        conn.execute("INSERT INTO tasks VALUES ('s1','w1','execute','script','PR-001')")
        conn.execute("INSERT INTO runs VALUES ('r1','s1','succeeded',0.06,0,0,"
                     "'2026-12-20T15:36:54Z',NULL)")
        stats = pr.load_run_stats(conn)
        self.assertIn("PR-001", stats)
        s = stats["PR-001"]
        self.assertEqual(s["runs"], 1)
        self.assertEqual(s["success_rate"], 1.0)
        self.assertEqual(s["lane"], "deterministic")
        self.assertEqual(s["lane_distribution"], {"deterministic": 1})
        self.assertEqual(s["deterministic_runs"], 1)
        self.assertEqual(s["last_run_at"], "2026-12-20T15:36:54Z")
        conn.close()

    def test_agentic_lane_maps_to_agentic_and_failures_collect(self):
        conn = self._conn()
        conn.execute("INSERT INTO tasks VALUES ('w2','w2',NULL,'full','PR-001')")
        conn.execute("INSERT INTO tasks VALUES ('s2','w2','execute','full','PR-001')")
        conn.execute("INSERT INTO runs VALUES ('r2','s2','failed',3.5,100,50,"
                     "'2026-12-20T16:00:00Z','timeout')")
        conn.execute("INSERT INTO tasks VALUES ('p2','w2','plan','full',NULL)")
        conn.execute("INSERT INTO outputs VALUES ('p2','plan',?,0,'2026-12-20T15:59:00Z')",
                     ('{"process_id": "PR-009"}',))
        stats = pr.load_run_stats(conn)
        self.assertIn("PR-009", stats)  # plan-body process_id wins over project_ref
        self.assertNotIn("PR-001", stats)
        s = stats["PR-009"]
        self.assertEqual(s["lane"], "agentic")
        self.assertEqual(s["failure_classes"], ["timeout"])
        self.assertEqual(s["avg_tokens"], 150.0)
        conn.close()

    def test_unlinked_and_empty_ledger_are_honest(self):
        conn = self._conn()
        self.assertEqual(pr.load_run_stats(conn), {})
        conn.execute("INSERT INTO tasks VALUES ('w3','w3',NULL,'script',NULL)")
        conn.execute("INSERT INTO tasks VALUES ('s3','w3','execute','script',NULL)")
        conn.execute("INSERT INTO runs VALUES ('r3','s3','succeeded',1.0,0,0,"
                     "'2026-12-20T17:00:00Z',NULL)")
        self.assertEqual(pr.load_run_stats(conn), {})  # no process binding -> dropped
        conn.close()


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
