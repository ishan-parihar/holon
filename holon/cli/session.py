"""`holon enter <driver>` — governed interactive harness session (L4 wiring).

Thin CLI over `holon.execution.session`: compile the v2 brief, persist the
session artifacts under `var/sessions/`, launch the driver with `HOLON_*` env,
and enforce the guardrail wall on exit. The launch spec itself lives in
`adapters/<driver>/driver.toml [interactive]` — Law 2: no harness names here.
"""

from __future__ import annotations

import argparse
import json
import os

from holon.cli._core import _out, arg, command


# `extra` is argparse.REMAINDER: once `driver` is consumed, EVERYTHING after it
# lands there — including this command's own flags. The convention (same as
# `dept run`): holon flags may appear anywhere BEFORE a literal `--`; everything
# after `--` is the driver's argv, verbatim. `_split_passthrough` recovers the
# holon flags so `holon enter drv --altitude hod` reads the way it looks.
_ENTER_VALUE_FLAGS = {
    "--altitude": "altitude", "--dept": "dept", "--process": "process",
    "--scope": "scope", "--budget": "budget", "--workdir": "workdir",
    "--cwd": "cwd",
}
_ENTER_BOOL_FLAGS = {"--dry-run": "dry_run", "--print-brief": "print_brief"}


def _split_passthrough(extra: list[str]) -> tuple[dict, list[str]]:
    """Split REMAINDER into (holon-flag overrides, driver argv).

    Scans only up to the first literal `--`; `--flag=value` and `--flag value`
    forms both work. Anything unrecognized stays in the driver's argv.
    """
    overrides: dict = {}
    passthrough: list[str] = []
    i = 0
    while i < len(extra):
        tok = extra[i]
        if tok == "--":
            passthrough.extend(extra[i + 1:])
            break
        name, eq, inline = tok.partition("=")
        if name in _ENTER_VALUE_FLAGS and (eq or i + 1 < len(extra)):
            val = inline if eq else extra[i + 1]
            if not eq:
                i += 1
            overrides[_ENTER_VALUE_FLAGS[name]] = val
        elif name in _ENTER_BOOL_FLAGS:
            overrides[_ENTER_BOOL_FLAGS[name]] = True
        else:
            passthrough.append(tok)
        i += 1
    return overrides, passthrough


@command(
    "enter",
    "any",
    "launch a governed, logged interactive session in a harness driver "
    "(brief + policy.json + HOLON_* env + guardrail wall; spec lives in "
    "adapters/<driver>/driver.toml [interactive])",
    arg("driver", help="adapter/driver name (see `holon harness status`)"),
    arg("--altitude", dest="altitude", choices=("ceo", "hod", "employee", "emp", "board"),
        default=None, help="session altitude (default: auto-detect from cwd)"),
    arg("--dept", dest="dept", default=None, help="department/venture slug (hod altitude)"),
    arg("--process", dest="process", default=None, help="owned PR-* process (employee altitude)"),
    arg("--scope", dest="scope", default=None,
        help="explicit scope: holding | venture:<slug> | service:<slug>"),
    arg("--budget", dest="budget", type=int, default=None, help="brief char budget"),
    arg("--workdir", dest="workdir", default=None,
        help="child working directory (default: the scope's repo root)", path=True),
    arg("--cwd", dest="cwd", default=None,
        help="directory the altitude auto-detect reads (default: current dir)", path=True),
    arg("--dry-run", dest="dry_run", action="store_true",
        help="print the resolved argv/env/brief size and write nothing"),
    arg("--print-brief", dest="print_brief", action="store_true",
        help="print the compiled brief markdown and exit"),
    arg("extra", nargs=argparse.REMAINDER,
        help="extra argv appended to the driver command (after `--`)"),
    tier="core",
)
def cmd_enter(args, k):
    from holon.execution import session as sessions

    home = k.home.root
    overrides, extra = _split_passthrough(list(getattr(args, "extra", None) or []))
    for key, val in overrides.items():
        if key == "budget":
            try:
                val = int(val)
            except (TypeError, ValueError):
                print(f"holon enter: --budget needs an integer, got {val!r}")
                return 2
        setattr(args, key, val)
    cwd = getattr(args, "cwd", None) or os.getcwd()
    try:
        plan = sessions.plan_enter(
            home, args.driver,
            altitude=args.altitude, dept=args.dept, process=args.process,
            scope=args.scope, budget=args.budget, cwd=cwd,
            workdir=args.workdir, extra_args=extra)
    except sessions.EnterError as exc:
        print(f"holon enter: {exc}")
        return 2

    if args.print_brief:
        _out(args, plan.brief, plan.brief.get("markdown") or "")
        return 0
    if args.dry_run:
        rep = sessions.dry_run_report(plan)
        _out(args, rep, "\n".join([
            f"driver:      {rep['driver']}  (spec: {rep['spec_source']})",
            f"session:     {rep['session_id']}",
            f"altitude:    {rep['altitude']}  scope: {rep['scope']}"
            + (f"  dept: {rep['dept']}" if rep['dept'] else "")
            + (f"  process: {rep['process']}" if rep['process'] else ""),
            f"workdir:     {rep['workdir']}",
            f"guard_root:  {rep['guard_root'] or '(none — outside holon repos)'}",
            f"brief:       {rep['brief_chars']}/{rep['budget_chars']} chars "
            f"(mode={rep['brief_mode']})",
            f"argv:        {json.dumps(rep['argv'])}",
            f"env:         {json.dumps(rep['env'], sort_keys=True)}",
            "(dry-run: nothing written, nothing spawned)",
        ]))
        return 0

    if not plan.workdir.exists():
        print(f"holon enter: workdir does not exist: {plan.workdir}")
        return 2
    rec = sessions.execute_enter(home, plan)
    breaches = rec.get("guardrail_breaches") or []
    print(f"holon enter: session {rec['session_id']} driver={rec['driver']} "
          f"altitude={rec['altitude']} scope={rec['scope']} "
          f"exit={rec['exit_code']} duration={rec['duration_s']}s "
          f"breaches={len(breaches)}")
    print(f"  artifacts: {plan.session_dir}")
    if rec.get("error"):
        print(f"  error: {rec['error']}")
    for b in breaches[:10]:
        print(f"  breach: {b.get('change','?')} {b.get('rel','?')} [{b.get('rule','?')}]")
    # The child's exit code is the session's answer; guardrail breaches fail it.
    code = rec.get("exit_code")
    if breaches and not code:
        code = 3
    return int(code) if isinstance(code, int) else 1
