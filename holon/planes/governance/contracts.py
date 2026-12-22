"""Signed, fail-closed external-action contracts (`external_actions.contract.toml`).

Layer: L3 (`holon.planes.governance.contracts`, stdlib-only + `holon.core.db`).

Enforces HMAC-SHA256 signatures over canonical clause digests, constant-time
verification, entry-file SHA-256 drift detection, required validator guards,
zero-spend constitutional caps, and atomic SQLite daily rate limiting.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import tomllib
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from holon.core.db import BUSY_TIMEOUT_MS, apply_pragmas
from holon.core.secrets import is_sensitive_path

CONTRACT_FILENAME = "external_actions.contract.toml"
SCHEMA_VERSION = 1

DEFAULT_CHAIR_KEY_FILE = Path("~/.config/holon/chair.key")

ALLOW = "ALLOW"
DENY_FINANCIAL_SPEND_BLOCKED = "FINANCIAL_SPEND_BLOCKED"
DENY_CONTRACT_MISSING_OR_INACTIVE = "CONTRACT_MISSING_OR_INACTIVE"
DENY_CLAUSE_UNAPPROVED_OR_EXPIRED = "CLAUSE_UNAPPROVED_OR_EXPIRED"
DENY_INVALID_SIGNATURE = "INVALID_SIGNATURE"
DENY_SCOPE_MISMATCH = "SCOPE_MISMATCH"
DENY_PIPELINE_HASH_DRIFT = "PIPELINE_HASH_DRIFT"
DENY_GUARD_FAILED_OR_MISSING = "GUARD_FAILED_OR_MISSING"
DENY_RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"

PIN_UNPINNED_ENTRY = "UNPINNED_ENTRY"
PIN_ENTRY_HASH_DRIFT = "ENTRY_HASH_DRIFT"

CONTRACT_STATUSES = ("draft", "active", "suspended")
CLAUSE_STATUSES = ("draft", "active", "revoked", "expired")

_USAGE_SCHEMA = """
CREATE TABLE IF NOT EXISTS external_action_usage (
    repo TEXT NOT NULL,
    clause_id TEXT NOT NULL,
    day_utc TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (repo, clause_id, day_utc)
);
"""


@dataclass(frozen=True)
class PermitDecision:
    """Result of evaluating one external action against its repo contract."""

    allowed: bool
    code: str
    reason: str
    remediation: str
    repo: str
    clause_id: str | None = None
    process_id: str | None = None
    channel: str | None = None
    spend_usd: float = 0.0
    remaining_today: int | None = None
    entry_sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _utc_now(now_dt: datetime | None = None) -> datetime:
    if now_dt is None:
        return datetime.now(timezone.utc)
    if now_dt.tzinfo is None:
        return now_dt.replace(tzinfo=timezone.utc)
    return now_dt.astimezone(timezone.utc)


def _iso_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(raw: str) -> datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_inside(candidate: Path, root: Path) -> bool:
    try:
        candidate.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def resolve_chair_key(
    *,
    key_bytes: bytes | None = None,
    key_file: Path | str | None = None,
    repo_root: Path | None = None,
) -> tuple[bytes | None, str | None]:
    """Resolve the Chair HMAC signing key strictly outside `repo_root`.

    Returns `(key_bytes, error_reason)`. Never returns key material in errors.
    """
    if key_bytes is not None:
        raw = bytes(key_bytes).strip()
        return (raw, None) if raw else (None, "empty signing key")

    explicit_env_key = os.environ.get("HOLON_CHAIR_KEY")
    if key_file is None and explicit_env_key:
        raw = explicit_env_key.encode("utf-8").strip()
        return (raw, None) if raw else (None, "empty HOLON_CHAIR_KEY")

    if key_file is not None:
        candidate = Path(key_file).expanduser()
    elif os.environ.get("HOLON_CHAIR_KEY_FILE"):
        candidate = Path(os.environ["HOLON_CHAIR_KEY_FILE"]).expanduser()
    else:
        candidate = DEFAULT_CHAIR_KEY_FILE.expanduser()

    if repo_root is not None and _is_inside(candidate, Path(repo_root)):
        return None, "signing key path must reside outside the venture repository"

    try:
        if not candidate.is_file():
            return None, f"signing key file not found: {candidate}"
        raw = candidate.read_bytes().strip()
    except OSError as exc:
        return None, f"signing key unreadable: {exc}"

    if not raw:
        return None, f"signing key file is empty: {candidate}"
    return raw, None


def clause_entry_path(clause: dict[str, Any]) -> str:
    """Return the clause's declared repo-relative entry path (`entry`, legacy `entry_path`/`entrypoint`)."""
    for key in ("entry", "entry_path", "entrypoint"):
        val = str(clause.get(key, "") or "").strip()
        if val:
            return val
    return ""


