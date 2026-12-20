"""Sprint 3 Task 3.1/3.4 — graph v3 spine: OB-*/PR-* parsing, 6-check validator,
DeptQAReport, per-dept strict_objective_binding."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from holon.graph import loader, qa_auditor, validator
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


_OB_GOOD = """---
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
  - Consistent weekly scans surface mergeable work
failure_modes:
  - Scanner rots and reports stale candidates
anti_goals: []
kill_criteria:
  - Zero merges after 8 weeks
bound_processes:
  - PR-001
decomposes_from: holding:IN-001
board_approval_ref: board:2026-01-05
owner_repo: oss-growth
owner_role: hod
---
Body.
"""

_OB_DRAFT = """---
id: OB-002
kind: objective
state: draft
title: Draft objective exempt from active checks
---
Body.
"""

_OB_BAD = """---
id: OB-003
kind: objective
state: active
title: Vague objective with no SMART fields at all
---
Body.
"""

_PR_FULL = """---
id: PR-001
kind: process
state: active
title: Weekly OSS scan
mode: deterministic
entrypoint: scripts/scan.py
objective_ids:
  - OB-001
schedule_or_trigger: cron weekly
telemetry_schema: process/v1
report_path: var/reports/pr-001.json
external_action: false
---
Body.
"""

_PR_GUARD = """---
id: PR-002
kind: process
state: active
title: Posts to external tracker
mode: agentic
entrypoint: scripts/post.py
objective_ids:
  - OB-001
external_action: true
telemetry_schema: process/v1
report_path: var/reports/pr-002.json
---
Body.
"""

_PR_NOREPORT = """---
id: PR-003
kind: process
state: active
title: Process with no report contract
mode: hybrid
entrypoint: scripts/nr.py
objective_ids:
  - OB-001
