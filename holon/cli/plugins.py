"""`holon` plugins commands.

Split from holon/cli.py on 2026-12-04 (plan row W1-3): the single 5,775-line
module became a package so each domain's commands live beside each other.
The plumbing (registry, output, idempotency, human rows) stays in `_core`;
only the names this domain actually uses are imported.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from holon import __version__
from holon.core import vocab
from holon.core.paths import Home, HomeNotSet

from holon.cli._core import _out, arg, command

# ── plugins (holon/capabilities/plugins.py; plan docs/plans/2026-12-02-remaining-gaps-outline.md W3-1) ──
# The lifecycle has a module and no door, so a plugin could be added by a script and by nothing
# else: the surface an agent reaches (`holon plugin ...`) was the one part of W3-1 that did not
# exist. Every verb is one call into the module — the module is the lifecycle, this is its CLI.
@command("plugin list", "any", "the plugins installed here, and what each one hooks", mutates=False)
def cmd_plugin_list(args, k):
    from holon.capabilities import plugins
    rows = plugins.installed(k.home)
    if not rows:
        return _out(args, rows, "no plugins installed")
    lines = [f"{r.get('id')}: {r.get('version')} [{r.get('kind')}]" for r in rows]
    _out(args, rows, "\n".join(lines))

def _admit_plugin(k, source) -> None:
    """Run the universal admission battery over a plugin directory before install (wave B).

    The manifest plus every script/hook payload the plugin ships is checked; a plugin is
    code the kernel will run, so it is held to the same bar as a department script. The
    rehearsal `plugins.add` already performs covers health; this covers the bytes.
    """
    from holon.integrity import admit as _admit
    src = Path(source)
    if not src.is_dir():
        return                      # plugins.add reports the missing dir itself
    targets = [src / "holon.plugin.toml"] if (src / "holon.plugin.toml").exists() else []
    targets += [p for p in sorted(src.rglob("*"))
                if p.is_file() and p.suffix in (".py", ".sh", ".bash")][:50]
    findings: list[dict] = []
    for t in targets:
        v = _admit.gate_path(k, t, kind="plugin" if t.name == "holon.plugin.toml" else "script")
        findings.extend(v.get("findings") or [])
    if any(f.get("severity") == "error" for f in findings):
        first = next(f for f in findings if f.get("severity") == "error")
        raise _admit.AdmitError(findings,
                                f"plugin admission refused: {first.get('message')} "
                                f"({first.get('error_code')}) — re-check with `holon admit "
                                f"{src} --json`")


@command("plugin add", "chair", "install a plugin from a directory carrying holon.plugin.toml",
         arg("source", help="the plugin's directory"))
def cmd_plugin_add(args, k):
    from holon.capabilities import plugins
    _admit_plugin(k, args.source)
    r = plugins.add(k.home, args.source, __version__)
    _out(args, r, f"installed {r['installed']}: {r.get('version')} hooks {', '.join(h.get('name', h.get('kind', '?')) if isinstance(h, dict) else str(h) for h in (r.get('hooks') or []))}"
                   + (f" (health: {r['health']['why']})" if r.get("health") else ""))

@command("plugin remove", "chair", "remove a plugin; keep its directory rather than deleting it",
         arg("id"), arg("--keep", action="store_true", help="keep the plugin directory on disk"))
def cmd_plugin_remove(args, k):
    from holon.capabilities import plugins
    r = plugins.remove(k.home, args.id, keep=args.keep)
    _out(args, r, f"removed {r['removed']}" + (f" (directory kept: {r['backup']})" if r.get("backup") else ""))

@command("plugin upgrade", "chair", "upgrade a plugin from a directory carrying holon.plugin.toml",
         arg("id"), arg("source", help="the new version's directory"))
def cmd_plugin_upgrade(args, k):
    from holon.capabilities import plugins
    _admit_plugin(k, args.source)
    r = plugins.upgrade(k.home, args.id, args.source, __version__)
    _out(args, r, f"upgraded {r['installed']} to {r.get('version')}")

@command("plugin check", "any", "every installed plugin against its manifest's contract", mutates=False)
def cmd_plugin_check(args, k):
    from holon.capabilities import plugins
    r = plugins.check(k.home, __version__)
    _out(args, r, f"{len(r.get('plugins') or [])} plugin(s): "
                   + (", ".join(r.get("errors") or []) or "all pass their contract"))

@command("plugin decompose", "chair", "the plugins past the monolith thresholds, named for splitting", mutates=False)
def cmd_plugin_decompose(args, k):
    from holon.capabilities import plugins
    r = plugins.decompose(k.home)
    _out(args, r, "\n".join(f"{c['id']}: {c['why']}" for c in r.get("candidates") or [])
           or "no plugin past the decompose thresholds")

@command("plugin inspect", "any", "inspect one installed plugin's skills, scripts, hooks, and panes",
         arg("id"), mutates=False, readonly=True)
def cmd_plugin_inspect(args, k):
    from holon.capabilities import plugins
    r = plugins.inspect_plugin(k.home, args.id)
    lines = [
        f"{r['id']} v{r['version']} [{r['kind']}] ok={r['ok']}",
        f"  skills:  {', '.join(r['skills']) or '(none)'}",
        f"  scripts: {', '.join(r['scripts'][:12]) or '(none)'}",
        f"  hooks:   {len(r['hooks'])}  panes: {len(r['panes'])}",
    ]
    if r["health_cmd"]:
        lines.append(f"  health:  {r['health_cmd']}")
    _out(args, r, "\n".join(lines))


@command("plugin call", "employee", "invoke a declared action, script, or `health` on an installed plugin",
         arg("id"), arg("action"),
         arg("--arg", dest="call_args", action="append", default=[], help="argument passed through (repeatable)"))
def cmd_plugin_call(args, k):
    from holon.capabilities import plugins
    from holon.core import runtime_hooks
    from holon.execution import plane_bridge

    if not runtime_hooks.plane_hooks_installed():
        from holon.planes.runtime_wiring import install_plane_hooks
        install_plane_hooks()
    detail = plugins.inspect_plugin(k.home, args.id)
    cmds = detail.get("commands") if isinstance(detail.get("commands"), dict) else {}
    spec = cmds.get(args.action) if isinstance(cmds.get(args.action), dict) else {}
    declared_clause = spec.get("external_action_clause") or detail.get("external_action_clause")
    r = plane_bridge.gate_tool_invocation(
        k,
        event_kind="plugin_call",
        target_name=args.id,
        action=args.action,
        extra_args=list(args.call_args or []),
        declared_clause=declared_clause,
        repo_root=Path(detail["path"]),
        entry_rel_path=spec.get("target") if isinstance(spec, dict) else None,
        execute_fn=lambda: plugins.call_plugin(k.home, args.id, args.action, list(args.call_args or [])),
    )
    text = (r.get("stdout") or "").rstrip() or (r.get("stderr") or "").rstrip() or f"rc={r.get('rc')}"
    _out(args, r, text)
    return 0 if r.get("ok") else (r.get("rc") or 1)


@command("plugin consolidate", "chair", "duplicate hooks across skills, units and automations, grouped", mutates=False)
def cmd_plugin_consolidate(args, k):
    from holon.planes import registry
    r = registry.consolidate(k)
    _out(args, r, "\n".join(f"{kind}: {g}" for kind, groups in (r.get("rows") or {}).items()
                             for g in groups)
           or "no duplicate hook across the three registries")

