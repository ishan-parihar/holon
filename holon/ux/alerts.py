"""The shared alert bus: one `AlertItem` schema every surface renders.

Sprint 7 Task 7.1. Before this module the estate had three divergent alert
projections — the Telegram governance feed (`adapters/telegram/
governance_alerts.py`, event-dict shaped), the web console's page builders, and
nothing at all for `holon enter` sessions or guardrail quarantines. This is the
canonical read model: `collect_alerts` walks the shard DBs, the session ledger
and the quarantine tree read-only and emits deterministic-id `AlertItem`s, so
the SSE stream, the `/api/v1/alerts` endpoint and the Telegram adapter can
never disagree about what needs the Chair.

Deterministic IDs are the dedup contract: `approval:<scope>:<task_id>`,
`objective:<scope>:<oid>:<state>`, `contract:<scope>:<cid>:<state>`,
`guardrail:<session_id>:<idx>`, `mode_drift:<scope>:<process_id>`,
`evolution:<scope>:<counter>`, `service_health:<unit>`,
`orphan_automation:<scope>:<id>`. An item that persists keeps its id across
polls; an item that clears simply stops being emitted — SSE reconnects replay
by id, never by position, so nothing duplicates.

Stdlib only (law 1); no harness is named here (law 2).
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

from holon.core.db import now
from holon.core.topology import TopologyPaths, layout_mode

__all__ = [
    "ALERT_CATEGORIES", "ALERT_SEVERITIES", "AlertItem",
    "collect_alerts", "alerts_since", "load_sessions", "iter_shard_dbs",
]

ALERT_SEVERITIES = ("critical", "high", "medium", "low")
ALERT_CATEGORIES = (
    "approval", "objective", "contract", "guardrail_breach", "mode_drift",
    "evolution", "service_health", "orphan_automation",
)

# How far back `collect_alerts` looks when the caller gives no cursor. Alerts
# are state projections, not an event log: a draft OB-* from last month still
# needs the Chair, so the window is generous and `since_ts` narrows it.
_DEFAULT_SINCE_DAYS = 30


@dataclass(frozen=True)
class AlertItem:
    """One thing that needs (or recently needed) the Chair's attention."""

    id: str
    ts: str
    severity: str            # ALERT_SEVERITIES
    category: str            # ALERT_CATEGORIES
    scope: str               # "holding" | "venture:<slug>" | "service:<slug>"
    title: str
    detail: str = ""
    source: str = ""         # "shard:<db>" | "sessions" | "quarantine" | "config"
    objective_id: str = ""
    process_id: str = ""
    action_verb: str = ""    # ux act verb or CLI hint, e.g. "plan approve"
    action_target: str = ""
    requires_chair: bool = True
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def as_event(self) -> dict[str, Any]:
        """The neutral event-dict shape `governance_alerts.classify_alert`
        consumes — the Telegram adapter's input contract, kept identical so
        both surfaces classify the same item the same way."""
        return {
            "kind": self.category,
            "severity": self.severity,
            "scope": self.scope,
            "title": self.title,
            "summary": self.detail or self.title,
            "source": self.source,
            "alert_id": self.id,
            "objective_id": self.objective_id,
            "process_id": self.process_id,
            "action_verb": self.action_verb,
            "action_target": self.action_target,
            "requires_chair": self.requires_chair,
            "ts": self.ts,
        }


def _clip(text: Any, n: int = 240) -> str:
    return " ".join(str(text or "").split())[:n]


def iter_shard_dbs(home: Path | str) -> list[tuple[str, Path]]:
    """(scope_label, db_path) for holding + every venture/service shard —
    the same discovery `approval_triage.shard_dbs` performs, re-exported here
    so the alert bus has one import surface."""
    from holon.integrity.approval_triage import shard_dbs
    return shard_dbs(home)


def _connect_ro(db_path: Path) -> sqlite3.Connection | None:
    if not db_path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True,
                               timeout=10)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error:
        return None


