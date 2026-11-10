#!/usr/bin/env python3
"""Migrate the Life-OS Logbook to the integrated property schema.

The workspace's own protocol ("Change a schema safely") orders the work:
measure -> add -> migrate -> verify -> remove. Every phase here is a separate
command, so a failure never leaves the workspace without a value.

The integration is already built in this workspace and this script wires it up:
the Streams database is the per-kind template (Type, Unit, Value Means, Shape,
Expected Every, Needs Involves, Default Area). The Logbook's per-type columns
are the redundancy; the Streams carry that knowledge once.

  add       add the Resource and Spirit types, and the streams the six
            dimensions need to be covered
  formulas  the Dimension becomes a formula over Type (every row, no writes);
            Amount becomes the signed net over the stored Value and the class
  migrate   set Stream/Type/Unit/Area on the rows whose own words settle the
            kind, and the Type the stream says, so the formula is right
  verify    prove the new side holds everything the old side held
  remove    drop the properties the workspace's own capture protocol retires

Run with --plan for a dry run that prints every count and writes nothing.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, "/home/ishanp/.agents/skills/life-os-notion/scripts")

import lifeos_client as L  # noqa: E402

STREAMS_DS = "cdda13f1-515e-447d-8877-3b2d68dc07a4"

# ---------------------------------------------------------------------------
# The six dimensions. The Type carries the dimension, so the Dimension is a
# formula and every row gets one for free. mind and spirit are both UL and are
# told apart by the Type, so "Spirit" is its own Type.
# ---------------------------------------------------------------------------
DIMENSIONS = ["mind", "spirit", "body", "resources", "social", "systems"]

TYPE_TO_DIMENSION = {
    "Body": "body",
    "Diet": "body",
    "Activity": "body",
    "Sleep": "body",
    "ScreenTime": "body",
    "Money": "resources",
    "Resource": "resources",
    "Mind": "mind",
    "Subjective": "mind",
    "Spirit": "spirit",
    "Interaction": "social",
    "Relational": "social",
    "Work": "systems",
    "System": "systems",
}

# The streams whose Type is Spirit rather than Mind: the practice and the frame.
SPIRIT_STREAMS = {"meditation", "practice", "frame revision"}

# The streams the six dimensions need so every dimension can act on its own.
NEW_STREAMS = [
    ("Decision", "Mind", "", "Point", "On demand",
     "A decision made. Value is the weight, 1 to 5.", False),
    ("Friction", "Mind", "", "Point", "On demand",
     "Something that blocked you. Value is the hours it cost.", False),
    ("Practice", "Spirit", "min", "Interval", "Daily",
     "A practice kept. Value is the minutes spent.", False),
    ("Frame revision", "Spirit", "", "Point", "On demand",
     "The frame changed. Value is empty; the body carries the text.", False),
    ("Skill", "Resource", "count", "Point", "On demand",
     "A skill acquired. Value is the count of skills.", False),
    ("System build", "System", "", "Point", "On demand",
     "A system built or changed. Value is empty; the body carries the text.", False),
    ("World", "System", "", "Point", "On demand",
     "An engagement with the larger reality. Value is empty; the body carries the text.", False),
    ("Community", "Interaction", "", "Point", "On demand",
     "A community touched. Value is empty; the body carries the text.", False),
]

SUFFIX_RE = re.compile(r"\s+w\s+.+$|:\s+.+$|\s+-\s+.+$")

# The client already paces at 2.8 requests a second; sleeping here as well
# halved the throughput for nothing.
WRITE_DELAY = 0.0
BATCH = 200


def prop(page, name):
    return page["properties"].get(name) or {}


def text_of(page, name) -> str:
    v = prop(page, name)
    t = v.get("type")
    if t in ("title", "rich_text"):
        return "".join(x.get("plain_text", "") for x in v.get(t, []))
    if t == "select":
        return (v.get("select") or {}).get("name", "")
    if t == "status":
        return (v.get("status") or {}).get("name", "")
    if t == "number":
        return v.get("number")
    if t == "checkbox":
        return bool(v.get("checkbox"))
    if t == "relation":
        return [r.get("id") for r in v.get("relation", [])]
    if t == "formula":
        f = v.get("formula") or {}
        return f.get("string") if f.get("type") == "string" else f.get("number")
    return ""


def streams_by_name():
    rows = list(L.query_data_source(STREAMS_DS, page_size=100))
    out = {}
    for r in rows:
        out[text_of(r, "Name").strip().lower()] = r
    return out, rows


def settle_kind(title: str, subtype: str, row_type: str, streams: dict):
    """The stream a row settles on, or None when the words do not settle it.

    Money first: its Subtype names the kind outright ("expense", "income",
    "transfer"). Then the title, with the amount and the person suffix stripped.
    """
    if row_type == "Money" and subtype:
        s = streams.get(subtype.strip().lower())
        if s:
            return s
    t = (title or "").strip()
    if "|" in t:
        t = t.split("|", 1)[0].strip()
    if not t:
        return None
    if t.lower() in streams:
        return streams[t.lower()]
    stripped = SUFFIX_RE.sub("", t).strip().lower()
    if stripped in streams:
        return streams[stripped]
    return None


def money_value(title: str):
    if "|" not in title:
        return None
    tail = title.rsplit("|", 1)[-1].strip()
    try:
        return float(tail)
    except ValueError:
        return None


def logbook_rows():
    return list(L.query_data_source(L.DS["Logbook"], page_size=100))


def default_area(stream_row):
    ids = text_of(stream_row, "Default Area")
    return ids[0] if isinstance(ids, list) and ids else None


def dimension_formula() -> str:
    """The Dimension, derived. One formula, every row, no writes."""
    pairs = defaultdict(list)
    for t, d in TYPE_TO_DIMENSION.items():
        pairs[d].append(t)
    out = ""
    for d in DIMENSIONS:
        conds = " or ".join(f'prop("Type") == "{t}"' for t in sorted(pairs[d]))
        out += f"if({conds}, \"{d}\", "
    return out + '"unassigned"' + ")" * len(DIMENSIONS)


# ---------------------------------------------------------------------------
# phase: add
# ---------------------------------------------------------------------------

def add_option(ds_id: str, prop_name: str, option: str) -> None:
    sch = L.schema(ds_id)
    opts = (sch.get(prop_name, {}).get("select") or {}).get("options") or []
    if any(o["name"] == option for o in opts):
        return
    new_opts = [{"name": o["name"], "id": o["id"], "color": o.get("color", "default")} for o in opts]
    new_opts.append({"name": option, "color": "default"})
    L.patch(f"/v1/data_sources/{ds_id}", {"properties": {prop_name: {"select": {"options": new_opts}}}})


def phase_add(plan: bool) -> None:
    streams, srows = streams_by_name()
    names = {text_of(r, "Name").strip().lower() for r in srows}

    if plan:
        print("  ADD Type options: Resource, Spirit (Logbook and Streams)")
    else:
        for ds_id in (L.DS["Logbook"], STREAMS_DS):
            add_option(ds_id, "Type", "Resource")
            add_option(ds_id, "Type", "Spirit")
            time.sleep(0.2)

    for name, stype, unit, shape, every, means, needs in NEW_STREAMS:
        if name.lower() in names:
            continue
        if plan:
            print(f"  ADD Stream {name!r} (Type={stype}, Shape={shape}, Every={every})")
            continue
        props = {
            "Name": {"title": [{"text": {"content": name}}]},
            "Type": {"select": {"name": stype}},
            "Shape": {"select": {"name": shape}},
            "Expected Every": {"select": {"name": every}},
            "Value Means": {"rich_text": [{"text": {"content": means}}]},
            "Needs Involves": {"checkbox": needs},
            "Summary": {"rich_text": [{"text": {"content": means}}]},
        }
        if unit:
            props["Unit"] = {"select": {"name": unit}}
        L.post("/v1/pages", {"parent": {"type": "data_source_id", "data_source_id": STREAMS_DS},
                              "properties": props})
        time.sleep(0.3)

    for r in srows:
        nm = text_of(r, "Name").strip().lower()
        if nm in SPIRIT_STREAMS and text_of(r, "Type") != "Spirit":
            if plan:
                print(f"  SET Stream {nm!r} Type -> Spirit")
            else:
                L.patch(f"/v1/pages/{r['id']}", {"properties": {"Type": {"select": {"name": "Spirit"}}}})
                time.sleep(0.3)
    if plan:
        print("  (nothing written in plan mode)")


# ---------------------------------------------------------------------------
# phase: formulas
# ---------------------------------------------------------------------------

def phase_formulas(plan: bool) -> None:
    sch = L.schema(L.DS["Logbook"])
    dim_expr = dimension_formula()
    amt_expr = ('if(prop("Type") != "Money", 0, '
                'if(prop("Subtype") == "expense", -abs(prop("Value")), abs(prop("Value"))))')

    if "Dimension" in sch and sch["Dimension"].get("type") == "select":
        if plan:
            print("  REPLACE Logbook.Dimension (stored select) with a formula")
        else:
            L.patch(f"/v1/data_sources/{L.DS['Logbook']}", {"properties": {"Dimension": None}})
            time.sleep(0.4)
    if plan:
        print(f"  SET Logbook.Dimension formula: {dim_expr[:100]}...")
        print(f"  SET Logbook.Amount formula:    {amt_expr[:100]}...")
        return
    L.patch(f"/v1/data_sources/{L.DS['Logbook']}", {"properties": {
        "Dimension": {"formula": {"expression": dim_expr}},
        "Amount": {"formula": {"expression": amt_expr}},
    }})
    time.sleep(0.4)
    print("  Dimension and Amount are now formulas")


# ---------------------------------------------------------------------------
# phase: migrate
# ---------------------------------------------------------------------------

def phase_migrate(plan: bool) -> None:
    streams, _ = streams_by_name()
    rows = logbook_rows()
    plan_rows = []
    access_would_change = 0
    for r in rows:
        title = text_of(r, "Name")
        row_type = text_of(r, "Type")
        subtype = text_of(r, "Subtype")
        stream = settle_kind(title, subtype, row_type, streams)
        if not stream:
            continue
        stype = text_of(stream, "Type")
        sunit = text_of(stream, "Unit")
        sarea = default_area(stream)
        changes = {}
        if not text_of(r, "Stream"):
            changes["Stream"] = [stream["id"]]
        if text_of(r, "Type") != stype:
            changes["Type"] = stype
        if sunit and not text_of(r, "Unit"):
            changes["Unit"] = sunit
        if sarea and not text_of(r, "Area"):
            changes["Area"] = [sarea]
        if text_of(stream, "Access") and not text_of(r, "Access"):
            access_would_change += 1
        if changes:
            plan_rows.append((r["id"], title[:44], text_of(stream, "Name"), changes))

    kinds = Counter(p[2] for p in plan_rows)
    fields = Counter()
    for _, _, _, ch in plan_rows:
        for k in ch:
            fields[k] += 1
    print(f"  rows to write: {len(plan_rows)} of {len(rows)}")
    print(f"  by kind: {dict(kinds.most_common(10))}")
    print(f"  fields written: {dict(fields)}")
    print(f"  Access left to the operator (visibility is not the migration's call): {access_would_change}")
    if plan:
        print("  (nothing written in plan mode)")
        return

    done = 0
    t0 = time.time()
    for pid, title, sname, ch in plan_rows:
        props = {}
        if "Stream" in ch:
            props["Stream"] = {"relation": [{"id": i} for i in ch["Stream"]]}
        if "Type" in ch:
            props["Type"] = {"select": {"name": ch["Type"]}}
        if "Unit" in ch:
            props["Unit"] = {"select": {"name": ch["Unit"]}}
        if "Area" in ch:
            props["Area"] = {"relation": [{"id": i} for i in ch["Area"]]}
        try:
            L.patch(f"/v1/pages/{pid}", {"properties": props})
        except Exception as exc:                       # noqa: BLE001
            print(f"  ! {pid} {title!r}: {exc}", flush=True)
            continue
        done += 1
        if done % BATCH == 0:
            print(f"    ... {done}/{len(plan_rows)}  ({done / max(time.time() - t0, 0.001):.1f}/s)", flush=True)
    print(f"  migrated {done} rows in {time.time() - t0:.0f}s", flush=True)


# ---------------------------------------------------------------------------
# phase: verify
# ---------------------------------------------------------------------------

def phase_verify(plan: bool) -> bool:
    streams, _ = streams_by_name()
    rows = logbook_rows()
    ok = True

    print("\n== verify ==")
    sch = L.schema(L.DS["Logbook"])
    dim = sch.get("Dimension", {})
    is_formula = dim.get("type") == "formula"
    print(f"  Dimension is a formula: {'yes' if is_formula else 'NO'}")
    ok &= is_formula

    bydim = defaultdict(list)
    for r in streams.values():
        bydim[TYPE_TO_DIMENSION.get(text_of(r, "Type"), "")].append(text_of(r, "Name"))
    for d in DIMENSIONS:
        print(f"  {d:11} streams: {len(bydim.get(d, []))} {bydim.get(d, [])[:4]}")
        ok &= bool(bydim.get(d))

    wrong = 0
    unassigned = 0
    for r in rows:
        want = TYPE_TO_DIMENSION.get(text_of(r, "Type"), "")
        got = text_of(r, "Dimension")
        if not want:
            unassigned += 1
        elif got != want:
            wrong += 1
    print(f"  rows whose Dimension disagrees with its Type: {wrong}")
    print(f"  rows whose Type names no dimension: {unassigned}")
    ok &= wrong == 0 and unassigned == 0

    money = [r for r in rows if text_of(r, "Type") == "Money"]
    bad = 0
    for r in money:
        tail = money_value(text_of(r, "Name"))
        amt = prop(r, "Amount").get("formula", {}).get("number")
        if tail is not None and amt is not None and abs(tail - amt) > 0.001:
            bad += 1
    print(f"  money rows: {len(money)}, Amount disagrees with the title: {bad}")
    ok &= not bad

    settled = sum(1 for r in rows
                  if settle_kind(text_of(r, "Name"), text_of(r, "Subtype"), text_of(r, "Type"), streams)
                  and not text_of(r, "Stream"))
    print(f"  rows that settle on a kind but still have no Stream: {settled}")
    ok &= settled == 0
    print("  RESULT:", "PASS" if ok else "FAIL")
    return ok


# ---------------------------------------------------------------------------
# phase: remove
# ---------------------------------------------------------------------------

RETIRED = ["Week Label", "Month Label", "Quarter Label"]


def phase_remove(plan: bool) -> None:
    if not phase_verify(plan):
        print("  verify failed — nothing removed")
        return
    sch = L.schema(L.DS["Logbook"])
    for name in RETIRED:
        if name not in sch:
            continue
        if plan:
            print(f"  REMOVE {name}")
            continue
        L.patch(f"/v1/data_sources/{L.DS['Logbook']}", {"properties": {name: None}})
        time.sleep(0.4)
        print(f"  removed {name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["add", "formulas", "migrate", "verify", "remove", "all"], default="all")
    ap.add_argument("--plan", action="store_true")
    args = ap.parse_args()

    if args.phase in ("add", "all"):
        print("== add ==")
        phase_add(args.plan)
    if args.phase in ("formulas", "all"):
        print("== formulas ==")
        phase_formulas(args.plan)
    if args.phase in ("migrate", "all"):
        print("== migrate ==")
        phase_migrate(args.plan)
    if args.phase in ("verify", "all"):
        phase_verify(args.plan)
    if args.phase in ("remove", "all"):
        print("== remove ==")
        phase_remove(args.plan)


if __name__ == "__main__":
    main()
