### Audit of the Pack’s Claims (Before Answering Q1–Q4)

Before answering the four questions, four discrepancies inside the pack and prompt must be surfaced so no recommendation inherits a bad premise:

1. **Count of existing mechanisms (`4 of 5`, not `5 of 6`)**: The Reviewer Prompt states *"five of six do exist in code"*, repeating a prior draft error that `# SECTION A-DELTA` D1 explicitly retracted. D1’s table has **five** rows (4.1 arbiter, 4.2 Record Manifest, 4.3 Agape→Eros, 4.3 Eros→Agape, 4.4 variation ledger and assay): **four of the five** have code behind them (`[LIVE]`, `# SECTION D-EVIDENCE` D1–D2), and the fifth (4.3 Agape→Eros) has **nothing** (`[LIVE]`, `# SECTION D-EVIDENCE` D4). (Additionally, design §4 calls them *"three gates"* while listing mechanisms 4.1–4.4, where 4.4 itself contains three assay/promotion/rollback gates.)
2. **Scheduled loops table omission**: `# SECTION A-DELTA` D4 displays 4 cadence keys (2 armed, 2 disarmed) and asserts *"Five scheduled loops"*; `# SECTION D-EVIDENCE` D3 supplies the full 7 keys in `service.py` (`[CERT]`), confirming the **5** armed loops (`doctor_every_min=30`, `lint_every_min=30`, `backup_every_h=24`, `dept_retro_days=7`, `review_every_days=7`).
3. **E5 silently drops J4 and J5**: `# SECTION E-ANALYSIS` E3 names five candidate joins (J1–J5), then E5 asserts *"The joins are J1, J2 and J3"* without explaining how J1 runs autonomously if J5 (tick→arbiter) is absent, or how `balance.py:272-298` ever sees `expiry`/`supersedes` from Branch I if J4 is absent.
4. **4.2 "two writers" vs. Law 3**: `# SECTION A-DELTA` D1 describes the Record Manifest as *"one object, two writers, disjoint fields"*, whereas `# SECTION C-LAW` Law 3 mandates **one writer per database** (other capabilities open DBs read-only). Exact `.db` file boundaries between `holon/integrity/` and `holon/execution/` are **not in evidence** (only `work.db` is named, `[UNCONFIRMED]`, `# SECTION D-EVIDENCE` D5). Under the conservative assumption that `integrity` and `execution` own separate databases, direct writes by Branch I to `record_manifest` would be unlawful under Law 3 (`# SECTION F-LENSES` L2).

---

### Q1 — Where do the parts that exist fail to meet?

Ranked list of missing joins—combining `# SECTION E-ANALYSIS` E3’s candidates (J1–J5) with four joins E3 missed (J6–J9). Each is audited through Lenses L1–L7.

#### 1. J2 — Integrity finding → permanent knowledge-substrate artifact
1. **The join**: Connect `lint.py`/`doctor.py` class-level integrity findings to an automated artifact-production and incident-closure gate that writes a permanent rule, check, brief line, `REGRESSION.md` row, or memory lesson.
2. **What exists on each side**: Producer side: `holon/integrity/lint.py` (24 packs, 58 rules) and `doctor.py` (`# SECTION E-ANALYSIS` E1) emit findings; `docs/REGRESSION.md` + `ref.guard` checks guard-test references (`[CERT]`, `# SECTION D-EVIDENCE` D4). Consumer/writer side: **nothing** (`grep` = 0 `[LIVE]`, `# SECTION D-EVIDENCE` D4). *L1*: producer exists; automated writer, classifier reader, and closure refusal are all absent. *L2*: writes to repo/knowledge substrate or integrity DB (single writer).
3. **What it makes possible**: Turns recurring integrity incidents into permanent organizational immunity in the same change (`# SECTION A-DELTA` D2), rather than relying on human memory.
4. **What it costs**: Adds artifact-classification logic and closure friction; low reversibility cost if stored as rows/tests, higher if codified as strict `lint` rules that block future commits (`L5`).
5. **What it breaks**: Prevents trivial incident closure, but if a wrong finding generates a rigid lint rule (`L7`), false positives can block valid changes across the repo until the rule is reverted; reversible via git/artifact deprecation (not a graft, no `revert_graft`).
6. **Its falsifier**: If >50% `[ASSUMPTION]` of generated artifacts are subsequently disabled/reverted as false positives, or duplicate existing rules, without reducing repeat findings (`[UNCONFIRMED]` whether J2 fires >1x per finding, `# SECTION D-EVIDENCE` D5).

#### 2. J5 — Heartbeat tick (`service.py`) → Arbiter (`balance.reading()`)
1. **The join**: Invoke `balance.reading()` on an armed periodic loop in `service.py` and persist each tick’s reading so an automated decider has live arbiter state.
2. **What exists on each side**: `service.py` runs 5 armed periodic loops (`[CERT]`, `# SECTION D-EVIDENCE` D3); `holon/integrity/balance.py:509` (580 lines `[LIVE]`, `# SECTION D-EVIDENCE` D1–D2) computes four readings, called only by `holon/cli.py:725-726` (`[LIVE]`, D2). *L1*: tick scheduler exists, reading calculator exists; tick invoker/writer and stale-reading refusal are absent. *L2*: `balance.py` writes to integrity’s own DB (1 writer).
3. **What it makes possible**: Satisfies design §4.1 (*"one reading per tick"*, `# SECTION A-DELTA` D1) autonomously rather than only when a human runs the CLI.
4. **What it costs**: Adds a tick-history table (requires a new migration under `# SECTION C-LAW` Law 6, harder to drop later, `L5`) and per-tick DB I/O every 30 min.
5. **What it breaks**: Without J5, stale/unmeasured system state cannot trigger Eros; with J5, a corrupted or slow `balance.reading()` on the heartbeat could stall the 30-min `doctor`/`lint` loop. Mitigated by bounding `reading()` runtime and failing open to read-only reporting while refusing Eros intake (`L7`).
6. **Its falsifier**: Tick readings remain identical across weeks or are never consumed by any downstream gate (`[UNCONFIRMED]` whether any loop reading has ever been consumed, `# SECTION D-EVIDENCE` D5).

