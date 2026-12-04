# REMAINING-GAPS-PLAN-5

**Status:** plan only. Nothing here is executed.
**Date:** 2026-11-20
**Scope:** the job-outreach pipeline and the Holon kernel seams it depends on.
**Predecessors:** `REMAINING-PLAN-2/3/4.md`, `AUDIT-INTEGRATION.md` rounds 1-17,
`FAILURE-POPULATION.md`, `PRODUCTION-READINESS-GATE.md`.

---

## Why this plan exists

Rounds 6-17 fixed a long chain of defects: the résumé render deadlock, the dead
`identity-core` path in the résumé chooser, the classifier lane that had 453 events and zero
successes, the per-lane calibration bug, and a fallback that could never have worked. Those are
closed.

What remains is not more of the same. It is one **live correctness defect** that invalidates
several Chair rulings, a set of **absent decision-model features**, and a body of **cleanup that
has accumulated because each round touched a new file**.

Ordered by what breaks production first.

---

## P0 — The compensation rulings never reached the pipeline

**This is the most serious item in the plan and it is not a cleanup.**

There are three `candidate-profile.yaml` files, and they disagree:

| path | md5 | state |
|---|---|---|
| `capabilities/identity/candidate-profile.yaml` | `edb36903` | **current** — carries every Chair ruling |
| `capabilities/identity/sub-systems/professional/data/candidate-profile.yaml` | `d0142fe7` | **stale** |
| `capabilities/identity/professional/data/candidate-profile.yaml` | `d0142fe7` | **stale** (identical to the above) |

The stale copy the pipeline resolves says:

```yaml
salary_min_usd: 130000                      # should be 140000
first_offer_acceptance_floor_usd: 60000     # should be 100000
equity_required: true                       # should be false — the Chair's Q6 ruling
```

So **three separate rulings are inert**: the $140k anchor, the $100k floor, and "equity is
optional, not mandatory".

It is worse than a stale copy. `departments/opportunity-recon/core/fit.py:_load_candidate_profile`
resolves the path declared in `fit-spec.yaml`:

```
organism/foundations/identity-core/sub-systems/professional/data/candidate-profile.yaml
```

**That path does not exist.** The function's docstring is explicit about the consequence: it
returns `{}` and "degrades to the previous behaviour instead of raising". So the scorer is not
reading the stale copy either — it is reading **defaults**, and nothing reports that a declared
source of truth silently failed to resolve.

The same file's `measured_market_ask` points into
`<operator-home>/organism/organism/foundations/...`, which is also missing.

**Work:**

1. Decide the single authority. Recommendation: `capabilities/identity/candidate-profile.yaml`,
   because it is the one that carries the rulings and it is not inside a `data/` directory that
   another tool may regenerate.
2. Repoint every consumer at it. `fit.py`, `apply.py`'s `_professional_data()`, and both
   `fit-spec.yaml` files.
3. **Make a missing profile loud.** `_load_candidate_profile` returning `{}` on a *declared* path
   is the defect that hid this for weeks. A declared source of truth that does not resolve must
   raise, or at minimum emit an event naming the path it tried.
4. Delete or symlink the two stale copies. Two identical stale files is how this survived.
5. Guard test: assert the resolved profile's `first_offer_acceptance_floor_usd` and
   `equity_required` match the Chair's rulings, so a future re-sync cannot silently revert them.

**Acceptance:** a real scoring call reads `140000` / `100000` / `equity_required: false` from the
resolved profile, and a test fails if the declared path stops resolving.

---

## P1 — The decision-model features that were never built

Three of the Chair's four original questions have **no decision-model path at all**. Round 14
established this by grep; it has not changed.

### (a) Role / rubric choice — ABSENT

`fit.py` is 1,524 lines of deterministic scoring with **zero** decision-model calls.
`parse_role_family()` (`fit.py:668`) matches distinctive tokens against `fit-spec.yaml`'s `roles`
list. The kernel's `classify()` decides a *lane*, `route_dept()` decides a *department* — neither
decides "which rubric fits this posting".

**Work:** add a `choice` question over the `fit-spec.yaml` role list, with the token match as the
fallback and its disagreement recorded. The token rule is not wrong; it is unaccountable.

### (c) Mismatch tagging — ABSENT as a decision

`fit.py:1199` caps the score at 0 for hard disqualifiers and `_disqualifier_evidence` maps each to
its proving text. That is deterministic and defensible. What is missing is a recorded *reason* as
a decision, and any judgement beyond the disqualifier list.

**Work:** when a row is disqualified, ask a `noul` whether the disqualifier genuinely applies, and
record the answer beside it. A false disqualifier silently removes a real lead — that is the
expensive direction.

### (d) Specialised-résumé trigger — ABSENT entirely

