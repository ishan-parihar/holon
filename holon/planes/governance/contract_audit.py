"""Cross-audit between Phase 3 Objective/Process graph and external-action contracts.

Layer: L3 (`holon.planes.governance.contract_audit`).

Reads `holon.graph.loader.load_workspace_graph` (L1) strictly read-only so `holon/graph/`
never imports upward into `holon/planes/`.
"""

from __future__ import annotations

import hmac
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from holon.graph import loader as graph_loader
from holon.planes.governance.contracts import (
    CONTRACT_FILENAME,
    _parse_iso,
    compute_entry_sha256,
    find_clause,
    load_contract,
    resolve_chair_key,
    verify_clause_signature,
)

# Advisory outbound-leak patterns for script/hybrid entries marked `internal`.
_OUTBOUND_PRIMITIVE_RE = re.compile(
    r"\b(?:smtplib|sendmail|postiz|slack_sdk|tweepy|bot\.send_message)\b"
    r"|\brequests\.post\s*\((?![^)]*(?:localhost|127\.0\.0\.1|::1))"
    r"|\burllib\.request\.Request\s*\((?![^)]*(?:localhost|127\.0\.0\.1|::1))[^)]*\bdata\s*=",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ContractAuditFinding:
    """One finding emitted by `audit_workspace_contracts`."""

    code: str            # GAP_CONTRACT | GAP_CONTRACT_STALE | GAP_SPEND_POLICY | GAP_OUTBOUND_HEURISTIC
    severity: str        # error | warning | info
    repo: str
    entity_id: str
    message: str
    remediation: str
    owner_altitude: str  # board | hod

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class ContractAuditReport:
    """Aggregate report returned by `audit_workspace_contracts`."""

    home: str
    repos: list[str]
    findings: list[ContractAuditFinding]

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "warning")

    def to_dict(self) -> dict[str, Any]:
        return {
            "home": self.home,
            "repos": self.repos,
            "summary": {
                "errors": self.error_count,
                "warnings": self.warning_count,
                "total": len(self.findings),
            },
            "findings": [f.to_dict() for f in self.findings],
        }


def _repo_label(ns: str) -> str:
    return ns.split(":", 1)[1] if ":" in ns else ns


