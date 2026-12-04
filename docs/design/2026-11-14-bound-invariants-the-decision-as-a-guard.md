---
status: executed
date: 2026-11-14
---

# Bound invariants: the decision as a guard — 2026-11-14

**The question.** The organism carried 67 architecture decisions (ADs) and 29 regression
guards (RGs) as documents. The new architecture does not need that corpus — most of it is
stale, and a decision nobody executes is a preference with a date on it. But the *idea*
underneath the corpus is the one thing an agentic OS cannot do without: **a lesson learned
once must be enforced forever, by the system, not by an agent remembering it.** This record
red-teams that idea against what Holon actually has, and proposes the upgrade: every
invariant that matters becomes a *bound* record — a decision with an observable falsifier
and a check that runs on the heartbeat — so the architecture proves itself every tick
instead of being re-read by whoever happens to be on shift.

## 1. What the AOS has today (measured 2026-11-14)

| Surface | Count | What it is |
|---|---|---|
| `docs/REGRESSION.md` (the ledger) | **373 rows** | every defect a real run found, each naming the `test_*` that guards it; `holon lint ref.guard` fails if a row names a test that does not exist |
| `docs/design/*.md` (the design records) | **89** | the architecture's reasoning, dated, prose |
| `docs/decisions/` (the AD corpus) | **0** | the slot exists (a README + a mint script) and has never been filled |
| `AGENTS.md` (the laws) | 13.5 KB | the handful of rules every agent reads |
| `[checks.class]` (the check classes) | **0** | the commands the heartbeat may run on the Chair's behalf |
| the `guards` table (registered guards) | **0** | the K-2 registry: an incident fix's guard, re-run every heartbeat |
| `holon doctor` categories | **~75** | the instance invariants (graph, isolation, backup, scope, smoke, audit…) |
| the capability manifests' service probes | **46** (44 green after today's repairs) | "this capability answers its own contract" |

**The reading.** The *memory* is rich and the *enforcement* is empty. The ledger binds
defects to tests — but a test runs at release, not on the heartbeat. The design records bind
nothing at all. And the one mechanism that *does* run on the heartbeat — K-2's guard, which
re-checks a fixed defect forever — has **zero entries**, because no `[checks.class]` command
has ever been authored. The machinery the upgrade needs is already built and switched off.

## 2. The red-team: does an AD/RG corpus buy resilience?

**Where the corpus idea fails (the honest case against it):**

1. **Prose decays.** The organism's RGs were enforced by *code behavior* and prose: the
   campaigns surface gate (CAM-RG-001) was enforced by the campaigns CLI's own checks, and it
   was **open by accident** — nothing ran it, so nobody knew. A rule that is only written down
   is a rule that is only true while someone remembers it.
2. **The falsifier gap.** Most decisions have no observable violation. "The brand is coherent"
   cannot be checked; "no live surface names a retired tree" can. A corpus that mixes the two
   without labelling them produces checks that are either meaningless or absent.
3. **Goodhart.** A check proves its proxy. `grep 'allow_outbound: false'` proves a line exists;
   `evaluate_policy(...)` proves the gate refuses. The first is a grep, the second is the
   invariant. A corpus that accepts the cheap form teaches the operator to trust a green that
   means nothing.
4. **The cost asymmetry.** A heartbeat check must be hermetic and fast (< ~2 s). A probe that
   measures the *world* (the network, the VPS, a credential) is a **monitor**, not an
   invariant: today's `loop_preflight` probe went red because Gmail's auth was down — the
   script was fine. Conflating the two is how a health check becomes noise.
5. **The corpus grows forever.** The organism retired 30 pools and never retired a decision.
   An unretired corpus is a liability that reads like an asset.
6. **Agents double-checking is a sample, not a gate.** The user's instinct is exactly right:
   "rather than just having AI-agents double check the systemic integrity" — an agent reading
   the corpus is one reader, once. The system proving itself every tick is a gate.

**Where the corpus idea wins (the case for the binding):**

