# Three questions on the autonomy machinery

The previous review round covered the authority hierarchy, the grading floors and the lifecycle
flip; all ten of its findings were verified (5 fixed, 4 refuted, 1 rejected). This round covers the
three clauses it did **not** touch.

## Q1 — The dossier and the twice-run probe (objective clause 2)

Clause 2 says a quality dossier is generated per automation, and its load-bearing parts are what it
**actually wrote** (measured, not declared), plus a **twice-run regression probe**.

Live state: 187 of 192 lifecycle rows carry a dossier, but only **68** have a `probed=1` row.
Nothing is at `production`, so the gate has never been exercised.

- Is the dossier's "load-bearing" content genuinely measured, or does part rest on what the
  automation *says* about itself?
- The probe is a command the automation itself supplies. What stops a probe that always passes, and
  would anything notice?
- 187 dossiers exist but only 68 probes. What does the heartbeat's sweep produce, and does a swept
  (unproved) dossier read any differently from a proved one to someone deciding on autonomy?

## Q2 — The breaker (objective clause 3)

Clause 3 says a **class-aware** backoff/circuit-breaker replaces the class-blind time ladder.
Live state: 57 gate rows, 42 `gated` and 15 `retrying`, across 56 distinct subjects — and **all 57
have an empty `check_id`**. `[breaker] class_checks` is unset in the instance config.

- If every gate lacks a `check_id`, what releases a gate, and who decides? Trace the release path.
- Is the disposition genuinely class-aware, or does one class dominate in practice? The measured
  dispatch outcomes are 6906 `refused` against 755 `dispatched` in 24 hours.
- A gate with no bound check is a gate nothing can clear. Is that true here, and what does the
  42-subject `gated` population cost per day?

## Q3 — Refusals (objective clause 5)

Clause 5 says every refusal is **explained** rather than silent. 6906 refusals were recorded in 24
hours against 755 dispatches.

- Sample the refusal population. Does every refusal name a cause a person can act on, or does a
  large share say the same unactionable thing?
- Is any refusal recorded with no reason at all?
- A refusal count 9× the dispatch count could be a healthy system explaining itself, or a loop
  saying the same thing every two minutes. Which is it here, and how would you tell from the data?

## Rules for your answer

- Cite `file:line` for every claim about code. Label each finding **CONFIRMED** (you read the code
  and the control flow supports it) or **PLAUSIBLE** (it depends on something not in this pack).
- Do not propose machinery the objective does not ask for. The objective's five clauses are the
  scope; "while I was here" additions are out of scope.
- Say what you could not determine. A finding you cannot support is worse than no finding.
- Prefer the smallest change that fixes the cause. If the honest answer is "no defect", say so and
  say what you checked.