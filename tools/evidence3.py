"""Third-pass: verify Atlas/Trajectory counterpart mapping and scan every relation.

This decides whether Phase 3.3 (Atlas migration) needs to CREATE Atlas rows or
only re-link + drop the Trajectory originals. Creating duplicates would be a
data-quality regression, so this must be proven, not assumed.
"""

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze import load, sv  # noqa: E402

OUT = []


def say(*a):
    line = " ".join(str(x) for x in a)
    OUT.append(line)
    print(line)


traj = load("Trajectory")
ctx = load("Context_A")
log = load("Logbook")
syn = load("Synthesis")
prof = load("Profile")
cad = load("Cadence")

untyped = [r for r in traj if not sv(r["props"], "Type")]
ctx_active = [r for r in ctx if sv(r["props"], "Status") != "Archived"]

by_title = defaultdict(list)
for r in ctx:
    by_title[r["title"]].append(r)

say("### A. Counterpart mapping: untyped Trajectory -> Atlas by exact title")
mapped, unmapped = [], []
for r in untyped:
    hits = by_title.get(r["title"], [])
    if hits:
        mapped.append((r, hits))
    else:
        unmapped.append(r)
say(f"  untyped Trajectory rows: {len(untyped)}")
say(f"  with exact-title Atlas counterpart: {len(mapped)}")
say(f"  WITHOUT Atlas counterpart: {len(unmapped)}")
for r in unmapped:
    say(f"    NO-COUNTERPART {r['id']} sys={sv(r['props'],'System')!s:17} "
        f"status={sv(r['props'],'Status'):9} | {r['title']!r}")
say("")
say("  Atlas rows with NO untyped Trajectory counterpart (should be 0 duplicates):")
utitles = {r["title"] for r in untyped}
orphans = [r for r in ctx if r["title"] not in utitles]
say(f"    count={len(orphans)}")
for r in orphans:
    say(f"      {r['id']} type={sv(r['props'],'Type')!s:12} status={sv(r['props'],'Status'):9} | {r['title']!r}")

say("")
say("### B. Property comparison for 3 matched pairs (is the Atlas row a copy or richer?)")
for r, hits in mapped[:2] + mapped[-2:]:
    c = hits[0]
    say(f"  PAIR title={r['title']!r}")
    tp = {k: v for k, v in r["props"].items() if not sv(r["props"], k) in (None, "", [])}
    cp = {k: v for k, v in c["props"].items() if not sv(c["props"], k) in (None, "", [])}
    say(f"    Trajectory populated: {sorted(tp)}")
    say(f"    Atlas     populated: {sorted(cp)}")
    say(f"    Atlas type={sv(c['props'],'Type')} status={sv(c['props'],'Status')} "
        f"key={sv(c['props'],'Key')} summary={(sv(c['props'],'Summary') or '')[:60]!r}")

say("")
say("### C. Comprehensive relation cross-reference to the 90 untyped Trajectory ids")
ids90 = {r["id"] for r in untyped}
dbs = {"Trajectory": traj, "Logbook": log, "Synthesis": syn, "Profile": prof,
       "Atlas": ctx, "Cadence": cad}
for label, rows in dbs.items():
    for r in rows:
        for pname, pval in r["props"].items():
            if pval.get("type") != "relation":
                continue
            hits = [x.get("id") for x in pval.get("relation", []) if x.get("id") in ids90]
            if hits:
                say(f"    {label}.{pname} -> {r['id'][:8]} ({r['title'][:34]!r}) refs {len(hits)} untyped")

say("")
say("### D. Relation target databases (from schema)")
schema = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                                     "_kernel", "schemas.json")))
for label in ["Trajectory", "Logbook", "Synthesis", "Profile", "Context_A"]:
    for pname, info in schema[label]["properties"].items():
        if info["type"] == "relation":
            say(f"    {label}.{pname:26} -> db={info['relation'].get('database_id')} "
                f"ds={info['relation'].get('data_source_id')} "
                f"type={info['relation'].get('type')}")

say("")
say("### E. The 13 no-counterpart rows: full context")
for r in unmapped:
    par = sv(r["props"], "Parent") or []
    ch = sv(r["props"], "Children") or []
    cyc = sv(r["props"], "Cycle") or []
    say(f"  {r['id']} | {r['title']!r}")
    say(f"     sys={sv(r['props'],'System')} status={sv(r['props'],'Status')} key={sv(r['props'],'Key')!r}")
    say(f"     desc={(sv(r['props'],'Description') or '')[:150]!r}")
    say(f"     parent={par} children={len(ch)} cycle={cyc}")
    # siblings under the same parent
    if par:
        sibs = [x for x in traj if par[0] in (sv(x["props"], "Parent") or [])]
        say(f"     siblings({len(sibs)}) types={dict(Counter(sv(x['props'],'Type') or '<none>' for x in sibs))}")

say("")
say("### F. Children of the 24 rows that have children")
for r, hits in mapped:
    ch = sv(r["props"], "Children") or []
    if ch:
        titles = []
        by_id = {x["id"]: x for x in traj}
        for c in ch:
            titles.append(by_id.get(c, {}).get("title", c[:8]))
        say(f"  {r['title']!r} -> children({len(ch)}): {titles[:6]}")

say("")
say("### G. Logbook rows with Content that is a notion comment / ingest marker")
notion_marker = sum(1 for r in log if "<!-- notion:" in (sv(r["props"], "Content") or ""))
say(f"  Logbook rows whose Content contains '<!-- notion:': {notion_marker}")

say("")
say("### H. Logbook Date range + Volume per month")
by_month = Counter()
for r in log:
    d = sv(r["props"], "Date")
    by_month[(d or "none")[:7]] += 1
say(f"  months: {len(by_month)}")
say("  " + ", ".join(f"{k}:{v}" for k, v in sorted(by_month.items())[:8]))
say("  " + ", ".join(f"{k}:{v}" for k, v in sorted(by_month.items())[-8:]))

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_kernel", "evidence3.txt"), "w") as fh:
    fh.write("\n".join(OUT) + "\n")
