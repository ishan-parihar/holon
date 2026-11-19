"""Step 1 of the Trajectory re-architecture: text and defaults only.

Nothing here writes to a row. It changes what the workspace says about itself:

  1. the two relation names that read backwards
  2. every Trajectory property description
  3. the Type option descriptions - the legal-parent matrix, carried by the schema
  4. the Status option descriptions, and the option order set to the documented scale
  5. the Trajectory database description - the contract
  6. the Logbook descriptions that the measurement spine depends on
  7. the two Skills-database reference pages that were empty

The API cannot set a status group's default option (four spellings accepted and
ignored), so the default stays Active in the UI; the contract below states the
rule and the capture protocols write Status=Inbox explicitly.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))
from notion_client import get, patch, NotionError  # noqa: E402
from lifeos_client import write_body  # noqa: E402

DB = {
    "Areas": "7e744eab-3d08-4a4e-b0f6-f99de208103f",
    "Profile": "38dc18ce-5aab-80ed-9946-ff7f7680a897",
    "Trajectory": "38dc18ce-5aab-8079-b805-ec3c476260b6",
    "Logbook": "0baacff9-75c7-43b0-9449-efd5011c0afc",
    "Synthesis": "2acc18ce-5aab-80f8-b13b-f5e18b1b5272",
    "Atlas": "a624f4d9-7071-4366-9021-6f3f0cd50e04",
    "Cadence": "4f66d24d-000b-4e36-9f31-f2afc3cbd6d4",
    "Skills": "932367b0-bb6c-464e-9362-2e51644c908f",
}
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
SKILL_PKG = os.path.expanduser("~/.agents/skills/life-os-notion")
REPORT = []


def log(msg):
    print(msg)
    REPORT.append(str(msg))


def chunks(text, size=1900):
    return [text[i:i + size] for i in range(0, len(text), size)]


def set_db_description(db_id, text):
    body = {"description": [{"type": "text", "text": {"content": c}} for c in chunks(text)]}
    try:
        patch(f"/v1/databases/{db_id}", body)
    except NotionError:
        patch(f"/v1/databases/{db_id}",
              {"description": [{"text": {"content": c}} for c in chunks(text)]})
    got = "".join(x.get("plain_text", "") for x in
                  get(f"/v1/databases/{db_id}").get("description", []))
    return got == text, len(got)


def cfg(prop):
    """The type-specific payload for a property, preserving what is there."""
    kind = prop["type"]
    if kind in ("select", "status"):
        opts = [{"name": o["name"], "id": o["id"], "color": o["color"],
                 **({"description": o["description"]} if o.get("description") else {})}
                for o in prop[kind]["options"]]
        out = {"type": kind, kind: {"options": opts}}
        if kind == "status":
            out[kind]["groups"] = prop[kind].get("groups", [])
        return out
    if kind == "multi_select":
        opts = [{"name": o["name"], "id": o["id"], "color": o["color"]}
                for o in prop[kind]["options"]]
        return {"type": kind, kind: {"options": opts}}
    if kind == "rich_text":
        return {"rich_text": {}}
    if kind == "title":
        return {"title": {}}
    if kind == "number":
        return {"number": prop.get("number") or {"format": "number"}}
    if kind == "date":
        return {"date": {}}
    if kind == "url":
        return {"url": {}}
    if kind == "checkbox":
        return {"checkbox": {}}
    if kind == "relation":
        rel = dict(prop["relation"])
        return {"relation": rel}
    raise KeyError(kind)


def set_desc(ds, name, description=None, extra=None, kind=None):
    """Set a property's description, carrying its type config so the API accepts it."""
    schema = get(f"/v1/data_sources/{ds}")["properties"]
    prop = schema.get(name)
    if prop is None:
        log(f"  [MISS] {name} is not on this data source")
        return False
    body = dict(cfg(prop))
    if extra:
        body.update(extra)
    if description is not None:
        body["description"] = description
    try:
        resp = patch(f"/v1/data_sources/{ds}", {"properties": {name: body}})
    except NotionError as exc:
        log(f"  [FAIL] {name}: {str(exc)[:220]}")
        return False
    got = resp.get("properties", {}).get(name)
    if got is None:
        log(f"  [FAIL] {name} vanished from the response")
        return False
    return True


def rename(ds, old, new):
    try:
        resp = patch(f"/v1/data_sources/{ds}", {"properties": {old: {"name": new}}})
    except NotionError as exc:
        log(f"  [FAIL] rename {old} -> {new}: {str(exc)[:220]}")
        return False
    props = resp.get("properties", {})
    ok = new in props and old not in props
    log(f"  [rename] {old} -> {new}: {'ok' if ok else 'CHECK'}")
    return ok


