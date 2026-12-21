"""Workspace execution fencing: isolated git worktrees, three-dot attribution,
cooperative path claims, and worker recursion guards.

Stdlib-only (Law 1), harness-agnostic (Law 2), one SQLite writer for path claims
under `$HOLON_HOME/execution/runtime/claims.sqlite3` (Law 3).
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import secrets
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Mapping

from holon.core import db, vocab

WORKER_ENV = "HOLON_WORKER"
ALLOW_NESTED_ENV = "HOLON_ALLOW_NESTED"
LINKED_DEPENDENCY_DIRS = ("node_modules", ".venv", "venv")
_LINK_SEARCH_DEPTH = 2

# Commands a running worker body must never start recursively in-process or from
# an unisolated subshell. Employee collaboration (`msg request`, `claim`, `submit`,
# `work show`, `memory`) remains open.
NESTED_BLOCKED_COMMANDS = frozenset({
    "tick",
    "dispatch",
    "watchdog",
    "work add",
    "operation add",
    "migrate",
    "isolation apply",
})
_TRUTHY = frozenset({"1", "true", "yes", "on"})
_CHANGE_TYPES = {
    "A": "added",
    "M": "modified",
    "D": "deleted",
    "T": "typechange",
}


class WorkspaceError(RuntimeError):
    """Raised when workspace isolation cannot be constructed safely."""


class ChangeSetUnresolved(RuntimeError):
    """Raised when a run branch's diff cannot be resolved (fail closed)."""


class PathClaimConflict(RuntimeError):
    """Raised when a requested path overlaps an active claim owned by another run."""

    def __init__(self, path: str, owner: str) -> None:
        super().__init__(f"path is already claimed by {owner}: {path}")
        self.path = path
        self.owner = owner


@dataclass(frozen=True, slots=True)
class ChangePath:
    path: str
    change_type: str
    pre_hash: str | None
    post_hash: str | None


@dataclass(frozen=True, slots=True)
class ChangeSet:
    branch: str
    integration_branch: str
    merge_base: str
    paths: tuple[ChangePath, ...]


@dataclass(frozen=True, slots=True)
class PathClaim:
    claim_id: str
    repo_identity: str
    path: str
    owner: str
    acquired_at: float
    renewed_at: float
    ttl_s: float


def stage_may_write(stage: str) -> bool:
    """Derive write intent from the canonical `vocab.POSTURE` table."""
    return vocab.POSTURE.get(stage) == "act"


def attributed_writes(stage: str, writes: Iterable[str] | None) -> list[str]:
    """Read-only (`observe`) stages cannot claim ambient repository edits as writes."""
    if not stage_may_write(stage):
        return []
    return [str(w) for w in (writes or []) if isinstance(w, str) and w.strip()]


def nested_start_blocked(command_path: str | None, env: Mapping[str, str] | None = None) -> str | None:
    """Return a refusal message when a running worker tries to invoke an orchestration command."""
    if not command_path or command_path not in NESTED_BLOCKED_COMMANDS:
        return None
    src = os.environ if env is None else env
    if (src.get(WORKER_ENV) or "").strip().lower() not in _TRUTHY:
        return None
    if (src.get(ALLOW_NESTED_ENV) or "").strip().lower() in _TRUTHY:
        return None
    return (f"nested orchestration command `{command_path}` refused ({WORKER_ENV}=1): "
            f"submit results or use `msg request` instead (override: {ALLOW_NESTED_ENV}=1)")


# ── Per-run git worktrees & three-dot change attribution ──────────────────────
def _git(cwd: str | Path, *args: str, timeout: int = 60) -> str:
    try:
        res = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                             timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise WorkspaceError(f"git {' '.join(args)} failed: {e}") from None
    if res.returncode != 0:
        raise WorkspaceError((res.stderr or res.stdout or f"git {' '.join(args)} failed").strip())
    return res.stdout.strip()


def is_git_repo(cwd: str | Path) -> bool:
    try:
        top = _git(cwd, "rev-parse", "--show-toplevel", timeout=10)
        return bool(top)
    except WorkspaceError:
        return False


def _dependency_dirs(top: Path) -> list[Path]:
    found: list[Path] = []
    for depth in range(_LINK_SEARCH_DEPTH):
        pattern = "/".join(["*"] * depth + ["{name}"]) if depth else "{name}"
        for name in LINKED_DEPENDENCY_DIRS:
            for p in top.glob(pattern.format(name=name)):
                if p.is_dir() and not p.is_symlink():
                    found.append(p)
    return found


