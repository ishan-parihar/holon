"""Auth/gate mixin for the modular Chair console (Sprint 8 split).

Everything between "is this request allowed" and "/api/auth/*": the
lockscreen/Cloudflare-Access gate, JWT cookie + `X-Holon-Session` CSRF,
login/logout endpoints, and per-server auth state (`_State`). Semantics are
identical to the retired `holon_web.py` — `holon.ux.web_console` owns the
primitives (PBKDF2 `web_auth.json`, HS256 JWT, Host allowlist, rate limits).
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from urllib.parse import urlparse

from holon.core import vocab  # noqa: E402
from holon.ux import web_console as wc  # noqa: E402


def _web_num(key: str, default):
    raw = os.environ.get({"lockscreen_mode": "HOLON_WEB_LOCKSCREEN_MODE",
                          "login_rate_limit": "HOLON_WEB_LOGIN_RATE_LIMIT",
                          "login_rate_window_s": "HOLON_WEB_LOGIN_RATE_WINDOW_S",
                          "api_rate_limit_per_min": "HOLON_WEB_API_RATE_LIMIT_PER_MIN",
                          "jwt_ttl_s": "HOLON_WEB_JWT_TTL_S"}.get(key, ""))
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass
    cfg = wc._instance_web_config()
    val = cfg.get(key, default)
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _hosts():
    raw = os.environ.get("HOLON_WEB_HOSTS") or ""
    return tuple(h.strip() for h in raw.split(",") if h.strip()) or wc.DEFAULT_HOSTS


class _State:
    """Per-server auth/rate-limit state (mirrors holon_web's lazily-built trio)."""

    def __init__(self):
        self.proof = wc.ChairProof(hosts=_hosts())
        self.webauth = None
        self._ratelimiter = None
        self._lock = threading.Lock()
        self.sse_clients = 0

    def auth(self):
        with self._lock:
            if self.webauth is None:
                self.webauth = wc.WebAuth(
                    ttl_s=int(_web_num("jwt_ttl_s", 28800) or 28800))
                self._ratelimiter = wc.RateLimiter(
                    login_max=int(_web_num("login_rate_limit", 5) or 5),
                    login_window_s=float(_web_num("login_rate_window_s", 300) or 300),
                    api_per_min=int(_web_num("api_rate_limit_per_min", 180) or 180))
            return self.webauth

    def ratelimit(self):
        self.auth()
        return self._ratelimiter


class AuthMixin:
    """Handler mixin: cookie/JWT auth, lockscreen gate, /api/auth/* endpoints."""

    _STATE: _State  # bound by the concrete Handler

    # -- plumbing ---------------------------------------------------------
    def _cookie_jwt(self) -> str:
        try:
            raw = str(self.headers.get("Cookie") or "")
        except Exception:
            return ""
        for part in raw.split(";"):
            part = part.strip()
            if part.startswith("holon_session="):
                return part.split("=", 1)[1].strip()
        return ""

    # -- auth gate ----------------------------------------------------------
    def _peer_ip(self) -> str:
        try:
            return str(self.client_address[0]) if self.client_address else ""
        except Exception:
            return ""

    def _client_ip(self) -> str:
        return wc.client_ip(self.headers, self._peer_ip())

    def _lockscreen_required(self) -> bool:
        mode = str(os.environ.get("HOLON_WEB_LOCKSCREEN_MODE")
                   or wc._instance_web_config().get("lockscreen_mode")
                   or "always").strip().lower()
        if mode == "always":
            return True
        if mode == "off":
            return False
        if self._STATE.proof.access_configured():
            return False
        host = str(self.headers.get("Host") or "")
        return not wc.is_loopback_host(host)

    def _jwt_authed(self, cookie: str | None = None) -> bool:
        cookie = cookie if cookie is not None else self._cookie_jwt()
        if not cookie:
            return False
        auth = self._STATE.auth()
        return bool(auth.configured() and auth.verify(cookie))

    def _authenticated(self) -> bool:
        if not self._lockscreen_required():
            return True
        auth = self._STATE.auth()
        if auth.configured() and auth.verify(self._cookie_jwt()):
            return True
        return bool(self._STATE.proof.access_ok(self.headers))

    def _host_allowed_without_lockscreen(self) -> bool:
        host = str(self.headers.get("Host") or "")
        if wc.is_loopback_host(host):
            return True
        return bool(self._STATE.proof.host_ok(self.headers))

    def _gate_api(self) -> bool:
        """True when the request may proceed; writes the refusal itself."""
        path = urlparse(self.path).path
        if path.startswith("/api/") and path != "/api/auth/status":
            if not self._STATE.ratelimit().api_ok(self._client_ip()):
                self._json(429, {"error": {"code": "rate_limited",
                                           "message": "rate limited",
                                           "fix_hint": "slow down"}},
                           [("Retry-After", "60")])
                return False
        return True

    def _gate_auth(self) -> bool:
        """The lockscreen/Access gate for every non-auth route."""
        if not self._lockscreen_required():
            if not self._host_allowed_without_lockscreen():
                self._err(403, "forbidden",
                          "loopback or verified Cloudflare Access only")
                return False
            return True
        if self._authenticated():
            return True
        auth = self._STATE.auth()
        if not auth.configured():
            self._err(403, "auth_not_configured",
                      "authentication not configured; run `holon web set-password`")
        else:
            self._err(401, "locked", "authenticate first")
        return False

    # -- auth endpoints ----------------------------------------------------
    def _auth_status(self):
        if not self._lockscreen_required():
            return self._json(200, {"authenticated": True, "lockscreen": False})
        auth = self._STATE.auth()
        if not auth.configured():
            return self._json(503, {"error": "authentication not configured"})
        return self._json(200, {"authenticated": bool(self._authenticated()),
                                "lockscreen": True})

    def _auth_login(self):
        ip = self._client_ip()
        rl = self._STATE.ratelimit()
        retry = rl.login_retry_after(ip)
        if retry > 0:
            return self._json(429, {"error": "too many failed attempts"},
                              [("Retry-After", str(int(retry) + 1))])
        auth = self._STATE.auth()
        if not auth.configured():
            return self._json(503, {"error": "authentication not configured; "
                                            "run `holon web set-password`"})
        payload = self._body()
        if not auth.check_password(str(payload.get("password") or "")):
            rl.login_failed(ip)
            retry = rl.login_retry_after(ip)
            extra = [("Retry-After", str(int(retry) + 1))] if retry > 0 else []
            return self._json(429 if retry > 0 else 401,
                              {"error": "invalid password"}, extra)
        rl.login_ok(ip)
        token = auth.issue(vocab.CHAIR)
        host = str(self.headers.get("Host") or "")
        secure = ("; Secure" if (str(self.headers.get("X-Forwarded-Proto") or "") == "https"
                                 or not wc.is_loopback_host(host)) else "")
        cookie = (f"holon_session={token}; Path=/; HttpOnly; SameSite=Strict{secure}")
        return self._json(200, {"authenticated": True}, [("Set-Cookie", cookie)])

    def _auth_logout(self):
        auth = self._STATE.auth()
        if auth.configured():
            auth.revoke(self._cookie_jwt())
        host = str(self.headers.get("Host") or "")
        secure = ("; Secure" if (str(self.headers.get("X-Forwarded-Proto") or "") == "https"
                                 or not wc.is_loopback_host(host)) else "")
        cookie = ("holon_session=; Path=/; HttpOnly; SameSite=Strict; "
                  f"Max-Age=0{secure}")
        return self._json(200, {"authenticated": False}, [("Set-Cookie", cookie)])
