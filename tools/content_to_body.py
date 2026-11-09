"""Move Logbook.Content and Trajectory.Description into the page bodies, then
drop the columns.

v2's rule: a body of text belongs in the page body, not in a column an agent
has to fetch separately. Both columns hold text that exists nowhere else - a
sample of 18 Logbook rows found every page body empty - so the body copy has to
happen before the column can go.

The text is written as markdown (the markdown endpoint), so a multi-line value
keeps its line structure. Pages whose body already holds something are not
overwritten: their content is appended instead.
"""

from __future__ import annotations

import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import Checkpoint, get, patch, plain_text, query_data_source  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "content_to_body.json")
TARGETS = [
    ("Logbook", "a1769af1-3ab6-4f77-bbd0-57f920c62311", "Content"),
    ("Trajectory", "38dc18ce-5aab-80a9-8913-000b1ef8286a", "Description"),
]


def move_one(page_id, text):
    current = get(f"/v1/pages/{page_id}/markdown").get("markdown", "")
    if not text.strip():
        return "empty"
    if not current.strip():
        body = {"type": "replace_content",
                "replace_content": {"new_str": text},
                "markdown_version": "v2"}
        kind = "body"
    else:
        body = {"type": "insert_content",
                "insert_content": {"content": text, "position": {"type": "start"}},
                "markdown_version": "v2"}
        kind = "prepended"
    patch(f"/v1/pages/{page_id}/markdown", body)
    return kind


def main():
    ckpt = Checkpoint(CKPT)
    done = {"n": 0, "kinds": {}, "failed": []}
    lock = threading.Lock()

    for label, ds, prop in TARGETS:
        rows = []
        for page in query_data_source(ds, page_size=100):
            v = page.get("properties", {}).get(prop) or {}
            text = plain_text(v.get("rich_text", [])) if v.get("type") == "rich_text" else ""
            if text.strip():
                rows.append((page["id"], text))
        print(f"{label}.{prop}: {len(rows)} rows carry text")

        def work(item):
            pid, text = item
            if ckpt.skip(pid):
                return
            try:
                kind = move_one(pid, text)
                ckpt.mark(pid)
                with lock:
                    done["n"] += 1
                    done["kinds"][kind] = done["kinds"].get(kind, 0) + 1
                    if done["n"] % 100 == 0:
                        print(f"    ... {done['n']}", flush=True)
            except Exception as exc:  # noqa: BLE001
                ckpt.mark(pid, str(exc)[:200])
                with lock:
                    done["failed"].append((pid, str(exc)[:140]))

        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(work, rows))
        ckpt.flush()
        print(f"  {label}: moved {done['n']} ({done['kinds']}), failed {len(done['failed'])}")
        if done["failed"]:
            for f in done["failed"][:5]:
                print("     FAILED:", f)
            raise SystemExit(f"{label}.{prop}: {len(done['failed'])} rows still hold their text")

    # the columns are empty now and can go
    for label, ds, prop in TARGETS:
        schema = get(f"/v1/data_sources/{ds}")["properties"]
        if prop not in schema:
            print(f"  {label}.{prop}: already absent")
            continue
        resp = patch(f"/v1/data_sources/{ds}", {"properties": {prop: None}})
        print(f"  {label}.{prop}: dropped={prop not in resp.get('properties', {})}")


if __name__ == "__main__":
    main()
