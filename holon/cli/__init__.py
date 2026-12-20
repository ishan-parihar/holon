"""The `holon` command-line interface, as a package.

Split from holon/cli.py on 2026-12-04 (plan row W1-3): the single
5,775-line module became a package so each domain's commands live beside
each other, behind the same `REGISTRY` every consumer already imported.

`_core` holds the registry and the shared plumbing; the domain modules hold
the commands and register into it; `_dispatch` builds the parser and runs
`main`. Every name this package's importers use is re-exported here, so
`from holon.cli import REGISTRY` keeps working exactly as it did.
"""
from __future__ import annotations

from ._core import (
    ARG_META,
    AS,
    FORBIDDEN,
    NOTHING,
    CHAIR_ACTION_ACTORS,
    CONSOLE_BLOCK,
    Command,
    EXIT_CODES,
    EXPORTED_HOLON,
    GLOBALS_ROW,
    GLOBAL_ARGS,
    GRADE,
    REGISTRY,
    UsageError,
    _FILES,
    _HOST_HOME,
    _HUMAN_INTENT_CHARS,
    _HUMAN_KIND_NOTE,
    _HUMAN_LEAD_CHARS,
    _HUMAN_PRIORITY,
    _HUMAN_ROW_CHARS,
    _HUMAN_STATUS,
    _INSTANCE_ROOT,
    _NOT_PAYLOAD,
    _acceptance_items,
    _admit_command,
    _arg_schema,
    _clip_words,
    _command_payload,
    _compact_manifest,
    _compact_payload,
    _compact_text,
    _distribution_root,
    _due,
    _grade,
    _grade_reasons,
    _human_task_detail,
    _instance_relative,
    _lead_and_rest,
    _line,
    _me,
    _offerable,
    _out,
    _read,
    _refuse,
    _short_id,
    _steps_arg,
    _text_arg,
    _trim_paragraphs,
    arg,
    chair_action_meta,
    chair_actions,
    command,
    human_row,
    manifest,
    tier_of,
)

from .org import (
    cmd_chair_channels,
    cmd_chair_check,
    cmd_dept_clear_head,
    cmd_dept_create,
    cmd_dept_entrypoints,
    cmd_dept_export,
    cmd_dept_import,
    cmd_dept_list,
    cmd_dept_profile,
    cmd_dept_profiles,
    cmd_dept_remove,
    cmd_dept_roles,
    cmd_dept_run,
    cmd_dept_set_head,
    cmd_digest,
    cmd_emp_card,
    cmd_emp_list,
    cmd_emp_show,
    cmd_hr_activate,
    cmd_hr_authority,
    cmd_hr_fire,
    cmd_hr_hire,
    cmd_hr_key,
    cmd_hr_pause,
    cmd_hr_reassign,
    cmd_hr_reroute,
    cmd_hr_review,
    cmd_hr_set_driver,
    cmd_init,
    cmd_intake_key,
    cmd_intake_list,
    cmd_org,
    cmd_status,
    cmd_venture_import,
)

from .work import (
    _FOREIGN_RUNTIME_RE,
    _PROTOCOL_KEYS,
    _READ_KEYS,
    _own_run,
    _plan_text,
    _registered_keys,
    _trigger_notes,
    cmd_automation_adopt,
    cmd_automation_list,
    cmd_automation_reconcile,
    cmd_automation_retire,
    cmd_automation_scan,
    cmd_automation_show,
    cmd_claim,
    cmd_classify,
    cmd_dispatch,
    cmd_dispatch_list,
    cmd_objective_add,
    cmd_objective_show,
    cmd_operation_add,
    cmd_operation_fire,
    cmd_operation_import,
    cmd_operation_list,
    cmd_plan_approve,
    cmd_plan_grade,
    cmd_plan_queue,
    cmd_plan_reject,
    cmd_plan_show,
    cmd_playbook_list,
    cmd_playbook_show,
    cmd_post_execute,
    cmd_run_classify,
    cmd_run_finish,
    cmd_run_heartbeat,
    cmd_run_log,
    cmd_run_script,
    cmd_run_show,
    cmd_schedule_add,
    cmd_schedule_command,
    cmd_schedule_cron,
    cmd_schedule_disable,
    cmd_schedule_enable,
    cmd_schedule_list,
    cmd_schedule_show,
    cmd_smoke,
    cmd_submit,
    cmd_task_add,
    cmd_task_answer,
    cmd_task_cancel,
    cmd_task_list,
    cmd_task_replan,
    cmd_task_retry,
    cmd_task_script,
    cmd_task_show,
    cmd_task_supersede,
    cmd_task_tree,
    cmd_tick,
    cmd_verify,
    cmd_whoami,
    legacy_cron,
)

