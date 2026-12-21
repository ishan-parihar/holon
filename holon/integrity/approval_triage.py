"""Read-only `approval.starvation` backlog triage (Sprint 5, Task 5.3).

Layer: L1 (`holon.integrity.approval_triage`) — reads shard DBs, writes nothing
unless the caller asks for a manifest under `var/reports/triage/`.

Classifies every `tasks.status='needs_input'` row whose `blocked_reason`
mentions approval into exactly one bucket:

  - `archive_stale_candidate` — an incident minted for a check that NO LONGER
    fails (the rubric rule is absent from the current `holon lint` error set,
    or the approval-breach it references already reached a terminal state).
    The exact check result is included as evidence.
  - `policy_eligible` — routine low/normal-risk non-external, non-objective
    work (script-lane ops, skill refinements, improvements) that the Sprint-4
    four-tier router would route `policy_auto`/`hod` today.
  - `chair_decision` — governance/authority/seat rules, objective or
    external-action scope, `irreversible` risk, or recurring failures.
  - `unknown_needs_review` — everything else; a human must look.

This module NEVER mutates task state. It produces counts, samples, evidence,
and a recommended (unexecuted) batch command per category.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from holon.core.topology import TopologyPaths

TRIAGE_CATEGORIES: tuple[str, ...] = (
    "archive_stale_candidate",
    "policy_eligible",
    "chair_decision",
    "unknown_needs_review",
)

# ── moot-task classifier (Wave-1 Track 3) ────────────────────────────────────
#
# A second, stricter pass over the same starved rows: tasks that are PROVABLY
# moot — their parent work is already terminal, the lint check they were minted
# for passes today, or they are aged routine work with zero live references.
# Everything the classifier cannot prove moot lands in `unknown`, and anything
# touching governance, external action, authority, the board, irreversible
# risk, guardrails or schedules is `kept_for_chair` — the hard NEVER-close set.
# `close_moot` is the only writer, and only under `--apply` with the Chair.

MOOT_CATEGORIES: tuple[str, ...] = (
    "moot_terminal_parent",
    "moot_stale_lint",
    "moot_aged_routine",
)
MOOT_BUCKETS: tuple[str, ...] = MOOT_CATEGORIES + ("kept_for_chair", "unknown")

# Hard NEVER-close markers beyond `_CHAIR_RE`: recurring/schedule-bound work,
# guardrail violations, and anything naming an external action or authority.
_NEVER_CLOSE_RE = re.compile(
    r"guardrail|recurring|schedule|cron|\btimer\b|external.action|"
    r"authority|board|objective|\bOB-\d|\bEA-\d",
    re.IGNORECASE,
)

# Governance/authority/objective/external markers that can never be
# policy-eligible: they stay with the Chair (or the named altitude) by law.
_CHAIR_RE = re.compile(
    r"objective|\bOB-\d|\bEA-\d|external.action|contract|permit|authorit|"
    r"seat|self.approval|no-self|reroute|re-route|escalat|irreversible|"
    r"\bspend\b|board|promote|bylaws|constitution|kernel|governance|"
    r"sign(ed|ing)?\b|waive|amend",
    re.IGNORECASE,
)

# Incident titles minted by `_lint_health`: "Incident: the rubric fails <rule>".
_RUBRIC_RE = re.compile(r"rubric fails\s+([A-Za-z0-9_.-]+)")
_LOOP_FAIL_RE = re.compile(r"(?:rubric|doctor|invariants|probation reviews?) loop failed", re.I)
_BREACH_RE = re.compile(r"breached its approval", re.I)
_TASK_REF_RE = re.compile(r"\b(tsk_[A-Za-z0-9]+)\b")

# Routine, deterministic, non-external task shapes the Sprint-4 router sends
# policy_auto/hod: script-lane operations and skill-refinement/improvement work.
_ROUTINE_CLASSES = frozenset({"improvement", "skill-refinement"})
_ROUTINE_TITLE_RE = re.compile(
    r"script.lane|script lane|deterministic|no body|preflight|sweep|snapshot|"
    r"drift check|read-only|guard check|counter|audit .*script",
    re.IGNORECASE,
)


def _connect_ro(db_path: Path) -> sqlite3.Connection | None:
    if not db_path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True,
                               timeout=30)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error:
        return None


def shard_dbs(home: Path | str) -> list[tuple[str, Path]]:
    """(scope_label, db_path) for holding + every venture/service shard."""
    paths = TopologyPaths(Path(home))
    out: list[tuple[str, Path]] = [("holding", paths.holding_db)]
    if paths.ventures.is_dir():
        for d in sorted(paths.ventures.iterdir()):
            if d.is_dir():
                out.append((f"venture:{d.name}", paths.venture_db(d.name)))
    if paths.services.is_dir():
        for d in sorted(paths.services.iterdir()):
            if d.is_dir():
                out.append((f"service:{d.name}", paths.service_db(d.name)))
    return out


def _task_columns(conn: sqlite3.Connection) -> set[str]:
    try:
        return {r[1] for r in conn.execute("PRAGMA table_info(tasks)")}
    except sqlite3.Error:
        return set()


def _starved_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    cols = _task_columns(conn)
    want = [c for c in ("id", "title", "intent", "task_class", "risk", "status",
                        "blocked_reason", "dept_id", "project_ref", "source",
                        "created_at", "updated_at", "parent_id", "stage",
                        "objective_id", "recurring", "process_id") if c in cols]
    if "id" not in want or "status" not in want:
        return []
    try:
        rows = conn.execute(
            f"SELECT {', '.join(want)} FROM tasks WHERE status='needs_input'"
            " AND (blocked_reason LIKE '%approval%'"
            "      OR blocked_reason LIKE '%approve%')"
            " ORDER BY created_at"
        ).fetchall()
    except sqlite3.Error:
        return []
    return [dict(r) for r in rows]


def _task_state(conn: sqlite3.Connection, task_id: str) -> str | None:
    try:
        row = conn.execute(
            "SELECT status FROM tasks WHERE id=?", (task_id,)
        ).fetchone()
        return str(row["status"]) if row else None
    except sqlite3.Error:
        return None


def _classify(
    row: dict[str, Any],
    *,
    conn: sqlite3.Connection,
    lint_error_rules: set[str] | None,
) -> tuple[str, str, dict[str, Any]]:
    """Return (category, reason, evidence)."""
    title = str(row.get("title") or "")
    task_class = str(row.get("task_class") or "")
    risk = str(row.get("risk") or "")
    hay = f"{title} {row.get('blocked_reason') or ''} {row.get('intent') or ''}"
    evidence: dict[str, Any] = {"title": title[:160], "task_class": task_class,
                                "risk": risk}

    # 1. Chair-decision markers win over everything else.
    if risk == "irreversible" or _CHAIR_RE.search(hay):
        return "chair_decision", "governance/authority/objective/external marker", evidence

    # 2. Incident tasks: verify the referenced check before calling it stale.
    if task_class == "incident" or title.lower().startswith("incident:"):
        m = _RUBRIC_RE.search(title)
        if m and lint_error_rules is not None:
            rule = m.group(1)
            evidence["check"] = f"lint rule {rule}"
            if rule not in lint_error_rules:
                evidence["check_result"] = (
                    f"rule {rule} absent from current `holon lint` error set "
                    f"({len(lint_error_rules)} rules still failing)"
                )
                return "archive_stale_candidate", "referenced lint rule no longer fails", evidence
            evidence["check_result"] = f"rule {rule} still failing"
            return "chair_decision", "referenced lint rule still reproduces", evidence
        if _LOOP_FAIL_RE.search(title):
            return "unknown_needs_review", "loop-failure incident; no cheap liveness probe", evidence
        if _BREACH_RE.search(title):
            ref = _TASK_REF_RE.search(title)
            if ref:
                state = _task_state(conn, ref.group(1))
                evidence["referenced_work"] = ref.group(1)
                evidence["referenced_work_status"] = state
                if state in ("done", "closed", "cancelled", "superseded"):
                    return "archive_stale_candidate", (
                        "approval-breach incident; referenced work already terminal "
                        "and Sprint-4 guardrail wall now enforces the boundary"
                    ), evidence
            return "chair_decision", "approval-breach incident needs Chair disposition", evidence
        # Generic incident with no verifiable probe.
        return "unknown_needs_review", "incident without a cheap staleness probe", evidence

    # 3. Routine deterministic work the 4-tier router handles without the Chair.
    if task_class in _ROUTINE_CLASSES or _ROUTINE_TITLE_RE.search(title):
        return "policy_eligible", (
            "routine low/normal-risk non-external work; Sprint-4 router sends "
            "policy_auto/hod today"
        ), evidence

    return "unknown_needs_review", "no deterministic classification rule matched", evidence


def triage_scope(
    db_path: Path,
    scope: str,
    *,
    lint_error_rules: set[str] | None = None,
) -> dict[str, Any]:
    """Classify every starved approval item in ONE shard DB (read-only)."""
    conn = _connect_ro(Path(db_path))
    if conn is None:
        return {"scope": scope, "db": str(db_path), "error": "unreadable",
                "total": 0, "categories": {c: [] for c in TRIAGE_CATEGORIES}}
    try:
        rows = _starved_rows(conn)
        buckets: dict[str, list[dict[str, Any]]] = {c: [] for c in TRIAGE_CATEGORIES}
        for row in rows:
            cat, reason, evidence = _classify(
                row, conn=conn, lint_error_rules=lint_error_rules
            )
            buckets[cat].append({
                "id": row["id"], "reason": reason, **evidence,
                "created_at": row.get("created_at"),
            })
        counts = {c: len(v) for c, v in buckets.items()}
        return {
            "scope": scope,
            "db": str(db_path),
            "total": len(rows),
            "counts": counts,
            "categories": buckets,
        }
    finally:
        conn.close()


def triage_all(
    home: Path | str,
    *,
    scopes: Iterable[str] | None = None,
    lint_error_rules: set[str] | None = None,
) -> dict[str, Any]:
    """Triage every requested shard (default: all shards under home)."""
    wanted = set(scopes or ())
    per_scope = []
    totals = {c: 0 for c in TRIAGE_CATEGORIES}
    grand = 0
    for label, db in shard_dbs(Path(home)):
        short = label.split(":", 1)[-1]
        if wanted and label not in wanted and short not in wanted and "all" not in wanted:
            continue
        res = triage_scope(db, label, lint_error_rules=lint_error_rules)
        per_scope.append(res)
        grand += res.get("total", 0)
        for c in TRIAGE_CATEGORIES:
            totals[c] += len(res["categories"].get(c, []))
    return {
        "home": str(home),
        "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lint_error_rules_provided": lint_error_rules is not None,
        "total_starved": grand,
        "totals": totals,
        "scopes": per_scope,
    }


def manifest_path(home: Path | str) -> Path:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return Path(home) / "var" / "reports" / "triage" / f"approval-triage-{day}.json"


def write_manifest(home: Path | str, result: dict[str, Any]) -> Path:
    path = manifest_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, sort_keys=True, default=str) + "\n",
                    encoding="utf-8")
    return path


def render_text(result: dict[str, Any], *, samples: int = 8) -> str:
    lines = [
        f"approval triage @ {result['evaluated_at']}  total={result['total_starved']}",
        f"  archive_stale_candidate: {result['totals']['archive_stale_candidate']}",
        f"  policy_eligible:         {result['totals']['policy_eligible']}",
        f"  chair_decision:          {result['totals']['chair_decision']}",
        f"  unknown_needs_review:    {result['totals']['unknown_needs_review']}",
    ]
    for scope in result["scopes"]:
        lines.append(f"\n== {scope['scope']} ({scope.get('total', 0)}) ==")
        for cat in TRIAGE_CATEGORIES:
            items = scope["categories"].get(cat, [])
            if not items:
                continue
            ids = ", ".join(i["id"] for i in items[:samples])
            more = f" (+{len(items) - samples} more)" if len(items) > samples else ""
            lines.append(f"  {cat}: {len(items)}  e.g. {ids}{more}")
    lines.append(
        "\nRecommended batch commands (NOT executed — Chair/HOD decides):\n"
        "  archive_stale_candidate -> `holon task cancel <id>` per item (chair)\n"
        "  policy_eligible         -> resubmit/retry so the 4-tier router re-routes "
        "(e.g. `holon task retry <id>`); verify route first\n"
        "  chair_decision          -> surface via `holon plan queue`; no batch command\n"
        "  unknown_needs_review    -> manual review; see manifest"
    )
    return "\n".join(lines)


# ── moot classification ──────────────────────────────────────────────────────

def _parent_status(conn: sqlite3.Connection, parent_id: str) -> str | None:
    """The parent's status, `"__missing__"` when the row is gone, None on error."""
    try:
        row = conn.execute("SELECT status FROM tasks WHERE id=?",
                           (parent_id,)).fetchone()
    except sqlite3.Error:
        return None
    return str(row["status"]) if row else "__missing__"


