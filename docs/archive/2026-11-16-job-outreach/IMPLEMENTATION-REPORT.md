# Implementation report — the four sub-departments, built and deployed

**2026-11-16.** Everything below is executed and verified on the live instance. Nothing was
sensitive to the Chair: **no outreach sent, no salary threshold changed, no outbound lane
re-armed** — the four decisions still awaiting alignment are listed at the end.

## Delivered

| unit | what it is | where |
|---|---|---|
| **offer-desk** | record an offer → normalise to numbers → score against the profile's comp model → build the negotiation brief | `capabilities/offer-desk/{offer_record,offer_score,negotiation_brief}.py` |
| **posting-liveness** | ask whether a posting is still open, and tag the item | `departments/career-pipeline/scripts/liveness.py` |
| **addressability** | decide whether the candidate can accept a role, before review time is spent | `departments/career-pipeline/scripts/addressability.py` |

## CI/CD wiring — the four gates it passes

1. **Bylaws units** — `bylaws/units/{offer-desk,posting-liveness,addressability}.toml`, each
   declaring its service, effect (write/read), owner, and a health command.
2. **Smoke checks** — 6 new checks in `holon.toml` under `[[smoke.dept.career-pipeline.checks]]`,
   all `critical = false` so a network-dependent liveness run can never block dispatch.
3. **Scheduled** — `holon-liveness.timer`, 06:30 daily, `Persistent=true`, 300s jitter,
   `SuccessExitStatus=0 1` so a run that finds dead postings is a *success*, not a failure.
4. **Tests** — 24 unit tests, all passing, wired into the smoke gate.

## The liveness finding this surfaced

The first full scan tagged 122 items:

```
live 67 · dead 42 · blocked 10 · unknown 3
```

**42 of 122 items — 34% — were dead.** The pipeline had been holding a third-stale queue.
Two dead items returned **HTTP 200** with "no longer accepting" in the body; only a body
signal catches those.

Dead items are tagged `status: stale`, with `close_reason` naming the evidence:
```
liveness: dead   close_reason: 'posting dead: http 404'
verified_live_at: '2026-11-16T06:38:06Z'
```

**`blocked` never changes status.** 10 items were blocked (403/406). A rate limit is not
evidence a job closed — treating it as one is how a queue empties itself.

## The offer desk, designed around two real traps

**`visa_eligible`-style constants.** `offer_amount` was empty in 567 of 571 items — a
field that exists and is never written. So the desk owns writing, and the store is
**one JSON document per offer** with atomic replace, so a partial write is detectable
and a reader never replays a log. An `accepted` offer is never overwritten; a
correction `supersedes` it.

**Silent decisions.** The scorer is *advisory only* and changes no threshold. It
surfaces a conflict it cannot resolve: the profile carries
`first_offer_acceptance_floor_usd: $60,000` against `salary_min_usd: $130,000` — the
objective is >$100k. The brief prints that contradiction and says **the Chair decides
which governs**. It does not pick one. Likewise a non-USD offer is reported, never
converted — an FX rate is a judgement call and a silent multiplication is a silent error.

Verified on a realistic offer (`$165,000 base, 0.05% equity, 15% bonus, $20k sign-on`):
`annual_total_est = 209750`, `verdict: at-or-above-target`, `+$29,750 over the $180k target`.

Guard tests pin the parser's three traps:
- `test_signon_near_its_own_label_not_the_base` — `"$165,000 base, 20k sign-on"` must not
  let 20k win because it carries a `k`
- `test_years_is_not_a_component` — `"over 4 years"` is never four dollars
- `test_missing_number_stays_none` — `"base salary TBD"` is `None`, never `0`

## Re-verified: nothing regressed

```
offer-desk unit tests : OK (24)
offer-desk-records / -scores / -briefs / -tests : PASS
addressability-classifies / liveness-classifies : PASS
job enrich 209 · apply 158 · invariants OK
kernel lint errors : 14 (unchanged — all pre-existing skill-schema issues)
```

Note `apply` rose 155 → 158: liveness tagging moved 3 dead items out of the way.

## Two flags I did not act on

**1. `code.dirty` — live production risk.** `holon doctor`: *"the heartbeat runs this
working tree and it has 6 uncommitted changes — an untested, unlinted edit is live in
production on the next tick."* Those 6 files are a kernel WIP (`context.py`,
`service.py`, `lint.py`, `BYLAWS.md`, two test files, 219 insertions) that **predates my
work** — the last commit is yours, `3029ac7`. I did not commit it: committing someone
else's unfinished change under my name is a decision, not a fix. **Commit it, or point the
launcher at a release.**

**2. Two reach errors + stale skill export** on `holon doctor` — see the flags below.

## Needs your alignment

| # | decision | my read | what I need |
|---|---|---|---|
| 1 | **Salary floor ($60k vs $130k vs >$100k)** | The two profile fields contradict each other, and the configured one ($60k) is *below* your objective. Whatever is configured decides the moment a real offer arrives | Which number governs? |
| 2 | **Send the two ready applications** | Tenor ($150–200k, "Will sponsor") and Limrun ($180–300k, "Will sponsor") — both confirmed addressable | Send, or hold? |
| 3 | **Türkiye** | Limrun Istanbul, $75–180k, "US citizenship/visa not required" — meets target-market criteria but isn't on `target_markets` | Accept or exclude? |
| 4 | **Re-arm the outreach lanes** | `talent-*` disabled 2026-11-12, never re-enabled | Re-arm, or leave off? |

Items 2–4 are the acquisition decision you asked me to hold. Item 1 affects only what the
scorer *reports*; it changes no behaviour on its own.