from .lifecycle import (
    _find_lifecycle,
    _lifecycle,
    _lifecycle_error,
    cmd_lifecycle_adopt,
    cmd_lifecycle_dedup,
    cmd_lifecycle_dossier,
    cmd_lifecycle_gates,
    cmd_lifecycle_list,
    cmd_lifecycle_promote,
    cmd_lifecycle_release,
    cmd_lifecycle_retire,
    cmd_lifecycle_show,
    cmd_lifecycle_testing,
    cmd_window,
)

from .comms import (
    _sender,
    cmd_msg_ack,
    cmd_msg_inbox,
    cmd_msg_reply,
    cmd_msg_request,
    cmd_msg_send,
    cmd_msg_thread,
    cmd_topic_bind,
    cmd_topic_list,
    cmd_topic_unbind,
)

from .knowledge import (
    _department_classes,
    _fenced,
    _read_scopes,
    cmd_census,
    cmd_dream_approve,
    cmd_dream_reject,
    cmd_dream_report,
    cmd_dream_revert,
    cmd_dream_run,
    cmd_law_show,
    cmd_manifest_declare,
    cmd_manifest_list,
    cmd_manifest_review,
    cmd_manifest_set_expiry,
    cmd_manifest_set_supersedes,
    cmd_memory_add,
    cmd_memory_context,
    cmd_memory_episodes,
    cmd_memory_history,
    cmd_memory_pin,
    cmd_memory_promote,
    cmd_memory_restore,
    cmd_memory_retire,
    cmd_memory_revert,
    cmd_memory_review,
    cmd_memory_rule,
    cmd_memory_rules,
    cmd_memory_search,
    cmd_memory_show,
    cmd_memory_state,
    cmd_memory_unpin,
    cmd_migrate,
    cmd_recall,
    cmd_variation_assay,
    cmd_variation_list,
    cmd_variation_promote,
    cmd_variation_reading,
    cmd_variation_retain,
    cmd_variation_retire,
    cmd_variation_revert,
)

from .bylaws import (
    _skill_dept,
    cmd_charter_authority,
    cmd_charter_autonomy,
    cmd_skill_invoke,
    cmd_skill_list,
    cmd_skill_path,
    cmd_skill_show,
)

from .config import (
    cmd_config_set,
    cmd_config_show,
    cmd_contract_schemas,
    cmd_skill_audit,
    cmd_skill_check,
    cmd_skill_export,
    cmd_skill_fork,
    cmd_skill_new,
    cmd_skill_promote,
)

from .integrity import (
    _DOCTOR_BACKLOG,
    _render_unit,
    cmd_adapter_test,
    cmd_audit_attest,
    cmd_audit_judge,
    cmd_audit_receipt,
    cmd_audit_samples,
    cmd_audit_truncate,
    cmd_audit_walk,
    cmd_backup,
    cmd_broker,
    cmd_bylaws_draft,
    cmd_bylaws_emit,
    cmd_bylaws_promote,
    cmd_bylaws_sync,
    cmd_cap_audit,
    cmd_cap_fetch,
    cmd_cap_graduate,
    cmd_cap_graph,
    cmd_cap_impact,
    cmd_cap_integrity,
    cmd_cap_store,
    cmd_capability_doctor,
    cmd_capability_list,
    cmd_capability_show,
    cmd_doctor,
    cmd_drivers,
    cmd_events,
    cmd_gc,
    cmd_guide,
    cmd_guards,
    cmd_help,
    cmd_incident_waive,
    cmd_incident_waive_legacy,
    cmd_isolation_apply,
    cmd_isolation_plan,
    cmd_keys_gc,
    cmd_keys_list,
    cmd_keys_secure,
    cmd_lint,
    cmd_mcp,
    cmd_merge_audit_approve,
    cmd_merge_audit_list,
    cmd_merge_audit_reject,
    cmd_metrics,
    cmd_policy_check_staged,
    cmd_policy_install_hook,
    cmd_queues,
    cmd_restore,
    cmd_route,
    cmd_scope,
    cmd_watchdog,
)

from .ad import (
    cmd_ad_find,
    cmd_ad_index,
    cmd_ad_show,
)

from .kb import (
    cmd_kb_check,
    cmd_kb_draft,
    cmd_kb_list,
    cmd_kb_promote,
    cmd_kb_run,
    cmd_kb_seed,
)

from .plugins import (
    cmd_plugin_add,
    cmd_plugin_check,
    cmd_plugin_consolidate,
    cmd_plugin_decompose,
    cmd_plugin_list,
    cmd_plugin_remove,
    cmd_plugin_upgrade,
)

from .workspace import (
    cmd_workspace_backup,
    cmd_workspace_init,
    cmd_workspace_new_service,
    cmd_workspace_new_venture,
    cmd_workspace_status,
    cmd_workspace_sync,
)

from .graph import (
    cmd_graph_check_adr,
    cmd_graph_qa,
    cmd_graph_scaffold_objective,
    cmd_graph_tree,
    cmd_graph_validate,
)

