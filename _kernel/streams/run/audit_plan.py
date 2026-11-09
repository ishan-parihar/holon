#!/usr/bin/env python3
"""Audit the dry-run plan against the live Logbook contract."""
import collections
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

RUN = os.path.dirname(os.path.abspath(__file__))
plan = json.load(open(os.path.join(RUN, "plan.json")))
print("plan entries:", len(plan))

# what property writes does the plan make?
writes = collections.Counter()
for e in plan:
    for k in e["properties"]:
        writes[k] += 1
print("\n-- property writes --")
for k, v in writes.most_common():
    print(f"  {k:16} {v}")

# what does it set Status to?
st = collections.Counter()
for e in plan:
    if "Status" in e["properties"]:
        st[e["properties"]["Status"]["status"]["name"]] += 1
print("\n-- Status writes --", dict(st))

# what does it set Type to?
tp = collections.Counter()
for e in plan:
    if "Type" in e["properties"]:
        tp[e["properties"]["Type"]["select"]["name"]] += 1
print("-- Type writes --", dict(tp))

# Access writes
ac = collections.Counter()
for e in plan:
    if "Access" in e["properties"]:
        ac[e["properties"]["Access"]["select"]["name"]] += 1
print("-- Access writes --", dict(ac))

# Source writes
so = collections.Counter()
for e in plan:
    if "Source" in e["properties"]:
        so[e["properties"]["Source"]["select"]["name"]] += 1
print("-- Source writes --", dict(so))

# Summary writes
sm = collections.Counter()
for e in plan:
    if "Summary" in e["properties"]:
        v = e["properties"]["Summary"]["rich_text"]
        sm["cleared" if not v else "rewritten"] += 1
print("-- Summary writes --", dict(sm))

# narrative candidates
nc = list(csv.DictReader(open(os.path.join(RUN, "narrative_candidates.csv"))))
print("\n-- narrative candidates --", len(nc))
print("   by type:", dict(collections.Counter(r["type"] for r in nc)))
for r in nc[:8]:
    print(f"   [{r['type']}] {r['name'][:80]}")
