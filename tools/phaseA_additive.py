"""Phase A of the five-coordinate model: additive and reversible.

Adds to Trajectory:
  Anchor       self-relation to Trajectory (dual "Anchored") - the root Goal a row serves
  Closed On    date, stamped when a row reaches Done or Dropped
  Measured On  date, stamped when a Goal's Current is written
  Cycle Key    rollup of the Cycle relation's Key
  This Week    formula: is the Cycle the current ISO week

Adds to Areas:
  Charter      relation to a Trajectory Goal (dual "Chartered") - the standing
               outcome an Area serves

And it:
  * rewrites the Type option descriptions to the per-type contract
  * rewrites the Trajectory contract to the five coordinates
  * converts Channel from free text to a select (it is empty on all 1,071 rows)
  * removes Audience (empty on all 1,071 rows)
  * deletes the two dead views and gives the Goals view its native tree

Every call is separate and every failure is reported rather than raised, so one
refused shape cannot block the rest.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, NotionError  # noqa: E402

TOKEN = os.environ["NOTION_API_TOKEN"]
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TRAJ_DB = "38dc18ce-5aab-8079-b805-ec3c476260b6"
TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
AREAS_DS = "822de34f-9d0f-417d-a1f6-91970e27251c"
LOG = []


def log(m):
    print(m)
    LOG.append(str(m))


def view_call(path, method="GET", body=None, version="2026-03-11"):
    url = "https://api.notion.com" + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {TOKEN}", "Notion-Version": version,
        "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"__error__": e.code, "body": e.read().decode()[:300]}


TYPE_DESCRIPTIONS = {
    "Goal": ("A horizon. Parent: a Goal or nothing, depth at most 3 (Anchor > Year > "
             "Quarter). Cycle: Year or Quarter, kept after Done. Serves: required on a "
             "root Goal. Metric, Target, Unit, Current, Measured On: Goal only. Done when "
             "Current reaches Target or every child is Done; Closed On set."),
    "Project": ("A committed body of work. Parent: a Goal or none. Cycle: Quarter. Anchor: "
                "the Goal it serves, required before Active. Done when every child is Done; "
                "Closed On set."),
    "Campaign": ("A time-boxed push. Parent: a Goal or none. Cycle: Quarter. Anchor required "
                 "before Active. Start Date and Due carry the window. Done when the window "
                 "ends; Closed On set."),
    "Task": ("One unit of work. Parent: a Project or a Campaign, or none when Area is set. "
             "Cycle: Week. Anchor required before Active. Subtasks are checklists in the "
             "body, not rows. Done when the work is done; Closed On set."),
    "Content": ("A piece to publish. Parent: a Campaign or a Project, or none. Cycle: Week. "
                "Anchor required before Active. Due is the publish date, Channel is where. "
                "Done when Link is set; Closed On set."),
}

TRAJECTORY_DESC = """LifeOS Trajectory: every row is intent with an end. 1,071 rows, one table, five coordinates.

FIVE COORDINATES - every row is located by these, and nothing else is a coordinate:
- Type     what it is. Goal | Project | Campaign | Task | Content. The ladder and the legal parent of each type are written into that type's own option description, so the schema is the spec.
- Status   how committed it is. Inbox | Backlog | Active | Paused | Done | Dropped.
- Cycle    when it is committed, and it is never cleared on Done. Goal = Year or Quarter; Project and Campaign = Quarter; Task and Content = Week.
- Anchor   why it exists: the root Goal it serves. One read, then that Goal's Serves gives the Profile Value. Every live row resolves to an Anchor; a row that does not is still being shaped.
- Area     where it belongs: one life domain or venture. Area routes; it never changes Status.

CONTAINMENT IS NOT PURPOSE. Parent is what is inside what (and Children is its inverse). Anchor is which outcome the work serves. A row may have both, one, or neither; a row without a Parent is not an orphan if it has an Anchor.

STATUS SCALE
- Inbox: captured, Name only. Every agent-created row starts here, and an agent writes Status=Inbox explicitly.
- Backlog: shaped (Type, Area or Parent, Summary) but unscheduled.
- Active: committed, so it carries a Cycle. Your weekly plan is what makes a row Active.
- Paused: deliberately held; the reason goes in the page body.
- Done and Dropped: terminal. Done and Dropped rows keep their Cycle and gain a Closed On date.

