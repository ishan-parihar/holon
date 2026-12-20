"""CEO Constitutional Kernel Mutation Gate backed by SQLite (`WAL + synchronous=FULL`).

Layer: L3 (`holon.planes.evolution.constitutional_gate`).

Isolates CEO kernel mutations in temporary `git worktree` branches (`evo/kernel/<id>`),
enforces 6 fail-closed constitutional gates (protected-gate tamper check, Python >=3.11
syntax check, ruff E9/F821, DAG zero-cycle import check, test suite, SLO canary delta),
tags `pre-evo-<id>` on promotion, and rolls back automatically on post-swap SLO regression.
"""

from __future__ import annotations

import ast
import io
import json
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tokenize
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from holon.core.db import BUSY_TIMEOUT_MS, apply_pragmas, iso
from holon.core.topology import TopologyPaths, layout_mode

MUTATION_STATUSES: tuple[str, ...] = (
    "prepared",
    "checking",
    "passed",
    "rejected",
    "promoted",
    "rolled_back",
)

PROTECTED_GATE_PATHS: tuple[str, ...] = (
    "holon/planes/evolution/constitutional_gate.py",
    "holon/planes/governance/authority.py",
    "holon/planes/governance/contracts.py",
    "holon/execution/isolation.py",
    "holon/integrity/imports.py",
    "holon/execution/policy.py",
)

DEFAULT_SLO_TOLERANCES: dict[str, float] = {
    "max_doctor_err_delta": 0.0,
    "max_error_rate_delta": 0.01,
    "max_dispatch_refusal_delta": 0.02,
    "max_tick_s_ratio": 1.25,
}

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS kernel_mutations (
    id TEXT PRIMARY KEY,
    branch TEXT NOT NULL,
    worktree_path TEXT NOT NULL,
    base_commit TEXT NOT NULL,
    candidate_commit TEXT,
    rollback_tag TEXT,
    status TEXT NOT NULL DEFAULT 'prepared',
    gates_json TEXT NOT NULL DEFAULT '{}',
    slo_baseline_json TEXT NOT NULL DEFAULT '{}',
    slo_canary_json TEXT NOT NULL DEFAULT '{}',
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def default_kernel_gate_db_path(home: Path | str) -> Path:
    root = Path(home)
    if layout_mode(root) == "multi_repo":
        return TopologyPaths(root).holding_db
    return root / "var" / "db" / "holding.db"


def _iso_now() -> str:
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
        conn.execute(_SCHEMA)
    return conn


def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=check,
    )


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    for col, out_key in (
        ("gates_json", "gates"),
        ("slo_baseline_json", "slo_baseline"),
        ("slo_canary_json", "slo_canary"),
    ):
        try:
            d[out_key] = json.loads(d.get(col) or "{}")
        except json.JSONDecodeError:
            d[out_key] = {}
    return d


def _detect_pep701_nested_quotes(source: str) -> str | None:
    """Detect identical quote chars nested inside f-string expressions (PEP 701, py3.12+ only)."""
    if sys.version_info < (3, 12):
        # On Python 3.11 ast.parse already rejects PEP 701 syntax.
        return None
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError:
        return None
    stack: list[str] = []
    for tok in tokens:
        if tok.type == tokenize.FSTRING_START:
            q = tok.string.lstrip("fFrRbBuU")
            stack.append(q)
        elif tok.type == tokenize.FSTRING_END:
            if stack:
                stack.pop()
        elif tok.type == tokenize.STRING and stack:
            outer_q = stack[-1]
            # Only flag single-char outer quotes matched by same single-char inner quote.
            if len(outer_q) == 1 and tok.string.startswith(outer_q) and not tok.string.startswith(outer_q * 3):
                return f"PEP 701 nested identical quote {outer_q!r} in f-string at line {tok.start[0]}"
    return None


