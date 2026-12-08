"""Two-tier synthesized Chair briefings (the post-audit Pillar 3).

The old surface was a flat dump: every heartbeat with new events sent the Chair the raw
`pending_for_chair` lines, capped only by transport. Two tiers replace it:

- **Tier 1 — critical interrupt.** Fires immediately, deduplicated and cooldown-bound,
  only for what cannot wait for a digest: a queued P0 row (`briefing_p0`, written by the
  stagnation sensor and future critical detectors), a ready G4 approval (the Chair's own
  reserve grade), and an open incident older than `[notify] briefing_incident_h`.
- **Tier 2 — executive digest.** On `[notify] briefing_every_h` (default 12h) ONE
  synthesized report: health pulse, what the autonomous layer did (policy/auditor
decisions), and the batched decisions ranked with their exact commands — never a raw
item dump, bounded well under the transport ceiling.

Cursor hygiene lives in `digest.notify`: `notify_seq` advances only on a successful
send, so a deploy over a frozen cursor produces ONE synthesized baseline briefing, not
a replay of the backlog.
"""

from __future__ import annotations

import json
import time

from holon.core import vocab
from holon.core.db import now, write_txn

_CHAR_CAP = 3400          # synthesized message ceiling — far under the 96KiB arg budget
_LINE_CAP = 200           # newest raw lines the synthesis may look at
_TOP_ITEMS = 8            # ranked decisions shown in full


def _setting(k, key):
    return k._setting(key)


def _set_setting(k, key, value):
    with write_txn(k.wconn):
        k.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, str(value)))


def push_p0(k, key: str, title: str, detail: str = "", command: str = "") -> None:
    """Queue a Tier-1 critical row. Deduped by `key`: a repeated detection refreshes the
    row's detail rather than stacking copies."""
    rows = _p0_rows(k)
    for r in rows:
        if r.get("key") == key:
            r.update({"title": title, "detail": detail, "command": command, "ts": now()})
            _set_setting(k, "briefing_p0", json.dumps(rows))
            return
    rows.append({"key": key, "title": title, "detail": detail, "command": command, "ts": now()})
    _set_setting(k, "briefing_p0", json.dumps(rows))


def _p0_rows(k) -> list[dict]:
    try:
        return json.loads(_setting(k, "briefing_p0") or "[]")
    except (ValueError, TypeError):
        return []


def clear_p0(k, key: str) -> None:
    rows = [r for r in _p0_rows(k) if r.get("key") != key]
    _set_setting(k, "briefing_p0", json.dumps(rows))


def tier1(k) -> list[dict]:
    """Critical interrupts due NOW: queued P0 rows (cooldown-bound), ready G4 approvals,
    and stale open incidents. Each carries a stable `key` for dedupe/cooldown."""
    cfg = k.config.get("notify") or {}
    cooldown_h = float(cfg.get("briefing_t1_cooldown_h", 6) or 0)
    cutoff = time.time() - cooldown_h * 3600 if cooldown_h > 0 else 0
    out: list[dict] = []

    def _due(key: str) -> bool:
        try:
            return float(_setting(k, f"briefing_t1:{key}") or 0) <= cutoff
        except ValueError:
            return True

    # 1. queued P0 rows — the detectors' own verdicts (stagnation, outages, cordons)
    for r in _p0_rows(k):
        key = f"p0:{r.get('key')}"
        if _due(key):
            out.append({"key": key, "title": r.get("title") or "Critical",
                        "detail": r.get("detail") or "", "command": r.get("command") or ""})

    # 2. G4 approvals — the Chair's reserve grade, by definition a Chair decision
    for r in k.wconn.execute(
            "SELECT id, title FROM tasks WHERE stage='approve' AND status='ready' "
            "AND grade>=4 AND approver=?", (vocab.CHAIR,)).fetchall():
        key = f"g4:{r['id']}"
        if _due(key):
            out.append({"key": key, "title": f"G4 decision: {r['title']}",
                        "detail": "", "command": f"holon task show {r['id']}"})

    # 3. incidents open longer than the window — an incident that stays open is unrecoverable
    #    until someone treats it as one
    inc_h = float(cfg.get("briefing_incident_h", 24) or 0)
    if inc_h > 0:
        from datetime import datetime, timedelta, timezone
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(hours=inc_h)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        rows = k.wconn.execute(
            "SELECT t.id, t.title FROM tasks t WHERE t.stage IS NULL "
            "AND t.status='open' AND t.task_class='incident' AND t.created_at < ? "
            "ORDER BY t.created_at LIMIT 10", (cutoff_iso,)).fetchall()
        for r in rows:
            key = f"incident:{r['id']}"
            if _due(key):
                out.append({"key": key, "title": f"Incident open >{int(inc_h)}h: {r['title']}",
                            "detail": "", "command": f"holon task show {r['id']}"})

    # stamp the cooldown for everything emitted so the next scan does not re-fire it
    for item in out:
        _set_setting(k, f"briefing_t1:{item['key']}", str(time.time()))
    return out


