#!/usr/bin/env python3
"""Measure the live Life-OS state for the gaps the context-pack round named.

Round 1 (stage-diagnostics/research/audits/context-pack-2026-11-11-round1)
verified nine findings and could not settle five of them, because they need
reads the pack could not carry. This script is those five reads, taken from
the live workspace, plus the measurements the execution plan needs:

  1. the 24 Filed rows: how they got there, and whether their `Distilled Into`
     resolves to a real Synthesis row;
  2. `Value` by Type -- does any non-Money row carry a measure, or is the
     measure slot still Money-only?
  3. the schema presence of `Period`, `Evidences` and `Duration` -- the
     23 - 5 + 1 = 19 arithmetic leaves them present, and the code-reader
     evidence ("zero readers") does not prove absence;
  4. whether the Cadence weeks W38..W45 carry rollup lines, and in what form;
  5. the Logbook's views -- whether any filters on a retired property.

It also measures the Trajectory's axis rows (what a confirmed reading would
land on) and the Synthesis database (the filing pass's home).

Read-only. It writes two files and touches nothing else:

  _kernel/round1_gaps_measured.json   the machine-readable snapshot
  _kernel/round1_gaps_measured.txt    the human-readable one

Usage:
  NOTION_API_TOKEN=... python3 tools/measure_round1_gaps.py
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))

import lifeos_client as L  # noqa: E402

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_kernel")
MONEY_STREAM_CLASSES = ("Income", "Expense", "Transfer", "Investment", "Debt", "Asset", "Flow")


def text_of(page, name) -> str:
    """The plain text of a property, whatever its shape."""
    prop = (page.get("properties") or {}).get(name) or {}
    t = prop.get("type")
    if t == "title":
        return "".join(r.get("plain_text", "") for r in prop.get("title") or [])
    if t == "rich_text":
        return "".join(r.get("plain_text", "") for r in prop.get("rich_text") or [])
    if t == "select":
        return (prop.get("select") or {}).get("name") or ""
    if t == "status":
        return (prop.get("status") or {}).get("name") or ""
    if t == "formula":
        f = prop.get("formula") or {}
        if f.get("type") == "string":
            return f.get("string") or ""
        if f.get("type") == "number":
            return "" if f.get("number") is None else str(f["number"])
    if t == "relation":
        return ", ".join(r.get("id", "") for r in prop.get("relation") or [])
    return ""


def num_of(page, name):
    prop = (page.get("properties") or {}).get(name) or {}
    if prop.get("type") == "number":
        return prop.get("number")
    if prop.get("type") == "formula":
        f = prop.get("formula") or {}
        if f.get("type") == "number":
            return f.get("number")
    return None


def rel_of(page, name) -> list:
    prop = (page.get("properties") or {}).get(name) or {}
    if prop.get("type") == "relation":
        return [r.get("id") for r in prop.get("relation") or []]
    return []


def schema_of(ds_id) -> dict:
    """The data source's properties: name -> type."""
    raw = L.get(f"/v1/data_sources/{ds_id}")
    return {name: (prop or {}).get("type") for name, prop in (raw.get("properties") or {}).items()}


