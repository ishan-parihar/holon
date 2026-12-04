---
status: proposed
date: 2026-11-14
---

# The system-integrity coupling: AD/RG records bound to executable checks

**Date:** 2026-11-14 · **Status:** design, nothing here is built · **Scope:** the Holon instance
only

## 0. The problem, measured

The instance holds **91 decision/regression records** in markdown, with YAML frontmatter (`ID`,
`Title`, `Description`, `Status`, `Date`, `Deciders`), spread across seven capability trees:

| owner | records | of which RG |
|---|---|---|
| strategy | 34 | 18 |
| crm | 26 | 5 |
| campaigns | 17 | 3 |
| studio | 10 | 0 |
| infra | 9 | 0 |
| logbook | 7 | 0 |
| identity | 5 | 0 |
| **total** | **91** | **25** |

**Measured binding coverage: 0 of 91.** Fifteen records are *named* in code, and all fifteen are
string literals in one lookup table (`sourcehound-gates.py`: `"SE-AD-004": "credit-unit-per-call-
not-per-retrieval"`). A name in a dict is a citation, not an enforcement path — nothing runs when the
rule breaks.

**So the corpus's real size is 0.** Ninety-one files describe rules; none of them falsifies anything.
This is the failure the audit brief names: a rule enforced only by code behaviour stays true while the
code drifts, and a corpus whose rules carry no binding is a museum.

**The concrete case.** `CP-RG-008` records that the compass store passed validation at 100/100 while
8 of 19 strategies referenced wrong-domain intakes, 10 personal-brand strategies shared one lens, and
2 strategies were exact duplicates. Its own root-cause sentence names the falsifier: *scoring was
depth-based, not accuracy-based*. That falsifier — "resolve every lineage ref in the store; a dangling
ref is a violation" — is three lines of code and does not exist.

---

## 1. The principle

**A rule is either enforced by a check or it is prose, and the difference must be visible on the
record itself.**

Three consequences, and they are the whole design:

1. **Every record declares its falsifier**, or declares that it has none. There is no third state —
   "no field" is not allowed, because an absent field is indistinguishable from a rule nobody has
   got round to.
2. **The falsifier is a registered rule id, not a path.** A path is free text: a typo produces a
   check that never runs and a record that reads bound. An id either resolves to a function or the
   record is reported **UNBOUND** — the failure is the point.
3. **A check nobody runs is prose with extra steps.** The runner is wired into the existing gate
   (`capability doctor`), not shipped as a separate command. An integrity system whose entry point is
   a thing you must remember to run is a report.

---

## 2. The record

A record gains one frontmatter field. Example, from `CP-RG-008`:

```yaml
---
ID: CP-RG-008
Title: "Intake lineage distortion / shared-lens fan-out passed silently at 100/100"
Severity: Critical
Status: Active
Date: 2026-08-12
Check: strategy.lineage_refs_resolve     # <-- the only addition
Falsified-by: "a strategy whose intake_ref, lens_ref or ideation_ref does not resolve"
---
```

**`Check`** is a rule id, or the literal `prose`. `prose` is a positive declaration — this record
states a choice or a rationale and claims no invariant — and it is what keeps the other 66 AD records
honest rather than fake-bound.

**`Falsified-by`** is one sentence in the record's own words, and it is what the check's docstring
must match. It exists because a rule id alone lets a check drift into proving a proxy: the id says
`lineage_refs_resolve`, the function checks that every strategy has *a* ref (present), and the record
believed it was protected against *wrong-domain* refs (resolved). The sentence is the contract; the
function is checked against it.

---

## 3. The rule registry

One module per capability, beside the code it guards:

```
capabilities/strategy/brick/checks.py
capabilities/crm/brick/checks.py
capabilities/campaigns/brick/checks.py
...
```

```python
from holon.integrity.rule import rule

@rule("strategy.lineage_refs_resolve", falsifies="CP-RG-008")
def lineage_refs_resolve(k) -> list[str]:
    """Every strategy's intake_ref, lens_ref and ideation_ref resolves to a real record.

    CP-RG-008: 8 of 19 strategies referenced wrong-domain intakes and the store validated 100/100.
    """
    out = []
    for s in k.wconn.execute("SELECT id, intake_ref, lens_ref, ideation_ref FROM strategies"):
        for field in ("intake_ref", "lens_ref", "ideation_ref"):
            if s[field] and not k.wconn.execute(
                    "SELECT 1 FROM intakes WHERE id=?", (s[field],)).fetchone():
                out.append(f"{s['id']}: {field}={s[field]} does not resolve")
    return out
```

Three properties, each load-bearing:

- **A rule returns its violations.** Empty means it holds. There is no boolean, because a boolean
  cannot say *which* record broke, and an integrity report that says "1 failure" is a riddle.
- **The decorator registers the id at import.** The registry is the set of imported `checks.py`, so a
  rule cannot exist on paper only: an id with no function is an id that never registers, and the
  record that names it reports UNBOUND.
- **The docstring is the falsifier.** The runner compares it against the record's `Falsified-by` and
  reports a mismatch — a check that proves something other than what the record says is worse than no
  check, because it buys confidence the rule cannot earn.

---

## 4. The runner

One command, wired into the gate:

```
holon cap integrity [--unit SLUG] [--json]
```

For every record in the instance it resolves `Check:` and produces exactly one row:

| state | meaning |
|---|---|
| **HOLDS** | bound, and the check returned no violations |
| **VIOLATED** | bound, and the check returned violations (each named) |
| **UNBOUND** | `Check:` names an id no module registers |
| **DRIFTED** | bound, but the check's docstring does not match the record's `Falsified-by` |
| **PROSE** | `Check: prose` — a declared choice, no invariant claimed |

Exit code: non-zero on VIOLATED and UNBOUND. DRIFTED and PROSE are reported, not gating — a drift is a
warning that a check is proving the wrong thing, and prose is a legitimate state.

**Where it runs.** Two places, and both are required:

1. **`capability doctor`** — so the per-tick gate carries it. The doctor is already the static
   integrity pass a fleet can run, and this is static integrity: does every rule still have its check.
2. **A per-unit smoke** — `capabilities/<unit>/brick/checks.py` is importable on its own, so the
   unit's own smoke test can run its rules against a fixture store without the whole instance.

**The scale.** 91 records, 25 of them RG. Twenty-five checks to write, plus as many AD records as
state a live invariant. The runner is a walk plus a dict lookup; it is not a bottleneck.

---

## 5. The measurement, and the triage

The headline number is **bound and holding + bound and violated**, reported against the total:

```
91 records · 25 RG · 83 AD
  bound and holding:   N
  bound and violated:  M      <- these are the bugs the corpus has been describing
  unbound:             K
  drifted:             J
  prose:               P
```

**The triage rule, stated plainly: bind only the invariants that are still true.**

- **All 25 RG records get a check.** That is what RG means — a bug that must not return. An RG with
  no check is a story about a bug, and the next person reintroduces it.
- **The 83 AD records split three ways.** Those that state an invariant the code must keep get a
  check. Those that record a choice with no observable falsifier ("we chose X over Y") are `prose` —
  and they are the majority. Those that state an invariant which is *no longer true* are **retired**,
  not bound: binding a dead rule manufactures a permanent failure that trains the reader to ignore the
  report.
- **The migration is per-unit, in the order the records are owned.** strategy (34) → crm (26) →
  campaigns (17) → the rest. Each unit's rules live in its own `checks.py`, so the work is
  parallelisable and each unit's smoke proves its own.

---

## 6. What makes it a coupling rather than a lint

The difference is ownership and locality, and both are checkable:

- **A record and its check live in the same tree**, versioned together, owned by the same unit. A
  change to the rule and a change to its check are one commit or they are a drift.
- **The check fails when the record's invariant breaks**, not when the linter's opinion changes. The
  falsifier is the record's own sentence.
- **The absence of a binding is a property of the record**, reported per record, so the corpus cannot
  decay silently — the failure mode today, where 91 files describe rules and nothing runs.

And the honest limit: **this binds the invariants that are still true and checkable.** Most of the 91
will end as `prose`, because most decision records record choices rather than invariants. That is not
a shortfall — it is the measurement that tells the operator which rules the system actually enforces,
which is a number nobody has today.

---

## 6b. What the first four bindings proved

Four records, four shapes. The corpus's rules are not one kind, and a coupling that handled only one
would have reported the other three as prose by default:

| record | shape | what the check does | result |
|---|---|---|---|
| CP-RG-008 | a data validator | runs `compass validate all-lineage`, returns its blocking findings | **VIOLATED** — 3 findings |
| CP-RG-011 | a path equality | resolves both entry points' `DATA_DIR` and compares them | **HOLDS** |
| CP-RG-013 | a numeric invariant | reads `drift_score`/`orphan_projections`, and requires a nonzero exit when either is set | **HOLDS** |
| CP-RG-014 | an exit-code contract | reads `counts`, computes the exit the rule requires (0/1/2), compares | **HOLDS** |

**Three of four hold, and that is the point.** A coupling that could only report violations would be a
bug-hunting tool. A rule that HOLDS is the evidence the invariant is still true — the half of the
report that tells an operator they can stop looking. After four bindings the corpus is **4 of 91
enforced**, and the number moves for the right reason.

**Two defects in my own checks, both caught by running them.**

- CP-RG-011 pre-applied a `.parent` and then N more, resolving one level above the store and reporting
  a violation on a pair that agrees. `os.path.dirname` applied N times to a *file* is N parents from
  the file, not N+1.
- CP-RG-014 read `findings`/`errors`, keys the report does not carry (`counts` and `worst_offenders`),
  so it saw "no findings" and flagged a lint that was obeying its own rule exactly. The rule it states
  is exit 0 (all OK) / 1 (WARNs only) / 2 (any ERROR), and the store had 20 WARNs and 0 ERRORs — so
  exit 1 is correct and the check was wrong.

Both are the failure mode this design is built against: a check that proves a proxy. The record said
"exit by worst level"; the check verified "no findings were seen". Only running it against a store
whose answer was known showed the difference.

---

## 7. What this does not do

- **It does not make the 83 AD records enforceable.** Most are choices; forcing a check onto a choice
  produces a check that proves nothing and a reader who trusts it. They stay prose, and the report
  says so.
- **It does not retire a dead rule.** A record whose invariant is no longer true must be retired by a
  person; binding it would manufacture a permanent failure.
- **It does not replace the lint pack.** The lint pack (9 rule families, 21 current errors) checks
  structure: does a manifest resolve, is a fence closed, is a path live. The integrity coupling checks
  *the rules the capability's own records state*. They are different questions and both are needed.
- **It does not run on a schedule.** The doctor runs per tick; a separate recurring integrity pass
  would be a second cadence for the same question.