def load_sessions(home: Path | str, *, limit: int = 500) -> list[dict[str, Any]]:
    """Tail of `$HOLON_HOME/var/sessions/sessions.jsonl`, oldest→newest."""
    path = Path(home) / "var" / "sessions" / "sessions.jsonl"
    if not path.is_file():
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    out: list[dict[str, Any]] = []
    for line in lines[-limit:]:
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def _approval_alerts(scope: str, conn: sqlite3.Connection,
                     source: str) -> list[AlertItem]:
    out: list[AlertItem] = []
    try:
        rows = conn.execute(
            "SELECT a.id, a.grade, a.approver, a.created_at, w.id AS work_id,"
            " w.title, w.task_class, w.risk FROM tasks a"
            " JOIN tasks w ON w.id=a.parent_id"
            " WHERE a.stage='approve' AND a.status='ready'"
            " ORDER BY a.created_at").fetchall()
    except sqlite3.Error:
        return out
    for r in rows:
        out.append(AlertItem(
            id=f"approval:{scope}:{r['id']}",
            ts=str(r["created_at"] or now()),
            severity="high" if (r["grade"] or 0) >= 3 or r["approver"] == "chair"
                      else "medium",
            category="approval", scope=scope,
            title=f"Approval ready: {_clip(r['title'], 80)}",
            detail=f"grade={r['grade']} approver={r['approver']} "
                   f"class={r['task_class']} risk={r['risk']}",
            source=source,
            action_verb="plan approve", action_target=str(r["id"]),
        ))
    return out


def _objective_alerts(scope: str, conn: sqlite3.Connection,
                      source: str) -> list[AlertItem]:
    out: list[AlertItem] = []
    try:
        rows = conn.execute(
            "SELECT id, title, status, blocked_reason, created_at"
            " FROM tasks WHERE task_class='objective'"
            " AND status IN ('open','needs_input','blocked')"
            " ORDER BY created_at").fetchall()
    except sqlite3.Error:
        return out
    for r in rows:
        status = str(r["status"] or "open")
        sev = "medium" if status == "open" else "high"
        out.append(AlertItem(
            id=f"objective:{scope}:{r['id']}:{status}",
            ts=str(r["created_at"] or now()),
            severity=sev, category="objective", scope=scope,
            title=f"Objective {status}: {_clip(r['title'], 80)}",
            detail=_clip(r["blocked_reason"], 160),
            source=source, objective_id=str(r["id"]),
            action_verb="board list", action_target=str(r["id"]),
        ))
    return out


def _contract_alerts(scope: str, repo: Path | None,
                     source: str) -> list[AlertItem]:
    """Draft/drifted EA-* clauses for one repo scope (file-based, not shard)."""
    if repo is None or not repo.is_dir():
        return []
    contract = repo / "external_actions.contract.toml"
    if not contract.is_file():
        return []
    out: list[AlertItem] = []
    try:
        import tomllib
        from holon.planes.governance import contracts as _contracts
        doc = _contracts.load_contract(contract)
        clauses = doc.get("clauses") or []
    except Exception:
        return out
    for cl in clauses:
        if not isinstance(cl, dict):
            continue
        cid = str(cl.get("id") or "")
        status = str(cl.get("status") or "draft")
        entry = str(cl.get("entrypoint") or "")
        live_sha = ""
        if entry:
            try:
                live_sha = _contracts.compute_entry_sha256(repo, entry)
            except Exception:
                live_sha = ""
        pinned = str(cl.get("entry_sha256") or cl.get("sha256") or "")
        drifted = bool(pinned and live_sha and pinned != live_sha)
        if status == "active" and drifted:
            out.append(AlertItem(
                id=f"contract:{scope}:{cid}:drift",
                ts=str(cl.get("updated_at") or cl.get("signed_at") or now()),
                severity="critical", category="contract", scope=scope,
                title=f"EA clause drifted: {cid}",
                detail=f"pinned {pinned[:12]} != live {live_sha[:12]} "
                       f"on {entry}",
                source=source, action_verb="permit show",
                action_target=f"{scope}:{cid}",
            ))
        elif status == "draft":
            out.append(AlertItem(
                id=f"contract:{scope}:{cid}:draft",
                ts=str(cl.get("updated_at") or cl.get("created_at") or now()),
                severity="medium", category="contract", scope=scope,
                title=f"EA clause awaiting signature: {cid}",
                detail=_clip(cl.get("summary") or cl.get("purpose") or "", 160),
                source=source, action_verb="permit list",
                action_target=f"{scope}:{cid}",
            ))
    return out


