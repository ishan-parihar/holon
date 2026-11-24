---
status: proposed
date: 2026-11-24
description: "Why both halves of the Telegram surface do not work effectively: a stale serve over four mechanisms with no live caller, a freshness guard that can only see two of four modules, a 5%-reachable dashboard and a conversational surface whose binding is never created. Ranked must/should/nice, with the smallest fix each."
tags: [audit, plan, telegram, agentic, gaps, ponytail]
---

# The Telegram surface: what does not work, and what would

**Status:** proposed · **Date:** 2026-11-24 · **Method:** measured, read-only, against
the live instance at `$HOLON_HOME`, read-only, at HEAD `aeebcf9` (instance paths and ids live in
the operator's overlay, never here — AGENTS.md).

**Declared relationships.** This record owns the **gap list and its ranking**. It does not
reopen [`2026-11-24-the-agentic-surface-after-the-rulings.md`](2026-11-24-the-agentic-surface-after-the-rulings.md)
(that record owns the four rows and their guards), and it does not restate
[`2026-11-20-telegram-two-surface-audits.md`](2026-11-20-telegram-two-surface-audits.md) (that one
owns the seam findings). Where this record and that one name the same defect, this one carries the
**current measurement** and names the earlier row.

---

## §0 The answer in one line

**The dashboard does not work because the phone is served by a process that started 13.5 hours
before any of the last four rows existed. The conversational half does not work because three of
its four mechanisms have no live caller — they are on disk and absent from the running system.**

Neither is a design failure. Both are the same defect class, and it is the one
`/ponytail-audit` names for your own just-shipped change: *a mechanism whose own tests keep
passing while nothing in the running system calls it.*

---

## §1 Must fix

### 1. The live serve is running 13.5-hour-old code (`adapters/telegram/holon_telegram.py`)

- **What this is:** the phone is served by `holon_telegram.py serve`, pid 824544, started
  **Mon Nov 23 13:26:15**.
- **Problem:** every row of the previous execution landed **Nov 24 02:40–02:57** — T-1's
  `/authority`, T-2's topic key, T-3's binding book, T-4's answer worker. `holon doctor` says so
  in its own words: `ERRO telegram.serve — the dashboard serve is running STALE code: the process
  started before holon_telegram.py and render.py was last modified, so every fix since is live for
  the `deliver` process and NOT for the buttons.`
  Measured against the disk, `/authority` renders
  `Approvals · 390 of 392 can only reach you`. Against the serve that is actually running, it
  answers `I don't know that one. /help lists what I can do.` The heartbeat is fresh (16 s, 0
  errors) because `deliver` is a *separate process* — so the surface looks alive while every tap
  runs old code. **This is the operator's "the conversational side does not work effectively",
  and it has been true since the first row landed.**
- **Fix:** `systemctl --user restart holon-telegram-dashboard.service`, then confirm
  `poller: held` and a heartbeat younger than a minute. One command, operator-run.
- **If we skip it:** nothing in §1.2 or §2 can be observed, because none of it is running.

### 2. Three of the four new mechanisms have no live caller (`adapters/telegram/`)

The caller census — grep every mechanism for its reader:

| mechanism | live callers | what it means |
|---|---|---|
| `threads.conversation_key` | 1 (`poll_once` → `_handle_text`) | working |
| `BindingBook.bind` | **0** — only `_load_bindings`, the persistence loader | a topic is never bound, so `resolve()` always returns `None` |
| `createForumTopic` | **0 occurrences** | no topic can ever exist to bind |
| `TurnLease.acquire` | **0** | two turns in one conversation can still interleave |
| `resolve` / `book.employee_of` | **0** | AD-007's lookup is never consulted, so nothing ever asks who is speaking |
| `_save_bindings` | **0 live** — called only from a test | nothing saves, because nothing binds |

- **What this is:** the previous execution built the key, the binding book, the lease, the
  transport and the persistence, and tested all of them. It did not build the one path that
  **creates** a binding.
- **Problem:** AD-007 says a topic's `emp:<id>` is minted by the kernel at topic creation. No code
  creates a topic, and no code mints a binding. The book loads what it saved and saves what
  nothing wrote. The conversational surface is therefore not "unfinished" — it is **absent**, and
  its tests are green because they call `bind()` directly.
- **Fix:** one live path that does the whole thing — a `/agents` command that lists the 9 HODs and
  29 employees, a tap that calls `createForumTopic` with the chosen agent's name, and the returned
  `message_thread_id` bound to that `emp:<id>`. Then `resolve()` gates the thread, and
  `lease.acquire()` wraps the turn. **Four lines of caller census must flip from 0 to 1.**
- **If we skip it:** AD-007 is a record with no mechanism, and "N parallel threads" stays a
  diagram.

### 3. The freshness guard can only see two of four modules (`holon/integrity/doctor.py:792`)

- **What this is:** the check that catches finding 1 compares the serve's start time against
  **two** hardcoded files: `holon_telegram.py` and `render.py`.
- **Problem:** the adapter now has **four** modules. Edit only `threads.py` or `answers.py` and the
  serve is stale while `doctor` reports **fresh** — the guard for finding 1 is blind to half the
  surface it guards. This is the same shape as the 2026-10-22 record's "a correct, tested
  mechanism with no automatic caller", one layer up.
- **Fix:** derive the file list from the directory (`adapters/telegram/*.py`) instead of naming
  two. One line, and a new module can never escape the check again.
- **If we skip it:** the next stale-serve incident is reported as healthy, which is worse than
  having no check.

### 4. A new module must be 0644, or the live kernel cannot read it (`adapters/telegram/`)

- **What this is:** `answers.py` was created at mode **600** by the write tool.
- **Problem:** `lint` caught it — `ERRO code.readable adapters/telegram/answers.py: mode 600:
  owner-only, and the live kernel runs from this checkout`. A module the kernel cannot read is a
  mechanism that is not there, and the failure would have surfaced as an import error inside the
  serve, not as a permission error.
- **Fix:** done (`chmod 644`), and worth a lint rule that fires on *creation* rather than on the
  next lint run.
- **If we skip it:** already fixed; recorded so the next module does not repeat it.

### 5. AD-007 needs a KERNEL verb before the adapter can bind anything

- **What this is:** forced by the external review, and it is the finding that changes ASK-2's shape.
- **Problem:** my first sketch of the binding path had the **adapter** call
  `book.bind(..., minted_by="kernel")`. That is the adapter *asserting* kernel provenance rather
  than the kernel minting it — and AD-007's falsifier is precisely *"a topic whose `emp:<id>` was
  inferred from a platform-side channel id rather than minted by the kernel"*. A
  `minted_by="kernel"` string written by the adapter is **the falsifier wearing the invariant's
  clothes**.
- **Fix:** a kernel command (`holon topic bind <chat> <thread> <emp>`, actor class declared per law
  8) that resolves the employee against the roster, mints the mapping, and returns it. The adapter
  stores what it is given and never authors the field. Then `/agents` is a thin caller.
- **Why it is a kernel row, not an adapter row:** law 7 (every org term binds to a mechanism) and
  AD-007 both put the binding in the kernel. An adapter-side binding is a **second identity
  store**, which is the 2026-10-22 failure one layer down.
- **If we skip it:** ASK-2 cannot be built honestly, and the choice is genuinely "withdraw", not
  "build".

---

## §2 Should fix

### 6. `/authority` is unreachable from the keyboard (`render.py:_nav_rows`)

- **What this is:** the phone has **13 screens**. The standard nav rows carry **6** screen
  buttons (Status, Inbox, Approvals, Incidents, People, Health); the renderer emits **10** distinct
  `nav:` callbacks once `back`, `refresh` and the approvals toggle are counted.
- **Problem:** the screen that answers "why does the queue not move" — the highest-value screen on
  the surface — is reachable only by typing `/authority`, which requires knowing it exists. Board,
  Window, Messages and Authority are all slash-only. The nav is the phone's table of contents and
  it lists half the book.
- **Fix:** one nav row of the missing four, or a `More` row. The renderer already owns the nav;
  adding a screen to it is a data change, not a code change.
- **If we skip it:** the Chair keeps typing commands to find commands.

### 7. A silent fallback, a no-op alias resolver, and an orphan screen (`render.py`)

**The first draft of this row was wrong about the mechanism, and the external review caught it.
`_screen_status` does not exist.** The corrected finding, verified against the tree:

- **There are two dispatchers.** `Bot._screen_inner` (`holon_telegram.py:1223-1465`) is a
  **16-branch `if name == …` chain**, and `status` IS a branch (line 1421). `render.screen`
  (`render.py:1159`) is a **13-key `_SCREENS` dict with no `status` key**. The live phone uses
  `_screen_inner` for every nav and slash path; each of its branches calls `_render.screen(<a
  literal that exists>)`, so the fallback is **unreachable today** — verified by grepping all 15
  `_render.screen(` call sites, every one of which passes a literal.
- **`_screen_home_name` is named as an alias resolver and resolves no aliases**
  (`render.py:1138`). Every input returns itself: `"status"` → `"status"`, `"board"` → `"board"`.
  Only case and whitespace are normalised. A reader who trusts the name believes `status` maps to
  `home`; it does not — it falls through to `renderer is None`, which substitutes home **silently**.
- **`window` is an orphan screen.** Registered in `_SCREENS`, given a branch in `_screen_inner`,
  and reached from **no live path** — there is no `/window` command (the 9 are `/start /help
  /status /board /approvals /authority /digest /msg /cancel`) and no nav button.

**The problem.** Three separate things, all the same shape: a name that reads as if it resolves
something, resolving nothing. `_screen_home_name` looks like a table and is a `lower()`. The
fallback looks like a default and is a **silent substitution** — the exact "silent-empty shape"
`/ponytail-audit` names, where a wrong or missing name renders a plausible screen instead of an
error. And `window` reads as a screen that exists and cannot be reached.

**The fix.**

1. Make `_screen_home_name` either a real alias table or a plain `lower()` with a name that says
   so. A function named `_…_name` that maps nothing is the defect.
2. Make `render.screen` **refuse** an unregistered name rather than substitute home. The
   `_screen_inner` chain already has that behaviour at its tail ("I don't know a screen called X.
   This is a bug") — the renderer should match it, not contradict it.
3. Delete `window`'s branch and its `_SCREENS` entry, or give it a caller. An orphan screen is
   dead code that reads as a feature.

**Net: −1 orphan screen, −1 misleading name, +1 refusal where a silent substitution is now.**

### 8. `answers._window_text` is dead code (`adapters/telegram/answers.py:181`)

- **What this is:** a function I wrote, then superseded within the same row when the handler
  signature changed to take the whole sentence.
- **Problem:** nothing calls it. `_window` has the body.
- **Fix:** delete it. **−11 lines.**
- **If we skip it:** the next reader edits the dead copy and the behaviour does not change, which
  is the "greps for a helper defined twice, the earlier copy is dead" trap.

### 9. `deliver` has no topic (`adapters/telegram/holon_telegram.py:527`)

- **What this is:** the digest goes to a bare chat id.
- **Problem:** once topics exist, a digest sent to the group lands in the group's **General** topic
  rather than in any conversation, so the one message that must be seen is the one with no home.
  This is the "org-wide digests have no clean home in a per-employee topic model" objection from
  the 2026-11-23 rulings round, still open.
- **Fix:** decide the digest's home — a dedicated `digest` topic, or the Chair's private chat —
  and pass it. One decision, one argument.
- **If we skip it:** the digest works until the supergroup exists, then silently moves to General.

---

## §3 Nice to have

### 10. The stale-serve restart is manual (O-T1)

`doctor` names the unit and the command; nothing runs it. A serve that cannot restart itself is
correct (a loop must not be its own supervisor), but the *escalation* could carry the exact
command rather than prose. One line in the `telegram.serve` message.

### 12. `FakeApi` / `Wire` / `Partial` (the old K-7)

Three test doubles for one transport. `Wire` models real `editMessageText` semantics and is the one
worth keeping; `FakeApi` records and never validates. Consolidating touches ~50 tests in one
commit — its own change, not a rider on this one.

---

## §4 What is explicitly NOT a finding

- **The two-surface question.** Answered: AD-007 + the ruling that the conversational bot is a
  multi-agent chat client and the dashboard is the operational picture. Not reopened.
- **Law 2 / the model placement.** T-4 ships deterministic; the LLM worker is a later layer and
  law 2 governs where it may live. Not reopened.
- **`delegate_task`.** Stays off — sub-agents work outside the work graph (jcode's installer
  disables them for the same reason).

---

## §5 The order, and why

```
1  restart the serve          (operator, one command; without it NOTHING below is observable)
2  the freshness guard        (doctor, 1 line; it is the guard FOR finding 1)
3  the kernel verb            (finding 5; AD-007 cannot be satisfied adapter-side)
4  the binding path           (findings 2+3 together: the callers, and the verb they call)
5  the nav row + the aliases  (findings 6 and 7: the Chair can find what exists)
6  delete the dead code       (finding 8: -11 lines)
```

**Start at 1, and note what the external review changed about it.** The first draft put "the
binding path" at 3 and treated it as adapter work. It is not: AD-007 requires the mapping to be
**minted by the kernel**, so a kernel verb (finding 5) precedes it, and until that verb exists the
honest answer to ASK-2 is **"withdraw"**, not "build". The order above is Hydrogen's, and it is
right: a restart costs one command and is the precondition for *observing* whether anything else
matters, because every measurement in this record was taken from the disk while the Chair has been
reading 14-hour-old bytes.

---

## §6 Verdict

**Not healthy.** Two must-fix defects, both the same shape: work landed on disk and did not reach
the running system. One is operational (a stale serve, one command). One is structural (three
mechanisms with no caller), and it is the reason "N parallel threads" is a diagram rather than a
feature.

**Lean: −11 lines, −1 orphan screen, −1 misleading name.** (Finding 8: −11 lines. Finding 7: the
`window` branch and its `_SCREENS` entry, and `_screen_home_name`'s misleading name.)

**What the external review changed.** Hydrogen's verdicts were R1 SOUND (rank 1), R2 NOT IN
EVIDENCE (rank 2), R4 WRONG QUESTION (rank 3), R3 WRONG QUESTION (rank 4) — the same ranking this
record reached, with two corrections that mattered:

1. **It caught a false sentence in my own synthesis** — that T-4 "reached the running system".
   It did not; the serve predates `answers.py` by 14 h 18 min. **All four rows are on disk and
   none is running.** See the correction in §0.
2. **It forced a new must-fix row** (finding 5): AD-007 requires a **kernel**-minted mapping, so
   the binding cannot be adapter work. That converts ASK-2 from "build it" into "withdraw it until
   a kernel verb exists".

It also named six internally inconsistent sections. Five were real and are corrected in place; one
was its own miscount. The full audit is
[`VERIFICATION.md`](../../research/audits/context-pack-2026-11-24-telegram-agentic-gaps/VERIFICATION.md).

**Not checked:** the phone's actual rendering at 96 characters (needs a device); the supergroup
itself (does not exist yet); whether `createForumTopic` behaves as the Bot API documents (no
topic has ever been created against this token).

---

> ## EXECUTION — 2026-11-24 (all rows, in the plan's order)
>
> Appended, not edited. Every row names its guard. **The census that found the defect was re-run
> on the fixed tree: 8 of 8 mechanisms now have a live caller, where 4 had none.**

### R1 · The stale serve — *restarted, and the guard now sees all four modules*

Restarted `holon-telegram-dashboard.service`. **pid 824544 (Nov 23 13:26) → 1936143 (Nov 24 05:08)**,
then again after R3–R6 as pid 1936143.

**Completion test, Hydrogen's three ways and not my heartbeat:**

| check | before | after |
|---|---|---|
| `ps -o lstart=` vs the four `*.py` mtimes | older by **13 h 28 min – 14 h 18 min** | newer than all four |
| `holon doctor` `telegram.serve` | `ERRO … running STALE code` | **no finding** |
| `/authority` | `I don't know that one.` | `Approvals · 390 of 392 can only reach you` |
| heartbeat | 16 s, 0 errors (written by `deliver`, a *separate process*) | 14 s, 0 errors, same pid — advancing 26 s across two reads |

**My own completion test was worse than useless and I replaced it.** I had written "confirm a
heartbeat younger than a minute". The serve was 14 hours stale *with a fresh heartbeat*, because
`deliver` is a separate process. A heartbeat proves the process is alive; it never says which code
it loaded.

### R2 · The freshness guard — *two hardcoded files became a glob*

`holon/integrity/doctor.py:834` compared the serve's start against `(holon_telegram.py,
render.py)`. The adapter has **four** modules, so a change to `threads.py` or `answers.py` left the
serve stale with the doctor reporting **fresh**.

```python
modules = sorted((root / "adapters" / "telegram").glob("*.py"))
newer = [p.name for p in modules if p.exists() and p.stat().st_mtime > started]
```

**Guarded by a test that drives the case the old list could not:** a new module written after the
serve started, with the two originals untouched (`test_a_change_to_any_adapter_module_makes_the_serve_stale`).
Proved both directions against the live tree: a 6-hour-old serve names all four modules; a current
serve names none.

### R3 · The kernel verb — *AD-007 can now be satisfied*

Hydrogen's objection was that my binding sketch had the **adapter** call
`book.bind(..., minted_by="kernel")` — the adapter asserting provenance it does not have, which is
AD-007's falsifier wearing the invariant's clothes.

**Migration** `holon/migrations/work/0041_topic_bindings.sql` — `topic_bindings (chat_id, topic_id,
employee_id → employees ON DELETE CASCADE, title, minted_by, created_at)`, PK `(chat_id, topic_id)`.
Applied to the live instance; `holon migrate --yes` for the lint home.

**Three verbs**, actor class declared (law 8):

| verb | class | what it refuses |
|---|---|---|
| `topic bind <chat> <topic> <emp>` | **chair** | an empty employee, a ghost, a **retired** one, a non-positive topic id, and a re-bind |
| `topic unbind <chat> <topic>` | chair | nothing — idempotent, returns whether it removed |
| `topic list` | any (`mutates=False`) | — |

**A defect the tests found, and it is the exact class `/ponytail-audit` names:** `fire()` sets
`status='retired'`; it does **not** delete the row. My first cut relied on `ON DELETE CASCADE`, so
a topic bound to someone who left **went on resolving as them**. The fix is in the reader, not the
schema: the binding is kept as the record of what was minted, and the lookup returns `None` for a
retired employee. The "reaper that asks whether the row exists misses every subject the law retires
by status" shape, one layer down.

**Guards:** `tests/test_topics.py` (16) + `AnUnmigratedInstanceReadsEmpty` — because `--mode ro`
skips `migrate`, so a read-only reader of a pre-0041 instance must answer "nothing bound", not
crash with a raw `sqlite3.OperationalError` that reads as a kernel fault.

### R4 · The binding path — *the four census zeros flipped*

| mechanism | before | after |
|---|---|---|
| `conversation_key` | 1 (via `self._key`) | **13** |
| `BindingBook.bind` | 1 — the loader, which reloads what nothing wrote | **1 live** — `_bind_topic` after a kernel bind |
| `book.employee_of` / `resolve` | **0** | **1** — `_handle_text` sets `self.topic_employee` per message |
| `TurnLease.acquire` | **0** | **1** — `_answer_sentence` leases a bound topic's turn |
| `createForumTopic` | **0 occurrences** | **1** — `_new_topic` |
| kernel `topic bind` / `unbind` | — | **1 / 1** |

**What was built:**

- **`/agents`** + an `agents` screen + `nav:agents`. 29 active employees, one button each. Retired
  employees are filtered by the adapter, never offered and then refused.
- **`agent:<employee>` callback** — creates a topic, then binds it, **in that order**. A topic that
  failed to be created is never bound; one that was created but cannot be bound is reported as such
  rather than left to answer as nobody.
- **`agent:release:<topic>`** — the close button, which is `_unbind_topic`'s caller.
- **The lease around an agent turn.** A topic bound to an employee is a turn; a private chat is not
  (there is no agent turn to serialise). A timeout fails **closed**: the reader is told the agent is
  still answering, rather than the two turns interleaving.

**A defect of mine, caught by re-running my own census.** I built `_new_topic`, `_bind_topic` and
`_who_is_speaking`, and **nothing called them** — only the tests did. That is the identical defect
this row exists to fix, reproduced one row later. The `agent:` callback and the `_handle_text` hook
are the callers, and the census is now a **test** (`TheConversationalHalfHasLiveCallers`) rather
than a one-off grep.

### R5 · The silent fallback, the no-op alias, the orphan screen, the nav

| what | before | after |
|---|---|---|
| `render.screen("bogus")` | silently rendered the org summary | **refuses**, naming what was asked for |
| `_screen_home_name` | named as an alias resolver; mapped nothing (`"status"` → `"status"`) | a real two-entry table: `status` → `home`, `digest` → `inbox` |
| `window` screen | registered, branched, **reachable from nowhere** | `/window [hours]` — live: 582 runs, 520 succeeded, 59 failed |
| `agents` screen | did not exist | `/agents` + `nav:agents` |
| the nav | **6 buttons for 13 screens** | **9** — a third row: `Why stuck · Window · Agents` |

**One test changed sides.** `test_an_unknown_screen_renders_home` asserted the silent substitution.
It pinned the defect, not a requirement, and now asserts the refusal — with the argument in its
docstring. Two guards caught the change (the nav-count test and the button-routing test) and both
were correct.

**The nav is three rows and stops there.** Nine buttons is a menu; the operator's complaint was that
the surface had no navigation, not too little. A row-width guard (`≤ 60 chars`) keeps a fourth row
from being added casually.

### R6 · Dead code — *−28 lines*

- `answers._window_text` (13 lines) — my own leftover from a mid-row refactor; `_window` has the body.
- `holon_telegram._save_bindings` (15 lines) — kept through R4 as a named method whose docstring
  said "it does not persist"; nothing called it, so it was deleted rather than kept as an excuse.

### Verification

| gate | result |
|---|---|
| every suite this session touched | **405 tests, green** (skipped=1) |
| `holon lint --strict` | **0 errors**, 235 warnings (one peer's `ref.guard` row, Round 147) |
| `tools/tests_first_gate.py` | ok |
| live render | `/authority`, `/agents`, `/window` all render against `$HOLON_HOME`, read-only |
| the serve | restarted twice, heartbeat advancing, `poller: free`, 0 errors |
| the caller census | **8 of 8 mechanisms live** (was 4 with none) |
| the freshness guard | watches **4** modules (was 2) |

### What is still not done

- **The supergroup does not exist.** `/agents`, `agent:` and `createForumTopic` are built and
  tested, but they have never run against a real forum. The operator must create the supergroup and
  set its `is_forum` flag; until then the binding book is empty and every topic refuses.
- **No model in T-4.** The answer worker is deterministic. The LLM worker is a later layer.
- **Nothing is committed.** Every row above is working-tree only, and peers are committing through
  this tree continuously.
