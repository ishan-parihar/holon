"""The UX read projections: `pulse`, `inbox`, `dept_scorecard`, `evolution`, `trace`.

Every function takes the Kernel and returns plain JSON-shaped data. Nothing here
writes: the commands that expose them are `readonly=True`, so a surface asking
"what needs me" can never be the thing that mutates what it reports (the same
rule `observe` keeps — a diagnostic must never be the thing that mutates what
it diagnoses).

The one slow read is `doctor`: its full pass measured ~30 s on a live instance,
so `pulse` serves a TTL-cached summary (`[ux] doctor_cache_ttl_s`, default 20 s)
held in `$HOLON_HOME/runtime/ux/doctor.json` — a file, not the database, so the
cache is legal under `--mode ro` and shared by every process on the instance.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.core import vocab
from holon.core.db import now

# The message kinds a Chair inbox surfaces — `digest.CHAIR_MESSAGE_KINDS`, the
# same set `pending_messages` and the post-send ack use, so the inbox, the
# briefing and the notify cursor can never disagree about what counts as mail
# addressed to the Chair (the defect that hid 21 unacked dm/proposal rows).
from holon.execution.digest import CHAIR_MESSAGE_KINDS  # noqa: E402

# What resolves each message kind from a surface. A `question`/`request` wants
# an answer in its thread; a `dm`/`proposal` wants acknowledgement (a reply is
# still possible — `msg reply` works on any message id).
_MESSAGE_VERB = {"question": "msg reply", "request": "msg reply",
                 "dm": "msg ack", "proposal": "msg ack"}


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _parse_ts(text) -> datetime | None:
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _age_h(ts, now_dt: datetime | None = None) -> float | None:
    dt = _parse_ts(ts)
    if dt is None:
        return None
    ref = now_dt or datetime.now(timezone.utc)
    return round(max(0.0, (ref - dt).total_seconds()) / 3600.0, 2)


def _dept_slugs(k) -> dict:
    try:
        return {r["id"]: r["slug"] for r in k.wconn.execute(
            "SELECT id, slug FROM departments")}
    except Exception:
        return {}


def _q(k, sql: str, args=()) -> list[dict]:
    return [dict(r) for r in k.wconn.execute(sql, args).fetchall()]


def _one(k, sql: str, args=()) -> int:
    row = k.wconn.execute(sql, args).fetchone()
    return int(row[0]) if row else 0


# ── pulse ────────────────────────────────────────────────────────────────────

def _doctor_cache_path(k) -> Path:
    return Path(k.home.runtime_dir) / "ux" / "doctor.json"


def _doctor_summary(k, *, fresh: bool = False) -> dict:
    """The doctor pass, TTL-cached. The full run is ~30 s; a surface refresh must
    not pay it every time. The cache is a file under runtime/ so `--mode ro`
    kernels share it and no database is written.

    `fresh=False` (the surface default) serves an EXPIRED cache stale instead
    of re-running the pass inside a read — the refresh belongs to a writer
    (`holon doctor` without `--mode ro`, or the heartbeat). UX Wave 2 measured
    `ux pulse` at 11 s on the live web console: the cache had expired, so the
    first pulse paid the whole ~30 s pass. A cold start (no cache file at all)
    still runs once and populates it — that is the Wave-1 contract the
    `test_doctor_summary_is_ttl_cached` guard pins — and `doctor_cache_ttl_s
    = 0` always runs fresh. The web console passes `--fresh-doctor` only on
    its explicit Refresh path, never on a page load."""
    cfg_ttl = float((k.config.get("ux") or {}).get("doctor_cache_ttl_s", 20) or 0)
    path = _doctor_cache_path(k)
    cached = None
    try:
        cached = json.loads(path.read_text())
        age = time.time() - float(cached.get("at") or 0)
        if cfg_ttl > 0 and age < cfg_ttl:
            return {**cached["summary"], "cached": True, "age_s": round(age, 1)}
    except (OSError, ValueError, KeyError, TypeError):
        cached = None
    if not fresh and cfg_ttl > 0:
        if cached and isinstance(cached.get("summary"), dict):
            return {**cached["summary"], "cached": True,
                    "age_s": round(time.time() - float(cached.get("at") or 0), 1),
                    "stale": True}
        # No cache file at all (cold start): fall through and run once to
        # populate it — the Wave-1 contract. An expired-but-present cache
        # above is served stale instead of paying the pass in a read.
    from holon.integrity import doctor
    findings = doctor.run(k)
    errors = [f for f in findings if f.get("severity") == "error"]
    summary = {
        "errors": len(errors),
        "warnings": len(findings) - len(errors),
        "checks": [f.get("check") for f in errors[:12]],
        "at": _iso(datetime.now(timezone.utc)),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"at": time.time(), "summary": summary}))
        tmp.replace(path)
    except OSError:
        pass
    return {**summary, "cached": False, "age_s": 0.0}


def pulse(k, *, fresh_doctor: bool = False) -> dict:
    """One reconciled operator health summary.

    `needs_you` is the single number every surface was computing differently
    (50 vs 169 vs 0 on the recon): it is the explicit sum of the four queues a
    decision can sit in, each named so a surface never has to guess which count
    it was showing.
    """
    from holon.execution import briefing, diagnostics

    w = k.wconn
    approvals_ready = _one(k, "SELECT count(*) FROM tasks WHERE stage='approve' AND status='ready'")
    approvals_chair = _one(k, "SELECT count(*) FROM tasks WHERE stage='approve' AND status='ready' "
                               "AND approver=?", (vocab.CHAIR,))
    questions = _one(k, "SELECT count(*) FROM tasks WHERE stage IS NULL AND status='needs_input'")
    marks = ",".join("?" * len(CHAIR_MESSAGE_KINDS))
    chair_msgs = _one(k, f"SELECT count(*) FROM messages WHERE to_ref=? AND acked_at IS NULL "
                         f"AND kind IN ({marks})", (vocab.CHAIR, *CHAIR_MESSAGE_KINDS))
    # Tier-1 criticals WITHOUT stamping their cooldown: `briefing.tier1` writes
    # `briefing_t1:*` settings on emission, which a readonly pulse must not do.
    # The queued P0 rows are the detectors' own verdicts; the G4 approvals are
    # already inside approvals_chair, so they are not double-counted here.
    try:
        critical = len(briefing._p0_rows(k))
    except Exception:
        critical = 0
    needs_you = {
        "approvals_ready": approvals_ready,
        "approvals_chair": approvals_chair,
        "questions_pending": questions,
        "chair_messages_unacked": chair_msgs,
        "critical_alerts": critical,
        "total": approvals_ready + questions + chair_msgs + critical,
    }
    notify = diagnostics._notify_view(k)
    tick = diagnostics._tick_view(k)
    units = diagnostics._unit_states()
    return {
        "as_of": now(),
        "needs_you": needs_you,
        "planes": {
            "daemon": {"units": units},
            "tick": {"completed_ok_at": (tick.get("tick_state") or {}).get("completed_ok_at"),
                     "completed_age_s": tick.get("completed_age_s"),
                     "error": (tick.get("tick_state") or {}).get("error")},
        },
        "notify": {"lag": notify.get("lag"), "pending_for_chair": notify.get("pending_for_chair"),
                   "last_sent_age_h": notify.get("last_sent_age_h"),
                   "failing_streak": notify.get("failing_streak")},
        "doctor": _doctor_summary(k, fresh=fresh_doctor),
    }


def pulse_text(data: dict) -> str:
    ny = data.get("needs_you") or {}
    doc = data.get("doctor") or {}
    lines = [
        f"needs you: {ny.get('total', 0)}  ({ny.get('approvals_ready', 0)} approvals, "
        f"{ny.get('questions_pending', 0)} questions, "
        f"{ny.get('chair_messages_unacked', 0)} messages, "
        f"{ny.get('critical_alerts', 0)} critical)",
        f"notify lag: {((data.get('notify') or {}).get('lag'))} events · "
        f"doctor: {doc.get('errors', '?')} errors / {doc.get('warnings', '?')} warnings"
        + (" (cached)" if doc.get("cached") else ""),
    ]
    checks = doc.get("checks") or []
    if checks:
        lines.append("failing checks: " + ", ".join(checks[:6]))
    return "\n".join(lines)


# ── inbox ────────────────────────────────────────────────────────────────────

def _incident_class(title: str) -> str:
    """The cause family of an incident row — `digest.incident_cause`, the one
    derivation the briefing's Tier-1 and batch triage share."""
    from holon.execution import digest
    return digest.incident_cause(title)


