# The remaining work: an execution plan

**Date:** 2026-11-14 · **Revision:** `bd0134c` · **Status:** proposal, nothing here is started

This is the outline for what is left after Parts I–III of `2026-11-14-the-capability-dag.md` and
the integration of platform-ops with the capability layer. It is ordered by **what unblocks what**,
not by size, and every item names its **done test** — the command whose output proves it, so none of
these can be closed by assertion.

---

## 0. Where things stand, measured

| | |
|---|---|
| units / services | 25 units, **50 services** (was 48 before the platform-ops integration) |
| edges | 6 `consumes` (all traced to real code), 56 `pool` |
| exercised | **7 of 25** units have ever been in a run's scope |
| split | **5 brick** (campaigns, logbook, outreach-mail, research-kb, studio), 9 flat, 11 no tree |
| drafts | **4**, awaiting the Chair's promote |
| audit | 7 exercised · 5 function collisions · 50 undeclared · 18 stale · 4 proposed · 4 unrecorded |
| version signal | **0 of 25** units carry a version |
| cold-start doctor | 0 errors |

**The honest summary:** the layer is *legible* (graph, audit, closure recording all work) and partly
*operable* (5 of 16 trees split, 1 of 4 adoption groups drafted). The remaining work is the other
half of operable, plus the debt the split exposed.

---

## 1. The doubled-home sweep — **do this first**

**What it is.** 31 string literals across 31 files are built as `"~//home/ishanp/holon/..."`.
`os.path.expanduser` turns `~` into `/home/ishanp` and appends the absolute path, so every one
resolves to `/home/ishanp/home/ishanp/holon/...` — a doubled home that does not exist.

**Measured:** 17 live assignment sites; **31 literals resolve to a doubled or nonexistent path and
0 resolve to anything real.** The whole class is dead.

**Why first.** It is one mechanical pattern with one correct replacement, it is the cheapest
correctness win in the tree, and every other item that touches these files would otherwise inherit
the bug. `crm/core/depth.py` is the sharpest case: three modules import it, and its
`logbook_entries` returns `[]` when the store is missing — so the CRM's relational depth silently
reads "no history" for every contact.

**The work.** One regex, one replacement, per site decided by what the path should be:

- a path into the *same* capability → the brick-relative or `$HOLON_HOME` form the split established
- a path into *another* capability → that capability's declared `store`, never a literal
- a path into the organism → it is retired; the site is dead and either repoints or is deleted

**Done test.** `grep -rn '~//home/ishanp' --include="*.py" capabilities/` returns nothing, and
`crm/core/depth.py` imports and returns rows against the real logbook store.

**Size.** 31 literals, 31 files. No schema change. No new abstraction.

**Executed 2026-11-14, in two layers.**

*Layer 1 — the doubled home.* 43 occurrences across 30 files, all `~//home/ishanp` → `/home/ishanp`.
Mechanical, and the whole class was dead: 0 of 31 literals resolved to anything real.

*Layer 2 — the retired layout, which layer 1 exposed.* The migration had rewritten the ROOT and not
the LAYOUT, so 41 paths kept the organism's pool names under the Holon root. A mapping table applied
to 23 files (34 replacements): `foundations/relationship-crm` → `capabilities/crm` (5),
`foundations/flight-ledger` → `capabilities/logbook` (1), `foundations/platform-infra` →
`capabilities/infra` (16), `foundations/content-campaigns` → `capabilities/campaigns`,
`relationship-intel` → `capabilities/crm` (3), `compass` → `capabilities/strategy` (3), and
`mcp-venv` → `/home/ishanp/organism/mcp-venv` (6) — the venv is shared and lives in the organism.
41 unresolved paths became 28.

**What layer 2 found that neither layer was looking for.** `crm/core/depth.py` now resolves the
logbook store, and the store opens — but `logbook_entries()` returns **0 for every contact**, because
all **398 relational entries carry `contact_ref = None`**. The relational channel was migrated
without its contact references, so the CRM's depth join has nothing to join against. The path was the
first of two defects on that seam; this is the second, and it is a data-population question rather
than a code one.

