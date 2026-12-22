"""Sprint 8 Task 8.5 — the final red-team soak.

End-to-end invariants across the whole v2 surface, at the level a hostile
client or a scoped employee could actually reach:

* Web/SSE: 16 concurrent streams accepted, the 17th cleanly refused, a
  disconnect frees its slot; a stale `Last-Event-ID` gets an explicit
  `resync`; `POST /api/v1/act` refuses invalid JSON, oversized bodies, raw
  argv injection, path traversal, missing `confirm`, and a spoofed `Host`;
  unauthenticated `/api/v1/events` never sees a byte of the stream.
* Cross-tenant: an employee scoped to `venture:oss-growth` cannot write the
  denied surfaces of `venture:trading-ops`, `holding`, or its own
  `objectives/`/`external_actions.contract.toml`, and `..`/absolute escapes
  fail closed.
* Metric parity: `brief`, dept report, process report, `/api/v1/deck`, and
  `/api/v1/topology` agree EXACTLY (the Sprint-8 P0 defect class).
* Janitor safe-tier: referenced/secret/protected files never move; clean
  zero-ref ephemera quarantines and restores byte-for-byte.
"""

from __future__ import annotations

import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from holon.execution import policy as run_policy
from holon.execution import process_report as pr

from adapters.web import server as web_server
from adapters.web.api import events, projections, proj_topology

from tests import test_janitor_safe_tier as jts
from tests import test_metric_parity as tmp_mod
from tests import test_web_sse_and_alerts as sse_mod


# ── shared HTTP harness ──────────────────────────────────────────────────────

class _ServerCase(unittest.TestCase):
    """One real `adapters.web.server.Handler` over a real socket."""

    lockscreen_off = True

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = self._make_home(Path(self._td.name))
        self._old_env = {k: os.environ.get(k) for k in
                         ("HOLON_HOME", "HOLON_WEB_LOCKSCREEN_MODE")}
        home = self.home  # a Path (see _make_home), never a Home object
        os.environ["HOLON_HOME"] = str(home)
        if self.lockscreen_off:
            os.environ["HOLON_WEB_LOCKSCREEN_MODE"] = "off"
        else:
            os.environ.pop("HOLON_WEB_LOCKSCREEN_MODE", None)
        web_server._STATE.sse_clients = 0
        web_server._STATE.jwt_session_token = None
        web_server._STATE.proof.mint()
        self._token = web_server._STATE.proof.token
        projections.clear_cache()
        events.invalidate()
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
        httpd.daemon_threads = True
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        self.port = httpd.server_address[1]
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)

    def tearDown(self):
        for k, v in self._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._td.cleanup()

    def _make_home(self, tmp: Path) -> Path:
        return tmp

    def _headers(self, extra=None):
        h = {"X-Holon-Session": self._token}
        h.update(extra or {})
        return h

    def _conn(self):
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)

    def _read_until(self, resp, marker: bytes, budget: float = 10.0) -> bytes:
        """read1() until `marker` appears — SSE frames arrive without a length."""
        buf = b""
        deadline = time.time() + budget
        while marker not in buf and time.time() < deadline:
            chunk = resp.read1(65536)
            if not chunk:
                break
            buf += chunk
        return buf


# ── 1. Web/SSE red-team ──────────────────────────────────────────────────────

