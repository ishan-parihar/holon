"""Phase 23A: KPI Probing v2 — `stale_after_h` decay, `kpi_series.db`, hysteresis,
metric-triad metadata, `GAP_UNMEASURED`, board KPI health, compact-index headroom.

Extends Phase 17A (`tests/test_phase17a_kpi_runner.py`): the runner gains a
derived SQLite time-series, freshness decay with tier defaults, and
consecutive-miss hysteresis — all opt-in via the new frontmatter fields so
17A probes keep their exact behaviour.
"""

from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon import cli
from holon.core import runtime_hooks
from holon.core.paths import Home
from holon.graph import dag as dag_engine
from holon.graph import kpi_runner, loader
from holon.planes.governance import board
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture


def _home(tmp: Path) -> Home:
    (tmp / "holding").mkdir(parents=True)
    (tmp / "holding" / "holding.toml").write_text('name = "holding"\n', encoding="utf-8")
    (tmp / "ventures" / "alpha").mkdir(parents=True)
    (tmp / "ventures" / "alpha" / "layout.toml").write_text('slug = "alpha"\n', encoding="utf-8")
    (tmp / "var" / "db" / "ventures").mkdir(parents=True)
    (tmp / "holon.toml").write_text("", encoding="utf-8")
    return Home(tmp)


def _probe(repo: Path, name: str, fm: dict, body: str = "# probe\n\nbody.\n") -> Path:
    pdir = repo / "objectives" / "probes"
    pdir.mkdir(parents=True, exist_ok=True)
    lines = ["---"]
    for k, v in fm.items():
        lines.append(f'{k}: "{v}"' if not str(v).replace(".", "", 1).replace("-", "").isdigit() else f"{k}: {v}")
    lines.append("---")
    p = pdir / f"{name}.md"
    p.write_text("\n".join(lines) + "\n\n" + body, encoding="utf-8")
    return p


def _base_fm(**over) -> dict:
    fm = {
        "id": "KPI-001", "kind": "probe", "state": "active",
        "title": "test probe", "kpi_target": "10", "kpi_direction": "higher_is_better",
        "kpi_actual": "", "query_or_cmd": "", "measures": "OB-001",
    }
    fm.update(over)
    return fm


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class StaleAfterHTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.home = _home(self.root)
        self.repo = self.root / "ventures" / "alpha"
        (self.repo / "data").mkdir(parents=True)

    def tearDown(self) -> None:
        self._td.cleanup()

    def _expired_probe(self, **over) -> Path:
        old = _iso(datetime.now(timezone.utc) - timedelta(hours=10))
        return _probe(self.repo, "KPI-001-stale", _base_fm(
            query_or_cmd="json_field:data/missing.json:score",
            kpi_actual="8", kpi_measured_at=old, **over))

    def test_explicit_stale_after_h_flips_error_to_stale_and_voids_attainment(self):
        self._expired_probe(stale_after_h="1")
        rep = kpi_runner.run_kpi_probes(self.root)
        row = rep["rows"][0]
        self.assertEqual(row["status"], "stale")
        self.assertIsNone(row["attainment"])
        self.assertEqual(row["detail"]["stale_after_h"], 1.0)

    def test_tier_defaults_drive_staleness(self):
        # T2 (36h) with a 10h-old reading is NOT stale; T1 (2h) is.
        self._expired_probe(tier="T2")
        rep = kpi_runner.run_kpi_probes(self.root)
        self.assertEqual(rep["rows"][0]["status"], "error")
        # rewrite the same probe as T1
        for p in (self.repo / "objectives" / "probes").glob("KPI-*.md"):
            p.unlink()
        self._expired_probe(tier="T1")
        rep = kpi_runner.run_kpi_probes(self.root)
        self.assertEqual(rep["rows"][0]["status"], "stale")

    def test_fresh_reading_supersedes_expired_persisted_one(self):
        (self.repo / "data" / "score.json").write_text(json.dumps({"score": 8}))
        old = _iso(datetime.now(timezone.utc) - timedelta(hours=10))
        _probe(self.repo, "KPI-001-fresh", _base_fm(
            query_or_cmd="json_field:data/score.json:score",
            kpi_actual="1", kpi_measured_at=old, stale_after_h="1"))
        rep = kpi_runner.run_kpi_probes(self.root, apply=True)
        row = rep["rows"][0]
        self.assertEqual(row["status"], "miss")          # 8 < 10, but the reading is FRESH
        self.assertIsNotNone(row["attainment"])

    def test_metadata_parsed_into_row_detail(self):
        (self.repo / "data" / "score.json").write_text(json.dumps({"score": 9}))
        _probe(self.repo, "KPI-001-meta", _base_fm(
            query_or_cmd="json_field:data/score.json:score",
            tier="T3", metric_role="counter", miss_threshold_k="2"))
        rep = kpi_runner.run_kpi_probes(self.root)
        det = rep["rows"][0]["detail"]
        self.assertEqual(det["tier"], "T3")
        self.assertEqual(det["metric_role"], "counter")

    def test_defaults_are_honest_when_omitted(self):
        (self.repo / "data" / "score.json").write_text(json.dumps({"score": 9}))
        _probe(self.repo, "KPI-001-defaults", _base_fm(
            query_or_cmd="json_field:data/score.json:score"))
        rep = kpi_runner.run_kpi_probes(self.root)
        det = rep["rows"][0]["detail"]
        self.assertEqual(det["tier"], "T1")             # honest default
        self.assertIsNone(det["metric_role"])           # undeclared stays None


class SeriesStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.home = _home(self.root)
        self.repo = self.root / "ventures" / "alpha"
        (self.repo / "data").mkdir(parents=True)
        (self.repo / "data" / "score.json").write_text(json.dumps({"score": 4}))
        self.probe = _probe(self.repo, "KPI-001-series", _base_fm(
            query_or_cmd="json_field:data/score.json:score"))

    def tearDown(self) -> None:
        self._td.cleanup()

    def _db(self) -> Path:
        return self.root / "var" / "telemetry" / "kpi_series.db"

    def test_series_db_created_with_wal_full_and_busy_timeout(self):
        kpi_runner.run_kpi_probes(self.root)
        self.assertTrue(self._db().is_file())
        # busy_timeout is per-connection: assert it on the runner's own connect.
        conn = kpi_runner._series_connect(self.root)
        self.assertIsNotNone(conn)
        try:
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(conn.execute("PRAGMA synchronous").fetchone()[0], 2)  # FULL
            self.assertEqual(conn.execute("PRAGMA busy_timeout").fetchone()[0], 30000)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(kpi_samples)")}
            self.assertTrue({"id", "ts", "repo", "kpi_id", "tier", "measures",
                             "actual", "target", "status", "duration_ms",
                             "error_code"} <= cols)
        finally:
            conn.close()

    def test_dry_run_writes_no_series(self):
        kpi_runner.run_kpi_probes(self.root, dry_run=True)
        self.assertFalse((self.root / "var" / "telemetry").exists())

    def test_trend_exact_7d_delta_and_misses(self):
        kpi_runner.run_kpi_probes(self.root)                       # actual 4 -> miss
        (self.repo / "data" / "score.json").write_text(json.dumps({"score": 6}))
        kpi_runner.run_kpi_probes(self.root)                       # actual 6 -> miss
        (self.repo / "data" / "score.json").write_text(json.dumps({"score": 12}))
        kpi_runner.run_kpi_probes(self.root)                       # actual 12 -> ok
        tr = kpi_runner.get_kpi_trend(self.root, "venture:alpha", "KPI-001", window_days=7)
        self.assertEqual(tr["samples"], 3)
        self.assertEqual(tr["delta"], 6.0)                          # 12 - 6 exact
        self.assertEqual(tr["latest"]["actual"], 12.0)
        self.assertEqual(tr["prev"]["actual"], 6.0)
        self.assertEqual(tr["consecutive_misses"], 0)               # ok broke the run

    def test_trend_missing_db_is_honest_empty(self):
        tr = kpi_runner.get_kpi_trend(self.root, "venture:alpha", "KPI-001")
        self.assertEqual(tr["samples"], 0)
        self.assertIsNone(tr["delta"])
        self.assertIsNone(tr["latest"])

    def test_ttl_prunes_expired_samples(self):
        kpi_runner.run_kpi_probes(self.root)
        conn = sqlite3.connect(str(self._db()))
        try:
            old_ts = _iso(datetime.now(timezone.utc) - timedelta(days=200))
            conn.execute(
                "INSERT INTO kpi_samples(ts,repo,kpi_id,status,actual)"
                " VALUES(?,?,?,?,?)", (old_ts, "venture:alpha", "KPI-001", "ok", 1.0))
            conn.commit()
            n = conn.execute("SELECT COUNT(*) FROM kpi_samples").fetchone()[0]
            self.assertEqual(n, 2)
        finally:
            conn.close()
        kpi_runner.run_kpi_probes(self.root)   # insert prunes ts < now-180d
        conn = sqlite3.connect(str(self._db()))
        try:
            rows = conn.execute(
                "SELECT ts FROM kpi_samples WHERE kpi_id='KPI-001' ORDER BY ts").fetchall()
            self.assertEqual(len(rows), 2)     # 2 fresh runs; the 200d row is gone
            self.assertTrue(all(not r[0].startswith(old_ts[:10]) for r in rows))
        finally:
            conn.close()


class HysteresisTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.home = _home(self.root)
        self.repo = self.root / "ventures" / "alpha"
        (self.repo / "data").mkdir(parents=True)
        (self.repo / "data" / "score.json").write_text(json.dumps({"score": 1}))

    def tearDown(self) -> None:
        self._td.cleanup()

    def test_t1_k3_no_incident_until_third_miss_then_auto_resolves(self):
        _probe(self.repo, "KPI-001-hyst", _base_fm(
            query_or_cmd="json_field:data/score.json:score", tier="T1"))
        calls: list[dict] = []
        resolves: list[dict] = []

        def fake_fail(db_path, **kw):
            calls.append(kw)
            return {"id": "inc", "action": "opened"}

        def fake_resolve(db_path, **kw):
            resolves.append(kw)
            return {"resolved": 1}

        runtime_hooks.register("immune.record_failure", fake_fail)
        runtime_hooks.register("immune.resolve_process", fake_resolve)
        try:
            r1 = kpi_runner.run_kpi_probes(self.root)
            r2 = kpi_runner.run_kpi_probes(self.root)
            r3 = kpi_runner.run_kpi_probes(self.root)
            self.assertEqual(r1["rows"][0]["consecutive_misses"], 1)
            self.assertEqual(r2["rows"][0]["consecutive_misses"], 2)
            self.assertEqual(r3["rows"][0]["consecutive_misses"], 3)
            self.assertEqual(len(calls), 1, "T1 k=3 must not fire on miss #1 or #2")
            self.assertEqual(calls[0]["process_id"], "KPI-001")
            self.assertEqual(calls[0]["failure_class"], "kpi_miss")
            # recovery to ok auto-resolves the kpi_* incidents for THIS probe
            (self.repo / "data" / "score.json").write_text(json.dumps({"score": 50}))
            r4 = kpi_runner.run_kpi_probes(self.root)
            self.assertEqual(r4["rows"][0]["status"], "ok")
            self.assertEqual(r4["rows"][0]["consecutive_misses"], 0)
            self.assertEqual(len(resolves), 1)
            self.assertEqual(resolves[0]["process_id"], "KPI-001")
        finally:
            runtime_hooks.unregister("immune.record_failure")
            runtime_hooks.unregister("immune.resolve_process")

    def test_explicit_miss_threshold_k_overrides_tier(self):
        _probe(self.repo, "KPI-001-thr", _base_fm(
            query_or_cmd="json_field:data/score.json:score",
            tier="T3", miss_threshold_k="2"))  # T3 default is 1; explicit 2 wins
        calls: list[dict] = []

        def fake_fail(db_path, **kw):
            calls.append(kw)
            return {"id": "inc"}

        runtime_hooks.register("immune.record_failure", fake_fail)
        try:
            kpi_runner.run_kpi_probes(self.root)
            self.assertEqual(len(calls), 0, "k=2 must not fire on first miss")
            kpi_runner.run_kpi_probes(self.root)
            self.assertEqual(len(calls), 1, "k=2 fires on second consecutive miss")
        finally:
            runtime_hooks.unregister("immune.record_failure")

    def test_undeclared_tier_keeps_phase17a_emit_every_failure(self):
        _probe(self.repo, "KPI-001-legacy", _base_fm(
            query_or_cmd="json_field:data/score.json:score"))
        calls: list[dict] = []

        def fake_fail(db_path, **kw):
            calls.append(kw)
            return {"id": "inc"}

        runtime_hooks.register("immune.record_failure", fake_fail)
        try:
            kpi_runner.run_kpi_probes(self.root)
            kpi_runner.run_kpi_probes(self.root)
            self.assertEqual(len(calls), 2, "no tier/miss_threshold_k -> legacy behaviour")
        finally:
            runtime_hooks.unregister("immune.record_failure")


class GapUnmeasuredTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.home = _home(self.root)
        self.repo = self.root / "ventures" / "alpha"

    def tearDown(self) -> None:
        self._td.cleanup()

    def _ob(self, oid: str, state: str, extra: str = "") -> None:
        p = self.repo / "objectives" / f"{oid}-x.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            f'---\nid: {oid}\nkind: objective\nstate: {state}\n'
            f'title: "obj {oid}"\nlevel: unit\n{extra}---\n\n# OB\n',
            encoding="utf-8")

    def _findings(self):
        g = loader.load_workspace_graph(self.root)
        return dag_engine.dag_findings(dag_engine.build(g))

    def test_gaps_for_approved_and_active_but_not_draft(self):
        self._ob("OB-001", "approved")                      # 0 KPIs
        self._ob("OB-002", "active")                        # only a paused KPI
        _probe(self.repo, "KPI-002-paused", _base_fm(
            id="KPI-002", state="paused", measures="OB-002",
            query_or_cmd="json_field:data/x.json:v"))
        self._ob("OB-003", "draft")                         # draft: never fires
        _probe(self.repo, "KPI-003-paused", _base_fm(
            id="KPI-003", state="paused", measures="OB-003",
            query_or_cmd="json_field:data/x.json:v"))
        gaps = [f for f in self._findings() if f.code == "GAP_UNMEASURED"]
        ents = {f.entity_id for f in gaps}
        self.assertIn("venture:alpha:OB-001", ents)
        self.assertIn("venture:alpha:OB-002", ents)
        self.assertNotIn("venture:alpha:OB-003", ents)
        self.assertTrue(all(f.severity == "warning" for f in gaps
                            if f.entity_id != "venture:alpha:OB-003"))

    def test_measured_ob_does_not_fire_but_triad_gap_is_noted(self):
        (self.repo / "data").mkdir(parents=True)
        (self.repo / "data" / "score.json").write_text(json.dumps({"score": 9}))
        self._ob("OB-010", "approved")
        _probe(self.repo, "KPI-010-ok", _base_fm(
            id="KPI-010", measures="OB-010",
            query_or_cmd="json_field:data/score.json:score",
            kpi_actual="9", kpi_status="ok", kpi_measured_at=_iso(datetime.now(timezone.utc))))
        gaps = [f for f in self._findings() if f.code == "GAP_UNMEASURED"]
        warns = [f for f in gaps if f.severity == "warning"]
        infos = [f for f in gaps if f.category == "metric_triad_gaps"]
        self.assertEqual(warns, [], "a measured OB is not GAP_UNMEASURED")
        self.assertEqual(len(infos), 1, "outcome OB without counter KPI -> triad note")
        # declaring a counter-role guardrail KPI silences the triad note
        _probe(self.repo, "KPI-011-counter", _base_fm(
            id="KPI-011", measures="OB-010", metric_role="counter",
            query_or_cmd="json_field:data/score.json:score",
            kpi_actual="9", kpi_status="ok", kpi_measured_at=_iso(datetime.now(timezone.utc))))
        gaps2 = [f for f in self._findings() if f.code == "GAP_UNMEASURED"]
        self.assertEqual(gaps2, [])

    def test_stale_probe_reading_is_honest_na_in_attainment(self):
        (self.repo / "data").mkdir(parents=True)
        (self.repo / "data" / "score.json").write_text(json.dumps({"score": 9}))
        self._ob("OB-020", "active")
        _probe(self.repo, "KPI-020-stale", _base_fm(
            id="KPI-020", measures="OB-020", kpi_target="10",
            query_or_cmd="json_field:data/score.json:score",
            kpi_actual="10", kpi_status="stale",
            kpi_measured_at=_iso(datetime.now(timezone.utc))))
        g = loader.load_workspace_graph(self.root)
        att = dag_engine.compute_attainment(dag_engine.build(g))
        ob = att["venture:alpha:OB-020"]
        self.assertIsNone(ob["attainment"], "stale KPI must not coast attainment")
        self.assertEqual(ob["status"], "unmeasured")
        self.assertEqual(ob["kpi_states"], {"stale": 1})


