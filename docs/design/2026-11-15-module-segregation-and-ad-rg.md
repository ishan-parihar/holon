---
status: executing
date: 2026-11-15
---

# Module segregation and the AD/RG coupling: the architecture

**Date:** 2026-11-15 · **Status:** design, first section executed · **Scope:** the Holon instance

---

## 0. What the investigation found

The AOS has three module levels. **Two are declared. One is not, and that is where the jumble lives.**

| level | what | how many | declared? |
|---|---|---|---|
| **L1** | department | 11 in the database, 6 with a tree | yes — `departments/<slug>/`, `[scope.dept.<slug>]` |
| **L2** | capability (unit) | 25 | yes — `bylaws/units/<slug>.toml`, `roots` |
| **L3** | sub-system | **34** | **no — zero manifests name one** |

The 34 sub-systems are the largest undeclared surface in the instance: `campaigns` has 7, `strategy`
10, `infra` 8, `identity` 5, `crm` 2, `logbook` 1, `studio` 1. Each is a module with its own code, its
own data and — for 13 of them — its own AD/RG records, and **none of them appears in the DAG**. A
department pools `infra`; `infra`'s eight sub-systems are invisible below that line.

### The second finding: AD/RG records are scattered across six layouts

The 91 records live in six different relative locations, and which one a record uses depends on which
capability it was migrated into:

**Eight distinct patterns**, measured:

| location | records |
|---|---|
| `<cap>/core/decisions/` | 33 |
| `<cap>/brick/core/decisions/` | 17 |
| `<cap>/core/regressions/` | 16 |
| `<cap>/decisions/` | 15 |
| `<cap>/sub-systems/<sub>/core/decisions/` | 15 |
| `<cap>/brick/decisions/` | 11 |
| `<cap>/brick/core/regressions/` | 9 |
| `<cap>/sub-systems/<sub>/core/regressions/` | 5 |

Two capabilities hold records at **both** `<cap>/decisions/` and `<cap>/core/decisions/` (crm, 10 + 11),
and 17 record ids exist in **two files each** as a result. The copies agree today; the duplication is
the defect.

### The third finding: I created a fake brick

`capabilities/strategy/brick/` existed containing only the `checks.py` I wrote for the coupling. The
manifest declares `roots = ["capabilities/strategy"]` and no store — so the directory's name asserted a
separation that does not exist. Any reader, human or tool, would have taken strategy for split when it
is flat. **Fixed in this change**: the rules moved to `capabilities/strategy/checks.py`, the module's
declared root, and the empty `brick/` is gone.

That is the rule this architecture states: **a directory name must not assert a separation the manifest
does not declare.**

---

## 1. The rule: one module, one root, one place for its own records

```
<module root>/
├── the module's code and data, laid out as its manifest declares
├── decisions/          # AD-*  — what was decided, and why
└── regressions/        # RG-*  — what broke, and the check that stops it returning
```

Where `<module root>` is **the module's declared root**, and nothing else:

| level | declared root |
|---|---|
| department | `departments/<slug>` |
| capability (split) | `capabilities/<slug>/brick` |
| capability (unsplit) | `capabilities/<slug>` |
| sub-system | `<capability root>/sub-systems/<slug>` |

Three properties, and they are what make the layer scale without becoming a jumble:

1. **The root is declared, never derived.** A module's records live where its manifest says its code
   lives. A reader who knows the manifest knows where the records are — there is no search.
2. **A record belongs to exactly one module.** Not to a capability that contains it: to the module that
   owns the behaviour. A sub-system's rule is the sub-system's, and the capability that holds it does
   not adopt it.
3. **A directory may not claim a separation it does not have.** `brick/` means the manifest declares a
   store. `store/` means it declares data. A directory whose name promises something the manifest does
   not is the jumble, in its smallest form.

### What this changes about the corpus

The 91 records are re-homed to their module's declared root. The 17 duplicated ids collapse to one file
each. The 34 sub-systems become declarable, and the 13 that already hold records keep them where they
are — beside the module they govern, which is the whole point.

