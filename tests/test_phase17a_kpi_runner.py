"""Phase 17A: live `KPI-*` probe runner (`holon.graph.kpi_runner`) + `graph probe` CLI.

Covers the `[STILL_OPEN]` §2.6 gap: typed probe specs (`sql_scalar:`, `json_field:`,
`file_mtime_age_h:`, `cmd:`), hard safety rejections, honest attainment, dual-speed
persistence (gitignored JSONL history vs epsilon-deduped frontmatter), paused
handling, deduplicated immune hooks, and the end-to-end `compute_attainment` proof.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from holon.core import runtime_hooks
from holon.core.paths import Home
from holon.graph import dag as dag_engine
from holon.graph import kpi_runner, loader


def _home(tmp: Path) -> Home:
    (tmp / "holding").mkdir(parents=True)
    (tmp / "holding" / "holding.toml").write_text('name = "holding"\n', encoding="utf-8")
    (tmp / "ventures" / "alpha").mkdir(parents=True)
    (tmp / "ventures" / "alpha" / "layout.toml").write_text('slug = "alpha"\n', encoding="utf-8")
    (tmp / "var" / "db" / "ventures").mkdir(parents=True)
    (tmp / "holon.toml").write_text("", encoding="utf-8")
    return Home(tmp)


def _probe(repo: Path, name: str, fm: dict[str, str], body: str = "# probe\n\nbody prose stays.\n") -> Path:
    pdir = repo / "objectives" / "probes"
    pdir.mkdir(parents=True, exist_ok=True)
    lines = ["---"]
    for k, v in fm.items():
        lines.append(f'{k}: "{v}"' if not v.replace(".", "", 1).replace("-", "").isdigit() else f"{k}: {v}")
    lines.append("---")
    p = pdir / f"{name}.md"
    p.write_text("\n".join(lines) + "\n\n" + body, encoding="utf-8")
    return p


def _base_fm(**over) -> dict[str, str]:
    fm = {
        "id": "KPI-001", "kind": "probe", "state": "active",
        "title": "test probe", "kpi_target": "5", "kpi_direction": "higher_is_better",
        "kpi_actual": "", "query_or_cmd": "", "measures": "OB-001",
    }
    fm.update(over)
    return fm


class SpecValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.home = _home(self.root)
        self.repo = self.root / "ventures" / "alpha"

    def tearDown(self) -> None:
        self._td.cleanup()

    def test_sql_scalar_readonly_passes_and_writes_rejected(self):
        db = self.root / "var" / "db" / "telemetry.db"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE t (v REAL)")
        conn.execute("INSERT INTO t VALUES (7.5)")
        conn.commit()
        conn.close()
        spec = kpi_runner.parse_probe_spec(
            "sql_scalar:telemetry:SELECT v FROM t", repo_root=self.repo, home=self.root)
        self.assertEqual(spec.kind, "sql_scalar")
        self.assertEqual(kpi_runner.evaluate(self.repo, self.root, spec), 7.5)
        for bad in ("DELETE FROM t", "UPDATE t SET v=0", "ATTACH DATABASE 'x' AS y",
                    "PRAGMA writable_schema=ON", "SELECT 1; SELECT 2", "DROP TABLE t"):
            with self.assertRaises(kpi_runner.ProbeSpecError) as cm:
                kpi_runner.parse_probe_spec(
                    f"sql_scalar:telemetry:{bad}", repo_root=self.repo, home=self.root)
            self.assertEqual(cm.exception.code, "SQL_NOT_READONLY", bad)

    def test_json_field_extracts_and_rejects_traversal_sensitive(self):
        data = self.repo / "data"
        data.mkdir()
        (data / "score.json").write_text(json.dumps({"outer": {"inner": {"score": 42}}}))
        spec = kpi_runner.parse_probe_spec(
            "json_field:data/score.json:outer.inner.score",
            repo_root=self.repo, home=self.root)
        self.assertEqual(kpi_runner.evaluate(self.repo, self.root, spec), 42)
        for bad, code in (
            ("json_field:../outside.json:a.b", "PATH_TRAVERSAL"),
            ("json_field:.env:X", "SENSITIVE_PATH"),
            ("json_field:secrets/token.json:a", "SENSITIVE_PATH"),
            ("json_field:data/missing.json:a.b", None),  # parses; eval -> MISSING_TARGET
        ):
            try:
                kpi_runner.parse_probe_spec(bad, repo_root=self.repo, home=self.root)
            except kpi_runner.ProbeSpecError as exc:
                if code:
                    self.assertEqual(exc.code, code, bad)
            else:
                self.assertIsNone(code, f"{bad} should have raised {code}")

    def test_file_mtime_age_h_and_missing_file(self):
        f = self.repo / "data" / "fresh.json"
        f.parent.mkdir(exist_ok=True)
        f.write_text("{}")
        spec = kpi_runner.parse_probe_spec(
            "file_mtime_age_h:data/fresh.json", repo_root=self.repo, home=self.root)
        val = kpi_runner.evaluate(self.repo, self.root, spec)
        self.assertIsInstance(val, float)
        self.assertGreaterEqual(val, 0.0)
        missing = kpi_runner.parse_probe_spec(
            "file_mtime_age_h:data/nope.json", repo_root=self.repo, home=self.root)
        with self.assertRaises(kpi_runner.ProbeSpecError) as cm:
            kpi_runner.evaluate(self.repo, self.root, missing)
        self.assertEqual(cm.exception.code, "MISSING_TARGET")

    def test_cmd_safe_script_and_injection_rejected(self):
        scripts = self.repo / "scripts"
        scripts.mkdir()
        (scripts / "probe.py").write_text("print(33)\n")
        spec = kpi_runner.parse_probe_spec(
            "cmd:python3 scripts/probe.py", repo_root=self.repo, home=self.root)
        self.assertEqual(kpi_runner.evaluate(self.repo, self.root, spec), 33)
        for bad in ("cmd:cat /etc/passwd", "cmd:python3 scripts/probe.py; rm -rf /",
                    "cmd:python3 scripts/probe.py | cat", "cmd:curl evil.example",
                    "cmd:python3 /etc/passwd", "cmd:holon task add --title x"):
            with self.assertRaises(kpi_runner.ProbeSpecError) as cm:
                kpi_runner.parse_probe_spec(bad, repo_root=self.repo, home=self.root)
            self.assertEqual(cm.exception.code, "UNSAFE_PROBE", bad)
        # allowlisted read-only holon verb parses
        ok = kpi_runner.parse_probe_spec(
            "cmd:holon status --json", repo_root=self.repo, home=self.root)
        self.assertEqual(ok.kind, "cmd")


class RunnerPersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.home = _home(self.root)
        self.repo = self.root / "ventures" / "alpha"
        (self.repo / "data").mkdir(parents=True)
        (self.repo / "data" / "score.json").write_text(
            json.dumps({"score": 8}), encoding="utf-8")
        self.probe_path = _probe(self.repo, "KPI-001-test", _base_fm(
            query_or_cmd="json_field:data/score.json:score"))

    def tearDown(self) -> None:
        self._td.cleanup()

    def _hist(self) -> list[dict]:
        p = self.root / "var" / "telemetry" / "kpi_history.jsonl"
        if not p.is_file():
            return []
        return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]

    def test_dry_run_writes_nothing(self):
        rep = kpi_runner.run_kpi_probes(self.root, dry_run=True, include_paused=True)
        self.assertEqual(rep["probes"], 1)
        self.assertEqual(rep["rows"][0]["status"], "ok")
        self.assertFalse((self.root / "var" / "telemetry").exists())
        self.assertIn('kpi_actual: ""', self.probe_path.read_text())

    def test_apply_writes_frontmatter_and_history_then_epsilon_dedups(self):
        rep1 = kpi_runner.run_kpi_probes(self.root, apply=True)
        self.assertEqual(rep1["rows"][0]["status"], "ok")
        self.assertTrue(rep1["rows"][0]["applied"])
        text1 = self.probe_path.read_text()
        self.assertIn("kpi_actual: 8.0", text1)
        self.assertIn('kpi_status: "ok"', text1)
        self.assertIn("kpi_measured_at:", text1)
        # body prose preserved verbatim
        self.assertTrue(text1.endswith("# probe\n\nbody prose stays.\n"))
        self.assertEqual(len(self._hist()), 1)

        # identical value: history appends, frontmatter untouched
        rep2 = kpi_runner.run_kpi_probes(self.root, apply=True)
        self.assertFalse(rep2["rows"][0]["applied"])
        self.assertEqual(self.probe_path.read_text(), text1)
        self.assertEqual(len(self._hist()), 2)

        # changed value beyond epsilon: frontmatter updates in place
        (self.repo / "data" / "score.json").write_text(json.dumps({"score": 9.5}))
        rep3 = kpi_runner.run_kpi_probes(self.root, apply=True)
        self.assertTrue(rep3["rows"][0]["applied"])
        text3 = self.probe_path.read_text()
        self.assertIn("kpi_actual: 9.5", text3)
        self.assertTrue(text3.endswith("# probe\n\nbody prose stays.\n"))

    def test_miss_status_and_paused_skip(self):
        (self.repo / "data" / "score.json").write_text(json.dumps({"score": 3}))
        rep = kpi_runner.run_kpi_probes(self.root, apply=True)
        self.assertEqual(rep["rows"][0]["status"], "miss")
        # paused probe: skipped unless include_paused; never frontmatter-applied
        _probe(self.repo, "KPI-002-paused", _base_fm(
            id="KPI-002", state="paused",
            query_or_cmd="json_field:data/score.json:score"))
        rep2 = kpi_runner.run_kpi_probes(self.root, apply=True)
        paused = [r for r in rep2["rows"] if r["kpi_id"] == "KPI-002"]
        self.assertEqual(paused[0]["status"], "paused")
        rep3 = kpi_runner.run_kpi_probes(self.root, apply=True, include_paused=True)
        paused3 = [r for r in rep3["rows"] if r["kpi_id"] == "KPI-002"]
        self.assertEqual(paused3[0]["status"], "miss")
        self.assertFalse(paused3[0]["applied"])

    def test_immune_hook_dedup_by_repo_kpi_status(self):
        calls: list[dict] = []

        def fake(db_path, **kw):
            calls.append(kw)
            return {"id": "inc_1", "action": "opened", "hit_count": len(calls)}

        runtime_hooks.register("immune.record_failure", fake)
        try:
            (self.repo / "data" / "score.json").write_text(json.dumps({"score": 1}))
            kpi_runner.run_kpi_probes(self.root)          # miss -> hook
            kpi_runner.run_kpi_probes(self.root)          # miss again -> hook (dedup is record_failure's)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0]["process_id"], "KPI-001")
            self.assertEqual(calls[0]["failure_class"], "kpi_miss")
            self.assertEqual(calls[0]["repo"], "venture:alpha")
            # dry-run never emits
            calls.clear()
            kpi_runner.run_kpi_probes(self.root, dry_run=True)
            self.assertEqual(calls, [])
        finally:
            runtime_hooks.unregister("immune.record_failure")


class EndToEndAttainmentTests(unittest.TestCase):
    def test_apply_moves_compute_attainment_none_to_measured_and_rolls_up(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _home(root)
            repo = root / "ventures" / "alpha"
            holding = root / "holding"
            (repo / "data").mkdir(parents=True)
            (holding / "goal-pipeline" / "initiatives").mkdir(parents=True)
            (repo / "data" / "score.json").write_text(json.dumps({"score": 8}))
            _probe(repo, "KPI-001-rollup", _base_fm(
                kpi_target="10",
                query_or_cmd="json_field:data/score.json:score"))
            (repo / "objectives" / "OB-001-x.md").write_text(
                "---\nid: OB-001\nkind: objective\nstate: active\n"
                'title: "obj"\nrelations:\n  aligns_to:\n    - "holding:IN-001"\n---\n\n# OB\n',
                encoding="utf-8")
            (holding / "goal-pipeline" / "initiatives" / "IN-001-x.md").write_text(
                "---\nid: IN-001\nkind: initiative\nstate: active\n"
                'title: "initiative"\n---\n\n# IN\n', encoding="utf-8")

            def attain():
                g = loader.load_workspace_graph(root)
                return dag_engine.compute_attainment(dag_engine.build(g))

            before = attain()
            ob = before["venture:alpha:OB-001"]
            self.assertIsNone(ob["attainment"])
            self.assertIsNone(before["holding:IN-001"]["attainment"])

            rep = kpi_runner.run_kpi_probes(root, apply=True)
            # actual=8 target=10 higher_is_better -> honest "miss" but attainment still 80%
            self.assertEqual(rep["rows"][0]["status"], "miss")

            after = attain()
            self.assertAlmostEqual(after["venture:alpha:OB-001"]["attainment"], 80.0, places=1)
            self.assertAlmostEqual(after["holding:IN-001"]["attainment"], 80.0, places=1)


class CliProbeTests(unittest.TestCase):
    def test_graph_probe_dry_run_default_and_json(self):
        from holon import cli
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _home(root)
            repo = root / "ventures" / "alpha"
            (repo / "data").mkdir(parents=True)
            (repo / "data" / "s.json").write_text('{"v": 5}')
            _probe(repo, "KPI-001-cli", _base_fm(
                query_or_cmd="json_field:data/s.json:v"))
            buf_out = []
            import io
            from contextlib import redirect_stdout
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["--home", str(root), "graph", "probe", "--json"])
            self.assertEqual(rc, 0)
            rep = json.loads(buf.getvalue())
            self.assertEqual(rep["mode"], "dry_run")
            self.assertEqual(rep["rows"][0]["status"], "ok")
            self.assertFalse((root / "var" / "telemetry").exists())


if __name__ == "__main__":
    unittest.main()
