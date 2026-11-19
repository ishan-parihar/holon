# F-ANALYSIS — the artefact under review: the kernel's shape, and the seams in it

This is description, not argument. Where a claim about the shape exists only as prose, it says so.

## F0 — what the subject is, in its own words

The Holon kernel is an **agentic-organisation runtime**: a Chair directs an organisation of eleven
departments and employees, each employee is a claim on a work item, and the work graph stages every
item from `research` through `retro`. It is not a single application and it is not a pipeline for one
job — it is the runtime that runs an organisation of agents, and the thing being upgraded is the
runtime itself, not any one use of it.

That matters for this round's scope: a finding about one department's pipeline is a finding about a
tenant of the runtime, not about the runtime.

## F1 — the layers, and their declared direction

`docs/ARCHITECTURE.md` draws `cli → execution → {core, capabilities, integrity}`. Measured rank
(`holon/integrity/imports.py`): `bylaws` and `core` at 0; `capabilities` and `integrity` at 1;
`execution` at 2; `cli` and `mcp` at 3.

Module-scope upward edges, measured: **2**, both deliberate and both asserted by a test —
`capabilities/context.py → holon.execution.work` (the `Work` type) and `integrity/doctor.py →
holon.execution` (a checker that reads what it checks). Everything else upward is function-local,
which is the codebase's deliberate cycle-breaking idiom.

The prior round was told "13 module names vs 11 files" and built a fragmentation finding on it. The
real figure is 21 files, and the prior pack's own `[LIVE]` class was wrong.

## F2 — the single points of serialisation

Named in `# SECTION A-DELTA` D1 as verified design. What each one has behind it:

| chokepoint | what queues behind it | queue depth measured? |
|---|---|---|
| one Chair key per instance | terminal-work replans; failing-check incidents | no |
| one agent UID | every agent-executed process crosses the trust boundary as one identity | no |
| one broker | every organisational read, state transition, capability call from an agent | no |
| one heartbeat (`doctor_every_min`) | every live-state check and its incidents | no |
| single-writer SQLite + sequential hash chain (`Work._set`) | every status change across 32 units, 64 services, 15 loops | no |

The last row is the one the prior round added on its own initiative, and it is the one with the
widest blast radius: the chain is a *sequence*, so a status write cannot be reordered or parallelised
without breaking the property the chain exists to provide.

## F3 — the two drives, as code

**Agape (integrity).** `holon/integrity/` is 14 modules and 7,064 lines. It has a rubric
(`lint.py`), live-state checks (`doctor.py`), conformance (`conformance.py`), backup/restore, and the
balance reader. It runs: the heartbeat calls `doctor` every `doctor_every_min`, and `lint --strict` is
the gate.

**Eros (evolution).** `holon/execution/variation.py` holds 35 functions — a Differentia, an Assay,
and gates. `evolution_intake_every_min` is `0`, so the intake never runs. `balance.py` reads four
measures and gates nothing; its only caller prints them.

So the two drives are not symmetric: one is armed and the other is not, and the only place that could
weigh them against each other produces a paragraph for a human to read.

## F4 — the seam inventory

A **cross-seam test** is one whose far side is the real thing: the isolation runner running as a real
process, the broker being the real broker, the runtime's own files arriving in the kernel's `submit`.
A fixture that imitates the far side is not a cross-seam test, however large it is. The distinction is
what `# SECTION E-EVIDENCE` E5 counts, and it is the distinction the plan's second row rests on.

**False-green confidence** is the failure this whole section is about: a suite that is green because
the far side was stubbed, over a seam that has never run. It is not a hypothetical — the prior
round's strongest finding was that this kernel's confidence is of exactly that kind, and `# SECTION
E-EVIDENCE` E5 says which seams have earned their green and which have not.

Each row is a place where two sides can disagree without anything failing.

| seam | the two sides | what catches disagreement today |
|---|---|---|
| prepared run → runtime | `service.py` writes; the driver reads | an end-to-end test through a real driver |
| kernel → isolation runner | `isolation.py` builds the plan; the runner executes | **nothing that runs** |
| kernel → broker | `isolation.py` exposes; agents call | **nothing that runs** |
| adapter ↔ kernel | `adapters/<name>/` and `drivers.py` | 16 conformance tests for one adapter; other adapters unverified |
| contract ↔ schema | `core/contract.py` generates both | generation, so they cannot disagree — but `holon/mcp.py`'s tool schemas are hand-declared and are not generated from it |
| config key ↔ its documentation | `code/config` and `docs/BYLAWS.md` §6 | `bind.config` fails an undocumented key name; it does not fail a *changed meaning* |
| status ↔ chain event | `Work._set`, with `Work.replan` as the deliberate exception | the chain itself; anything asserting on it must not assume `_set` is the only writer |
| org term ↔ mechanism | `docs/INTENT.md`, `docs/BYLAWS.md`, the registry | `bind.*` and `ref.guard`, both one-directional |

## F5 — what the plan schedules work for, and what it does not

Scheduled: register reconciliation, the vocabulary guard's reach, the dream engine's first real
reader, a stale-row defect class, AD-007, D1–D6, `holon onboard`, and the two drives' routing and
arbiter.

Not scheduled and not measured: a merge/split/delete mechanism for units; queue depth for approvals
or incidents; whether each of the ten laws has a running mechanism; per-unit invocation and outcome
counts for 31 of 32 units; any statement about the two drives' relative throughput.

## F6 — the constraint the upgrade has to survive

`AGENTS.md` law 10: this repository is stack **A**; the operator's venture runtime is stack **B**; they
share vocabulary and nothing else. A finding about one is never evidence about the other. Any upgrade
step whose evidence comes from a runtime is inadmissible here — which is why `# SECTION E-EVIDENCE`
carries no runtime measurement at all, and why several rows read `[UNCONFIRMED]` rather than borrowing
a number from the other side.