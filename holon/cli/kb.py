"""`holon` knowledge bases commands.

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

# ── knowledge bases (holon/capabilities/kb.py; plan docs/plans/2026-10-19-holon-knowledge-layer.md) ──
@command("kb seed", "chair",
         "create a knowledge base from a blueprint, bound to a department or to the organization",
         arg("blueprint", help="a catalog or built-in blueprint name"), arg("slug"),
         arg("--dept", help="the department slug or id; omit, or `org`, for the organization's own KB "
                            "(readable by every employee, writable by the Chair)"))
def cmd_kb_seed(args, k):
    from holon.capabilities import kb
    r = kb.seed(k, args.principal, args.blueprint, args.slug, args.dept)
    bound = f"dept {r['dept']}" if r["dept"] else "the organization (every employee reads, only you write)"
    _out(args, r, f"seeded kb/{r['slug']} from {r['blueprint']}, bound to {bound} ({r['commit']})")

@command("kb list", "any", "the knowledge bases you can see", mutates=False)
def cmd_kb_list(args, k):
    from holon.capabilities import kb
    rows = kb.listing(k, args.principal)
    _out(args, rows, "\n".join(f"{s:<24} dept {(e['dept'] or 'org'):<14} {e['blueprint']}" for s, e in sorted(rows.items()))
         or "no knowledge bases")

@command("kb run", "any", "one genome verb in a knowledge base: kb run SLUG VERB [ARGS...]",
         arg("slug"), arg("verb", help="find, view, ask, wake, show, lint, new, move, set or link"),
         arg("tokens", nargs=argparse.REMAINDER, help="the verb's own arguments"))
def cmd_kb_run(args, k):
    from holon.capabilities import kb
    # The verb's text is the deliverable, so it is the TEXT rendering of the row — but it goes
    # through `_out`, so `--json` gives a caller a field it can parse instead of raw prose on
    # stdout (which is what `print(..., end="")` did, in both modes).
    text = kb.run(k, args.principal, args.slug, args.verb, args.tokens)
    _out(args, {"text": text}, text)

@command("kb blueprint draft", "employee", "draft a blueprint from a base; it seeds nothing until the Chair promotes it",
         arg("name"), arg("--base", required=True, help="the built-in or catalog blueprint to start from"))
def cmd_kb_draft(args, k):
    from holon.capabilities import kb
    r = kb.draft(k, args.principal, args.name, args.base)
    _out(args, r, f"drafted {r['draft']}: {'passes' if r['pass'] else 'fails'} blueprint check ({r['message']})")

@command("kb blueprint check", "employee", "genome blueprint check on a draft or a catalog blueprint",
         arg("name"), mutates=False)
def cmd_kb_check(args, k):
    from holon.capabilities import kb
    r = kb.check(k, args.principal, args.name)
    _out(args, r, f"{r['blueprint']}: {'passes' if r['pass'] else 'fails'} ({r['message']})")

@command("kb blueprint promote", "chair", "promote a passing draft into the catalog: the Chair's ruling", arg("name"))
def cmd_kb_promote(args, k):
    from holon.capabilities import kb
    r = kb.promote(k, args.principal, args.name)
    _out(args, r, f"promoted {r['promoted']} to the catalog")

