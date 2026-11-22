# CONTEXT PACK — context-pack-2026-11-23-aos-agentic-experience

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


# SECTION A-INTENT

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

# SECTION B-ARCH

# FILE: docs/ARCHITECTURE.md (lines 1,251)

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
    EXEC["execution/<br/>work · org · bylaws · service<br/>drivers · isolation"]
    CAP["capabilities/<br/>memory · kb · context · skills<br/>playbooks · decisions"]
    INT["integrity/<br/>lint · doctor · conformance<br/>backup · gc · keys"]
    CLI["cli.py + mcp.py<br/>the two interfaces"]
  end

  CLI --> EXEC
  MCP["mcp.py"] --> EXEC
  EXEC --> CORE
  EXEC --> CAP
  EXEC --> INT
  EXEC --> WDB
  CAP --> MDB
  CAP --> KB
  EXEC -->|"spawns, as the agent user"| ISO["isolation.py<br/>runner · broker<br/>(never writes work.db)"]
  ISO -.->|"relays claim/submit"| EXEC
```

## The one rule that shapes everything

**One writer per database.** `holon.execution.work.Work` is the *only* writer of `work.db`; `holon
.capabilities.memory.Memory` is the only writer of `memory.db`; `holon.capabilities.kb` the only
writer of `kb/`. Every other capability opens them read-only. Law 3 in `AGENTS.md`, enforced by
`holon lint`. It is why the system can be audited at all: there is exactly one place a status
change, a lesson or a knowledge entry can come from, and it logs a hash-chained event when it does.

Corollary: a new capability that needs its own store opens its own file. It never reaches into
another capability's.

**The hash chain serializes by design — know the scale.** Every status change through `Work._set`
(work.py:154) appends an event whose hash covers the previous event's (db.py:217-220, `ORDER BY seq
DESC LIMIT 1`), so all writes serialize on SQLite's single writer *and* strictly on the chain. That
is the tamper-evidence property, not an accident: the chain is the reason an audit can be trusted.
The tradeoff is a throughput ceiling — at one operator, batch stages and a 2-minute heartbeat, the
chain is never the constraint; at high write concurrency it becomes one, and the answer at that
scale is a sharded chain or an append-only log, not a second writer. (Verified by the
agentic-experience round, 2026-11-19: the serialization is real; its load is unmeasured.)

**The import direction, measured rather than assumed.** The diagram above draws
`cli → execution → {core, capabilities, integrity}`, and the code is not a strict chain: `holon
lint`'s `import.reverse` / `import.cycle` / `import.interface` pack
(`holon/integrity/imports.py`, AST + Tarjan over `holon/**/*.py`) reports the real edges.

**SCOPE IS THE DISTINCTION THE PACK IS BUILT ON.** A function-local import is a deliberate
cycle-breaker — every `from holon.cli import …` site in the kernel is lazy for exactly that reason —
and a module-scope import is a real dependency the layers must honour. A first version of the pack
walked the AST without tracking scope, so it reported 15 reverse edges including three lazy `cli`
imports this document calls acceptable. Measured after the fix, 2026-11-19:
`capabilities → execution` ×1 (`context.py` imports `Work` for its type) and
`integrity → execution` ×2 (`doctor.py` opens the Kernel AND its `service` module -- because a
checker that reads what it checks is the point, and it needs the commands an operation declares),
both named in `imports.DELIBERATE_UPWARD`. The remaining `integrity → execution` sites are
function-local and are not edges.

The rule the pack enforces is narrower and truer than a chain:
**a module-scope import of the interface layer (`cli`/`mcp`) from outside it is an error** — that is
the one edge that would make the layers mean nothing. Today it fires zero times, and
`tests/test_import_direction.py` plants one to prove it can. The rest are warnings the census crew
names, not gates: whether `integrity` is cross-cutting (and the diagram should say so) or the imports
should be injected is a design call, and the pack reports rather than decides it.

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
| `holon/integrity/lint.py` | the artifact rubric (24 packs; `lint.PACKS` is the count, so it cannot drift) | read live state |
| `holon/integrity/doctor.py` | live-state checks | check artifacts |
| `holon/integrity/conformance.py` | whether a harness speaks the contract | — |
| `holon/mcp.py` | the organization as MCP tools (stdio) | — |
| `holon/cli.py` | the command registry and its actor classes | — |
| `holon/vendor/genome.py` | the **vendored** project-genome CLI (8,645 lines) that `holon/capabilities/kb.py` drives; pinned, and `scripts/genome` is a symlink to it | be edited in-tree — it is a separate distribution with its own pin |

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
with `retro` appended by the kernel when a run fails, and `repair` — the steward's remediation
stage, opened when a reviewed artefact needs fixing rather than re-analysis), so an agent never
invents the order: it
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

# SECTION C-LAW

# FILE: AGENTS.md (lines 52,78)

## Laws (enforced by `holon lint`, `holon doctor`, the tests, and -- for law 9 -- CI)

Measured 2026-11-19 (`research/audits/context-pack-2026-11-19-round1/MEASURED-LAWS.md`): nine of the
ten below have a *running* mechanism — a lint rule, a doctor check, or a test that carries them.
**Law 9 has none, and cannot have one in the kernel**: it is a property of the commit, not the tree.
It is enforced in CI by `tools/tests_first_gate.py`, which fails a change under `holon/`,
`adapters/`, `install.py` or `tools/` that brings no change under `tests/`.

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


# SECTION D-ROLES

# FILE: docs/BYLAWS.md (lines 25,104)

## 1. Roles and stages

| Role | Stage(s) | Posture | Skill | Mechanism |
|---|---|---|---|---|
| head | shape, approve | observe | `holon-head` | `execution.work.Work.submit_shape`, `execution.work.Work.decide` |
| researcher | research | observe | `holon-researcher` | `execution.work.Work.submit_research` |
| planner | plan | observe | `holon-planner` | `execution.work.Work.submit_plan` |
| executor | execute | act | `holon-executor` | `execution.work.Work.submit_execute` |
| verifier | verify | observe | `holon-verifier` | `execution.work.Work.verify` |
| steward | retro | observe | `holon-steward` | `execution.work.Work.submit_retro` |

An employee may claim a stage only if one of its roles performs it. Approve stages are claimable
only by their approver, and verify stages never by the employee who executed the work.

**Task classes narrow the claim further.** `[classes]` names the classes a department's work may
carry (`org` plus the department's own; empty = any). An employee's record may name a subset of
them (`holon hr hire --task-classes`; a name the taxonomy does not carry is refused): such an
employee may *pick up* a stage whose work carries one of *their* classes, and not one that carries
another — work that names no class is anyone's. An employee whose record names no class is not
narrowed.

The gate narrows what an employee **chooses**, never what the Chair **directs**: work assigned to
an employee stays theirs whatever its class, or it would strand — nobody else may claim assigned
work. The gate is in the claim query, so it is atomic: two employees racing for the same stage
cannot both win it. `holon doctor` reports a stage whose class no employee in reach holds
(`classes.unstaffed`) rather than leaving it waiting forever.

## 2. Profiles

A profile names a department's slots; a slot is the set of roles one employee fills. Profiles
ship in `holon/bylaws/` and an instance adds or overrides them in `$HOLON_HOME/bylaws/`.

| Profile | Slots | For |
|---|---|---|
| `light` | lead (head, steward) · maker (planner, executor) · checker (researcher, verifier) | new or small systems: three employees |
| `standard` | one slot per role | sustained load or high-risk work |
| `executive` | ceo (head, planner) · strategy · audit · charter | the executive office, which delegates execution |

Each department keeps a snapshot of its profile and version; lint reports departments on an
older version. `holon dept create … --profile`, `holon dept profile`, `holon dept roles` and
`holon hr hire --slot` work with them. The `holon-system-design` skill is the protocol for
designing a department from its requirements.

## 3. Pipeline rules

Every work node runs `plan → approve → execute → verify`. Three stages are optional, and each
is `auto`, `always` or `never` in `holon.toml [pipeline]`, overridable per profile:

| Stage | `auto` runs it when | Mechanism |
|---|---|---|
| research | the task class has fewer than `novelty_min_verified` verified successes, or risk is high or irreversible, and the department has a researcher | `execution.service.KernelRules.first_stage` |
| shape | the Chair or another department asked for the work (not a decomposition), and the department has a head | `execution.service.KernelRules.first_stage` |
| retro | verification or execution failed, a plan was rejected twice, or the work failed, and the department has a steward | `execution.service.KernelRules.on_rework` |

## 4. Skills

The standard library (`holon/skills/`) holds the protocol every employee loads first
(`holon-employee`), one skill per role with that role's stage briefs (`briefs/<stage>.md`),
and the operation skills: `holon-collaboration` (colleagues and departments), `holon-memory`
(institutional memory), `holon-operator` (the organization itself: adding, removing, refactoring,
expanding, condensing, healing and evolving its systems), `holon-system-design` (designing and
staffing one department). Skills resolve per
file through three layers, first match wins: `$HOLON_HOME/skills/@<dept>/<skill>/`, then
`$HOLON_HOME/skills/<skill>/`, then the standard library, so tailoring one file for one department
leaves the rest untouched and reaches that department's next brief.

Skills evolve through work, on any harness (agents never write the skills directory; one that does
without isolation has the edit taken back when its result is handed in, and held as a proposed
`skill_changes` entry if its plan named the file, applied only when verified): a plan names
`skill:<skill>/<file>` in its writes (floor G2), the executor returns the new file in the execute
result's `skill_changes`, and when the work is verified the kernel writes it into the department's
layer, keeps it only if `skill check` stays clean, and re-exports every directory registered by
`holon skill export`. `holon doctor` warns (`skills.export_stale`) when an export drifts.

`holon skill list | show | path | invoke | fork | new | check | export` manage them; `invoke`
records each use for the steward's metrics. `SKILL.md` frontmatter: `name`, `description` (with a
"Use when" trigger), `kind` (protocol, role, operation), `roles`, `version`. Lint's DEPTH pack is
the rubric: required sections per kind, 120–700 words, a runnable command, stated limits for
roles that act.


# SECTION E-ISOLATION

# FILE: docs/BYLAWS.md (lines 618,669)

## 11. Isolation: the trust boundary

The kernel checks run tokens, separation of duties and grades inside the `holon` process. If that
process runs as the agent's own Unix user, an agent with a shell can read the Chair key or write
`work.db` and walk around all of it. Isolation puts a Unix user between them:

| Part | Runs as | Does |
|---|---|---|
| runner (`python3 -m holon.execution.isolation runner`, a system service root installs once) | the agent user | starts harnesses, machine checks and script operations for the kernel, with only the run's environment; stops them when the kernel says the run is over |
| broker (`holon broker`, a user service) | the kernel's user | answers agents' `holon` calls (and `holon mcp`'s): authenticates each by run token or employee key, never the Chair key; agent commands only; ignores `--home`; reads no file the client did not send |
| run directories | the kernel's user, sticky, the agent granted by ACL | the agent reads its brief and writes `result.json`; it cannot replace what the kernel wrote |
| ACLs (`holon isolation apply`) | the kernel's user | the agent may traverse only the directories leading to its trees (`[scope]` roots, `[isolation] grants`, harness homes), the kernel distribution and harness binaries; every other entry on the way, and every future one, is denied to it |
| knowledge bases (`$HOLON_HOME/kb`) | the kernel's user, the agent granted **read** | the kernel is the KB's only writer (one verb, one commit, one seat), so the tree is a read and never a grant: an agent may read and diff the KB it is bound to, and may not write it |

Both services listen on abstract Unix sockets and check the caller's uid. Set up, once:

```sh
holon isolation plan          # writes the root script to $HOLON_HOME/isolation/setup.sh, durably
sudo sh $HOLON_HOME/isolation/setup.sh     # root: the agent user, its runner service, and the
#                                            record the kernel reads (no config to copy by hand)
holon isolation apply --force                          # you: the ACLs (--force: it rewrites every one)
python3 install.py --systemd                           # writes and starts holon-broker
holon isolation plan                                   # the read-back: doctor's isolation checks
holon doctor --cold-start                              # is the ORGANIZATION stood up, not just
#                                                        installed? (below)
holon backup --to <dir>                                # it exists nowhere else
```

**The two questions, and why they are two commands.** `holon doctor` asks "is this state
consistent"; `holon doctor --cold-start` asks "is there an organisation here that can work". A
fresh instance is consistent *and empty*: one department, no employee, no dispatch in the
ledger, the boundary off — and `holon doctor` reports clean. Measured 2026-11-14. So an
operator who stops at `doctor`'s exit code has been told the install is clean, which is true,
and that the organisation runs, which is not. The cold-start profile names each gap and the
command that closes it: the boundary, a department per pool, an employee per stage, and a
dispatch that actually landed.

The root script records the account it creates in `$HOLON_HOME/isolation/agent-user`, so the
kernel adopts it when `holon.toml` is silent — an `[isolation]` block you write always wins, and
a record naming no account on this host is refused rather than fenced to a user that does not
exist. Measured 2026-10-26 end to end on a fresh instance: the whole sequence above runs with no
manual config step, the runner serves as the agent user, and doctor's isolation checks pass.

`holon doctor` checks the boundary from the agent's side: it asks the runner, as the agent user, who
it is, whether it can read any secret (the Chair key and the files beside it, the databases,
`holon.toml`, the dashboard's credentials), whether it can write its trees and read its binaries,
and whether the broker answers. Each failure is an error, so the heartbeat opens an incident.

Limits: agents share one Unix user, so one agent could read another's run directory (and its run
token); per-department users would close that. The model key a harness needs is readable by the
agent user by design.


# SECTION F-SCOPE

# FILE: docs/BYLAWS.md (lines 262,316)

## 8. Scope: what a department may reach

An employee works in its work's `workdir` and its run directory. `[scope]` widens that for
everyone; `[scope.dept.<slug>]` widens it for one department (lists add, never replace):

```toml
[scope.dept.it]
roots = ["~/.hermes"]                 # IT inventories and cleans the whole tree
act_commands = ["systemctl"]          # pause and resume sync services while executing
[scope.dept.charter]
commands = ["arch"]                   # planners and verifiers run the validator
```

The kernel uses scope three ways, so it holds on any harness:
- **briefs**: a "Your reach" section lists the roots and commands (`brief.json` carries `scope`);
- **grading**: plan writes inside the reach count as in bounds; a department with roots whose plan
  writes beyond them is floored at G3 (the Chair decides, or widens the scope);
- **drivers**: `{scope}` is the department's slug if it has a section, else `org`. A harness that
  sandboxes builds one sandbox per scope (ZeroClaw: agents `holon-<scope>-observe|act`).

**Pooled units widen scope with reads only** (§14): a pooled unit's roots join `read_roots`, never
the writable `roots`. The brief lists them under "You may read (never write)", `policy.json`
carries them beside `roots` (a runtime that fences writes by `roots` refuses them), grading floors
a plan that writes into one at G3, and isolation grants the agent user read-only. ZeroClaw has no
read-only root, so its installer grants them nothing and says so. When a department lists `[scope]`
commands, the pooled services' entry-point binaries join that fence — only a fence that exists:
an empty `commands` list stays ungoverned, and `holon lint` warns about a department that pools
units with no commands. A pooled root owns no route (`holon route` names the writable reach only)
and hosts no smoke-check cwd (a department whose only reach is pooled runs its smoke checks in the
instance root).

An installer that builds sandboxes records `scope_fingerprint` (`holon scope` prints it) in the
driver. `holon doctor` errors with `scope.drift` when `[scope]` changed after the install: re-run
the installer, or new scopes have no sandbox and narrowed ones keep their old reach.

## 9. Machine checks: acceptance a command can decide

A verifier judges; a command decides. Whatever can be decided by a command (tests pass, the
validator is clean, a file exists) is configured once and run by the kernel, not by an agent:

```toml
[checks.dept.charter]
commands = ["arch validate"]
[checks.class.kernel-change]
commands = ["python3 -m unittest discover -s tests -t .", "python3 -m holon --home \"$(mktemp -d)\" lint --strict"]
```

After an execute stage succeeds (or is partial), the kernel (never the agent's own process:
`execution.service.Kernel.post_execute`) runs `[checks]`, then the
department's, then the task class's commands in the work's `workdir` (the Chair's and run
tokens are removed from their environment). A failing command is recorded as a failed
verification with its output: the work goes to rework (`execute#n`) and no verifier is spent.
When all pass, the results are posted on the work, and the verifier reads them in its context;
sampled G0 work is only closed unverified after its checks pass.


