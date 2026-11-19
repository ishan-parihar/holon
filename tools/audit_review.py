"""Audit the reviewer's claims against the live workspace.

Every claim in the review is a hypothesis until it is read back. This script
checks them one by one, plus the three things the review's decisions need:
the two Goal families, the Done Content rows (do their bodies carry the link?),
and the Logbook rows whose Subtype would have to be backfilled.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))
from notion_client import get, plain_text, query_data_source  # noqa: E402

DS = {
    "Areas": "822de34f-9d0f-417d-a1f6-91970e27251c",
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
    "Skills": "934915f2-3d88-4dce-b83c-9d3a57a7e62a",
}
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = []


def w(s=""):
    print(s)
    OUT.append(str(s))


def val(page, name):
    if page is None:
        return None
    p = page.get("properties", {}).get(name)
    if not p:
        return None
    t = p.get("type")
    if t == "title":
        return plain_text(p.get("title"))
    if t == "rich_text":
        return plain_text(p.get("rich_text"))
    if t == "select":
        return (p.get("select") or {}).get("name")
    if t == "status":
        return (p.get("status") or {}).get("name")
    if t == "multi_select":
        return [o.get("name") for o in p.get("multi_select", [])]
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    if t == "number":
        return p.get("number")
    if t == "date":
        return (p.get("date") or {}).get("start")
    if t == "url":
        return p.get("url")
    return None


def body(pid):
    try:
        return get(f"/v1/pages/{pid}/markdown").get("markdown", "")
    except Exception:  # noqa: BLE001
        return ""


def main():
    rows = {lab: list(query_data_source(DS[lab], page_size=100)) for lab in DS}
    traj = rows["Trajectory"]
    byid = {p["id"]: p for p in traj}
    allidx = {}
    for lab, rs in rows.items():
        for p in rs:
            allidx.setdefault(p["id"], p)
    live = [p for p in traj if val(p, "Status") != "Dropped"]
    done = [p for p in traj if val(p, "Status") == "Done"]
    dropped = [p for p in traj if val(p, "Status") == "Dropped"]
    schema = {lab: get(f"/v1/data_sources/{DS[lab]}")["properties"] for lab in DS}

    w("=" * 72)
    w("THE REVIEW'S CLAIMS, CHECKED")
    w("=" * 72)

    w("\n## 1. Half the table isn't live intent")
    w(f"   dropped={len(dropped)} done={len(done)} live={len(live)} of {len(traj)}")
    w(f"   dropped by writer: {dict(Counter(val(p,'Writer') for p in dropped))}")
    w(f"   dropped without a Type: {sum(1 for p in dropped if not val(p,'Type'))}")
    w(f"   review says: 376 forge leads, 99 untyped tombstones, 61 other")

    w("\n## 2. The parent rule can't be met")
    for t in ("Campaign", "Content", "Project"):
        rs = [p for p in live if val(p, "Type") == t]
        nopar = [p for p in rs if not (val(p, "Parent") or [])]
        w(f"   {t}: {len(rs)} live, {len(nopar)} with no Parent")
    camps = [p for p in live if val(p, "Type") == "Campaign"]
    with_area = [p for p in camps if val(p, "Area")]
    w(f"   Campaigns with an Area: {len(with_area)} of {len(camps)}")
    for p in camps:
        if not val(p, "Area"):
            w(f"     no Area: {val(p,'Name')!r} writer={val(p,'Writer')}")

    w("\n## 3. 'Why' costs a tree walk")
    depth = Counter()
    for p in live:
        d = 0
        cur = p
        while True:
            par = val(cur, "Parent") or []
            if not par or par[0] not in byid:
                break
            cur = byid[par[0]]
            d += 1
            if d > 8:
                break
        depth[d] += 1
    w(f"   containment depth of live rows: {dict(sorted(depth.items()))}")
    roots = [p for p in live if not (val(p, "Parent") or [])]
    w(f"   root rows (no Parent): {len(roots)}  by type: {dict(Counter(val(p,'Type') for p in roots))}")
    w(f"   root rows with no Serves: {sum(1 for p in roots if not (val(p,'Serves') or []))}")
    for p in roots:
        if not (val(p, "Serves") or []):
            w(f"     {val(p,'Type')!s:9} {val(p,'Name')[:46]!r} status={val(p,'Status')}")

    w("\n## 4. Area is copied, not inherited")
    par_no_area = [p for p in live if (val(p, "Parent") or []) and not (val(p, "Area"))]
    w(f"   live rows with a Parent and no Area: {len(par_no_area)}  "
      f"by type: {dict(Counter(val(p,'Type') for p in par_no_area))}")
    inherit = 0
    for p in par_no_area:
        par = byid.get((val(p, "Parent") or [None])[0])
        if par and val(par, "Area"):
            inherit += 1
    w(f"   of those, the Parent has an Area to inherit: {inherit}")

    w("\n## 5. Two clocks, no history")
    wk = [p for p in traj if (val(p, "Cycle") or [])
          and val(allidx.get((val(p, "Cycle") or [None])[0]), "Key") == "2026-W45"]
    w(f"   rows whose Cycle is 2026-W45: {len(wk)}")
    tasks = [p for p in traj if val(p, "Type") == "Task" and val(p, "Status") != "Dropped"]
    cont = [p for p in traj if val(p, "Type") == "Content" and val(p, "Status") != "Dropped"]
    w(f"   Tasks: {len(tasks)} live, Due set on {sum(1 for p in tasks if val(p,'Due'))}")
    w(f"   Content: {len(cont)} live, Due set on {sum(1 for p in cont if val(p,'Due'))}")
    w(f"   Done rows that keep a Cycle: {sum(1 for p in done if val(p,'Cycle'))} of {len(done)}")
    w(f"   'Due this week' would catch: "
      f"{sum(1 for p in tasks+cont if val(p,'Due') and '2026-11-02' <= val(p,'Due') <= '2026-11-08')}")

    w("\n## 6. 'Done' can't be audited")
    dcontent = [p for p in done if val(p, "Type") == "Content"]
    w(f"   Done Content rows: {len(dcontent)}, of those with no Link: "
      f"{sum(1 for p in dcontent if not val(p,'Link'))}")
    w(f"   Done rows with no Closed On: every one (the column does not exist yet)")
    camps_live = [p for p in camps]
    w(f"   Campaigns with a Due (the window): {sum(1 for p in camps_live if val(p,'Due'))} of {len(camps_live)}")
    w(f"   Campaigns with a Start Date: {sum(1 for p in camps_live if val(p,'Start Date'))} of {len(camps_live)}")
    goals = [p for p in traj if val(p, "Type") == "Goal"]
    w(f"   Goals with Current written: {sum(1 for p in goals if val(p,'Current') is not None)}")

    w("\n## 7. The evidence loop is open")
    w(f"   Logbook rows linked to Trajectory: {sum(1 for p in rows['Logbook'] if val(p,'Logs'))}")
    w(f"   Logbook.Subtype set: {sum(1 for p in rows['Logbook'] if val(p,'Subtype'))} of {len(rows['Logbook'])}")
    money = [p for p in rows["Logbook"] if val(p, "Type") == "Money"]
    inter = [p for p in rows["Logbook"] if val(p, "Type") == "Interaction"]
    syst = [p for p in rows["Logbook"] if val(p, "Type") == "System"]
    w(f"   Logbook.Value set on Money rows: {sum(1 for p in money if val(p,'Value') is not None)} of {len(money)}")
    w(f"   Money={len(money)} Interaction={len(inter)} System={len(syst)} "
      f"-> the rows a Subtype backfill would touch: {len(money)+len(inter)+len(syst)}")

    w("\n## 8. Goal does three jobs")
    hz = [p for p in goals if re.search(r"\b(Year\s+\d+|Q[1-4]\s+\d{4})\b", val(p, "Name") or "")]
    w(f"   Goal names embedding a horizon: {len(hz)} of {len(goals)}")
    yr = defaultdict(list)
    for p in goals:
        m = re.search(r"Year\s+(\d+)", val(p, "Name") or "")
        if m:
            yr[int(m.group(1))].append(p)
    for n in sorted(yr):
        if len(yr[n]) > 1:
            w(f"     Year {n}: {len(yr[n])} goals")
            for p in yr[n]:
                w(f"        {val(p,'Name')[:58]!r} status={val(p,'Status')} "
                  f"serves={[val(allidx.get(x),'Name') for x in (val(p,'Serves') or [])]} "
                  f"cycle={[val(allidx.get(x),'Key') for x in (val(p,'Cycle') or [])]} "
                  f"target={val(p,'Target')} area={[val(allidx.get(x),'Name') for x in (val(p,'Area') or [])]}")

    w("\n## 9. Rules are restated, not referenced")
    w("   the matrix lives in: the Trajectory DB description, 5 Type option descriptions,")
    w("   the Agent Spec, the data-model reference, the 4 protocols, and the spec page")

    w("\n## 10. Dead surface")
    for prop in ("Channel", "Audience", "Link"):
        n = sum(1 for p in traj if val(p, prop))
        w(f"   Trajectory.{prop} set on {n} of {len(traj)} rows")
    w(f"   Trajectory properties: {len(schema['Trajectory'])}")
    w("   (the view-column claim is checked by the views API, separately)")

    w("\n## 11. Cadence")
    cad = rows["Cadence"]
    w(f"   Cadence rows: {len(cad)}; Review Done ticked: "
      f"{sum(1 for p in cad if val(p,'Review Done'))}")
    weeks = sorted(val(p, "Key") for p in cad if val(p, "Type") == "Week")
    w(f"   weeks: {len(weeks)} {weeks[0]}..{weeks[-1]}")

    w("\n## 12. the review's correction to my proposal")
    spec = open(os.path.join(ROOT, "_kernel", "spec_page_id.txt"), encoding="utf-8").read().strip()
    md = get(f"/v1/pages/{spec}/markdown").get("markdown", "")
    for line in md.splitlines():
        if "Campaign" in line and ("no Area" in line or "Area =" in line):
            w(f"   spec page says: {line[:200]}")

    w("\n" + "=" * 72)
    w("WHAT THE DECISIONS NEED")
    w("=" * 72)

    w("\n## A. the two Goal families, side by side")
    for p in goals:
        nm = val(p, "Name") or ""
        if re.match(r"Year \d+", nm) or nm.startswith("Q1 2026") or nm.startswith("Q2 2026"):
            par = val(p, "Parent") or []
            w(f"   {val(p,'Status'):8} {nm[:52]!r:56} serves="
              f"{[val(allidx.get(x),'Name') for x in (val(p,'Serves') or [])]} "
              f"parent={val(allidx.get(par[0]),'Name') if par else None!r} "
              f"cycle={[val(allidx.get(x),'Key') for x in (val(p,'Cycle') or [])]} "
              f"target={val(p,'Target')} unit={val(p,'Unit')!r} metric={val(p,'Metric')!r}")

    w("\n## B. the Done Content rows: is the link in the body?")
    urlre = re.compile(r"https?://\S+")
    with_url = 0
    for p in dcontent:
        md = body(p["id"])
        if urlre.search(md):
            with_url += 1
    w(f"   Done Content rows whose body carries a URL: {with_url} of {len(dcontent)}")
    for p in dcontent[:8]:
        md = body(p["id"]).strip().replace("\n", " | ")
        w(f"     {val(p,'Name')[:42]!r} link={val(p,'Link')!r} body={md[:110]!r}")

    w("\n## C. can Logbook.Subtype be derived mechanically?")
    for label, group in (("Money", money), ("Interaction", inter), ("System", syst)):
        w(f"   --- {label} ({len(group)} rows): sample summaries")
        for p in group[:10]:
            w(f"       {val(p,'Summary') or val(p,'Name')!r:70} value={val(p,'Value')} unit={val(p,'Unit')}")
    signed = sum(1 for p in money if re.search(r"\|\s*-\d", val(p, "Name") or ""))
    w(f"   Money rows whose title carries a negative amount: {signed} of {len(money)}")

    w("\n## D. the Logbook Period formula (for a This Week formula)")
    w(f"   {json.dumps(schema['Logbook'].get('Period', {}).get('formula'))[:600]}")

    with open(os.path.join(ROOT, "_kernel", "review_audit.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(OUT) + "\n")
    print("\nwrote _kernel/review_audit.txt")


if __name__ == "__main__":
    main()