def _canonical_clause_payload(repo: str, clause: dict[str, Any]) -> dict[str, Any]:
    allowed_procs = sorted({str(p).strip() for p in (clause.get("allowed_processes") or []) if str(p).strip()})
    guards = sorted({str(g).strip() for g in (clause.get("validator_guards") or []) if str(g).strip()})
    return {
        "schema_version": SCHEMA_VERSION,
        "repo": str(repo).strip(),
        "id": str(clause.get("id", "")).strip(),
        "name": str(clause.get("name", "")).strip(),
        "channel": str(clause.get("channel", "")).strip(),
        "allowed_processes": allowed_procs,
        "entry": clause_entry_path(clause),
        "entry_sha256": str(clause.get("entry_sha256", "")).strip().lower(),
        "max_per_day": int(clause.get("max_per_day", 0)),
        "max_spend_usd": float(clause.get("max_spend_usd", 0.0)),
        "validator_guards": guards,
        "rollback_or_kill_switch": str(clause.get("rollback_or_kill_switch", "revoke")).strip(),
        "status": str(clause.get("status", "draft")).strip(),
        "signed_by": str(clause.get("signed_by", "")).strip(),
        "signed_at": str(clause.get("signed_at", "")).strip(),
        "expires_at": str(clause.get("expires_at", "")).strip(),
        "spend_override_approved": bool(clause.get("spend_override_approved", False)),
    }


def canonical_clause_digest(repo: str, clause: dict[str, Any]) -> str:
    """Return deterministic SHA-256 hex digest over all semantic clause fields."""
    payload = _canonical_clause_payload(repo, clause)
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _hmac_hex(key_bytes: bytes, digest_hex: str) -> str:
    return hmac.new(key_bytes, digest_hex.encode("ascii"), hashlib.sha256).hexdigest()


def sign_clause(
    repo: str,
    clause: dict[str, Any],
    key_bytes: bytes,
    *,
    signed_by: str = "chair",
    signed_at: str | None = None,
    entry_sha256: str | None = None,
    allow_spend: bool | None = None,
    expires_at: str | None = None,
    status: str = "active",
) -> dict[str, Any]:
    """Return a copy of `clause` stamped and signed with HMAC-SHA256."""
    raw_key = bytes(key_bytes).strip()
    if not raw_key:
        raise ValueError("signing key must be non-empty")
    updated = dict(clause)
    updated["status"] = status
    updated["signed_by"] = signed_by
    updated["signed_at"] = signed_at or _iso_utc(_utc_now())
    if entry_sha256 is not None:
        updated["entry_sha256"] = str(entry_sha256).strip().lower()
    if expires_at is not None:
        updated["expires_at"] = str(expires_at).strip()
    if allow_spend is not None:
        updated["spend_override_approved"] = bool(allow_spend)
    elif float(updated.get("max_spend_usd", 0.0)) <= 0.0:
        updated["spend_override_approved"] = False
    updated["signature"] = _hmac_hex(raw_key, canonical_clause_digest(repo, updated))
    return updated


def verify_clause_signature(repo: str, clause: dict[str, Any], key_bytes: bytes | None) -> bool:
    """Verify a clause's HMAC-SHA256 signature in constant time (fail closed)."""
    if not key_bytes or not isinstance(clause, dict):
        return False
    raw_key = bytes(key_bytes).strip()
    if not raw_key:
        return False
    sig = clause.get("signature")
    if not isinstance(sig, str):
        return False
    sig_clean = sig.strip().lower()
    if not sig_clean:
        return False
    expected = _hmac_hex(raw_key, canonical_clause_digest(repo, clause))
    return hmac.compare_digest(expected, sig_clean)


