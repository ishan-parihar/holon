# OUTLINE-PLAN-15 — stop building, start sending

**Status:** plan only. Supersedes the remaining rows of PLAN-14 as the critical path.
**Date:** 2026-11-23

---

## Part 1 — the measurement, because it settles the argument

You said I spent two weeks working **on** the system rather than **through** it. I measured
it rather than agreeing politely.

| what | measured |
|---|---|
| last **earned** submission with a URL | **2026-10-14, ElevenLabs** |
| days since | **40** |
| earned submissions in the last two weeks | **0** |
| ledger rows in the last two weeks | 13 (all dry-run, needs-human or repair) |
| **live, half-finished applications sitting in the ledger right now** | **14** |
| dead board URLs among the reviewable rows | 8 of 22 |

So the honest summary: **in 40 days this system produced zero applications, while holding
fourteen live ones it had already found, scored and half-filled.**

That is not a tooling problem. The tooling got *good* over those two weeks — currency-aware
scoring, lane-aware classification, a profile the classifier actually reads, a ledger that
can no longer claim a submit it cannot evidence. All of it is real and all of it is
downstream of the fact that nothing was sent.

**The two weeks were not wasted, but they were mis-ordered.** I kept finding defects, and
defects are infinite. At some point — around the time the ledger started refusing to write
an unearned `submitted` — the system became good enough to use, and I kept going instead of
using it.

---

## Part 2 — the reframe that decides the rest

The evidence says the apply layer **fills but cannot click submit**. Measured across 36
`needs-human` rows:

| why it stopped | rows |
|---|---|
| `CLICKED_NO_XHR` — the synthetic click never fired an XHR | 15 |
| `AX_CLICK_FAILED` — the ref was stale after a re-render | 5 |
| captcha | 2 |
| other | 14 |

**Over half of the stalls are not employer-side.** They are ref staleness and click
reliability. No amount of further code closes that honestly, because the Ashby renderer
re-wedges its own AX tree after an upload and the submit click needs a trusted event.

**So the architecture should be: the system sources, scores and drafts; you click submit.**

That is not a defeat. It is what the failure distribution already says. And it makes the
system's real strength — it found fourteen live roles worth applying to — the thing that
matters, instead of the thing I kept polishing.

The automation stays useful for **sourcing, scoring, résumé selection and drafting** — all of
which it now does correctly and all of which are the slow parts. Submitting is two minutes of
your time per role, and a captcha is not something I should ever be solving anyway.

---

## Part 3 — the seven days

### Day 1 (today) — the fourteen

They are already found, already scored, already half-filled. `field_sheet.py` prints one
sheet per role with the answers in field order, the comp anchor for the right lane, and the
reason it stalled.

```sh
python3 departments/career-pipeline/scripts/field_sheet.py --list
python3 departments/career-pipeline/scripts/field_sheet.py --row <item_id>
```

**Target: 14 applications today.** These are the warmest leads the system will ever have —
it did the hard part already. Eight of the twenty-two are dead; fourteen are live as of this
morning.

The live ones include Clera (AI Engineer, mid-level), TRM Labs (Agent Engineer, US remote),
Savvy (Senior Agent Harness Engineer), Socru (Software Engineer II, Agentic AI), LiveKit
(Senior Product Engineer), Mercor (Member of Technical Staff), Edra (Forward Deployed AI
Engineer, London), Tsenta (Founding Engineer), Crogl (AI Engineer), Netomi, Provectus and
Level AI.

### Day 2 — a fresh Noida batch

Cutshort serves **50 postings per page**, server-rendered, with **282 rupee-CTC strings** in
the exact form the new parser reads: `Noida · 8-12 years · ₹9.6L - ₹14.4L / yr`.

Two to three pages gives 60+ NCR roles with title, company, location, YOE band and CTC.
Score them, pick the ones above ₹80k/month, apply to the top 20.

### Day 3 — LinkedIn and the international boards

The recon sweep runs against Ashby, Lever, Greenhouse, Wellfound and YC. LinkedIn's guest
endpoint works but rate-limits (429), so it is a slow trickle rather than a batch.

**Target: 10 more applications.**

### Day 4 — follow-ups

Every application from days 1-3 gets one follow-up. This is the highest-conversion activity
available and it costs nothing to automate: the ledger knows what is 3 days old and has no
reply.

### Days 5-7 — second wave, and the first honest conversion read

By day 7 there should be ~50 applications out. That is enough to know the real response
rate, which is the number that should drive everything after — not another audit.

---

## Part 4 — the code that is actually on the critical path

Only three items, and only because they make days 1-4 faster or truer:

| item | why it is on the path | cost |
|---|---|---|
| **B19** — recompute the real receipt count | I currently report both 37 and 54 non-receipts. Pick one from the single ledger. | 20 min |
| **B2** — `--strict` on `resume-figure-truth` | A skip currently reads as a pass. If I am about to trust the résumé gates 50 times, a green has to mean something. | 30 min |
| **B1** — approve `portfolio-measure` | The engine has not run since 2026-11-16 and the gate compares the corpus against that baseline. | one word from you |

Everything else in PLAN-14's B24-B36 is **hygiene**. It is real, it is worth doing, and it
should wait until you have an offer in hand. Specifically deferred:

- two density reporters with incompatible schemas
- duplicate venv re-exec and duplicate gate callers
- `populate_resumes.py:399`'s `RESUME_GATE="off"` bypass
- the decoy `smoke.yaml`
- the three invisible résumé variants
- `exemption_for` documentation
- evidence reachability (0 of 966 paths)
- the legacy ledger rows

None of those produce an application. All of them make the system easier to reason about.
You do not need easier to reason about. You need a job.

---

## Part 5 — what is genuinely left to "operationalize"

You asked what else is left. Here is the honest list, split by whether it needs you.

### Needs you (unavoidable)

| # | what | why only you | cost |
|---|---|---|---|
| 1 | **The autonomy mode** — `[autonomy] mode = "supervised"` is the untouched default, and it is why every new scheduled operation waits for a named approver | an agent widening its own authority is what that policy forbids | 1 line, permanent |
| 2 | **B16 — 60 labelled Noida postings** | only you can say which roles are worth your time; without labels the Noida relevance bar is asserted, not fitted | ~30 min |
| 3 | **G1 — the first supervised live submit** | the outbound gate is closed and the click may need a human | ~30 min |
| 4 | **B35 — interpreter boundary** | renderer as sole entry point, or the linter self-sufficient | 1 choice |

### Needs me, and I will do it this week

| # | what |
|---|---|
| 5 | B19 — one true receipt count from one ledger |
| 6 | B2 — `--strict` so a skip cannot read as a pass |
| 7 | A **sourcing sweep** that runs daily and leaves a scored queue in the ledger, ready for you |
| 8 | A **follow-up sweep** that surfaces applications 3+ days old with no reply |

### Does not need doing before you have an offer

The whole of PLAN-14 Part B group 6 (B24-B30), and B31-B36.

---

## Part 6 — what I will measure instead of counting code

From today, the weekly number is **applications sent**, not tests passing.

| week | applications out | replies | interviews |
|---|---|---|---|
| baseline (to 2026-11-23) | 0 in 40 days | — | — |
| week 1 target | 50 | — | — |
| week 2 target | 80 cumulative | first reads | — |

If a week passes with the test count up and the application count flat, that is a failed
week regardless of what shipped.

---

## Part 7 — the one-line version

**The system is good enough. Fourteen live applications are sitting in the ledger, and the
last thing it sent was 40 days ago. Today the work is clicking submit, not writing code.**