def _exclude_links(top: Path, linked: list[str]) -> None:
    if not linked:
        return
    common = Path(_git(top, "rev-parse", "--git-common-dir"))
    if not common.is_absolute():
        common = (top / common).resolve()
    exclude = common / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    present = set(exclude.read_text(encoding="utf-8").splitlines()) if exclude.exists() else set()
    missing = [f"/{p}" for p in linked if f"/{p}" not in present]
    if missing:
        with exclude.open("a", encoding="utf-8") as fh:
            fh.write("".join(f"{line}\n" for line in missing))


def create_isolated_worktree(cwd: str | Path, run_id: str, state_root: str | Path) -> dict:
    """Create a per-run git worktree + branch under `state_root/worktrees/<run_id>`."""
    cwd_path = Path(cwd).expanduser().resolve()
    if not cwd_path.is_dir():
        raise WorkspaceError(f"workdir does not exist: {cwd}")
    top = Path(_git(cwd_path, "rev-parse", "--show-toplevel")).resolve()
    rel = os.path.relpath(cwd_path, top)
    head = _git(top, "rev-parse", "HEAD")
    branch = f"holon/run-{run_id}"
    wt_root = Path(state_root).expanduser().resolve() / "worktrees"
    wt_root.mkdir(parents=True, exist_ok=True)
    worktree = wt_root / run_id
    _git(top, "worktree", "add", "-q", "-b", branch, str(worktree), head)

    linked: list[str] = []
    for src in _dependency_dirs(top):
        rel_dep = src.relative_to(top)
        dst = worktree / rel_dep
        if dst.exists() or not dst.parent.is_dir():
            continue
        dst.symlink_to(src, target_is_directory=True)
        linked.append(rel_dep.as_posix())
    _exclude_links(top, linked)

    return {
        "cwd": str(worktree / rel) if rel != "." else str(worktree),
        "worktree": str(worktree),
        "branch": branch,
        "base": head,
        "repo": str(top),
        "linked": linked,
    }


# Paths whose edits need an independent merge auditor before they advance the
# integration branch. Matched as path prefixes; a diff that touches any of them
# is critical regardless of how few lines it changes.
CRITICAL_PATH_PREFIXES = (
    "holon/core/",
    "holon/execution/",
    "holon/integrity/",
    "holon/migrations/",
    "schemas/",
    "pyproject.toml",
    "install.py",
    "install.sh",
)
CRITICAL_FILES_THRESHOLD = 8


def repo_lock_path(runtime_dir: str | Path, repo: str | Path) -> Path:
    """The per-repository integration mutex path.

    Parallel submissions all advance one branch, and `git merge` writes `.git/index.lock`;
    two bodies merging at once collide and one merge aborts. The lock lives under
    `$HOLON_HOME` rather than in the repository so a read-only checkout is still
    promotable, and the repo hash keeps two checkouts in one home apart.
    """
    h = hashlib.sha256(str(Path(repo).expanduser().resolve()).encode("utf-8")).hexdigest()[:20]
    return Path(runtime_dir).expanduser().resolve() / f"merge-{h}.lock"


@contextlib.contextmanager
def repository_lock(lock_path: str | Path):
    """Advisory exclusive lock around every integration-branch advance."""
    path = Path(lock_path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def is_critical_change(paths: Iterable[str], *, grade: str | None = None,
                       threshold: int = CRITICAL_FILES_THRESHOLD) -> bool:
    """Whether a change set must be routed to the independent merge auditor.

    Three independent triggers: a protected path prefix, a grade at or above G2, or a
    wide refactor touching `threshold` or more files. Everything else auto-merges.
    """
    if grade and grade.upper() in {"G2", "G3", "G4", "G5"}:
        return True
    normed = [str(p).replace("\\", "/").lstrip("./") for p in paths]
    if len(normed) >= threshold:
        return True
    return any(p == pre.rstrip("/") or p.startswith(pre) for p in normed for pre in CRITICAL_PATH_PREFIXES)


def _is_ancestor(repo: str, ancestor: str, descendant: str) -> bool:
    res = subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", ancestor, descendant],
                         capture_output=True, text=True, timeout=30)
    return res.returncode == 0


