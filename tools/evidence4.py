"""Fourth-pass: semantics needed to finalise the mapping tables."""

import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze import load, sv  # noqa: E402
from notion_client import get  # noqa: E402

OUT = []


def say(*a):
    line = " ".join(str(x) for x in a)
    OUT.append(line)
    print(line)


traj = load("Trajectory")
log = load("Logbook")

# ---------------------------------------------------------------- forge rows
say("### A. forge-system Trajectory row titles (sample) - which area do they belong to?")
forge = [r for r in traj if sv(r["props"], "System") == "forge"]
say(f"  forge rows: {len(forge)}")
for r in forge[:15]:
    say(f"    {sv(r['props'],'Type')!s:14} {r['title'][:72]!r}")
say("  forge Type dist: " + str(dict(Counter(sv(r["props"], "Type") or "<none>" for r in forge))))
say("  forge Status dist: " + str(dict(Counter(sv(r["props"], "Status") or "<none>" for r in forge))))

say("")
say("### B. campaigns-system rows: key prefix -> title sample")
camp = [r for r in traj if sv(r["props"], "System") == "campaigns"]
bypfx = {}
for r in camp:
    k = sv(r["props"], "Key") or ""
    pfx = k.split(":")[1] if k.count(":") >= 2 else ("<none>" if not k else k.split(":")[0])
    bypfx.setdefault(pfx, []).append(r)
for pfx in sorted(bypfx):
    titles = [x["title"][:46] for x in bypfx[pfx][:2]]
    say(f"    {pfx:12} n={len(bypfx[pfx]):3} types={dict(Counter(sv(x['props'],'Type') or '<none>' for x in bypfx[pfx]))} eg={titles}")

say("")
say("### C. compass-system rows")
comp = [r for r in traj if sv(r["props"], "System") == "compass"]
say(f"  n={len(comp)} types={dict(Counter(sv(r['props'],'Type') or '<none>' for r in comp))}")
for r in comp[:12]:
    say(f"    {sv(r['props'],'Type')!s:18} {r['title'][:66]!r}")

say("")
say("### D. human-system rows: Type dist and title sample by type")
hum = [r for r in traj if sv(r["props"], "System") == "human"]
say(f"  n={len(hum)} types={dict(Counter(sv(r['props'],'Type') or '<none>' for r in hum))}")
for t in sorted({sv(r["props"], "Type") or "<none>" for r in hum}):
    ex = [r["title"][:56] for r in hum if (sv(r["props"], "Type") or "<none>") == t][:3]
    say(f"    {t:20} eg={ex}")

# ---------------------------------------------------------------- medical rows
say("")
say("### E. medical/therapy content rows (sealing candidates)")
MED = re.compile(r"\b(symptom|therapy|therapist|diagnos|medicat|medicine|doctor|clinic|hospital|prescription|dosage|mental health|depress|anxiet|panic attack|bipolar|schizophren|insomnia|psychiatr|physiolog)", re.I)
for r in log:
    txt = (sv(r["props"], "Content") or "") + " " + (r["title"] or "")
    if MED.search(txt):
        say(f"    {r['id'][:8]} type={sv(r['props'],'Type')!s:12} | {r['title'][:60]!r} | {(sv(r['props'],'Content') or '')[:80]!r}")

# ---------------------------------------------------------------- Logbook title shapes
say("")
say("### F. Logbook Activity-row title vocabulary (top 40)")
act = [r for r in log if sv(r["props"], "Type") == "Activity"]
c = Counter(re.sub(r"\d{4}-\d{2}-\d{2}", "<date>", (r["title"] or "")).strip().lower() for r in act)
for k, v in c.most_common(40):
    say(f"    {v:5}  {k[:70]!r}")

# ---------------------------------------------------------------- the 13 strategy rows: page bodies
say("")
say("### G. page bodies for the 13 Trajectory rows with no Atlas counterpart")
ids13 = ["38dc18ce-5aab-8154-b8f6-f3bfc6d95001", "38dc18ce-5aab-81c2-b0af-e156d0e0aa55",
         "38dc18ce-5aab-8195-b5db-fa4223424570", "38dc18ce-5aab-81b2-8488-cdd2d44c239e",
         "38dc18ce-5aab-81a1-abe3-e66250d39df0", "38dc18ce-5aab-81c4-a741-d54fe8cd5b6a",
         "38dc18ce-5aab-81b6-a0fb-f604ea06d42b", "38dc18ce-5aab-81f4-8c1f-c21f582e3025",
         "38dc18ce-5aab-81a6-af0c-dc2c64917dec", "38dc18ce-5aab-81ea-a87d-fefde9232ebd",
         "38dc18ce-5aab-81a7-baaa-e62ac0a61588", "38dc18ce-5aab-8168-aa57-cf38d5985131",
         "38dc18ce-5aab-8131-954d-d1a90e648f21"]
by_id = {r["id"]: r for r in traj}
for pid in ids13:
    r = by_id[pid]
    say(f"  --- {r['title']!r} (sys={sv(r['props'],'System')}, status={sv(r['props'],'Status')})")
    try:
        body = get(f"/v1/pages/{pid}/markdown")
        md = body.get("markdown") or body.get("content") or ""
        say(f"      body: {md[:300]!r}")
    except Exception as exc:  # noqa: BLE001
        say(f"      body fetch failed: {exc}")

# ---------------------------------------------------------------- parent of trading rows
say("")
say("### H. context for the trading subtree")
for pid in ["38dc18ce-5aab-814c-820d-cf3821814a0c"]:
    r = by_id.get(pid)
    if r:
        say(f"  parent row {pid} | {r['title']!r} type={sv(r['props'],'Type')} status={sv(r['props'],'Status')} key={sv(r['props'],'Key')!r}")
        kids = [x for x in traj if pid in (sv(x["props"], "Parent") or [])]
        for x in kids:
            say(f"     child {x['id'][:8]} type={sv(x['props'],'Type')!s:16} status={sv(x['props'],'Status'):9} | {x['title'][:60]!r}")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_kernel", "evidence4.txt"), "w") as fh:
    fh.write("\n".join(OUT) + "\n")
