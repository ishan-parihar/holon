---
title: The two drives in tandem — can this architecture operationalize Agape and Eros?
date: 2026-11-18
status: proposed
tags: [self-healing, self-evolution, integrity, plasticity, coupling, arbiter, tandem]
---

# The two drives in tandem — can this architecture operationalize Agape and Eros?

**Question asked:** with no plasticity budget on the system's transmutation and transformation
aspects, can the current architecture make the healer (integrity, the immune system) and the
evolution/expansion mechanisms work **in tandem**, so the two drives — Agape and Eros — balance and
internalize, producing the optimal tension for effective and efficient evolution *and* integrity?

**Answer: no. Not yet, and the gap is specific rather than diffuse.** The coupling object the design
itself names as "the entire coupling" does not exist in code. Branch I is built, automated and rich.
Branch E is two configuration knobs and one loop. Between them there are **zero edges**. And with
the plasticity cap now removed by ruling, nothing at all regulates how the two draw on the shared
budget — the cap was the only regulator, and deleting a regulator without installing its replacement
is the one outcome worse than either drive alone.

This record does not ask for a cap. It asks for an **arbiter** — a balance controller — and for the
coupling object that makes each drive's output the other's input.

**Coverage.** Revision `f15eb49`, single reader, no subagents. Read: `execution/service.py`
(`triggers`, `metrics`, `DEFAULT_CONFIG`), `integrity/{lint,doctor,gc}.py`, `capabilities/{memory,
context,playbooks,skills}.py`, `bylaws/units.py`, `grading.py`, plus the live instance's
`memory.db` and `work.db` read-only via `immutable=1`. Counts below are re-derived at this revision,
not carried forward from the 2026-11-16 record.

---

## 1. The ruling this audits

> I do not want to put any kind of plasticity budget on the systems transmutation and transformation
> aspects when the self evolution and healing is happening. The key is to ensure that both the
> healer and the system integrity immune system and the evolution, expansion and feature upgrade
> mechanisms should work in tandem with each other so that those two drives, Agape and EROS, can
> effectively balance and internalize everything effectively.

Two consequences follow immediately, and they are load-bearing for everything below.

**First, G11's recommendation is withdrawn.** The record proposed a hard cap on concurrent
experiments and net surface growth. That proposal is superseded: a cap on Eros bounds the drive the
Chair is asking to strengthen.

**Second, removing the cap removes the only existing regulator.** `[budget]`'s six ceilings are the
only mechanism that bounds either drive's claim on shared capacity, and they are shared, not
per-drive — measured 2026-11-12, an uncapped department already starved a scheduled one (`oss-growth`
ran 5 times with 0 results while its seven scheduled operations could not start). Without the cap,
**nothing** decides how much repair and how much exploration happen. A cap replaced by nothing is not
freedom; it is a system where whichever drive shouts loudest wins.

So the design question is not "how much may Eros take". It is: **what decides the split, per period,
on evidence, without a human?**

## 2. The two drives, in this system's own terms

| | **Agape** — Integrity | **Eros** — Evolution |
|---|---|---|
| Charter | keep what exists true, and remove what is no longer true | find an unexploited dimension, vary, select, retain |
| Verbs | audit, quarantine, supersede, expire, prune, repair | vary, assay, graft, promote, rollback |
| Question it answers | *is this still correct and still needed?* | *what should exist that does not?* |
| Failure it causes alone | ossification — a perfectly consistent system that never moves | accretion — growth nobody can trust or maintain |
| Substrate it owns | `expiry`, `supersedes` | `fitness`, new classes |

The design's own statement of the coupling is exact and worth repeating because nothing implements
it (§5.3 of `2026-11-16-self-healing-and-self-evolution-architecture.md`):

