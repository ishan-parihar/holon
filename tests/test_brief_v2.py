"""Sprint 6 Task 6.1 — `compile_brief_v2`: the 3-altitude BriefPayload compiler.

Covers: all three altitudes (ceo/hod/employee), MD + JSON completeness, strict
budget tail-trimming, honest N/A on empty/v2-only repos, the anti-duplicate
inventory, L2 ctx injection (dept reports, ProcessReport, lint, missing-process
proposals), `--process` forcing employee altitude, and the L0–L3 law that
`capabilities/brief.py` never imports `holon.execution.*`.
"""

from __future__ import annotations

import inspect
import json
import tempfile
import unittest
from pathlib import Path

from holon.capabilities import brief as brief_mod
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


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


def _home(tmp: Path) -> Path:
    init_workspace(tmp, init_git=False)
    scaffold_venture(tmp, "oss-growth", init_git=False)
    v = tmp / "ventures" / "oss-growth"
    _w(v / "genome.toml", '[genome]\nschema_version = 3\nmodules = ["core", "objective", "dept"]\n')
    _w(v / "objectives" / "OB-001.md", _OB)
    _w(v / "processes" / "PR-001.md", _PR)
    _w(v / "scripts" / "scan.py", "print('scan')\n")
    _w(v / "scripts" / "credibility.py", "print('cred')\n")
    return tmp


class BriefV2Altitudes(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))

    def tearDown(self):
        self._td.cleanup()

    def test_ceo_markdown_and_payload(self):
        r = brief_mod.compile_brief_v2(self.home, altitude="ceo")
        self.assertEqual(r["version"], 2)
        self.assertEqual(r["altitude"], "ceo")
        self.assertEqual(r["scope"], "holding")
        md = r["markdown"]
        for needle in ("governance wall", "attainment scorecard",
                       "operational health", "hotspots", "Chair items",
                       "cheatsheet"):
            self.assertIn(needle.lower(), md.lower(), needle)
        self.assertLessEqual(r["markdown_chars"], r["budget_chars"])
        payload = r["payload"]
        self.assertEqual(payload["altitude"], "ceo")
        self.assertIn("sections", payload)
        self.assertIn("inventory", payload)
        self.assertIn("delta", payload)
        json.dumps(r, default=str)  # JSON-serializable for --format json / Sprint 7

    def test_hod_dept(self):
        r = brief_mod.compile_brief_v2(self.home, altitude="hod", dept="oss-growth")
        self.assertEqual(r["altitude"], "hod")
        self.assertEqual(r["scope"], "venture:oss-growth")
        md = r["markdown"]
        for needle in ("guard rule", "objective", "Process report matrix",
                       "anti-duplicate", "roster"):
            self.assertIn(needle.lower(), md.lower(), needle)
        # anti-duplicate inventory names the real scripts on disk
        self.assertIn("scan.py", md)
        self.assertIn("credibility.py", md)

    def test_employee_process(self):
        r = brief_mod.compile_brief_v2(
            self.home, altitude="employee", dept="oss-growth", process="PR-001")
        self.assertEqual(r["altitude"], "employee")
        self.assertEqual(r["process_id"], "PR-001")
        md = r["markdown"]
        self.assertIn("PR-001", md)
        self.assertIn("Weekly OSS scan", md)          # owned process spec
        self.assertIn("REUSE BEFORE WRITING", md)
        self.assertIn("scan.py", md)
        self.assertIn("N/A", md)                       # honest zero-run telemetry

    def test_process_flag_forces_employee(self):
        r = brief_mod.compile_brief_v2(
            self.home, altitude="hod", dept="oss-growth", process="PR-001")
        self.assertEqual(r["altitude"], "employee")

    def test_budget_tail_trims_within_limit(self):
        r = brief_mod.compile_brief_v2(self.home, altitude="ceo", budget_chars=2200)
        self.assertLessEqual(len(r["markdown"]), 2200)
        self.assertTrue(r["markdown"].rstrip().endswith("(trimmed)")
                        or len(r["markdown"]) < 2200)
        # identity/governance wall is priority 0 — always survives trimming
        self.assertIn("governance wall", r["markdown"].lower())

    def test_aliases_and_scope_precedence(self):
        r = brief_mod.compile_brief_v2(self.home, altitude="board")
        self.assertEqual(r["altitude"], "ceo")
        r2 = brief_mod.compile_brief_v2(self.home, altitude="emp", dept="oss-growth",
                                        process="PR-001")
        self.assertEqual(r2["altitude"], "employee")


