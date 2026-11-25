---
status: proposed
date: 2026-11-25
description: "Red team of the eight shipped rows: two must-fix (the plain fallback delivers the escaped text, and a retry after a 5xx can double-post), two should-fix, and the order to fix them in."
tags: [red-team, audit, ponytail, telegram, conversational]
---

# Red team: the eight rows, audited against their own code

**Status:** proposed · **Date:** 2026-11-25
**Target:** [`2026-11-25-the-conversational-surface-against-hermes.md`](2026-11-25-the-conversational-surface-against-hermes.md)
and the eight commits it records.
**Load assumed:** one operator, two long-poll processes, one turn per thread at a time.

The audit reads the shipped code, not the commits' claims. Four findings; two are defects the
suite cannot see because both paths are green.

---

## §1 Must fix

### R-1 · The plain fallback delivers the ESCAPED text

`holon_telegram.py` `_send`, the `markdown` fallback branch.

**What this is:** G-7 tries a formatted send and, on a 400, sends the same text as plain.

**Problem:** it sends `chunk` — the CONVERTED text — so the reader gets the escape characters.
MEASURED: `_send(42, "1. a.b — c! (d) **bold**", markdown=True)` against an API that 400s the
formatted send delivers `1\. a\.b — c\! \(d\) *bold*`. The fallback exists to save the reply and
instead mangles it.

**Fix:** keep the original body beside the converted one and send the original in the fallback.
Two lines.

**If we skip it:** every reply that trips the fallback arrives with backslashes in it, which is the
D-2 symptom the conversion was meant to end.

### R-2 · A retry after a 5xx can post the answer twice

`holon_telegram.py` `_answer_locked`, the `not delivered` branch.

**What this is:** G-5 retries once when the failure is not permanent, and "permanent" is 400/403.

**Problem:** a 500 or a timeout is neither, so it is retried — but the request may already have
been delivered. MEASURED SHAPE: Telegram answers 5xx after accepting the message often enough that
hermes keeps `MAY_HAVE_DELIVERED = {LOST, SERVER_ERROR}` and never resends those in another shape
(`telegram_send_errors.py:24`). Our retry is the same shape, so the reader can get the answer twice.

**Fix:** retry only where non-delivery is certain — a 429 whose own retry already failed, or a
connection error raised before the request left. Treat 5xx and a timeout as may-have-delivered:
name it in the journal and stop.

**If we skip it:** a duplicate answer on a live target, which is the worst failure available.

## §2 Should fix

### R-3 · A flood wait parks the whole poller

`holon_telegram.py` `_send`, the 429 arm.

**What this is:** G-6 sleeps `min(retry_after, 30)` and resends.

**Problem:** `_send` runs on the poll loop, so one rate-limited chat stops every other chat's
updates for up to 30 seconds. Hermes skips the call locally and lets the next tick supersede it.

**Fix:** sleep only a small bounded amount (or none) and count the wait on the heartbeat; the
message is already lost to the flood, and the next screen is the one the reader wants.

### R-4 · The README does not know about `/stop`, the indicator or the tool line

`adapters/telegram/README.md` "The commands".

**What this is:** the command table lists the dashboard commands and `/as`.

**Problem:** `/stop` is in the module docstring and nowhere a new operator reads; the surface row
does not mention the typing indicator or `🔧`. The README is the install path's only narrative.

**Fix:** one line in the table and one clause in the surfaces row.

## §3 Checked and clean

- **No duplicate definitions** in the three touched files (per-class AST scan): the only repeats are
  a property/setter pair (`Holon.config`, `Bot.conversational_agents`), which is one mechanism.
- **No decorative parameter:** `_send(markdown)`, `fit(markdown)`, `_TypingKeepAlive(topic)` and
  `_ChatActionBudget.claim(chat)` are all read in their bodies.
- **No written-and-never-read field:** `_last_tool`, `_agent_error`, `_last_send_code`,
  `_last_send_permanent` each have a reader.
- **The indicator cannot cross the cap:** worst measured piece 3,508 of 4,096 bytes.
- **A spent typing budget never eats a reply:** the keep-alive is the only claimant, and the reply
  is sent regardless.

## §4 Order

| # | row | why here |
|---|---|---|
| 1 | R-1 | the fallback is the path that runs when a reply is in trouble |
| 2 | R-2 | a duplicate is worse than a loss |
| 3 | R-3 | one chat must not stop the others |
| 4 | R-4 | one line each, last |

## §5 How each is proved

- R-1: the same fake API, asserting the plain payload equals the ORIGINAL text and has no backslash.
- R-2: a 500 then ok must produce ONE sendMessage; a 429 then ok must produce two.
- R-3: a 429 with `retry_after: 30` must not sleep 30 (measure the call, not the clock).
- R-4: a test that the README names `/stop`.