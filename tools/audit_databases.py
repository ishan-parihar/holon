"""Ground-truth audit of every Life-OS database in the workspace.

v2's re-architecture document proposes creating "the 7th database" (Areas). That
count was taken before the v1 work retired the legacy State/Days/Weeks/... tier,
so it must be checked against the live workspace rather than assumed. This prints
the real inventory: every database the integration can see, whether it is live or
archived, where it is mounted, how many rows it holds and what its properties are.

The database list comes from the workspace's own page tree (the DATABASES toggle
and the LifeOS Home page), not from a hard-coded constant, so an addition or a
rename shows up here.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, plain_text, query_data_source  # noqa: E402

DATABASES_TOGGLE = "c5fd9dc1-59df-4393-a076-50f87ee4bcef"
LIFEOS_HOME = "40fc18ce-5aab-8160-b8b4-d4f56a2598d6"
ARCHIVE_PAGE = "410c18ce-5aab-8193-b58a-ee7d74409281"


def child_databases(block_id):
    """Every database mounted under a block/page, at any depth."""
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
            elif b.get("has_children") and b.get("type") in ("toggle", "column_list",
                                                             "column", "synced_block",
                                                             "callout", "bulleted_list_item"):
                out.extend(child_databases(b["id"]))
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return out


def main():
    found = []
    seen = set()
    for parent in (DATABASES_TOGGLE, LIFEOS_HOME, ARCHIVE_PAGE):
        for b in child_databases(parent):
            if b["id"] in seen:
                continue
            seen.add(b["id"])
            found.append(b)

    print(f"database blocks found under the workspace pages: {len(found)}\n")
    report = []
    for b in found:
        title = plain_text(b.get("title", [])) or plain_text(
            b.get("child_database", {}).get("title", []))
        db = get(f"/v1/databases/{b['id']}")
        archived = bool(db.get("archived") or db.get("in_trash"))
        parent = db.get("parent", {})
        ptype = parent.get("type")
        pid = parent.get(ptype, "")
        # the data source is where the properties and rows live
        dss = db.get("data_sources", []) or []
        rows = 0
        props = []
        if dss:
            ds = get(f"/v1/data_sources/{dss[0]['id']}")
            props = sorted(ds.get("properties", {}).keys())
            rows = sum(1 for _ in query_data_source(dss[0]["id"], page_size=100))
        report.append({
            "name": title,
            "database_id": b["id"],
            "archived": archived,
            "parent": {"type": ptype, "id": pid},
            "data_source": dss[0]["id"] if dss else None,
            "rows": rows,
            "property_count": len(props),
            "properties": props,
        })
        print(f"{'ARCHIVED' if archived else 'LIVE    '} {title!r:22} "
              f"rows={rows:<6} props={len(props):<3} id={b['id']}")
        print(f"          parent={ptype}:{pid}  ds={dss[0]['id'] if dss else None}")

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "..", "_kernel", "db_inventory.json")
    with open(os.path.normpath(out), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1, ensure_ascii=False)
    print(f"\n-> {os.path.normpath(out)}")


if __name__ == "__main__":
    main()
