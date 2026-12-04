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

@command("plugin add", "chair", "install a plugin from a directory carrying holon.plugin.toml",
         arg("source", help="the plugin's directory"))
def cmd_plugin_add(args, k):
    from holon.capabilities import plugins
    r = plugins.add(k.home, args.source, __version__)
    _out(args, r, f"installed {r['installed']}: {r.get('version')} hooks {', '.join(r.get('hooks') or [])}"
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

@command("plugin consolidate", "chair", "duplicate hooks across skills, units and automations, grouped", mutates=False)
def cmd_plugin_consolidate(args, k):
    from holon.capabilities import plugins
    r = plugins.consolidate(k)
    _out(args, r, "\n".join(f"{kind}: {g}" for kind, groups in (r.get("rows") or {}).items()
                             for g in groups)
           or "no duplicate hook across the three registries")

