"""Restore the Synthesis Status values that the option rename reset.

What happened: the API was asked to rename the status options in place. It
accepted the request, assigned NEW option ids, and reset every row that held
an old id to the default option - so 335 rows that were Distilled/Applied/
Archived became 'Raw'.

The per-row state before that rename is in _kernel/synth_status_before.json (a
row dump taken after Phase 3, before today's schema work). This applies v2's
mapping to it: Identified -> Distilled, Activated/Capitalized -> Applied,
Archived -> Archived, blank -> Raw.
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import Checkpoint, patch, query_data_source  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SYNTHESIS_DS = "2acc18ce-5aab-80e8-984d-000b92fd6b9c"
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "synth_status_restore.json")
MAPPING = {"💡 Identified": "Distilled", "✅ Activated": "Applied",
           "🏆 Capitalized": "Applied", "🧊 Archived": "Archived", None: "Raw"}


def main():
    before = json.load(open(os.path.join(ROOT, "_kernel", "synth_status_before.json"),
                            encoding="utf-8"))
    ckpt = Checkpoint(CKPT)
    counts = Counter()
    for page in query_data_source(SYNTHESIS_DS, page_size=100):
        pid = page["id"]
        if pid not in before:
            counts["not-in-dump -> Raw"] += 1
            continue
        target = MAPPING.get(before[pid], "Raw")
        prop = page.get("properties", {}).get("Status") or {}
        current = (prop.get("status") or {}).get("name")
        if current == target:
            counts[f"already {target}"] += 1
            continue
        if ckpt.skip(pid):
            continue
        patch(f"/v1/pages/{pid}", {"properties": {
            "Status": {"status": {"name": target}}}})
        ckpt.mark(pid)
        counts[f"{current}->{target}"] += 1
    ckpt.flush()
    print(json.dumps(dict(counts), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
