#!/usr/bin/env python3
"""Addressability gate for the job pipeline.

The defect this exists to fix
-----------------------------
Every item is born with `visa_eligible: True` (`kb/kb.py:121` sets it as a template
default) and NOTHING ever recomputes it -- a grep for any assignment from a computation
returns nothing. 563 of 571 items therefore read `true`, including US-only roles that
publicly state "US citizen/visa only" and that a candidate in India cannot accept.

Meanwhile `capabilities/lead-score/score_lead.py` already computes the answer:
`SPONSOR_RE`, its negation guard, and `US_ONLY_ONSITE_RE` produce `sponsor_available` /
`sponsor_denied` -- but only as a +10/-20 nudge on the score, never written back.

So the pipeline captures roles it cannot convert, scores them highly, and lets them
consume the scarcest resource it has: a human's review time. This script computes the
field that is missing and reports (or writes) it.

Usage
-----
  addressability.py report  [--domain job] [--min-score 70]
  addressability.py check   --text "<job description>" [--title T] [--client C]
  addressability.py write   [--domain job]        # persist visa_eligible

Exit codes: 0 ok, 1 unaddressable items found, 2 usage/IO error.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

CHECKOUT = Path(os.environ.get("HOLON_HOME", "/home/ishanp/holon"))
DEPARTMENTS = CHECKOUT / "departments"

# --- regexes, kept identical in meaning to lead-score/score_lead.py ------------
SPONSOR_RE = re.compile(
    r"\b(visa\s+sponsor\w*|sponsor\w*\s+(?:work\s+)?visas?|"
    r"willing\s+to\s+sponsor|relocation\s+support|relocat\w*)\b", re.I)
SPONSOR_DENIED_RE = re.compile(
    r"\b(?:no\s+(?:visa\s+)?sponsorship|"
    r"(?:do(?:es)?\s+not|cannot|can't|unable\s+to|will\s+not)\s+"
    r"(?:(?:offer|provide)\s+(?:visa\s+)?sponsorship|sponsor(?:\s+visas?)?)|"
    r"(?:visa\s+)?sponsorship\s+"
    r"(?:(?:is|will\s+be)\s+)?(?:not\s+(?:available|offered|provided|supported)|unavailable)|"
    r"us\s+citizen(?:ship)?\s*(?:/|or)\s*visa\s*only)\b", re.I)
US_ONLY_ONSITE_RE = re.compile(
    r"\b(us\s+only|must\s+be\s+(?:in|based\s+in|located\s+in)\s+(?:the\s+)?us|"
    r"us[- ](?:based\s+)?on[- ]?site|"
    r"on[- ]?site\s+(?:position\s+)?(?:in|within)\s+(?:the\s+)?us)\b", re.I)

# Countries whose employers can hire the candidate without a visa.
OK_COUNTRIES = {"IN", "REMOTE", "UNKNOWN", ""}
# Non-US markets the profile targets; a role there needs sponsorship too.
SPONSORSHIP_MARKETS = {"US", "UK", "EU", "DE", "CA", "AU", "SG", "UAE", "UNSTRUCTURED"}


def assess(title: str, client: str, body: str) -> tuple[str, str]:
    """Return (visa_eligible, reason). 'unknown' is a valid answer -- say so.

    Never guess true. A default of true is exactly the bug being fixed.
    """
    text = " ".join(x for x in (title, client, body) if x)
    if not text.strip():
        return "unknown", "no text to assess"

    denied = SPONSOR_DENIED_RE.search(text)
    if denied:
        return "false", f"explicitly not sponsored: {denied.group(0)[:60]!r}"

    if US_ONLY_ONSITE_RE.search(text):
        # US-only on-site with no sponsorship offer = unactionable from India.
        if SPONSOR_RE.search(text):
            return "true", "US-only but relocation/sponsorship offered"
        return "false", "US-only on-site, no sponsorship offered"

    if SPONSOR_RE.search(text):
        return "true", "sponsorship or relocation affirmed"

    # No signal either way. A role that never mentions sponsorship and is not
    # explicitly remote is not something to assume eligibility for.
    if re.search(r"\bremote\b|\banywhere\b|\bworldwide\b|\bglobal\b", text, re.I):
        return "unknown", "remote/global but sponsorship unstated"
    return "unknown", "no sponsorship signal"


def iter_items(domain: str):
    """Yield (path, frontmatter_dict, body) for a department's KB items."""
    root = DEPARTMENTS / ("career-pipeline" if domain == "job" else domain)
    for path in sorted(glob.glob(str(root / "kb" / "items" / "*.md"))):
        try:
            raw = Path(path).read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        fm, body = {}, raw
        m = re.match(r"^---\n(.*?)\n---\n?(.*)$", raw, re.S)
        if m:
            for line in m.group(1).splitlines():
                if ":" in line and not line.startswith((" ", "\t", "-")):
                    k, v = line.split(":", 1)
                    fm[k.strip()] = v.strip().strip("\"'")
            body = m.group(2)
        yield path, fm, body


