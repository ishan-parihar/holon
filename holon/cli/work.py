"""`holon` work (tasks, plans, runs, schedules, automation) commands.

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

from holon.cli._core import (AS, FORBIDDEN, GRADE, NOTHING, UsageError, _due, _grade,
                            _human_task_detail, _line, _me, _out, _read, _steps_arg, _text_arg,
                            arg, command)

# ── work ──────────────────────────────────────────────────────────────────
@command("task add", "intake", "add work (a root, or nested under --parent). The Chair acts directly; "
         "an intake key (G4) files into its own department only, at its floor",
         arg("title"), arg("--intent", required=True, text=True, help="text, '-' for stdin, or @file"),
         # `text=True`: the body resolves this the way `--intent` is resolved (`_text_arg`), so
         # a value of `@/etc/passwd` is a FILE READ. The console refuses a file-resolvable
         # argument only if the manifest says so — an unmarked one let the browser read a file
         # into the work graph (the D-02 class, re-opened through this argument).
         arg("--acceptance", text=True, help="how done will be judged"),
         arg("--project", help="project ref, e.g. traj:<node>"),
         arg("--parent"), arg("--after", action="append", default=[], help="work this waits for (repeat)"),
         arg("--dept"), arg("--assign", help="employee id"), arg("--priority", type=int, default=3,
                                                                  choices=list(vocab.PRIORITIES)),
         arg("--task-class"), arg("--risk", default="normal", choices=list(vocab.RISKS)), arg("--workdir", path=True),
         arg("--due", type=_due, help="when this work is due, as ISO-8601 (YYYY-MM-DD or a full "
                                       "timestamp)"), arg("--max-attempts", type=int, default=2),
         arg("--lane", default="auto", choices=["auto", "fast", "full"],
             help="auto: the decision model picks; fast runs only if the kernel grades the work G0"),
         arg("--intake-key", help="G4: file with an intake key instead of the Chair's authority "
             "(scoped to one department, one grade floor, one set of task classes)"))
def cmd_task_add(args, k):
    intent = _text_arg(args.intent)
    if args.intake_key:
        # G4: the Chair-key-free external intake. The key files the work; it does not
        # approve, decide, or reach anything else. The kernel's own scoping checks run
        # inside intake_file, and each refusal names what was tried.
        t = k.intake_file(args.intake_key, args.title, intent, dept=args.dept,
                          task_class=args.task_class, risk=args.risk,
                          acceptance=_text_arg(args.acceptance), priority=args.priority)
        stage = k.work.stages(t["id"])
        _out(args, t, _line(t) + (f"\n  first stage: {stage[0]['stage']} {stage[0]['id']}" if stage else ""))
        return
    routed = k.route_dept(args.title, intent) if args.dept == "auto" else None
    lane, cls = k.intake_lane(args.title, intent, None if args.lane == "auto" else args.lane)
    t = k.work.add_work(args.title, intent, acceptance=_text_arg(args.acceptance),
                        project_ref=args.project, parent_id=args.parent, needs=args.after,
                        dept=routed["dept"] if routed else args.dept,
                        assignee=args.assign, priority=args.priority, source=vocab.CHAIR, task_class=args.task_class,
                        risk=args.risk, workdir=str(Path(args.workdir).expanduser().resolve()) if args.workdir else None,
                        due=args.due, max_attempts=args.max_attempts, lane=lane)
    stage = k.work.stages(t["id"])
    _out(args, {**t, "routing": routed, "classification": cls},
         _line(t) + f"\n  lane: {t['lane']}" + (f" (asked for {lane})" if t["lane"] != lane else "")
         + (f"\n  department: {routed['dept'] or 'executive (unsure)'}" if routed else "")
         + (f"\n  first stage: {stage[0]['stage']} {stage[0]['id']}" if stage else ""))

@command("task delegate", "hod",
         "delegate work to another shard (holding -> venture/service/plugin): the origin scope "
         "keeps a tracking stub and the target scope gets the executable child; the stub settles "
         "when the child finishes or escalates. Chair or a department head (hod) only",
         arg("--to", required=True, metavar="SCOPE",
             help="target scope: venture:<slug> | service:<slug> | plugin:<slug>"),
         arg("title"), arg("--intent", required=True, text=True, help="text, '-' for stdin, or @file"),
         arg("--objective", help="bind the child to an objective record"),
         arg("--process", help="name the PR-* process this delegation serves (recorded on the "
                               "hash-chained delegation events)"),
         arg("--risk", default="normal", choices=list(vocab.RISKS)))
def cmd_task_delegate(args, k):
    intent = _text_arg(args.intent)
    if args.principal.kind == "employee":
        # Law 8's `hod` class admits every employee at the door; the headship
        # rule lives here, beside the command, the way `Org._require_department`
        # keeps scope checks out of the edge.
        emp = k.org.employee(args.principal.actor.removeprefix("emp:"))
        if not (emp.get("is_head") or "head" in (emp.get("roles") or [])):
            raise PermissionError("`task delegate` is for the Chair or a department head (hod)")
    from holon.core.topology import known_scopes, layout_mode
    origin = getattr(args, "target_scope", None) or "holding"
    target = str(args.to).strip()
    known = known_scopes(k.home.root)
    if target not in known:
        raise UsageError(f"unknown scope `{target}`; valid scopes: holding"
                         + (f", {', '.join(sorted(known - {'holding'}))}" if known - {'holding'} else ""))
    if target == origin:
        raise UsageError(f"cannot delegate within the same scope `{target}`")
    from holon.execution.pool import KernelPool
    # An empty shard map on purpose: delegate_task opens ONLY the two endpoint
    # kernels, not every shard the way `tick`'s pool does.
    pool = KernelPool(k.home, {}, mode=layout_mode(k.home.root), actor=k.actor)
    try:
        r = pool.delegate_task(origin, target, args.title, intent,
                               objective_id=args.objective, process_id=args.process,
                               risk=args.risk, actor=args.principal.actor or "chair")
    finally:
        pool.close()
    stub, child = r["stub"], r["child"]
    _out(args, r,
         f"delegated {stub['id']} ({origin}) -> {child['id']} ({target})\n"
         f"  stub:  {stub['status']}/{stub.get('delegation_status')}  {stub['title']}\n"
         f"  child: {child['status']}  first stage ready on {target}"
         + (f"  process {r['process_id']}" if r["process_id"] else ""))


@command("task script", "employee", "a one-off script work: the kernel runs the command, with no body and no "
         "tokens; the approver its grade names must approve it before it runs",
         arg("title"), arg("--intent", required=True, text=True, help="text, '-' for stdin, or @file"),
         arg("--command", shell=True, help="the command the kernel runs (no agent is woken); required"),
         arg("--dept", required=True, help="the department that owns it (it needs a reach and an approver)"),
         arg("--workdir", path=True, help="where the command runs; without one it runs in its run directory"),
         arg("--task-class"), arg("--risk", default="normal", choices=list(vocab.RISKS)),
         arg("--acceptance", text=True, help="how the result is judged"),
         arg("--process", help="bind the command to an owned PR-* process id (the "
              "contract_scoped script-run gate requires it for emp-altitude runs)"),
         arg("--write", action="append", default=[], help="a path the command writes (repeatable); a write "
              "outside the department's reach floors the approval at G3"))
def cmd_task_script(args, k):
    intent = _text_arg(args.intent)
    r = k.add_script_work(args.title, intent, args.command, dept=args.dept,
                          workdir=str(Path(args.workdir).expanduser().resolve()) if args.workdir else None,
                          task_class=args.task_class, risk=args.risk,
                          acceptance=_text_arg(args.acceptance), writes=list(args.write or []),
                          process_id=args.process, author=k.actor)
    w, a = r["work"], r["approval"]
    _out(args, r,
         _line(w) + f"\n  lane: script (the kernel runs the command; no body is woken)"
         + f"\n  grade: G{r['grade']}" + (f"\n  awaiting approval: {a['id']} — {r['approver']}" if a else "")
         + f"\n  reasons: {'; '.join(r['reasons'])}")

@command("task list", "any", "work nodes (or stages with --stages)", arg("--status"), arg("--project"),
         arg("--dept"), arg("--assignee"), arg("--stage", choices=list(vocab.STAGES)),
         arg("--stages", action="store_true", help="list stage nodes instead of work"),
         arg("--limit", type=int, default=50), mutates=False, readonly=True)
def cmd_task_list(args, k):
    dept_id = k.org.dept(args.dept)["id"] if args.dept else None
    ts = k.work.list(kind="stage" if (args.stages or args.stage) else "work", status=args.status, stage=args.stage,
                     project_ref=args.project, dept_id=dept_id, assignee=args.assignee, limit=args.limit)
    _out(args, ts, "\n".join(_line(t) for t in ts) or "nothing")

@command("task show", "any", "one work node: its pipeline, outputs, children and conversation", arg("task_id"),
         mutates=False, readonly=True)
def cmd_task_show(args, k):
    w = k.work
    t = w.work_of(args.task_id)
    stages = w.stages(t["id"])
    data = {"work": t, "stages": [{**s, "output": w.output(s["id"])} for s in stages],
            "children": w.children(t["id"]), "needs": w.needs(t["id"]), "messages": w.messages(t["id"]),
            "events": w.events(t["id"], limit=20)}
    if args.json:
        # the machine contract: the payload is unchanged, so this branch is not touched
        _out(args, data, None)
        return
    _out(args, data, _human_task_detail(t, w, data))

@command("task tree", "any", "the holarchy under a work node", arg("task_id"), mutates=False, readonly=True)
def cmd_task_tree(args, k):
    w = k.work

    def walk(node, depth):
        rows = [("  " * depth) + _line(node)]
        for c in w.children(node["id"]):
            rows += walk(c, depth + 1)
        return rows
    root = w.work_of(args.task_id)
    _out(args, {"root": root["id"]}, "\n".join(walk(root, 0)))

@command("task cancel", "chair", "cancel work and its open stages and children", arg("task_id"),
         arg("--note", required=True))
def cmd_task_cancel(args, k):
    _out(args, k.work.cancel(args.task_id, args.note), f"cancelled {args.task_id}")

@command("task supersede", "chair", "withdraw a finished result whose record no longer resolves (the remedy "
         "doctor's artifacts.dangling names: the work's history stays, its standing changes, its artifact "
         "pins are retired)", arg("task_id"), arg("--note", required=True))
def cmd_task_supersede(args, k):
    out = k.work.supersede(args.task_id, args.note)
    # the artifact pins the result made are retired with it, by the memory writer (law 3)
    for run_id in out["runs"]:
        k.memory.retire_artifacts(run_id)
    _out(args, out, f"superseded {args.task_id}'s result ({len(out['runs'])} run's pins retired)")

@command("task retry", "chair", "give failed work another execution attempt", arg("task_id"))
def cmd_task_retry(args, k):
    _out(args, k.work.retry(args.task_id), f"{args.task_id}: new execute stage queued")

@command("task replan", "chair", "queue a fresh plan stage", arg("task_id"), arg("--note"))
def cmd_task_replan(args, k):
    _out(args, k.work.replan(args.task_id, args.note or "chair replan"), f"{args.task_id}: new plan stage queued")

@command("task answer", "chair", "answer a planner's question", arg("task_id"), arg("text"))
def cmd_task_answer(args, k):
    _out(args, k.answer(args.task_id, args.text), f"{args.task_id}: answered; a new plan stage is queued")

def _plan_text(k, approval: dict) -> str:
    plan = k.work.plan_for_approval(approval["id"])
    body = plan["output"]["body"]
    steps = body.get("steps") or body.get("children") or []
    if isinstance(steps, list):
        steps = "\n".join(f"  {s if isinstance(s, str) else json.dumps(s, ensure_ascii=False)}" for s in steps)
    parts = [f"{approval['id']}  [{approval['status']}] {body['kind']}  {GRADE[approval['grade']]} → "
             f"{approval['approver']}  work={approval['parent_id']}  plan={plan['id']}  author={body.get('author') or '-'}",
             "why this grade: " + "; ".join(json.loads(plan["grade_reasons"] or "[]")),
             f"\nfindings:\n  {body.get('findings') or body.get('rationale')}", f"\nsteps:\n{steps}"]
    for key in ("writes", "external_effects", "assignee", "risks", "rollback", "estimate"):
        if body.get(key):
            parts.append(f"\n{key}: {body[key]}")
    return "\n".join(parts)

@command("plan queue", "any", "plans awaiting approval", arg("--approver", default=vocab.CHAIR,
                                                              help="chair | emp:<id> | all"), mutates=False, readonly=True)
def cmd_plan_queue(args, k):
    q = k.work.awaiting_approval(None if args.approver == "all" else args.approver)
    _out(args, q, "\n".join(f"{a['id']}  G{a['grade']} P{a['priority']} → {a['approver']:<10} {a['work_title']}"
                            for a in q) or "nothing awaiting approval")

@command("plan show", "any", "a plan awaiting (or past) approval: by approval, plan or work id", arg("ref"),
         mutates=False, readonly=True)
def cmd_plan_show(args, k):
    a = k.work.get(args.ref)
    if a["stage"] != "approve":
        a = k.work.resolve_approval(args.ref) if a["stage"] != "plan" else \
            (k.work.dependents(a["id"]) or [None])[0]
    _out(args, {"approval": a, "plan": k.work.plan_for_approval(a["id"])}, _plan_text(k, a))

@command("plan approve", "chair", "approve a plan (approval, plan or work id)", arg("ref"), arg("--note"),
         arg("--recurring", action="store_true",
             help="record this plan as a recurring template (it is how a decomposition with cron "
                  "children becomes one; an imported operation already records that, and enabling its "
                  "schedule is a separate decision: `holon schedule enable`)"))
def cmd_plan_approve(args, k):
    out = k.approve(args.ref, args.note, recurring=args.recurring)
    extra = f" ({len(out['children'])} sub-tasks created)" if out["children"] else ""
    _out(args, out, f"approved {out['approval']['id']}{extra}; work {out['work']['id']} -> {out['work']['status']}")

@command("plan reject", "chair", "reject a plan with what must change", arg("ref"), arg("--note", required=True))
def cmd_plan_reject(args, k):
    out = k.reject(args.ref, args.note)
    _out(args, out, f"rejected {out['approval']['id']}; work {out['work']['id']} -> {out['work']['status']}")

@command("plan grade", "chair", "regrade a pending plan (reroutes it)", arg("ref"),
         arg("grade", type=_grade,
             help="0-" + str(max(vocab.GRADE_NAMES)) + " or g0-g" + str(max(vocab.GRADE_NAMES))
                  + " (" + ", ".join(vocab.GRADE_NAMES[n] for n in sorted(vocab.GRADE_NAMES)) + ")"),
         arg("--note", required=True))
def cmd_plan_grade(args, k):
    a = k.regrade(args.ref, args.grade, args.note)
    _out(args, a, f"{a['id']} regraded to {GRADE[a['grade']]} → {a['approver']}")

@command("approval expire-stale", "chair", "expire DELEGATED approvals that have waited past "
         "--older-than-hours: the approve row is cancelled with a recorded reason and its work "
         "moves to needs_input for a fresh plan. Approvals waiting on the Chair are NEVER "
         "expired, and a claimed approval (a body is on it) is left alone. Dry run by default; "
         "--apply writes. The [graph] approval_stale_ttl_h sweep runs the same rule on a cadence",
         arg("--older-than-hours", type=float, default=24.0,
             help="a delegated approval older than this many hours is expired (default 24)"),
         arg("--apply", action="store_true",
             help="cancel the stale approvals (default is a dry-run list)"))
def cmd_approval_expire_stale(args, k):
    from holon.execution import digest
    out = digest.expire_stale_approvals(k, args.older_than_hours, dry_run=not args.apply)
    if not args.apply:
        cands = out["candidates"]
        _out(args, out, "\n".join(
            f"{c['appr']}  G{c['grade']} → {c['approver']:<10} {c['title']}  (created {c['created_at'][:16]})"
            for c in cands) + (f"\n{len(cands)} delegated approval(s) older than "
                               f"{args.older_than_hours:g}h would expire; --apply writes"
                               if cands else "\nnothing stale"))
        return
    exp = out["expired"]
    _out(args, out, f"expired {len(exp)} stale delegated approval(s)"
                    + (f": {', '.join(e['approval'] for e in exp)}" if exp else ""))


@command("approval triage", "any",
         "read-only triage of the approval.starvation backlog: classifies every "
         "needs_input approval wait across holding + venture/service shards into "
         "archive_stale_candidate / policy_eligible / chair_decision / "
         "unknown_needs_review. NEVER mutates task state; --write-manifest "
         "persists the full classification under var/reports/triage/",
         arg("--scope", default="all",
             help="holding | venture:<slug> | service:<slug> | all (comma-sep allowed)"),
         arg("--write-manifest", action="store_true",
             help="write the full JSON manifest under var/reports/triage/"),
         arg("--format", dest="fmt", choices=("text", "json"), default="text",
             help="output format"),
         mutates=True)
def cmd_approval_triage(args, k):
    from holon.integrity import approval_triage as at
    # One kernel-lint probe serves every shard: `_lint_health` mints the same
    # rule-named rubric incidents in each shard DB. Failure -> rules unknown,
    # rubric incidents fall back to unknown_needs_review (never guessed stale).
    lint_rules: set[str] | None = None
    try:
        from holon.integrity import lint as lint_mod
        lint_rules = {
            str(f.get("rule")) for f in lint_mod.run(k)
            if f.get("severity") == "error" and f.get("rule")
        }
    except Exception:
        lint_rules = None
    scopes = [s.strip() for s in str(args.scope or "all").split(",") if s.strip()]
    result = at.triage_all(k.home.root, scopes=scopes, lint_error_rules=lint_rules)
    manifest = None
    if args.write_manifest:
        manifest = str(at.write_manifest(k.home.root, result))
        result["manifest_path"] = manifest
    if args.fmt == "json":
        text = json.dumps(result, indent=2, sort_keys=True, default=str)
    else:
        text = at.render_text(result) + (f"\nmanifest: {manifest}" if manifest else "")
    _out(args, result, text)
    return 0


@command("approval close-moot", "any",
         "dry-run by default: classify every starved approval wait into "
         "moot_terminal_parent / moot_stale_lint / moot_aged_routine / "
         "kept_for_chair / unknown. --apply (CHAIR ONLY) cancels the provably-moot "
         "rows with hash-chained moot:<category> events and writes the reversal "
         "manifest under var/reports/triage/ — kept_for_chair and unknown are "
         "NEVER touched",
         arg("--scope", default="all",
             help="holding | venture:<slug> | service:<slug> | all (comma-sep allowed)"),
         arg("--max-age-days", type=float, default=14.0,
             help="age_expired_non_governance horizon (default 14)"),
         arg("--apply", action="store_true",
             help="cancel the moot rows (chair only; default is a dry-run)"),
         arg("--format", dest="fmt", choices=("text", "json"), default="text",
             help="output format"),
         mutates=True)
def cmd_approval_close_moot(args, k):
    from holon.integrity import approval_triage as at
    if args.apply and args.principal.kind != "chair":
        raise PermissionError("`approval close-moot --apply` is a chair command")
    lint_rules: set[str] | None = None
    try:
        from holon.integrity import lint as lint_mod
        lint_rules = {
            str(f.get("rule")) for f in lint_mod.run(k)
            if f.get("severity") == "error" and f.get("rule")
        }
    except Exception:
        lint_rules = None
    scopes = [s.strip() for s in str(args.scope or "all").split(",") if s.strip()]
    actor = args.principal.actor or "chair"
    result = at.close_moot(k.home.root, scopes=scopes, lint_error_rules=lint_rules,
                           stale_days=args.max_age_days, apply=args.apply,
                           actor=actor)
    mpath = at.write_moot_manifest(result, at.moot_manifest_path(k.home.root))
    result["manifest_path"] = str(mpath)
    if args.fmt == "json":
        text = json.dumps(result, indent=2, sort_keys=True, default=str)
    else:
        text = at.render_moot_text(result) + f"\nmanifest: {mpath}"
    _out(args, result, text)
    return 0


@command("claim", "employee", "claim the next ready stage you may do (exit 3 if none)",
         AS, arg("--stage", choices=list(vocab.STAGES), help="only this stage (default: any of your roles' stages)"),
         arg("--driver", help="the harness driver to run the stage with; `holon drivers` lists them"),
         arg("--task", help="only this work or stage"))
def cmd_claim(args, k):
    me = _me(args, k, required=args.principal.kind != "chair")
    c = k.claim(args.stage, me, args.driver, args.task)
    if c is None:
        _out(args, {"claimed": None}, "nothing to claim")
        return NOTHING
    data = {"run_id": c.run["id"], "task_id": c.node["id"], "stage": c.node["stage"], "work_id": c.node["parent_id"],
            "brief_dir": str(c.brief_dir), "brief_md": str(c.brief_dir / "BRIEF.md"),
            "result_path": str(c.brief_dir / "result.json"), "lease_until": c.run["lease_until"], "token": c.token}
    _out(args, data, f"claimed {c.node['stage']} {c.node['id']} (work {c.node['parent_id']}): run {c.run['id']}\n"
                     f"read  {data['brief_md']}\nwrite {data['result_path']}\n"
                     f"then  HOLON_RUN_TOKEN={c.token} holon submit {c.run['id']}")

def _own_run(args, k, run_id: str) -> dict:
    run = k.work.get_run(run_id)
    p = args.principal
    if p.kind == "employee" and (run["employee_id"] != p.employee_id or (p.run_id and p.run_id != run_id)):
        raise PermissionError(f"run {run_id} is not yours")
    return run

# `--file` names a path the body reads (`_read`), so it carries the `path` marker: without it the
# console offered the browser a file read the fence exists to refuse.
@command("submit", "employee", "hand in a run's result (result.json, or --file)", arg("run_id"),
         arg("--file", path=True))
def cmd_submit(args, k):
    _own_run(args, k, args.run_id)
    env = json.loads(_read(args.file)) if args.file else None
    if env is None:
        # THE CLIENT READS ITS OWN RESULT, BECAUSE THE KERNEL CANNOT. Measured live 2026-11-23:
        # `result.json` is written by the agent user, mode 640, owned by the agent -- and `holon
        # tick` runs as the OPERATOR (the unit has no `User=`). So the kernel's own read raised
        # EACCES, `submit()` turned that into `{"_invalid_json": ...}`, and `_contract_breach`
        # recorded the run FAILED: 520 of 538 hand-ins (97%) were correct submissions recorded as
        # contract breaches, and the source of ~9 incidents a day.
        #
        # `isolation.py` already states the design: the broker "never reads a file on the caller's
        # behalf: file arguments travel inside the request, READ BY THE CLIENT AS THE AGENT." This
        # is that rule applied to the no-`--file` path, and it fixes the 520 EXISTING files as well
        # as new ones -- no sudo, no ACL sweep, no dependence on the operator's account.
        #
        # A missing or unparseable file still yields None, so the kernel's own path (and its
        # "[result unreadable]" log line) remains the fallback and the breach is still recorded.
        try:
            run = k.work.get_run(args.run_id)
            rj = k.home.run_dir(args.run_id) / "result.json"
            if run and rj.is_file():
                text = rj.read_text()
                parsed = json.loads(text) if text.strip() else None
                # An agent can read its own file; if it somehow cannot, fall through rather than
                # turn a permission surprise into a crash on the hand-in path.
                env = parsed if isinstance(parsed, dict) else None
        except (OSError, ValueError):
            env = None
    out = k.submit(args.run_id, env, defer=args.principal.kind == "employee")
    w = out.get("work") or {}
    msg = f"run {args.run_id} ({out['stage']}) ingested; work {w.get('id')} -> {w.get('status')}"
    if out.get("approval"):
        msg += f"\nplan graded {GRADE[out['approval']['grade']]} → {out['approval']['approver']}"
    if out.get("breach"):
        msg += "\ncontract breach: " + "; ".join(out["breach"])
    for p in (out.get("memory") or {}).get("promotions", []):
        msg += f"\nlesson promoted to {p['to']}: {p['item']}"
    _out(args, out, msg)

@command("whoami", "any", "who you are authenticated as, and the run you are in", mutates=False, readonly=True)
def cmd_whoami(args, k):
    p = args.principal
    data = {"principal": p.kind, "employee_id": p.employee_id, "run_id": p.run_id, "home": str(k.home.root)}
    if p.run_id:
        r = k.work.get_run(p.run_id)
        s = k.work.get(r["task_id"])
        data["stage"] = {key: s[key] for key in ("id", "stage", "parent_id", "title")}
        data["brief_md"] = str(k.home.run_dir(p.run_id) / "BRIEF.md")
    _out(args, data, f"{p.kind}" + (f" {p.employee_id}" if p.employee_id else "") + (f", run {p.run_id}" if p.run_id else ""))

@command("run show", "any", "a run and its stage", arg("run_id"), mutates=False, readonly=True)
def cmd_run_show(args, k):
    r = k.work.get_run(args.run_id)
    r.pop("token_hash", None)
    _out(args, {"run": r, "stage": k.work.get(r["task_id"]), "output": k.work.output(r["task_id"])})

@command("automation list", "any", "every automation on this machine, one row each, the native and the "
         "adopted tiers sorted together — the one call that answers 'what runs here?'",
         arg("--tier", choices=["native", "adopted"], help="only one tier"),
         arg("--dept", help="only one department's automations"),
         arg("--state", help="only rows in this state (on/off/active/inactive/failed/unknown)"),
         mutates=False, readonly=True)
def cmd_automation_list(args, k):
    from holon.execution import automations
    rows = automations.list_all(k, tier=args.tier, dept=args.dept, state=args.state)
    _out(args, rows, "\n".join(
        f"{r['ref']:<38} {r['tier']:<8} {r['backend']:<15} "
        f"{(r['cadence'] or '-'):<14} {r['state']:<8} "
        f"{(r['last_seen_at'] or r['last'] or '-')[:19]:<19} {r['title'] or ''}"
        for r in rows) or "no automations")

@command("automation show", "any", "one AUTOMATION in full, native or adopted: every row the estate "
         "records -- Holon schedules AND adopted systemd/timer units -- with its clock, its last "
         "outcomes, its event tail and where its log is read from. Use this when the thing that runs "
         "may not be a Holon schedule at all; `holon schedule show` is the same read restricted to "
         "Holon's own table, and takes the same ref",
         arg("ref"), mutates=False, readonly=True)
def cmd_automation_show(args, k):
    from holon.execution import automations
    r = automations.show(k, args.ref)
    if r["tier"] == "native":
        rows = [f"{r['ref']}  {r['kind']} '{r['cadence'] or ''}' {r['state']}",
                f"  title      {r['title']}",
                f"  next fire  {r['next'] or 'NEVER — this row cannot fire'}",
                f"  last fire  {r['last'] or 'never'}",
                f"  streak     {r['streak']}   missed {r['missed']}",
                f"  log        {r['log']}"]
        for d in r.get("dispatches") or []:
            rows.append(f"  {(d['spawned_at'] or '')[:19]}  {d['outcome'] or 'open':<10} {d['why'] or ''}")
    else:
        rows = [f"{r['ref']}  adopted ({r['backend']}) {r['state']}",
                f"  purpose    {r['purpose']}",
                f"  owner      {r['owner'] or '-'}   dept {r['dept'] or '-'}",
                f"  cadence    {r['cadence'] or '-'}",
                f"  observed   {r['last_seen_at'] or 'never — `automation reconcile` has not run'}",
                f"  log        {r['log']}"]
    for e in r.get("events") or []:
        if e.get("note"):
            rows.append(f"  {(e['ts'] or '')[:19]}  {e['note']}")
    _out(args, r, "\n".join(rows))

@command("automation adopt", "chair", "record a foreign automation (a systemd timer or a crontab entry) so "
         "the registry can see it, report on it, and disable it — it keeps its own clock",
         arg("--backend", required=True, choices=["systemd-user", "systemd-system", "crontab"]),
         arg("--unit", required=True, help="the unit name, or the cronline verbatim"),
         arg("--purpose", required=True, text=True, help="one line: why this exists"),
         arg("--dept", help="the department this belongs to"), arg("--owner", help="chair | emp:<id>"),
         arg("--cadence", help="its clock, if not readable from the unit"),
         arg("--health", help="a command whose exit is its health (optional)"))
def cmd_automation_adopt(args, k):
    from holon.execution import automations
    from holon.integrity import admit as _admit
    # ADMISSION GATE (wave B): the health probe is a command the registry will run, and the
    # cadence is a clock — both are admitted before the row is recorded. An adopted unit
    # keeps its own clock, so this checks the DECLARATION, not a schedule insert.
    if args.health:
        v = _admit.gate_command(k, args.health)
        if not v.get("ok"):
            first = (v.get("findings") or [{}])[0]
            raise _admit.AdmitError(v.get("findings") or [],
                                    f"health probe admission refused: {first.get('message')}")
    if args.cadence:
        try:
            from holon.execution.cron import Cron
            Cron(args.cadence)
        except Exception as e:
            raise UsageError(f"--cadence `{args.cadence}` does not parse as cron: {e}")
    r = automations.adopt(k, backend=args.backend, unit=args.unit, purpose=args.purpose,
                          dept=args.dept, owner=args.owner, cadence=args.cadence, health=args.health)
    _out(args, r, f"{r['ref']} adopted ({args.backend}): {r['purpose']}")

@command("automation scan", "chair", "every foreign unit this machine has, registered or not: a dry run, "
         "because a purpose is a human's sentence", mutates=False, readonly=True)
def cmd_automation_scan(args, k):
    from holon.execution import automations
    rows = automations.scan()
    registered = _registered_keys(k)
    for r in rows:
        r["registered"] = f"{r['backend']}:{r['unit']}" in registered
    _out(args, rows, "\n".join(
        f"{'[adopted]' if r['registered'] else '[new    ]'} "
        f"{r['backend']:<13} {r['unit']:<44} {r['description'] or ''}"
        for r in rows) or "no foreign units found")

def _registered_keys(k) -> set:
    """What the registry already holds, in the same shape `scan` reports, so the two can be diffed."""
    from holon.execution import automations
    out = set()
    for r in automations.list_all(k, tier="adopted"):
        if r["backend"] == "crontab":
            continue  # a crontab row's unit is the cronline itself; `automation list` names it
        out.add(f"{r['backend']}:{r['ref'].split(':', 1)[-1]}")
    return out

@command("automation retire", "chair", "remove an adopted row: the inverse `adopt` never had, so a "
         "mistaken adoption was permanent and only a hand edit of the store could undo it",
         arg("ref", help="the adopted ref, e.g. sys:foo.timer"))
def cmd_automation_retire(args, k):
    from holon.execution import automations
    out = automations.retire(k, args.ref)
    _out(args, out, f"{out['ref']} retired (its history stays in the audit trail)")

@command("automation unadopt", "chair", "detach an adopted automation from the registry WITHOUT touching the "
         "host's systemd/cron unit (for pure host-OS or personal-hardware jobs this estate should not "
         "govern). Refuses plugin-tier rows; a native schedule is disabled with `holon schedule disable`. "
         "Dry run by default; --apply removes the registry row",
         arg("ref", help="the adopted ref, e.g. sys:foo.timer"),
         arg("--reason", help="why it is being detached; recorded in the audit trail"),
         arg("--apply", action="store_true", help="remove the registry row (default is a dry run)"))
def cmd_automation_unadopt(args, k):
    from holon.execution import automations
    out = automations.unadopt(k, args.ref, reason=args.reason, dry_run=not args.apply)
    if not args.apply:
        w = out["would_remove"]
        _out(args, out, f"{args.ref}: would unadopt ({w['unit']}); the host unit is untouched. "
                        "--apply removes the registry row")
        return
    _out(args, out, f"unadopted {args.ref} ({out['unit']}); the host unit is untouched")

@command("automation classify", "chair", "set an adopted automation's TRUST-PLANE disposition — the two-plane "
         "law's recorded decision about which side of the isolation boundary owns the job. "
         "permanent-systemd: it needs the operator's credentials, channel ingress or git/keyring "
         "access and must never be internalized; permanent-watchdog: the N-1 survivor outside "
         "holon.service by design; internalize-candidate: agent-safe, the internalize preflight "
         "still guards the attempt. --reason is required: the credential argument, recorded once, "
         "is what stops the next session re-deriving it",
         arg("ref", help="the adopted ref, e.g. sys:foo.timer"),
         arg("--disposition", required=True,
             choices=["internalize-candidate", "permanent-systemd", "permanent-watchdog"]),
         arg("--reason", required=True, help="why this plane owns the job (the audit line)"))
def cmd_automation_classify(args, k):
    from holon.execution import automations
    out = automations.classify(k, args.ref, args.disposition, reason=args.reason)
    _out(args, out, f"{out['ref']} classified {args.disposition}: {args.reason}")


@command("automation reconcile", "chair", "observe every adopted unit and write what was seen: the only "
         "writer of last_seen, because an agent cannot run systemctl and the registry must not claim "
         "what it has not looked at")
def cmd_automation_reconcile(args, k):
    from holon.execution import automations
    out = automations.reconcile(k)
    _out(args, out, f"observed {out['observed']} adopted automation(s); "
                    f"{out['unobservable']} could not be reached; "
                    f"cron daemon: {'running' if out['cron_daemon'] else 'NOT RUNNING'}")


@command("automation internalize", "chair", "convert an adopted foreign automation (a systemd-user / "
         "systemd-system / crontab entry) into a NATIVE operation + a declarative entrypoint in "
         "$HOLON_HOME, and disable the redundant host entry. The native schedule starts on approval. "
         "Plugin-tier rows are never touched. For systemd timers the OnCalendar=/OnUnitActiveSec= "
         "is translated to cron and ExecStart= becomes the command; --cron/--command override what "
         "cannot be translated, and ExecStartPre=/EnvironmentFile=/systemctl guards are named as "
         "warnings. Rows classified permanent-systemd/permanent-watchdog are refused by name, and "
         "the credential preflight refuses a unit whose declared inputs sit outside the agent "
         "user's reach. --dry-run prints the plan and changes nothing",
         arg("name", nargs="?", help="the adopted ref, e.g. sys:foo.timer (omit with --all)"),
         arg("--all", action="store_true", help="internalize every adopted row"),
         arg("--dry-run", action="store_true", help="print the plan; write nothing"),
         arg("--approve", action="store_true", help="also approve the native operation so its schedule starts"),
         arg("--cron", help="override the cadence with a 5-field cron (required when the unit's "
                            "calendar cannot be translated; not valid with --all)"),
         arg("--command", help="override the job command (required when ExecStart= cannot be read "
                               "cleanly; not valid with --all)"),
         arg("--systemd-dir", path=True,
             help="directory holding the .timer/.service files (default: the real unit dir)"))
def cmd_automation_internalize(args, k):
    from holon.execution import automations
    if not args.name and not args.all:
        raise SystemExit("holon: name a ref, or pass --all")
    if args.all and (args.cron or args.command):
        raise SystemExit("holon: --cron/--command apply to one ref; drop --all or name the ref")
    refs = ([r["ref"] for r in automations.list_all(k, tier="adopted")] if args.all
            else [args.name])
    udir = Path(args.systemd_dir).expanduser() if args.systemd_dir else None
    plans = []
    for ref in refs:
        kw = {"cron": args.cron, "command": args.command, "unit_dir": udir}
        try:
            if args.dry_run:
                plans.append(automations.internalize_plan(k, ref, **kw))
            else:
                plans.append(automations.internalize(k, ref, approve=args.approve, **kw))
        except ValueError as e:
            if args.all:
                # --all is a sweep: a row the law refuses (permanent-*, plugin-tier, unresolvable)
                # is REPORTED and skipped, never allowed to abort the rows after it
                plans.append({"ref": ref, "skipped": str(e)})
            else:
                raise
    verb = "planned" if args.dry_run else "internalized"
    _out(args, plans, "\n".join(
        (f"SKIPPED {p['ref']}: {p['skipped']}" if "skipped" in p else
         f"{verb} {p['ref']}  cron={p['cron'] or '(review)'}  -> {p['entrypoint']}"
         + (f"  op={p['operation']}" if "operation" in p else "")
         + (f"\n  disable: {p['disable_command']}" if p.get("disable_command") else "")
         + "".join(f"\n  WARNING: {w}" for w in p.get("warnings") or []))
        for p in plans) or "no adopted automations")

@command("run log", "any", "a run's own log, head and tail with the elision named: the read that "
         "answers 'what actually happened?' without leaving the kernel",
         arg("run_id"), arg("--tail", type=int, default=200, help="lines of tail (default 200)"),
         arg("--head", type=int, default=40, help="lines of head, for the command and cwd (default 40)"),
         mutates=False, readonly=True)
def cmd_run_log(args, k):
    """There was no command that read a run's log.

    `run show` returns the row and its output and never opens `log_path`, and no verb in the
    registry reads a run's output — so an agent debugging a failure had to read `log_path` out of
    the row and then guess a filesystem read, which inside the isolation boundary it cannot do at
    all: the broker runs `cli.main` and nothing else.

    Head and tail rather than the whole file: the command and its cwd are at the top and the
    harness's own summary is at the bottom, which is what a reader needs. The elision is NAMED, so
    a reader never mistakes a truncated log for the whole one.
    """
    run = k.work.get_run(args.run_id)
    path = run.get("log_path")
    if not path:
        _out(args, {"run": args.run_id, "log": None, "why": "this run has no log path"},
             f"run {args.run_id} has no log path")
        return 0
    p = Path(path)
    if not p.exists():
        # Say which of the two it is. "No log" reads as "the run said nothing"; the truth here is
        # "the record was collected", which is a different fact and a different remedy.
        _out(args, {"run": args.run_id, "log": str(p), "why": "the log file is not there (collected, or never written)"},
             f"run {args.run_id}: the log {p} is not there (collected by gc, or never written)")
        return 1
    lines = p.read_text(errors="replace").splitlines()
    tail = lines[-args.tail:] if args.tail else []
    # THE TWO SLICES MUST NOT OVERLAP. `lines[:head]` and `lines[-tail:]` each run off their own end,
    # so a file shorter than head+tail was printed TWICE with no marker — measured on the live
    # instance: 587 of 713 run logs (82%, median 88 lines) are under the default 240, and a 4-line
    # log came back as 8. The head is clamped to what the tail leaves, so every line is shown once.
    head = lines[:max(0, min(args.head, len(lines) - len(tail)))]
    omitted = max(0, len(lines) - len(head) - len(tail))
    text = "\n".join(head + ([f"... [{omitted} lines omitted] ..."] if omitted else []) + tail)
    _out(args, {"run": args.run_id, "log": str(p), "lines": len(lines), "omitted": omitted,
                "failure_class": run.get("failure_class"),
                "failure_evidence": run.get("failure_evidence"), "text": text}, text)

@command("run heartbeat", "employee", "extend a run's lease on long work", arg("run_id"))
def cmd_run_heartbeat(args, k):
    _own_run(args, k, args.run_id)
    r = k.work.heartbeat(args.run_id)
    _out(args, {"run": r["id"], "lease_until": r["lease_until"]}, f"lease extended to {r['lease_until']}")

@command("run classify", "chair", "classify the failed runs' logs and write the cause on their rows "
         "(the Command Center's run ledger reads it)", mutates=True)
def cmd_run_classify(args, k):
    out = k.work.classify_failures()
    counts = ", ".join(f"{c}={n}" for c, n in sorted(out["classes"].items()))
    _out(args, out, f"{out['classified']} runs classified ({counts})")

@command("run finish", "kernel", "a supervisor hands a finished body in: salvage result.json, submit it, "
         "run the checks and the judge (CONTRACT §12)", arg("run_id"),
         arg("--exit", type=int, default=0, help="the body's exit code"))
def cmd_run_finish(args, k):
    out = k.finish_run(args.run_id, args.exit)
    _out(args, out, f"run {args.run_id} finished; work -> {(out.get('work') or {}).get('status')}")

@command("verify", "chair", "verify a result yourself", arg("task_id"), arg("verdict", choices=["pass", "fail"]),
         arg("--note", required=True))
def cmd_verify(args, k):
    out = k.verify(args.task_id, args.verdict, args.note)
    _out(args, out, f"{out['work']['id']} -> {out['work']['status']}")

@command("dispatch", "kernel", "claim a stage for an employee and run its harness driver", AS,
         arg("--stage", choices=list(vocab.STAGES)), arg("--task"), arg("--schedule", help=argparse.SUPPRESS),
         arg("--dispatch-id", help=argparse.SUPPRESS),
         arg("--prepare", action="store_true", help="claim and write the brief, policy.json and the run "
             "token, and print them as JSON without running the body (an external supervisor runs it; "
             "CONTRACT §12)"),
         arg("--runs-as-agent-user", action="store_true", help="the supervisor's promise: it runs the body as "
             "the isolated agent user through the runner. Required with --prepare under isolation"))
def cmd_dispatch(args, k):
    if not args.as_:
        raise UsageError("--as <emp_id> is required")
    if args.prepare:
        if k.isolation and not args.runs_as_agent_user:
            raise PermissionError("--prepare under isolation needs --runs-as-agent-user: a supervisor that "
                                  "runs the body as itself defeats the trust boundary (CONTRACT §12)")
        out = k.prepare_dispatch(args.as_, args.stage, args.task)
        if out is None:
            _out(args, {"prepared": None}, f"nothing to do for {args.as_}")
            return NOTHING
        _out(args, {"prepared": out}, f"{out['stage']} prepared: run {out['run']} (finish with `holon run finish`)")
        return
    try:
        out = k.dispatch(args.as_, args.stage, args.task, dispatch_id=args.dispatch_id)
    except Exception as e:
        # A DISPATCH THAT DIED IS A ROW, not a traceback in a log nobody reads. Measured live
        # 2026-11-12: a dispatch died 246 times in an hour with every guard green -- the clock
        # ticked, every schedule read live, the doctor was silent, and the only evidence was a
        # line in `execution/runtime/dispatch.log`, which had no consumer at all. The heartbeat
        # writes the dispatch before it spawns this child, so the row already exists: this is
        # where it learns how it ended.
        k.record_dispatch(args.dispatch_id, "crashed", f"{type(e).__name__}: {e}")
        if args.schedule:
            k.schedules.record_outcome(args.schedule, False)
        raise
    if args.schedule:
        k.schedules.record_outcome(args.schedule, True)
    # A REFUSAL TAKEN HERE IS A WAKE THAT FIRED AND DID NOTHING, and this is the path the BROKER
    # takes. `holon tick` runs with `foreground=False`, so it does not call `dispatch` itself -- it
    # calls `_spawn_dispatch`, and THIS child decides and records the refusal. A `skipped:` event
    # written only in the tick's foreground branch is therefore never written in production:
    # MEASURED 2026-11-24, 118 refused wakes and 0 events after the broker restarted with that
    # branch in place. The doctor's `schedule.skipping` counts `skipped:` events, so the stall it
    # exists to report stayed invisible on the one path that runs unattended.
    if args.schedule and isinstance(out, dict) and out.get("dispatched") is False:
        k.work._event("schedule", args.schedule, None, None,
                      f"skipped: {out.get('why') or 'the dispatch was refused'}", actor="kernel")
    # THE WAKE'S OWN ANSWER MOVES ITS CADENCE, on the path that actually runs in production:
    # this child is where a spawned wake learns it was refused, so the schedule's `backoff`
    # climbs here (bounded by `[efficiency] wake_backoff_max`) and a dispatch that claims work
    # restores the authored cron. `out is None` is a wake that did nothing, so it backs off too.
    if args.schedule:
        refused = isinstance(out, dict) and out.get("dispatched") is False
        k.wake_cadence(args.schedule, bool(out) and not refused)
    if out is None:
        _out(args, {"dispatched": None}, f"nothing to do for {args.as_}")
        return NOTHING
    w = out.get("work") or {}
    _out(args, out, f"{out.get('stage')} run done; work {w.get('id')} -> {w.get('status')}")

@command("dispatches", "any", "the dispatch ledger: what every dispatch did, and why it refused",
         arg("--limit", type=int, default=20, help="how many rows (default 20)"),
         arg("--dept", help="only this department"), mutates=False, readonly=True)
def cmd_dispatch_list(args, k):
    # The read side of the ledger the heartbeat writes. Before it, the outcome of a dispatch
    # was a line in `execution/runtime/dispatch.log` with no consumer: the clock ticked, the
    # schedules read live, the doctor was silent, and 246 silent crashes in an hour appeared
    # nowhere. This is the surface a person (or a harness, through MCP) asks.
    #
    # It is `dispatches` and not `dispatch list`: the registry's families are either one
    # word or two, never both (`holon dispatch` already claims the first), and argparse
    # refuses a parser that answers to both names.
    rs = k.dispatches(limit=args.limit, dept=args.dept)
    # A dispatch's outcome is written when it CLAIMS, and a dispatch still in flight -- or one
    # that died before it could write anything -- has NO outcome yet. Those are exactly the rows
    # a person runs this command to see, so the format cannot assume one: `None:<10` raises
    # TypeError, and the command dies in the state it exists for.
    _out(args, rs, "\n".join(
        f"{r['spawned_at'][:19]}  {r['dept'] or '?':<16} {r['employee'] or '?':<12} "
        f"{r['stage'] or '?':<9} {(r['outcome'] or 'pending'):<10} {r['why'] or ''}" for r in rs)
        or "no dispatch has been recorded yet")

@command("tick", "kernel", "self-healing sweep, feedback-loop triggers, due schedules (call from any timer)",
         arg("--foreground", action="store_true"),
         arg("--shard", help="multi_repo layout: tick only this shard id "
                             "(default: every active shard, holding first)"))
def cmd_tick(args, k):
    # MULTI_REPO TICKS EVERY SHARD (P1-3). `k` here is bound to ONE database — the pool's
    # holding kernel — so a plain `k.tick` on a federated home serviced 1 of N shards while
    # every venture's schedules silently waited. `KernelPool.tick_all` is the same round-robin
    # the supervisor's pool uses; `--shard` narrows it to one id for a targeted manual tick.
    from holon.core.topology import layout_mode
    from holon.execution.pool import KernelPool
    if layout_mode(k.home.root) == "multi_repo":
        pool = KernelPool.for_home(k.home, actor=k.actor)
        try:
            if args.shard:
                ks = pool.get(args.shard)
                if ks is None:
                    known = ", ".join(pool.shards) or "none"
                    raise UsageError(f"unknown shard {args.shard!r} (known: {known})")
                out = ks.tick(foreground=args.foreground)
                _tick_summary(args, out)
                return
            slots = int((k.config.get("supervisor") or {}).get("max_workers", 24) or 24)
            out = pool.tick_all(foreground=args.foreground, global_max_slots=slots)
            _out(args, out, _pool_tick_summary(out))
        finally:
            pool.close()
        return
    out = k.tick(foreground=args.foreground)
    _tick_summary(args, out)


def _tick_summary(args, out) -> None:
    if out.get("busy"):
        # Another tick holds the lock: say so plainly. The next timer fires in two minutes and
        # a skipped tick is normal — silence here would read as a tick that did nothing.
        _out(args, out, "another tick is running; this one was skipped")
        return
    _out(args, out, f"swept {len(out['swept'])} expired leases; {len(out['triggered'])} triggers; "
                    f"fired {len(out['fired'])} schedules"
                    # A tick that reached its spawn bound deferred script work, and a summary
                    # without it reads as a drained board. Measured: the sweep was one unbounded
                    # query, so "fired 0 schedules" over a saturated tick was indistinguishable
                    # from a quiet one -- the shape this file has spent a dozen rounds removing.
                    + (f"; {out['script_deferred']} SCRIPT STAGE(S) DEFERRED (spawn bound)"
                       if out.get("script_deferred") else "")
                    + (f"; {len(out['trigger_failures'])} LOOP(S) RAISED: "
                       f"{', '.join(out['trigger_failures'])}" if out.get("trigger_failures") else "")
                    # A TRIGGER THAT HELD SOMETHING MUST SAY SO, NOT JUST BE COUNTED. The summary
                    # printed "N triggers" and nothing else, so a loop that returned a decision
                    # and a reason -- `_probation_reviews` now returns `probation_rejected` for a
                    # confirmation the head already rejected -- produced a line indistinguishable
                    # from a tick that did nothing. MEASURED 2026-11-24: the loop was holding two
                    # employees and the only surface that could have said so was counting them.
                    # This is clause 5 in the small: a refusal nobody is told about is a refusal
                    # that did not happen.
                    + _trigger_notes(out.get("triggered")))


def _pool_tick_summary(out) -> str:
    """The multi-shard `holon tick` summary: one clause per shard plus every error/alarm —
    a shard that failed to tick must be as visible as one that fired schedules."""
    parts = [f"mode {out.get('mode')}", f"ticked {out.get('ticked', 0)} shard(s)"]
    results = out.get("results") or {}
    fired_total = sum(len((r or {}).get("fired") or []) for r in results.values())
    busy = [sid for sid, r in results.items() if (r or {}).get("busy")]
    errored = {sid: (r or {}).get("error") for sid, r in results.items() if (r or {}).get("error")}
    parts.append(f"fired {fired_total} schedule(s) across {len(results)} shard(s)")
    if busy:
        parts.append(f"busy: {', '.join(sorted(busy))}")
    for sid, err in sorted(errored.items()):
        parts.append(f"{sid} ERROR: {err}")
    for sid, err in sorted((out.get("errors") or {}).items()):
        if sid not in errored:
            parts.append(f"{sid} ERROR: {err}")
    for a in out.get("alarms") or []:
        parts.append(f"ALARM {a.get('kind')}: {a.get('shard_id')}: {a.get('detail')}")
    return "; ".join(parts)


def _trigger_notes(triggered) -> str:
    """The notes carried by triggered items, as one clause of the tick summary.

    Only items that NAME something are listed: a trigger that opened work already appears on
    the board under its own title, while a trigger that HELD -- a rejected proposal not
    re-asked, a proposal parked -- has no other surface. Capped, because one tick may hold
    many and the summary is one line.
    """
    notes = []
    for t in triggered or []:
        if not isinstance(t, dict):
            continue
        note = t.get("note")
        if not note:
            continue
        who = t.get("probation_rejected") or t.get("ref") or t.get("id") or ""
        notes.append(f"{who}: {note}" if who else str(note))
    if not notes:
        return ""
    shown = "; ".join(notes[:3])
    more = len(notes) - 3
    return f"; HELD {len(notes)} ({shown}{f' and {more} more' if more > 0 else ''})"

@command("schedule add", "chair", "when an employee wakes (wake) or a recurring plan fires (recurring): a wake schedule is what dispatches a body at all",
         AS, arg("--kind", required=True, choices=list(vocab.SCHEDULE_KINDS)), arg("--cron", required=True,
                                                                                 help="5-field cron, UTC"),
         arg("--stage", choices=list(vocab.STAGES), help="wake: only this stage"),
         arg("--plan", help="recurring: the plan approved with --recurring"))
def cmd_schedule_add(args, k):
    row = k.schedules.add(args.kind, args.cron, employee_id=args.as_, stage=args.stage, template_id=args.plan)
    _out(args, row, f"{row['id']}  {row['kind']} '{row['cron']}' next {row['next_run_at']}")

@command("operation add", "chair", "a recurring job, in the cheapest lane that does it reliably (script, fast, full); "
         "the classifier enforces the lane, and with no decision model configured the lane is full and the "
         "approver reads why; the operation goes to its approver", arg("title"),
         arg("--intent", required=True, text=True, help="what each firing does: text, '-' for stdin, or @file"),
         arg("--dept", required=True),
         arg("--cron", help="5-field cron, e.g. '0 7 * * *'; or --on for an event trigger"),
         arg("--on", metavar="event:<pattern>", help="fire on events instead of a cron: the runtime that sees "
             "a matching event fires it (`holon operation fire`), once per cooldown; Holon never matches events"),
         arg("--lane", choices=list(vocab.LANES), help="default: the classifier's"),
         arg("--command", shell=True, help="the script lane: a command the kernel runs (no agent)"),
        arg("--entrypoint", metavar="<dept>:<name>",
            help="the script lane ADDRESSED through [dept.<slug>]: resolves the declared entry "
                 "point and stays inside its scope fence. Prefer this to --command -- measured "
                 "2026-11-16, 4 live operations named a declared entry point by absolute path, "
                 "so one piece of work had two addresses and only the un-governed one ran"),
         arg("--steps", text=True, help="the operation's own steps as a JSON list: each item a kind from the "
             "vocabulary (script|shell|call|sleep run by the kernel, agent wakes a body, "
             "branch_one|branch_all a conditional edge) with its command and its edges; "
             "'-' for stdin, or @file"),
         arg("--rubric", action="append", default=[], help="a criterion each result is judged on (repeat)"),
         arg("--why", help="required for a costlier lane than the classifier's, or an agent for a deterministic job"),
         arg("--deliver", action="store_true", help="send each result to the Chair through [notify] (a digest)"),
         arg("--workdir", path=True), arg("--task-class"), arg("--risk", default="normal", choices=list(vocab.RISKS)),
         arg("--project"))
def cmd_operation_add(args, k):
    # --entrypoint resolves a DECLARED address to the command the kernel runs, so an
    # operation and a hand-run share one address and one scope fence. Two operations
    # naming the same script two ways is the duplicate-address defect this closes.
    command = args.command
    if getattr(args, "entrypoint", None):
        if command:
            # Two addresses for one command. The governed one wins: --entrypoint
            # resolves a DECLARED address and keeps the scope fence, while a raw
            # --command is un-governed. Say which to drop, not merely "pass one".
            raise UsageError(
                "--entrypoint and --command both name the command. Keep "
                f"--entrypoint {args.entrypoint} (the governed address) and drop "
                "--command; or drop --entrypoint to run the raw command line.")
        try:
            slug, _, name = args.entrypoint.partition(":")
            if not slug or not name:
                raise ValueError("expected <dept>:<name>")
            ep = k.dept_entrypoint(slug, name)
        except (LookupError, ValueError) as exc:
            raise UsageError(
                f"--entrypoint {args.entrypoint!r} did not resolve: {exc}. "
                "Use the form <dept>:<name> naming a declared entry point "
                "(`holon dept entrypoints <dept>` lists them).")
        if not ep["exists"]:
            raise UsageError(
                f"--entrypoint {args.entrypoint} is declared but its script is "
                f"missing: {ep['path']}. Fix the entrypoint's command, or pass "
                "--command with the script to run.")
        command = ep["path"]
    a = k.add_operation(args.title, _text_arg(args.intent), dept=args.dept, cron=args.cron, event=args.on,
                      lane=args.lane,
                      command=command, rubric=args.rubric, why=args.why, task_class=args.task_class,
                      workdir=str(Path(args.workdir).expanduser().resolve()) if args.workdir else None,
                      risk=args.risk, project_ref=args.project, deliver=args.deliver, steps=_steps_arg(args.steps))
    plan = k.work.plan_for_approval(a["id"])
    if a.get("status") == "done":
        # `[governance] operation_auto_approve` decided it inside `add_operation`: the schedule
        # already exists, so "the approver is …" would name a queue this operation already left.
        _out(args, {"approval": a, "plan": plan, "work": a["id"], "auto_approved": True},
             _plan_text(k, a) + "\n\nAuto-approved by [governance] operation_auto_approve "
             "(risk=low, script lane, judged internal): the schedule has started.")
        return
    # Who signs: the chain's answer, named. "goes to its approver" without the name is what made a
    # routed approval read as a request to the operator (the audit's finding 3, 2026-11-14).
    appr = k.work.pending_approval(a["id"])
    who = appr["approver"] if appr and appr.get("approver") else "chair"
    who_name = k.org.employee(who.removeprefix("emp:"))["name"] if who.startswith("emp:") else who
    # The caller gets the WORK id back, not only the approval: the schedule does not exist until the
    # approval applies (`_apply_operation`), so a schedule id cannot be returned here — but the work
    # id can, and `operation list` carries it, which is what makes "create then inspect" one call
    # instead of a list-and-grep.
    _out(args, {"approval": a, "plan": plan, "work": a["id"]},
         _plan_text(k, a) + f"\n\nThe approver is {who} ({who_name}). On approval the schedule starts.")

@command("operation fire", "kernel", "fire an event operation: the runtime that saw a matching event calls this "
         "(once per cooldown, with the payload on the work)", arg("schedule_id"),
         arg("--payload", help="what the event carried, taken literally: never a file reference — a runtime "
             "relaying channel text MUST NOT let that text name a path. Use --payload-file for a file the "
             "runtime itself chose"),
         arg("--payload-file", path=True, help="read the payload from this file (the runtime's own choice of path)"))
def cmd_operation_fire(args, k):
    payload = args.payload
    if args.payload_file:
        payload = _read(args.payload_file)
    out = k.fire_routine(args.schedule_id, payload)
    sk = out.get("skipped")
    _out(args, out, f"skipped: {sk}" if sk else f"work {out.get('recurring_work')} fired")
    if sk:   # H-13: a skip is not a firing; runtimes count them (CONTRACT §13)
        return NOTHING

from holon.execution.legacy_cron import (  # noqa: F401,E402
    _FOREIGN_RUNTIME_RE,
    _PROTOCOL_KEYS,
    _READ_KEYS,
    legacy_cron,
)

@command("operation import", "chair", "propose operations from legacy cron-job protocols (cron-jobs/*.md); a dry "
         "run unless --apply", arg("files", nargs="+", path=True), arg("--dept", required=True),
         arg("--apply", action="store_true", help="create the operation proposals (each goes to its approver)"))
def cmd_operation_import(args, k):
    rows = []
    for f in args.files:
        r = legacy_cron(Path(f).expanduser())
        # R-1's prediction: the relevance refusal is named in the SURVEY, not only on the apply. A
        # dry run that prints a clean line for a file the apply would drop is the silence this
        # command already carried twice (a paused protocol reported as imported; a script-lane
        # refusal invisible until --apply). The rule is the importer's; this is its forecast.
        if r["foreign_runtime"]:
            r["error"] = ("refused: this job declares a runtime this kernel does not serve "
                          f"(`runtime: {r['provenance']['fields'].get('runtime')}`), so its data and its "
                          "clock live on another system. A proposal comes from relevance to this "
                          "organization — the job's own terms, an objective or a decomposition — not "
                          "from the existence of a legacy system's protocol files. Declare the kernel's "
                          "runtime, or drop `runtime:`, and it imports as this organization's own")
        elif args.apply and not r["paused"]:
            try:
                a = k.add_operation(r["title"], r["intent"], dept=args.dept, cron=r["cron"], command=r["command"],
                                  workdir=r["workdir"], deliver=r["deliver"], strict=False, imported=True)
                r.update(approval=a["id"], approver=a["approver"], grade=a["grade"])
            except (ValueError, LookupError) as e:
                r["error"] = str(e)
        rows.append({k_: v for k_, v in r.items() if k_ != "intent"})
    _out(args, rows, "\n".join(f"{'paused ' if r['paused'] else ''}{r['title']:<36} `{r['cron']}` "
                               f"{'script: ' + r['command'] if r['command'] else 'agent'}{' deliver' if r['deliver'] else ''}"
                               + (f"  -> {r['approval']} ({r['approver']}, G{r['grade']})"
                                  + (", starts OFF: outside-reach import, enable per job" if r.get("grade", 0) >= 3
                                     else ", starts on approval") if r.get("approval") else "")
                               + (f"  !! {r['error']}" if r.get("error") else "") for r in rows))

@command("operation list", "any", "operations: lane, schedule, firings and outcomes", mutates=False, readonly=True)
def cmd_operation_list(args, k):
    rs = k.operations()
    # The row leads with the id a caller can pass to the next command. It used to lead with the same
    # id under the key `schedule`, with no `id` at all — so an agent that had just created an
    # operation had no handle to name it by, and had to list-and-grep to find its own work.
    _out(args, rs, "\n".join(f"{r['id']}  {'on ' if r['enabled'] else 'off'} {r['lane']:<6} {r['cron']:<14} "
                             f"{r['title']}  ({r['fired']} fired, {r['done']} done, {r['failed']} failed)"
                             for r in rs) or "no operations")

@command("smoke", "chair", "RUN the smoke checks: the infrastructure each department runs on ([smoke]); a "
         "critical failure blocks that department's agents. This re-runs them and writes the cache (~50s), "
         "so reach for it when you need a fresh reading -- `holon doctor` reports the same verdicts from the "
         "cache in under a second, and is the better answer to 'is this instance healthy'",
         arg("--dept"), arg("--cached", action="store_true", help="the last results, if fresh"))
def cmd_smoke(args, k):
    # **`--cached` HONOURS `--dept` TOO.** The cached branch read `smoke_results()`, which takes
    # only a freshness age and returns every department's rows -- so `--cached --dept X` accepted
    # the flag, dropped it, and answered about the whole instance with no hint the filter was
    # ignored. Measured 2026-11-16: rows for `alpha` and `beta`, `smoke --cached --dept alpha`
    # → both, identical to the no-dept call, while the fresh path (`run_smoke(args.dept)`) does
    # filter. Two branches of one flag disagreeing is the defect; the answer an operator gets is
    # about their instance rather than their department, which is the wrong answer to the
    # question they asked.
    if args.cached:
        rs = k.smoke_results()
        if args.dept:
            rs = [r for r in rs if r.get("dept") == args.dept]
    else:
        rs = k.run_smoke(args.dept)
    # A RETIRED CHECK PRINTS AS RETIRED, NOT AS A FAILURE. `ok` is None for one the operator marked
    # gone, and the old line tested `if r['ok']` -- so None read as falsy, printed `warn` or `FAIL`,
    # and counted in `bad`. The operator's whole complaint was that dead checks and live faults were
    # indistinguishable, and the printer was reproducing it on the very change meant to fix it.
    def _verdict(r):
        if r.get("retired"):
            return "retrd"
        return "ok  " if r["ok"] else ("FAIL" if r["critical"] else "warn")

    bad = [r for r in rs if r["ok"] is False]
    _out(args, rs, "\n".join(f"{_verdict(r)} {r['dept'] or 'org':<12} {r['name']} ({r['seconds']}s)"
                             + ("" if r["ok"] else f"\n     {r['tail'][-300:]}")
                             for r in rs) or "no smoke checks ([smoke] in holon.toml)")
    return 1 if any(r["critical"] for r in bad) else 0

@command("objective add", "chair", "an objective: decomposed into work and operations, reviewed against its key results "
         "until they are met", arg("title"), arg("--intent", required=True, text=True, help="text, '-' for stdin, or @file"),
         arg("--dept", required=True), arg("--key-result", action="append", default=[], dest="key_results",
                                           help="a measurable result that says the objective is met (repeat)"),
         arg("--project"), arg("--workdir", path=True))
def cmd_objective_add(args, k):
    o = k.add_objective(args.title, _text_arg(args.intent), dept=args.dept, key_results=args.key_results,
                        project_ref=args.project,
                        workdir=str(Path(args.workdir).expanduser().resolve()) if args.workdir else None)
    _out(args, o, _line(o) + f"\n  first stage: {k.work.stages(o['id'])[0]['stage']}")

@command("objective show", "any", "an objective's dashboard: key results, its work, its operations and their playbooks",
         arg("objective_id"), mutates=False, readonly=True)
def cmd_objective_show(args, k):
    text = k.objective_dashboard(args.objective_id)
    _out(args, {"objective": args.objective_id, "dashboard": text}, text)

@command("playbook list", "any", "playbooks: each operation's and task class's protocol and rubric, with its version",
         arg("--dept"), mutates=False, readonly=True)
def cmd_playbook_list(args, k):
    from holon.capabilities import playbooks
    rows = []
    for d in k.org.depts():
        if args.dept and d["slug"] != args.dept:
            continue
        for name in k.skills.names(d["slug"]):
            pb = playbooks.read(k.skills, d["slug"], name)
            if pb and pb["layer"].startswith("dept:"):
                ev = k.playbook_evidence(name, d["id"], pb["version"])
                rows.append({"dept": d["slug"], "name": name, "version": pb["version"], "criteria": len(pb["rubric"]),
                             "runs_on_version": ev["runs"]})
    _out(args, rows, "\n".join(f"{r['dept']:<12} {r['name']:<40} v{r['version']}  {r['criteria']} criteria, "
                               f"{r['runs_on_version']} runs on this version" for r in rows) or "no playbooks")

@command("playbook show", "any", "a playbook: its protocol, rubric, and the evidence its next refinement will read",
         arg("name"), arg("--dept", required=True), mutates=False, readonly=True)
def cmd_playbook_show(args, k):
    from holon.capabilities import playbooks
    pb = playbooks.read(k.skills, args.dept, args.name)
    if not pb:
        # `NotFound`, not a bare `LookupError`: it is the class the SERVICE layer raises for the
        # same event ("no task", "no run", "no schedule", "no department"), and `main()` answers
        # it with `{"error": "NotFound"}`. Four sites in this file raised `LookupError`, so an
        # agent branching on the class read "no playbook" and "no task" as two different failures
        # when they are one. `NotFound` subclasses `LookupError`, so the exit code (1) and the
        # catch-all bucket are unchanged -- only the name an agent reads.
        from holon.execution.work import NotFound
        raise NotFound(f"no playbook {args.name} in {args.dept}")
    ev = k.playbook_evidence(args.name, k.org.dept(args.dept)["id"], pb["version"])
    history = [e for e in k.work.events(f"@{args.dept}/{args.name}", limit=20)]
    text = (f"{args.name} v{pb['version']} ({pb['layer']})\n\n{pb['protocol']}\n\nRubric:\n"
            + "\n".join(f"- {c}" for c in pb["rubric"])
            + f"\n\nOn v{pb['version']}: {ev['runs']} runs, {ev['done']} done, {ev['failed']} failed, "
            f"{len(ev['verify_fails'])} verifier failures, {len(ev['disagreements'])} judge/verifier disagreements\n"
            + "".join(f"  {x['criterion'][:80]}: mean p={x['mean']:.2f} over {x['n']}\n" for x in ev["criteria"])
            + "\nHistory:\n" + "".join(f"  {e['ts'][:16]} {e['from_status'] or ''}->{e['to_status']} {e['note'] or ''}\n"
                                       for e in history))
    _out(args, {**pb, "evidence": ev, "history": history}, text)

@command("classify", "employee", "ask the decision model which lane a job needs (script, fast, full)",
         arg("title"), arg("--intent", required=True, text=True, help="text, '-' for stdin, or @file"), arg("--command", shell=True),
         mutates=False, readonly=True)
def cmd_classify(args, k):
    c = k.classify(args.title, _text_arg(args.intent), args.command)
    _out(args, c, f"lane: {c['lane'] or 'unsure (full)'}" + (
        f" ({c['confidence']:.0%}; external effects p={c['external_p']})" if c["source"] == "classifier"
        else f" (classifier {c['source']}{': ' + c['error'] if c.get('error') else ''})"))

@command("post-execute", "kernel", "run a handed-in result's machine checks and rubric judge (the heartbeat spawns "
         "this)", arg("work_id"))
def cmd_post_execute(args, k):
    out = k.post_execute(args.work_id)
    _out(args, out, f"{args.work_id}: " + (f"-> {out['work']['status']}" if out.get("work") else str(out or "nothing held")))

@command("run-script", "kernel", "run a ready script-lane stage (the heartbeat spawns this)", arg("stage_id", nargs="?"))
def cmd_run_script(args, k):
    out = k.run_script(args.stage_id)
    if out is None:
        _out(args, {"ran": None}, "no script stage ready")
        return NOTHING
    w = out.get("work") or {}
    _out(args, out, f"script run done; work {w.get('id')} -> {w.get('status')}")

@command("schedule list", "any", "schedules", mutates=False, readonly=True)
def cmd_schedule_list(args, k):
    rows = k.schedules.list()
    _out(args, rows, "\n".join(f"{r['id']}  {r['kind']:<9} '{r['cron']}' {'on ' if r['enabled'] else 'off'} next "
                               f"{r['next_run_at']} {r['employee_id'] or r['template_id']}"
                               + (f" stage={r['stage']}" if r["stage"] else "") for r in rows) or "no schedules")

@command("schedule show", "any", "one HOLON SCHEDULE in full -- its row, its next fire, its last fire, and the last "
         "outcomes it produced: the single-target read that 'why didn't my job run?' needs. Restricted "
         "to Holon's own schedule table; `holon automation show` covers adopted systemd and timer "
         "units too, for the same ref",
         arg("schedule_id"), arg("--dispatches", type=int, default=5,
                                 help="how many recent dispatches to include (default 5)"), mutates=False, readonly=True)
def cmd_schedule_show(args, k):
    """The one read an agent needs to answer "why didn't my job run?".

    There was none. `schedule` was {add, list, enable, cron, disable}: no `show`, and `list` takes
    no filter. So the answer cost a full 87-row dump plus a client-side grep, and the dispatch
    ledger could only be filtered by `--limit/--dept`, never by the schedule the caller cared about.
    """
    s = k.schedules.get(args.schedule_id)  # raises NotFound with the id in the message
    row = dict(s)
    # The name the operator reads. A schedule points at a plan or an employee, and the raw id is
    # not the thing a person recognises; the title is on the plan's parent work.
    title, command, workdir, work_id = None, None, None, None
    if row.get("template_id"):
        try:
            plan = k.work.get(row["template_id"])
            work_id = plan["parent_id"]
            title = k.work.get(work_id)["title"]
            body = (k.work.output(row["template_id"]) or {"body": {}})["body"]
            command = body.get("command")
            workdir = k.work.get(work_id).get("workdir") or body.get("workdir")
        except Exception:
            title = None
    # The command and the workdir are the first two things a "why didn't my job run?" reader needs,
    # and the first version of this read did not carry them: `command` and `workdir` both came back
    # None on a schedule whose whole problem was a command that does not resolve. A read that omits
    # the thing the question is about answers a different question.
    row["title"], row["command"], row["workdir"], row["work"] = title, command, workdir, work_id
    row["plan"] = row.get("template_id")
    row["dispatches"] = [dict(r) for r in k.wconn.execute(
        "SELECT id, outcome, why, run_id, spawned_at, finished_at FROM dispatches "
        "WHERE schedule_id=? ORDER BY spawned_at DESC LIMIT ?", (args.schedule_id, args.dispatches))]
    # The failure streak is on the row already; the LAST OUTCOME is the one thing a reader wants
    # first, so it is named rather than left to be inferred from the list.
    row["last_outcome"] = row["dispatches"][0]["outcome"] if row["dispatches"] else None
    _out(args, row, "\n".join(
        [f"{row['id']}  {row['kind']} '{row['cron'] or row.get('event') or ''}' "
         f"{'on' if row['enabled'] else 'off'}",
         f"  title      {title or '(no plan)'}",
         f"  command    {command or '(wakes a body — no command)'}",
         f"  workdir    {workdir or '(the run directory)'}",
         f"  next fire  {row['next_run_at'] or 'NEVER — this row cannot fire'}",
         f"  last fire  {row['last_run_at'] or 'never'}",
         f"  streak     {row['failure_streak']}   missed {row['missed']}"]
        + [f"  {d['spawned_at'][:19]}  {d['outcome'] or 'open':<10} {d['why'] or ''}"
           for d in row["dispatches"]]))

@command("schedule enable", "chair", "enable a schedule (refuses an unstaffed lane unless --force; the refusal names the hire that works in that department's charter)",
         arg("schedule_id"), arg("--force", action="store_true",
                                   help="the Chair's explicit word: light it though its lane is unstaffed"))
def cmd_schedule_enable(args, k):
    _out(args, k.schedules.set_enabled(args.schedule_id, True, force=args.force),
         f"{args.schedule_id} enabled")

@command("schedule cron", "chair", "move a schedule's clock (5-field cron, UTC): recomputes the "
         "next fire from now. A schedule whose clock was wrong had no way to be corrected — the "
         "cron was fixed at insert, so the only fix was to disable and re-create the schedule, "
         "losing its history", arg("schedule_id"), arg("cron"))
def cmd_schedule_cron(args, k):
    # Prose on stdout, and its REFUSAL on stdout too — the one verb an agent cannot parse, and the
    # one whose whole job is to correct a clock. `holon: <error>` on stdout is read as data by any
    # caller that splits the stream.
    try:
        row = k.schedules.set_cron(args.schedule_id, args.cron)
    except ValueError as e:
        raise ValueError(str(e)) from None
    _out(args, row, f"{args.schedule_id} now runs {args.cron}")
    return 0

@command("schedule command", "chair", "repoint a schedule's command: the fix `schedule.dead` tells you to "
         "make, which no verb could make — the command lives in the approved plan's output body, so a "
         "script that moved left the clock firing at a path that no longer exists",
         arg("schedule_id"), arg("--command", required=True, help="the command this schedule runs from now on"),
         arg("--workdir", help="the directory the command runs in (default: the run directory)"))
def cmd_schedule_command(args, k):
    """Change what an approved operation runs, without re-approving it.

    `schedule.dead` says "fix the command or disable the row", and until this existed the CLI could
    only do the second: the command is written into the plan's OUTPUT body at approval, and nothing
    rewrote an output. Measured on the live instance: three enabled schedules still ran scripts under
    the retired `~/organism/organism` tree after those scripts had moved into `~/holon/departments/`
    — the work migrated and the clock did not.
    """
    from holon.execution.service import command_resolves
    s = k.schedules.get(args.schedule_id)
    if not s.get("template_id"):
        raise ValueError(f"schedule {args.schedule_id} has no plan, so it has no command to repoint "
                         "(it wakes a body)")
    plan_id = s["template_id"]
    out = k.work.output(plan_id)
    if out is None:
        raise ValueError(f"schedule {args.schedule_id}: its plan {plan_id} has no output to edit")
    body = dict(out["body"])
    old = body.get("command")
    if body.get("operation_steps"):
        # command and steps are mutually exclusive (the classifier prices them differently), so a
        # repoint onto a steps operation clears the steps rather than leaving both live
        body.pop("operation_steps", None)
    body["command"] = args.command
    # The workdir moves with the command: a script that moved takes its directory with it, and a
    # repoint that fixed the path but left the old workdir traded `schedule.dead` for
    # `schedule.workdir` — the same defect one field over. It lives on the WORK row, not in the
    # output body (`schedule.workdir` reads `w.workdir`), so the body edit alone would not move it.
    k.work.repoint_plan(
        plan_id, out["id"], body,
        workdir=args.workdir, workdir_provided=args.workdir is not None,
        note=(f"command repointed: {old or '(none)'} -> {args.command}"
              + (f"; workdir -> {args.workdir}" if args.workdir is not None else "")))
    if not command_resolves(args.command, k.home):
        print(f"holon: warning: `{args.command}` does not resolve on this machine yet — the next "
              f"firing will still be refused", file=sys.stderr)
    _out(args, k.schedules.get(args.schedule_id),
         f"{args.schedule_id} now runs `{args.command}`" + (f" (was `{old}`)" if old else ""))
    return 0

@command("schedule disable", "chair", "disable a schedule", arg("schedule_id"),
         arg("--reason", help="why it is being disabled; recorded in the audit trail "
                              "(e.g. shadowed-by-systemd-permanent)"))
def cmd_schedule_disable(args, k):
    _out(args, k.schedules.set_enabled(args.schedule_id, False, reason=args.reason),
         f"{args.schedule_id} disabled")

