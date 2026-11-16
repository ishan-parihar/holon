# The credibility engine — how a repository earns standing it cannot buy

This directory is the **map** of the documentation, not a duplicate of it, and this page earns its
place only by answering a question none of the others does: **not "how does the kernel work" but
"how does the work get seen, adopted, and trusted by strangers?"**

Every other subsystem here is about correctness inside the machine. This one is about the one
resource no amount of engineering can produce internally: **other people's belief that what you
ship matters.** It is the engine that turns a repository a stranger has never heard of into one a
reviewer, a recruiter, a downstream maintainer or another project's dependency graph will vouch for.

It exists because credibility is the one deliverable this distribution's own author cannot fake,
and the fastest way to lose it is to try.

---

## Which document owns which question

| You arrive asking | Go to |
|---|---|
| "how does a repo earn standing it cannot buy?" | **this page** |
| "what may this role do, and what does this config key mean?" | [`docs/BYLAWS.md`](../BYLAWS.md) |
| "what command does X?" | [`docs/COMMANDS.md`](../COMMANDS.md) |
| "where did this repo's reasoning happen?" | [`docs/design/`](../design) (dated records) |
| "what did the Chair ratify?" | [`docs/decisions/`](../decisions) and [`docs/RECORDS.md`](../RECORDS.md) |

---

## The one picture

```mermaid
graph TB
    subgraph sources["public surfaces — read-only, measured, never asserted"]
        GH[("GitHub API<br/>stars · forks · dependents<br/>contributors · merged PRs")]
        REG[("Package registries<br/>npm · PyPI · crates.io<br/>downloads · dependents")]
        SURF[("repo surface<br/>LICENSE · README · CONTRIBUTING<br/>templates · topics · labels")]
    end

    subgraph engine["the engine — tools/credibility/"]
        COL["collectors<br/>measure, timestamp, cache"]
        LED[("the goal ledger<br/>criterion · threshold · measured · gap")]
        READY["the readiness pass<br/>per-repo contributor surface"]
        FUNNEL["the adoption funnel<br/>issue → good-first-issue → first PR"]
        UP["the upstream engine<br/>fix other people's code, get it merged"]
        DIST["the distribution layer<br/>amplify, never manufacture"]
        GUARD["the guardrails<br/>what this engine may not do"]
    end

    subgraph out["what it produces"]
        PACK["the reviewer packet<br/>every claim one click from proof"]
        APP["the application<br/>an argument built from measured fact"]
        REP["the adopted repo<br/>contributors who arrived and stayed"]
    end

    GH --> COL
    REG --> COL
    SURF --> READY
    COL --> LED
    READY --> LED
    FUNNEL --> LED
    UP --> LED
    LED --> PACK
    READY --> FUNNEL
    DIST --> FUNNEL
    UP --> PACK
    PACK --> APP
    FUNNEL --> REP
    GUARD -.->|refuses| DIST
    GUARD -.->|refuses| UP
    GUARD -.->|refuses| FUNNEL
```

Read it in one line: **the engine measures what is already true, fixes the surface a stranger
lands on, earns the standing that only other people can grant, and refuses every shortcut that
would make the standing worthless.** The guardrails are drawn as arrows that *refuse* — that is
the load-bearing part of the diagram, not decoration.

---

## Why the ordering is what it is

The obvious design is: distribute hard, harvest stars, count credibility. That design is wrong, and
the engine is shaped against it deliberately.

**Marketing amplifies a product; it does not replace one.** Attention bought with a post is spent
in hours. A repository that a visitor cannot understand, cannot build, or cannot contribute to
converts that attention into nothing — stars arrive, decay, and leave the two numbers that actually
matter (contributors and dependents) exactly where they were. So the readiness pass runs *before*
the distribution layer is allowed to spend anything, and the guardrails enforce that ordering.

**Stars are a lagging indicator, not an input.** No reviewer, recruiter or downstream maintainer
believes a star count. They believe a dependency graph, a contributor list, and a merged pull
request in *their* repository. So the engine does not optimise for stars at all. It optimises for
adoption and for contribution, and stars are merely logged.

**The pace of one criterion is fully under your control.** Of the thresholds a program reviewer
weighs, the only one you can set your own schedule against is upstream contribution — fixing code
in repositories you do not own and getting it merged. It rewards attention, not popularity. It is
therefore the engine's centre of gravity, and everything else exists to make that work visible.

**Attention is the scarcest input, so it is spent on one flagship.** Spreading the same effort
across fifty repositories produces fifty half-adopted projects. The engine forces a choice: one
flagship repo by default, and every other repo gets the readiness floor and nothing more.

---

## The four mechanisms

### 1. The goal ledger — `tools/credibility/ledger.py`

