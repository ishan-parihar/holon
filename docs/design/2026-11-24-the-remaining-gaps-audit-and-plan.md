---
status: proposed
date: 2026-11-24
description: "Red-team and /ponytail-audit of the conversational-surface execution: three must-fix (a config block with no reader, a once-per-process binding cache, an unprotected working tree), five should-fix, two nice-to-have, plus the four plan rows still unbuilt."
tags: [audit, plan, ponytail, red-team, conversational]
---

# The remaining gaps: audit findings and the rows still unbuilt

**Status:** proposed · **Date:** 2026-11-24
**Sources:** [`2026-11-24-the-conversational-surface-ponytail-audit.md`](2026-11-24-the-conversational-surface-ponytail-audit.md) (10 findings),
[`…-a-client-for-the-runtimes.md`](2026-11-24-the-conversational-surface-a-client-for-the-runtimes.md) (8 rows, C-8/C-2/C-3 shipped).

**The red team's verdict on the execution:** *the shipped rows are correct and tested, and three of
the claims they ship are false.* The `hod` class works when driven directly but has no end-to-end
test; the allowlist that the plan calls "the load-bearing key" is read by no code; and the binding
the kernel mints is invisible to the running phone when it is minted from a terminal. Each is a
mechanism reporting healthy over a state that is not.

---

## §1 Must fix

### A-1 · A config block with no reader

`[conversational]` declares four keys. `/agents` lists every active and probation employee, so all 29
are offered. The plan's sentence — *"an employee added tomorrow is unreachable until someone adds
them here"* — is **false in the shipped code**.

The other three keys (`socket`, `max_sessions`) have no reader because C-5 does not exist. A key
that reads as enforcement and enforces nothing is worse than the key's absence.

### A-2 · A binding minted at a terminal is invisible to the phone

`_bindings_loaded` makes the kernel read **once per process**. `holon topic bind` from a terminal
writes the kernel; the serve never looks again. The new binding reaches the phone only after a
restart — which is the operator being told again not to restart the thing they were told not to
restart.

### A-3 · An uncommitted tree in a shared checkout

`git reset` three times, ~1,000 lines gone, recovered by a peer's `git add -A`. The lesson is
process, not git, but it has the same shape as A-1: a mechanism that reports healthy over state
that is not.

## §2 Should fix

| # | finding | why it matters |
|---|---|---|
| A-4 | `minted_by` is decorative, and deleting it is blocked by law 6 | the docstring claims the field detects a falsifier it cannot detect; one test asserts a behaviour no caller produces |
| A-5 | `dept.headless` prints a chair-only command to a phone reader | the check is correct and the loop it opens is closed to the surface that reports it |
| A-6 | the `hod` class has no end-to-end CLI test | the actor argument is threaded by hand in three places; the seam is the untested part |
| A-7 | the ledger-mutation test edits the tracked file and restores with `addCleanup` | one interruption broke the whole tree, including a peer's suite |
| A-8 | `ad.build` silently repairs a duplicated guard | the dedupe is right; the silent repair hides that the row is wrong |

## §3 Nice to have

| # | finding |
|---|---|
| A-9 | `in_department` accepts both a string and a Principal — two types for one concept |
| A-10 | an orphan comment describing `_save_bindings`, which no longer exists |

---

## §4 The rows still unbuilt

| row | what | size |
|---|---|---|
| **C-5** | the ACP client (`adapters/telegram/acp_client.py`) — the only thing that makes a thread a conversation | ~600 lines |
| C-6 | threads and `/as`, per `(thread, agent)` sessions | needs C-5 |
| C-7 | record every turn as a kernel message | needs C-5 |
| C-1 | the bot split: conversational takes `@ip_holonc_bot`, dashboard moves to `@ip_holon_bot` | two restarts, touches a live service |

**C-5 is the row the whole plan exists for** and the one thing on this list that changes what the
phone can do. Everything else is either a correction to what already shipped or a caller for a
session that does not exist yet.

---

## §5 Order

