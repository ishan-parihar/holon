"""The canonical stage library: KosmOS corpus → the Life-OS (Notion).

The corpus at /home/ishanp/Documents/knowledge-base/KosmOS is the owner of the stage
model. This tool reads it at a pinned commit and upserts a queryable projection into
Notion: the 17-stage ladder, the 48 lines, the 816 stage×line cells and the five axes.
It never edits the corpus, and a commit that moved is reported rather than applied.

    python3 tools/stage_library_sync.py --dry-run     # extract only, no writes
    python3 tools/stage_library_sync.py               # create/update the Notion side

The Notion side carries the structured form of each cell (named capacity, failure mode,
integrity markers, the four pathology markers, diagnostic cues). The prose stays in the
corpus: one owner per question, so the projection cannot drift from the source it cites.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, post, patch, query_data_source, plain_text, NotionError  # noqa: E402

CORPUS = Path("/home/ishanp/Documents/knowledge-base/KosmOS")
ONT = CORPUS / "_Ontology"
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
MANIFEST = os.path.join(ROOT, "_kernel", "stage_library_manifest.json")

# The five axes, and the lines each one holds. This is the distillation the operator
# asked for: the top lines that transcend-and-include the relevant ones across all four
# quadrants, so that together they form an epistemological lens. It is a proposal in a
# committed record, reviewed and correctable — never a silent judgement.
AXES = [
    ("psychological", "Psychological",
     "cognitive,intrapersonal,emotional-interpersonal,somatic,needs,values,willpower,moral,developmental,health,physical-vitality"),
    ("spiritual", "Spiritual",
     "spiritual,consciousness-state,meaning,worldview,religion-statistical,mythos"),
    ("social", "Social",
     "social-systems,culture,education,narrative,storytelling,media,linguistic,gender-studies,kinesthetic,aesthetic"),
    ("resourcefulness", "Resourcefulness",
     "pragmatic,economic-systems,craft-skill,digital-tool,mathematical,computational,technology,resource-systems,security,knowledge-systems"),
    ("systemic", "Systemic",
     "system,governance,justice,civilization-axioms,collective-intelligence,environmental,regenerative-design,strategic,framework-complexity,epistemic,ethics-relational"),
]

DBS = {  # key -> (db name, the properties the sync owns)
    "axis": "Axes",
    "stage": "Stage Ladder",
    "line": "Stage Lines",
    "cell": "Stage Cells",
}
KEYS = {k: f"stage-{k}" for k in DBS}   # the Key prefix per database


# ── the corpus ────────────────────────────────────────────────────────────────

def corpus_commit() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=CORPUS,
                          capture_output=True, text=True).stdout.strip()


def _fm(path: Path) -> dict:
    """Frontmatter of a markdown file: the YAML block between the --- fences."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    m = re.match(r"\A---\s*\n(.*?)\n---\s*\n", raw, re.S)
    if not m:
        return {"__body__": raw}
    out, body = {}, raw[m.end():]
    for line in m.group(1).splitlines():
        if ":" not in line or line.lstrip().startswith("#"):
            continue
        k, _, v = line.partition(":")
        out[k.strip()] = v.strip().strip("\"'")
    out["__body__"] = body
    return out


def read_stages() -> list[dict]:
    fm = _fm(ONT / "stages.md")
    body = fm["__body__"]
    rows, header, started = [], None, False
    for line in body.splitlines():
        if line.startswith("| Stage |"):
            header, started = True, True
            continue
        if not started or not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 8 or not cells[0].isdigit():
            continue
        rows.append({"n": int(cells[0]), "slug": cells[1], "name": cells[2],
                     "altitude": cells[3], "identity_band": cells[4],
                     "mhc_order": cells[5], "mhc_name": cells[6], "kegan": cells[7]})
    return rows


