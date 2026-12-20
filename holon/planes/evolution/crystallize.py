"""Agentic -> deterministic crystallization engine backed by SQLite (`WAL + synchronous=FULL`).

Layer: L3 (`holon.planes.evolution.crystallize`).

Tracks candidates from detection through real subprocess golden-fixture replay, shadow
agreement monitoring, HOD/CEO-gated graduation (`lane = "script"`, `fallback_lane = "agent"`),
and clean rollback. Flags Phase 4 `EA-*` permit re-signing whenever an entry script changes.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from holon.core.db import BUSY_TIMEOUT_MS, apply_pragmas, iso
from holon.core.ids import ulid
from holon.core.topology import TopologyPaths, layout_mode

TRIAL_STATUSES: tuple[str, ...] = (
    "detected",
    "drafted",
    "replayed",
    "shadow",
    "graduated",
    "ea_resign_pending",
    "rejected",
    "rolled_back",
)
GRADUATE_ALTITUDES: frozenset[str] = frozenset({"hod", "ceo", "chair", "board"})
COMPARATORS: tuple[str, ...] = ("exact_json", "subset_json", "canonical_text")

# Canonical Evidence-Gated Crystallization lifecycle (Sprint 5 unification).
# The stored `status` column keeps its historical names so existing callers and
# tests stay green; `lifecycle_stage()` maps them onto the canonical names the
# re-architecture documents:
#   candidate -> fixture_replay -> shadow_parity -> promoted_script_lane
#     -> (ea_resign_pending when the entry script feeds a signed EA-* clause)
#     -> rolled_back on parity/SLO regression.
LIFECYCLE_STAGES: tuple[str, ...] = (
    "candidate",
    "fixture_replay",
    "shadow_parity",
    "promoted_script_lane",
    "ea_resign_pending",
    "rolled_back",
)
_STATUS_TO_STAGE: dict[str, str] = {
    "detected": "candidate",
    "drafted": "candidate",
    "replayed": "fixture_replay",
    "shadow": "shadow_parity",
    "graduated": "promoted_script_lane",
    "ea_resign_pending": "ea_resign_pending",
    "rejected": "rolled_back",
    "rolled_back": "rolled_back",
}


def lifecycle_stage(trial: dict[str, Any]) -> str:
    """Map a trial row onto the canonical lifecycle stage name."""
    status = str(trial.get("status", ""))
    if status == "graduated" and trial.get("requires_permit_resign"):
        return "ea_resign_pending"
    return _STATUS_TO_STAGE.get(status, "candidate")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS crystallization_trials (
    id TEXT PRIMARY KEY,
    repo TEXT NOT NULL DEFAULT '',
    process_id TEXT NOT NULL,
    script_path TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'detected',
    match_rate REAL,
    fixtures_total INTEGER NOT NULL DEFAULT 0,
    fixtures_passed INTEGER NOT NULL DEFAULT 0,
    shadow_runs INTEGER NOT NULL DEFAULT 0,
    shadow_agreed INTEGER NOT NULL DEFAULT 0,
    est_tokens_saved_per_wk REAL NOT NULL DEFAULT 0.0,
    est_cost_saved_per_wk_usd REAL NOT NULL DEFAULT 0.0,
    requires_permit_resign INTEGER NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_crystallization_status ON crystallization_trials(status);
"""


@dataclass(frozen=True)
class CrystallizationPolicy:
    min_runs: int = 10
    min_pass_rate: float = 0.90
    min_avg_tokens_in: float = 5000.0
    max_output_variance: float = 0.25
    min_fixtures: int = 5
    min_replay_match: float = 1.0
    shadow_min_runs: int = 5
    shadow_min_agreement: float = 1.0


@dataclass(frozen=True)
class EquivalenceReport:
    passed: bool
    match_rate: float
    fixtures_total: int
    fixtures_passed: int
    mismatches: list[dict[str, Any]] = field(default_factory=list)
    avg_latency_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "match_rate": self.match_rate,
            "fixtures_total": self.fixtures_total,
            "fixtures_passed": self.fixtures_passed,
            "mismatches": self.mismatches,
            "avg_latency_ms": self.avg_latency_ms,
        }


def default_crystallize_db_path(home: Path | str) -> Path:
    root = Path(home)
    if layout_mode(root) == "multi_repo":
        return TopologyPaths(root).holding_db
    return root / "var" / "db" / "holding.db"


