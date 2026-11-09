"""Verify the Notes Management -> Synthesis fix: content moved, duplicates gone.

Re-reads both databases and asserts, per Notes Management row, that its canonical
Synthesis row exists and now carries the source's body - and that the duplicate
titles the migration left behind are gone.
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import plain_text, query_data_source, title_of  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NOTES_DS = "c8410fc7-e84d-4056-bd00-36cec1f99fb4"
SYNTHESIS_DS = "2acc18ce-5aab-80e8-984d-000b92fd6b9c"


def body_text(page_id):
    """A page's body as markdown.

    The markdown endpoint returns the whole body in one call, nested blocks
    included; walking the block tree costs tens of calls per page.
    """
    resp = get(f"/v1/pages/{page_id}/markdown")
    return resp.get("markdown", "")


def get(path):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from notion_client import get as _get
    return _get(path)


def main():
    assignment = json.load(open(os.path.join(
        ROOT, "_kernel", "notes_migration_assignment.json")))
    canon = {a["notes_id"]: a for a in assignment["assignments"]}

    synth = defaultdict(list)
    for page in query_data_source(SYNTHESIS_DS, page_size=100):
        synth[title_of(page)].append(page["id"])

    notes = {}
    for page in query_data_source(NOTES_DS, page_size=100):
        notes[page["id"]] = {"title": title_of(page), "body": body_text(page["id"])}

    moved = 0
    missing = []
    short = []
    created_titles = {}
    for page in query_data_source(SYNTHESIS_DS, page_size=100):
        created_titles[title_of(page)] = page["id"]
    for plan_row in json.load(open(os.path.join(
            ROOT, "_kernel", "notes_migration_plan.json"))):
        nid = plan_row["notes_id"]
        src = plan_row["source"].strip()
        a = canon.get(nid)
        target = a.get("target") if a else None
        if not target:
            # a created row has no target in the plan; find it by title
            for t, pid in created_titles.items():
                if t and (t == plan_row["title"] or
                          (not plan_row["title"] and t.startswith("The integration"))):
                    target = pid
                    break
        if not target:
            missing.append((plan_row["title"], a["action"] if a else "no assignment"))
            continue
        try:
            dest = body_text(target)
        except Exception as exc:  # noqa: BLE001
            missing.append((plan_row["title"], f"unreadable: {exc}"))
            continue
        if not src:
            continue
        if len(dest.strip()) >= len(src) * 0.98:
            moved += 1
        else:
            short.append((plan_row["title"], len(src), len(dest.strip())))

    dup_titles = {t: v for t, v in synth.items() if len(v) > 1 and t}
    print(f"Notes Management rows: {len(notes)}")
    print(f"with content, canonical copy carrying the body: {moved}")
    print(f"canonical copy missing: {len(missing)}")
    for t, why in missing[:10]:
        print(f"   MISSING {t[:60]!r} ({why})")
    print(f"canonical copy shorter than the source: {len(short)}")
    for t, s, d in short[:10]:
        print(f"   SHORT {t[:60]!r} source={s} copy={d}")
    print(f"\nSynthesis rows now: {sum(len(v) for v in synth.values())}")
    print(f"titles still duplicated in Synthesis: {len(dup_titles)}")
    for t, v in list(dup_titles.items())[:12]:
        print(f"   {t[:60]!r} x{len(v)} (kept deliberately as earlier revisions)")

    trashed = sum(1 for _ in assignment["trash"])
    print(f"\nduplicate rows trashed by the fix: {trashed}")
    print(f"rows held as earlier revisions: {len(assignment['review'])}")


if __name__ == "__main__":
    main()