The engine's north star, and the reason it is a system rather than a set of habits. A goal is a
declared threshold with a measured current value and a computed gap:

```toml
[goal]
id      = "claude-for-oss"
source  = "https://www.anthropic.com/claude-for-oss-terms"
reward  = "6 months of Claude Ultra"

[[criterion]]
id          = "upstream_prs_merged_12mo"
track       = "maintainer"
label       = "100 pull requests merged into public repositories you do not own within 12 months"
metric      = "github.prs_merged_external_12mo"
threshold   = 100
window_days = 365
```

Nothing in the ledger is typed by hand: every value is a collector reading a public API, stamped
with the time it was read. A criterion whose collector failed is reported **unmeasured**, never
zero — a missing reading must never masquerade as a failing one, because that is how a system
lies to its operator about the one number that matters.

The ledger renders the **reviewer packet**: one page, one row per criterion, threshold, measured
value, gap, and a link a stranger can click to check the claim themselves. This is built for the
ten minutes a human reviewer actually spends, not for a dashboard.

### 2. The readiness pass — `tools/credibility/readiness.py`

A stranger's first ten minutes. For every public repository the engine audits the surface that
decides whether a visitor becomes a user:

| Surface | Why it is checked |
|---|---|
| OSI licence | a criterion of every open-source program, and table stakes for any downstream |
| `README` with the `readme` role | what this is, what it does, how to run it, in that order |
| `CONTRIBUTING` | the contributor contract: how to build, test, and be credited |
| `CODE_OF_CONDUCT.md`, `SECURITY.md` | a maintainer who cannot be reported to is a project nobody contributes to |
| issue + PR templates | the intake form for the funnel |
| About / topics / description | how a stranger finds it at all |
| `genome.toml` + the genome's docs roles | the project's own order, so a contribution has an owner to amend |
| `good first issue` labels | the funnel's entry tag |

The genome skill owns *how* a contributing doc is written; this pass owns *whether the repo has
one and whether it still says something true*. A repo that passes is one a stranger can act in
inside an evening.

### 3. The adoption funnel — the mechanism that converts attention into contributors

The readiness pass makes contribution possible. The funnel makes it likely, and it is where the
"twenty unique external contributors with merged pull requests in twelve months" threshold is
actually earned:

1. **Triage on a clock.** Every issue answered within one working day, even if the answer is "not
   this month". Silence is the most reliable way to lose a contributor permanently.
2. **Route, don't hoard.** A fix the maintainer will not do next week is labelled `good first
   issue` with a reproduction, the file to change, and the test that must pass.
3. **Credit loudly.** Every merged external PR is named in the release notes. Contributors who are
   named come back.
4. **Keep the door open.** `CONTRIBUTING` states the response window as a promise, not a hope.

### 4. The distribution layer — amplify, never manufacture

Where the social platforms live: X, Reddit, Hacker News, Product Hunt, LinkedIn, Dev.to. The
layer's entire job is to let real work be found by people who would benefit from it.

- **The content comes from the worklog, not from a calendar of ideas.** Every release, every
  upstream merge, every measured milestone is a post waiting to be written. A system that posts
  from a schedule produces filler; one that posts from evidence produces a record.
- **One post per real event, spaced.** The distribution layer reads the ledger and only fires on a
  *change* — a first release, a first external contributor, a hundredth upstream merge. It has no
  ability to post twice about the same fact.
- **Platform-native, never cross-post spam.** A Reddit post that reads like a launch announcement
  is removed and damages the account. Each platform's norms are part of the layer, not an
  afterthought.
- **Affiliation disclosed.** You may say you built the thing. You may not pretend you didn't.

---

## The laws

Six laws, each with the mechanical guard that makes it more than a paragraph:

1. **Nothing is asserted that can be measured.** A credibility claim in the reviewer packet carries
   its collector's reading and the timestamp of that reading, or it does not appear. *Guard: the
   packet renderer refuses any value not produced by a collector.*
2. **No manufactured engagement.** The engine never buys stars, buys accounts, runs exchange
   schemes, self-stars, or pads a contribution graph — and it may not be configured to. This is not
   a moral aside: every open-source program's terms disqualify it, every platform's rules prohibit
   it, and the cost of being caught is the permanent loss of the very thing being bought. *Guard:
   the distribution layer's event source is the ledger only; it has no code path that increments a
   metric.*
3. **Readiness before reach.** The distribution layer refuses to fire for a repository that has not
   passed the readiness floor. *Guard: the operation's command checks the readiness report and
   exits non-zero, which fails the lane.*
4. **One flagship at a time.** *Guard: the ledger marks every non-flagship repo `floor` and the
   funnel only routes `good first issue` for the flagship.*
5. **The reviewer's ten minutes.** The packet is ordered by what a stranger checks first, and every
   claim is one link from its proof. *Guard: a claim without a verifiable URL is a lint finding.*
6. **Universal engine, operator goal.** This repository is the universal distribution and carries
   no operator's context: no accounts, no credentials, no channel ids, no target-repo lists, no
   deployment notes. The engine here works for any maintainer and any declared goal; the *goal*
   lives in the operator's `$HOLON_HOME`. *Guard: the checklist on every close, already enforced.*

---

## The routines

The engine runs on Holon's own recurring-work machinery — `holon operation add` for the jobs in the
cheapest lane that does them reliably (script, fast, full) and `holon schedule add --kind wake` for
the work that needs a body. The classifier enforces the lane; an operation that could be a script
and wakes a body anyway is refused.

| Routine | Cadence | Lane | What it does |
|---|---|---|---|
| `credibility.measure` | weekly | `script` | run the collectors, write the ledger, emit the gap report. The heartbeat of the system: every other routine reads its output. |
| `credibility.readiness` | weekly | `script` | audit every public repo's surface, emit the readiness matrix and the ordered fix list. |
| `credibility.upstream-hunt` | weekly | `full` | pick the next upstream defects from the maintainer's own bug reports and dependencies, file the fix. **This is the routine that makes the threshold true.** |
| `credibility.funnel-triage` | daily | `fast` | answer every new issue within the SLA, route what the maintainer will not do to `good first issue`. |
| `credibility.reviewer-packet` | monthly | `script` | render the packet and diff it against last month; the diff is the progress report. |
| `credibility.distribution` | on ledger change | `full` | post a real event to the platforms, once, spaced, with the readiness floor already passed. |

They are declared as operations, not as crons on a host: Holon's scheduler is the single source of
timing, which means an operation's cadence, lane and budget are inspectable in one place and a
disabled routine is visible rather than silently dead. Example declaration for the heartbeat:

```sh
holon operation add --dept oss-growth --title "credibility.measure" \
  --intent "measure every declared credibility criterion from public APIs and write the gap report" \
  --cron "0 6 * * 1" --lane script \
  --command "python3 tools/credibility/measure.py --goal \$CREDIBILITY_GOAL --out exports/credibility" \
  --why "every other routine reads the ledger; without it the engine is guessing" \
  --task-class script --risk low --deliver telegram:<chair channel>:<lane>
