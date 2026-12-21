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
| `holon/execution/{automations,failure,manifest,portability,variation,ventures,config,policy}.py` | the adopted-registry over every automation; why a run failed (from the harness's own log); the Record Manifest (one row per artifact class); the department archive (export/import); Branch E's Differentia + Assay + gates; the venture department builder; the instance config model; the run-policy helpers |
| `holon/execution/isolation.py` | the trust boundary: the runner (agent processes as the agent user), the broker (the organization for agents), setup plan and doctor's probe |
| `holon/capabilities/{memory,context,skills}.py` | memory (**only writer of memory.db**), context bundles, the skills library |
| `holon/capabilities/playbooks.py` | playbooks: a job's protocol and rubric as a versioned department skill (refined by the kernel's loop) |
| `holon/capabilities/decisions.py` | the decision-model client (`[classifier]`): lane choice, rubric judge, triage, routing; every caller has a safe default |
| `holon/graph/` | L1 federated objective graph engine: `models`, `loader`, `validator` (5-check gap validator), `qa_auditor`, `context_inject`, `task_link`, `adr_normalize`, blueprints |
| `holon/planes/{immune,platform,registry,governance,evolution}/` | L3 native AOS planes: immune (`incidents`, `lane_quota`), platform (`git_sync`, `janitor`, `harnesses`, `control_config`, `topology_scaffold`), registry (`consolidate`, `skills`, `drivers`), governance (`contracts`, `authority`, `gate_queue`, `contract_audit`, `board`), evolution (`scheduler`, `briefs`, `crystallize`, `constitutional_gate`, `cycle`) |
| `holon/ux/{views,exec_views,act,web_console}.py` | executive projections, Chair-gated actions, Web Command Center auth/session module |
| `holon/skills/` | the standard skills library; role skills hold the stage briefs |
| `holon/integrity/{lint,doctor,conformance,backup}.py` | the rubric, live-state checks, adapter conformance, backup/restore |
| `holon/mcp.py` | the organization as MCP tools (stdio), for harnesses that mount MCP servers |
| `holon/cli/` | the command registry and its actor classes (W1-3 split the old cli.py module into a package: a core holds the registry and plumbing, a dispatch module the parser, one module per domain; includes `board`, `permit`, `evolve`, `janitor`, `brief`, `harness`, `graph`, `workspace`) |
| `adapters/<harness>/` | everything harness-specific: driver, installer, identity and skills sync |
| `adapters/systemd/` | deprecated host units (Phase 16A): the heartbeat runs inside `holon.service`'s tick loop, not a `holon-tick.timer` |
| `install.py` | cold start or upgrade of a machine: instance (SQLite + Chair key), launcher, user units; `tests/test_install.py` |
| `docs/` | INTENT, BYLAWS, CONTRACT: the kernel's reference and law docs |
| `docs/design/` | scrubbed design records and audits; an audit's work list separates defects fixable now from changes that wait on the Chair |
| `TODO.md` | the register: open work items with their status and verdicts, seeded from the audit work lists (`scripts/genome status` is the supervised transition) |
| `docs/decisions/` | immutable decision records (AD-NNN), minted when the Chair ratifies a direction change; superseded only by a newer AD |
| `docs/archive/` | superseded docs, with a tombstone at the original path and a row in its `INDEX.md` |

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
10. **Two stacks, never one system.** This repository — the `holon` kernel and the
    `project-genome` skill — is **A**. The Chair's production venture runtime (Paperclip, ZeroClaw,
    the Hermes organism, the VPS) is **B**. They share vocabulary ("departments", "operations",
    "employees", "ventures") and **nothing else**. A finding about one is never evidence about the
    other: a gap in A is A's to close, an outage in B is B's, and A's work never waits on B. The
    bridge between them (the ventures import) is a **separate, Chair-gated program**, not A's
    critical path. Read the dated `docs/design/` records in this checkout — the operator's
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
  `docs/design/` here, published (see the deprecated-overlay section below) — keep them scrubbed of
  instance specifics. Its universal lessons belong where they are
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

