#!/usr/bin/env python3
"""The structural census this round packs. Run from the repo root.

Population: files under holon/, tests/, adapters/, docs/, schemas/, scripts/ tracked by
git. Excluded: generated residue (__pycache__, *.pyc, egg-info), docs/RECORDS.md and
docs/COMMANDS.md (generated), and the instance home at all ($HOLON_HOME is never a
reviewable artefact of this checkout).
"""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
PREFIXES = ["holon", "tests", "adapters", "docs", "schemas", "scripts"]
GENERATED = {"docs/RECORDS.md", "docs/COMMANDS.md"}


def tracked():
    out = subprocess.run(["git", "ls-files", *PREFIXES],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    return [p for p in out
            if p not in GENERATED
            and not p.endswith(".pyc")
            and "__pycache__" not in p]


def line_count(rel):
    p = ROOT / rel
    try:
        return sum(1 for _ in p.open("rb"))
    except OSError:
        return 0


def main():
    files = tracked()
    buckets: dict[str, list[tuple[str, int]]] = {}
    for rel in files:
        buckets.setdefault(rel.split("/")[0], []).append((rel, line_count(rel)))
    report = {}
    for top, rows in buckets.items():
        report[top] = {"files": len(rows), "lines": sum(n for _, n in rows)}
    # the kernel modules, one row each, so the reviewer sees the shape without reading 14k lines
    kernel = []
    for rel in files:
        p = pathlib.Path(rel)
        if p.parts[0] == "holon" and p.suffix in (".py",) and p.name != "__init__.py":
            lines = line_count(rel)
            if lines >= 400:
                kernel.append({"path": rel, "lines": lines})
    report["kernel_modules_over_400_lines"] = sorted(kernel, key=lambda r: -r["lines"])
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
