"""`holon brief` command: unified deterministic cold-start context compiler.

Thin L4 read-only CLI wiring. v2 (`compile_brief_v2`) renders the 3-altitude
BriefPayload — `ceo`/`hod`/`employee` — with live telemetry assembled by
`holon.execution.brief_context` (L2). `compile_brief` (v1) remains for callers
that imported it.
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
    "compile a budgeted cold-start brief v2 for ceo, hod (--dept), or employee (--process) "
    "(read-only; --format md|json)",
    arg("--auto-detect-cwd", dest="auto_cwd", default=None, help="infer altitude and scope from directory path"),
    arg("--altitude", dest="altitude", choices=("board", "ceo", "hod", "emp", "employee"), default=None, help="target altitude"),
    arg("--scope", dest="scope", default=None, help="scope (e.g. holding, venture:oss-growth, oss-growth:PR-003)"),
    arg("--dept", dest="dept", default=None, help="department/venture slug for hod altitude"),
    arg("--process", dest="process", default=None, help="owned PR-* process id for employee altitude"),
    arg("--budget", dest="budget", type=int, default=None, help="max chars (default: 16000 ceo / 14000 hod / 10000 employee)"),
    arg("--task-hint", dest="task_hint", default=None, help="optional task focus line"),
    arg("--format", dest="fmt", choices=("md", "json"), default="md", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_brief(args, k):
    home = Path(k.home.root)
    # Resolve scope the same way the compiler will, so the L2 collector reads the
    # right shard; `compile_brief_v2` re-resolves identically and stays authoritative.
    cwd = args.auto_cwd
    if cwd is None and (not args.altitude or not (args.scope or args.dept)):
        cwd = os.getcwd()
    alt_hint = args.altitude
    proc = (args.process or "").strip() or None
    if proc:
        alt_hint = "employee"
    det_slug = det_proc = None
    if cwd is not None and (not alt_hint or not (args.scope or args.dept)):
        try:
            det_alt, det_scope = brief_mod.detect_altitude_from_cwd(home, cwd)
            det_slug, det_proc = brief_mod._parse_scope(det_scope)
            alt_hint = alt_hint or det_alt
        except Exception:
            pass
    slug = det_slug
    for raw in (args.dept, args.scope):
        if raw:
            s_slug, s_proc = brief_mod._parse_scope(raw)
            slug = s_slug or slug
            if s_proc:
                proc = proc or s_proc
    alt = {"emp": "employee", "board": "ceo"}.get(str(alt_hint or "ceo").lower(),
                                              str(alt_hint or "ceo").lower())
    if proc:
        alt = "employee"
    scope_label = brief_mod._scope_label_for(home, slug, args.scope)

    ctx = {}
    try:
        from holon.execution import brief_context
        ctx = brief_context.collect_brief_context(
            home, altitude=alt, scope_label=scope_label,
            dept_slug=slug, process_id=proc if alt == "employee" else None)
    except Exception:
        ctx = {}

    res = brief_mod.compile_brief_v2(
        home,
        altitude=args.altitude,
        scope=args.scope,
        dept=args.dept,
        process=args.process,
        budget_chars=args.budget,
        cwd=cwd,
        task_hint=args.task_hint,
        ctx=ctx,
    )
    if args.fmt == "json":
        _out(args, res, json.dumps(res, indent=2, sort_keys=True, default=str))
    else:
        _out(args, res, res["markdown"].rstrip())
    return 0