def query_all(ds_id) -> list:
    rows = []
    cursor = None
    while True:
        path = f"/v1/data_sources/{ds_id}/query"
        body = {"page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        data = L.post(path, body)
        rows.extend(data.get("results") or [])
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
    return rows


def block_children(page_id) -> list:
    """The blocks under a page, following pagination."""
    blocks = []
    cursor = None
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


def main() -> int:
    if not os.environ.get("NOTION_API_TOKEN", ""):
        print("NOTION_API_TOKEN is not set", file=sys.stderr)
        return 2

    out: dict = {}
    lines: list = []

    def say(s=""):
        print(s, flush=True)
        lines.append(s)

    # ---- schemas -------------------------------------------------------
    schemas = {name: schema_of(ds_id) for name, ds_id in L.DS.items() if ds_id}
    out["schemas"] = schemas
    say("=" * 72)
    say("THE SCHEMAS AS THEY STAND")
    say("=" * 72)
    for name, props in sorted(schemas.items()):
        say(f"  {name:11} {len(props):2} properties: {', '.join(sorted(props))}")

    logbook_props = schemas.get("Logbook", {})
    out["logbook_property_types"] = logbook_props
    for prop in ("Period", "Evidences", "Duration", "Span", "Amount", "Subtype",
                 "Week Label", "Month Label", "Quarter Label"):
        say(f"  Logbook.{prop:14} -> {logbook_props.get(prop, 'ABSENT')}")

    # ---- the Logbook rows ----------------------------------------------
    say()
    say("=" * 72)
    say("THE LOGBOOK, EVERY ROW")
    say("=" * 72)
    rows = query_all(L.DS["Logbook"])
    out["logbook_rows"] = len(rows)

    status = Counter()
    type_count = Counter()
    value_by_type = defaultdict(lambda: {"with_value": 0, "with_unit": 0, "total": 0})
    stream_by_type = defaultdict(int)
    stream_names = {}
    if L.DS.get("Streams"):
        srows = query_all(L.DS["Streams"])
        stream_names = {r["id"]: text_of(r, "Name") for r in srows}
        out["streams_rows"] = len(srows)
    filed = []
    involved = 0
    distilled_ids = Counter()
    area_rows = 0
    for r in rows:
        p = r.get("properties") or {}
        ty = text_of(r, "Type")
        st = text_of(r, "Status")
        status[st] += 1
        type_count[ty] += 1
        v = num_of(r, "Value")
        if v is not None:
            value_by_type[ty]["with_value"] += 1
        if text_of(r, "Unit"):
            value_by_type[ty]["with_unit"] += 1
        value_by_type[ty]["total"] += 1
        sids = rel_of(r, "Stream")
        if sids:
            stream_by_type[ty] += 1
        if rel_of(r, "Involves"):
            involved += 1
        if rel_of(r, "Area"):
            area_rows += 1
        d = rel_of(r, "Distilled Into")
        if d:
            distilled_ids[d[0]] += 1
        if st == "Filed":
            filed.append({
                "id": r["id"],
                "name": text_of(r, "Name")[:80],
                "date": text_of(r, "Date"),
                "type": ty,
                "stream": stream_names.get(sids[0], "") if sids else "",
                "distilled_into": d,
                "summary": text_of(r, "Summary")[:80],
            })
    out["status"] = dict(status)
    out["type_count"] = dict(type_count)
    out["value_by_type"] = {k: dict(v) for k, v in value_by_type.items()}
    out["stream_by_type"] = dict(stream_by_type)
    out["rows_with_involves"] = involved
    out["rows_with_area"] = area_rows
    out["filed_rows"] = filed
    out["distilled_into_counts"] = {k: v for k, v in distilled_ids.items()}

    say(f"  rows {len(rows)}")
    say(f"  status {dict(status)}")
    say(f"  type   {dict(type_count)}")
    say("  Value/Unit by Type:")
    for ty in sorted(value_by_type):
        cell = value_by_type[ty]
        say(f"    {ty:12} {cell['with_value']:5}/{cell['total']:<5} carry a Value · "
            f"{cell['with_unit']:5} carry a Unit · {stream_by_type.get(ty, 0):5} carry a Stream")
    say(f"  rows carrying Involves: {involved}")
    say(f"  rows carrying Area: {area_rows}")
    say(f"  rows carrying Distilled Into: {sum(distilled_ids.values())} "
        f"across {len(distilled_ids)} targets")
    say(f"  the {len(filed)} Filed rows:")
    for f in filed:
        say(f"    {f['date']:10} {f['type']:12} {f['name'][:44]:46} "
            f"stream={f['stream'][:20]:22} distilled={f['distilled_into']}")

    # ---- Synthesis: the filing pass's home ------------------------------
    say()
    say("=" * 72)
    say("THE SYNTHESIS DATABASE (the filing pass's home)")
    say("=" * 72)
    if L.DS.get("Synthesis"):
        syn = query_all(L.DS["Synthesis"])
        out["synthesis_rows"] = len(syn)
        out["synthesis_schema"] = schemas.get("Synthesis", {})
        say(f"  {len(syn)} rows")
        for r in syn[:20]:
            say(f"    {text_of(r, 'Name')[:60]:62} "
                f"props={', '.join(sorted((r.get('properties') or {}).keys()))}")
        if not syn:
            say("    (empty -- the filing pass has never run)")
    else:
        out["synthesis_rows"] = None
        say("  no Synthesis data source registered")

    # ---- Trajectory: where a confirmed reading would land ---------------
    say()
    say("=" * 72)
    say("THE TRAJECTORY'S AXIS ROWS (the publish path's address)")
    say("=" * 72)
    if L.DS.get("Trajectory"):
        traj = query_all(L.DS["Trajectory"])
        out["trajectory_rows"] = len(traj)
        axis_rows = []
        for r in traj:
            key = text_of(r, "Key")
            if key.startswith("axis-") or key in ("telos",):
                axis_rows.append({
                    "key": key,
                    "name": text_of(r, "Name")[:60],
                    "reading_state": text_of(r, "Reading State"),
                    "current_stage": num_of(r, "Current Stage"),
                    "measured_on": text_of(r, "Measured On"),
                    "closed_on": text_of(r, "Closed On"),
                    "anchor": rel_of(r, "Anchor"),
                })
        out["axis_rows"] = axis_rows
        say(f"  {len(traj)} Trajectory rows; {len(axis_rows)} axis/telos keys")
        for a in sorted(axis_rows, key=lambda x: x["key"]):
            say(f"    {a['key']:22} reading={a['reading_state'] or '-':12} "
                f"stage={a['current_stage'] if a['current_stage'] is not None else '-'} "
                f"measured={a['measured_on'] or '-'}")

    # ---- Cadence: which weeks carry a rollup, and in what form ----------
    say()
    say("=" * 72)
    say("THE CADENCE WEEKS (where the rollup lands)")
    say("=" * 72)
    if L.DS.get("Cadence"):
        cad = query_all(L.DS["Cadence"])
        out["cadence_rows"] = len(cad)
        weeks = []
        for r in cad:
            title = text_of(r, "Name")
            body = block_children(r["id"])
            kinds = Counter((b.get("type") for b in body))
            has_rollup = any("rollup" in (b.get(b.get("type"), {}) or {}).get("rich_text", [{}])[0].get("plain_text", "").lower()
                              for b in body if b.get("type") == "heading_2")
            weeks.append({"title": title, "blocks": len(body), "kinds": dict(kinds),
                          "has_rollup_heading": has_rollup})
        out["cadence_weeks"] = weeks
        say(f"  {len(cad)} Cadence rows")
        for w in sorted(weeks, key=lambda x: x["title"]):
            say(f"    {w['title'][:44]:46} blocks={w['blocks']:<4} "
                f"rollup_heading={w['has_rollup_heading']}")

    # ---- the views ------------------------------------------------------
    say()
    say("=" * 72)
    say("THE VIEWS (can the API enumerate them?)")
    say("=" * 72)
    views = []
    for path in (f"/v1/data_sources/{L.DS['Logbook']}/views", "/v1/views"):
        try:
            raw = L.get(path)
            for v in (raw.get("results") or []):
                views.append({"endpoint": path, "id": v.get("id"), "name": v.get("name"),
                              "type": v.get("type")})
            say(f"  {path}: {len(raw.get('results') or [])} views")
        except Exception as exc:  # noqa: BLE001 -- the endpoint may not exist
            say(f"  {path}: {str(exc)[:120]}")
    out["views"] = views

    # ---- write the snapshot ---------------------------------------------
    os.makedirs(OUT_DIR, exist_ok=True)
    jpath = os.path.join(OUT_DIR, "round1_gaps_measured.json")
    tpath = os.path.join(OUT_DIR, "round1_gaps_measured.txt")
    with open(jpath, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    with open(tpath, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print()
    print(f"wrote {jpath}")
    print(f"wrote {tpath}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
