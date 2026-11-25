---
status: proposed
date: 2026-11-25
description: "The conversational surface measured against the hermes-agent Telegram adapter: three must-fix (a chunker that cuts an entity in half, no typing indicator, no per-chat action budget), six should-fix, three deliberate noes, and the order to fix them in."
tags: [audit, plan, ponytail, telegram, conversational, hermes]
---

# The conversational surface against hermes: what is missing, in what order

**Status:** shipped · **Date:** 2026-11-25
**Sources:** [`2026-11-25-the-two-surfaces-audited.md`](2026-11-25-the-two-surfaces-audited.md) (13 rows shipped),
`agentic-harness/external-repos/hermes-agent` @ `ea405e49a5` (read-only reference, not a dependency).

**Load assumed:** one operator, two long-poll processes, one turn at a time per thread. Not a
multi-tenant deployment, so the bar for a new mechanism is "does it make the one reader's next tap
work", not "does it scale".

**The one-line verdict:** the plumbing is now correct and the *conversation* is still mute — a turn
can take 120 seconds with nothing on the screen, a long line is still cut through the middle of a
code span, and the tool calls the runtime reports are parsed and thrown away.

---

## §1 What hermes does that we do not

Measured in the reference tree, with the file and line each pattern lives at. Nothing here is a
dependency: hermes is `asyncio` + `python-telegram-bot`, and law 1 says this adapter is stdlib.

| capability | hermes | holon today |
|---|---|---|
| typing indicator | `plugins/platforms/telegram/telegram_typing_gate.py:19` — one `sendChatAction` per chat per 2 s, skipped in a flood window or when a send holds the chat's slot, with a per-chat cooldown after a transient failure | **absent** (`grep sendChatAction adapters/ holon/` → 0) |
| per-chat action budget | `telegram_draft_budget.py:19` — `((5.0, 20), (30.0, 40))` calls per peer, claimed *before* the request, shared by drafts and typing | **absent** (no 429/`retry_after` handling either: 0 hits) |
| long-message chunking | `telegram_chunking.py:23` — an entity open at a chunk's end is closed there and reopened at the start of the next, with a 20-char reserve | `render.py:524-531` cuts a long line by characters and carries nothing |
| markdown rendering | `telegram_markdown.py:14` — a full Markdown→MarkdownV2 converter: emphasis pairing, code regions, links, LaTeX macros | `_escape_markdown` escapes everything, or D-2 sends prose plain (so `**bold**` shows literally) |
| tool-call preview | `gateway/stream_consumer.py:56,264` — `_TOOL_PROGRESS` lines shown as an overlay while the turn runs | `acp_client.py:176` parses `tool_call_update` into a `ToolCall`; `Session.turn` keeps only `agent_message_chunk` |
| send-error classes | `telegram_send_errors.py:24` — `MAY_HAVE_DELIVERED = {LOST, SERVER_ERROR}`, so a timeout is never resent in another shape | `_last_send_permanent` (400/403) is the whole classifier; a 5xx or a timeout is a `False` nobody reads |
| agent command list | `acp_adapter/commands.py:74-90` — `_available_commands` published as `available_commands_update` | parsed into `UPDATE_KINDS`, never read |

---

## §2 Must fix

### G-1 · A long line is cut in half through a code span

`adapters/telegram/render.py:524-531` — a line longer than `MAX_MESSAGE_CHARS` is sliced by
character, and `fit()` carries no entity state.

**The case, measured.** `"a"*3498 + "`x`" + "b"*200` produces two chunks; chunk 0 ends with **one**
backtick. Under `parse_mode=MarkdownV2` (every renderer screen and every digest) Telegram answers
400 "can't parse entities: Can't find end of the entity" and the first ~3,500 characters are gone.
The sweep found the break at offsets 3498 and 3499 for both a code span and a `**bold**` pair.

**Fix.** Carry an open entity across the boundary: close it at the end of the piece, reopen it at
the start of the next, and reserve room for the closers (hermes uses 20). ~15 lines in `fit()`.

**If we skip it:** any screen or digest with a long line loses its head, and the reader sees a
message that starts mid-sentence.

### G-2 · Nothing tells the reader the agent is working

