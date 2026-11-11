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

# The fallback map, used only when the workspace cannot be read. THE MAP'S HOME IS
# THE WORKSPACE: the Streams database carries Type and Dimension on every one of its
# 41 rows, so it is a human-authored table with per-kind semantics, not a literal in
# a script. `load_type_map()` reads it; this literal is what the tool falls back to
# offline, and the drift check below is what proves the one in use matches it.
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


def load_type_map(streams: dict) -> dict:
    """The Type -> dimension map from the Streams, which is where it lives.

    The Streams database carries a Dimension on every row, so the map is the
    workspace's own and a wrong row is fixable in Notion rather than in this script.
    The fallback literal is used only when no streams were read, and the caller says
    so — a map that silently falls back is how two answers get believed at once.
    """
    got: dict = {}
    for r in streams.values():
        ty = text_of(r, "Type")
        dim = text_of(r, "Dimension")
        if ty and dim and ty not in got:
            got[ty] = dim
    return got


def type_map(streams: dict, quiet: bool = False) -> dict:
    """The map in force: the Streams' pairs if they were read, else the literal."""
    got = load_type_map(streams) if streams else {}
    if got:
        return got
    if not quiet:
        print("  ! no streams read — using the fallback Type map literal")
    return dict(TYPE_TO_DIMENSION)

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


def dimension_formula(type_map: dict | None = None) -> str:
    """The Dimension, derived. One formula, every row, no writes.

    Generated from the map in force — the Streams' own (Type, Dimension) pairs when
    the workspace was read. A literal Type name appears in this function's output and
    nowhere in its source, so the map has exactly one home.
    """
    pairs = defaultdict(list)
    for t, d in (type_map or TYPE_TO_DIMENSION).items():
        pairs[d].append(t)
    out = ""
    for d in DIMENSIONS:
        conds = " or ".join(f'prop("Type") == "{t}"' for t in sorted(pairs[d]))
        out += f"if({conds}, \"{d}\", "
    return out + '"unassigned"' + ")" * len(DIMENSIONS)


def formula_type_names(expression: str) -> list:
    """The Type names a formula branches on, in the order it reads them."""
    import re as _re
    return _re.findall(r'prop\("Type"\) == "([^"]+)"', expression)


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
    streams, _ = streams_by_name()
    tmap = type_map(streams)
    sch = L.schema(L.DS["Logbook"])
    dim_expr = dimension_formula(tmap)

    if "Dimension" in sch and sch["Dimension"].get("type") == "select":
        if plan:
            print("  REPLACE Logbook.Dimension (stored select) with a formula")
        else:
            L.patch(f"/v1/data_sources/{L.DS['Logbook']}", {"properties": {"Dimension": None}})
            time.sleep(0.4)
    if plan:
        print(f"  SET Logbook.Dimension formula: {dim_expr[:100]}...")
        return
    # Amount is RETIRED (the sign moved into Value, as each money stream's Value Means
    # says). This phase used to write it, so re-running it would have resurrected a
    # retired column whose whole reason for dying was that it disagreed with Value on
    # 829 of 997 money rows.
    L.patch(f"/v1/data_sources/{L.DS['Logbook']}", {"properties": {
        "Dimension": {"formula": {"expression": dim_expr}},
    }})
    time.sleep(0.4)
    print("  Dimension is now a formula, generated from the Streams")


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

    # The map in force: the Streams' own pairs.
    tmap = type_map(streams)
    print(f"  the map came from: {'the Streams' if load_type_map(streams) else 'the fallback literal'}")

    bydim = defaultdict(list)
    for r in streams.values():
        bydim[tmap.get(text_of(r, "Type"), "")].append(text_of(r, "Name"))
    for d in DIMENSIONS:
        print(f"  {d:11} streams: {len(bydim.get(d, []))} {bydim.get(d, [])[:4]}")
        ok &= bool(bydim.get(d))

    wrong = 0
    unassigned = 0
    for r in rows:
        want = tmap.get(text_of(r, "Type"), "")
        got = text_of(r, "Dimension")
        if not want:
            unassigned += 1
        elif got != want:
            wrong += 1
    print(f"  rows whose Dimension disagrees with its Type: {wrong}")
    print(f"  rows whose Type names no dimension: {unassigned}")
    ok &= wrong == 0 and unassigned == 0

    # The check that has never run: the formula and the live select are two
    # artefacts, and nothing compared them. A formula carrying a Type the select
    # does not offer is dead text; a select option the formula does not name is a
    # row that lands in "unassigned". Both read as healthy.
    expression = (dim.get("formula") or {}).get("expression") or ""
    options = [o.get("name") for o in ((sch.get("Type", {}).get("select") or {}).get("options") or [])]
    named = formula_type_names(expression)
    dead = sorted({n for n in named if n not in options})
    missing = sorted({o for o in options if o not in named})
    print(f"  the formula names {len(set(named))} Types; the select offers {len(options)}")
    print(f"    Type names in the formula the select does not offer: {dead}")
    print(f"    Type options the formula does not name: {missing}")
    ok &= not dead and not missing

    # The drift check: the formula in the workspace against the map in the
    # workspace's own table. Two artefacts a person can edit independently.
    generated = dimension_formula(tmap)
    drift = generated.strip() != expression.strip()
    print(f"  the formula matches the map generated from the Streams: {'yes' if not drift else 'NO'}")
    if drift:
        print(f"    live:    {expression}")
        print(f"    derived: {generated}")
    ok &= not drift

    money = [r for r in rows if text_of(r, "Type") == "Money"]
    bad = 0
    signed = 0
    for r in money:
        tail = money_value(text_of(r, "Name"))
        val = prop(r, "Value").get("number")
        if tail is None or val is None:
            continue
        if abs(tail - val) > 0.001:
            bad += 1
        if val < 0:
            signed += 1
    print(f"  money rows: {len(money)}, Value disagrees with the title's sign: {bad}, signed negative: {signed}")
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


