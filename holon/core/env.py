"""The environment's credential names, read in ONE place (R-2).

`HOLON_RUN_TOKEN` was read in three modules and `HOLON_KEY` in two, each spelling
`os.environ.get("HOLON_…")` out at the site — the "two readers of one value" fragmentation this
repo keeps finding. If the rule changes (a new name, a trim, a deprecation), every site must change
and the one that is forgotten breaks silently at the wrong layer (the broker accepting a token the
MCP layer cannot see). The resolver is the single reader: the name is defined here, the rule (an
explicit argument wins over the ambient environment, the value is trimmed) lives here, and the call
sites go through it.

This is NOT the ambient `HOLON_CHAIR_KEY` override question (removing that override is a separate
Chair decision). This is consolidation: one function per credential, one rule, every caller a
delegate. stdlib only (law 1), no harness names (law 2).
"""
from __future__ import annotations

import os

# The environment variable names. Spelled once. A caller that needs the ambient value names the
# credential, never the raw name -- so a rename is a one-line change here, not a five-site hunt.
RUN_TOKEN = "HOLON_RUN_TOKEN"
EMPLOYEE_KEY = "HOLON_KEY"
BROKER_ADDRESS = "HOLON_BROKER"


def _clean(value: str | None) -> str | None:
    """A credential read from the environment: stripped, and empty is absent.

    An empty string is not a token: a variable set to "" is the same as unset for every caller's
    purpose (the broker refuses an empty token), so it collapses to None here rather than each site
    re-deriving that.
    """
    if value is None:
        return None
    v = value.strip()
    return v or None


def env_run_token(explicit: str | None = None) -> str | None:
    """The run token: an explicit argument (`--token`, the MCP server's own) wins, else the ambient env."""
    if explicit is not None and explicit.strip():
        return explicit.strip()
    return _clean(os.environ.get(RUN_TOKEN))


def env_employee_key(explicit: str | None = None) -> str | None:
    """The employee key: an explicit argument wins, else the ambient env."""
    if explicit is not None and explicit.strip():
        return explicit.strip()
    return _clean(os.environ.get(EMPLOYEE_KEY))


def env_broker_address() -> str | None:
    """The broker's socket address, when this process is an agent under isolation."""
    return _clean(os.environ.get(BROKER_ADDRESS))