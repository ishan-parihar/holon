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