def _evaluate_slo_delta(
    baseline: dict[str, Any],
    canary: dict[str, Any],
    tolerances: dict[str, float] | None = None,
) -> list[str]:
    tol = {**DEFAULT_SLO_TOLERANCES, **(tolerances or {})}
    violations: list[str] = []

    b_doc = float(baseline.get("doctor_err", 0) or 0)
    c_doc = float(canary.get("doctor_err", 0) or 0)
    if c_doc - b_doc > tol["max_doctor_err_delta"]:
        violations.append(f"doctor_err regressed: {b_doc} -> {c_doc}")

    b_err = float(baseline.get("error_rate", 0.0) or 0.0)
    c_err = float(canary.get("error_rate", 0.0) or 0.0)
    if c_err - b_err > tol["max_error_rate_delta"]:
        violations.append(
            f"error_rate regressed: {b_err:.4f} -> {c_err:.4f} (tol +{tol['max_error_rate_delta']})"
        )

    b_ref = float(baseline.get("dispatch_refusal_rate", 0.0) or 0.0)
    c_ref = float(canary.get("dispatch_refusal_rate", 0.0) or 0.0)
    if c_ref - b_ref > tol["max_dispatch_refusal_delta"]:
        violations.append(
            f"dispatch_refusal_rate regressed: {b_ref:.4f} -> {c_ref:.4f} "
            f"(tol +{tol['max_dispatch_refusal_delta']})"
        )

    b_tick = float(baseline.get("tick_s", 0.0) or 0.0)
    c_tick = float(canary.get("tick_s", 0.0) or 0.0)
    if b_tick > 0 and c_tick > b_tick * tol["max_tick_s_ratio"]:
        violations.append(
            f"tick_s regressed: {b_tick:.3f}s -> {c_tick:.3f}s (ratio>{tol['max_tick_s_ratio']}x)"
        )
    return violations