#### 3. J1 — Arbiter (`balance.reading()`) → Eros decider (`variation.py`)
1. **The join**: Read the latest `balance.reading()` inside an Eros intake/gate function to permit, throttle, or refuse `variation.open_trial()` and `promote()`.
2. **What exists on each side**: `balance.py` computes four readings (`integrity_debt`, `exploration_debt`, `novelty_slots`, `other_allowance` — inferred from `[LIVE]` grep hits, `# SECTION D-EVIDENCE` D1) with zero gating functions (`[LIVE]`, D2); `holon/execution/variation.py` (880 lines, 35 functions `[LIVE]`, D1) implements `open_trial`, `close_trial`, `retain`, `promote`, `revert_graft` (`# SECTION A-DELTA` D1), disarmed (`evolution_intake_every_min=0` `[CERT]`, D3). *L1*: reading producer and trial engine exist; decider reader and budget refusal are absent. *L2*: `variation.py` opens integrity’s DB read-only and writes only to execution’s DB (Law 3 preserved).
3. **What it makes possible**: Allows Eros (`evolution_intake_every_min > 0`, `L3` build-forward) to operate autonomously while bounded by live integrity debt and novelty slot capacity.
4. **What it costs**: Couples Eros throughput to Agape’s debt metrics; reversible at policy/config level (`L5`), though resulting retained grafts must be rolled back individually.
5. **What it breaks**: A wrong integrity finding inflating `integrity_debt` starves Eros; conversely, wrong `exploration_debt` permits premature trials (`L7`). Protected because `variation.py` enforces `min_samples` (14 refs `[LIVE]`, D1) before `retain` and every graft is reversible via `revert_graft` (`# SECTION E-ANALYSIS` E2).
6. **Its falsifier**: Eros throughput remains zero or oscillates between full-lockout and unassayed bursts because `novelty_slots`/`integrity_debt` lack empirical denominators (`[UNCONFIRMED]` relative throughput & queue depth, `# SECTION D-EVIDENCE` D5, `L6`).

#### 4. J3 — Class birth (`manifest.declare()`) → `expiry` & `fitness` refusal
1. **The join**: Enforce a hard refusal in `manifest.declare()` whenever a declared class omits `expiry` or `fitness`.
2. **What exists on each side**: `variation.py:630` calls `manifest.declare()` in `holon/execution/manifest.py` (271 lines `[LIVE]`, `# SECTION D-EVIDENCE` D1, D4) writing to `record_manifest` (0033, `# SECTION A-DELTA` D1); `balance.py:272-298` reads `expiry` and `fitness` back and reports missing values as prose (`# SECTION A-DELTA` D1). *L1*: writer and reader exist; **refusal is absent**. *L2*: single writer (`manifest.py` in `execution`), Law 3 intact.
3. **What it makes possible**: Guarantees every new class carries a birth-time fitness contract and bounded lifetime before entering the runtime (`# SECTION A-DELTA` D1 4.3).
4. **What it costs**: Blocks ad-hoc or legacy callers of `manifest.declare()` that lack `expiry`/`fitness`; trivially reversible in code (`L5`), no schema change.
5. **What it breaks**: Separation currently allows silent accretion; joining risks blocking valid classes whose fitness metric isn't measurable at declaration time (`L7`: wrong refusal, reversible by supplying initial baseline + short `expiry`).
6. **Its falsifier**: Legitimate variation trials fail repeatedly at `manifest.declare()` because `fitness` cannot be specified prior to assay bootstrap, forcing callers to supply dummy values (bypassing the invariant).

#### 5. J4 — Branch I (`integrity`) → `record_manifest` (`expiry` & `supersedes`) via Law-3 handoff
1. **The join**: Route Branch I’s quarantine/expiry/supersession decisions as read-only integrity directives ingested by `manifest.py`’s single writer to update `expiry` and `supersedes` in `record_manifest`.
2. **What exists on each side**: `record_manifest` (migration `0033`, 12 refs `[LIVE]`, `# SECTION D-EVIDENCE` D1) has the columns; `variation.py:630` calls `manifest.declare()` (`[LIVE]`, D4); `holon/integrity/` audits and quarantines (`# SECTION B-ASK`), yet no path sets `expiry` or `supersedes` (`# SECTION A-DELTA` D1 4.2). *L1*: manifest writer exists; Branch I directive writer, manifest reconciliation reader, and disjoint-field refusal are absent. *L2*: **Direct Branch I writes to `record_manifest` would create a second DB writer and violate Law 3 (`# SECTION C-LAW` 3)**; must be redesigned as `integrity` writing its own directive log and `manifest.py` reading it read-only to apply `expiry`/`supersedes`.
3. **What it makes possible**: Closes the Record Manifest lifecycle so expired or superseded classes are actually retired and visible to `balance.py:272-298`.
4. **What it costs**: Requires a directive table/migration (Law 6, `L5`) and asynchronous reconciliation lag between Branch I decision and `record_manifest` state.
5. **What it breaks**: A false integrity finding could prematurely expire or supersede a healthy class (`L7`); mitigated by requiring grace periods/assay confirmation and retaining prior `supersedes` chain so expiry can be overturned via a new directive (or graft rollback via `revert_graft`).
6. **Its falsifier**: `expiry` or `supersedes` updates lag behind active trials enough to cause stale promotions, or `manifest.py` rejects directives due to field-ownership conflicts.

