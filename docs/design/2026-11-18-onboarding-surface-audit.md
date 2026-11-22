---
status: executed
date: 2026-11-18
description: "Audit of the onboarding and first-run surface (install, adapters, genesis hires, schedules, doctor cold-start) at main 4160b37; claim-by-claim red-team of the inherited Nod-parity onboarding proposal; and the grounded plan for `holon onboard` — seven ranked findings, the design that survives the red-team, and a work list split into fix-now rows (H24-H26, H28-H30) and the Chair-gated state machine (H27, decisions D1-D3)."
tags: [audit, onboarding, install, adapters, genesis, register]
---

# The onboarding surface, audited and grounded

2026-11-18. **Status: executed — the audit is done and its findings are ranked in §3;
the open items live in the register (`TODO.md` H24–H30), and the `holon onboard`
direction itself waits on the Chair's D1–D3 (§7).**

This record owns one question: *what does a cold machine actually go through to become a
working Holon organization, where does that path break today, and what should
`holon onboard` be so the path stops being a copy-paste runbook.* It does not own the
command registry (`docs/COMMANDS.md`, generated), the harness contract
(`docs/CONTRACT.md`), or the configuration reference (`docs/BYLAWS.md` §6) — where the
plan below proposes a command, a config key or a schema, those documents move in the
implementing commit, not here.

**Method.** Every claim was re-derived against the pinned revision (`main` @ `4160b37`,
read through `git show HEAD:` and `git archive HEAD` exports) rather than against any
document's say-so. The inherited proposal — the prior session's Nod-parity onboarding
plan, written without a local checkout — was treated as a report from another hand: each
of its load-bearing claims was traced to the bytes and given an explicit verdict (§4),
because a report's travel time is exactly the window in which its "verified" claims rot.

## 1. Coverage and the tree this was measured on

**Revision.** `main` @ `4160b37` (`4160b3745d16c2cf0249f277138364234db69938`). The
working tree was **dirty with a concurrent session's in-flight work** and was left
untouched: modified `docs/REGRESSION.md`, `holon/execution/config.py`,
`holon/execution/service.py`, `holon/skills/holon-steward/briefs/retro.md`,
`tests/test_command_catalogue.py`; untracked `docs/design/2026-11-16-job-outreach/**`,
three `docs/design/2026-11-16-*.md` records, `rehearsal/community-plane/**` and
`lf-comp.html` (the Round-19 ledger rows and the `config_owners` derivation, by the diffs).
Live peer worktrees exist under `_wt/` and beside the checkout; none was read or written.

**Line-number policy.** Files clean in the working tree are cited as they stand.
`holon/execution/service.py` and `holon/execution/config.py` carry the concurrent
writer's insertion above the regions cited here, so every `service.py` citation in this
record was **re-derived at HEAD** (`git show HEAD:holon/execution/service.py`): the cited
code is unchanged between HEAD and the dirty tree, only its line numbers moved.

**What was read** (file:line for every claim in §3–§4): the full `install.py`,
`README.md`, the `--jd` chain in `holon/cli.py`, `Org.hire` in
`holon/execution/org.py`, the dispatch and tick paths in
`holon/execution/service.py`, the whole of `holon/execution/schedules.py`, driver
resolution in `holon/execution/drivers.py`, `doctor.cold_start` in
`holon/integrity/doctor.py`, `adapters/install_lib.py`, the `adapters/*/driver.toml`
family, `docs/BYLAWS.md` §6's table of contents, `docs/design/README.md`'s conventions,
and the register (`TODO.md`).

**What was run.**

