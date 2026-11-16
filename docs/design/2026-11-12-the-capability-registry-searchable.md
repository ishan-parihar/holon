---
status: executing
date: 2026-11-12
description: "The capability registry made searchable, sortable and validatable: a taxonomy an agentic loop can sort on (kind, function, utility), a query surface that did not exist (holon capability list/show/doctor), the completeness check extended to a department's OWN scripts, and the draft-overwrite that made a department's second capability destroy its first."
tags: [platform-ops, capability-system, taxonomy, registry, discovery, completeness]
builds-on: [2026-11-12-platform-ops-capability-system.md, 2026-10-16-agentic-os-red-team-audit.md]
---

# 2026-11-12: the capability registry, searchable — the second half of the build

Status: **executing**. The first build record made the registry *whole* (a completeness check,
an owning department, the content). This record makes it **queryable** — because a registry an
agent cannot ask a question of is a filing cabinet, not a capability layer.

## 1. The question the layer could not answer

The Chair's framing, quoted in the C-track record:

> *"platform-ops is the system that tells every agent what surfaces exist, which ones THIS agent
> may use, and which route to prefer — token-efficiently — so no session is wasted searching
> the filesystem for viable options or picking wrong tools."*

Measured on the live instance at 08:45, the layer could answer **"what exists"** and nothing
else. The query surface was `holon bylaws {sync, emit, draft, promote}` — four verbs, none of
which reads. There was no `list`, no `show`, no `where`, no `sort`.

Every field a service carried was a command, an effect, and a free-text `note`. So the only way
to answer *"which route publishes?"* was to read every note as prose. And the inventory was
this:

