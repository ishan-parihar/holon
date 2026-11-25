---
status: proposed
date: 2026-11-25
description: "Red-team and /ponytail-audit of the two shipped Telegram surfaces: five must-fix (a binding book with no live caller, an agent reply sent unescaped, a refused update redelivered forever, a doctor that watches one surface of two, a heartbeat blind to handler failures), eight should-fix, two nice-to-have, and the order to fix them in."
tags: [audit, plan, ponytail, red-team, telegram, surfaces]
---

# The two surfaces, audited: what is broken, what is redundant, what to do

**Status:** proposed · **Date:** 2026-11-25
**Sources:** [`2026-11-24-the-remaining-gaps-audit-and-plan.md`](2026-11-24-the-remaining-gaps-audit-and-plan.md)
(A-1…A-10, C-1…C-7 shipped), [`2026-11-24-the-conversational-surface-ponytail-audit.md`](2026-11-24-the-conversational-surface-ponytail-audit.md),
[`2026-11-24-red-team-and-ponytail-audit.md`](2026-11-24-red-team-and-ponytail-audit.md).

**Load assumed:** one operator, one instance, two long-poll processes (one per surface) and one
short-lived `deliver` per digest. Not a multi-tenant deployment: the blast radius of every row below
is one person's phone, which is why a silent loss outranks a crash here.

**The verdict in one line:** the split landed and the plumbing is right, and **the conversational
surface cannot answer a single sentence that was bound outside its own process** — the refresh that
A-2 was closed with has no caller that does not pass `force=True`, and the one line that would make
it run raises `AttributeError`.

**Why the previous round's closure did not hold.** A-2 was "a binding minted at a terminal is
invisible to the phone". The fix added a TTL window and a refresh. The refresh is called from
exactly three places, all `force=True`, and every test calls it that way too, so the default path —
the one the docstring describes — is executed by nothing. This is the ponytail rule about
re-running the caller census over your own shipped work: the mechanism is on disk, tested, and
absent from the running system.

---

## §1 Must fix

### D-1 · The binding book is never refreshed, and the refresh raises when called

`adapters/telegram/holon_telegram.py:533` sets `_BINDING_TTL = 60.0` as a **local** of `__init__`;
`:584` reads `self._BINDING_TTL`. The attribute does not exist, so the documented refresh raises
`AttributeError` on every call that does not pass `force=True`.

It is worse than a typo: `_who_is_speaking` (`:707-720`) — the only reader, called on every inbound
message at `:1161` — **does not call the refresh at all**. The three call sites that exist
(`:628`, `:636`, `:676`) all pass `force=True`, and so does every test
(`tests/test_telegram_surface.py:1918…2961`). Python short-circuits `not force`, so the suite never
executes the line that is broken.

**The case, measured twice.**
1. A topic the kernel bound, read through the live path: `bot._who_is_speaking(42, 7)` → `None`.
   The same read after `_load_bindings(force=True)` → `emp_ABC`.
2. `_load_bindings()` as a read path would call it → `AttributeError: 'Bot' object has no attribute
   '_BINDING_TTL'`.

**What the operator sees.** Every thread reads as unbound until the adapter itself binds it. A
binding minted at a terminal, or one that survived a restart, produces the picker instead of the
agent. `/as` then refuses to move the thread: `current` is `None`, so the unbind is skipped and
`topic bind` answers *"topic 7 is already bound to emp_A; unbind it first"* — driven and captured.

**Fix.** Make the window a class attribute (`_BINDING_TTL = 60.0` beside `_bindings_at`), call
`self._load_bindings()` from `_who_is_speaking` before the lookup, and add the test that the default
path takes: bind in the kernel, read through `_who_is_speaking` with no `force`, require the
employee. One more guard: `/as` on a kernel-bound thread must move it (the unbind must be visible).

**If we skip it:** the surface works only for threads it bound itself, in the process that bound
them, and `/as` is a command that fails on exactly the threads a terminal prepared.

### D-2 · An agent's reply is sent unescaped under MarkdownV2

