#!/usr/bin/env python3
"""The per-request Chair proof for a loopback surface (W-0), plus the fail-closed
Cloudflare Access gate for the tunneled hostname (UX Wave 2).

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
           "host_name", "is_loopback_host", "verify_access_jwt"]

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