#### 6. J6 (Missed by E3) — Consecutive `lint`/`doctor` runs → Finding-recurrence ledger
1. **The join**: Record class-fingerprinted findings across `lint`/`doctor` ticks in an integrity recurrence ledger so a finding class recurring twice without a linked artifact automatically emits a new escalation finding (`# SECTION A-DELTA` D2).
2. **What exists on each side**: `doctor_every_min=30` and `lint_every_min=30` run continuously (`[CERT]`, `# SECTION D-EVIDENCE` D3) and failing checks open incidents (`# SECTION E-ANALYSIS` E1); `REGRESSION.md` + `ref.guard` tracks guard tests (`[CERT]`, D4). Nothing links tick `N` findings to tick `N+1`. *L1*: finding stream exists; persistence writer, recurrence reader, and duplicate-finding suppression/escalation refusal are absent. *L2*: single writer in `integrity` DB.
3. **What it makes possible**: Enforces `# SECTION A-DELTA` D2’s second rule (*"a finding that recurs twice with no such artifact should itself be a finding"*), catching silent non-internalization.
4. **What it costs**: Adds a finding-history migration (Law 6, `L5`) and fingerprint-normalization maintenance.
5. **What it breaks**: Noisy or non-deterministic `lint`/`doctor` checks (`L7`) will trip recurrence escalations every hour, flooding incidents until the underlying check is fixed or suppressed; no graft involved, reversible by clearing/fixing the rule.
6. **Its falsifier**: >30% `[ASSUMPTION]` of 2x escalations trace to transient environment flakes rather than un-internalized defect classes (`[UNCONFIRMED]` whether J2 fires >1x per finding, `# SECTION D-EVIDENCE` D5).

#### 7. J7 (Missed by E3) — Eros `revert_graft` / failed assay → Agape `integrity_debt` & `REGRESSION.md`
1. **The join**: Emit a structured failure-class event whenever `variation.revert_graft()` or a failed `close_trial()` runs, consumed by `balance.py` into `integrity_debt` and flagged for `REGRESSION.md`.
2. **What exists on each side**: `variation.py` implements `close_trial` and `revert_graft` (`# SECTION A-DELTA` D1, `# SECTION E-ANALYSIS` E2); `balance.py` tracks `integrity_debt` (4 refs `[LIVE]`, `# SECTION D-EVIDENCE` D1) and `REGRESSION.md` holds regression guards (`[CERT]`, D4). Currently one-way silence: Eros rollbacks do not inform Agape. *L1*: rollback effector exists; failure-event writer, Agape reader, and retry-cooldown refusal (`evolution_retry_days`, `[CERT]` D3) are absent. *L2*: `variation.py` writes to execution’s DB; `balance.py` reads it read-only (Law 3 preserved).
3. **What it makes possible**: Stops Eros from endlessly retrying failed variations and ensures rolled-back grafts leave an integrity trace.
4. **What it costs**: Couples Eros failure history to Agape debt calculation; reversible via event schema versioning (`L5`).
5. **What it breaks**: A transient infrastructure error during an assay could falsely inflate `integrity_debt` and freeze unrelated trials (`L7`); mitigated by separating assay-failure vs. infrastructure-abort codes and bounding retry cooldown via `evolution_retry_days`.
6. **Its falsifier**: `evolution_retry_days` (`[CERT]` D3) stays un-triggered or `integrity_debt` spikes from benign exploratory trials that failed safely inside assay bounds.

#### 8. J8 (Missed by E3) — `Work._set` outcomes & scheduled retros → `variation.open_trial` intake & `assay` (`min_samples`)
1. **The join**: Feed terminal `Work._set` events (`done`/`failed`/`cancelled`) and scheduled `dept_retro_days`/`review_every_days` outputs into Eros’s candidate-trial queue and `assay` sample counter (`min_samples`).
2. **What exists on each side**: `# SECTION C-LAW` Law 4 logs hash-chained status events via `Work._set` (and `Work.replan` for terminal reopens); `service.py` runs `dept_retro_days=7` and `review_every_days=7` (`[CERT]`, `# SECTION D-EVIDENCE` D3); `variation.py` has `open_trial` and `assay` requiring `min_samples` (14 refs `[LIVE]`, D1). *Note*: on A-side, `work.db` currently has 0 tables (`[UNCONFIRMED]`, D5). *L1*: `Work._set` writer and `variation.py` exist; intake/sample reader and un-sampled promotion refusal exist in `variation.py` (`retain` gates on assay, `# SECTION E-ANALYSIS` E2) only once fed. *L2*: if `Work` and `variation` share `execution` DB, single writer; if separate DBs, `variation` reads `work.db` read-only.
3. **What it makes possible**: Gives Eros real candidate proposals and real runtime denominators (`min_samples`) so arming `evolution_intake_every_min` is grounded in actual work outcomes rather than synthetic triggers (`L6`).
4. **What it costs**: Depends on `work.db` schema existing and populating on stack A (`[UNCONFIRMED]`, D5); couples work-graph event shape to assay extractors (`L5`).
5. **What it breaks**: Reopened works via `Work.replan` write hash-chained events directly outside `_set` (`# SECTION C-LAW` 4); an intake reader assuming `_set` is the sole writer will miscount sample outcomes (`L7`).
6. **Its falsifier**: `work.db` remains empty on stack A (`[UNCONFIRMED]`, D5) or `min_samples` is never reached across `review_every_days=7` windows.

#### 9. J9 (Address-level join, `# SECTION E-ANALYSIS` E6.5) — Symmetric package home for Eros ↔ Agape
1. **The join**: Give Eros its own top-level capability package matching `holon/integrity/` (with compatibility re-exports in `holon/execution/`), and split `AGENTS.md`’s overloaded execution row accordingly.
2. **What exists on each side**: `holon/integrity/` has 14 modules (7,064 lines, `# SECTION E-ANALYSIS` E6.2); Eros sits inside 2 of 21 files in `holon/execution/` (`variation.py` + `manifest.py`, 880 + 271 lines `[LIVE]`, `# SECTION D-EVIDENCE` D1) under one `AGENTS.md` row covering 8 concerns (`# SECTION E-ANALYSIS` E6.3). *L1*: code exists; symmetric capability boundary and map index are absent. *L2*: clarifies exact DB ownership per capability under Law 3.
3. **What it makes possible**: Makes the two drives symmetrically addressable by `balance.py`, `lint`, `AGENTS.md`, and maintainers (`# SECTION E-ANALYSIS` E6.5).
4. **What it costs**: Import-path churn and `AGENTS.md` / lint-pack updates (`L5`); keeping thin re-exports in `holon/execution/` preserves compatibility at low reversibility cost.
5. **What it breaks**: Moving files without checking `census_execution.py` edges (13 module-scope edges, `# SECTION E-ANALYSIS` E6.1) could introduce circular imports between execution and evolution (`L7` non-graft failure: caught by `lint` and tests under Law 9).
6. **Its falsifier**: Moving `variation.py` + `manifest.py` introduces a non-trivial SCC into the currently acyclic graph (`0` SCCs, `# SECTION E-ANALYSIS` E6.1) or breaks external callers without reducing execution-layer coupling.

