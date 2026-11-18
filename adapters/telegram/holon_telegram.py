#!/usr/bin/env python3
"""Holon ⇄ Telegram: the Chair's phone as a control surface (docs/design/2026-10-23).

Two directions, one process, and it holds the Chair's key seat:

  **out.** the kernel's heartbeat shells `[notify] command` with `{message}` and
  `{digest_json}` substituted. This is that command: it renders the digest as a Telegram
  message with one inline button per row, so a Chair reads "what needs me" and presses it
  instead of answering a wall of hashes.

  **in.** a `getUpdates` long-poll loop answers slash commands and `callback_query`
  button presses. There is **no new auth in here**: an inbound update is offered to the
  kernel's own `holon chair-check <telegram:id>`, and the actor gate is enforced where the
  command RUNS (`security.principal()` on the process, which is this process — outside
  every sandbox, holding the Chair key).

Law 2 is why none of this lives under `holon/`: Telegram is a harness, and the kernel
names no harness. This adapter is to the kernel what `adapters/notion/` is — a sibling
that speaks a platform and knows nothing about Holon's internals beyond its CLI.

## Why a placeholder bot, and the one thing only you can do

A Telegram bot **cannot start a conversation** with a human: `getUpdates` returns nothing
until you send it `/start` once. The token below is a placeholder (`<bot-token>` from
`telegram.json`), so this file is complete and tested against a FAKE api (see
`adapters/telegram/README.md`) long before any token exists. When you create a bot with
@BotFather and put its token in `telegram.json`, send `/start` to it once and the surface
is live — with no code change.

## What you can do with it

| You press | The kernel runs | What you get |
|---|---|---|
| `/status` | `holon status` | how the organisation is: work, stages, what awaits you |
| `/board` | `holon task list --stages --status ready` | the ready stages, grouped, with a button each |
| `/approvals` | `holon plan queue` | every plan awaiting your yes/no, with **Approve** and **Reject** buttons |
| `/digest` | `holon --json notify`-shaped rows | what needs you now, with a button per row |
| `/msg <id> <text>` | `holon msg reply <id> <text>` | an answer to a body that asked |
| `/board`, then a row's **Show** | `holon task show <id>` | that one row in full |
| an **Approve** button | `holon plan approve <id>` | the plan is approved; the message edits to say so |
| a **Reply** button on a question | a two-step prompt, then `holon msg reply` | your answer reaches the body that asked |

### Modals: there is no such thing in Telegram, and here is the honest equivalent

There are no modal dialogs in the Bot API. There is `answerCallbackQuery` with
`text` (a 200-character toast), and there is `editMessageText` (the message rewrites
itself in place). Those two are equivalent to a modal for everything this surface does:
a press toasts "approve this? tap again to confirm" and the second press does it, which
is the second gate a destructive action needs (finding R4 in the
2026-10-24 red-team audit) and it is the reason EVERY mutating action takes two taps.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import time
import tomllib
from pathlib import Path

# ── make this runnable from ANY working directory ────────────────────────────
# This file is a script inside the checkout, not an installed module: when it runs as
# `python3 <path>/holon_telegram.py`, sys.path[0] is the adapter's own directory, so
# `import holon` fails unless the caller happens to set PYTHONPATH. It runs from two places
# that do not -- a systemd unit and the kernel's own `[notify]` subprocess -- and both
# failed with ModuleNotFoundError until this bootstrap existed. The checkout root is two
# levels up (adapters/telegram/ -> adapters/ -> root); it is added only if import fails, so
# an installed package and a test that already has the path are unaffected.
try:
    from holon.core import vocab
except ModuleNotFoundError:                                   # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from holon.core import vocab

# The renderer is a sibling module, and it is imported by PATH rather than by name. A plain
# `import render` works only when this file is run as a script (sys.path[0] is then the
# adapter directory); it fails the moment anything imports this file as a module -- which is
# exactly what the tests do, and what a future `holon adapter` entry point would. Loading the
# file next to this one needs no path at all.
def _load_renderer():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "holon_telegram_render", Path(__file__).resolve().parent / "render.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_render = _load_renderer()
from urllib.error import URLError
from urllib.request import Request, urlopen

# The distribution the adapter serves, resolved from where it was installed rather than
# pinned: an adapter that named a checkout would die when the checkout moved, which is
# the 2026-10-21 rule applied to a second place. `PYTHONPATH=<dist>` is how the kernel's
# own launcher is meant to be imported from anywhere.
HERE = Path(__file__).resolve().parent
# Runtime state (the poll offset) lives in the INSTANCE, never in this tracked checkout.
OFFSET = Path(os.environ.get("HOLON_HOME") or Path.home() / "holon") / "telegram-offset"
DIST_ROOT = HERE.parent.parent            # <dist>/adapters/telegram → <dist>
if str(DIST_ROOT) not in sys.path:
    sys.path.insert(0, str(DIST_ROOT))

CFG = HERE / "telegram.json"               # {"bot_token": "...", "timeout_s": 25}

# The two-tap rule. EVERY mutating action — an approve, a reject, a reply — asks for a
# second tap, because a single mis-tap on a phone destroys work and there is no undo.
# Measured: this is the whole of finding R4, and the second tap is the cheapest fix for it.
DESTRUCTIVE = ("act:approve", "act:reject", "act:reply", "act:cancel")


# ── the transport, injectable for tests ────────────────────────────────────────

class FakeApi:
    """What the tests use: records the calls instead of sending them."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict]] = []
        self.updates: list[dict] = []

    def call(self, method: str, payload: dict) -> dict:
        self.sent.append((method, payload))
        if method == "getUpdates":
            return {"ok": True, "result": self.updates}
        return {"ok": True, "result": {"message_id": len(self.sent)}}

    def send(self, method: str, payload: dict) -> dict:
        return self.call(method, payload)


