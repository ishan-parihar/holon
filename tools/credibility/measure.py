#!/usr/bin/env python3
"""`measure.py` — the engine's heartbeat: read every criterion, write the ledger.

    python3 tools/credibility/measure.py --goal goal.toml --out exports/credibility

Writes three artefacts beside `--out`:

* `gap-report.md`      — where you stand, how far off, why anything is unmeasured
* `reviewer-packet.md` — the same truth in the form a stranger can check in ten minutes
* `ledger.json`        — the machine-readable export the routines diff month to month

Exit codes are meant for a lane, not a person: **0** always, because a measurement that
found a failing surface has still done its job. The finding is in the report. An
exception is reserved for a goal file that does not parse — that is a defect in the
configuration, and a lane must not be able to call it a result.

The goal file is operator context and lives in `$HOLON_HOME` (law 6); this distribution
ships only the schema and an example.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from collectors import (GitHubCollector, RegistryCollector, Transport,  # noqa: E402
                        unmeasured)
from ledger import Goal, gap_report, measure, reviewer_packet, to_json  # noqa: E402
from readiness import WEIGHTS, audit_all, report as readiness_report  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="measure a credibility goal and write its ledger")
    p.add_argument("--goal", required=True, help="path to the goal TOML (operator context)")
    p.add_argument("--out", default="exports/credibility", help="output directory")
    p.add_argument("--repos", nargs="*", default=None, help="run the readiness pass over these repos")
    p.add_argument("--with-evidence", action="store_true", help="list the PRs behind the count")
    p.add_argument("--gate", action="store_true",
                   help="the distribution gate (law 3): exit 2 unless every named repo passes the floor")
    p.add_argument("--token-file", default=None,
                   help="a file whose first line is a GitHub token (granted via [isolation] reads)")
    p.add_argument("--cache-dir", default=None,
                   help="a directory to cache public responses in (default: none)")
    p.add_argument("--max-age-minutes", type=float, default=60.0,
                   help="response cache TTL in minutes (default 60)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    goal = Goal.load(args.goal)

    gh = GitHubCollector(goal.owner, Transport(
        token_file=getattr(args, "token_file", None),
        cache_dir=getattr(args, "cache_dir", None),
        cache_ttl_s=getattr(args, "max_age_minutes", 60) * 60.0,
    ))
    reg = RegistryCollector()

    # The gate runs FIRST and alone: it answers one question, and its exit code is a
    # contract the operation lane depends on. Failing it must not be buried in a report.
    if getattr(args, "gate", False):
        return _gate(goal, gh, args)

    rows = measure(goal, gh, reg)

    evidence = None
    if args.with_evidence:
        evidence = gh.prs_merged_external_list(days=365, limit=100)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "gap-report.md").write_text(gap_report(goal, rows), encoding="utf-8")
    (out / "reviewer-packet.md").write_text(
        reviewer_packet(goal, rows, evidence), encoding="utf-8"
    )
    (out / "ledger.json").write_text(
        json.dumps(to_json(goal, rows), indent=2), encoding="utf-8"
    )

    printed = False
    if args.repos is not None:
        repos = args.repos or []
        results = audit_all(gh, repos, goal.flagship)
        (out / "readiness.md").write_text(readiness_report(results, goal.flagship), encoding="utf-8")
        (out / "readiness.json").write_text(json.dumps(
            [{"repo": r.name, "passed": r.passed, "score": r.score,
              "missing": r.missing, "fix_list": r.fix_list()} for r in results], indent=2),
            encoding="utf-8")
        print(readiness_report(results, goal.flagship))
        printed = True

    print(gap_report(goal, rows))
    if printed:
        print("")
    print(f"wrote {out}/gap-report.md, {out}/reviewer-packet.md, {out}/ledger.json"
          + (", readiness.md, readiness.json" if printed else ""))
    return 0


def _gate(goal, gh, args) -> int:
    """Law 3 as a command: distribution is refused unless every named repo passes the floor.

    Exit 0 = the floor holds everywhere; 2 = it does not, and the failing repo plus its
    fix list are printed so the lane's failure names what to do. Never 1 — an internal
    error is a crash, and a lane must not confuse one with a refused pass.
    """
    repos = args.repos or []
    if not repos:
        print("--gate needs --repos: the gate is per repository, and a gate secured by "
              "default has nothing to check")
        return 2
    results = audit_all(gh, repos, goal.flagship)
    passed = [r for r in results if r.passed]
    failed = [r for r in results if not r.passed]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "readiness.json").write_text(json.dumps(
        [{"repo": r.name, "passed": r.passed, "score": r.score,
          "missing": r.missing, "fix_list": r.fix_list()} for r in results], indent=2),
        encoding="utf-8")
    if failed:
        print("GATE: FAIL — the readiness floor does not hold everywhere, so distribution "
              "is refused (law 3)\n")
        for r in failed:
            print(f"  {r.name}: score {r.score}/{sum(WEIGHTS.values())} — missing {', '.join(r.missing)}")
            for item in r.fix_list()[:4]:
                print(f"      - {item}")
        print()
        return 2
    print(f"GATE: PASS — {len(passed)} of {len(results)} repositories meet the floor")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
