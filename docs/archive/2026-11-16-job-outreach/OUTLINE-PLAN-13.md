# OUTLINE-PLAN-13 — two market blocks, one scorer, and a classifier that knows which lane it is judging

**Status:** plan only. Nothing here is executed.
**Date:** 2026-11-22
**Predecessor:** `OUTLINE-PLAN-12.md`.

**Chair's ruling this round, verbatim:**
> *"I accept the recommendations for integrating the infrastructure both lanes with a separate tag,
> but the noida lane, but ensure that the classifier for the noida-lane tags have the correct
> relevance finding."*

So: **(a)** both lanes live in one infrastructure with a **separate tag**, and **(b)** the Noida
classifier must reach the **correct relevance finding** — not inherit the international lane's
judgement.

That second clause is the substance of this plan. Everything else follows from it.

---

## The finding that makes this harder than it looks

**The scorer reads exactly TWO fields from the candidate profile.**

`fit.py:1229-1232`, the entire consumption:

```python
cand = spec.get("candidate") or {}
cand_exp = cand.get("experience") or {}
cand_years = cand_exp.get("years_total") or 3
cand_role  = cand_exp.get("current_role") or "independent builder"
```

That is all. And the profile's `target_markets` block — the Chair's own ruling about which markets
matter — **is never read by anything.** `fit.py:1245` returns the message
*"Indian domestic market — hard-excluded per target_markets"* from a **hardcoded** `country == "IN"`
test on the line above. The message cites a source that has no reader.

**Consequence for the Chair's ruling:** amending `candidate-profile.yaml` to carry two market blocks
is necessary and **not sufficient**. The behaviour lives in module constants:

| what | where | kind |
|---|---|---|
| the India exclusion | `fit.py:1244-1245` | hardcoded `country == "IN"` |
| the target-country list | `fit.py:89` `TARGET_COUNTRIES` | module constant |
| the non-target list (contains `"IN"`) | `fit.py:100-103` | module constant |
| the India markers that make `detect_country("Noida…")` return `IN` | `fit.py:111-112` | module constant |
| the comp ladder | `fit.py:1280-1289` | code literals `130000/100000/60000` |
| the hard floor | `fit.py:1353-1358` | code literal with `or 60000` |
| `spec.get("geography")` | `fit.py:1223` | **assigned, never read** |

So the tag must reach the **scorer**, not only the YAML.

---

## The classifier is currently blind to the lane, and stale about the candidate

### It has no market tag at all

`judgement.py:80-89`, `CANDIDATE_FACTS`, is a **hardcoded paragraph**. It says:

> *"3 years in practice … 48 public repositories, 1,190 MCP tools … Open to remote work for
> US/UK/UAE/GE/CA/AU/SG employers; needs visa sponsorship for relocation"*

Measured against the live profile:

| claim | actual | source |
|---|---|---|
| 3 years in practice | **`years_total: 7`** | profile |
| 1,190 MCP tools | **`1,379`** | profile |
| needs visa sponsorship for relocation | **`relocation_ok: false`** (Chair, 2026-11-21) | profile |
| open to US/UK/UAE/GE/CA/AU/SG | **excludes `IN`** — and now a Noida lane contradicts it | profile |

**So the model is judging Noida postings against a paragraph that says the candidate needs a US visa
and has 3 years of experience.** That is the "incorrect relevance finding" the Chair is asking me to
prevent, and it would be wrong on day one.

### And its question is the recruiter's, not the candidate's

`judgement.py:58-63`:

> *"Would a recruiter at this company plausibly take this application to a conversation…"*

That is a **conversion** question, and its own comment says so: *"It asks the RECRUITER's question,
not the candidate's."* It cannot answer *"is this relevant to me"* — which is the Chair's complaint
about irrelevant postings.

### And two of its three lanes are dead

`judgement.py:75` — `DEFAULT_LANES = ("jev", "clef-flash", "span-01-lite")`.

