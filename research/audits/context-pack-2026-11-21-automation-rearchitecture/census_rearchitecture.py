#!/usr/bin/env python3
"""Census for the automation re-architecture round (2026-11-21).

Every figure the pack states, re-derived from the live instance and the kernel source. Run from the
repo root:

    python3 research/audits/context-pack-2026-11-21-automation-rearchitecture/census_rearchitecture.py

READ-ONLY. The live database is opened `immutable=1` because the heartbeat holds it read-write and
this must never take a lock or a writer's slot. `immutable=1` also means the numbers are a SNAPSHOT
at the moment of the run, which is why the output leads with its own timestamp: the heartbeat is
live, so a count taken a minute later is a different count, and a reviewer must know which one it
was given.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
RUNTIME_DB = Path.home() / "holon" / "execution" / "runtime" / "work.db"


def q(db, sql, *a):
    return db.execute(sql, a).fetchall()


def live() -> dict:
    """The instance, read-only."""
    if not RUNTIME_DB.is_file():
        return {"error": f"no live database at {RUNTIME_DB}"}
    db = sqlite3.connect(f"file:{RUNTIME_DB}?immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    out: dict = {"db": str(RUNTIME_DB)}

    out["schedules"] = dict(
        zip(("total", "enabled"), q(db, "SELECT count(*), coalesce(sum(enabled),0) FROM schedules")[0]))
    out["by_kind"] = [dict(r) for r in q(
        db, "SELECT kind, count(*) AS total, coalesce(sum(enabled),0) AS enabled "
            "FROM schedules GROUP BY kind ORDER BY kind")]
    out["operations"] = q(db, "SELECT count(*) FROM schedules WHERE kind='recurring'")[0][0]
    out["operations_enabled"] = q(
        db, "SELECT count(*) FROM schedules WHERE kind='recurring' AND enabled=1")[0][0]

    # The scheduler kinds the vocabulary actually declares, so a reader can tell a missing kind
    # from a kind that does not exist.
    vocab = (REPO / "holon" / "core" / "vocab.py").read_text()
    m = re.search(r"SCHEDULE_KINDS\s*=\s*\(([^)]*)\)", vocab)
    out["declared_schedule_kinds"] = re.findall(r'"([a-z_]+)"', m.group(1)) if m else []

    out["departments"] = q(db, "SELECT count(*) FROM departments")[0][0]
    out["departments_active"] = q(
        db, "SELECT count(*) FROM departments WHERE status='active'")[0][0]
    out["employees"] = q(db, "SELECT count(*) FROM employees")[0][0]
    out["employees_active"] = q(
        db, "SELECT count(*) FROM employees WHERE status='active'")[0][0]
    out["employees_probation"] = q(
        db, "SELECT count(*) FROM employees WHERE status='probation'")[0][0]

    out["tasks"] = q(db, "SELECT count(*) FROM tasks")[0][0]
    out["runs"] = q(db, "SELECT count(*) FROM runs")[0][0]
    out["dispatches"] = q(db, "SELECT count(*) FROM dispatches")[0][0]

    # THE REFUSAL ESTATE. Today's dispatches by outcome, and the refusal reasons in the operator's
    # own log, because "why was the work refused" is the question the whole round is about.
    out["dispatches_today"] = [dict(r) for r in q(
        db, "SELECT outcome, count(*) AS n FROM dispatches "
            "WHERE spawned_at >= datetime('now','start of day') GROUP BY outcome ORDER BY n DESC")]
    out["dispatch_outcomes_all_time"] = [dict(r) for r in q(
        db, "SELECT outcome, count(*) AS n FROM dispatches GROUP BY outcome ORDER BY n DESC")]

    # Schedule health as the kernel itself records it: the two columns that are supposed to say
    # "this clock is not running", read beside the enabled count they are supposed to qualify.
    out["schedule_health"] = dict(zip(
        ("enabled", "failure_streak_nonzero", "missed_nonzero", "next_run_at_null"),
        q(db, "SELECT coalesce(sum(enabled),0), "
              "coalesce(sum(CASE WHEN failure_streak<>0 THEN 1 ELSE 0 END),0), "
              "coalesce(sum(CASE WHEN missed<>0 THEN 1 ELSE 0 END),0), "
              "coalesce(sum(CASE WHEN next_run_at IS NULL THEN 1 ELSE 0 END),0) FROM schedules")[0]))

    # Run failures by the class the kernel wrote on the row, so the reviewer can see which
    # mechanisms actually occur here rather than which ones the vocabulary can express.
    out["run_failures_by_class"] = [dict(r) for r in q(
        db, "SELECT coalesce(failure_class,'(null)') AS failure_class, count(*) AS n "
            "FROM runs WHERE status='failed' GROUP BY 1 ORDER BY n DESC")]
    out["runs_by_status"] = [dict(r) for r in q(
        db, "SELECT status, count(*) AS n FROM runs GROUP BY status ORDER BY n DESC")]
    out["dispatch_refusals_sample"] = [dict(r) for r in q(
        db, "SELECT why, count(*) AS n FROM dispatches WHERE outcome='refused' "
            "AND spawned_at >= datetime('now','-1 day') GROUP BY why ORDER BY n DESC LIMIT 8")]
    return out


def code() -> dict:
    """The two retry mechanisms and the vocabulary they do not share."""
    svc = (REPO / "holon" / "execution" / "service.py").read_text()
    work = (REPO / "holon" / "execution" / "work.py").read_text()
    vocab = (REPO / "holon" / "core" / "vocab.py").read_text()
    sched = (REPO / "holon" / "execution" / "schedules.py").read_text()

    def body(src, start, end):
        i = src.index(start)
        j = src.index(end, i)
        return src[i:j]

    backed = body(svc, "    def backed_off(self)", "    def over_budget(self)")
    retry = body(work, "    def _retry_or_fail(self", "    def verify(self, ref")

    classes = re.search(r"FAILURE_CLASSES\s*=\s*\(([^)]*)\)", vocab)
    outcomes = re.search(r"DISPATCH_OUTCOMES\s*=\s*\(([^)]*)\)", vocab)

    return {
        # THE CENTRAL FACT OF THE ROUND: the time ladder never reads the class column.
        "backed_off_reads_failure_class": "failure_class" in backed,
        "backed_off_lines": len(backed.splitlines()),
        "backed_off_groups_by": re.findall(r"GROUP BY ([^\"]+)", backed),
        "backed_off_ladder": re.findall(r"min\(timedelta\([^)]*\) \* 2 \*\* \(([^)]*)\), timedelta\([^)]*\)\)", backed),
        "backed_off_threshold_key": re.findall(r'config\["healing"\]\["([a-z_]+)"\]', backed),
        "retry_or_fail_reads_failure_class": "failure_class" in retry,
        "retry_or_fail_lines": len(retry.splitlines()),
        "failure_classes": re.findall(r'"([a-z_]+)"', classes.group(1)) if classes else [],
        "dispatch_outcomes": re.findall(r'"([a-z_]+)"', outcomes.group(1)) if outcomes else [],
        "take_due_advances_before_firing": "next_run_at" in body(sched, "    def take_due(self", "    def record_outcome(self"),
    }


def git() -> dict:
    def run(*a):
        try:
            return subprocess.run(a, cwd=REPO, capture_output=True, text=True, timeout=30).stdout.strip()
        except Exception as e:  # a figure with no producer is a claim
            return f"error: {e}"
    return {"head": run("git", "rev-parse", "--short", "HEAD"),
            "dirty_paths": len([l for l in run("git", "status", "--porcelain").splitlines() if l.strip()])}


if __name__ == "__main__":
    print(json.dumps({
        "taken_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "taken_by": os.path.basename(__file__),
        "repo": git(),
        "live": live(),
        "code": code(),
    }, indent=1, sort_keys=True))
    sys.exit(0)