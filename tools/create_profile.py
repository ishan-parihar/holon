"""Create the Profile rows that the Target Architecture requires.

Profile currently holds only the 19 Area rows. The 19 Values + Purpose +
Identity-Statement + Vision-Statement rows live in Trajectory, so `Serves`
(Trajectory -> Profile Value) cannot be populated without them. They are COPIED
(additive first: originals are kept and marked Dropped, never moved).

Writes _kernel/profile_ids.json: {trajectory_page_id: new_profile_page_id}.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import Checkpoint, post  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PROFILE_DS = "38dc18ce-5aab-8017-a266-000bb4e8dc30"
PLAN_PATH = os.path.join(ROOT, "_kernel", "plan.json")
IDS_PATH = os.path.join(ROOT, "_kernel", "profile_ids.json")
CKPT_PATH = os.path.join(ROOT, "_kernel", "checkpoints", "profile_create.json")


def main():
    with open(PLAN_PATH, encoding="utf-8") as fh:
        plan = json.load(fh)
    copies = plan["profile_copies"]

    ids = {}
    if os.path.exists(IDS_PATH):
        with open(IDS_PATH, encoding="utf-8") as fh:
            ids = json.load(fh)
    ckpt = Checkpoint(CKPT_PATH)

    for c in copies:
        if c["traj_id"] in ids:
            continue
        if ckpt.skip(c["traj_id"]):
            continue
        body = {
            "parent": {"type": "data_source_id", "data_source_id": PROFILE_DS},
            "properties": {
                "Name": {"title": [{"type": "text", "text": {"content": c["Name"]}}]},
                "Key": {"rich_text": [{"type": "text", "text": {"content": c["Key"]}}]},
                "Summary": {"rich_text": [{"type": "text", "text": {"content": c["Summary"]}}]},
                "Type": {"multi_select": [{"name": t} for t in c["Type"]]},
                "Status": {"status": {"name": c["Status"]}},
                "Access": {"select": {"name": c["Access"]}},
            },
        }
        resp = post("/v1/pages", body)
        ids[c["traj_id"]] = resp["id"]
        ckpt.mark(c["traj_id"])
        print(f"  created {c['Key']:26} -> {resp['id']}  ({c['Name']!r})")

    with open(IDS_PATH, "w", encoding="utf-8") as fh:
        json.dump(ids, fh, indent=1)
    print(f"\n{len(ids)} Profile rows created; mapping -> {IDS_PATH}")


if __name__ == "__main__":
    main()
