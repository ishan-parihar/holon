# CONTEXT PACK — context-pack-2026-11-19-round2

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


# SECTION A-DELTA

# FILE: research/audits/context-pack-2026-11-19-round2/A-DELTA.md (lines 1,44)

# DELTA — what landed on the architecture since it was specified, and what it found

The last round to look at this architecture as a whole was the 2026-11-16 audit. Since then the
repository took **85 commits**. This section is a fact table, not a narrative: each row names the
commit that closed it. Evidence class is `[PRIOR]` (the commit message is the artefact) unless a
row says `[LIVE]`.

## The two-drives programme, completed and then audited [PRIOR]

Seven specified items all landed, then a red-team audit found ten defects in the result — and
every finding was closed in the same programme (`052d64f` era; rows are commits, not intent):

- `3f768bc` Differentia + Assay + the three gates · `fd78639` the promotion ladder with an undo
  that undoes (`7deb5c6`: the undo survives a crash; one path holds one graft) · `3c5318e` the
  exploration rate counted each variation twice · `9244391` the census has a reader, second
  renderer deleted · `6dcf1ce` the census guard — stays off the heartbeat · `3a17690` memory
  expiry undoable from the command line · `a58b7cb` one question per cause, not two.

## Independent audit seams added since [LIVE]

- `6c5c85a` raises `telegram.{token,buttons,contract}` in `holon doctor` as **errors** — the
  Chair's dashboard surface is now a hard blocker, not a silence. Mutation-proved.
- `f1d1a2c` a restart no longer forgets what the tap surface was doing (offset advanced before
  the handler ran; the armed confirmation lived only in memory).
- `13ab2d5` the dashboard token was outside every backup; carried now, restored at 0600.
- `39bae01` `holon doctor` exits 1 when it has findings — the health screen read "no findings"
  BECAUSE of 23 errors; the surface now treats a JSON answer as an answer.
- `f0c6fe5` eight of nine nav buttons rendered a status screen; the button contract is now a
  cross-seam test, and `surface.vocab` is promoted from warning to **error** (`376c8f9`, tree
  has zero restatements).
- `3b7f7b3`/`54e3467` one renderer for the Telegram surface; a chunker that cannot eat the
  buttons; a single unbalanced backtick no longer destroys a message.

## Migrations widened after applied

- `a680c97` landed the vocabulary (`repair` stage) toward which migration `0032` had already
  been applied — the live instance had been refusing every kernel call since 2026-11-18T00:09
  because the CHECK accepted a word `vocab.py` did not know. [LIVE]

## Reading it

The delta is the argument this round probes: a system whose spec is executed end-to-end and then
red-teamed is a different thing from a spec left on paper. Whether the *shape* is right — not
whether the programme caught up — is what this round asks.

# SECTION B-STATE

# FILE: docs/ARCHITECTURE.md (lines 1,222)

# Architecture

One page for the question "how does this thing work?" Written for an agent arriving to change
the kernel. It names each part by what it owns, what it may not touch, and the one document that
states its rules. Every claim here is checkable against the code in the same line.

## The shape

Holon is a **kernel** (a source distribution that ships no state) that runs an **organization**
inside an **instance** at `$HOLON_HOME` (SQLite + the Chair key + the harness homes). One process
at a time writes any database; nothing else opens it for writing.

```mermaid
graph TB
  subgraph instance["$HOLON_HOME — the instance (state lives here)"]
    WDB[("work.db<br/>29 tables")]
    MDB[("memory.db")]
    KB[("kb/")]
    HOMES["adapters/*/home<br/>harness sandboxes"]
  end

  subgraph kernel["the kernel (holon/ — no state, no harness named)"]
    CORE["core/<br/>vocab · contract · db · ids · paths"]
    EXEC["execution/<br/>work · org · bylaws · service"]
    CAP["capabilities/<br/>memory · kb · context · skills<br/>playbooks · decisions"]
    INT["integrity/<br/>lint · doctor · conformance<br/>backup · gc · keys"]
    CLI["cli.py + mcp.py<br/>the two interfaces"]
  end

  subgraph agents["the bodies (adapters/ — harness-specific)"]
    DRV["drivers/<br/>jcode · operant · ..."]
    ISO["isolation.py<br/>runner · broker"]
  end

  CLI --> EXEC
  MCP["mcp.py"] --> EXEC
  EXEC --> CORE
  EXEC --> CAP
  EXEC --> INT
  EXEC --> WDB
  CAP --> MDB
  CAP --> KB
  EXEC --> DRV
  DRV --> ISO
  ISO --> WDB
```

## The one rule that shapes everything

**One writer per database.** `holon.execution.work.Work` is the *only* writer of `work.db`; `holon
.capabilities.memory.Memory` is the only writer of `memory.db`; `holon.capabilities.kb` the only
writer of `kb/`. Every other capability opens them read-only. Law 3 in `AGENTS.md`, enforced by
`holon lint`. It is why the system can be audited at all: there is exactly one place a status
change, a lesson or a knowledge entry can come from, and it logs a hash-chained event when it does.

Corollary: a new capability that needs its own store opens its own file. It never reaches into
another capability's.

## Where things live

| Package | Owns | Never does |
|---|---|---|
| `holon/core/vocab.py` | every enumeration: roles, stages, statuses, lanes, kinds | — (nothing else may define one) |
| `holon/core/contract.py` | a stage's result envelope, and its validators | reach a database |
| `holon/core/db.py` | SQLite connect, migrations, the hash-chained audit trail | decide policy |
| `holon/core/ids.py` | typed ids (`tsk_`, `run_`, `emp_`, `dept_`) | — |
| `holon/core/paths.py` | every path inside `$HOLON_HOME` | — |
| `holon/execution/work.py` | the work graph: tasks, task_needs, outputs, runs | hire, grade or judge |
| `holon/execution/org.py` | departments, employees, authority, evidence-based reviews | open a run |
| `holon/execution/bylaws.py` | role → stage mapping, profiles, slots | read the database directly |
| `holon/execution/autonomy.py` | what each actor may approve | mutate the graph |
| `holon/execution/service.py` | the kernel: the rules engine, claims, ingestion, sampling, triggers, metrics | — (it composes the rest) |
| `holon/execution/security.py` | the Chair key, employee keys, run tokens | spawn a harness |
| `holon/execution/isolation.py` | the trust boundary: the runner, the broker, the setup plan | name a harness |
| `holon/execution/drivers.py` | how one agent turn is run and its result read | know which department |
| `holon/execution/ventures.py` | reading a venture's artifacts into the kernel | decide approval |
| `holon/capabilities/memory.py` | institutional memory (scopes, kinds, promotion) | write `work.db` |
| `holon/capabilities/kb.py` | knowledge bases and their blueprints | — |
| `holon/capabilities/context.py` | the stage's context bundle | — |
| `holon/capabilities/skills.py` | the skills library (three layers) | — |
| `holon/capabilities/playbooks.py` | a job's protocol and rubric, versioned | — |
| `holon/capabilities/decisions.py` | the decision-model client; **every caller has a safe default** | block a run |
| `holon/integrity/lint.py` | the artifact rubric (twelve packs) | read live state |
| `holon/integrity/doctor.py` | live-state checks | check artifacts |
| `holon/integrity/conformance.py` | whether a harness speaks the contract | — |
| `holon/mcp.py` | the organization as MCP tools (stdio) | — |
| `holon/cli.py` | the command registry and its actor classes | — |

## The work graph

`tasks` is the only table that matters most. Every row is either a **work node** (`stage IS NULL`,
an outcome someone wants) or a **stage** (`stage = <a role's step>`, one unit by one role). Nodes
form a holarchy through `root_id` / `parent_id`; stages hang off their work node; `task_needs`
orders work against other work.

```mermaid
stateDiagram-v2
  [*] --> blocked: work waiting on dependencies
  [*] --> open: work added
  blocked --> open: every dependency done
  open --> waiting: shaped into children
  open --> done: closed
  open --> failed
  open --> cancelled

  state "stage lifecycle" as sl {
    [*] --> ready
    ready --> claimed: an employee claims it
    claimed --> done: their result verified
    claimed --> failed
    claimed --> cancelled
  }
```

A stage's pipeline is fixed by the bylaws (`research → shape → plan → approve → execute → verify`,
with `retro` appended by the kernel when a run fails), so an agent never invents the order: it
claims the next ready stage its roles may perform.

**Every status change goes through `Work._set`** (law 4), which appends a hash-chained row to
`events`. That is the entire audit trail; a change that bypasses it is a lint error.

## Interfaces: two, same rules

An agent reaches the organization either way, and both authenticate the same way:

```mermaid
sequenceDiagram
  participant Body as a harness body
  participant I as CLI (holon claim/submit) or MCP (holon_*)
  participant W as Work / Service
  participant DB as work.db

  Body->>I: run token or employee key
  I->>W: Claimant(token_hash)
  W->>DB: BEGIN IMMEDIATE, one stage claimed, a run opened
  W-->>Body: the stage, its brief_dir, policy.json
  Body->>Body: does the work (its harness)
  Body->>I: the result envelope
  I->>W: validate, check, judge, settle
  W->>DB: events, outputs, runs — one transaction each
```

The worker-facing difference is small and deliberate: the CLI is for pull mode (any runtime can
`holon claim`), the MCP server is for harnesses that mount it. **Both are confined to the same
claim query**, so an interface can never grant more than the graph itself allows.

## The trust boundary

Off by default, and `holon doctor` warns until it is on. The point is that **no harness ever sees
the Chair key**: agents run as their own Unix user, through a runner, reaching the organization
only through a broker on an abstract socket.