class Telegram:
    """The real Bot API, and the only place this file speaks HTTP."""

    def __init__(self, token: str, timeout_s: int = 30) -> None:
        self.token, self.timeout = token, timeout_s

    def _post(self, method: str, payload: dict) -> dict:
        body = json.dumps(payload).encode()
        req = Request(f"https://api.telegram.org/bot{self.token}/{method}", data=body,
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode())
        except (URLError, OSError, ValueError) as e:
            # A network failure is not a reason to take the AOS down with it, and it is
            # not a reason to lie either: the caller sees `ok: False` and the digest stays
            # owed. Measured live 2026-11-12: four sends failed in a row with "Network
            # error" and the kernel's own retry (OS-5) held the cursor — the adapter does
            # not have to.
            return {"ok": False, "description": str(e)}

    def call(self, method: str, payload: dict) -> dict:
        if method == "getUpdates":
            payload = {**payload, "timeout": self.timeout}
        return self._post(method, payload)

    def send(self, method: str, payload: dict) -> dict:
        """The transport, addressed the way the caller compares it.

        `deliver` reads `.get("ok")` off the result, so this returns the answer rather than
        None. It used to return None because the class only defined `call`: every outbound
        send from `deliver` raised AttributeError before it could report anything, which is
        the same "the digest is owed and nobody is told" defect in a different coat.
        """
        return self.call(method, payload)


# ── the kernel seam ───────────────────────────────────────────────────────────

