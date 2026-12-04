# REMAINING-GAPS-PLAN-6

**Status:** plan only. Nothing here is executed.
**Date:** 2026-11-20
**Supersedes:** `REMAINING-GAPS-PLAN-5.md` (its P0, P4c and P6 are now done and closed).
**Companion:** `P1-ARCHITECTURE.md` — the design this plan sequences.

---

## What changed since plan 5

| plan-5 item | state now |
|---|---|
| P0 compensation rulings inert | **done** — one canonical profile, resolver fixed, 6 guard tests |
| P4c stray `stat` file | **done** — removed |
| P6 `score()` missing / stale smoke name / duplicate check | **done** |
| P2 judge lane | **materially changed** — the ExperientialLabs pool reset; primary answers again |
| P4b second `professional/` tree | **characterised** — it is a stale pre-correction snapshot, not a duplicate |
| new | `genome doctor` reports career-pipeline is not a git repo; 44 files uncommitted |

---

## P1 — Role/rubric choice and mismatch tagging

**Architecture: complete** (`P1-ARCHITECTURE.md`). Implementation is now mechanical.

The load-bearing constraint, established by grep: `score_offer()` returns a 3-tuple and `score_row()`
a **6-tuple**, both unpacked positionally at ~45 sites including a guard that asserts on the source
text `fitmod.score_row(`. So neither signature may change, and the design is an **annotation layer
beside the scorer** rather than a change inside it.

**Work, in order:**

1. `core/judgement.py` — add `annotate(fields, spec) -> Judgement`. Beside the existing `judge_rows`
   rather than in a new module: same concern, one place to look.
2. Copy `choose_resume()`'s shape deliberately — route cascade, `MIN_PROBABILITY`, first clean answer
   wins, every attempt recorded. It is the same problem ("pick one label from N") in the same package.
   **Do not copy its `ROUTES` tuple** — it still names `clef-flash`, removed from the corpus 2026-11-17.
   Read the live list from `decide.py --list-models` at implementation time.
3. The role `choice` question over the 8 `roles` keys in `fit-spec.yaml`, described by what each role
   is *for* (the `_VARIANT_INTENT` precedent: a filename is an opaque token).
4. The mismatch `noul` per **fired** disqualifier, with `_disqualifier_evidence`'s sentence inline so
   the model judges a claim plus its proof.
5. Append-only `data/evidence/fit-judgements.jsonl` carrying `model`, `method`, `probability`,
   `truncated`, `attempts`, and for roles both `token_role` and `model_role` plus `agree`.
6. Six tests, listed in the architecture doc §9. The two that matter most:
   - **signature guard** — nobody adds a 7th element to `score_row`
   - **never un-disqualifies** — a model "does not apply" may raise a review flag and nothing else

**Non-negotiable:** a model opinion must not un-disqualify a row. The kernel's own rule is that a
decision may only make the organization *more* careful; un-disqualifying is the opposite, from an
uncalibrated opinion. Geography stays out of scope entirely — a country-detection bug belongs in
`detect_country()`, not in a model overriding a campaign mandate.

**Rollout: shadow first.** Record, act on nothing, ~50 rows, then read the token-vs-model agreement
rate. If they agree on >85%, the model is earning little and the feature should be reconsidered rather
than promoted.

---

## P2 — The judge lane: probably close it

**Changed since plan 5.** The ExperientialLabs pool reset at 00:00 UTC; `jev-latest` answers again.

Measured volume: judgments recorded per day are **1, 6, 10, 3, 3, 3**. Execute-stage tasks: 3–4 on
recent days, peaking at 70 on 2026-11-15. Against a 1M-token/day pool, a normal day is **under 20
calls**.

So the truncation problem only appears when the pool is exhausted — which took an aggressive probe
run, not normal operation. **Recommendation: do nothing, and revisit if judge volume grows.** Paying
for quota to solve a problem that only my own probing created would be the wrong call.

