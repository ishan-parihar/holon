#!/usr/bin/env python3
"""Why do 380 rows get Voided? Analyse the Key shapes and the duplicate groups."""
import collections
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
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


# ---- 1. Key shapes ---------------------------------------------------------
shape = collections.Counter()
batch_rows = 0
for r in rows:
    p = r["properties"]
    k = rich(p.get("Key", {}))
    if not k:
        shape["(empty)"] += 1
        continue
    if re.fullmatch(r"log-\d{8}-[a-z0-9]+(?:-[a-z0-9]+)*", k):
        shape["log-<date>-<slug>"] += 1
    elif re.search(r"-[0-9a-f]{6}$", k):
        shape["log-<date>-<slug>-<batchid>"] += 1
        batch_rows += 1
    else:
        shape["other"] += 1
print("Key shapes:", dict(shape))

# ---- 2. duplicate keys -----------------------------------------------------
by_key = collections.defaultdict(list)
for r in rows:
    p = r["properties"]
    k = rich(p.get("Key", {}))
    if k:
        by_key[k].append(r)
dup_keys = {k: v for k, v in by_key.items() if len(v) > 1}
print(f"\nkeys used by more than one row: {len(dup_keys)}")
print("rows under those keys:", sum(len(v) for v in dup_keys.values()))

print(f"\n{'rows':>5} {'sameName+Date':>13} {'distinctSummary':>15}  Key")
for k, v in sorted(dup_keys.items(), key=lambda kv: -len(kv[1])):
    names = {title(r["properties"].get("Name", {})).strip() for r in v}
    dates = {(r["properties"].get("Date", {}).get("date") or {}).get("start") for r in v}
    sums = {rich(r["properties"].get("Summary", {})) for r in v}
    same = len(names) == 1 and len(dates) == 1
    print(f"{len(v):>5} {str(same):>13} {len(sums):>15}  {k}")
    print(f"        name={list(names)[0]!r} date={list(dates)[0]!r}")

# ---- 3. what the plan would void, grouped ---------------------------------
voided = [e["id"] for e in plan
          if e["properties"].get("Status", {}).get("status", {}).get("name") == "Void"]
by_id = {r["id"]: r for r in rows}
print(f"\nrows the plan would Void: {len(voided)}")
distinct_summary = 0
distinct_summaries_total = 0
for vid in voided:
    pass
groups = collections.defaultdict(list)
for vid in voided:
    p = by_id[vid]["properties"]
    groups[(rich(p.get("Key", {})), title(p.get("Name", {})).strip())].append(vid)
print(f"those {len(voided)} rows sit in {len(groups)} (Key, Name) groups")
lost = 0
for (k, n), ids in sorted(groups.items(), key=lambda kv: -len(kv[1])):
    sums = {rich(by_id[i]["properties"].get("Summary", {})) for i in ids}
    if len(sums) > 1:
        lost += len(ids)
print(f"rows that would be Voided while a DIFFERENT Summary survives in the same group: {lost}")

# ---- 4. rows kept vs voided in the biggest group --------------------------
big = max(groups.items(), key=lambda kv: len(kv[1]))
(bk, bn), bids = big
print(f"\nlargest void group: Key={bk!r} name={bn!r} -> {len(bids)} voided")
kept = [r for r in by_key[bk] if r["id"] not in set(voided)]
print(f"  kept in that Key: {len(kept)}")
for r in (kept + [by_id[i] for i in bids[:3]])[:6]:
    p = r["properties"]
    print(f"   {r['id']} Sum={rich(p.get('Summary',{}))[:70]!r}")
