"""Manifest-Enforced Autonomous Directory Janitor (`holon.planes.platform.janitor`).

Layer: L3 (`holon.planes.platform.janitor`, stdlib-only + L0 `holon.core.topology`).

Strictly dry-run by default. Never executes `rm -rf`, never moves protected manifest/governance
files, never touches `.git/`, never moves secrets (`SECRET_IN_REPO` is alert-only), and blocks
moves for any file referenced elsewhere in the same repo. Every applied move is quarantined
reversibly with SHA-256 logging in `janitor_moves.jsonl` for lossless rollback.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from holon.core.topology import (
    HEAVY_MEDIA_EXTS,
    REPO_SUBDIRS,
    SECRET_CONTENT_RE,
    SECRET_FILENAME_RE,
    TopologyPaths,
)

# Categories emitted by `scan_workspace`.
CAT_STRAY_TMP_OR_BAK = "STRAY_TMP_OR_BAK"
CAT_MISPLACED_DOC = "MISPLACED_DOC"
CAT_OVERSIZED_MEDIA = "OVERSIZED_TRACKED_MEDIA"
CAT_STRAY_PROCESS = "STRAY_PROCESS_ARTIFACT"
CAT_EMPTY_DIR = "EMPTY_DIR"
CAT_BROKEN_SYMLINK = "BROKEN_SYMLINK"
CAT_SECRET_IN_REPO = "SECRET_IN_REPO"

PROTECTED_FILENAMES: frozenset[str] = frozenset({
    "external_actions.contract.toml",
    "genome.toml",
    "venture.toml",
    "service.toml",
    "holding.toml",
    "holon.plugin.toml",
    "roster.toml",
    "shared_registry.toml",
    "AGENTS.md",
})


def _protected_filenames() -> frozenset[str]:
    """Protect core manifests plus every adapter-declared instruction file (Law 2 agnostic)."""
    try:
        from holon.planes.platform.harnesses import secondary_instruction_files
        extra = secondary_instruction_files()
        return PROTECTED_FILENAMES | frozenset(extra) if extra else PROTECTED_FILENAMES
    except Exception:
        return PROTECTED_FILENAMES

PROTECTED_TOP_DIRS: frozenset[str] = frozenset({
    ".git",
    "objectives",
    "adrs",
    "guards",
})

_DOC_ALLOWED_DIRS: frozenset[str] = frozenset({
    "docs",
    "var",
    "objectives",
    "adrs",
    "guards",
    "processes",
    "kb",
    "skills",
    "roster",
    "board",
    "goal-pipeline",
})

_STRAY_TMP_RE = re.compile(
    r"(?:\.tmp(?:[.-].*)?|\.bak(?:[.-].*)?|\.swp$|\.swo$|^\.pre-|\.corrupt-(?:.*)?$)",
    re.IGNORECASE,
)
_MISPLACED_DOC_RE = re.compile(
    r"^(?:report.*\.md|STATUS.*\.md|TODO.*\.md|.*-PLAN\.md|classify-.*\.md|audit-.*\.md)$",
    re.IGNORECASE,
)
_MEDIA_OR_DB_EXTS: frozenset[str] = HEAVY_MEDIA_EXTS | frozenset({
    ".sqlite3", ".sqlite-wal", ".sqlite-shm", ".db-wal", ".db-shm",
})
_TEXT_SCAN_EXTS: frozenset[str] = frozenset({
    ".py", ".toml", ".yaml", ".yml", ".json", ".md", ".sh", ".cfg", ".ini", ".txt",
})
_MAX_SECRET_SCAN_BYTES = 262_144  # 256 KiB
_MAX_REF_SCAN_BYTES = 524_288     # 512 KiB
_CANONICAL_EMPTY_KEEP: frozenset[str] = frozenset(REPO_SUBDIRS) | frozenset({
    "docs", "board", "board/packs", "var/media", "var/reports",
})


@dataclass(frozen=True)
class JanitorFinding:
    """One deterministic layout-drift item discovered by `scan_workspace`."""

    category: str
    repo: str
    rel_path: str
    abs_path: str
    suggested_dest: str
    size_bytes: int
    reason: str
    auto_movable: bool
    blocked_referenced: bool = False
    is_dir: bool = False
    is_symlink: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class JanitorPlan:
    """Complete read-only scan output ready for reporting or `apply_janitor_plan`."""

    home: str
    repos_scanned: list[str]
    max_git_blob_mb: float
    findings: list[JanitorFinding] = field(default_factory=list)

    @property
    def movable_count(self) -> int:
        return sum(1 for f in self.findings if f.auto_movable)

    @property
    def secret_count(self) -> int:
        return sum(1 for f in self.findings if f.category == CAT_SECRET_IN_REPO)

    def counts_by_category(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for f in self.findings:
            out[f.category] = out.get(f.category, 0) + 1
        return dict(sorted(out.items()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "home": self.home,
            "repos_scanned": self.repos_scanned,
            "max_git_blob_mb": self.max_git_blob_mb,
            "summary": {
                "total": len(self.findings),
                "auto_movable": self.movable_count,
                "blocked_referenced": sum(1 for f in self.findings if f.blocked_referenced),
                "secrets_alert_only": self.secret_count,
                "by_category": self.counts_by_category(),
            },
            "findings": [f.to_dict() for f in self.findings],
        }


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _quarantine_root(home: Path) -> Path:
    return TopologyPaths(home).var / "quarantine" / "janitor"


def _moves_log_path(home: Path) -> Path:
    return _quarantine_root(home) / "janitor_moves.jsonl"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _is_protected(rel_parts: tuple[str, ...]) -> bool:
    if not rel_parts:
        return True
    if rel_parts[0] in PROTECTED_TOP_DIRS:
        return True
    if rel_parts[-1] in _protected_filenames() and len(rel_parts) == 1:
        return True
    if rel_parts[-1] == "external_actions.contract.toml":
        return True
    return False


def _repo_slug(ns: str) -> str:
    return ns.split(":", 1)[1] if ":" in ns else ns


def _safe_ns_dir(ns: str) -> str:
    return ns.replace(":", "__")


def _looks_like_secret(rel_posix: str, path: Path) -> tuple[bool, str]:
    if SECRET_FILENAME_RE.search(rel_posix):
        return True, "secret filename pattern"
    try:
        st = path.stat()
        if st.st_size > _MAX_SECRET_SCAN_BYTES:
            return False, ""
        if path.suffix.lower() not in _TEXT_SCAN_EXTS and path.suffix != "":
            return False, ""
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False, ""
    if SECRET_CONTENT_RE.search(text):
        return True, "secret content pattern"
    return False, ""


def _collect_repo_text_corpus(repo_root: Path) -> list[tuple[str, str]]:
    """Load small text files once per repo for fast reference-safety checks."""
    corpus: list[tuple[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = [d for d in sorted(dirnames) if d not in (".git", "var", "__pycache__", ".genome")]
        for fn in sorted(filenames):
            fp = Path(dirpath) / fn
            if fp.is_symlink() or fp.suffix.lower() not in _TEXT_SCAN_EXTS:
                continue
            try:
                if fp.stat().st_size > _MAX_REF_SCAN_BYTES:
                    continue
                rel = fp.relative_to(repo_root).as_posix()
                corpus.append((rel, fp.read_text(encoding="utf-8", errors="ignore")))
            except OSError:
                continue
    return corpus


def _is_referenced(rel_posix: str, name: str, corpus: list[tuple[str, str]]) -> bool:
    if len(name) < 4:
        return False
    for src_rel, content in corpus:
        if src_rel == rel_posix:
            continue
        if rel_posix in content or name in content:
            return True
    return False


def _scan_one_repo(
    home: Path,
    ns: str,
    repo_root: Path,
    *,
    max_git_blob_bytes: int,
) -> list[JanitorFinding]:
    findings: list[JanitorFinding] = []
    corpus = _collect_repo_text_corpus(repo_root)
    slug = _repo_slug(ns)
    ns_dir = _safe_ns_dir(ns)
    secret_rels: set[str] = set()

    # Track directories bottom-up for empty dir detection.
    for dirpath, dirnames, filenames in os.walk(repo_root, topdown=True, followlinks=False):
        dp = Path(dirpath)
        rel_dir = dp.relative_to(repo_root)
        # Skip .git and var completely (var holds legal runtime state/media/quarantine).
        dirnames[:] = [d for d in sorted(dirnames) if d not in (".git", "__pycache__")]
        if rel_dir.parts and rel_dir.parts[0] == "var":
            dirnames[:] = []
            continue

        # Check symlink directories (broken symlinks).
        for dn in list(dirnames):
            cand = dp / dn
            if cand.is_symlink() and not cand.exists():
                rel_p = cand.relative_to(repo_root)
                findings.append(JanitorFinding(
                    category=CAT_BROKEN_SYMLINK,
                    repo=ns,
                    rel_path=rel_p.as_posix(),
                    abs_path=str(cand),
                    suggested_dest=f"var/quarantine/janitor/<batch>/{ns_dir}/{rel_p.as_posix()}",
                    size_bytes=0,
                    reason="broken symlink",
                    auto_movable=not _is_protected(rel_p.parts),
                    is_symlink=True,
                ))
                dirnames.remove(dn)

        # Check files & file symlinks.
        for fn in sorted(filenames):
            fp = dp / fn
            rel_p = fp.relative_to(repo_root)
            rel_posix = rel_p.as_posix()
            parts = rel_p.parts

            if fp.is_symlink() and not fp.exists():
                findings.append(JanitorFinding(
                    category=CAT_BROKEN_SYMLINK,
                    repo=ns,
                    rel_path=rel_posix,
                    abs_path=str(fp),
                    suggested_dest=f"var/quarantine/janitor/<batch>/{ns_dir}/{rel_posix}",
                    size_bytes=0,
                    reason="broken symlink",
                    auto_movable=not _is_protected(parts),
                    is_symlink=True,
                ))
                continue

            if fp.is_symlink():
                continue

            try:
                size = fp.stat().st_size
            except OSError:
                continue

            # 6. SECRET_IN_REPO — alert only, never move!
            is_secret, sec_reason = _looks_like_secret(rel_posix, fp)
            if is_secret:
                secret_rels.add(rel_posix)
                findings.append(JanitorFinding(
                    category=CAT_SECRET_IN_REPO,
                    repo=ns,
                    rel_path=rel_posix,
                    abs_path=str(fp),
                    suggested_dest="ALERT_ONLY (move manually to out-of-repo secret store)",
                    size_bytes=size,
                    reason=sec_reason,
                    auto_movable=False,
                ))
                continue

            if _is_protected(parts):
                continue

            # 1. STRAY_TMP_OR_BAK
            if _STRAY_TMP_RE.search(fn):
                ref = _is_referenced(rel_posix, fn, corpus)
                findings.append(JanitorFinding(
                    category=CAT_STRAY_TMP_OR_BAK,
                    repo=ns,
                    rel_path=rel_posix,
                    abs_path=str(fp),
                    suggested_dest=f"var/quarantine/janitor/<batch>/{ns_dir}/{rel_posix}",
                    size_bytes=size,
                    reason="stray temp/backup/corrupt file outside var/",
                    auto_movable=not ref,
                    blocked_referenced=ref,
                ))
                continue

            # 3. OVERSIZED_TRACKED_MEDIA
            if fp.suffix.lower() in _MEDIA_OR_DB_EXTS or size > max_git_blob_bytes:
                ref = _is_referenced(rel_posix, fn, corpus)
                why = (
                    f"heavy media/DB extension ({fp.suffix.lower()})"
                    if fp.suffix.lower() in _MEDIA_OR_DB_EXTS
                    else f"exceeds max_git_blob_mb ({size / (1024 * 1024):.2f} MB)"
                )
                findings.append(JanitorFinding(
                    category=CAT_OVERSIZED_MEDIA,
                    repo=ns,
                    rel_path=rel_posix,
                    abs_path=str(fp),
                    suggested_dest=f"var/media/{slug}/{rel_posix}",
                    size_bytes=size,
                    reason=why,
                    auto_movable=not ref,
                    blocked_referenced=ref,
                ))
                continue

            # 2. MISPLACED_DOC (loose report/status/plan/audit docs outside canonical doc dirs)
            top_dir = parts[0] if len(parts) > 1 else ""
            if top_dir not in _DOC_ALLOWED_DIRS and _MISPLACED_DOC_RE.match(fn):
                ref = _is_referenced(rel_posix, fn, corpus)
                findings.append(JanitorFinding(
                    category=CAT_MISPLACED_DOC,
                    repo=ns,
                    rel_path=rel_posix,
                    abs_path=str(fp),
                    suggested_dest=f"var/reports/{rel_posix}",
                    size_bytes=size,
                    reason="loose report/status/plan document outside docs/ or var/reports/",
                    auto_movable=not ref,
                    blocked_referenced=ref,
                ))
                continue

            # 4. STRAY_PROCESS_ARTIFACT (stray log/out files directly under processes/)
            if parts[0] == "processes" and fp.suffix.lower() in (".log", ".out", ".err", ".pid"):
                ref = _is_referenced(rel_posix, fn, corpus)
                findings.append(JanitorFinding(
                    category=CAT_STRAY_PROCESS,
                    repo=ns,
                    rel_path=rel_posix,
                    abs_path=str(fp),
                    suggested_dest=f"var/quarantine/janitor/<batch>/{ns_dir}/{rel_posix}",
                    size_bytes=size,
                    reason="process log/scratch artifact inside processes/",
                    auto_movable=not ref,
                    blocked_referenced=ref,
                ))

    # 4b. Unregistered/empty scratch subdirs inside `processes/`.
    procs_dir = repo_root / "processes"
    if procs_dir.is_dir():
        for child in sorted(procs_dir.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            entries = list(child.iterdir())
            has_spec = any(e.is_file() and e.suffix.lower() in (".md", ".toml", ".yaml", ".yml", ".py") for e in entries)
            if not has_spec and entries:
                rel_p = child.relative_to(repo_root)
                rel_posix = rel_p.as_posix()
                ref = _is_referenced(rel_posix, child.name, corpus)
                findings.append(JanitorFinding(
                    category=CAT_STRAY_PROCESS,
                    repo=ns,
                    rel_path=rel_posix,
                    abs_path=str(child),
                    suggested_dest=f"var/quarantine/janitor/<batch>/{ns_dir}/{rel_posix}",
                    size_bytes=0,
                    reason="process directory lacks descriptor (.md/.toml/.yaml/.py)",
                    auto_movable=not ref and not any(sr.startswith(rel_posix + "/") for sr in secret_rels),
                    blocked_referenced=ref,
                    is_dir=True,
                ))

    # 5. EMPTY_DIR (bottom-up, excluding protected & canonical empty layout dirs).
    for dirpath, dirnames, filenames in os.walk(repo_root, topdown=False, followlinks=False):
        dp = Path(dirpath)
        if dp == repo_root:
            continue
        rel_p = dp.relative_to(repo_root)
        rel_posix = rel_p.as_posix()
        if rel_p.parts[0] in (".git", "var") or _is_protected(rel_p.parts):
            continue
        if rel_posix in _CANONICAL_EMPTY_KEEP:
            continue
        try:
            if not any(dp.iterdir()):
                findings.append(JanitorFinding(
                    category=CAT_EMPTY_DIR,
                    repo=ns,
                    rel_path=rel_posix,
                    abs_path=str(dp),
                    suggested_dest=f"var/quarantine/janitor/<batch>/{ns_dir}/{rel_posix}",
                    size_bytes=0,
                    reason="empty non-canonical directory",
                    auto_movable=True,
                    is_dir=True,
                ))
        except OSError:
            continue

    return findings


def scan_workspace(
    home: Path | str,
    *,
    max_git_blob_mb: float = 5.0,
    repo_filter: str | None = None,
) -> JanitorPlan:
    """Scan `holding/`, `ventures/*`, `services/*`, and `plugins/*` strictly read-only."""
    root = Path(home)
    tp = TopologyPaths(root)
    repos = tp.all_repos()
    if repo_filter:
        rf = repo_filter.strip()
        repos = {
            ns: p for ns, p in repos.items()
            if ns == rf or ns.endswith(f":{rf}")
        }
    max_bytes = int(max_git_blob_mb * 1024 * 1024)
    findings: list[JanitorFinding] = []
    for ns, repo_root in sorted(repos.items()):
        findings.extend(_scan_one_repo(root, ns, repo_root, max_git_blob_bytes=max_bytes))
    return JanitorPlan(
        home=str(root),
        repos_scanned=sorted(repos.keys()),
        max_git_blob_mb=max_git_blob_mb,
        findings=findings,
    )


def _unique_dest(dest: Path) -> Path:
    if not dest.exists() and not dest.is_symlink():
        return dest
    seq = 2
    while True:
        cand = dest.with_name(f"{dest.stem}.{seq}{dest.suffix}")
        if not cand.exists() and not cand.is_symlink():
            return cand
        seq += 1


def apply_janitor_plan(
    home: Path | str,
    plan: JanitorPlan,
    *,
    batch_id: str | None = None,
) -> dict[str, Any]:
    """Quarantine all `auto_movable` findings reversibly with SHA-256 move journal."""
    root = Path(home)
    tp = TopologyPaths(root)
    bid = batch_id or datetime.now(timezone.utc).strftime("JB-%Y%m%dT%H%M%SZ")
    qroot = _quarantine_root(root)
    log_path = _moves_log_path(root)
    moved: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for f in plan.findings:
        if not f.auto_movable or f.category == CAT_SECRET_IN_REPO or f.blocked_referenced:
            skipped.append({"repo": f.repo, "rel_path": f.rel_path, "category": f.category, "reason": f.reason})
            continue
        src = Path(f.abs_path)
        if not src.exists() and not src.is_symlink():
            continue
        if f.category == CAT_OVERSIZED_MEDIA:
            dst = tp.media(_repo_slug(f.repo)) / f.rel_path
        else:
            dst = qroot / bid / _safe_ns_dir(f.repo) / f.rel_path
        dst = _unique_dest(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)

        sha256 = ""
        link_target = ""
        if f.is_symlink or src.is_symlink():
            link_target = os.readlink(src)
            os.symlink(link_target, dst)
            src.unlink()
        elif f.is_dir or src.is_dir():
            shutil.move(str(src), str(dst))
        else:
            sha256 = _sha256_file(src)
            shutil.move(str(src), str(dst))

        entry = {
            "batch_id": bid,
            "timestamp": _iso_now(),
            "category": f.category,
            "repo": f.repo,
            "rel_path": f.rel_path,
            "src": str(src),
            "dst": str(dst),
            "sha256": sha256,
            "size_bytes": f.size_bytes,
            "is_dir": bool(f.is_dir),
            "is_symlink": bool(f.is_symlink),
            "link_target": link_target,
        }
        moved.append(entry)

    if moved:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            for entry in moved:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")

    return {
        "batch_id": bid,
        "moved_count": len(moved),
        "skipped_count": len(skipped),
        "moves": moved,
        "skipped": skipped,
        "log_path": str(log_path),
    }


def rollback_janitor_batch(home: Path | str, batch_id: str) -> dict[str, Any]:
    """Restore every item quarantined under `batch_id`, verifying SHA-256 for regular files."""
    root = Path(home)
    log_path = _moves_log_path(root)
    if not log_path.is_file():
        raise FileNotFoundError(f"janitor move log not found: {log_path}")

    entries: list[dict[str, Any]] = []
    for raw in log_path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        rec = json.loads(raw)
        if rec.get("batch_id") == batch_id:
            entries.append(rec)
    if not entries:
        raise KeyError(f"no janitor moves recorded for batch {batch_id!r}")

    restored: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for rec in reversed(entries):
        src = Path(rec["src"])
        dst = Path(rec["dst"])
        try:
            src.parent.mkdir(parents=True, exist_ok=True)
            if rec.get("is_symlink"):
                if src.exists() or src.is_symlink():
                    src.unlink()
                os.symlink(rec.get("link_target", ""), src)
                if dst.is_symlink():
                    dst.unlink()
            elif rec.get("is_dir"):
                if not dst.exists():
                    raise FileNotFoundError(f"quarantined dir missing: {dst}")
                shutil.move(str(dst), str(src))
            else:
                if not dst.is_file():
                    raise FileNotFoundError(f"quarantined file missing: {dst}")
                actual = _sha256_file(dst)
                expected = rec.get("sha256", "")
                if expected and actual != expected:
                    raise ValueError(f"sha256 mismatch for {dst}: expected {expected}, got {actual}")
                shutil.move(str(dst), str(src))
                post_sha = _sha256_file(src)
                if expected and post_sha != expected:
                    raise ValueError(f"post-restore sha256 mismatch for {src}")
            restored.append({"src": str(src), "dst": str(dst), "sha256": rec.get("sha256", "")})
        except Exception as exc:
            errors.append({"src": str(src), "dst": str(dst), "error": str(exc)})

    return {
        "batch_id": batch_id,
        "restored_count": len(restored),
        "error_count": len(errors),
        "restored": restored,
        "errors": errors,
        "ok": len(errors) == 0,
    }


__all__ = [
    "CAT_BROKEN_SYMLINK",
    "CAT_EMPTY_DIR",
    "CAT_MISPLACED_DOC",
    "CAT_OVERSIZED_MEDIA",
    "CAT_SECRET_IN_REPO",
    "CAT_STRAY_PROCESS",
    "CAT_STRAY_TMP_OR_BAK",
    "PROTECTED_FILENAMES",
    "PROTECTED_TOP_DIRS",
    "JanitorFinding",
    "JanitorPlan",
    "apply_janitor_plan",
    "rollback_janitor_batch",
    "scan_workspace",
]
