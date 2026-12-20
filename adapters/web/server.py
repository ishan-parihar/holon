#!/usr/bin/env python3
"""The modular Chair console server (Sprint 7): stdlib HTTP + the `/api/v1/*`
projection layer + SSE push bus + static Svelte SPA.

Replaces `holon_web.py` as the supervised `web-console` child — same port,
same `HOLON_HOME`, same auth contract (`web_auth.json` PBKDF2 + HS256 JWT +
`X-Holon-Session` CSRF + Host allowlist + Cloudflare Access gate + login rate
limits, all from `holon.ux.web_console`). `holon_web.py` stays untouched for
instant rollback: repoint `service.toml`'s argv back and restart.

    HOLON_HOME=~/holon python3 -m adapters.web.server --host 127.0.0.1 --port 8733
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

if __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from holon.core import vocab  # noqa: E402
from holon.ux import web_console as wc  # noqa: E402
from adapters.web.api import actions, events, projections  # noqa: E402
from adapters.web.api import evolution as evo_proj  # noqa: E402

_DIST = Path(__file__).resolve().parent / "dist"
_MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
    ".webmanifest": "application/manifest+json",
}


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


def _hosts():
    raw = os.environ.get("HOLON_WEB_HOSTS") or ""
    return tuple(h.strip() for h in raw.split(",") if h.strip()) or wc.DEFAULT_HOSTS


def _home() -> Path:
    return Path(os.environ.get("HOLON_HOME")
                or Path.home() / "holon").expanduser().resolve()


_STATE = _State()


class Handler(BaseHTTPRequestHandler):
    server_version = "HolonConsole/2.0"
    protocol_version = "HTTP/1.1"

    # -- plumbing ---------------------------------------------------------
    def log_message(self, fmt, *args):  # quiet: the supervisor owns logs
        pass

    def _send(self, code: int, body: bytes, ctype: str,
              extra: list | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in wc.SECURITY_HEADERS:
            self.send_header(k, v)
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _json(self, code: int, payload, extra=None) -> None:
        self._send(code, json.dumps(payload, default=str).encode(),
                   "application/json", extra)

    def _err(self, status: int, code: str, message: str, fix_hint: str = "") -> None:
        self._json(status, {"error": {"code": code, "message": message,
                                      "fix_hint": fix_hint}})

    def _body(self) -> dict:
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if size <= 0 or size > 1_000_000:
                return {}
            return json.loads(self.rfile.read(size) or b"{}")
        except (ValueError, TypeError):
            return {}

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

    # -- auth gate (identical semantics to holon_web.py) -------------------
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
        if _STATE.proof.access_configured():
            return False
        host = str(self.headers.get("Host") or "")
        return not wc.is_loopback_host(host)

    def _jwt_authed(self, cookie: str | None = None) -> bool:
        cookie = cookie if cookie is not None else self._cookie_jwt()
        if not cookie:
            return False
        auth = _STATE.auth()
        return bool(auth.configured() and auth.verify(cookie))

    def _authenticated(self) -> bool:
        if not self._lockscreen_required():
            return True
        auth = _STATE.auth()
        if auth.configured() and auth.verify(self._cookie_jwt()):
            return True
        return bool(_STATE.proof.access_ok(self.headers))

    def _host_allowed_without_lockscreen(self) -> bool:
        host = str(self.headers.get("Host") or "")
        if wc.is_loopback_host(host):
            return True
        return bool(_STATE.proof.host_ok(self.headers))

    def _gate_api(self) -> bool:
        """True when the request may proceed; writes the refusal itself."""
        path = urlparse(self.path).path
        if path.startswith("/api/") and path != "/api/auth/status":
            if not _STATE.ratelimit().api_ok(self._client_ip()):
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
        auth = _STATE.auth()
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
        auth = _STATE.auth()
        if not auth.configured():
            return self._json(503, {"error": "authentication not configured"})
        return self._json(200, {"authenticated": bool(self._authenticated()),
                                "lockscreen": True})

    def _auth_login(self):
        ip = self._client_ip()
        rl = _STATE.ratelimit()
        retry = rl.login_retry_after(ip)
        if retry > 0:
            return self._json(429, {"error": "too many failed attempts"},
                              [("Retry-After", str(int(retry) + 1))])
        auth = _STATE.auth()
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
        auth = _STATE.auth()
        if auth.configured():
            auth.revoke(self._cookie_jwt())
        host = str(self.headers.get("Host") or "")
        secure = ("; Secure" if (str(self.headers.get("X-Forwarded-Proto") or "") == "https"
                                 or not wc.is_loopback_host(host)) else "")
        cookie = ("holon_session=; Path=/; HttpOnly; SameSite=Strict; "
                  f"Max-Age=0{secure}")
        return self._json(200, {"authenticated": False}, [("Set-Cookie", cookie)])

    # -- API v1 ------------------------------------------------------------
    _V1_GET = {
        "health": lambda h, q: projections.health(h),
        "deck": lambda h, q: projections.deck(h),
        "objectives": lambda h, q: projections.objectives(h),
        "contracts": lambda h, q: projections.contracts(h),
        "topology": lambda h, q: projections.topology(h),
        "evolution": lambda h, q: evo_proj.evolution(h),
        "alerts": lambda h, q: {"alerts": projections.alerts(
            h, since=(q.get("since") or [None])[0],
            limit=int((q.get("limit") or ["200"])[0] or 200))},
        "brief": lambda h, q: projections.brief(
            h, altitude=(q.get("altitude") or ["ceo"])[0],
            dept=(q.get("dept") or [None])[0],
            process=(q.get("process") or [None])[0],
            budget=int(q["budget"][0]) if q.get("budget") else None),
        "runs": lambda h, q: {"runs": projections.recent_runs(
            h, limit=int((q.get("limit") or ["25"])[0] or 25),
            offset=int((q.get("offset") or ["0"])[0] or 0),
            scope=(q.get("scope") or [None])[0],
            kind=(q.get("kind") or [None])[0])},
        "actions": lambda h, q: {"actions": actions.list_actions()},
    }

    def _api_v1_get(self, path: str, qs: dict) -> None:
        home = _home()
        if path == "/api/v1/health":
            # Public liveness: zero org data, allowed before the auth gate.
            return self._json(200, projections.health(home))
        parts = [p for p in path.split("/") if p]
        # /api/v1/topology/<scope>
        if len(parts) >= 4 and parts[2] == "topology" and parts[3]:
            scope = "/".join(parts[3:])
            doc = projections.topology_scope(home, scope)
            if doc is None:
                return self._err(404, "not_found", f"no such scope {scope!r}")
            return self._json(200, doc)
        name = parts[2] if len(parts) >= 3 else ""
        fn = self._V1_GET.get(name)
        if fn is None:
            return self._err(404, "not_found", f"no such endpoint {path!r}")
        try:
            return self._json(200, fn(home, qs))
        except Exception as exc:
            return self._err(500, "projection_failed",
                             f"{type(exc).__name__}: {exc}")

    def _api_v1_events(self, qs: dict) -> None:
        """SSE stream — same auth gate as every /api/v1/* route."""
        home = _home()
        last_id = None
        try:
            last_id = self.headers.get("Last-Event-ID")
        except Exception:
            last_id = None
        if not last_id:
            last_id = (qs.get("lastEventId") or qs.get("last_event_id")
                       or [None])[0]
        # EventSource cannot set headers/cookies cross-origin reliably; the
        # JWT cookie IS sent same-origin, and `?st=` carries the session token
        # for clients that mint one via /api/session.
        st = (qs.get("st") or [None])[0]
        jwt_ok = self._jwt_authed()
        st_ok = bool(st) and st in (_STATE.proof.token,
                                   getattr(_STATE, "jwt_session_token", None))
        if not (jwt_ok or st_ok or _STATE.proof.holds(self.headers)):
            return self._err(403, "forbidden", "no session proof")
        if _STATE.sse_clients >= events.MAX_CLIENTS:
            return self._err(429, "too_many_clients",
                             f"SSE client cap ({events.MAX_CLIENTS}) reached",
                             "close another dashboard tab")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        for k, v in wc.SECURITY_HEADERS:
            if k.lower() != "cache-control":
                self.send_header(k, v)
        self.end_headers()
        _STATE.sse_clients += 1
        try:
            events.stream(home, self.wfile, last_event_id=last_id)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            _STATE.sse_clients = max(0, _STATE.sse_clients - 1)

    def _api_v1_act(self) -> None:
        payload = self._body()
        token = str(payload.get("action") or payload.get("token") or "")
        # CSRF double-submit for cookie-authed mutations (same rule as
        # holon_web): the session token must ride X-Holon-Session.
        cookie = self._cookie_jwt()
        if cookie and _STATE.auth().configured() and _STATE.auth().verify(cookie):
            given = str(self.headers.get("X-Holon-Session") or "")
            minted = getattr(_STATE, "jwt_session_token", None)
            if given != _STATE.proof.token and (not minted or given != minted):
                return self._err(403, "csrf", "missing or invalid CSRF token",
                                 "send X-Holon-Session matching /api/session")
        try:
            result = actions.dispatch(_home(), token, payload)
        except actions.ActError as exc:
            return self._err(exc.status, exc.code, exc.message, exc.fix_hint)
        # A mutation just changed the estate: drop every read cache so the
        # next GET/SSE tick sees it immediately, not at TTL expiry.
        projections.clear_cache()
        events.invalidate()
        self._json(200, result)

    # -- static SPA ---------------------------------------------------------
    def _static(self, path: str) -> bool:
        """Serve `dist/` with SPA fallback; `/_app/` hashed assets get
        immutable caching, HTML and everything else no-store. Path traversal
        is refused before any filesystem touch."""
        from urllib.parse import unquote
        rel = unquote(path).lstrip("/")
        if ".." in rel.split("/") or rel.startswith("/"):
            return False
        candidate = (_DIST / rel) if rel else (_DIST / "index.html")
        is_index = False
        if not candidate.is_file():
            candidate = _DIST / "index.html"
            is_index = True
        if not candidate.is_file():
            return False
        try:
            resolved = candidate.resolve()
            if not str(resolved).startswith(str(_DIST.resolve())):
                return False
        except OSError:
            return False
        ctype = _MIME.get(candidate.suffix.lower(), "application/octet-stream")
        data = candidate.read_bytes()
        immutable = "/_app/" in rel and not is_index
        extra = [("Cache-Control",
                  "public, max-age=31536000, immutable" if immutable else "no-store")]
        self._send(200, data, ctype, extra)
        return True

    # -- verbs ---------------------------------------------------------------
    def do_HEAD(self):  # noqa: N802
        self._get(head_only=True)

    def do_GET(self):  # noqa: N802
        self._get()

    def _get(self, head_only: bool = False):
        self._head_only = head_only
        try:
            return self._route_get()
        finally:
            self._head_only = False

    def _route_get(self):
        parsed = urlparse(self.path)
        path, qs = parsed.path, parse_qs(parsed.query)
        if not self._gate_api():
            return
        # Public routes first.
        if path == "/api/v1/health":
            return self._api_v1_get(path, qs)
        if path == "/api/auth/status":
            return self._auth_status()
        # Everything else sits behind the lockscreen/Access gate.
        if not self._gate_auth():
            return
        if path == "/api/auth/login":
            return self._auth_status()
        if path == "/api/session":
            if not (_STATE.proof.host_ok(self.headers) or self._authenticated()):
                return self._err(403, "forbidden", "loopback or verified identity only")
            if not _STATE.proof.host_ok(self.headers):
                _STATE.proof.mint()
                _STATE.jwt_session_token = _STATE.proof.token
            elif self._jwt_authed():
                _STATE.jwt_session_token = _STATE.proof.token
            return self._json(200, {"token": _STATE.proof.token,
                                    "actions": actions.list_actions()})
        if path == "/api/v1/events":
            return self._api_v1_events(qs)
        if path.startswith("/api/v1/"):
            # /api/v1/* reads additionally accept the session token via header
            # for non-browser clients; the JWT/Access gate already ran.
            return self._api_v1_get(path, qs)
        # SPA static.
        if path.startswith("/api/"):
            return self._err(404, "not_found", "no such api route")
        if self._static(path):
            return
        self._err(404, "not_found", "not found")

    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if not self._gate_api():
                return
            if path == "/api/auth/login":
                return self._auth_login()
            if path == "/api/auth/logout":
                return self._auth_logout()
            if not self._gate_auth():
                return
            if path == "/api/v1/act":
                return self._api_v1_act()
            return self._err(404, "not_found", "no such route")
        except Exception as exc:
            return self._err(500, "handler_error", f"{type(exc).__name__}: {exc}")


def _warm_caches(home: Path) -> None:
    """Pre-pay the cold scans (topology ~25s, evolution ~18s on the live estate)
    in a daemon thread so the first dashboard hit answers from TTL cache."""
    def _run():
        for fn in (projections.deck, projections.topology,
                   lambda h: evo_proj.evolution(h), projections.objectives,
                   lambda h: projections.alerts(h, limit=50)):
            try:
                fn(home)
            except Exception:
                pass
    threading.Thread(target=_run, daemon=True).start()


def serve(host: str = "127.0.0.1", port: int = 8733) -> None:
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    _warm_caches(_home())
    print(f"holon console: http://{host}:{port} "
          f"(home={_home()}, dist={_DIST})", file=sys.stderr)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="adapters.web.server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8733)
    ap.add_argument("--serve-legacy", action="store_true",
                    help="ignored: legacy holon_web.py remains the rollback path")
    args = ap.parse_args(argv)
    serve(args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