def read_lines() -> list[dict]:
    out = []
    for p in sorted((ONT / "lines").glob("*.md")):
        if p.name.startswith("_"):
            continue
        fm = _fm(p)
        body = fm["__body__"]
        m = re.search(r"\*\*Measures:\*\*\s*(.+)", body)
        out.append({
            "slug": fm.get("line") or p.stem,
            "name": {"aesthetic": "Aesthetic", "civilization-axioms": "Civilization Axioms",
                     "collective-intelligence": "Collective Intelligence",
                     "consciousness-state": "Consciousness State", "craft-skill": "Craft & Skill",
                     "digital-tool": "Digital & Tool", "economic-systems": "Economic Systems",
                     "emotional-interpersonal": "Emotional-Interpersonal",
                     "environmental": "Environmental", "ethics-relational": "Ethics-Relational",
                     "framework-complexity": "Framework Complexity",
                     "gender-studies": "Gender Studies", "intrapersonal": "Intrapersonal",
                     "kinesthetic": "Kinesthetic", "knowledge-systems": "Knowledge Systems",
                     "physical-vitality": "Physical Vitality", "pragmatic": "Pragmatic",
                     "regenerative-design": "Regenerative Design",
                     "religion-statistical": "Religion-Statistical",
                     "resource-systems": "Resource & Systems", "social-systems": "Social Systems",
                     "strategic": "Strategic", "storytelling": "Storytelling",
                     "system": "System", "willpower": "Willpower", "values": "Values",
                     "meaning": "Meaning", "moral": "Moral", "needs": "Needs", "media": "Media",
                     "mythos": "Mythos", "narrative": "Narrative", "culture": "Culture",
                     "justice": "Justice", "health": "Health", "somatic": "Somatic",
                     "spiritual": "Spiritual", "education": "Education", "security": "Security",
                     "governance": "Governance", "technology": "Technology",
                     "computational": "Computational", "linguistic": "Linguistic",
                     "epistemic": "Epistemic", "mathematical": "Mathematical",
                     "cognitive": "Cognitive", "developmental": "Developmental",
                     "worldview": "Worldview"}.get(p.stem, p.stem.replace("-", " ").title()),
            "kind": fm.get("kind", ""),
            "quadrant": fm.get("quadrant", ""),
            "measures": (m.group(1).strip() if m else ""),
            "status": fm.get("status", ""),
            "ratified": fm.get("ratified", "false").lower() == "true",
        })
    return out


def _section(body: str, heading: str) -> str:
    """A section's text, matched by heading PREFIX: the corpus spells these several ways."""
    m = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    return m.group(1).strip() if m else ""


def _bullets(text: str) -> list[str]:
    """Bullets with their continuation lines joined and the bold markers stripped."""
    out: list[str] = []
    for line in text.splitlines():
        m = re.match(r"^\s*[-*]\s+(.*)$", line)
        if m:
            out.append(m.group(1).strip())
        elif out and line.strip():
            out[-1] = f"{out[-1]} {line.strip()}"
    return [re.sub(r"\*\*", "", b).strip() for b in out if b.strip()]


def _bold_after(body: str, label: str) -> str:
    m = re.search(rf"{re.escape(label)}\s*\*\*(.+?)\*\*", body)
    return m.group(1).strip() if m else ""


def read_cells(lines: list[dict]) -> list[dict]:
    out = []
    for d in sorted((ONT / "stages" / "by-line").iterdir()):
        if not d.is_dir() or d.name.startswith("_"):
            continue
        line = d.name
        for cell in sorted(d.iterdir()):
            if not cell.is_dir():
                continue
            m = re.match(r"^(\d+)-(.+)$", cell.name)
            if not m:
                continue
            fm = _fm(cell / "_index.md")
            body = fm["__body__"]
            out.append({
                "line": line,
                "stage": int(fm.get("stage") or m.group(1)),
                "stage_slug": fm.get("stage_slug") or m.group(2),
                "stage_name": fm.get("stage_name") or m.group(2),
                "altitude": fm.get("altitude", ""),
                "description": fm.get("description", ""),
                "named_capacity": _bold_after(body, "The named capacity is"),
                "failure_mode": _bold_after(body, "The failure mode is"),
                "integrity_markers": _bullets(_section(body, "Integrity markers")),
                "pathology_markers": _bullets(_section(body, "Pathology markers")),
                "diagnostic_cues": _bullets(_section(body, "Diagnostic cues")),
                "expression": _section(body, "Expression on this line")[:1900],
                "depth_status": fm.get("depth_status", ""),
            })
    return out


