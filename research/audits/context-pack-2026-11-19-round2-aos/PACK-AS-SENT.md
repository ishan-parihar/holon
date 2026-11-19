# CONTEXT PACK — context-pack-2026-11-19-round2-aos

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

# FILE: research/audits/context-pack-2026-11-19-round2-aos/B-DELTA.md (lines 1,65)

# DELTA — what landed since this architecture was specified, and what it cost

The two-drives architecture (`docs/design/2026-11-18-the-two-drives-in-tandem.md`) was specified and
then implemented in full. This section carries what the implementation and a subsequent audit found,
verbatim from the commits and the ledger. Owners are the commit that closed each row.

## The specification's seven items, all landed

| # | item | commit |
|---|---|---|
| 1 | G0 `retro`/`repair` stage split, with its effector | `ae5db9c` |
| 2 | the balance reading — four measures, none of them a gate | `f948ea7` |
| 3 | the Record Manifest, disjoint verbs, transactional birth | `fcdc158`, `3c3a8b2` |
| 4 | the Agape→Eros edge: a recurring finding becomes repair work | `42fa1c4` |
| 5 | Branch E intake + Assay + Differentia, three retention gates | `3f768bc` |
| 6 | the promotion ladder, with a reversal that actually restores | `fd78639` |
| 7 | memory expiry for items | `7cb1f30` |

Carried-over gaps closed alongside: `04009a7` (G2 + the root cause of two production outages),
`6a84694` (G5), `0629c5d` (G7), `4c46a36` (G1 + G8), `1e6da92` (the memory-wire U5 re-measure).

## Then a red-team and an audit found ten defects in the result

Ordered as the audit ranked them. Nine are closed; one is open by decision.

| # | finding | state | closed by |
|---|---|---|---|
| 1 | the exploration rate counted every variation twice | closed | `3c5318e` |
| 2 | a crash mid-promotion left a graft no undo could reverse | closed | `7deb5c6` |
| 3 | two shortfalls slug to one playbook; one revert deleted the other's | closed | `7deb5c6` |
| 4 | an expiry was reversible only from a Python prompt | closed | `3a17690` |
| 5 | a query in the recurring-finding loop could never change the answer | closed | `a58b7cb` |
| 6 | `manifest.census()` had no caller; `census.brief()` duplicated it | closed | `9244391` |
| 7 | `triggers()` said "eleven calls"; fifteen are registered | closed | `b749ff7` |
| 8 | Branch E is armed but has never run in production | **open** | — |
| 9 | a graft reset a playbook's version to 1 | closed | `9dea90e` |
| 10 | the instance census costs 1.33 s against the repo's 0.18 s | closed by guard | `6dcf1ce` |

## Three defects found while fixing those, not named by the audit

- `Memory.restore` reported success for acts it did not perform: its `WHERE superseded_by='expired'`
  made restoring a *retired* item a silent no-op while the new CLI printed "restored". `3a17690`.
- `LedgerCase.assayed` defaulted to a complete but *flat* assay (2 passes before, 2 after), so the
  fixture named `assayed` meant "measured and not improved". Every test reaching the promotion gate
  had to pass explicit arguments to get past it. `7deb5c6`.
- Two of the new tests were vacuous on first writing and mutation testing caught both: the census
  assertion checked that the word "census:" appeared, which a mutant printing `census: 0 classes`
  satisfied; the graft-crash assertion was a tautology. Both rewritten. `9244391`, `7deb5c6`.

## Two production outages this programme caused, both from the same root

A subagent ran `unittest discover`, and `tests/test_rule_coupling.py` built a *writable* kernel over
the live instance; `migrate` runs on open, so production moved to a schema `main` did not have and
the heartbeat refused to open its own database — 07:59–08:12 and 08:39–08:52 on 2026-11-18. The root
cause is now guarded by `tests/test_no_write_probe.py`, which fails on the *shape* (a writable kernel
over an absolute path) rather than on a list of known offenders. `04009a7`.

## Verification state at the time of packing

- `lint --strict` exits 0; 215 warnings, all inside the two documented overlay carve-outs
  (`scrub.*`, `record.*` on an overlay, and `genome.W006`/`W014` operator content).
- The consolidated suite over every module this programme touched: 170 tests, OK.
- The full 1,866-test suite did **not** complete: it hit a 3,600 s timeout twice, on a machine at
  load average 35 with concurrent `scripts/genome lint --code E311 --all` processes each burning
  84% CPU. The same suite ran in 1,825 s earlier the same day when the box was quiet.

# SECTION B-STATE

# FILE: docs/STATUS.md (lines 81,138)

