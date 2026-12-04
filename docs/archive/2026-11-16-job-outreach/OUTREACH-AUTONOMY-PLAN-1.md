# OUTREACH-AUTONOMY-PLAN-1

**Status:** plan only. Nothing here is executed.
**Date:** 2026-11-20
**Subject:** the job-outreach pipeline's path to fully autonomous operation.
**Supersedes for this subject:** `REMAINING-GAPS-PLAN-6.md` §P5–P7 (its P0–P4 remain valid and are
referenced, not repeated).

---

## Where the system actually stands

| measure | value |
|---|---|
| application attempts logged | **1,103** |
| failed | **704** |
| dry-run | 211 |
| submitted | 141 |
| needs-human | 34 |
| submitted-but-unconfirmed | **99** |
| real sends confirmed end to end | **0** |

Every "submitted" row is unconfirmed. No application has ever been verified against a live site's
real response. **The system has never completed one supervised submit** — which is G1, the gate the
design record calls one of only two that matter.

---

## P1 — The two gates that need the operator

### G1 — one supervised live submit

The only way to learn whether the confirmation probe reads reality rather than the browser's own
optimistic state. Until it runs, 139 "submitted" rows mean "we clicked and nothing threw".

**What it needs:** you, present, for one application. I drive; you watch the real site.

**What it produces:** either the first confirmed submission, or a specific defect in the probe. Both
are progress; neither is available any other way.

### G6 — the rollback drill

Kill the browser mid-submit and confirm the ledger says `sending…` rather than lying. **~10 minutes.**

The point is not that the kill works — it's that the ledger's uncertainty is honest. A ledger that
records `submitted` when the browser died mid-click is worse than one that records nothing, because
everything downstream (the digest, the refusal rate, the follow-up cadence) inherits the lie.

---

## P2 — Gates an agent can close alone

### G2 — `lint_proposal.py` refusal test

The last untested link on L3. `lint_proposal.py` is the guard that refuses an ungrounded outreach
message; it has no mutation-proved test, so nothing proves it actually refuses. Small, self-contained,
and the only gate item with no external dependency.

### G3 — 20 KB items with a reproducible score and rule version

Sample 20 knowledge-base items, re-score each, assert the score and the rule version that produced it
are both recorded. If a score cannot be reproduced from its recorded inputs, the ranking is not
auditable and neither is any decision made from it.

### G4 — 10 queue rows against the live postings

Take 10 rows from the apply queue, fetch each posting, and confirm the row still describes a real,
open role. Stale queue rows are the quiet failure: the pipeline dutifully prepares an application for
a role that closed three weeks ago.

### G5 — 30 consecutive dry-run days, counted

The design record says "not started — the timer has run, but nothing counts the days". **That is the
real gap: not the running, the counting.** A dry-run streak nobody tallies is not evidence.

**Work:** a counter that reads the ledger, computes the longest unbroken streak of dry-run days with
no unexplained state transition, and reports it. Then it accumulates on its own.

---

## P3 — The 704 failures: the evidence is on another machine

**New finding.** The failure rows' evidence paths read:

```
/home/VPS_USER/organism/organism/ventures/career-pipeline/screenshots/ashby_error_*.png
```

That is the **VPS user** (`nerd`) and the **dissolved `ventures/` tree**. So the screenshots proving
what went wrong are on a different host, and the path they were recorded under no longer exists even
there.

**Consequence:** the 704 cannot be diagnosed from this host. Every forensic path needs either the VPS
or a re-run.

**Cause distribution (from the error strings, which did survive):**

| cause | count |
|---|---|
| browser closed / CDP connect | ~99 |
| selector or ATS-shape mismatch (`wait_for_selector`, selectors not found) | ~186 |
| unknown outcome (no confirmation, reCAPTCHA) | 99 |
| resume upload / `set_input_files` DataTransfer | ~58 |
| goto timeout | 25 |
| no error field at all | 53 |

By platform: ashby 350, greenhouse 205, lever 63, wellfound 29.

**Work, in order:**
1. Fix the evidence path so future failures write somewhere durable and local. A screenshot on a
   vanished path is not evidence.
2. Re-run a small sample per platform to regenerate evidence locally.
3. Then attack the top cause per platform. Ashby's 350 is dominated by `DataTransfer is not defined`
   — a browser-context injection bug, not an ATS-shape problem, and therefore one fix across many rows.