def _snippet(text: str, n: int = 160) -> str:
    return " ".join(str(text or "").split())[:n]


def inbox(k, *, message_limit: int = 100, incident_limit: int = 500) -> dict:
    """The unified decision & attention queue.

    Every item carries the id a surface needs and the `resolve_verb` that acts on
    it — `tsk_*` work resolves through `task answer`/`plan approve`, `msg_*`
    messages through `msg reply`/`msg ack` — so no surface has to re-derive which
    command an id belongs to (the defect that made a channel's Answer button call
    `msg reply` on a `tsk_` id).
    """
    slugs = _dept_slugs(k)
    groups: dict[str, list[dict]] = {"approvals": [], "questions": [], "messages": [],
                                     "incidents": [], "stagnation": [], "merge_audits": []}

    for r in _q(k, "SELECT a.id, a.grade, a.approver, a.priority, a.risk, a.created_at, "
                   "w.id AS work_id, w.title, w.dept_id, w.task_class, w.intent "
                   "FROM tasks a JOIN tasks w ON w.id=a.parent_id "
                   "WHERE a.stage='approve' AND a.status='ready' "
                   "ORDER BY a.grade DESC, a.priority, a.created_at"):
        groups["approvals"].append({
            "id": r["id"], "work_id": r["work_id"], "title": r["title"],
            "grade": r["grade"], "approver": r["approver"], "risk": r["risk"],
            "priority": r["priority"], "task_class": r["task_class"],
            "dept": slugs.get(r["dept_id"], r["dept_id"] or ""),
            "age_h": _age_h(r["created_at"]), "snippet": _snippet(r["intent"]),
            "resolve_verb": "plan approve", "resolve_id": r["id"],
            "recommended_action": f"plan approve {r['id']}",
        })

    for r in _q(k, "SELECT id, title, intent, blocked_reason, dept_id, task_class, "
                   "created_at, updated_at FROM tasks WHERE stage IS NULL "
                   "AND status='needs_input' ORDER BY updated_at"):
        groups["questions"].append({
            "id": r["id"], "title": r["title"], "task_class": r["task_class"],
            "blocked_reason": r["blocked_reason"],
            "dept": slugs.get(r["dept_id"], r["dept_id"] or ""),
            "age_h": _age_h(r["updated_at"] or r["created_at"]),
            "snippet": _snippet(r["blocked_reason"] or r["intent"]),
            "resolve_verb": "task answer", "resolve_id": r["id"],
            "recommended_action": f"task answer {r['id']} <text>",
        })

    for r in _q(k, "SELECT id, ts, sender, to_ref, kind, task_id, body, ack_required "
                   "FROM messages WHERE to_ref=? AND acked_at IS NULL "
                   f"AND kind IN ({','.join('?' * len(CHAIR_MESSAGE_KINDS))}) "
                   "ORDER BY ts LIMIT ?",
                (vocab.CHAIR, *CHAIR_MESSAGE_KINDS, int(message_limit))):
        groups["messages"].append({
            "id": r["id"], "kind": r["kind"], "sender": r["sender"],
            "to_ref": r["to_ref"], "task_id": r["task_id"],
            "ack_required": bool(r["ack_required"]),
            "age_h": _age_h(r["ts"]), "snippet": _snippet(r["body"]),
            "resolve_verb": _MESSAGE_VERB.get(r["kind"], "msg ack"),
            "resolve_id": r["id"],
            "recommended_action": (f"msg reply {r['id']} <text>" if r["kind"] in ("question", "request")
                                   else f"msg ack {r['id']}"),
        })

    # Incidents are grouped by cause, not listed raw: 190 historical rows are one
    # decision, not 190. The group carries its members so a surface can still open
    # or batch-triage them.
    incident_groups: dict[str, dict] = {}
    for r in _q(k, "SELECT id, title, intent, blocked_reason, dept_id, created_at "
                   "FROM tasks WHERE stage IS NULL AND status='open' "
                   "AND task_class='incident' ORDER BY created_at LIMIT ?",
                (int(incident_limit),)):
        cls = _incident_class(r["title"])
        g = incident_groups.setdefault(cls, {"cause": cls, "count": 0, "ids": [],
                                             "oldest_h": None, "newest_h": None,
                                             "sample": r["title"], "dept": "",
                                             "resolve_verb": "task show",
                                             "recommended_action": "open the cause group"})
        g["count"] += 1
        g["ids"].append(r["id"])
        age = _age_h(r["created_at"])
        if age is not None:
            g["oldest_h"] = age if g["oldest_h"] is None else max(g["oldest_h"], age)
            g["newest_h"] = age if g["newest_h"] is None else min(g["newest_h"], age)
        if not g["dept"]:
            g["dept"] = slugs.get(r["dept_id"], r["dept_id"] or "")
    groups["incidents"] = sorted(incident_groups.values(), key=lambda g: -g["count"])

    for r in _q(k, "SELECT key, value FROM settings WHERE key LIKE 'stagnation:%'"):
        try:
            s = json.loads(r["value"]) if r["value"] else {}
        except ValueError:
            s = {}
        if not (s.get("streak") or s.get("escalated")):
            continue
        slug = str(r["key"]).split(":", 1)[1]
        groups["stagnation"].append({
            "id": slug, "cause": slug, "streak": s.get("streak", 0),
            "escalated": bool(s.get("escalated")), "first_seen": s.get("first_seen"),
            "resolve_verb": "dept show", "resolve_id": slug,
            "recommended_action": f"review department {slug}'s stagnation",
        })

    try:
        from holon.execution import workspace
        for item in workspace.list_merge_audits(k.home.runtime_dir, status="pending"):
            groups["merge_audits"].append({
                "id": str(item.get("id") or item.get("path") or ""),
                "kind": item.get("kind"), "title": item.get("title") or item.get("summary") or "",
                "status": item.get("status"), "at": item.get("at") or item.get("created_at"),
                "age_h": _age_h(item.get("at") or item.get("created_at")),
                "resolve_verb": "merge-audit", "resolve_id": str(item.get("id") or ""),
                "recommended_action": "review the pending merge audit",
            })
    except Exception:
        pass

    totals = {name: (sum(g["count"] for g in groups[name]) if name == "incidents"
                     else len(groups[name])) for name in groups}
    return {"as_of": now(), "groups": groups, "totals": totals,
            "total": sum(totals.values())}


