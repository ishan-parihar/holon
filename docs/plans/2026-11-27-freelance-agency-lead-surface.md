# 2026-11-27 — Freelance agency + oss-growth: verified gaps, the client-acquisition surface, and the plan to land a lead

> Scope: the `freelance-agency` department and the `oss-growth` department on the live instance
> (`$HOLON_HOME`), plus the lead surface that sits upstream in `opportunity-recon`.
> Every claim below names its evidence (a file, a command, or a tool call made on 2026-11-27).
> **Nothing here sends anything.** The standing acquisition-only constraint holds; every outreach
> step in this plan ends at an operator decision.

---

## 0. The objective, stated once

Land the **first developed-market contract lead** for the freelance practice in the one industry
the org is actually qualified for, as declared in
`departments/freelance-agency/data/fit-spec.yaml`:

- **Services:** MCP server development, AI agent infrastructure, multi-agent orchestration,
  intelligence/data platforms, AI-augmented systems consulting, fractional CTO.
- **Client market:** US/UK/EU(DE)/CA/AU/SG/UAE — **India is a hard-excluded market** (`geography.excludes: [IN]`, `hard_filter: true`).
- **Commercial floors:** engagement ≥ $5,000 or ≥ $150/hr targeting band ($100/hr is the binding
  acceptance floor in `data/rate-card.yaml`; rates are scope-only in outbound text, quoted on a call).
- **Disqualifiers include:** budget < $5,000, Indian domestic client, free spec work, equity-only,
  full-time-commitment-for-freelance-rates.

Everything below is measured against that spec. If the spec is wrong, fixing the spec is a Chair
decision and it comes first — see §6.

---

## 1. Verified gaps — freelance-agency

### 1.1 The whole freelance loop is off. Discovery is structurally frozen.

Evidence: `holon --home $HOLON_HOME operation list` (run 2026-11-27):

| routine | state | fired | done | failed |
|---|---|---|---|---|
| freelance-source-sweep | **off** | 0 | 0 | 0 |
| freelance-qualify-sweep | **off** | 0 | 0 | 0 |
| freelance-outreach-wave | **off** | 0 | 0 | 0 |
| freelance-negotiate-close | **off** | 0 | 0 | 0 |
| freelance-track-deliver | **off** | 0 | 0 | 0 |
| freelance-compound | **off** | 0 | 0 | 0 |
| reddit-hiring-lane-tier1-daily / tier2-weekly | **off** | 0 | 0 | 0 |
| reddit-karma-lane-2h-drain-then-draft / weekly-hod-audit | **off** | 0 | 0 | 0 |
| inbox-scanner-daily | **off** | 28 | 2 | **26 (93%)** |

The department's own state file agrees (`kb/freelance-state.md`, last full cycle 2026-10-26):
"**There is still no path by which a new lead can enter the KB** — so a zero-discovered queue is the
structurally guaranteed outcome." The newest lead record anywhere in the 1,844-record store was
created **2026-10-15**. The last `outcomes.jsonl` entry is 2026-10-25. The pipeline has produced
**zero new supply for ~6 weeks**.

By contrast the **job-side** loop runs: `recon-linkedin`, `recon-builtin`, `recon-mercor`,
`recon-remoteok`, `recon-remotive`, `recon-opentrain`, `recon-jackandjill`, `recon-otta`,
`recon-remote_co`, `Reddit job-lead scan` are all **on and succeeding**. The upstream recon engine
is healthy; the freelance consumer at the end of the pipe is closed.

### 1.2 The recon roster has no freelance marketplaces at all.

`opportunity-recon/data/platforms.yaml` (canonical registry, 18 platforms) is **job-board and
AI-data-board only**: linkedin, mercor, yc_work_at_a_startup, wellfound, builtin, remoteok,
weworkremotely, remotive, hotted, otta, nowhiteboard, opentrain, jackandjill, remote_co,
python_jobs, rubyremote, rustjobs, typescript_jobs.

**Missing from the surface: every marketplace where freelance gigs are actually bought** —
Upwork, Freelancer(.com/.in), Toptal, Fiverr, Guru, Workana, Arc.dev. Upwork and Workana appear in
this programme only as two-off rows captured by hand, never as a standing lane.

### 1.3 Six qualified leads sit in the manual queue, unsent, for six weeks.

