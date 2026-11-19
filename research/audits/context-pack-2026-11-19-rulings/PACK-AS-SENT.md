# CONTEXT PACK — context-pack-2026-11-19-rulings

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


# SECTION A-STATE

# FILE: docs/ARCHITECTURE.md (lines 7,113)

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
`capabilities → execution` ×1 (`context.py` imports `Work` for its type) and `integrity → execution`
×1 (`doctor.py` opens the Kernel, because a checker that reads what it checks is the point). The
remaining `integrity → execution` sites are function-local and are not edges.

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
| `holon/integrity/lint.py` | the artifact rubric (twelve packs) | read live state |
| `holon/integrity/doctor.py` | live-state checks | check artifacts |
| `holon/integrity/conformance.py` | whether a harness speaks the contract | — |
| `holon/mcp.py` | the organization as MCP tools (stdio) | — |
| `holon/cli.py` | the command registry and its actor classes | — |
| `holon/vendor/genome.py` | the **vendored** project-genome CLI (8,645 lines) that `holon/capabilities/kb.py` drives; pinned, and `scripts/genome` is a symlink to it | be edited in-tree — it is a separate distribution with its own pin |


# SECTION B-EVIDENCE

# FILE: research/audits/context-pack-2026-11-19-rulings/B-EVIDENCE.md (lines 1,86)

# B-EVIDENCE — the measured position, with owner and class

Measured at HEAD (2026-11-19 evening) unless a row names another commit. Classes: `[LIVE]` =
re-measured now; `[PRIOR]` = recorded at a dated commit, re-derivable from the named owner;
`[UNCONFIRMED]` = not measured, and the row says what would.

## E1 — the gate, as a pristine checkout sees it [LIVE]

| measure | value | owner |
|---|---|---|
| `git archive HEAD` → `lint --strict` | **1 error, 105 warnings** | run this session on `/tmp/holon-pristine` |
| the error | `ad.bound` on AD-006 (no binding, no meta-invariant marker) | `holon/integrity/lint.py:pack_ad` |

The 105 warnings, by family (population: a pristine archive of this repo at HEAD; basis: one
`lint --strict` run; selection: the pristine archive, not the working tree):

| family | count | whose content |
|---|---|---|
| `record.status` — 58 records with no frontmatter, 6 with an off-vocabulary status | 64 | the operator's dated records, most predating `project-genome` |
| `scrub.home` | 11 | the operator's own tooling paths |
| `genome.W014` / `genome.W006` | 11 | asks left open 12 days; plan topics that rhyme |
| `record.topic` | 7 | dated records that answer the same question |
| **outside `docs/design/`** | **12** | `genome.W006` ×5, `genome.W014` ×5, two plan-topic pairs |

So **93 of the 105 are warnings about content `AGENTS.md` assigns to the operator's overlay**, and
the universal repo is forbidden to rewrite it. This is the measurement that reframes D6 and R15.

## E2 — the structural census of the execution layer [LIVE]

21 modules, **13 module-scope edges**, **zero non-trivial strongly connected components** — a sparse
acyclic hub around `service.py` (fan-out 5; fan-in ≤2 anywhere). Co-change across the last 200 commits
touching `holon/execution/`: `service~work` 14, `isolation~service` 11, `schedules~service` 6,
`briefs~service` 5, `service~ventures` 5. Owner:
`research/audits/context-pack-2026-11-19-agentic-experience/census_execution.py` (kept, stdlib,
re-runnable), output beside it.

## E3 — the layer graph, as the code imports [LIVE]

`holon/integrity/imports.py` (`pack_imports`) reports **16 findings, all warnings**: one layer cycle
(`capabilities -> cli -> execution -> integrity -> mcp`) and 15 reverse edges against the declared
`ARCHITECTURE.md` direction. The pack gates exactly one thing — a module-scope import of the
interface layer (`cli`/`mcp`) from outside it — and that is clean today.

## E4 — the tests [PRIOR 2026-11-19, full run]

1,902 tests, **4 failures + 1 error, 14 skipped**, all pre-existing or peer work; none in the paths
this session touched. Owner: `~/.audit-scratch/suite-2026-11-19.log` (outside the repo; the run is
recorded in `E-EVIDENCE.md` of the agentic-experience round).

## E5 — the register [LIVE]