class BoardPackKpiTests(unittest.TestCase):
    def test_board_pack_renders_kpi_health_trends_and_gaps(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            init_workspace(home)
            v = scaffold_venture(home, "alpha")
            (v / "data" / "score.json").write_text(json.dumps({"score": 4}))
            _probe(v, "KPI-001-board", _base_fm(
                measures="OB-001", kpi_target="10",
                query_or_cmd="json_field:data/score.json:score",
                tier="T1", metric_role="counter"))
            _probe(v, "KPI-002-board", _base_fm(
                id="KPI-002", measures="OB-001", kpi_target="100",
                query_or_cmd="json_field:data/score.json:score",
                tier="T1", metric_role="leading"))
            (v / "objectives" / "OB-001-x.md").write_text(
                '---\nid: OB-001\nkind: objective\nstate: approved\n'
                'title: "board obj"\nlevel: unit\ntrack: outcome\n---\n\n# OB\n',
                encoding="utf-8")
            (v / "objectives" / "OB-002-x.md").write_text(
                '---\nid: OB-002\nkind: objective\nstate: approved\n'
                'title: "hygiene obj"\nlevel: unit\ntrack: hygiene\n---\n\n# OB\n',
                encoding="utf-8")
            kpi_runner.run_kpi_probes(home, apply=True)             # sample 1: both miss
            (v / "data" / "score.json").write_text(json.dumps({"score": 12}))
            kpi_runner.run_kpi_probes(home, apply=True)             # KPI-001 ok, KPI-002 miss

            pack = board.generate_board_pack(home, budget_chars=24000)
            md = pack["markdown"]
            self.assertLessEqual(len(md), 24000)
            self.assertIn("KPI health:", md)
            self.assertIn("ok=1", md)
            self.assertIn("miss=1", md)
            self.assertIn("7d KPI deltas", md)
            self.assertIn("Δ7d=+8.00", md)
            self.assertIn("GAP_UNMEASURED", md)          # OB-002: approved, 0 KPIs
            self.assertIn("OB tracks:", md)
            self.assertIn("outcome=1", md)
            self.assertIn("hygiene=1", md)
            bp = pack["board_pack"]
            self.assertEqual(bp["dag"]["kpi_health"]["ok"], 1)
            self.assertEqual(bp["dag"]["kpi_health"]["miss"], 1)
            self.assertEqual(bp["dag"]["unmeasured_gaps"], 1)


class CompactIndexHeadroomTests(unittest.TestCase):
    def test_compact_index_under_6750_bytes(self):
        full = cli.manifest(include_globals=True)
        compact = cli._compact_manifest(full)
        blob = json.dumps(compact, ensure_ascii=False, default=str, separators=(",", ":"))
        self.assertLessEqual(len(blob), 6_750, f"compact index is {len(blob)} B (> 6,750 B)")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--home", tempfile.mkdtemp(), "help", "--compact", "--json"])
        self.assertEqual(rc, 0)
        self.assertLessEqual(len(buf.getvalue().encode()), 6_750)


if __name__ == "__main__":
    unittest.main()