`data/manual_outreach_queue.txt` (2026-10-15): 6 items — Upwork senior AI/ML consultant (75),
OpenTrain agentic MCP engineer (72), Workana senior AI engineer (70), Cohere FDE agentic platform
(65), Upwork AI voice agent (60) — each with a draft ready. The lane's own run log (2026-10-16)
lists them as terminal "manual-escalated / email_manual … draft ready", blocked by the gmail
hard-down (see 1.4). `kb/freelance-state.md` confirms all 16 open-qualified items carry a terminal
proposal disposition and **0 are actionable**; 0 negotiating; 0 won; full funnel on record:
436 sent / 50 replied / 9 lost / 0 won (Jul→Oct).

### 1.4 The email channel is fail-closed.

`gog` keyring auth is down in every agent session (no TTY / `GOG_KEYRING_PASS` unset), so the
mandatory pre-send history check fails closed on **all** channels — documented per-cycle in
`kb/freelance-state.md` (e.g. 2026-10-15 14:01 IST wave: "gmail HARD-DOWN → fail-closed on ALL
channels"). This is an operator-credential problem, not a code problem.

### 1.5 Kernel-side review gap keeps the repair loop itself stuck.

For 10+ consecutive cycles, the repair/retro context renders 3 of N pending proposals
("+N older") and no observe-posture body can read the inbox (recall: dozens of memory rows for
`dept:freelance-agency` and `dept:oss-growth`, e.g. `itm_01M86A48WS6637HB47812H0Z66` "ten-plus
consecutive cycles"). The department also has no read-only `holon metrics/status` commands, and
its `agent_share` reads 0.93 — the department spends its days reviewing its own review process.

### 1.6 Inbox scanner points where it cannot read.

`inbox-scanner-daily` runs `<organism>/ventures/freelance-agency/scripts/inbox-scanner.py`
— a tree this department cannot read (26 of 28 runs failed) — while the department's own readable
copy at `~/holon/departments/freelance-agency/scripts/inbox-scanner.py` is never run. The repoint
is filed and waiting (multiple duplicate nodes, all `needs_input` on the same 6h+ approval).

---

## 2. Verified gaps — oss-growth

### 2.1 The engine measures; the funnel that turns measurement into standing is broken.

`holon operation list` (2026-11-27):

| routine | state | fired/done |
|---|---|---|
| credibility-measure (Mon 00:30) | on | 4/4 |
| credibility-readiness (Mon 01:30) | on | 4/4 |
| credibility-gate (Tue 01:31) | on | 4/4 |
| credibility-upstream-hunt (Wed 02:30) | on | 2/2 |
| credibility-reviewer-packet (1st, 04:30) | on | **0 fired — never run** |
| credibility-funnel-triage (daily 03:30) | on | 3/11 — **8 failed** |
| credibility-distribution (Thu 05:30) | on | 2/16 — **14 failed** |

So the credibility data exists, but the two routines that would convert it into visible standing
(reviewer packet, distribution) are either never-triggered or failing ~86%. Measured standing per
`docs/archive/2026-11-16-job-outreach/OUTLINE-PLAN-7.md`: **1 external PR against a 100 threshold,
0 contributors against 20** — the credential that matters for a hired contractor does not exist yet.

### 2.2 The portfolio measurement operation is still unapproved.

`docs/kb/WORKLOG.md` (Round 58, 2026-11-22): the scheduled `portfolio-measure` operation (daily
03:15, writes `federation/docs/audit/portfolio-measurements.json`, the file the resume-figure-truth
gate reads) was created and **awaits Chair approval**. It is still absent from `operation list`
today (2026-11-27). Until then, the portfolio-figure gate reads a file nothing writes.

### 2.3 Standing doctor warnings (both departments).

`metrics.unpriced` — 153 oss-growth runs carry no cost sample (bounds cannot fire);
`surface.down` for `publishing:switchpost` — pooled by oss-growth, its health probe exits 1 (the
multi-platform poster that would distribute any content lane is down).

---

## 3. Platform evidence — measured today, 2026-11-27

### 3.1 Fiverr MCP — added and verified live (this session)

Added `https://mcp.fiverr.com/mcp` as a DSH MCP server (bundle `@local/dsh-fiverr`,
`transport: streamable-http`, no auth needed — verified by an unauthenticated `initialize`
returning HTTP 200, and by live tool calls).

**What it is:** the *buyer-side* surface of Fiverr — `find_freelancers`, `get_seller_profile`,
`get_seller_reviews_summary`, `list_seller_reviews`, `list_seller_gigs`, `talk_to_mira`
(Fiverr's AI headhunter), `take_brief_to_mira`. It **cannot list a gig, take an order, message a
buyer, or pay out**; transactions stay on fiverr.com. For this programme it is a **competitive
intelligence and demand-signal instrument**, plus a hiring-side safety valve for scoping briefs.

**Live competitor scan, `find_freelancers("MCP server development / AI agent infrastructure")` →
`list_seller_gigs`:**

| sample gig (seller) | Basic | Standard | Premium |
|---|---|---|---|
| MCP server + 7 tools, 1 integration (aiintegration) | $250 | $500 (15 tools) | $1,500 (30+ tools, AI agent) |
| MCP server + client (aiintegration) | $515 (5 tools) | $2,000 (15 tools + agent) | $3,500 (25+ tools + agent + GenUI) |
| MCP for Claude/ChatGPT (aiintegration) | $1,000 (5 tools) | $2,000 | $3,500 |
| AI web app, senior engineer (Upwork Top Rated) | $300 | $1,000 | $4,000 |

Read of the market: **MCP-server gig supply on Fiverr is real, Python/FastAPI-heavy, and priced
$250–$3,500 per build.** Nothing in the sample uses Rust; no seller shows enterprise-grade
durability (durable execution, hash-chained audit, memory). Two consequences, both actionable:

1. Direct Fiverr gigs are mostly **below the $5,000 engagement floor** — the fit-spec would reject
   most of them. Fiverr is therefore a **lead-source and price-anchor**, not the primary revenue
   channel: buyers posting "$2,000 MCP server" jobs are the exact profile to move to a scoped
   engagement on a call, and the competitor scan keeps our scope-only pricing honest.
2. The Rust/durable-orchestration differentiator is **visible in the gap** — every competitor is
   a Python chatbot builder. That is the position oss-growth's credibility engine exists to prove.

### 3.2 freelancer.in — measured and rejected for this fit

- BrowserOS neo recon (2026-11-27): the profile is **not logged in** (the operator's own login tab
  was open mid-session — that action is theirs).
- `freelancer.in/jobs/search/?query=MCP server` returns **zero real MCP/AI-agent jobs** — the
  result set is unrelated noise (virtual assistant, sourcing agents, domain flips).
- More fundamentally: freelancer.in is the **India-anchored** marketplace. The fit-spec's
  `geography.excludes: [IN]` with `hard_filter: true` makes Indian-market clients a
  **disqualifier**, and "Indian domestic market client" is an explicit disqualifier sentence.

**Recommendation: do not add freelancer(.in) to the recon roster.** If the operator wants it, that
is a fit-spec revision (a Chair decision — §6), not a routing detail. `freelancer.com` global is
also dominated by low-budget supply; the same economics apply, weaker. The Fiverr MCP read surface
covers marketplace demand research without touching either.

### 3.3 Platforms worth adding (ranked by evidence already inside this org)

| platform | evidence it exists here | surface to add |
|---|---|---|
| **Upwork** | 2 items already captured by hand (`…-167c` senior AI/ML consultant 75, `…-c033` AI voice agent 60); the Fiverr sample seller advertises "Upwork Top Rated" — the best marketplace sellers are cross-listed | marketplace recon lane (Upwork search for "MCP", "AI agent", "agentic", "LLM", hourly ≥ $100) |
| **Toptal** | none yet; the only marketplace that screens for developed-market senior contractors at $100+/hr — the exact fit-spec corner | a lane worth a manual application for the *practitioner* first, gig supply second |
| **Arc.dev** | already in the KB (`arc_portal` apply, 70, 155 applicants, draft ready) | platform-apply only, no marketplace feed |
| **Workana** | already in the KB (70, draft ready, budget unverified) | LatAm-anchored — keep as watchlist (C tier) |
| **Mercor / OpenTrain** | already Tier-A/B recon lanes (`ai_data`, offer_kind both) | already on the surface — verify the freelance consumer receives them |
| **X (Twitter)** | `twitter-lyr` installed at `~/.local/bin/twitter-lyr` but **not authenticated** (cookie extraction failed 2026-11-27) — needs the operator's login | demand-signal lane: "looking for", "MCP", "agent", "hire" searches + build-in-public posting later |
| **Reddit** | `reddit-lyr` installed, **authenticated (degraded, 8 cookies)**; the tier1/tier2 lanes are *written and configured* but off | switch the lanes back on — no new build needed |

---

## 4. The automation surface — what exists, what to add

Seven surfaces. Three exist and are switched off or starved (S1, S2, S4); one exists and half-works
(S3); two are new (S5, S6); one is governance (S7).

### S1 · Marketplace recon surface (exists in `opportunity-recon`; add the marketplaces)

- Today: 18 job-board/AI-data platforms via `bin/opprecon` → `core/browser.py` (BrowserOS neo) →
  `core/fit.py` (deterministic scoring against fit-spec) → `scripts/feed_bridge.py --consumer freelance`
  → the freelance KB.
- **Add** platform records (requires an `OR-AD-*` registry change): `upwork` (Tier A), `toptal`
  (Tier B), `workana` (Tier C), `fiverr` (Tier C, Kindle: read-only demand scan — see S6 for the
  MCP instrument). Each record needs `entry_urls`, `search_urls`, `outreach` constraints (no
  marketplace-ToS-violating automation: capture reads, never auto-apply on marketplaces).
- **New standing job:** weekly Fiverr competitive scan (`find_freelancers` + `list_seller_gigs`
  across the 4 service keywords in fit-spec) → price/package table diff → telegram digest. This is
  the new MCP server doing work a human cannot do at this cadence.

### S2 · Demand-signal surface (reddit-lyr + X)

- **Reddit:** the two lanes are already written
  (`cron-jobs/reddit-hiring-lane-tier1-daily.md` scans forhire, B2BForHire, Hiring, techjobs,
  DeveloperJobs, devopsjobs; tier2 weekly adds more boards). `reddit-lyr` is authenticated. **Re-enable
  them.** Filters already match the spec: [Hiring] required, [For Hire] rejected, remote-only,
  INR-anchored rejected, $25/hr and $1,000/mo floors on explicit figures.
- **X/Twitter:** once the operator logs `twitter-lyr` in: a daily search lane
  (`"MCP" + (hiring OR looking for OR "need help")`, `"AI agent" + hire`, founder
  build-in-public watching) → staged leads. This is the only surface that finds *pre-posting*
  demand (founders tweeting the problem before it becomes a gig).
- Both lanes stage to `data/reddit-hiring/state.json` / a new `data/x-demand/` with the existing
  **5-per-run cap and 8-unreviewed skip rule** — the volume discipline is already encoded.

### S3 · Credibility surface (oss-growth; fix the funnel, not the measurement)

- Measurement is healthy (2.1). The repairs are three: **enable/repair `credibility-reviewer-packet`**
  (0 fires), **repair `credibility-distribution`** (2/16 — likely the same `surface.down`
  switchpost dependency), and **get `portfolio-measure` approved** (2.2).
- Outcome that matters for hiring: the reviewer packet IS the lead magnet — a public, verifiable
  portfolio artifact that turns "no employment history" into evidence. Distribution pushes it to
  the surfaces where clients are.

### S4 · Outreach surface (exists; unblock the operator-held pieces)

- `outreach-ops` (contact discovery, note drafting, batch queue — **nothing sends**),
  `offer-desk` (offer parsing/scoring/negotiation brief), `outbound_gate.py` (acquisition-only
  gate), `rate_card.py` scope-only policy. All built and tested.
- Blockers are human, not code: **gog keyring auth** (1.4), the **6 manual sends** (1.3), and any
  LinkedIn DM (the browser's signed-in session is the transport).

### S5 · CRM / conversion surface (exists: `capabilities/crm`)

- Every staged lead already lands in a store; the conversion desk offer-desk negotiation brief is
  written for the moment a reply arrives. Nothing to build — keep the lane discipline.

### S6 · Fiverr MCP competitive-intelligence job (new — added today)

- Bundle created, installed, verified live (§3.1). Weekly job as specified in S1.

### S7 · The org's own loop health (kernel-side, still blocked)

- The proposal-render gap (1.5) remains the only thing preventing the departments from doing
  their own repairs at full information. It is filed; it needs the kernel-side fix or a Chair
  override. Everything else on this page runs without it.

---

## 5. The plan to land a lead

Ordered by dependency, not by ambition. Each phase names its own acceptance command.

### Phase 0 — Unblock what is already qualified (this week; mostly operator clicks)

1. **Send the 6 manual items** (1.3) — they are qualified, drafts written, six weeks stale. Upwork
   and Workana applies are portal actions by the operator; the two emails go through the restored
   channel. *Acceptance: `data/manual_outreach_queue.txt` empty, dispositions logged in outcomes.jsonl.*
2. **Restore gog keyring auth** (`GOG_KEYRING_PASS` in the agent env or the `gog` re-auth) so
   channels stop failing closed. *Acceptance: one pre-send history check returns real data.*
3. **Repoint `inbox-scanner-daily`** at the department's own readable copy and re-enable it (1.6).
   *Acceptance: 7 consecutive daily runs exit 0.*
4. **Approve `portfolio-measure`** (2.2) — one Chair word; the figure gate reads a file nothing
   writes until then.

### Phase 1 — Turn discovery back on (no new build)

5. **Re-enable the freelance loop routines** (1.1): freelance-source-sweep → qualify-sweep →
   outreach-wave first. The recon fleet is already on and capturing; the bridge exists.
   *Acceptance: first new freelance record in the KB with `created:` newer than today.*
6. **Re-enable the Reddit hiring lanes** (S2, tier1 daily; tier2 Wednesday).
   *Acceptance: `data/reddit-hiring/state.json` staged count > 0 within 3 runs; digest to telegram.*
7. **Confirm the bridge delivers freelance rows** — run `feed_bridge.py --consumer freelance --dry-run`
   and count what crosses. *Acceptance: ≥ 1 qualifying row (score ≥ 70 after fit-screen) per day
   from the live lanes.*

### Phase 2 — Add the missing marketplace lanes (registry + two jobs)

8. Add `upwork`, `toptal`, `workana` records to `platforms.yaml` (+ `OR-AD-*` record); derive the
   fleet (`scripts/generate_fleet.py`). *Acceptance: `opprecon platforms` lists them; one capture
   run per platform exits 0.*
9. Add the **weekly Fiverr competitive scan** job (S6). *Acceptance: a price/package table
   diff lands in the telegram digest with a changed-cell summary.*

### Phase 3 — Repair the credibility funnel (oss-growth)

10. Enable `credibility-reviewer-packet`; debug `credibility-distribution`'s 14 failures
    (check the `switchpost` dependency flagged by doctor first).
    *Acceptance: reviewer-packet fires and produces its artifact; distribution ≥ 8/16 done.*
11. Direct the upstream-hunt at repos matching the fit-spec services (MCP/agent infra) so the
    external-PR count moves from 1 toward the floor.
    *Acceptance: next `credibility-measure` shows PR count > 1.*

### Phase 4 — Convert (the only phase that produces revenue)

12. From the staged/qualified pool, pick the **top 3 by contactability** (the bridge already
    carries contactability beside score). Operator applies where the platform requires a human
    (Upwork/Workana/Toptal forms), agent drafts the scope-only proposal.
13. Scope call → `offer-desk` parses the offer → negotiation brief → accept ≥ floor or decline.
    *Acceptance: one item leaves `contacted` for `negotiating` — the pool has been at 0 negotiating
    since 2026-10-25.*
14. Won/lost closes the loop into `outcomes.jsonl` and re-ranks the scoring weights monthly
    (fit-spec `scoring.calibration`).

### What "landing a lead" means precisely

> One new developed-market gig record enters the freelance KB from an automated lane (Phase 1/2),
> passes the fit-screen with score ≥ 70, gets a proposal drafted scope-only (Phase 4), and a human
> reply lands — taking the store off 0-negotiating for the first time since 2026-10-25.

---

## 6. Decisions only the Chair can make

| # | decision | this plan's recommendation |
|---|---|---|
| 1 | Restore gog keyring / agent mail credential | **Do it** — every email channel is fail-closed without it |
| 2 | Send the 6 manual-queue items now (drafts are 6 weeks stale) | **Send** — or re-verify each posting is live first (posting-liveness exists for this) |
| 3 | Log `twitter-lyr` in (browser cookies on x.com) | **Do it** — the only pre-posting demand surface |
| 4 | Revise fit-spec to include freelancer.in / India-market clients? | **No** — measured: zero relevant supply there, and it contradicts the declared economics. Revisit only if the whole strategy changes |
| 5 | Approve `portfolio-measure` (daily 03:15) | **Approve** |
| 6 | Fiverr gig work at $250–$3,500 prices | **As lead-gen only** — below the $5K engagement floor; capture the buyer, move to a scoped engagement on a call |
| 7 | Kernel-side proposal-render fix (1.5) | **Chair/kernel applies it** — no department can reach its own renderer |

---

## 7. Verification commands (everything above is checkable)

```sh
H=$HOLON_HOME
# 1.1 loop state          holon --home $H operation list | grep -E "freelance|reddit|inbox-scanner"
# 1.2 platform roster     grep -E "^- id:" $H/departments/opportunity-recon/data/platforms.yaml
# 1.3 manual queue        cat $H/departments/freelance-agency/data/manual_outreach_queue.txt
# 2.1 oss-growth health   holon --home $H operation list | grep credibility
# 3.1 fiverr MCP          mcp__fiverr__find_freelancers / list_seller_gigs (live, this session)
# Phase 1 gate            $H/departments/opportunity-recon/scripts/feed_bridge.py --consumer freelance --dry-run
# lane tools              reddit-lyr --status        # authenticated (degraded)
#                         twitter-lyr status --yaml  # not authenticated (§3.3)
```