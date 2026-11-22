# CONTEXT PACK — context-pack-2026-11-22-domain-architecture

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-RULINGS

# FILE: research/audits/context-pack-2026-11-22-domain-architecture/RULINGS.md (lines 1,25)

# Chair rulings, 2026-11-22

| # | ruling | consequence |
|---|---|---|
| 1 | **Anchor ₹1.5 LPM, 5 days a week** | ₹150,000/mo = ₹1,800,000/yr = **₹18.0 LPA** anchor. With the ₹80k/mo floor (**₹9.6 LPA**) the Noida band is 9.6→18 LPA, a 1.88x ratio against the international 1.40x. Same shape, different currency. |
| 2 | **One page résumé for everything** | **Deletes the corpus fork.** No `resumes-noida/`, no `RESUME_PAGE_LIMIT=2`, no re-derivation of `page_density.py`'s one-page geometry, no second renderer. |
| 3 | **Reuse the résumé for Noida — "why can't we?"** | **We can, with no blocker.** Measured: contact block already carries an Indian city and an Indian country code; **0/11** variants mention visa, sponsorship or relocation; the only `US` string is *"remote IST, 5-6h US/EU overlap"*, a timezone preference, not a work-authorisation claim. |

## Ruling 3 in full, because it removes work rather than adding it

The 11 variants are keyed by **role family**, and the families are market-neutral (AI infra, platform,
MCP protocol, MCP contract, founding, distributed systems, backend, plus 3 orphans). An Indian
employer reads the same evidence: shipped systems, LOC, test markers, MCP tools.

So the Noida lane needs **no new résumé artefact at all**. It needs:

- the same 11 `.md` files
- the same one-page renderer and the same `ONE_PAGE_LIMIT = 1`
- the same three corpus gates (`resume-figure-truth`, `resume-page-density`, `resume-corpus-agreement`)
- **one thing only**: a lane-appropriate **cover letter / note**, because that is where market
  register differs and where the ₹ anchor is negotiated — never on the CV.

The one arguable edit is *"remote IST, 5-6h US/EU overlap"*, which reads oddly for an onsite Noida
role. It is a preference line, not a constraint, and it is not wrong — but if the Chair wants a Noida
variant of that single line, that is a one-line template change, not a corpus fork.

# SECTION B-ASK

# FILE: research/audits/context-pack-2026-11-22-domain-architecture/ASK.md (lines 1,58)

# ASK — what this round asks

## The operator's words, verbatim

> *"Utilize /context-pack-review to utlilize the hydrogen model for auditing/reviewing the existing
> domain-specific-architecture so that we can find its bottleneck, redundancies, fragmentations, and
> integration gaps for upgrading it, so that it addresses the optimal objective acheivement for the
> career-pipeline effectively."*

## The objective it must achieve

**Land a high-paying job.** International: remote-first, floor $100k, anchor $140k+equity. Noida
(2026-11-22): onsite/hybrid/remote, floor ₹80k/month, anchor ₹1.5 LPM.

Both lanes in one infrastructure with a separate tag.

## What is already settled — do not re-litigate

1. **The three résumé gates are wired and green.** 82 ok / 2 warn / 0 fail on career-pipeline smoke.
2. **The renderer promotes on success.** A failing render writes `<name>.overflow.pdf` and never
   touches the canonical path. Mutation-verified, 5 tests.
3. **The measurement engine is re-runnable** and its output is what the figure-truth gate reads.
4. **`needs-human` routing is correct** for captcha, egress and selector failures. The captcha guard
   deliberately never solves and never bypasses.
5. **One-page résumé, reused across both lanes.** Chair, 2026-11-22.
6. **Rulings 1-3 in `RULINGS.md`.**

## The four things to find

**1. THE BOTTLENECK.** One place that bounds everything above it. A candidate answer: the scorer
consumes two profile fields and hardcodes the geography and comp policy, so no spec file can change
behaviour. Verify or refute, and if there is a worse one, name it.

**2. REDUNDANCIES.** Things that exist twice where one would do. Known instances to check for more
like them: two live density reporters with incompatible schemas (`lint_resumes.py:1161-1210` vs
`page_density.py:441-492`); duplicate venv re-exec; duplicate gate callers with different env
handling; three `decide.py` shell-outs where `holon/capabilities/decisions.py` already exists.
And three **decoys** already found — files that look authoritative and are wired to nothing:
`capabilities/lead-scan/fit-spec.yaml`, the `capabilities/identity/professional/` tree (removed), and
`capabilities/identity/sub-systems/professional/smoke.yaml` (read only by `venture import` as a
template).

