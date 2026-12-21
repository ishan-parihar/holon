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
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from holon.capabilities import kb as _kb
from holon.core.secrets import is_sensitive_path, scan_text_for_secret_alerts
from holon.core.topology import HEAVY_MEDIA_EXTS, REPO_SUBDIRS, TopologyPaths
from holon.planes.platform.layout_manifest import load_layout_manifest, rule_for_path

# Categories emitted by `scan_workspace`.
CAT_STRAY_TMP_OR_BAK = "STRAY_TMP_OR_BAK"
CAT_MISPLACED_DOC = "MISPLACED_DOC"
CAT_OVERSIZED_MEDIA = "OVERSIZED_TRACKED_MEDIA"
CAT_TRACKED_DB = "TRACKED_DB"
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


_PROTECTED_FILENAMES_CACHE: frozenset[str] | None = None


def _protected_filenames() -> frozenset[str]:
    """Protect core manifests plus every adapter-declared instruction file (Law 2 agnostic).

    Memoized: `secondary_instruction_files` re-parses every `adapters/*/driver.toml`
    on each call, and `_is_protected` runs once per walked path — measured live
    (Phase 14 red-team) at ~48s of a 66s `janitor scan` because the same ~9 TOML
    files were parsed 20,187 times. The adapter set is part of the installed
    distribution and cannot change inside a process, so one computation per
    process is exact, not approximate. `scan_workspace` resets the memo so a
    fresh scan always re-reads the tree once.
    """
    global _PROTECTED_FILENAMES_CACHE
    if _PROTECTED_FILENAMES_CACHE is None:
        try:
            from holon.planes.platform.harnesses import secondary_instruction_files
            extra = secondary_instruction_files()
            _PROTECTED_FILENAMES_CACHE = (
                PROTECTED_FILENAMES | frozenset(extra) if extra else PROTECTED_FILENAMES
            )
        except Exception:
            _PROTECTED_FILENAMES_CACHE = PROTECTED_FILENAMES
    return _PROTECTED_FILENAMES_CACHE

PROTECTED_TOP_DIRS: frozenset[str] = frozenset({
    ".git",
    "objectives",
    "adrs",
    "guards",
})

# ── Safe-tier auto-quarantine (opt-in via `[janitor] safe_auto_quarantine`) ──
#
# `auto_apply` stays False for every structural/referenced move. The safe tier
# is a strictly narrower sub-tier: only unambiguous, zero-reference, *untracked*
# ephemera or oversized debris, hard-refusing protected/governance paths,
# referenced files, and anything secret-flagged. Every move lands in reversible
# `var/quarantine/janitor/<batch>/` with a SHA-256 journal entry.

