---
status: superseded
date: 2026-11-25
superseded_by: "2026-11-26-the-remaining-gaps-after-the-imports"
description: "The remaining gaps after the driver landed: one must-fix that re-opens the operator's own bug one layer down, a stale process that explains the dashboard, and the consolidation the surface has been carrying."
tags: [audit, plan, ponytail, telegram, surface, driver]
---



# What is left, in the three buckets

**Status:** shipped · **Date:** 2026-11-25
**Load assumed:** one operator, two long-poll processes, one turn per thread at a time.
**Method:** `/ponytail-audit` over the surface layer and the seams the last two rows touched. Every
finding below names a line and a case; none is a style preference.

---

## §1 Bottlenecks, fragmentations, integration gaps

### B-1 · The config cache still swallows a failure, so the operator's bug can recur

`holon_telegram.py:419-424` `Holon.json` catches **every** exception and returns `{}` with
`ok = False`. `Holon.config` (`:441-453`) then flattens that empty dict and caches it for the life
of the process.

**The case:** the `holon config show` subprocess is slow once. `json()` returns `{}`, `config`
caches `{}`, and every later read of `[conversational] agents` sees an empty allowlist — the exact
"Ops Lead is unavailable right now" with an empty picker, one layer below the row 290 fix. Row 290
stopped `conversational_agents` caching the empty; the layer beneath still does.

**Fix:** `config` caches only a read that produced sections; a failed read returns `{}` uncached.
Three lines, and it is the same rule row 290 states one level up.

**If we skip it:** the surface can still go silent for a process lifetime, and the guard that
proves the fix drives the property directly rather than the config beneath it.

### B-2 · A deploy does not restart the surface, so the phone runs old bytes

**Measured:** the dashboard unit started `09:50:28`; `holon_telegram.py` was last modified
`19:56:17`. The process is **ten hours stale**, and `holon doctor` says so
(`telegram.serve`) — as an error nobody acts on. The operator's "the dashboard is non-functional"
is at least partly a process running code from before every fix today.

**Fix:** the driver grows a `--check-stale` mode that fails when a unit's start time predates the
adapter file, and the deploy step runs it. No new daemon: the check belongs to the thing that
already knows how to read a heartbeat.

**If we skip it:** every fix ships twice — once to git, once to a restart someone remembers.

### B-3 · An empty answer is reported as a dead agent

`_answer_locked:1580` `if reply:` — an agent that returns `""` takes the unavailable branch,
prints "X is unavailable right now", and increments `agent_failures`. The journal gets no line,
because nothing raised.

**The case, measured:** the live heartbeat read `agent_failures: 1` with zero failure lines in the
journal. A model that answered with nothing was filed as a runtime that is down.

**Fix:** three outcomes — answered, empty, unavailable — with `agent_empty` counted separately.
The reader is told the agent said nothing; the class name stays in the journal.

### B-4 · Nothing identifies the second `getUpdates` consumer

The dashboard token has an external consumer (409s since 08:28). It is either Stack B's bridge or
a peer session; the surface cannot tell, and the doctor only reports the symptom.

**Fix:** `probe` already knows the bot id; add the pid that holds the pulse to the 409 message so
the next reader knows which process to look at. One field.

### B-5 · The driver cannot measure latency, which is half the complaint

`tools/tg_drive.py` drives `_handle_text`, so it never sees the socket. "A lot of latency" is
unmeasured by anything that runs on demand.

**Fix:** the live mode behind a flag (already decided), with the driver timing each send and
reporting p50/p95 per screen.

## §2 Redundancy consolidation

### R-1 · Three builders for one question

`_agents_door` (`:933`), `_picker` (`:964`) and `_switch_rows` (`:984`) each answer "who can I
talk to, and what do I press". `_agents_door` and `_picker` differ only in the empty case;
`_switch_rows` is `_picker` with one extra row.

**Fix:** one builder with the empty case and an optional header. About fifteen lines net deleted.

### R-2 · A heartbeat key nothing reads

`started` is written on every beat and read by nothing (the doctor reads `age_s`, `errors`,
`last_error`, `pid`, `flood_waits`, `agent_failures`).

