# Surface area outside the core kernel (2026-12-14 census)

## The kernel (the boundary's inner side)

Repo `~/Documents/github/agentic-systems/holon`, package `holon/` (11M):
`core/`, `execution/` (kernel_dispatch, kernel_housekeeping, kernel_checks,
kernel_lib, breaker, org, work, lifecycle, budget, drivers, cron, policy,
grading, failure, …), `capabilities/` (kernel-side plugins: kb, memory,
playbooks, decisions, dream, ad, context), `integrity/` (doctor + checks),
`cli/`, `ux/`, `skills/`, `tools/`, `bylaws/`, `mcp.py`, `migrations/`,
`vendor/`. Adapters in-repo: claude-code, deepseek-harness, hermes, jcode,
notion, operant, systemd, telegram, web, zeroclaw, instance.

## Everything outside it (the boundary's outer side)

- **Instance home** `~/holon/` (65G): `departments/` (9 dirs: career-pipeline,
  community-loo, design-aesthetics, freelance-agency, lifeos-ops, noida-lane,
  opportunity-recon, oss-growth, _role-jd), `capabilities/` (19 dirs after
  logbook's removal: memory 262M, identity 23M, crm 16M, strategy 11M, infra,
  kb, lead-kb, lead-scan, lead-score, campaigns, decision-log, estate-
  integrity, offer-desk, outreach-mail, outreach-ops, publishing, research-kb,
  studio, telegram), `adapters/` (3 dirs: deepseek-harness, jcode, operant),
  `config/drivers/` (claude-code, jcode, operant live; deepseek-harness +
  hermes `.retired-*` stubs), `execution/runtime/` (work.db 466M), backups.
- **Departments in DB** (12): executive (Ava), career-pipeline (CAR-lead),
  community-loo (LoO Lead), design-aesthetics (ARC-lead), freelance-agency
  (FRE-lead), lifeos (NO HEAD — empty shell), opportunity-recon (OPP-lead),
  ops (Ops Lead), oss-growth (Iris), pioneer (NO HEAD), platform-ops (Rook),
  tools (Tess). 31 active employees, 10 staffed departments.
- **Automations**: schedules recurring 20 enabled / 84 disabled; wakes 87
  enabled / 87 disabled. Lifecycle: operation production 52 / testing 31 /
  retired 21; wake testing 87 / retired 101; adopted testing 9 / retired 33.
- **systemd user units** (15 holon-*): holon.service (supervisor),
  holon-broker, holon-tick, holon-watchdog, holon-web-console,
  holon-telegram-conversational, holon-telegram-dashboard, + timers
  feed-bridge, instance-autocommit, liveness, watchdog (+ dropped units:
  holon-tick.timer exists alongside the supervisor's own tick).
- **Kernel-repo tools/** (outside the package): credibility engine, invariants,
  notion_client.py, migrate_logbook_schema.py, tg_claims/tg_drive,
  web_console.py, verify*.py, etc.
- **External runtimes the estate shells out to**: jcode (driver), claude-code,
  operant (gateway, separate home `~/.operant`), hermes (this executive seat),
  ntn (Notion CLI — now unused by any timer), ollama fleet, telegram bot api.

## Current seam mechanisms (how the inside talks to the outside today)

- `_org.yaml` per department/capability (head, write_gate vocabulary:
  enforced / unenforced / ephemeral / exempt:<reason>, smoke_check, store_path).
- `smoke.yaml` per department; doctor checks (estate-integrity,
  lifecycle.coverage/duplicate, isolation.reach, smoke.*) read them.
- `automation_lifecycle` DB table (kind operation/wake/adopted ×
  production/testing/retired) + `schedules` (cron, employee, stage, template).
- `config/drivers/*.toml` (driver selection per lane) + `adapters/` (harness
  adapters executing lanes).
- `adopted_automations` (external systemd units adopted as estate citizens —
  the logbook-sync row is now stale history: `internalize-candidate`,
  disposition set 2026-12-12, unit deleted 2026-12-14).
- `holon.toml` (instance config: budget, governance, supervisor, retention,
  efficiency) — read at supervisor boot, NOT hot-reloaded (round 2's storm).
- Skills: kernel `holon/skills/` + instance `capabilities/*/skills` exports
  (816 stale files measured round 1).

## Known seam leaks (measured)

1. **Logbook ghost route**: deleting `capabilities/logbook/` left the kernel's
   smoke registry naming `org: logbook:logbook` — doctor WARNs
   `smoke.dead_subject` forever until a human retires the route. The kernel
   has no "capability removed → route retired" path.
2. **Stale adopted row**: `adopted_automations` still carries logbook-sync.timer
   as an internalize-candidate though the unit is deleted.
3. **Two department truths**: DB has 12 departments (lifeos, pioneer headless);
   disk has 9 dirs (lifeos-ops, noida-lane exist on disk). `holon dept list`
   and `ls departments/` disagree.
4. **Driver stubs**: `config/drivers/*.retired-*` files remain forever; the
   deepseek-harness adapter dir in `~/holon/adapters/` outlived its driver.
5. **Wake clones**: 87 disabled wake schedules + 101 retired lifecycle wake
   rows persist as bookkeeping (round 1: `schedule.nowake` needs staged wakes).
6. **Config reload**: holon.toml edits are inert until supervisor restart
   (round 2: the 353/h allowance storm was stale in-memory config).
7. **Route registry is prose**: smoke routes live in `_org.yaml` smoke_check
   strings + smoke.yaml files; nothing validates that every named route's
   subject still exists (the logbook case) or that every capability's store
   is gate-covered (write_gate is self-declared).