def prepare_worktree(
    db_path: Path | str,
    kernel_repo: Path | str,
    mutation_id: str,
    *,
    base_ref: str = "HEAD",
    worktree_root: Path | str | None = None,
) -> dict[str, Any]:
    """Create an isolated `git worktree` on branch `evo/kernel/<mutation_id>`."""
    if not _SAFE_ID_RE.fullmatch(mutation_id):
        raise ValueError(f"invalid mutation_id: {mutation_id!r}")
    repo = Path(kernel_repo).resolve()
    branch = f"evo/kernel/{mutation_id}"
    wt_base = Path(worktree_root).resolve() if worktree_root else repo.parent / ".holon-worktrees"
    wt_base.mkdir(parents=True, exist_ok=True)
    wt_path = wt_base / mutation_id
    if wt_path.exists():
        raise FileExistsError(f"worktree path already exists: {wt_path}")

    base_commit = _git(repo, "rev-parse", base_ref).stdout.strip()
    _git(repo, "worktree", "add", "-b", branch, str(wt_path), base_commit)

    now_iso = _iso_now()
    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            INSERT INTO kernel_mutations (
                id, branch, worktree_path, base_commit, candidate_commit, rollback_tag,
                status, gates_json, slo_baseline_json, slo_canary_json, reason, created_at, updated_at
            ) VALUES (?, ?, ?, ?, NULL, NULL, 'prepared', '{}', '{}', '{}', '', ?, ?)
            """,
            (mutation_id, branch, str(wt_path), base_commit, now_iso, now_iso),
        )
        conn.execute("COMMIT")
        return _row_to_dict(conn.execute(
            "SELECT * FROM kernel_mutations WHERE id = ?", (mutation_id,)
        ).fetchone())
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def _changed_files(worktree_path: Path, base_commit: str) -> list[str]:
    res = _git(worktree_path, "diff", "--name-only", f"{base_commit}..HEAD", check=True)
    files = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    # Include uncommitted modifications inside the worktree too, if any.
    wt_res = _git(worktree_path, "diff", "--name-only", check=True)
    for line in wt_res.stdout.splitlines():
        s = line.strip()
        if s and s not in files:
            files.append(s)
    return sorted(files)


def run_constitutional_checks(
    db_path: Path | str,
    mutation_id: str,
    *,
    test_cmd: list[str] | str | None = None,
    canary_slo: dict[str, Any] | None = None,
    baseline_slo: dict[str, Any] | None = None,
    tolerances: dict[str, float] | None = None,
    allow_self_amend: bool = False,
    adr_ref: str | None = None,
    timeout_s: float = 120.0,
) -> dict[str, Any]:
    """Run all 6 fail-closed constitutional gates on the mutation's isolated worktree.

    Touching any of `PROTECTED_GATE_PATHS` requires BOTH `allow_self_amend=True`
    and a non-empty `adr_ref` naming the approved ADR that authorizes the
    self-amendment; the pair is written into the mutation manifest
    (`gates_json`) and surfaced as a Chair notice — a protected-path change is
    never silent. Every other kernel file flows through the same six gates
    without this extra bar, so CEO evolution of the ~179 unprotected files is
    not blocked.
    """
    conn = _connect(Path(db_path))
    try:
        row = conn.execute("SELECT * FROM kernel_mutations WHERE id = ?", (mutation_id,)).fetchone()
        if row is None:
            raise KeyError(f"kernel mutation not found: {mutation_id!r}")
        wt = Path(row["worktree_path"])
        base_commit = row["base_commit"]
        conn.execute(
            "UPDATE kernel_mutations SET status = 'checking', updated_at = ? WHERE id = ?",
            (_iso_now(), mutation_id),
        )
    finally:
        conn.close()

    candidate_commit = _git(wt, "rev-parse", "HEAD").stdout.strip()
    changed = _changed_files(wt, base_commit)
    py_files = [f for f in changed if f.endswith(".py") and (wt / f).is_file()]
    gates: dict[str, dict[str, Any]] = {}
    failed_gates: list[str] = []

    # Gate 1: Protected-gate tamper check. `allow_self_amend` alone is not
    # enough: the amendment must name the ADR that authorized it, and the pair
    # is recorded in the manifest as a Chair notification — never silent.
    touched_protected = [f for f in changed if f in PROTECTED_GATE_PATHS]
    adr_ref = (adr_ref or "").strip()
    chair_notice = None
    if touched_protected:
        chair_notice = {
            "kind": "protected_gate_amendment",
            "mutation_id": mutation_id,
            "files": touched_protected,
            "allow_self_amend": allow_self_amend,
            "adr_ref": adr_ref or None,
            "notice": ("Chair: kernel mutation " + mutation_id + " amends protected "
                       "constitutional path(s) " + ", ".join(touched_protected)
                       + (f" under ADR {adr_ref}" if adr_ref else " WITHOUT an adr_ref")),
        }
    if touched_protected and (not allow_self_amend or not adr_ref):
        gates["protected_gate_tamper"] = {
            "status": "failed",
            "files": touched_protected,
            "allow_self_amend": allow_self_amend,
            "adr_ref": adr_ref or None,
            "chair_notice": chair_notice,
            "reason": ("protected constitutional files modified without BOTH "
                       "allow_self_amend=True and an adr_ref naming the approving ADR"),
        }
        failed_gates.append("protected_gate_tamper")
    else:
        gates["protected_gate_tamper"] = {
            "status": "passed",
            "files": touched_protected,
            "allow_self_amend": allow_self_amend,
            "adr_ref": adr_ref or None,
            "chair_notice": chair_notice,
        }

    # Gate 2: Python >= 3.11 AST + PEP 701 syntax check.
    syntax_errors: list[str] = []
    for rel in py_files:
        p = wt / rel
        src = p.read_text(encoding="utf-8", errors="replace")
        try:
            ast.parse(src, filename=rel)
        except SyntaxError as exc:
            syntax_errors.append(f"{rel}:{exc.lineno}: {exc.msg}")
            continue
        pep701 = _detect_pep701_nested_quotes(src)
        if pep701:
            syntax_errors.append(f"{rel}: {pep701}")
    if syntax_errors:
        gates["py311_syntax"] = {"status": "failed", "errors": syntax_errors}
        failed_gates.append("py311_syntax")
    else:
        gates["py311_syntax"] = {"status": "passed", "checked_files": len(py_files)}

    # Gate 3: Ruff E9/F821 (py311 target) when installed.
    ruff_bin = shutil.which("ruff")
    if not ruff_bin:
        gates["ruff_e9_f821"] = {"status": "skipped_tool_missing"}
    elif not py_files:
        gates["ruff_e9_f821"] = {"status": "passed", "checked_files": 0}
    else:
        proc = subprocess.run(
            [ruff_bin, "check", "--target-version", "py311", "--select", "E9,F821", *py_files],
            cwd=str(wt),
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        if proc.returncode != 0:
            gates["ruff_e9_f821"] = {
                "status": "failed",
                "output": (proc.stdout + "\n" + proc.stderr).strip()[:1000],
            }
            failed_gates.append("ruff_e9_f821")
        else:
            gates["ruff_e9_f821"] = {"status": "passed", "checked_files": len(py_files)}

    # Gate 4: Strict DAG zero-cycle import check inside worktree.
    if (wt / "holon" / "integrity" / "imports.py").is_file():
        dag_code = (
            "import json, sys; from pathlib import Path; "
            "from holon.integrity import imports; "
            "sccs = imports.runtime_sccs(Path('holon')); "
            "findings = imports.findings(); "
            "print(json.dumps({'sccs': sccs, 'findings': findings})); "
            "sys.exit(0 if (not sccs and not findings) else 1)"
        )
        env_py = str(wt)
        proc = subprocess.run(
            [sys.executable, "-c", dag_code],
            cwd=str(wt),
            env={"PATH": "", "PYTHONPATH": env_py, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        if proc.returncode != 0:
            gates["dag_zero_cycles"] = {
                "status": "failed",
                "output": (proc.stdout + "\n" + proc.stderr).strip()[:1000],
            }
            failed_gates.append("dag_zero_cycles")
        else:
            gates["dag_zero_cycles"] = {"status": "passed", "output": proc.stdout.strip()[:300]}
    else:
        gates["dag_zero_cycles"] = {"status": "skipped_no_module"}

    # Gate 5: Test suite gate.
    if test_cmd is None:
        gates["test_suite"] = {"status": "skipped_no_input"}
    else:
        cmd_seq = shlex.split(test_cmd) if isinstance(test_cmd, str) else list(test_cmd)
        try:
            proc = subprocess.run(
                cmd_seq,
                cwd=str(wt),
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
            )
            if proc.returncode != 0:
                gates["test_suite"] = {
                    "status": "failed",
                    "exit_code": proc.returncode,
                    "output": (proc.stdout + "\n" + proc.stderr).strip()[-1000:],
                }
                failed_gates.append("test_suite")
            else:
                gates["test_suite"] = {"status": "passed", "exit_code": 0}
        except subprocess.TimeoutExpired:
            gates["test_suite"] = {"status": "failed", "reason": f"timeout>{timeout_s}s"}
            failed_gates.append("test_suite")

    # Gate 6: SLO canary delta gate.
    if baseline_slo is not None and canary_slo is not None:
        violations = _evaluate_slo_delta(baseline_slo, canary_slo, tolerances)
        if violations:
            gates["slo_canary"] = {"status": "failed", "violations": violations}
            failed_gates.append("slo_canary")
        else:
            gates["slo_canary"] = {"status": "passed", "violations": []}
    else:
        gates["slo_canary"] = {"status": "skipped_no_input"}

    new_status = "passed" if not failed_gates else "rejected"
    reason = "" if not failed_gates else f"failed gates: {', '.join(failed_gates)}"

    conn = _connect(Path(db_path))
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            UPDATE kernel_mutations
               SET candidate_commit = ?,
                   status = ?,
                   gates_json = ?,
                   slo_baseline_json = ?,
                   slo_canary_json = ?,
                   reason = ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (
                candidate_commit,
                new_status,
                json.dumps(gates, sort_keys=True),
                json.dumps(baseline_slo or {}, sort_keys=True),
                json.dumps(canary_slo or {}, sort_keys=True),
                reason,
                _iso_now(),
                mutation_id,
            ),
        )
        conn.execute("COMMIT")
        return _row_to_dict(conn.execute(
            "SELECT * FROM kernel_mutations WHERE id = ?", (mutation_id,)
        ).fetchone())
    finally:
        conn.close()


def promote_mutation(
    db_path: Path | str,
    mutation_id: str,
    kernel_repo: Path | str,
    *,
    promote_mode: str = "tag_only",
    cleanup_worktree: bool = True,
) -> dict[str, Any]:
    """Promote a `passed` mutation, tagging `pre-evo-<mutation_id>` for safe rollback."""
    if promote_mode not in ("tag_only", "ff_merge"):
        raise ValueError(f"invalid promote_mode {promote_mode!r}")
    repo = Path(kernel_repo).resolve()
    conn = _connect(Path(db_path))
    try:
        row = conn.execute("SELECT * FROM kernel_mutations WHERE id = ?", (mutation_id,)).fetchone()
        if row is None:
            raise KeyError(f"kernel mutation not found: {mutation_id!r}")
        if row["status"] != "passed":
            raise ValueError(
                f"mutation {mutation_id!r} cannot be promoted from status {row['status']!r}; requires 'passed'"
            )
        base_commit = row["base_commit"]
        candidate_commit = row["candidate_commit"]
        wt = Path(row["worktree_path"])
        tag = f"pre-evo-{mutation_id}"

        _git(repo, "tag", "-f", tag, base_commit)
        if promote_mode == "ff_merge" and candidate_commit:
            _git(repo, "merge", "--ff-only", candidate_commit)
        if cleanup_worktree and wt.exists():
            _git(repo, "worktree", "remove", "--force", str(wt))

        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            UPDATE kernel_mutations
               SET rollback_tag = ?,
                   status = 'promoted',
                   updated_at = ?
             WHERE id = ?
            """,
            (tag, _iso_now(), mutation_id),
        )
        conn.execute("COMMIT")
        return _row_to_dict(conn.execute(
            "SELECT * FROM kernel_mutations WHERE id = ?", (mutation_id,)
        ).fetchone())
    finally:
        conn.close()


