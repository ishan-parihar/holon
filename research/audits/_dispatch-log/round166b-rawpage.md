# RAW PAGE — the scrape as it stood at archive time

## SECTION 1: the DOM extraction (complete — not capped)

Model 11:17 AM
error
You've reached your rate limit. Please try again later.

## SECTION 2: the markdown read (may be truncated by the read tool)

ExplorePlaygroundHistoryBuildNew appMy appsGalleryManageDashboardDocumentation

# Playground

6,028  tokens

 User 11:17 AM

You are reviewing a small slice of a working system. Answer the three questions in ASK.md.

Read every file in this pack before answering. The MEASURED file is live state read from the
running instance earlier today; treat it as evidence about behaviour, not intent.

For every claim about code cite file:line. Label each finding CONFIRMED or PLAUSIBLE.

The interesting answers name a cause, a smallest fix, and — where no fix is warranted — what was
checked and why the code is right. "No defect found, here is what I verified" is a complete and
useful answer. A finding you cannot support from these files is worse than none.

Do not propose mechanisms the five clauses in LAW.md do not ask for. Where a change is warranted,
name the guard test that would prove it and say what you would assert.

End with the smallest upgrade set: the ordered changes, each with the clause it serves.

--- PACK (inline) ---

# CONTEXT PACK — context-pack-2026-11-24-autonomy

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: # SECTION <NAME> or # FILE: <path> (lines a,b). A finding that rests on a figure
must name its anchor and keep the figure's evidence class ([LIVE], [CERT], [IN-SAMPLE],
[PRIOR], [UNCONFIRMED]). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.

# SECTION ASK

# FILE: ASK.md (lines 1,53)

# Three questions on the autonomy machinery

The previous review round covered the authority hierarchy, the grading floors and the lifecycle
flip; all ten of its findings were verified (5 fixed, 4 refuted, 1 rejected). This round covers the
three clauses it did **not** touch.

## Q1 — The dossier and the twice-run probe (objective clause 2)

Clause 2 says a quality dossier is generated per automation, and its load-bearing parts are what it
**actually wrote** (measured, not declared), plus a **twice-run regression probe**.

Live state: 187 of 192 lifecycle rows carry a dossier, but only **68** have a probed=1 row.
Nothing is at production, so the gate has never been exercised.

- Is the dossier's "load-bearing" content genuinely measured, or does part rest on what the
automation says about itself?
- The probe is a command the automation itself supplies. What stops a probe that always passes, and
would anything notice?
- 187 dossiers exist but only 68 probes. What does the heartbeat's sweep produce, and does a swept
(unproved) dossier read any differently from a proved one to someone deciding on autonomy?

## Q2 — The breaker (objective clause 3)

Clause 3 says a **class-aware** backoff/circuit-breaker replaces the class-blind time ladder.
Live state: 57 gate rows, 42 gated and 15 retrying, across 56 distinct subjects — and **all 57
have an empty check_id**. [breaker] class_checks is unset in the instance config.

- If every gate lacks a check_id, what releases a gate, and who decides? Trace the release path.
- Is the disposition genuinely class-aware, or does one class dominate in practice? The measured
dispatch outcomes are 6906 refused against 755 dispatched in 24 hours.
- A gate with no bound check is a gate nothing can clear. Is that true here, and what does the
42-subject gated population cost per day?

## Q3 — Refusals (objective clause 5)

Clause 5 says every refusal is **explained** rather than silent. 6906 refusals were recorded in 24
hours against 755 dispatches.

- Sample the refusal population. Does every refusal name a cause a person can act on, or does a
large share say the same unactionable thing?
- Is any refusal recorded with no reason at all?
- A refusal count 9× the dispatch count could be a healthy system explaining itself, or a loop
saying the same thing every two minutes. Which is it here, and how would you tell from the data?

## Rules for your answer

- Cite file:line for every claim about code. Label each finding **CONFIRMED** (you read the code
and the control flow supports it) or **PLAUSIBLE** (it depends on something not in this pack).
- Do not propose machinery the objective does not ask for. The objective's five clauses are the
scope; "while I was here" additions are out of scope.
- Say what you could not determine. A finding you cannot support is worse than no finding.
- Prefer the smallest change that fixes the cause. If the honest answer is "no defect", say so and
say what you checked.

# SECTION LAW

# FILE: LAW.md (lines 1,50)

# The laws a change he

**NOTE: the markdown read above is TRUNCATED** (it returned 4981 chars, at the read tool's ~5 kB cap). Section 1 is the complete extraction and is the one to re-read.