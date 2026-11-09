#!/usr/bin/env python3
"""Bodies: the 41 true duplicates, the 339 at-risk rows, and the 6,869 summary blanks."""
import collections
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from recon import _call  # noqa: E402

rows = json.load(open(os.path.join(os.path.dirname(HERE), "logbook_rows.json")))
plan = json.load(open(os.path.join(HERE, "plan.json")))


def sel(p):
    s = p.get("select") or p.get("status")
    return s["name"] if s else None


def rich(p):
    return "".join(t["plain_text"] for t in p.get("rich_text", []))


def title(p):
    return "".join(t["plain_text"] for t in p.get("title", []))


def body(pid):
    try:
        d = _call("GET", f"/blocks/{pid}/children?page_size=100")
    except SystemExit as e:
        return "ERR"
    kids = d.get("results", [])
    text = []
    for k in kids:
        t = k.get(k.get("type", ""), {}) or {}
        for rt in t.get("rich_text", []) or []:
            text.append(rt.get("plain_text", ""))
    return (" ".join(text)).strip()


# --- 1. bodies of the 41 true-duplicate rows -------------------------------
g = collections.defaultdict(list)
for r in rows:
    p = r["properties"]
    if sel(p.get("Access", {})) == "Sealed":
        continue
    k = rich(p.get("Key", {}))
    d = (p.get("Date", {}).get("date") or {}).get("start")
    if k:
        g[(k, title(p.get("Name", {})).strip(), d, rich(p.get("Summary", {})))].append(r)
real = {k: v for k, v in g.items() if len(v) > 1}
print("=" * 70)
print("1. BODIES of the 41 true-duplicate rows (same Key+Name+Date+Summary)")
print("=" * 70)
same_body = diff_body = 0
examples = []
for k, v in real.items():
    bodies = [body(r["id"]) for r in v]
    if len(set(bodies)) == 1:
        same_body += len(bodies) - 1
    else:
        diff_body += len(bodies) - 1
        if len(examples) < 4:
            examples.append((k[0][:60], [(len(b), b[:70]) for b in bodies]))
print(f"  duplicate rows whose body matches the kept row: {same_body}")
print(f"  duplicate rows whose body DIFFERS (content would be lost): {diff_body}")
for e in examples:
    print("   e.g.", e[0], e[1][:3])

# --- 2. bodies of a sample from the 339 at-risk rows ------------------------
script_g = collections.defaultdict(list)
for r in rows:
    p = r["properties"]
    if sel(p.get("Access", {})) == "Sealed":
        continue
    k = rich(p.get("Key", {}))
    d = (p.get("Date", {}).get("date") or {}).get("start")
    if k:
        script_g[(k, title(p.get("Name", {})).strip(), d)].append(r)
script_g = {k: v for k, v in script_g.items() if len(v) > 1}
void_by_script = {r["id"] for v in script_g.values() for r in v[1:]}
at_risk = [r for r in rows if r["id"] in void_by_script]
keep_ids = set()
for k, v in script_g.items():
    keep_ids.add(sorted(v, key=lambda r: r["created_time"])[0]["id"])
at_risk = [r for r in at_risk if r["id"] not in keep_ids]
real_void = {r["id"] for v in real.values() for r in v[1:]}
at_risk_only = [r for r in at_risk if r["id"] not in real_void]
print()
print("=" * 70)
print(f"2. THE {len(at_risk_only)} rows the script would void that are NOT duplicates")
print("=" * 70)
random.seed(11)
sample = random.sample(at_risk_only, 12)
for r in sample:
    p = r["properties"]
    b = body(r["id"])
    print(f"  Sum={rich(p.get('Summary', {}))[:64]!r}")
    print(f"      body({len(b)} chars)={b[:100]!r}")

# --- 3. bodies of rows whose Summary == Name (the 6,869 blanks) -------------
blank_ids = [e["id"] for e in plan
             if e["properties"].get("Summary", {}).get("rich_text") == []]
print()
print("=" * 70)
print(f"3. BODIES of the {len(blank_ids)} rows the plan blanks (Summary == Name)")
print("=" * 70)
random.seed(3)
sample = random.sample(blank_ids, 30)
empty = nonempty = err = 0
nonempty_ex = []
for pid in sample:
    b = body(pid)
    if b == "ERR":
        err += 1
        continue
    if not b:
        empty += 1
    else:
        nonempty += 1
        if len(nonempty_ex) < 8:
            p = next(r["properties"] for r in rows if r["id"] == pid)
            nonempty_ex.append((title(p.get("Name", {}))[:45], len(b), b[:90]))
print(f"  sampled 30: empty body {empty}, non-empty body {nonempty}, errors {err}")
for e in nonempty_ex:
    print("   NON-EMPTY:", e)
