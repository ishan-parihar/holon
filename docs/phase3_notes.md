# Phase 3 Notes — SMART Objective ↔ Genome Graph, 5-Check Gap Validator & QA Auditor

This document records the Phase 3 blueprints, ADR frontmatter normalization findings, 5-check
deterministic gap validator, alignment scoring formula, CLI contract, sample tree/QA output, and
Phase 4 handoff on branch `arch/phase3-objective-graph` (from `arch/phase2-topology` / `7c1b479`).

## Blueprint Schemas & Declarative Rules

Canonical blueprints live under `holon/graph/blueprints/` and validate with zero `kind_problems`
against vendored `project-genome` `2026.12.19-1` (`holon/vendor/genome.py`):

- **`venture-architecture.toml`** (installed into `genome/kinds/010-venture-architecture.toml` by
  `holon workspace new-venture` and `holon workspace new-service`):
  - `objective` (`OB-{n:03}`): `human_only = ["approved", "retired"]`, `evidence_on = ["achieved"]`,
    declarative rules `E520` (`specific`), `E521` (`measurable`), `E522` (`inverse_failure`),
    `E523` (`time_bound` or `horizon`) enforced in `approved`/`active`; opt-in `aligns_to`
    (`external_ns = ["holding"]`).
  - `process` (`P-{n:03}`): `lane` (`script|agent|hybrid`), `entry`, `owner_role`,
    `external_action_clause` (`internal` or `EA-*`), `shared_util`; opt-in `consumes_feed`
    (`external_ns = ["*"]`).
  - `adr` (`AD-{n:03}`): normalized fields `decision`, `rationale`, `binding`, `waiver`,
    `waiver_expires` (while `id`, `kind`, `state`, `title` are `genome` reserved frontmatter fields).
  - `guard` (`G-{n:03}`): `check_kind` (`test|script|probe|lint|invariant`), `target`,
    `failure_cluster`.
  - `probe` (`KPI-{n:03}`): `query_or_cmd`, `target_value`, `window`.
  - `risk` (`RK-{n:03}`): `severity` (`low|medium|high|critical`), `mitigation_status`.
- **`holding-architecture.toml`** (installed into `holding/genome/kinds/010-holding-architecture.toml`
  by `holon workspace init`):
  - Aligns with `genome/blueprints/goal-pipeline.toml` without modifying `goal-pipeline/`.
  - Carries `telos`, `axis`, `drive`, `eros`, `vector`, `initiative` (`human_only = ["committed",
    "retired"]`, declarative rule `E512`), plus holding-level `adr` and `guard`.

## ADR Frontmatter Normalization (`AD-006` / `AD-008`)

`holon/graph/adr_normalize.py` (`holon graph check-adr`) detects legacy TitleCase frontmatter keys
without modifying existing decision records (so tests asserting legacy casing remain intact):

- `docs/decisions/AD-006-*.md` and `docs/decisions/AD-008-*.md` carry legacy `ID:`, `Title:`,
  `Status:`, `Date:`, `Description:`, `Binding:`, `Falsifier:` (and `Waiver:` on `AD-008`) instead
  of canonical lowercase keys (`id:`, `title:`, `status:`, `waiver_expires:`).
- Running `holon graph check-adr --path docs/decisions` is strictly read-only; `--fix` requires the
  `chair` actor and refuses `--mode ro`.

## 5-Check Validator & Alignment Scoring Formula

`holon/graph/validator.py` runs deterministically at `$0` (zero LLM calls, zero writes):

| Code | What it checks | Default owner altitude |
|---|---|---|
| `GAP_COVERAGE` | Leaf active objective with 0 active enacting processes, missing `entry` file, blank/invalid `external_action_clause`, dangling `aligns_to`/`consumes_feed` | `hod` (`ceo` for `aligns_to`) |
| `GAP_AMBIGUITY` | Missing `specific`/`measurable`/`inverse_failure`/`time_bound`+`horizon`/`first_principles`, vague wording without numeric target, missing `KPI-*`/`RK-*` on `unit` objectives, unaligned objectives, `decomposes_from` cycles | `hod` / `board` / `ceo` |
| `GAP_ORPHAN` | Active process with 0 path to active objective/initiative, unregistered top-level `scripts/*.py` (unless `# shared_util: true` or `# deprecated: true`), unregistered `schedules/*` or `processes/*.toml` | `hod` |
| `GAP_GUARD` | Active `adr` with 0 active guards and no valid non-expired waiver, broken `guard` target (`path::symbol` checked via AST/regex), unmitigated `high`/`critical` open `risk` | `hod` (`emp` for broken guard target) |
| `GAP_CRYSTALLIZE` | `lane=agent` process meeting `ProcessTelemetry` thresholds (`runs>=10`, `pass_rate>=0.90`, `avg_tokens_in>=5000`, optional `output_variance`) | `emp` |