def as_float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def cmd_report(args) -> int:
    rows = []
    for path, fm, body in iter_items(args.domain):
        score = as_float(fm.get("match_score"))
        if score < args.min_score:
            continue
        verdict, reason = assess(fm.get("title", ""), fm.get("client", ""), body)
        rows.append({
            "file": Path(path).name,
            "title": fm.get("title", "")[:58],
            "client": fm.get("client", "")[:20],
            "score": score,
            "status": fm.get("status", ""),
            "field": fm.get("visa_eligible", "<unset>"),
            "assessed": verdict,
            "reason": reason,
        })

    print(f"domain={args.domain}  min_score={args.min_score}  items={len(rows)}")
    print()
    print("  assessed verdict :", dict(Counter(r["assessed"] for r in rows)))
    print("  stored field     :", dict(Counter(r["field"] for r in rows)))
    print()
    bad = [r for r in rows if r["assessed"] == "false"]
    if bad:
        print(f"=== NOT ADDRESSABLE ({len(bad)}) -- stored field says "
              f"{dict(Counter(r['field'] for r in bad))} ===")
        for r in sorted(bad, key=lambda x: -x["score"])[:args.top]:
            print(f"  {r['score']:5.0f}  {r['title'][:44]:44s} {r['client'][:14]:14s} "
                  f"stored={r['field']}")
            print(f"           -> {r['reason'][:96]}")
    return 1 if bad else 0


def cmd_check(args) -> int:
    verdict, reason = assess(args.title or "", args.client or "", args.text or "")
    print(f"visa_eligible: {verdict}")
    print(f"reason       : {reason}")
    return 0 if verdict != "false" else 1


def cmd_write(args) -> int:
    """Persist the computed verdict onto each item via kb.py."""
    root = DEPARTMENTS / ("career-pipeline" if args.domain == "job" else args.domain)
    kb = root / "kb" / "kb.py"
    if not kb.exists():
        print(f"ERROR: no kb.py at {kb}", file=sys.stderr)
        return 2
    changed = Counter()
    failed = 0
    for path, fm, body in iter_items(args.domain):
        verdict, _ = assess(fm.get("title", ""), fm.get("client", ""), body)
        want = {"true": "true", "false": "false", "unknown": "unknown"}[verdict]
        have = str(fm.get("visa_eligible", "")).lower()
        if want == have:
            continue
        r = subprocess.run(
            [sys.executable, str(kb), "update", Path(path).stem,
             "--field", f"visa_eligible={want}"],
            capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            # Do NOT count this as a change. Reporting "wrote N" for updates that
            # failed is the same class of lie as the vacuous green check.
            failed += 1
            print(f"  update failed {Path(path).stem}: "
                  f"{(r.stderr or r.stdout)[:120]}", file=sys.stderr)
            continue
        changed[f"{have or '<unset>'} -> {want}"] += 1
    print(f"wrote {sum(changed.values())} changes"
          + (f", {failed} FAILED" if failed else ""))
    for k, v in changed.most_common():
        print(f"  {k}: {v}")
    return 1 if failed else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("report", help="classify the queue and report")
    r.add_argument("--domain", default="job")
    r.add_argument("--min-score", type=float, default=0)
    r.add_argument("--top", type=int, default=20)
    r.set_defaults(fn=cmd_report)

    c = sub.add_parser("check", help="classify one posting")
    c.add_argument("--text", default="")
    c.add_argument("--title", default="")
    c.add_argument("--client", default="")
    c.set_defaults(fn=cmd_check)

    w = sub.add_parser("write", help="persist visa_eligible (uses kb.py)")
    w.add_argument("--domain", default="job")
    w.set_defaults(fn=cmd_write)

    args = p.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())