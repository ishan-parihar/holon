# Plan — remaining gaps after the round-3 review (2026-11-19)

Scope: what is left after rounds 1–7 and the Hydrogen review. Ordered by what breaks
the operator's objective, not by what is easiest.

Assumed load: one operator, systemd timers, one browser shared with the user, one KB.
One process per timer; KB writers concurrent across timers and ad-hoc agent calls.

---

## P0 — the two controls the LAW leans on hardest have no direct guard

The round-3 reviewer asked for the command, test name, date or ledger id behind
"the outbound gate was probed with a real refusal" and found none. Checking the tree:

- `outreach_gate.py` has **no test file of its own**. Related suites exist
  (`capabilities/infra/scripts/test_gated_outreach.py`,
  `test_outreach_veto.py`, `capabilities/crm/.../test_exemptions.py`) and cover
  *neighbouring* behaviour — not `--assert-closed` itself.
- `grounding.py check` and `lint_proposal.py` appear in **no** test.

So the two mechanisms LAW #1, #2 and #5 rest on are enforced by code nobody tests.

| step | action | done when |
|---|---|---|
| 1.1 | Read `outreach_gate.py --assert-closed`: what exactly does `--approval` compare? (non-empty string, signed token, expiry, target binding?) | the contract is written down |
| 1.2 | `tests/test_outreach_gate.py`: no approval → refuse; empty approval → refuse; wrong approval → refuse; valid approval + `--reason` → pass. One test each | four tests, mutation-checked |
| 1.3 | `tests/test_grounding_check.py`: an ungrounded proposal fails `lint_proposal.py`; a grounded one passes | two tests |
| 1.4 | If `--approval` is only a non-empty string, say so in the LAW and to the Chair — it is a speed bump, not an authorisation | recorded as a decision, not a surprise |
| 1.5 | Add a `docs/REGRESSION.md` row naming these guards | ledger row exists |

**This is first because it is the only P0 that is a safety property.** A gate that
looks enforced and is not is worse than no gate.

---

## P0 — `write_item` cannot protect a read

Round-3 V6, verified: the lock added in round 7 covers the **write**, never the
read-modify-write. Today's callers are safe (`liveness.py` and `resume_variant.py` go
through `kb.py`, which carries `@transactional`), but `kb_base.update_item` does not
exist, so any future script that reads, modifies and calls `write_item` directly is
unprotected.

| step | action | done when |
|---|---|---|
| 2.1 | Add `update_item(path, **fields)` to `kb_base.py` that locks, reads, merges, writes — the whole cycle under one `file_lock()` | one call replaces read+modify+write |
| 2.2 | Migrate `kb.py`'s commands to call it where they only patch fields | `@transactional` remains for multi-step commands |
| 2.3 | Test: two concurrent `update_item` calls on the same file both survive | covered by the existing lock tests |
| 2.4 | State the contract in `kb_base`'s docstring: a caller that reads outside the lock is unprotected | docstring names the limit |

---

## P1 — the failure population is the largest unexamined number

704 of 1,103 ledger rows are `failed`. Round 3 noted it; nobody had counted the causes.

Measured just now, top of the distribution:

| count | error |
|---|---|
| 118 | `Page.wait_for_selector: Timeout 15000ms exceeded` |
| 53 | *(no error field)* |
| 49 | `No confirmation found after submit` |
| 43 | `No confirmation after submit — reCAPTCHA challenge present` |
| 32 | `Page.wait_for_timeout: Target page, context or browser has been closed` |

Two things follow, and they are different problems:

- **118 + 32 = 150 are executor-selector failures.** The driver cannot find the
  element. Either the selectors are wrong for those ATSes or the page shape changed.
- **49 + 43 = 92 are "submitted, confirmation not detected"** — and 43 of those name a
  reCAPTCHA. Those applications may well have gone through. Counting them as `failed`
  overstates failure and understates delivery.

| step | action | done when |
|---|---|---|
| 3.1 | Re-derive the distribution from the ledger, grouped by platform and by cause class | a table with counts per platform |
| 3.2 | Sample 5 rows from the selector-timeout class and name the selector that failed | a named cause, not a count |
| 3.3 | Decide: are the 92 "no confirmation" rows *unknown* rather than *failed*? If so add a `submitted-unconfirmed` status and reclassify | the ledger stops claiming a failure it cannot prove |
| 3.4 | Record the finding in the design record | owners named |

