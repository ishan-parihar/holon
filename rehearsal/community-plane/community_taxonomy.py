"""The community action taxonomy: the closed option set the free step chooses over.

WHY A TAXONOMY AND NOT A LIST OF LANES. The per-lane design encoded each cadence as
its own schedule, wrapper, gate and sent-marker, so adding a kind of interaction meant
adding a lane. Here a kind of interaction is one row: the free step chooses over this
closed set, the kernel's guard layer enforces the row's requirements, and the body only
sees the row it was given. Adding "welcome a new member" is a row, not a lane.

THE CLOSED SET IS THE SCALE. An open prompt ("what should the facilitator do?") drifts and
costs a session. A closed set of typed actions keeps the decision to one cheap call and
keeps the body's brief narrow. Every row answers: does this need a body, how often may it
fire, what must be true first, and what may it never do.

LAW: stdlib only (AGENTS.md law 1). No enumeration here is authoritative for the kernel --
the kernel's enumerations live in `holon/core/vocab.py`; this is the department's own
closed set, and it is deliberately a department concern (law 2: no harness named here).
"""
from __future__ import annotations

from dataclasses import dataclass, field

# The safe default. A decision that is missing, unreadable, below the confidence floor, or
# drawn from an unknown label resolves here. For a community, "do nothing" is always a
# correct answer, which is what makes fail-closed the universal posture.
SILENT = "stay_silent"


@dataclass(frozen=True)
class Action:
    """One row of the taxonomy.

    body          does this need the agent (tokens) or can a script do it (free)?
    min_gap_min   the shortest interval between two firings of this kind (the anti-spam
                  bound; one action per cycle is enforced separately, in the checker)
    requires      what must hold in the state before this action is even offered
    never         the hard refusals the guard layer enforces inside the door
    risk          normal | elevated -- elevated routes to a human approval before sending
    """
    name: str
    body: bool
    min_gap_min: int
    requires: tuple[str, ...] = ()
    never: tuple[str, ...] = ()
    risk: str = "normal"
    note: str = ""


# ── the closed set ────────────────────────────────────────────────────────────────────────
# Reactive: a member said something and a reply serves them.
#
# `crm_member` is the CRM precondition, and it is deliberately a REQUIREMENT rather than
# enrichment: a relationship reply written without knowing the relationship is not a cautious
# version of the action, it is a different and worse action. The plane therefore refuses to
# offer `reply` until the relationship store vouches for the person and their cadence.
REPLY = Action(
    "reply", body=True, min_gap_min=30,
    requires=("candidate", "crm_member"),
    never=("unlisted_message", "cooldown_bypass", "impersonate_member"),
    note="answer one member, grounded in the material (LO-AD-001/002) and in the CRM relationship",
)
# Proactive: nobody asked, and the room would still be served by an opening.
OPEN_THEME = Action(
    "open_theme", body=True, min_gap_min=24 * 60,
    requires=("member_conversation",),
    never=("repeat_open_theme", "reply_to_individual"),
    risk="elevated",
    note="one theme a day, no replies; a missed theme is fine, an over-triggered one is not (LO-AD-004)",
)
# Deterministic: the corpus draw. No body, no tokens, no judgment.
POST_QUOTE = Action(
    "post_quote", body=False, min_gap_min=12 * 60,
    requires=("quote_available",),
    never=("duplicate_daypart",),
    note="sha256(date+theme) picks the line; the door delivers it",
)
# Deterministic: the calendar digest.
NOTIFY_CALENDAR = Action(
    "notify_calendar", body=False, min_gap_min=10,
    requires=("calendar_events",),
    never=("duplicate_event",),
    note="format the next events; no body",
)
# Management: the room's hygiene, not its conversation.
MODERATE = Action(
    "moderate", body=False, min_gap_min=60,
    requires=("flagged_message",),
    never=("delete_without_evidence",),
    risk="elevated",
    note="spam, off-topic floods, crossposting; evidence row first, action second",
)
# Relationship: a new arrival, once.
WELCOME = Action(
    "welcome", body=True, min_gap_min=24 * 60,
    requires=("new_member",),
    never=("welcome_twice", "ask_personal_data"),
    note="one greeting per member, never repeated",
)
# The sacred-space boundary: a human decides. The gap is not cosmetic: `needs_human` stays
# true until a person acts, so a zero cooldown re-offers this row every cycle -- and because
# an offer becomes a mandate, it would page the operator repeatedly about one unresolved
# situation. One escalation an hour is a page; one a minute is noise they learn to ignore.
ESCALATE = Action(
    "escalate", body=False, min_gap_min=60,
    requires=("human_judgement_needed",),
    risk="elevated",
    note="crisis, grief, medical or legal risk, or a member asking for the operator",
)