def _mode_drift_alerts(scope: str, conn: sqlite3.Connection,
                       source: str) -> list[AlertItem]:
    """PR-* processes whose declared mode and observed lane diverge."""
    out: list[AlertItem] = []
    try:
        rows = conn.execute(
            "SELECT t.project_ref, t.lane, count(*) AS n FROM runs r"
            " JOIN tasks t ON t.id=r.task_id"
            " WHERE t.project_ref IS NOT NULL AND t.project_ref != ''"
            " GROUP BY t.project_ref, t.lane").fetchall()
    except sqlite3.Error:
        return out
    by_proc: dict[str, set] = {}
    for r in rows:
        by_proc.setdefault(str(r["project_ref"]), set()).add(str(r["lane"] or ""))
    for proc, lanes in sorted(by_proc.items()):
        agentic = {l for l in lanes if l in ("full", "agentic")}
        script = {l for l in lanes if l == "script"}
        if agentic and script:
            out.append(AlertItem(
                id=f"mode_drift:{scope}:{proc}",
                ts=now(), severity="medium", category="mode_drift",
                scope=scope,
                title=f"Mode drift: {proc} ran both script and agentic lanes",
                detail=f"lanes={sorted(lanes)}",
                source=source, process_id=proc,
                action_verb="process report", action_target=proc,
            ))
    return out


def _evolution_alerts(scope: str, home: Path, db_path: Path,
                      source: str) -> list[AlertItem]:
    """N-ops counters at their `*_every_ops` review threshold."""
    out: list[AlertItem] = []
    try:
        from holon.planes.platform.control_config import load_control_config
        cfg, _errs = load_control_config(home / "holon.toml")
        evo = cfg.get("evolution") or {}
        thresholds = {
            "emp": int(evo.get("emp_every_ops") or evo.get("emp_ops_n") or 10),
            "hod": int(evo.get("hod_every_ops") or evo.get("hod_ops_n") or 25),
            "ceo": int(evo.get("ceo_every_ops") or evo.get("ceo_ops_n") or 50),
        }
    except Exception:
        return out
    conn = _connect_ro(db_path)
    if conn is None:
        return out
    try:
        for tier, threshold in thresholds.items():
            if threshold <= 0:
                continue
            key = f"evo_ops:{tier}:{scope}"
            try:
                row = conn.execute(
                    "SELECT value FROM settings WHERE key=?", (key,)).fetchone()
                ops = int(json.loads(row["value"]).get("ops", 0)) if row else 0
            except (sqlite3.Error, ValueError, TypeError):
                ops = 0
            if ops and ops % threshold == 0:
                out.append(AlertItem(
                    id=f"evolution:{scope}:{tier}:{ops}",
                    ts=now(), severity="low", category="evolution", scope=scope,
                    title=f"{tier.upper()} N-ops review due ({ops}/{threshold})",
                    detail=f"tier={tier} ops_since_review={ops}",
                    source=source, action_verb="evolve status",
                    action_target=scope,
                ))
    finally:
        conn.close()
    return out


