# CONTEXT PACK — context-pack-2026-11-20-blockers

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-DELTA

# FILE: research/audits/context-pack-2026-11-20-blockers/A-DELTA.md (lines 1,74)

# A-DELTA — what moved since the rulings round of 2026-11-19

The prior round (`context-pack-2026-11-19-rulings`) answered sixteen rulings. This round asks about the
**blockers**, and it exists because two of that round's load-bearing claims were falsified when the tree
was re-read, and because five changes landed after it. Everything below is a measurement with its owner.

## D1 — two claims in the prior round are wrong

| prior claim | re-derived | verdict |
|---|---|---|
| "five of nine adapter trees have zero test references (`claude-code`, `hermes`, `jcode`, `systemd`, `zeroclaw`)" | by **name**: all nine have test files (`systemd` 10, `jcode` 9, `hermes` 5, `zeroclaw` 3, `claude-code` 2). By **directory path** (`adapters/<name>`): five have zero | **false as stated**; the defensible form is "no test names the adapter directory", which is a much narrower finding |
| "the 2026-11-18 outage class is live; any writable kernel migrates on DB open" — and the fix is to "fail fast on a DB whose schema version is NEWER than the kernel's" | `holon/core/db.py:153` **already raises** `RuntimeError` on unknown migrations: *"this instance was migrated by a newer Holon"* | **the fail-fast half already exists.** What is missing is the explicit step and the pre-migration snapshot |

Both matter to the rulings: the first shrinks R1's residue, the second shrinks R7's cost to the
snapshot-and-step half.

## D2 — R1 is further along than either document says

The prior round concluded "the plan's R1 premise is wrong for isolation.py — the seam is tested". That is
**half right**, and the half it missed was found by writing the test:

  * the **agent → broker → runner** round trip **is** tested, and the test passes:
    `tests/test_isolation.py::Isolated::test_a_harness_runs_through_the_runner_and_hands_its_result_in_through_the_broker`
  * the **kernel → runner** direction had **no test at all** — `grep -rn exec_argv tests/` was empty.
    Writing one found a real defect: the runner handed an argv **list** to `Popen(shell=True)`, which on
    POSIX **disables** the shell, so `argv[0]` ran and the rest was dropped. `[python, script.py]` where
    the script exits 7 returned `(0, "", "")`. Fixed in `isolation.py`; `tests/test_runner_seam_contract.py`
    (7 tests) pins both shapes; ledger row added (`c74941e`).

So R1's residue is now: the broker's far side as a real process, and a second adapter's conformance.

## D3 — R4's law census landed

`research/audits/context-pack-2026-11-19-round1/measure_law_mechanisms.py`, run at `be552e1`:
**9 of 10 laws have a mechanism.** Law 9 (tests first) has none and cannot have one in the kernel — it is
a property of the commit, not the tree. It is now enforced in CI by `tools/tests_first_gate.py`
(`5a3a17f`), with 8 guard tests, mutation-proved twice. Catch rate on the last 40 commits: **2**, both real
(`6d144e5`, `a174952`).

## D4 — the gate, re-priced twice

