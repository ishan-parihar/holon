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

**One honest note on C-5:** it is ~600 lines over a protocol I have not yet driven end to end, and
it is the row the whole plan exists for. It is *not* the row to do last because it is unimportant —
it is the row to do last because every row before it is either a correction or a prerequisite, and a
C-5 built on top of a false allowlist inherits the false claim.