> Two branches, one object, disjoint verbs: **Branch I may set `expiry` and `supersedes`; Branch E
> may set `fitness` and add a class.** Neither may edit the other's fields. This is the entire
> coupling, and it is what makes "scale infinitely" a property rather than a hope: adding a class is
> Branch E's move and it *immediately* creates Branch I's census row, redundancy check and expiry
> condition. The new capability is born with its own immune surveillance.

That is the tandem: **one object, two writers, disjoint fields.** Eros creates; the act of creation
installs Agape's surveillance on the new thing. Agape ages and retires; the retirement frees the
surface Eros needs to move into. Neither can starve the other because each one's output is the
other's input.

## 3. Findings

### F1 — The coupling object does not exist. *(confirmed)*

`Record Manifest`, `Differentia`, `Assay` and `Graft` appear **only** in the design record. A grep
across `holon/` returns zero hits for all four; the only `manifest` hits are `portability.py` and
`isolation.py`, which are unrelated. `expiry` in `service.py` is **lease** expiry (lines 1326, 2756),
not manifest expiry.

So the mechanism the design calls "the entire coupling" is documentation. There is no shared object
on which Branch I holds two fields and Branch E holds two others.

### F2 — The drives are asymmetric by an order of magnitude. *(confirmed)*

Measured at this revision:

| | Branch I (Agape) | Branch E (Eros) |
|---|---|---|
| Heartbeat loops | **9** of 11 (`incidents`, `failure incidents`, `build regression`, `guards`, `invariants`, `probation reviews`, `department retros`, `doctor`, `backup`) | **1** (`playbook refinements`), and it varies *existing* playbooks |
| Static gates | **20** lint packs, **110** doctor checks | none |
| Metrics | 0 of 12 named for either drive | 0 of 12 |
| Config surface | `[healing]` — 9 keys, all active | `novelty_slots=2`, `grading.novelty_min_verified=3` |
| Deletion authority | logs (`episodes`, `recall_log`, `context_log`, `usage_log`) | — |
| Variation ledger | — | none |
| Fitness function | — | none |
| Promotion path | — | rungs exist (skills, playbooks, bylaws TOML, genome kinds); **no ladder between them** |

The 12 metrics (`first_pass_rate`, `verify_pass_rate`, `rework_rate`, `gate_latency_h`,
`rejection_rate`, `cycle_time_h_by_stage`, `backlog`, `research_reuse`,
`cost_per_verified_result`, `rubric_agreement`, plus `dept` and `budget` as keys) all measure the
throughput, quality or cost of **existing** work. Not one measures what either drive did.

Branch E is therefore not "the plasticity branch". It is **variation within the existing**: novelty
slots in a brief, a grading term, and refinement of protocols that already exist. Nothing in the
kernel creates new surface autonomously — there is no path that adds a class, a capability or a
mechanism.

### F3 — Zero coupling edges. *(confirmed)*

Neither drive reads the other's output:

- `holon/integrity/` never calls `memory.add_item` or `add_episode`. An integrity finding becomes an
  incident; the incident closes when the symptom is gone. Nothing structural is learned.
- `gc` deletes by retention window only. It never consults what is still used, still novel, or still
  load-bearing.
- The only writes into memory from the kernel are `service.py:908` (a Chair question/decision) and
  `:1630` (an artifact pin). Lessons come from run consolidation, not from integrity.
- Nothing in Branch E declares what Branch I should watch. There is no "a new capability was added,
  add its census row and expiry condition" edge anywhere.

**Agape and Eros do not currently touch.** They share a database and a budget and nothing else.

### F4 — The immune system has no authority over the substrate where views live. *(confirmed, live)*

Branch I prunes logs and does not touch items:

| Live measurement (`memory.db`, 2026-11-18) | |
|---|---|
| live items | **2,374** |
| never recalled (`uses=0`) | **1,795 (76%)** |
| retired or superseded | **43 (1.8%)** |
| items with `review_by` set | **0** |
| `links` rows | 43 — **all `supersedes`**; zero `derived_from` |

