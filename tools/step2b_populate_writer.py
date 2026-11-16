"""Step 2b — carry `System` into `Writer`, and redefine `Owner`, on every row.

Both columns are written in one PATCH per row, because they touch the same
1,071 rows and the API rate limit is the only thing that matters here.

Writer  = the system that produced the row:
            human | compass | forge | campaigns | logbook
          The six venture tags (job-engine, freelance-engine, quant-finance,
          design-aesthetics, relationship-intel, research-engine) are not
          writers - they are Areas, and all 47 rows that carried one already
          carry the matching Area, so nothing is lost. Those rows are recorded
          as `human` because every one of them was owned by Me.
          Two rows have no writer at all; Writer is left empty for them.

Owner  = who executes the work:
            Agent  iff the campaigns engine does the work itself (it posts)
            Me     otherwise - an agent that captured, proposed or drafted the
                   row is not the one doing the work.

Run with --dry-run to see the transition counts without writing.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, query_data_source, NotionError  # noqa: E402

DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "step2b_writer_owner.json")

WRITERS = {"human", "compass", "forge", "campaigns", "logbook"}
VENTURES = {"job-engine", "freelance-engine", "quant-finance", "design-aesthetics",
            "relationship-intel", "research-engine"}


def val(page, name):
    p = page.get("properties", {}).get(name)
    if not p:
        return None
    t = p.get("type")
    if t == "select":
        return (p.get("select") or {}).get("name")
    if t == "rich_text":
        return "".join(x.get("plain_text", "") for x in p.get("rich_text", []))
    if t == "title":
        return "".join(x.get("plain_text", "") for x in p.get("title", []))
    return None


def load_ckpt():
    if os.path.exists(CKPT):
        try:
            d = json.load(open(CKPT, encoding="utf-8"))
            return set(d.get("done", [])), dict(d.get("failed", {}))
        except (OSError, ValueError):
            pass
    return set(), {}


def save_ckpt(done, failed):
    os.makedirs(os.path.dirname(CKPT), exist_ok=True)
    tmp = CKPT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"done": sorted(done), "failed": failed}, fh, indent=1)
    os.replace(tmp, CKPT)


def main():
    dry = "--dry-run" in sys.argv
    pages = list(query_data_source(DS, page_size=100))
    print(f"rows: {len(pages)}")
    done, failed = load_ckpt()
    plan = []
    writer_moves = Counter()
    owner_moves = Counter()
    for p in pages:
        system = val(p, "System")
        owner = val(p, "Owner")
        writer = None
        if system in WRITERS:
            writer = system
        elif system in VENTURES:
            writer = "human"
        new_owner = "Agent" if system == "campaigns" else "Me"
        props = {}
        if writer is not None:
            props["Writer"] = {"select": {"name": writer}}
            writer_moves[(system, writer)] += 1
        if owner != new_owner:
            props["Owner"] = {"select": {"name": new_owner}}
            owner_moves[(owner, new_owner)] += 1
        if props:
            plan.append((p["id"], props, val(p, "Name")))
    print("\nWriter mapping (System -> Writer):")
    for k, n in writer_moves.most_common():
        print(f"   {str(k):34} x{n}")
    print("\nOwner transition (old -> new):")
    for k, n in owner_moves.most_common():
        print(f"   {str(k):24} x{n}")
    print(f"\nrows to write: {len(plan)}")
    if dry:
        print("(dry run - nothing written)")
        return

    lock = threading.Lock()
    todo = [(pid, props) for pid, props, _ in plan if pid not in done]
    errors = dict(failed)

    def worker(items):
        for pid, props in items:
            try:
                patch(f"/v1/pages/{pid}", {"properties": props})
            except NotionError as exc:
                with lock:
                    errors[pid] = str(exc)[:200]
                continue
            with lock:
                done.add(pid)

    chunks = [todo[i::4] for i in range(4)]
    threads = [threading.Thread(target=worker, args=(c,)) for c in chunks if c]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    save_ckpt(done, errors)
    print(f"\nwritten: {len(done)}  failed: {len(errors)}")
    for pid, err in list(errors.items())[:10]:
        print(f"   FAIL {pid}: {err}")

    # verify
    pages = list(query_data_source(DS, page_size=100))
    w = Counter(val(p, "Writer") for p in pages)
    o = Counter(val(p, "Owner") for p in pages)
    print(f"Writer now: {dict(w)}")
    print(f"Owner now:  {dict(o)}")


if __name__ == "__main__":
    main()
