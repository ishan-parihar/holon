# P1 ARCHITECTURE — role/rubric choice and mismatch tagging

**Status:** design. No code changed by this document.
**Date:** 2026-11-20
**Implements:** `REMAINING-GAPS-PLAN-5.md` §P1 items (a) and (c).
**Explicitly not here:** (d) the specialised-résumé trigger, which creates work and waits on the
readiness gate.

---

## 1. The constraint that shapes everything

`score_offer()` returns `Tuple[int, List[str], List[str]]` and `score_row()` returns a **6-tuple**
`(score, reasons, dqs, sink, channel, why)`. Both are unpacked **positionally**:

- `fit.py:1511` — `score, reasons, dqs = score_offer(fields, kind)`
- `deep.py:132, 563, 731` — `s, reasons, dqs, sink, ch, _why = fitmod.score_row(...)`
- `engine.py:1106, 1153` — `score, reasons, dqs, sink, channel, _why = fitmod.score_row(...)`
- ~35 further unpackings across `test_recon_core.py` and `test_recon_policy.py`

So: **neither signature may change.** Not by adding a 4th element, not by returning a dataclass.
Every one of those call sites would need editing, and `test_recon_policy.py:241` actively asserts on
the *source text* `fitmod.score_row(`, so a signature change breaks a guard that is checking the
call shape rather than the behaviour.

This is the whole reason the design below is an **annotation layer beside the scorer**, not a
change inside it.

## 2. Shape

```
                     ┌──────────────────────────┐
   posting fields ──▶│  score_offer / score_row │──▶ (score, reasons, dqs, …)   UNCHANGED
                     └──────────────────────────┘
                                 │
                                 │ the answer is already computed here
                                 ▼
                     ┌──────────────────────────┐
                     │  judgement.py (new fn)   │──▶ Judgement
                     │  annotate(fields, spec)  │    { role, role_source, role_p,
                     └──────────────────────────┘       disqualifiers: [{name, applies, p}],
                                 │                      model, lane, truncated }
                                 ▼
                     ┌──────────────────────────┐
                     │  data/evidence/          │──▶ fit-judgements.jsonl  (append-only)
                     │  fit-judgements.jsonl    │
                     └──────────────────────────┘
```

`core/judgement.py` already exists and already holds the closure-probability question
(`judge_rows`, which "degrades to nothing" and whose cache is 136 rows all dated 2026-11-08). The
new function belongs there rather than in a new module: it is the same concern — a decision-model
opinion about a row — and putting it beside `judge_rows` means one place to look for "what does the
model think about this posting".

## 3. Why the existing precedent is copied rather than reinvented

Two call sites in this codebase already do exactly this correctly:

| precedent | what it establishes |
|---|---|
| `career-pipeline/scripts/inbound_recon.py:237 _decide()` | shells to `decide.py`, passes `--choice` per option, parses JSON, and on a bad answer returns UNCLASSIFIED and **writes nothing** — "never guesses" |
| `opportunity-recon/core/apply.py:choose_resume()` | cascades `ROUTES` in priority order, first clean answer wins, `MIN_PROBABILITY = 0.80` below which the result is `low_confidence` and **must not be used silently**, and records every attempt |

`choose_resume()` is the closer analogue — it is in the same package, it already solves "pick one
label from N", and its evidence ledger is the pattern to follow. The new code should be recognisably
the same shape, so a reader who understands one understands both.

**What must not be copied:** `choose_resume()`'s `ROUTES = ("jev", "clef", "clef-flash")` is stale —
`clef-flash` was removed from the corpus on 2026-11-17. Any new route list must be read from
`decide.py --list-models` at implementation time, not from an older file.

## 4. The decision lane and its calibration

The kernel's `Decider` is not available here — `opportunity-recon` is a department, not the kernel,
and it shells out. So the client is `~/.agents/skills/decision-models/scripts/decide.py`.

But the **calibration lesson from round 17 still binds**: a decision model's probabilities mean what
that lane's own calibration says they mean. Measured 2026-11-20 on an identical excerpt,
`pplx-flash-v13-q4` returned 0.2295 where `d3-nano` returned 0.5777. Both deterministic.

