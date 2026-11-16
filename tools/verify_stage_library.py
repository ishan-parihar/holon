"""Verify the Notion stage library against the KosmOS corpus.

The library is a projection; the corpus is the owner. This tool re-reads both and proves
they agree, so "the Notion copy matches the corpus" is a check rather than a hope.

    python3 tools/verify_stage_library.py

It fails on: a database missing; a row count that differs from the corpus's; a Key that
exists on one side only; a stage or line RENAMED in place (the corpus's rule 5, and the
additive rule this workspace already holds); a cell whose extracted markers are empty
where the corpus has them; and a corpus commit newer than the one the library was built
from, unless --force is given.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import query_data_source, plain_text  # noqa: E402
from stage_library_sync import DBS, HOME, ROOT, STATE, extract  # noqa: E402

LOG: list[str] = []
FAILS: list[str] = []


def w(m=""):
    print(m)
    LOG.append(str(m))


def check(name, ok, detail=""):
    w(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))
    if not ok:
        FAILS.append(f"{name}: {detail}")
    return ok


def rows_of(ds: str, key_field="Key") -> dict[str, dict]:
    out = {}
    for r in query_data_source(ds, page_size=100):
        p = r.get("properties", {}).get(key_field)
        k = plain_text(p.get("rich_text")) if p and p.get("type") == "rich_text" else None
        out[k or r["id"]] = r
    return out


def val(row, name):
    p = row.get("properties", {}).get(name)
    if not p:
        return None
    t = p.get("type")
    if t == "title":
        return plain_text(p.get("title"))
    if t == "rich_text":
        return plain_text(p.get("rich_text"))
    if t == "number":
        return p.get("number")
    if t == "checkbox":
        return p.get("checkbox")
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    return None


def main() -> int:
    w("=" * 72)
    w("THE STAGE LIBRARY: the Notion projection vs the KosmOS corpus")
    w("=" * 72)

    m = extract()
    ids = {}
    if os.path.exists(STATE):
        ids = {k: v for k, v in
               __import__("json").load(open(STATE, encoding="utf-8"))["ids"].items()}
    missing = [DBS[k] for k in DBS if not ids.get(k)]
    if missing:
        w(f"  databases unknown: {missing} — run tools/stage_library_sync.py first")
        return 1
    w(f"  corpus commit {m['commit'][:12]} · stages {len(m['stages'])} · "
      f"lines {len(m['lines'])} · cells {len(m['cells'])} · axes {len(m['axes'])}")

    # ── the four databases exist and carry no orphan keys ──────────────────
    live = {}
    for key in DBS:
        try:
            live[key] = rows_of(ids[key])
        except Exception as e:  # a data source that does not resolve
            w(f"  [FAIL] {DBS[key]}: {str(e)[:140]}")
            FAILS.append(f"{DBS[key]}: unreadable")
            live[key] = {}
    for key, expect in (("stage", m["stages"]), ("line", m["lines"]), ("cell", m["cells"]),
                        ("axis", m["axes"])):
        got = live.get(key, {})
        want_keys = {f'stage-{s["n"]:02d}' for s in m["stages"]} if key == "stage" else (
            {f'line-{l["slug"]}' for l in m["lines"]} if key == "line" else (
                {f'cell-{c["line"]}-{c["stage"]:02d}' for c in m["cells"]} if key == "cell"
                else {a["slug"] for a in m["axes"]}))
        only_live = sorted(set(got) - want_keys - {None})
        only_corpus = sorted(want_keys - set(got))
        check(f"{DBS[key]}: every corpus key is present and nothing extra",
              not only_live and not only_corpus,
              f"{len(got)} live / {len(want_keys)} in the corpus"
              + (f"; extra: {only_live[:4]}" if only_live else "")
              + (f"; missing: {only_corpus[:4]}" if only_corpus else ""))

    # ── no rename in place ────────────────────────────────────────────────
    # A rename would leave the key pointing at a row whose name no longer matches the
    # corpus. That is the one mutation a projection must never perform silently.
    renamed = []
    for l in m["lines"]:
        row = live["line"].get(f'line-{l["slug"]}')
        if row and val(row, "Name") != l["name"]:
            renamed.append(f'line {l["slug"]}: {val(row,"Name")!r} → {l["name"]!r}')
    for s in m["stages"]:
        row = live["stage"].get(f'stage-{s["n"]:02d}')
        if row and val(row, "Name") != s["name"]:
            renamed.append(f'stage {s["n"]}: {val(row,"Name")!r} → {s["name"]!r}')
    check("no stage or line was renamed in place", not renamed, "; ".join(renamed[:3]))

    # ── the cells carry the structure the lens reads ──────────────────────
    empty_markers = empty_path = empty_expr = 0
    for c in m["cells"]:
        row = live["cell"].get(f'cell-{c["line"]}-{c["stage"]:02d}')
        if not row:
            continue
        if c["integrity_markers"] and not val(row, "Integrity Markers"):
            empty_markers += 1
        if c["pathology_markers"] and not val(row, "Pathology Markers"):
            empty_path += 1
        if c["expression"] and not val(row, "Expression"):
            empty_expr += 1
    check("every cell's integrity markers reached Notion", empty_markers == 0,
          f"{empty_markers} empty")
    check("every cell's pathology markers reached Notion", empty_path == 0,
          f"{empty_path} empty")
    check("every cell's expression reached Notion", empty_expr == 0, f"{empty_expr} empty")

    # ── the axis mapping is complete, and each axis has a span ────────────
    unmapped = m["unmapped_lines"]
    check("every line aggregates into an axis", not unmapped, ", ".join(unmapped))
    line_axis = {}
    for r in live["line"].values():
        rel = val(r, "Axis") or []
        if rel:
            line_axis[r["id"]] = rel[0]
    spans = {}
    for r in live["line"].values():
        a = line_axis.get(r["id"])
        if a:
            spans.setdefault(a, []).append(r["id"])
    axis_rows = live["axis"]
    for a in m["axes"]:
        n = len(spans.get(axis_rows.get(a["slug"], {}).get("id", ""), []))
        want = len(a["lines"])
        check(f"axis {a['name']}: {want} lines mapped", n == want, f"{n} in Notion")
    # the corpus's law, made a number: a higher stage means more cells to attest
    check("the axes together cover every line exactly once",
          sum(len(v) for v in spans.values()) == len(m["lines"]),
          f"{sum(len(v) for v in spans.values())} of {len(m['lines'])}")

    # ── the commit the library was built from ─────────────────────────────
    built = None
    try:
        import json
        built = json.load(open(STATE, encoding="utf-8")).get("commit")
    except Exception:
        pass
    check("the library's commit is the corpus's commit", built == m["commit"],
          f"built {str(built)[:12]} vs live {m['commit'][:12]}")

    w("\n" + "=" * 72)
    if FAILS:
        w(f"FAILED: {len(FAILS)} check(s)")
        for f in FAILS[:10]:
            w(f"  - {f}")
    else:
        w("PASSED: the library is the corpus, and nothing was renamed")
    with open(os.path.join(ROOT, "_kernel", "verify_stage_library.txt"), "w",
              encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