```mermaid
graph LR
  subgraph trusted["the kernel's user (the Chair's)"]
    K["holon"]
    KDB[("work.db<br/>memory.db")]
    CHAIR[("Chair key<br/>0600")]
    K --> KDB
    K --> CHAIR
  end
  subgraph untrusted["the agent user"]
    B["a harness body"]
  end
  R["runner<br/>@holon-runner-<instance>"]
  BR["broker<br/>@holon-broker-<instance>"]
  B -->|"claim, submit, msg"| BR --> K
  K -->|"spawn, as the agent user"| R --> B
  B -. "cannot reach" .-> CHAIR
  B -. "cannot reach" .-> KDB
```

## How the eight subsystems relate

```mermaid
graph TB
  ORG["org: who exists"] -->|has| DEPT["depts: the systems"]
  DEPT -->|reaches| SCOPE["scope: what may be touched"]
  DEPT -->|owns| KB["knowledge base"]
  ORG -->|performs| WORK["work: the graph"]
  WORK -->|produces| OUT["outputs + runs"]
  OUT -->|judged by| MEM["memory: what was learned"]
  OUT -->|shaped by| PB["playbooks: the protocol per job"]
  WORK -->|repeats as| RTN["operations: the clock"]
  WORK -->|closed by| CHK["checks + verifiers"]
  ALL -->|watched by| DOC["doctor + lint"]
```

## Reading order for changing the kernel

1. `docs/INTENT.md` — the laws. If a change breaks one, the change is wrong.
2. `AGENTS.md` — the code map above, in more detail, plus the regression ledger.
3. `docs/BYLAWS.md` — every configuration key, with its default.
4. `docs/COMMANDS.md` — the generated command reference.
5. `docs/CONTRACT.md` — the harness contract, if you touch a driver or the submit path.
6. `tests/` — the real specification. Read the guard that covers what you're changing before
   you change it; a count belongs in the run output, not in a doc that outdates itself.

## The tests are the specification

`tests/` is organised by what it proves, not by what it imports: `test_pipeline.py` is the work
graph, `test_security.py` is who may act, `test_loops.py` is the feedback loops, `test_playbooks.py`
is the learning loop, `test_adapters.py` is the harness seam, `test_integrity.py` is the rubric
itself. A change to the graph, the contract, security or a driver needs its test **first**
(`AGENTS.md` law 9), and a defect found by a real run gets a guard and a ledger row in the same
commit.

## Extending it

The three common changes, and the exact seams:

- **A new command.** Add it with `@command(path, actor, help, ...)` in `holon/cli.py`. The actor
  class is required and asserted against `vocab.ACTOR_CLASSES` (law 8). Regenerate
  `docs/COMMANDS.md`; `holon lint` fails if you forget.
- **A new configuration key.** Add it to `DEFAULT_CONFIG` in `service.py` and a row to
  `docs/BYLAWS.md` §6; the `bind.config` lint rule fails until both exist.
- **A new gate on the work graph.** A `Rules` method in `service.py`, called from the point in
  `Work` that changes the status — never a parallel mutation. Its guard goes in `tests/`, and its
  defect goes in the `AGENTS.md` ledger with a test name.

All three are checked by `holon lint --strict`, so the change is incomplete until the tooling
agrees.

# SECTION C-ASK

# FILE: research/audits/context-pack-2026-11-19-round2/C-ASK.md (lines 1,44)

# ASK — the decision open, and who owns it

One owner: the operator (the Chair). The round does not make the decision; it prices it.

## The question

**Is the Holon architecture architected, or accumulated?**

Concretely: does the design's own claim survive contact with the code? The claim is that Holon is
a *two-stack, one-writer, kernel-only* organisation runtime whose rules are **enforced by gates
that cannot be silently bypassed**, not a script with organoleptic ambition.

## What "effectively architected" means here — so the reviewer can disagree precisely

1. **The layers hold.** `core/` (enumerations, contracts, db) ← `execution/` (work graph, org,
   kernel) ← `capabilities/` (memory, kb, context, skills, decisions) ← `integrity/` (lint,
   doctor, backup) ← `cli.py`/`mcp.py`. If the code imports against that direction, the claim
   fails.
2. **State ownership is one-writer per store, everywhere.** `Work` writes `work.db`; `Memory`
   writes `memory.db`; `kb/` has its own writer; the audit trail is the hash-chained event log.
   A new capability reaching into another's store is the failure mode the design names.
3. **The gates are load-bearing, not decoration.** Every enumeration is a `vocab.py` member;
   every status change goes through `Work._set`; every command is actor-class asserted. Are they
   actually closed?
4. **The trust boundary is honest about being off by default**, and the tooling tells the truth
   about what it measures (`doctor` vs `lint` are split by purpose; read-only has labelled
   caches).
5. **The review test is fit for purpose.** The repo's claim "the tests are the specification"
   — is that true of *this* system's actual failure modes, or is it true of the easy ones?
6. **The boundaries the design refuses are real.** Two stacks, never one (this repository is A;
   the Hermes/Paperclip/organisism runtime is B). A reviewer must not import A's problems into B
   or vice versa.

## Non-goals

- Not "is the product the right product" — product judgement stays with the Chair.
- Not a line-review of any file; the pack carries a census, not 14k lines of code.
- Not "judge the 2026-11-18 repair programme's deliverables" — its own red-team closed them.

## What would change the answer

If the reviewer finds the architecture *accumulated* — i.e., the layers and one-writer invariants
are one aspiration the code approximates but the gates do not actually hold — say so and name the
smallest set of changes that would make them load-bearing.

# SECTION D-LAW

# FILE: docs/INTENT.md (lines 1,100)

# Intent

Holon is an agentic operating system that runs as an organization: a self-healing,
self-evolving company of persistent AI employees, organized in departments under heads, led by a
CEO, governed by a charter and supervised by a human Chair. Every piece of work leaves the
company smarter than before. Knowledge accumulates in employees, departments and the company,
and the feedback loops between them produce intelligence no single agent has, which in turn
evolves the operating system itself.

It is **not** a task runner that hires anonymous contractor agents that do a job and vanish.
Contractors add nothing up. Employees do: they keep an identity, roles, a memory, a record,
colleagues and a manager.

## The organization

```
CHAIR (the human) — sets the charter, approves what it reserves, steers priorities
  └── CEO (executive office: strategy, audit, charter)
        ├── Head, department A — shapes and approves its work, staffs it, reviews it
        │     ├── employee (researcher, planner, executor, verifier, steward slots)
        │     └── employee  ←→  colleagues message each other and ask other departments for work
        └── Head, department B …
```

Every department, the executive included, is a copy of the same bylaws (docs/BYLAWS.md):
six roles, a profile of slots, a pipeline, tailored skills, and an autonomy policy.

## Every word is a mechanism

| Term | What it is | Mechanism |
|---|---|---|
| Chair | the human principal; final approver; owns the charter and the Chair key | `holon init`, `holon plan approve` |
| CEO | the head of the executive department; plans and approves company-level work | `execution.org.Org.ceo` |
| Department | mission, head, profile, memory scope `dept:<slug>` | `holon dept create` |
| Head | owns a department's outcomes: shapes work, approves within authority, staffs | `execution.work.Work.submit_shape` |
| Employee | persistent identity: roles, job description, manager, memory `emp:<id>`, record | `holon hr hire`, `holon emp card` |
| Role | one of six functions, each performing pipeline stages | `core.vocab.ROLE_STAGES` |
| Work | a node in the holarchy: a pipeline of stages and/or child work | `execution.work.Work.add_work` |
| Orchestration | the multi-agent loop above turning one outcome into claimed, leased, judged and learned work: decide, claim, dispatch, judge, consolidate | `execution.service.Kernel.dispatch`, `execution.work.Work.claim`, `execution.bylaws.stages_for` |
| Delegation | a plan's decomposition into child work in any department, with order | `execution.work.Work.decide` |
| Interaction | messages and cross-department requests that become work there | `holon msg send`, `holon msg request` |
| Review | an employee's record computed from evidence, not narrative | `holon hr review` |
| Earned authority | approval rights that grow with verified results and shrink on failures | `execution.org.Org.earned_authority_change` |
| Probation | a new hire's period, ended by a confirmation their head decides | `execution.service.Kernel.triggers` |
| Collective intelligence | lessons promoted from employees to departments to the company | `capabilities.memory.Memory.promote_recurring` |
| Self-healing | leases, retries, stale-plan detection, incident work when runs keep dying or failing | `holon tick` |
| Self-evolving | retros whose actions become work that changes skills, staffing and the bylaws | `execution.work.Work.submit_retro`, `execution.service.Kernel.apply_skill_changes` |
| Integrity | artifact rubric, live-state checks, and machine checks on every result | `holon lint`, `holon doctor`, `execution.service.Kernel.run_checks` |
| Lane | how work runs, cheapest first: a script the kernel runs, one fast session for operation work, or the full pipeline. The classifier picks it; with no decision model configured, one-off work lands in `full` | `execution.work.Work.fast_track`, `execution.service.Kernel.run_script` |
| Operation | a recurring job (a cron job) in the cheapest lane that does it reliably, approved once | `holon operation add`, `execution.work.Work.instantiate_recurring` |
| Rubric | what each result of a job is judged on, by a decision model before any verifier is spent | `execution.service.Kernel.judge` |
| Gold standard | the last verified result of the same job: shown to its executor and its judge | `execution.work.Work.gold_standard` |
| Playbook | a job's protocol and rubric as a versioned department skill, refined from its own evidence after verification | `capabilities.playbooks.read`, `holon playbook show` |
| Objective | an outcome pursued over time: decomposed into work and operations, reviewed against its key results until met | `holon objective add`, `execution.service.Kernel._objective_reviews` |
| Smoke check | a command proving the infrastructure a department runs on works; a critical failure stops its agents | `holon smoke`, `execution.service.Kernel.smoke_blocked` |
| Trust boundary | agents run as their own Unix user and reach the organization only through the broker | `execution.isolation.serve_broker`, `holon isolation plan` |
| Decision model | a fast classifier with calibrated probabilities for lane choice, judging, triage and routing | `capabilities.decisions.Decider`, `holon classify` |
| Scope fence | which memory scopes an employee writes directly: own emp:/dept:, a class their department performs, their own project scopes; steering kinds in shared scopes are consolidation-or-Chair-only | `holon memory add` (employee fence), `capabilities.memory.Memory.promote_recurring` |
| Joined recall | one deterministic answer fusing memory, episodes, skills, playbooks and verified results — the pull-mode counterpart of the context bundle | `holon recall`, `capabilities.skills.Library.search` |
| Lineage | an item's provenance graph: supersedes chain, derived-from sources, links | `holon memory show` |
| Law surface | the distribution's own law docs, served read-only to every agent (distilled copies stay checked by lint) | `holon law show`, `integrity.lint.pack_drift` |
| Knowledge base | a department's own records with a lifecycle and a history: one git repository the kernel writes, one commit per write, and its wake text in the bundle | `holon kb seed`, `holon kb run`, `capabilities.kb.wake_for_dept` |

