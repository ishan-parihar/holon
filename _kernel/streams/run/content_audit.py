#!/usr/bin/env python3
"""Content-aware duplicate analysis + the rest of the plan's composition."""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
rows = json.load(open(os.path.join(os.path.dirname(HERE), "logbook_rows.json")))
plan = json.load(open(os.path.join(HERE, "plan.json")))
plan_by_id = {e["id"]: e["properties"] for e in plan}


def sel(p):
    s = p.get("select") or p.get("status")
    return s["name"] if s else None


def rich(p):
    return "".join(t["plain_text"] for t in p.get("rich_text", []))


def title(p):
    return "".join(t["plain_text"] for t in p.get("title", []))


def rel(p):
    return [r["id"] for r in p.get("relation", [])]


# ---- proper duplicate rule: Key + Name + Date + Summary --------------------
g = collections.defaultdict(list)
for r in rows:
    p = r["properties"]
    if sel(p.get("Access", {})) == "Sealed":
        continue
    k = rich(p.get("Key", {}))
    d = (p.get("Date", {}).get("date") or {}).get("start")
    if k:
        g[(k, title(p.get("Name", {})).strip(), d, rich(p.get("Summary", {})))].append(r)

real_dups = {k: v for k, v in g.items() if len(v) > 1}
script_dups = collections.defaultdict(list)
for r in rows:
    p = r["properties"]
    if sel(p.get("Access", {})) == "Sealed":
        continue
    k = rich(p.get("Key", {}))
    d = (p.get("Date", {}).get("date") or {}).get("start")
    if k:
        script_dups[(k, title(p.get("Name", {})).strip(), d)].append(r)
script_dups = {k: v for k, v in script_dups.items() if len(v) > 1}

print("=== duplicate rules compared ===")
print(f"script rule  (Key+Name+Date)      : {sum(len(v)-1 for v in script_dups.values())} rows would be voided")
print(f"content rule (Key+Name+Date+Summary): {sum(len(v)-1 for v in real_dups.values())} rows would be voided")
print(f"rows lost by the difference        : "
      f"{sum(len(v)-1 for v in script_dups.values()) - sum(len(v)-1 for v in real_dups.values())}")

print("\n=== the true duplicate rows (content-identical) ===")
kept_examples = []
for k, v in sorted(real_dups.items(), key=lambda kv: -len(kv[1]))[:12]:
    print(f"  {len(v)} rows  Key={k[0]}")
    print(f"     Date={k[2]!r}  Summary={k[3][:70]!r}")

# are they byte-identical in every column?
print("\n=== are content-identical rows identical in every OTHER column too? ===")
mismatch = 0
compared = 0
for k, v in real_dups.items():
    keep = json.dumps(v[0]["properties"], sort_keys=True, default=str)
    for r in v[1:]:
        compared += 1
        if json.dumps(r["properties"], sort_keys=True, default=str) != keep:
            mismatch += 1
            if mismatch <= 5:
                a = v[0]["properties"]
                b = r["properties"]
                for key in set(a) | set(b):
                    if a.get(key) != b.get(key):
                        print(f"   differs in {key}: {a.get(key)!r} vs {b.get(key)!r}")
print(f"  compared {compared}, differing beyond Summary: {mismatch}")

# ---- the 34 duplicated keys: how many are batch-shaped ---------------------
print("\n=== Key shapes of the 34 duplicated keys ===")
allk = collections.defaultdict(list)
for r in rows:
    k = rich(r["properties"].get("Key", {}))
    if k:
        allk[k].append(r)
dupk = {k for k, v in allk.items() if len(v) > 1}
batchish = [k for k in dupk if re.search(r"-[0-9a-f]{6}$", k)]
print(f"  duplicated keys: {len(dupk)}; ending in a 6-hex batch id: {len(batchish)}")
rows_batch = sum(len(allk[k]) for k in batchish)
print(f"  rows under batch-shaped keys: {rows_batch}")