1. **Drift becomes visible at the cost of a command.** A bound invariant turns "the
   architecture is X" into "the system is continuously proven to be X, and here is the tick
   that proved it".
2. **The loop already exists.** K-2 is the whole loop in miniature: a fix registers a guard →
   the heartbeat runs the Chair's command → a failure mints an incident → the repair closes it
   → the guard stays. Extend the *source* of guards from "an incident fix" to "a bound
   decision" and the corpus becomes the OS's immune system instead of its diary.
3. **Lessons stop being re-learned.** Every incident that closes leaves a guard; every guard
   that catches a regression is a lesson that cannot be forgotten. That is the "continuously
   scaling" property — the corpus grows only when the system learns something it did not
   already enforce.
4. **The retirement rule makes the corpus self-limiting.** A record whose subject is gone is
   retired with evidence; the budget caps the active set. The corpus becomes a ratchet, not a
   landfill.

**Verdict:** the *document* corpus has low resilience value; the *binding* has high value, and
Holon already owns every piece of the binding. The upgrade is therefore not "port the 67 ADs"
— it is **"author the classes, bind the records, and let the heartbeat enforce them."**

## 3. The upgrade (the plan)

### U1 — the record schema (one file format, both corpora)

A bound record — whether an AD (`docs/decisions/AD-NNN.md`) or a design record's closing
section — carries five keys in its front matter:

```yaml
id: AD-001
status: active            # active | superseded | retired
falsifier: "a live surface names ~/organism/organism, or a send path resolves outside the crm capability"
binding: no-organism-path # a [checks.class] name, or `test:<name>` for a suite test
subject: ~/holon          # what the invariant is about (a path, a unit, a store)
waiver: ""                # set only when there is no mechanical falsifier; the doctor counts these
evidence: ""              # the incident or ledger row that produced it
```

The ledger keeps its shape (`| Found | Defect | Guard |`) and its guard cell may name either a
`test_*` or a class — `holon lint` already fails a missing test, so the class form is checked
the same way.

### U2 — the check classes (the authoring pass)

`[checks.class.<name>]` with `commands = [...]` (the Chair's commands, run in the fix's
workdir). The first set, each with a *behavioral* command (not a grep):

| Class | The invariant | The command's shape |
|---|---|---|
| `gate-closed` | nothing reaches a real person without the gate | run `evaluate_policy` with a real target; assert it refuses |
| `no-organism-path` | no live surface names the retired tree | walk the live surfaces; fail on any `organism/organism` reference outside comments and trash |
| `units-answer` | every capability answers its own contract | run each manifest's `health`; fail on any non-zero |
| `single-writer` | one writer owns the work store | `PRAGMA integrity_check` + the WAL mode + no second writer's lock |
| `reach-resolves` | every declared root exists and is in scope | the doctor's `scope.*` inputs, as a command |
| `layers` | a capability never imports a department; a department never writes a capability's store | the import/write graph, asserted from the manifests' `roots` |

### U3 — the binding pass on the heartbeat

`_guard_triggers` (the existing K-2 loop) gains a second source: the *bound records*. For each
active record with a `binding`, resolve the class, run its commands, and on failure mint an
incident whose title names the record id ("Incident: invariant AD-003 violated") — the same
machinery, the same backoff, the same close-with-guard. One function, two sources; no new
subsystem.

### U4 — the ratchet (the doctor's new checks)

