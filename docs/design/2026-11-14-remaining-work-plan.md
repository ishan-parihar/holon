---
status: proposed
date: 2026-11-14
---

# The remaining work: an execution plan

**Date:** 2026-11-14 · **Revision:** `c0143ec` · **Status:** proposal, nothing here is started

This supersedes the first issue of this plan (`bd0134c`). It is ordered by **what unblocks what**, and
every item names its **done test** — the command whose output proves it, so none can be closed by
assertion.

---

## 0. Where things stand, measured

| | |
|---|---|
| units / services | 25 units, 50 services |
| edges | 6 `consumes` (all traced to real code), 56 `pool` |
| exercised | **23 of 25** (was 7 before the heartbeat ran) · 2 stale |
| split | 5 brick · 9 flat · 11 no tree |
| drafts | 4, awaiting promote |
| **AD/RG coupling** | **1 of 91 enforced** · 90 undeclared · 0 unbound · 0 drifted |
| audit | 23 exercised · 5 function collisions · 50 undeclared · 2 stale · 4 proposed · 4 unrecorded |
| dead code | **30 files** naming a retired layout (infra 25, crm 2, strategy 2, lead-score 1) |
| cold-start doctor | 0 errors |

**What changed since the last plan:** the heartbeat exercised the layer. Exercised went 7 → 23 and
stale 18 → 2 without any code change — the same layer, actually used. **That closes the "wired but
never exercised" gap** and reorders what remains: adoption and enforcement now matter more than
proving the layer works.

---

## 1. The AD/RG coupling — 25 RG and 66 AD records

**What it is.** The runner is built and proven on one record (`c0143ec`). `cap integrity` reports six
states and the one number that matters: **1 of 91 enforced**. The remaining 90 are `UNDECLARED` — no
`Check:` field.

**The measured triage.**

| owner | RG | AD |
|---|---|---|
| strategy | 11 | 23 |
| crm | 5 | 11 |
| logbook | 4 | 3 |
| campaigns | 3 | 7 |
| infra | 2 | 7 |
| identity | 0 | 5 |
| studio | 0 | 10 |
| **total** | **25** | **66** |

**The work, in three passes.**

**1a — the 25 RG records get a check.** That is what RG means: a bug that must not return. Each is one
function in its capability's `checks.py` plus one `Check:` line. Order: strategy (11) → crm (5) →
logbook (4) → campaigns (3) → infra (2). The module, the runner and the doctor wiring already exist,
so the marginal cost is the function.

**1b — the 66 AD records are triaged, not bound.** Most record a choice with no observable falsifier.
Each gets `Check: prose` (a declared choice) or a real check, and the report's `PROSE` count is the
honest answer. Forcing a check onto a choice produces a check that proves nothing.

**1c — records whose invariant is no longer true are retired.** Binding a dead rule manufactures a
permanent failure that trains the reader to ignore the report. A person's call, per record.

**Done test.** `cap integrity` reports `ENFORCED: 25+ of 91` and `0 unbound`; every RG record is
`HOLDS` or `VIOLATED`, never `UNDECLARED`; `capability doctor` carries the count.

**Size.** 25 checks, 66 triage decisions, some retirements. The largest remaining item.

---

## 2. The 30 dead-code files

**What it is.** 30 files name a retired layout (`state`, `tdg`, `scripts`, `swarm`, `tools`, `cron`,
`logs`, `data`), all but one in `infra` (25). The two reachable ones were fixed in `c0143ec`; **these
30 are unreachable** — no manifest service, schedule or capability invokes them.

**Why it is not a path repair.** There is nothing to repoint to: the trees they name do not exist and
have no Holon equivalent. The question per file is binary — **is this script dead (delete it) or is it
infra machinery that belongs in a split (keep it, fix it in 5f)?**

**The work.** For each of the 30: read what it does, check whether anything imports it (including
another script), then either delete it or list it as an infra-split dependency.

**Done test.** A grep over the tree for the eight dead names returns only the files listed as
infra-split dependencies, each with a reason.

**Size.** 30 file decisions. Mostly deletion.

---

## 3. `decision-log` — `effect = "write"` with nowhere to write

**What it is.** Two write targets that do not exist (`capabilities/kb/decisions`,
`capabilities/data/outcomes.jsonl`), `roots = []`, no store, and `except Exception: pass` hiding it.
**Measured: both targets still absent.**

