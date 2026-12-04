# Remaining gaps — execution handoff (2026-12-05)

**For:** the peer agent executing the next refinement round.
**Reads with:** `docs/plans/2026-12-04-aos-full-audit.md` (the findings this continues),
`docs/plans/2026-12-05-self-healing-starvation-and-remaining-gaps.md` (the starvation plan,
now mostly executed — its status block is the source of truth for what landed).

This document carries only what is **still open**, each item self-contained enough to
execute without re-deriving the audit. Every claim below was re-verified against the tree
at commit `a256a09`.

## State of the tree you inherit

- `holon lint --strict` → **0 errors / 0 warnings**.
- The kernel split is done through four cuts: `service.py` is ~3,601 lines over
  `kernel_lib.py` (module level), `kernel_housekeeping.py`, `kernel_dispatch.py`, and
  `kernel_checks.py` (the `ChecksMixin`). `Kernel(HousekeepingMixin, DispatchMixin,
  ChecksMixin)`; `tests/test_kernel_split.py` guards the re-export seam.
- Executed this wave: S1 smoke-gate exemption for repair/retro, S3 dead-subject smoke
  checks, S4 probe-lane smoke exemption, S5 all five failed user units repaired,
  S6 source-grep fallout, S7 checks-cluster extraction, F12 ledger rotation,
  F4 heartbeat redundancy sweep, F9 refusal remediation, F11 oscillation guard,
  F5 agent-friction intake source.
- Suite status: the previously-red source-grep tests were fixed; run
  `python3 -m unittest discover -s tests -t .` before starting — it is the gate.

---

## OPEN-1 — S2: second steward seat / Ops Lead concurrency (bylaws decision)

**What:** `repair` stages route to the `steward` role (`holon/core/vocab.py` ROLE_STAGES).
Ops has exactly one steward (Ops Lead, `max_concurrency=1`), so all repair work
serializes through one seat. This was one of three compounding starvation blockers in
the 2026-12-05 diagnosis (14,351 refusals vs 141 dispatches in 24 h).

**Why it is open:** it is a staffing/bylaws decision, not a kernel defect. Options the
Chair must pick between:

- hire/reassign a second steward in ops (instance staffing — `holon hr` flow), or
- raise Ops Lead's `max_concurrency` (bylaws/slots config), or
- widen which roles reach `repair` (a vocab/b bylaws change with authority implications).

**Executor note:** do NOT change `vocab.ROLE_STAGES` unilaterally — role→stage mapping
is law-level. Prepare the options with measured queue depth
(`SELECT count(*) FROM tasks WHERE stage='repair' AND status IN ('ready','claimed')`)
and present to the Chair.

---

## OPEN-2 — F3: plugin hooks are declarations nothing loads

**Finding (re-verified, still true at `a256a09`):** the plugin lifecycle ships —
`holon.plugin.toml`, `holon plugin add/remove/upgrade/check/decompose/consolidate`,
19 tests in `tests/test_plugins.py` — but **zero loaders subscribe to hooks**. A
verified, installed plugin's hooks never fire.

