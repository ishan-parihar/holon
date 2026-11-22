# VERIFICATION — what survived the round, and what the round actually was

## What this round was

A context-pack round opened to audit the job-outreach architecture from the
Hydrogen venue (`aistudio.google.com`, `gemini-4-hydrogen` at `xhigh`).

**It collided with a concurrent session.** A second `context_pack.py send` was
already in flight on the same round directory (pid 3959591, started 05:14), and a
second session had written its own pack sections there at 05:12–05:13.

- `pack.spec` was written by me at 05:13:49.
- `REVIEWER-PROMPT.md` was **overwritten by the other session at 05:13:55**.
- The message that reached the venue therefore carried **their prompt**, not mine.
- Three near-identical 21.8 KB messages reached the venue (pages 198, 201, 202).

The captured `RESPONSE.md` (18,821 chars, from page 202) answers **their** questions
— five architectural questions, eight lenses, a READING CONTRACT — and says so in
its first line: "Kernel-level architecture claimed in the prompt: Not in evidence."

**So this reply is not a review of my pack and is not adopted as one.** It is
recorded here because several of its findings are about career-pipeline and cite
sections that both sessions packed, and those are checkable against the system
regardless of which prompt was sent.

## Verified against the system

| # | finding | verdict | evidence |
|---|---|---|---|
| 1 | `kb.py` takes no lock while five other scripts use `~/.local/state/holon-kb.lock` | **VERIFIED** | `grep -c 'flock' kb/kb.py` → 0 |
| 7 | the ledger's report buckets do not reconcile to the file | **VERIFIED** | 1,103 rows; buckets sum to 1,090; **13 unaccounted** — `submitted-unverified` 1, `posting-closed` 1, `partial-fill` 1, `null` 3, `sent` 3, `followup_email_sent` 1, `failed-autoapply-cdp-timeout` 1, `submitted-unconfirmed` 2 |
| 3 | the digest presents reply counts with no check that the inbox scanner succeeded | **VERIFIED** | 0 inbox-status checks in `daily_apply_digest.py`; no inbox state marker in `~/.local/state/` |
| 2 | `build_queue(limit=20)` hides ready rows behind blocked ones | **VERIFIED** | already stated in the pack: 13 ready, 2 shown at default limit |

Finding 1 is the most serious: `kb.py` is the nominal single writer of the item
store and it does not take the lock the other five writers take. A whole-file
rewrite racing `holon-liveness` (06:32) or `holon-feed-bridge` (06:45) can silently
lose a status, liveness or outcome update.

Finding 7 is a smaller but real defect in my own `report`: it prints only four
statuses, so 13 rows vanish from the arithmetic.

## Not adopted

The reviewer's kernel-level answers (arbiter, two drives, fifteen feedback loops,
the seven specified items) are all "not in evidence", correctly: the pack covered
one department. Its outside-source section (circuit breakers, isolated
pre-promotion validation) is a reasonable reading of findings 3 and 6 but is not a
measurement.

## What to do next

1. Give `kb.py` the shared lock around its read-modify-write, or move its writes
   through a caller that holds it. This is the one finding that can lose data.
2. Make `application_log.py report` emit an `other` bucket so it reconciles to
   `wc -l`.
3. Make the digest render reply counts as unavailable when no fresh inbox-scanner
   success marker exists.
4. Re-open the round **once, in one session**, with one prompt and one pack, and
   the round directory cleared of the other session's files.
