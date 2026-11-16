---
status: executing
date: 2026-11-11
partial-supersession: "Units 1 and 2 landed 2026-11-12 (the department exists, its operations are staged unapproved, and law 3 is now a command). Units 3-8 are unchanged. Superseded in part only: sections below are the record of intent for what has not yet landed."
description: "The forward deployment trajectory for the credibility engine: eight units from a built instrument to a defensible application, each useful the moment it lands, with its guard and its one-line signal."
tags: [credibility-engine, deployment, trajectory, claude-for-oss]
closes: "the build-order list at the foot of docs/architecture/the-credibility-engine.md"
verified-by: "the live run of $HOLON_HOME/oss-growth/scripts/measure.py against the public APIs, and the pool's docs/2026-11-12-red-team-report.md for the 2026-11-12 foundation"
---

> **2026-11-12 (later) — Units 1, 3, 5 and 6 have landed; 7 is drafted and gated; 4 and 8
> are the slow ones.**
>
> **Unit 1 — the instance exists, and it runs.** The department has three bodies (Iris, Nyx,
> Cato); its seven operations are approved and their schedules are **on**; the global
> `[budget]` that did not exist at all now does, set to the **measured** invoice rather than
> a guess (750,000 tokens per run, because the largest single run this instance has produced
> is 502,388 — the provisional 500,000 was *below* a run the fleet had already made, which is
> a truncation, not a ceiling); and the plan's guard passes: `holon doctor` reports no
> `schedule.unstaffed` and no `schedule.nowake` (19 wake schedules were added, and three
> disabled ones enabled).
>
> **Unit 3 — the floor holds on all three repositories.** holon 10/15 → **15/15**;
> operant 10/15 → **15/15**; switchpost 8/15 → **15/15**. Each gained the contributor
> surfaces it lacked (conduct, security, issue and PR templates, contributing), private
> vulnerability reporting is enabled on all three, and each carries a **genuine**
> `good first issue` — not a placeholder: operant's is the missing guard that the README's
> six channels still exist (the repository already has that guard twice, for the CLI and for
> the config examples), and switchpost's is the missing guard that the eval set's 83
> `expected_commands` still parse (verified by hand on 2026-11-05, and by nothing since).
>
> **Unit 5 — the funnel's hygiene.** Five self-submissions opened on 2026-05-12 within seven
> hours — three of one product, two of another, across two directories — became two clean
> listings. Three closed as duplicates with the canonical named in the comment; the tool
> pack withdrawn with its real reason (it bundles both mcpso listings) rather than a false
> one.
>
> **Unit 6 — the gate passes.** `GATE: PASS — 3 of 3 repositories meet the floor`. The
> distribution layer's precondition is met, and it refuses correctly when it is not (exit 2,
> with the ordered fix list).
>
> **Unit 7 — drafted, and deliberately NOT submitted.** `~/Documents/github/my-projects/oss-growth/application/`
> holds the gate record and the text. §2.1 is not met on any criterion (1/100 merged upstream
> PRs, 0/20 external contributors, 16/200,000 downloads, 0/500 dependents); §2.2's four named
> factors all read zero; and §1 makes the application one-way, with a second attempt after
> silence indistinguishable from the duplicate the terms warn about. The plan's own gate says
> Unit 7 fires "when any Unit-4 row is true", and none is. One measurement did move: the
> dependents criterion read UNMEASURED and is now a recorded zero with its evidence URL —
> a measured zero is a fact, and an unmeasured criterion is not.
>
> **Units 4 and 8 are the slow ones.** Unit 4 is the upstream hunt: approved, scheduled
> weekly, and the only path to the 100 merged PRs the Maintainer Track asks for. Unit 8 is
> 2027 onward.
>
> **2026-11-12 (earlier) — Units 1 and 2 have landed; the record below is the intent for 3 to 8.**
> Unit 1's *declaration* half is done: the department `oss-growth` exists on the live
> instance with its charter, its seven-root reach and its five smoke checks, and its seven
> operations are staged **unapproved** — no schedule was lit and no body hired, which is
> the state Unit 1 was meant to reach. Its *budget* half landed dept-scoped, and the
> instance's **global** budget — which turned out not to exist at all, five live
> departments unbounded — is still the Chair's, so that part of the unit is open. Unit 2
> landed: `--gate` exits 2 unless every named repository passes the readiness floor, and
> it was proven to refuse correctly. The foundation's own red-team is in the operator's
> pool (`~/Documents/github/my-projects/oss-growth/docs/2026-11-12-red-team-report.md`),
> which is where the operator-side facts belong.

# Forward Deployment Trajectory — the credibility engine

**The trap this plan has to avoid:** the engine already measures, and a working instrument
feels like a finished system. It is not. Today it has no routines, no department, no
guard on its own most important law, and nothing that turns its readings into the thing
the goal asks for. A plan that stopped at "the tool works" would leave the operator with
a very accurate way of watching a number stay at 1.

So every unit below is ordered by **useful the moment it lands**, and every one names its
guard and its one-line signal. Nothing waits on a later unit. Where a unit needs
authority this session does not have — the runtime is read-only — the unit says so and
names the command the Chair runs, rather than assuming it away.