def _guardrail_alerts(home: Path, since_ts: str | None) -> list[AlertItem]:
    """`holon enter` sessions that breached the guardrail wall + quarantine hits."""
    out: list[AlertItem] = []
    for rec in load_sessions(home):
        breaches = rec.get("guardrail_breaches") or []
        if not breaches:
            continue
        sid = str(rec.get("session_id") or "unknown")
        scope = str(rec.get("scope") or "holding")
        ts = str(rec.get("ended_at") or rec.get("started_at") or now())
        if since_ts and ts < since_ts:
            continue
        for i, b in enumerate(breaches[:20]):
            out.append(AlertItem(
                id=f"guardrail:{sid}:{i}",
                ts=ts, severity="critical", category="guardrail_breach",
                scope=scope,
                title=f"Guardrail breach in session {sid}: "
                      f"{_clip((b or {}).get('path') if isinstance(b, dict) else b, 80)}",
                detail=_clip(json.dumps(b, default=str) if isinstance(b, dict) else b, 200),
                source="sessions",
                process_id=str(rec.get("process") or ""),
                action_verb="holon sessions", action_target=sid,
            ))
    qroot = Path(home) / "var" / "quarantine" / "guardrail-breaches"
    if qroot.is_dir():
        for qdir in sorted(qroot.iterdir()):
            if not qdir.is_dir():
                continue
            try:
                qts = time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                    time.gmtime(qdir.stat().st_mtime))
            except OSError:
                qts = now()
            if since_ts and qts < since_ts:
                continue
            files = [p for p in qdir.rglob("*") if p.is_file()]
            out.append(AlertItem(
                id=f"guardrail:quarantine:{qdir.name}",
                ts=qts, severity="high", category="guardrail_breach",
                scope="holding",
                title=f"Quarantined guardrail artifacts: {qdir.name}",
                detail=f"{len(files)} file(s) under var/quarantine/guardrail-breaches/",
                source="quarantine", action_verb="holon sessions",
                action_target=qdir.name,
            ))
    return out


def _service_health_alerts(home: Path) -> list[AlertItem]:
    """Supervisor-reported failed units → service_health alerts (read-only)."""
    out: list[AlertItem] = []
    state = Path(home) / "var" / "supervisor" / "services.json"
    candidates = [state]
    lock_dir = Path(home) / "var" / "locks"
    if lock_dir.is_dir():
        candidates += sorted(lock_dir.glob("service-*.json"))[:20]
    seen: set[str] = set()
    for path in candidates:
        if not path.is_file():
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rows = doc if isinstance(doc, list) else [doc]
        for row in rows:
            if not isinstance(row, dict):
                continue
            sid = str(row.get("id") or row.get("service") or path.stem)
            status = str(row.get("status") or row.get("state") or "").lower()
            if sid in seen or status in ("running", "ok", "active", ""):
                continue
            seen.add(sid)
            out.append(AlertItem(
                id=f"service_health:{sid}:{status or 'unknown'}",
                ts=str(row.get("at") or row.get("updated_at") or now()),
                severity="high" if status in ("failed", "crashed") else "medium",
                category="service_health", scope="holding",
                title=f"Service {sid} is {status or 'unhealthy'}",
                detail=_clip(row.get("detail") or row.get("last_error") or "", 160),
                source="supervisor", action_verb="holon status",
                action_target=sid,
            ))
    return out


def _orphan_automation_alerts(scope: str, conn: sqlite3.Connection,
                              source: str) -> list[AlertItem]:
    """Adopted automations whose schedule/employee no longer exists."""
    out: list[AlertItem] = []
    try:
        rows = conn.execute(
            "SELECT id, name, status, config FROM adopted_automations"
            " WHERE status NOT IN ('retired','removed')").fetchall()
    except sqlite3.Error:
        return out
    for r in rows:
        cfg = {}
        try:
            cfg = json.loads(r["config"] or "{}")
        except (ValueError, TypeError):
            pass
        sched = str(cfg.get("schedule_id") or cfg.get("cron") or "")
        if not sched:
            continue
        try:
            hit = conn.execute(
                "SELECT 1 FROM schedules WHERE id=?", (sched,)).fetchone()
        except sqlite3.Error:
            hit = None
        if hit is None:
            out.append(AlertItem(
                id=f"orphan_automation:{scope}:{r['id']}",
                ts=now(), severity="medium", category="orphan_automation",
                scope=scope,
                title=f"Orphan automation: {_clip(r['name'], 70)}",
                detail=f"schedule {sched} no longer exists",
                source=source, action_verb="evolve status",
                action_target=str(r["id"]),
            ))
    return out


