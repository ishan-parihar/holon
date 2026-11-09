"""Investigate the Notes Management -> Synthesis move that copied titles but not content.

The user reports the move is incomplete: page names were copied, page content was
not. This measures the gap precisely, per row, before anything is copied:

  * for every Notes Management row: its title, its body length, and whether a
    Synthesis row carries the same title;
  * for that Synthesis row: its body length and whether the body already equals
    the source body;
  * the rows that have no Synthesis counterpart (the unique titles).

The output is _kernel/notes_migration_gap.json - the plan the fix will execute.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, plain_text, query_data_source, title_of  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NOTES_DS = "c8410fc7-e84d-4056-bd00-36cec1f99fb4"  # Notes Management data source
SYNTHESIS_DS = "2acc18ce-5aab-80e8-984d-000b92fd6b9c"


def body_text(page_id):
    """The plain text of a page body, from its child blocks."""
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
            elif btype == "child_page":
                out.append(f"[child_page {payload.get('title','')}]")
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return "\n".join(out)


def main():
    synth_by_title = {}
    for page in query_data_source(SYNTHESIS_DS, page_size=100):
        synth_by_title.setdefault(title_of(page).strip(), []).append(page)

    notes = []
    for page in query_data_source(NOTES_DS, page_size=100):
        title = title_of(page).strip()
        body = body_text(page["id"])
        matches = synth_by_title.get(title, [])
        notes.append({
            "notes_page_id": page["id"],
            "title": title,
            "notes_body_len": len(body),
            "notes_body": body,
            "synth_matches": len(matches),
            "synth_page_ids": [m["id"] for m in matches],
        })

    # second pass: the body of every matched Synthesis row
    for n in notes:
        for pid in n["synth_page_ids"]:
            n.setdefault("synth_bodies", {})[pid] = body_text(pid)

    with_content = [n for n in notes if n["notes_body_len"]]
    empty_notes = [n for n in notes if not n["notes_body_len"]]
    no_match = [n for n in notes if not n["synth_matches"]]
    multi = [n for n in notes if n["synth_matches"] > 1]

    same = diff = empty_synth = 0
    for n in with_content:
        if not n["synth_page_ids"]:
            continue
        sb = n["synth_bodies"][n["synth_page_ids"][0]]
        if not sb.strip():
            empty_synth += 1
        elif sb.strip() == n["notes_body"].strip():
            same += 1
        else:
            diff += 1

    summary = {
        "notes_rows": len(notes),
        "notes_rows_with_body": len(with_content),
        "notes_rows_empty_body": len(empty_notes),
        "notes_rows_without_title_match": len(no_match),
        "notes_rows_with_multiple_matches": len(multi),
        "matched_with_body_same": same,
        "matched_with_body_different": diff,
        "matched_with_empty_synth_body": empty_synth,
        "synthesis_rows": sum(len(v) for v in synth_by_title.values()),
    }
    print(json.dumps(summary, indent=1))

    print("\nsample of matched rows with content:")
    for n in with_content[:6]:
        sb = n["synth_bodies"].get(n["synth_page_ids"][0], "") if n["synth_page_ids"] else ""
        print(f"  {n['title']!r:50} notes={n['notes_body_len']:>5} synth={len(sb):>5}")
        print(f"      notes: {n['notes_body'][:100]!r}")
        print(f"      synth: {sb[:100]!r}")

    print("\nunique titles (no Synthesis counterpart):")
    for n in no_match:
        print(f"  {n['title']!r:50} notes_body={n['notes_body_len']}")

    out = os.path.join(ROOT, "_kernel", "notes_migration_gap.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"summary": summary, "rows": notes}, fh, indent=1, ensure_ascii=False)
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