def _iso_now() -> str:
    from datetime import datetime, timezone
    return iso(datetime.now(timezone.utc))


def _connect(db_path: Path, *, readonly: bool = False) -> sqlite3.Connection:
    if readonly:
        conn = sqlite3.connect(
            f"file:{db_path.resolve()}?mode=ro",
            uri=True,
            timeout=BUSY_TIMEOUT_MS / 1000,
            isolation_level=None,
        )
    else:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            db_path,
            timeout=BUSY_TIMEOUT_MS / 1000,
            isolation_level=None,
        )
    conn.row_factory = sqlite3.Row
    apply_pragmas(conn, readonly=readonly)
    if not readonly:
        conn.execute("BEGIN IMMEDIATE")
        try:
            for stmt in _SCHEMA.strip().split(";"):
                s = stmt.strip()
                if s:
                    conn.execute(s)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            conn.close()
            raise
    return conn


def rank_candidates(
    telemetry_rows: list[dict[str, Any]],
    policy: CrystallizationPolicy | None = None,
) -> list[dict[str, Any]]:
    """Rank agentic/hybrid processes eligible for deterministic crystallization."""
    pol = policy or CrystallizationPolicy()
    ranked: list[dict[str, Any]] = []
    for row in telemetry_rows:
        lane = str(row.get("lane", "")).lower()
        if lane not in ("agent", "hybrid"):
            continue
        runs = int(row.get("runs", 0) or 0)
        pass_rate = float(row.get("pass_rate", 0.0) or 0.0)
        avg_tokens_in = float(row.get("avg_tokens_in", 0.0) or 0.0)
        avg_tokens_out = float(row.get("avg_tokens_out", 0.0) or 0.0)
        avg_cost = float(row.get("avg_cost_usd", 0.0) or 0.0)
        variance = float(row.get("output_variance", 0.0) or 0.0)
        if runs < pol.min_runs:
            continue
        if pass_rate < pol.min_pass_rate:
            continue
        if avg_tokens_in < pol.min_avg_tokens_in:
            continue
        if variance > pol.max_output_variance:
            continue
        runs_per_wk = float(row.get("runs_per_week", runs) or runs)
        est_tokens_wk = (avg_tokens_in + avg_tokens_out) * runs_per_wk
        est_cost_wk = avg_cost * runs_per_wk
        ranked.append({
            "repo": str(row.get("repo", "")),
            "process_id": str(row.get("process_id", "")),
            "lane": lane,
            "runs": runs,
            "pass_rate": pass_rate,
            "avg_tokens_in": avg_tokens_in,
            "output_variance": variance,
            "est_tokens_saved_per_wk": round(est_tokens_wk, 2),
            "est_cost_saved_per_wk_usd": round(est_cost_wk, 6),
        })
    ranked.sort(
        key=lambda c: (-c["est_cost_saved_per_wk_usd"], -c["est_tokens_saved_per_wk"], c["process_id"])
    )
    return ranked


def _is_subset(expected: Any, actual: Any) -> bool:
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        return all(k in actual and _is_subset(v, actual[k]) for k, v in expected.items())
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            return False
        return all(_is_subset(e, a) for e, a in zip(expected, actual))
    return expected == actual


def _canonical_text(value: Any) -> str:
    s = value if isinstance(value, str) else str(value)
    return re.sub(r"\s+", " ", s).strip()


def _resolve_safe_script(repo_root: Path, script_path: str | Path) -> Path:
    root = repo_root.resolve()
    sp = Path(script_path)
    cand = (root / sp).resolve() if not sp.is_absolute() else sp.resolve()
    try:
        cand.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"script_path escapes repo_root: {script_path!r}") from exc
    if not cand.is_file():
        raise FileNotFoundError(f"candidate script not found: {cand}")
    return cand


