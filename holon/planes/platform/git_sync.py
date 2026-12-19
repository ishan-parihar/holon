"""Per-repo Git sync and lean sharded SQLite checkpointing for multi-repo workspaces.

Layer: L3 (`holon.planes.platform.git_sync`).

Replaces redundant full-`$HOLON_HOME` tarballs with:
  1. Per-repo Git health/commit/sync across `holding`, `ventures/*`, `services/*`, `plugins/*`
     with secret-scrub blocking and configurable `max_git_blob_mb` (default 5 MB).
  2. Online SQLite `.backup()` checkpointing of sharded DBs under `var/db/` into
     `var/backups/<stamp>/` with strict retention and a free-disk gate.

Never alters legacy `holon.integrity.backup` behavior when `layout_mode == "legacy_single"`.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from holon.core.secrets import (
    is_sensitive_path,
    scan_repo_sensitive_files,
    scan_text_for_secret_alerts,
)
from holon.core.shards import ShardRouter
from holon.core.topology import TopologyPaths

DEFAULT_MAX_GIT_BLOB_MB = 5.0
DEFAULT_MIN_FREE_DISK_PCT = 10.0
DEFAULT_BACKUP_KEEP = 7
_MAX_SECRET_SCAN_BYTES = 512_000


def _git(repo: Path, *argv: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *argv],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _disk_free_pct(path: Path) -> float:
    target = path
    while not target.exists() and target != target.parent:
        target = target.parent
    usage = shutil.disk_usage(target)
    if usage.total <= 0:
        return 0.0
    return (usage.free / usage.total) * 100.0


def scan_path_for_secrets(repo: Path, rel_path: str) -> str | None:
    """Return a short reason string if `rel_path` matches a sensitive filename or content pattern."""
    hit, reason = is_sensitive_path(rel_path)
    if hit:
        return f"sensitive path ({reason}): {rel_path}"
    full = repo / rel_path
    if not full.is_file():
        return None
    try:
        if full.stat().st_size > _MAX_SECRET_SCAN_BYTES:
            return None
        data = full.read_bytes()
    except OSError:
        return None
    if b"\x00" in data[:1024]:
        return None
    text = data.decode("utf-8", errors="ignore")
    kinds = scan_text_for_secret_alerts(text)
    if kinds:
        return f"secret content pattern ({kinds[0]}) in {rel_path}"
    return None


def _porcelain_paths(repo: Path) -> list[str]:
    r = _git(repo, "status", "--porcelain", "-uall")
    if r.returncode != 0:
        return []
    out: list[str] = []
    for line in r.stdout.splitlines():
        if len(line) < 4:
            continue
        raw = line[3:].strip()
        if " -> " in raw:
            raw = raw.split(" -> ", 1)[1].strip()
        if raw.startswith('"') and raw.endswith('"'):
            raw = raw[1:-1]
        out.append(raw)
    return out


def repo_status(repo: Path | str, *, max_git_blob_mb: float = DEFAULT_MAX_GIT_BLOB_MB) -> dict:
    """Inspect one workspace repo's Git health, dirty files, oversized blobs, and secret hits."""
    p = Path(repo)
    if not (p / ".git").exists():
        return {"path": str(p), "is_git": False, "dirty": [], "oversized": [], "secrets": []}
    branch_r = _git(p, "rev-parse", "--abbrev-ref", "HEAD")
    branch = branch_r.stdout.strip() if branch_r.returncode == 0 else "unknown"
    dirty = _porcelain_paths(p)
    max_bytes = int(max_git_blob_mb * 1024 * 1024)
    oversized: list[dict] = []
    secrets: list[str] = []
    # E310 parity: hard-fail on tracked, staged, or unignored `.env`/sensitive-dictionary files.
    dirty_sec_paths: set[str] = set()
    for rel in dirty:
        full = p / rel
        if full.is_file():
            try:
                sz = full.stat().st_size
            except OSError:
                sz = 0
            if sz > max_bytes:
                oversized.append({"path": rel, "bytes": sz, "mb": round(sz / (1024 * 1024), 2)})
        hit = scan_path_for_secrets(p, rel)
        if hit:
            secrets.append(hit)
            dirty_sec_paths.add(rel)
    for item in scan_repo_sensitive_files(p):
        msg = f"E310 {item['status']} sensitive file ({item['reason']}): {item['path']}"
        if item["path"] in dirty_sec_paths:
            secrets = [msg if s.endswith(f": {item['path']}") else s for s in secrets]
        else:
            secrets.append(msg)
    return {
        "path": str(p),
        "is_git": True,
        "branch": branch,
        "dirty": dirty,
        "oversized": oversized,
        "secrets": secrets,
    }