**3. FRAGMENTATIONS.** One concept split across N homes. Candidates: the three copies of the salary
floor (`fit-spec.yaml` → `fit.py` literals → `lead-scan/reddit_lead_scan.py:129 FLOOR_YEAR_USD`);
the two résumé ledgers; the field inventory carried as refs in one place and labels in another.

**4. INTEGRATION GAPS.** A producer with no consumer, or a consumer that reads the wrong thing.
Candidates: `relocation_ok`/`sponsorship_ok`/`remote_ok` declared with zero readers; the India
exclusion that cites `target_markets` but reads a constant; `exemption_for` (in the outbound gate)
with no caller outside its own definition; `I-TRACTION.md` generated and read by nothing.

## How to answer

Treat the pack's claims as **CLAIMS TO AUDIT**, not as ground truth. For each finding state:
**Verified** (open the cited file and line), **your finding prompted by mine**, or **not in
evidence**. If a claim here is wrong, say so — three claims in the last round were.

Name file and function for every finding. A finding without a line number is an impression.

# SECTION C-LAW

# FILE: research/audits/context-pack-2026-11-22-domain-architecture/LAW.md (lines 1,45)

# LAW — what any proposal must survive

These are the operator's standing constraints. They are not negotiable by a reviewer and a proposal
that violates one is wrong regardless of its other merits.

## L1 — Acquisition only. No outbound without approval.

No application, message or email reaches an employer without the Chair's explicit approval. The
master switch is `capabilities/crm/_allowlist/outreach.yaml`, `allow_outbound: false`, and it governs
**every** department. Opening it for one lane opens it for all of them.

## L2 — The salary floor does not move without the Chair.

International: **floor $100,000**, **anchor $140,000+equity** (Chair, standing).
Noida: **floor ₹80,000/month = ₹9.6 LPA**, **anchor ₹1.5 LPM = ₹18.0 LPA**, 5 days a week
(Chair, 2026-11-22).

## L3 — Two lanes, one infrastructure, a separate tag.

The Chair's ruling: both lanes integrate with a **separate tag**, and the Noida lane's classifier must
reach the **correct relevance finding** — not inherit the international lane's judgement.

## L4 — One page résumé, reused across both lanes.

Chair, 2026-11-22. No second corpus, no second page limit.

## L5 — Every outreach message is grounded in per-target research.

Each outreach requires a separate research agent deployment; message synthesis happens only after that
context exists.

## L6 — Two stacks, never one system (kernel AGENTS.md law 10).

The Holon kernel is stack A. The Chair's production venture runtime is stack B. A finding about one is
never evidence about the other.

## L7 — One writer per database (kernel law 3).

Measured live violation: `departments/career-pipeline/scripts/bos_apply.py:1319-1321` writes the
application ledger directly with `open(APPS_LOG, "a")`, bypassing `application_log.append`. **164
ledger rows lack a `schema` key** as a result.

## L8 — No instance specifics in the repo (kernel law 11).

Hosts, paths, chat ids and keys live in `$HOLON_HOME`, never in code or docs.

# SECTION D-STATE

# FILE: docs/design/2026-11-16-job-outreach/OUTLINE-PLAN-13.md (lines 1,270)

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
        monthly_floor: 80000
        annual_floor: 960000       # 80000 * 12 -- the same floor, written out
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

## Order

1. **The rupee parser + its guard test.** Nothing about the Noida lane's economics is real until
   money parses.
2. **The lane tag through the scorer** (`lane` required, `FIT_SPECS["noida"]`, spec selection).
3. **The two market blocks in the profile**, with the existing block preserved.
4. **`candidate_facts(lane)`** reading the named block — this is the Chair's clause.
5. **The lane-aware question set**, `work_mode` axis, gate before the floor.
6. **Drop the two dead lanes** + the guard test.
7. **Calibrate the Noida bars** on 60 hand-labelled Noida postings.
8. **The Noida spec and sources** (Cutshort primary, LinkedIn guest JSON, Shine).
9. **`--strict`** on `resume-figure-truth` (carried from plan 11, still open).

---

## What I need from the Chair

1. **60 hand-labelled Noida postings.** Step 7 is the only step that makes the classifier's
   relevance finding *correct* rather than merely present. I can capture the postings; only you can
   say which are worth your time. Budget ~30 minutes.
2. **₹80,000/month — floor, or floor plus anchor?** The international shape is floor $100k / anchor
   $140k. If Noida mirrors it, name the anchor.
3. **Noida résumé: 1 page or 2?** The renderer hard-enforces `ONE_PAGE_LIMIT = 1`
   (`render_resume.py:26`).
4. **G1** still open.

# SECTION E-PILLARS

# FILE: research/audits/context-pack-2026-11-22-domain-architecture/MEASURED.md (lines 1,102)

# MEASURED — the two pillars, with owners and evidence class