_SAFE_AUTO_FILE_CATEGORIES: frozenset[str] = frozenset({
    CAT_STRAY_TMP_OR_BAK,
    CAT_STRAY_PROCESS,
    CAT_BROKEN_SYMLINK,
})
_SAFE_AUTO_DENY_PARTS: frozenset[str] = frozenset({
    ".git", "objectives", "adrs", "guards", "var",
})
_SAFE_AUTO_DENY_NAMES: frozenset[str] = frozenset({
    "checks.toml",
    "holon.toml",
    "genome.toml",
    "layout.toml",
    "external_actions.contract.toml",
    "venture.toml",
    "service.toml",
    "holding.toml",
    "holon.plugin.toml",
    "roster.toml",
    "shared_registry.toml",
    "AGENTS.md",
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
_DB_EXTS: frozenset[str] = frozenset({
    ".db", ".sqlite", ".sqlite3", ".sqlite-wal", ".sqlite-shm", ".db-wal", ".db-shm",
})
_MEDIA_EXTS: frozenset[str] = HEAVY_MEDIA_EXTS - _DB_EXTS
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


# ── assigned_secret false-positive filter ────────────────────────────────────
#
# Measured live 2026-12-21: 18 of 26 `SECRET_IN_REPO` findings were `assigned_secret`
# hits on lines that cannot hold a credential — comment prose, a bare env-var name
# with no assigned value, or a `*_cache.json` local path string. The specific token
# shapes (github_token, private_key, …) still alert on the FULL text; only the
# generic `assigned_secret` fallback is re-scanned on the filtered text, so a real
# `api_key = "…"` in a comment still fires while the three noise shapes go silent.

_SECRET_FP_COMMENT_RE = re.compile(r"^\s*(?:#|//|/\*|\*|<!--)")
_SECRET_FP_BARE_ENV_RE = re.compile(
    r"(?i)^\s*(?:export\s+)?(?:"
    r"os\.environ(?:\.get)?\s*[\[(][^\])]*[\])]"
    r"|\$\{?[A-Za-z_]\w*\}?"
    r"|env\.[A-Za-z_]\w*"
    r"|process\.env\.[A-Za-z_]\w*"
    r"|[A-Za-z_][A-Za-z0-9_.\-]*"
    r")\s*$")
_SECRET_FP_CACHE_PATH_RE = re.compile(
    r"(?i)[:=]\s*['\"]?[^\s'\"]*_[Cc]ache\.(?:json|db|sqlite3?|txt|log)['\"]?\s*$")


def _secret_fp_line(line: str) -> bool:
    """True when a line cannot carry an assigned secret (comment / bare name / cache path)."""
    if _SECRET_FP_COMMENT_RE.match(line):
        return True
    if _SECRET_FP_CACHE_PATH_RE.search(line):
        return True
    stripped = line.strip()
    # A bare env-var NAME reference — `API_KEY`, `$API_KEY`, `os.environ["API_KEY"]` —
    # has no `:`/`=` assignment for `assigned_secret` to latch onto anyway; matching
    # it here keeps the filter honest about intent rather than regex accident.
    if "=" not in stripped and ":" not in stripped:
        return _SECRET_FP_BARE_ENV_RE.match(line) is not None
    return False


def _secret_alert_kinds(text: str) -> list[str]:
    """`scan_text_for_secret_alerts` with the `assigned_secret` false positives removed."""
    kinds = scan_text_for_secret_alerts(text)
    if "assigned_secret" not in kinds:
        return kinds
    filtered = "\n".join(ln for ln in text.splitlines() if not _secret_fp_line(ln))
    if "assigned_secret" in scan_text_for_secret_alerts(filtered):
        return kinds
    return [k for k in kinds if k != "assigned_secret"]


def _looks_like_secret(rel_posix: str, path: Path) -> tuple[bool, str]:
    hit, reason = is_sensitive_path(rel_posix)
    if hit:
        return True, f"sensitive path ({reason})"
    try:
        st = path.stat()
        if st.st_size > _MAX_SECRET_SCAN_BYTES:
            return False, ""
        if path.suffix.lower() not in _TEXT_SCAN_EXTS and path.suffix != "":
            return False, ""
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False, ""
    kinds = _secret_alert_kinds(text)
    if kinds:
        return True, f"secret content pattern ({kinds[0]})"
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
    layout_entries, _ = load_layout_manifest(repo_root)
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

            # 3a. TRACKED_DB (honoring layout.toml `allow_small_readonly_db` + `max_db_mb`)
            ext_low = fp.suffix.lower()
            if ext_low in _DB_EXTS:
                rule = rule_for_path(layout_entries, rel_posix)
                if rule is not None and rule.allow_small_readonly_db and size <= int(rule.max_db_mb * 1024 * 1024):
                    continue
                ref = _is_referenced(rel_posix, fn, corpus)
                findings.append(JanitorFinding(
                    category=CAT_TRACKED_DB,
                    repo=ns,
                    rel_path=rel_posix,
                    abs_path=str(fp),
                    suggested_dest=f"var/media/{slug}/{rel_posix}",
                    size_bytes=size,
                    reason=f"tracked database file ({ext_low}); move to var/ or declare allow_small_readonly_db in layout.toml",
                    auto_movable=not ref,
                    blocked_referenced=ref,
                ))
                continue

            # 3b. OVERSIZED_TRACKED_MEDIA (non-DB heavy media or blobs > max_git_blob_mb)
            if ext_low in _MEDIA_EXTS or size > max_git_blob_bytes:
                ref = _is_referenced(rel_posix, fn, corpus)
                why = (
                    f"heavy media extension ({ext_low})"
                    if ext_low in _MEDIA_EXTS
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

    # 5. EMPTY_DIR (bottom-up, excluding protected & canonical/declared empty layout dirs).
    empty_keep = _CANONICAL_EMPTY_KEEP | frozenset({
        "archive", "docs/ephemeral", "docs/plans", "docs/audit", "docs/reports",
        *(e.path for e in layout_entries),
    })
    for dirpath, dirnames, filenames in os.walk(repo_root, topdown=False, followlinks=False):
        dp = Path(dirpath)
        if dp == repo_root:
            continue
        rel_p = dp.relative_to(repo_root)
        rel_posix = rel_p.as_posix()
        if rel_p.parts[0] in (".git", "var") or _is_protected(rel_p.parts):
            continue
        if rel_posix in empty_keep:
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
    global _PROTECTED_FILENAMES_CACHE
    _PROTECTED_FILENAMES_CACHE = None  # fresh read of adapter instruction files per scan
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
        if f.category in (CAT_OVERSIZED_MEDIA, CAT_TRACKED_DB):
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


_GIT_TOPLEVEL_CACHE: dict[str, Path | None] = {}


def _git_worktree_root(repo_root: Path) -> Path | None:
    """repo_root itself iff it is a git work-tree root; else None (fail closed).

    `git -C <dir>` discovers *parent* repositories, so a plain directory inside
    some unrelated checkout would otherwise report "untracked" and fail open.
    """
    key = str(repo_root)
    if key in _GIT_TOPLEVEL_CACHE:
        return _GIT_TOPLEVEL_CACHE[key]
    root: Path | None = None
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=15,
        )
        if proc.returncode == 0:
            top = Path(proc.stdout.strip()).resolve()
            if top == repo_root.resolve():
                root = repo_root
    except (OSError, subprocess.SubprocessError):
        root = None
    _GIT_TOPLEVEL_CACHE[key] = root
    return root


def _git_is_tracked(repo_root: Path, rel_posix: str) -> bool | None:
    """True/False from `git ls-files`; None when git cannot answer (fail closed)."""
    if _git_worktree_root(repo_root) is None:
        return None
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "ls-files", "--error-unmatch", "--", rel_posix],
            capture_output=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode == 0:
        return True
    if proc.returncode == 1:
        return False
    return None


def _safe_auto_is_secret(rel_posix: str, path: Path) -> bool:
    """Secret check for safe-tier candidates — extension-agnostic.

    `_looks_like_secret` only content-scans `_TEXT_SCAN_EXTS`, but ephemera like
    `*.tmp` can hold anything; the safe tier must not auto-move credential bytes
    regardless of suffix. Bounded to `_MAX_SECRET_SCAN_BYTES`.
    """
    hit, _reason = is_sensitive_path(rel_posix)
    if hit:
        return True
    try:
        with path.open("rb") as fh:
            text = fh.read(_MAX_SECRET_SCAN_BYTES).decode("utf-8", errors="ignore")
    except OSError:
        return False
    return bool(_secret_alert_kinds(text))


def _safe_auto_denied(f: JanitorFinding) -> bool:
    parts = Path(f.rel_path).parts
    if not parts:
        return True
    if parts[0] in (".git", "var") or any(p in _SAFE_AUTO_DENY_PARTS for p in parts):
        return True
    if parts[-1] in _SAFE_AUTO_DENY_NAMES:
        return True
    return _is_protected(parts)


def safe_auto_quarantine_candidates(
    home: Path | str,
    plan: JanitorPlan,
) -> list[JanitorFinding]:
    """Filter `plan.findings` down to the opt-in safe auto-quarantine tier.

    A finding qualifies only when ALL hold: `auto_movable`, not
    `blocked_referenced`, not secret-flagged, category is unambiguous ephemera
    (stray tmp/bak, stray process artifact, broken symlink, empty dir) or
    oversized debris beyond `max_git_blob_mb`, not a protected/denied path, and
    the path is *untracked* in its repo's git index (tracked content is never
    auto-moved). Directories qualify only as `EMPTY_DIR`.
    """
    root = Path(home)
    repos = TopologyPaths(root).all_repos()
    max_blob_bytes = int(plan.max_git_blob_mb * 1024 * 1024)
    out: list[JanitorFinding] = []
    for f in plan.findings:
        if not f.auto_movable or f.blocked_referenced or f.category == CAT_SECRET_IN_REPO:
            continue
        cat = f.category
        if cat in _SAFE_AUTO_FILE_CATEGORIES or cat == CAT_EMPTY_DIR:
            pass
        elif cat == CAT_OVERSIZED_MEDIA and not f.is_dir and f.size_bytes > max_blob_bytes:
            pass
        else:
            continue
        if f.is_dir and cat != CAT_EMPTY_DIR:
            continue
        if _safe_auto_denied(f):
            continue
        repo_root = repos.get(f.repo)
        if repo_root is None or _git_is_tracked(repo_root, f.rel_path) is not False:
            continue
        if not (f.is_symlink or f.is_dir):
            if _safe_auto_is_secret(f.rel_path, Path(f.abs_path)):
                continue
        out.append(f)
    return out


def quarantine_safe_tier(
    home: Path | str,
    plan: JanitorPlan,
    *,
    batch_id: str | None = None,
) -> dict[str, Any]:
    """Quarantine ONLY `safe_auto_quarantine_candidates` into `var/quarantine/janitor/`.

    Every destination is the reversible quarantine root (never `var/media/`),
    and every move is SHA-256 journaled for `rollback_janitor_batch`.
    """
    root = Path(home)
    bid = batch_id or datetime.now(timezone.utc).strftime("SJB-%Y%m%dT%H%M%SZ")
    qroot = _quarantine_root(root)
    log_path = _moves_log_path(root)
    candidates = safe_auto_quarantine_candidates(root, plan)
    moved: list[dict[str, Any]] = []
    for f in candidates:
        src = Path(f.abs_path)
        if not src.exists() and not src.is_symlink():
            continue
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

        moved.append({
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
            "safe_tier": True,
        })

    if moved:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            for entry in moved:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")

    return {
        "batch_id": bid,
        "safe_tier": True,
        "candidate_count": len(candidates),
        "moved_count": len(moved),
        "moves": moved,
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


# ── Phase 10B: Layout-Aware Guards, Scoped Tidy, Categorize & Genome Doc Delegation ─────────

_DATED_MD_RE = re.compile(r"^(\d{4}-\d{2})(?:-\d{2})?[-_].+\.md$", re.IGNORECASE)
_FM_HEAD_RE = re.compile(r"^---\r?\n(.*?)\r?\n---", re.DOTALL)
_COVERS_FM_RE = re.compile(r"(?m)^\s*covers\s*:\s*\S")
_TOPIC_FM_RE = re.compile(r"(?m)^\s*(?:topic|doc_class)\s*:\s*['\"]?([A-Za-z0-9_-]+)")


def _has_covers_stamp(path: Path) -> bool:
    """True if a markdown document carries a `covers:` frontmatter stamp (`W401`-governed)."""
    if path.suffix.lower() != ".md" or not path.is_file():
        return False
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:2048]
    except OSError:
        return False
    m = _FM_HEAD_RE.match(head)
    if not m:
        return False
    return bool(_COVERS_FM_RE.search(m.group(1)))


def _contract_protected_paths(repo_root: Path) -> set[str]:
    """Return repo-relative paths pinned by `external_actions.contract.toml` (`entry_sha256` scripts)."""
    import tomllib
    contract_path = repo_root / "external_actions.contract.toml"
    if not contract_path.is_file():
        return set()
    try:
        data = tomllib.loads(contract_path.read_text(encoding="utf-8"))
    except Exception:
        return set()
    protected: set[str] = set()
    for clause in data.get("clauses") or []:
        if not isinstance(clause, dict):
            continue
        for key in ("entry", "entry_path", "script"):
            val = clause.get(key)
            if isinstance(val, str) and val.strip():
                protected.add(val.strip().replace("\\", "/").lstrip("/"))
        for pid in clause.get("allowed_processes") or []:
            if isinstance(pid, str) and pid.strip():
                pdir = repo_root / "processes" / pid.strip()
                if pdir.is_dir():
                    for child in pdir.rglob("*"):
                        if child.is_file():
                            protected.add(child.relative_to(repo_root).as_posix())
    return protected


def _resolve_repo_for_actor(home: Path, repo: str | None) -> tuple[str, Path]:
    tp = TopologyPaths(home)
    repos = tp.all_repos()
    if not repo:
        raise ValueError("--repo is required for scoped janitor operations")
    rf = repo.strip()
    for ns, path in sorted(repos.items()):
        if ns == rf or ns.endswith(f":{rf}"):
            return ns, path
    raise LookupError(f"unknown workspace repo: {repo!r}")


def _check_tidy_scope(
    repo_root: Path,
    actor_altitude: str,
    scope_path: str | None,
) -> str:
    alt = str(actor_altitude or "").strip().lower()
    if alt not in ("emp", "hod", "ceo", "chair"):
        raise PermissionError(f"invalid actor altitude for janitor tidy: {actor_altitude!r}")
    norm_scope = ""
    if scope_path:
        raw = str(scope_path).strip().replace("\\", "/")
        if raw.startswith("/") or ".." in raw.split("/"):
            raise PermissionError(f"invalid scope path: {scope_path!r}")
        while raw.startswith("./"):
            raw = raw[2:]
        norm_scope = raw.strip("/")
    if alt == "emp":
        parts = norm_scope.split("/") if norm_scope else []
        if len(parts) < 2 or parts[0] != "processes":
            raise PermissionError(
                "emp may only run `janitor tidy` inside `processes/<owned_process>`"
            )
    # Ensure resolved scope stays strictly inside repo_root.
    if norm_scope:
        resolved = (repo_root / norm_scope).resolve()
        try:
            resolved.relative_to(repo_root.resolve())
        except ValueError as exc:
            raise PermissionError(f"scope escapes repository root: {scope_path!r}") from exc
    return norm_scope


def tidy_scoped(
    home: Path | str,
    *,
    repo: str,
    actor_altitude: str,
    scope_path: str | None = None,
    max_git_blob_mb: float = 5.0,
    apply_changes: bool = False,
    batch_id: str | None = None,
) -> dict[str, Any]:
    """Role-scoped cleanup protecting manifests, `covers:`-stamped docs, `EA-*` entries & secrets."""
    root = Path(home)
    ns, repo_root = _resolve_repo_for_actor(root, repo)
    norm_scope = _check_tidy_scope(repo_root, actor_altitude, scope_path)
    contract_paths = _contract_protected_paths(repo_root)
    entries, _ = load_layout_manifest(repo_root)
    declared_dirs = {e.path for e in entries}

    plan = scan_workspace(root, max_git_blob_mb=max_git_blob_mb, repo_filter=ns)
    scoped_findings: list[JanitorFinding] = []
    for f in plan.findings:
        if norm_scope and not (f.rel_path == norm_scope or f.rel_path.startswith(norm_scope + "/")):
            continue
        fp = Path(f.abs_path)
        if f.rel_path in contract_paths:
            scoped_findings.append(JanitorFinding(**{
                **f.to_dict(),
                "auto_movable": False,
                "reason": f"{f.reason} [protected: external_actions.contract.toml]",
            }))
            continue
        if _has_covers_stamp(fp):
            scoped_findings.append(JanitorFinding(**{
                **f.to_dict(),
                "auto_movable": False,
                "reason": f"{f.reason} [protected: covers-stamped doc]",
            }))
            continue
        if f.category == CAT_EMPTY_DIR and f.rel_path in declared_dirs:
            continue
        scoped_findings.append(f)

    filtered_plan = JanitorPlan(
        home=str(root),
        repos_scanned=[ns],
        max_git_blob_mb=max_git_blob_mb,
        findings=scoped_findings,
    )
    if not apply_changes:
        out = filtered_plan.to_dict()
        out["dry_run"] = True
        out["scope_path"] = norm_scope or "."
        out["actor_altitude"] = actor_altitude
        return out
    res = apply_janitor_plan(root, filtered_plan, batch_id=batch_id)
    res["dry_run"] = False
    res["scope_path"] = norm_scope or "."
    res["actor_altitude"] = actor_altitude
    return res


def _categorize_bucket(fp: Path) -> str:
    m = _DATED_MD_RE.match(fp.name)
    if m:
        return m.group(1)
    try:
        head = fp.read_text(encoding="utf-8", errors="ignore")[:2048]
    except OSError:
        return "general"
    fm = _FM_HEAD_RE.match(head)
    if fm:
        tm = _TOPIC_FM_RE.search(fm.group(1))
        if tm:
            return tm.group(1).lower()
    return "general"


def _write_dir_index(target_dir: Path, rel_dir: str) -> Path:
    idx = target_dir / "INDEX.md"
    lines = [f"# Index — `{rel_dir}`", ""]
    subdirs = sorted(p for p in target_dir.iterdir() if p.is_dir() and not p.name.startswith("."))
    for sd in subdirs:
        files = sorted(f.name for f in sd.iterdir() if f.is_file() and f.name != "INDEX.md")
        lines.append(f"## `{sd.name}/` ({len(files)})")
        for fn in files:
            lines.append(f"- [{fn}]({sd.name}/{fn})")
        lines.append("")
    top_files = sorted(f.name for f in target_dir.iterdir() if f.is_file() and f.name != "INDEX.md")
    if top_files:
        lines.append(f"## Uncategorized ({len(top_files)})")
        for fn in top_files:
            lines.append(f"- [{fn}]({fn})")
        lines.append("")
    idx.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return idx


def categorize_dir(
    home: Path | str,
    *,
    repo: str,
    target_dir: str,
    max_flat_files: int = 12,
    apply_changes: bool = False,
    batch_id: str | None = None,
) -> dict[str, Any]:
    """Categorize flat markdown directories into `YYYY-MM/` or topic buckets with `INDEX.md`.

    Skips sensitive files, `covers:`-stamped docs, `INDEX.md`, and inbound-referenced files.
    Every applied move is recorded in `janitor_moves.jsonl` for lossless `rollback_janitor_batch`.
    """
    root = Path(home)
    ns, repo_root = _resolve_repo_for_actor(root, repo)
    rel_clean = str(target_dir or "").strip().replace("\\", "/").strip("/")
    if not rel_clean or ".." in rel_clean.split("/") or rel_clean.startswith("/"):
        raise ValueError(f"invalid target_dir: {target_dir!r}")
    tdir = (repo_root / rel_clean).resolve()
    try:
        tdir.relative_to(repo_root.resolve())
    except ValueError as exc:
        raise PermissionError(f"target_dir escapes repo root: {target_dir!r}") from exc
    if not tdir.is_dir():
        raise FileNotFoundError(f"directory not found: {tdir}")

    flat_mds = sorted(
        f for f in tdir.iterdir()
        if f.is_file() and f.suffix.lower() == ".md" and f.name.upper() != "INDEX.MD"
        and f.name not in _protected_filenames()
    )
    if len(flat_mds) <= max_flat_files:
        return {
            "repo": ns,
            "target_dir": rel_clean,
            "flat_count": len(flat_mds),
            "max_flat_files": max_flat_files,
            "dry_run": not apply_changes,
            "moved_count": 0,
            "skipped_count": 0,
            "moves": [],
            "skipped": [],
            "status": "within_budget",
        }

    corpus = _collect_repo_text_corpus(repo_root)
    planned: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for fp in flat_mds:
        rel_p = fp.relative_to(repo_root).as_posix()
        sec, sec_reason = is_sensitive_path(rel_p)
        if sec:
            skipped.append({"rel_path": rel_p, "reason": f"sensitive ({sec_reason})"})
            continue
        if _has_covers_stamp(fp):
            skipped.append({"rel_path": rel_p, "reason": "protected covers-stamped doc"})
            continue
        if _is_referenced(rel_p, fp.name, corpus):
            skipped.append({"rel_path": rel_p, "reason": "blocked_referenced"})
            continue
        bucket = _categorize_bucket(fp)
        dst = tdir / bucket / fp.name
        planned.append({
            "src": str(fp),
            "dst": str(dst),
            "rel_path": rel_p,
            "bucket": bucket,
            "size_bytes": fp.stat().st_size,
        })

    if not apply_changes:
        return {
            "repo": ns,
            "target_dir": rel_clean,
            "flat_count": len(flat_mds),
            "max_flat_files": max_flat_files,
            "dry_run": True,
            "planned_count": len(planned),
            "skipped_count": len(skipped),
            "planned": planned,
            "skipped": skipped,
            "status": "would_categorize",
        }

    bid = batch_id or datetime.now(timezone.utc).strftime("JC-%Y%m%dT%H%M%SZ")
    log_path = _moves_log_path(root)
    moved: list[dict[str, Any]] = []
    for item in planned:
        src = Path(item["src"])
        dst = _unique_dest(Path(item["dst"]))
        dst.parent.mkdir(parents=True, exist_ok=True)
        sha256 = _sha256_file(src)
        shutil.move(str(src), str(dst))
        entry = {
            "batch_id": bid,
            "timestamp": _iso_now(),
            "category": "CATEGORIZE_MOVE",
            "repo": ns,
            "rel_path": item["rel_path"],
            "src": str(src),
            "dst": str(dst),
            "sha256": sha256,
            "size_bytes": item["size_bytes"],
            "is_dir": False,
            "is_symlink": False,
            "link_target": "",
        }
        moved.append(entry)

    idx_path = _write_dir_index(tdir, rel_clean)
    if moved:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            for entry in moved:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")

    return {
        "batch_id": bid,
        "repo": ns,
        "target_dir": rel_clean,
        "flat_count": len(flat_mds),
        "max_flat_files": max_flat_files,
        "dry_run": False,
        "moved_count": len(moved),
        "skipped_count": len(skipped),
        "moves": moved,
        "skipped": skipped,
        "index_path": str(idx_path),
        "log_path": str(log_path),
        "status": "categorized",
    }


def doc_compile(home: Path | str, *, repo: str, dry_run: bool = False) -> dict[str, Any]:
    """Delegate deterministic `genome compile` for a workspace repo."""
    _ns, repo_root = _resolve_repo_for_actor(Path(home), repo)
    return _kb.compile_docs(repo_root, dry_run=dry_run)


def doc_check(home: Path | str, *, repo: str) -> dict[str, Any]:
    """Delegate `genome compile --check` + `genome lint --fast` for a workspace repo."""
    _ns, repo_root = _resolve_repo_for_actor(Path(home), repo)
    comp = _kb.compile_docs(repo_root, check=True)
    lint_res = _kb.lint_typology(repo_root, fast=True)
    return {
        "ok": bool(comp["ok"] and lint_res["ok"]),
        "compile": comp,
        "lint": lint_res,
    }


def doc_archive(
    home: Path | str,
    *,
    repo: str,
    apply_changes: bool = False,
    rollback: str | None = None,
) -> dict[str, Any]:
    """Delegate reversible `genome archive` (dry-run by default)."""
    _ns, repo_root = _resolve_repo_for_actor(Path(home), repo)
    return _kb.archive_docs(repo_root, apply=apply_changes, dry_run=not apply_changes, rollback=rollback)


def doc_budgets(home: Path | str, *, repo: str) -> dict[str, Any]:
    """Delegate polyglot `genome budgets` check for a workspace repo."""
    _ns, repo_root = _resolve_repo_for_actor(Path(home), repo)
    return _kb.check_code_budgets(repo_root)


__all__ = [
    "CAT_BROKEN_SYMLINK",
    "CAT_EMPTY_DIR",
    "CAT_MISPLACED_DOC",
    "CAT_OVERSIZED_MEDIA",
    "CAT_TRACKED_DB",
    "CAT_SECRET_IN_REPO",
    "CAT_STRAY_PROCESS",
    "CAT_STRAY_TMP_OR_BAK",
    "PROTECTED_FILENAMES",
    "PROTECTED_TOP_DIRS",
    "JanitorFinding",
    "JanitorPlan",
    "apply_janitor_plan",
    "categorize_dir",
    "doc_archive",
    "doc_budgets",
    "doc_check",
    "doc_compile",
    "rollback_janitor_batch",
    "scan_workspace",
    "tidy_scoped",
]
