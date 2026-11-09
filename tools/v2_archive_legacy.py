"""Park the three legacy databases under the Archive page.

Activity Types (14 habit rows) is the vocabulary Logbook.Type replaced and is
orphaned; Community (14 rows) duplicates the Atlas's own Community rows; and
Notes Management (275 rows) has been fully migrated into Synthesis - its bodies
moved, its 435 duplicate rows removed, its 8 unique rows created - so it is now
a second home for notes that already live in Synthesis.

They are moved, not trashed: the Archive page is where the retired tier
(State, Days, Weeks, Months, Quarters, Years) already sits, and a move keeps
every row recoverable in place.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch  # noqa: E402

ARCHIVE_PAGE = "410c18ce-5aab-8193-b58a-ee7d74409281"
DATABASES = {
    "Activity Types": "211c18ce-5aab-8065-a9f3-db3e828e89e7",
    "Community": "211c18ce-5aab-80d0-97f6-cb948228d95e",
    "Notes Management": "36aec638-0cc9-4db8-b494-15b35b9dc45b",
}


def main():
    for name, db_id in DATABASES.items():
        db = get(f"/v1/databases/{db_id}")
        parent = db.get("parent", {})
        if parent.get("page_id") == ARCHIVE_PAGE:
            print(f"  {name}: already under the Archive page")
            continue
        resp = patch(f"/v1/databases/{db_id}",
                     {"parent": {"type": "page_id", "page_id": ARCHIVE_PAGE}})
        print(f"  {name}: parent -> {resp.get('parent')}")


if __name__ == "__main__":
    main()