**Do not** bulk-reclassify without reading a sample first: writing `submitted` onto a
row that never submitted is the same class of error as the one being fixed.

---

## P1 — the pack's own arithmetic, and the "one writer" contradiction

Round 3 caught two errors of mine. Both are cheap and both are the kind that makes a
reviewer distrust everything else.

| step | action | done when |
|---|---|---|
| 4.1 | `A-STATE.md` says "each with one writer"; `E-ANALYSIS.md` says five scripts write `kb/items`. Fix A-STATE to state the real arrangement: one *intended* writer, five guarded callers, one primitive | the two sections agree |
| 4.2 | `D-EVIDENCE.md` E2 lists buckets summing to 1,100 against E1's 1,103. List all thirteen, or say "top 10 of 13" | E2 sums to E1 |
| 4.3 | The reviewer's prompt said "seven open defects"; the pack listed six. Count from the artefact, not from memory | the count matches |
| 4.4 | Re-run `pack_drift_gate.py` on the round directory | no DRIFT |

---

## P2 — still open from earlier rounds

| # | item | note |
|---|---|---|
| 5.1 | **F7 staleness by commit** | Third round on this list. `lint_resumes.py` still gates on a 7-day age constant. `measure.py` already records each repo's `head`. Make the commit check primary, age a fallback. |
| 5.2 | **The résumé density decision** | 9 of 11 PDFs at 97.5–99.5% vs a 97% ceiling. Chair decides: trim, or raise. |
| 5.3 | **11 pre-existing `opportunity-recon` failures** | `test_apply_stage.py`, decision-boundary assertions. Each needs a verdict: fix the code or the test, never to make it green. |
| 5.4 | **A smoke that fails when bylaws are behind the TOMLs** | `bylaws sync` is the only writer of `unit_services`; three probes warned for two rounds before this was found. |
| 5.5 | **`build_queue(limit=20)` hides 11 of 13 ready rows** | The CLI default misleads. Either change the default or print "…and N more ready" when truncated. |
| 5.6 | **Two smoke paths, different users** | `holon.toml` checks run as `ishanp`; `[[services]].health` runs as the agent user, who cannot read `<operator-home>`. Ranked 1st by the reviewer because it invalidates the green light. |

---

## Chair-gated — I cannot do these

| # | action | unblocks |
|---|---|---|
| C1 | Create a Gmail OAuth client (Gmail API on, redirect `http://localhost`) and run one `gmail_auth.py` | the inbox scanner; real reply counts |
| C2 | Authorise one supervised live submit on a low-stakes posting, **or** rule that this host prepares and does not file | the last mile; and whether the 49 "no confirmation" rows can ever be resolved |
| C3 | The density decision (trim vs raise) | P2-5.2 |
| C4 | Whether `--approval` should be a signed token rather than a string | P0-1.4 |

---

## Order

```
P0-1 (gate tests) ──┐
P0-2 (update_item) ─┼─► P1-3 (failure population) ──► verify ──► genome log
P1-4 (pack fixes) ──┘
P2-5 (F7, bylaws smoke, limit=20) ──► verify
C1..C4 ── independent, Chair
```

P0 first: 1 is a safety property, 2 is a data-loss path that today's callers happen to
avoid. P1-3 is the largest unknown in the system and may change what the executor is
for. P2 is cleanup.

## Verification, after the agent-executable phases

- `python -m pytest tests/ -q` — all suites
- `holon smoke --dept career-pipeline` — 82 ok / 0 warn / 0 fail
- 30 `holon.toml` smokes as the agent user
- `lint_resumes.py` — figure truth active; density per the Chair
- `holon bylaws sync` if any unit TOML changed
- `genome log`; append the design record

## What "done" looks like

- The outbound gate's refusal is a test, not an anecdote.
- A caller cannot read-modify-write the KB outside a lock, because the primitive does
  it for them.
- The 704 failures are decomposed by cause, and "submitted but unconfirmed" stops being
  reported as "failed".
- The pack's arithmetic and its one-writer claim agree with the tree.
- The round is re-run only if a lane lands; otherwise it is closed with what was verified.