def set_option_descriptions(ds, name, descriptions, order=None):
    """Rewrite a select/status property's options, keeping every option id."""
    schema = get(f"/v1/data_sources/{ds}")["properties"]
    prop = schema[name]
    kind = prop["type"]
    options = {o["name"]: o for o in prop[kind]["options"]}
    names = order or list(options)
    missing = [n for n in names if n not in options]
    if missing:
        log(f"  [FAIL] {name}: unknown options {missing}")
        return False
    payload = []
    for n in names:
        o = options[n]
        entry = {"name": n, "id": o["id"], "color": o["color"]}
        if n in descriptions:
            entry["description"] = descriptions[n]
        elif o.get("description"):
            entry["description"] = o["description"]
        payload.append(entry)
    body = {"type": kind, kind: {"options": payload}}
    if kind == "status":
        groups = []
        for g in prop[kind].get("groups", []):
            groups.append({"id": g["id"], "name": g["name"], "color": g["color"],
                           "option_ids": [i for i in g["option_ids"]]})
        # keep each group's membership, but follow the new option order inside it
        for g in groups:
            g["option_ids"] = [o["id"] for o in payload
                               if o["id"] in g["option_ids"]]
        body[kind]["groups"] = groups
    try:
        resp = patch(f"/v1/data_sources/{ds}", {"properties": {name: body}})
    except NotionError as exc:
        log(f"  [FAIL] {name} options: {str(exc)[:220]}")
        return False
    live = resp.get("properties", {}).get(name, {}).get(kind, {}).get("options", [])
    log(f"  [{name}] options now {[o['name'] for o in live]}")
    return True


# ---------------------------------------------------------------- the texts

TRAJECTORY_DESC = """LifeOS Trajectory: every row is intent with an end.

LADDER (Type): Goal > Project | Campaign > Task | Content. The ladder is fixed; the wiring is what was missing.

LEGAL-PARENT MATRIX - the rule, stated once, and repeated in each Type option's description:
- Goal: parent is a Goal or nothing; depth capped at 3 (Anchor > Year > Quarter). Cycle: Year or Quarter. Serves is REQUIRED on a top-level Goal; everything below inherits it by walking Parent to the root.
- Project: parent is a Goal, required. Cycle: Quarter. Done when every child is Done.
- Campaign: parent is a Goal, required. Cycle: Quarter. Done when the window ends.
- Task: parent is a Project or a Campaign, or nothing when Area is set. Cycle: Week. Subtasks are checklists in the page body, not rows.
- Content: parent is a Campaign, or a Project for a one-off. Cycle: Week. Done when Link is set.

STATUS SCALE: Inbox | Backlog | Active | Paused | Done | Dropped.
- Inbox: captured, Name only. Every agent-created row starts here.
- Backlog: shaped (Type, Area or Parent, Summary) but unscheduled.
- Active: committed, so it carries a Cycle. Your weekly plan is what makes a row Active.
- Paused: deliberately held; the reason goes in the page body.
- Done and Dropped: terminal. Dropped rows are kept for history and backlinks; never delete a row.

READING ORDER (cold start): 1. Profile rows that are not Sealed. 2. Areas. 3. The current Week and Quarter. 4. Active Goals, Projects and Campaigns. 5. Tasks whose Cycle is the current Week. 6. Inbox. Everything else is fetched by Parent on demand.

POLLING QUEUES (filters on stored fields only): Shape = Status is Inbox. Wire = live rows breaking the matrix. Plan = Backlog at P1-P2 with no Cycle. Stale = Active and not edited in 30 days. Measure = Goals with a Metric whose Current is empty or old.

CORE PROPERTIES: ID | Name (title) | Type | Status | Priority | Area -> Areas | Summary | Key | Writer | Owner | Serves -> Profile | Cycle -> Cadence | Due | Start Date | Parent | Children | Involves -> Atlas | Logs -> Logbook | Metric | Target | Unit | Current | Link | Access | Audience | Channel.

RULES
1. Key is a stable machine key (traj-<slug>) written once and never changed. Legacy keys (forge:..., campaigns:...) stay as they are; new rows use traj-<slug>.
2. Writer records who produced the row (human, compass, forge, campaigns, logbook). It is provenance, never an owner and never a venture - Area names the venture.
3. Owner = who executes the work. Me = the human; Agent = an agent that does the work itself (the campaigns engine publishing). An agent that only records or proposes leaves Owner = Me.
4. Serves links a top-level Goal to the Profile Value it serves. It points at Profile, not at a Trajectory placeholder.
5. Area routes the row to one life domain or venture. One Area, no more. It never changes Status.
6. Metric names the Logbook Type:Subtype that measures a Goal (money:income, interaction:connection, system:milestone). Current is the measured value in Unit; agents write Current at the weekly review.
7. Due is the date the row is due. The Today view filters on it, never on Status alone.
8. An entity that now lives in the Atlas keeps a Dropped placeholder row here so every backlink survives; its Involves relation points at the Atlas row.
9. Agents never write a Sealed row and never write identity rows."""