Everything here was measured on 2026-11-21/22 against live bytes. Each claim carries the file and
line that settles it. `[LIVE]` = read from the running system; `[CODE]` = read from source.

## Pillar 1 — the scorer consumes TWO profile fields and nothing else

`departments/opportunity-recon/core/fit.py:1229-1232` `[CODE]` — the entire candidate consumption:

```python
cand      = spec.get("candidate") or {}
cand_exp  = cand.get("experience") or {}
cand_years = cand_exp.get("years_total") or 3
cand_role  = cand_exp.get("current_role") or "independent builder"
```

**The profile's `target_markets` block has zero readers.** `[LIVE]` — `grep -rn target_markets` across
`departments/` and `capabilities/` returns only `fit.py:1245`, which is a **message string**, not a read:

```python
if country == "IN":
    return 0, [], ["Indian domestic market — hard-excluded per target_markets"]
```

The rule is a **hardcoded country test** on the line above. The message cites a source with no reader.

The whole geography policy is module constants, not spec reads `[CODE]`:

| what | where |
|---|---|
| India exclusion | `fit.py:1244-1245` |
| `TARGET_COUNTRIES` | `fit.py:89` |
| `NON_TARGET_COUNTRIES` (contains `"IN"`) | `fit.py:100-103` |
| `INDIA_MARKERS` (makes `detect_country("Noida…")` → `IN`) | `fit.py:111-112` |
| comp ladder `130000/100000/60000` | `fit.py:1280-1289` |
| hard floor with `or 60000` | `fit.py:1353-1358` |
| `spec.get("geography")` | `fit.py:1223` — **assigned, never read** |

## Pillar 2 — the classifier's candidate paragraph is hardcoded and stale

`departments/opportunity-recon/core/judgement.py:80-89` `[CODE]` — `CANDIDATE_FACTS`, verbatim:

| claim in the paragraph | live value | owner |
|---|---|---|
| "3 years in practice" | `years_total: 7` | `candidate-profile.yaml` |
| "1,190 MCP tools" | `1,379` | `candidate-profile.yaml` |
| "needs visa sponsorship for relocation" | `relocation_ok: false` (Chair, 2026-11-21) | `candidate-profile.yaml` |
| "Open to remote work for US/UK/UAE/GE/CA/AU/SG" | and `excludes: [IN]` | `candidate-profile.yaml` |

**It carries no market tag at all.** A Noida posting would be judged against a paragraph saying the
candidate needs a US visa and has 3 years of experience.

Its question is the recruiter's, not the candidate's — `judgement.py:58-63`, whose own comment says:
*"It asks the RECRUITER's question, not the candidate's."*

And `judgement.py:75` `DEFAULT_LANES = ("jev", "clef-flash", "span-01-lite")` names **two lanes the
decision-models skill lists as REMOVED** (`clef-flash`: 429 insufficient_credits; `span-01-lite`:
noul-only, 50/day exhausted). `[LIVE]` — 47 cached rows in `data/judgement.json` were judged by
`clef-flash`; 10 carry `lane: null`.

## The money parser cannot read rupees

`fit.py:164-168` `[CODE]` — `MONEY_RANGE_RE` and `MONEY_FIGURE_RE` are both `$`-anchored.
`[LIVE]` — measured through the real parser:

| input | parsed |
|---|---|
| `₹9.6L - ₹14.4L / yr` | `minimum=None` |
| `₹9,60,000 - ₹14,40,000 per year` | `minimum=None` |
| `₹80,000 / month` | `minimum=None unit='monthly'` |
| `INR 1200000 per year` | `minimum=None` |
| `$120,000 - $160,000` | `minimum=120000` |

Consequence at `fit.py:1278-1279`: `smin` is `None`, so **both** the comp tier (`:1280`) and the hard
floor (`:1353`) are skipped. A ₹9.6 LPA posting is scored as "no comp posted", which the spec
deliberately does not exclude.

**The trap if this is fixed naively:** add ₹ to the regex without conversion and ₹9,60,000 parses as
`960000`, landing in the `>= 130000` branch — **+20, the top tier**, with the reason string
`"comp band >= $130K ($960000)"`. A ₹9.6 LPA row would out-score a $140k US row wearing the same label.

## The gates exist and now run

`[LIVE]` — `holon.toml [smoke.dept.career-pipeline]` carries 32 checks, including
`resume-corpus-agreement`, `resume-figure-truth`, `resume-page-density`. Smoke: **82 ok / 2 warn / 0
fail**. The last two were wired on 2026-11-21; before that the three résumé gates (59.8 KB, 10.9 KB,
22.2 KB of code) ran only when a human typed the command.

## The ledger's real confirmation count

`[LIVE]` — of 124 ashby rows with `status: "submitted"`, classified by what `confirmation` contains:

