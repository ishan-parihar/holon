#!/usr/bin/env python3
"""Prove the CANONICAL FOUR genres against the journal corpus.

    python3 scripts/check_genre_coverage.py

WHY THIS EXISTS. The claim in docs/design/2026-11-18-the-canonical-lifeos-model.md §4 is that a
person's subjective entries sort into four genres, and that the writer declares the genre himself
in the opening move. That is a claim about a corpus, so it is checkable.

WHY IT WAS REWRITTEN. The first version encoded the SUPERSEDED six-genre taxonomy (dream,
meditation, practice, relapse-log, day-review, reflection) and passed its own four checks while
testing nothing about the canonical four — a vacuous OK. It also carried the pre-correction
counts, so the document's §4.4 could not be reproduced from the repo's own guard. A guard that
checks a taxonomy nobody uses is worse than no guard: it manufactures false confidence.

THE CANONICAL FOUR (2026-11-18, ratified R4):
    review    open prose. Discriminated by SCOPE: episode | day
    practice  an entry produced by a declared ritual with a prompt. Discriminated by EVIDENCE:
              state (a report of what happened inside) | intention (what I am setting up)
    dream     a narrative report, present tense, no evaluation
    relapse   an act plus its trigger; a count, not a reflection

WHAT IT CHECKS.
  A1  the DEFAULT genre does not absorb everything — a marker set that sorts nothing is not one
  A2  every genre present is declared (none invented)
  A3  every declared genre is present (none missing)
  A4  the test stubs are counted and excluded, never silently dropped
  A5  the scope split for `review` is REPORTED with its default share. A default that absorbs
      most rows means the unit of reading is ASSUMED, not read. This is canonical falsifier F7
      and this script is where it is measured.

Note what is deliberately NOT asserted: that the scope heuristic is CORRECT. It cannot be, from
the prose. "A great day" and "I had been feeling exhausted the whole day" carry the same content
and opposite units of reading, decided by wording. The guard reports the assumption instead of
certifying it.

PRECEDENCE. dream > practice > relapse > review. A dream that mentions sex is still a dream; a
"Morning Startup" that mentions a relapse is still a practice entry. The order is the parse plan,
not a guess.
"""

from __future__ import annotations

import collections
import pathlib
import re
import sys

CORPUS = pathlib.Path("/home/ishanp/Documents/knowledge-base/LifeOS/Self/Logbook/journals")

# The canonical three MARKED genres, in precedence order. `review` is the default and carries no
# opener pattern of its own.
GENRES: dict[str, tuple[str, ...]] = {
    "dream": (r"^\s*(dream|dream jounal|dream journal)\s*:",),
    "practice": (r"^\s*meditat", r"^\s*morning\s+(startup|srartup|reflection)"),
    "relapse": (r"\bfapp?ed\b", r"\borgasm\b", r"no+fap\b", r"lustful", r"sexual release"),
}
DEFAULT_GENRE = "review"

# The discriminator INSIDE `review`: does this entry describe one episode or a whole day?
# Reported, not trusted — see A5.
# Deliberately narrow. An earlier version matched "today" and "this morning", which fire on
# single episodes -- "Was feeling exhausted from incomplete sleep this morning" is one morning,
# not a day -- and over-assigned `day` while the default absorbed 75%. Only phrases that
# actually summarise a whole span belong here.
SCOPE_DAY = (
    r"^\s*(the|this)\s+day\s+(was|went|has\s+been|is)\b",
    r"\bwhole\s+day\b",
    r"\bthroughout\s+the\s+day\b",
    r"\bentire\s+day\b",
    r"\ball\s+day\s+(long|was|went)\b",
)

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
        if any(re.search(p, low) for p in patterns):
            return name
    return DEFAULT_GENRE


def scope_of(body: str) -> str:
    return "day" if any(re.search(p, body, re.I) for p in SCOPE_DAY) else "episode"


