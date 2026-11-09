"""Dump the live schema of every Life-OS relevant data source and its parent database."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, plain_text  # noqa: E402

DS = {
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Context_A": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Context_B": "91c5eada-3bc4-4b92-8de0-4203e960def3",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
    "State": "37ec18ce-5aab-81d6-ac85-000b89ed6052",
    "Days": "211c18ce-5aab-80c1-9734-000b16e33ee4",
    "Weeks": "26cc18ce-5aab-8186-b005-000b06496fc4",
    "Months": "265c18ce-5aab-801b-b693-000b4d8c0e1e",
    "Quarters": "211c18ce-5aab-8066-b0dc-000b3d26d28c",
    "Years": "211c18ce-5aab-8056-bd18-000b43134660",
    "People": "211c18ce-5aab-8083-9814-000bfd1913ad",
    "NotesManagement": "c8410fc7-e84d-4056-bd00-36cec1f99fb4",
}

out = {}
for label, dsid in DS.items():
    try:
        ds = get(f"/v1/data_sources/{dsid}")
    except Exception as exc:  # noqa: BLE001
        out[label] = {"error": str(exc)}
        continue
    parent = ds.get("parent", {})
    dbid = parent.get("database_id")
    entry = {
        "data_source_id": dsid,
        "title": plain_text(ds.get("title")),
        "description": plain_text(ds.get("description")),
        "database_id": dbid,
        "properties": {},
    }
    for pname, pschema in ds.get("properties", {}).items():
        info = {"type": pschema.get("type")}
        ptype = pschema.get("type")
        if ptype in ("select", "status"):
            info["options"] = [o.get("name") for o in pschema.get(ptype, {}).get("options", [])]
        elif ptype == "multi_select":
            info["options"] = [o.get("name") for o in pschema.get("multi_select", {}).get("options", [])]
        elif ptype == "relation":
            info["relation"] = pschema.get("relation", {})
        elif ptype in ("rich_text", "title"):
            info["rich_text"] = pschema.get(ptype, {})
        entry["properties"][pname] = info
    if dbid:
        try:
            db = get(f"/v1/databases/{dbid}")
            entry["db_title"] = plain_text(db.get("title"))
            entry["db_description"] = plain_text(db.get("description"))
            entry["db_parent"] = db.get("parent")
            entry["db_url"] = db.get("url")
            entry["db_archived"] = db.get("archived")
            entry["db_is_inline"] = db.get("is_inline")
            entry["db_title_plain"] = db.get("title")
        except Exception as exc:  # noqa: BLE001
            entry["db_error"] = str(exc)
    out[label] = entry

dest = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_kernel", "schemas.json")
dest = os.path.normpath(dest)
os.makedirs(os.path.dirname(dest), exist_ok=True)
with open(dest, "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=1, ensure_ascii=False)
print(f"wrote {dest}")
for label, e in out.items():
    if "error" in e:
        print(f"{label:18} ERROR {e['error'][:120]}")
    else:
        print(f"{label:18} ds={e['data_source_id']} db={e.get('database_id')} "
              f"title={e.get('title')!r} db_title={e.get('db_title')!r} "
              f"props={len(e['properties'])}")
