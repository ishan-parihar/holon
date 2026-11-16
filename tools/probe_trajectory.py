"""Probe the live Trajectory terrain (read-only).

One bash invocation fetches:
  * bot identity + reachability of every Life-OS database
  * the full Trajectory schema with property descriptions, select-option
    descriptions, relation targets and default values
  * the sibling schemas that the plan's relations touch (Profile, Logbook,
    Synthesis, Cadence, Areas, Atlas)
  * a full cached copy of every Trajectory row (all properties)

Nothing here writes to Notion. The cache lands in _kernel/ so every later
count is computed offline from one snapshot instead of re-querying.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, plain_text, query_data_source  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUTDIR = os.path.join(ROOT, "_kernel")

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


def reachability():
    out = {}
    me = get("/v1/users/me")
    out["bot"] = {"name": me.get("name"), "type": me.get("bot", {}).get("owner"),
                  "workspace": bool(me.get("bot", {}).get("workspace_name"))}
    for lab in DB:
        try:
            db = get(f"/v1/databases/{DB[lab]}")
            out[lab] = {"ok": True, "title": plain_text(db.get("title")),
                        "desc_len": len(plain_text(db.get("description"))),
                        "parent": db.get("parent"),
                        "data_sources": [d.get("id") for d in db.get("data_sources", [])]}
        except Exception as exc:  # noqa: BLE001
            out[lab] = {"ok": False, "error": str(exc)[:200]}
    return out


def schema(ds_id):
    ds = get(f"/v1/data_sources/{ds_id}")
    props = {}
    for name, prop in ds.get("properties", {}).items():
        kind = prop.get("type")
        entry = {"id": prop.get("id"), "type": kind,
                 "description": plain_text(prop.get("description"))}
        if kind == "select":
            entry["options"] = [{"name": o.get("name"), "id": o.get("id"),
                                 "color": o.get("color"),
                                 "description": plain_text(o.get("description"))}
                                for o in prop.get("select", {}).get("options", [])]
            entry["default"] = (prop.get("select", {}).get("default") or {}).get("name")
        elif kind == "status":
            entry["options"] = [{"name": o.get("name"), "id": o.get("id"),
                                 "color": o.get("color"),
                                 "description": plain_text(o.get("description"))}
                                for o in prop.get("status", {}).get("options", [])]
            entry["default"] = (prop.get("status", {}).get("default") or {}).get("name")
        elif kind == "multi_select":
            entry["options"] = [{"name": o.get("name"), "id": o.get("id"),
                                 "color": o.get("color"),
                                 "description": plain_text(o.get("description"))}
                                for o in prop.get("multi_select", {}).get("options", [])]
        elif kind == "relation":
            rel = prop.get("relation", {})
            entry["target_ds"] = rel.get("data_source_id")
            entry["target_db"] = rel.get("database_id")
            entry["dual"] = bool(rel.get("dual_property"))
            entry["synced_name"] = rel.get("synced_property_name")
            entry["empty_on_deleted"] = rel.get("empty_on_deleted")
        elif kind == "date":
            entry["date"] = prop.get("date")
        elif kind == "number":
            entry["number"] = prop.get("number")
        elif kind == "formula":
            entry["formula"] = prop.get("formula")
        elif kind == "rollup":
            entry["rollup"] = prop.get("rollup")
        props[name] = entry
    return {"id": ds.get("id"), "title": plain_text(ds.get("title")),
            "description": plain_text(ds.get("description")),
            "properties": props}


def rows(ds_id):
    out = []
    for page in query_data_source(ds_id, page_size=100):
        out.append(page)
    return out


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    reach = reachability()
    with open(os.path.join(OUTDIR, "reach.json"), "w", encoding="utf-8") as fh:
        json.dump(reach, fh, indent=1)
    print("REACH:", json.dumps(reach, indent=1))

    schemas = {}
    for lab in DS:
        try:
            schemas[lab] = schema(DS[lab])
            print(f"schema {lab}: {len(schemas[lab]['properties'])} props")
        except Exception as exc:  # noqa: BLE001
            print(f"schema {lab}: ERROR {exc}")
    with open(os.path.join(OUTDIR, "schemas_live.json"), "w", encoding="utf-8") as fh:
        json.dump(schemas, fh, indent=1)

    cache = {}
    for lab in ("Trajectory", "Profile", "Logbook", "Synthesis", "Cadence", "Areas", "Atlas"):
        try:
            cache[lab] = rows(DS[lab])
            print(f"rows {lab}: {len(cache[lab])}")
        except Exception as exc:  # noqa: BLE001
            print(f"rows {lab}: ERROR {exc}")
    with open(os.path.join(OUTDIR, "rows_cache.json"), "w", encoding="utf-8") as fh:
        json.dump(cache, fh)
    print("done")


if __name__ == "__main__":
    main()