TYPE_OPTIONS = {
    "Goal": ("Tier 1-3: a horizon. Parent: a Goal or nothing; depth capped at 3 (Anchor > Year > Quarter). "
             "Cycle: Year or Quarter. Serves: REQUIRED on a top-level Goal. Metric, Target, Unit, Current: "
             "Goal only. Done when Current reaches Target, or every child is Done."),
    "Project": ("A committed body of work. Parent: a Goal, required. Cycle: Quarter. "
                "Done when every child is Done."),
    "Campaign": ("A time-boxed push. Parent: a Goal, required. Cycle: Quarter. Audience and Channel apply. "
                 "Done when the window ends."),
    "Task": ("One unit of work. Parent: a Project or a Campaign, or nothing when Area is set. Cycle: Week. "
             "Subtasks are checklists in the page body, not rows. Done when the work is done."),
    "Content": ("A piece to publish. Parent: a Campaign, or a Project for a one-off. Cycle: Week. "
                "Link required. Done when Link is set."),
}

STATUS_OPTIONS = {
    "Inbox": "Captured. Name only - not yet shaped. Every new row starts here.",
    "Backlog": "Shaped (Type, Area or Parent, Summary) but not scheduled.",
    "Active": "Committed. Carries a Cycle; your weekly plan is what makes a row Active.",
    "Paused": "Deliberately held. Put the reason in the page body.",
    "Done": "Finished.",
    "Dropped": "Abandoned or superseded. Kept for history and backlinks; never deleted.",
}
STATUS_ORDER = ["Inbox", "Backlog", "Active", "Paused", "Done", "Dropped"]

PROP_DESCRIPTIONS = {
    "Type": ("Canonical name: Type. The ladder is Goal > Project | Campaign > Task | Content. "
             "Read the option's own description to know what a row of that type may have as a parent, "
             "which Cycle it takes and which fields are required - the schema is the spec."),
    "Status": ("The commitment scale. Inbox = captured, Name only. Backlog = shaped but unscheduled. "
               "Active = committed, so it carries a Cycle. Paused = held, reason in the body. "
               "Done and Dropped are terminal. An agent writes Status=Inbox explicitly when it creates a row; "
               "the UI's default option is still Active and the API cannot change it."),
    "Priority": ("One scale: P1=Critical, P2=High, P3=Medium, P4=Low. Write P1-P3 on new rows. "
                 "Option order is merged so sorting ascending lists P1 first."),
    "Summary": ("Under 200 chars. One-line statement of outcome so agents can triage without opening the page. "
                "Replaces structured text stuffed into Description."),
    "Key": ("Canonical name: Key. Stable machine key for upserts, e.g. traj-lifeos-cold-start-execution. "
            "Written once and never changed. Legacy rows keep their old prefixes (forge:..., campaigns:...); "
            "new rows use traj-<slug>."),
    "Owner": ("Who executes the work. Me = the human; Agent = an agent that does the work itself "
              "(the campaigns engine publishing). An agent that only captures or proposes the work leaves "
              "Owner = Me. Which system wrote the row is Writer, not Owner."),
    "Serves": ("The Profile Value this row serves. REQUIRED on a top-level Goal and inherited by everything "
               "below it: walk Parent to the root Goal and read the Value there. Points at the Profile "
               "database, never at a Trajectory placeholder."),
    "Cycle": ("The period this row is committed in. Goal = Year or Quarter; Project and Campaign = Quarter; "
              "Task and Content = Week. A row with Status=Active always carries one."),
    "Parent": ("The row above this one, inside Trajectory. Legal parents by Type: Goal <- a Goal; "
               "Project <- a Goal; Campaign <- a Goal; Task <- a Project or Campaign (or nothing when Area is set); "
               "Content <- a Campaign or a Project. Parent and Children are one relation under two names."),
    "Children": ("The inverse of Parent - one relation, two names. Never write one side directly; "
                 "write Parent on the child."),
    "Area": ("The life domain or venture this row belongs to (Areas). One Area, no more. "
             "Area routes the row; it never changes Status."),
    "Involves": ("The people, organisations, communities or places (Atlas) this row involves. "
                 "Required when a row names a person or an organisation."),
    "Due": ("The date the row is due. The Today view filters on this, never on Status alone."),
    "Start Date": ("When the work begins. Optional; a Due date without a start is still valid."),
    "Access": ("Agent visibility. Shared (or empty) = agents may load. Private = only the owning agent. "
               "Sealed = agents must NEVER load or quote this row."),
    "Target": ("Goal only. The value the goal aims at, in Unit. Unit is required once Target is set."),
    "Unit": ("Goal only. The unit of Target and Current, e.g. INR, count."),
    "Current": ("Goal only. The measured value in Unit, written at the weekly review. "
                "Read it; never guess it."),
    "Audience": ("Campaign and Content only: the audience the piece is for."),
    "Channel": ("Campaign and Content only: the distribution channel, e.g. LinkedIn, YouTube, Email."),
    "Link": ("Content only: where the finished piece lives. A Content row is Done when this is set."),
}

