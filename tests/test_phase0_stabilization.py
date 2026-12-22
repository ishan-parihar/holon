"""Focused unit tests for Phase 0 emergency stabilization, telemetry integrity, and live repair."""

from __future__ import annotations

import shutil
import sqlite3
import tempfile
import tomllib
import unittest
from collections import namedtuple
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from holon.core import circuit, db
from holon.execution import drivers
from holon.execution.org import normalize_authority_subject
from holon.execution.service import Kernel
from holon.integrity import doctor
from tests.helpers import KernelCase
from tools import phase0_live_repair

REPO = Path(__file__).resolve().parents[1]
DiskUsage = namedtuple("DiskUsage", ["total", "used", "free"])


class SQLiteDurabilityAndDiskGuardTests(KernelCase):
    def test_db_pragmas_synchronous_full_and_busy_timeout(self):
        conn = db.connect(self.home.root / "durability_test.db", readonly=False)
        try:
            sync = conn.execute("PRAGMA synchronous").fetchone()[0]
            busy = conn.execute("PRAGMA busy_timeout").fetchone()[0]
            self.assertEqual(sync, 2, "PRAGMA synchronous must be FULL (2)")
            self.assertGreaterEqual(busy, 30000, "busy_timeout must be >= 30000 ms")
        finally:
            db.close(conn)

        cb_store = circuit._Store(self.home.root / "circuit.db")
        with cb_store._connect() as cconn:
            self.assertEqual(cconn.execute("PRAGMA synchronous").fetchone()[0], 2)
            self.assertGreaterEqual(cconn.execute("PRAGMA busy_timeout").fetchone()[0], 30000)

    def test_doctor_disk_space_thresholds(self):
        findings: list[tuple[str, str, str]] = []

        def add(sev: str, check: str, msg: str) -> None:
            findings.append((sev, check, msg))

        with patch("shutil.disk_usage", return_value=DiskUsage(1000, 920, 80)):
            doctor._disk_space(self.k, add)
        self.assertEqual([(s, c) for s, c, _ in findings], [("error", "disk.low")])

        findings.clear()
        with patch("shutil.disk_usage", return_value=DiskUsage(1000, 870, 130)):
            doctor._disk_space(self.k, add)
        self.assertEqual([(s, c) for s, c, _ in findings], [("warning", "disk.low")])

        findings.clear()
        with patch("shutil.disk_usage", return_value=DiskUsage(1000, 500, 500)):
            doctor._disk_space(self.k, add)
        self.assertEqual(findings, [])