def compute_entry_sha256(repo_root: Path | str, entry_rel_path: str) -> str:
    """Compute SHA-256 of an entry file strictly contained inside `repo_root`."""
    rel = str(entry_rel_path or "").strip()
    if not rel:
        raise ValueError("entry path is empty")
    rel_path = Path(rel)
    if rel_path.is_absolute() or ".." in rel_path.parts:
        raise ValueError(f"path traversal rejected in entry path: {entry_rel_path!r}")
    root = Path(repo_root).resolve()
    target = (root / rel_path).resolve()
    if not _is_inside(target, root):
        raise ValueError(f"entry path escapes repository root: {entry_rel_path!r}")
    if not target.is_file():
        raise FileNotFoundError(f"entry file not found: {entry_rel_path}")
    h = hashlib.sha256()
    with target.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_entry_rel_path(repo_root: Path | str, entry_rel_path: str) -> str:
    """Validate a clause `entry` path: repo-relative, no traversal, not sensitive, file exists.

    Returns the cleaned relative path. Raises `ValueError`/`FileNotFoundError` (fail closed).
    """
    rel = str(entry_rel_path or "").strip()
    if not rel:
        raise ValueError("entry path is empty")
    rel_path = Path(rel)
    if rel_path.is_absolute() or ".." in rel_path.parts:
        raise ValueError(f"path traversal rejected in entry path: {entry_rel_path!r}")
    hit, reason = is_sensitive_path(rel)
    if hit:
        raise ValueError(f"sensitive entry path refused: {rel!r} ({reason})")
    compute_entry_sha256(repo_root, rel)  # containment + existence, fail closed
    return rel


@dataclass(frozen=True)
class EntryPinFinding:
    """One entry-pinning finding (`UNPINNED_ENTRY` / `ENTRY_HASH_DRIFT`)."""

    code: str
    severity: str        # error | warning
    repo: str
    clause_id: str
    entry: str
    message: str
    remediation: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def audit_entry_pins(
    contract: dict[str, Any],
    repo_root: Path | str,
    *,
    repo_name: str = "",
    entry_fallbacks: dict[str, str] | None = None,
) -> list[EntryPinFinding]:
    """Audit every non-internal clause's `entry`/`entry_sha256` pin against live disk bytes.

    `UNPINNED_ENTRY` = draft warning / active-signed error. `ENTRY_HASH_DRIFT` = hard error on
    active or signed clauses, warning on unsigned drafts. `channel == "internal"` clauses are
    exempt (they pin no external entrypoint).
    """
    findings: list[EntryPinFinding] = []
    root = Path(repo_root)
    fallbacks = entry_fallbacks or {}
    for clause in contract.get("clauses") or []:
        if not isinstance(clause, dict):
            continue
        status = str(clause.get("status", "draft")).strip()
        if status in ("revoked", "expired"):
            continue
        if str(clause.get("channel", "")).strip() == "internal":
            continue
        if str(clause.get("entry_status", "")).strip() == "missing_script":
            continue  # honestly declared: no posting script exists yet (draft-only)
        cid = str(clause.get("id", "")).strip() or "<unnamed>"
        signed = bool(str(clause.get("signature", "") or "").strip())
        hard = status == "active" or signed
        entry = clause_entry_path(clause) or str(fallbacks.get(cid, "")).strip()
        pinned = str(clause.get("entry_sha256", "") or "").strip().lower()

        def _finding(code: str, message: str) -> EntryPinFinding:
            return EntryPinFinding(
                code=code,
                severity="error" if hard else "warning",
                repo=repo_name,
                clause_id=cid,
                entry=entry,
                message=message,
                remediation=(
                    f"Run `holon permit verify --pin --repo {repo_name or '<slug>'}` to pin draft "
                    f"clauses, then Chair-sign via `holon permit sign --venture {repo_name or '<slug>'} "
                    f"--clause {cid}`."
                ),
            )

        if not entry or not pinned:
            findings.append(_finding(
                PIN_UNPINNED_ENTRY,
                f"clause {cid} has {'no declared entry' if not entry else 'blank entry_sha256'} "
                f"(entry={entry or 'none'!r}, pinned={pinned[:12] or 'none'})",
            ))
            continue
        try:
            live = compute_entry_sha256(root, entry)
        except (ValueError, FileNotFoundError) as exc:
            findings.append(_finding(
                PIN_ENTRY_HASH_DRIFT,
                f"clause {cid} entry {entry!r} unreadable or unsafe: {exc}",
            ))
            continue
        if not hmac.compare_digest(pinned, live):
            findings.append(_finding(
                PIN_ENTRY_HASH_DRIFT,
                f"clause {cid} entry_sha256 drifted for {entry}: pinned={pinned[:12]} live={live[:12]}",
            ))
    return findings