No code anywhere asks "does this posting need a résumé that does not exist?". `choose_resume()`
picks among the 11 PDFs on disk; `resume_variant.py` writes coverage notes from the same corpus.
New résumés are produced by hand via `populate_resumes.py`.

**Work:** after `choose_resume()` returns below `MIN_PROBABILITY` (0.80), ask a `noul` whether the
gap is a *coverage* gap (this corpus has nothing relevant) or a *ranking* gap (it has something,
weakly). Only the first should create work. Without the distinction, every ambiguous title
generates a résumé request.

**Sequencing note:** (a) and (c) are small — one call each at a point where the answer is already
computed. (d) is a new work-producing path and should follow the readiness gate, not precede it.

---

## P2 — The judge lane is the refusal rate's weakest link

**This is the direct threat to the Chair's stated definition of done** ("autonomous with a
measured refusal rate").

Current state, measured 2026-11-20:

| path | state budget | judge states it can read whole |
|---|---|---|
| `jev-latest` (primary) | 60,000 chars | **203 of 203** |
| `pplx-flash-v13-q4` (fallback) | 1,500 chars | 40 of 203 |

When the primary's daily pool is spent, the fallback carries the judge and **truncates 163 of 203
states**. A pass rate computed from the first 1,500 characters of an 11,298-character result
measures the excerpt, not the work — and it will look precise while being wrong.

Per-lane calibration is now correct (`Decider.pass_bar`, `answered_by`, `pass_p_by_model`), so the
numbers are at least on the right scale. That does not fix the excerpt problem.

**Options, with the constraint that decides each:**

1. **Raise the ExperientialLabs quota.** The only option that needs no compromise. Cost is a
   decision for the Chair.
2. **Route long states to `bekko-400m`** (16,000 chars, 100% coverage). Rejected as a *judge*
   lane: ROC-AUC 0.4336 on this host's labelled turns is chance. A judge that does not rank is
   worse than one that abstains. It is fine as a `score` lane, where its measured edge is real.
3. **Summarise before judging.** Adds a model call and loses the evidence the rubric checks.
4. **Accept excerpt-based judging** and label the refusal rate accordingly.

**Work:** decide between (1) and (4), and make the choice visible in the metric — a refusal rate
must carry the median fraction of the state that was read, or it is not interpretable.

---

## P3 — Tests: red, unattributed, or missing

### 3a. `opportunity-recon`: 29 pre-existing failures

`test_recon_core.py` 15, `test_apply_stage.py` 6, `test_recon_policy.py` 2. Round 12 baselined
this properly: 32 failed / 399 passed before the change, 29 / 402 after — so the change repaired
three and broke none. They are still red.

**Work:** one verdict each. A red suite that nobody reads is how a real regression gets merged.

### 3b. Kernel suite: 5 failures, unattributed

The full `python3 -m unittest discover -s tests -t .` **does not complete in 20 minutes on this
host** (exit 124, twice). A partial run shows 5 failures whose names were never captured.

The judge-touching suites all pass individually: `test_core` 87, `test_aos_resilience` 58,
`test_bridge_m1` 6, `test_decision_fallback` + `test_decider_state_cap` 22.

**Work:** run the suite to completion once (longer timeout, or `pytest -x` to stop at the first
failure) and name the five. Do not guess at them.

### 3c. Missing guards

- **`lint_proposal.py` refusal test** — L3 on the readiness gate is the only untested link.
- **`refresh_resume_figures.sh` green path** — extend `test_shipped_loc_matches_engine.py` so the
  script reaches green with no hand step.

---

## P4 — Redundancy consolidation

### 4a. Three `candidate-profile.yaml` → one

Covered in P0. Two of the three are byte-identical stale copies; that is the redundancy that hid
the defect.

### 4b. Two `professional/` trees

`capabilities/identity/professional/` and
`capabilities/identity/sub-systems/professional/` both exist, each with
`scripts/contact_block.py`, `scripts/lint_corpus_agreement.py`,
`scripts/verify_correction_doc.py`, and `docs/2026-10-2{7,8}-HIRING-AGENT-*.md`.

This is the same class of defect as the résumé chooser's dead path: a capability that moved and
left a copy behind. **Work:** establish which is live, then archive or symlink the other. Do not
delete before proving which one the tests import.

### 4c. The stray `stat` file

`capabilities/identity/resumes/stat` — 22 bytes, two epoch timestamps, mode `0711`. It sits in the
directory every résumé tool globs. `available_resumes()` filters to `*.pdf` so it is harmless
today; the next tool that globs `*` will treat it as a résumé.

**Work:** delete it. Verify the resolved absolute path first.

### 4d. 22 files carrying host paths (law 11)

