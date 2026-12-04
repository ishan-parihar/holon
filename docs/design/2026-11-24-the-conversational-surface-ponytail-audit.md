---
status: executed
date: 2026-11-24
---

# /ponytail-audit — the conversational-surface execution

**Date:** 2026-11-24 · **Scope:** the rows shipped today (C-8 `dept set-head`, C-3 the `hod` actor
class, C-2 the `[conversational]` config block) plus the earlier Telegram work they build on.
**Load assumed:** one Chair on one phone, one long-running serve per bot, plus the heartbeat and
one or two peer agent sessions editing the same working tree.

---

## What this repo does

Holon is a kernel for an organisation that runs on software agents. It holds the work graph, the
employees and departments, and the rules; other programs (Telegram bots, harnesses, Notion) read it
and act through it. Today's rows added a way for a department head to manage their own people, a
place to name who may be talked to, and the beginning of a surface where the Chair can hold a
conversation with an agent instead of only reading dashboards.

---

## Must fix

### 1. A `git reset` by a peer erases uncommitted work — and a peer's `git add -A` writes it into history
   (`holon/execution/org.py`, and every file touched today)

- **What this is:** two agent sessions share one working tree. Today one of them ran `git reset`
  three times and erased about 1,000 lines of another session's uncommitted work.
- **Problem:** nothing in the tree says who owns an uncommitted line. The work was recovered only
  because a peer had run `git add -A` over the shared tree and captured someone else's half-finished
  edits into a commit labelled as its own. That is luck, not a mechanism: a `reset` with a different
  target, or a `clean -fd`, loses the work for good.
- **Fix:** commit or stash each row the moment its gates are green, before starting the next one. One
  commit per row, not one at the end. If a second session is known to be working, prefer a worktree.
- **If we skip it:** the next long investigation loses its work again, and the recovery depends on a
  stranger's `add -A` having run at the right second.

### 2. The `[conversational]` config block has no reader — four keys, zero code
   (`holon/execution/service.py:564`)

- **What this is:** `enabled`, `agents`, `socket` and `max_sessions`, declared and documented in
  `docs/BYLAWS.md` §6. The plan calls `agents` "the load-bearing key" — the allowlist that decides
  who may hold a thread.
- **Problem:** `grep` finds each key only in its own declaration and in prose. The `/agents` screen
  lists **every** active and probation employee (`holon_telegram.py:1456`), so all 29 are offered
  today. The plan's claim — *"an employee added tomorrow is unreachable until someone adds them
  here"* — is **false in the shipped code**. A config block that reads as enforcement and enforces
  nothing is worse than no block, because the next reader will trust it.
- **Fix:** filter `/agents` by `[conversational] agents` when the list is non-empty, and refuse a
  tap on an id that is not in it. When the list is empty, offer nobody — the same shape as
  `[chair] channels` deciding who may run Chair commands. Delete the other three keys until the ACP
  client (C-5) exists to read them.
- **If we skip it:** the surface offers conversations with all 29 employees, and the operator
  believes the allowlist is what stops that.

### 3. A topic bound from a terminal is invisible to the running serve
   (`adapters/telegram/holon_telegram.py:476-478`)

- **What this is:** `_load_bindings` sets `_bindings_loaded = True` on the first call and returns
  early afterwards, so the book is read from the kernel **once per process**.
- **Problem:** `holon topic bind` from a terminal writes the kernel; the serve already loaded its
  book and never looks again. The new binding reaches the phone only after a restart. That is the
  exact failure the freshness guard exists to report for code — a stale read of live state — and it
  has no guard at all.
- **Fix:** refresh on a cadence the serve already has, or re-read when a bind happens in-process
  (which `_bind_topic` already does with `force=True`). The cheapest honest version: drop the
  once-per-process cache and load on each `poll_once`, since a poll is seconds apart and the query
  is one indexed read.
- **If we skip it:** the operator binds an agent, taps the topic, and gets "nobody" until they
  restart the service they were told not to restart.

---

## Should fix

### 4. `minted_by` is decorative, and deleting it is blocked by law 6
   (`holon/execution/org.py:583`, `holon/migrations/work/0041_topic_bindings.sql:27`,
   `adapters/telegram/threads.py:70-77`)

- **What this is:** a column AD-007 names as the way to detect its own falsifier — a topic whose
  `emp:<id>` was inferred from a platform id rather than minted by the kernel. Its docstring says
  "recorded, not decorative".
- **Problem:** three separate facts, and the first two are the finding:
  1. **The kernel's only write hardcodes `'kernel'`** (`org.py:583`), so in the database the column
     is a constant and cannot carry any other value — an inferred binding would be stamped the same
     as a minted one.
  2. **The adapter's field accepts any value** (`threads.bind(minted_by=...)`) but **no production
     caller passes one** — the only caller reads it *back* from the kernel (line 506), defaulting to
     `'kernel'`. So the field's variability is exercised by one test that calls it directly
     (`test_tg_threads.py:108`), which is a test of the parameter, not of a rule.
  3. **The column cannot be removed.** Law 6: an edited applied migration fails lint. Measured:
     deleting the line from `0041` puts 4 errors in `lint --strict`. A new migration (0042) to drop
     a column I created yesterday is more machinery than the column's cost.
