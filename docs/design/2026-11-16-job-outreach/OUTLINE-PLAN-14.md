# OUTLINE-PLAN-14 — executing everything that is left

**Status:** plan only. Nothing here is executed.
**Date:** 2026-11-22
**Predecessors:** `OUTLINE-PLAN-11.md` … `OUTLINE-PLAN-13.md`, and the context-pack round
`research/audits/context-pack-2026-11-22-domain-architecture/`.

This is the **consolidation** plan. Eleven through thirteen each described a slice; this one puts
every remaining item in one register, removes duplicates, and orders them by dependency so that each
step's output is the next step's input.

---

## Part A — five things I had wrong, corrected before planning

A plan built on wrong premises reproduces them at larger scale. Each row below was checked against
the bytes before adoption.

| # | I claimed | actual | source |
|---|---|---|---|
| A1 | "all geography and comp policy is module constants, not spec reads" | **False.** `fit.py:1352-1354` reads `spec.get("package_floor")` → `pkg.get("first_offer_floor_usd")`; `1412-1418` reads `positive_signals` | Hydrogen F1, verified |
| A2 | reuse the kernel's `holon/capabilities/decisions.py` | **Law 10 forbids it** — 16,463 B in the kernel, **absent** from `$HOLON_HOME` | Hydrogen F3, verified |
| A3 | "adding another would make three" `decide.py` shell-outs | there are **already three**: `inbound_recon.py`, `apply.py`, `judgement.py` | `grep -l decide.py` |
| A4 | keep `target_markets:` beside a new `markets:` | preserves a dead block operators will edit — the decoy pattern | Hydrogen F4 |
| A5 | "the engine has **no schedule** (zero rows)" | **False.** `credibility-measure` is `on`, weekly Mondays 00:30, and its last run **succeeded** (2026-11-16) | `holon operation list`, verified |

**A5 is the most consequential.** Plan 11 built its headline on "a schedule that does not exist".
The schedule exists and works. The real defect is narrower and sharper — see B1.

---

## Part B — the consolidated register

Every open item from plans 11-13 plus the 13 audit findings, deduplicated. **Owner** is either
`me` or `Chair`. **Depends on** names the step that must land first.

### Group 1 — a green that means something

| ID | item | owner | depends on |
|---|---|---|---|
| **B1** | **The measurement cadence is wrong, not missing.** `credibility-measure` runs **weekly**; repos churn daily. The engine last ran 2026-11-16; `resume-figure-truth` was wired 2026-11-21 — **five days after the last measurement**. So the gate has never had a fresh engine behind it. Move to daily, or make the gate trigger the engine when stale. | me | — |
| **B2** | `lint_resumes.py --all --strict` exits non-zero on `SKIPPED`. Today a skip reads as a pass. (Plan 11 P-1a) | me | — |
| **B3** | The guard test for B2 — backdate the engine file, assert non-zero. Mutation-verified. (Plan 11 P-1c) | me | B2 |

### Group 2 — the money

| ID | item | owner | depends on |
|---|---|---|---|
| **B4** | **The rupee parser.** `MONEY_RANGE_RE` / `MONEY_FIGURE_RE` (`fit.py:164-168`) are `$`-anchored. Add `₹`, `Rs`, `INR`, `L`, `LPA`, `lakh`, Indian digit grouping (`9,60,000`), monthly↔annual. **Add a `currency` field to `MoneyAmount`** (frozen dataclass, `fit.py:171-186`). | me | — |
| **B5** | Guard test for B4: `parse_money_amount("₹9.6L - ₹14.4L / yr").minimum == 960000` **and** `.currency == "INR"`. | me | B4 |
| **B6** | **The mis-pricing trap.** With B4 alone, ₹9,60,000 parses as `960000` and lands in `>= 130000` → **+20, top tier, reason `"comp band >= $130K ($960000)"`**. B4 is unsafe until the ladder reads `currency`. | me | B4, B7 |
| **B7** | Remove the `$` literals from `fit.py:1281-1289` and `1354/1357` (`or 60000`), and `lead-scan/reddit_lead_scan.py:129` (`FLOOR_YEAR_USD`). Derive from the lane's `markets:` block. **Fail closed if absent.** | me | B8 |

### Group 3 — the lane tag

| ID | item | owner | depends on |
|---|---|---|---|
| **B8** | `markets:` in `candidate-profile.yaml` — two self-contained blocks (`international`, `noida`), each with currency/floor/anchor/work_modes. **Replace `target_markets:`**, update the shape-asserting tests in the same change. | me | — |
| **B9** | `score_offer(fields, offer_kind, lane)` — **`lane` required, no default.** `FIT_SPECS` keyed by `offer_kind` only; geography and comp from `markets[lane]`. | me | B8, B4 |
| **B10** | `candidate_facts(lane)` replacing the hardcoded `CANDIDATE_FACTS` (`judgement.py:80-89`). Must read `years_total`, `current_role`, `key_projects`, and the named market block. | me | B8 |

