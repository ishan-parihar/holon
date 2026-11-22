"""The CRM bridge: the community plane's read of, and write to, the relationship store.

WHY A BRIDGE AND NOT AN IMPORT. The CRM is a capability brick (`capabilities/crm`) with its own
store, its own CLI (`rel-intel`) and its own outbound gate. The community department must not
import the brick's internals: the brick is relocatable, the department is not, and an import
turns the brick's module layout into the department's dependency. So the contract is argv and
JSON -- `rel-intel contacts context --json <slug>`, `rel-intel journal add ... --reason ...` --
which is the same discipline the department already keeps with the kernel.

WHAT THE CRM OWNS, AND WHAT IT DOES NOT. The CRM owns *who*: a member's record, tier, cadence,
and the journal of what has passed between you. The department owns *what was said*: the
Telegram surface, the voice, the grounding in the material. A reply needs both -- the CRM for
the relationship, the department for the words -- which is exactly why this bridge exists.

FAIL-CLOSED ON READ. If the CRM is absent, slow, or answers something unreadable, `member()`
returns None and the taxonomy's `reply` row stops being offered. A relationship reply written
without knowing the relationship is not a cautious version of the action; it is a different and
worse action.

THE OUTBOUND GATE IS READ, NEVER OPENED. `outbound_state()` reports whether the CRM's master
outbound switch is open. This module never writes that file: opening it is an operator act
(RI-AD-045), it governs every department at once, and a lane that could open it would defeat it.

LAW: stdlib only (AGENTS.md law 1).
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The brick's entry point, resolved from the instance root, with an override for a relocated
# capability.
#
# THREE levels up, not two: `scripts/` -> `community-loo/` -> `departments/` -> the instance
# root. Two levels lands on `departments/`, which is where an earlier draft sent this and why
# the bridge only worked when `HOLON_HOME` happened to be set in the environment -- a silent
# dependency on a variable the kernel does not always export to a hand run.
INSTANCE_ROOT = Path(os.environ.get("HOLON_HOME") or HERE.parent.parent.parent)
REL_INTEL = Path(os.environ.get(
    "LOO_REL_INTEL",
    str(INSTANCE_ROOT / "capabilities" / "crm" / "bin" / "rel-intel")))
OUTBOUND_POLICY = Path(os.environ.get(
    "LOO_OUTBOUND_POLICY",
    str(INSTANCE_ROOT / "capabilities" / "crm" / "_allowlist" / "outreach.yaml")))

DEFAULT_TIMEOUT = 20

# One liveness probe per PROCESS, not per candidate. `available()` shells out to
# `rel-intel contacts list` -- a whole-store read over ~200 contacts -- and `brief_for` calls
# it for every candidate, so an eight-candidate cycle used to spawn eight full contact lists
# plus eight profile reads. The answer cannot change within a cycle, so it is memoised.
_probe: tuple[bool, str] | None = None


class CrmUnavailable(RuntimeError):
    """The relationship store cannot answer. The caller must fail closed."""


def _run(args: list[str], timeout: int = DEFAULT_TIMEOUT) -> str:
    if not REL_INTEL.is_file():
        raise CrmUnavailable(f"rel-intel is not at {REL_INTEL}")
    try:
        r = subprocess.run([str(REL_INTEL), *args], capture_output=True, text=True,
                           timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as e:
        raise CrmUnavailable(f"rel-intel failed to start: {type(e).__name__}: {e}") from e
    if r.returncode != 0:
        raise CrmUnavailable(f"rel-intel {' '.join(args[:2])} exit {r.returncode}: "
                             f"{(r.stderr or r.stdout or '').strip()[:200]}")
    return r.stdout


def available() -> tuple[bool, str]:
    """Whether the relationship store can be consulted at all.

    Memoised per process: this shells out to a whole-store contact list, and `brief_for` asks
    once per candidate, so an eight-candidate cycle used to read the entire store eight times.
    The answer cannot change inside one cycle.
    """
    global _probe
    if _probe is not None:
        return _probe
    try:
        _run(["contacts", "list"], timeout=15)
        _probe = (True, "ok")
    except CrmUnavailable as e:
        _probe = (False, str(e))
    return _probe


# ── reads ─────────────────────────────────────────────────────────────────────────────────

def member(slug: str) -> dict | None:
    """The engagement brief for one member, or None when the CRM has no such person.

    `contacts context --json` is the read the CRM publishes for exactly this purpose -- "the
    context brief for agents acting as the user" -- so the plane does not have to reconstruct a
    member from a profile dump and a journal scan.
    """
    try:
        raw = _run(["contacts", "context", "--json", str(slug)])
    except CrmUnavailable:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _dig(data: dict, *paths, default=None):
    """First present value among dotted paths, so the reader is not brittle to nesting."""
    for path in paths:
        cur = data
        for key in path.split("."):
            if not isinstance(cur, dict) or key not in cur:
                cur = None
                break
            cur = cur[key]
        if cur is not None:
            return cur
    return default


def cadence_ok(contact: dict, now: float | None = None) -> tuple[bool, str]:
    """Whether enough time has passed since the last touch, per the CRM's own cadence.

    The CRM owns the cadence numbers and has already computed them: the engagement brief
    carries `temporal_context.cadence` as `{days_since, cadence, status, overdue_by_days}`. This
    reads that rather than keeping a second copy of the arithmetic -- the plane must not decide
    its own cadence, or the two will disagree the first time a tier changes.

    An explicit `status` from the CRM is honoured: OVERDUE is a *permission* to touch (the
    relationship is behind, which is exactly when a thoughtful reply matters), while a cadence
    that has not elapsed is a refusal.
    """
    status = str(_dig(contact, "temporal_context.cadence.status", default="") or "").upper()
    days_since = _dig(contact, "temporal_context.cadence.days_since",
                      "days_since", "last_interaction_days")
    required = _dig(contact, "temporal_context.cadence.cadence",
                    "cadence_days", "tier_cadence_days")
    if status == "OVERDUE":
        return True, f"crm: overdue by {_dig(contact, 'temporal_context.cadence.overdue_by_days', default='?')}d"
    try:
        since = float(days_since)
        need = float(required)
    except (TypeError, ValueError):
        return True, "crm: no cadence computed"
    if since < need:
        return False, f"crm: {since:.0f}d since last touch < {need:.0f}d cadence"
    return True, f"crm: {since:.0f}d since last touch, {need:.0f}d cadence"


def recent_journal(slug: str, n: int = 5) -> list[dict]:
    """The last few journal entries, newest first. Empty on any failure."""
    try:
        raw = _run(["journal", "list", "--contact", str(slug), "--n", str(n)])
    except CrmUnavailable:
        return []
    out: list[dict] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


# ── writes (each requires --reason, per AD-032) ────────────────────────────────────────────

def record_interaction(slug: str, *, direction: str, summary: str,
                       reason: str, kind: str = "interaction",
                       itype: str = "social") -> bool:
    """Journal one community interaction against a member.

    Called ONLY after the door has confirmed a send. Recording an interaction that did not happen
    would corrupt the very cadence the read above depends on.
    """
    if direction not in ("inbound", "outbound", "mutual", "observation"):
        raise ValueError(f"bad direction {direction!r}")
    args = ["journal", "add", "--contact", str(slug), "--kind", kind, "--type", itype,
            "--direction", direction, "--summary", str(summary)[:500], "--reason", str(reason)[:200]]
    try:
        _run(args, timeout=25)
        return True
    except CrmUnavailable:
        return False


# ── the gate, reported not opened ─────────────────────────────────────────────────────────

def outbound_state() -> dict:
    """Whether the CRM's master outbound switch is open. Read-only, fail-closed.

    This is the same switch the department's own door already respects; reporting it lets the
    plane tell the operator *why* a mandate would be refused before a body is woken to be refused.
    """
    state = {"open": False, "allow_telegram": [], "source": str(OUTBOUND_POLICY), "error": None}
    try:
        import yaml                                        # the CRM's own parser, when present
    except ModuleNotFoundError:
        state["error"] = "pyyaml unavailable; treating the gate as closed"
        return state
    try:
        doc = yaml.safe_load(OUTBOUND_POLICY.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError) as e:
        state["error"] = f"policy unreadable: {type(e).__name__}; closed"
        return state
    if not isinstance(doc, dict):
        state["error"] = "policy is not a mapping; closed"
        return state
    state["open"] = doc.get("allow_outbound") is True
    chans = doc.get("allow_telegram")
    state["allow_telegram"] = chans if isinstance(chans, list) else []
    return state


def brief_for(slug: str) -> dict:
    """Everything the body needs about one member, or a fail-closed marker.

    The single call the checker makes: it never raises, and a missing member is reported rather
    than guessed, so the caller can refuse the reply instead of inventing a relationship.

    The CRM's brief is passed through *as the CRM shaped it*, with the two fields the decision
    needs lifted to the top: `tier` (from `contact`) and `cadence_ok` (computed from
    `temporal_context.cadence`). Flattening the whole document would throw away the guidance,
    the timeline and the journal signal that make a reply specific to this person.
    """
    ok, why = available()
    if not ok:
        return {"known": False, "reason": f"crm unavailable: {why}"}
    brief = member(slug)
    if not brief or not brief.get("contact"):
        return {"known": False, "reason": f"no CRM contact for {slug!r}"}
    contact = brief.get("contact") or {}
    fresh, note = cadence_ok(brief)
    return {
        "known": True,
        "slug": contact.get("slug") or slug,
        "name": contact.get("name"),
        "tier": contact.get("tier"),
        "communities": contact.get("communities") or [],
        "cadence_ok": fresh,
        "cadence_note": note,
        # the relationship, handed to the body as the CRM computed it
        "cadence": _dig(brief, "temporal_context.cadence"),
        "last_connected": _dig(brief, "temporal_context.last_connected",
                               "contact.last_connected"),
        "engagement_guidance": brief.get("engagement_guidance") or {},
        "recent_journal_signal": brief.get("recent_journal_signal"),
        "depth_grade": brief.get("depth_grade"),
        "outbound": outbound_state(),
    }