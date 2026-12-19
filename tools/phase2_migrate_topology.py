#!/usr/bin/env python3
"""Dry-run-by-default migration tool for Phase 2 Hybrid Holding-Company topology.

Usage:
    python3 tools/phase2_migrate_topology.py --home ~/holon --kernel-repo .
    python3 tools/phase2_migrate_topology.py --home ~/holon --kernel-repo . --target ~/holon-v2 --apply

SAFETY GUARANTEES:
- Strictly READ-ONLY unless `--apply` is passed.
- Never modifies or deletes original `$HOLON_HOME/work.db`, `memory.db`, or `departments/`.
- Never deletes or moves files out of `--kernel-repo` (only copies into staging target).
- Preserves existing `.git/` repos inside ventures (e.g. `oss-growth`).
- Moves/flags blobs exceeding `--max-blob-mb` (default 5.0 MB) into `var/media/<slug>/`.
- Refuses to stage/copy secret-matching files into Git repos.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

KERNEL_ROOT = Path(__file__).resolve().parents[1]
if str(KERNEL_ROOT) not in sys.path:
    sys.path.insert(0, str(KERNEL_ROOT))

from holon.core.db import apply_pragmas  # noqa: E402
from holon.core.topology import (  # noqa: E402
    ABSORBED_DEPARTMENTS,
    CANONICAL_ARCHIVED,
    CANONICAL_SERVICES,
    CANONICAL_VENTURES,
    SECRET_CONTENT_RE,
    SECRET_FILENAME_RE,
    TopologyPaths,
)
from holon.planes.platform.topology_scaffold import (  # noqa: E402
    init_workspace,
    render_lifeos_plugin_manifest,
    scaffold_service,
    scaffold_venture,
)

LIFEOS_SCRIPTS: tuple[str, ...] = (
    "scripts/lifeos_act.py",
    "scripts/lifeos_capture.py",
    "scripts/lifeos_report.py",
    "scripts/lifeos_review.py",
)
LIFEOS_TOOLS: tuple[str, ...] = (
    "tools/lifeos_rules.py",
    "tools/notion_client.py",
    "tools/weekly_dimension_rollup.py",
    "tools/weekly_filing_pass.py",
    "tools/migrate_logbook_schema.py",
)
_MAX_SECRET_SCAN_BYTES = 512_000


def _is_secret_file(path: Path, rel: str) -> str | None:
    norm = rel.replace("\\", "/")
    if SECRET_FILENAME_RE.search(norm):
        return f"filename:{norm}"
    if not path.is_file():
        return None
    try:
        if path.stat().st_size > _MAX_SECRET_SCAN_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in data[:1024]:
        return None
    if SECRET_CONTENT_RE.search(data.decode("utf-8", errors="ignore")):
        return f"content:{norm}"
    return None


def _open_ro(db_path: Path) -> sqlite3.Connection:
    encoded = urllib.parse.quote(str(db_path.resolve()), safe="/")
    conn = sqlite3.connect(f"file:{encoded}?mode=ro", uri=True, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,),
    ).fetchone()
    return row is not None


def _scan_dir(src: Path, max_blob_bytes: int) -> dict:
    """Strictly read-only inventory of a directory tree."""
    if not src.is_dir():
        return {"exists": False, "files": 0, "bytes": 0, "has_git": False, "oversized": [], "secrets": []}
    files = 0
    total_bytes = 0
    oversized: list[dict] = []
    secrets: list[dict] = []
    has_git = (src / ".git").exists()
    for p in src.rglob("*"):
        if not p.is_file():
            continue
        rel = str(p.relative_to(src))
        # Skip internal .git object inspection when counting working-tree blobs
        if rel.startswith(".git/"):
            continue
        try:
            sz = p.stat().st_size
        except OSError:
            continue
        files += 1
        total_bytes += sz
        if sz > max_blob_bytes:
            oversized.append({"path": rel, "bytes": sz, "mb": round(sz / (1024 * 1024), 2)})
        sec = _is_secret_file(p, rel)
        if sec:
            secrets.append({"path": rel, "reason": sec})
    oversized.sort(key=lambda x: x["bytes"], reverse=True)
    return {
        "exists": True,
        "files": files,
        "bytes": total_bytes,
        "mb": round(total_bytes / (1024 * 1024), 2),
        "has_git": has_git,
        "oversized": oversized,
        "secrets": secrets,
    }


def _scan_work_db(work_db: Path) -> dict:
    """Read-only summary of departments, tasks, outputs, and runs inside legacy work.db."""
    if not work_db.is_file():
        return {"exists": False, "departments": {}, "total_tasks": 0, "total_runs": 0}
    conn = _open_ro(work_db)
    try:
        depts: dict[str, dict] = {}
        if _table_exists(conn, "departments"):
            dcols = {r[1] for r in conn.execute("PRAGMA table_info(departments)")}
            sel = "id, slug, name" if "slug" in dcols else "id, id AS slug, name"
            for r in conn.execute(f"SELECT {sel} FROM departments"):
                depts[r["id"]] = {"slug": r["slug"], "name": r["name"], "tasks": 0, "runs": 0}
        if _table_exists(conn, "tasks"):
            cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)")}
            dept_col = "dept_id" if "dept_id" in cols else ("dept" if "dept" in cols else None)
            if dept_col:
                for r in conn.execute(f"SELECT {dept_col} AS d, COUNT(*) AS c FROM tasks GROUP BY {dept_col}"):
                    key = r["d"] or "(none)"
                    depts.setdefault(key, {"name": key, "tasks": 0, "runs": 0})["tasks"] = r["c"]
            total_tasks = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        else:
            total_tasks = 0
        total_runs = conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] if _table_exists(conn, "runs") else 0
        return {
            "exists": True,
            "bytes": work_db.stat().st_size,
            "mb": round(work_db.stat().st_size / (1024 * 1024), 2),
            "departments": depts,
            "total_tasks": total_tasks,
            "total_runs": total_runs,
        }
    finally:
        conn.close()


def _scan_memory_db(mem_db: Path) -> dict:
    if not mem_db.is_file():
        return {"exists": False, "tables": {}}
    conn = _open_ro(mem_db)
    try:
        tables: dict[str, int] = {}
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            name = r[0]
            try:
                tables[name] = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            except sqlite3.Error:
                tables[name] = -1
        return {
            "exists": True,
            "bytes": mem_db.stat().st_size,
            "mb": round(mem_db.stat().st_size / (1024 * 1024), 2),
            "tables": tables,
        }
    finally:
        conn.close()


def _resolve_dept_key(depts: dict[str, dict], slug: str) -> list[str]:
    """Match legacy department IDs by exact id, slug, OR name."""
    hits = [
        did for did, info in depts.items()
        if did == slug or info.get("slug") == slug or info.get("name") == slug
    ]
    return sorted(set(hits))


def _export_venture_shard(work_db: Path, dst_db: Path, slug: str, dept_ids: list[str]) -> dict:
    """Export filtered rows for one venture into an isolated SQLite shard (read-only on source)."""
    if not work_db.is_file() or not dept_ids:
        return {"exported": False, "tasks": 0}
    src = _open_ro(work_db)
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    dst = sqlite3.connect(dst_db, timeout=30.0, isolation_level=None)
    apply_pragmas(dst, readonly=False)
    try:
        dst.execute("CREATE TABLE IF NOT EXISTS shard_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        dst.execute("INSERT OR REPLACE INTO shard_meta VALUES ('role', 'venture')")
        dst.execute("INSERT OR REPLACE INTO shard_meta VALUES ('scope', ?)", (slug,))
        dst.execute("INSERT OR REPLACE INTO shard_meta VALUES ('source_dept_ids', ?)", (json.dumps(dept_ids),))
        exported_tasks = 0
        if _table_exists(src, "tasks"):
            info = list(src.execute("PRAGMA table_info(tasks)"))
            cols = [r[1] for r in info]
            dept_col = "dept_id" if "dept_id" in cols else ("dept" if "dept" in cols else None)
            if dept_col:
                col_defs = ", ".join(f'"{r[1]}" {r[2] or "TEXT"}' for r in info)
                dst.execute(f"DROP TABLE IF EXISTS tasks")
                dst.execute(f"CREATE TABLE tasks ({col_defs})")
                placeholders = ",".join("?" for _ in cols)
                id_ph = ",".join("?" for _ in dept_ids)
                rows = src.execute(
                    f'SELECT * FROM tasks WHERE "{dept_col}" IN ({id_ph})',
                    tuple(dept_ids),
                ).fetchall()
                dst.executemany(
                    f"INSERT INTO tasks VALUES ({placeholders})",
                    [tuple(r) for r in rows],
                )
                exported_tasks = len(rows)
        return {"exported": True, "path": str(dst_db), "tasks": exported_tasks}
    finally:
        dst.close()
        src.close()


def _copy_tree_filtered(src: Path, dst: Path, media_dst: Path | None,
                        max_blob_bytes: int, *, preserve_git: bool = False) -> dict:
    """Copy a directory tree, routing oversized blobs to `media_dst` and skipping secret/bytecode files."""
    copied = 0
    quarantined_media: list[dict] = []
    skipped_secrets: list[dict] = []
    skipped_unreadable: list[dict] = []
    if preserve_git and (src / ".git").exists() and not (dst / ".git").exists():
        shutil.copytree(src / ".git", dst / ".git", symlinks=True)
    for p in src.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(src)
        rel_str = str(rel)
        if rel_str.startswith(".git/"):
            continue
        if "__pycache__" in rel.parts or p.suffix in (".pyc", ".pyo"):
            continue
        sec = _is_secret_file(p, rel_str)
        if sec:
            skipped_secrets.append({"path": rel_str, "reason": sec})
            continue
        try:
            sz = p.stat().st_size
        except OSError as exc:
            skipped_unreadable.append({"path": rel_str, "error": str(exc)})
            continue
        if sz > max_blob_bytes and media_dst is not None:
            target = media_dst / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                try:
                    shutil.copy2(p, target)
                except OSError as exc:
                    skipped_unreadable.append({"path": rel_str, "error": str(exc)})
                    continue
            quarantined_media.append({"path": rel_str, "bytes": sz, "moved_to": str(target)})
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            try:
                shutil.copy2(p, target)
            except OSError as exc:
                skipped_unreadable.append({"path": rel_str, "error": str(exc)})
                continue
            copied += 1
    return {
        "copied": copied,
        "quarantined_media": quarantined_media,
        "skipped_secrets": skipped_secrets,
        "skipped_unreadable": skipped_unreadable,
    }


def _resolve_legacy_db(home: Path, rel_canonical: str, rel_fallback: str) -> Path:
    cand = home / rel_canonical
    if cand.is_file():
        return cand
    return home / rel_fallback


def _build_plan(home: Path, kernel_repo: Path, max_blob_mb: float) -> dict:
    max_blob_bytes = int(max_blob_mb * 1024 * 1024)
    depts_dir = home / "departments"
    work_db = _resolve_legacy_db(home, "execution/runtime/work.db", "work.db")
    mem_db = _resolve_legacy_db(home, "capabilities/memory/memory.db", "memory.db")
    work_summary = _scan_work_db(work_db)
    mem_summary = _scan_memory_db(mem_db)
    db_depts = work_summary.get("departments", {})

    ventures: dict[str, dict] = {}
    for slug in CANONICAL_VENTURES:
        inv = _scan_dir(depts_dir / slug, max_blob_bytes)
        dids = _resolve_dept_key(db_depts, slug)
        inv["db_dept_ids"] = dids
        inv["db_tasks"] = sum(db_depts[d]["tasks"] for d in dids)
        ventures[slug] = inv

    services: dict[str, dict] = {}
    for slug in CANONICAL_SERVICES:
        inv = _scan_dir(depts_dir / slug, max_blob_bytes)
        dids = _resolve_dept_key(db_depts, slug)
        inv["db_dept_ids"] = dids
        inv["db_tasks"] = sum(db_depts[d]["tasks"] for d in dids)
        services[slug] = inv

    lifeos_files: list[str] = []
    for rel in (*LIFEOS_SCRIPTS, *LIFEOS_TOOLS):
        if (kernel_repo / rel).is_file():
            lifeos_files.append(rel)
    lifeos_dept = _scan_dir(depts_dir / "lifeos-ops", max_blob_bytes)
    lifeos_plugin = _scan_dir(home / "plugins" / "lifeos", max_blob_bytes)
    lifeos_kernel_plugin = _scan_dir(kernel_repo / "plugins" / "lifeos", max_blob_bytes)

    absorbed: dict[str, dict] = {}
    for dept_slug, plane_mod in ABSORBED_DEPARTMENTS.items():
        dids = _resolve_dept_key(db_depts, dept_slug)
        absorbed[dept_slug] = {
            "target_plane": plane_mod,
            "disposition": f"absorbed -> {plane_mod}",
            "fs": _scan_dir(depts_dir / dept_slug, max_blob_bytes),
            "db_dept_ids": dids,
            "db_tasks": sum(db_depts[d]["tasks"] for d in dids),
        }

    archived: dict[str, dict] = {}
    for slug in CANONICAL_ARCHIVED:
        dids = _resolve_dept_key(db_depts, slug)
        archived[slug] = {
            "fs": _scan_dir(depts_dir / slug, max_blob_bytes),
            "db_dept_ids": dids,
            "db_tasks": sum(db_depts[d]["tasks"] for d in dids),
        }

    gp_inv = _scan_dir(kernel_repo / "goal-pipeline", max_blob_bytes)
    bp_exists = (kernel_repo / "genome" / "blueprints" / "goal-pipeline.toml").is_file()

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_home": str(home),
        "kernel_repo": str(kernel_repo),
        "max_blob_mb": max_blob_mb,
        "ventures": ventures,
        "services": services,
        "lifeos": {
            "dept_lifeos_ops": lifeos_dept,
            "home_plugin": lifeos_plugin,
            "kernel_plugin": lifeos_kernel_plugin,
            "kernel_files": lifeos_files,
            "total_consolidated_files": (
                len(lifeos_files)
                + lifeos_dept["files"]
                + lifeos_plugin["files"]
                + lifeos_kernel_plugin["files"]
            ),
        },
        "absorbed": absorbed,
        "archived": archived,
        "goal_pipeline": {
            **gp_inv,
            "blueprint_exists": bp_exists,
        },
        "legacy_dbs": {
            "work_db": work_summary,
            "memory_db": mem_summary,
        },
    }


def run_migration(home: Path, kernel_repo: Path, *, target: Path | None = None,
                  max_blob_mb: float = 5.0, apply: bool = False) -> dict:
    """Plan (and optionally apply) the Phase 2 multi-repo topology migration."""
    home = home.resolve()
    kernel_repo = kernel_repo.resolve()
    target_root = (target or home).resolve()
    max_blob_bytes = int(max_blob_mb * 1024 * 1024)
    plan = _build_plan(home, kernel_repo, max_blob_mb)
    plan["target_home"] = str(target_root)
    plan["mode"] = "apply" if apply else "dry_run"

    if not apply:
        return plan

    init_workspace(target_root, init_git=True)
    paths = TopologyPaths(target_root)
    # Write v2 staged holon.toml defaults (opt-in active control plane & contract_scoped).
    staged_toml = target_root / "holon.toml"
    if not staged_toml.exists():
        staged_toml.write_text(
            '[autonomy]\n'
            'mode = "contract_scoped"\n\n'
            '[control_plane]\n'
            'enabled = true\n'
            'enqueue_evolution = true\n\n'
            '[graph]\n'
            'validate_objective_links = true\n'
            'strict_objective_binding = false\n\n'
            '[immune]\n'
            'base_cooldown_h = 6.0\n'
            'max_cooldown_h = 168.0\n'
            'operational_min_pct = 60\n'
            'immune_max_pct = 25\n'
            'evolution_min_pct = 15\n\n'
            '[evolution]\n'
            'emp_ops_n = 5\n'
            'emp_fail_streak = 2\n'
            'emp_cooldown_m = 15\n'
            'hod_emp_evolutions_n = 5\n'
            'hod_ops_n = 25\n'
            'hod_cooldown_h = 6\n'
            'ceo_hod_audits_n = 6\n'
            'ceo_ops_n = 100\n'
            'ceo_cooldown_h = 24\n'
            'staleness_days = 7\n\n'
            '[janitor]\n'
            'enabled = true\n'
            'max_git_blob_mb = 5.0\n'
            'quarantine_retention_days = 30\n'
            'auto_apply = false\n\n'
            '[board]\n'
            'budget_chars = 24000\n'
            'freshness_days = 7\n'
            'default_cadence = "weekly"\n',
            encoding="utf-8",
        )
    depts_dir = home / "departments"
    work_db = _resolve_legacy_db(home, "execution/runtime/work.db", "work.db")
    applied: dict = {
        "ventures": {},
        "services": {},
        "lifeos": {},
        "goal_pipeline": {},
        "archived": {},
        "shards": {},
    }

    # 1. Ventures
    for slug in CANONICAL_VENTURES:
        subs = ("opportunity-recon",) if slug in ("career-pipeline", "freelance-agency") else ()
        vrepo = scaffold_venture(target_root, slug, subscribed_services=subs, init_git=False)
        src = depts_dir / slug
        res = {"copied": 0, "quarantined_media": [], "skipped_secrets": [], "preserved_git": False}
        if src.is_dir():
            has_git = (src / ".git").exists()
            res = _copy_tree_filtered(
                src, vrepo, paths.media(slug), max_blob_bytes, preserve_git=has_git,
            )
            res["preserved_git"] = has_git
        if not (vrepo / ".git").exists():
            subprocess.run(["git", "init", "-q"], cwd=vrepo, check=True, capture_output=True)
        applied["ventures"][slug] = res
        dids = plan["ventures"][slug]["db_dept_ids"]
        applied["shards"][slug] = _export_venture_shard(work_db, paths.venture_db(slug), slug, dids)

    # 2. Services
    for slug in CANONICAL_SERVICES:
        srepo = scaffold_service(target_root, slug, init_git=True)
        src = depts_dir / slug
        res = {"copied": 0, "quarantined_media": [], "skipped_secrets": []}
        if src.is_dir():
            res = _copy_tree_filtered(src, srepo, paths.media(slug), max_blob_bytes)
        applied["services"][slug] = res

    # 3. Unified lifeos plugin staging bundle (copy only — never removes from kernel repo!)
    lifeos_dir = paths.plugin("lifeos")
    lifeos_dir.mkdir(parents=True, exist_ok=True)
    (lifeos_dir / "holon.plugin.toml").write_text(render_lifeos_plugin_manifest())
    copied_lifeos = 0
    skipped_lifeos_secrets: list[dict] = []
    for rel in (*LIFEOS_SCRIPTS, *LIFEOS_TOOLS):
        src_f = kernel_repo / rel
        if not src_f.is_file():
            continue
        sec = _is_secret_file(src_f, rel)
        if sec:
            skipped_lifeos_secrets.append({"path": rel, "reason": sec})
            continue
        dst_f = lifeos_dir / rel
        dst_f.parent.mkdir(parents=True, exist_ok=True)
        if not dst_f.exists():
            shutil.copy2(src_f, dst_f)
            copied_lifeos += 1
    for extra_src, label in (
        (depts_dir / "lifeos-ops", "legacy_dept"),
        (home / "plugins" / "lifeos", "home_plugin"),
        (kernel_repo / "plugins" / "lifeos", "kernel_plugin"),
    ):
        if extra_src.is_dir():
            r = _copy_tree_filtered(extra_src, lifeos_dir / label, paths.media("lifeos"), max_blob_bytes)
            copied_lifeos += r["copied"]
            skipped_lifeos_secrets.extend(r["skipped_secrets"])
    if not (lifeos_dir / ".git").exists():
        subprocess.run(["git", "init", "-q"], cwd=lifeos_dir, check=True, capture_output=True)
    applied["lifeos"] = {
        "bundle_dir": str(lifeos_dir),
        "copied": copied_lifeos,
        "skipped_secrets": skipped_lifeos_secrets,
    }

    # 4. goal-pipeline staging copy
    gp_src = kernel_repo / "goal-pipeline"
    if gp_src.is_dir():
        applied["goal_pipeline"] = _copy_tree_filtered(gp_src, paths.goal_pipeline, None, max_blob_bytes)
    bp_src = kernel_repo / "genome" / "blueprints" / "goal-pipeline.toml"
    if bp_src.is_file():
        bp_dst = paths.holding / "blueprints" / "goal-pipeline.toml"
        bp_dst.parent.mkdir(parents=True, exist_ok=True)
        if not bp_dst.exists():
            shutil.copy2(bp_src, bp_dst)

    # 5. Archive manifest (copy if fs dir exists; record DB counts)
    for slug in CANONICAL_ARCHIVED:
        src = depts_dir / slug
        dst = paths.archived(slug)
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
            applied["archived"][slug] = _copy_tree_filtered(src, dst, paths.media(slug), max_blob_bytes)
        else:
            applied["archived"][slug] = {"copied": 0, "db_tasks": plan["archived"][slug]["db_tasks"]}

    plan["applied"] = applied
    manifest_path = paths.holding / "board" / "packs" / "phase2_migration_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(plan, indent=2) + "\n")
    plan["manifest_path"] = str(manifest_path)
    return plan


def _format_summary(plan: dict) -> str:
    lines = [
        f"phase2_migrate_topology ({plan['mode']})",
        f"  source_home: {plan['source_home']}",
        f"  target_home: {plan['target_home']}",
        f"  kernel_repo: {plan['kernel_repo']}",
        f"  max_blob_mb: {plan['max_blob_mb']}",
        "",
        "VENTURES:",
    ]
    for slug, info in plan["ventures"].items():
        if not info["exists"] and info["db_tasks"] == 0:
            lines.append(f"  - {slug}: absent (db_tasks=0)")
            continue
        lines.append(
            f"  - {slug}: files={info['files']} size={info['mb']}MB "
            f"git={info['has_git']} oversized={len(info['oversized'])} "
            f"secrets={len(info['secrets'])} db_tasks={info['db_tasks']}"
        )
        for ov in info["oversized"][:5]:
            lines.append(f"      [media>{plan['max_blob_mb']}MB] {ov['path']} ({ov['mb']} MB)")
        if len(info["oversized"]) > 5:
            lines.append(f"      ... +{len(info['oversized']) - 5} more oversized files")
    lines.append("\nSERVICES:")
    for slug, info in plan["services"].items():
        lines.append(
            f"  - {slug}: exists={info['exists']} files={info['files']} "
            f"size={info['mb']}MB db_tasks={info['db_tasks']}"
        )
    lo = plan["lifeos"]
    lines.append("\nLIFEOS UNIFIED PLUGIN:")
    lines.append(
        f"  - consolidated_files={lo['total_consolidated_files']} "
        f"(kernel_scripts_tools={len(lo['kernel_files'])}, "
        f"lifeos_ops_dept={lo['dept_lifeos_ops']['files']}, "
        f"home_plugin={lo['home_plugin']['files']}, "
        f"kernel_plugin={lo['kernel_plugin']['files']})"
    )
    lines.append("\nABSORBED -> NATIVE PLANES:")
    for slug, info in plan["absorbed"].items():
        lines.append(
            f"  - {slug}: {info['disposition']} "
            f"(fs_files={info['fs']['files']}, db_tasks={info['db_tasks']})"
        )
    lines.append("\nARCHIVED:")
    for slug, info in plan["archived"].items():
        lines.append(f"  - {slug}: fs_files={info['fs']['files']}, db_tasks={info['db_tasks']}")
    gp = plan["goal_pipeline"]
    lines.append(
        f"\nGOAL-PIPELINE: files={gp['files']} size={gp['mb']}MB blueprint={gp['blueprint_exists']}"
    )
    wdb = plan["legacy_dbs"]["work_db"]
    mdb = plan["legacy_dbs"]["memory_db"]
    lines.append(
        f"LEGACY DBS: work.db={wdb.get('mb', 0)}MB (tasks={wdb.get('total_tasks', 0)}, "
        f"runs={wdb.get('total_runs', 0)}), memory.db={mdb.get('mb', 0)}MB"
    )
    if "manifest_path" in plan:
        lines.append(f"\nmanifest written: {plan['manifest_path']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 2 multi-repo topology migration (dry-run by default).")
    parser.add_argument("--home", required=True, help="source legacy $HOLON_HOME")
    parser.add_argument("--kernel-repo", default=str(KERNEL_ROOT), help="path to holon kernel repo")
    parser.add_argument("--target", default=None, help="optional staging target root (defaults to --home)")
    parser.add_argument("--max-blob-mb", type=float, default=5.0, help="media quarantine threshold in MB")
    parser.add_argument("--apply", action="store_true", help="execute copy/staging migration (default is dry-run)")
    parser.add_argument("--json", action="store_true", help="output JSON instead of text summary")
    args = parser.parse_args(argv)

    plan = run_migration(
        Path(args.home).expanduser(),
        Path(args.kernel_repo).expanduser(),
        target=Path(args.target).expanduser() if args.target else None,
        max_blob_mb=args.max_blob_mb,
        apply=args.apply,
    )
    if args.json:
        print(json.dumps(plan, indent=2))
    else:
        print(_format_summary(plan))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
