"""Comprehensive tests for Phase 3: SMART Objective ↔ Genome Graph, 5-Check Validator & QA Auditor."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from holon.core.topology import TopologyPaths
from holon.graph import (
    ProcessTelemetry,
    adr_normalize,
    context_inject,
    loader,
    qa_auditor,
    task_link,
    validator,
)
from holon.planes.platform import topology_scaffold
from holon.vendor import genome as vendored_genome

REPO_ROOT = Path(__file__).resolve().parents[1]
BP_DIR = REPO_ROOT / "holon" / "graph" / "blueprints"


def _snapshot_tree(root: Path) -> dict[str, tuple[str, int]]:
    snap: dict[str, tuple[str, int]] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = str(p.relative_to(root))
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
            snap[rel] = (digest, p.stat().st_mtime_ns)
    return snap


def _build_aligned_fixture(home: Path) -> dict[str, Path]:
    """Create a clean, aligned multi-repo fixture with holding + 2 ventures + 1 service."""
    topology_scaffold.init_workspace(home, init_git=False)
    career = topology_scaffold.scaffold_venture(
        home, "career-pipeline", subscribed_services=("opportunity-recon",), init_git=False
    )
    freelance = topology_scaffold.scaffold_venture(
        home, "freelance-agency", subscribed_services=("opportunity-recon",), init_git=False
    )
    recon = topology_scaffold.scaffold_service(home, "opportunity-recon", init_git=False)
    holding = TopologyPaths(home).holding

    # Holding initiative
    (holding / "goal-pipeline" / "initiatives").mkdir(parents=True, exist_ok=True)
    (holding / "goal-pipeline" / "initiatives" / "IN-001-income.md").write_text(
        "---\n"
        "id: IN-001\n"
        "kind: initiative\n"
        "state: active\n"
        'title: "Reach 10k INR monthly cashflow"\n'
        "---\n\n# IN-001\n",
        encoding="utf-8",
    )

    # Service feed entity
    (recon / "objectives").mkdir(parents=True, exist_ok=True)
    (recon / "scripts" / "fetch_jobs.py").write_text("#!/usr/bin/env python3\nprint('ok')\n", encoding="utf-8")
    (recon / "objectives" / "OB-001-jobs-feed.md").write_text(
        "---\n"
        "id: OB-001\n"
        "kind: objective\n"
        "state: active\n"
        'title: "Publish >= 25 verified job leads daily"\n'
        "level: unit\n"
        'specific: "Write >= 25 deduplicated rows to data/feeds/jobs.jsonl every day"\n'
        'measurable: "25+ verified rows/day with < 2% dead URLs"\n'
        'achievable_basis: "3 active scrapers already yield 40/day"\n'
        'relevant_to: "holding:IN-001"\n'
        'time_bound: "2027-03-31"\n'
        "horizon: daily\n"
        'first_principles: "Fresh, deduplicated supply determines conversion ceiling"\n'
        'inverse_failure: "Dead links exceed 10% or duplicate ratio exceeds 20%"\n'
        "relations:\n"
        "  aligns_to: [holding:IN-001]\n"
        "---\n",
        encoding="utf-8",
    )
    (recon / "processes" / "P-001-fetch.md").write_text(
        "---\n"
        "id: P-001\n"
        "kind: process\n"
        "state: active\n"
        'title: "Daily job feed collector"\n'
        "lane: script\n"
        "entry: scripts/fetch_jobs.py\n"
        "owner_role: executor\n"
        "external_action_clause: internal\n"
        "relations:\n"
        "  enacts: [OB-001]\n"
        "---\n",
        encoding="utf-8",
    )
    (recon / "objectives" / "probes").mkdir(parents=True, exist_ok=True)
    (recon / "objectives" / "probes" / "KPI-001-rows.md").write_text(
        "---\nid: KPI-001\nkind: probe\nstate: active\ntitle: \"Daily feed row count\"\n"
        "query_or_cmd: \"wc -l data/feeds/jobs.jsonl\"\ntarget_value: \">= 25\"\nwindow: daily\n"
        "relations:\n  measures: [OB-001]\n---\n",
        encoding="utf-8",
    )
    (recon / "objectives" / "risks").mkdir(parents=True, exist_ok=True)
    (recon / "objectives" / "risks" / "RK-001-stale.md").write_text(
        "---\nid: RK-001\nkind: risk\nstate: open\ntitle: \"Feed goes stale\"\n"
        "severity: high\nmitigation_status: guarded\n"
        "relations:\n  threatens: [OB-001]\n  mitigated_by: [P-001]\n---\n",
        encoding="utf-8",
    )

    # Career-pipeline clean objective -> process -> guard + ADR
    (career / "scripts" / "apply_batch.py").write_text("#!/usr/bin/env python3\nprint('apply')\n", encoding="utf-8")
    (career / "scripts" / "shared_helpers.py").write_text("# shared_util: true\nVALUE = 1\n", encoding="utf-8")
    (career / "tests").mkdir(parents=True, exist_ok=True)
    (career / "tests" / "test_guards.py").write_text("def test_schema_ok():\n    assert True\n", encoding="utf-8")

    (career / "objectives" / "OB-001-interviews.md").write_text(
        "---\n"
        "id: OB-001\n"
        "kind: objective\n"
        "state: active\n"
        'title: "Book 4 qualified technical interviews per month"\n'
        "level: unit\n"
        'specific: "Submit 20 tailored applications/week from opportunity-recon feed"\n'
        'measurable: "4+ scheduled interviews per 30-day window"\n'
        'achievable_basis: "Historical 5% reply rate on tailored outreach"\n'
        'relevant_to: "holding:IN-001"\n'
        'time_bound: "2027-01-31"\n'
        "horizon: monthly\n"
        'first_principles: "Tailored signal-matched applications beat spray-and-pray"\n'
        'inverse_failure: "Zero interviews after 80 applications or spam complaints > 0"\n'
        "relations:\n"
        "  aligns_to: [holding:IN-001]\n"
        "---\n",
        encoding="utf-8",
    )
    (career / "adrs" / "AD-001-schema.md").write_text(
        "---\n"
        "id: AD-001\n"
        "kind: adr\n"
        "state: active\n"
        'title: "Application payload matches schema"\n'
        'decision: "Validate every packet before staging"\n'
        "relations:\n"
        "  enforced_by: [G-001]\n"
        "---\n",
        encoding="utf-8",
    )
    (career / "guards" / "G-001-schema.md").write_text(
        "---\n"
        "id: G-001\n"
        "kind: guard\n"
        "state: active\n"
        'title: "Schema guard test"\n'
        "check_kind: test\n"
        "target: tests/test_guards.py::test_schema_ok\n"
        "relations:\n"
        "  guards: [AD-001, P-001]\n"
        "---\n",
        encoding="utf-8",
    )
    (career / "processes" / "P-001-apply.md").write_text(
        "---\n"
        "id: P-001\n"
        "kind: process\n"
        "state: active\n"
        'title: "Weekly tailored application batch"\n'
        "lane: script\n"
        "entry: scripts/apply_batch.py\n"
        "owner_role: executor\n"
        "external_action_clause: internal\n"
        "relations:\n"
        "  enacts: [OB-001]\n"
        "  constrained_by: [AD-001]\n"
        "  guarded_by: [G-001]\n"
        "  consumes_feed: [service:opportunity-recon:OB-001]\n"
        "---\n",
        encoding="utf-8",
    )
    (career / "objectives" / "probes").mkdir(parents=True, exist_ok=True)
    (career / "objectives" / "probes" / "KPI-001-interviews.md").write_text(
        "---\nid: KPI-001\nkind: probe\nstate: active\ntitle: \"Monthly interviews\"\n"
        "query_or_cmd: \"echo 4\"\ntarget_value: \">= 4\"\nwindow: monthly\n"
        "relations:\n  measures: [OB-001]\n---\n",
        encoding="utf-8",
    )
    (career / "objectives" / "risks").mkdir(parents=True, exist_ok=True)
    (career / "objectives" / "risks" / "RK-001-spam.md").write_text(
        "---\nid: RK-001\nkind: risk\nstate: open\ntitle: \"Low reply rate or spam flag\"\n"
        "severity: high\nmitigation_status: guarded\n"
        "relations:\n  threatens: [OB-001]\n  mitigated_by: [G-001]\n---\n",
        encoding="utf-8",
    )

    # Freelance-agency clean objective -> agent process (good baseline)
    (freelance / "scripts" / "proposal_prep.py").write_text("print('prep')\n", encoding="utf-8")
    (freelance / "objectives" / "OB-001-proposals.md").write_text(
        "---\n"
        "id: OB-001\n"
        "kind: objective\n"
        "state: active\n"
        'title: "Send 5 scoped proposals per week"\n'
        "level: unit\n"
        'specific: "Draft 5 priced proposals/week tied to verified contract signals"\n'
        'measurable: "5+ proposals/week and >= 20% discovery conversion"\n'
        'achievable_basis: "Recon service surfaces 15+ contracts/week"\n'
        'relevant_to: "holding:IN-001"\n'
        'time_bound: "2027-02-28"\n'
        "horizon: weekly\n"
        'first_principles: "Speed + specificity drives freelance close rate"\n'
        'inverse_failure: "Discovery conversion < 5% over 4 consecutive weeks"\n'
        "relations:\n"
        "  aligns_to: [holding:IN-001]\n"
        "---\n",
        encoding="utf-8",
    )
    (freelance / "processes" / "P-001-prep.md").write_text(
        "---\n"
        "id: P-001\n"
        "kind: process\n"
        "state: active\n"
        'title: "Proposal drafting agent"\n'
        "lane: agent\n"
        "entry: scripts/proposal_prep.py\n"
        "owner_role: planner\n"
        "external_action_clause: internal\n"
        "relations:\n"
        "  enacts: [OB-001]\n"
        "---\n",
        encoding="utf-8",
    )
    (freelance / "objectives" / "probes").mkdir(parents=True, exist_ok=True)
    (freelance / "objectives" / "probes" / "KPI-001-sent.md").write_text(
        "---\nid: KPI-001\nkind: probe\nstate: active\ntitle: \"Weekly proposals\"\n"
        "query_or_cmd: \"echo 5\"\ntarget_value: \">= 5\"\nwindow: weekly\n"
        "relations:\n  measures: [OB-001]\n---\n",
        encoding="utf-8",
    )
    (freelance / "objectives" / "risks").mkdir(parents=True, exist_ok=True)
    (freelance / "objectives" / "risks" / "RK-001-scope.md").write_text(
        "---\nid: RK-001\nkind: risk\nstate: open\ntitle: \"Unpriced scope creep\"\n"
        "severity: medium\nmitigation_status: accepted\n"
        "relations:\n  threatens: [OB-001]\n---\n",
        encoding="utf-8",
    )

    return {"holding": holding, "career": career, "freelance": freelance, "recon": recon}


class BlueprintValidationTests(unittest.TestCase):
    def test_both_blueprints_have_zero_kind_problems(self):
        for name in ("venture-architecture.toml", "holding-architecture.toml"):
            path = BP_DIR / name
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            cfg = vendored_genome.Cfg(path.parent, data, False)
            self.assertEqual(vendored_genome.kind_problems(cfg), [], f"{name} failed kind_problems")

    def test_human_only_and_declarative_rules_enforced_by_vendored_genome(self):
        with tempfile.TemporaryDirectory(prefix="holon-bp-") as tmp:
            root = Path(tmp) / "venture"
            root.mkdir()
            (root / "genome" / "kinds").mkdir(parents=True)
            (root / "genome.toml").write_text(
                '[genome]\nmodules = ["core", "records"]\n\n[relations]\nexternal_ns = ["holding", "*"]\n',
                encoding="utf-8",
            )
            bp_text = (BP_DIR / "venture-architecture.toml").read_text(encoding="utf-8")
            (root / "genome" / "kinds" / "010-venture-architecture.toml").write_text(bp_text, encoding="utf-8")

            genome_py = REPO_ROOT / "holon" / "vendor" / "genome.py"

            def _run(*args: str) -> subprocess.CompletedProcess:
                return subprocess.run(
                    [sys.executable, str(genome_py), *args],
                    cwd=root,
                    capture_output=True,
                    text=True,
                )

            r_new = _run("new", "objective", "--title", "Incomplete objective")
            self.assertEqual(r_new.returncode, 0, r_new.stdout + r_new.stderr)
            self.assertEqual(_run("move", "OB-001", "proposed").returncode, 0)

            # Agent transition to human_only `approved` MUST fail without --human.
            r_agent = _run("move", "OB-001", "approved")
            self.assertNotEqual(r_agent.returncode, 0)
            self.assertIn("human-only", r_agent.stdout + r_agent.stderr)

            # Even with --human, declarative rules E520..E523 flag missing SMART/inverse fields on lint!
            r_human = _run("move", "OB-001", "approved", "--human", "tester")
            self.assertEqual(r_human.returncode, 0, r_human.stdout + r_human.stderr)
            r_lint = _run("lint")
            combined = r_lint.stdout + r_lint.stderr
            for code in ("E520", "E521", "E522", "E523"):
                self.assertIn(code, combined, f"expected declarative rule {code} in:\n{combined}")

            # human_only `retired` also refused without --human.
            r_ret = _run("move", "OB-001", "retired")
            self.assertNotEqual(r_ret.returncode, 0)
            self.assertIn("human-only", r_ret.stdout + r_ret.stderr)

    def test_holding_blueprint_enforces_human_only_and_e512(self):
        with tempfile.TemporaryDirectory(prefix="holon-hold-bp-") as tmp:
            root = Path(tmp) / "holding"
            root.mkdir()
            (root / "genome" / "kinds").mkdir(parents=True)
            (root / "genome.toml").write_text('[genome]\nmodules = ["core", "records"]\n', encoding="utf-8")
            bp_text = (BP_DIR / "holding-architecture.toml").read_text(encoding="utf-8")
            (root / "genome" / "kinds" / "010-holding-architecture.toml").write_text(bp_text, encoding="utf-8")
            genome_py = REPO_ROOT / "holon" / "vendor" / "genome.py"

            def _run(*args: str) -> subprocess.CompletedProcess:
                return subprocess.run([sys.executable, str(genome_py), *args], cwd=root, capture_output=True, text=True)

            self.assertEqual(_run("new", "telos", "--title", "T", "--set", "statement=S").returncode, 0)
            self.assertEqual(_run("new", "axis", "--title", "A", "--set", "name=A", "--set", "statement=S", "--link", "serves=TL-0001").returncode, 0)
            self.assertEqual(_run("new", "vector", "--title", "V", "--set", "metric=m").returncode, 0)
            self.assertEqual(_run("new", "drive", "--title", "D", "--set", "direction=eros", "--set", "scope=agency", "--link", "motivates=TL-0001").returncode, 0)
            self.assertEqual(
                _run("new", "initiative", "--title", "I", "--set", "next_rung=2",
                     "--link", "compounds=AX-001", "--link", "moves=VC-001", "--link", "drives=DV-001").returncode,
                0,
            )
            self.assertEqual(_run("move", "IN-001", "chartered").returncode, 0)
            r_commit = _run("move", "IN-001", "committed")
            self.assertNotEqual(r_commit.returncode, 0)
            self.assertIn("human-only", r_commit.stdout + r_commit.stderr)
            r_lint = _run("lint")
            self.assertIn("E512", r_lint.stdout + r_lint.stderr)

    def test_scaffold_installs_phase3_blueprints(self):
        with tempfile.TemporaryDirectory(prefix="holon-scaf-") as tmp:
            home = Path(tmp)
            topology_scaffold.init_workspace(home, init_git=False)
            v = topology_scaffold.scaffold_venture(home, "alpha", init_git=False)
            s = topology_scaffold.scaffold_service(home, "beta", init_git=False)
            self.assertTrue((TopologyPaths(home).holding / "genome" / "kinds" / "010-holding-architecture.toml").is_file())
            self.assertTrue((v / "genome" / "kinds" / "010-venture-architecture.toml").is_file())
            self.assertTrue((s / "genome" / "kinds" / "010-venture-architecture.toml").is_file())


class ObjectiveGraphValidationTests(unittest.TestCase):
    def test_clean_aligned_fixture_zero_errors_high_score(self):
        with tempfile.TemporaryDirectory(prefix="holon-p3-clean-") as tmp:
            home = Path(tmp)
            _build_aligned_fixture(home)
            graph = loader.load_workspace_graph(home)
            report = validator.validate_workspace(graph)
            self.assertEqual(report.error_count, 0, f"unexpected errors: {[f.to_dict() for f in report.findings if f.severity == 'error']}")
            self.assertGreaterEqual(report.overall_score.total, 95.0)
            # shared_helpers.py marked `# shared_util: true` must NOT be flagged orphan.
            self.assertFalse(any("shared_helpers.py" in f.entity_id for f in report.findings))

    def test_all_ten_injected_defects_detected_with_codes_and_altitude(self):
        with tempfile.TemporaryDirectory(prefix="holon-p3-defects-") as tmp:
            home = Path(tmp)
            dirs = _build_aligned_fixture(home)
            career = dirs["career"]
            freelance = dirs["freelance"]

            # 1. Missing enacting process on active leaf unit objective
            (career / "objectives" / "OB-002-no-proc.md").write_text(
                "---\nid: OB-002\nkind: objective\nstate: active\n"
                'title: "Close 2 consulting retainers"\nlevel: unit\n'
                'specific: "Close 2 paid retainers via warm outreach"\n'
                'measurable: "2 signed contracts"\n'
                'time_bound: "2027-04-01"\nhorizon: quarterly\n'
                'first_principles: "Direct referrals close faster"\n'
                'inverse_failure: "0 signed after 15 proposals"\n'
                "relations:\n  aligns_to: [holding:IN-001]\n---\n",
                encoding="utf-8",
            )
            # 2. Active process whose entry file does not exist
            (career / "processes" / "P-002-broken.md").write_text(
                "---\nid: P-002\nkind: process\nstate: active\n"
                'title: "Broken entrypoint process"\nlane: script\n'
                "entry: scripts/does_not_exist.py\nowner_role: executor\n"
                "external_action_clause: internal\n"
                "relations:\n  enacts: [OB-001]\n---\n",
                encoding="utf-8",
            )
            # 3. Vague objective ("improve leads") with no numeric target
            # 4. Missing inverse_failure pre-mortem
            (career / "objectives" / "OB-003-vague.md").write_text(
                "---\nid: OB-003\nkind: objective\nstate: active\n"
                'title: "Improve leads"\nlevel: unit\n'
                'specific: "Grow and improve leads pipeline"\n'
                'measurable: "Better lead quality"\n'
                "horizon: monthly\n"
                'first_principles: "More outreach helps"\n'
                "relations:\n  aligns_to: [holding:IN-001]\n---\n",
                encoding="utf-8",
            )
            # 5. Cycle in decomposes_from (OB-010 <-> OB-011)
            (career / "objectives" / "OB-010-cyc.md").write_text(
                "---\nid: OB-010\nkind: objective\nstate: active\n"
                'title: "Cycle A (1 unit)"\nlevel: strategic\n'
                'specific: "Deliver 1 artifact"\nmeasurable: "1 file"\n'
                'horizon: monthly\ninverse_failure: "0 files"\n'
                'first_principles: "Test cycle"\n'
                "relations:\n  decomposes_from: [OB-011]\n---\n",
                encoding="utf-8",
            )
            (career / "objectives" / "OB-011-cyc.md").write_text(
                "---\nid: OB-011\nkind: objective\nstate: active\n"
                'title: "Cycle B (1 unit)"\nlevel: strategic\n'
                'specific: "Deliver 1 artifact"\nmeasurable: "1 file"\n'
                'horizon: monthly\ninverse_failure: "0 files"\n'
                'first_principles: "Test cycle"\n'
                "relations:\n  decomposes_from: [OB-010]\n---\n",
                encoding="utf-8",
            )
            # 6. Unaligned orphan script
            (career / "scripts" / "rogue_bot.py").write_text("print('rogue')\n", encoding="utf-8")
            # 7. Unguarded active ADR (no guard, no waiver)
            (career / "adrs" / "AD-002-unguarded.md").write_text(
                "---\nid: AD-002\nkind: adr\nstate: active\n"
                'title: "Unguarded decision"\ndecision: "Never drop events"\n---\n',
                encoding="utf-8",
            )
            # 8. Broken G-* target symbol
            (career / "guards" / "G-002-broken.md").write_text(
                "---\nid: G-002\nkind: guard\nstate: active\n"
                'title: "Missing test func"\ncheck_kind: test\n'
                "target: tests/test_guards.py::test_nonexistent\n---\n",
                encoding="utf-8",
            )
            # 9. Unmitigated critical RK-* risk
            (career / "objectives" / "risks" / "RK-002-crit.md").write_text(
                "---\nid: RK-002\nkind: risk\nstate: open\n"
                'title: "Silent data loss"\nseverity: critical\n'
                "mitigation_status: unmitigated\n"
                "relations:\n  threatens: [OB-001]\n---\n",
                encoding="utf-8",
            )
            # 10. Crystallization-ready lane=agent process (via ProcessTelemetry)
            tel = [
                ProcessTelemetry(
                    process_qid="venture:freelance-agency:P-001",
                    runs=18,
                    pass_rate=0.95,
                    avg_tokens_in=8400.0,
                    avg_cost=0.04,
                    output_variance=0.05,
                )
            ]

            graph = loader.load_workspace_graph(home)
            report = validator.validate_workspace(graph, telemetry=tel)
            cats = {(f.code, f.category, f.owner_altitude) for f in report.findings}

            expected = [
                ("GAP_COVERAGE", "missing_process", "hod"),
                ("GAP_COVERAGE", "missing_entry", "hod"),
                ("GAP_AMBIGUITY", "vague_language", "hod"),
                ("GAP_AMBIGUITY", "missing_inverse_failure", "hod"),
                ("GAP_AMBIGUITY", "objective_cycle", "hod"),
                ("GAP_ORPHAN", "orphan_script", "hod"),
                ("GAP_GUARD", "unguarded_adr", "hod"),
                ("GAP_GUARD", "broken_guard_target", "emp"),
                ("GAP_GUARD", "unmitigated_risk", "hod"),
                ("GAP_CRYSTALLIZE", "crystallize_candidate", "emp"),
            ]
            for item in expected:
                self.assertIn(item, cats, f"missing expected finding {item}; got {sorted(cats)}")
            for f in report.findings:
                self.assertTrue(f.remediation.strip())

            # QA report & tree include all sections cleanly
            md = qa_auditor.render_qa_markdown(graph, report)
            self.assertIn("Executive Alignment Scorecard", md)
            self.assertIn("Missing Tooling & Automation Checklist", md)
            self.assertIn("Process-Level Report", md)
            self.assertIn("Guided First-Principles & Inverse-Thinking Prompts", md)
            tree_txt = qa_auditor.render_tree_text(graph, report)
            self.assertIn("holding:IN-001", tree_txt)
            self.assertIn("venture:career-pipeline:OB-001", tree_txt)

            # Objective compass respects max_chars budget
            compass = context_inject.render_objective_compass(report, altitude="hod", max_chars=450)
            self.assertLessEqual(len(compass), 450)
            self.assertIn("Objective Compass", compass)

            # Read-only check: no files changed or created by validate/tree/qa!
            self.assertTrue((freelance / "scripts" / "proposal_prep.py").is_file())

    def test_readonly_guarantee_hashes_and_mtimes_unchanged(self):
        with tempfile.TemporaryDirectory(prefix="holon-p3-ro-") as tmp:
            home = Path(tmp)
            _build_aligned_fixture(home)
            before = _snapshot_tree(home)
            for cmd in (
                [sys.executable, "-m", "holon", "--home", str(home), "graph", "validate", "--all", "--format", "json"],
                [sys.executable, "-m", "holon", "--home", str(home), "graph", "tree", "--all"],
                [sys.executable, "-m", "holon", "--home", str(home), "graph", "qa", "--all", "--format", "md"],
            ):
                res = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, f"{cmd} failed: {res.stderr}\n{res.stdout}")
            after = _snapshot_tree(home)
            self.assertEqual(before, after, "read-only graph commands mutated target workspace!")

    def test_task_binding_and_unlinked_classification(self):
        with tempfile.TemporaryDirectory(prefix="holon-p3-bind-") as tmp:
            home = Path(tmp)
            _build_aligned_fixture(home)
            graph = loader.load_workspace_graph(home)

            self.assertTrue(
                task_link.validate_task_binding(
                    graph,
                    objective_ref="venture:career-pipeline:OB-001",
                    process_ref="venture:career-pipeline:P-001",
                    strict=True,
                ).ok
            )
            self.assertTrue(
                task_link.validate_task_binding(graph, objective_ref="holding:IN-001", strict=True).ok
            )
            with self.assertRaises(ValueError):
                task_link.validate_task_binding(graph, objective_ref="venture:career-pipeline:OB-999", strict=True)
            res_soft = task_link.validate_task_binding(graph, process_ref="career-pipeline:P-999", strict=False)
            self.assertFalse(res_soft.ok)
            self.assertTrue(res_soft.remediation)

            buckets = task_link.classify_unlinked_tasks([
                {"id": "1", "title": "Incident: disk low", "department": "ops"},
                {"id": "2", "title": "Draft landing copy", "department": "freelance-agency"},
                {"id": "3", "title": "Run batch", "objective_ref": "venture:career-pipeline:OB-001"},
            ])
            self.assertEqual(len(buckets["plane_maintenance"]), 1)
            self.assertEqual(len(buckets["unaligned_venture"]), 1)
            self.assertEqual(len(buckets["linked"]), 1)

    def test_scaffold_objective_creates_draft_never_approved(self):
        from holon.cli.graph import cmd_graph_scaffold_objective

        with tempfile.TemporaryDirectory(prefix="holon-p3-scafob-") as tmp:
            home = Path(tmp)
            dirs = _build_aligned_fixture(home)
            fake_k = SimpleNamespace(home=SimpleNamespace(root=home))
            args_dry = SimpleNamespace(
                venture="career-pipeline",
                title="Ship 3 portfolio demos",
                level="unit",
                horizon="monthly",
                dry_run=True,
                json=False,
            )
            cmd_graph_scaffold_objective(args_dry, fake_k)
            self.assertFalse(any("OB-002" in p.name for p in (dirs["career"] / "objectives").glob("*.md")))

            args_real = SimpleNamespace(
                venture="career-pipeline",
                title="Ship 3 portfolio demos",
                level="unit",
                horizon="monthly",
                dry_run=False,
                json=False,
            )
            cmd_graph_scaffold_objective(args_real, fake_k)
            created = list((dirs["career"] / "objectives").glob("OB-002-*.md"))
            self.assertEqual(len(created), 1)
            text = created[0].read_text(encoding="utf-8")
            self.assertIn("state: draft", text)
            self.assertNotIn("state: approved", text)

    def test_adr_normalizer_detects_legacy_drift_and_fixes_copy(self):
        # Read-only check against real docs/decisions/ (must NOT mutate repo files!)
        results = adr_normalize.check_adr_dir(REPO_ROOT / "docs" / "decisions", fix=False)
        by_name = {r.path.name: r for r in results}
        ad6 = next(r for n, r in by_name.items() if n.startswith("AD-006"))
        ad8 = next(r for n, r in by_name.items() if n.startswith("AD-008"))
        self.assertFalse(ad6.ok)
        self.assertTrue(any("ID:" in m for m in ad6.issues))
        self.assertFalse(ad8.ok)
        self.assertTrue(any("ID:" in m for m in ad8.issues))

        with tempfile.TemporaryDirectory(prefix="holon-p3-adr-") as tmp:
            sample = Path(tmp) / "AD-009-sample.md"
            sample.write_text(
                '---\nID: "AD-009"\nTitle: "Sample"\nStatus: "Active"\n'
                'Waiver: "Temp waiver"\nWaiverExpires: "2026-01-01"\n---\n\n# Body\n',
                encoding="utf-8",
            )
            fixed_res = adr_normalize.check_adr_file(sample, fix=True, today=date(2026, 12, 19))
            self.assertTrue(fixed_res.fixed)
            new_text = sample.read_text(encoding="utf-8")
            self.assertIn('id: "AD-009"', new_text)
            self.assertIn('status: "active"', new_text)
            self.assertIn('waiver_expires: "2026-01-01"', new_text)
            # Expired waiver still detected after key normalization.
            recheck = adr_normalize.check_adr_file(sample, fix=False, today=date(2026, 12, 19))
            self.assertTrue(any("expired" in x for x in recheck.issues))

    def test_loader_reads_real_federated_index_db_ro(self):
        with tempfile.TemporaryDirectory(prefix="holon-p3-idx-") as tmp:
            home = Path(tmp)
            dirs = _build_aligned_fixture(home)
            # Build a real `.genome/index.db` in career-pipeline and verify loader uses mode=ro cleanly.
            genome_py = REPO_ROOT / "holon" / "vendor" / "genome.py"
            res = subprocess.run(
                [sys.executable, str(genome_py), "index"],
                cwd=dirs["career"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            idx = dirs["career"] / ".genome" / "index.db"
            self.assertTrue(idx.is_file())
            mtime_before = idx.stat().st_mtime_ns
            graph = loader.load_workspace_graph(home)
            self.assertTrue(any("federated 1 indexed repo" in n for n in graph.loader_notes))
            self.assertEqual(idx.stat().st_mtime_ns, mtime_before)


if __name__ == "__main__":
    unittest.main()