**One thing is still worth doing regardless:** the refusal rate must carry the median fraction of the
state that was read. `judge()` already emits an event when it truncates; the metric that reports the
pass rate should surface that fraction beside it, or the number is uninterpretable when the fallback
does fire.

---

## P3 — The `ventures/` sweep

One root cause, many symptoms. The trees are gone from disk; references survive in executable
position. **88 files remain**, by area:

| area | files | note |
|---|---|---|
| `departments/freelance-agency` | 21 | includes 12 scratch scripts in `kb/tmp_trash_ish1061/` |
| `departments/career-pipeline` | 14 | smoke.yaml now done; scripts and tests remain |
| `capabilities/identity` | 13 | includes the stale tree (see P4b) |
| `capabilities/infra` | 12 | smoke.yaml files |
| `departments/opportunity-recon` | 9 | `core/{apply,fit,outreach}.py` + 2 test files |
| `bylaws/units` | 8 | **authority mapping — highest care** |
| `capabilities/strategy` | 6 | |
| `capabilities/campaigns` | 5 | |

**Method, per file — this is the part that must not be shortcut:** resolve the intended target,
assert it exists, replace, re-run the affected suite. A blind `sed` turns passing checks into failing
ones wherever the correct new path is not obvious, and in `bylaws/units/` a wrong path changes *who
may act* rather than whether a check is green.

**Order:** `bylaws/units` first (authority, and the only one with a security dimension), then
`opportunity-recon` (it closes the 29 red tests at the same time), then the smoke files, then
`freelance-agency`.

**Delete outright:** `freelance-agency/kb/tmp_trash_ish1061/` — 12 `tmp_ish1061_*.py` scratch scripts
that have nothing to reference them. Confirm nothing imports them, then remove.

---

## P3a — The 29 red `opportunity-recon` tests

**Not 29 defects.** Every failing assertion traces to the same dissolved tree:

| path referenced | hits |
|---|---|
| `ventures/career-pipeline/scripts/bos_apply.py` | 6 |
| `ventures/freelance-agency/scripts/send_proposal_email.py` | 4 |
| `ventures/career-pipeline/scripts/send_proposal_email.py` | 4 |
| `ventures/career-pipeline/scripts/engine_apply.py` | 2 |
| `ventures/career-pipeline/data/fit-spec.yaml` | 2 |
| `opportunity-recon/scripts/deploy_fleet.py` | 2 — genuinely deleted |

The residue after repointing is a handful of stale counts (`226 != 237`, `63 != 66`, `22 != 19`) and
`scripts/` holding 2 files where a test expects 6. Those need a verdict each — re-measure or retire
the claim — not a path fix.

---

## P3b — 5 kernel failures, still unattributed

The full `python3 -m unittest discover -s tests -t .` **does not complete in 20 minutes on this host**
(exit 124, twice). A partial run shows 5 failures whose names were never captured.

Individually green: `test_core` 87, `test_aos_resilience` 58, `test_bridge_m1` 6,
`test_decider_state_cap` 22, `test_decision_fallback` 6.

**Work:** one run with a long timeout, or `pytest -x` to stop at the first. Name them before
reasoning about them — an unattributed red suite is where the next real regression hides.

---

## P4b — The second `professional/` tree, now characterised

**It is not a duplicate. It is a stale snapshot from before the figure corrections.**

| | old tree | live tree |
|---|---|---|
| operant | `503,009` lines / `7,168` tests | `593,080` lines / `7,157` tests |
| linkedin-lyr | `72,958` lines | `72,956` lines |

Both hold 11 `.md` and 11 `.pdf`. The old `core/render_resume.py` also **predates this session's
`is_blocking_problem` fix** — which means the old tree still has the render deadlock.

So this is a **hazard, not a resource**: any tool globbing `capabilities/identity/*/data/resumes`
can pick up the uncorrected numbers, which are exactly the figures that were shipping to employers.

**Work:**
1. Confirm nothing imports from the old tree (grep the tests and `bylaws/units`).
2. Archive it — move to `docs/archive/` or an instance-level backup — rather than delete. It is the
   only record of the pre-correction state, and it is evidence for the figure provenance trail.
