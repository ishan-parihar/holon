"""Measure the live facts the v2 re-architecture decisions hinge on.

Every question the v2 page raises in section 7 ("Decisions needed") is answered
here from live data, so the decisions are made on evidence rather than on the
audit's inherited counts.
"""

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


prof = load("Profile")
traj = load("Trajectory")
log = load("Logbook")
syn = load("Synthesis")
atlas = load("Context_A")
notes = load("NotesManagement")

say("=" * 78)
say("V2 DECISION EVIDENCE (live, post-migration)")
say("=" * 78)

# ---------------------------------------------------------------- D5: Pattern / State lens
say("\n## Decision 5 - Profile 'Pattern' rows, and the State/Pattern lens group")
ptypes = Counter()
for r in prof:
    for t in (sv(r["props"], "Type") or []):
        ptypes[t] += 1
say(f"  Profile rows={len(prof)}  Type dist={dict(ptypes)}")
say(f"  Profile.Status dist={dict(Counter(sv(r['props'],'Status') or '<empty>' for r in prof))}")
for prop in ["Archetype Role", "Complex", "Drive Activation", "Shadow Pattern"]:
    n = sum(1 for r in prof if sv(r["props"], prop))
    say(f"  lens '{prop}': populated on {n}/{len(prof)} Profile rows")
pat_elsewhere = sum(1 for r in traj if "pattern" in (r["title"] or "").lower())
say(f"  Trajectory rows whose TITLE contains 'pattern': {pat_elsewhere}")

# ---------------------------------------------------------------- D6: Atlas lens usage
say("\n## Decision 6 - Atlas lens fields (rule: move to page body if <10% of Person rows use it)")
people = [r for r in atlas if sv(r["props"], "Type") == "Person"]
LENS = ["Aspirational Drive", "Core Shadow", "Developmental Altitude", "Influence Toolkit",
        "Value Exchange Balance", "Engagement Blueprint", "Covenant", "Key Personal Intel"]
REMOVE = ["Account Type", "Balance", "Institution", "Last Interaction Sentiment", "Next Touch"]
say(f"  Person rows={len(people)}  Community rows={sum(1 for r in atlas if sv(r['props'],'Type')=='Community')}")
for prop in LENS + REMOVE:
    n = sum(1 for r in people if sv(r["props"], prop))
    pct = (100.0 * n / len(people)) if people else 0
    tag = "LENS" if prop in LENS else "REMOVE"
    verdict = "KEEP" if pct >= 10 else "-> page body" if prop in LENS else "safe to drop"
    say(f"  {tag:6} {prop:28} used by {n:3}/{len(people)} Person rows ({pct:5.1f}%)  {verdict}")

# ---------------------------------------------------------------- D3: Trajectory Goal horizon
say("\n## Decision 3 - Annual-Goal / Quarterly-Goal -> Goal, horizon from Cycle")
ttypes = Counter(sv(r["props"], "Type") or "<empty>" for r in traj)
say(f"  Trajectory.Type dist={dict(ttypes)}")
goals = [r for r in traj if sv(r["props"], "Type") in ("Annual-Goal", "Quarterly-Goal", "Milestone")]
say(f"  goal-like rows={len(goals)}")
cyc = sum(1 for r in goals if sv(r["props"], "Cycle"))
say(f"  goal-like rows with a Cycle relation: {cyc}/{len(goals)}")
say(f"  goal-like rows with End Date: {sum(1 for r in goals if sv(r['props'],'End Date'))}")
say(f"  goal-like rows with Start Date: {sum(1 for r in goals if sv(r['props'],'Start Date'))}")
say("  sample goal titles (for Cycle coverage):")
for r in goals[:10]:
    say(f"    {sv(r['props'],'Type')!s:14} cycle={len(sv(r['props'],'Cycle') or [])} "
        f"end={sv(r['props'],'End Date')} | {r['title'][:58]!r}")
nong = [r for r in traj if sv(r["props"], "Type") in ("Annual-Goal", "Quarterly-Goal", "Milestone")
        and not sv(r["props"], "Cycle")]
say(f"  goal-like rows WITHOUT Cycle (horizon would be lost): {len(nong)}")
for r in nong[:8]:
    say(f"    {sv(r['props'],'Type')!s:14} | {r['title'][:64]!r}")