---

## Where it actually stands (measured 2026-11-11)

| Unit of the goal | Threshold | Live reading | Gap |
|---|---|---|---|
| `upstream_prs_merged_12mo` | 100 | **1** | 99 |
| `external_contributors_12mo` | 20 | **0** | 20 |
| `monthly_downloads` | 200,000 | **16** | 199,984 |
| `dependents` | 500 | *unmeasured* (no public count exists) | — |
| flagship readiness floor | pass | **pass** (10/15) | conduct, security, templates, good-first-issue |

That is the baseline. Everything below moves one of those rows, and the plan is honest
that the largest gap is the one solved by months of attention rather than by a commit.

---

> **The clock is UTC, and every cron in this plan is a clock time, not a wall-clock time.** The schedule help says `5-field cron, UTC` and means it. Measured 2026-11-12: the daily triage written as `0 9 * * *` for "nine in the morning" fires at **14:30 IST**, and nothing in this table said so. So the plan now names the UTC hour wherever the hour matters, and the IST hour beside it — a routine that runs at a time nobody chose is a routine nobody will answer for.

## Unit 1 · the instance exists (the Chair's — days)

**Change:** declare the engine in `$HOLON_HOME`, never in the distribution (law 6):

```sh
holon operation add --dept oss-growth --title credibility.measure \
  --intent "measure every declared criterion from public APIs and write the gap report" \
  --cron "30 0 * * 1" --lane script \
  --command "python3 $HOLON_HOME/oss-growth/scripts/measure.py --goal $HOLON_HOME/oss-growth/goal.toml --out $HOLON_HOME/exports" \
  --task-class script --risk low
holon operation add --dept oss-growth --title credibility.readiness  --cron "30 1 * * 1" --lane script  --command ".../measure.py --repos $(cat $HOLON_HOME/oss-growth/repos.txt)" --task-class script --risk low
holon operation add --dept oss-growth --title credibility.upstream-hunt --cron "0 8 * * 1" --lane full   --task-class script --risk medium
holon operation add --dept oss-growth --title credibility.funnel-triage  --cron "30 3 * * *" --lane fast  --risk low
holon operation add --dept oss-growth --title credibility.reviewer-packet --cron "30 4 1 * *" --lane script --risk low
```

plus `[budget]` caps, because the two `full`-lane operations wake a body and every one of
those runs spends tokens: `max_running_per_dept = 1`, `max_runs_per_dept_per_day` low for
`oss-growth`, and `tokens_per_run`/`cost_per_run` set to the first week's measured
invoice rather than guessed. A lane with no cap is how a weekly job becomes a daily bill.

**Guard:** `holon doctor` reports no `schedule.unstaffed` and no `schedule.nowake` — an
operation that fires into an unstaffed department is a schedule that looks live and does
nothing.

**Signal:** `holon operation list` shows the seven operations, and a `credibility.measure`
has fired once and written `exports/ledger.json`.

**OBSERVED 2026-11-12.** The measure ran and wrote `exports/ledger.json`,
`exports/gap-report.md`, `exports/readiness.md` and `exports/readiness.json` at 16:37 IST, and
the gate reported `GATE: PASS — 3 of 3 repositories meet the floor`. Two corrections to this
plan came out of it: the crons are UTC, so every one of them is written here as the UTC hour
that lands on the local hour the plan intended (`30 3 * * *` is 09:00 IST, not `0 9 * * *`),
and the engine writes to `exports/`, not `exports/credibility/`.

**Why it is first:** until the routine runs without a human remembering, every later unit
is a manual habit with a good README.

---

## Unit 2 · law 3 stops being a sentence (this session can land it — hours)

**Files:** `tools/credibility/readiness.py`, `$HOLON_HOME/oss-growth/scripts/measure.py`, its test, its
README.

**Change:** the distribution layer is refused before it exists only in prose today. Add a
machine gate so the refusal is executable:

- `measure.py --gate` exits **0** when every repository named for distribution passes the
  floor, **2** otherwise, printing the failing repo and its fix list;
- the readiness pass keeps a machine-readable verdict beside its markdown, so the
  `credibility.distribution` operation's `--command` can be
  `measure.py --gate --repos holon && <the poster>`, and a failing floor fails the lane
  instead of publishing into an unwelcoming repository.

**Guard:** a test that a failing floor exits 2 and a passing one exits 0, and a test that
the exit code carries the failing repo's name — a gate that fails silently is worse than
no gate, because it is trusted.

**Signal:** `python3 $HOLON_HOME/oss-growth/scripts/measure.py --gate --repos operant` prints the fix
list and exits 2, because `operant` has no `CONTRIBUTING`.

**Why it is second:** it is the only unit that turns one of the engine's six laws from
prose into a command, and it is the one I can land without the Chair's authority.

---

## Unit 3 · the flagship passes the floor (mechanical — a week)

**Files:** `CODE_OF_CONDUCT.md`, `SECURITY.md`, `.github/ISSUE_TEMPLATE/`,
`.github/PULL_REQUEST_TEMPLATE`, repository labels — in the flagship repo only.

