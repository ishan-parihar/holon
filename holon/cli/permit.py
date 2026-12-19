"""`holon permit` commands: signed external-action contracts, verification, audit & gate queue.

Thin L4 CLI wiring delegating exclusively to `holon.planes.governance` (L3).
Does not collide with existing `holon contract schemas`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from holon.cli._core import _out, arg, command
from holon.core.topology import TopologyPaths, validate_slug
from holon.planes.governance import (
    CONTRACT_FILENAME,
    audit_workspace_contracts,
    compute_entry_sha256,
    default_gate_db_path,
    dump_contract_toml,
    enqueue_request,
    list_requests,
    load_contract,
    revoke_clause,
    sign_clause,
    verify_external_action,
)
from holon.planes.governance.contracts import _write_atomic, find_clause, resolve_chair_key


def _resolve_repo(home: Path, slug: str) -> tuple[str, Path]:
    s = validate_slug(slug)
    paths = TopologyPaths(home)
    for candidate in (paths.venture(s), paths.service(s)):
        if candidate.is_dir():
            return s, candidate
    raise ValueError(f"venture or service repo not found for slug {s!r} under {home}")


def _infer_entry_for_process(home: Path, slug: str, process_id: str) -> str | None:
    """Look up `entry` path for `process_id` in the workspace graph (read-only)."""
    from holon.graph import loader
    graph = loader.load_workspace_graph(home, venture=slug)
    for node in graph.entities.values():
        if node.id == process_id and node.kind == "process":
            entry = str(node.fields.get("entry", "")).strip()
            if entry:
                return entry
    return None


@command("permit status", "any",
         "show external-action contract and clause status across workspace repos (read-only)",
         arg("--venture", default=None, help="limit status to one venture/service slug"),
         arg("--all", action="store_true", help="show all venture/service repos"),
         arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
         mutates=False, readonly=True)
def cmd_permit_status(args, k):
    home = Path(k.home.root)
    paths = TopologyPaths(home)
    repos: dict[str, Path] = {}
    if args.venture and not args.all:
        s, p = _resolve_repo(home, args.venture)
        repos[s] = p
    else:
        for ns, p in sorted(paths.all_repos().items()):
            if ns == "holding":
                continue
            repos[ns.split(":", 1)[-1]] = p

    rows: list[dict[str, Any]] = []
    for slug, repo_root in sorted(repos.items()):
        cp = repo_root / CONTRACT_FILENAME
        if not cp.is_file():
            rows.append({"repo": slug, "present": False, "contract_status": "missing",
                         "max_spend_usd": 0.0, "clauses": []})
            continue
        try:
            data = load_contract(cp)
        except Exception as exc:
            rows.append({"repo": slug, "present": True, "contract_status": f"error: {exc}",
                         "max_spend_usd": 0.0, "clauses": []})
            continue
        clause_rows = []
        for c in data.get("clauses") or []:
            if not isinstance(c, dict):
                continue
            clause_rows.append({
                "id": c.get("id", ""),
                "channel": c.get("channel", ""),
                "status": c.get("status", "draft"),
                "max_per_day": c.get("max_per_day", 0),
                "max_spend_usd": c.get("max_spend_usd", 0.0),
                "signed": bool(str(c.get("signature", "")).strip()),
                "expires_at": c.get("expires_at", ""),
            })
        rows.append({
            "repo": slug,
            "present": True,
            "contract_status": data.get("contract_status", "draft"),
            "max_spend_usd": float(data.get("max_spend_usd", 0.0)),
            "clauses": clause_rows,
        })

    payload = {"home": str(home), "repos": rows}
    if args.fmt == "json":
        text = json.dumps(payload, indent=2)
    else:
        lines = [f"home: {home}  repos: {len(rows)}"]
        for r in rows:
            lines.append(f"  {r['repo']}: status={r['contract_status']} max_spend=${r['max_spend_usd']:.2f} "
                         f"clauses={len(r['clauses'])}")
            for c in r["clauses"]:
                sig_tag = "signed" if c["signed"] else "unsigned"
                lines.append(f"    - {c['id']} ch={c['channel']} status={c['status']} "
                             f"{sig_tag} cap={c['max_per_day']}/d")
        text = "\n".join(lines)
    _out(args, payload, text)


@command("permit verify", "any",
         "verify an external action against its signed repo contract (fail-closed dry-run by default)",
         arg("--venture", required=True, help="venture or service slug"),
         arg("--process", dest="process_id", required=True, help="process ID (e.g. P-001)"),
         arg("--channel", required=True, help="external channel name"),
         arg("--clause", dest="clause_id", default=None, help="explicit clause ID (e.g. EA-001)"),
         arg("--entry", dest="entry_rel_path", default=None, help="entry file path relative to repo root"),
         arg("--spend", dest="spend_usd", type=float, default=0.0, help="estimated spend in USD"),
         arg("--guards-json", dest="guards_json", default=None, help="JSON map of guard_id -> bool"),
         arg("--key-file", dest="key_file", default=None, help="Chair HMAC key path (outside repo)"),
         arg("--consume", action="store_true", help="increment daily SQLite rate meter on ALLOW"),
         arg("--enqueue", action="store_true", help="enqueue a deduplicated Board gate request on DENY"),
         mutates=False, readonly=True)
def cmd_permit_verify(args, k):
    home = Path(k.home.root)
    slug, repo_root = _resolve_repo(home, args.venture)
    guards = json.loads(args.guards_json) if args.guards_json else None
    entry = args.entry_rel_path or _infer_entry_for_process(home, slug, args.process_id)
    rate_db = TopologyPaths(home).holding_db if (args.consume or TopologyPaths(home).holding_db.is_file()) else None
    decision = verify_external_action(
        repo_root,
        process_id=args.process_id,
        channel=args.channel,
        entry_rel_path=entry,
        clause_id=args.clause_id,
        spend_usd=args.spend_usd,
        guard_results=guards,
        key_file=args.key_file,
        rate_db_path=rate_db,
        consume=bool(args.consume),
    )
    payload = decision.to_dict()
    if not decision.allowed and args.enqueue:
        gate_db = default_gate_db_path(home)
        req = enqueue_request(
            gate_db,
            repo=slug,
            action_kind="process.execute_external",
            target_id=decision.clause_id or args.channel,
            process_id=args.process_id,
            reason_code=decision.code,
            summary=decision.reason,
            evidence={"channel": args.channel, "spend_usd": args.spend_usd},
            requested_by=str(getattr(getattr(args, "principal", None), "actor", "cli")),
        )
        payload["gate_request_id"] = req["id"]
        payload["hit_count"] = req["hit_count"]
    verdict = "ALLOW" if decision.allowed else f"DENY: {decision.code}"
    text = f"{verdict} ({slug} {args.process_id} {args.channel}): {decision.reason}"
    if decision.remediation:
        text += f"\n  remediation: {decision.remediation}"
    _out(args, payload, text)
    if not decision.allowed:
        raise SystemExit(1)


@command("permit audit", "any",
         "cross-audit active processes against external_actions.contract.toml (read-only)",
         arg("--venture", default=None, help="limit audit to one venture/service slug"),
         arg("--all", action="store_true", help="audit all repos across workspace"),
         arg("--key-file", dest="key_file", default=None, help="Chair HMAC key path (outside repo)"),
         arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
         arg("--strict", action="store_true", help="exit non-zero if any error finding exists"),
         mutates=False, readonly=True)
def cmd_permit_audit(args, k):
    home = Path(k.home.root)
    venture = None if args.all else args.venture
    report = audit_workspace_contracts(home, venture=venture, key_file=args.key_file)
    payload = report.to_dict()
    if args.fmt == "json":
        text = json.dumps(payload, indent=2)
    else:
        lines = [
            f"home: {report.home}  repos: {len(report.repos)}",
            f"findings: {report.error_count} error(s), {report.warning_count} warning(s)",
        ]
        for f in report.findings:
            lines.append(f"  [{f.severity.upper()}] {f.code} {f.entity_id} ({f.owner_altitude}): {f.message}")
        text = "\n".join(lines)
    _out(args, payload, text)
    if args.strict and report.error_count > 0:
        raise SystemExit(1)


@command("permit sign", "chair",
         "compute live entry SHA-256 and HMAC-sign an external-action clause (Chair only)",
         arg("--venture", required=True, help="venture or service slug"),
         arg("--clause", dest="clause_id", required=True, help="clause ID (e.g. EA-001)"),
         arg("--entry", dest="entry_rel_path", default=None, help="entry file path relative to repo root"),
         arg("--key-file", dest="key_file", default=None, help="Chair HMAC key path (outside repo)"),
         arg("--allow-spend", action="store_true", help="approve max_spend_usd > 0 override"),
         arg("--expires-at", dest="expires_at", default=None, help="optional ISO-8601 expiry timestamp"))
def cmd_permit_sign(args, k):
    home = Path(k.home.root)
    slug, repo_root = _resolve_repo(home, args.venture)
    contract_path = repo_root / CONTRACT_FILENAME
    contract = load_contract(contract_path)
    clause = find_clause(contract, clause_id=args.clause_id)
    if clause is None:
        raise KeyError(f"clause {args.clause_id!r} not found in {contract_path}")
    max_spend = float(clause.get("max_spend_usd", 0.0))
    if max_spend > 0.0 and not args.allow_spend:
        raise ValueError(
            f"clause {args.clause_id} sets max_spend_usd={max_spend:.2f} > 0; pass --allow-spend to approve",
        )
    key_bytes, key_err = resolve_chair_key(key_file=args.key_file, repo_root=repo_root)
    if key_bytes is None:
        raise PermissionError(f"cannot sign without Chair key: {key_err}")
    entry = args.entry_rel_path
    if not entry:
        procs = [str(p).strip() for p in (clause.get("allowed_processes") or [])]
        if procs:
            entry = _infer_entry_for_process(home, slug, procs[0])
    if entry:
        entry_sha = compute_entry_sha256(repo_root, entry)
    else:
        entry_sha = str(clause.get("entry_sha256", "")).strip().lower()
        if not entry_sha or not re.fullmatch(r"[0-9a-f]{64}", entry_sha):
            raise ValueError("pass --entry <path> to compute live entry_sha256 before signing")

    signed = sign_clause(
        slug,
        clause,
        key_bytes,
        signed_by="chair",
        entry_sha256=entry_sha,
        allow_spend=bool(args.allow_spend) if max_spend > 0.0 else False,
        expires_at=args.expires_at,
        status="active",
    )
    clauses = contract.get("clauses") or []
    for i, c in enumerate(clauses):
        if isinstance(c, dict) and str(c.get("id", "")).strip() == args.clause_id:
            clauses[i] = signed
            break
    contract["repo"] = slug
    contract["contract_status"] = "active"
    _write_atomic(contract_path, dump_contract_toml(contract))
    payload = {
        "repo": slug,
        "clause_id": args.clause_id,
        "status": "active",
        "entry_sha256": entry_sha,
        "spend_override_approved": bool(signed.get("spend_override_approved", False)),
        "contract_path": str(contract_path),
    }
    _out(args, payload, f"signed {slug}:{args.clause_id} (entry_sha256={entry_sha[:12]}) -> {contract_path}")


@command("permit revoke", "chair",
         "emergency kill-switch: revoke an external-action clause immediately",
         arg("--venture", required=True, help="venture or service slug"),
         arg("--clause", dest="clause_id", required=True, help="clause ID (e.g. EA-001)"),
         arg("--reason", required=True, help="reason for revocation"))
def cmd_permit_revoke(args, k):
    home = Path(k.home.root)
    slug, repo_root = _resolve_repo(home, args.venture)
    updated = revoke_clause(repo_root, args.clause_id, args.reason, actor_altitude="chair")
    payload = {"repo": slug, "clause_id": args.clause_id, "status": updated["status"],
               "revoke_reason": updated["revoke_reason"], "revoked_at": updated["revoked_at"]}
    _out(args, payload, f"revoked {slug}:{args.clause_id}: {updated['revoke_reason']}")


@command("permit queue", "any",
         "list deduplicated Board gate requests (read-only)",
         arg("--status", choices=("pending", "all"), default="pending", help="filter by status"),
         arg("--format", dest="fmt", choices=("text", "json"), default="text", help="output format"),
         mutates=False, readonly=True)
def cmd_permit_queue(args, k):
    home = Path(k.home.root)
    db_path = default_gate_db_path(home)
    rows = list_requests(db_path, status=args.status, readonly=True)
    payload = {"db_path": str(db_path), "status": args.status, "count": len(rows), "requests": rows}
    if args.fmt == "json":
        text = json.dumps(payload, indent=2)
    else:
        lines = [f"board_gate_requests ({args.status}): {len(rows)}"]
        for r in rows:
            lines.append(f"  {r['id']} [{r['status']}] x{r['hit_count']} {r['repo']} "
                         f"{r['process_id']} {r['reason_code']}: {r['summary']}")
        text = "\n".join(lines)
    _out(args, payload, text)
