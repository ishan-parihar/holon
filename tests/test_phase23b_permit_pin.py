"""Phase 23B tests: fail-closed `entry`/`entry_sha256`/`expires_at` pinning on EA-* clauses.

Covers `permit verify --pin` (draft-only hash pinning + UNPINNED_ENTRY/ENTRY_HASH_DRIFT
audit), the `permit sign` fail-closed guards, and runtime drift/expiry denial.
"""

from __future__ import annotations

import io
import json
import tempfile
import tomllib
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.cli import main as cli_main
from holon.planes.governance import (
    CONTRACT_FILENAME,
    compute_entry_sha256,
    dump_contract_toml,
    sign_clause,
    verify_external_action,
)
from holon.planes.platform import topology_scaffold

KEY = b"phase23b-chair-hmac-key-outside-repo-32b!"
PAST = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
FUTURE = (datetime.now(timezone.utc) + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_file(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _setup_workspace(tmp: Path) -> tuple[Path, Path, Path]:
    home = tmp / "home"
    topology_scaffold.init_workspace(home, init_git=False)
    repo = topology_scaffold.scaffold_venture(home, "career-pipeline", init_git=False)
    key_file = tmp / "chair.key"
    key_file.write_bytes(KEY)
    _write_file(repo / "scripts" / "submit_app.py", "def main():\n    return 'submitted'\n")
    _write_file(
        repo / "processes" / "P-001-submit.md",
        "---\n"
        "id: P-001\n"
        "kind: process\n"
        "state: active\n"
        'title: "Submit vetted job applications"\n'
        "lane: script\n"
        "entry: scripts/submit_app.py\n"
        "owner_role: emp\n"
        "external_action_clause: EA-001\n"
        "---\n",
    )
    _write_file(
        repo / "guards" / "G-001-submit-guard.md",
        "---\n"
        "id: G-001\n"
        "kind: guard\n"
        "state: active\n"
        'title: "Submit validator guard"\n'
        "check_kind: test\n"
        "target: scripts/submit_app.py\n"
        "---\n",
    )
    return home, repo, key_file


def _draft_clause(**over) -> dict:
    clause = {
        "id": "EA-001",
        "name": "Submit vetted remote job applications",
        "channel": "job_portal_submit",
        "allowed_processes": ["P-001"],
        "entry": "scripts/submit_app.py",
        "entry_sha256": "",
        "max_per_day": 2,
        "max_spend_usd": 0.0,
        "validator_guards": ["G-001"],
        "rollback_or_kill_switch": "revoke",
        "status": "draft",
        "signed_by": "",
        "signed_at": "",
        "expires_at": "",
        "spend_override_approved": False,
        "signature": "",
    }
    clause.update(over)
    return clause


def _write_contract(repo: Path, clause: dict, *, contract_status: str = "draft") -> None:
    contract = {
        "schema_version": 1,
        "repo": "career-pipeline",
        "max_spend_usd": 0.0,
        "contract_status": contract_status,
        "clauses": [clause],
    }
    _write_file(repo / CONTRACT_FILENAME, dump_contract_toml(contract))


def _load_clause(repo: Path) -> dict:
    return tomllib.loads((repo / CONTRACT_FILENAME).read_text())["clauses"][0]


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with redirect_stdout(out), redirect_stderr(err):
        try:
            rc = cli_main(argv)
            code = int(rc or 0)
        except SystemExit as exc:
            code = int(exc.code) if isinstance(exc.code, int) else 1
    return code, out.getvalue(), err.getvalue()


def _sign_argv(home: Path, key_file: Path, *extra: str) -> list[str]:
    return ["--home", str(home), "permit", "sign",
            "--venture", "career-pipeline", "--clause", "EA-001",
            "--key-file", str(key_file), *extra]


class SignGuardTests(unittest.TestCase):
    """`permit sign` must refuse unsafe/unpinned non-internal clauses."""

    def test_refuses_blank_entry_sha256_on_declared_entry(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, key_file = _setup_workspace(Path(d))
            _write_contract(repo, _draft_clause(entry_sha256=""))
            rc, _, err = _run_cli(_sign_argv(home, key_file))
            self.assertNotEqual(rc, 0)
            self.assertIn("blank entry_sha256", err)

    def test_refuses_missing_entry(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, key_file = _setup_workspace(Path(d))
            clause = _draft_clause(entry="", allowed_processes=["P-999"])
            clause.pop("entry")
            _write_contract(repo, clause)
            rc, _, err = _run_cli(_sign_argv(home, key_file))
            self.assertNotEqual(rc, 0)
            self.assertIn("missing entry", err)

    def test_refuses_mismatched_entry_sha256(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, key_file = _setup_workspace(Path(d))
            _write_contract(repo, _draft_clause(entry_sha256="0" * 64))
            rc, _, err = _run_cli(_sign_argv(home, key_file))
            self.assertNotEqual(rc, 0)
            self.assertIn("entry_sha256 mismatch", err)

    def test_refuses_dotdot_traversal_entry(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, key_file = _setup_workspace(Path(d))
            _write_contract(repo, _draft_clause(entry="../outside.py", entry_sha256="0" * 64))
            rc, _, err = _run_cli(_sign_argv(home, key_file))
            self.assertNotEqual(rc, 0)
            self.assertIn("invalid entry", err)

    def test_refuses_nonexistent_validator_guard(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, key_file = _setup_workspace(Path(d))
            sha = compute_entry_sha256(repo, "scripts/submit_app.py")
            _write_contract(repo, _draft_clause(entry_sha256=sha, validator_guards=["G-999"]))
            rc, _, err = _run_cli(_sign_argv(home, key_file))
            self.assertNotEqual(rc, 0)
            self.assertIn("validator_guards", err)

    def test_refuses_missing_expires_at_without_ttl(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, key_file = _setup_workspace(Path(d))
            sha = compute_entry_sha256(repo, "scripts/submit_app.py")
            _write_contract(repo, _draft_clause(entry_sha256=sha))
            rc, _, err = _run_cli(_sign_argv(home, key_file, "--ttl-days", "0"))
            self.assertNotEqual(rc, 0)
            self.assertIn("expires_at", err)

    def test_signs_fully_pinned_clause_with_ttl(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, key_file = _setup_workspace(Path(d))
            sha = compute_entry_sha256(repo, "scripts/submit_app.py")
            _write_contract(repo, _draft_clause(entry_sha256=sha))
            rc, out, err = _run_cli(_sign_argv(home, key_file, "--ttl-days", "90"))
            self.assertEqual(rc, 0, err)
            signed = _load_clause(repo)
            self.assertEqual(signed["status"], "active")
            self.assertTrue(signed["signature"])
            self.assertTrue(signed["expires_at"])
            self.assertEqual(signed["entry"], "scripts/submit_app.py")


class PinAndDriftTests(unittest.TestCase):
    """`permit verify --pin` pins draft hashes; drift/expiry fail closed."""

    def test_pin_writes_sha256_on_draft_without_touching_status(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, _ = _setup_workspace(Path(d))
            _write_contract(repo, _draft_clause())
            rc, out, err = _run_cli([
                "--home", str(home), "permit", "verify", "--pin", "--venture", "career-pipeline"])
            self.assertEqual(rc, 0, err)
            clause = _load_clause(repo)
            self.assertEqual(clause["status"], "draft")
            self.assertEqual(clause["signature"], "")
            self.assertEqual(clause["signed_by"], "")
            self.assertEqual(
                clause["entry_sha256"],
                compute_entry_sha256(repo, "scripts/submit_app.py"))
            self.assertIn("EA-001", out)

    def test_pin_leaves_internal_and_missing_script_clauses_alone(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, _ = _setup_workspace(Path(d))
            internal = _draft_clause(
                id="EA-INT", channel="internal", entry="", entry_status="missing_script")
            missing = _draft_clause(id="EA-NOSCRIPT", entry="", entry_status="missing_script")
            contract = {
                "schema_version": 1, "repo": "career-pipeline", "max_spend_usd": 0.0,
                "contract_status": "draft", "clauses": [internal, missing],
            }
            _write_file(repo / CONTRACT_FILENAME, dump_contract_toml(contract))
            rc, _, err = _run_cli([
                "--home", str(home), "permit", "verify", "--pin", "--venture", "career-pipeline"])
            self.assertEqual(rc, 0, err)
            clauses = tomllib.loads((repo / CONTRACT_FILENAME).read_text())["clauses"]
            for c in clauses:
                self.assertEqual(c.get("entry_sha256", ""), "")

    def test_audit_reports_unpinned_then_clean_after_pin(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, _ = _setup_workspace(Path(d))
            _write_contract(repo, _draft_clause())
            rc, out, _ = _run_cli([
                "--home", str(home), "permit", "audit", "--venture", "career-pipeline",
                "--format", "json"])
            self.assertEqual(rc, 0)
            findings = json.loads(out)["entry_pin_findings"]
            self.assertTrue(any(f["code"] == "UNPINNED_ENTRY" for f in findings))
            rc, _, err = _run_cli([
                "--home", str(home), "permit", "verify", "--pin", "--venture", "career-pipeline"])
            self.assertEqual(rc, 0, err)
            rc, out, _ = _run_cli([
                "--home", str(home), "permit", "audit", "--venture", "career-pipeline",
                "--format", "json"])
            findings = json.loads(out)["entry_pin_findings"]
            self.assertFalse(any(f["code"] in ("UNPINNED_ENTRY", "ENTRY_HASH_DRIFT")
                                 for f in findings))

    def test_one_byte_mutation_triggers_drift_and_blocks_execution(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, key_file = _setup_workspace(Path(d))
            sha = compute_entry_sha256(repo, "scripts/submit_app.py")
            _write_contract(repo, _draft_clause(entry_sha256=sha, expires_at=FUTURE))
            rc, _, err = _run_cli(_sign_argv(home, key_file))
            self.assertEqual(rc, 0, err)

            # Mutate exactly one byte of the pinned entry file.
            target = repo / "scripts" / "submit_app.py"
            data = bytearray(target.read_bytes())
            data[0] ^= 0x01
            target.write_bytes(bytes(data))

            rc, out, _ = _run_cli([
                "--home", str(home), "permit", "audit", "--venture", "career-pipeline",
                "--format", "json"])
            findings = json.loads(out)["entry_pin_findings"]
            drift = [f for f in findings if f["code"] == "ENTRY_HASH_DRIFT"]
            self.assertTrue(drift)
            self.assertTrue(all(f["severity"] == "error" for f in drift))

            rc, out, _ = _run_cli([
                "--home", str(home), "permit", "verify",
                "--venture", "career-pipeline", "--process", "P-001",
                "--channel", "job_portal_submit",
                "--guards-json", '{"G-001": true}', "--key-file", str(key_file)])
            self.assertEqual(rc, 1)
            self.assertIn("DENY: PIPELINE_HASH_DRIFT", out)

            # Re-signing the drifted clause must also be refused.
            rc, _, err = _run_cli(_sign_argv(home, key_file))
            self.assertNotEqual(rc, 0)
            self.assertIn("entry_sha256 mismatch", err)

    def test_expired_expires_at_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            home, repo, key_file = _setup_workspace(Path(d))
            sha = compute_entry_sha256(repo, "scripts/submit_app.py")
            clause = _draft_clause(entry_sha256=sha)
            signed = sign_clause(
                "career-pipeline", clause, KEY, signed_by="chair",
                entry_sha256=sha, expires_at=PAST, status="active")
            _write_contract(repo, signed, contract_status="active")
            rc, out, _ = _run_cli([
                "--home", str(home), "permit", "verify",
                "--venture", "career-pipeline", "--process", "P-001",
                "--channel", "job_portal_submit",
                "--guards-json", '{"G-001": true}', "--key-file", str(key_file)])
            self.assertEqual(rc, 1)
            self.assertIn("DENY: CLAUSE_UNAPPROVED_OR_EXPIRED", out)


if __name__ == "__main__":
    unittest.main()