# ---------------------------------------------------------------- D9/D7: Synthesis
say("\n## Synthesis - Status lifecycle, Priority, Raw Content, Source")
say(f"  Status dist={dict(Counter(sv(r['props'],'Status') or '<empty>' for r in syn))}")
say(f"  Capture Method dist={dict(Counter(sv(r['props'],'Capture Method') or '<empty>' for r in syn))}")
say(f"  rows with Priority populated: {sum(1 for r in syn if sv(r['props'],'Priority'))}")
say(f"  rows with Raw Content: {sum(1 for r in syn if (sv(r['props'],'Raw Content') or '').strip())}")
say(f"  rows with Date populated: {sum(1 for r in syn if sv(r['props'],'Date'))}")
say(f"  rows with Source URL populated: {sum(1 for r in syn if sv(r['props'],'Source URL'))}")
say(f"  rows with Area populated: {sum(1 for r in syn if sv(r['props'],'Area'))}")

# ---------------------------------------------------------------- D10: Notes Management
say("\n## Decision 10 - Notes Management vs Synthesis duplication")
syn_titles = Counter((r["title"] or "").strip().lower() for r in syn)
note_titles = Counter((r["title"] or "").strip().lower() for r in notes)
overlap = {t: n for t, n in note_titles.items() if t and t in syn_titles}
say(f"  Notes Management rows={len(notes)}   Synthesis rows={len(syn)}")
say(f"  exact title overlap: {len(overlap)} distinct titles")
for t, n in list(overlap.items())[:12]:
    say(f"    {n:2}x {t[:78]!r}")
say(f"  Notes Management rows with a body (Content non-empty): "
    f"{sum(1 for r in notes if (sv(r['props'],'Content') or sv(r['props'],'Description') or '').strip())}")

# ---------------------------------------------------------------- Logbook content loss
say("\n## Logbook - what removal would cost")
say(f"  rows with Content populated: {sum(1 for r in log if (sv(r['props'],'Content') or '').strip())}")
say(f"  rows with Source Project populated: {sum(1 for r in log if sv(r['props'],'Source Project'))}")
say(f"  rows with Subtype populated: {sum(1 for r in log if (sv(r['props'],'Subtype') or '').strip())}")
say(f"  rows with Area populated: {sum(1 for r in log if sv(r['props'],'Area'))}")
say(f"  rows with Type=Activity: {sum(1 for r in log if sv(r['props'],'Type')=='Activity')}")

# ---------------------------------------------------------------- Trajectory Description
say("\n## Trajectory - Description freeze (Phase D)")
say(f"  rows with Description populated: {sum(1 for r in traj if (sv(r['props'],'Description') or '').strip())}")
say(f"  rows with Output URL populated: {sum(1 for r in traj if sv(r['props'],'Output URL'))}")
say(f"  rows with End Date populated: {sum(1 for r in traj if sv(r['props'],'End Date'))}")
say(f"  rows with Start Date populated: {sum(1 for r in traj if sv(r['props'],'Start Date'))}")
say(f"  rows with Target/Current/Unit populated: {sum(1 for r in traj if sv(r['props'],'Target') or sv(r['props'],'Current'))}")
say(f"  rows with Progress populated: {sum(1 for r in traj if sv(r['props'],'Progress') is not None)}")
say(f"  rows with System populated: {sum(1 for r in traj if sv(r['props'],'System'))}")

# ---------------------------------------------------------------- Area usage
say("\n## Area - how many rows currently point at a Profile Area")
for label, rows, prop in (("Trajectory", traj, "Area"), ("Logbook", log, "Area"),
                           ("Synthesis", syn, "Area"), ("Atlas", atlas, "Area")):
    say(f"  {label:11} {prop}: {sum(1 for r in rows if sv(r['props'], prop))}/{len(rows)} rows populated")
say(f"  Profile rows that are Areas: {sum(1 for r in prof if 'Area' in (sv(r['props'],'Type') or []))}")

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_kernel", "v2_decision_evidence.txt"),
          "w", encoding="utf-8") as fh:
    fh.write("\n".join(OUT) + "\n")