Sub-scores start at `100` and deduct `20` per `error`, `8` per `warning`, `2` per `info` (clamped
`0..100`; unindexed repos apply `-8` to `freshness`, expired waivers apply `-15` to `freshness`):

`total = 0.30 * coverage + 0.25 * smart_clarity + 0.20 * guard_coverage + 0.15 * zero_orphan + 0.10 * freshness`

## CLI Commands (Strictly Read-Only Validation)

- `holon graph validate` (supports `--venture`, `--all`, `--format text|json|md`, `--strict`)
- `holon graph tree` (supports `--venture`, `--all`)
- `holon graph qa` (supports `--venture`, `--all`, `--format md|json`)
- `holon graph scaffold-objective` (actor `hod`; always creates `state: draft`, supports `--dry-run`)
- `holon graph check-adr` (read-only by default; `--fix` requires `chair`)

`holon/cli/_dispatch.py` runs `validate`, `tree`, `qa`, and read-only `check-adr` without opening
or creating instance SQLite databases, guaranteeing zero filesystem mutation on target workspaces.

## Verbatim Sample Output (Test Fixture)

### `holon graph tree`

```text
holding:IN-001 [active] (ok) Reach 10k INR monthly cashflow
  ├─ service:opportunity-recon:OB-001 [active] (ok) Publish >= 25 verified job leads daily
  │  ├─ (enacts) service:opportunity-recon:P-001 [active] Daily job feed collector
  │  ├─ (measures) service:opportunity-recon:KPI-001 [active] Daily feed row count
  │  └─ (threatens) service:opportunity-recon:RK-001 [open] Feed goes stale
  ├─ venture:career-pipeline:OB-001 [active] (ok) Book 4 qualified technical interviews per month
  │  ├─ (enacts) venture:career-pipeline:P-001 [active] Weekly tailored application batch
  │  ├─ (guarded_by) venture:career-pipeline:G-001 [active] Schema guard test
  │  ├─ (constrained_by) venture:career-pipeline:AD-001 [active] Application payload matches schema
  │  ├─ (measures) venture:career-pipeline:KPI-001 [active] Monthly interviews
  │  └─ (threatens) venture:career-pipeline:RK-001 [open] Low reply rate or spam flag
  └─ venture:freelance-agency:OB-001 [active] (ok) Send 5 scoped proposals per week
     ├─ (enacts) venture:freelance-agency:P-001 [active] Proposal drafting agent
     ├─ (measures) venture:freelance-agency:KPI-001 [active] Weekly proposals
     └─ (threatens) venture:freelance-agency:RK-001 [open] Unpriced scope creep
```

### `holon graph qa`

```markdown
# Holon Objective Graph — QA Audit Brief

**Overall Alignment Score:** **99.2 / 100** (errors: 0, warnings: 0, info: 0)

## Executive Alignment Scorecard

| Scope | Total | Coverage | SMART | Guards | Zero-Orphan | Freshness |
|---|---:|---:|---:|---:|---:|---:|
| `holding` | 99.2 | 100.0 | 100.0 | 100.0 | 100.0 | 92.0 |
| `service:opportunity-recon` | 99.2 | 100.0 | 100.0 | 100.0 | 100.0 | 92.0 |
| `venture:career-pipeline` | 99.2 | 100.0 | 100.0 | 100.0 | 100.0 | 92.0 |
| `venture:freelance-agency` | 99.2 | 100.0 | 100.0 | 100.0 | 100.0 | 92.0 |

## Missing Tooling & Automation Checklist

- None detected.

## Ambiguous Objective & Pre-Mortem Checklist

- None detected.

## Process-Level Report

| Process | Objectives | Lane | Owner | EA Clause | Guards | Telemetry | Status |
|---|---|---|---|---|---|---|---|
| `service:opportunity-recon:P-001` | service:opportunity-recon:OB-001 | `script` | `executor` | `internal` | - | - | `active` |
| `venture:career-pipeline:P-001` | venture:career-pipeline:OB-001 | `script` | `executor` | `internal` | venture:career-pipeline:G-001 | - | `active` |
| `venture:freelance-agency:P-001` | venture:freelance-agency:OB-001 | `agent` | `planner` | `internal` | - | - | `active` |

## Guided First-Principles & Inverse-Thinking Prompts

- [Steady-State QA] Zero structural gaps detected. Challenge one active objective's `inverse_failure` premise to verify it is still falsifiable.
```

## Phase 4 Handoff

- Every active `process` (`P-xxx`) declares `external_action_clause` (`internal` or `EA-*`),
  validated today by `GAP_COVERAGE` (`missing_external_action_clause`).
- Phase 4 binds each non-`internal` `EA-*` clause directly to the signed, fail-closed
  `external_actions.contract.toml` stub scaffolded in every venture and service repo.
- `holon/graph/context_inject.py` (`render_objective_compass`) is ready for Phase 6 brief
  injection.