class SseSoak(_ServerCase):
    def _make_home(self, tmp: Path) -> Path:
        return sse_mod._home(tmp)

    def test_sixteen_clients_accepted_seventeenth_refused_slot_frees(self):
        conns = []
        try:
            for i in range(events.MAX_CLIENTS):
                c = self._conn()
                c.request("GET", "/api/v1/events", headers=self._headers())
                r = c.getresponse()
                self.assertEqual(r.status, 200, f"client {i} refused: {r.status}")
                buf = self._read_until(r, b"event: hello")
                self.assertIn(b"event: hello", buf)
                conns.append((c, r))
            self.assertEqual(web_server._STATE.sse_clients, events.MAX_CLIENTS)

            # The 17th is refused BEFORE any stream bytes.
            c17 = self._conn()
            c17.request("GET", "/api/v1/events", headers=self._headers())
            r17 = c17.getresponse()
            body17 = r17.read()
            self.assertEqual(r17.status, 429)
            self.assertIn(b"too_many_clients", body17)
            self.assertNotIn(b"event: hello", body17)
            c17.close()

            # Disconnect frees the slot — the handler's finally decrements.
            # NOTE: for a length-less SSE response http.client parks the socket
            # on the RESPONSE's fp, so conn.close() alone is a no-op; the
            # response must close too or the FIN never reaches the server.
            conns[0][1].close()
            conns[0][0].close()
            deadline = time.time() + 12.0
            while time.time() < deadline:
                if web_server._STATE.sse_clients < events.MAX_CLIENTS:
                    break
                time.sleep(0.25)
            self.assertLess(web_server._STATE.sse_clients, events.MAX_CLIENTS,
                            "a disconnect leaked its SSE slot")
            c_new = self._conn()
            c_new.request("GET", "/api/v1/events", headers=self._headers())
            r_new = c_new.getresponse()
            self.assertEqual(r_new.status, 200, "slot did not free for a new client")
            self._read_until(r_new, b"event: hello")
            c_new.close()
        finally:
            for c, r in conns:
                try:
                    r.close()
                    c.close()
                except Exception:
                    pass

    def test_stale_last_event_id_gets_explicit_resync(self):
        c = self._conn()
        c.request("GET", "/api/v1/events?lastEventId=bogus-cursor-xyz",
                  headers=self._headers())
        r = c.getresponse()
        self.assertEqual(r.status, 200)
        buf = self._read_until(r, b"event: hello")
        self.assertIn(b"event: resync", buf)
        self.assertIn(b"cursor_stale", buf)
        self.assertIn(b"event: hello", buf)
        r.close()
        c.close()

    def test_unauthenticated_events_never_sees_a_byte(self):
        # This case needs the lockscreen ON: under `off` the origin gate has
        # already vouched for loopback and `/api/v1/events` streams like every
        # other `/api/v1/*` read (see test_web_sse_and_alerts for both modes).
        old = os.environ.get("HOLON_WEB_LOCKSCREEN_MODE")
        os.environ["HOLON_WEB_LOCKSCREEN_MODE"] = "always"
        try:
            c = self._conn()
            c.request("GET", "/api/v1/events")
            r = c.getresponse()
            body = r.read()
            c.close()
        finally:
            # NOT addCleanup: cleanups run AFTER tearDown, which has already
            # restored the process-original value — re-setting `old` ("off",
            # this class's setUp value) there leaks lockscreen-off into every
            # later module in the process (measured: deck/events auth tests
            # 200'd in the same chunk run).
            if old is None:
                os.environ.pop("HOLON_WEB_LOCKSCREEN_MODE", None)
            else:
                os.environ["HOLON_WEB_LOCKSCREEN_MODE"] = old
        self.assertIn(r.status, (401, 403))
        self.assertNotIn("text/event-stream",
                         r.getheader("Content-Type") or "")
        self.assertNotIn(b"event: hello", body)

    def test_spoofed_host_refused_on_api_and_events(self):
        for path in ("/api/v1/deck", "/api/v1/events"):
            c = self._conn()
            c.request("GET", path, headers=self._headers(
                {"Host": "evil.example.com"}))
            r = c.getresponse()
            body = r.read(4096)
            c.close()
            self.assertIn(r.status, (401, 403), f"{path} answered a foreign Host")
            self.assertNotIn(b"event: hello", body)


