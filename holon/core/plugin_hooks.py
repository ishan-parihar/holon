"""Portable plugin hook schema & read-only manifest loader (L0).

Shared by `holon.bylaws.units` (L0) and `holon.capabilities.plugins` (L1) so lower layers can read
declared plugin hooks without reaching upward into `capabilities/`. Lifecycle mutation (`add`,
`remove`, `upgrade`, `stage`, `check`, `findings`, `decompose`) stays in
`holon.capabilities.plugins`, which re-exports every name defined here.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from holon.core.paths import Home

PLUGIN_FILE = "holon.plugin.toml"

# The payload kinds a hook may claim. Additive: `"channel"` was added in Phase 1 so messaging and
# dashboard surfaces register health checks, heal rules and lint anchors outside the core kernel.
HOOK_KINDS = ("driver", "skill", "unit", "scheduler", "lint", "channel")

REQUIRED = ("id", "version", "kind", "target", "min_kernel_version")

ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")
SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?$")


def _version_tuple(v: str) -> tuple:
    core = v.split("-", 1)[0]
    return tuple(int(p) for p in core.split("."))


def _version_min(required: str, actual: str) -> bool:
    return _version_tuple(actual) >= _version_tuple(required)


def plugins_dir(home: Home) -> Path:
    """`$HOLON_HOME/plugins/<id>/` — one directory per installed plugin."""
    return home.root / "plugins"


def validate(text: str, source: str = PLUGIN_FILE) -> dict:
    """Read one `holon.plugin.toml` and report what is wrong with it, schema-first."""
    out = {"ok": False, "errors": [], "warnings": [], "hooks": [], "plugin": None}
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        out["errors"].append(
            f"{source}: the manifest is not valid TOML ({e}). `holon.plugin.toml` is parsed with "
            f"tomllib; fix the syntax it names, then run `holon plugin check`")
        return out
    if not isinstance(data, dict):
        out["errors"].append(f"{source}: the manifest must be a table of keys, not a bare value")
        return out

    for key in REQUIRED:
        if not data.get(key):
            out["errors"].append(
                f"{source}: missing `{key}`. The schema is {', '.join(REQUIRED)}; add "
                f"`{key}` to {PLUGIN_FILE} or remove the plugin (`holon plugin remove <id>`)")

    pid = data.get("id")
    if pid and not (isinstance(pid, str) and ID_RE.match(pid)):
        out["errors"].append(
            f"{source}: `id` {pid!r} is not a plugin id. Use lowercase letters, digits, `.`, `_` "
            f"or `-`, starting with a letter or digit and no longer than 63 characters")
    version = data.get("version")
    if version and not (isinstance(version, str) and SEMVER_RE.match(version)):
        out["errors"].append(
            f"{source}: `version` {version!r} is not a version. Use `major.minor.patch`, "
            f"optionally with a `-suffix` (for example `1.4.0` or `2.0.0-rc1`)")
    kind = data.get("kind")
    if kind and kind not in HOOK_KINDS and kind != "bundle":
        out["errors"].append(
            f"{source}: `kind` {kind!r} is not a hook kind. The kinds are {', '.join(HOOK_KINDS)} "
            f"or `bundle` for a plugin carrying several hooks; rename it in {PLUGIN_FILE}")
    target = data.get("target")
    if target and (not isinstance(target, str) or Path(target).is_absolute() or ".." in Path(target).parts):
        out["errors"].append(
            f"{source}: `target` {target!r} escapes the plugin directory. A target is relative "
            f"and inside the plugin (`drivers/acme.toml`), because a plugin that names a path "
            f"outside itself cannot be installed, checked or rolled back as a unit")

    min_kv = data.get("min_kernel_version")
    if min_kv and not (
        isinstance(min_kv, str)
        and SEMVER_RE.match(min_kv.split("-", 1)[0] + (f"-{min_kv.split('-', 1)[1]}" if "-" in min_kv else ""))
    ):
        out["errors"].append(
            f"{source}: `min_kernel_version` {min_kv!r} is not a version triple like `0.40.0`")

    hooks_list: list[dict] = []
    if kind and kind in HOOK_KINDS:
        hooks_list.append({"kind": kind, "name": pid or kind, "target": target or ""})
    declared = data.get("hooks") or []
    if declared and not isinstance(declared, list):
        out["errors"].append(f"{source}: `hooks` must be an array of tables, not a bare value")
    elif kind == "bundle" and not declared:
        out["errors"].append(
            f"{source}: `kind` is `bundle` but `hooks` is empty. A bundle must name at least one "
            f"hook: `hooks = [{{kind = \"driver\", name = \"acme\", target = \"acme.toml\"}}]`")
    elif declared:
        if kind != "bundle":
            out["warnings"].append(
                f"{source}: both `kind` ({kind!r}) and `hooks` are set; the bundle's hooks win and "
                f"`kind` is read as this plugin's own kind only")
        for h in declared:
            if not isinstance(h, dict) or not h.get("kind") or not h.get("name") or not h.get("target"):
                out["errors"].append(
                    f"{source}: a hook needs `kind`, `name` and `target` — "
                    f"{{kind = \"driver\", name = \"acme\", target = \"acme.toml\"}}. One hook was "
                    f"missing a field a reader needs to load it")
                continue
            if h["kind"] not in HOOK_KINDS:
                out["errors"].append(
                    f"{source}: hook {h.get('name')!r} declares kind {h['kind']!r}, which is not "
                    f"one of {', '.join(HOOK_KINDS)}")
                continue
            hooks_list.append({"kind": h["kind"], "name": h["name"], "target": h["target"]})
    out["hooks"] = hooks_list
    out["plugin"] = {"id": pid, "version": version, "kind": kind, "min_kernel_version": min_kv,
                     "declared_secrets": sorted(data.get("declared_secrets") or []),
                     "health_cmd": data.get("health_cmd") or ""}
    out["ok"] = not out["errors"]
    return out


def load(home: Home, plugin_id: str) -> dict | None:
    """One installed plugin's manifest, or None when it is not installed."""
    p = plugins_dir(home) / plugin_id / PLUGIN_FILE
    if not p.is_file():
        return None
    v = validate(p.read_text(errors="replace"), source=str(p))
    return {"id": plugin_id, "path": p, "verdict": v}


