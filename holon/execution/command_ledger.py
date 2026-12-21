"""Durable inbound command idempotency ledger and frozen workspace scope checks.

Order of operations in `CommandLedger.accept`:
  1. Reject commands already recorded (`duplicate`) or previously superseded (`superseded`).
  2. Reject commands whose `issued_at + ttl_s < now_ts` (`expired`).
  3. Supersede any referenced prior command (`supersedes`) inside the transaction.
  4. Commit `accepted` BEFORE caller executes the side effect so crashes never cause replays.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
from pathlib import Path

from holon.core import db


class _Expired(Exception):
    """Internal marker: the intent is too old, and the transaction that refused it must not commit."""


class WorkspaceScopeError(ValueError):
    """Raised when a working directory drifts from its frozen repository scope."""


# W2-3: the refusal reasons read by a caller, mapped to the action that clears each one. A
# bare enum is why a duplicate command is retried instead of being recognized as already-done, and
# why an expired intent is re-sent with the same stale timestamp. The reasoning lives in one place
# because the reason string is the only interface a harness or a policy reader has.
_REFUSALS: dict[str, dict[str, str]] = {
    "duplicate": {
        "reason": "this command_id was already accepted",
        "remediation": "the command already ran; read its result instead of re-issuing it, or pick a "
                       "fresh command_id if you intend a second execution",
        "suggested_command": "",
    },
    "superseded": {
        "reason": "this command_id was superseded by a later one",
        "remediation": "a newer command replaced this one; wait for that one or drop this id",
        "suggested_command": "",
    },
    "expired": {
        "reason": "the intent is older than its ttl_s",
        "remediation": "re-issue with a fresh issued_at (or pass now_ts) -- the ttl kept a stale "
                       "intent from committing",
        "suggested_command": "",
    },
}


def refusal_detail(reason: str) -> dict[str, str]:
    """The {reason, remediation, suggested_command} block for one refusal.

    W2-3's rule: a refusal that names no action is a refusal that gets retried. `accept` returns a
    bare enum today and its callers surface it verbatim (`holon dispatch` reads `False, "expired"`),
    so the enum stays the interface and this carries the teaching beside it."""
    return dict(_REFUSALS.get(reason, {"reason": reason, "remediation": "",
                                       "suggested_command": ""}))


class CommandLedger:
    """The at-most-once admission record for a mutating command.

    `refusal_detail` is a method as well as a module function (below), so a caller holding only the
    ledger -- `k.command_ledger` in the CLI -- reaches the remediation without a new import.
    """

    def refusal_detail(self, reason: str) -> dict[str, str]:
        return refusal_detail(reason)
    """SQLite-backed durable idempotency store for CLI, broker, and webhook commands."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = db.connect(self.db_path)
        try:
            with db.write_txn(conn):
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS command_ledger (
                           command_id TEXT PRIMARY KEY,
                           source TEXT NOT NULL,
                           status TEXT NOT NULL,
                           payload_hash TEXT NOT NULL,
                           issued_at REAL NOT NULL,
                           ttl_s REAL NOT NULL,
                           accepted_at REAL NOT NULL,
                           superseded_by TEXT
                       )"""
                )
                db.ensure_schema_version(conn, "aux:commands", 1)
        finally:
            db.close(conn)

    def accept(
        self,
        command_id: str,
        *,
        source: str = "cli",
        payload: dict | None = None,
        ttl_s: float = 86400.0,
        issued_at: float | None = None,
        supersedes: str | None = None,
        now_ts: float | None = None,
    ) -> tuple[bool, str]:
        """Validate dedupe/TTL/supersession and synchronously mark accepted before execution."""
        if not command_id or not isinstance(command_id, str):
            raise ValueError("command_id must be a non-empty string")
        now_val = float(now_ts if now_ts is not None else time.time())
        issued_val = float(issued_at if issued_at is not None else now_val)
        payload_hash = hashlib.sha256(
            json.dumps(payload or {}, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

        conn = db.connect(self.db_path)
        try:
            with db.write_txn(conn):
                existing = conn.execute(
                    "SELECT status FROM command_ledger WHERE command_id = ?",
                    (command_id,),
                ).fetchone()
                if existing is not None:
                    status = existing[0]
                    return False, ("superseded" if status == "superseded" else "duplicate")

                if ttl_s >= 0 and (now_val - issued_val) > ttl_s:
                    raise _Expired

                if supersedes:
                    conn.execute(
                        "UPDATE command_ledger SET status = 'superseded', superseded_by = ? "
                        "WHERE command_id = ?",
                        (command_id, supersedes),
                    )

                conn.execute(
                    """INSERT INTO command_ledger
                       (command_id, source, status, payload_hash, issued_at, ttl_s, accepted_at, superseded_by)
                       VALUES (?, ?, 'accepted', ?, ?, ?, ?, NULL)""",
                    (command_id, source, payload_hash, issued_val, float(ttl_s), now_val),
                )
                return True, "accepted"
        except _Expired:
            return False, "expired"
        finally:
            db.close(conn)


def _git_toplevel(workdir: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=workdir,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return str(Path(out.stdout.strip()).resolve()) if out.returncode == 0 and out.stdout.strip() else ""


def bind_workspace_scope(workdir: Path | str) -> dict:
    """Capture canonical root and git toplevel for a work unit."""
    root = Path(workdir).expanduser().resolve()
    if not root.exists():
        raise WorkspaceScopeError(f"workspace does not exist: {workdir}")
    return {"root": str(root), "git_toplevel": _git_toplevel(root)}


def assert_same_scope(bound: dict, workdir: Path | str) -> None:
    """Fail closed if the workdir or its git repository boundary drifted."""
    current = bind_workspace_scope(workdir)
    if current["root"] != bound.get("root"):
        raise WorkspaceScopeError(
            f"workspace root drifted: expected {bound.get('root')!r}, got {current['root']!r}"
        )
    if bound.get("git_toplevel") and current["git_toplevel"] != bound["git_toplevel"]:
        raise WorkspaceScopeError(
            f"git toplevel drifted: expected {bound['git_toplevel']!r}, got {current['git_toplevel']!r}"
        )