| kind | rows |
|---|---|
| `ApiSubmit…` / `FormSubmitSuccess` — a real submit mutation | **87** |
| `op=ApiSetFormValue` only — a **field autosave**, not a submission | **21** |
| Datadog RUM beacon (`browser-intake-datadoghq.com`) | 7 |
| empty | 3 |
| other | 6 |

**54 rows claim success on evidence that is not a receipt.** `probe_confirmation`
(`bos_apply.py:417-430`) accepts any 2xx URL, and the RUM beacon fires on every page.

# SECTION F-ARCH

# FILE: docs/design/2026-11-16-job-outreach/OUTLINE-PLAN-12.md (lines 1,461)

# OUTLINE-PLAN-12 — the Noida lane, the manual-fallback mail, and grounded recon

**Status:** plan only. Nothing here is executed.
**Date:** 2026-11-22
**Predecessor:** `OUTLINE-PLAN-11.md`. Its P-1a (`--strict`) is still open and is now **item 0**
here, because two of the three items below depend on a green that means something.

Three operator requests this round:

1. **What are the captcha issues, and how do we stop them hurting auto-applies?** Plus: a form
   that cannot be filled must fall through to a manual pipeline, and **the mail must carry an
   attachment listing the form's fields** so the operator can copy/paste them.
2. **Ground recon in the current strategy through `/decision-models`**, so recon stops returning
   irrelevant postings.
3. **A parallel Noida lane** — on-site, hybrid or remote, above ₹80,000/month — architected as a
   separate system, not a branch of the international remote lane.

---

## Item 0 — `--strict`, still, and now load-bearing

`resume-figure-truth` exits **0** when figure truth is `SKIPPED`. Measured again today: 5 repos had
moved since the engine ran, so the gate checked nothing and reported green.

Two items below add more checks. If a green can mean "I did not look", every new check inherits the
defect. `--strict` first.

---

## 1. The captcha question

### What it actually is

Not a bug. `bos_apply.py:1032`:

> `# The captcha guard — detect, route to a human, never solve and never bypass.`

`route_captcha()` (1057-1078) detects reCAPTCHA / hCaptcha / Turnstile, captures a screenshot,
sets `status=needs-human` with `control="captcha"`, and **returns so the rest of the wave
continues**. Solving or bypassing is deliberately absent. That is a legal and ethical stance, not
an oversight, and this plan does not propose changing it.

### Why it looked like the main blocker, and is not

Today's live run stopped at `stage: captcha` on Crogl. But across 36 `needs-human` rows:

| reason | rows |
|---|---|
| `CLICKED_NO_XHR` | **15** |
| `AX_CLICK_FAILED` | 5 |
| `UNKNOWN_RESP` | 4 |
| `[UNTRUSTED_PAGE_CONTENT` (nonce text, no verdict) | 4 |
| `ashby egress on flagged datacenter IP` | 2 |
| captcha | 2 |
| `evaluate failed: CDP request timed out` | 1 |
| AI-acknowledgment gate | 1 |
| blank (migrated legacy) | 2 |

**Captcha is not the dominant failure. `CLICKED_NO_XHR` is.**

### The mechanism, traced

`bos_apply.py:500-530` `interpret_verdict(entries)` returns `"CLICKED_NO_XHR"` at line 512 when the
recorder buffer is **empty**. The recorder (439-476) wraps `fetch()` and `XMLHttpRequest.send()` and
only counts a hit when the URL matches `/submitApplication|SubmitSingleApplicationFormAction/i`.

So `CLICKED_NO_XHR` means three things were true together:

1. no matching XHR fired within the 30 s poll (554-559)
2. the page showed no success indicator
3. no validation errors were visible

`resolve_empty_recorder()` (585-600) then calls `probe_post_submit_state()`: a success page becomes
`CONFIRMED`, visible validation becomes `VALIDATION_BLOCKED`, and **everything else falls through to
`CLICKED_NO_XHR`** (600). The driver routes that to `needs-human` (1708-1716), so the wave continues.

**The dominant root cause is an unfilled required field or a stale submit-button ref** -- the code's
own note at 590 says a post-upload re-render invalidates refs. That is why `AX_CLICK_FAILED: Unknown
ref e25; take a new snapshot` (ledger line 135) appears alongside it: same family, different symptom.

This is not "the click did nothing". It is **"we cannot tell whether the click did anything"**, which
is precisely the question G6 asks -- except it happens routinely.

Meanwhile **141 rows say `submitted`, 137 with a confirmation** -- but **7 of those 137 are
false positives**: their `confirmation` is an `API 202 confirmed: https://browser-intake-datadoghq.com/api/v2/replay?...`
analytics beacon, not a receipt. **130 are real.** Earliest: 2026-08-15. The pipeline has worked;
something changed. `ashby egress on flagged datacenter IP` is the lead.