def pin_draft_entry_hashes(contract: dict[str, Any], repo_root: Path | str) -> list[str]:
    """Fill `entry_sha256` from live disk bytes on unsigned draft clauses only.

    Never modifies `status`, `signed_by`, `signed_at`, `expires_at`, or `signature`.
    Returns the ids of clauses whose pin was written.
    """
    updated: list[str] = []
    root = Path(repo_root)
    for clause in contract.get("clauses") or []:
        if not isinstance(clause, dict):
            continue
        if str(clause.get("status", "")).strip() != "draft":
            continue
        if str(clause.get("signature", "") or "").strip():
            continue
        if str(clause.get("channel", "")).strip() == "internal":
            continue
        entry = clause_entry_path(clause)
        if not entry:
            continue
        try:
            live = compute_entry_sha256(root, entry)
        except (ValueError, FileNotFoundError):
            continue
        if str(clause.get("entry_sha256", "") or "").strip().lower() != live:
            clause["entry_sha256"] = live
            updated.append(str(clause.get("id", "")).strip())
    return updated


def load_contract(contract_path: Path | str) -> dict[str, Any]:
    """Load and parse an `external_actions.contract.toml` file."""
    path = Path(contract_path)
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _toml_val(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_val(v) for v in value) + "]"
    return json.dumps(str(value), ensure_ascii=False)


def dump_contract_toml(contract: dict[str, Any]) -> str:
    """Serialize a v1 external-action contract dict to clean TOML (stdlib-only)."""
    lines = [
        f"schema_version = {int(contract.get('schema_version', SCHEMA_VERSION))}",
        f"repo = {_toml_val(contract.get('repo', ''))}",
        f"max_spend_usd = {_toml_val(float(contract.get('max_spend_usd', 0.0)))}",
        f"contract_status = {_toml_val(contract.get('contract_status', 'draft'))}",
    ]
    for clause in contract.get("clauses") or []:
        lines.append("")
        lines.append("[[clauses]]")
        ordered_keys = (
            "id", "name", "channel", "allowed_processes", "entry", "entry_sha256",
            "max_per_day", "max_spend_usd", "validator_guards",
            "rollback_or_kill_switch", "status", "signed_by", "signed_at",
            "expires_at", "spend_override_approved", "signature",
        )
        for k in ordered_keys:
            if k in clause:
                lines.append(f"{k} = {_toml_val(clause[k])}")
        for k in sorted(clause):
            if k not in ordered_keys:
                lines.append(f"{k} = {_toml_val(clause[k])}")
    return "\n".join(lines) + "\n"


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _open_rate_db(rate_db_path: Path, *, readonly: bool = False) -> sqlite3.Connection:
    if readonly:
        conn = sqlite3.connect(
            f"file:{rate_db_path.resolve()}?mode=ro",
            uri=True,
            timeout=BUSY_TIMEOUT_MS / 1000,
            isolation_level=None,
        )
    else:
        rate_db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            rate_db_path,
            timeout=BUSY_TIMEOUT_MS / 1000,
            isolation_level=None,
        )
    apply_pragmas(conn, readonly=readonly)
    if not readonly:
        conn.execute(_USAGE_SCHEMA)
    return conn


