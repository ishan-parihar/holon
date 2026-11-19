#!/usr/bin/env python3
"""The scheduled-loop census (R4; plan §14 "instrument the [UNCONFIRMED] baselines").

The prior rounds named "15 scheduled loops" repeatedly and never counted them. This does, and it
answers the question the number was standing in for: **do the loops overlap, and if so, on what?**

WHAT IT MEASURES

  1. every cadence key in `DEFAULT_CONFIG` that has a reader in `holon/` (a key nobody reads is a
     loop that does not exist, however it reads in the config);
  2. each key's default value and unit, and whether the default is OFF (0 / false);
  3. which tick body reads each one — i.e. whether two loops share a single pass, which is the
     difference between fifteen loops and fifteen *schedules*;
  4. which cadence keys share a value, which is the crude form of "these two fire together".

WHAT IT DELIBERATELY DOES NOT MEASURE

  * **Queue depth** at the five chokepoints. That needs a running instance, and measured 2026-11-20
    the A-side instance home's `work.db` has **zero tables** (8 KB, `sqlite_master` empty), so there
    is no A-side runtime to read. A queue depth borrowed from the venture runtime would violate
    AGENTS.md law 10, so this script reports the chokepoints as structural (one each) and leaves the
    depth `[UNCONFIRMED]` rather than filling it from the other stack.

Run from the repo root: python3 research/audits/context-pack-2026-11-19-round1/measure_loops.py
"""
import ast
import collections
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]

# The five single points of serialisation, named because the census is asked about them.
CHOKEPOINTS = [
    ("the Chair key", "holon/execution/security.py", "one per instance"),
    ("the agent UID", "holon/execution/isolation.py", "one identity across every agent process"),
    ("the broker", "holon/execution/isolation.py", "one loop every agent read crosses"),
    ("the heartbeat", "holon/execution/service.py", "one periodic doctor pass"),
    ("the write chain", "holon/execution/work.py", "one writer, one total order (Work._set)"),
]


# `_days` is ambiguous: `dept_retro_days` is how OFTEN, `probation_days` and `expire_days` are how
# LONG. The distinction is not in the name and not reliably in the reader, so it is declared here
# rather than guessed by a regex -- a census that hides a judgement call is a census nobody can argue
# with.
DURATIONS = {"probation_days", "expire_days"}


def default_config() -> dict:
    """DEFAULT_CONFIG, imported rather than parsed.

    The first version parsed the AST and evaluated the literal. That failed twice: the dict references
    a module constant (`context.DEFAULT_BUDGET_CHARS`), and a `NameError` from a `compile`+`eval` is a
    worse failure than an ImportError because it looks like a defect in the subject. Importing the
    module is safe here -- it is stdlib-only, and importing it does not open a database (the kernel
    opens databases in `Kernel.__init__`, not at module scope).
    """
    import os
    import sys
    import tempfile

    os.environ.setdefault("HOLON_HOME", tempfile.mkdtemp(prefix="holon-census-"))
    sys.path.insert(0, str(REPO))
    from holon.execution.service import DEFAULT_CONFIG

    return DEFAULT_CONFIG


def cadence_keys(cfg: dict) -> dict:
    out = {}
    for section, body in cfg.items():
        if not isinstance(body, dict):
            continue
        for k, v in body.items():
            if re.search(r"(_every_min|_every_h|_days|_successes|_threshold|_samples)$", k):
                out[k] = {"section": section, "default": v}
    return out


def readers_of(key: str) -> list[str]:
    """Files under holon/ that read the key. The config module itself declares it, so it is excluded
    -- a declaration is not a reader."""
    hits = []
    for p in sorted((REPO / "holon").rglob("*.py")):
        if "vendor" in p.parts:
            continue
        t = p.read_text(errors="replace")
        if f'"{key}"' in t or f"'{key}'" in t:
            if p.name == "config.py":
                continue
            hits.append(str(p.relative_to(REPO)))
    return hits


def main() -> int:
    cfg = default_config()
    keys = cadence_keys(cfg)
    rows = []
    for k, meta in sorted(keys.items()):
        r = readers_of(k)
        v = meta["default"]
        off = v in (0, False, "", None)
        # A CADENCE KEY IS NOT A LOOP. `_every_min` / `_every_h` / `_every_days` fire on a clock;
        # `_days` is a duration or a retention window, and `_threshold` / `_successes` / `_samples`
        # are counts a loop compares against. The first version of this census called all 13
        # non-zero keys "loops" and reported 13 -- which is the same category error the review rounds
        # kept catching: a count that measures the wrong population is worse than no count.
        if re.search(r"_every_(min|h|days)$", k):
            kind = "periodic"
        elif re.search(r"(_threshold|_successes|_samples|_breach_days)$", k):
            kind = "threshold"
        elif meta["section"] == "retention":
            kind = "window"          # runs_days, messages_days: how long to KEEP, not how often
        elif re.search(r"_days$", k) and k not in DURATIONS:
            kind = "periodic"        # dept_retro_days: a cadence written as a day count
        else:
            kind = "window"
        rows.append({
            "key": k,
            "section": meta["section"],
            "default": v,
            "off_by_default": off,
            "readers": r,
            "kind": kind,
            "is_a_loop": bool(r) and not off and kind == "periodic",
        })

    live = [r for r in rows if r["is_a_loop"]]
    by_value = collections.defaultdict(list)
    for r in live:
        by_value[str(r["default"])].append(r["key"])

    out = {
        "cadence_keys": len(rows),
        "off_by_default": sum(1 for r in rows if r["off_by_default"]),
        "live_loops": len(live),
        "rows": rows,
        "sharing_a_value": {v: ks for v, ks in by_value.items() if len(ks) > 1},
        "chokepoints": [{"name": n, "file": f, "shape": s,
                         "depth_measured": False} for n, f, s in CHOKEPOINTS],
        "queue_depth": "UNCONFIRMED -- no A-side instance: the A-side work.db has zero tables",
    }
    print(json.dumps(out, indent=1))
    print(f"\n{len(live)} live loops of {len(rows)} cadence keys; "
          f"{out['off_by_default']} off by default.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())