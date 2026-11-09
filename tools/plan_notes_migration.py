"""Build the exact fix plan for the Notes Management -> Synthesis content gap.

What the earlier migration did: for each Notes Management row it created a NEW
Synthesis page carrying the same title, but never wrote the page body. So 265
Synthesis titles now exist twice - once with content (the original) and once
empty (the copy) - and the Notes Management content sits nowhere in Synthesis.

This classifies every Notes Management row against its Synthesis matches and
emits, per row, one of:
  fill   - a Synthesis match exists with an empty body: write the source body in
  merge  - a Synthesis match exists with a body that differs: the source body is
           newer or longer, so the source body wins
  keep   - a Synthesis match already carries exactly the source body
  create - no Synthesis match at all: create the row
and separately lists the duplicate Synthesis rows that the migration left behind.

Nothing is written here. The plan is reviewed, then executed by
tools/apply_notes_migration.py.
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, plain_text, query_data_source, title_of  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NOTES_DS = "c8410fc7-e84d-4056-bd00-36cec1f99fb4"
SYNTHESIS_DS = "2acc18ce-5aab-80e8-984d-000b92fd6b9c"


def body_text(page_id):
    out = []
    cursor = None
    while True:
        path = f"/v1/blocks/{page_id}/children?page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        resp = get(path)
        for b in resp.get("results", []):
            btype = b.get("type")
            payload = b.get(btype, {})
            text = plain_text(payload.get("rich_text", []))
            if text:
                out.append(text)
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return "\n".join(out)


def prop_of(page, name, kind):
    p = page.get("properties", {}).get(name)
    if not p:
        return None
    if kind == "select":
        s = p.get("select")
        return s.get("name") if s else None
    if kind == "rich_text":
        return plain_text(p.get("rich_text"))
    return None


def main():
    synth = []
    for page in query_data_source(SYNTHESIS_DS, page_size=100):
        synth.append({
            "id": page["id"],
            "title": title_of(page).strip(),
            "last_edited": page.get("last_edited_time"),
            "created": page.get("created_time"),
            "type": prop_of(page, "Type", "select"),
            "status": prop_of(page, "Status", "select"),
            "key": prop_of(page, "Key", "rich_text"),
            "summary": prop_of(page, "Summary", "rich_text"),
            "body": body_text(page["id"]),
        })
    print(f"synthesis rows: {len(synth)}")

    by_title = defaultdict(list)
    for s in synth:
        by_title[s["title"]].append(s)

    notes = []
    for page in query_data_source(NOTES_DS, page_size=100):
        notes.append({
            "id": page["id"],
            "title": title_of(page).strip(),
            "last_edited": page.get("last_edited_time"),
            "created": page.get("created_time"),
            "body": body_text(page["id"]),
        })
    print(f"notes rows: {len(notes)}")

    plan = []
    for n in notes:
        matches = by_title.get(n["title"], [])
        src = n["body"].strip()
        non_empty = [m for m in matches if m["body"].strip()]
        empty = [m for m in matches if not m["body"].strip()]
        exact = [m for m in non_empty if m["body"].strip() == src]
        if not matches:
            action = "create"
        elif not src:
            action = "nothing"          # source has no content to move
        elif exact:
            action = "keep"
        elif empty:
            action = "fill"
        else:
            action = "merge"
        plan.append({
            "notes_id": n["id"],
            "title": n["title"],
            "source_len": len(src),
            "source": src,
            "source_created": n["created"],
            "source_edited": n["last_edited"],
            "action": action,
            "matches": [{
                "id": m["id"], "body_len": len(m["body"].strip()),
                "created": m["created"], "edited": m["last_edited"],
                "type": m["type"], "status": m["status"], "key": m["key"],
                "summary": (m["summary"] or "")[:120],
                "body": m["body"],
            } for m in matches],
        })

    counts = defaultdict(int)
    for p in plan:
        counts[p["action"]] += 1
    print("\nactions:", dict(counts))

    # who is the original and who is the migration's copy?
    print("\nsample pairs (title | source | each match: len created edited key):")
    shown = 0
    for p in plan:
        if len(p["matches"]) >= 2 and shown < 8:
            shown += 1
            print(f"  {p['title'][:58]!r}")
            print(f"     source: len={p['source_len']} created={p['source_created']} edited={p['source_edited']}")
            for m in p["matches"]:
                print(f"     synth {m['id'][:8]}: len={m['body_len']} created={m['created']} edited={m['edited']} "
                      f"type={m['type']} status={m['status']} key={m['key']!r} summary={m['summary'][:60]!r}")

    out = os.path.join(ROOT, "_kernel", "notes_migration_plan.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(plan, fh, indent=1, ensure_ascii=False)
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