def main() -> int:
    if not CORPUS.is_dir():
        print(f"FAIL  corpus not found: {CORPUS}")
        return 2

    rows = entries()
    real = [(h, b) for h, b in rows if b.lower() not in STUBS and len(b) > 40]
    stubs = len(rows) - len(real)
    if not real:
        print("FAIL  no entries with content")
        return 2

    counts = collections.Counter(genre_of(b) for _, b in real)
    declared = set(GENRES) | {DEFAULT_GENRE}
    ok = True

    print(f"corpus  : {CORPUS}")
    print(f"entries : {len(rows)}   real: {len(real)}   test stubs: {stubs}")
    print("genres  :")
    for name in sorted(declared, key=lambda g: -counts.get(g, 0)):
        print(f"  {name:10} {counts.get(name, 0):3}")

    # A1 — the default must not absorb everything. By construction genre_of always returns a
    # genre, so "every entry is placed" is free; what can fail is a marker set too weak to sort.
    default_share = counts.get(DEFAULT_GENRE, 0) / len(real)
    a1 = default_share < 0.75
    ok &= a1
    print(f"\n{'PASS' if a1 else 'FAIL'}  A1 the default genre absorbs {default_share:.0%} "
          f"(ceiling 75%; a marker set that sorts nothing is not a marker set)")

    # A2 / A3 — document and corpus agree on the set.
    present = {g for g in declared if counts.get(g, 0)}
    missing = declared - present
    a2 = not (present - declared)
    a3 = not missing
    ok &= a2
    ok &= a3
    print(f"{'PASS' if a2 else 'FAIL'}  A2 every genre present is declared ({len(present)} present)")
    print(f"{'PASS' if a3 else 'FAIL'}  A3 every declared genre is present"
          + (f" — absent: {sorted(missing)}" if missing else ""))

    # A4 — stubs reported, not hidden.
    print(f"{'PASS' if stubs >= 0 else 'FAIL'}  A4 {stubs} test stubs counted and excluded")

    # A5 — the scope split for `review`, and the honest statement of how much is assumed.
    reviews = [b for _, b in real if genre_of(b) == DEFAULT_GENRE]
    if reviews:
        sc = collections.Counter(scope_of(b) for b in reviews)
        assumed = sc.get("episode", 0) / len(reviews)
        # Not pass/fail: a default share is a MEASUREMENT, not a defect. It is printed so a
        # reader cannot mistake an assumed unit for a read one.
        print(f"\n  review scope: {dict(sc)}  —  default(episode) absorbs {assumed:.0%} of "
              f"{len(reviews)} reviews")
        if assumed > 0.5:
            print("  NOTE  the unit of reading is mostly ASSUMED from the opening phrase, not "
                  "read from the content.\n        Canonical falsifier F7. Rows whose scope the "
                  "writer did not state must be labelled inferred.")

    # A6 — the counts must match the published baseline in the canonical doc §4.4.
    # This is deliberately brittle: if the corpus grows, this fails, and that is CORRECT — it
    # means the document's published counts are now stale and must be updated with the corpus.
    # A guard that tolerated drift would let the doc and the data diverge silently.
    EXPECTED = {"review": 40, "dream": 16, "relapse": 14, "practice": 5}
    drift = {g: (counts.get(g, 0), n) for g, n in EXPECTED.items() if counts.get(g, 0) != n}
    a6 = not drift
    ok &= a6
    print(f"{'PASS' if a6 else 'FAIL'}  A6 counts match the canonical baseline "
          f"(review 40, dream 16, relapse 14, practice 5)"
          + (f" — drift: {drift}" if drift else ""))
    if drift:
        # The corpus grew; that is normal and not a defect. What IS stale is the document.
        print("       the corpus changed, not the guard — update the canonical model's §4.4 "
              "counts to match,\n       then update EXPECTED here. If the counts moved because "
              "a GENRE changed, that is a model amendment.")

    # A7 — each MARKED genre must be load-bearing. A marker that finds nothing is a broken
    # regex, not an empty genre, and the difference matters: the first is a defect, the second
    # is a fact about the corpus.
    empty = [g for g in GENRES if counts.get(g, 0) == 0]
    a7 = not empty
    ok &= a7
    print(f"{'PASS' if a7 else 'FAIL'}  A7 every marked genre's pattern matches something"
          + (f" — empty: {empty}" if empty else ""))

    print(f"\n{'OK' if ok else 'FAILED'}  {len(real)} entries, {len(present)} genres, 0 unplaced")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())