---

### Q2 — What is the smallest change that connects them?

Ranked by minimal first-wire footprint (one writer, one reader, one refusal—without rebuilding existing mechanisms or disarming capabilities, `L3`):

#### 1. C-J3 — Declaration-time refusal in `manifest.declare()`
1. **The smallest change**: Add a 5-line guard at the top of `manifest.declare()` in `holon/execution/manifest.py` raising a contract error if `expiry` or `fitness` is `None`/empty.
2. **What exists**: `manifest.declare()` (`variation.py:630` `[LIVE]`, `# SECTION D-EVIDENCE` D4) and `balance.py:272-298` (`# SECTION A-DELTA` D1).
3. **What it makes possible**: Turns `balance.py`’s passive complaint into an enforced birth invariant across all new classes.
4. **What it costs**: Zero migrations, zero new tables (`L5`); requires updating any existing caller/test of `manifest.declare()` under Law 9 (`# SECTION C-LAW`).
5. **What it breaks**: Callers registering non-expiring core primitives will fail until given an explicit `expiry` + baseline `fitness`; reversible by adjusting the guard (`L7`).
6. **Its falsifier**: Existing tests fail because legitimate non-Eros classes call `manifest.declare()` without an assayable `fitness` concept.

#### 2. C-J5 — Invoke `balance.reading()` inside `service.py`’s existing 30-min loop
1. **The smallest change**: Call `balance.reading()` at the end of `doctor_every_min`/`lint_every_min` (`30` min `[CERT]`, `# SECTION D-EVIDENCE` D3) and write the latest JSON summary to a single `latest_balance` row/file owned by `holon/integrity/`.
2. **What exists**: `service.py`’s 5 periodic loops (`[CERT]`, `# SECTION D-EVIDENCE` D3) and `balance.reading()` (`balance.py:509` `[LIVE]`, D2).
3. **What it makes possible**: Produces a live, machine-readable arbiter reading every 30 minutes (`# SECTION A-DELTA` D1 4.1) instead of CLI-only stdout (`holon/cli.py:725-726` `[LIVE]`, D2).
4. **What it costs**: One new integrity state row/record (if table-backed, requires 1 migration, Law 6, `L5`); negligible CPU cost.
5. **What it breaks**: If `balance.reading()` raises an exception, it must not abort `doctor`/`lint`; catch, emit a doctor incident, and leave the prior reading marked stale (`L7`).
6. **Its falsifier**: `reading()` takes >30 min or fails because `work.db` is empty (`[UNCONFIRMED]`, `# SECTION D-EVIDENCE` D5).

#### 3. C-J1 — Pure gate predicate `balance.allow_variation(reading)` read by `variation.open_trial()`
1. **The smallest change**: Add `allow_variation(reading) -> (bool, reason)` in `balance.py` and call it read-only at `variation.open_trial()` before opening a trial, then set `evolution_intake_every_min` > `0` (`L3`) only when `latest_balance` is fresh.
2. **What exists**: `balance.reading()` (`[LIVE]`, D2), `novelty_slots` (11 refs `[LIVE]`, D1), `integrity_debt` (4 refs `[LIVE]`, D1), and `variation.open_trial()` (`# SECTION A-DELTA` D1).
3. **What it makes possible**: Connects the arbiter to Eros gating (`# SECTION E-ANALYSIS` E3 J1) while keeping `evolution_intake_every_min` armed rather than `0`.
4. **What it costs**: Pure function + 1 read-only check (`L5`: trivially reversible); assumes threshold constants before empirical throughput exists (`L6`, `[UNCONFIRMED]`, D5).
5. **What it breaks**: A wrong integrity finding spikes `integrity_debt` and blocks `open_trial`; mitigated by keeping `open_trial` failures non-destructive and all retained grafts reversible via `revert_graft` (`L7`).
6. **Its falsifier**: `open_trial()` is blocked 100% of the time or opens trials despite critical `doctor` failures.

#### 4. C-J4 — Read-only `integrity_directives` emission polled by `manifest.py`
1. **The smallest change**: Have `holon/integrity/` append `(class_id, action='expire'|'supersede', value, reason)` to its own table/log, and add `manifest.sync_directives()` to read it read-only and update `expiry`/`supersedes` in `record_manifest`.
2. **What exists**: `record_manifest` (0033, `# SECTION A-DELTA` D1), `manifest.py`, and `holon/integrity/` audit outputs (`# SECTION E-ANALYSIS` E1).
3. **What it makes possible**: Gives Branch I control over `expiry` and `supersedes` without creating a second writer on `record_manifest`’s DB (Law 3, `L2`).
4. **What it costs**: Requires one integrity-DB migration (Law 6, `L5`) and one sync call in `manifest.py` / `service.py`.
5. **What it breaks**: A wrong Branch I directive could mark an active class superseded (`L7`); mitigated by refusing `supersede` while an assay trial is `open` and requiring a minimum grace window before pruning.
6. **Its falsifier**: Directives pile up un-applied or collide with `variation.py:630` writes.

#### 5. C-J2 — Closure-gate check linking class-naming findings to an artifact ID
1. **The smallest change**: Require any incident/repair closure referencing a defect class to pass an `artifact_ref` (`REGRESSION.md` row ID, `lint` rule ID, `doctor` check ID, or brief/memory ID) checked by `ref.guard`-style validation, refusing closure without it.
2. **What exists**: `REGRESSION.md` + `ref.guard` in `holon/integrity/lint.py` (`[CERT]`, `# SECTION D-EVIDENCE` D4) and `lint`/`doctor` findings (`# SECTION E-ANALYSIS` E1).
3. **What it makes possible**: Enforces the Agape→Eros durable-artifact contract (`# SECTION A-DELTA` D2) immediately without building an autonomous LLM rule-writer first.
4. **What it costs**: Zero schema changes if validated via existing `REGRESSION.md`/lint checks (`L5`); adds human/agent authoring step at incident close.
5. **What it breaks**: Emergency fixes could be delayed if an artifact ID is required before closing (`L7`); mitigated by allowing a time-bounded `memory`/`brief` lesson row as the minimum valid artifact in the same commit.
6. **Its falsifier**: Operators routinely enter placeholder `artifact_ref` strings to bypass the refusal without creating real guards.

