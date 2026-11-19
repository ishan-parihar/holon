# CONTEXT PACK — context-pack-2026-11-19-agentic-experience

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

# FILE: research/audits/context-pack-2026-11-19-agentic-experience/A-STATE.md (lines 1,43)

# A-STATE — what the Holon kernel is, and its unit tree

Holon is an agentic-organisation runtime: a kernel that runs departments of agents as a
work graph, with a Chair (the operator) above them. This pack audits the KERNEL
architecture, not one department.

**The loop.** Work flows research → shape → plan → approve → execute → verify → retro.
`holon/core/vocab.py` owns every enumeration; `holon/core/contract.py` owns the result
shape per stage and generates the validators and schemas. `holon/execution/work.py` is
the ONLY writer of tasks, task_needs, outputs and runs.

**The kernel's parts** (from the repository's own map):
- `holon/core/{vocab,contract,db,ids,paths}.py` — vocabulary, contract, SQLite with
  checksum migrations and a hash-chained audit trail, ids, instance paths.
- `holon/execution/{work,org,bylaws,autonomy,service,security,briefs,drivers,grading,
  schedules,staleness,cron,isolation}.py` — the work graph, departments and authority,
  bylaws, autonomy policy, the service kernel, the Chair and employee keys, the harness
  contract and scheduling, the trust boundary (agents run as a separate UID through a
  broker).
- `holon/capabilities/{memory,context,skills,playbooks,decisions}.py` — memory (only
  writer of memory.db), context bundles, the skills library, versioned department skills,
  the decision-model client.
- `holon/integrity/{lint,doctor,conformance,backup}.py` — the rubric, live-state checks,
  adapter conformance, backup and restore.
- `holon/mcp.py` — the organisation as MCP tools.

**Two stacks, never one.** Stack A is this kernel and its overlay. Stack B is the
operator's production venture runtime (Paperclip, ZeroClaw, the Hermes organism, the
VPS). They share vocabulary and nothing else.

**Measured scale** (this repository, 2026-11-19):
- 32 units and 64 services in the bylaws (`holon bylaws sync` → "32 units, 64 services").
- 20 open register items in `TODO.md` (genome wake: "REGISTER 20 open").
- 15 loops registered in `holon/execution/schedules.py::triggers()`
  (measured 2026-11-19, by the round-2-aos reviewer; re-derive with
  `python3 -c "from holon.execution import schedules; print(len(schedules.triggers()))"`).
- The kernel's own test suite is run by CI on Python 3.11 and 3.13.

**OFF-PACK, deliberately** (rule 10 — the pack is posted to a third-party model):
- `docs/STATUS.md` — the operator's own deployment notes and standing decisions.
- `adapters/deepseek-harness/home/.env` — credentials.
- `organism/` and the venture runtime — stack B, a different system.
- `docs/design/` records that carry operator context; only scrubbed records are packed.

# SECTION B-ASK

# FILE: research/audits/context-pack-2026-11-19-agentic-experience/B-ASK.md (lines 1,24)

# B-ASK — the question this round asks

**Is this architecture built for an optimal agentic experience — or is it a correct
collection of parts whose integration cost grows with every part added?**

The operator's framing, in their words: find the *bottlenecks, redundancies,
fragmentations and integration gaps* that an upgrade should remove.

The kernel has 32 units, 64 services, 15 scheduled loops, and a five-laws constitution
enforced by `holon lint`. Every one of those is defensible alone. The question is whether
they compose, or whether each new mechanism adds a seam that a later mechanism must
reconcile.

Specifically open:

1. **Fragmentation.** `holon/execution/` holds eleven modules; `holon/capabilities/`
   holds five; `holon/integrity/` four. Which of those boundaries is a real seam and
   which is a directory that grew?
2. **Redundancy.** Laws 1–11 are enforced by `holon lint`, `holon doctor` and the tests.
   Where do two mechanisms enforce the same property, so a change must be made twice?
3. **Integration gaps.** The kernel's own docs say a law binds to a mechanism "in the
   INTENT and BYLAWS tables". Which laws have a mechanism that exists but is never run?
4. **Bottlenecks.** One Chair key, one agent UID, one broker. What serialises that should
   not?

# SECTION C-LAW

# FILE: research/audits/context-pack-2026-11-19-agentic-experience/C-LAW.md (lines 1,37)