class BriefV2HonestEmpty(unittest.TestCase):
    def test_empty_home_never_crashes(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            init_workspace(home, init_git=False)
            for alt, kw in (("ceo", {}), ("hod", {"dept": "ghost"}),
                            ("employee", {"dept": "ghost", "process": "PR-999"})):
                r = brief_mod.compile_brief_v2(home, altitude=alt, **kw)
                self.assertEqual(r["version"], 2)
                self.assertTrue(r["markdown"].strip())
                json.dumps(r, default=str)
            # employee altitude always carries the honest-N/A telemetry line
            r = brief_mod.compile_brief_v2(home, altitude="employee",
                                           dept="ghost", process="PR-999")
            self.assertIn("N/A", r["markdown"])


class BriefV2CtxInjection(unittest.TestCase):
    """L2 data arrives via `ctx` — the L1 compiler never reaches into execution."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))

    def tearDown(self):
        self._td.cleanup()

    def test_dept_report_and_process_report_ctx(self):
        ctx = {
            # `build_dept_report` shape: processes[] of ProcessReport.to_dict rows.
            "dept_report": {
                "scope": "venture:oss-growth", "process_count": 1, "with_runs": 1,
                "mode_drift": [],
                "processes": [{
                    "process_id": "PR-001", "run_count": 12, "success_rate": 0.92,
                    "deterministic_ratio": 1.0, "avg_duration_s": 3.1,
                    "avg_tokens": 1200, "failure_classes": ["timeout"],
                    "guard_status": "pass", "crystallization_score": 0.8,
                    "mode_declared": "deterministic", "mode_observed": "deterministic",
                }],
                "qa": {"summary": {"errors": 0, "warnings": 1, "info": 0}},
            },
            # `build_dept_qa` shape (qa_auditor).
            "dept_qa": {
                "missing_process_proposals": [
                    {"objective_id": "OB-009", "title": "nightly sync",
                     "suggested_lane": "script"}],
                "ambiguity_findings": [
                    {"entity": "OB-001", "message": "missing measurable"}],
                "unguarded_adrs": [], "orphan_findings": [], "mode_drift": [],
            },
            "dept_reports": {
                "venture:oss-growth": {
                    "scope": "venture:oss-growth", "process_count": 3,
                    "with_runs": 2, "mode_drift": ["PR-002"],
                    "processes": [
                        {"process_id": "PR-001", "run_count": 7,
                         "success_rate": 0.857, "deterministic_ratio": 1.0},
                        {"process_id": "PR-002", "run_count": 0,
                         "success_rate": None, "deterministic_ratio": None},
                        {"process_id": "PR-003", "run_count": 4,
                         "success_rate": 1.0, "deterministic_ratio": 0.5},
                    ],
                    "qa": {"summary": {"errors": 1, "warnings": 3}},
                },
            },
            "repos": [{"scope": "venture:oss-growth", "dirty": 2,
                       "last_commit": "2026-12-20T00:00:00Z"}],
            "lint": {"counts": {"errors": 1, "warnings": 3},
                     "findings": [{"rule_id": "ref.guard", "severity": "error",
                                   "message": "missing guard"}]},
        }
        r = brief_mod.compile_brief_v2(self.home, altitude="hod", dept="oss-growth", ctx=ctx)
        md = r["markdown"]
        self.assertIn("oss-growth", md)
        self.assertIn("nightly sync", md)          # missing-process hotspot
        self.assertIn("ambig", md.lower())          # ambiguity finding
        # CEO cross-dept health table consumes the per-scope dept_reports dict
        rceo = brief_mod.compile_brief_v2(self.home, altitude="ceo", ctx=ctx)
        self.assertIn("venture:oss-growth", rceo["markdown"])
        self.assertIn("PR-002", rceo["markdown"])   # mode_drift surfaced
        r2 = brief_mod.compile_brief_v2(
            self.home, altitude="employee", dept="oss-growth", process="PR-001", ctx=ctx)
        self.assertIn("runs=12", r2["markdown"])
        self.assertIn("timeout", r2["markdown"])
        self.assertIn("92%", r2["markdown"])

    def test_denied_globs_from_ctx(self):
        ctx = {"denied_write_globs": ["holon/**", "**/guards/**"]}
        r = brief_mod.compile_brief_v2(
            self.home, altitude="employee", dept="oss-growth", process="PR-001", ctx=ctx)
        self.assertIn("holon/**", r["markdown"])

    def test_no_execution_import_in_brief_module(self):
        src = inspect.getsource(brief_mod)
        for line in src.splitlines():
            stripped = line.strip()
            if stripped.startswith(("import ", "from ")):
                self.assertNotIn("holon.execution", stripped,
                                 f"L1 capabilities/brief.py must not import L2: {stripped}")


if __name__ == "__main__":
    unittest.main()
