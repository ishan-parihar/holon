# Phase 0 Notes — Emergency Stabilization, Telemetry Integrity & Legacy Cleanup

This record summarizes the exact Phase 0 stabilization changes landed on branch
`arch/phase0-stabilization` (branched from `922afcd`), the live cutover steps for
`$HOLON_HOME`, and the small set of runtime permission findings deferred to Phase 1.

## Implemented Changes

1. **SQLite durability & disk-space guard**
   - `holon/core/db.py`: raised `BUSY_TIMEOUT_MS` from `15000` to `30000` and introduced
     `apply_pragmas(conn, readonly=..., busy_timeout_ms=...)` enforcing
     `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=FULL`, `PRAGMA foreign_keys=ON`, and
     `PRAGMA busy_timeout=30000` on read-write connections.
   - Applied the same pragma helper in `holon/core/circuit.py`, `holon/execution/supervisor.py`
     (`_checkpoint_wal`), and `holon/capabilities/ad.py`.
   - `holon/integrity/doctor.py`: added non-blocking read-only `_disk_space` check emitting
     `disk.low` (`warning` `< 15%` free, `error` `< 10%` free) on `$HOLON_HOME`. Classified
     `disk.low` in `CHAIR_CHECKS` (`holon/integrity/heal.py`).

2. **Python 3.11 compatibility & static `F821` fixes**
   - Fixed PEP 701 nested identical single quotes in f-strings at `holon/cli/org.py` and
     `holon/integrity/doctor.py`.
   - Added explicit `from . import _core, _dispatch` in `holon/cli/__init__.py`.
   - Added `TYPE_CHECKING` import of `Kernel` in `holon/execution/kernel_lib.py`.
   - `ruff check holon/ --exclude holon/vendor --target-version py311 --select E9,F821` reports 0 errors.

3. **Token & cost telemetry integrity**
   - `holon/execution/service.py`: `_run_usage` now parses both `stdout` and `stderr` sections
     of `driver.log` (preserving markerless compatibility and deduplicating identical
     cross-stream echoes).
   - `adapters/jcode/driver.toml`: added optional `(?:\s+cost=(?P<cost>[0-9.]+))?` capture group
     to `usage_line` (all other `adapters/*/driver.toml` files declare no `usage_line`).
   - Added optional `[pricing.models."<model>"]` config fallback (`input_per_1m`, `output_per_1m`)
     to `DEFAULT_CONFIG` (`holon/execution/kernel_lib.py`), documented in `docs/BYLAWS.md` §6,
     and removed the silent `cost = 0.0` coercion in `service.py` so unknown cost stays `NULL`.

4. **Canonical `authority` subject normalization**
   - Added `normalize_authority_subject(subject)` in `holon/execution/org.py` (collapsing bare
     IDs and `emp:emp:...` prefixes to `emp:<id>`, keeping `chair` unchanged) and routed reads,
     writes, and demotions through it in `org.py` and `service.py`.
   - Added idempotent `Org.deduplicate_authority(dry_run=...)` keeping the strictest (lowest)
     `max_grade` (newest `updated_at` tie-break).

5. **Incident re-mint cooldown & consistent `Refine skill:` briefs**
   - `holon/execution/kernel_housekeeping.py`: `_mint_suppressed` now checks both
     `settings["mint_last:<key>"]` and recently closed/cancelled `tasks` matching
     `incident_key(title)` within `incident_mint_cooldown_h`. `_recurring_findings` also honors
     `incident_mint_cooldown_h` against recently closed/cancelled repairs for the same marker.
   - `_skill_refinements`: freezes one deduplicated list of verify-failure rows first and derives
     both the header count and rendered bullet lines exclusively from that list.

6. **Legacy dashboard removal**
   - Removed `adapters/deepseek-harness/dashboard/` (user-approved; `adapters/web/holon_web.py`
     is the single canonical dashboard) and its three obsolete dashboard test modules (dashboard
     unit, seam, and console-fence suites).
   - Removed `TheCommandCenterShowsTheCause` from `tests/test_failure.py` and updated the
     docstring reference in `tests/test_command_catalogue.py`.

7. **Targeted repo hygiene**
   - Updated `genome.toml` `ledger` pointer to `docs/REGRESSION.md`.
   - Left `genome/kinds/010-goal-pipeline.toml` in place: design records
     (`docs/design/2026-11-10-one-owner-for-the-five-axes.md`,
     `docs/design/2026-11-18-telos-and-the-four-drives.md`) treat it as the applied copy of
     `genome/blueprints/goal-pipeline.toml`.
   - Updated `tools/test-fast.sh` to drop the removed dashboard test entry from `SLOW`, default
     `TMPDIR` to an auto-cleaned `mktemp -d`, and support `--clean-tmp`. Measured existing repo
     scratch sizes (not auto-deleted): `.test-tmp` = 113M, `graphify-out` = 90M.

8. **Dry-run-by-default live repair script**
   - Added `tools/phase0_live_repair.py` (dry-run by default; `--apply` takes an online SQLite
     `.backup()` before mutating; `--quarantine-stale` moves stale files to
     `$HOLON_HOME/var/quarantine/phase0/`; `--archive-duplicates` cancels redundant open
     incidents per normalized `cause_key`).

## Live Cutover Procedure

1. Run read-only dry-run:
   ```sh
   python3 tools/phase0_live_repair.py --home ~/holon
   ```
2. Review output, free disk space if `< 15%` free (see recommended `du` commands printed by the script).
3. Set cooldown bounds in `~/holon/holon.toml` under `[healing]` if not already set:
   ```toml
   incident_mint_cooldown_h = 6
   incident_mints_per_cause_per_day = 3
   ```
4. Apply repairs with online SQLite backup:
   ```sh
   python3 tools/phase0_live_repair.py --home ~/holon --apply --quarantine-stale --archive-duplicates
   ```
5. Restart services and verify:
   ```sh
   systemctl --user restart holon-broker.service
   systemctl --user restart holon-supervisor.service
   systemctl --user restart holon-web.service
   systemctl --user restart holon-tick.timer
   holon doctor
   ```

## Deferred to Phase 1

- `service.py` package decomposition and `goal-pipeline/` relocation.
- Runtime permission faults observed in live audits: `dsh EACCES`, `operant os error 1`, and
  `oss-growth Errno 13`.