**The 28 that remain** are organism-only machinery with no Holon capability equivalent:
`$HOLON_HOME/{scripts,state,tdg,swarm/task-grid,tools/invariants,cron,logs,skills,data,.tmp-reddit,browser}`
— plus three that are `infra`'s own data (`capabilities/infra/{data/error-patterns,data/mcp-units,
skills/fixer-agent}`) and belong to the infra split (5f). The first group needs a ruling: each is
either dead (delete the site) or a store that no capability has claimed.

**Verified after.** 148 tests pass (the two failures are the pre-existing DeptSecrets and the setup
test, which passes in isolation and in its class); crm, logbook, strategy and campaigns all run their
own entry points; `cap audit` is unchanged.

---

## 2. `decision-log` — a write service with nowhere to write

**What it is.** `effect = "write"`, `roots = []`, and two write targets that do not exist:
`capabilities/kb/decisions` and `capabilities/data/outcomes.jsonl`. The failure is swallowed by
`except Exception: pass`.

**Why it blocks.** A capability whose whole job is to append a decision record cannot append one,
and nothing reports it. It is also the smallest possible test of the store pattern on a tree that
has never been split.

**The decision it needs (the Chair's, not mine).** Where does a decision record land? The split's
answer is `capabilities/decision-log/store/decisions/`, which makes the manifest declare a store and
the grant cover it. The alternative — that decisions belong in the logbook — would make this unit a
façade over another capability's store, which is the thing §1 of the audit argued against.

**The work.** Declare `store`, repoint both writes, delete the swallow (let a write failure be a
failure), and prove it by appending a record and reading it back.

**Done test.** `holon cap store decision-log` resolves; a record appended through the CLI is found
by `decision-log list`; a deliberately unwritable store **fails loudly**.

**Size.** One manifest, two path constants, one `except` removed.

---

## 3. The store grant for the 26 write services

**What it is.** The grant mechanism landed with the logbook split: a pooled capability's `store/` is
in the agent's **writes**, its brick in its **reads**. It is gated on the store existing, so it is
inert for every capability that has not split.

**Why it matters.** 26 services declare `effect = "write"`. Five capabilities have a store; the rest
either have no data or have not moved it. Until the split reaches them, their write services are
declared but cannot write.

**The work.** This is not a code item — it is the *consequence* of §5. The code is done. What
remains is to split the trees that hold data, in the order §5 sets.

**Done test.** For every unit declaring a `store`, `holon cap store <slug>` resolves and the path is
in the agent's write reach; for every `effect = "write"` service whose unit has no store, the audit
names it.

**Size.** No new code.

---

## 4. Close the closure-recording gap

**What it is.** `cap audit` reports **4 runs with no closure recorded** since recording began at
01:42. Two predate the code; two were the script-lane hole, now fixed. The check works and will keep
reporting until the window passes.

**Why it is on the list.** It is the auditor's only self-check, and a permanent non-zero trains the
reader to ignore it — the same failure mode as the stale check that could never fire.

**The work.** Decide whether the floor should move (recording began when the code *landed*, not when
the migration applied — the migration is the wrong floor by ~5 hours) and whether a run with no
offered units should count at all.

**Done test.** `cap audit --days 1` reports `0 run(s) with NO closure` on a day with runs, and the
number stays 0 for a week.

**Size.** One query change, one test.

---

## 5. The brick/store split, remaining trees

**The rule (unchanged).** `brick/` is the publishable code; `store/` is the instance's data; the code
resolves the store as `<brick>/../store` with an env override for a fixture; the manifest declares
both.

**Ordered by coupling, not size** — the same rule the first five followed:

| # | tree | py | data | why here |
|---|---|---|---|---|
| 5a | **lead-scan** | 1 | 1 file, 26 KB | smallest possible; proves the pattern on a lead tool |
| 5b | **lead-score** | 2 | none | code-only, like outreach-mail — a brick and no store |
| 5c | **oss-growth** | 6 | 60 files, 571 KB | root is outside `capabilities/` (a separate repo) — the honest-`roots` case |
| 5d | **memory** | 0 | 1 db, 1.6 MB | the kernel's own store; the split decides whether it is a capability store or kernel state |
| 5e | **telegram** | 0 | none | declaration-only; a brick would hold nothing |
| 5f | **infra** | 75 | 193 files, 1.9 MB | the shared substrate; widest blast radius of the small trees |
| 5g | **strategy** | 16 | 1,627 files, 6.4 MB | large; the forge boundary (operator's kanban) must survive the move |
| 5h | **crm** | 26 | 2,760 files, 9.3 MB | large; also owns the outbound gate, so a break stops all send |
| 5i | **identity** | 51 | 3,810 files, 17.8 M | largest; the operator's own record |

**The rule for 5g–5i.** These three are migrations in their own right, not pattern applications.
Each gets its own pass, its own before/after measurement, and its own verification — and each is
scheduled separately rather than batched.

**Done test per tree.** The brick's own command runs against the relocated store on real data; the
store is in the agent's writes and the brick in its reads; `cap graph --unit <slug>` shows the
declared store; every manifest root resolves.

**Size.** 5 mechanical, 3 migrations.

---

## 6. Adoption — the 50 undeclared

**What it is.** 50 first-party executables run by departments that no unit declares: pioneer 28,
community-loo 11, career-pipeline 7, freelance-agency 2, opportunity-recon 1, oss-growth 1.

**What exists.** 4 drafts cover ~45 of them (`pioneer-research`, `community-loo-chat`,
`career-apply`, `freelance-engine`), each naming a real entry point. They are visible in the graph
under `PROPOSED` and counted by the audit.

**What is missing.** The Chair's promote — an employee-side act I cannot perform. After promotion the
50 drops to ~5 and the audit's `missing` question is nearly answered.

**Also missing:** the remaining ~5 (pioneer's `genome`, `rdjob`, `retrain`, `smoke`, `workspace_lint`
are separate concerns from the research family), and `pioneer-qf`'s two **broken symlinks**
(`bin/qf`, `bin/qf-sync` → a retired organism path), which make that desk partly dead.

**Done test.** `cap audit` reports `missing` under 10; every promoted unit has a resolving command.

**Size.** 4 promotes (Chair), 1 draft for the remainder, 2 symlink repairs.

---

## 7. The auditor's schedule

**What it is.** The auditor exists as a command (`cap audit`) and as a report. It has no schedule.

**Why it is last.** A recurring job on an incomplete layer reports a number nobody can act on. Once
§5 and §6 land, the report has a stable denominator and a schedule makes sense.

**The work.** A `recurring` plan approved with `--recurring` — the Chair's approval, not a code
change. The plan should name what the report is *for*: the four questions, ranked, with the count
inline.

**Done test.** `holon schedule list` shows the audit plan enabled and firing; a week of reports
exists on disk.

**Size.** One plan, one approval.

---

## 8. The version signal

**What it is.** `units.version` exists and **0 of 25 units carry one**. `cap impact` computes a blast
radius but nothing can say *from what to what*.

**Why it is not urgent.** The blast radius is the useful half and it works. The version is the other
half, and it only matters once a capability actually changes.

**The work.** The drafts carry a `version`; promote them with one. Then the convention: a change to
a unit's *services* bumps its version, and `cap impact <slug>` names the units the bump reaches.

**Done test.** Every promoted unit has a version; a deliberate bump shows in `cap graph --unit`.

**Size.** A convention, not code.

---

## Sequencing, and why

```
1  doubled-home sweep        mechanical, unblocks everything that touches those files
2  decision-log              smallest store test; needs one Chair decision
3  (grant — no code)         consequence of 5
4  closure gap               one query, keeps the auditor honest
5  split 5a–5f               mechanical, in coupling order
6  adoption                  needs the Chair's promote
5  split 5g–5i               one pass each, scheduled separately
7  auditor schedule          last, once the denominator is stable
8  version signal            a convention, applied at promote
```

**The rule.** Correctness before completeness: §1 is a live silent failure and goes first. §5a–5f
before §6, because a brick that cannot find its store cannot be adopted safely. §7 last, because a
recurring report on a moving denominator trains the reader to ignore it.

---

## What I need from the Chair

1. **`decision-log`'s store** — where does a decision record land? (§2)
2. **The 4 promotes** — `bylaws promote <slug>` for each draft (§6)
3. **The auditor schedule's approval** — a `recurring` plan (§7)
4. **A ruling on `pioneer-qf`'s broken symlinks** — repoint or remove (§6)

## What I will not do without being asked

- **Move the operator's identity records** (`identity`, 17.8 M) or the CRM's contact data
  (9.3 M) — §5i and §5h are the operator's own data, and a migration is not a change to make in the
  same pass as a pattern proof.
- **Change the `function` taxonomy** — the 5 collisions are candidates for a human to rule on, not a
  verdict a script should reach.
- **Fold the three command families** (`cap`, `capability`, `bylaws`) into one — it is a real
  redundancy, but it breaks every caller and the reference page, and it is not blocking anything.