**The decision needed (the Chair's).** Where does a decision record land? The split's answer is
`capabilities/decision-log/store/decisions/`, which makes the manifest declare a store and the grant
cover it.

**The work.** Declare the store, repoint both writes, delete the swallow, prove it by appending a
record and reading it back.

**Done test.** `cap store decision-log` resolves; a record appended through the CLI is found by
`decision-log list`; an unwritable store **fails loudly**.

**Size.** One manifest, two path constants, one `except` removed.

---

## 4. Adoption — the 50 undeclared

**What it is.** 50 first-party executables no unit declares: pioneer 28, community-loo 11,
career-pipeline 7, freelance-agency 2, opportunity-recon 1, oss-growth 1.

**What exists.** 4 drafts cover ~45 (`pioneer-research`, `community-loo-chat`, `career-apply`,
`freelance-engine`), visible in `cap graph` under `PROPOSED` and counted by the audit.

**What is missing.** The Chair's promote. After promotion the 50 drops to ~5.

**Also missing.** Pioneer's `genome`, `rdjob`, `retrain`, `smoke`, `workspace_lint` are separate from
the research family and need their own draft. And `pioneer-qf`'s two **broken symlinks** (`bin/qf`,
`bin/qf-sync` → a retired organism path) leave that desk partly dead.

**Done test.** `cap audit` reports `missing` under 10; every promoted unit has a resolving command.

**Size.** 4 promotes (Chair), 1 draft, 2 symlink repairs.

---

## 5. The split — 9 flat, 11 no tree

**The rule (unchanged).** `brick/` is the publishable code; `store/` is the instance's data; the code
resolves the store as `<brick>/../store` with an env override; the manifest declares both.

**Ordered by coupling.**

| # | tree | py | data | note |
|---|---|---|---|---|
| 5a | **lead-scan** | 1 | 26 KB | smallest possible; proves the pattern on a lead tool |
| 5b | **lead-score** | 2 | none | code-only, like outreach-mail — a brick and no store |
| 5c | **oss-growth** | 6 | 571 KB | root is a separate repo; the honest-`roots` case |
| 5d | **memory** | 0 | 1.6 MB | the kernel's own store; capability store or kernel state? |
| 5e | **telegram** | 0 | none | declaration-only |
| 5f | **infra** | 75 | 1.9 MB | the shared substrate; also carries 25 of the 30 dead files |
| 5g | **strategy** | 16 | 6.4 MB | large; the forge boundary must survive the move |
| 5h | **crm** | 26 | 9.3 MB | large; also owns the outbound gate |
| 5i | **identity** | 51 | 17.8 M | largest; the operator's own record |

**5g–5i are migrations in their own right** — one pass each, separately scheduled, not batched.

**Done test per tree.** The brick's command runs against the relocated store on real data; the store is
in the agent's writes and the brick in its reads; `cap store <slug>` resolves; every manifest root
resolves.

**Size.** 5 mechanical, 3 migrations.

---

## 6. The closure gap

**What it is.** `cap audit` reports **4 runs with no closure** since recording began. Two predate the
code; two were the script-lane hole, fixed.

**The work.** Decide whether the floor should be the migration's `applied_at` (it is ~5 hours earlier
than the code) and whether a run offering no units should count at all.

**Done test.** `cap audit --days 1` reports `0 run(s) with NO closure` on a day with runs, and stays 0
for a week.

**Size.** One query, one test.

---

## 7. The auditor's schedule

**What it is.** The auditor exists as a command and a report; it has no schedule.

**Why it is near-last.** A recurring job on a moving denominator trains the reader to ignore it. Once
§1 and §4 land, the denominator is stable.

**Done test.** `holon schedule list` shows it enabled and firing; a week of reports on disk.

**Size.** One plan, one approval.

---

## 8. The version signal

**What it is.** `units.version` exists and **0 of 25 units carry one**. `cap impact` computes a blast
radius; nothing can say *from what to what*.

**The work.** The drafts carry a `version`; promote them with one. Then the convention: a change to a
unit's services bumps its version, and `cap impact <slug>` names what the bump reaches.

**Done test.** Every promoted unit has a version; a deliberate bump shows in `cap graph --unit`.

**Size.** A convention, not code.

---

## Sequencing, and why

```
1  AD/RG coupling        largest; the infrastructure is proven, the records are the work
2  dead-code triage      30 file decisions, mostly deletion; unblocks 5f
3  decision-log           needs one Chair decision; smallest store test
4  adoption               needs the Chair's promote
5  split 5a-5f            mechanical, in coupling order
6  closure gap            one query
5  split 5g-5i            one pass each, separately scheduled
7  auditor schedule       once the denominator is stable
8  version signal         a convention
```

**The rule.** §1 is the largest and the one where the infrastructure is finished, so every hour goes
into checks rather than plumbing. §2 before §5f, because 25 of the 30 dead files are infra's and the
split should carry a clean tree.

---

## What I need from the Chair

1. **`decision-log`'s store** — where does a decision record land? (§3)
2. **The 4 promotes** — `bylaws promote <slug>` (§4)
3. **The auditor schedule's approval** — a `recurring` plan (§7)
4. **`pioneer-qf`'s broken symlinks** — repoint or remove (§4)

## What I will not do without being asked

- **Move the operator's identity records** (17.8 M) or the CRM's contact data (9.3 M) in the same pass
  as a pattern proof.
- **Retire an AD record whose invariant is dead** — a person's call, and a wrong retirement deletes a
  rule somebody still relies on.
- **Delete a dead script without reading it** — 25 of the 30 are infra's, and one may be machinery the
  split should carry.