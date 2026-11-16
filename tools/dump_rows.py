"""Full paginated dump of a data source into a JSONL cache.

Caching every page once lets classification and verification run locally with
zero further API calls, and gives a fixed evidence set the migration is
computed from (important: the migration decisions must be reproducible).

Usage: python3 tools/dump_rows.py <label> [<label> ...]
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import query_data_source, title_of  # noqa: E402

SOURCES = {
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Context_A": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Context_B": "91c5eada-3bc4-4b92-8de0-4203e960def3",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
    "State": "37ec18ce-5aab-81d6-ac85-000b89ed6052",
    "Days": "211c18ce-5aab-80c1-9734-000b16e33ee4",
    "Weeks": "26cc18ce-5aab-8186-b005-000b06496fc4",
    "Months": "265c18ce-5aab-801b-b693-000b4d8c0e1e",
    "Quarters": "211c18ce-5aab-8066-b0dc-000b3d26d28c",
    "Years": "211c18ce-5aab-8056-bd18-000b43134660",
    "People": "211c18ce-5aab-8083-9814-000bfd1913ad",
    "NotesManagement": "c8410fc7-e84d-4056-bd00-36cec1f99fb4",
}

CACHE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_kernel", "pages"))


def dump(label: str) -> str:
    dsid = SOURCES[label]
    dst = os.path.join(CACHE, f"{label}.jsonl")
    count = 0
    with open(dst, "w", encoding="utf-8") as fh:
        for page in query_data_source(dsid, page_size=100):
            rec = {
                "id": page["id"],
                "title": title_of(page),
                "archived": page.get("archived", False),
                "url": page.get("url", ""),
                "props": page.get("properties", {}),
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            count += 1
    print(f"{label}: {count} rows -> {dst}")
    return dst


if __name__ == "__main__":
    labels = sys.argv[1:] or list(SOURCES)
    os.makedirs(CACHE, exist_ok=True)
    for lab in labels:
        dump(lab)