---

## P4 — The 99 unconfirmed: a view, not a rewrite

All 99 are Aug–Sep 2026, ashby 50 / greenhouse 39 / lever 10, **all carry a `job_url`**, 43 name a
reCAPTCHA challenge.

The log is append-only by design, so these cannot be corrected in place. `confirm-queue` already
surfaces them with URLs. **What's missing is a decision per row:** for each, either the URL confirms
a submission happened (close it) or it does not (mark abandoned). That is ~99 human decisions, but
each is one page load — and the queue is the only place that uncertainty is visible.

---

## P5 — Status vocabulary drift (new)

The report shows **7 rows carrying statuses outside the known vocabulary:**

| status | count | note |
|---|---|---|
| `(none)` | 3 | empty |
| `sent` | 3 | ad-hoc |
| `submitted-unconfirmed` | 2 | **should be `submitted-unverified`** |
| `failed-autoapply-cdp-timeout` | 1 | ad-hoc |
| `followup_email_sent` | 1 | ad-hoc |

`submitted-unconfirmed` is the dangerous one: it is a near-miss of the canonical
`submitted-unverified`, so any code matching on the canonical value silently misses these two rows.

**Work:** the log stays append-only, so this is a *view* fix — `report` normalises ad-hoc values into
the canonical set and prints an "unrecognised status" line (it already flags them; what's missing is
the mapping and a count of what would be misread). Plus a guard test that no *new* row can be written
with a status outside `STATUSES`.

---

## P6 — Résumé corpus (needs the operator)

Round 14: **0 YES / 7 MAYBE / 4 NO.** 116/116 project bullets are LOC + test counts; zero users,
uptime, revenue, before/after. Three figures still contradict the profile of record.

Your ruling stands: a structured extraction, run with you. ~18 projects × 4 questions, 30–45 minutes.

**This caps everything downstream.** Response rate, apply rate, and the value of every outreach send
are all bounded by whether the résumé earns a stranger's 30 seconds.

---

## P7 — Carried debt that touches outreach

| item | state | why it matters here |
|---|---|---|
| `ventures/` sweep | 88 files | `opportunity-recon` core/tests still point at the dissolved tree; 29 red tests are this one root cause |
| P1 role choice + mismatch tagging | architecture done, not built | decides which résumé a posting gets; currently a token rule no one can audit |
| P4b stale `professional/` tree | characterised | holds **pre-correction figures** (operant `503,009` vs `593,080`); a hazard to anything globbing résumés |
| career-pipeline `STATUS.md` | mtime 2026-10-21 | now that autocommit exists it will keep decaying unless something writes it |
| 47 uncommitted kernel files | open | launcher runs the working tree; the next heartbeat already imports them |
| inbox scanner | `Token file not found` | one browser OAuth; reply-capture stays at 0 until then |
| judge lane | pool reset, ~20 calls/day | adequate; revisit if volume grows |
| bekko idle VRAM | 4.2 GiB | stop the unit before any batch |

---

## Suggested order

1. **G1 + G6** — with you. Nothing else converts "we clicked" into "it submitted".
2. **P3 step 1** — fix the evidence path. Every day it stays broken, more failures become undiagnosable.
3. **P5** — status vocabulary. Two rows are silently unmatchable right now.
4. **G5 counter** — starts accumulating on its own; the sooner it exists the sooner 30 days is real.
5. **G2, G3, G4** — small, independent, no dependencies.
6. **P3 steps 2–3** — the actual failure reduction, per platform, ashby first.
7. **P4** — the 99 rows, one page load each.
8. **P6** — the extraction session.
9. **P7** — carried debt, opportunistically.

---

## What "fully autonomous" requires, stated plainly

Five things, in dependency order:

1. **One confirmed real submission** (G1) — proves the probe reads reality.
2. **Honest failure recording** (G6, P3 step 1) — proves uncertainty is preserved, and that failures
   carry evidence that exists.
3. **A refusal rate that means something** (G3, G5) — reproducible scores, counted dry-run days.
4. **A résumé that earns a reply** (P6) — the input quality ceiling.
5. **A signed chain of command** (G7) — yours, and last.

Autonomy before (1) is not autonomy; it is unattended clicking.