def inbox_text(data: dict) -> str:
    g = data.get("groups") or {}
    lines = [f"inbox: {data.get('total', 0)} item(s) across {len([v for v in g.values() if v])} groups"]
    labels = {"approvals": "approvals", "questions": "questions",
              "messages": "chair messages", "incidents": "incident causes",
              "stagnation": "stagnation", "merge_audits": "merge audits"}
    for name, label in labels.items():
        rows = g.get(name) or []
        if not rows:
            continue
        lines.append(f"\n{label} ({len(rows)}):")
        for r in rows[:8]:
            lines.append(f"  • {r.get('title') or r.get('cause') or r.get('id')}: "
                         f"{r.get('snippet') or ''} → {r.get('recommended_action', '')}")
        if len(rows) > 8:
            lines.append(f"  … {len(rows) - 8} more")
    return "\n".join(lines)


# ── dept_scorecard ───────────────────────────────────────────────────────────

def dept_scorecard(k, *, days: int = 7, dept: str | None = None) -> dict:
    """Per-department outcomes over the window, from the work graph's own rows.

    Token/cost accounting is honest about blindness: `runs_unpriced` counts the
    runs that carry no cost, so a department whose harness reports no usage is
    named as blind rather than read as free (the same rule doctor's
    `metrics.unpriced` check states).
    """
    days = int(days or 7)
    since = _iso(datetime.now(timezone.utc) - timedelta(days=days))
    depts = _q(k, "SELECT id, slug, name, status FROM departments ORDER BY slug")
    if dept:
        depts = [d for d in depts if d["slug"] == dept or d["id"] == dept]
        if not depts:
            from holon.execution.work import NotFound
            raise NotFound(f"no department {dept!r}")
    out = []
    for d in depts:
        did = d["id"]
        works = _q(k, "SELECT status, count(*) AS n FROM tasks WHERE dept_id=? "
                      "AND stage IS NULL AND created_at>=? GROUP BY status",
                   (did, since))
        by_status = {r["status"]: r["n"] for r in works}
        done = by_status.get("done", 0)
        failed = by_status.get("failed", 0)
        decided = done + failed
        runs = _q(k, "SELECT count(*) AS n, coalesce(sum(r.tokens_in),0) AS tin, "
                        "coalesce(sum(r.tokens_out),0) AS tout, "
                        "coalesce(sum(r.cost),0) AS cost, "
                        "coalesce(sum(r.cost IS NULL),0) AS unpriced "
                        "FROM runs r JOIN tasks t ON t.id=r.task_id "
                        "WHERE t.dept_id=? AND r.started_at>=?", (did, since))
        rn = runs[0] if runs else {}
        sched = _q(k, "SELECT count(*) AS total, coalesce(sum(s.enabled),0) AS enabled, "
                        "coalesce(sum(s.enabled=1 AND s.failure_streak>0),0) AS failing, "
                        "coalesce(sum(s.missed>0),0) AS missed, "
                        "coalesce(sum(s.backoff>0),0) AS backed_off "
                        "FROM schedules s JOIN employees e ON e.id=s.employee_id "
                        "WHERE e.dept_id=?", (did,))
        sn = sched[0] if sched else {}
        obj = _q(k, "SELECT count(*) AS total, coalesce(sum(status='done'),0) AS done "
                    "FROM tasks WHERE dept_id=? AND task_class='objective'", (did,))
        on = obj[0] if obj else {}
        emps = _q(k, "SELECT status, count(*) AS n FROM employees WHERE dept_id=? GROUP BY status",
                  (did,))
        emp_by = {r["status"]: r["n"] for r in emps}
        genome = {"units_pooled": 0, "services": 0}
        try:
            genome["units_pooled"] = _one(k, "SELECT count(*) FROM unit_edges "
                                             "WHERE kind='pool' AND other=?", (d["slug"],))
            genome["services"] = _one(k, "SELECT count(*) FROM unit_services us "
                                          "JOIN unit_edges ue ON ue.slug=us.slug "
                                          "AND ue.kind='pool' AND ue.other=?", (d["slug"],))
        except Exception:
            pass
        out.append({
            "dept": d["slug"], "name": d["name"], "status": d["status"],
            "window_days": days,
            "works": {**{s: by_status.get(s, 0) for s in vocab.WORK_STATUSES},
                      "total_7d": sum(by_status.values())},
            "failure_rate_7d": (round(failed / decided, 3) if decided else None),
            "runs_7d": {"total": int(rn.get("n") or 0),
                        "tokens_in": int(rn.get("tin") or 0),
                        "tokens_out": int(rn.get("tout") or 0),
                        "cost": round(float(rn.get("cost") or 0), 4),
                        "unpriced": int(rn.get("unpriced") or 0)},
            "schedules": {"total": int(sn.get("total") or 0),
                          "enabled": int(sn.get("enabled") or 0),
                          "failing": int(sn.get("failing") or 0),
                          "missed": int(sn.get("missed") or 0),
                          "backed_off": int(sn.get("backed_off") or 0)},
            "objectives": {"total": int(on.get("total") or 0),
                           "done": int(on.get("done") or 0)},
            "employees": {"active": emp_by.get("active", 0),
                          "probation": emp_by.get("probation", 0),
                          "paused": emp_by.get("paused", 0),
                          "retired": emp_by.get("retired", 0)},
            "genome": genome,
        })
    return {"as_of": now(), "window_days": days, "departments": out}