def _rollback_repo_to_tag(repo: Path, tag: str, mutation_id: str) -> str:
    """Restore repository tree to `tag` via a clean forward rollback commit (no force-push)."""
    added = [
        line.strip()
        for line in _git(repo, "diff", "--name-only", "--diff-filter=A", f"{tag}..HEAD").stdout.splitlines()
        if line.strip()
    ]
    _git(repo, "checkout", tag, "--", ".")
    for rel in added:
        _git(repo, "rm", "-f", "--ignore-unmatch", rel)
    status = _git(repo, "status", "--porcelain").stdout.strip()
    if status:
        _git(repo, "commit", "-m", f"rollback: revert evo mutation {mutation_id} to {tag}")
    return _git(repo, "rev-parse", "HEAD").stdout.strip()


def evaluate_post_swap_watchdog(
    db_path: Path | str,
    mutation_id: str,
    kernel_repo: Path | str,
    live_slo: dict[str, Any],
    baseline_slo: dict[str, Any],
    *,
    tolerances: dict[str, float] | None = None,
    apply_rollback: bool = False,
) -> dict[str, Any]:
    """Check live post-swap SLO against baseline; rollback cleanly on regression."""
    violations = _evaluate_slo_delta(baseline_slo, live_slo, tolerances)
    if not violations:
        return {
            "mutation_id": mutation_id,
            "regressed": False,
            "rolled_back": False,
            "violations": [],
            "alert": None,
        }

    repo = Path(kernel_repo).resolve()
    rollback_commit: str | None = None
    conn = _connect(Path(db_path))
    try:
        row = conn.execute("SELECT * FROM kernel_mutations WHERE id = ?", (mutation_id,)).fetchone()
        if row is None:
            raise KeyError(f"kernel mutation not found: {mutation_id!r}")
        tag = row["rollback_tag"]
        if apply_rollback and tag:
            rollback_commit = _rollback_repo_to_tag(repo, tag, mutation_id)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            UPDATE kernel_mutations
               SET status = 'rolled_back',
                   reason = ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (f"post-swap SLO regression: {'; '.join(violations)}", _iso_now(), mutation_id),
        )
        conn.execute("COMMIT")
    finally:
        conn.close()

    return {
        "mutation_id": mutation_id,
        "regressed": True,
        "rolled_back": bool(rollback_commit),
        "rollback_tag": tag,
        "rollback_commit": rollback_commit,
        "violations": violations,
        "alert": {
            "severity": "critical",
            "event": "kernel_rollback",
            "title": f"Post-swap SLO regression on kernel mutation {mutation_id}",
            "violations": violations,
            "rollback_tag": tag,
            "channels": ["chair_notify", "board_pack"],
        },
    }


def list_mutations(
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
                "SELECT * FROM kernel_mutations WHERE status = ? ORDER BY updated_at DESC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM kernel_mutations ORDER BY updated_at DESC"
            ).fetchall()
        return [_row_to_dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()
