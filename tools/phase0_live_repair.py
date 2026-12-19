#!/usr/bin/env python3
"""Phase 0 live remediation script — DRY-RUN by default.

Targets `$HOLON_HOME` (never touches `~/.config/holon/*` or prints secrets).
All mutations require `--apply`. Moving stale artifacts to quarantine additionally
requires `--quarantine-stale`. Before any SQLite mutation, an online `.backup()`
snapshot is created under `$HOLON_HOME/var/quarantine/phase0/backups/`.

Usage:
    python3 tools/phase0_live_repair.py --home ~/holon
    python3 tools/phase0_live_repair.py --home ~/holon --apply
    python3 tools/phase0_live_repair.py --home ~/holon --apply --quarantine-stale
    python3 tools/phase0_live_repair.py --home ~/holon --apply --archive-duplicates
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

# Allow invoking directly as `python3 tools/phase0_live_repair.py`.
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from holon.core import db as dbmod  # noqa: E402
from holon.execution.org import normalize_authority_subject  # noqa: E402

OPEN_STATUSES = ("blocked", "open", "waiting", "needs_input")


def _incident_key(title: str) -> str:
    k = (title or "").strip()
    head, sep, rest = k.partition(": ")
    if sep and head and " " not in head:
        k = rest
    while k.startswith("Incident: "):
        k = k[len("Incident: "):]
    return " ".join(k.split()).lower()


def _dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    if path.is_file():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    total = 0
    for root, _dirs, files in os.walk(path):
        for fname in files:
            try:
                total += (Path(root) / fname).stat().st_size
            except OSError:
                pass
    return total


def _is_empty_sqlite(path: Path) -> bool:
    if not path.is_file():
        return False
    if path.stat().st_size == 0:
        return True
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            count = conn.execute(
                "SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchone()[0]
            return count == 0
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def _find_stale_artifacts(home: Path) -> list[dict]:
    found: list[dict] = []
    seen: set[Path] = set()

    def _add(p: Path, kind: str) -> None:
        if p.exists() and p not in seen:
            seen.add(p)
            found.append({
                "path": str(p),
                "kind": kind,
                "size_bytes": _dir_size_bytes(p),
            })

    # Stale corrupt backup files anywhere under home (skip quarantine and immutable backups/).
    quarantine_root = home / "var" / "quarantine"
    backups_root = home / "backups"
    for p in home.rglob("*.corrupt-*.bak"):
        if quarantine_root in p.parents or backups_root in p.parents:
            continue
        _add(p, "corrupt_backup")

    # Config backup files (`holon.toml.*bak*`).
    for p in sorted(home.glob("holon.toml.*bak*")):
        _add(p, "config_backup")
    for p in sorted((home / "config").glob("holon.toml.*bak*")) if (home / "config").is_dir() else []:
        _add(p, "config_backup")

    # Stray empty `execution/runtime/memory.db`.
    stray_mem = home / "execution" / "runtime" / "memory.db"
    if _is_empty_sqlite(stray_mem):
        _add(stray_mem, "stray_empty_memory_db")

    # Legacy telegram-heartbeat file.
    for candidate in (
        home / "telegram-heartbeat",
        home / "execution" / "runtime" / "telegram-heartbeat",
        home / "runtime" / "telegram-heartbeat",
    ):
        if candidate.is_file():
            _add(candidate, "legacy_telegram_heartbeat")

    return found


def _inspect_authority(conn: sqlite3.Connection) -> list[dict]:
    rows = [dict(r) for r in conn.execute(
        "SELECT approver, task_class, max_grade, updated_at, reason FROM authority "
        "ORDER BY approver, task_class"
    )]
    groups: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        groups.setdefault((normalize_authority_subject(r["approver"]), r["task_class"]), []).append(r)
    merges: list[dict] = []
    for (canon, task_class), grp in sorted(groups.items()):
        if len(grp) <= 1 and all(r["approver"] == canon for r in grp):
            continue
        min_grade = min(int(r["max_grade"]) for r in grp)
        tied = [r for r in grp if int(r["max_grade"]) == min_grade]
        chosen = max(tied, key=lambda r: r["updated_at"] or "")
        merges.append({
            "canonical": canon,
            "task_class": task_class,
            "kept_grade": int(chosen["max_grade"]),
            "kept_updated_at": chosen["updated_at"],
            "kept_reason": chosen["reason"],
            "rows": grp,
        })
    return merges


def _inspect_incidents_and_refines(conn: sqlite3.Connection) -> tuple[dict, list[dict]]:
    placeholders = ",".join("?" * len(OPEN_STATUSES))
    inc_rows = [dict(r) for r in conn.execute(
        f"SELECT id, title, status, created_at FROM tasks "
        f"WHERE stage IS NULL AND task_class='incident' AND status IN ({placeholders}) "
        f"ORDER BY created_at",
        OPEN_STATUSES,
    )]
    by_key: dict[str, list[dict]] = {}
    for r in inc_rows:
        by_key.setdefault(_incident_key(r["title"]), []).append(r)
    dup_groups = {k: v for k, v in by_key.items() if len(v) > 1}
    extra_dups = sum(len(v) - 1 for v in dup_groups.values())

    # Contradictory `Refine skill:` briefs: header count vs rendered bullet count.
    refine_rows = [dict(r) for r in conn.execute(
        f"SELECT id, title, status, intent FROM tasks "
        f"WHERE stage IS NULL AND task_class='skill-refinement' AND status IN ({placeholders}) "
        f"ORDER BY created_at",
        OPEN_STATUSES,
    )]
    contradictory: list[dict] = []
    hdr_re = re.compile(r"(\d+)\s+run\(s\)\s+that loaded it failed verification")
    sec_re = re.compile(r"Verifier failures(?:\s*\(\d+\))?:\n(.*?)(?:\n\n|\Z)", re.S)
    for r in refine_rows:
        intent = r.get("intent") or ""
        hm = hdr_re.search(intent)
        sm = sec_re.search(intent)
        if not hm or not sm:
            continue
        header_n = int(hm.group(1))
        bullets = [ln for ln in sm.group(1).splitlines() if ln.strip().startswith("- ") and ln.strip() != "- none"]
        if len(bullets) != header_n:
            contradictory.append({
                "id": r["id"],
                "title": r["title"],
                "header_count": header_n,
                "rendered_count": len(bullets),
            })

    return (
        {
            "open_incidents": len(inc_rows),
            "duplicate_cause_groups": len(dup_groups),
            "redundant_open_incidents": extra_dups,
            "groups": [
                {"cause_key": k, "count": len(v), "keep_id": v[-1]["id"],
                 "duplicate_ids": [x["id"] for x in v[:-1]]}
                for k, v in sorted(dup_groups.items(), key=lambda kv: -len(kv[1]))
            ],
        },
        contradictory,
    )


def _disk_report(home: Path) -> dict:
    try:
        u = shutil.disk_usage(home)
        free_pct = round((u.free / u.total) * 100.0, 2) if u.total else 0.0
        free_gb = round(u.free / (1024 ** 3), 2)
        total_gb = round(u.total / (1024 ** 3), 2)
    except OSError:
        free_pct, free_gb, total_gb = 0.0, 0.0, 0.0

    backups_dir = home / "backups"
    community_loo_dir = None
    for candidate in (home / "community-loo", home / "departments" / "community-loo",
                      home / "var" / "community-loo"):
        if candidate.exists():
            community_loo_dir = candidate
            break

    return {
        "home": str(home),
        "free_pct": free_pct,
        "free_gb": free_gb,
        "total_gb": total_gb,
        "backups_mb": round(_dir_size_bytes(backups_dir) / (1024 ** 2), 1) if backups_dir.exists() else 0.0,
        "community_loo_path": str(community_loo_dir) if community_loo_dir else None,
        "community_loo_mb": round(_dir_size_bytes(community_loo_dir) / (1024 ** 2), 1)
        if community_loo_dir else 0.0,
        "recommended_manual_commands": [
            f"du -sh {home}/backups/* 2>/dev/null | sort -h",
            f"du -sh {community_loo_dir}/* 2>/dev/null | sort -h"
            if community_loo_dir else f"du -sh {home}/* 2>/dev/null | sort -h | tail -n 15",
            "# After manual cleanup on btrfs, run: btrfs filesystem usage /",
        ],
    }


def _backup_sqlite(work_db: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = backup_dir / f"work.db.phase0-{stamp}.bak"
    src = sqlite3.connect(f"file:{work_db}?mode=ro", uri=True)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return dest


def run_repair(
    home: Path,
    *,
    apply: bool = False,
    quarantine_stale: bool = False,
    archive_duplicates: bool = False,
) -> dict:
    home = home.expanduser().resolve()
    work_db = home / "execution" / "runtime" / "work.db"
    if not work_db.is_file():
        raise FileNotFoundError(f"work.db not found at {work_db}")

    ro_conn = sqlite3.connect(f"file:{work_db}?mode=ro", uri=True)
    ro_conn.row_factory = sqlite3.Row
    try:
        auth_merges = _inspect_authority(ro_conn)
        inc_report, contradictory_refines = _inspect_incidents_and_refines(ro_conn)
    finally:
        ro_conn.close()

    stale = _find_stale_artifacts(home)
    disk = _disk_report(home)
    applied: dict = {
        "backup_path": None,
        "authority_merged": 0,
        "quarantined": [],
        "archived_incidents": 0,
    }

    if apply:
        quarantine_dir = home / "var" / "quarantine" / "phase0"
        backup_path = _backup_sqlite(work_db, quarantine_dir / "backups")
        applied["backup_path"] = str(backup_path)

        if auth_merges or archive_duplicates:
            wconn = dbmod.connect(work_db, readonly=False)
            try:
                if auth_merges:
                    with dbmod.write_txn(wconn):
                        for m in auth_merges:
                            for r in m["rows"]:
                                wconn.execute(
                                    "DELETE FROM authority WHERE approver=? AND task_class=?",
                                    (r["approver"], m["task_class"]),
                                )
                            wconn.execute(
                                "INSERT OR REPLACE INTO authority "
                                "(approver, task_class, max_grade, updated_at, reason) "
                                "VALUES (?,?,?,?,?)",
                                (
                                    m["canonical"],
                                    m["task_class"],
                                    m["kept_grade"],
                                    m["kept_updated_at"] or dbmod.now(),
                                    m["kept_reason"] or "phase0 deduplicated authority",
                                ),
                            )
                            applied["authority_merged"] += 1

                if archive_duplicates and inc_report["groups"]:
                    now_s = dbmod.now()
                    with dbmod.write_txn(wconn):
                        for grp in inc_report["groups"]:
                            for dup_id in grp["duplicate_ids"]:
                                wconn.execute(
                                    "UPDATE tasks SET status='cancelled', updated_at=? WHERE id=?",
                                    (now_s, dup_id),
                                )
                                applied["archived_incidents"] += 1
            finally:
                dbmod.close(wconn)

        if quarantine_stale and stale:
            quarantine_dir.mkdir(parents=True, exist_ok=True)
            for item in stale:
                src = Path(item["path"])
                if not src.exists():
                    continue
                rel = src.relative_to(home) if home in src.parents else Path(src.name)
                dest = quarantine_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dest))
                applied["quarantined"].append({"from": str(src), "to": str(dest)})

    return {
        "mode": "apply" if apply else "dry-run",
        "home": str(home),
        "authority_duplicates": auth_merges,
        "stale_artifacts": stale,
        "incidents": inc_report,
        "contradictory_refine_skill_tasks": contradictory_refines,
        "disk": disk,
        "applied": applied,
        "restart_sequence": [
            "systemctl --user restart holon-broker.service",
            "systemctl --user restart holon-supervisor.service",
            "systemctl --user restart holon-web.service",
            "systemctl --user restart holon-tick.timer",
            "holon doctor",
        ],
    }


def _print_human(report: dict) -> None:
    print(f"=== Phase 0 Live Repair ({report['mode'].upper()}) ===")
    print(f"Home: {report['home']}")
    print(f"Authority duplicate/unnormalized groups: {len(report['authority_duplicates'])}")
    for m in report["authority_duplicates"][:10]:
        src = ", ".join(f"{r['approver']}=G{r['max_grade']}" for r in m["rows"])
        print(f"  - {m['canonical']} [{m['task_class']}]: {src} -> keep G{m['kept_grade']}")

    print(f"Stale artifacts: {len(report['stale_artifacts'])}")
    for item in report["stale_artifacts"][:15]:
        print(f"  - [{item['kind']}] {item['path']} ({item['size_bytes']} B)")

    inc = report["incidents"]
    print(
        f"Open incidents: {inc['open_incidents']} "
        f"({inc['duplicate_cause_groups']} duplicate cause groups, "
        f"{inc['redundant_open_incidents']} redundant)"
    )
    print(f"Contradictory 'Refine skill:' tasks: {len(report['contradictory_refine_skill_tasks'])}")

    d = report["disk"]
    print(
        f"Disk: {d['free_pct']}% free ({d['free_gb']} GB / {d['total_gb']} GB); "
        f"backups={d['backups_mb']} MB"
        + (f", community-loo={d['community_loo_mb']} MB" if d["community_loo_path"] else "")
    )
    print("Recommended manual disk inspection commands:")
    for cmd in d["recommended_manual_commands"]:
        print(f"  {cmd}")

    if report["mode"] == "apply":
        a = report["applied"]
        print(f"Applied: backup={a['backup_path']}, authority_merged={a['authority_merged']}, "
              f"quarantined={len(a['quarantined'])}, archived_incidents={a['archived_incidents']}")

    print("Activation restart sequence:")
    for cmd in report["restart_sequence"]:
        print(f"  {cmd}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 0 live remediation tool (dry-run by default).")
    parser.add_argument("--home", type=Path,
                        default=Path(os.environ.get("HOLON_HOME", Path.home() / "holon")),
                        help="Path to $HOLON_HOME (default: $HOLON_HOME or ~/holon)")
    parser.add_argument("--apply", action="store_true",
                        help="Apply authority deduplication (creates online SQLite backup first)")
    parser.add_argument("--quarantine-stale", action="store_true",
                        help="With --apply, move stale backups/artifacts to var/quarantine/phase0/")
    parser.add_argument("--archive-duplicates", action="store_true",
                        help="With --apply, cancel redundant duplicate open incidents per cause_key")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    args = parser.parse_args(argv)

    report = run_repair(
        args.home,
        apply=args.apply,
        quarantine_stale=args.quarantine_stale,
        archive_duplicates=args.archive_duplicates,
    )
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        _print_human(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
