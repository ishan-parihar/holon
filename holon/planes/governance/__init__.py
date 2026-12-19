"""Governance plane: signed external-action contracts, altitude authority & Board gate queue.

Layer: L3 (`holon.planes.governance`).

Re-exports the public governance contracts so callers can import from
`holon.planes.governance` or from the focused submodules.
"""

from __future__ import annotations

from holon.planes.governance.authority import (
    ALTITUDES,
    AuthDecision,
    authorize_action,
    normalize_altitude,
)
from holon.planes.governance.contract_audit import (
    ContractAuditFinding,
    ContractAuditReport,
    audit_workspace_contracts,
)
from holon.planes.governance.contracts import (
    CONTRACT_FILENAME,
    DENY_CLAUSE_UNAPPROVED_OR_EXPIRED,
    DENY_CONTRACT_MISSING_OR_INACTIVE,
    DENY_FINANCIAL_SPEND_BLOCKED,
    DENY_GUARD_FAILED_OR_MISSING,
    DENY_INVALID_SIGNATURE,
    DENY_PIPELINE_HASH_DRIFT,
    DENY_RATE_LIMIT_EXCEEDED,
    DENY_SCOPE_MISMATCH,
    PermitDecision,
    canonical_clause_digest,
    compute_entry_sha256,
    dump_contract_toml,
    load_contract,
    revoke_clause,
    sign_clause,
    verify_clause_signature,
    verify_external_action,
)
from holon.planes.governance.board import (
    BOARD_DECISIONS,
    generate_board_pack,
    list_board_packs,
    load_board_pack,
    record_board_decision,
    render_boardroom_prompt,
)
from holon.planes.governance.gate_queue import (
    GATE_STATUSES,
    compute_fingerprint,
    decide_request,
    default_gate_db_path,
    enqueue_request,
    list_requests,
)

PLANE = {
    "name": "governance",
    "layer": 3,
    "modules": ("contracts", "authority", "gate_queue", "contract_audit", "board"),
}

__all__ = [
    "ALTITUDES",
    "BOARD_DECISIONS",
    "CONTRACT_FILENAME",
    "DENY_CLAUSE_UNAPPROVED_OR_EXPIRED",
    "DENY_CONTRACT_MISSING_OR_INACTIVE",
    "DENY_FINANCIAL_SPEND_BLOCKED",
    "DENY_GUARD_FAILED_OR_MISSING",
    "DENY_INVALID_SIGNATURE",
    "DENY_PIPELINE_HASH_DRIFT",
    "DENY_RATE_LIMIT_EXCEEDED",
    "DENY_SCOPE_MISMATCH",
    "GATE_STATUSES",
    "PLANE",
    "AuthDecision",
    "ContractAuditFinding",
    "ContractAuditReport",
    "PermitDecision",
    "audit_workspace_contracts",
    "authorize_action",
    "canonical_clause_digest",
    "compute_entry_sha256",
    "compute_fingerprint",
    "decide_request",
    "default_gate_db_path",
    "dump_contract_toml",
    "enqueue_request",
    "generate_board_pack",
    "list_board_packs",
    "list_requests",
    "load_board_pack",
    "load_contract",
    "normalize_altitude",
    "record_board_decision",
    "render_boardroom_prompt",
    "revoke_clause",
    "sign_clause",
    "verify_clause_signature",
    "verify_external_action",
]