# ---- Stream matches: why not Filed ----------------------------------------
print("\n=== why a row with a Stream is not Filed ===")
import importlib
sys.path.insert(0, os.path.join(os.path.dirname(HERE)))
ns = {}
exec(open(os.path.join(HERE, "backfill_logbook.py")).read().split("def main()")[0], ns)
classify, stem = ns["classify"], ns["stem"]
STEM_TO_STREAM = ns["STEM_TO_STREAM"]
MONEY = ns["MONEY"]

# rebuild the stream table the script builds
srows = json.load(open(os.path.join(os.path.dirname(HERE), "logbook_rows.json")))
streams = {}
for r in srows:
    pass
# load streams from the last run's data: re-read via the dry-run cache we made
STREAMS_CACHE = os.path.join(os.path.dirname(HERE), "streams_rows.json")
if os.path.exists(STREAMS_CACHE):
    for r in json.load(open(STREAMS_CACHE)):
        p = r["properties"]
        streams[rich(p["Key"])] = {
            "id": r["id"], "type": sel(p["Type"]), "shape": sel(p["Shape"]),
            "unit": sel(p["Unit"]), "access": sel(p["Access"]),
            "area": rel(p["Default Area"]),
            "needs_involves": p["Needs Involves"]["checkbox"],
            "status": sel(p["Status"]),
        }
    reasons = collections.Counter()
    for r in rows:
        p = r["properties"]
        if sel(p.get("Access", {})) == "Sealed":
            continue
        if sel(p.get("Status", {})) == "Void":
            continue
        name = title(p.get("Name", {})).strip()
        key = classify(sel(p.get("Type", {})), rich(p.get("Subtype", {})) or None, name)
        if not key or key not in streams or rel(p.get("Stream", {})):
            continue
        s = streams[key]
        d = p.get("Date", {}).get("date") or {}
        why = []
        if s["shape"] == "Interval" and not d.get("end"):
            why.append("interval-without-end")
        if s["needs_involves"] and not rel(p.get("Involves", {})):
            why.append("needs-involves-missing")
        if s["status"] != "Active":
            why.append(f"stream-status-{s['status']}")
        if s["type"] != sel(p.get("Type", {})):
            why.append("type-mismatch-needs-retype")
        for w in (why or ["none"]):
            reasons[w] += 1
    print("  reasons a Stream cannot be Filed:", dict(reasons))
else:
    print("  (no streams cache)")

# ---- Date.end availability -------------------------------------------------
print("\n=== Date shapes ===")
c = collections.Counter()
for r in rows:
    d = r["properties"].get("Date", {}).get("date") or {}
    if not d:
        c["no date"] += 1
    elif d.get("end"):
        c["start+end (interval)"] += 1
    else:
        c["start only (point)"] += 1
print(" ", dict(c))

# ---- unclassified breakdown ------------------------------------------------
print("\n=== the 969 unclassified rows ===")
c = collections.Counter()
ex = collections.defaultdict(list)
for r in rows:
    p = r["properties"]
    if sel(p.get("Access", {})) == "Sealed":
        continue
    name = title(p.get("Name", {})).strip()
    key = classify(sel(p.get("Type", {})), rich(p.get("Subtype", {})) or None, name)
    if not key:
        t = sel(p.get("Type", {}))
        c[t] += 1
        if len(ex[t]) < 6:
            ex[t].append(name[:70])
for t, n in c.most_common():
    print(f"  {t:12} {n:5}  e.g. {ex[t][:4]}")

# ---- needs_retype breakdown -----------------------------------------------
print("\n=== the 2,517 rows the first pass will not touch (Type != Stream.Type) ===")
rt = collections.Counter()
for r in rows:
    p = r["properties"]
    if sel(p.get("Access", {})) == "Sealed":
        continue
    if rel(p.get("Stream", {})):
        continue
    name = title(p.get("Name", {})).strip()
    key = classify(sel(p.get("Type", {})), rich(p.get("Subtype", {})) or None, name)
    if key and key in streams and streams[key]["type"] != sel(p.get("Type", {})):
        rt[f"{sel(p.get('Type',{}))} -> {streams[key]['type']}"] += 1
for k, v in rt.most_common():
    print(f"  {k:34} {v}")
