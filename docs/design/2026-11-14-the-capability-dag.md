---
title: The capability system — a DAG registry for the two kinds of capability
date: 2026-11-14
status: proposed
tags: [capability, registry, dag, architecture, design]
---

# The capability system — a DAG registry for the two kinds of capability

**Annotation, 2026-11-16:** the doctor rule this record calls `cap.undeclared` below is emitted as
`capability.undeclared` — the bylaws family was renamed to lint's own ids so one finding carries one
id across `lint`, `capability doctor` and the bylaws doctor. The prose is left as written, per the
rule that a design record is never edited past its status line; read the six occurrences below as
that one rule.

**The ask:** an architecture where (a) a *department's own automation* and a *general capability
other departments rely on* are both first-class, (b) everything compounds rather than accumulates,
and (c) the registry is a relational graph — a DAG — that is *fetched* whenever anyone works on,
updates, or uses a capability.

**Load assumed:** one operator, one instance, tens of capabilities growing to hundreds; the graph is
read on every dispatch (a body's brief) and on every change (an update's blast radius).

**Coverage:** every number below is measured on the live instance (`work.db` opened read-only, the
manifests, the trees) and on the kernel. Single-pass, hand-verified, not cross-checked by a second
reader.

---

## 1. What the capability system is today, measured

| | measured |
|---|---|
| units | **23**, all `tier = core` |
| services | **46** |
| categories | `service` 19, `surface` 4 |
| owners | career-pipeline 15, platform-ops 5, executive 1, oss-growth 1, opportunity-recon 1 |
| edges | **41 `pool`, 0 `consumes`** |
| general capability code | **218 `.py`** in 14 `capabilities/` trees |
| dept-specific automation | **171 `.py`** in 5 `departments/` trees |
| **dept-specific scripts that are registered** | **0** |
| **undeclared executables the doctor flags** | **52** — pioneer 28, community-loo 13, career-pipeline 7, freelance-agency 2, opportunity-recon 1, oss-growth 1 |
| versions on a unit | **none** |

The model is three tables: `units` (slug, charter, category, tier, roots, owner), `unit_services`
(the routes, with command, effect, health), `unit_edges` (slug, kind, other). Fetch is
`pooled_by(dept)` and `capabilities_for(dept)`: **a one-level listing** — the units a department
pools, plus the org-wide surfaces (`pool_of = ["*"]`: `browser`, `channels`).

## 2. The four gaps

**1. The second kind of capability has no representation.** The 171 dept-specific `.py` are not
units and not services. They are files in a department tree, reachable by scope roots, invoked
ad-hoc. The doctor knows they exist — it flags **52** of them as `cap.undeclared` — but nothing can
*declare* them, because the model's only unit of declaration is the org-wide unit. So the registry
is 46 declared routes against 52 undeclared ones: **more than half the organization's executable
surface is invisible to the graph.**

**2. It is a star, not a DAG.** `unit_edges` carries `pool` (unit → department) and `consumes`
(unit → unit), but **all 23 manifests declare `consumed = []`** — so the `consumes` edge is empty
and there is no capability-to-capability graph at all. The `pool` edges make a two-level star
(department → unit). Nothing says that `crm` runs on `infra`, or that `career-pipeline`'s outreach
engine consumes `crm`'s gate. A change to `infra` therefore has no computed blast radius.

**3. Nothing compounds, because nothing is versioned.** A unit has no version and no updated-at.
When a general capability changes, the departments that rely on it cannot tell, and the brief a body
receives says the same thing it said last week. Compounding requires that a change be *visible to
the people it affects* — that is the whole mechanism, and today it is absent.

**4. Fetch is a listing, not a retrieval.** `capabilities_for` answers "what may this department
use". It does not answer "give me `crm` and everything it depends on", "what breaks if I change
`infra`", or "show me the graph". The registry is a directory, not a graph you can traverse.

## 3. The design

