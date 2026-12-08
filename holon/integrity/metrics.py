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

from datetime import datetime, timezone

from holon.capabilities import dream
# The scrub's own patterns, imported from the module that performs the redaction (the G1
# lesson: one definition, not two that can drift). The old copy here was a second, narrower
# regex -- it did not know `api_key = …`, `password: …` or a credential inside a URL -- so a
# store the scrub had redacted could still be reported as leaking, or vice versa.
from holon.capabilities.memory import secret_violation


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
        # plan 15 X3: the per-run tally is the dream capability's, read through its own function
        # rather than as a second copy of its query.
        counts = dream.counts_for_run(conn, r[0])
        proposed += counts["proposed"] + counts["rejected"]
        committed += counts["committed"]
    return {"runs": len(runs), "proposed": proposed, "committed": committed,
            "precision": round(committed / proposed, 4) if proposed else None}


def plaintext_secrets(conn) -> list[dict]:
    """Live rows whose content still matches a credential shape after the write-side scrub.

    Superseded rows are history: the belief the organization holds is the successor's
    text, and a pre-scrub wording buried in a replaced row must not hold the check red
    forever -- there is no verb that reaches inside a superseded row's content, which is
    exactly what `memory reword` exists to make unnecessary for the live ones.
    """
    out = []
    for r in conn.execute("SELECT id, scope, content FROM items "
                          "WHERE content IS NOT NULL AND superseded_by IS NULL"):
        shape = secret_violation(r["content"] or "")
        if shape:
            out.append({"item_id": r["id"], "scope": r["scope"], "shape": shape})
    return out


def run(conn, dept: str | None = None) -> dict:
    """Every measure. `dept` filters nothing yet -- the scopes are per-department and a reader who
    asks for one gets the same store -- and is accepted so the door exists before the split does."""
    return {"dept": dept or "org",
            "borges": borges_ratio(conn),
            "tentative": tentative_age(conn),
            "dream": dream_precision(conn)}