| measurement | value | owner |
|---|---|---|
| pristine `git archive HEAD` | **1 error, 105 warnings** | this round |
| of which inside `docs/design/` | **93** | this round |
| of which outside | **12** (`genome.W006` ×5, `genome.W014` ×5, two plan-topic pairs) | this round |
| design records with no frontmatter | **58** | this round |
| working tree (with the operator's untracked records) | 1 error, 200 warnings | this round |
| the one error | `ad.bound` on `docs/decisions/AD-006` | this round |

The prior round was told "223 warnings". The number is **105 on a clean checkout**, and 93 of those are
records the universal repo is forbidden to rewrite.

## D5 — the memory store moved

| measure | prior round | now | owner |
|---|---|---|---|
| items | 2,374 | **2,962** | `~/holon/capabilities/memory/memory.db`, read-only |
| never used (`uses=0`) | "1,795 (76 %) never recalled" | **2,285 (77 %)** | same |
| superseded | "43 (1.8 %) retired" | **68 (2.3 %)** | same |

The column is `uses`, not `recall_count` — the prior round's column name does not exist in the schema.

## D6 — the vocabulary fact that gates D1

`holon/core/vocab.py`: `STAGES = ('research','shape','plan','approve','execute','verify','retro','repair')`.
**There is no `variation` member.** The design's verb table routes the Agape→Eros edge to
`task_class='variation'` — a stage that does not exist. Verified this round.

## D7 — what is excluded from this pack

Operator-private state, credentials, and untracked scratch. The nine untracked operator-owned records
under `docs/design/` are excluded by name, as are the peer workstreams currently in flight
(`docs/design/2026-11-18-the-canonical-lifeos-model.md` and its canon, which is a different subject).

# SECTION B-RULINGS

# FILE: research/audits/context-pack-2026-11-20-blockers/B-RULINGS.md (lines 1,206)

# B-RULINGS — the sheet. Each row: the options, what deciding unblocks, what deferring costs, who owns it.

Every row is the **operator's** to decide. Rows an agent can settle alone are deliberately absent: the
operator's scarce resource is attention, and a sheet padded with agent work buries the rows that need it.

Where a row lists an option marked **[held]**, that is the option the kernel's own maintainers currently
favour. It is on the sheet so the reviewer argues with it rather than inventing an alternative already
rejected.

---

## R-AD7 — ratify AD-007, superseding AD-006

**The situation.** `holon lint --strict` reports exactly one error: `ad.bound` on
`docs/decisions/AD-006`. The rule wants a declared `[checks.class]` binding, or a machine-checkable
falsifier, or a named un ratifiable dimension. AD-006 supplies one binding and a falsifier in prose;
the four ratified axis names exist in this repository **only** in design records and in AD-006 itself —
never in code, config, the blueprint seed or a test, so no honest binding exists.

**Every shortcut is closed, with the refusal verbatim:**

| attempt | refusal |
|---|---|
| edit AD-006 | `docs/decisions/README.md`: *"immutable once numbered … never an edit"* |
| `genome rec amend AD-006` | `records.mode is immutable` |
| `genome rec supersede AD-006 --by AD-007` | `no record AD-007 among active records` |
| `genome ad …` | mints with `Status: Active` — minting **is** ratifying |

**Options.**
- **(a) [held] Mint AD-007** superseding AD-006: restate the operative ruling, carry an explicit
  `binding:` and `falsifier:` (e.g. *"a fifth axis appears in the ratified model, or the core stops
  being three processes"*), record that the four axes live operator-side rather than in the kernel,
  then `genome rec supersede AD-006 --by AD-007` and archive AD-006 with a tombstone.
- **(b) Amend the rule** so a falsifier may be declared for a dimension the kernel does not model —
  a change to `pack_ad` and to `docs/decisions/README.md`.
- **(c) Leave it standing** and accept a permanently red gate.

**Unblocks:** the gate reaching 0 errors; D6/D3 becoming answerable; every future "the gate is green"
claim being true.

**Cost of deferring:** the gate stays red indefinitely, and each week it does, another contributor
learns that red is the normal state.

---

## R-D6 — what `holon lint --strict` means

**The situation.** `--strict` fails on warnings, and the tree carries **105 warnings on a clean
checkout**, **93 of them inside `docs/design/`** — the operator's own dated records, **58 with no
frontmatter at all**, most predating `project-genome`. The overlay section of `AGENTS.md` already
assigns those records to the operator and forbids editing past a record's status line, so the universal
repo **cannot** clear them.

**Options.**
- **(a) [held] Scoped zero-tolerance.** `--strict` means zero on authored surfaces (`holon/`,
  `adapters/`, `tests/`, `tools/`) and the overlay warnings are classified separately, promotable to a
  hard failure where declared.
- **(b) Global zero** — needs either rewriting 58 records (forbidden by the overlay rule) or permanent
  suppression (breaks the gate).
- **(c) Move the dated records to the overlay physically**, with a per-file inventory first (owner,
  path, why it is there). Cleanest, largest.
- **(d) Leave `--strict` ambiguous.**

**Unblocks:** D3 (same question from the overlay's side) and the CI job that would run the gate.

**Cost of deferring:** a contributor cannot tell a real error from overlay noise, so the gate teaches
people to ignore it.

**Caution, verified:** excluding `docs/design/` from `--strict` would blind `scrub.home` on exactly the
records that carry operator paths. Option (a) must not do that.

---

## R-D5 — explicit migrations

**The situation.** `Kernel.__init__` calls `migrate()` on every non-readonly open
(`holon/execution/service.py:771-772`), so **opening a database can change its schema**. The fail-fast
half the prior round asked for **already exists** (`holon/core/db.py:153` raises on unknown
migrations); what does not exist is (i) an explicit step and (ii) a pre-migration snapshot.

**Options.**
- **(a) [held] Require an explicit `holon migrate` step**, plus a pre-migration snapshot, and make a
  plain `Kernel(...)` refuse to migrate.
- **(b) Keep migration-on-open**, and rely on the existing fail-fast plus backups.
- **(c) Snapshot only** — cheap, keeps the convenience, removes the one-way door's worst case.

**Unblocks:** R3 in the plan (DB/supervisor safety), and `holon onboard` being safe to build.

**Cost of deferring:** any writable kernel can still change a schema as a side effect of starting, and
a migration that goes wrong is not undone by closing the connection.

**What (a) costs, measured:** `db.py`'s own docstring records a `no such table: departments` incident
from a read-only `Kernel` over an unmigrated DB, so some callers depend on migrate-on-open and would
need updating.

---

## R-D1 — where the Agape→Eros edge lands

**The situation.** `holon/core/vocab.py`'s `STAGES` is
`('research','shape','plan','approve','execute','verify','retro','repair')`. **There is no `variation`
member.** The design's verb table routes the edge to `task_class='variation'`.

**Options.**
- **(a) [held] Fix the naming first, defer the routing.** Either add a `variation` stage or retire the
  verb in favour of `repair`, then route.
- **(b) Route the edge to `repair`** (Agape keeps it) and record that Eros receives nothing directly.
- **(c) Add `variation` as a stage** and route to it.

**Unblocks:** W2.1, and the ability to say what the self-evolving drive actually receives.

**Cost of deferring:** the mechanism keeps its name and its verb disagreeing, and the two drives cannot
hand work to each other at all.

---

## R-D2 — the arbiter's rule

**The situation.** `holon/integrity/balance.py` exposes `reading()` and `brief()` and **gates
nothing**; its only caller (`holon/cli.py:725-726`) prints them. The plasticity cap was withdrawn and
nothing replaced it.

**Options.**
- **(a) [held] Do not rule yet.** An arbiter needs denominators — queue depth at the chokepoints,
  per-unit outcome counts, loop redundancy — and none has been measured. Rule after R4-class
  instrumentation lands.
- **(b) Proportional allocation with per-drive floors**, plus an integrity-debt freeze.
- **(c) A hard priority** (Agape first, always).

**Unblocks:** W2.2, W2.3.

**Cost of deferring:** `balance.py` remains a report nobody acts on, and the second drive stays disarmed
(`evolution_intake_every_min = 0`, `service.py:333`).

---

## R-D3 — do `record.*` findings fail `--strict` on an overlay

**Options.**
- **(a) [held] No** — drop `--strict` for the overlay's lint and raise overlay violations as explicit
  warnings.
- **(b) Yes** — the overlay's content is held to the same bar.

**Unblocks:** the same decision as R-D6 from the other side.

**Cost of deferring:** a false red on the operator's own content, which is the gate nobody reads.

---

## R-S8 — drop `shell=True`

**The situation.** Two sites matter for agent-supplied commands:
`holon/execution/drivers.py:362` (the harness launch) and `holon/execution/service.py:1384` (the driver
build command). `isolation.py:284` is already fixed (`c74941e`).

**Options.**
- **(a) [held] Sequence it:** arg-listify the **build** command first (a pure precursor), then the
  launch, which needs a driver-template parser and is therefore release-gated.
- **(b) Drop it everywhere at once.**
- **(c) Leave it** — a command string reaching a shell is a contract.

**Unblocks:** the supervisor-conformance decision and safer driver launching.

**Cost of deferring:** any driver template or build command carrying a quote or a backtick is
interpreted by a shell.

---

## R-OWN9 — `holon.toml` ownership

**Options.**
- **(a) [held] Layered:** the instance owns values; the kernel owns key names, types, defaults and the
  unknown-key policy; the instance owns policy dials, the kernel owns their shape; the kernel never
  writes the instance file.
- **(b) Kernel owns the file** including values.
- **(c) Instance owns everything**, including key names.

**Unblocks:** `holon onboard` (H27) and any config-key work.

**Cost of deferring:** low, and reversible — which is why it is ranked below the others.

---

## R-DREAM — does the dream engine run

**The situation.** `holon dream` proposes memory rows and nothing has ever read them. The live store is
**2,962 items, 77 % never used, 2.3 % superseded** (read-only, this round).

**Options.**
- **(a) [held] Keep it off**, with a higher bar than the plan set: require a demonstrable reader **and**
  a measured lift in use.
- **(b) Run it** on a cadence.
- **(c) Remove it.**

**Unblocks:** nothing; it is a capability waiting for a consumer.

**Cost of deferring:** none, if it stays off. The cost of (b) is the unattended write the module exists
to avoid — a pass that writes rows nobody reads.

---

## Rows deliberately absent from this sheet

Agent-decidable, and therefore not the operator's attention: the register reconciliation, the
vocabulary guard's reach, the stale-row defect class, the cross-seam test work (R1's residue), the
law-mechanism instrumentation (R4's remainder), and every `TODO.md` row marked `done` or `blocked`.

# SECTION C-LAW

# FILE: AGENTS.md (lines 52,78)

## Laws (enforced by `holon lint`, `holon doctor`, the tests, and -- for law 9 -- CI)

Measured 2026-11-19 (`research/audits/context-pack-2026-11-19-round1/MEASURED-LAWS.md`): nine of the
ten below have a *running* mechanism — a lint rule, a doctor check, or a test that carries them.
**Law 9 has none, and cannot have one in the kernel**: it is a property of the commit, not the tree.
It is enforced in CI by `tools/tests_first_gate.py`, which fails a change under `holon/`,
`adapters/`, `install.py` or `tools/` that brings no change under `tests/`.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is `Work.replan`, which reopens a **terminal** work (`failed` → `open`): `_set` refuses every transition out of `done`/`failed`/`cancelled` and a Chair replan is exactly that transition, so it writes the row and its event directly. That is deliberate and load-bearing — the alternative is a failed work the Chair cannot reopen — but it means the hash-chained event for a reopen is written by hand rather than by the primitive, so anything asserting on the chain must not assume `_set` is the only writer.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** This repository — the `holon` kernel, this overlay and the
    `project-genome` skill — is **A**. The Chair's production venture runtime (Paperclip, ZeroClaw,
    the Hermes organism, the VPS) is **B**. They share vocabulary ("departments", "operations",
    "employees", "ventures") and **nothing else**. A finding about one is never evidence about the
    other: a gap in A is A's to close, an outage in B is B's, and A's work never waits on B. The
    bridge between them (the ventures import) is a **separate, Chair-gated program**, not A's
    critical path. Read the dated `docs/design/` records in your own overlay — the operator's
    2026-10-20 A-side boundary record is where the scope statement and the gap list live — before
    reporting anything about "the organism", "the ventures" or "the migration".


# FILE: AGENTS.md (lines 152,174)

### The two repos are synced by a script, never by hand

The overlay's `scripts/sync-public.sh` is the only way work moves between this public repo
and an overlay. It lives in the overlay, not here — run it from the overlay checkout, on
the `personal` branch:

```sh
scripts/sync-public.sh              # sync, gate, and push
scripts/sync-public.sh --no-push    # sync and gate, but do not push
```

What it does, in order: fast-forwards the overlay's `main` to this repo's `main`; merges
`main` into `personal`; checks the invariant that outside the overlay's file set, `personal`
equals `main`; runs the test suite and the strict lint; then pushes `main` and `personal`.
A red gate or a drifted file stops it before anything is pushed.

So the loop is: **make a universal change here, commit and push it, then run the script in
the overlay.** Do not hand-merge the public repo into the overlay, and do not copy files
between the two checkouts — the script is what keeps the branches, the invariant and the
gates in agreement, and a hand merge skips all three. When the script reports a conflict,
the rule is: overlay files keep the overlay's version, universal files take `main`'s, then
commit and run it again.


# SECTION D-EVIDENCE

# FILE: research/audits/context-pack-2026-11-20-blockers/D-EVIDENCE.md (lines 1,97)

# D-EVIDENCE — every figure, with its class, population, basis and owner path

Classes: `[LIVE]` measured on the tree at `be552e1` this round. `[CERT]` fixed by a committed
artefact. `[PRIOR]` measured in an earlier round and not re-derived here. `[UNCONFIRMED]` no
measurement exists.

## D1 — the gate

| measure | value | class | population | basis | owner |
|---|---|---|---|---|---|
| `holon lint --strict`, pristine archive | 1 error, 105 warnings | `[LIVE]` | `git archive HEAD` | one run | this round |
| warnings inside `docs/design/` | 93 | `[LIVE]` | same | `grep -v` on the rule column | this round |
| warnings outside `docs/design/` | 12 | `[LIVE]` | same | same | this round |
| design records with no frontmatter | 58 | `[LIVE]` | `docs/design/*.md` | `grep -L '^status:'` | this round |
| design records total | 130 | `[LIVE]` | same | `ls` | this round |
| working tree | 1 error, 200 warnings | `[LIVE]` | the checkout | one run | this round |
| the one error | `ad.bound` on `docs/decisions/AD-006` | `[LIVE]` | same | same | this round |

The 105 are `record.status` 76, `scrub.home` 11, `genome.*` 11, `record.topic` 7 on a pristine HEAD.

## D2 — the laws

| measure | value | class | owner |
|---|---|---|---|
| laws with a mechanism | 9 of 10 | `[CERT]` | `research/audits/context-pack-2026-11-19-round1/MEASURED-LAWS.md` |
| laws without one | 1 — law 9, tests first | `[CERT]` | same |
| law 9's mechanism now | `tools/tests_first_gate.py`, in CI | `[CERT]` | `5a3a17f` |
| its guard tests | 8 | `[LIVE]` | `tests/test_tests_first_gate.py` |
| its catch rate | 2 of the last 40 commits (`6d144e5`, `a174952`) | `[LIVE]` | `git log` |
| law 3's database opens | 4, all readonly-capable, 0 blind | `[LIVE]` | `measure_law_mechanisms.py` |

## D3 — the code surface

| measure | value | class | population | basis | owner |
|---|---|---|---|---|---|
| modules in `holon/core/` | 5 (1,447 lines) | `[LIVE]` | authored `.py`, `__init__` excluded | `ls` / `cat` | this round |
| modules in `holon/execution/` | 21 (14,366 lines) | `[LIVE]` | same | same | this round |
| modules in `holon/capabilities/` | 8 (3,193 lines) | `[LIVE]` | same | same | this round |
| modules in `holon/integrity/` | 14 (7,064 lines) | `[LIVE]` | same | same | this round |
| authored total | 26,070 lines | `[LIVE]` | the four layers | sum | this round |
| execution's share | 55.1 % | `[LIVE]` | same | 14,366 / 26,070 | this round |
| `holon/vendor/genome.py` | 8,645 lines, excluded | `[CERT]` | one pinned file | sha256 in `holon/capabilities/kb.py` | this round |
| test files / lines | 103 / 37,912 | `[LIVE]` | `tests/*.py` | `ls` / `cat` | this round |
| lint rules | 58 | `[LIVE]` | `holon/integrity/lint.py` | parsed | this round |
| lint packs | 24 | `[CERT]` | `lint.PACKS` | the tuple | `docs/ARCHITECTURE.md` |

Exclusion named beside the numbers: generated residue (`__pycache__`, build output) is not counted,
and neither are the nine untracked operator-owned records under `docs/design/`.

## D4 — the two drives

| measure | value | class | owner |
|---|---|---|---|
| `evolution_intake_every_min` default | `0` — disarmed | `[CERT]` | `holon/execution/service.py:333` |
| behaviour when 0 | returns `[]` before collecting | `[LIVE]` | `service.py:5149` |
| `balance.py` | `reading()` + `brief()`, gates nothing | `[LIVE]` | `holon/integrity/balance.py:509,539` |
| its callers | one: `cli.py:725-726`, which prints | `[LIVE]` | `holon/cli.py` |
| functions in `variation.py` | 35 | `[LIVE]` | `holon/execution/variation.py` |
| `vocab.STAGES` | 8 members, `repair` present, **`variation` absent** | `[LIVE]` | `holon/core/vocab.py` |

## D5 — the seams

| seam | crossed by a test with the far side's real artifact? | class | owner |
|---|---|---|---|
| agent → broker → runner | **yes** — a real driver through the runner and back through the broker | `[LIVE]` | `tests/test_isolation.py::Isolated::test_a_harness_runs_through_the_runner_and_hands_its_result_in_through_the_broker` |
| kernel → runner | **yes, as of this round** — was empty | `[LIVE]` | `tests/test_runner_seam_contract.py` (7), `c74941e` |
| kernel → broker as a process | no test drives the broker loop in its own process | `[UNCONFIRMED]` | — |
| adapter → kernel | partial: conformance for some adapters | `[LIVE]` | `tests/test_deepseek_harness.py` (16) |
| adapters with no test naming their directory | 5 of 9: `claude-code`, `hermes`, `jcode`, `systemd`, `zeroclaw` | `[LIVE]` | `grep -rl 'adapters/<name>' tests/` |

## D6 — the chokepoints

| chokepoint | what queues behind it | queue depth measured? |
|---|---|---|
| one Chair key per instance | terminal-work replans; failing-check incidents | **no** `[UNCONFIRMED]` |
| one agent UID | every agent-executed process crosses the trust boundary as one identity | **no** `[UNCONFIRMED]` |
| one broker | every organisational read, transition and capability call from an agent | **no** `[UNCONFIRMED]` |
| one heartbeat (`doctor_every_min`) | every live-state check and its incidents | **no** `[UNCONFIRMED]` |
| single-writer SQLite + sequential hash chain (`Work._set`) | every status change across the departments and loops | **no** `[UNCONFIRMED]` |

## D7 — the memory store

| measure | value | class | basis | owner |
|---|---|---|---|---|
| items | 2,962 | `[LIVE]` | `SELECT count(*) FROM items` | `~/holon/capabilities/memory/memory.db`, opened `mode=ro` |
| never used | 2,285 (77 %) | `[LIVE]` | `uses=0 OR uses IS NULL` | same |
| superseded | 68 (2.3 %) | `[LIVE]` | `superseded_by IS NOT NULL` | same |

The column is `uses`. The prior round named it `recall_count`, which does not exist in the schema.

## D8 — what has never been measured

- queue depth at the five chokepoints `[UNCONFIRMED]`
- per-unit invocation and outcome counts `[UNCONFIRMED]`
- whether the 15 scheduled loops overlap or contend `[UNCONFIRMED]`
- the two drives' relative throughput `[UNCONFIRMED]`
- whether a `--strict` gate on authored surfaces alone would be green today `[UNCONFIRMED]`

# SECTION E-ANALYSIS

# FILE: research/audits/context-pack-2026-11-20-blockers/E-ANALYSIS.md (lines 1,111)

# E-ANALYSIS — the four defect classes, measured

The request asked for the bottlenecks, redundancies, fragmentations and integration gaps that an upgrade
should close. Each is stated with its measurement and, where the measurement does not exist, with that
fact named instead of filled in.

## E1 — bottlenecks

**E1.1 Five single points of serialisation** (`# SECTION D-EVIDENCE` D6). Each is deliberate design,
not an accident — the pack's job is to say what each one costs.

| chokepoint | why it exists | what it costs |
|---|---|---|
| one Chair key | a single root of authority; no ambiguity about who may approve | every terminal replan and every incident queues behind one credential |
| one agent UID | the trust boundary needs one identity to fence | all agent processes are indistinguishable to the ACLs; a compromised agent is indistinguishable from any other |
| one broker | the only path by which an agent reaches organisational state | every read, transition and capability call serialises through one loop |
| one heartbeat | one periodic health check instead of many | detection latency is one `doctor_every_min`, whatever the failure |
| single-writer SQLite + hash chain | the chain's integrity depends on a total order | a status write cannot be reordered or parallelised without breaking the property the chain exists to provide |

**The last row is the one with the widest blast radius** and the least headroom: the chain is a
*sequence*, so the property that makes the audit trail trustworthy is the same property that forbids
concurrency. Any "scale it out" proposal has to answer for the chain first.

**No queue depth is measured for any of the five** (`# SECTION D-EVIDENCE` D8). That is the single
largest gap in this analysis: a bottleneck with no queue measurement is a design preference, not a
finding.

## E2 — redundancies

**E2.1 The vocabulary seam is generated, and therefore not a redundancy.** `holon/core/contract.py`
generates `schemas/` and the validators; `holon/core/vocab.py` is the single source of enumerations.
A copy fails `surface.vocab`. This is the one place the codebase has actually eliminated a duplicate.

**E2.2 The tool schemas are partly derived and partly declared.** `holon/mcp.py:114` calls
`contract.json_schema(stage)` and `:248` emits it, and the tool list is derived from the CLI registry
— so the *stage* schemas are generated. Two entries (`holon_whoami`, `holon_submit`) are hand-written
literals, because they are not stage tools. Measured: this is **not** the "hand-declared schemas" the
prior review round claimed.

**E2.3 The two drives' status reporting is duplicated in shape, not in substance.**
`balance.py` reads and `brief()`s; nothing acts. `variation.py` computes and gates. Both are
"measure then decide" pipelines, and only one of them has a decider.

**E2.4 What would be a redundancy if it grew:** the 58 design records with no frontmatter are 58
places where a status is stated in prose rather than in a field. That is not duplication yet; it is
the *absence* of a single source.

## E3 — fragmentation

**E3.1 The execution layer is not fragmented, and this is now measured twice.**
`research/audits/context-pack-2026-11-19-agentic-experience/census_execution.py` found **21 modules,
13 module-scope edges, zero non-trivial strongly-connected components** — a sparse acyclic hub around
`service` (fan-out 5), with co-change pairs that are already distinct concerns.

The first review's fragmentation finding rested on "11 files against 13 names". The real count is 21
and the gap was in the **prose** (`AGENTS.md`'s map), which is now fixed. **Fragmentation, as a
property of the code, is not present.** It was a property of the documentation.

**E3.2 Where fragmentation does live:** between the *layers* in the map and the *tree*. `AGENTS.md`
lists 21 execution modules in one table row, grouped by "the adopted-registry over every automation;
why a run failed; the Record Manifest; the department archive; Branch E's Differentia + Assay + gates;
the venture department builder; the instance config model; the run-policy helpers" — eight concerns in
one row, which is the prose form of the fragmentation the census disproved in code.

**E3.3 The import-direction shape is reconciled.** Module-scope upward edges: **2**, both deliberate
and both asserted (`capabilities/context.py → execution/work` for the `Work` type; `integrity/doctor.py
→ execution` because a checker must read what it checks). Everything else upward is function-local.
`docs/ARCHITECTURE.md:54-75` states this, and `tests/test_import_direction.py` (22) asserts the
reconciled shape rather than the defect.

## E4 — integration gaps

**E4.1 The seams, and which are proven** (`# SECTION D-EVIDENCE` D5).

| seam | proven? | what would prove it |
|---|---|---|
| agent → broker → runner | **yes** | a real driver through the real runner and back through the real broker |
| kernel → runner | **yes, this round** | `exec_argv` with isolation on runs the script on the far side and returns its own exit code |
| kernel → broker, as its own process | **no** | a test that starts the broker loop as a process and drives it |
| adapter → kernel | partial | conformance for a second adapter, and a test naming `adapters/<name>` for the five that have none |
| contract → MCP tool schema | derived for stage tools, literal for two | a test asserting the two literals match `contract.json_schema` |

**E4.2 The gap that mattered, closed.** `Kernel.exec_argv` passed an argv **list** to a runner that
typed its command as a **string** and handed it to `Popen(shell=True)`. On POSIX a list with a shell
**disables** the shell, so `argv[0]` ran and the rest was dropped:

    isolation.run(addr, [python, "/tmp/body.py"])   # body.py does sys.exit(7)
    -> (0, "", "")                                  # before
    -> (7, "", "")                                  # after c74941e

Not a crash. An invocation indistinguishable from a command that ran and did nothing — on the isolated
path, where a department's entry point would exit 0 and no work would happen. The seam had **no test
in that direction at all**; the other direction had 56.

**E4.3 The remaining integration gaps, ranked by what they hide:**

1. **the broker as a process** — every agent read crosses it, and no test starts it as one;
2. **the five adapters with no test naming their directory** — `claude-code`, `hermes`, `jcode`,
   `systemd`, `zeroclaw` (each has tests that name it in prose, none that name the tree);
3. **the two literal MCP schemas** — they can drift from `contract.json_schema` with nothing failing;
4. **`holon/mcp.py`'s tool list vs the CLI registry** — derived, but no test asserts the derivation is
   total (every registry command appears exactly once).

## E5 — what the four classes have in common

Every gap in E4 is a place where **two sides can disagree and nothing fails**. That is the same shape
as E4.2, and the same shape as the prior rounds' findings. The programme's recurring lesson is not
"bigger" or "smaller" — it is that **a seam nobody crosses is a seam nobody has**.

That is the argument for R1 over everything else in the sheet: it is the only row whose cost is
measured in *unknown unknowns* rather than in work.

# SECTION F-LENSES

# FILE: research/audits/context-pack-2026-11-20-blockers/F-LENSES.md (lines 1,34)

# F-LENSES — instruments, each required to name one finding

A lens earns nothing by being named. Each one forces a move, and the move is the finding.

**L1 — Cost of being wrong × difficulty of undo.** Rank every ruling in `# SECTION B-RULINGS` by the
product. A decision that is cheap to reverse can be deferred indefinitely; one that is expensive to
reverse cannot, and pretending otherwise is how a reversible choice becomes irreversible by drift.
Name the ranking explicitly — a reply that treats ten rulings as equal has not advised anyone.

**L2 — The irreversible-first test.** For each ruling, name what makes it hard to undo, and whether
that difficulty is *structural* (an immutable record, a shipped schema) or *conventional* (nobody has
revisited it). Only structural difficulty deserves to jump the queue.

**L3 — Which defect class does it reduce, and which does it add?** For every recommendation, name the
class from `# SECTION E-ANALYSIS` it reduces (bottleneck, redundancy, fragmentation, integration gap)
**and** the class it adds. A change that removes a bottleneck by adding a seam is a trade; the operator
should see the trade, not the slogan. A recommendation that reduces nothing is decoration.

**L4 — The measurement that would settle it.** For each ruling, name the one number whose absence
makes the recommendation a preference. If the pack contains that number, cite it; if it does not, say
so and price the cost of measuring it.

**L5 — The absent reader.** For each ruling, name who or what reads the result. A ruling whose
instrument has no reader is the same defect as a dream engine with no consumer: it writes rows nobody
reads. `# SECTION E-ANALYSIS` E2.3 and E3.2 are the instances already in the pack.

**L6 — What the plan cannot see.** Name one thing that will still be unmeasured a year after these
rulings are executed. The prior round's answer was queue depth at the five chokepoints; find a
different one, or verify that answer against `# SECTION D-EVIDENCE` D8.

**L7 — Re-derivation.** Pick the one figure in `# SECTION D-EVIDENCE` you would most like to
recompute, recompute it from the pack alone, and say whether it holds. A pack whose figures have been
wrong before (two were, in the prior round) earns distrust proportional to how easily they can be
checked.