def verify_equivalence(
    repo_root: Path | str,
    script_path: str | Path,
    golden_cases: list[dict[str, Any]],
    *,
    comparator: str = "exact_json",
    timeout_s: float = 15.0,
    min_fixtures: int = 5,
) -> EquivalenceReport:
    """Replay a deterministic Python script in an isolated subprocess against golden fixtures."""
    if comparator not in COMPARATORS:
        raise ValueError(f"invalid comparator {comparator!r}; expected one of {COMPARATORS}")
    script = _resolve_safe_script(Path(repo_root), script_path)
    cases = list(golden_cases or [])
    if len(cases) < min_fixtures:
        return EquivalenceReport(
            passed=False,
            match_rate=0.0,
            fixtures_total=len(cases),
            fixtures_passed=0,
            mismatches=[{
                "case_index": -1,
                "reason": f"insufficient golden fixtures: {len(cases)} < {min_fixtures}",
            }],
            avg_latency_ms=0.0,
        )

    passed_count = 0
    mismatches: list[dict[str, Any]] = []
    latencies: list[float] = []
    minimal_env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }

    with tempfile.TemporaryDirectory(prefix="holon-cryst-") as tmpdir:
        for idx, case in enumerate(cases):
            inp = case.get("input")
            expected = case.get("expected")
            stdin_text = inp if isinstance(inp, str) else json.dumps(inp)
            t0 = time.monotonic()
            try:
                proc = subprocess.run(
                    [sys.executable, str(script)],
                    input=stdin_text,
                    capture_output=True,
                    text=True,
                    cwd=tmpdir,
                    env=minimal_env,
                    timeout=timeout_s,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                latencies.append((time.monotonic() - t0) * 1000.0)
                mismatches.append({"case_index": idx, "reason": f"timeout>{timeout_s}s"})
                continue
            latencies.append((time.monotonic() - t0) * 1000.0)

            if proc.returncode != 0:
                mismatches.append({
                    "case_index": idx,
                    "reason": f"exit_code={proc.returncode}",
                    "stderr": (proc.stderr or "").strip()[:300],
                })
                continue

            stdout = proc.stdout or ""
            if comparator == "canonical_text":
                ok = _canonical_text(stdout) == _canonical_text(expected)
                if ok:
                    passed_count += 1
                else:
                    mismatches.append({
                        "case_index": idx,
                        "expected": _canonical_text(expected)[:200],
                        "actual": _canonical_text(stdout)[:200],
                    })
                continue

            try:
                actual = json.loads(stdout)
            except json.JSONDecodeError as exc:
                mismatches.append({
                    "case_index": idx,
                    "reason": f"invalid_json: {exc}",
                    "stdout": stdout.strip()[:200],
                })
                continue

            ok = (actual == expected) if comparator == "exact_json" else _is_subset(expected, actual)
            if ok:
                passed_count += 1
            else:
                mismatches.append({
                    "case_index": idx,
                    "expected": expected,
                    "actual": actual,
                })

    total = len(cases)
    rate = passed_count / total if total else 0.0
    avg_ms = sum(latencies) / len(latencies) if latencies else 0.0
    return EquivalenceReport(
        passed=(passed_count == total and total >= min_fixtures),
        match_rate=round(rate, 4),
        fixtures_total=total,
        fixtures_passed=passed_count,
        mismatches=mismatches,
        avg_latency_ms=round(avg_ms, 2),
    )


def create_trial(
    db_path: Path | str,
    *,
    repo: str,
    process_id: str,
    script_path: str,
    est_tokens_saved_per_wk: float = 0.0,
    est_cost_saved_per_wk_usd: float = 0.0,
    status: str = "drafted",
) -> dict[str, Any]:
    if status not in TRIAL_STATUSES:
        raise ValueError(f"invalid status {status!r}")
    tid = f"cry_{ulid()}"
    now_iso = _iso_now()
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            INSERT INTO crystallization_trials (
                id, repo, process_id, script_path, status,
                est_tokens_saved_per_wk, est_cost_saved_per_wk_usd,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (tid, repo, process_id, str(script_path), status,
             float(est_tokens_saved_per_wk), float(est_cost_saved_per_wk_usd),
             now_iso, now_iso),
        )
        conn.execute("COMMIT")
        return dict(conn.execute(
            "SELECT * FROM crystallization_trials WHERE id = ?", (tid,)
        ).fetchone())
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def record_replay(
    db_path: Path | str,
    trial_id: str,
    report: EquivalenceReport,
    *,
    policy: CrystallizationPolicy | None = None,
) -> dict[str, Any]:
    pol = policy or CrystallizationPolicy()
    ok = (
        report.passed
        and report.fixtures_total >= pol.min_fixtures
        and report.match_rate >= pol.min_replay_match
    )
    new_status = "replayed" if ok else "rejected"
    reason = "" if ok else f"replay failed: match_rate={report.match_rate:.2%} ({report.fixtures_passed}/{report.fixtures_total})"
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT id FROM crystallization_trials WHERE id = ?", (trial_id,)).fetchone()
        if row is None:
            conn.execute("ROLLBACK")
            raise KeyError(f"crystallization trial not found: {trial_id!r}")
        conn.execute(
            """
            UPDATE crystallization_trials
               SET status = ?,
                   match_rate = ?,
                   fixtures_total = ?,
                   fixtures_passed = ?,
                   reason = ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (new_status, report.match_rate, report.fixtures_total,
             report.fixtures_passed, reason, _iso_now(), trial_id),
        )
        conn.execute("COMMIT")
        return dict(conn.execute(
            "SELECT * FROM crystallization_trials WHERE id = ?", (trial_id,)
        ).fetchone())
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def promote_to_shadow(
    db_path: Path | str,
    trial_id: str,
    *,
    policy: CrystallizationPolicy | None = None,
) -> dict[str, Any]:
    pol = policy or CrystallizationPolicy()
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM crystallization_trials WHERE id = ?", (trial_id,)).fetchone()
        if row is None:
            conn.execute("ROLLBACK")
            raise KeyError(f"crystallization trial not found: {trial_id!r}")
        if row["status"] != "replayed":
            conn.execute("ROLLBACK")
            raise ValueError(f"cannot promote trial {trial_id!r} from status {row['status']!r}; requires 'replayed'")
        if float(row["match_rate"] or 0.0) < pol.min_replay_match:
            conn.execute("ROLLBACK")
            raise ValueError(f"match_rate {row['match_rate']} < required {pol.min_replay_match}")
        conn.execute(
            "UPDATE crystallization_trials SET status = 'shadow', updated_at = ? WHERE id = ?",
            (_iso_now(), trial_id),
        )
        conn.execute("COMMIT")
        return dict(conn.execute(
            "SELECT * FROM crystallization_trials WHERE id = ?", (trial_id,)
        ).fetchone())
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def record_shadow_observation(
    db_path: Path | str,
    trial_id: str,
    *,
    agreed: bool,
) -> dict[str, Any]:
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM crystallization_trials WHERE id = ?", (trial_id,)).fetchone()
        if row is None:
            conn.execute("ROLLBACK")
            raise KeyError(f"crystallization trial not found: {trial_id!r}")
        if row["status"] != "shadow":
            conn.execute("ROLLBACK")
            raise ValueError(f"trial {trial_id!r} is in status {row['status']!r}, expected 'shadow'")
        conn.execute(
            """
            UPDATE crystallization_trials
               SET shadow_runs = shadow_runs + 1,
                   shadow_agreed = shadow_agreed + ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (1 if agreed else 0, _iso_now(), trial_id),
        )
        conn.execute("COMMIT")
        return dict(conn.execute(
            "SELECT * FROM crystallization_trials WHERE id = ?", (trial_id,)
        ).fetchone())
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def _update_process_spec_lane(spec_path: Path, *, lane: str, fallback_lane: str | None = None) -> None:
    """Update `lane` (and optional `fallback_lane`) in a `.json` or `.toml` process spec."""
    path = Path(spec_path)
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        data["lane"] = lane
        if fallback_lane is not None:
            data["fallback_lane"] = fallback_lane
        elif "fallback_lane" in data and lane == "agent":
            data.pop("fallback_lane", None)
        path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return

    # TOML minimal line-safe rewrite preserving unrelated keys/comments.
    text = path.read_text(encoding="utf-8")
    # Validate existing TOML before editing.
    tomllib.loads(text)
    if re.search(r'^lane\s*=\s*"[^"]*"', text, flags=re.MULTILINE):
        text = re.sub(r'^lane\s*=\s*"[^"]*"', f'lane = "{lane}"', text, count=1, flags=re.MULTILINE)
    else:
        text = f'lane = "{lane}"\n' + text

    if fallback_lane is not None:
        if re.search(r'^fallback_lane\s*=\s*"[^"]*"', text, flags=re.MULTILINE):
            text = re.sub(
                r'^fallback_lane\s*=\s*"[^"]*"',
                f'fallback_lane = "{fallback_lane}"',
                text,
                count=1,
                flags=re.MULTILINE,
            )
        else:
            text = re.sub(
                r'(^lane\s*=\s*"[^"]*"\s*$)',
                f'\\1\nfallback_lane = "{fallback_lane}"',
                text,
                count=1,
                flags=re.MULTILINE,
            )
    elif lane == "agent":
        text = re.sub(r'^fallback_lane\s*=\s*"[^"]*"\n?', "", text, flags=re.MULTILINE)
    path.write_text(text, encoding="utf-8")


def emit_permit_resign_request(
    repo_root: Path | str,
    *,
    clause_id: str,
    entry_path: str,
    channel: str = "",
    processes: list[str] | tuple[str, ...] = (),
    max_per_day: int = 1,
    name: str = "",
) -> dict[str, Any]:
    """Emit a DRAFT `EA-*` re-sign clause after a crystallized entry script changed.

    This is the canonical `contract propose` draft path invoked by the
    crystallization engine: the clause is appended to
    `external_actions.contract.toml` with `status="draft"`,
    `max_spend_usd=0.0`, and NO signature — activation still requires the
    Chair's `holon permit sign`. It NEVER auto-signs and NEVER sets a nonzero
    spend cap. If the clause id already exists the request is returned as a
    no-op (`"created": False`) so replays are idempotent.
    """
    from holon.planes.governance.contracts import (
        CONTRACT_FILENAME,
        compute_entry_sha256,
        dump_contract_toml,
        find_clause,
        load_contract,
    )

    root = Path(repo_root)
    entry = str(entry_path or "").strip().lstrip("/")
    if not entry:
        raise ValueError("entry_path is required for a permit re-sign request")
    if not (root / entry).is_file():
        raise FileNotFoundError(f"entrypoint {entry!r} does not exist under {root}")
    cid = str(clause_id or "").strip()
    if not cid:
        raise ValueError("clause_id is required for a permit re-sign request")

    contract_path = root / CONTRACT_FILENAME
    contract = (
        load_contract(contract_path)
        if contract_path.is_file()
        else {"schema_version": 1, "repo": root.name, "max_spend_usd": 0.0,
              "contract_status": "draft", "clauses": []}
    )
    existing = find_clause(contract, clause_id=cid)
    if existing is not None:
        return {
            "created": False,
            "repo": str(contract.get("repo") or root.name),
            "clause_id": cid,
            "status": str(existing.get("status", "draft")),
            "signed": bool(str(existing.get("signature", "")).strip()),
            "entry_sha256": str(existing.get("entry_sha256", "")),
            "note": "clause already exists — re-sign request is a no-op",
        }

    clause = {
        "id": cid,
        "name": name or f"{root.name}:{cid}",
        "channel": str(channel or ""),
        "allowed_processes": [str(p) for p in processes if str(p).strip()],
        "entry_sha256": compute_entry_sha256(root, entry),
        "entry_path": entry,
        "max_per_day": max(1, int(max_per_day)),
        "max_spend_usd": 0.0,
        "status": "draft",
    }
    contract.setdefault("clauses", []).append(clause)
    contract["repo"] = str(contract.get("repo") or root.name)
    tmp = contract_path.with_suffix(contract_path.suffix + ".tmp")
    tmp.write_text(dump_contract_toml(contract), encoding="utf-8")
    os.replace(tmp, contract_path)
    return {
        "created": True,
        "repo": str(contract["repo"]),
        "clause_id": cid,
        "status": "draft",
        "signed": False,
        "max_spend_usd": 0.0,
        "entry_sha256": clause["entry_sha256"],
        "contract_path": str(contract_path),
        "note": "draft only — activation requires `holon permit sign` by the Chair",
    }


def graduate_trial(
    db_path: Path | str,
    trial_id: str,
    process_spec_path: Path | str,
    *,
    actor_altitude: str,
    has_external_action_clause: bool = False,
    external_action_clause_id: str = "",
    policy: CrystallizationPolicy | None = None,
    resign_request: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Graduate a shadow-verified trial to `lane = "script"` with `fallback_lane = "agent"`."""
    if actor_altitude not in GRADUATE_ALTITUDES:
        raise PermissionError(
            f"actor_altitude {actor_altitude!r} cannot graduate trials; requires one of {sorted(GRADUATE_ALTITUDES)}"
        )
    pol = policy or CrystallizationPolicy()
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM crystallization_trials WHERE id = ?", (trial_id,)).fetchone()
        if row is None:
            conn.execute("ROLLBACK")
            raise KeyError(f"crystallization trial not found: {trial_id!r}")
        if row["status"] != "shadow":
            conn.execute("ROLLBACK")
            raise ValueError(f"trial {trial_id!r} must be in 'shadow' status to graduate (got {row['status']!r})")
        sruns = int(row["shadow_runs"])
        sagreed = int(row["shadow_agreed"])
        if sruns < pol.shadow_min_runs:
            conn.execute("ROLLBACK")
            raise ValueError(f"shadow_runs {sruns} < required {pol.shadow_min_runs}")
        agreement = sagreed / sruns if sruns else 0.0
        if agreement < pol.shadow_min_agreement:
            conn.execute("ROLLBACK")
            raise ValueError(f"shadow agreement {agreement:.2%} < required {pol.shadow_min_agreement:.2%}")

        _update_process_spec_lane(Path(process_spec_path), lane="script", fallback_lane="agent")

        conn.execute(
            """
            UPDATE crystallization_trials
               SET status = 'graduated',
                   requires_permit_resign = ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (1 if has_external_action_clause else 0, _iso_now(), trial_id),
        )
        conn.execute("COMMIT")
        out = dict(conn.execute(
            "SELECT * FROM crystallization_trials WHERE id = ?", (trial_id,)
        ).fetchone())
        out["requires_permit_resign"] = bool(out["requires_permit_resign"])
        if has_external_action_clause:
            clause = external_action_clause_id or "<EA-xxx>"
            out["remediation"] = (
                f"Entry script changed; Phase 4 PIPELINE_HASH_DRIFT will block external runs until re-signed: "
                f"holon permit sign --venture {row['repo'] or '<slug>'} --clause {clause}"
            )
        else:
            out["remediation"] = ""
        out["resign_request"] = resign_request
        return out
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def rollback_trial(
    db_path: Path | str,
    trial_id: str,
    process_spec_path: Path | str,
    *,
    reason: str,
) -> dict[str, Any]:
    """Revert a graduated trial cleanly back to `lane = "agent"`."""
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM crystallization_trials WHERE id = ?", (trial_id,)).fetchone()
        if row is None:
            conn.execute("ROLLBACK")
            raise KeyError(f"crystallization trial not found: {trial_id!r}")
        _update_process_spec_lane(Path(process_spec_path), lane="agent", fallback_lane=None)
        conn.execute(
            """
            UPDATE crystallization_trials
               SET status = 'rolled_back',
                   reason = ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (str(reason), _iso_now(), trial_id),
        )
        conn.execute("COMMIT")
        return dict(conn.execute(
            "SELECT * FROM crystallization_trials WHERE id = ?", (trial_id,)
        ).fetchone())
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def list_trials(
    db_path: Path | str,
    *,
    status: str | None = None,
    readonly: bool = True,
) -> list[dict[str, Any]]:
    path = Path(db_path)
    if readonly and not path.is_file():
        return []
    conn = _connect(path, readonly=readonly)
    try:
        if status:
            rows = conn.execute(
                "SELECT * FROM crystallization_trials WHERE status = ? ORDER BY updated_at DESC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM crystallization_trials ORDER BY updated_at DESC"
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["requires_permit_resign"] = bool(d["requires_permit_resign"])
            out.append(d)
        return out
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def autonomy_leverage_report(
    telemetry_rows: list[dict[str, Any]],
    graduated_trials: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute exact deterministic vs agentic run ratio and estimated savings."""
    total_runs = 0
    deterministic_runs = 0
    agentic_runs = 0
    for row in telemetry_rows:
        runs = max(0, int(row.get("runs", 0) or 0))
        lane = str(row.get("lane", "")).lower()
        total_runs += runs
        if lane == "script":
            deterministic_runs += runs
        else:
            agentic_runs += runs
    leverage_pct = round((deterministic_runs / total_runs) * 100.0, 2) if total_runs else 0.0
    trials = [t for t in (graduated_trials or []) if t.get("status") == "graduated"]
    est_tokens = round(sum(float(t.get("est_tokens_saved_per_wk", 0.0) or 0.0) for t in trials), 2)
    est_cost = round(sum(float(t.get("est_cost_saved_per_wk_usd", 0.0) or 0.0) for t in trials), 6)
    return {
        "total_runs": total_runs,
        "deterministic_runs": deterministic_runs,
        "agentic_runs": agentic_runs,
        "leverage_pct": leverage_pct,
        "est_tokens_saved": est_tokens,
        "est_cost_saved_usd": est_cost,
    }
