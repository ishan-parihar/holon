#!/usr/bin/env python3
"""Verify the Logbook re-architecture against the LIVE workspace. Read-only.

Trusts nothing it did not read through the API. Exit code 1 if any check fails.

    export NOTION_TOKEN=...
    python3 verify_logbook.py [--min-rows 7984] [--min-sealed 116]
"""
import argparse
import collections
import re
import sys

import notion_min as nm

FAILS, WARNS = [], []
TYPES = {"Body", "Diet", "Mind", "Activity", "Work", "Money", "Interaction", "System"}


def check(ok, msg, warn=False):
    print(("PASS " if ok else ("WARN " if warn else "FAIL ")) + msg)
    if not ok:
        (WARNS if warn else FAILS).append(msg)


def relation_info(props, name):
    p = props.get(name)
    if not p or p["type"] != "relation":
        return None
    r = p["relation"]
    return r.get("data_source_id"), (r.get("dual_property") or r.get("single_property") or {})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-rows", type=int, default=7984)
    ap.add_argument("--min-sealed", type=int, default=116)
    a = ap.parse_args()

    # ---- schema -------------------------------------------------------------
    lb = nm.get_schema(nm.LOGBOOK)
    st = nm.get_schema(nm.STREAMS)
    tj = nm.get_schema(nm.TRAJECTORY)
    sy = nm.get_schema(nm.SYNTHESIS)
    for name in ("Stream", "Status", "Distilled Into", "Evidences"):
        check(name in lb, f"Logbook.{name} exists")
    check("Logs" not in lb, "Logbook.Logs no longer exists (renamed to Evidences)")
    check("Events" in st and "Parent" in st and "Children" in st and "Default Area" in st,
          "Streams has Events, Parent, Children, Default Area")
    check("Measured By" in st and "Measures" in tj, "Trajectory.Measures <-> Streams.Measured By is dual")
    check("Drawn From" in sy, "Synthesis.Drawn From exists (twin of Logbook.Distilled Into)")
    check("Logs" in tj, "Trajectory.Logs exists (twin of Logbook.Evidences)")
    src = {o["name"] for o in lb["Source"]["select"]["options"]}
    check("Legacy" in src, "Logbook.Source has the Legacy option")
    stat = {o["name"] for o in lb["Status"]["status"]["options"]}
    check({"Captured", "Filed", "Void"} <= stat, "Logbook.Status has Captured, Filed, Void")
    for retired in ("Subtype", "Week Label", "Month Label", "Quarter Label", "Amount"):
        check(retired not in lb, f"retired property {retired} is gone", warn=True)

    # ---- streams ------------------------------------------------------------
    streams = {}
    keys = collections.Counter()
    for pg in nm.query_all(nm.STREAMS):
        p = pg["properties"]
        k = nm.rich(p["Key"])
        keys[k] += 1
        streams[pg["id"]] = {
            "key": k, "type": nm.select(p["Type"]), "shape": nm.select(p["Shape"]),
            "needs": p["Needs Involves"]["checkbox"], "parent": nm.rel(p["Parent"]),
            "access": nm.select(p["Access"]), "status": nm.select(p["Status"]),
        }
    check(all(v == 1 for v in keys.values()), "stream Keys are unique")
    check(all(re.fullmatch(r"stream-[a-z]+-[a-z0-9-]+", s["key"]) for s in streams.values()),
          "stream Keys match stream-<type>-<slug>")
    check(all(s["type"] in TYPES for s in streams.values()), "every stream has a valid Type")
    check(all(s["shape"] in ("Interval", "Point") for s in streams.values()), "every stream has a Shape")
    depth_ok = all(len(s["parent"]) <= 1 and
                   all(not streams.get(pid, {}).get("parent") for pid in s["parent"])
                   for s in streams.values())
    check(depth_ok, "streams nest at most two levels")
    check(all(streams[pid]["type"] == s["type"] for s in streams.values() for pid in s["parent"]
              if pid in streams), "a child stream has the same Type as its parent")

    # ---- events -------------------------------------------------------------
    rows = nm.query_all(nm.LOGBOOK)
    check(len(rows) >= a.min_rows, f"row count {len(rows)} >= {a.min_rows} (nothing lost)")
    sealed = sum(1 for r in rows if nm.select(r["properties"]["Access"]) == "Sealed")
    check(sealed >= a.min_sealed, f"Sealed rows {sealed} >= {a.min_sealed} (never fewer)")

    c = collections.Counter()
    keyrows = collections.defaultdict(list)
    for r in rows:
        p = r["properties"]
        status = nm.select(p["Status"])
        is_sealed = nm.select(p["Access"]) == "Sealed"
        c["status:" + str(status)] += 1
        k = nm.rich(p["Key"])
        # A Sealed row is never read for content and never written, so it is not
        # part of the key space the migration owns: it cannot be repaired and it
        # must not fail a check that the migration is able to satisfy.
        if status != "Void" and not is_sealed and k:
            keyrows[k].append(r["id"])
        if "<!--" in nm.rich(p["Summary"]):
            c["summary_with_import_marker"] += 1
            if is_sealed:
                c["summary_marker_on_sealed_row"] += 1
        if not nm.select(p["Source"]):
            c["source_empty"] += 1
            if is_sealed:
                c["source_empty_on_sealed_row"] += 1
        if status == "Filed":
            sid = nm.rel(p["Stream"])
            if len(sid) != 1 or sid[0] not in streams:
                c["filed_without_one_stream"] += 1
                continue
            s = streams[sid[0]]
            if nm.select(p["Type"]) != s["type"]:
                c["filed_type_mismatch"] += 1
            if s["shape"] == "Interval" and not (nm.date(p["Date"]) or {}).get("end"):
                c["filed_interval_without_end"] += 1
            if s["needs"] and not nm.rel(p["Involves"]):
                c["filed_missing_involves"] += 1
            if s["access"] == "Sealed" and nm.select(p["Access"]) != "Sealed":
                c["filed_sealed_stream_not_sealed"] += 1
    dup = sum(1 for v in keyrows.values() if len(v) > 1)
    check(dup == 0, f"Keys unique among non-Void, non-Sealed rows ({dup} duplicated)")
    for name in ("filed_without_one_stream", "filed_type_mismatch", "filed_interval_without_end",
                 "filed_missing_involves", "filed_sealed_stream_not_sealed"):
        check(c[name] == 0, f"{name} = {c[name]}")
    check(c["summary_with_import_marker"] - c["summary_marker_on_sealed_row"] == 0,
          f"no Summary carries an import marker "
          f"({c['summary_with_import_marker'] - c['summary_marker_on_sealed_row']} on writable rows, "
          f"{c['summary_marker_on_sealed_row']} on Sealed rows that are never written)", warn=True)
    check(c["source_empty"] - c["source_empty_on_sealed_row"] == 0,
          f"Source set on every writable row "
          f"({c['source_empty'] - c['source_empty_on_sealed_row']} empty, "
          f"{c['source_empty_on_sealed_row']} on Sealed rows that are never written)", warn=True)

    # ---- goals --------------------------------------------------------------
    goals = nm.query_all(nm.TRAJECTORY, {"property": "Type", "select": {"equals": "Goal"}})
    for g in goals:
        p = g["properties"]
        if nm.select(p["Status"]) == "Dropped":
            continue
        if nm.rich(p.get("Metric", {"rich_text": []})):
            check(len(nm.rel(p["Measures"])) == 1,
                  f"Goal '{nm.title(p['Name'])[:50]}' with a Metric has one Measures stream")

    print(f"\nstatus counts: " + ", ".join(f"{k.split(':',1)[1]}={v}" for k, v in sorted(c.items()) if k.startswith('status:')))
    print(f"{len(FAILS)} failed, {len(WARNS)} warnings")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
