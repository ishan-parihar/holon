"""Shadow admission for auto rules that INFER a change, as one owned record.

The STATE MACHINE lives in `heal` (`shadow_verdict`), because the window and its thresholds are
policy a reader must be able to find. This module owns the RECORD: reading it from `settings`,
advancing it by one observation, and writing it back.

That half used to sit inside `Service` as two private methods, which made the verdict of a rule
readable only by the kernel and only through the object that happened to hold the connection.
`Service._shadow_read`/`_shadow_note` now delegate here, so the behaviour is unchanged and the
mechanism has one owner.

The caller passes the kernel's connection on purpose: the kernel owns the write side of `work`,
and these two functions are the only code that touches a shadow row.
"""

from __future__ import annotations

import json

from holon.core.db import write_txn
from holon.integrity.heal import shadow_key, shadow_verdict

# A settled rule's verdict is final: promotion is a one-way door (a later bad night cannot
# un-admit a rule that already proved itself) and retirement is not revived by one lucky sweep.
SETTLED = ("promoted", "retired")


def read(conn, check: str) -> dict:
    """A check's record, or a fresh one.

    A corrupt row reads as FRESH on purpose: restarting the window costs a few readings, while
    trusting a mangled row could promote a rule nobody measured.
    """
    row = conn.execute("SELECT value FROM settings WHERE key=?", (shadow_key(check),)).fetchone()
    try:
        got = json.loads(row[0]) if row and row[0] else {}
    except (TypeError, ValueError):
        got = {}
    return {"wins": int(got.get("wins") or 0), "plays": int(got.get("plays") or 0),
            "state": str(got.get("state") or "keep")}


def note(conn, check: str, won: bool) -> dict:
    """Record one observation and return the record after it."""
    st = read(conn, check)
    if st["state"] in SETTLED:
        return st
    st["plays"] += 1
    if won:
        st["wins"] += 1
    st["state"] = shadow_verdict(st["wins"], st["plays"])
    with write_txn(conn):
        conn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                     (shadow_key(check), json.dumps(st, sort_keys=True)))
    return st
