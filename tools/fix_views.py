"""Audit and repair every Life-OS view filter that references a retired value.

Phase 3 retires: Logbook Type Financial/Relational/Subjective/Systemic/Strategic,
Trajectory Status Ideation/Future/Cancelled, Priority Critical/High/Medium/Low.

A view filter that still names a retired value silently empties (equals) or
silently changes meaning (does_not_equal). This rewrites those filters onto the
canonical values, and removes clauses that become redundant.

Also handles the outstanding "show sub-items" item: the handoff listed it as a
manual UI action, but the views API (Notion-Version 2026-03-11) exposes
subtasks.display_mode = "disabled", so it is done here instead.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import Checkpoint, LIMITER  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TOKEN = os.environ.get("NOTION_API_TOKEN", "")
VIEWS_VERSION = "2026-03-11"
BASE = "https://api.notion.com"

DS = {
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
}
# Property-id -> retired value -> canonical value. The property ids are read from
# each data source's schema so the map is derived, not hard-coded.
RETIRED = {
    "Logbook": {"Type": {"Financial": "Money", "Relational": "Interaction",
                         "Subjective": "Mind", "Systemic": "System", "Strategic": "Work"}},
    "Trajectory": {"Status": {"Ideation": "Inbox", "Future": "Backlog", "Cancelled": "Dropped"},
                   "Priority": {"Critical": "P1", "High": "P2", "Medium": "P3", "Low": "P4"}},
    "Synthesis": {"Priority": {"Critical": "P1", "High": "P2", "Medium": "P3", "Low": "P4"}},
}
# Trajectory views where sub-item nesting is wanted (the hierarchy view).
KEEP_SUBITEMS = {"396c18ce-5aab-814f-ac91-000c2e98dc6b"}  # 'Hierarchy'


def call(path, method="GET", body=None):
    headers = {"Authorization": f"Bearer {TOKEN}", "Notion-Version": VIEWS_VERSION,
               "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    LIMITER.wait()
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return {"__err": json.loads(exc.read())}


def prop_ids(label):
    """map property name -> property id for a data source."""
    resp = call(f"/v1/data_sources/{DS[label]}")
    out = {}
    for name, schema in resp.get("properties", {}).items():
        pid = schema.get("id", name)
        # The schema reports property ids URL-encoded ('%40C%3DY') while view filters
        # use the decoded form ('@C=Y'); index both so the map resolves either.
        out[pid] = name
        out[urllib.parse.unquote(pid)] = name
        out.setdefault(name, pid)
    return out


def rewrite_filter(node, id2name, label):
    """Return (new_node, changed) with retired values mapped to canonical ones."""
    if isinstance(node, list):
        new = []
        changed = False
        for item in node:
            n, c = rewrite_filter(item, id2name, label)
            changed = changed or c
            new.append(n)
        return new, changed
    if not isinstance(node, dict):
        return node, False
    if "property" in node and ("select" in node or "status" in node):
        pname = id2name.get(node["property"], node["property"])
        table = RETIRED.get(label, {}).get(pname)
        if table:
            for op in ("select", "status"):
                clause = node.get(op)
                if isinstance(clause, dict) and clause.get("equals") in table:
                    clause = dict(clause)
                    clause["equals"] = table[clause["equals"]]
                    node = dict(node)
                    node[op] = clause
                    return node, True
                if isinstance(clause, dict) and clause.get("does_not_equal") in table:
                    clause = dict(clause)
                    clause["does_not_equal"] = table[clause["does_not_equal"]]
                    node = dict(node)
                    node[op] = clause
                    return node, True
        return node, False
    out = {}
    changed = False
    for k, v in node.items():
        n, c = rewrite_filter(v, id2name, label)
        out[k] = n
        changed = changed or c
    return out, changed


def rewrite_quick_filters(qf, id2name, label):
    """quick_filters are {property_id: condition} and carry the same value vocabulary
    as filters. The Logbook 'Main View' kept its Financial quick filter here."""
    out = {}
    changed = False
    for pid, cond in (qf or {}).items():
        pname = (id2name.get(pid)
                 or id2name.get(urllib.parse.unquote(pid))
                 or pid)
        table = RETIRED.get(label, {}).get(pname)
        new = cond
        if table and isinstance(cond, dict):
            for op in ("select", "status"):
                clause = cond.get(op)
                if not isinstance(clause, dict):
                    continue
                for negate in ("does_not_equal", "equals"):
                    val = clause.get(negate)
                    if val in table:
                        clause = dict(clause)
                        clause[negate] = table[val]
                        new = dict(cond)
                        new[op] = clause
                        changed = True
                        break
                if changed:
                    break
        out[pid] = new
    return out, changed


def dedupe(node):
    """Remove duplicate clauses and collapse single-element and/or groups."""
    if isinstance(node, list):
        out = []
        for item in node:
            n = dedupe(item)
            if n is None:
                continue
            if n not in out:
                out.append(n)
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
    ckpt = Checkpoint(os.path.join(ROOT, "_kernel", "checkpoints", "views.json"))
    ids = {lab: prop_ids(lab) for lab in DS}
    fixed_filters = []
    disabled_subitems = []
    scanned = 0
    errors = []

    for label in DS:
        cursor = None
        view_ids = []
        while True:
            path = f"/v1/views?data_source_id={DS[label]}&page_size=100"
            if cursor:
                path += f"&start_cursor={cursor}"
            resp = call(path)
            if "results" not in resp:
                errors.append(f"{label} list: {json.dumps(resp)[:160]}")
                break
            view_ids += [v["id"] for v in resp["results"]]
            if not resp.get("has_more"):
                break
            cursor = resp.get("next_cursor")
        print(f"{label}: {len(view_ids)} views", flush=True)

        for vid in view_ids:
            if ckpt.skip(f"v:{vid}"):
                continue
            v = call(f"/v1/views/{vid}")
            if "__err" in v:
                errors.append(f"{vid}: {json.dumps(v['__err'])[:120]}")
                continue
            scanned += 1
            body = {}
            f = v.get("filter")
            if f:
                new, changed = rewrite_filter(f, ids[label], label)
                if changed:
                    new = dedupe(new)
                    body["filter"] = new
                    fixed_filters.append((label, vid, v.get("name"), json.dumps(f)[:150],
                                          json.dumps(new)[:150]))
            qf = v.get("quick_filters")
            if qf:
                newqf, qchanged = rewrite_quick_filters(qf, ids[label], label)
                if qchanged:
                    body["quick_filters"] = newqf
                    fixed_filters.append((label, vid, v.get("name"),
                                          "quick_filters " + json.dumps(qf)[:150],
                                          "quick_filters " + json.dumps(newqf)[:150]))
            cfg = v.get("configuration") or {}
            st = cfg.get("subtasks") or {}
            if (cfg.get("type") == "table" and label == "Trajectory"
                    and vid not in KEEP_SUBITEMS
                    and st.get("display_mode") != "disabled"):
                body["configuration"] = {"type": "table",
                                         "subtasks": {"display_mode": "disabled"}}
                disabled_subitems.append((label, vid, v.get("name"),
                                           st.get("display_mode")))
            if body:
                resp = call(f"/v1/views/{vid}", "PATCH", body)
                if "__err" in resp:
                    errors.append(f"PATCH {vid} {v.get('name')}: {json.dumps(resp['__err'])[:180]}")
                else:
                    ckpt.mark(f"v:{vid}")
                    continue
            ckpt.mark(f"v:{vid}")
    ckpt.flush()

    print(f"\nscanned {scanned} views")
    print(f"filters rewritten: {len(fixed_filters)}")
    for row in fixed_filters:
        print(f"  {row[0]:10} {row[1]} {row[2]!r}\n      old {row[3]}\n      new {row[4]}")
    print(f"sub-items disabled: {len(disabled_subitems)}")
    for row in disabled_subitems:
        print(f"  {row[0]:10} {row[1]} {row[2]!r} (was {row[3]})")
    if errors:
        print(f"errors: {len(errors)}")
        for e in errors[:15]:
            print("  ", e)
    with open(os.path.join(ROOT, "_kernel", "views_fixed.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"filters rewritten: {len(fixed_filters)}\n")
        for row in fixed_filters:
            fh.write(f"{row[0]} {row[1]} {row[2]}\n  old {row[3]}\n  new {row[4]}\n")
        fh.write(f"\nsub-items disabled: {len(disabled_subitems)}\n")
        for row in disabled_subitems:
            fh.write(f"{row[0]} {row[1]} {row[2]} (was {row[3]})\n")
        fh.write(f"\nerrors: {len(errors)}\n")
        for e in errors:
            fh.write(e + "\n")


if __name__ == "__main__":
    main()