class Holon:
    """Every Holon call is a CLI subprocess, run as this process's kernel user.

    That is deliberate and it is the whole trust story: `security.principal()` resolves
    the process holding the Chair key, so an adapter that runs as the kernel's user
    outside every sandbox speaks AS the Chair, and a body (which runs as the sandboxed
    agent user, holding a run token) never can. No auth code here means no auth to get
    wrong here.
    """

    def __init__(self, home: str | None = None, api=None) -> None:
        self.home = home or os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
        self.api = api      # injected by tests; the real path uses subprocess

    def run(self, *argv: str) -> str:
        cmd = [sys.executable, "-m", "holon", "--home", self.home, "--json", *map(str, argv)]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=str(DIST_ROOT),
                           env={**os.environ, "PYTHONPATH": str(DIST_ROOT)})
        return p.stdout if p.returncode == 0 else f"holon {argv[0]} failed: {(p.stderr or '')[:800]}"

    def json(self, *argv: str):
        try:
            return json.loads(self.run(*argv))
        except (ValueError, Exception):
            return {}

    def actor(self, identity: str) -> str | None:
        """Who this channel identity is, per the kernel's ONE rule (R5).

        None means THE KERNEL DID NOT ANSWER -- a different fact from "you are not the
        Chair", and the two must not render the same. The old code returned "anonymous" for
        both, so an outage told the operator their channel was not the Chair's: a failure
        that accuses the reader instead of reporting itself. `chair-check` also publishes a
        `chair` boolean (cli.py:526); it is not used here because the actor string is what
        every caller compares, and the boolean is the kernel's answer to the same question.
        """
        try:
            raw = self.run("chair-check", identity)
        except Exception:
            return None
        try:
            return json.loads(raw).get("actor") or None
        except ValueError:
            return None


# ── rendering: a row becomes a button ─────────────────────────────────────────

def render_digest(rows: list[dict]) -> tuple[str, list[list[dict]]]:
    """`digest_rows()` -> Telegram text + inline keyboard.

    THE RENDERER LIVES IN `render.py` AND THIS IS ITS ONLY CALLER. Two renderers for one
    surface is how a fix lands on the path nobody uses: this function used to build the
    whole digest itself, and it was the copy the live unit ran while the better one sat in a
    design document. It now delegates, so there is one place where a row becomes a line.

    What it keeps, because only the adapter knows it: the kernel's grouping order and the
    callback namespace the rest of this file routes on. Everything about *shape* -- budgets,
    pagination, the array-of-rows keyboard, plain language, the absence states -- belongs to
    the renderer and is tested there (`tests/test_tg_render.py`).
    """
    return _render.screen("inbox", rows)


def _digest_line(r: dict) -> str:
    """The operator-visible line: a SUBJECT, not the command that would open it.

    This is the row that mattered most. The kernel's digest text ends every owed row with
    `(holon <verb> <id>)` -- a shell command and a 27-character opaque id -- and 190 of 191 live
    rows read that way. The button already carries the id, where it cannot be mistyped, so the
    visible line drops the parenthetical and caps the subject at something a phone can hold.
    """
    text = str(r.get("text") or "").strip()
    stripped = re.sub(r"\s*\((?:holon )?[a-zA-Z][a-zA-Z ]+? [a-zA-Z][a-zA-Z0-9_]{5,}\)\s*$", "", text)
    text = stripped or text
    return text if len(text) <= 220 else text[:217] + "..."


def _row_buttons(r: dict) -> list[dict]:
    kind, rid, text = r.get("kind"), r.get("id"), r.get("text", "")
    if not rid:
        return []
    label = _label(text)
    if kind == vocab.DIGEST_DECISION:
        return [{"text": f"✅ {label}", "callback_data": f"act:approve:{rid}"},
                {"text": f"✖ Reject: {label}", "callback_data": f"act:reject:{rid}"}]
    if kind == vocab.DIGEST_QUESTION:
        return [{"text": f"💬 {label}", "callback_data": f"act:reply:{rid}"}]
    return [{"text": f"🔎 {label}", "callback_data": f"act:show:{rid}"}]


