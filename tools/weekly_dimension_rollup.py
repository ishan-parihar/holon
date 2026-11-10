#!/usr/bin/env python3
"""The weekly dimension rollup — the input to the weekly review, not the review.

The workspace's own protocol says it plainly: "The review is a judgment, not a
rollup. The rollups are the input." So this computes the six dimension lines
for a week, compares them with the week before, and writes them into the
Cadence week's page body for the operator to judge. It does NOT mark the week
reviewed, and it does NOT file any Logbook row: filing belongs to the
enrichment pass, and the judgment belongs to the operator.

What it computes, per dimension:
  - the number of entries
  - the measure, where the dimension carries one (resources: INR; the others:
    counts of events and the signed net where the stream says so)
  - the streams that fired, so the kind is visible without opening every row
  - the direction against the previous week

Usage:
  weekly_dimension_rollup.py [--week YYYY-Www] [--dry-run] [--print]
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, "/home/ishanp/.agents/skills/life-os-notion/scripts")

import lifeos_client as L  # noqa: E402

DIMENSIONS = ["mind", "spirit", "body", "resources", "social", "systems"]
ROLLUP_HEADING = "## The rollup"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def text_of(page, name) -> str:
    v = (page["properties"] or {}).get(name) or {}
    t = v.get("type")
    if t in ("title", "rich_text"):
        return "".join(x.get("plain_text", "") for x in v.get(t, []))
    if t == "select":
        return (v.get("select") or {}).get("name", "")
    if t == "status":
        return (v.get("status") or {}).get("name", "")
    if t == "number":
        return v.get("number")
    if t == "formula":
        f = v.get("formula") or {}
        return f.get("string") if f.get("type") == "string" else f.get("number")
    return ""


def week_bounds(iso_year: int, iso_week: int):
    monday = dt.date.fromisocalendar(iso_year, iso_week, 1)
    sunday = monday + dt.timedelta(days=6)
    return monday, sunday


def cadence_week(iso_year: int, iso_week: int):
    key = f"{iso_year}-W{iso_week:02d}"
    for row in L.query_data_source(L.DS["Cadence"], page_size=100):
        if text_of(row, "Type") != "Week":
            continue
        if text_of(row, "Key").strip() == key:
            return row
    return None


def rows_between(monday: dt.date, sunday: dt.date):
    """The Logbook rows dated inside the week, excluding sealed ones."""
    filt = {"and": [
        {"property": "Date", "date": {"on_or_after": monday.isoformat()}},
        {"property": "Date", "date": {"on_or_before": sunday.isoformat()}},
    ]}
    try:
        rows = list(L.query_data_source(L.DS["Logbook"], filter=filt, page_size=100))
    except Exception:                                  # noqa: BLE001
        rows = list(L.query_data_source(L.DS["Logbook"], page_size=100))
        keep = []
        for r in rows:
            d = (r["properties"].get("Date") or {}).get("date") or {}
            start = (d.get("start") or "")[:10]
            if start and monday.isoformat() <= start <= sunday.isoformat():
                keep.append(r)
        rows = keep
    out = []
    for r in rows:
        if text_of(r, "Access") == "Sealed":
            continue
        out.append(r)
    return out


def rollup(rows):
    """The six dimension lines, with the streams that fired."""
    by_dim = defaultdict(lambda: {"count": 0, "streams": Counter(), "measure": 0.0,
                                  "units": Counter(), "net": 0.0})
    for r in rows:
        dim = text_of(r, "Dimension") or "unassigned"
        cell = by_dim[dim]
        cell["count"] += 1
        stream = text_of(r, "Stream")
        if stream:
            cell["streams"][stream] += 1
        val = (r["properties"].get("Value") or {}).get("number")
        if val is not None:
            cell["measure"] += val
            unit = text_of(r, "Unit")
            cell["units"][unit or "count"] += 1
            amt = (r["properties"].get("Amount") or {}).get("formula", {}).get("number")
            if amt is not None:
                cell["net"] += amt
    return by_dim


def line_for(dim: str, cell: dict, prev: dict) -> str:
    count = cell["count"]
    pcount = prev.get("count", 0)
    if pcount:
        delta = count - pcount
        arrow = "up" if delta > 0 else ("down" if delta < 0 else "flat")
        trend = f"{arrow} from {pcount}"
    else:
        trend = "no prior week"
    bits = [f"{count} entries ({trend})"]
    if cell["measure"]:
        units = ", ".join(f"{u}" for u in cell["units"])
        bits.append(f"measure {cell['measure']:g} {units}")
    if cell["net"]:
        bits.append(f"net {cell['net']:g}")
    if cell["streams"]:
        top = ", ".join(f"{s} ×{n}" for s, n in cell["streams"].most_common(3))
        bits.append(top)
    return f"  {dim:11} " + " · ".join(bits)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", help="ISO week, YYYY-Www")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--print", dest="show", action="store_true", help="print the rollup, write nothing")
    args = ap.parse_args()

    today = dt.datetime.now(IST).date()
    iso = today.isocalendar()
    if args.week:
        y, w = args.week.split("-W")
        iso_year, iso_week = int(y), int(w)
    else:
        iso_year, iso_week = iso.year, iso.week

    monday, sunday = week_bounds(iso_year, iso_week)
    prev_monday, prev_sunday = week_bounds(*(monday - dt.timedelta(days=7)).isocalendar()[:2])
    print(f"week {iso_year}-W{iso_week:02d}  {monday} .. {sunday}")

    rows = rows_between(monday, sunday)
    prev_rows = rows_between(prev_monday, prev_sunday)
    print(f"  rows this week: {len(rows)}   last week: {len(prev_rows)}")

    by_dim = rollup(rows)
    prev_dim = rollup(prev_rows)

    lines = []
    for dim in DIMENSIONS:
        cell = by_dim.get(dim, {"count": 0, "streams": Counter(), "measure": 0.0,
                                "units": Counter(), "net": 0.0})
        prev = prev_dim.get(dim, {})
        lines.append(line_for(dim, cell, prev))
    extra = [d for d in by_dim if d not in DIMENSIONS]
    for d in sorted(extra):
        lines.append(line_for(d, by_dim[d], prev_dim.get(d, {})))

    body = "\n".join(lines)
    print(body)

    if args.show or args.dry_run:
        return 0

    week = cadence_week(iso_year, iso_week)
    if not week:
        print(f"  no Cadence week row for {iso_year}-W{iso_week:02d} — nothing written")
        return 1
    existing = L.read_body(week["id"]) or ""
    kept = existing.split(ROLLUP_HEADING)[0].rstrip()
    section = f"{ROLLUP_HEADING}\n\n_A rollup, not a review. The judgment is yours._\n\n{body}\n"
    L.write_body(week["id"], section, replace=False)
    print(f"  wrote the rollup into the Cadence week {iso_year}-W{iso_week:02d} body")
    return 0


if __name__ == "__main__":
    sys.exit(main())
