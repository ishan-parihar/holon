"""The remaining v2 moves that are small and approved.

1. The 11 roadmap goals whose Cadence Year row was created but never linked:
   the two phases used the same checkpoint key, so the second phase skipped
   rows the first phase had already marked.
2. Synthesis.Priority, whose 45 values the Chair approved discarding.
3. The Atlas "Financial-Accounts" view, which filters on a Type option that no
   longer exists, so it can never show a row.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import Checkpoint, get, patch, plain_text, query_data_source  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "v2_phase_b.json")
TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
CAD_DS = "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9"
SYN_DS = "2acc18ce-5aab-80e8-984d-000b92fd6b9c"
ATLAS_DS = "581a7a3f-9068-4c8d-bd80-fce24ca83e21"


def view_call(path, method="GET", body=None):
    req = urllib.request.Request(
        f"https://api.notion.com{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {os.environ['NOTION_API_TOKEN']}",
                 "Notion-Version": "2026-03-11",
                 "Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def link_year_horizons():
    years = {}
    for page in query_data_source(CAD_DS, page_size=100):
        props = page.get("properties", {})
        ctype = (props.get("Type") or {}).get("select")
        if ctype and ctype["name"] == "Year":
            years[plain_text((props.get("Name") or {}).get("title", []))] = page["id"]
    print(f"cadence year rows: {sorted(years)}")

    unresolved = json.load(open(os.path.join(ROOT, "_kernel", "goals_without_horizon.json"),
                                encoding="utf-8"))
    ckpt = Checkpoint(CKPT)
    done = 0
    for gid, title, note in unresolved:
        m = re.match(r"^Years?\s+(\d+)(?:\s*[-–]\s*(\d+))?", title)
        if not m or m.group(2):
            continue
        year = 2025 + int(m.group(1))
        target = years.get(str(year))
        if not target:
            print(f"  {title[:50]!r}: no cadence year {year}")
            continue
        if ckpt.skip(f"horizon:{gid}"):
            continue
        patch(f"/v1/pages/{gid}", {"properties": {
            "Type": {"select": {"name": "Goal"}},
            "Cycle": {"relation": [{"id": target}]}}})
        ckpt.mark(f"horizon:{gid}")
        done += 1
        print(f"  {title[:58]} -> cycle {year}")
    ckpt.flush()
    print(f"  horizons linked: {done}")

    with_cycle = 0
    goals = 0
    for page in query_data_source(TRAJ_DS, page_size=100):
        props = page.get("properties", {})
        t = (props.get("Type") or {}).get("select")
        if t and t["name"] == "Goal":
            goals += 1
            if (props.get("Cycle") or {}).get("relation"):
                with_cycle += 1
    print(f"  goals {goals}, with a horizon {with_cycle}")


def drop_synthesis_priority():
    schema = get(f"/v1/data_sources/{SYN_DS}")["properties"]
    if "Priority" not in schema:
        print("  Synthesis.Priority: already absent")
        return
    held = 0
    for page in query_data_source(SYN_DS, page_size=100):
        v = page.get("properties", {}).get("Priority") or {}
        if v.get("select"):
            held += 1
    resp = patch(f"/v1/data_sources/{SYN_DS}", {"properties": {"Priority": None}})
    still = "Priority" in resp.get("properties", {})
    print(f"  Synthesis.Priority: {held} values discarded; dropped={not still}")


def fix_atlas_view():
    ids, cursor = [], None
    while True:
        path = f"/v1/views?data_source_id={ATLAS_DS}&page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        resp = view_call(path)
        ids += [v["id"] for v in resp.get("results", [])]
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    schema = get(f"/v1/data_sources/{ATLAS_DS}")["properties"]
    type_id = schema["Type"]["id"]
    for vid in ids:
        view = view_call(f"/v1/views/{vid}")
        name = view.get("name")
        f = json.dumps(view.get("filter"))
        if "Financial" not in f and "Account" not in f:
            continue
        print(f"  Atlas view {name!r} filter {f}")
        resp = view_call(f"/v1/views/{vid}", "PATCH", {
            "name": "Organizations",
            "filter": {"property": type_id, "select": {"equals": "Organization"}}})
        print(f"    -> {resp.get('name')!r} {json.dumps(resp.get('filter'))}")
    print("  atlas views now:", [view_call(f"/v1/views/{v}").get("name") for v in ids])


def main():
    print("1. roadmap horizons")
    link_year_horizons()
    print("\n2. Synthesis.Priority")
    drop_synthesis_priority()
    print("\n3. the stale Atlas view")
    fix_atlas_view()


if __name__ == "__main__":
    main()