- **Fix (corrected from the first draft).** Do **not** write 0042. The honest fix is to make the two
  claims match the mechanism:
  - `threads.py`'s docstring claims the field detects a falsifier. It cannot, because the kernel
    cannot write another value. Reword it to what is true: the field records the *adapter's*
    provenance when the adapter built a binding itself, and the adapter never does.
  - Delete the passing test at `test_tg_threads.py:108-109` — it asserts a parameter can vary when
    nothing varies it. Keep `test_tg_topics`'s assertion that a minted binding carries `kernel`,
    which is the one fact that matters.
- **If we skip it:** a reader believes a column proves provenance it cannot prove, and one test
  asserts a behaviour no caller produces.

### 5. `clear_head` leaves a department nobody can fix from the phone
   (`holon/execution/org.py`, `holon/cli.py`)

- **What this is:** `clear_head` vacates a headship without closing the department, and
  `dept.headless` then reports it as an error.
- **Problem:** the remediation the doctor prints is `holon dept set-head <slug> <emp>` — a
  **chair-only** command. An operator reading the error on the phone cannot run it, and the phone
  has no equivalent, so the only exit is a terminal. The check is correct and the loop it names is
  closed to the surface that reports it.
- **Fix:** either add `dept set-head` to the phone's command set, or word the doctor's message so it
  says who must act.
- **If we skip it:** a headless department is reported to the one reader who cannot fix it.

### 6. The `hod` class has no end-to-end test through the CLI
   (`tests/test_hod.py`)

- **What this is:** 12 tests drive `Org` directly, plus one asserting the registry declares `hod`.
- **Problem:** nothing drives `holon hr hire` as an actual employee principal. The class is admitted
  in `_allowed` and the scope is checked in `Org`, but a mistake in either seam — a command that
  forgets to pass `actor=`, or a gate that reads the class wrong — leaves every test green.
- **Fix:** one test that builds a head's employee key, runs the real CLI path, and asserts both the
  allowed hire and the refused cross-department hire.
- **If we skip it:** the seam between the CLI and `Org` is untested, and that is where the actor
  argument is threaded by hand in three places.

### 7. The regression test that mutates the real ledger can corrupt it
   (`tests/test_integrity.py:820-840`)

- **What this is:** a test writes a deliberately-absent guard name into `docs/REGRESSION.md`, runs
  lint, and restores the file with `addCleanup`.
- **Problem:** today a process killed between the write and the cleanup left the invented name in the
  real ledger, which failed `ref.guard` for every subsequent run and blocked the AD index build.
- **Fix:** mutate a temp copy and point the check at it, rather than editing the tracked file and
  promising to put it back.
- **If we skip it:** any interruption during that one test breaks the tree for everyone.

### 8. `ad.build` crashed on a duplicated guard instead of refusing the row
   (`holon/capabilities/ad.py:220-222`)

- **What this is:** the index inserted a row's guards one by one against a `PRIMARY KEY`.
- **Problem:** one ledger row (Round 140) named two guards twice over — a comma-less copy-paste —
  and the whole index died with an `IntegrityError`, so eight tests failed and every precedent lookup
  was unavailable. It is now deduped silently.
- **Fix:** keep the dedupe, and add one line that reports a row naming the same guard twice, so a
  typo is visible rather than silently repaired.
- **If we skip it:** the next duplicated guard is fixed without anyone learning the row is wrong.

---

## Nice to have

### 9. `in_department` accepts both a string and a Principal
   (`holon/execution/org.py`)

- **What this is:** the scope check reads `getattr(actor, "actor", actor)`.
- **Problem:** one function accepting two types for one concept means every caller can pass either
  and no test pins which is right.
- **Fix:** take the string only, and let a caller that has a Principal pass `principal.actor`.
  Delete the coercion branch.
- **If we skip it:** a future caller passes an object and the check silently does the right thing,
  which hides a type error that will bite elsewhere.

### 10. `_save_bindings` was kept and then deleted; the comment explaining why is now wrong
   (`adapters/telegram/holon_telegram.py`)

- **What this is:** a docstring that justified keeping a method, left behind after the method was
  removed.
- **Problem:** a comment describing code that is not there reads as if it is.
- **Fix:** delete the comment with the method.
- **If we skip it:** a reader looks for `_save_bindings` and does not find it.

---

## Verdict

**Healthy in what it does; three things it claims to do that it does not.** Fix 2 first — the
allowlist is the safety property of the whole surface and it is currently a comment. Then 3, which
is the one that will make the operator think the feature is broken. Then 1, which is about the
process rather than the code and will cost the next session its work.

**Lean: −10 lines, 0 dependencies possible.** (`minted_by` and its assertions, the
once-per-process cache, the coercion branch, the orphan comment.)

**Not checked:** the ACP client (C-5) and everything downstream of it — not written. The Telegram
Bot API paths against a live bot (the phone rendering at 96 characters still needs a device). The
`hod` class against a real non-Chair employee key. Any suite outside the ones named above.