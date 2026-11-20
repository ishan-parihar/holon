# E-ANALYSIS — the two drives as code, and where they do not meet

## E1 — Agape, and what it actually does

`holon/integrity/` is 14 modules and 7,064 lines. It has a rubric (`lint.py`, 24 packs, 58 rules), live-state
checks (`doctor.py`), conformance (`conformance.py`), backup and restore, and `balance.py`.

Agape's **effectors** are real and they run: `lint --strict` is the gate, the heartbeat runs the
doctor every `doctor_every_min`, and a failing check opens an incident. This drive is armed, and it
is the only one that is.

## E2 — Eros, and what it actually does

`holon/execution/variation.py` is 880 lines and 35 functions. It holds the Differentia (what was
tried, on which dimension, at what cost), the Assay (fitness before and after, `min_samples`), and
the three gates: nothing retained without an assay, nothing promoted past a skill without N
independent successes, every graft reversible. It also has the collision refusal that stops two
variations writing one path, and a version that follows the one before it.

**Eros is built.** It is not a stub, and it is not a vocabulary. What it is not, is *armed*: the
intake that would open experiments is `0`, and `balance.py` — the only thing that would weigh the two
drives — prints.

## E3 — the joins, stated as joins

A **join** is a place where two things exist and nothing carries a value between them. The candidates,
measured:

| join | what exists on each side | what carries a value between them |
|---|---|---|
| **J1 the arbiter → the drives** | `balance.py` computes four readings; `variation.py` can open and assay experiments | **nothing.** `reading()` returns a dict; no code reads the dict to decide |
| **J2 an integrity finding → a durable artifact** | `lint.py` produces findings; `REGRESSION.md` + `ref.guard` records a finding with its guard | **a human.** Nothing turns a finding into a rule, a check, a brief line or a memory lesson |
| **J3 a new class → its expiry and fitness** | `manifest.declare()` writes a class row; `balance.py` reads `expiry` and `fitness` back | **nothing refuses.** A class with neither is reported, not refused |
| **J4 the record manifest ↔ Branch I** | `record_manifest` (0033) has the columns; `variation.py:630` declares rows | **nothing sets `expiry` or `supersedes`** from the integrity side in the paths measured |
| **J5 the tick ↔ the arbiter** | the heartbeat runs five loops; the design wants "one reading per tick" | **the tick calls no arbiter.** All five loops are Agape's or neutral |

**J2 is the one the plan's D1 was reaching for**, and it is not a stage. A finding becoming a
permanent artifact is a write to a different substrate — a lint rule, a doctor check, a brief line, a
memory row. Stages move *work*; this moves *knowledge*. Framing it as `task_class='variation'` puts a
knowledge-write into a work graph built to move tasks, which is why the vocabulary does not have the
member and why adding one would be the wrong repair.

## E4 — what the separation currently prevents, and would be lost by joining

| property | what enforces it today | what a join puts at risk |
|---|---|---|
| an integrity finding cannot cause an evolution | nothing joins them | **a wrong finding can cause a wrong graft.** The arbiter's reading is only as good as the finding that fed it |
| the drives cannot starve each other | they are separate cadences | a joined arbiter with no floors trades one starvation for another |
| Eros cannot act on an unmeasured claim | the intake is disarmed | arming J1 without denominators makes the arbiter a preference with a schedule |
| the manifest's two writers cannot collide | disjoint fields, one writer per database (law 3) | a join that has Agape writing Eros's fields breaks the property the manifest exists for |

The fourth row is the one with a law behind it: **law 3 says one writer per database**, and the
manifest's design depends on two writers with disjoint fields. A join must respect that, not route
around it.

## E5 — the shape of the answer this pack expects

Not "build the arbiter" — `balance.py` already computes it. Not "add a stage" — the edge is a write,
not a passage. **J1, J2 and J3 each need one writer, one reader and one refusal** — but they are not
the whole set, and an earlier draft of this section said "the joins are J1, J2 and J3" as if E3 had
not just named five. J4 and J5 are not optional either:

- **J4** (the manifest's Branch I side) is what would ever populate the `expiry` and `supersedes`
  columns that `balance.py:272-298` reads. Without it, J3's reading has a permanent blank column.
- **J5** (the tick → arbiter) is what makes J1 autonomous. Without it the arbiter is a command a
  human runs, which is the state today.

So J1–J3 are the *smallest* set that connects what exists, and J4–J5 are what make the connection
*durable*. A proposal that builds only J1–J3 gets a working arbiter that nothing calls.
J1 needs a decider that reads the reading. J2 needs a producer that turns a finding into an artifact.
J3 needs a refusal at declaration time.

Those three are the smallest set that connects what exists. A proposal that names a fourth mechanism
should say why these three are insufficient.

## E6 — architectural fragmentation, measured

The request asks about fragmentation specifically. The measured answer has three parts, and only one
of them is a defect.

### E6.1 The code is not fragmented, and this is measured twice

`research/audits/context-pack-2026-11-19-agentic-experience/census_execution.py` found **21 modules,
13 module-scope edges, zero non-trivial strongly-connected components** — a sparse acyclic hub around
`service` (fan-out 5), with co-change pairs that are already distinct concerns. A DAG is not
fragmentation; it is the opposite.

An earlier review round built a fragmentation case on "11 files against 13 names". The real count is
**21**, and the gap was in the *prose*, not the tree. **As a property of the code, fragmentation is
absent.** Any recommendation that treats it as present should say what the census missed.

### E6.2 The drives are asymmetric in the tree, and that is the real fragmentation

| drive | where it lives | shape |
|---|---|---|
| **Agape** | `holon/integrity/` — **14 modules**, 7,064 lines | a directory: a rubric, a live-state checker, conformance, backup, a balance reader |
| **Eros** | `holon/execution/variation.py` + `manifest.py` — **2 files of 21**, 880 + 271 lines | two files inside a directory whose other 19 modules belong to the work graph |

So the two drives the whole design is about are **not two comparable things in the tree**. One is a
layer with its own module; the other is a pair of files that happen to sit in the execution layer
among modules that have nothing to do with evolution. A maintainer looking for "the evolution drive"
finds a filename, not a home.

That is fragmentation: not too many pieces, but **one concern with an address and one without**.

### E6.3 The map is the other half of it

`AGENTS.md` gives `holon/execution/` **one table row** that groups eight concerns into a single
semicolon-separated list: the adopted-registry, failure analysis, the Record Manifest, the department
archive, Branch E's Differentia + Assay + gates, the venture builder, the instance config, the run
policy. Eight concerns in one row is the prose form of the same asymmetry — the row exists because the
tree has 21 files and the map has one line for them.

### E6.4 The documentation layer, and why it is a fragmentation finding rather than housekeeping

**59 of 134** design records have no `status:` field at all, and the lint reports them as 64
`record.status` warnings. A record with no status is a record whose *authority* is unstated: a reader
cannot tell whether it is proposed, executed or superseded without reading the whole thing. That is
fragmentation of a different substrate — the same concern, stated 134 times with no index between
them.

### E6.5 What this means for the joins

J1–J3 are joins between *mechanisms*. E6.2 is a join that is missing at the **address** level: Eros
has no home the way Agape has one. A recommendation that gives the drives comparable addresses — the
same kind of place in the tree, named the same way — is a prerequisite for J1, because an arbiter
that weighs two drives needs two things it can name symmetrically.
