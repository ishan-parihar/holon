#!/usr/bin/env python3
"""Phase 12A Idempotent `~/holon-v2` Durable Parity Builder.

Dry-run by default; pass `--apply` to execute. Strictly read-only on `--v1-home`:
  - Opens v1 SQLite databases exclusively via `file:<path>?mode=ro` URI.
  - Uses SQLite online backup API for `memory.db`, `ad/index.db`, and `jcode` state DBs.
  - Never prints, copies, or touches secrets (`.env`, `*.key`, `web_auth.json`, `telegram*`, etc.).
  - Never modifies or deletes anything inside `--v1-home`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from holon.core.db import BUSY_TIMEOUT_MS, apply_pragmas, connect, migrate
from holon.core.secrets import CANONICAL_GITIGNORE_SECURITY_BLOCK, is_sensitive_path, upsert_gitignore_security_block
from holon.core.topology import TopologyPaths
from holon.planes.platform import layout_manifest

# Fake plane departments retired into holding/archive (never carried into live shards).
RETIRED_PLANE_SLUGS: frozenset[str] = frozenset({"ops", "platform-ops", "tools", "pioneer"})

# Real business recurring schedules to carry over (Wave 1 enabled; Waves 2-4 paused/gated).
WAVE1_ENABLED_SCHEDULES: frozenset[str] = frozenset({
    "sch_01M6NG94DXYPVEKHDEGR44ZPM9",  # career-pipeline: daily-apply-digest
    "sch_01M76WZDPJH8B8HHX56QVMS6XP",  # career-pipeline: Reddit job-lead scan
    "sch_01M8D7J79E0VWAT3VDB12GJCH4",  # career-pipeline: Digest dependency preflight
})
WAVE2_4_PAUSED_SCHEDULES: frozenset[str] = frozenset({
    "sch_01M9QNS76KYEF9RMRSBQ7RZZZP",  # community-loo: weekly timer liveness
    "sch_01M9SPSBBM05NATGDEWM3JYY27",  # community-loo: weekly refusal-ledger check
    "sch_01M779SGZH1JHEYDSDMB6HEXMZ",  # oss-growth: credibility-funnel-triage
})
KEEP_SCHEDULES: frozenset[str] = WAVE1_ENABLED_SCHEDULES | WAVE2_4_PAUSED_SCHEDULES

# Durable capability directories to copy (excluding telegram & .corrupt/.bak clutter).
DURABLE_CAPABILITIES: tuple[str, ...] = (
    "identity", "crm", "strategy", "campaigns", "outreach-ops", "estate-integrity",
    "infra", "studio", "research-kb", "lead-kb", "offer-desk", "lead-score",
    "publishing", "lead-scan", "outreach-mail", "decision-log", "kb",
)

# Relative capability symlinks to wire inside v2 ventures/services.
DEPT_CAP_SYMLINKS: dict[str, tuple[str, ...]] = {
    "ventures/career-pipeline": ("identity", "campaigns", "strategy", "crm", "offer-desk", "outreach-mail", "lead-kb", "lead-scan", "lead-score"),
    "ventures/freelance-agency": ("crm", "outreach-ops", "outreach-mail", "lead-kb", "lead-scan", "lead-score", "offer-desk"),
    "ventures/design-aesthetics": ("studio", "research-kb"),
    "ventures/oss-growth": ("campaigns", "publishing", "research-kb"),
    "ventures/community-loo": ("campaigns", "publishing"),
    "services/opportunity-recon": ("lead-kb", "lead-scan", "lead-score", "research-kb"),
    "ventures/trading-ops": ("decision-log", "infra"),
}

# Essential non-secret v1 holon.toml sections merged onto v2 defaults.
V1_TOML_MERGE_SECTIONS: tuple[str, ...] = (
    "web", "classifier", "isolation", "notify", "budget", "dept", "chair",
    "admit", "anti_entropy", "governance", "cadence", "scope", "capability",
    "healing", "context", "efficiency", "memory", "planner", "retention",
)

SKIP_NAME_SUBSTRINGS: tuple[str, ...] = (".corrupt-", ".pre-v14swap-", ".retired")
SKIP_SUFFIXES: frozenset[str] = frozenset({".bak", ".tmp", ".swp", ".swo", ".pyc", ".pyo", ".lock"})
SKIP_DIR_NAMES: frozenset[str] = frozenset({"__pycache__", ".git", "scratch", "logs", "active_pids", "streaming_pids", "cache"})

# Legacy driver configs dropped in v2.
DROP_DRIVERS: frozenset[str] = frozenset({
    "deepseek-harness.toml", "deepseek-harness.toml.retired-20261210",
    "hermes.toml.retired", "operant.toml",
})


def _should_skip_file(rel_posix: str, path: Path) -> bool:
    if any(p in SKIP_DIR_NAMES for p in Path(rel_posix).parts[:-1]):
        return True
    name = path.name
    if name in SKIP_DIR_NAMES:
        return True
    if any(s in name for s in SKIP_NAME_SUBSTRINGS):
        return True
    if path.suffix.lower() in SKIP_SUFFIXES or name.endswith((".bak", ".tmp")) or ".bak-" in name or ".tmp-" in name:
        return True
    hit, _ = is_sensitive_path(rel_posix)
    if hit:
        return True
    return False


def _copy_tree_clean(src: Path, dst: Path, *, apply: bool) -> dict[str, int]:
    """Copy durable non-secret, non-bak/tmp files idempotently from `src` to `dst`."""
    stats = {"copied": 0, "skipped_secret_or_junk": 0, "unchanged": 0, "errors": 0}
    if not src.is_dir():
        return stats
    for p in sorted(src.rglob("*")):
        if not p.is_file() and not p.is_symlink():
            continue
        rel = p.relative_to(src)
        rel_posix = rel.as_posix()
        if p.is_symlink():
            continue
        if _should_skip_file(rel_posix, p):
            stats["skipped_secret_or_junk"] += 1
            continue
        target = dst / rel
        try:
            src_sz = p.stat().st_size
            if target.is_file() and target.stat().st_size == src_sz and int(target.stat().st_mtime) >= int(p.stat().st_mtime):
                stats["unchanged"] += 1
                continue
        except OSError:
            stats["errors"] += 1
            continue
        if apply:
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, target)
            except OSError:
                stats["errors"] += 1
                continue
        stats["copied"] += 1
    return stats


def _online_backup_sqlite(src_db: Path, dst_db: Path, *, apply: bool, verify_table: str | None = None) -> dict[str, Any]:
    """Online-backup a live SQLite DB strictly read-only on source, enforcing WAL + FULL."""
    out: dict[str, Any] = {"src": str(src_db), "dst": str(dst_db), "ok": False}
    if not src_db.is_file():
        out["reason"] = "missing_source"
        return out
    src_conn = sqlite3.connect(f"file:{src_db.resolve()}?mode=ro", uri=True, timeout=BUSY_TIMEOUT_MS / 1000)
    try:
        if verify_table:
            out["src_rows"] = int(src_conn.execute(f'SELECT count(*) FROM "{verify_table}"').fetchone()[0])
        if not apply:
            out["ok"] = True
            out["mode"] = "dry_run"
            return out
        dst_db.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst_db.with_name(f".{dst_db.name}.tmp.{os.getpid()}")
        if tmp.exists():
            tmp.unlink()
        dst_conn = sqlite3.connect(str(tmp), timeout=BUSY_TIMEOUT_MS / 1000)
        try:
            src_conn.backup(dst_conn)
            dst_conn.execute("PRAGMA journal_mode=WAL")
            dst_conn.execute("PRAGMA synchronous=FULL")
            dst_conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            qc = str(dst_conn.execute("PRAGMA quick_check").fetchone()[0]).lower()
            out["quick_check"] = qc
            if verify_table:
                out["dst_rows"] = int(dst_conn.execute(f'SELECT count(*) FROM "{verify_table}"').fetchone()[0])
            dst_conn.close()
        except Exception:
            dst_conn.close()
            if tmp.exists():
                tmp.unlink()
            raise
        # Remove stale WAL/SHM beside destination before atomic replace.
        for side in ("-wal", "-shm"):
            sp = Path(str(dst_db) + side)
            if sp.exists():
                sp.unlink()
        os.replace(tmp, dst_db)
        # Re-verify pragmas on final destination.
        vc = sqlite3.connect(str(dst_db), timeout=BUSY_TIMEOUT_MS / 1000)
        try:
            vc.execute("PRAGMA journal_mode=WAL")
            vc.execute("PRAGMA synchronous=FULL")
            vc.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            out["journal_mode"] = str(vc.execute("PRAGMA journal_mode").fetchone()[0]).lower()
            out["synchronous"] = int(vc.execute("PRAGMA synchronous").fetchone()[0])
            out["quick_check"] = str(vc.execute("PRAGMA quick_check").fetchone()[0]).lower()
        finally:
            vc.close()
        out["ok"] = out["quick_check"] == "ok" and out["journal_mode"] == "wal" and out["synchronous"] == 2
        if verify_table and out["ok"]:
            out["ok"] = out["src_rows"] == out["dst_rows"]
        return out
    finally:
        src_conn.close()


def _normalize_authority_rows(src_conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Deduplicate `emp:<id>` vs bare `<id>` authority keys (e.g. Ava duplicate CEO key),
    keeping the STRICTEST (lowest) `max_grade` for each `(canonical_approver, task_class)`."""
    cols = [r[1] for r in src_conn.execute("PRAGMA table_info(authority)")]
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for row in src_conn.execute("SELECT * FROM authority"):
        d = dict(zip(cols, row))
        appr = str(d["approver"])
        if appr.startswith("emp_"):
            canon = f"emp:{appr}"
        else:
            canon = appr
        key = (canon, str(d["task_class"]))
        d["approver"] = canon
        if key not in merged:
            merged[key] = d
        else:
            # Strictest grade wins (lowest numeric max_grade).
            if int(d["max_grade"]) < int(merged[key]["max_grade"]):
                merged[key] = d
    return [merged[k] for k in sorted(merged)]


