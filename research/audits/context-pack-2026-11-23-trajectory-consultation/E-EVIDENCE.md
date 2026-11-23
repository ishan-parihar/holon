# EVIDENCE — what has actually been measured, and what each figure bounds

Every row carries its **class**, its **population**, its **basis**, its **selection constraint**,
and the **owner** (the file or the command that produced it). A figure without all four is a
claim, and is marked as one.

Classes: `[LIVE]` measured this session, 2026-11-23 · `[CERT]` the system's own gate, green at a
named commit · `[PRIOR]` recorded earlier, not re-measured here · `[UNCONFIRMED]` asserted,
never checked.

Re-derivable by `./measure.sh` in this round directory.

---

## E1 · The revenue position

| figure | class | population | basis | owner |
|---|---|---|---|---|
| **₹0** revenue | `[PRIOR]` | the portfolio, all offers | KB's one `gap` item, priority critical | `federation/docs/GOALS.md` §2 |
| liquid capital **₹10,074** (SBI ₹74 + trading ₹10,000) | `[PRIOR]` | two accounts, one snapshot | observed balance | `logbook` entry 2026-07-13 |
| observed burn **₹~4k/month** | `[PRIOR]` | the same snapshot | 3-month observed | same |
| runway **2.4 months** at observed burn · **0.4 months** at target burn (₹25k) | `[PRIOR]` | same | same | same |
| income entries in the whole financial log: **1** above ₹1,000, dated **2024-08-12** (`DA Income 20000`) | `[LIVE]` | 997 financial rows, 2022-08-30 → 2026-07-13 | title scan | `logbook.db` |

**Selection constraint on every row above.** The runway review is dated **2026-07-13** — 133 days
before this round. No later financial review exists in the store. The figure is therefore a
*floor on the elapsed time* (four months have passed since a balance of ₹10,074 was recorded)
and **not** a statement about the present balance. The present balance is **not in evidence**.

**What this bounds.** The zero-revenue gap is real and the runway was already critical four
months ago. Nothing in the pack can say whether the position improved, held, or worsened.

---

## E2 · The application pipeline — what it produced

Measured from `career-pipeline/data/applications.jsonl`, 1,108 rows, 2026-07-29 → 2026-11-21.

| figure | class | population | basis | selection constraint |
|---|---|---|---|---|
| 1,108 ledger rows | `[LIVE]` | every row | line count | includes retries and re-entries |
| `failed` **704** · `dry-run` **214** · `submitted` **141** · `needs-human` **36** | `[LIVE]` | all rows | `status` field | — |
| **28** of the 141 `submitted` carry `unearned_receipt` | `[LIVE]` | 141 `submitted` | the row's own marker | both classes predate the current recorder |
| that 28 splits **21 `ApiSetFormValue` field autosaves + 7 Datadog analytics beacons** | `[PRIOR]` | the same 28 | the worklog's own diagnosis (B17, 2026-11-22) | the split was not re-derived here; the total was |
| **EARNED submissions: 113** (141 − 28) | `[LIVE]` | 141 `submitted` | subtraction on the row's own marker | — |
| earned by month: **2026-08: 14 · 2026-09: 61 · 2026-10: 37 · 2026-11: 0** | `[LIVE]` | 113 earned | timestamp month | **112 of the 113 carry a timestamp; 1 earned row has none.** First earned: 2026-08-15 |
| **last earned submission: 2026-10-14T03:42:55Z** | `[LIVE]` | 113 earned | max timestamp | — |
| **days since last earned submission: 40** (2026-10-14 → 2026-11-23) | `[LIVE]` | same | date arithmetic | — |
| `needs-human` by month: 2026-09: 3 · 2026-10: 30 · 2026-11: 3 | `[LIVE]` | 36 rows | timestamp month | — |

**Owner.** `~/holon/departments/career-pipeline/data/applications.jsonl`.

