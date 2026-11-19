"""Regenerate the parent-proposal section of the spec page from live data.

A published proposal whose counts have gone stale is worse than no proposal:
the reviewer's complaint about hard-coded counts applies to this page too. The
rule is unchanged - a row's Area decides its anchor goal, and a row with no
Area needs shaping first - but the groups and their counts are recomputed.
"""

from __future__ import annotations

import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, query_data_source, plain_text  # noqa: E402
sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))
from lifeos_client import write_body  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
AREAS_DS = "822de34f-9d0f-417d-a1f6-91970e27251c"


def val(page, name):
    if page is None:
        return None
    p = page.get("properties", {}).get(name)
    if not p:
        return None
    t = p.get("type")
    if t == "title":
        return plain_text(p.get("title"))
    if t == "rich_text":
        return plain_text(p.get("rich_text"))
    if t == "select":
        return (p.get("select") or {}).get("name")
    if t == "status":
        return (p.get("status") or {}).get("name")
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    return None


def main():
    spec_id = open(os.path.join(ROOT, "_kernel", "spec_page_id.txt"), encoding="utf-8").read().strip()
    md = get(f"/v1/pages/{spec_id}/markdown").get("markdown", "")

    traj = list(query_data_source(TRAJ_DS, page_size=100))
    areas = list(query_data_source(AREAS_DS, page_size=100))
    allidx = {p["id"]: p for p in traj}
    for a in areas:
        allidx.setdefault(a["id"], a)
    charter = {}
    for a in areas:
        ch = val(a, "Charter") or []
        if ch:
            charter[a["id"]] = allidx.get(ch[0])

    groups = defaultdict(list)
    for p in traj:
        if val(p, "Status") == "Dropped":
            continue
        typ = val(p, "Type")
        if typ not in ("Project", "Campaign", "Content"):
            continue
        if val(p, "Parent"):
            continue
        ar = val(p, "Area") or []
        goal = charter.get(ar[0]) if ar else None
        if goal is not None:
            key = (goal["id"], val(goal, "Name"), typ, f"Area = {val(allidx.get(ar[0]), 'Name')}")
        else:
            key = (None, "No anchor yet", typ,
                   "no Area — the Shape queue owns that first")
        groups[key].append(val(p, "Name"))

    total = sum(len(v) for v in groups.values())
    out = [f"## The parent proposal — {total} rows\n",
           "No parent was guessed. A wrong parent corrupts the tree as surely as a wrong Area, so the",
           "proposal is published here instead, with the basis for each. The rule: a row's Area decides",
           "its anchor goal, and an Area's Charter says which standing outcome that is.\n",
           "| Proposed parent | Rows | Basis |", "|---|---|---|"]
    for (gid, gname, typ, basis), rows in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), kv[0][2])):
        out.append(f"| {gname} | {len(rows)} ({typ}) | {basis} |")
    out.append("")
    out.append("### The rows themselves\n")
    for (gid, gname, typ, basis), rows in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), kv[0][2])):
        out.append(f"**{gname}** — {len(rows)} {typ} rows, {basis}\n")
        for n in sorted(rows):
            out.append(f"- {n}")
        out.append("")

    section = "\n".join(out)
    m = re.search(r"## The parent proposal — \d+ rows\n.*?(?=\n## |\Z)", md, re.S)
    if not m:
        print("  [FAIL] the proposal section was not found")
        return
    new = md[:m.start()] + section + md[m.end():]
    write_body(spec_id, new, replace=True)
    print(f"  [body] the proposal section regenerated: {total} rows, "
          f"{len(groups)} groups")
    for (gid, gname, typ, basis), rows in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), kv[0][2])):
        print(f"     {gname[:46]:48} {len(rows):3} {typ:9} {basis}")


if __name__ == "__main__":
    main()
