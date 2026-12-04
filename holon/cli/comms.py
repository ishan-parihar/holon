"""`holon` communication (messages, topics, notifications) commands.

Split from holon/cli.py on 2026-12-04 (plan row W1-3): the single 5,775-line
module became a package so each domain's commands live beside each other.
The plumbing (registry, output, idempotency, human rows) stays in `_core`;
only the names this domain actually uses are imported.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from holon import __version__
from holon.core import vocab
from holon.core.paths import Home, HomeNotSet

from holon.cli._core import AS, _me, _out, _text_arg, arg, command

# ── communication ─────────────────────────────────────────────────────────
def _sender(args, k) -> str:
    me = _me(args, k, required=False)
    return f"emp:{me}" if me else vocab.CHAIR

@command("msg send", "employee", "message a colleague, a department, the organization or the Chair",
         AS, arg("to", help="emp:<id> | dept:<slug> | org | chair"), arg("body", text=True), arg("--task"),
         arg("--kind", choices=list(vocab.MESSAGE_KINDS),
             help="the message kind; the default is `dm`, or `channel` to a department or the org. "
                  "Send `question` or `request` to the Chair and the digest owes it until it is answered "
                  "or delivered"),
         arg("--literal", action="store_true", help="the body is literal text: a runtime relaying it must not "
             "let '@path' or '-' choose a file"))
def cmd_msg_send(args, k):
    body = args.body if args.literal else _text_arg(args.body)
    kind = args.kind or ("channel" if args.to.startswith(("dept:", "org")) else "dm")
    mid = k.work.post_message(_sender(args, k), args.to, body, kind=kind, task_id=args.task)
    _out(args, {"id": mid}, f"sent {mid} to {args.to}")

@command("msg inbox", "employee", "your messages (and your department's)", AS, mutates=False)
def cmd_msg_inbox(args, k):
    ms = k.inbox(_sender(args, k))
    _out(args, ms, "\n".join(f"{m['ts'][:16]} [{m['kind']}] {m['sender']} → {m['to_ref']}: {m['body'][:160]}"
                             for m in ms) or "inbox empty")

@command("msg reply", "employee", "answer a message, in the thread it belongs to",
         AS, arg("message", help="the message id you are answering"), arg("body", text=True),
         arg("--literal", action="store_true", help="the body is literal text: a runtime relaying it must not "
             "let '@path' or '-' choose a file"))
def cmd_msg_reply(args, k):
    body = args.body if args.literal else _text_arg(args.body)
    mid = k.work.reply(args.message, _sender(args, k), body)
    _out(args, {"id": mid}, f"replied {mid} in the thread it answers")

@command("topic bind", "chair",
         "bind a forum topic to an employee: the kernel mints the mapping (AD-007)",
         arg("chat_id", type=int, help="the supergroup's chat id"),
         arg("topic_id", type=int, help="the topic's message_thread_id"),
         arg("employee", help="the employee the topic belongs to"),
         arg("--title", default="", help="a label for the topic"))
def cmd_topic_bind(args, k):
    # AD-007's minting path. The kernel resolves the employee and writes the mapping, so the
    # adapter never authors an identity -- it stores what it is handed. Chair-only: a topic binds
    # a conversation to an agent's authority, and an employee who could bind their own topic would
    # be choosing which identity answers them.
    r = k.org.bind_topic(args.chat_id, args.topic_id, args.employee, title=args.title)
    _out(args, r, "\n".join([
        f"topic {r['topic_id']} in chat {r['chat_id']} -> {r['employee_id']}",
        f"minted by {r['minted_by']}" + (f" · {r['title']}" if r['title'] else ""),
        "",
        "The adapter reads this with `topic list`; it never derives it from the platform."]))

@command("topic unbind", "chair",
         "remove a topic binding; the topic stops resolving to that employee",
         arg("chat_id", type=int, help="the supergroup's chat id"),
         arg("topic_id", type=int, help="the topic's message_thread_id"))
def cmd_topic_unbind(args, k):
    removed = k.org.unbind_topic(args.chat_id, args.topic_id)
    _out(args, {"removed": removed},
         f"topic {args.topic_id} unbound" if removed
         else f"topic {args.topic_id} in chat {args.chat_id} was not bound")

@command("topic list", "any",
         "every topic bound to an employee, newest first (what the adapter reads)",
         mutates=False)
def cmd_topic_list(args, k):
    rows = k.org.topic_bindings()
    _out(args, rows, "\n".join(
        f"{r['chat_id']}:{r['topic_id']:<12} {r['employee_id']:<28} "
        f"{r.get('employee_name') or '(gone)'}  {r.get('title') or ''}  [{r['minted_by']}]"
        for r in rows) or "no topics are bound; `holon topic bind <chat> <topic> <emp>`")

@command("msg ack", "employee",
         "acknowledge a message: `acked_at` is stamped and the heartbeat stops re-offering it",
         AS, arg("message", help="the message id you are acknowledging"))
def cmd_msg_ack(args, k):
    # T-20. The flag existed, `Work.ack` existed, and nothing set it: `acked_at` was reachable
    # only from Python, while the heartbeat re-offers an unacked message on every tick and the
    # messages screen shows the requirement to a reader who could not clear it. Idempotent --
    # `Work.ack` filters on `acked_at IS NULL`, so a second call is a no-op rather than a new
    # stamp, and the reply says which happened.
    before = {m["id"]: m for m in k.work.messages(limit=500)}
    k.work.ack([args.message])
    after = {m["id"]: m for m in k.work.messages(limit=500)}
    was = (before.get(args.message) or {}).get("acked_at")
    now = (after.get(args.message) or {}).get("acked_at")
    # The note is IN THE PAYLOAD, not only in the prose: `--json` is the surface a caller and a
    # runtime read, and a note that exists only on the human path is a fact half the readers
    # cannot see. "already" matters -- it is the difference between an ack and a no-op.
    note = ("was already acknowledged" if was else
            "acknowledged" if now else
            "no such message, so nothing was acknowledged")
    _out(args, {"id": args.message, "acked": bool(now), "note": note}, note)

@command("msg thread", "employee", "read a conversation: the message and every reply to it",
         AS, arg("message", help="any message id in the thread"), mutates=False)
def cmd_msg_thread(args, k):
    ms = k.work.thread(args.message)
    _out(args, ms, "\n".join(f"{m['ts'][:16]} [{m['kind']}] {m['sender']} → {m['to_ref']}: {m['body'][:200]}"
                             for m in ms) or "no such thread")

@command("msg request", "employee", "ask another department for work (it becomes work there)",
         AS, arg("dept"), arg("title"), arg("--intent", required=True, text=True, help="text, '-' for stdin, or @file"),
         arg("--acceptance", text=True, help="text, '-' for stdin, or @file"),
         arg("--service", metavar="unit:service", help="a declared service (K-5): validated against the "
             "bylaws registry, and named in the request so the performer knows which entry point to run"),
         arg("--priority", type=int, default=3, choices=list(vocab.PRIORITIES)))
def cmd_msg_request(args, k):
    title = args.title
    if args.service:
        u, _, s = args.service.rpartition(":")
        if not u or not k.wconn.execute("SELECT 1 FROM unit_services WHERE slug=? AND service=?",
                                       (u, s)).fetchone():
            raise ValueError(f"{args.service!r} is not a declared service (holon bylaws sync; "
                             "api_services lists them)")
        title = f"[{args.service}] {title}"
    t = k.request(_sender(args, k), args.dept, title, _text_arg(args.intent),
                  acceptance=_text_arg(args.acceptance), priority=args.priority)
    _out(args, t, f"request filed as {t['id']} in {args.dept}")

