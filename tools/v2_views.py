"""Repair the Life-OS views that the schema changes broke.

Trajectory's "Goals" and "Active by Area" views filter on Type options that no
longer exist (Annual-Goal, Quarterly-Goal, Milestone), so they show nothing.
Several views carry identity-exclusion filters that only existed because
identity rows used to be filed here; they are gone from Trajectory now. And
"Today" filtered on Status alone, which makes a today list that ignores the due
date the schema now carries.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get  # noqa: E402

DS = {
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
}
RETIRED_TYPES = {"Annual-Goal", "Quarterly-Goal", "Milestone", "Value", "Purpose",
                 "Identity-Statement", "Vision-Statement", "Principle", "Trait",
                 "Pattern", "Metric", "Capacity", "Asset"}


def view_api(path, method="GET", body=None):
    req = urllib.request.Request(
        f"https://api.notion.com{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {os.environ['NOTION_API_TOKEN']}",
                 "Notion-Version": "2026-03-11",
                 "Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def all_views(label):
    ids, cursor = [], None
    while True:
        path = f"/v1/views?data_source_id={DS[label]}&page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        resp = view_api(path)
        ids += [v["id"] for v in resp.get("results", [])]
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return ids


def rewrite(node):
    """Rewrite retired Type options into Goal and drop identity exclusions.

    Returns the new filter and whether anything changed. An exclusion clause for
    a value that no row can carry is dead weight; it is removed.
    """
    changed = False

    def walk(n):
        nonlocal changed
        if isinstance(n, list):
            return [walk(x) for x in n]
        if not isinstance(n, dict):
            return n
        out = {}
        for key, val in n.items():
            if isinstance(val, dict):
                clause = dict(val)
                for negate in ("equals", "does_not_equal"):
                    if clause.get(negate) in RETIRED_TYPES:
                        if negate == "does_not_equal":
                            # the value no longer exists on any row: drop the clause
                            changed = True
                            return None
                        clause[negate] = "Goal"
                        changed = True
                out[key] = walk(clause)
            else:
                out[key] = walk(val)
        return out

    result = walk(node)
    if changed and isinstance(result, dict):
        for group in ("and", "or"):
            if group in result and isinstance(result[group], list):
                items = [i for i in result[group] if i is not None]
                if len(items) == 1:
                    result = items[0]
                elif not items:
                    result.pop(group)
    return result, changed


def dedupe(node):
    """Collapse repeated clauses (three retired options can map onto one)."""
    if isinstance(node, list):
        out = []
        for item in node:
            item = dedupe(item)
            if item is None:
                continue
            if item not in out:
                out.append(item)
        return out
    if not isinstance(node, dict):
        return node
    out = {}
    for k, v in node.items():
        out[k] = dedupe(v)
    for group in ("and", "or"):
        if group in out and isinstance(out[group], list):
            items = out[group]
            if len(items) == 1:
                out = items[0]
            elif not items:
                out.pop(group)
    return out


def main():
    fixed = []
    for label in ("Trajectory", "Atlas", "Logbook"):
        for vid in all_views(label):
            view = view_api(f"/v1/views/{vid}")
            name = view.get("name")
            f = view.get("filter")
            body = {}
            if f:
                new, changed = rewrite(f)
                if changed and new:
                    body["filter"] = dedupe(new)
            # "Today" becomes a due-date list, not an Active-status list
            if label == "Trajectory" and name == "Today":
                body["filter"] = {"and": [
                    {"property": "@C=Y", "status": {"does_not_equal": "Dropped"}},
                    {"property": "@C=Y", "status": {"does_not_equal": "Done"}},
                    {"property": "iMpN", "date": {"is_not_empty": True}},
                    {"property": "iMpN", "date": {"on_or_before": "today"}},
                    {"property": "H|HJ", "select": {"does_not_equal": "Sealed"}},
                ]}
            if not body:
                continue
            try:
                resp = view_api(f"/v1/views/{vid}", "PATCH", body)
            except urllib.error.HTTPError as exc:
                print(f"  {label:11} {name!r:22} REFUSED: "
                      f"{exc.read().decode()[:200]}")
                continue
            fixed.append((label, name, vid))
            print(f"  {label:11} {name!r:22} -> {json.dumps(resp.get('filter'))[:140]}")
    print(f"\nviews rewritten: {len(fixed)}")

    # the identity view belongs to Profile now, not to Trajectory
    for vid in all_views("Trajectory"):
        view = view_api(f"/v1/views/{vid}")
        if view.get("name") == "Vision":
            print(f"  Trajectory 'Vision' filter now: {json.dumps(view.get('filter'))}")
            break


if __name__ == "__main__":
    main()
