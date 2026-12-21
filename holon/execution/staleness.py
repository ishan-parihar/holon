"""Findings fingerprints: detect that the world moved between plan approval and execution.

The planner declares which paths its plan will touch. The kernel hashes their state at
plan submission and again when an executor claims the approved plan; a mismatch marks the
plan stale and sends the task back to planning. Non-path entries (URLs, external systems)
are skipped; with no hashable paths the check is fail-open (fingerprint = None).
"""

from __future__ import annotations

from datetime import datetime, timezone
import fnmatch
import hashlib
import json
import os
import subprocess
from pathlib import Path

from holon.core import db

# build and tool caches that running tests or linters creates: never a meaningful change of the tree
CACHE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", "node_modules", ".cache"}
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_WALK_FILES = 5000


def _git(args: list[str], cwd: Path) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout if out.returncode == 0 else None


_HEAD_TAIL_BYTES = 64 * 1024


def _hash_file(p: Path) -> str:
    st = p.stat()
    if st.st_size > MAX_FILE_BYTES:
        # C-13: never read a multi-GB file into RAM for a fingerprint, and never
        # skip its content silently either — hash both ends plus the size, so a
        # same-size rewrite still moves the fingerprint.
        h = hashlib.sha256(f"big:{st.st_size}:{st.st_mtime_ns}:".encode())
        with open(p, "rb") as f:
            h.update(f.read(_HEAD_TAIL_BYTES))
            if st.st_size > _HEAD_TAIL_BYTES:
                f.seek(-_HEAD_TAIL_BYTES, os.SEEK_END)
                h.update(f.read(_HEAD_TAIL_BYTES))
        return "bigc:" + h.hexdigest()
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _ignored(rel: str, patterns: list[str]) -> bool:
    for pat in patterns:
        if fnmatch.fnmatch(rel, pat):
            return True
        if pat.endswith("/**") and (rel == pat[:-3] or rel.startswith(pat[:-2])):
            return True
    return False


def snapshot(root: Path, ignore: list[str] | None = None) -> dict[str, tuple[int, int]]:
    """(mtime, size) of every file under root, without .git, tool caches and the `ignore` globs (relative
    paths). The read-only guard compares two of these: unlike a git-state hash, a commit made by another
    process (an auto-committer) changes no working file, so it is not mistaken for the agent's write."""
    snap: dict[str, tuple[int, int]] = {}
    ignore = ignore or []
    for cur, dirs, files in os.walk(root):
        rel = os.path.relpath(cur, root)
        rel = "" if rel == "." else rel + "/"
        dirs[:] = [d for d in dirs if d != ".git" and d not in CACHE_DIRS and not _ignored(rel + d, ignore)]
        for name in files:
            r = rel + name
            if _ignored(r, ignore):
                continue
            try:
                st = os.lstat(os.path.join(cur, name))
            except OSError:
                continue
            snap[r] = (st.st_mtime_ns, st.st_size)
    return snap


def changes(before: dict, after: dict) -> list[str]:
    """Paths created, deleted or modified between two snapshots."""
    return sorted((set(before) ^ set(after)) | {k for k in set(before) & set(after) if before[k] != after[k]})


def _hash_dir(p: Path) -> str:
    head = _git(["rev-parse", "HEAD"], p)
    if head is not None:
        status = "\n".join(line for line in (_git(["status", "--porcelain", "--", "."], p) or "").splitlines()
                           if not CACHE_DIRS & set(Path(line[3:].strip().strip('"')).parts))
        return "git:" + hashlib.sha256((head + status).encode()).hexdigest()
    h = hashlib.sha256()
    count = 0
    for root, dirs, files in os.walk(p):
        dirs[:] = sorted(d for d in dirs if d != ".git" and d not in CACHE_DIRS)
        for name in sorted(files):
            fp = Path(root) / name
            try:
                st = fp.stat()
            except OSError:
                continue
            h.update(f"{fp.relative_to(p)}:{st.st_size}:{st.st_mtime_ns}\n".encode())
            count += 1
            if count >= MAX_WALK_FILES:
                return "walk-capped:" + h.hexdigest()
    return "walk:" + h.hexdigest()


