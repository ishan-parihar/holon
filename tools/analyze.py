"""Analyse the cached page dumps: distributions, emptiness, duplicates, trash state."""

import json
import os
import sys
from collections import Counter, defaultdict

CACHE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_kernel", "pages"))


def load(label):
    path = os.path.join(CACHE, f"{label}.jsonl")
    out = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def sv(props, name):
    """Value of a property as a plain string (select/status/rich_text) or list."""
    p = props.get(name)
    if not p:
        return None
    t = p.get("type")
    if t == "select":
        s = p.get("select")
        return s.get("name") if s else None
    if t == "status":
        s = p.get("status")
        return s.get("name") if s else None
    if t == "multi_select":
        return sorted(o.get("name") for o in p.get("multi_select", []))
    if t == "rich_text":
        return "".join(x.get("plain_text", "") for x in p.get("rich_text", []))
    if t == "title":
        return "".join(x.get("plain_text", "") for x in p.get("title", []))
    if t == "url":
        return p.get("url")
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    if t == "formula":
        f = p.get("formula")
        if isinstance(f, dict):
            ft = f.get("type")
            if ft in ("string", "number", "boolean"):
                return f.get(ft)
            if ft == "date":
                d = f.get("date")
                return d.get("start") if d else None
        return None
    if t == "checkbox":
        return p.get("checkbox")
    if t == "number":
        return p.get("number")
    if t == "date":
        d = p.get("date")
        return d.get("start") if d else None
    return None


def dist(rows, prop):
    c = Counter()
    for r in rows:
        v = sv(r["props"], prop)
        if isinstance(v, list):
            v = ",".join(v) if v else None
        c[v if v not in (None, "") else "<empty>"] += 1
    return c


def show(label, rows, props):
    print("=" * 78)
    print(f"{label}: {len(rows)} rows  (archived={sum(1 for r in rows if r.get('archived'))})")
    for p in props:
        c = dist(rows, p)
        items = ", ".join(f"{k}={v}" for k, v in c.most_common())
        print(f"  {p:18} {items}")


if __name__ == "__main__":
    for label, props in [
        ("Profile", ["Type", "Status", "Access", "Key", "Summary", "Category"]),
        ("Trajectory", ["Type", "Status", "Priority", "Access", "Owner", "Key", "Summary",
                        "System", "Area", "Serves", "Parent", "Involves"]),
        ("Logbook", ["Type", "Access", "Source", "Key", "Summary", "Area", "Subtype",
                     "Involves", "Source Project"]),
        ("Synthesis", ["Type", "Status", "Priority", "Access", "Key", "Summary", "Source URL",
                       "Area", "Spawns", "Revises", "Condenses Into"]),
        ("Context_A", ["Type", "Status", "Access", "Key", "Summary", "Relationship Status",
                       "Community Type", "Account Type"]),
        ("Cadence", ["Type", "Key", "Review Done", "Parent", "Children"]),
    ]:
        show(label, load(label), props)

    # duplicate-id sanity check
    for label in ["Logbook", "Trajectory", "Synthesis", "Profile", "Context_A"]:
        rows = load(label)
        ids = Counter(r["id"] for r in rows)
        dups = {k: v for k, v in ids.items() if v > 1}
        titles = Counter(r["title"] for r in rows if r["title"])
        dupt = {k: v for k, v in titles.items() if v > 1}
        print(f"{label}: unique_ids={len(ids)} dup_ids={len(dups)} dup_titles={len(dupt)}")
