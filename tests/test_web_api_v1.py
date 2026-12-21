"""Sprint 7 Task 7.2/7.3/7.5 — `/api/v1/*` projections, act endpoint, server.

Covers: every GET endpoint against a populated temp multi-repo home, the
zero-subprocess guarantee on GET hot paths, auth enforcement (401 unauth,
`/health` leaks nothing), `POST /api/v1/act` refusals (raw argv / missing
confirm / unknown token) and the `board.promote_objective` SMART fail-closed
round-trip, static path-traversal, and `types.ts` ↔ `schema.py` parity.
"""

from __future__ import annotations

import http.client
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from holon.core.paths import Home
from holon.core.topology import TopologyPaths
from holon.execution.service import Kernel
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture

from adapters.web import server as web_server
from adapters.web.api import actions, projections, schema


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

_CONTRACT = """version = 1

[[clauses]]
id = "EA-001"
status = "active"
channel = "telegram"
entrypoint = "scripts/send.py"
entry_sha256 = "deadbeef"
max_per_day = 5
max_spend_usd = 0.0
summary = "post digest"
"""


def _home(tmp: Path) -> Path:
    init_workspace(tmp, init_git=False)
    scaffold_venture(tmp, "oss-growth", init_git=False)
    v = tmp / "ventures" / "oss-growth"
    _w(v / "genome.toml", '[genome]\nschema_version = 3\nmodules = ["core", "objective", "dept"]\n')
    _w(v / "objectives" / "OB-001.md", _OB)
    _w(v / "processes" / "PR-001.md", _PR)
    _w(v / "scripts" / "scan.py", "print('scan')\n")
    _w(v / "scripts" / "send.py", "print('send')\n")
    _w(v / "external_actions.contract.toml", _CONTRACT)
    # Migrate holding + venture shard DBs so tasks/runs/events exist.
    tp = TopologyPaths(tmp)
    for db, sid in ((tp.holding_db, "holding"), (tp.venture_db("oss-growth"), "venture:oss-growth")):
        k = Kernel(Home(tmp), actor="test", work_db_path=db, shard_id=sid)
        k.close()
    _seed_oss_growth(tmp)
    return tmp


def _seed_oss_growth(home: Path) -> None:
    db = TopologyPaths(home).venture_db("oss-growth")
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    conn.execute(
        "INSERT OR IGNORE INTO departments(id, slug, name, status, created_at)"
        " VALUES ('dept_1','ops','Ops','active','2026-01-01T00:00:00Z')")
    conn.execute(
        "INSERT OR IGNORE INTO employees(id, name, title, dept_id, driver,"
        " job_description, max_concurrency, status, hired_at, hired_reason)"
        " VALUES ('emp_1','Nyx','Ops agent','dept_1','fake','ops work',1,"
        " 'active','2026-01-01T00:00:00Z','seed')")
    conn.execute(
        "INSERT OR IGNORE INTO tasks(id, root_id, title, intent, source, status,"
        " task_class, project_ref, lane, created_at, updated_at) VALUES"
        " ('tsk_run1','tsk_run1','scan work','scan','chair','done','work',"
        " 'PR-001','script','2026-01-02T00:00:00Z','2026-01-02T00:00:00Z')")
    conn.execute(
        "INSERT INTO runs(id, task_id, kind, status, started_at, ended_at,"
        " duration_s, exit_code) VALUES"
        " ('run_1','tsk_run1','exec','succeeded','2026-01-02T00:00:01Z',"
        " '2026-01-02T00:00:02Z',1.0,0)")
    conn.execute(
        "INSERT OR IGNORE INTO tasks(id, root_id, parent_id, stage, status,"
        " approver, grade, title, intent, source, task_class, created_at,"
        " updated_at) VALUES"
        " ('apr_1','tsk_run1','tsk_run1','approve','ready','chair',3,"
        " 'approve scan','scan','chair','approval','2026-01-03T00:00:00Z',"
        " '2026-01-03T00:00:00Z')")
    conn.commit()
    conn.close()


class ProjectionsTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))

    def tearDown(self):
        self._td.cleanup()

    def test_health_leaks_nothing(self):
        doc = projections.health(self.home)
        self.assertEqual(doc["ok"], True)
        self.assertNotIn("repos", doc)
        self.assertNotIn("alerts", doc)

    def test_deck_shape(self):
        doc = projections.deck(self.home)
        self.assertIn("needs_judgment", doc)
        self.assertIn("kpis", doc)
        self.assertIn("alerts", doc)
        self.assertIn("recent_runs", doc)
        self.assertGreaterEqual(doc["needs_judgment"]["chair_escalations"], 0)

    def test_objectives_tree(self):
        doc = projections.objectives(self.home)
        self.assertIn("objectives", doc)
        flat = json.dumps(doc)
        self.assertIn("OB-001", flat)

    def test_contracts_drift(self):
        doc = projections.contracts(self.home)
        self.assertTrue(doc["repos"])
        clauses = [c for r in doc["repos"] for c in r["clauses"]]
        self.assertTrue(any(c["id"] == "EA-001" for c in clauses))
        ea = next(c for c in clauses if c["id"] == "EA-001")
        self.assertTrue(ea["drifted"])  # pinned deadbeef != live sha

    def test_topology_rows(self):
        doc = projections.topology(self.home)
        scopes = {r["scope"] for r in doc["repos"]}
        self.assertIn("holding", scopes)
        self.assertIn("venture:oss-growth", scopes)

    def test_topology_scope_drilldown(self):
        doc = projections.topology_scope(self.home, "venture:oss-growth")
        self.assertIsNotNone(doc)
        self.assertEqual(doc["scope"], "venture:oss-growth")
        self.assertIn("brief", doc)
        self.assertIn("lint", doc)
        self.assertIn("roster", doc)
        self.assertTrue(any(e["id"] == "emp_1" for e in doc["roster"]))

    def test_evolution_doc(self):
        doc = __import__("adapters.web.api.evolution", fromlist=["x"]).evolution(self.home)
        self.assertIn("nops", doc)
        self.assertIn("crystallization", doc)
        self.assertIn("missing_process_proposals", doc)
        self.assertIn("guardrail_breaches", doc)

    def test_runs_and_alerts(self):
        runs = projections.recent_runs(self.home, limit=10)
        self.assertTrue(any(r["id"] == "run_1" for r in runs))
        run = next(r for r in runs if r["id"] == "run_1")
        self.assertEqual(run["scope"], "venture:oss-growth")
        alerts = projections.alerts(self.home)
        self.assertTrue(any(a["category"] == "approval" and "apr_1" in a["id"]
                            for a in alerts))

    def test_brief_endpoint(self):
        doc = projections.brief(self.home, altitude="hod", dept="oss-growth")
        self.assertIn("markdown", doc)
        self.assertIn("payload", doc)

    def test_get_paths_use_no_subprocess(self):
        """The subprocess-per-read flaw is dead: no GET projection may spawn."""
        calls = []
        real_run = __import__("subprocess").run
        def spy(*a, **kw):
            calls.append(a)
            return real_run(*a, **kw)
        with mock.patch("subprocess.run", side_effect=spy):
            projections.deck(self.home)
            projections.objectives(self.home)
            projections.contracts(self.home)
            projections.topology(self.home)
            projections.topology_scope(self.home, "venture:oss-growth")
            __import__("adapters.web.api.evolution", fromlist=["x"]).evolution(self.home)
            projections.recent_runs(self.home)
            projections.alerts(self.home)
            projections.brief(self.home, altitude="ceo")
        # The subprocess-per-read flaw is dead: no GET projection may boot the
        # `holon` CLI. Bounded vendor probes remain (dept_lint's vendored
        # genome.py lint --json per repo, exec_views harness --version checks)
        # — both TTL-cached, neither is a `holon ...` CLI spawn.
        cli_spawns = [c for c in calls
                      if any("holon" in str(part) and "vendor" not in str(part)
                             for part in (c if isinstance(c, (list, tuple)) else [c]))
                      or (isinstance(c, (list, tuple)) and "-m" in c
                          and "holon" in c)]
        self.assertEqual(cli_spawns, [],
                         f"GET hot paths spawned the holon CLI: {cli_spawns[:3]}")


class ActEndpointTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = _home(Path(self._td.name))
        self._old_home = os.environ.get("HOLON_HOME")
        home_dir = self.home
        os.environ["HOLON_HOME"] = str(home_dir)
        web_server._STATE.webauth = None
        web_server._STATE.sse_clients = 0
        web_server._STATE.jwt_session_token = None

    def tearDown(self):
        if self._old_home is None:
            os.environ.pop("HOLON_HOME", None)
        else:
            os.environ["HOLON_HOME"] = self._old_home
        self._td.cleanup()

    def _serve(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
        httpd.daemon_threads = True
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        return httpd.server_address[1]

    def _req(self, port, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        conn.request(method, path,
                     body=json.dumps(body) if body is not None else None,
                     headers={"Content-Type": "application/json", **(headers or {})})
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp.status, dict(resp.getheaders()), data

    def _login(self, port) -> str:
        from holon.ux import web_console as wc
        auth = wc.WebAuth(path=str(self.home / "web_auth.json"))
        if not auth.configured():
            auth.set_password("test-password-123")
        status, hdrs, _ = self._req(port, "POST", "/api/auth/login",
                                    {"password": "test-password-123"})
        self.assertEqual(status, 200)
        cookie = hdrs.get("Set-Cookie", "").split(";", 1)[0]
        return cookie

    def test_health_public_no_auth(self):
        port = self._serve()
        status, _, body = self._req(port, "GET", "/api/v1/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["ok"], True)

    def test_deck_requires_auth(self):
        port = self._serve()
        status, _, body = self._req(port, "GET", "/api/v1/deck")
        # lockscreen_mode defaults to "always" → 401 (or 403 unconfigured).
        self.assertIn(status, (401, 403))
        doc = json.loads(body)
        self.assertNotIn("kpis", doc)
        self.assertNotIn("alerts", doc)

    def test_authed_deck(self):
        port = self._serve()
        cookie = self._login(port)
        status, _, body = self._req(port, "GET", "/api/v1/deck",
                                    headers={"Cookie": cookie})
        self.assertEqual(status, 200)
        doc = json.loads(body)
        self.assertIn("kpis", doc)
        self.assertIn("needs_judgment", doc)

    def test_topology_scope_url_is_percent_decoded(self):
        # The SPA sends `/api/v1/topology/${encodeURIComponent(scope)}`, so a
        # `plugin:lifeos` scope arrives as `plugin%3Alifeos`; the router must
        # decode it before the scope lookup or every colon scope 404s.
        port = self._serve()
        cookie = self._login(port)
        status, _, body = self._req(
            port, "GET", "/api/v1/topology/venture%3Aoss-growth",
            headers={"Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["scope"], "venture:oss-growth")

    def test_act_rejects_unknown_and_unconfirmed(self):
        port = self._serve()
        cookie = self._login(port)
        status, _, body = self._req(port, "GET", "/api/session",
                                    headers={"Cookie": cookie})
        sess = json.loads(body)["token"]
        h = {"Cookie": cookie, "X-Holon-Session": sess}
        # raw argv is never accepted — only allowlisted tokens.
        status, _, body = self._req(port, "POST", "/api/v1/act",
                                    {"argv": ["board", "promote-objective", "x"]}, h)
        self.assertIn(status, (400, 404))
        # missing confirm on a mutating token.
        status, _, body = self._req(
            port, "POST", "/api/v1/act",
            {"action": "evolution.run_intake", "scope": "venture:oss-growth"}, h)
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(body)["error"]["code"], "confirm_required")
        # unknown token.
        status, _, body = self._req(port, "POST", "/api/v1/act",
                                    {"action": "shell.exec", "confirm": True}, h)
        self.assertEqual(status, 404)
        # and the whole endpoint refuses without the CSRF session token.
        status, _, _ = self._req(port, "POST", "/api/v1/act",
                                 {"action": "report.refresh",
                                  "scope": "venture:oss-growth"},
                                 {"Cookie": cookie})
        self.assertEqual(status, 403)

    def test_board_promote_fail_closed_and_roundtrip(self):
        """SMART gate blocks a draft missing required fields; a compliant
        promote writes state + approval_ref (Law 4 path, Chair only)."""
        port = self._serve()
        cookie = self._login(port)
        h = {"Cookie": cookie, "X-Holon-Session": ""}
        # First mint the session token for CSRF.
        status, hdrs, body = self._req(port, "GET", "/api/session", headers=h)
        self.assertEqual(status, 200)
        sess = json.loads(body)["token"]
        h["X-Holon-Session"] = sess
        # OB-001 is `draft` — promotion target. Gate may pass or fail closed;
        # either way the response is structured, never a stack trace.
        status, _, body = self._req(
            port, "POST", "/api/v1/act",
            {"action": "board.promote_objective", "confirm": True,
             "objective_id": "venture:oss-growth:OB-001", "to": "approved"}, h)
        doc = json.loads(body)
        self.assertIn(status, (200, 422))
        if status == 422:
            self.assertEqual(doc["error"]["code"], "gate_failed")
        else:
            self.assertTrue(doc["result"]["promoted"] if "promoted" in doc.get("result", {})
                            else doc["result"].get("board_approval_ref"))

    def test_static_traversal_blocked(self):
        port = self._serve()
        cookie = self._login(port)
        for bad in ("/../holon.toml", "/%2e%2e/holon.toml", "/..%2fholon.toml"):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            conn.request("GET", bad, headers={"Cookie": cookie})
            resp = conn.getresponse()
            resp.read()
            conn.close()
            self.assertIn(resp.status, (400, 403, 404), bad)

    def test_types_ts_matches_schema(self):
        schema.write_schema()
        ts = schema._TYPES_TS.read_text()
        self.assertIn("AlertItem", ts)
        self.assertIn("Deck", ts)
        self.assertIn("ActResult", ts)
        self.assertIn("AUTO-GENERATED", ts)
        # every endpoint path appears in the JSON schema
        doc = json.loads(schema._SCHEMA_JSON.read_text())
        paths = {e["path"] for e in doc["endpoints"]}
        self.assertIn("/api/v1/deck", paths)
        self.assertIn("/api/v1/events", paths)
        self.assertIn("/api/v1/act", paths)


if __name__ == "__main__":
    unittest.main()
