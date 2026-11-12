---
status: executing
date: 2026-11-12
description: "The platform-ops capability system, built: the department that owns the capability layer (C4), the registry's content (6 units, 28 services, up from 1 and 2), the completeness check that finds a capability nobody declared, and the isolation defect that made every department's write target read-only."
tags: [platform-ops, capability-system, C-track, units, isolation, completeness]
supersedes: 2026-10-16-platform-ops-capability-system.md
builds-on: [2026-10-16-agentic-os-red-team-audit.md, 2026-10-24-capability-layer-hardening-plan.md]
---

# 2026-11-12: platform-ops as a first-class capability system — the build

Status: **executing**. The 2026-10-16 record planned the C-track (C1–C6). This record reports
what was built on 2026-11-12, what was measured before and after, and the one defect the build
found that nobody had looked for.

## 1. The starting state, measured

The 2026-10-16 record's own framing was the complaint: *"platform-ops is the system that tells
every agent what surfaces exist, which ones THIS agent may use, and which route to prefer —
token-efficiently — so no session is wasted searching the filesystem for viable options or
picking wrong tools."*

Measured on the live instance at 07:00 on 2026-11-12:

| | before | after this build | after (instance, 08:20) |
|---|---|---|---|
| unit manifests | **1** (`browser`) | **6** | **12** |
| declared services | **2** (sourcehound, browseros-neo) | **28** | **34** |
| pool edges | 1 | 8 | 16 |
| `bylaws/registry.md` | **did not exist** | derived |
| a capability installed but undeclared | **unmeasurable** | **0** |
| departments whose write target was writable | **0 of 7** | 7 of 7 |
| `platform-ops` | did not exist | exists, 3 of 3 slots filled |

The `browser` unit's charter named two surfaces. The machine carried **fourteen** working
interaction surfaces, a multi-platform poster, and an interactive browser tier — all installed,
all reachable, all **invisible** to every body whose brief is assembled from the registry.

**A note on the last column.** This build added **five** manifests (interaction, publishing,
channels, oss-growth, platform-ops) and the completeness check that made the rest visible.
Between 07:00 and 08:20, **another agent working on the same instance added six more**
(company-kb, decision-log, lead-kb, lead-scan, opprecon, outreach-mail) and synced them. The
instance therefore carries twelve units at the close of this record. The number is not this
build's score — it is the state of a registry that finally has a mechanism other agents can
use without asking. **The measure that belongs to this build is the completeness check and the
department, not the count.**

The reason was structural, not accidental. Every check the registry had was about a
DECLARATION's correctness — does its route resolve (`bylaws.command`), does its pool name a
real department (`bind.pool`), does a consumer find the service it names (`bind.service`), does
a pooling department have a closed fence (`bylaws.fence`). **None of them asked whether a
capability that EXISTS is declared.** A registry could therefore be perfectly consistent and
almost empty, and nothing would say so.

That is the finding the build turns into a mechanism: **absence was unmeasurable.** A tool the
organization owns, invisible to every body, is how an agent comes to reinvent a tool that
already exists — which is exactly what happened in the `oss-growth` build that preceded this one.

## 2. What was built

### 2.1 The completeness check (`[capability] roots`, lint rule `capability.undeclared`)

`holon/bylaws/units.py:undeclared_capabilities()` answers the question nothing asked. The
operator names the trees that hold the utilities this organization owns, and lint reports every
executable in them that no unit offers.

**Two shapes count, and only two** — because a check that cries wolf over a hundred virtualenv
helpers is a check nobody reads:

- an executable in a declared root's own `bin/` directory (the conventional entry-point
  directory, where a repository puts the commands it means to publish); and
- a **PATH symlink whose target lies under a root** (what the operator published — and
  therefore what an agent would reach for).

Everything else is deliberately not a finding: a file inside a virtualenv's `lib/`, a
`__pycache__`, a `node_modules`, a non-executable, and a third-party binary the operator did
not link into a first-party tree. The check looks at what is **reachable and owned**.

