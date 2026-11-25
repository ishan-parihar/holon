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
    """`reading()` as a few lines, for `holon status` and the tick's report.

    TWO THINGS A READER COULD NOT SEE. (1) The intake is DISARMED by default
    (`evolution_intake_every_min` is 0, the only cadence in BYLAWS §6 that is off), and the brief
    said "shortfalls 582 (582 with no experiment)" without ever saying the loop that would reduce
    the debt was switched off -- so the debt read as an unsolved problem rather than as a dial.
    (2) `reading()` calls `collect()`, which walks every declared capability root and every
    department root, so `holon status` paid 0.71 s cold / 0.68 s warm on every call and the
    heartbeat paid it every tick. The counts are what the brief needs, so the brief reads the
    counts and leaves `collect()` to the intake and to `holon variation list`.
    """
    counts = {"shortfalls": len(shortfalls(k)), "unexperimented": len(unexperimented(k)),
              "variations": len(trials(k)),
              "assayed": len(trials(k, state=vocab.DIFFERENTIA_ASSAYED)),
              "retained": len(trials(k, state=vocab.DIFFERENTIA_RETAINED)),
              "grafted": len(trials(k, state=vocab.DIFFERENTIA_GRAFTED)),
              "reverted": len(trials(k, state=vocab.DIFFERENTIA_REVERTED))}
    lines = [f"shortfalls {counts['shortfalls']} ({counts['unexperimented']} with no experiment), "
             f"variations {counts['variations']}: {counts['assayed']} assayed, "
             f"{counts['retained']} retained, {counts['grafted']} grafted, "
             f"{counts['reverted']} reverted"]
    every = int(k.config.get("cadence", {}).get("evolution_intake_every_min", 0) or 0)
    if not every:
        lines.append("  intake OFF (evolution_intake_every_min=0): the stated shortfalls above are "
                     "not being reduced")
    else:
        last = k._setting("intake_ts")
        lines.append(f"  intake every {every} min; last ran {last or 'never'}")
    return "\n".join(lines)


