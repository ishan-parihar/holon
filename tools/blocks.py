"""Print the block tree of a page (toggles, headings, child databases)."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, plain_text  # noqa: E402


def children(block_id):
    out = []
    cursor = None
    for _ in range(100):
        path = f"/v1/blocks/{block_id}/children?page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        resp = get(path)
        out.extend(resp.get("results", []))
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return out


def label(b):
    t = b.get("type")
    body = b.get(t, {}) if t else {}
    txt = plain_text(body.get("rich_text", []))
    if t == "child_database":
        txt = body.get("title", "")
    elif t == "child_page":
        txt = body.get("title", "")
    return txt


def walk(block_id, depth=0, max_depth=2):
    for b in children(block_id):
        t = b.get("type")
        txt = label(b)
        if t == "toggle":
            state = b.get("toggle", {}).get("color", "")
            print("  " * depth + f"[toggle] {txt!r}")
            if depth < max_depth:
                walk(b["id"], depth + 1, max_depth)
        elif t in ("child_database", "child_page"):
            print("  " * depth + f"[{t}] {txt!r} id={b['id']}")
        elif t in ("heading_1", "heading_2", "heading_3", "paragraph", "callout", "bulleted_list_item",
                   "numbered_list_item", "quote", "to_do", "toggle"):
            if txt.strip():
                print("  " * depth + f"[{t}] {txt[:100]!r}")
        elif t == "link_to_page":
            print("  " * depth + f"[link_to_page] {json.dumps(b.get('link_to_page'))[:120]}")


if __name__ == "__main__":
    for pid in sys.argv[1:]:
        print("=" * 70)
        print("PAGE/BLOCK", pid)
        walk(pid)