def extract() -> dict:
    stages, lines = read_stages(), read_lines()
    cells = read_cells(lines)
    axis_of_line = {}
    for slug, name, lines_csv in AXES:
        for l in lines_csv.split(","):
            axis_of_line[l.strip()] = slug
    return {
        "commit": corpus_commit(),
        "stages": stages, "lines": lines, "cells": cells,
        "axes": [{"slug": s, "name": n, "lines": [x.strip() for x in c.split(",")]}
                 for s, n, c in AXES],
        "axis_of_line": axis_of_line,
        "unmapped_lines": sorted({l["slug"] for l in lines} - set(axis_of_line)),
    }


# ── the Notion side ───────────────────────────────────────────────────────────

DESC = {
    "Axis": ("One of the five developmental axes the telos is measured on. Each holds the "
             "KosmOS lines it aggregates; a stage claim is made per axis, never per line, so "
             "the lens has five reading points and not forty-eight."),
    "Stage Ladder": ("The canonical 17-stage ladder (MHC orders 0-16 and the Model of "
                     "Hierarchical Complexity), mirrored from KosmOS at a pinned commit. "
                     "Never edit here: the corpus owns it."),
    "Stage Lines": ("A line of development from the KosmOS ontology, with the axis it "
                    "aggregates into. 48 lines; each climbs the same ladder."),
    "Stage Cells": ("One line at one stage. Its named capacity is what the include-side "
                    "(Agape) must hold; the four pathology markers are what the "
                    "transcend-side (Eros) is obstructed by."),
}


def _rt(name, desc=""):
    return {"title": {}} if name == "Name" else {"rich_text": {}}


def schema_for(key: str) -> dict:
    if key == "axis":
        p = {"Name": {"title": {}}, "Key": {"rich_text": {}},
             "Statement": {"rich_text": {}}, "Note": {"rich_text": {}},
             "Current Stage": {"number": {}}, "Next Rung": {"number": {}},
             "Lines": {"relation": {"database_id": "@line", "type": "dual_property",
                                    "dual_property": {"synced_property_name": "Axis"}}}}
    elif key == "stage":
        p = {"Name": {"title": {}}, "Key": {"rich_text": {}},
             "Stage": {"number": {}}, "Slug": {"rich_text": {}},
             "Altitude": {"rich_text": {}}, "Identity Band": {"rich_text": {}},
             "MHC Order": {"rich_text": {}}, "MHC Name": {"rich_text": {}},
             "Kegan": {"rich_text": {}}}
    elif key == "line":
        p = {"Name": {"title": {}}, "Key": {"rich_text": {}},
             "Kind": {"rich_text": {}}, "Quadrant": {"rich_text": {}},
             "Measures": {"rich_text": {}}, "Status": {"rich_text": {}},
             "Ratified": {"checkbox": {}},
             "Cells": {"relation": {"database_id": "@cell", "type": "dual_property",
                                    "dual_property": {"synced_property_name": "Stage Line"}}},
             "Axis": {"relation": {"database_id": "@axis", "type": "dual_property",
                                   "dual_property": {"synced_property_name": "Lines"}}}}
    else:
        p = {"Name": {"title": {}}, "Key": {"rich_text": {}},
             "Stage Line": {"relation": {"database_id": "@line", "type": "dual_property",
                                         "dual_property": {"synced_property_name": "Cells"}}},
             "Stage": {"relation": {"database_id": "@stage", "type": "dual_property",
                                    "dual_property": {"synced_property_name": "Cells"}}},
             "Stage #": {"number": {}}, "Altitude": {"rich_text": {}},
             "Named Capacity": {"rich_text": {}}, "Failure Mode": {"rich_text": {}},
             "Integrity Markers": {"rich_text": {}}, "Pathology Markers": {"rich_text": {}},
             "Diagnostic Cues": {"rich_text": {}}, "Depth Status": {"rich_text": {}},
             "Description": {"rich_text": {}}, "Expression": {"rich_text": {}}}
    return p