def due(k) -> bool:
    """Is the Tier-2 executive digest owed? `[notify] briefing_every_h`, 0 = every send."""
    every_h = float((k.config.get("notify") or {}).get("briefing_every_h", 12) or 0)
    if every_h <= 0:
        return True
    last = _setting(k, "briefing_ts")
    if not last:
        return True
    try:
        return time.time() - float(last) >= every_h * 3600
    except ValueError:
        return True


def mark_sent(k) -> None:
    _set_setting(k, "briefing_ts", str(time.time()))


def _merge_audits(k) -> int:
    from holon.execution import workspace
    try:
        return len(workspace.list_merge_audits(k.home.runtime_dir, status="pending"))
    except Exception:
        return 0


def _counts(k) -> dict:
    """The health pulse: one bounded aggregate query set, no row dumps."""
    w = k.wconn
    def one(sql, args=()):
        return w.execute(sql, args).fetchone()[0]
    return {
        "approvals_ready": one("SELECT count(*) FROM tasks WHERE stage='approve' AND status='ready'"),
        "approvals_chair": one("SELECT count(*) FROM tasks WHERE stage='approve' AND status='ready' AND approver=?",
                               (vocab.CHAIR,)),
        "questions": one("SELECT count(*) FROM tasks WHERE stage IS NULL AND status='needs_input'"),
        "incidents_open": one("SELECT count(*) FROM tasks WHERE stage IS NULL AND status='open' AND task_class='incident'"),
        "works_open": one("SELECT count(*) FROM tasks WHERE stage IS NULL AND status IN ('open','waiting','blocked')"),
        "merge_audits": _merge_audits(k),
        "autonomous_24h": one(
            "SELECT count(*) FROM tasks WHERE stage='approve' AND decided_by LIKE 'policy:%' "
            "AND decided_at > strftime('%Y-%m-%dT%H:%M:%fZ','now','-24 hours')"),
    }


def synthesize(k, lines: list[str], p0: list[dict]) -> str:
    """ONE executive briefing, <= _CHAR_CAP chars. Groups the backlog by what it IS,
    ranks what needs a decision, and cites the exact commands — never raw rows."""
    c = _counts(k)
    parts: list[str] = []
    if p0:
        parts.append("🚨 CRITICAL")
        for item in p0[:4]:
            parts.append(f"• {item['title']}" + (f" — {item['command']}" if item.get("command") else ""))
        parts.append("")
    parts.append("Holon executive briefing")
    parts.append(
        f"Pulse: {c['works_open']} open works · {c['approvals_ready']} approvals ready "
        f"({c['approvals_chair']} yours) · {c['questions']} questions · "
        f"{c['incidents_open']} incidents open · {c['merge_audits']} merge-audits pending")
    wins = []
    if c["autonomous_24h"]:
        wins.append(f"{c['autonomous_24h']} approvals self-decided by policy in 24h")
    if c["merge_audits"] == 0:
        wins.append("merge-audit queue clear")
    if wins:
        parts.append("Autonomous wins: " + "; ".join(wins))
    # the decisions, ranked: Chair-routed approvals first, then questions, then the rest
    chair = [l for l in lines[-_LINE_CAP:] if l.startswith(("approve?", "question"))]
    rest = [l for l in lines[-_LINE_CAP:] if not l.startswith(("approve?", "question"))]
    if chair:
        parts.append(f"\nNeeds you ({min(len(chair), _TOP_ITEMS)} of {len(chair)}):")
        for l in chair[:_TOP_ITEMS]:
            parts.append(f"• {l[:180]}")
        if len(chair) > _TOP_ITEMS:
            parts.append(f"• … {len(chair) - _TOP_ITEMS} more — `holon digest`")
    if rest:
        parts.append(f"\nAlso happening ({len(rest)} items): incidents, failures, notices — "
                     "`holon digest` / `holon-web-console` have them.")
    text = "\n".join(parts)
    if len(text) > _CHAR_CAP:
        text = text[:_CHAR_CAP - 40] + "\n… truncated — `holon digest` has the full rows"
    return text