# SECTION G-CONTRACT

# FILE: docs/CONTRACT.md (lines 1,409)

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
| `HOME` | the invoking user's home directory. A script that begins `set -u` and then `cd "$HOME/..."` dies without it, and a command the kernel runs gets an allowlist rather than the whole environment -- so this is granted deliberately, not inherited. It is not a credential and widens nothing; the allowlist exists to keep `HOLON_CHAIR_KEY_FILE`, the provider secrets and the Chair key OUT of a command's reach, and none of those are here |
| `HOLON_RUN_ID`, `HOLON_TASK_ID` | the run and its stage node |
| `HOLON_STAGE`, `HOLON_ROLE` | research, shape, plan, approve, execute, verify, retro or repair; the role that performs it |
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
| repair | `{"summary", "cause"?, "actions": [work items]}` — the steward's remediation stage, opened when a reviewed artefact needs fixing rather than re-analysis |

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

# SECTION H-LIVE-EVIDENCE

# FILE: docs/design/2026-11-23-live-instance-remediation-the-heartbeat-outage-the-isolation.md (lines 1,137)

---
status: proposed
date: 2026-11-23
description: "The live-instance remediation plan: a full-access audit of ~/holon found the always-on heartbeat crashing on every tick (a stale automation_gates CHECK constraint), a live isolation breach (the agent user has rwx on ~/.config/holon and can read every credential), and a backlog of instance-hygiene debt. P0 is the outage; then the breach; then hygiene. Every row names its live-measured evidence, its fix, and its done-when."
tags: [plan, instance, operational-readiness, isolation, incident, heartbeat]
---