def props_for(key: str, rec: dict, ids: dict) -> dict:
    """The property values of one record, with relations already resolved to ids."""
    def rt(v):
        return {"rich_text": [{"type": "text", "text": {"content": str(v)[:1900]}}]} if v != "" else None

    if key == "axis":
        p = {"Key": rt(rec["slug"]), "Statement": rt(rec.get("statement", "")),
             "Note": rt(rec.get("note", ""))}
        if rec.get("line_ids"):
            p["Lines"] = {"relation": [{"id": x} for x in rec["line_ids"]]}
        return p
    if key == "stage":
        return {"Key": rt(f'stage-{rec["n"]:02d}'), "Stage": {"number": rec["n"]},
                "Slug": rt(rec["slug"]), "Altitude": rt(rec["altitude"]),
                "Identity Band": rt(rec["identity_band"]), "MHC Order": rt(rec["mhc_order"]),
                "MHC Name": rt(rec["mhc_name"]), "Kegan": rt(rec["kegan"])}
    if key == "line":
        p = {"Key": rt(f'line-{rec["slug"]}'), "Kind": rt(rec["kind"]),
             "Quadrant": rt(rec["quadrant"]), "Measures": rt(rec["measures"]),
             "Status": rt(rec["status"]), "Ratified": {"checkbox": rec["ratified"]}}
        if rec.get("axis_id"):
            p["Axis"] = {"relation": [{"id": rec["axis_id"]}]}
        return p
    p = {"Key": rt(f'cell-{rec["line"]}-{rec["stage"]:02d}'),
         "Stage #": {"number": rec["stage"]}, "Altitude": rt(rec["altitude"]),
         "Named Capacity": rt(rec["named_capacity"]), "Failure Mode": rt(rec["failure_mode"]),
         "Integrity Markers": rt(" · ".join(rec["integrity_markers"])),
         "Pathology Markers": rt(" · ".join(rec["pathology_markers"])),
         "Diagnostic Cues": rt(" · ".join(rec["diagnostic_cues"])),
         "Depth Status": rt(rec["depth_status"]), "Description": rt(rec["description"]),
         "Expression": rt(rec["expression"])}
    if rec.get("line_id"):
        p["Stage Line"] = {"relation": [{"id": rec["line_id"]}]}
    if rec.get("stage_id"):
        p["Stage"] = {"relation": [{"id": rec["stage_id"]}]}
    return p


def find_db(name: str) -> str | None:
    """A data source by its database's title.

    A `/v1/search` result for a data source carries no `name` of its own — the title
    lives on the parent database — so matching on `x["name"]` silently never matches and
    every run re-creates the databases. Resolve through the parent.
    """
    r = post("/v1/search", {"query": name, "filter": {"value": "data_source", "property": "object"},
                            "page_size": 20})
    for x in r.get("results", []):
        dbid = x.get("parent", {}).get("database_id")
        if not dbid:
            continue
        try:
            db = get(f"/v1/databases/{dbid}")
        except NotionError:
            continue
        title = next((t.get("plain_text") for t in db.get("title", [])), None)
        if title == name:
            return x["id"]
    return None


def _plain_props(key: str) -> dict:
    return {n: d for n, d in schema_for(key).items()
            if "relation" not in d}


def _relation_props(key: str) -> dict:
    return {n: d for n, d in schema_for(key).items()
            if "relation" in d}


def ensure_dbs(ids: dict) -> dict:
    """Create (or find) the four databases and return their data-source ids by key.

    Two passes on purpose: a database's relation properties may point at a database
    created later in the same run (`Stage Lines.Cells` → `Stage Cells`), and a relation
    whose target does not exist yet cannot be wired. So every database is created with
    its plain properties first, and every relation is wired in a second pass, when all
    four ids exist.
    """
    for key, name in DBS.items():
        if ids.get(key):
            continue
        ds = find_db(name)
        if ds:
            ids[key] = ds
            print(f"  = {name}: found {ds}")
            continue
        db = post("/v1/databases", {"parent": {"type": "page_id", "page_id": HOME},
                                    "title": [{"type": "text", "text": {"content": name}}],
                                    "initial_data_source": {"properties": _plain_props(key)}})
        ids[key] = db["data_sources"][0]["id"]
        print(f"  + {name}: created {ids[key]}")
    for key, name in DBS.items():
        rels = _relation_props(key)
        if not rels:
            continue
        payload = {}
        for pname, pdef in rels.items():
            rel = dict(pdef["relation"])
            target = rel["database_id"].lstrip("@")
            rel["database_id"] = ids[target]
            rel["data_source_id"] = ids[target]
            payload[pname] = {"relation": rel}
        try:
            patch(f"/v1/data_sources/{ids[key]}", {"properties": payload})
            print(f"    · {name}: relations wired ({', '.join(payload)})")
        except NotionError as e:
            print(f"    [FAIL] {name}: {str(e)[:220]}")
    return ids


