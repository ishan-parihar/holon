"""`holon` the instance's own configuration (holon.toml) commands.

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

from holon.cli._core import EXPORTED_HOLON, _out, arg, command

@command("config show", "chair", "the effective configuration: every key, its value, and whether holon.toml "
         "sets it or the kernel's default applies", mutates=False)
def cmd_config_show(args, k):
    from holon.execution import config as config_mod
    value = config_mod.read(k.home)
    _out(args, value,
         "\n".join(f"[{section}] {key} = {row['value']!r} ({row['source']})"
                   for section, row in sorted(value["sections"].items())
                   for key, row in sorted(row.items()) if row["type"] != "table"))

@command("config set", "chair", "set one configuration key in holon.toml (the value is typed by the "
         "value already in force, and the file is re-parsed before the change is accepted)",
         arg("section"), arg("key"), arg("value", help="the new value: a number, true/false, "
                                           "a JSON list, or text"))
def cmd_config_set(args, k):
    from holon.execution import config as config_mod
    try:
        r = config_mod.set_key(k.home, args.section, args.key, args.value)
    except config_mod.ConfigError as e:
        raise ValueError(str(e)) from e
    _out(args, r, f"[{r['section']}] {r['key']} = {r['value']!r} (was {r['previous']!r})")

@command("skill fork", "chair", "copy a skill (or one file) into the instance or --dept layer to tailor it",
         arg("name"), arg("--file", path=True), arg("--dept"))
def cmd_skill_fork(args, k):
    written = k.skills.fork(args.name, args.dept, args.file)
    # ADMISSION GATE (wave B): a forked skill is a modified addition — the copies are checked
    # before they are reported written.
    from holon.integrity import admit as _admit
    for p in written:
        v = _admit.gate_path(k, Path(p), kind="skill", skip_smoke=True)
        if not v.get("ok"):
            first = (v.get("findings") or [{}])[0]
            raise _admit.AdmitError(v.get("findings") or [],
                                    f"skill admission refused for {p}: {first.get('message')}")
    _out(args, [str(p) for p in written], "\n".join(f"forked {p}" for p in written) or "already tailored")

@command("skill promote", "chair",
         "distill a department's own skill into the organization layer, where every department "
         "resolves it (the upward half of `skill fork`)",
         arg("name"), arg("--dept", required=True), arg("--force", action="store_true",
                                                        help="replace the organization layer's copy"))
def cmd_skill_promote(args, k):
    written = k.skills.promote(args.name, args.dept, args.force)
    from holon.integrity import admit as _admit
    for p in written:
        v = _admit.gate_path(k, Path(p), kind="skill", skip_smoke=True)
        if not v.get("ok"):
            first = (v.get("findings") or [{}])[0]
            raise _admit.AdmitError(v.get("findings") or [],
                                    f"skill admission refused for {p}: {first.get('message')}")
    _out(args, {"name": args.name, "dept": args.dept, "written": [str(p) for p in written]},
         "\n".join(f"promoted {p}" for p in written)
         + f"\nevery department now resolves {args.name} from the organization layer"
           f" (distilled from {args.dept})")

@command("skill audit", "any",
         "the distillation queue: skills tailored in more than one department, and whether the "
         "organization layer already carries them (the redundancy `cap audit` cannot see)",
         mutates=False)
def cmd_skill_audit(args, k):
    rows = k.skills.duplicates()
    lines = [f"  {r['name']:<28} {r['kind'] or '?':<10} {', '.join(r['depts'])}"
             + ("  [org layer carries it]" if r["org"] else "  -> holon skill promote "
                                                           f"{r['name']} --dept {r['depts'][0]}")
             for r in rows]
    _out(args, rows, f"{len(rows)} skill(s) tailored in more than one department\n"
                     + ("\n".join(lines) if lines else "  nothing is duplicated across departments"))

@command("skill new", "chair", "scaffold a new skill in the instance (or --dept) layer", arg("name"),
         arg("--kind", required=True, choices=list(vocab.SKILL_KINDS)), arg("--description", required=True),
         arg("--roles"), arg("--dept"))
def cmd_skill_new(args, k):
    p = k.skills.new(args.name, args.kind, args.description, args.roles.split(",") if args.roles else None, args.dept)
    # ADMISSION GATE (wave B): a skill is instructions a body will follow; its frontmatter is
    # checked before it is reported created (the scaffold's own template should always pass —
    # a failure here means the template or the name validation drifted).
    from holon.integrity import admit as _admit
    v = _admit.gate_path(k, p, kind="skill", skip_smoke=True)
    if not v.get("ok"):
        first = (v.get("findings") or [{}])[0]
        raise _admit.AdmitError(v.get("findings") or [],
                                f"skill admission refused: {first.get('message')}")
    _out(args, {"path": str(p)}, f"created {p}")

@command("skill check", "any", "validate every skill (frontmatter, links, roles)", arg("--dept"), mutates=False)
def cmd_skill_check(args, k):
    problems = k.skills.check(args.dept, list(vocab.ROLES))
    _out(args, {"problems": problems}, "\n".join(problems) or f"{len(k.skills.names(args.dept))} skills ok")
    return 1 if problems else 0

@command("skill export", "chair", "write resolved, rendered skills to a directory a harness loads skills from",
         arg("--to", required=True, path=True), arg("--name", action="append"), arg("--dept"))
def cmd_skill_export(args, k):
    # exported skills serve every instance and run: `$HOLON` is the kernel command each run exports, and
    # pull-mode sessions fall back to `holon` on PATH with HOLON_HOME set
    # registered: when a verified skill change lands, the kernel refreshes this directory too
    out = k.export_skills(Path(args.to).expanduser(), {"holon": EXPORTED_HOLON}, args.name or None, args.dept)
    _out(args, [str(p) for p in out], "\n".join(f"exported {p}" for p in out))

@command("contract schemas", "any", "the result contract as JSON Schemas (--write DIR to publish)",
         arg("--write", metavar="DIR", path=True), arg("--stage", choices=list(vocab.STAGES)), mutates=False)
def cmd_contract_schemas(args, k):
    from holon.core import contract
    stages = [args.stage] if args.stage else list(vocab.STAGES)
    if args.write:
        # **A READ-ONLY CONNECTION MUST NOT WRITE, INCLUDING TO A PATH IT NAMES.** This command is
        # `mutates=False` because its default branch is a pure read, and `--mode ro` therefore let
        # the WHOLE command through -- including `--write`, which does `mkdir` plus `write_text` on
        # a caller-named directory. Measured 2026-11-16: an employee key with `--mode ro` wrote 7
        # schema files, while the MCP fence blocks this same command for exactly this hazard -- so
        # the CLI door was wider than the broker's for one risk. Refusing the write HERE rather
        # than flipping `mutates=True` follows `charter authority`: a read-only agent must still be
        # able to READ the schemas, and refusing the whole command would take that away.
        if k.readonly:
            raise PermissionError("--mode ro: --write publishes files; drop --mode ro to write them")
        d = Path(args.write)
        d.mkdir(parents=True, exist_ok=True)
        for s in stages:
            (d / f"{s}-result.schema.json").write_text(contract.schema_text(s))
        _out(args, {"written": [str(d / f"{s}-result.schema.json") for s in stages]}, f"wrote {len(stages)} schemas")
        return
    _out(args, {s: contract.json_schema(s) for s in stages})

