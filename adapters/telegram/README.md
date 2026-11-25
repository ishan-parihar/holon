# Holon ⇄ Telegram

The Chair's phone as a control surface: what the AOS needs from you, with a button per item,
and a way to answer, approve and browse from the same chat.

| Direction | How | What runs it |
|---|---|---|
| **out** | the kernel's heartbeat shells `[notify] command` with `{message}` and `{digest_json}` | `holon_telegram.py deliver --message … --digest-json …` |
| **in** | a `getUpdates` long-poll answers slash commands and button presses | `holon_telegram.py serve` (the unit) |

## What it is not

**No new auth.** Every inbound update is offered to the kernel's `holon chair-check
<telegram:id>`, and the actor gate is enforced where the command *runs*: the adapter is a
process holding the Chair key, so it speaks as the Chair, and a body (a sandboxed agent
user with a run token) never can. The 2026-10-24 audit called two Chair identity stores its
**R5**; this adapter adds none.

**No modals** — the Bot API has no modal dialogs. The equivalent is two things it *does*
have: `answerCallbackQuery` (a 200-character toast) and `editMessageText` (the message
rewrites itself in place). Every mutating action therefore takes **two taps**: the first
toasts "press again to confirm", the second does it. That is also the fix for the audit's
**R4** (one destructive class button-reachable with no second gate).

## Proving it works (read this before claiming "verified")

A unit test asks whether a function does what its author wrote. The operator asks whether the
surface works. Twelve consecutive rounds of the first were green while the second was false, so
this adapter carries the second kind of check:

```sh
python3 -c "
import sys; sys.path.insert(0, 'adapters/telegram'); sys.path.insert(0, '.')
from pathlib import Path
from holon_telegram import Bot, FakeApi, Holon
from tools.tg_claims import run_claims
api = FakeApi(); k = Holon(home='<instance>', api=api)   # the REAL instance
bot = Bot(api, k, Path('/tmp/drive-offset'), surface='conversational')
[print(claim, 'OK' if not f else f) for claim, f in run_claims(bot)]
"
```

- `tools/tg_drive.py` feeds updates through `Bot._handle_text` — the function the poll loop calls
  — and reads what the bot put on the wire. The callback dispatcher, the renderer, the command
  table, the escaping and the send budget all really run. It does **not** fake the socket, and
  says so: faking JSON would prove the fake.
- `tools/tg_claims.py` is the manifest: `buttons`, `binding`, `config`, each a probe. A claim
  with no probe is a hope — delete it or write the probe. It runs in the driver and not in lint,
  because a probe needs a kernel and lint runs on a tree with no instance.
- `stale_units()` in the driver is the deploy check: a unit whose process predates the adapter
  file is running old bytes. Measured 2026-11-25: the dashboard was ten hours stale, and the
  operator's "nothing works" was a process from before every fix that day.

**The rule:** a row may not claim "verified" on a unit test alone for anything a reader touches.
The method is the `verify-surface` skill.

## The commands

`/status` · `/board` · `/approvals` · `/window` · `/authority` · `/digest` · `/agents` ·
`/msg <id> <text>` · `/help`

In a thread, `/as <employee>` moves that thread to another agent (the same job as the
**Switch agent** button), and any sentence reaches the agent the kernel bound to the thread. A
thread with no binding asks who you mean, once, with one inline button per person. `/stop` ends
the thread's session so the next sentence starts clean — it does not interrupt a turn already
running, because the poll loop cannot read updates while one is in flight.

While a turn runs the bot sends a typing indicator (once per 2 s, within Telegram's per-chat
allowance), and the reply names the last tool the agent ran (`🔧 Read …`). A reply too long for
one message arrives numbered `(1/3)`, and an entity cut by the split is closed and reopened so
both pieces render.

The rows: a **decision** (a yes/no owed) gets ✅ Approve and ✖ Reject; a **question** gets
💬 Reply; an **incident** (the AOS needs a fix) gets 🔎 Open. The label carries no id — 27
characters of Crockford-base32 on a phone is a thing to read, not a thing to press — and
the id rides in the callback data, where it cannot be mistyped.

## The two surfaces

| surface | unit | token file (first match wins) | what it does |
|---|---|---|---|
| `dashboard` | `holon-telegram-dashboard.service` | `~/.config/holon/telegram-dashboard.json` | screens and buttons; the digest arrives here. A sentence gets one line pointing at the other bot |
| `conversational` | `holon-telegram-conversational.service` | `~/.config/holon/telegram-conversational.json` | threads; `/agents` opens one, a sentence reaches the agent, `/as <employee>` switches, `/stop` ends the session; typing indicator and a `🔧` tool line while it works |

The surface is **stated on the command line** (`--surface dashboard|conversational`), never
inferred from the token: an unknown value is refused rather than defaulted, because a typo
that started a second `getUpdates` loop on a live token is the worst way to learn about the
one-consumer rule.

**One token per surface, and this is not a preference.** Telegram permits a single `getUpdates`
consumer per token; a second one does not merely fail, it terminates the first. Both units
resolve their own file first and the shared `telegram.json` second, so a copy-paste cannot hand
both the same credential.

State is per surface too — `telegram-<bot-id>-offset`, `-heartbeat` and `-pending` — so the two
pollers cannot advance one cursor or share one armed confirmation.

## Install

```sh
cp adapters/telegram/holon-telegram-{dashboard,conversational}.service ~/.config/systemd/user/
# edit <dist> and <home> in each, then:
systemctl --user enable --now holon-telegram-dashboard holon-telegram-conversational
```

Then **the one thing only you can do**: create a bot with [@BotFather](https://t.me/BotFather)
for each surface, put each token in its own file (0600), and send each bot `/start` once —
*a Telegram bot cannot start a conversation*, so until you do, `getUpdates` returns nothing and
the adapter has no chat to reply in. No code change is needed for that step.

`holon doctor` checks both surfaces: the token, the poller's own pulse, the unit, and whether the
running process predates the code on disk. The conversational rows appear only when
`[conversational] enabled = true` in the instance's `holon.toml`.

Finally, point the kernel's notify at it:

```toml
[notify]
dropped_marker = ""        # a shell command that prints nothing means nothing went out
command = "python3 <dist>/adapters/telegram/holon_telegram.py deliver --message {message} --digest-json {digest_json}"
```

The seeded `dropped_marker` stays the rule, not a new one: a command that exits 0 having
delivered nothing must not advance the kernel's cursor.

## The tests

`tests/test_telegram_surface.py` runs the whole surface against a **fake Bot API** — the
HTTP is never touched, so a passing guard is a statement about what the adapter *would*
send. Six guards: a decision renders before an incident, an incident is never offered a
reply, a button label carries no id, a mutating action takes two presses, a sender who is
not the Chair is refused rather than obeyed, and a question takes a typed answer.