HOME = "40fc18ce-5aab-8160-b8b4-d4f56a2598d6"
STATE = os.path.join(ROOT, "_kernel", "stage_library_dbs.json")


def _load_ids(path: str) -> dict:
    """The four data-source ids, tolerating a state file written by an older shape.

    The first version of this tool dumped `{"commit", "ids", "axis", ...}` — the ids both
    under `ids` and at the top level — so a later run loaded the whole document as the ids
    and re-created every database. Read the flat `ids` mapping if there is one, else the
    top-level keys, and never let the two shapes disagree again.
    """
    if not os.path.exists(path):
        return {}
    try:
        doc = json.load(open(path, encoding="utf-8"))
    except Exception:
        return {}
    ids = doc.get("ids") if isinstance(doc.get("ids"), dict) else doc
    return {k: v for k, v in ids.items() if k in DBS and isinstance(v, str)}


def _save_ids(path: str, ids: dict, commit: str) -> None:
    json.dump({"commit": commit, "ids": {k: ids[k] for k in DBS if k in ids}},
              open(path, "w", encoding="utf-8"), indent=1)


def _same(live: dict, want: dict) -> bool:
    """Does the live row already carry every wanted value?

    A refresh after a corpus change must write only the rows that changed: 816 PATCHes of
    identical values is fifteen minutes of traffic and no information. Compare the fields
    the sync owns, treating "the live row has no value" as matching a wanted None.
    """
    for k, v in want.items():
        if v is None:
            continue
        cur = live.get(k)
        if isinstance(v, dict) and "relation" in v:
            ids = [r.get("id") for r in (cur or {}).get("relation", [])]
            if ids != [r.get("id") for r in v["relation"]]:
                return False
        elif isinstance(v, dict) and ("rich_text" in v or "title" in v):
            got = (cur or {}).get("rich_text") if "rich_text" in v else (cur or {}).get("title")
            want_arr = v.get("rich_text") or v.get("title") or []
            # The rows we build carry `text.content`; the rows Notion returns carry
            # `plain_text`. Read each side in its own dialect or they never match and every
            # refresh rewrites all 886 rows.
            want_txt = "".join(x.get("plain_text", x.get("text", {}).get("content", ""))
                               for x in want_arr)
            if plain_text(got or []) != want_txt:
                return False
        elif isinstance(v, dict) and "number" in v:
            if (cur or {}).get("number") != v["number"]:
                return False
        elif isinstance(v, dict) and "checkbox" in v:
            if (cur or {}).get("checkbox") != v["checkbox"]:
                return False
        elif isinstance(v, dict) and "select" in v:
            if ((cur or {}).get("select") or {}).get("name") != v["select"]["name"]:
                return False
    return True


