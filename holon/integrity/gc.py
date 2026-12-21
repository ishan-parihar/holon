"""`holon gc` (H-14): collect what `[retention]` says is expired — run directories of closed
work and old messages — keeping what the organization still learns from (a gold standard's and
a judged run's result.json and trajectory.json). Dry run by default; `--apply` refuses unless
a backup newer than `[retention] backup_max_age_days` exists (`--force` overrides): it never
deletes un-backed data.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.capabilities.memory import (
    BUILTIN_LOG_RETENTION_D,
    BUILTIN_LOG_TABLES,
    LOG_WINDOWS as MEMORY_LOG_WINDOWS,
)
from holon.core import db

KEEP_ALWAYS = ("result.json", "trajectory.json")   # the gold standard and the judge read these

# **THE WINDOW IS IN DAYS, SO THE SMALLEST WINDOW IS ONE DAY — AND ONE DAY IS ENOUGH.**
# The doctor's crash check reads the dispatch ledger's last two hours, so a window that
# covered less than that would delete the evidence before the check had a chance to look at
# it: the same class of defect as the thirteen days of incomplete backups, a guard reading a
# file nobody kept. The window is read as an integer number of days, so one day is the
# smallest value the configuration can express and no separate floor check is needed -- a
# floor check that could never fire would be a message that lies about what the code does.
DISPATCH_LIVENESS_HOURS = 2


def _iso(dt: datetime) -> str:
    # plan §15 X1: one implementation, in `db.iso` -- which now carries the note about `astimezone`
    # that used to live here. It belonged there: this module was the copy that got the fix, and the
    # other three copies are why a comment had to explain a one-line function at all.
    return db.iso(dt)


def plan(k) -> dict:
    """What gc would delete, and the state of the backups it requires before it will."""
    r = k.config.get("retention", {})
    runs_days, msgs_days = int(r.get("runs_days", 0)), int(r.get("messages_days", 0))
    disp_days = int(r.get("dispatches_days", 0))
    now = datetime.now(timezone.utc)
    out: dict = {"runs_days": runs_days, "messages_days": msgs_days, "dispatches_days": disp_days,
                 "run_dirs": [], "messages": 0, "dispatches": 0}
    backup_to = Path(k.config["healing"]["backup_to"] or str(k.home.root / "backups")).expanduser()
    backups = sorted(backup_to.glob("holon-backup-*")) if backup_to.is_dir() else []
    newest = backups[-1] if backups else None
    age_days = ((now - datetime.fromtimestamp(newest.stat().st_mtime, timezone.utc)).days
                if newest else None)
    out["backup"] = {"newest": str(newest) if newest else None, "age_days": age_days}
    out["backup_dir"] = str(backup_to)
    if runs_days > 0:
        cutoff = _iso(now - timedelta(days=runs_days))
        # THE PINNED-ARTIFACT LIST IS HOISTED OUT OF THE LOOP. It was queried and re-resolved once
        # per candidate run, making the pass O(run_dirs x artifact_items): measured 0.033 s at 0
        # artifacts, 1.43 s at 100, 6.69 s at 500, 47.3 s at 2000 -- on the command an operator
        # runs when the disk is filling, which is the worst possible moment for it to be slow.
        # memory.db is read through the kernel's own connection (the one writer's API, law 3).
        pinned = k.mconn.execute(
            "SELECT content FROM items WHERE kind='artifact' AND superseded_by IS NULL").fetchall()
        pointed = [Path(row[0][10:]).expanduser().resolve() for row in pinned
                   if row[0].startswith("artifact: ")]
        # THE FILTER NAMES THE LAW'S TERMINAL SET, NOT A SUBSET OF IT. It read
        # `w.status IN ('done','cancelled')` while `vocab.TERMINAL` is
        # ("done", "failed", "cancelled"), so a work that ended `failed` -- the estate's most
        # common terminal state, and the one the failure classifier exists to explain -- kept every
        # run directory forever. MEASURED LIVE 2026-11-25: 314 such run dirs, 0 of them inside any
        # retention window because `[retention] runs_days` was unset; the disagreement bites the
        # moment someone sets it, which is exactly when an operator is looking at the disk.
        for run in k.wconn.execute(
                "SELECT r.id AS run_id, r.task_id, r.status AS run_status, r.failure_digest,"
                " t.stage AS stage, w.id AS work_id, w.status AS work_status"
                " FROM runs r JOIN tasks t ON t.id = r.task_id"
                " JOIN tasks w ON w.id = t.parent_id"
                " WHERE r.ended_at IS NOT NULL AND r.ended_at < ? AND w.status IN ('done','failed','cancelled')",
                (cutoff,)).fetchall():
            d = k.home.run_dir(run["run_id"])
            if not d.is_dir():
                continue
            judged = k.wconn.execute("SELECT 1 FROM judgments WHERE work_id=? LIMIT 1",
                                     (run["work_id"],)).fetchone()
            gold = k.work.gold_standard(k.work.get(run["work_id"])) or {}
            gold_run = gold.get("run_id")
            keep = (KEEP_ALWAYS if run["stage"] == "execute" and (judged or gold_run == run["run_id"])
                    else ())
            # A7 (2026-10-22 audit): a pinned artifact may point into this run's directory
            # (a body that leaves its evidence there), and the pin is the organization's
            # promise that the pointer still resolves — doctor reports a dangling one. A
            # collected dir would break that promise silently, so a run whose memory holds a
            # pointer into it keeps the pointed-at files.
            d_resolved = d.resolve()
            into = [str(p.relative_to(d_resolved)) for p in pointed
                    if p.is_absolute() and p.is_relative_to(d_resolved)]
            if into:
                keep = tuple(dict.fromkeys((*(keep or ()), "result.json", *into)))
            out["run_dirs"].append({"run": run["run_id"], "work": run["work_id"], "dir": str(d),
                                    "keep": list(keep),
                                    "preserve_digest": run["run_status"] in
                                    ("failed", "timeout", "crashed", "abandoned")
                                    and not run["failure_digest"]})
    # Dry-run counts for the two phase-2 archival behaviours, so `gc` (no --apply) reports what
    # it would do before it does anything: digests that would be written before their run dirs
    # go, and old closed runs whose heavy detail columns would move to the JSONL archive.
    out["digests_preserved"] = sum(1 for item in out["run_dirs"] if item["preserve_digest"])
    out["run_details"] = _run_detail_plan(k, now)
    if msgs_days > 0:
        out["messages"] = k.wconn.execute(
            "SELECT count(*) FROM messages WHERE ts < ?",
            (_iso(now - timedelta(days=msgs_days)),)).fetchone()[0]
    # The dispatch ledger grows without bound: every wake writes a row, and the live instance
    # measured 440 rows in two and a half hours -- about 1.5M a year on the one machine whose
    # job is to hold the organisation's history. It is also the table that answers "what are
    # the agents doing", so it is the LAST thing that should be collected and the FIRST thing
    # that should be readable.
    if disp_days > 0:
        # ONLY TERMINAL dispatches are archived. An active row (finished_at IS NULL) is a live
        # dispatch the reaper owns, not history; archiving it would erase the evidence the doctor's
        # `dispatch.dead` check reads. Recent rows (spawned_at >= cutoff) are kept by the window.
        out["dispatches"] = k.wconn.execute(
            "SELECT count(*) FROM dispatches WHERE spawned_at < ? AND finished_at IS NOT NULL",
            (_iso(now - timedelta(days=disp_days)),)).fetchone()[0]
    out["memory_logs"] = _memory_log_plan(k, r, now)
    out["aos_stores"] = _aos_plan(k, r, now)
    out["dispatch_archive"] = _dispatch_archive_plan(k, now)
    out["output_archive"] = _output_archive_plan(k, now)
    return out


# ── wave-B archival: JSONL snapshots before the row goes or the column clears ──
# `events` stays append-only forever (the hash chain is the audit trail). What these two
# windows collect is the LEDGER NOISE and the HEAVY BODIES: `dispatches` is ~95% `refused`
# rows on a live estate (every gated wake writes one), and `outputs.body` is the 30 MB column.
# Archival writes the whole row / the heavy columns to `$HOLON_HOME/execution/archive/*.jsonl`
# first — one JSON object per record — then removes what the window expired. The summary an
# operator actually reads (counts, statuses, dates) survives in the archive AND in the
# per-table count `plan` reports.

def _gc_days(k, key: str) -> int:
    return int(k.config.get("gc", {}).get(key, 0) or 0)


def _archive_path(k, name: str) -> Path:
    return k.home.root / "execution" / "archive" / name


def _dispatch_archive_plan(k, now: datetime) -> dict:
    """`[gc] archive_dispatches_after_d`: terminal dispatch rows past the window."""
    days = _gc_days(k, "archive_dispatches_after_d")
    out = {"days": days, "rows": 0,
           "path": str(_archive_path(k, "dispatches.jsonl"))}
    if days <= 0:
        return out
    cutoff = _iso(now - timedelta(days=days))
    out["rows"] = k.wconn.execute(
        "SELECT count(*) FROM dispatches WHERE spawned_at < ? AND finished_at IS NOT NULL",
        (cutoff,)).fetchone()[0]
    return out


def _archive_dispatches(k, plan: dict) -> int:
    """Snapshot old terminal dispatches to JSONL, then delete them. Returns rows archived."""
    days = int((plan or {}).get("days", 0) or 0)
    if days <= 0 or not (plan or {}).get("rows"):
        return 0
    path = Path(plan["path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    cutoff = _iso(datetime.now(timezone.utc) - timedelta(days=days))
    rows = k.wconn.execute(
        "SELECT id, schedule_id, employee_id, stage, spawned_at, finished_at, outcome, why,"
        " run_id, trace_id FROM dispatches"
        " WHERE spawned_at < ? AND finished_at IS NOT NULL", (cutoff,)).fetchall()
    archived_at = _iso(datetime.now(timezone.utc))
    archived = 0
    with open(path, "a", encoding="utf-8") as fh:
        for r in rows:
            snap = {"archived_at": archived_at, "dispatch_id": r["id"],
                    "schedule_id": r["schedule_id"], "employee_id": r["employee_id"],
                    "stage": r["stage"], "spawned_at": r["spawned_at"],
                    "finished_at": r["finished_at"], "outcome": r["outcome"],
                    "why": r["why"], "run_id": r["run_id"], "trace_id": r["trace_id"]}
            fh.write(json.dumps(snap, ensure_ascii=False) + "\n")
            archived += 1
    if archived:
        with db.write_txn(k.wconn):
            k.wconn.execute(
                "DELETE FROM dispatches WHERE spawned_at < ? AND finished_at IS NOT NULL",
                (cutoff,))
    return archived


def _output_archive_plan(k, now: datetime) -> dict:
    """`[gc] archive_outputs_after_d`: aged outputs whose heavy columns move to JSONL.

    The row stays — `summary`, `kind`, `task_id`, `run_id`, `created_at`, `superseded` are the
    record; `body` and `documentation` are the weight. `body` is NOT NULL by schema, so the
    column is not cleared but REPLACED by a small self-describing stub that names the archive
    it moved to — a reader of an aged output learns where its payload went instead of finding
    a NULL it must guess about. Like `runs-detail`, the thin summary stays on the row.
    """
    days = _gc_days(k, "archive_outputs_after_d")
    out = {"days": days, "rows": 0,
           "path": str(_archive_path(k, "outputs.jsonl"))}
    if days <= 0:
        return out
    cutoff = _iso(now - timedelta(days=days))
    out["rows"] = k.wconn.execute(
        "SELECT count(*) FROM outputs WHERE created_at < ?"
        " AND (body IS NOT NULL OR documentation IS NOT NULL)"
        " AND body NOT LIKE '{\"_gc_archive\":%'", (cutoff,)).fetchone()[0]
    return out


def _archive_outputs(k, plan: dict) -> int:
    """Snapshot aged outputs' heavy columns to JSONL, then clear them. Returns rows archived."""
    days = int((plan or {}).get("days", 0) or 0)
    if days <= 0 or not (plan or {}).get("rows"):
        return 0
    path = Path(plan["path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    cutoff = _iso(datetime.now(timezone.utc) - timedelta(days=days))
    rows = k.wconn.execute(
        "SELECT id, task_id, run_id, kind, body, summary, documentation, verified,"
        " verified_by, verifier_note, created_at FROM outputs"
        " WHERE created_at < ? AND (body IS NOT NULL OR documentation IS NOT NULL)"
        " AND body NOT LIKE '{\"_gc_archive\":%'",
        (cutoff,)).fetchall()
    archived_at = _iso(datetime.now(timezone.utc))
    archived = 0
    with open(path, "a", encoding="utf-8") as fh:
        for r in rows:
            snap = {"archived_at": archived_at, "output_id": r["id"],
                    "task_id": r["task_id"], "run_id": r["run_id"], "kind": r["kind"],
                    "summary": r["summary"], "verified": r["verified"],
                    "verified_by": r["verified_by"], "verifier_note": r["verifier_note"],
                    "created_at": r["created_at"],
                    "body": _loads(r["body"]), "documentation": _loads(r["documentation"])}
            fh.write(json.dumps(snap, ensure_ascii=False) + "\n")
            archived += 1
    if archived:
        stub = json.dumps({"_gc_archive": True, "archive": plan["path"],
                           "note": "body and documentation moved to the gc archive; "
                                   "the summary columns still describe this output"},
                          ensure_ascii=False)
        with db.write_txn(k.wconn):
            k.wconn.execute(
                "UPDATE outputs SET body=?, documentation=NULL"
                " WHERE created_at < ? AND (body IS NOT NULL OR documentation IS NOT NULL)"
                " AND body NOT LIKE '{\"_gc_archive\":%'",
                (stub, cutoff))
    return archived


# The AOS stores grow one row per run/invocation, and nothing collected them: a
# long-running estate accumulated admission, idempotency and validation rows forever.
# Only rows that are already SUPERSEDED or SETTLED are eligible, and only under the
# operator's `aos_store_days`, so an unset window means "keep". The claims ledger is
# deliberately absent: its `renewed_at` is an epoch float, not the ISO storage format
# every other column uses, and comparing the two would match nothing (or everything).
_AOS_STORES = {
    "budgets.sqlite3": ("budget_entries", "updated_at", "state IN ('released','settled')"),
    "validation_cache.sqlite3": ("validation_cache", "created_at", "status = 'superseded'"),
    "commands.sqlite3": ("command_ledger", "accepted_at", "status IN ('accepted','superseded')"),
}


def _aos_plan(k, r: dict, now: datetime) -> dict:
    days = int(r.get("aos_store_days", 0) or 0)
    out: dict = {"days": days, "rows": {}}
    if days <= 0:
        return out
    cutoff = _iso(now - timedelta(days=days))
    for name, (table, column, pred) in _AOS_STORES.items():
        path = k.home.runtime_dir / name
        if not path.exists():
            continue
        conn = db.connect(path)
        try:
            out["rows"][name] = conn.execute(
                f"SELECT count(*) FROM {table} WHERE {column} < ? AND {pred}", (cutoff,)).fetchone()[0]
        except sqlite3.Error:
            out["rows"][name] = 0
        finally:
            db.close(conn)
    return out


def _aos_apply(k, plan: dict) -> dict:
    days = int((plan or {}).get("days", 0) or 0)
    deleted: dict = {}
    if days <= 0:
        return deleted
    cutoff = _iso(datetime.now(timezone.utc) - timedelta(days=days))
    for name in (plan or {}).get("rows") or {}:
        table, column, pred = _AOS_STORES[name]
        path = k.home.runtime_dir / name
        if not path.exists():
            continue
        conn = db.connect(path)
        try:
            with conn:
                cur = conn.execute(f"DELETE FROM {table} WHERE {column} < ? AND {pred}", (cutoff,))
                deleted[name] = cur.rowcount
        except sqlite3.Error:
            deleted[name] = 0
        finally:
            db.close(conn)
    return deleted


def _run_detail_plan(k, now: datetime) -> dict:
    """`[gc] archive_run_detail_after_d`: the runs whose heavy detail columns would be archived.

    `events` is append-only forever (the hash chain is the audit trail — nothing here may touch
    it). What grows without bound is the per-run JSON: `runs.telemetry` (context, KB, guard and
    refusal detail) and `runs.failure_digest` (log tails). Past the window those move, whole,
    into `$HOLON_HOME/execution/archive/runs-detail.jsonl` — one JSON object per run per archive —
    and the columns are cleared. The thin summary (`status`, `exit_code`, `duration_s`,
    `tokens_in/out`, `cost`, `failure_class`, `trace_id`) is columns, not JSON, and stays.
    """
    days = int(k.config.get("gc", {}).get("archive_run_detail_after_d", 0) or 0)
    out = {"days": days, "rows": 0,
           "path": str(k.home.root / "execution" / "archive" / "runs-detail.jsonl")}
    if days <= 0:
        return out
    cutoff = _iso(now - timedelta(days=days))
    out["rows"] = k.wconn.execute(
        "SELECT count(*) FROM runs WHERE ended_at IS NOT NULL AND ended_at < ?"
        " AND (telemetry IS NOT NULL OR failure_digest IS NOT NULL)", (cutoff,)).fetchone()[0]
    return out


def _archive_run_details(k, detail: dict) -> int:
    """Snapshot old runs' detail columns to JSONL, then clear them. Returns rows archived."""
    days = int((detail or {}).get("days", 0) or 0)
    if days <= 0 or not (detail or {}).get("rows"):
        return 0
    path = Path(detail["path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    cutoff = _iso(datetime.now(timezone.utc) - timedelta(days=days))
    rows = k.wconn.execute(
        "SELECT id, task_id, kind, driver, attempt, status, started_at, ended_at, exit_code,"
        " duration_s, tokens_in, tokens_out, cost, tool_calls, failure_class, failure_evidence,"
        " trace_id, telemetry, failure_digest FROM runs"
        " WHERE ended_at IS NOT NULL AND ended_at < ?"
        " AND (telemetry IS NOT NULL OR failure_digest IS NOT NULL)", (cutoff,)).fetchall()
    archived_at = _iso(datetime.now(timezone.utc))
    archived = 0
    with open(path, "a", encoding="utf-8") as fh:
        for r in rows:
            snap = {"archived_at": archived_at, "run_id": r["id"], "task_id": r["task_id"],
                    "kind": r["kind"], "driver": r["driver"], "attempt": r["attempt"],
                    "status": r["status"], "started_at": r["started_at"],
                    "ended_at": r["ended_at"], "exit_code": r["exit_code"],
                    "duration_s": r["duration_s"], "tokens_in": r["tokens_in"],
                    "tokens_out": r["tokens_out"], "cost": r["cost"],
                    "tool_calls": r["tool_calls"], "failure_class": r["failure_class"],
                    "failure_evidence": r["failure_evidence"], "trace_id": r["trace_id"],
                    "telemetry": _loads(r["telemetry"]), "failure_digest": _loads(r["failure_digest"])}
            fh.write(json.dumps(snap, ensure_ascii=False) + "\n")
            archived += 1
    if archived:
        with db.write_txn(k.wconn):
            k.wconn.execute(
                "UPDATE runs SET telemetry=NULL, failure_digest=NULL"
                " WHERE ended_at IS NOT NULL AND ended_at < ?"
                " AND (telemetry IS NOT NULL OR failure_digest IS NOT NULL)", (cutoff,))
    return archived


def _loads(v):
    if v is None:
        return None
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return v


def _log_retention_named(k) -> bool:
    """True when the operator explicitly owns the memory log windows.

    `[memory] log_retention_d` present in holon.toml — at ANY value, 0 included,
    because "keep everything" is a decision too — or a positive value in the
    merged config (covers programmatic configuration). When it is absent the
    C-09 built-in floor applies; when it is present the file's convention holds
    and unfilled slots stay 0 = keep.
    """
    if int(k.config.get("memory", {}).get("log_retention_d", 0) or 0) > 0:
        return True
    try:
        import tomllib
        raw = tomllib.loads(k.home.config_file.read_text())
    except Exception:
        return False
    return "log_retention_d" in raw.get("memory", {})


def _effective_log_retention(k, r: dict) -> dict:
    """`[retention]` with `[memory] log_retention_d` folded in as the shared fallback.

    The per-table `*_days` keys stay the precise instrument; the shared window exists because
    an instance that wants "keep a quarter of logs" should not have to name four keys and
    discover a fifth table later. A per-table value ALWAYS wins — the shared window only
    fills a slot that is still 0 (keep), never shortens a window the Chair named.

    C-09: when the operator has named NO memory window at all, the three
    append-only telemetry logs (`usage_log`, `recall_log`, `context_log`) get the
    built-in `BUILTIN_LOG_RETENTION_D` floor — 173 MB of live memory.db is ~190k
    log rows and `episodes`/`items`/`links` are never in this set. An explicit
    `[memory] log_retention_d` (even 0) or a per-table `*_days` opts out.
    """
    eff = dict(r)
    shared = int(k.config.get("memory", {}).get("log_retention_d", 0) or 0)
    if shared > 0:
        for _table, _column, key in MEMORY_LOG_WINDOWS:
            if int(eff.get(key, 0) or 0) <= 0:
                eff[key] = shared
    if not _log_retention_named(k):
        for table, _column, key in MEMORY_LOG_WINDOWS:
            if table in BUILTIN_LOG_TABLES and int(eff.get(key, 0) or 0) <= 0:
                eff[key] = BUILTIN_LOG_RETENTION_D
    return eff


def _memory_log_plan(k, r: dict, now: datetime) -> dict:
    """What `[retention] *_days` would collect from memory.db, read-only (M-4).

    Planned here, deleted by `capabilities/memory.py` (its module is the only writer of memory.db,
    law 3). The windows default to 0 = keep, so an instance that has never named one reports zeros
    and collects nothing.
    """
    eff = _effective_log_retention(k, r)
    out: dict = {}
    for table, _column, key in MEMORY_LOG_WINDOWS:
        days = int(eff.get(key, 0) or 0)
        if days <= 0:
            out[table] = {"days": 0, "rows": 0}
            continue
        cutoff = _iso(now - timedelta(days=days))
        rows = k.mconn.execute(f"SELECT count(*) FROM {table} WHERE ts < ?", (cutoff,)).fetchone()[0]
        out[table] = {"days": days, "rows": rows}
    return out


def _preserve_failure_digests(k, run_ids: list[str]) -> int:
    """Write `runs.failure_digest` for every failed run about to lose its directory.

    `_close_run` writes the digest when a run ends, but runs closed before 0046 — and any close
    path that could not read the log — arrive here with the column still NULL and the evidence
    inside the directory this function is about to delete. This is the backstop: one bounded
    digest per run, coalesced (an existing digest is never rewritten), and best-effort per run
    so one unreadable log cannot stop the collection it was meant to survive.
    """
    from holon.execution import failure as _failure
    from holon.core.db import write_txn
    done = 0
    for rid in run_ids:
        try:
            row = k.wconn.execute(
                "SELECT r.status, r.exit_code, r.kind, r.driver, r.ended_at, r.log_path,"
                " r.failure_class, r.failure_evidence, r.failure_digest, t.lane"
                " FROM runs r JOIN tasks t ON t.id = r.task_id WHERE r.id=?", (rid,)).fetchone()
            if row is None or row["failure_digest"] or row["status"] not in (
                    "failed", "timeout", "crashed", "abandoned"):
                continue
            digest = _failure.run_digest(
                row["log_path"], exit_code=row["exit_code"], stage=row["kind"],
                driver=row["driver"], lane=row["lane"], ended_at=row["ended_at"],
                failure_class=row["failure_class"], failure_evidence=row["failure_evidence"])
            with write_txn(k.wconn):
                k.wconn.execute("UPDATE runs SET failure_digest=? WHERE id=? AND failure_digest IS NULL",
                                (db_dumps(digest), rid))
            done += 1
        except Exception:
            continue
    return done


def db_dumps(v) -> str | None:
    import json as _json
    return _json.dumps(v, ensure_ascii=False) if v is not None else None


def apply(k, p: dict, force: bool = False) -> dict:
    """Delete what `plan` said. Refuses without a recent backup — old data is the only copy
    of what the organization learned; `--force` is the Chair's call to make anyway."""
    import shutil
    max_age = int(k.config.get("retention", {}).get("backup_max_age_days", 7))
    age = p["backup"]["age_days"]
    if not force and (age is None or age > max_age):
        raise PermissionError(
            f"no backup newer than {max_age} days (newest: {p['backup']['newest'] or 'none'}, "
            f"{age if age is not None else 'never'} days old); run `holon backup --to …` first, or "
            f"--force to collect anyway — with no recent backup the only copy of what this deletes is "
            f"the disk it lives on, which doctor's `backup.same_device` already warns about")
    removed, kept = 0, 0
    digests = _preserve_failure_digests(k, [item["run"] for item in p["run_dirs"]])
    for item in p["run_dirs"]:
        d = Path(item["dir"])
        if item["keep"]:
            for f in list(d.iterdir()):
                if f.name not in item["keep"]:
                    f.unlink() if f.is_file() else shutil.rmtree(f, ignore_errors=True)
            kept += 1
        else:
            shutil.rmtree(d, ignore_errors=True)
        removed += 1
    msgs = 0
    if p["messages_days"] > 0 and p["messages"]:
        cutoff = _iso(datetime.now(timezone.utc) - timedelta(days=p["messages_days"]))
        cur = k.wconn.execute("DELETE FROM messages WHERE ts < ?", (cutoff,))
        msgs = cur.rowcount
    disp = 0
    if p.get("dispatches_days", 0) > 0 and p.get("dispatches"):
        cutoff = _iso(datetime.now(timezone.utc) - timedelta(days=p["dispatches_days"]))
        # terminal rows only: an active dispatch (finished_at IS NULL) is never archived (see plan())
        cur = k.wconn.execute(
            "DELETE FROM dispatches WHERE spawned_at < ? AND finished_at IS NOT NULL", (cutoff,))
        disp = cur.rowcount
    # M-4: the memory windows are collected by memory's own writer, not by this module (law 3).
    logs = {}
    # `r` was never defined here: `apply` takes the PLAN as `p`, and the retention dict only
    # exists in `plan()` and `_memory_log_plan`, which both take it as a parameter. A rename that
    # updated the signature and not this reference left a `NameError` on the first line that
    # touched a memory window -- so `gc` aborted after doing its deletions, having reported
    # nothing, and every test that collected the ledger saw only the crash.
    retention = _effective_log_retention(k, k.config.get("retention", {}))
    if any(int(retention.get(key, 0) or 0) > 0 for _t, _c, key in MEMORY_LOG_WINDOWS):
        logs = k.memory.prune_logs(retention)
    archived = _archive_run_details(k, p.get("run_details") or {})
    # wave-B JSONL archival: snapshot-then-collect, so `gc` never drops a row it has not first
    # written to `execution/archive/*.jsonl`. Independent of the retention windows above — the
    # `[gc]` keys own their own clocks.
    disp_archived = _archive_dispatches(k, p.get("dispatch_archive") or {})
    out_archived = _archive_outputs(k, p.get("output_archive") or {})
    k.auth._put("gc:last_run", _iso(datetime.now(timezone.utc)))   # doctor nudges when this goes stale
    from holon.integrity import backup as backup_mod
    pruned = backup_mod.prune(str(p["backup_dir"]),
                              int(k.config.get("retention", {}).get("backup_keep", 3)))
    return {"run_dirs_removed": removed, "run_dirs_trimmed_to_kept_files": kept,
            "digests_preserved": digests, "details_archived": archived,
            "archive_path": (p.get("run_details") or {}).get("path"),
            "messages_deleted": msgs, "dispatches_deleted": disp, "memory_logs": logs,
            "dispatches_archived": disp_archived, "outputs_archived": out_archived,
            "aos_stores": _aos_apply(k, p.get("aos_stores") or {}),
            "backups_pruned": [{"path": str(Path(r["path"]).name), "bytes": r["bytes"]} for r in pruned]}