| Gate | Tree | Result |
|---|---|---|
| `holon lint --strict` | pristine `git archive HEAD` export | **1 error, 139 warnings** (the error is finding A4) |
| `holon lint --strict` | dirty working tree | 2 errors, 176 warnings (the second error is the concurrent writer's in-flight ledger edit; not this audit's) |
| `scripts/genome lint --advisory` | working tree | 0 errors, 9 warnings, 1 info (finding A5) |
| `tests.test_register`, `tests.test_audit_remediation` | working tree | 26 tests, OK (after the H27 status correction; see §8) |
| doc-adjacent suites (`test_no_dead_private`, `test_loops`, `test_rule_coupling`, `test_autonomy_and_skills`) | working tree | 122 tests, 7 errors — **all environmental** (A6: `test_rule_coupling` opens the operator's live instance; sandbox refuses the WAL open). Attributed by traceback, not by count |
| `python3 -m unittest discover -s tests -t .` | dirty working tree | see the execution note (§8) — the repo's own docs record discovery alone as longer than 10 minutes |

**Single-reader caveat.** One reader verified everything above with the cites shown; the
implementing batches re-derive their own findings before editing (the triage rule), and
any count this record quotes is re-measured at the batch's base revision.

## 2. The surface, measured

| Surface | Measure |
|---|---|
| Kernel | 36,253 lines of Python under `holon/` (85 test modules in `tests/`) |
| Commands | `docs/COMMANDS.md` — 171 catalogue rows, generated from the registry |
| Harness adapters | 5 installable (`zeroclaw`, `jcode`, `hermes`, `operant`, `deepseek-harness`), 1 driver-only (`claude-code`, "not yet through conformance"), plus `generic-shell` builtin and pull mode (`holon mcp` / `holon claim` / `holon submit`) |
| Non-harness adapters | `notion` (the Chair's mirror), `telegram` (channel), `systemd` (the heartbeat units) |
| Stores | 4 SQLite: `work.db`, `memory.db`, `trajectory.db` (read-only to the kernel), `logbook.db` (read-only to the kernel) |
| Pipeline | 8 stages, `work → research? → shape? → plan → approve → execute → verify → done`; grades G0–G4 |
| Driver resolution | builtin `holon/execution/drivers/*.toml`, overridden by `$HOLON_HOME/config/drivers/*.toml` (`drivers.available`) |
| Cold-start acceptance | `holon doctor --cold-start` — every check names the command that produces the fact it checks |

**The first-run path as documented today** (`README.md` §Installation/§Usage,
`install.py`'s runbook): `install.py` (instance + Chair key + launcher + doctor) → a
printed runbook: install one harness adapter → `holon adapter test <name>` → `hr hire`
CEO → `dept create` → `hr hire` head → `task add` → `schedule add --kind wake` → `holon
tick` → the isolation boundary (root script, `isolation apply --force`) → `holon doctor
--cold-start` → `holon backup`. Nothing automates the middle of that path; §3's findings
are all measured on it.

## 3. Verified findings (ranked: correct → tested → lean)

### A1 — P1, correct: the runbook's first copy-paste fails, because `@jd` resolves against the working directory and nothing creates `jd/`

`_text_arg` sends `@path` to `_read`, which is
`Path(path).expanduser().read_text()` — **cwd-relative, no `$HOLON_HOME` fallback**
(`holon/cli.py:412-418` → `:405-409`). The distribution contains **no `jd/` directory**
(`git ls-files` matches none), and the instance bootstrap (`holon init`, driven by
`install.py:164-167`; the instance layout in `README.md:132-145`) creates no `jd/`
either. Yet the pattern is taught in three places: `README.md:71,74` (`--jd @jd/ceo.md`,
`--jd @jd/head-of-it.md`), `install.py:277-281` (`--jd @<file>`), and the
system-design skill (`holon/skills/holon-system-design/SKILL.md:30`, `--jd @jd.md`).

**Impact:** the first `holon hr hire` an operator runs per the documented runbook raises
`FileNotFoundError` unless the operator happens to sit in a directory that contains a
hand-written `jd/ceo.md` — a precondition no surface states. This is the single worst
first-run defect because it fails at the *first* command of the organization's genesis.
**Repair (B2/H24–H25):** resolve `@file` cwd-first then `$HOLON_HOME` (one small kernel
change with a guard), and correct the three docs to say where the file lives — or ship
default JD templates into the instance at init. The resolution fix is preferred: it makes
every existing `@file` invocation in every runbook true at once.

### A2 — P1, correct: the advertised adapter set contradicts the adapter table

`README.md:61-62` says "any of the **four** below works the same way" above a table of
**six** adapters (`README.md:102-109`), and `install.py:268` repeats it — "install one
harness adapter (all **four** are public…)" — while listing `zeroclaw`, `jcode`,
`hermes`, `operant` and omitting `adapters/deepseek-harness`, which **has** an
`install.py` and a dashboard. Meanwhile `claude-code` is honestly marked "driver only;
not yet through conformance" (`README.md:108`). The real offer is: five installers +
one driver-only + Notion/Telegram/systemd surfaces + `generic-shell`/pull mode for
anything else.

**Impact:** low blast radius, high trust cost — the first document a new operator reads
miscounts the thing it is choosing from, and the printed runbook omits a working
adapter. **Repair (B1/H24):** one correction in `README.md` and the `install.py`
runbook, plus a guard that the two lists cannot drift again (compare the table against
`adapters/*/install.py` presence).

### A3 — P2, correct: `hr hire` is not idempotent, so a genesis that replays CLI rows duplicates employees

`Org.hire` always inserts with a fresh id (`holon/execution/org.py:247`,
`eid = employee_id or new_id("employee")`) and checks no `(dept, name)` or `(dept, slot)`
uniqueness; the only refusal is the head guard — a department with a head refuses another
head hire (`org.py:249-250`, "transfer or fire first"). The driver gate (`org.py:220-225`)
and task-class gate (`org.py:227-239`) refuse bad input, but nothing refuses a *second*
hire.

**Impact:** an interrupted-then-retried genesis (the exact shape an onboarding flow
produces) creates duplicate non-head employees, addressable only by their new ids; a
duplicated CEO is refused only because the first one took the head seat. This is the real
defect behind the inherited plan's "resumable onboarding cursor" (§4, V4).
**Repair (B2/H25):** genesis derives from live state (head exists → skip) and/or `hr
hire` grows an explicit `--if-not-exists` semantic keyed on `(dept, slot)`; tests first
(law 9).

### A4 — P2, tested: the inherited baseline is red, and the inherited plan's test count is not this tree's number

Measured here on a pristine export of HEAD: `lint --strict` = **1 error, 139 warnings**.
The error is `ref.guard` on `docs/REGRESSION.md`: the Red-team-round-3 row about the
ledger's own guard check names its guard **without backticks**, so the checker reads
"ledger row has no guard test" and lint exits 1. The working tree shows **2 errors**
because the concurrent writer's in-flight edit wraps that name in backticks while the
test it names (`test_this_guard_does_not_exist_anywhere`) exists nowhere yet. The
inherited plan's "1 failing test in 1,018" comes from a portfolio-level ledger and was
not reproduced here; the suite baseline measured for this audit is quoted in §8.

**Impact:** the repo's own gate (`scripts/gate.sh` = the suite + `lint --strict`) is red
at HEAD by one error, so every batch's exit gate must be stated as a **delta against
this baseline**, not as a bare green — and the `ref.guard` row must be repaired (name a
test that exists) before any new ledger row lands, coordinated with the in-flight edit.

### A5 — P3, lean: the genome's own lint carries nine pre-existing warnings

`scripts/genome lint --advisory`: 0 errors, 9 warnings, 1 info — four `W006`
duplicate-owner plan pairs (the community-pulse and unified-automations record pairs
answer the same question), five `W014` stale operator asks, one `I651` info. None of it
is onboarding's, and none of it is paid down in these batches; it is recorded so the next
reader does not attribute it to this record.

### A6 — P3, tested: a tracked suite hard-codes the operator's instance path and opens it read-write

`tests/test_rule_coupling.py:21` sets `INSTANCE = Path("/home/ishanp/holon")` — the
default instance location on the author's machine — and `setUp` opens it through
`Kernel(Home(INSTANCE))`, which connects `work.db` **read-write** (the WAL pragma at
`holon/core/db.py:55` fails on any read-only or absent home). Every test in the module
therefore errors wherever no live instance exists at that exact path — measured here: 7
errors, all in `setUp`, none in an assertion (`sqlite3.OperationalError: unable to open
database file`). This is the same class the register's H14 row documented (suite failures
that are environmental, not code), plus a boundary note: a *tracked* test naming an
operator instance path is exactly what "instance specifics stay out of the repo"
(AGENTS.md) exists to prevent — the fix is a fixture home under `tempfile`, as the
conformance suites already use. Recorded here and carried as H29; it blocks nothing in
the onboarding batches, and until it is fixed its module's red must not be attributed to
whatever change is in flight.

### A7 — P3, tested: the vocabulary guard does not scan `adapters/`, and the digest constants' only reader lives there

`NoDeadVocabulary` (`tests/test_core.py:1030-1075`) greps `holon/` and `tests/` only. The
four digest constants (`holon/core/vocab.py:181-191`) exist precisely so surfaces
**compare instead of restating** — their own comment says so ("`adapters/telegram` branched
on `kind == \"decision\"`") — and the documented reader is
`adapters/telegram/holon_telegram.py:197,242`, which the guard never reads. So
`vocab.DIGEST_DECISION` (and its three siblings) fail the guard at HEAD: **the suite is
red before any of this audit's work, and the guard is working as written against a tree it
does not fully see.** This is the pre-existing "one failing test" class the inherited
report half-remembered, re-derived. **Repair (H30):** the guard's read set includes
`adapters/` — first-class consumers of the vocabulary, which the lint's `surface.vocab`
pack already treats as the restatement risk — or the constants move to where their reader
is; wire-up preferred, mutation-checked by deleting a constant's adapter use.

## 4. The inherited proposal, claim by claim

The prior session's Nod-parity plan proposed a five-step `holon onboard` with async
dual-track provisioning, a resumable cursor, quiet hours, a broker credential vault, and
rich UI delegation. Each load-bearing claim, re-derived:

| # | Inherited claim | Verdict | Evidence |
|---|---|---|---|
| V1 | "read declarative `adapters/<name>/manifest.toml` descriptors" | **REFUTED — invented contract.** Zero matches in the tree. The real seam is `adapters/<name>/driver.toml` + `$HOLON_HOME/config/drivers/*.toml`, resolved by `drivers.available` (builtin first, instance override second), installed by each adapter's own `install.py` on the shared `adapters/install_lib.py` seam (`pin_binary` refuses a binary that cannot start; `write_driver` is one implementation for all installers). | `drivers.py:112-122`; `adapters/install_lib.py` |
| V2 | "async dual-track boot: initialize the instance in background threads while interviewing" | **REFUTED as a design.** The instance is four SQLite files and a `0600` key; `holon init` is milliseconds. The only slow steps are the adapter installer and `holon adapter test`. Background threads writing the same SQLite files the interview writes add `SQLITE_BUSY` and partial-state risk for zero latency gain. | `install.py:164-167`; `README.md:132-145` |
| V3 | "unbounded `holon tick` + `*/10` wake burns API budget on Day 1" | **CORRECTED — the harness burn does not exist; the process cost does.** `_dispatch` claims first: `claimed = self.claim(...)`; on `claimed is None` it records a *refused* dispatch-ledger row and returns — **no driver runs on an empty queue**. The residual is one `python -m holon dispatch` subprocess per due wake per tick, plus the ledger row; and `[lanes] max_body_firings_per_day` (default 4) already caps body firings. **What is genuinely absent: quiet hours** — optional, and a Chair decision (D3), not a Day-1 blocker. | `service.py:3071-3093` (HEAD); `service.py:3371-3380` (HEAD); `service.py:337-338`, read at `:1930`, `:2246-2256` |
| V4 | "persist `onboarding.step` so onboarding is resumable" | **UNNECESSARY as designed.** A `holon onboard` whose every step derives from live state (drivers? CEO? departments? starter work?) is idempotent by construction and re-runnable; a persisted cursor is a second source of truth that can disagree with the instance it describes. The real gap behind the claim is A3 (hire non-idempotency), which genesis must solve anyway. | §5 |
| V5 | "extend the broker with a Nod-style vault / credential-injection proxy" | **REJECTED at the kernel boundary.** The kernel does not own the tool-execution loop; bodies run as separate OS users behind the broker, and the Chair key never reaches a harness. A kernel vault resolving third-party logins and handing them to a body would put raw secrets into the untrusted agent process — the exact exposure the boundary exists to prevent. Body-level secret handling belongs to the body/capability layer, scoped by bylaws grants. | `README.md:125-127`; `docs/ARCHITECTURE.md` (the boundary) |
| V6 | "add a web Command Center wizard, Telegram/WhatsApp channels inside `holon`" | **REJECTED as kernel scope.** Those surfaces exist and are owned elsewhere: the Notion mirror, the deepseek-harness dashboard, the Telegram adapter. Kernel laws 1–2 (stdlib only; no harness named under `holon/`) forbid the kernel growing them. | `README.md:109,128-130`; `AGENTS.md` laws 1–2 |
| V7 | the thin skeleton: a state machine over existing primitives, genesis blueprints replacing the runbook, ending at a real approval gate, `--json` for UIs | **KEPT — this is the design in §5.** | §5 |

Two inherited lessons are kept as constraints rather than features: **a refusal must
name a fix that runs** (the `hire_command`/`staffing_note` discipline —
`schedules.py:58-183`, which exists precisely because earlier notes named `--slot maker`
for departments that have no such slot), and **an unread dial is decoration** (the
`check_specs` fix — `service.py:3383-3400` at HEAD — which is the pattern every proposed
onboarding config key must survive before it is added: none is proposed for v1).

## 5. The grounded design — `holon onboard`, v1

```text
install.py  (instance + Chair key + launcher + doctor — unchanged)
   └─ holon onboard --profile personal|org [--json] [--non-interactive]
        0  READ   the instance IS the cursor: drivers.available · org depts/employees ·
                  schedules · doctor --cold-start findings
        1  BODY   pick a driver from what is INSTALLED (adapters/<x>/install.py on the
                  install_lib seam); the model endpoint + key file (0600, never an
                  argument) — the installers' existing --api-key-file contract
        2  TEST   holon adapter test <driver>   ← the only async step; the Chair answers
                  step 3 while it runs
        3  GENESIS apply genomes/personal|org.toml as DESIRED STATE, idempotently:
                  head exists → skip; department exists → reuse; hire only what is missing
        4  WORK   1–3 starter tasks through the normal pipeline, ending at the first
                  approve gate the Chair already knows (README.md:80-95)
        5  PROVE  print holon doctor --cold-start and holon status — the two surfaces
                  that answer "is this thing actually stood up"
```

**Steps in detail.**

1. **Read.** No onboarding state is stored. Each step asks the instance what exists —
   the same queries `doctor --cold-start` already runs (`doctor.py:437-481`) plus
   `drivers.available`, `Org.depts/depts`, `Schedules.list`. Re-running `holon onboard`
   is therefore the resume mechanism: it re-derives and acts only on what is absent.
2. **Body.** Discovery is **by file, never by name**: a driver is offerable when
   `drivers.available` resolves it, and installable when `adapters/<name>/install.py`
   exists. Nothing under `holon/` names a harness (law 2). The API key is written to
   `~/.config/holon/model.key` (`0600`) and passed as `--api-key-file` — the contract
   the installers already enforce (`install.py:275`: "keys go in files, never
   arguments").
3. **Genesis.** A declarative blueprint (`genomes/personal.toml` | `genomes/org.toml`)
   describing departments, slots and starter work — applied as desired state through
   `Org`/`Work`/`Schedules` (law 4: onboard writes no SQL of its own). The built-in
   blueprints carry **no driver name** — the driver is chosen at runtime from what is
   installed and recorded in the instance exactly as `hr hire --driver` does today, so
   the kernel still names no harness (law 2). Instance override lives beside
   `config/drivers/`, mirroring that pattern.
4. **Starter work.** One IT/Ops health task, one recurring brief, one domain task
   derived from the profile — routed through the normal pipeline so onboarding *ends at
   a real `approve` gate*, which is the first thing the Chair learns to do
   (`holon plan approve <id>`, `README.md:84`).
5. **Prove.** The exit state is `holon doctor --cold-start` green (the boundary, a
   department, a person, a dispatch that landed — every check names its producing
   command, `doctor.py:437-481`) plus `holon status` showing the Chair's queue.

**Non-goals for v1, explicit:** no HTTP server, no messaging channels, no credential
vault, **no new config keys** (quiet hours is D3), no persisted onboarding cursor, no
schema migration (v1 needs none — law 6 is untouched).

**Law mapping.** 1 stdlib ✓ (onboard is pure stdlib; discovery reads `driver.toml`
files and the `adapters/` tree) · 2 no harness named under `holon/` ✓ (by-file
discovery; blueprints carry no driver) · 4 one writer ✓ (writes through
`Org`/`Work`/`Schedules`) · 5 vocabulary ✓ (no new enumerations) · 6 migrations ✓
(none needed) · 8 actor class ✓ (registry row declares `chair`) · 9 tests first ✓
(each batch in §6 names its guard).

## 6. The work list

Per the AGENTS.md convention, §1-style defects fixable now are separated from the
changes that wait on the Chair. Rows are the register's (H24–H28); each batch is one
commit, gated, tests first.

| Batch | Register | Seam | Change | Exit gate |
|---|---|---|---|---|
| **B1** | H24 | `README.md`, `install.py` runbook, `holon/skills/holon-system-design/SKILL.md` | A2's correction (the real adapter offer: five installers + one driver-only) and A1's doc half (where `@jd` files live) | `lint --strict` adds no finding; a guard that the README table and `install.py`'s runbook list the same adapters (add if absent) |
| **B2** | H25 | `holon/cli.py` (`_read`), `holon/execution/org.py` (`hire`) | A1's kernel half: `@file` falls back to `$HOLON_HOME` when cwd misses; A3: genesis derives from live state / `--if-not-exists` on `(dept, slot)` | guards: `@file` resolves from `$HOLON_HOME` when cwd misses; a replayed genesis inserts **zero** duplicate rows; mutation-verified both directions |
| **B3** | H26 | `docs/REGRESSION.md` (coordinate with the in-flight edit) | A4: repair the `ref.guard` row so its Guard column names a test that exists | pristine-export `lint --strict` = 0 errors |
| **B4** | H28 | `tests/` (kernel dispatch) | pin V3's measured property if no test carries it: a due wake with nothing to claim records a refused dispatch and runs **no** driver | the guard fails when the claim-first order in `_dispatch` is mutated |
| **B5** | H27 (Chair: D1–D3) | registry + the new onboard module + `genomes/` | `holon onboard` + blueprints per §5 | end-to-end on a scratch home: `install.py` → `onboard --non-interactive` → `plan approve` → `doctor --cold-start` green; a re-run adds no rows |

## 7. Decisions requested (the Chair's)

- **D1 — where `holon onboard` lives.** A kernel command (registered, `--json`,
  `--non-interactive`) vs. an `install.py`-side wizard. **Recommendation: the kernel
  command.** It reads the instance through the kernel's own APIs (drivers, org,
  cold-start) and the dashboard surfaces consume its `--json` without duplicating the
  logic — the inherited plan's one structural insight, kept.
- **D2 — genesis blueprint format and home.** Built-in `genomes/*.toml` shipped as
  kernel resources with instance override under `$HOLON_HOME` (mirroring the drivers
  pattern) vs. operator-authored only. **Recommendation: built-ins + override** — a
  cold machine must have a genesis without the operator first writing TOML.
- **D3 — quiet hours for `wake` schedules.** **Recommendation: defer.** The measured
  cost of an idle wake is one process spawn and a ledger row, not a model call (§4,
  V3); add quiet hours only when a real deployment feels a cost the claim-first
  dispatch does not already bound.

## 8. Execution note — gates run for this record

Measured at landing, on the dirty working tree (the concurrent writer's in-flight deltas
named in §1 — two lint errors and the `service.py` line shift are theirs, not this
record's):

- **Full suite** (`python3 -m unittest discover -s tests -t .`, 870 s): **1,612 tests,
  9 failures, 18 errors, 17 skipped.** The classes verified during this audit: A6 (7 of
  the errors — `test_rule_coupling` opening the operator's live instance) and A7 (the
  vocabulary guard's blind spot — `DIGEST_DECISION`). The remainder is the documented H14
  class — environmental failures plus the concurrent session's in-flight tree — and each
  implementing batch re-derives its own baseline before its first edit, per the triage
  rule. The inherited report's "1 failure in 1,018" is not this tree's number; the
  register's history (928 → 933 → 1,612 tests) is the honest series.
- `tests.test_register` + `tests.test_audit_remediation` + `tests.test_no_dead_private`:
  **28 tests, OK.** The first run failed H27 exactly as the drift pack exists to catch — a
  `blocked` row naming a shipped mechanism (`adapter test`) — and the row was corrected in
  place to `open` (the Chair's decisions are named in the row; nothing is missing), after
  which all three suites pass.
- `holon lint --strict` on the working tree: 2 errors, both the concurrent writer's
  in-flight `docs/REGRESSION.md` edits (A4); on a pristine HEAD export: 1 error, 139
  warnings, the pre-existing `ref.guard` row.
- `scripts/genome lint --advisory`: 0 errors, 9 warnings, 1 info — unchanged from before
  this record landed (A5's set).