LOGBOOK_DESCRIPTIONS = {
    "Subtype": ("The specific kind of event within Type, lowercase: sleep, symptom, meal, income, expense, "
                "call, workout, milestone. One event = one row; never batch many events into one page. "
                "This is the second half of a Goal's Metric (Type:Subtype), so a measurable goal needs "
                "events that name their subtype."),
    "Project": ("Superseded: the evidence a Logbook row gives a Trajectory row now travels over the dual "
                "Logs relation (Trajectory.Logs <-> Logbook.Logs). This one-way column is retired after the "
                "migration; do not write to it."),
}


def main():
    log("=== STEP 1 — text and defaults only ===")

    log("\n-- 1. relation names that read backwards --")
    rename(DS["Trajectory"], "Distilled From", "Driven By")
    rename(DS["Profile"], "Related to Synthesis (Condenses Into)", "Distilled From")

    log("\n-- 2. Trajectory property descriptions --")
    for name, desc in PROP_DESCRIPTIONS.items():
        ok = set_desc(DS["Trajectory"], name, desc)
        log(f"  [{'ok' if ok else 'FAIL'}] {name}")

    log("\n-- 3. Type option descriptions (the legal-parent matrix) --")
    set_option_descriptions(DS["Trajectory"], "Type", TYPE_OPTIONS)

    log("\n-- 4. Status option descriptions and scale order --")
    set_option_descriptions(DS["Trajectory"], "Status", STATUS_OPTIONS, order=STATUS_ORDER)

    log("\n-- 5. Area is limited to one --")
    set_desc(DS["Trajectory"], "Area",
              PROP_DESCRIPTIONS["Area"],
              extra={"relation": {"database_id": DB["Areas"],
                                  "data_source_id": DS["Areas"],
                                  "limit": 1,
                                  "type": "dual_property",
                                  "dual_property": {"synced_property_name": "Work",
                                                    "synced_property_id": "Cq%5CP"}}})

    log("\n-- 6. the Trajectory contract --")
    ok, n = set_db_description(DB["Trajectory"], TRAJECTORY_DESC)
    log(f"  [db description] written={ok} chars={n}")

    log("\n-- 7. Logbook descriptions the measurement spine depends on --")
    for name, desc in LOGBOOK_DESCRIPTIONS.items():
        ok = set_desc(DS["Logbook"], name, desc)
        log(f"  [{'ok' if ok else 'FAIL'}] Logbook.{name}")

    log("\n-- 8. the two empty Skills reference pages --")
    for page_id, rel in (("411c18ce-5aab-8154-bcef-e9707f2773a5", "references/architecture.md"),
                         ("411c18ce-5aab-81d1-9e63-f5c27e18305f", "references/protocols.md")):
        path = os.path.join(SKILL_PKG, rel)
        md = open(path, encoding="utf-8").read()
        try:
            write_body(page_id, md, replace=True)
            log(f"  [body] {rel} -> {len(md)} chars")
        except Exception as exc:  # noqa: BLE001
            log(f"  [FAIL] {rel}: {str(exc)[:200]}")

    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                           "_kernel", "step1_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(REPORT) + "\n")
    log("\n=== STEP 1 DONE ===")


if __name__ == "__main__":
    main()
