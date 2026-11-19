#!/usr/bin/env python3
"""The weekly dimension rollup — the input to the weekly review, not the review.

The workspace's own protocol says it plainly: "The review is a judgment, not a
rollup. The rollups are the input." So this computes the six dimension lines for
a week, compares them with the week before, and writes them into the Cadence
week's page body for the operator to judge. It does NOT mark the week reviewed,
and it does NOT file any Logbook row: filing belongs to the filing pass, and the
judgment belongs to the operator.

What it computes, per dimension:
  - the number of entries
  - the streams that fired, so the kind is visible without opening every row
  - the direction against the previous week
  - the money, **per stream**, each under its own stream's rule

The money is per stream because the streams' `Value Means` say what each number is.
"Income — INR, positive = money in." "Expense — INR, negative = money out."
"Transfer — INR, sign as written. Never summed into Expense or Income." A single
"net" across a dimension sums a balance into a flow and a movement into an income,
which is the class of error the retired Amount column died of.

The section is replaced, not appended: the rollup writes between its own heading and
the next heading, so re-running it changes nothing and the operator's review — which
lives under the next heading — is never touched.

Usage:
  weekly_dimension_rollup.py [--week YYYY-Www] [--dry-run] [--print]
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))

import lifeos_client as L  # noqa: E402
import lifeos_rules as R  # noqa: E402
from lifeos_rules import num_of, text_of  # noqa: E402

DIMENSIONS = ["mind", "spirit", "body", "resources", "social", "systems"]
ROLLUP_HEADING = "The rollup"
ROLLUP_NOTE = "A rollup, not a review. The judgment is yours."
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def stream_names() -> dict:
    """The Streams database's ids to names.

    `Stream` on the Logbook is a RELATION, so the name is not in the row: it is in
    the row's relation target. The rollup read the relation as text and found
    nothing, which is why the "the streams that fired" half of every line has been
    empty since the rollup was written — a feature that read as working because the
    line still had a count in it.
    """
    out = {}
    for r in L.query_data_source(L.DS["Streams"], page_size=100):
        out[r["id"]] = text_of(r, "Name")
    return out


def stream_of(row, names: dict) -> str:
    prop = (row.get("properties") or {}).get("Stream") or {}
    rel = prop.get("relation") or []
    if not rel:
        return ""
    return names.get(rel[0].get("id"), "")


def week_bounds(iso_year: int, iso_week: int):
    monday = dt.date.fromisocalendar(iso_year, iso_week, 1)
    return monday, monday + dt.timedelta(days=6)


def cadence_week(iso_year: int, iso_week: int):
    rows = L.query_data_source(L.DS["Cadence"], page_size=100)
    key = f"{iso_year}-W{iso_week:02d}"
    for r in rows:
        if text_of(r, "Name") == key:
            return r
    return None


def rows_between(monday: dt.date, sunday: dt.date) -> list:
    """The week's rows, under the ONE week rule.

    The week is computed LOCALLY, from each row's own start date. A server-side
    `Date on_or_after` filter does not agree with the operator's week: Notion
    evaluates the boundary in UTC, so a row that starts at 00:00 or 01:00 IST on the
    Monday falls before the boundary and is dropped without a word. Measured on
    2026-W37: the filter returned 27 rows, the local rule 29 — the two missing were
    a Reels row at 00:00 and a Sleep row at 01:00. Every row logged before 05:30 IST
    was invisible to its own week's rollup, and the rollup for the first real week
    under-reported the body by two entries.

    The same three kinds are left out as the filing pass leaves out — sealed, void
    and unassigned — because one week has one number. This tool used to drop only
    the sealed ones, so the Cadence page and the reading disagreed by however many
    void or unassigned rows the week carried.
    """
    rows = list(L.query_data_source(L.DS["Logbook"], page_size=100))
    return R.week_rows(rows, monday, sunday)


def stream_of(row, names: dict) -> str:
    prop = (row.get("properties") or {}).get("Stream") or {}
    rel = prop.get("relation") or []
    if not rel:
        return ""
    return names.get(rel[0].get("id"), "")


def week_bounds(iso_year: int, iso_week: int):
    monday = dt.date.fromisocalendar(iso_year, iso_week, 1)
    return monday, monday + dt.timedelta(days=6)


def cadence_week(iso_year: int, iso_week: int):
    rows = L.query_data_source(L.DS["Cadence"], page_size=100)
    key = f"{iso_year}-W{iso_week:02d}"
    for r in rows:
        if text_of(r, "Name") == key:
            return r
    return None


def rows_between(monday: dt.date, sunday: dt.date):
    """The Logbook rows dated inside the week, excluding sealed ones.

    The week is computed LOCALLY, from each row's own start date. A server-side
    `Date on_or_after` filter does not agree with the operator's week: Notion
    evaluates the boundary in UTC, so a row that starts at 00:00 or 01:00 IST on the
    Monday falls before the boundary and is dropped without a word. Measured on
    2026-W37: the filter returned 27 rows, the local rule 29 — the two missing were
    a Reels row at 00:00 and a Sleep row at 01:00. Every row logged before 05:30 IST
    was invisible to its own week's rollup, and the rollup for the first real week
    under-reported the body by two entries.

    Sealed rows are excluded: a sealed row is not the operator's to publish, and a
    rollup that names it would put it in the open.
    """
    rows = []
    for r in L.query_data_source(L.DS["Logbook"], page_size=100):
        raw = ((r.get("properties") or {}).get("Date") or {}).get("date") or {}
        start = raw.get("start")
        if not start:
            continue
        day = dt.date.fromisoformat(start[:10])
        if monday <= day <= sunday:
            if text_of(r, "Access") == "Sealed":
                continue
            rows.append(r)
    return rows


def rollup(rows, names: dict | None = None, classes: dict | None = None):
    """The six dimension cells, with the streams that fired and the money.

    The money is counted under each stream's DECLARED class — the Streams table's
    `Money Class`, which is where the operator corrects it. Income and expense are
    summed with their own signs; a transfer is a movement and is counted and
    measured gross, never net; a balance is the latest snapshot; anything else with
    a Value is a measure of the thing (minutes, kcal) and is never money.
    """
    names = names if names is not None else {}
    classes = classes if classes is not None else {}
    by_dim = defaultdict(lambda: {"count": 0, "streams": Counter(), "money": defaultdict(float),
                                  "money_rows": Counter(), "transfers": 0, "movement": 0.0,
                                  "balance": None, "balance_count": 0})
    for r in rows:
        dim = text_of(r, "Dimension") or "unassigned"
        cell = by_dim[dim]
        cell["count"] += 1
        stream = stream_of(r, names)
        if stream:
            cell["streams"][stream] += 1
        val = num_of(r, "Value")
        if val is None:
            continue
        kind = R.stream_class_of(r, classes)
        if kind == R.INCOME:
            cell["money"]["Income"] += val
            cell["money_rows"]["Income"] += 1
        elif kind == R.EXPENSE:
            cell["money"]["Expense"] += val
            cell["money_rows"]["Expense"] += 1
        elif kind == R.TRANSFER:
            cell["transfers"] += 1
            cell["movement"] += abs(val)
        elif kind == R.BALANCE:
            cell["balance_count"] += 1
            cell["balance"] = val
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
    money = cell.get("money") or {}
    if money:
        parts = []
        for stream in sorted(money, key=lambda s: -abs(money[s])):
            total = money[stream]
            if not total:
                continue
            rows_n = cell["money_rows"][stream]
            parts.append(f"{stream} {total:,.0f} over {rows_n} row{'s' if rows_n != 1 else ''}")
        if parts:
            bits.append(" · ".join(parts))
    if cell.get("transfers"):
        bits.append(f"moved between accounts {cell['movement']:,.0f} over "
                    f"{cell['transfers']} rows, one leg each, never a net")
    if cell.get("balance") is not None:
        bits.append(f"balance {cell['balance']:,.0f} (latest of {cell.get('balance_count', 0)} "
                    f"snapshots)")
    if cell["streams"]:
        top = ", ".join(f"{s} ×{n}" for s, n in cell["streams"].most_common(3))
        bits.append(top)
    return f"  {dim:11} " + " · ".join(bits)


# ---------------------------------------------------------------------------
# the section, replaced rather than appended
# ---------------------------------------------------------------------------

def _plain(block) -> str:
    kind = block.get("type")
    payload = block.get(kind) or {}
    return "".join(r.get("plain_text", "") for r in payload.get("rich_text") or [])


def blocks_of(page_id) -> list:
    blocks, cursor = [], None
    while True:
        path = f"/v1/blocks/{page_id}/children?page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        data = L.get(path)
        blocks.extend(data.get("results") or [])
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
    return blocks


def _delete(block_id: str) -> None:
    L.request("DELETE", f"/v1/blocks/{block_id}")


def _append_paragraph(page_id: str, text: str, after: str | None) -> str:
    """Write one paragraph after `after`, and return the new block's id.

    The id matters: Notion's `after` anchor places the new block directly after the
    block it names, so writing six lines all with the same anchor (the heading) puts
    each one ABOVE the one before it — the section renders in reverse, which is what
    the live W37 page did until this was fixed. Chaining the anchor gives the order
    that was written.
    """
    body = {"children": [{
        "object": "block",
        "type": "paragraph",
        "paragraph": {"rich_text": [{"type": "text", "text": {"content": text}}]},
    }]}
    if after:
        body["after"] = after
    resp = L.patch(f"/v1/blocks/{page_id}/children", body)
    children = (resp or {}).get("results") or []
    return children[0].get("id") if children else (after or "")


def replace_section(page_id: str, lines: list) -> tuple[int, int]:
    """Replace the rollup's own blocks. Returns (deleted, written).

    The section runs from the heading named "The rollup" to the next heading of the
    same level, so the operator's review — which lives under the next heading — is
    never read as part of the rollup and never deleted. A page with no rollup
    heading gets one appended at the end.
    """
    blocks = blocks_of(page_id)
    start = None
    for i, b in enumerate(blocks):
        if b.get("type") in ("heading_1", "heading_2", "heading_3") and _plain(b).strip() == ROLLUP_HEADING:
            start = i
            break
    deleted = 0
    if start is None:
        L.patch(f"/v1/blocks/{page_id}/children", {"children": [{
            "object": "block", "type": "heading_2",
            "heading_2": {"rich_text": [{"type": "text", "text": {"content": ROLLUP_HEADING}}]},
        }]})
        blocks = blocks_of(page_id)
        start = len(blocks) - 1
    else:
        for b in blocks[start + 1:]:
            if b.get("type") in ("heading_1", "heading_2", "heading_3"):
                break
            _delete(b["id"])
            deleted += 1
    # The anchor chains: each block goes after the one before it, so the section
    # reads in the order it was written. The note closes the section, where it has
    # always been read.
    cursor = blocks[start]["id"]
    for line in lines:
        cursor = _append_paragraph(page_id, line.strip(), cursor)
    cursor = _append_paragraph(page_id, ROLLUP_NOTE, cursor)
    return deleted, len(lines) + 1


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

    names = stream_names()
    classes = R.stream_classes(list(L.query_data_source(L.DS["Streams"], page_size=100)))
    by_dim = rollup(rows, names, classes)
    prev_dim = rollup(prev_rows, names, classes)

    lines = []
    for dim in DIMENSIONS:
        cell = by_dim.get(dim, {"count": 0, "streams": Counter(), "money": defaultdict(float),
                                "money_rows": Counter()})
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
    deleted, written = replace_section(week["id"], lines)
    print(f"  replaced the rollup in the Cadence week {iso_year}-W{iso_week:02d} "
          f"({deleted} old block{'s' if deleted != 1 else ''} removed, {written} written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
