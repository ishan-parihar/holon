"""`holon evolve` commands: immune incidents, N-ops scheduler, briefs, crystallization & kernel gate.

Thin L4 read-only CLI wiring delegating to `holon.planes.immune` and `holon.planes.evolution` (L3).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from holon.cli._core import _out, arg, command
from holon.planes.evolution import (
    autonomy_leverage_report,
    compile_evolution_brief,
    dag_context,
    default_crystallize_db_path,
    default_evolution_db_path,
    default_kernel_gate_db_path,
    evaluate_due,
    list_mutations,
    list_scopes,
    list_trials,
    prepare_worktree,
    promote_mutation,
    rank_candidates,
    run_constitutional_checks,
)
from holon.planes.governance.gate_queue import default_gate_db_path, list_requests
from holon.planes.immune import (
    default_immune_db_path,
    detect_cross_venture_clusters,
    list_incidents,
)


def _emit(args, payload: Any, fmt: str, text_lines: list[str]) -> int:
    text = json.dumps(payload, indent=2, sort_keys=True) if fmt == "json" else "\n".join(text_lines)
    _out(args, payload, text)
    return 0


@command(
    "evolve intake",
    "any",
    "run the deterministic ($0) N-ops evolution intake: compile emp/hod/ceo "
    "fresh-init briefs, materialize HOD missing-process PR-* proposals, and "
    "apply the agentic-dispatch daily caps (default: briefs only, zero LLM)",
    arg("--scope", default=None,
        help="limit to one scope (altitude, scope_key, or scope_id; e.g. holding, hod:oss-growth)"),
    arg("--dry-run", action="store_true",
        help="report what would be written without touching disk or the ledger"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text",
        help="output format"),
    mutates=True,
)
def cmd_evolve_intake(args, k):
    from holon.planes.evolution import intake as evo_intake
    payload = evo_intake.run_intake(
        Path(k.home.root), scope=args.scope, dry_run=bool(args.dry_run), kernel=k,
    )
    if args.fmt == "json":
        text = json.dumps(payload, indent=2, sort_keys=True, default=str)
    else:
        lines = [
            f"evolution intake: due={payload['due_count']} dry_run={payload['dry_run']} "
            f"llm_calls={payload['llm_calls']}",
        ]
        for b in payload["briefs"]:
            mark = "wrote" if b["brief_written"] else ("unchanged" if not b["brief_changed"] else "dry-run")
            lines.append(f"  [{b['altitude']}] {b['scope_key']} ({b['reason']}) -> {mark} {b['brief_path']}")
        for p in payload["process_proposals"]:
            lines.append(f"  proposal[{p['action']}] {p.get('process_id') or p.get('file')} -> {p.get('objective_id') or p.get('repo')}")
        for d in payload["dispatch"]:
            lines.append(f"  dispatch[{d['action']}] {d['scope_key']}: {d.get('reason', '')}")
        text = "\n".join(lines)
    _out(args, payload, text)
    return 0


@command(
    "evolve status",
    "any",
    "show Phase 5 immune, evolution ledger, crystallization & kernel-gate summary (read-only)",
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_evolve_status(args, k):
    home = Path(k.home.root)
    imm_db = default_immune_db_path(home)
    evo_db = default_evolution_db_path(home)
    cry_db = default_crystallize_db_path(home)
    kg_db = default_kernel_gate_db_path(home)

    open_inc = list_incidents(imm_db, status="open", readonly=True)
    clusters = detect_cross_venture_clusters(imm_db, readonly=True)
    scopes = list_scopes(evo_db, readonly=True)
    due = evaluate_due(evo_db, readonly=True)
    trials = list_trials(cry_db, readonly=True)
    mutations = list_mutations(kg_db, readonly=True)

    from holon.planes.evolution import intake as evo_intake
    istat = evo_intake.intake_status(home)

    payload = {
        "open_incidents": len(open_inc),
        "cross_venture_clusters": len(clusters),
        "tracked_scopes": len(scopes),
        "due_reviews": len(due),
        "crystallization_trials": len(trials),
        "graduated_trials": sum(1 for t in trials if t.get("status") == "graduated"),
        "kernel_mutations": len(mutations),
        "intake": istat,
    }
    lines = [
        f"immune: open_incidents={payload['open_incidents']} cross_venture_clusters={payload['cross_venture_clusters']}",
        f"evolution: tracked_scopes={payload['tracked_scopes']} due_reviews={payload['due_reviews']}",
        f"crystallization: trials={payload['crystallization_trials']} graduated={payload['graduated_trials']}",
        f"kernel_gate: mutations={payload['kernel_mutations']}",
        f"intake: auto_dispatch={istat['evolution_config']['auto_dispatch_agentic_evo']} "
        f"dept_cap={istat['evolution_config']['max_agentic_evo_per_day_dept']} "
        f"ceo_cap={istat['evolution_config']['max_agentic_evo_per_day_ceo']} "
        f"dispatch_today={istat['dispatch_today'] or '{}'}",
    ]
    return _emit(args, payload, args.fmt, lines)


@command(
    "evolve due",
    "any",
    "list due N-ops, staleness, and interrupt evolution reviews (read-only)",
    arg("--altitude", choices=("emp", "hod", "ceo", "all"), default="all", help="filter by altitude"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_evolve_due(args, k):
    home = Path(k.home.root)
    alt = None if args.altitude == "all" else args.altitude
    triggers = evaluate_due(default_evolution_db_path(home), altitude=alt, readonly=True)
    payload = [t.to_dict() for t in triggers]
    lines = [
        f"[{t.priority}] {t.scope_key} mode={t.mode} reason={t.reason}"
        + (" (cooldown bypassed)" if t.bypassed_cooldown else "")
        for t in triggers
    ] or ["no evolution reviews due"]
    return _emit(args, payload, args.fmt, lines)


@command(
    "evolve brief",
    "any",
    "compile a deterministic ($0) fresh-init evolution brief (read-only)",
    arg("--altitude", choices=("emp", "hod", "ceo"), required=True, help="brief altitude"),
    arg("--scope", required=True, help="scope identifier (process, venture, or holding)"),
    arg("--cold-start", action="store_true", help="render emp office-setup cold-start brief"),
    arg("--max-chars", type=int, default=16000, help="maximum character budget"),
    arg("--format", dest="fmt", choices=("md", "json"), default="md", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_evolve_brief(args, k):
    home = Path(k.home.root)
    ctx: dict[str, Any] = {}
    if args.altitude == "ceo":
        imm_db = default_immune_db_path(home)
        gate_db = default_gate_db_path(home)
        cry_db = default_crystallize_db_path(home)
        clusters = detect_cross_venture_clusters(imm_db, readonly=True)
        pending_gates = list_requests(gate_db, status="pending", readonly=True)
        trials = list_trials(cry_db, readonly=True)
        ctx = {
            "cross_venture_clusters": [
                f"{c['failure_class']} across {','.join(c['ventures'])} ({c['total_hits']} hits)"
                for c in clusters
            ],
            "pending_board_gates": len(pending_gates),
            "autonomy_leverage": autonomy_leverage_report([], trials),
        }
    elif args.altitude == "hod":
        imm_db = default_immune_db_path(home)
        inc = list_incidents(imm_db, status="open", repo=args.scope, readonly=True)
        ctx = {
            "immune_clusters": [
                f"{i['id']} [{i['failure_class']}] {i['title']} (hits={i['hit_count']})"
                for i in inc[:10]
            ],
        }
        ctx.update(dag_context(home, args.scope))
    brief_md = compile_evolution_brief(
        args.altitude,
        args.scope,
        ctx,
        cold_start=bool(args.cold_start),
        max_chars=max(200, int(args.max_chars)),
    )
    payload = {
        "altitude": args.altitude,
        "scope": args.scope,
        "cold_start": bool(args.cold_start),
        "brief_md": brief_md,
    }
    text = json.dumps(payload, indent=2, sort_keys=True) if args.fmt == "json" else brief_md
    _out(args, payload, text)
    return 0


@command(
    "evolve incidents",
    "any",
    "list fingerprinted immune_incidents and cross-venture clusters (read-only)",
    arg("--status", choices=("open", "all"), default="open", help="incident status filter"),
    arg("--repo", default=None, help="limit to one repo/venture"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_evolve_incidents(args, k):
    imm_db = default_immune_db_path(Path(k.home.root))
    rows = list_incidents(imm_db, status=args.status, repo=args.repo, readonly=True)
    clusters = detect_cross_venture_clusters(
        imm_db, include_closed=(args.status == "all"), readonly=True
    )
    payload = {"incidents": rows, "cross_venture_clusters": clusters}
    lines = [
        f"{r['id']} [{r['status']}] alt={r['owner_altitude']} hits={r['hit_count']} "
        f"suppressed={r['suppressed_hits']} reopens={r['reopen_count']} {r['repo'] or '-'}: {r['title']}"
        for r in rows
    ] or ["no immune incidents recorded"]
    if clusters:
        lines.append(f"cross_venture_clusters: {len(clusters)}")
    return _emit(args, payload, args.fmt, lines)


@command(
    "evolve crystallize",
    "any",
    "show crystallization trials or rank candidates (read-only)",
    arg("action", nargs="?", choices=("status", "rank"), default="status", help="sub-view"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_evolve_crystallize(args, k):
    trials = list_trials(default_crystallize_db_path(Path(k.home.root)), readonly=True)
    if args.action == "rank":
        ranked = rank_candidates([])
        return _emit(args, {"candidates": ranked, "trials": len(trials)}, args.fmt,
                     ["no telemetry rows provided; pass telemetry via API to rank candidates"])
    lev = autonomy_leverage_report([], trials)
    payload = {"trials": trials, "autonomy_leverage": lev}
    lines = [
        f"{t['id']} [{t['status']}] {t['repo']}:{t['process_id']} "
        f"match={t['match_rate']} shadow={t['shadow_agreed']}/{t['shadow_runs']}"
        for t in trials
    ] or ["no crystallization trials recorded"]
    return _emit(args, payload, args.fmt, lines)


@command(
    "evolve kernel-gate",
    "any",
    "show CEO Constitutional Kernel Mutation Gate history (read-only)",
    arg("action", nargs="?", choices=("status",), default="status", help="sub-view"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_evolve_kernel_gate(args, k):
    mutations = list_mutations(default_kernel_gate_db_path(Path(k.home.root)), readonly=True)
    payload = {"mutations": mutations}
    lines = [
        f"{m['id']} [{m['status']}] branch={m['branch']} tag={m.get('rollback_tag') or '-'}"
        for m in mutations
    ] or ["no kernel mutations recorded"]
    return _emit(args, payload, args.fmt, lines)


@command(
    "evolve kernel-mutate",
    "chair",
    "run CEO Constitutional Kernel Gate in isolated git worktree",
    arg("--id", dest="mut_id", required=True, help="mutation identifier"),
    arg("--repo", dest="repo", required=True, help="kernel git repository path"),
    arg("--patch-file", dest="patch_file", default=None, help="patch file to apply via git apply"),
    arg("--apply-cmd", dest="apply_cmd", default=None, help="command run inside worktree to apply change"),
    arg("--test-cmd", dest="test_cmd", default=None, help="test command to run inside worktree"),
    arg("--allow-self-amend", dest="allow_self_amend", action="store_true",
        help="permit edits to the 6 PROTECTED_GATE_PATHS (requires --adr-ref)"),
    arg("--adr-ref", dest="adr_ref", default=None,
        help="ADR id authorizing a protected-path self-amendment (recorded in the manifest)"),
    arg("--promote", action="store_true", help="ff-merge and tag pre-evo-<id> when all gates pass"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_evolve_kernel_mutate(args, k):
    import subprocess
    repo = Path(args.repo).resolve()
    db_path = default_kernel_gate_db_path(Path(k.home.root))
    prep = prepare_worktree(db_path, repo, args.mut_id)
    wt = Path(prep["worktree_path"])
    try:
        if args.patch_file:
            p = Path(args.patch_file).resolve()
            subprocess.run(["git", "apply", str(p)], cwd=str(wt), check=True, capture_output=True, text=True)
        elif args.apply_cmd:
            subprocess.run(args.apply_cmd, cwd=str(wt), shell=True, check=True, capture_output=True, text=True)
        dirty = subprocess.run(
            ["git", "status", "--porcelain"], cwd=str(wt), check=True, capture_output=True, text=True
        ).stdout.strip()
        if dirty:
            subprocess.run(["git", "add", "-A"], cwd=str(wt), check=True, capture_output=True)
            subprocess.run(
                ["git", "commit", "-q", "-m", f"evo(kernel): {args.mut_id}"],
                cwd=str(wt), check=True, capture_output=True,
            )
    except subprocess.CalledProcessError as exc:
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=str(repo), capture_output=True)
        payload = {"id": args.mut_id, "status": "rejected", "reason": f"apply failed: {exc}"}
        _emit(args, payload, args.fmt, [f"{args.mut_id} [rejected] apply failed"])
        return 1

    checked = run_constitutional_checks(
        db_path, args.mut_id, test_cmd=args.test_cmd,
        allow_self_amend=args.allow_self_amend, adr_ref=args.adr_ref)
    _notice = ((checked.get("gates") or {}).get("protected_gate_tamper") or {}).get("chair_notice")
    if _notice:
        print(f"CHAIR NOTICE: {_notice['notice']}", file=sys.stderr)
    if checked["status"] != "passed":
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=str(repo), capture_output=True)
        _emit(
            args,
            checked,
            args.fmt,
            [f"{checked['id']} [{checked['status']}] {checked.get('reason', '')}"],
        )
        return 1

    if args.promote:
        promoted = promote_mutation(db_path, args.mut_id, repo, promote_mode="ff_merge", cleanup_worktree=True)
        _emit(
            args,
            promoted,
            args.fmt,
            [f"{promoted['id']} [promoted] tag={promoted.get('rollback_tag')}"],
        )
        return 0

    _emit(args, checked, args.fmt, [f"{checked['id']} [passed] worktree={wt}"])
    return 0