def worktree_quiescent(worktree: str | Path, *, timeout_s: float = 10.0) -> bool:
    """Wait for a run's tree to stop moving before it is force-removed.

    `git worktree remove --force` under a body that is still writing deletes the tree
    underneath it and can leave a half-written index or an orphaned process group. The
    probe is observational (no process table): the tree is quiet when no git lock is
    held and the porcelain output has been byte-identical for two consecutive samples.
    """
    wt = Path(worktree)
    deadline = time.time() + max(0.0, timeout_s)
    previous = None
    while time.time() <= deadline:
        try:
            current = _git(wt, "status", "--porcelain", timeout=10)
            git_dir = Path(_git(wt, "rev-parse", "--git-dir", timeout=10))
            if not git_dir.is_absolute():
                git_dir = (wt / git_dir).resolve()
        except WorkspaceError:
            return False
        if (git_dir / "index.lock").exists():
            previous = None
            time.sleep(0.2)
            continue
        if previous is not None and current == previous:
            return True
        previous = current
        time.sleep(0.2)
    return False


def _changed_paths(repo: str, base: str, tip: str) -> list[str]:
    raw = _git(repo, "diff", "--name-only", base, tip, timeout=30)
    return [line for line in raw.splitlines() if line.strip()]


def ensure_ref(worktree: str, branch: str, fallback: str) -> str:
    """Ensure the worktree is on `branch`, materialising it from `fallback` if needed."""
    try:
        current = _git(worktree, "rev-parse", "--abbrev-ref", "HEAD")
    except WorkspaceError:
        current = ""
    if current != branch:
        res = subprocess.run(["git", "-C", worktree, "checkout", "-q", "-B", branch, fallback],
                             capture_output=True, text=True, timeout=60)
        if res.returncode != 0:
            raise WorkspaceError((res.stderr or res.stdout).strip())
    return _git(worktree, "rev-parse", "HEAD")


