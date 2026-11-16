#!/usr/bin/env python3
"""Guard for the Life-OS sub-axis coverage claim.

The claim, from docs/design/2026-11-17-sub-axes-for-ratification.md §4:

    every one of the corpus's 48 lines lands in exactly one cell of the §3
    matrix, or is DROPPED with a stated reason.

That is a claim about a corpus, so this reads the corpus -- it does not read the
document's prose about the corpus and it does not carry its own copy of the line
list.  A line added to the corpus breaks this guard until the document places it,
and a line removed from the corpus breaks it until the document stops claiming it.

Checks
  A1  the corpus's lines and the document's placements are the same set
  A2  every placed cell is a declared cell in the §3 matrix, or DROPPED
  A3  every DROPPED row carries a non-empty reason
  A4  every declared cell holds >=1 line, unless §4 names it empty by design
  A5  no line is placed twice

Then it mutation-tests itself: three injected breaks, three caught.  A guard that has
never been seen to fail is not a guard.

Stdlib only (AGENTS.md law 1).  Exit 0 iff every check passes.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# _index.md is the registry, _template.md is the scaffold for authoring a new line.
# Neither is a line of intelligence, so neither is counted.
NON_LINES = {"_index", "_template"}

DOC_DEFAULT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "design"
    / "2026-11-17-sub-axes-for-ratification.md"
)
CORPUS_DEFAULT = Path(
    "/home/ishanp/Documents/knowledge-base/KosmOS/_Ontology/lines"
)

CELL_RE = re.compile(r"`([A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*)`")
BY_DESIGN_RE = re.compile(r"(?:no corpus line|empty) by design:\s*(.+)")


# --------------------------------------------------------------------------- corpus


def corpus_lines(corpus_dir: Path) -> set[str]:
    """Every line of intelligence in the corpus, by file, not by list."""
    if not corpus_dir.is_dir():
        raise SystemExit(f"corpus directory not found: {corpus_dir}")
    return {
        path.stem
        for path in corpus_dir.glob("*.md")
        if path.stem not in NON_LINES
    }


# ------------------------------------------------------------------------- document


def _sections(text: str) -> dict[str, str]:
    """Split on '## N · ' headings, keyed by the leading number."""
    out: dict[str, str] = {}
    current = None
    buf: list[str] = []
    for line in text.splitlines():
        m = re.match(r"^##\s+(\d+)\s*·", line)
        if m:
            if current is not None:
                out[current] = "\n".join(buf)
            current, buf = m.group(1), []
            continue
        if current is not None:
            buf.append(line)
    if current is not None:
        out[current] = "\n".join(buf)
    return out


def _cells(line: str) -> list[str]:
    return CELL_RE.findall(line)


def declared_cells(doc_text: str) -> list[str]:
    """The §3 matrix's first column, in order.  The matrix is the declaration."""
    matrix = _sections(doc_text).get("3")
    if matrix is None:
        raise SystemExit("no '## 3 ·' section: cannot read the matrix")
    cells: list[str] = []
    for row in matrix.splitlines():
        if not row.startswith("| `"):
            continue
        cols = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cols) < 2:
            continue
        cells.extend(_cells(cols[0]))
    if not cells:
        raise SystemExit("the §3 matrix declares no cells")
    dupes = {c for c in cells if cells.count(c) > 1}
    if dupes:
        raise SystemExit(f"§3 matrix declares a cell twice: {sorted(dupes)}")
    return cells


def placements(doc_text: str) -> dict[str, tuple[str, str]]:
    """line -> (cell, note), from the §4 coverage table."""
    coverage = _sections(doc_text).get("4")
    if coverage is None:
        raise SystemExit("no '## 4 ·' section: cannot read the coverage map")
    found: dict[str, tuple[str, str]] = {}
    for row in coverage.splitlines():
        if not row.startswith("| `"):
            continue
        cols = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cols) < 4:
            continue
        line = (_cells(cols[0]) or [None])[0]
        cell = (_cells(cols[2]) or [None])[0]
        note = cols[4] if len(cols) > 4 else ""
        if line is None or cell is None:
            continue
        if line in found:
            raise SystemExit(f"A5: line placed twice: {line}")
        found[line] = (cell, note)
    if not found:
        raise SystemExit("the §4 coverage map places no lines")
    return found


def empty_by_design(doc_text: str) -> set[str]:
    coverage = _sections(doc_text).get("4", "")
    m = BY_DESIGN_RE.search(coverage)
    return set(_cells(m.group(1))) if m else set()


# --------------------------------------------------------------------------- checks


class Failed(Exception):
    pass