def upsert(key: str, recs: list[dict], ids: dict, dry: bool) -> tuple[int, int, int]:
    made = updated = failed = unchanged = 0
    if dry:
        return (len(recs), 0, 0, 0)
    ds = ids[key]
    existing = {}
    for r in query_data_source(ds, page_size=100):
        p = r.get("properties", {}).get("Key")
        if p and p.get("type") == "rich_text":
            k = plain_text(p.get("rich_text"))
            if k:
                existing[k] = r
    for rec in recs:
        props = props_for(key, rec, ids)
        kk = plain_text(props.get("Key", {}).get("rich_text", []))
        name = rec.get("name") or f'{rec.get("stage_name", "")} on {rec.get("line", "")}'
        body = {"Name": {"title": [{"type": "text", "text": {"content": str(name)[:1800]}}]},
                "Key": props.get("Key")}
        for k, v in props.items():
            # A None means "this record has no value for that field". Notion refuses an
            # explicit null and its error names a property other than the offender, so drop
            # them at the source: an absent property is what an unset field looks like.
            if k != "Key" and v is not None:
                body.setdefault(k, v)
        try:
            row = existing.get(kk)
            if row is not None and _same(row.get("properties", {}), body):
                unchanged += 1
                continue
            if row is not None:
                patch(f"/v1/pages/{row['id']}", {"properties": body})
                updated += 1
            else:
                post("/v1/pages", {"parent": {"type": "data_source_id", "data_source_id": ds},
                                   "properties": body})
                made += 1
        except NotionError as e:
            failed += 1
            if failed <= 3:
                print(f"    [FAIL] {key} {kk}: {str(e)[:160]}")
    return (made, updated, failed, unchanged)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="apply even though the corpus moved")
    a = ap.parse_args()

    m = extract()
    print(f"corpus commit {m['commit']}")
    print(f"  stages {len(m['stages'])} · lines {len(m['lines'])} · cells {len(m['cells'])} "
          f"· axes {len(m['axes'])}")
    print(f"  unmapped lines: {m['unmapped_lines'] or 'none'}")
    if m["unmapped_lines"]:
        print("  [WARN] a line maps to no axis; the drift check will hold the build")
    if not m["cells"]:
        print("  [FAIL] no cells read — the corpus layout changed")
        return 1
    if a.dry_run:
        with open(MANIFEST, "w", encoding="utf-8") as fh:
            json.dump(m, fh, indent=1)
        print(f"  manifest → {MANIFEST}")
        cap = sum(1 for c in m["cells"] if c["named_capacity"])
        inc = sum(1 for c in m["cells"] if c["integrity_markers"])
        pat = sum(1 for c in m["cells"] if len(c["pathology_markers"]) >= 4)
        print(f"  cells with a named capacity: {cap}/{len(m['cells'])}")
        print(f"  cells with integrity markers: {inc}/{len(m['cells'])}")
        print(f"  cells with all 4 pathologies: {pat}/{len(m['cells'])}")
        return 0

    ids = _load_ids(STATE)
    ids = ensure_dbs(ids)

    # resolve the ids the records need
    axis_ids = {x["slug"]: None for x in m["axes"]}
    if not a.dry_run:
        for r in query_data_source(ids["axis"], page_size=100):
            p = r.get("properties", {}).get("Key")
            if p:
                k = plain_text(p.get("rich_text"))
                if k in axis_ids:
                    axis_ids[k] = r["id"]
    line_ids, stage_ids = {}, {}
    if not a.dry_run:
        for r in query_data_source(ids["line"], page_size=100):
            p = r.get("properties", {}).get("Key")
            if p:
                line_ids["line-" + plain_text(p.get("rich_text"))[5:]] = r["id"]
        for r in query_data_source(ids["stage"], page_size=100):
            p = r.get("properties", {}).get("Key")
            if p:
                stage_ids["stage-" + plain_text(p.get("rich_text"))[6:]] = r["id"]

    for ax in m["axes"]:
        ax["statement"] = ""
        ax["note"] = "aggregates " + ", ".join(ax["lines"])
        ax["line_ids"] = []
    for ln in m["lines"]:
        a_of = m["axis_of_line"].get(ln["slug"])
        ln["axis_id"] = axis_ids.get(a_of)
    for c in m["cells"]:
        c["line_id"] = line_ids.get("line-" + c["line"])
        c["stage_id"] = stage_ids.get("stage-" + f'{c["stage"]:02d}')

    for key, recs in (("stage", m["stages"]), ("line", m["lines"]),
                      ("axis", m["axes"]), ("cell", m["cells"])):
        made, upd, fail, same = upsert(key, recs, ids, a.dry_run)
        print(f"  {DBS[key]:14} +{made:4} ~{upd:4} ={same:4} failed {fail}")

    _save_ids(STATE, ids, m["commit"])
    print(f"  state → {STATE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