def promote_worktree(worktree_info: Mapping[str, object], *, message: str | None = None,
                     runtime_dir: str | Path | None = None,
                     checks: Callable[[], object] | None = None,
                     critical: bool | None = None,
                     grade: str | None = None,
                     changed_paths: Iterable[str] | None = None) -> dict:
    """Commit the run's edits, rebase onto the integration tip, verify, then integrate.

    A WORKER EDITS THE WORKTREE; IT DOES NOT COMMIT. The branch created at claim
    therefore carried no commits, so `resolve_change_set` reported an empty set for
    every real run -- the change attribution the whole isolation layer exists for was
    silently blind. Promotion stages everything in the isolated tree, commits it on the
    run branch (the tree is the run's own, so `add -A` cannot reach the shared checkout),
    then integrates it through a Rebase -> Verify -> Risk-Gate -> Merge state machine:

    * Every advance of the shared branch happens under a per-repository `flock`, so
      20-50 concurrent submissions serialise instead of colliding on `.git/index.lock`.
    * When another body has moved the integration tip since this run claimed, the run
      branch is rebased onto it inside the worker tree. Trivial, non-overlapping
      advances rebase cleanly and auto-merge; a true hunk collision aborts the rebase
      and is reported as a conflict, never forced.
    * After a rebase, the caller's `checks` callable re-verifies the rebased tree.
    * A critical diff (protected path, G2+ grade, or a wide refactor) is NOT merged: it
      is staged into the merge-audit queue for an independent auditor.
    """
    repo = str(worktree_info.get("repo") or "")
    worktree = str(worktree_info.get("worktree") or "")
    branch = str(worktree_info.get("branch") or "")
    if not (repo and worktree and branch) or not Path(worktree).is_dir():
        return {"promoted": False, "reason": "no worktree"}
    lock_path = repo_lock_path(runtime_dir, repo) if runtime_dir else None
    ctx = repository_lock(lock_path) if lock_path else contextlib.nullcontext()
    with ctx:
        try:
            if _git(worktree, "status", "--porcelain"):
                _git(worktree, "add", "-A")
                _git(worktree, "-c", "user.name=holon", "-c", "user.email=holon@localhost",
                     "commit", "-q", "-m", message or f"{branch}: the run's accepted change set")
            head = _git(worktree, "rev-parse", "HEAD")
            repo_head = _git(repo, "rev-parse", "HEAD")
            base = _git(repo, "merge-base", repo_head, branch)
        except WorkspaceError as e:
            return {"promoted": False, "reason": "unresolved", "detail": str(e)}
        if head == base:
            return {"promoted": False, "reason": "no changes"}

        # ── Rebase onto the current integration tip ──────────────────────────────
        rebased = False
        if not _is_ancestor(repo, repo_head, branch):
            res = subprocess.run(["git", "-C", worktree, "rebase", repo_head],
                                 capture_output=True, text=True, timeout=300)
            if res.returncode != 0:
                subprocess.run(["git", "-C", worktree, "rebase", "--abort"],
                               capture_output=True, text=True)
                return {"promoted": False, "reason": "conflict", "rebased": False,
                        "detail": (res.stderr or res.stdout or "rebase failed").strip()[-500:]}
            rebased = True
            try:
                head = _git(worktree, "rev-parse", "HEAD")
            except WorkspaceError as e:
                return {"promoted": False, "reason": "unresolved", "detail": str(e)}

        paths = list(changed_paths) if changed_paths is not None else _changed_paths(repo, repo_head, head)

        # ── Re-verify the rebased tree before anything advances ─────────────────
        if rebased and checks is not None:
            try:
                result = checks()
                ok = bool(result) and all(c.get("ok") for c in result)
            except Exception as e:      # a check that cannot run is not a pass
                return {"promoted": False, "reason": "checks", "rebased": True,
                        "detail": f"post-rebase check error: {type(e).__name__}: {e}"}
            if not ok:
                return {"promoted": False, "reason": "checks", "rebased": True,
                        "detail": "post-rebase checks failed; the tree was not merged"}

        crit = is_critical_change(paths, grade=grade) if critical is None else bool(critical)
        if crit:
            audit = queue_merge_audit(runtime_dir or Path(repo).parent, {
                "repo": repo, "worktree": worktree, "branch": branch,
                "commit": head, "paths": paths, "rebased": rebased,
            })
            return {"promoted": False, "reason": "audit_required", "rebased": rebased,
                    "branch": branch, "commit": head, "paths": paths, "audit": audit}

        res = subprocess.run(["git", "-C", repo, "merge", "--ff-only", "-m",
                              message or f"holon: accept {branch}", branch],
                             capture_output=True, text=True, timeout=120)
        if res.returncode != 0:
            res = subprocess.run(["git", "-C", repo, "merge", "--no-ff", "-m",
                                  message or f"holon: accept {branch}", branch],
                                 capture_output=True, text=True, timeout=120)
        if res.returncode != 0:
            subprocess.run(["git", "-C", repo, "merge", "--abort"], capture_output=True, text=True)
            return {"promoted": False, "reason": "conflict", "rebased": rebased,
                    "detail": (res.stderr or res.stdout or "merge failed").strip()[-500:]}
        return {"promoted": True, "branch": branch, "commit": head, "rebased": rebased}


# ── Merge-audit queue (critical diffs) ────────────────────────────────────────
def _audit_dir(runtime_dir: str | Path) -> Path:
    path = Path(runtime_dir).expanduser().resolve() / "merge-audit"
    path.mkdir(parents=True, exist_ok=True)
    return path


def queue_merge_audit(runtime_dir: str | Path, info: Mapping[str, object]) -> dict:
    """Persist a critical promotion for an independent auditor to accept or reject."""
    payload = {**info, "id": hashlib.sha256(
        f"{info.get('repo')}:{info.get('branch')}:{info.get('commit')}".encode()).hexdigest()[:16],
        "queued_at": time.time(), "status": "pending"}
    path = _audit_dir(runtime_dir) / f"{payload['id']}.json"
    path.write_text(json.dumps(payload, indent=2))
    return payload


def annotate_merge_audit(runtime_dir: str | Path, audit_id: str, **fields: object) -> dict:
    """Attach the work/run/node a queued audit must resume once it is decided."""
    path = _audit_dir(runtime_dir) / f"{audit_id}.json"
    item = json.loads(path.read_text())
    item.update(fields)
    path.write_text(json.dumps(item, indent=2))
    return item


def list_merge_audits(runtime_dir: str | Path, *, status: str | None = None) -> list[dict]:
    out = []
    for p in sorted(_audit_dir(runtime_dir).glob("*.json")):
        try:
            item = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if status is None or item.get("status") == status:
            out.append(item)
    return out