def _escape_markdown(text: str) -> str:
    """Make kernel text safe to send with `parse_mode=Markdown`.

    The renderer's own headings use `*emphasis*, and those must stay live. Everything else
    arrives from the kernel -- a title, an intent, a failure reason -- and can contain any of
    Telegram's Markdown characters. One unbalanced backtick is enough: the live digest carried
    `` `holon doctor` `` and the API refused the whole message with
    "can't parse entities: Can't find end of the entity starting at byte offset 609", which is
    a silent loss from the reader's side and a failed send from ours.

    Rather than escape the content and then un-escape the renderer's markup, this escapes
    everything and then restores the renderer's own heading markers, which are the only
    intentional markup in a digest: a line that begins and ends with `*`.
    """
    escaped = re.sub(r"([_*`\[\]()~>#+\-=|{}.!])", r"\\\1", str(text or ""))
    # the renderer's section headings: a whole line wrapped in single asterisks. The escape
    # pass above turned those markers into `\*`, so restore the PAIR on any line that is
    # nothing but an emphasised phrase -- the only intentional markup in a digest.
    return re.sub(r"(?m)^\\?\*(.+?)\\?\*$", r"*\1*", escaped)


def _nav_row() -> list[dict]:
    return [{"text": "Status", "callback_data": "nav:status"},
            {"text": "Board", "callback_data": "nav:board"},
            {"text": "Approvals", "callback_data": "nav:approvals"}]


def _label(text: str) -> str:
    """The row's subject, without the id it ends with.

    The prose ends with `(verb id)`. Cutting at the last ` (` gives the subject; the id is
    not repeated because it is not typable and the callback already carries it.
    """
    t = text.strip()
    if " (" in t:
        t = t.rsplit(" (", 1)[0]
    return t[:60] + ("…" if len(t) > 60 else "")


# Telegram's own limits: 4096 characters of text and 100 inline buttons per message. Both are
# hard rejections (`message text is empty` / `reply markup is too long` -- the second arrives as
# a 400 that the sender cannot distinguish from a network fault), so a surface that exceeds
# either loses the whole message. The budget is deliberately below the cap: Markdown markers,
# the heading and the nav row are not counted by the sender's arithmetic but are sent.
MAX_MESSAGE_CHARS = 3500
MAX_BUTTONS = 90


def _fit(text: str, key_rows: list[list[dict]]) -> list[tuple[str, list[list[dict]]]]:
    """Split one message into Telegram-sized pieces, keeping every button.

    Buttons are never dropped: a row whose buttons do not fit starts a new message, and a
    message's nav row is repeated on each piece so the reader can always move. Text is cut on a
    line boundary, because a subject cut mid-word is worse than a subject cut short.
    """
    out: list[tuple[str, list[list[dict]]]] = []
    lines = text.split("\n")
    # key_rows is parallel to the non-nav rows the renderer emitted; the nav rows are appended
    # last, and THERE MAY BE MORE THAN ONE (the renderer's `_with_nav` emits a paging row and a
    # home row). Stripping only the last one made a nav row look like content, so it was
    # distributed among the bullets and a real row lost its place -- which is how the button
    # count came out short. Strip every trailing nav row.
    def _is_nav(row: list[dict]) -> bool:
        return bool(row) and all(b.get("callback_data", "").startswith("nav:")
                                 for b in row)

    nav: list[list[dict]] = []
    while key_rows and _is_nav(key_rows[-1]):
        nav.insert(0, key_rows.pop())
    content = list(key_rows)
    # THE LINE/ROW MAP IS NOT 1:1. `render_digest` once emitted exactly one button row per
    # bullet line, and `_fit` relied on that. The renderer does not: the incidents screen emits
    # one row per GROUP and one per ITEM beneath it, so 6 bullet lines carried 12 rows and half
    # the buttons were silently dropped -- `sum` counted 18 produced and 7 delivered. So the
    # rows are distributed by PROPORTION of the lines that carry bullets, and any remainder is
    # appended to the last piece, where the subject it belongs to already sits.
    bullet_idx = [i for i, l in enumerate(lines) if l.startswith("• ")]
    per_line: dict[int, list[list[dict]]] = {}
    if bullet_idx and content:
        # rows that belong to a bullet line, in order; a screen with more rows than bullets
        # gives each bullet the rows its position implies and leaves the rest to the tail.
        base, extra = divmod(len(content), len(bullet_idx))
        at = 0
        for n, li in enumerate(bullet_idx):
            take = base + (1 if n < extra else 0)
            per_line[li] = content[at:at + take]
            at += take
        # whatever the proportion did not place (a screen that emits trailing rows with no
        # bullet at all) goes to the last bullet line rather than vanishing.
        if at < len(content) and bullet_idx:
            per_line[bullet_idx[-1]] = per_line[bullet_idx[-1]] + content[at:]

    ki = 0
    cur: list[str] = []
    cur_keys: list[list[dict]] = []
    size = 0

    def flush():
        nonlocal cur, cur_keys, size
        if not cur:
            return
        out.append(("\n".join(cur), cur_keys + nav))
        cur, cur_keys, size = [], [], 0

    for line_no, line in enumerate(lines):
        cost = len(line) + 1
        # a line that belongs to a row with buttons takes that row's buttons with it
        row_keys = per_line.get(line_no, [])
        # `inline_keyboard` is an ARRAY OF ROWS: [[button, ...], [button, ...]]. A row is
        # appended whole, never spliced in -- extending here produced [btn, btn, [nav]] for
        # every input, which is a bare button where Telegram requires an array, and it
        # rejected every real digest. Proven by running _fit on three rendered rows.
        row_buttons = len(row_keys)
        if cur and (size + cost > MAX_MESSAGE_CHARS
                    or sum(len(r) for r in cur_keys) + row_buttons > MAX_BUTTONS):
            flush()
        cur.append(line)
        # `row_keys` is a LIST OF ROWS, and `cur_keys` is a list of rows -- so it extends. The
        # earlier `append` nested a list inside the keyboard (`[[btn, btn]]` became
        # `[[[btn, btn]]]`) and made the button budget count rows as one button each, which is
        # the other half of why the count came out short.
        if row_keys:
            cur_keys.extend(row_keys)
        size += cost
    flush()
    return out or [("Nothing needs you.", nav)]

