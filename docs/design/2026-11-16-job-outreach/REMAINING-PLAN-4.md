# Plan — remaining gaps after round 8 (2026-11-19)

Scope: what is left after the round-8 execution. Ordered by what damages the
operator's objective, then by what is cheap and prevents recurrence.

Assumed load: one operator, systemd timers, one browser shared with the user, one KB.
One process per timer; KB writers concurrent across timers and ad-hoc agent calls.

---

## P0 — nothing left that is a safety property

Round 8 closed the two P0s: the outbound gate's refusal is a test, and
`kb_base.update_item` closes the read-modify-write gap. **No new P0 is claimed.** If a
later round finds one, it goes to the top.

---

## P1 — the résumé figure chain still has a hand-maintained link

Round 8 ran `sync_engine_figures.py` (which rewrote 9 files) and then updated
`RESUME-FIGURE-PROVENANCE.md` **by hand**, because the sync has zero references to the
register (`grep -c RESUME-FIGURE-PROVENANCE sync_engine_figures.py` → 0).

That is the same treadmill the sync was built to end, one layer down. The chain is
measure → sync → render → gate, and the gate's authority check reads a document that
only a human updates.

| step | action | done when |
|---|---|---|
| 1.1 | Make `sync_engine_figures.py --write` update the register's authority rows for every figure it rewrites | a sync run leaves the register current |
| 1.2 | Keep §1 (the historical table) untouched — it records what the corpus printed at the time, and rewriting it would falsify the record | §1 unchanged by a sync |
| 1.3 | Extend the `test_shipped_loc_matches_engine.py` guard: after a sync, the register must name every rewritten figure | one test that fails when the register lags |
| 1.4 | Run `refresh_resume_figures.sh` end to end with no hand step | the script alone takes the gate green (modulo density) |

**Why first among P1:** every other item on this list is a one-off, and this one is the
mechanism that keeps producing them.

---

## P1 — the 99 unconfirmed submissions, and the 53 unclassified rows

Round 8 found that **99 rows say "submitted, but I could not confirm it", and all 99
carry a `job_url`**. They are filed as `failed`. Another 53 rows have no error field at
all.

| step | action | done when |
|---|---|---|
| 2.1 | Add a `submitted-unconfirmed` status meaning "the driver submitted and could not read the confirmation", and reclassify the 99 | `report` shows them separately from `failed` |
| 2.2 | The digest lists those rows with their `job_url` under a "CHECK THESE" heading, so a human can confirm in one pass | a digest renders the heading when the set is non-empty |
| 2.3 | For the 53 with no error: read a sample of 5 and decide whether they are unclassified or benign | a stated verdict, not a guess |
| 2.4 | Do **not** bulk-reclassify anything to `submitted` without a human check — that repeats the error being fixed | no row is marked submitted by a script |

2.2 is the highest-value line in this plan: 99 applications that may already be in
someone's inbox, currently invisible.

---

## P1 — `grounding.py check` and `lint_proposal.py` are still untested

Round 8 tested the outbound gate. The other two controls LAW #5 names have no test
(`grep -rln 'lint_proposal\|grounding' --include='test_*.py'` finds one unrelated file).

| step | action | done when |
|---|---|---|
| 3.1 | `tests/test_grounding_check.py`: an ungrounded proposal fails; a grounded one passes; a missing context file fails closed | three tests |
| 3.2 | If `check` exits non-zero on a *missing* input, assert that; a gate that passes when its evidence is absent is worse than none | covered |
| 3.3 | Mutation-prove: flip the fail-closed branch, confirm a test fails | recorded |

---

## P2 — cheap correctness and clarity

| # | item | action |
|---|---|---|
| 4.1 | **`build_queue(limit=20)` hides 11 of 13 ready rows** | print `… and N more ready` when the result is truncated, or default to `limit=0` for the CLI |
| 4.2 | **A smoke that fails when bylaws are behind the TOMLs** | `holon bylaws sync` is the only writer of `unit_services`; three probes warned for two rounds before this was found. Add a check comparing the DB rows to the TOMLs |
| 4.3 | **11 pre-existing `opportunity-recon` failures** | `test_apply_stage.py`, decision-boundary assertions. One verdict each: fix the code or the test, never to make it green |
| 4.4 | **`holon.toml` has both `apply-job-script-exists` (checks `bos_apply.py`) and reasons that mention `apply_job.py`** | the names mislead; rename or reword so the file a reader looks for is the file the check opens |

---

## Chair-gated — I cannot do these

| # | action | unblocks |
|---|---|---|
| C1 | Create a Gmail OAuth client (Gmail API on, redirect `http://localhost`), run one `gmail_auth.py` | the inbox scanner; real reply counts; the digest's "replies unavailable" line |
| C2 | Authorise one supervised live submit, **or** rule that this host prepares and does not file | the last mile; and whether the 99 unconfirmed rows can ever be closed |
| C3 | The résumé density decision: trim nine bullets, or raise the 97% ceiling | 9 of 11 résumés currently cannot ship |
| C4 | Whether `--approval` should be a signed/expiring token rather than a non-empty string | the strength of LAW #1–#2 |

---

## Order

```
P1-1 (sync maintains the register) ──► P1-2 (unconfirmed) ──► P1-3 (grounding tests)
                                          │
P2-4 (limit, bylaws smoke, tests, names) ─┘
P1-density (C3) ── Chair
C1, C2, C4 ────── Chair
```

P1-1 first: it is the mechanism that keeps producing the other findings. P1-2 second:
99 possibly-submitted applications are the largest real-world number in the system.

## Verification, after the agent-executable phases

- `python -m pytest tests/ -q`
- `holon smoke --dept career-pipeline` — 82 ok / 0 warn / 0 fail
- 30 `holon.toml` smokes as the agent user
- `lint_resumes.py` — figure truth active (or SKIPPED naming the moved repos), density per C3
- `refresh_resume_figures.sh` end to end
- `holon bylaws sync` if any unit TOML changed
- `genome log`; append the design record

## What "done" looks like

- One command takes the résumé chain from measurement to a green gate, with no hand step.
- 99 applications a human can confirm in one pass, instead of being counted as failures.
- `grounding.py` has a test, so LAW #5 is enforced rather than asserted.
- The résumé gate is green for a reason someone chose, not because a number drifted.