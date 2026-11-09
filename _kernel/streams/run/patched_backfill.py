#!/usr/bin/env python3
"""Logbook backfill: map existing events onto Streams, file what can be filed,
void true duplicates, link people, and clean import residue.

DRY RUN BY DEFAULT. Nothing is written without --apply.

    export NOTION_TOKEN=...            # the LifeOS integration token
    python3 backfill_logbook.py --selftest          # offline classifier test
    python3 backfill_logbook.py                      # dry run: counts + plan.json
    python3 backfill_logbook.py --apply              # write (no Type changes)
    python3 backfill_logbook.py --apply --retype     # also let Type follow Stream.Type

Rules it follows (see the Logbook data-source description):
  * Sealed rows are never read for content and never written.
  * Access is never made less restrictive; it is only filled when empty.
  * A row is Filed only when its stream's requirements are met.
  * Duplicates are set to Void (never deleted): same Key AND same Name AND same Date.
  * Source is set to Legacy where empty: provenance was not recorded.
  * Nothing is guessed: ambiguous titles stay Captured.
  * Long Mind/Interaction/Work titles or summaries that match no stream are listed in
    narrative_candidates.csv for you to review; they are never moved or rewritten.
Idempotent: a checkpoint file records finished pages under a namespaced key.
"""
import argparse
import collections
import json
import re
import sys

import notion_min as nm

NS = "logbook.backfill.v1"
CHECKPOINT = "backfill_checkpoint.json"

# ---- classification ---------------------------------------------------------
SEP = re.compile(r"\s+[-\u2013\u2014=]\s+|\s+w\s+|\s*:\s+|\s+\u2014\s+")
STEM_TO_STREAM = {
    "sleep": "stream-activity-sleep", "nap": "stream-activity-nap",
    "napping": "stream-activity-nap",
    "work": "stream-work-session",
    "socialize": "stream-interaction-socialize", "socialise": "stream-interaction-socialize",
    "socailize": "stream-interaction-socialize", "socializing": "stream-interaction-socialize",
    "meeting": "stream-interaction-meeting",
    "reels": "stream-activity-media-reels", "reel": "stream-activity-media-reels",
    "anime": "stream-activity-media-anime",
    "videos": "stream-activity-media-videos", "video": "stream-activity-media-videos",
    "youtube": "stream-activity-media-videos",
    "series": "stream-activity-media-series", "tv series": "stream-activity-media-series",
    "social media": "stream-activity-media-social",
    "gaming": "stream-activity-gaming",
    "meditation": "stream-mind-meditation", "meditate": "stream-mind-meditation",
    "chores": "stream-activity-chores", "chore": "stream-activity-chores",
    "workout": "stream-activity-workout", "gym": "stream-activity-workout",
    "evening walk": "stream-activity-workout", "walk": "stream-activity-workout",
    "recreation": "stream-activity-recreation", "brain games": "stream-activity-recreation",
    "travel": "stream-activity-travel",
    "study": "stream-work-learning", "studying": "stream-work-learning",
    "learning": "stream-work-learning",
    "lunch": "stream-diet-meal", "dinner": "stream-diet-meal",
    "breakfast": "stream-diet-meal", "meal": "stream-diet-meal",
}
MONEY = {"expense": "stream-money-expense", "income": "stream-money-income",
         "transfer": "stream-money-transfer"}


def stem(name):
    n = name.strip().lower()
    return SEP.split(n, maxsplit=1)[0].strip()


def classify(typ, subtype, name):
    """Return a stream Key or None. Conservative: None means leave it Captured."""
    n = name.strip()
    low = n.lower()
    if typ == "Money":
        if subtype in MONEY:
            return MONEY[subtype]
        return "stream-money-runway" if "runway" in low else None
    if typ == "Activity":
        return STEM_TO_STREAM.get(stem(n))
    if typ == "Diet":
        return "stream-diet-meal" if low.startswith("meal") else None
    if typ == "Work":
        return "stream-work-ship"
    if typ == "Mind":
        return "stream-mind-dream" if low.startswith("dream") else None
    if typ == "System":
        return "stream-system-sleep-session" if "sleep-session" in low or "sleep session" in low else None
    return None