# C-LAW — the kernel's eleven laws, verbatim from AGENTS.md

A proposal must survive these. They are enforced by `holon lint`, `holon doctor` and the
tests.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one
   exception is `Work.replan`, which reopens a terminal work (`failed` → `open`): `_set`
   refuses every transition out of `done`/`failed`/`cancelled` and a Chair replan is
   exactly that transition, so it writes the row and its event directly. That is
   deliberate and load-bearing.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail
   lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one.** This repository is A; the operator's production venture
    runtime is B. A finding about one is never evidence about the other.
11. **Instance specifics stay out of the universal repo.** Hosts, paths, chat ids and
    keys live in `$HOLON_HOME`.

## The operating rules that are not laws but are enforced

- **A launcher that points at a checkout runs the working tree.** On an install whose
  `bin/holon` symlinks into a checkout, the heartbeat imports whatever is on disk, so an
  uncommitted edit is live in production on the next tick. `holon doctor` reports this as
  `code.dirty`, an error, so the loop opens an incident.
- **The heartbeat runs `holon doctor`** every `[healing] doctor_every_min`; a failing
  check opens an incident and reaches the Chair.
- **Audit a seam by tracing, not by reading claims.** A design record's statement about
  code is a hypothesis: open the cited line and check its control flow.
- **An interface package is done only when one test crosses the seam with the other
  side's real artifact.** Unit tests that stub the seam mark phases "landed" that have
  never run.

# SECTION D-EVIDENCE

# FILE: research/audits/context-pack-2026-11-19-agentic-experience/D-EVIDENCE.md (lines 1,29)

# D-EVIDENCE — measured, with population, basis and owner

All measured 2026-11-19 in this repository unless a row says otherwise.

| # | figure | population | basis | class | owner |
|---|---|---|---|---|---|
| E1 | 32 units, 64 services | the bylaws | `holon bylaws sync` output | [LIVE] | `holon/bylaws/units/*.toml` |
| E2 | 20 open register items | `TODO.md` | genome register | [LIVE] | `genome wake` |
| E3 | 11 modules in `holon/execution/` | the directory | `ls holon/execution/*.py` minus `__init__` | [LIVE] | the tree |
| E4 | 5 modules in `holon/capabilities/`, 4 in `holon/integrity/` | the directories | same | [LIVE] | the tree |
| E5 | 11 laws | `AGENTS.md` §Laws | count of the numbered list | [LIVE] | `AGENTS.md` |
| E6 | 82 ok / 0 warn / 0 fail | kernel smokes for one department | `holon smoke --dept career-pipeline` | [LIVE] | measured twice, round 8 |
| E7 | 30 / 30 | `holon.toml` checks for that department | run as the agent user | [LIVE] | round 8 |
| E8 | 40 | guard tests in the instance's `tests/` | `pytest tests/test_outbound_gate.py tests/test_kb_write_lock.py tests/test_application_log.py tests/test_bos_shim.py tests/test_resume_figure_truth.py tests/test_shipped_loc_matches_engine.py` | [LIVE] | round 8 |
| E9 | 1,103 ledger rows; 704 failed, 99 submitted-but-unconfirmed | `applications.jsonl` | `status` field | [LIVE] | one department, not the kernel |
| E10 | 3 probes warned for two rounds | unit health probes | `holon smoke` history | [CERT] | design record, round 4 |

## What this evidence does NOT cover

- **No measurement of cross-module coupling.** Nobody has counted how many modules import
  how many others. E3/E4 are directory counts, not dependency counts.
- **No measurement of law-to-mechanism coverage.** Law 7 says every org term binds to a
  mechanism; whether all eleven laws have a *running* mechanism has never been counted.
- **No measurement of loop redundancy.** 15 loops are registered; whether any two do the
  same work is unmeasured.
- **The department figures (E6–E9) are one department**, not the kernel. They are here
  because they are the only end-to-end run anyone has measured.
- **Generated residue is excluded** from every count: no session transcripts, no caches,
  no build output, no generated reports.

# SECTION E-ANALYSIS

# FILE: research/audits/context-pack-2026-11-19-agentic-experience/E-ANALYSIS.md (lines 1,54)

# E-ANALYSIS — the seams, and what is known about each

## The five seams a change must cross