# ── the session: what a press does ────────────────────────────────────────────

class Bot:
    """Long-poll, route, render. No state beyond the poll offset and the two-tap gate."""

    def __init__(self, api, holon: Holon, offset_file: Path) -> None:
        self.api, self.k, self.offset_file = api, holon, offset_file
        # A press is either CONFIRM (tap the same button again) or INPUT (type the answer).
        # They are different modes because they ask different things of the same person, and
        # a telegram message carries either a button press or typed text, never both.
        self.pending: dict[int, dict] = {}

    # ── outbound ──
    def deliver(self, message: str, digest_json: str) -> int:
        """The `[notify] command`: one message to every Chair channel, with its buttons.

        Returns the number of sends that FAILED, and `main` turns that into the exit code.

        WHY THE COUNT AND NOT A BARE RETURN. The kernel runs this as `[notify] command` and
        reads `returncode == 0` as "the digest was delivered", then advances its cursor so the
        rows are never offered again (service.notify). This function used to swallow every
        failure -- an empty channel list, an unreachable API, a 4096-character overflow -- and
        return None, so the Chair silently stopped receiving the digest while the audit trail
        said it was sent. Measured 2026-11-17: the live 191-row digest renders 43,152 characters
        and 194 buttons against Telegram's caps of 4,096 and 100, so this is not hypothetical.
        A send that did not happen must not be recorded as one that did.
        """
        try:
            rows = json.loads(digest_json) if digest_json else []
        except ValueError:
            rows = []
        text, keys = render_digest(rows)
        channels = (self.k.json("chair-channels").get("channels") or [])
        if not channels:
            print("telegram: no Chair channel is configured ([chair] channels); nothing was "
                  "delivered", file=sys.stderr)
            return 1
        failed = 0
        for chat in channels:
            chat_id = chat.rsplit(":", 1)[-1]
            body = f"{message}\n\n{text}" if rows else message
            # The body is KERNEL text, and the renderer's own headings use Markdown for
            # emphasis. Telegram parses the whole message as Markdown, so a single backtick in
            # an incident subject -- `holon doctor`, which the kernel emits -- opens a code span
            # that never closes and the API rejects the ENTIRE message: 400 "can't parse
            # entities". Measured on the live digest, 202 rows, byte offset 609. Content-derived
            # text is escaped; only the renderer's own markers stay live.
            for chunk, chunk_keys in _fit(_escape_markdown(body), keys):
                res = self.api.send("sendMessage", {
                    "chat_id": chat_id, "text": chunk, "parse_mode": "Markdown",
                    **({"reply_markup": {"inline_keyboard": chunk_keys}} if chunk_keys else {})})
                if not (res or {}).get("ok", True):
                    failed += 1
                    print(f"telegram: send to {chat_id} failed: "
                          f"{str(res.get('description'))[:200]}", file=sys.stderr)
        return failed

    # ── inbound ──
    def poll_once(self) -> None:
        res = self.api.call("getUpdates", {"offset": self._offset(), "timeout": 25})
        for u in res.get("result", []):
            self._offset(u["update_id"] + 1)
            msg = u.get("message") or {}
            cb = u.get("callback_query") or {}
            chat = (msg.get("chat") or cb.get("from", {}).get("chat") or {}).get("id") \
                or cb.get("message", {}).get("chat", {}).get("id")
            if not chat:
                continue
            identity = f"telegram:{msg.get('from', {}).get('id') or cb.get('from', {}).get('id')}"
            who = self.k.actor(identity)
            if who is None:
                # The kernel did not answer. Say THAT, and do not touch pending state --
                # an outage must not silently cancel a confirmation the Chair armed.
                self.api.send("sendMessage", {
                    "chat_id": chat,
                    "text": "I can't reach the organization right now.\n"
                            "This is about the connection, not about you.\n"
                            "Try again in a moment."})
                continue
            if who != vocab.CHAIR:
                self.api.send("sendMessage", {"chat_id": chat, "text": "This channel is not the Chair's."})
                continue
            text = (msg.get("text") or "").strip()
            # /cancel is the ONE slash command that must reach the pending handler first.
            # Routing it through _command made it answer "I don't know that one" AND leave
            # the confirmation armed, so the next unrelated message was eaten as a cancel.
            if text.lower() == "/cancel" and chat in self.pending:
                self._second_tap(chat, text)
            elif cb:
                self._callback(chat, cb)
            elif text.startswith("/"):
                self._command(chat, text)
            elif chat in self.pending:
                self._second_tap(chat, text)
            else:
                # A message with nothing pending used to get NO reply at all. Say what is
                # available rather than leaving the operator typing into silence.
                self.api.send("sendMessage", {
                    "chat_id": chat,
                    "text": "Send /help to see what I can do."})

    def _command(self, chat: int, text: str) -> None:
        parts = text.split()
        cmd, args = parts[0].lower(), parts[1:]
        if cmd in ("/start", "/help"):
            body, keys = __doc__.split("## What you can do with it")[-1], [[{"text": "Status", "callback_data": "nav:status"},
                                                                           {"text": "Approvals", "callback_data": "nav:approvals"}]]
        elif cmd == "/status":
            body, keys = self.k.run("status"), None
        elif cmd == "/board":
            body, keys = self.k.run("task", "list", "--stages", "--status", vocab.STAGE_READY, "--limit", "15"),\
                [[{"text": f"Approvals", "callback_data": "nav:approvals"},
                  {"text": "Digest", "callback_data": "nav:digest"}]]
        elif cmd == "/approvals":
            body, keys = self.k.run("plan", "queue"), None
        elif cmd == "/digest":
            # `--all`, because the notify cursor moves when a digest is SENT -- and a Chair
            # who asks "what needs me" wants what is still unanswered, not what has not been
            # announced. The two are different facts and the cursor tracks the second one.
            rows = self.k.json("digest", "--all")
            body, keys = render_digest(rows) if isinstance(rows, list) else ("Nothing needs you.", None)
        elif cmd == "/msg" and len(args) >= 2:
            body, keys = self.k.run("msg", "reply", args[0], " ".join(args[1:])), None
        else:
            body, keys = "I don't know that one. /help lists what I can do.", None
        self.api.send("sendMessage", {"chat_id": chat,
                                      "text": _escape_markdown(body)[:3900],
                                      **({"reply_markup": {"inline_keyboard": keys}} if keys else {})})

    def _callback(self, chat: int, cb: dict) -> None:
        data, msg_id = cb.get("data", ""), (cb.get("message") or {}).get("message_id")
        # callback data is `namespace:action:id` -- THREE parts, and splitting it into two
        # silently turns "act:reply:msg_01M…" into the action "reply" with the id "msg_01M…"
        # glued to it, which is how a reply button ends up answering the wrong message.
        parts = data.split(":", 2)
        ns = parts[0]
        action = parts[1] if len(parts) > 1 else ""
        rid = parts[2] if len(parts) > 2 else ""
        if ns == "nav":
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"]})
            body, keys = self._screen(action)
            self.api.send("editMessageText", {"chat_id": chat, "message_id": msg_id, "text": body[:3900],
                                              **({"reply_markup": {"inline_keyboard": keys}} if keys else {})})
            return
        # EVERY mutating action takes two taps. The first one asks; the second one does.
        # (finding R4: a single mis-tap on a phone destroys work and there is no undo)
        wait = self.pending.get(chat)
        if wait and wait.get("mode") == "confirm" and wait.get("data") == data:
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "done"})
            self.pending.pop(chat, None)
            body = self._act(data)
            self.api.send("editMessageText", {"chat_id": chat, "message_id": msg_id, "text": body[:3900]})
            return
        if ns == "act" and action == "reply":
            # A question wants an ANSWER, not a confirmation: the second step is typing it.
            self.pending[chat] = {"mode": "input", "verb": action, "id": rid}
            self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "Send your answer."})
            self.api.send("sendMessage", {"chat_id": chat,
                                          "text": "What is your answer? Type it here (or /cancel)."})
            return
        self.pending[chat] = {"mode": "confirm", "data": data, "verb": action, "id": rid}
        self.api.send("answerCallbackQuery", {"callback_query_id": cb["id"],
                                              "text": "Press again to confirm — this changes work."})
        self.api.send("sendMessage", {"chat_id": chat,
                                      "text": f"Confirm: {data}. Press the same button again, or type /cancel."})

    def _second_tap(self, chat: int, text: str) -> None:
        """A typed message either ANSWERS a pending question or CANCELS a pending tap.

        It never guesses: an answer is sent only where an answer was asked for, and
        anything else typed while a confirmation is pending cancels it.
        """
        wait = self.pending.pop(chat, None)
        if not wait:
            self.api.send("sendMessage", {"chat_id": chat, "text": "Nothing is waiting for an answer."})
            return
        if text.strip().lower() == "/cancel":
            self.api.send("sendMessage", {"chat_id": chat, "text": "Cancelled."})
            return
        if wait.get("mode") == "input":
            body = self.k.run("msg", "reply", wait["id"], text.strip())
            self.api.send("sendMessage", {"chat_id": chat, "text": body[:3900]})
            return
        self.api.send("sendMessage", {"chat_id": chat, "text": f"Cancelled: {wait.get('verb')} {wait.get('id')}"})

    def _act(self, data: str) -> str:
        parts = data.split(":", 2)
        action = parts[1] if len(parts) > 1 else ""
        rid = parts[2] if len(parts) > 2 else ""
        if action == "approve":
            return self.k.run("plan", "approve", rid)
        if action == "reject":
            return self.k.run("plan", "reject", rid)
        return self.k.run("task", "show", rid)

    def _screen(self, name: str) -> tuple[str, list[list[dict]]]:
        if name == "board":
            return (self.k.run("task", "list", "--stages", "--status", vocab.STAGE_READY, "--limit", "15"),
                    _nav_row())
        if name == "approvals":
            return self.k.run("plan", "queue"), _nav_row()
        if name == "digest":
            # This button rendered `status` -- a digest button that shows a status screen is
            # the kind of lie a reader stops trusting. It renders the digest it is named for.
            # `holon digest --json` is the same rows `digest_rows()` builds -- the CLI is
            # this surface's only seam to the kernel, and it must not invent a second path.
            return render_digest(self.k.json("digest", "--all", "--json") or [])
        if name == "status":
            return self.k.run("status"), _nav_row()
        return self.k.run("status"), _nav_row()

    # ── the offset, so a restart does not replay the whole history ──
    def _offset(self, next_: int | None = None) -> int:
        if next_ is not None:
            self._n = next_
            try:
                self.offset_file.write_text(str(next_))
            except OSError:
                pass
            return next_
        if getattr(self, "_n", None) is not None:
            return self._n
        try:
            self._n = int(self.offset_file.read_text().strip() or 0)
        except (OSError, ValueError):
            self._n = 0
        return self._n

    def serve(self) -> None:
        while True:
            try:
                self.poll_once()
            except KeyboardInterrupt:
                return
            except Exception as e:              # a poll that dies must not kill the unit
                sys.stderr.write(f"holon-telegram: {e}\n")
                time.sleep(5)