## 1. Where Holon sits

> **Two stacks, never one system.** This file describes **A** — the `holon` kernel, this overlay
> and the `project-genome` skill. The Chair's production venture runtime (**B**: Paperclip,
> ZeroClaw, the Hermes organism, the VPS) is a **separate program** that this one does not depend
> on. They share vocabulary ("departments", "operations", "employees", "ventures") and nothing else;
> a finding about one is never evidence about the other. The bridge between them — the ventures
> import — is Chair-gated and is **not** on A's critical path. Law 10 in `AGENTS.md`;
> `docs/design/2026-10-20-the-a-side-program-boundary-and-solutions.md` is the scope statement and
> the A-side gap list.

- **A — this program.** A documentation-governance layer (**project-genome**: role→path maps, a
  card per repo, a federation across the portfolio) over an **agentic-OS kernel** (**Holon**:
  departments, persistent employees, one work graph, approvals, learning loops, a harness contract).
  It runs on the Chair's workstation (`~/holon`). Its live state on 2026-10-20: 64 federated
  venture cards, lint 0 errors / 0 warnings; the kernel at 379 tests; the instance carrying
  **2 departments, 4 employees and 1 unit manifest** — a finished engine with no freight on it.
  The instance's **doctor is clean** (0 errors, 1 warning — `isolation.off`, which needs root)
  after the operant library symlink was repointed, the jcode provider was repointed to the live
  gateway, the skill exports were refreshed and seven stale incident plans were cancelled.
  **No venture function runs on it yet**: 0 KBs, 2 operations (neither from a venture), 0 of 71 tasks carrying
  a `project_ref` — and as of 2026-10-24, the ventures import has landed its **proposals** (26
  unapproved `Operation:` tasks across 3 new departments, every one OFF), which is freight staged,
  not freight running. `docs/design/2026-10-20-the-genomic-os-operationalized.md` §3 has the
  measured migration state.
- **B — a different program.** The Chair's production venture runtime: the Hermes **organism**
  (system pools under `cortex`, `swarm`, `foundations`, `ventures`), **Paperclip** as its only
  scheduler, **ZeroClaw** bodies on the VPS model gateway, delivery through Telegram lanes. It runs
  on the VPS and is healthy. **Nothing in A waits on it, and nothing in A's state describes it.**
- **The relationship is a proposal, not a fact.** B's venture pools were *designed* to move into A
  as departments — that is the Chair's intent, recorded in the ventures re-architecture and the
  import ontology, and it waits on the Chair's rulings. Until it happens they are separate systems
  that use the same words (`docs/design/2026-10-13-system-red-team.md` §5). Do not describe A as
  "the organism's OS" in the present tense: A does not run the organism, and no venture function
  runs on A today — the 2026-10-24 import staged 26 proposals, and they run nothing until the
  Chair approves each one and enables it.
- **Harnesses** are the employees' bodies. **Operant** is the one A runs today (`adapters/operant`,
  boundary plan phase A; it carries native `holon_*` tools, so its bodies submit without the MCP
  mount) — its driver was repinned to the current binary on 2026-10-20 (it had been pinned to a
  stale root-owned copy that could not start). **Hermes** and **jcode** are alternatives.
  **Both operant and jcode currently score 1/5 in conformance, for the same reason: the body
  does not stop.** jcode ran 10 min 21 s / 19 turns / 36 tool calls / 0 submits; operant ran
  66 tool calls / 40 iterations / 0 submits. The run token *was* re-proved to reach the MCP
  server, falsifying the earlier diagnosis
  (`docs/design/2026-10-20-the-genomic-os-operationalized.md` §2). **ZeroClaw is B's production
  body, not A's.** Claude Code is deferred. All run models through a local OpenAI-compatible
  gateway; it is the only model pipeline.
- **Operant** (`agentic-harness/operant`, Rust) is the Chair's own harness, and carries a native
  port of the legacy organism's org layer (nine cast seats). The proposal is that Holon becomes its
  organization as a sidecar kernel, and Operant becomes Holon's primary body and the Chair's
  Telegram channel: `docs/design/2026-10-14-operant-integration.md` (audit) and
  `docs/design/2026-10-14-holon-operant-boundary.md` (what is Rust in Operant, what is Python in
  Holon, and the interfaces); Operant's side is its `docs/agentic-os/` (awaiting the Chair).
- **The Chair's dashboard** is Notion: `adapters/notion` mirrors departments, employees, work and
  runs, and takes the Chair's decisions, notes, answers and new work back.
- **Goals** live in the Compass strategy system (`trajectory.db`, read-only to Holon); work links to a
  goal through `project_ref`.


