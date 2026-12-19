"""Dynamic `$HOLON_HOME/capabilities/<name>/` discovery & safe invocation (L1).

Stdlib-only, read-only for list/inspect. Lets agents discover native capability folders
(`identity`, `crm`, `strategy`, `campaigns`, `outreach-ops`, `estate-integrity`, `infra`,
`studio`, etc.) and any optional `capability.toml` metadata without hardcoding names or
reinventing tools that already exist.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

from holon.core.paths import Home
from holon.core.secrets import is_sensitive_path
from holon.core.topology import TopologyPaths

CAPABILITY_TOML = "capability.toml"
_SCRIPT_EXTS: tuple[str, ...] = (".py", ".sh", ".bash")
_SKIP_NAMES: frozenset[str] = frozenset({"__pycache__", ".git", ".venv", "node_modules", "backups"})


class CapabilityDirError(RuntimeError):
    """Raised when a capability folder or entrypoint cannot be resolved safely."""


def _root_path(home: Home | Path) -> Path:
    return home.root if isinstance(home, Home) else Path(home)


def capabilities_root(home: Home | Path) -> Path:
    return _root_path(home) / "capabilities"


def _load_cap_meta(cap_dir: Path) -> dict[str, Any]:
    fp = cap_dir / CAPABILITY_TOML
    if not fp.is_file():
        return {}
    try:
        data = tomllib.loads(fp.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def _discover_scripts(cap_dir: Path, meta: dict[str, Any], *, limit: int = 30) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()

    def _add(rel_s: str) -> None:
        if rel_s in seen or len(found) >= limit:
            return
        hit, _ = is_sensitive_path(rel_s)
        if hit:
            return
        seen.add(rel_s)
        found.append(rel_s)

    for raw in meta.get("entrypoints") or meta.get("scripts") or []:
        if isinstance(raw, str) and raw.strip():
            cand = (cap_dir / raw.strip()).resolve()
            try:
                rel = cand.relative_to(cap_dir.resolve()).as_posix()
            except ValueError:
                continue
            if cand.is_file():
                _add(rel)

    for sub in ("bin", "brick/bin", "scripts"):
        d = cap_dir / sub
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if not p.is_file() or p.name.startswith(".") or p.name in _SKIP_NAMES:
                continue
            if p.suffix in _SCRIPT_EXTS or (os.access(p, os.X_OK) and p.suffix == ""):
                _add(p.relative_to(cap_dir).as_posix())

    for p in sorted(cap_dir.iterdir()):
        if not p.is_file() or p.name.startswith(".") or p.suffix not in _SCRIPT_EXTS:
            continue
        _add(p.name)
    return found


def _linked_depts(home_root: Path, cap_dir: Path) -> list[str]:
    """Find ventures/services/plugins/departments carrying a symlink into `cap_dir`."""
    linked: list[str] = []
    target = cap_dir.resolve()
    tp = TopologyPaths(home_root)
    roots: list[tuple[str, Path]] = []
    for base in (tp.ventures, tp.services, tp.plugins, home_root / "departments"):
        if base.is_dir():
            for child in sorted(base.iterdir()):
                if child.is_dir() and not child.name.startswith("."):
                    roots.append((child.name, child))
    seen: set[str] = set()
    for slug, d in roots:
        if slug in seen:
            continue
        for cand_parent in (d, d / "capabilities", d / "bricks"):
            if not cand_parent.is_dir():
                continue
            try:
                for item in cand_parent.iterdir():
                    if item.is_symlink():
                        try:
                            resolved = item.resolve()
                        except OSError:
                            continue
                        if resolved == target or target in resolved.parents:
                            linked.append(slug)
                            seen.add(slug)
                            break
            except OSError:
                continue
            if slug in seen:
                break
    return sorted(linked)


def discover_capabilities(home: Home | Path, *, dept: str | None = None) -> list[dict[str, Any]]:
    """Return sorted metadata entries for every `$HOLON_HOME/capabilities/<name>/` directory."""
    home_root = _root_path(home)
    croot = capabilities_root(home_root)
    if not croot.is_dir():
        return []
    dept_norm = (dept or "").strip().lower()
    rows: list[dict[str, Any]] = []
    for child in sorted(croot.iterdir()):
        if not child.is_dir() or child.name.startswith(".") or child.name in _SKIP_NAMES:
            continue
        meta = _load_cap_meta(child)
        scripts = _discover_scripts(child, meta)
        links = _linked_depts(home_root, child)
        declared_depts = [str(x).strip() for x in (meta.get("departments") or []) if str(x).strip()]
        all_links = sorted(set(links) | set(declared_depts))
        is_linked = bool(dept_norm and any(d.lower() == dept_norm for d in all_links))
        desc = str(meta.get("description") or "").strip()
        if not desc:
            readme = child / "README.md"
            if readme.is_file():
                try:
                    for line in readme.read_text(encoding="utf-8", errors="ignore").splitlines():
                        s = line.strip().lstrip("#").strip()
                        if s:
                            desc = s[:120]
                            break
                except OSError:
                    pass
        rows.append({
            "name": child.name,
            "path": str(child),
            "has_manifest": (child / CAPABILITY_TOML).is_file(),
            "description": desc,
            "owner": str(meta.get("owner") or "").strip(),
            "scripts": scripts,
            "script_count": len(scripts),
            "linked_depts": all_links,
            "linked_to_dept": is_linked,
            "db_files": sorted(
                p.relative_to(child).as_posix()
                for p in child.glob("*.db")
                if p.is_file() and ".corrupt-" not in p.name and ".bak" not in p.name
            ),
        })
    if dept_norm:
        rows.sort(key=lambda r: (not r["linked_to_dept"], r["name"]))
    return rows


def inspect_capability(home: Home | Path, name: str) -> dict[str, Any]:
    """Return full read-only detail for one capability directory."""
    home_root = _root_path(home)
    slug = (name or "").strip()
    if not slug or "/" in slug or ".." in slug:
        raise CapabilityDirError(f"invalid capability name {name!r}; run `holon cap list` to list installed capabilities")
    cdir = capabilities_root(home_root) / slug
    if not cdir.is_dir():
        raise CapabilityDirError(f"no capability directory {slug!r} under {capabilities_root(home_root)}; run `holon cap list`")
    rows = [r for r in discover_capabilities(home_root) if r["name"] == slug]
    if not rows:
        raise CapabilityDirError(f"capability {slug!r} could not be read; run `holon cap list`")
    detail = dict(rows[0])
    detail["meta"] = _load_cap_meta(cdir)
    detail["has_readme"] = (cdir / "README.md").is_file()
    detail["has_agents_md"] = (cdir / "AGENTS.md").is_file()
    return detail


def invoke_capability(
    home: Home | Path,
    name: str,
    entrypoint: str,
    extra_args: list[str] | None = None,
    *,
    timeout_s: int = 60,
) -> dict[str, Any]:
    """Execute one declared/discovered script inside `$HOLON_HOME/capabilities/<name>/` safely."""
    home_root = _root_path(home)
    detail = inspect_capability(home_root, name)
    cdir = Path(detail["path"]).resolve()
    ep_raw = (entrypoint or "").strip()
    if not ep_raw:
        raise CapabilityDirError(f"entrypoint is required; available: {', '.join(detail['scripts']) or '(none)'}")

    hit, reason = is_sensitive_path(ep_raw)
    if hit:
        raise CapabilityDirError(f"refusing sensitive path {ep_raw!r} ({reason})")

    cand: Path | None = None
    for s in detail["scripts"]:
        if s == ep_raw or Path(s).name == ep_raw or Path(s).stem == ep_raw:
            cand = (cdir / s).resolve()
            break
    if cand is None:
        direct = (cdir / ep_raw).resolve()
        try:
            direct.relative_to(cdir)
        except ValueError as exc:
            raise CapabilityDirError(f"entrypoint {ep_raw!r} escapes capability directory {cdir}") from exc
        if direct.is_file() and (direct.suffix in _SCRIPT_EXTS or os.access(direct, os.X_OK)):
            cand = direct
    if cand is None or not cand.is_file():
        raise CapabilityDirError(
            f"entrypoint {ep_raw!r} not found in capability {name!r}; run `holon cap inspect {name}`"
        )
    try:
        rel = cand.relative_to(cdir).as_posix()
    except ValueError as exc:
        raise CapabilityDirError(f"entrypoint {ep_raw!r} escapes capability directory {cdir}") from exc

    argv = [sys.executable, str(cand)] if cand.suffix == ".py" else (
        ["bash", str(cand)] if cand.suffix in (".sh", ".bash") else [str(cand)]
    )
    if extra_args:
        argv.extend(str(a) for a in extra_args)
    env = {**os.environ, "HOLON_HOME": str(home_root)}
    r = subprocess.run(argv, cwd=cdir, env=env, capture_output=True, text=True, timeout=timeout_s, check=False)
    return {
        "ok": r.returncode == 0,
        "capability": name,
        "entrypoint": rel,
        "argv": argv,
        "rc": r.returncode,
        "stdout": r.stdout,
        "stderr": r.stderr,
    }


def summary_lines(home: Home | Path, *, dept: str | None = None, limit: int = 10) -> list[str]:
    """Tight 1-line-per-capability summary for `holon brief` and `compile_context`."""
    rows = discover_capabilities(home, dept=dept)
    if dept:
        linked = [r for r in rows if r["linked_to_dept"]]
        if linked:
            rows = linked + [r for r in rows if not r["linked_to_dept"] and r["has_manifest"]][:3]
    lines: list[str] = []
    for r in rows[:limit]:
        tag = "linked" if r["linked_to_dept"] else ("cap" if r["has_manifest"] else "shared")
        desc = f" — {r['description'][:60]}" if r["description"] else ""
        lines.append(f"- cap/{r['name']} [{tag}, {r['script_count']} script(s)]{desc} (`holon cap inspect {r['name']}`)")
    return lines


__all__ = [
    "CAPABILITY_TOML",
    "CapabilityDirError",
    "capabilities_root",
    "discover_capabilities",
    "inspect_capability",
    "invoke_capability",
    "summary_lines",
]
