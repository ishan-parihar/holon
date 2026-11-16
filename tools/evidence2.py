"""Second-pass evidence: content emptiness, keyword signals, full Atlas candidate list."""

import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze import load, sv  # noqa: E402

OUT = []


def say(*a):
    line = " ".join(str(x) for x in a)
    OUT.append(line)
    print(line)


# ------------------------------------------------ Logbook text-field emptiness
log = load("Logbook")
with_content = sum(1 for r in log if (sv(r["props"], "Content") or "").strip())
say("### Logbook text fields")
say(f"  rows={len(log)} with Content={with_content} Content-empty={len(log)-with_content}")
say(f"  Name empty={sum(1 for r in log if not (r['title'] or '').strip())}")
lens = Counter()
for r in log:
    c = sv(r["props"], "Content") or ""
    lens[min(len(c), 5)] += 1
say(f"  Content length buckets(<=5): {dict(sorted(lens.items()))}")
long = [(r, sv(r["props"], "Content")) for r in log if len(sv(r["props"], "Content") or "") > 200]
say(f"  rows with Content >200 chars: {len(long)}")
for r, c in long[:3]:
    say(f"    {r['id'][:8]} {c[:150]!r}")
# how many have a URL-ish content
urls = sum(1 for r in log if re.search(r"https?://", (sv(r["props"], "Content") or "") + " " + (r["title"] or "")))
say(f"  rows containing http(s):// : {urls}")

# ------------------------------------------------ Synthesis URL-ish titles
syn = load("Synthesis")
url_titles = [r for r in syn if re.search(r"https?://|www\.", r["title"] or "")]
say("")
say("### Synthesis URL-ish rows")
say(f"  titles containing a URL: {len(url_titles)}")
for r in url_titles[:15]:
    say(f"    {r['id'][:8]} {r['title'][:90]!r}")
say("  Synthesis rows with any text content at all:")
say(f"  rows with no Raw Content: {sum(1 for r in syn if not (sv(r['props'],'Raw Content') or '').strip())}")
empty_type = [r for r in syn if not sv(r["props"], "Type")]
say(f"  Type-empty rows: {len(empty_type)}")
for r in empty_type:
    say(f"    {r['id']} {r['title'][:70]!r} raw_len={len(sv(r['props'],'Raw Content') or '')}")

# ------------------------------------------------ Trajectory text fields
traj = load("Trajectory")
say("")
say("### Trajectory text fields")
say(f"  rows={len(traj)} with Description={sum(1 for r in traj if (sv(r['props'],'Description') or '').strip())}")
say(f"  Name empty={sum(1 for r in traj if not (r['title'] or '').strip())}")
# Project / Campaign sample for area inference
say("  Project/Campaign sample (title | system | desc):")
n = 0
for r in traj:
    if sv(r["props"], "Type") in ("Project", "Campaign") and n < 12:
        d = (sv(r["props"], "Description") or "")[:70].replace("\n", " ")
        say(f"    [{sv(r['props'],'Type')}] sys={sv(r['props'],'System'):9} {r['title'][:48]!r} | {d!r}")
        n += 1

# ------------------------------------------------ Full Atlas candidate list
say("")
say("### Full list: 90 untyped Trajectory rows")
untyped = [r for r in traj if not sv(r["props"], "Type")]
for r in untyped:
    kids = len(sv(r["props"], "Parent") or [])
    parents = sv(r["props"], "Parent")
    say(f"  {r['id']} | sys={sv(r['props'],'System')!s:12} status={sv(r['props'],'Status'):9} "
        f"parent={parents[0][:8] if parents else '-'} | {r['title'][:60]!r}")

# ------------------------------------------------ Existing Atlas rows
ctx = load("Context_A")
say("")
say("### Existing Atlas rows (title | type | status)")
for r in ctx:
    say(f"  {r['id']} | {str(sv(r['props'],'Type')):14} | {sv(r['props'],'Status'):9} | {r['title'][:60]!r}")

# ------------------------------------------------ People DB sample
people = load("People")
say("")
say(f"### People DB: {len(people)} rows")
for r in people[:20]:
    say(f"  {r['id']} | {r['title'][:70]!r}")

# ------------------------------------------------ Who references the 90?
ids90 = {r["id"] for r in untyped}
say("")
say("### Relations pointing at the 90 untyped Trajectory rows")
traj_by_id = {r["id"]: r for r in traj}
refs = Counter()
for r in traj:
    par = sv(r["props"], "Parent") or []
    for p in par:
        if p in ids90:
            refs["Trajectory.Parent"] += 1
    ch = sv(r["props"], "Children") or []
    for c in ch:
        if c in ids90:
            refs["Trajectory.Children"] += 1
say(f"  Trajectory self-relations to untyped: {dict(refs)}")
log_inv = Counter()
for r in log:
    for x in sv(r["props"], "Involves") or []:
        if x in ids90:
            log_inv["Logbook.Involves"] += 1
say(f"  Logbook.Involves -> untyped: {dict(log_inv)}")
ctx_inv = Counter()
for r in ctx:
    for x in sv(r["props"], "Involved In") or []:
        if x in ids90:
            ctx_inv["Context_A.Involved In"] += 1
say(f"  Atlas.Involved In -> untyped: {dict(ctx_inv)}")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_kernel", "evidence2.txt"), "w") as fh:
    fh.write("\n".join(OUT) + "\n")