#### 6. C-J6 — `finding_recurrence` counter in integrity’s 30-min loop
1. **The smallest change**: Store `(class_fingerprint, count, artifact_ref)` per `lint`/`doctor` run and emit a `finding.uninternalized_recurrence` finding whenever `count >= 2` and `artifact_ref` is empty.
2. **What exists**: 30-min `doctor` and `lint` loops (`[CERT]`, `# SECTION D-EVIDENCE` D3) and `REGRESSION.md` (`[CERT]`, D4).
3. **What it makes possible**: Directly implements `# SECTION A-DELTA` D2’s 2x-recurrence invariant.
4. **What it costs**: One integrity migration (`L5`, Law 6) + deterministic fingerprinting of findings.
5. **What it breaks**: Unstable finding messages generate distinct hashes (missing recurrence) or identical hashes across unrelated bugs (false escalation, `L7`).
6. **Its falsifier**: Same defect class recurs >2 times under slightly altered wording without incrementing `count`.

#### 7. C-J7 & C-J8 — Minimal read-only feedback links (`revert_graft` → `balance`, `Work._set` → `assay`)
1. **The smallest change**: Log `revert_graft`/failed `close_trial` records in execution’s DB for `balance.py` to read read-only (`C-J7`), and query terminal `Work._set` + `Work.replan` event counts into `variation.py`’s `min_samples` check (`C-J8`).
2. **What exists**: `variation.revert_graft` (`# SECTION A-DELTA` D1), `balance.py` `integrity_debt` (`[LIVE]`, `# SECTION D-EVIDENCE` D1), `Work._set` & `Work.replan` (`# SECTION C-LAW` 4).
3. **What it makes possible**: Closes the Eros→Agape failure loop and feeds real sample denominators to assays once `work.db` is populated (`[UNCONFIRMED]`, D5).
4. **What it costs**: Read-only queries (`L2` compliant, `L5` easily reversible); `C-J8` yields zero samples until `work.db` has tables (`[UNCONFIRMED]`, D5).
5. **What it breaks**: Ignoring `Work.replan` causes `C-J8` to treat reopened failed works as permanent failures (`# SECTION C-LAW` 4, `L7`).
6. **Its falsifier**: `min_samples` stays unreached or `Work.replan` events are missed by the assay counter.

---

### Q3 — What is the architectural upgrade, and what does it cost?

When simple wires are insufficient, four structural upgrades are required. Under **L4**, we explicitly resolve `# SECTION A-DELTA` D2–D3: the Agape→Eros edge writes to **both** a knowledge substrate (runtime memory/brief/rule artifacts) and—when code/tests are needed—the existing 8-stage work graph, **without** adding a 9th `variation` stage.

#### 1. U1 — Dual-Substrate Agape→Eros Knowledge & Work Bridge (resolving L4 without a 9th stage)
1. **The upgrade**: Add a `finding_ledger` + `knowledge_artifacts` migration in `holon/integrity/` for direct runtime knowledge writes (brief lines, memory lessons, recurrence tracking) while routing code-level rules/doctor checks/guard tests (`# SECTION C-LAW` Law 9) through the existing 8-stage work graph (`repair` or `plan→execute→verify`) linked by `finding_id`, rather than adding a 9th `variation` stage to `vocab.STAGES`.
2. **What exists on each side**: `vocab.STAGES` has 8 fixed members (`[LIVE]`, `# SECTION D-EVIDENCE` D2); `lint.py` + `REGRESSION.md` (`[CERT]`, D4) exist; `tools/tests_first_gate.py` enforces Law 9 (`# SECTION C-LAW`).
3. **What it makes possible**: Supports `# SECTION A-DELTA` D3’s distinction (*knowledge moves via substrate writes; code changes move via staged work*) without breaking generated schemas, validators, MCP tools, or Law 9.
4. **What it costs**: Adds 2 integrity tables via new migration (Law 6, irreversible without forward migration, `L5`), plus a `finding_id` foreign/reference field on `REGRESSION.md` / work metadata; keeps `vocab.py` and `contract.py` intact (Law 5).
5. **What it breaks**: Splitting between direct knowledge writes and staged code work creates a gap if agents always pick the easy memory-row write to satisfy J2 instead of writing real `lint`/guard tests (`L7`). Guarded by J6 escalating classes that recur *after* a soft memory-row write to mandatory guard-test work.
6. **Its falsifier**: >70% `[ASSUMPTION]` of recurring classes resolve only after a `repair` code work + guard test, proving runtime-only knowledge rows cannot contain that defect class.

#### 2. U2 — Law-3-Compliant Manifest Reconciliation Protocol (`integrity_directives` → `manifest.apply_directives()`)
1. **The upgrade**: Replace design §4.2’s ambiguous *"one object, two writers"* with an explicit single-writer protocol: `holon/integrity/` writes `integrity_directives` in its own DB, and `holon/execution/manifest.py` is the sole writer to `record_manifest` (0033), pulling directives read-only.
2. **What exists on each side**: `manifest.py` (271 lines `[LIVE]`, `# SECTION D-EVIDENCE` D1), `record_manifest` (0033, `# SECTION A-DELTA` D1), `AGENTS.md` Law 3 (`# SECTION C-LAW`).
3. **What it makes possible**: Enables Branch I (`expiry`, `supersedes`) and Eros (`manifest.declare()`, `fitness`) to share one logical object safely across capability boundaries without violating Law 3 (`L2`).
4. **What it costs**: One migration in `integrity` (Law 6, `L5`), eventual-consistency delay between directive write and manifest sync, and an idempotent sync loop.
5. **What it breaks**: Stale directives applied out of order could resurrect an expired class or supersede a newer version (`L7`); prevented by monotonic directive sequence numbers and `manifest.py` refusing updates whose `supersedes` target has a newer version.
6. **Its falsifier**: Reconciliation lag exceeds the 30-min tick cadence or produces out-of-order state flips in `record_manifest`.