def decide_merge_audit(runtime_dir: str | Path, audit_id: str, *, approve: bool,
                       actor: str, note: str = "") -> dict:
    """Accept or reject a queued critical merge. Approval performs the merge itself."""
    path = _audit_dir(runtime_dir) / f"{audit_id}.json"
    if not path.is_file():
        raise WorkspaceError(f"no merge audit {audit_id}")
    item = json.loads(path.read_text())
    if item.get("status") != "pending":
        raise WorkspaceError(f"merge audit {audit_id} is already {item.get('status')}")
    if item.get("kind") == "graduation":
        # A graduation review has no branch to land: `repo` is the PROPOSED destination path,
        # `commit` is "", and `work_id` is None. Approving records the verdict; the file-level
        # promotion (or the distribution release) is the caller's separate act — which is also
        # why this path exists: running the git merge on a graduation item used to fail on a
        # path that is not a repository, so the queue could never be drained through the CLI.
        item.update(status="approved" if approve else "rejected", decided_by=actor,
                    decided_at=time.time(), note=note,
                    result={"promoted": False, "review": "approved" if approve else "rejected"})
        path.write_text(json.dumps(item, indent=2))
        return item
    result: dict = {"promoted": False, "reason": "rejected"}
    if approve:
        with repository_lock(repo_lock_path(runtime_dir, item["repo"])):
            repo_head = _git(item["repo"], "rev-parse", "HEAD")
            if not _is_ancestor(item["repo"], repo_head, item["branch"]):
                # rebase the audited branch onto the tip before accepting it
                res = subprocess.run(["git", "-C", item["worktree"], "rebase", repo_head],
                                     capture_output=True, text=True, timeout=300)
                if res.returncode != 0:
                    subprocess.run(["git", "-C", item["worktree"], "rebase", "--abort"],
                                   capture_output=True, text=True)
                    raise WorkspaceError("audited branch no longer rebases cleanly; rework it")
                item["commit"] = _git(item["worktree"], "rev-parse", "HEAD")
            res = subprocess.run(["git", "-C", item["repo"], "merge", "--ff-only", "-m",
                                  f"holon: merge-audited {item['branch']}", item["branch"]],
                                 capture_output=True, text=True, timeout=120)
            if res.returncode != 0:
                raise WorkspaceError((res.stderr or res.stdout).strip()[-500:])
            result = {"promoted": True, "commit": item["commit"]}
    item.update(status="approved" if approve else "rejected", decided_by=actor,
                decided_at=time.time(), note=note, result=result)
    path.write_text(json.dumps(item, indent=2))
    return item


def cleanup_worktree(worktree_info: Mapping[str, object], *, remove_branch: bool = False,
                     quiesce_timeout_s: float = 10.0) -> None:
    """Remove the worktree checkout; unmerged branches stay intact unless `remove_branch=True`."""
    repo = str(worktree_info.get("repo") or "")
    wt = str(worktree_info.get("worktree") or "")
    branch = str(worktree_info.get("branch") or "")
    if repo and wt and Path(wt).exists():
        # Do not delete a tree a body is still writing: a force-remove under a live
        # process group leaves a corrupt index and an orphaned writer.
        if not worktree_quiescent(wt, timeout_s=quiesce_timeout_s):
            raise WorkspaceError(f"worktree still busy: {wt}")
        _git(repo, "worktree", "remove", "--force", wt)
    if remove_branch and repo and branch:
        _git(repo, "branch", "-D", branch)


def resolve_change_set(repo_root: str | Path, branch: str, *, integration_branch: str = "HEAD") -> ChangeSet:
    """Resolve paths changed by `branch` using three-dot merge-base semantics."""
    repo = Path(repo_root).expanduser().resolve()
    try:
        merge_base = _git(repo, "merge-base", integration_branch, branch, timeout=30)
        raw = _git(repo, "diff", "--raw", "--no-renames", "--no-abbrev", merge_base, branch, timeout=30)
    except WorkspaceError as e:
        raise ChangeSetUnresolved(f"cannot resolve change set for {branch!r}: {e}") from None
    paths: list[ChangePath] = []
    for line in raw.splitlines():
        if not line.strip() or "\t" not in line:
            continue
        meta, path = line.split("\t", 1)
        cols = meta.lstrip(":").split()
        if len(cols) < 5:
            continue
        pre_h, post_h, status = cols[2], cols[3], cols[4][:1]
        paths.append(ChangePath(
            path=path,
            change_type=_CHANGE_TYPES.get(status, status.lower()),
            pre_hash=None if set(pre_h) == {"0"} else pre_h,
            post_hash=None if set(post_h) == {"0"} else post_h,
        ))
    return ChangeSet(branch=branch, integration_branch=integration_branch,
                     merge_base=merge_base, paths=tuple(paths))