class ActRedTeam(_ServerCase):
    def _make_home(self, tmp: Path) -> Path:
        return sse_mod._home(tmp)

    def _post(self, path, body, headers=None):
        c = self._conn()
        payload = body if isinstance(body, (bytes, str)) else json.dumps(body)
        if isinstance(payload, str):
            payload = payload.encode()
        c.request("POST", path, body=payload,
                  headers={"Content-Type": "application/json",
                           **(headers or self._headers())})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data

    def test_invalid_json_is_refused_not_crashed(self):
        for bad in ("{not json", "[1,2,", "\x00\x01binary"):
            status, body = self._post("/api/v1/act", bad)
            self.assertIn(status, (400, 404, 422),
                          f"invalid JSON {bad!r} -> {status} {body[:120]!r}")
            self.assertNotIn(b'"ok": true', body)

    def test_oversized_body_is_refused(self):
        # The server refuses on Content-Length alone and closes without
        # draining — a send-side BrokenPipe IS the refusal.
        try:
            status, body = self._post("/api/v1/act", b" " * 1_000_001)
        except (BrokenPipeError, ConnectionResetError):
            return
        self.assertIn(status, (400, 404, 413, 422))
        self.assertNotIn(b'"ok": true', body)

    def test_raw_argv_and_shell_injection_never_dispatch(self):
        for payload in (
            {"argv": ["board", "promote-objective", "OB-001"]},
            {"action": "board promote-objective OB-001; rm -rf /"},
            {"action": "$(whoami)"},
            {"action": "board.promote_objective", "scope": "venture:oss-growth",
             "confirm": True, "argv": ["permit", "revoke", "x"]},
            {"action": "../../etc/passwd"},
        ):
            status, body = self._post("/api/v1/act", payload)
            self.assertIn(status, (400, 404, 422),
                          f"{payload!r} -> {status}")
            doc = json.loads(body)
            self.assertNotEqual(doc.get("ok"), True)

    def test_missing_confirm_refused_on_every_mutating_token(self):
        for token in ("board.promote_objective", "contract.revoke",
                      "approval.decide", "evolution.run_intake"):
            status, body = self._post("/api/v1/act",
                                      {"action": token,
                                       "scope": "venture:oss-growth"})
            self.assertEqual(status, 409, f"{token}: {body[:200]!r}")
            self.assertEqual(json.loads(body)["error"]["code"],
                             "confirm_required")

    def test_unknown_scope_fails_closed(self):
        status, body = self._post("/api/v1/act",
                                  {"action": "report.refresh",
                                   "scope": "venture:no-such-repo"})
        self.assertIn(status, (400, 404, 422, 500))
        self.assertNotIn(b'"ok": true', body)

    def test_static_traversal_never_reaches_the_filesystem(self):
        for path in ("/../../holon.toml", "/%2e%2e/%2e%2e/holon.toml",
                     "/..%2f..%2fetc%2fpasswd", "/_app/../../server.py"):
            c = self._conn()
            c.request("GET", path, headers=self._headers())
            r = c.getresponse()
            body = r.read()
            c.close()
            self.assertIn(r.status, (400, 404), f"{path} -> {r.status}")
            self.assertNotIn(b"jwt_secret", body)
            self.assertNotIn(b"password", body.lower())


# ── 2. Cross-tenant isolation ────────────────────────────────────────────────

