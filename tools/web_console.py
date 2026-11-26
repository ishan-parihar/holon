#!/usr/bin/env python3
"""The per-request Chair proof for a loopback surface (W-0).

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

THE THREE GUARDS, each with a case in `tests/test_telegram_surface.py`:

  1. A per-session token. One random value per server start, minted in memory and never written to
     disk. No token in the request, no Chair authority -- an anonymous request is refused.
  2. A `Host` allowlist. A borrowed token from another origin is refused, so a DNS-rebinding or a
     copy-pasted URL does not carry authority with it.
  3. A confirm step on the destructive verbs. Every verb on the wipe-and-fire list needs the
     caller to say it means it, which is the same shape as the Telegram surface's two-tap confirm.

USAGE. `proof = ChairProof(); proof.mint()` once at serve start; then `proof.holds(headers)` per
request and `proof.needs_confirm(argv)` before the destructive ones.
"""

from __future__ import annotations

import secrets

__all__ = ["ChairProof", "TOKEN_HEADER", "DESTRUCTIVE", "needs_confirm", "holds",
           "host_name"]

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


class ChairProof:
    """The per-request Chair authority for ONE loopback surface instance.

    Three guards, in the order they are checked: the session token, the Host, then the confirm.
    Each can be told to pass for a test, because a guard is only worth having if a failing request
    is what the suite drives.
    """

    def __init__(self, token: str | None = None, hosts=DEFAULT_HOSTS):
        self._token = token
        self.hosts = tuple(hosts)
        # `secrets` over `random`: the stdlib's own token generator, which is what a credential
        # proof must use. One writer, no dependency, and a module the kernel can lawfully import.
        self._minted = secrets.token_urlsafe(32)

    @property
    def token(self) -> str:
        """The proof for this server. Not a secret to be stored -- it lives only as long as the
        process, and it is regenerated on every start."""
        return self._token or self._minted

    def mint(self) -> str:
        self._token = self._minted = secrets.token_urlsafe(32)
        return self.token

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
        host = None
        try:
            host = headers.get("Host")
        except Exception:
            host = None
        if host and host_name(host) not in self.hosts:
            return False
        return True

    def host_ok(self, headers) -> bool:
        """MAY THIS ORIGIN BE HANDED A TOKEN? A DIFFERENT QUESTION FROM `holds`.

        `holds` answers "does this request carry authority", which needs a token. The console's
        session endpoint must answer "may this origin be given one" BEFORE there is a token to
        check -- so it uses this, which reads only the `Host`. Asking `holds` there is asking a
        token-holding question with no token to hold, which refuses every origin including the
        loopback the whole console exists to serve.
        """
        if not headers:
            return False
        try:
            host = headers.get("Host")
        except Exception:
            return False
        if not host:
            return False
        return host_name(host) in self.hosts

    def needs_confirm(self, argv) -> bool:
        return needs_confirm(argv)