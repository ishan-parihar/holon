#!/usr/bin/env python3
"""The end-to-end driver: the oracle the surface did not have.

WHY THIS EXISTS. Twelve consecutive rounds reported green -- 414 unit tests, the tests-first gate,
strict lint with 0 errors -- while the operator's dashboard did not work and the conversational
agent answered with an error. Every one of those rows was proved against a FAKE Telegram API and a
FAKE agent runtime. Nothing drove the surface the way the operator does.

WHAT IT DRIVES. Each update goes through `Bot._handle_text` -- the real routing path, the one the
poll loop calls -- and the driver reads what the bot actually put on the wire. So it exercises the
callback dispatcher, the screen renderer, the command table, the escaping and the send budget. What
it does not exercise is the socket: the JSON transport is a `json.dumps` either side of a method
name, and faking it would prove the stub, not the surface.

THE FIRST CLAIM. `buttons`: every inline button on a screen has a handler, and pressing it changes
something. That is the operator's own complaint -- dead buttons, and taps that do nothing -- and it
is the cheapest claim to probe.

USAGE.

    from tools.tg_drive import drive, buttons_claim
    findings = buttons_claim(bot, screen="home")

A finding is a string naming the button and what was wrong. An empty list is a pass.
"""

from __future__ import annotations

import re

__all__ = ["drive", "buttons_claim", "UNKNOWN_RE"]

# The adapter's own answer to a callback action it does not know. A tap that produces this is a tap
# that changed the screen and did nothing else -- the button is dead, and the reader is told so in
# the most useless possible way.
UNKNOWN_RE = re.compile(
    r"don't know that one|don't know a screen called|carried no|not reachable from the phone",
    re.I)


def _sent(api):
    """What the bot put on the wire, as (method, payload) pairs."""
    return list(getattr(api, "sent", []))


def drive(bot, updates, handled=None, require_change: bool = False):
    """Feed updates through the real routing path and report what did not work.

    `handled` is the set of callback actions the surface claims to implement -- the manifest. When
    it is given, an action outside it is a finding even if the bot answered politely, because a
    polite refusal is still a dead button. When it is None the driver can only see change.
    """
    findings = []
    for update in updates:
        cb = (update or {}).get("callback_query") or {}
        data = str(cb.get("data") or "")
        before = len(_sent(bot.api))
        try:
            bot._handle_text(_chat_of(update), _topic_of(update), "", cb=cb or None)
        except Exception as e:                      # a handler that raises is the worst finding
            findings.append(f"{data or '<message>'}: handler raised {type(e).__name__}: {e}")
            continue
        after = _sent(bot.api)[before:]
        if handled is not None and data and data not in handled:
            findings.append(f"{data}: no handler (the manifest does not claim it)")
            continue
        if not after:
            findings.append(f"{data or '<message>'}: nothing was sent -- the tap changed nothing")
            continue
        if data and UNKNOWN_RE.search(" ".join(str(p.get("text") or "")
                                               for m, p in after
                                               if m in ("sendMessage", "editMessageText"))):
            findings.append(f"{data}: answered with a refusal instead of a screen")
            continue
        if require_change and data:
            reply = " ".join(str(p.get("text") or "") for m, p in after if m == "sendMessage")
            if UNKNOWN_RE.search(reply):
                findings.append(f"{data}: answered with a refusal instead of a screen")
    return findings


def buttons_claim(bot, screen: str = "home", **kw):
    """THE FIRST CLAIM, probed: every button on `screen` has a handler and changes something.

    The handled set is derived from the screen's own buttons plus the nav row the renderer puts on
    every message, so a button the renderer emits and the dispatcher does not implement fails here
    rather than in the operator's hands.
    """
    _body, keys = bot._screen(screen, **kw)
    updates, handled = [], set()
    for row in (keys or []):
        for button in (row or []):
            # A row may be a bare string (a label with no action); it is not a button to drive.
            data = str(button.get("callback_data") or "") if isinstance(button, dict) else ""
            if not data:
                continue
            handled.add(data)
            updates.append(_tap(bot, data))
    if not updates:
        return [f"{screen}: the screen has no buttons to drive"]
    return drive(bot, updates, handled=handled, require_change=True)


def _chat_of(update):
    cb = (update or {}).get("callback_query") or {}
    msg = (update or {}).get("message") or {}
    return ((msg.get("chat") or {}).get("id")
            or (cb.get("message") or {}).get("chat", {}).get("id")
            or (cb.get("from") or {}).get("id"))


def _topic_of(update):
    cb = (update or {}).get("callback_query") or {}
    msg = (update or {}).get("message") or {}
    raw = msg.get("message_thread_id") or (cb.get("message") or {}).get("message_thread_id")
    return int(raw) if raw else None


def _tap(bot, data: str) -> dict:
    """One operator tap, shaped exactly as Telegram sends it."""
    return {"update_id": 1, "callback_query": {
        "id": "drv1", "from": {"id": 5297486612},
        "message": {"message_id": 7, "chat": {"id": 42}, "date": 0, "text": "screen",
                    "message_thread_id": 11},
        "chat_instance": "drv", "data": data}}

def stale_units(units, adapter_path, now=None):
    """B-2: a surface whose process predates the code is running old bytes.

    MEASURED: the dashboard unit started 09:50 and the adapter was last modified 19:56, so the
    operator's "the dashboard is non-functional" was a ten-hour-old process. `holon doctor`
    reports it as `telegram.serve` and nothing acts on it. This is the check a deploy runs.

    `units` is a list of `(name, started_epoch)` -- `ActiveEnterTimestamp` converted with `date
    -d … +%s`, NOT `ActiveEnterTimestampMonotonic`, which is a duration and not an instant. `date`
    is the conversion this needs because a unit's stamp is a local string.

    `adapter_path` is the file the units run.
    Returns one finding per stale unit. A unit with no start time is skipped, not failed.
    """
    import os

    try:
        code_mtime = os.path.getmtime(str(adapter_path))
    except OSError:
        return [f"{adapter_path}: cannot stat the adapter, so staleness is unknown"]
    findings = []
    for name, started in (units or []):
        if not started:
            continue
        if float(started) < code_mtime:
            findings.append(
                f"{name}: started {int((now or __import__('time').time()) - float(started))}s "
                f"ago, before the adapter changed -- it is running old bytes; restart it")
    return findings
