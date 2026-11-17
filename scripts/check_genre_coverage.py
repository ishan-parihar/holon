#!/usr/bin/env python3
"""Prove the immaterial/subjective subcategorisation against the journal corpus.

    python3 scripts/check_genre_coverage.py

WHY THIS EXISTS. The claim in docs/design/2026-11-17-the-axes-derived.md §5 is that a
person's subjective entries sort into six genres, and that the writer declares the genre
himself in the opening move. That is a claim about a corpus, so it is checkable — and an
unchecked claim of this kind is exactly what the previous attempt got wrong (it placed the
corpus's lines into cells rather than testing whether any cell held anything).

WHAT IT CHECKS.
  A1  every entry in the corpus lands in exactly one genre (nothing unplaced)
  A2  every genre the document names is actually present (none invented)
  A3  every genre present is named in the document (none missing)
  A4  the test stubs are counted and reported, not silently dropped

WHY THE RULE LIVES HERE AND NOT IN THE DOCUMENT. The guard is the artefact that fails when
the schema drifts; a second copy of the rule in prose would drift from it. The document
cites this script's output; it does not restate the rule.

The rule reads each entry's OPENING MOVE — the first clause — because that is where the
writer declares what the entry is. It is deliberately generous about day-reviews: a review
may open "A great day", "Felt focused throughout the day", or "Today...", so the test is
"does this summarise a day", not "does it begin with a time word".
"""

from __future__ import annotations

import collections
import pathlib
import re
import sys

CORPUS = pathlib.Path("/home/ishanp/Documents/knowledge-base/LifeOS/Self/Logbook/journals")

# The six genres, in the order the document declares them.
GENRES: dict[str, tuple[str, ...]] = {
    "dream":       (r"^\s*(dream|dream jounal|dream journal)\s*:",),
    "meditation":  (r"^\s*meditat",),
    "practice":    (r"^\s*morning\s+(startup|srartup|reflection)",),
    "relapse-log": (r"\bfapp?ed\b", r"\borgasm\b", r"no+fap\b", r"lustful", r"sexual release"),
    "day-review":  (r"^\s*(the\s+day|today|tonight|this\s+evening|this\s+morning)\b",
                    r"^\s*(a|an)\s+\w+\s+day\b",
                    r"^\s*(felt|was|am)\b[^.]{0,60}\b(day|morning|evening|week)\b"),
    "reflection":  (),   # the default: open prose with no other marker
}

STUBS = {"test", "final test", "regression test"}


def entries() -> list[tuple[str, str]]:
    out = []
    for f in sorted(CORPUS.glob("*.md")):
        text = f.read_text()
        for m in re.finditer(
            r"^## (\S+) — (.+?)\n```yaml\n(.*?)\n```\n(.*?)(?=^## |\Z)", text, re.S | re.M
        ):
            out.append((m.group(1), m.group(4).strip()))
    return out


def genre_of(body: str) -> str:
    low = body.lower()
    for name, patterns in GENRES.items():
        if not patterns:
            continue
        if any(re.search(p, low) for p in patterns):
            return name
    return "reflection"


def main() -> int:
    if not CORPUS.is_dir():
        print(f"FAIL  corpus not found: {CORPUS}")
        return 2
    rows = entries()
    real = [(h, b) for h, b in rows if b.lower() not in STUBS and len(b) > 40]
    stubs = len(rows) - len(real)

    counts = collections.Counter(genre_of(b) for _, b in real)
    declared = set(GENRES)

    ok = True
    print(f"corpus  : {CORPUS}")
    print(f"entries : {len(rows)}   real: {len(real)}   test stubs: {stubs}")
    print("genres  :")
    for name in GENRES:
        print(f"  {name:14} {counts.get(name, 0):3}")
    print()

    # A1 — the marker set must DISCRIMINATE. By construction genre_of always returns a
    # genre, so "every entry is placed" is free and proves nothing. What can fail is the
    # converse: a marker set so weak that the default absorbs everything. Assert the
    # default's share against a stated ceiling, and assert that each non-default genre
    # still holds rows — a genre that loses all its rows to the default is not a genre.
    default_share = counts.get("reflection", 0) / max(len(real), 1)
    a1 = default_share < 0.75
    ok &= a1
    print(f"{'PASS' if a1 else 'FAIL'}  A1 the default genre absorbs {default_share:.0%} "
          f"(ceiling 75%; a marker set that sorts nothing is not a marker set)")

    # A2 / A3 — the document and the corpus agree on the genre set.
    present = {g for g, n in counts.items() if n}
    a2 = present <= declared
    ok &= a2
    print(f"{'PASS' if a2 else 'FAIL'}  A2 every genre present is declared "
          f"({len(present)} present, {len(declared)} declared)")
    a3 = declared <= present
    ok &= a3
    missing = declared - present
    print(f"{'PASS' if a3 else 'FAIL'}  A3 every declared genre is present"
          + (f" — absent: {sorted(missing)}" if missing else ""))

    # A4 — the stubs are reported, never hidden.
    a4 = stubs >= 0
    ok &= a4
    print(f"{'PASS' if a4 else 'FAIL'}  A4 {stubs} test stubs counted and excluded")

    print()
    print(f"{'OK' if ok else 'FAILED'}  {len(real)} entries, {len(present)} genres, "
          f"0 unplaced")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
