"""`holon harness` commands: dynamic host probe and marker-wrapped shim installer.

Thin L4 CLI wiring delegating to `holon.planes.platform.harnesses` (L3).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from holon.cli._core import _out, arg, command
from holon.core.topology import TopologyPaths
from holon.planes.platform import harnesses


def _emit(args, payload: Any, fmt: str, text_lines: list[str]) -> int:
    text = json.dumps(payload, indent=2, sort_keys=True) if fmt == "json" else "\n".join(text_lines)
    _out(args, payload, text)
    return 0


@command(
    "harness status",
    "any",
    "probe configured adapters dynamically from adapters/*/driver.toml (read-only)",
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_harness_status(args, k):
    rows = harnesses.probe_harnesses()
    lines = []
    for r in rows:
        mem_note = "" if r.get("memory_isolated", True) else " [memory_isolated=false]"
        ver = r.get("version") or "-"
        lines.append(f"{r['id']:<18} {r['status']:<28} bin={r['binary']:<12} ver={ver}{mem_note}")
    return _emit(args, {"harnesses": rows}, args.fmt, lines or ["no adapters found"])


@command(
    "harness install-shims",
    "chair",
    "idempotently install marker-wrapped AGENTS.md and delegating adapter instruction shims",
    arg("--target", dest="target", default=None, help="single repo directory to install shims into"),
    arg("--all", dest="install_all", action="store_true", help="install shims across holding, ventures, services"),
    arg("--altitude", dest="altitude", default=None, help="override altitude label"),
    arg("--scope", dest="scope", default=None, help="override scope label"),
    arg("--dry-run", dest="dry_run", action="store_true", help="preview without writing files"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_harness_install_shims(args, k):
    home = Path(k.home.root)
    tp = TopologyPaths(home)
    targets: list[tuple[Path, str, str]] = []
    if args.target:
        tpath = Path(args.target)
        targets.append((tpath, args.altitude or "hod", args.scope or tpath.name))
    elif args.install_all:
        for ns, repo_root in sorted(tp.all_repos().items()):
            alt = "ceo" if ns == "holding" else "hod"
            sc = "holding" if ns == "holding" else ns.split(":", 1)[-1]
            targets.append((repo_root, args.altitude or alt, args.scope or sc))
    else:
        targets.append((home, args.altitude or "ceo", args.scope or "holding"))

    outputs = [
        harnesses.render_harness_shims(
            repo_root,
            altitude=alt,
            scope=sc,
            dry_run=args.dry_run,
        )
        for repo_root, alt, sc in targets
    ]
    lines = [
        f"{o['repo_root']} ({o['altitude']}:{o['scope']}) "
        + " ".join(f"{f['file']}:{'change' if f['changed'] else 'ok'}" for f in o["files"])
        for o in outputs
    ]
    return _emit(args, {"installed": outputs, "dry_run": args.dry_run}, args.fmt, lines)
