"""Measure the Trajectory terrain from the cached snapshot (offline, no API calls).

Every count the plan asserts is recomputed here from `_kernel/rows_cache.json`,
so each claim in the plan is either confirmed against live data or corrected.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import plain_text  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUTDIR = os.path.join(ROOT, "_kernel")

LIVE = {"Inbox", "Backlog", "Active", "Paused"}
TERMINAL = {"Done", "Dropped"}


def val(page, name):
    p = page.get("properties", {}).get(name)
    if not p:
        return None
    t = p.get("type")
    if t == "title":
        return plain_text(p.get("title"))
    if t == "rich_text":
        return plain_text(p.get("rich_text"))
    if t == "select":
        s = p.get("select")
        return s.get("name") if s else None
    if t == "status":
        s = p.get("status")
        return s.get("name") if s else None
    if t == "multi_select":
        return [o.get("name") for o in p.get("multi_select", [])]
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    if t == "number":
        n = p.get("number")
        return n
    if t == "date":
        d = p.get("date")
        return d.get("start") if d else None
    if t == "checkbox":
        return p.get("checkbox")
    if t == "url":
        return p.get("url")
    return None


def main():
    cache = json.load(open(os.path.join(OUTDIR, "rows_cache.json"), encoding="utf-8"))
    traj = cache["Trajectory"]
    R = {}
    out = []
    w = out.append

    def sect(title):
        w("")
        w(f"=== {title} ===")

    w(f"Trajectory rows cached: {len(traj)}")

    # ---------- index ----------
    by_id = {p["id"]: p for p in traj}
    title_by_id = {p["id"]: (val(p, "Name") or "") for p in traj}
    key_by_id = {p["id"]: (val(p, "Key") or "") for p in traj}

    type_counts = Counter(val(p, "Type") or "(none)" for p in traj)
    status_counts = Counter(val(p, "Status") or "(none)" for p in traj)
    sect("Type x Status")
    w(f"types: {dict(type_counts)}")
    w(f"status: {dict(status_counts)}")
    matrix = defaultdict(Counter)
    for p in traj:
        matrix[val(p, "Type") or "(none)"][val(p, "Status") or "(none)"] += 1
    for t in sorted(matrix):
        w(f"  {t}: {dict(matrix[t])}")

    live_rows = [p for p in traj if (val(p, "Status") or "") in LIVE]
    dropped = [p for p in traj if val(p, "Status") == "Dropped"]
    done = [p for p in traj if val(p, "Status") == "Done"]
    w(f"\nlive(non-terminal)={len(live_rows)} done={len(done)} dropped={len(dropped)} "
      f"terminal={len(done)+len(dropped)}")

    # ---------- the plan's table ----------
    sect("Live rows: field coverage (plan's table)")
    fields = ["Parent", "Area", "Cycle", "Due", "Serves", "Involves"]
    w(f"{'type':10} {'rows':>5} " + " ".join(f"{f:>9}" for f in fields))
    for t in sorted(type_counts):
        rows = [p for p in live_rows if (val(p, "Type") or "") == t]
        if not rows:
            continue
        cells = []
        for f in fields:
            n = sum(1 for p in rows if val(p, f))
            cells.append(f"{n:>9}")
        w(f"{t:10} {len(rows):>5} " + " ".join(cells))
    R["live_coverage"] = {
        t: {f: sum(1 for p in live_rows if (val(p, "Type") or "") == t and val(p, f))
            for f in fields}
        for t in type_counts}

    # ---------- finding 1: identity chain ----------
    sect("Finding 1 — identity chain")
    goals_live = [p for p in live_rows if val(p, "Type") == "Goal"]
    w(f"live goals: {len(goals_live)}")
    w(f"goals with Serves: {sum(1 for p in goals_live if val(p, 'Serves'))}")
    # goals whose parent is a dropped row
    sev_goals = []
    for p in goals_live:
        par = val(p, "Parent") or []
        if not par:
            continue
        pp = by_id.get(par[0])
        if pp and val(pp, "Status") == "Dropped":
            sev_goals.append((p, pp))
    w(f"live goals parented to a Dropped row: {len(sev_goals)}")
    c = Counter()
    for _, pp in sev_goals:
        c[(val(pp, "Type"), key_by_id.get(pp["id"], ""), title_by_id.get(pp["id"], ""))] += 1
    for k, n in c.most_common():
        w(f"    parent {k} x{n}")
    # identity placeholders overall
    ident = [p for p in traj if (val(p, "Key") or "").startswith("identity:")
             or "identity" in (val(p, "Key") or "").lower()]
    w(f"rows whose Key mentions identity: {len(ident)}")
    w(f"  of those Dropped: {sum(1 for p in ident if val(p, 'Status') == 'Dropped')}")
    # profile keys
    prof_keys = {val(p, "Key"): p["id"] for p in cache["Profile"] if val(p, "Key")}
    w(f"profile keys: {sorted(prof_keys)}")
    matched = 0
    unmatched = []
    for p, pp in sev_goals:
        pk = (key_by_id.get(pp["id"], "") or "")
        cand = pk.split(":")[-1] if ":" in pk else pk
        if cand in prof_keys:
            matched += 1
        else:
            unmatched.append((title_by_id.get(pp["id"], ""), pk))
    w(f"dropped-parent goals whose parent key matches a Profile Key: {matched}/{len(sev_goals)}")
    for t, k in unmatched:
        w(f"    UNMATCHED parent title={t!r} key={k!r}")
    R["severed_goals"] = [{"id": p["id"], "title": title_by_id[p["id"]],
                           "parent": pp["id"], "parent_title": title_by_id[pp["id"]],
                           "parent_key": key_by_id.get(pp["id"], "")} for p, pp in sev_goals]
    # all Serves users
    w(f"rows with Serves (any type): {sum(1 for p in traj if val(p, 'Serves'))}")

    # ---------- finding 2: Active has no time anchor ----------
    sect("Finding 2 — Active has no time anchor")
    actives = [p for p in traj if val(p, "Status") == "Active"]
    w(f"Active rows total: {len(actives)}")
    w(f"  by type: {dict(Counter(val(p, 'Type') for p in actives))}")
    w(f"  with Cycle: {sum(1 for p in actives if val(p, 'Cycle'))}")
    w(f"  with Due: {sum(1 for p in actives if val(p, 'Due'))}")
    act_tasks = [p for p in actives if val(p, "Type") == "Task"]
    w(f"Active tasks: {len(act_tasks)}  with Cycle: {sum(1 for p in act_tasks if val(p, 'Cycle'))}"
      f"  with Due: {sum(1 for p in act_tasks if val(p, 'Due'))}")
    w(f"  priority mix: {dict(Counter(val(p, 'Priority') for p in act_tasks))}")
    w(f"  owner mix: {dict(Counter(val(p, 'Owner') for p in act_tasks))}")
    w(f"  system mix: {dict(Counter(val(p, 'System') for p in act_tasks))}")
    inbox = [p for p in traj if val(p, "Status") == "Inbox"]
    w(f"Inbox rows: {len(inbox)}  by type: {dict(Counter(val(p, 'Type') for p in inbox))}")
    w(f"cold start Inbox+Active = {len(inbox) + len(actives)}")
    R["active_tasks_no_cycle"] = [p["id"] for p in act_tasks if not val(p, "Cycle")]

    # ---------- finding 3: goals can't measure ----------
    sect("Finding 3 — measurement")
    w(f"Goals (all rows) with Target: {sum(1 for p in traj if val(p, 'Type') == 'Goal' and val(p, 'Target') is not None)}")
    for f in ("Unit", "Current", "Progress"):
        w(f"  goals with {f}: {sum(1 for p in traj if val(p, 'Type') == 'Goal' and val(p, f) not in (None, '', []))}")
    w(f"Goals (all) with Target but no Unit: "
      f"{sum(1 for p in traj if val(p, 'Type') == 'Goal' and val(p, 'Target') is not None and not val(p, 'Unit'))}")
    prog = [(p["id"], val(p, "Progress")) for p in traj if val(p, "Progress") is not None]
    w(f"rows with manual Progress: {len(prog)}  by type: {dict(Counter(val(by_id[i], 'Type') for i, _ in prog))}")
    w(f"  values: {Counter(v for _, v in prog).most_common(12)}")
    lb_proj = sum(1 for p in cache["Logbook"] if val(p, "Project"))
    w(f"Logbook rows with Project: {lb_proj} / {len(cache['Logbook'])}")
    dr = sum(1 for p in cache["Synthesis"] if val(p, "Drives"))
    w(f"Synthesis rows with Drives: {dr} / {len(cache['Synthesis'])}")
    w(f"Trajectory rows with Distilled From: {sum(1 for p in traj if val(p, 'Distilled From'))}")
    # metric candidates from logbook Type:Subtype
    metric_c = Counter()
    for p in cache["Logbook"]:
        t, st = val(p, "Type"), val(p, "Subtype")
        if t and st:
            metric_c[f"{t.lower()}:{st.lower()}"] += 1
    w(f"Logbook Type:Subtype metric vocabulary: {dict(metric_c.most_common(30))}")
    R["metric_vocab"] = dict(metric_c.most_common())

    # ---------- finding 4: parent rule unmet ----------
    sect("Finding 4 — parent matrix")
    for t in ("Goal", "Project", "Campaign", "Task", "Content"):
        rows = [p for p in live_rows if val(p, "Type") == t]
        if not rows:
            continue
        parent_types = Counter()
        for p in rows:
            par = val(p, "Parent") or []
            parent_types[val(by_id[par[0]], "Type") if par and par[0] in by_id else ("(none)" if not par else "(missing)")] += 1
        w(f"{t}: {len(rows)} rows; parent types {dict(parent_types)}")
    # subtasks
    subtasks = []
    for p in live_rows:
        if val(p, "Type") != "Task":
            continue
        par = val(p, "Parent") or []
        if par and par[0] in by_id and val(by_id[par[0]], "Type") == "Task":
            subtasks.append((p, by_id[par[0]]))
    w(f"live Task->Task parent rows: {len(subtasks)}")
    for p, pp in subtasks:
        w(f"    {title_by_id[p['id']]!r} under {title_by_id[pp['id']]!r}")
    R["subtasks"] = [{"id": p["id"], "title": title_by_id[p["id"]], "parent": pp["id"],
                      "parent_title": title_by_id[pp["id"]]} for p, pp in subtasks]

    # ---------- finding 5: two properties mean two things ----------
    sect("Finding 5 — Owner / System")
    w(f"Owner mix (all): {dict(Counter(val(p, 'Owner') for p in traj))}")
    w(f"Owner mix (live): {dict(Counter(val(p, 'Owner') for p in live_rows))}")
    w(f"System mix (all): {dict(Counter(val(p, 'System') for p in traj))}")
    w(f"System mix (live): {dict(Counter(val(p, 'System') for p in live_rows))}")
    w(f"System mix (dropped): {dict(Counter(val(p, 'System') for p in dropped))}")
    ventures = {"job-engine", "freelance-engine", "quant-finance", "design-aesthetics",
                "relationship-intel", "research-engine"}
    vrows = [p for p in traj if val(p, "System") in ventures]
    w(f"rows with a venture-tag System: {len(vrows)} (live {sum(1 for p in vrows if val(p,'Status') in LIVE)})")
    w(f"  of those with an Area: {sum(1 for p in vrows if val(p, 'Area'))}")
    w(f"  Agent-owned among them: {sum(1 for p in vrows if val(p, 'Owner') == 'Agent')}")
    w(f"Owner=Agent total: {sum(1 for p in traj if val(p, 'Owner') == 'Agent')}")
    w(f"Owner=Agent live: {sum(1 for p in live_rows if val(p, 'Owner') == 'Agent')}")
    w(f"Owner=Agent by type (live): {dict(Counter(val(p, 'Type') for p in live_rows if val(p,'Owner')=='Agent'))}")
    w(f"Owner=Agent by type (all): {dict(Counter(val(p, 'Type') for p in traj if val(p,'Owner')=='Agent'))}")
    w(f"Agent-owned dropped tasks: {sum(1 for p in dropped if val(p,'Type')=='Task' and val(p,'Owner')=='Agent')}")
    w(f"forge rows total: {sum(1 for p in traj if val(p, 'System') == 'forge')}")
    w(f"forge dropped tasks: {sum(1 for p in dropped if val(p,'Type')=='Task' and val(p,'System')=='forge')}")
    w(f"forge live: {sum(1 for p in live_rows if val(p, 'System') == 'forge')}")
    # multi-area check
    multi_area = [p for p in traj if len(val(p, "Area") or []) > 1]
    w(f"rows with >1 Area: {len(multi_area)}")
    # areas catalog
    w("\nAreas catalog:")
    for p in cache["Areas"]:
        w(f"    {val(p, 'Name')!r} key={val(p, 'Key')!r} type={val(p, 'Type')} status={val(p, 'Status')}")

    # ---------- finding 6: schema drift ----------
    sect("Finding 6 — key formats and other drift")
    keys = [val(p, "Key") or "" for p in traj]
    w(f"rows with a Key: {sum(1 for k in keys if k)} / {len(traj)}")
    pref = Counter(k.split(":")[0] if ":" in k else ("traj-" if k.startswith("traj-") else "(none)") for k in keys)
    w(f"Key prefix families: {dict(pref.most_common())}")
    w(f"rows whose Key starts with traj-: {sum(1 for k in keys if k.startswith('traj-'))}")
    w(f"Start Date populated: {sum(1 for p in traj if val(p, 'Start Date'))}")
    w(f"Due populated: {sum(1 for p in traj if val(p, 'Due'))}")
    w(f"Access mix: {dict(Counter(val(p, 'Access') for p in traj))}")
    w(f"Priority mix (live): {dict(Counter(val(p, 'Priority') for p in live_rows))}")
    w(f"Summary filled (live): {sum(1 for p in live_rows if val(p, 'Summary'))}")
    # dates on active tasks
    w(f"Active tasks last edited in last 30d: "
      f"{sum(1 for p in act_tasks if p['last_edited_time'] > '2026-10-08')}")
    w(f"Active tasks edited before 2026-10-08: "
      f"{sum(1 for p in act_tasks if p['last_edited_time'] <= '2026-10-08')}")

    # ---------- cadence ----------
    sect("Cadence")
    cad = cache["Cadence"]
    byc = Counter(val(p, "Type") for p in cad)
    w(f"types: {dict(byc)}")
    weeks = sorted([(val(p, "Key") or "", val(p, "Dates"), val(p, "Name"), p["id"])
                    for p in cad if val(p, "Type") == "Week"], key=lambda x: x[0])
    w(f"weeks: {len(weeks)}")
    for k, d, n, pid in weeks:
        w(f"    {k} dates={d} name={n!r}")
    qtr = sorted([(val(p, "Key") or "", val(p, "Dates"), val(p, "Name"), p["id"])
                  for p in cad if val(p, "Type") == "Quarter"], key=lambda x: x[0])
    w(f"quarters: {len(qtr)}")
    for k, d, n, pid in qtr:
        w(f"    {k} dates={d} name={n!r}")
    yrs = [(val(p, "Key") or "", val(p, "Dates"), val(p, "Name")) for p in cad if val(p, "Type") == "Year"]
    w(f"years: {yrs}")
    months = [(val(p, "Key") or "", val(p, "Dates")) for p in cad if val(p, "Type") == "Month"]
    w(f"months: {len(months)}")
    R["cadence"] = {"weeks": weeks, "quarters": qtr, "years": yrs,
                    "months": [m[0] for m in months]}

    # ---------- cycle usage on trajectory ----------
    sect("Cycle usage on Trajectory")
    cyc = Counter()
    for p in traj:
        c = val(p, "Cycle") or []
        if c:
            cid = c[0]
            cyc[(val(by_id.get(cid), "Type") if cid in by_id else "?", val(by_id.get(cid), "Key") if cid in by_id else "?")] += 1
    for k, n in cyc.most_common(40):
        w(f"    {k} x{n}")

    # ---------- logbook project coverage by trajectory row ----------
    sect("Logbook.Project coverage")
    lp = Counter()
    for p in cache["Logbook"]:
        c = val(p, "Project") or []
        for cid in c:
            lp[cid] += 1
    w(f"distinct trajectory rows referenced by Logbook.Project: {len(lp)}")
    w(f"trajectory rows referenced: {len(lp)} of {len(traj)}")
    tp_types = Counter(val(by_id[c], "Type") for c in lp if c in by_id)
    w(f"referenced trajectory rows by type: {dict(tp_types)}")
    missing = [c for c in lp if c not in by_id]
    w(f"referenced ids not in trajectory: {len(missing)}")
    R["logbook_project_coverage"] = {"distinct": len(lp), "by_type": dict(tp_types)}

    # ---------- synthesis drives ----------
    sd = Counter()
    for p in cache["Synthesis"]:
        for cid in (val(p, "Drives") or []):
            sd[cid] += 1
    w(f"\nSynthesis.Drives -> trajectory rows: {len(sd)}")
    w(f"  by trajectory type: {dict(Counter(val(by_id[c], 'Type') for c in sd if c in by_id))}")

    # ---------- profile rows ----------
    sect("Profile rows")
    for p in cache["Profile"]:
        w(f"    {val(p, 'Name')!r} key={val(p, 'Key')!r} type={val(p, 'Type')} "
          f"status={val(p, 'Status')} access={val(p, 'Access')} "
          f"servedBy={len(val(p, 'Served By') or [])} "
          f"synth={len(val(p, 'Related to Synthesis (Condenses Into)') or [])} "
          f"parent={len(val(p, 'Parent') or [])}")

    # ---------- drop candidates / stale options ----------
    sect("Dropped-row inventory (what is being retired)")
    w(f"dropped by type: {dict(Counter(val(p, 'Type') for p in dropped))}")
    w(f"dropped by system: {dict(Counter(val(p, 'System') for p in dropped))}")
    w(f"dropped by key-prefix: "
      f"{dict(Counter((val(p,'Key') or '').split(':')[0] if ':' in (val(p,'Key') or '') else '(none)' for p in dropped))}")
    # sample dropped non-task rows
    w("\nsample dropped rows (non-Task, first 25):")
    n = 0
    for p in dropped:
        if val(p, "Type") == "Task":
            continue
        w(f"    {val(p,'Type')} {title_by_id[p['id']]!r} key={val(p,'Key')!r} system={val(p,'System')!r}")
        n += 1
        if n >= 25:
            break

    with open(os.path.join(OUTDIR, "trajectory_terrain.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    with open(os.path.join(OUTDIR, "trajectory_terrain.json"), "w", encoding="utf-8") as fh:
        json.dump(R, fh, indent=1)
    print("\n".join(out))


if __name__ == "__main__":
    main()
