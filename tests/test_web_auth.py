"""The JWT lockscreen gate (UX Wave 3, P0) — zero-mock HTTP.

Every test drives the REAL handler over a socket in `lockscreen_mode=always`
against a temp `web_auth.json` (0600), exactly as the live instance runs.
Proves: unauthenticated `GET /` is ONLY the tiny lockscreen (no shell, no
bundle, no tab/dept leakage); assets and every `/api/*` route fail closed;
wrong passwords throttle to 429 with `Retry-After`; forwarded client IPs are
trusted only from a loopback peer; tampered/expired/`alg=none` JWTs fail;
a valid login issues an HttpOnly cookie that unlocks the shell and the API,
mutations still need the CSRF session token, and logout revokes the cookie.
"""

import base64
import http.client
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters" / "web"))

PASSWORD = "correct-horse-battery"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


class LockGate(unittest.TestCase):
    def setUp(self):
        import holon_web
        from tools import web_console as wc
        self.web = holon_web
        self.wc = wc
        self.tmp = tempfile.mkdtemp(prefix="holon-webauth-")
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.auth_path = os.path.join(self.tmp, "web_auth.json")
        self.auth = wc.WebAuth(self.auth_path)
        self.auth.set_password(PASSWORD)
        st = os.stat(self.auth_path)
        self.assertEqual(st.st_mode & 0o777, 0o600, "the credential store must be 0600")
        self._env = {"HOLON_HOME": self.tmp, "HOLON_WEB_LOCKSCREEN_MODE": "always",
                     "HOLON_WEB_LOGIN_RATE_LIMIT": "5",
                     "HOLON_WEB_API_RATE_LIMIT_PER_MIN": "0"}
        self._old_env = {k: os.environ.get(k) for k in self._env}
        os.environ.update(self._env)
        self.proof = holon_web.ChairProof.__new__(holon_web.ChairProof)
        # Build the proof the handler expects, then pin our WebAuth instance.
        self.proof = holon_web.ChairProof()
        self.srv = holon_web.Console(0, proof=self.proof).start()
        self.srv.webauth_obj = self.auth
        self.srv.ratelimit_obj = wc.RateLimiter(login_max=5, login_window_s=300,
                                                api_per_min=0)
        self.port = self.srv.server_address[1]
        self.addCleanup(self._stop)

    def _stop(self):
        self.srv.stop()
        for k, v in self._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def req(self, method, path, body=None, headers=None, host="holon.example.com"):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        hdrs = dict(headers or {})
        if host is not None:
            hdrs["Host"] = host
        payload = None
        if body is not None:
            payload = json.dumps(body)
            hdrs.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        hdrs_out = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, raw, hdrs_out

    def login(self, password=PASSWORD, headers=None):
        return self.req("POST", "/api/auth/login", body={"password": password},
                        headers=headers)

    def session_token(self, cookie):
        code, raw, hdrs = self.req("GET", "/api/session",
                                   headers={"Cookie": f"holon_session={cookie}"})
        self.assertEqual(code, 200, raw[:200])
        return json.loads(raw)["token"]

    # -- leakage --------------------------------------------------------------
    def test_unauthenticated_root_is_only_the_lockscreen(self):
        code, raw, hdrs = self.req("GET", "/")
        self.assertEqual(code, 401, raw[:200])
        self.assertLess(len(raw), 6144, "lockscreen must stay tiny")
        body = raw.decode("utf-8", "replace")
        self.assertIn("api/auth/login", body)
        for leak in ("openui-bundle", "Overview", "Inbox", "Departments", "Evolution",
                     "tab", "tsk_", "emp_", "dept"):
            self.assertNotIn(leak, body)
        self.assertEqual(hdrs.get("x-frame-options"), "DENY")
        self.assertEqual(hdrs.get("cache-control"), "no-store")
        self.assertIn("frame-ancestors 'none'", hdrs.get("content-security-policy", ""))

    def test_unauthenticated_assets_and_api_fail_closed(self):
        for method, path in (("GET", "/assets/openui-bundle.min.js"),
                             ("GET", "/api/page/inbox"),
                             ("GET", "/api/session"),
                             ("GET", "/api/board"),
                             ("POST", "/api/act")):
            code, raw, _ = self.req(method, path,
                                    body={"argv": ["tick"]} if method == "POST" else None)
            self.assertIn(code, (401, 403), f"{method} {path} leaked: {code} {raw[:120]!r}")
            self.assertLess(len(raw), 4096, f"{method} {path} returned a body")

    def test_unconfigured_store_fails_closed_503(self):
        missing = os.path.join(self.tmp, "absent.json")
        fresh = self.wc.WebAuth(missing)
        self.srv.webauth_obj = fresh
        code, raw, _ = self.req("GET", "/")
        self.assertEqual(code, 503, raw[:200])
        code, raw, _ = self.req("GET", "/api/page/inbox")
        self.assertIn(code, (403, 503), raw[:200])

    # -- login throttle ---------------------------------------------------------
    def test_wrong_password_then_lockout_429(self):
        codes = []
        retry = None
        for _ in range(5):
            code, raw, hdrs = self.login("wrong-guess-1")
            codes.append(code)
            retry = hdrs.get("retry-after")
        self.assertEqual(codes[:4], [401, 401, 401, 401], codes)
        self.assertEqual(codes[4], 429, codes)
        self.assertTrue(retry and int(retry) > 0, "429 must carry Retry-After")
        # Even the RIGHT password is refused while locked out.
        code, raw, hdrs = self.login(PASSWORD)
        self.assertEqual(code, 429, raw[:200])

    def test_forwarded_ip_trusted_only_from_loopback_peer(self):
        # The test client IS a loopback peer (127.0.0.1) — exactly the
        # cloudflared shape — so CF-Connecting-IP keys the bucket.
        for _ in range(5):
            self.login("nope-nope", headers={"CF-Connecting-IP": "203.0.113.7"})
        code, raw, hdrs = self.login(password=PASSWORD,
                                     headers={"CF-Connecting-IP": "203.0.113.7"})
        self.assertEqual(code, 429, "the forwarded bucket must be locked out")
        # A different forwarded IP is a fresh bucket (and this peer is loopback).
        code, raw, hdrs = self.login(headers={"CF-Connecting-IP": "203.0.113.8"})
        self.assertEqual(code, 200, raw[:200])
        # The strict unit: a non-loopback peer's headers are IGNORED.
        self.assertEqual(self.wc.client_ip({"CF-Connecting-IP": "192.0.2.1"}, "198.51.100.9"),
                         "198.51.100.9")
        self.assertEqual(self.wc.client_ip({"CF-Connecting-IP": "192.0.2.1"}, "127.0.0.1"),
                         "192.0.2.1")

    # -- JWT integrity -----------------------------------------------------------
    def _cookie(self):
        code, raw, hdrs = self.login()
        self.assertEqual(code, 200, raw[:200])
        set_cookie = hdrs.get("set-cookie", "")
        self.assertIn("HttpOnly", set_cookie)
        self.assertIn("SameSite=Strict", set_cookie)
        return set_cookie.split(";", 1)[0].split("=", 1)[1]

    def test_valid_login_unlocks_shell_and_api(self):
        cookie = self._cookie()
        code, raw, hdrs = self.req("GET", "/", headers={"Cookie": f"holon_session={cookie}"})
        self.assertEqual(code, 200, raw[:200])
        self.assertIn(b"openui-bundle", raw)
        code, raw, hdrs = self.req("GET", "/assets/openui-bundle.min.js",
                                   headers={"Cookie": f"holon_session={cookie}"})
        self.assertEqual(code, 200)
        self.assertGreater(len(raw), 1_000_000)

    def test_tampered_expired_and_alg_none_cookies_fail_closed(self):
        good = self._cookie()
        head, body, sig = good.split(".")
        tampered = f"{head}.{body}.{_b64(b'0' * 32)}"
        none_jwt = f"{_b64(json.dumps({'alg': 'none', 'typ': 'JWT'}).encode())}." \
                   f"{_b64(json.dumps({'sub': 'chair', 'exp': 9999999999}).encode())}."
        expired = self.wc.issue_hs256_jwt(
            self.auth._secret(), "chair", -60)
        for bad in (tampered, none_jwt, expired, "garbage"):
            code, raw, _ = self.req("GET", "/api/session",
                                    headers={"Cookie": f"holon_session={bad}"})
            self.assertIn(code, (401, 403), f"{bad[:30]}... accepted: {code}")

    # -- CSRF + logout -------------------------------------------------------------
    def test_mutation_needs_csrf_and_logout_revokes(self):
        cookie = self._cookie()
        token = self.session_token(cookie)
        # Cookie alone (no CSRF header): refused.
        code, raw, _ = self.req("POST", "/api/act", body={"argv": ["tick"]},
                                headers={"Cookie": f"holon_session={cookie}"})
        self.assertEqual(code, 403, raw[:200])
        # Cookie + session token: runs (tick is a known safe action).
        code, raw, _ = self.req("POST", "/api/act", body={"argv": ["tick"]},
                                headers={"Cookie": f"holon_session={cookie}",
                                         "X-Holon-Session": token})
        self.assertEqual(code, 200, raw[:300])
        # Logout clears the cookie AND revokes the JWT server-side.
        code, raw, hdrs = self.req("POST", "/api/auth/logout", body={},
                                   headers={"Cookie": f"holon_session={cookie}"})
        self.assertEqual(code, 200, raw[:200])
        self.assertIn("Max-Age=0", hdrs.get("set-cookie", ""))
        code, raw, _ = self.req("GET", "/api/session",
                                headers={"Cookie": f"holon_session={cookie}"})
        self.assertIn(code, (401, 403), "a revoked cookie still authenticated")

    def test_auth_status_reports_lock_state(self):
        code, raw, _ = self.req("GET", "/api/auth/status")
        self.assertEqual(code, 200, raw[:200])
        self.assertFalse(json.loads(raw)["authenticated"])
        cookie = self._cookie()
        code, raw, _ = self.req("GET", "/api/auth/status",
                                headers={"Cookie": f"holon_session={cookie}"})
        self.assertTrue(json.loads(raw)["authenticated"])

    def test_external_set_password_takes_effect_without_restart(self):
        """`holon web set-password` runs in a DIFFERENT process: it rewrites
        web_auth.json (new verifier + rotated JWT secret). The live server's
        WebAuth must pick that up by mtime — the old code cached the store on
        first request forever, so every password change needed a restart."""
        # A JWT minted BEFORE the rotation must die with the old secret.
        pre = self._cookie()
        self.assertIsNotNone(self.auth.verify(pre))
        other = self.wc.WebAuth(self.auth_path)
        other.set_password("rotated-horse-battery-9")
        # No reload() call: the mtime check inside check_password must see it.
        self.assertTrue(self.auth.check_password("rotated-horse-battery-9"))
        self.assertFalse(self.auth.check_password(PASSWORD))
        self.assertIsNone(self.auth.verify(pre))


if __name__ == "__main__":
    unittest.main()