**The measurable target:** every record resolves to exactly one file, at its module's declared root, and
the count of distinct locations drops from six patterns to one.

---

## 2. How an AD/RG is written

A record is markdown with YAML frontmatter. The fields the coupling reads are three:

```yaml
---
ID: CP-RG-008
Check: strategy.lineage_refs_resolve
Falsified-by: "a strategy whose intake_ref, lens_ref or ideation_ref does not resolve"
---
```

- **`ID`** — the record's identity, unique in the instance.
- **`Check`** — a rule id that resolves to a registered function, or the literal `prose`. **No third
  state**: an absent field is a gap, not a default, and the report says so.
- **`Falsified-by`** — one sentence, in the record's own words, saying what observation would prove the
  rule broken. The rule's docstring must restate it, or the report says `DRIFTED`.

`prose` is a positive declaration: this record states a choice and claims no invariant. It is what keeps
the 83 AD records honest rather than fake-bound.

### The rule id's namespace is the module

`<module>.<rule>` — `strategy.lineage_refs_resolve`, `infra.smoke_gate_fails_on_critical`. The prefix is
the module that owns the behaviour, so an id names its own module and a collision between two
capabilities is impossible by construction.

### Where the rule function lives

At the module's declared root, in `checks.py`:

```
capabilities/strategy/checks.py                    # an unsplit capability
capabilities/infra/sub-systems/smoke-testing/checks.py   # a sub-system
departments/career-pipeline/checks.py              # a department
```

The loader already walks all three shapes (`<root>/checks.py`), so a module needs no registration: it
writes the file and its rules exist.

---

## 3. How it is enforced

One command, one gate, three shapes of check.

### The reference script

```
holon cap integrity [--unit SLUG] [--json]
```

It walks **every declared module root** — department, capability, sub-system — and for each record
reports exactly one state:

| state | meaning |
|---|---|
| **HOLDS** | bound, and the check returned no violations |
| **VIOLATED** | bound, and the check named its violations |
| **UNBOUND** | the id resolves to no rule |
| **DRIFTED** | the rule's docstring does not restate the record's `Falsified-by` |
| **PROSE** | a declared choice, no invariant claimed |
| **UNDECLARED** | no `Check:` field |

Exit non-zero on **VIOLATED** — a broken invariant is a broken build. `UNBOUND` is reported loudly and
does **not** gate, because the first misspelt id must not teach an operator to delete declarations.

### The three shapes a check can take

The corpus's rules are not one kind, and a coupling that handled only one would report the rest as prose
by default. All three are proven against the live instance:

| shape | example | how it falsifies |
|---|---|---|
| **invoke a gate** | `strategy.lineage_refs_resolve` (CP-RG-008) | runs `compass validate all-lineage`, returns its blocking findings → **VIOLATED, 3 findings** |
| **compare a resolution** | `strategy.forge_one_canonical_store` (CP-RG-011) | resolves both entry points' `DATA_DIR`, compares → **HOLDS** |
| **read a source** | `strategy.forge_one_import_base` (CP-RG-017) | counts the assignments in the shipped source → **VIOLATED, lines 20 and 36** |

A check **invokes the mechanism the record names** rather than reimplementing it. A check that
re-derived lineage would drift from the validator it protects and pass on a store the validator rejects
— which is exactly CP-RG-008's own root cause, and the reason `DRIFTED` is a first-class state.

### Where it runs

Two places, both required:

1. **`capability doctor`** — the per-tick gate a fleet runs. It carries the count **and the verdict**:
   measured, the doctor exits 1 when a rule is violated. The first wiring printed the line and raised on
   the unit problems alone, so a violated rule reported and exited 0; that is closed.
2. **A per-module smoke** — `checks.py` is importable on its own, so a module's smoke can run its rules
   against a fixture without the whole instance.

### What a check may not do

**A check over an empty store is not evidence.** CP-RG-012, 015 and 016 all read the forge's task store,
which holds 0 tasks. Binding them would add three rows that can never fail and would teach the reader
that a holding row means "checked" when it means "empty". They wait for a populated store. This is the
same rule as the audit's: a rule whose gate is open by accident is decayed, and the finding is the
divergence.

