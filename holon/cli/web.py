"""`holon web`: the Web Command Center's credential commands.

The lockscreen (UX Wave 3, P0) keeps its password verifier and JWT signing
secret in `$HOLON_HOME/web_auth.json` (0600, outside git — see
`tools/web_console.py`). These chair commands are the only sanctioned way to
set or rotate them: `set-password` replaces both (every outstanding session
cookie dies with the old secret), `rotate-jwt-secret` replaces only the
signing secret, `auth-status` reports configuration without ever printing a
secret or a hash.
"""

from __future__ import annotations

import getpass
import json
import os
import sys

from holon.cli._core import arg, command


def _store(k):
    # `tools/web_console.py` is the surface's credential module; the kernel
    # never imports the `tools` package (agnostic.import lint), so load the
    # module by path. It is stdlib-only, like the kernel.
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holon_web_console_mod",
        os.path.join(os.path.dirname(__file__), "..", "..", "tools", "web_console.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    path = os.path.join(str(k.home.root), "web_auth.json")
    return mod.WebAuth(path)


@command("web set-password", "chair",
         "set the Web Command Center lockscreen password (stored as a salted "
         "PBKDF2 verifier in $HOLON_HOME/web_auth.json, 0600; also rotates the "
         "JWT secret — every open browser session is signed out). With no "
         "PASSWORD argument the password is prompted for twice, hidden.",
         arg("password", nargs="?", help="the new lockscreen password (min 8 chars); "
                                          "omit to be prompted"),
         mutates=True, readonly=False)
def cmd_web_set_password(args, k):
    pw = getattr(args, "password", None) or ""
    if not pw:
        pw = getpass.getpass("New lockscreen password: ")
        if pw != getpass.getpass("Confirm password: "):
            print("passwords do not match; nothing changed", file=sys.stderr)
            raise SystemExit(4)
    auth = _store(k)
    auth.set_password(pw)
    print(json.dumps({"web_auth_path": auth.path, "password_set": True,
                      "rotated_jwt_secret": True}))


@command("web rotate-jwt-secret", "chair",
         "rotate the Web Command Center JWT signing secret (invalidates every "
         "outstanding lockscreen session cookie; the password is unchanged)",
         mutates=True, readonly=False)
def cmd_web_rotate_jwt_secret(args, k):
    auth = _store(k)
    auth.rotate_secret()
    print(json.dumps({"web_auth_path": auth.path, "jwt_secret_rotated": True}))


@command("web auth-status", "any",
         "report whether the Web Command Center lockscreen credential store is "
         "configured (never prints the secret or the password verifier)",
         mutates=False, readonly=True)
def cmd_web_auth_status(args, k):
    auth = _store(k)
    auth.reload()
    print(json.dumps({"web_auth_path": auth.path,
                      "configured": auth.configured(),
                      "jwt_ttl_s": auth.ttl_s}))
