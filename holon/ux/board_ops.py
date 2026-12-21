"""Canonical `board.promote_objective` verb (C-08 dedup).

ONE implementation shared by the CLI (`holon board promote-objective`) and the
web `POST /api/v1/act` token `board.promote_objective` — the two surfaces used
to carry diverging copies of the same promote logic, and both swallowed the
hash-chained audit event, skipped the `.genome-lock` coordination file, never
committed the record, and left every read cache stale.

Pipeline (fail-closed at every step):

  1. parse `<scope>:<OB-id>` and load the federated graph for that scope;
  2. the SMART / first-principles / inversion gate (`_objective_gate`) —
     blockers return `{"promoted": False, ...}` rather than raising;
  3. take the record's `.genome-lock` (the same flock `genome.Gaurded` uses)
     for the whole read-modify-write-commit window — an active genome writer
     refuses the promotion with a clear message instead of interleaving;
  4. rewrite `state:` / `board_approval_ref:` / `## History` in the OB-*.md;
  5. git-commit ONLY that file in its repo (`HOLON_ACTOR_ALTITUDE=chair`,
     never push); a commit failure restores the original bytes and raises;
  6. write the hash-chained `objective` event — a failure attempts to roll the
     commit back and ALWAYS raises (the audit chain is never optional);
  7. `notify(payload)` lets the calling surface invalidate read caches and
     push the SSE `objective` event — `holon.ux` cannot import `adapters`, so
     the web layer passes the callback.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any, Callable

from holon.core import vocab
from holon.core.db import now as _now

_OBJECTIVE_REQUIRED_FIELDS = ("metric", "target", "baseline", "deadline",
                              "assumptions", "failure_modes")


class ObjectivePromoteError(ValueError):
    """Hard promotion failure. `kind`/`status` let each surface map it:
    `usage` → CLI exit 2 / HTTP 400, `conflict` → 409, `failed` → 500."""

    def __init__(self, message: str, *, kind: str = "failed", status: int = 500):
        super().__init__(message)
        self.kind = kind
        self.status = status


def parse_objective_ref(ref: str) -> tuple[str, str]:
    """`holding:OB-001`, `venture:oss-growth:OB-001`, `oss-growth:OB-001` -> (ns, OB-id)."""
    parts = [p for p in str(ref).split(":") if p]
    if len(parts) < 2:
        raise ObjectivePromoteError(
            "pass <scope>:<OB-id>, e.g. holding:OB-001 or "
            "venture:oss-growth:OB-001", kind="usage", status=400)
    obj_id, scope = parts[-1], ":".join(parts[:-1])
    # normalize: `oss-growth:OB-001` -> `venture:oss-growth`; explicit prefixes pass through
    if ":" not in scope:
        scope = f"venture:{scope}"
    return scope, obj_id


def _objective_gate(graph, node) -> tuple[list[str], list[str]]:
    """(blockers, warnings) for promoting `node` past draft. Fail-closed on
    SMART/first-principles/inversion gaps and decomposes_from cycles; warns on
    bootstrap gaps (no active bound process yet) without blocking `approved`."""
    from holon.graph import validator as gvalidator
    blockers: list[str] = []
    warnings: list[str] = []
    f = node.fields or {}
    for name in _OBJECTIVE_REQUIRED_FIELDS:
        val = f.get(name)
        empty = val is None or val == "" or val == [] or val == {}
        if empty:
            blockers.append(f"missing required v3 field `{name}`")
    target = str(f.get("target") or "")
    if target and not any(ch.isdigit() for ch in target):
        blockers.append(f"`target` has no number ({target!r}); SMART needs a measurable target")
    for cyc in gvalidator._find_decomposition_cycles(graph):
        if node.qid in cyc:
            blockers.append("decomposes_from cycle: " + " -> ".join(cyc))
            break
    # The validator's own v3 checks, scoped to this record: anything it would
    # flag at approved/active state is a blocker here too.
    report = gvalidator.validate_workspace(graph)
    for fnd in getattr(report, "findings", []) or []:
        if getattr(fnd, "entity_id", "") != node.qid:
            continue
        if getattr(fnd, "severity", "") == "error":
            blockers.append(f"{fnd.code}/{fnd.category}: {fnd.message}")
    if node.kind == "objective":
        has_active_proc = False
        try:
            for e in graph.outgoing(node.qid, "bound_processes"):
                tgt = graph.entities.get(e.dst)
                if tgt is not None and tgt.state in ("active", "approved"):
                    has_active_proc = True
        except Exception:
            pass
        if not has_active_proc:
            warnings.append("no active bound PR-* process yet — bootstrap warning only; "
                            "wire `bound_processes:` before relying on execution coverage")
    return blockers, warnings


def _rewrite_objective_state(path: Path, to_state: str, approval_ref: str,
                             note_line: str) -> None:
    """Surgical frontmatter + History-ledger edit of one OB-*.md record."""
    import re as _re
    text = path.read_text(encoding="utf-8")
    new = _re.sub(r'(?m)^(state:\s*)"[^"]*"', lambda m: m.group(1) + f'"{to_state}"', text, count=1)
    if new == text:
        new = _re.sub(r"(?m)^(state:\s*)'[^']*'", lambda m: m.group(1) + f'"{to_state}"',
                      new, count=1)
    if new == text:
        raise ValueError(f"no `state:` frontmatter field in {path}")
    new = _re.sub(r'(?m)^(board_approval_ref:\s*)"[^"]*"',
                  lambda m: m.group(1) + f'"{approval_ref}"', new, count=1)
    if "## History" in new:
        new = new.rstrip() + "\n" + note_line + "\n"
    else:
        new = new.rstrip() + "\n\n## History\n\n" + note_line + "\n"
    path.write_text(new, encoding="utf-8")


# ---------------------------------------------------------------------------
# .genome-lock — the same coordination file `genome.Gaurded` flocks
# ---------------------------------------------------------------------------

def _lock_path(path: Path) -> Path:
    return path.with_name(path.name + ".genome-lock")


def _try_flock_nb(fd) -> bool:
    try:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except (ImportError, AttributeError):
        return False  # platform without flock: caller falls back
    except OSError:
        return False


def _acquire_record_lock(path: Path):
    """Non-blocking exclusive lock on `<record>.genome-lock`.

    Returns the open fd to hold for the mutation window, or raises
    `ObjectivePromoteError` naming the lock when a genome writer holds it.
    Mirrors `genome.Guarded`'s file naming (never `*.lock`) so a concurrent
    `genome` command and a promotion can never interleave on one record.
    """
    lock = _lock_path(path)
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        import fcntl
    except ImportError:  # pragma: no cover - non-POSIX
        fcntl = None
    if fcntl is not None:
        fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise ObjectivePromoteError(
                f"{path.name} is locked by an in-flight genome write "
                f"({lock}); retry once it finishes",
                kind="conflict", status=409)
        return fd
    # No flock: Guarded's own fallback — exclusive create, brief retry window.
    import time
    for _ in range(30):
        try:
            return os.open(lock, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o644)
        except FileExistsError:
            time.sleep(0.1)
    raise ObjectivePromoteError(
        f"{path.name} is locked by an in-flight genome write ({lock}); "
        "retry once it finishes", kind="conflict", status=409)


def _release_record_lock(fd, lock: Path) -> None:
    try:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_UN)
    except Exception:
        pass
    try:
        os.close(fd)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# git — commit ONLY the promoted record, never push
# ---------------------------------------------------------------------------

def _git(repo: Path, *argv: str, env_extra: dict | None = None):
    env = dict(os.environ)
    env.update(env_extra or {})
    return subprocess.run(
        ["git", "-C", str(repo), *argv],
        capture_output=True, text=True, timeout=60, env=env)


def _git_is_repo(repo: Path) -> bool:
    """True only when `repo` is its OWN worktree root — a nested dir inside a
    parent repo must not have its record committed onto the parent's HEAD."""
    r = _git(repo, "rev-parse", "--show-toplevel")
    if r.returncode != 0:
        return False
    try:
        return Path(r.stdout.strip()).resolve() == repo.resolve()
    except OSError:
        return False


