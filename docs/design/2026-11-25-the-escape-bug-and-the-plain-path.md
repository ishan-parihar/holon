---
status: proposed
date: 2026-11-25
description: "The operator's live screenshot reproduced: a plain send is escaped anyway, so the phone shows `\\.` and `\\_`. Five findings, the smallest first, and the order to fix them in."
tags: [audit, plan, telegram, conversational, escape]
---

# The escape bug on the phone, and what else it exposes

**Status:** shipped · **Date:** 2026-11-25
**Evidence:** the operator's screenshot, reproduced locally before any change:

```
Ops Lead is unavailable right now\.
\_RuntimeError: model not available\_

Nobody is reachable from the phone yet\. The allowlist is \`\[conversational\] agents\`\.
```

**Load assumed:** one operator, two long-poll processes, one turn per thread.

---

## §1 Must fix

### F-1 · A plain send is escaped anyway

`holon_telegram.py` `_send`, the body line `body = _escape_markdown(text) if escape else text`.

**What this is:** `escape` defaults to `True` and `mode` defaults to `"MarkdownV2"`. The
unavailable branch passes `mode=None` and leaves `escape` alone.

**Problem:** the text is escaped for a mode that is then not sent, so every `.` `_` `(` `)` `[`
`]` becomes `\X` and the reader sees the backslashes. MEASURED: `parse_mode: None` with
`Ops Lead is unavailable right now\.` — exactly the screenshot.

**Fix:** the escape exists to serve the mode, so it must not run without one. One line in
`_send`: `body = _escape_markdown(text) if (escape and mode) else text`. Every plain send is
fixed at the seam rather than at each call site.

**If we skip it:** every plain message on the surface is unreadable, and the next plain send
inherits it.

### F-2 · The prose is written for a mode it is not sent under

`_picker()` and the unavailable branch.

**What this is:** the picker's body says `` `[conversational] agents` `` and the unavailable
message wraps the reason in `_..._`.

**Problem:** both are MarkdownV2. Sent plain (F-1's path) the backticks and underscores arrive
as characters. MEASURED in the same payload.

**Fix:** write those two strings as plain prose — no backticks, no underscores. The reason is
already on its own line.

**If we skip it:** F-1 alone leaves `\[conversational\] agents` on the phone.

## §2 Should fix

### F-3 · The reason is a Python class name

`_answer_locked`, `f"{type(e).__name__}: {e}"`.

**What this is:** the journal line is operator-facing prose on the phone.

**Problem:** `RuntimeError: model not available` tells the reader a Python class. Hermes keeps
the detail and phrases the sentence.

**Fix:** send `str(e)` clipped, and keep `type(e).__name__` in the journal line only.

### F-4 · The docstring and the body disagree

`_send`'s docstring says "`mode=None` SENDS PLAIN TEXT". After F-1 that becomes true; until
then the doc is a claim the code does not keep. One line, and it is the same line as F-1.

### F-5 · A dead agent is retried on every sentence, unchanged

`_answer_locked` calls `_agent_turn` each time; the session is cached and the failure repeats.

**Problem:** MEASURED — two consecutive sentences produce the same failure and the thread stays
bound. The reader's only move is the picker, which the message does offer but does not name.

**Fix:** drop the thread's session on a failed turn (`forget_thread`) so a runtime that comes
back is picked up, and say in the message that tapping a name moves the thread. Hermes resets
session state on a failed turn for the same reason.

## §3 Nice to have

### F-6 · The failure is silent until the next sentence

Nothing tells the operator at the moment a turn fails; the journal line is the only trace. A
heartbeat counter (`agent_failures`) would make a dead agent visible to `holon doctor` without
a message.

## §4 Order

| # | row | why here |
|---|---|---|
| 1 | F-1 + F-4 | one line, and it fixes every plain send |
| 2 | F-2 | the strings, measured in the same payload |
| 3 | F-3 | the sentence the reader actually reads |
| 4 | F-5 | the thread stops retrying a dead runtime |
| 5 | F-6 | visible to the doctor, one counter |

## §5 How each is proved

- F-1: the unavailable message sent with `mode=None` must contain no backslash, and a renderer
  screen sent with a mode must still be escaped.
- F-2: the same payload must contain no backtick and no `_`.
- F-3: the phone gets the reason without the class name; the journal keeps both.
- F-5: a failed turn drops the session, and the next sentence creates a new one.
- F-6: the counter is on the heartbeat.

---

## §6 Execution record

| row | commit | ledger | what changed |
|---|---|---|---|
| F-1 + F-4 | `751dd54` | 286 | the escape runs only with a mode — one line at the seam, every plain send fixed |
| F-2 | `751dd54` | 286 | the picker's backticks and the `_..._` reason are plain prose |
| F-3 | `751dd54` | 286 | the phone gets the runtime's sentence; the class name stays in the journal |
| F-5 | `751dd54` | 287 | a failed turn drops the thread's session so a live runtime is picked up |
| F-6 | `751dd54` | 287 | `agent_failures` on the heartbeat |
| F-7 | `a5ee667` | 288 | **F-6's counter had no reader** — `telegram.agent` and `telegram.flood` now warn |
| F-8 | `a5ee667` | 289 | the allowlist's name is one constant, not three literals |

**F-7 is the round's lesson.** F-6 shipped a counter and a ledger row claiming the doctor could see a
dead agent; the doctor read three other keys and not that one. A field whose only statements are the
writer and the clear is a state machine with no reader, and the claim in the row is what made it
invisible for a whole round.

**Verified after the last commit:** 414 adapter tests green, the doctor's own suite green apart from
one pre-existing peer failure (`hr authority` at `doctor.py:1761`, a `ref.guard`-class row from
commit `54279ca`), strict lint **0 errors**, and the live heartbeat read by the new check: 3 failures
and 2 floods produce both warnings, the real zeros produce none.