## The universal repo and the personal overlay — DEPRECATED

> **The two-repo split ended 2026-10-27.** `PERSONAL.md` in this checkout is a tombstone
> (`status: deprecated`); the private `holon-personal` repository is the rollback copy and nothing
> more. **Do not resume the split.** This section is kept because the history is full of it, not
> because it is current.

What is true now:

- **This checkout is the canonical source**, and it is **public**. `docs/STATUS.md`,
  `docs/design/**` and `docs/RECORDS.md` are tracked here and published.
- **Private facts live in `$HOLON_HOME`** — its `holon.toml`, its keys, its operator
  context — instance state, which is where they always belonged.
- **`scripts/sync-public.sh` is archived and tracked here**, not in an overlay. It hard-exits
  unless the branch is `personal`, so it cannot run on `main`.
- **The scrub law still applies to universal files** — no hosts, paths, chat ids or keys in code,
  skills or docs — and `is_overlay()` no longer treats a deprecated tombstone as an overlay, so
  `lint --strict` enforces it. The published design corpus is the one carve-out, and it is a
  carve-out because a rewrite does not un-leak a repository that has been cloneable.

`PERSONAL.md` carries the full deprecation record, where each former overlay role went, and the
rollback.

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
6. `docs/STATUS.md` and the dated `docs/design/` records — the deployment, the standing
   decisions and the design history. Both are published here since the 2026-10-27 consolidation.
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
| the week's Life-OS report: capture, queues, the join, the ladder, the three empty relations | `python3 scripts/lifeos_report.py week --config <cfg> --token-file <tok>` (`--brief` for the ritual, `--fail-on-gap` for a timer) |
| what needs the operator this week, and which Goals could be Focus | the same command with `--brief`; the candidates are the `Active` Goals |
| putting a row in a Life-OS queue (an intention or an event) | `python3 scripts/lifeos_capture.py intention\|event "…"` — dry run by default, `--commit` writes, `--init-config` discovers the data-source ids |
| the strategy-review seat's body (both queues, one screen) | `python3 scripts/lifeos_review.py --config <cfg> --token-file <tok>` |
| filling one of the three empty relations (Direction · Condenses Into/Values · Atlas person fields) | `python3 scripts/lifeos_act.py focus\|attest\|charter\|value …` — dry run by default, `--commit` writes, a title that matches nothing or two rows is refused |
| is the Life-OS healthy? (an independent check) | `python3 ~/.agents/skills/life-os-notion/scripts/verify_lifeos.py` — **read every FAIL against the live schema first**: on 2026-11-25 it reported 8, of which 6 were stale constants (dated 2026-11-07), 1 was the four AD-006 axis Goals already listed for the Chair, and 1 was a verifier bug (`Trajectory.Logs` is the dual of `Logbook.Evidences`). The triage lives in `docs/design/2026-11-25-the-operational-thesis.md` §7.40 |
| how the pipeline is run, step by step | docs/playbooks/goal-pipeline.md |

<!-- genome:begin typology_map -->
| Class | Allowed dirs | Required frontmatter | Max chars | Flags |
|---|---|---|---|---|
| `core_context` | `.` | — | 16000 | block:typology_map |
| `structure` | `docs` | — | 24000 | block:structure_map |
| `state` | `.`, `docs/handoff` | — | 12000 | block:state_rollup |
| `record` | `docs/decisions`, `docs/regressions` | `id`, `state` | — | immutable |
| `ephemeral` | `docs/plans`, `docs/audit` | `status`, `ttl_days` | 16000 | — |
| `evidence` | `evidence`, `research` | — | — | — |
| `archive` | `archive`, `docs/archive` | — | — | cold, block:archive_index |
<!-- genome:end typology_map -->
