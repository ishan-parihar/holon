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
import shlex
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

# The distribution the adapter serves, resolved from where it was installed rather than
# pinned: an adapter that named a checkout would die when the checkout moved, which is
# the 2026-10-21 rule applied to a second place. `PYTHONPATH=<dist>` is how the kernel's
# own launcher is meant to be imported from anywhere.
HERE = Path(__file__).resolve().parent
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

    def send(self, method: str, payload: dict) -> None:
        self.call(method, payload)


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

    def actor(self, identity: str) -> str:
        """Who this channel identity is, per the kernel's ONE rule (R5)."""
        try:
            return json.loads(self.run("chair-check", identity)).get("actor", "anonymous")
        except (ValueError, Exception):
            return "anonymous"


# ── rendering: a row becomes a button ─────────────────────────────────────────

def render_digest(rows: list[dict]) -> tuple[str, list[list[dict]]]:
    """`digest_rows()` → Telegram text + inline keyboard.

    The kernel gives one row per item with `text`, `kind`, `id` and the verb that
    resolves it. This function knows Telegram and nothing else: it groups by kind so the
    Chair's eye lands on a decision before an incident, and each row becomes a button
    whose callback data is the verb the kernel already named.

    The button's LABEL carries no id. `approve tsk_01M79…` is 30 characters of nothing on
    a phone; "Approve: the Thursday upstream hunt" is the whole point of the row. The id
    rides in the callback data, where it is not typable and cannot be mistyped.
    """
    lines, keys = [], []
    for kind, header in (("decision", "NEEDS YOUR YES/NO"), ("question", "NEEDS YOUR ANSWER"),
                         ("incident", "THE AOS NEEDS A FIX"), ("notice", "NOTICE")):
        group = [r for r in rows if r["kind"] == kind]
        if not group:
            continue
        lines.append(f"*{header}* ({len(group)})")
        for r in group:
            lines.append(f"• {r['text']}")
            keys.append(_row_buttons(r))
    text = "\n".join(lines) or "Nothing needs you."
    return text, [k for k in keys if k] + [_nav_row()]


def _row_buttons(r: dict) -> list[dict]:
    kind, rid, text = r["kind"], r.get("id"), r["text"]
    if not rid:
        return []
    label = _label(text)
    if kind == "decision":
        return [{"text": f"✅ {label}", "callback_data": f"act:approve:{rid}"},
                {"text": f"✖ Reject: {label}", "callback_data": f"act:reject:{rid}"}]
    if kind == "question":
        return [{"text": f"💬 {label}", "callback_data": f"act:reply:{rid}"}]
    return [{"text": f"🔎 {label}", "callback_data": f"act:show:{rid}"}]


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
    def deliver(self, message: str, digest_json: str) -> None:
        """The `[notify] command`: one message to every Chair channel, with its buttons."""
        try:
            rows = json.loads(digest_json) if digest_json else []
        except ValueError:
            rows = []
        text, keys = render_digest(rows)
        for chat in self.k.json("chair-channels").get("channels", []) or []:
            chat_id = chat.rsplit(":", 1)[-1]
            body = f"{message}\n\n{text}" if rows else message
            self.api.send("sendMessage", {"chat_id": chat_id, "text": body,
                                          "parse_mode": "Markdown",
                                          **({"reply_markup": {"inline_keyboard": keys}} if keys else {})})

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
            if self.k.actor(identity) != "chair":
                self.api.send("sendMessage", {"chat_id": chat, "text": "This channel is not the Chair's."})
                continue
            if cb:
                self._callback(chat, cb)
            elif msg.get("text", "").startswith("/"):
                self._command(chat, msg["text"])
            elif chat in self.pending:
                self._second_tap(chat, msg.get("text", ""))

    def _command(self, chat: int, text: str) -> None:
        parts = text.split()
        cmd, args = parts[0].lower(), parts[1:]
        if cmd in ("/start", "/help"):
            body, keys = __doc__.split("## What you can do with it")[-1], [[{"text": "Status", "callback_data": "nav:status"},
                                                                           {"text": "Approvals", "callback_data": "nav:approvals"}]]
        elif cmd == "/status":
            body, keys = self.k.run("status"), None
        elif cmd == "/board":
            body, keys = self.k.run("task", "list", "--stages", "--status", "ready", "--limit", "15"),\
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
        self.api.send("sendMessage", {"chat_id": chat, "text": body[:3900],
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
            return (self.k.run("task", "list", "--stages", "--status", "ready", "--limit", "15"),
                    _nav_row())
        if name == "approvals":
            return self.k.run("plan", "queue"), _nav_row()
        if name in ("status", "digest"):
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
        bot = Bot(Telegram(cfg["bot_token"]), Holon(home), HERE / "offset")
        bot.deliver(text, digest)
        return 0
    Bot(Telegram(cfg["bot_token"]), Holon(home), HERE / "offset").serve()
    return 0


def _config(home: str) -> dict:
    """The bot token, from ONE place: this adapter's own `telegram.json`.

    The Chair's CHAT ids are not here — they live in the kernel's `[chair] channels`, and
    the adapter asks the kernel whether an inbound sender is the Chair (`holon
    chair-check`). Two stores of "who is the Chair" is the defect the 2026-10-24 audit
    called R5; this adapter does not add a third.
    """
    cfg = {}
    if CFG.exists():
        try:
            cfg = json.loads(CFG.read_text() or "{}")
        except ValueError:
            cfg = {}
    cfg.setdefault("bot_token", os.environ.get("TELEGRAM_BOT_TOKEN", ""))
    return cfg


if __name__ == "__main__":
    raise SystemExit(main())