def _git_head_files(repo: Path) -> list[str]:
    r = _git(repo, "diff-tree", "--root", "--no-commit-id",
             "--name-only", "-r", "HEAD")
    if r.returncode != 0:
        return []
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def _commit_objective(repo: Path, path: Path, *, scope: str, obj_id: str,
                      to_state: str, approval_ref: str) -> dict:
    """Stage+commit exactly `path` under `repo`; roll back on any failure.

    `git commit -- <path>` (the --only pathspec form) can never sweep up
    unrelated staged work; the post-commit `diff-tree` check proves the commit
    contains ONLY the OB file before we trust it.
    """
    rel = path.resolve().relative_to(repo.resolve()).as_posix()
    msg = (f"board(objective): promote {scope}:{obj_id} to {to_state} "
           f"({approval_ref})")
    env = {"HOLON_ACTOR_ALTITUDE": "chair"}
    add = _git(repo, "add", "--", rel)
    if add.returncode != 0:
        raise ObjectivePromoteError(
            f"git add failed for {rel}: {(add.stderr or add.stdout).strip()[:300]}",
            kind="failed", status=500)
    commit = _git(repo, "commit", "-m", msg, "--", rel, env_extra=env)
    if commit.returncode != 0:
        # Unstage so the restored bytes below leave no phantom staged diff.
        _git(repo, "reset", "-q", "--", rel)
        raise ObjectivePromoteError(
            f"git commit failed for {rel}: "
            f"{(commit.stderr or commit.stdout).strip()[:300]}",
            kind="failed", status=500)
    files = _git_head_files(repo)
    if files != [rel]:
        _rollback_commit(repo, rel)
        raise ObjectivePromoteError(
            f"git commit for {rel} unexpectedly contained {files}; rolled back",
            kind="failed", status=500)
    sha = _git(repo, "rev-parse", "HEAD").stdout.strip()
    return {"committed": True, "sha": sha, "message": msg, "path": rel}


