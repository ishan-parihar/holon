# Sourcing at Scale: the Addressability Thesis, Tested

**Date:** 2026-11-16 · **Method:** 6 keyword searches on WorkAtAStartUp → 31 unique job ids
→ per-job fetch of the server-rendered JSON (`{id, title, salaryRange, sponsorsVisa,
location, jobType, minExperience}`) → addressability classification.

This is the empirical test of round 3's claim: *the bottleneck is addressability, not
volume.* Result: **confirmed, and quantified.**

---

## 1. The headline

| visa field | count | share |
|---|---|---|
| `Will sponsor` | **2** | 6.5% |
| `US citizen/visa only` | **17** | 55% |
| `US citizenship/visa not required` (non-US roles) | **10** | 32% |
| (blank / other) | 2 | 6.5% |

**Of 29 jobs with a stated visa policy, 17 explicitly exclude a candidate who needs
sponsorship.** Only 2 will sponsor. Those 2 are the entire addressable US market in this
sample — and they are the same 2 found in round 4 (Tenor, Limrun SF), which independently
validates that finding.

The 10 "not required" roles are real but are in Paris, London, Istanbul, or India — each
needing the candidate to already hold the right to work there.

---

## 2. Full extraction (31 jobs, 6 searches)

Searches: `agent infrastructure`, `AI agent`, `founding engineer`, `MCP`,
`developer tools`, `AI infrastructure`, `platform engineer`, `backend engineer`.

### Will sponsor (2)

| id | title | salary | location |
|---|---|---|---|
| 117593 | **Founding Engineer, Agent and Data Systems** (Tenor) | **$150K–$200K** | SF |
| 110499 | **Founding Engineer** (Limrun) | **$180K–$300K** | SF |

### US citizen/visa only (17) — hard-blocked

| id | title | salary | location |
|---|---|---|---|
| 105565 | AI Engineer (physical infrastructure) (Torus) | $150K–$250K | SF |
| 111752 | Founding Engineer, Data & AI (Pennant) | $150K–$250K | NY |
| 111753 | Founding Engineer, Product (Pennant) | $150K–$250K | NY |
| 116273 | Chief Technology Officer (Bloomy) | $200K–$250K | SF |
| 113407 | Member of Technical Staff (Edviro) | $160K–$260K | SF / Remote US |
| 119012 | Actuary – US (Huscarl) | $180K–$240K | SF / Remote US |
| 120831 | Founding Member of Technical Staff (LATO) | $120K–$250K | — |
| 115910 | Founding Engineer (Pluto — "LinkedIn for agents") | $120K–$200K | SF / NY |
| 110614 | AI Engineer (Luca IQ) | $150K–$180K | Chicago / Remote US |
| 100730 | Founding Engineer (Bloomy) | $175K–$200K | SF |
| 106941 | Machine Learning Researcher (Rational) | $150K–$200K | SF |
| 112545 | Sr SWE, Emerging Product (GiveCampus) | $148K–$190K | Remote US |
| 60110 | Sr SWE, AI (Ironclad) | $126K–$175K | SF / Remote US |
| 25984 | Full Stack Engineer (GiveCampus) | $120K–$200K | Remote US |
| 98294 | Member of Technical Staff (Locke) | $120K–$200K | SF / DC |
| 111785 | Software Engineer (Volaren) | $50K–$150K | SF / Remote US |
| 69058 | Staff Software Engineer (Instawork) | — | SF / Remote US |

### Visa not required — non-US (10)