ACTIONS: dict[str, Action] = {
    a.name: a for a in (REPLY, OPEN_THEME, POST_QUOTE, NOTIFY_CALENDAR, MODERATE, WELCOME, ESCALATE)
}
ACTIONS[SILENT] = Action(SILENT, body=False, min_gap_min=0,
                         note="the safe default: no community-visible action this cycle")

# These two tuples are the contract the free step reads: a row with `body=True` is the only
# kind that may wake an agent, so `BODY_ACTIONS` is what the exit code is computed from. They
# are exported because the caller and the tests both ask "does this need a body?" -- a field
# nobody reads is how four no-token rows quietly started costing a session each.
BODY_ACTIONS = tuple(a.name for a in ACTIONS.values() if a.body)
FREE_ACTIONS = tuple(a.name for a in ACTIONS.values() if not a.body)


def needs_body(name: str) -> bool:
    """Whether this action requires an agent session.

    The one question the DAG's exit code encodes: only a body action may exit non-zero and
    wake the facilitator. A free action is deterministic work the kernel can do itself, so
    reporting it as a mandate would spend a session to run a script.
    """
    return ACTIONS.get(name, ACTIONS[SILENT]).body


def _norm(text: str) -> str | None:
    """Normalize one candidate fragment; return it only if it names a row."""
    key = text.strip().lower()
    for ch in ("-", " "):
        key = key.replace(ch, "_")
    key = key.strip(".,;:!?_")
    return key if key in ACTIONS else None


def resolve(label: str | None) -> Action:
    """Map a decision model's raw label to a row. Unknown → SILENT (fail-closed).

    The model is asked for a label from this set, but a model can answer with prose, a
    near-miss, or nothing. Every one of those is "do nothing", never a guess: a wrong
    action in a sacred space costs trust, and a missed action costs a cycle.

    Tolerant of the three shapes a model actually produces -- a bare label ("reply"), a
    trailing id ("reply:12345"), and a prose prefix ("Action: Reply") -- and of
    punctuation ("reply."). Never tolerant of an unknown label.
    """
    if label is None:
        return ACTIONS[SILENT]
    raw = str(label).strip()
    if not raw:
        return ACTIONS[SILENT]
    # 1. the whole answer, 2. a trailing ": id" fragment, 3. a "prefix: value" fragment.
    candidates = [raw]
    if ":" in raw:
        parts = [p for p in raw.split(":") if p.strip()]
        candidates.extend(parts)
        candidates.append(parts[-1] if parts else raw)
    for cand in candidates:
        key = _norm(cand)
        if key:
            return ACTIONS[key]
    return ACTIONS[SILENT]


def offer(state: dict, now_min: float) -> list[Action]:
    """Which rows are even eligible, given the state. Order is the tie-break order.

    This is the whole "scale" mechanism: the set of interactions is open-ended, but the
    eligible set at any cycle is small and computed, so the decision call stays cheap and
    the body's brief stays narrow. `requires` is a conjunction of state predicates.
    """
    eligible: list[Action] = []
    for name in list(ACTIONS):
        if name == SILENT:
            continue
        a = ACTIONS[name]
        if not _requires_hold(a, state):
            continue
        if _cooling(a, state, now_min):
            continue
        eligible.append(a)
    return eligible


def _f(value) -> float | None:
    """Coerce to float, or None if it is not a number.

    `float(1e999)` raises OverflowError and `float(True)` is 1.0 -- neither is a number the
    cooldown can use -- so the try covers both rather than only ValueError.
    """
    try:
        out = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return out if out == out and abs(out) != float("inf") else None   # NaN, ±inf


def _requires_hold(a: Action, state: dict) -> bool:
    for req in a.requires:
        if req == "candidate":
            if not (state.get("candidates") or []):
                return False
        elif req == "crm_member":
            # At least one candidate must be vouched for by the relationship store, and its
            # tier cadence must allow a touch. An unknown member is not a free pass.
            if not any((c or {}).get("crm", {}).get("known")
                       and (c or {}).get("crm", {}).get("cadence_ok")
                       for c in (state.get("candidates") or [])):
                return False
        elif req == "member_conversation":
            if int(state.get("member_messages_window") or 0) < 2:
                return False
        elif req == "quote_available":
            if not state.get("quote_available"):
                return False
        elif req == "calendar_events":
            if not (state.get("calendar_events") or []):
                return False
        elif req == "flagged_message":
            if not (state.get("flagged") or []):
                return False
        elif req == "new_member":
            if not (state.get("new_members") or []):
                return False
        elif req == "human_judgement_needed":
            if not state.get("needs_human"):
                return False
        else:                       # an unknown predicate is not satisfied: fail closed
            return False
    return True


def _cooling(a: Action, state: dict, now_min: float) -> bool:
    last = (state.get("last_action") or {}).get(a.name) or {}
    at = _f(last.get("at_min"))
    now = _f(now_min)
    if at is None or now is None:
        return False
    return (now - at) < a.min_gap_min