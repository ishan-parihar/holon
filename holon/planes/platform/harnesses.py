"""Multi-Harness Adapter Discovery, Host Probe & Thin Instruction Shims.

Layer: L3 (`holon.planes.platform.harnesses`, stdlib-only + L0 `holon.core`).

Strictly obeys Law 2 (`agnostic.harness`): NO harness names are hardcoded under `holon/`.
All adapters are discovered dynamically from `<dist_root>/adapters/*/driver.toml`.
"""

from __future__ import annotations

import re
import shlex
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Any

MARKER_START = "<!-- holon:generated:start -->"
MARKER_END = "<!-- holon:generated:end -->"
_MARKER_BLOCK_RE = re.compile(
    rf"{re.escape(MARKER_START)}.*?{re.escape(MARKER_END)}",
    re.DOTALL,
)
_DEFAULT_DIST_ROOT = Path(__file__).resolve().parents[3]


def _extract_binary(spec: dict[str, Any], adapter_name: str) -> str:
    explicit = str(spec.get("binary") or "").strip()
    if explicit:
        return explicit
    cmd = str(spec.get("command") or "").strip()
    if cmd:
        try:
            tokens = shlex.split(cmd)
        except ValueError:
            tokens = cmd.split()
        if tokens and not (tokens[0].startswith("{") and tokens[0].endswith("}")):
            return Path(tokens[0]).name
    return adapter_name


def discover_harnesses(dist_root: Path | str | None = None) -> list[dict[str, Any]]:
    """Discover all harness descriptors from `<dist_root>/adapters/*/driver.toml`."""
    root = Path(dist_root) if dist_root is not None else _DEFAULT_DIST_ROOT
    adapters_dir = root / "adapters"
    if not adapters_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for toml_path in sorted(adapters_dir.glob("*/driver.toml")):
        adapter_id = toml_path.parent.name
        try:
            spec = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        except Exception as exc:
            out.append({
                "id": adapter_id,
                "name": adapter_id,
                "binary": adapter_id,
                "driver_toml": str(toml_path),
                "parse_error": str(exc),
                "memory_isolated": True,
                "dormant": True,
            })
            continue
        binary = _extract_binary(spec, adapter_id)
        raw_vargs = spec.get("version_args")
        version_args = list(raw_vargs) if isinstance(raw_vargs, list) and raw_vargs else ["--version"]
        out.append({
            "id": adapter_id,
            "name": str(spec.get("name") or adapter_id),
            "binary": binary,
            "driver_toml": str(toml_path),
            "result_mode": str(spec.get("result") or ""),
            "read_only_enforced": bool(spec.get("read_only_enforced", False)),
            "memory_isolated": bool(spec.get("memory_isolated", True)),
            "dormant": bool(spec.get("dormant", False)),
            "boardroom_capable": bool(spec.get("boardroom_capable", False)),
            "instruction_file": str(spec.get("instruction_file") or "AGENTS.md"),
            "version_args": [str(a) for a in version_args],
        })
    return out


def probe_harnesses(
    dist_root: Path | str | None = None,
    *,
    timeout_s: float = 3.0,
) -> list[dict[str, Any]]:
    """Read-only host probe (`shutil.which` + bounded `--version`; zero credential reads)."""
    results: list[dict[str, Any]] = []
    for item in discover_harnesses(dist_root):
        row = dict(item)
        if row.get("parse_error"):
            row["installed"] = False
            row["resolved_path"] = None
            row["version"] = None
            row["status"] = "invalid_manifest"
            results.append(row)
            continue
        binary = row["binary"]
        resolved = shutil.which(binary)
        row["resolved_path"] = resolved
        row["installed"] = resolved is not None
        version: str | None = None
        if resolved is not None:
            try:
                cp = subprocess.run(
                    [resolved, *row["version_args"]],
                    capture_output=True,
                    text=True,
                    timeout=timeout_s,
                    check=False,
                )
                raw = (cp.stdout or cp.stderr or "").strip()
                if raw:
                    version = raw.splitlines()[0][:120]
            except (OSError, subprocess.TimeoutExpired):
                version = None
        row["version"] = version
        if not row["installed"]:
            row["status"] = "dormant" if row["dormant"] else "missing"
        elif not row["memory_isolated"]:
            row["status"] = "installed_unisolated_memory"
        else:
            row["status"] = "installed"
        results.append(row)
    return results