def _live_references(conn: sqlite3.Connection, task_id: str) -> int:
    """Live (non-terminal) tasks that still reference this one — parents and needs."""
    try:
        children = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE parent_id=?"
            " AND status NOT IN ('done','cancelled','failed')", (task_id,)
        ).fetchone()[0]
        needs = conn.execute(
            "SELECT COUNT(*) FROM task_needs n JOIN tasks t"
            " ON t.id = CASE WHEN n.task_id=? THEN n.needs_id ELSE n.task_id END"
            " WHERE (n.task_id=? OR n.needs_id=?)"
            " AND t.status NOT IN ('done','cancelled','failed')",
            (task_id, task_id, task_id)).fetchone()[0]
        return int(children) + int(needs)
    except sqlite3.Error:
        return -1  # cannot prove zero references -> not moot


def _age_days(created_at: Any, now: datetime) -> float | None:
    try:
        ts = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return (now - ts).total_seconds() / 86400.0
    except (ValueError, TypeError):
        return None


def _moot_classify(
    row: dict[str, Any],
    conn: sqlite3.Connection,
    *,
    lint_error_rules: set[str] | None,
    stale_days: float,
    now: datetime,
) -> tuple[str, str, dict[str, Any]]:
    """(bucket, reason, evidence) — one of MOOT_BUCKETS. Never guesses."""
    title = str(row.get("title") or "")
    task_class = str(row.get("task_class") or "")
    risk = str(row.get("risk") or "")
    # `blocked_reason` is kernel boilerplate ("…raised by kernel", "…for chair"):
    # including it made EVERY starved row match the chair markers and moot_stale_lint
    # could never fire — measured on the live instance 2026-12-21 (563/621 kept).
    # Governance signals live in the title and intent; the reason stays as evidence.
    hay = f"{title} {row.get('intent') or ''}"
    evidence: dict[str, Any] = {"title": title[:160], "task_class": task_class,
                                "risk": risk}

    # 0. The hard NEVER-close set — checked before any moot rule.
    if (risk == "irreversible" or task_class == "objective"
            or row.get("objective_id") or _CHAIR_RE.search(hay)
            or _NEVER_CLOSE_RE.search(hay)
            or str(row.get("source") or "") == "schedule"
            or row.get("recurring")):
        return "kept_for_chair", "governance/external/authority/schedule marker", evidence

    # 1. superseded_terminal_parent: the work this waits under is done/cancelled
    #    or the parent row itself is gone.
    pid = row.get("parent_id")
    if pid:
        pst = _parent_status(conn, str(pid))
        evidence["parent_id"] = str(pid)
        evidence["parent_status"] = pst
        if pst in ("__missing__", "done", "cancelled"):
            return "moot_terminal_parent", (
                "parent work is " + ("deleted" if pst == "__missing__" else pst)
            ), evidence

    # 2. pre_v2_stale_lint: an incident minted for a check that passes today.
    if task_class == "incident" or title.lower().startswith("incident:"):
        m = _RUBRIC_RE.search(title)
        if m and lint_error_rules is not None:
            rule = m.group(1)
            evidence["check"] = f"lint rule {rule}"
            if rule not in lint_error_rules:
                evidence["check_result"] = (
                    f"rule {rule} absent from current `holon lint` error set "
                    f"({len(lint_error_rules)} rules still failing)")
                return "moot_stale_lint", "referenced lint rule no longer fails", evidence
        if _BREACH_RE.search(title):
            ref = _TASK_REF_RE.search(title)
            if ref:
                state = _task_state(conn, ref.group(1))
                evidence["referenced_work"] = ref.group(1)
                evidence["referenced_work_status"] = state
                if state in ("done", "closed", "cancelled", "superseded"):
                    return "moot_terminal_parent", (
                        "approval-breach incident; referenced work already terminal"), evidence

    # 3. age_expired_non_governance: routine, low/normal risk, older than
    #    stale_days, and provably zero live references. Incidents are excluded:
    #    an incident for a still-failing check is a live signal, not routine
    #    paperwork — only `moot_stale_lint` may close one, and only when the
    #    check verifiably passes today.
    is_incident = task_class == "incident" or title.lower().startswith("incident:")
    if risk in ("low", "normal") and not is_incident:
        age = _age_days(row.get("created_at"), now)
        if age is not None and age > stale_days:
            refs = _live_references(conn, str(row["id"]))
            evidence["age_days"] = round(age, 1)
            evidence["live_references"] = refs
            if refs == 0:
                return "moot_aged_routine", (
                    f"aged {age:.0f}d routine work, zero live references"), evidence

    return "unknown", "not provably moot", evidence