| Check | The failure it catches |
|---|---|
| `ad.unbound` | an `active` record with no `binding` and no `waiver` — the corpus cannot grow a silent tail |
| `ad.dead_binding` | a `binding` naming a class or test that no longer exists (the guard's own rule, applied to records) |
| `ad.stale_subject` | a `subject` that no longer exists — the record retires instead of rotting |
| `ad.unretired` | a `retired`-eligible record (its subject gone) still `active` — the retirement rule was skipped |
| `budget.cap` | the active set over its cap (start: 40) |

### U5 — the retirement rule

A record whose subject is gone → `status: retired`, `evidence:` the check or the tombstone that
proved it. Its guard is dropped from the registry (the class stays — another record may use
it). The weekly digest reports "N retired, M active, K unbound".

### U6 — the harvest (what actually migrates from the organism)

**Nothing wholesale.** Only the invariants that are still true, each *with its binding*:

| The invariant | The binding |
|---|---|
| the outbound gate is fail-closed and reads one canonical policy | `gate-closed` (behavioural: it must refuse) |
| one writer owns the work store | `single-writer` |
| a capability is reached through its manifest, not by path-spelunking | `layers` |
| the reach fences hold (a department cannot write outside its roots) | `reach-resolves` |
| no live surface depends on the retired tree | `no-organism-path` |

That is five records, not sixty-seven. The rest dies with the tombstone — the new architecture
does not need the old *memory*, it needs the old *invariants that are still true*, in a form
the system can enforce.

### U7 — the drill (the proof)

An invariant that has never failed is not proven. The drill: break one bound invariant on
purpose (e.g. point the CRM gate's allowlist back at a missing file), watch the heartbeat's
check fail, watch the incident mint, restore the file, watch the incident close with its guard
still registered. The drill is the acceptance test for U3 — without it, the binding is a
document again.

### U8 — the sign-off

`holon doctor` at zero `ad.*` findings; the drill green and its evidence in the ledger; the
budget in place; the weekly digest carrying the retirement count.

## 4. The red-team of the existing AOS architecture (what else is missing)

Beyond the empty binding, five things in the current architecture are load-bearing and
unchecked:

1. **Two schedulers.** The Holon tick and the Paperclip layer on the VPS both schedule; the
   Paperclip one is the legacy and it is still running. Until it is stopped, "the schedule" is
   ambiguous — and the VPS's checkout is ahead, so a sync can resurrect an archived pool (it
   already resurrected `opportunity-recon` once).
2. **No release point.** 558 dirty files in the Holon repo and 23k in the organism: the
   "production" system has no commit that means "this is what runs". An invariant corpus
   without a release point cannot be *proven* — the check runs against a moving tree.
3. **The probe semantics.** 4 of 46 probes were red for environmental reasons (Gmail auth, a
   LinkedIn tunnel, a missing module) rather than because the capability was broken. The
   manifests need a rule: *a probe asserts the capability's own contract, never the world.*
   (Two of the four were real copy defects — fixed today: the CRM's module path and the infra's
   dereferenced symlinks; the other two were probe definitions.)
4. **The layering is unstated.** The capability homes and the department homes are both under
   `~/holon`, and nothing mechanically prevents a department from writing into a capability's
   store or a capability from importing a department. The `roots` in the manifests are the
   basis for a real check (`layers`), and today it does not exist.
5. **The single-writer DB is shared.** The parallel agent writes the same work.db; the
   doctor's `graph.claimed_run` invariant exists for exactly this race, and it is the check
   that should be bound to `single-writer` first.

## 5. What I am implementing now (the first slice)

- **U2's first four classes**, authored with behavioural commands and proven green on the live
  instance: `gate-closed`, `no-organism-path`, `units-answer`, `single-writer`.
- **U4's first two checks**: `ad.unbound` (a record with no binding and no waiver) and
  `guards.empty` (the K-2 registry has no entries — the mechanism is switched off, which is
  itself the finding).
- **U1's schema documented** here; the first five records (U6) minted against it.

U3 (the heartbeat pass) and U7 (the drill) are the next change: they touch the tick, which the
parallel agent is also editing, so they land as a separate, reviewed change with the drill as
their acceptance test.

## 6. Not checked

- The 89 design records were not read individually for invariants (they are prose; the binding
  pass will surface the checkable ones).
- The 373 ledger rows were not re-bound to classes (their tests are the binding; the class form
  is the upgrade path for the ones whose test is slow or environmental).
- The VPS's 105 Paperclip routines were not enumerated (the legacy layer's own invariants die
  with it).
- The `layers` and `reach-resolves` classes are specified, not implemented (they need the
  import/write graph walker).