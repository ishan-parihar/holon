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


def _starved_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    try:
        rows = conn.execute(
            "SELECT id, title, intent, task_class, risk, status, blocked_reason,"
            " dept_id, project_ref, source, created_at, updated_at"
            " FROM tasks WHERE status='needs_input'"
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


__all__ = [
    "TRIAGE_CATEGORIES",
    "manifest_path",
    "render_text",
    "shard_dbs",
    "triage_all",
    "triage_scope",
    "write_manifest",
]
