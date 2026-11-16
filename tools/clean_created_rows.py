"""Clean up the rows the buggy re-run created, and finish the migration.

A defect in the first version of the applier recorded a newly created page id as
the checkpoint's *error* field, so every re-run created another copy of the same
three rows. This keeps one complete copy of each (the one whose body actually
carries the source), gives it the Key/Summary the rest of Synthesis carries, and
trashes the rest.
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, plain_text, query_data_source, title_of  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SYNTHESIS_DS = "2acc18ce-5aab-80e8-984d-000b92fd6b9c"


def body_len(page_id):
    n = 0
    cursor = None
    while True:
        path = f"/v1/blocks/{page_id}/children?page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        resp = get(path)
        n += len(resp.get("results", []))
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return n


def slug(title):
    out = []
    for ch in title.lower():
        if ch.isalnum():
            out.append(ch)
        elif out and out[-1] != "-":
            out.append("-")
    return "".join(out).strip("-")[:50]


def main():
    rows = list(query_data_source(SYNTHESIS_DS, page_size=100))
    today = [p for p in rows if p.get("created_time", "") >= "2026-11-06"]
    groups = defaultdict(list)
    for p in today:
        groups[title_of(p)].append(p)
    print(f"rows created today: {len(today)} across {len(groups)} titles")

    for title, ps in groups.items():
        scored = []
        for p in ps:
            n = body_len(p["id"])
            scored.append((n, p.get("created_time"), p["id"]))
            print(f"  {p['id'][:8]} created={p.get('created_time')} blocks={n}")
        keep = max(scored, key=lambda s: (s[0], s[1]))
        print(f"  keeping {keep[2][:8]} (blocks={keep[0]}) for {title[:50]!r}")
        for n, ct, pid in scored:
            if pid == keep[2]:
                continue
            patch(f"/v1/pages/{pid}", {"in_trash": True})
            print(f"    trashed {pid[:8]}")
        # give the keeper the same shape as every other Synthesis row
        props = get(f"/v1/pages/{keep[2]}").get("properties", {})
        key = plain_text((props.get("Key") or {}).get("rich_text", []))
        summary = plain_text((props.get("Summary") or {}).get("rich_text", []))
        body = {}
        if not key:
            body["Key"] = {"rich_text": [{"type": "text",
                                          "text": {"content": f"syn-{slug(title)}"}}]}
        if not summary:
            body["Summary"] = {"rich_text": [{"type": "text",
                                              "text": {"content": title[:180]}}]}
        if body:
            patch(f"/v1/pages/{keep[2]}", {"properties": body})
            print(f"    key/summary set on {keep[2][:8]}")
        keep_map = {"title": title, "page_id": keep[2]}
        with open(os.path.join(ROOT, "_kernel", "notes_created_rows.json"), "a",
                  encoding="utf-8") as fh:
            fh.write(json.dumps(keep_map, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