**Fix:** read it — "up 10 h" in the doctor's poller line is the fact B-2 needs — or drop it. One
or the other; a written key with no reader is the shape row 288 closed.

### R-3 · `_screen` / `_screen_inner`

Checked and **kept**: the wrapper exists to turn `_KernelDown` into an absence screen, and the
inner is the recursive entry. Splitting them is what makes the recursion safe. Not a finding.

## §3 Feature and operational upgrades

### U-1 · The claim manifest, seeded from the driver

The operator's decision: every surface declares its claims and a probe runs at lint time. The
driver already produces the first two entries for free:

| claim | probe | false today? |
|---|---|---|
| `buttons` | `buttons_claim(bot, screen)` over every screen | no |
| `config` | the allowlist read twice with a flaky first call | **yes, until B-1** |
| `binding` | `_who_is_speaking` after a failed first read | no |

### U-2 · `verify-surface`, the skill

The loop the last two rounds ran by hand: claim → probe → driver → ledger. It is the artefact the
operator asked for, and it is what makes the next session inherit the method instead of
re-deriving it.

### U-3 · A green suite is not evidence

Worth stating in the skill rather than the repo: twelve rounds were green over a broken product.
The rule is that a row may not claim "verified" on a unit test alone for anything a reader
touches.

## §4 Order

| # | row | why here |
|---|---|---|
| 1 | B-1 | it re-opens the operator's own bug; three lines |
| 2 | B-3 | the reader is told the wrong reason today |
| 3 | R-1, R-2 | deletions, and they shrink the surface the manifest must cover |
| 4 | B-2 | the deploy check, once the driver exists to carry it |
| 5 | B-4, B-5 | observability, then the live mode |
| 6 | U-1, U-2 | the manifest and the skill, seeded by the driver's own output |

## §5 How each is proved

- B-1: `config` read twice with a flaky first call; the second must see the sections, and a real
  empty must still cache.
- B-2: a unit whose start predates the file fails `--check-stale`; a fresh one passes.
- B-3: a turn returning `""` increments `agent_empty` and says "said nothing", not "unavailable".
- R-1: the three screens render identically through one builder (the existing screen tests).
- R-2: the doctor's line carries the uptime, or the key is gone from `_beat`.
- U-1: `lint` runs the manifest and fails on a claim whose probe fails.

---

## §6 Execution record

| row | commit | ledger | what changed |
|---|---|---|---|
| B-1 | `c0933de` | 292 | `config` caches only a read that produced sections — the root cause one layer below row 290 |
| B-3 | `c0933de` | 293 | three outcomes: answered, empty, unavailable; `agent_empty` counted apart |
| R-2 | `c0933de` | 294 | `started` is read at last (`telegram.uptime` at 6 h) |
| B-4 | `7c47053`-series | 295 | a 409 carries our own pid, so a refused long-poll reads as "another process holds it" |
| U-1 | same | 296 | `tools/tg_claims.py` — buttons / binding / config, a probe each |
| R-1 | `0362cfc` | 297 | `_agent_rows()` composes the picker's rows once |
| U-2 | `0362cfc` | — | the README carries the end-to-end recipe, the manifest, and the rule |

**Two findings withdrawn on execution.**

- **R-1 was smaller than stated.** `_agents_door` is a redirect for the dashboard, not a third
  copy of the picker; only `_picker` and `_switch_rows` shared rows. The merge is one function.
- **B-2's check was right and my first reading of it was wrong.** `stale_units` takes an EPOCH.
  I fed it `ActiveEnterTimestampMonotonic`, which is a duration, and it reported both fresh units
  as ten-hour-old. Corrected with `ActiveEnterTimestamp` through `date -d … +%s`: both units are
  132 s old and neither is stale. The trap is now written into the function's docstring.

**Verified after the last commit:** 408 adapter tests green (the two failures are the
pre-existing live-schema ones, reproduced on a clean tree at `HEAD~1`), `tests-first: ok`,
strict lint 6 errors — all peers' `ref.guard` rows, identical at `HEAD~4` — and the README's own
recipe run against the live instance: `buttons OK`, `binding OK`, `config OK`.

**Deployed:** both units restarted; heartbeats carry `flood_waits`, `agent_failures` and
`agent_empty`, all zero.