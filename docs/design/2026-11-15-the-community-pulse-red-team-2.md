---
status: executed
date: 2026-11-15
---

# Community pulse red-team, pass 2: the notifier's gog reach and the quotes job

**What this repo does:** the loo-community's pulse — the wake → claim → pipeline → body → gate → ledger loop that reads the Telegram group, judges the opening, drafts the Q'uo reply, sends it through the gated path (or refuses), and records the outcome. **The load assumed:** one department, the pulse every two hours, the notifier every ten minutes, the quotes twice a day, one operator and three probation employees; one machine (the Holon home).

**The evidence:** single-pass, hand-verified against the live Holon home (`~/holon` — an instance, not a git repo) at 2026-11-15 03:16 IST. Every count is read from the live `work.db` (read-only). Not cross-checked by a second reader. This is the *second* pass: the first red-team (`docs/design/2026-11-14-the-community-pulse-red-team.md`, commit `5533523`) found five items; four are fixed (the wake's stage, the notifier's approval, the `.bak`, the pycache) and the fifth (the wake's stage is the only dial) stands. This pass audits the code that shipped since — the notifier's `gog` reach, the quotes' job — and re-measures the tree.

## The map

- **The scripts:** 16 Python/shell files + the one CLI (`cli/loo`) + the one protocol (`cron-jobs/loo-daily-quotes.md`).
- **The schedules:** the pulse's wake (the LoO Checker, the research, `0 */2`), the quotes (the day-start `30 0`, the day-end `30 15`), the notifier (the `*/10`).
- **The ledgers:** the one outcomes ledger (`loo_outcomes.jsonl` — the served/refused/quote/calendar rows), the gate log, the messages, the cache.

## Must fix

### 1. The pulse's read is broken: the venv is gone
- **What this is:** the pulse's first step is the telethon read (`cli/loo recon messages --json`) through `~/holon/venv`.
- **Problem:** `~/holon/venv` **does not exist** (verified), the `cli/loo` shebang is the system `python3`, and the system python has **no telethon** (`ModuleNotFoundError`). The first wake (22:00Z, the 03:30 IST) dispatches the Checker, the body tries to read, and the read fails — the pulse's five steps never start.
- **Fix:** one command: `python3 -m venv ~/holon/venv && ~/holon/venv/bin/pip install telethon pyyaml requests`, and the smoke check's `loo-search-reachable` already invokes the venv's python.
- **If we skip it:** the lane fires and dies at the read; the group is not facilitated and the wake's green heartbeat hides it.

### 2. The notifier's `gog` cannot read its keyring
- **What this is:** the notifier's execute calls `gog calendar events` for the calendar's next 10 minutes.
- **Problem:** the `gog`'s default account resolves (`[REDACTED:email]`) but the **keyring password is unset** — `read token: no TTY available for keyring file backend password prompt; set GOG_KEYRING_PASSWORD` — so every 10-minute firing fails at exit 2 (`missing --account`). The notifier has never posted.
- **Fix:** add `GOG_KEYRING_PASSWORD` to `~/.config/holon/loo.env` (the operator's secret; the loader already reads it). The account itself is already the default.
- **If we skip it:** the notifier fires every ten minutes and fails every ten minutes; the audit row is the only output.

## Should fix

### 3. The quotes' gate call swallows every error (`scripts/loo_quote.py`)
- **What this is:** the quotes' send path is a `try/except Exception` around the gate call, with the error printed and the quote still recorded.
- **Problem:** the gate's verdict never gates the quote — a broken gate (the import error, the policy's absence) prints a line and the quote is recorded as if it were sent. The quote's outcome row says `event: "quote"` whether the gate passed, refused or crashed.
- **Fix:** the `except` writes the refusal to the ledger (`event: "quote"`, `sent: false`, the error) instead of swallowing; the ledger then tells the truth.
- **If we skip it:** the ledger reads "quote recorded" for a quote that was never sent.

### 4. The quotes never call the send (`scripts/loo_quote.py`)
- **What this is:** the quotes' script checks the gate but never calls `loo_send.py`.
- **Problem:** the quote is printed and ledgered, but no send is attempted — even with the gate open, the quote never reaches the group. The "gated send" is a check, not a send.
- **Fix:** pipe the quote through `loo_send.py` (the same gated path the pulse uses), with the refusal as the outcome row.
- **If we skip it:** the quotes lane is a printer, not a facilitation lane.

## Nice to have

### 5. The wake's `template_id` is `None` (the `schedules` row)
- The wake dispatches whatever work stands at its stage; that is the intended shape, but it means the wake's stage is the only dial — the fix for the pulse's read (finding 1) is the only thing that makes the lane run, and no second path tests it.

Verdict: fix 1 first — the pulse's read is broken and the fix is one command. Then 2 — the notifier's keyring is the one secret only you can supply.
Lean: -0 lines (the fixes are additions: the venv, the keyring password, the ledger's honesty); the deletions from the first pass (the `.bak`, the pycache) are already done.
Not checked: the group's message contents (the read was verified when the venv existed, not now); the curiosity lane's gate (the same shape, not run); the live send (the gate refuses by design); the doctor's 9 isolation errors (the kernel's bookkeeping, outside this named target).