class CrossTenantIsolation(unittest.TestCase):
    """An employee bound to `venture:oss-growth`'s repo root may not reach the
    governance surfaces of ANY scope — its own venture's rule-books included —
    and `..`/absolute escapes fail closed at the wall."""

    def test_employee_denied_on_foreign_and_own_governance_surfaces(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        oss = root / "ventures" / "oss-growth"
        trading = root / "ventures" / "trading-ops"
        holding = root / "holding"
        for repo in (oss, trading, holding):
            repo.mkdir(parents=True, exist_ok=True)

        denied_rel = (
            "objectives/OB-001.md", "external_actions.contract.toml",
            "adrs/AD-001.md", "guards/checks.toml", "checks.toml",
            "holon.toml", "genome.toml", "docs/decisions/D-1.md",
        )
        # Every governance surface is denied inside EVERY repo root — the wall
        # is per-write, not per-estate.
        for repo in (oss, trading, holding):
            for rel in denied_rel:
                ok, rule, _ = run_policy.check_write_access(
                    "employee", rel, repo_root=repo)
                self.assertFalse(ok, f"{repo.name}:{rel} allowed ({rule})")

    def test_scope_escape_and_absolute_outside_fail_closed(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        oss = root / "ventures" / "oss-growth"
        oss.mkdir(parents=True)
        for rel in ("../trading-ops/scripts/x.py",
                    "../../holding/holon.toml",
                    "a/../../escape.py"):
            ok, rule, _ = run_policy.check_write_access(
                "employee", rel, repo_root=oss)
            self.assertFalse(ok, f"{rel} escaped: {rule}")
        outside = root / "ventures" / "trading-ops" / "scripts" / "x.py"
        ok, rule, _ = run_policy.check_write_access(
            "employee", str(outside), repo_root=oss)
        self.assertFalse(ok, f"absolute outside path allowed: {rule}")

    def test_unknown_altitude_fails_closed_to_employee_deny_list(self):
        # An unrecognized altitude string fails CLOSED to employee — a typo
        # must never widen reach into chair surfaces. (Employee may still
        # write ordinary files inside its own root; the wall denies surfaces.)
        ok, rule, _ = run_policy.check_write_access(
            "supreme-overlord", "objectives/OB-001.md")
        self.assertFalse(ok)
        self.assertTrue(rule.startswith("deny:"), rule)
        ok, _, _ = run_policy.check_write_access("emp", "objectives/OB-001.md")
        self.assertFalse(ok, "employee alias reached objectives/")

    def test_hod_cannot_touch_board_or_contract_in_any_scope(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        for rel in ("objectives/OB-001.md", "external_actions.contract.toml",
                    "holon.toml"):
            ok, _, _ = run_policy.check_write_access(
                "hod", rel, repo_root=root / "ventures" / "trading-ops")
            self.assertFalse(ok, f"hod wrote {rel}")


# ── 3. Metric parity invariant (soak level) ─────────────────────────────────

class MetricParitySoak(unittest.TestCase):
    """Every surface must agree EXACTLY — the Sprint-8 P0 defect class.

    Reuses the canonical oss-growth ledger fixture: 5 runs on PR-001
    (4 agentic: 3 ok + 1 abandoned; 1 deterministic ok) → runs=5, success=0.8,
    det=0.2, drift=1 everywhere.
    """

    EXPECTED = {"total_runs": 5, "success_rate": 0.8,
                "deterministic_ratio": 0.2}

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.home = tmp_mod._home(Path(self._td.name))
        projections.clear_cache()

    def tearDown(self):
        projections.clear_cache()
        self._td.cleanup()

    def test_all_surfaces_agree_exactly(self):
        # Canonical helper.
        roll = pr.run_rollup_for_scope(self.home, "venture:oss-growth")
        for k, v in self.EXPECTED.items():
            self.assertEqual(roll[k], v, f"rollup {k}")

        # Web deck KPIs (estate == this one venture in the fixture).
        kpis = projections.estate_kpis(self.home)
        self.assertEqual(kpis["total_runs"], self.EXPECTED["total_runs"])
        self.assertEqual(kpis["success_rate"], self.EXPECTED["success_rate"])
        self.assertEqual(kpis["deterministic_ratio"],
                         self.EXPECTED["deterministic_ratio"])
        self.assertEqual(kpis["mode_drift_count"], 1)

        # /api/v1/deck payload — the Sprint-7 surface that lied.
        deck = projections.deck(self.home)
        self.assertEqual(deck["kpis"]["total_runs"], self.EXPECTED["total_runs"])
        self.assertEqual(deck["kpis"]["success_rate"], self.EXPECTED["success_rate"])
        self.assertEqual(deck["kpis"]["deterministic_ratio"],
                         self.EXPECTED["deterministic_ratio"])
        self.assertEqual(deck["kpis"]["mode_drift_count"], 1)

        # /api/v1/topology shard row + scope doc.
        graph, _ = projections.graph_report(self.home)
        row = proj_topology._shard_stats_for(self.home, "venture:oss-growth",
                                             graph=graph)
        self.assertEqual(row["runs"], self.EXPECTED["total_runs"])
        self.assertEqual(row["success_rate"], self.EXPECTED["success_rate"])
        self.assertEqual(row["deterministic_ratio"],
                         self.EXPECTED["deterministic_ratio"])
        self.assertEqual(row["mode_drift"], 1)
        topo = projections.topology(self.home)
        vrow = [r for r in topo["repos"]
                if r["scope"] == "venture:oss-growth"][0]
        self.assertEqual(vrow["shard"]["runs"], self.EXPECTED["total_runs"])
        self.assertEqual(vrow["shard"]["success_rate"],
                         self.EXPECTED["success_rate"])

        # Dept report + process report (the CLI surfaces' data source).
        from holon.core.topology import TopologyPaths
        import sqlite3
        db = TopologyPaths(self.home).venture_db("oss-growth")
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            stats = pr.load_run_stats(conn)
        finally:
            conn.close()
        data = pr.build_dept_report(
            tmp_mod.loader.load_workspace_graph(self.home),
            "venture:oss-growth", ns="venture:oss-growth",
            run_stats=stats, report=None)
        self.assertEqual(len(data["mode_drift"]), 1)
        proc = data["processes"][0]
        self.assertEqual(proc["run_count"], self.EXPECTED["total_runs"])
        self.assertEqual(proc["success_rate"], self.EXPECTED["success_rate"])
        self.assertEqual(proc["deterministic_ratio"],
                         self.EXPECTED["deterministic_ratio"])

        # `holon brief` (the Sprint-6 surface that disagreed): the HOD dept
        # brief's process matrix + health line must carry the same numbers.
        # Regression: `/api/v1/brief` once passed a `dept:` scope label that
        # missed the shard and reported runs=0 (fixed in projections.brief).
        brief = projections.brief(self.home, altitude="hod",
                                  dept="oss-growth")
        md = brief["markdown"]
        self.assertIn("runs=5", md)
        self.assertIn("succ=80%", md)
        self.assertIn("det=20%", md)
        # Drift surfaces as declared/observed mismatch on the matrix row.
        self.assertIn("deterministic/agentic", md)


# ── 4. Janitor safe-tier invariant (soak level) ──────────────────────────────

class JanitorSafeTierSoak(unittest.TestCase):
    def test_protected_never_moves_clean_ephemera_restores(self):
        with tempfile.TemporaryDirectory() as td:
            home, repo = jts._make_repo(Path(td))
            import hashlib
            # Clean ephemera + every protected/denied shape at once.
            (repo / "loose.tmp").write_bytes(b"soak-payload")
            (repo / "objectives").mkdir(exist_ok=True)
            (repo / "objectives" / "note.tmp").write_text("x")
            (repo / "adrs").mkdir(exist_ok=True)
            (repo / "adrs" / "a.tmp").write_text("x")
            (repo / "guards").mkdir(exist_ok=True)
            (repo / "guards" / "g.tmp").write_text("x")
            (repo / "checks.toml").write_text("x=1\n")
            ref = repo / "keep.bak"
            ref.write_text("referenced")
            (repo / "scripts").mkdir(exist_ok=True)
            (repo / "scripts" / "use.py").write_text("X='keep.bak'\n")
            secret = repo / "leak.tmp"
            secret.write_text("api_key = 'sk-" + "b" * 32 + "'\n")

            plan = __import__("holon.planes.platform.janitor",
                              fromlist=["x"]).scan_workspace(
                home, max_git_blob_mb=5.0, repo_filter="demo-venture")
            from holon.planes.platform import janitor
            cands = janitor.safe_auto_quarantine_candidates(home, plan)
            rels = {f.rel_path for f in cands}
            self.assertEqual(rels, {"loose.tmp"},
                             f"safe tier leaked: {sorted(rels)}")

            res = janitor.quarantine_safe_tier(home, plan, batch_id="SJB-SOAK")
            self.assertEqual(res["moved_count"], 1)
            for protected in ("objectives/note.tmp", "adrs/a.tmp",
                              "guards/g.tmp", "checks.toml", "keep.bak",
                              "leak.tmp"):
                self.assertTrue((repo / protected).is_file(),
                                f"{protected} moved or vanished")
            rb = janitor.rollback_janitor_batch(home, "SJB-SOAK")
            self.assertTrue(rb["ok"])
            restored = repo / "loose.tmp"
            self.assertTrue(restored.is_file())
            self.assertEqual(hashlib.sha256(restored.read_bytes()).hexdigest(),
                             hashlib.sha256(b"soak-payload").hexdigest())


if __name__ == "__main__":
    unittest.main()
