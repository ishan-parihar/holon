"""Canonical incident cause-family classifier (leaf module).

Extracted from `holon.execution.digest` so `briefing` and `digest` form a strict DAG
(`digest -> briefing -> incident_cause`) with zero circular imports.
"""

from __future__ import annotations

import re

# The message kinds every Chair inbox / briefing surface shows. Kept in this leaf module so
# `briefing` and `digest` form a strict DAG (`digest -> briefing -> incident_cause`).
CHAIR_MESSAGE_KINDS = ("question", "request", "dm", "proposal")


def incident_cause(title: str) -> str:
    """The cause family of an incident row, from its subject.

    One derivation for every surface that groups incidents — the briefing's
    Tier-1, the UX inbox, batch triage — so a "doctor reports" incident groups
    identically wherever it is read.
    """
    subj = re.sub(r"^incident:\s*", "", str(title or ""), flags=re.I).strip()
    head = subj.split(":")[0].split("—")[0].strip().lower()
    head = re.sub(r"[^a-z0-9 ]+", " ", head).strip()
    words = [w for w in head.split() if w]
    if words and words[0] in ("the", "a", "an") and len(words) > 1:
        words = words[1:]
    return " ".join(words[:2]) or "unclassified"
