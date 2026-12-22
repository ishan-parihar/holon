# Changelog

## v2.1.4 — 2026-12-22

- **`holon init` on a scratch `HOLON_HOME` leaked its Chair key into the
  live `~/.config/holon/keys/`**: `Auth.chair_key_path` and
  `backup._secrets_home` hardcoded the shared config dir for EVERY home, so
  each throwaway instance minted a credential-shaped stray beside the real
  key (185 files measured). `Home.secrets_home` is now the single resolver —
  `HOLON_SECRETS_DIR` wins, the primary `~/holon` keeps `~/.config/holon`,
  every other home keeps `<home>/.secrets` — and `chair_key_path`,
  `backup._secrets_home`, `backup_r2._stage_secret_pieces`, `_extract_secrets`
  and `keys list` all resolve through it.
- **Needs-less works with no plan output crashed `AttributeError`**: the
  sibling of the v2.1.3 `IndexError` — `approved_plan` returns
  `output=None` when the plan stage has no `outputs` row, and the execute
  brief plus the script/execute claim gates read `output.get("body")` on
  `None`. Measured live as `dispatch.crashed` on a holding wake
  (`dsp_01MAEZ71GP8C71ZEFR690B1QWF`) and again on the first scoped
  `oss-growth` wake (`dsp_01MAF4BXXTPRD13F17V3CZZDCR`, Nyx). Both sites now
  tolerate a missing output row.
- **`schedule.skipping` false positive on wake schedules**: the doctor rule
  anchored its skip count on a succeeded RUN, which only recurring
  schedules have — every wake kept `_since=None` and counted lifetime
  `skipped:` events, so Uma's wake reported "skipped 3 windows" while it
  had dispatched and succeeded more than a dozen runs since. Wake
  schedules now anchor on their last dispatch that claimed a run
  (`dispatches.spawned_at WHERE run_id IS NOT NULL`), matching the
  recovery evidence the rule's own comment names.

## v2.1.3 — 2026-12-22

Two wake-dispatch defects found by the first self-running waves on
`holding` + `venture:oss-growth`.

- **Needs-less works crashed every stage-link resolution**: works imported
  before `task_needs` existed carry stages with no needs rows (and no
  outputs rows) at all — 61 approve stages on holding, hundreds across the
  venture shards. Vik's wake claimed verify `tsk_01M9X8PP29514Z364A4REM3JK5`,
  then `approved_plan` indexed `needs(approve)[0]` on an empty list:
  `IndexError` after the run row was already open (`dispatch.crashed` ×1,
  orphaned `running` run, no run dir). `Work.linked_stage` now resolves the
  judged stage through `task_needs` first and falls back to stage order;
  all seven indexing sites (claim, approve review, verify submit,
  post_execute, regrade, self-decision) go through it, and
  `_render_output` reports "no output was recorded" instead of crashing.
- **Venture wake children ran against holding**: `KernelPool.tick_all`
  ticks every shard kernel, but `_spawn` forked a bare `holon dispatch`
  with no `HOLON_SCOPE` — the child resolved `holding.db` while its
  dispatch row lived on the venture shard. Synced employees exist on both
  sides, so the child claimed HOLDING work under a venture schedule's
  dispatch-id; all three `oss-growth` rows were reaped `crashed` and the
  venture got nothing. `_spawn` now stamps `HOLON_SCOPE=<shard_id>` for
  `kind:slug` shard kernels; holding/legacy stay unscoped.

## v2.1.2 — 2026-12-22

Kernel fixes for self-running schedules found by the `career-pipeline` shard
going dark and the first `oss-growth` body-lane verify.

- **`schedule.dead` false positives**: the command-resolution gate dropped
  every quoted segment wholesale, so `cd "$HOLON_HOME/departments/..." &&
  python3 scripts/x.py` resolved the script against the wrong cwd and three
  live recurring schedules were marked dead. `_command_positions` now parses
  quoted segments with `shlex`, expands `$HOLON_HOME`/`${HOLON_HOME}` against
  the live home root (threaded through `command_resolves`,
  `unresolved_command_token`, `script_file_digests`, `admit_command` and
  `gate_command`), and a genuinely missing script still fails closed. See
  `tests/test_schedule_command_resolve.py`.
- **Read-only verify baseline**: `compile_policy` now unions
  `READ_ONLY_COMMANDS` (`find`, `sort`, `xargs`, `sha256sum`, `test`, `diff`,
  `grep`, `wc`, …) into `act`-posture command sets, so an execute run whose
  approved plan verifies with read-only inspection tools is not refused when
  the shard scope only grants `gh`+`git`. Mutating and network tools stay out.
- **`[breaker] class_checks` stays unset by design**: the Chair's autonomy
  grant is documented in BYLAWS §6 — the kernel ships no default check set,
  and the `unbound_probe_max` sweep remains the built-in recovery. Separately,
  the live `memory:project-memory` smoke manifest was repointed from the
  legacy `capabilities/memory/memory.db` to the canonical
  `var/db/memory/memory.db` shard.

## v2.1.1 — 2026-12-22

Live agentic-loop unblockers found by the first real `execute → verify → retro`
runs on `venture:oss-growth`.