from .permit import (
    cmd_contract_propose,
    cmd_contract_status,
    cmd_permit_audit,
    cmd_permit_queue,
    cmd_permit_revoke,
    cmd_permit_sign,
    cmd_permit_status,
    cmd_permit_verify,
)

from .evolve import (
    cmd_evolve_brief,
    cmd_evolve_crystallize,
    cmd_evolve_due,
    cmd_evolve_incidents,
    cmd_evolve_kernel_gate,
    cmd_evolve_kernel_mutate,
    cmd_evolve_status,
)

from .board import (
    cmd_board_decide,
    cmd_board_list,
    cmd_board_pack,
    cmd_board_promote_objective,
    cmd_board_prompt,
    cmd_board_show,
)

from .janitor import (
    cmd_janitor_apply,
    cmd_janitor_rollback,
    cmd_janitor_scan,
)

from .brief import (
    cmd_brief,
)

from .session import (
    cmd_enter,
)

from .harness import (
    cmd_harness_install_shims,
    cmd_harness_status,
)

from .supervisor import (
    cmd_supervisor,
    cmd_supervisor_install,
    cmd_supervisor_cutover,
    cmd_supervisor_status,
)

from .service import (
    cmd_service_disable,
    cmd_service_enable,
    cmd_service_gc_stale,
    cmd_service_list,
    cmd_service_restart,
    cmd_service_status,
)

from .observe import (
    cmd_observe,
    cmd_observe_evolution,
    cmd_observe_notify,
    cmd_observe_pool,
    cmd_observe_runs,
    cmd_observe_tick,
    cmd_trace,
)

from .web import (
    cmd_web_auth_status,
    cmd_web_rotate_jwt_secret,
    cmd_web_set_password,
)

from .ux import (
    cmd_ux_act,
    cmd_ux_dept_scorecard,
    cmd_ux_evolution,
    cmd_ux_inbox,
    cmd_ux_pulse,
    cmd_ux_trace,
)

from ._dispatch import (
    HELP_GROUPS,
    _DefaultsFormatter,
    _RootParser,
    _allowed,
    _global_parent,
    _group_help,
    _meaningful_default,
    _parse,
    _positional_flags,
    build_parser,
    grouped_help,
    main,
)

from . import _core, _dispatch

# `holon.execution.isolation` reads the fence code off this package, and a caller anywhere may
# still reach the standard-library names the monolith happened to expose at module scope.
FORBIDDEN = _core.FORBIDDEN
NOTHING = _core.NOTHING
argparse = _dispatch.argparse
contextlib = _dispatch.contextlib
io = _dispatch.io
json = _dispatch.json
os = _dispatch.os
re = _dispatch.re
sqlite3 = _dispatch.sqlite3
sys = _dispatch.sys
dataclass = _dispatch.dataclass
field = _dispatch.field
datetime = _dispatch.datetime
timezone = _dispatch.timezone
Path = _dispatch.Path
Callable = _dispatch.Callable
vocab = _core.vocab
Home = _core.Home
HomeNotSet = _core.HomeNotSet

# Register L4 CLI providers with L0 `runtime_hooks` so L2 (`isolation`) and L3 (`lint`) read them
# without importing upward into `holon.cli`.
from holon.core import runtime_hooks as _runtime_hooks  # noqa: E402
_runtime_hooks.register("cli.FORBIDDEN", _core.FORBIDDEN)
_runtime_hooks.register("cli.main", _dispatch.main)
_runtime_hooks.register("cli.REGISTRY", _core.REGISTRY)
_runtime_hooks.register("cli.manifest", _core.manifest)
_runtime_hooks.register("cli._arg_schema", _core._arg_schema)
_runtime_hooks.register("cli.EXIT_CODES", _core.EXIT_CODES)
_runtime_hooks.register("cli.tier_of", _core.tier_of)
from holon.tools import commands as _tools_commands  # noqa: E402
_runtime_hooks.register("tools.by_family", _tools_commands.by_family)

__all__ = [n for n in sorted(dir()) if not n.startswith("__")]
_MODULES = (
    "holon.cli._core",
    "holon.cli.org",
    "holon.cli.work",
    "holon.cli.lifecycle",
    "holon.cli.comms",
    "holon.cli.knowledge",
    "holon.cli.bylaws",
    "holon.cli.config",
    "holon.cli.integrity",
    "holon.cli.ad",
    "holon.cli.kb",
    "holon.cli.plugins",
    "holon.cli.observe",
    "holon.cli.ux",
    "holon.cli.web",
    "holon.cli.workspace",
    "holon.cli.graph",
    "holon.cli.permit",
    "holon.cli.evolve",
    "holon.cli.board",
    "holon.cli.janitor",
    "holon.cli.brief",
    "holon.cli.session",
    "holon.cli.harness",
    "holon.cli._dispatch",
)
