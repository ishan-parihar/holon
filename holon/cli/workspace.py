"""`holon workspace` commands for the multi-repo Hybrid Holding-Company topology.

Every command delegates to `holon.planes.platform.{topology_scaffold,git_sync}` so
CLI stays a thin L4 shell with proper actor classes.
"""

from __future__ import annotations

import json

from holon.cli._core import _out, arg, command


@command("workspace init", "chair",
         "initialize the multi-repo Hybrid Holding-Company skeleton under $HOLON_HOME",
         arg("--name", default="holon-holding", help="holding organization name"),
         arg("--no-git", action="store_true", help="skip git init inside holding/"))
def cmd_workspace_init(args, k):
    from holon.planes.platform import topology_scaffold
    res = topology_scaffold.init_workspace(k.home.root, org_name=args.name, init_git=not args.no_git)
    _out(args, res, f"initialized workspace at {res['home']} (mode={res['mode']})")


@command("workspace status", "any",
         "show workspace layout mode, repos, and sharded SQLite DBs (read-only)",
         mutates=False)
def cmd_workspace_status(args, k):
    from holon.planes.platform import topology_scaffold
    res = topology_scaffold.workspace_status(k.home.root)
    lines = [
        f"home: {res['home']}",
        f"mode: {res['mode']}",
        f"repos: {res['repo_count']}",
        f"shards: {res['shard_count']}",
    ]
    for ns, p in res["repos"].items():
        lines.append(f"  {ns}: {p}")
    _out(args, res, "\n".join(lines))


@command("workspace new-venture", "chair",
         "scaffold a new isolated venture repo under $HOLON_HOME/ventures/<slug>/",
         arg("slug", help="venture slug (lowercase [a-z0-9-]+)"),
         arg("--subscribe", action="append", default=[],
             help="shared service slug to subscribe to (repeatable)"),
         arg("--no-git", action="store_true", help="skip git init"))
def cmd_workspace_new_venture(args, k):
    from holon.planes.platform import topology_scaffold
    repo = topology_scaffold.scaffold_venture(
        k.home.root,
        args.slug,
        subscribed_services=args.subscribe,
        init_git=not args.no_git,
    )
    res = {"venture": args.slug, "path": str(repo), "subscribed_services": args.subscribe}
    _out(args, res, f"scaffolded venture {args.slug} at {repo}")


@command("workspace new-service", "chair",
         "scaffold a new shared service repo under $HOLON_HOME/services/<slug>/",
         arg("slug", help="service slug (lowercase [a-z0-9-]+)"),
         arg("--no-git", action="store_true", help="skip git init"))
def cmd_workspace_new_service(args, k):
    from holon.planes.platform import topology_scaffold
    repo = topology_scaffold.scaffold_service(
        k.home.root,
        args.slug,
        init_git=not args.no_git,
    )
    res = {"service": args.slug, "path": str(repo)}
    _out(args, res, f"scaffolded service {args.slug} at {repo}")


@command("workspace sync", "chair",
         "inspect or commit clean changes across all multi-repo workspace repos",
         arg("--apply", action="store_true", help="commit staged changes (default is dry-run)"),
         arg("--push", action="store_true", help="push after commit (requires --apply)"),
         arg("--max-blob-mb", type=float, default=5.0,
             help="refuse to commit blobs larger than this size in MB"),
         arg("--message", default="chore: workspace sync", help="commit message"),
         arg("--force", action="store_true", help="run even when layout_mode is legacy_single"))
def cmd_workspace_sync(args, k):
    from holon.planes.platform import git_sync
    res = git_sync.sync_all(
        k.home.root,
        message=args.message,
        max_git_blob_mb=args.max_blob_mb,
        dry_run=not args.apply,
        push=args.push and args.apply,
        force=args.force,
    )
    _out(args, res, json.dumps(res, indent=2))


@command("workspace backup", "chair",
         "checkpoint sharded SQLite DBs under var/db/ into var/backups/<stamp>/",
         arg("--apply", action="store_true", help="write backup snapshot (default is dry-run)"),
         arg("--keep", type=int, default=7, help="number of backup snapshots to retain"),
         arg("--min-free-pct", type=float, default=10.0,
             help="refuse backup if free disk percent is below this threshold"),
         arg("--force", action="store_true", help="run even when layout_mode is legacy_single"))
def cmd_workspace_backup(args, k):
    from holon.planes.platform import git_sync
    res = git_sync.checkpoint_shards(
        k.home.root,
        keep=args.keep,
        min_free_pct=args.min_free_pct,
        dry_run=not args.apply,
        force=args.force,
    )
    _out(args, res, json.dumps(res, indent=2))
