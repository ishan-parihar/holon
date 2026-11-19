#!/usr/bin/env python3
"""The second measurement: the vocabularies, and the cross-tab that is not tautological.

Round 1's verified findings left five questions that needed the workspace, and this
script settles the rest of what the execution plan needs to know before it writes
anything:

  1. the Logbook's `Type` select — every option, not only the ones rows use. The
     review found the vault's eleven entry_types and the Notion's nine Types to be
     parallel vocabularies with five synonym pairs and no declared join; the options
     are what says whether the missing entry types can be logged at all.
  2. the `Dimension` formula as it stands in the workspace — the expression, so the
     generator can be checked against it rather than against itself.
  3. **Area x Dimension**, the cross-tab the review proposed as the falsifier for the
     Area/Dimension redundancy. It is the only cross-check available that is not derived
     from the same declaration: `Area` was set by the operator over years, `Dimension`
     is computed from a Type. Where they disagree, one of them is wrong, and neither
     is the formula's fault by construction.
  4. the Synthesis database's own vocabulary — its `Type` options, its `Status`
     options, and what `Drawn From` carries — so the filing pass writes rows the
     database can hold.
  5. the Streams' `Value Means` for the money classes, which is where the sign rule
     and the transfer basis live.

Read-only. Writes one file:

  _kernel/round1_gaps_measured2.json

Usage:
  NOTION_API_TOKEN=... python3 tools/measure_round1_gaps2.py
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))

import lifeos_client as L  # noqa: E402

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_kernel")


def text_of(page, name) -> str:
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
    return ""


def rel_ids(page, name) -> list:
    prop = (page.get("properties") or {}).get(name) or {}
    if prop.get("type") == "relation":
        return [r.get("id") for r in prop.get("relation") or []]
    return []


def query_all(ds_id) -> list:
    rows, cursor = [], None
    while True:
        body = {"page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        data = L.post(f"/v1/data_sources/{ds_id}/query", body)
        rows.extend(data.get("results") or [])
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
    return rows


def options_of(ds_id, prop_name) -> list:
    raw = L.get(f"/v1/data_sources/{ds_id}")
    prop = (raw.get("properties") or {}).get(prop_name) or {}
    kind = prop.get("type")
    if kind == "select":
        return [o.get("name") for o in ((prop.get("select") or {}).get("options") or [])]
    if kind == "status":
        return [o.get("name") for o in ((prop.get("status") or {}).get("options") or [])]
    return []


def main() -> int:
    if not os.environ.get("NOTION_API_TOKEN", ""):
        print("NOTION_API_TOKEN is not set", file=sys.stderr)
        return 2
    out: dict = {}
    lines: list = []

    def say(s=""):
        print(s, flush=True)
        lines.append(s)

    # 1 · the Type vocabulary
    type_options = options_of(L.DS["Logbook"], "Type")
    out["logbook_type_options"] = type_options
    say("=" * 72)
    say("THE TYPE VOCABULARY (the live select, every option)")
    say("=" * 72)
    say(f"  {len(type_options)} options: {', '.join(type_options)}")

    # 2 · the Dimension formula, as the workspace holds it
    raw = L.get(f"/v1/data_sources/{L.DS['Logbook']}")
    dim = (raw.get("properties") or {}).get("Dimension") or {}
    expression = ((dim.get("formula") or {}).get("expression")) or ""
    out["dimension_formula"] = expression
    say()
    say("=" * 72)
    say("THE DIMENSION FORMULA AS IT STANDS")
    say("=" * 72)
    say(f"  {expression}")

    # 3 · Area x Dimension
    logbook = query_all(L.DS["Logbook"])
    area_names = {}
    for a in query_all(L.DS["Areas"]):
        area_names[a["id"]] = text_of(a, "Name")
    crosstab = Counter()
    area_totals = Counter()
    dim_totals = Counter()
    for r in logbook:
        dim_name = text_of(r, "Dimension") or "(unassigned)"
        dim_totals[dim_name] += 1
        for aid in rel_ids(r, "Area"):
            aname = area_names.get(aid, "(unknown area)")
            crosstab[(dim_name, aname)] += 1
            area_totals[aname] += 1
    out["area_x_dimension"] = {f"{d} | {a}": n for (d, a), n in crosstab.items()}
    out["area_totals"] = dict(area_totals)
    out["dimension_totals"] = dict(dim_totals)
    say()
    say("=" * 72)
    say("AREA x DIMENSION (the operator's Areas against the computed Dimensions)")
    say("=" * 72)
    for dim_name in sorted(dim_totals):
        pairs = [(a, n) for (d, a), n in crosstab.items() if d == dim_name]
        pairs.sort(key=lambda x: -x[1])
        total = dim_totals[dim_name]
        say(f"  {dim_name:12} {total:5} rows")
        for a, n in pairs[:8]:
            say(f"      {a:28} {n:5}  ({n / total:5.1%})")
        if len(pairs) > 8:
            say(f"      ... and {len(pairs) - 8} more areas")

    # 4 · the Synthesis database's own vocabulary
    syn_type = options_of(L.DS["Synthesis"], "Type")
    syn_status = options_of(L.DS["Synthesis"], "Status")
    out["synthesis_type_options"] = syn_type
    out["synthesis_status_options"] = syn_status
    syn = query_all(L.DS["Synthesis"])
    out["synthesis_rows"] = len(syn)
    drawn = sum(1 for r in syn if rel_ids(r, "Drawn From"))
    out["synthesis_rows_with_drawn_from"] = drawn
    syn_type_counts = Counter(text_of(r, "Type") for r in syn)
    out["synthesis_type_counts"] = dict(syn_type_counts)
    say()
    say("=" * 72)
    say("THE SYNTHESIS DATABASE'S VOCABULARY")
    say("=" * 72)
    say(f"  Type options: {syn_type}")
    say(f"  Status options: {syn_status}")
    say(f"  rows: {len(syn)}; by Type: {dict(syn_type_counts)}")
    say(f"  rows carrying 'Drawn From': {drawn}")

    # 5 · the money classes' Value Means
    streams = query_all(L.DS["Streams"])
    out["streams"] = {text_of(s, "Name"): {
        "type": text_of(s, "Type"),
        "unit": text_of(s, "Unit"),
        "value_means": text_of(s, "Value Means"),
        "expected_every": text_of(s, "Expected Every"),
        "default_area": text_of(s, "Default Area"),
    } for s in streams}
    say()
    say("=" * 72)
    say("THE STREAMS' VALUE MEANS (the sign rule, and the transfer basis)")
    say("=" * 72)
    for name, meta in out["streams"].items():
        if meta["type"] in ("Money", "Resource") or name.lower() in (
                "income", "expense", "transfer", "investment", "debt", "asset", "flow"):
            say(f"  {name:18} type={meta['type']:9} unit={meta['unit']:6} "
                f"means={meta['value_means']!r} every={meta['expected_every']!r}")

    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, "round1_gaps_measured2.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print()
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
