"""`holon` organization (departments, employees, intake) commands.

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

from holon.cli._core import (FORBIDDEN, NOTHING, _distribution_root, _grade, _out, _refuse,
                            _text_arg, arg, command)

# ── organization ──────────────────────────────────────────────────────────
@command("init", "chair", "create the instance, the executive department and the Chair key",
         arg("--rotate-chair-key", action="store_true", help="issue a new Chair key (the old one stops working)"))
def cmd_init(args, k):
    if not k.home.config_file.exists():
        k.home.config_file.write_text(
            "# holon instance config (docs/BYLAWS.md, docs/CONTRACT.md)\n[context]\nbudget_chars = 24000\n\n"
            "[planner]\nenforce_read_only = true\ntrust_harness_read_only = false\n\n"
            "[grading]\nnovelty_min_verified = 3\nsensitive_paths = []\n\n"
            "[autonomy]\n# supervised (safe default) | delegated | autonomous; keys below override the preset\n"
            "mode = \"supervised\"\n# verify_sample_rate = 0.2\n# [autonomy.dept.<slug>]\n# mode = \"delegated\"\n\n"
            "[memory]\npromotion_threshold = 2\n")
    # which checkout migrated this instance (I-04/H-09's silent half): doctor warns when the
    # running code comes from somewhere else — two checkouts, one launcher, was a live hazard.
    # `parents[1]` of this file is the `holon/` package, not the distribution, and doctor compares
    # against the distribution, so the two disagreed by one segment and every cold start warned
    # about a stale checkout that did not exist.
    root = _distribution_root()
    k.auth._put("code_root", str(root))
    path = k.auth.init_chair_key(rotate=args.rotate_chair_key)
    msg = f"holon initialized at {k.home.root}"
    if path:
        msg += f"\nChair key written to {path} (mode 0600). Keep it out of every agent's reach."
    _out(args, {"home": str(k.home.root), "chair_key": str(path) if path else None}, msg)

@command("status", "any", "what needs you, and how the organization is doing", mutates=False, readonly=True)
def cmd_status(args, k):
    counts = k.work.counts()
    mine = k.work.awaiting_approval(vocab.CHAIR)
    delegated = [a for a in k.work.awaiting_approval(None) if a["approver"] != vocab.CHAIR]
    needs = k.work.list(status="needs_input")
    data = {**counts, "awaiting_chair": len(mine), "awaiting_delegated": len(delegated), "needs_input": len(needs),
            "audit_samples": len(k.audit_samples()), "employees": len(k.org.employees()),
            "departments": len(k.org.depts()), "auth": "configured" if k.auth.configured else "OPEN (run holon init)"}
    # The balance reading (docs/design/2026-11-18-the-two-drives-in-tandem.md §4.1, remediation #2):
    # repair load against exploration debt, and the split they imply. It lives on THIS surface
    # because `status` is the one read surface with no exit code -- `doctor` returns 1 on an error,
    # and a reading that shares a gate with the error population is a reading the heartbeat acts
    # on. It is contained for the same reason: a source going away costs its own line, never the
    # command, and never the caller's exit code.
    try:
        from holon.integrity import balance
        data["balance"] = balance.reading(k)
        drives = balance.brief(data["balance"])
    except Exception as e:      # a report that cannot be computed is reported, not raised
        data["balance"] = None
        drives = f"drives: unreadable ({type(e).__name__}: {e})"
    # The heal surface (round-6 verified foundation): two readings the operator could
    # previously get only from raw SQL — how close each auto-fire is to its oscillation
    # escalation (`settings.heal_osc`, write-only until now), and how concentrated the
    # delegated approval queue is (one seat's backlog hiding behind a total). Contained
    # like the others: a bad read costs one line, never the command.
    try:
        from holon.execution import heal_status
        data["heal"] = heal_status.read(k, delegated)
        healing_line = heal_status.brief(data["heal"])
    except Exception as e:
        data["heal"] = None
        healing_line = f"heal: unreadable ({type(e).__name__}: {e})"
    # The variation ledger (docs/design/2026-11-18-the-two-drives-in-tandem.md §4.4, remediation
    # #5): what was tried, and what is still stated with nothing tried against it. It belongs on
    # THIS line because the balance reading's exploration-debt measure reads these two tables --
    # the number and the source it came from, on one surface. Contained separately from the
    # balance reading: a ledger that cannot be read must not cost the drives their line.
    try:
        from holon.execution import variation
        ledger = variation.brief(k)
    except Exception as e:      # a report that cannot be computed is reported, not raised
        ledger = f"variations: unreadable ({type(e).__name__}: {e})"
    _out(args, data, "\n".join([
        "work: " + (", ".join(f"{s}={n}" for s, n in sorted(counts["work"].items())) or "none"),
        "ready stages: " + (", ".join(f"{s}={n}" for s, n in sorted(counts["ready_stages"].items())) or "none"),
        f"awaiting YOUR approval: {len(mine)}   awaiting CEO/HOD approval: {len(delegated)}",
        f"needs your input: {len(needs)}   audit samples to judge: {data['audit_samples']}",
        f"organization: {data['departments']} departments, {data['employees']} employees · auth: {data['auth']}",
        drives, healing_line, ledger]))

@command("chair-channels", "any",
         "the Chair's channel refs ([chair] channels) — a runtime that fronts a channel runs Chair "
         "commands only for these identities (H8)", mutates=False, readonly=True)
def cmd_chair_channels(args, k):
    _out(args, {"channels": sorted(k.chair_channels())},
         "chair channels: " + (", ".join(sorted(k.chair_channels())) or "(none configured)"))

@command("digest", "chair", "what needs the Chair now, as structured rows: one per item, with the "
         "kind (decision/question/incident/notice), the id and the verb that resolves it. A "
         "channel renders these; it does not have to parse prose",
         arg("--all", action="store_true", help="everything owed, not only what the last digest covered"),
         mutates=False, readonly=True)
def cmd_digest(args, k):
    # The structured twin, readable. Measured live 2026-11-13: `digest_rows()` had NO
    # production caller -- it existed, it was tested, and nothing read it, so the Chair's
    # Telegram carried 36 prose lines with no button on any of them. A command is the
    # smallest thing that gives every renderer the same rows.
    #
    # CHAIR-ONLY, and that is the point: the digest is the Chair's inbox -- what the AOS
    # needs from THEM -- so an employee must not be able to read it. The adapter that draws
    # it runs as the Chair (it holds the Chair key, outside every sandbox), so it is not
    # locked out of the surface it draws.
    since = 0 if args.all else int(k._setting("notify_seq") or 0)
    rows = k.digest_rows(since)
    # "NOTHING NEEDS YOU" IS FALSE WHEN THE QUEUE IS FULL, AND THE CURSOR IS WHY. The digest is a
    # NOTIFICATION cursor -- "what is new since you last looked" -- and the adapters rely on that,
    # because a button per row is how the Chair acts. But the default view therefore goes quiet as
    # soon as the Chair has seen a row once, while the work it announced is still pending. Measured
    # live 2026-11-23: `holon status` said "awaiting YOUR approval: 246" and `holon digest` said
    # "nothing needs you" -- on the surface whose own help says it is "what needs the Chair now".
    #
    # A reader takes the sentence as "no decisions are waiting", which is the opposite of the truth,
    # and it is the exact shape as every wrong-cause defect here: a message whose literal meaning is
    # narrower than what it says. So the empty view names the queue it is not showing, through the
    # SAME derivation `holon status` uses, so the two surfaces cannot disagree about the count.
    if not rows:
        _mine = k.work.awaiting_approval(vocab.CHAIR)
        _tail = ""
        if _mine:
            # GET THE DIRECTION RIGHT. My first version said "`--all` shows what you have not
            # seen", which is BACKWARDS: `--all` sets the cursor to 0 and returns EVERYTHING owed,
            # seen or not (measured 2026-11-23: 525 rows), while the DEFAULT view is the
            # unseen-since-cursor one. Found by the round-100 external review, which then confirmed
            # the count. A sentence that names the wrong flag sends the Chair to the long list they
            # have already read.
            _tail = (f" ({len(_mine)} decision(s) are still waiting -- this view is what is NEW "
                     f"since you last looked; `holon digest --all` shows everything owed, and "
                     f"`holon status` counts the queue)")
        _out(args, rows, "nothing NEW needs you" + _tail)
        return
    _out(args, rows, "\n".join(r["text"] for r in rows))

@command("chair-check", "chair", "is this channel identity the Chair? the seam an inbound channel "
         "adapter resolves a sender through (H8)", arg("identity", metavar="<platform>:<id>"),
         mutates=False, readonly=True)
def cmd_chair_check(args, k):
    # ONE store and one rule. A channel adapter that kept its own list of who the Chair is
    # would be the R5 defect: two identity stores, and the adapter that applies the guard
    # reads neither. Measured live 2026-11-13: the Notion adapter checks its own
    # `chair_users` list while this seam sits unused. The rule lives here, in the kernel,
    # read by everyone.
    #
    # CHAIR-ONLY, so it is not an MCP tool at all: an employee cannot ask "is this identity
    # the Chair?" and learn the answer, and the adapter -- which IS the Chair -- still can.
    p = k.auth.channel_principal(args.identity)
    _out(args, {"identity": args.identity, "actor": p.kind, "chair": p.kind == "chair"},
         f"{args.identity}: {p.kind}")

@command("org", "any", "the org chart", mutates=False, readonly=True)
def cmd_org(args, k):
    out, lines = [], []
    for d in k.org.depts():
        emps = k.org.employees(d["slug"])
        out.append({**d, "employees": emps})
        lines.append(f"{d['slug']}  ({d['name']}, profile {d.get('profile') or '-'})"
                     + (f" — {d['mission']}" if d["mission"] else ""))
        for e in sorted(emps, key=lambda e: not e["is_head"]):
            lines.append(f"  {'HOD ' if e['is_head'] else '    '}{e['id']}  {e['name']}, {e['title']}  "
                         f"[{e['status']}] roles={','.join(e['roles'])} via {e['driver']}")
    _out(args, out, "\n".join(lines) or "no departments")

@command("dept set-head", "chair", "make an employee the head of a department (bylaws maps HOD to "
         "departments.head_id; without this verb a department that lost its head had no way back)",
         arg("dept", help="the department slug"),
         arg("employee", help="the employee to make head"),
         arg("--reason", default="set by the Chair"))
def cmd_dept_set_head(args, k):
    # 2026-11-24 plan C-8. `head_id` is written at hire time when the slot contains `head` and by
    # `fire`'s successor -- and by nothing else, so a department that lost its head had no way
    # back. The Chair's decision could not be represented.
    r = k.org.set_head(args.dept, args.employee, args.reason)
    _out(args, r, "\n".join([
        f"{r['head_name']} is now the head of {r['dept']} (was: {r['previous']})",
        "",
        "A head can hire, reassign and fire inside that department -- the `hod` authority class, "
        "scoped to the department they head."]))

@command("dept clear-head", "chair", "vacate a department's headship without closing the department",
         arg("dept", help="the department slug"),
         arg("--reason", default="vacated by the Chair"))
def cmd_dept_clear_head(args, k):
    before = k.org.dept(args.dept).get("head_id")
    cleared = k.org.clear_head(args.dept, args.reason)
    _out(args, {"cleared": cleared, "previous": bool(before)},
         f"{args.dept} is headless" if cleared
         else f"{args.dept} was already headless")

@command("dept create", "chair", "create a department from a bylaws profile",
         arg("slug"), arg("--name", required=True), arg("--mission", text=True, help="text, '-' for stdin, or @file"),
         arg("--parent", help="parent department slug (default: executive)"),
         arg("--profile", default="light", path=True, help="light | standard | <instance profile> | file.toml"))
def cmd_dept_create(args, k):
    from holon.execution import bylaws
    d = k.org.create_dept(args.slug, args.name, _text_arg(args.mission), args.parent,
                          bylaws.load_profile(args.profile, k.home))
    st = k.org.staffing(d["slug"])
    _out(args, d, f"{d['id']}  {d['slug']} created with profile {d['profile']}; slots to fill: "
                  + ", ".join(f"{s['slot']} ({'+'.join(s['roles'])})" for s in st["slots"]))

@command("dept remove", "chair", "retire a department and everything it owns. A CRITICAL deletion: it "
         "closes the department, its head and its staff, and it refuses when the department still "
         "holds live people, a head, open work or schedules -- pass --force only when the leftovers "
         "are intended. Chair-only: an agent under an autonomous workflow cannot remove a department "
         "on its own judgement, and the refusal names what would be lost",
         arg("dept"), arg("--reason", required=True, help="why it is going; recorded on the event"),
         arg("--force", action="store_true",
             help="the Chair's explicit word that the leftovers are intended"))
def cmd_dept_remove(args, k):
    d = k.org.remove_dept(args.dept, args.reason, force=args.force)
    names = ", ".join(f"{n}={v}" for n, v in d["leftovers"].items() if v) or "nothing"
    # The grant outlives the department unless the operator deletes the block, so name the block
    # and the roots rather than saying "a grant remains" -- the note is the only pointer they get.
    # It goes in the TEXT half, not after `_out`: a caller that asked for `--json` and read stdout
    # had this sentence appended after the object, so `json.loads` failed on a command that
    # succeeded. The roots are already in `d["scope_roots"]`, so the JSON loses nothing.
    note = ""
    if d["scope_roots"]:
        note = (f"\n  ACTION: delete [scope.dept.{d['dept']}] from holon.toml -- it still names "
                f"{len(d['scope_roots'])} root(s), and a scope naming a removed department is a grant "
                f"that outlives what it granted:\n"
                + "\n".join(f"    {r}" for r in d["scope_roots"]))
    _out(args, d, f"{d['dept']} removed; left in place: {names}"
                  + (" (forced)" if d["leftovers"]["live_employees"] or d["leftovers"]["open_tasks"] else "")
                  + note)

@command("dept list", "any", "departments", mutates=False, readonly=True)
def cmd_dept_list(args, k):
    ds = k.org.depts()
    _out(args, ds, "\n".join(f"{d['slug']:<20} {d.get('profile') or '-':<10} head={d['head_name'] or '-'}  {d['name']}"
                             for d in ds))

@command("dept export", "chair", "write a department's archive: its profile, its people (never their "
         "keys), its reach, its checks, its secret PATHS, its operations and its knowledge bases (G12)",
         arg("slug"), arg("--to", required=True, path=True, help="the directory to write the archive into"))
def cmd_dept_export(args, k):
    out = k.export_department(args.slug, args.to)
    _out(args, out, f"archive: {out['path']}\n{out['dept']}: {out['employees']} employees, "
                     f"{out['operations']} operations\n"
                     "note: no secret value and no approval travels with it")

@command("dept import", "chair", "create a department from an archive (G12). The archive's checksums "
         "are verified first: a tampered archive is refused, and nothing is created. Every operation "
         "lands unapproved: an import is not an approval", arg("archive", path=True))
def cmd_dept_import(args, k):
    out = k.import_department(args.archive)
    _out(args, out, f"{out['dept']}: {out['employees']} employees, {out['operations']} operations "
                     f"(all unapproved)\n{out['note']}")

@command("venture import", "chair", "read a venture's four artifacts (_org.yaml, cron-jobs/, smoke.yaml, "
         "scripts/) and make them a department. A dry run unless --apply; every operation lands "
         "unapproved, because an import is not an approval",
         arg("path", path=True), arg("--dept", required=True, help="the department slug to create"),
         arg("--apply", action="store_true", help="create the department and its operations"))
def cmd_venture_import(args, k):
    from holon.execution import ventures
    out = ventures.venture_import(k, Path(args.path).expanduser(), args.dept, dry_run=not args.apply)
    if out["dry_run"]:
        _out(args, out, f"dry run: {out['dept']}\n"
                        f"  charter: {out['charter']}\n"
                        f"  protocols: {out['protocols']} ({out['protocols_with_skills']} with their skills)\n"
                        f"  checks: {out['checks']}   scripts: {out['scripts']}\n"
                        f"  outside reach: {out['outside_reach']} of {out['protocols']}"
                        + (f" — {', '.join(out['outside_reach_titles'][:5])}" if out["outside_reach"] else "")
                        + "\n  nothing written; pass --apply to create it")
        return
    _out(args, out, f"{out['dept']}: {out['operations']} operations, {out['checks']} checks\n"
                    f"{out['note']}")

@command("dept roles", "any", "the department's role slots and who fills them", arg("slug"), mutates=False, readonly=True)
def cmd_dept_roles(args, k):
    st = k.org.staffing(args.slug)
    lines = [f"{st['dept']}: profile {st['profile']} — {'complete' if st['complete'] else 'INCOMPLETE'}"]
    for s in st["slots"]:
        lines.append(f"  {'ok ' if s['ok'] else '-- '} {s['slot']:<12} {'+'.join(s['roles']):<22} "
                     + (", ".join(s["filled_by"]) or f"vacant (needs {s['min']})"))
    lines += [f"  ! {w}" for w in st["warnings"]]
    _out(args, st, "\n".join(lines))

@command("dept profile", "chair", "change a department's bylaws profile", arg("slug"), arg("profile"),
         arg("--reason", required=True))
def cmd_dept_profile(args, k):
    from holon.execution import bylaws
    d = k.org.set_profile(args.slug, bylaws.load_profile(args.profile, k.home), args.reason)
    _out(args, d, f"{d['slug']} now follows profile {d['profile']}")

@command("dept profiles", "any", "available bylaws profiles", mutates=False, readonly=True)
def cmd_dept_profiles(args, k):
    from holon.execution import bylaws
    out = [bylaws.load_profile(n, k.home) for n in sorted(bylaws.profile_paths(k.home))]
    _out(args, out, "\n".join(f"{g['name']:<12} v{g['version']} {g['description']}\n" + "\n".join(
        f"    {s['name']:<12} {'+'.join(s['roles'])}" for s in g["slots"]) for g in out))

@command("dept entrypoints", "any", "what a department RUNS, as declared in [dept.<slug>] -- the other "
         "half of a department beside its reach (`holon scope`). A department whose scripts are "
         "undeclared is invisible here, which is the point: `holon lint` fails on the gap",
         arg("slug", nargs="?", help="one department, or every declared one"),
         mutates=False, readonly=True)
def cmd_dept_entrypoints(args, k):
    eps = k.dept_entrypoints(args.slug)
    if not eps:
        _out(args, eps, f"no declared entry points"
                        + (f" for {args.slug}" if args.slug else " ([dept.<slug>] in holon.toml)")
            + " -- declare them with [[dept.<slug>.entrypoints]]")
        return
    last = None
    rows = []
    for e in eps:
        if last != e["dept"]:
            rows.append(f"{e['dept']}:")
            last = e["dept"]
        rows.append(f"  {'ok ' if e['exists'] else 'MISSING'} {e['name']:<22} {e['command']}"
                    + (f"\n      {e['help']}" if e["help"] else ""))
    _out(args, eps, "\n".join(rows))
    if any(not e["exists"] for e in eps):
        return 1
    return None

@command("dept run", "employee", "run a declared entry point of a department, with the department's "
         "alignment context injected. The script still obeys its own scope: this is an address "
         "for work the department already declares, not a grant to run anything",
         # REMAINDER, not "*": `_arg_schema` computes required = positional and nargs not in
        # ("?", REMAINDER), so "*" published `args` as a REQUIRED STRING and the console's
        # buildArgv threw "dept run needs args" for the no-argument case -- which is most
        # entry points (`dept run community-loo quote`). REMAINDER publishes
        # kind=array/required=false/freeform=true and splits a typed value into argv.
        arg("slug"), arg("name"),
        arg("args", nargs=argparse.REMAINDER,
            help="arguments passed through verbatim (after a `--` if one looks like an option)"),
         arg("--reason", default="", help="why this is being run; recorded on the audit event"))
def cmd_dept_run(args, k):
    ep = k.dept_entrypoint(args.slug, args.name)
    if not ep["exists"]:
        _out(args, ep, f"{args.slug}:{args.name} is declared but its script is missing: {ep['path']}")
        return 1
    # SCOPE, BEFORE ANYTHING RUNS. This help text promised "the script still obeys its own
    # scope" and nothing enforced it: a declaration naming an absolute path outside every
    # root the department holds resolved, reported exists=True, and executed (measured
    # 2026-11-16: a temp file under <tmp>/secret/ ran fine for a department whose roots were
    # empty). A declaration is configuration, and configuration is exactly where a fence
    # belongs -- `dept run` is an address for work the department already declares, not a
    # grant to execute an arbitrary path.
    #
    # The fence is READ from scope() rather than restated here: scope() is the kernel's one
    # answer for "what does this department reach", and a second copy of it would drift.
    roots = [Path(r).expanduser().resolve() for r in (k.scope(args.slug).get("roots") or [])]
    script = Path(ep["path"]).expanduser()
    if not script.is_absolute():
        script = (k.home.root / script)
    script = script.resolve()
    if roots and not any(script.is_relative_to(r) for r in roots):
        _refuse(args, ep, "ScopeError", f"{args.slug}:{args.name} is outside {args.slug}'s scope: {script}\n"
                        f"  reach: {', '.join(str(r) for r in roots) or '(none declared)'}\n"
                        f"  a declaration is configuration, not a grant -- add the root to "
                        f"[scope.dept.{args.slug}] first")
        return FORBIDDEN
    if not roots:
        _out(args, ep, f"{args.slug} has no [scope.dept.{args.slug}] roots, so there is nothing "
                       f"to authorise a run against: {script}")
        return FORBIDDEN
    # The alignment context. A department's mission is what tells an agent (or a script
    # that prints its reasoning) which department it is acting for and why -- without it, a
    # run produces output no reader can place, and the record cannot say what the work was
    # for.
    import sys
    dept = k.org.dept(args.slug)
    # ONLY these four names. The base environment is the kernel's ALLOWLIST, which
    # `k.exec_argv` applies -- not `os.environ`. The first version inherited the whole
    # environment, which is precisely the leak `_check_env` was built to close: measured
    # 2026-11-12, a script-lane command saw HOLON_CHAIR_KEY_FILE and a provider key, read the
    # Chair key, and a fragment landed in the work's own output.
    env = {
        "HOLON_DEPT": args.slug,
        "HOLON_DEPT_NAME": dept.get("name") or "",
        "HOLON_DEPT_MISSION": dept.get("mission") or "",
        "HOLON_ENTRYPOINT": args.name,
    }
    # Execute the RESOLVED path, never the declared string.
    #
    # Measured 2026-11-16: `argv[0]` was the shlex split of the raw `command`, so
    # `scripts/build.py` under a department rooted at <home>/dept-eng ran as
    # `<python> scripts/build.py` with cwd=<home> -- resolving against the INSTANCE root,
    # running a different file than `dept entrypoints` displays, with the fence above
    # measuring a third path. Two addresses for one entry point is the whole defect this
    # declaration exists to remove.
    # Declared defaults first, caller's words after. argparse takes the LAST value for a
    # repeated option, so `dept run career-pipeline engine --domain freelance` overrides the
    # declaration's `--domain job` rather than fighting it -- and a bare
    # `dept run career-pipeline engine` now runs instead of dying on a required argument.
    argv = [*ep["argv"], *ep.get("args", []), *args.args]
    if ep["argv"]:
        argv[0] = ep["path"]
    if argv[0].endswith(".py"):
        argv = [sys.executable, *argv]
    # Through `exec_argv`, not bare `subprocess.run`: isolation.run runs it as the AGENT
    # user when isolation is on. `dept run` is actor `employee` and therefore one of the 76
    # commands in `agent_commands()` -- so an isolated agent reaches it through the broker,
    # and a bare spawn would run the script as the KERNEL user, defeating BYLAWS §11.
    note = (args.reason or "").strip() or f"{args.slug}:{args.name} run by hand"
    code, out = k.exec_argv(argv, cwd=str(k.home.root), env=env, timeout_s=600.0)
    # The event says "ran" only if something ran. It used to be written BEFORE the process
    # with to_status "ran" unconditionally, so a missing interpreter, a kill and a crash all
    # left a row claiming a run that never happened. Written through the work layer's one
    # event writer rather than a CLI-owned transaction (law 4).
    k.work._event("entrypoint", f"{args.slug}:{args.name}", None,
                  "ran" if code == 0 else "failed",
                  f"{note} ({ep['command']})" if code == 0
                  else f"{note} ({ep['command']}); exit {code}")
    # EXIT CODES ARE A CONTRACT: 0/1/2/3/4, and 3 means "nothing to do, not a failure". The
    # fencer above used to return 3, which reads to an agent as an empty queue rather than a
    # refusal, so it now returns FORBIDDEN. A child killed by a signal yields a negative
    # returncode; `sys.exit` truncates it (SIGTERM -> 241), so normalise to a documented code.
    code = code if 0 <= code <= 255 else (128 + -code if code < 0 else code & 0xFF)
    if args.json:
        # --json promises ONE parseable object on stdout. The first version let the child's
        # stdout through and printed no envelope, so a client asking for JSON got prose.
        payload = {
            "dept": args.slug, "entrypoint": args.name, "command": ep["path"],
            "exit": code, "ok": code == 0, "note": note,
        }
        tail = (out or "").strip()
        if tail:
            payload["output"] = tail[-500:]
        print(json.dumps(payload, ensure_ascii=False))
        return code
    _out(args, {"dept": args.slug, "entrypoint": args.name, "exit": code,
                "command": ep["path"], "ok": code == 0},
         f"{args.slug}:{args.name} ran (exit {code})" if code == 0
         else f"{args.slug}:{args.name} failed (exit {code})")
    return code

@command("hr hire", "hod", "hire an employee into a slot (or roles) of a department",
         arg("--name", required=True), arg("--title", required=True), arg("--dept", required=True),
         arg("--jd", required=True, text=True, help="job description: text, '-' for stdin, or @file"),
         arg("--slot", help="fill this slot of the department's profile (gives its roles)"),
         arg("--roles", help="comma list of " + ",".join(vocab.ROLES)),
         arg("--driver", required=True, help="harness driver name (see `holon drivers`)"),
         arg("--reason", required=True), arg("--head", action="store_true", help="make this employee the head"),
         arg("--reports-to"), arg("--task-classes"), arg("--skills"), arg("--max-concurrency", type=int, default=1),
         arg("--status", default="probation", choices=["probation", "active"]),
         arg("--if-not-exists", action="store_true",
             help="if this slot is already filled by a live employee, return that employee instead of "
                  "hiring a second one (makes a replayed genesis idempotent; needs --slot)"))
def cmd_hr_hire(args, k):
    e = k.org.hire(name=args.name, title=args.title, dept=args.dept, job_description=_text_arg(args.jd) or "",
                   roles=args.roles.split(",") if args.roles else None, slot=args.slot, driver=args.driver,
                   reason=args.reason, head=args.head, reports_to=args.reports_to,
                   task_classes=args.task_classes.split(",") if args.task_classes else None,
                   skills=args.skills.split(",") if args.skills else None, max_concurrency=args.max_concurrency,
                   status=args.status, if_not_exists=args.if_not_exists,
                   actor=args.principal.actor)
    _out(args, e, f"hired {e['id']}  {e['name']}, {e['title']} in {e['dept']}" + (" (HOD)" if e["is_head"] else ""))

@command("hr reassign", "hod", "change an employee's roles: the slots it now fills, or explicit roles",
         arg("employee"), arg("--slot", action="append", help="a slot of the department's profile (repeat)"),
         arg("--roles", help="comma list of " + ",".join(vocab.ROLES)), arg("--reason", required=True))
def cmd_hr_reassign(args, k):
    e = k.org.reassign(args.employee, args.reason, roles=args.roles.split(",") if args.roles else None,
                       slots=args.slot, actor=args.principal.actor)
    _out(args, e, f"{e['id']}  {e['name']} now {','.join(e['roles'])}")

@command("hr fire", "hod", "retire an employee; memory passes to the successor", arg("employee"),
         arg("--reason", required=True), arg("--successor", help="employee who inherits the role and memory"))
def cmd_hr_fire(args, k):
    e = k.org.fire(args.employee, args.reason, args.successor, actor=args.principal.actor)
    k.auth.revoke_employee_key(e["id"])
    _out(args, e, f"{e['id']} retired" + (f"; memory passes to {args.successor}" if args.successor else ""))

@command("hr set-driver", "chair", "rebind an employee to another harness driver: they keep their "
         "record, authority and memory (see `holon drivers`)",
         arg("employee"), arg("--driver", required=True), arg("--reason", required=True))
def cmd_hr_set_driver(args, k):
    e = k.org.set_driver(args.employee, args.driver, args.reason)
    _out(args, e, f"{e['id']}  {e['name']} now runs on {e['driver']}")

@command("hr set-concurrency", "chair", "set how many runs an employee may hold at once "
         "(1-64; the claim path reads max_concurrency and treats 0/NULL as 1). Until now this "
         "existed only at hire time -- changing it meant a direct UPDATE on employees with no "
         "audit event",
         arg("employee"), arg("n", type=int), arg("--reason", required=True))
def cmd_hr_set_concurrency(args, k):
    e = k.org.set_concurrency(args.employee.removeprefix("emp:"), args.n, args.reason)
    _out(args, e, f"{e['id']}  {e['name']} may hold {e['max_concurrency']} run(s) at once")

@command("hr reroute", "chair",
         "re-derive the approver for every ready approval from the current authority table: after "
         "granting a grade, the plans already queued still name the old approver",
         mutates=True)
def cmd_hr_reroute(args, k):
    moved = k.reroute_approvals(actor=vocab.CHAIR)
    _moved_parts = [f"{m['grade']}G {m['from']} -> {m['to']}" for m in moved[:8]]
    _out(args, {"moved": len(moved), "rows": moved},
         f"re-routed {len(moved)} approval(s)"
         + (f": {', '.join(_moved_parts)}"
            if moved else " (nothing was waiting on the old approver)"))

@command("hr authority", "chair", "set an employee's approval ceiling: the grade of plan they may sign off. "
         "The authority table is the approval system's only policy store — a head with no row reads as no authority, "
         "so every approval escalates past them to the CEO and the Chair. "
         "THE TABLE IS PER-CLASS and this command was wildcard-only: `Org.authority_of` reads a `task_class` row "
         "FIRST and falls back to `*`, so a per-class grant is the only way to say 'you may sign THIS KIND of plan' "
         "— and the help text described a policy store the command could not write per key. Measured live "
         "2026-11-26: 19 grants, `*` plus `repair`/`improvement`/`automation` rows, and no `incident`, "
         "so ops' own infrastructure repair kept naming the Chair while its head held `* G2`.",
         arg("employee"), arg("grade", type=_grade,
                               help="0-" + str(max(vocab.GRADE_NAMES)) + " or g0-g" + str(max(vocab.GRADE_NAMES))
                                   + " (" + ", ".join(vocab.GRADE_NAMES[n] for n in sorted(vocab.GRADE_NAMES)) + ")"),
         arg("--reason", required=True),
         arg("--class", dest="task_class", default="*", metavar="CLASS",
             help="the task class this ceiling governs (default '*', every class). A class row beats the "
                  "wildcard for that class and leaves every other class on the wildcard, so 'G3 on incident' "
                  "is a ceiling on incidents only"),
         arg("--force", action="store_true",
             help="write the row directly, as an override, instead of proposing the widening"))
def cmd_hr_authority(args, k):
    ref = args.employee if args.employee.startswith("emp:") else f"emp:{args.employee}"
    # THROUGH THE KERNEL, NOT AROUND IT. This called `org.set_authority` directly, which skipped
    # everything `Kernel.set_authority` exists for: the autonomy policy's `widen_approver`, the
    # refusal of a self-widening, and the proposal that a widening becomes when the answer is not
    # `auto`. The authority table is the only policy store in the system and this was the one
    # writer that logged no `requested_by` and named no approver.
    #
    # `--force` keeps the Chair's override, because a Chair who cannot widen an employee who is
    # blocked on a grade they should hold would be a Chair who has to wait for a proposal about
    # themselves. What changes is that the override is now REQUESTED, and the event says who
    # asked -- so the one consequential table in the system has a trail like every other.
    asked = vocab.CHAIR
    r = k.set_authority(ref, args.task_class, args.grade, args.reason, requested_by=asked,
                        force=args.force)
    if not r.get("applied"):
        _out(args, r, f"{r.get('proposal') or 'authority'}: {r.get('why') or 'not applied'}")
        return
    e = k.org.employee(ref.removeprefix("emp:"))
    how = " (forced)" if args.force else ""
    _out(args, e, f"{e['id']}  {e['name']} may approve up to grade {args.grade} ({args.reason}){how}")
    # A CARD THAT NAMES A GRADE IS NOW WRONG, AND THIS IS THE MOMENT TO SAY SO. The job
    # description is hand-written prose with no generator, so granting the four tiers left the
    # CEO's own card reading "your initial authority is G1" while the table held G3 -- measured
    # live 2026-11-24, and reported by `doctor`'s `card.authority` check an hour later.
    #
    # The doctor catches it on its own cadence and that is enough; what was missing was the fact
    # reaching the operator in the same minute as the grant rather than at the next heartbeat. One
    # line here, no schema, no new mechanism.
    _m = re.search(r"authority is G(\d)", e.get("job_description") or "")
    if _m and int(_m.group(1)) != args.grade:
        _out(args, {"card": e.get("job_description")},
             f"  NOTE: {e['name']}'s job description still says G{_m.group(1)}. It is hand-written "
             f"prose with no generator, so it drifts the moment authority moves -- update it "
             f"(`UPDATE employees SET job_description=...`) or doctor will report card.authority")

@command("hr pause", "hod", "pause an employee in your own department (heads pause their people; "
         "the Chair pauses anyone, including heads)", arg("employee"), arg("--reason", required=True))
def cmd_hr_pause(args, k):
    e = k.org.set_status(args.employee, "paused", args.reason, actor=args.principal.actor)
    _out(args, e, f"{e['id']} -> {e['status']}")

@command("hr activate", "hod", "activate an employee in your own department", arg("employee"),
         arg("--reason", required=True))
def cmd_hr_activate(args, k):
    e = k.org.set_status(args.employee, "active", args.reason, actor=args.principal.actor)
    _out(args, e, f"{e['id']} -> {e['status']}")

@command("hr review", "any", "an employee's record, computed from evidence", arg("employee"), mutates=False, readonly=True)
def cmd_hr_review(args, k):
    _out(args, k.org.review(args.employee))

@command("hr key", "chair", "issue an employee key for pull-mode sessions (replaces any previous key)",
         arg("employee"), arg("--revoke", action="store_true"))
def cmd_hr_key(args, k):
    if args.revoke:
        k.auth.revoke_employee_key(args.employee)
        _out(args, {"revoked": args.employee}, f"key revoked for {args.employee}")
        return
    key = k.auth.issue_employee_key(args.employee)
    _out(args, {"employee": args.employee, "key": key},
         f"{key}\nGive this to {args.employee}'s harness session as HOLON_KEY. It is shown once.")

@command("intake key", "chair", "issue (or revoke) a department's intake key: the Chair-key-free "
         "external intake, scoped to one department, one grade floor and one set of task classes",
         arg("dept"), arg("--floor", default="G1", help="the highest grade this key may file"),
         arg("--task-class", action="append", default=[], help="a task class it may file (repeat)"),
         arg("--revoke", action="store_true"))
def cmd_intake_key(args, k):
    if args.revoke:
        k.auth.revoke_intake_key(args.dept)
        _out(args, {"revoked": args.dept}, f"intake key revoked for {args.dept}")
        return
    k.org.dept(args.dept)  # a key for a department that does not exist would be a key for nothing
    key = k.auth.issue_intake_key(args.dept, floor=args.floor, task_classes=args.task_class)
    _out(args, {"dept": args.dept, "key": key, "floor": args.floor, "task_classes": args.task_class},
         f"{key}\nGive this to {args.dept}'s scanner as its intake key "
         f"(holon task add --intake-key <key>). It files work into {args.dept} only, "
         f"at floor {args.floor}. It is shown once.")

@command("intake list", "chair", "each department's intake key: its floor and its task classes, "
         "never the key itself", mutates=False, readonly=True)
def cmd_intake_list(args, k):
    rows = k.auth.intake_keys()
    _out(args, rows, "\n".join(f"{r['dept']:<24} floor {r['floor']}  classes: "
                               f"{', '.join(r['task_classes']) or 'any'}" for r in rows) or "no intake keys")

@command("emp list", "any", "employees", arg("--dept"), arg("--all", action="store_true", help="include retired"),
         mutates=False, readonly=True)
def cmd_emp_list(args, k):
    es = k.org.employees(args.dept, include_retired=args.all)
    _out(args, es, "\n".join(f"{e['id']}  {e['dept']:<14} {e['name']}, {e['title']} [{e['status']}] "
                             f"{','.join(e['roles'])}" for e in es) or "no employees")

@command("emp show", "any", "one employee", arg("employee"), mutates=False, readonly=True)
def cmd_emp_show(args, k):
    e = k.org.employee(args.employee)
    _out(args, e, f"{e['name']}, {e['title']} ({e['dept']}{', HOD' if e['is_head'] else ''}) [{e['status']}]\n"
                  f"roles: {', '.join(e['roles'])} · stages: {', '.join(e['stages'])} · driver: {e['driver']}"
                  f" · reports to: {e['reports_to'] or 'Chair'}\n\n{e['job_description']}")

@command("emp card", "any", "the identity card a harness injects into an employee's system prompt",
         arg("employee"), mutates=False, readonly=True)
def cmd_emp_card(args, k):
    card = k.identity(args.employee)
    _out(args, {"employee": args.employee, "markdown": card}, card)



@command("dept report", "any",
         "department rollup report: every process report + DeptQA findings for a dept/venture/service "
         "(read-only; --write persists under var/reports/processes/<scope>/)",
         arg("slug", help="department/venture/service slug (resolved via the topology registry)"),
         arg("--format", dest="fmt", choices=("json", "md"), default="md"),
         arg("--write", action="store_true", help="persist process reports under var/reports/processes/"),
         mutates=False, readonly=True)
def cmd_dept_report(args, k):
    import json as _json
    from pathlib import Path as _P
    from holon.cli.graph import _scope_graph_and_report
    from holon.execution import process_report as pr
    from holon.integrity import dept_lint
    home = _P(k.home.root)
    # Resolve `slug` to a scope via the topology registry (venture or service repo).
    try:
        repo, slug = dept_lint.scope_root(home, f"dept:{args.slug}")
        scope = ("venture:" if repo.parent.name == "ventures" else "service:") + slug
    except ValueError:
        scope = args.slug if ":" in args.slug else f"venture:{args.slug}"
    graph, gap_report = _scope_graph_and_report(home, scope)
    data = pr.build_dept_report(graph, scope, ns=scope, report=gap_report,
                                run_stats=pr.run_stats_for_scope(home, scope))
    md_lines = [
        f"# Dept Report — `{scope}`",
        "",
        f"- **Processes:** {data['process_count']} ({data['with_runs']} with observed runs)",
        f"- **Mode drift:** {', '.join(data['mode_drift']) or 'none'}",
        f"- **Generated:** {data['generated_at']}",
        "",
        "## Processes",
        "",
        "| Process | Mode (declared/observed) | Runs | Success | Guard | Crystallization |",
        "|---|---|---:|---:|---|---:|",
    ]
    for p in data["processes"]:
        md_lines.append(
            f"| `{p['process_id']}` | `{p['mode_declared'] or 'N/A'}`/`{p['mode_observed'] or 'N/A'}` | "
            f"{p['run_count']} | {p['success_rate'] if p['success_rate'] is not None else 'N/A'} | "
            f"{p['guard_status']} | {p['crystallization_score'] if p['crystallization_score'] is not None else 'N/A'} |"
        )
    qa = data.get("qa") or {}
    if qa.get("ambiguity_findings"):
        md_lines += ["", "## Ambiguity Findings", ""]
        for a in qa["ambiguity_findings"][:20]:
            md_lines.append(f"- `{a['entity']}` ({a['category']}): {a['message']}")
    if qa.get("unguarded_adrs"):
        md_lines += ["", "## Unguarded ADRs", ""]
        for g in qa["unguarded_adrs"][:20]:
            md_lines.append(f"- `{g['entity']}` ({g['category']}): {g['message']}")
    md_text = "\n".join(md_lines) + "\n"
    text = _json.dumps(data, indent=2, ensure_ascii=False, default=str) if args.fmt == "json" else md_text
    written = None
    if args.write:
        from holon.execution.process_report import report_dir
        d = report_dir(home, scope)
        d.mkdir(parents=True, exist_ok=True)
        safe = scope.replace(":", "-")
        jp, mp = d / f"dept-{safe}.json", d / f"dept-{safe}.md"
        jp.write_text(_json.dumps(data, indent=2, default=str), encoding="utf-8")
        mp.write_text(md_text, encoding="utf-8")
        # Also persist each process report.
        for p in pr.scope_process_reports(graph, scope, ns=scope, findings=gap_report.findings):
            pr.write_report(home, p)
        written = {"json": str(jp), "md": str(mp)}
    _out(args, data, text)