# Outline plan — the live-instance remediation

**Status:** proposed · **Date:** 2026-11-23 · **Scope:** the live instance at `$HOLON_HOME`
(`~/holon`), **not** the kernel repo. These are findings from a full-access audit of the running
instance (the first time `holon doctor` and `holon tick` could be run against it directly), not
from reading code. Stack A only (law 10).

**Rule:** every row names its **live-measured evidence**, its **fix**, and its **done-when**.
Severity is `P0` (the always-on engine is down / a secret is exposed) → `P2` (hygiene).

**Classes.** `FIX` = a command or repair on the instance · `KERNEL` = a kernel-code change (this
repo) · `DECIDE` = the Chair's.

> ## The one-line summary
>
> **`holon tick` — the heartbeat every always-on agent depends on — is crashing on every run.**
> The cause is a single stale SQL CHECK constraint on the live `automation_gates` table: the
> kernel's migration `0037` ships `CHECK (state IN ('retrying','gated','probing'))`, but the live
> instance's table still carries the pre-edit `CHECK (state IN ('gated','probing'))`, so the first
> non-gated failure (`state='retrying'`) raises `IntegrityError` and takes the whole tick down —
> dispatch, retros, incidents, schedules, lease renewal, backup. **One bad row, whole engine
> down**, exactly the failure AGENTS.md warns about.

---

## Part 1 — P0: the heartbeat is down (fix first)

| # | evidence (live, 2026-11-23) | fix | done-when |
|---|---|---|---|
| **P0-1** | `holon --home ~/holon tick` → `IntegrityError: CHECK constraint failed: state IN ('gated','probing')`. `systemctl --user status holon-tick.service` → **failed, status=1**, crash-looping. `.clock/last_tick` frozen 8 min. `doctor`: `heartbeat.stale` ERRO, `aos.up` ERRO, `runs.expired`. | The live `automation_gates` table has `CHECK (state IN ('gated','probing'))`; migration `0037` (applied 2026-11-21, checksum `32881d1…`) **ships** `('retrying','gated','probing')` but current kernel `0037` is `b32ee9b…` — **the migration was edited after it was applied** (law 6). Repair the live table to the three-state constraint. SQLite cannot ALTER a CHECK, so rebuild: `CREATE TABLE automation_gates_new (… CHECK state IN ('retrying','gated','probing') …); INSERT INTO … SELECT * FROM automation_gates; DROP old; RENAME`. **Take a `holon backup` first.** | `holon tick` exits 0; `doctor heartbeat.stale` / `aos.up` / `runs.expired` clear; a due schedule fires. |
| **P0-2** | `code.dirty` ERRO: the heartbeat runs the **working tree** (`~/.local/bin/holon` → `…/my-projects/holon/bin/holon`, `PYTHONPATH=$ROOT`), and it has uncommitted changes. HEAD moved 3× during the audit. | **O-2 from the prior plan, now P0** — point the launcher at a committed release, or make `tick` refuse a dirty tree. A crash-looping heartbeat on a moving tree is how a half-landed change becomes the next outage (it already did once this session). | `readlink -f $(command -v holon)` → a clean, stable tree; `code.dirty` silent. |

---

## Part 2 — P0: the isolation breach (the agent can read every secret)

| # | evidence (live) | fix | done-when |
|---|---|---|---|
| **P0-3** | `getfacl ~/.config/holon` → **`user:holon-agent:rwx`** (read+write+execute on the whole secrets dir). `doctor`: 8× `isolation.secrets` ERRO — the agent can read `model.key`, `notion.token`, `classifier.key`, `classifier-cline.key`, `classifier-clef.key`, `gog.env`, `loo_reader.session`, and `capabilities/memory/memory.db`. | The isolated agent user must have **no** grant on `~/.config/holon`. Remove the agent ACL on `~/.config/holon` and re-run `holon isolation apply --force` so the deny sweep fences it; confirm the agent reaches the org only through the broker. | `getfacl ~/.config/holon` shows **no** `holon-agent` entry; `doctor isolation.secrets` silent. |
| **P0-4** | `doctor isolation.reach` ERRO: the agent **cannot read** `~/.local/bin/operant` (ACL `#effective:---` under a mask), and **cannot write** `~/holon/departments/community-loo`. A hire into that state spends budget on an unreachable tool. | `holon isolation apply --force` (the documented repair) to recompute the reach — **after** P0-3, so the secrets fence and the reach repair land together and the deny sweep does not re-grant `.config`. | `doctor isolation.reach` silent; the agent can read `operant` and write `community-loo`. |

---

## Part 3 — P1: the dispatch failures (a real kernel bug behind the symptom)