#### 3. U3 — Symmetric Eros Capability Home (`holon/evolution/` or `holon/eros/`) + Arbiter History Table
1. **The upgrade**: Extract `variation.py`, `manifest.py`, and the Eros decider interface out of `holon/execution/` into a sibling package alongside `holon/integrity/` (leaving thin compatibility re-exports in `holon/execution/`), and add an `arbiter_readings` table in `integrity`’s DB.
2. **What exists on each side**: `holon/integrity/` (14 modules, 7,064 lines, `# SECTION E-ANALYSIS` E6.2) vs. `holon/execution/{variation,manifest}.py` (2 of 21 files, E6.2); `balance.py` has no persisted reading log (`[LIVE]`, `# SECTION D-EVIDENCE` D2).
3. **What it makes possible**: Gives the arbiter two symmetrically named, symmetrically owned drives (`# SECTION E-ANALYSIS` E6.5) and gives `balance.py` historical trend lines to compute debt slopes rather than instantaneous snapshots.
4. **What it costs**: Package refactor touching imports across `holon/` and `tests/` (Law 9), `AGENTS.md` map update, and one migration for `arbiter_readings` (`L5`: DB table persists via Law 6).
5. **What it breaks**: Could accidentally create cross-package circular imports or break Law 3 if DB ownership is split carelessly (`L2`, `L7`); prevented by enforcing unidirectional read-only interfaces and checking `0` SCCs via `census_execution.py` (`# SECTION E-ANALYSIS` E6.1).
6. **Its falsifier**: Package extraction introduces non-trivial SCCs or leaves `holon/execution/` callers tightly coupled to Eros internals.

#### 4. U4 — Execution-to-Assay Telemetry Bridge (once stack A `work.db` is live)
1. **The upgrade**: Build a read-only telemetry adapter reading `Work._set` and `Work.replan` event chains into `variation.py`’s assay accumulator once stack A’s `work.db` is initialized and populated.
2. **What exists on each side**: `Work._set` + `Work.replan` (`# SECTION C-LAW` 4); `variation.py` assay with `min_samples` (14 refs `[LIVE]`, `# SECTION D-EVIDENCE` D1); A-side `work.db` currently has 0 tables (`[UNCONFIRMED]`, D5).
3. **What it makes possible**: Makes `fitness` and `min_samples` empirical measurements of stack A runtime rather than unmeasured constants (`L6`).
4. **What it costs**: Cannot be calibrated or verified until stack A executes live work (currently `[UNCONFIRMED]`, `# SECTION D-EVIDENCE` D5; borrowing stack B metrics is barred by Law 10, `# SECTION C-LAW`); low reversibility cost as a read-only adapter (`L5`).
5. **What it breaks**: Reading raw row state instead of the hash-chained event log misses `Work.replan` transitions (`# SECTION C-LAW` 4), skewing failure fitness (`L7`).
6. **Its falsifier**: Assay fitness deltas remain noisy or uncorrelated with `Work` terminal outcomes after `min_samples` trials close.

---

### Q3b — Architectural fragmentation

Ranked classification of the four `# SECTION E-ANALYSIS` E6 findings—explicitly separating **real fragmentation**, **symptom**, and **not fragmentation at all**:

#### 1. Tree asymmetry between drives — **REAL FRAGMENTATION (Structural)**
1. **The finding & upgrade**: Classify `holon/integrity/` (14 modules) vs. `holon/execution/{variation,manifest}.py` (2 of 21 files) as the primary architectural fragmentation (`# SECTION E-ANALYSIS` E6.2), resolved by Upgrade U3.
2. **What exists**: `holon/integrity/` (7,064 lines, `# SECTION E-ANALYSIS` E1) vs. `variation.py` (880 lines) + `manifest.py` (271 lines `[LIVE]`, `# SECTION D-EVIDENCE` D1).
3. **What it makes possible**: Gives Eros an explicit capability address, clear DB ownership (Law 3), and symmetrical governance alongside Agape (`# SECTION E-ANALYSIS` E6.5).
4. **What it costs**: Refactoring imports + updating `AGENTS.md` and `lint` pack rules (`L5`); reversible via re-export shims.
5. **What it breaks**: Splitting without clear DB ownership risks creating multi-writer DB violations (Law 3, `L2`).
6. **Its falsifier**: `variation.py` and `manifest.py` share tight bidirectional state with the other 19 execution modules such that extraction degrades cohesion.

#### 2. Missing `status:` on 59 of 134 design records — **REAL FRAGMENTATION (Governance / Authority)**
1. **The finding & upgrade**: Classify the 59 statusless design records (64 `record.status` warnings, `# SECTION E-ANALYSIS` E6.4) as real authority fragmentation, resolved by adding a mandatory `status:` gate in `lint --strict` after triaging the 59 records.
2. **What exists**: 134 design records (`docs/design/`), 59 missing `status:`, and an existing `record.status` lint check emitting warnings (`# SECTION E-ANALYSIS` E6.4).
3. **What it makes possible**: Prevents future joins (like J1/J2) from binding to superseded or draft design assumptions (such as the retracted *"none exists"* claim in `# SECTION A-DELTA`).
4. **What it costs**: One-time triage of 59 docs (`L5`: metadata-only, fully reversible).
5. **What it breaks**: Elevating `record.status` from warning to strict gate immediately breaks CI until the 59 legacy records are triaged (`L7`: wrong gate order).
6. **Its falsifier**: Triaging `status:` reveals no conflicting or superseded design assumptions among the 59 records.

