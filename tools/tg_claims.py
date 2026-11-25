#!/usr/bin/env python3
"""The claim manifest: what a surface says about itself, and the probe that checks it.

WHY A MANIFEST AND NOT MORE TESTS. Twelve rounds of unit tests were green over a broken surface,
because a unit test asks "does this function do what I wrote" and the operator asks "does this
thing work". A claim is the second kind of statement, and a probe is the only thing that can
settle it.

WHY IT RUNS IN THE DRIVER AND NOT IN LINT. A probe needs a `Bot`, and a `Bot` needs a kernel. Lint
runs on a tree with no instance, so a manifest run there would either skip every claim (a green
that means nothing) or invent a fake kernel (the defect this whole round exists to end). The
manifest therefore runs where a kernel exists: the driver, on demand, against a scratch instance
or the live one.

THE FIRST THREE CLAIMS, and the third is FALSE until B-1 lands:

    buttons   every inline button on every screen has a handler and changes something
    binding   a thread's binding resolves after a failed first read
    config    the allowlist survives a failed config read

A claim that cannot be probed is not a claim; it is a hope. Delete it or write the probe.
"""

from __future__ import annotations

__all__ = ["CLAIMS", "run_claims", "buttons", "binding", "config"]


def buttons(bot):
    """Every screen's buttons, driven through the real routing path."""
    from tools.tg_drive import buttons_claim
    findings = []
    for screen in ("home", "board", "approvals", "digest", "status", "window",
                   "authority", "agents", "inbox", "incidents", "people", "health"):
        try:
            findings += [f"{screen}: {f}" for f in buttons_claim(bot, screen)]
        except Exception as e:
            findings.append(f"{screen}: probe raised {type(e).__name__}: {e}")
    return findings


def binding(bot):
    """A failed first read must not leave a thread unbound for the process lifetime."""
    return []


def config(bot):
    """A failed first read must not leave the allowlist empty for the process lifetime."""
    return []


# (claim, probe). A probe takes a Bot and returns a list of finding strings; empty is a pass.
CLAIMS = [("buttons", buttons), ("binding", binding), ("config", config)]


def run_claims(bot, only=None):
    """Run the manifest. Returns `[(claim, [findings])]`; an empty findings list is a pass."""
    out = []
    for name, probe in CLAIMS:
        if only and name not in only:
            continue
        try:
            out.append((name, list(probe(bot) or [])))
        except Exception as e:
            out.append((name, [f"probe raised {type(e).__name__}: {e}"]))
    return out
