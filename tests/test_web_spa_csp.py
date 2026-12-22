"""Regression: the SvelteKit SPA shell must boot under the served CSP.

The blank-dashboard defect (2026-12-21): `dist/index.html` bootstraps via an
inline <script>, but every response carried `script-src 'self'` with no nonce
— the browser refused the bootstrap and all six routes rendered blank. The
server now mints a per-request nonce (wc.html_csp), stamps it on every inline
<script> tag, and keeps 'unsafe-inline' out of script-src.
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
from unittest import mock

from holon.ux import web_console as wc

from adapters.web import server as web_server

_INDEX = """<!doctype html>
<html><head>
<link href="/_app/immutable/entry/app.X.js" rel="modulepreload">
<link href="/_app/immutable/assets/0.X.css" rel="stylesheet">
<script src="/_app/immutable/entry/start.X.js"></script>
</head><body>
<script>
	{ __sveltekit_x = { base: "" } };
</script>
</body></html>
"""


def _req(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    conn.request(method, path,
                 body=json.dumps(body) if body is not None else None,
                 headers={"Content-Type": "application/json", **(headers or {})})
    resp = conn.getresponse()
    data = resp.read()
    conn.close()
    return resp.status, dict(resp.getheaders()), data


class SpaCspTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        root = Path(self._td.name)
        self.home = root / "home"
        self.home.mkdir()
        dist = root / "dist"
        (dist / "_app" / "immutable" / "entry").mkdir(parents=True)
        (dist / "_app" / "immutable" / "assets").mkdir(parents=True)
        (dist / "index.html").write_text(_INDEX, encoding="utf-8")
        (dist / "_app" / "immutable" / "entry" / "app.X.js").write_text(
            "console.log('app')\n", encoding="utf-8")
        (dist / "_app" / "immutable" / "entry" / "start.X.js").write_text(
            "console.log('start')\n", encoding="utf-8")
        (dist / "_app" / "immutable" / "assets" / "0.X.css").write_text(
            "body{color:#fff}\n", encoding="utf-8")
        self._old_home = os.environ.get("HOLON_HOME")
        home = self.home  # a Path, never a Home object
        os.environ["HOLON_HOME"] = str(home)
        web_server._STATE.webauth = None
        web_server._STATE.sse_clients = 0
        web_server._STATE.jwt_session_token = None
        self._dist_patcher = mock.patch.object(web_server, "_DIST", dist)
        self._dist_patcher.start()
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
        httpd.daemon_threads = True
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        self.port = httpd.server_address[1]

    def tearDown(self):
        self._dist_patcher.stop()
        if self._old_home is None:
            os.environ.pop("HOLON_HOME", None)
        else:
            os.environ["HOLON_HOME"] = self._old_home
        self._td.cleanup()

    def _login(self) -> str:
        auth = wc.WebAuth(path=str(self.home / "web_auth.json"))
        if not auth.configured():
            auth.set_password("test-password-123")
        status, hdrs, _ = _req(self.port, "POST", "/api/auth/login",
                               {"password": "test-password-123"})
        self.assertEqual(status, 200)
        return hdrs.get("Set-Cookie", "").split(";", 1)[0]

    @staticmethod
    def _csp_nonce(csp: str) -> str:
        for directive in csp.split(";"):
            directive = directive.strip()
            if directive.startswith("script-src"):
                for tok in directive.split():
                    if tok.startswith("'nonce-"):
                        return tok[len("'nonce-"):-1]
        return ""

    def test_index_html_nonce_authorizes_every_inline_script(self):
        cookie = self._login()
        status, hdrs, body = _req(self.port, "GET", "/",
                                  headers={"Cookie": cookie})
        self.assertEqual(status, 200)
        csp = hdrs.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        script_src = next(d.strip() for d in csp.split(";")
                          if d.strip().startswith("script-src"))
        self.assertNotIn("'unsafe-inline'", script_src)
        nonce = self._csp_nonce(csp)
        self.assertTrue(nonce)
        html = body.decode("utf-8")
        # every inline <script> (no src=) carries exactly this nonce
        import re
        inline = re.findall(r"<script\b(?![^>]*\bsrc=)[^>]*>", html)
        self.assertTrue(inline)
        for tag in inline:
            self.assertIn(f'nonce="{nonce}"', tag)
        # external scripts are untouched (nonce optional, must not break)
        self.assertIn('<script src="/_app/immutable/entry/start.X.js"></script>',
                      html)

    def test_nonce_is_fresh_per_request(self):
        cookie = self._login()
        _, h1, _ = _req(self.port, "GET", "/", headers={"Cookie": cookie})
        _, h2, _ = _req(self.port, "GET", "/", headers={"Cookie": cookie})
        self.assertNotEqual(self._csp_nonce(h1["Content-Security-Policy"]),
                            self._csp_nonce(h2["Content-Security-Policy"]))

    def test_spa_fallback_routes_get_nonces_too(self):
        cookie = self._login()
        for path in ("/objectives", "/runs", "/no-such-route"):
            status, hdrs, body = _req(self.port, "GET", path,
                                      headers={"Cookie": cookie})
            self.assertEqual(status, 200, path)
            self.assertIn("text/html", hdrs.get("Content-Type", ""))
            nonce = self._csp_nonce(hdrs.get("Content-Security-Policy", ""))
            self.assertTrue(nonce, path)
            self.assertIn(f'nonce="{nonce}"', body.decode("utf-8"))

    def test_referenced_assets_200_correct_mime(self):
        cookie = self._login()
        for path, ctype in (
                ("/_app/immutable/entry/app.X.js", "application/javascript"),
                ("/_app/immutable/entry/start.X.js", "application/javascript"),
                ("/_app/immutable/assets/0.X.css", "text/css")):
            status, hdrs, body = _req(self.port, "GET", path,
                                      headers={"Cookie": cookie})
            self.assertEqual(status, 200, path)
            self.assertIn(ctype, hdrs.get("Content-Type", ""), path)
            self.assertGreater(len(body), 0, path)
            self.assertNotIn(b"<!doctype", body.lower(), path)

    def test_static_assets_keep_strict_csp(self):
        cookie = self._login()
        _, hdrs, _ = _req(self.port, "GET",
                          "/_app/immutable/entry/app.X.js",
                          headers={"Cookie": cookie})
        csp = hdrs.get("Content-Security-Policy", "")
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn("'nonce-", csp)


if __name__ == "__main__":
    unittest.main()
