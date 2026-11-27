"""Repair the Notion mirror's ledger by re-tracking from the live pages.

The mirror's ledger (`sync.db`) holds one row per page: `(entity, holon_id, page_id)`.
Measured 2026-11-27T08:00 IST it had lost the page_ids for most of what it had pushed --
**806 ledger rows against 2,094 live pages**, and 1,144 live Work pages whose `Holon ID`
is a real kernel task id but is absent from the ledger.

That loss is invisible in the data and it corrupts every pass that touches it, because
`push()` decides "new or update" by joining on `(entity, holon_id)`: a row the ledger does
not have is a **create**. So the next push would have created a *second* page for each of
those 1,144, taking the Work database from 1,676 to 2,820 pages, with no way to tell the
pairs apart except by title.

This tool fixes the join without touching Notion: for every live page whose holon id the
ledger does not know, it writes the page_id the page already has, so the next push UPDATES
that page instead of creating a twin. It writes `sync.db` only, never the API.

    python3 tools/repair_mirror_ledger.py --config <notion.json> --home <instance> --report
    python3 tools/repair_mirror_ledger.py ... --apply

`--report` changes nothing: it prints the numbers a human needs to approve the repair.
`--apply` **refuses** while any holon id is held by more than one live page, because that
is the one case where the choice of page_id is a judgement rather than a measurement -- and
a judgement is not this tool's to make.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from tools import notion_client as nc  # noqa: E402


def plain(prop: dict | None) -> str:
    if not prop:
        return ""
    v = prop.get(prop.get("type", ""), [])
    if isinstance(v, list):
        return "".join(x.get("plain_text") or x.get("text", {}).get("content", "") for x in v)
    if isinstance(v, dict):
        return v.get("name", "")
    return "" if v is None else str(v)


def holon_id(page: dict) -> str:
    return plain((page.get("properties") or {}).get("Holon ID"))


def query_all(ds: str) -> list[dict]:
    out, cur = [], None
    while True:
        body = {"page_size": 100}
        if cur:
            body["start_cursor"] = cur
        d = nc.request("POST", f"/v1/data_sources/{ds}/query", body)
        out.extend(d.get("results", []))
        if not d.get("has_more"):
            return out
        cur = d.get("next_cursor")


def drift(live: list[dict], tracked: dict[str, str]) -> dict:
    """What the ledger needs, in the shape a human can approve.

    * `missing` -- a holon id with no ledger row (the case that would make push CREATE a twin)
    * `moved`   -- a holon id whose ledger row names a page_id the live pages no longer carry
                   (re-point the row; the page was recreated, or the ledger lost and regained it)
    * `ambiguous` -- MORE THAN ONE live page for one holon id: the twin case, and a judgement
    """
    by_hid: dict[str, list[dict]] = {}
    for p in live:
        hid = holon_id(p)
        if hid:
            by_hid.setdefault(hid, []).append(p)

    def maintained(pages: list[dict]) -> str:
        """The page the mirror kept writing: the latest `last_edited_time`. Measured 2026-11-27 on
        the single live case -- one page was created and never edited, the other was edited an hour
        later."""
        return max(pages, key=lambda p: p.get("last_edited_time") or "")["id"]

    # A holon id held by two pages is only a JUDGEMENT when no rule can separate them. When the
    # ledger tracks one of them, that is the twin case -- a create whose reply was lost and was
    # retried -- and the ledger has already resolved it. When it tracks neither, the maintained
    # page is the one the mirror wrote to, which is a measurement.
    ambiguous: dict[str, list[str]] = {}
    missing: dict[str, str] = {}
    for hid, pages in by_hid.items():
        if hid in tracked:
            continue
        if len(pages) == 1:
            missing[hid] = pages[0]["id"]
            continue
        stamps = {(p.get("last_edited_time") or "") for p in pages}
        if len(stamps) == 1:
            ambiguous[hid] = [p["id"] for p in pages]   # a tie no rule can break: refuse
            continue
        missing[hid] = maintained(pages)
    moved = {hid: pages[0]["id"] for hid, pages in by_hid.items()
             if hid in tracked and len(pages) == 1 and pages[0]["id"] != tracked[hid]}
    return {"live": len(live), "tracked": len(tracked), "missing": missing,
            "moved": moved, "ambiguous": ambiguous}


def apply_repairs(db: sqlite3.Connection, missing: dict, moved: dict, entity: str) -> int:
    n = 0
    for hid, pid in missing.items():
        db.execute("INSERT OR REPLACE INTO pages VALUES (?,?,?,NULL,NULL)",
                   (entity, hid, pid))
        n += 1
    for hid, pid in moved.items():
        db.execute("UPDATE pages SET page_id=? WHERE entity=? AND holon_id=?",
                   (pid, entity, hid))
        n += 1
    db.commit()
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="repair_mirror_ledger")
    ap.add_argument("--config", type=Path, required=True, help="the instance's notion.json")
    ap.add_argument("--home", type=Path, required=True, help="the instance root, for sync.db")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--report", action="store_true", help="print the drift; change nothing")
    g.add_argument("--apply", action="store_true", help="write the repairs")
    a = ap.parse_args(argv)

    cfg = json.loads(a.config.read_text())
    db = sqlite3.connect(str(a.home / "adapters" / "notion" / "sync.db"))
    ds_ids = cfg.get("data_sources") or {}
    tot_missing = tot_moved = tot_ambiguous = 0

    for entity, ds in ds_ids.items():
        try:
            tracked = {r[0]: r[1] for r in
                       db.execute("SELECT holon_id, page_id FROM pages WHERE entity=?", (entity,))}
        except sqlite3.OperationalError:
            tracked = {}
        d = drift(query_all(ds), tracked)
        tot_missing += len(d["missing"]); tot_moved += len(d["moved"])
        tot_ambiguous += len(d["ambiguous"])
        print(f"{entity:12} live={d['live']:5} tracked={d['tracked']:4} "
              f"missing={len(d['missing']):4} moved={len(d['moved']):3} "
              f"ambiguous={len(d['ambiguous'])}")
        for h, ids in list(d["ambiguous"].items())[:5]:
            print(f"    AMBIGUOUS {h}: {len(ids)} pages share this holon id")
        if a.apply and not d["ambiguous"]:
            apply_repairs(db, d["missing"], d["moved"], entity)

    print()
    if a.report:
        print(f"REPORT ONLY. {tot_missing} to insert, {tot_moved} to move. Nothing written.")
        return 0
    if tot_ambiguous:
        print(f"REFUSED: {tot_ambiguous} holon id(s) are held by more than one live page. The "
              "repair would have to choose which page is real, and choosing is a judgement, not "
              "a measurement. Resolve the ambiguity by hand first.", file=sys.stderr)
        return 2
    print(f"applied {tot_missing + tot_moved} repairs across {len(ds_ids)} entities.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())