### Group 4 — the classifier

| ID | item | owner | depends on |
|---|---|---|---|
| **B11** | **The Stack B decision client.** One module under `departments/`, consolidating the three `decide.py` shell-outs, with cloud→local fallback and per-lane thresholds. Do **not** import Stack A's client. | me | — |
| **B12** | Drop `clef-flash` and `span-01-lite` from `DEFAULT_LANES` (`judgement.py:75`) — both **removed** by the skill. Add a liveness guard test so a removed lane cannot return. | me | B11 |
| **B13** | Invalidate the cached rows produced by dead lanes: **47 judged by `clef-flash`, 10 with `lane: null`** in `data/judgement.json`. | me | B12 |
| **B14** | The lane-aware question set — `relevance`, `seniority`, **`work_mode`**, `forbidden_claim`, `conversion` — one `exp-systemone` call. | me | B10, B11 |
| **B15** | **Gate on `relevance` BEFORE the floor.** `rank.py:113-168` drops `fit_score < 40` before `use_judgement` is read at `161`. Today the model can only reorder survivors. | me | B14 |
| **B16** | Calibrate the Noida bars on **60 hand-labelled Noida postings**. The only step that makes the relevance finding *correct* rather than present. | **Chair** labels; I capture | B14 |

### Group 5 — the apply path

| ID | item | owner | depends on |
|---|---|---|---|
| **B17** | **The receipt allowlist.** `probe_confirmation` (`bos_apply.py:417-430`) accepts any 2xx URL — how 21 `ApiSetFormValue` autosaves and 7 Datadog beacons became `submitted`. Restrict to submission-mutation endpoints; route the rest to `needs-human`. | me | — |
| **B18** | **The law-3 violation.** `bos_apply.py:1319-1321` writes the ledger with `open(APPS_LOG, "a")`, bypassing `application_log.append`. 164 rows lack `schema`. Route it through the writer. | me | — |
| **B19** | Recompute the real confirmation count from the single ledger. My pack says both **37** and **54** non-receipts; both cannot be right. | me | B18 |
| **B20** | Re-snapshot AX refs **after résumé upload**, before clicking submit. 15 `CLICKED_NO_XHR` + 5 `AX_CLICK_FAILED` come from refs invalidated by post-upload re-render. | me | — |
| **B21** | Capture the field **label** at fill time, not at log time. 254 of 256 `fills` entries are ref-only, so a field sheet would read `e9: Ishan Parihar`. | me | — |
| **B22** | The manual-fallback field sheet, built from B21. Uses `gog gmail send --attach` (exists; `daily_apply_digest.py:449` already uses it). Reuse `_bootstrap_env()`. | me | B21 |
| **B23** | Thread `lane` into the cover note and the field sheet. Plan 12's mockup hardcodes `140000 USD` / `100000 USD` — a Noida application would quote American expectations. | me | B8 |

### Group 6 — redundancy and cleanup

| ID | item | owner | depends on |
|---|---|---|---|
| **B24** | Two live density reporters with incompatible schemas (`lint_resumes.py:1161-1210` vs `page_density.py:441-492`). Keep the one wired to smoke; delete the other. (Plan 11 P2) | me | B2 |
| **B25** | Duplicate venv re-exec and duplicate gate callers (`render_file:302-306` preserves env, `gate_source:244-264` strips it). `verify_pdf()` exists twice. (Plan 11 P2) | me | — |
| **B26** | `populate_resumes.py:399` sets `RESUME_GATE="off"` for its own renders — a deliberate bypass of the gate P0 wired, sitting in the script that **builds** the corpus. Needs a stated reason or removal. (Plan 11 P4) | me | — |
| **B27** | Four `.venv-render` fallback candidates, and the decoy `smoke.yaml` carrying 4 `resume-*` checks wired to nothing. (Plan 11 P4) | me | — |
| **B28** | `resume_variant` is a slash-joined string in all 7 families, which is why 3 orphans are invisible: `AI_TRAINING_ENGINEER`, `RAG_BACKEND_ENGINEER` (also violates the archetype `forbidden` block), `API_MICROSERVICES_ENGINEER`. (Plan 11 P3) | me | — |
| **B29** | The résumé rewrite: remove `sourcehound` (11/11, HTTP 404), add `project-genome` (0/11), add Design Aesthetics (5/11 missing), demote LOC. (Plan 11 P1b) | me | B2, B24 |
| **B30** | `exemption_for` (`outbound_gate.py:456`) has no caller outside its definition, and `test_exemptions.py:86` **pins** that as deliberate. Document it as reporting-only, or delete it. | me | — |

