"""Sprint 8 Task 8.1 — metric parity across every surface.

Live defect: `holon brief` reported `oss-growth PR-003 runs=5 success=80%
det=20% drift=1` while `GET /api/v1/deck` reported `total_runs=5,
success_rate=1.0, deterministic_ratio=0.2, mode_drift_count=0`.

Root causes fixed in `fad5c18`+s8:
- deck success_rate divided by `succeeded+failed+timeout`, silently dropping
  `abandoned`/`running` rows → flattering 1.0 instead of 4/5 = 0.8.
- deck deterministic_ratio counted raw lane strings (`script`/`deterministic`)
  instead of the canonical `_LANE_TO_MODE` mapping.
- deck mode_drift queried `runs.project_ref` — a column that does not exist —
  so `_rows` swallowed the error and drift was always 0.

Every surface now aggregates through `process_report.load_run_stats` +
`run_rollup` + `drifted_processes`, so the numbers agree by construction.
"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from holon.core.paths import Home
from holon.core.topology import TopologyPaths
from holon.execution import process_report as pr
from holon.execution.service import Kernel
from holon.graph import loader, validator
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture

from adapters.web.api import projections
from adapters.web.api import proj_topology


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


_OB = """---
id: OB-001
kind: objective
state: "draft"
title: Grow OSS contributions
metric: merged_prs
baseline: 0
target: 10
unit: prs
deadline: 2026-03-31
assumptions:
  - Weekly scans surface mergeable work
failure_modes:
  - Scanner rots
anti_goals: []
kill_criteria:
  - Zero merges in 8 weeks
board_approval_ref: ""
---
Body.
"""

_PR = """---
id: PR-001
kind: process
state: active
title: Weekly OSS scan
mode: deterministic
entrypoint: scripts/scan.py
telemetry_schema: process/v1
report_path: var/reports/pr-001.json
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
    tp = TopologyPaths(tmp)
    k = Kernel(Home(tmp), actor="test", work_db_path=tp.venture_db("oss-growth"),
               shard_id="venture:oss-growth")
    k.close()
    _seed_runs(tp.venture_db("oss-growth"))
    return tmp


def _seed_runs(db: Path) -> None:
    """Mirror the live oss-growth ledger: 5 runs on PR-001 — 4 agentic
    (`full` lane: 3 succeeded + 1 abandoned) and 1 deterministic (`script`,
    succeeded). Canonical truth: runs=5, success=0.8, det=0.2, drift=1."""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    rows = [
        # (task_id, lane, status)
        ("tsk_a1", "full", "succeeded"),
        ("tsk_a2", "full", "succeeded"),
        ("tsk_a3", "full", "succeeded"),
        ("tsk_a4", "full", "abandoned"),
        ("tsk_d1", "script", "succeeded"),
    ]
    for tid, lane, status in rows:
        conn.execute(
            "INSERT OR IGNORE INTO tasks(id, root_id, title, intent, source,"
            " status, task_class, project_ref, lane, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (tid, tid, "scan work", "scan", "chair", "done", "work",
             "PR-001", lane, "2026-01-02T00:00:00Z", "2026-01-02T00:00:00Z"))
        conn.execute(
            "INSERT INTO runs(id, task_id, kind, status, started_at, ended_at,"
            " duration_s, exit_code) VALUES (?,?,?,?,?,?,?,?)",
            (f"run_{tid}", tid, "exec", status,
             "2026-01-02T00:00:01Z", "2026-01-02T00:00:02Z", 1.0, 0))
    conn.commit()
    conn.close()


