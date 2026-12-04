"""`holon` the architecture index commands.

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

@command("ad index", "chair", "rebuild the architecture index from the corpus (the ledger, the design "
         "records, the decisions): refuses to complete while a ledger row names a test the suite does "
         "not carry", mutates=True)
def cmd_ad_index(args, k):
    from holon.capabilities import ad
    r = ad.build(k)
    _out(args, r, f"indexed {r['findings']} findings, {r['records']} design records, "
                  f"{r['decisions']} decisions, {r['guards']} guards -> {r['db']}")

@command("ad find", "any", "search the organization's findings, decisions and design records by topic",
         arg("query", nargs="+", help="words to search for; quote a phrase"), mutates=False)
def cmd_ad_find(args, k):
    from holon.capabilities import ad
    hits = ad.find(k, " ".join(args.query))
    if not hits:
        # `_out`, not `print`: a caller that asked for `--json` and got this sentence on stdout had
        # to treat a prose line as a failed parse, while every other empty result on this CLI
        # answers `[]`. One shape for "nothing matched", whatever the surface.
        _out(args, hits, "no findings, decisions or records match; `holon ad index` builds the index")
        return
    _out(args, hits, "\n".join(f"- [{h['source']}] {h['text']}" for h in hits))

@command("ad show", "any", "one finding, decision or design record by id",
         arg("id", help="an area (findings), an AD id, or a record's file stem"), mutates=False)
def cmd_ad_show(args, k):
    from holon.capabilities import ad
    r = ad.show(k, args.id)
    if r is None:
        # A MISS IS A FAILURE. This printed to stdout and returned None, which `main` turns into
        # exit 0 — so an agent read a successful lookup of nothing, in `--json` mode too. The
        # resolver's own sibling (`capability show`) raises, and this now matches it.
        raise ValueError(f"nothing carries the id {args.id!r}")
    if r["kind"] == "findings":
        _out(args, r, "\n".join(f"- [{row['area']}] {row['defect'][:400]}" for row in r["rows"]))
    else:
        _out(args, r, f"{r.get('id')}: {r.get('title')} ({r.get('status')})")