`_answer_locked:1286` sends the model's reply with `escape=False`, and `:1308` does the same for the
read-only worker's answer. `_send` then sets `parse_mode: MarkdownV2` unconditionally (`:960`), and
`render.fit()` does not escape — it only splits.

Telegram requires `_ * [ ] ( ) ~ ` > # + - = | { } . !` to be escaped in that mode. A period alone
is enough. Measured on the path: `"I checked \`holon task list\` — 3 items are ready.\n\n*Ship it*
_today_ [link](https://x.y)"` reaches the wire byte-for-byte with `parse_mode: MarkdownV2`.

**The case.** The first real answer that contains a full stop, an underscore or a backtick is
rejected with 400 "can't parse entities". `_send` returns `False`, `_answer_locked` ignores the
return, and `_record_turn` files the turn anyway — so the phone shows **nothing** while the kernel
records an answer that was delivered.

This is the same measured failure the digest had (round 143, byte offset 609, 202 rows), in the one
path that was added after the fix.

**Fix.** One word — `escape=True` on both prose sends — or, better for a model's voice, add a
`parse_mode=None` branch to `_send` and send agent prose as plain text. Either way the guard is the
same: drive `_send` with a reply containing `.` and `_` and require the payload the API is handed to
be escaped (or mode-less).

**If we skip it:** the first conversation that says anything at all is lost, and the record says it
happened.

### D-3 · A refused update is never consumed, so it is redelivered forever

`poll_once` advances the offset **after** the update is handled (`:1143`). Two branches `continue`
before that: the kernel outage at `:1132` and the non-Chair sender at `:1135`.

Telegram re-delivers any update whose id is at or above the offset, so the same message comes back
on the next cycle and the bot answers it again — every ~25 seconds, indefinitely.

**Measured.** A stranger's `/status` driven through three `poll_once` calls: 2 sends each time, and
the offset file was never created. A kernel outage does the same thing to the Chair's own messages.

**Fix.** Advance the offset in both refusal branches (`self._offset(u["update_id"] + 1)`), with the
reason stated in the message. The update *was* handled — it was refused — and the at-least-once
rule the loop is built on only asks that a *crash* replay.

**If we skip it:** one message from a non-Chair turns the bot into a 25-second spam loop, and a
kernel outage does it to the operator's own chat.

### D-4 · The doctor watches one surface of two

`holon/integrity/doctor.py:787` runs `holon_telegram.py probe --json` with **no `--surface`**, so it
probes the dashboard. `:862` checks `holon-telegram-dashboard.service` and `:885` reads that unit's
`MainPID`. Nothing in the tree names `holon-telegram-conversational.service`
(`grep -rn conversational holon/integrity/` → 0 hits).

**The case.** The conversational poller dies or wedges. The dashboard is fine, the digest arrives,
every button works, and the only surface that answers sentences is dead. Doctor reports green — the
exact asymmetry the check was written to end, one surface later.

**Fix.** Probe both surfaces (the adapter already takes `--surface`), check both units, and make the
conversational rows conditional on `[conversational] enabled` so an instance that does not run it
does not get a permanent error. The stale-code check at `:884` must measure both pids.

**If we skip it:** half the product has no health check, and the half without one is the half the
operator talks to.

### D-5 · The heartbeat cannot see a handler failure

`_beat()` runs at `:1107`, **before** the update loop, and `errors` counts only `getUpdates`
failures. `serve` catches everything else, writes one line to stderr and sleeps 5 s (`:2125-2127`).

**Measured.** A `_handle_text` that raises on every update, three polls: heartbeat
`{'errors': 0, 'last_error': ''}`, age 0.1 s, offset never advanced. The process looks perfectly
alive while answering nobody — which is what D-1 would have looked like had the refresh been
reachable.

**Fix.** Beat once per failed update with the exception text (in `serve`'s handler, or around the
per-update body), so `errors` means "this process is failing messages" and not only "the socket is
down". Doctor's existing `elif beat.get("errors")` arm then fires with the cause.

**If we skip it:** the one signal built to catch a wedged poller is blind to the most likely way
one becomes wedged.

---

## §2 Should fix