def _rollback_commit(repo: Path, rel: str) -> None:
    """Undo the tip commit we just made (soft reset keeps every other change)."""
    try:
        _git(repo, "reset", "--soft", "HEAD~1")
        _git(repo, "reset", "-q", "--", rel)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# the verb
# ---------------------------------------------------------------------------

def _find_objective(graph, scope: str, obj_id: str):
    node = None
    for n in graph.entities.values():
        if n.kind == "objective" and (n.id == obj_id or n.qid.endswith(":" + obj_id)):
            node = n
            break
    if node is None:
        raise ObjectivePromoteError(
            f"no objective {obj_id!r} found in scope {scope!r}",
            kind="conflict", status=404)
    return node


def _write_objective_event(home: Path, kernel, *, node, to_state: str,
                           approval_ref: str, path: Path, surface: str) -> None:
    """Hash-chained `objective` event — NEVER swallowed. The caller may pass a
    scope-bound Kernel (CLI) or None for the holding shard (web)."""
    note = (f"{surface} promote-objective {approval_ref}: {path}")
    if kernel is not None:
        kernel.work._event("objective", node.id, node.state, to_state,
                           note, actor=vocab.CHAIR)
        return
    from holon.core.paths import Home
    from holon.core.topology import TopologyPaths
    from holon.execution.service import Kernel
    k = Kernel(Home(home), actor=vocab.CHAIR, readonly=False,
               work_db_path=TopologyPaths(home).holding_db, shard_id="holding")
    try:
        k.work._event("objective", node.id, node.state, to_state,
                      note, actor=vocab.CHAIR)
    finally:
        try:
            k.close()
        except Exception:
            pass


