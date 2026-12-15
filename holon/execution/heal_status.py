"""The heal surface for `holon status` (round-6 verified foundation, step 3).

Two readings that lived only in raw SQL until now:

- **Oscillation proximity.** Every auto-fire appends a timestamp to
  `settings.heal_osc` (kernel_housekeeping `_osc_note`); at the configured
  `healing.oscillation_fires` (default 3) the act is escalated to the Chair
  instead of firing again. That state was write-only: measured 2026-12-15,
  19 cause keys, top `isolation.broker_stale` ×9 — and no surface read it.
- **Delegated concentration.** `awaiting_delegated` is a total; a healthy-looking
  total can hide one seat (measured: Ava 153 ready approvals) silently becoming
  the org's critical path. This reading names the top seats and their share.

Read-only and contained: `cmd_status` wraps the call so a bad read costs one
line, never the command (the same law as the balance and variation readings).
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone


def _in_window(ts: str, hours: float) -> bool:
    try:
        at = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return False
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return at >= datetime.now(timezone.utc) - timedelta(hours=hours)


def read(k, delegated: list) -> dict:
    """Oscillation proximity + delegated-queue concentration. Pure read."""
    cfg = (getattr(k, "config", {}).get("healing") or {})
    limit = int(cfg.get("oscillation_fires", 3) or 0)
    window_h = float(cfg.get("oscillation_window_h", 24) or 24)
    osc: dict = {}
    try:
        row = k.wconn.execute(
            "SELECT value FROM settings WHERE key='heal_osc'").fetchone()
        got = json.loads(row[0]) if row and row[0] else {}
        if isinstance(got, dict):
            osc = got
    except Exception:
        osc = {}
    hot = []
    for key, stamps in osc.items():
        if not isinstance(stamps, list):
            continue
        n = sum(1 for t in stamps if _in_window(t, window_h))
        if n:
            check = key.split("|", 1)[0]
            hot.append({"key": key, "check": check, "fires_in_window": n,
                        "limit": limit,
                        "at_limit": bool(limit and n >= limit)})
    hot.sort(key=lambda h: -h["fires_in_window"])
    by_seat: Counter = Counter()
    for a in delegated or []:
        by_seat[str(a.get("approver") or "?")] += 1
    total = sum(by_seat.values())
    top = [{"approver": name, "ready": n,
            "share_pct": round(100.0 * n / total, 1) if total else 0.0}
           for name, n in by_seat.most_common(5)]
    return {"oscillation_window_h": window_h, "oscillation_fires_limit": limit,
            "hot_acts": hot[:10], "hot_acts_total": len(hot),
            "delegated_total": total, "delegated_top": top}


def brief(reading: dict) -> str:
    """One status line. Names only what needs a human: acts at/near their limit
    and a delegated top seat holding a third or more of the queue."""
    parts = []
    hot = reading.get("hot_acts") or []
    at_limit = [h for h in hot if h.get("at_limit")]
    near = [h for h in hot if not h.get("at_limit") and h.get("limit")
            and h["fires_in_window"] >= h["limit"] - 1]
    if at_limit:
        parts.append("oscillation AT LIMIT (escalated to Chair): "
                     + ", ".join(f"{h['check']}×{h['fires_in_window']}" for h in at_limit[:3]))
    if near:
        parts.append("oscillation near limit: "
                     + ", ".join(f"{h['check']}×{h['fires_in_window']}/{h['limit']}" for h in near[:3]))
    top = reading.get("delegated_top") or []
    if top and top[0].get("ready", 0) >= 5 and top[0].get("share_pct", 0) >= 33.0:
        parts.append(f"delegated approvals concentrated: {top[0]['approver']} "
                     f"{top[0]['ready']} ({top[0]['share_pct']}%)")
    if not parts:
        return (f"heal: no act near its oscillation limit ({reading.get('hot_acts_total', 0)} hot); "
                f"delegated {reading.get('delegated_total', 0)}")
    return "heal: " + "; ".join(parts)
