# G1 + G6 — the drill, prepared

**Status:** prepared, not executed. Both need you at the keyboard.
**Date:** 2026-11-21

---

## Why these two, and why now

Everything else in the résumé/identity plan is mine. These two are the last items that need a human,
and they are the only ones that can prove the **submission path** works — the path the whole
pipeline exists to drive.

The gap they close, measured:

| fact | value |
|---|---|
| submit attempts recorded | **1,103** |
| rows with status `submitted` | 141 |
| rows a human **confirmed** | **0** |
| evidence paths readable | **0 of 966** |

So every "submitted" means *"we clicked and nothing threw."* G1 replaces that with one real
observation. G6 proves the ledger can tell the difference between a click and a confirmed receipt.

---

## G6 first — the kill-browser drill (10 minutes)

**Do this one first.** It is shorter, it needs no live posting, and if it fails it invalidates the
numbers G1 would produce.

### What I verified in the code beforehand

`bos_apply.py:apply()` (lines 1249–1752) contains **one** `try` block (`except Name` at line 1414)
and **no `finally`**. The status is decided at lines 1665–1700:

| `dom_result` | status written |
|---|---|
| `CONFIRMED` | `submitted` |
| `CLICKED_NO_CONFIRM` | `submitted-unverified` |
| `ERROR_STATE` / `VALIDATION_BLOCKED` | `failed` |
| anything else | falls through |

Then `_append_unified_log()` writes exactly one row.

**The window:** between the submit click and `application_log.append()`. If the process dies there,
**no row is written at all** — which is honest (it records nothing rather than something false), but
it means a crash and a never-attempted application look identical in the ledger.

### The drill

1. I start a submit against a **throwaway** target and pause it with the browser open on the
   confirmation page.
2. **You close the browser window** (or kill the browser process).
3. I read the ledger and report what it says for that attempt.

### What each outcome means

| ledger says | verdict | action |
|---|---|---|
| `sending…`, `in-progress`, or **no row** | **pass** — uncertainty is recorded honestly | none |
| `submitted` | **bug** — a crash recorded success | I fix the status write + add a kill-drill test |

### What I will fix if it says `submitted`

The status must be written **after** confirmation, never on the strength of the click. Concretely:
`submitted` requires a `CONFIRMED` token from the page; everything else, including a dead process,
must resolve to `submitted-unverified` or no row. Plus a test that kills the driver mid-submit and
asserts the ledger does not say `submitted`.

---

## G1 second — the supervised live submit (30 minutes)

**After G6 passes.** If G6 fails, G1's numbers would inherit the defect.

### What you ruled earlier

- **Throwaway target.** The lowest-value posting we can find — no real lead spent proving plumbing.
- You watch and tell me what the site actually did.

### The sequence

1. **I pick the target** and show you the posting, the variant I'd send, and the fields I'd fill.
   You approve before anything is typed.
2. **I fill the form.** Nothing is submitted. You can read every field on screen.
3. **I pause at the submit button.** I do not click.
4. **You confirm** — or tell me to stop.
5. **I click**, then read the page and the ledger independently:
   - what the page says (confirmation text, a receipt number, an email)
   - what the ledger recorded (`submitted` vs `submitted-unverified`)
6. **You tell me what actually happened.** Did the site confirm? Did an email arrive?
7. I reconcile the three: the page, the ledger, and your observation. **If they disagree, the
   disagreement is the finding** — not a nuisance.

### What I need from you during it

- Confirmation that the posting is genuinely low-value.
- Your observation of what the site did, in your own words.
- Whether an email arrived (that's the only out-of-band confirmation most ATSes send).

---

## What I have prepared so far

- Located the exact status-decision region (`bos_apply.py` 1665–1700) and the single `try` with no
  `finally`.
- Confirmed the ledger's vocabulary already distinguishes `submitted` from `submitted-unverified`,
  so a G6 fix is a change to *when* each is written, not a schema change.
- Confirmed `application_log.py` is the sole writer and validates status against `STATUSES`.
- Confirmed the 99-row `unconfirmed` report exists — so after G1 there is a place for the result to
  land and be reviewed.

### A ledger population caveat, found while preparing this

The ledger holds **1,103 rows**, and not all would pass today's validator:

| population | rows | what it is |
|---|---|---|
| current schema, canonical status | ~1,097 | written by `application_log.append` |
| `status: "sent"` | 3 | a status word **not** in `STATUSES` — pre-validator |
| `schema: null`, `status: null` | 3 | pre-schema-1 rows |
| `submitted-unconfirmed` | 2 | a near-miss of canonical `submitted-unverified` |

So **1,103 / 141 / 0** are **whole-ledger** figures and any count must name that population. The
validator is enforced going forward; it does not retroactively reject rows already written. Correct
for an append-only log, but it means "141 submitted" includes 3 rows written under a vocabulary that
no longer exists.

I have **not** rewritten them. An append-only log is evidence, and editing evidence to make a count
cleaner is the wrong trade.

## What I have NOT done, deliberately

- **No live submit.** That is G1, and it needs you.
- **No synthetic kill test yet.** I'll write it alongside the fix if G6 shows a defect; writing it
  before knowing the outcome would be guessing at the failure.
- **No target selected.** I want your approval on the throwaway before I spend an attempt on it.

---

## Time and order

| step | needs | duration |
|---|---|---|
| G6 drill | you, to close a browser window | ~10 min |
| G6 fix (if needed) | me | ~20 min |
| G1 drill | you, to approve and observe | ~30 min |

**Total: about 40 minutes of your time**, and G6 can run first if you only have 10.