#!/usr/bin/env python3
"""lifeos_review — the body of the strategy-review seat: both queues, one screen.

    lifeos_review.py [--config FILE] [--genome DIR] [--date YYYY-MM-DD]

WHY THIS EXISTS. Gap 6: the genome can say what is *ready to be committed* and the lens can say
what is *unread*, and no seat reads both — so the weekly review asks a question neither system can
answer alone. The Agent Spec's weekly review is the only manual ritual, and its step 3 is *check
direction*: this is the read that feeds it.

WHAT IT DOES NOT DO. It writes nothing. It shells out to nothing it cannot name: the genome view is
read with the local `scripts/genome` when present, and when it is absent the review says so rather
than printing an empty section -- the same rule the weekly report's honest footer follows.

REGISTERING IT. The seat is an instance operation ($HOLON_HOME), not a repo artefact; this script is
the body it would run, kept here so the body is tested rather than described.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def genome_view(genome: str, view: str, script: Path | None = None) -> tuple[bool, str]:
    """(ran, output). A missing CLI is a gap, never an empty section.

    `script` is a parameter so the missing-CLI branch can be driven by a test rather than asserted.
    """
    script = script or (ROOT / "scripts" / "genome")
    if not script.exists():
        return False, "the genome CLI is not present in this checkout"
    try:
        # `genome view` takes a NAME only; the pipeline root is the working directory. The first
        # draft passed --root, which the CLI does not accept, and then ignored `genome` entirely --
        # a flag that silently does nothing is the same lie as a default that fires unset.
        cwd = genome if Path(genome).is_dir() else str(ROOT)
        p = subprocess.run([str(script), "view", view],
                           capture_output=True, text=True, timeout=60, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"the genome view did not run: {e}"
    if p.returncode != 0:
        return False, f"the genome view exited {p.returncode}: {p.stderr.strip()[:200]}"
    return True, p.stdout.strip()


def brief(config: str | None, genome: str, date: str | None,
          token_file: str | None = None) -> tuple[bool, str]:
    """The weekly brief, run in-process so there is no second config or token path."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import lifeos_report as lr

    try:
        cfg = lr.load_config(config)
        token = lr.token_from(token_file)
        r = lr.collect(cfg, lr.Notion(token), genome, _date(date))
    except (lr.NotionError, SystemExit, OSError, ValueError) as e:
        return False, f"the weekly brief did not run: {e}"
    return True, lr.render(r, brief=True)


def _date(date: str | None):
    import datetime as dt
    return dt.date.fromisoformat(date) if date else dt.date.today()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lifeos_review", description=__doc__.splitlines()[0])
    p.add_argument("--config", help="JSON with the Notion data-source ids")
    p.add_argument("--genome", default="goal-pipeline", help="the goal-pipeline root")
    p.add_argument("--date", help="any date inside the week (default: today)")
    p.add_argument("--token-file", help="file holding the Notion token (never inline)")
    a = p.parse_args(argv)

    ok, text = brief(a.config, a.genome, a.date, a.token_file)
    print(text if ok else f"# Life-OS review\n\n! {text}")

    ran, view = genome_view(a.genome, "stage-goals")
    print("\n## Genome: stage goals (what is ready to commit)")
    print(view if ran else f"  ! {view}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())