### Group 7 — carried

| ID | item | owner |
|---|---|---|
| **B31** | Evidence reachability: 0 of 966 paths readable | me |
| **B32** | 103 unconfirmed ledger rows — one page load each | me |
| **B33** | Legacy ledger rows: 3 `sent` (not in `STATUSES`), 3 schema-null, 2 near-misses | me |
| **B34** | G1 — the first supervised live submit | **Chair** |
| **B35** | P5 interpreter boundary: renderer as sole entry point, or the linter self-sufficient? | **Chair** |
| **B36** | `I-TRACTION.md` is generated and read by nothing | me |

---

## Part C — the order, and why this order

The dependency chain is the whole point. Each group's output is the next group's input.

```
Group 1 (B1-B3)   a green means something
      ↓
Group 2 (B4-B7)   money parses, and the ladder stops assuming dollars
      ↓
Group 3 (B8-B10)  the tag reaches the scorer
      ↓
Group 4 (B11-B16) the classifier judges per lane
      ↓
Group 5 (B17-B23) the apply path stops lying about receipts
      ↓
Group 6 (B24-B30) cleanup, once the above is stable
      ↓
Group 7 (B31-B36) carried
```

**Why B1 first.** `resume-figure-truth` compares the corpus against engine output. The engine last
ran 2026-11-16; the gate was wired 2026-11-21. Until the engine runs on a cadence that matches repo
churn, every figure claim in the corpus is measured against a stale baseline — and B29 (the résumé
rewrite) rewrites those very figures.

**Why B4 before B9.** `lane` reaches the scorer as a parameter, but the scorer cannot *use* it until
money carries a currency. Landing B9 first would route Noida rows correctly and then score them
against dollar thresholds — which is worse than the current hard-zero, because it looks like it
worked.

**Why B4 is not enough on its own (B6).** This is the trap worth restating: adding `₹` to the regex
without teaching the ladder about currency makes ₹9.6 LPA earn the **top tier**, labelled
`$130K ($960000)`. B4 ships with B7 in the same change, or not at all.

**Why B17-B18 before B22.** The field sheet promises the operator "submit this and mark it done".
If `submitted` can be written on an analytics beacon (B17) and a second writer bypasses validation
(B18), the sheet hands the operator a status they cannot trust.

**Why B16 is the Chair's.** I can capture 60 Noida postings; only you can say which are worth your
time. It is ~30 minutes and it is the difference between a relevance threshold that is *fitted* and
one that is *asserted*.

---

## Part D — what each group is worth

| group | unblocks | if skipped |
|---|---|---|
| 1 | every figure claim in the corpus | a green that can mean "I did not look" |
| 2 | the Noida lane's entire economics | ₹9.6L scored as "no comp posted", passing every floor |
| 3 | one infrastructure, two lanes | the lanes cross-contaminate silently |
| 4 | relevant recon | "Entry Level Scheduling" scoring 68 and routing |
| 5 | applications that convert | recon fixed, apply layer loses them |
| 6 | a system one person can reason about | three decoys and two reporters per concept |
| 7 | an honest ledger | 103 rows nobody has reviewed |

---

## Part E — what I need from the Chair

1. **B16 — 60 labelled Noida postings.** ~30 min. Capture is mine; the labels are yours.
2. **B34 — G1, the first live submit.** The outbound gate is closed and re-closed; the drill is done.
3. **B35 — the interpreter boundary.** Renderer as sole entry point, or the linter self-sufficient?

Everything else in this plan is mine.

---

## Part F — how I will know it worked

| check | today | target |
|---|---|---|
| `--strict` makes a skip non-zero | not wired | exits 1 on SKIPPED |
| rupee parse | `minimum=None` | `960000`, `currency=INR` |
| mis-pricing | would earn +20 | ladder reads currency, refuses mismatch |
| `lane` argument | does not exist | required, no default, raises if absent |
| `candidate_facts` | hardcoded, 4 stale claims | reads the profile and the named block |
| `DEFAULT_LANES` | 2 dead lanes | live lanes only, guard test |
| confirmation | any 2xx accepted | allowlist only |
| ledger writers | 2 | 1 |
| `fills` with labels | 2 of 256 | captured at fill time |
| figure-truth green | green on a 6-day-old engine | fresh engine, or gate reports stale |