def dept_scorecard_text(data: dict) -> str:
    lines = [f"department scorecard — last {data.get('window_days', 7)}d"]
    for d in data.get("departments") or []:
        w = d.get("works") or {}
        r = d.get("runs_7d") or {}
        fr = d.get("failure_rate_7d")
        lines.append(
            f"{d['dept']}: {w.get('total_7d', 0)} works ({w.get('done', 0)} done, "
            f"{w.get('failed', 0)} failed" + (f", fail {fr:.0%}" if fr is not None else "") + ") · "
            f"{r.get('total', 0)} runs, {r.get('tokens_in', 0)}+{r.get('tokens_out', 0)} tok"
            + (f", {r.get('unpriced', 0)} unpriced" if r.get("unpriced") else "") + " · "
            f"{(d.get('objectives') or {}).get('total', 0)} objectives")
    return "\n".join(lines)


# ── evolution / trace ────────────────────────────────────────────────────────

def evolution(k, *, days: int = 7) -> dict:
    """7d autonomous ROI — delegates to the diagnostics view-model, the same
    answer `holon observe evolution` gives, so surfaces cannot drift."""
    from holon.execution import diagnostics
    return diagnostics._evolution_view(k, days=days)


def trace(k, ident: str, *, since: str | None = None, until: str | None = None,
          include_db: bool = False, event_limit: int = 1000) -> dict:
    """Thin delegate over `diagnostics.trace` — one trace view-model for every surface."""
    from holon.execution import diagnostics
    return diagnostics.trace(k, ident, since=since, until=until,
                             include_db=include_db, event_limit=event_limit)


# ── Phase 7 executive multi-repo projections ─────────────────────────────────
from holon.ux.exec_views import (  # noqa: E402,F401
    board_overview,
    evolution_and_leverage,
    objectives_and_gaps,
    permits_overview,
    workspace_health,
)