---

## 4. The module ledger

Every module, its level, its declared root, and its records. This is the table the DAG should carry
below the capability line.

| module | level | records | bound |
|---|---|---|---|
| strategy | capability | 34 | 5 |
| crm | capability | 26 | 0 |
| campaigns | capability | 26 | 0 |
| infra | capability | 12 | 0 |
| studio | capability | 10 | 0 |
| logbook | capability | 8 | 0 |
| identity | capability | 5 | 0 |
| studio/sourcehound-api-rd | sub-system | 7 | 0 |
| infra/browser-infrastructure | sub-system | 5 | 0 |
| infra/smoke-testing | sub-system | 2 | 0 |
| infra/{vps-operations,mcp-integration,hermes-platform,cron-management,content-publishing} | sub-system | 5 | 0 |
| strategy/ceo-office | sub-system | 1 | 0 |

**Enforcement today: 5 of 91.** All five are strategy's, because that is where the coupling was proven.

---

## 4b. The foundation, seeded

The Chair's instruction was to seed and map the capability foundation before integrating it into
routines. Executed:

**Promoted (3).** `career-apply`, `community-loo-chat`, `freelance-engine` moved from draft to unit.
`pioneer-research` was **not** promoted: `pioneer-qf` is not a department of this AOS any more, and its
artifacts were removed in the same pass (the `[scope.dept.pioneer]` block, the five empty smoke checks,
the draft, and the two dead symlinks `bin/qf` and `bin/qf-sync` that pointed into a retired tree).

**Measured effect.** The audit's `undeclared` went **50 → 18** — the three units declare 32 executables
between them, and the pioneer removal took the other 28 out of scope rather than leaving them counted
against a department that no longer exists.

**The dept linkage, kept explicit.** Each promoted unit has exactly one `pool_of` owner, so the DAG says
who it belongs to without ambiguity:

| unit | pooled by | consumes |
|---|---|---|
| `career-apply` | career-pipeline | `identity:candidate-profile` |
| `community-loo-chat` | community-loo | — (it reads Telegram through the surface, not a unit) |
| `freelance-engine` | freelance-agency | `infra:engine-lib` |

The two `consumes` edges are not decoration: they are what `bos_apply.py` and `engine_apply.py`
actually reach for (the candidate profile and the shared engine library), so `cap impact identity` now
names `career-apply` and `cap impact infra` names `freelance-engine`. Before this, the three promoted
units were isolated nodes — declared, pooled, and connected to nothing, which is the shape that scales
badly.

**One residual, stated rather than hidden.** The `pioneer` department row persists in the database
(0 employees, 6 tasks, all cancelled or done, no scope roots). The kernel has no `dept remove` command
— a department can be created, exported, imported and profiled, but not deleted — so removing the row
is either a kernel change or a direct database edit, and neither is mine to do unasked. The department
is inert: with no scope roots it can reach nothing.

---

## 4c. Decisions 4 and 5, executed

### Decision 4 (option B): a daily gate and a weekly report

The audit answered four questions with four natural cadences, and one report cannot serve them. The
split uses the seam the code already has — static integrity per tick, operational report per week:

| run | command | cadence | why |
|---|---|---|---|
| daily gate | `holon capability doctor` | `0 6 * * *` | exits non-zero on a violated rule; a broken invariant fails here, not in a report |
| weekly report | `holon cap audit --days 7` | `30 6 * * 1` | ranked, with counts; a human reads it and acts |

Both are created as script-lane operations in `platform-ops` and both sit at the **approve** stage —
a recurring plan needs the Chair's approval, which is the last step and not mine to take.

**Why not one daily report.** Its numbers move while the operator reads them, and a report that moves
teaches the reader to ignore it. The gate is the enforcement; the weekly report is the pressure.

### Decision 5: the rule turned out not to be a `.gitignore`