def check(lines: set[str], cells: list[str], placed: dict[str, tuple[str, str]],
          empty: set[str]) -> list[str]:
    problems: list[str] = []

    unplaced = sorted(lines - set(placed))
    if unplaced:
        problems.append(f"A1: {len(unplaced)} corpus line(s) unplaced: {unplaced}")

    invented = sorted(set(placed) - lines)
    if invented:
        problems.append(f"A1: {len(invented)} placed line(s) not in the corpus: {invented}")

    known = set(cells) | {"DROPPED"}
    for line, (cell, _note) in sorted(placed.items()):
        if cell not in known:
            problems.append(f"A2: {line} -> undeclared cell {cell}")

    for line, (cell, note) in sorted(placed.items()):
        if cell == "DROPPED" and not note.strip():
            problems.append(f"A3: {line} is DROPPED with no stated reason")

    held = {cell for cell, _ in placed.values()} - {"DROPPED"}
    for cell in cells:
        if cell not in held and cell not in empty:
            problems.append(f"A4: declared cell {cell} holds no corpus line and is not "
                            f"named empty by design")

    return problems


def report(cells: list[str], placed: dict[str, tuple[str, str]]) -> None:
    counts = {cell: 0 for cell in cells}
    dropped = 0
    for cell, _ in placed.values():
        if cell == "DROPPED":
            dropped += 1
        else:
            counts[cell] += 1
    width = max(len(c) for c in cells)
    for cell in cells:
        print(f"  {cell:<{width}}  {counts[cell]:>2}")
    print(f"  {'DROPPED':<{width}}  {dropped:>2}")
    print(f"  {'TOTAL':<{width}}  {len(placed):>2}")


def mutation_test(lines: set[str], cells: list[str], placed: dict[str, tuple[str, str]],
                  empty: set[str]) -> None:
    """Three injected breaks.  Each must be caught, or this guard is decoration."""
    caught = 0

    # 1. drop a placement -> A1
    broken = dict(placed)
    victim = sorted(broken)[0]
    del broken[victim]
    if check(lines, cells, broken, empty):
        caught += 1
        print(f"  caught: removing {victim} (A1)")
    else:
        print(f"  MISSED: removing {victim}")

    # 2. point a placement at an undeclared cell -> A2
    broken = dict(placed)
    victim = sorted(broken)[0]
    broken[victim] = ("phy-invented", "mutant")
    if check(lines, cells, broken, empty):
        caught += 1
        print(f"  caught: {victim} -> undeclared cell (A2)")
    else:
        print(f"  MISSED: {victim} -> undeclared cell")

    # 3. blank a DROPPED reason -> A3
    dropped = sorted(k for k, (c, _) in placed.items() if c == "DROPPED")
    if dropped:
        broken = dict(placed)
        broken[dropped[0]] = ("DROPPED", "")
        if check(lines, cells, broken, empty):
            caught += 1
            print(f"  caught: {dropped[0]} DROPPED with no reason (A3)")
        else:
            print(f"  MISSED: {dropped[0]} DROPPED with no reason")
    else:
        print("  skipped: no DROPPED row to blank")

    if caught != 3:
        raise SystemExit(f"mutation test failed: {caught}/3 breaks caught")
    print(f"  mutation test: {caught}/3 breaks caught")


# ----------------------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--doc", type=Path, default=DOC_DEFAULT)
    ap.add_argument("--corpus", type=Path, default=CORPUS_DEFAULT)
    args = ap.parse_args()

    lines = corpus_lines(args.corpus)
    doc_text = args.doc.read_text(encoding="utf-8")
    cells = declared_cells(doc_text)
    placed = placements(doc_text)
    empty = empty_by_design(doc_text)

    problems = check(lines, cells, placed, empty)

    print(f"corpus   : {args.corpus} ({len(lines)} lines)")
    print(f"document : {args.doc.name}")
    print(f"cells    : {len(cells)} declared, {len(placed)} lines placed, "
          f"{len(placed) - sum(1 for c, _ in placed.values() if c == 'DROPPED')} placed "
          f"in cells, {sum(1 for c, _ in placed.values() if c == 'DROPPED')} dropped")
    print("per cell :")
    report(cells, placed)

    if problems:
        print("\nFAIL")
        for p in problems:
            print(f"  {p}")
        return 1

    print("\nPASS  A1 corpus == placements (nothing unplaced, nothing invented)")
    print("PASS  A2 every cell declared in the §3 matrix, or DROPPED")
    print("PASS  A3 every DROPPED row carries a reason")
    print("PASS  A4 every declared cell holds a line or is named empty by design")
    print("PASS  A5 no line placed twice")
    print("\nmutation test (the guard must be seen to fail):")
    mutation_test(lines, cells, placed, empty)
    print(f"\nOK  {len(lines)} lines, {len(cells)} cells, 0 unplaced, 0 double-placed")
    return 0


if __name__ == "__main__":
    sys.exit(main())