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
