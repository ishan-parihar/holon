"""One writer for the community state: the brain, and the ONLY sent-marker.

WHY THIS EXISTS. Four files each answered a fragment of "what has the community already
seen": the quote marker, the notifier's sent-state, the curiosity cap, and a set of served
message ids reconstructed inside the pulse gate (reconstructed because a chat scan cannot
see the bot's own messages). None of them could answer the question alone, which is how a
lane with an idempotency check still double-sent.

ONE DOCUMENT, ONE WRITER. Everything a decision needs is read from here, and every action
is recorded here. The writer is this module: a caller mutates through `update()` or the
named helpers, so the file cannot be edited by two callers at once and cannot be left
half-written.

DURABLE, NOT APPEND-ONLY. The outcomes ledger stays append-only and is the human record.
This file is mutable working state -- the thing a decision reads -- so it stays small and
is safe to rewrite. Two files, two jobs: the ledger says what happened, the state says what
is true now.

ATOMIC. Written to a temporary sibling and renamed, so a crash mid-write leaves the previous
state intact rather than a truncated one.

LAW: stdlib only (AGENTS.md law 1). The department owns this file; the kernel never writes it.
"""
from __future__ import annotations

import json
import os
import calendar
import time
from pathlib import Path

SCHEMA = 1

TOP_KEYS = (
    "schema", "updated_at", "last_read_at", "last_message_id", "stale_after_min",
    "candidates", "themes_opened", "calendar_seen", "last_action", "served_ids",
    "missed_cycles", "new_members", "flagged", "needs_human", "quote_available",
    "member_messages_window", "counters",
)

DEFAULTS: dict = {
    "schema": SCHEMA,
    "updated_at": None,
    "last_read_at": None,
    "last_message_id": None,
    "stale_after_min": 30,
    "candidates": [],
    "themes_opened": [],
    "calendar_seen": [],
    "last_action": {},
    # `last_action` is the LATEST firing per kind (the cooldown record); `served_ids` is the
    # bounded history of what the community has actually seen. Two different questions, so
    # two different fields -- the cooldown only needs the newest stamp, while "have we
    # already answered this message?" needs every id we ever served.
    "served_ids": [],
    "missed_cycles": 0,
    "new_members": [],
    "flagged": [],
    "needs_human": False,
    "quote_available": False,
    "member_messages_window": 0,
    "counters": {},
}


class StateError(RuntimeError):
    """The state file exists but cannot be read as a state object."""


def _blank() -> dict:
    return {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v)
            for k, v in DEFAULTS.items()}


def load(path: Path) -> dict:
    """Read the state, filling any key a newer/older writer did not set.

    A missing file is a fresh state, not an error: a department that has never run has no
    state. A file that exists but is not a JSON object is an error, and the caller must
    decide -- silently starting over would forget what the community already saw, which is
    the exact failure this module exists to prevent.
    """
    path = Path(path)
    if not path.exists():
        return _blank()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise StateError(f"state {path} unreadable: {type(e).__name__}: {e}") from e
    if not isinstance(raw, dict):
        raise StateError(f"state {path} is {type(raw).__name__}, not an object")
    state = _blank()
    state.update({k: v for k, v in raw.items() if k in TOP_KEYS})
    return state


