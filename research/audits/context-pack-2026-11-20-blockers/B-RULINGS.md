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