def _check_and_increment_rate(
    rate_db_path: Path,
    repo: str,
    clause_id: str,
    max_per_day: int,
    day_utc: str,
    *,
    consume: bool,
) -> tuple[bool, int]:
    """Check daily limit and optionally increment atomically. Returns `(ok, remaining)`."""
    if max_per_day <= 0:
        return False, 0
    if not consume:
        if not rate_db_path.is_file():
            return True, max_per_day
        conn = _open_rate_db(rate_db_path, readonly=True)
        try:
            row = conn.execute(
                "SELECT count FROM external_action_usage WHERE repo=? AND clause_id=? AND day_utc=?",
                (repo, clause_id, day_utc),
            ).fetchone()
            used = int(row[0]) if row else 0
            return used < max_per_day, max(0, max_per_day - used)
        except sqlite3.OperationalError:
            return True, max_per_day
        finally:
            conn.close()

    conn = _open_rate_db(rate_db_path, readonly=False)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT count FROM external_action_usage WHERE repo=? AND clause_id=? AND day_utc=?",
            (repo, clause_id, day_utc),
        ).fetchone()
        used = int(row[0]) if row else 0
        if used + 1 > max_per_day:
            conn.execute("ROLLBACK")
            return False, 0
        new_count = used + 1
        conn.execute(
            "INSERT INTO external_action_usage(repo, clause_id, day_utc, count, updated_at) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(repo, clause_id, day_utc) DO UPDATE SET "
            "count=excluded.count, updated_at=excluded.updated_at",
            (repo, clause_id, day_utc, new_count, _iso_utc(_utc_now())),
        )
        conn.execute("COMMIT")
        return True, max(0, max_per_day - new_count)
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def find_clause(
    contract: dict[str, Any],
    *,
    clause_id: str | None = None,
    process_id: str | None = None,
    channel: str | None = None,
) -> dict[str, Any] | None:
    """Find a matching clause by explicit `clause_id`, or by `(process_id, channel)`."""
    clauses = contract.get("clauses") or []
    if clause_id:
        for c in clauses:
            if isinstance(c, dict) and str(c.get("id", "")).strip() == clause_id:
                return c
        return None
    for c in clauses:
        if not isinstance(c, dict):
            continue
        procs = [str(p).strip() for p in (c.get("allowed_processes") or [])]
        if channel and str(c.get("channel", "")).strip() != channel:
            continue
        if process_id and process_id not in procs:
            continue
        return c
    return None


