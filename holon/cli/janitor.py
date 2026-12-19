"""`holon janitor` commands: manifest-enforced dry-run-by-default directory janitor.

Thin L4 CLI wiring delegating to `holon.planes.platform.janitor` (L3).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from holon.cli._core import _out, arg, command
from holon.planes.platform import janitor


def _emit(args, payload: Any, fmt: str, text_lines: list[str]) -> int:
    text = json.dumps(payload, indent=2, sort_keys=True) if fmt == "json" else "\n".join(text_lines)
    _out(args, payload, text)
    return 0


@command(
    "janitor scan",
    "any",
    "scan holding, ventures, services, and plugins for layout drift (strictly read-only)",
    arg("--repo", dest="repo", default=None, help="limit scan to one repo slug or namespace"),
    arg("--max-blob-mb", dest="max_blob_mb", type=float, default=5.0, help="blob size threshold in MB"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_janitor_scan(args, k):
    plan = janitor.scan_workspace(
        Path(k.home.root),
        max_git_blob_mb=args.max_blob_mb,
        repo_filter=args.repo,
    )
    data = plan.to_dict()
    lines = [
        f"scanned={len(plan.repos_scanned)} total={len(plan.findings)} "
        f"movable={plan.movable_count} secrets_alert_only={plan.secret_count}",
    ]
    for f in plan.findings:
        tag = "MOVE" if f.auto_movable else ("ALERT" if f.category == janitor.CAT_SECRET_IN_REPO else "BLOCK")
        lines.append(f"  [{tag} {f.category}] {f.repo} {f.rel_path} -> {f.suggested_dest}")
    return _emit(args, data, args.fmt, lines)


@command(
    "janitor apply",
    "chair",
    "quarantine movable janitor findings reversibly (dry-run unless --apply is passed)",
    arg("--repo", dest="repo", default=None, help="limit scan/apply to one repo slug or namespace"),
    arg("--max-blob-mb", dest="max_blob_mb", type=float, default=5.0, help="blob size threshold in MB"),
    arg("--batch-id", dest="batch_id", default=None, help="explicit batch ID for rollback"),
    arg("--apply", dest="apply_changes", action="store_true", help="execute reversible quarantine moves"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_janitor_apply(args, k):
    home = Path(k.home.root)
    plan = janitor.scan_workspace(home, max_git_blob_mb=args.max_blob_mb, repo_filter=args.repo)
    if not args.apply_changes:
        data = plan.to_dict()
        data["dry_run"] = True
        lines = [
            f"DRY-RUN: {plan.movable_count} movable, {plan.secret_count} secret alert(s) (pass --apply to quarantine)",
        ]
        return _emit(args, data, args.fmt, lines)
    res = janitor.apply_janitor_plan(home, plan, batch_id=args.batch_id)
    res["dry_run"] = False
    lines = [
        f"applied batch={res['batch_id']} moved={res['moved_count']} skipped={res['skipped_count']}",
    ]
    return _emit(args, res, args.fmt, lines)


@command(
    "janitor rollback",
    "chair",
    "restore every file quarantined under a janitor batch ID with SHA-256 verification",
    arg("batch_id", help="batch ID recorded in janitor_moves.jsonl"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_janitor_rollback(args, k):
    res = janitor.rollback_janitor_batch(Path(k.home.root), args.batch_id)
    lines = [
        f"rollback batch={res['batch_id']} restored={res['restored_count']} errors={res['error_count']} ok={res['ok']}",
    ]
    return _emit(args, res, args.fmt, lines)
