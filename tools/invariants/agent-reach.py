#!/usr/bin/env python3
"""The isolation boundary's reach still holds, verified AS THE AGENT USER.

The `permission` failure class means "the process was refused a path it needed". Every such
failure is the same claim: the trust boundary's grants -- `[isolation] reads`, plus the write
reach the plan gives the agent over its own instance -- no longer hold for the identity that
actually runs the work.

**It must ask the agent, not the kernel.** `os.access` here answers a different question entirely:
the kernel user owns the checkout and can read everything the agent cannot, so a probe run as the
kernel passes on a boundary that has been revoked. The kernel has exactly one door to the agent's
own identity -- the runner socket, which runs as the agent by construction (the systemd unit's
`User=`) -- and `runuser`/`sudo` are NOT that door: measured 2026-11-24, `runuser -u <agent>`
refuses with "may not be used by non-root users" for the kernel user, and a first version of this
probe reported **17 of 17 read roots unreachable** on that refusal alone. A probe whose failures
are its own error message is worse than no probe: it would re-arm nothing and read as a broken
boundary.

The read roots come from `[isolation] reads`, not from a list written here: a second copy of the
grant would drift from the grant it is supposed to be checking.
"""
from __future__ import annotations

import json
import os
import shlex
import socket
import struct
import sys
import tomllib
from pathlib import Path

# The instance home comes from the environment, never from a default written here: a host path in
# this file is instance specifics in the distribution (AGENTS.md, and `lint scrub.home` says so).
# The heartbeat sets HOLON_HOME for every command it runs (`_check_env`), so an absent value means
# something is wrong with the caller, not that a guess should stand in.
_env_home = os.environ.get("HOLON_HOME")
HOME = Path(_env_home) if _env_home else None
CONFIG = (HOME / "holon.toml") if HOME else None
AGENT_USER_FILE = (HOME / "isolation" / "agent-user") if HOME else None
RUNNER_ADDRESS_FILE = (HOME / "isolation" / "runner-address") if HOME else None


def _read_roots() -> list[str]:
    if CONFIG is None:
        return []
    try:
        cfg = tomllib.load(CONFIG.open("rb"))
    except Exception:
        return []
    return list((cfg.get("isolation") or {}).get("reads") or [])


def _ask_agent(address: str, script: str, timeout_s: int = 30) -> tuple[int, str]:
    """Run one `sh -c` script as the agent through the runner, and return (exit, output).

    The wire format is the kernel's own `isolation.run`, not a re-derivation of it: a first
    version hand-rolled a length prefix, the runner speaks newline-delimited JSON, and every call
    timed out -- the probe reported a broken boundary when it was the probe that could not speak.

    The `cwd` must be a directory the AGENT can enter. On a directory it cannot, the runner's own
    chdir fails and every call returns the same error, which makes a broken probe and a broken
    boundary indistinguishable -- the failure mode this whole file exists to avoid. The instance
    home is the agent's own root by construction, so it is the one cwd that works, and it arrives
    from the environment rather than from a path written here.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from holon.execution import isolation

    # The cwd must be a directory the AGENT can enter, or the runner's own chdir fails and EVERY
    # call returns the same error -- which makes a revoked boundary and an unreachable cwd
    # indistinguishable, and reports the boundary as broken when it is the question that could not
    # be asked. Measured 2026-11-24: with `cwd=HOME` under a temp HOLON_HOME the runner answered
    # `Permission denied: '/var/tmp/.../tmp.X'` for every root, while the same script from a
    # reachable cwd ran fine. A per-user tmp dir is not traversable by another uid.
    #
    # So fall back through candidates the agent can always enter, and only report an unreachable
    # runner when none of them work -- that IS the permission failure, and it is not a skip.
    last = ""
    for cwd in (str(HOME), "/tmp", str(Path.home())):
        code, out, err = isolation.run(address, script, cwd, {}, timeout_s)
        if code != 127:
            return code, (out or "") + (err or "")
        last = (out or "") + (err or "")
    return 127, last
    return code, (out or "") + (err or "")


def main() -> int:
    """Ask the agent, through the runner, which declared roots it cannot READ.

    Three wrong turns are worth recording, because each produced a confident wrong answer:

    1. `runuser -u <agent> -- test -r <path>` -- the kernel user may not use runuser, so all 17
       roots read as unreachable. The refusal was the probe's, not the boundary's.
    2. A hand-rolled length-prefixed wire format -- the runner speaks newline-delimited JSON, so
       every call timed out.
    3. A shell `[ -r "$p" ]` inside a double-quoted `sh -c` -- the quotes hid the test's result
       and every root read as denied.

    The honest question is narrower than "can the agent read this": it is whether the ACL grants
    read, which is what `[isolation] reads` promises and what `isolation apply` writes.
    """
    roots = [p for p in _read_roots() if Path(p).exists()]
    if HOME is None or AGENT_USER_FILE is None:
        print("agent-reach: FAIL HOLON_HOME is not set, so the boundary cannot be located")
        return 1
    if not AGENT_USER_FILE.exists():
        print("agent-reach: SKIP (no agent user recorded -- no boundary to check)")
        return 0
    if not RUNNER_ADDRESS_FILE.exists():
        print("agent-reach: FAIL the runner address is not recorded, so the agent cannot be asked")
        return 1
    if not roots:
        print("agent-reach: SKIP (no existing read root declared -- nothing was granted to check)")
        return 0

    agent = AGENT_USER_FILE.read_text().strip()
    # Ask the agent to read one real file under each root.
    #
    # "No file found" must NOT read as success. A root the agent cannot LIST returns nothing from
    # `find`, so a first version passed every unreadable root -- the same silent-pass this file
    # exists to prevent, in the probe itself. Traverse is tested explicitly, then a file read.
    probe = "; ".join(
        'r=' + shlex.quote(root) +
        '; if [ ! -x "$r" ]; then echo "$r"; '
        'else f=$(find "$r" -maxdepth 2 -type f 2>/dev/null | head -1); '
        '[ -z "$f" ] || { head -c 1 "$f" >/dev/null 2>&1 || echo "$r"; }; fi'
        for root in roots)
    address = RUNNER_ADDRESS_FILE.read_text().strip()
    code, out = _ask_agent(address, probe)
    bad = [ln.strip() for ln in out.splitlines() if ln.strip().startswith("/")]

    if code == 127:
        print(f"agent-reach: FAIL {out.strip()}")
        print("agent-reach: the boundary could not be verified -- an unreachable runner IS the "
              "permission failure, not a reason to skip")
        return 1
    if bad:
        for p in bad:
            print(f"agent-reach: FAIL {p} is not readable by {agent}")
        print(f"agent-reach: {len(bad)} of {len(roots)} read root(s) unreadable as the agent")
        return 1
    print(f"agent-reach: ok ({len(roots)} read root(s) readable as {agent})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