class TelemetryAndPricingTests(KernelCase):
    def _write_jcode_driver(self):
        drv_dir = self.home.root / "config" / "drivers"
        drv_dir.mkdir(parents=True, exist_ok=True)
        (drv_dir / "jcode.toml").write_text((REPO / "adapters" / "jcode" / "driver.toml").read_text())

    def test_jcode_driver_usage_line_supports_optional_cost(self):
        cfg = tomllib.loads((REPO / "adapters" / "jcode" / "driver.toml").read_text())
        pat = cfg["usage_line"]
        u_no_cost = drivers.usage_from_lines(pat, "token_usage input=1000 output=200\n", cumulative=True)
        self.assertEqual(u_no_cost, {"tokens_in": 1000, "tokens_out": 200, "tokens_total": None, "cost": None})
        u_cost = drivers.usage_from_lines(pat, "token_usage input=1000 output=200 cost=0.042\n", cumulative=True)
        self.assertEqual(u_cost, {"tokens_in": 1000, "tokens_out": 200, "tokens_total": None, "cost": 0.042})

    def test_run_usage_parses_stderr_and_pricing_fallback(self):
        self._write_jcode_driver()
        cases = [
            ("run_stderr", "--- stdout ---\nok\n--- stderr ---\ntoken_usage input=1000000 output=500000\n",
             {"tokens_in": 1000000, "tokens_out": 500000, "cost": None}),
            ("run_stdout", "--- stdout ---\ntoken_usage input=1000 output=200 cost=0.12\n--- stderr ---\n\n",
             {"tokens_in": 1000, "tokens_out": 200, "cost": 0.12}),
            ("run_both_echo", "--- stdout ---\ntoken_usage input=400 output=100\n--- stderr ---\ntoken_usage input=400 output=100\n",
             {"tokens_in": 400, "tokens_out": 100, "cost": None}),
            ("run_markerless", "token_usage input=300 output=50\n",
             {"tokens_in": 300, "tokens_out": 50, "cost": None}),
        ]
        for rid, log_text, expected in cases:
            rd = self.home.run_dir(rid)
            rd.mkdir(parents=True, exist_ok=True)
            (rd / "driver.log").write_text(log_text)
            got = self.k._run_usage({"id": rid, "driver": "jcode"}, {})
            self.assertEqual(got["tokens_in"], expected["tokens_in"], rid)
            self.assertEqual(got["tokens_out"], expected["tokens_out"], rid)
            self.assertEqual(got.get("cost"), expected["cost"], rid)

        # With [pricing.models."<model>"] configured, missing cost is computed deterministically.
        self.k.config["pricing"] = {
            "models": {"test-model": {"input_per_1m": 2.0, "output_per_1m": 8.0}}
        }
        got_priced = self.k._run_usage(
            {"id": "run_stderr", "driver": "jcode"},
            {"model": "test-model"},
        )
        self.assertAlmostEqual(got_priced["cost"], 6.0, places=6)

        # Mirror dedupe on non-cumulative usage lines keeps distinct calls without double-counting echoes.
        pat = r"in=(?P<tokens_in>\d+) out=(?P<tokens_out>\d+)"
        log = "--- stdout ---\nin=10 out=5\n--- stderr ---\nin=10 out=5\nin=20 out=10\n"
        deduped = Kernel._usage_from_driver_log(pat, log, cumulative=False)
        self.assertEqual(deduped["tokens_in"], 30)
        self.assertEqual(deduped["tokens_out"], 15)


class AuthorityNormalizationTests(KernelCase):
    def test_authority_subject_normalization_and_dedupe(self):
        self.assertEqual(normalize_authority_subject("chair"), "chair")
        self.assertEqual(normalize_authority_subject("emp_ABC"), "emp:emp_ABC")
        self.assertEqual(normalize_authority_subject("emp:emp_ABC"), "emp:emp_ABC")
        self.assertEqual(normalize_authority_subject("emp:emp:emp_ABC"), "emp:emp_ABC")

        emp_id = self.dev1
        self.k.set_authority(emp_id, "*", 3, "grant bare id", requested_by="chair", force=True)
        self.k.set_authority(f"emp:{emp_id}", "*", 2, "demote prefixed", requested_by="chair", force=True)

        rows = self.k.wconn.execute(
            "SELECT approver, max_grade FROM authority WHERE approver LIKE ?", (f"%{emp_id}%",)
        ).fetchall()
        self.assertEqual([(r[0], r[1]) for r in rows], [(f"emp:{emp_id}", 2)])
        self.assertEqual(self.k.org.authority_of(emp_id, None), 2)
        self.assertEqual(self.k.org.authority_of(f"emp:{emp_id}", None), 2)

        # Simulate pre-existing duplicate rows and verify deduplicate_authority keeps strictest grade.
        with db.write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT OR REPLACE INTO authority VALUES (?,?,?,?,?)",
                (emp_id, "demo", 3, "2026-01-01T00:00:00.000000Z", "stale bare row"),
            )
            self.k.wconn.execute(
                "INSERT OR REPLACE INTO authority VALUES (?,?,?,?,?)",
                (f"emp:{emp_id}", "demo", 1, "2026-01-02T00:00:00.000000Z", "demoted row"),
            )
        dry = self.k.org.deduplicate_authority(dry_run=True)
        self.assertEqual(len(dry), 1)
        self.assertEqual(dry[0]["kept_grade"], 1)
        applied = self.k.org.deduplicate_authority(dry_run=False)
        self.assertEqual(len(applied), 1)
        demo_rows = self.k.wconn.execute(
            "SELECT approver, max_grade FROM authority WHERE task_class='demo'"
        ).fetchall()
        self.assertEqual([(r[0], r[1]) for r in demo_rows], [(f"emp:{emp_id}", 1)])


