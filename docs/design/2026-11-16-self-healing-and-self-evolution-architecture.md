---
title: Self-healing and self-evolution as two standing branches — an architecture audit and target design
date: 2026-11-16
status: accepted
tags: [architecture, integrity, evolution, redundancy, maintenance, immune, plasticity]
---

# Self-healing and self-evolution as two standing branches

**What this audits:** whether the AOS's self-healing and self-evolution are *architectural
branches* (subsystems with their own sensors, effectors, stores, staff and gates) or *features*
spread across other subsystems.

**Load assumed:** one operator, one machine, one instance, and a distribution meant to be used by
anyone. The corpus grows monotonically: every audit, plan, migration script and skill an agent
writes stays.

**Coverage:** every claim below was read from this checkout — `holon/integrity/`, `holon/execution/`,
`holon/capabilities/`, `docs/`, `tools/`, `git ls-files`, `git status --porcelain`, a strict lint
run, and one read-only query of the live instance's own API (`holon_status`, `holon_tasks`). Single
pass, not cross-checked by a second reader. Instance numbers appear only as evidence of a *class*;
no path, host or chat id is carried here (the law, and `lint`'s own `scrub.*` pack).

---

## 1. What the two processes actually are

They are not two speeds of one thing. They are opposite **reference directions**, and confusing
them is why "self-healing" features keep failing to produce evolution and "evolution" features
keep producing bloat.

| | **Self-healing** — immunity | **Self-evolution** — plasticity |
|---|---|---|
| Reference | a ratified state (the manifest, the contracts, the invariants) | the *absence* of a state — an unexploited dimension |
| Error signal | deviation from the reference | a measured shortfall against a possibility |
| Correct response | restore, consolidate, purge, tombstone | vary, select, retain, promote |
| Time constant | minutes to days | weeks to quarters |
| Failure mode when absent | drift, redundancy, rot, an unreadable corpus | stagnation, a local optimum, capability arrested at the incumbent's shape |
| Failure mode when unbounded | ossification — every deviation is an attack | bloat — every novelty becomes permanent surface |
| Effect on surface | **shrinks** it | **grows** it |
| Muscle | innate: fast, stereotyped, non-learning | adaptive: slow, specific, *retained* |

The last row is the coupling, and it is the only place the two branches are allowed to touch:
**evolution proposes surface; integrity is the only thing that may retire it.** An AOS that runs
one without the other does not have a self-something — it has a ratchet with no pawl, or a pawl
with no ratchet.

Densification (the operator's word) is the *joint* product: capability per unit of surface. Neither
branch can produce it alone. Integrity alone yields a smaller system that can do less; evolution
alone yields a bigger system that costs more per capability.

---

## 2. Lenses applied

Three, per the atlas's cap.

1. **Requisite variety (Ashby)** — *causality-and-dynamics/cybernetics.*
   Move: for each class of disturbance the AOS actually meets, name the response slot. A label
   with no unique response is not variety. Applied in §3 and §6: the audit found disturbance
   classes with sensors and **no actuator**, and one actuator with **no sensor**.
2. **Homeostasis vs allostasis** — *causality-and-dynamics/cybernetics.*
   Move: for each loop, write the reference, the last three values, and pick the box — defended
   reference, moved reference, or no reference. Applied in §3: the AOS defends runtime references
   well, has **no reference at all** for corpus size or redundancy, and moves references (playbook
   → bylaw) with no load signal.
3. **Variation, Selection, Retention** — *causality-and-dynamics/evolutionary-frameworks.*
   Move: name what varies, what is selected, by whom, by what fitness function, and what is
   retained. Applied in §5: the AOS has strong retention (playbooks, skills, memory promotion,
   AD records) and no explicit **fitness function** in the replicator's currency for corpus
   changes, so retention runs on plausibility.

**Falsifier for this selection:** if a single loop already exists that both shrinks surface on a
measured redundancy signal and promotes new capability on a measured fitness signal, with one
owner, one store and one gate, then the branch framing is a relabelling and this record should be
withdrawn. I looked for one and did not find it — the two halves live in different modules with
no wire (§3, F1).

---

## 3. Audit — what exists today

### 3.1 The loops, measured

| Loop | Sensor | Actuator | Cadence | Reference defended |
|---|---|---|---|---|
| Leases / dispatch liveness | expired leases, dead dispatches | stage back on the board, incident work | 2 min | run completion |
| Failure incidents | 3 run failures of one stage | incident work, backoff | 2 min | stage success |
| Guards | an incident's fix registers a guard | re-check forever; violation mints incident | 2 min | the fixed defect |
| Invariants (AD/RG `binding:`) | a `[checks.class]` command | violation mints incident naming the record | 2 min | the ratified invariant |
| Doctor | 109 check sites | failing check opens an incident | every 30 min | live instance state |
| Backup | 24 h timer | backup; failure opens incident | 24 h | recoverability |
| Script write-scan | before/after snapshot of reachable roots | refusal when the command's writes are unmeasured | per script run | the lane's measurement promise |
| Plan staleness | path hashes at approval vs claim | plan back to `plan` | per run | the plan's fit to the world |
| Department retro | metric breach, failure rate | a retro stage whose actions become work | per breach | department quality |
| Playbook refinement | judgments per criterion, judge/verifier disagreement | refinement work; next version judged | per job | the protocol's fitness |
| `gc` | `[retention]` windows | deletes run dirs, messages, dispatches | manual `--apply` | retention policy |
| `lint` | 94 finding sites | **findings only** | CI + human | the repo's own law |

Twelve loops are registered in the heartbeat (`service.triggers`): incidents, failure incidents,
build regression, guards, invariants, probation reviews, department retros, doctor, backup,
playbook refinements, objective reviews. **`lint` is not among them.** Repo-level integrity is a
gate that runs when a human or CI asks, not a loop.

### 3.2 Findings

**F1 — The detector and the effector are in different branches with no wire. (confirmed)**
`lint` finds redundancy; `gc` deletes things. `gc.plan` reads three retention windows and nothing
else — run directories, messages, dispatches. No repo path, no doc, no script, no skill is in its
scope. Nothing runs `lint` on a cadence and nothing turns a lint finding into work. A gate that
blocks nothing by itself (`AGENTS.md`: "a red run blocks nothing by itself, so look before you
merge") is not a maintenance mechanism; it is a mirror.

Measured consequence: strict lint on this tree reports **7 errors, 44 warnings**, and has been
free to, because no loop consumes it.

**F2 — The corpus's lifecycle vocabulary is documented and unenforced. (confirmed)**
`docs/design/README.md` defines nine statuses. Of 112 tracked design records, **63 (56%) carry no
`status:` line at all**; 7 carry free text in the field (`active # active | superseded | retired`,
`paused # non-canonical duplicate …`, `executed (mine) + awaiting the Chair`); **2 records are
`status: superseded` and still sit in `docs/design/`**, while the law says a superseded record moves
to `docs/archive/` with a tombstone. The vocabulary is a *convention with a README*, not an
enumeration: `vocab.py` owns every other enumeration in the system and `lint` fails a copy, but the
corpus's own status has no validator. This is the same shape as the one gate that *does* work here
— `genome.E306`, which errored on all five orphaned root markdown files — and that gate works
because it is code.

**F3 — Root-level artifact sprawl was detected and unowned; the queue cleared during this audit.
(confirmed, and partly resolved)**
When the audit ran (2026-11-16, 11:05), five untracked markdown files sat at the repo root
(`ADDRESSABLE-ROLES.md`, `DISCOVER-ANALYSIS.md`, `LIVE-VERIFICATION.md`, `PHASE-0-PATCHES.md`,
`RESUME-AI_INFRA-CORRECTED.md`), plus one untracked scratch directory and one 167-byte file whose
entire content was a Cloudflare 301 page. Each of the five was an `genome.E306` error — the gate
saw them and named the fix ("move it under docs/, or give it a role") — and all five were still
there. **Detection without an owner is a permanent finding.**

Re-measured at 12:05 the same day: the five markdown files and the scratch directory are gone, and a
strict lint now reports **0 errors** (it reported 6 during the audit). `lf-comp.html` — the 301
page — remains. So the queue was real and it did clear, by hand, while the audit was running. That
is the honest reading: **the mechanism worked; it just had no owner, so it waited for a person to
notice.** The finding is not that the artifacts were bad. It is that nothing in the system is
responsible for the next five.

**F4 — One-shot tooling is tracked forever. (confirmed)**
`tools/` holds 96 tracked files (88 Python, 18,055 lines): `migrate.py`, `phaseA_additive.py` …
`phaseF_publish.py`, `step1_text.py` … `step5a_gaps.py`, `v2_*`, `restore_v2_*`, `evidence2/3/4.py`,
`verify_*.py`. These are migration and audit passes for work that completed. Nothing in the tree
declares a script's terminal state, so a completed migration is indistinguishable from a live tool,
and `lint`'s `scrub.home` warnings on 15 of them are the only signal that they are stale.

**F5 — The heal branch and the evolve branch share one stage, and the heal side has captured it.
(confirmed)**
On the live instance: 1,413 work nodes done, 130 open, 68 failed, 79 cancelled, and **67 `retro`
stages sitting ready** alongside 76 research and 42 plan. Classified by their own `blocked_reason`:

| reason class | count |
|---|---|
| script / exec failure | 57 |
| *(none recorded)* | 7 |
| other | 3 |
| **metric breach (the department-evolution trigger)** | **0** |
| *of the 67, carrying the write-scan cap text* | *56* |

The `retro` stage is one stage serving two branches: post-failure analysis (`add_retro(why)`) and
department evolution (`service._department_retros`, which fires on a metric breach). **84% of the
live queue is the heal side, and none of it is the evolve side.** That is the lump this record is
about, made concrete: the branches are not merely un-separated, they are *merged into one queue that
the louder branch has filled*. The code already knows the pathology — `work._finish` carries a
comment that the department-retro loop "re-opens a root while its stage still says ready, which is
how one stale retro survived eight cancels on the live instance."

**F6 — A guard threshold manufactures the noise it reports. (confirmed)**
Script-lane runs in a large working tree hit `SCRIPT_WRITE_SCAN_MAX = 5000` and `MAX_WALK_FILES =
5000`, so the write measurement is `PARTIAL` and that word is appended to every such `blocked_reason`.
Read on the live instance, the undrained retro queue is dominated by rows whose reason ends "…the
write scan reached its cap (5000 entries), so the list of writes is PARTIAL". The honest bound is
correct; a *constant* bound is not. A measurement that reports partiality on every run in a large
tree has become the tree's tax, and the tax is paid in undrained stages.

**F7 — Two decision-record systems, one of them unbound. (confirmed)**
`docs/decisions/` holds AD-001…AD-005 with a `binding:` that names a `[checks.class]` entry and a
`subject:` that points into the instance. `integrity/rules.py` describes a second corpus — "91
markdown records (83 AD, 25 RG) across seven capability trees" — bound by `@rule` into `_REGISTRY`,
loaded from each capability's `checks.py`. That corpus and those modules live in the *instance*, not
in this distribution: there is no `checks.py` under `holon/integrity/`, so in this checkout the
binding registry is empty by construction. The kernel's own records therefore have a declared
binding path and no registered rule. `rules.py` calls this state UNBOUND and says an id with no
function "reports UNBOUND" — the honest vocabulary exists; the corpus it describes is elsewhere.

**F8 — Metrics govern departments, nothing governs the corpus. (confirmed)**
`[metrics]` bounds (`verify_pass_rate_min`, `rework_rate_max`, counter-metrics, `min_samples`) open
a department retro on breach. There is no metric for artifact count, duplicate topic rate, orphan
rate, or unarchived-superseded rate — the quantities F1–F4 are made of. What has no gauge cannot
be defended by a loop; it can only be cleaned by a person who happens to notice.

**F9 — Orphans exist in the instance too, and nothing looks for them. (confirmed)**
`core/paths.py` resolves the work database to `<root>/execution/runtime/work.db` (18 MB, live,
written minutes ago). An 8 KB file named `work.db` also sits at the instance root, last written
four days ago and opened by nothing. Read-only observation; no write attempted. The instance
carries the same class of decay as the repository — stale artifacts at the wrong level, invisible
to every gate — which is why the census in §5.1 must be scoped to the instance and the repository
together. A manifest that inventories only tracked files would miss the file most likely to mislead
a human.

**F10 — Nine `holon.toml.pre-*.bak` files sit beside the live config. (confirmed)**
Nine timestamped backups of the instance config, from five different past edits, in the directory
the kernel reads `holon.toml` from. The right instinct (config edits are dangerous) with no
retention rule — the exact problem `[retention] backup_keep` already solves for backups: keep the
newest N, prune the rest on a schedule. The instance runs a policy for one artifact class and
improvises for another.

**F11 — A declared default that resolves to nothing. (confirmed)**
`service.CONFIG_DEFAULTS["healing"]["incident_dept"]` is `"it"`. No department carries that slug.
The live instance works because its `holon.toml` sets `incident_dept = "executive"` — and the config
carries a comment explaining that the code default "is not one". So the shipped default for *where
failures go* names a department that does not exist, and only an instance-side override repairs it.
This is the same class as an empty seam: a value that looks bound and is not. It belongs in the
census/lint family as a resolution check — every config key that names a department, role or class
must resolve, at lint time, against the live vocabulary.

### 3.3 What is genuinely strong (preserve, do not flatten)

- **One writer per store** (law 3), with the write path narrow enough that a capability cannot
  corrupt another's data.
- **Hash-chained audit trail** with a *recorded-fact* repair mode (`audit attest` / `audit
  truncate`) that refuses to pretend a break was healed. This is the immune system's best idea and
  the model for the purge branch: destructive acts are signed, never silent.
- **Retention that protects evidence** — `gc` keeps a judged or gold-standard run's `result.json`
  and `trajectory.json`, consults memory's artifact pointers before collecting a run directory, and
  refuses without a recent backup. A purge branch that copies this posture is safe by construction.
- **Playbook refinement** — a real variation→selection→retention loop with a version counter and
  per-criterion judgment. The evolution branch should be built as *this pattern, generalized*, not
  as a new invention.
- **Guards and invariants** — a fix is re-checked forever, and a record's `Falsified-by` is compared
  against the rule's docstring (DRIFTED). The repo already knows how to make a claim executable.
- **The lint `scrub.*` and `boundary.*` packs** — law enforcement that actually fires.

---

## 4. Requirements derived before any naming

Per the taxonomy route: capabilities the system must represent, independent of the labels in use.

| # | Requirement (a capability, not a category) |
|---|---|
| R1 | Know what exists: a complete inventory of artifacts by class, owner, and consumer |
| R2 | Know what is redundant: two artifacts answering one question, or an artifact no consumer reads |
| R3 | Know what is expired: a superseded artifact, a completed migration, a dormant decision |
| R4 | Retire safely: a destructive act that is gated, signed, reversible, and recorded as a fact |
| R5 | Detect drift from a ratified reference, and name the record that broke |
| R6 | Generate variation against an unexploited dimension, with a stated cost |
| R7 | Select on a measured fitness function in the replicator's currency |
| R8 | Retain what was selected, with evidence, and make it cheaper to reuse than to rewrite |
| R9 | Bound total surface: a budget that evolution spends and integrity enforces |
| R10 | Prove both branches work: a guard that fails when the mechanism is removed |

R1–R5 are integrity requirements. R6–R8 are evolution requirements. **R9 and R10 belong to both**
and are the reason the branches must be separate subsystems with one shared object rather than one
merged "maintenance" feature: a single loop cannot both expand and contract a budget.

---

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

## 8. Gap list

Each gap: what exists today · the mechanism that keeps it open · the least change that closes it ·
one guard · what is deliberately not built. Nothing below was implemented.

### Closable here (small code, no Chair ruling)

**G0 — One stage, two branches.** Today: `retro` is created both by `work.add_retro(why)` on a
failure and by the kernel's `_department_retros` on a metric breach; 84% of the live queue is the
first kind and 0% the second. Mechanism: `vocab.STAGES` has one `retro` and no `repair`. Least
change: add a `repair` stage to the stage vocabulary for post-failure analysis, leaving `retro` to
the evolution branch only; route `add_retro` to `repair`, leave `_department_retros` on `retro`.
Guard: a test asserting that a script-lane failure creates a `repair` stage and that a metric breach
creates a `retro` stage — two fixtures, two stage names, and `holon lint`'s `bind.stage` check
proving both stages have a brief.
*Not built:* deleting the 67 stuck rows. They are evidence; they get closed by the crew that owns
the script lane's failures, not by a migration.

**G1 — No census.** Today: 141 docs, 96 `tools/` files, 112 design records, none inventoried by
owner or consumer. Mechanism: no command reads the tree as a set of classes. Least change: one
`holon census` that renders the `[record]` rows with counts and a diff against the previous run.
Guard: `holon census --check` exits non-zero when a class in `[record]` has no rows on disk or a
tracked file has no class.
*Not built:* per-file rows. Per-class only, or the manifest becomes the biggest artifact.

**G2 — Lint is not a loop.** Today: 94 finding sites, 0 heartbeat triggers. Mechanism: no registry
entry. Least change: add `lint` to `service.triggers`' loop tuple, with a `[record] lint_every_min`.
Guard: an incident opens against `lint.errors` when a strict run reports an error; the guard test
removes one `f.add` site and asserts the incident.
*Not built:* auto-fix. A loop that rewrites the tree it audits is the worst idea in this document.

**G3 — Status vocabulary unenforced.** Today: 56% of design records have no `status:`; 7 carry free
text. Mechanism: no validator on frontmatter. Least change: one lint pack (`record.status`) reading
`vocab`-owned values, plus a `deprecated: true` allowance the README already anticipates.
Guard: `record.status` errors on a statusless record; mutation-test by deleting one `status:` line.
*Not built:* rewriting the 63 records by script. Status is a human judgment; the pack names them and
the census crew triages.

**G4 — Superseded not archived.** Today: 2 `status: superseded` records still in `docs/design/`.
Mechanism: the move is a law with no check. Least change: extend the pack in G3 to error when
`status: superseded` and the path is not `docs/archive/`.
Guard: same pack, asserted against the two live rows.
*Not built:* auto-move. Moving a record changes every link into it; the tombstone crew does it with
the link check that already exists (`ref.link`).

**G5 — No redundancy signal beyond plans.** Today: `genome.W006` catches duplicate *plans* only.
Mechanism: the check is scoped to one directory. Least change: generalize the topic key to
`docs/design/` and `tools/`, report only, never act.
Guard: a fixture with two same-topic records produces exactly one warning naming both.
*Not built:* semantic dedup. Title/keyword overlap is honest; a model's "these are similar" is not
evidence, and a false merge destroys the only copy.

**G6 — Orphaned root artifacts.** Status: **mostly closed by hand during this audit** (F3). Of
the six, five markdown files and the scratch directory are gone and strict lint is at 0 errors; the
167-byte Cloudflare 301 page remains. Mechanism: nothing consumes the finding — the queue clears
when a person notices, which is exactly the condition G2 exists to remove. Least change: delete the
remaining file; add nothing to code for these six.
Guard: `git status --porcelain` shows no untracked markdown at the repo root, and `genome.E306`
reports zero.
*Not built:* a blanket `.gitignore` for root markdown. That hides the next one.

**G7 — Write-scan cap is a constant.** Today: 5000 entries, so every script run in a large tree is
`PARTIAL`. Mechanism: a fixed bound on an unbounded tree. Least change: make the cap a function of
the reachable roots' measured size, or record the *count* scanned beside the cap so partiality is a
number rather than a flag.
Guard: a fixture tree of 6,000 files under one root yields a partial scan whose message names both
the cap and the measured file count; assert the message contains the count.
*Not built:* scanning without a bound. An unbounded snapshot would make the heartbeat's own
latency a function of the operator's disk.

**G8 — The census must cover the instance, not only the repo.** Today: an 8 KB stray `work.db` at
the instance root (F9) and nine `holon.toml.pre-*.bak` files beside the live config (F10) are
invisible to every gate. Mechanism: no check reads the instance root as a set of classes. Least
change: `holon census --scope instance` covering the artifact classes the instance is known to
carry (databases, config and its backups, run dirs, notes, skills), with `[record] keep` counts
per class, reusing `backup.prune`'s newest-N rule for the config backups.
Guard: `holon census --scope instance --check` exits non-zero when a stray `*.db` sits outside
`execution/runtime/`, and prunes to the declared `keep` without touching `holon.toml`.
*Not built:* deleting the stray db. It may be someone's only copy of something; the census names it
and a human decides.

**G13 — Config values that name a department, role or class are never resolved.** Today:
`incident_dept`'s code default is `"it"` and no such department exists (F11); the live instance only
works because its config overrides it. Mechanism: `lint` validates config *keys* (`bind.config`,
`schema.config`) but never validates config *values* that name something in the vocabulary. Least
change: one pack that resolves `incident_dept` and any other department-naming key against
`departments`, and reports an error naming both the key and the nearest real slug.
Guard: set `incident_dept = "it"` in a fixture config and assert one error; restore `executive` and
assert zero.
*Not built:* auto-correcting to a fallback. A silent substitution is how `"it"` survived this long.

### Chair-gated (needs a ruling, not code)

These four are the only places where this record cannot be closed by engineering. Each is a policy
only the operator owns, and each one **bounds the design above it** — so none of the Branch I crew
definitions or the Branch E gates can be finalized until they are answered.

**Facts you need first** (measured 2026-11-16, read-only, live instance unless marked):

| Fact | Value |
|---|---|
| Departments / employees | 10 / 28 |
| Departments with **zero** employees | 2 (`ops`, `pioneer`) |
| Open work concentrated in one department | `executive` holds **109 of 130** |
| Memory items / total `uses` / ever used | 1,706 / 8,639 / **354 (21%)** |
| Memory items never recalled | **1,352 (79%)**, of which only 12 are older than 30 days |
| Memory `superseded_by` set / `review_by` set | 161 / **0 of 1,706** |
| Memory `links` rows by relation | 36, **all `supersedes`**; zero `derived_from` |
| Skills / playbooks with a usage counter | **none** (`uses` is incremented only on memory items) |
| Audit-trail event kinds | task, org, schedule, automation, audit — **no read events** |
| Destructive-command precedent | dry-run → `--apply` → `--force`; `keys gc` quarantines before unlink |
| `[budget]` / `[metrics]` caps in force | all **0 = no cap** |
| `[healing] incident_dept` code default | `"it"` — **no such department**; live config sets `executive` |

Two of these change the shape of the answers: **79% of memory is never recalled**, and **21% of
memory carries all 8,639 uses**. The AOS is not short of signal — it is short of a decision rule
for what to do with the signal it already has.

---

**G9 — Does Branch I have destructive authority over the operator's artifacts?**

*The precedent already in the tree.* `holon gc` is dry-run by default and `apply` refuses without a
backup newer than `[retention] backup_max_age_days` (7). `holon audit truncate` refuses without
`--force` and writes the refusal into the audit trail before honouring it. And `holon keys gc` — the
most sensitive class the system touches — does not delete at all: "they move to `keys.quarantine/`,
so a recovery is a `mv`", with `--force` needed to unlink rather than quarantine.

So the kernel has already answered this question three times, and answered it the same way each
time: **dry-run → apply → escalate, and quarantine in preference to deletion.**

| Option | What it costs | What it forbids |
|---|---|---|
| **(a) standing window** — a crew may archive any artifact matching a class rule, quarantine not delete, reversible for N days, every act an audit event | a quarantine root, a restore path, an N-day sweeper, and the class allowlist that declares what is in scope | nothing. New classes are covered automatically if they inherit the window |
| **(b) per-class opt-in** via `[record]` | one config key per class, enumerated up front | automatic coverage of *new* classes — the exact property that makes the manifest load-bearing. Every new class starts inert until flipped |
| **(c) report-only forever** | nothing | Branch I never shrinks anything; the crews become a census with extra steps, which is F1 with better typography |

**Recommendation: (a), with two constraints.** Quarantine rather than unlink (copy the `keys gc`
pattern verbatim), and start the allowlist **empty** — so the blast radius is a declared list you
wrote, not an implicit consequence of a regex. This is not novel machinery: it is the
`keys gc` posture generalized from one class to all of them.

**What would change my mind:** if the tree holds artifacts whose deletion is unrecoverable even
from a backup — unpushed git history, a file no backup covers — those classes go on a
`never_archive` list and (a) excludes them. Name them and I will carve them out.

---

**G10 — What is the fitness function for a *corpus* change?**

This is the load-bearing one, and the honest answer changed when I measured the substrate.

*The signal that exists:* memory items carry `uses` and it is live — 8,639 recorded uses, 354 items
ever used, 1,352 never. Work quality is already computed: judgments per criterion, verify-pass
rate, rework rate, judge/verifier disagreement, earned authority.

*The signal that does not exist:* there is no usage counter for a skill or a playbook (I grepped;
`uses` is incremented only in `capabilities/memory.py`). There are no read events in the audit
trail. And the lineage table that would support citation — `links(from_ref, to_ref, rel)` — holds
**36 rows, every one `supersedes`; zero `derived_from`**. So "was this document cited by a later
decision" is not measurable today. My first draft of this section offered citation as if it were
available; it is not, and I am withdrawing that.

| Option | Substrate | Consequence |
|---|---|---|
| **(a) citation** | declared (`links`), **unpopulated** | becomes a real signal only after the declaration convention is actually followed — which is a behaviour change in every agent, not a feature |
| **(b) reuse** | live for memory (`uses`); **absent** for skills, playbooks, docs | works today for one class; needs one counter for the rest |
| **(c) none** | — | Branch E retains on plausibility, which is what it does now |

**Recommendation: tiered, and named per class in the manifest.**

1. **Work and memory** — reuse the counters that exist (`judgments`, `verify_pass_rate`, `uses`).
   Zero new instrumentation.
2. **Skills and playbooks** — one invocation counter, appended to a log table the way `recall_log`
   already appends one row per recall. Small, and it is the only new measurement this whole plan needs.
3. **Documents, bylaws, decisions** — `fitness: none`. They are retained by ratification (a Chair
   approval or a recorded decision), never offered as evidence of what works, and never promoted as
   a model for future work.

The third row is the part that matters. An artifact class with no fitness evidence should be
**honest about being unselected** rather than dressed in a proxy. That is the difference between an
evolution branch and a plausible-story generator.

**What would change my mind:** if you will not accept "declared but unpopulated" as a reason to
downgrade citation to `none`, then the real cost is a convention enforced on every agent's writes —
and that is a larger project than this record. Say so and I will scope it separately.

---

**G11 — Plasticity budget: how much surface may Branch E add per period?**

*The mechanism already exists and is switched off.* `[budget]` carries `max_running_per_dept`,
`max_runs_per_dept_per_day`, `max_results_per_dept_per_day`, `tokens_per_run`, `cost_per_run`, with
per-department and per-employee overrides; `[metrics] cost_per_verified_result_max` is the same
shape. **Every one of them defaults to `0 = no cap`**, including on the live instance.

The reason the caps exist is on the record. Measured 2026-11-12: `oss-growth` had 5 runs and 0
results in 24 hours while its seven scheduled operations could not start — **the failures had spent
the allowance the operations needed**. A budget is not a nicety here; an uncapped department already
starved a scheduled one.

So the ruling is two numbers, not an architecture:
- **net surface growth per period** (classes and artifacts added, minus retired)
- **concurrent experiments** (Branch E work in flight)

**Recommendation:** add the keys with the same `0 = no cap` convention every other cap in this file
uses, so the *slot* exists and the policy stays honestly unset until you name it. Shipping a knob at
`0` is not a decision deferred — it is the same thing the kernel does for every other ceiling, and
it keeps the file's one convention intact.

**What would change my mind:** if you would rather not carry an unset knob, put the number in the
evolution department's bylaws profile as prose instead. It is then enforced by the Chair's review
rather than by code — weaker, but honest, and it costs nothing.

---

**G12 — Branch staffing: new departments, or new roles inside existing ones?**

*The org already shows the failure mode this question asks about.* 10 departments, 28 employees, and
**2 departments (`ops`, `pioneer`) have no employees at all.** Meanwhile `executive` holds **109 of
130** open work items. The shape of the org is not "evenly staffed departments"; it is three
employees everywhere and a pile in the executive.

*A constraint on any new stage:* a stage is not free. `vocab.py` owns the seven stages, `contract.py`
generates the result shape, `schemas/` is generated from it, and `lint`'s `bind.stage` check requires
a brief under the performing role's skill. Splitting `retro` (G0) therefore touches vocab, contract,
schemas and the steward's briefs — that is the real cost of the smallest change in this plan.

| Option | What it costs | What it buys |
|---|---|---|
| **(a) two new departments** | bylaws profiles, heads, hiring, budgets | each branch gets its own gate and its own budget — which is the only shape in which G9's authority and G11's cap mean anything |
| **(b) new roles inside existing departments** | one profile change | cheap, but the crews inherit the executive's queue and its 109 open items |
| **(c) reuse the steward role in a new department** | one department, existing profile | the stewards already own `retro`; the crews are a specialization of work they do now |

**Recommendation: (c) for Branch I, and existing researcher/planner capacity for Branch E.** One new
department for the four crews, on the steward profile, plus experiment capacity placed in the
departments that already do research rather than in a new one. Reason: a new department with no
staff is the failure this org has already produced twice, and (a)'s budget-and-gate benefit only
arrives once someone is actually hired into it.

**What would change my mind:** if you want the branches to hold a *budget* from day one — which G11
implies — then a department is the only carrier of one, and (c) becomes (a) with the hiring plan
attached. Answer G11 first and this one mostly answers itself.

---

**How to answer these in one pass**

| | Question | If you want the branches to actually work | The honest alternative |
|---|---|---|---|
| **G9** | Who may retire an artifact? | (a) quarantine window, empty allowlist | (b) per-class opt-in — slower, still safe |
| **G10** | What proves a corpus change helped? | tiered: existing counters → one new counter → `fitness: none` | (c) none — then delete Branch E from this plan |
| **G11** | How much surface may evolution add? | a number, any number, in `[record]` | prose in the bylaws profile |
| **G12** | Who staffs the crews? | (c) steward-profile department | (a) two departments + a hiring plan |

**Ruling recorded (2026-11-16, the Chair):** the recommendations above are approved — G9 (a)
quarantine window with an empty allowlist, G10 tiered with `fitness: none` where no evidence exists,
G11 a cap expressed in `[record]` with the `0 = no cap` convention, G12 (c) a steward-profile
department for Branch I. One constraint is added and it governs every gap above:

> **The system operates autonomously on its routines and automations. The Chair architects —
> departments, profiles, budgets — and otherwise does not operate it. After setup, it must run at
> full efficacy without regressions or failures that create setbacks.**

That constraint changes how the gaps are *built*, not what they are. A crew that needs per-item
approval is not a crew under this constraint; a purge that needs a human is not a purge. So the
authority question (G9) is answered by the quarantine-plus-allowlist shape rather than by per-act
approval, and the burden shifts onto the guards: **every autonomous act must be reversible, logged,
and bounded, because nobody will be watching it.** The gap list's guard column is therefore not
decoration — it is the safety mechanism. G11's number is the one blank left: it is the only value
the Chair has not named, and it is the difference between autonomous operation and unbounded growth.

The dependency order is **G11 → G12 → G9 → G10**. G11's number decides whether the crews need a
budget; the budget decides whether they need a department; the department decides how much authority
G9 can safely grant; and G10 decides whether anything the evolution branch retains can be trusted.
Answering G10 last is deliberate — it is the one whose answer changes the least code and the most
meaning.

---

## 9. Size and sequence

| Unit | Files / surfaces touched | Size | Signal it worked |
|---|---|---|---|
| G0 stage split | `core/vocab.py`, `core/contract.py`, `schemas/`, 2 stage briefs, `execution/work.py` | M | a script failure creates `repair`; a metric breach creates `retro` |
| G6 orphans | 8 paths | S | `genome.E306` zero; `git status` clean |
| G3 status pack | `integrity/lint.py` + 63 records | M | pack errors on a statusless record |
| G4 archive rule | same pack | S | 2 rows move; `ref.link` green |
| G1 census | `cli.py`, `[record]` in `holon.toml`, `docs/BYLAWS.md` §6 | M | `holon census --check` exits 0 on a clean tree |
| G8 instance census | `holon census --scope instance`, `[record] keep` | M | stray `*.db` flagged; config backups prune to N |
| G13 name resolution | `integrity/lint.py` | S | `incident_dept = "it"` errors as an unresolvable department (F11) |
| G2 lint loop | `execution/service.py` triggers, `[record]` key | S | an incident opens on an injected lint error |
| G5 redundancy | `integrity/lint.py` | M | one warning names both duplicates |
| G7 scan bound | `execution/service.py` | M | partial message carries a count |
| G9–G12 | none — rulings | — | a decision recorded as AD-NNN |

**Shortest chain to the whole flow live end to end:** G0 (unlumps the branches — nothing else in
this list is honest until the queue stops mixing them) → G6 (proves a crew can act) → G3/G4 (proves
expiry is enforceable) → G1 (proves the census exists) → G2 (closes the loop) → G5 (proves
redundancy detection) → G8 (extends both to the instance) → then G9–G12 rulings, then staffing.

**Split by closability:** G0–G8 and G13 are closable here. G9–G12 cannot be closed by any amount of
code — each is a policy the operator owns, and defaulting any of them into an implementation would
smuggle a ruling past the review point this record exists to create.

---

## 10. Falsifiers

1. **Branch framing is wrong** if one loop already shrinks surface on a measured signal *and*
   promotes capability on a measured fitness signal, with one owner and one store. I found the
   halves in different modules with no wire (F1).
2. **The matrix is wrong** if two cells provably trigger the same action on the same artifact —
   e.g. if the redundancy crew and the tombstone crew must both act on a duplicate before anything
   can be retired. Then they are one crew and the matrix over-subdivides.
3. **The manifest is wrong** if a class cannot be given a consumer: if half the classes' honest
   `consumer` value is `none`, the manifest is a description of a system that does not have
   consumers, and the real gap is upstream of maintenance.
4. **The fitness-function gap (G10) is fatal** if the operator will not accept citation or reuse as
   the currency — because then Branch E has no selection, and the correct answer is to build only
   Branch I and say plainly that the AOS heals and does not evolve.
5. **The audit is wrong** if the 67 undrained retros are evolution-queue items rather than
   mislabelled failures. **Checked, and it resolves against my first framing:** classified by
   `blocked_reason`, 57 are script/exec failures, 7 carry no reason, 3 other, and **0 are metric
   breaches** — with 56 of the 67 carrying the write-scan cap text. The queue is the script lane's
   failure sink wearing the evolution stage's name (F5). Consequence: the evolution actuator is not
   demonstrably under-capacity; what is proven is that the two branches share one stage and the
   heal side has filled it. **So the first thing to build is not Branch E — it is the stage split
   (G0).**

---

## 11. Not checked

- The instance's capabilities tree (14 trees, hundreds of Python files) — read only through
  `holon_status` and `holon_tasks`, never opened.
- The overlay repository (`docs/STATUS.md`, private design records) — out of scope by law 10, and
  the A-side boundary record was not read.
- `adapters/` internals beyond the file inventory; no harness was exercised.
- Backup/restore against a real failure; the restore path was read, not run.
- Whether the 63 statusless design records are statusless because they predate the vocabulary or
  because the vocabulary was abandoned — a git-history question I did not run.
- The KB, ventures, community-pulse and command-center subtrees named in recent design records.
- Anything about the B-side program. Nothing here is evidence about it.