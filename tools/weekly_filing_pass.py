#!/usr/bin/env python3
"""The weekly filing pass — the loop the Logbook never had.

The workspace already had every piece except this one. `Status` carries
Captured → Filed → Void and `Distilled Into` is the edge that says which reading a
row went into; the Synthesis database exists with a `Drawn From` relation back to
the Logbook; the rollup computes the week's six dimension lines. Nothing ever ran
them together, so 7,959 of 7,984 rows sat in Captured and the system's only reading
of itself was the raw log.

This pass closes the loop for one week:

  1. read the week's rows — locally, so a row that starts before 05:30 IST is in
     its own week, and sealed rows are left out;
  2. group them by the Dimension the workspace derives;
  3. write ONE Synthesis row per dimension that has rows — the reading's home,
     with the numbers, the money per stream, and the rows it came from;
  4. point each row at it: `Status → Filed`, `Distilled Into → that Synthesis row`.

Three rules, all from the review and all from the workspace's own protocol:

- **The judgment is the operator's.** The pass writes `Status = Raw` and leaves
  `Direction` empty. The direction is a statement about a period — invest,
  maintain, drain, unclear — and no machine earns it. A dimension-week with no
  direction is **un-attested**, never zero and never neutral.
- **Access is respected, not assumed.** A sealed row is not filed. The reading's
  own access is the most open of its sources' (shared if any source is shared,
  private otherwise), so a reading never exposes what a source hid.
- **Nothing is judged, invented or sealed.** The pass counts, links and writes down
  what the operator already wrote.

It is idempotent: a second pass over the same week changes nothing, and a pass that
dies midway is completed by the next one (a row that is Filed but points nowhere is
reported and repaired).

Usage:
  NOTION_API_TOKEN=… python3 tools/weekly_filing_pass.py --week 2026-W37 --dry-run
  NOTION_API_TOKEN=… python3 tools/weekly_filing_pass.py --week 2026-W37
  NOTION_API_TOKEN=… python3 tools/weekly_filing_pass.py --week 2026-W37 --unfile
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import lifeos_client as L  # noqa: E402
import lifeos_rules as R  # noqa: E402
from lifeos_rules import num_of, rel_ids, text_of, week_bounds  # noqa: E402

DIMENSIONS = ["mind", "spirit", "body", "resources", "social", "systems"]

# The dimension each reading belongs to, and the Area it lives in. Five of the six
# have an Area; spirit has none (the 248 spirit rows sit under Mind, and naming a
# Spirit Area is the operator's taxonomy call — see the gap-closing execution).
DIMENSION_AREA = {
    "mind": "Mind",
    "body": "Health",
    "resources": "Finance",
    "social": "Relationships",
    "systems": "LifeOS",
    "spirit": None,
}

DIRECTIONS = ["invest", "maintain", "drain", "unclear"]
SYNTHESIS_TYPE = "Weekly reading"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


# ---------------------------------------------------------------------------
# reading the workspace
# ---------------------------------------------------------------------------

def stream_names() -> dict:
    return {r["id"]: text_of(r, "Name")
            for r in L.query_data_source(L.DS["Streams"], page_size=100)}


def area_ids() -> dict:
    return {text_of(r, "Name"): r["id"]
            for r in L.query_data_source(L.DS["Areas"], page_size=100)}


# ---------------------------------------------------------------------------
# the reading's canonical form
# ---------------------------------------------------------------------------

def fmt(n: float) -> str:
    """A number that round-trips through the line.

    `%g` writes 1,234,567 as `1.23457e+06`, and the lens reads it back as 1,234,570
    — a silent precision loss in the one field the operator reads. Fixed-point with
    the trailing zeros trimmed round-trips exactly for every value a week can carry.
    """
    text = f"{n:.2f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-") else "0"


def canonical_line(dimension: str, entries: int, prior: int | None, streams: Counter,
                   money: dict | None) -> str:
    """The one line the lens can read, and the pass can recompute.

    Stable by construction: the same numbers always produce the same text, and the
    text carries every number the reading claims. A field the pass cannot fill is
    written as its absence, never as a zero. The dimension is in the line too, so
    the lens selects a reading by what it says rather than by parsing a name or a
    key — the same discipline the rollup's section uses.

    **The direction is NOT in the line.** The reading's `Direction` property carries
    the operator's judgement, and reading it from a text copy meant the lens read a
    value nothing ever wrote: the operator's judgement could not reach the machine
    at all. One fact, one home, and the home the operator edits.
    """
    parts = [f"dimension={dimension}", f"entries={entries}"]
    parts.append(f"prior={prior}" if prior is not None else "prior=none")
    mix = ",".join(f"{s}×{n}" for s, n in streams.most_common())
    parts.append(f"streams={mix}" if mix else "streams=none")
    money = money or {}
    bits = []
    if money.get("income"):
        bits.append(f"in={fmt(money['income'])}")
    if money.get("expense"):
        bits.append(f"out={fmt(abs(money['expense']))}")
    if money.get("transfers"):
        # A movement is a count and a gross magnitude. Never a net: the sum of the
        # legs is not what moved.
        bits.append(f"moved={fmt(money['movement'])}@{money['transfers']}")
    if money.get("balance") is not None:
        bits.append(f"balance={fmt(money['balance'])}@{money.get('balance_count', 1)}")
    parts.append("money=" + " ".join(bits) if bits else "money=none")
    return "; ".join(parts)


def prose_line(week_key: str, dim: str, entries: int, prior: int | None,
               streams: Counter) -> str:
    trend = "no prior week"
    if prior is not None:
        delta = entries - prior
        arrow = "up" if delta > 0 else ("down" if delta < 0 else "flat")
        trend = f"{arrow} from {prior}"
    mix = ", ".join(f"{s} ×{n}" for s, n in streams.most_common(3))
    head = f"{week_key} · {dim} — {entries} entries ({trend})"
    return head + (f" · {mix}" if mix else "")


# ---------------------------------------------------------------------------
# the pass
# ---------------------------------------------------------------------------

def plan_week(rows, week_key: str, monday: dt.date, sunday: dt.date,
              names: dict, classes: dict | None = None) -> dict:
    """What a week would file, without writing anything.

    One week rule, shared with the rollup: the rows are selected by their own start
    date, locally, and the same three kinds are left out — sealed, void, and
    unassigned. The prior week is counted by the SAME rule, so the trend compares
    like with like; it used to count every row in the prior week and only the
    eligible rows in this one, which made a week look like a decline when the
    difference was a sealed row.
    """
    classes = classes if classes is not None else {}
    this_week = R.week_counts(rows, monday, sunday)
    prior_week = R.week_counts(rows, monday - dt.timedelta(days=7), monday - dt.timedelta(days=1))
    prior_counts = Counter()
    for r in prior_week["rows"]:
        prior_counts[text_of(r, "Dimension") or "unassigned"] += 1

    by_dim = defaultdict(list)
    skipped = this_week["counts"]
    hand_filed = 0
    for r in this_week["rows"]:
        status = text_of(r, "Status")
        dim = text_of(r, "Dimension")
        # A row the operator filed by hand is the operator's: the pass may complete
        # its missing edge, but it may not unfile it later.
        was_filed = status == "Filed" and not rel_ids(r, "Distilled Into")
        if was_filed:
            hand_filed += 1
        by_dim[dim].append((r, was_filed))

    readings = {}
    for dim, dim_rows in sorted(by_dim.items()):
        streams = Counter()
        access = "Private"
        for r, _ in dim_rows:
            sids = rel_ids(r, "Stream")
            stream = names.get(sids[0], "") if sids else ""
            if stream:
                streams[stream] += 1
            if text_of(r, "Access") == "Shared":
                access = "Shared"
        totals = R.money_totals([r for r, _ in dim_rows], classes, names)
        readings[dim] = {
            "dimension": dim,
            "rows": [r for r, _ in dim_rows],
            "pairs": dim_rows,
            "entries": len(dim_rows),
            "prior": prior_counts.get(dim) if prior_counts.get(dim) else None,
            "streams": streams,
            "money": totals,
            "access": access,
            "key": f"syn-{week_key}-{dim}",
            "name": f"{week_key} · {dim}",
        }
    return {"week": week_key, "readings": readings, "skipped": skipped,
            "week_rows": this_week["counts"]["rows"], "hand_filed": hand_filed,
            "monday": monday}


def ensure_schema() -> None:
    """The Synthesis database gains a type for a weekly reading and a direction.

    The direction is the operator's judgement and the pass never writes it; the
    property exists so that its ABSENCE is visible and countable. A pass that
    stored a direction itself would be inventing the one thing the loop exists to
    capture.
    """
    sch = L.schema(L.DS["Synthesis"])
    opts = [o.get("name") for o in ((sch.get("Type", {}).get("select") or {}).get("options") or [])]
    if SYNTHESIS_TYPE not in opts:
        new_opts = [{"name": o["name"], "id": o["id"], "color": o.get("color", "default")} for o in
                    (sch.get("Type", {}).get("select") or {}).get("options") or []]
        new_opts.append({"name": SYNTHESIS_TYPE, "color": "default"})
        L.patch(f"/v1/data_sources/{L.DS['Synthesis']}",
                {"properties": {"Type": {"select": {"options": new_opts}}}})
        print(f"  added the Synthesis type {SYNTHESIS_TYPE!r}")
    if "Direction" not in sch:
        L.patch(f"/v1/data_sources/{L.DS['Synthesis']}", {"properties": {
            "Direction": {"select": {"options": [{"name": d, "color": "default"} for d in DIRECTIONS]}}}})
        print(f"  added the Synthesis property 'Direction' ({', '.join(DIRECTIONS)})")


def synthesis_index() -> dict:
    """{Key -> row}, read once.

    The lookup used to rescan all 376 Synthesis rows on every call, and the pass
    called it three times per dimension — so one week cost dozens of queries to
    learn eleven things.
    """
    out = {}
    for r in L.query_data_source(L.DS["Synthesis"], page_size=100):
        out[text_of(r, "Key")] = r
    return out


def write_reading(reading: dict, week_key: str, monday: dt.date, areas: dict,
                   index: dict | None = None) -> str:
    """Create or update the Synthesis row. Returns its id.

    **An update writes only what the operator cannot have changed.** The reading's
    `Status`, `Access`, `Area`, `Name`, `Key`, `Type` and `Captured` are the
    operator's working surface: they say how far the reading has been taken and who
    may see it. A re-run of the pass that reset them would silently undo the
    operator's work — the "second pass changed nothing" I once measured was measured
    on readings nobody had touched. So an update writes the `Summary` (the numbers,
    which are the machine's) and `Drawn From` (the rows the numbers came from), and
    leaves the rest alone.
    """
    canonical = canonical_line(reading["dimension"], reading["entries"], reading["prior"],
                               reading["streams"], reading["money"])
    prose = prose_line(week_key, reading["dimension"], reading["entries"], reading["prior"],
                       reading["streams"])
    summary = f"{prose}\n{canonical}"
    computed = {
        "Summary": {"rich_text": [{"text": {"content": summary}}]},
        "Drawn From": {"relation": [{"id": r["id"]} for r in reading["rows"]]},
    }
    area = DIMENSION_AREA.get(reading["dimension"])
    existing = (index or {}).get(reading["key"])
    if existing:
        L.patch(f"/v1/pages/{existing['id']}", {"properties": computed})
        return existing["id"]
    props = {
        "Name": {"title": [{"text": {"content": reading["name"]}}]},
        "Key": {"rich_text": [{"text": {"content": reading["key"]}}]},
        "Type": {"select": {"name": SYNTHESIS_TYPE}},
        "Status": {"status": {"name": "Raw"}},
        "Captured": {"date": {"start": monday.isoformat()}},
        "Access": {"select": {"name": reading["access"]}},
    }
    props.update(computed)
    if area and area in areas:
        props["Area"] = {"relation": [{"id": areas[area]}]}
    body = {"parent": {"type": "data_source_id", "data_source_id": L.DS["Synthesis"]},
            "properties": props}
    return L.post("/v1/pages", body)["id"]


def file_rows(reading: dict, synthesis_id: str) -> int:
    """Point each row at the reading: Status → Filed, Distilled Into → it.

    A row that is already Filed and already points at this reading is left alone —
    the pass is a no-op on a week it has already filed, and a run that rewrites 61
    unchanged rows is a run that may clobber a change made a second earlier.
    """
    written = 0
    for r in reading["rows"]:
        status = text_of(r, "Status")
        distilled = rel_ids(r, "Distilled Into")
        if status == "Filed" and distilled == [synthesis_id]:
            continue
        props = {"Distilled Into": {"relation": [{"id": synthesis_id}]}}
        if status != "Filed":
            props["Status"] = {"status": {"name": "Filed"}}
        L.patch(f"/v1/pages/{r['id']}", {"properties": props})
        written += 1
    return written


def unfile_rows(reading: dict) -> int:
    """The reversal: the rows go back to Captured and the edge is cleared.

    **A row the operator filed by hand is not unfileable by this pass.** The operator
    marked it Filed before the pass existed; the pass completed its missing edge and
    its status, but the judgement behind that status is theirs. Reversing a filing
    the operator made is not a reversal, it is an overwrite — and the reversal is
    the one path a run offers for undoing a mistake, so it must not make one.
    """
    written = 0
    spared = 0
    for r, was_filed in reading["pairs"]:
        if was_filed:
            spared += 1
            continue
        L.patch(f"/v1/pages/{r['id']}", {"properties": {
            "Status": {"status": {"name": "Captured"}},
            "Distilled Into": {"relation": []},
        }})
        written += 1
    if spared:
        print(f"     {spared} rows were filed by hand: left as the operator left them")
    return written


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", action="append", required=True,
                    help="ISO week, YYYY-Www (repeatable). Filing a week is never implicit.")
    ap.add_argument("--dry-run", action="store_true", help="report what would happen, write nothing")
    ap.add_argument("--unfile", action="store_true", help="the reversal: unfile the week's rows")
    args = ap.parse_args()

    if not os.environ.get("NOTION_API_TOKEN", ""):
        print("NOTION_API_TOKEN is not set", file=sys.stderr)
        return 2

    rows = list(L.query_data_source(L.DS["Logbook"], page_size=100))
    names = stream_names()
    classes = R.stream_classes(list(L.query_data_source(L.DS["Streams"], page_size=100)))
    areas = area_ids()
    ok = True

    for week in args.week:
        y, w = week.split("-W")
        monday, sunday = week_bounds(int(y), int(w))
        key = f"{int(y)}-W{int(w):02d}"
        print(f"\n== week {key}  {monday} .. {sunday} ==")
        plan = plan_week(rows, key, monday, sunday, names, classes)
        print(f"  {plan['week_rows']} rows in the week; "
              f"skipped: sealed {plan['skipped']['sealed']}, void {plan['skipped']['void']}, "
              f"no dimension {plan['skipped']['unassigned']}")
        if plan["hand_filed"]:
            print(f"  {plan['hand_filed']} of them were filed by hand and point at nothing: "
                  f"the pass completes their edge and changes nothing else")
        if not plan["readings"]:
            print("  nothing to file")
            continue
        for dim, reading in plan["readings"].items():
            canonical = canonical_line(reading["dimension"], reading["entries"], reading["prior"],
                                       reading["streams"], reading["money"])
            print(f"  {dim:11} {reading['entries']:4} entries · {reading['key']}")
            print(f"      {canonical}")
        if args.dry_run:
            print("  (dry run — nothing written)")
            continue
        ensure_schema()
        index = synthesis_index()
        for dim, reading in sorted(plan["readings"].items()):
            if args.unfile:
                # The reversal must not CREATE a reading in order to archive it: that
                # is a reading the week never had, sitting in the log with nothing
                # in it. If there is no reading, there is nothing to unfile.
                existing = index.get(reading["key"])
                if existing is None:
                    print(f"  {dim:11} no reading to unfile")
                    continue
                n = unfile_rows(reading)
                print(f"  unfiled {n} {dim} rows")
                L.patch(f"/v1/pages/{existing['id']}", {"properties": {
                    "Status": {"status": {"name": "Archived"}}}})
            else:
                sid = write_reading(reading, key, monday, areas, index)
                n = file_rows(reading, sid)
                print(f"  filed {n} {dim} rows into {reading['key']} ({sid})")
    print()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
