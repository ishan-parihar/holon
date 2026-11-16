"""Represent the local `life-os-notion` bundle as rows in the Skills database.

The database's canonical description (written by the workspace owner on
2026-11-07) defines a skill bundle: a tree of Parent/Children rows whose
`Path` records where each piece sits inside the bundle, so a bundle can be
exported as a folder and imported back.

The bundle on disk is ~/.agents/skills/life-os-notion:
    SKILL.md                     the skill body
    references/architecture.md   the data model
    references/api-traps.md      the API behaviours that lose data
    references/protocols.md      how to use and author skills
    scripts/lifeos_client.py     the paced client
    scripts/verify_lifeos.py     the read-only health check
    evals/<case>.md              the test cases

So: one Skill row for the root, a Reference row per reference file, a Script
row per script, an Eval row per test case - all children of the root. Nothing
of the owner's is touched except the one Parent link their own body names.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import Checkpoint, get, patch, plain_text, post  # noqa: E402
from notion_client import query_data_source  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
STATE = os.path.join(ROOT, "_kernel", "skills_db_state.json")
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "v2_skills_bundle.json")
SKILL_DIR = os.path.expanduser("~/.agents/skills/life-os-notion")

ROOT_SKILL = {
    "name": "Work with the Life-OS workspace",
    "type": "Skill",
    "key": "life-os-notion",
    "summary": ("Read, write, audit and migrate the Life-OS Notion workspace - eight "
                "databases, their shared dialect, the protocols, and the API traps "
                "that silently lose data."),
    "when": ("Any task that touches the Life-OS workspace or its databases, the "
             "Life-OS Home page, the Agent Spec page, or a Life-OS row. Log an "
             "event, capture an intention, file a note, maintain an entity, run a "
             "review, retire a row, or change a property, option or relation."),
    "trigger": "Request",
    "operates_on": ["Workspace"],
    "path": "SKILL.md",
    "owner": "Agent",
}

CHILDREN = [
    {"name": "The Life-OS data model", "type": "Reference",
     "key": "life-os-notion.architecture",
     "summary": "The eight databases, the dialect, the type ladders, the relations and "
                "the polling queues.",
     "when": "Before working with any Life-OS row: which database it belongs in, what "
             "the fields mean, and where the relations point.",
     "operates_on": ["Workspace"], "path": "references/architecture.md",
     "owner": "Agent"},
    {"name": "Notion API traps", "type": "Reference",
     "key": "life-os-notion.api-traps",
     "summary": "Every Notion API behaviour that has silently lost or hidden data in "
                "this workspace, with the safe alternative to each.",
     "when": "Before any API call that renames, moves, re-targets or drops a property, "
             "option, relation, view or database.",
     "operates_on": ["Workspace"], "path": "references/api-traps.md",
     "owner": "Agent"},
    {"name": "Protocols, and how to author them", "type": "Reference",
     "key": "life-os-notion.protocols",
     "summary": "How to use a skill row, and how to write one that earns its place.",
     "when": "When following a protocol, or when the same multi-step work has been "
             "done twice and needs a row of its own.",
     "operates_on": ["Skills"], "path": "references/protocols.md", "owner": "Agent"},
    {"name": "The Life-OS client", "type": "Script",
     "key": "life-os-notion.client",
     "summary": "A paced Notion client that carries the two operations whose naive "
                "form loses data: rename_option and repoint_relation.",
     "when": "Whenever an agent reads or writes the Life-OS workspace through the API.",
     "operates_on": ["Workspace"], "path": "scripts/lifeos_client.py", "owner": "Agent"},
    {"name": "The Life-OS health check", "type": "Script",
     "key": "life-os-notion.verify",
     "summary": "A read-only check of the workspace's invariants - the databases, the "
                "ladders, the retired values, the horizons, the queue, the archived "
                "tier.",
     "when": "After any schema change, and before reporting a task against the "
             "workspace as done.",
     "operates_on": ["Workspace"], "path": "scripts/verify_lifeos.py", "owner": "Agent"},
]

EVALS = [
    {"name": "Log a workout", "type": "Eval", "key": "life-os-notion.eval.log-a-workout",
     "summary": "A strength session has to land in Logbook with its type, access, "
                "measurement, key and summary - and its prose in the page body.",
     "when": "Testing whether an agent knows where an event lives and how it is filed.",
     "operates_on": ["Logbook"], "path": "evals/log-a-workout.md", "owner": "Agent"},
    {"name": "Rename an option", "type": "Eval",
     "key": "life-os-notion.eval.rename-an-option",
     "summary": "Renaming a select option has a safe order and a trap; the answer must "
                "name both.",
     "when": "Testing whether an agent knows that an in-place option rename clears the "
             "rows that hold it.",
     "operates_on": ["Atlas"], "path": "evals/rename-an-option.md", "owner": "Agent"},
    {"name": "A note and an idea", "type": "Eval",
     "key": "life-os-notion.eval.note-and-idea",
     "summary": "An article and the idea it produced go to different databases, and an "
                "existing protocol covers both.",
     "when": "Testing whether an agent places a thought and an intention correctly, and "
             "finds the protocol instead of winging it.",
     "operates_on": ["Synthesis", "Trajectory"], "path": "evals/note-and-idea.md",
     "owner": "Agent"},
]


def prop_value(page, name):
    prop = (page.get("properties") or {}).get(name)
    if not prop:
        return None
    kind = prop.get("type")
    if kind == "select":
        sel = prop.get("select")
        return sel.get("name") if sel else None
    if kind == "status":
        st = prop.get("status")
        return st.get("name") if st else None
    if kind == "rich_text":
        return plain_text(prop.get("rich_text", []))
    if kind == "multi_select":
        return [o.get("name") for o in prop.get("multi_select", [])]
    if kind == "relation":
        return [r.get("id") for r in prop.get("relation", [])]
    return None


def make_row(ds_id, spec, parent_id=None):
    props = {
        "Name": {"title": [{"type": "text", "text": {"content": spec["name"]}}]},
        "Type": {"select": {"name": spec["type"]}},
        "Key": {"rich_text": [{"type": "text", "text": {"content": spec["key"]}}]},
        "Summary": {"rich_text": [{"type": "text",
                                   "text": {"content": spec["summary"][:200]}}]},
        "When to use": {"rich_text": [{"type": "text",
                                       "text": {"content": spec["when"][:2000]}}]},
        "Status": {"status": {"name": "Active"}},
        "Access": {"select": {"name": "Shared"}},
        "Owner": {"select": {"name": spec.get("owner", "Agent")}},
        "Operates On": {"multi_select": [{"name": n} for n in spec.get("operates_on", [])]},
        "Path": {"rich_text": [{"type": "text", "text": {"content": spec["path"]}}]},
    }
    if spec.get("trigger"):
        props["Trigger"] = {"select": {"name": spec["trigger"]}}
    if parent_id:
        props["Parent"] = {"relation": [{"id": parent_id}]}
    return post("/v1/pages", {"parent": {"type": "data_source_id", "data_source_id": ds_id},
                               "properties": props})


def main():
    state = json.load(open(STATE, encoding="utf-8"))
    ds_id = state["ds_id"]
    ckpt = Checkpoint(CKPT)

    existing = {}
    for page in query_data_source(ds_id):
        key = prop_value(page, "Key")
        if key:
            existing[key] = page["id"]

    # 1. the root skill row
    root_id = existing.get(ROOT_SKILL["key"])
    if not root_id:
        resp = make_row(ds_id, ROOT_SKILL)
        root_id = resp["id"]
        ckpt.mark("root")
        print(f"  root skill row: {ROOT_SKILL['name']} -> {root_id}")
    else:
        print(f"  root skill row exists: {root_id}")
    body = open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8").read()
    patch(f"/v1/pages/{root_id}/markdown",
          {"type": "replace_content", "replace_content": {"new_str": body},
           "markdown_version": "v2"})

    # 2. the children
    for spec in CHILDREN + EVALS:
        pid = existing.get(spec["key"])
        if not pid:
            resp = make_row(ds_id, spec, parent_id=root_id)
            pid = resp["id"]
            ckpt.mark(spec["key"])
            print(f"  {spec['type']:9} {spec['name']:38} -> {pid}")
        else:
            print(f"  {spec['type']:9} {spec['name']:38} exists")

    # 3. the owner's own row names its parent in its body - set the relation
    traps = existing.get("schema-change.api-traps")
    parent = existing.get("schema-change")
    if traps and parent:
        page = next(p for p in query_data_source(ds_id) if p["id"] == traps)
        if not prop_value(page, "Parent"):
            patch(f"/v1/pages/{traps}", {"properties": {
                "Parent": {"relation": [{"id": parent}]}}})
            print(f"  set Parent on 'Notion API traps' -> 'Change a schema safely'")
    ckpt.flush()
    print(f"\nSkills rows now: {sum(1 for _ in query_data_source(ds_id))}")


if __name__ == "__main__":
    main()