#### 3. `AGENTS.md` collapsing `holon/execution/` into one row — **SYMPTOM (of Item 1)**
1. **The finding & upgrade**: Classify `AGENTS.md`’s single semicolon-separated row for 8 execution concerns (`# SECTION E-ANALYSIS` E6.3) as a documentation symptom of the tree asymmetry, cured by splitting the map once U3 extracts Eros.
2. **What exists**: `AGENTS.md` execution row listing 8 concerns over 21 files (`# SECTION E-ANALYSIS` E6.3).
3. **What it makes possible**: Makes capability ownership legible to operators and agents reading `AGENTS.md`.
4. **What it costs**: Documentation edit only (`L5`: trivially reversible).
5. **What it breaks**: Updating `AGENTS.md` *before* U3 creates a map that disagrees with the directory tree (`L7`).
6. **Its falsifier**: Splitting the `AGENTS.md` row without U3 still forces every capability lookup back into the same 21-file directory.

#### 4. `holon/execution/` module graph — **NOT FRAGMENTATION AT ALL**
1. **The finding & upgrade**: Reject any "code fragmentation" refactor of `holon/execution/`, because the census measured an acyclic DAG with zero non-trivial SCCs (`# SECTION E-ANALYSIS` E6.1); leave the 19 work-graph modules intact (`L3`).
2. **What exists**: `census_execution.py` measured 21 modules, 13 module-scope edges, 0 non-trivial SCCs, hub around `service` with fan-out 5 (`# SECTION E-ANALYSIS` E6.1).
3. **What it makes possible**: Avoids destructive churn on a clean DAG (`# SECTION E-ANALYSIS` E6.1).
4. **What it costs**: Zero cost (`L5`).
5. **What it breaks**: "Fixing" imaginary fragmentation by merging or splitting clean DAG modules risks introducing real cycles (`L7`).
6. **Its falsifier**: Re-running the census on `3a7f700` finds non-trivial SCCs or hidden dynamic/runtime coupling absent from module-scope edges.

---

### Q4 — What breaks if the two drives are joined?

Ranked failure modes currently prevented by separation (`# SECTION E-ANALYSIS` E4), and the specific safeguard required for each (`L7`, `L2`, `L6`):

#### 1. A wrong integrity finding causes a destructive graft or freezes valid evolution (`L7`)
1. **The safeguard**: Gate all Eros grafts behind `variation.py`’s three existing assay/promotion/reversibility gates (`min_samples`, independent successes, `revert_graft`) plus an integrity-confidence / grace-period check on J1 and J4.
2. **What exists**: `variation.py` three gates + `revert_graft` (`# SECTION A-DELTA` D1, `# SECTION E-ANALYSIS` E2); `lint`/`doctor` checks (`# SECTION E-ANALYSIS` E1).
3. **What it makes possible**: Lets Agape trigger and constrain Eros safely because every resulting graft remains assay-gated and reversible (`# SECTION E-ANALYSIS` E2).
4. **What it costs**: Slower adaptation latency (must survive `min_samples` and grace windows, `L5`).
5. **What it breaks**: Separation previously guaranteed a false `lint`/`doctor` alarm could never touch Eros; joining exposes Eros to false alarms (`# SECTION E-ANALYSIS` E4). *Note*: J2 code-level artifacts (new `lint` rules) are **not** managed by `revert_graft`, so they require Law 9 tests + git revertability.
6. **Its falsifier**: A joined false finding bypasses `min_samples` or causes an irreversible schema/state mutation (`revert_graft` fails).

#### 2. Law 3 violation: dual-writer DB collision on `record_manifest` (`L2`)
1. **The safeguard**: Enforce single-writer ownership via U2 (`integrity` writes `integrity_directives` in its own DB; `manifest.py` is sole writer to `record_manifest` and refuses conflicting Eros/Agape field mutations).
2. **What exists**: `AGENTS.md` Law 3 (`# SECTION C-LAW`), `record_manifest` (`# SECTION A-DELTA` D1), `manifest.py` (`# SECTION D-EVIDENCE` D1).
3. **What it makes possible**: Realizes disjoint-field updates without SQLite write-lock contention or silent row overwrites (`# SECTION E-ANALYSIS` E4).
4. **What it costs**: One extra directive table + polling delay (`L5`).
5. **What it breaks**: Literal "two writers, disjoint fields" (`# SECTION A-DELTA` D1 4.2) on one SQLite DB breaks Law 3 immediately if `integrity` and `execution` run concurrently.
6. **Its falsifier**: Audit of `.db` files (currently **not in evidence**) shows `integrity` and `execution` already share a single writer process—or shows concurrent writes failing with `SQLITE_BUSY`.

#### 3. Uncalibrated arbiter causes drive starvation or unmeasured burstiness (`L6`)
1. **The safeguard**: Enforce non-zero minimum floors on both `novelty_slots` (or Agape audit ticks) and require `min_samples` > 0 plus fresh tick readings (`J5`) before arming `evolution_intake_every_min > 0`.
2. **What exists**: `balance.py` `novelty_slots` (11 refs), `other_allowance` (5 refs), `integrity_debt` (4 refs), `exploration_debt` (4 refs), `min_samples` (14 refs `[LIVE]`, `# SECTION D-EVIDENCE` D1).
3. **What it makes possible**: Prevents J1 from swinging between permanent Eros starvation and runaway un-assayed variation (`# SECTION E-ANALYSIS` E4).
4. **What it costs**: Tuning debt weights remains a heuristic preference until A-side throughput, queue depth, and loop consumption are measured (`[UNCONFIRMED]`, `# SECTION D-EVIDENCE` D5, `L6`).
5. **What it breaks**: Separation prevented cross-drive starvation (`# SECTION E-ANALYSIS` E4); a naive arbiter without floors can lock out Eros indefinitely during minor lint debt.
6. **Its falsifier**: Either drive records 0 completed cycles over a full 7-day `review_every_days` (`[CERT]`, `# SECTION D-EVIDENCE` D3) window while backlog exists.