def verify_external_action(
    repo_root: Path | str,
    *,
    process_id: str,
    channel: str,
    entry_rel_path: str | None = None,
    clause_id: str | None = None,
    spend_usd: float = 0.0,
    guard_results: dict[str, bool] | None = None,
    key_bytes: bytes | None = None,
    key_file: Path | str | None = None,
    rate_db_path: Path | str | None = None,
    consume: bool = True,
    now_dt: datetime | None = None,
) -> PermitDecision:
    """Fail-closed verifier checking all 8 security gates in strict order."""
    root = Path(repo_root)
    now = _utc_now(now_dt)
    spend = float(spend_usd or 0.0)
    contract_path = root / CONTRACT_FILENAME
    repo_name = root.name

    def _deny(code: str, reason: str, remediation: str, cid: str | None = clause_id,
              sha: str | None = None) -> PermitDecision:
        return PermitDecision(
            allowed=False,
            code=code,
            reason=reason,
            remediation=remediation,
            repo=repo_name,
            clause_id=cid,
            process_id=process_id,
            channel=channel,
            spend_usd=spend,
            entry_sha256=sha,
        )

    # Attempt read first so spend check can inspect declared override/caps while still failing closed.
    contract: dict[str, Any] | None = None
    load_error: str | None = None
    if contract_path.is_file():
        try:
            contract = load_contract(contract_path)
            if isinstance(contract.get("repo"), str) and contract["repo"].strip():
                repo_name = contract["repo"].strip()
        except Exception as exc:
            load_error = f"unreadable contract: {exc}"
    else:
        load_error = f"contract file missing: {CONTRACT_FILENAME}"

    clause = find_clause(contract, clause_id=clause_id, process_id=process_id, channel=channel) if contract else None
    cid = str(clause.get("id", "")).strip() if clause else clause_id

    # Gate 1: Constitutional zero-spend cap
    if spend < 0.0:
        return _deny(
            DENY_FINANCIAL_SPEND_BLOCKED,
            f"negative spend_usd ({spend}) is invalid",
            "Pass a non-negative spend_usd value.",
            cid,
        )
    if spend > 0.0:
        repo_cap = float((contract or {}).get("max_spend_usd", 0.0))
        clause_cap = float((clause or {}).get("max_spend_usd", 0.0))
        override = bool((clause or {}).get("spend_override_approved", False))
        if not override or spend > repo_cap or spend > clause_cap:
            return _deny(
                DENY_FINANCIAL_SPEND_BLOCKED,
                f"spend ${spend:.2f} blocked (repo_cap=${repo_cap:.2f}, clause_cap=${clause_cap:.2f}, override={override})",
                "Board/Chair must sign clause with --allow-spend and raise max_spend_usd caps.",
                cid,
            )

    # Gate 2: Contract exists, readable, active
    if load_error is not None or contract is None:
        return _deny(
            DENY_CONTRACT_MISSING_OR_INACTIVE,
            load_error or "contract missing",
            f"Create and activate {CONTRACT_FILENAME} with schema_version=1 and contract_status='active'.",
            cid,
        )
    if str(contract.get("contract_status", "draft")).strip() != "active":
        return _deny(
            DENY_CONTRACT_MISSING_OR_INACTIVE,
            f"contract_status is {contract.get('contract_status')!r}, not 'active'",
            f"Review and set contract_status='active' in {CONTRACT_FILENAME}.",
            cid,
        )

    # Gate 3: Clause exists, active, not expired
    if clause is None:
        return _deny(
            DENY_CLAUSE_UNAPPROVED_OR_EXPIRED,
            f"no clause found for clause_id={clause_id!r}, process={process_id!r}, channel={channel!r}",
            "Draft and Chair-sign an [[clauses]] entry covering this process and channel.",
            cid,
        )
    c_status = str(clause.get("status", "draft")).strip()
    if c_status != "active":
        return _deny(
            DENY_CLAUSE_UNAPPROVED_OR_EXPIRED,
            f"clause {cid} status is {c_status!r}, not 'active'",
            f"Obtain Chair signature (`holon permit sign --venture {repo_name} --clause {cid}`).",
            cid,
        )
    expires_raw = str(clause.get("expires_at", "")).strip()
    if expires_raw:
        exp = _parse_iso(expires_raw)
        if exp is None or exp <= now:
            return _deny(
                DENY_CLAUSE_UNAPPROVED_OR_EXPIRED,
                f"clause {cid} expired or has invalid expires_at={expires_raw!r}",
                f"Renew and re-sign clause {cid}.",
                cid,
            )

    # Gate 4: Signing key present (outside repo) & valid HMAC signature
    resolved_key, key_err = resolve_chair_key(key_bytes=key_bytes, key_file=key_file, repo_root=root)
    if resolved_key is None:
        return _deny(
            DENY_INVALID_SIGNATURE,
            f"missing or invalid signing key ({key_err})",
            "Provide a Chair signing key outside the venture repo (e.g. ~/.config/holon/chair.key).",
            cid,
        )
    if not verify_clause_signature(repo_name, clause, resolved_key):
        return _deny(
            DENY_INVALID_SIGNATURE,
            f"HMAC-SHA256 signature verification failed for clause {cid}",
            f"Re-sign clause {cid} with the Chair key (`holon permit sign --venture {repo_name} --clause {cid}`).",
            cid,
        )

    # Gate 5: Scope match (channel & allowed_processes)
    clause_channel = str(clause.get("channel", "")).strip()
    allowed_procs = [str(p).strip() for p in (clause.get("allowed_processes") or [])]
    if clause_channel != channel or process_id not in allowed_procs:
        return _deny(
            DENY_SCOPE_MISMATCH,
            f"clause {cid} allows channel={clause_channel!r} processes={allowed_procs}, got channel={channel!r} process={process_id!r}",
            "Update clause scope and obtain a fresh Chair signature.",
            cid,
        )

    # Gate 6: Entry script/spec SHA-256 drift detection (with traversal protection)
    expected_sha = str(clause.get("entry_sha256", "")).strip().lower()
    if not expected_sha:
        return _deny(
            DENY_PIPELINE_HASH_DRIFT,
            f"clause {cid} has empty entry_sha256",
            "Re-sign clause with the live entry file SHA-256.",
            cid,
        )
    declared_entry = clause_entry_path(clause)
    if declared_entry and entry_rel_path:
        if Path(entry_rel_path).as_posix() != Path(declared_entry).as_posix():
            return _deny(
                DENY_SCOPE_MISMATCH,
                f"entry_rel_path {entry_rel_path!r} does not match clause {cid} entry {declared_entry!r}",
                "Verify against the entry path declared and signed on the clause.",
                cid,
            )
    target_entry = entry_rel_path or declared_entry
    if not target_entry:
        return _deny(
            DENY_PIPELINE_HASH_DRIFT,
            "entry_rel_path is required to verify entry_sha256",
            "Supply the entry file path relative to the repo root.",
            cid,
        )
    try:
        actual_sha = compute_entry_sha256(root, target_entry)
    except (ValueError, FileNotFoundError) as exc:
        return _deny(
            DENY_PIPELINE_HASH_DRIFT,
            f"entry verification failed: {exc}",
            "Ensure entry_rel_path stays within the repo and points to an existing file.",
            cid,
        )
    if not hmac.compare_digest(expected_sha, actual_sha):
        return _deny(
            DENY_PIPELINE_HASH_DRIFT,
            f"entry_sha256 drifted for {target_entry}: expected {expected_sha[:12]}, got {actual_sha[:12]}",
            f"Review diff and re-sign clause {cid} if the change is approved.",
            cid,
            sha=actual_sha,
        )

    # Gate 7: Required validator guards (missing result fails closed)
    req_guards = [str(g).strip() for g in (clause.get("validator_guards") or []) if str(g).strip()]
    if req_guards:
        results = guard_results if isinstance(guard_results, dict) else {}
        failed = [g for g in req_guards if results.get(g) is not True]
        if failed:
            return _deny(
                DENY_GUARD_FAILED_OR_MISSING,
                f"required validator guard(s) missing or failed: {failed}",
                "Run and pass all validator_guards before executing this external action.",
                cid,
                sha=actual_sha,
            )

    # Gate 8: Daily rate limit (atomic SQLite meter)
    max_per_day = int(clause.get("max_per_day", 0))
    day_utc = now.strftime("%Y-%m-%d")
    remaining: int | None = max_per_day
    if rate_db_path is not None:
        ok, remaining = _check_and_increment_rate(
            Path(rate_db_path), repo_name, cid or "", max_per_day, day_utc, consume=consume,
        )
        if not ok:
            return _deny(
                DENY_RATE_LIMIT_EXCEEDED,
                f"clause {cid} daily limit ({max_per_day}/day) exceeded on {day_utc}",
                "Wait until next UTC day or request a Board-signed max_per_day update.",
                cid,
                sha=actual_sha,
            )
    elif max_per_day <= 0:
        return _deny(
            DENY_RATE_LIMIT_EXCEEDED,
            f"clause {cid} has max_per_day={max_per_day}",
            "Set max_per_day >= 1 and re-sign the clause.",
            cid,
            sha=actual_sha,
        )

    return PermitDecision(
        allowed=True,
        code=ALLOW,
        reason=f"clause {cid} verified for {process_id} on {channel}",
        remediation="",
        repo=repo_name,
        clause_id=cid,
        process_id=process_id,
        channel=channel,
        spend_usd=spend,
        remaining_today=remaining,
        entry_sha256=actual_sha,
    )


def revoke_clause(
    repo_root: Path | str,
    clause_id: str,
    reason: str,
    *,
    actor_altitude: str,
    revoked_at: str | None = None,
) -> dict[str, Any]:
    """Emergency kill-switch: revoke a clause (usable by `chair`/`board`/`ceo` only)."""
    alt = str(actor_altitude or "").strip().lower()
    if alt not in ("chair", "board", "ceo"):
        raise PermissionError(f"revoke_clause denied for altitude {actor_altitude!r}; requires chair/board/ceo")
    contract_path = Path(repo_root) / CONTRACT_FILENAME
    contract = load_contract(contract_path)
    target = find_clause(contract, clause_id=clause_id)
    if target is None:
        raise KeyError(f"clause {clause_id!r} not found in {contract_path}")
    stamp = revoked_at or _iso_utc(_utc_now())
    target["status"] = "revoked"
    target["revoked_by"] = alt
    target["revoked_at"] = stamp
    target["revoke_reason"] = str(reason or "").strip() or "emergency revoke"
    _write_atomic(contract_path, dump_contract_toml(contract))
    return dict(target)
