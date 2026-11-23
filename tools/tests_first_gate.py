#!/usr/bin/env python3
"""The tests-first gate (AGENTS.md law 9): a code change must arrive with its tests.

`AGENTS.md` §Laws claims all ten laws are "enforced by `holon lint`, `holon doctor` and the
tests". `research/audits/context-pack-2026-11-19-round1/MEASURED-LAWS.md` measured the claim and
found nine of ten have a mechanism. Law 9 -- **tests first** -- has none, and it cannot have one in
the kernel: a process law is about the commit, not the tree, and the bytes cannot say whether the
tests came first.

So the mechanism has to be where the commit lives, which is CI. This is that gate.

WHAT IT CHECKS. Given the files a commit (or a push) touched, a change under `holon/`, `adapters/`,
`install.py` or `tests/` must be accompanied by a change under `tests/`. It is not satisfied by the
tests that already exist -- a diff that only touches source with no test in the same commit is the
shape law 9 forbids.

WHAT IT DELIBERATELY DOES NOT CHECK.

  * Whether the tests are GOOD. That is a reviewer's job, and a gate that tried it would be noise.
  * Whether the tests came first in TIME. CI cannot see order, only co-presence; this enforces
    co-presence, which is the part that is checkable, and says so rather than claiming more.
  * Documentation or workflow-only commits. `docs/`, `.github/`, `research/`, `rehearsal/`, and the
    operator's own overlay trees are exempt by name, because a docs change has no test to bring.

USAGE. CI passes the commit; a human runs it on the last commit:

    python3 tools/tests_first_gate.py                     # the last commit (HEAD)
    python3 tools/tests_first_gate.py --commit <sha>      # a named commit
    python3 tools/tests_first_gate.py --files a.py b.py   # an explicit list

A bare run checks HEAD and SAYS SO in its output, because the pending change is what a human
usually means -- `--files` is the honest way to ask about work that is not committed yet.
"""
import argparse
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]

CODE = re.compile(r"^(holon/|adapters/|install\.py$|tools/)")
TESTS = re.compile(r"^tests/")

# Trees where a change carries no test obligation. `research/` is here because it holds the
# measurement scripts behind packed figures, which are evidence and not product.
EXEMPT = re.compile(r"^(docs/|\.github/|research/|rehearsal/|scripts/|README\.md$|AGENTS\.md$)")


def changed_files(commit: str | None) -> list[str] | None:
    """The files a commit touched, or None when git could not answer.

    None and [] are DIFFERENT answers, and conflating them made the gate report success for a
    refusal. MEASURED LIVE 2026-11-23: `python3 tools/tests_first_gate.py --commit HEAD~9999` --
    a ref that does not exist -- printed **"tests-first: ok (0 files checked)"** and exited 0,
    because `changed_files` returned `[]` on the git error and `audit([])` answers True (no code
    touched, nothing to bring). A gate that is green when it could not look is worse than one that
    fails: it is the one surface a human checks before believing law 9 held, and it says so in the
    same words as a real pass.

    A caller that cannot tell "git refused" from "the commit touched nothing" cannot report
    either honestly, so the failure travels as None and `main` says which happened.
    """
    if commit is None:
        commit = "HEAD"
    out = subprocess.run(["git", "diff-tree", "--no-commit-id", "--name-only", "-r", commit],
                         capture_output=True, text=True, cwd=REPO, check=False)
    if out.returncode != 0:
        return None
    return [ln for ln in out.stdout.splitlines() if ln]


def audit(paths: list[str]) -> tuple[bool, list[str]]:
    code = [p for p in paths if CODE.match(p)]
    tests = [p for p in paths if TESTS.match(p)]
    exempt = [p for p in paths if EXEMPT.match(p)]
    if not code:
        return True, exempt
    if not tests:
        return False, code
    return True, exempt


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AGENTS.md law 9: a code change brings its tests")
    ap.add_argument("--files", nargs="*", default=None, help="explicit file list (default: the last commit)")
    ap.add_argument("--commit", default="HEAD")
    args = ap.parse_args(argv)

    if args.files is not None:
        paths = args.files
    else:
        paths = changed_files(args.commit)
        if paths is None:
            # The refusal, named. Exit 2, not 1: 1 means "this change breaks law 9" and 2 means
            # "the question could not be asked" -- a caller that treats both as failure is right,
            # and one that prints the message needs to know which to print.
            print(f"tests-first: could not read {args.commit} from git "
                  f"(cwd {REPO}); the question was not asked, so nothing is proved",
                  file=sys.stderr)
            return 2
    ok, concern = audit(paths)

    if ok:
        print(f"tests-first: ok ({len(paths)} files checked, {args.files is not None and 'explicit list' or args.commit})")
        return 0
    print(f"tests-first: this change ({args.files is not None and 'explicit list' or args.commit}) "
          "touches kernel code with no test in the same change", file=sys.stderr)
    for p in concern:
        print(f"  {p}", file=sys.stderr)
    print("\nAGENTS.md law 9: tests first for any change to the graph, the contract, security or\n"
          "drivers. A fix for a real defect also takes a docs/REGRESSION.md row naming the guard.",
          file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())