### D-6 · Every reply in a thread lands in the main chat

A census of all 37 `_send`/`_edit` call sites: 20 carry no `topic=`. Five of them are on the
inbound path of a thread — `_command:1426` (every slash command), the answer prompt `:1615`, and
`_second_tap:1644/1647/1653` (the typed answer and its cancellations). `_edit` sites are fine: they
address a message id.

In a forum supergroup a `sendMessage` without `message_thread_id` goes to General. The surface's
whole premise is that it lives in a thread.

**Fix.** Pass `topic=topic` at those five sites. One guard: `/status` inside a thread must name the
thread in the payload.

### D-7 · The dashboard offers agent threads it then refuses to talk in

`/agents` (`:1395`) and the `Agents` nav button (`render.py:172`, on every screen) render
`agent:<emp>` buttons on **both** surfaces. A tap creates and binds a topic (`:1475-1511`); the
next sentence in it reaches `_answer_sentence`, which on the dashboard answers *"This is the control
surface"* (`:1208-1212`).

**The race behind it, latent today.** The kernel keys a binding on `(chat_id, topic_id)`, not on a
surface. If both bots are members of the same group, both pollers receive every message in every
thread, so an agent-bound thread gets the agent's answer **and** the dashboard's refusal. `holon
topic list` is empty right now, so this has not fired — it is one tap away.

**Fix.** The dashboard must not offer what it cannot serve: gate `/agents` and the `agent:` callback
on `surface == "conversational"`, and answer the dashboard's tap with the conversational bot's name.
Then the binding is the only router, and a bound topic is answered once.

### D-8 · A permission request is parsed and never answered

`parse_update:192-204` builds a `Permission` with the option the scope would take, and
`_auto_option` computes it. `Session.turn:518-525` collects only `agent_message_chunk`, so the
request is dropped: the runtime waits, the turn runs to its 120 s timeout, and the reader is told
the agent is unavailable.

The scope (`scope_for`) is derived from the roles and is correct; it is simply never applied at the
only seam the runtime offers. Either answer the request with `allowed` or delete the path — a
computed answer nobody sends is the same lie as a documented key nobody reads.

### D-9 · `max_sessions` is documented and enforced nowhere

`docs/BYLAWS.md:197` promises "the ceiling on live sessions… Idle sessions evict oldest-first; a
live one never does". `holon/execution/service.py:564` defaults it. `AcpClient._sessions`
(`acp_client.py:331`) is an unbounded dict with no cap and no eviction, and nothing reads the key.

**Fix.** Either implement the cap in `AcpClient.session` (evict the oldest idle session, never a
live one) or delete the key from BYLAWS and the default. The first is ~10 lines; the second is one
row.

### D-10 · The shipped unit and the README still describe one surface

`adapters/telegram/holon-telegram.service` has no `--surface`, so a fresh install runs the dashboard
default against the **shared** `telegram.json` — the collision the split exists to prevent. The
README's install section says `systemctl enable --now holon-telegram` and its command table has no
`/as`, no picker and no second bot.

**Fix.** Ship two units (or one templated unit) with the surface stated, and update the README's
install, command table and token-resolution section to match `_config`'s real order.

### D-11 · The reason an agent is unavailable is swallowed

`Session.turn` catches `AcpError` and `pass`es (`:514-517`); `_agent_turn` returns `None`;
`_answer_locked` says "Rook is unavailable right now". The cause — today, a model the plan does not
carry — exists in the error string and is discarded. The subprocess's stderr is `DEVNULL` too.

**Fix.** Keep the partial text, and put the reason in the operator's message (short) and the journal
(full). A refusal that cannot say why is the shape this ledger keeps closing.

### D-12 · One malformed line kills the JSON-RPC reader

`_JsonRpc._read` calls `_line`, which raises `AcpTransportError` on a line that does not parse
(`:259-265`). Nothing catches it in the reader thread, so the thread dies; every later request waits
its full timeout and fails. A single stray stdout line — a log, a warning from a newer build — wedges
the surface until the unit restarts.

**Fix.** Catch `AcpTransportError` in `_read`, record it, and set the pending events so the waiting
request fails with the reason instead of timing out.