3. Leave a tombstone where it was.

**Do not** "merge" the two corpora. The live one is corrected; merging would reintroduce the wrong
numbers.

---

## P5 — The résumé corpus (needs the operator)

Round 14's employer-POV screen: **0 YES / 7 MAYBE / 4 NO.** Cause is singular — 116/116 project
bullets are LOC + test counts; zero users, uptime, revenue, or before/after anywhere. Plus:

- `AI_TRAINING_ENGINEER.md:24` — a truncated sentence in the top third
- `MCP_PROTOCOL_ENGINEER.md:43` — an unterminated parenthesis
- `RAG_BACKEND_ENGINEER` — claims Kubernetes/Azure/AWS with zero bullets evidencing any
- three figures still contradict the profile of record

**The Chair's ruling stands: a structured extraction, run with the operator.** ~18 projects × 4
questions, 30–45 minutes, with "I don't have that number" producing a different bullet rather than a
fabricated one. Nothing here can be done without that session.

---

## P6 — Operational residue

| item | state | work |
|---|---|---|
| `genome doctor` on career-pipeline | `healthy:false` — *not a git repo*, *state untouched 30 days* | Decide whether the department should be versioned. Its append-only and staleness checks **need history to function at all**, so without it they are decorative. |
| 44 uncommitted files in the kernel checkout | launcher runs the working tree | Commit. Per AGENTS.md the heartbeat already imports uncommitted code, so every change since round 6 is live but unversioned and unrevertible. |
| Inbox scanner | `Token file not found` | One browser sign-in via `capabilities/infra/scripts/gmail_auth.py`. Client secret already exists — not a Google Cloud task. |
| `bylaws-behind-TOML` smoke | unverified | Re-run and record |
| bekko idle VRAM | 4.2 GiB held while idle | `systemctl --user stop bekko-systemone` before any batch; `decision-lanes unload` cannot free it |
| 22 docs files with host paths | law 11 | Needs an owner or an explicit decision to accept |

---

## P7 — Readiness gate

| gate | state |
|---|---|
| G1 supervised live submit | needs the operator |
| G2 `lint_proposal.py` refusal test | open, small |
| G3 20-item score sample | open |
| G4 10-row queue sample | open |
| G5 30 dry-run days | open |
| G6 kill-browser rollback drill | needs the operator, ~10 min |
| G7 Chair signature | open |

The Chair's definition of done is **Stage B — autonomous with a measured refusal rate**. That makes
G3/G4/G5 the critical path and G7 the gate.

---

## Suggested order

1. **Commit the 44 files.** Everything else is built on an unversioned tree.
2. **P1 implementation** — architecture is done, work is mechanical, and shadow mode means it cannot
   hurt anything.
3. **P3 `bylaws/units` sweep** — authority, and the only remaining item with a security dimension.
4. **P3 `opportunity-recon` sweep + P3a** — same root cause; closes the 29 reds.
5. **P3b** — name the 5 kernel failures.
6. **P4b** — archive the stale tree, leave a tombstone.
7. **P5** — the extraction session, when you have 45 minutes.
8. **P6/G2** — small operational items.

---

## Explicitly closed — do not re-open

- Résumé render deadlock (11/11 pass; density was stale PDFs, never a content problem)
- Résumé chooser's dead `identity-core` path
- Classifier lane's 453 events / 0 successes
- Per-lane calibration (`pass_p` is no longer one global bar)
- The fallback's 30 s timeout against a 39–48 s cold load
- gog (the defect was an unsourced env file, not a credential)
- `d3-mini` as a long-state fix (identical wall) and `bekko` as a judge lane (chance-level ranking)
- "Read twice" prompting (measured; it makes things worse)
- **P0 — three Chair compensation rulings now reach the scorer** ($140k anchor, $100k floor,
  equity optional), with 6 guard tests, mutation-proven
- career-pipeline `smoke.yaml` repointed; smoke byte-identical to baseline at 80 ok / 1 warn / 0 fail