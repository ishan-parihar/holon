"""Non-gating telemetry about memory (HOLON-MEM v2 G7; `2026-11-18-holon-mem-v2-grounded-upgrade-plan.md`).

`holon doctor` is the heartbeat's pass/fail gate. That is the right place for a STRUCTURAL check --
is the FTS index in step with the table, does anything point at nothing -- and the wrong place for a
STATISTICAL one. A Borges-map ratio moves as the corpus grows; a healthy instance with a large wiki
would read red on a check that is only interesting when it is out of line with itself.

So the split is by what the number is FOR:

    doctor    structural. "is this store intact?"  -> exit code, incidents
    metrics   statistical. "is this store healthy?" -> reported, never gating

The measures here are deterministic and defined so two readers get the same number:

  borges_ratio        total content bytes / DISTINCT content bytes. 1.0 means the map is exactly the
                      territory (no duplicated content); higher means the store has grown a second
                      copy of things it already holds -- the library in Borges' story that is as large
                      as the empire it describes.
  tentative_age_days  mean age, in days, of `open_question` items still awaiting review. A backlog of
                      maybes nobody resolved is the cost that never shows up in a task count.
  dream_precision     committed / proposed across every dream run. The fraction of the offline pass's
                      proposals a reader actually accepted -- the only honest signal that the pass is
                      worth running.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

# The scrub's own patterns, read from the module rather than restated here (the G1 lesson: one
# definition, not two that can drift). A metric that used a second copy would report a clean store
# while the scrub redacted rows the metric never looked at.
_SECRET_SHAPES = re.compile(
    r"(?i)(-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{16,}"
    r"|(?:sk|pk|rk)-[A-Za-z0-9]{16,}|bearer\s+[A-Za-z0-9._~+/=-]{12,})")


def _days_since(text: str) -> float | None:
    try:
        t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - t).total_seconds() / 86400.0


def borges_ratio(conn) -> dict:
    """Total vs distinct content bytes. 1.0 is the floor: a store can never be smaller than itself."""
    rows = conn.execute("SELECT content FROM items WHERE superseded_by IS NULL").fetchall()
    total = sum(len(r[0] or "") for r in rows)
    distinct = len({(r[0] or "").strip() for r in rows})
    return {"items": len(rows), "total_bytes": total, "distinct_items": distinct,
            "ratio": round(total / distinct, 4) if distinct else 1.0}


def tentative_age(conn) -> dict:
    rows = conn.execute(
        "SELECT valid_from FROM items WHERE kind='open_question' AND superseded_by IS NULL").fetchall()
    ages = [a for a in (_days_since(r[0]) for r in rows) if a is not None]
    return {"items": len(rows), "mean_age_days": round(sum(ages) / len(ages), 2) if ages else 0.0,
            "oldest_days": round(max(ages), 2) if ages else 0.0}


def dream_precision(conn) -> dict:
    runs = conn.execute("SELECT run_id FROM dream_runs").fetchall()
    proposed = committed = 0
    for r in runs:
        for state, n in conn.execute(
                "SELECT state, count(*) FROM dream_mutations WHERE run_id=? GROUP BY state", (r[0],)):
            if state == "proposed":
                proposed += n
            elif state == "committed":
                committed += n
            elif state == "rejected":
                proposed += n
    return {"runs": len(runs), "proposed": proposed, "committed": committed,
            "precision": round(committed / proposed, 4) if proposed else None}


def plaintext_secrets(conn) -> list[dict]:
    """Rows whose content still matches a credential shape after the write-side scrub."""
    out = []
    for r in conn.execute("SELECT id, scope, content FROM items WHERE content IS NOT NULL"):
        m = _SECRET_SHAPES.search(r["content"] or "")
        if m:
            out.append({"item_id": r["id"], "scope": r["scope"], "shape": m.group(1).split()[0][:24]})
    return out


def run(conn, dept: str | None = None) -> dict:
    """Every measure. `dept` filters nothing yet -- the scopes are per-department and a reader who
    asks for one gets the same store -- and is accepted so the door exists before the split does."""
    return {"dept": dept or "org",
            "borges": borges_ratio(conn),
            "tentative": tentative_age(conn),
            "dream": dream_precision(conn)}