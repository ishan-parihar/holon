# Phase 1 Notes — Acyclic Kernel DAG, Native Support Planes, Channel Decoupling & Runtime Fixes

This record captures the Phase 1 architectural refactoring implemented on branch
`arch/phase1-acyclic-kernel` (branched from `arch/phase0-stabilization` / `caaf908`). It documents
before/after metrics, the legacy support-department mapping for Phase 2 migration, and exact host
remediation steps for permission faults that cannot safely be changed from inside the repo.

## Before / After Metrics

| Metric | Baseline (`caaf908`) | After Phase 1 |
|---|---|---|
| Tarjan AST runtime SCCs (`> 1` module, incl. function-local, excl. `TYPE_CHECKING`) | 2 (56-module SCC + 2-module SCC) | **0** (`125`+ modules scanned) |
| Direct 2-cycles (runtime) | 10 | **0** |
| `holon/execution/service.py` LOC | 4,242 | **519** (thin facade `Kernel`) |
| Max new extracted mixin LOC | — | **1,170** (`kernel_operations.py`) |
| Outward dynamic `tools/web_console.py` load from `holon/cli/web.py` | 1 (`importlib` path load) | **0** (relocated to `holon/ux/web_console.py`) |
| Functional `telegram` hits in core (`doctor`, `heal`, `lint`, `kernel_housekeeping`, `kernel_dispatch`, `supervisor`, `digest`, `ux/views`, `cli/ux`) | 30+ probes, check sets, restart maps, `CHAT_ANCHOR` | **0** functional code hits (3 prose comment lines remain in `lint.py`; `backup.py` retains legacy `telegram.json` snapshot copy for existing instances) |
| `isolation.probe` RPCs for 500 paths | 4+ sequential RPCs + uncached `getfacl` per parent | **1** batched runner RPC + cached pure-Python xattr ACL checks (`< 1s` synthetic benchmark) |

## Extracted `service.py` Modules

| Module | Role | LOC |
|---|---|---|
| `holon/execution/service.py` | Thin `Kernel` facade composing 8 mixins | 519 |
| `holon/execution/kernel_authority.py` | Identity, isolation helpers, decisions, script-hash binding, approvals, triggers | 818 |
| `holon/execution/kernel_lifecycle.py` | Claim, workdir, usage/cost telemetry, submit, merge audit, post-execute | 1,122 |
| `holon/execution/kernel_skills.py` | Skill integrity, exports, write checks, promotion, contract breaches | 561 |
| `holon/execution/kernel_memory_ops.py` | Skill invocation, KB search, classify, dream, dossier sweep, intake lane | 513 |
| `holon/execution/kernel_operations.py` | Script pricing, operations, judge, `run_script`, `run_driver`, portability | 1,170 |

## Legacy Support Department → Native Core Plane Mapping (Phase 2 Migration)

Live database rows for `ops`, `platform-ops`, and `tools` are **not** deleted in Phase 1. Phase 2
migrates operations and references off those departments onto the native L3 planes:

| Legacy Fake Department | Native Plane Module | Scope |
|---|---|---|
| `ops` | `holon.planes.immune` | Incident classification, healing verdicts, breakers, doctor checks, stagnation summary (Phase 5 `immune_incidents` seam) |
| `platform-ops` | `holon.planes.platform` | Supervisor units, isolation probe/reach, backup status, disk guard, read-only DB durability, runtime snapshot |
| `tools` | `holon.planes.registry` | Plugins, skills summary, drivers catalog, shared command catalog, redundancy `consolidate`, graduation scan |

## Channel Hook Decoupling

- Added `"channel"` to `holon/core/plugin_hooks.py:HOOK_KINDS` (all 5 existing kinds preserved).
- Added `register_channel`, `unregister_channel`, `channels`, and `clear_channels` to
  `holon/core/runtime_hooks.py`.
- Moved Telegram doctor probes (`telegram.token`, `telegram.poller`, `telegram.unit`,
  `telegram.serve`, `telegram.contract`, `telegram.agent`, `telegram.flood`, `telegram.uptime`,
  `telegram.unreachable`), heal check sets, restart unit mapping, and `CHAT_ANCHOR` to
  `adapters/telegram/channel.py`.
- Verified `doctor`, `heal`, `lint`, and `ux.pulse` execute cleanly with **0 channel plugins**
  registered.

## Runtime Fixes & Host Remediation (Manual)

1. **`doctor._isolation` / `isolation.probe` slowdown (`239.5s` live):**
   - `isolation.probe(k)` now deduplicates paths, skips `.git`, and batches `id -un` + secrets +
     writes + reads into a single runner RPC (chunking only past 100 KB).
   - `doctor._isolation` now memoizes parent directory ACL checks via pure-Python
     `system.posix_acl_access` xattr reads (falling back to cached `getfacl -p` only when needed).
2. **`deepseek-harness` `EACCES` mkdir sessions:**
   - `adapters/deepseek-harness/driver.toml` and `install.py` now route `DSH_SESSIONS_DIR`,
     `XDG_DATA_HOME`, `XDG_STATE_HOME`, and `XDG_CACHE_HOME` into writable `{brief_dir}` subdirs.
   - `install.py` pre-creates `home/sessions` and redirects the removed `--operator-dsh-home`
     dashboard flag to `adapters/web/holon_web.py`.
3. **`operant` `os error 1` & cross-run memory bleed:**
   - `adapters/operant/driver.toml` now honestly declares `memory_isolated = false` and sets
     `OPERANT_SESSION_ID = "{run_id}"`.
   - `Driver` accepts `memory_isolated` (default `true`); `[isolation] require_memory_isolation = true`
     refuses dispatch to any unisolated driver.
4. **`oss-growth` `Errno 13` permission denied (manual host fix):**
   - `isolation.diagnose_workdir_access(cwd, agent_user)` is read-only and never runs `chmod`.
   - `handle_runner` now attaches the exact blocking parent directory and safe ACL command on
     `PermissionError` / `Errno 13`.
   - Recommended manual host remediation (run only after inspecting ownership):

     ```sh
     # Replace <agent_user> with [isolation] agent_user and verify each parent directory.
     namei -l "$HOME/Documents/github/my-projects/oss-growth"
     setfacl -m u:<agent_user>:x "$HOME" "$HOME/Documents" "$HOME/Documents/github" "$HOME/Documents/github/my-projects"
     setfacl -R -m u:<agent_user>:rwX "$HOME/Documents/github/my-projects/oss-growth"
     ```

## Operator Follow-Ups & Phase 2 Handoff

- **Review stamps (`genome.W401`):** `docs/ARCHITECTURE.md` and `docs/TOOLS.md` cover refactored
  paths and need operator review (`genome verify docs/ARCHITECTURE.md --reviewed` and
  `genome verify docs/TOOLS.md --reviewed`).
- **Phase 2 items (explicitly out of Phase 1 scope):** relocate `goal-pipeline/`, update
  `project-genome`, migrate live `ops`/`platform-ops`/`tools` DB rows to the native planes, and
  re-run `adapters/deepseek-harness/install.py` + `adapters/operant/install.py` during live cutover.
