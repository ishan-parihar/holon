"""`holon brief` command: unified deterministic cold-start context compiler.

Thin L4 read-only CLI wiring delegating to `holon.capabilities.brief` (L1).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from holon.capabilities import brief as brief_mod
from holon.cli._core import _out, arg, command


@command(
    "brief",
    "any",
    "compile a budgeted cold-start context brief for board, ceo, hod, or emp (read-only)",
    arg("--auto-detect-cwd", dest="auto_cwd", default=None, help="infer altitude and scope from directory path"),
    arg("--altitude", dest="altitude", choices=("board", "ceo", "hod", "emp"), default=None, help="target altitude"),
    arg("--scope", dest="scope", default=None, help="scope (e.g. holding, career-pipeline, career-pipeline:P-001)"),
    arg("--budget", dest="budget", type=int, default=16000, help="max chars"),
    arg("--task-hint", dest="task_hint", default=None, help="optional task focus line"),
    arg("--format", dest="fmt", choices=("md", "json"), default="md", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_brief(args, k):
    cwd = args.auto_cwd
    if cwd is None and (args.altitude is None or args.scope is None):
        cwd = os.getcwd()
    res = brief_mod.compile_brief(
        Path(k.home.root),
        altitude=args.altitude,
        scope=args.scope,
        budget_chars=args.budget,
        cwd=cwd,
        task_hint=args.task_hint,
    )
    if args.fmt == "json":
        _out(args, res, json.dumps(res, indent=2, sort_keys=True))
    else:
        _out(args, res, res["markdown"].rstrip())
    return 0