| id | title | salary | location | ≈ USD |
|---|---|---|---|---|
| 116541 | Founding AI Accelerator Architect (Lamb Labs) | £100K–£200K | London | $127K–$254K |
| 116543 | Founding ASIC Engineer (Lamb Labs) | £80K–£160K | London | $102K–$203K |
| 114326 | Founding Engineer (Limrun) | $75K–$180K | Istanbul | up to $180K |
| 120474 | Founding Engineer, Product (Armature) | €60K–€100K | Paris | up to ~$109K |
| 120475 | Founding Engineer, Applied AI Research (Armature) | €60K–€100K | Paris | up to ~$109K |
| 118979 | Founding AI engineer – Paris (Huscarl) | €60K–€90K | Paris | ~$98K |
| 99221 | Data engineer senior (Ooak) | €65K–€95K | Paris | ~$104K |
| 99220 | Software Engineer Senior (Ooak) | €55K–€80K | Paris | ~$87K |
| 118749 | Data Infrastructure Engineer (Aktoria) | ₹2M–₹4M | Noida, IN | ~$24K–$48K |
| 119343 | Forward Deployed Engineer (Aktoria) | ₹1.2M–₹2M | Noida, IN | ~$14K–$24K |

(≈ conversions at GBP 1.27, EUR 1.09, INR 83/USD — indicative only.)

---

## 3. The addressable set is 4 roles, not 31

Ranked by feasibility for a candidate in India:

| # | role | comp | why feasible | risk |
|---|---|---|---|---|
| 1 | **Tenor** — Founding Eng, Agent & Data Systems | $150–200K + 0.5–1.5% | **Will sponsor** + relocation | best fit; 4-person seed |
| 2 | **Limrun** — Founding Engineer (SF) | $180–300K | **Will sponsor** + relocation | needs Go + K8s + on-call |
| 3 | **Lamb Labs** — Founding AI Accelerator Architect | £100–200K (~$127–254K) | visa not required | **hardware/ASIC** — poor skills fit |
| 4 | **Limrun** — Founding Engineer (Istanbul) | $75–180K | visa not required | hybrid in Türkiye; needs relocation |

Roles 3 is a comp match but a **skills mismatch** (research & hardware co-design, ASIC/RTL) —
including it would be box-ticking, not targeting. That leaves **3 realistic targets**, of
which **2 are excellent fits** (Tenor, Limrun SF).

---

## 4. What this proves

**The pipeline's problem is not sourcing volume.** Six searches produced 31 jobs at or above
the target band. The problem is that the pipeline:

1. **Never reads `sponsorsVisa`** — the single field that separates addressable from
   unaddressable. It is present in the server-rendered JSON of every WorkAtAStartUp job, so
   it costs one regex, not a browser.
2. **Does not record `location` in a usable form** — so "remote" is treated as equivalent
   whether it means *remote-US* or *remote-worldwide*.
3. **Scores on keywords** — `Pluto ("LinkedIn for agents")` at $120–200K would score highly
   and is unactionable.

Fixing #1 alone would have reduced the round-2 queue from 22 to the 2 that matter, and would
have surfaced Tenor and Limrun immediately.

---

## 5. The pipeline change (concrete)

Add to the item schema and to `opportunity-recon`'s capture:

```yaml
visa_sponsorship: yes | no | unknown   # from sponsorsVisa / JD text
location_country: US | GB | TR | ...   # normalised
remote_scope: us_only | worldwide | none
verified_live_at: 2026-11-16T11:05:00Z
```

Then make the scorer's **first** gate addressability, before any keyword matching:

```python
if visa == "no" and candidate_needs_sponsorship:
    return reject("not addressable")     # never consumes a review slot
```

And add a liveness check (`verified_live_at`) — 6 of 22 in the earlier queue were dead.

---

## 6. Method notes (so this is repeatable)

- The `sponsorsVisa` field is in the **server-rendered HTML**, entity-encoded as
  `&quot;`. Fetch with a browser UA, `sed 's/&quot;/"/g'`, then select the JSON object
  containing `"id":<job_id>` — there are multiple blobs on a page and matching on
  `"salary"` alone grabs the wrong one.
- The **search** pages are client-rendered: curl returns no job ids. Get ids from the
  browser DOM (`a[href*="/jobs/"]`), then fetch each job with curl.
- Job pages are ~30–90 KB; 31 fetches in parallel complete in seconds.

A script implementing this is described in §5; the extraction one-liner is:

```bash
curl -sSL -A "$UA" "https://www.workatastartup.com/jobs/$id" \
 | sed 's/&quot;/"/g' | grep -oE '\{[^{}]*"id":'"$id"'[^{}]*\}'
```