| # | evidence (live) | fix | done-when |
|---|---|---|---|
| **P1-1** | `doctor dispatch.crashed` ERRO: 2 dispatches crashed in 2h — `IntegrityError: CHECK constraint failed: state IN ('gated','probing')` (the **same** stale constraint as P0-1, in `dispatch.log` for `dsp_01M82PZNHSB2F5313DMD4M4T1Y`). | Same root cause as P0-1; P0-1's repair closes this too. **Verify** after the repair that `dispatch.crashed` clears — a *different* state value would be a second instance of the class and belongs here. | `doctor dispatch.crashed` silent over a full tick cycle. |
| **P1-2** | `doctor dispatch.dead` ERRO: **28** dispatches started and never reported (dispatcher died before claiming a run). Last `dsp_01M7Z6KTGPFARAJC294FTGZRE9`, 2026-11-21. | Likely a **consequence** of the crash-looping heartbeat (P0-1): dispatches spawned while the tick crashes cannot report. **Re-measure after P0-1**; if 28 persists on a healthy heartbeat, it is a separate dispatcher-lifetime bug (the child dies before `claim`) → KERNEL row. | `doctor dispatch.dead` does not grow on a healthy heartbeat; the 28 are explained or fixed. |

---

## Part 4 — P1: schedules wedged open (work the fleet cannot finish)

| # | evidence (live) | fix | done-when |
|---|---|---|---|
| **P1-3** | `doctor schedule.skipping` ERRO ×10: `recon-wellfound` 12 windows skipped, `recon-mercor`/`recon-linkedin`/`recon-builtin` 12 each, 6 others — all *"the previous instance is still open (schedule.nowake), so the operation is waiting on work it never finishes."* | The recon operations are wedged because the heartbeat that would advance them is down (P0-1). After P0-1 the open instances advance or are cancelled. For any that stay wedged, cancel the stale open instance (`holon task supersede`/`cancel`) so the next window can start. | `doctor schedule.skipping` silent; each recon schedule starts a window or is deliberately paused. |
| **P1-4** | `doctor graph.unstaffed` ERRO ×10: 9 `repair`-stage + 1 `plan`-stage task has **no active employee who performs that role**. | A hire or role assignment: an employee with the `repair` (and `plan`) role must exist, or the tasks are reassigned. A staffing decision — **DECIDE** (Chair) which department owns repair, then `hr hire`/`hr reassign`. | `doctor graph.unstaffed` silent. |

---

## Part 5 — P2: instance hygiene debt (the always-on smell)

| # | evidence (live) | fix | class |
|---|---|---|---|
| **H-1** | **127** orphan Chair keys in `~/.config/holon/keys/` (re-counted). Each a valid credential; accumulates per scratch-home run. | `holon --home ~/holon keys gc --apply` (moves to `keys.quarantine/`), then wire the sweep into the tick. | FIX |
| **H-2** | **8.4 GB** in `~/holon/backups` (80 entries; one 4.5 GB `manual-2026-11-21T2100-execution` + ~76 operator `.bak`/restore dirs; kernel keep=3 retention works). **6** `holon.toml.bak-*` at the instance root. | Archive the operator artifacts (`mv` into `backups/archive/`, law 3); prune the 4.5 GB manual snapshot once confirmed unneeded. | FIX |
| **H-3** | `doctor scope.stray` ×9: `.audit-tmp/ .pytest_cache/ data/ docs/ research/ scripts/ state/ tests/ venv/` at the instance root, named by nothing. `doctor stray.db`: the empty 8 KB `work.db` (the audit's W-3 check firing live). | Remove the inert stray `work.db`; declare or remove the stray dirs. `venv/ .pytest_cache/ tests/ docs/ scripts/ research/` at the instance root mean **the dev checkout was run with `HOLON_HOME=~/holon`** at some point — the deeper defect (K-3). | FIX + DECIDE |
| **H-4** | `doctor skills.export_stale`: **2394** exported skill files differ from the library. | `holon skill export` again, or let the next skill change re-export. | FIX |
| **H-5** | `doctor telegram.token` ERRO: no bot token at `$HOLON_HOME/telegram.json` → every digest send fails. | **O-4 / A-1 from the prior plan** — and the token is **also still recoverable in the instance git history** (commit `57c6fa3`, 67 bytes). Rotate at the provider, write the new token to `~/.config/holon/telegram.json` (0600), verify `doctor telegram.token` clears. History exposure is a **DECIDE** (rotate+accept vs purge). | FIX + DECIDE |
| **H-6** | `doctor notion.mirror` ERRO: failing every pass — `404 object_not_found: Could not find data_source with ID d588b86f-…`. | Re-point the Notion mirror at a live data source (the ID was deleted/renamed in Notion), or disable the mirror. | FIX |
| **H-7** | `doctor automation.duplicate` ×11 groups (29 automations): duplicate `wake <name>` at the same `*/15` clock (e.g. 6 "wake Tess", 4 each "ARC-lead"/"CAR-lead"). | Retire the redundant schedule per group (keep one) — `holon schedule` retire on the duplicates. | FIX |
| **H-8** | `doctor schedule.nowork` ×11 (live wake, no ready work); `doctor automation.mis-tiered` ×5 (`daily-apply-digest`, `feed-bridge`, `liveness`, `inbox-scanner`, `loo-events-notify` timers running `holon` commands instead of approved operations). | nowork: disarm the idle wakes or give the department work. mis-tiered: `holon operation add --cron … --lane script` per the doctor's own suggested command, approve, retire the unit. | FIX |
| **H-9** | `doctor audit.chain` ERRO: event 1815 breaks the hash chain (the known concurrency fork; the Chair attested it on event 3584, "accepted"). | Standing — the attestation is the disposition. No action unless a **new** break appears. | DECIDE (closed) |

---

## Part 6 — The sequence

```
P0-1 (fix the CHECK constraint)  ──► tick green ──► P1-2 / P1-3 clear on their own
P0-3 (fence ~/.config/holon) ──► P0-4 (isolation apply --force)      [together]
P0-2 (launcher → release)      ──► code.dirty silent; the outage cannot recur from a dirty tree

P1-1 verified ; P1-4 staffing (DECIDE) ; H-5 token (DECIDE rotate + FIX write)

H-1 keys gc + wire ; H-2 prune ; H-3 stray ; H-4 export ; H-6 notion ; H-7 dup ; H-8 nowork/mis-tiered
```

**Critical path: P0-1.** Until the `automation_gates` constraint is repaired, every always-on
agent is down — no dispatch, no schedule, no lease renewal, no backup. It is one table rebuild,
behind a `holon backup`. Everything in Parts 3–4 is downstream and may clear on its own.

---

## Part 7 — What the kernel repo should learn (so this cannot recur)

The instance is the symptom; the distribution is the cause. These are KERNEL rows:

- **K-1 — an edited applied migration must be impossible, or loud.** The live instance ran an
  edited `0037` for two days while the kernel shipped a different `0037` checksum, and **nothing
  reported it**. `doctor`'s schema check compares applied-vs-shipped *names*, not the *checksum*
  of an already-applied migration. A `doctor schema.checksum` that re-hashes every applied
  migration against the kernel's copy would have caught this the moment `0037` was edited. (Law 6
  stops an edited *tracked* migration; it does not stop one already applied to a live instance
  whose checksum was recorded before the edit.)
- **K-2 — the check must name the repair, not only the symptom.** `dispatch.crashed` said
  `CHECK constraint failed: state IN ('gated','probing')` and never named `automation_gates` or
  said the constraint was stale. The error should name the table and compare the live CHECK to
  migration `0037`.
- **K-3 — the dev checkout leaked into `~/holon`.** `venv/ tests/ docs/ scripts/ research/
  .pytest_cache/` at the instance root mean `HOLON_HOME=~/holon` was set while running the suite
  or a dev command from the checkout. The test harness already uses `tempfile`; something ran
  without it. A guard belongs where that can happen. (The W-3 `stray.db` check surfaced the tip.)

---

## Part 8 — What this plan does NOT own

- The **prior plan** (`2026-11-23-remaining-gaps-redundancy-consolidation-and-operational-upgr.md`)
  owns the **kernel + structure** gaps; this file owns the **live instance's operational state**.
  They cross-reference (O-2→P0-2, O-4→H-5) and neither re-opens the other.