1. **Vocabulary seam.** `holon/core/vocab.py` defines every enumeration; `contract.py`
   owns result shapes; `schemas/` and the validators are GENERATED from the contract.
   Law 5 says copies fail lint. This is the strongest seam in the system: the generated
   artefact cannot disagree with its source.
2. **Write seam.** `holon/execution/work.py` is the only writer of tasks, task_needs,
   outputs and runs (law 4). The documented exception is `Work.replan`, which writes the
   row and its event by hand because `_set` refuses a terminal transition.
3. **Trust seam.** `holon/execution/isolation.py` — the runner puts agent processes
   behind a separate UID, and the broker is the organisation as those agents see it. Law
   10 says a finding about stack A is never evidence about stack B.
4. **Database seam.** Law 3: one writer per database, others open read-only. Memory has
   exactly one writer (`capabilities/memory.py`).
5. **Harness seam.** Law 2: no harness named under `holon/`; everything harness-specific
   lives in `adapters/`. `holon adapter test <name>` scores an adapter.

## Where the seams are known to be thin

- **The database seam is asserted, not measured.** Law 3 is a rule about writers; whether
  every capability actually opens its neighbours read-only has not been enumerated. One
  capability (career-pipeline's KB) was found this month to have five writers to one
  markdown store, protected only by a `flock` in systemd units — fixed by moving the lock
  into the write primitive. The same shape could exist elsewhere.
- **Law 7's binding is one-directional.** Every org term must bind to a mechanism, but
  nothing runs the reverse check: a mechanism with no term. `holon lint` checks
  `bind.config` and `ref.guard`; whether it checks both directions is unverified.
- **The generated artefacts are the model to copy.** `schemas/` cannot drift from
  `contract.py` because it is generated. Nothing else in the tree has that property:
  `docs/BYLAWS.md` §6 documents config keys by hand and `holon lint` fails a new key that
  is not documented, but the doc itself is prose.
- **The kernel's own health is one process.** The heartbeat runs `holon doctor` every
  `doctor_every_min` and a failing check opens an incident. That is a single loop; the
  fifteen registered loops in `schedules.py` are work, not self-checks.

## What is genuinely strong

- **Generation over duplication.** Where the kernel can generate an artefact from a
  source, it does, and lint fails the copy.
- **The law-to-lint binding is real.** Each law names the check that enforces it, and
  `holon lint --strict` is required to be at zero errors AND zero warnings before commit.
- **The two-stack rule (law 10)** is the reason this audit can be about the kernel at all:
  a gap in A is A's to close and never waits on B.

## What the pack cannot tell you

- Whether 32 units is the right number or twice the right number. No baseline exists.
- Whether the eleven modules of `execution/` are one module split eleven ways or eleven
  modules that should be four. Nobody has drawn the dependency graph.
- Which of the 15 loops overlap. `triggers()` registers them; nothing reports overlap.
- Whether the Chair key (one per instance) is a bottleneck or a deliberate single root of
  authority. The design says the latter; no measurement tests it.

# SECTION F-LENSES

# FILE: research/audits/context-pack-2026-11-19-agentic-experience/F-LENSES.md (lines 1,27)

# F-LENSES — instruments, each required to name one finding

Naming a lens earns nothing. Each must force a move.

**L1 — The generated-versus-hand test.** Find every artefact the kernel could generate
from a source but does not. For each, name the drift it has already allowed or would
allow. The schemas are generated and cannot drift; what else is in that class?

**L2 — The reverse-binding test.** Law 7 binds every term to a mechanism. Run it
backwards: name a mechanism with no term, or a check that runs and governs nothing.

**L3 — The one-writer audit.** For each database and each shared directory, count the
writers. A store with two writers and no lock is a lost update waiting for a timer.

**L4 — The seam-crossing test.** The kernel's own rule: an interface is done only when one
test crosses the seam with the other side's real artifact. Name an interface whose tests
stub the far side, and say what would break that the tests would not catch.

**L5 — The serialisation test.** One Chair key, one agent UID, one broker, one heartbeat.
For each, say what work queues behind it and whether the queue is load or design.

**L6 — The deletion test.** For each of the eleven laws, name what would break if it were
deleted. A law whose deletion breaks nothing is prose.

**L7 — The growth test.** The tree grew from one kernel module to 32 units. Name the
mechanism that would tell you a unit should be merged, split or deleted — or state that
none exists.