The skill lists both `clef-flash` (429 `insufficient_credits`) and `span-01-lite` (noul-only, 50/day
exhausted) as **REMOVED**. Cached damage: 47 rows judged by `clef-flash`, 10 rows with `lane: null`.

### And it runs after the floor

`rank.py:113-168` drops `fit_score < QUEUE_FLOOR` (40, `rank.py:47`) **before** `use_judgement` is
read at `rank.py:161`. So the model reorders survivors and can never reject.

---

## The design

### 1. One profile, two market blocks, each tagged

Amend `candidate-profile.yaml` so `target_markets` becomes a **list of tagged blocks**, and keep the
existing block as the international one so nothing that reads it today changes meaning:

```yaml
  # Each block is self-contained: its own countries, its own exclusions, its own comp basis.
  # A screen names ONE block. No block inherits from another -- inheritance is how the
  # two lanes would silently cross-contaminate.
  markets:
    - tag: international          # the standing lane; unchanged in substance
      countries: [US, UK, UAE, GE, CA, AU, SG]
      excludes: [IN]
      remote_only: true
      relocation_ok: false
      work_modes: [remote]
      comp:
        currency: USD
        anchor: 140000
        floor: 100000
    - tag: noida                  # Chair 2026-11-22
      countries: [IN]
      cities: [Noida, Greater Noida, Ghaziabad, Gurugram, Faridabad, Delhi,
               Bengaluru, Hyderabad, Pune]
      excludes: []
      remote_only: false
      relocation_ok: true          # domestic NCR only
      work_modes: [onsite, hybrid, remote]
      comp:
        currency: INR
        monthly_floor: 80000       # Chair 2026-11-22
        annual_floor: 960000       # 80000 * 12 = Rs 9.6 LPA
        monthly_anchor: 150000     # Chair 2026-11-22: "anchor is 1.5 INR LPM"
        annual_anchor: 1800000     # 150000 * 12 = Rs 18.0 LPA
        work_week_days: 5          # Chair 2026-11-22: "5 days a week"
```

**Keep `target_markets:` as-is** and add `markets:` beside it. Deleting it would break the one
reader that exists (nothing today) and the tests that assert its shape; adding beside it lets the
migration be verified rather than assumed.

**Law 11:** no host paths in this file beyond what already exists.

### 2. The tag reaches the scorer as a REQUIRED argument

```python
def score_offer(fields, offer_kind, lane: str) -> tuple[int, list[str], list[str]]:
```

**No default.** `score_row` (`fit.py:1503`) and `apply.py` must pass it explicitly. A default is a
cross-contamination path: a caller that forgets the tag silently scores against the international
market, which is exactly how the two lanes would merge without anyone deciding to merge them.

`FIT_SPECS` gains a third key so the spec is chosen by lane, not by offer kind:

```python
FIT_SPECS = {
    "job": ...,          # international, unchanged
    "freelance": ...,
    "noida": ...,        # departments/noida-lane/data/fit-spec.yaml
}
```

### 3. The classifier gets a lane-aware candidate paragraph and a relevance question

**3a. Replace the hardcoded paragraph with a builder that reads the profile and takes the lane.**

`CANDIDATE_FACTS` becomes `candidate_facts(lane: str) -> str`. It reads `years_total`,
`current_role`, `key_projects`, and the **named market block**, and it states the work-mode
constraint for that lane:

- `lane="international"` → remote-only, no relocation, no sponsorship, target markets listed
- `lane="noida"` → NCR, onsite/hybrid/remote all acceptable, ₹ floor stated

**This is the fix for the Chair's clause.** A Noida posting judged against "needs a US visa, 3 years
in practice" would be mis-scored; judged against "7 years, NCR-based, onsite/hybrid/remote, ₹80k/month
floor", it can be scored correctly.

**3b. Ask the candidate's question, and keep the recruiter's as a second axis.**

One `exp-systemone` call, several axes (measured: 4 questions, one request, ~5 s on d3-mini):