def save(path: Path, state: dict) -> None:
    """Write the state atomically, stamping `updated_at`."""
    path = Path(path)
    state = dict(state)
    state["schema"] = SCHEMA
    state["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(state, indent=1, sort_keys=True, ensure_ascii=False))
            fh.flush()
            os.fsync(fh.fileno())      # the rename is atomic; without this the bytes may not be
        os.replace(tmp, path)          # durable, and a power loss leaves an empty file
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


class lock:  # noqa: N801 - a context manager named for what it is, like `with lock(path):`
    """An exclusive lock across a read-merge-write.

    WHY THIS EXISTS. A cycle is not atomic: the heartbeat is every two minutes and one cycle can
    spend a long time on a message fetch and a decision call. Two cycles that overlap both read
    the same state, both decide "reply", and both write a mandate -- so two bodies wake and the
    community is answered twice. The cooldown cannot prevent it, because both readers decide
    before either writer records. The window is the whole read-merge-write, so the lock has to
    span all three, not just the write.

    Implemented with `fcntl.flock` on a sibling lock file: stdlib only, released automatically if
    the process dies, and never corrupting the state it guards.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self.fh = None

    def __enter__(self):
        import fcntl
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.path.with_name(f".{self.path.name}.lock"), "w")
        fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        try:
            if self.fh is not None:
                import fcntl
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_UN)
        finally:
            if self.fh is not None:
                self.fh.close()
                self.fh = None
        return False


def update(path: Path, **changes) -> dict:
    """Read, apply `changes`, write. The single-writer mutation entry point.

    For a caller that holds no lock (a test, a repair script). Anything that can race another
    cycle must use `update_locked`.
    """
    state = load(path)
    for key, value in changes.items():
        if key not in TOP_KEYS:
            raise StateError(f"unknown state key {key!r}")
        state[key] = value
    save(path, state)
    return state


def update_locked(path: Path, **changes) -> dict:
    """Read, apply `changes`, write -- under the lock.

    The mutation entry point a cycle must use. `update` stays for a single writer that holds no
    lock (a test, a repair script); anything that can race another cycle calls this.
    """
    with lock(path):
        return update(path, **changes)


# ── the named helpers: each is one real question, asked in one place ───────────────────────

def already_acted(state: dict, action: str) -> dict | None:
    """The record of the last time this action fired, or None. The ONLY sent-marker."""
    rec = (state.get("last_action") or {}).get(action)
    return rec if isinstance(rec, dict) else None


def mark_acted(state: dict, action: str, ref: str | None = None, **extra) -> dict:
    """Record that this action fired, with whatever reference identifies what it sent."""
    rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "at_min": time.time() / 60.0, "ref": ref}
    rec.update({k: v for k, v in extra.items() if v is not None})
    last = dict(state.get("last_action") or {})
    last[action] = rec
    state["last_action"] = last
    if ref not in (None, "", "None"):
        seen = list(state.get("served_ids") or [])
        if str(ref) not in seen:
            seen.append(str(ref))
        state["served_ids"] = seen[-500:]
    return rec


def served_message_ids(state: dict) -> set[str]:
    """Ids the community has already been served.

    Derived from the record of actions, not from a chat scan: a scan cannot see the bot's
    own messages, which is why this used to be reconstructed from the ledger.
    """
    out: set[str] = {str(x) for x in (state.get("served_ids") or []) if x not in (None, "")}
    for cand in state.get("candidates") or []:
        mid = (cand or {}).get("message_id")
        if cand.get("served") and mid not in (None, ""):
            out.add(str(mid))
    return out


def record_theme(state: dict, theme: str, ref: str | None = None) -> None:
    """Remember a proactive theme so it cannot be opened twice."""
    themes = list(state.get("themes_opened") or [])
    themes.append({"theme": theme, "ref": ref,
                   "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    state["themes_opened"] = themes[-200:]


def note_missed(state: dict) -> int:
    """A cycle that found nothing is a *recorded* success, not silence.

    The failure this counters: a lane whose heartbeat reads green while it does nothing. A
    quiet day increments this and writes a decision row; it is never invisible.
    """
    n = int(state.get("missed_cycles") or 0) + 1
    state["missed_cycles"] = n
    return n


def is_stale(state: dict, now: float | None = None) -> bool:
    """Whether the conversation must be re-fetched before deciding.

    The cost guard: a cycle that runs every few minutes must not re-read the group every
    time. Only a stale state pays for a fetch.
    """
    last = state.get("last_read_at")
    if not last:
        return True
    try:
        stamp = time.strptime(str(last)[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return True
    # The stamps are UTC (`gmtime` above), so they must be read as UTC. `mktime` reads a
    # struct as LOCAL time, which on a +05:30 host makes every fresh stamp look hours old
    # and re-fetches on every cycle -- the exact cost this function exists to prevent.
    #
    # `0` is a meaningful window ("always refetch"), so it must not fall through a truthiness
    # test: `state.get(...) or 30` silently turned a configured 0 into 30 minutes.
    raw = state.get("stale_after_min")
    if raw is None:
        window = 30 * 60.0
    else:
        try:
            window = float(raw) * 60.0
        except (TypeError, ValueError):
            window = 30 * 60.0
    return ((now if now is not None else time.time()) - calendar.timegm(stamp)) > window