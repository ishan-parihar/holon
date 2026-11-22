# Live Verification of the 22-Item Ready Queue

**Date:** 2026-11-16 · **Method:** HTTP fetch of every URL, title + location + sponsorship
+ apply-path extracted from the real page (no HEAD-only, no status-code-only).
**Verdict: my round-2 claim of "22 ready to apply" was wrong in an important way. They are
real, but almost none of them are addressable from India.**

---

## 1. What I verified and how

Round 2 said 22 items were "ready to apply now" based on KB fields alone
(`status=new` + draft + `match_score ≥ 70`). I never checked whether the postings were
still open, or whether a candidate in India can actually take them.

Method: for each URL, fetch with a browser user-agent, extract the `<title>`, the job
location, any sponsorship statement, and whether an apply path exists.

Two traps this avoided:
- **LinkedIn returns HTTP 200 for expired jobs** — it redirects to a generic
  `?trk=expired_jd_redirect` page. Status-code-only checking would have counted dead
  postings as live.
- **WorkAtAStartUp returns 406** unless given full browser headers. That is header
  negotiation, not a dead page — all three returned correct titles once headers were right.

---

## 2. Results: 16 live, 6 dead

| score | company | title | location | live? |
|---|---|---|---|---|
| 100 | **Tenor** | Founding Engineer, Agent and Data Systems | SF · **$150–200k + 0.5–1.5% equity · relocation + US visa sponsorship** | ✅ |
| 100 | Harnham | Senior AI Engineer | United States | ✅ |
| 100 | Limrun | Founding Engineer | SF · relocation support | ✅ |
| 93 | WorkOS | Applied AI Engineer | SF / US | ✅ |
| 93 | Nexus Black | AI Engineer (US) | United States | ✅ |
| 93 | ServiceNow | Sr Staff SWE, Agentic Systems | — | ❌ 404 |
| 93 | People In AI | Software Engineer, AI Agents | — | ❌ expired → generic page |
| 89 | Motion Recruitment | Sr Gen AI Engineer – 100% remote | United States | ✅ |
| 85 | AI Technology Partners | Sr AI Engineer, Agentic Systems | United States | ✅ |
| 85 | Linro | Forward Deployed Engineer | Remote Germany/Hungary | ❌ 410 |
| 83 | ServiceNow | FDE – Applied AI | — | ❌ 404 |
| 83 | Realtor.com | Staff SWE, Edge and API Security | Austin, TX | ✅ |
| 80 | Provectus | Fwd Deployed AI Architect (GenAI, AWS) | NYC metro | ✅ |
| 80 | Anthropic | Applied AI Engineer, Beneficial Deployments | SF · has sponsorship field | ✅ |
| 79 | TRM Labs | Agent Engineer – US Remote | United States | ✅ |
| 77 | Crogl | AI Engineer | United States | ✅ |
| 76 | UMATR | Sr AI Architect (Remote) | Texas, US | ✅ |
| 76 | Limrun | Developer Relations Engineer | SF | ✅ |
| 75 | Tavily | — | — | ❌ greenhouse 404 |
| 75 | Linro | Forward Deployed Engineer | — | ❌ `apply: false` |
| 75 | ElevenLabs | — | — | ❌ ashby 404 |
| 70 | Anthropic | Staff RE, Multi-Agent Scaling | SF | ✅ |

**16 live · 6 dead (27% dead-link rate).** The KB has no liveness field at all, so
more than a quarter of the queue is stale by the time it is worked.

---

## 3. The finding that changes the strategy

**Every live posting is in the United States.**

Locations found: United States ×8, San Francisco ×4, Austin TX, NYC metro, Texas.
Not one is in the UK, Germany, Netherlands, or anywhere that would hire a candidate
physically in India without a visa.

The candidate profile states:

```yaml
work_authorization_us: false
work_authorization_eu: false
work_authorization_uk: false
...
remote_only: true
visa_sponsorship_relocation: true
```

So of the 16 live roles:

| category | count | addressable? |
|---|---|---|
| US + **explicit visa sponsorship** | **1** (Tenor) | ✅ yes |
| US + relocation support mentioned | 2 (Limrun, Anthropic) | ⚠️ maybe |
| US-only, no sponsorship mention | 13 | ❌ no |

**One role in the entire ready queue is addressable today: Tenor, at $150–200k + equity.**

That is above the $100k objective, in the right specialism (Agent and Data Systems,
founding engineer), with sponsorship — and it has had a tailored draft sitting unsent
since 2026-11-07.

---

## 4. Why this is the most important result of the audit

The pipeline's problem is **not** volume. It is not even message quality. It is that:

1. **The targeting spec (`fit-spec.yaml`) says `geography.excludes: [IN]` and
   `remote_ok: true`, but the recon layer is capturing US-only roles** that a candidate
   in India cannot accept. The geography filter is not being applied to what gets
   captured — only, partially, to what gets scored.
2. **Nothing records whether a role is addressable.** There is no `visa_sponsorship`
   field on an item, no `location` field used by the scorer, no liveness field. So the
   queue fills with roles that cannot convert.
3. **The 13 US-only roles consume human review slots** — the scarcest resource in a
   pipeline with a 0/42 offer-to-rejection record.

A 27% dead-link rate on top of a 13-of-16 unaddressable rate means the effective queue
is **1 role**, not 22.

---

## 5. Recommended actions, ranked

1. **Send the Tenor application now.** $150–200k + equity, explicit sponsorship,
   tailored draft already written, open since at least 2026-11-07. This is the single
   highest-value action available and it costs one human decision. It needs your
   approval — I will not send anything without it.

2. **Add addressability to the item schema.** Three fields:
   - `location` (normalised: country + remote scope)
   - `visa_sponsorship` (`yes` | `no` | `unknown`)
   - `verified_live_at` (timestamp + HTTP status)

   Without these, every queue review re-discovers the same dead ends.

3. **Add a liveness check to the recon/cron path.** A cheap HEAD-with-headers before
   an item enters the queue would have caught 6 of 22. Note the two traps above: use a
   real user-agent (WorkAtAStartUp 406s otherwise) and follow redirects (LinkedIn
   200s expired jobs).

4. **Re-point sourcing at employers that hire from India.** Remote-first companies
   with entity/employer-of-record in India, or roles explicitly marked "Remote —
   India" / "anywhere". `fit-spec.yaml` excludes IN as an *employer* market, which is
   right, but it must not exclude IN-*based* candidates from *foreign* remote roles.

5. **Fix the `discover` phase mismatch** (see `DISCOVER-ANALYSIS.md`, Option B) so the
   FSM stops reporting 0 for phases that have no data model behind them.

---

## 6. Correction to round 2

Round 2 said: *"22 items are ready to apply right now."* That was based on KB fields
without checking the live page or the location. The accurate statement is:

> **22 items are drafted and uncontacted; 16 are still open; 1 is addressable from India
> without a US visa — Tenor, at $150–200k + equity with sponsorship.**

The number that matters is 1, not 22.

---

## 7. Method notes (for re-running this)

- Use `curl -L` with a full browser `User-Agent` **and** `Accept`/`Accept-Language`
  headers. WorkAtAStartUp returns 406 without them.
- Never trust a status code alone. LinkedIn 200s expired postings.
- For Greenhouse/Ashby/Lever, the JSON APIs (`boards-api.greenhouse.io/v1/boards/<t>/jobs/<id>`)
  are more reliable than the HTML, which is a JS shell.
- `apply: false` in an Ashby job payload means genuinely closed.