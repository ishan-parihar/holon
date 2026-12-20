# Changelog

## v2.0.0 — 2026-12-21

The Holon v2 re-architecture: kernel hardening, genome v3 estate rollout, and a new
web console — merged from `rearch/s8-v2-release` (Sprints 0–8). Pre-retirement
rollback point: tag `pre-v2-legacy-web` at `fad5c18`.

### Web console (new)

- `adapters/web/server.py` + `api/` serve a Svelte SPA (`adapters/web/ui/`) behind
  the existing Chair auth gate: `/api/v1/{deck,topology,evolution,runs,alerts,
  health,contracts,objectives,brief}`, SSE live updates (`/api/v1/events`), and
  Chair-gated mutations via `POST /api/v1/act`.
- Legacy `holon_web.py` console retired; `tools/web_console.py` remains a compat
  shim. Backend split into `_shared.py`, `proj_topology.py`, `proj_runs.py`,
  `http_auth.py` — every file ≤ ~400 LOC.

### Truthfulness

- One canonical run-stats helper (`holon/execution/process_report.py`) now backs
  `brief`, `dept report`, `process report`, `/api/v1/deck` and
  `/api/v1/topology` — `total_runs`, `success_rate`, `deterministic_ratio` and
  `mode_drift_count` agree exactly across all surfaces
  (`tests/test_metric_parity.py`).

### Estate (genome v3)

- All 9 scopes (`holding`, 6 ventures, `opportunity-recon`, `lifeos`) on
  `schema_version = 3` with `objective`/`dept` modules, `genome/kinds/` aligned,
  draft `OB-*`/`PR-*` seeds and declarative `guards/checks.toml`. All records
  remain `draft`/`proposed` — promotion is a Chair action.
- Opt-in guardrail pre-commit hooks installed on all repos.

### Janitor & performance

- New opt-in `safe_auto_quarantine` tier (default **off**): moves only
  unambiguous, zero-reference, untracked, non-protected ephemera into reversible
  `var/quarantine/janitor/<batch>/` with SHA-256 manifest and
  `rollback_janitor_batch`. Secrets and referenced/protected files stay
  alert-only.
- `dept_lint` genome-lint results cached by `(repo_root, max_mtime_ns)`; web API
  projections use TTL + single-flight + stale-while-revalidate — cold
  `topology`/`evolution` scans drop from ~20 s to warm-path milliseconds.

### Assurance

- `tests/test_v2_redteam_soak.py`: 16-test suite covering SSE client caps,
  disconnect cleanup, `Last-Event-ID` resync, act-endpoint abuse (bad JSON,
  oversized body, argv injection, traversal, missing confirm, spoofed Host),
  cross-tenant isolation, metric parity, and janitor safe-tier invariants.
- Full gate: 27-suite pytest run, `npm run check` 0/0, `npm run build` clean,
  `lint --strict` 0/0, Law 1/Law 2 and DAG checks clean.