# ── the two entry points ─────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    home = os.environ.get("HOLON_HOME") or str(Path.home() / "holon")
    cfg = _config(home)
    if argv and argv[0] == "deliver":
        # the kernel's [notify] command: {message} and {digest_json} are substituted
        text, digest = "", ""
        for i, a in enumerate(argv):
            if a in ("--message", "--digest-json") and i + 1 < len(argv):
                if a == "--message":
                    text = argv[i + 1]
                else:
                    digest = argv[i + 1]
        bot = Bot(Telegram(cfg["bot_token"]), Holon(home), OFFSET)
        # A non-zero exit is the only signal the kernel has that the digest did NOT land: it
        # reads `returncode == 0` as delivered and advances its cursor, so returning 0 here
        # loses those rows permanently and records the loss as a success.
        return 1 if bot.deliver(text, digest) else 0
    Bot(Telegram(cfg["bot_token"]), Holon(home), OFFSET).serve()
    return 0


def _config(home: str) -> dict:
    """The bot token, resolved from the INSTANCE outward -- never from this checkout.

    WHY THE ORDER MATTERS. `adapters/telegram/telegram.json` is a TRACKED file in a public
    repository. A token written there is one `git add -A` away from being published, and the
    file's own comment says "0600" while git records 0644 for everyone who clones. Law: keys
    live in the instance, not in the code. So the real token is read from the instance's own
    config, and the checkout's file stays a tokenless placeholder.

      1. `TELEGRAM_BOT_TOKEN` in the environment -- for a one-off run and for the unit
      2. `$HOLON_HOME/telegram.json` (the instance) -- the deployment's real home
      3. this adapter's `telegram.json` (the checkout) -- a placeholder, so a dev checkout
         still runs and fails loudly rather than silently sending nowhere

    The Chair's CHAT ids are not here — they live in the kernel's `[chair] channels`, and
    the adapter asks the kernel whether an inbound sender is the Chair (`holon
    chair-check`). Two stores of "who is the Chair" is the defect the 2026-10-24 audit
    called R5; this adapter does not add a third.
    """
    cfg: dict = {}
    # 3. the checkout's placeholder, lowest precedence, so 1 and 2 override it
    if CFG.exists():
        try:
            cfg = json.loads(CFG.read_text() or "{}")
        except ValueError:
            cfg = {}
    # 2. the instance's own config
    instance_cfg = Path(home).expanduser() / "telegram.json"
    if instance_cfg.exists():
        try:
            cfg.update(json.loads(instance_cfg.read_text() or "{}"))
        except ValueError:
            pass
    # 1. the environment wins
    env_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if env_token:
        cfg["bot_token"] = env_token
    cfg.setdefault("bot_token", os.environ.get("TELEGRAM_BOT_TOKEN", ""))
    return cfg


if __name__ == "__main__":
    raise SystemExit(main())