---

## §3 Nice to have

### D-13 · `DEFAULT_COMMAND` is dead

`acp_client.py:54` names `("jcode", "acp")`; `command()` (`:342-353`) refuses instead of falling
back. No reader. Delete the constant and its comment.

### D-14 · Three small duplications

- `_raw_runtime` (`:355-363`) is a second source for the command that nothing sets — only a test
  does. One source: the constructor's `command`.
- `scope_for:92-93` tests `"execute" in stages` twice; the `any(...)` below subsumes it.
- `_edit`'s `topic` parameter (`:969-1002`) has no caller, and the `message_thread_id` it would add
  is not a field `editMessageText` accepts.

---

## §4 Checked and NOT a defect

Recorded so a later round does not re-derive them:

- **Per-surface state.** `state_paths` derives `telegram-<bot-id>-offset/-heartbeat/-pending` from
  the token, so the two units cannot advance one cursor or share one arming. Verified by probe: two
  pids, two heartbeats, both fresh.
- **Token precedence.** `_config` reads the per-surface file below the environment and above the
  shared file, and `_token_from` walks the same list in the same order. Verified by probe:
  dashboard → `telegram-dashboard.json`, conversational → `telegram.json`.
- **The 409 collision is gone.** `ss -tnp` shows exactly two python3 pollers on Telegram, each with
  its own socket; 0 × 409 in the journal.
- **The offset advances after handling**, so a crash replays rather than loses. That is correct and
  is the reason D-3's fix is three lines rather than a reordering.
- **`_edit` has no default keyboard** and every caller states one. The `editMessageText` keyboard
  removal is closed.
- **The item screen no longer crops** (`render.py:739-750`): the list row is capped, the item the
  reader opened is not.
- **`answers.py` refuses a tool whose schema does not declare `"mutates": false`**, and every call
  goes through `mcp.call`'s read-only door. Two independent gates, both closed.
- **`deliver` counts failures and distinguishes a permanent 403 from a retryable 5xx**, so a blocked
  chat cannot hold the notify cursor forever.
- **Law 10.** Nothing in this plan reaches into Stack B; the jcode daemon's model routing is B's
  problem and is recorded as the one unverified claim ("the agent answers"), not as a row here.

---

## §5 Order

Each row is one commit, tests first (law 9), with a ledger row in `docs/REGRESSION.md` for every
defect and the guard named in the same commit (`ref.guard`). Lint before every commit. Never
`git add -A`: peers commit through this tree continuously.

| # | row | why here | blast radius |
|---|---|---|---|
| 1 | D-1 | the surface cannot answer a bound thread | 1 line + 1 call + 2 guards |
| 2 | D-2 | the first real answer is lost | 2 call sites + 1 guard |
| 3 | D-3 | a stranger can loop the bot | 3 lines + 1 guard |
| 4 | D-5 | the health signal is blind | 1 beat + 1 guard |
| 5 | D-4 | half the product has no doctor check | doctor + 2 guards |
| 6 | D-6 | replies land in the wrong chat | 5 call sites + 1 guard |
| 7 | D-7 | the dashboard's dead end, and the two-bot race | 2 gates + 1 guard |
| 8 | D-11 | a refusal that says nothing | 1 message + 1 guard |
| 9 | D-12 | one bad line wedges the runtime | 1 except + 1 guard |
| 10 | D-8 | the scope is not enforced | decide: wire or delete |
| 11 | D-9 | a documented bound with no reader | decide: implement or delete |
| 12 | D-10 | a fresh install repeats the collision | docs + unit |
| 13 | D-13, D-14 | dead code | delete only |

Rows 1-4 are the ones that make the surface work; 5-9 are the ones that keep it working; 10-12 are
decisions; 13 is cleanup.

**All 13 rows are shipped**, plus one the execution found. Each row is one commit, tests first,
with a ledger row naming its guards.