def installed(home: Home) -> list[dict]:
    """Every plugin installed in this home, valid or not, one row each."""
    root = plugins_dir(home)
    out = []
    if not root.is_dir():
        return out
    for d in sorted(p for p in root.iterdir() if p.is_dir() and ".bak-plugin-" not in p.name):
        row = load(home, d.name)
        if row is None:
            out.append({"id": d.name, "path": d, "verdict": {"ok": False, "errors": [
                f"{d / PLUGIN_FILE} is missing: this directory is not a plugin. Add "
                f"{PLUGIN_FILE} with at least id, version, kind, target and min_kernel_version"],
                "warnings": [], "hooks": [], "plugin": None}})
            continue
        out.append(row)
    return out


def hooks(home: Home, kind: str) -> list[dict]:
    """Every installed plugin's declared hook of ONE kind, resolved to its payload path."""
    if kind not in HOOK_KINDS:
        return []
    out: list[dict] = []
    for row in installed(home):
        v = row["verdict"]
        pid = row["id"]
        if not v["ok"]:
            out.append({"kind": kind, "name": pid, "target": "", "path": None, "plugin": pid,
                        "error": "; ".join(v["errors"]) or f"{pid}: manifest is invalid"})
            continue
        for h in v["hooks"]:
            if h["kind"] != kind:
                continue
            payload = plugins_dir(home) / pid / h["target"] if h["target"] else None
            present = payload is not None and payload.exists()
            out.append({"kind": kind, "name": h["name"], "target": h["target"],
                        "path": payload if present else None, "plugin": pid,
                        "error": None if present else
                        f"{pid}: hook {h['name']!r} targets {h['target']!r}, which is absent"})
    return out