def fingerprint(workdir: str | None, writes: list[str] | None) -> str | None:
    if not writes:
        return None
    base = Path(workdir).expanduser() if workdir else None
    parts = []
    for t in sorted(set(writes)):
        if not isinstance(t, str) or "://" in t:
            continue
        p = Path(t).expanduser()
        if not p.is_absolute():
            if base is None:
                continue
            p = base / p
        try:
            if not p.exists():
                parts.append(f"{t}=absent")
            elif p.is_file():
                parts.append(f"{t}={_hash_file(p)}")
            elif p.is_dir():
                # os.walk swallows an unreadable dir's scandir error and hashes it
                # as empty -- probe readability first so a denied dir is a marker,
                # not a false match against a genuinely empty one.
                if not os.access(p, os.R_OK | os.X_OK):
                    parts.append(f"{t}=unreadable")
                else:
                    parts.append(f"{t}={_hash_dir(p)}")
        except OSError:
            # A declared read the kernel cannot open (agent-owned 0600 run
            # artifact, measured live 2026-12-09 killing every tick in
            # `_salvage`) is a fingerprint VALUE, not a crash: the marker is
            # stable while the denial lasts and differs from any real hash, so
            # `_stale` fails safe in both directions.
            parts.append(f"{t}=unreadable")
    if not parts:
        return None
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


VALIDATION_STATUSES = ("fresh", "stale", "superseded")


def _validate_scope_path(workdir: Path, rel: str) -> Path:
    if not isinstance(rel, str) or not rel or "://" in rel:
        raise ValueError(f"invalid scoped path: {rel!r}")
    candidate = Path(rel)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"path escapes workspace: {rel!r}")
    root = workdir.resolve()
    resolved = (root / candidate).resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError as e:
        raise ValueError(f"symlink or path escapes workspace: {rel!r}") from e
    return resolved


def compute_validation_fingerprint(
    workdir: Path | str,
    scope: list[str] | tuple[str, ...],
    *,
    rules_digest: str = "",
    instruction: str = "",
    extra: dict | None = None,
) -> dict:
    """Bind git HEAD, validated scoped path digests, rules_digest, and instruction."""
    root = Path(workdir).expanduser().resolve()
    file_hashes: dict[str, str] = {}
    for rel in sorted(set(scope)):
        p = _validate_scope_path(root, rel)
        if not p.exists():
            file_hashes[rel] = "absent"
        elif p.is_file():
            file_hashes[rel] = _hash_file(p)
        elif p.is_dir():
            file_hashes[rel] = _hash_dir(p)
        else:
            file_hashes[rel] = "special"
    head = (_git(["rev-parse", "HEAD"], root) or "").strip()
    payload = {
        "git_head": head,
        "files": file_hashes,
        "rules_digest": rules_digest,
        "instruction": instruction,
        "extra": extra or {},
    }
    fp = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"fingerprint": fp, "git_head": head, "files": file_hashes, "rules_digest": rules_digest}


class ValidationCache:
    """Durable SQLite store for dependency-scoped reusable validation results."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = db.connect(self.db_path)
        try:
            with db.write_txn(conn):
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS validation_cache (
                           fingerprint TEXT PRIMARY KEY,
                           work_id TEXT NOT NULL,
                           status TEXT NOT NULL,
                           scope_json TEXT NOT NULL,
                           results_json TEXT NOT NULL,
                           rules_digest TEXT NOT NULL DEFAULT '',
                           created_at TEXT NOT NULL,
                           superseded_at TEXT
                       )"""
                )
                db.ensure_schema_version(conn, "aux:validation_cache", 1)
        finally:
            db.close(conn)

    def lookup(self, fp: str) -> dict | None:
        conn = db.connect(self.db_path)
        try:
            row = conn.execute(
                "SELECT * FROM validation_cache WHERE fingerprint = ? AND status = 'fresh'",
                (fp,),
            ).fetchone()
        finally:
            db.close(conn)
        if row is None:
            return None
        return {
            "fingerprint": row["fingerprint"],
            "work_id": row["work_id"],
            "status": row["status"],
            "scope": json.loads(row["scope_json"]),
            "results": json.loads(row["results_json"]),
            "rules_digest": row["rules_digest"],
            "created_at": row["created_at"],
        }

    def record(
        self,
        fp: str,
        *,
        work_id: str,
        scope: list[str],
        results: list[dict],
        rules_digest: str = "",
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        conn = db.connect(self.db_path)
        try:
            with db.write_txn(conn):
                conn.execute(
                    """INSERT OR REPLACE INTO validation_cache
                       (fingerprint, work_id, status, scope_json, results_json, rules_digest, created_at, superseded_at)
                       VALUES (?, ?, 'fresh', ?, ?, ?, ?, NULL)""",
                    (fp, work_id, json.dumps(scope), json.dumps(results), rules_digest, now),
                )
        finally:
            db.close(conn)

    def supersede_work(self, work_id: str) -> int:
        now = datetime.now(timezone.utc).isoformat()
        conn = db.connect(self.db_path)
        try:
            with db.write_txn(conn):
                cur = conn.execute(
                    "UPDATE validation_cache SET status = 'superseded', superseded_at = ? "
                    "WHERE work_id = ? AND status = 'fresh'",
                    (now, work_id),
                )
                return cur.rowcount
        finally:
            db.close(conn)
