"""Correct the twelve wrong-signed money rows in the Logbook.

WHAT AND WHY
------------
Eleven `Expense` rows carry a positive Value and one `Income` row carries a negative. The sign
belongs to the STREAM'S money class (AD-004: the unit is the type of the number), not to the
title: the migration read Value from the title tail after the last `|`, so "Expense | 450" kept
+450. Every downstream figure that sums money rows therefore mis-reads the expense leg.

MEASURED 2026-11-20, twice and independently:
  - a direct query of every Money row (997 rows, paginated) grouped by its Stream's Money Class
  - `tools/verify_trajectory.py`, whose I7 guard already existed at line 347 but could not run
    because tools/notion_client.py still honoured the dead proxy

Both return exactly twelve. That is the whole population; nothing is inferred.

THE NET EFFECT, so the size of the fix is on the record:
  11 expenses logged positive, totalling 27,259.00
   1 income logged negative, -1,700.00
  The all-time net understates the drain by 25,559.00 (27,259 - 1,700), which is the figure
  docs/design/2026-11-17-the-financial-subsystem.md:190 records.

WHAT THIS DOES NOT DO
---------------------
It does not touch a row whose class it cannot resolve, and it does not touch a Transfer (sign as
written) or a Balance (a stock, unsigned by rule). A row it would change is printed with its
page id so the operator can check the worklist before applying.

Usage:
    python3 tools/fix_money_signs.py --plan     # print every change, write nothing
    python3 tools/fix_money_signs.py --apply    # make the changes
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, query_data_source, plain_text  # noqa: E402
import lifeos_rules as R  # noqa: E402

# DATA SOURCE ids, not database ids. A database id in a /v1/data_sources/ path 404s -- measured
# today, when I wrote the database id here and got object_not_found on a database that exists.
# The verifier resolves its own; these are the same two it uses.
LOGBOOK = "a1769af1-3ab6-4f77-bbd0-57f920c62311"
STREAMS = "cdda13f1-515e-447d-8877-3b2d68dc07a4"


def log(msg: str) -> None:
    print(msg, flush=True)


def stream_classes() -> dict:
    """{stream id -> money class}, read once. The enforcement is per stream, never per row."""
    return R.stream_classes(list(query_data_source(STREAMS, page_size=100)))


def money_rows():
    """Every Logbook row of Type=Money.

    query_data_source yields ROWS and follows start_cursor itself (max_pages=500), so there is no
    manual pagination here. That matters: the Logbook holds 7,984 rows and 997 of them are Money,
    so a single page_size:100 call would be a lower bound off by an order of magnitude.
    """
    yield from query_data_source(
        LOGBOOK, page_size=100,
        filter={"property": "Type", "select": {"equals": "Money"}})


def wrong_signs(classes: dict, rows):
    """[(row, class, value, new_value)] for every row whose sign contradicts its class.

    A row with no Value is not wrong — it is a row with nothing to read — so it is skipped, which
    is what sign_ok does and this must agree with.
    """
    out = []
    for row in rows:
        props = row.get("properties") or {}
        value = (props.get("Value") or {}).get("number")
        if value is None:
            continue
        rel = (props.get("Stream") or {}).get("relation") or []
        sid = rel[0]["id"] if rel else None
        cls = classes.get(sid) or R.NON_MONEY
        if cls == R.INCOME and value < 0:
            out.append((row, cls, value, abs(value)))
        elif cls == R.EXPENSE and value > 0:
            out.append((row, cls, value, -abs(value)))
    return out


def main() -> int:
    apply = "--apply" in sys.argv
    plan = "--plan" in sys.argv or not apply

    classes = stream_classes()
    named = {}
    for r in query_data_source(STREAMS, page_size=100):
        sel = (r.get("properties", {}).get("Money Class") or {}).get("select") or {}
        if sel:
            named[r["id"][:8]] = sel.get("name")
    log(f"money streams (id prefix -> class): {named}")

    rows = list(money_rows())
    log(f"money rows read: {len(rows)}")

    bad = wrong_signs(classes, rows)
    log(f"wrong-signed: {len(bad)}\n")

    by_class = Counter(cls for _, cls, _, _ in bad)
    log(f"by class: {dict(by_class)}")
    net = sum(new - old for _, _, old, new in bad)
    log(f"net correction to the sum of money rows: {net:+.2f}\n")

    for row, cls, value, new in bad:
        title = plain_text(((row.get("properties") or {}).get("Name") or {}).get("title") or [])
        log(f"  {row['id'][:8]}  {cls:8} {value:>12} -> {new:>12}  {title[:52]}")

    if plan:
        log(f"\nPLAN ONLY — nothing written. Re-run with --apply to make these "
            f"{len(bad)} changes.")
        return 0

    done = 0
    for row, cls, value, new in bad:
        try:
            # `patch` takes a PATH, not a bare id -- measured today: passing the id produced
            # https://api.notion.com38bc18ce-... and eight DNS retries that read as a network
            # outage rather than a malformed URL. The tree's own convention is /v1/pages/{id}.
            patch(f"/v1/pages/{row['id']}",
                  {"properties": {"Value": {"number": new}}})
            done += 1
        except Exception as exc:  # noqa: BLE001 - one bad row must not stop the rest
            log(f"  FAILED {row['id'][:8]}: {exc}")
    log(f"\napplied {done} of {len(bad)}")
    return 0 if done == len(bad) else 1


if __name__ == "__main__":
    raise SystemExit(main())