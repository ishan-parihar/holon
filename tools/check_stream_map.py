#!/usr/bin/env python3
"""Re-derive the evidence-class table from the spec document and compare.

WHY. `tools/evidence_classes.py` transcribes 41 rows from
`docs/design/2026-11-18-the-evidence-class-taxonomy.md` §3. A transcription with no check is a
claim: edit the module and nothing says the document disagreed. This reads the document's own
markdown table and fails on any difference in either direction — a stream added to the code but
not the spec, a class changed in one and not the other, or a row silently dropped from either.

Usage:  python3 tools/check_stream_map.py     # exit 0 agree, 1 drift, 2 cannot read
"""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPEC = ROOT / "docs" / "design" / "2026-11-18-the-evidence-class-taxonomy.md"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

SECTION = "## 3 · The complete stream mapping"
NEXT_SECTION = "## 4 ·"


def spec_rows() -> list[tuple]:
    """[(stream, axis, line, unit, class, role)] from the document's own table."""
    text = SPEC.read_text()
    if SECTION not in text:
        raise SystemExit(f"spec: section {SECTION!r} not found in {SPEC}")
    start = text.index(SECTION)
    end = text.index(NEXT_SECTION, start) if NEXT_SECTION in text[start:] else len(text)
    out = []
    for line in text[start:end].splitlines():
        if not line.startswith("| `"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 8:
            continue
        try:
            int(cells[2])            # a prose row has no integer row count
        except ValueError:
            continue
        out.append((cells[0].strip("`"), cells[3].strip("`"), cells[4].strip("`"),
                    cells[5].strip("`"), cells[6].strip("`"), cells[7].strip("`")))
    return out


def main() -> int:
    import evidence_classes as ec

    spec = spec_rows()
    code = {s: (p[0], p[1], p[2], p[3], p[4]) for s, p in ec.STREAM_PLAN.items()}
    spec_map = {s: (a, l, u, c, r) for s, a, l, u, c, r in spec}

    bad = 0
    for s in sorted(set(code) | set(spec_map)):
        if s not in spec_map:
            print(f"DRIFT {s}: in the code, not in the spec")
            bad += 1
        elif s not in code:
            print(f"DRIFT {s}: in the spec, not in the code")
            bad += 1
        elif code[s] != spec_map[s]:
            print(f"DRIFT {s}: code {code[s]} != spec {spec_map[s]}")
            bad += 1

    dist = {}
    for s, (a, l, u, c, r) in spec_map.items():
        dist[c] = dist.get(c, 0) + 1
    print(f"streams: spec {len(spec_map)}, code {len(code)}")
    print(f"class distribution: {dict(sorted(dist.items()))}")
    declared = (dist.get("measured", 0), dist.get("mixed", 0), dist.get("narrated", 0))
    if declared != (19, 16, 6):
        print(f"DRIFT the spec's own §1.8 claims 19/16/6, this table gives {declared}")
        bad += 1

    if bad:
        print(f"\n{bad} drift(s)")
        return 1
    print("\nregistry agrees: 41 streams checked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())