## The feedback loops

| Loop | Sensor | Actuator (always work or memory) | Mechanism |
|---|---|---|---|
| Heal (minutes) | leases, driver exits, schedule failures | stage back on the board; incident work for IT | `holon tick` |
| Rework (per work) | verdicts, decisions | `execute#n` or `plan#n` with the feedback in its context | `execution.work.Work.verify` |
| Employee (per run) | every stage's learnings and decisions | memory; record; earned authority | `capabilities.memory.Memory.consolidate` |
| Department (on failure, and periodically) | rework, failures, colleagues' proposals, metrics | a retro whose actions become department work | `holon metrics` |
| Playbook (per job, after verified runs) | judgments per criterion, verifier failures, judge/verifier disagreements | refinement work that rewrites the protocol and rubric; the next version is judged | `execution.service.Kernel._playbook_refinements` |
| Objective (per cycle of its pool) | the pool's results against the key results | new work, new operations, refinement; closing the objective | `execution.service.Kernel._objective_reviews` |
| Company (on request) | department metrics, audit samples, promoted lessons | bylaws and charter changes, approved like any work | `holon audit samples` |

## Design laws

1. **Harness-agnostic.** Employees run on any harness; the kernel names none, and harnesses plug
   in through adapters that pass `holon adapter test`.
2. **Persistent identity, portable body.** Identity and memory belong to the organization, so an
   employee can change harness and keep its career.
3. **Every word is a mechanism** (the tables above, checked by `holon lint`). A term with no
   mechanism is deleted or marked planned.
4. **Authority is explicit and authenticated.** What the Chair, the CEO and each head may approve
   is data, enforced by the pipeline, and every CLI call is authenticated.
5. **Learning is measured, not narrated.** Promotion, reviews and retros use counted evidence,
   each metric paired with a counter-metric.
6. **The organization changes itself only through its own pipeline**, under the same approvals as
   any other work.
7. **Two stacks, never one system.** Holon is a *whole* organization, not a component of someone
   else's. It does not run, embed, extend or depend on any other agent runtime: the Chair's
   production venture runtime (its own scheduler, its own agent org, its own delivery channels) is
   a **separate program**. They use the same words — "departments", "operations", "employees",
   "ventures" — and that shared vocabulary is not shared infrastructure. **A finding about one is
   never evidence about the other**, a gap in Holon is Holon's to close, and Holon's work never
   waits on the other program's state. Where a document describes Holon as the operating system
   *for* another system's ventures, that is a **proposal awaiting a decision**, never a fact about
   what is running today. The scope statement and the A-side gap list sit in the operator's
   own overlay as `docs/design/` records kept outside every distribution, because the law above is
   the part every distribution carries.

# FILE: docs/decisions/AD-001-the-outbound-gate-is-fail-closed.md (lines 1,25)

---
id: AD-001
status: active
title: the outbound gate is fail closed
binding: "gate-closed"
subject: "~/holon/capabilities/crm"
waiver: ""
falsifier: "a send path resolves outside the crm capability, or the canonical policy is missing or open"
evidence: "the migration's T3: the gate resolved a path that did not exist in the Holon home and was closed by accident"
---

# AD-001 — the outbound gate is fail closed

**The invariant.** a send path resolves outside the crm capability, or the canonical policy is missing or open. If that condition is ever observed, the invariant is violated:
the bound check fails, an incident opens against this record, and the repair closes it with the
check still registered.

**The binding.** `gate-closed` — a `[checks.class]` entry in `holon.toml` whose commands run on the heartbeat.

**The subject.** `~/holon/capabilities/crm`

**The evidence.** the migration's T3: the gate resolved a path that did not exist in the Holon home and was closed by accident.

**Why this is a record and not prose.** A decision that nothing executes decays; the check is the
decision, and this file is its name.

# FILE: docs/decisions/AD-002-no-live-surface-depends-on-the-retired-tree.md (lines 1,25)

---
id: AD-002
status: active
title: no live surface depends on the retired tree
binding: "no-organism-path"
subject: "~/holon"
waiver: ""
falsifier: "a live surface (a script, a manifest, a check) names ~/organism/organism outside a comment or trash"
evidence: "the migration: 57 references at the start of the deprecation, 0 in the live surfaces at the end of it"
---

# AD-002 — no live surface depends on the retired tree

**The invariant.** a live surface (a script, a manifest, a check) names ~/organism/organism outside a comment or trash. If that condition is ever observed, the invariant is violated:
the bound check fails, an incident opens against this record, and the repair closes it with the
check still registered.

**The binding.** `no-organism-path` — a `[checks.class]` entry in `holon.toml` whose commands run on the heartbeat.

**The subject.** `~/holon`

**The evidence.** the migration: 57 references at the start of the deprecation, 0 in the live surfaces at the end of it.

**Why this is a record and not prose.** A decision that nothing executes decays; the check is the
decision, and this file is its name.

# FILE: docs/decisions/AD-003-every-capability-answers-its-own-contract.md (lines 1,25)

---
id: AD-003
status: active
title: every capability answers its own contract
binding: "units-answer"
subject: "~/holon/bylaws/units"
waiver: ""
falsifier: "a capability's manifest probe exits non-zero"
evidence: "the 2026-11-14 probe audit: 4 of 46 red, 2 real copy defects, 2 probes that measured the world"
---

# AD-003 — every capability answers its own contract

**The invariant.** a capability's manifest probe exits non-zero. If that condition is ever observed, the invariant is violated:
the bound check fails, an incident opens against this record, and the repair closes it with the
check still registered.

**The binding.** `units-answer` — a `[checks.class]` entry in `holon.toml` whose commands run on the heartbeat.

**The subject.** `~/holon/bylaws/units`

**The evidence.** the 2026-11-14 probe audit: 4 of 46 red, 2 real copy defects, 2 probes that measured the world.

**Why this is a record and not prose.** A decision that nothing executes decays; the check is the
decision, and this file is its name.

# FILE: docs/decisions/AD-004-one-writer-owns-the-work-store.md (lines 1,25)

---
id: AD-004
status: active
title: one writer owns the work store
binding: "single-writer"
subject: "~/holon/execution/runtime/work.db"
waiver: ""
falsifier: "the store's integrity check fails, or a foreign key is violated"
evidence: "the single-writer DB pattern (the organism's meta-governance, restated as an invariant)"
---

# AD-004 — one writer owns the work store

**The invariant.** the store's integrity check fails, or a foreign key is violated. If that condition is ever observed, the invariant is violated:
the bound check fails, an incident opens against this record, and the repair closes it with the
check still registered.

**The binding.** `single-writer` — a `[checks.class]` entry in `holon.toml` whose commands run on the heartbeat.

**The subject.** `~/holon/execution/runtime/work.db`