- The **Chair DECIDE rows** (P1-4 staffing owner, H-5 rotate-vs-purge, H-9 audit break) — recorded
  here, not made unilaterally.
- **Anything needing a provider login** (token rotation at BotFather, the Notion data-source choice)
  — a human at the provider.

**Resume here:** P0-1. Take a backup, rebuild `automation_gates` with the three-state CHECK, run
`holon tick`, confirm the heartbeat is green. The always-on fleet is down until that one table is
fixed.

# SECTION I-PRIOR-GAPS

# FILE: docs/design/2026-11-23-remaining-gaps-redundancy-consolidation-and-operational-upgr.md (lines 1,284)

---
status: proposed
date: 2026-11-23
description: "The execution plan for what remains after the 2026-11-23 segregation & operational-readiness audit: gaps by gate (DECIDE / WORK / CONSOLIDATE / OPERATE), the redundancies that audit surfaced, and the operational upgrades an always-on agent fleet needs before production. Carries the still-open kernel rows from the register (H27/B5, M3), adds the audit's new findings, and references — never re-opens — the rows another owner holds."
tags: [plan, outline, gaps, redundancy, consolidate, operational-readiness, audit, segregation]
---

# Outline plan — the gaps, redundancies, and operational upgrades

**Status:** proposed · **Date:** 2026-11-23 · **Supersedes:** nothing. It is the
execution successor to the **segregation & operational-readiness audit** of this date
(the audit is the evidence; this file is the work list).

**Rule this plan obeys:** every row names its **evidence**, its **gate**, and its
**class**. Nothing here is a date. Where a row is gated on the operator, it says so
instead of pretending to be engineering.

**Classes.** `DECIDE` = the Chair's, no code · `WORK` = bounded kernel/instance code ·
`CONSOLIDATE` = redundancy removal · `OPERATE` = a live-instance action (a command, not a
code change) · `AUTHOR` = uncompressible by code.

**Scope law (AGENTS.md law 10).** Every row below is about **stack A** — the `holon`
kernel, this repo, and the live instance at `$HOLON_HOME` (`~/holon`). Nothing here is a
finding about the Chair's stack-B runtime. The kernel half of a row is this repo's; the
instance half belongs to `$HOLON_HOME`; the two are kept distinct per row.

---

## Part 1 — What the audit measured (the gate, this session)

| Gate | Command | Result |
|---|---|---|
| suite | `python3 -m unittest discover -s tests -t .` | **green** — the 3 failures + 6 errors a first pass showed are **sandbox artifacts** (tests hardcode `dir="/tmp/holon-audit-scratch"` and write `~/.config/holon/keys/`); all 7 rerun **OK** with a writable HOME + the scratch dir present. No code defect. |
| lint | `python3 -m holon --home <scratch> lint --strict` | **0 errors · 219 warnings**, of which **186 are `scrub.home`** — operator context in **git-tracked** files. |
| lint (genome) | `scripts/genome lint --advisory` | **0 errors · 11 warnings** (6× `W006` overlapping plans, 5× `W014` ageing asks). |
| doctor (live) | `holon --home ~/holon doctor` | could not run read-only in the audit sandbox (`attempt to write a readonly database`); the standing live findings are taken from the register and `keys list`, not re-derived here. |
| liveness | `work.db` mtime + `.clock` | **live and healthy** — ticked 03:01, `work.db` (41 MB) growing in real time, schema at **38/38 migrations** (no drift). |

The audit's conclusion, which this plan executes: **the data and trust-boundary
infrastructure is production-grade; the weak points are operational hygiene and one
unenforceable law, not architecture.**

---

## Part 2 — Rows by gate

### Gate A · DECIDE — the Chair's, no code, blocks the most

| # | decision | what it unblocks | cost of leaving it |
|---|---|---|---|
| **A-1** | **Rotate the Telegram bot token and decide the history posture.** The token was committed to the instance repo in `57c6fa3`, moved to `~/.config/holon/telegram.json` (0600) and `git rm --cached` — but `git show 57c6fa3:telegram.json` still returns it. Evidence: instance `.git` is local-only (no remote). Decide: rotate + accept history (local-only, low risk), or rotate + purge. | the `telegram.token` finding; any future "is the instance safe to push" question | a live credential sits recoverable in 234 MB of local git history; the longer it sits the more true "rotate" becomes the only closure |
| **A-2** | **Agent read-reach into the kernel `.git`.** The live `[isolation] reads` grants the agent user `other::r-x` on the universal checkout **and its `.git`**, so every isolated body can read all kernel history (incl. the scrub leaks). Decide: keep (agents legitimately read law/skills) but exclude `.git`, or accept the wider grant knowingly. | W-2; the isolation reach posture | "read the code" silently means "read all operator context ever committed" — the one seam I would close first |
| **A-3** | **The scrub law's replacement (or retirement).** The two-repo model was folded in 2026-10-27; `is_overlay()` now detects an overlay by markers that no longer exist, so the scrub law enforces nothing on the one repo that is published. Decide: re-justify enforcement for a single public repo, or formally retire it and move operator context to role-cited `$HOLON_HOME/config/operator-context.md`. | W-1; 186 scrub warnings | the personal/global boundary is convention-only; the next contributor has no gate telling them what not to commit |
| **A-4** | **The register's standing Chair decisions** — H22 (browser-charter vs manifest), H20 (supervisor shell / browser-children uid), H3/H6/H2/M5 (holarchic config, Notion surfaces, runtime tool-index, dream authority matrix). **Referenced, not re-opened** — each is the Chair's by the register's own owner note. | their dependent WORK rows | cheap to decide, expensive to leave; each is named in `TODO.md` with its evidence |

### Gate B · WORK — bounded kernel code, mine

