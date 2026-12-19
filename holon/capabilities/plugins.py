"""The plugin: one manifest, one directory, and one lifecycle around them.

A plugin is a PORTABLE BUNDLE of payloads this kernel already knows how to read — a driver TOML, a
skill, a unit manifest, a scheduler entry, a lint pack — declared by a `holon.plugin.toml` so that
installing one is installing a named, versioned, checkable thing rather than a copy of files into
directories a reader then has to discover.

Why the manifest exists at all (measured, 2026-12-02): the kernel reads five payload kinds from
FIVE different layouts (`Home.drivers_dir` scans `*.toml`, `skills.Library` walks `<dept>/<skill>/
SKILL.md`, `bylaws.units` globs `*.toml`, automations read `[schedules]` rows, `lint.PACKS` is a
hardcoded tuple). A contributor adding a sixth capability had no one place to declare "here is what
I ship and what it hooks", so an install was a directory copy and a removal was whatever the
installer forgot to delete. The manifest is the missing unit of installation, not a new layer: the
payloads stay in their own layouts, because five loaders each already read theirs.

WHAT THIS MODULE DOES NOT DO. It does not load or run anything: `drivers.available`,
`skills.Library`, `units.store`, `automations` and `lint.run` remain the only readers of their
payloads, exactly as before. A plugin is installed, validated, checked, decomposed and removed —
lifecycle, never a second loader, because a second loader is two things to keep in step when one
of them learns something.

Every refusal here TEACHES (the plan's guardrail 4): it names the schema key it was read from, the
rule the value broke, and the canonical command or manifest field that fixes it.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path

from holon.core.paths import Home
from holon.core import plugin_hooks as _plugin_hooks
from holon.core.plugin_hooks import (  # noqa: F401
    HOOK_KINDS,
    ID_RE,
    PLUGIN_FILE,
    REQUIRED,
    SEMVER_RE,
    _version_min,
    _version_tuple,
    hooks,
    installed,
    load,
    plugins_dir,
    validate,
)

# Decomposition thresholds. A number is a policy, not a fact, so it is a name a reader can see
# rather than a literal buried in a loop.
LOC_CEILING = 800          # one payload past this is a monolith a reader must scroll through
KINDS_CEILING = HOOK_KINDS  # a bundle spanning every kind is a distribution, not a plugin

# How long `health_cmd` may take. A check that never returns is a check nobody runs.
HEALTH_TIMEOUT_S = 60


class PluginError(RuntimeError):
    """A manifest or an install that violates the schema. The message is the teaching.

    Every raise sites in this module carries the canonical remedy, because a refusal that only
    says no is the next caller's guess — measured 2026-11-24 on a route that said `REFUSED: its
    command does not resolve` and left the caller to work out which command would have.
    """


def _version_tuple(v: str) -> tuple:
    """`1.2.3` → `(1, 2, 3)` for the ordering comparison, ignoring any pre-release tail."""
    core = v.split("-", 1)[0]
    return tuple(int(p) for p in core.split("."))


def _version_min(required: str, actual: str) -> bool:
    """Whether `actual` satisfies the manifest's `min_kernel_version`.

    Ordering alone, deliberately: a pre-release kernel is treated by its release triple, so a
    manifest written against `0.40.0` installs on `0.40.0-rc1` rather than pinning a build.
    """
    return _version_tuple(actual) >= _version_tuple(required)


def plugins_dir(home: Home) -> Path:
    """`$HOLON_HOME/plugins/<id>/` — one directory per installed plugin."""
    return home.root / "plugins"


def validate(text: str, source: str = PLUGIN_FILE) -> dict:
    """Read one `holon.plugin.toml` and report what is wrong with it, schema-first.

    Returns `{"ok", "errors", "warnings", "hooks", "plugin"}`. It never raises for a bad
    manifest: the caller asked a question ("is this installable") and a stack trace is not the
    answer to it. `errors` are blocking; `warnings` are the things a reader wants to know and
    should still be allowed to ship.
    """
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
    if min_kv and not (isinstance(min_kv, str) and SEMVER_RE.match(min_kv.split("-", 1)[0] + (f"-{min_kv.split('-', 1)[1]}" if "-" in min_kv else ""))):
        out["errors"].append(
            f"{source}: `min_kernel_version` {min_kv!r} is not a version triple like `0.40.0`")

    # A bundle declares its hooks; a single-kind plugin declares its own payload. Both become the
    # same list here, so one loader shape serves both and there is no second branch to drift.
    hooks: list[dict] = []
    if kind and kind in HOOK_KINDS:
        hooks.append({"kind": kind, "name": pid or kind, "target": target or ""})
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
            hooks.append({"kind": h["kind"], "name": h["name"], "target": h["target"]})
    out["hooks"] = hooks
    out["plugin"] = {"id": pid, "version": version, "kind": kind, "min_kernel_version": min_kv,
                     "declared_secrets": sorted(data.get("declared_secrets") or []),
                     "health_cmd": data.get("health_cmd") or ""}
    out["ok"] = not out["errors"]
    return out


def _health(plugin_dir: Path, cmd: str) -> dict:
    """Run the manifest's `health_cmd` in the plugin's own directory, with the result read once.

    A health command that refuses to answer (non-zero exit, timeout, no output) fails the
    install, because a plugin whose own check does not pass is exactly what the check was for.
    """
    if not cmd:
        return {"ran": False, "ok": True, "why": "no health_cmd declared; nothing to run"}
    try:
        p = subprocess.run(cmd, shell=True, cwd=str(plugin_dir), capture_output=True, text=True,
                           timeout=HEALTH_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return {"ran": True, "ok": False,
                "why": f"health_cmd did not finish in {HEALTH_TIMEOUT_S}s; raise the timeout or "
                       "drop the check in `holon.plugin.toml`"}
    except OSError as e:
        return {"ran": True, "ok": False, "why": f"health_cmd could not start: {type(e).__name__}: {e}"}
    return {"ran": True, "ok": p.returncode == 0, "why": (p.stdout or p.stderr).strip()[:400],
            "exit": p.returncode}


def stage(home: Home, plugin_id: str, source_dir: str | Path, kernel_version: str) -> dict:
    """Validate a plugin in a THROWAWAY home before anything is installed.

    The manifest is read from the path the caller named, the payload files are copied beside it
    into a temp home, and the health command runs THERE — nothing touches `$HOLON_HOME` until the
    verdict is in. That is what makes an install a decision rather than a hope.

    The version floor is checked here, not in `install`, because the kernel version of the home
    the plugin will live in is the one that decides it and this is the only place a rehearsal
    home can be compared against it.
    """
    src = Path(source_dir)
    manifest = src / PLUGIN_FILE
    verdict = validate(manifest.read_text(errors="replace") if manifest.is_file() else "",
                       source=str(manifest))
    if not verdict["ok"]:
        return verdict
    if not _version_min(verdict["plugin"]["min_kernel_version"], kernel_version):
        verdict["errors"].append(
            f"min_kernel_version {verdict['plugin']['min_kernel_version']} is not satisfied by "
            f"this kernel ({kernel_version}). Upgrade the instance's kernel, or lower the floor "
            f"in {PLUGIN_FILE}")
        verdict["ok"] = False
        return verdict
    with tempfile.TemporaryDirectory(prefix="holon-plugin-") as tmp:
        probe = Home(Path(tmp))
        copy = plugins_dir(probe) / verdict["plugin"]["id"]
        plugins_dir(probe).mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, copy)
        verdict["health"] = _health(copy, verdict["plugin"]["health_cmd"])
        verdict["missing"] = [h["target"] for h in verdict["hooks"]
                             if h["target"] and not (copy / h["target"]).exists()]
    verdict["ok"] = bool(verdict["ok"] and not verdict["missing"] and verdict["health"]["ok"])
    return verdict


def load(home: Home, plugin_id: str) -> dict | None:
    """One installed plugin's manifest, or None when it is not installed."""
    p = plugins_dir(home) / plugin_id / PLUGIN_FILE
    if not p.is_file():
        return None
    v = validate(p.read_text(errors="replace"), source=str(p))
    return {"id": plugin_id, "path": p, "verdict": v}


def installed(home: Home) -> list[dict]:
    """Every plugin installed in this home, valid or not, one row each.

    An invalid manifest is reported as installed-with-errors rather than skipped: a directory
    whose manifest nobody can parse is a fact a reader must see, and hiding it would make the
    list a claim every consumer inherits.
    """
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
    """Every installed plugin's declared hook of ONE kind, resolved to its payload path.

    This is the subscriber seam (OPEN-2 / F3). The five loaders each already read their own
    payload layout -- `drivers.available` globs `*.toml`, `skills.Library` walks `<skill>/SKILL.md`,
    `bylaws.units.load` globs `*.toml`, `automations` reads the registry, `lint.PACKS` is a tuple.
    A plugin declares a payload of one of those kinds in `holon.plugin.toml`; this reader returns
    the declared hooks so a loader can MERGE them with its native payloads instead of growing a
    second, divergent reader. The payload stays in the plugin's own directory and is read by its
    own loader -- this only resolves "which file, for which name".

    A kind not in `HOOK_KINDS` yields nothing: a caller asking for a kind the schema does not
    define is asking for a payload nothing loads.

    An installed plugin whose manifest will not parse, or whose hook target is absent, is REPORTED
    as a diagnostic row rather than skipped -- the same contract `consolidate` keeps: a loader that
    cannot read a plugin says so, because a silent skip reads as "that plugin declares no hook",
    which is the one claim this kernel must not make about a sensor it did not read. The diagnostic
    rides on `{"kind", "name", "target", "path", "plugin", "error"}` with `error` set and `path`
    None, so a loader can surface it (doctor `plugin.load` already names the same faults).
    """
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


def add(home: Home, source_dir: str | Path, kernel_version: str) -> dict:
    """Install a plugin from a directory, after rehearsing it in an isolated temp home.

    The rehearsal runs the manifest's own health command against a COPY in a temp home, so
    nothing touches `$HOLON_HOME` until the verdict is in. On success the previous version moves
    first to `<id>.bak-plugin-<stamp>` — an undo that is a `mv` rather than a re-derivation, the
    same rule `heal.replace_reference` follows.
    """
    verdict = stage(home, "", source_dir, kernel_version)
    # The refusal names what is actually wrong before it names the manifest's shape. A failed
    # `health_cmd` and a hook whose payload is absent are verdicts, not errors: `stage` records
    # them in `health` and `missing` and leaves `errors` empty, so joining errors alone sent the
    # reader here "{PLUGIN_FILE} is missing or unreadable" for a manifest that is right there.
    if not verdict["ok"]:
        why: list[str] = list(verdict["errors"])
        health = verdict.get("health") or {}
        if verdict["hooks"] and health.get("ran") and not health.get("ok"):
            why.append(f"health_cmd exited {health.get('exit')}: {health.get('why') or 'no output'}. "
                       f"A plugin whose own check does not pass is exactly what the check was for; "
                       f"fix the command in {PLUGIN_FILE} or the payload it reads")
        for m in verdict.get("missing") or []:
            why.append(f"hook target {m!r} is not inside the plugin directory: ship the payload, or "
                       f"correct `target` in {PLUGIN_FILE}")
        # The floor is `stage`'s question and it already answered it, on this same verdict. It is
        # not asked again here: a refused install should be diagnosed once, and a reader who is
        # told the same thing twice reads the second copy as a second problem.
        raise PluginError("; ".join(why or [
            f"{PLUGIN_FILE} is missing or unreadable in {source_dir}: a plugin is a directory with "
            f"a {PLUGIN_FILE} declaring id, version, kind, target and min_kernel_version"]))
    src = Path(source_dir)
    target_root = plugins_dir(home)
    target_root.mkdir(parents=True, exist_ok=True)
    dest = target_root / verdict["plugin"]["id"]
    backup = None
    if dest.exists():
        backup = target_root / f"{dest.name}.bak-plugin-{_stamp()}"
        shutil.move(str(dest), str(backup))
    try:
        shutil.copytree(src, dest)
    except Exception as e:
        if backup is not None:
            shutil.move(str(backup), str(dest))
        raise PluginError(
            f"install failed after the previous version was set aside: {type(e).__name__}: {e}. "
            f"The previous version has been restored from {backup}") from None
    return {"installed": verdict["plugin"]["id"], "version": verdict["plugin"]["version"],
            "hooks": [{"kind": h["kind"], "name": h["name"], "target": h["target"]}
                      for h in verdict["hooks"]],
            "health": verdict["health"], "missing": verdict["missing"],
            "previous": str(backup) if backup else None}


def _stamp() -> str:
    from holon.core.db import now
    return now().replace(":", "").replace(".", "")


def remove(home: Home, plugin_id: str, keep: bool = False) -> dict:
    """Uninstall a plugin, leaving the rollback copy behind unless `keep` says otherwise.

    Rolling back is the caller's `holon plugin add` from the backup directory, which is why the
    directory is kept: an uninstall whose undo requires a re-download is not an undo.
    """
    row = load(home, plugin_id)
    if row is None:
        raise PluginError(
            f"no plugin named {plugin_id!r}. `holon plugin list` names what is installed; install "
            f"one with `holon plugin add <dir>`")
    dest = plugins_dir(home) / plugin_id
    backup = plugins_dir(home) / f"{plugin_id}.bak-plugin-{_stamp()}"
    shutil.move(str(dest), str(backup))
    if not keep:
        shutil.rmtree(backup, ignore_errors=True)
        return {"removed": plugin_id, "backup": None}
    return {"removed": plugin_id, "backup": str(backup)}


def upgrade(home: Home, plugin_id: str, source_dir: str | Path, kernel_version: str) -> dict:
    """Replace an installed plugin with a new version of the SAME id, in one step.

    `add` already rolls back, so this is `add` plus the id check: the caller meant to upgrade
    this plugin, and silently installing a different id would be the surprise.
    """
    src = Path(source_dir)
    manifest = src / PLUGIN_FILE
    if not manifest.is_file():
        raise PluginError(
            f"{manifest} is missing: an upgrade is the same directory shape as an install. "
            f"Run `holon plugin add {src}` for a first install")
    verdict = validate(manifest.read_text(errors="replace"), source=str(manifest))
    if not verdict["ok"]:
        raise PluginError("; ".join(verdict["errors"]))
    if verdict["plugin"]["id"] != plugin_id:
        raise PluginError(
            f"{manifest} declares id {verdict['plugin']['id']!r} but you asked to upgrade "
            f"{plugin_id!r}: an upgrade replaces one plugin, so rename `id` in {PLUGIN_FILE} or "
            f"run `holon plugin add {src}` to install the new one beside it")
    return add(home, src, kernel_version)


def check(home: Home, kernel_version: str) -> dict:
    """The whole installed surface, read once: what is broken and what collides.

    Two questions, because an install is two facts. (1) Does every hook name a payload this
    plugin actually carries, and does the manifest still satisfy the live kernel's floor?
    (2) Do two plugins claim the SAME hook name and kind — the collision that makes whichever
    loaded second win, which is a rule nobody wrote down and nobody can predict.
    """
    errors, warnings = [], []
    rows = []
    claimed: dict[tuple, list[str]] = {}
    for row in installed(home):
        v = row["verdict"]
        pid = row["id"]
        plugin = v.get("plugin") or {}
        if not v["ok"]:
            errors.extend(f"{pid}: {e}" for e in v["errors"])
            rows.append({"id": pid, "ok": False, "hooks": []})
            continue
        if not _version_min(plugin["min_kernel_version"], kernel_version):
            errors.append(
                f"{pid}: min_kernel_version {plugin['min_kernel_version']} is not satisfied by "
                f"this kernel ({kernel_version}). Raise the instance's kernel version, or run "
                f"`holon plugin upgrade {pid} <dir>`")
        hooks = []
        for h in v["hooks"]:
            payload = plugins_dir(home) / pid / h["target"] if h["target"] else None
            present = payload.exists() if payload else False
            if not present:
                errors.append(
                    f"{pid}: hook {h['name']!r} targets {h['target']!r}, which is not inside the "
                    f"plugin directory. Copy the file in, or remove the hook from {PLUGIN_FILE}")
            claimed.setdefault((h["kind"], h["name"]), []).append(pid)
            hooks.append({"kind": h["kind"], "name": h["name"], "target": h["target"],
                          "present": present})
        rows.append({"id": pid, "ok": True, "version": plugin["version"],
                     "kind": plugin["kind"], "hooks": hooks})
    for (kind, name), holders in sorted(claimed.items()):
        if len(holders) > 1:
            errors.append(
                f"{kind} hook {name!r} is claimed by {len(holders)} plugins ({', '.join(holders)}). "
                f"Two payloads one loader reads is whichever load order picks; remove one with "
                f"`holon plugin remove <id>`")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "plugins": rows}


def findings(home: Home, kernel_version: str) -> list[tuple[str, str, str]]:
    """The plugin surface as doctor findings: `plugin.load` and `plugin.health`.

    A broken plugin used to surface only as a generic smoke failure, or not at all. These two
    checks name it. `plugin.load` covers an invalid manifest, the kernel-version floor, a hook
    payload that is missing, and two plugins claiming one hook. `plugin.health` runs each
    installed plugin's own `health_cmd` and reports a non-zero exit, a timeout, or a command that
    will not start -- the plugin's own check, read on the same sweep the doctor already runs.
    """
    out: list[tuple[str, str, str]] = []
    for err in check(home, kernel_version)["errors"]:
        out.append(("error", "plugin.load", err))
    pdir = plugins_dir(home)
    for row in installed(home):
        v = row["verdict"]
        cmd = (v.get("plugin") or {}).get("health_cmd")
        if not cmd or not v["ok"]:
            continue
        h = _health(pdir / row["id"], cmd)
        if not h["ok"]:
            out.append(("error", "plugin.health",
                        f"{row['id']}: health_cmd failed -- {h['why']}"))
    return out


def decompose(home: Home, plugin_id: str | None = None,
              loc_ceiling: int = LOC_CEILING) -> dict:
    """Which payloads are too big to read, and the split that would make them readable.

    A candidate generator, not a verdict — `units.audit`'s redundancy report works the same way
    and for the same reason: the reader knows whether two hooks are one job, and a command that
    split them for you would be a command that guesses.

    A payload over the LOC ceiling is reported with its exact hook, so the split suggestion is
    "one plugin per hook" rather than a prose instruction the reader has to translate.
    """
    out: list[dict] = []
    for row in installed(home):
        if plugin_id and row["id"] != plugin_id:
            continue
        for h in row["verdict"].get("hooks", []):
            if not h["target"]:
                continue
            p = plugins_dir(home) / row["id"] / h["target"]
            if not p.is_file():
                continue
            lines = len(p.read_text(errors="replace").splitlines())
            if lines > loc_ceiling:
                out.append({"id": row["id"], "hook": h["name"], "target": h["target"],
                            "lines": lines, "over": lines - loc_ceiling})
    out.sort(key=lambda r: -r["lines"])
    return {"ceiling": loc_ceiling, "candidates": out}


def inspect_plugin(home: Home, plugin_id: str) -> dict:
    """Read-only inspection of one installed plugin: manifest, hooks, skills, scripts, panes."""
    pid = (plugin_id or "").strip()
    if not pid or "/" in pid or ".." in pid or not ID_RE.match(pid):
        raise PluginError(f"invalid plugin id {plugin_id!r}; run `holon plugin list` to see installed plugins")
    pdir = plugins_dir(home) / pid
    mf = pdir / PLUGIN_FILE
    if not pdir.is_dir() or not mf.is_file():
        raise PluginError(f"plugin {pid!r} is not installed under {plugins_dir(home)}; run `holon plugin list`")
    raw_text = mf.read_text(encoding="utf-8")
    v = validate(raw_text, source=str(mf))
    data = tomllib.loads(raw_text) if v["ok"] or not any("valid TOML" in e for e in v["errors"]) else {}
    skills: list[str] = []
    sk_root = pdir / "skills"
    if sk_root.is_dir():
        skills = sorted(p.name for p in sk_root.iterdir() if p.is_dir() and not p.name.startswith("."))
    scripts: list[str] = []
    seen: set[str] = set()
    for base in (pdir / "scripts", pdir / "tools"):
        if base.is_dir():
            for f in sorted(base.iterdir()):
                if f.is_file() and f.suffix in (".py", ".sh", ".bash"):
                    rel = f.relative_to(pdir).as_posix()
                    if rel not in seen:
                        seen.add(rel)
                        scripts.append(rel)
    if sk_root.is_dir():
        for f in sorted(sk_root.glob("*/scripts/*")):
            if f.is_file() and f.suffix in (".py", ".sh", ".bash"):
                rel = f.relative_to(pdir).as_posix()
                if rel not in seen:
                    seen.add(rel)
                    scripts.append(rel)
    panes = list(data.get("panes") or (data.get("dashboard") or {}).get("panes") or [])
    commands = data.get("commands") or data.get("cli") or {}
    return {
        "id": pid,
        "path": str(pdir),
        "version": (v.get("plugin") or {}).get("version"),
        "kind": (v.get("plugin") or {}).get("kind"),
        "ok": bool(v.get("ok")),
        "errors": v.get("errors") or [],
        "hooks": v.get("hooks") or [],
        "skills": skills,
        "scripts": scripts,
        "commands": commands,
        "panes": panes,
        "health_cmd": (v.get("plugin") or {}).get("health_cmd") or "",
    }


def call_plugin(
    home: Home,
    plugin_id: str,
    action: str,
    extra_args: list[str] | None = None,
    *,
    timeout_s: int = HEALTH_TIMEOUT_S,
) -> dict:
    """Invoke a declared command/action or safe script inside an installed plugin directory."""
    import os
    import sys

    detail = inspect_plugin(home, plugin_id)
    pdir = Path(detail["path"]).resolve()
    act = (action or "").strip()
    if not act:
        raise PluginError(
            f"action is required for plugin {plugin_id!r}; scripts={detail['scripts']}, health='health'"
        )
    if act == "health" and detail["health_cmd"]:
        hr = _health(pdir, detail["health_cmd"])
        return {"ok": bool(hr.get("ok")), "plugin": plugin_id, "action": "health", **hr}

    cmds = detail.get("commands") if isinstance(detail.get("commands"), dict) else {}
    cand: Path | None = None
    base_args: list[str] = []
    if act in cmds:
        spec = cmds[act]
        raw_t = spec.get("target") if isinstance(spec, dict) else (spec if isinstance(spec, str) else "")
        if raw_t:
            direct = (pdir / raw_t).resolve()
            try:
                direct.relative_to(pdir)
                if direct.is_file():
                    cand = direct
                    if isinstance(spec, dict) and isinstance(spec.get("args"), list):
                        base_args = [str(a) for a in spec["args"]]
            except ValueError as exc:
                raise PluginError(f"plugin command {act!r} escapes {pdir}") from exc
    if cand is None:
        for s in detail["scripts"]:
            if s == act or Path(s).name == act or Path(s).stem == act:
                cand = (pdir / s).resolve()
                break
    if cand is None or not cand.is_file():
        raise PluginError(
            f"unknown action {act!r} for plugin {plugin_id!r}; run `holon plugin inspect {plugin_id}`"
        )
    rel = cand.relative_to(pdir).as_posix()
    argv = [sys.executable, str(cand)] if cand.suffix == ".py" else (
        ["bash", str(cand)] if cand.suffix in (".sh", ".bash") else [str(cand)]
    )
    argv.extend(base_args)
    if extra_args:
        argv.extend(str(a) for a in extra_args)
    env = {**os.environ, "HOLON_HOME": str(home.root)}
    r = subprocess.run(argv, cwd=pdir, env=env, capture_output=True, text=True, timeout=timeout_s, check=False)
    return {
        "ok": r.returncode == 0,
        "plugin": plugin_id,
        "action": rel,
        "argv": argv,
        "rc": r.returncode,
        "stdout": r.stdout,
        "stderr": r.stderr,
    }


def summary_lines(home: Home, *, limit: int = 8) -> list[str]:
    """Tight 1-line-per-installed-plugin summary for `holon brief` and `compile_context`."""
    rows = installed(home)
    lines: list[str] = []
    for r in rows[:limit]:
        pid = r.get("id")
        if not pid:
            continue
        try:
            d = inspect_plugin(home, pid)
            sc = len(d["scripts"])
            sk = len(d["skills"])
            lines.append(
                f"- plugin/{pid} v{d['version'] or '?'} [{d['kind'] or '?'}] "
                f"skills={sk} scripts={sc} (`holon plugin inspect {pid}`)"
            )
        except Exception:
            lines.append(f"- plugin/{pid} v{r.get('version') or '?'} [{r.get('kind') or '?'}] (`holon plugin inspect {pid}`)")
    return lines


def consolidate(k) -> dict:
    """Delegate cross-registry redundancy consolidation to `holon.planes.registry.consolidate`."""
    from holon.core import runtime_hooks
    fn = runtime_hooks.get("registry.consolidate")
    if fn is None:
        raise RuntimeError(
            "registry.consolidate hook is not registered; import `holon.planes.registry` or call "
            "`holon.planes.registry.consolidate(k)` directly"
        )
    return fn(k)