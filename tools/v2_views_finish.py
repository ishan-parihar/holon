"""Finish the view work: rename the views whose names point at retired options,
dedupe the filters the earlier rewrite left duplicated, and add the two views
the operating contract names.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get  # noqa: E402

DS = {
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Areas": "822de34f-9d0f-417d-a1f6-91970e27251c",
}


def call(path, method="GET", body=None):
    req = urllib.request.Request(
        f"https://api.notion.com{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {os.environ['NOTION_API_TOKEN']}",
                 "Notion-Version": "2026-03-11",
                 "Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return {"__err": exc.read().decode()[:250], "status": exc.code}


def all_views(label):
    ids, cursor = [], None
    while True:
        path = f"/v1/views?data_source_id={DS[label]}&page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        resp = call(path)
        ids += [v["id"] for v in resp.get("results", [])]
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return ids


def prop_id(label, name):
    schema = get(f"/v1/data_sources/{DS[label]}").get("properties", {})
    return schema.get(name, {}).get("id", name)


def main():
    # 1. Profile's views are named after options that no longer exist
    profile_renames = {
        "Metrics": ("Patterns", "Pattern"),
        "Assets": ("Values", "Value"),
        "Capacitys": ("Principles", "Principle"),
        # already renamed by an earlier pass, but still filtering a retired option
        "Patterns": ("Patterns", "Pattern"),
    }
    type_id = prop_id("Profile", "Type")
    for vid in all_views("Profile"):
        view = call(f"/v1/views/{vid}")
        name = view.get("name")
        if name not in profile_renames:
            continue
        new_name, option = profile_renames[name]
        body = {"name": new_name,
                "filter": {"property": type_id, "multi_select": {"contains": option}}}
        resp = call(f"/v1/views/{vid}", "PATCH", body)
        print(f"  Profile {name!r} -> {new_name!r}: {json.dumps(resp.get('filter'))}")

    # 2. Trajectory: the duplicate clauses the rewrite left behind
    for vid in all_views("Trajectory"):
        view = call(f"/v1/views/{vid}")
        name = view.get("name")
        f = view.get("filter")
        if not f:
            continue
        if name == "Active by Area":
            body = {"filter": {"and": [
                {"property": prop_id("Trajectory", "Status"), "status": {"equals": "Active"}},
                {"or": [
                    {"property": prop_id("Trajectory", "Type"), "select": {"equals": "Goal"}},
                    {"property": prop_id("Trajectory", "Type"), "select": {"equals": "Project"}},
                    {"property": prop_id("Trajectory", "Type"), "select": {"equals": "Campaign"}},
                    {"property": prop_id("Trajectory", "Type"), "select": {"equals": "Task"}},
                ]}]}}
            resp = call(f"/v1/views/{vid}", "PATCH", body)
            print(f"  Trajectory 'Active by Area' -> {json.dumps(resp.get('filter'))[:160]}")
        elif name == "Vision":
            # every clause now says Type = Goal: the identity rows this view
            # was for live in Profile now.
            resp = call(f"/v1/views/{vid}", "PATCH", {
                "name": "Identity (see Profile)",
                "filter": {"property": prop_id("Trajectory", "Type"),
                           "select": {"equals": "Goal"}}})
            print(f"  Trajectory 'Vision' -> 'Identity (see Profile)': "
                  f"{json.dumps(resp.get('filter'))}")

    # 3. the two views the operating contract names
    area_id = prop_id("Logbook", "Area")
    access_id = prop_id("Logbook", "Access")
    made = call("/v1/views", "POST", {
        "database_id": "0baacff9-75c7-43b0-9449-efd5011c0afc",
        "data_source_id": DS["Logbook"],
        "name": "Needs enrichment",
        "type": "table",
        "filter": {"and": [
            {"property": area_id, "relation": {"is_empty": True}},
            {"property": access_id, "select": {"does_not_equal": "Sealed"}},
        ]}})
    if "__err" in made:
        print(f"  Logbook 'Needs enrichment': not created ({made['__err'][:160]})")
    else:
        print(f"  Logbook 'Needs enrichment' created: {made.get('id')}")

    recon = prop_id("Atlas", "Reconnect By")
    status_id = prop_id("Atlas", "Status")
    made = call("/v1/views", "POST", {
        "database_id": "a624f4d9-7071-4366-9021-6f3f0cd50e04",
        "data_source_id": DS["Atlas"],
        "name": "Reconnect By due",
        "type": "table",
        "filter": {"and": [
            {"property": recon, "date": {"is_not_empty": True}},
            {"property": recon, "date": {"on_or_before": "one_week_from_now"}},
            {"property": status_id, "select": {"equals": "Active"}},
        ]}})
    if "__err" in made:
        print(f"  Atlas 'Reconnect By due': not created ({made['__err'][:160]})")
    else:
        print(f"  Atlas 'Reconnect By due' created: {made.get('id')}")


if __name__ == "__main__":
    main()