SELFTEST = [
    ("Activity", None, "Work - File Management and EA Dev", "stream-work-session"),
    ("Activity", None, "Work = Start Up", "stream-work-session"),
    ("Activity", None, "Workout", "stream-activity-workout"),
    ("Activity", None, "Socailize w Family", "stream-interaction-socialize"),
    ("Activity", None, "Gaming w Konark", "stream-activity-gaming"),
    ("Activity", None, "Reels and Anime", None),
    ("Activity", None, "Anime and Reels", None),
    ("Activity", None, "Meditate", "stream-mind-meditation"),
    ("Activity", None, "Social Media", "stream-activity-media-social"),
    ("Activity", None, "Youtube", "stream-activity-media-videos"),
    ("Activity", None, "Lunch", "stream-diet-meal"),
    ("Activity", None, "2026-08-11-sedentary-block-002", None),
    ("Money", "expense", "Travel | -80", "stream-money-expense"),
    ("Money", "transfer", "Wallet | 500", "stream-money-transfer"),
    ("Money", None, "Weekly Financial Runway Review", "stream-money-runway"),
    ("Diet", None, "meal \u2014 coffee", "stream-diet-meal"),
    ("Mind", None, "Dream: a verbal conflict", "stream-mind-dream"),
    ("Interaction", None, "Met Chandni at Spectrum", None),
]


def selftest():
    bad = 0
    for typ, sub, name, want in SELFTEST:
        got = classify(typ, sub, name)
        flag = "ok " if got == want else "BAD"
        bad += got != want
        print(f"{flag} {typ:11} {name!r:42} -> {got}")
    print("selftest:", "FAILED" if bad else "passed")
    return 1 if bad else 0


# ---- helpers ----------------------------------------------------------------
def load_streams():
    schema = {}
    for pg in nm.query_all(nm.STREAMS):
        p = pg["properties"]
        key = nm.rich(p["Key"])
        schema[key] = {
            "id": pg["id"], "type": nm.select(p["Type"]), "shape": nm.select(p["Shape"]),
            "unit": nm.select(p["Unit"]), "access": nm.select(p["Access"]),
            "area": nm.rel(p["Default Area"]),
            "needs_involves": p["Needs Involves"]["checkbox"],
            "status": nm.select(p["Status"]),
        }
    return schema


def load_atlas():
    """People are matched by unique first name or full name; every other Atlas row
    (community, organization, place) only by its full name as a whole phrase."""
    firsts, phrases = collections.defaultdict(list), {}
    for pg in nm.query_all(nm.ATLAS):
        p = pg["properties"]
        name = nm.title(p["Name"]).strip()
        if not name:
            continue
        phrases[name.lower()] = pg["id"]
        if nm.select(p["Type"]) == "Person":
            firsts[name.split()[0].lower()].append(pg["id"])
    return firsts, phrases


def find_involves(name, firsts, phrases, skip=()):
    """Atlas ids named in a short title, or None. Ambiguity means: guess nothing."""
    low = name.lower()
    ids = []
    for phrase, pid in phrases.items():
        if phrase in skip:
            continue
        if re.search(r"\b" + re.escape(phrase) + r"\b", low) and pid not in ids:
            ids.append(pid)
    for tok in re.findall(r"[a-z][a-z'\-]+", low):
        if tok in skip or tok not in firsts:
            continue
        if len(firsts[tok]) != 1:
            return None                          # two people share this first name
        if firsts[tok][0] not in ids:
            ids.append(firsts[tok][0])
    return ids or None


def load_checkpoint():
    try:
        return set(json.load(open(CHECKPOINT)))
    except FileNotFoundError:
        return set()