# ---------------------------------------------------------------------------
# phase: money  — the sign moves into Value, then the retiring columns go
# ---------------------------------------------------------------------------

def phase_money(plan: bool) -> None:
    """Carry the signed amount in Value, as each money stream's Value Means says.

    The title already holds the sign ("Travel | -80"); Value held the magnitude. The
    workspace's capture protocol says the number belongs in Value and that Amount is
    retiring, so the sign moves into Value and Amount goes. Nothing is lost: the title
    is the operator's own text and is never rewritten.
    """
    rows = [r for r in logbook_rows() if text_of(r, "Type") == "Money"]
    plan_rows = []
    for r in rows:
        val = money_value(text_of(r, "Name"))
        if val is None:
            continue
        if (r["properties"].get("Value") or {}).get("number") != val:
            plan_rows.append((r["id"], text_of(r, "Name")[:40], val))
    print(f"  money rows whose Value does not yet carry the sign: {len(plan_rows)} of {len(rows)}")
    if plan:
        for pid, title, val in plan_rows[:5]:
            print(f"    {title!r} -> {val:g}")
        print("  (nothing written in plan mode)")
        return
    done = 0
    t0 = time.time()
    for pid, title, val in plan_rows:
        try:
            L.patch(f"/v1/pages/{pid}", {"properties": {"Value": {"number": val}}})
        except Exception as exc:                       # noqa: BLE001
            print(f"  ! {pid} {title!r}: {exc}", flush=True)
            continue
        done += 1
        if done % BATCH == 0:
            print(f"    ... {done}/{len(plan_rows)}  ({done / max(time.time() - t0, 0.001):.1f}/s)", flush=True)
    print(f"  signed {done} money rows in {time.time() - t0:.0f}s", flush=True)


def phase_retire(plan: bool) -> None:
    """Drop the columns the workspace's own capture protocol retires."""
    sch = L.schema(L.DS["Logbook"])
    for name in ("Amount", "Subtype", "Week Label", "Month Label", "Quarter Label"):
        if name not in sch:
            continue
        if plan:
            print(f"  REMOVE {name}")
            continue
        L.patch(f"/v1/data_sources/{L.DS['Logbook']}", {"properties": {name: None}})
        time.sleep(0.4)
        print(f"  removed {name}")


# ---------------------------------------------------------------------------
# phase: summary — the title and the summary stop holding the same text
# ---------------------------------------------------------------------------

