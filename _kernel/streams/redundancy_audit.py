#!/usr/bin/env python3
"""Redundancy audit of the Life-OS workspace.

For every property, ask: does it carry information that nothing else carries?
Classify each as IRREDUCIBLE (a fact of its own), DERIVED (a formula/rollup
already), or REDUNDANT (a copy of another column, and therefore a candidate for
a rollup, a formula, or removal).
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from recon import _call, query_all, DS, desc_text  # noqa: E402

DS["Areas"] = "822de34f-9d0f-417d-a1f6-91970e27251c"
DS["Profile"] = "38dc18ce-5aab-8017-a266-000bb4e8dc30"
DS["Cadence"] = "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9"
DS["Skills"] = "934915f2-3d88-4dce-b83c-9d3a57a7e62a"


def sel(p):
    s = p.get("select") or p.get("status")
    return s["name"] if s else None


def rich(p):
    return "".join(t["plain_text"] for t in p.get("rich_text", []))


def title(p):
    return "".join(t["plain_text"] for t in p.get("title", []))


def rel(p):
    return [r["id"] for r in p.get("relation", [])]


def formula_value(p):
    f = p.get("formula", {})
    t = f.get("type")
    if t in ("string", "number", "boolean", "date"):
        return f.get(t)
    return None


print("=" * 78)
print("1. EVERY PROPERTY, EVERY DATABASE — how it is stored")
print("=" * 78)
for name, ds in DS.items():
    d = _call("GET", f"/data_sources/{ds}")
    props = d.get("properties", {})
    kinds = collections.Counter(v.get("type") for v in props.values())
    print(f"\n### {name}  ({len(props)} properties)")
    print(f"    storage: {dict(kinds)}")
    for k, v in sorted(props.items()):
        t = v.get("type")
        extra = ""
        if t == "formula":
            f = v["formula"]
            extra = " ".join(str(f.get(x, "")) for x in ("expression", "string", "number"))[:150]
        elif t == "rollup":
            extra = json.dumps(v.get("rollup", {}))[:150]
        elif t == "relation":
            extra = json.dumps(v.get("relation", {}).get("dual_property", {}))[:90]
        elif t == "select":
            extra = " | ".join(o["name"] for o in v["select"]["options"])
        elif t == "status":
            extra = " | ".join(o["name"] for o in v["status"]["options"])
        print(f"  {k:16} {t:11} {extra}")

print()
print("=" * 78)
print("2. THE CANDIDATES, MEASURED")
print("=" * 78)

log = query_all(DS["Logbook"])
streams = {r["id"]: r["properties"] for r in query_all(DS["Streams"])}
stream_by_key = {rich(p["Key"]): r for r in query_all(DS["Streams"])
                 for p in [r["properties"]]}

# --- 2a. Logbook.Type vs Stream.Type ---------------------------------------
print("\n2a. Logbook.Type  —  is it a copy of Stream.Type?")
typed_stream = mismatch = 0
no_stream_with_type = 0
for r in log:
    p = r["properties"]
    sids = rel(p.get("Stream", {}))
    if sids and sids[0] in streams:
        typed_stream += 1
        if sel(p.get("Type", {})) != sel(streams[sids[0]].get("Type", {})):
            mismatch += 1
    elif sel(p.get("Type", {})):
        no_stream_with_type += 1
print(f"   rows with a Stream:            {typed_stream}")
print(f"   of those, Type != Stream.Type: {mismatch}  (0 after the migration)")
print(f"   rows with NO Stream but a Type: {no_stream_with_type}"
      "   <- these would go untyped if Type became a rollup")

# --- 2b. Logbook.Unit vs Stream.Unit ---------------------------------------
print("\n2b. Logbook.Unit  —  is it a copy of Stream.Unit?")
with_unit = unit_needs_stream = unit_differs = 0
for r in log:
    p = r["properties"]
    u = sel(p.get("Unit", {}))
    if not u:
        continue
    with_unit += 1
    sids = rel(p.get("Stream", {}))
    if not sids:
        unit_needs_stream += 1
    elif sids[0] in streams:
        su = sel(streams[sids[0]].get("Unit", {}))
        if su and su != u:
            unit_differs += 1
print(f"   rows with a Unit:              {with_unit}")
print(f"   of those, no Stream yet:       {unit_needs_stream}")
print(f"   of those, Unit != Stream.Unit: {unit_differs}")

# --- 2c. Logbook.Status 'Filed' is a computed verdict -----------------------
print("\n2c. Logbook.Status=Filed  —  is it derivable from the row?")
computable = stored_filed = agree = 0
for r in log:
    p = r["properties"]
    sids = rel(p.get("Stream", {}))
    filed = sel(p.get("Status", {})) == "Filed"
    if filed:
        stored_filed += 1
    if not sids or sids[0] not in streams:
        continue
    s = streams[sids[0]]
    d = p.get("Date", {}).get("date") or {}
    needs = s.get("Needs Involves", {}).get("checkbox")
    cond = (sel(s.get("Shape", {})) != "Interval" or d.get("end")) and \
           (not needs or rel(p.get("Involves", {}))) and \
           sel(s.get("Status", {})) == "Active"
    computable += 1
    if cond == filed:
        agree += 1
print(f"   rows stored as Filed:           {stored_filed}")
print(f"   rows where the formula agrees:  {agree}/{computable} computable")
print("   -> 'Filed' is a pure function of Stream + Date.end + Involves + Stream.Status")

# --- 2d. Logbook.Amount duplicates Value -----------------------------------
print("\n2d. Logbook.Amount (formula)  —  duplicates Value?")
amt = val = both = amt_ne_val = 0
for r in log:
    p = r["properties"]
    a = formula_value(p.get("Amount", {}))
    v = p.get("Value", {}).get("number")
    if a not in (None, 0):
        amt += 1
    if v is not None:
        val += 1
    if a not in (None, 0) and v is not None:
        both += 1
        if abs(a - v) > 0.01:
            amt_ne_val += 1
print(f"   Amount non-zero: {amt}   Value set: {val}   both: {both}   disagree: {amt_ne_val}")
print("   -> Amount parses the number back out of Name; Value is the column that holds it")

# --- 2e. Logbook.Subtype vs Stream ------------------------------------------
print("\n2e. Logbook.Subtype  —  replaced by Stream?")
sub = 0
for r in log:
    if rich(r["properties"].get("Subtype", {})):
        sub += 1
print(f"   rows carrying Subtype: {sub}  (all Money; the money spine)")
print("   -> the Logbook contract itself lists Subtype under Phase D retirement")

# --- 2f. Logbook.Summary vs Name --------------------------------------------
print("\n2f. Logbook.Summary  —  a copy of Name?")
same = nonempty = 0
for r in log:
    p = r["properties"]
    s = rich(p.get("Summary", {}))
    if s:
        nonempty += 1
        if s == title(p.get("Name", {})).strip():
            same += 1
print(f"   rows with a Summary: {nonempty}   of which identical to Name: {same}")

# --- 2g. Trajectory.Metric vs Measures ---------------------------------------
print("\n2g. Trajectory.Metric (text)  vs  Trajectory.Measures (relation)")
traj = query_all(DS["Trajectory"])
metric_rows = []
for r in traj:
    p = r["properties"]
    m = rich(p.get("Metric", {}))
    ms = rel(p.get("Measures", {}))
    if m or ms:
        metric_rows.append((title(p.get("Name", {})), m, ms, sel(p.get("Status", {}))))
print(f"   Trajectory rows with Metric or Measures: {len(metric_rows)}")
for n, m, ms, st in metric_rows:
    keys = [rich(streams[s]["Key"]) for s in ms if s in streams]
    print(f"     {n[:44]:46} Metric={m!r:26} Measures={keys} status={st}")
print("   -> Metric names a stream in text; Measures points at it. Same fact, twice.")

# --- 2h. Trajectory.Status=Active vs having a Cycle --------------------------
print("\n2h. Trajectory.Status=Active  —  derivable from 'carries a Cycle'?")
act = act_no_cycle = cycle_no_active = 0
for r in traj:
    p = r["properties"]
    active = sel(p.get("Status", {})) == "Active"
    has = bool(rel(p.get("Cycle", {})))
    act += active
    if active and not has:
        act_no_cycle += 1
    if has and not active:
        cycle_no_active += 1
print(f"   Active rows: {act}   Active without a Cycle: {act_no_cycle}"
      f"   with a Cycle but not Active: {cycle_no_active}")
print("   -> the contract makes Active<->Cycle a rule, so one of the two is a fact")

# --- 2i. Synthesis.Status=Distilled vs Condenses Into ------------------------
print("\n2i. Synthesis.Status=Distilled  vs  Condenses Into")
syn = query_all(DS["Synthesis"])
d_no = d_yes = other_yes = 0
for r in syn:
    p = r["properties"]
    st = sel(p.get("Status", {}))
    ci = bool(rel(p.get("Condenses Into", {})))
    if st == "Distilled":
        d_no += not ci
        d_yes += ci
    elif ci:
        other_yes += 1
print(f"   Distilled with no Condenses Into: {d_no}")
print(f"   Distilled with Condenses Into:    {d_yes}")
print(f"   not-Distilled but has Condenses Into: {other_yes}")

# --- 2j. dead relations ------------------------------------------------------
print("\n2j. relations that carry nothing")
for db, prop in (("Synthesis", "Drives"), ("Trajectory", "Driven By"),
                 ("Logbook", "Evidences"), ("Trajectory", "Logs"),
                 ("Logbook", "Distilled Into"), ("Synthesis", "Drawn From")):
    rows = query_all(DS[db])
    n = sum(1 for r in rows if rel(r["properties"].get(prop, {})))
    print(f"   {db}.{prop:14} populated on {n}/{len(rows)} rows")
