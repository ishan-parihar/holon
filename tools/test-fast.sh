#!/usr/bin/env bash
# Fast suite: unit + contract tests, with the heavy subprocess E2E excluded.
#
# The full `python3 -m unittest discover -s tests -t .` runs real subprocess E2E (install,
# push_and_schedules, doctor_smoke, bridge, the 20-worker WAL stress) and takes minutes. This
# script runs everything EXCEPT that denylist, so a new fast test is picked up automatically and
# only a genuinely slow module has to be added to SLOW. The denylist is guarded by
# tests/test_test_split.py, so it cannot rot into naming a module that no longer exists. The
# remaining step to a strict <30s fast tier is per-module timing to grow SLOW beyond the E2E set.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${1:-}" == "--clean-tmp" ]]; then
  rm -rf "$PWD/.test-tmp"
  echo "Removed $PWD/.test-tmp"
  exit 0
fi
if [[ -z "${TMPDIR:-}" ]]; then
  TMPDIR="$(mktemp -d "${TMPDIR:-/tmp}/holon-test-fast.XXXXXX")"
  export TMPDIR
  trap 'rm -rf "$TMPDIR"' EXIT
fi

SLOW="test_ad test_adapters test_adversarial_e2e test_aged_approvals test_aos_budget_and_circuit test_aos_durability_and_receipts test_aos_resilience test_aos_validation_and_hygiene test_aos_workspace test_approval_expiry test_artifacts test_audit_attest test_audit_remediation test_automation_dedup test_automation_redteam_2026_11_20 test_automations test_autonomy_and_skills test_axi_doctor_merge test_backup_off_device test_balance test_breaker test_breaker_check_binding test_breaker_orphans test_bridge_m1 test_bridge_m2 test_bridge_m3 test_bridge_m4 test_bridge_r test_bridge_r2 test_bridge_r3 test_bridge_shape test_brief_cost test_broker_process test_bylaws test_bylaws_draft test_cadence test_capability_exit test_census test_checks test_class_check_trigger test_classify_sweep test_cold_start test_command_catalogue test_core test_cost_rule_in_skills test_db_contention test_dead_symbols test_decision_fallback test_deepseek_harness test_demotion_reroute test_dept_entrypoints test_dept_head test_digest_readability test_dispatch_reaper test_dispatch_reaper_race test_doctor_migration_checksum test_doctor_read_only test_doctor_smoke test_dossier test_dream test_efficiency test_exit_contract test_explicit_migrations test_failure test_heal test_heal_auto test_hod test_human_rows test_import_direction test_incident_close_guard test_install test_integrity test_internalize_systemd test_isolation test_isolation_redteam test_kb test_lanes test_lifecycle_behaviour test_loops test_main_block_last test_manifest test_mcp test_mcp_surface test_memory_scope_fence test_memory_scrub test_memory_secret_guard test_memory_versions test_metrics test_no_dead_private test_no_fixture_in_the_repo test_no_stale_bytecode test_observability_phase1 test_observability_phase2 test_one_policy_writer test_operation_add_idempotent test_operation_auto_approve test_operation_steps test_operational_gates test_operations test_overgrade_warning test_p0_remediation test_pipeline test_placement_health test_playbooks test_plugin_health test_pool_roots test_probation_wake test_push_and_schedules test_queues_command test_register test_relevance_gate test_repair_dispatch test_result_landed_status test_retired_arm_census test_run_memory_bank test_runner_seam_contract test_schema_behind_diagnostics test_scope test_scoped_rules test_script_lane test_script_lifecycle test_security test_skill_distillation test_skill_evidence test_skill_evolution test_skill_export_failure test_smoke_retired test_stage_goals test_structural_incident_guard test_suite_shape test_supersede test_supervisor test_supervisor_continuity test_supervisor_cutover test_telegram_surface test_tg_answers test_tick_fault_isolation test_tick_lock test_token_economy test_topics test_trust_disposition test_unlimited test_variation test_venture_argument_refusals test_venture_status test_wal_concurrency test_watchdog test_web_auth test_window test_worker_pool"

mods=$(SLOW="$SLOW" python3 - <<'PY'
import os
slow = set(os.environ.get("SLOW", "").split())
for f in sorted(os.listdir("tests")):
    if f.startswith("test_") and f.endswith(".py"):
        m = f[:-3]
        if m not in slow:
            print(f"tests.{m}")
PY
)

exec python3 -m unittest $mods