**22 done, 5 open (H11, H19, H20, H22, H27), 3 blocked (H2, H3, H6).** The 5 open are all
decision-gated or owner-rescoped (H11 = an operator hire; H19 = the DSH console; H22 = an instance
law; H20 and H27 = the Chair's). Owner: `TODO.md`.

## E6 — what is NOT measured [UNCONFIRMED]

These are the rows whose absence the plan's R4 now names; the round is asked to say which of them
each ruling actually needs.

- **Queue depth at the five chokepoints** — the Chair's approve queue, the incident queue, the claim
  lease path, the notify path, the broker request path. No counter exists. What would settle it: a
  read-only sample over N ticks.
- **Per-unit invocation and outcome counts** — 32 units, 64 services; the only end-to-end measured
  department is one (`applications.jsonl`, 1,103 rows: 704 failed, 99 unconfirmed [LIVE, one
  department]). The other 31 units have no outcome measure.
- **A law→mechanism map for all ten laws.** Partially measured this session: law 8 (actor classes) is
  now guarded by `bind.actor` with 180/180 commands carrying an actor; law 9 (tests first) has no
  automated check and cannot have one (it is temporal); law 10 (two stacks) is `pack_boundary`; laws
  1–7 and 11 have packs (`agnostic`, `schema`, `bind`, `ref`, `boundary`, `scrub`). A one-page table
  binding each law to the pack that enforces it does not exist.
- **Loop redundancy** — 15 feedback loops registered in `service.py::triggers`; whether any two do the
  same work is unmeasured.
- **The hash chain's write cost** — every status change appends a chained event (`db.py:217-220`);
  the chain serializes by design (tamper-evidence), and its throughput ceiling under real write
  concurrency has never been measured.

## E7 — what this evidence does NOT cover

- **The live instance's state** — departments, employees, incidents, work items. Read-only, and
  deliberately not packed (rule 10).
- **Stack B** — the operator's venture runtime. Law 10: a finding about one stack is never evidence
  about the other.
- **The runtime's lived behaviour** under failure — the cross-seam tests the second review ranked
  first (isolation runner, broker, adapters) do not exist, so "the kernel works" is a claim the
  suite cannot currently support end to end.

# SECTION C-LAW

# FILE: AGENTS.md (lines 52,72)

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


# SECTION D-ANALYSIS

# FILE: docs/design/2026-11-18-the-two-drives-in-tandem.md (lines 33,253)

## 1. The ruling this audits

> I do not want to put any kind of plasticity budget on the systems transmutation and transformation
> aspects when the self evolution and healing is happening. The key is to ensure that both the
> healer and the system integrity immune system and the evolution, expansion and feature upgrade
> mechanisms should work in tandem with each other so that those two drives, Agape and EROS, can
> effectively balance and internalize everything effectively.

Two consequences follow immediately, and they are load-bearing for everything below.

**First, G11's recommendation is withdrawn.** The record proposed a hard cap on concurrent
experiments and net surface growth. That proposal is superseded: a cap on Eros bounds the drive the
Chair is asking to strengthen.

**Second, removing the cap removes the only existing regulator.** `[budget]`'s six ceilings are the
only mechanism that bounds either drive's claim on shared capacity, and they are shared, not
per-drive — measured 2026-11-12, an uncapped department already starved a scheduled one (`oss-growth`
ran 5 times with 0 results while its seven scheduled operations could not start). Without the cap,
**nothing** decides how much repair and how much exploration happen. A cap replaced by nothing is not
freedom; it is a system where whichever drive shouts loudest wins.

So the design question is not "how much may Eros take". It is: **what decides the split, per period,
on evidence, without a human?**

## 2. The two drives, in this system's own terms

| | **Agape** — Integrity | **Eros** — Evolution |
|---|---|---|
| Charter | keep what exists true, and remove what is no longer true | find an unexploited dimension, vary, select, retain |
| Verbs | audit, quarantine, supersede, expire, prune, repair | vary, assay, graft, promote, rollback |
| Question it answers | *is this still correct and still needed?* | *what should exist that does not?* |
| Failure it causes alone | ossification — a perfectly consistent system that never moves | accretion — growth nobody can trust or maintain |
| Substrate it owns | `expiry`, `supersedes` | `fitness`, new classes |

The design's own statement of the coupling is exact and worth repeating because nothing implements
it (§5.3 of `2026-11-16-self-healing-and-self-evolution-architecture.md`):

> Two branches, one object, disjoint verbs: **Branch I may set `expiry` and `supersedes`; Branch E
> may set `fitness` and add a class.** Neither may edit the other's fields. This is the entire
> coupling, and it is what makes "scale infinitely" a property rather than a hope: adding a class is
> Branch E's move and it *immediately* creates Branch I's census row, redundancy check and expiry
> condition. The new capability is born with its own immune surveillance.

That is the tandem: **one object, two writers, disjoint fields.** Eros creates; the act of creation
installs Agape's surveillance on the new thing. Agape ages and retires; the retirement frees the
surface Eros needs to move into. Neither can starve the other because each one's output is the
other's input.

## 3. Findings

### F1 — The coupling object does not exist. *(confirmed)*

`Record Manifest`, `Differentia`, `Assay` and `Graft` appear **only** in the design record. A grep
across `holon/` returns zero hits for all four; the only `manifest` hits are `portability.py` and
`isolation.py`, which are unrelated. `expiry` in `service.py` is **lease** expiry (lines 1326, 2756),
not manifest expiry.

So the mechanism the design calls "the entire coupling" is documentation. There is no shared object
on which Branch I holds two fields and Branch E holds two others.

### F2 — The drives are asymmetric by an order of magnitude. *(confirmed)*

Measured at this revision:

| | Branch I (Agape) | Branch E (Eros) |
|---|---|---|
| Heartbeat loops | **9** of 11 (`incidents`, `failure incidents`, `build regression`, `guards`, `invariants`, `probation reviews`, `department retros`, `doctor`, `backup`) | **1** (`playbook refinements`), and it varies *existing* playbooks |
| Static gates | **20** lint packs, **110** doctor checks | none |
| Metrics | 0 of 12 named for either drive | 0 of 12 |
| Config surface | `[healing]` — 9 keys, all active | `novelty_slots=2`, `grading.novelty_min_verified=3` |
| Deletion authority | logs (`episodes`, `recall_log`, `context_log`, `usage_log`) | — |
| Variation ledger | — | none |
| Fitness function | — | none |
| Promotion path | — | rungs exist (skills, playbooks, bylaws TOML, genome kinds); **no ladder between them** |

The 12 metrics (`first_pass_rate`, `verify_pass_rate`, `rework_rate`, `gate_latency_h`,
`rejection_rate`, `cycle_time_h_by_stage`, `backlog`, `research_reuse`,
`cost_per_verified_result`, `rubric_agreement`, plus `dept` and `budget` as keys) all measure the
throughput, quality or cost of **existing** work. Not one measures what either drive did.

Branch E is therefore not "the plasticity branch". It is **variation within the existing**: novelty
slots in a brief, a grading term, and refinement of protocols that already exist. Nothing in the
kernel creates new surface autonomously — there is no path that adds a class, a capability or a
mechanism.

### F3 — Zero coupling edges. *(confirmed)*

Neither drive reads the other's output:

- `holon/integrity/` never calls `memory.add_item` or `add_episode`. An integrity finding becomes an
  incident; the incident closes when the symptom is gone. Nothing structural is learned.
- `gc` deletes by retention window only. It never consults what is still used, still novel, or still
  load-bearing.
- The only writes into memory from the kernel are `service.py:908` (a Chair question/decision) and
  `:1630` (an artifact pin). Lessons come from run consolidation, not from integrity.
- Nothing in Branch E declares what Branch I should watch. There is no "a new capability was added,
  add its census row and expiry condition" edge anywhere.

**Agape and Eros do not currently touch.** They share a database and a budget and nothing else.

### F4 — The immune system has no authority over the substrate where views live. *(confirmed, live)*

Branch I prunes logs and does not touch items:

| Live measurement (`memory.db`, 2026-11-18) | |
|---|---|
| live items | **2,374** |
| never recalled (`uses=0`) | **1,795 (76%)** |
| retired or superseded | **43 (1.8%)** |
| items with `review_by` set | **0** |
| `links` rows | 43 — **all `supersedes`**; zero `derived_from` |

The Chair's immune metaphor requires **the purging of outdated views**. Outdated views live in
`items`, and nothing ages an item: `gc` has no window for the table, `retire` is a Chair command, and
the M-7 review machinery I built is switched off because `[memory] review_days` defaults to `0`.

So the immune system cleans the lymph and never touches the tissue. 76% of organizational memory has
never been recalled and will never be retired by anything.

The single-relation `links` graph is the same finding in another shape: with only `supersedes`, there
is no record of **internalization** — nothing says "this later item was derived from that one", which
is precisely the edge a tandem would produce.

### F5 — No balance vocabulary, and no arbiter. *(confirmed)*

A grep for `tension|duty cycle|set.?point|agape|eros|appetite` across `holon/` returns **zero**
kernel hits (the only `Agape`/`Eros` mentions in the repo are brand archetypes in a ventures design
record — a different subject, and stack B's vocabulary, not this kernel's).

There is no reading of how much repair versus how much exploration happened, no ratio, no set point,
no arbiter that shifts the split. With the cap removed (F5's premise), **there is no regulator at
all**. Both drives draw on one uncapped `[budget]`.

### F6 — The promotion ladder has rungs and no ladder. *(confirmed)*

The stores exist at every rung the design names: `holon/skills/` (skills library), `capabilities/
playbooks.py` (protocol + rubric as a versioned department skill), `holon/bylaws/*.toml` (law),
`genome/kinds/` (blueprints). There is no function that moves an artifact up a rung on evidence, and
no `promote` in `playbooks.py` or `skills.py`. `bylaws/units.py` has no `add_capability`/`declare`.

Without the ladder, Eros cannot retain anything permanently, which means its output is always
provisional — and provisional output is exactly what Agape should be suspicious of. The two drives
are not in tension; they are **not in contact**.

### F7 — No internalization, in either direction. *(confirmed)*

- **Agape → Eros:** an integrity finding of a *class* produces an incident and no permanent
  improvement. When I found this session that `[healing] incident_dept` named a nonexistent
  department, the fix was a lint pack (`config.name`) — added by hand, by me, after a human-shaped
  investigation. Nothing in the system would have produced that rule.
- **Eros → Agape:** a new class is born with no expiry, no fitness requirement and no census row.
  Nothing ages it, nothing measures it, nothing retires it.

Internalization is the Chair's word for the loop closing. It is open at both ends.

### F8 — The precondition is still unmet. *(confirmed)*

G0 (split `retro` into `retro` for failure analysis and `repair` for remediation) is not built. The
design is explicit that this is a precondition and not an option: *"every Branch E loop reads a
queue it does not own and every Branch I loop writes to a stage it cannot drain."* Until it lands,
any Branch E mechanism built on top would read Branch I's queue.

## 4. What optimal tension requires mechanically

No cap. Four mechanisms, in dependency order.

**4.1 An arbiter, not a ceiling.** One reading per tick, computed from what the drives actually did:

- **repair load** — open incidents, guard failures, invariant breaches, rework rate, backlog age
- **integrity debt** — items past `review_by`, unverified results, capabilities with no fitness
  evidence, classes with no expiry
- **exploration rate** — experiments opened, variations tried, promotions survived at 1 and 3 months
- **exploration debt** — stated shortfalls with no experiment against them, repeated manual workarounds

The arbiter's rule is a ratio, not a limit: **shift the shared budget toward repair in proportion to
integrity debt, and toward exploration in proportion to exploration debt.** Both floors stay
non-zero — a reserved repair allowance (the bundle's `other_allowance` already does this for
memory) and a reserved novelty allowance (`novelty_slots` already does this). Tension is the
simultaneous presence of both floors; the arbiter moves the discretionary middle.

**4.2 The Record Manifest — one object, two writers, disjoint fields.** One row per artifact
**class**, not per file: `class`, `carrier`, `owner`, `consumer`, `expiry`, `supersedes`, `fitness`,
`surface`. Branch I writes `expiry` and `supersedes`. Branch E writes `fitness` and may add a class.
Neither writes the other's fields. Adding a class creates the census row, the redundancy check and
the expiry condition **in the same transaction** — the new capability is born surveilled.

**4.3 Internalization, both directions.**

- *Agape → Eros:* an integrity finding that names a **class** of defect must produce a permanent
  artifact — a lint rule, a doctor check, a brief line, or a lesson in memory — in the same commit
  that closes the incident. A finding that recurs twice with no such artifact is itself a finding
  (the system failed to learn).
- *Eros → Agape:* every new class declares `expiry` and `fitness` at birth. A class without both is
  refused by lint, exactly as a config key without a BYLAWS row is refused today.

**4.4 The variation ledger and the assay.** The Differentia records what was tried, on which
dimension, at what cost; the Assay records fitness before and after, with `min_samples` — the same
rule metrics already use. Nothing is retained without an assay; nothing is promoted past a skill
without N independent successes; every graft is reversible. These three gates are what separate
evolution from accretion, and none exists.

**G0 remains first.** The arbiter can be built without it; the manifest and the Branch E effectors
cannot.

## 5. Ranked remediation

| # | Item | Depends on | Size | Signal it worked |
|---|---|---|---|---|
| 1 | **G0** `retro`/`repair` stage split | — | M | a script failure creates `repair`; a metric breach creates `retro` |
| 2 | **Balance reading** — the four measures above, one function, reported per tick, no gate | — | S | `holon status` prints repair load vs exploration debt and the split it implies |
| 3 | **Record Manifest** + disjoint-verb lint | 1 | M | adding a class without `expiry`/`fitness` fails lint; Branch I cannot write `fitness` |
| 4 | **Agape → Eros edge** — a class-finding must leave a permanent artifact | 2 | S | a recurring finding with no artifact raises its own incident |
| 5 | **Branch E intake + Assay + Differentia** | 1, 3 | L | nothing retained without an assay; nothing promoted without N successes |
| 6 | **Promotion ladder** skill → playbook → bylaw → law | 5 | M | a graft is reversible and recorded |
| 7 | **Memory expiry** — a retention condition for items, not only logs | 3 | S | `review_by` populated; 76% never-recalled stops growing |

Item 2 is deliberately first among the new mechanisms and deliberately **not a gate**. A balance
reading that gates anything before it has been observed for a period is the volatile-half mistake: it
goes red for reasons that have nothing to do with drift, and the reader learns to skim it. Print it,
watch it for a period, then decide what it should gate.


# SECTION E-ASK

# FILE: research/audits/context-pack-2026-11-19-rulings/E-ASK.md (lines 1,35)

# E-ASK — the rulings this round is asked to advise on

Sixteen rulings, R1–R16 (R10–R12 are one row with three decisions).

Every row below waits on the operator (the Chair). None is agent work: the plan's own discipline says
a Chair-gated row is not a row an agent may implement to make a gate go green. The facts here are the
repo's; what this round is asked for is a **recommendation with its reasoning** for each — including
"the pack does not settle this" where that is the honest answer.

The facts in each row are re-measured at HEAD unless a row says otherwise.

| id | question, stated as the subject's own facts | what it unblocks | what leaving it costs (measured) |
|---|---|---|---|
| **R1 · D1** | Where does the Agape→Eros edge land? The design's findings F1–F8 (# SECTION D-ANALYSIS) establish the coupling object does not exist and there are zero coupling edges; `repair` is the stage a recurring *integrity* finding opens today (Agape), and `variation` is the stage a *candidate improvement* enters (Eros). One mechanism currently sits on one side and its name is drawn from the other. | W2.1, W2.2 — the edge's routing | the mechanism keeps its name while its verb disagrees; the self-healing drive cannot hand work to the self-evolving one at all |
| **R2 · D2** | What is the arbiter's rule? `holon/integrity/balance.py` computes four readings (measured: 581 lines) and gates nothing; its only caller prints. The plasticity cap is withdrawn and unreplaced. The two drives share six ceilings in `service.py` (`[budget] max_running_per_dept` = 0, `max_runs_per_dept_per_day` = 0, `max_body_firings_per_day` = 4, `[lanes]` defaults). | W2.2, W2.3 — Branch E's arming | the trade stays implicit in a config off-switch and shared budget contention |
| **R3 · B7** | Ratify AD-007 superseding AD-006? AD-006 (four axes + three-process thesis) carries no binding/falsifier while AD-001..AD-005 do; `holon lint --strict` exits 1 on `ad.bound` for it and it is the **one error** in the gate (LIVE, pristine archive). Every repair path is closed: `genome rec amend` is refused (`records.mode is immutable`), `rec supersede --by AD-007` is refused because AD-007 does not exist, `genome ad` mints with `Status: Active` — so minting is ratification. | the gate reaching zero | every future "the gate is green" claim is false while a true finding stands |
| **R4 · D6** | What does `--strict` mean? AGENTS.md says "zero errors and zero warnings"; the measured pristine archive is **1 error / 105 warnings**, and 93 of the 105 are warnings about content AGENTS.md itself assigns to the operator's overlay (dated records, the operator's own tooling paths, asks left open). The universal repo is forbidden to rewrite that history ("never edited past its status line"). | W5.6, and whether CI enforcement means anything | the gate's meaning stays ambiguous: a contributor cannot tell a blocking finding from a backlog one |
| **R5 · D3** | Do `record.*` findings fail `--strict` on an overlay? 58 of the 64 `record.status` warnings are records with no frontmatter at all, most predating the tool that declares the vocabulary; six more carry an off-vocabulary status. | the manifest's bite on the operator's own tree | a false red on the operator's content, which is the gate nobody reads |
| **R6 · D4** | Do census and redundancy belong on the heartbeat? Census is a 1.33 s walk (PRIOR, recorded in the plan) and is deliberately off; redundancy has no scheduled reader at all. | periodic detection of orphaned and unconsumed classes | orphaned classes are only found when someone remembers to look |
| **R7 · D5 / R3** | Must a migration require an explicit step rather than riding on DB open? On 2026-11-18 a peer committed migration `0032` before the vocabulary it needed; the live instance refused every kernel call for hours because the CHECK accepted a word `vocab.py` did not know. Any writable kernel over a live home can still upgrade production. | the outage class, permanently | the outage repeats with the next uncoordinated commit |
| **R8 · B8** | Does the kernel's `--supervisor` keep a shell? It does today: `shell=True` in the supervisor conformance. The dashboard-side fix closed the trap the same class had on the other side. | a remote-command path the Chair owns | a supervisor command path that can run an arbitrary shell |
| **R9 · B9** | Is `holon.toml` governance the instance's or the kernel's? Both sides keep reading the same file; ownership has never been stated. | the config contract | every config question re-litigates the same boundary |
| **R10–R12 · H27** | What is `holon onboard`'s genesis? One kernel command whose every step derives from live state is specified and waiting; the three named decisions are its genesis. | cold start being one command | a fresh organization is assembled by hand every time |
| **R13 · H11 residue** | Bind an employee to jcode. The kernel half is fixed and guarded (the run-token claim was re-proved false; `test_the_run_token_reaches_a_stdio_mcp_server` and `test_an_unknown_run_token_is_refused_rather_than_falling_back` carry it); what remains is that no employee is bound to the seam. | the jcode seam being exercised by work | the seam's conformance is measured once and never again |
| **R14 · H22** | The browser charter contradicts its own manifest. `$HOLON_HOME/bylaws/units/browser.toml` is instance law (`category = "surface"`, `tier = "core"`); the register says the ruling was deliberately not made by a maintainer. | the charter matching the manifest it declares | a unit whose charter and manifest disagree |
| **R15** | What happens to the 93 overlay-content warnings? Move the dated records to the overlay wholesale, keep them as warnings on the universal repo, or amend the scrub's scope to exclude `docs/design/` from the strict gate. | the warning count meaning something | 93 warnings nobody can clear are 93 warnings nobody reads |
| **R16 · A3** | Does the dream engine run? `holon dream` proposes rows nobody has read (its report has no reader; the six-tab surface is deferred by design); the engine defaults `enabled = false`, `auto_commit = false`. | the engine either being used or being closed | a pass that runs and is never read is the unattended write the module exists to avoid |

## How to answer

For each row: a **recommendation** (one of the pack's named options, or a named alternative), the
**reasoning** (which facts carry it), the **reasoning gap** (what the pack does not settle, and what
measurement would), and how **confident** the pack lets you be. A row whose answer is "not in
evidence — here is the measurement that would settle it" is a complete answer and better than a
confident guess.

# SECTION F-ANALYSIS

# FILE: docs/design/2026-11-19-outline-plan-remaining-gaps.md (lines 761,872)

## 14. The order, corrected — after the second review round

**Status:** `proposed` · **Date:** 2026-11-19 (evening) · **Supersedes:** §13's ordering, not §13's rows.

§13 sorted the work by how much agency anyone but the Chair has over it. That was the wrong first
question. This section re-sorts by **what makes later work cheaper**, which is the question the second
review round was asked and answered.

### 14.1 What changed since §13 was written

| change | evidence |
|---|---|
| A1, A2 and A4 are executed | `ddd8f22` (eight phantom rows closed), `dd02896` (NoDeadVocabulary reads `adapters/` and `install.py`), `6d144e5` (a done row's guard must still exist) |
| **fragmentation is refuted** | `037e027`: 21 modules, 13 module-scope edges, **zero non-trivial SCCs** — the execution layer is a sparse acyclic hub around `service` (fan-out 5), and the co-change pairs are distinct concerns. The fragmentation the first review reported was in the prose, not the tree |
| the register is reconciled | 22 done, **5 open** (H11, H19, H20, H22, H27), 3 blocked (H2, H3, H6) |
| a second review answered the sequencing question | `research/audits/context-pack-2026-11-19-infrastructure-upgrade/` — 42,531-byte pack, Hydrogen at xhigh, 21,964-char reply |

### 14.2 The measured position, corrected

§13 said the gate was "1 error / 223 warnings" and D6 offered "clear the 223" as an option. Measured on
a **pristine `git archive HEAD`**, the gate is:

> **1 error, 105 warnings.**

And the 105 are not distributed the way §13 implied:

| family | count | whose content |
|---|---|---|
| `record.status` — 58 records with no frontmatter, 6 with an off-vocabulary status | 64 | the operator's own dated records, most predating `project-genome` |
| `scrub.home` | 11 | the operator's own tooling paths |
| `genome.W014` / `genome.W006` | 11 | asks left open 12 days; plan topics that rhyme |
| `record.topic` | 7 | dated records that answer the same question |
| **outside `docs/design/`** | **12** | `genome.W006` ×5 and `genome.W014` ×5, plus two plan-topic pairs |

So **93 of the 105 warnings are about content `AGENTS.md` already assigns to the operator's overlay**,
and the universal repo cannot clear them without rewriting the operator's history — which the overlay
section forbids ("never edited past its status line"). That reframes D6: it is not "clear 223", it is
**"decide what a warning about overlay content means on the universal repo."**

### 14.3 The corrected order, and why

The reviewer ranked six items; §13 had ranked the opposite. The reviewer's argument was arithmetic and
it checks out: **14,366 of 26,070 authored lines (55.1%) sit in `holon/execution/`**, behind two
runtime seams with no cross-seam test.

| # | row | why here | what it unblocks |
|---|---|---|---|
| **R1** | **make the cross-seam tests real** — isolation runner, broker, remaining adapters | the largest authored surface sits behind two seams nothing exercises; `# SECTION F-ANALYSIS` F4 of the round names them | R3, R5, and any claim that the kernel works |
| **R2** | **clear the gate**: B7 (AD-007) + B6 (`--strict` contract) together | the one error blocks every future "the gate is green" claim; deciding the general rule with AD-006 in front of you beats deciding it in the abstract | CI enforcement being truthful |
| **R3** | **DB/supervisor safety**: B5 (explicit migrations) + B8 (`shell=True`) + B9 (`holon.toml` ownership) | a startup schema-outage class and a command-execution trap, both of which R5 would walk into | R5 being safe to build |
| **R4** | **instrument the `[UNCONFIRMED]` baselines** — queue depth at the five chokepoints, per-unit outcomes, which of the ten laws has a running mechanism | every ranking after this one is guesswork without denominators | B1, B2, B4, and R1's own cost estimate |
| **R5** | **chair-gated capabilities** — `holon onboard` (B10–B12), census (B4) | specified and waiting; not first because it builds on unproven seams | the two genuinely-open kernel rows |
| **R6** | **the residue** — H11's operator half, H22's charter, the 93 overlay warnings | none is agent work, and none is blocking anything above | nothing; it is the tail |

**The two orderings differ in one specific way that matters:** §13 put "reconcile the register" first
on the grounds that phantom rows distort estimates. They did not — eight rows were built while the
register said open, and the census shows the fragmentation finding they fed was itself wrong. The
register's staleness cost bookkeeping; the unproven seams cost the ability to know whether the kernel
works. The second cost is larger.

### 14.4 What the census refuted, and what survives

`037e027` measured the execution layer with the instrument the first review asked for. The result:
**21 modules, 13 module-scope edges, zero non-trivial strongly-connected components.** The tree is a
DAG. Fragmentation, as a property of the code, is not present.

That does not clear the first review's finding — it relocates it. The review said "11 files against 13
names" and built a fragmentation case on the gap; the real count is 21, and the gap was in the prose.
**The defect was the map, and the map is now fixed** (`AGENTS.md` lists the eight added modules).

What survives from that review: its rank-1 finding (no cross-seam test) and its "what is structurally
invisible" section, both of which R1 and R4 now carry.

### 14.5 The rows, with acceptance and falsifiers

| id | work | acceptance | falsifier |
|---|---|---|---|
| **R1** | a test crosses `isolation.py` → the real runner, and the kernel → the real broker; the adapter conformance suite runs for a second adapter | a test whose far side is the real process, not a fixture that imitates it | the runner and broker tests pass with the far side stubbed out and nobody notices |
| **R2** | AD-007 ratified, AD-006 archived with a tombstone, D6 answered for overlay content | `holon lint --strict` exits 0 on a pristine archive | a contributor keeps `--strict` non-blocking and the clean gate changes nothing |
| **R3** | migrations require an explicit step; `--supervisor` drops `shell=True`; `holon.toml` ownership stated | no SQLite connect path can migrate; no supervisor path can shell | a cold start breaks in a way the suite does not cover |
| **R4** | read-only instrumentation at the five chokepoints; a per-unit invocation/outcome count; a law→mechanism map for all ten laws | a number exists where the round found `[UNCONFIRMED]` | every queue sits at depth 0–1 and the instrumentation was unnecessary |
| **R5** | `holon onboard` as specified in H27; census on the heartbeat if B4 says so | one command whose every step derives from live state | it touches no R1 seam and no R3 path, and is therefore not exercising what it claims |
| **R6** | record the tail with its owner; do not implement it | each row names the stack or the instance it belongs to | — |

### 14.6 The Chair's decisions, restated against the new measurement

| id | question | what the new evidence changes |
|---|---|---|
| **D1** | where the Agape→Eros edge lands | unchanged; R4 gives it denominators for the first time |
| **D2** | the arbiter's rule | unchanged; `balance.py` still gates nothing and its only caller prints |
| **D3** | do `record.*` findings fail `--strict` on an overlay | **sharpened**: 58 of the 64 `record.status` warnings are records with no frontmatter, most predating the tool. The question is whether the universal repo is the right place to hold the operator's history at all |
| **D4** | census and redundancy on the heartbeat | unchanged |
| **D5** | explicit migration step | **unchanged, and now R3** — it is the same decision, and R3 cannot start without it |
| **D6** | the `--strict` contract | **re-priced**: 105 warnings, not 223, and 93 of them are overlay content the repo is forbidden to rewrite |
| **B7** | AD-007 superseding AD-006 | unchanged; still the one error |
| **B8/B9** | supervisor shell; `holon.toml` ownership | now R3 |
| **B10–B12** | `holon onboard` | now R5, and conditional on R1–R3 |

### 14.7 What this plan does not do

- It does not implement D1, D2, D5 or D6. The rule from §13 holds.
- It does not re-open the Chair's four standing decisions (`docs/STATUS.md` §3).
- It does not edit the 58 records that lack frontmatter. That is the operator's history, and the
  overlay section forbids editing past a record's status line.
- It does not treat the first review's fragmentation finding as live. The census refuted it as a
  property of the code and relocated it to the prose, where it has been fixed.

### 14.8 Progress

Nothing in §14 is executed yet. Each row, when executed, is appended here with its commit, its
guard's test name, and the `lint --strict` line.


# SECTION G-LENSES

# FILE: research/audits/context-pack-2026-11-19-rulings/G-LENSES.md (lines 1,45)

# G-LENSES — instruments, each required to force one move per ruling

Naming a lens earns nothing. Each must force a move, and each move is a recommendation with its
reasoning and its gap.

**L1 — reversibility.** For each ruling, rank the options by cost-of-being-wrong × difficulty-of-
undo. An architect who cannot undo a decision prices it differently; say which rulings are one-way
doors. R7 (explicit migrations) and R8 (`shell=True`) change what a *failure* looks like; R1 (the
edge's location) changes a name; R4 (`--strict`) changes what every future green means.

**L2 — the smaller claim.** For each ruling, name the smallest claim the option must defend. If the
recommendation is not the option whose claim is smallest, say what buys the larger one. A ruling that
buys a bigger claim for the same evidence is where an architecture spends its credibility.

**L3 — the invariant it must keep.** Which of the ten laws does each option preserve, and which does
it trade away? R4 and R15 trade the law's promise for the tree's readability, or the reverse; R7
trades convenience (DB open migrates) for safety. An option that breaks a law must name the
stronger law it serves, or say it breaks one.

**L4 — what the pack cannot see.** For each ruling, name the measurement (E6) that would change the
answer, and say how badly it would change it. A recommendation whose basis is an `[UNCONFIRMED]`
row is a preference dressed as an analysis; label it as such.

**L5 — the reviewer's own bias.** Where this round's recommendation could be an artifact of what
the pack emphasized (the plan's own ranking, the census's recency, the two-drives design's framing),
say so and price the alternative. The plan re-sorted its order once already (§14 supersedes §13's
ordering); assume the second sort is also wrong somewhere.

**L6 — the integration test.** The operator's words: recommendations must *integrate and transcend*
the four defect classes — bottlenecks, redundancies, fragmentations, integration gaps. For each
recommendation, say which class it reduces and which it adds: a ruling that removes a bottleneck by
adding a seam is a trade, not a win. R1's cross-seam tests add a test surface to remove an
integration gap; say whether that trade is net-positive and why.

## The two the pack-only answers must rest on

The Hydrogen venue can search the web. Two questions are **pack-only** — settle them from the
artefacts or say `not in evidence`:

1. **Every row of E-ASK's facts** — the figures, what each mechanism does today, what each unblocks.
2. **Which laws a ruling preserves or trades** (L3), from `# SECTION C-LAW`.

The remaining questions (the recommendation itself, what outside practice says about self-healing /
self-evolving loop coupling, gate semantics, config ownership) are open to the web with a URL and a
read date, and are advisory — the pack is the evidence of record.
