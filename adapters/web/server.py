#!/usr/bin/env python3
"""The modular Chair console server (Sprint 7): stdlib HTTP + the `/api/v1/*`
projection layer + SSE push bus + static Svelte SPA.

Same port, same `HOLON_HOME`, same auth contract as the retired
`holon_web.py` — the gate/JWT/CSRF plumbing lives in `http_auth.py`
(`holon.ux.web_console` primitives), reads in `api/projections.py` +
`api/proj_topology.py` + `api/proj_runs.py` over `api/_shared.py`.

    HOLON_HOME=~/holon python3 -m adapters.web.server --host 127.0.0.1 --port 8733
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

if __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from holon.ux import web_console as wc  # noqa: E402
from adapters.web.api import actions, events, projections  # noqa: E402
from adapters.web.api import evolution as evo_proj  # noqa: E402
from adapters.web.api import plugins as plugins_proj  # noqa: E402
from adapters.web.http_auth import AuthMixin, _State  # noqa: E402

_DIST = Path(__file__).resolve().parent / "dist"
# Inline <script> tags (no src=) inside served HTML — the SvelteKit bootstrap.
_INLINE_SCRIPT_RE = re.compile(r'<script\b(?![^>]*\bsrc=)([^>]*)>', re.IGNORECASE)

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


def _home() -> Path:
    return Path(os.environ.get("HOLON_HOME")
                or Path.home() / "holon").expanduser().resolve()


_STATE = _State()


class Handler(AuthMixin, BaseHTTPRequestHandler):
    _STATE = _STATE
    server_version = "HolonConsole/2.0"
    protocol_version = "HTTP/1.1"

    # -- plumbing ---------------------------------------------------------
    def log_message(self, fmt, *args):  # quiet: the supervisor owns logs
        pass

    def _send(self, code: int, body: bytes, ctype: str,
              extra: list | None = None, csp: str | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in wc.SECURITY_HEADERS:
            if csp is not None and k.lower() == "content-security-policy":
                continue
            self.send_header(k, v)
        if csp is not None:
            self.send_header("Content-Security-Policy", csp)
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
            if size <= 0:
                return {}
            if size > 1_000_000:
                # Refuse without draining: the unread body would corrupt the
                # next request on a keep-alive connection, so close it.
                self.close_connection = True
                return {}
            return json.loads(self.rfile.read(size) or b"{}")
        except (ValueError, TypeError):
            return {}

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
            scope = unquote("/".join(parts[3:]))
            doc = projections.topology_scope(home, scope)
            if doc is None:
                return self._err(404, "not_found", f"no such scope {scope!r}")
            return self._json(200, doc)
        # /api/v1/plugins and /api/v1/plugins/<id>/panes/<pane> — read-only
        # declarative plugin panes (Phase 19A). Same auth gate as every
        # /api/v1/* read; the loader jails every source_file itself.
        if len(parts) >= 3 and parts[2] == "plugins":
            if len(parts) == 3:
                return self._json(200, plugins_proj.list_plugins(home))
            if len(parts) == 6 and parts[4] == "panes":
                try:
                    return self._json(200, plugins_proj.pane(
                        home, parts[3], parts[5]))
                except plugins_proj.PaneError as exc:
                    return self._err(exc.status, exc.code, exc.message)
                except Exception as exc:
                    return self._err(500, "projection_failed",
                                     f"{type(exc).__name__}: {exc}")
            return self._err(404, "not_found", f"no such endpoint {path!r}")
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
        # for clients that mint one via /api/session. The upstream auth gate
        # already ran for this path — `_authenticated()` covers the
        # lockscreen-off loopback case where no cookie exists at all (the old
        # jwt/st/holds-only check 403'd the console's own SSE on loopback).
        st = (qs.get("st") or [None])[0]
        st_ok = bool(st) and st in (_STATE.proof.token,
                                   getattr(_STATE, "jwt_session_token", None))
        if not (self._authenticated() or st_ok
                or _STATE.proof.holds(self.headers)):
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
            events.stream(home, self.wfile, last_event_id=last_id,
                          sock=self.connection)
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
        csp = None
        if candidate.name == "index.html":
            # SvelteKit's SPA fallback bootstraps via an inline <script>; the
            # stock `script-src 'self'` CSP refuses it and the page renders
            # blank. Mint a per-request nonce, stamp it on every inline
            # script tag, and admit exactly that nonce — 'unsafe-inline'
            # stays out of script-src.
            nonce = secrets.token_urlsafe(16)
            data = _INLINE_SCRIPT_RE.sub(
                lambda m: f'<script nonce="{nonce}"{m.group(1)}>',
                data.decode("utf-8")).encode("utf-8")
            csp = wc.html_csp(nonce)
        immutable = "/_app/" in rel and not is_index
        extra = [("Cache-Control",
                  "public, max-age=31536000, immutable" if immutable else "no-store")]
        self._send(200, data, ctype, extra, csp=csp)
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
    """Pre-pay the cold scans (topology ~20s, evolution ~17s on the live estate)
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
                    help="ignored: legacy holon_web.py is retired (tag pre-v2-legacy-web)")
    args = ap.parse_args(argv)
    serve(args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
