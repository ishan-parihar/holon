"""Phase 4 tests: signed external-action contracts, altitude authority & Board gate queue."""

from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import tomllib
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.cli import main as cli_main
from holon.execution import autonomy
from holon.planes.governance import (
    CONTRACT_FILENAME,
    DENY_CLAUSE_UNAPPROVED_OR_EXPIRED,
    DENY_CONTRACT_MISSING_OR_INACTIVE,
    DENY_FINANCIAL_SPEND_BLOCKED,
    DENY_GUARD_FAILED_OR_MISSING,
    DENY_INVALID_SIGNATURE,
    DENY_PIPELINE_HASH_DRIFT,
    DENY_RATE_LIMIT_EXCEEDED,
    DENY_SCOPE_MISMATCH,
    audit_workspace_contracts,
    authorize_action,
    compute_entry_sha256,
    decide_request,
    dump_contract_toml,
    enqueue_request,
    list_requests,
    load_contract,
    revoke_clause,
    sign_clause,
    verify_external_action,
)
from holon.planes.platform import topology_scaffold

KEY = b"test-chair-hmac-key-outside-repo-32bytes!"
OTHER_KEY = b"different-forged-key-outside-repo-bytes!"
NOW = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)


def _write_file(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _setup_workspace(tmp: Path) -> tuple[Path, Path, Path]:
    """Create a temp multi-repo workspace with `career-pipeline` and an external key file."""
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


def _write_signed_contract(
    repo: Path,
    *,
    entry_rel: str = "scripts/submit_app.py",
    max_per_day: int = 2,
    repo_max_spend: float = 0.0,
    clause_max_spend: float = 0.0,
    allow_spend: bool = False,
    expires_at: str = "",
    status: str = "active",
    contract_status: str = "active",
    key_bytes: bytes = KEY,
    guards: list[str] | None = None,
) -> dict:
    sha = compute_entry_sha256(repo, entry_rel)
    clause = {
        "id": "EA-001",
        "name": "Submit vetted remote job applications",
        "channel": "job_portal_submit",
        "allowed_processes": ["P-001"],
        "entry_sha256": sha,
        "max_per_day": max_per_day,
        "max_spend_usd": clause_max_spend,
        "validator_guards": ["G-001"] if guards is None else guards,
        "rollback_or_kill_switch": "revoke",
        "status": "draft",
        "signed_by": "",
        "signed_at": "",
        "expires_at": expires_at,
        "spend_override_approved": False,
        "signature": "",
    }
    signed = sign_clause(
        "career-pipeline",
        clause,
        key_bytes,
        signed_by="chair",
        signed_at="2026-12-19T00:00:00Z",
        entry_sha256=sha,
        allow_spend=allow_spend,
        expires_at=expires_at,
        status=status,
    )
    contract = {
        "schema_version": 1,
        "repo": "career-pipeline",
        "max_spend_usd": repo_max_spend,
        "contract_status": contract_status,
        "clauses": [signed],
    }
    _write_file(repo / CONTRACT_FILENAME, dump_contract_toml(contract))
    return contract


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


class ContractVerificationTests(unittest.TestCase):
    def test_signed_clause_allows_then_rate_limits_atomically(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            home, repo, _ = _setup_workspace(tmp)
            _write_signed_contract(repo, max_per_day=2)
            rate_db = home / "var" / "db" / "holding.db"

            d1 = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, rate_db_path=rate_db, consume=True, now_dt=NOW,
            )
            self.assertTrue(d1.allowed)
            self.assertEqual(d1.code, "ALLOW")
            self.assertEqual(d1.remaining_today, 1)

            d2 = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, rate_db_path=rate_db, consume=True, now_dt=NOW,
            )
            self.assertTrue(d2.allowed)
            self.assertEqual(d2.remaining_today, 0)

            d3 = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, rate_db_path=rate_db, consume=True, now_dt=NOW,
            )
            self.assertFalse(d3.allowed)
            self.assertEqual(d3.code, DENY_RATE_LIMIT_EXCEEDED)

            # Verify rate DB pragmas via governance helper: synchronous=FULL (2), busy_timeout >= 30000
            from holon.planes.governance.contracts import _open_rate_db
            conn = _open_rate_db(rate_db, readonly=False)
            try:
                self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
                self.assertEqual(conn.execute("PRAGMA synchronous").fetchone()[0], 2)
                self.assertGreaterEqual(conn.execute("PRAGMA busy_timeout").fetchone()[0], 30000)
            finally:
                conn.close()

    def test_all_fail_closed_security_paths(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            _, repo, _ = _setup_workspace(tmp)

            # Missing contract
            (repo / CONTRACT_FILENAME).unlink()
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_CONTRACT_MISSING_OR_INACTIVE))

            # Draft contract
            _write_signed_contract(repo, contract_status="draft")
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_CONTRACT_MISSING_OR_INACTIVE))

            # Forged signed_by="chair" with bad signature
            c = _write_signed_contract(repo)
            c["clauses"][0]["signature"] = "deadbeef" * 8
            _write_file(repo / CONTRACT_FILENAME, dump_contract_toml(c))
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_INVALID_SIGNATURE))

            # Tampered field after signing
            c = _write_signed_contract(repo, max_per_day=5)
            c["clauses"][0]["max_per_day"] = 999
            _write_file(repo / CONTRACT_FILENAME, dump_contract_toml(c))
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_INVALID_SIGNATURE))

            # Expired clause
            past = (NOW - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            _write_signed_contract(repo, expires_at=past)
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_CLAUSE_UNAPPROVED_OR_EXPIRED))

            # Wrong channel & wrong process (explicit clause_id hits SCOPE_MISMATCH)
            _write_signed_contract(repo)
            res = verify_external_action(
                repo, process_id="P-001", channel="wrong_channel", clause_id="EA-001",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_SCOPE_MISMATCH))
            res = verify_external_action(
                repo, process_id="P-999", channel="job_portal_submit", clause_id="EA-001",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_SCOPE_MISMATCH))

            # Missing signing key & key placed inside repo
            missing_key = tmp / "does-not-exist.key"
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_file=missing_key, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_INVALID_SIGNATURE))
            in_repo_key = repo / "chair.key"
            in_repo_key.write_bytes(KEY)
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_file=in_repo_key, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_INVALID_SIGNATURE))
            in_repo_key.unlink()

            # Path traversal rejected
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="../chair.key", guard_results={"G-001": True},
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_PIPELINE_HASH_DRIFT))

            # Missing / failing validator guard
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results=None,
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_GUARD_FAILED_OR_MISSING))
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": False},
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_GUARD_FAILED_OR_MISSING))

            # Drifted script bytes
            _write_file(repo / "scripts" / "submit_app.py", "def main():\n    return 'TAMPERED'\n")
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_PIPELINE_HASH_DRIFT))

    def test_financial_spend_gate_blocks_without_signed_override(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            _, repo, _ = _setup_workspace(tmp)

            # Default $0 cap blocks $0.01
            _write_signed_contract(repo)
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                spend_usd=0.01, key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_FINANCIAL_SPEND_BLOCKED))

            # Forged spend_override_approved fails signature verification
            c = _write_signed_contract(repo, repo_max_spend=10.0, clause_max_spend=5.0, allow_spend=False)
            c["clauses"][0]["spend_override_approved"] = True
            _write_file(repo / CONTRACT_FILENAME, dump_contract_toml(c))
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                spend_usd=1.0, key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_INVALID_SIGNATURE))

            # Properly signed override allows within cap, blocks above cap
            _write_signed_contract(repo, repo_max_spend=10.0, clause_max_spend=5.0, allow_spend=True)
            ok = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                spend_usd=0.01, key_bytes=KEY, now_dt=NOW,
            )
            self.assertTrue(ok.allowed)
            over = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                spend_usd=5.01, key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((over.allowed, over.code), (False, DENY_FINANCIAL_SPEND_BLOCKED))

    def test_ceo_emergency_revoke_kill_switch(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            _, repo, _ = _setup_workspace(tmp)
            _write_signed_contract(repo)

            with self.assertRaises(PermissionError):
                revoke_clause(repo, "EA-001", "nope", actor_altitude="hod")
            with self.assertRaises(PermissionError):
                revoke_clause(repo, "EA-001", "nope", actor_altitude="emp")

            revoked = revoke_clause(repo, "EA-001", "spam risk detected", actor_altitude="ceo")
            self.assertEqual(revoked["status"], "revoked")
            res = verify_external_action(
                repo, process_id="P-001", channel="job_portal_submit",
                entry_rel_path="scripts/submit_app.py", guard_results={"G-001": True},
                key_bytes=KEY, now_dt=NOW,
            )
            self.assertEqual((res.allowed, res.code), (False, DENY_CLAUSE_UNAPPROVED_OR_EXPIRED))


class GateQueueTests(unittest.TestCase):
    def test_fifty_duplicate_blocks_collapse_to_single_row_and_only_chair_decides(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "holding.db"
            # Read-only list on missing DB returns [] without creating file
            self.assertEqual(list_requests(db, readonly=True), [])
            self.assertFalse(db.exists())

            # Verify `gate_queue` DB enforces synchronous=FULL (2) and busy_timeout >= 30000
            from holon.planes.governance.gate_queue import _connect as _gate_connect
            gconn = _gate_connect(db, readonly=False)
            try:
                self.assertEqual(gconn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
                self.assertEqual(gconn.execute("PRAGMA synchronous").fetchone()[0], 2)
                self.assertGreaterEqual(gconn.execute("PRAGMA busy_timeout").fetchone()[0], 30000)
            finally:
                gconn.close()

            first_id = None
            for _ in range(50):
                row = enqueue_request(
                    db,
                    repo="career-pipeline",
                    action_kind="process.execute_external",
                    target_id="EA-001",
                    process_id="P-001",
                    reason_code="PIPELINE_HASH_DRIFT",
                    summary="submit_app.py hash drifted",
                )
                first_id = first_id or row["id"]
                self.assertEqual(row["id"], first_id)

            rows = list_requests(db, status="pending", readonly=True)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["hit_count"], 50)

            for bad_alt in ("ceo", "hod", "emp"):
                with self.assertRaises(PermissionError):
                    decide_request(db, first_id, "approved", "trying", actor_altitude=bad_alt)

            decided = decide_request(db, first_id, "approved", "reviewed diff", actor_altitude="chair")
            self.assertEqual(decided["status"], "approved")
            self.assertEqual(decided["decided_by"], "chair")
            self.assertEqual(len(list_requests(db, status="pending", readonly=True)), 0)


class AuthorityMatrixTests(unittest.TestCase):
    def test_four_altitude_matrix_and_contract_scoped_autonomy(self):
        # Board / Chair
        for act in ("objective.approve", "objective.amend_active", "objective.retire",
                    "objective.create_approved", "permit.sign", "permit.revoke",
                    "spend.approve", "adr.waive"):
            self.assertTrue(authorize_action("chair", act).allowed, act)
            self.assertTrue(authorize_action("board", act).allowed, act)

        # CEO
        for act in ("venture.create", "venture.retire", "service.create", "service.retire",
                    "holding.manage", "graduation.promote_org", "permit.revoke"):
            self.assertTrue(authorize_action("ceo", act).allowed, act)
        km = authorize_action("ceo", "kernel.mutate")
        self.assertTrue(km.allowed)
        self.assertTrue(km.requires_constitutional_gate)
        for act in ("objective.approve", "objective.amend_active", "objective.retire",
                    "permit.sign", "spend.approve"):
            d = authorize_action("ceo", act)
            self.assertFalse(d.allowed, act)
            self.assertTrue(d.requires_board_queue, act)

        # HOD
        for act in ("role.hire", "role.fire", "role.reassign", "adr.create", "adr.amend",
                    "guard.create", "guard.amend", "process.create", "process.retire",
                    "process.promote_crystallization", "objective.draft", "objective.propose",
                    "permit.draft"):
            self.assertTrue(authorize_action("hod", act).allowed, act)
        for act in ("objective.approve", "objective.amend_active", "objective.retire",
                    "permit.sign", "kernel.mutate", "spend.approve"):
            self.assertFalse(authorize_action("hod", act).allowed, act)

        # EMP zero-friction owned processes vs foreign & external
        owned_ctx = {
            "actor_venture": "career-pipeline",
            "target_venture": "career-pipeline",
            "target_process": "P-001",
            "owned_processes": ["P-001"],
        }
        for act in ("process.execute_internal", "process.refactor_owned",
                    "process.write_owned_script", "process.write_owned_prompt",
                    "process.draft_crystallization"):
            self.assertTrue(authorize_action("emp", act, owned_ctx).allowed, act)

        foreign_proc = {**owned_ctx, "target_process": "P-002"}
        self.assertFalse(authorize_action("emp", "process.refactor_owned", foreign_proc).allowed)
        foreign_venture = {**owned_ctx, "target_venture": "trading-ops"}
        self.assertFalse(authorize_action("emp", "process.refactor_owned", foreign_venture).allowed)

        for act in ("objective.approve", "role.hire", "permit.sign", "kernel.mutate", "spend.approve"):
            self.assertFalse(authorize_action("emp", act, owned_ctx).allowed, act)

        # EMP execute_external delegates to verify_external_action
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            _, repo, _ = _setup_workspace(tmp)
            ext_ctx = {
                **owned_ctx,
                "repo_root": repo,
                "channel": "job_portal_submit",
                "entry_rel_path": "scripts/submit_app.py",
                "guard_results": {"G-001": True},
                "key_bytes": KEY,
                "now_dt": NOW,
            }
            denied = authorize_action("emp", "process.execute_external", ext_ctx)
            self.assertFalse(denied.allowed)
            self.assertTrue(denied.requires_board_queue)

            _write_signed_contract(repo)
            allowed = authorize_action("emp", "process.execute_external", ext_ctx)
            self.assertTrue(allowed.allowed)

        # Autonomy policy includes contract_scoped while keeping existing presets intact
        self.assertEqual(autonomy.policy({"autonomy": {"mode": "supervised"}})["mode"], "supervised")
        self.assertEqual(autonomy.policy({"autonomy": {"mode": "delegated"}})["mode"], "delegated")
        self.assertEqual(autonomy.policy({"autonomy": {"mode": "autonomous"}})["mode"], "autonomous")
        cs = autonomy.policy({"autonomy": {"mode": "contract_scoped"}})
        self.assertEqual((cs["mode"], cs["widen_approver"]), ("contract_scoped", "chair"))
        self.assertTrue(autonomy.is_contract_scoped({"autonomy": {"mode": "contract_scoped"}}))


class ContractAuditTests(unittest.TestCase):
    def test_audit_catches_missing_drifted_stale_spend_and_outbound_heuristic(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            home, repo, key_file = _setup_workspace(tmp)

            # Add internal script with outbound primitive (should warn, NOT error)
            _write_file(repo / "scripts" / "leaky.py", "import smtplib\nrequests.post('https://example.com')\n")
            _write_file(
                repo / "processes" / "P-002-leaky.md",
                "---\nid: P-002\nkind: process\nstate: active\ntitle: \"Leaky\"\n"
                "lane: script\nentry: scripts/leaky.py\nowner_role: emp\n"
                "external_action_clause: internal\n---\n",
            )
            # Clean localhost POST should NOT trigger warning
            _write_file(repo / "scripts" / "local.py", "requests.post('http://localhost:8080/hook')\n")
            _write_file(
                repo / "processes" / "P-003-local.md",
                "---\nid: P-003\nkind: process\nstate: active\ntitle: \"Local\"\n"
                "lane: script\nentry: scripts/local.py\nowner_role: emp\n"
                "external_action_clause: internal\n---\n",
            )

            # Contract with spend violation, stale refs, and drifted entry
            c = _write_signed_contract(repo, repo_max_spend=5.0, clause_max_spend=5.0, allow_spend=False)
            c["clauses"][0]["allowed_processes"] = ["P-001", "P-999"]
            c["clauses"][0]["validator_guards"] = ["G-001", "G-999"]
            _write_file(repo / CONTRACT_FILENAME, dump_contract_toml(c))
            _write_file(repo / "scripts" / "submit_app.py", "def main():\n    return 'DRIFT'\n")

            rep = audit_workspace_contracts(home, key_file=key_file, now_dt=NOW)
            by_code: dict[str, list] = {}
            for f in rep.findings:
                by_code.setdefault(f.code, []).append(f)

            self.assertIn("GAP_CONTRACT", by_code)
            self.assertTrue(any(f.owner_altitude == "board" for f in by_code["GAP_CONTRACT"]))
            self.assertIn("GAP_CONTRACT_STALE", by_code)
            self.assertTrue(any("P-999" in f.message for f in by_code["GAP_CONTRACT_STALE"]))
            self.assertTrue(any("G-999" in f.message for f in by_code["GAP_CONTRACT_STALE"]))
            self.assertIn("GAP_SPEND_POLICY", by_code)
            self.assertIn("GAP_OUTBOUND_HEURISTIC", by_code)
            self.assertEqual(len(by_code["GAP_OUTBOUND_HEURISTIC"]), 1)
            self.assertEqual(by_code["GAP_OUTBOUND_HEURISTIC"][0].severity, "warning")
            self.assertIn("P-002", by_code["GAP_OUTBOUND_HEURISTIC"][0].entity_id)


class PermitCliSmokeTests(unittest.TestCase):
    def test_cli_status_sign_verify_audit_revoke_queue(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            home, repo, key_file = _setup_workspace(tmp)

            # Seed draft contract with one clause
            draft_contract = {
                "schema_version": 1,
                "repo": "career-pipeline",
                "max_spend_usd": 0.0,
                "contract_status": "draft",
                "clauses": [{
                    "id": "EA-001",
                    "name": "Submit vetted apps",
                    "channel": "job_portal_submit",
                    "allowed_processes": ["P-001"],
                    "entry_sha256": "",
                    "max_per_day": 5,
                    "max_spend_usd": 0.0,
                    "validator_guards": ["G-001"],
                    "rollback_or_kill_switch": "revoke",
                    "status": "draft",
                    "signed_by": "",
                    "signed_at": "",
                    "expires_at": "",
                    "spend_override_approved": False,
                    "signature": "",
                }],
            }
            _write_file(repo / CONTRACT_FILENAME, dump_contract_toml(draft_contract))

            # Read-only status/audit/queue MUST NOT create work.db or memory.db
            rc, out, err = _run_cli(["--home", str(home), "permit", "status", "--format", "json"])
            self.assertEqual(rc, 0, err)
            self.assertEqual(json.loads(out)["repos"][0]["contract_status"], "draft")
            self.assertFalse((home / "execution" / "runtime" / "work.db").exists())
            self.assertFalse((home / "capabilities" / "memory" / "memory.db").exists())

            rc, out, err = _run_cli(["--home", str(home), "permit", "audit", "--format", "json", "--strict"])
            self.assertEqual(rc, 1)
            self.assertGreater(json.loads(out)["summary"]["errors"], 0)

            # Verify fails closed and enqueues deduplicated request
            rc, out, _ = _run_cli([
                "--home", str(home), "permit", "verify",
                "--venture", "career-pipeline", "--process", "P-001",
                "--channel", "job_portal_submit", "--key-file", str(key_file),
                "--enqueue",
            ])
            self.assertEqual(rc, 1)
            self.assertIn("DENY: CONTRACT_MISSING_OR_INACTIVE", out)

            rc, out, err = _run_cli(["--home", str(home), "permit", "queue", "--format", "json"])
            self.assertEqual(rc, 0, err)
            q = json.loads(out)
            self.assertEqual(q["count"], 1)
            self.assertEqual(q["requests"][0]["hit_count"], 1)

            # Sign refuses max_spend_usd > 0 without --allow-spend
            spend_contract = {
                **draft_contract,
                "clauses": [{**draft_contract["clauses"][0], "max_spend_usd": 2.5}],
            }
            _write_file(repo / CONTRACT_FILENAME, dump_contract_toml(spend_contract))
            rc, _, err = _run_cli([
                "--home", str(home), "permit", "sign",
                "--venture", "career-pipeline", "--clause", "EA-001",
                "--key-file", str(key_file),
            ])
            self.assertNotEqual(rc, 0)
            self.assertIn("--allow-spend", err)

            # Restore $0 draft contract and sign
            _write_file(repo / CONTRACT_FILENAME, dump_contract_toml(draft_contract))
            # Chair signs clause (open mode in scratch temp home)
            rc, out, err = _run_cli([
                "--home", str(home), "permit", "sign",
                "--venture", "career-pipeline", "--clause", "EA-001",
                "--key-file", str(key_file),
            ])
            self.assertEqual(rc, 0, err)
            self.assertIn("signed career-pipeline:EA-001", out)
            signed_cfg = tomllib.loads((repo / CONTRACT_FILENAME).read_text())
            self.assertEqual(signed_cfg["contract_status"], "active")
            self.assertTrue(signed_cfg["clauses"][0]["signature"])

            # Verify now ALLOWS (dry-run + consume)
            rc, out, err = _run_cli([
                "--home", str(home), "permit", "verify",
                "--venture", "career-pipeline", "--process", "P-001",
                "--channel", "job_portal_submit",
                "--guards-json", '{"G-001": true}',
                "--key-file", str(key_file),
            ])
            self.assertEqual(rc, 0, err)
            self.assertIn("ALLOW", out)

            # Audit strict now passes
            rc, out, err = _run_cli([
                "--home", str(home), "permit", "audit",
                "--key-file", str(key_file), "--strict",
            ])
            self.assertEqual(rc, 0, err)

            # Chair revokes clause -> verify denies immediately
            rc, out, err = _run_cli([
                "--home", str(home), "permit", "revoke",
                "--venture", "career-pipeline", "--clause", "EA-001",
                "--reason", "emergency pause",
            ])
            self.assertEqual(rc, 0, err)
            self.assertIn("revoked", out)

            rc, out, _ = _run_cli([
                "--home", str(home), "permit", "verify",
                "--venture", "career-pipeline", "--process", "P-001",
                "--channel", "job_portal_submit",
                "--guards-json", '{"G-001": true}',
                "--key-file", str(key_file),
            ])
            self.assertEqual(rc, 1)
            self.assertIn("DENY: CLAUSE_UNAPPROVED_OR_EXPIRED", out)


if __name__ == "__main__":
    unittest.main()
