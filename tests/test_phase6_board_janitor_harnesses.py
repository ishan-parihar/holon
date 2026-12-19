"""Phase 6 verification: Boardroom Pack, Directory Janitor, Cold-Start Briefs & Harness Shims."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from holon.capabilities.brief import compile_brief, detect_altitude_from_cwd
from holon.core.topology import TopologyPaths
from holon.planes.evolution import constitutional_gate, crystallize, cycle, scheduler
from holon.planes.governance import board, gate_queue
from holon.planes.immune import incidents as immune_incidents
from holon.planes.platform import control_config, harnesses, janitor
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_service, scaffold_venture


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_obj(repo: Path, oid: str, title: str, state: str = "proposed", *, inverse: str = "0 replies in 14 days") -> Path:
    p = repo / "objectives" / f"{oid.lower()}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        f"---\n"
        f"id: {oid}\n"
        f"kind: objective\n"
        f"state: {state}\n"
        f"title: {title}\n"
        f"level: unit\n"
        f"specific: Send 10 vetted applications per week\n"
        f"measurable: 10 applications/week with 15% reply rate\n"
        f"horizon: weekly\n"
        f"inverse_failure: {inverse}\n"
        f"---\n\n"
        f"# {title}\n\n"
        f"Objective body stays verbatim.\n",
        encoding="utf-8",
    )
    return p


def _make_workspace(tmp: Path) -> tuple[Path, Path, Path, Path]:
    home = tmp / "home"
    init_workspace(home)
    v_career = scaffold_venture(home, "career-pipeline", subscribed_services=("opportunity-recon",))
    v_free = scaffold_venture(home, "freelance-agency")
    s_recon = scaffold_service(home, "opportunity-recon")
    (v_career / "scripts" / "apply_jobs.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (v_career / "processes" / "P-001").mkdir(parents=True, exist_ok=True)
    (v_career / "processes" / "P-001" / "process.md").write_text(
        "---\nid: P-001\nkind: process\nstate: active\ntitle: Job submitter\nlane: agent\n"
        "entry: scripts/apply_jobs.py\nexternal_action_clause: EA-001\n"
        "relations:\n  enacts:\n    - OB-001\n---\n",
        encoding="utf-8",
    )
    return home, v_career, v_free, s_recon


class TestPhase6BoardJanitorHarnesses(unittest.TestCase):
    def test_board_pack_immutability_budget_evidence_and_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home, v_career, _v_free, _s_recon = _make_workspace(Path(td))
            _write_obj(v_career, "OB-001", "Hit 10 weekly applications", state="proposed")
            _write_obj(v_career, "OB-002", "Keep response SLA under 24h", state="draft")

            # Seed Phase 4 pending gate request.
            gate_db = gate_queue.default_gate_db_path(home)
            gate_queue.enqueue_request(
                gate_db,
                repo="venture:career-pipeline",
                action_kind="external_action",
                target_id="EA-001",
                process_id="P-001",
                reason_code="INVALID_SIGNATURE",
                summary="Unsigned EA-001 blocked",
            )

            # Seed Phase 5 cross-venture immune cluster across 2 ventures.
            imm_db = immune_incidents.default_immune_db_path(home)
            immune_incidents.record_failure(
                imm_db,
                repo="venture:career-pipeline",
                process_id="P-001",
                failure_class="timeout",
                error_text="API timeout 2026-12-19T10:00:00Z pid=101",
                title="Upstream API timeout",
            )
            immune_incidents.record_failure(
                imm_db,
                repo="venture:freelance-agency",
                process_id="P-002",
                failure_class="timeout",
                error_text="API timeout 2026-12-19T10:05:00Z pid=202",
                title="Upstream API timeout",
            )

            # Seed Phase 5 graduated crystallization trial + kernel mutation row.
            cry_db = crystallize.default_crystallize_db_path(home)
            tr = crystallize.create_trial(
                cry_db,
                repo="venture:career-pipeline",
                process_id="P-001",
                script_path="scripts/apply_jobs.py",
                est_tokens_saved_per_wk=12000,
                est_cost_saved_per_wk_usd=0.45,
            )
            import sqlite3
            conn = sqlite3.connect(cry_db)
            conn.execute("UPDATE crystallization_trials SET status='graduated' WHERE id=?", (tr["id"],))
            conn.commit()
            conn.close()

            kg_db = constitutional_gate.default_kernel_gate_db_path(home)
            conn = sqlite3.connect(kg_db)
            conn.execute(
                "CREATE TABLE IF NOT EXISTS kernel_mutations ("
                "id TEXT PRIMARY KEY, branch TEXT NOT NULL, worktree_path TEXT NOT NULL, "
                "base_commit TEXT NOT NULL, candidate_commit TEXT, rollback_tag TEXT, "
                "status TEXT NOT NULL, gates_json TEXT NOT NULL, slo_baseline_json TEXT NOT NULL, "
                "slo_canary_json TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            conn.execute(
                "INSERT INTO kernel_mutations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("km-001", "evo/kernel/km-001", "/tmp/wt", "abc", "def", "pre-evo-km-001",
                 "promoted", "{}", "{}", "{}", "perf", "2026-12-19T00:00:00Z", "2026-12-19T00:00:00Z"),
            )
            conn.commit()
            conn.close()

            now = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
            tel_rows = [
                {"process_qid": "venture:career-pipeline:P-001", "lane": "script", "runs": 1, "status": "ok", "tokens_in": 0, "cost_usd": 0.0},
                {"process_qid": "venture:career-pipeline:P-001", "lane": "agent", "runs": 1, "status": "ok", "tokens_in": 5000, "cost_usd": 0.12},
            ]
            pack1 = board.generate_board_pack(home, now=now, telemetry_rows=tel_rows, budget_chars=24000)
            p1_id = pack1["pack_id"]
            p1_dir = Path(pack1["pack_dir"])
            self.assertRegex(p1_id, r"^BP-2026-W\d{2}$")
            self.assertLessEqual(len(pack1["markdown"]), 24000)
            self.assertTrue((p1_dir / "BOARD_PACK.md").is_file())
            self.assertTrue((p1_dir / "board_pack.json").is_file())
            for ev_name in (
                "gap_report.json",
                "gate_queue.json",
                "immune_clusters.json",
                "autonomy_leverage.json",
                "kernel_mutations.json",
            ):
                self.assertTrue((p1_dir / "evidence" / ev_name).is_file(), f"missing {ev_name}")

            bp = json.loads((p1_dir / "board_pack.json").read_text(encoding="utf-8"))
            self.assertEqual(bp["scorecard"]["cross_venture_clusters"], 1)
            self.assertEqual(bp["scorecard"]["leverage_pct"], 50.0)
            self.assertEqual(bp["autonomous_fyi"]["graduated_trials"], 1)
            self.assertEqual(bp["autonomous_fyi"]["mutations_promoted"], 1)
            self.assertGreaterEqual(len(bp["decisions"]), 3)  # 1 gate + 2 objectives
            self.assertIn("opportunity-recon", pack1["markdown"])
            self.assertIn("career-pipeline", pack1["markdown"])

            # Second pack in same week auto-suffixes -02 without overwriting first pack!
            p1_hash = _sha256(p1_dir / "BOARD_PACK.md")
            pack2 = board.generate_board_pack(home, now=now, telemetry_rows=tel_rows, budget_chars=1800)
            self.assertEqual(pack2["pack_id"], f"{p1_id}-02")
            self.assertEqual(_sha256(p1_dir / "BOARD_PACK.md"), p1_hash)
            self.assertLessEqual(len(pack2["markdown"]), 1800)

            prompt = board.render_boardroom_prompt(p1_dir)
            self.assertIn("Board Pack", prompt)
            self.assertIn("holon board decide", prompt)

    def test_board_decisions_authority_audit_chain_and_ob_transitions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home, v_career, _v_free, _s_recon = _make_workspace(Path(td))
            ob1 = _write_obj(v_career, "OB-001", "Approve me", state="proposed")
            ob2 = _write_obj(v_career, "OB-002", "Defer me", state="proposed")
            ob3 = _write_obj(v_career, "OB-003", "Reject me", state="proposed")

            gate_db = gate_queue.default_gate_db_path(home)
            req = gate_queue.enqueue_request(
                gate_db,
                repo="venture:career-pipeline",
                action_kind="external_action",
                target_id="EA-001",
                process_id="P-001",
                reason_code="INVALID_SIGNATURE",
                summary="Approve EA-001",
            )
            pack = board.generate_board_pack(home, now=datetime(2026, 12, 19, tzinfo=timezone.utc))
            pid = pack["pack_id"]
            decs = pack["board_pack"]["decisions"]
            d_gate = next(d for d in decs if d.get("gate_request_id") == req["id"])
            d_ob1 = next(d for d in decs if d.get("target_id", "").endswith("OB-001"))
            d_ob2 = next(d for d in decs if d.get("target_id", "").endswith("OB-002"))
            d_ob3 = next(d for d in decs if d.get("target_id", "").endswith("OB-003"))

            # Lower altitudes strictly denied!
            for bad_alt in ("ceo", "hod", "emp"):
                with self.assertRaises(PermissionError):
                    board.record_board_decision(home, pid, d_ob1["id"], "approve", "nope", actor_altitude=bad_alt)

            board.record_board_decision(home, pid, d_gate["id"], "approve", "signed ok", actor_altitude="chair")
            board.record_board_decision(home, pid, d_ob1["id"], "approve", "clear SMART", actor_altitude="board")
            board.record_board_decision(home, pid, d_ob2["id"], "defer", "next week", actor_altitude="chair")
            board.record_board_decision(home, pid, d_ob3["id"], "reject", "weak premise", actor_altitude="chair")

            # Gate queue row updated.
            reqs = gate_queue.list_requests(gate_db, status="all", readonly=True)
            self.assertEqual(next(r for r in reqs if r["id"] == req["id"])["status"], "approved")

            # OB-001 approved while preserving body; OB-002/OB-003 untouched!
            t1 = ob1.read_text(encoding="utf-8")
            self.assertIn("state: approved", t1)
            self.assertIn("Objective body stays verbatim.", t1)
            self.assertIn("state: proposed", ob2.read_text(encoding="utf-8"))
            self.assertIn("state: proposed", ob3.read_text(encoding="utf-8"))

            # Verify hash-chained decisions.jsonl integrity.
            log_path = TopologyPaths(home).holding / "board" / "decisions.jsonl"
            lines = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertEqual(len(lines), 4)
            prev = "0" * 64
            for rec in lines:
                self.assertEqual(rec["prev_hash"], prev)
                rec_hash = rec.pop("record_hash")
                canon = json.dumps(rec, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
                self.assertEqual(hashlib.sha256(canon.encode("utf-8")).hexdigest(), rec_hash)
                prev = rec_hash

            # BOARD_MINUTES.md updated.
            minutes = (TopologyPaths(home).holding / "board" / "BOARD_MINUTES.md").read_text(encoding="utf-8")
            self.assertIn("OB-001", minutes)
            self.assertIn("**approve**", minutes)
            self.assertIn("**defer**", minutes)
            self.assertIn("**reject**", minutes)

    def test_janitor_all_6_classes_protections_and_lossless_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home, v_career, _v_free, _s_recon = _make_workspace(Path(td))
            # 1. Stray tmp/bak
            f_tmp = v_career / "scratch.tmp"
            f_tmp.write_bytes(b"temporary bytes 123")
            f_ref_bak = v_career / "keep_ref.bak"
            f_ref_bak.write_text("still referenced by script", encoding="utf-8")
            (v_career / "scripts" / "reader.py").write_text("NAME = 'keep_ref.bak'\n", encoding="utf-8")
            # 2. Misplaced doc
            f_doc = v_career / "report-weekly.md"
            f_doc.write_text("# loose report\n", encoding="utf-8")
            # 3. Oversized media
            f_media = v_career / "demo.mp4"
            f_media.write_bytes(b"\x00\x01VIDEO" * 100)
            # 4. Stray process artifact
            p_dir = v_career / "processes" / "P-001"
            f_plog = p_dir / "run.log"
            f_plog.write_text("stdout line\n", encoding="utf-8")
            # 5. Empty dir + broken symlink
            empty_dir = v_career / "orphan_empty"
            empty_dir.mkdir()
            broken_link = v_career / "dangling_link"
            os.symlink("/nonexistent/path/for/test", broken_link)
            # 6. Secret (ALERT ONLY — NEVER moved!)
            f_secret = v_career / "api.key"
            f_secret.write_text("super-secret-placeholder", encoding="utf-8")

            # Protected files must never appear as movable.
            protected_obj = _write_obj(v_career, "OB-999", "Protected", state="active")
            protected_contract = v_career / "external_actions.contract.toml"
            protected_contract.write_text("schema_version = 1\ncontract_status = 'draft'\n", encoding="utf-8")

            orig_hashes = {
                f_tmp: _sha256(f_tmp),
                f_doc: _sha256(f_doc),
                f_media: _sha256(f_media),
                f_plog: _sha256(f_plog),
            }

            plan = janitor.scan_workspace(home, max_git_blob_mb=5.0)
            cats = plan.counts_by_category()
            self.assertIn(janitor.CAT_STRAY_TMP_OR_BAK, cats)
            self.assertIn(janitor.CAT_MISPLACED_DOC, cats)
            self.assertIn(janitor.CAT_OVERSIZED_MEDIA, cats)
            self.assertIn(janitor.CAT_STRAY_PROCESS, cats)
            self.assertIn(janitor.CAT_EMPTY_DIR, cats)
            self.assertIn(janitor.CAT_BROKEN_SYMLINK, cats)
            self.assertIn(janitor.CAT_SECRET_IN_REPO, cats)

            # Verify referenced file blocked & secret alert-only.
            ref_item = next(f for f in plan.findings if f.rel_path == "keep_ref.bak")
            self.assertTrue(ref_item.blocked_referenced)
            self.assertFalse(ref_item.auto_movable)
            sec_item = next(f for f in plan.findings if f.rel_path == "api.key")
            self.assertEqual(sec_item.category, janitor.CAT_SECRET_IN_REPO)
            self.assertFalse(sec_item.auto_movable)

            # Apply quarantine.
            applied = janitor.apply_janitor_plan(home, plan, batch_id="JB-TEST-01")
            self.assertGreaterEqual(applied["moved_count"], 6)
            self.assertFalse(f_tmp.exists())
            self.assertFalse(f_doc.exists())
            self.assertFalse(f_media.exists())
            self.assertFalse(f_plog.exists())
            self.assertFalse(empty_dir.exists())
            self.assertFalse(broken_link.is_symlink())
            # Media lands in var/media/<slug>/
            self.assertTrue((TopologyPaths(home).media("career-pipeline") / "demo.mp4").is_file())
            # Secret, referenced file, and protected files untouched!
            self.assertTrue(f_secret.is_file())
            self.assertTrue(f_ref_bak.is_file())
            self.assertTrue(protected_obj.is_file())
            self.assertTrue(protected_contract.is_file())

            # Rollback restores 100% SHA-256 byte-identical!
            rb = janitor.rollback_janitor_batch(home, "JB-TEST-01")
            self.assertTrue(rb["ok"])
            self.assertEqual(rb["error_count"], 0)
            for path, digest in orig_hashes.items():
                self.assertTrue(path.is_file(), f"missing restored file {path}")
                self.assertEqual(_sha256(path), digest, f"sha256 mismatch for {path}")
            self.assertTrue(empty_dir.is_dir())
            self.assertTrue(broken_link.is_symlink())

    def test_compile_brief_cwd_detection_and_budget_priorities(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home, v_career, _v_free, _s_recon = _make_workspace(Path(td))
            _write_obj(v_career, "OB-001", "Ship 10 vetted apps/wk", state="active")

            self.assertEqual(detect_altitude_from_cwd(home, home / "holding" / "board"), ("board", "holding"))
            self.assertEqual(detect_altitude_from_cwd(home, home / "holding"), ("ceo", "holding"))
            self.assertEqual(detect_altitude_from_cwd(home, home), ("ceo", "holding"))
            self.assertEqual(detect_altitude_from_cwd(home, v_career), ("hod", "career-pipeline"))
            self.assertEqual(
                detect_altitude_from_cwd(home, v_career / "processes" / "P-001"),
                ("emp", "career-pipeline:P-001"),
            )

            full = compile_brief(home, cwd=v_career / "processes" / "P-001", budget_chars=16000)
            self.assertEqual(full["altitude"], "emp")
            self.assertEqual(full["scope"], "career-pipeline:P-001")
            self.assertLessEqual(len(full["markdown"]), 16000)
            self.assertIn("Role Charter & Authority", full["markdown"])
            self.assertIn("Objective Compass", full["markdown"])
            self.assertIn("apply_jobs.py", full["markdown"])
            self.assertIn("Canonical Write Paths", full["markdown"])

            tight = compile_brief(home, cwd=v_career / "processes" / "P-001", budget_chars=1400)
            self.assertLessEqual(len(tight["markdown"]), 1400)
            # Even under tight budget, Authority + Objective + Inventory + Write Paths remain!
            self.assertIn("Role Charter & Authority", tight["markdown"])
            self.assertIn("Objective Compass", tight["markdown"])
            self.assertIn("Canonical Write Paths", tight["markdown"])

    def test_harness_shims_idempotent_and_probe_graceful(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "demo-venture"
            repo.mkdir()
            custom_agents = "# My Custom Notes\n\nKeep this untouched.\n"
            (repo / "AGENTS.md").write_text(custom_agents, encoding="utf-8")

            r1 = harnesses.render_harness_shims(repo, altitude="ceo", scope="holding")
            self.assertTrue(all(f["changed"] for f in r1["files"]))
            agents_text = (repo / "AGENTS.md").read_text(encoding="utf-8")
            claude_text = (repo / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertIn("Keep this untouched.", agents_text)
            self.assertIn("holon brief --auto-detect-cwd .", agents_text)
            self.assertIn("BOARD_PACK.md", agents_text)
            self.assertIn("AGENTS.md", claude_text)
            self.assertNotIn("Write paths:", claude_text)

            # Second run is strictly idempotent.
            r2 = harnesses.render_harness_shims(repo, altitude="ceo", scope="holding")
            self.assertTrue(all(not f["changed"] for f in r2["files"]))
            self.assertEqual((repo / "AGENTS.md").read_text(encoding="utf-8"), agents_text)

            # Live probe handles dormant missing binary cleanly & flags unisolated memory driver.
            rows = harnesses.probe_harnesses()
            by_id = {r["id"]: r for r in rows}
            self.assertIn("antigravity", by_id)
            if not by_id["antigravity"]["installed"]:
                self.assertEqual(by_id["antigravity"]["status"], "dormant")
            self.assertIn("operant", by_id)
            self.assertFalse(by_id["operant"]["memory_isolated"])

    def test_control_config_and_cycle_coordinator(self) -> None:
        cfg_ok, errs_ok = control_config.validate_control_config({})
        self.assertEqual(errs_ok, [])
        self.assertEqual(cfg_ok["evolution"]["emp_ops_n"], 5)
        self.assertEqual(cfg_ok["board"]["budget_chars"], 24000)

        _, errs_bad = control_config.validate_control_config({
            "immune": {"immune_max_pct": 80, "evolution_min_pct": 30},
            "evolution": {"emp_ops_n": 0},
            "janitor": {"max_git_blob_mb": 0.2},
            "board": {"budget_chars": 500},
        })
        self.assertGreaterEqual(len(errs_bad), 4)

        with tempfile.TemporaryDirectory() as td:
            home, _v_career, _v_free, _s_recon = _make_workspace(Path(td))
            evo_db = scheduler.default_evolution_db_path(home)
            scheduler.register_scope(evo_db, "emp", "career-pipeline:P-001")
            res = cycle.run_control_plane_cycle(home, total_slots=10, operational_demand=10, readonly=True)
            self.assertTrue(res["ok"])
            self.assertEqual(sum(res["allocation"].values()), 10)
            self.assertTrue(res["board_pack"]["stale"])  # no pack yet

    def test_cli_db_free_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home, v_career, _v_free, _s_recon = _make_workspace(Path(td))
            _write_obj(v_career, "OB-001", "CLI smoke objective", state="proposed")
            pack = board.generate_board_pack(home, now=datetime(2026, 12, 19, tzinfo=timezone.utc))
            pid = pack["pack_id"]

            for args in (
                ("board", "list", "--format", "json"),
                ("board", "show", pid, "--format", "json"),
                ("board", "prompt", pid),
                ("janitor", "scan", "--format", "json"),
                ("brief", "--auto-detect-cwd", str(v_career), "--format", "json"),
                ("harness", "status", "--format", "json"),
            ):
                cp = subprocess.run(
                    [sys.executable, "-m", "holon", "--home", str(home), *args],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(cp.returncode, 0, f"cmd {args} failed: {cp.stderr}\n{cp.stdout}")
            # Confirm DB-free fast path never created legacy work.db!
            self.assertFalse((home / "work.db").exists())


if __name__ == "__main__":
    unittest.main()
