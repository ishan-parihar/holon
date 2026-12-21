---
verified: "984e3f8"
covers: "holon/**,tools/**,bin/**,goal-pipeline/**"
---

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
    WDB[("work DB<br/>holding.db · 47 tables")]
    MDB[("memory DB")]
    KB[("kb/")]
    HOMES["adapters/*/home<br/>harness sandboxes"]
  end

  subgraph kernel["the kernel (holon/ — no state, no harness named)"]
    CORE["core/<br/>vocab · contract · db · ids · paths"]
    EXEC["execution/<br/>work · org · bylaws · service<br/>drivers · isolation"]
    CAP["capabilities/<br/>memory · kb · context · skills<br/>playbooks · decisions"]
    INT["integrity/<br/>lint · doctor · conformance<br/>backup · gc · keys"]
    CLI["cli/ + mcp.py<br/>the two interfaces"]
  end

  CLI --> EXEC
  MCP["mcp.py"] --> EXEC
  EXEC --> CORE
  EXEC --> CAP
  EXEC --> INT
  EXEC --> WDB
  CAP --> MDB
  CAP --> KB
  EXEC -->|"spawns, as the agent user"| ISO["isolation.py<br/>runner · broker<br/>(never writes the work DB)"]
  ISO -.->|"relays claim/submit"| EXEC
```

## The one rule that shapes everything

**One writer per database.** `holon.execution.work.Work` is the *only* writer of the work
database; `holon.capabilities.memory.Memory` is the only writer of the memory database;
`holon.capabilities.kb` the only writer of `kb/`. Every other capability opens them read-only.
Law 3 in `AGENTS.md`, enforced by `holon lint`. It is why the system can be audited at all:
there is exactly one place a status change, a lesson or a knowledge entry can come from, and it
logs a hash-chained event when it does.

**Where those files live is `holon/core/paths.py`'s call, not a literal.** In a `legacy_single`
home the work DB is `execution/runtime/work.db` and memory is `capabilities/memory/memory.db`;
in a `multi_repo` home (`holon.toml` + `holding/`/`ventures/`/`services/`/`plugins/`) the work
DB is the holding shard `var/db/holding.db` and memory prefers `var/db/memory/memory.db`, with
careful fallbacks while a legacy file is still the only populated store. Callers resolve
`Home.work_db` / `Home.memory_db`; nothing else hardcodes the path.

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
`integrity → execution` ×3 (`doctor.py` opens the Kernel at three module-scope sites: the `org`
module whose approver ref a message names, the `autonomy` policy it enforces, and the `service`
module whose command registry a finding points at -- because a checker that reads what it checks is
the point), all four named in `imports.DELIBERATE_UPWARD`. The remaining `integrity → execution`
sites are function-local and are not edges.

**RE-MEASURED 2026-11-23: four entries, and the list names MODULES, not layers.** `doctor.py`'s
three sites are three allowlist entries beside `context.py`'s one, so "the two deliberate edges" was
true of the diagram and false of the allowlist. The pack's first version listed only
`holon.execution`, so it resolved a PREFIX and not its children -- and when an `UnboundLocalError`
fix moved one of doctor's imports to module scope, a correct import was reported as a reverse edge
(and the resulting cycle warning with it). The allowlist was completed and the doc corrected
together, because an allowlist that lags the code is a gate that cries wolf.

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
| `holon/capabilities/memory.py` | institutional memory (scopes, kinds, promotion) | write the work DB |
| `holon/capabilities/kb.py` | knowledge bases and their blueprints | — |
| `holon/capabilities/context.py` | the stage's context bundle | — |
| `holon/capabilities/skills.py` | the skills library (three layers) | — |
| `holon/capabilities/playbooks.py` | a job's protocol and rubric, versioned | — |
| `holon/capabilities/decisions.py` | the decision-model client; **every caller has a safe default** | block a run |
| `holon/integrity/lint.py` | the artifact rubric (26 packs; `lint.PACKS` is the count, so it cannot drift) | read live state |
| `holon/integrity/doctor.py` | live-state checks | check artifacts |
| `holon/integrity/conformance.py` | whether a harness speaks the contract | — |
| `holon/ux/` | the operator projections every surface reads (pulse, inbox, scorecard, evolution, trace) and the audited command router | write the graph directly — verbs go through `Work`/`Service` |
| `holon/mcp.py` | the organization as MCP tools (stdio) | — |
| `holon/cli/` | the command registry and its actor classes (a package since the W1-3 split: `_core` holds the registry, `_dispatch` the parser) | — |
| `holon/vendor/genome.py` | the **vendored** project-genome CLI (~14.7k lines, `2026.12.20-6`) that `holon/capabilities/kb.py` drives; built from the canonical `project-genome` repo (`dist/genome.py`, sha-pinned in `kb.py`), and `scripts/genome` is a symlink to it | be edited in-tree — it is a separate distribution with its own pin |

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
  participant DB as the work DB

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
    KDB[("work DB<br/>memory DB")]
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

- **A new command.** Add it with `@command(path, actor, help, ...)` in the matching `holon/cli/*.py` module. The actor
  class is required and asserted against `vocab.ACTOR_CLASSES` (law 8). Regenerate
  `docs/COMMANDS.md`; `holon lint` fails if you forget.
- **A new configuration key.** Add it to `DEFAULT_CONFIG` in `service.py` and a row to
  `docs/BYLAWS.md` §6; the `bind.config` lint rule fails until both exist.
- **A new gate on the work graph.** A `Rules` method in `service.py`, called from the point in
  `Work` that changes the status — never a parallel mutation. Its guard goes in `tests/`, and its
  defect goes in the `AGENTS.md` ledger with a test name.

All three are checked by `holon lint --strict`, so the change is incomplete until the tooling
agrees.

<!-- genome:begin structure_map -->
### Top-level layout

- `adapters/` (17 item(s))
- `bin/` (1 item(s))
- `docs/` (31 item(s))
- `eval/` (1 item(s))
- `genome/` (2 item(s))
- `goal-pipeline/` (6 item(s))
- `holon/` (17 item(s))
- `research/` (4 item(s))
- `schemas/` (9 item(s))
- `scripts/` (10 item(s))
- `tests/` (259 item(s))
- `tools/` (26 item(s))

### Code budget summary

- Scanned: 631 file(s)
- Exceeding budget (800L / 32000B): 80
- Archive root: `archive/`
<!-- genome:end structure_map -->
