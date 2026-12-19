#!/usr/bin/env python3
"""AD-006's falsifier: the axis model is four axes, and the old five stay retired.

AD-006 replaced the five-axis model with four. That is a claim about the genome, so it
can be checked rather than asserted -- which is the whole point of binding an AD to
something that runs (holon lint `ad.bound`).

Two ways it breaks, both measured on the corpus rather than assumed:

- a SUPERSEDED axis is `current` again -- the five-axis model creeping back one file at a
  time, which is how a ratified replacement actually gets undone in practice;
- a RATIFIED axis is missing or not `current` -- four axes is the decision, so three is a
         regression and five is the old model.

Read-only, no arguments, exits non-zero on the first violation class it finds so a caller
can gate on it. The axis ids are read from the corpus's own `id:`/`state:` fields, never
hard-coded, so adding a ninth axis file is reported rather than silently ignored.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

# AD-006's four ratified axes, by title. The ids are not pinned because a renumbering is
# legal and a title is what the decision actually names.
RATIFIED = {"physical", "immaterial / subjective", "material / systemic", "social"}
# The five the decision retired, by title.
RETIRED = {"psychological", "spiritual", "resourcefulness", "systemic"}


def axes(gp_dir: Path) -> list[tuple[str, str, str]]:
    out = []
    for f in sorted((gp_dir / "axes").glob("AX-*.md")):
        head = f.read_text(errors="replace")[:2000]
        def field(name: str) -> str:
            m = re.search(rf'(?im)^{name}\s*:\s*"?([^"\n]+)"?', head)
            return m.group(1).strip() if m else ""
        out.append((field("id") or f.stem[:5], field("state"), field("title")))
    return out


def resolve_goal_pipeline(explicit: str | None = None) -> Path | None:
    """Resolve `goal-pipeline/` in order: --goal-pipeline > $HOLON_HOME/holding/goal-pipeline > repo fallback."""
    if explicit:
        p = Path(explicit)
        return p if (p / "axes").is_dir() else None
    env_home = os.environ.get("HOLON_HOME")
    if env_home:
        cand = Path(env_home) / "holding" / "goal-pipeline"
        if (cand / "axes").is_dir():
            return cand
    root = next((p for p in Path(__file__).resolve().parents
                 if (p / "goal-pipeline" / "axes").is_dir()), None)
    return (root / "goal-pipeline") if root is not None else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AD-006 four-axes invariant check.")
    parser.add_argument("--goal-pipeline", default=None,
                        help="path to goal-pipeline/ (default: $HOLON_HOME/holding/goal-pipeline or repo fallback)")
    args = parser.parse_args(argv)
    gp = resolve_goal_pipeline(args.goal_pipeline)
    if gp is None:
        print("four-axes-current: no goal-pipeline/axes found", file=sys.stderr)
        return 1
    rows = axes(gp)
    if not rows:
        print("four-axes-current: no axes found -- the corpus moved", file=sys.stderr)
        return 1
    bad = 0
    current = {t.lower() for _, s, t in rows if s == "current"}
    for aid, state, title in rows:
        low = title.lower()
        if low in RETIRED and state == "current":
            print(f"{aid} '{title}' is current: AD-006 retired it", file=sys.stderr)
            bad += 1
        elif low in RATIFIED and state != "current":
            print(f"{aid} '{title}' is {state or 'unmarked'}: AD-006 ratified it", file=sys.stderr)
            bad += 1
    missing = RATIFIED - current
    for t in sorted(missing):
        print(f"no axis titled '{t}' is current: AD-006 ratified four", file=sys.stderr)
        bad += 1
    # AND THE OTHER DIRECTION. The two checks above ask "is each ratified axis current"; neither
    # asks "is anything ELSE current". A fifth `current` axis therefore passed with exit 0, and the
    # script even printed "four axes current, 9 total" -- asserting the number it had just shown to
    # be false. Measured 2026-11-21 by a fresh-context review round, against the invariant I
    # shipped that morning. The docstring already promised "five is the old model" and "adding a
    # ninth axis file is reported rather than silently ignored"; the code did neither.
    extra = current - RATIFIED
    for t in sorted(extra):
        print(f"axis titled '{t}' is current, and AD-006 ratified only four: "
              f"a fifth current axis is the old model back", file=sys.stderr)
        bad += 1
    if bad:
        return 1
    print(f"four axes current, {len(rows)} total; AD-006 holds")
    return 0


if __name__ == "__main__":
    sys.exit(main())