#### 4. Duplicate-artifact & escalation storm between J2 and J6
1. **The safeguard**: Require canonical defect-class fingerprinting and an explicit cooldown/dedup lock before J6 escalates a 2x recurrence or J2 opens an artifact-authoring work item.
2. **What exists**: `lint` (`30` min), `doctor` (`30` min `[CERT]`, `# SECTION D-EVIDENCE` D3), `REGRESSION.md` (`[CERT]`, D4).
3. **What it makes possible**: Keeps the 30-min heartbeat from spawning duplicate work items or duplicate `REGRESSION.md` entries for the same unclosed incident (`[UNCONFIRMED]` whether J2 fires >1x per finding, D5).
4. **What it costs**: Fingerprint-registry maintenance (`L5`: row-level, reversible).
5. **What it breaks**: Joining 30-min periodic checks to artifact creation creates an amplification loop whenever an incident stays open across two ticks (`>30` min).
6. **Its falsifier**: More than one open work item or artifact row exists simultaneously for the same defect class fingerprint.

#### 5. Declaration-refusal deadlock in J3 (`manifest.declare()`)
1. **The safeguard**: Allow `manifest.declare()` to accept an explicit bootstrap `expiry` (e.g., 1 review cycle = 7 days) + pre-assay baseline `fitness` metric contract rather than requiring post-assay fitness at birth.
2. **What exists**: `manifest.declare()` (`variation.py:630` `[LIVE]`, `# SECTION D-EVIDENCE` D4) and `balance.py:272-298` (`# SECTION A-DELTA` D1).
3. **What it makes possible**: Prevents J3 from deadlocking brand-new experimental classes whose empirical fitness does not exist until after `open_trial` runs.
4. **What it costs**: Slightly weaker birth check (enforces *metric presence + bounded TTL*, not *proven fitness*, `L5`).
5. **What it breaks**: Over-strict birth refusal breaks legitimate `open_trial` bootstrapping.
6. **Its falsifier**: Trials cannot start (`open_trial` blocked) because `manifest.declare()` demands fitness measurements that only `close_trial()` can produce.

---

### The Ranking (Which Joins Matter Most, and Why)

1. **Rank 1 — J2 + J6 (Agape finding → durable knowledge artifact + 2x recurrence escalation, built on U1)**: This is the **only mechanism with zero existing code** (`# SECTION A-DELTA` D1, `# SECTION D-EVIDENCE` D4) and the core architectural gap identified by the design (`# SECTION A-DELTA`). Without J2+J6, Agape detects defects forever without compounding system immunity, and joining Eros without internalization just accelerates accretion.
2. **Rank 2 — J5 + J1 (Heartbeat tick → Arbiter → Eros decider, guarded by Q4 #1/#3)**: Four built mechanisms sit idle because `balance.reading()` only prints to CLI (`[LIVE]`, `# SECTION D-EVIDENCE` D2) and `evolution_intake_every_min` is `0` (`[CERT]`, D3). J5+J1 is the single switch that lets the two drives operate autonomously in tandem.
3. **Rank 3 — J3 (`manifest.declare()` expiry + fitness refusal)**: Closes the accretion hole at class birth (`balance.py:272-298` vs `variation.py:630`) using existing code and zero migrations.
4. **Rank 4 — J4 via U2 (`integrity_directives` → `manifest.py` single writer)**: Completes the Record Manifest lifecycle (`expiry`/`supersedes`) lawfully under Law 3 (`# SECTION C-LAW`).
5. **Rank 5 — J7 & J8 (Eros rollback→Agape debt; `Work._set`/`replan`→assay `min_samples`)**: Closes the reverse feedback loop (`Eros → Agape`) and supplies empirical denominators once stack A’s `work.db` is live (`[UNCONFIRMED]`, `# SECTION D-EVIDENCE` D5).
6. **Rank 6 — J9 / U3 (Symmetric Eros package home + `AGENTS.md` / design status triage)**: Essential structural clarity for long-term maintenance (`# SECTION E-ANALYSIS` E6.2–E6.5), but can follow once compatibility boundaries are clear.

---

### What the Pack Cannot See

**Verification of the pack’s candidate (`queue depth at the five chokepoints`)**: Queue depth is currently `[UNCONFIRMED]` (`# SECTION D-EVIDENCE` D5) only because stack A’s `work.db` has zero tables (`8 KB`). Once stack A executes live work and J5/J1/J8 are wired, queue depth across the five loops *becomes directly measurable* in `work.db`—so it is a transient pre-runtime gap, not a permanent blind spot a year post-join.

**What will still be unmeasured a year after these joins are made**: **Agape’s false-negative drift rate (defect classes that never trigger `lint`/`doctor` findings) and the counterfactual yield of trials refused by `balance.py`.** Every join above (J1–J8) operates solely on *detected* findings and *admitted* trials. A year after wiring them, `balance.py` can report `integrity_debt == 0` and steady Eros promotions while either (a) novel failure modes accumulate outside the 58 `lint` rules (`# SECTION E-ANALYSIS` E1) and `doctor` checks, or (b) overly conservative `novelty_slots` silently starve high-value variations that never enter `open_trial` to be assayed. Neither denominator is observable from inside the joined loop without external ground-truth audits or periodic randomized control/shadow assays.

---

### What I Would Join First If This Were My System

**I would join J3 (`C-J3`: refusing `manifest.declare()` calls that lack `expiry` or a `fitness` contract) first—even though I ranked J2+J6 and J5+J1 higher architecturally.**

Here is why: J2+J6 requires new migrations, fingerprinting, and a dual-substrate bridge (U1), and J5+J1 arms autonomous variation (`evolution_intake_every_min > 0`) on top of `[UNCONFIRMED]` A-side throughput (`# SECTION D-EVIDENCE` D5). Joining **J3** first touches two endpoints that already exist (`variation.py:630` `[LIVE]` and `balance.py:272-298`), obeys Law 3 with one writer (`manifest.py`), requires zero schema migrations (Law 6), zero vocabulary changes (Law 5), and installs the **anti-accretion floor** before any autonomous loop is armed. Putting J3 in place on day one guarantees that every subsequent trial, directive, or artifact-driven variation entered via J1, J4, or J2 is born bounded and assayable—rather than letting early bugs in J1/J2 leak un-expirable classes into `record_manifest`.