`adapters/telegram/holon_telegram.py:1371` — `_agent_turn` blocks for up to 120 s and sends
nothing until it returns.

**The case.** The operator sends a sentence in a thread and the chat is silent for two minutes.
That is the original complaint — *"sending messages does nothing for it"* — and it is still true
for the whole duration of a turn.

**Fix.** A keep-alive while a turn is open: `sendChatAction` with `action="typing"`, refreshed
every 2 s, **fire-and-forget** (never awaited, never allowed to fail the turn), stopped when the
turn ends. Telegram shows the indicator for ~5 s, so 2 s is the smallest interval that does not
flicker.

**If we skip it:** every turn looks like a dead surface until it finishes.

### G-3 · Typing without a budget is a 429

Telegram meters `sendChatAction` per peer: 20 calls in 5 s, 40 in 30 s
(`telegram_draft_budget.py:19`). A 2 s keep-alive is 2.5 calls per 5 s per thread — one thread is
fine, and a chat with several threads is not.

**Fix.** One per-chat deque budget, claimed before the request, shared by every AI action; a call
that would exceed the window is skipped, not queued. ~25 lines. It must land **with** G-2, not
after: a keep-alive with no budget is the defect G-3 describes.

**If we skip it:** adding the indicator turns a silent surface into a rate-limited one.

## §3 Should fix

### G-4 · The tool calls the runtime reports are discarded

`acp_client.py:176` builds a `ToolCall`; `Session.turn` (`:598-601`) keeps only
`agent_message_chunk`. The reader never learns that the agent read a file or ran a command.

**Fix.** Keep the last tool line and put it in the reply as one line (`🔧 Read …`), or send it as a
single interim message. Not a stream: one line per turn is the whole value.

### G-5 · A send that fails after a good turn is silent

`_answer_locked:1400` ignores `_send`'s return and `_record_turn:1436` files the turn anyway. A
403 (blocked), a 400 or a 5xx loses the answer while the kernel records it as delivered.

**Fix.** Read the return; on failure say so in the journal and, where the failure is not permanent,
keep the text for one retry.

### G-6 · No `retry_after`, no backoff

`grep -c 429 adapters/telegram/holon_telegram.py` → 0. A burst (a digest with many buttons, a
long reply in pieces) hits the flood limit and the rest of the burst is lost.

**Fix.** Read `parameters.retry_after` from the 429 and sleep once, bounded; count it on the
heartbeat so a rate-limited surface is visible.

### G-7 · The agent's markdown is never rendered

D-2 sends prose plain, so `**bold**` and `` `code` `` arrive as literal characters. Hermes
converts Markdown to MarkdownV2 (`telegram_markdown.py`); we have no converter.

**Fix.** A minimal converter for the agent's prose — fenced blocks, inline code, bold, italic,
links — with the plain send as the fallback when Telegram refuses. ~40 lines, and it must be
tested against the strings a model actually emits (a lone `*`, an unclosed fence).

### G-8 · No way to stop a turn

`/cancel` clears a pending confirmation; nothing interrupts a running turn. A 120 s turn the
operator has already changed their mind about cannot be stopped.

**Fix.** Decide first: the ACP `session/cancel` notification exists in the protocol but neither
this client nor the reference adapter sends it. The smallest honest version is a `stop:` button
that marks the thread cancelled and drops the session, so the *next* sentence starts clean; a true
mid-turn cancel waits on the runtime supporting it.

## §4 Nice to have, and the deliberate noes

### G-9 · A chunk indicator

Hermes appends `(N/M)` to each piece (`telegram_chunking.py:11`). Ours repeats the nav with no
position. One line in `fit()`.

### G-10 · The agent's command list is parsed and unused

`available_commands_update` arrives (`acp_client.py:47`) and nothing reads it. Either wire it into
`/help` per agent or drop it from `UPDATE_KINDS`.

### G-11 · Deliberate no: draft/rich streaming

Hermes streams into a draft and edits it (`gateway/stream_consumer.py`, `rich_parts.py` with a
32,768-char rich cap). At this load — one operator, one turn at a time — a typing indicator plus
one interim tool line is the same feedback for a fraction of the code. Recorded so a later round
does not re-derive it.

---