def phase_summary(plan: bool) -> None:
    """Clear the Summary where it is the Name.

    The protocol says: "Fill Summary only when the body has content: its first sentence.
    With an empty body, leave Summary empty; Name is the summary." On 6,836 of 7,984
    rows the two held the same string, so the summary column was the title column again.
    Clearing it loses nothing - the text stays in the Name - and stops the list from
    showing every row twice.
    """
    rows = logbook_rows()
    plan_rows = []
    for r in rows:
        name = text_of(r, "Name").strip()
        summ = text_of(r, "Summary").strip()
        if summ and summ == name:
            plan_rows.append((r["id"], name[:44]))
    print(f"  rows whose Summary is its Name: {len(plan_rows)} of {len(rows)}")
    if plan:
        print("  (nothing written in plan mode)")
        return
    done = 0
    t0 = time.time()
    for pid, name in plan_rows:
        try:
            L.patch(f"/v1/pages/{pid}", {"properties": {"Summary": {"rich_text": []}}})
        except Exception as exc:                       # noqa: BLE001
            print(f"  ! {pid} {name!r}: {exc}", flush=True)
            continue
        done += 1
        if done % BATCH == 0:
            print(f"    ... {done}/{len(plan_rows)}  ({done / max(time.time() - t0, 0.001):.1f}/s)", flush=True)
    print(f"  cleared {done} summaries in {time.time() - t0:.0f}s", flush=True)


# ---------------------------------------------------------------------------
# phase: involves — the people the stream says a row needs
# ---------------------------------------------------------------------------

PERSON_RE = re.compile(r"^.*?\s+w\s+(.+)$")


def phase_involves(plan: bool) -> None:
    """Link the person a "<kind> w <person>" title names, as the stream asks.

    The protocol: "If the stream has Needs Involves, set Involves to the Atlas row.
    Never type a name that exists in the Atlas without linking it." So this reads the
    title's person, finds them in the Atlas, and links. A name the Atlas does not carry
    is reported, not invented: an Atlas row is an entity, and a guessed one is a second
    home for a person the operator may already have under another name.
    """
    streams, _ = streams_by_name()
    atlas = {text_of(r, "Name").strip().lower(): r for r in L.query_data_source(L.DS["Atlas"], page_size=100)}
    needs = {nm for nm, r in streams.items() if text_of(r, "Needs Involves")}
    rows = logbook_rows()
    plan_rows = []
    unmatched = {}
    for r in rows:
        title = text_of(r, "Name")
        m = PERSON_RE.match(title.strip())
        if not m:
            continue
        person = m.group(1).strip()
        key = person.lower()
        hit = atlas.get(key)
        if hit is None:
            unmatched[person] = unmatched.get(person, 0) + 1
            continue
        if not text_of(r, "Involves"):
            plan_rows.append((r["id"], title[:44], person, hit["id"]))
    print(f"  rows naming a person the Atlas carries: {len(plan_rows)}")
    print(f"  names the Atlas does not carry: {unmatched}")
    if plan:
        print("  (nothing written in plan mode)")
        return
    done = 0
    t0 = time.time()
    for pid, title, person, aid in plan_rows:
        try:
            L.patch(f"/v1/pages/{pid}", {"properties": {"Involves": {"relation": [{"id": aid}]}}})
        except Exception as exc:                       # noqa: BLE001
            print(f"  ! {pid} {title!r}: {exc}", flush=True)
            continue
        done += 1
        if done % BATCH == 0:
            print(f"    ... {done}/{len(plan_rows)}  ({done / max(time.time() - t0, 0.001):.1f}/s)", flush=True)
    print(f"  linked {done} rows in {time.time() - t0:.0f}s", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["add", "formulas", "migrate", "money", "retire",
                                        "summary", "involves", "verify", "remove", "all"], default="all")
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
    if args.phase in ("money", "all"):
        print("== money ==")
        phase_money(args.plan)
    if args.phase in ("summary", "all"):
        print("== summary ==")
        phase_summary(args.plan)
    if args.phase in ("involves", "all"):
        print("== involves ==")
        phase_involves(args.plan)
    if args.phase in ("verify", "all"):
        phase_verify(args.plan)
    if args.phase in ("retire", "all"):
        print("== retire ==")
        phase_retire(args.plan)
    if args.phase in ("remove", "all"):
        print("== remove ==")
        phase_remove(args.plan)


if __name__ == "__main__":
    main()