```
1  A-1   the allowlist reader          (config that reads as enforcement and is not)
2  A-2   refresh the binding book      (once per process -> the cadence the serve already has)
3  A-4   correct the claim, drop the dead test  (the column stays: law 6 blocks deleting it)
4  A-5   name who must act             (the doctor prints a command its reader cannot run)
5  A-6   one end-to-end hr test        (the seam, not the unit)
6  A-7   the ledger test stops editing the tracked file
7  A-8   report a duplicated guard     (silent repair -> visible)
8  A-9/A-10  one type, one comment     (lean)
9  C-5   the ACP client                (the conversation)
10 C-6/C-7, then C-1                   (needs C-5; C-1 last, two restarts)
```

**Start at A-1.** It is the smallest fix and it converts the plan's central safety claim from false
to true.

## §6 Execution

**C-5 is shipped (2026-11-24, commit `0cf1faa`).** `adapters/telegram/acp_client.py`, 265 lines,
17 tests in `tests/test_acp.py`, plus `_agent_turn` wired into `Bot._answer_locked` so a bound
topic answers as its agent rather than as the read-only worker.

What the build decided, measured against the real runtime before a line was written:

| question the plan left open | the answer, from the wire |
|---|---|
| how does the client reach the runtime? | `jcode acp` is a **stdio** subprocess speaking newline-delimited JSON-RPC. `--socket` on that command is a different thing (a tool's own one-off server), so `[conversational] socket` names a command to spawn |
| what does the agent's output look like? | `session/update` **notifications**: `agent_message_chunk`, `tool_call_update`, `available_commands_update` -- not the prompt result |
| how many update kinds? | **three.** `agent_thought_chunk` is not in v1.1.0 (0 hits in the binary); the plan's "text deltas, tool-call starts, results" was a guess |
| which model does a turn run on? | the operator's credential. `session/prompt` on the default model fails with *"No tokens/providers left"* -- so the client refuses rather than inventing an answer |
| where does scope come from? | `POSTURE` over `ROLE_STAGES`: `execute` is the only `act` stage, so `head+planner` observes like any HOD, and empty or unknown roles **observe** |

**The caller, not just the mechanism.** `_agent_turn` sits in `_answer_locked` *before* the
read-only worker. The test asserts the call site rather than the function's behaviour, because a
function works whether or not anything calls it -- the defect class this session kept finding.

**C-6 is shipped (2026-11-24, commit `9173b50`).** `/as <employee>` inside a thread: unbind then
bind (the kernel refuses a re-bind at all, so that order is its rule, not a preference), and drop
the runtime's cached sessions for the thread through a new public `AcpClient.forget_thread`. The
key is `f"{thread}:{employee}"`, so a thread accumulates a session per agent it has spoken to, and
a cached one is the previous agent's context still resolving under a thread that no longer belongs
to them. The release button had the same hole and now drops too. **Two defects fell out of the
tests:** `_load_bindings` was add-only, so an unbind at a terminal or a partial `/as` left the old
employee in the book and `topic_employee` named an agent the kernel had removed -- it now replaces
(three guards, `TheBookIsReplacedNotMerged`); and my first session-drop test stubbed the client and
asserted on what the adapter called, which would have passed whatever I wrote.

**C-7 is shipped (2026-11-24, commit `fe3db74`).** `_record_turn` files the sentence as a `dm`
from the Chair to `emp:<id>` and the answer as a `reply` to that message, so `Work.reply` puts both
in one thread and acks the sentence. **Three defects, all invisible to a stub:** `msg reply` has no
`--kind` (the verb hardcodes `answer`), so the first draft's flag made argparse refuse the whole
call and the protective `except` swallowed it -- the sentence was filed with nothing beside it;
without `--as emp:<id>` the answer is filed `chair -> chair`, which puts the Chair's name on the
agent's words; and the kind is a safety property, because `_pending_messages` re-offers every
unacked `question`/`request` to the Chair on every heartbeat, so a turn filed as either would put
the conversation back in the digest forever (verified: `digest --all` returns 0 rows).

**C-1 is BLOCKED on a decision, and the blocker is not the restart the plan expected.**
Measured 2026-11-24 before touching anything:

| fact | measurement |
|---|---|
| the instance token | `8171621231` = `@ip_holonc_bot`, the **conversational** bot |
| the dashboard unit | reads that same `$HOLON_HOME/telegram.json`, so today the **dashboard** serves the conversational bot -- the operator's original complaint, still live |
| the other token | `8332461139` = `@ip_holon_bot`, configured at `~/.operant/operant.toml:117` for **Stack B**, and `getUpdates` on it returns `ok` (no 409), so nothing polls it |
| the state paths | `OFFSET`, `HEARTBEAT` and the pending file are all `$HOLON_HOME/<name>` with **no per-surface component** |

So the split as written would put two pollers on one offset file and one heartbeat: each would
advance the other's cursor, and `probe` would report one pulse for two processes. That is a
second "a mechanism reporting healthy over state that is not", and it is the same shape as A-1/A-2.

It also crosses law 10: `@ip_holon_bot` is Stack B's configured token, and the dashboard is Stack A.
Two stacks share vocabulary and nothing else, so Stack A's dashboard cannot be moved onto Stack B's
bot without the operator saying which stack owns that bot.

**The decision, and it is the operator's:** does the dashboard move to `@ip_holon_bot` (Stack B's
bot, one restart, and Stack A's surface then depends on Stack B's credential), or does the
conversational surface take `@ip_holonc_bot` and the dashboard keep a token of its own? Either way
the state paths need a per-surface component first, which is a small code change and is not blocked.