That is the fourth instance of one shape in this programme: a check that reads the wrong signal and
reports success. Density measured the wrong thing. Figure truth skipped and reported green. The
salary floor cannot read INR and reports no-floor. And now a confirmation check that accepts a
web-analytics POST as proof an employer received an application.

### How captchas stop hurting auto-applies — already correct, needs one thing

The routing is right: detect → screenshot → `needs-human` → continue the wave. What is missing is
**the handoff**, which is request 1's second half.

---

## 2. The manual-fallback mail

### The requirement, verbatim

> *"If a form is not being able to be filled through it, then we need to move it into the later
> pipeline where the user can do things manually, but for that, the mail must have an attachment
> regarding the fields in these forms, so that the user can copy/paste them."*

### What already exists (measured, not assumed)

| piece | state |
|---|---|
| the routed row | `apply_guards.needs_human_fields()` (340-367) already emits `status`, `ats`, `url`, `reason`, `control`, `screenshot` |
| the status vocabulary | `application_log.NEEDS_HUMAN` = `"needs-human"`, defined as *"a human must finish it (captcha, login, gated)"* — **no vocab change needed** |
| an email transport | `capabilities/infra/sub-systems/communication/scripts/gmail_ops.py` |
| **attachment support** | **SOLVED, and not where I looked.** `gmail_ops` has none -- but `gog gmail send --attach=<path>` does (verified: the flag is in `gog gmail send --help`), and `daily_apply_digest.py:449` already uses it. Its own docstring calls it the *"sanctioned self-digest channel"* |
| **self-send** | **NOT A BLOCKER.** The AD-012 veto is on `gmail_ops.send`, not on the sanctioned digest channel. I reported this as a blocker; it is not one |
| **the field inventory** | **REF-ONLY, and therefore useless in a mail.** 61 rows carry a `fills` list, but **254 of 256 entries are `{"ref": "e9", "value": "..."}` with no `label`.** A sheet reading `e9: Ishan Parihar` tells the operator nothing. `_append_unified_log` (711-717) already knows this -- its own comment says *"Field NAMES, not page refs: a log line reading 'fields filled: e12, e8' cannot be reviewed"* -- and falls back to the bare ref when no label exists |
| **the gog environment** | **the real constraint.** `daily_apply_digest._bootstrap_env()` (79-105) exists because a minimal env breaks gog: it needs `HOME`, `XDG_CONFIG_HOME`, and `GOG_KEYRING_PASSWORD` (read from `~/organism/.env`, never logged). Any caller must bootstrap the same way |

### The design, and the one decision it forces

The attachment is a **field sheet**: every field the form asked for, what the system would have put
in it, and a blank for anything it could not fill. Plain text, because it must be copy-pasteable on
a phone.

```
APPLICATION  Crogl, Inc. — AI Engineer
URL          https://jobs.ashbyhq.com/crogl/86816f2a-.../application
STATUS       needs-human (captcha)   ← why the system stopped
RÉSUMÉ       AI_INFRASTRUCTURE_ENGINEER.pdf   (attached)

FIELDS THIS FORM ASKED FOR
------------------------------------------
First name            Ishan
Last name             Parihar
Email                 <on file>
Phone                 <on file>
Location              Noida, India
LinkedIn              <on file>
GitHub                <on file>
Website               designaesthetics.co.in
Resume                [attach AI_INFRASTRUCTURE_ENGINEER.pdf]
Cover letter          [paste from .../cover-letters/crogl.md]
Work authorisation    [ASK — not in the profile]
Visa sponsorship      No
Salary expectation    [ASK — anchor 140000 USD, floor 100000 USD]
How did you hear...   [ASK — never fabricated; the gate refuses to guess]

NOT ANSWERED BY THE SYSTEM (3)
------------------------------------------
work_authorisation, salary_expectation, referral_source
```

Three properties make it useful rather than decorative:

1. **It names what the system does NOT know.** The existing warning is already explicit —
   *"'how did you hear about this role?' is LEFT BLANK — the application source is unknown. The
   source is never fabricated."* The sheet inherits that honesty instead of inventing answers.
2. **It attaches the résumé it would have uploaded**, so the human does not go looking for it.
3. **It carries the reason it stopped**, so the operator knows whether to expect a captcha, a
   login wall, or a broken selector.

### The gate question — answered by precedent

`capabilities/crm/_allowlist/outreach.yaml` already exempts `daily_apply_digest`:

> *"A digest of the day's pipeline sent to the OPERATOR (the account owner), not to an employer.
> Not outreach: the recipient is the operator themselves."*

And `outbound_gate.py:443`:

> *"An exemption names a CALLER, never a recipient: the sending unit is what is trusted."*