# ── Cooperative path claims ───────────────────────────────────────────────────
def _norm_path(raw: str | Path) -> str:
    text = str(raw or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    parts = [p for p in text.split("/") if p and p != "."]
    if any(p == ".." for p in parts):
        raise ValueError(f"claim path escapes root: {raw!r}")
    return "/".join(parts) or "."


def _overlaps(a: str, b: str) -> bool:
    if a == "." or b == "." or a == b:
        return True
    return a.startswith(b + "/") or b.startswith(a + "/")


def _dedupe_ancestors(paths: Iterable[str]) -> list[str]:
    ordered = sorted({_norm_path(p) for p in paths}, key=lambda p: (0 if p == "." else len(p.split("/")), p))
    kept: list[str] = []
    for p in ordered:
        if any(_overlaps(p, k) and (k == "." or p == k or p.startswith(k + "/")) for k in kept):
            continue
        kept.append(p)
    return kept


class PathClaimRegistry:
    """SQLite WAL ledger for cooperative path claims across concurrent runs."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._tx() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS path_claims (
                    repo_identity TEXT NOT NULL,
                    path TEXT NOT NULL,
                    claim_id TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    acquired_at REAL NOT NULL,
                    renewed_at REAL NOT NULL,
                    ttl_s REAL NOT NULL,
                    PRIMARY KEY (repo_identity, path)
                )
            """)
            db.ensure_schema_version(conn, "aux:claims", 1)

    @contextlib.contextmanager
    def _tx(self):
        # Same connection contract as every other runtime store: WAL and a 15 s
        # busy timeout, so a concurrent claim waits instead of failing at 2 s.
        conn = db.connect(self.db_path)
        try:
            with db.write_txn(conn):
                yield conn
        finally:
            db.close(conn)

    @staticmethod
    def repo_key(repo: str | Path) -> str:
        resolved = str(Path(repo).expanduser().resolve())
        return hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:24]

    def acquire_many(self, repo: str | Path, paths: Iterable[str | Path], *,
                     owner: str, ttl_s: float = 3600.0) -> list[PathClaim]:
        if not owner.strip():
            raise ValueError("owner required")
        if ttl_s <= 0:
            raise ValueError("ttl_s must be positive")
        rk = self.repo_key(repo)
        normed = _dedupe_ancestors([str(p) for p in paths])
        if not normed:
            return []
        now_t = time.time()
        with self._tx() as conn:
            conn.execute("DELETE FROM path_claims WHERE repo_identity=? AND renewed_at + ttl_s <= ?",
                         (rk, now_t))
            live = conn.execute("SELECT * FROM path_claims WHERE repo_identity=?", (rk,)).fetchall()
            for req in normed:
                for row in live:
                    if _overlaps(req, row["path"]) and row["owner"] != owner:
                        raise PathClaimConflict(row["path"], row["owner"])
            claimed: list[PathClaim] = []
            for p in normed:
                cid = secrets.token_urlsafe(18)
                conn.execute(
                    "INSERT OR REPLACE INTO path_claims "
                    "(repo_identity, path, claim_id, owner, acquired_at, renewed_at, ttl_s) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (rk, p, cid, owner, now_t, now_t, float(ttl_s)),
                )
                claimed.append(PathClaim(cid, rk, p, owner, now_t, now_t, float(ttl_s)))
            return claimed

    def release(self, repo: str | Path, path: str | Path, claim_id: str) -> bool:
        rk = self.repo_key(repo)
        p = _norm_path(path)
        with self._tx() as conn:
            cur = conn.execute("DELETE FROM path_claims WHERE repo_identity=? AND path=? AND claim_id=?",
                               (rk, p, claim_id))
            return cur.rowcount > 0

    def release_owner(self, owner: str) -> int:
        with self._tx() as conn:
            cur = conn.execute("DELETE FROM path_claims WHERE owner=?", (owner,))
            return cur.rowcount
