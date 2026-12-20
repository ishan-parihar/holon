#!/usr/bin/env python3
"""The per-request Chair proof for a loopback surface (W-0), the fail-closed
Cloudflare Access gate for the tunneled hostname (UX Wave 2), and the app-native
JWT lockscreen (UX Wave 3, P0): HS256 session cookies, a 0600 credential store,
and proxy-aware rate limiting in front of every route.

WHY THIS EXISTS, AND WHAT IT IS NOT. `Auth.principal()` in `holon/execution/security.py` hashes one
key and gives every chair-kind command `return True`; the Chair key is a 0600 file the running user
can read, and the CLI takes no `--chair-key` flag. MEASURED 2026-11-26 with every token env var
unset: `holon whoami` answered `{"principal":"chair"}` and `plan approve <bogus ref>` cleared the
actor gate, dying on ref lookup rather than on auth. So Chair authority is a PROCESS boundary, not a
session one: any process running as this OS user is the Chair, with nothing to prove per request.

That is fine for a CLI the operator types into. It is not fine for a page, because a page is the
first surface where a REMOTE input reaches that process. LAN-bind would hand every host on the
network `plan approve`, `hr fire`, `config set` and `restore` from any unauthenticated POST, and a
loopback page with no proof of its own hands the same set to any script that gets itself rendered.

This is NOT a kernel change. Law 2 puts harness specifics in `adapters/`, and a credential is a
harness concern. The kernel's seat stays where it is; a surface that wants per-request proof
carries its own, and this is the smallest thing that carries it.

THE GUARDS, each with a case in `tests/test_telegram_surface.py` (loopback) and
`tests/test_web_console_http.py` (Access):

  1. A per-session token. One random value per server start, minted in memory and never written to
     disk. No token in the request, no Chair authority -- an anonymous request is refused.
  2. A `Host` allowlist. A borrowed token from another origin is refused, so a DNS-rebinding or a
     copy-pasted URL does not carry authority with it. Loopback hosts (`127.0.0.1`, `localhost`,
     `[::1]`) are trusted by construction: the server binds loopback and only a local process can
     speak to it. Any other `Host` (the tunnel hostname) must ALSO carry a verified Cloudflare
     Access identity -- guard 4.
  3. A confirm step on the destructive verbs. Every verb on the wipe-and-fire list needs the
     caller to say it means it, which is the same shape as the Telegram surface's two-tap confirm.
  4. **CLOUDFLARE ACCESS, FAIL CLOSED (UX Wave 2).** A non-loopback `Host` is admitted only with a
     `Cf-Access-Jwt-Assertion` whose RS256 signature verifies against the Cloudflare Access JWKS
     (`https://<team>.cloudflareaccess.com/cdn-cgi/access/certs`), whose `iss` names that team,
     whose `aud` matches the configured application audience, and — when `allowed_emails` is
     configured — whose `email` is on the list. The mapped session token is never minted to an
     unverified non-loopback request, and `holds()` refuses one even with the session token: a
     token borrowed from a loopback session must not travel to the public hostname. When Access
     is not configured (no team/aud), every non-loopback request is refused — the tunnel may be
     routed, but until the Access application exists the hostname stays closed. The
     `Cf-Access-Authenticated-User-Email` header alone proves NOTHING (any client can send it);
     only the signed JWT counts. Configuration (`docs/BYLAWS.md` §6 `[web]`): env vars win, then
     `$HOLON_HOME/holon.toml` `[web]` keys (`access_team_domain`, `access_aud`,
     `allowed_emails`, `access_jwks_url` for tests). Stdlib only: the RSA verification is a
     hand-rolled RSASSA-PKCS1-v1_5 check over `pow(sig, e, n)` — the kernel stays dependency-free
     (law 1) and a JWT library would be the first non-stdlib import on this surface.

USAGE. `proof = ChairProof(); proof.mint()` once at serve start; then `proof.holds(headers)` per
request and `proof.needs_confirm(argv)` before the destructive ones.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.request

__all__ = ["ChairProof", "TOKEN_HEADER", "DESTRUCTIVE", "needs_confirm", "holds",
           "host_name", "is_loopback_host", "verify_access_jwt",
           "WebAuth", "WebAuthNotConfigured", "verify_hs256_jwt", "issue_hs256_jwt",
           "RateLimiter", "client_ip", "SECURITY_HEADERS", "html_csp", "COOKIE_NAME"]

# The header a request carries the session token in. Lower-cased because `http.server` hands
# headers to a handler as a `Message`, whose lookup is case-insensitive but whose storage is not.
TOKEN_HEADER = "X-Holon-Session"

# THE VERBS THAT WIPE OR FIRE. Everything else is a read, and a read needs only the token. This is
# the same division the kernel's own actor classes draw; restating it here is deliberate, because a
# confirm is a SURFACE concern -- the kernel decides who may act, the surface decides whether the
# person meant it. Short verbs first so `needs_confirm("plan approve 42")` matches on the second
# word and `needs_confirm("approve 42")` matches on the first.
_DESTRUCTIVE_VERBS = {
    "approve", "reject", "grade", "fire", "hire", "cancel", "supersede", "replan",
    "answer", "ack", "declare", "judge", "revert", "restore", "set", "delete", "purge",
}
_DESTRUCTIVE_GROUPS = {"plan", "msg", "task", "hr", "dream", "manifest", "audit", "config",
                       "keys", "backup", "restore", "gc", "isolation", "event"}

# The value a `Host` header must have. Loopback only, by the operator's ruling: the console binds
# 127.0.0.1 and a LAN binding is a different decision with a different threat model.
DEFAULT_HOSTS = ("127.0.0.1", "localhost", "[::1]")
_LOOPBACK_HOSTS = frozenset(DEFAULT_HOSTS)

# Config discovery for the Access gate (BYLAWS §6 `[web]`). Env first, then the instance config.
_ENV_KEYS = {
    "access_team_domain": "HOLON_WEB_ACCESS_TEAM_DOMAIN",
    "access_aud": "HOLON_WEB_ACCESS_AUD",
    "allowed_emails": "HOLON_WEB_ALLOWED_EMAILS",
    "access_jwks_url": "HOLON_WEB_ACCESS_JWKS_URL",
    "lockscreen_mode": "HOLON_WEB_LOCKSCREEN_MODE",
    "login_rate_limit": "HOLON_WEB_LOGIN_RATE_LIMIT",
    "login_rate_window_s": "HOLON_WEB_LOGIN_RATE_WINDOW_S",
    "api_rate_limit_per_min": "HOLON_WEB_API_RATE_LIMIT_PER_MIN",
    "jwt_ttl_s": "HOLON_WEB_JWT_TTL_S",
}

# The DER DigestInfo prefix for SHA-256 inside a PKCS#1 v1.5 signature block.
_SHA256_DER_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


def host_name(header: str) -> str:
    """THE ONE PLACE A `Host` IS NORMALISED, because two readers of one rule is the merge case.

    A browser sends the port: `Host` on a loopback page is `127.0.0.1:8731`, not `127.0.0.1`. My
    first draft compared the header literally in `holds` and stripped the port in `host_ok` -- so
    the loopback the console exists to serve was refused by the very guard meant to admit it, and
    only the endpoint that handes out the token worked. One function, both callers.
    """
    raw = str(header or "").strip()
    if raw.startswith("["):                      # IPv6: [::1]:8731 -- the brackets hold the host
        return raw[1:].split("]", 1)[0]
    return raw.split(":", 1)[0]                  # IPv4 and a name: the port is after the colon


def is_loopback_host(host: str) -> bool:
    """Loopback by construction: the console binds 127.0.0.1, so only a local process can reach
    it under these names. Everything else arrives through the tunnel and must prove Access."""
    return host_name(host) in _LOOPBACK_HOSTS


def needs_confirm(argv) -> bool:
    """Does this command wipe or fire? True means the surface must make the caller say so.

    `plan approve 42` is destructive (the group is `plan`, the verb is `approve`);
    `plan queue` is not (the group is `plan`, the verb is `queue`); `approve 42` with no group is
    still destructive, because a bare verb reads as the action itself.
    """
    raw = argv if isinstance(argv, (list, tuple)) else str(argv or "").split()
    parts = [str(p) for p in raw]
    if not parts:
        return False
    if parts[0] in _DESTRUCTIVE_VERBS:
        return True
    return len(parts) > 1 and parts[0] in _DESTRUCTIVE_GROUPS and parts[1] in _DESTRUCTIVE_VERBS


# --- Cloudflare Access JWT verification (stdlib RS256) --------------------------------------

def _b64url_decode(segment: str) -> bytes:
    pad = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + pad)


def _rsa_verify_rs256(signing_input: bytes, signature: bytes, jwk: dict) -> bool:
    """RSASSA-PKCS1-v1_5/SHA-256 verification with bignum pow — no crypto dependency."""
    try:
        n = int.from_bytes(_b64url_decode(jwk["n"]), "big")
        e = int.from_bytes(_b64url_decode(jwk["e"]), "big")
    except (KeyError, ValueError):
        return False
    if n <= 0 or e <= 0:
        return False
    k = (n.bit_length() + 7) // 8
    if len(signature) != k:
        return False
    em = pow(int.from_bytes(signature, "big"), e, n).to_bytes(k, "big")
    digest = hashlib.sha256(signing_input).digest()
    expected_tail = _SHA256_DER_PREFIX + digest
    if len(em) < len(expected_tail) + 11 or em[:2] != b"\x00\x01":
        return False
    sep = em.find(b"\x00", 2)
    if sep < 10 or em[2:sep] != b"\xff" * (sep - 2):
        return False
    return em[sep + 1:] == expected_tail


def verify_access_jwt(token: str, *, jwks: dict, audience: str | None,
                      team_domain: str | None, allowed_emails=(),
                      now_s: float | None = None) -> dict | None:
    """Verify a `Cf-Access-Jwt-Assertion` and return its claims, or None.

    Fails closed on every doubt: malformed token, wrong alg, unknown `kid`, bad signature,
    expired/not-yet-valid, wrong issuer (when the team is configured), wrong audience (when
    configured), or an email outside the allowlist (when configured). Stdlib only.
    """
    try:
        head_b64, body_b64, sig_b64 = str(token or "").split(".")
        header = json.loads(_b64url_decode(head_b64))
        claims = json.loads(_b64url_decode(body_b64))
        signature = _b64url_decode(sig_b64)
    except (ValueError, TypeError):
        return None
    if not isinstance(header, dict) or not isinstance(claims, dict):
        return None
    if header.get("alg") != "RS256" or not header.get("kid"):
        return None
    keys = (jwks or {}).get("keys") or []
    jwk = next((k for k in keys if isinstance(k, dict) and k.get("kid") == header["kid"]
                and k.get("kty", "RSA") == "RSA"), None)
    if jwk is None:
        return None
    signing_input = f"{head_b64}.{body_b64}".encode()
    if not _rsa_verify_rs256(signing_input, signature, jwk):
        return None
    now_s = time.time() if now_s is None else now_s
    try:
        if float(claims.get("exp") or 0) <= now_s:
            return None
        if claims.get("nbf") is not None and float(claims["nbf"]) > now_s:
            return None
    except (TypeError, ValueError):
        return None
    if team_domain:
        issuer = str(claims.get("iss") or "")
        if issuer != f"https://{team_domain}.cloudflareaccess.com" and \
                not issuer.startswith(f"https://{team_domain}."):
            return None
    if audience:
        aud = claims.get("aud")
        auds = aud if isinstance(aud, list) else [aud]
        if audience not in auds:
            return None
    allowed = {str(e).strip().lower() for e in (allowed_emails or ()) if str(e).strip()}
    if allowed and str(claims.get("email") or "").strip().lower() not in allowed:
        return None
    return claims


def _fetch_jwks(url: str, timeout: float = 5.0) -> dict | None:
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _instance_web_config() -> dict:
    """`[web]` from `$HOLON_HOME/holon.toml` — read with the stdlib's own toml parser, cached
    by mtime so a config edit lands without a restart and a missing file costs nothing."""
    home = os.environ.get("HOLON_HOME") or os.path.join(os.path.expanduser("~"), "holon")
    path = os.path.join(home, "holon.toml")
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    cache = _instance_web_config.__dict__
    if cache.get("mtime") == mtime and "data" in cache:
        return cache["data"]
    data: dict = {}
    try:
        import tomllib
        with open(path, "rb") as fh:
            web = (tomllib.load(fh) or {}).get("web") or {}
        if isinstance(web, dict):
            data = {k: web[k] for k in _ENV_KEYS if k in web}
    except Exception:
        data = {}
    cache["mtime"] = mtime
    cache["data"] = data
    return data


class ChairProof:
    """The per-request Chair authority for ONE loopback surface instance.

    Three guards, in the order they are checked: the session token, the Host, then the confirm.
    Each can be told to pass for a test, because a guard is only worth having if a failing request
    is what the suite drives. A fourth gate — Cloudflare Access — binds every non-loopback Host:
    no verified Access JWT, no authority, whatever token the request carries (a loopback session
    token must never be replayable through the public hostname).
    """

    def __init__(self, token: str | None = None, hosts=DEFAULT_HOSTS, *,
                 access_team_domain: str | None = None, access_aud: str | None = None,
                 allowed_emails=(), access_jwks_url: str | None = None,
                 jwks_fetcher=None, env=None):
        self._token = token
        self.hosts = tuple(hosts)
        # `secrets` over `random`: the stdlib's own token generator, which is what a credential
        # proof must use. One writer, no dependency, and a module the kernel can lawfully import.
        self._minted = secrets.token_urlsafe(32)
        env = os.environ if env is None else env
        file_cfg = _instance_web_config()

        def _pick(name, explicit):
            if explicit:
                return explicit
            from_env = (env.get(_ENV_KEYS[name]) or "").strip()
            if from_env:
                return from_env
            return file_cfg.get(name)

        self.access_team_domain = _pick("access_team_domain", access_team_domain)
        self.access_aud = _pick("access_aud", access_aud)
        raw_emails = _pick("allowed_emails", allowed_emails)
        if isinstance(raw_emails, str):
            raw_emails = [e.strip() for e in raw_emails.split(",") if e.strip()]
        self.allowed_emails = tuple(raw_emails or ())
        self.access_jwks_url = _pick("access_jwks_url", access_jwks_url)
        self._jwks_fetcher = jwks_fetcher or _fetch_jwks
        self._jwks_cache: dict | None = None
        self._jwks_at = 0.0

    @property
    def token(self) -> str:
        """The proof for this server. Not a secret to be stored -- it lives only as long as the
        process, and it is regenerated on every start."""
        return self._token or self._minted

    def mint(self) -> str:
        self._token = self._minted = secrets.token_urlsafe(32)
        return self.token

    # -- Cloudflare Access ---------------------------------------------------------------------

    def _jwks_url(self) -> str | None:
        if self.access_jwks_url:
            return self.access_jwks_url
        if self.access_team_domain:
            return f"https://{self.access_team_domain}.cloudflareaccess.com/cdn-cgi/access/certs"
        return None

    def access_configured(self) -> bool:
        """Is an Access gate configured at all? Without a team domain AND an audience, the
        public hostname has no verifiable identity to check — and stays closed (fail closed)."""
        return bool(self.access_team_domain and self.access_aud and self._jwks_url())

    def _jwks(self) -> dict | None:
        url = self._jwks_url()
        if not url:
            return None
        if self._jwks_cache is not None and time.time() - self._jwks_at < 300:
            return self._jwks_cache
        fresh = self._jwks_fetcher(url)
        if fresh:
            self._jwks_cache, self._jwks_at = fresh, time.time()
            return fresh
        return self._jwks_cache  # stale beats none on a network blip; expiry still enforced per-JWT

    def access_ok(self, headers) -> bool:
        """Does this request carry a verified Cloudflare Access identity? The signed JWT is the
        only evidence; the email header alone is client-supplied and proves nothing."""
        if not headers or not self.access_configured():
            return False
        try:
            assertion = headers.get("Cf-Access-Jwt-Assertion")
        except Exception:
            return False
        if not assertion:
            return False
        jwks = self._jwks()
        if not jwks:
            return False
        return verify_access_jwt(str(assertion), jwks=jwks, audience=self.access_aud,
                                  team_domain=self.access_team_domain,
                                  allowed_emails=self.allowed_emails) is not None

    def _host_of(self, headers) -> str | None:
        try:
            host = headers.get("Host") if headers else None
        except Exception:
            return None
        return host_name(host) if host else None

    def holds(self, headers) -> bool:
        """Does this request carry Chair authority? Three questions, and all three must pass.

        A `Message` (what `BaseHTTPRequestHandler` gives) is case-insensitive on lookup, so the
        header name is looked up that way and the value compared with `hmac.compare_digest` -- the
        stdlib's own constant-time compare, which is the only correct way to compare a credential.
        """
        import hmac

        if not headers:
            return False
        got = None
        try:
            got = headers.get(TOKEN_HEADER)
        except Exception:
            got = None
        if not got:
            return False
        if not hmac.compare_digest(str(got), self.token):
            return False
        host = self._host_of(headers)
        if host is not None:
            if host in _LOOPBACK_HOSTS:
                return True
            if host not in self.hosts:
                return False
            # Non-loopback (the tunnel hostname): the session token alone never suffices —
            # a loopback-minted token replayed here would hand the Chair to the internet.
            return self.access_ok(headers)
        return True

    def host_ok(self, headers) -> bool:
        """MAY THIS ORIGIN BE HANDED A TOKEN? A DIFFERENT QUESTION FROM `holds`.

        `holds` answers "does this request carry authority", which needs a token. The console's
        session endpoint must answer "may this origin be given one" BEFORE there is a token to
        check -- so it uses this, which reads only the `Host` (and, for a non-loopback Host, the
        verified Access identity). Asking `holds` there is asking a token-holding question with no
        token to hold, which refuses every origin including the loopback the whole console exists
        to serve.
        """
        host = self._host_of(headers)
        if not host:
            return False
        if host in _LOOPBACK_HOSTS:
            return True
        if host not in self.hosts:
            return False
        return self.access_ok(headers)

    def needs_confirm(self, argv) -> bool:
        return needs_confirm(argv)


# --- App-native JWT lockscreen (UX Wave 3, P0) ---------------------------------------------
#
# MEASURED 2026-12-14: `https://holon.ishanparihar.com/` returned the full 16 KB
# dashboard shell (tab structure, bundle reference) and `/assets/*` returned the
# 3.2 MB OpenUI bundle — all unauthenticated — because Cloudflare Access was never
# configured and the shell/assets paths never consulted `ChairProof` at all. The
# Access gate (guard 4) protected the API but not the shell. This layer closes the
# shell: every route (GET /, assets, /api/*, POST /api/*) sits behind an HS256 JWT
# session cookie issued by a password login, with the session token as CSRF on
# mutations. Cloudflare Access, when configured AND valid, is an ADDITIVE second
# factor, never a replacement.

COOKIE_NAME = "holon_session"
SECURITY_HEADERS = (
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("Content-Security-Policy",
     "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
     "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"),
)


def html_csp(nonce: str) -> str:
    """The CSP for an HTML document response (the command-center shell and the
    lockscreen). `script-src 'self'` alone blocks the shell's inline <script>
    and the page hangs on 'Loading…' forever; the per-response nonce admits
    exactly this document's inline script while every other inline script
    stays refused. Styles keep 'unsafe-inline': the OpenUI renderer emits
    style attributes, which no nonce can cover."""
    return ("default-src 'self'; "
            f"script-src 'self' 'nonce-{nonce}'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "frame-ancestors 'none'; base-uri 'none'")


class WebAuthNotConfigured(RuntimeError):
    """No credential store (or no password set) — fail closed, never open."""


def _home_dir() -> str:
    return os.environ.get("HOLON_HOME") or os.path.join(os.path.expanduser("~"), "holon")


def web_auth_path(home: str | None = None) -> str:
    """`$HOLON_HOME/web_auth.json` — outside git (the instance home is not the
    repo), 0600, holding the JWT secret and the password salt/hash."""
    return str((home or _home_dir())) if not str(home or _home_dir()).endswith("web_auth.json") \
        else str(home or _home_dir())


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _b64d(segment: str) -> bytes:
    return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))


def issue_hs256_jwt(secret: bytes, subject: str, ttl_s: int, *, now_s: float | None = None,
                    jti: str | None = None) -> str:
    now_s = time.time() if now_s is None else now_s
    head = _b64e(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64e(json.dumps({"sub": subject, "iat": int(now_s), "exp": int(now_s) + int(ttl_s),
                              "jti": jti or secrets.token_urlsafe(16)},
                             separators=(",", ":")).encode())
    signing = f"{head}.{body}".encode()
    import hashlib as _hl, hmac as _hm
    sig = _hm.new(secret, signing, _hl.sha256).digest()
    return f"{head}.{body}.{_b64e(sig)}"


def verify_hs256_jwt(token: str, secret: bytes, *, now_s: float | None = None) -> dict | None:
    """Verify an HS256 JWT. Fails closed: alg must be HS256 (alg=none rejected),
    signature constant-time, exp in the future, sub present."""
    import hashlib as _hl, hmac as _hm
    try:
        head_b64, body_b64, sig_b64 = str(token or "").split(".")
        header = json.loads(_b64d(head_b64))
        claims = json.loads(_b64d(body_b64))
        signature = _b64d(sig_b64)
    except (ValueError, TypeError):
        return None
    if not isinstance(header, dict) or not isinstance(claims, dict):
        return None
    if header.get("alg") != "HS256":
        return None
    signing = f"{head_b64}.{body_b64}".encode()
    expected = _hm.new(secret, signing, _hl.sha256).digest()
    if not _hm.compare_digest(expected, signature):
        return None
    now_s = time.time() if now_s is None else now_s
    try:
        if float(claims.get("exp") or 0) <= now_s or not claims.get("sub"):
            return None
        if claims.get("nbf") is not None and float(claims["nbf"]) > now_s:
            return None
    except (TypeError, ValueError):
        return None
    return claims


def _pbkdf2(password: str, salt: bytes, iterations: int) -> bytes:
    import hashlib as _hl
    return _hl.pbkdf2_hmac("sha256", password.encode(), salt, iterations, dklen=32)


def _load_auth_store(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_auth_store(path: str, data: dict) -> None:
    """Atomic write, 0600 — the store holds the JWT secret; a torn write must
    never leave a half-credential file the server then reads as configured."""
    import tempfile as _tf
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = _tf.mkstemp(dir=d, prefix=".web_auth.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        os.chmod(path, 0o600)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class WebAuth:
    """The lockscreen credential store + JWT issuer/verifier.

    The store (`$HOLON_HOME/web_auth.json`, 0600) holds a random JWT secret and a
    PBKDF2-HMAC-SHA256 password verifier (600k iterations, 16-byte salt). Missing
    store or missing password raises `WebAuthNotConfigured` — the gate fails
    closed (503) rather than serving the shell open. `set_password` rotates both
    the verifier and the JWT secret (every outstanding cookie dies with it).
    """

    def __init__(self, path: str | None = None, *, ttl_s: int = 8 * 3600):
        self.path = path or os.path.join(_home_dir(), "web_auth.json")
        self.ttl_s = int(ttl_s)
        self._revoked: set = set()
        self._store = _load_auth_store(self.path)
        self._mtime = self._stat_mtime()

    def _stat_mtime(self):
        try:
            return os.path.getmtime(self.path)
        except OSError:
            return None

    def _maybe_reload(self) -> None:
        """Pick up `holon web set-password` / `rotate-jwt-secret` writes without
        a restart: the CLI writes the store atomically, so an mtime change means
        a new verifier and/or JWT secret. A missing file reloads to {} and the
        gate fails closed, exactly like a fresh unconfigured instance."""
        m = self._stat_mtime()
        if m == self._mtime:
            return
        self._store = _load_auth_store(self.path)
        self._mtime = m

    def reload(self) -> None:
        self._store = _load_auth_store(self.path)
        self._mtime = self._stat_mtime()

    def configured(self) -> bool:
        self._maybe_reload()
        return bool(self._store.get("jwt_secret") and self._store.get("password"))

    def _secret(self) -> bytes:
        raw = str(self._store.get("jwt_secret") or "")
        if not raw:
            raise WebAuthNotConfigured("no JWT secret in the web auth store; run `holon web set-password`")
        return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))

    def set_password(self, password: str) -> None:
        password = str(password or "")
        if len(password) < 8:
            raise ValueError("password must be at least 8 characters")
        salt = secrets.token_bytes(16)
        iterations = 600_000
        data = {
            "jwt_secret": _b64e(secrets.token_bytes(32)),
            "password": {
                "algo": "pbkdf2_hmac_sha256",
                "iterations": iterations,
                "salt": _b64e(salt),
                "hash": _b64e(_pbkdf2(password, salt, iterations)),
            },
            "created_at": int(time.time()),
            "rotated_at": int(time.time()),
        }
        _save_auth_store(self.path, data)
        self._store = data

    def rotate_secret(self) -> None:
        self.reload()
        if not self.configured():
            raise WebAuthNotConfigured("no web auth store to rotate; run `holon web set-password` first")
        self._store["jwt_secret"] = _b64e(secrets.token_bytes(32))
        self._store["rotated_at"] = int(time.time())
        _save_auth_store(self.path, self._store)

    def check_password(self, password: str) -> bool:
        self._maybe_reload()
        rec = self._store.get("password") or {}
        if not rec.get("hash"):
            raise WebAuthNotConfigured("no password set; run `holon web set-password`")
        try:
            salt = _b64d(str(rec["salt"]))
            expected = _b64d(str(rec["hash"]))
            iterations = int(rec.get("iterations") or 600_000)
        except Exception:
            return False
        import hmac as _hm
        return _hm.compare_digest(_pbkdf2(str(password or ""), salt, iterations), expected)

    def issue(self, subject: str = "chair") -> str:
        self._maybe_reload()
        return issue_hs256_jwt(self._secret(), subject, self.ttl_s)

    def verify(self, token: str) -> dict | None:
        self._maybe_reload()
        if not token or not self.configured():
            return None
        claims = verify_hs256_jwt(token, self._secret())
        if claims is None or claims.get("jti") in self._revoked:
            return None
        return claims

    def revoke(self, token: str) -> None:
        try:
            body = json.loads(_b64d(str(token).split(".")[1]))
            if body.get("jti"):
                self._revoked.add(str(body["jti"]))
        except Exception:
            pass


def client_ip(headers, peer: str | None) -> str:
    """The client IP for rate-limiting keys. Forwarded headers are trusted ONLY
    when the direct TCP peer is loopback (the cloudflared tunnel dials
    localhost); a direct non-loopback client can send any `CF-Connecting-IP`
    it likes, and believing it would let it hop limit buckets at will."""
    peer = str(peer or "")
    if peer in ("127.0.0.1", "::1", "localhost"):
        try:
            cfi = headers.get("CF-Connecting-IP") if headers else None
        except Exception:
            cfi = None
        if cfi:
            return str(cfi).strip()
        try:
            xff = headers.get("X-Forwarded-For") if headers else None
        except Exception:
            xff = None
        if xff:
            return str(xff).split(",", 1)[0].strip()
    return peer or "unknown"


class RateLimiter:
    """In-memory sliding-window limiter: login failures and general API load.

    `login_failed(ip)` records a failure; after `login_max` failures inside
    `login_window_s` the IP is locked out until the window slides past the
    oldest failure (`retry_after`). `api_ok(ip)` enforces the per-minute cap.
    Bounded maps: expired buckets are pruned on write.
    """

    def __init__(self, login_max: int = 5, login_window_s: float = 300.0,
                 api_per_min: int = 180):
        self.login_max = max(1, int(login_max))
        self.login_window_s = float(login_window_s)
        self.api_per_min = max(0, int(api_per_min))
        self._logins: dict = {}
        self._api: dict = {}

    def _prune(self, bucket: dict, key: str, window: float, now: float) -> None:
        hits = [t for t in bucket.get(key, []) if now - t < window]
        if hits:
            bucket[key] = hits
        else:
            bucket.pop(key, None)

    def login_retry_after(self, ip: str, now: float | None = None) -> float:
        now = time.time() if now is None else now
        self._prune(self._logins, ip, self.login_window_s, now)
        hits = self._logins.get(ip) or []
        if len(hits) < self.login_max:
            return 0.0
        return max(0.0, hits[0] + self.login_window_s - now)

    def login_failed(self, ip: str, now: float | None = None) -> None:
        now = time.time() if now is None else now
        self._prune(self._logins, ip, self.login_window_s, now)
        self._logins.setdefault(ip, []).append(now)

    def login_ok(self, ip: str) -> None:
        self._logins.pop(ip, None)

    def api_ok(self, ip: str, now: float | None = None) -> bool:
        if self.api_per_min <= 0:
            return True
        now = time.time() if now is None else now
        self._prune(self._api, ip, 60.0, now)
        hits = self._api.setdefault(ip, [])
        if len(hits) >= self.api_per_min:
            return False
        hits.append(now)
        return True