def audit_workspace_contracts(
    home: Path | str,
    *,
    venture: str | None = None,
    key_bytes: bytes | None = None,
    key_file: Path | str | None = None,
    now_dt: datetime | None = None,
) -> ContractAuditReport:
    """Audit all active `P-*` processes and `EA-*` clauses across a workspace (read-only)."""
    now = now_dt or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    graph = graph_loader.load_workspace_graph(Path(home), venture=venture)
    findings: list[ContractAuditFinding] = []

    for ns, repo_root in sorted(graph.repos.items()):
        if ns == "holding":
            continue
        repo_name = _repo_label(ns)
        contract_path = repo_root / CONTRACT_FILENAME
        contract: dict[str, Any] | None = None
        if contract_path.is_file():
            try:
                contract = load_contract(contract_path)
            except Exception as exc:
                findings.append(ContractAuditFinding(
                    code="GAP_CONTRACT",
                    severity="error",
                    repo=ns,
                    entity_id=CONTRACT_FILENAME,
                    message=f"contract TOML parse error: {exc}",
                    remediation=f"Fix syntax errors in {CONTRACT_FILENAME}.",
                    owner_altitude="board",
                ))

        resolved_key, _ = resolve_chair_key(key_bytes=key_bytes, key_file=key_file, repo_root=repo_root)

        procs = graph.nodes_for_ns(ns, kind="process")
        guards = graph.nodes_for_ns(ns, kind="guard")
        proc_ids = {p.id for p in procs}
        guard_ids = {g.id for g in guards}

        # 1. Process -> Contract checks + advisory outbound-leak heuristic
        for proc in procs:
            if proc.state not in ("active", "shadow", "crystallizing"):
                continue
            ea = str(proc.fields.get("external_action_clause", "")).strip()
            lane = str(proc.fields.get("lane", "")).strip().lower()
            entry = str(proc.fields.get("entry", "")).strip()

            if ea and ea != "internal":
                if contract is None:
                    findings.append(ContractAuditFinding(
                        code="GAP_CONTRACT",
                        severity="error",
                        repo=ns,
                        entity_id=proc.qid,
                        message=f"active process {proc.id} references {ea} but {CONTRACT_FILENAME} is missing/unreadable",
                        remediation=f"Create and Chair-sign clause {ea} in {CONTRACT_FILENAME}.",
                        owner_altitude="board",
                    ))
                    continue
                if str(contract.get("contract_status", "draft")).strip() != "active":
                    findings.append(ContractAuditFinding(
                        code="GAP_CONTRACT",
                        severity="error",
                        repo=ns,
                        entity_id=proc.qid,
                        message=f"process {proc.id} references {ea} but contract_status={contract.get('contract_status')!r}",
                        remediation=f"Activate {CONTRACT_FILENAME} and sign clause {ea}.",
                        owner_altitude="board",
                    ))
                clause = find_clause(contract, clause_id=ea)
                if clause is None:
                    findings.append(ContractAuditFinding(
                        code="GAP_CONTRACT",
                        severity="error",
                        repo=ns,
                        entity_id=proc.qid,
                        message=f"process {proc.id} references missing clause {ea}",
                        remediation=f"Add and sign [[clauses]] id={ea!r} in {CONTRACT_FILENAME}.",
                        owner_altitude="board",
                    ))
                    continue
                c_status = str(clause.get("status", "draft")).strip()
                exp_raw = str(clause.get("expires_at", "")).strip()
                exp = _parse_iso(exp_raw) if exp_raw else None
                if c_status != "active" or (exp_raw and (exp is None or exp <= now)):
                    findings.append(ContractAuditFinding(
                        code="GAP_CONTRACT",
                        severity="error",
                        repo=ns,
                        entity_id=f"{ns}:{ea}",
                        message=f"clause {ea} for {proc.id} is {c_status!r} or expired ({exp_raw or 'none'})",
                        remediation=f"Re-sign clause {ea} (`holon permit sign --venture {repo_name} --clause {ea}`).",
                        owner_altitude="board",
                    ))
                sig = str(clause.get("signature", "")).strip()
                if not sig:
                    findings.append(ContractAuditFinding(
                        code="GAP_CONTRACT",
                        severity="error",
                        repo=ns,
                        entity_id=f"{ns}:{ea}",
                        message=f"clause {ea} for {proc.id} is unsigned",
                        remediation=f"Sign clause {ea} with Chair key.",
                        owner_altitude="board",
                    ))
                elif resolved_key is not None and not verify_clause_signature(repo_name, clause, resolved_key):
                    findings.append(ContractAuditFinding(
                        code="GAP_CONTRACT",
                        severity="error",
                        repo=ns,
                        entity_id=f"{ns}:{ea}",
                        message=f"clause {ea} for {proc.id} has an invalid HMAC signature",
                        remediation=f"Investigate tampering and re-sign clause {ea}.",
                        owner_altitude="board",
                    ))
                expected_sha = str(clause.get("entry_sha256", "")).strip().lower()
                if entry and expected_sha:
                    try:
                        actual_sha = compute_entry_sha256(repo_root, entry)
                    except (ValueError, FileNotFoundError) as exc:
                        findings.append(ContractAuditFinding(
                            code="GAP_CONTRACT",
                            severity="error",
                            repo=ns,
                            entity_id=f"{ns}:{ea}",
                            message=f"clause {ea} entry {entry!r} unreadable: {exc}",
                            remediation=f"Restore {entry} inside {repo_root} or update clause {ea}.",
                            owner_altitude="board",
                        ))
                    else:
                        if not hmac.compare_digest(expected_sha, actual_sha):
                            findings.append(ContractAuditFinding(
                                code="GAP_CONTRACT",
                                severity="error",
                                repo=ns,
                                entity_id=f"{ns}:{ea}",
                                message=f"clause {ea} entry_sha256 drifted for {entry} (signed={expected_sha[:12]} live={actual_sha[:12]})",
                                remediation=f"Audit changes to {entry} and re-sign clause {ea}.",
                                owner_altitude="board",
                            ))

            # Advisory outbound-leak heuristic for internal script/hybrid entries
            if ea == "internal" and lane in ("script", "hybrid") and entry:
                try:
                    entry_path = (repo_root / entry).resolve()
                    entry_path.relative_to(repo_root.resolve())
                    if entry_path.is_file():
                        src = entry_path.read_text(encoding="utf-8", errors="ignore")
                        m = _OUTBOUND_PRIMITIVE_RE.search(src)
                        if m:
                            findings.append(ContractAuditFinding(
                                code="GAP_OUTBOUND_HEURISTIC",
                                severity="warning",
                                repo=ns,
                                entity_id=proc.qid,
                                message=(
                                    f"internal {lane} process {proc.id} ({entry}) contains outbound "
                                    f"primitive {m.group(0).strip()!r}"
                                ),
                                remediation=(
                                    f"Confirm whether {entry} triggers external effects; if so, bind "
                                    "an EA-* clause instead of external_action_clause='internal'."
                                ),
                                owner_altitude="hod",
                            ))
                except (ValueError, OSError):
                    pass

        # 2. Contract -> Graph stale & spend-policy checks
        if contract is not None:
            repo_cap = float(contract.get("max_spend_usd", 0.0))
            clauses = [c for c in (contract.get("clauses") or []) if isinstance(c, dict)]
            if repo_cap > 0.0 and not any(bool(c.get("spend_override_approved", False)) for c in clauses):
                findings.append(ContractAuditFinding(
                    code="GAP_SPEND_POLICY",
                    severity="error",
                    repo=ns,
                    entity_id=CONTRACT_FILENAME,
                    message=f"repo max_spend_usd={repo_cap:.2f} > 0 without any signed spend_override_approved clause",
                    remediation="Reset max_spend_usd = 0.0 or record a Board-signed spend override.",
                    owner_altitude="board",
                ))
            for clause in clauses:
                cid = str(clause.get("id", "")).strip() or "<unnamed>"
                c_cap = float(clause.get("max_spend_usd", 0.0))
                if c_cap > 0.0 and not bool(clause.get("spend_override_approved", False)):
                    findings.append(ContractAuditFinding(
                        code="GAP_SPEND_POLICY",
                        severity="error",
                        repo=ns,
                        entity_id=f"{ns}:{cid}",
                        message=f"clause {cid} max_spend_usd={c_cap:.2f} > 0 without spend_override_approved=true",
                        remediation=f"Set max_spend_usd = 0.0 or sign {cid} with --allow-spend.",
                        owner_altitude="board",
                    ))
                for pid in (clause.get("allowed_processes") or []):
                    pid_s = str(pid).strip()
                    if pid_s and pid_s not in proc_ids:
                        findings.append(ContractAuditFinding(
                            code="GAP_CONTRACT_STALE",
                            severity="warning",
                            repo=ns,
                            entity_id=f"{ns}:{cid}",
                            message=f"clause {cid} references unknown process {pid_s}",
                            remediation=f"Remove {pid_s} from clause {cid} or restore the process spec.",
                            owner_altitude="hod",
                        ))
                for gid in (clause.get("validator_guards") or []):
                    gid_s = str(gid).strip()
                    if gid_s and gid_s not in guard_ids:
                        findings.append(ContractAuditFinding(
                            code="GAP_CONTRACT_STALE",
                            severity="warning",
                            repo=ns,
                            entity_id=f"{ns}:{cid}",
                            message=f"clause {cid} references unknown guard {gid_s}",
                            remediation=f"Add guard {gid_s} or update clause {cid}.validator_guards.",
                            owner_altitude="hod",
                        ))

    return ContractAuditReport(
        home=str(Path(home)),
        repos=sorted(graph.repos.keys()),
        findings=findings,
    )
