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

`holon/integrity/imports.py` (`pack_imports`) reports **0 findings** at HEAD: 2 module-scope
reverse edges exist and **both** are acknowledged in `DELIBERATE_UPWARD`
(`capabilities/context.py -> execution.work`, `integrity/doctor.py -> execution`), so the
acknowledged-cycle and unacknowledged-edge rules stay silent. The pack still gates exactly one
thing — a module-scope import of the interface layer (`cli`/`mcp`) from outside it — and that is
clean. **Correction (this round's reviewer caught it):** an earlier revision of this row said '16
findings, all warnings' — measured before the peer's W5.3 closure landed at 15:11 (`7109123`,
'close W5.3 the way the plan's falsifier says'). The tree moved under the pack between the two
measurements.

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
  kernel-side check (it is temporal -- CI enforces it via `tools/tests_first_gate.py`); law 10 (two
  stacks) is `pack_boundary`; laws 1–7 and 10 have packs (`agnostic`, `schema`, `bind`, `ref`,
  `boundary`, `scrub`). There are **ten** laws; an earlier revision of this row said '11'. A one-page table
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