So the architecture records, per row:

- `model` — which lane answered (the existing `apply-decisions.jsonl` omits it on all 59 rows, which
  is why its history cannot be audited by lane; do not repeat that)
- `truncated` — whether the state was cut to fit, and by how much
- `method` — `decision` | `low_confidence` | `fallback` | `refused`, the same vocabulary
  `choose_resume()` uses

And the threshold is a **named constant beside the question, not a number in a caller**. One knob per
question, in one file.

**State budget.** A posting's title + company + description is typically 1–5 KB, which exceeds the
~1,500-character local cap. So:
- primary lane: a cloud lane (60,000-char budget, verified against 11,298-char states)
- fallback: local, **and the row records that it truncated**

A judgement made on the first 1,500 characters of a 5,000-character posting is a judgement on an
excerpt. That has to be visible in the ledger or the score distribution is uninterpretable.

## 5. (a) Role / rubric choice

### The question

`choice` over the `roles` keys already in `capabilities/lead-scan/fit-spec.yaml` (8 of them:
`AI Agent Operator`, `Agent Infrastructure Engineer`, `MCP Engineer`, `Platform Engineer`,
`Founding Engineer`, `Staff Engineer`, `Infrastructure Engineer`, `Distributed Systems Engineer`).

The intent string per option should come from `fit-spec.yaml` where it exists, and from a
`_VARIANT_INTENT`-style table otherwise — `apply.py:_VARIANT_INTENT` is the precedent: it describes
a variant "by what it is FOR, not by its filename", because "a filename is an opaque token".

### Where it hooks

`fit.py:685 parse_role_family(title, spec) -> str` is the deterministic answer, called from
`fit.py:1258` (inside `score_offer`) and `market.py:733`. **Neither is touched.** The judgement is
computed *after* `score_offer` returns, from the same `fields` and `spec` that `score_offer` already
received, so the two answers are directly comparable.

### What makes it worth the call

The value is **not** replacing the token rule. It is measuring it. Today a token miss returns `""`
and the posting is scored against no role rubric at all — silently. With both answers recorded:

| token | model | same? | reading |
|---|---|---|---|
| ✓ | ✓ | yes | corroborated; nothing to do |
| ✓ | ✗ | **no** | the interesting case — one of them is wrong, and the row says which |
| ✗ | ✓ | no | the token rule found nothing the model did — a **recovered** role |
| ✗ | ✗ | no | genuinely ambiguous; leave unroled and say so |

Row 3 is the payoff: roles the regex cannot see are roles the pipeline currently scores blind.
Row 2 is the audit signal: if the model and the tokens disagree often, the token table is stale.

### Non-goals

- Does **not** change the score. The rubric used for scoring stays whatever the deterministic path
  chose. Changing which rubric scores a posting on the strength of a model opinion is a bigger
  decision than this, and it needs labelled evidence first.
- Does **not** write `role_family` back to any record. This is an annotation, not an authority.

## 6. (c) Mismatch tagging

### What exists

`fit.py:1096 _disqualifier_evidence(text, remote_policy)` maps each hard disqualifier to the text
that proves it, and `score_offer` caps the score at 0 and returns the reasons. That is a good
deterministic mechanism. What is missing is **any check that the disqualifier is true**.

A false disqualifier is the expensive direction: it removes a real lead, and nothing downstream ever
sees it, because a 0-scored row looks identical whether it was correctly or incorrectly excluded.

### The question

For each disqualifier that fired, one `noul`:

> Does the posting text show that `<disqualifier name>` — `<the evidence sentence>`?

with the evidence sentence inline, so the model is judging a claim and its proof rather than
re-deriving the disqualifier from scratch.

### What the answer does

**Nothing automatic.** This is the load-bearing decision in the whole design.

A model opinion must not be able to un-disqualify a row. That would invert the safety property the
kernel's own rule states: *a decision may only make the organization more careful on its own.*
Un-disqualifying makes it **less** careful, from an uncalibrated opinion.

So:

| model says | effect |
|---|---|
| disqualifier applies (p ≥ bar) | nothing — row stays excluded |
| disqualifier does **not** apply (p < bar) | row is **flagged for review**, not re-admitted |
| lane refused / unreachable | nothing; `method: "refused"` recorded |

The flag is a work item or a queue entry, reviewed by a human or by a later stage. It is never a
silent promotion.

### The one exception worth considering, and why it is not taken

Geography is a hard filter by campaign mandate ("developed-country employers only, India excluded
outright"). It would be tempting to let the model check a mis-detected country. It is still not
done here: `detect_country()` is deterministic and testable, and a country-detection bug should be
fixed in `detect_country()`, not papered over by a model that is being asked to override a mandate.

## 7. Cost and rate limits

One call per posting for the role question, plus one per *fired* disqualifier for mismatch tagging.
A posting with three disqualifiers costs four calls.

- Most postings fire **zero or one** disqualifier, so the common case is two calls.
- Volume: `queue` shows on the order of tens of rows per run, not thousands.
- Free cloud quota is 50/day per pplx model; the ExperientialLabs lanes share a 1M-token/day pool.

So the realistic ceiling is fine, but the design must degrade rather than stall: on rate-limit, record
`method: "fallback"` and move on. `choose_resume()`'s cascade is the pattern; a 6-second sleep before
the next route is its measured, conservative pause.

## 8. Ledger

`departments/opportunity-recon/data/evidence/fit-judgements.jsonl`, append-only, one row per
judgement:

```json
{"ts": "...", "row_id": "...", "question": "role",
 "method": "decision", "model": "jev-latest",
 "token_role": "MCP Engineer", "model_role": "MCP Engineer", "agree": true,
 "probability": 0.91, "truncated": 0, "attempts": []}
```

```json
{"ts": "...", "row_id": "...", "question": "disqualifier",
 "disqualifier": "Security Clearance", "evidence": "…the posting's own words…",
 "method": "low_confidence", "model": "pplx-flash-v13-q4:latest",
 "probability": 0.42, "truncated": 3120, "attempts": ["jev-latest: http_429"]}
```

Notes on why each field is there:

- `model` — the 59 existing `apply-decisions.jsonl` rows have none, so they cannot be audited by
  lane. Do not repeat that.
- `attempts` — `choose_resume()` records which routes failed and why; that is what makes a
  `low_confidence` row diagnosable rather than mysterious.
- `truncated` — without it a score distribution mixes full-state and excerpt-state judgements.
- `token_role` + `model_role` + `agree` — the disagreement rate is the metric that tells you whether
  this feature is earning its calls.

## 9. Tests that would make this safe

1. **Signature guard.** Assert `score_offer` returns a 3-tuple and `score_row` a 6-tuple, so nobody
   "helpfully" adds a 7th element and breaks 45 call sites.
2. **Never-un-disqualifies.** Given a model answer of "does not apply", the row's score is still 0
   and its `dqs` are unchanged; only a review flag is added. This is the safety property and it
   needs its own test.
3. **Refusal writes nothing usable.** Lane unreachable → `method: "refused"`, no role asserted, no
   disqualifier cleared.
4. **Low-confidence is not a decision.** Below the bar, `agree` is not set and the row is marked.
5. **Disagreement is counted.** Two postings, one agreeing and one not, produce the expected
   `agree` values — the metric has to be computable from the ledger alone.
6. **Calibration is per lane.** A pplx row is never compared against a d3 threshold; assert the bar
   comes from the question's own constant.

## 10. Rollout

1. Shadow mode: compute and record, act on nothing. One week, or ~50 rows.
2. Read the disagreement rate. If token and model agree on >85% of rows, the model is adding little
   and the feature should be reconsidered rather than promoted.
3. Only then consider letting `model_role` influence rubric selection — as a separate decision with
   that evidence behind it.

**Shadow-first is not caution for its own sake.** The token rule is deterministic, cheap, and
currently the only thing scoring postings. Replacing it on an uncalibrated opinion, with no labelled
set, would be the same category of error as the global `pass_p` from round 17: a number that looks
precise and means something different than you think.