So the fallback mail **fits the existing precedent exactly** and needs an exemption naming its
sender, not a gate opening. **This does not require `allow_outbound: true`.** That matters: the
master switch stays closed.

### Two defects this leaves unresolved, both mine to fix

**2.0a. A confirmation check that accepts an analytics beacon.** 7 rows read
`confirmation: "API 202 confirmed: https://browser-intake-datadoghq.com/api/v2/replay?..."` and were
written `submitted`. A Datadog replay POST is a web-analytics call, not a receipt. This is the fourth
instance of one shape in this programme -- a check reading the wrong signal and reporting success --
and it is now load-bearing: `application_log.append` was hardened this session to require a
confirmation on `submitted`, and **it accepted a beacon as one.** The guard needs to reject a
confirmation whose only content is a telemetry endpoint.

**2.0b. The field inventory carries no labels.** 254 of 256 `fills` entries are ref-only, so a field
sheet built from them would read `e9: Ishan Parihar`. The fix is at the source: capture the label
when the fill happens, not when the ledger row is written. (Rewriting the 61 existing rows is not an
option -- append-only.)

### What must be built

| # | work | notes |
|---|---|---|
| 2a | **nothing** -- `gog gmail send --attach` exists | dropped. The capability was there; I had looked only at `gmail_ops` |
| 2b | **nothing** -- use the sanctioned self-digest channel | dropped. `gmail_ops`' AD-012 veto does not apply to the digest channel, and no new exemption on that path is needed |
| 2b' | reuse `_bootstrap_env()` | gog needs `HOME`, `XDG_CONFIG_HOME`, `GOG_KEYRING_PASSWORD`. Extract it from `daily_apply_digest` rather than writing a second copy |
| 2c | the field-sheet builder | takes a routed row + the detected fields, emits the text above |
| 2d | wire it into `route_captcha()` and the other `needs-human` paths | one call, after the row is written |
| 2e | an allowlist exemption entry naming the sender | gate stays closed |

**Law 3 check:** `application_log.py` remains the only writer of the ledger. The mail is a
*reader* of a routed row. No second writer is introduced.

---

## 3. Grounded recon through `/decision-models`

### The complaint, verbatim

> *"ensure that the latest recon mechanism is grounded in our latest strategy through the
> /decision-models so that all the recon is relevant and not irrelevant bullshit."*

### What recon does today — I was wrong, and the truth is worse

**A decision model IS already wired in.** `core/judgement.py` shells out to `decide.py` (line 47),
default model **`jev`** (65), across lanes `("jev","clef-flash","span-01-lite")` (75).

**But it is a tie-breaker only.** `rank.py:113-168` gates on `fit_score < QUEUE_FLOOR` (40,
`rank.py:47`) *before* any model is consulted, and `_judged_sort_key` (221-232) only reorders inside
the deterministic band. The model answers *"would a recruiter take this call"* — it **cannot reject
an irrelevant posting.** That is exactly the operator's complaint, and the model is already there.

### The actual mechanism manufacturing the junk

`fit.py:1412-1418` matches the spec's `positive_signals` with:

```python
sum(1 for t in toks if t in text) >= max(1, len(toks) // 2)
```

A **2-of-5 token overlap on a ~6,000-character blob.** Verified live by the fleet:
*"Entry Level Scheduling & Coordinating Reservations Online"* scores **68 and routes**, on
`['culture','process']`, `['hiring','cadence','roles']`, `['remote','culture']`. *"Product Marketing
Intern"* scores 54 and routes. Both descriptions are largely remoteok.com page chrome.

The queue right now holds `Sr REACT NATIVE`, `Entry Level Scheduling…`, `Founding Growth Designer`,
`Associate Data Scientist` — and their `text` fields are **0-10 characters**, so the descriptions
were never even fetched.

