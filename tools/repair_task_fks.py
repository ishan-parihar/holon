#!/usr/bin/env python3
"""Quarantine-and-clear dangling foreign keys across every Holon shard.

Usage:
    python3 tools/repair_task_fks.py --home ~/holon                 # dry-run, all shards
    python3 tools/repair_task_fks.py --home ~/holon --apply         # write (Wave-2 cutover only)
    python3 tools/repair_task_fks.py --db /tmp/copy/holding.db --apply

WHAT IT REPAIRS — and what it refuses to do:

`PRAGMA foreign_key_check` reports (child_table, rowid, parent_table, fkid).
For each violation this tool resolves the FK's `from` column(s) via
`PRAGMA foreign_key_list`, records the row's CURRENT value into a JSON
manifest, and sets the dangling column to NULL. It NEVER deletes a row and
never rewrites a value it did not prove dangling.

The 2026-12-21 census (8 work shards, 712 violations) was three classes, all
left by the phase-2 topology split (`tools/phase2_migrate_topology.py`),
which distributed `tasks` rows by `dept_id` while `parent_id`/`assignee`/
`reports_to` legitimately named rows that landed on ANOTHER shard:

  * tasks.assignee      -> the holding exec employee (672 rows)
  * tasks.parent_id     -> a work that lives in a sibling shard, or was
                           dropped by the dept filter entirely (26 rows)
  * departments.parent_id / employees.reports_to -> the holding org node (14)

Cross-shard references are real org structure, not corruption — but SQLite
cannot enforce them, so the honest repair is NULL + a manifest that preserves
every old value, making the operation reversible by replay.

SAFETY: dry-run is the default and opens every database read-only. `--apply`
writes the manifest BEFORE the first UPDATE and commits per database. Run it
against `/tmp` copies first; live `~/holon/var/db/*` only at Wave-2 cutover.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

KERNEL_ROOT = Path(__file__).resolve().parents[1]
if str(KERNEL_ROOT) not in sys.path:
    sys.path.insert(0, str(KERNEL_ROOT))

from holon.core.db import BUSY_TIMEOUT_MS, apply_pragmas  # noqa: E402
from holon.core.topology import TopologyPaths  # noqa: E402


def _open(path: Path, *, readonly: bool) -> sqlite3.Connection:
    if readonly:
        conn = sqlite3.connect(
            f"file:{urllib.parse.quote(str(path.resolve()), safe='/')}?mode=ro",
            uri=True, timeout=BUSY_TIMEOUT_MS / 1000, isolation_level=None)
    else:
        conn = sqlite3.connect(path, timeout=BUSY_TIMEOUT_MS / 1000,
                               isolation_level=None)
    conn.row_factory = sqlite3.Row
    apply_pragmas(conn, readonly=readonly)
    return conn


def _fk_columns(conn: sqlite3.Connection, table: str) -> dict[int, list[str]]:
    """fkid -> the `from` columns of that foreign key (composite FKs NULL together)."""
    out: dict[int, list[str]] = {}
    for row in conn.execute(f"PRAGMA foreign_key_list({table})"):
        out.setdefault(row["id"], []).append(row["from"])
    return out


def _violations(conn: sqlite3.Connection) -> list[tuple]:
    return [tuple(r) for r in conn.execute("PRAGMA foreign_key_check")]


def _plan_repairs(conn: sqlite3.Connection) -> tuple[list[dict], list[dict]]:
    """(repairs, unrepairable), one entry per violating ROW.

    SQLite re-validates a row's foreign keys when an UPDATE touches any column
    that participates in one (measured: `SET assignee=NULL` on a row whose
    self-FK still dangled fails; `SET parent_id=NULL, assignee=NULL` passes).
    So every dangling column of a row is cleared in ONE statement — per-FK
    updates would fail on the sibling violation they haven't reached yet.
    """
    fk_cache: dict[str, dict[int, list[str]]] = {}
    by_row: dict[tuple[str, int], dict] = {}
    order: list[tuple[str, int]] = []
    skipped: list[dict] = []
    for table, rowid, parent, fkid in _violations(conn):
        if table not in fk_cache:
            fk_cache[table] = _fk_columns(conn, table)
        cols = fk_cache[table].get(fkid)
        key = (table, rowid)
        if not cols:
            skipped.append({"table": table, "rowid": rowid,
                            "parent": parent, "fkid": fkid,
                            "reason": "fk id not found in foreign_key_list"})
            continue
        if key not in by_row:
            row = conn.execute(f"SELECT rowid, * FROM {table} WHERE rowid=?",
                               (rowid,)).fetchone()
            if row is None:
                skipped.append({"table": table, "rowid": rowid, "parent": parent,
                                "fkid": fkid, "reason": "row vanished"})
                continue
            by_row[key] = {"table": table, "rowid": rowid, "columns": {},
                           "violations": []}
            order.append(key)
        entry = by_row[key]
        entry["violations"].append({"parent_table": parent, "fkid": fkid})
        for col in cols:
            try:
                entry["columns"][col] = row[col]
            except (IndexError, KeyError):
                entry["columns"][col] = None
    return [by_row[k] for k in order], skipped


def repair_db(path: Path, *, apply: bool, manifest_dir: Path) -> dict:
    """Plan (and with `apply`, execute) the NULL-repair of one shard."""
    conn = _open(path, readonly=not apply)
    try:
        repairs, skipped = _plan_repairs(conn)
        result = {"db": str(path), "violations": len(_violations(conn)),
                  "repairs": len(repairs), "skipped": skipped,
                  "applied": False}
        if not repairs:
            return result
        manifest = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "db": str(path), "apply": apply,
            "note": "old FK values preserved here; replay sets them back",
            "rows": repairs,
        }
        mpath = manifest_dir / f"{path.stem}.fk-manifest.json"
        mpath.parent.mkdir(parents=True, exist_ok=True)
        mpath.write_text(json.dumps(manifest, indent=2))
        result["manifest"] = str(mpath)
        if apply:
            with conn:  # one transaction per shard: all-or-nothing
                for rep in repairs:
                    sets = ", ".join(f"{col}=NULL" for col in rep["columns"])
                    conn.execute(
                        f"UPDATE {rep['table']} SET {sets} WHERE rowid=?",
                        (rep["rowid"],))
            result["applied"] = True
            result["remaining_violations"] = len(_violations(conn))
        return result
    finally:
        conn.close()


def _discover(home: Path) -> list[Path]:
    tp = TopologyPaths(home)
    out = []
    for p in tp.db_dir.rglob("*.db") if tp.db_dir.is_dir() else []:
        if p.is_file():
            out.append(p)
    # holding/telemetry live at the db_dir root; rglob already covers them,
    # but a home that only has the legacy flat layout still resolves.
    return sorted(set(out))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--home", type=Path,
                    default=Path.home() / "holon",
                    help="HOLON_HOME whose var/db shards to repair")
    ap.add_argument("--db", type=Path, action="append", default=[],
                    help="explicit shard path (repeatable; skips --home discovery)")
    ap.add_argument("--apply", action="store_true",
                    help="write repairs (default: dry-run, read-only)")
    ap.add_argument("--manifest-dir", type=Path,
                    default=Path("/tmp/holon-fk-repair-manifests"),
                    help="where per-shard JSON manifests are written")
    args = ap.parse_args(argv)

    paths = args.db or _discover(args.home)
    if not paths:
        print("repair-fk: no shard databases found", file=sys.stderr)
        return 2
    total_v = total_r = 0
    for p in paths:
        res = repair_db(p, apply=args.apply, manifest_dir=args.manifest_dir)
        total_v += res["violations"]
        total_r += res["repairs"]
        state = "APPLIED" if res.get("applied") else "dry-run"
        print(f"{state:8s} {p}: violations={res['violations']} "
              f"repairs={res['repairs']} skipped={len(res['skipped'])}"
              + (f" remaining={res.get('remaining_violations')}" if res.get("applied") else ""))
        for s in res["skipped"]:
            print(f"         SKIP {s}", file=sys.stderr)
    print(f"repair-fk: {len(paths)} shard(s), {total_v} violations, "
          f"{total_r} repairs planned" + ("" if args.apply else " (dry-run; pass --apply to write)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