class IncidentCooldownAndRefineSkillTests(KernelCase):
    config = "incident_mint_cooldown_h = 6\nincident_mints_per_cause_per_day = 5\n"

    def test_closed_incident_without_mint_last_setting_stays_suppressed_in_cooldown(self):
        inc = self.k._incident("Incident: runs keep failing on tsk_xyz", "boom")["incident"]
        self.k.work._finish(self.k.work.get(inc), "cancelled", "noise", actor="kernel")
        key = self.k.incident_key("Incident: runs keep failing on tsk_xyz")
        with db.write_txn(self.k.wconn):
            self.k.wconn.execute("DELETE FROM settings WHERE key=?", (f"mint_last:{key}",))
        self.assertIsNone(self.k._incident("Incident: runs keep failing on tsk_xyz", "boom again"))

        # Once updated_at ages past cooldown, re-mint is allowed.
        old = (datetime.now(timezone.utc) - timedelta(hours=7)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with db.write_txn(self.k.wconn):
            self.k.wconn.execute("UPDATE tasks SET updated_at=? WHERE id=?", (old, inc))
        self.assertIsNotNone(self.k._incident("Incident: runs keep failing on tsk_xyz", "boom later"))

    def test_refine_skill_header_count_matches_rendered_evidence_rows(self):
        # Seed run_skills and mock skill_evidence with duplicate + >5 failures.
        with db.write_txn(self.k.wconn):
            eng_id = self.k.org.dept("eng")["id"]
            self.k.wconn.execute(
                "INSERT INTO run_skills (run_id, skill, dept) VALUES ('run_seed', 'holon-executor', ?)",
                (eng_id,),
            )
        fake_ev = {
            "skill": "holon-executor",
            "runs": 8,
            "done": 1,
            "failed": 7,
            "verify_fails": [
                {"work": f"tsk_{i}", "note": f"failure note {i}"} for i in range(6)
            ] + [{"work": "tsk_0", "note": "failure note 0"}],
            "reworked": [],
            "learned": ["run_1: learned something"],
            "last": None,
        }
        with patch.object(self.k, "skill_evidence", return_value=fake_ev):
            out = self.k._skill_refinements()
        self.assertEqual(len(out), 1)
        task = self.k.work.get(out[0]["refinement"])
        intent = task["intent"]
        self.assertIn("6 run(s) that loaded it failed verification", intent)
        self.assertIn("Verifier failures (6):", intent)
        block = intent.split("Verifier failures (6):\n", 1)[1].split("\n\nWhat those runs learned:", 1)[0]
        bullets = [ln for ln in block.splitlines() if ln.startswith("- ")]
        self.assertEqual(len(bullets), 6)


class RepoHygieneAndLiveRepairTests(unittest.TestCase):
    def test_legacy_dashboard_removed_and_genome_ledger_updated(self):
        self.assertFalse((REPO / "adapters" / "deepseek-harness" / "dashboard").exists())
        self.assertTrue((REPO / "adapters" / "web" / "server.py").exists())
        genome_cfg = tomllib.loads((REPO / "genome.toml").read_text())
        self.assertIn("docs/REGRESSION.md", genome_cfg["paths"]["ledger"])

    def test_phase0_live_repair_dry_run_and_apply_on_fixture(self):
        with tempfile.TemporaryDirectory(prefix="holon-p0-fixture-") as tmp:
            home = Path(tmp)
            work_db = home / "execution" / "runtime" / "work.db"
            work_db.parent.mkdir(parents=True, exist_ok=True)
            conn = db.connect(work_db, readonly=False)
            conn.executescript(
                """
                CREATE TABLE authority (
                    approver TEXT, task_class TEXT, max_grade INTEGER, updated_at TEXT, reason TEXT,
                    PRIMARY KEY (approver, task_class)
                );
                CREATE TABLE tasks (
                    id TEXT PRIMARY KEY, stage TEXT, task_class TEXT, title TEXT, status TEXT,
                    intent TEXT, created_at TEXT, updated_at TEXT
                );
                """
            )
            conn.execute(
                "INSERT INTO authority VALUES ('emp_CEO', '*', 3, '2026-01-01T00:00:00Z', 'old')"
            )
            conn.execute(
                "INSERT INTO authority VALUES ('emp:emp_CEO', '*', 2, '2026-01-02T00:00:00Z', 'demoted')"
            )
            conn.execute(
                "INSERT INTO tasks VALUES ('inc_1', NULL, 'incident', 'Incident: runs keep failing on tsk_a', "
                "'open', 'x', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
            )
            conn.execute(
                "INSERT INTO tasks VALUES ('inc_2', NULL, 'incident', 'ops: Incident: runs keep failing on tsk_a', "
                "'open', 'x', '2026-01-02T00:00:00Z', '2026-01-02T00:00:00Z')"
            )
            conn.execute(
                "INSERT INTO tasks VALUES ('ref_1', NULL, 'skill-refinement', 'Refine skill: x', "
                "'open', 'The skill `x` needs refining: 3 run(s) that loaded it failed verification.\n\n"
                "Verifier failures:\n- t1: a\n- t2: b\n', '2026-01-02T00:00:00Z', '2026-01-02T00:00:00Z')"
            )
            db.close(conn)

            # Create stale artifacts.
            stale_corrupt = home / "memory.db.corrupt-123.bak"
            stale_corrupt.write_bytes(b"corrupt")
            stale_cfg = home / "holon.toml.bak.1"
            stale_cfg.write_text("x = 1\n")
            stray_mem = home / "execution" / "runtime" / "memory.db"
            stray_mem.write_bytes(b"")
            legacy_hb = home / "telegram-heartbeat"
            legacy_hb.write_text("old")

            # Dry-run mutates nothing.
            dry = phase0_live_repair.run_repair(home, apply=False)
            self.assertEqual(dry["mode"], "dry-run")
            self.assertEqual(len(dry["authority_duplicates"]), 1)
            self.assertEqual(dry["incidents"]["redundant_open_incidents"], 1)
            self.assertEqual(len(dry["contradictory_refine_skill_tasks"]), 1)
            self.assertEqual(len(dry["stale_artifacts"]), 4)
            self.assertTrue(stale_corrupt.exists())

            # Apply with quarantine + archive creates online backup and fixes state.
            applied = phase0_live_repair.run_repair(
                home, apply=True, quarantine_stale=True, archive_duplicates=True
            )
            self.assertTrue(Path(applied["applied"]["backup_path"]).is_file())
            self.assertEqual(applied["applied"]["authority_merged"], 1)
            self.assertEqual(applied["applied"]["archived_incidents"], 1)
            self.assertEqual(len(applied["applied"]["quarantined"]), 4)
            self.assertFalse(stale_corrupt.exists())
            self.assertTrue((home / "var" / "quarantine" / "phase0" / "memory.db.corrupt-123.bak").is_file())

            chk = sqlite3.connect(work_db)
            try:
                auth_rows = chk.execute("SELECT approver, max_grade FROM authority").fetchall()
                self.assertEqual(auth_rows, [("emp:emp_CEO", 2)])
                inc_rows = chk.execute(
                    "SELECT id, status FROM tasks WHERE task_class='incident' ORDER BY id"
                ).fetchall()
                self.assertEqual(inc_rows, [("inc_1", "cancelled"), ("inc_2", "open")])
            finally:
                chk.close()


if __name__ == "__main__":
    unittest.main()
