"""Declarative Directory Layout Manifest (`holon.planes.platform.layout_manifest`).

Layer: L3 (`holon.planes.platform.layout_manifest`, stdlib-only + L0 `core.{secrets,topology}`).

Manages per-repo `layout.toml` (plus optional `[layout]` overrides in `holon.toml` /
`venture.toml` / `service.toml` / `holding.toml`). Backwards-compatible when absent: returns
canonical default entries without requiring migration of legacy repos.
"""

from __future__ import annotations

import json
import os
import re
import tomllib
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from holon.core.secrets import is_sensitive_path
from holon.core.topology import validate_slug

VALID_OWNER_ROLES: frozenset[str] = frozenset({"emp", "hod", "ceo", "chair"})
VALID_DOC_CLASSES: frozenset[str] = frozenset({
    # 7 canonical project-genome 2026.12.20-1 typology classes
    "core_context", "structure", "state", "record", "ephemeral", "evidence", "archive",
    # operational non-doc classes
    "code", "data", "process", "runtime",
})
VALID_RETENTIONS: frozenset[str] = frozenset({"active", "ephemeral", "evidence", "archive", "runtime"})

_HOD_PROTECTED_TOP: frozenset[str] = frozenset({
    ".git", "objectives", "adrs", "guards", "archive", "secrets",
})
_STOPWORDS: frozenset[str] = frozenset({
    "a", "an", "and", "are", "for", "from", "in", "into", "is", "of", "on", "or",
    "repo", "store", "stores", "stored", "the", "to", "with", "dir", "directory", "files",
})
_SYNONYM_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"docs", "doc", "documentation", "refs", "ref", "references", "reference", "notes", "guides", "kb", "wiki"}),
    frozenset({"scripts", "script", "bin", "tools", "utils"}),
    frozenset({"tmp", "temp", "scratch", "wip", "drafts"}),
    frozenset({"reports", "report", "audits", "audit", "analysis"}),
    frozenset({"data", "datasets", "fixtures", "inputs", "samples"}),
)
_TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class LayoutDirEntry:
    """One declared directory rule in `layout.toml`."""

    path: str
    purpose: str
    owner_role: str = "hod"
    doc_class: str = "structure"
    linked_objective: str = ""
    linked_process: str = ""
    max_flat_files: int = 12
    max_chars: int = 16000
    ttl_days: int = 14
    retention: str = "active"
    override_reason: str = ""
    allow_small_readonly_db: bool = False
    max_db_mb: float = 5.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm_dir_path(raw: str) -> str:
    s = str(raw or "").strip().replace("\\", "/")
    if not s:
        raise ValueError("directory path must not be empty")
    if s.startswith("/") or (len(s) >= 2 and s[1] == ":"):
        raise ValueError(f"absolute paths are forbidden in layout.toml: {raw!r}")
    while s.startswith("./"):
        s = s[2:]
    s = s.rstrip("/")
    if not s or s == ".":
        raise ValueError(f"invalid directory path: {raw!r}")
    parts = s.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"path traversal or empty segment forbidden in layout.toml: {raw!r}")
    return "/".join(parts)


def default_layout_entries(kind: str = "venture") -> list[LayoutDirEntry]:
    """Canonical baseline directory rules returned when `layout.toml` is absent."""
    base = [
        LayoutDirEntry(path="docs", purpose="Canonical architecture, state, and reference documentation", owner_role="hod", doc_class="structure", max_flat_files=12, max_chars=24000, retention="active"),
        LayoutDirEntry(path="objectives", purpose="Approved and proposed SMART objectives (Board-gated)", owner_role="chair", doc_class="record", max_flat_files=20, max_chars=16000, retention="active"),
        LayoutDirEntry(path="adrs", purpose="Immutable architecture decision records", owner_role="hod", doc_class="record", max_flat_files=25, max_chars=16000, retention="active"),
        LayoutDirEntry(path="guards", purpose="Verification tests, invariants, and structural guards", owner_role="hod", doc_class="code", max_flat_files=25, max_chars=32000, retention="active"),
        LayoutDirEntry(path="processes", purpose="Owned operational processes and specs", owner_role="emp", doc_class="process", max_flat_files=20, max_chars=16000, retention="active"),
        LayoutDirEntry(path="scripts", purpose="Reusable executable scripts and automations", owner_role="hod", doc_class="code", max_flat_files=20, max_chars=32000, retention="active"),
        LayoutDirEntry(path="skills", purpose="Reusable agent playbooks and skills", owner_role="hod", doc_class="structure", max_flat_files=15, max_chars=16000, retention="active"),
        LayoutDirEntry(path="roster", purpose="Role assignments and charter files", owner_role="hod", doc_class="structure", max_flat_files=12, max_chars=12000, retention="active"),
        LayoutDirEntry(path="kb", purpose="Curated domain knowledge base", owner_role="hod", doc_class="evidence", max_flat_files=12, max_chars=20000, retention="evidence"),
        LayoutDirEntry(path="data", purpose="Small tracked structured reference data", owner_role="hod", doc_class="data", max_flat_files=12, max_chars=16000, retention="active"),
        LayoutDirEntry(path="docs/ephemeral", purpose="Dated plans, audits, and working reports subject to TTL", owner_role="hod", doc_class="ephemeral", max_flat_files=12, max_chars=16000, ttl_days=14, retention="ephemeral"),
        LayoutDirEntry(path="archive", purpose="Archived terminal documents excluded from hot context", owner_role="hod", doc_class="archive", max_flat_files=12, max_chars=16000, retention="archive"),
        LayoutDirEntry(path="var", purpose="Gitignored runtime scratch, logs, reports, and caches", owner_role="emp", doc_class="runtime", max_flat_files=50, max_chars=32000, retention="runtime"),
    ]
    if kind == "holding":
        base.append(
            LayoutDirEntry(path="board/packs", purpose="Immutable weekly Boardroom packs", owner_role="chair", doc_class="evidence", max_flat_files=16, max_chars=24000, retention="evidence")
        )
    return base