**What exists:**
- `holon/capabilities/plugins.py` — manifest parse, install/remove/upgrade, `decompose`
  (LOC ceiling), `consolidate` (the three-reader redundancy join, now also consumed by
  doctor's `_redundancy_sweep` in `holon/integrity/doctor.py`).
- Hook declarations live in the manifest; the audit named **five loaders** as the
  intended subscribers (identify them by grepping `hook` under `holon/` — the plugin
  docstrings and `docs/design/` records name the seam).

**Fix shape:** pick the hook points the manifest declares, wire each to its loader with
the plugin's payload validated through the existing conformance path, and add one test
per hook proving a real installed plugin's hook fires (the file's own law: "an interface
package is done only when one test crosses the seam with the other side's real artifact").

**Pitfall:** `plugins.consolidate` treats unreadable sources as `unmeasured`, never
absent — keep that contract when wiring loaders (a loader that cannot read a plugin
reports, it does not silently skip).

---

## OPEN-3 — F7: skills and stage briefs have no evidence→revision loop

**Finding:** `_playbook_refinements` (`kernel_housekeeping.py:~122`) is a real closed
loop — runs → `playbook_evidence` → refinement work → verified landing — but covers
**playbooks only**. The stage briefs every agent reads (`holon/skills/holon-*/SKILL.md`,
`briefs/*.md`) have no equivalent, so a brief teaching a refused behavior keeps teaching
it forever.

**Verified blocker (new, this session):** the audit's cheap first step — a
`holon skill evidence <name>` read command — **has no join today**. `tasks`/`runs` carry
`playbook`/`playbook_version` columns but **no skill-usage column**; briefs embed skills
at compile time and nothing records which skill a run loaded. Grep confirmed:
`SELECT sql FROM sqlite_master WHERE name='tasks'` shows only `playbook`, `playbook_version`.

**Fix shape (revised order):**
1. Instrument first: record resolved skill names at brief compile (`briefs.py` /
   `context.py` seam) onto the run or task — a new column = new migration file (law 6).
2. Then `skill_evidence(name, dept)` as a sibling of `playbook_evidence` (same queries,
   keyed on the recorded skill set), feeding either a `holon skill evidence` read command
   or a distinct task_class in the refinement path.

**Do not** build the read command before the instrumentation — it would report zero
runs forever and read as "no evidence" rather than "no sensor".

---

## OPEN-4 — F8: context bundle dumps pooled units inline; no 2-tier catalog

**Finding:** `holon/capabilities/context.py:~474-505` renders every pooled capability
unit's full service list (route + command + args/output shape + note) into every
plan/execute/research/shape/verify brief. A department pooling 10 units × 6 services puts
~60 route descriptions in every brief whether the task needs 2 or none — the context-bloat
cost the user named.

**Fix shape (from the audit, still correct):**
- Tier 1 in `compile_context`: unit slug + charter + service **names** only (~1 line each).
- Tier 2: full route detail via the existing `holon capability show <unit>` command, or
  inlined only for units whose services match the task's declared needs.
- Static ordering for prompt-cache prefix stability (dept → task).

**Guard:** a brief-size assertion in the existing context tests — the 16 KB MCP bar
already has `test_mcp` precedent; the brief needs its own ceiling.

**Pitfall:** briefs are the highest-fan-out surface in the kernel — every stage kind
reads them. Change `compile_context` once, and let the per-stage renderers inherit; do
not patch call sites.

---

## OPEN-5 — F10: `cap graduate` is still scan-only

**Finding:** `holon/cli/integrity.py:~532-596` — one regex over `$HOLON_HOME/skills/@*`
and `bylaws/units/*.toml`, scoring `reuse*2 + files - PII*10`. It does not scan
`$HOLON_HOME/departments/*/scripts`, the automations registry, usage telemetry, or
parametrize host paths; `--emit` writes a JSON proposal nothing consumes. The upward
graduation path (instance-proven capability → universal kernel) is a report, not a
pipeline.

**Fix shape (round-3 spec, still stands):**
- Extend the scan to `departments/*/scripts` + the automations registry.
- Score by execution telemetry (runs count from `work.db` — the `runs` table is the
  source, not filesystem mtimes).
- Auto-parametrize `$HOLON_HOME`/`{workdir}` paths before scoring.
- Run `pack_scrub` on candidates.
- Queue the result into `merge-audit list` (the existing intake) instead of a loose
  JSON file — one owner per question: the audit queue, not a second proposal surface.

---

## Verification ladder (unchanged, still the gate)

1. `python3 -m unittest discover -s tests -t .` green.
2. `python3 -m holon --home "$(mktemp -d)" lint --strict` → 0 errors / 0 warnings.
   **Every new config key must be documented in `docs/BYLAWS.md` §6 or `bind.config` fails.**
3. Live: `systemctl --user list-units --failed` stays at zero holon-owned units;
   `holon doctor` clean; dispatch refusal rate keeps trending down.

## Laws that bit this session — read before editing

- **Source-grep guards follow moved code.** Tests that `inspect.getsource` or read
  `service.py` for a method now living in `kernel_*.py` fail with
  `OSError: lineno is out of bounds` or find nothing — repoint to the mixin module or
  walk the MRO (`test_unlimited` is the worked example).
- **Import-time constant copies diverge.** `service.SCRIPT_WRITE_SCAN_MAX` vs
  `kernel_lib.SCRIPT_WRITE_SCAN_MAX` — patch both bindings in tests.
- **`getsource(Kernel)` no longer contains mixin methods.** Guards counting call sites
  must walk `Kernel.__mro__`.
- **The doctor source scan enforces real command names.** Any `` `holon <words>` `` in
  `doctor.py` source (including docstrings) must name a registered command path —
  `test_every_holon_command_named_in_a_doctor_message_exists`.
- **Ledger rotation broke fixture-dependent tests.** `docs/REGRESSION.md` now holds only
  the newest ~120 rows; older rows live in `docs/archive/REGRESSION-archive.md`. Tests
  that mutate "a ledger row" must inject a synthetic row into the copied tree, not rely
  on a specific historical row surviving rotation.
- **Instance specifics stay out of the repo** — hosts, paths, chat ids, keys live in
  `$HOLON_HOME`, never in code, skills, or docs (lint enforces).
