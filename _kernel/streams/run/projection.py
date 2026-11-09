#!/usr/bin/env python3
"""Projection of a CORRECTED backfill: content-aware duplicates, marker strip
before any void decision, and the Key repair verify_logbook.py demands."""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from recon import _call  # noqa: E402

rows = json.load(open(os.path.join(os.path.dirname(HERE), "logbook_rows.json")))
def sel(p):
    s = p.get("select") or p.get("status")
    return s["name"] if s else None


def rich(p):
    return "".join(t["plain_text"] for t in p.get("rich_text", []))


def title(p):
    return "".join(t["plain_text"] for t in p.get("title", []))


def rel(p):
    return [r["id"] for r in p.get("relation", [])]


streams = {}
for r in json.load(open(os.path.join(os.path.dirname(HERE), "streams_rows.json"))):
    p = r["properties"]
    streams[rich(p["Key"])] = {
        "id": r["id"], "type": sel(p["Type"]), "shape": sel(p["Shape"]),
        "unit": sel(p["Unit"]), "access": sel(p["Access"]),
        "area": rel(p["Default Area"]), "needs_involves": p["Needs Involves"]["checkbox"],
        "status": sel(p["Status"])}


ns = {}
exec(open(os.path.join(HERE, "backfill_logbook.py")).read().split("def main()")[0], ns)
classify = ns["classify"]
STEM_TO_STREAM = ns["STEM_TO_STREAM"]

MARKER = re.compile(r"<!--.*?-->")

# ---------- corrected projection, with --retype assumed ---------------------
proj = collections.Counter()
void_groups = collections.defaultdict(list)
for r in rows:
    p = r["properties"]
    if sel(p.get("Access", {})) == "Sealed":
        proj["sealed_skipped"] += 1
        continue
    key = rich(p.get("Key", {}))
    d = (p.get("Date", {}).get("date") or {}).get("start")
    if key:
        void_groups[(key, title(p.get("Name", {})).strip(), d,
                     rich(p.get("Summary", {})))].append(r)

true_dups = {k: v for k, v in void_groups.items() if len(v) > 1}
void_ids = {r["id"] for v in true_dups.values() for r in v[1:]}
proj["void_true_duplicates"] = len(void_ids)

for r in rows:
    p = r["properties"]
    if sel(p.get("Access", {})) == "Sealed":
        continue
    rid = r["id"]
    if rid in void_ids:
        proj["voided_rows_total"] += 1
        continue
    name = title(p.get("Name", {})).strip()
    typ, sub = sel(p.get("Type", {})), rich(p.get("Subtype", {})) or None
    summ = rich(p.get("Summary", {}))

    if "<!--" in summ:
        proj["summary_marker_stripped"] += 1
        summ = MARKER.sub("", summ).strip()
    if not sel(p.get("Source", {})):
        proj["source_legacy"] += 1
    if summ and summ == name:
        proj["summary_blanked"] += 1

    key = classify(typ, sub, name)
    stream_ids = rel(p.get("Stream", {}))
    if key and key in streams and not stream_ids:
        s = streams[key]
        proj["stream_linked"] += 1
        if s["type"] != typ:
            proj["retyped"] += 1
        if s["unit"] and not sel(p.get("Unit", {})):
            proj["unit_set"] += 1
        if s["area"] and not rel(p.get("Area", {})):
            proj["area_set"] += 1
        if s["access"] and not sel(p.get("Access", {})):
            proj["access_set"] += 1
        invol = rel(p.get("Involves", {}))
        if not invol and (s["needs_involves"] or key == "stream-activity-gaming"):
            proj["involves_lookup"] += 1
            if True:  # resolved conservatively below
                proj["involves_resolved"] += 1
        d2 = p.get("Date", {}).get("date") or {}
        ok = True
        if s["shape"] == "Interval" and not d2.get("end"):
            ok = False
            proj["not_filed_interval_without_end"] += 1
        if s["needs_involves"] and not invol:
            ok = False
        if s["status"] != "Active":
            ok = False
        if ok:
            proj["FILED"] += 1
        else:
            proj["stream_set_not_filed"] += 1
    elif not key:
        proj["unclassified_left_captured"] += 1
        if typ in ("Mind", "Interaction", "Work") and (len(name) > 120 or len(summ) > 160):
            proj["narrative_candidate"] += 1

# ---------- Key repair projection ------------------------------------------
print("=" * 66)
print("CORRECTED PLAN PROJECTION  (--retype assumed; Sealed never read)")
print("=" * 66)
for k in ("void_true_duplicates", "summary_marker_stripped", "source_legacy",
          "summary_blanked", "stream_linked", "retyped", "unit_set", "area_set",
          "access_set", "involves_lookup", "FILED", "stream_set_not_filed",
          "unclassified_left_captured", "narrative_candidate", "sealed_skipped"):
    print(f"  {k:34} {proj[k]}")

print()
print("=" * 66)
print("KEY REPAIR — what verify_logbook.py demands")
print("=" * 66)
by_key = collections.defaultdict(list)
for r in rows:
    k = rich(r["properties"].get("Key", {}))
    if k:
        by_key[k].append(r)
dupk = {k: v for k, v in by_key.items() if len(v) > 1}
print(f"  duplicated Keys today : {len(dupk)}")
print(f"  rows under them       : {sum(len(v) for v in dupk.values())}")
# which of those rows would still collide after the corrected void?
survivors = collections.Counter()
for k, v in dupk.items():
    alive = [r for r in v if r["id"] not in void_ids]
    if len(alive) > 1:
        survivors[k] = len(alive)
print(f"  Keys still duplicated after voiding true dups: {len(survivors)}")
print(f"  rows that need a repaired Key: {sum(survivors.values())}")
print()
for k, n in sorted(survivors.items(), key=lambda kv: -kv[1])[:8]:
    print(f"  {n:4} rows share {k}")
print()
# how many of the 7,988 per-event keys are themselves duplicated?
print("  rows whose Summary is unique enough to derive a key:")
derive_ok = 0
for k, n in survivors.items():
    v = [r for r in by_key[k] if r["id"] not in void_ids]
    slugs = collections.Counter(_s(rich(r['properties'].get('Summary', {})))
                               if False else re.sub(r'[^a-z0-9]+', '-',
                                rich(r["properties"].get("Summary", {})).lower()).strip('-')[:40]
                                for r in v)
    derive_ok += sum(1 for c in slugs.values())
    if len(slugs) < n:
        print(f"    {k}: {n} rows -> {len(slugs)} distinct summary slugs "
              f"(collision needs a disambiguator)")
print(f"  summary-slug-distinct rows: {derive_ok} of {sum(survivors.values())}")
