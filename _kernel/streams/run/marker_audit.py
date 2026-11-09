#!/usr/bin/env python3
"""Can the batch Keys be repaired losslessly from the import marker in each body?"""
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


MARKER = re.compile(r"<!--\s*notion:([0-9a-f-]{36})\s*-->")
_cache = {}


def body(pid):
    if pid in _cache:
        return _cache[pid]
    try:
        d = _call("GET", f"/blocks/{pid}/children?page_size=100")
    except SystemExit:
        _cache[pid] = ""
        return ""
    text = []
    for k in d.get("results", []):
        t = k.get(k.get("type", ""), {}) or {}
        for rt in t.get("rich_text", []) or []:
            text.append(rt.get("plain_text", ""))
    s = " ".join(text).strip()
    _cache[pid] = s
    return s


by_key = collections.defaultdict(list)
for r in rows:
    k = rich(r["properties"].get("Key", {}))
    if k:
        by_key[k].append(r)
dupk = {k: v for k, v in by_key.items() if len(v) > 1}
target = [r for k in dupk for r in by_key[k]]
print(f"rows under the {len(dupk)} duplicated keys: {len(target)}")

marker_ids = {}
nomarker = 0
for i, r in enumerate(target):
    b = body(r["id"])
    m = MARKER.search(b)
    if m:
        marker_ids[r["id"]] = m.group(1)
    else:
        nomarker += 1
    if (i + 1) % 100 == 0:
        print(f"  ... {i+1}/{len(target)} bodies read")

print(f"\nrows whose body carries a notion marker: {len(marker_ids)}")
print(f"rows without one: {nomarker}")
print(f"distinct marker ids: {len(set(marker_ids.values()))}")

# does the marker explain the key suffix?
print("\n=== does the Key suffix come from a marker id? ===")
pairs = collections.Counter()
for k, v in dupk.items():
    m = re.search(r"-([0-9a-f]{6})$", k)
    if not m:
        continue
    suffix = m.group(1)
    for r in v:
        mid = marker_ids.get(r["id"])
        pairs[(suffix, mid[:6] if mid else None)] += 1
for (s, p), n in pairs.most_common(10):
    print(f"   key suffix {s}  marker prefix {p}   ({n} rows)")

# can a per-row suffix be derived that is unique?
print("\n=== repair feasibility ===")
cand = collections.Counter()
for r in target:
    mid = marker_ids.get(r["id"])
    p = r["properties"]
    if mid:
        d = (p.get("Date", {}).get("date") or {}).get("start") or ""
        ymd = re.sub(r"\D", "", d)[:8]
        base = re.sub(r"-[0-9a-f]{6}$", "", rich(p.get("Key", {})))
        cand[f"{base}-{mid[:6]}"] += 1
    else:
        cand["(no marker)"] += 1
collisions = {k: v for k, v in cand.items() if v > 1}
print(f"derived candidate keys: {len(cand)}, of which colliding: {len(collisions)}")
for k, v in list(collisions.items())[:5]:
    print(f"   {k} x{v}")
print("sample derived keys:")
for k in list(cand)[:6]:
    print("   ", k)

# does every row in the workspace carry a marker?
print("\n=== how common are markers workspace-wide? ===")
sample = rows[:60]
n_mark = sum(1 for r in sample if MARKER.search(body(r["id"])))
print(f"  sampled 60 rows: {n_mark} carry a notion marker")
