"""Focused investigation of open questions, with compact output."""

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


# ---------------------------------------------------------------- Q1: Profile
say("### Q1. Profile rows")
prof = load("Profile")
for r in prof:
    say(f"  {r['id'][:8]} type={sv(r['props'],'Type')} status={sv(r['props'],'Status')} "
        f"key={sv(r['props'],'Key')} | {r['title']}")

# ---------------------------------------------------------------- Q2: Trajectory
say("")
say("### Q2. Trajectory: Type=Value / Purpose / Vision / Identity rows")
traj = load("Trajectory")
for r in traj:
    t = sv(r["props"], "Type")
    if t in ("Value", "Purpose", "Vision-Statement", "Identity-Statement"):
        say(f"  {r['id'][:8]} type={t:20} sys={sv(r['props'],'System'):10} key={sv(r['props'],'Key')}")

say("")
say("### Q3. Trajectory: Key-prefix <-> System cross-tab")
tab = defaultdict(Counter)
for r in traj:
    k = sv(r["props"], "Key") or ""
    prefix = k.split(":")[0] if k else "<empty>"
    tab[prefix][sv(r["props"], "System") or "<empty>"] += 1
for pre in sorted(tab):
    say(f"  key-prefix {pre:12} -> {dict(tab[pre])}")

say("")
say("### Q4. Trajectory: 90 untyped rows (Atlas candidates)")
untyped = [r for r in traj if not sv(r["props"], "Type")]
say(f"  count={len(untyped)}")
say(f"  System dist: {dict(Counter(sv(r['props'],'System') or '<empty>' for r in untyped))}")
say(f"  Status dist: {dict(Counter(sv(r['props'],'Status') or '<empty>' for r in untyped))}")
say(f"  Parent set: {len(set(tuple(sv(r['props'],'Parent') or []) for r in untyped))}")
for r in untyped[:20]:
    desc = (sv(r["props"], "Description") or "")[:110].replace("\n", " ")
    say(f"    {r['id']} | {r['title'][:60]!r} sys={sv(r['props'],'System')} "
        f"key={sv(r['props'],'Key')!r} desc={desc!r}")

say("")
say("### Q5. Trajectory: rows whose title/name looks like a person")
NAMEISH = re.compile(r"^(mr|mrs|ms|dr|shri|sri)\b|\b(kumar|sharma|patel|singh|verma|gupta|reddy|naidu|joshi|agarwal|iyer)\b", re.I)
cand = [r for r in untyped if NAMEISH.search(r["title"] or "")]
say(f"  regex-person candidates among untyped: {len(cand)}")
for r in cand[:15]:
    say(f"    {r['id'][:8]} {r['title'][:70]!r} sys={sv(r['props'],'System')}")

# ---------------------------------------------------------------- Q6: Logbook
say("")
say("### Q6. Logbook: Content signals")
log = load("Logbook")
MED = re.compile(r"\b(symptom|therapy|therapist|diagnos|medicat|medicine|doctor|clinic|hospital|prescription|dosage|mental health|depress|anxiet|panic attack|bipolar|schizophren|insomnia|psychiatr)\w*", re.I)
med_by_type = Counter()
for r in log:
    txt = (sv(r["props"], "Content") or "") + " " + (r["title"] or "")
    if MED.search(txt):
        med_by_type[sv(r["props"], "Type") or "<empty>"] += 1
say(f"  medical/therapy-ish rows by Type: {dict(med_by_type)}  total={sum(med_by_type.values())}")

say("")
say("  sample Content per Type:")
seen = Counter()
for r in log:
    t = sv(r["props"], "Type") or "<empty>"
    if seen[t] < 2:
        seen[t] += 1
        c = (sv(r["props"], "Content") or "")[:100].replace("\n", " ")
        say(f"    [{t}] title={r['title'][:40]!r} content={c!r}")

say("")
say("### Q7. Logbook: agent/agent-system markers in Content")
AG = re.compile(r"\b(forge|campaigns:|compass|agent|auto-generated|import)\b", re.I)
say(f"  rows with agent-ish marker in content: {sum(1 for r in log if AG.search((sv(r['props'],'Content') or '')+' '+(r['title'] or '')))}")

say("")
say("### Q8. Logbook: Date coverage and empty-Type rows")
say(f"  Date empty: {sum(1 for r in log if not sv(r['props'],'Date'))}")
for r in log:
    if not sv(r["props"], "Type"):
        say(f"    EMPTY-TYPE {r['id'][:8]} title={r['title'][:60]!r} date={sv(r['props'],'Date')}")

# ---------------------------------------------------------------- Q9: Synthesis
say("")
say("### Q9. Synthesis classification signals")
syn = load("Synthesis")
prefix = Counter()
url_only = 0
insight_like = 0
ref_like = 0
for r in syn:
    title = r["title"] or ""
    body = sv(r["props"], "Raw Content") or ""
    src = sv(r["props"], "Source URL")
    m = re.match(r"^\s*(Insight|Lesson|Quote|Reference|Note|Opportunity|Strength|Directive|Risk)\s*:\s*", title, re.I)
    if m:
        prefix[m.group(1).lower()] += 1
    if re.search(r"\b(Insight|Lesson)\s*:", title + "\n" + body, re.I):
        insight_like += 1
    if src:
        url_only += 1
    if re.search(r"^\s*Quote\s*:", title, re.I):
        ref_like += 1
say(f"  title-prefix counts: {dict(prefix)}")
say(f"  titles/body containing 'Insight:'/'Lesson:': {insight_like}")
say(f"  titles starting 'Quote:': {ref_like}")
say(f"  rows with Source URL: {url_only}")
say(f"  Status dist: {dict(Counter(sv(r['props'],'Status') or '<empty>' for r in syn))}")
say(f"  Capture Method dist: {dict(Counter(sv(r['props'],'Capture Method') or '<empty>' for r in syn))}")
say(f"  rows with Raw Content: {sum(1 for r in syn if (sv(r['props'],'Raw Content') or '').strip())}")
say("  sample titles:")
for r in syn[:25]:
    say(f"    {r['id'][:8]} | {r['title'][:78]!r} url={bool(sv(r['props'],'Source URL'))} "
        f"raw={len(sv(r['props'],'Raw Content') or '')}")

# ---------------------------------------------------------------- Q10: Context_A
say("")
say("### Q10. Context_A atlas rows")
ctx = load("Context_A")
say(f"  Type dist: {dict(Counter(sv(r['props'],'Type') or '<empty>' for r in ctx))}")
say(f"  Status dist: {dict(Counter(sv(r['props'],'Status') or '<empty>' for r in ctx))}")
for r in ctx:
    if not sv(r["props"], "Type"):
        say(f"    UNTYPED {r['id'][:8]} status={sv(r['props'],'Status')} | {r['title'][:70]!r}")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_kernel", "investigation.txt"), "w") as fh:
    fh.write("\n".join(OUT) + "\n")
