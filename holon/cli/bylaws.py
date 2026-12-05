"""`holon` bylaws and governance (charter, skills) commands.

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

from holon.cli._core import AS, _me, _out, arg, command

# ── bylaws and governance ─────────────────────────────────────────────────
@command("charter authority", "any", "who may approve which grade (--set-for: Chair only)",
         arg("--set-for", help="approver to set: chair or emp:<id>"), arg("--task-class", default="*"),
         arg("--max-grade", default="G1"), arg("--reason", default="set by the Chair"),
         mutates=False)
def cmd_charter_authority(args, k):
    if args.set_for:
        # The one write on an otherwise-read command. `--mode ro` refused the WHOLE command before
        # this (the mutates default), so a read-only agent could not read the authority table at
        # all — the fix is to refuse the write HERE, not to let it through. An unguarded write on a
        # read-only connection surfaces as a raw `sqlite3.OperationalError` from deep inside
        # `set_authority`, which reads as a kernel fault rather than as the door doing its job.
        # The permission check comes FIRST: an employee who is refused for being an employee must
        # be told that, not that the connection is read-only. Both refuse; only one is the reason.
        if args.principal.kind != "chair":
            raise PermissionError("only the Chair sets authority")
        if k.readonly:
            raise PermissionError("--mode ro: the authority table is read-only here; drop --mode ro to set it")
        r = k.set_authority(args.set_for, args.task_class, int(args.max_grade.upper().lstrip("G")), args.reason)
        if not r["applied"]:
            print(f"widening needs approval: proposal {r['proposal']} -> {r['approver']}", file=sys.stderr)
    rows = k.org.authority_table()
    _out(args, rows, "\n".join(f"{r['approver']:<34} {r['task_class']:<16} up to G{r['max_grade']}  ({r['reason']})"
                               for r in rows))

@command("charter autonomy", "any", "effective autonomy policy per department (holon.toml [autonomy])",
         mutates=False)
def cmd_charter_autonomy(args, k):
    rows = [{"dept": d["slug"], **k.org.policy(d["slug"])} for d in k.org.depts()]
    org = {"dept": "(organization)", **k.org.policy()}
    _out(args, [org] + rows, "\n".join(
        f"{r['dept']:<16} {r['mode']:<11} widen→{r['widen_approver']:<6} earned≤G{r['auto_promote_cap']} "
        f"after {r['promote_after']}  verify trusted G0: {r['verify_sample_rate']:.0%} (trusted after "
        f"{r['trusted_after']})  audit {r['audit_sample_permille'] / 10:.0f}%" for r in [org] + rows))

def _skill_dept(args, k) -> str | None:
    if args.dept:
        return args.dept
    me = _me(args, k, required=False) if "as_" in args.__dict__ else None
    return k.org.employee(me)["dept"] if me else None

@command("skill list", "any", "skills available (an employee's own with --as)", AS, arg("--dept"),
         arg("--role", choices=list(vocab.ROLES), help="only skills for this role"),
         mutates=False)
def cmd_skill_list(args, k):
    dept = _skill_dept(args, k)
    rows = k.skills.catalog(dept, args.role)
    me = _me(args, k, required=False)
    if me:
        e = k.org.employee(me)
        mine = {"holon-employee", "holon-collaboration", "holon-memory"} | {f"holon-{r}" for r in e["roles"]} \
            | set(e["skills"] or [])
        rows = [m for m in rows if m["name"] in mine]
    _out(args, rows, "\n".join(f"{m['name']:<24} {m.get('kind', '?'):<10} {m['source']:<14} "
                               f"{','.join(m.get('roles') or [])}\n    {m.get('description', '')[:140]}" for m in rows)
         or "no skills")

@command("skill show", "any", "print a skill file", AS, arg("name"), arg("file", nargs="?", default="SKILL.md"),
         arg("--dept"), mutates=False)
def cmd_skill_show(args, k):
    layer, path = k.skills.resolve(args.name, args.file, _skill_dept(args, k))
    _out(args, {"layer": layer, "path": str(path), "text": path.read_text()}, path.read_text())

@command("skill path", "any", "where a skill file resolves", AS, arg("name"),
         arg("file", nargs="?", default="SKILL.md"), arg("--dept"), mutates=False)
def cmd_skill_path(args, k):
    layer, path = k.skills.resolve(args.name, args.file, _skill_dept(args, k))
    _out(args, {"layer": layer, "path": str(path)}, str(path))

@command("skill invoke", "any", "render a skill for an employee and record the use", AS, arg("name"),
         arg("file", nargs="?", default="SKILL.md"), arg("--dept"))
def cmd_skill_invoke(args, k):
    r = k.invoke_skill(args.name, args.file, _me(args, k, required=False), args.dept)
    _out(args, r, r["text"])

@command("skill evidence", "any", "what the runs that loaded a skill show: runs, verify failures, rework",
         arg("name"), arg("--dept"), mutates=False)
def cmd_skill_evidence(args, k):
    dept = _skill_dept(args, k)
    ev = k.skill_evidence(args.name, dept)
    if not ev["runs"]:
        return _out(args, ev, f"no run has loaded `{args.name}` yet — no evidence, not a clean bill")
    lines = [f"{args.name}: {ev['runs']} run(s) ({ev['done']} succeeded, {ev['failed']} failed), "
             f"{len(ev['verify_fails'])} verify failure(s), {len(ev['reworked'])} reworked"]
    lines += [f"  - verify fail {f['work']}: {f['note'][:200]}" for f in ev["verify_fails"][:8]]
    _out(args, ev, "\n".join(lines))

