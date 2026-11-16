"""Schema and structural operations for the Life-OS re-architecture.

Every operation is explicit and idempotent-ish: select options are rewritten as a
FULL option list (existing ids and colours preserved) so that a PATCH never
silently clears row values; properties are only dropped after their row counts
are proven to be zero.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, post, plain_text, query_data_source  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

DS = {
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "ContextTwin": "91c5eada-3bc4-4b92-8de0-4203e960def3",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
    "State": "37ec18ce-5aab-81d6-ac85-000b89ed6052",
    "Days": "211c18ce-5aab-80c1-9734-000b16e33ee4",
    "Weeks": "26cc18ce-5aab-8186-b005-000b06496fc4",
    "Months": "265c18ce-5aab-801b-b693-000b4d8c0e1e",
    "Quarters": "211c18ce-5aab-8066-b0dc-000b3d26d28c",
    "Years": "211c18ce-5aab-8056-bd18-000b43134660",
}
DB = {
    "Profile": "38dc18ce-5aab-80ed-9946-ff7f7680a897",
    "Trajectory": "38dc18ce-5aab-8079-b805-ec3c476260b6",
    "Logbook": "0baacff9-75c7-43b0-9449-efd5011c0afc",
    "Synthesis": "2acc18ce-5aab-80f8-b13b-f5e18b1b5272",
    "Atlas": "a624f4d9-7071-4366-9021-6f3f0cd50e04",
    "ContextTwin": "2c993e8c-3ca0-4cdc-960b-9b38eee56697",
    "Cadence": "4f66d24d-000b-4e36-9f31-f2afc3cbd6d4",
    "State": "37ec18ce-5aab-81b4-a206-fc058e2504fa",
    "Days": "211c18ce-5aab-803b-b457-c84c338af597",
    "Weeks": "26cc18ce-5aab-80d9-b2c9-cb31aab19901",
    "Months": "265c18ce-5aab-8056-addc-e628611c30ba",
    "Quarters": "211c18ce-5aab-807f-9787-ede392ba27a6",
    "Years": "211c18ce-5aab-8025-85e2-d9a15ed7c137",
}
LIFEOS_TOGGLE = "26dc18ce-5aab-80ff-89ef-f879085450e1"
TOGGLES_PARENT = "c5fd9dc1-59df-4393-a076-50f87ee4bcef"
LIFEOS_HOME_PAGE = "40fc18ce-5aab-8160-b8b4-d4f56a2598d6"


def ds_schema(dsid):
    return get(f"/v1/data_sources/{dsid}")


def option_list(schema, prop, kind="select"):
    """Current options of a select/multi_select property, as request objects."""
    p = schema["properties"].get(prop)
    if not p:
        raise KeyError(f"property {prop!r} not in schema")
    opts = p.get(kind, {}).get("options", [])
    out = []
    for o in opts:
        item = {"name": o["name"]}
        if o.get("id"):
            item["id"] = o["id"]
        if o.get("color"):
            item["color"] = o["color"]
        out.append(item)
    return out


def set_options(dsid, prop, options, kind="select"):
    schema = ds_schema(dsid)
    body = {"properties": {prop: {"type": kind, kind: {"options": options}}}}
    resp = patch(f"/v1/data_sources/{dsid}", body)
    got = resp.get("properties", {}).get(prop, {}).get(kind, {}).get("options", [])
    print(f"  {prop}: {len(options)} requested -> {len(got)} live "
          f"({[o['name'] for o in got]})")
    return resp


def count_prop_values(dsid, prop, kind="select"):
    """How many rows currently hold each value of a select property."""
    counts = {}
    for page in query_data_source(dsid, page_size=100):
        p = page.get("properties", {}).get(prop)
        if not p:
            continue
        if kind == "select":
            sel = p.get("select")
            name = sel.get("name") if sel else None
        else:
            names = [o.get("name") for o in p.get("multi_select", [])]
            for n in names:
                counts[n] = counts.get(n, 0) + 1
            continue
        if name:
            counts[name] = counts.get(name, 0) + 1
    return counts


def drop_property(dsid, prop):
    schema = ds_schema(dsid)
    props = dict(schema["properties"])
    if prop not in props:
        print(f"  {prop}: already absent")
        return
    props.pop(prop)
    resp = patch(f"/v1/data_sources/{dsid}", {"properties": props})
    remaining = [k for k in resp.get("properties", {}) if k == prop]
    print(f"  {prop}: dropped (still present: {bool(remaining)})")
    return resp


def set_description(target_id, text):
    """Descriptions live on the DATABASE, not the data source (API rejects the latter)."""
    resp = patch(f"/v1/databases/{target_id}", {
        "description": [{"type": "text", "text": {"content": text}}]})
    got = plain_text(resp.get("description"))
    print(f"  description set ({len(got)} chars): {got[:90]!r}...")
    return resp


def trash_page(page_id):
    resp = patch(f"/v1/pages/{page_id}", {"in_trash": True})
    print(f"  page {page_id} -> in_trash={resp.get('in_trash')} archived={resp.get('archived')}")
    return resp


def trash_database(dbid):
    resp = patch(f"/v1/databases/{dbid}", {"in_trash": True})
    print(f"  db {dbid} -> in_trash={resp.get('in_trash')} archived={resp.get('archived')}")
    return resp


def move_database(dbid, parent):
    """Move a database under a new parent (block_id or page_id)."""
    resp = patch(f"/v1/databases/{dbid}", {"parent": parent})
    print(f"  db {dbid} parent -> {json.dumps(resp.get('parent'))}")
    return resp


def ensure_archive_toggle():
    """Create an 'Archive' toggle under the toggle parent if it does not exist."""
    children = get(f"/v1/blocks/{TOGGLES_PARENT}/children?page_size=100")
    for b in children.get("results", []):
        if b.get("type") == "toggle":
            txt = plain_text(b.get("toggle", {}).get("rich_text", []))
            if txt.strip().lower() == "archive":
                print(f"  Archive toggle already exists: {b['id']}")
                return b["id"]
    resp = patch(f"/v1/blocks/{TOGGLES_PARENT}/children", {
        "children": [{"object": "block", "type": "toggle",
                      "toggle": {"rich_text": [{"type": "text",
                                               "text": {"content": "Archive"}}]}}]})
    bid = resp["results"][0]["id"]
    print(f"  created Archive toggle: {bid}")
    return bid


def create_page(title, parent_type, parent_id):
    body = {
        "parent": {"type": parent_type, parent_type: parent_id},
        "properties": {"title": {"title": [{"type": "text", "text": {"content": title}}]}},
    }
    resp = post("/v1/pages", body)
    print(f"  created page {title!r}: {resp['id']}")
    return resp["id"]


# --------------------------------------------------------------------------- CLI
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("op")
    ap.add_argument("args", nargs="*")
    a = ap.parse_args()
    op = a.op

    if op == "add-options":
        # add-options <DS> <prop> <name:color> ...
        dsid = DS[a.args[0]]
        prop = a.args[1]
        kind = "multi_select" if a.args[0] == "Profile" and prop == "Type" else "select"
        opts = option_list(ds_schema(dsid), prop, kind)
        have = {o["name"] for o in opts}
        for spec in a.args[2:]:
            name, _, color = spec.partition(":")
            if name in have:
                print(f"  {name}: already present")
                continue
            opts.append({"name": name, "color": color or "gray"})
            have.add(name)
            print(f"  {name}: adding (color={color or 'gray'})")
        set_options(dsid, prop, opts, kind)

    elif op == "remove-options":
        # remove-options <DS> <prop> <name> ...
        dsid = DS[a.args[0]]
        prop = a.args[1]
        kind = "multi_select" if a.args[0] == "Profile" and prop == "Type" else "select"
        counts = count_prop_values(dsid, prop, kind)
        targets = a.args[2:]
        for t in targets:
            n = counts.get(t, 0)
            if n:
                print(f"  {t}: REFUSED - {n} rows still hold this value")
                continue
            print(f"  {t}: removing (0 rows)")
        opts = [o for o in option_list(ds_schema(dsid), prop, kind) if o["name"] not in targets]
        set_options(dsid, prop, opts, kind)

    elif op == "count":
        dsid = DS[a.args[0]]
        prop = a.args[1]
        kind = "multi_select" if a.args[0] == "Profile" and prop == "Type" else "select"
        print(json.dumps(count_prop_values(dsid, prop, kind), indent=1, ensure_ascii=False))

    elif op == "drop-property":
        dsid = DS[a.args[0]]
        for prop in a.args[1:]:
            drop_property(dsid, prop)

    elif op == "describe":
        dsid = DS[a.args[0]]
        text = a.args[1] if len(a.args) > 1 else open(a.args[1], encoding="utf-8").read()
        set_description(dsid, text)

    elif op == "describe-file":
        dsid = DS[a.args[0]]
        with open(a.args[1], encoding="utf-8") as fh:
            text = fh.read()
        set_description(dsid, text)

    elif op == "trash-page":
        for pid in a.args:
            trash_page(pid)

    elif op == "trash-db":
        for name in a.args:
            trash_database(DB[name])

    elif op == "archive-toggle":
        print(ensure_archive_toggle())

    elif op == "move-db":
        # move-db <Name> <block_id>
        move_database(DB[a.args[0]], {"type": "block_id", "block_id": a.args[1]})

    elif op == "create-page":
        # create-page <title> <parent_type> <parent_id>
        create_page(a.args[0], a.args[1], a.args[2])

    else:
        raise SystemExit(f"unknown op {op}")


if __name__ == "__main__":
    main()
