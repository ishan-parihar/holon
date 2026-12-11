"""A read-only answer worker: the Chair asks, the kernel answers, nothing writes.

T-4 of `docs/design/2026-11-24-the-agentic-surface-after-the-rulings.md`.

**What this is.** The operator's ruling: *"I want direct responses if I want to know about
something."* The adapter's answer to an unmatched sentence was a routing card -- a menu -- and the
rulings round called that what it is: an answer with no answer in it.

**What this is not.** It is not a model, and it does not call one. Law 2 forbids a harness inside
`holon/`, and the stronger reason is the Chair key: this process runs with the Chair's
authority outside every sandbox, so a model inside it could be argued into a write. Instead this
worker composes **kernel reads** into an answer. The understanding lives outside -- a caller that
has a model passes the intent in; a caller that does not gets the deterministic form.

**Why it is safe by construction, not by discipline.** Every call goes through `mcp.call`, which
runs the command with `readonly=not cmd.mutates` (`mcp.py:324`). The worker additionally refuses
any tool whose schema does not declare `"mutates": false`, so a tool that forgets to advertise its
door is refused rather than trusted. Two independent gates: the schema and the CLI's own door.

**What it will not do.** Answer from a stale window without saying so; invent a number; reach a
Chair-only command (the MCP fence derives the surface from the actor class, so a Chair command is
not in `tools()` at all); or write.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

__all__ = ["Answer", "AnswerWorker", "Intent", "NotAnswerable", "classify"]

# Render caps. A screen the reader cannot finish is not a screen; and a JSON dump past the cap
# is the failure this module exists to fix, in a smaller font.
_MAX_DEPTH = 4
_MAX_FIELDS = 10


class NotAnswerable(LookupError):
    """The question needs a tool this worker may not call, or needs a fact the kernel lacks."""


@dataclass
class Intent:
    """One question, resolved to the kernel calls that answer it."""

    tool: str
    args: dict = field(default_factory=dict)
    note: str = ""

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return f"Intent({self.tool!r}, {self.args!r})"


@dataclass
class Answer:
    """What the worker returns. `basis` is always stated -- an answer without one is a claim."""

    text: str
    intents: list = field(default_factory=list)
    basis: str = ""
    ok: bool = True

    def __str__(self) -> str:
        return self.text


# ── intent resolution ─────────────────────────────────────────────────────────
#
# THE ORDER IS THE ARGUMENT. The specific patterns come first and each names the tool it answers
# with, so a sentence that matches nothing falls through to `route` rather than to a guess. This
# is the deterministic half of T-4: it is not clever, and that is the point -- every branch is
# readable, testable, and cannot be argued into a write.

# A handler receives the WHOLE sentence. The match is the trigger; the sentence is the evidence
# -- "the last 6 hours" does not contain "6 hours" inside the word "last", which is what the
# first draft tried and why every window question answered "24".
_PATTERNS: list[tuple[re.Pattern, Callable[[str], Intent]]] = []


def _on(pattern: str):
    def deco(fn):
        _PATTERNS.append((re.compile(pattern, re.I), fn))
        return fn
    return deco


@_on(r"\b(status|how (is|are) (things|the org|we)|what'?s happening)\b")
def _status(_text: str) -> Intent:
    return Intent("holon_status", note="the organisation's own counts")


@_on(r"\b(board|ready|backlog|queue depth|in flight)\b")
def _board(text: str) -> Intent:
    args = {}
    stage = re.search(r"\b(?:at|in|for)\s+(shape|plan|approve|research|execute|verify|repair|retro)\b",
                      text, re.I)
    if stage:
        # `vocab.STAGE_READY`, not the literal (lint `surface.vocab`): a rename in the kernel
        # must fail here rather than render a status the kernel no longer uses.
        from holon.core import vocab
        args["status"] = vocab.STAGE_READY
    return Intent("holon_task_list", args, note="the ready stages")


# The UX Wave-1 projections answer the questions the older single-door tools could not:
# "what needs my decision" is the grouped inbox (approvals + questions + unacked chair
# messages + cause-grouped incidents), "why is <dept> failing" is the scorecard's real
# failure rate, and "what evolved" is the same evolution view-model `observe` reports.
# They sit ahead of `_approvals`/`_dept`/`_doctor`/`_incidents` because those patterns
# would otherwise claim the sentence first (`needs my` -> plan queue, `failing` -> doctor,
# `failure` -> blocked tasks) and answer a narrower question than the one asked.


@_on(r"\b(needs? (my|your|the chair'?s) decisions?|needs? you\b|my inbox|"
     r"what needs me|decisions? (right )?now|waiting on (my|your) decision)\b")
def _ux_inbox(_text: str) -> Intent:
    return Intent("holon_ux", {"action": "inbox"},
                  note="the unified decision & attention queue")


# Words that can sit next to "department" without being its name.
_DEPT_STOP = {"the", "a", "an", "is", "are", "was", "were", "be", "been", "doing", "on", "at",
              "in", "for", "of", "to", "and", "or", "with", "vs", "per", "how", "what", "why",
              "status", "health", "fail", "fails", "failing", "failure", "failures", "outcome",
              "outcomes", "performance", "scorecard", "going", "run", "runs", "running",
              "dept", "department", "team", "teams", "depts", "departments"}


@_on(r"\b(scorecard|per[- ]dept|"
     r"(dept|department|team)\w*[^.?!]*\b(fail|fails|failing|failure|failures|outcomes?|"
     r"performance|health|scorecard)\b|"
     r"why (is|are|'?s) [a-z][\w-]*\s+fail)")
def _ux_scorecard(text: str) -> Intent:
    args = {"action": "dept-scorecard"}
    # The slug sits on either side of the word: "research department" or
    # "department career-pipeline". Every candidate is tried; the first that is not
    # a stopword wins, so "the department doing" cannot scope to "doing".
    cands = (re.findall(r"\b([a-z][a-z0-9-]*)\s+(?:dept|department|team)\b", text, re.I)
             + re.findall(r"\b(?:dept|department|team)[\s-]+([a-z][a-z0-9-]*)", text, re.I))
    for cand in cands:
        if cand.lower() not in _DEPT_STOP:
            args["dept"] = cand
            break
    return Intent("holon_ux", args, note="per-department outcomes")


@_on(r"\b(evolv|healed|healing|autonomous|self-heal|upgrades?|graduat|roi|rollbacks?)\b")
def _ux_evolution(_text: str) -> Intent:
    return Intent("holon_ux", {"action": "evolution"},
                  note="the last 7 days of autonomous ROI")


@_on(r"\b(approv|waiting (on|for) (me|you)|needs? (me|you|my))\b")
def _approvals(_text: str) -> Intent:
    return Intent("holon_plan_queue", note="every plan awaiting a decision")


@_on(r"\b(window|last|today|yesterday|runs? (in|per)|refusals?)\b")
def _window(text: str) -> Intent:
    """The window question, read from the whole sentence: "last 6 hours" is not inside "last"."""
    found = re.search(r"(\d+)\s*(h|hours?|d|days?)\b", text, re.I)
    h = 24
    if found:
        n = int(found.group(1))
        h = n * 24 if found.group(2).lower().startswith("d") else n
    return Intent("holon_window", {"hours": h}, note=f"the last {h} hours")


@_on(r"\b(department|dept|team)s?\b.*\b(status|doing|owe|own|fail|stuck)\b")
def _dept(_text: str) -> Intent:
    return Intent("holon_dept_list", note="the departments and their heads")


@_on(r"\b(employee|who|staff|people|head|hod)s?\b")
def _people(_text: str) -> Intent:
    return Intent("holon_emp_list", note="the roster")


@_on(r"\b(doctor|health|healthy|wrong|broken|failing)\b")
def _doctor(_text: str) -> Intent:
    return Intent("holon_doctor", note="the live-state checks")


@_on(r"\b(metrics|rework|throughput|cycle time|cost|rate)\b")
def _metrics(_text: str) -> Intent:
    return Intent("holon_metrics", note="the windowed metrics, each with its counter-metric")


@_on(r"\b(incident|incidents|failure|failures)\b")
def _incidents(_text: str) -> Intent:
    return Intent("holon_task_list", {"status": "blocked"}, note="what is stuck")


@_on(r"\b(authority|who can (sign|approve)|ceiling)\b")
def _authority(_text: str) -> Intent:
    return Intent("holon_charter_authority", note="who may approve which grade")


@_on(r"\b(recall|remember|memory|what do we know)\b")
def _recall(text: str) -> Intent:
    return Intent("holon_recall", {"query": text.strip()}, note="what the organisation knows")


@_on(r"\b(show|open|tell me about)\b.*\b([a-z]+_[a-z0-9]{8,})\b")
def _item(text: str) -> Intent:
    ref = re.search(r"([a-z]+_[a-z0-9]{8,})", text)
    return Intent("holon_task_show", {"ref": ref.group(1) if ref else ""},
                  note="one work item")


def classify(text: str) -> Optional[Intent]:
    """The first pattern that matches, or `None`. `None` means: say so, do not guess.

    The handler receives the WHOLE sentence, not the matched fragment. The first draft passed
    `m` and `_window` then looked for "6 hours" inside the word "last" -- the match is the
    trigger, the sentence is the evidence.
    """
    s = (text or "").strip()
    if not s:
        return None
    for pattern, build in _PATTERNS:
        if pattern.search(s):
            return build(s)
    return None


class AnswerWorker:
    """Answers a question from kernel reads, and says what it read.

    `call` is injectable so the tests need no kernel; the default is `mcp.call`, which enforces
    the read-only door. `tools` is injectable for the same reason, and defaults to the live schema.
    """

    def __init__(self, call: Optional[Callable] = None, tools: Optional[list] = None) -> None:
        self._call = call
        self._tools = tools
        self.asked: list[str] = []

    # -- the gates ---------------------------------------------------------
    def _tool(self, name: str) -> dict:
        if self._tools is None:
            from holon import mcp
            self._tools = {t["name"]: t for t in mcp.tools()}
        # A caller may hand over the schema in either shape -- the list `mcp.tools()` returns, or
        # a dict keyed by name. Accepting both means a test double cannot accidentally describe a
        # different surface than the one under test.
        if isinstance(self._tools, list):
            return next((t for t in self._tools if t.get("name") == name), {})
        return self._tools.get(name) or {}

    def readable(self, name: str) -> bool:
        """May this worker call that tool? Two gates, both closed.

        1. The schema must declare `"mutates": false`. A tool that does not say is **refused** --
           not trusted, because a tool that forgot to advertise its door is exactly the one that
           opens the write one.
        2. The call itself goes through `mcp.call`, which passes `readonly=not cmd.mutates`
           (`mcp.py:324`). Even a lying schema cannot make the CLI write.
        """
        return self._tool(name).get("mutates") is False

    def _invoke(self, intent: Intent):
        if not self.readable(intent.tool):
            raise NotAnswerable(
                f"{intent.tool} is not a read, so this worker will not call it")
        if self._call is not None:
            return self._call(intent.tool, intent.args)
        from holon import mcp
        return mcp.call(intent.tool, intent.args)

    # -- the answer --------------------------------------------------------
    def ask(self, text: str) -> Answer:
        """Answer one sentence, or say that it cannot."""
        intent = classify(text)
        if intent is None:
            raise NotAnswerable(
                "no kernel read answers that. The worker does not guess: "
                "try /authority, /status, /approvals, /window or /metrics.")
        self.asked.append(intent.tool)
        is_error, out = self._invoke(intent)
        if is_error:
            raise NotAnswerable(f"{intent.tool} refused: {out[:200]}")
        args = ", ".join(f"{k}={v}" for k, v in (intent.args or {}).items())
        return Answer(text=self._render(intent, out), intents=[intent],
                      basis=f"{intent.tool}{(' (' + args + ')') if args else ''}")

    def _render(self, intent: Intent, out: str) -> str:
        """A kernel answer as a sentence. Raw JSON is never the reply.

        That is the original defect the whole conversational surface exists to fix: the phone
        received `{"work": {"cancelled": 13...` where a sentence belongs. So this flattens to
        ANY depth, with a cap: past `_MAX_DEPTH` a nested value is replaced by its key count
        rather than dumped, because a dump at depth 4 is the same failure in a smaller font.
        """
        try:
            data = json.loads(out)
        except (ValueError, TypeError):
            return (out or "").strip()[:2000] or "The kernel answered nothing."

        # The ux projections already own a human rendering (`views.*_text`,
        # `diagnostics.observe_evolution_text`/`trace_text`) — the same text the
        # CLI prints, so the phone and the terminal cannot drift apart.
        if intent.tool == "holon_ux":
            text = self._ux_text(intent, data)
            if text:
                return text[:4000]

        lines: list[str] = []

        def walk(value, prefix: str, depth: int) -> None:
            pad = "  " * depth
            if depth > _MAX_DEPTH:
                if isinstance(value, dict):
                    lines.append(f"{pad}{prefix}: {len(value)} field(s)")
                elif isinstance(value, list):
                    lines.append(f"{pad}{prefix}: {len(value)} item(s)")
                else:
                    lines.append(f"{pad}{prefix}: {value}")
                return
            if isinstance(value, dict):
                if not prefix:
                    items = list(value.items())
                else:
                    lines.append(f"{pad}{prefix}:")
                    items = list(value.items())
                for k, v in items[:_MAX_FIELDS]:
                    walk(v, str(k), depth + 1 if prefix else depth)
                if len(items) > _MAX_FIELDS:
                    lines.append(f"{pad}  …and {len(items) - _MAX_FIELDS} more.")
            elif isinstance(value, list):
                if not value:
                    lines.append(f"{pad}{prefix}: nothing")
                    return
                lines.append(f"{pad}{prefix}: {len(value)} item(s)")
                for item in value[:3]:
                    if isinstance(item, dict):
                        label = (item.get("name") or item.get("title")
                                 or item.get("work_title") or item.get("id") or "")
                        extra = item.get("status") or item.get("stage") or ""
                        lines.append(f"{pad}  • {label}{(' — ' + str(extra)) if extra else ''}")
                    else:
                        lines.append(f"{pad}  • {item}")
                if len(value) > 3:
                    lines.append(f"{pad}  …and {len(value) - 3} more.")
            else:
                lines.append(f"{pad}{prefix}: {value}")

        if isinstance(data, list):
            # A top-level list is the answer itself: a count and a sample, not "20 item(s)" under
            # an empty heading. `task list`, `plan queue` and `emp list` all return this shape.
            if not data:
                return "Nothing. The kernel returned no rows."
            head = [f"{len(data)} row(s)."]
            rows: list[str] = []
            for item in data[:3]:
                if isinstance(item, dict):
                    label = (item.get("name") or item.get("title") or item.get("work_title")
                             or item.get("id") or item.get("slug") or "")
                    extra = item.get("status") or item.get("stage") or item.get("grade") or ""
                    rows.append(f"  • {label}{(' — ' + str(extra)) if extra else ''}")
                else:
                    rows.append(f"  • {item}")
            if len(data) > 3:
                rows.append(f"  …and {len(data) - 3} more.")
            body = "\n".join(head + rows)
        else:
            walk(data, "", 0)
            body = "\n".join(lines).strip()
        return body[:2000] if body else "The kernel answered nothing."

    def _ux_text(self, intent: Intent, data) -> str:
        """The ux family's own renderers, keyed by the action the intent named."""
        from holon.ux import views
        from holon.execution import diagnostics
        action = (intent.args or {}).get("action")
        fn = {"pulse": views.pulse_text,
              "inbox": views.inbox_text,
              "dept-scorecard": views.dept_scorecard_text,
              "evolution": diagnostics.observe_evolution_text}.get(action)
        if fn is None:
            return ""
        try:
            return fn(data)
        except Exception:
            return ""