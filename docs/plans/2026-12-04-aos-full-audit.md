# Holon AOS — full-scale audit, round 4 (2026-12-04)

**Audited:** working tree on `30393c6` plus the uncommitted peer wave (177 dirty paths, including
the `holon/cli.py` → `holon/cli/` package split and the new `holon/execution/{budget,command_ledger,
digest,evidence,sandbox,workspace}.py`, `holon/integrity/{heal,shadow,receipts,cordon,hostcheck}.py`,
`holon/capabilities/plugins.py`, `holon/core/circuit.py`).
**Assumed load:** one operator, one machine, a systemd user heartbeat every 2 minutes, dozens of
departments/automations, agent runs through `adapters/` harnesses.
**Method:** every claim below was measured against the working tree on 2026-12-04 (`wc -l`,
`grep -rn` for callers, `lint --strict`, `mcp.tools()` byte counts, `git status`). Findings the
2026-12-02 round-3 plan already carries are marked **[R3]** and only re-verified, not re-argued.

---

## 0. Process gate — read first

**The working tree is the next release and it is uncommitted.** `git status` shows 177 dirty paths:
the whole cli-package split, seven new execution modules, five new integrity modules, the plugins
capability, staged `docs/design/…job-outreach → docs/archive/` renames, and the dead-script
deletions. `AGENTS.md` is explicit: a launcher pointing at a checkout runs the working tree, so
these edits are **live on the next heartbeat tick, untested and unlinted**. The peer agent's first
task is not a finding — it is to land this wave as one commit per module (the round-3 plan says
the same), run the suite, and only then start the rows below. Every line number in this report was
measured on the dirty tree; after commits they will drift.

---

## 1. What this repo does (two sentences)

Holon is a stdlib-only Python kernel that runs a persistent agentic organization: departments,
employees, a stage pipeline (`research → shape → plan → approve → execute → verify → retro/repair`),
a hash-chained work/audit ledger, memory/skills/playbooks capabilities, a decision-model client,
and harness adapters — plus the integrity layer (`lint`, `doctor`, `heal`+`shadow`, `receipts`)
that watches itself. State lives in `$HOLON_HOME`; this repo is the distribution.

**The six mandates, verified state:**

| Mandate | State | Evidence |
|---|---|---|
| Autonomous execution architecture | **Strong.** Work graph, claims, isolation runner/broker, budgets, command ledger, sandbox, workspace merge-audit all exist and are wired into `service.py` | `holon/execution/{work,service,isolation,budget,command_ledger,sandbox,workspace}.py` |
| Self-operationalizing infrastructure | **Strong.** `doctor` sweep on the heartbeat → `_heal` (auto/agent/chair verdicts) → shadow admission → cordon → repair work routed by reach | `service.py:7040-7200`, `integrity/{heal,shadow,cordon}.py` |
| Post-execution reviewer (logging/telemetry) | **Partial.** Failure classification, dossier (measured writes + double-run probe), run receipts, `runs` telemetry columns, metrics all exist — but per-run *friction* is not derived anywhere | `execution/{failure,dossier}.py`, `integrity/{receipts,metrics}.py`, `work.py:839-851` |
| Post-execution audit → prompt/skill/trajectory refinement | **Partial.** Playbooks have a real evidence→refinement loop; skills, stage briefs, and system prompts have **none**; trajectory compaction feeds gold standards but nothing optimizes trajectories from struggle data | `service.py:6680-6760` (`_playbook_refinements`), `work.py:1814-1857`, `capabilities/{skills,playbooks}.py` |
| Guard/lint over the whole operational surface | **Partial.** Repo surface is heavily linted (`ref.guard`, scrub packs, vocab copies, actor classes, tests-first gate); the *instance* operational surface (department scripts, `@dept` skills, adopted automations, schedules) is only checked by `doctor`, and agent-minted duplicates are never swept | `integrity/lint.py`, `integrity/doctor.py:2626-2651`, `capabilities/{skills,plugins}.py` |
| Hierarchical, token-efficient context | **Partial.** MCP surface is role-scoped under a 16 KB bar with a regression test; `--json help` is now ~13 KB; but pooled capability units still dump full service lists inline and there is no 2-tier catalog | `mcp.py`, `capabilities/context.py:453-505` |