def save_checkpoint(done):
    json.dump(sorted(done), open(CHECKPOINT, "w"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--retype", action="store_true",
                    help="let Type follow Stream.Type (e.g. Activity 'Work - ...' -> Work)")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="stop after N writes (for a trial run)")
    ap.add_argument("--self-names", default="ishan",
                    help="comma-separated names that mean the owner and must never become Involves")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())

    skip = {x.strip().lower() for x in a.self_names.split(",") if x.strip()}
    streams = load_streams()
    firsts, phrases = load_atlas()
    rows = nm.query_all(nm.LOGBOOK)
    print(f"read {len(rows)} logbook rows, {len(streams)} streams")

    # duplicates: same Key + Name + Date start; keep the earliest-created
    groups = collections.defaultdict(list)
    for r in rows:
        p = r["properties"]
        if nm.select(p["Access"]) == "Sealed":
            continue
        k = nm.rich(p["Key"])
        d = (nm.date(p["Date"]) or {}).get("start")
        if k:
            groups[(k, nm.title(p["Name"]).strip(), d, nm.rich(p["Summary"]))].append(r)
    void_ids = set()
    for g in groups.values():
        if len(g) > 1:
            g.sort(key=lambda r: r["created_time"])
            void_ids.update(r["id"] for r in g[1:])

    plan, stats, narrative = [], collections.Counter(), []
    for r in rows:
        p = r["properties"]
        if nm.select(p["Access"]) == "Sealed":
            stats["skipped_sealed"] += 1
            continue
        props, rid = {}, r["id"]
        name = nm.title(p["Name"]).strip()
        typ, sub = nm.select(p["Type"]), nm.rich(p["Subtype"]) or None
        status = nm.select(p["Status"])

        if rid in void_ids:
            if status != "Void":
                props["Status"] = {"status": {"name": "Void"}}
                stats["void_duplicate"] += 1
            if props:
                plan.append((rid, props))
            continue
        if status == "Void":
            continue

        if not nm.select(p["Source"]):
            props["Source"] = {"select": {"name": "Legacy"}}
            stats["source_legacy"] += 1

        summ = nm.rich(p["Summary"])
        if "<!--" in summ:
            clean = re.sub(r"<!--.*?-->", "", summ, flags=re.S).strip()
            props["Summary"] = {"rich_text": [{"text": {"content": clean}}] if clean else []}
            summ = clean
            stats["summary_marker_stripped"] += 1
        if summ and summ == name:
            props["Summary"] = {"rich_text": []}
            stats["summary_blanked_equals_name"] += 1

        key = classify(typ, sub, name)
        stream_ids = nm.rel(p["Stream"])
        if key and key in streams and not stream_ids:
            s = streams[key]
            new_type = s["type"]
            if new_type != typ and not a.retype:
                stats["needs_retype_skipped"] += 1
            else:
                props["Stream"] = nm.rel_payload([s["id"]])
                if new_type != typ:
                    props["Type"] = {"select": {"name": new_type}}
                    stats["retyped"] += 1
                if s["unit"] and not nm.select(p["Unit"]):
                    props["Unit"] = {"select": {"name": s["unit"]}}
                if s["area"] and not nm.rel(p["Area"]):
                    props["Area"] = nm.rel_payload(s["area"][:1])
                if s["access"] and not nm.select(p["Access"]):
                    props["Access"] = {"select": {"name": s["access"]}}
                involves = nm.rel(p["Involves"])
                if not involves and (s["needs_involves"] or key == "stream-activity-gaming"):
                    found = find_involves(name, firsts, phrases, skip)
                    if found:
                        props["Involves"] = nm.rel_payload(found)
                        involves = found
                        stats["involves_linked"] += 1
                d = nm.date(p["Date"]) or {}
                ok = True
                if s["shape"] == "Interval" and not d.get("end"):
                    ok = False
                if s["needs_involves"] and not involves:
                    ok = False
                if s["status"] != "Active":
                    ok = False
                if ok:
                    props["Status"] = {"status": {"name": "Filed"}}
                    stats["filed"] += 1
                else:
                    stats["stream_set_not_filed"] += 1
                stats["stream:" + key] += 1
        elif not key:
            stats["unclassified_left_captured"] += 1
            if typ in ("Mind", "Interaction", "Work") and (len(name) > 120 or len(summ) > 160):
                narrative.append((rid, typ, (nm.date(p["Date"]) or {}).get("start"), name[:200], len(summ)))

        if props:
            plan.append((rid, props))

    print("\nplan:")
    for k, v in sorted(stats.items()):
        print(f"  {k:42} {v}")
    print(f"  {'pages to write':42} {len(plan)}")
    json.dump([{"id": i, "properties": pr} for i, pr in plan], open("plan.json", "w"))
    import csv
    with open("narrative_candidates.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["page_id", "type", "date", "name", "summary_len"])
        w.writerows(narrative)
    print(f"  {'narrative candidates (review, never moved)':42} {len(narrative)}")
    print("wrote plan.json")

    if not a.apply:
        print("\ndry run: nothing written. Re-run with --apply.")
        return
    done, n = load_checkpoint(), 0
    for rid, props in plan:
        ck = f"{NS}:{rid}"
        if ck in done:
            continue
        nm.patch_page(rid, props)
        done.add(ck)
        n += 1
        if n % 50 == 0:
            save_checkpoint(done)
            print(f"  wrote {n}/{len(plan)}")
        if a.limit and n >= a.limit:
            break
    save_checkpoint(done)
    print(f"done: {n} pages written")


if __name__ == "__main__":
    main()