### C-1 SHIPPED (2026-11-25)

The operator chose the dashboard onto @ip_holon_bot. Two units, two tokens, two cursors:

| surface | unit | token | state |
|---|---|---|---|
| dashboard | `holon-telegram-dashboard.service` (`--surface dashboard`) | `telegram-dashboard.json` @ip_holon_bot | `telegram-8332461139-*` |
| conversational | `holon-telegram-conversational.service` (`--surface conversational`) | shared `telegram.json` @ip_holonc_bot | `telegram-8171621231-*` |

`_config` reads a per-surface file before the shared one and **below** the environment. The
dashboard no longer answers sentences; an unbound thread opens the picker; a dead agent says so.
Both units sit at **0 errors**.

**The law-10 collision was real, and the operator resolved it.** @ip_holon_bot was held by Stack B's
`aft bridge` (pid 1666368, up since Nov 20), so the dashboard collected HTTP 409 every cycle. The
operator chose to stop Stack B's Telegram polling: `telegram_enabled = false` in
`~/.operant/operant.toml` (backed up first) plus a gateway restart. Verified from outside my own
code -- `ss -tnp` shows only the two Stack A pollers holding Telegram connections.

**Two defects in my own step-6 change, both found by running it:** the per-surface read was first
placed after the env override, so a file beat `TELEGRAM_BOT_TOKEN`; and `_token_from` ran
`reversed()` over a highest-precedence-first list, so `probe` named the shared file as the source
of a surface token. Both are now guarded.

**Nothing is unbuilt.** The one unverified claim remains "the agent answers", blocked in jcode's
ACP adapter (step 5), not in this code.

## §7 A defect the plan did not name: the index, not the tree

**Found while re-opening this record to start C-6 (2026-11-24, commit `efde8a9`, ledger round 182).**

A-3 recorded *"an uncommitted tree in a shared checkout"* as a **process** lesson. It is also a
**code** defect, and the code half was live: `holon_telegram.py` loads three siblings *by path*
(`_load_render`, `_load_threads`, `_load_answers`), so `git` -- not the filesystem -- decides
whether they exist for anyone else. `answers.py` had never been in the index. The live serve ran it
from the working tree, 25 tests in that file passed, `holon lint --strict` reported 0 errors, and
`git archive HEAD | tar -x` produced a tree whose adapter raised `FileNotFoundError` at import --
reproduced in a real `git clone` before the fix. A clone, a CI checkout or a fresh deploy started a
bot that could not boot while every local signal said green.

The lesson generalises past this adapter: **every `spec_from_file_location` is a promise that git
keeps, and a promise tracked nowhere.** The guard is `TheAdapterImportsFromACleanCheckout`
(`tests/test_tg_answers.py`), which archives HEAD and imports the adapter from the archive in a
**subprocess** -- no working tree, no `sys.path` from this checkout. The first draft imported
in-process and left `holon` bound to the temp tree, breaking a pre-existing test in the same file;
the child interpreter is both the honest shape and the fix for that. A guard that damages the suite
it guards is not a guard.


---

**One honest note on C-5:** it is ~600 lines over a protocol I have not yet driven end to end, and
it is the row the whole plan exists for. It is *not* the row to do last because it is unimportant —
it is the row to do last because every row before it is either a correction or a prerequisite, and a
C-5 built on top of a false allowlist inherits the false claim.