def promote_objective(home, objective_ref: str, to_state: str = "approved", *,
                      actor: str = vocab.CHAIR, kernel=None,
                      surface: str = "cli",
                      notify: Callable[[dict], None] | None = None) -> dict:
    """Promote one draft OB-* to `approved`/`active`. Returns the result dict;
    `promoted: False` + `blockers` on a gate refusal; raises
    `ObjectivePromoteError` on lock/git/audit failures."""
    from holon.graph import loader as gloader
    home = Path(home)
    to_state = str(to_state or "approved").strip().lower()
    if to_state not in ("approved", "active"):
        raise ObjectivePromoteError("`to` must be 'approved' or 'active'",
                                    kind="usage", status=400)
    scope, obj_id = parse_objective_ref(objective_ref)
    graph = gloader.load_workspace_graph(home, scope=scope)
    node = _find_objective(graph, scope, obj_id)
    if node.state not in ("draft", "proposed"):
        raise ObjectivePromoteError(
            f"{node.qid} is already '{node.state}' — promotion is "
            "draft -> approved|active only", kind="conflict", status=409)
    blockers, warnings = _objective_gate(graph, node)
    if blockers:
        return {"objective": node.qid, "to": to_state, "promoted": False,
                "blockers": blockers, "warnings": warnings}
    repo_root = graph.repos.get(node.ns)
    path = (repo_root / node.path) if repo_root else None
    if path is None or not path.is_file():
        raise ObjectivePromoteError(
            f"objective record not found on disk: {node.ns}:{node.path}",
            kind="conflict", status=404)

    approval_ref = f"BOARD-{_now()[:10].replace('-', '')}-{obj_id}"
    stamp = _now()
    note_line = (f"- {stamp} — chair promoted `{node.id}` {node.state} -> {to_state} "
                 f"({approval_ref})")

    lock_fd = _acquire_record_lock(path)
    lock = _lock_path(path)
    original = path.read_bytes()
    committed = False
    commit_info: dict[str, Any] = {"committed": False, "reason": "not_attempted"}
    try:
        _rewrite_objective_state(path, to_state, approval_ref, note_line)
        repo = repo_root
        if repo is not None and _git_is_repo(repo):
            try:
                commit_info = _commit_objective(
                    repo, path, scope=scope, obj_id=obj_id,
                    to_state=to_state, approval_ref=approval_ref)
                committed = True
            except ObjectivePromoteError:
                path.write_bytes(original)  # roll the record bytes back
                raise
        elif repo is not None:
            commit_info = {"committed": False, "reason": "not_a_git_repo"}
        # Audit chain LAST among the mutations: if it cannot record the
        # promotion the whole promotion is rolled back and the error is loud.
        try:
            _write_objective_event(
                home, kernel, node=node, to_state=to_state,
                approval_ref=approval_ref, path=path, surface=surface)
        except Exception as exc:
            # The audit chain is load-bearing: no event, no promotion. Restore
            # the record bytes always; undo the commit too when one landed.
            path.write_bytes(original)
            if committed and repo is not None:
                _rollback_commit(repo, path.resolve().relative_to(
                    repo.resolve()).as_posix())
            raise ObjectivePromoteError(
                f"audit chain refused the promotion event: {exc}; "
                "the record change was rolled back",
                kind="failed", status=500) from exc
    finally:
        _release_record_lock(lock_fd, lock)

    payload = {"objective": node.qid, "path": str(path), "from": node.state,
               "to": to_state, "board_approval_ref": approval_ref,
               "promoted": True, "warnings": warnings, "git": commit_info}
    if notify is not None:
        try:
            notify(payload)
        except Exception:
            pass  # cache/SSE fan-out is best-effort; the promotion already landed
    return payload