What is **verified healthy — do not re-audit**: heal+shadow wired into the doctor sweep before
incidents open (`service.py:7056-7064`); `code.root` is the only deterministic auto rule and every
other auto candidate must win a 5-observation shadow window (`integrity/heal.py:46-72`,
`service.py:7120-7138`); cordon blocks unattended self-modification of kernel core/integrity/tests
(`service.py:7143-7156`); the variation loop (Differentia → Assay → promote/revert) is wired into
the tick with a full CLI (`service.py:7742-7896`, `cli/knowledge.py`); playbook refinement is
evidence-driven and gated; `command_ledger` refusals carry `{reason, remediation,
suggested_command}` (`execution/command_ledger.py:36-61`); `audit attest`/`audit receipt` produce
hash-chained, timing-excluded receipts; `cap graduate` exists; `plugin` lifecycle
(add/remove/upgrade/check/decompose/consolidate) has a schema, CLI verbs, and 19 conformance tests.

---

## 2. Must fix

### F1 — Land the uncommitted wave before any new work **[process, blocks everything]**

**What:** 177 dirty paths including the `cli.py`→`cli/` split (`holon/cli.py` deleted,
`holon/cli/` package untracked) and all new modules.
**Case:** the next `holon tick` imports whatever is on disk. An uncommitted raise in
`service.py` takes dispatch, retros, incidents, backup, and the heal sweep down together — the
exact failure `AGENTS.md` warns about.
**Fix:** commit per module (the round-3 plan's own instruction), run
`python3 -m unittest discover -s tests -t .` and `lint --strict`, then start F2+.

### F2 — `lint --strict` is red: 0 errors, 163 warnings, exit 1 **[R3 W1-2/W1-4, re-verified]**

**Measured 2026-12-04:** `HOLON_HOME=$(mktemp -d) python3 -m holon --home "$(mktemp -d)" lint
--strict` → `0 errors, 163 warnings` (`operator 154, peer 9`), exit 1. Breakdown unchanged:
`scrub.home` ~63, `record.status` ~77, `record.topic` ~9. The warnings live in
`docs/archive/2026-11-16-job-outreach/*` (staged renames, not yet committed), `docs/design/*`
instance-dump records, and `research/` (424 tracked files).
**Case:** two tests `docs/BASELINE.md` calls unwaivable are red for exactly this reason —
`test_the_distribution_passes_its_own_rubric` and
`test_strict_excludes_only_the_overlays_scrub_findings`. A permanently-red gate teaches every
agent to ignore it.
**Fix:** finish the content wave, not the lint wave: move/scrub the instance dumps out of the
public kernel repo (the staged archive renames are the start), then the warnings drain and both
baseline tests go green. Do **not** re-add carve-outs — `strict_exempts` returning `False` on the
universal repo is the intended end state.

### F3 — Plugin hooks are declarations nothing loads **[R3 W3-1, re-verified, still true]**

**What:** `holon/capabilities/plugins.py` (495 lines) defines `holon.plugin.toml`, the five hook
kinds, and the full lifecycle — but `grep -rn "plugins" holon/execution/{service,drivers,
automations}.py holon/bylaws/units.py holon/capabilities/skills.py holon/integrity/doctor.py`
returns **zero** loader references. A plugin installed into `$HOLON_HOME` is validated, listed,
upgraded and removed — and its hooks never fire.
**Case:** the user's core ask — "capabilities that build upon themselves" — has a front door
(schema + lifecycle) and no hallway. An agent that packages a department script as a plugin gets
a green `plugin check` and a dead capability.
**Fix:** pick ONE subscriber seam and wire it: the cheapest is `automations.BACKENDS`-style
registration — each of the five loaders (`drivers.available`, `automations`, `bylaws.units`,
`skills.Library`, `lint.PACKS`) gains a `plugins.hooks(kind)` reader that merges declared hooks
with native ones, with `plugin check` asserting no hook name collides. One test: install a plugin
in a temp `$HOLON_HOME`, assert its hook appears in the loader's listing.

### F4 — Redundancy detection exists but nothing runs it **[new finding, extends R3]**

**What:** three duplicate readers exist — `skills.Library.duplicates()` (`skill audit`,
`cli/config.py:74`), `bylaws.units.audit()` (`cli/integrity.py:662`),
`automations.duplicate_groups()` (doctor `automation.*` check, `doctor.py:2626-2651`) — and
`plugins.consolidate` joins all three. But **none of them runs on a cadence**: they fire only when
a chair/agent types the command. `doctor` checks automation duplicates only; skill and unit
duplicates are invisible until someone looks.
**Case:** the user's stated failure mode — "agents operate randomly… creating a script for the
same task for which we might already have a script" — has detectors built and no sensor wired to
them. A department mints its third `deploy.sh` variant and nothing anywhere notices.
**Fix:** one doctor check (or a tick sweep feeding `variation.intake` shortfalls) that joins the
three readers and emits one finding per duplicate group with `plugin consolidate` as the
remediation command. Reuse `plugins.consolidate`'s join — do not write a fourth reader. Guard:
a temp-home test seeding two same-name skills in two `@dept` dirs and asserting the check fires.

### F5 — No friction/struggle telemetry: trajectory optimization is starved **[R3 W3-2, re-verified]**

**What:** `runs` carries `tokens_in/out`, `cost`, `tool_calls`, `duration_s`, `build`
(`work.py:839-851`) and `failure.py` classifies *how a run died* — but nothing derives *how hard
the run was*: retry hops, refused duplicate-script/scope hits, discovery command count, verify-fail
deltas, `worker_self_rating` vs verifier outcome. `grep -rn "struggle\|retry_count\|token_burn"
holon/` returns nothing. `variation.intake` has the shortfall object an experiment opens against
— and no producer of agent-friction shortfalls.
**Case:** the post-execution audit the user wants ("upgrading/refining/debugging
system-prompts, skills, automation-trajectory") cannot be built because the raw signal is never
recorded. The kernel knows a run failed; it does not know the agent thrashed for 40 tool calls to
find a script that already existed.
**Fix:** at `post_execute`/`run_terminated`, derive a small friction record per run (bounded:
retry count from events, tool_calls vs stage budget from `vocab` stage budgets, refused-command
count from `command_ledger`, verify outcome) and write it as a `variation.intake` shortfall when
it crosses a threshold. Cheapest correct shape: extend `failure.py`'s existing log-scan pass with
a `_friction` sibling — same determinism rule, no model call. Guard: a synthetic run row with N
refusals produces exactly one shortfall, idempotent on re-sweep.

### F6 — `service.py` is an 8,552-line monolith and still growing **[R3 W1-3, re-verified, worse]**

**Measured:** HEAD 8,083 → working tree **8,552** (+469 this wave). The cli split landed
(`holon/cli/` package, ~14.8k lines across domain modules); the kernel did not. Every new
mechanism this wave added — budget, command ledger, digest, evidence, sandbox, workspace,
heal/shadow/cordon calls, variation sweep, playbook loop — landed inside the same file, which is
exactly where "one owner per mechanism" goes to die.
**Case:** the peer agent's next rows (F3-F5) all touch `service.py`; three agents editing one
8.5k-line file is the merge-conflict and context-bloat generator the user is trying to prevent.
**Fix:** the round-3 plan's own split stands: extract `kernel_claim_submit.py`, `kernel_merge.py`,
`kernel_evolution.py` (variation+playbook+dream), `kernel_heal.py` behind a thin `Kernel` facade,
one module per commit, tests green between each. Do this **before** F3-F5 land, or the new code
gets extracted twice.

---

## 3. Should fix

### F7 — Skills and stage briefs have no evidence→revision loop **[new finding, the user's #4]**

**What:** `_playbook_refinements` (`service.py:6720-6760`) is a real closed loop — runs →
`playbook_evidence` (verify fails, judge/verifier disagreements, criterion means, learnings,
verifier notes) → refinement work → verified landing. But it covers **playbooks only**. The
stage briefs every agent actually reads — `holon/skills/holon-{employee,executor,planner,
researcher,verifier,steward}/` SKILL.md + `briefs/*.md` — and the kernel's own prompt surfaces
have no equivalent: `skills.py` offers `check/fork/new/promote/export/duplicates` and nothing that
reads run telemetry.
**Case:** a brief that teaches agents to write `REPORT.md` files (the exact behavior `_check_writes`
now refuses, `service.py` ~2213-2260) keeps teaching it forever; only a human editing the brief
stops it. The playbook loop proves the pattern works — it just doesn't cover the prompts.
**Fix:** a `brief_evidence(work_id/dept, brief_name)` sibling of `playbook_evidence` — same queries,
keyed on the skill/brief that produced the run — feeding the same `_refinement` path with a
distinct task_class, OR (smaller) a `holon skill evidence <name>` read command + a doctor/metric
that surfaces briefs whose runs keep failing verification. Start with the read command: it costs
one module and makes the gap visible before automating edits to prompts.

### F8 — Context bundle still dumps pooled units inline; no 2-tier catalog **[R3 W2-2, re-verified]**

**What:** `context.py:474-505` renders every pooled capability unit's full service list
(route + command + args/output shape + note) into every plan/execute/research/shape/verify
brief. Role-scoped MCP pairs pass the 16 KB bar (verified: `test_mcp` green), but the *brief* —
the thing that actually costs tokens per run — has no catalog tier.
**Case:** a department pooling 10 units × 6 services puts ~60 route descriptions in every brief,
whether the task needs 2 of them or none. This is the context-bloat the user named.
**Fix:** two tiers in `compile_context`: tier 1 = unit slug + charter + service names only
(~1 line each); tier 2 = full route detail fetched via `holon capability show <unit>` (already
exists as a command) or inlined only for units whose services match the task's declared needs.
Static ordering for prompt-cache prefix stability (dept → task). Guard: a brief-size assertion in
the existing context tests.

### F9 — Policy refusals still lack structured remediation **[R3 W2-3, half-landed]**

**What:** `command_ledger` refusals carry `{reason, remediation, suggested_command}`
(`command_ledger.py:36-61`) and lint findings carry remediation+command (149/163). But
`policy.py` refusals — the scope/authority/path refusals an agent hits mid-run — grep clean of
`remediation`. An agent refused by policy gets a bare error and must guess the fix.
**Fix:** give `policy.py`'s refusal sites the same `{reason, remediation, suggested_command}`
shape, reusing `command_ledger`'s `_REFUSALS` pattern. One test per refusal class asserting the
fields are non-empty.

### F10 — `cap graduate` is still scan-only **[R3 W4-1, re-verified]**

**What:** `cli/integrity.py:532-596` — one regex over `$HOLON_HOME/skills/@*` and
`bylaws/units/*.toml`, scoring `reuse*2 + files - PII*10`. It does not scan
`$HOLON_HOME/departments/*/scripts`, the automations registry, usage telemetry, or
parametrize host paths; `--emit` writes a JSON proposal nothing consumes.
**Case:** the upward graduation path — instance-proven capability → universal kernel — is a
report, not a pipeline. The user's "builds upon itself" stops at the proposal.
**Fix:** the round-3 spec stands: extend the scan to `departments/*/scripts` + automations,
score by execution telemetry (runs count from `work.db`), auto-parametrize `$HOLON_HOME`/`{workdir}`
paths, run `pack_scrub`, and queue the result into `merge-audit list` instead of a loose JSON file.

### F11 — No OscillationGuard; no failing→passing guard synthesis **[R3 W3-2, re-verified absent]**

**What:** `grep -rn "OscillationGuard\|oscillation" holon/ tests/` → nothing. `heal` rules have
shadow admission for promotion, but nothing prevents an auto/agent repair from oscillating
(A→B→A across sweeps), and nothing synthesizes a regression guard when a recurring incident
closes.
**Case:** two heal rules that disagree (one rewrites path X→Y, another Y→X on a stale read) ping-
pong every `doctor_every_min` forever, each "healed" and immediately re-broken — and the ledger
records two incidents, not one loop.
**Fix:** `(rule, target_hash, predicted_delta)` history in `settings`; a rule whose last act was
reverted by a later finding goes to `chair` instead of re-firing. Guard synthesis can wait for
the next round — the oscillation guard is the cheap half.

### F12 — `docs/REGRESSION.md` is 1 MB / ~863 rows in one file **[new finding]**

**What:** the ledger AGENTS.md warns about ("310 KB cut the oldest rows without a word") is now
**1,012,532 bytes**. `holon ad find` and `ref.guard` still work, but every reader that opens it
pays a megabyte, and the file grows monotonically — the same truncation failure is one tool
upgrade away.
**Fix:** rotation policy, not deletion: rows older than N months move to
`docs/archive/` as a dated regression ledger with the guard-test names intact (lint's
`ref.guard` must then
read the archive set, or rows keep their guards checkable by keeping the test-name column —
verify `lint.py`'s ledger parser before choosing). Cheapest correct first step: split by year,
keep `ref.guard` scanning both files.

### F13 — The suite is red at HEAD **[register H16, still open]**

**Measured 2026-11-25 (pristine `git archive HEAD`):** 3,361 tests, 26 failures, 35 errors; 56
names fail in both runs. A red baseline means "the suite is green" can never be the gate.
Round-3 noted `tests.test_integrity` alone has 9 pre-existing failures (338s run).
**Fix:** the register row's own prescription: triage the 56 into real-defect vs environmental
(`/var/tmp` read-only, no PyYAML, read-only key dir, `lifecycle.declare` fixture defect), fix or
document-skip each. This is the gate everything else stands on — sequence it early, in parallel
with F2 since both are "make the checks honest" work.

---

## 4. Nice to have

- **F14 — Unfiltered `execute` MCP surface is 48 tools / 24.6 KB.** Role-scoped pairs pass the bar;
  tightening the unfiltered default (or making `stage=`+`role=` mandatory for execute) is cheap.
  Verify current numbers first — the plan's 97/40 KB figure is stale.
- **F15 — `research/` (424 files) and remaining `docs/design/` (~121 after the staged renames)
  are instance dumps in a public kernel repo.** Same wave as F2 but worth its own row: decide
  whether audit corpora belong in the distribution at all, or in `$HOLON_HOME`/a private remote.
- **F16 — `PERSONAL.md`, `genome.toml`, `genome/` remain tracked.** `PERSONAL.md` is an
  intentional deprecated tombstone (AGENTS.md says so) — verify `genome.toml`/`genome/` are
  equally intentional (they look like the project-genome companion's config leaking into the
  kernel repo) before touching.
- **F17 — `docs/BYLAWS.md` is 85 KB**, the largest doc in the cold-start reading set (~200 KB
  across 7 docs per the round-3 measurement). A §6 config table split or per-department includes
  would cut the orientation cost; check `PAGE-INDEX.md` first — it may already route around it.

---

## 5. Explicit non-goals (already owned elsewhere — do not duplicate)

- **H2/H3/H6/M5/H19/H20/H22/H27** — register rows blocked on the Chair or on the runtime repo
  (Law 10: never evidence about stack B from stack A).
- **Notion mirror ledger repair / window_days / last_tick liveness** — the 2026-11-27 plan's
  findings 2, 6, 7; instance-side, operator-visible.
- **Life-OS duplicate databases, Axes canon, Stage Cells** — operator decisions, not repo work.
- **`promote_worktree` grade/claims/merge-audit cleanup (W0-1)** — round-3 marked PARTIAL with
  three named bugs at `service.py:2281/2288/2441`; line numbers drifted but the row stands. Verify
  against current `workspace.py` before re-filing.
- **`gc.py`/`backup.py` raw `sqlite3.connect` → `db.connect()`** — round-3 W0-2; both files show
  as modified in this wave, likely landed. Verify, don't redo.
- **15 dead scripts / `rehearsal/` / `docs/lifeos/`** — already deleted in the working tree
  (`D` entries in `git status`).

---

## 6. Suggested execution order for the peer agent

1. **F1** — commit the wave (per module), green suite + lint baseline recorded.
2. **F13 ∥ F2** — triage the red suite and drain the 163 warnings; these two make every later
   gate meaningful. F2's content wave overlaps the staged `docs/design → docs/archive` renames —
   land those first.
3. **F6** — split `service.py` *before* new mechanisms land in it.
4. **F4 + F5** — the sensor layer: friction telemetry + scheduled redundancy sweep. These two
   unlock everything the user actually asked for (trajectory optimization, self-building
   capabilities) because they produce the data the refinement loops consume.
5. **F3** — wire plugin hook subscribers on the seam F4/F5 just proved.
6. **F7 + F8** — brief evidence read + context 2-tier catalog (token efficiency).
7. **F9/F10/F11/F12** — remediation parity, graduation pipeline, oscillation guard, ledger
   rotation.

**Guardrails (unchanged, non-negotiable):** tests first for anything under `holon/`, `adapters/`,
`tools/` (law 9, CI-enforced); every defect fix carries a guard test + `docs/REGRESSION.md` row in
the same commit; a config key needs a BYLAWS §6 row or lint fails; no harness named under
`holon/`; one writer per database; enumerations from `vocab.py`, result shapes from
`contract.py`; instance specifics never enter the repo; commit before walking away — the
heartbeat runs the working tree.

**Verification battery for each row:** the row names its own guard test; the wave gate is
`python3 -m unittest discover -s tests -t .` + `HOLON_HOME=$(mktemp -d) python3 -m holon --home
"$(mktemp -d)" lint --strict` trending to `0 errors, 0 warnings, exit 0`.
