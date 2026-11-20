#!/usr/bin/env python3
"""Measure what the suite costs, per file, so "the tests are slow" becomes a number.

WHY (plan 16.2 O3). 110 test files and nothing recorded how long they take or which dominate. The
suite is the iteration cost, paid on every change, and "the tests are slow" is not a fact an
engineer can act on - knowing which four files to look at is.

WHAT IT DOES. Counts test functions per file (AST, so it does not import the suite), then TIMES the
named files by running them. Timing is opt-in and named, because the full suite is ~15 minutes and
a measurement nobody waits for is a measurement nobody gets.

Usage:
    python3 tools/measure_suite.py                 # counts only, instant
    python3 tools/measure_suite.py --time 5        # also time the 5 heaviest
    python3 tools/measure_suite.py --time 5 --json  # machine-readable

WHY THE COUNT IS AST AND NOT IMPORT. Importing every test module to count functions runs the
modules' own import side effects, which is exactly the cost this script exists to measure - so the
count would be slow and the timing would be measuring the wrong thing.
"""

from __future__ import annotations

import ast
import json
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"


def count_tests(path: pathlib.Path) -> int:
    """Test functions in one file, by AST. A parse error counts 0 rather than aborting."""
    try:
        tree = ast.parse(path.read_text(errors="replace"))
    except SyntaxError:
        return 0
    return sum(
        1 for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name.startswith("test_")
    )


def main() -> int:
    time_n = 0
    as_json = "--json" in sys.argv
    if "--time" in sys.argv:
        time_n = int(sys.argv[sys.argv.index("--time") + 1])

    rows = []
    for f in sorted(TESTS.glob("test_*.py")):
        rows.append({"file": f.name, "module": f"tests.{f.stem}", "tests": count_tests(f)})
    rows.sort(key=lambda r: (-r["tests"], r["file"]))

    total = sum(r["tests"] for r in rows)
    print(f"{len(rows)} test files, {total} test functions", flush=True)

    timed = []
    for r in rows[:time_n]:
        start = time.time()
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", r["module"]],
            cwd=ROOT, capture_output=True, timeout=900)
        elapsed = round(time.time() - start, 1)
        tail = proc.stderr.decode(errors="replace").strip().splitlines()
        summary = next((ln for ln in reversed(tail) if ln.startswith("Ran ")), "")
        r["seconds"] = elapsed
        r["result"] = summary
        timed.append(r)
        print(f"  {elapsed:8.1f}s  {r['tests']:4} tests  {r['file']}"
              + (f"   [{summary}]" if summary else ""), flush=True)

    if as_json:
        print(json.dumps({"files": len(rows), "test_functions": total,
                          "heaviest": rows[:10], "timed": timed}, indent=1))
    else:
        print("\nheaviest by test count:")
        for r in rows[:10]:
            print(f"  {r['tests']:4}  {r['file']}")
        if timed:
            slowest = max(timed, key=lambda r: r["seconds"])
            print(f"\nslowest timed: {slowest['file']} at {slowest['seconds']}s "
                  f"({slowest['tests']} tests, "
                  f"{slowest['seconds'] / max(slowest['tests'], 1):.2f}s per test)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())