| axis | type | what it answers |
|---|---|---|
| `relevance` | noul | is this the candidate's discipline and level? |
| `seniority` | score | too_junior / fit / too_senior against 7 years |
| `work_mode` | choice | does the posting satisfy THIS lane's work-mode rule? |
| `forbidden_claim` | noul | would it force an unsourced claim (LangGraph/AWS/K8s)? |
| `conversion` | noul | the recruiter's question — kept, but no longer alone |

The `work_mode` axis is what makes the two lanes score the same posting differently **and
correctly**: onsite-in-Noida is `relevance=high, work_mode=ok` on the Noida lane and
`work_mode=fail` on the international one. One posting, two lanes, two correct answers.

**3c. Gate on `relevance` BEFORE the floor.** Move the model call ahead of the
`fit_score < QUEUE_FLOOR` drop in `rank.py`, or the model can still only reorder survivors.

**3d. Drop the two dead lanes.** `DEFAULT_LANES` becomes `("jev",)` with the local
`pplx-flash-v13-q4` as documented fallback. Add a guard test asserting every named lane answers all
three question types, so a removed lane cannot come back silently.

### 4. The Noida classifier's thresholds are fit on Noida labels

The skill is explicit: pplx-flash returned 0.2295 where d3-nano returned 0.5777 on an identical
excerpt. A threshold fitted on one lane is noise on another.

So the Noida lane gets **its own** labelled set and its own bars, and the kernel already has the
mechanism: `pass_p_by_model` in `[classifier]`, read by `Decider.pass_bar()`.

**Calibration procedure, per lane:**
1. Capture 60 Noida postings (20 clearly relevant, 20 clearly irrelevant, 20 boundary).
2. Hand-label them. This is the only step that cannot be automated and it is the one that makes the
   bars mean something.
3. Sweep the threshold per lane, record P/R/F1 and ROC-AUC.
4. Set the bar where a **false negative costs 3× a false positive** — the queue is short, a missed
   role is invisible, a junk role is visible.
5. Freeze per `(lane, question)` and record which lane produced each verdict.

Starting anchors from the fleet's measurements on d3-mini — **proposals to fit, not values to ship**:

| axis | reject when | measured separation |
|---|---|---|
| `relevance` | < 0.15 | 0.9879 / 0.6507 / 0.2261 / 0.0005 |
| `work_mode` | != the lane's mode | 0.999 on the one onsite row |
| `forbidden_claim` | > 0.80 | 0.9972 vs ≤ 0.0627 |

### 5. The rupee parser, or none of the above matters

`MONEY_RANGE_RE` and `MONEY_FIGURE_RE` (`fit.py:164-168`) are `$`-anchored. Every rupee string
parses to `minimum=None`, so `smin` is `None`, so **the comp tier and the hard floor are both
skipped** — a ₹9.6L posting is scored as "no comp posted", which the spec deliberately does not
exclude.

`MoneyAmount` is a frozen dataclass at `fit.py:171-186`; adding a `currency` field is a one-line
change. The parser must recognise `₹`, `Rs`, `INR`, `L`, `LPA`, `lakh`, and Indian digit grouping
(`9,60,000`), and normalise monthly↔annual.

**Guard:** `parse_money_amount("₹9.6L - ₹14.4L / yr").minimum == 960000` and `.currency == "INR"`.

**The trap to avoid:** add ₹ to the regex *without* conversion and ₹9,60,000 parses as `960000`,
landing in the `>= 130000` branch — **+20, the top tier, reason string
`"comp band >= $130K ($960000)"`**. A ₹9.6L row would out-score a $140k US row while wearing the
same label. So the currency field is not optional; it is the thing that prevents the mis-pricing.

---

## Corrections adopted after external review (2026-11-22)

The round refuted or qualified four of my own claims. All four verified against the bytes before
adoption:

| # | I claimed | actual | verdict |
|---|---|---|---|
| 1 | "all geography and comp policy is module constants rather than spec reads" | `fit.py:1352-1354` reads `spec.get("package_floor")` → `pkg.get("first_offer_floor_usd")`; 1412-1418 reads `positive_signals` | **REFUTED** — my claim was too strong |
| 2 | reuse `holon/capabilities/decisions.py` | it is 16,463 B in the **kernel** and **absent** from `$HOLON_HOME`; importing from `departments/` crosses the law-10 boundary | **REFUTED** |
| 3 | "adding another would make three" shell-outs | there are already **three**: `inbound_recon.py`, `apply.py`, `judgement.py` | **REFUTED** |
| 4 | keep `target_markets:` beside a new `markets:` | preserves a dead block operators will edit — the decoy pattern | **REFUTED** |

**What survives, and is now the real bottleneck:** the *combination* of (a) a hardcoded
`country == "IN"` return at 1244-1245, (b) `$`-only money parsing so `smin` is `None` and 1354 is
skipped, (c) 2-of-5 token overlap at 1412-1418, and (d) `rank.py` dropping below the floor before
`judgement.py` runs. Any one alone is survivable; together they make the Noida lane impossible and
the international lane noisy.

### Two corrections that change the design

**The Stack B decision client.** Consolidate the three venture-side `decide.py` shell-outs into one
client under `departments/`, with per-lane thresholds and cloud→local fallback. Do **not** import
Stack A's client, and do not build on `[classifier]`, which `holon.toml:168` records as having no
fallback by design.

**Replace `target_markets:`, don't sit beside it.** Update the shape-asserting tests in the same
change.

### Two the review raised that I had not planned at all

**F10 — the Noida lane has no consumer.** Under one shared 1-page CV (Ruling 3 / L4), the *note*
carries the entire Noida differentiation and the ₹1.5 LPM anchor. My 9-step order stopped at
recon/scoring, and the field-sheet mockup in plan 12 hardcodes `140000 USD` / `100000 USD`. Both
need `lane` threaded through.

**F12 — the receipt allowlist.** `probe_confirmation` (`bos_apply.py:417-430`) accepts any 2xx URL,
which is how 21 `ApiSetFormValue` autosaves and 7 Datadog beacons became `submitted`. Restrict it to
an allowlist of submission-mutation endpoints, routing everything else to `needs-human`.

### One arithmetic conflict the review found inside my own pack

I reported "54 rows claim success on evidence that is not a receipt" (141 − 87) in one section and
"37 non-receipts" in another (21+7+3+6). **Both cannot be right.** Recompute from the single ledger
before either number is used again.

## Order

1. **The rupee parser + its guard test.** Nothing about the Noida lane's economics is real until
   money parses.
2. **The Stack B decision client** — one module, cloud→local fallback, per-lane thresholds.
3. **The lane tag through the scorer** (`lane` required, no default).
4. **`markets:` in the profile, replacing `target_markets:`**, tests updated in the same change.
5. **`candidate_facts(lane)`** reading the named block — this is the Chair's clause.
6. **The lane-aware question set**, `work_mode` axis, gate before the floor.
7. **Drop the two dead lanes** + the liveness guard test; invalidate the 47 `clef-flash` rows.
8. **The receipt allowlist** (F12) and the `application_log.append` bypass (L7).
9. **Thread `lane` into the cover note and the field sheet** (F10).
10. **Calibrate the Noida bars** on 60 hand-labelled Noida postings.
11. **The Noida spec and sources** (Cutshort primary, LinkedIn guest JSON, Shine).
12. **`--strict`** on `resume-figure-truth` (carried from plan 11, still open).

---

## What I need from the Chair

1. **60 hand-labelled Noida postings.** Step 7 is the only step that makes the classifier's
   relevance finding *correct* rather than merely present. I can capture the postings; only you can
   say which are worth your time. Budget ~30 minutes.
2. ~~₹80,000/month floor or anchor?~~ **Answered by the Chair 2026-11-22:** floor ₹80,000/mo
   (₹9.6 LPA), anchor ₹1.5 LPM (₹18.0 LPA), 5 days a week.
3. ~~Noida résumé 1 page or 2?~~ **Answered:** one page, reused across both lanes.
4. **G1** still open.