# SECTION C-ASK

# FILE: research/audits/context-pack-2026-11-19-round2-aos/C-ASK.md (lines 1,44)

# ASK — the decision that is open, and who owns it

## The question

**Is this architecture correctly built — not merely fully built?**

The seven specified items are implemented, and an audit has already closed nine of ten defects it
found in the result. The question this round asks is not "is anything missing" (a checklist question,
already answered) and not "does the code work" (settled by the suites). It is whether the *shape* is
right: whether the mechanisms the design names actually compose into the two drives the design says
they are, or whether they are seven correct parts that do not add up to the whole.

## What "correctly built" means here, so the reviewer can disagree with it precisely

1. **The two drives are distinguishable in the code, not only in the prose.** Agape (integrity:
   audit, quarantine, supersede, expire, prune, repair) and Eros (evolution: vary, assay, graft,
   promote, rollback) should be separable by what a mechanism reads and writes, not by which document
   describes it.
2. **The arbiter is the only place a trade is made.** The design withdraws the plasticity cap and
   replaces it with an arbiter over four readings (repair load, integrity debt, exploration rate,
   exploration debt). If any other component makes that trade implicitly, the arbiter is decorative.
3. **The measurement is honest about its own gaps.** Several measures report `null` with a reason
   rather than a number. That is deliberate. The question is whether the set of nulls is the *right*
   set — whether something is reported as measured that is in fact a proxy.
4. **Every autonomous act has a reversal that has been executed, not merely described.** This is the
   property two of the ten findings broke.
5. **The whole is operable by one operator.** The design's own constraint is that the Chair
   architectures and the system then runs itself.

## What is NOT being asked

- Whether the code is clean, fast, or idiomatic. Another audit did that.
- Whether any specific number is right. Each is settled by the artefact named beside it.
- Whether to keep or abandon the approach. The approach is ratified.

## Who owns the answer

The operator (the Chair). The reviewer's output is a set of findings the operator adopts, rejects, or
files; it is not itself a decision.

## The one thing that would make this round worthless

A review that paraphrases the design records back. The prompt says so explicitly: the pack's claims
are claims to audit, and "not in evidence" is an admissible answer to every question.

# SECTION D-LAW

# FILE: AGENTS.md (lines 51,71)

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


# SECTION E-EVIDENCE

# FILE: research/audits/context-pack-2026-11-19-round2-aos/E-EVIDENCE.md (lines 1,71)

# EVIDENCE — what has been measured, by which script, and what each number bounds

Every figure below is produced by `measure.py`, committed beside this file. Re-run it from the
subject repo root; it reads `git ls-files` and the sources, so it cannot drift from the tree without
failing.

**Population.** The AUTHORED surface: files under `holon/`, `tests/`, `adapters/` and `docs/` that
git tracks. **Excluded:** `__pycache__`, `*.pyc`, `docs/RECORDS.md`, `docs/COMMANDS.md` (generated),
the instance home (`$HOLON_HOME` — databases, runs, backups), and session transcripts under `/tmp`.
A count that includes what the system produced by running measures residue, not design.

## The four mechanisms, sized [LIVE]

| module | lines | what it is |
|---|---|---|
| `holon/integrity/balance.py` | 581 | the reading: four measures, none of them a gate |
| `holon/execution/manifest.py` | 272 | the Record Manifest: the declaration side |
| `holon/execution/variation.py` | 880 | Branch E: the Differentia, the Assay, the three gates |
| `holon/integrity/census.py` | 217 | the census: the fact side, repo and instance |

## The system around them [LIVE]

| property | value | source |
|---|---|---|
| heartbeat loops registered in `triggers()` | 15 | derived from the registrations, not restated |
| lint packs | 22 | `PACKS` in `holon/integrity/lint.py` |
| migrations | 34, newest `0035_graft_bytes.sql` | `holon/migrations/work/` |
| kernel Python lines (61 files) | 39,687 | `git ls-files holon` |
| test Python lines (91 files) | 35,726 | `git ls-files tests` |
| adapter Python lines (11 files) | 4,218 | `git ls-files adapters` |

The fifteen loop names, verbatim: `incidents`, `failure incidents`, `recurring findings`, `rubric`,
`build regression`, `guards`, `invariants`, `probation reviews`, `department retros`,
`evolution intake`, `doctor`, `backup`, `expiry`, `playbook refinements`, `objective reviews`.

## The six reversibility properties, re-derived from source [LIVE]

Not asserted — computed by `measure.py` from the bytes of the modules. All six are true at the time
of packing.

