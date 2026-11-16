"""v2 Phase B - the schema changes, then the value changes they enable.

Schema first, because every property change here is either reversible (a rename
keeps the property id and every view that binds to it) or a drop of something
measured to be empty. Values second, because an option cannot be removed until
the rows that hold it have been moved.

Subcommands:
  schema       renames, drops, option scales, new properties
  goals        collapse Annual-Goal/Quarterly-Goal into Goal and backfill Cycle
  identity     clear the Type of the 22 identity placeholder rows
  synth-status remap the Synthesis Status lifecycle onto Raw/Distilled/Applied/Archived
  report       what the live state looks like now
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import (Checkpoint, get, patch, plain_text, post,  # noqa: E402
                           query_data_source, title_of)

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "v2_phase_b.json")

DS = {
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
}
DB = {
    "Profile": "38dc18ce-5aab-80ed-9946-ff7f7680a897",
    "Trajectory": "38dc18ce-5aab-8079-b805-ec3c476260b6",
    "Logbook": "0baacff9-75c7-43b0-9449-efd5011c0afc",
    "Synthesis": "2acc18ce-5aab-80f8-b13b-f5e18b1b5272",
    "Atlas": "a624f4d9-7071-4366-9021-6f3f0cd50e04",
    "Cadence": "4f66d24d-000b-4e36-9f31-f2afc3cbd6d4",
}
LIFEOS_HOME = "40fc18ce-5aab-8160-b8b4-d4f56a2598d6"

# --- what Phase B changes ------------------------------------------------
DATABASE_RENAMES = [("Atlas", "Context", "Atlas")]
PROPERTY_RENAMES = [
    ("Trajectory", "End Date", "Due"),
    ("Trajectory", "Output URL", "Link"),
    ("Cadence", "Focus", "Planned Work"),
    ("Synthesis", "Date", "Captured"),
    ("Synthesis", "Capture Method", "Source"),
    ("Logbook", "Source Project", "Project"),
]
# The 17 lens fields the Chair approved for removal. Next Touch is not dropped
# but renamed: v2 wants an Atlas "Reconnect By" date, and Next Touch is that
# field (0 rows), so it is reused rather than duplicated.
LENS_DROPS = [
    ("Profile", "Archetype Role"), ("Profile", "Complex"),
    ("Profile", "Drive Activation"), ("Profile", "Shadow Pattern"),
    ("Atlas", "Aspirational Drive"), ("Atlas", "Core Shadow"),
    ("Atlas", "Developmental Altitude"), ("Atlas", "Influence Toolkit"),
    ("Atlas", "Value Exchange Balance"), ("Atlas", "Engagement Blueprint"),
    ("Atlas", "Covenant"), ("Atlas", "Key Personal Intel"),
    ("Atlas", "Account Type"), ("Atlas", "Balance"), ("Atlas", "Institution"),
    ("Atlas", "Last Interaction Sentiment"),
]
COMPUTED_DROPS = [
    ("Profile", "Context YAML"), ("Trajectory", "Context YAML"),
    ("Synthesis", "Context YAML"), ("Atlas", "Context YAML"),
    ("Atlas", "Agent Card"),
]
# option scales: the retired values, removed only after the rows moved
TRAJECTORY_TYPE = ["Goal", "Project", "Campaign", "Task", "Content"]
TRAJECTORY_PRIORITY = ["P1", "P2", "P3", "P4"]
ATLAS_TYPE = ["Person", "Organization", "Community", "Place"]
ATLAS_NETWORKING = ["Key Ally", "Active Collaborator", "Mentor/Advisor",
                    "Protégé/Mentee", "Peer/Sounding Board"]
SYNTHESIS_TYPE = ["Note", "Insight", "Reference"]
SYNTHESIS_SOURCE = ["Me", "Web Clip", "Voice", "Agent", "Import"]
ATLAS_TOUCH_EVERY = ["Weekly", "Fortnightly", "Monthly", "Quarterly", "Never"]


def schema_of(label):
    return get(f"/v1/data_sources/{DS[label]}").get("properties", {})


def rename_property(label, old, new):
    props = schema_of(label)
    if old not in props:
        if new in props:
            print(f"  {label}.{old} -> {new}: already renamed")
            return True
        print(f"  {label}.{old} -> {new}: SKIPPED (no such property)")
        return False
    if new in props:
        print(f"  {label}.{old} -> {new}: SKIPPED ({new} already exists)")
        return False
    resp = patch(f"/v1/data_sources/{DS[label]}", {"properties": {old: {"name": new}}})
    live = resp.get("properties", {})
    ok = new in live and old not in live
    print(f"  {label}.{old} -> {new}: {'renamed' if ok else 'FAILED'}")
    return ok


def drop_property(label, prop):
    props = schema_of(label)
    if prop not in props:
        print(f"  {label}.{prop}: already absent")
        return True
    resp = patch(f"/v1/data_sources/{DS[label]}", {"properties": {prop: None}})
    still = prop in resp.get("properties", {})
    print(f"  {label}.{prop}: {'dropped' if not still else 'STILL PRESENT'}")
    return not still


def option_list(label, prop, kind="select"):
    p = schema_of(label).get(prop)
    if not p:
        return []
    return p.get(kind, {}).get("options", [])


def set_options(label, prop, names, kind="select"):
    """Rewrite a select's option list, keeping the ids of the options that stay
    (so the rows that hold them keep their value) and adding/removing the rest."""
    current = option_list(label, prop, kind)
    by_name = {o["name"]: o for o in current}
    out = []
    for name in names:
        old = by_name.get(name)
        item = {"name": name}
        if old:
            if old.get("id"):
                item["id"] = old["id"]
            if old.get("color"):
                item["color"] = old["color"]
        out.append(item)
    resp = patch(f"/v1/data_sources/{DS[label]}", {
        "properties": {prop: {"type": kind, kind: {"options": out}}}})
    live = resp.get("properties", {}).get(prop, {}).get(kind, {}).get("options", [])
    print(f"  {label}.{prop}: {[o['name'] for o in live]}")
    return live


def add_property(label, name, body):
    props = schema_of(label)
    if name in props:
        print(f"  {label}.{name}: already present")
        return
    resp = patch(f"/v1/data_sources/{DS[label]}", {"properties": {name: body}})
    ok = name in resp.get("properties", {})
    print(f"  {label}.{name}: {'added' if ok else 'FAILED'}")


DASHBOARD_LINKS = {
    # linked database block id -> the name the dashboard link should carry
    "40fc18ce-5aab-81b2-abff-e1fb4bd3eab8": "Inbox",
    "40fc18ce-5aab-81b6-b1b4-dd93f3e1c58f": "Due this week",
    "40fc18ce-5aab-81e7-a541-fbd85c2693d6": "Reconnect Today",
    "410c18ce-5aab-8192-be1d-fb5daa688cbb": "Last 7 days",
    "410c18ce-5aab-814e-bd6f-ed721896931d": "Review due",
}


def rename_database(label, old_title, new_title):
    resp = patch(f"/v1/databases/{DB[label]}", {
        "title": [{"type": "text", "text": {"content": new_title}}]})
    got = plain_text(resp.get("title"))
    print(f"  database {old_title!r} -> {new_title!r}: {got!r}")


def name_dashboard_links():
    """The five linked databases on the Life-OS Home page all carried the title
    'Untitled', so the dashboard read as five identical blocks. Each link's
    view is named, so the link is named after it.

    A linked database has its own database object (its own id, its own title),
    so the title is set on that object - PATCHing the block itself is refused.
    """
    for block_id, name in DASHBOARD_LINKS.items():
        db = get(f"/v1/databases/{block_id}")
        current = plain_text(db.get("title"))
        if current == name:
            print(f"  dashboard link {block_id[:10]}: already {name!r}")
            continue
        resp = patch(f"/v1/databases/{block_id}", {
            "title": [{"type": "text", "text": {"content": name}}]})
        got = plain_text(resp.get("title"))
        print(f"  dashboard link {block_id[:10]}: {current!r} -> {got!r}")


def child_databases(block_id):
    out = []
    cursor = None
    while True:
        path = f"/v1/blocks/{block_id}/children?page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        resp = get(path)
        for b in resp.get("results", []):
            if b.get("type") == "child_database":
                out.append(b)
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return out


def cmd_schema():
    print("database renames")
    for label, old, new in DATABASE_RENAMES:
        rename_database(label, old, new)

    print("\ndashboard links")
    name_dashboard_links()

    print("\nproperty renames")
    for label, old, new in PROPERTY_RENAMES:
        rename_property(label, old, new)

    print("\nlens fields (0 populated - dropped)")
    for label, prop in LENS_DROPS:
        drop_property(label, prop)

    print("\ncomputed fields (formula/rollup - retired)")
    for label, prop in COMPUTED_DROPS:
        drop_property(label, prop)

    print("\nAtlas: Next Touch becomes Reconnect By, Touch Every is added")
    rename_property("Atlas", "Next Touch", "Reconnect By")
    add_property("Atlas", "Touch Every", {
        "select": {"options": [{"name": n, "color": "gray"} for n in ATLAS_TOUCH_EVERY]}})

    print("\noption scales")
    set_options("Trajectory", "Type", TRAJECTORY_TYPE)
    set_options("Trajectory", "Priority", TRAJECTORY_PRIORITY)
    set_options("Atlas", "Type", ATLAS_TYPE)
    set_options("Atlas", "Networking Profile", ATLAS_NETWORKING)
    set_options("Synthesis", "Type", SYNTHESIS_TYPE)
    rename_property("Synthesis", "Capture Method", "Source")
    set_options("Synthesis", "Source", SYNTHESIS_SOURCE)

    print("\nSynthesis.Drives -> Trajectory")
    add_property("Synthesis", "Drives", {
        "relation": {"database_id": DB["Trajectory"],
                     "data_source_id": DS["Trajectory"],
                     "type": "dual_property",
                     "dual_property": {"synced_property_name": "Distilled From"}}})


def _traj_rows():
    out = []
    for page in query_data_source(DS["Trajectory"], page_size=100):
        props = page.get("properties", {})
        ptype = (props.get("Type") or {}).get("select")
        cycle = (props.get("Cycle") or {}).get("relation") or []
        out.append({
            "id": page["id"],
            "title": title_of(page),
            "type": ptype["name"] if ptype else None,
            "cycle": [c["id"] for c in cycle],
            "status": ((props.get("Status") or {}).get("status") or {}).get("name"),
        })
    return out


def cmd_goals():
    """Collapse the two goal types into Goal, and read the horizon off the title
    where it is unambiguous.

    The goal rows are identified from the pre-change row dump, because removing
    the old Type options has already cleared their type (which is the point:
    the type scale no longer carries a kind/horizon mix).
    """
    dump = os.path.join(ROOT, "_kernel", "pages", "Trajectory.jsonl")
    goal_ids = {}
    with open(dump, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            prop = (r.get("props") or {}).get("Type") or {}
            sel = prop.get("select") or {}
            if sel.get("name") in ("Annual-Goal", "Quarterly-Goal"):
                goal_ids[r["id"]] = {"title": r["title"], "old": sel["name"]}
    print(f"goal rows named by the pre-change dump: {len(goal_ids)}")

    rows = {r["id"]: r for r in _traj_rows()}
    cad = []
    for page in query_data_source(DS["Cadence"], page_size=100):
        props = page.get("properties", {})
        ctype = (props.get("Type") or {}).get("select")
        cad.append({
            "id": page["id"],
            "title": title_of(page),
            "key": plain_text((props.get("Key") or {}).get("rich_text", [])),
            "type": ctype["name"] if ctype else None,
        })
    quarters = {c["title"]: c for c in cad if c["type"] == "Quarter"}
    years = {c["title"]: c for c in cad if c["type"] == "Year"}
    print(f"cadence: {len(quarters)} quarters, {len(years)} years")

    ckpt = Checkpoint(CKPT)
    unresolved = []
    for gid, info in goal_ids.items():
        row = rows.get(gid)
        if not row:
            print(f"  MISSING row {gid}")
            continue
        title = row["title"]
        target = None
        note = ""
        m = re.match(r"^\[?\[?Q([1-4])\s+(\d{4})", title)
        if m:
            q = f"Q{m.group(1)} {m.group(2)}"
            target = quarters.get(q)
            note = f"quarter {q}" + ("" if target else " (not in Cadence)")
        else:
            m2 = re.match(r"^Years?\s+(\d+)(?:\s*[-–]\s*(\d+))?", title)
            if m2:
                n = int(m2.group(1))
                if m2.group(2):
                    note = f"multi-year {m2.group(1)}-{m2.group(2)}"
                else:
                    year = 2025 + n
                    target = years.get(str(year))
                    note = f"year {year}" + ("" if target else " (not in Cadence)")
        if row["cycle"]:
            print(f"  keep cycle  {title[:58]}")
            continue
        if target:
            if ckpt.skip(gid):
                continue
            patch(f"/v1/pages/{gid}", {"properties": {
                "Type": {"select": {"name": "Goal"}},
                "Cycle": {"relation": [{"id": target["id"]}]}}})
            ckpt.mark(gid)
            print(f"  Goal+cycle  {title[:58]} -> {target['title']} ({note})")
        else:
            if not ckpt.skip(gid):
                patch(f"/v1/pages/{gid}", {"properties": {
                    "Type": {"select": {"name": "Goal"}}}})
                ckpt.mark(gid)
            unresolved.append((gid, title, note))
            print(f"  Goal only   {title[:58]} ({note or 'no horizon in title'})")
    ckpt.flush()
    print(f"\ngoals left without a horizon: {len(unresolved)}")
    for gid, title, note in unresolved:
        print(f"    {title[:70]!r} {note}")
    with open(os.path.join(ROOT, "_kernel", "goals_without_horizon.json"), "w",
              encoding="utf-8") as fh:
        json.dump(unresolved, fh, indent=1, ensure_ascii=False)


def cmd_year_horizons():
    """The roadmap goals name a year ("Year 4" ... "Year 12") that the Cadence
    spine does not carry yet. A horizon that the title states and the spine does
    not hold is a missing row, not an unknown horizon: the Year rows are created
    (Year 1 = 2026, from 'Q4 2026: Year 1 Review + Year 2 Planning') and the
    goals are linked to them."""
    rows = {r["id"]: r for r in _traj_rows()}
    cad = []
    for page in query_data_source(DS["Cadence"], page_size=100):
        props = page.get("properties", {})
        ctype = (props.get("Type") or {}).get("select")
        cad.append({"id": page["id"], "title": title_of(page),
                    "type": ctype["name"] if ctype else None})
    years = {c["title"]: c for c in cad if c["type"] == "Year"}
    print(f"cadence year rows: {sorted(years)}")

    unresolved = json.load(open(os.path.join(
        ROOT, "_kernel", "goals_without_horizon.json"), encoding="utf-8"))
    ckpt = Checkpoint(CKPT)
    for gid, title, note in unresolved:
        m = re.match(r"^Years?\s+(\d+)(?:\s*[-–]\s*(\d+))?", title)
        if not m or m.group(2):
            continue
        year = 2025 + int(m.group(1))
        if str(year) in years:
            target = years[str(year)]
        else:
            if ckpt.skip(f"y:{year}"):
                continue
            resp = post("/v1/pages", {
                "parent": {"type": "data_source_id", "data_source_id": DS["Cadence"]},
                "properties": {
                    "Name": {"title": [{"type": "text", "text": {"content": str(year)}}]},
                    "Key": {"rich_text": [{"type": "text", "text": {"content": str(year)}}]},
                    "Type": {"select": {"name": "Year"}},
                    "Summary": {"rich_text": [{"type": "text", "text": {
                        "content": f"{year} - the year horizon of the roadmap goals."}}]},
                }})
            target = {"id": resp["id"], "title": str(year)}
            years[str(year)] = target
            ckpt.mark(f"y:{year}")
            print(f"  created cadence year {year}: {resp['id']}")
        if ckpt.skip(gid):
            continue
        patch(f"/v1/pages/{gid}", {"properties": {
            "Type": {"select": {"name": "Goal"}},
            "Cycle": {"relation": [{"id": target["id"]}]}}})
        ckpt.mark(gid)
        print(f"  {title[:58]} -> cycle {target['title']}")
    ckpt.flush()

    left = []
    for gid, title, note in unresolved:
        m = re.match(r"^Years?\s+(\d+)(?:\s*[-–]\s*(\d+))?", title)
        if m and not m.group(2):
            continue
        left.append((gid, title, note))
    with open(os.path.join(ROOT, "_kernel", "goals_without_horizon.json"), "w",
              encoding="utf-8") as fh:
        json.dump(left, fh, indent=1, ensure_ascii=False)
    print(f"\ngoals still without a horizon: {len(left)}")
    for gid, title, note in left:
        print(f"    {title[:70]!r} {note}")


def cmd_identity():
    """The 22 identity placeholder rows in Trajectory keep their place and their
    Involves link, but their Type goes: the Trajectory ladder is Goal, Project,
    Campaign, Task, Content."""
    rows = _traj_rows()
    identity = [r for r in rows
                if r["type"] in ("Value", "Purpose", "Identity-Statement", "Vision-Statement")]
    print(f"identity rows in Trajectory: {len(identity)}")
    ckpt = Checkpoint(CKPT)
    for r in identity:
        if ckpt.skip(r["id"]):
            continue
        patch(f"/v1/pages/{r['id']}", {"properties": {"Type": {"select": None}}})
        ckpt.mark(r["id"])
        print(f"  cleared {r['title'][:60]}")
    ckpt.flush()


def cmd_synth_status():
    """Synthesis.Status becomes a queue agents can poll: Raw, Distilled, Applied,
    Archived. The emoji lifecycle is renamed in place (the rows follow their
    option), and the blank rows become Raw."""
    opts = option_list("Synthesis", "Status", "status")
    print("current status options:", [o["name"] for o in opts])
    by_name = {o["name"]: o for o in opts}

    # The API will add and remove a status option but will NOT rename one: a
    # request that carries a new name for an existing id comes back with the
    # old name. So the clean names are added, the rows are moved onto them, and
    # the emoji options are then removed.
    wanted = ["Raw", "Distilled", "Applied", "Archived"]
    keep = [o for o in opts if o["name"] in wanted]
    add = [{"name": n, "color": "gray"} for n in wanted if n not in by_name]
    if add:
        resp = patch(f"/v1/data_sources/{DS['Synthesis']}", {
            "properties": {"Status": {"type": "status",
                                      "status": {"options": keep + add}}}})
        opts = resp.get("properties", {}).get("Status", {}).get(
            "status", {}).get("options", [])
        print("after adding:", [o["name"] for o in opts])

    # move the rows: blank -> Raw, Identified -> Distilled, Activated and
    # Capitalized -> Applied, Archived -> Archived
    mapping = {"💡 Identified": "Distilled", "✅ Activated": "Applied",
               "🏆 Capitalized": "Applied", "🧊 Archived": "Archived", None: "Raw"}
    counts = Counter()
    ckpt = Checkpoint(CKPT)
    for page in query_data_source(DS["Synthesis"], page_size=100):
        prop = page.get("properties", {}).get("Status") or {}
        current = (prop.get("status") or {}).get("name")
        target = mapping.get(current)
        if target is None or target == current:
            counts[f"kept:{current}"] += 1
            continue
        if ckpt.skip(page["id"]):
            continue
        patch(f"/v1/pages/{page['id']}", {"properties": {
            "Status": {"status": {"name": target}}}})
        ckpt.mark(page["id"])
        counts[f"{current}->{target}"] += 1
    ckpt.flush()
    print("row moves:", dict(counts))

    # now the emoji options hold no rows and can go
    opts = option_list("Synthesis", "Status", "status")
    remaining = [o for o in opts if o["name"] in wanted]
    resp = patch(f"/v1/data_sources/{DS['Synthesis']}", {
        "properties": {"Status": {"type": "status", "status": {"options": remaining}}}})
    live = resp.get("properties", {}).get("Status", {}).get("status", {}).get("options", [])
    print("final status options:", [(o["name"], o.get("id")) for o in live])


def cmd_report():
    for label in DS:
        props = schema_of(label)
        n = sum(1 for _ in query_data_source(DS[label], page_size=100))
        print(f"{label:12} rows={n:<6} props={len(props)}")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    {"schema": cmd_schema, "goals": cmd_goals, "year-horizons": cmd_year_horizons,
     "identity": cmd_identity,
     "synth-status": cmd_synth_status, "report": cmd_report}[cmd]()


if __name__ == "__main__":
    main()