class MetricParity(unittest.TestCase):
    EXPECTED = {"total_runs": 5, "succeeded": 4, "success_rate": 0.8,
                "deterministic_runs": 1, "deterministic_ratio": 0.2}

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))
        self.graph = loader.load_workspace_graph(self.home)
        self.gap = validator.validate_workspace(self.graph)
        self.db = TopologyPaths(self.home).venture_db("oss-growth")
        projections.clear_cache()

    def tearDown(self):
        projections.clear_cache()
        self._td.cleanup()

    def _conn(self):
        conn = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def test_load_run_stats_and_rollup(self):
        conn = self._conn()
        try:
            stats = pr.load_run_stats(conn)
            roll = pr.run_rollup(stats)
        finally:
            conn.close()
        self.assertEqual(set(stats), {"PR-001"})
        s = stats["PR-001"]
        self.assertEqual(s["runs"], 5)
        self.assertEqual(s["succeeded"], 4)
        self.assertEqual(s["success_rate"], 0.8)
        self.assertEqual(s["deterministic_runs"], 1)
        self.assertEqual(s["lane"], "agentic")  # dominant lane wins
        for k, v in self.EXPECTED.items():
            self.assertEqual(roll[k], v, k)

    def test_process_report_matches_rollup(self):
        conn = self._conn()
        try:
            stats = pr.load_run_stats(conn)
        finally:
            conn.close()
        rep = pr.collect_process_report(
            self.graph, "PR-001", scope="venture:oss-growth", run_stats=stats)
        d = rep.to_dict()
        self.assertEqual(d["run_count"], self.EXPECTED["total_runs"])
        self.assertEqual(d["success_rate"], self.EXPECTED["success_rate"])
        self.assertEqual(d["deterministic_ratio"],
                         self.EXPECTED["deterministic_ratio"])
        self.assertTrue(any("mode drift" in n for n in d["notes"]))

    def test_dept_report_mode_drift(self):
        conn = self._conn()
        try:
            stats = pr.load_run_stats(conn)
        finally:
            conn.close()
        data = pr.build_dept_report(
            self.graph, "venture:oss-growth", ns="venture:oss-growth",
            run_stats=stats, report=self.gap)
        self.assertEqual(len(data["mode_drift"]), 1)
        self.assertIn("PR-001", data["mode_drift"][0])
        # drifted_processes is the same rule the web KPI now counts.
        self.assertEqual(pr.drifted_processes(
            self.graph, stats, ns="venture:oss-growth"),
            [n.qid for n in self.graph.entities.values()
             if n.kind == "process"])

    def test_web_deck_kpis_match(self):
        kpis = projections.estate_kpis(self.home)
        self.assertEqual(kpis["total_runs"], self.EXPECTED["total_runs"])
        self.assertEqual(kpis["success_rate"], self.EXPECTED["success_rate"])
        self.assertEqual(kpis["deterministic_ratio"],
                         self.EXPECTED["deterministic_ratio"])
        self.assertEqual(kpis["mode_drift_count"], 1)

    def test_web_topology_row_and_scope_match(self):
        graph, _ = projections.graph_report(self.home)
        row = proj_topology._shard_stats_for(self.home, "venture:oss-growth",
                                           graph=graph)
        self.assertEqual(row["runs"], self.EXPECTED["total_runs"])
        self.assertEqual(row["success_rate"], self.EXPECTED["success_rate"])
        self.assertEqual(row["deterministic_ratio"],
                         self.EXPECTED["deterministic_ratio"])
        self.assertEqual(row["mode_drift"], 1)
        # Full topology() row carries the same shard stats.
        topo = projections.topology(self.home)
        venture = [r for r in topo["repos"] if r["scope"] == "venture:oss-growth"]
        self.assertEqual(len(venture), 1)
        self.assertEqual(venture[0]["shard"]["runs"], self.EXPECTED["total_runs"])
        self.assertEqual(venture[0]["shard"]["success_rate"],
                         self.EXPECTED["success_rate"])
        self.assertEqual(venture[0]["shard"]["mode_drift"], 1)

    def test_scope_rollup_for_scope_helper(self):
        roll = pr.run_rollup_for_scope(self.home, "venture:oss-growth")
        for k, v in self.EXPECTED.items():
            self.assertEqual(roll[k], v, k)
        empty = pr.run_rollup_for_scope(self.home, "venture:nonexistent")
        self.assertEqual(empty["total_runs"], 0)
        self.assertIsNone(empty["success_rate"])


if __name__ == "__main__":
    unittest.main()