def moot_triage_scope(
    db_path: Path,
    scope: str,
    *,
    lint_error_rules: set[str] | None = None,
    stale_days: float = 14.0,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Classify every starved approval row in ONE shard into MOOT_BUCKETS."""
    conn = _connect_ro(Path(db_path))
    if conn is None:
        return {"scope": scope, "db": str(db_path), "error": "unreadable",
                "total": 0, "counts": {c: 0 for c in MOOT_BUCKETS},
                "categories": {c: [] for c in MOOT_BUCKETS}}
    now = now or datetime.now(timezone.utc)
    try:
        rows = _starved_rows(conn)
        buckets: dict[str, list[dict[str, Any]]] = {c: [] for c in MOOT_BUCKETS}
        for row in rows:
            cat, reason, evidence = _moot_classify(
                row, conn, lint_error_rules=lint_error_rules,
                stale_days=stale_days, now=now)
            buckets[cat].append({
                "id": row["id"], "reason": reason, **evidence,
                "created_at": row.get("created_at"),
                "blocked_reason": str(row.get("blocked_reason") or "")[:300],
            })
        counts = {c: len(v) for c, v in buckets.items()}
        return {"scope": scope, "db": str(db_path), "total": len(rows),
                "counts": counts, "categories": buckets}
    finally:
        conn.close()


def moot_triage_all(
    home: Path | str,
    *,
    scopes: Iterable[str] | None = None,
    lint_error_rules: set[str] | None = None,
    stale_days: float = 14.0,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Moot-classify every requested shard (default: all shards under home)."""
    wanted = set(scopes or ())
    per_scope = []
    totals = {c: 0 for c in MOOT_BUCKETS}
    grand = 0
    for label, db in shard_dbs(Path(home)):
        short = label.split(":", 1)[-1]
        if wanted and label not in wanted and short not in wanted and "all" not in wanted:
            continue
        res = moot_triage_scope(db, label, lint_error_rules=lint_error_rules,
                                stale_days=stale_days, now=now)
        per_scope.append(res)
        grand += res.get("total", 0)
        for c in MOOT_BUCKETS:
            totals[c] += len(res["categories"].get(c, []))
    return {
        "home": str(home),
        "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stale_days": stale_days,
        "lint_error_rules_provided": lint_error_rules is not None,
        "total_starved": grand,
        "totals": totals,
        "scopes": per_scope,
    }


def close_moot(
    home: Path | str,
    *,
    scopes: Iterable[str] | None = None,
    lint_error_rules: set[str] | None = None,
    stale_days: float = 14.0,
    apply: bool = False,
    actor: str = "chair",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Cancel every provably-moot starved task — dry-run unless `apply`.

    `--apply` writes, per shard DB, a `tasks.status -> 'cancelled'` update plus a
    hash-chained `events` row (`actor` = the caller, note = `moot:<category>`),
    exactly the shape `Work._set` produces. The manifest records each row's full
    prior state so the batch is reversible by hand. NEVER touches
    `kept_for_chair` or `unknown`.
    """
    from holon.core import db as _db

    result = moot_triage_all(Path(home), scopes=scopes,
                             lint_error_rules=lint_error_rules,
                             stale_days=stale_days, now=now)
    applied: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    if apply:
        for scope in result["scopes"]:
            db_path = Path(scope["db"])
            items = [(c, i) for c in MOOT_CATEGORIES
                     for i in scope["categories"].get(c, [])]
            if not items:
                continue
            conn = _db.connect(db_path)
            try:
                for cat, item in items:
                    tid = item["id"]
                    try:
                        with _db.write_txn(conn):
                            prior = conn.execute(
                                "SELECT status, title FROM tasks WHERE id=?",
                                (tid,)).fetchone()
                            if prior is None or prior["status"] != "needs_input":
                                continue
                            conn.execute(
                                "UPDATE tasks SET status='cancelled', updated_at=?"
                                " WHERE id=?", (_db.now(), tid))
                            _db.log_event(
                                conn, "task", tid, "needs_input", "cancelled",
                                actor,
                                f"moot:{cat} — {item.get('reason', '')}"[:500],
                                trace_id=tid)
                        applied.append({"scope": scope["scope"], "id": tid,
                                        "category": cat,
                                        "prior_status": "needs_input"})
                    except Exception as e:  # one bad row must not stop the batch
                        errors.append({"scope": scope["scope"], "id": tid,
                                       "error": f"{type(e).__name__}: {e}"[:300]})
            finally:
                conn.close()
    result["applied"] = applied
    result["apply_errors"] = errors
    result["apply"] = bool(apply)
    return result


def moot_manifest_path(home: Path | str, *, suffix: str = "") -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return (Path(home) / "var" / "reports" / "triage"
            / f"approval-moot-{stamp}{suffix}.json")


def write_moot_manifest(result: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, sort_keys=True, default=str) + "\n",
                    encoding="utf-8")
    return path


def render_moot_text(result: dict[str, Any], *, samples: int = 8) -> str:
    t = result["totals"]
    lines = [
        f"approval close-moot @ {result['evaluated_at']}  "
        f"({'APPLIED' if result.get('apply') else 'dry-run'})  "
        f"total={result['total_starved']}",
        f"  moot_terminal_parent: {t['moot_terminal_parent']}",
        f"  moot_stale_lint:       {t['moot_stale_lint']}",
        f"  moot_aged_routine:     {t['moot_aged_routine']}",
        f"  kept_for_chair:        {t['kept_for_chair']}",
        f"  unknown:               {t['unknown']}",
    ]
    if result.get("applied"):
        lines.append(f"  applied: {len(result['applied'])} cancelled")
    if result.get("apply_errors"):
        lines.append(f"  apply errors: {len(result['apply_errors'])}")
    for scope in result["scopes"]:
        lines.append(f"\n== {scope['scope']} ({scope.get('total', 0)}) ==")
        for cat in MOOT_BUCKETS:
            items = scope["categories"].get(cat, [])
            if not items:
                continue
            ids = ", ".join(i["id"] for i in items[:samples])
            more = f" (+{len(items) - samples} more)" if len(items) > samples else ""
            lines.append(f"  {cat}: {len(items)}  e.g. {ids}{more}")
    lines.append(
        "\nclose-moot NEVER touches kept_for_chair or unknown. --apply writes "
        "cancelled + hash-chained moot:<category> events (chair only); the JSON "
        "manifest under var/reports/triage/ is the reversal record."
    )
    return "\n".join(lines)


# ── legacy reroute sweep (Wave-3 C.4 / C-15) ────────────────────────────────
#
# The Wave-2 approval backlog (534 `chair_decision` + 73 `unknown` starved
# works) predates the Sprint-4 four-tier router: every plan approval was
# minted to `chair` because the router did not exist. This sweep re-runs
# `autonomy.resolve_plan_approval` — the SAME pure function `submit_plan`
# calls — over each starved work's latest submitted plan, read-only, and
# buckets what the route WOULD be today:
#
#   reroute_policy_auto — the zero-friction lane (contract_scoped/delegated/
#                         autonomous mode, employee author, routine risk,
#                         grade within cap, writes_fingerprint present —
#                         the C-02 guard is inside the router, never bypassed)
#   reroute_hod         — department-governance altitude
#   reroute_ceo        — organization-shape altitude (org creation, kernel,
#                         cross-department)
#   stay_chair         — every chair-held surface the router names
#   unknown            — no plan output, ungraded approval, or a router fault:
#                         a human must look, exactly like the triage bucket
#
# `--apply` (Chair only) touches ONLY approve stages still `ready` — a
# `claimed` row has a live body on it and is left alone, the same rule
# `Kernel.reroute_approvals` follows. It writes the reversal manifest FIRST,
# then retargets `approver` for hod/ceo routes or records the policy_auto
# decision + execute stage exactly as `submit_plan` would have.

REROUTE_BUCKETS: tuple[str, ...] = (
    "reroute_policy_auto", "reroute_hod", "reroute_ceo", "stay_chair", "unknown",
)


def _dept_row(conn: sqlite3.Connection, dept_id: Any) -> dict[str, Any] | None:
    if not dept_id:
        return None
    try:
        r = conn.execute("SELECT id, slug, head_id, status FROM departments WHERE id=?",
                         (str(dept_id),)).fetchone()
        return dict(r) if r else None
    except sqlite3.Error:
        return None


def _executive_head(conn: sqlite3.Connection) -> str | None:
    try:
        r = conn.execute(
            "SELECT head_id FROM departments WHERE slug='executive'").fetchone()
        return r["head_id"] if r else None
    except sqlite3.Error:
        return None


def _authority_cap(conn: sqlite3.Connection, author: str | None,
                   task_class: str | None) -> int | None:
    """The author's approval ceiling for this task class — the same read
    `Org.authority_of` performs (per-class row wins, `*` is the fallback)."""
    if not author:
        return None
    approver = f"emp:{author}"
    try:
        for tc in (task_class, "*"):
            if not tc:
                continue
            r = conn.execute(
                "SELECT max_grade FROM authority WHERE approver=? AND task_class=?",
                (approver, tc)).fetchone()
            if r is not None:
                return int(r["max_grade"])
    except sqlite3.Error:
        return None
    return None


def _author_altitude(conn: sqlite3.Connection, author: str | None) -> str:
    """Best read-only approximation of `plane_bridge.actor_altitude_for`.

    Only a plain active/probation employee who is NOT a head and NOT in the
    executive department may take the zero-friction lane — anything ambiguous
    answers a non-employee altitude, which makes `eligible_actor` false and
    the router fail closed toward hod/chair rather than auto-approving a
    plan whose author's seat could not be proven.
    """
    if not author:
        return "unknown"
    try:
        r = conn.execute(
            "SELECT e.status, e.roles, e.dept_id, d.slug FROM employees e"
            " LEFT JOIN departments d ON d.id = e.dept_id WHERE e.id=?",
            (str(author),)).fetchone()
    except sqlite3.Error:
        return "unknown"
    if r is None or r["status"] not in ("active", "probation"):
        return "unknown"
    try:
        roles = set(json.loads(r["roles"] or "[]"))
    except (TypeError, ValueError):
        roles = set()
    if "head" in roles:
        return "hod"
    if r["slug"] == "executive":
        return "ceo"
    return "emp"


def _latest_plan_body(conn: sqlite3.Connection, work_id: str) -> dict[str, Any] | None:
    """The body of the newest SUBMITTED plan for this work (outputs.kind='plan')."""
    try:
        r = conn.execute(
            "SELECT o.body FROM tasks t JOIN outputs o ON o.task_id = t.id"
            " WHERE t.parent_id=? AND t.stage='plan' AND t.status='done'"
            " ORDER BY t.created_at DESC, t.rowid DESC, o.rowid DESC LIMIT 1",
            (work_id,)).fetchone()
    except sqlite3.Error:
        return None
    if r is None:
        return None
    try:
        body = json.loads(r["body"])
    except (TypeError, ValueError):
        return None
    return body if isinstance(body, dict) else None


def _latest_approve(conn: sqlite3.Connection, work_id: str) -> dict[str, Any] | None:
    try:
        r = conn.execute(
            "SELECT id, status, approver, assignee, grade, outcome,"
            " decision_note, decided_by, created_at FROM tasks"
            " WHERE parent_id=? AND stage='approve'"
            " ORDER BY created_at DESC, rowid DESC LIMIT 1", (work_id,)).fetchone()
        return dict(r) if r else None
    except sqlite3.Error:
        return None


def _autonomy_mode(config: dict[str, Any] | None, home: Path, dept_slug: str | None) -> str:
    """The resolved `[autonomy]` mode for this department. `supervised` is the
    fail-closed default when no config is reachable — under it the router
    never offers policy_auto, so nothing reroutes."""
    from holon.execution import autonomy  # lazy: integrity stays below execution
    cfg = config
    if cfg is None:
        cfg = {}
        try:
            import tomllib
            raw = tomllib.loads((Path(home) / "holon.toml").read_text())
            cfg = {"autonomy": raw.get("autonomy", {}),
                   "authority": raw.get("authority", {})}
        except Exception:
            cfg = {}
    try:
        return str(autonomy.policy(cfg, dept_slug).get("mode") or "")
    except Exception:
        return ""


def _reroute_classify(
    row: dict[str, Any],
    conn: sqlite3.Connection,
    *,
    home: Path,
    config: dict[str, Any] | None,
) -> tuple[str, str, dict[str, Any]]:
    """(bucket, reason, evidence) — one of REROUTE_BUCKETS. Never guesses."""
    from holon.execution import autonomy  # lazy upward edge, like gc's failure import

    work_id = str(row["id"])
    plan = _latest_plan_body(conn, work_id)
    approve = _latest_approve(conn, work_id)
    dept = _dept_row(conn, row.get("dept_id"))
    dept_slug = dept["slug"] if dept else None

    evidence: dict[str, Any] = {
        "title": str(row.get("title") or "")[:160],
        "task_class": str(row.get("task_class") or ""),
        "risk": str(row.get("risk") or ""),
        "dept_slug": dept_slug,
        "blocked_reason": str(row.get("blocked_reason") or "")[:300],
    }
    if approve:
        evidence.update({
            "approve_id": approve["id"], "approve_status": approve["status"],
            "approve_outcome": approve.get("outcome"),
            "current_approver": approve.get("approver"),
            "grade": approve.get("grade"),
        })
    if plan is None:
        return "unknown", "no submitted plan output to route", evidence

    author = plan.get("author")
    evidence.update({
        "plan_kind": plan.get("kind"),
        "plan_author": author,
        "writes": len(plan.get("writes") or []),
        "apply_plan": bool(plan.get("apply")),
        "writes_fingerprint": bool(plan.get("writes_fingerprint")),
        "external_action": bool(plan.get("external_action")
                                or plan.get("external_effects")),
        "process_bound": bool(plan.get("process_id") or row.get("process_id")),
    })
    grade = approve.get("grade") if approve else None
    if grade is None:
        return "unknown", "approval carries no grade (doctor grade.unset owns it)", evidence

    mode = _autonomy_mode(config, home, dept_slug)
    evidence["autonomy_mode"] = mode
    if mode in ("", "supervised"):
        # `_route_plan_approval` returns None under supervised — the kernel
        # never asks the router, so "what it would say today" is: nothing.
        # An unreadable config answers "" and fails closed the same way.
        # Reporting hypothetical hod/ceo routes here would offer --apply a
        # retarget the organization explicitly opted out of.
        return "stay_chair", (f"autonomy mode={mode or 'unresolved'} — the "
                              "4-tier router is off; the minted route stands"), evidence
    try:
        decision = autonomy.resolve_plan_approval({
            "mode": mode, "dept_slug": dept_slug,
            "task": {"task_class": row.get("task_class"), "risk": row.get("risk"),
                     "dept_id": row.get("dept_id"),
                     "objective_id": row.get("objective_id"),
                     "external_action": bool(plan.get("external_action")
                                             or plan.get("external_effects"))},
            "plan": {"kind": plan.get("kind"), "writes": plan.get("writes") or [],
                     "external_effects": plan.get("external_effects"),
                     "external_action": plan.get("external_action"),
                     "apply": plan.get("apply"),
                     "writes_fingerprint": plan.get("writes_fingerprint")},
            "actor_altitude": _author_altitude(conn, author),
            "grade": grade,
            "grade_cap": _authority_cap(conn, author, row.get("task_class")),
            "process_bound": bool(plan.get("process_id") or row.get("process_id")),
            # No live contract verdict is reconstructed for a legacy row: an
            # external action therefore stays Chair business (fail closed).
            "ea": None,
            "spend_usd": float(plan.get("spend_usd") or 0.0),
            "denied_writes": [],
            "dept_domain": True,
        })
    except Exception as exc:
        return "unknown", f"router fault: {type(exc).__name__}: {exc}"[:200], evidence

    evidence["route"] = decision.route
    evidence["policy_rule"] = decision.policy_rule
    evidence["route_reason"] = decision.reason
    if decision.route == "policy_auto":
        if plan.get("apply"):
            # submit_plan's own double-check: an apply plan never takes the
            # zero-friction lane even when the router names it.
            return "stay_chair", "apply plan never takes policy_auto (submit_plan rule)", evidence
        return "reroute_policy_auto", decision.reason, evidence
    if decision.route == "hod":
        return "reroute_hod", decision.reason, evidence
    if decision.route == "ceo":
        return "reroute_ceo", decision.reason, evidence
    return "stay_chair", decision.reason or "chair-held surface", evidence


def reroute_scope(
    db_path: Path,
    scope: str,
    *,
    home: Path,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify every starved approval wait in ONE shard (read-only)."""
    conn = _connect_ro(Path(db_path))
    if conn is None:
        return {"scope": scope, "db": str(db_path), "error": "unreadable",
                "total": 0, "counts": {c: 0 for c in REROUTE_BUCKETS},
                "categories": {c: [] for c in REROUTE_BUCKETS}}
    try:
        rows = _starved_rows(conn)
        buckets: dict[str, list[dict[str, Any]]] = {c: [] for c in REROUTE_BUCKETS}
        for row in rows:
            cat, reason, evidence = _reroute_classify(
                row, conn, home=Path(home), config=config)
            buckets[cat].append({
                "id": row["id"], "reason": reason, **evidence,
                "created_at": row.get("created_at"),
                "dept_id": row.get("dept_id"),
            })
        counts = {c: len(v) for c, v in buckets.items()}
        return {"scope": scope, "db": str(db_path), "total": len(rows),
                "counts": counts, "categories": buckets}
    finally:
        conn.close()


def reroute_all(
    home: Path | str,
    *,
    scopes: Iterable[str] | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Reroute-classify every requested shard (default: all under home)."""
    wanted = set(scopes or ())
    per_scope = []
    totals = {c: 0 for c in REROUTE_BUCKETS}
    grand = 0
    for label, db in shard_dbs(Path(home)):
        short = label.split(":", 1)[-1]
        if wanted and label not in wanted and short not in wanted and "all" not in wanted:
            continue
        res = reroute_scope(db, label, home=Path(home), config=config)
        per_scope.append(res)
        grand += res.get("total", 0)
        for c in REROUTE_BUCKETS:
            totals[c] += len(res["categories"].get(c, []))
    return {
        "home": str(home),
        "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_starved": grand,
        "totals": totals,
        "scopes": per_scope,
    }


def reroute_manifest_path(home: Path | str, *, suffix: str = "") -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return (Path(home) / "var" / "reports" / "triage"
            / f"approval-reroute-{stamp}{suffix}.json")


def write_reroute_manifest(result: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, sort_keys=True, default=str) + "\n",
                    encoding="utf-8")
    return path


def render_reroute_text(result: dict[str, Any], *, samples: int = 8) -> str:
    t = result["totals"]
    lines = [
        f"approval reroute-legacy @ {result['evaluated_at']}  "
        f"({'APPLIED' if result.get('apply') else 'dry-run'})  "
        f"total={result['total_starved']}",
        f"  reroute_policy_auto: {t['reroute_policy_auto']}",
        f"  reroute_hod:         {t['reroute_hod']}",
        f"  reroute_ceo:         {t['reroute_ceo']}",
        f"  stay_chair:          {t['stay_chair']}",
        f"  unknown:             {t['unknown']}",
    ]
    actionable = sum(
        1 for s in result["scopes"] for c in ("reroute_policy_auto", "reroute_hod", "reroute_ceo")
        for i in s["categories"].get(c, [])
        if i.get("approve_status") == "ready")
    lines.append(f"  actionable now (ready approval stage): {actionable}")
    if result.get("applied"):
        lines.append(f"  applied: {len(result['applied'])} approval(s) re-routed")
    if result.get("skipped"):
        lines.append(f"  skipped: {len(result['skipped'])} (state moved since classify)")
    if result.get("apply_errors"):
        lines.append(f"  apply errors: {len(result['apply_errors'])}")
    for scope in result["scopes"]:
        lines.append(f"\n== {scope['scope']} ({scope.get('total', 0)}) ==")
        for cat in REROUTE_BUCKETS:
            items = scope["categories"].get(cat, [])
            if not items:
                continue
            ids = ", ".join(i["id"] for i in items[:samples])
            more = f" (+{len(items) - samples} more)" if len(items) > samples else ""
            lines.append(f"  {cat}: {len(items)}  e.g. {ids}{more}")
    lines.append(
        "\nreroute-legacy re-runs the Sprint-4 router read-only over each starved "
        "work's latest plan. --apply (chair only) retargets READY approve stages "
        "(hod/ceo approver, or the policy_auto decision + execute stage); claimed "
        "approvals and works with no live approval are never touched. The JSON "
        "manifest under var/reports/triage/ is the reversal record."
    )
    return "\n".join(lines)


def _apply_one_reroute(conn: sqlite3.Connection, db_path: Path, scope_label: str,
                       item: dict[str, Any], actor: str) -> dict[str, Any]:
    """One approve-stage mutation inside the caller's transaction. Returns the
    applied record; raises on any inconsistency (the caller isolates per row)."""
    from holon.core import db as _db
    from holon.core.ids import new_id

    approve_id = item["approve_id"]
    a = conn.execute(
        "SELECT id, parent_id, status, approver, grade, task_class, dept_id,"
        " root_id, depth, requested_by, title, intent, acceptance, project_ref,"
        " workdir, priority, risk, max_attempts, lane, assignee"
        " FROM tasks WHERE id=?", (approve_id,)).fetchone()
    if a is None or a["status"] != "ready":
        return {"skipped": f"approve {approve_id} is "
                f"{a['status'] if a else 'gone'}, not ready"}
    work = conn.execute(
        "SELECT * FROM tasks WHERE id=?", (a["parent_id"],)).fetchone()
    if work is None:
        raise ValueError(f"work {a['parent_id']} missing")

    bucket = item.get("_bucket")

    if bucket == "reroute_policy_auto":
        plan = _latest_plan_body(conn, str(work["id"])) or {}
        note = (f"{item.get('policy_rule') or 'policy_auto'}: "
                f"{item.get('route_reason') or 'routine owned-process work'} "
                "(reroute-legacy sweep)")[:500]
        conn.execute(
            "UPDATE tasks SET status='done', outcome='approve',"
            " decided_by='policy:process_autonomy', decided_at=?,"
            " decision_note=?, updated_at=? WHERE id=?",
            (_db.now(), note, _db.now(), approve_id))
        _db.log_event(conn, "task", approve_id, "ready", "done", actor, note,
                      trace_id=str(work["root_id"] or work["id"]))
        # the execute stage `submit_plan` would have minted beside it
        n = conn.execute(
            "SELECT count(*) FROM tasks WHERE parent_id=? AND stage='execute'",
            (work["id"],)).fetchone()[0] + 1
        sid = new_id("task")
        ts = _db.now()
        conn.execute(
            "INSERT INTO tasks (id, root_id, parent_id, depth, stage, dept_id,"
            " assignee, approver, requested_by, source, title, intent,"
            " acceptance, task_class, project_ref, workdir, priority, risk,"
            " status, attempt, max_attempts, created_at, updated_at, lane)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, work["root_id"], work["id"], (work["depth"] or 0) + 1, "execute",
             work["dept_id"],
             plan.get("assignee") or work["assignee"], None,
             work["requested_by"], "kernel",
             f"execute{'#' + str(n) if n > 1 else ''}: {work['title']}",
             work["intent"], work["acceptance"], work["task_class"],
             work["project_ref"], work["workdir"], work["priority"],
             work["risk"], "ready", 1, work["max_attempts"], ts, ts,
             work["lane"]))
        conn.execute("INSERT INTO task_needs VALUES (?,?)", (sid, approve_id))
        _db.log_event(conn, "task", sid, None, "ready", actor,
                      f"execute stage of {work['id']} (reroute-legacy)",
                      trace_id=str(work["root_id"] or work["id"]))
        return {"approve_id": approve_id, "action": "policy_auto",
                "execute_stage": sid, "prior": {"status": "ready",
                "approver": a["approver"], "grade": a["grade"]}}

    # hod / ceo: retarget the approver, exactly `_reroute_ready`'s write shape
    if bucket == "reroute_hod":
        dept = _dept_row(conn, work["dept_id"])
        target_emp = dept["head_id"] if dept else None
    else:
        target_emp = _executive_head(conn)
    if not target_emp:
        return {"skipped": f"no {bucket} seat resolvable in this shard"}
    new_approver = f"emp:{target_emp}"
    if new_approver == a["approver"]:
        return {"skipped": "already routed there"}
    conn.execute("UPDATE tasks SET approver=?, assignee=?, updated_at=? WHERE id=?",
                 (new_approver, target_emp, _db.now(), approve_id))
    _db.log_event(conn, "task", approve_id, a["approver"], new_approver, actor,
                  f"reroute-legacy {bucket}: {item.get('route_reason', '')}"[:500],
                  trace_id=str(work["root_id"] or work["id"]))
    return {"approve_id": approve_id, "action": bucket,
            "from": a["approver"], "to": new_approver, "grade": a["grade"],
            "prior": {"status": "ready", "approver": a["approver"],
                      "grade": a["grade"]}}


def apply_reroute(home: Path | str, result: dict[str, Any], *,
                  actor: str = "chair") -> dict[str, Any]:
    """Perform the reroute for every actionable row. The caller MUST have
    written the reversal manifest already — this function mutates shard DBs.

    Only `ready` approve stages move: `claimed` rows have a live body on them
    (the `Kernel.reroute_approvals` rule), and works whose latest approval is
    already decided have nothing to re-route — they need a fresh plan, which
    is the ordinary pipeline's job, not this sweep's.
    """
    from holon.core import db as _db

    applied: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for scope in result["scopes"]:
        db_path = Path(scope["db"])
        candidates = []
        for bucket in ("reroute_policy_auto", "reroute_hod", "reroute_ceo"):
            for item in scope["categories"].get(bucket, []):
                if item.get("approve_status") == "ready" and item.get("approve_id"):
                    candidates.append((bucket, item))
        if not candidates:
            continue
        conn = _db.connect(db_path)
        try:
            for bucket, item in candidates:
                it = dict(item)
                it["_bucket"] = bucket
                try:
                    with _db.write_txn(conn):
                        rec = _apply_one_reroute(conn, db_path, scope["scope"], it, actor)
                    rec.update({"scope": scope["scope"], "work_id": item["id"],
                                "bucket": bucket})
                    (skipped if "skipped" in rec else applied).append(rec)
                except Exception as e:  # one bad row must not stop the batch
                    errors.append({"scope": scope["scope"], "work_id": item["id"],
                                   "bucket": bucket,
                                   "error": f"{type(e).__name__}: {e}"[:300]})
        finally:
            conn.close()
    result["applied"] = applied
    result["skipped"] = skipped
    result["apply_errors"] = errors
    result["apply"] = True
    return result


__all__ = [
    "MOOT_BUCKETS",
    "MOOT_CATEGORIES",
    "REROUTE_BUCKETS",
    "TRIAGE_CATEGORIES",
    "apply_reroute",
    "close_moot",
    "manifest_path",
    "moot_manifest_path",
    "moot_triage_all",
    "moot_triage_scope",
    "render_moot_text",
    "render_reroute_text",
    "render_text",
    "reroute_all",
    "reroute_manifest_path",
    "reroute_scope",
    "shard_dbs",
    "triage_all",
    "triage_scope",
    "write_manifest",
    "write_moot_manifest",
    "write_reroute_manifest",
]