| measured at 08:45 | count |
|---|---|
| trees in scope (departments' roots + first-party roots) | 70 |
| executable entry points found | **177** files / 134 names |
| declared service commands | **55** |
| **entry points with no registry entry** | **175 files / 132 names** |

By owner: 82 in the first-party roots, **30 in pioneer**, 9 career-pipeline, 5
architectural-leads, 4 oss-growth, 2 freelance-agency.

So the layer had two failures at once. The **declared** half had no way to be *queried*, and the
**undeclared** half was not even *visible* — the completeness check saw only what the operator
published (a PATH symlink, a `bin/` directory). A department that writes a script into its own
pool and runs it from its own protocol published nothing, so it was invisible. **46 executable
entry points across five departments' own pools had no registry entry**, and those are exactly
the ones that matter, because a script nobody declared is the one a body cannot find.

## 2. What was built

### 2.1 The taxonomy — so it can be SORTED

Three fields on every service, in `0021_capability_taxonomy.sql` (read API **v5**, additive):

| field | what it is | example |
|---|---|---|
| `kind` | what the item **IS** — `script`, `automation`, `cli`, `doc`, `project`, `surface`, `mcp` | `cli` |
| `function` | the **domain** it serves — the operator's own slug | `publish` |
| `utility` | how load-bearing — `core`, `shared`, `incidental` | `core` |

**`architecture` is deliberately NOT a column.** It is *derived* — a capability in a `surface`
unit is surface-layer, in an `external` unit is external, otherwise pool-layer. A stored
architecture field would be a second source of truth for a fact the unit's category already
owns, which is the drift class `bind.term` exists to prevent.

### 2.2 The query surface — so it can be SEARCHED

Three commands, and the question they answer is now one line:

```
$ holon capability list --function publish
UNIT           SERVICE                    KIND        FUNCTION       UTILITY     COMMAND
publishing     reddit-post                cli         publish        core        reddit-lyr
publishing     switchpost                 cli         publish        core        switchpost
```

`holon capability list` filters by `--kind --function --utility --unit --owner --effect
--dept --text` and sorts by any of them. `--dept` answers "what may THIS department use",
including the org-wide surfaces. `--text` is a substring over the note, the charter and the
command — the human's question turned into a filter.

`holon capability show <unit>:<service>` is one capability in full: its route, its contract,
its taxonomy, and the note that says which to prefer.

`holon capability doctor` is the integrity check **as a command a fleet runs**, rather than
only as something an operator remembers to ask for at audit time.

### 2.3 The completeness check reaches a department's OWN scripts

`undeclared_capabilities` now has a third shape: an **executable in a department's own
entry-point directory** — `bin`, `scripts`, `cron-jobs`, `jobs`, `automations` — and the
finding names the department that owns it.

A **test is not a route**: `test_x.py`, `x_test.py` and `conftest.py` are the suite's own
machinery, and counting them would bury the finding in the noise of a department that keeps a
test next to its script. A library module is not a route either — the check looks at the
executable bit, because that is what a body invokes.

### 2.4 The draft no longer destroys what came before

`units.draft()` wrote the manifest **fresh** every time. A department that declared its second
capability under the same slug **lost the first** — and the registry's whole promise is that an
item keeps its entry. The draft now merges: it keeps the prior header and the prior services
and appends the new one, and it refuses a duplicate service id rather than silently replacing.

### 2.5 The external-system path

`category` was never validated — only `surface` carries extra rules — so an external system
registers with `category = "external"`: a unit whose `roots` name a project the organization
consumes but does not own, its services being that project's entry points. It then sorts with
everything else, and the completeness check's first-party-root scan covers it.

**This is the shape the Chair asked for.** A new system — a capability or an external project —
is one manifest and one `holon bylaws sync`. Its items are its services; its items are
searchable; its items are findable when they are missing.

## 3. The red-team, and what it found in the integration

Three defects in the layer this build inherited, all now fixed, all with a guard:

1. **The draft destroyed a department's earlier capability** (§2.4). Data loss, on the exact
   path a department is told to use.
2. **The completeness check's early return skipped the department shape** — with no
   first-party root named, the function returned before it reached the new code. Caught by the
   new test, which passes no first-party root.
3. **The merge kept the header but dropped the prior services.** My first implementation of the
   fix had the same bug it was fixing: it partitioned on `[[services]]` and kept only what came
   before. Caught by the new test, which asserts the first service survived.

Two more, found by the kernel's own guards rather than by me:

4. **`docs/COMMANDS.md` went stale** — the reference check caught that four commands existed
   and were not in the generated reference, including `task script`, which another agent had
   added. Fixed by regenerating.
5. **A new command family has no place in `FAMILY_ORDER`** — the reference check caught
   `capability` as "unclassified: a reader cannot find it". Fixed by placing the family beside
   `bylaws`, because a unit manifest *is* the registry and these are its readers.

## 4. What the layer cannot yet do

- **The taxonomy is opt-in and only partly filled.** The six manifests this build authored
  carry it; the manifests another agent owns (company-kb, decision-log, lead-kb, lead-scan,
  opprecon, outreach-mail) do not, and a missing taxonomy shows as `-` in the listing rather
  than a guess. Filling them is their owner's call.
- **48 department entry points are still undeclared** and now say so, by name and by
  department. That is the finding working, not a failure: the next step is each owner
  declaring or retiring them.
- **A department's scripts are found but not yet *registered*.** The check names them; it does
  not write a manifest for them, because a manifest is Chair-owned config and an agent must not
  write one silently.
- **The legacy organism coupling is untouched.** The organism and this distribution are
  **two separate stacks** and never one system. What the instance still carries of the other
  stack — 47 paths in the live `holon.toml` pointing into `~/organism/organism/…`, three of
  them a department's scope root — is migration work, sequenced with those departments'
  retirement, not something to change blind.
- **`platform-ops` has no operations.** The department is staffed and its unit is declared, but
  no operation proposal exists, so no body will be dispatched. The C-track's next step is the
  operations, and they are the Chair's to approve.

## 5. Verdict

The layer can now answer the question it was built for. *"Which route publishes, and which do
I prefer?"* is one command and two lines. *"What does this department own that nothing
declares?"* is one command and 48 names.

**The remaining gap is not a mechanism — it is content.** Every capability the organization owns
now has a place to be declared, a way to be found, and a way to be checked. What is left is
the owners' work: 48 entries to declare or retire, and six manifests to carry a taxonomy.