I attempted the recommended "track the rules, ignore the data" and measured why it cannot work as a
rule, which is a better answer than shipping a list that lies:

- A **split** capability separates with **one line**: `capabilities/*/store/`. `logbook`, `campaigns`
  and `studio` are all `{brick, store}` — the brick is pure code and the store is pure data.
- An **unsplit** capability cannot be separated by any rule that will not rot. `crm`'s top level is
  `_allowlist bin core decisions ontology skills sub-systems` — code, records and 3,042 reference
  yaml files **at the same level**. Excluding the data needs a per-tree list that grows with every
  capability; a `.gitignore` of 23,586 files that still tracks `insights/data/journals/*.md` is not a
  boundary.

So the file states the rule — *the brick is versioned, the store is not* — and waits for the split,
rather than shipping a list. **This is the evidence for completing the brick/store split (plan §5)
rather than for a longer ignore file.**

### A third tree, found while investigating

`capability.roots` named **two** trees, neither of them where the capabilities live:

| root | what it is | undeclared contributed |
|---|---|---|
| `agentic-utility` (29 GB, ~1,600 real .py) | the **source** tree of the browser/internet tools — `internet/sourcehound`, `internet/cloakctl`, the `-lyr` interaction surfaces | **0** |
| `holon` (the distribution repo) | the kernel's own source | **0** |
| `$HOLON_HOME/capabilities` | **where the 25 declared units actually live** | 0 (it was not listed) |

A config named "where capabilities live" that does not name where the capabilities live is the
segregation defect in one line. **`capability.roots` now names the instance's capability tree.** The
audit's undeclared count is unchanged (18) because those 18 are department scripts, not capability-root
files — but the config is truthful now, and `agentic-utility` is recorded as a *source* tree rather
than being silently treated as a capability root.

---

## 4d. The dead route, installed

`publishing:switchpost` was the doctor's one **broken** problem: the service declared `switchpost`, and
`~/.local/bin/switchpost` was a symlink into `agentic-utility/interaction-surfaces/switchpost/target/
release/switchpost` — a path that did not exist. The Rust binary had never been built on this machine,
so every department pooling `publishing` was offered a route it could not run. It was the sole reason
the daily gate exited non-zero after the backlog split, which is the split working: it left exactly one
real failure standing in a field of 26 to-dos.

**Installed from the GitHub release, not copied from the VPS.** Both were available — the VPS
(`racknerd`) carries 0.7.0 — but the release artifact is built for a generic Linux x64 target while a
VPS binary is built against that host's glibc, and this machine runs Arch. The release asset was
verified before install:

    computed  277503c2e041fec9d3d53fcc75c41f9e63851001a366745309fce2400548b6d9
    published 277503c2e041fec9d3d53fcc75c41f9e63851001a366745309fce2400548b6d9   MATCH

The dangling symlink was removed and the binary installed in its place. It runs: `switchpost 0.7.0`,
the same version the VPS serves.

**Measured after:** the doctor reports **0 broken**, 26 backlog. The gate now exits non-zero on one
thing only — CP-RG-008's three lineage findings, which are data in the strategy store rather than code,
and are the operator's to correct.

**One residual the install does not close.** `switchpost providers` answers `No user registered`: the
binary has no `~/.switchpost/` config on this machine. The doctor's route check tests *resolution*
(`shutil.which`), which now passes — so the gate is clean and the service is installed. Publishing will
still need `switchpost init` and a connected provider, which is a credential step this audit does not
take.

---

## 5. What this does not do

- **It does not declare the 34 sub-systems in the DAG.** That is a manifest change per sub-system, and
  it is the next mechanical step — but it is a change to 34 manifests, not a design question.
- **It does not re-home the 91 records in one pass.** The rule is stated; the migration is mechanical and
  should run module by module so each can be verified.
- **It does not retire a dead rule.** A record whose invariant is no longer true must be retired by a
  person; binding it manufactures a permanent failure that trains the reader to ignore the report.
- **It does not make every AD enforceable.** Most record a choice; they become `prose`, and the report's
  `PROSE` count is the honest answer.