The roots default to empty and the check is **off** — a kernel cannot know which trees are
first-party on a machine it has never seen. The key is the operator's declaration.

One subtlety, learned from the first run: a binary is **one binary however it is named**. The
first implementation compared names, and reported `cloakctl` and `cloakctl-mcp` — two symlinks
to two different executables in that repo — as the same complaint twice. The comparison is now
by resolved path, with names as a fallback.

### 2.2 The registry's content

Six manifests, twenty-eight services, every one with a route that resolves on this machine:

| unit | category | pooled to | what it declares |
|---|---|---|---|
| `browser` | surface | `*` | sourcehound, browseros-neo, **cloakctl**, **cloakctl-mcp** |
| `interaction` | surface | oss-growth, career-pipeline, freelance-agency | the eight platform **readers** (reddit, linkedin, twitter, instagram, threads, facebook, telegram, discord) and the four commerce readers (amazon, etmoney, meesho, swiggy) |
| `publishing` | surface | **oss-growth only** | switchpost (the multi-platform poster), reddit-post |
| `channels` | surface | `*` | chair-notify (the kernel's own delivery seam), telegram-direct |
| `oss-growth` | service | oss-growth | the credibility engine's four routines + its health probe |
| `platform-ops` | service | platform-ops | bylaws-sync, bylaws-emit, capability-lint |

**The write routes are pooled to exactly one department.** A publishing surface offered
org-wide is an outreach fleet nobody approved. The readers are pooled to the three
departments that read; the poster to the one that publishes.

**`mcp.toml` was deliberately NOT written.** C1's list named it. The measurement said otherwise:
the MCP routes are the `mcp` verbs of the already-declared binaries (`sourcehound mcp`,
`switchpost mcp`), and the one MCP mount that is not a CLI — the `holon-native` adapter bundle —
is mounted by the harness, not invoked. A manifest whose command cannot be run is a manifest
that offers a dead route, which is the exact defect `bylaws.command` exists to catch.

### 2.3 `platform-ops` (C4)

The department, `profile light`, three slots, all filled:

| slot | who | owns |
|---|---|---|
| lead (head+steward) | **Rook** | the capability layer stays TRUE: every route resolves, every note still says the right thing, every surface is health-probed |
| maker (planner+executor) | **Ada** | writes and repairs the manifests; the completeness check is her instrument |
| checker (researcher+verifier) | **Ves** | checks the layer against itself — the defence against a registry that is perfectly consistent and empty |

Its reach is the instance's `bylaws/` tree — the manifests it maintains and the view it derives.
**It does not own the surfaces it declares.** A surface's owner keeps it *true*; it does not get
to edit the surface. Its fence names `holon`, because that is the entry point its own pooled
unit declares: the sync, the emit and the lint are three verbs of one binary. Naming it is what
lets the pooled binary join the fence — a department with an empty commands list is
**ungoverned**, and an ungoverned department is one whose every command is permitted.

C3 landed for free: *"A unit's own declared `health` probe is a smoke check, named
`<unit>:<service>`."* Every declared surface's probe is now a smoke check on the fleet's
interval, derived from the manifest it came from, so it cannot go stale.

### 2.4 C6 — the single-injector clause

`docs/CONTRACT.md` §7a, one sentence with one consequence: **the kernel's context bundle is the
only capability guidance a harness may add to a run.** An adapter mounts tools; it does not
document them into the run. A second injector spends the run's token budget twice on guidance
that can disagree with the registry, and forks the truth about what the organization owns. If a
harness needs to say something about a tool, the place to say it is the unit manifest's `note`.

## 3. The defect the build found: every department's write target was read-only

`holon isolation apply --force` reported, on every run:

> `the ACL names holon-agent-<id> but its effective permission is 'r-x' where 'w' is needed —
> the ACL's mask reduces the grant, so it is inert`

on **all seven** departments' writable roots.

The cause was one line in `execution/isolation.py`:

```python
targets = [(p, "rwX") for p in r["writes"]] + [(p, "rX") for p in r["reads"]] + [(r["runs"], "x")]
```

A directory that is both a department's **writable** root and a pooled unit's **read** root
appeared twice. `setfacl` recalculates the mask from the named-user entry, so the second call
**overwrote the entry the first one wrote**, and the mask came down with it: `rwx` → `r-x`.
The write was granted and then taken away by a read.

**Why it was invisible.** Two conditions, both true at the time: the isolation runner was not
running, so the health-gate layer was blind; and no department had employees, so nobody
exercised a write. The moment either changed — a body hired, or the runner started — every
write in every department failed at once. The kernel was *reporting* it, which is why it was
findable; but nothing was reading that report.

**The fix:** one path, one grant, the strongest mode wins. `rwX` grants everything `rX` does and
more, so the later `rX` for the same path is a **regression**, not a second grant. Paths are
deduplicated by resolved path, and the plan is sorted so a parent is granted before its
children (a child's own grant then overrides the parent's recursive one).

Measured after: `user:holon-agent-…:rwx`, `mask::rwx` on every writable root.

## 4. The rule this build establishes

**A capability is declared, or it does not exist.**

- A capability a body or a schedule can invoke → a **unit manifest**, as a service with
  `effect`, `note`, `args`, `output` and `health`. The lint checks that its route resolves,
  that its probe passes, and — the new rule — that it was declared at all.
- A dev script only a human runs → **one row in `docs/TOOLS.md`**, which now indexes all 87
  and says which 30 something still references.
- **Neither is acceptable.** A script in neither place is the thing that fails.

The check is not decoration: it is the difference between "we should declare that" (a memory)
and "this binary is not declared" (a fact a plan can be built on).

## 5. What was NOT done, and why

- **`platform-ops` has no operations yet.** The department is staffed and its unit is declared,
  but no operation proposal exists, so no body will be dispatched. The C-track's next step is
  the operations, and they are the Chair's to approve.
- **The browser charter was not rewritten.** `bylaws/units/browser.toml` says *"On this machine
  a browser is ONLY sourcehound or browseros-neo (Chair's law, 2026-10-17)"* while its own
  `sourcehound` service note calls cloakctl *"the interactive tier"* and its health probe is
  `cloakctl doctor`. The manifest already treated cloakctl as part of this surface; the
  charter was the outlier. **The charter text is left exactly as the Chair wrote it** — it is a
  law, not a doc — and the contradiction is filed as a Chair decision (`TODO.md`, H12). The two
  cloakctl services are declared because they are working routes a body needs; whether the
  charter's "ONLY" survives them is the Chair's ruling, not a maintainer's.
- **The legacy organism coupling was not untangled.** The live instance still carries 47
  organism paths in `holon.toml`: three departments' scope roots point into
  `~/organism/organism/ventures/…`, and the one command every body may run is an organism
  binary. That is migration work, sequenced with those departments' own retirement, not a
  change to make blind.
- **The `oss-growth` operations were not approved.** They remain unapproved proposals, and the
  department still has no employees. The registry now tells a future body what it may use; it
  does not staff the department.

## 6. Verdict

The capability layer was **well-designed and half-built**: the primitive, the writer, the
render, the fence and the guards all existed and worked. What was missing was content and an
owner — one unit against a dozen surfaces, no completeness check, and no department whose job
was the truth of it.

**Fix the completeness check and the owner first.** They turn everything else from a promise
into a fact, and the completeness check is the difference between a registry that is correct
and a registry that is *complete*.

The write-grant defect is the more important finding, and it is a reminder of the kernel's own
recurring lesson: **a mechanism nobody exercised is a mechanism nobody knows works.** The
runner was off, the departments were empty, and a defect that would have stopped every write
in the organization sat in the tree for weeks, reported correctly on every apply, and read by
nobody.