## §5 What must not be copied

- **Law 2.** None of this goes under `holon/`; it is adapter code.
- **Law 1.** Stdlib only: `urllib`, `threading`, `json`. No `python-telegram-bot`, no `asyncio`.
- **Law 10.** hermes is Stack B's runtime. It is a reference to read, never a dependency and never
  evidence about our behaviour.
- **The two-surface split.** The typing indicator belongs to the conversational surface only; the
  dashboard's buttons are taps, and a tap does not need a keep-alive.

## §6 Order

Each row is one commit, tests first (law 9), with a ledger row naming its guards.

| # | row | why here |
|---|---|---|
| 1 | G-1 entity carry | data loss on the reader's screen, ~15 lines |
| 2 | G-3 + G-2 the budget and the keep-alive together | the budget must exist before the indicator does |
| 3 | G-5 + G-6 send honesty and `retry_after` | the loss the first two rows would otherwise hide |
| 4 | G-4 the tool line | the cheapest sign the agent is doing something |
| 5 | G-7 the markdown converter | the reply stops looking like a log |
| 6 | G-9 the chunk indicator | one line, rides on G-1 |
| 7 | G-8 stop, or the decision not to | needs the runtime's answer first |
| 8 | G-10 the command list | wire or delete |

## §7 How each row is proved

- G-1: sweep the boundary offsets and require every piece to carry an even number of each entity
  marker, with a real screen and a real digest.
- G-2/G-3: a turn that takes 2 s must produce typing calls at ≤1 per 2 s per chat, and a chat with
  three threads must not exceed 20 calls in 5 s.
- G-5/G-6: a 403 says so; a 429 with `retry_after` sleeps once and then sends.
- G-4: a runtime that emits a `tool_call_update` and then text produces a reply that names the tool.
- G-7: `**x**`, `` `y` ``, a fence and a lone `*` all render, and a malformed reply falls back to
  plain rather than 400.
- G-8: whatever is decided, a test fails if the affordance is absent while a turn is open.

---

## §8 Execution record

All eight rows shipped, each one commit, tests first, with a ledger row naming its guards.

| row | commit | ledger | what changed |
|---|---|---|---|
| G-1 | `123d099` | 273 | `_entity_carry` closes an open entity at a piece's end and reopens it at the next; the last piece closes what it inherited |
| G-3 + G-2 | `1271c91` | 274 | `_ChatActionBudget` (20/5 s, 40/30 s per chat) and `_TypingKeepAlive` (2 s, daemon, never awaited) |
| G-5 + G-6 | `168c795` | 275 | `_send` reads `retry_after` and resends once; `_answer_locked` names a lost answer and retries once when it is not permanent |
| G-4 | `043d5ce` | 277 | the last tool of a turn rides the reply as `🔧 …`, cleared per turn |
| G-7 | `165786a` | 278 | `to_markdown_v2` converts fences, code, links, bold and italic; a 400 falls back to plain |
| G-9 | `651474c` | 279 | a split message is numbered `(N/M)`; worst measured piece 3,508 of 4,096 bytes |
| G-8 | `7575b38` | 280 | `/stop` drops the thread's sessions and says whether it stopped anything |
| G-10 | `d98ba37` | 281 | `available_commands_update` deleted from `UPDATE_KINDS` and the parser |

**Two rows the execution changed shape.** G-7's first converter returned its own input: the italic arm
matched the OUTER two asterisks of `**bold**` and re-emitted the text, which no whole-string assertion
could see because the input and the output were identical. G-4's first guard failed for the wrong reason
(`ToolCall` has no `kind` attribute), and its fixture lost the batch to the pre-prompt drain.

**Deliberately not done:** a true mid-turn interrupt. It needs the poll loop to read updates while a turn
blocks; `/stop` is the honest reset and the help table says so.

**Verified after the last commit:** 413 tests green, `tests-first: ok`, the conversational unit restarted
on the new code (process 09:49:41, code 09:46:30) with a fresh pulse and no errors, and the live picker
still resolving 10 agents.

**Still open, not this plan's:** the dashboard token's long-poll has an external consumer (70 consecutive
409s, begun before any of this work), and `code.dirty` is a peer's 14 uncommitted files.