| probe | true |
|---|---|
| the undo row is written before the files it describes | yes |
| a path held by a live graft raises rather than overwrites | yes |
| a graft's version follows the one it replaces | yes |
| the exploration rate has one part per source | yes |
| an expiry can be lifted from the command line | yes |
| `manifest.census()` has a caller | yes |

**What this bounds and what it does not.** These six are *structural* facts: they say the code has
the shape the audit asked for. They do NOT say the shapes compose correctly at runtime, and they do
not exercise a single one of them against live state. The only one of the ten findings proven by
execution rather than by structure is the graft crash window, and it was proven by fault injection
before the fix and by mutation after it.

## The audit's own scoreboard [LIVE]

- 10 findings, 9 closed, 1 open by decision (Branch E armed but never run in production).
- 3 further defects found while fixing those, none of them named by the audit.
- 2 of the new tests were vacuous on first writing; mutation testing caught both.

## What is explicitly UNMEASURED

- **Branch E has never run against live state.** `[cadence] evolution_intake_every_min` ships at 0.
  Every claim about the intake, the assay and the ladder rests on tests, not on a production run.
- **The arbiter is not built.** The design specifies one; what exists is the four readings it would
  consume. Nothing shifts between the two floors.
- **The two drives' coupling is not measured.** The design names the coupling as a thing that is "not
  built (2026-11-18 F1)".
- **The full test suite did not complete in this round.** 3,600 s timeout twice, under load average
  35 from concurrent peer lint processes. The targeted suites over every touched module passed.

# FILE: research/audits/context-pack-2026-11-19-round2-aos/measure.py (lines 1,148)

#!/usr/bin/env python3
"""The figures this round packs, re-derivable. Run from the subject repo root.

Every number in EVIDENCE.md comes from here. The population is the AUTHORED surface: files under
`holon/`, `tests/`, `adapters/` and `docs/` that git tracks. Generated residue -- `__pycache__`,
`*.pyc`, the instance home, session transcripts, `docs/RECORDS.md` -- is excluded and the exclusion
is named beside each count, because a count that includes what the system produced by running
measures residue rather than design.
"""
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]