The Chair's immune metaphor requires **the purging of outdated views**. Outdated views live in
`items`, and nothing ages an item: `gc` has no window for the table, `retire` is a Chair command, and
the M-7 review machinery I built is switched off because `[memory] review_days` defaults to `0`.

So the immune system cleans the lymph and never touches the tissue. 76% of organizational memory has
never been recalled and will never be retired by anything.

The single-relation `links` graph is the same finding in another shape: with only `supersedes`, there
is no record of **internalization** — nothing says "this later item was derived from that one", which
is precisely the edge a tandem would produce.

### F5 — No balance vocabulary, and no arbiter. *(confirmed)*

A grep for `tension|duty cycle|set.?point|agape|eros|appetite` across `holon/` returns **zero**
kernel hits (the only `Agape`/`Eros` mentions in the repo are brand archetypes in a ventures design
record — a different subject, and stack B's vocabulary, not this kernel's).

There is no reading of how much repair versus how much exploration happened, no ratio, no set point,
no arbiter that shifts the split. With the cap removed (F5's premise), **there is no regulator at
all**. Both drives draw on one uncapped `[budget]`.

### F6 — The promotion ladder has rungs and no ladder. *(confirmed)*

The stores exist at every rung the design names: `holon/skills/` (skills library), `capabilities/
playbooks.py` (protocol + rubric as a versioned department skill), `holon/bylaws/*.toml` (law),
`genome/kinds/` (blueprints). There is no function that moves an artifact up a rung on evidence, and
no `promote` in `playbooks.py` or `skills.py`. `bylaws/units.py` has no `add_capability`/`declare`.

Without the ladder, Eros cannot retain anything permanently, which means its output is always
provisional — and provisional output is exactly what Agape should be suspicious of. The two drives
are not in tension; they are **not in contact**.

### F7 — No internalization, in either direction. *(confirmed)*

- **Agape → Eros:** an integrity finding of a *class* produces an incident and no permanent
  improvement. When I found this session that `[healing] incident_dept` named a nonexistent
  department, the fix was a lint pack (`config.name`) — added by hand, by me, after a human-shaped
  investigation. Nothing in the system would have produced that rule.
- **Eros → Agape:** a new class is born with no expiry, no fitness requirement and no census row.
  Nothing ages it, nothing measures it, nothing retires it.

Internalization is the Chair's word for the loop closing. It is open at both ends.

### F8 — The precondition is still unmet. *(confirmed)*

G0 (split `retro` into `retro` for failure analysis and `repair` for remediation) is not built. The
design is explicit that this is a precondition and not an option: *"every Branch E loop reads a
queue it does not own and every Branch I loop writes to a stage it cannot drain."* Until it lands,
any Branch E mechanism built on top would read Branch I's queue.

## 4. What optimal tension requires mechanically

No cap. Four mechanisms, in dependency order.

**4.1 An arbiter, not a ceiling.** One reading per tick, computed from what the drives actually did:

- **repair load** — open incidents, guard failures, invariant breaches, rework rate, backlog age
- **integrity debt** — items past `review_by`, unverified results, capabilities with no fitness
  evidence, classes with no expiry
- **exploration rate** — experiments opened, variations tried, promotions survived at 1 and 3 months
- **exploration debt** — stated shortfalls with no experiment against them, repeated manual workarounds

The arbiter's rule is a ratio, not a limit: **shift the shared budget toward repair in proportion to
integrity debt, and toward exploration in proportion to exploration debt.** Both floors stay
non-zero — a reserved repair allowance (the bundle's `other_allowance` already does this for
memory) and a reserved novelty allowance (`novelty_slots` already does this). Tension is the
simultaneous presence of both floors; the arbiter moves the discretionary middle.

**4.2 The Record Manifest — one object, two writers, disjoint fields.** One row per artifact
**class**, not per file: `class`, `carrier`, `owner`, `consumer`, `expiry`, `supersedes`, `fitness`,
`surface`. Branch I writes `expiry` and `supersedes`. Branch E writes `fitness` and may add a class.
Neither writes the other's fields. Adding a class creates the census row, the redundancy check and
the expiry condition **in the same transaction** — the new capability is born surveilled.

**4.3 Internalization, both directions.**

- *Agape → Eros:* an integrity finding that names a **class** of defect must produce a permanent
  artifact — a lint rule, a doctor check, a brief line, or a lesson in memory — in the same commit
  that closes the incident. A finding that recurs twice with no such artifact is itself a finding
  (the system failed to learn).
- *Eros → Agape:* every new class declares `expiry` and `fitness` at birth. A class without both is
  refused by lint, exactly as a config key without a BYLAWS row is refused today.

**4.4 The variation ledger and the assay.** The Differentia records what was tried, on which
dimension, at what cost; the Assay records fitness before and after, with `min_samples` — the same
rule metrics already use. Nothing is retained without an assay; nothing is promoted past a skill
without N independent successes; every graft is reversible. These three gates are what separate
evolution from accretion, and none exists.

**G0 remains first.** The arbiter can be built without it; the manifest and the Branch E effectors
cannot.

## 5. Ranked remediation

| # | Item | Depends on | Size | Signal it worked |
|---|---|---|---|---|
| 1 | **G0** `retro`/`repair` stage split | — | M | a script failure creates `repair`; a metric breach creates `retro` |
| 2 | **Balance reading** — the four measures above, one function, reported per tick, no gate | — | S | `holon status` prints repair load vs exploration debt and the split it implies |
| 3 | **Record Manifest** + disjoint-verb lint | 1 | M | adding a class without `expiry`/`fitness` fails lint; Branch I cannot write `fitness` |
| 4 | **Agape → Eros edge** — a class-finding must leave a permanent artifact | 2 | S | a recurring finding with no artifact raises its own incident |
| 5 | **Branch E intake + Assay + Differentia** | 1, 3 | L | nothing retained without an assay; nothing promoted without N successes |
| 6 | **Promotion ladder** skill → playbook → bylaw → law | 5 | M | a graft is reversible and recorded |
| 7 | **Memory expiry** — a retention condition for items, not only logs | 3 | S | `review_by` populated; 76% never-recalled stops growing |

Item 2 is deliberately first among the new mechanisms and deliberately **not a gate**. A balance
reading that gates anything before it has been observed for a period is the volatile-half mistake: it
goes red for reasons that have nothing to do with drift, and the reader learns to skim it. Print it,
watch it for a period, then decide what it should gate.

## 6. Falsifiers

1. **F1 is wrong** if a manifest exists under another name. Test: find any table, TOML or registry
   that declares `expiry` and `fitness` per artifact class, with a writer for each. I grepped for
   all four names and for `expiry`; lease expiry is the only `expiry` in code.
2. **F4 is wrong** if something does retire memory items. Test: `SELECT count(*) FROM items WHERE
   superseded_by IS NOT NULL` returns 43, and every path to `superseded_by` is `retire`,
   `retire_artifacts`, or supersession on re-add — all Chair- or consolidation-initiated.
3. **The arbiter is unnecessary** if the shared budget is never contended. Test: two departments
   competing for one allowance; the 2026-11-12 `oss-growth` measurement already shows it happens.
4. **The tandem is already present informally** if integrity findings reliably become lint rules.
   Test: of this session's integrity findings, how many produced a permanent artifact without a
   human asking? One (`config.name`), and only because I was auditing.

## 7. Not checked

- Stack B (the venture runtime) entirely — law 10. The `Agape`/`Eros` brand-archetype record belongs
  to that stack's vocabulary and is not evidence here.
- Whether the arbiter's four measures are the right four. That is a design question, and the honest
  position is that the first reading will be wrong in some way; it is cheap to change and expensive
  to omit.
- The ventures import, the Notion mirror, the jcode seam.
- Any performance or load behaviour — this record is about mechanism presence, not cost.