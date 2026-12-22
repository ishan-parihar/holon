"""`holon` integrity (lint, doctor, queues, audit, capabilities, backup) commands.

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

from holon.cli._core import (EXIT_CODES, FORBIDDEN, NOTHING, UsageError, _compact_manifest, _out,
                             arg, command, manifest)
from holon.integrity.admit import ADMIT_KINDS

# ── integrity ─────────────────────────────────────────────────────────────
@command("audit samples", "any", "employee approvals sampled for the Chair to re-judge",
         arg("--all", action="store_true"), mutates=False, readonly=True)
def cmd_audit_samples(args, k):
    rows = k.audit_samples(pending_only=not args.all)
    _out(args, rows, "\n".join(f"{r['task_id']}  G{r['grade']} approved by {r['approver']}: {r['title']}"
                               + (f"  [{r['verdict']}]" if r["verdict"] else "") for r in rows)
         or "no audit samples pending")

@command("audit judge", "chair", "re-judge a sampled approval", arg("ref"), arg("verdict", choices=["agree", "disagree"]),
         arg("--note", required=True))
def cmd_audit_judge(args, k):
    out = k.judge_sample(args.ref, args.verdict, args.note)
    ch = out["authority_change"]
    # A DEMOTION MOVES THE PLANS THAT APPROVER WAS HOLDING, and the operator has to be able to see
    # which. Reporting only the grade change reads as "one number moved" when in fact every
    # grade-3 plan that person was holding has just been re-addressed to someone else -- measured
    # live 2026-11-24: 108 of them.
    moved = (ch or {}).get("re_routed") or []
    _out(args, out, f"{out['approval']}: {args.verdict}" + (
        f"; authority {ch['from']}→{ch['to']}" if ch else "")
        + (f"; re-routed {len(moved)} approval(s): "
           + ", ".join(f"{m['approval']} → {m['to']}" for m in moved) if moved else ""))

@command("events", "any", "the audit trail", arg("--id"), arg("--limit", type=int, default=30), mutates=False, readonly=True)
def cmd_events(args, k):
    ev = k.work.events(args.id, args.limit)
    _out(args, ev, "\n".join(f"{e['ts'][:19]} {e['entity']} {e['entity_id']} {e['from_status'] or '-'} -> "
                             f"{e['to_status'] or '-'} by {e['actor']}" + (f": {e['note']}" if e["note"] else "")
                             for e in ev))

@command("drivers", "any", "available harness drivers", mutates=False, readonly=True)
def cmd_drivers(args, k):
    from holon.execution import drivers
    ds = drivers.available(k.home)
    _out(args, {n: {"source": d.source, "stages": d.stages} for n, d in ds.items()},
         "\n".join(f"{n:<16} {d.source}" for n, d in ds.items()))

@command("scope", "any", "what each department's employees may reach beyond their work's workdir ([scope])",
         arg("--dept"), mutates=False, readonly=True)
def cmd_scope(args, k):
    out = [k.scope(args.dept)] if args.dept else k.scopes()
    lines = [f"{s['name']:<12} roots={s['roots'] or '-'} read_roots={s.get('read_roots') or '-'} "
             f"commands={s['commands'] or '-'} act_commands={s['act_commands'] or '-'}" for s in out]
    _out(args, {"fingerprint": k.scope_fingerprint(), "scopes": out},
         "\n".join(lines) + f"\nfingerprint {k.scope_fingerprint()} (harness sandboxes built from it must match: "
                            "re-run the adapter installer after changing [scope])")

@command("route", "any", "which department's reach owns a path ([scope] roots; the deepest root wins)", arg("path"),
         mutates=False, readonly=True)
def cmd_route(args, k):
    # the writable reach only: a pooled root is its unit owner's work (R-06), so no pooling
    # department "owns" it — writes there are a msg request, never a routed department's
    target = Path(args.path).expanduser().resolve()
    best = None
    for s in k.scopes():
        for r in s["roots"]:
            root = Path(r).resolve()
            if target.is_relative_to(root) and (best is None or len(root.parts) > len(best[1].parts)):
                best = (s["name"], root)
    data = {"path": str(target), "scope": best[0] if best else None, "root": str(best[1]) if best else None}
    _out(args, data, f"{target}: {best[0]} (via {best[1]})" if best else f"{target}: no department's reach covers it")
    return 0 if best else NOTHING

@command("metrics", "any", "the feedback loops' sensors, each with its counter-metric", arg("--dept"),
         arg("--days", type=int, default=30), mutates=False, readonly=True)
def cmd_metrics(args, k):
    m = k.metrics(args.dept, args.days)
    lines = [f"{m['dept']} — last {m['days']} days"]
    # G7's split: the memory telemetry is STATISTICAL, so it reports here and never gates. `doctor`
    # carries the structural half (FTS parity, cycles, dangling links, plaintext secrets) because
    # those have one right answer; a ratio moves as the corpus grows and would make a healthy
    # instance with a large wiki read red.
    from holon.integrity import metrics as _mem

    mm = _mem.run(k.mconn, args.dept)
    b, t, d = mm["borges"], mm["tentative"], mm["dream"]
    lines += [
        "",
        f"memory ({mm['dept']})",
        f"  items                    {b['items']} live, {b['total_bytes']} bytes, "
        f"{b['distinct_items']} distinct",
        f"  borges ratio             {b['ratio']} (1.0 = the map is exactly the territory)",
        f"  tentative age            {t['mean_age_days']}d mean, {t['oldest_days']}d oldest "
        f"({t['items']} open question(s))",
        f"  dream precision          {d['precision'] if d['precision'] is not None else '-'} "
        f"({d['committed']}/{d['proposed']} over {d['runs']} run(s))",
    ]
    for key, v in m.items():
        if isinstance(v, dict) and "value" in v:
            lines.append(f"  {key:<26} {v['value'] if v['value'] is not None else '-':<10} (counter: {v['counter']})")
    lines.append(f"  backlog                    {m['backlog']['ready_stages']} ready, oldest "
                 f"{m['backlog']['oldest_age_h'] or '-'}h")
    if m.get("budget"):
        b = m["budget"]
        # Two numbers, because they are two ceilings: attempts (the runaway bound) and results
        # (the budget of work delivered). Printing only one of them made the dashboard read as
        # "the department is busy" when it had produced nothing at all.
        lines.append(f"  budget                     running {b['running']}/{b['max_running_per_dept'] or '∞'}, "
                     f"last 24h {b['results_last_24h']}/{b['max_results_per_dept_per_day'] or b['max_runs_per_dept_per_day'] or '∞'} "
                     f"results, {b['runs_last_24h']}/{b['max_runs_per_dept_per_day'] or '∞'} started")
    lines.append("  cycle time (h) by stage    " + (", ".join(f"{s}={h}" for s, h in m["cycle_time_h_by_stage"].items())
                                                    or "-"))
    # The lane mix is the one number that says how much of this department's work is token-less,
    # and nothing printed it: `holon metrics` skipped every entry without a `value` key, so the
    # number BYLAWS §10 promises was computed on every tick and read by nobody.
    lines.append("  work by lane               " + (", ".join(f"{lane or 'unset'}={n}"
                                                             for lane, n in sorted(m["work_by_lane"].items(),
                                                                                   key=lambda kv: -kv[1]))
                                                    or "-"))
    _out(args, m, "\n".join(lines))

@command("lint", "any", "check the distribution and instance artifacts: schema, references, bindings, depth, "
                        "redundancy, agnosticism, tables. With --scope/--dept, compile and run department "
                        "lint for one repo (genome findings + checks.toml + ADR guards + live snapshot)",
         arg("--pack", action="append", help="only these packs"),
         arg("--scope", default=None,
             help="department scope: holding|venture:<slug>|service:<slug> (dept lint mode)"),
         arg("--dept", dest="dept_scope", default=None,
             help="alias for --scope resolved via the topology registry"),
         arg("--strict", action="store_true",
             help="warnings fail too (an overlay's `scrub.*` findings are not: they are the "
                  "operator context AGENTS.md places here)"),
         arg("--owner", choices=("kernel", "operator", "chair", "peer"),
             help="only findings whose subject this owner may close. `--owner kernel` is the local "
                  "gate: at 2026-11-20 it returns nothing, because no finding in this tree is a "
                  "kernel defect. The label is on every finding; this is its caller"),
         mutates=False, readonly=True)
def cmd_lint(args, k):
    from holon.integrity import lint
    scope = getattr(args, "scope", None) or getattr(args, "dept_scope", None)
    if scope:
        from holon.integrity import dept_lint
        try:
            result = dept_lint.lint_scope(
                k.home.root, scope,
                runtime_snapshot=dept_lint.build_runtime_snapshot(k.home.root, scope),
            )
        except ValueError as e:
            _out(args, {"error": str(e)}, f"error: {e}")
            return 2
        text_lines = [
            f"scope: {result['scope']}  repo: {result['repo']}  schema_version: {result['schema_version']}",
            f"findings: {result['counts']['errors']} error(s), "
            f"{result['counts']['warnings']} warning(s), {result['counts']['info']} info",
        ]
        for f in result["findings"]:
            text_lines.append(
                f"  [{f['severity'].upper()}] {f['rule_id']} {f['path']}: {f['message']}"
                + (f" — fix: {f['fix_hint']}" if f.get("fix_hint") else "")
            )
        _out(args, result, "\n".join(text_lines))
        return 1 if result["counts"]["errors"] else 0
    findings = lint.run(k, args.pack)
    if args.owner:
        findings = [f for f in findings if f.get("owner") == args.owner]
    errors = [f for f in findings if f["severity"] == "error"]
    warns = [f for f in findings if f["severity"] == "warning"]
    # `by_owner` is what this summary prints. It shipped with no caller -- a grouping function for a
    # label nothing read, which is the defect class this whole programme keeps finding, in the very
    # commit that introduced the label.
    grouped = lint.by_owner(findings)
    tally = "  ".join(f"{name} {len(rows)}" for name, rows in
                      sorted(grouped.items(), key=lambda kv: -len(kv[1])))
    _out(args, {"errors": len(errors), "warnings": len(warns), "findings": findings,
                "by_owner": {n: len(r) for n, r in grouped.items()}},
         "\n".join(f"{f['severity'][:4].upper()} {f['rule']:<22} {f['where']}: {f['message']}"
                   for f in findings)
         + f"\n{len(errors)} errors, {len(warns)} warnings"
         + (f"\nby owner: {tally}" if grouped else ""))
    return 1 if errors or (args.strict and lint.strict_fails(warns)) else 0

@command("queues", "any", "read-only depth at the five chokepoints, plus outcomes by department: the "
         "denominators every other ranking needs. It COUNTS and never writes -- an empty instance "
         "reads zero, not an error, because a chokepoint that cannot be measured is the finding",
         mutates=False, readonly=True)
def cmd_queues(args, k):
    """R4: the instrumentation the audits kept finding [UNCONFIRMED].

    Every ranking this programme has produced -- which ruling first, which drive is starved, whether
    the arbiter is needed -- rested on queue depth nobody had counted. This is the counter. It is
    deliberately narrow: five chokepoints, one outcome table, and an explicit statement of what it
    CANNOT see (the broker's request path is not persisted, and no table links work to a unit).
    """
    import time
    conn = k.wconn
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
    now = int(time.time())

    # A staged task's live statuses are ready/claimed (the schema's CHECK forbids 'open' on a
    # staged row); an unstaged one is open. Measured on the live instance while writing the guard:
    # approve work reads 'ready', so a query counting ('open','claimed') reported 0 with two
    # approvals actually waiting on the Chair.
    # THE SAME DERIVATION `holon status` USES, BECAUSE THE LABEL NAMES THE CHAIR. This counted
    # `stage='approve' AND status IN ('ready','claimed')` -- every approve stage, whoever it is
    # assigned to -- and then printed it as "waiting on the Chair". Measured live 2026-11-23:
    # 254 by that query against 252 by `awaiting_approval(vocab.CHAIR)`, because two of them were
    # assigned to employees, who do sign their own G1 work. So the two surfaces disagreed by two on
    # a number both labelled the same way, and the larger one was attributed to the wrong person.
    #
    # `awaiting_approval` is the kernel's own answer to "what is the Chair's to sign", and
    # `holon status` reads it; taking the count from the same place means a reader who checks one
    # against the other finds them equal.
    approve = len(k.work.awaiting_approval(vocab.CHAIR))
    # The employee-assigned approvals are a DIFFERENT queue with a different owner, so they are
    # counted separately rather than folded in: 2 G1 approvals sit with employees and are theirs.
    # THE TWO COUNTS MUST COME FROM THE SAME POPULATION. `approve` is `awaiting_approval`, which
    # JOINs the parent work; subtracting it from an UNJOINED count means any approve row whose parent
    # is gone -- orphaned, invisible to `awaiting_approval` -- is reported as "more with employees,
    # who sign their own". Found by the round-100 external review. Measured at the time: 265 vs 265,
    # so 0 orphans and the bug was LATENT -- fixed while it is cheap, because the day an orphan
    # appears this line invents an employee who does not exist.
    _emp_approve = one("SELECT COUNT(*) FROM tasks a JOIN tasks w ON w.id = a.parent_id "
                       "WHERE a.stage = 'approve' AND a.status IN ('ready', 'claimed')") - approve
    incidents = one("SELECT COUNT(*) FROM tasks WHERE task_class = 'incident' AND status = 'open'")
    inc_by_class = list(conn.execute(
        "SELECT COALESCE(task_class, '(none)'), COUNT(*) FROM tasks "
        "WHERE task_class = 'incident' AND status = 'open' GROUP BY 1 ORDER BY 2 DESC"))
    leases = one("SELECT COUNT(*) FROM runs WHERE status = 'running' AND lease_until > ?", now)
    outbox = one("SELECT COUNT(*) FROM messages WHERE ack_required = 1 AND acked_at IS NULL")
    open_by_stage = list(conn.execute(
        "SELECT COALESCE(stage, '(work)'), COUNT(*) FROM tasks "
        "WHERE status IN ('open', 'ready', 'claimed') GROUP BY 1 ORDER BY 2 DESC"))
    outcomes = list(conn.execute(
        "SELECT COALESCE(t.dept_id, '(none)'), r.status, COUNT(*) FROM runs r "
        "LEFT JOIN tasks t ON t.id = r.task_id GROUP BY 1, 2 ORDER BY 3 DESC"))
    depts = {d: n for d, n in conn.execute("SELECT id, name FROM departments")}

    def dept(d):
        return f"{depts.get(d, d)}"

    data = {
        "chokepoints": {
            "chair_approve": approve,
            "employee_approve": _emp_approve,
            "incidents_open": incidents,
            "claim_leases_live": leases,
            "notify_unacked": outbox,
            "broker_requests": None,  # not persisted: served and forgotten by design
        },
        "incidents_by_class": {k: v for k, v in inc_by_class},
        "open_work_by_stage": {k: v for k, v in open_by_stage},
        "outcomes_by_department": [
            {"department": dept(d), "status": st, "runs": n} for d, st, n in outcomes],
        "not_visible": [
            "broker_requests: the broker serves over a socket and persists nothing",
            "per-unit outcomes: no table links a run to a unit (runs reach tasks, tasks reach "
            "departments); the 32 declared units have 64 services and no invocation counter",
        ],
    }
    lines = ["queues (read-only)", "",
             f"  chair approve            {approve} waiting on the Chair"
             + (f" ({_emp_approve} more with employees, who sign their own)"
                if _emp_approve else ""),
             f"  incidents open           {incidents}"]
    for cls, n in inc_by_class[:6]:
        lines.append(f"      {n:>4}  {cls}")
    lines += [
        f"  claim leases live        {leases} running against a live lease",
        f"  notify unacked           {outbox} requiring an ack",
        "  broker requests          not persisted (served and forgotten)",
        "",
        "open work by stage       " + (", ".join(f"{s}={n}" for s, n in open_by_stage) or "-"),
        "outcomes by department   (runs; a department with failures and no successes is the "
        "starvation signal)",
    ]
    for d, st, n in outcomes[:12]:
        lines.append(f"      {n:>4}  {st:<10} {dept(d)}")
    _out(args, data, "\n".join(lines))

# The command that clears a check, for the collapsed doctor default. Only checks
# with a confident, real remedy are listed; the rest carry no hint rather than a
# guess. (Runtime text, not help -- `ref.cli` reads the generated reference, not this.)
_DOCTOR_REMEDIATION = {
    "smoke.critical": "holon smoke",
    "smoke.verdicts": "holon smoke",
    "schedule.skipping": "holon schedule list",
    "schedule.stalled": "holon schedule list",
    "schedule.dead": "holon schedule list",
    "code.dirty": "commit the working tree (the heartbeat imports it live)",
    "scope.drift": "holon adapter test",
}


@command("admit", "any", "the universal pre-activation gate: run the admission battery on a "
         "script, plugin manifest, unit manifest, skill, automation, department or command "
         "before it may go active. Refusals carry a structured repair envelope "
         "(error_code, file:line, invariant, fix steps, copy-paste command)",
         arg("path", help="file path, or a command line when --command is given"),
         arg("--kind", choices=list(ADMIT_KINDS),
             help="admission kind (auto-detected from the path when omitted)"),
         arg("--command", action="store_true",
             help="treat TARGET as a kernel-run command line and check the script it resolves"),
         arg("--cron", help="with --command off: admit an automation declaration (cron expression)"),
         arg("--dept", help="department scope for overlap checks"),
         arg("--smoke-cmd", help="the probe that proves the candidate works (default: --self-test / test_*.py)"),
         arg("--timeout", type=int, default=30, help="smoke probe timeout in seconds"),
         arg("--skip-smoke", action="store_true", help="skip the smoke probe (not recommended)"),
         arg("--force-new", action="store_true",
             help="admit despite findings (records the override in the verdict)"),
         mutates=False, readonly=True)
def cmd_admit(args, k):
    from holon.integrity import admit as _admit
    kinds = _admit.ADMIT_KINDS
    kind = getattr(args, "kind", None)
    if kind is not None and kind not in kinds:
        raise UsageError(f"--kind must be one of: {', '.join(kinds)}")
    home_root = k.home.root if k is not None and getattr(k, "home", None) else None
    if getattr(args, "cron", None):
        v = _admit.admit_automation(k, cron=args.cron, kind="schedule",
                                    dept=getattr(args, "dept", None),
                                    force_new=getattr(args, "force_new", False))
    elif getattr(args, "command", False):
        v = _admit.admit_command(k, args.path, dept=getattr(args, "dept", None),
                                 force_new=getattr(args, "force_new", False))
    else:
        target = Path(args.path).expanduser()
        agent_user = _admit.agent_user_for(k)
        if target.is_dir():
            v = _admit.admit_dir(target, agent_user=agent_user, home_root=home_root)
        else:
            v = _admit.admit_file(target, kind=kind, home_root=home_root,
                                  smoke_cmd=getattr(args, "smoke_cmd", None),
                                  timeout_s=getattr(args, "timeout", 30) or 30,
                                  skip_smoke=getattr(args, "skip_smoke", False),
                                  force_new=getattr(args, "force_new", False),
                                  agent_user=agent_user)
        # record the verdict so activation points and re-checks are cheap
        if k is not None and v.get("path") and v.get("sha256"):
            _admit.record_verdict(k, v.get("kind") or "script", Path(v["path"]), v)
    _out(args, v,
         ("ADMITTED " if v.get("ok") else "REFUSED ")
         + (v.get("path") or v.get("command") or v.get("cron") or "")
         + ("" if v.get("ok") else "\n" + json.dumps(v.get("envelope") or {}, indent=2,
                                                    default=str)))
    return 0 if v.get("ok") else 1

@command("doctor", "any", "check the instance's live state: integrity, invariants, audit chain, security, and the "
         "operationalization backstops (schedule.unstaffed, schedule.workdir, schedule.nowake, artifacts.dangling). "
         "It REPORTS the smoke verdicts, so it answers 'is this instance healthy' without re-running them; "
         "`holon smoke` re-runs them (and writes the cache), which is worth its ~50s only when you need a "
         "fresh reading rather than the last one. Under `--mode ro` a `smoke.verdicts` finding names when they "
         "were measured",
         arg("--cold-start", action="store_true",
             help="ask the other question: is this instance actually stood up (boundary, "
                  "departments, people, a dispatch that landed), not merely consistent"),
         arg("--detail", action="store_true",
             help="one line per finding (the default collapses repeats to 'N× check')"),
         mutates=False, readonly=True)
def cmd_doctor(args, k):
    from holon.integrity import doctor
    # A cold install asks a different question, and the ordinary doctor cannot answer it: a
    # fresh instance is CONSISTENT and EMPTY, so it reports clean. Measured 2026-11-14.
    findings = doctor.cold_start(k) if args.cold_start else doctor.run(k)
    errors = [f for f in findings if f["severity"] == "error"]
    data = {"errors": len(errors), "findings": findings}
    rc = 1 if errors else 0
    if args.json:
        _out(args, data, None)
        return rc
    totals = f"\n{len(errors)} errors, {len(findings) - len(errors)} warnings"
    if getattr(args, "full", False):
        # the most verbose text form: every (capped) finding with its structured extras
        lines = [f"{f['severity'][:4].upper()} {f['check']:<22} {f['message']}"
                 + (f"  [{', '.join(f'{k}={f[k]}' for k in ('subject', 'path', 'key') if f.get(k))}]"
                    if any(f.get(k) for k in ('subject', 'path', 'key')) else "")
                 for f in findings]
        _out(args, data, "\n".join(lines) + totals)
        return rc
    if getattr(args, "detail", False):
        # one line per finding (the pre-collapse default)
        _out(args, data, "\n".join(
            f"{f['severity'][:4].upper()} {f['check']:<22} {f['message']}" for f in findings) + totals)
        return rc
    # DEFAULT: collapse repeats to one summary line per check, with a count and the
    # command that clears it. A report whose length tracks HISTORY is one nobody reads;
    # this is the same answer at the resolution a cold agent acts on. `--detail`/`--full`
    # are the escape hatches back to per-finding lines.
    order: list[str] = []
    groups: dict[str, list[dict]] = {}
    for f in findings:
        if f["check"] not in groups:
            groups[f["check"]] = []
            order.append(f["check"])
        groups[f["check"]].append(f)
    lines = []
    for check in order:
        rows = groups[check]
        sev = ("ERR " if any(r["severity"] == "error" for r in rows)
               else "WARN" if any(r["severity"] == "warning" for r in rows)
               else "INFO")
        head = f"{sev} {check}" + (f"  ×{len(rows)}" if len(rows) > 1 else "")
        rem = _DOCTOR_REMEDIATION.get(check)
        lines.append(f"{head:<26} {rows[0]['message']}" + (f"\n{'':<26} fix: {rem}" if rem else ""))
    _out(args, data, "\n".join(lines) + totals)
    return 1 if errors else 0

@command("merge-audit list", "chair", "critical diffs waiting for an independent merge auditor "
         "before they may advance the integration branch",
         arg("--status", default="pending", help="pending (default) | approved | rejected | any"),
         mutates=False, readonly=True)
def cmd_merge_audit_list(args, k):
    from holon.execution import workspace
    status = None if args.status in ("any", "all") else args.status
    rows = workspace.list_merge_audits(k.home.runtime_dir, status=status)

    def _row(r: dict) -> str:
        # A graduation item (OPEN-5) is an auditor/Chair REVIEW of a promoted
        # capability, not a git ff-merge: it has no paths and no diff. Presenting
        # it in the merge shape ("0 path(s)") read as an empty merge; name it for
        # what it is so an operator never confuses the two kinds in one list.
        if r.get("kind") == "graduation":
            cand = r.get("candidate") or {}
            return (f"{r['id']}  {r.get('status')}  GRADUATION REVIEW  "
                    f"{cand.get('kind', '?')} {cand.get('name', '?')}  "
                    f"score={cand.get('score', '?')}  runs={cand.get('runs', '?')}"
                    f"  -> {cand.get('proposed', r.get('repo', '-'))}")
        return (f"{r['id']}  {r.get('status')}  {r.get('branch')}  "
                f"{len(r.get('paths') or [])} path(s)\n"
                f"   {r.get('work_id') or '-'}  "
                + ", ".join((r.get("paths") or [])[:6])
                + (" …" if len(r.get("paths") or []) > 6 else ""))

    _out(args, rows, "\n".join(_row(r) for r in rows) or "no critical merges waiting")

@command("merge-audit approve", "chair", "accept a queued critical merge (the auditor's merge)",
         arg("audit_id"), arg("--note", default=""))
def cmd_merge_audit_approve(args, k):
    actor = f"emp:{args.as_}" if args.__dict__.get("as_") else vocab.CHAIR
    item = k.resolve_merge_audit(args.audit_id, approve=True, actor=actor, note=args.note)
    _out(args, item, f"{args.audit_id}: approved and merged"
                      if (item.get("result") or {}).get("promoted") else f"{args.audit_id}: approved")

@command("merge-audit reject", "chair", "reject a queued critical merge and fail its work",
         arg("audit_id"), arg("--note", required=True, help="why it is not accepted; recorded"))
def cmd_merge_audit_reject(args, k):
    actor = f"emp:{args.as_}" if args.__dict__.get("as_") else vocab.CHAIR
    item = k.resolve_merge_audit(args.audit_id, approve=False, actor=actor, note=args.note)
    _out(args, item, f"{args.audit_id}: rejected; the work is failed and its branch kept")

@command("watchdog", "any", "an OUT-OF-TICK liveness check: if the heartbeat's clock (.clock/last_tick) "
         "has stopped, open an incident the dead tick could not open for itself. Meant to run on its OWN "
         "timer, independent of `holon tick`, so a wedged or crash-looping heartbeat still reaches the "
         "Chair. Silent and exit 0 when the clock is fresh; exit 1 when it opened an incident",
         mutates=True)
def cmd_watchdog(args, k):
    out = k.watchdog()
    hb = out.get("heartbeat")
    if hb in ("stale", "unreadable"):
        inc = (out.get("incident") or {}).get("incident")
        _out(args, out,
             f"the heartbeat's clock is {hb} (last_tick {out.get('age_min')} min old): "
             + (f"opened incident {inc}" if inc else "an incident for this is already open"))
        return 1
    _out(args, out, f"the heartbeat's clock is {hb}")

@command("backup", "chair", "a consistent copy of this instance (databases, config, skills, bylaws, and the "
         "credential stores under secrets/ at 0700/0600 — age/gpg-encrypted when "
         "HOLON_BACKUP_SECRETS_RECIPIENT is set). Refuses a destination inside $HOLON_HOME or on the "
         "instance's own device — a same-disk copy does not survive the disk it protects; "
         "--allow-same-device overrides",
         arg("--to", required=True, metavar="DIR", path=True), arg("--with-runs", action="store_true", help="include run directories"),
         arg("--allow-same-device", action="store_true",
             help="permit a destination inside $HOLON_HOME or on the instance's filesystem (default refuses)"),
         arg("--no-secrets", action="store_true",
             help="exclude ~/.config/holon/ and web_auth.json — for an unencrypted external share"),
         arg("--backup-mode", choices=("auto", "full", "incremental"), default="auto",
             help="auto: incremental (git bundles + SQLite snapshots) on a multi_repo home, "
                  "full tree copy otherwise; full/incremental force one shape"))
def cmd_backup(args, k):
    from holon.integrity import backup
    out = backup.backup(k, args.to, args.with_runs, off_device=not args.allow_same_device,
                        mode=args.backup_mode, include_secrets=not args.no_secrets)
    _out(args, out, f"backed up {out['files']} files to {out['path']}"
                  + (f" (secrets: {out.get('secrets_bundle_mode')})"
                     if out.get("secrets_bundle_mode") else ""))

@command("backup-r2", "any",
         "off-device backup to Cloudflare R2's free tier (pure-stdlib SigV4; zero git "
         "duplication — SQLite snapshots + an ENCRYPTED secrets bundle + a manifest, "
         "capped at 8 GiB of the 10 GB tier). Credentials come from the environment or "
         "~/.config/holon/r2.env (0600); secrets upload is REFUSED without an "
         "age/gpg recipient. Mutating runs are chair/kernel only",
         arg("--dry-run", action="store_true",
             help="build the bundles and report sizes + remote usage; upload nothing"),
         arg("--status", action="store_true",
             help="show remote bucket usage against the 8 GiB cap (read-only)"),
         arg("--restore-latest", metavar="DIR", path=True,
             help="download the newest manifest's bundle set into DIR and unpack it"),
         arg("--tier", choices=("daily", "weekly"), default="daily",
             help="retention tier for this upload (default daily)"),
         mutates=True)
def cmd_backup_r2(args, k):
    from holon.integrity import backup_r2
    mutating = not (args.status or args.dry_run)
    if mutating and args.principal.kind not in ("chair", "kernel"):
        raise PermissionError("`backup r2` uploads are a chair/kernel command")
    if args.status:
        out = backup_r2.r2_status()
        _out(args, out, f"R2 {out['bucket']}: {out['objects']} objects, "
                        f"{out['bytes'] / 1024 ** 3:.2f} GiB "
                        f"({out['free_tier_pct']}% of the 10 GB tier, "
                        f"cap {out['cap_bytes'] / 1024 ** 3:.0f} GiB)")
        return
    if args.restore_latest:
        out = backup_r2.r2_restore_latest(dest=Path(args.restore_latest))
        _out(args, out, f"restored {len(out['restored'])} artifact(s) to {out['dest']}"
                        + (f" — {out['notes'][0]}" if out.get("notes") else ""))
        return
    out = backup_r2.r2_backup(k, dry_run=args.dry_run, tier=args.tier)
    lines = [f"{b['kind']}: {b['name']} ({b['bytes'] / 1024 ** 2:.1f} MiB)"
             for b in out["bundles"]]
    lines.append(f"remote before: {out['remote_bytes_before'] / 1024 ** 3:.2f} GiB, "
                 f"projected after: {out['projected_bytes'] / 1024 ** 3:.2f} GiB "
                 f"(cap 8 GiB)")
    if out["prune"]["delete"]:
        lines.append(f"prune: {len(out['prune']['delete'])} old object(s) to stay under cap")
    _out(args, out, "\n".join(lines)
         + ("\n(dry run — nothing uploaded)" if out["dry_run"]
            else f"\nuploaded {len(out['uploaded'])} object(s) under {out['tier']}/"))

@command("gc", "chair", "collect what [retention] says is expired: run directories of closed work "
         "(a gold standard's and a judged run's result.json and trajectory.json are kept) and old "
         "messages. Dry run by default; --apply refuses without a recent backup",
         arg("--apply", action="store_true"), arg("--force", action="store_true",
         help="delete even without a recent backup (the Chair's call)"))
def cmd_gc(args, k):
    from holon.integrity import gc
    p = gc.plan(k)
    if not args.apply:
        da, oa = p.get("dispatch_archive") or {}, p.get("output_archive") or {}
        _out(args, p, f"{len(p['run_dirs'])} run directories, {p['messages']} messages, "
                      f"{da.get('rows', 0)} dispatches + {oa.get('rows', 0)} output bodies "
                      f"to archive (dry run; --apply collects them)")
        return
    out = gc.apply(k, p, force=args.force)
    _out(args, out, f"removed {out['run_dirs_removed']} run directories "
                    f"({out['run_dirs_trimmed_to_kept_files']} trimmed to their kept files), "
                    f"{out['messages_deleted']} messages, archived "
                    f"{out.get('dispatches_archived', 0)} dispatches + "
                    f"{out.get('outputs_archived', 0)} output bodies")

@command("memory migrate-to-v2", "chair",
         "move memory.db to its canonical v2 shard (var/db/memory/memory.db) via an "
         "online .backup(), verified table-by-table; the legacy "
         "capabilities/memory/memory.db is NEVER deleted — it stays as the quarantine "
         "copy until you retire it. Dry run by default; --apply performs the copy",
         arg("--dry-run", action="store_true"), arg("--apply", action="store_true"))
def cmd_memory_migrate_v2(args, k):
    if args.dry_run and args.apply:
        raise UsageError("pass --dry-run or --apply, not both")
    from holon.capabilities import memory as mem
    out = mem.migrate_to_v2(k.home, apply=bool(args.apply))
    _out(args, out, f"memory migrate-to-v2: {out['status']}"
         + (f" — {out.get('reason', '')}" if out.get("reason") else "")
         + ("" if out.get("apply") else " (dry run; --apply writes the shard)"))

@command("approval reroute-legacy", "any",
         "re-run the Sprint-4 approval router read-only over every starved "
         "approval wait (holding + venture/service shards) and bucket what each "
         "plan's approval SHOULD route to today: reroute_policy_auto / "
         "reroute_hod / reroute_ceo / stay_chair / unknown. Dry run by default "
         "and always writes the reversal manifest under var/reports/triage/; "
         "--apply (CHAIR ONLY) retargets READY approve stages — claimed "
         "approvals and works with no live approval are never touched",
         arg("--scope", default="all",
             help="holding | venture:<slug> | service:<slug> | all (comma-sep allowed)"),
         arg("--apply", action="store_true",
             help="perform the re-route (chair only; default is a dry-run)"),
         arg("--format", dest="fmt", choices=("text", "json"), default="text",
             help="output format"),
         mutates=True)
def cmd_approval_reroute_legacy(args, k):
    if args.apply and args.principal.kind != "chair":
        raise PermissionError("`approval reroute-legacy --apply` is a chair command")
    from holon.integrity import approval_triage as at
    scopes = [s.strip() for s in str(args.scope or "all").split(",") if s.strip()]
    result = at.reroute_all(k.home.root, scopes=scopes, config=k.config)
    # The manifest lands BEFORE any mutation: it is the reversal record.
    mpath = at.write_reroute_manifest(result, at.reroute_manifest_path(k.home.root))
    result["manifest_path"] = str(mpath)
    if args.apply:
        actor = args.principal.actor or "chair"
        result = at.apply_reroute(k.home.root, result, actor=actor)
        at.write_reroute_manifest(result, mpath)
    if args.fmt == "json":
        text = json.dumps(result, indent=2, sort_keys=True, default=str)
    else:
        text = at.render_reroute_text(result) + f"\nmanifest: {mpath}"
    _out(args, result, text)
    return 0

@command("keys list", "chair", "the Chair key files in the default key dir, and which belong to this "
         "instance -- a scratch instance's key outlives it; deletion is yours, by hand",
         arg("--orphans", action="store_true", help="only the files this instance does not claim"),
         mutates=False, readonly=True)
def cmd_keys_list(args, k):
    d = Path(k.auth.chair_key_path()).expanduser().parent
    mine = Path(k.auth.chair_key_path()).name
    files = sorted(d.glob("*.chair")) if d.is_dir() else []
    rows = [{"file": f.name, "instance": f.stem, "size": f.stat().st_size,
             "mtime": datetime.fromtimestamp(f.stat().st_mtime, timezone.utc).isoformat()[:19],
             "this_instance": f.name == mine} for f in files]
    if args.orphans:
        rows = [r for r in rows if not r["this_instance"]]
    _out(args, rows, "\n".join(f"{r['file']}  {r['size']}B  {r['mtime']}"
                                + ("" if r["this_instance"] else "  (no local instance claims it)")
                                for r in rows) or "no key files")

@command("keys secure", "chair", "enforce the key dir's invariant: dir 0700, every key 0600, no "
         "extended ACL -- measured live 2026-11-23, the dir was 0770 with a DEFAULT ACL granting the "
         "agent user rwx, so a chmod alone lasted until the next key is minted. Dry run unless "
         "--apply", arg("--apply", action="store_true"), mutates=False)
def cmd_keys_secure(args, k):
    from holon.integrity import keys as keys_mod
    out = keys_mod.secure(k, apply=args.apply)
    before = out["before"]
    after = out.get("after") or {}
    mode_line = (f"  dir mode {before['dir_mode']} -> {after.get('dir_mode')}"
                 if args.apply else f"  dir mode {before['dir_mode']} (dry run)")
    _out(args, out, "\n".join(
        [f"key dir {out['dir']}", mode_line, f"  files {len(before['files'])}",
         (f"  {len(out['changed'])} changes applied" if args.apply else "  nothing changed"),
         *[f"  ! {e}" for e in out["errors"]],
         "  acl: " + (after.get("dir_acl") or before["dir_acl"])]))

@command("keys gc", "chair", "collect Chair key files no live instance claims (a key whose own "
         "instance database is still here is live, wherever the sweep runs from): they move to "
         "keys.quarantine/, so a recovery is a mv",
         arg("--keep", action="append", default=[], help="a key file to keep, by name (repeat)"),
         arg("--apply", action="store_true"), arg("--force", action="store_true",
                                                      help="unlink rather than quarantine"))
def cmd_keys_gc(args, k):
    from holon.integrity import keys
    p = keys.plan(k, keep=args.keep)
    if not args.apply:
        _out(args, p, f"{len(p['keys'])} key files, {len(p['orphans'])} orphans, {len(p['kept'])} kept "
                      f"(dry run; --apply collects the orphans)")
        return
    out = keys.apply(k, p, force=args.force)
    _out(args, out, f"collected {len(out['removed'])} orphan key file(s) "
                    f"({out['quarantine'] or 'unlinked'}), kept {len(out['kept'])}")

@command("incident waive", "chair", "record why a closed incident's fix carries no guard (a deliberate "
         "decision, not an omission; `holon doctor` checks for it)", arg("work_id"),
         arg("--note", required=True, help="why this fix needs no re-check"))
def cmd_incident_waive(args, k):
    k.auth._put(f"incident:{args.work_id}:waived", args.note[:400])
    _out(args, {"work": args.work_id, "waived": args.note[:400]},
         f"waived: {args.note[:80]}")

@command("incident waive-legacy", "chair", "record a waiver for every closed incident that has neither a "
         "guard nor a waiver (the legacy backlog; `holon doctor` checks for it)")
def cmd_incident_waive_legacy(args, k):
    out = k.waive_legacy_unguarded()
    _out(args, out, "\n".join(f"waived: {r['title']}" for r in out)
         or "no unguarded closed incidents")


@command("guards", "chair", "the registered incident guards (K-2): what re-checks a fixed defect on "
         "every heartbeat, and the incident each came from", mutates=False, readonly=True)
def cmd_guards(args, k):
    # `check` is a reserved word in SQLite, so the column must be quoted: unquoted, the query
    # dies at parse time with `sqlite3.OperationalError: near "check"` and the command reports
    # nothing at all — the one surface that names what re-checks each fixed defect. Measured
    # 2026-10-29 on the live instance, `holon guards` tracebacked on this line for every caller.
    rows = [dict(r) for r in k.wconn.execute(
        "SELECT g.work_id, g.name, g.`check`, g.timeout, g.created_at, t.title AS incident"
        " FROM guards g LEFT JOIN tasks t ON t.id = g.work_id ORDER BY g.created_at")]
    _out(args, rows, "\n".join(f"{r['name']:<30} {r['check']}  ← {r['incident']}" for r in rows)
         or "no guards registered: an incident fix's `guard` field registers one")

@command("audit walk", "any", "walk the audit trail's hash chain and report EVERY break, not "
         "just the first: which event, why it fails, and whether the tail was rewritten (G2)",
         mutates=False, readonly=True)
def cmd_audit_walk(args, k):
    from holon.core.db import walk_chain
    w = walk_chain(k.wconn, stop_at_first=False)
    lines = []
    for b in w["breaks"]:
        lines.append(f"seq {b['seq']:<8} {b['reason']:<10} {b['entity']}:{b['entity_id']}  "
                     f"{b['ts']}  by {b['actor']}" + (f"  — {b['note']}" if b["note"] else ""))
        # G2.1's own second draft: the walk named the break and not what it stepped over. Measured
        # 2026-10-31 on the live instance, the report said "1 separate events were edited or
        # removed" for a `re-linked` row whose predecessor was five rows back — so the operator
        # was told one event moved when three had been abandoned and nothing extended them. The
        # attestation names the second number, so it is printed.
        for s in b["skipped"]:
            lines.append(f"  ↳ skipped seq {s['seq']:<5} {s['entity']}:{s['entity_id']}  "
                         f"{s['ts']}  by {s['actor']}"
                         + (f"  — {s['note']}" if s["note"] else "  — (no note)"))
    for a in w["attestations"]:
        # An attestation does NOT heal the break, and it must not read as if it did. The Chair who
        # accepted the rows after the break is printed after the breaks, so the next reader sees
        # both facts in one walk: the chain is still broken, and a person took responsibility.
        lines.append(f"attested   seq {a['seq']:<8} by {a['actor']}  {a['ts']}  "
                     f"— the Chair accepted the break at seq {a['break_seq']}"
                     + (f": {a['note'][:120]}" if a["note"] else ""))
    if not lines:
        text = f"the chain holds: {w['checked']} events verified, no break"
    else:
        stepped = sum(len(b["skipped"]) for b in w["breaks"])
        # The shape is read from the rows, never from the count: two edits far apart are two
        # edits, and an operator reading "a single event was edited" beside two named seqs would
        # conclude one of them did not happen.
        if w["tail_rewritten"]:
            shape = ("the tail was REWRITTEN: every event from the first break onward also fails, "
                     "so nothing after it can be trusted")
        elif w["one_edited_row"]:
            shape = "a single event was edited, and every event after it still verifies"
        else:
            # The count an operator acts on includes what the chain stepped over: a fork that
            # abandoned three events is not "one separate event was edited or removed".
            shape = ("the rows between and after each break still verify; a skipped row is one "
                     "nothing extends" if stepped else
                     "the rows between and after the breaks still verify")
        text = (f"{w['checked']} events, {w['break_count']} break(s), {stepped} skipped "
                f"event(s): {shape}\n"
                + "\n".join(lines)
                + f"\nlast event that verifies: {w['last_ok_seq']}")
    _out(args, w, text)

@command("audit attest", "chair", "sign, with the Chair key, that the chain's break at seq N has "
         "been seen and the rows that follow are accepted (G2): the honest act for a chain that "
         "cannot be healed, recorded as a hash-chained event so it cannot be denied later",
         arg("--note", help="the Chair's own words, carried on the attestation event"))
def cmd_audit_attest(args, k):
    # `holon audit walk` names every break and what it stepped over; the number that is signed is
    # the one it reports, read here inside the capability rather than passed in — a count a caller
    # supplies is a count that can contradict the rows (G2.1's own defect, one write deeper).
    res = k.audit.attest(note=args.note)
    text = (f"attested the break at event {res['break_seq']} ({res['reason']}) as event "
            f"{res['seq']}, under the Chair key")
    if res["skipped_count"]:
        text += (f"; {res['skipped_count']} event(s) were skipped and are recorded as abandoned: "
                 + ", ".join(str(s["seq"]) for s in res["skipped"]))
    text += ("\nthe chain is not healed — it is attested: every event after the break still "
             "verifies, and `holon audit walk` will keep reporting the break, now beside this "
             "attestation")
    _out(args, res, text)

@command("audit truncate", "chair", "withdraw the events past a break the Chair cannot accept "
         "(the destructive half of G2): refuses without --force, and the refusal is written into "
         "the trail before it is honoured",
         arg("--through", type=int, metavar="SEQ",
             help="the last event to keep (default: the first break's own seq)"),
         arg("--force", action="store_true",
             help="required: the events past the break are deleted from the live chain"),
         arg("--note", help="the Chair's own words, carried on the withdrawal event"))
def cmd_audit_truncate(args, k):
    res = k.audit.truncate(through=args.through, note=args.note, force=args.force)
    _out(args, res, f"withdrew {res['withdrawn']} event(s) past seq {res['through']}"
                    f"\n{res['survive']}"
                    f"\nthe withdrawal is event-{k.audit.last_seq()} on entity 'audit', by the Chair")

@command("audit receipt", "any", "emit or verify a deterministic, timing-excluded offline run receipt "
         "over the hash-chained audit trail",
         arg("--work-id", help="scope receipt events to a work id"),
         arg("--run-id", help="scope receipt events to a run id"),
         arg("--verify", path=True, help="verify an existing receipt JSON file against this trail"),
         mutates=False, readonly=True)
def cmd_audit_receipt(args, k):
    from holon.integrity import receipts
    if args.verify:
        data = json.loads(Path(args.verify).read_text())
        res = receipts.verify_run_receipt(data, conn=k.wconn)
        _out(args, res, "receipt ok" if res["ok"] else "receipt FAILED: " + "; ".join(res["errors"]))
        return
    rcp = receipts.build_run_receipt(k.wconn, k.home, work_id=args.work_id, run_id=args.run_id)
    _out(args, rcp, f"receipt {rcp['receipt_digest'][:16]}  events={len(rcp['events'])}  breaks={rcp['chain_breaks']}")

@command("cap graduate", "chair", "scan the instance for department capabilities that are general "
         "enough to graduate into the universal kernel, score them by real execution telemetry, "
         "scrub host paths, and queue clean proposals into `merge-audit list` (the single intake)",
         arg("--scan", action="store_true", help="scan skills/@*, bylaws/units, departments/*/scripts, automations"),
         arg("--emit", path=True, help="also write the staged proposal JSON into this directory (diagnostic only)"),
         mutates=False)
def cmd_cap_graduate(args, k):
    proposal = _graduate_scan(k)
    # ONE INTAKE OWNER: clean candidates are queued into merge-audit list, not a loose JSON dump.
    queued = []
    for cand in proposal["candidates"]:
        item = queue_graduation(k, cand)
        queued.append(item["id"])
    out = {**proposal, "queued": queued}
    if args.emit:
        target = Path(args.emit).expanduser().resolve()
        target.mkdir(parents=True, exist_ok=True)
        (target / "graduation-proposal.json").write_text(json.dumps(out, indent=2))
        out["emitted"] = str(target / "graduation-proposal.json")
    _out(args, out, "\n".join(
        [f"{len(proposal['candidates'])} candidate(s) of {len(proposal['scanned_rows'])} scanned, "
         f"{len(queued)} queued for merge audit:"]
        + [f"  {c['kind']} {c['name']}  score={c['score']}  runs={c['runs']}  -> {c['proposed']}"
           for c in proposal["candidates"]]
        + ([f"  {len(proposal['rejected'])} rejected (not portable / no telemetry)"]
           if proposal["rejected"] else [])))


# The graduation scan lives kernel-side now (`holon/execution/graduation.py`) so the
# `[cadence] graduate_sweep_every_h` heartbeat sweep can run the same code the command does.
# These aliases keep `cap graduate` and its tests on the names they have always used.
from holon.execution import graduation as _graduation

_GRAD_HOME = _graduation._GRAD_HOME
_parametrize_paths = _graduation._parametrize_paths
_scrub_clean = _graduation._scrub_clean
_graduate_scan = _graduation.scan
_graduate_telemetry = _graduation.telemetry
queue_graduation = _graduation.queue


@command("cap graph", "any", "the capability graph: every unit, its services, and its consumes/pool edges "
         "(the registry as a graph rather than a directory)",
         arg("--unit", metavar="SLUG", help="only this unit's edges, with its closure and impact"),
         arg("--format", choices=("table", "mermaid", "json"), default="table"), mutates=False, readonly=True)
def cmd_cap_graph(args, k):
    from holon.bylaws import units
    g = units.graph(k)
    if args.unit:
        if args.unit not in g["units"]:
            raise ValueError(f"no unit {args.unit!r} (try `holon cap graph` for the whole set)")
        u = g["units"][args.unit]
        if args.format == "json":         # --format applies to one unit too, not only the whole set
            print(json.dumps({"unit": args.unit, "scope": u["scope"], "version": u["version"],
                              "services": g["services"].get(args.unit, []),
                              "consumes": g["consumes"].get(args.unit, []),
                              "used_by": g["used_by"].get(args.unit, []),
                              "closure": units.closure(k, args.unit, g),
                              "impact": units.impact(k, args.unit, g)}, indent=2, default=str))
            return
        out = {"unit": args.unit, "scope": u["scope"], "version": u["version"],
               "services": g["services"].get(args.unit, []),
               "consumes": g["consumes"].get(args.unit, []),
               "used_by": g["used_by"].get(args.unit, []),
               "closure": units.closure(k, args.unit, g), "impact": units.impact(k, args.unit, g)}
        _out(args, out, _render_unit(args, out))
        return
    if args.format == "json":
        # Print the document, do not route it through `_out` with an empty text: without `--json`
        # as well, `_out` prints the text argument, which is "" -- so `--format json` alone emitted
        # a blank line. The same fix the `--unit` branch already carries.
        print(json.dumps(g, indent=2, default=str, ensure_ascii=False))
        return
    if args.format == "mermaid":
        lines = ["graph LR"]
        for slug, outs in sorted(g["consumes"].items()):
            for o in outs:
                lines.append(f"  {slug} --> {o}")
        for slug, ds in sorted(g["pool"].items()):
            for d in ds:
                lines.append(f"  {slug} -.-> {d}")
        _out(args, {}, "\n".join(lines))
        return
    rows = [(s, g["units"][s]["scope"], g["units"][s]["version"] or "-",
             len(g["services"].get(s, [])), len(g["consumes"].get(s, [])),
             len(g["used_by"].get(s, []))) for s in sorted(g["units"])]
    # The proposals, under the declared set: a draft is a unit that does not exist yet, and
    # printing it as a row would make it read as one. Named, with its service count, so the
    # Chair's queue is visible from the same command that shows the registry.
    draft_lines = [f"  {d['slug']:<16} {'draft':<5} {'':<8} {len(d['services']):>2} svc  (proposed)"
                   for d in g.get("drafts", [])]
    _out(args, {"units": len(rows), "drafts": [d["slug"] for d in g.get("drafts", [])]},
         f"{len(rows)} units\n" + "\n".join(f"  {s:<16} {sc:<5} v{v:<8} {sv:>2} svc  "
                                             f"{c:>2} consumes  {u:>2} used by"
                                             for s, sc, v, sv, c, u in rows)
         + ("\n\nPROPOSED (not in the registry; the Chair promotes them):" if draft_lines else "")
         + ("\n" + "\n".join(draft_lines) if draft_lines else ""))

def _render_unit(args, out: dict) -> str:
    lines = [f"{out['unit']}  scope={out['scope']}  version={out['version'] or 'unversioned'}",
             f"  consumes: {', '.join(out['consumes']) or 'nothing'}",
             f"  used by:  {', '.join(out['used_by']) or 'nobody'}",
             f"  closure:  {' -> '.join(out['closure'])}",
             f"  impact:   {' -> '.join(out['impact'])}"]
    return "\n".join(lines)

@command("cap audit", "any", "the daily infrastructure audit: which bricks were exercised, which look "
         "redundant, which are missing, and which nobody has used -- each with the decision it implies",
         arg("--days", type=int, default=7, help="the window (default 7)"), mutates=False, readonly=True)
def cmd_cap_audit(args, k):
    # `--json` is the global flag now (it is repeatable after the subcommand), so this command no
    # longer declares its own copy — a second one would shadow the global and mean something
    # different depending on where the caller put it.
    from holon.bylaws import units
    a = units.audit(k, args.days)
    if args.json:
        _out(args, a)
        return
    c = a["counts"]
    out = [f"the capability layer over {a['days']} day(s): {c['units']} units,"
           f" {c['exercised']} exercised, {c['redundant']} function collisions,"
           f" {c['missing']} undeclared, {c['stale']} stale"
           + (f", {c['drafts']} proposed" if c['drafts'] else "")
           + (f", {c['unrecorded']} run(s) with NO closure recorded"
              f" (recording began {a['recording_since'][:16]})" if c['unrecorded'] else ""),
           "",
           "EXERCISED (what earned its keep):"]
    out += [f"  {e['unit']:<16} {e['runs']:>3} run(s)  last {e['last'][:16]}"
            for e in a["exercised"][:12]] or ["  nothing ran"]
    out += ["", "REDUNDANT (same function -- read the pairs, then rule):"]
    out += [f"  {r['function']:<12} {', '.join(r['services'])}" for r in a["redundant"][:10]] \
        or ["  no collisions"]
    out += ["", "MISSING (exists and no unit declares it -- adopt or acknowledge):"]
    out += [f"  {m['name']:<28} {m['dept'] or 'org'}" for m in a["missing"][:12]] or ["  none"]
    out += ["", "STATIC INTEGRITY (routes resolve, fences closed, everything declared): holon capability doctor"]
    out += ["", "STALE (no run in the window -- the date is the unit's own last update):"]
    out += [f"  {s['unit']:<16} updated {s['updated_at'][:16]}" for s in a["stale"][:12]] or ["  none"]
    _out(args, a, "\n".join(out))

@command("cap store", "any", "where a capability's data lives (its `store` sibling, beside the brick the "
         "manifest names) -- the one rule that makes a brick relocatable: code in the distribution, "
         "data in the instance",
         arg("unit", metavar="SLUG"), mutates=False, readonly=True)
def cmd_cap_store(args, k):
    from holon.bylaws import units
    p = units.store(k, args.unit)
    _out(args, {"unit": args.unit, "store": str(p)},
         f"{args.unit}'s store: {p}\n"
         "a brick resolves it from the manifest's root, never from its own hard-coded path")

@command("cap fetch", "any", "a capability and everything it depends on: the unit, its services, and its "
         "transitive closure, each with its version and whether it is pooled by a department",
         arg("unit", metavar="SLUG"), mutates=False, readonly=True)
def cmd_cap_fetch(args, k):
    from holon.bylaws import units
    g = units.graph(k)
    if args.unit not in g["units"]:
        raise ValueError(f"no unit {args.unit!r} (try `holon cap graph`)")
    out = []
    for slug in units.closure(k, args.unit, g):
        u = g["units"][slug]
        out.append({"unit": slug, "scope": u["scope"], "version": u["version"],
                    "owner": u["owner"], "updated_at": u["updated_at"],
                    "services": g["services"].get(slug, []),
                    "pooled_by": g["pool"].get(slug, [])})
    _out(args, {"units": out},
         "\n".join(f"{o['unit']:<16} v{o['version'] or '-':<8} {o['owner'] or '-':<16} "
                    f"{len(o['services'])} svc  pooled by {', '.join(o['pooled_by']) or 'nobody'}"
                    for o in out))

@command("cap list", "any", "list capability folders under $HOLON_HOME/capabilities/ (optional --dept filter)",
         arg("--dept", dest="dept", default=None, help="prioritize capabilities linked to this department"),
         mutates=False, readonly=True)
def cmd_cap_list(args, k):
    from holon.capabilities import cap_dirs
    rows = cap_dirs.discover_capabilities(k.home, dept=args.dept)
    if not rows:
        return _out(args, rows, "no capability directories found")
    lines = [
        f"{r['name']:<20} {'*' if r['linked_to_dept'] else ' '} {r['script_count']:>2} script(s)  "
        f"{','.join(r['linked_depts'][:4]) or '-'}"
        for r in rows
    ]
    _out(args, rows, "\n".join(lines))


@command("cap inspect", "any", "inspect one $HOLON_HOME/capabilities/<name>/ folder and its scripts",
         arg("name"), mutates=False, readonly=True)
def cmd_cap_inspect(args, k):
    from holon.capabilities import cap_dirs
    r = cap_dirs.inspect_capability(k.home, args.name)
    lines = [
        f"{r['name']} ({'manifest' if r['has_manifest'] else 'folder'})",
        f"  desc:    {r['description'] or '-'}",
        f"  scripts: {', '.join(r['scripts'][:12]) or '(none)'}",
        f"  linked:  {', '.join(r['linked_depts']) or '(none)'}",
    ]
    _out(args, r, "\n".join(lines))


@command("cap invoke", "employee", "invoke a discovered script inside $HOLON_HOME/capabilities/<name>/",
         arg("name"), arg("entrypoint"),
         arg("--arg", dest="call_args", action="append", default=[], help="argument passed through (repeatable)"))
def cmd_cap_invoke(args, k):
    from holon.capabilities import cap_dirs
    from holon.core import runtime_hooks
    from holon.execution import plane_bridge

    if not runtime_hooks.plane_hooks_installed():
        from holon.planes.runtime_wiring import install_plane_hooks
        install_plane_hooks()
    detail = cap_dirs.inspect_capability(k.home, args.name)
    meta = detail.get("meta") if isinstance(detail.get("meta"), dict) else {}
    declared_clause = meta.get("external_action_clause")
    r = plane_bridge.gate_tool_invocation(
        k,
        event_kind="cap_invoke",
        target_name=args.name,
        action=args.entrypoint,
        extra_args=list(args.call_args or []),
        declared_clause=declared_clause,
        repo_root=Path(detail["path"]),
        entry_rel_path=args.entrypoint,
        execute_fn=lambda: cap_dirs.invoke_capability(k.home, args.name, args.entrypoint, list(args.call_args or [])),
    )
    text = (r.get("stdout") or "").rstrip() or (r.get("stderr") or "").rstrip() or f"rc={r.get('rc')}"
    _out(args, r, text)
    return 0 if r.get("ok") else (r.get("rc") or 1)


@command("cap impact", "any", "what a change to a capability touches: everything that transitively consumes it",
         arg("unit", metavar="SLUG"), mutates=False, readonly=True)
def cmd_cap_impact(args, k):
    from holon.bylaws import units
    g = units.graph(k)
    if args.unit not in g["units"]:
        raise ValueError(f"no unit {args.unit!r} (try `holon cap graph`)")
    hits = units.impact(k, args.unit, g)
    _out(args, {"unit": args.unit, "impact": hits},
         f"{args.unit} is consumed by {len(hits)} unit(s):\n"
         + ("\n".join(f"  {h}  (v{g['units'][h]['version'] or '-'})" for h in hits) or "  nobody"))

@command("bylaws sync", "chair", "regenerate the units tables from $HOLON_HOME/bylaws/units/*.toml "
         "(the only writer; refuses on a manifest that does not parse)")
def cmd_bylaws_sync(args, k):
    from holon.bylaws import units
    out = units.sync(k)
    _out(args, out, f"{out['units']} units, {out['services']} services")

@command("bylaws emit", "chair", "derive bylaws/registry.md from the synced units (U3): the unit tree, "
         "the services each offers, and the consumption graph")
def cmd_bylaws_emit(args, k):
    from holon.bylaws import units
    if not k.wconn.execute("SELECT 1 FROM units LIMIT 1").fetchone():
        raise ValueError("nothing synced yet: `holon bylaws sync` first")
    p = units.emit(k)
    _out(args, {"path": str(p)}, f"registry written to {p}")

@command("bylaws draft", "employee", "propose a unit manifest from a capability your department keeps "
         "running ad hoc (A10): it lands in bylaws/drafts/ and changes nothing until the Chair promotes it",
         arg("slug"), arg("--charter", required=True), arg("--service", required=True),
         arg("--command", required=True, shell=True), arg("--accepts"), arg("--returns"), arg("--note"),
         arg("--args"), arg("--health", shell=True), arg("--pool-of", action="append", default=[]),
         arg("--owner"))
def cmd_bylaws_draft(args, k):
    """The pooling workflow's proposal half: an employee names a script their department keeps
    running and what it is for; the manifest lands in the drafts area, seeding nothing."""
    from holon.bylaws import units
    p = units.draft(k, args.slug, args.charter, args.service, args.command,
                    accepts=args.accepts or "", returns=args.returns or "", note=args.note or "",
                    health=args.health or "", pool_of=args.pool_of, owner=args.owner or "",
                    args=getattr(args, "args", "") or "")
    _out(args, {"draft": str(p)},
         f"drafted {args.slug} -> {p}\n  it seeds nothing; the Chair promotes it: "
         f"holon bylaws promote {args.slug}")

@command("bylaws promote", "chair", "move a draft unit into bylaws/units/ after validation (A10): "
         "the ruling that makes a proposed capability part of the organization",
         arg("slug"))
def cmd_bylaws_promote(args, k):
    from holon.bylaws import units
    p = units.promote(k, args.slug, args.principal.actor)
    _out(args, {"unit": str(p)}, f"promoted {args.slug} -> {p}\n  `holon bylaws sync` to load it")

@command("capability list", "any", "[bylaws unit_services alias; prefer `holon cap list` for $HOLON_HOME/capabilities/] search the capability registry: every route this organization "
         "owns, by kind, function, utility, owner, unit or free text. The dimension an agentic "
         "loop sorts on (holon capability list --function publish --utility core)",
         arg("--kind"), arg("--function"), arg("--utility"), arg("--unit"), arg("--owner"),
         arg("--effect"), arg("--dept"), arg("--text"), arg("--sort", default="function"),
         mutates=False, readonly=True)
def cmd_capability_list(args, k):
    """The registry, queryable. Before this command the only ways to ask "what can I use to X?"
    were to read bylaws/registry.md as prose or to query the SQL views by hand — so an agent
    had to know the registry existed, and a human had to read every note to sort anything."""
    from holon.bylaws import units
    rows = units.query(k, kind=args.kind, function=args.function, utility=args.utility,
                       unit=args.unit, owner=args.owner, effect=args.effect, dept=args.dept,
                       text=args.text, sort=args.sort)
    if args.json:
        _out(args, rows)
        return
    if not rows:
        print("no capability matches that filter")
        return
    print(f"{'UNIT':<14} {'SERVICE':<26} {'KIND':<11} {'FUNCTION':<14} {'UTILITY':<11} COMMAND")
    for r in rows:
        print(f"{r['unit']:<14} {r['service']:<26} {(r['kind'] or '-'):<11} "
              f"{(r['function'] or '-'):<14} {(r['utility'] or '-'):<11} {r['command']}")
    print(f"\n{len(rows)} capability(ies). `holon capability show <unit>:<service>` for one in full.")
    # AND WHAT THE FILTER DOES NOT REACH. An exact filter on `function` omits every capability
    # that declares no function at all, so a reader who asks "which capabilities publish?"
    # and gets two rows cannot tell "two capabilities publish" from "two capabilities say so".
    # Measured 2026-11-12: 38 declared capabilities, the taxonomy carried by the six manifests
    # this build authored and by nothing else — so every function query returned a partial
    # answer that looked complete. The absence is now stated, once, on the listing.
    total, unfilled = k.wconn.execute(
        "SELECT COUNT(*), SUM(CASE WHEN coalesce(kind,'')='' OR coalesce(function,'')='' "
        " OR coalesce(utility,'')='' THEN 1 ELSE 0 END) FROM unit_services").fetchone()
    if unfilled:
        print(f"{unfilled} of {total} declared capabilities declare no taxonomy "
              f"(kind/function/utility), so no filter on those fields reaches them: "
              f"the sortable set is {total - unfilled}, not {total}.")

@command("capability show", "any", "[bylaws unit_services alias; prefer `holon cap list` for $HOLON_HOME/capabilities/] one capability in full: its route, its contract, its taxonomy, "
         "and the note that says which to prefer", arg("id"), mutates=False, readonly=True)
def cmd_capability_show(args, k):
    from holon.bylaws import units
    r = units.one(k, args.id)
    if r is None:
        raise ValueError(f"no such capability: {args.id!r} (holon capability list to see them)")
    if args.json:
        _out(args, r)
        return
    for key in ("unit", "service", "kind", "function", "utility", "architecture", "command", "args",
                "accepts", "returns", "effect", "output", "note", "health", "owner", "pooled_to",
                "charter", "roots"):
        v = r.get(key)
        if v in (None, "", [], ()):
            continue
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        print(f"{key}: {v}")

@command("cap integrity", "any", "the AD/RG coupling: every decision and regression record resolved to the "
         "check that falsifies it. Reports HOLDS / VIOLATED / UNBOUND / DRIFTED / PROSE / UNDECLARED, "
         "and the one number that matters -- how many records the system actually enforces",
         arg("--unit", help="scope to one capability's records"), mutates=False, readonly=True)
def cmd_cap_integrity(args, k):
    from holon.integrity import integrity, rules
    results = integrity.run(k, unit=getattr(args, "unit", None))
    rows = [{"id": r.record.id, "kind": r.record.kind, "state": r.state,
             "check": r.record.check, "violations": r.violations, "detail": r.detail}
            for r in results]
    s = integrity.summarise(rows)
    # The unparsed files belong in THIS count too, not only in `capability doctor`'s. They were
    # collected in `rules.UNPARSED` and printed by the doctor alone, so the two commands disagreed
    # about the corpus's size on the same tree -- which is the defect this layer exists to remove,
    # one level down. A file that tried to be a record and did not parse is part of the denominator.
    unparsed = list(rules.UNPARSED)
    # **A `--unit` RUN ANSWERS FOR THAT UNIT, INCLUDING ITS UNPARSED FILES.** `records()` walks the
    # whole tree and `UNPARSED` is module state, so the list arrives instance-wide: measured 2026-11-15,
    # `cap integrity --unit crm` printed another unit's broken file and exited 1 for a unit whose own
    # corpus was clean. Filter the list to the unit's own tree, which is the question the caller asked.
    _unit = getattr(args, "unit", None)
    if _unit:
        # **A NAMED UNIT THAT DOES NOT EXIST IS AN ERROR, NOT AN EMPTY CORPUS.** Measured 2026-11-15:
        # `--unit nosuchunit` printed "0 records ... ENFORCED: 0 of 0" and exited 0, while
        # `capability show` raises `no such capability: …` for the same slug. A false green on a named
        # unit is worse than a refusal, and two answers to one bad slug is the defect.
        _row = k.wconn.execute("SELECT roots FROM units WHERE slug=?", (_unit,)).fetchone()
        if not _row:
            # A LOOKUP FAILURE, NOT A NEW EXIT PATH. This raised `SystemExit(string)`, and the broker
            # maps a non-int code to 2 -- "the invocation was wrong, nothing ran" -- for a slug that
            # is merely absent, so an agent branching on the code was told to fix its argv when the
            # unit was the problem. `NotFound` is what `main()` already answers as exit 1 with a
            # JSON body, and it is the class the SERVICE layer raises for every other miss ("no
            # task", "no run", "no department"), so the envelope holds, the code stops lying, and
            # the class stops differing. Measured 2026-11-16 through the broker's own mapping:
            # code 2 and 0 bytes on stdout under `--json`.
            from holon.execution.work import NotFound
            raise NotFound(f"no such unit {_unit!r} (try `holon cap graph`)")
        unparsed = [p for p in unparsed if f"/capabilities/{_unit}/" in p.replace(os.sep, "/")]
        # A unit whose records live OUTSIDE `<home>/capabilities/<slug>/` has no corpus here at all --
        # `records()` walks `capabilities/` only. An instance may root one elsewhere. Say so rather than reporting a clean
        # empty one, which is the "no data" vs "no store" lie the extstore fix removed.
        if not rows and not unparsed and _row[0] and "/capabilities/" not in _row[0]:
            raise NotFound(
                f"unit {_unit!r} keeps its records outside capabilities/ ({_row[0][:60]}...); the "
                "AD/RG corpus is scanned under <home>/capabilities only, so there is nothing to "
                "enforce for it here")
    bad = any(r["state"] in ("VIOLATED", "UNBOUND") for r in rows) or bool(unparsed)
    _ruleless = rules.undeclared_rules()
    if args.json:
        _out(args, {"summary": s, "results": rows, "unparsed": unparsed,
                    "rules_without_a_declared_record": _ruleless})
        return 1 if bad else 0
    for st in ("VIOLATED", "UNBOUND", "DRIFTED", "UNDECLARED", "PROSE", "HOLDS"):
        group = [r for r in rows if r["state"] == st]
        if not group:
            continue
        print(f"\n{st} ({len(group)}):")
        for r in group:
            print(f"  {r['id']:<14} {r['check'] or '-'}")
            for v in r["violations"][:3]:
                print(f"      - {v}")
            if r["detail"]:
                print(f"      {r['detail']}")
    st = s["states"]
    print(f"\n{s['total']} records \u00b7 {st.get('HOLDS',0)} holding \u00b7 {st.get('VIOLATED',0)} violated "
          f"\u00b7 {st.get('UNBOUND',0)} unbound \u00b7 {st.get('DRIFTED',0)} drifted "
          f"\u00b7 {st.get('PROSE',0)} prose \u00b7 {st.get('UNDECLARED',0)} undeclared"
          + (f" \u00b7 {len(unparsed)} unparsed" if unparsed else ""))
    for f in unparsed:
        print(f"  unparsed: {f}")
    if _ruleless:
        # Reported, not gated. A rule that names no record has no claim to contradict, so
        # `_run_one`'s DRIFTED check cannot apply to it -- but the corpus's bookkeeping should still
        # say which rules are unaccounted for, the same way it says which records are unbound.
        print(f"\nRULES WITH NO DECLARED RECORD ({len(_ruleless)}):")
        for rid in _ruleless:
            print(f"  {rid}")
    print(f"ENFORCED: {s['enforced']} of {s['total']} (the corpus's real size)")
    # RETURN the code, do not raise it. `main()` is a function the broker calls (`isolation.py:122`
    # reads its return value), so a command that exits by raising answers a different contract from
    # the other 156: the caller that uses `main()` as a function gets an exception where the exit
    # contract promises an int. The broker happened to convert it correctly, and the one-fence guard
    # could not see this command at all -- it reads `SystemExit` as "argparse refused the argv".
    return 1 if bad else 0

@command("capability doctor", "any", "[bylaws unit_services alias; prefer `holon cap list` for $HOLON_HOME/capabilities/] the capability layer's integrity check: every declared route "
         "that resolves, every pooled unit with a closed fence, and every first-party capability "
         "that nothing declares (the same finding lint reports, as a command a fleet can run)",
         mutates=False, readonly=True)
def cmd_capability_doctor(args, k):
    from holon.bylaws import units
    out = units.doctor(k)
    # **THE COUPLING IS COMPUTED BEFORE EITHER ARM PRINTS.** The `--json` arm used to `_out()` and
    # `raise` on `out["problems"]` alone, which meant (a) a fleet running `--json` got exit 1 for the
    # 26-item backlog the text arm deliberately does not gate on, and (b) the JSON never carried the
    # AD/RG verdict at all -- VIOLATED, UNBOUND and a broken rule module were invisible to the only
    # consumers that parse. Two dispatch arms with different gate semantics for one command is the
    # same defect as a verdict that does not reach the exit code, one level down.
    from holon.integrity import integrity as _ig
    from holon.integrity import rules as _rules
    coupling: dict = {"available": False}
    _coupling_bad = 0
    try:
        _rs = _ig.run(k, load_units=True)
        _s = _ig.summarise([{"state": r.state} for r in _rs])
        # The gate's own contract, the same one `cap integrity` uses: VIOLATED and UNBOUND are a
        # promise the system cannot keep. DRIFTED warns -- a check proving the wrong thing is a
        # defect, but not a broken build -- and it is printed, not swallowed. The doctor used to
        # raise on VIOLATED alone, so a record naming a rule no module registers (or a rule module
        # that failed to import) read as a clean layer on the daily tick: measured 2026-11-15, exit 0
        # with two UNBOUND records and a non-empty LOAD_ERRORS.
        _coupling_bad = (_s["states"].get("VIOLATED", 0) + _s["states"].get("UNBOUND", 0)
                         + len(_rules.UNPARSED))
        coupling = {"available": True, **_s, "unbound": _s["states"].get("UNBOUND", 0),
                    "drifted": _s["states"].get("DRIFTED", 0),
                    "load_errors": dict(_ig.LOAD_ERRORS), "unparsed": list(_rules.UNPARSED)}
    except Exception as e:
        # A coupling that cannot run is a problem, not an absence: report it as one.
        coupling = {"available": False,
                    "error": f"{type(e).__name__}: {e}"}
        out["problems"].append({"kind": "coupling.unavailable", "where": "holon cap integrity",
                                "message": f"the AD/RG coupling could not run: {e}"})
        _coupling_bad = 1
    # **ONE SPLIT, READ BY BOTH ARMS.** This was computed twice -- once inside the JSON branch and
    # again for the text branch -- from the same list by the same rule. Two copies of one predicate
    # is one copy that can be corrected and one that cannot, and the JSON arm's copy was the one
    # nothing printed: a reader comparing the exit code with the text output would be comparing two
    # computations. The comments below explain the split once, for both.
    #
    # Split the problems into BROKEN (a declared route that cannot run, a coupling that cannot load)
    # and BACKLOG (work to do: executables nobody declared, fences nobody closed). The gate fails on
    # the first and counts the second, because a daily page spent on a to-do list is a page the
    # operator stops reading. The backlog is printed either way -- it is still work, and it still has
    # an owner; it just does not wake anyone at 06:00.
    _broken = [p for p in out["problems"] if p["kind"] not in _DOCTOR_BACKLOG]
    if args.json:
        out = {**out, "coupling": coupling}
        _out(args, out)
        return 1 if (_broken or _coupling_bad) else 0
    # The two health views answer different questions and neither is complete alone: this one is
    # STATIC integrity (does every route resolve, is every fence closed, is everything declared),
    # and it is a pass/fail a fleet can run on every tick. `cap audit` is the OPERATIONAL view --
    # what ran, what is redundant, what nobody used, and whether the recording itself has a gap --
    # and it is a ranked report a human reads. Naming the seam is the integration; merging two
    # different shapes would cost the fleet its gate.
    print("not answered here (the operational questions): holon cap audit --days 7")
    #
    # **EACH PROBLEM IS PRINTED ONCE.** The text arm used to loop over `out["problems"]` and then loop
    # over `_broken` again, so every broken problem appeared twice -- measured on a scratch home with
    # one dead route, `bylaws.command` printed two identical lines. A list that repeats its most important
    # row trains the reader to skim it, which is the opposite of what a gate's output is for.
    _backlog = [p for p in out["problems"] if p["kind"] in _DOCTOR_BACKLOG]
    for p in _broken:
        print(f"  {p['kind']:<14} {p['where']:<34} {p['message']}")
    for p in _backlog:
        print(f"  {p['kind']:<14} {p['where']:<34} {p['message']}")
    if _backlog:
        from collections import Counter as _C
        print(f"  backlog ({len(_backlog)}, not gating): "
              + ", ".join(f"{k} x{v}" for k, v in sorted(_C(p['kind'] for p in _backlog).items())))
    # The AD/RG coupling is static integrity too -- does every recorded rule still have its check --
    # so the doctor carries its count AND its verdict. The full per-record report is `cap integrity`;
    # one line here keeps the per-tick gate honest about how much of the corpus is actually enforced.
    if coupling["available"]:
        _cs = coupling.get("states", {})
        print(f"AD/RG coupling: {coupling['enforced']} of {coupling['total']} records enforced "
              f"({_cs.get('VIOLATED', 0)} violated, {coupling['unbound']} unbound, "
              f"{coupling['drifted']} drifted, {_cs.get('UNDECLARED', 0)} undeclared, "
              f"{len(coupling['unparsed'])} unparsed) \u2014 holon cap integrity")
        for cap, err in sorted(coupling["load_errors"].items()):
            print(f"  coupling.load    {cap:<34} the rule module failed to import: {err}")
    else:
        # A coupling that cannot run is a problem, not an absence: say so in the verdict's own voice.
        print(f"AD/RG coupling: UNAVAILABLE ({coupling['error']}) \u2014 holon cap integrity")
    # VIOLATED is a recorded invariant the live store breaks; UNBOUND is a record naming a rule
    # nothing registers, or a rule module that will not load; an unparsed record file is the corpus's
    # own count being wrong. All three are "the layer cannot keep a promise it says it keeps". A
    # DRIFTED record is a check proving the wrong thing, which is a defect to fix, not a build break.
    return 1 if (_broken or _coupling_bad) else 0

# What the doctor GATES on versus what it REPORTS. A gate that fails for a backlog is a gate nobody
# reads: measured 2026-11-14, the doctor exited 1 with 27 problems of which only 1 was broken now
# (a dead route) and 26 were work to do (18 undeclared, 8 open fences). It is the daily gate, and the
# healing config opens an incident at 3 consecutive schedule failures -- so it would have paged the
# operator every three days for a backlog, until the backlog cleared. A page means "something is
# broken", and spending it on a to-do list is how an operator learns to ignore pages.
_DOCTOR_BACKLOG = {"capability.undeclared", "bylaws.fence"}

@command("restore", "chair", "restore a backup into this instance (verifies its checksums first)", arg("path", path=True),
         arg("--force", action="store_true", help="required: the instance's current state is replaced"),
         arg("--verify-only", action="store_true"))
def cmd_restore(args, k):
    from holon.integrity import backup
    if args.verify_only:
        r = backup.verify(args.path)
        _out(args, r, "backup intact" if not r["corrupt"] else f"CORRUPT: {r['corrupt']}")
        return 1 if r["corrupt"] else 0
    if not args.force:
        raise ValueError("restore replaces this instance's state; pass --force (take a backup first)")
    out = backup.restore(k, args.path)
    # The manifest records whether every tree was carried. A restore of a backup that COULD
    # NOT carry one is a success for what it did and a warning about what it did not: the tree
    # that failed keeps its live copy, and the instance is a mix of two timelines unless the
    # operator is told which one it is not holding.
    if out.get("partial"):
        names = "; ".join(f"{f['tree']} ({f['error'][:60]})" for f in out["failures"])
        _out(args, out, f"restored from {out['restored_from']} -- PARTIAL: the backup could not "
                        f"carry {names}, so that tree kept its live copy and is NOT from this "
                        f"backup. Run `holon doctor`")
    else:
        _out(args, out, f"restored from {out['restored_from']}; run `holon doctor`")

@command("adapter test", "chair", "run the harness conformance suite against a driver, or the "
         "supervisor conformance suite against a supervisor command (CONTRACT §12)",
         arg("driver", nargs="?", help="a driver name — omit with --supervisor"),
         arg("--workdir", path=True, help="scratch directory (default: a temporary one)"),
         arg("--clauses", help="comma list of clauses to run (default: all)"),
         arg("--timeout", type=float, metavar="S",
             help="the whole run's budget in seconds (default: 3600); clauses past it report "
                  "out of time rather than a broken harness"),
         arg("--supervisor", metavar="CMD", shell=True, help="test this supervisor command: it reads the prepared "
             "run JSON on stdin, runs the body, renews the lease, enforces the timeout, and hands the "
             "body in (`holon adapter test --supervisor '…'` — the scripted fixture spends no model calls)"))
def cmd_adapter_test(args, k):
    if args.supervisor:
        from holon.integrity import supervisor_conformance
        report = supervisor_conformance.run_supervisor(
            k, args.supervisor, args.clauses.split(",") if args.clauses else None,
            timeout_s=getattr(args, "timeout", None))
    else:
        if not args.driver:
            raise UsageError("a driver name, or --supervisor <cmd>")
        from holon.integrity import conformance
        report = conformance.run(k, args.driver, args.workdir,
                                args.clauses.split(",") if args.clauses else None,
                                timeout_s=getattr(args, "timeout", None))
    _out(args, report, "\n".join(f"{'pass' if c['ok'] else 'FAIL'}  {c['clause']:<22} {c['detail']}"
                                 for c in report["clauses"]) + f"\n{report['passed']}/{len(report['clauses'])} passed")
    return 0 if report["passed"] == len(report["clauses"]) else 1

@command("broker", "kernel", "serve the organization to agents running as [isolation] agent_user (a user service)",
         mutates=False)
def cmd_broker(args, k):
    import pwd
    import signal
    import threading
    from holon.execution import isolation
    iso = k.isolation
    if not iso:
        raise ValueError("[isolation] agent_user is not set: agents run as this user and need no broker")
    allowed = {pwd.getpwnam(iso["agent_user"]).pw_uid, os.getuid()}
    home = str(k.home.root)
    k.close()
    print(f"holon broker on {iso['broker']} for uids {sorted(allowed)}", flush=True)
    # SIGTERM/SIGINT used to take the default disposition: the process died mid-`accept()`
    # or mid-request with the listening socket still bound. The stop event lets the accept
    # loop (0.5 s poll) close the socket and return cleanly -- under the supervisor the
    # child's stop is part of the daemon's drain budget, not a signal-default accident.
    stop = threading.Event()

    def _term(signum, frame):
        stop.set()
    signal.signal(signal.SIGTERM, _term)
    signal.signal(signal.SIGINT, _term)
    isolation.serve_broker(home, iso["broker"], allowed, stop=stop)

@command("isolation plan", "chair", "the one-time setup that runs agents as [isolation] agent_user: a script for "
         "root and the ACLs this user applies", arg("--write", metavar="FILE", path=True, help="write the root script here"),
         mutates=True)
def cmd_isolation_plan(args, k):
    from holon.execution import isolation
    plan = isolation.setup_plan(k)
    # `--write` names a path for review; the default is the durable one inside the instance, so
    # the sequence's step 1 and the file it names survive a reboot and the tmpfiles sweep. A
    # deterministic plan's output is a cache, not a deliverable: writing it on every run means
    # regenerating it is just running the command again (2026-10-25: the docs named /tmp, and the
    # Chair's live `sudo sh` found no file — nothing re-created it, because nothing owned it).
    target = Path(args.write) if args.write else Path(plan["setup_script"])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(plan["root_script"])
    # The plan is reachable from a cold start: with no agent user named it proposes one (the
    # name the root script creates), and the operator's step is to write it into holon.toml
    # rather than to guess it before the plan can be produced at all.
    first = (f"1. as root, once: sudo sh {target}   (written here; `holon isolation plan` regenerates it)\n" if args.write else
             # WITHOUT `--write` the script is the plan's own step 1 and must be labelled as one.
             # Measured 2026-10-23 on the live instance: the raw script was printed and the
             # numbered list then began at "1.5.", so an operator counting along had no step 1
             # — the 46-line shell they were told to read was the one step with no label. The
             # numbering is the whole document; a headless step is where a reader skims.
             f"1. as root, once: review this script and run it with sudo (also written to {target}; `holon isolation plan` regenerates it)\n{plan['root_script']}\n")
    steps = [first]
    if plan.get("proposed"):
        steps.append(f"1.5. done for you: the script above records {plan['agent_user']} in "
                     f"{k.home.root / 'isolation' / 'agent-user'}, which the kernel reads when "
                     "holon.toml is silent (an [isolation] block you write always wins). "
                     "To see it, or to override it: cat that file\n"
                     f"\x20\x20\x20\x20 [isolation]\n\x20\x20\x20\x20 agent_user = \"{plan['agent_user']}\"\n"
                     f"\x20\x20\x20\x20 runner = \"{plan['runner']}\"\n")
    if plan.get("refusals"):
        steps.append("! secret-root guard refused " + str(len(plan["refusals"])) +
                     " grant(s) — ISOLATION_REFUSED_SECRET_ROOT:\n" + "".join(
                         f"\x20 {r['code']}: {r['path']} ({r['mode']}) — {r['reason']}\n"
                         for r in plan["refusals"]))
    steps.append(f"2. as you: holon isolation apply --force   ({len(plan['acl'])} setfacl commands)\n"
                 "3. python3 install.py --systemd   (writes holon-broker, now that agent_user is set)\n"
                 f"4. holon doctor: the isolation checks probe what {plan['agent_user']} can reach\n\n"
                 f"writes: {', '.join(plan['writes']) or '-'}\n"
                 f"reads: {', '.join(plan['reads'])}\nruns: {plan['runs']}")
    _out(args, plan, "".join(steps))

@command("isolation apply", "chair", "apply the isolation ACLs (agents reach only their trees, run directories "
         "and binaries; every other entry on the way is denied to them)",
         arg("--force", action="store_true",
             help="confirm the whole-instance ACL rewrite: `holon isolation plan` first, and read it"))
def cmd_isolation_apply(args, k):
    from holon.execution import isolation
    # The one destructive command that had no gate at all (measured 2026-10-23, while deciding
    # what a chat surface may offer): `restore` and `keys gc` require an explicit `--force`, this
    # one rewrote every ACL between the kernel's user and every agent with a bare return-press.
    # `isolation plan` stays ungated on purpose — reading what would happen is how you decide
    # whether to spend the force.
    if not args.force:
        raise ValueError("isolation apply rewrites every ACL on this instance; pass --force "
                         "(read `holon isolation plan` first)")
    plan = isolation.setup_plan(k)
    failed = isolation.apply(plan)
    # THE EXIT CODE ANSWERS "IS THE BOUNDARY RIGHT?", NOT "DID EVERY SETFACL BYTE LAND?".
    #
    # A command that failed because the file is owned by the other user is EXPECTED: a tree the
    # operator owns and the agent writes into holds both, and a recursive setfacl cannot succeed
    # for either of them alone -- each user's pass sets what that user owns, and the two passes
    # together are the boundary. Measured live 2026-11-14: 30 such failures, every apply, and
    # the apply exited 1, so the operator was told the boundary was broken while it was complete.
    # The VERIFICATION is the authority: it reads every granted path back and names the ones the
    # ACL does not actually grant. Those are marked UNGUARDED, and only those fail the command.
    ungranted = [f for f in failed if f.startswith("UNGUARDED: ")]
    refused = [f for f in failed if not f.startswith("UNGUARDED: ")]
    _out(args, {"applied": len(plan["acl"]) - len(refused), "refused_by_another_owner": len(refused),
                "ungranted": ungranted, "root_owned_not_fenced": len(plan.get("root_owned_skipped") or []),
                "secret_root_refusals": plan.get("refusals") or []},
         f"applied {len(plan['acl']) - len(refused)} of {len(plan['acl'])}"
         + (f"; {len(refused)} command(s) were refused on a path the OTHER user owns "
            f"(each user's pass sets what that user owns; together they are the boundary)"
            if refused else "")
         + "".join(f"\nUNGUARDED {f[len('UNGUARDED: '):]}" for f in ungranted))
    return 1 if ungranted else 0

@command("mcp", "any", "serve the organization as MCP tools over stdio (for MCP-capable harnesses); "
         "default publishes the core tier, --all-tools the full agent surface",
         arg("--all-tools", dest="all_tools", action="store_true",
             help="publish every agent-reachable command, not just the core tier"),
         mutates=False)
def cmd_mcp(args, k):
    from holon import mcp
    if getattr(args, "all_tools", False):
        os.environ["HOLON_MCP_ALL_TOOLS"] = "1"
    k.close()  # each tool call opens its own kernel, authenticated per call
    mcp.serve()

@command("help", "any", "this command registry: the default answer is the CORE family index "
         "(--all adds every tier; --full: every command's full schema and help)",
         arg("--all", dest="all_", action="store_true",
             help="include ops/admin/legacy tiers, not just core"),
         mutates=False, readonly=True)
def cmd_help(args, k):
    # `include_globals`: this is the one surface whose reader is composing a call rather than
    # choosing a command, so it is the one that needs the flags every call takes.
    m = manifest(include_globals=True)
    # THE COMPACT INDEX IS THE DEFAULT AND `--full` IS OPT-IN. `holon help` is the one command every
    # agent runs first, and measured 2026-12-02 the full manifest answers 249,247 B of JSON --
    # 62K tokens of discovery spent before a caller can choose a command, on a tree where the
    # compact index is 8,590 B. The full form stays one flag away for the caller that really wants
    # every argument's help, which is a form builder, not a run.
    if not getattr(args, "full", False):
        # Sprint 6 tiers: the human DEFAULT is the `core` tier — the ~20 families a daily driver
        # or a cold-start agent actually reaches for — with a pointer to the rest. `--all`
        # keeps the pre-tier answer (every family). `--json` is never tier-filtered: a machine
        # reader asking for the registry gets all of it, each row carrying its `tier`. A tier
        # is a view, never a fence: every command stays runnable exactly as before.
        if not getattr(args, "all_", False) and not getattr(args, "json", False):
            core = [r for r in m if r.get("tier") == "core" or r["command"] == "_globals"]
            c = _compact_manifest(core)
            c["note"] = (f"core tier only — {len(core) - 1} of {len(m) - 1} commands; "
                         "run 'holon help --all' for every tier")
        else:
            c = _compact_manifest(m)
        from holon.cli._core import _compact_text
        _out(args, c, _compact_text(c))
        return
    _out(args, m, "\n".join(f"{c['command']:<22} [{c['actor']:<8}] [{c.get('tier','ops'):<6}] {c['help']}" for c in m)
                           + "\n\nexit codes:\n"
                           + "\n".join(f"  {c:>2}  {means}" for c, means in EXIT_CODES))



# The cold-start orientation: a compact, token-bounded first read for an agent
# that has never seen the surface. `holon --help` is the full grouped index; this
# is the 60-second path and the handful of workflows that cover most calls, so a
# fresh body spends the fewest tokens to become useful. `--json` returns the same
# content structured, for a caller that renders it rather than reads it.
_GUIDE_WORKFLOWS = (
    ("stand the instance up", "init"),
    ("see what needs a human now", "status"),
    ("file a unit of work", "task add"),
    ("do the next ready step", "claim"),
    ("hand in a result", "submit"),
    ("is the instance healthy", "doctor"),
    ("what automations run, and are they healthy", "automation list"),
    ("run the single daemon (cutover target)", "supervisor status"),
)


def _guide_payload() -> dict:
    from holon.cli._dispatch import HELP_GROUPS
    return {
        "what": "Holon is an agentic OS that runs as an organization: a work "
                "graph, departments and employees, a Chair key, and a heartbeat "
                "that runs it.",
        "groups": [{"title": title, "families": list(fams)} for title, fams in HELP_GROUPS],
        "workflows": [{"task": task, "command": f"holon {cmd}"} for task, cmd in _GUIDE_WORKFLOWS],
        "next": ["holon --help", "holon help --json", "holon <command> --help"],
    }


@command("guide", "any", "a compact cold-start orientation: what Holon is, the task "
         "groups, and the common workflows -- the fewest tokens to become useful "
         "(--json for the structured form)", mutates=False, readonly=True)
def cmd_guide(args, k):
    payload = _guide_payload()
    lines = [
        payload["what"],
        "",
        "Common tasks:",
    ]
    lines += [f"  {w['task']:<42} {w['command']}" for w in payload["workflows"]]
    lines += ["", "Command groups:"]
    for g in payload["groups"]:
        lines.append(f"  {g['title']}: " + ", ".join(g["families"]))
    lines += ["", "Next: " + " · ".join(payload["next"])]
    _out(args, payload, "\n".join(lines))


# ── the guardrail wall's git-facing half (Sprint 4, Task 4.2) ────────────────
_GIT_HOOK_TEMPLATE = """#!/bin/sh
# holon guardrail pre-commit — installed by `holon policy install-hook`.
# Refuses a commit whose staged paths this altitude may not write. Opt-in per
# repo; the altitude comes from HOLON_ACTOR_ALTITUDE (unset = the interactive
# human = never denied).
exec holon policy check-staged "$@"
"""


def _staged_changes(repo: Path) -> tuple[str, list[tuple[str, str]]]:
    """(repo_root, [(change_kind, repo_rel_path)]) from `git diff --cached`."""
    import subprocess
    top = subprocess.run(["git", "-C", str(repo), "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True)
    if top.returncode != 0:
        raise UsageError(f"{repo} is not inside a git work tree")
    root = Path(top.stdout.strip())
    diff = subprocess.run(["git", "-C", str(root), "diff", "--cached", "--name-status", "-z"],
                          capture_output=True, text=True)
    if diff.returncode != 0:
        raise UsageError(f"git diff --cached failed in {root}: {diff.stderr.strip()}")
    # `-z` NUL-terminates EVERY field — status and path are separate tokens
    # (`D\0path\0`), not one `D\tpath` record. Parsing it as tab-separated read
    # the status letter as the path and the path as a second bogus record;
    # measured 2026-12-21 while red-teaming the hook: a staged guard deletion
    # answered allowed because `guards/checks.toml` arrived as kind=modify on a
    # phantom path. Renames/copies carry two path tokens (src then dst).
    fields = [f for f in diff.stdout.split("\0") if f]
    out = []
    i = 0
    while i < len(fields):
        code = fields[i]
        i += 1
        status = code[0]
        n_paths = 2 if status in ("R", "C") else 1
        paths = fields[i:i + n_paths]
        i += n_paths
        if len(paths) < n_paths:
            break
        if status == "R":
            out.append(("delete", paths[0]))
            out.append(("create", paths[1]))
        elif status == "C":
            out.append(("create", paths[1]))
        else:
            kind = {"A": "create", "D": "delete"}.get(status, "modify")
            out.append((kind, paths[0]))
    return str(root), out


@command("policy check-staged", "any",
         "guardrail wall for git: check the staged diff against the altitude's "
         "denied-write globs (HOLON_ACTOR_ALTITUDE or --altitude; unset/chair = allow). "
         "Exit 4 with the violated rule on a breach — the pre-commit hook calls this",
         arg("--repo", default="."), arg("--altitude"), mutates=False, readonly=True)
def cmd_policy_check_staged(args, k):
    from holon.execution import policy as run_policy
    altitude = (args.altitude or os.environ.get("HOLON_ACTOR_ALTITUDE") or "").strip()
    if not altitude or run_policy.canon_altitude(altitude) == "chair":
        _out(args, {"allowed": True, "altitude": altitude or "chair"},
             "guardrail: no altitude set (interactive human) — allowed")
        return 0
    try:
        root, changes = _staged_changes(Path(args.repo).expanduser())
    except UsageError as e:
        raise
    violations = []
    for kind, rel in changes:
        ok, rule, reason = run_policy.check_write_access(
            altitude, rel, repo_root=root, change_kind=kind)
        if not ok:
            violations.append({"path": rel, "change": kind, "rule": rule, "reason": reason})
    data = {"allowed": not violations, "altitude": run_policy.canon_altitude(altitude),
            "repo": root, "checked": len(changes), "violations": violations}
    if violations:
        text = "guardrail violation(s) — this altitude may not write:\n" + "\n".join(
            f"  {v['change']:<7} {v['path']}\n           {v['reason']}" for v in violations)
        _out(args, data, text)
        return FORBIDDEN
    _out(args, data, f"guardrail: {len(changes)} staged path(s) allowed for "
                     f"{data['altitude']}")
    return 0


@command("policy install-hook", "any",
         "install the holon guardrail pre-commit hook into a repo (opt-in; "
         "writes <repo>/.git/hooks/pre-commit)", arg("repo"), mutates=True)
def cmd_policy_install_hook(args, k):
    repo = Path(args.repo).expanduser()
    try:
        root, _ = _staged_changes(repo)
    except UsageError:
        # not a git repo / nothing staged is fine — install needs only the toplevel
        import subprocess
        top = subprocess.run(["git", "-C", str(repo), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True)
        if top.returncode != 0:
            raise UsageError(f"{repo} is not a git work tree")
        root = top.stdout.strip()
    hooks = Path(root) / ".git" / "hooks"
    if not hooks.is_dir():
        raise UsageError(f"{hooks} does not exist (not a git work tree?)")
    target = hooks / "pre-commit"
    if target.exists():
        raise UsageError(f"{target} already exists — the hook is opt-in and is never "
                         "overwritten; merge it by hand if you want both")
    target.write_text(_GIT_HOOK_TEMPLATE)
    target.chmod(0o755)
    _out(args, {"installed": str(target)}, f"installed {target}\n"
         "altitude comes from HOLON_ACTOR_ALTITUDE at commit time "
         "(unset = the interactive human = allowed)")