def sync_repo(repo: Path | str, *, message: str = "chore: workspace sync",
              max_git_blob_mb: float = DEFAULT_MAX_GIT_BLOB_MB,
              dry_run: bool = True, push: bool = False) -> dict:
    """Safely commit (and optionally push) one workspace repo with secret and blob-size gates."""
    st = repo_status(repo, max_git_blob_mb=max_git_blob_mb)
    if not st["is_git"]:
        return {**st, "status": "not_git"}
    if st["secrets"]:
        return {**st, "status": "blocked_secret"}
    if st["oversized"]:
        return {**st, "status": "blocked_oversized"}
    if not st["dirty"]:
        return {**st, "status": "clean"}
    if dry_run:
        return {**st, "status": "would_commit", "would_stage": list(st["dirty"])}

    p = Path(repo)
    add_r = _git(p, "add", "-A")
    if add_r.returncode != 0:
        return {**st, "status": "error", "error": add_r.stderr.strip()}
    commit_r = _git(
        p,
        "-c", "user.name=holon",
        "-c", "user.email=holon@localhost",
        "commit", "-q", "-m", message,
    )
    if commit_r.returncode != 0:
        return {**st, "status": "error", "error": commit_r.stderr.strip()}
    sha = _git(p, "rev-parse", "--short", "HEAD").stdout.strip()
    result = {**st, "status": "committed", "sha": sha}
    if push:
        pr = _git(p, "push", timeout=60)
        result["pushed"] = pr.returncode == 0
        if pr.returncode != 0:
            result["push_error"] = pr.stderr.strip()
    return result


def sync_all(home: Path | str, *, message: str = "chore: workspace sync",
             max_git_blob_mb: float = DEFAULT_MAX_GIT_BLOB_MB,
             dry_run: bool = True, push: bool = False, force: bool = False) -> dict:
    """Sync all repos in a multi-repo workspace (`holding`, `ventures/*`, `services/*`, `plugins/*`)."""
    paths = TopologyPaths(Path(home))
    if paths.mode != "multi_repo" and not force:
        return {
            "mode": paths.mode,
            "status": "skipped_legacy_layout",
            "repos": {},
        }
    results: dict[str, dict] = {}
    for ns, repo in paths.all_repos().items():
        results[ns] = sync_repo(
            repo,
            message=message,
            max_git_blob_mb=max_git_blob_mb,
            dry_run=dry_run,
            push=push,
        )
    blocked = [ns for ns, r in results.items() if r["status"].startswith("blocked_")]
    return {
        "mode": paths.mode,
        "dry_run": dry_run,
        "status": "blocked" if blocked else "ok",
        "blocked": blocked,
        "repos": results,
    }


def checkpoint_shards(home: Path | str, *, keep: int = DEFAULT_BACKUP_KEEP,
                      min_free_pct: float = DEFAULT_MIN_FREE_DISK_PCT,
                      dry_run: bool = True, force: bool = False) -> dict:
    """Online SQLite `.backup()` checkpoint of sharded DBs with disk-space gate & retention."""
    paths = TopologyPaths(Path(home))
    if paths.mode != "multi_repo" and not force:
        return {
            "mode": paths.mode,
            "status": "skipped_legacy_layout",
            "shards": [],
        }
    free_pct = round(_disk_free_pct(paths.home), 2)
    router = ShardRouter(paths.home)
    shards = router.existing_shards()
    rel_shards = [str(p.relative_to(paths.home)) for p in shards]

    if free_pct < min_free_pct:
        return {
            "mode": paths.mode,
            "status": "blocked_low_disk",
            "free_pct": free_pct,
            "min_free_pct": min_free_pct,
            "shards": rel_shards,
        }
    if dry_run:
        return {
            "mode": paths.mode,
            "status": "would_backup",
            "dry_run": True,
            "free_pct": free_pct,
            "keep": keep,
            "shards": rel_shards,
        }

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest_root = paths.backups_dir / stamp
    dest_root.mkdir(parents=True, exist_ok=True)
    backed_up: list[dict] = []

    for src in shards:
        rel = src.relative_to(paths.db_dir)
        dst = dest_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        src_conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=30.0)
        dst_conn = sqlite3.connect(dst, timeout=30.0)
        try:
            src_conn.backup(dst_conn)
            dst_conn.execute("PRAGMA synchronous=FULL")
        finally:
            dst_conn.close()
            src_conn.close()
        backed_up.append({"shard": str(rel), "bytes": dst.stat().st_size})

    manifest = {
        "stamp": stamp,
        "free_pct": free_pct,
        "shards": backed_up,
    }
    (dest_root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    pruned: list[str] = []
    if keep >= 1 and paths.backups_dir.is_dir():
        existing = sorted(
            (d for d in paths.backups_dir.iterdir() if d.is_dir()),
            key=lambda d: d.name,
        )
        while len(existing) > keep:
            victim = existing.pop(0)
            shutil.rmtree(victim)
            pruned.append(victim.name)

    return {
        "mode": paths.mode,
        "status": "ok",
        "dry_run": False,
        "stamp": stamp,
        "backup_dir": str(dest_root),
        "free_pct": free_pct,
        "shards": backed_up,
        "pruned": pruned,
    }
