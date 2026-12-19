"""Phase 7 tests: executive projections, 5 web command-center panes, decoupled Telegram
governance alerts/commands, antigravity activation, opt-in supervisor hook, and
read-only cutover preflight verifier.
"""

from __future__ import annotations

import http.client
import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from holon.core.topology import TopologyPaths
from holon.execution.supervisor import ChildManager, Supervisor
from holon.planes.evolution.constitutional_gate import default_kernel_gate_db_path
from holon.planes.evolution.crystallize import create_trial, default_crystallize_db_path
from holon.planes.evolution.scheduler import default_evolution_db_path, record_op
from holon.planes.governance.board import generate_board_pack
from holon.planes.governance.contracts import (
    compute_entry_sha256,
    dump_contract_toml,
    sign_clause,
)
from holon.planes.governance.gate_queue import default_gate_db_path, enqueue_request
from holon.planes.immune.incidents import default_immune_db_path, record_failure
from holon.planes.platform.harnesses import probe_harnesses
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture
from holon.ux import views

ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _init_git_repo(repo_dir: Path) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    gi = repo_dir / ".gitignore"
    if not gi.exists() or "var/" not in gi.read_text(encoding="utf-8"):
        gi.write_text("var/\n*.db\n*.db-*\n*.key\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(repo_dir), check=True)


def _create_durable_shard(db_path: Path, init_sql: str = "") -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=FULL;")
        conn.execute("PRAGMA busy_timeout=30000;")
        if init_sql:
            conn.executescript(init_sql)
        conn.commit()
    finally:
        conn.close()


def _build_v2_workspace(tmp: Path) -> tuple[Path, Path]:
    home = tmp / "holon-v2"
    key_path = tmp / "chair.key"
    key_bytes = b"0123456789abcdef0123456789abcdef"
    key_path.write_bytes(key_bytes)
    os.chmod(key_path, 0o600)

    tp = TopologyPaths(home)
    init_workspace(home, init_git=True)
    vdir = scaffold_venture(home, "career-pipeline", init_git=True)
    (vdir / "scripts").mkdir(parents=True, exist_ok=True)
    entry = vdir / "scripts" / "apply.py"
    entry.write_text("print('ok')\n", encoding="utf-8")
    sha = compute_entry_sha256(vdir, "scripts/apply.py")

    clause = sign_clause(
        "career-pipeline",
        {
            "id": "EA-001",
            "name": "Submit vetted application",
            "channel": "job_portal_submit",
            "allowed_processes": ["P-001"],
            "max_per_day": 10,
            "max_spend_usd": 0.0,
            "validator_guards": ["G-001"],
            "rollback_or_kill_switch": "revoke",
        },
        key_bytes,
        entry_sha256=sha,
    )
    contract = {
        "schema_version": 1,
        "repo": "career-pipeline",
        "max_spend_usd": 0.0,
        "contract_status": "active",
        "clauses": [clause],
    }
    (vdir / "external_actions.contract.toml").write_text(dump_contract_toml(contract), encoding="utf-8")

    # Seed durable DB shards & Phase 4-5 ledgers.
    _create_durable_shard(tp.holding_db)
    _create_durable_shard(
        tp.telemetry_db,
        "CREATE TABLE IF NOT EXISTS process_telemetry ("
        "repo TEXT, process_id TEXT, lane TEXT, runs INTEGER, tokens_in INTEGER, cost_usd REAL);",
    )
    _create_durable_shard(tp.db_dir / "ventures" / "career-pipeline.db")

    enqueue_request(
        default_gate_db_path(home),
        repo="career-pipeline",
        action_kind="external_action",
        target_id="EA-001",
        reason_code="unsigned_external_action",
        summary="Test unsigned action gate",
        process_id="P-001",
    )
    record_failure(
        default_immune_db_path(home),
        repo="career-pipeline",
        process_id="P-001",
        failure_class="timeout",
        error_text="timed out after 30s on pid 1234",
    )
    record_op(default_evolution_db_path(home), "emp", "career-pipeline:P-001", succeeded=True)
    create_trial(
        default_crystallize_db_path(home),
        repo="career-pipeline",
        process_id="P-002",
        script_path="scripts/apply.py",
        est_tokens_saved_per_wk=12000.0,
        est_cost_saved_per_wk_usd=0.45,
    )
    # Touch kernel gate DB so schema exists cleanly.
    _create_durable_shard(default_kernel_gate_db_path(home))

    # Initialize git repos cleanly so cutover verifier sees valid v2 repos.
    _init_git_repo(tp.holding)
    _init_git_repo(vdir)

    # Generate initial BP pack.
    generate_board_pack(
        home,
        telemetry_rows=[
            {"repo": "career-pipeline", "process_id": "P-001", "lane": "script", "runs": 3, "tokens_in": 0, "cost_usd": 0.0},
            {"repo": "career-pipeline", "process_id": "P-002", "lane": "agent", "runs": 1, "tokens_in": 5000, "cost_usd": 0.05},
        ],
    )
    return home, key_path


class Phase7Tests(unittest.TestCase):
    def test_views_rich_v2_and_empty_legacy_degradation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            legacy = tmp / "legacy"
            (legacy / "departments").mkdir(parents=True)

            # All 5 projections degrade gracefully on legacy single-repo layout.
            b0 = views.board_overview(legacy)
            o0 = views.objectives_and_gaps(legacy)
            p0 = views.permits_overview(legacy)
            e0 = views.evolution_and_leverage(legacy)
            w0 = views.workspace_health(legacy)
            self.assertEqual(b0["layout_mode"], "legacy_single")
            self.assertEqual(o0["layout_mode"], "legacy_single")
            self.assertEqual(p0["layout_mode"], "legacy_single")
            self.assertIn("leverage", e0)
            self.assertEqual(w0["layout_mode"], "legacy_single")

            # Rich v2 workspace projections.
            home, _key = _build_v2_workspace(tmp)
            b = views.board_overview(home)
            self.assertEqual(b["layout_mode"], "multi_repo")
            self.assertIsNotNone(b["latest_pack"])
            self.assertGreaterEqual(b["pending_decisions"], 1)

            o = views.objectives_and_gaps(home)
            self.assertIn("GAP_COVERAGE", o["gap_counts"])

            p = views.permits_overview(home)
            self.assertEqual(p["summary"]["active_clauses"], 1)
            self.assertEqual(p["summary"]["pending_gates"], 1)

            ev = views.evolution_and_leverage(home)
            self.assertEqual(ev["immune"]["open_count"], 1)
            self.assertEqual(ev["lane_quota"]["operational_min_pct"], 60)
            self.assertEqual(ev["crystallization"]["by_status"]["drafted"], 1)

            wh = views.workspace_health(home)
            self.assertEqual(wh["layout_mode"], "multi_repo")
            self.assertGreaterEqual(len(wh["repos"]), 2)
            self.assertGreaterEqual(len(wh["shards"]), 3)
            self.assertIn("disk", wh)
            self.assertIn("harnesses", wh)

    def test_web_command_center_auth_panes_and_actions(self) -> None:
        from adapters.web import holon_web
        from holon.ux import web_console

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            home, _key = _build_v2_workspace(tmp)
            auth_file = tmp / "web_auth.json"
            auth = web_console.WebAuth(path=auth_file, ttl_s=3600)
            auth.set_password("test-chair-pass-1234")

            with mock.patch.dict(os.environ, {
                "HOLON_HOME": str(home),
                "HOLON_WEB_LOCKSCREEN_MODE": "always",
            }):
                holon_web._page_cache_clear()
                srv = holon_web.Console(port=0, host="127.0.0.1")
                srv.webauth_obj = auth
                srv.ratelimit_obj = web_console.RateLimiter(login_max=20, api_per_min=500)
                port = srv.server_address[1]
                srv.start()
                try:
                    # 1. Unauthenticated GET to all 5 new panes -> HTTP 401.
                    for pane in ("board", "objectives", "permits", "leverage", "topology"):
                        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                        conn.request("GET", f"/api/page/{pane}")
                        resp = conn.getresponse()
                        resp.read()
                        conn.close()
                        self.assertEqual(resp.status, 401, f"expected 401 for unauth /api/page/{pane}")

                    # 2. Authenticate via JWT login cookie.
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request(
                        "POST", "/api/auth/login",
                        body=json.dumps({"password": "test-chair-pass-1234"}),
                        headers={"Content-Type": "application/json"},
                    )
                    lresp = conn.getresponse()
                    lresp.read()
                    set_cookie = lresp.getheader("Set-Cookie") or ""
                    conn.close()
                    self.assertEqual(lresp.status, 200)
                    cookie_hdr = set_cookie.split(";", 1)[0]

                    # Fetch session CSRF token.
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("GET", "/api/session", headers={"Cookie": cookie_hdr})
                    sresp = conn.getresponse()
                    sdata = json.loads(sresp.read().decode())
                    conn.close()
                    self.assertEqual(sresp.status, 200)
                    csrf_tok = sdata["token"]

                    # 3. Authenticated GET to all 5 panes -> HTTP 200 + structured data.
                    hdrs = {"Cookie": cookie_hdr, "X-Holon-Session": csrf_tok}
                    board_payload = None
                    for pane in ("board", "objectives", "permits", "leverage", "topology"):
                        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                        conn.request("GET", f"/api/page/{pane}", headers=hdrs)
                        resp = conn.getresponse()
                        payload = json.loads(resp.read().decode())
                        conn.close()
                        self.assertEqual(resp.status, 200, f"expected 200 for /api/page/{pane}")
                        self.assertIn("program", payload)
                        self.assertIn("data", payload)
                        if pane == "board":
                            board_payload = payload

                    # 4. CSRF-missing POST /api/act -> 403.
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request(
                        "POST", "/api/act",
                        body=json.dumps({"argv": ["janitor", "scan"]}),
                        headers={"Content-Type": "application/json", "Cookie": cookie_hdr},
                    )
                    cresp = conn.getresponse()
                    cresp.read()
                    conn.close()
                    self.assertEqual(cresp.status, 403)

                    # 5. Approve D-01 via /api/act.
                    assert board_payload is not None
                    pack_id = board_payload["data"]["latest_pack"]["pack_id"]
                    d_id = board_payload["data"]["decision_queue"][0]["id"]
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request(
                        "POST", "/api/act",
                        body=json.dumps({
                            "argv": ["board", "decide", f"{pack_id}:{d_id}", "approve"],
                            "note": "approved in test",
                        }),
                        headers={**hdrs, "Content-Type": "application/json"},
                    )
                    aresp = conn.getresponse()
                    abody = json.loads(aresp.read().decode())
                    conn.close()
                    self.assertEqual(aresp.status, 200, abody)
                    self.assertTrue(abody.get("applied"))

                    # 6. Revoke EA-001 without confirm -> 409; with confirm=True -> 200.
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request(
                        "POST", "/api/act",
                        body=json.dumps({"argv": ["permit", "revoke", "career-pipeline:EA-001"]}),
                        headers={**hdrs, "Content-Type": "application/json"},
                    )
                    r409 = conn.getresponse()
                    r409.read()
                    conn.close()
                    self.assertEqual(r409.status, 409)

                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request(
                        "POST", "/api/act",
                        body=json.dumps({
                            "argv": ["permit", "revoke", "career-pipeline:EA-001"],
                            "confirm": True,
                            "note": "emergency kill test",
                        }),
                        headers={**hdrs, "Content-Type": "application/json"},
                    )
                    r200 = conn.getresponse()
                    r200_body = json.loads(r200.read().decode())
                    conn.close()
                    self.assertEqual(r200.status, 200, r200_body)
                    self.assertEqual(views.permits_overview(home)["summary"]["revoked_clauses"], 1)
                finally:
                    srv.stop()

    def test_telegram_governance_alerts_and_screens(self) -> None:
        gov = _load_module("tg_gov_alerts_test", ROOT / "adapters" / "telegram" / "governance_alerts.py")

        # Critical alerts PUSH immediately.
        for ev in (
            {"kind": "unsigned_external_action"},
            {"kind": "PIPELINE_HASH_DRIFT"},
            {"kind": "FINANCIAL_SPEND_BLOCKED"},
            {"kind": "kernel_rollback"},
            {"kind": "disk_low_alarm"},
            {"kind": "db_corrupt_alarm"},
            {"kind": "slo_fail_streak", "streak": 2},
            {"kind": "board_pack_ready"},
        ):
            self.assertTrue(gov.should_push_alert(ev), f"should push: {ev}")

        # Routine noise stays SUPPRESSED.
        for ev in (
            {"kind": "evolution_completed"},
            {"kind": "emp_evolution_completed"},
            {"kind": "immune_deduplicated", "deduplicated": True},
            {"kind": "healed"},
            {"kind": "gap_info"},
            {"kind": "slo_fail_streak", "streak": 1},
        ):
            self.assertFalse(gov.should_push_alert(ev), f"should suppress: {ev}")

        with tempfile.TemporaryDirectory() as td:
            home, _key = _build_v2_workspace(Path(td))
            hmap: dict = {}
            b_txt, b_btns = gov.render_board_screen(home, hash_map=hmap)
            self.assertIn("Boardroom Pack", b_txt)
            self.assertGreaterEqual(len(b_btns), 1)

            l_txt, _ = gov.render_leverage_screen(home)
            self.assertIn("Autonomy Leverage", l_txt)

            p_txt, p_btns = gov.render_permits_screen(home, hash_map=hmap)
            self.assertIn("External\\-Action Permits", p_txt)
            self.assertEqual(len(p_btns), 1)

            # Non-chair callback strictly denied.
            rev_cb = p_btns[0][0]["callback_data"]
            msg, _kb, ok = gov.handle_governance_callback(home, rev_cb, actor_is_chair=False, hash_map=hmap)
            self.assertFalse(ok)
            self.assertIn("Denied", msg)

            # Two-step revoke: first tap asks confirmation without revoking.
            _msg1, kb1, ok1 = gov.handle_governance_callback(
                home, rev_cb, actor_is_chair=True, confirmed=False, hash_map=hmap
            )
            self.assertTrue(ok1)
            self.assertEqual(views.permits_overview(home)["summary"]["active_clauses"], 1)
            confirm_cb = kb1[0][0]["callback_data"]

            # Second tap executes emergency kill-switch.
            _msg2, _kb2, ok2 = gov.handle_governance_callback(
                home, confirm_cb, actor_is_chair=True, confirmed=True, hash_map=hmap
            )
            self.assertTrue(ok2)
            self.assertEqual(views.permits_overview(home)["summary"]["revoked_clauses"], 1)

    def test_antigravity_active_and_supervisor_control_plane_hook(self) -> None:
        harnesses = probe_harnesses(timeout_s=2.0)
        agy = next((h for h in harnesses if h["name"] == "antigravity"), None)
        self.assertIsNotNone(agy)
        self.assertFalse(agy["dormant"])
        self.assertEqual(agy["binary"], "agy")

        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            calls: list[str] = []

            # Disabled (control_plane_fn=None) -> legacy behavior unchanged.
            sup_off = Supervisor(
                home,
                child_manager=ChildManager(home),
                tick_fn=lambda: {"ok": True},
                tick_every_s=0.01,
                control_plane_fn=None,
            )
            sup_off.run(max_seconds=0.06)
            self.assertFalse(any(e.get("event") == "control_plane" for e in sup_off.events))

            # Enabled -> runs control_plane_fn cleanly after tick.
            sup_on = Supervisor(
                home,
                child_manager=ChildManager(home),
                tick_fn=lambda: calls.append("tick") or {"ok": True},
                tick_every_s=0.01,
                control_plane_fn=lambda: calls.append("cp") or {"ok": True},
            )
            sup_on.run(max_seconds=0.06)
            self.assertIn("cp", calls)
            self.assertTrue(any(e.get("event") == "control_plane" for e in sup_on.events))

    def test_cutover_check_go_and_no_go(self) -> None:
        cc = _load_module("phase7_cutover_check", ROOT / "tools" / "phase7_cutover_check.py")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            home, key_path = _build_v2_workspace(tmp)

            # Valid synthetic v2 workspace with healthy mocked disk -> GO.
            from collections import namedtuple
            _Usage = namedtuple("_Usage", ["total", "used", "free"])
            with mock.patch("shutil.disk_usage", return_value=_Usage(1000, 600, 400)):
                go_rep = cc.run_cutover_check(home, kernel_repo=ROOT, key_file=key_path)
            self.assertEqual(go_rep["verdict"], "GO", go_rep["blockers"])

            # Critical low disk (<10%) -> NO-GO.
            with mock.patch("shutil.disk_usage", return_value=_Usage(1000, 950, 50)):
                low_disk_rep = cc.run_cutover_check(home, kernel_repo=ROOT, key_file=key_path)
            self.assertEqual(low_disk_rep["verdict"], "NO-GO")
            self.assertTrue(any("disk.free" in b for b in low_disk_rep["blockers"]))

            # Bad key perms (0644) -> NO-GO.
            os.chmod(key_path, 0o644)
            with mock.patch("shutil.disk_usage", return_value=_Usage(1000, 600, 400)):
                bad_key_rep = cc.run_cutover_check(home, kernel_repo=ROOT, key_file=key_path)
            self.assertEqual(bad_key_rep["verdict"], "NO-GO")
            self.assertTrue(any("security.chair_key" in b for b in bad_key_rep["blockers"]))
            os.chmod(key_path, 0o600)

            # Legacy home -> NO-GO.
            legacy = tmp / "legacy"
            (legacy / "departments").mkdir(parents=True)
            with mock.patch("shutil.disk_usage", return_value=_Usage(1000, 600, 400)):
                leg_rep = cc.run_cutover_check(legacy, kernel_repo=ROOT, key_file=key_path)
            self.assertEqual(leg_rep["verdict"], "NO-GO")
            self.assertTrue(any("layout.mode" in b for b in leg_rep["blockers"]))


if __name__ == "__main__":
    unittest.main()