| # | task | size | evidence / gate |
|---|---|---|---|
| **W-1** | **Give the scrub law a single-repo enforcement, or remove it.** Implement A-3's ruling. If "re-justify": make `scrub.*` fire on **new/uncommitted** content and on **non-dated-record** tracked files, and exempt dated-frozen records explicitly (they may not be edited past their status line — `lint.py:_is_dated_design_record` already knows this). If "retire": delete the pack and its guard together. | small–medium | gate: `lint --strict` reports the 186 honestly (either 0 by scrubbing the records' *pointer*, or 0 by removing the law); a guard asserts the chosen policy. |
| **W-2** | **Exclude kernel `.git` from the agent read-reach** (the kernel half of A-2). `reach()` already resolves the distribution tree as a read; drop the `.git` sub-path, or grant the working tree but not the history. | one function, `isolation.py:reach` | gate: `test_isolation_redteam` mutation-verified — agent uid gets the tree but EACCES on `.git`. |
| **W-3** | **Flag a stray DB at the instance root.** A second empty `work.db` (8 KB, Nov 12) sits beside `execution/runtime/work.db`, violating the "every path derives from HOLON_HOME" rule. Add a `doctor` `scope.stray`-style check for `*.db` at the instance root that is not a declared path. | small | gate: doctor warns on a planted root `work.db`, silent when absent; a guard test. |
| **W-4** | **B5 — `holon onboard` + genesis blueprints** (register **H27**). One kernel command (actor `chair`, `--json`, `--non-interactive`), every step derived from live state, genesis applied as desired state. No new config keys, no cursor, no migration. | large | gate (register's own): end-to-end on a scratch home (`install.py` → `onboard --non-interactive` → `plan approve` → `doctor --cold-start` green; a re-run adds no rows). Depends on A-4's D1/D2/D3. |
| **W-5** | **M3 — the dream engine's missing tests + config rows** (register **M3**). Four promised tests (`test_a_second_concurrent_run_fails_on_the_unique_index`, `test_an_analyzer_cannot_write_to_memory_directly`, `test_an_injection_in_a_research_brief_is_scrubbed_and_held_back`, `test_a_dream_runs_off_the_heartbeat`) + a BYLAWS §6 row for `[dream]`'s four keys. | small | gate: full suite + strict lint + `bind.config` (the `[dream]` row must land in the same commit or `bind.config` fails). |

### Gate C · CONSOLIDATE — redundancy removal

| # | redundancy | evidence | action |
|---|---|---|---|
| **C-1** | **Overlapping "what is left" plans.** `genome lint` W006 names ≥4 plan files answering the same question (the 2026-11-08/2026-11-19 pair, and three 2026-11-15 automation audits). | `genome lint --code W006 --all` | **subject-split or archive**, do not delete (law 3). This plan joins that set — name what it owns (the audit's findings) so it is not a fifth rival. |
| **C-2** | **Operator `.bak`/restore-point accumulation in `backups/`.** 80 entries, 8.4 GB, dominated by one 4.5 GB `manual-2026-11-21T2100-execution` + ~76 `.bak`/`manual-*`/restore dirs. Kernel retention works (keep=3 `holon-backup-*`); these are **operator artifacts prune deliberately ignores**. | `du -sh backups/* \| sort -rh` | **OPERATE** (see O-1): prune by age, and record the rule. Not a kernel change — the kernel `prune` is correct to leave them. |
| **C-3** | **18 `holon.toml.bak-*` copies at the instance root.** Each a dated snapshot from a migration. | `ls ~/holon/holon.toml.bak-* \| wc -l` | **OPERATE**: keep the newest 1–2, archive the rest (law 3 — move to `backups/archive/`, do not delete). |

### Gate D · OPERATE — live-instance actions (a command, not a code change)

| # | action | evidence | done when |
|---|---|---|---|
| **O-1** | **`holon keys gc`** to collect the 127 orphan chair keys into `keys.quarantine/` (recovery is a `mv`), **and wire it into the heartbeat** so it stops re-accumulating (127 accrued since the last sweep of 78). | `ls ~/.config/holon/keys/*.chair \| wc -l` → 127; `holon keys gc` exists and moves to `keys.quarantine/` | orphans collected; a recurring trigger (tick or timer) calls `keys gc` each cadence. |
| **O-2** | **Point `bin/holon` at a tagged release, or enforce commit-clean-before-tick.** The launcher symlinks into the working tree of an actively-developed checkout — HEAD moved 3× during the audit. `code.dirty` is structurally guaranteed to fire, and an uncommitted raise takes dispatch/retros/incidents down on the next tick. | `readlink -f $(which holon)` → the checkout; `code.dirty` is an **error** in doctor | launcher resolves to a release tag (not `main`'s working tree), **or** the heartbeat refuses to tick a dirty tree. |
| **O-3** | **Prune the operator backup artifacts** (C-2, C-3) and set a retention note so the next sweep is scheduled, not remembered. | `du -sh ~/holon/backups` → 8.4 GB | backups/ back to kernel-managed `holon-backup-*` only (+ one archive dir); 144 GB free confirmed after. |
| **O-4** | **Rotate the Telegram token** (A-1) and confirm the new token reaches `~/.config/holon/telegram.json` (0600) and `doctor telegram.token` clears. | `doctor telegram.token` | live digest send records `sent`; the old token is dead at the provider. |

### Gate E · AUTHOR / DECIDE — uncompressible by code

| # | work | why code cannot do it |
|---|---|---|
| **E-1** | **The instance backup destination** — `doctor backup.same_device` warns that `backups/` is on the same disk as the instance. Choosing an off-device or synced mount is the operator's environment. | it is a fact about the operator's hardware, not the kernel. |
| **E-2** | **The scrub triage itself** — if A-3 = "re-justify", a human decides which of the 186 dated records carry operator context that must move vs. stay as frozen evidence. | scrubbing a dated record rewrites the evidence it was written to hold (AGENTS.md). |

---

## Part 3 — The sequence

```
A-1 (rotate token) ─────────────────► O-4 (confirm rotation)         [minutes, Chair]
A-3 (scrub ruling) ──┬──► W-1 (enforce or retire) ──► re-measure 186
A-2 (reach posture) ─┴──► W-2 (exclude .git)        [one function + guard]

O-1 (keys gc + wire)        O-2 (launcher → release)     O-3 (prune backups)   ── all independent, do first
W-3 (stray-db check)        W-5 (M3 dream tests)                              ── independent, bounded

A-4 (D1/D2/D3) ──► W-4 (B5 onboard)   [large; the Chair's three sub-decisions gate it]
C-1 (plan overlap) ── archive/relink this plan into the W006 set
```

**Critical path:** O-2 (the launcher) is the single most load-bearing row for the
always-on goal — it is the difference between "the heartbeat runs tested, committed code"
and "the heartbeat runs whatever is on disk." A-1/O-4 (rotate the token) is the most
time-sensitive. Everything else is either unblocked now (O-1, O-3, W-3, W-5) or gated on a
Chair decision (W-1, W-2, W-4).

---

## Part 4 — What I would do first, and why

**Three rows are unblocked today and need no decision:**

1. **O-1 — `holon keys gc` + wire it.** The command exists; 127 orphans is a credential
   surface that grows every scratch-home run. One command plus one timer line.
2. **O-2 — the launcher.** It is the one operational gap that directly contradicts
   "production-grade always-on": the heartbeat currently runs a live working tree. Pointing
   `bin/holon` at a release (or refusing to tick dirty) is the highest-leverage change here.
3. **A-1 / O-4 — rotate the token.** Minutes of the Chair's time, closes the only confirmed
   secret exposure.

**Then A-3 → W-1** (the scrub law), because 186 tracked warnings is the largest single
number in the gate and the law that should be catching them is the one that no longer fires.

**The one thing I would not do** is start W-4 (B5 `onboard`) before A-4's D1–D3 are ruled —
the command's whole shape (kernel vs installer, blueprint home, quiet hours) is those three
decisions, and building it first means rebuilding it.

---

## Part 5 — What this plan does NOT own (referenced, not re-opened)

- **H11** (jcode seam) — owner: the operator + `adapters/`; kernel half fixed and guarded.
- **H19** (Command Center panels) — owner: the DSH console, not this repo.
- **H22, H20, H3, H6, H2, M5** — the Chair's, per A-4.
- **The 973-line design review's unexamined findings** and the **375-row gap** named in
  `2026-11-20-outline-plan.md` §6 — unmeasured here; this plan does not claim them.

## Part 6 — Not measured, and the risk

- **The live `doctor` run** could not execute read-only in the audit sandbox; the standing
  findings here are from the register and `keys list`, not a fresh live doctor. O-2 and O-4
  should be re-derived against a real `holon doctor` before they are called done.
- **The 186 `scrub.home` warnings** were triaged by count and by tracked-vs-untracked, not
  by reading all 186 — E-2 is the reading pass.
- **The risk.** This plan's heaviest row (O-2) is operational, not code, which is the
  comfortable shape — but it is also the row most likely to be deferred because it "works
  today." It works today on committed code; the day it does not is the day an untested edit
  reaches dispatch. That is the row to do first, not last.

---

> ## EXECUTION RECORD — 2026-11-23
>
> **Two WORK rows are done and landed. The rest of the plan is unchanged and still open.**
> This block is appended, not edited in place (dated-frozen); the rows above stay as written so
> the plan remains the record of what was proposed, and this records what happened.
>
> | row | outcome |
> |---|---|
> | **W-3** | **Done.** `stray.db` added to `holon/integrity/doctor.py` (the file half of `scope.stray`): a `*.db`/`-wal`/`-shm` at the instance root that no kernel path declares is a warning. Guard in `tests/test_integrity.py`, **mutation-verified** (narrow the glob to a non-matching suffix → the guard fails; restore → it passes). Landed in `ec76dee`. |
> | **W-5 / M3** | **Done, and it found a real defect.** Tests-first on the three missing guards caught a live bug: `analyze` puts the body's own `summary` into a proposal's `evidence`, and the insert scrubbed `content` but **not** `evidence` — so a credential a run printed landed unscrubbed in `dream_mutations.evidence`. Fixed at the single write choke point (`dream.py`), mutation-verified. The three tests ship in `tests/test_dream.py::TheDreamAnalyzerStaysInItsLane`; the suite is 29 green. The M3 config-table half needed no work — the four `[dream]` keys were renamed during implementation and are all documented in BYLAWS §6 (`bind.config` clean). Register **M3 closed**. |
>
> **What the execution changed about the plan's own premises, recorded honestly:**
>
> - **HEAD was briefly red, and it was this plan's O-2 hazard made real.** The concurrent M3
>   commit (`5b8ee28`) landed the `test_dream.py` additions **without** the `dream.py`
>   evidence-scrub that makes them pass — a test and its fix in separate commits. The
>   evidence-scrub landed in `ec76dee`, so HEAD is green again. This is exactly what O-2 ("point
>   the launcher at a release, or refuse to tick a dirty tree") exists to prevent: a half-landed
>   change is live on the next tick. **O-2 is now the most urgent row, not merely the heaviest.**
> - **The plan-overlap tripwire fired once, as designed.** `NoTwoLiveRecordsAnswerOneQuestion`
>   pins the set of "what is left" plan pairs; this plan added one pair (with
>   `2026-11-20-outline-plan.md`). The baseline was updated with the acknowledged pair rather
>   than resolving it by deletion (law 3) — the C-1 row's own subject-split is the resolution.
>
> **Still open, unchanged, and still accurately described by the rows above:** A-1 (token
> recoverable in instance git history — re-verified this session, still 67 bytes at `57c6fa3`),
> A-2 (agent read-reach into kernel `.git` — still granted in the live `holon.toml`), A-3 (the
> scrub law still cannot fire on the one published repo — `is_overlay()` still keys on the
> retired overlay markers), O-1 (127 chair keys, re-counted this session), O-2 (launcher still
> resolves to the working tree, re-verified), O-3/C-3, O-4, and the Chair-DECIDE rows A-4/W-4.
>
> **No new plan is minted for these.** They are already owned here and in
> [`2026-11-23-operate-runbook.md`](2026-11-23-operate-runbook.md); a second "what is left"
> file would be the fifth rival this plan's C-1 row names, not a resolution of it. The next
> session resumes from this block, not from a new plan.

---

> ## ADDENDUM — 2026-11-23: the Telegram interaction layer
>
> **Why this is an addendum and not a fifth plan.** C-1 names the rival-plan problem and
> `NoTwoLiveRecordsAnswerOneQuestion` pins the set; a second "what is left" record would fail
> that gate rather than resolve it. The Telegram work therefore joins this plan, in this plan's
> own classes, with this plan's own rule per row: **evidence, gate, class**.
>
> **Evidence base.** `research/audits/context-pack-2026-11-23-telegram-surface/` — a
> fresh-context review of the two bot surfaces, verified finding by finding at `3dac5dc`:
> **13 of 16 findings confirmed, 1 refuted, 1 law citation refuted**, and three claims in the
> pack itself corrected (`CORRECTION.md`). The measurements are re-derivable
> (`measure_surface.py`, `E-MEASURED.txt`); the per-finding verdicts are in `VERIFICATION.md`.
>
> **Every row here is stack A** (law 10): the adapter in this repo and the instance's units. The
> gateway's own Telegram adapter is stack B and is touched only as a boundary contract (D-T1).
>
> **Every code row is tests-first** (law 9): a change under `adapters/` or `holon/` that brings
> no change under `tests/` fails CI (`tools/tests_first_gate.py`), and each row names its guard.

### Gate B (continued) · WORK — the Telegram rows, in the order they unblock each other

| # | task | size | evidence / gate |
|---|---|---|---|
| **T-0** | **Stop `_telegram_surface` returning before it checks anything.** It resolves the token from the instance only, then returns when it finds none — so on this instance `telegram.buttons`, `telegram.serve` and `telegram.contract` never execute. | **3 lines + 1 test** | evidence: `doctor.py:534-537` appends `~/.config/holon` only when it *is* the instance home; `:547-551` raises `telegram.token` and returns; `$HOLON_HOME/telegram.json` is absent. The live instance has already opened `Incident: doctor reports telegram.token` (a `research` node, ready). gate: a home with no `telegram.json` but a populated `~/.config/holon/telegram.json` must reach the `telegram.buttons` probe; mutation-verified by restoring the scoping. |
| **T-1** | **Keep the keyboard on the first tap.** The confirm edit omits `reply_markup`, which removes the inline keyboard from the message it just told the reader to press again. Every mutating path (approve, reject, answer) dead-ends here. | **1 line + 1 test** | evidence: `holon_telegram.py:659-660`. gate: a fake-API test asserts the confirm edit carries `reply_markup` and the second tap executes; then one real two-tap on the restarted unit (O-T1). |
| **T-2** | **One token resolver; the environment stops deciding the bot.** Resolution becomes `--token-file`/`HOLON_TELEGRAM_TOKEN_FILE` → `$HOLON_HOME/telegram.json` → `~/.config/holon/telegram.json` → fail closed; `getMe` asserts the expected username; `deliver` refuses on mismatch. | **small** | evidence: `:949-953` assigns `TELEGRAM_BOT_TOKEN` last, so it wins; the only live clock is the gateway's and it exports the other bot's token, so the digest leaves on `@ip_holon_bot` while `telegram.token` verifies `@ip_holonc_bot`. gate: a test injecting a bogus `TELEGRAM_BOT_TOKEN` proves it is ignored; a test proves `deliver` refuses a mismatched username. **Depends on D-T1 for which bot wins** — the code shape is the same either way. |
| **T-3** | **Give the long-poll a socket timeout longer than its own wait.** The requested 25 s is overwritten with the socket's 30 s, so a quiet cycle always ends in `read operation timed out` — the exact 31-second cadence in the unit's journal. | **1 line + 1 test** | evidence: `:490` asks 25 s; `:181-184` overwrites it with `self.timeout`; `:159-165` passes the same value to `urlopen`. gate: a test asserting the socket timeout exceeds the poll timeout by a margin. |
| **T-4** | **Make "the surface is up" mean something, and end the waivers.** A `[checks.class.telegram-surface]` entry backed by an adapter-owned `probe --json`: identity (`getMe` username + no webhook), a heartbeat file written each poll (age, pid, consecutive errors, `conflict`), code freshness across **both** `holon_telegram.py` and `render.py`, and the renderer contract. A stale poller also puts one warning line on the digest. | **medium** | evidence: `telegram.buttons` reads only `systemctl is-active`; `telegram.serve` compares only the adapter's mtime; **no check asserts that a consumer exists** — both pollers were dead ~43 h while 2,116 `notify` rows recorded `sent`; the two `telegram.serve` incidents were waived because no `[checks.class]` entry existed. The mechanism already exists in the live config (`[checks.class.<name>]` with `commands`/`timeout`/`why`). gate: a planted stale heartbeat and a planted fresh one; `code_fresh` fires on a `render.py` mtime newer than the serve; a unit with no consumer raises an error, not a warning. |
| **T-5** | **Make the taps land where they say.** Route `nav:<screen>:page:<n>` and `nav:people:dept:<slug>` to the screen they name; carry `emp:<id>`/`dept:<slug>` in the people rows so a person can be addressed. | **small** | evidence: `render.py:181-188` and `:669` emit those callbacks; `holon_telegram.py:590-595` calls `self._screen(action, chat_key=chat)`, discarding both `page` and the id; `:739-756` builds people rows without ids. gate: `nav:approvals:page:1` renders page 1; a department tap renders that department; every screen past 12 rows is reachable. |
| **T-6** | **Render a heartbeat that ages.** `_iso_or_text` passes the timestamp's own epoch as `now`, so every stamp reads "just now"; and Home never passes one, so it reads "never". | **2 lines + 1 test** | evidence: `render.py:201-219`; `holon_telegram.py:803-805` passes no `heartbeat=`. gate: a two-hour-old stamp renders "2 hours ago". |
| **T-7** | **Say the kernel is down instead of "Nothing needs you."** | **small** | evidence: `absence("kernel_down")` exists at `render.py:433` and has **zero callers**; `Holon.json` returns `{}` on any failure, and every screen's `{} or []` renders an empty organisation. This is the 2026-11-20 audit's A1, still open. gate: a stubbed kernel that raises renders `kernel_down` on every screen. |
| **T-8** | **Budget buttons by button, and bound `callback_data`.** `_fit` counts button *rows* against a 90-button cap, then appends the 6-button nav outside the budget; `open:incidents:<class>` and the department slugs are unbounded against Telegram's 64-byte `callback_data`. | **small** | evidence: `:369` `row_buttons = len(row_keys)`; `:374` the comparison; `:358` `cur_keys + nav`; no clipping in `render.py`. gate: a 3-button-per-row screen budgets 3; a long failure class and a long slug produce a callback under 64 bytes (hash or clip). |
| **T-9** | **Let the phone originate a staff message or a work request.** Preview card → confirm tap → `holon msg send emp:<id>\|dept:<slug>` / `holon msg request <dept> <title> --intent …`. | **medium** | evidence: the kernel already has all five `msg` verbs under the `employee` actor class, which includes the Chair (`cli.py:2608-2670`); the phone exposes one of them. gate: nothing writes before the confirm tap; a non-Chair sender is refused; an ambiguous name renders disambiguation, not a guess. **Gated on D-T2.** |
| **T-10** | **Answer plain text with a routing card instead of a dead end.** | **small** | evidence: `:534-538` answers "Send /help to see what I can do." gate: plain text performs zero kernel writes until a target and a confirm; the card offers message / request / search / discard. **Follows T-9.** |
| **T-11** | **Show the backlog honestly and make it navigable.** Board grouped by stage with working paging; approvals defaulting to Chair-owed with an "all" toggle; `/window`; messages grouped by target with threads. | **medium** | evidence: `:812-820` caps the board at 15 ready rows; there is no `window` and no `messages` screen; the instance holds 339 ready, 279 failed, 1,367 proposals, 489 unacknowledged in `dept:executive` alone. gate: stage grouping renders 133 plan / 88 retro / 54 research / 31 approve; the approvals toggle changes the set; `window` and `thread` render. No bulk mutation. |

### Gate C (continued) · CONSOLIDATE — the redundancies this round surfaced

| # | redundancy | evidence | action |
|---|---|---|---|
| **K-1** | **Two token resolvers that disagree.** The adapter resolves env → instance → shared config; `doctor` resolves instance-only and then stops. This is T-0 and T-2 seen from one angle. | `holon_telegram.py:904-954` vs `doctor.py:513-551` | **one resolver**, called by both; the adapter owns it (law 2's direction), the kernel calls it. |
| **K-2** | **One send path, six dialects.** 23 `api.send` sites; `parse_mode` on two; six ad-hoc `[:3900]` cuts; escaped text on one path and raw kernel stdout on five. | `:479`, `:576` carry the mode; `_act`, `_second_tap`, `/msg`, the nav edit and the answer prompt do not | **one `_send()`/`_edit()` helper** — escape, mode, budget, buttons. Folds into T-1 and T-5 rather than a separate row. |
| **K-3** | **A dead chunker beside the live one.** `render.chunk` is 64 lines with no caller in the adapter, and five tests exercise it instead of the live `_fit`. | `render.py:346-409`; `tests/test_tg_render.py` calls `R.chunk` in five places | **port its two guards into `_fit`, migrate those tests, then delete it.** T-8 is the same change from the other side. |
| **K-4** | **A non-redundancy, recorded so nobody re-opens it.** The duplicate `--json` on four `digest` fetches is harmless: `GLOBAL_ARGS` are applied to every subparser. | `cli.py:4633`; measured `digest --all --json` → exit 0 | **no action.** Listed because the review raised it and a later reader will too. |

### Gate A (continued) · DECIDE — two Telegram rows, both the Chair's

| # | decision | what it unblocks | cost of leaving it |
|---|---|---|---|
| **D-T1** | **The bot split (R1).** Which bot carries stack A's outbound digest: the conversational bot in the instance's own config, or the agenticos bot the gateway currently exports? The recommendation is a strict split — one bot per stack, permanently — with the display title renamed so the phone shows one identity per stack. | T-2's direction; the liveness contract's `expected_username`; the operator's "two surfaces, never whole" complaint | the digest's destination is decided by whichever process happens to tick, which is not a decision at all |
| **D-T2** | **Phone-originated writes (R4).** May a tap on the phone write into an employee's inbox or open work in a department? The recommendation is yes, behind preview + confirm, using the authority the kernel already grants the Chair. | T-9, T-10 | the phone stays a read-only surface while the kernel supports delegation, and "operationalize the agent-level interaction" stays unanswerable |

### Gate D (continued) · OPERATE — two Telegram rows, added to the runbook

| # | action | evidence | done when |
|---|---|---|---|
| **O-T1** | **Restart the inbound unit and prove a poller exists.** Both bots currently have no consumer; the dashboard unit's journal ends 2026-11-21 09:43 with no restart since, despite `Restart=always`. | `measure_surface.py`: no `409 Conflict` on either token; `telegram-offset` mtime 2026-11-21 08:56 | a `getUpdates` probe answers `409 Conflict` (a consumer is polling), and the offset advances within a minute of a message |
| **O-T2** | **Confirm which bot receives the digest** before D-T1 is ruled, so the change is a decision rather than a surprise. | `~/.operant/.env` holds the other bot's token and the gateway runs the only clock organ | the operator names the bot they see the digest in, and it matches `expected_username` once T-2 lands |

### The sequence

```
T-0 (doctor stops returning early)  ──► T-4's liveness contract can execute at all
T-1 (confirm keyboard)              ──► T-5, T-9 are testable on a real phone
D-T1 (bot split) ──► T-2 (one resolver) ──► O-T2 (confirm) ──► O-T1 (restart, poller alive)
T-3 (poll timeout) ──► a quiet cycle stops looking like a failure
T-6, T-7, T-8 ──► the screens stop lying (heartbeat, kernel-down, budgets)
D-T2 ──► T-9 ──► T-10
T-11 (honest backlog) ── independent of D-T2, blocked only by T-5's paging
K-1/K-2/K-3 land inside T-0/T-1/T-5/T-8, not beside them
```

**Critical path:** `T-0 → T-1 → T-2 → O-T1`. The first two are small enough to land in one
sitting and are the difference between "a surface that answers" and "a surface that exists".
`T-0` is first because while it returns early, every other Telegram check — including the ones
this plan adds — is dead code on the live instance.

### What this addendum does not own

- **The gateway's Telegram adapter** (stack B, law 10). D-T1 is a boundary contract with it, not
  a change to it. `telegram_dm_topics_enabled` (the old B12) and the gateway's own poll loop stay
  stack B's.
- **O-1..O-4, A-1..A-4, W-1/W-2/W-4** — unchanged and owned above. A-1 (token rotation) touches
  the same file as T-2 and should be done **before** it, so the resolver is written against the
  token that will survive.
- **The three refuted or downgraded review claims** — the duplicate `--json` (K-4), and the
  "Law 2 breach" reading of `doctor.py` (the tree's own precedent is `_notion_mirror`; the real
  defect is K-1's duplication).
- **Delivery receipts.** No Bot API surface proves a phone read anything; R3 accepts that silence
  explicitly and this plan does not invent a mechanism for it.