**The evidence.** the single-writer DB pattern (the organism's meta-governance, restated as an invariant).

**Why this is a record and not prose.** A decision that nothing executes decays; the check is the
decision, and this file is its name.

# FILE: docs/decisions/AD-005-the-heartbeat-runs-the-chairs-own-checks.md (lines 1,25)

---
id: AD-005
status: active
title: the heartbeat runs the chairs own checks
binding: ""
subject: "~/holon/holon.toml"
waiver: "enforced by the doctor's own guards.empty check: this record is the rule that the others must be bound, so it has no command of its own"
falsifier: "no [checks.class] entry exists, or the guard registry is empty while classes are declared"
evidence: "measured 2026-11-14: 0 classes, 0 guards — the K-2 mechanism was built and switched off"
---

# AD-005 — the heartbeat runs the chairs own checks

**The invariant.** no [checks.class] entry exists, or the guard registry is empty while classes are declared. If that condition is ever observed, the invariant is violated:
the bound check fails, an incident opens against this record, and the repair closes it with the
check still registered.

**The binding.** NONE. This record is a meta-invariant: it is the *rule* that the other records must be bound, and its falsifier is checked by `holon doctor` (`guards.empty`).

**The subject.** `~/holon/holon.toml`

**The evidence.** measured 2026-11-14: 0 classes, 0 guards — the K-2 mechanism was built and switched off.

**Why this is a record and not prose.** A decision that nothing executes decays; the check is the
decision, and this file is its name.

# FILE: docs/decisions/AD-006-four-ratified-axes-and-a-three-process-core-thesis-replace-t.md (lines 1,74)

---
ID: "AD-006"
Title: "four ratified axes and a three-process core thesis replace the five-axis model"
Status: "Active"
Date: "2026-11-17"
Description: "four ratified axes and a three-process core thesis replace the five-axis model"
---

# AD-006: four ratified axes and a three-process core thesis replace the five-axis model

Immutable once numbered: a correction is a new record that supersedes this one.

## Context

The 2026-11-16 audit found five axes against four objectives with three overlaps: physical
wellbeing had **no axis** while carrying 1,832 evidenced rows, `systemic` had **no
objective** while 13 of the corpus's 48 lines existed to serve it, and `resourcefulness`
had only a partial claim on the material objective (997 rows). The audit offered three
repairs of the five-axis model.

The operator rejected all three and replaced the model. Their reasoning, in their words:
diet and activity already cover the physical aspect; mental and spiritual belong together
because the same attention moves through both; and the material axis *is* systemic — "assets
and liabilities, and the various systems, projects, and operational domains, in the material
realm". They added the premise the five-axis model never had: **three processes move every
axis** — healing (entropy reduction so the substrate works), evolution (catalyst throughput
until the paradigm is transcended), sophistication (the subject of the last stage becomes the
object of the next, negating deadweight and keeping earned structure).

## Decision

**Four axes replace the five.**

| axis | `lifeos_key` | origin |
|---|---|---|
| **Physical** | `axis-physical` | new — the body as substrate; the capture surface already covers it |
| **Immaterial / subjective** | `axis-immaterial-subjective` | merges `axis-psychological` + `axis-spiritual`; **subcategorized into lines later, not now** |
| **Material / systemic** | `axis-material-systemic` | merges `axis-resourcefulness` + `axis-systemic`; assets, liabilities, projects, operational domains, institutions |
| **Relational / social** | `axis-social` | survives, renamed |

**The telos now states the three processes**, in the operator's order, and the blueprint
seed declares the ratified model so a fresh init carries it. `AX-001`, `AX-002`, `AX-004`
and `AX-005` are superseded; `AX-003` is renamed. None of the five was ever ratified (all
`proposed`), so nothing in force is withdrawn.

**The lines are deferred.** They will be built from first principles against the four
ratified axes, not inherited from the corpus's 48 — the operator's explicit instruction.

## Consequences

- The five-axis model in `2026-11-16-the-axis-and-line-audit.md` §1 is superseded: its
  arithmetic was right and its conclusion was wrong, because all three of its repairs
  preserved a model the operator replaced.
- **The axis merge does not touch the capture surface.** The Life-OS's six *dimensions*
  (mind, spirit, body, resources, social, systems) are where a row lands; the four *axes*
  are where a person stands. Merging the axes removes a reading boundary, not a filing
  boundary — a reflection is still filed as mind, and read on the immaterial/subjective
  axis.
- The three processes are testable separately: healing by **entropy falling**, evolution
  by **throughput rising**, sophistication by **the previous subject becoming an object**.
  A review that cannot tell them apart is not reviewing the thesis.
- **The Notion migration is blocked** on the API being reachable: the five axis Goals in
  the Trajectory become four, and the scaffold's line→axis map is void until the lines are
  rebuilt.
- **What this record does not do:** it does not map lines to axes, does not create the
  three new axis entities, and does not touch the Life-OS's six capture dimensions.

## Orthogonality

no record owns the axis model itself; the 2026-11-16 axis audit is a design record that proposed three repairs of a model since replaced (recon R1117022950818: ad)

## Revisions

- 2026-11-17: created

# SECTION E-EVIDENCE

# FILE: research/audits/context-pack-2026-11-19-round2/E-EVIDENCE.md (lines 1,64)

# EVIDENCE — what has been measured, by whom, and what each number bounds

Every figure names its owner command. Evidence classes: `[LIVE]` = measured now; `[PRIOR]` =
recorded at a dated commit, unchanged since; `[UNCONFIRMED]` = not yet re-derivable this round.

## The structural census [LIVE 2026-11-19]
Produced by `measure_architecture.py` (committed beside this file), population = files tracked by
git under `holon/`, `tests/`, `adapters/`, `docs/`, `schemas/`, `scripts/`. Excluded:
`__pycache__`, `*.pyc`, `docs/RECORDS.md` and `docs/COMMANDS.md` (generated), the instance
home at all.

| top-level | files | lines |
|---|---|---|
| `holon/` (the kernel) | 138 | 42,253 |
| `tests/` | 91 | 35,832 |
| `docs/` | 174 | 38,555 |
| `adapters/` | 74 | 14,312 |
| `scripts/` | 7 | 9,457 |
| `schemas/` | 8 | 2,590 |

Kernel modules ≥400 lines (authored, not `__init__.py`):

| lines | module |
|---|---|
| 8,645 | `holon/vendor/genome.py` — **a vendored copy of the project-genome CLI** |
| 5,708 | `holon/execution/service.py` — the kernel: rules engine, claims, triggers |
| 4,205 | `holon/cli.py` — the command registry |
| 2,076 | `holon/integrity/lint.py` |
| 1,799 | `holon/execution/work.py` — the work graph (one writer of `work.db`) |
| 1,754 | `holon/integrity/doctor.py` |
| 1,426 | `holon/execution/isolation.py` — the trust boundary |
| 880 | `holon/execution/variation.py` — Branch E |
| 718 | `holon/capabilities/memory.py` — the only writer of memory.db |
| 581 | `holon/integrity/balance.py` — the four readings |

## The test specification [PRIOR 2026-11-18, full run]
`python3 -m unittest discover -s tests -t .` → **1,847 tests, 9 failures**, all attributed to
concurrent sessions (`test_token_economy`, `test_playbooks`, `test_isolation_redteam`,
`test_integrity.Lint` — none in this kernel's graph/contract/security paths). Modules touched by
this round's fixes: 33/33 `test_telegram_surface`, 50/50 `test_tg_render`.

The full suite is being re-measured now; this row says PRIOR until it lands.

## The integrity gates [LIVE 2026-11-19]
- `holon lint --strict` on a scratch home: **0 errors** (215 warnings as of 2026-11-18 post-
  promotion; re-check after the promotion: 217 warnings). A planted restatement of a
  kernel enumeration reports severity **error** (verified by executing the pack on a fixture).
- `holon doctor` on the live instance: the three dashboard checks pass silently when healthy.
  Stopping the unit raises `telegram.buttons` as an **error** — proving the silent-buttons
  failure class is now detected (the digest keeps arriving while no button is answered).

## The one-writer claim [PRIOR]
Enforced by `holon lint` (law 3): one capability opens `work.db` writeable; `Memory` writes
`memory.db`; `kb/` has its own writer; every status change goes through `Work._set` which appends
the hash-chained event. The re-open exception (`Work.replan`) is documented as load-bearing
(`work.py`, law 4 in AGENTS.md).

## What this evidence does NOT bound
- **The runtime's lived behaviour** — the numbers above are repository-state, not the behaviour
  of a 2-minute heartbeat under failure. An audit of `doctor`'s isolation probe would be needed
  for that.
- **The organisation's contents** — departments, employees, incidents, work items are instance
  state at `$HOLON_HOME`, deliberately never in this evidence.
- **The second stack (B)** entirely.

# FILE: research/audits/context-pack-2026-11-19-round2/measurement.json (lines 1,108)

{
  "adapters": {
    "files": 74,
    "lines": 14312
  },
  "docs": {
    "files": 174,
    "lines": 38555
  },
  "holon": {
    "files": 138,
    "lines": 42253
  },
  "kernel_modules_over_400_lines": [
    {
      "lines": 8645,
      "path": "holon/vendor/genome.py"
    },
    {
      "lines": 5708,
      "path": "holon/execution/service.py"
    },
    {
      "lines": 4205,
      "path": "holon/cli.py"
    },
    {
      "lines": 2076,
      "path": "holon/integrity/lint.py"
    },
    {
      "lines": 1799,
      "path": "holon/execution/work.py"
    },
    {
      "lines": 1754,
      "path": "holon/integrity/doctor.py"
    },
    {
      "lines": 1426,
      "path": "holon/execution/isolation.py"
    },
    {
      "lines": 1184,
      "path": "holon/bylaws/units.py"
    },
    {
      "lines": 880,
      "path": "holon/execution/variation.py"
    },
    {
      "lines": 718,
      "path": "holon/capabilities/memory.py"
    },
    {
      "lines": 651,
      "path": "holon/capabilities/context.py"
    },
    {
      "lines": 581,
      "path": "holon/integrity/balance.py"
    },
    {
      "lines": 557,
      "path": "holon/execution/ventures.py"
    },
    {
      "lines": 539,
      "path": "holon/core/contract.py"
    },
    {
      "lines": 510,
      "path": "holon/execution/org.py"
    },
    {
      "lines": 442,
      "path": "holon/migrations/work/0004_work_graph.py"
    },
    {
      "lines": 433,
      "path": "holon/execution/drivers.py"
    },
    {
      "lines": 424,
      "path": "holon/integrity/backup.py"
    },
    {
      "lines": 403,
      "path": "holon/execution/schedules.py"
    },
    {
      "lines": 400,
      "path": "holon/execution/automations.py"
    }
  ],
  "schemas": {
    "files": 8,
    "lines": 2590
  },
  "scripts": {
    "files": 7,
    "lines": 9457
  },
  "tests": {
    "files": 91,
    "lines": 35832
  }
}

# SECTION F-ANALYSIS

# FILE: AGENTS.md (lines 1,203)

# AGENTS.md — holon (the distribution)

## Contents

- [Map](#map)
- [Laws](#laws-enforced-by-holon-lint-holon-doctor-and-the-tests)
- [Verify a change](#verify-a-change)
- [Working on the kernel without losing context](#working-on-the-kernel-without-losing-context)
- [The universal repo and the personal overlay](#the-universal-repo-and-the-personal-overlay)
- [Regression ledger](#regression-ledger)

This is the kernel source, not an instance: no state lives here, and instances live at
`$HOLON_HOME`. If you were handed a Holon brief, read its `BRIEF.md` instead. This file is for
agents changing the kernel itself: where things are, and the laws every change must keep.

**Start here:** `docs/INTENT.md` (what Holon is), then this file. The reading order for a new
agent is at the end.

## Map

| Path | Owns |
|---|---|
| `holon/core/vocab.py` | every enumeration (roles, stages, statuses, kinds); nothing else may define one |
| `holon/core/contract.py` | the result contract per stage; validators and `schemas/` are generated from it |
| `holon/core/{db,ids,paths}.py` | SQLite, migrations with checksums, the hash-chained audit trail, ids, instance paths |
| `holon/execution/work.py` | the work graph; **the only writer of tasks, task_needs, outputs, runs** |
| `holon/execution/org.py` | departments, employees, authority, evidence-based reviews |
| `holon/execution/bylaws.py`, `holon/bylaws/*.toml` | role → stage mapping, profiles, slots |
| `holon/execution/autonomy.py` | the autonomy policy |
| `holon/execution/service.py` | the kernel: bylaws rules, claims, ingestion, sampling, triggers, metrics |
| `holon/execution/security.py` | the Chair key, employee keys, run tokens |
| `holon/execution/{briefs,drivers,grading,schedules,staleness,cron}.py` | the harness contract and scheduling |
| `holon/execution/isolation.py` | the trust boundary: the runner (agent processes as the agent user), the broker (the organization for agents), setup plan and doctor's probe |
| `holon/capabilities/{memory,context,skills}.py` | memory (**only writer of memory.db**), context bundles, the skills library |
| `holon/capabilities/playbooks.py` | playbooks: a job's protocol and rubric as a versioned department skill (refined by the kernel's loop) |
| `holon/capabilities/decisions.py` | the decision-model client (`[classifier]`): lane choice, rubric judge, triage, routing; every caller has a safe default |
| `holon/skills/` | the standard skills library; role skills hold the stage briefs |
| `holon/integrity/{lint,doctor,conformance,backup}.py` | the rubric, live-state checks, adapter conformance, backup/restore |
| `holon/mcp.py` | the organization as MCP tools (stdio), for harnesses that mount MCP servers |
| `holon/cli.py` | the command registry and its actor classes |
| `adapters/<harness>/` | everything harness-specific: driver, installer, identity and skills sync |
| `adapters/systemd/` | the heartbeat timer (`holon tick` every 2 minutes) |
| `adapters/notion/` | the Chair's dashboard: a live Notion mirror (not a harness); tested against `tests/fake_notion.py` |
| `install.py` | cold start or upgrade of a machine: instance (SQLite + Chair key), launcher, Notion databases, user units; `tests/test_install.py` |
| `docs/` | INTENT, BYLAWS, CONTRACT: the kernel's reference and law docs |
| `docs/design/` | scrubbed design records and audits; an audit's work list separates defects fixable now from changes that wait on the Chair |
| `TODO.md` | the register: open work items with their status and verdicts, seeded from the audit work lists (`scripts/genome status` is the supervised transition) |
| `docs/decisions/` | immutable decision records (AD-NNN), minted when the Chair ratifies a direction change; superseded only by a newer AD |
| `docs/archive/` | superseded docs, with a tombstone at the original path and a row in its `INDEX.md` |

## Laws (enforced by `holon lint`, `holon doctor` and the tests)

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is `Work.replan`, which reopens a **terminal** work (`failed` → `open`): `_set` refuses every transition out of `done`/`failed`/`cancelled` and a Chair replan is exactly that transition, so it writes the row and its event directly. That is deliberate and load-bearing — the alternative is a failed work the Chair cannot reopen — but it means the hash-chained event for a reopen is written by hand rather than by the primitive, so anything asserting on the chain must not assume `_set` is the only writer.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** This repository — the `holon` kernel, this overlay and the
    `project-genome` skill — is **A**. The Chair's production venture runtime (Paperclip, ZeroClaw,
    the Hermes organism, the VPS) is **B**. They share vocabulary ("departments", "operations",
    "employees", "ventures") and **nothing else**. A finding about one is never evidence about the
    other: a gap in A is A's to close, an outage in B is B's, and A's work never waits on B. The
    bridge between them (the ventures import) is a **separate, Chair-gated program**, not A's
    critical path. Read the dated `docs/design/` records in your own overlay — the operator's
    2026-10-20 A-side boundary record is where the scope statement and the gap list live — before
    reporting anything about "the organism", "the ventures" or "the migration".

## Verify a change

```sh
python3 -m unittest discover -s tests -t .
python3 -m holon --home "$(mktemp -d)" lint --strict   # zero errors and zero warnings before you commit
```

**A launcher that points at a checkout runs the working tree.** On an install whose `bin/holon`
symlinks into a checkout, the heartbeat timer imports whatever is on disk — so an edit that has not
been committed is live in production on the next tick, untested and unlinted, and a raise in it takes
dispatch, retros, incidents and the backup down with it. `holon doctor` reports this as `code.dirty`
(an error, so the loop opens an incident). Commit before you walk away, or point the launcher at a
release.

## Working on the kernel without losing context

- **CI** (`.github/workflows/ci.yml`) runs the same two commands on every push (Python 3.11 and
  3.13); a red run blocks nothing by itself, so look before you merge or deploy.
- **The heartbeat runs `holon doctor`** every `[healing] doctor_every_min`; a failing check opens
  an incident and reaches the Chair. Tests turn it off (`tests/helpers.py`) and test it explicitly.

- **Audit a seam by tracing, not by reading claims.** A design record's statement about code is a
  hypothesis: open the cited line and check its control flow. Follow one value through every
  consumer (the same field can mean "readable" to one and "writable" to the next), grep the
  other side of each seam for a reader, ask what an "empty means ungoverned" default does when
  it becomes non-empty, and read live state only with `--mode ro` and `holon doctor` before you
  conclude. Label each finding confirmed or plausible. The worked example, with its open work
  list, is `docs/design/2026-10-16-capability-layer-audit.md`.
- **Read the dated design records before changing a mechanism they cover.** They live in
  the operator's private overlay (`docs/design/` there; see the section below) — publish a record
  here only when it is scrubbed of operator context. Its universal lessons belong where they are
  enforced: the ledger below, the adapter READMEs, BYLAWS and CONTRACT. A design record superseded
  by a later one is moved to `docs/archive/` with a tombstone at its original path — never edited
  past its status line.
- **A defect found by a real run gets a guard test and a ledger row in the same commit.** The
  ledger in [`docs/REGRESSION.md`](docs/REGRESSION.md) is checked by `holon lint` (`ref.guard`):
  every row names a test, and every test it names must exist, so a guard cannot be deleted silently.
- **Real-harness lessons belong in the adapter's README** (what the harness does that the
  contract does not expect) and, when the kernel changed, in BYLAWS or CONTRACT.
- **An interface package is done only when one test crosses the seam with the other side's real
  artifact** — the kernel's real prepared run into the runtime, the runtime's real files into
  the kernel's `submit`. Unit tests that stub the seam mark phases "landed" that have never run.
- **A new config key is documented in `docs/BYLAWS.md` §6** or lint fails (`bind.config`).
- **After deploying to an instance:** pull, run the tests there, `holon doctor`, and re-run an
  adapter installer whose inputs changed (`[scope]`, model, notify); doctor reports `scope.drift`
  until you do.
- **Instance specifics stay out of the repo.** Hosts, paths, chat ids and keys live in the
  instance's `holon.toml` or the installer flags, never in code, skills or docs.

## The universal repo and the personal overlay

This repository is the **universal Holon**: usable by anyone, free of every operator's context.
Each operator — the Chair included — keeps a **private overlay repository**: a fork whose `main`
tracks this repo, plus a `personal` branch that adds their own `docs/STATUS.md` (deployments,
standing decisions, what is next) and dated `docs/design/` records. The overlay's `PERSONAL.md`
holds the sync and publish runbooks.

What that means for every change here:

- **Nothing personal lands in this repo**: no hosts, paths, chat ids, endpoints, model-gateway
  names, deployment notes, or the operator's other systems. Ops logs and design records with
  operator context live in the overlay; instance specifics in `$HOLON_HOME` (the law above).
- **Design records may be published here only scrubbed** — mechanism, decision and evidence
  without the operator's context.
- **A pull request is checked for the above before merge**; instance specifics are asked to move
  to the contributor's own overlay.
- **Upstreaming flows one way**: universal work is committed here first and the overlay pulls it
  by running `scripts/sync-public.sh` in the overlay checkout; nothing flows from an overlay into
  this repo except deliberate, scrubbed cherry-picks.
- **Instances move between machines with `holon backup` / `holon restore`**, never with git.
- **Publishing this repo requires the history-squash runbook** (in the overlay's PERSONAL.md):
  history that predates the split carries operator context and must never be pushed as-is.

### The two repos are synced by a script, never by hand

The overlay's `scripts/sync-public.sh` is the only way work moves between this public repo
and an overlay. It lives in the overlay, not here — run it from the overlay checkout, on
the `personal` branch:

```sh
scripts/sync-public.sh              # sync, gate, and push
scripts/sync-public.sh --no-push    # sync and gate, but do not push
```

What it does, in order: fast-forwards the overlay's `main` to this repo's `main`; merges
`main` into `personal`; checks the invariant that outside the overlay's file set, `personal`
equals `main`; runs the test suite and the strict lint; then pushes `main` and `personal`.
A red gate or a drifted file stops it before anything is pushed.

So the loop is: **make a universal change here, commit and push it, then run the script in
the overlay.** Do not hand-merge the public repo into the overlay, and do not copy files
between the two checkouts — the script is what keeps the branches, the invariant and the
gates in agreement, and a hand merge skips all three. When the script reports a conflict,
the rule is: overlay files keep the overlay's version, universal files take `main`'s, then
commit and run it again.

## Regression ledger

The ledger lives in [`docs/REGRESSION.md`](docs/REGRESSION.md): every defect a real run found, with
the guard that catches it again. It is its own file because this file is read by every agent that
starts work on the kernel, and the workspace truncates it at 65,536 bytes -- at 310 KB the oldest
rows were cut without a word. `holon lint` (`ref.guard`) checks that every row names a test that
exists, so a guard cannot be deleted silently.

## Reading order for a new agent

1. `docs/INTENT.md`: what Holon is and the laws.
2. This file: the code map, the laws lint enforces, the regression ledger.
3. `docs/BYLAWS.md` (departments, roles, configuration) and `docs/CONTRACT.md` (the harness
   contract).
4. The README of the adapter you touch (`adapters/<name>/README.md`), which records what the
   real harness does.
5. Any audit in `docs/design/` whose work list touches what you are changing: its §1 defects are
   yours to fix (tests first, guard + ledger row); its §2 changes wait on a decision.
6. In the operator's overlay (not public): `docs/STATUS.md` and the dated `docs/design/` records — the
   deployment, the standing decisions and the design history.
7. `TODO.md` (the register: what is open, what was decided, evidence for each verdict) and
   `docs/decisions/` (AD-NNN records of the Chair's ratified direction changes).

## Routing — blueprints

| question | answer lives in |
|---|---|
| how to run the `goal-pipeline` loop: its steps and the rules the schema enforces | `docs/playbooks/goal-pipeline.md` |
| what the operator is actually trying to achieve, in their own words | `genome show TL-0001` |
| what is driving it, and which drives have no outlet yet | `genome find eros` / `genome view eros-unspent` |
| which work serves the telos, and what is ready to be committed | `genome view initiatives-to-commit` |
| which means are moving and which are behind | `genome view vectors-off-target` |
| what is in the way | `genome view barriers-open` |
| what we know, and how sure we are | `genome find finding` |
| what the operator has ruled on, and what is still open | `genome q list` |
| how the pipeline is run, step by step | docs/playbooks/goal-pipeline.md |

# FILE: docs/CONTRACT.md (lines 1,407)

# The harness contract

## Contents

- [1. A run](#1-a-run)
- [2. Result envelopes](#2-result-envelopes)
- [3. Drivers (push mode)](#3-drivers-push-mode)
- [4. Leases](#4-leases)
- [5. Staleness](#5-staleness)
- [6. Identity](#6-identity)
- [6a. Messages](#6a-messages)
- [7. Adapters](#7-adapters)
- [8. Native tools (MCP)](#8-native-tools-mcp)
- [9. The read API (api_version 5)](#9-the-read-api-apiversion-5)
- [9a. External strategy stores (trajectory.db, logbook.db — dormant seam)](#9a-external-strategy-stores-trajectorydb-logbookdb--dormant-seam)
- [10. policy.json and refusals (H3+H5)](#10-policyjson-and-refusals-h3h5)
- [11. trajectory.json and usage (H4)](#11-trajectoryjson-and-usage-h4)
- [12. The supervisor protocol (H6)](#12-the-supervisor-protocol-h6)
- [13. Event triggers (H7)](#13-event-triggers-h7)

Everything a harness author needs to run Holon employees. The kernel guarantees this contract;
any agent runtime that honors it can work in the organization, and nothing else is required.
The ZeroClaw and Hermes adapters in `adapters/` are implementations of it, and
`holon adapter test <driver>` checks any harness against it.

## 1. A run

A run is one employee doing one stage of one piece of work. Push mode: `holon dispatch` (or the
heartbeat, `holon tick`) claims a stage for an employee and invokes its driver. Pull mode: an
employee session holding an employee key (`HOLON_KEY`) runs `holon claim`, works, and runs
`holon submit <run_id>`.

For each run the kernel writes `$HOLON_HOME/execution/runtime/runs/<run_id>/`:

| File | Written by | Content |
|---|---|---|
| `BRIEF.md` | kernel | the stage's instructions, rendered from the role skill's `briefs/<stage>.md` |
| `brief.json` | kernel | run, stage and work ids, role, posture, employee, every path below, the run's exported skills (`skills`), the run token (mode 0600) |
| `identity.md` | kernel | the employee's identity card, for harnesses that put it in the system prompt |
| `context.md` | kernel | the compiled context: role, work, earlier stages' outputs, memory, lineage; for a plan, the kernel-computed grade floor and approver |
| `envelope.schema.json` | kernel | this stage's exact result schema, rendered from the contract at claim — local, so a body never has to hunt for it inside the distribution |
| `result.json` | **agent** | the result envelope (§2) |
| `driver.log` | kernel | command, exit code, stdout and stderr (push mode) |

Environment in push mode:

| Variable | Value |
|---|---|
| `HOLON_HOME` | the instance root |
| `HOLON` | the kernel command to run from any shell (also `holon` on PATH) |
| `PYTHONPATH` | lets `python -m holon` find the kernel |
| `HOLON_RUN_ID`, `HOLON_TASK_ID` | the run and its stage node |
| `HOLON_STAGE`, `HOLON_ROLE` | research, shape, plan, approve, execute, verify or retro; the role that performs it |
| `HOLON_POSTURE` | `observe` (change nothing) or `act` (execute only) |
| `HOLON_EMPLOYEE_ID` | who is working |
| `HOLON_RUN_DIR`, `HOLON_RESULT_PATH` | this run's directory (where `policy.json`, `trajectory.json`, `usage.json` and refusals live) and where the result goes; `HOLON_BRIEF_DIR` is an alias of `HOLON_RUN_DIR` |
| `HOLON_RUN_TOKEN` | authenticates this employee for this run only (§6) |
| `HOLON_BROKER` | set under isolation (BYLAWS §11): the broker's address; `holon` sends every call there |
| `PYTHONUNBUFFERED` | set for the child: a harness that buffers its stdout loses everything it had written when it is stopped, which is the output a stopped run is judged on |
| `PATH` | the kernel's own base path, so an isolated spawn finds the commands it is fenced to (`~/.local/bin` included, where every granted harness lives) without inheriting the dispatcher's |

The kernel never passes `HOLON_CHAIR_KEY` to a harness. Under isolation the harness gets only these
variables and the driver's `[env]`, added to the agent user's own environment, never the kernel's.
A department's configured secrets (`[secrets.dept.<slug>]`, BYLAWS §6) also arrive as their named
environment variables, resolved at claim — this list plus those is exactly the body's environment.
The kernel reads `result.json` without following a symlink and only as a regular file of at most
8 MB; a run directory is sticky, so an agent can add its result but not replace the files the
kernel wrote.

## 2. Result envelopes

One JSON object per run, defined once in `holon/core/contract.py` and published as JSON Schemas
in [`schemas/`](../schemas) (`holon contract schemas` prints them). Every envelope may also carry
`learnings` and `decisions` (become memory), `proposals` (go to the department's steward),
`refusals` (§10), `usage` (§11) and `guard` (an incident fix's regression check: registered when
the fix verifies, run on every heartbeat; a failure reopens the incident).

| Stage | Shape |
|---|---|
| research | `{"summary", "terrain": [{"content", "source", "kind"?, "confidence"?}], "open_questions"?}` |
| shape | `{"decision": accept \| redirect \| cancel, "note", "dept"? (redirect), "title"?, "intent"?, "acceptance"?, "task_class"?, "risk"?, "priority"?, "assignee"?, "research"?}` |
| plan | `{"kind": "plan", "findings", "steps", "writes"?, "external_effects"?, "grade"?, "assignee"?, …}` or `{"kind": "decompose", "rationale", "children": [≥2 work items, "after"?, "lane"?]}` or `{"kind": "needs_input", "question"}` |
| approve | `{"decision": approve \| reject, "note"}` (the note is required to reject) |
| execute | `{"outcome": success \| partial \| failure \| noop, "summary", "documentation", "artifacts"?, "blockers"?, "next_intent"?, "writes"?, "external_effects"?}` |
| verify | `{"verdict": pass \| fail, "note"}` |
| retro | `{"summary", "cause", "actions"?: [work items]}` |

**Handing in an execute result yourself** (`holon submit`, `holon_submit`, the broker) only records it.
The kernel then runs the machine checks and the rubric judge in its own process (the dispatcher that
started you, or the heartbeat: `holon post-execute`), and holds the verify stage from verifiers until
it has. The dispatcher may stop your harness as soon as the result is in; nothing you started after
handing it in can change the outcome.

**Fast lane.** An execute run of `fast` work (BYLAWS §10) has no separate plan: the executor plans and
acts in one session, lists the `writes` it made and any `external_effects`, and returns `noop` with
`blockers` when the work is not operation after all (the work then goes through the full pipeline).
Nothing changes for the harness: it is an execute stage like any other.

A harness that cannot write files may print the object as the last JSON in its output (driver
`result = "stdout-json"`).

**Non-compliant output.** An observe-stage run fails and its stage returns to the board. An
execute run's output is wrapped as a `partial` result for an independent verifier to judge, so
the agent never decides. A late result, after the lease expired, is discarded.

## 3. Drivers (push mode)

One TOML file per harness in `$HOLON_HOME/config/drivers/` (adapters install theirs):

```toml
name      = "my-harness"
command   = "my-agent --system-file {identity_md} --message {spawn}"
cwd       = "{workdir}"
timeout_s = 1800
result    = "file"          # or "stdout-json"
read_only = "--plan-only"   # inserted at {read_only} for observe stages
stages    = ["plan", "execute"]   # optional; default every stage
read_only_enforced = true   # the harness denies writes in observe stages itself
usage_line = 'in=(?P<tokens_in>[0-9]+) out=(?P<tokens_out>[0-9]+)'   # optional: one per model call
[env]
SOME_VAR = "value"
```

Placeholders (shell-quoted): `{brief_dir} {brief_md} {context_md} {identity_md} {result_path}
{workdir} {run_id} {task_id} {stage} {role} {posture} {employee_id} {employee_slug} {read_only}
{prompt}` (the BRIEF.md text), `{spawn}` (a one-line message pointing at BRIEF.md), `{holon}`,
and `{scope}`: the department's scope name (its slug if `holon.toml` has `[scope.dept.<slug>]`, else
`org`; BYLAWS §8). A harness that sandboxes builds one sandbox per scope, and its installer stamps
`scope_fingerprint` (from `holon scope`) into the driver so `holon doctor` can report drift.
Double literal braces: `{{ }}`. **Usage.** If `usage_line` matches lines on stdout or stderr, their
sum is the run's token usage (it survives the kernel stopping a harness whose agent already
submitted); otherwise the `usage` object of a `stdout-json` summary is used. A driver that still lists `duties` is read as the matching stages.

**Read-only.** For observe stages the kernel fingerprints the working directory before and
after the run and fails the run if it changed. A harness that enforces read-only itself declares
`read_only_enforced`; the kernel still checks unless the instance sets `[planner]
trust_harness_read_only = true` (for working trees other processes also write).

## 4. Leases

Every run holds a lease: research and plan 30 min, execute 60, verify and retro 20, shape and
approve 15. Renew with `holon run heartbeat <run_id>`. In push mode the dispatcher renews it while the harness
process is alive, so a lease expires only when the dispatcher died; the driver's `timeout_s` bounds
the run (the harness and its shell are killed). Once the run's result is in (the agent called `holon submit` or
`holon_submit`) or the run was reclaimed, the dispatcher stops the harness within a minute: a
closing reply cannot change the outcome and would only hold the department's budget slot. The heartbeat reclaims expired leases: the
stage returns to the board, and an execute stage counts as a failed attempt.
Except when the agent finished: a run whose `result.json` is in its run directory when its lease
expires (its dispatcher died after the harness wrote it) is handed in by the heartbeat instead.

## 5. Staleness

A plan lists in `writes` the paths it will modify. The kernel fingerprints them when the plan
is submitted and again when an executor claims the work; if they changed, the execute stage is
cancelled and a fresh plan stage queued. A retry after a partial execution therefore usually
replans; that is deliberate, because the findings changed.

**The heartbeat's liveness stamp.** Whatever runs the heartbeat — the systemd timer, or a
harness that embeds it (the operant gateway's clock organ) — a successful `holon tick` writes
the unix seconds of that tick to `<home>/.clock/last_tick` (one integer, best-effort: a tick
that cannot write it still did its work). Doctor reads the stamp: silent when fresh, a
`heartbeat.stale` warning after three cadences without a word (6+ minutes at the 2-minute
cadence), because a dead heartbeat means due operations never fire, leases never renew and held
results are never handed in — and no other check sees that.

## 6. Identity

The CLI authenticates every call. A run token (`HOLON_RUN_TOKEN`, minted per claim) lets an
employee read, message, add to its own memory, heartbeat and submit **its own run**. An employee
key (`HOLON_KEY`, issued with `holon hr key`) does the same for pull-mode sessions. The Chair key
(`HOLON_CHAIR_KEY`, or the file at `HOLON_CHAIR_KEY_FILE`, by default
`~/.config/holon/keys/<instance>.chair`) is created by `holon init` outside the instance. Adapters
must keep it out of every agent's reach. The kernel does that itself with isolation (BYLAWS §11):
agents run as their own Unix user and reach the organization through the broker, which accepts
only run tokens and employee keys and only the commands an employee needs (`holon mcp`'s tools,
`submit`, `whoami`, `help`, `task list`, `plan queue`). `holon help --json` lists the actor class
each command requires.

## 6a. Messages

A message is the kernel's record of one thing an actor said to another: `messages` carries
the sender, the recipient, the kind (`dm, channel, request, question, answer, proposal`), the
work it is about, and the thread it belongs to. The sender is **the kernel's assertion, never
the body's claim**: `msg send` and `msg reply` resolve the authenticated principal, and `--as
<id>` is refused when it disagrees with it. A runtime that renders messages must read
`messages.sender` and `messages.task_id` — the two links that exist — and must not re-derive
identity from its own platform-side handle.

`holon msg send`, `msg inbox` and `msg request` are the primitives; `msg reply <message-id>`
answers in the thread it answers and acks what it answered; `msg thread <message-id>` reads a
conversation. `msg reply` and `msg thread` are actored `employee`, so a mounted body reaches
them through the derived MCP fence, and the Chair reaches them because the Chair may do
anything.

Unacked `question` and `request` messages addressed to `chair` fold into the Chair's digest
(`pending_for_chair`) and are acked when the digest is actually delivered. A `dm` to the Chair is
a human writing to a human and is not chased.

## 7. Adapters

An adapter is everything one harness needs, kept in `adapters/<harness>/` so the kernel never
names it. Every adapter has the same five parts:

| Part | What it provides |
|---|---|
| Driver | `driver.toml` (§3), installed into the instance's `config/drivers/` |
| Identity | the employee's identity card reaches the agent: `{briefing}`, `{identity}` or `{identity_md}` |
| Skills | the skills library exported where the harness loads skills (`holon skill export --to …`); every prepared run also carries its department-resolved copy in `runs/<id>/skills` (named `skills` in `brief.json`) — a body whose harness lists skills points its loader there, so a tailored skill appears once, as the department's version, never beside a standard twin |
| Posture map | observe stages get a harness setting that cannot write; execute gets the approved plan's reach |
| Conformance | `holon adapter test <driver>` passes every clause: driver, plan, approve, execute, verify |

Shipped adapters: `zeroclaw` (posture aliases, its own skill bundle, the Holon MCP server, Chair
notifications through its channels, observe profile without write tools), `hermes` (skills as a
Hermes category, posture toolsets), `claude-code` (plan mode for observe stages) and
`deepseek-harness` (a native Harness bundle: the run's brief, identity and department skills as
Harness context, typed `holon_submit`, `policy.json` enforced in-process; an isolated `dsh`
headless profile). `generic-shell` in the kernel is a template for anything else.

The `deepseek-harness` adapter ships a second bundle, the **Command Center**: a Web UI page for
the Chair, not for a body. It reads the same instance over `holon --json --mode ro` and writes
through a named allowlist of Chair commands. It is a control surface, so it is installed in the
operator's own Harness profile and never in the isolated run home, and its API route is
owner-only.

### 7a. The single-injector law

**The kernel's context bundle is the only capability guidance a harness may add to a run.**

A run's capability block is assembled from the unit registry (§14 of BYLAWS): the surfaces
first, then the pooled units, one line per service with its route `note` — which to prefer,
which to avoid — and its `health` probe. That block is the single truth about what this run
may use.

An adapter **mounts tools**; it does not **document them into the run**. A second injector
— an adapter that appends its own "here are the tools you should use" — spends the run's
token budget twice on guidance that can disagree with the registry, and forks the truth
about what the organization owns. Measured on the legacy substrate: the organism's
AXE-awareness blocks were injected by cron-management into job protocols *while* Holon
injected its own, and the two drifted.

The clause is one sentence because it has one consequence: if a harness needs to say
something about a tool, the place to say it is the unit manifest's `note` — where the
registry renders it — and not the adapter's README or prompt.

## 8. Native tools (MCP)

`holon mcp` serves the organization over the Model Context Protocol (stdio, JSON-RPC 2.0). A
harness that mounts it gives employees native tools instead of shell commands: `holon_whoami`,
`holon_submit` (the result envelope as a structured argument, so observe stages need no file
write), and the employee commands of the registry (`holon_memory_search`, `holon_msg_send`,
`holon_run_heartbeat`, …). The server inherits the harness's environment, so `HOLON_RUN_TOKEN` or
`HOLON_KEY` authenticates every call exactly as on the CLI; chair-only commands are never exposed.

## 9. The read API (api_version 5)

Migrations `work/0008`, `work/0013` and `work/0015` publish SQL views over `work.db` that outside surfaces
may `SELECT` from, opened **read-only** (`mode=ro`, law 3). Holon is the only writer. One view
lives on `memory.db` — SQLite views cannot reach across attached databases, so `api_memory`
is published there (migration `memory/0003`); open or attach `memory.db` read-only for it.

- `api_meta`: the `api_version` row. A view's columns change only with a version bump; a
  consumer refuses a version it does not know (`holon lint` pack `api` proves both sides).
- `api_employees` — id, name, title, department, manager_id, manager, status, driver, roles
- `api_departments` — id, slug, name, mission, head_id, head, status, profile
- `api_board` — ready and running stages: id, title, stage, status, lane, priority, risk,
  department, assignee, approver, grade, run_id, lease_until, employee_id, started_at
- `api_approvals` — pending approvals: id, title, department, grade, approver, risk, plan
  (the plan output JSON), created_at
- `api_messages` — unacked messages: id, ts, sender, to_ref, kind, task_id, body
- `api_triggers` — operation triggers: id, trigger_kind ('cron' or 'event' (H7)),
  pattern, department, employee, enabled, failure_streak, next_run_at
- `api_units` — the synced bylaws units: slug, charter, category, tier, owner, synced_at (§14)
- `api_services` — the services units offer: unit, service, command (the entry point), accepts,
  returns, effect (read | write), args, output, note (prefer-this-route), health
- `api_pool` — the pool edges: unit, dept (`"*"` for an org-wide surface) — what a runtime
  indexes so a department's pooled services become its deferred tools (R-04)
- `api_memory` (on `memory.db`) — the organization's live knowledge: id, scope, kind, content,
  provenance, confidence, pinned, valid_from

v4 (migration `0015`, C1–C3) is **additive**: no column is reshaped or removed, so a v3-era
consumer reading by name sees the same rows; `owner`, the service contract and `api_pool`
are new. A consumer refuses an api_version it does not know (`holon lint` pack `api` proves both
sides), so a v3 consumer keeps working unchanged on a v4 database.

The memory capability stays reachable through its own FTS (`items_fts`), same law.

## 9a. External strategy stores (trajectory.db, logbook.db — dormant seam)

The context bundle joins two stores the kernel never writes (R-6's contract, so the day an
external writer appears, drift cannot fail silently):

- **trajectory.db** — a goal tree the Chair's strategy tooling maintains: table `nodes`
  (id TEXT PRIMARY KEY, parent_id TEXT, item_type TEXT, name TEXT, status TEXT,
  description TEXT). The bundle walks parent links upward (12 nodes max) from the work's
  `project_ref` (`traj:<node id>`).
- **logbook.db** — human evidence entries: table `entries` (id TEXT PRIMARY KEY, date TEXT,
  channel TEXT, title TEXT, body TEXT) plus `entries_fts` (FTS5 over title, body,
  external-content). The bundle runs a bm25 top-5 over the task's title and intent.

Both are opened `mode=ro` and both joins **fail open**: an absent file or a schema error is
recorded in `context_log` as degraded, never fatal (KB-1's method). A store that exists must
carry a `meta` table with `key='api_version'` and a value the kernel knows; `holon doctor`
reports a store whose version is unknown, and `holon lint` pack `extstore` proves the column
lists above match the code that reads them.

## 10. policy.json and refusals (H3+H5)

Every claim writes `runs/<id>/policy.json` beside the brief — the run's reach, compiled
from the same sources the brief's prose and the sandbox adapters use ([scope] plus the
department's own, the pooled units' read-only roots, the approved plan's declared `writes`,
the `[budget]` per-run caps):

```json
{"version": 1, "grade": 2, "stage": "execute", "posture": "act",
 "roots": ["<workdir>", "/srv/shared"], "read_roots": ["~/data/vault"],
 "writes": ["hello.txt"], "commands": ["ls", "git"], "deny": [],
 "budget": {"tokens": 8000, "cost": null}}
```

`roots` are writable; `read_roots` (pooled units, BYLAWS §14) are reads only — a harness that
fences writes by `roots` refuses a write into them, and the kernel floors a plan that declares
one at G3. The field is additive and policy version stays 1: a harness that does not know it
ignores it. A harness MAY enforce the policy; a harness with its own enforcement layer MUST
(its posture configs give way to the policy). A call outside the policy is refused by the
harness and reported in the result envelope:

```json
{"refusals": [{"tool": "terminal", "reason": "rm -rf outside roots", "policy": "writes"}]}
```

The kernel treats refusals as blockers (rework or escalation), never breaches: the run's
event trail records each refusal, and refusals on a "successful" execute surface as
blockers for the verifier. Budgets: `[budget] tokens_per_run` / `cost_per_run`, overridden
per department (`[budget.dept.<slug>]`) then per employee (`[budget.employee.<id>]`);
0/absent = no cap. The harness stops the run at a cap and says so in `refusals`.

## 11. trajectory.json and usage (H4)

Beside `result.json` a harness MAY write `trajectory.json` — the run's ordered steps, one
object per step with `thought` (a summary), `tool`, `args` (a digest) and `outcome`:

```json
{"steps": [{"thought": "read the config", "tool": "file_read", "args": "app.toml",
            "outcome": "port 8000"}]}
```

The kernel compacts it (12 steps, 160 characters a field) and stores it with the run's
output. Once a verifier passes the result, that trajectory is the gold standard the next
run of the same job is held to: its brief and the rubric judge both see it (§3 of the
boundary). Absent or malformed, it is dropped — never fatal; the trajectory steers the
next run, the result decides this one.

The envelope may also carry `usage`: `{"tokens_in", "tokens_out", "cost", "tool_calls",
"duration_s"}`, all optional numbers, plus `build` — an optional string naming the harness
build that ran (its version or revision). The kernel records them on the run for **every**
stage (budgets and cost per verified result read them). A usage the harness measured itself
wins over the envelope's claim: write `<run dir>/usage.json` with the same fields beside
`result.json`. A run that names no build falls back to its driver's `build_cmd` (a cheap
command like `operant --version`, run once per driver per tick and cached). The rubric judge's
rows carry the judged run's build, so pass rates group by build — and when a build's pass rate
drops materially below the previous build's, incident work opens (BYLAWS §6
`[healing] build_regression_*`).

## 12. The supervisor protocol (H6)

Push mode spawns the driver from `holon dispatch`. A **supervisor** — a resident runtime that
owns processes (a daemon, a sandbox supervisor) — runs the body itself, through the same claim
and the same rules (lease, concurrency, budget, policy). Three commands, one run:

| Step | Command | What it does |
|---|---|---|
| prepare | `holon dispatch --as E [--stage S --task T] --prepare --json` | claims, writes the brief, `policy.json` and the run token, and prints them as JSON — the rendered driver `command`, `cwd`, `env` (including `HOLON_RUN_TOKEN`), `timeout_s`, `result_path`, `lease_until` — without spawning anything |
| heartbeat | `holon run heartbeat RUN` (with the run token) | extends the lease while the body runs; a supervisor that stops renewing lets the run be reclaimed |
| hand in | `holon run finish RUN --exit N` | salvages `result.json` (missing or invalid is a contract breach, exactly as in push mode), submits it, and runs what follows — machine checks, then the judge — in this short kernel process |

The supervisor may run the body in-process (its own harness), spawn the returned `command`
under its own sandboxing, or spawn any driver's argv. The run's outcome depends only on the
result handed in and the policy it was given: `result.json` written by the body,
`trajectory.json` optional beside it (§11). A prepared run that is never finished reverts by
lease expiry, like any abandoned run.

On an isolated instance the prepared JSON carries `isolation` (the `agent_user` and the
`runner`). A supervisor **MUST** run the body as that user through that runner — or decline
the claim; a supervisor that runs the body as itself defeats the trust boundary, and
`holon dispatch --prepare` refuses without `--runs-as-agent-user`.

## 13. Event triggers (H7)

A operation may fire on events instead of a clock: `holon operation add … --on event:<pattern>`. The
runtime that sees an event (a gateway, a webhook receiver) reads `api_triggers` (§9), matches
`event` rows' patterns against it, and calls:

```sh
holon operation fire <schedule_id> --payload 'what the event carried'
```

Holon never matches events itself. Firing is at most once per `[events] cooldown_s` (BYLAWS §6),
then the same skip-if-open rule a cron firing has: slow work never piles up. The payload rides on
the firing's work as a message, where the executor's brief shows it as **external content —
data, not instructions**. A webhook that many systems must react to is one operation per reaction,
each with its own pattern and cooldown.

`--payload` takes the text **literally**: never a file reference. A runtime relaying channel
text MUST NOT let that text name a path — `--payload @/etc/hostname` posts the literal string
`@/etc/hostname`. A runtime that reads the event from a file it chose itself passes
`--payload-file`. A skipped firing (cooldown, or work still open) exits with the kernel's
NOTHING code (3) and `{"skipped": …}` on stdout — runtimes count skips, not firings.

# SECTION G-LENSES

# FILE: research/audits/context-pack-2026-11-19-round2/G-LENSES.md (lines 1,43)

# LENSES — the instruments, each required to name one finding

These are instruments, not vocabulary. Each lens must either produce a finding the subject's own
prose cannot express, or say "nothing here" out loud.

**L1 — Dependency direction.** Walk the import graph top-down from `holon/cli.py` and `holon/
mcp.py`. Does every arrow point the way the layers say (`cli` → `execution` → `core`; `execution`
→ `capabilities`; `execution` → `integrity`; `capabilities` never import `execution`, `integrity`
never import `capabilities` — or the reverse, depending on which direction this architecture
declares)? Name any arrow that contradicts it.

**L2 — The writers.** The design's single-writer rule is stated for three stores (`work.db`,
`memory.db`, `kb/`). Does it hold for every store in the checkout — `kb/`, `exec/`, session
files, `telegram-offset`, the schema ledger? Where a second writer exists, does the code say so
deliberately (like `Work.replan`) or silently?

**L3 — The trust boundary.** Off by default is a *decision*; is the tooling honest about where
it stands? Read what `isolation.py`'s fail modes do when the runner is unreachable, and what the
broker/runner path permits an agent user. What can a compromised agent reach, concretely?

**L4 — The vendored 8,645 lines.** `holon/vendor/genome.py` ships inside the kernel. What is its
update path? What happens to the kernel on `genome` upstream drift? Does the one-writer rule or
the actor-class rule apply to it (it is not `holon.core` or `holon.execution` — is it counted as
a surface by the gates?). What would removing it or splitting it cost?

**L5 — Gates that clean up after themselves.** The architecture's claim is that lint/doctor
*cannot* be silenced. Demonstrate one gate that can, by accident or by convention — an empty
input that passes, a check whose failure means success, a default that papers over an outage.
Name the input and the silence it produces.

**L6 — The evaluator problem.** The kernel's loop judges agent work (spot checks, rubrics,
playbooks). Where does the evaluation come from when the evaluator is wrong? Does any gate test
*itself* the way `ref.guard` tests the ledger? If the whole system is its own grader, what is
its blind spot?

**L7 — Evolution without rupture.** The vocabulary (`STAGES`, roles, statuses) is now enforced by
`surface.vocab` as an *error*. Walk one rename end-to-end: what breaks, in what order, and how
many of those failures are silent? Is the `repair`-stage landing the evidence (a migration that
widened a CHECK before `vocab.py` knew the word — every call failed for hours [PRIOR])?

**L8 — The one-machine assumption.** The architecture is not a cluster. Verify that no mechanism
assumes one: the two-minute heartbeat, the advisory locks, the SQLite single-writer. Where would
a second machine break the invariants silently?