def _toml_str(val: str) -> str:
    escaped = val.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def render_layout_toml(entries: list[LayoutDirEntry], *, schema_version: int = 1) -> str:
    """Serialize `LayoutDirEntry` list deterministically to TOML."""
    lines = [
        "# Declarative directory layout manifest (enforced by `holon janitor` & `register-dir`).",
        f"schema_version = {int(schema_version)}",
        "",
    ]
    for e in entries:
        lines.extend([
            "[[dirs]]",
            f"path = {_toml_str(e.path)}",
            f"purpose = {_toml_str(e.purpose)}",
            f"owner_role = {_toml_str(e.owner_role)}",
            f"doc_class = {_toml_str(e.doc_class)}",
        ])
        if e.linked_objective:
            lines.append(f"linked_objective = {_toml_str(e.linked_objective)}")
        if e.linked_process:
            lines.append(f"linked_process = {_toml_str(e.linked_process)}")
        lines.extend([
            f"max_flat_files = {int(e.max_flat_files)}",
            f"max_chars = {int(e.max_chars)}",
            f"ttl_days = {int(e.ttl_days)}",
            f"retention = {_toml_str(e.retention)}",
        ])
        if e.override_reason:
            lines.append(f"override_reason = {_toml_str(e.override_reason)}")
        if e.allow_small_readonly_db:
            lines.append("allow_small_readonly_db = true")
            lines.append(f"max_db_mb = {float(e.max_db_mb):g}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_default_layout_toml(kind: str = "venture", slug: str = "") -> str:
    _ = slug
    return render_layout_toml(default_layout_entries(kind=kind))


def _parse_entry(raw: dict[str, Any]) -> LayoutDirEntry:
    path = _norm_dir_path(str(raw.get("path", "")))
    purpose = str(raw.get("purpose", "")).strip()
    if not purpose:
        raise ValueError(f"layout entry {path!r} requires non-empty `purpose`")
    owner_role = str(raw.get("owner_role", "hod")).strip().lower()
    if owner_role not in VALID_OWNER_ROLES:
        raise ValueError(f"layout entry {path!r}: invalid owner_role {owner_role!r} (expected {sorted(VALID_OWNER_ROLES)})")
    doc_class = str(raw.get("doc_class", "structure")).strip().lower()
    if doc_class not in VALID_DOC_CLASSES:
        raise ValueError(f"layout entry {path!r}: invalid doc_class {doc_class!r} (expected {sorted(VALID_DOC_CLASSES)})")
    retention = str(raw.get("retention", "active")).strip().lower()
    if retention not in VALID_RETENTIONS:
        raise ValueError(f"layout entry {path!r}: invalid retention {retention!r} (expected {sorted(VALID_RETENTIONS)})")
    max_flat = int(raw.get("max_flat_files", 12))
    max_chars = int(raw.get("max_chars", 16000))
    ttl_days = int(raw.get("ttl_days", 14))
    if max_flat < 1:
        raise ValueError(f"layout entry {path!r}: max_flat_files must be >= 1")
    if max_chars < 200:
        raise ValueError(f"layout entry {path!r}: max_chars must be >= 200")
    if ttl_days < 1:
        raise ValueError(f"layout entry {path!r}: ttl_days must be >= 1")
    max_db_mb = float(raw.get("max_db_mb", 5.0))
    if max_db_mb <= 0:
        raise ValueError(f"layout entry {path!r}: max_db_mb must be > 0")
    return LayoutDirEntry(
        path=path,
        purpose=purpose,
        owner_role=owner_role,
        doc_class=doc_class,
        linked_objective=str(raw.get("linked_objective", "") or "").strip(),
        linked_process=str(raw.get("linked_process", "") or "").strip(),
        max_flat_files=max_flat,
        max_chars=max_chars,
        ttl_days=ttl_days,
        retention=retention,
        override_reason=str(raw.get("override_reason", "") or "").strip(),
        allow_small_readonly_db=bool(raw.get("allow_small_readonly_db", False)),
        max_db_mb=max_db_mb,
    )


def _read_toml_safe(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def load_layout_manifest(
    repo_root: Path | str,
    *,
    kind: str = "venture",
    holon_toml: Path | str | None = None,
) -> tuple[list[LayoutDirEntry], bool]:
    """Load `layout.toml` (falling back to defaults when absent).

    Returns `(entries, from_file)`. Merges optional `[layout]` overrides from `venture.toml` /
    `service.toml` / `holding.toml` / `holon.toml`.
    """
    root = Path(repo_root)
    lt_path = root / "layout.toml"
    from_file = lt_path.is_file()
    if from_file:
        raw = tomllib.loads(lt_path.read_text(encoding="utf-8"))
        entries_raw = raw.get("dirs") or []
        by_path: dict[str, LayoutDirEntry] = {}
        for item in entries_raw:
            if isinstance(item, dict):
                e = _parse_entry(item)
                by_path[e.path] = e
    else:
        by_path = {e.path: e for e in default_layout_entries(kind=kind)}

    # Optional `[layout]` overrides inside repo manifest or holon.toml.
    override_files = [root / "venture.toml", root / "service.toml", root / "holding.toml"]
    if holon_toml is not None:
        override_files.append(Path(holon_toml))
    for ovf in override_files:
        data = _read_toml_safe(ovf)
        lay = data.get("layout")
        if not isinstance(lay, dict):
            continue
        default_max_flat = lay.get("default_max_flat_files")
        if isinstance(default_max_flat, int) and default_max_flat >= 1:
            by_path = {
                p: LayoutDirEntry(**{**e.to_dict(), "max_flat_files": default_max_flat})
                for p, e in by_path.items()
                if not from_file
            }
        ov_dirs = lay.get("dirs") or []
        if isinstance(ov_dirs, list):
            for item in ov_dirs:
                if isinstance(item, dict):
                    e = _parse_entry(item)
                    by_path[e.path] = e

    return sorted(by_path.values(), key=lambda x: x.path), from_file


def _purpose_tokens(text: str) -> set[str]:
    toks = {t for t in _TOKEN_RE.findall(str(text or "").lower()) if len(t) >= 2 and t not in _STOPWORDS}
    return toks


def _synonym_group(leaf: str) -> int | None:
    low = leaf.lower()
    for idx, grp in enumerate(_SYNONYM_GROUPS):
        if low in grp:
            return idx
    return None


def _is_synonym_collision(candidate: LayoutDirEntry, existing: LayoutDirEntry) -> str | None:
    if candidate.path == existing.path:
        return None
    if candidate.doc_class != existing.doc_class:
        return None
    # Scoped process dirs under different processes do not collide with each other.
    c_parts = candidate.path.split("/")
    e_parts = existing.path.split("/")
    if c_parts[0] == "processes" and e_parts[0] == "processes" and len(c_parts) >= 2 and len(e_parts) >= 2:
        if c_parts[1] != e_parts[1]:
            return None
    cand_toks = _purpose_tokens(candidate.purpose)
    ex_toks = _purpose_tokens(existing.purpose)
    if cand_toks and ex_toks:
        if cand_toks == ex_toks:
            return f"exact purpose match with `{existing.path}` (doc_class={existing.doc_class})"
        inter = cand_toks & ex_toks
        union = cand_toks | ex_toks
        if len(inter) >= 2 and (len(inter) / len(union)) >= 0.6:
            return f"overlapping purpose with `{existing.path}` (doc_class={existing.doc_class})"
    c_grp = _synonym_group(c_parts[-1])
    e_grp = _synonym_group(e_parts[-1])
    if c_grp is not None and c_grp == e_grp:
        # Same top-level or same parent synonym (`refs/` vs `docs/`).
        if c_parts[:-1] == e_parts[:-1]:
            return f"synonym directory `{c_parts[-1]}` duplicates `{existing.path}` (doc_class={existing.doc_class})"
    return None


def _enforce_scope(path: str, actor_altitude: str, actor_scope: str | None) -> None:
    parts = path.split("/")
    hit, reason = is_sensitive_path(path + "/probe")
    if hit or parts[0].casefold() == "secrets" or parts[0].casefold().startswith(".env"):
        raise PermissionError(f"cannot register sensitive directory {path!r}: {reason or 'secret/env path'}")
    if parts[0] == ".git":
        raise PermissionError("cannot register `.git` directory")

    alt = str(actor_altitude or "").strip().lower()
    if alt not in VALID_OWNER_ROLES:
        raise PermissionError(f"invalid actor altitude: {actor_altitude!r}")

    if alt == "emp":
        if len(parts) < 3 or parts[0] != "processes":
            raise PermissionError(
                f"emp may only register subdirectories under `processes/<owned_process>/<subdir>`, got {path!r}"
            )
        if actor_scope:
            scoped_proc = actor_scope.split(":", 1)[-1].strip()
            if scoped_proc and parts[1] != scoped_proc:
                raise PermissionError(
                    f"emp scoped to process {scoped_proc!r} cannot register under {parts[1]!r}"
                )
    elif alt == "hod":
        if parts[0] in _HOD_PROTECTED_TOP or path.startswith("var/quarantine"):
            raise PermissionError(
                f"hod cannot register under protected directory {parts[0]!r} ({path!r})"
            )
    # ceo / chair allowed in holding scope (still blocked from .git / secrets / .env / traversal).


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


def _append_change_log(repo_root: Path, record: dict[str, Any]) -> Path:
    log_path = repo_root / "var" / "logs" / "layout_changes.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return log_path


def register_dir(
    repo_root: Path | str,
    entry: LayoutDirEntry | dict[str, Any],
    *,
    actor_altitude: str,
    actor_scope: str | None = None,
    create_index: bool = True,
    kind: str = "venture",
) -> dict[str, Any]:
    """Validate, persist atomically into `layout.toml`, create directory (+ optional INDEX.md), and log."""
    root = Path(repo_root)
    if isinstance(entry, dict):
        parsed = _parse_entry(entry)
    else:
        parsed = _parse_entry(entry.to_dict())

    _enforce_scope(parsed.path, actor_altitude, actor_scope)

    existing, from_file = load_layout_manifest(root, kind=kind)
    # Also ensure path stays inside repo_root (no symlink escape).
    target = (root / parsed.path).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError as exc:
        raise PermissionError(f"path escapes repository root: {parsed.path!r}") from exc

    # Anti-redundancy synonym check unless override_reason is explicitly set.
    if not parsed.override_reason:
        for ex in existing:
            reason = _is_synonym_collision(parsed, ex)
            if reason:
                raise ValueError(
                    f"redundant directory registration refused ({reason}); reuse `{ex.path}` "
                    "or pass an explicit `override_reason`"
                )

    merged = {e.path: e for e in existing}
    existed_before = parsed.path in merged
    merged[parsed.path] = parsed
    ordered = sorted(merged.values(), key=lambda x: x.path)

    lt_path = root / "layout.toml"
    _atomic_write(lt_path, render_layout_toml(ordered))
    target.mkdir(parents=True, exist_ok=True)
    index_created = False
    index_path = target / "INDEX.md"
    if create_index and not index_path.exists():
        index_path.write_text(
            f"# {parsed.path}\n\n"
            f"- Purpose: {parsed.purpose}\n"
            f"- Owner role: `{parsed.owner_role}`\n"
            f"- Doc class: `{parsed.doc_class}`\n"
            f"- Retention: `{parsed.retention}` (max_flat_files={parsed.max_flat_files}, ttl_days={parsed.ttl_days})\n",
            encoding="utf-8",
        )
        index_created = True

    rec = {
        "timestamp": _iso_now(),
        "action": "updated" if existed_before else "registered",
        "actor_altitude": actor_altitude,
        "actor_scope": actor_scope or "",
        "manifest_existed": from_file,
        "entry": parsed.to_dict(),
        "index_created": index_created,
    }
    log_path = _append_change_log(root, rec)
    return {**rec, "layout_toml": str(lt_path), "dir": str(target), "log_path": str(log_path)}


def rule_for_path(entries: list[LayoutDirEntry], rel_posix: str) -> LayoutDirEntry | None:
    """Return the most-specific `LayoutDirEntry` matching `rel_posix`, or None."""
    norm = rel_posix.replace("\\", "/").strip("/")
    best: LayoutDirEntry | None = None
    for e in entries:
        if norm == e.path or norm.startswith(e.path + "/"):
            if best is None or len(e.path) > len(best.path):
                best = e
    return best


def safe_slug_check(slug: str) -> str:
    return validate_slug(slug)


__all__ = [
    "LayoutDirEntry",
    "VALID_DOC_CLASSES",
    "VALID_OWNER_ROLES",
    "VALID_RETENTIONS",
    "default_layout_entries",
    "load_layout_manifest",
    "register_dir",
    "render_default_layout_toml",
    "render_layout_toml",
    "rule_for_path",
]
