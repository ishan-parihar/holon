"""`holon janitor` commands: manifest-enforced dry-run-by-default directory janitor.

Thin L4 CLI wiring delegating to `holon.planes.platform.janitor` (L3).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from holon.cli._core import _out, arg, command
from holon.planes.platform import janitor
from holon.planes.platform.control_config import load_control_config
from holon.planes.platform.layout_manifest import LayoutDirEntry, register_dir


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
    "janitor safe-scan",
    "any",
    "list opt-in safe-tier auto-quarantine candidates (untracked zero-ref ephemera only)",
    arg("--repo", dest="repo", default=None, help="limit scan to one repo slug or namespace"),
    arg("--max-blob-mb", dest="max_blob_mb", type=float, default=5.0, help="blob size threshold in MB"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=False,
    readonly=True,
)
def cmd_janitor_safe_scan(args, k):
    home = Path(k.home.root)
    plan = janitor.scan_workspace(home, max_git_blob_mb=args.max_blob_mb, repo_filter=args.repo)
    cands = janitor.safe_auto_quarantine_candidates(home, plan)
    by_repo: dict[str, int] = {}
    for f in cands:
        by_repo[f.repo] = by_repo.get(f.repo, 0) + 1
    data = {
        "safe_auto_quarantine_enabled": _safe_auto_enabled(home),
        "candidate_count": len(cands),
        "by_repo": dict(sorted(by_repo.items())),
        "candidates": [f.to_dict() for f in cands],
    }
    lines = [
        f"safe-tier candidates={len(cands)} enabled={data['safe_auto_quarantine_enabled']}",
    ]
    for repo, n in sorted(by_repo.items()):
        lines.append(f"  {repo}: {n}")
    for f in cands:
        lines.append(f"  [SAFE {f.category}] {f.repo} {f.rel_path} ({f.size_bytes} B)")
    return _emit(args, data, args.fmt, lines)


@command(
    "janitor safe-apply",
    "chair",
    "quarantine safe-tier candidates only; requires [janitor] safe_auto_quarantine=true in holon.toml",
    arg("--repo", dest="repo", default=None, help="limit scan/apply to one repo slug or namespace"),
    arg("--max-blob-mb", dest="max_blob_mb", type=float, default=5.0, help="blob size threshold in MB"),
    arg("--batch-id", dest="batch_id", default=None, help="explicit batch ID for rollback"),
    arg("--apply", dest="apply_changes", action="store_true", help="execute reversible quarantine moves"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_janitor_safe_apply(args, k):
    home = Path(k.home.root)
    plan = janitor.scan_workspace(home, max_git_blob_mb=args.max_blob_mb, repo_filter=args.repo)
    cands = janitor.safe_auto_quarantine_candidates(home, plan)
    if not args.apply_changes:
        data = {
            "dry_run": True,
            "safe_auto_quarantine_enabled": _safe_auto_enabled(home),
            "candidate_count": len(cands),
            "candidates": [f.to_dict() for f in cands],
        }
        lines = [
            f"DRY-RUN: {len(cands)} safe-tier candidate(s) "
            f"(pass --apply with [janitor] safe_auto_quarantine=true to quarantine)",
        ]
        return _emit(args, data, args.fmt, lines)
    if not _safe_auto_enabled(home):
        data = {
            "dry_run": False,
            "refused": True,
            "reason": "[janitor] safe_auto_quarantine is not true in holon.toml",
            "candidate_count": len(cands),
        }
        lines = [
            "REFUSED: set `safe_auto_quarantine = true` under [janitor] in holon.toml to opt in",
        ]
        return _emit(args, data, args.fmt, lines)
    res = janitor.quarantine_safe_tier(home, plan, batch_id=args.batch_id)
    res["dry_run"] = False
    lines = [
        f"safe-tier applied batch={res['batch_id']} moved={res['moved_count']} "
        f"candidates={res['candidate_count']}",
    ]
    return _emit(args, res, args.fmt, lines)


def _safe_auto_enabled(home: Path) -> bool:
    cfg, _errs = load_control_config(home / "holon.toml")
    return bool(cfg.get("janitor", {}).get("safe_auto_quarantine"))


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


def _actor_altitude(args) -> str:
    explicit = getattr(args, "altitude", None)
    if explicit:
        return str(explicit).strip().lower()
    p = getattr(args, "principal", None)
    if p is not None and getattr(p, "kind", "") == "chair":
        return "chair"
    return "emp"


@command(
    "janitor tidy",
    "employee",
    "role-scoped reversible cleanup inside owned process or repo (dry-run unless --apply)",
    arg("--repo", dest="repo", required=True, help="repo slug or namespace"),
    arg("--path", dest="scope_path", default=None, help="relative subpath (emp: processes/<id>)"),
    arg("--altitude", dest="altitude", choices=("emp", "hod", "ceo", "chair"), default=None, help="actor altitude"),
    arg("--max-blob-mb", dest="max_blob_mb", type=float, default=5.0, help="blob size threshold in MB"),
    arg("--batch-id", dest="batch_id", default=None, help="explicit batch ID for rollback"),
    arg("--apply", dest="apply_changes", action="store_true", help="execute reversible quarantine moves"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_janitor_tidy(args, k):
    alt = _actor_altitude(args)
    if getattr(args, "principal", None) and getattr(args.principal, "kind", "") == "employee" and alt in ("chair", "ceo"):
        raise PermissionError("employees cannot escalate janitor tidy altitude to chair/ceo")
    res = janitor.tidy_scoped(
        Path(k.home.root),
        repo=args.repo,
        actor_altitude=alt,
        scope_path=args.scope_path,
        max_git_blob_mb=args.max_blob_mb,
        apply_changes=args.apply_changes,
        batch_id=args.batch_id,
    )
    tag = "DRY-RUN" if res.get("dry_run") else f"applied batch={res.get('batch_id')}"
    count = res.get("summary", {}).get("auto_movable", res.get("moved_count", 0))
    return _emit(args, res, args.fmt, [f"tidy {tag} repo={args.repo} scope={res.get('scope_path')} count={count}"])


@command(
    "janitor categorize",
    "employee",
    "group oversized flat markdown dir into YYYY-MM/ or topic buckets (dry-run unless --apply)",
    arg("--repo", dest="repo", required=True, help="repo slug or namespace"),
    arg("--dir", dest="target_dir", required=True, help="repo-relative directory to categorize"),
    arg("--max-flat-files", dest="max_flat_files", type=int, default=12, help="flat-file threshold"),
    arg("--batch-id", dest="batch_id", default=None, help="explicit batch ID for rollback"),
    arg("--apply", dest="apply_changes", action="store_true", help="execute reversible moves and update INDEX.md"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_janitor_categorize(args, k):
    res = janitor.categorize_dir(
        Path(k.home.root),
        repo=args.repo,
        target_dir=args.target_dir,
        max_flat_files=args.max_flat_files,
        apply_changes=args.apply_changes,
        batch_id=args.batch_id,
    )
    lines = [
        f"categorize status={res['status']} repo={res['repo']} dir={res['target_dir']} "
        f"flat={res['flat_count']}/{res['max_flat_files']} dry_run={res['dry_run']}",
    ]
    return _emit(args, res, args.fmt, lines)


@command(
    "janitor register-dir",
    "employee",
    "register a directory in repo layout.toml with scope & anti-redundancy enforcement",
    arg("--repo", dest="repo", required=True, help="repo slug or namespace"),
    arg("--path", dest="path", required=True, help="repo-relative directory path"),
    arg("--purpose", dest="purpose", required=True, help="non-empty purpose description"),
    arg("--doc-class", dest="doc_class", default="structure", help="typology or operational class"),
    arg("--owner-role", dest="owner_role", default="emp", choices=("emp", "hod", "ceo", "chair"), help="owner role"),
    arg("--altitude", dest="altitude", choices=("emp", "hod", "ceo", "chair"), default=None, help="actor altitude"),
    arg("--scope", dest="actor_scope", default=None, help="owned process scope for emp"),
    arg("--linked-objective", dest="linked_objective", default="", help="optional OB-* ID"),
    arg("--linked-process", dest="linked_process", default="", help="optional P-* ID"),
    arg("--max-flat-files", dest="max_flat_files", type=int, default=12, help="flat-file budget"),
    arg("--max-chars", dest="max_chars", type=int, default=16000, help="doc char budget"),
    arg("--ttl-days", dest="ttl_days", type=int, default=14, help="ephemeral TTL in days"),
    arg("--retention", dest="retention", default="active", choices=("active", "ephemeral", "evidence", "archive", "runtime"), help="retention mode"),
    arg("--override-reason", dest="override_reason", default="", help="explicit reason to bypass synonym check"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_janitor_register_dir(args, k):
    alt = _actor_altitude(args)
    if getattr(args, "principal", None) and getattr(args.principal, "kind", "") == "employee" and alt in ("chair", "ceo"):
        raise PermissionError("employees cannot escalate register-dir altitude to chair/ceo")
    _ns, repo_root = janitor._resolve_repo_for_actor(Path(k.home.root), args.repo)
    entry = LayoutDirEntry(
        path=args.path,
        purpose=args.purpose,
        owner_role=args.owner_role,
        doc_class=args.doc_class,
        linked_objective=args.linked_objective,
        linked_process=args.linked_process,
        max_flat_files=args.max_flat_files,
        max_chars=args.max_chars,
        ttl_days=args.ttl_days,
        retention=args.retention,
        override_reason=args.override_reason,
    )
    res = register_dir(
        repo_root,
        entry,
        actor_altitude=alt,
        actor_scope=args.actor_scope,
    )
    return _emit(args, res, args.fmt, [f"{res['action']} {entry.path} in {repo_root / 'layout.toml'}"])


@command(
    "janitor docs",
    "employee",
    "delegate typology doc operations to vendored genome 2026.12.20-1",
    arg("--repo", dest="repo", required=True, help="repo slug or namespace"),
    arg("--action", dest="action", choices=("check", "compile", "archive", "budgets"), default="check", help="doc action"),
    arg("--apply", dest="apply_changes", action="store_true", help="apply archive moves (dry-run by default)"),
    arg("--dry-run", dest="dry_run", action="store_true", help="preview compile/archive without writing"),
    arg("--rollback", dest="rollback", default=None, help="archive move ID or 'last' to roll back"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
    mutates=True,
)
def cmd_janitor_docs(args, k):
    home = Path(k.home.root)
    if args.action == "check":
        res = janitor.doc_check(home, repo=args.repo)
    elif args.action == "compile":
        res = janitor.doc_compile(home, repo=args.repo, dry_run=args.dry_run)
    elif args.action == "archive":
        res = janitor.doc_archive(home, repo=args.repo, apply_changes=args.apply_changes, rollback=args.rollback)
    else:
        res = janitor.doc_budgets(home, repo=args.repo)
    return _emit(args, res, args.fmt, [f"docs action={args.action} repo={args.repo} ok={res.get('ok')}"])
