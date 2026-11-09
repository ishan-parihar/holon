#!/usr/bin/env python3
"""Pick the trial pages by category, snapshot them for rollback, and verify what
the trial actually wrote."""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import notion_min as nm  # noqa: E402

PLAN = os.path.join(HERE, "plan.json")
SNAP = os.path.join(HERE, "trial_rollback.json")
IDS = os.path.join(HERE, "only-ids.txt")


def sel(p):
    s = p.get("select") or p.get("status")
    return s["name"] if s else None


def rich(p):
    return "".join(t["plain_text"] for t in p.get("rich_text", []))


def title(p):
    return "".join(t["plain_text"] for t in p.get("title", []))


def rel(p):
    return [r["id"] for r in p.get("relation", [])]


def main():
    mode = sys.argv[1]
    plan = json.load(open(PLAN))

    if mode == "pick":
        # one page for each thing the migration can do, then an even spread
        by_cat = collections.defaultdict(list)
        for e in plan:
            pr = e["properties"]
            if "Key" in pr:
                by_cat["key_repair"].append(e)
            if pr.get("Status", {}).get("status", {}).get("name") == "Void":
                by_cat["void"].append(e)
            if pr.get("Status", {}).get("status", {}).get("name") == "Filed":
                by_cat["filed"].append(e)
            if "Type" in pr:
                by_cat["retype"].append(e)
            if "Involves" in pr:
                by_cat["involves"].append(e)
            if "Unit" in pr:
                by_cat["unit"].append(e)
            if "Area" in pr:
                by_cat["area"].append(e)
            if "Access" in pr:
                by_cat["access"].append(e)
            if "Summary" in pr:
                pr["Summary"]["rich_text"] and by_cat["summary_rewritten"].append(e) \
                    or by_cat["summary_blanked"].append(e)
        chosen, seen = [], set()
        for cat, es in sorted(by_cat.items()):
            if es:
                e = es[len(es) // 2]          # the middle of the category
                if e["id"] not in seen:
                    seen.add(e["id"])
                    chosen.append((cat, e["id"]))
        # fill up to 24 with an even spread
        n = 24
        step = len(plan) / n
        for i in range(n):
            e = plan[int(i * step)]
            if e["id"] not in seen:
                seen.add(e["id"])
                chosen.append(("spread", e["id"]))
        with open(IDS, "w") as fh:
            fh.write("\n".join(eid for _, eid in chosen) + "\n")
        print(f"picked {len(chosen)} trial pages:")
        for cat, eid in chosen:
            e = next(x for x in plan if x["id"] == eid)
            print(f"  {cat:20} {eid}  {sorted(e['properties'])}")

    elif mode == "snapshot":
        ids = [x.strip() for x in open(IDS) if x.strip()]
        rows = nm.query_all(nm.LOGBOOK)
        by_id = {r["id"]: r for r in rows}
        snap = {i: by_id[i]["properties"] for i in ids if i in by_id}
        json.dump(snap, open(SNAP, "w"), indent=1)
        print(f"snapshotted {len(snap)} pages -> {SNAP}")

    elif mode == "restore":
        snap = json.load(open(SNAP))
        n = 0
        for pid, props in snap.items():
            nm.patch_page(pid, props)
            n += 1
        print(f"restored {n} pages")

    elif mode == "check":
        ids = {x.strip() for x in open(IDS) if x.strip()}
        rows = nm.query_all(nm.LOGBOOK)
        by_id = {r["id"]: r for r in rows}
        ok = bad = 0
        for e in plan:
            pid = e["id"]
            if pid not in ids or pid not in by_id:
                continue
            p = by_id[pid]["properties"]
            for prop, payload in e["properties"].items():
                if prop == "Summary":
                    got = rich(p["Summary"]).strip()
                    expect = "".join(t["text"]["content"]
                                      for t in payload["rich_text"]).strip()
                elif prop == "Key":
                    got = rich(p["Key"])
                    expect = payload["rich_text"][0]["text"]["content"]
                elif prop in ("Status",):
                    got, expect = sel(p["Status"]), payload["status"]["name"]
                elif prop in ("Type", "Source", "Access", "Unit"):
                    got, expect = sel(p[prop]), payload["select"]["name"]
                elif prop in ("Stream", "Involves", "Area"):
                    got = rel(p[prop])
                    expect = [x["id"] for x in payload["relation"]]
                    if prop != "Stream":
                        got, expect = sorted(got), sorted(expect)
                else:
                    continue
                if got != expect:
                    print(f"  MISMATCH {pid} {prop}: got {got!r} want {expect!r}")
                    bad += 1
                else:
                    ok += 1
        print(f"trial read-back: {ok} properties match, {bad} mismatch")
        # and the headline facts for the trial rows
        for e in plan:
            if e["id"] not in ids:
                continue
            p = by_id[e["id"]]["properties"]
            print(f"  {e['id']}  Key={rich(p['Key'])[:46]!r} Status={sel(p['Status'])} "
                  f"Type={sel(p['Type'])} Source={sel(p['Source'])} "
                  f"Stream={rel(p['Stream'])} Involves={rel(p['Involves'])} "
                  f"Access={sel(p['Access'])} Summary={rich(p['Summary'])[:30]!r}")


main()