Mostly `docs/design/2026-11-16-job-outreach/`. Law 11 is real and this is unrecoverable via git in
the instance. **Work:** needs an owner and a scrub pass, or an explicit decision to accept it.

---

## P5 — Résumé corpus: the 0-YES screen

Round 14's employer-POV review: **0 YES / 7 MAYBE / 4 NO**.

The cause is singular and structural:

- Lines 1, 3, 4, 5 are byte-identical in 11/11 — a reader who opens two knows they are a template
- **116 of 116 project bullets resolve to LOC + test counts.** Zero before/after metrics anywhere
- 4 URLs per file, all on line 4, all profile-level. **18 projects, zero deep links**
- Scale and seniority: mentor 0, team 0, budget 0, revenue 0, uptime 0, p99 0, incident 0, RFC 0

Plus specific defects a screener catches mechanically:

- `AI_TRAINING_ENGINEER.md:24` — a **truncated sentence** in the top third
- `MCP_PROTOCOL_ENGINEER.md:43` — an **unterminated parenthesis**
- `RAG_BACKEND_ENGINEER` — claims `Kubernetes · Azure AI · AWS` with zero bullets evidencing any
- Three figures contradict the profile of record: **1,190** tools (verified 1,379 supersedes),
  operant **593,080/7,157** (pinned scoped figure 5,537), deckmill **212** tests (pinned 192)

**The Chair's ruling (Q6) is: a structured extraction, run with the operator.** Not invented
numbers, not shipped LOC.

**Work:** build the extraction instrument. One project at a time; each question designed to
surface one buyer-relevant fact; "I don't have that number" is a valid answer that produces a
different bullet rather than a fabricated one. Then rebuild the corpus from the answers.

**Do this before any outreach at volume.** A 0-YES corpus does not fail loudly — it just does not
get replies.

---

## P6 — Operational

| item | state | work |
|---|---|---|
| Inbox scanner | `Token file not found` | One browser sign-in via `capabilities/infra/scripts/gmail_auth.py`. The client secret already exists. **Not** a Google Cloud task. |
| gog | **working** | `~/.local/bin/gogw` sources the keyring password. Agent shells must use it. |
| bekko idle VRAM | 4.2 GiB held while idle | `systemctl --user stop bekko-systemone` before any batch; it is not an Ollama lane so `decision-lanes unload` cannot free it. |
| `apply-job-script-exists` naming | mismatch in `holon.toml` | Reconcile the smoke check's name with the command registry. |
| `decisions.py` docstring | advertises a `score()` constructor that does not exist | Either add it or remove the claim. `docs/BYLAWS.md §10` repeats it. |
| bylaws-behind-TOML smoke | unverified | An earlier probe was inconclusive. Re-run and record. |

---

## P7 — Readiness gate: where this leaves G1-G7

| gate | state |
|---|---|
| G1 supervised live submit | **needs the operator.** Scheduled around their availability. |
| G2 `lint_proposal.py` test | open (P3c) |
| G3 20-item score sample | open |
| G4 10-row queue sample | open |
| G5 30 dry-run days | open |
| G6 kill-browser rollback drill | **needs the operator** |
| G7 Chair signature | open |

The Chair's definition of done is **Stage B (sampled autonomy)**, which makes G3/G4/G5 the
critical path and G7 the gate.

---

## Suggested order of work

1. **P0** — the compensation defect. It invalidates rulings and it is a half-day.
2. **P5** — the résumé extraction. Needs the operator; highest leverage on outcomes.
3. **P2** — decide the judge-lane question, since the refusal rate depends on it.
4. **P3b/3a** — name the red tests; a suite nobody reads hides the next regression.
5. **P1** — the three absent decision features, smallest first.
6. **P4** — consolidation, once the live tree is established.
7. **P6/P7** — operational items and the gate.

---

## What is explicitly closed

Recorded so nobody re-opens it:

- **The résumé render deadlock.** 11/11 sources pass; density was nine stale PDFs measured against
  corrected sources, never a content problem.
- **The résumé chooser's dead `identity-core` path.** Resolved; 11 résumés offered; the decision
  model answers (MCP → 0.96, Founding → 1.0).
- **The classifier lane's 453 events / 0 successes.** The wall was Ollama's fit target, not
  context length; the lane is repointed and answering.
- **Per-lane calibration.** `pass_p` is no longer one global bar.
- **The fallback's 30 s timeout against a 39-48 s cold load.** Raised to 90 s.
- **gog.** Authenticated; the defect was an unsourced env file, not a credential.
- **`d3-mini` as a long-state fix.** Ruled out by measurement: identical wall.
- **`bekko` as a judge lane.** Ruled out by measurement: chance-level ranking.
- **"Read twice" prompting.** Measured on this host; it makes things worse. Do not add it.