def tracked(*prefixes):
    out = subprocess.run(["git", "ls-files", *prefixes], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout.split()
    return [ROOT / p for p in out if (ROOT / p).is_file()]


def py_lines(paths):
    return sum(len(p.read_text(errors="replace").splitlines()) for p in paths)


out = {}

# ── the two drives' modules, by name, with their owners ────────────────────────────────
modules = {
    "holon/integrity/balance.py": "the reading: four measures, none of them a gate",
    "holon/execution/manifest.py": "the Record Manifest: the declaration side",
    "holon/execution/variation.py": "Branch E: the Differentia, the Assay, the three gates",
    "holon/integrity/census.py": "the census: the fact side, repo and instance",
}
out["drive_modules"] = {
    name: {"role": role,
           "lines": py_lines([ROOT / name]) if (ROOT / name).exists() else None}
    for name, role in modules.items()
}

# ── the loops, derived from the registrations rather than restated ─────────────────────
svc = (ROOT / "holon/execution/service.py").read_text()
i = svc.find("def triggers")
j = svc.find("\n    def ", i + 10)
loops = re.findall(r'\("([^"]+)",', svc[i:j])
out["heartbeat_loops"] = {"count": len(loops), "names": loops}

# ── the lint packs, from PACKS ─────────────────────────────────────────────────────────
lint = (ROOT / "holon/integrity/lint.py").read_text()
m = re.search(r"PACKS = \(([^)]*)\)", lint, re.S)
out["lint_packs"] = {"count": len(re.findall(r'"([a-z_]+)"', m.group(1)))} if m else None

# ── the migrations, from the directory ─────────────────────────────────────────────────
# EVERY migration file, not only the .sql ones: 0004 is Python (`0004_work_graph.py`), so a
# `*.sql` glob counts 34 while the newest is 0035 and the offset looks like a gap. It is not a gap.
mig = sorted(p.name for p in (ROOT / "holon/migrations/work").glob("*.sql")) + \
      sorted(p.name for p in (ROOT / "holon/migrations/work").glob("*.py"))
out["migrations"] = {"count": len(mig), "newest": sorted(mig)[-1] if mig else None,
                     "python": [m for m in mig if m.endswith(".py")]}

# ── the authored surface, per tree ─────────────────────────────────────────────────────
trees = {
    "kernel": ("holon",),
    "tests": ("tests",),
    "adapters": ("adapters",),
}
surface = {}
for label, prefixes in trees.items():
    files = tracked(*prefixes)
    py = [p for p in files if p.suffix == ".py"]
    surface[label] = {"files": len(files), "python": len(py), "python_lines": py_lines(py)}
out["authored_surface"] = surface
out["exclusions"] = [
    "generated: __pycache__, *.pyc, docs/RECORDS.md, docs/COMMANDS.md",
    "the instance home ($HOLON_HOME): databases, runs, backups",
    "session transcripts and scratch under /tmp",
]

# ── the audit's own findings, and which are closed ─────────────────────────────────────
findings = [
    ("1", "exploration rate double-counted", "closed"),
    ("2", "graft undo recorded after the files", "closed"),
    ("3", "two shortfalls slug to one playbook", "closed"),
    ("4", "expiry reversible only from Python", "closed"),
    ("5", "redundant open_row query", "closed"),
    ("6", "manifest.census uncalled; census.brief duplicated", "closed"),
    ("7", "docstring said eleven loops, fifteen registered", "closed"),
    ("8", "Branch E armed but never run in production", "open"),
    ("9", "graft reset the playbook version", "closed"),
    ("10", "census cost 1.33s vs 0.18s", "closed-by-guard"),
]
out["audit_findings"] = [{"n": n, "finding": f, "state": s} for n, f, s in findings]
out["audit_findings_closed"] = sum(1 for _, _, s in findings if s.startswith("closed"))
out["audit_findings_total"] = len(findings)

# ── the reversibility properties, EXECUTED rather than asserted ─────────────────────
# A first version of this block checked that the source CONTAINED a string ("raise GraftCollision("
# in var, var.index(a) < var.index(b)). A fresh-context review called it correctly: those prove the
# bytes are present, not that the behaviour holds -- dead code passes every one of them. So each
# property now names the test that proves it, and the test is RUN here; the verdict is the test's own.
PROBES = [
    ("the undo row is written before the files it describes",
     "tests.test_variation.TheGraftSurvivesItsOwnCrash"),
    ("a path held by a live graft raises rather than overwrites",
     "tests.test_variation.TheGraftSurvivesItsOwnCrash"),
    ("a graft's version follows the one it replaces",
     "tests.test_variation.ThePlaybookVersionFollowsTheOneBeforeIt"),
    ("the exploration rate has one part per source",
     "tests.test_balance.TheExplorationRateCountsEachVariationOnce"),
    ("an expiry can be lifted from the command line",
     "tests.test_core.AnExpiredItemCanBeRestoredFromTheCommandLine"),
    ("manifest.census() has a reader", "tests.test_manifest.TheCensusIsReadableFromTheDoor"),
]
import sys
import unittest

# Python puts the SCRIPT's directory on sys.path, not the cwd, so `import tests` fails from here and
# the loader returns a _FailedTest -- which counts as one test and one failure, and would have read as
# "the property is broken" for all six. Measured: it did exactly that before this line existed.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

probes = {}
import contextlib
import io

for label, mod in PROBES:
    suite = unittest.defaultTestLoader.loadTestsFromName(mod)
    result = unittest.TestResult()
    # A test that prints (cmd_memory_restore does) would otherwise put its output in the middle of
    # this script's JSON. Captured, and its size reported, so a chatty test is visible but harmless.
    chatter = io.StringIO()
    with contextlib.redirect_stdout(chatter):
        suite.run(result)
    printed = len(chatter.getvalue())
    probes[label] = {
        "proved_by": mod,
        "tests_run": result.testsRun,
        "failures": len(result.failures) + len(result.errors),
        "test_output_chars": printed,
        "ok": result.wasSuccessful() and result.testsRun > 0,
    }
out["reversibility_probes"] = probes

print(json.dumps(out, indent=2, sort_keys=True))

# SECTION F-ANALYSIS

# FILE: docs/design/2026-11-18-the-two-drives-in-tandem.md (lines 1,276)

---
title: The two drives in tandem — can this architecture operationalize Agape and Eros?
date: 2026-11-18
status: proposed
tags: [self-healing, self-evolution, integrity, plasticity, coupling, arbiter, tandem]
---

# The two drives in tandem — can this architecture operationalize Agape and Eros?

**Question asked:** with no plasticity budget on the system's transmutation and transformation
aspects, can the current architecture make the healer (integrity, the immune system) and the
evolution/expansion mechanisms work **in tandem**, so the two drives — Agape and Eros — balance and
internalize, producing the optimal tension for effective and efficient evolution *and* integrity?

**Answer: no. Not yet, and the gap is specific rather than diffuse.** The coupling object the design
itself names as "the entire coupling" does not exist in code. Branch I is built, automated and rich.
Branch E is two configuration knobs and one loop. Between them there are **zero edges**. And with
the plasticity cap now removed by ruling, nothing at all regulates how the two draw on the shared
budget — the cap was the only regulator, and deleting a regulator without installing its replacement
is the one outcome worse than either drive alone.

This record does not ask for a cap. It asks for an **arbiter** — a balance controller — and for the
coupling object that makes each drive's output the other's input.

**Coverage.** Revision `f15eb49`, single reader, no subagents. Read: `execution/service.py`
(`triggers`, `metrics`, `DEFAULT_CONFIG`), `integrity/{lint,doctor,gc}.py`, `capabilities/{memory,
context,playbooks,skills}.py`, `bylaws/units.py`, `grading.py`, plus the live instance's
`memory.db` and `work.db` read-only via `immutable=1`. Counts below are re-derived at this revision,
not carried forward from the 2026-11-16 record.

---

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

## 6. Falsifiers

1. **F1 is wrong** if a manifest exists under another name. Test: find any table, TOML or registry
   that declares `expiry` and `fitness` per artifact class, with a writer for each. I grepped for
   all four names and for `expiry`; lease expiry is the only `expiry` in code.
2. **F4 is wrong** if something does retire memory items. Test: `SELECT count(*) FROM items WHERE
   superseded_by IS NOT NULL` returns 43, and every path to `superseded_by` is `retire`,
   `retire_artifacts`, or supersession on re-add — all Chair- or consolidation-initiated.
3. **The arbiter is unnecessary** if the shared budget is never contended. Test: two departments
   competing for one allowance; the 2026-11-12 `oss-growth` measurement already shows it happens.
4. **The tandem is already present informally** if integrity findings reliably become lint rules.
   Test: of this session's integrity findings, how many produced a permanent artifact without a
   human asking? One (`config.name`), and only because I was auditing.

## 7. Not checked

- Stack B (the venture runtime) entirely — law 10. The `Agape`/`Eros` brand-archetype record belongs
  to that stack's vocabulary and is not evidence here.
- Whether the arbiter's four measures are the right four. That is a design question, and the honest
  position is that the first reading will be wrong in some way; it is cheap to change and expensive
  to omit.
- The ventures import, the Notion mirror, the jcode seam.
- Any performance or load behaviour — this record is about mechanism presence, not cost.

# SECTION G-ANALYSIS

# FILE: docs/design/2026-11-16-self-healing-and-self-evolution-architecture.md (lines 263,403)

## 5. Target architecture — two standing branches

Each branch is a **department with its own bylaws profile, its own artifact type, its own store, its
own gate, and its own metric.** Not a role inside another department, not a cron job, not a lint
pack. The distinction is structural: a department can be staffed, can hold a budget, can be
audited, and can refuse.

### 5.1 Branch I — Integrity (the immune branch)

| | |
|---|---|
| **Charter** | Defend the ratified reference and shrink surface. Never originate capability. |
| **Reference** | The **Record Manifest** (§6) — the single ratified description of every artifact class |
| **Sensors** | existing `lint` packs + `doctor` checks, promoted to loops; new redundancy and expiry checks (§7) |
| **Effectors** | `gc` (extended), archive-with-tombstone, consolidate, demote-to-instance |
| **Store** | the manifest row + the tombstone + the audit chain (already hash-chained) |
| **Artifacts produced** | the **Census** (measured, dated, machine-readable), the **Tombstone** |
| **Crews** | four, below |
| **Metric** | surface per capability; orphan rate; unarchived-superseded count; duplicate-topic rate |
| **Counter-metric** | capability lost per unit surface removed (a purge that deletes a live consumer is a failure, not a win) |
| **Gate** | every destructive act is `proposed → approved → applied → witnessed`, signed, and refuses without a recent backup (reuse `gc.apply`'s rule verbatim) |

**The four maintenance crews** (the "redundancy police", each with a bounded job and a bounded
destructive authority):

1. **Census crew** — measures. Emits the dated inventory: every artifact by class, its owner, its
   consumers, its age, its declared expiry. Read-only. *Output:* `holon census` (machine-readable),
   and a diff against the previous census so growth is a rate, not an anecdote.
2. **Redundancy crew** — consolidates. Finds two artifacts answering one question (the
   `genome.W006` signal, generalized from plans to every class) and one artifact with no consumer
   (the `genome.E306` signal, generalized). *Authority:* propose a merge; execute only within a
   declared window and only with a tombstone.
3. **Tombstone crew** — retires. Owns expiry: superseded→archive, completed migration→archive,
   decision withdrawn without successor (`deprecated: true`, which the README says does not exist
   yet). *Authority:* archive + tombstone; never delete without a tombstone.
4. **Invariant crew** — defends. Owns R5: the ratified records, their bindings, their falsifiers,
   and the guard/DRIFTED machinery. *Authority:* open incidents; never retire.

Crews 1–3 may not originate capability. Crew 4 may not retire anything. That separation is what
keeps the immune system from either attacking a legitimate novelty (crew 3 deleting a new skill) or
tolerating rot (crew 4 only counting).

### 5.2 Branch E — Evolution (the plasticity branch)

| | |
|---|---|
| **Charter** | Move the reference: find an unexploited dimension, vary against it, select on measured fitness, retain with evidence. |
| **Trigger** | a stated shortfall, not a mood: a metric breach, a repeated manual workaround, a capability a job needed and lacked, an objective that stalled |
| **Sensors** | `toil` (repeated manual work), retro actions, metric breaches, playbook disagreement, objective review gaps |
| **Effectors** | experiment work (bounded), promotion (skill → playbook → bylaw → law), assay, rollback |
| **Store** | the **Differentia** (variation ledger: what was tried, on what dimension, at what cost) |
| **Artifacts produced** | the **Assay** (fitness measurement before/after), the **Graft** (promotion record), the rollback |
| **Staff** | researcher + planner + a verifier that did not do the work (existing roles; the verifier's independence is already law) |
| **Metric** | capability gained per unit surface added; promotion survival rate at 1 and 3 months |
| **Counter-metric** | surface added per capability gained (the bloat gauge, shared with Branch I) |
| **Gate** | nothing is retained without an assay; nothing is promoted past a skill without N independent successes; every graft is reversible |

**Three things it must add that do not exist today:**

- **A novelty intake with a cost.** Variation is cheap to wish for and expensive to keep. Every
  proposal names the dimension it opens and the surface it will add.
- **A fitness function in the replicator's currency.** Not "is it better" — the kernel already
  computes the right numbers (`judgments` per criterion, `verify_pass_rate`, rework rate,
  judge/verifier disagreement, earned authority). Retention runs on those, with `min_samples`, the
  same rule metrics already use. This is the whole difference between evolution and accretion.
- **A plasticity budget.** A hard cap on concurrent experiments and on net surface growth per
  period. Without it, Branch E's output is Branch I's queue.

**A precondition, not an option.** The two branches currently share one stage name (`retro`), and
the heal side has filled it (F5, 56 of 67). Until a failure-analysis stage exists separately, every
Branch E loop reads a queue it does not own and every Branch I loop writes to a stage it cannot
drain. G0 in §8 is therefore first in the sequence, before any Branch E mechanism.

### 5.3 The shared object: the Record Manifest

One row per artifact **class** (not per file — per class, or the manifest becomes the largest
artifact in the repo). Every row declares: `class`, `carrier` (where it lives), `owner` (a role,
never a person), `consumer` (the code that reads it), `expiry` (a condition, not a date),
`supersedes`, `fitness` (the evidence a retention claim must carry, or `none`), and `surface`
(what it costs to keep).

Two branches, one object, disjoint verbs: **Branch I may set `expiry` and `supersedes`; Branch E may
set `fitness` and add a class.** Neither may edit the other's fields. This is the entire coupling,
and it is what makes "scale infinitely" a property rather than a hope: adding a class is Branch E's
move and it *immediately* creates Branch I's census row, redundancy check and expiry condition. The
new capability is born with its own immune surveillance.

**Minimizing new kinds** (ponytail's rule): the manifest is not a new database. It is a new
*section* of `holon.toml` (`[record]`, read through the existing `lint` config-key check) plus one
`holon census` command that renders it and diffs it. The fields ride on carriers that already
exist: design-record frontmatter, skill frontmatter, AD frontmatter, `tools/` file headers. The
Tombstone is `docs/archive/INDEX.md`'s existing row plus the audit chain's existing event.

### 5.4 Why this is a department and not a feature

- It has a **budget**, so it can be told to stop.
- It has **staff**, so its queue is visible as unclaimed work rather than invisible debt.
- It has **its own gate**, so it can refuse the Chair's own request to skip the backup.
- It has **counter-metrics**, so "cleaned 400 files" cannot be reported without "broke 3 consumers".
- It can be **removed**. If the branch is wrong, deleting a department is a bounded act; deleting a
  habit distributed across twelve loops is not.

---

## 6. The morphological matrix (R1–R10 × branch)

| | Sense | Decide | Act | Retain |
|---|---|---|---|---|
| **I · Integrity** | Census: inventory, redundancy, expiry, orphan (R1–R3) | severity + owner; is a consumer live? (R2) | archive+tombstone, consolidate, gc (R4) | manifest row + tombstone + chain event (R4) |
| **E · Evolution** | shortfall: toil, retro, breach, stall (R6) | which dimension, what it costs, is it worth an experiment (R6, R9) | bounded experiment work (R6) | assay → graft → promote (R7, R8) |
| **Both** | growth rate per class (R9) | budget check before any act (R9) | budget enforced at the gate (R9) | guards that fail when removed (R10) |

Every cell has a response slot, and no two cells trigger the same action: the failure the matrix
exists to prevent is a "maintenance" cell that senses, decides and acts in the same place — which is
how a purge becomes an unlogged deletion.

---

## 7. Migration map — prior scheme into the new one

| Prior grouping | Fate | Note |
|---|---|---|
| `holon gc` (runs/messages/dispatches) | **inherited, re-scoped** | stays the effector; gains the repo/artifact classes as additional plan targets under `[record]` |
| `lint` packs (94 sites) | **inherited, promoted** | from gate to loop: registered in the heartbeat trigger list |
| `doctor` checks (109 sites) | **inherited** | unchanged; it already opens incidents |
| heartbeat's 12 triggers | **re-scoped** | + `census`, + `redundancy`, + `expiry` — three loops Branch I needs |
| `docs/design/README.md` status vocabulary | **inherited, enforced** | becomes a validated enumeration in `vocab.py`; 63 statusless records get one |
| `docs/archive/` + tombstones | **inherited** | the tombstone crew's store; law already says superseded→archive |
| the `retro` stage | **split** | `repair` (heal) vs `retro` (evolve); today one stage carries both and 84% of its live queue is heal |
| instance-root artifacts (stray dbs, `holon.toml.pre-*.bak`) | **new class** | F9/F10: the instance's own decay, invisible to every gate |
| `genome.E306` / `genome.W006` | **generalized** | orphan and duplicate-topic detection extended from plans/markdown to every class |
| `AD-NNN` + `binding:` | **re-scoped** | the binding path resolves in the distribution or the record says the subject is instance-side (kills F7) |
| `tools/` one-shot scripts | **dropped from tracking** | completed migrations archived once, with the manifest row that says so |
| 5 root markdown + scratch dir + junk html | **dropped** | orphans: `genome.E306` already names the fix |
| `[metrics]` department bounds | **inherited** | the fitness/counter-metric pattern Branch E reuses verbatim |
| Playbook refinement loop | **inherited, generalized** | the reference implementation for variation→selection→retention |
| `TODO.md` / genome register | **re-scoped** | the register stays the only place open work lives; branch output lands there, not in a new list |
| A single "maintenance feature" | **dropped** | not proposed; the audit's premise is that this is the defect |

---


# SECTION H-LENSES

# FILE: research/audits/context-pack-2026-11-19-round2-aos/G-LENSES.md (lines 1,41)

# LENSES — the instruments, each required to name one finding

These are the auditor's instruments, not the subject's claims. Each lens must produce either one
finding the subject's own words cannot express, or an explicit "nothing here".

**L1 — Read every measure for what it would say if the number were wrong.** A reading that cannot
name its own failure mode is a decoration. For each of the four balance measures: what observation
would make it move, and would anything notice?

**L2 — Follow one autonomous act from trigger to reversal, end to end.** Pick a loop, read what it
writes, and read the code that would undo it. Ask whether the undo has ever been executed in
production rather than merely written.

**L3 — Find the arbiter.** The design withdraws a plasticity cap and replaces it with an arbiter over
four readings. Locate the code that shifts between the two floors. If it does not exist, say so and
name what makes the trade instead.

**L4 — Count the nulls.** The reading reports `null` with a reason where it cannot measure. For each
null: is the reason true, and is there a nearby number that is being passed off as the measurement?

**L5 — Separate what is declared from what is enforced.** The Record Manifest declares classes,
owners and fitness. The lint packs check some of it. For each declaration: is there a mechanism that
would notice if it were false?

**L6 — Look for the shape where a correct part is inert.** A mechanism that runs, reports, and
changes nothing is worse than a missing one, because the dashboard says it works. Two of the ten
findings were this shape.

**L7 — Ask what the operator would have to know to trust this unattended.** Not "is it correct" but
"is there anything here that would page someone at 3am, and is that the right set".

## Required output shape per lens

For each lens, one of:

- **Finding** — a sentence naming the file and the behaviour, then the case that produces the wrong
  result.
- **Nothing here** — one line saying what was checked and why it holds.

A lens that produces prose about the design's quality rather than a finding or a clearance is a
failed lens; say so.
