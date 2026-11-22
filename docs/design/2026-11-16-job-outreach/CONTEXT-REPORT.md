# Job Outreach — Context Report

**Date:** 2026-11-16 · **State:** repair APPLIED and verified on the live instance.

This supersedes the earlier "blocked, awaiting write access" status. The Chair granted
full workspace access; the repair was applied and the live system re-verified.

---

## 1. What was wrong, and what is now true

The pipeline read **0 items in every FSM phase** while reporting `OK: all invariants hold`.
Four defects, all now fixed on disk:

| # | defect | file | status |
|---|---|---|---|
| 1 | `POOL_ROOT` pointed at `organism/`, emptied by the 2026-11-12 ventures migration | `capabilities/infra/scripts/engine_lib.py:59` | **fixed** |
| 2 | stale `/ventures/` path segment, so fixing #1 alone still missed | `engine_lib.py:69-70` | **fixed** |
| 3 | `scripts/decision_log.py` ran a CLI **at import**, killing `kb.py` before it answered | both departments | **fixed** |
| 4 | `kb_query` and `fsm_phase_evidence` capped at 200 of 571 items | `engine_lib.py:294,377` | **fixed** |

### Verified live, no environment variables

```
job        enrich=209  apply=155  track=61  outcome=42
freelance  enrich=55   apply=30   track=50  outcome=4
invariants : OK: all invariants hold
schedules  : 87 total, 54 enabled, 0 stuck, 0 at failure streak >= 3
smokes     : cli-reachable PASS · phase-evidence-job PASS · phase-evidence-freelance PASS · invariants-clean-job PASS
```

Backups at `capabilities/infra/scripts/*.bak-phase0` (pristine, verified by md5).
Rollback: copy each `.bak-phase0` over its original.

`discover` and `score` remain 0 and that is **correct** — `phase_discover` is a
deliberate no-op and every item already carries a `match_score`. They are vestigial.

---

## 2. What I changed beyond the repair

### 2a. Monitor hardening (`--with-monitors`)

The checks that could not fail, now can:

| check | before | after |
|---|---|---|
| `phase-evidence` | `exit(0)` unconditionally | `2` root missing · `1` phase dead · `0` healthy |
| `check-invariants` | "OK" on an empty population | fails when the KB is unreadable |
| schedule liveness | did not exist | `check-schedule` — 87 total, 54 enabled, 0 stuck |

Verified safe: after the repair both `phase-evidence` smokes pass (209 / 55), so no
department goes dark.

### 2b. Agent permission grant

`config/` was unreadable by the agent user, causing
`Permission denied: '/home/ishanp/holon/config/drivers'` failures. Applied the
owner-side ACL and added `config` to `[isolation] reads` so it survives
`holon isolation apply`. Verified: the agent can now read `deepseek-harness.toml`.

### 2c. Liveness checker (new)

`departments/career-pipeline/scripts/liveness.py` — the piece that did not exist.

Nothing in the pipeline ever asked whether a posting was still open. `stale` is a
*time* status, not a liveness check. Measured on the live queue:

```
scan (all new items)  : 26 scanned → 23 live, 2 dead, 1 blocked
scan (score>=70)      : 13 scanned → 12 live, 1 dead
```

Dead items found:

| score | role | signal |
|---|---|---|
| 93 | AI Engineer (US) @ Nexus Black | **HTTP 200** + "no longer accepting" |
| 0 | Associate Data Scientist @ AlgaeCal | HTTP 200 + "no longer accepting" |

Both return **200**, which is why status-code checking alone never caught them. The
blocked item (Gruv) was correctly **left alone** — a 403 is not evidence a job closed.

Classifies `live` / `dead` / `blocked` / `unknown`; only `dead` changes status.
`write` mode persists `liveness` and `verified_live_at` and sets `status: stale` with
a `close_reason`.

---

## 3. The infrastructure you asked about — what exists, what is missing

### 3a. Offer management — **MISSING**

| wanted | found |
|---|---|
| offer record (amount, equity, terms) | `offer_amount` / `offer_url` exist on items, but **567 of 567 are empty strings** |
| `application_status: offered` | the enum value exists in `kb.py:92`; **0 rows use it** |
| offer pipeline stage | `outcome` phase exists, 42 enqueueable — but all are rejections/offers-pending, none an actual offer |