**What this bounds.** The pipeline *does* produce earned submissions — 113 of them, which is
real. It has produced **none for 40 days**. The worklog's own claim (`141 'submitted' is really
113 earned`) is independently reproduced here and is correct.

---

## E3 · The live lead queue

| figure | class | population | basis | owner |
|---|---|---|---|---|
| **48** noida leads · **13** international leads (**61** total) | `[LIVE]` | `queue/ranked.json` | list length | `queue/ranked.json` |
| 50 rows in `noida-scored.json`, 22 in `international-scored.json` | `[LIVE]` | the same queue | list length | `queue/*-scored.json` |
| 575 items in the career KB | `[LIVE]` | `kb/items/` | file count | `career-pipeline/kb/items/` |

**What this bounds.** 61 live, scored, half-finished opportunities exist *now* and none has been
submitted. The queue is not the constraint.

---

## E4 · The Life-OS logbook — what the trajectory is actually made of

| figure | class | population | basis | selection constraint |
|---|---|---|---|---|
| **7,984** entries | `[LIVE]` | all rows | `count(*)` | — |
| **7,982** of 7,984 carry `reason='heal-blackout-LB-RG-033'` and `created_at` on **2026-10-22** | `[LIVE]` | all rows | the row's own fields | **99.97% of the log was written in one day** |
| entries created **2026-11**: **2** | `[LIVE]` | all rows | `created_at` month | — |
| event dates by month: 2026-11: **1** · 2026-10: 65 · 2026-09: 54 · 2026-08: **986** | `[LIVE]` | all rows | `date` field | — |
| by channel: activity **5,794** · financial **997** · relational **398** · subjective **383** · nutrition **289** · strategic **123** | `[LIVE]` | all rows | `channel` | — |
| by type: activity 5,794 · financial 997 · relational 398 · subjective 383 · diet 289 · **systemic 122** · **strategic 1** | `[LIVE]` | all rows | `entry_type` | — |
| mean body length **17 characters**, max 8,575 | `[LIVE]` | all rows | `length(body)` | — |
| source: `notion` for **100%** of rows | `[LIVE]` | all rows | `source` | — |

**Owner.** `~/holon/capabilities/logbook/store/logbook.db`, read-only, `immutable=1`.

**What this bounds — and this is the sharpest fact in the pack.** The Life-OS is not a lived
record. It is a **single-day reconstruction** of a life, written on 2026-10-22, after which
capture effectively stopped (2 entries in the following month, 1 in November). The 986 entries
dated 2026-08 are backfill, not a month of attention. Any claim of the form "the trajectory
shows X" is reading a reconstruction, and any claim of the form "the trajectory is being
tracked" is false.

---

## E5 · The identity model — what is ratified and what is not

From `genome show` at `main 0711a0b`, 2026-11-23.

| entity | state | what it means |
|---|---|---|
| `TL-0001` telos **Systemic impact** | **`stated`** | one telos; not ratified |
| 8 axes | **4 `current`** (AX-003/006/007/008) · **4 `superseded`** (AX-001/002/004/005) | ratified 2026-11-17 by the operator |
| 4 `eros` rows | **all `raw`** | Wealth 8 · Power 8 · Impact 10 · Understanding 7 — unacknowledged |
| 4 `vector` rows | **all `named`**, all `standing=unknown`, **no `current`, no `target`** | — |
| 6 `initiative` rows | IN-001..004 **`chartered`** · IN-005 **`proposed`** · IN-006 **`retired`** | none committed |
| 4 `drive` rows | created 2026-11-20, `state` **empty** | DV-001..004, the agape/eros × agency/communion coordinates |

**The consequence, measured rather than asserted** (`docs/design/2026-11-18-telos-and-the-four-drives.md`
§0, `[PRIOR]`): `vectors-off-target` is empty, `stage-goals` is empty, `telos-current` is empty,
and **no axis carries `capacity`, `rate_metric` or `rate_target`**. The genome's only "is it
working" surface is dark.

**Second consequence, same source:** `IN-001..005` do not carry a `motivated-by` / `drives:`
field — the `drive` kind exists and **nothing in the pipeline reads it**. `genome graph
neighbors ER-001` returns `(isolated)`.

**What this bounds.** The motivational structure is *described* and *not wired*. It is
decoration until R3 and R5 are decided.

---

## E6 · The sellable inventory and its proof

| figure | class | population | basis | selection constraint |
|---|---|---|---|---|
| **115** owned non-fork repos (48 public + 67 private) | `[PRIOR]` | `gh api graphql`, 2026-11-02 | `isFork:false, ownerAffiliations:OWNER` | re-verified 2026-11-01 |
| **21** MCP servers built | `[PRIOR]` | 74 published repos, 2026-11-11 | a server = an entrypoint serving a transport | source files only; a first pass counting session transcripts was fixed |
| **1,379** MCP tools total | `[PRIOR]` | 21 of 76 repos, 2026-11-11 | `@.tool` decorators + 4 registry-shaped registrations | **a per-server count is the sharper claim where one exists** |
| Offer 3 (agentic-OS setup) proof: `holon` 374 passed at `475127c`, **1,018 passed at `3dd3e3a`** (2026-11-07) | `[CERT]` | the repo's own gate | commit-pinned | the 374 in the drafts is a *floor*; 183 of the 329 commits since touch `tests/` |
| Offer 2 proof: 7,168 + 607 + 14 | `[CERT]` | `operant` + `memory-wire` + `hermes-prime-bridge` | commit-pinned | `operant` is **in active development, not production-grade ready** |
| Offer 4 proof: 626 + 192 + 944 + 242 = **2,004** | `[CERT]` | four repos | commit-pinned | one of the four is private (NDA-only) |
| Offer 1 proof | `[LIVE]` | 4 repos | all **red at `HEAD`** | not citable as a green result; a design proof only |
| **Price bands set: 1 of 4, and it is blank** (`$______`) | `[CERT]` | the four offers | the operator's ruling | offers 1, 2, 4 have no band and are explicitly deferred |

**Owner.** `federation/docs/OFFERINGS.md` and `docs/audit/2026-10-20-proof-set-ledger.md`.

**What this bounds.** The engineering evidence is real and unusually well-pinned — commit-level
cites, dated re-measurements, and the catalogue *retracts its own* stale figures rather than
rounding them. That is a genuine asset. What it is **not** is commercial evidence: every row
measures a repository gate, none measures a client outcome, a paid engagement, or a service
level.

---

## E7 · The market claim behind the strategy

From `federation/docs/GOALS.md` §2, `[PRIOR]`, drafted from `~/organism/trajectory-kb/` (21
items, last generated 2026-06-15), **explicitly not yet ruled**:

| figure | class | what it is |
|---|---|---|
| AI agents market **$6B–$82.9B by 2033** | `[PRIOR]` | intel item, L7 × I7 |
| MCP ecosystem **97M monthly SDK downloads** | `[PRIOR]` | intel item, L8 × I7 |
| primary pathway `MCP Gateway → AI Infra OS`, leverage **10** × impact **10**, confidence **65%** | `[PRIOR]` | the KB's one `decision` item |
| ladder steps 2, 4, 5, 6, 7: **0 items each** | `[PRIOR]` | the KB holds their names and nothing else |

**Selection constraint.** This is the operator's own working strategy, held at 65% confidence and
explicitly **not adopted as a business decision**. The only validated milestone in the whole KB
is *schema v2 complete*.

---

## E8 · What the pack could not measure

Named rather than silently absent:

1. **The present financial position.** No review after 2026-07-13 exists in the store.
2. **Whether any outreach has ever produced a reply.** The outreach ledger
   (`crm/data/ledger/outreach-2026-11.jsonl`) is the only one and its contents were not read for
   this pack.
3. **Hours actually spent per week on anything.** The logbook's 5,794 activity rows are
   single-line titles with a 17-character mean body; no duration field was found.
4. **Anything about the subjective and relational axes.** The pack carries their *counts* and not
   their *content* — the operator chose to exclude the private material.
5. **Any market signal from a real buyer.** No client, no reply, no conversion is in evidence.