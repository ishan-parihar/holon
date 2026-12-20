"""Phase 12A tests: brief cwd auto-detection, fail-closed web default, janitor DB/media split,
tighter secret file-alert regex, and native `holon plugin` / `holon cap` discovery & invocation."""

from __future__ import annotations

import http.client
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from holon import cli, mcp
from holon.capabilities import brief, cap_dirs, plugins
from holon.core import secrets
from holon.core.paths import Home
from holon.core.topology import TopologyPaths
from holon.integrity import imports
from holon.planes.platform import janitor, layout_manifest, topology_scaffold

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "adapters" / "web") not in sys.path:
    sys.path.insert(0, str(ROOT / "adapters" / "web"))


def _make_home(td: str) -> Path:
    home = Path(td)
    topology_scaffold.init_workspace(home, init_git=True)
    v = topology_scaffold.scaffold_venture(home, "trading-ops", init_git=True)
    (v / "objectives" / "OB-001.md").write_text(
        "---\nid: OB-001\ntitle: Trading edge\nstate: active\nmeasurable: Sharpe > 1.5\n"
        "inverse_failure: Uncapped drawdown\n---\n# OB-001\n",
        encoding="utf-8",
    )
    return home


class TestPhase12ATooling(unittest.TestCase):
    def test_01_brief_cli_autodetects_cwd_and_respects_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = _make_home(td)
            v_dir = TopologyPaths(home).ventures / "trading-ops"
            old_cwd = os.getcwd()
            try:
                os.chdir(v_dir)
                with mock.patch("sys.stdout") as fake_out:
                    chunks: list[str] = []
                    fake_out.write.side_effect = chunks.append
                    rc = cli.main(["--home", str(home), "brief", "--format", "json"])
                self.assertEqual(rc, 0)
                data = json.loads("".join(chunks))
                self.assertEqual(data["altitude"], "hod")
                self.assertEqual(data["scope"], "venture:trading-ops")
                self.assertEqual(data["version"], 2)
                self.assertEqual(data["payload"]["altitude"], "hod")

                # Explicit override wins even inside venture subdir.
                with mock.patch("sys.stdout") as fake_out:
                    chunks = []
                    fake_out.write.side_effect = chunks.append
                    rc = cli.main([
                        "--home", str(home), "brief",
                        "--altitude", "ceo", "--scope", "holding", "--format", "json",
                    ])
                self.assertEqual(rc, 0)
                ov = json.loads("".join(chunks))
                self.assertEqual(ov["altitude"], "ceo")
                self.assertEqual(ov["scope"], "holding")

                # Outside workspace root falls back safely to ceo:holding.
                os.chdir(home)
                with mock.patch("sys.stdout") as fake_out:
                    chunks = []
                    fake_out.write.side_effect = chunks.append
                    rc = cli.main(["--home", str(home), "brief", "--format", "json"])
                self.assertEqual(rc, 0)
                fb = json.loads("".join(chunks))
                self.assertEqual(fb["altitude"], "ceo")
                self.assertEqual(fb["scope"], "holding")
            finally:
                os.chdir(old_cwd)

    def test_02_web_console_fails_closed_by_default(self) -> None:
        import holon_web
        from tools import web_console as wc

        with tempfile.TemporaryDirectory() as td:
            auth = wc.WebAuth(os.path.join(td, "web_auth.json"))
            auth.set_password("phase12a-test-password")
            old_env = {k: os.environ.get(k) for k in ("HOLON_HOME", "HOLON_WEB_LOCKSCREEN_MODE")}
            os.environ["HOLON_HOME"] = td
            os.environ.pop("HOLON_WEB_LOCKSCREEN_MODE", None)
            srv = holon_web.Console(0, proof=holon_web.ChairProof()).start()
            srv.webauth_obj = auth
            srv.ratelimit_obj = wc.RateLimiter(login_max=5, login_window_s=300, api_per_min=0)
            try:
                port = srv.server_address[1]
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                conn.request("GET", "/", headers={"Host": "127.0.0.1"})
                r1 = conn.getresponse()
                r1.read()
                self.assertEqual(r1.status, 401)
                conn.close()

                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                conn.request("GET", "/api/session", headers={"Host": "127.0.0.1"})
                r2 = conn.getresponse()
                r2.read()
                self.assertEqual(r2.status, 401)
                conn.close()
            finally:
                srv.stop()
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

    def test_03_janitor_splits_tracked_db_and_honors_allow_small_readonly_db(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = _make_home(td)
            v = TopologyPaths(home).ventures / "trading-ops"
            (v / "kb" / "companies").mkdir(parents=True, exist_ok=True)
            small_db = v / "kb" / "companies" / "company_index.db"
            small_db.write_bytes(b"SQLite format 3\x00" + b"0" * 1024)
            other_db = v / "data" / "stray.db"
            other_db.parent.mkdir(parents=True, exist_ok=True)
            other_db.write_bytes(b"SQLite format 3\x00" + b"0" * 1024)
            media = v / "clip.mp4"
            media.write_bytes(b"\x00\x01MP4" * 64)

            plan = janitor.scan_workspace(home, max_git_blob_mb=5.0)
            by_path = {f.rel_path: f.category for f in plan.findings}
            self.assertEqual(by_path.get("kb/companies/company_index.db"), janitor.CAT_TRACKED_DB)
            self.assertEqual(by_path.get("data/stray.db"), janitor.CAT_TRACKED_DB)
            self.assertEqual(by_path.get("clip.mp4"), janitor.CAT_OVERSIZED_MEDIA)

            # Declare allow_small_readonly_db = true on kb/companies.
            layout_manifest.register_dir(
                v,
                layout_manifest.LayoutDirEntry(
                    path="kb/companies",
                    purpose="Small read-only company index DB",
                    doc_class="evidence",
                    retention="evidence",
                    allow_small_readonly_db=True,
                    max_db_mb=5.0,
                    override_reason="approved small index",
                ),
                actor_altitude="hod",
            )
            plan2 = janitor.scan_workspace(home, max_git_blob_mb=5.0)
            by_path2 = {f.rel_path: f.category for f in plan2.findings}
            self.assertNotIn("kb/companies/company_index.db", by_path2)
            self.assertEqual(by_path2.get("data/stray.db"), janitor.CAT_TRACKED_DB)

    def test_04_secret_file_alert_filters_prose_keeps_true_positives(self) -> None:
        false_positives = [
            'token = os.environ.get("API_TOKEN")',
            'secret = getenv("MY_SECRET")',
            "password = None",
            'token = ""',
            "token = ''",
            'api_key = "<placeholder>"',
            "password = self._pw",
            "token = args.token",
            "token: required",
            "secret: memory.db",
            "token: optional",
            'api_key = "your_api_key_here"',
        ]
        for line in false_positives:
            self.assertEqual(secrets.scan_text_for_secret_alerts(line), [], f"false positive: {line}")

        sk_tok = "sk-" + "live" + "0123456789abcdef" * 2
        true_positives = [
            "api_key = cfg-9f8e7d6c5b4a3210",
            "password: hunter2",
            'secret = "supersecret123456"',
            'token = "abcd1234efgh5678"',
            "secret: a1b2c3d4e5f6a7b8.c9d8e7f6a5b4",
            f"api_key = {sk_tok}",
        ]
        for line in true_positives:
            self.assertTrue(secrets.scan_text_for_secret_alerts(line), f"missed real secret: {line[:30]}")

        # redact_secrets remains untouched and idempotent.
        raw = f"key={sk_tok} secret = hunter2026"
        once = secrets.redact_secrets(raw)
        self.assertEqual(once, secrets.redact_secrets(once))
        self.assertIsNone(secrets.secret_violation(once))

    def test_05_native_plugin_and_cap_cli_and_brief_injection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = _make_home(td)
            # Install plugin fixture.
            pdir = home / "plugins" / "demo-plug"
            (pdir / "scripts").mkdir(parents=True)
            (pdir / "skills" / "demo-skill").mkdir(parents=True)
            (pdir / "holon.plugin.toml").write_text(
                'id = "demo-plug"\nversion = "1.0.0"\nkind = "skill"\n'
                'target = "skills/demo-skill"\nmin_kernel_version = "0.1.0"\n'
                'health_cmd = "python3 scripts/ping.py"\n'
                '[commands.ping]\ntarget = "scripts/ping.py"\n',
                encoding="utf-8",
            )
            (pdir / "scripts" / "ping.py").write_text('import sys; print("pong", *sys.argv[1:])\n', encoding="utf-8")

            # Install capability fixture and relative symlink from trading-ops.
            cdir = home / "capabilities" / "signal-lab"
            (cdir / "scripts").mkdir(parents=True)
            (cdir / "capability.toml").write_text(
                'name = "signal-lab"\ndescription = "Signal scoring helper"\n'
                'departments = ["trading-ops"]\nentrypoints = ["scripts/score.py"]\n',
                encoding="utf-8",
            )
            (cdir / "scripts" / "score.py").write_text('import sys; print("score-ok", *sys.argv[1:])\n', encoding="utf-8")
            link = TopologyPaths(home).ventures / "trading-ops" / "capabilities" / "signal-lab"
            link.parent.mkdir(parents=True, exist_ok=True)
            os.symlink("../../../capabilities/signal-lab", link)

            p_insp = plugins.inspect_plugin(Home(home), "demo-plug")
            self.assertTrue(p_insp["ok"])
            self.assertIn("demo-skill", p_insp["skills"])
            p_call = plugins.call_plugin(Home(home), "demo-plug", "ping", ["arg1"])
            self.assertTrue(p_call["ok"])
            self.assertEqual(p_call["stdout"].strip(), "pong arg1")

            caps = cap_dirs.discover_capabilities(home, dept="trading-ops")
            self.assertEqual(caps[0]["name"], "signal-lab")
            self.assertTrue(caps[0]["linked_to_dept"])
            c_call = cap_dirs.invoke_capability(home, "signal-lab", "score.py", ["x"])
            self.assertTrue(c_call["ok"])
            self.assertEqual(c_call["stdout"].strip(), "score-ok x")

            # Path traversal refused.
            with self.assertRaises(cap_dirs.CapabilityDirError):
                cap_dirs.invoke_capability(home, "signal-lab", "../escape.py")

            # Brief injects tight 1-line-per plugin/cap summary.
            b = brief.compile_brief(home, altitude="hod", scope="trading-ops")
            self.assertIn("plugin/demo-plug", b["markdown"])
            self.assertIn("cap/signal-lab", b["markdown"])

            # MCP floor includes `plugin` and `cap` without breaking import DAG.
            self.assertIn("plugin", mcp.FLOOR_COMMANDS)
            self.assertIn("cap", mcp.FLOOR_COMMANDS)

    def test_06_invariants_compact_index_and_dag(self) -> None:
        self.assertEqual(imports.runtime_sccs(), [])
        self.assertEqual(imports.findings(), [])
        with mock.patch("sys.stdout") as fake_out:
            chunks: list[str] = []
            fake_out.write.side_effect = chunks.append
            cli.main(["help", "--compact", "--json"])
        raw = "".join(chunks).encode("utf-8")
        self.assertLess(len(raw), 9500, f"compact CLI index too big: {len(raw)} bytes")


if __name__ == "__main__":
    unittest.main()