**Change:** the four missing surfaces on `holon` (10/15 → 15/15). These are files, not
features: no code, no risk, no dependency on anyone else's schedule. The `CONTRIBUTING`
must state the triage response window as a promise, because Unit 5's whole value is that
the promise is kept.

**Guard:** `credibility.readiness` prints `holon` at `15/15` and no other repository is
spent on — law 4 keeps the rest at the floor.

**Signal:** `--repos holon` shows `pass · 15/15 · missing —`.

---

## Unit 4 · the upstream engine at rate (the body — 12 months)

**Change:** `credibility.upstream-hunt` runs weekly and takes its defects from the
maintainer's own bug reports and dependencies first — the ones already filed against
OmniRoute, claude-code-router, opencode, neovate-code and bytebot are validated,
maintainer-confirmed defects, which is why one of them is already merged. Target
**8–9 substantive merged PRs per month**, not merged-looking activity: the programme's
terms say trivial or duplicative contributions "may be discounted or disregarded", so a
PR with a test and a maintainer's agreement is the unit of work here, not a commit.

**Guard:** the ledger's weekly reading of `github.prs_merged_external_12mo`, trended — a
rate that falls below 8/month for two consecutive months is a signal to reduce scope
elsewhere, not to lower the bar.

**Signal:** `ledger.json` reports ≥ 100 on that metric, at which point the engine's
centre of gravity is satisfied by evidence rather than by narrative.

**Why it is fourth and not first:** it is the slowest unit and the only one nobody else
can do for you, so it must start as soon as Unit 1 lets it run — but it is not a
prerequisite for anything else here, because a working funnel on an unready repository
converts nobody.

---

## Unit 5 · the funnel (after Unit 3 — days to set up, months to pay off)

**Change:** `credibility.funnel-triage` daily: answer every new issue inside one working
day, route what the maintainer will not do next week to `good first issue` with a
reproduction, the file to change and the test that must pass. Drafts are proposed, never
sent — a human approves, because the moment triage answers itself without review the
funnel's promise becomes a lie.

**Guard:** the daily operation's digest names every issue answered and every one routed,
so silence is visible rather than inferable.

**Signal:** the first external contributor with a merged PR on the flagship — the metric
`external_contributors_12mo` leaves 0.

---

## Unit 6 · distribution, gated (after Units 2 and 3 — per real event)

**Change:** `credibility.distribution` posts only on a *change* the ledger reports — a
first release, a first external contributor, a hundredth upstream merge — once, spaced,
platform-native, affiliation disclosed. It has no ability to post twice about the same
fact, and no code path that increments a metric (law 2).

**Guard:** Unit 2's gate is the operation's precondition; the ledger diff is its event
source.

**Signal:** the first real event posted to a platform where the repository's own README
could absorb the attention it created.

---

## Unit 7 · the application, once (when any Unit-4 row is true)

**Change:** submit once, through the form on the programme page, with the reviewer packet
Unit 1 generates as the argument. The packet is the deliverable the whole engine exists
to produce: every claim one click from its proof.

**Guard:** one submission, one account, one email — the terms void concurrent and
duplicate applications, and a re-submission while pending "may cause your subsequent
applications to be disregarded".

**Signal:** the application is submitted; and if approved, the activation link is used
inside its 90 days and the six-month Benefit Period's expiry is recorded in the state
owner (`docs/STATUS.md`), with a reminder no later than 30 days before it lapses.

---

## Unit 8 · the loop (2027-11-11 onward)

**Change:** the trajectory does not end at an application. When the twelve-month window
closes, the engine re-measures against the *then-current* criteria — the terms permit
re-application after a Benefit Period ends — and a goal file is the only thing that
changes. Declaring a second goal (a different programme, a different threshold) is a new
file, not new code.

**Guard:** the ledger is the contract: a criterion the collectors cannot reach is
unmeasured, and an unmeasured criterion is never a pass.

**Signal:** the operator can answer "am I eligible, and how far off am I" in one command,
for any declared goal, without re-reading anything.

---

## What would make this fail

| Risk | Where it bites | The mitigation that already exists |
|---|---|---|
| The Chair never runs Unit 1, and the runtime stays read-only | every later unit | the whole trajectory is declared as commands; the instrument still runs by hand |
| The operator's attention is the real bottleneck | Unit 4 | the ledger trends the rate, so a fall-off is a signal to cut scope, not the bar |
| The programme's 10,000-recipient cap closes | Unit 7 | the packet is ready before the application, so the window is the only thing that can be lost |
| Star-count temptation under a slow first quarter | Units 3–6 | law 2, with no code path that increments a metric — nothing to reconfigure |
| Scope creep across 52 repositories | Unit 3 | law 4: one flagship gets the funnel; the rest get the floor |
| A reading that silently becomes wrong | every unit | unmeasured is never zero, pinned by tests |

The first row is the one that matters most, and it is not a technical risk: **the
instrument is built and the wiring is not.** Useful on its own, but it measures the
standing of someone who is not yet doing the work that creates it. The trajectory's first
month buys the ability to stop remembering; the other eleven buy the standing.