```

The goal file, the channel ids and the operator's own target list are instance facts and belong in
`$HOLON_HOME`, never here — the distribution is the engine, not one maintainer's campaign.

---

## The scaling path

What "scaling" honestly means for this engine, in order:

1. **One goal, one flagship, one person.** The v1 is a single operator running a weekly measurement
   and an upstream hunt against a handful of dependencies. Scaling here means the routine survives
   a busy week, not that it grows.
2. **Many repositories.** The readiness pass is idempotent and read-only, so it scales by adding
   repos to the exported list. The floor is cheap; only the flagship gets the funnel.
3. **Many maintainers.** The engine carries no operator context precisely so a second person can
   point it at their own goal file and their own repositories. A generic engine is the only kind
   that scales past its author — which is also why the goal is config, not code.
4. **Automation of the funnel.** Triage drafts get proposed, never sent; a human approves. The
   moment triage answers itself without review, the funnel's promise becomes a lie.

---

## What this engine will not do

- **It will not make a repository credible that is not.** No amount of distribution fixes a project
  nobody can build. The readiness pass exists to say so out loud.
- **It will not manufacture engagement, at any cadence, under any configuration.** Law 2 is the
  engine's spine: a star count that was bought is worse than no star count, because it converts a
  true statement into a false one.
- **It will not chase the contributor threshold first.** Twenty external contributors merged is an
  *output* of the funnel working for months, not an input. Chasing it directly produces the padded
  graph that law 2 forbids.
- **It will not optimise for stars.** They are logged, not targeted. Optimising for them produces
  the one artefact this repo's author could not defend publicly — and the reviewer packet is the
  public defence.

---

## Build order

The order that makes the engine real rather than aspirational, each step leaving a working routine
behind it:

1. `tools/credibility/collectors.py` — the GitHub and registry readers, with caching.
2. `tools/credibility/ledger.py` — criteria, measured values, gaps, the reviewer packet.
3. `tools/credibility/readiness.py` — the surface audit across every public repo.
4. The `credibility.measure` and `credibility.readiness` operations, running weekly.
5. `credibility.upstream-hunt` — the routine that actually closes the gap.
6. `credibility.funnel-triage`, `credibility.reviewer-packet`, `credibility.distribution`.

Steps 1 and 2 ship first because **an engine that cannot tell you where you stand is not an
engine, it is a mood.** The rest is execution of a plan the ledger has already priced.