| row | commit | ledger | what changed |
|---|---|---|---|
| D-1 | `0438ae0` | 254 | the binding book refreshes on the read path; `_BINDING_TTL` is a class attribute |
| D-2 | `20bb04c` | 255 | `_send` takes a mode; agent prose goes plain, screens keep MarkdownV2 |
| D-3 | `99846b9` | 256 | a refused update is consumed, so it is not answered forever |
| D-5 | `50a955f` | 257 | a handler failure beats the cause and re-raises (the batch stops, the update replays) |
| D-4 | `54279ca` | 258 | the doctor probes and checks both surfaces, gated on `[conversational] enabled` |
| D-15 | `b7b7611` | 259 | a fresh pulse answers the probe without touching the wire |
| D-6 | `6b72294` | 260 | the five thread-path sends carry `topic` |
| D-7 | `8c6123b` | 261 | `/agents` and `agent:` are gated on the surface; `Holon.config` exists |
| D-11 | `b698647` | 262 | the reason an agent is unavailable reaches the phone and the journal |
| D-12 | `c4cd21c` | 263 | one malformed line no longer kills the JSON-RPC reader |
| D-8 | `b10f43a` | 264 | the derived scope answers the runtime's permission request |
| D-9 | `4995b5a` | 265 | `max_sessions` is enforced (idle evicts, busy never) |
| D-10 | `6931a93` | 266 | two shipped units, a README that describes two surfaces |
| D-13/14 | `ecb7d1a` | 267 | four dead names deleted, with guards that keep them gone |

**The row that mattered most was the one nobody wrote.** D-7's fix needed `self.k.config`, and the
adapter's `Holon` had no such attribute — so the live allowlist was EMPTY (10 people are configured)
and the runtime socket was `()`, both swallowed by `except Exception`. The conversational surface
could not have answered anyone. A-1 was "a config block with no reader"; this was a reader with no
source, one layer in.

**Two rows were found by the execution rather than the audit**: D-15 (the doctor's probe terminating
the serve it checks — a health check manufacturing the warning it reports) and the `Holon.config`
half of D-7.

**Verified after the last commit**: 380 tests green (telegram + topics), `tests-first: ok`, strict
lint 0 errors of my own, both units `active` with fresh pulses and their own bots
(`@ip_holon_bot` / `@ip_holonc_bot`), and the live picker resolving 10 agents with department
labels.

**One live finding that is not this plan's**: the dashboard token's long-poll is being consumed by
something outside this tree — 409s began at 08:28:01 on the pre-restart pid, the conversational
surface has none, and `ss` shows only the two local serves. A third, short-lived socket appears
every ~7 s. That is Stack B's bridge or a peer session holding `@ip_holon_bot`; it is a
one-consumer-per-token violation to resolve with the operator, not a code change here.

Row 1 is Three lessons carried forward: a stub that accepts any
argv cannot show a refusal; a test that seeds a cache the production path replaces tests a row the
next refresh deletes; and the only guard that matters here is one that fails when the refresh is
removed from the read path.

## §6 How each row is proved

- D-1: bind in a stub kernel, read through `_who_is_speaking` with no `force`, require the employee;
  and `/as` over a kernel-bound thread must move it.
- D-2: `_send` a reply containing `.` and `_`, require the payload to be escaped or mode-less.
- D-3: three `poll_once` calls with a non-Chair update, require one send and an advanced offset.
- D-4: a doctor run against a home whose conversational unit is inactive, require a finding that
  names it.
- D-5: a raising handler, require `errors > 0` and the exception in `last_error`.
- D-6: `/status` in a thread, require `message_thread_id` in the payload.
- D-7: an `agent:` tap on the dashboard, require a refusal that names the other bot and no topic.
- D-8/D-9: whichever way the decision goes, a test that fails if the key is documented and unread
  (or if the request is dropped).
- D-11: a runtime that raises, require the reason in the message.
- D-12: a bad line then a good request, require the request to fail with the reason, not a timeout.

## §7 What this does not cover

The jcode daemon's model routing (the live `session/prompt` runs a model the plan does not carry) is
Stack B's, and "the agent answers" stays unverified until it is fixed. Every row above is
independent of it: D-1 is what decides *which* agent answers, and it is broken before the runtime is
ever reached.