READING ORDER (cold start): 1. Profile rows that are not Sealed. 2. Areas. 3. The current Week and Quarter. 4. Active Goals, Projects and Campaigns. 5. Tasks whose Cycle is the current Week. 6. Inbox. Everything else is fetched by Anchor or Parent on demand.

POLLING QUEUES (filters on stored fields only): Shape = Status is Inbox. Wire = live rows with no Anchor. Plan = Backlog at P1-P2 with no Cycle. Stale = Active and not edited in 30 days. Measure = Goals with a Metric whose Current is empty or old. Roll = Active rows whose Cycle has ended.

CORE PROPERTIES: ID | Name (title) | Type | Status | Priority | Area -> Areas | Summary | Key | Writer | Owner | Serves -> Profile | Cycle -> Cadence | Closed On | Measured On | Anchor | Parent | Children | Involves -> Atlas | Logs -> Logbook | Metric | Target | Unit | Current | Link | Channel | Access.

RULES
1. Key is a stable machine key (traj-<slug>) written once and never changed. Legacy keys keep their old prefixes; new rows use traj-<slug>.
2. Writer records who produced the row (human, compass, forge, campaigns, logbook). Provenance only.
3. Owner = who executes the work. Me = the human; Agent = an agent that does the work itself, such as the campaigns engine publishing.
4. Serves links a root Goal to the Profile Value it serves. Everything below inherits it.
5. Anchor is the root Goal a row serves. Set it when the row is shaped; re-anchor a subtree when its root changes.
6. Area routes the row to one life domain or venture. One Area, no more.
7. Metric names the Logbook Type:Subtype that measures a Goal. Current is the measured value in Unit, written at the weekly review with Measured On beside it.
8. Due is an external deadline or a publish date. It is not a commitment - Cycle is.
9. An entity that now lives in the Atlas keeps a Dropped placeholder row here so every backlink survives; its Involves relation points at the Atlas row.
10. Agents never write a Sealed row and never write identity rows."""


def patch_ds(ds, body, label):
    try:
        resp = patch(f"/v1/data_sources/{ds}", body)
    except NotionError as exc:
        log(f"  [FAIL] {label}: {str(exc)[:300]}")
        return None
    log(f"  [ok] {label}")
    return resp


def main():
    log("=== PHASE A — additive, reversible ===")

    log("\n-- 1. the new Trajectory properties --")
    resp = patch_ds(TRAJ_DS, {"properties": {
        "Anchor": {"relation": {
            "database_id": TRAJ_DB, "data_source_id": TRAJ_DS,
            "type": "dual_property",
            "dual_property": {"synced_property_name": "Anchored"}}},
        "Closed On": {"date": {}},
        "Measured On": {"date": {}},
        "Cycle Key": {"rollup": {
            "relation_property_name": "Cycle", "rollup_property_name": "Key",
            "function": "show_original"}},
        "This Week": {"formula": {"expression":
            'if(empty(prop("Cycle Key")), false, contains(prop("Cycle Key").join(","), '
            'formatDate(now(), "GGGG-[W]WW")))'}},
    }}, "Anchor, Closed On, Measured On, Cycle Key, This Week")
    if resp:
        props = resp.get("properties", {})
        log(f"    Trajectory now has {len(props)} properties")
        for n in ("Anchor", "Anchored", "Closed On", "Measured On", "Cycle Key", "This Week"):
            log(f"      {n}: {'present' if n in props else 'ABSENT'}")

    log("\n-- 2. Areas.Charter --")
    resp = patch_ds(AREAS_DS, {"properties": {
        "Charter": {"relation": {
            "database_id": TRAJ_DB, "data_source_id": TRAJ_DS,
            "type": "dual_property",
            "dual_property": {"synced_property_name": "Chartered"}}},
    }}, "Areas.Charter -> a Trajectory Goal")
    if resp:
        log(f"    Areas now has {len(resp.get('properties', {}))} properties")

    log("\n-- 3. Channel becomes a select; Audience goes --")
    patch_ds(TRAJ_DS, {"properties": {"Channel": {"select": {"options": [
        {"name": "LinkedIn", "color": "blue"},
        {"name": "Instagram", "color": "pink"},
        {"name": "YouTube", "color": "red"},
        {"name": "Substack", "color": "orange"},
        {"name": "Newsletter", "color": "yellow"},
        {"name": "Blog", "color": "green"},
        {"name": "X", "color": "gray"},
        {"name": "Podcast", "color": "purple"},
        {"name": "Medium", "color": "brown"},
        {"name": "Other", "color": "default"},
    ]}}}}, "Channel -> select")
    patch_ds(TRAJ_DS, {"properties": {"Audience": None}}, "remove Audience")

    log("\n-- 4. the per-type contract, in the Type option descriptions --")
    schema = get(f"/v1/data_sources/{TRAJ_DS}")["properties"]
    opts = schema["Type"]["select"]["options"]
    payload = []
    for o in opts:
        entry = {"name": o["name"], "id": o["id"], "color": o["color"]}
        if o["name"] in TYPE_DESCRIPTIONS:
            entry["description"] = TYPE_DESCRIPTIONS[o["name"]]
        elif o.get("description"):
            entry["description"] = o["description"]
        payload.append(entry)
    patch_ds(TRAJ_DS, {"properties": {"Type": {"type": "select", "select": {"options": payload}}}},
             "Type option descriptions")
    for n, d in (("Anchor", "The root Goal this row serves - why it exists. One read gives the goal; the goal's Serves gives the Profile Value. Every live row resolves to an Anchor. Set it when the row is shaped; re-anchor a subtree when its root changes."),
                 ("Closed On", "The date the row reached Done or Dropped. Set it at the moment of the change, never afterwards. A row that predates this column keeps it empty."),
                 ("Measured On", "The date the Goal's Current was last measured. It is what makes 'old' in the Measure queue checkable."),
                 ("Cycle Key", "The Key of the Cadence row this row is committed in, e.g. 2026-W45. A rollup of Cycle - read it; do not write it."),
                 ("This Week", "True when the Cycle is the current ISO week. A formula, for the human's views; agents read the stored Cycle.")):
        patch_ds(TRAJ_DS, {"properties": {n: {"description": d}}}, f"{n} description")

    log("\n-- 5. the Trajectory contract --")
    try:
        patch(f"/v1/databases/{TRAJ_DB}", {"description": [
            {"type": "text", "text": {"content": TRAJECTORY_DESC[i:i + 1900]}}
            for i in range(0, len(TRAJECTORY_DESC), 1900)]})
        from notion_client import plain_text
        got = plain_text(get(f"/v1/databases/{TRAJ_DB}").get("description"))
        log(f"  [ok] contract written, {len(got)} chars")
    except NotionError as exc:
        log(f"  [FAIL] contract: {str(exc)[:250]}")

    log("\n-- 6. the dead views --")
    views = view_call(f"/v1/views?data_source_id={TRAJ_DS}&page_size=100").get("results", [])
    byname = {}
    for v in views:
        detail = view_call(f"/v1/views/{v['id']}")
        byname.setdefault(detail.get("name"), []).append(v["id"])
    for name in ("Compass", "Identity (see Profile)"):
        for vid in byname.get(name, []):
            r = view_call(f"/v1/views/{vid}", "DELETE")
            log(f"  [{'ok' if '__error__' not in r else 'FAIL'}] delete view {name!r} {vid}")

    log("\n-- 7. the Goals view gets its native tree --")
    for name in ("Goals", "Hierarchy"):
        for vid in byname.get(name, []):
            r = view_call(f"/v1/views/{vid}", "PATCH",
                          {"configuration": {"type": "table",
                                             "subtasks": {"display_mode": "enabled"}}})
            cfg = r.get("configuration") if "__error__" not in r else r
            log(f"  {name}: {json.dumps(cfg)[:180]}")

    with open(os.path.join(ROOT, "_kernel", "phaseA_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== PHASE A DONE ===")


if __name__ == "__main__":
    main()