- **Run telemetry**: drivers that print one cumulative figure (`codex exec`'s
  `tokens used\n228,704`) now record it honestly — `runs.tokens_total`
  (migration `0051`), `usage_from_lines`/`usage_of` support a `tokens_total`
  group, and `tokens_in`/`tokens_out` stay NULL rather than faked. `hermes`
  runs `--format stream-json` and reads the terminal result event's
  input/output/total. `{…}` placeholders now expand inside `read_only`/
  `act_args`, so per-run values like `{brief_dir}` reach the sandbox flags.
- **Codex sandbox**: `act_args` gains
  `-c sandbox_workspace_write.network_access=true --add-dir {brief_dir}` —
  workspace-write's default-deny network was killing the AF_UNIX broker
  (`Operation not permitted` on `holon heartbeat`) and the run dir was
  read-only to the body (`result.json` → `Read-only file system`). Verified by
  a live probe: broker socket connect OK, `--add-dir` write OK.
- **Verify telemetry**: the verify-stage brief now carries a kernel-attested
  `## Execution telemetry` block for the target execute run (run_id, driver,
  status, exit_code, duration, driver_log_bytes, tail digest, tokens,
  declared_writes_changed, lint gate, concurrent housekeeping writes) — the
  isolated verifier no longer needs to read operator-owned driver.log.
  `holon-verifier` SKILL.md points at it.
- **Verify-fail routing**: a verify failure after the execute run already
  wrote declared paths goes straight to `replan`
  (`verify_failed_post_write_replan`) instead of minting a guaranteed-stale
  execute; pre-write failures keep the execute retry path.
- **Backup truthfulness**: `var/harnesses/<h>/` agent-owned caches the backup
  user cannot open BY DESIGN are recorded as `foreign_unreadable` in the
  manifest, not `denied` — the 27 live denied paths under
  `var/harnesses/hermes/skills/` no longer flip every backup to
  `complete: false`. The same unreadable dir anywhere else still denies.
  Separately, the hermes driver's `umask 0077` prefix means every respawned
  `gateway.sock` is born `0600`, not `0670`.
- **Scoped-run submission**: runs on a venture/service/plugin shard now carry
  `HOLON_SCOPE` in their environment (`brief.shard` → `run_env`), so `holon`,
  `holon_submit` and the MCP server resolve `HOLON_RUN_TOKEN` against the shard
  that minted it. Previously every call resolved against holding only and was
  refused `run token is unknown or its run has ended` — survivable for stages
  that can write `result.json`, fatal for lockdown seats like `approve`.


## v2.1.0 — 2026-12-22

Wave 3 (`v2.1.0`): universal multi-venture scope, mediated sessions + optional
bubblewrap sandbox, memory.db v2 + R2 backup + lint gate, plus the Wave-1/2
hardening line merged since `v2.0.0`.

### Wave 3 — scope, sandbox, storage

- **Universal `--scope`**: `task list`, `lint`, `topology` and friends take
  `holding`, `venture:<slug>`, `service:<slug>` or `plugin:<slug>`; cross-shard
  delegation routes work to the owning shard (`target_shard`/`origin_shard`
  columns, migration `0050`) and `plugin:` scopes get first-class governance
  (`plugin:lifeos` lints and drills down like any venture).
- **Mediation & sandbox**: `/as` sessions mediate through the governance
  surface; drivers can opt into `sandbox_backend = "bwrap"` and the kernel wraps
  runs in bubblewrap (read-only posture for observe stages, writable set for act
  stages with denied governance paths re-bound read-only). Isolated bodies now
  get the agent user's `HOME`, not the operator's.
- **Storage**: `memory migrate-to-v2` moves the legacy memory.db into the
  canonical `var/db/memory/memory.db` layout (legacy file retained as quarantine
  fallback); `gc` enforces a 60-day memory-log retention floor; `backup-r2`
  ships a fail-closed SigV4 client for R2 free-tier backups (dry-run verified,
  credentials never logged); `approval reroute-legacy` re-derives starved
  approvals after `0050`.
- **Lint gate**: `holon/integrity/lint_gate.py` is wired into execute
  acceptance — a `LintBaseline` is captured at claim for repo-backed execute
  stages and `diff_lint_post_run` rejects the run only on NEW dept-lint errors
  (pre-existing repo errors pass untouched), with `{rule_id, path, why,
  fix_hint}` evidence on the failure.

### Wave 1–2 hardening (merged since v2.0.0)

- Workdir single-flight claim guard, guardrail preimage keyed per root,
  write-attribution for housekeeping-under-isolation, kernel-only memory seal +
  holding-shard incident routing, doctor `intentional_kernel_only` classification,
  isolation ACL credential-store refusal, broker socket orphan fix, fingerprint
  gate, complete-backup truthfulness (sockets skipped, WAL snapshots
  self-contained, secrets restored 0700), phase-19 plugin panes, phase-20/21
  isolation and noise fixes.

### Cutover fixes found by the live sweep

- `backup-r2 load_config` keyed its cfg by the full env name — every call raised
  `KeyError` before the fail-closed `R2Error`; now strips `R2_` and names the
  real env vars.
- `/api/v1/topology/<scope>` never percent-decoded the scope — every colon scope
  (`plugin:lifeos`, `venture:*`) 404'd; now `unquote`d before lookup.
- `backup-r2` added to the grouped `--help` task index; `ad` index accepts
  module-level guard citations; `service` re-exports the Wave-1 snapshot helpers;
  stale tests updated for the workdir mutex, the chair-routed approve contract,
  and the 0050 task columns.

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