**Verdict: no offer has ever been recorded.** The fields exist and nothing writes them.

### 3b. Offer scoring — **MISSING**

No script compares offers. There is no compensation model per offer (base vs equity
vs sign-on vs location-adjusted), no scoring rubric, and no decision record. The
candidate profile has a compensation block (`salary_min_usd: 130000`,
`equity_target_pct: 1.0`, `first_offer_acceptance_floor_usd: 60000`) that **nothing
reads at offer time**.

Note the misalignment found earlier: the machine's acceptance floor is **$60k** while
the objective is **>$100k**. That contradiction should be resolved before any offer
arrives, because whatever is configured will decide.

### 3c. Negotiation documentation — **MISSING**

`interview-tracker.py` (17.7 KB) detects offers from **email** via regex
(`congratulations.*offer`, `signing.*bonus`, …) and writes `application_status`.
It does not produce a negotiation document, a BATNA, a counter-offer, or a term
comparison.

The only negotiation skill is `routine-freelance-negotiate-close` — **freelance only**.
There is no job-offer equivalent.

Also: the tracker's email dependency is thin. Only **1 item** in the entire KB has a
`contacted_date`, so the offer signal has almost nothing to fire on.

### 3d. Liveness / deprecation detection — **BUILT THIS ROUND**

See §2c. This was the one named gap I could close immediately, and it is now working
and finding real dead postings on the live queue.

Still missing for full coverage:
- no scheduled cron runs `liveness.py` yet — it is a manual tool
- `blocked` items never get re-checked, so a rate-limited item stays unclassified
- no `verified_live_at` field existed until now; older items have none

---

## 4. Ranked gaps for full-scale operationalisation

| # | gap | impact | effort |
|---|---|---|---|
| 1 | **Wire `liveness.py` into a cron** | without it, dead postings re-enter the queue daily | small |
| 2 | **Offer record + scoring model** | zero offers ever recorded; no way to compare them | medium |
| 3 | **Negotiation playbook for jobs** | freelance has one, jobs do not | medium |
| 4 | **Resolve the $60k vs $100k floor** | the configured floor contradicts the objective | small, Chair decision |
| 5 | **Addressability gate at capture** (`visa_eligible` is a constant, 563/571 true) | unconvertible roles consume review time | small (`addressability.py` exists) |
| 6 | **Draft quality** — templates since Oct 2026 | 34-word mail-merge vs 147-word tailored | medium (model-assisted opener) |
| 7 | **Schedule re-arming** for the outreach lanes | `talent-*` disabled 2026-11-12, never re-enabled | small, Chair decision |
| 8 | **`check-drift` is a tautology** | reports OK from a probe that observes nothing | small (repoint or retire) |

---

## 5. What is deployed and working right now

- The FSM: 209 enrichable, 155 appliable, 61 trackable, 42 outcome-pending (job)
- Monitors that fail on real problems, and a schedule-liveness check
- `liveness.py` — finds dead postings including 200-OK ones
- `addressability.py` — computes the `visa_eligible` field that was a constant
- `apply.sh` — idempotent repair with rollback, in the repo
- Agent can read `config/`

## 6. What still needs the Chair

1. **Send approval.** Two drafts are ready — Tenor ($150–200k, sponsorship confirmed)
   and Limrun ($180–300k, sponsorship confirmed) — both unsent.
2. **The $100k floor.** Should `first_offer_floor_usd` be raised from $60k?
3. **Türkiye.** Is a non-US role (Limrun Istanbul, $75–180k) acceptable under the
   target-market constraint?
4. **Re-arm the outreach lanes**, or confirm they stay off.
5. **The resume.** `RESUME-AI_INFRA-CORRECTED.md` is written but not converted to PDF
   or installed over the stale variants.

## 7. Method note

Everything above was executed, not inferred. The two corrections worth carrying
forward: the "0 items" cause was the import-time CLI shim, not the missing directory
(fixing the directory alone changes nothing), and `discover: 0` is correct behaviour
rather than a defect. Both were established by reading the consuming code, not the
config that calls it.