def collect_alerts(home: Path | str, *, pool=None, since_ts: str | None = None,
                   limit: int = 200) -> list[AlertItem]:
    """The estate's current attention set, deduplicated by deterministic id.

    Read-only across every shard DB, the session ledger and quarantine trees.
    `pool` is accepted for API symmetry with other projections (unused today —
    shard DBs are opened `mode=ro` directly). `since_ts` (ISO-8601) drops items
    older than the cursor; `limit` caps the returned list after severity sort.
    """
    root = Path(home)
    if layout_mode(root) != "multi_repo":
        return []
    since = since_ts
    if since is None:
        # State projections ignore age for most categories; only session and
        # quarantine items are time-filtered, defaulting to 30 days.
        from datetime import datetime, timedelta, timezone
        since = (datetime.now(timezone.utc)
                 - timedelta(days=_DEFAULT_SINCE_DAYS)).strftime(
                     "%Y-%m-%dT%H:%M:%SZ")

    tp = TopologyPaths(root)
    repo_for_scope: dict[str, Path | None] = {"holding": tp.holding}
    if tp.ventures.is_dir():
        for d in sorted(tp.ventures.iterdir()):
            if d.is_dir():
                repo_for_scope[f"venture:{d.name}"] = d
    if tp.services.is_dir():
        for d in sorted(tp.services.iterdir()):
            if d.is_dir():
                repo_for_scope[f"service:{d.name}"] = d

    out: list[AlertItem] = []
    for scope, db_path in iter_shard_dbs(root):
        source = f"shard:{db_path.name}"
        conn = _connect_ro(db_path)
        if conn is None:
            continue
        try:
            out.extend(_approval_alerts(scope, conn, source))
            out.extend(_objective_alerts(scope, conn, source))
            out.extend(_mode_drift_alerts(scope, conn, source))
            out.extend(_orphan_automation_alerts(scope, conn, source))
        finally:
            conn.close()
        out.extend(_contract_alerts(scope, repo_for_scope.get(scope), source))
        out.extend(_evolution_alerts(scope, root, db_path, source))

    out.extend(_guardrail_alerts(root, since))
    out.extend(_service_health_alerts(root))

    # Deterministic dedup: same id → keep the first (they are state projections,
    # so duplicates can only come from overlapping collectors).
    seen: set[str] = set()
    deduped: list[AlertItem] = []
    for item in out:
        if item.id in seen:
            continue
        seen.add(item.id)
        deduped.append(item)

    sev_rank = {s: i for i, s in enumerate(ALERT_SEVERITIES)}
    deduped.sort(key=lambda a: (sev_rank.get(a.severity, 9), a.ts, a.id))
    return deduped[: max(1, int(limit))]


def alerts_since(home: Path | str, since_id: str | None = None,
                 limit: int = 200) -> list[AlertItem]:
    """Alerts for SSE resume: everything, with the caller filtering by cursor.

    `since_id` names the last-seen alert id; replay returns items whose id sorts
    after it in (ts, id) order — the same ordering `collect_alerts` emits.
    """
    items = collect_alerts(home, limit=max(limit * 4, 400))
    if not since_id:
        return items[:limit]
    idx = next((i for i, a in enumerate(items) if a.id == since_id), None)
    if idx is None:
        return items[:limit]
    return items[idx + 1: idx + 1 + limit]
