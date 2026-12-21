"""Phase 19A — read-only declarative plugin-pane renderer.

Covers `/api/v1/plugins` + `/api/v1/plugins/<id>/panes/<pane>`: all four
declarative kinds (`metrics`, `table`, `markdown`, `json`), the source jail
(`..` traversal, symlink escape, sensitive paths → 403, >256 KiB → 403),
graceful `available: false` for missing state, the auth gate (non-loopback
unauthenticated → 401), and plugins that declare zero panes.
"""

from __future__ import annotations

import http.client
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from holon.core.paths import Home

from adapters.web import server as web_server


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


_MANIFEST = """\
id = "{pid}"
version = "1.0.0"
kind = "channel"
target = "demo"
min_kernel_version = "0.1.0"
{panes}
"""

_PANE = """\
[[panes]]
id = "{pid}"
title = "{title}"
kind = "{kind}"
source_kind = "{source_kind}"
source_file = "{source_file}"
"""


class PluginPanesTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self.home = Home(self.tmp)
        self._old_home = os.environ.get("HOLON_HOME")
        self._old_mode = os.environ.get("HOLON_WEB_LOCKSCREEN_MODE")
        os.environ["HOLON_HOME"] = str(self.tmp)
        # Loopback console access without a password for the happy-path tests.
        os.environ["HOLON_WEB_LOCKSCREEN_MODE"] = "off"
        web_server._STATE.webauth = None
        web_server._STATE.sse_clients = 0
        web_server._STATE.jwt_session_token = None

    def tearDown(self):
        for var, old in (("HOLON_HOME", self._old_home),
                         ("HOLON_WEB_LOCKSCREEN_MODE", self._old_mode)):
            if old is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = old
        self._td.cleanup()

    # -- helpers ---------------------------------------------------------
    def _serve(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
        httpd.daemon_threads = True
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        return httpd.server_address[1]

    def _req(self, port, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        conn.request("GET", path, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp.status, json.loads(data) if data else {}

    def _plugin(self, pid: str, panes: str = "", files: dict | None = None,
                state_files: dict | None = None) -> Path:
        """Install a plugin manifest + optional plugin/state files."""
        pdir = self.tmp / "plugins" / pid
        _write(pdir / "holon.plugin.toml",
               _MANIFEST.format(pid=pid, panes=panes))
        for rel, content in (files or {}).items():
            _write(pdir / rel, content)
        for rel, content in (state_files or {}).items():
            _write(self.tmp / "var" / "state" / pid / rel, content)
        return pdir

    def _four_kind_plugin(self) -> None:
        panes = "".join(_PANE.format(pid=pid, title=pid.title(), kind=kind,
                                     source_kind="state", source_file=f"{pid}.json")
                        for pid, kind in (("met", "metrics"), ("tab", "table"),
                                          ("md", "markdown"), ("js", "json")))
        self._plugin("demo", panes=panes, state_files={
            "met.json": json.dumps({"metrics": [
                {"label": "Runs", "value": 7, "unit": "n"}]}),
            "tab.json": json.dumps({"columns": ["name", "score"],
                                    "rows": [{"name": "a", "score": 1},
                                             {"name": "b", "score": 2}]}),
            "md.json": "# weekly\n\n<b>not html</b> & escaped",
            "js.json": json.dumps({"deep": {"x": [1, 2, 3]}}),
        })

    # -- tests -----------------------------------------------------------
    def test_list_plugins_and_all_kinds(self):
        self._four_kind_plugin()
        port = self._serve()
        status, doc = self._req(port, "/api/v1/plugins")
        self.assertEqual(status, 200)
        plugins = doc["plugins"]
        self.assertEqual([p["id"] for p in plugins], ["demo"])
        row = plugins[0]
        self.assertEqual(row["version"], "1.0.0")
        self.assertTrue(row["ok"])
        self.assertEqual([p["id"] for p in row["panes"]],
                         ["met", "tab", "md", "js"])
        self.assertTrue(all(p["available"] for p in row["panes"]))

        status, doc = self._req(port, "/api/v1/plugins/demo/panes/met")
        self.assertEqual(status, 200)
        self.assertTrue(doc["available"])
        self.assertEqual(doc["data"]["items"][0]["label"], "Runs")
        self.assertEqual(doc["data"]["items"][0]["value"], 7)

        status, doc = self._req(port, "/api/v1/plugins/demo/panes/tab")
        self.assertEqual(status, 200)
        self.assertEqual(doc["data"]["columns"], ["name", "score"])
        self.assertEqual(doc["data"]["rows"][1]["name"], "b")

        status, doc = self._req(port, "/api/v1/plugins/demo/panes/md")
        self.assertEqual(status, 200)
        # markdown is plain escaped text — markup survives as characters only.
        self.assertIn("<b>not html</b>", doc["data"]["text"])
        self.assertNotIn("html", doc.get("rendered", ""))

        status, doc = self._req(port, "/api/v1/plugins/demo/panes/js")
        self.assertEqual(status, 200)
        self.assertEqual(doc["data"]["value"]["deep"]["x"], [1, 2, 3])

    def test_plugin_root_source_kind(self):
        panes = _PANE.format(pid="inside", title="Inside", kind="json",
                             source_kind="plugin", source_file="data.json")
        self._plugin("demo", panes=panes,
                     files={"data.json": json.dumps({"from": "plugin"})})
        port = self._serve()
        status, doc = self._req(port, "/api/v1/plugins/demo/panes/inside")
        self.assertEqual(status, 200)
        self.assertEqual(doc["data"]["value"]["from"], "plugin")

    def test_traversal_refused_403(self):
        panes = _PANE.format(pid="evil", title="Evil", kind="json",
                             source_kind="state", source_file="../outside.json")
        self._plugin("demo", panes=panes)
        _write(self.tmp / "var" / "state" / "outside.json", "{}")
        port = self._serve()
        status, doc = self._req(port, "/api/v1/plugins/demo/panes/evil")
        self.assertEqual(status, 403)
        self.assertEqual(doc["error"]["code"], "forbidden")

    def test_symlink_escape_refused_403(self):
        outside = self.tmp / "outside.json"
        _write(outside, json.dumps({"secret": True}))
        sdir = self.tmp / "var" / "state" / "demo"
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "link.json").symlink_to(outside)
        panes = _PANE.format(pid="link", title="Link", kind="json",
                             source_kind="state", source_file="link.json")
        self._plugin("demo", panes=panes)
        port = self._serve()
        status, _ = self._req(port, "/api/v1/plugins/demo/panes/link")
        self.assertEqual(status, 403)

    def test_sensitive_source_refused_403(self):
        for i, src in enumerate((".env", "app.key", "secrets/token.txt")):
            pid = f"sens{i}"
            panes = _PANE.format(pid="p", title="P", kind="json",
                                 source_kind="state", source_file=src)
            pdir = self.tmp / "plugins" / pid
            _write(pdir / "holon.plugin.toml",
                   _MANIFEST.format(pid=pid, panes=panes))
            _write(self.tmp / "var" / "state" / pid / src,
                   json.dumps({"leak": True}))
            port = self._serve()
            status, doc = self._req(
                port, f"/api/v1/plugins/{pid}/panes/p")
            self.assertEqual(status, 403, f"{src} was not refused")
            self.assertEqual(doc["error"]["code"], "forbidden")

    def test_oversize_refused_403(self):
        panes = _PANE.format(pid="big", title="Big", kind="json",
                             source_kind="state", source_file="big.json")
        self._plugin("demo", panes=panes,
                     state_files={"big.json": "x" * (256 * 1024 + 1)})
        port = self._serve()
        status, doc = self._req(port, "/api/v1/plugins/demo/panes/big")
        self.assertEqual(status, 403)
        self.assertEqual(doc["error"]["code"], "forbidden")

    def test_missing_state_file_available_false(self):
        panes = _PANE.format(pid="pending", title="Pending", kind="json",
                             source_kind="state", source_file="not-yet.json")
        self._plugin("demo", panes=panes)
        port = self._serve()
        status, doc = self._req(port, "/api/v1/plugins/demo/panes/pending")
        self.assertEqual(status, 200)
        self.assertFalse(doc["available"])
        self.assertIn("not generated", doc["reason"])
        # list endpoint marks it unavailable, never errors
        status, doc = self._req(port, "/api/v1/plugins")
        self.assertEqual(status, 200)
        self.assertFalse(doc["plugins"][0]["panes"][0]["available"])

    def test_unknown_plugin_and_pane_404(self):
        self._four_kind_plugin()
        port = self._serve()
        status, _ = self._req(port, "/api/v1/plugins/nope/panes/x")
        self.assertEqual(status, 404)
        status, _ = self._req(port, "/api/v1/plugins/demo/panes/nope")
        self.assertEqual(status, 404)
        status, _ = self._req(port, "/api/v1/plugins/Bad_ID/panes/x")
        self.assertEqual(status, 404)

    def test_zero_pane_plugin_listed_cleanly(self):
        self._plugin("quiet")  # manifest with no [[panes]]
        port = self._serve()
        status, doc = self._req(port, "/api/v1/plugins")
        self.assertEqual(status, 200)
        row = doc["plugins"][0]
        self.assertEqual(row["id"], "quiet")
        self.assertEqual(row["panes"], [])
        status, doc = self._req(port, "/api/v1/plugins/quiet/panes/x")
        self.assertEqual(status, 404)

    def test_non_loopback_unauthenticated_401(self):
        from holon.ux import web_console as wc
        auth = wc.WebAuth(path=str(self.tmp / "web_auth.json"))
        auth.set_password("test-password-123")
        # lockscreen auto + non-loopback Host → gate engages → 401 unauthenticated
        os.environ["HOLON_WEB_LOCKSCREEN_MODE"] = "auto"
        port = self._serve()
        status, doc = self._req(
            port, "/api/v1/plugins",
            headers={"Host": "console.example.com"})
        self.assertEqual(status, 401)
        self.assertEqual(doc["error"]["code"], "locked")


if __name__ == "__main__":
    unittest.main()