---
Body.
"""


def _home(tmp: Path) -> Path:
    init_workspace(tmp, init_git=False)
    scaffold_venture(tmp, "oss-growth", init_git=False)
    v = tmp / "ventures" / "oss-growth"
    # Opt the venture into schema_version = 3 so marker-less OB-*/PR-* records
    # are still recognized as v3 (the validator reads genome.toml per repo).
    _write(v / "genome.toml",
           '[genome]\nschema_version = 3\nmodules = ["core", "objective", "dept"]\n')
    _write(v / "objectives" / "OB-001.md", _OB_GOOD)
    _write(v / "objectives" / "OB-002.md", _OB_DRAFT)
    _write(v / "objectives" / "OB-003.md", _OB_BAD)
    _write(v / "processes" / "PR-001.md", _PR_FULL)
    _write(v / "processes" / "PR-002.md", _PR_GUARD)
    _write(v / "processes" / "PR-003.md", _PR_NOREPORT)
    _write(v / "scripts" / "scan.py", "print('scan')\n")
    _write(v / "scripts" / "post.py", "print('post')\n")
    _write(v / "scripts" / "nr.py", "print('nr')\n")
    return tmp


class V3Parsing(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))
        self.graph = loader.load_workspace_graph(self.home)

    def tearDown(self):
        self._td.cleanup()

    def test_pr_prefix_maps_to_process_and_v3_fields_parse(self):
        node = self.graph.entities.get("venture:oss-growth:PR-001")
        self.assertIsNotNone(node, f"PR-001 not in graph; entities: {sorted(self.graph.entities)[:10]}")
        self.assertEqual(node.kind, "process")
        self.assertEqual(node.fields.get("mode"), "deterministic")
        self.assertEqual(node.fields.get("entrypoint"), "scripts/scan.py")
        self.assertEqual(node.fields.get("telemetry_schema"), "process/v1")

    def test_ob_v3_fields_and_bound_process_edge(self):
        node = self.graph.entities.get("venture:oss-growth:OB-001")
        self.assertIsNotNone(node)
        self.assertEqual(node.fields.get("metric"), "merged_prs")
        self.assertEqual(node.fields.get("baseline"), "0")
        bound = [e.dst for e in self.graph.outgoing(node.qid, "bound_processes")]
        self.assertTrue(any("PR-001" in d for d in bound), f"bound_processes edges: {bound}")

    def test_goal_pipeline_links_preserved(self):
        # decomposes_from to holding:IN-001 should produce an edge (target may dangle
        # if holding has no IN-001 — the EDGE is what we assert here).
        node = self.graph.entities.get("venture:oss-growth:OB-001")
        parents = [e.dst for e in self.graph.outgoing(node.qid, "decomposes_from")]
        self.assertTrue(any("IN-001" in d for d in parents), f"decomposes_from edges: {parents}")


class ValidatorV3(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))
        self.graph = loader.load_workspace_graph(self.home)

    def tearDown(self):
        self._td.cleanup()

    def _codes(self, report, entity_sub: str) -> set[str]:
        return {
            f.category for f in report.findings
            if entity_sub in f.entity_id
        }

    def test_good_ob_produces_no_v3_ambiguity_errors(self):
        rep = validator.validate_workspace(self.graph)
        bad = [f for f in rep.findings
               if f.entity_id == "venture:oss-growth:OB-001" and f.code == "GAP_AMBIGUITY"
               and f.category.startswith("missing_v3")]
        self.assertEqual(bad, [])

    def test_active_ob_missing_smart_fields_flagged(self):
        rep = validator.validate_workspace(self.graph)
        cats = self._codes(rep, "OB-003")
        for expected in ("missing_v3_metric", "missing_v3_target", "missing_v3_deadline",
                         "missing_v3_assumptions", "missing_v3_failure_modes",
                         "missing_v3_board_approval"):
            self.assertIn(expected, cats, f"{expected} not in {cats}")

    def test_draft_ob_exempt_from_v3_checks(self):
        rep = validator.validate_workspace(self.graph)
        # Draft records are exempt from the ACTIVE-state v3 contract. (dag_findings
        # may still emit pre-existing GAP_INVERSION hygiene notes for any objective —
        # those are not v3 contract checks.)
        v3cats = {f.category for f in rep.findings
                  if "OB-002" in f.entity_id and f.category.startswith(("missing_v3", "objective_cycle"))}
        self.assertEqual(v3cats, set())

    def test_mode_drift_deterministic_vs_agentic_observed(self):
        snap = {"run_stats": {"PR-001": {"lane": "agent", "runs": 12}}}
        rep = validator.validate_workspace(self.graph, runtime_snapshot=snap)
        drift = [f for f in rep.findings if f.category == "mode_drift"]
        self.assertTrue(any("PR-001" in f.entity_id for f in drift),
                        f"no mode_drift for PR-001: {[f.category for f in rep.findings]}")

    def test_missing_live_automation_for_scheduled_process(self):
        snap = {"adopted_automations": [], "schedules": [{"id": "unrelated-cron"}]}
        rep = validator.validate_workspace(self.graph, runtime_snapshot=snap)
        miss = [f for f in rep.findings if f.category == "missing_live_automation"]
        self.assertTrue(any("PR-001" in f.entity_id for f in miss))

    def test_orphan_live_automation_flagged(self):
        snap = {"adopted_automations": ["rogue-weekly-sync"], "schedules": []}
        rep = validator.validate_workspace(self.graph, runtime_snapshot=snap)
        orphans = [f for f in rep.findings if f.category == "orphan_live_automation"]
        self.assertTrue(any("rogue-weekly-sync" in f.entity_id for f in orphans))

    def test_external_action_without_clause_is_guard_error(self):
        rep = validator.validate_workspace(self.graph)
        g = [f for f in rep.findings
             if f.entity_id == "venture:oss-growth:PR-002" and f.code == "GAP_GUARD"]
        self.assertTrue(any(f.category == "missing_contract_clause" for f in g),
                        f"PR-002 guard findings: {[f.category for f in rep.findings if 'PR-002' in f.entity_id]}")

    def test_gap_report_missing_report_contract(self):
        rep = validator.validate_workspace(self.graph)
        r = [f for f in rep.findings
             if f.entity_id == "venture:oss-growth:PR-003" and f.code == "GAP_REPORT"]
        self.assertTrue(r, "PR-003 should raise GAP_REPORT")

    def test_decomposition_cycle_detected(self):
        v = self.home / "ventures" / "oss-growth"
        _write(v / "objectives" / "OB-004.md",
               "---\nid: OB-004\nkind: objective\nstate: active\ntitle: C1\n"
               "decomposes_from: OB-005\n---\n")
        _write(v / "objectives" / "OB-005.md",
               "---\nid: OB-005\nkind: objective\nstate: active\ntitle: C2\n"
               "decomposes_from: OB-004\n---\n")
        g2 = loader.load_workspace_graph(self.home)
        rep = validator.validate_workspace(g2)
        cyc = [f for f in rep.findings if f.category == "objective_cycle"]
        self.assertTrue(cyc, "decomposes_from cycle not detected")


class DeptQAReport(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))
        v = self.home / "ventures" / "oss-growth"
        # duplicate artifact stems (disk artifacts scan top-level scripts/ + schedules/)
        _write(v / "scripts" / "dup.py", "print(1)\n")
        _write(v / "schedules" / "dup.toml", 'cron = "0 * * * *"\n')
        self.graph = loader.load_workspace_graph(self.home)
        self.report = validator.validate_workspace(self.graph)

    def tearDown(self):
        self._td.cleanup()

    def test_dept_qa_report_sections(self):
        data = qa_auditor.build_dept_qa(self.graph, self.report)
        for key in ("ambiguity_findings", "missing_process_proposals", "mode_drift",
                    "missing_automation", "tooling_hints", "unguarded_adrs",
                    "report_gaps", "orphan_findings"):
            self.assertIn(key, data)
        kinds = {t["kind"] for t in data["tooling_hints"]}
        self.assertIn("duplicate_script_stem", kinds)
        # OB-003 is an active leaf objective with no enacting process -> proposal
        self.assertTrue(any("OB-003" in p["objective_id"] for p in data["missing_process_proposals"]))

    def test_render_dept_qa_markdown(self):
        md = qa_auditor.render_dept_qa_markdown(self.graph, self.report)
        self.assertIn("Dept QA Report", md)
        self.assertIn("Mode Drift", md)


class PerDeptStrictBinding(unittest.TestCase):
    def test_dept_override_map_flows_from_config(self):
        """[graph.dept.<slug>] strict_objective_binding overrides the global flag."""
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        import tempfile as _tf
        with _tf.TemporaryDirectory() as td:
            root = Path(td)
            init_workspace(root, init_git=False)
            scaffold_venture(root, "career-pipeline", init_git=False)
            (root / "holon.toml").write_text(
                "[healing]\ndoctor_every_min = 0\nallow_unisolated_exec = true\n\n"
                "[graph]\nvalidate_objective_links = true\nstrict_objective_binding = true\n\n"
                "[graph.dept.career-pipeline]\nstrict_objective_binding = false\n",
                encoding="utf-8",
            )
            from holon.planes.runtime_wiring import install_plane_hooks
            install_plane_hooks()
            k = Kernel(Home(root))
            try:
                self.assertTrue(k.work.strict_objective_binding)
                self.assertEqual(
                    k.work.dept_strict_objective_binding.get("career-pipeline"), False)
                # dept row must exist for _dept_id; insert if scaffold didn't.
                k.wconn.execute(
                    "INSERT OR IGNORE INTO departments (id, slug, name, mission, created_at) "
                    "VALUES ('dept_cp', 'career-pipeline', 'Career Pipeline', 'Jobs', datetime('now'))"
                )
                # Global strict would refuse; the dept override must let it through.
                w = k.work.add_work("Dept work", "intent", source="chair",
                                    task_class="feature", dept="career-pipeline", expand=False)
                self.assertTrue(w["id"])
                # A dept NOT in the override map still gets the global strict refusal.
                k.wconn.execute(
                    "INSERT OR IGNORE INTO departments (id, slug, name, mission, created_at) "
                    "VALUES ('dept_to', 'trading-ops', 'Trading Ops', 'Trades', datetime('now'))"
                )
                with self.assertRaises(ValueError):
                    k.work.add_work("Other dept", "intent", source="chair",
                                    task_class="feature", dept="trading-ops", expand=False)
            finally:
                k.close()


if __name__ == "__main__":
    unittest.main()
