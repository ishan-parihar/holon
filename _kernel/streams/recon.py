#!/usr/bin/env python3
"""Read-only live recon of the Life-OS workspace.

Uses the LifeOS integration token, which the `ntn` CLI already holds. The token
is read from the keychain via `ntn auth token` and never written to disk or
printed. Falls back to $NOTION_TOKEN if it is already exported.
"""
import collections
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.notion.com/v1"
VERSION = "2025-09-03"
MIN_INTERVAL = 0.34

DS = {
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Streams": "cdda13f1-515e-447d-8877-3b2d68dc07a4",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Areas": "822de34f-...",
}

_last = 0.0


def token():
    t = os.environ.get("NOTION_TOKEN")
    if t:
        return t
    out = subprocess.run(["ntn", "auth", "token"], capture_output=True, text=True, timeout=60)
    t = out.stdout.strip()
    if not t:
        raise SystemExit("no token: set NOTION_TOKEN or run `ntn auth token`")
    return t


TOK = token()


def _call(method, path, body=None, retries=6):
    global _last
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(retries):
        wait = MIN_INTERVAL - (time.time() - _last)
        if wait > 0:
            time.sleep(wait)
        _last = time.time()
        req = urllib.request.Request(
            API + path, data=data, method=method,
            headers={"Authorization": f"Bearer {TOK}",
                     "Notion-Version": VERSION,
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(float(e.headers.get("Retry-After", "2")) + 0.5)
                continue
            if e.code >= 500 and attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise SystemExit(f"{method} {path} -> {e.code}: {e.read().decode()[:400]}")
    raise SystemExit(f"{method} {path}: out of retries")


def query_all(ds_id, filter_=None):
    out, cursor = [], None
    while True:
        body = {"page_size": 100}
        if filter_:
            body["filter"] = filter_
        if cursor:
            body["start_cursor"] = cursor
        res = _call("POST", f"/data_sources/{ds_id}/query", body)
        out += res["results"]
        if not res.get("has_more"):
            return out
        cursor = res["next_cursor"]


def schema(ds):
    d = _call("GET", f"/data_sources/{ds}")
    return d.get("properties", {}), d.get("description", [])


def desc_text(arr):
    return "".join(x.get("plain_text", "") for x in arr or [])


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
    what = sys.argv[1] if len(sys.argv) > 1 else "schema"

    if what == "schema":
        for name in ("Logbook", "Streams", "Trajectory", "Synthesis", "Atlas"):
            props, desc = schema(DS[name])
            print(f"\n### {name}  ({len(props)} properties)")
            print("    desc:", desc_text(desc)[:500])
            for k, v in sorted(props.items()):
                t = v.get("type")
                extra = ""
                if t == "select":
                    extra = " | ".join(o["name"] for o in v["select"]["options"])
                elif t == "status":
                    extra = " | ".join(o["name"] for o in v["status"]["options"])
                elif t == "relation":
                    extra = json.dumps(v["relation"])[:260]
                elif t == "formula":
                    extra = str(v["formula"])[:120]
                print(f"  {k:16} {t:12} {extra}")

    elif what == "streams":
        rows = query_all(DS["Streams"])
        print("streams rows:", len(rows))
        for r in sorted(rows, key=lambda r: rich(r["properties"]["Key"])):
            p = r["properties"]
            print(f"  {rich(p['Key']):34} id={r['id']}")
            print(f"      Type={sel(p.get('Type',{}))} Shape={sel(p.get('Shape',{}))} "
                  f"Unit={sel(p.get('Unit',{}))} Access={sel(p.get('Access',{}))} "
                  f"Status={sel(p.get('Status',{}))} Needs={p.get('Needs Involves',{}).get('checkbox')} "
                  f"Area={rel(p.get('Default Area',{}))} Parent={rel(p.get('Parent',{}))} "
                  f"MeasuredBy={rel(p.get('Measured By',{}))}")

    elif what == "logbook-state":
        rows = query_all(DS["Logbook"])
        print("logbook rows:", len(rows))
        c = collections.Counter()
        keyed = collections.defaultdict(list)
        for r in rows:
            p = r["properties"]
            st = sel(p.get("Status", {}))
            c["status:" + str(st)] += 1
            c["type:" + str(sel(p.get("Type", {})))] += 1
            c["access:" + str(sel(p.get("Access", {})))] += 1
            c["source:" + str(sel(p.get("Source", {})))] += 1
            c["has_stream" if rel(p.get("Stream", {})) else "no_stream"] += 1
            if rel(p.get("Evidences", {})):
                c["has_evidences"] += 1
            if rel(p.get("Distilled Into", {})):
                c["has_distilled_into"] += 1
            if rich(p.get("Summary", {})):
                c["has_summary"] += 1
            if rich(p.get("Subtype", {})):
                c["has_subtype"] += 1
            if p.get("Value", {}).get("number") is not None:
                c["has_value"] += 1
            if p.get("Unit", {}).get("select"):
                c["has_unit"] += 1
            k = rich(p.get("Key", {}))
            if k and st != "Void":
                keyed[k].append(r["id"])
        for k in sorted(c):
            print(f"  {k:28} {c[k]}")
        dups = {k: v for k, v in keyed.items() if len(v) > 1}
        print("  duplicate non-void keys:", len(dups))
        json.dump({"rows": len(rows), "dupkeys": dups},
                  open("logbook_state.json", "w"), indent=1)

    elif what == "trajectory":
        rows = query_all(DS["Trajectory"])
        c = collections.Counter()
        for r in rows:
            p = r["properties"]
            c["status:" + str(sel(p.get("Status", {})))] += 1
            if rel(p.get("Measures", {})):
                c["has_measures"] += 1
            if rel(p.get("Logs", {})):
                c["has_logs"] += 1
            if rich(p.get("Metric", {})):
                c["has_metric"] += 1
        print("trajectory rows:", len(rows))
        for k in sorted(c):
            print(f"  {k:28} {c[k]}")

    elif what == "synthesis":
        rows = query_all(DS["Synthesis"])
        c = collections.Counter()
        for r in rows:
            p = r["properties"]
            c["status:" + str(sel(p.get("Status", {})))] += 1
            if rel(p.get("Drawn From", {})):
                c["has_drawn_from"] += 1
        print("synthesis rows:", len(rows))
        for k in sorted(c):
            print(f"  {k:28} {c[k]}")

    elif what == "atlas":
        rows = query_all(DS["Atlas"])
        print("atlas rows:", len(rows))
        people = []
        for r in rows:
            p = r["properties"]
            t = sel(p.get("Type", {}))
            if t == "Person":
                people.append((title(p.get("Name", {})), r["id"]))
        print("people:", len(people))
        for n, i in sorted(people):
            print(f"  {n:34} {i}")

    elif what == "cache":
        # cache the Logbook for offline analysis
        rows = query_all(DS["Logbook"])
        json.dump(rows, open("logbook_rows.json", "w"))
        print("cached logbook rows:", len(rows))



if __name__ == "__main__":
    main()