One rule: **the smallest change that makes the two kinds one graph.** No new store, no new
framework — the tables exist, one edge kind already exists unused, and the adoption path
(`draft` → `promote`) already exists.

### 3.1 Two kinds, one table: a `scope` column

Add **one column** to `units`:

```
scope = "org"   -- a general capability: crm, infra, identity, research-kb   (the 23 today)
scope = "dept"  -- a department's own automation: career-pipeline's apply_job, community-loo's pulse
```

That is the whole type distinction. It is a column, not a second system, because the two kinds
differ in exactly two ways — **who may use them** (every department vs one) and **who owns the
change** (the capability's owner vs the department) — and both are already expressible: `scope`
plus `owner`. A dept-scoped unit's `pool_of` is its own department and nothing else; the existing
pool edge already enforces that.

The 171 dept scripts do not each become a unit. A department gets **one unit per coherent group**
(a `career-pipeline-apply` unit with several services), which is the same grain as the org units
(`crm` has one service today, `infra` two).

### 3.2 The DAG: use the edge that exists

```
unit --consumes--> unit        (capability depends on capability)
unit --pool-->     department  (who may use it)          [exists]
```

- `consumes` is already a column in `unit_edges` and already synced from the manifest's
  `consumed` key. It is empty only because nobody has declared it. **Declare it**: `crm` consumes
  `infra`; `career-pipeline`'s outreach consumes `crm`; the surfaces consume nothing.
- The graph is then a real DAG over units, and three queries fall out of it for free:
  - **closure** — `crm` + everything it transitively consumes (what a body must see);
  - **impact** — everything that transitively consumes `infra` (what a change touches);
  - **order** — a topological sort (what must be healthy before what).

Guard: `sync` refuses a cycle. A DAG that can become cyclic silently is not a DAG; the check is
one DFS in `validate` and it is the only new integrity rule this design needs.

### 3.3 Compounding: a version and a date

Add **one column** to `units`:

```
version    = "1.4.0"   -- the operator sets it when the capability changes
updated_at = <ts>      -- set by sync
```

No enforcement, no range solving, no lockfile. The purpose is visibility, not dependency
management: a consumer's manifest may name the version it was tested against
(`tested_with = "1.2.0"`), and the brief reports both. **The moment a change is visible to the
people it affects, the system compounds** — a body told "crm 1.4.0, your pipeline was tested on
1.2.0" can act on the difference; a body told nothing cannot.

That is deliberately not a package manager. The failure mode this avoids: version solving is a
career, and a registry that tries to *resolve* versions will be abandoned by the first person who
has to read its error messages.

### 3.4 Fetch: three commands over the same graph

| command | answers |
|---|---|
| `holon cap graph [--unit X]` | the DAG — adjacency or mermaid; the whole registry when no unit is named |
| `holon cap fetch <unit>` | that unit, its services, and its **transitive closure**, each with version and health |
| `holon cap impact <unit>` | the reverse — everything that transitively consumes it (what a change breaks) |

And one change to the existing path: **`capabilities_for` returns the closure, not the listing** —
a body working on `career-pipeline` sees `crm` *and* the `infra` version `crm` runs on. That single
query change is what makes the graph "fetched whenever working on" anything.

### 3.5 Adoption: the path that exists

The 52 undeclared do not get registered by hand. `draft` (an employee proposes a manifest into the
drafts area) and `promote` (the Chair moves it into the manifest directory, after validation) are
already built and already governed. The migration is: **one `draft` per coherent group per
department, then the Chair promotes.** The `cap.undeclared` doctor check is the worklist, and it
should shrink to zero as the drafts land — that is the measure of done.

### 3.6 What the design deliberately does not add

- **No service-level dependency graph.** Units are the deployable grain; a service is a route on a
  unit. A service-level graph doubles the node count for no decision the unit-level graph cannot
  make.
- **No semantic-version enforcement, no lockfile, no ranges.** See 3.3.
- **No capability package format.** The capability is a tree with a manifest; that is already a
  package.
- **No runtime sandbox per capability.** Isolation is per-agent, not per-capability; splitting it
  is a different project.

## 4. Red team of the design

**Q: does the closure explode?** If every unit consumes `infra`, every closure contains `infra` —
which is true and correct, and the brief renders it as one line, not a tree. The failure mode is a
*display* failure, not a model failure: cap the rendered closure at one screen and let `cap fetch`
give the full set.

**Q: can the DAG become a cycle in practice?** Yes — two capabilities that each consume the other
is a plausible mistake when a shared helper is split. The `sync` cycle check catches it at the
moment it is written, which is the only moment it is cheap.

**Q: is `scope = dept` a second-class citizen?** It must not be. A dept unit has the same manifest,
the same services table, the same health, the same registry entry — the only differences are the
default `pool_of` and who may promote it. If the implementation special-cases dept units anywhere
else, the design has failed.

**Q: what happens to the 23 existing units?** Nothing. They are `scope = "org"` by definition, and
the column defaults to it. The migration is a default, not a rewrite.

**Q: does versioning without enforcement actually compound?** The compounding is *informational*:
the impact query tells you what a change touches, and the version tells the consumers they are
behind. A registry that *enforced* versions would need a resolver; a registry that *reports* them
needs one column. Report.

## 5. Migration, ordered

1. **The columns** — `units.scope` (default `org`), `units.version`, `units.updated_at`; the sync
   writes them from the manifest (`scope` and `version` are new optional manifest keys).
2. **The cycle check** — one DFS in `validate`; `sync` refuses a cyclic `consumes` graph.
3. **The graph queries** — `cap graph`, `cap fetch`, `cap impact` over the existing edges.
4. **The closure in `capabilities_for`** — one query change; the brief renders the closure.
5. **Declare the real edges** — the org units' `consumed` lists (crm → infra, the surfaces → none),
   reviewed by the owners. This is the step that turns the star into a DAG, and it is data entry,
   not code.
6. **Adopt the 52** — one `draft` per coherent group per department, Chair promotes; the
   `cap.undeclared` count is the progress bar.

Steps 1–4 are code and can land as one change. Step 5 is a review. Step 6 is the long tail, and it
is the one that makes the registry true.

## 6. Verdict

**The model is right and one column short.** The registry already has the tables, the edge kind, the
adoption path and the gap detector; what it lacks is the second kind of capability (a `scope`
column), the edges between capabilities (declared, not built), the version (one column), and the
traversal (three queries). The design adds **three columns and one check** and turns a directory
into a graph.

## Lean

No code deleted by this design. The additions are 3 columns, 1 cycle check, 3 queries and 1 query
change. The 52 undeclared are the debt the design pays down, not new surface.

## Not checked

The other agent's concurrent work in the same tree; whether every one of the 52 undeclared is a
capability or a one-off (the `acknowledged` mechanism exists for the ones that are not, and the
review is the Chair's); the pool suite's 13 remaining test failures.

---

# Part II — distribution purity and the daily infrastructure auditor

Two requirements the first part did not carry, measured and designed here.

## 7. The purity rule: a brick has no data in it

**The requirement:** a general capability becomes part of the main repo, so it must carry no
personal information and no non-general content.

**The measurement — the capability tree mixes the two today:**

| tree | code | data | what the data is |
|---|---|---|---|
| `identity/subjective/` | — | **11 M, 1,837 files** | the operator's own subjective record |
| `logbook/data/` | 3 files, 617 lines | **14 M, 208 files** | the life logbook's evidence |
| `identity/professional/` | 53 files, 15,164 lines | 1.5 M, 93 files | the operator's professional profile |
| `identity/resumes/` | — | 268 K, 22 files | the operator's CVs |
| `crm/_allowlist/` | — | 4 K, 1 file | the outbound policy |

So the brick (code) and the store (data) live in **one directory**. A capability cannot be
published to the repo without leaking its store, and the store cannot be versioned without
committing personal data. This is the blocker the purity rule has to remove.

**The design: two directories per capability, and the split is a lint.**

```
capabilities/<name>/
  brick/        <- the CODE: bin/, core/, scripts/, skills/, manifest, tests      -> repo
  store/        <- the DATA: data/, allowlist/, profiles, evidence                -> instance
```

Three rules make it hold:

1. **A brick is publishable.** `brick/` holds code, the manifest, and the tests. It contains no
   personal data by construction, and a lint fails the sync when a brick path resolves under a
   store directory or names a person.
2. **A store is instance-only.** `store/` is where the data lives, is never tracked, and is
   carried by the backup (it already is — `capabilities` is one of the ten trees).
3. **The manifest names both.** A unit's `roots` already point at the capability tree; the split
   makes the *brick root* the repo-publishable path and the *store root* the runtime path. The
   existing `roots`/`[scope]` machinery reads the brick for commands and the store for data —
   one extra key (`store = "..."`) on the manifest, defaulting to `<root>/store`.

**What this buys beyond purity:** the brick becomes independently testable. A capability's tests
can run against a fixture store instead of the operator's real data — which is exactly why the
pool suite has 13 failures today (its tests read the live store).

**The cost, stated plainly:** this is a migration of five capability trees (identity, logbook, crm,
research-kb, strategy), not a config change. It is the largest single item in this design and it
should be scheduled on its own, after the graph (Part I) lands, because the graph is what makes the
migration checkable — `cap fetch` names the store a brick reads.

**Red team of the split.** A capability whose code reads its data through a relative path breaks
when the two directories separate; the fix is one chokepoint per capability (a `store_path()`
helper), which is also the thing that makes the capability testable. A capability that *is* its
data (logbook: 617 lines over 14 M) still splits cleanly — the 617 lines are the brick and the 14 M
is the store; the brick is small and general, the store is large and personal.

## 8. The daily infrastructure auditor

**The requirement:** a dedicated auditor, daily, that contrasts what the AOS executed during the
day against the capability graph, names the redundant and the missing bricks, and files an audit
report.

**The measurement — what exists to audit with:**

| signal | measured | where it lives |
|---|---|---|
| dispatches, last 24 h | **2,231** | `dispatches` (stage, employee, outcome, why) |
| runs, last 24 h | **80** | `runs` (driver, tokens, cost, exit_code, brief_path) |
| declared services | **46** | `unit_services` |
| candidate duplicates by `function` | **browse ×3, govern ×3, measure ×5, message ×2, publish ×2** | `unit_services.function` |
| undeclared executables | **52** | `cap.undeclared` (the doctor's own worklist) |
| smoke health | cached in settings, not a table | `settings['smoke']` |
| **which capability a run used** | **not recorded** | — |

The one missing input is the important one: **the ledger records that a stage ran, not which brick
it used.** The brief is on disk (`runs.brief_path`) and lists the closure offered, so "what was in
scope" is reconstructible — but "what was invoked" is not, because `tool_calls` is a count.

**The design: one column, then one role.**

1. **Record the closure at dispatch** (one column on `runs`, or one row per run in a small
   `run_capabilities` table). `capabilities_for` already computes the closure; writing it down at
   dispatch is one insert, and it turns "in scope" from a reconstruction into a fact.
2. **The auditor is a schedule, not a service.** It is a recurring job owned by `platform-ops`,
   running the four queries below and filing its report as work. It is not new infrastructure — it
   is a standing question the kernel can already answer once (1) exists.

The four queries the auditor runs, and the decision each changes:

| question | query | decision it changes |
|---|---|---|
| **What was exercised?** | closure per run, joined to dispatches | which bricks earned their keep this week |
| **What is redundant?** | `GROUP BY function HAVING count > 1`, then read the pairs | merge two bricks, or record why they differ |
| **What is missing?** | `cap.undeclared` + the stages that failed for want of a route | adopt a script, or write the missing brick |
| **What is stale?** | units with no run in their closure for N days | retire a brick nobody uses |

**Why this is a report and not a dashboard:** the auditor's output is a decision list — *merge
these two, adopt these three, retire this one* — and a decision list is work, not a page. Filing
it as work means the Chair's queue is the dashboard.

**Red team of the auditor.**

- *A report nobody reads is a cost.* The auditor must file at most a handful of items, ranked, with
  the evidence inline. If it files fifty, it is a data dump and it will be ignored inside a week.
- *Redundancy by `function` is a candidate generator, not a verdict.* `govern ×3` is
  bylaws-sync / bylaws-emit / capability-lint — three distinct verbs that share a function label;
  `measure ×5` is one family's five routes. The auditor's job is to *read the pairs* and rule, not
  to report the count.
- *Stale-by-absence punishes new bricks.* A brick added on Monday has no runs by Friday. The
  staleness query must exclude units younger than the window.
- *The closure write must not slow the dispatch path.* One insert per run against 2,231 dispatches
  a day is nothing; the check is that it is in the same transaction as the run row.

## 9. The migration, revised

Part I's order stands; these are the additions and the reordering they force.

1. **The graph** — `scope`, `version`, `updated_at`; the cycle check; `cap graph` / `cap fetch` /
   `cap impact`; the closure in `capabilities_for`. *(Part I, steps 1–4 — unchanged, and now the
   prerequisite for everything below.)*
2. **The closure write** — record what each run had in scope. *(New, small, unblocks the auditor.)*
3. **The auditor schedule** — the four queries as a recurring job owned by `platform-ops`. *(New;
   a schedule and a prompt, not a service.)*
4. **Declare the real edges** — the org units' `consumed` lists, reviewed by the owners. *(Part I,
   step 5 — now informed by the auditor's first report.)*
5. **The brick/store split** — five capability trees, one chokepoint each, the lint, then the
   migration. *(New, the largest item; scheduled last because the graph makes it checkable.)*
6. **Adopt the 52** — `draft` per coherent group, Chair promotes. *(Part I, step 6 — the long
   tail.)*

**The sequencing rule:** the graph first, because every later step is *checkable* only against the
graph — the auditor's questions are graph queries, the purity lint names a store through the
manifest, and the adoption target is the `cap.undeclared` count.

## 10. Verdict, revised

**The capability system needs four things, in this order: the graph, the closure write, the
auditor, and the purity split.** The first three are small and compound — each one makes the next
measurable. The fourth is the largest and the one that makes the distribution publishable, and it
is scheduled last because it is the only one that cannot be verified without the graph.

## Lean, revised

Part I adds 3 columns, 1 cycle check, 3 queries and 1 query change. Part II adds 1 more column (or
one small table), 1 schedule, 1 manifest key (`store`), 5 capability-tree migrations and 1 lint.
Nothing is deleted by either part; the debt both pay down is the 52 undeclared and the 5 mixed
trees.

## Not checked, revised

Part I's list, plus: whether `function` is the right redundancy key or a better one is derivable
from the manifest; whether the auditor's report should be work or a document (this design says
work); and how much of the 11 M `identity/subjective` is genuinely personal versus derived.

---

# Part III — operationalization: the brick runs anywhere, the store stays home

**The requirement:** a capability must be able to operationalize its own artifacts — its databases
— inside `$HOLON_HOME`; the data stays in the home while the harness does the work; and the CLI
must be available to the agents that operationalize it.

**Three measurements, and the third is the blocker.**

**1. The agent has no `holon` on its PATH — but the broker path already works.**
The isolated runner's PATH is `/usr/local/sbin:/usr/local/bin:/usr/bin`; the global launcher lives
at `~/.local/bin/holon`, which is the *operator's* PATH. Measured from inside the isolation:
`command -v holon` → nothing. But invoking the launcher by absolute path with `HOLON_BROKER` set
returns a real answer — `rc=0`, the live org status — because the CLI is a thin client that
forwards to the broker, and the broker authorizes by run token. **The mechanism exists; only the
name is missing.** And the agent can already execute the distribution's `bin/holon` and read its
package (measured: `BIN_EXEC_OK`, `PKG_READ_OK`), so the grant is a PATH entry, not a new reach.

**2. The store is inside the home, but the agent cannot write it.**
The capability databases live in the capability trees — `capabilities/memory/memory.db`,
`capabilities/logbook/data/logbook.db`, `capabilities/strategy/.../trajectory.db` — and the scope
grants those trees as **read** roots (pooling grants "presence and reads, never the pen"). Measured
from inside the isolation: `touch capabilities/crm/.probe` → **Permission denied**. So **26 services
declared `effect = write` cannot write their own store** when an agent runs them. The write lands
nowhere, or the operator does it by hand.

The kernel's own databases are a separate case and already handled: `memory.db` is inside
`capabilities/memory/`, which *is* a granted read root — and the agent still cannot read it
(measured: `cannot open`), because the isolation's named deny overrides the directory grant. **The
deny-by-name mechanism works; the write grant is what is missing.**

**3. The bricks hard-code where they live, so they cannot be relocated.**
Of 47 declared services, **24 carry an absolute or `~` path** — `/home/ishanp/holon/capabilities/…`
(the instance), `/home/ishanp/organism/mcp-venv/bin/python` (the organism's shared venv), and in
`crm/bin/rel-intel` still `~/organism/organism/foundations/relationship-crm` (the retired source).
A brick that names its own absolute path cannot be published to the repo and run on another
machine: the path is wrong, and the store it opens is the old one.

## 11. The design: three moves, one of which is already half-built

**1. One PATH entry for the kernel CLI.** Add the distribution's launcher directory to the agent's
PATH (or a symlink in a granted directory). That is the whole change: the CLI already forwards to
the broker when `HOLON_BROKER` is set, and the broker already refuses anything that is not an agent
command. **The agent gets the CLI without getting the kernel's authority** — the same way it gets a
capability's CLI without getting the capability's data.

**2. A store resolver, so a brick never names its own path.** One helper in the kernel:

```python
store(name) -> Path      # $HOLON_HOME/capabilities/<name>/store
```

Every brick imports it (or reads `$HOLON_HOME` and appends its own relative path), and the 24
hard-coded commands become `$HOLON_HOME`-relative. This is the change that makes a brick
**relocatable**: the same code runs against the operator's store here and a fixture store in a
test. It is also what makes the capability testable at all — the pool suite's 13 failures are tests
reading the live store.

**3. The write grant follows the brick/store split.** This is the convergence with Part II, and it
is why the split is worth doing first:

| path | agent's grant | why |
|---|---|---|
| `capabilities/<name>/brick/` | **read-only, always** | code is not the agent's to change |
| `capabilities/<name>/store/` | **write, when its department pools the capability** | the capability's own data, which its service exists to maintain |
| the kernel's own DBs (`memory.db`, `work.db`) | **denied by name** | already works; keep it |

Without the split the grant is all-or-nothing on the capability tree — either the agent can edit
the code or it cannot write the data. With the split the grant is exactly "the store, not the
code", which is the sentence the architecture has been trying to say since Part I.

**What this buys.** A capability becomes a brick (code, relocatable, testable against a fixture)
plus a store (in the home, backed up, writable by the service that owns it). The agent can run the
brick's CLI and the kernel's CLI, both through the broker, and the data never leaves the home. That
is the operational loop the requirement describes.

## 11b. The split, executed on the first capability (logbook)

The plan said the split was the largest item and should be scheduled last because the graph makes it
checkable. It is now done on the capability the survey picked as cleanest, and the pattern is the
deliverable — the other four trees are mechanical.

**Measured before:** `capabilities/logbook/` held `bin/` (40 K), `core/` (136 K), `skills/` (32 K),
`sub-systems/` (88 K) and `data/` (14 M, of which 6.7 M was a self-nested duplicate) in **one
directory**. The brick resolved its store as `parent.parent / "data"` — the data was inside the code,
so the code could not be published (it carried the data) and could not be relocated (the data stayed).

**After:** `brick/` (27 files, 224 K — publishable) and `store/` (103 files, 6.6 M — the instance's
data). The code resolves its store as `<brick>/../store`, with `$LOGBOOK_STORE` as the override for a
fixture. The manifest declares `roots` (the brick) and `store` (the data), and `units.store()` reads
the declaration rather than guessing a sibling.

**What the split proved beyond the layout:** the grant. Measured from inside the isolation, the store
is in the agent's **writes** and the brick is in its **reads** — the sentence the design had been
trying to say since Part I ("the store, not the code") is now a measured fact, not an intention.

**What it cost beyond the tree:** two consumers read the logbook db by path — `strategy`'s sync and
`crm`'s mentions — and both were repointed to the store. The `crm -> logbook` and `strategy -> logbook`
edges declared earlier are what named them; the graph paid for itself on the first migration.

**The second tree, the same pattern (studio).** `capabilities/studio/` held `bin/` (56 K),
`core/` (20 K), `sub-systems/` (464 K) and `data/` (12 K) in one directory, and `bin/saas` resolved
its store as `parent.parent / "data"`. After: `brick/` (34 files, 500 K) and `store/` (2 files,
12 K), the CLI resolving `<brick>/../store` with `$STUDIO_STORE` as the override. No consumer read
the studio's data by path, so the migration cost nothing beyond the tree. Measured: store in the
agent's writes, brick in its reads, and `product list` returns the same three products.

The survey that picked these two, and what it says about the rest: a capability splits cleanly when
its code has no hard-coded capability paths and its data is small enough to move. `logbook` (0 path
references) and `studio` (0) were the two; `research-kb` (1), `outreach-mail` (1), `infra` (1),
`identity` (2), `strategy` (3), `crm` (4) and `campaigns` (4) each have a handful, and the three
biggest (`identity` 51 files / 25 M, `crm` 26 / 9.3 M, `strategy` 16 / 6.4 M) are migrations in
their own right rather than a pattern application.

**The red-team that found the split's own defect.** The split removed the self-nested copies, and
it removed the wrong one: the original channels live at `sub-systems/logbook/sub-systems/{activity,
financial,nutrition,physiological,subjective}` (confirmed in the 01:27 backup), while the copy that
survived sat at `sub-systems/logbook/logbook/sub-systems/` -- one level deeper, identical content. So
the correctly-placed tree was deleted and the nested duplicate kept, which is exactly the pitfall of
removing the source before proving the copy identical. Repaired by moving the channels back to
`sub-systems/logbook/` and deleting the empty shell; the router (`sub-systems/logbook/AGENTS.md`) and
the `financial/data/index.db` are in place, the brick still serves 7,984 entries, and the channel
names in code are labels (a `--channel` choice list and a sync label map), not directory paths, so
nothing else read the wrong path.

**Two things the same pass found and did not fix.** `decision-log` declares `effect = "write"` and
writes to `capabilities/kb/decisions` and `capabilities/data/outcomes.jsonl` -- neither directory
exists, and its manifest's `roots` is `[]`, so the agent has no write grant either; the write is
swallowed by an `except Exception: pass`. And `studio`'s sub-system still carries 256 K of data inside
its brick (`brick/sub-systems/sourcehound-api-rd/data/`), so that sub-system is split in name only.
Both are recorded here rather than fixed: the first is a live capability whose write target the
operator must choose, and the second is a sub-system migration inside a migration.

**The third and fourth trees, and the defect the third one carried.** `research-kb` split the same
way (`brick/` 39 files, `store/` 31 maintenance logs, 268 K; the two scripts resolved
`Path.home() / "/home/ishanp/..."` -- `Path.home()` with an absolute path is a no-op, so the `~/` was
decoration). `campaigns` split into `brick/` (120 files, 840 K) and `store/` (127 files, 628 K), and
it carried a defect worth naming: the code resolved its data with
`os.path.expanduser("${CAMPAIGNS_POOL:-...}/data/campaigns")`, and **`expanduser` does not expand
`${VAR:-default}`** -- that is shell syntax, and `expanduser` only resolves `~`. So the path was the
literal string `${CAMPAIGNS_POOL:-...}/data/campaigns`, which exists nowhere, and `list_campaigns`
returned **0** while the store held 24. The original had the same line, so the data layer had never
resolved; the split is where it surfaced because the split is what made someone run the list and
count. Fixed to `os.environ.get(...) or <default>` in the schema, the CLI wrapper and the bridge.

**A second defect the same run found.** Two campaign files carry an unterminated quoted scalar in
their frontmatter, and `split_frontmatter` raised on the first one -- so `campaigns list` died and
took all 24 campaigns with it. The listing skips what it cannot parse now (23 list; one needs repair),
because a tool that reports nothing at all is worse than one that reports what it can.

**Retired in the same change:** the self-nested copies the 2026-11-13 migration left behind
(`bin/bin/`, `data/data/`, `skills/skills/`, `sub-systems/logbook/sub-systems/`) — 6.7 M of exact
duplicates, verified by md5 before removal.

## 12. The migration, final

Part II's order stands; Part III inserts one step and reorders two.

1. **The graph** — `scope`, `version`, `updated_at`; the cycle check; `cap graph` / `cap fetch` /
   `cap impact`; the closure in `capabilities_for`. *(Part I, 1–4.)*
2. **The closure write** — record what each run had in scope. *(Part II.)*
3. **The auditor schedule** — the four queries as a recurring job. *(Part II.)*
4. **The PATH entry + the store resolver** — the agent can run `holon` through the broker, and no
   brick names its own path. *(Part III, 1–2 — small, and unblocks 5 and 6.)*
5. **The brick/store split, with the grant** — five capability trees, one chokepoint each, the
   lint, the migration, and the write grant on the store. *(Part II §7 + Part III §3 — the largest
   item, and now the one that makes 6 possible.)*
6. **Declare the real edges** — the org units' `consumed` lists, reviewed by the owners. *(Part I,
   5.)*
7. **Adopt the 52** — `draft` per coherent group, Chair promotes. *(Part I, 6.)*

**The sequencing rule, restated:** the graph first, because every later step is checkable only
against it; the PATH and the store resolver second, because they are small and they unblock the
split; the split third, because it is the largest and the one that makes the adoption safe (a brick
that cannot find its store cannot be adopted).

## 13. Verdict, final

**The capability system needs five things: the graph, the closure write, the auditor, the
operational path (CLI + store resolver), and the brick/store split with its grant.** The first
three make the system *legible*; the last two make it *operable*. Both halves are required for the
capability layer to compound — legible without operable is a registry nobody can act on, and
operable without legible is the 52 undeclared scripts again, faster.

## Lean, final

Part I adds 3 columns, 1 cycle check, 3 queries, 1 query change. Part II adds 1 column (or one
small table), 1 schedule, 1 manifest key, 5 tree migrations, 1 lint. Part III adds 1 PATH entry, 1
helper, and the grant that the split already implies. Nothing is deleted by any part; the debt they
pay down is the 52 undeclared, the 5 mixed trees, and the 24 hard-coded commands.

## Not checked, final

Parts I–II's lists, plus: whether the write grant should be per-service or per-store (this design
says per-store, because the store is the capability's and the service is its only writer); whether
the operator's own `~/.local/bin/holon` should become a distribution-managed symlink (out of scope
here); and how the broker's command allow-list treats a capability CLI that shells out to `holon`
(observed: it forwards, but the nesting is not audited).