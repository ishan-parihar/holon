---
title: The capability system — a DAG registry for the two kinds of capability
date: 2026-11-14
status: proposed
tags: [capability, registry, dag, architecture, design]
---

# The capability system — a DAG registry for the two kinds of capability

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