def _copy_rows(dst_conn: sqlite3.Connection, table: str, cols: list[str], rows: list[tuple[Any, ...]]) -> int:
    if not rows:
        return 0
    dst_cols = {r[1] for r in dst_conn.execute(f'PRAGMA table_info("{table}")')}
    keep_idx = [i for i, c in enumerate(cols) if c in dst_cols]
    keep_cols = [cols[i] for i in keep_idx]
    placeholders = ", ".join("?" for _ in keep_cols)
    col_sql = ", ".join(f'"{c}"' for c in keep_cols)
    sql = f'INSERT OR REPLACE INTO "{table}" ({col_sql}) VALUES ({placeholders})'
    payload = [tuple(r[i] for i in keep_idx) for r in rows]
    dst_conn.executemany(sql, payload)
    return len(payload)


def _export_shard(
    src_conn: sqlite3.Connection,
    dst_db: Path,
    *,
    shard_id: str,
    dept_slugs: list[str],
    include_org_tables: bool,
    apply: bool,
) -> dict[str, Any]:
    """Build one KernelPool-compatible WAL/FULL shard DB with full work.db schema."""
    depts_by_slug = {
        r[1]: r for r in src_conn.execute("SELECT id, slug FROM departments")
    }
    dept_ids = [depts_by_slug[s][0] for s in dept_slugs if s in depts_by_slug]
    ph = ", ".join("?" for _ in dept_ids)

    summary: dict[str, Any] = {
        "shard_id": shard_id,
        "dst": str(dst_db),
        "dept_slugs": dept_slugs,
        "dept_ids": dept_ids,
    }
    if not dept_ids:
        summary["tasks"] = 0
        summary["skipped"] = "no matching departments"
        return summary

    # Count preview (works identically in dry-run & apply).
    task_rows_cnt = int(src_conn.execute(f"SELECT count(*) FROM tasks WHERE dept_id IN ({ph})", dept_ids).fetchone()[0])
    emp_rows_cnt = int(src_conn.execute(f"SELECT count(*) FROM employees WHERE dept_id IN ({ph})", dept_ids).fetchone()[0])
    sf_rows_cnt = int(src_conn.execute(f"SELECT count(*) FROM shortfalls WHERE dept_id IN ({ph})", dept_ids).fetchone()[0])
    aa_rows_cnt = int(src_conn.execute(f"SELECT count(*) FROM adopted_automations WHERE dept_id IN ({ph})", dept_ids).fetchone()[0])
    if include_org_tables:
        emp_all_cnt = int(src_conn.execute(
            "SELECT count(*) FROM employees WHERE dept_id NOT IN (SELECT id FROM departments WHERE slug IN ('ops','platform-ops','tools','pioneer'))"
        ).fetchone()[0])
        auth_norm = _normalize_authority_rows(src_conn)
        aa_null_cnt = int(src_conn.execute("SELECT count(*) FROM adopted_automations WHERE dept_id IS NULL").fetchone()[0])
        summary["employees_all_active_depts"] = emp_all_cnt
        summary["authority_normalized"] = len(auth_norm)
        summary["adopted_automations_org"] = aa_null_cnt
    summary.update({
        "tasks": task_rows_cnt,
        "employees": emp_rows_cnt,
        "shortfalls": sf_rows_cnt,
        "adopted_automations": aa_rows_cnt,
    })

    if not apply:
        return summary

    dst_db.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst_db.with_name(f".{dst_db.name}.tmp.{os.getpid()}")
    if tmp.exists():
        tmp.unlink()
    dst_conn = connect(tmp, readonly=False)
    try:
        migrate(dst_conn, "work")
        dst_conn.execute(
            "CREATE TABLE IF NOT EXISTS shard_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        dst_conn.execute("PRAGMA foreign_keys = OFF")
        dst_conn.execute("BEGIN")

        # Departments
        d_cols = [r[1] for r in src_conn.execute("PRAGMA table_info(departments)")]
        if include_org_tables:
            d_rows = src_conn.execute(
                "SELECT * FROM departments WHERE slug NOT IN ('ops','platform-ops','tools','pioneer')"
            ).fetchall()
        else:
            d_rows = src_conn.execute(f"SELECT * FROM departments WHERE id IN ({ph})", dept_ids).fetchall()
        summary["departments_written"] = _copy_rows(dst_conn, "departments", d_cols, d_rows)

        # Tasks (exclude ops/platform-ops/tools/pioneer noise automatically via dept_ids filter!)
        t_cols = [r[1] for r in src_conn.execute("PRAGMA table_info(tasks)")]
        t_rows = src_conn.execute(f"SELECT * FROM tasks WHERE dept_id IN ({ph})", dept_ids).fetchall()
        summary["tasks_written"] = _copy_rows(dst_conn, "tasks", t_cols, t_rows)

        # Employees (holding carries all non-retired-plane employees; venture/service carries its own).
        e_cols = [r[1] for r in src_conn.execute("PRAGMA table_info(employees)")]
        if include_org_tables:
            e_rows = src_conn.execute(
                "SELECT * FROM employees WHERE dept_id NOT IN (SELECT id FROM departments WHERE slug IN ('ops','platform-ops','tools','pioneer'))"
            ).fetchall()
        else:
            e_rows = src_conn.execute(f"SELECT * FROM employees WHERE dept_id IN ({ph})", dept_ids).fetchall()
        summary["employees_written"] = _copy_rows(dst_conn, "employees", e_cols, e_rows)

        # Authority (normalized deduplicated rows in holding + relevant rows in venture/service shards).
        a_cols = [r[1] for r in src_conn.execute("PRAGMA table_info(authority)")]
        auth_norm = _normalize_authority_rows(src_conn)
        if include_org_tables:
            a_keep = [tuple(d.get(c) for c in a_cols) for d in auth_norm]
        else:
            emp_ids = {f"emp:{r[e_cols.index('id')]}" for r in e_rows}
            a_keep = [tuple(d.get(c) for c in a_cols) for d in auth_norm if d["approver"] == "chair" or d["approver"] in emp_ids]
        summary["authority_written"] = _copy_rows(dst_conn, "authority", a_cols, a_keep)

        # Adopted automations (marked paused_pending_wave via notes annotation / health preservation).
        aa_cols = [r[1] for r in src_conn.execute("PRAGMA table_info(adopted_automations)")]
        if include_org_tables:
            aa_rows = src_conn.execute(
                f"SELECT * FROM adopted_automations WHERE dept_id IN ({ph}) OR dept_id IS NULL", dept_ids
            ).fetchall()
        else:
            aa_rows = src_conn.execute(
                f"SELECT * FROM adopted_automations WHERE dept_id IN ({ph})", dept_ids
            ).fetchall()
        note_i = aa_cols.index("notes") if "notes" in aa_cols else -1
        aa_patched = []
        for r in aa_rows:
            lst = list(r)
            if note_i >= 0:
                prev = str(lst[note_i] or "").strip()
                if "paused_pending_wave" not in prev:
                    lst[note_i] = (prev + " | " if prev else "") + "status=paused_pending_wave"
            aa_patched.append(tuple(lst))
        summary["adopted_automations_written"] = _copy_rows(dst_conn, "adopted_automations", aa_cols, aa_patched)

        # Shortfalls
        sf_cols = [r[1] for r in src_conn.execute("PRAGMA table_info(shortfalls)")]
        sf_rows = src_conn.execute(f"SELECT * FROM shortfalls WHERE dept_id IN ({ph})", dept_ids).fetchall()
        summary["shortfalls_written"] = _copy_rows(dst_conn, "shortfalls", sf_cols, sf_rows)

        # Schedules: ONLY the 6 real business recurring schedules (Wave 1 enabled, Waves 2-4 paused).
        s_cols = [r[1] for r in src_conn.execute("PRAGMA table_info(schedules)")]
        task_id_set = {r[t_cols.index("id")] for r in t_rows}
        s_all = src_conn.execute(
            f"SELECT * FROM schedules WHERE id IN ({', '.join('?' for _ in KEEP_SCHEDULES)})",
            sorted(KEEP_SCHEDULES),
        ).fetchall()
        sid_i = s_cols.index("id")
        tid_i = s_cols.index("template_id")
        en_i = s_cols.index("enabled")
        s_keep = []
        for r in s_all:
            if r[tid_i] in task_id_set:
                lst = list(r)
                lst[en_i] = 1 if lst[sid_i] in WAVE1_ENABLED_SCHEDULES else 0
                s_keep.append(tuple(lst))
        summary["schedules_written"] = _copy_rows(dst_conn, "schedules", s_cols, s_keep)

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        meta = [
            ("shard_id", shard_id),
            ("dept_slugs", ",".join(dept_slugs)),
            ("migrated_at", now_iso),
            ("source", "phase12a_complete_v2_parity"),
        ]
        dst_conn.executemany("INSERT OR REPLACE INTO shard_meta (key, value) VALUES (?, ?)", meta)
        dst_conn.execute("COMMIT")
        dst_conn.execute("PRAGMA foreign_keys = ON")
        dst_conn.execute("PRAGMA journal_mode=WAL")
        dst_conn.execute("PRAGMA synchronous=FULL")
        dst_conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        summary["quick_check"] = str(dst_conn.execute("PRAGMA quick_check").fetchone()[0]).lower()
        summary["journal_mode"] = str(dst_conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()
        summary["synchronous"] = int(dst_conn.execute("PRAGMA synchronous").fetchone()[0])
    finally:
        dst_conn.close()

    for side in ("-wal", "-shm"):
        sp = Path(str(dst_db) + side)
        if sp.exists():
            sp.unlink()
    os.replace(tmp, dst_db)
    return summary


def _archive_retired_roles(src_conn: sqlite3.Connection, v2: Path, *, apply: bool) -> dict[str, Any]:
    out_dir = v2 / "archive" / "retired-plane-roles"
    rows = src_conn.execute(
        """
        SELECT e.id, e.name, e.title, d.slug, e.status, e.roles, e.job_description, e.skills
        FROM employees e JOIN departments d ON d.id = e.dept_id
        WHERE d.slug IN ('ops', 'platform-ops', 'tools', 'pioneer')
        ORDER BY d.slug, e.name
        """
    ).fetchall()
    payload = [
        {
            "id": r[0], "name": r[1], "title": r[2], "dept_slug": r[3],
            "status": r[4], "roles": r[5], "job_description": r[6], "skills": r[7],
        }
        for r in rows
    ]
    if apply:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "retired_employees.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        for item in payload:
            jd_path = out_dir / f"{item['dept_slug']}__{item['name'].lower().replace(' ', '-')}.md"
            jd_path.write_text(
                f"# {item['name']} — {item['title']} (`{item['dept_slug']}` retired)\n\n"
                f"- ID: `{item['id']}`\n- Status: `{item['status']}`\n\n{item['job_description'] or ''}\n",
                encoding="utf-8",
            )
    return {"count": len(payload), "dir": str(out_dir)}


def _toml_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return repr(val)
    if isinstance(val, str):
        esc = val.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return f'"{esc}"'
    if isinstance(val, list):
        return "[" + ", ".join(_toml_value(x) for x in val) + "]"
    if isinstance(val, dict):
        items = ", ".join(f"{k} = {_toml_value(v)}" for k, v in sorted(val.items()))
        return "{ " + items + " }"
    raise TypeError(f"unsupported TOML value type: {type(val)}")


def _dump_toml_table(lines: list[str], prefix: str, data: dict[str, Any]) -> None:
    scalars = {k: v for k, v in data.items() if not isinstance(v, dict) and not (isinstance(v, list) and v and all(isinstance(x, dict) for x in v))}
    aot = {k: v for k, v in data.items() if isinstance(v, list) and v and all(isinstance(x, dict) for x in v)}
    tables = {k: v for k, v in data.items() if isinstance(v, dict)}
    if scalars or (not tables and not aot):
        lines.append(f"[{prefix}]")
        for k in sorted(scalars):
            lines.append(f"{k} = {_toml_value(scalars[k])}")
        lines.append("")
    for k in sorted(aot):
        for item in aot[k]:
            lines.append(f"[[{prefix}.{k}]]")
            for ik in sorted(item):
                if not isinstance(item[ik], dict):
                    lines.append(f"{ik} = {_toml_value(item[ik])}")
            lines.append("")
            for ik in sorted(item):
                if isinstance(item[ik], dict):
                    _dump_toml_table(lines, f"{prefix}.{k}.{ik}", item[ik])
    for k in sorted(tables):
        _dump_toml_table(lines, f"{prefix}.{k}", tables[k])


def _merge_holon_toml(v1: Path, v2: Path, *, apply: bool) -> dict[str, Any]:
    v1_cfg = tomllib.loads((v1 / "holon.toml").read_text(encoding="utf-8"))
    v2_cfg = tomllib.loads((v2 / "holon.toml").read_text(encoding="utf-8")) if (v2 / "holon.toml").is_file() else {}
    merged: dict[str, Any] = {}
    # Preserve Phase 1-11 v2 sections first.
    for sec in ("autonomy", "control_plane", "graph", "immune", "evolution", "janitor", "board"):
        if sec in v2_cfg:
            merged[sec] = dict(v2_cfg[sec])
    # Merge essential non-secret v1 operational sections.
    added_sections: list[str] = []
    for sec in V1_TOML_MERGE_SECTIONS:
        if sec in v1_cfg and isinstance(v1_cfg[sec], dict):
            merged[sec] = dict(v1_cfg[sec])
            added_sections.append(sec)
    # Fail-closed web lockscreen invariant.
    merged.setdefault("web", {})
    merged["web"]["lockscreen_mode"] = "always"
    # Ensure v2 autonomy/control_plane/graph defaults stay authoritative.
    merged.setdefault("autonomy", {})["mode"] = "contract_scoped"
    merged.setdefault("control_plane", {}).update({"enabled": True, "enqueue_evolution": True})

    lines = ["# Holon v2 consolidated configuration (merged by Phase 12A parity builder).", ""]
    for sec in merged:
        _dump_toml_table(lines, sec, merged[sec])
    rendered = "\n".join(lines).rstrip() + "\n"
    # Sanity-check generated TOML parses cleanly.
    tomllib.loads(rendered)
    if apply:
        (v2 / "holon.toml").write_text(rendered, encoding="utf-8")
    return {"sections": list(merged.keys()), "merged_from_v1": added_sections, "lockscreen_mode": "always"}


def _wire_dept_symlinks(v2: Path, *, apply: bool) -> dict[str, Any]:
    created = 0
    existing = 0
    missing_cap: list[str] = []
    dangling: list[str] = []
    for rel_dept, caps in DEPT_CAP_SYMLINKS.items():
        dept_dir = v2 / rel_dept
        if not dept_dir.is_dir():
            continue
        link_parent = dept_dir / "capabilities"
        if apply:
            link_parent.mkdir(parents=True, exist_ok=True)
        for cap in caps:
            cap_dir = v2 / "capabilities" / cap
            if not cap_dir.is_dir():
                missing_cap.append(f"{rel_dept}:{cap}")
                continue
            link_path = link_parent / cap
            # Relative target: from `<group>/<slug>/capabilities/<cap>` -> `../../../capabilities/<cap>`.
            rel_target = os.path.relpath(cap_dir, link_parent)
            if link_path.is_symlink():
                if os.readlink(link_path) == rel_target and link_path.exists():
                    existing += 1
                    continue
                if apply:
                    link_path.unlink()
            elif link_path.exists():
                existing += 1
                continue
            if apply:
                os.symlink(rel_target, link_path)
            created += 1

    # Verify zero dangling symlinks across v2 ventures/services.
    if apply:
        for base in (v2 / "ventures", v2 / "services"):
            if not base.is_dir():
                continue
            for p in base.rglob("*"):
                if p.is_symlink() and not p.exists():
                    dangling.append(p.relative_to(v2).as_posix())
    return {"created": created, "existing": existing, "missing_caps": missing_cap, "dangling": dangling}


def _fix_lifeos_plugin(v1: Path, v2: Path, *, apply: bool) -> dict[str, Any]:
    pdir = v2 / "plugins" / "lifeos"
    if not pdir.is_dir():
        return {"ok": False, "reason": "plugins/lifeos missing"}
    gi = pdir / ".gitignore"
    gi_base = "var/\n*.db\n*.db-wal\n*.db-shm\n*.sqlite\n*.sqlite3\n__pycache__/\n*.pyc\n"
    if apply:
        old_gi = gi.read_text(encoding="utf-8") if gi.is_file() else gi_base
        if "var/" not in old_gi:
            old_gi = gi_base + "\n" + old_gi
        gi.write_text(upsert_gitignore_security_block(old_gi), encoding="utf-8")

        # Promote home_plugin/skills/lifeos-master into canonical plugins/lifeos/skills/lifeos-master.
        hp_skills = pdir / "home_plugin" / "skills" / "lifeos-master"
        dst_skills = pdir / "skills" / "lifeos-master"
        if hp_skills.is_dir() and not dst_skills.is_dir():
            dst_skills.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(hp_skills, dst_skills)
        elif not dst_skills.is_dir() and (v1 / "plugins" / "lifeos" / "skills" / "lifeos-master").is_dir():
            dst_skills.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(v1 / "plugins" / "lifeos" / "skills" / "lifeos-master", dst_skills)

        # Normalize holon.plugin.toml to valid kernel schema.
        manifest = (
            'id = "lifeos"\n'
            'version = "2.3.0"\n'
            'kind = "skill"\n'
            'target = "skills/lifeos-master"\n'
            'min_kernel_version = "0.1.0"\n'
            'health_cmd = "python3 skills/lifeos-master/scripts/verify_lifeos_master.py"\n\n'
            '[commands.report]\ntarget = "scripts/lifeos_report.py"\n\n'
            '[commands.capture]\ntarget = "scripts/lifeos_capture.py"\n\n'
            '[commands.review]\ntarget = "scripts/lifeos_review.py"\n\n'
            '[commands.act]\ntarget = "scripts/lifeos_act.py"\n'
        )
        (pdir / "holon.plugin.toml").write_text(manifest, encoding="utf-8")

        if not (pdir / "genome.toml").is_file():
            (pdir / "genome.toml").write_text(
                '[project]\nname = "lifeos"\nnamespace = "plugin:lifeos"\n\n'
                '[typology]\nenabled = true\n',
                encoding="utf-8",
            )
        if not (pdir / "layout.toml").is_file():
            (pdir / "layout.toml").write_text(
                layout_manifest.render_default_layout_toml(kind="plugin", slug="lifeos"),
                encoding="utf-8",
            )
        # Ensure clean .git repo inside plugins/lifeos.
        if not (pdir / ".git").exists():
            os.system(f"git -C {pdir} init -q")
    return {"ok": True, "plugin_dir": str(pdir), "gitignore_updated": True, "manifest_normalized": True}


def _apply_layout_db_exemptions(v2: Path, *, apply: bool) -> dict[str, Any]:
    targets = [
        (v2 / "ventures" / "career-pipeline", "kb/companies", "Small read-only company index DB"),
        (v2 / "ventures" / "design-aesthetics", "sub-systems/materials-kb/data", "Small read-only materials KB DB"),
    ]
    updated: list[str] = []
    for repo_dir, rel_dir, purpose in targets:
        if not repo_dir.is_dir():
            continue
        if apply:
            layout_manifest.register_dir(
                repo_dir,
                layout_manifest.LayoutDirEntry(
                    path=rel_dir,
                    purpose=purpose,
                    owner_role="hod",
                    doc_class="evidence",
                    retention="evidence",
                    allow_small_readonly_db=True,
                    max_db_mb=5.0,
                    override_reason="approved small read-only KB index (< 5 MB)",
                ),
                actor_altitude="hod",
                create_index=False,
            )
        updated.append(f"{repo_dir.name}:{rel_dir}")
    return {"updated": updated}


def _copy_config_and_org_state(v1: Path, v2: Path, kernel_repo: Path, *, apply: bool) -> dict[str, Any]:
    res: dict[str, Any] = {}
    # config/ (non-secret files + cleaned drivers/)
    cfg_dst = v2 / "config"
    if apply:
        cfg_dst.mkdir(parents=True, exist_ok=True)
        (cfg_dst / "drivers").mkdir(parents=True, exist_ok=True)
        for fn in ("operator-context.md", "skill-exports.json"):
            sf = v1 / "config" / fn
            if sf.is_file():
                shutil.copy2(sf, cfg_dst / fn)
        jcode_src = v1 / "config" / "drivers" / "jcode.toml"
        if jcode_src.is_file():
            txt = jcode_src.read_text(encoding="utf-8")
            # Point binary to host ~/.local/bin/jcode and home to var/harnesses/jcode.
            txt = txt.replace(str(v1 / "adapters" / "jcode" / "bin" / "jcode"), os.path.expanduser("~/.local/bin/jcode"))
            txt = txt.replace(str(v1 / "adapters" / "jcode" / "home"), str(v2 / "var" / "harnesses" / "jcode"))
            (cfg_dst / "drivers" / "jcode.toml").write_text(txt, encoding="utf-8")
        cc_src = v1 / "config" / "drivers" / "claude-code.toml"
        if cc_src.is_file():
            shutil.copy2(cc_src, cfg_dst / "drivers" / "claude-code.toml")
    res["config"] = "synced (dropped operant/deepseek/hermes.retired)"

    # Durable jcode state into gitignored var/harnesses/jcode/ (no bin/, scratch/, logs/).
    j_src = v1 / "adapters" / "jcode" / "home"
    j_dst = v2 / "var" / "harnesses" / "jcode"
    j_stats: dict[str, Any] = {"files": 0, "dbs": {}}
    if j_src.is_dir():
        for fn in ("config.toml", "mcp.json"):
            sf = j_src / fn
            if sf.is_file():
                if apply:
                    j_dst.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(sf, j_dst / fn)
                j_stats["files"] += 1
        for dbfn in ("session-metadata-v1.sqlite3", "model-usage-v1.sqlite3"):
            sdb = j_src / dbfn
            if sdb.is_file():
                j_stats["dbs"][dbfn] = _online_backup_sqlite(sdb, j_dst / dbfn, apply=apply)
    res["jcode_state"] = j_stats

    # ad/index.db
    ad_src = v1 / "ad" / "index.db"
    ad_dst = v2 / "ad" / "index.db"
    if ad_src.is_file():
        res["ad_index_db"] = _online_backup_sqlite(ad_src, ad_dst, apply=apply)

    # bylaws/, isolation/, tests/
    res["bylaws"] = _copy_tree_clean(v1 / "bylaws", v2 / "bylaws", apply=apply)
    res["isolation"] = _copy_tree_clean(v1 / "isolation", v2 / "isolation", apply=apply)
    res["tests"] = _copy_tree_clean(v1 / "tests", v2 / "tests", apply=apply)

    # skills/ (preserve symlinks + role dirs)
    sk_src = v1 / "skills"
    sk_dst = v2 / "skills"
    sk_cnt = 0
    if sk_src.is_dir():
        if apply:
            sk_dst.mkdir(parents=True, exist_ok=True)
        for item in sorted(sk_src.iterdir()):
            dst_item = sk_dst / item.name
            if item.is_symlink():
                tgt = os.readlink(item)
                if apply:
                    if dst_item.is_symlink() or dst_item.exists():
                        if dst_item.is_symlink():
                            dst_item.unlink()
                    if not dst_item.exists():
                        os.symlink(tgt, dst_item)
                sk_cnt += 1
            elif item.is_dir():
                _copy_tree_clean(item, dst_item, apply=apply)
                sk_cnt += 1
    res["skills"] = {"entries": sk_cnt}

    # Unique docs/ vs kernel repo docs/ (report hash diff on colliding doc).
    docs_src = v1 / "docs"
    docs_dst = v2 / "holding" / "docs" / "instance-v1"
    unique_cnt = 0
    collisions: list[dict[str, str]] = []
    if docs_src.is_dir():
        for p in sorted(docs_src.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(docs_src)
            repo_p = kernel_repo / "docs" / rel
            if repo_p.is_file():
                h1 = hashlib.sha256(p.read_bytes()).hexdigest()[:12]
                h2 = hashlib.sha256(repo_p.read_bytes()).hexdigest()[:12]
                collisions.append({"rel": rel.as_posix(), "v1_sha12": h1, "repo_sha12": h2})
                continue
            if apply:
                target = docs_dst / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, target)
            unique_cnt += 1
    res["docs"] = {"unique_copied": unique_cnt, "collisions": collisions}

    # Fold _role-jd/ into holding/roster/role-jds/.
    rjd_src = v1 / "departments" / "_role-jd"
    res["role_jds"] = _copy_tree_clean(rjd_src, v2 / "holding" / "roster" / "role-jds", apply=apply)
    return res


def run_parity(
    v1: Path,
    v2: Path,
    kernel_repo: Path,
    *,
    apply: bool = False,
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "mode": "apply" if apply else "dry_run",
        "v1_home": str(v1),
        "v2_home": str(v2),
        "kernel_repo": str(kernel_repo),
    }

    work_db = v1 / "execution" / "runtime" / "work.db"
    if work_db.is_file():
        src_conn = sqlite3.connect(f"file:{work_db.resolve()}?mode=ro", uri=True, timeout=BUSY_TIMEOUT_MS / 1000)
        try:
            tp = TopologyPaths(v2)
            shards: dict[str, Any] = {}
            shards["holding"] = _export_shard(
                src_conn, tp.holding_db, shard_id="holding",
                dept_slugs=["executive"], include_org_tables=True, apply=apply,
            )
            shards["service:opportunity-recon"] = _export_shard(
                src_conn, tp.service_db("opportunity-recon"), shard_id="service:opportunity-recon",
                dept_slugs=["opportunity-recon"], include_org_tables=False, apply=apply,
            )
            for vslug in ("career-pipeline", "community-loo", "design-aesthetics", "freelance-agency", "oss-growth", "trading-ops"):
                shards[f"venture:{vslug}"] = _export_shard(
                    src_conn, tp.venture_db(vslug), shard_id=f"venture:{vslug}",
                    dept_slugs=[vslug], include_org_tables=False, apply=apply,
                )
            report["shards"] = shards
            report["retired_roles"] = _archive_retired_roles(src_conn, v2, apply=apply)
        finally:
            src_conn.close()
    else:
        report["shards"] = {"error": f"missing {work_db}"}

    # memory.db online backup (excluding 575M .corrupt-*.bak files).
    mem_src = v1 / "capabilities" / "memory" / "memory.db"
    mem_dst = v2 / "capabilities" / "memory" / "memory.db"
    report["memory_db"] = _online_backup_sqlite(mem_src, mem_dst, apply=apply, verify_table="items")

    # Copy active durable capability directories.
    caps_report: dict[str, Any] = {}
    for cap in DURABLE_CAPABILITIES:
        csrc = v1 / "capabilities" / cap
        if csrc.is_dir():
            caps_report[cap] = _copy_tree_clean(csrc, v2 / "capabilities" / cap, apply=apply)
    report["capabilities"] = caps_report

    # Relative capability symlinks inside ventures/services.
    report["symlinks"] = _wire_dept_symlinks(v2, apply=apply)

    # Durable org state (config, jcode state, ad/index.db, bylaws, isolation, skills, tests, unique docs).
    report["org_state"] = _copy_config_and_org_state(v1, v2, kernel_repo, apply=apply)

    # Merge holon.toml (preserving v2 defaults + forcing lockscreen_mode="always").
    if (v1 / "holon.toml").is_file():
        report["holon_toml"] = _merge_holon_toml(v1, v2, apply=apply)

    # Fix plugins/lifeos + apply layout.toml DB exemptions.
    report["lifeos_plugin"] = _fix_lifeos_plugin(v1, v2, apply=apply)
    report["layout_exemptions"] = _apply_layout_db_exemptions(v2, apply=apply)

    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Phase 12A idempotent v2 durable parity builder (dry-run by default)")
    ap.add_argument("--v1-home", type=Path, default=Path.home() / "holon")
    ap.add_argument("--v2-home", type=Path, default=Path.home() / "holon-v2")
    ap.add_argument("--kernel-repo", type=Path, default=_ROOT)
    ap.add_argument("--apply", action="store_true", help="write changes to --v2-home (read-only on --v1-home)")
    ap.add_argument("--format", choices=("json", "text"), default="json")
    args = ap.parse_args(argv)

    res = run_parity(args.v1_home.resolve(), args.v2_home.resolve(), args.kernel_repo.resolve(), apply=args.apply)
    if args.format == "json":
        print(json.dumps(res, indent=2, default=str))
    else:
        print(f"mode={res['mode']} v1={res['v1_home']} v2={res['v2_home']}")
        for sid, s in (res.get("shards") or {}).items():
            if isinstance(s, dict):
                print(f"  shard {sid:<26} tasks={s.get('tasks')} emps={s.get('employees')} sf={s.get('shortfalls')} qc={s.get('quick_check', '-')}")
        mem = res.get("memory_db") or {}
        print(f"  memory.db ok={mem.get('ok')} src={mem.get('src_rows')} dst={mem.get('dst_rows', '-')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
