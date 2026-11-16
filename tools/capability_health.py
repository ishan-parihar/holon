#!/usr/bin/env python3
"""Capability health: does every declared route resolve on this machine?

The kernel's lint already answers this (`bylaws.command`), but lint runs when an
operator asks for it. This runs on the fleet's smoke interval, so a route that stopped
resolving is named in the capability block — marked `(down)` — before a body spends a
session discovering it by failing.

A thin entry over the kernel's own answer: the resolution rule lives in
`holon/bylaws/units.py` (`resolve_token`), and this file must never grow a second copy
of it. Two copies of a resolver is how the lint and the isolation reach drifted apart
once already (units.py:252).

    python3 tools/capability_health.py [--home <path>]

Exit 0 when every declared route resolves. Exit 1 when one does not, naming it.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from holon.bylaws import units as units_mod  # noqa: E402
from holon.core.paths import Home  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="check that every declared capability route resolves")
    ap.add_argument("--home", default=None, help="the instance's home (defaults to $HOLON_HOME)")
    args = ap.parse_args(argv)

    home = Home.resolve(args.home or os.environ.get("HOLON_HOME"))
    problems = units_mod.command_problems(home)
    if not problems:
        print("capability health: ok — every declared route resolves")
        return 0
    print(f"capability health: {len(problems)} declared route(s) do not resolve here")
    for p in problems:
        print(f"  - {p['slug']}:{p['service']} ({p['key']}) names '{p['token']}', which resolves to nothing")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
