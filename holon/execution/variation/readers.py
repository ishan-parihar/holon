from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from holon.core import vocab
from holon.core.db import iso as _iso, log_event, now, write_txn

from .intake import collect, shortfalls, unexperimented
from .differentia import trials
from .assay import assays, successes


# ── readers ───────────────────────────────────────────────────────────────────────────────
def ledger(k, shortfall: str | None = None) -> list[dict]:
    """Every variation with its assays and its gate state, for a surface to print.

    One query per variation rather than one join, because the count is small (a ledger of
    experiments, not of events) and the shape is what a reader needs: the variation, whether it was
    measured, and what the last measurement said.
    """
    out = []
    for t in trials(k, shortfall):
        out.append({**t, "assays": assays(k, t["id"]),
                    "successes": successes(k, t["shortfall"])})
    return out


def reading(k) -> dict:
    """What the ledger holds, and what the intake could not read. The read surface's payload.

    `unmeasured` is the list the balance reading is missing: each entry names a source and why it
    has no number, so a reader can tell an empty ledger from a blind sensor.
    """
    got = collect(k)
    return {"shortfalls": len(shortfalls(k)), "unexperimented": len(unexperimented(k)),
            "variations": len(trials(k)), "assayed": len(trials(k, state=vocab.DIFFERENTIA_ASSAYED)),
            "retained": len(trials(k, state=vocab.DIFFERENTIA_RETAINED)),
            "grafted": len(trials(k, state=vocab.DIFFERENTIA_GRAFTED)),
            "reverted": len(trials(k, state=vocab.DIFFERENTIA_REVERTED)),
            "sources_read": len({s["source"] for s in got["shortfalls"]}),
            "unmeasured": [u for u in got["unmeasured"]]}


def brief(k) -> str:
    """`reading()` as a few lines, for `holon status` and the tick's report."""
    r = reading(k)
    lines = [f"shortfalls {r['shortfalls']} ({r['unexperimented']} with no experiment), "
             f"variations {r['variations']}: {r['assayed']} assayed, {r['retained']} retained, "
             f"{r['grafted']} grafted, {r['reverted']} reverted"]
    lines += [f"  unmeasured: {u['source']}: {u['reason']}" for u in r["unmeasured"]]
    return "\n".join(lines)


