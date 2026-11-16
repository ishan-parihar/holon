"""Create the Life-OS Agent Spec page and fill it with the shared dialect.

The handoff listed an "Agent Spec page" as completed in Phase 1/2, but no such
page is reachable by search, by page-tree walk, or in any of the six databases'
row titles (see _kernel/claims.md #20 and the Agent Spec search). Rather than
leave the workspace without the written contract, this recreates it.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, post  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SPEC = os.path.join(ROOT, "_kernel", "agent_spec.md")
IDS = os.path.join(ROOT, "_kernel", "agentspec_id.json")
LIFEOS_HOME_PAGE = "40fc18ce-5aab-8160-b8b4-d4f56a2598d6"


def main():
    if os.path.exists(IDS):
        with open(IDS, encoding="utf-8") as fh:
            pid = json.load(fh)["page_id"]
        print(f"already created: {pid}")
        return pid

    with open(SPEC, encoding="utf-8") as fh:
        markdown = fh.read()

    resp = post("/v1/pages", {
        "parent": {"type": "page_id", "page_id": LIFEOS_HOME_PAGE},
        "properties": {"title": {"title": [{"type": "text",
                                            "text": {"content": "Life-OS Agent Spec"}}]}},
    })
    pid = resp["id"]
    print(f"created page {pid}")
    patch(f"/v1/pages/{pid}/markdown", {
        "type": "replace_content",
        "replace_content": {"new_str": markdown},
        "markdown_version": "v2",
    })
    body = get(f"/v1/pages/{pid}/markdown")
    got = body.get("markdown") or ""
    print(f"markdown written: {len(got)} chars (source {len(markdown)})")
    with open(IDS, "w", encoding="utf-8") as fh:
        json.dump({"page_id": pid, "url": resp.get("url", "")}, fh, indent=1)
    return pid


if __name__ == "__main__":
    main()