### Two Chair constraints are declared and read by NOTHING

    relocation_ok   -> 0 hits in opportunity-recon/core/*.py
    sponsorship_ok  -> 0 hits in opportunity-recon/core/*.py
    (0 hits across departments/ and capabilities/, excluding tests)

So `relocation_ok: false` and `sponsorship_ok: false` are dead letters. Two rows score **100** and
route to career-pipeline with `remote_policy=onsite` in San Francisco — a remote-only,
no-relocation candidate being routed onsite SF roles.

(The decoy `capabilities/lead-scan/fit-spec.yaml` is still a decoy, read by nothing.)

### The service is real and callable

The skill at `~/.agents/skills/decision-models/` is the authority. Client:
`scripts/decide.py`. Three question types — `noul` (yes/no + probability), `choice` (pick one of
N), `score` (ordered levels).

Four constraints that shape the design:

1. **Local lanes have a ~1,530-token state budget** (~1,900 chars of prose). This is the *server's*
   fit target, not the model's window. A job description runs 3,000-8,000 chars.
2. **`exp-systemone` accepts several questions per call** — a multi-axis classification costs the
   same as one axis.
3. **Cloud lanes rate-limit per model**, not per key. `pplx-decider-v1.3` is top of the board
   (0.738), free, 50/day of its own.
4. **Local lanes run serially** (`OLLAMA_MAX_LOADED_MODELS=1`, ~40 s cold load each). No local
   fan-out.

### The design

**State strategy — corrected by measurement.** The ~1,530-token budget is a **LOCAL lane**
constraint, not a service-wide one. Measured: **`pplx-decider-v1.3` accepted a 7,001-character /
1,535-token state, cost 0, in 965 ms.** A 4,000-char state on d3-mini fails in 23 ms.

| state length | lane | why |
|---|---|---|
| any length up to ~7,000 chars | **cloud `pplx-decider-v1.3`** | measured taking the whole posting; free; 965 ms |
| ≤ 1,500 chars | a local lane (`d3-mini`, 0.641) | no quota, no network — for a cheap digest |
| beyond the cloud lane's reach | truncate with a marker, then cloud | never silently drop the tail |

**Do not summarise first.** My earlier routing sent long postings through a summariser to fit a
local budget. That was solving a constraint the cloud lane does not have, and summarising a job
description is exactly how the requirements that matter get dropped.

**The question set** — one `exp-systemone` call, four axes:

```json
{
  "state": "<posting, truncated to budget>",
  "questions": {
    "relevance": {"type": "noul",
      "instructions": "Is this role a fit for a backend/infrastructure/systems engineer with 7 years experience whose portfolio is Rust, Python and TypeScript systems, and who leads with systems design rather than framework depth?"},
    "seniority": {"type": "choice",
      "instructions": "Which seniority band does this role sit in?",
      "criteria": {"junior": "0-2 years expected",
                   "mid": "3-5 years expected",
                   "senior": "6-9 years expected",
                   "staff": "10+ years or explicit staff/principal scope",
                   "exec": "director and above"}},
    "forbidden": {"type": "noul",
      "instructions": "Does this posting REQUIRE production depth in LangGraph, AWS or Kubernetes that the candidate would have to claim without evidence? The candidate's own archetype file forbids asserting those."},
    "comp": {"type": "noul",
      "instructions": "Does this posting admit compensation at or above 140000 USD per year, or is it silent about compensation?"}
  }
}
```

The `forbidden` axis is the one that operationalises the archetype file's own `forbidden` block
instead of leaving it as prose nobody reads.

**Gate BEFORE the floor, not after.** This is the change that fixes the complaint. Today
`rank.py:113-168` drops anything under `fit_score < 40` before the model is consulted, so the model
only ever reorders survivors. The `relevance` noul must run first and be able to **reject**.

**Thresholds must be calibrated per lane.** The skill is explicit: pplx-flash returned 0.2295 where
d3-nano returned 0.5777 on an identical excerpt. A threshold fitted on one lane is noise on
another. So: fit on this host's own labelled postings, record which lane produced each verdict, and
never compare across lanes.

**Measured anchors on d3-mini** (so thresholds can be fit rather than guessed): relevance
scored **0.9879 / 0.6507 / 0.2261 / 0.0005** across four postings from clearly-relevant to junk;
forbidden-claims scored **0.9972** on a K8s+AWS+LangGraph+12-year must-have against **0.0627** max
on clean rows. Well separated.

One 4-question `exp-systemone` call scored Tenor (relevance **0.988**, remote_fit
`onsite_relocation` 0.999) against the reservations row (relevance **0.0005**) — where the rule
scorer said 100 vs 68.

**Recording.** A verdict is auditable only if it is written down. One JSONL row per scored posting:
`{posting_id, url, lane, model, at, answers{}, threshold, verdict, state_chars, truncated}`.

**Fallback when every lane is down.** Recon must not silently pass everything — that is the
figure-truth defect again. A dead scorer must **skip the relevance filter and say so loudly**, or
queue the posting as unscored. Never a silent pass.

### Reuse before building — and note there would be a THIRD shell-out

`judgement.py` already shells out to `decide.py`. Adding another would make three.

`holon/capabilities/decisions.py` exists (309 lines) and is the kernel's own decision-model client.
`[classifier]` is configured at `holon.toml:32` and **`pass_p_by_model` is already present** — the
per-lane threshold plumbing this needs is built.
`[classifier]` is configured in `holon.toml`, with a recorded warning at line 168 that the lane is
"a single local model with no fallback by design: if Ollama is down every decision the kernel asks
for stops rather than degrading, and nothing else notices".

**Prefer extending that client over shelling out to `decide.py`.** A second integration is a second
thing to drift.

---

## 4. The Noida lane

### The requirement, verbatim

> *"a parallel lane of getting jobs in Noida, where I live, which can be on-site, hybrid or remote,
> and with any package above 80k/month... architected as a parallel system than the main
> international remote job."*

### The blocker I measured before designing anything

**`parse_money_amount` (`opportunity-recon/core/fit.py:523`) cannot read Indian formats.**

| input | parsed |
|---|---|
| `Rs 80,000 per month` | `minimum=None unit='monthly' missing=True` |
| `₹1200000 per annum` | `minimum=None missing=True` |
| `9,60,000 per annum` (lakh grouping) | `minimum=None missing=True` |
| `USD 140,000 per year` | `minimum=140000 missing=False` |
| `$140,000` | `minimum=140000 missing=False` |

Only `$`/`USD` parse. **Every Noida posting returns `missing=True`.**

### Why that is worse than a wrong number

`fit.py:1354` gates only when a number exists:

```python
if (offer_kind == "job" and pkg.get("hard_filter")
        and smin and smin < (pkg.get("first_offer_floor_usd") or 60000)):
```

`smin` is `None`, so the condition short-circuits and **the floor gate is skipped**. A ₹9.6L
posting — roughly **$11.5k/yr**, an order of magnitude under the $100k floor — passes the
international lane's hard filter vacuously.

The failure is not "Indian salaries are scored against a dollar floor". It is **"Indian salaries
are invisible, and invisible comp passes every floor."** Same fail-open shape as the density gate
and the figure-truth skip.

### The two markets must never share a number

₹80,000/month = ₹9.6L/yr ≈ **$11.5k/yr**. The international anchor is **$140k**, floor **$100k**.
Those are different markets with different economics, and pretending otherwise would be the worst
possible outcome. The collision points:

| where | what |
|---|---|
| `fit.py:1354` | `first_offer_floor_usd` compared against a currency-blind parse |
| `fit.py:1281-1290` | scoring tiers `>= 130000`, `>= 100000`, `>= 60000`, with `$` baked into the reason strings |

### What the lane needs, in dependency order

**4a — a parser that reads money properly.** `Rs`/`₹`/`Rs.`/`INR`, lakh digit grouping
(`9,60,000`), and monthly↔annual normalisation. **It must return a currency field**, so a
threshold can refuse a foreign-currency row rather than compare across currencies.

**4b — its own spec.** A Noida fit spec with an INR floor, its own `work_modes` (on-site, hybrid,
remote all acceptable — the inverse of the international lane's `relocation_ok: false`), and its
own résumé variants.

**4c — its own sources.** To verify, not assume. Candidates: LinkedIn (auth-walled), Naukri,
Instahyre, Cutshort, Wellfound, YC's board, company career pages. Each needs a keyless-reachability
check before it goes in the roster.

**4d — isolation.** See the table below.

**4e — the résumé question.** Indian CVs conventionally carry a photo, date of birth and a
declaration line, and often run two pages. The renderer **enforces one page**
(`ONE_PAGE_LIMIT = 1`). If the Noida lane needs two, that limit must become per-lane — and it must
not change the international lane's.

### Isolation: share or fork

| resource | verdict | reason |
|---|---|---|
| the fit spec | **FORK** | different currency, different work modes, different floors |
| the salary parser | **FORK then share** | fix it once with a currency field, then both lanes use it |
| the résumé corpus | **FORK** | Indian format differs |
| the one-page limit | **FORK** | per-spec, or Noida gets two pages |
| the application ledger | **SHARE, carefully** | law 3 says one writer; both lanes writing one log is fine *if* `application_log.py` stays the sole writer. Add a `lane` field |
| the outbound allowlist | **SHARE** | one master switch for every department, by design and by that file's own comments |
| the recon queue | **FORK** | different sources, different filters |
| smoke + schedule | **FORK** | separate checks, separate cadence |

### Build order

1. **4a** the parser. Nothing else can be measured until money parses.
2. **Item 0** (`--strict`), because 4a needs a green that means something.
3. **4b** the spec.
4. **4c** verify sources, then the roster.
5. **4d/4e** isolation and the résumé question.

---

## What I need from the Chair

1. **The self-send exemption** (2b) — the fallback mail is *to you*, and `gmail_ops` vetoes
   self-send by design (AD-012). I need your explicit approval for one named caller. **This does not
   open the outbound gate.**
2. **The résumé length ruling** (4e) — one page for both lanes, or two pages for Noida?
3. **Confirmation that ₹80k/month is a floor, not a target** — same shape as the international
   `$100k` floor, with the anchor above it. What is the Noida anchor?
4. **G1** is still open — it needs a target without a captcha, or your call to let me diagnose
   `CLICKED_NO_XHR` first.

Everything else is mine.
