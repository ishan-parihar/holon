"""Auto-heal cordon: protect kernel core, integrity checks, and test suites from unattended edits."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

DEFAULT_PROTECTED_PREFIXES: tuple[str, ...] = (
    "holon/core/",
    "holon/integrity/",
    "tests/",
)


def _normalize_rel(raw: str) -> str | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    p = PurePosixPath(raw.strip().replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts:
        return None
    norm = p.as_posix()
    return None if norm in ("", ".") else norm


def evaluate_heal_paths(
    paths: list[str] | tuple[str, ...],
    *,
    protected_prefixes: tuple[str, ...] = DEFAULT_PROTECTED_PREFIXES,
) -> dict:
    """Partition candidate heal paths into `allowed` and `cordoned`.

    Any relative path escaping the workspace (`..`, absolute path) or matching a
    protected prefix is cordoned (`ok = False`) so autonomous repair escalates instead
    of self-modifying core contracts, security boundaries, or regression suites.
    """
    allowed: list[str] = []
    cordoned: list[str] = []
    for raw in paths:
        norm = _normalize_rel(raw)
        if norm is None:
            cordoned.append(raw)
            continue
        if any(norm == pref.rstrip("/") or norm.startswith(pref) for pref in protected_prefixes):
            cordoned.append(raw)
        else:
            allowed.append(raw)
    return {"ok": not cordoned, "allowed": allowed, "cordoned": cordoned}


def _dist_relative(raw: str, root: Path) -> str | None:
    """`raw` as a path relative to the distribution root, or None when it is not inside it.

    The cordon governs edits to the TREE, so an absolute path is only a candidate when it
    resolves under the tree that is running. Anything else (a host unit, a cron line, a script
    outside the checkout) is the class `heal` was built to hand to a body, and is not judged here.
    """
    if not isinstance(raw, str) or not raw.strip():
        return None
    p = Path(raw.strip())
    if not p.is_absolute():
        return _normalize_rel(str(p))
    try:
        return _normalize_rel(str(p.resolve().relative_to(Path(root).resolve())))
    except (OSError, ValueError):
        return None


def evaluate_act(act: dict, root: Path, *,
                 protected_prefixes: tuple[str, ...] = DEFAULT_PROTECTED_PREFIXES) -> dict:
    """The cordon reading for one planned heal act: the paths it names, judged inside the tree.

    `subject` and `path` are the two fields a repair act carries, and either may be the protected
    one: a finding can NAME a test file while its dead path is a unit's, or the reverse. Paths
    outside the running tree are dropped before judging, so a unit at `/etc/...` never becomes a
    cordon refusal.
    """
    rel = [r for r in (_dist_relative(act.get("subject") or "", root),
                       _dist_relative(act.get("path") or "", root)) if r]
    return evaluate_heal_paths(rel, protected_prefixes=protected_prefixes)
