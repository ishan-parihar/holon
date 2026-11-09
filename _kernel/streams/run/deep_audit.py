#!/usr/bin/env python3
"""Deep analysis of the dry-run plan against the cached live rows."""
import collections
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from recon import _call  # noqa: E402

RUN = HERE
rows = json.load(open(os.path.join(os.path.dirname(HERE), "logbook_rows.json")))
plan = json.load(open(os.path.join(RUN, "plan.json")))


def sel(p):
    s = p.get("select") or p.get("status")
    return s["name"] if s else None


def rich(p):
    return "".join(t["plain_text"] for t in p.get("rich_text", []))


def title(p):
    return "".join(t["plain_text"] for t in p.get("title", []))


def rel(p):
    return [r["id"] for r in p.get("relation", [])]


def body(pid):
    try:
        d = _call("GET", f"/blocks/{pid}/children?page_size=100")
    except SystemExit as e:
        return ("ERR", str(e)[:80])
    kids = d.get("results", [])
    text = []
    for k in kids:
        t = k.get(k.get("type", ""), {})
        for rt in t.get("rich_text", []) or []:
            text.append(rt.get("plain_text", ""))
    return (len(kids), " ".join(text)[:200])


print("=" * 72)
print("1. DUPLICATES — the 380 rows the plan would Void")
print("=" * 72)
groups = collections.defaultdict(list)
for r in rows:
    p = r["properties"]
    if sel(p.get("Access", {})) == "Sealed":
        continue
    k = rich(p.get("Key", {}))
    d = (p.get("Date", {}).get("date") or {}).get("start")
    if k:
        groups[(k, title(p.get("Name", {})).strip(), d)].append(r)
dups = {k: v for k, v in groups.items() if len(v) > 1}
print(f"duplicate groups (Key+Name+Date): {len(dups)}")
print("group size histogram:", dict(collections.Counter(len(v) for v in dups.values())))
print(f"rows involved: {sum(len(v) for v in dups.values())} -> void {sum(len(v)-1 for v in dups.values())}")
sizes = sorted(dups.items(), key=lambda kv: -len(kv[1]))
for k, v in sizes[:5]:
    print(f"\n  group size {len(v)}  Key={k[0]!r}  date={k[2]!r}")
    print(f"    Name={k[1]!r}")
    for r in sorted(v, key=lambda r: r["created_time"]):
        p = r["properties"]
        print(f"      {r['created_time']} id={r['id']} "
              f"Summary={rich(p.get('Summary',{}))[:50]!r} "
              f"Type={sel(p.get('Type',{}))} Area={len(rel(p.get('Area',{})))} "
              f"Inv={len(rel(p.get('Involves',{})))} Subtype={rich(p.get('Subtype',{}))!r} "
              f"Val={p.get('Value',{}).get('number')}")

print()
print("=" * 72)
print("2. DUPLICATES — do the rows in a group differ in content? (would void lose data)")
print("=" * 72)
diff_bodies = 0
diff_values = 0
checked = 0
for k, v in dups.items():
    for r in v[1:]:
        checked += 1
        p = r["properties"]
        keep = v[0]["properties"]
        if rich(p.get("Summary", {})) != rich(keep.get("Summary", {})):
            diff_bodies += 1
        if p.get("Value", {}).get("number") != keep.get("Value", {}).get("number"):
            diff_values += 1
print(f"voided rows compared with the kept row: {checked}")
print(f"  different Summary: {diff_bodies}")
print(f"  different Value:   {diff_values}")

print()
print("=" * 72)
print("3. SUMMARY BLANKS — do the 6,869 rows have an empty body? (contract rule 3)")
print("=" * 72)
blank_ids = {e["id"] for e in plan
             if e["properties"].get("Summary", {}).get("rich_text") == []}
by_id = {r["id"]: r for r in rows}
random.seed(7)
sample = random.sample(sorted(blank_ids), 25)
empty = nonempty = err = 0
nonempty_examples = []
for pid in sample:
    n, t = body(pid)
    if n == "ERR":
        err += 1
        continue
    if n == 0 or not t.strip():
        empty += 1
    else:
        nonempty += 1
        p = by_id[pid]["properties"]
        nonempty_examples.append((pid, title(p.get("Name", {}))[:50], n, t[:120]))
print(f"sampled 25 blank-summary rows: empty body {empty}, non-empty body {nonempty}, errors {err}")
for e in nonempty_examples[:10]:
    print("   NON-EMPTY:", e)

print()
print("=" * 72)
print("4. RE-READ: bodies of rows the plan will blank, by stream")
print("=" * 72)
plan_by_id = {e["id"]: e["properties"] for e in plan}
narrative_ids = set()
import csv
for r in csv.DictReader(open(os.path.join(RUN, "narrative_candidates.csv"))):
    narrative_ids.add(r["page_id"])
print("narrative candidate ids:", len(narrative_ids))