def _merge_marker_block(existing: str, block: str) -> str:
    """Insert or replace ONLY the generated marker block, preserving human edits outside it."""
    wrapped = f"{MARKER_START}\n{block.rstrip()}\n{MARKER_END}"
    if not existing:
        return wrapped + "\n"
    if _MARKER_BLOCK_RE.search(existing):
        return _MARKER_BLOCK_RE.sub(lambda _: wrapped, existing, count=1)
    sep = "\n\n" if not existing.endswith("\n\n") else ""
    if existing.endswith("\n") and not existing.endswith("\n\n"):
        sep = "\n"
    return f"{existing}{sep}{wrapped}\n"


def render_agents_shim(
    *,
    home_ref: str = "$HOLON_HOME",
    altitude: str = "hod",
    scope: str = "holding",
    brief_cmd: str = "brief",
    include_board_pack: bool | None = None,
) -> str:
    """Render the thin canonical `AGENTS.md` generated block (single source of truth)."""
    alt = str(altitude or "hod").strip().lower()
    want_board = (alt in ("board", "ceo")) if include_board_pack is None else bool(include_board_pack)
    lines = [
        "## Holon Agent Cold-Start Pointer",
        "",
        f"- Altitude: `{alt}` | Scope: `{scope}` | Home: `{home_ref}`",
        f"- Start every session with: `holon {brief_cmd} --auto-detect-cwd .` (or `holon enter <driver>` for a governed, logged harness session)",
        "- Reuse existing `scripts/`, `processes/`, and `skills/` before creating new files.",
        "- Write paths: scripts → `scripts/`, processes → `processes/`, reports → `var/reports/`, scratch → `var/tmp/`, media/DBs → `var/media/<slug>/`.",
        "- Never commit secrets, `.tmp`/`.bak` files, or edit `external_actions.contract.toml` signatures directly.",
    ]
    if want_board:
        lines.append(f"- Boardroom pack: `{home_ref}/holding/board/packs/<pack_id>/BOARD_PACK.md` (run `holon board list` or `holon board prompt <pack_id>`).")
    return "\n".join(lines)


def secondary_instruction_files(dist_root: Path | str | None = None) -> tuple[str, ...]:
    """Return distinct non-`AGENTS.md` instruction filenames declared by adapters."""
    seen: list[str] = []
    for item in discover_harnesses(dist_root):
        fname = str(item.get("instruction_file") or "").strip()
        if fname and fname != "AGENTS.md" and fname not in seen:
            seen.append(fname)
    return tuple(sorted(seen))


def render_secondary_shim() -> str:
    """Render minimal secondary instruction shim delegating strictly to `AGENTS.md`."""
    return "\n".join([
        "## Instruction Source",
        "",
        "Read and follow `AGENTS.md` in this directory as the single source of truth.",
        "Do not duplicate or override Holon governance rules here.",
    ])


def render_harness_shims(
    repo_root: Path | str,
    *,
    home_ref: str = "$HOLON_HOME",
    altitude: str = "hod",
    scope: str = "holding",
    brief_cmd: str = "brief",
    include_board_pack: bool | None = None,
    dist_root: Path | str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Idempotently write marker-wrapped `AGENTS.md` and delegating adapter instruction shims."""
    root = Path(repo_root)
    agents_block = render_agents_shim(
        home_ref=home_ref,
        altitude=altitude,
        scope=scope,
        brief_cmd=brief_cmd,
        include_board_pack=include_board_pack,
    )
    secondary_block = render_secondary_shim()
    targets: list[tuple[str, str]] = [("AGENTS.md", agents_block)]
    for fname in secondary_instruction_files(dist_root):
        targets.append((fname, secondary_block))
    results: list[dict[str, Any]] = []
    for fname, block in targets:
        path = root / fname
        old = path.read_text(encoding="utf-8") if path.is_file() else ""
        new = _merge_marker_block(old, block)
        changed = new != old
        if changed and not dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(new, encoding="utf-8")
        results.append({
            "file": fname,
            "path": str(path),
            "changed": changed,
            "dry_run": dry_run,
            "bytes": len(new.encode("utf-8")),
        })
    return {"repo_root": str(root), "altitude": altitude, "scope": scope, "files": results}


__all__ = [
    "MARKER_END",
    "MARKER_START",
    "discover_harnesses",
    "probe_harnesses",
    "render_agents_shim",
    "render_harness_shims",
    "render_secondary_shim",
    "secondary_instruction_files",
]
