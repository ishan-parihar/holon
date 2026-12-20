"""Phase 5 verification: anti-starvation immune plane, N-ops evolution engine,
subprocess crystallization, real git-worktree Constitutional Gate & `holon evolve` CLI.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.planes.evolution import (
    CrystallizationPolicy,
    EvolutionPolicy,
    autonomy_leverage_report,
    compile_evolution_brief,
    create_trial,
    evaluate_due,
    evaluate_post_swap_watchdog,
    graduate_trial,
    list_mutations,
    list_trials,
    prepare_worktree,
    promote_mutation,
    promote_to_shadow,
    rank_candidates,
    record_op,
    record_replay,
    record_review_completed,
    record_shadow_observation,
    record_sub_review,
    register_scope,
    rollback_trial,
    run_constitutional_checks,
    verify_equivalence,
)
from holon.planes.evolution import (
    constitutional_gate as cgate_mod,
    crystallize as cry_mod,
    scheduler as sched_mod,
)
from holon.planes.immune import (
    LaneConfig,
    allocate_slots,
    close_incident,
    detect_cross_venture_clusters,
    incidents as inc_mod,
    list_incidents,
    normalize_error_signature,
    record_failure,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _init_git_repo(repo: Path, *, include_imports_checker: bool = False) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@holon.local")
    _git(repo, "config", "user.name", "Holon Test")
    (repo / "holon" / "planes" / "evolution").mkdir(parents=True, exist_ok=True)
    (repo / "holon" / "planes" / "governance").mkdir(parents=True, exist_ok=True)
    (repo / "holon" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "holon" / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    (repo / "holon" / "planes" / "evolution" / "constitutional_gate.py").write_text(
        "# protected sentinel\n", encoding="utf-8"
    )
    (repo / "holon" / "planes" / "governance" / "authority.py").write_text(
        "# protected authority\n", encoding="utf-8"
    )
    (repo / "holon" / "planes" / "governance" / "contracts.py").write_text(
        "# protected contracts\n", encoding="utf-8"
    )
    if include_imports_checker:
        imp_dir = repo / "holon" / "integrity"
        imp_dir.mkdir(parents=True, exist_ok=True)
        (imp_dir / "__init__.py").write_text("", encoding="utf-8")
        shutil.copy2(REPO_ROOT / "holon" / "integrity" / "imports.py", imp_dir / "imports.py")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "initial baseline")


class Phase5EvolutionEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="holon-p5-")
        # TemporaryDirectory.name is already the absolute path; bind it before Path() so the
        # suite's Path(X.name) guard reads a directory, not a relative final component
        root = self._tmp.name
        self.tmp = Path(root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assert_sqlite_durable(self, conn: sqlite3.Connection, label: str) -> None:
        jm = conn.execute("PRAGMA journal_mode").fetchone()[0].lower()
        sync = conn.execute("PRAGMA synchronous").fetchone()[0]
        busy = conn.execute("PRAGMA busy_timeout").fetchone()[0]
        self.assertEqual(jm, "wal", f"{label}: expected WAL, got {jm}")
        self.assertEqual(sync, 2, f"{label}: expected synchronous=FULL (2), got {sync}")
        self.assertGreaterEqual(busy, 30000, f"{label}: expected busy_timeout>=30000, got {busy}")

    def test_durability_pragmas_all_four_stores(self) -> None:
        cases = [
            ("immune_incidents", inc_mod._connect, self.tmp / "telemetry.db"),
            ("evolution_ledger", sched_mod._connect, self.tmp / "holding_evo.db"),
            ("crystallization_trials", cry_mod._connect, self.tmp / "holding_cry.db"),
            ("kernel_mutations", cgate_mod._connect, self.tmp / "holding_kg.db"),
        ]
        for label, connector, path in cases:
            conn = connector(path)
            try:
                self._assert_sqlite_durable(conn, label)
            finally:
                conn.close()

    def test_immune_dedup_suppression_escalation_and_clusters(self) -> None:
        db = self.tmp / "telemetry.db"
        t0 = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)

        # 500 repeated raw failures of 2 causes with volatile ULIDs, UUIDs, PIDs, timestamps, tmp paths.
        first_ids: dict[str, str] = {}
        for i in range(250):
            ts = (t0 + timedelta(seconds=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
            err_a = (
                f"{ts} pid={1000 + i} run_01JXYZ{i:020d} "
                f"Timeout connecting to /tmp/job-{i}/sock at app.py:{10 + i}:4"
            )
            r_a = record_failure(
                db,
                repo="career-pipeline",
                process_id="P-001",
                failure_class="timeout",
                error_text=err_a,
                evidence=f"sample-{i} Bearer sk-abcdefghijklmnopqrstuvwxyz123456",
                now=t0 + timedelta(seconds=i),
            )
            first_ids.setdefault("a", r_a["id"])
            if i == 0:
                self.assertEqual(r_a["action"], "opened")
            else:
                self.assertEqual(r_a["action"], "deduplicated")

            err_b = (
                f"{ts} pid={5000 + i} "
                f"12345678-1234-1234-1234-{i:012x} Permission denied on /var/tmp/x{i}"
            )
            r_b = record_failure(
                db,
                repo="freelance-agency",
                process_id="P-002",
                failure_class="permission",
                error_text=err_b,
                now=t0 + timedelta(seconds=i),
            )
            first_ids.setdefault("b", r_b["id"])

        all_rows = list_incidents(db, status="all", readonly=True)
        self.assertEqual(len(all_rows), 2)
        for row in all_rows:
            self.assertEqual(row["hit_count"], 250)
            self.assertLessEqual(len(row["evidence_samples"]), 5)
            for s in row["evidence_samples"]:
                self.assertNotIn("sk-abcdefghijklmnopqrstuvwxyz", s)

        # Verify normalization stability directly.
        self.assertEqual(
            normalize_error_signature("pid=42 tsk_01JABCDEFGHJKMNPQRSTVWXYZ at foo.py:12:3"),
            normalize_error_signature("pid=99 tsk_01KZZZZZZZZZZZZZZZZZZZZZZ at foo.py:88:9"),
        )

        # Closing suppresses re-mints inside quiet_until.
        closed = close_incident(db, first_ids["a"], status="resolved", base_cooldown_h=6.0, now=t0)
        self.assertEqual(closed["cooldown_h"], 6.0)
        sup = record_failure(
            db,
            repo="career-pipeline",
            process_id="P-001",
            failure_class="timeout",
            error_text="2026-12-19T13:00:00Z pid=9999 run_01JXYZ99999999999999999999 Timeout connecting to /tmp/job-9/sock at app.py:1:1",
            now=t0 + timedelta(hours=1),
        )
        self.assertEqual(sup["action"], "suppressed")
        self.assertEqual(sup["status"], "resolved")
        self.assertEqual(sup["suppressed_hits"], 1)
        self.assertEqual(sup["reopen_count"], 0)

        # Repeated reopens past cooldown escalate emp -> hod -> ceo with exponential backoff capped at 168h.
        cur_t = t0
        expected_alts = ["emp", "hod", "hod", "ceo", "ceo", "ceo"]
        for step in range(1, 7):
            cur_t += timedelta(hours=200)
            reopened = record_failure(
                db,
                repo="career-pipeline",
                process_id="P-001",
                failure_class="timeout",
                error_text=f"2026-12-25T00:00:0{step}Z pid={8000 + step} run_01JXYZ{step:020d} Timeout connecting to /tmp/job-x/sock at app.py:9:9",
                now=cur_t,
            )
            self.assertEqual(reopened["action"], "reopened")
            self.assertEqual(reopened["reopen_count"], step)
            self.assertEqual(reopened["owner_altitude"], expected_alts[step - 1])
            cl = close_incident(db, first_ids["a"], status="resolved", base_cooldown_h=6.0, now=cur_t)
            self.assertLessEqual(cl["cooldown_h"], 168.0)
            if step >= 5:
                self.assertEqual(cl["cooldown_h"], 168.0)

        # Cross-venture cluster detected across 2 distinct ventures.
        record_failure(
            db,
            repo="venture-one",
            process_id="P-10",
            failure_class="rate_limit",
            error_text="HTTP 429 pid=101 at client.py:10",
            now=cur_t,
        )
        record_failure(
            db,
            repo="venture-two",
            process_id="P-20",
            failure_class="rate_limit",
            error_text="HTTP 429 pid=202 at client.py:99",
            now=cur_t,
        )
        clusters = detect_cross_venture_clusters(db, min_ventures=2, readonly=True)
        self.assertEqual(len(clusters), 1)
        self.assertEqual(clusters[0]["ventures"], ["venture-one", "venture-two"])
        self.assertEqual(clusters[0]["total_hits"], 2)

    def test_lane_quotas_anti_starvation(self) -> None:
        alloc = allocate_slots(10, {"immune": 10000, "operational": 10, "evolution": 5})
        self.assertLessEqual(alloc["immune"], 2)
        self.assertGreaterEqual(alloc["evolution"], 2)
        self.assertGreaterEqual(alloc["operational"], 6)
        self.assertEqual(sum(alloc.values()), 10)

        idle_spill = allocate_slots(10, {"immune": 0, "operational": 10, "evolution": 0})
        self.assertEqual(idle_spill, {"operational": 10, "immune": 0, "evolution": 0})

        tiny = allocate_slots(3, {"immune": 1000, "operational": 3, "evolution": 1})
        self.assertGreaterEqual(tiny["evolution"], 1)
        self.assertEqual(tiny["immune"], 0)
        self.assertEqual(sum(tiny.values()), 3)

        satisfied_spill = allocate_slots(10, {"immune": 20, "operational": 3, "evolution": 1})
        self.assertEqual(satisfied_spill, {"operational": 3, "evolution": 1, "immune": 6})

        with self.assertRaises(ValueError):
            LaneConfig(operational_min_pct=90, evolution_min_pct=20)

    def test_n_ops_scheduler_all_altitudes_and_safety_bypass(self) -> None:
        db = self.tmp / "holding.db"
        pol = EvolutionPolicy()
        t0 = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)

        # emp cold-start setup
        register_scope(db, "emp", "career:P-001", now=t0)
        due = evaluate_due(db, now=t0, policy=pol, altitude="emp")
        self.assertEqual(len(due), 1)
        self.assertEqual(due[0].mode, "cold_start")
        self.assertEqual(due[0].reason, "cold_start_setup")

        # emp N=5 ops trigger
        for i in range(5):
            record_op(db, "emp", "career:P-001", succeeded=True, now=t0 + timedelta(minutes=i))
        due = evaluate_due(db, now=t0 + timedelta(minutes=5), policy=pol, altitude="emp")
        self.assertEqual(due[0].mode, "evolution")

        # emp 15m cooldown blocks re-trigger even on 2 failures
        rev_t = t0 + timedelta(minutes=6)
        record_review_completed(db, "emp", "career:P-001", now=rev_t)
        record_op(db, "emp", "career:P-001", succeeded=False, now=rev_t + timedelta(minutes=1))
        record_op(db, "emp", "career:P-001", succeeded=False, now=rev_t + timedelta(minutes=2))
        self.assertEqual(evaluate_due(db, now=rev_t + timedelta(minutes=10), policy=pol, altitude="emp"), [])
        due_after_cd = evaluate_due(db, now=rev_t + timedelta(minutes=16), policy=pol, altitude="emp")
        self.assertEqual(due_after_cd[0].mode, "interrupt")

        # hod: 5 emp evolutions / 25 ops / 6h cooldown / coverage gap interrupt / staleness
        for _ in range(5):
            record_sub_review(db, "hod", "career", now=t0)
        hod_due = evaluate_due(db, now=t0, policy=pol, altitude="hod")
        self.assertEqual(hod_due[0].reason, "emp_evolutions=5/5")
        record_review_completed(db, "hod", "career", now=t0)
        self.assertEqual(
            evaluate_due(db, now=t0 + timedelta(hours=2), signals={"hod:career": {"new_coverage_gaps": 1}}, altitude="hod"),
            [],
        )
        hod_gap = evaluate_due(
            db, now=t0 + timedelta(hours=7), signals={"hod:career": {"new_coverage_gaps": 1}}, altitude="hod"
        )
        self.assertEqual(hod_gap[0].reason, "new_coverage_gaps=1")

        # hod 25 ops & 7d staleness
        record_review_completed(db, "hod", "career", now=t0)
        for _ in range(25):
            record_op(db, "hod", "career", now=t0 + timedelta(hours=7))
        self.assertEqual(
            evaluate_due(db, now=t0 + timedelta(hours=7), altitude="hod")[0].reason, "dept_ops=25/25"
        )
        record_review_completed(db, "hod", "career", now=t0)
        record_op(db, "hod", "career", now=t0 + timedelta(days=1))
        self.assertEqual(
            evaluate_due(db, now=t0 + timedelta(days=7, hours=1), altitude="hod")[0].mode, "staleness"
        )

        # ceo: 6 hod audits, 100 ops, 24h cooldown, critical safety interrupt bypasses cooldown
        for _ in range(6):
            record_sub_review(db, "ceo", "holding", now=t0)
        self.assertEqual(
            evaluate_due(db, now=t0, altitude="ceo")[0].reason, "hod_audits=6/6"
        )
        record_review_completed(db, "ceo", "holding", now=t0)
        for _ in range(100):
            record_op(db, "ceo", "holding", now=t0 + timedelta(hours=25))
        self.assertEqual(
            evaluate_due(db, now=t0 + timedelta(hours=25), altitude="ceo")[0].reason, "holding_ops=100/100"
        )
        record_review_completed(db, "ceo", "holding", now=t0)
        # Normal interrupt respects 24h cooldown
        self.assertEqual(
            evaluate_due(
                db, now=t0 + timedelta(hours=2),
                signals={"ceo:holding": {"cross_venture_clusters": 2}},
                altitude="ceo",
            ),
            [],
        )
        # Critical safety interrupt BYPASSES 24h cooldown
        for flag in ("disk_low_alarm", "db_corrupt_alarm", "kernel_rollback"):
            crit = evaluate_due(
                db, now=t0 + timedelta(hours=1),
                signals={"ceo:holding": {flag: True}},
                altitude="ceo",
            )
            self.assertEqual(len(crit), 1)
            self.assertEqual(crit[0].priority, "critical")
            self.assertTrue(crit[0].bypassed_cooldown)
            self.assertIn(flag, crit[0].reason)

    def test_brief_compiler_exact_counts_cold_start_and_budget(self) -> None:
        cold = compile_evolution_brief(
            "emp",
            "career:P-001",
            {
                "existing_scripts": ["scripts/dedupe.py"],
                "process_folders": ["processes/p001-intake/"],
                "objectives": [{"id": "OB-001", "title": "10 vetted leads/wk", "inverse_failure": "spam submissions"}],
                "signed_permits": ["EA-001 (max 15/day)"],
            },
            cold_start=True,
        )
        self.assertIn("Office Setup Brief", cold)
        self.assertIn("scripts/dedupe.py", cold)
        self.assertIn("inverse_failure: spam submissions", cold)
        self.assertIn("EA-001", cold)

        runs = [
            {"run_id": f"run_{i}", "status": "ok" if i < 4 else "failed",
             "tokens_in": 1000, "tokens_out": 200, "cost_usd": 0.01, "error": "" if i < 4 else "timeout"}
            for i in range(5)
        ]
        emp = compile_evolution_brief("emp", "career:P-001", {"runs": runs})
        self.assertIn("Window: **5 runs** (4 passed, 1 failed)", emp)
        self.assertIn("## Run Trace Slice (5 rows)", emp)
        rendered_rows = [ln for ln in emp.splitlines() if ln.startswith("| run_") and not ln.startswith("| run_id ")]
        self.assertEqual(len(rendered_rows), len(runs))

        hod = compile_evolution_brief("hod", "career", {"alignment_score": 88, "gaps": ["missing P-004"]})
        self.assertIn("88/100", hod)
        self.assertIn("missing P-004", hod)

        ceo = compile_evolution_brief(
            "ceo", "holding",
            {"pending_board_gates": 3, "autonomy_leverage": {"leverage_pct": 62.5, "est_tokens_saved": 50000, "est_cost_saved_usd": 1.25}},
        )
        self.assertIn("62.5%", ceo)
        self.assertIn("Pending Board Gate Requests: **3**", ceo)
        self.assertIn("constitutional_gate", ceo)

        clipped = compile_evolution_brief("emp", "x", {"runs": runs * 200}, max_chars=800)
        self.assertLessEqual(len(clipped), 800)
        self.assertIn("truncated to brief budget", clipped)

    def test_crystallization_real_subprocess_shadow_graduate_and_rollback(self) -> None:
        db = self.tmp / "holding.db"
        repo = self.tmp / "career-pipeline"
        scripts_dir = repo / "scripts"
        scripts_dir.mkdir(parents=True)

        good_script = scripts_dir / "score_lead.py"
        good_script.write_text(
            "import json, sys\n"
            "data = json.load(sys.stdin)\n"
            "print(json.dumps({'score': data['years'] * 10, 'tier': 'A' if data['years'] >= 5 else 'B'}, sort_keys=True))\n",
            encoding="utf-8",
        )
        bad_script = scripts_dir / "score_lead_bad.py"
        bad_script.write_text(
            "import json, sys\n"
            "data = json.load(sys.stdin)\n"
            "print(json.dumps({'score': data['years'] * 9, 'tier': 'B'}, sort_keys=True))\n",
            encoding="utf-8",
        )
        spec = repo / "process.toml"
        spec.write_text('id = "P-001"\nlane = "agent"\n', encoding="utf-8")

        golden = [
            {"input": {"years": y}, "expected": {"score": y * 10, "tier": "A" if y >= 5 else "B"}}
            for y in (1, 3, 5, 7, 10)
        ]

        telemetry = [
            {
                "repo": "career-pipeline", "process_id": "P-001", "lane": "agent",
                "runs": 20, "pass_rate": 0.95, "avg_tokens_in": 8000, "avg_tokens_out": 500,
                "avg_cost_usd": 0.05, "output_variance": 0.05, "runs_per_week": 20,
            },
            {
                "repo": "career-pipeline", "process_id": "P-002", "lane": "script",
                "runs": 80, "pass_rate": 1.0, "avg_tokens_in": 0, "avg_tokens_out": 0,
                "avg_cost_usd": 0.0, "output_variance": 0.0,
            },
        ]
        pol = CrystallizationPolicy()
        ranked = rank_candidates(telemetry, pol)
        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0]["process_id"], "P-001")
        self.assertEqual(ranked[0]["est_tokens_saved_per_wk"], 170000.0)
        self.assertAlmostEqual(ranked[0]["est_cost_saved_per_wk_usd"], 1.0)

        # Traversal rejected.
        with self.assertRaises(ValueError):
            verify_equivalence(repo, "../outside.py", golden)

        # Failing script rejected cleanly.
        bad_rep = verify_equivalence(repo, "scripts/score_lead_bad.py", golden)
        self.assertFalse(bad_rep.passed)
        self.assertLess(bad_rep.match_rate, 1.0)
        bad_trial = create_trial(db, repo="career-pipeline", process_id="P-001", script_path="scripts/score_lead_bad.py")
        self.assertEqual(record_replay(db, bad_trial["id"], bad_rep, policy=pol)["status"], "rejected")

        # Good script passes real subprocess replay -> shadow -> graduate -> rollback.
        good_rep = verify_equivalence(repo, "scripts/score_lead.py", golden)
        self.assertTrue(good_rep.passed)
        self.assertEqual(good_rep.match_rate, 1.0)
        trial = create_trial(
            db,
            repo="career-pipeline",
            process_id="P-001",
            script_path="scripts/score_lead.py",
            est_tokens_saved_per_wk=ranked[0]["est_tokens_saved_per_wk"],
            est_cost_saved_per_wk_usd=ranked[0]["est_cost_saved_per_wk_usd"],
        )
        self.assertEqual(record_replay(db, trial["id"], good_rep, policy=pol)["status"], "replayed")
        self.assertEqual(promote_to_shadow(db, trial["id"], policy=pol)["status"], "shadow")
        for _ in range(5):
            record_shadow_observation(db, trial["id"], agreed=True)

        # `emp` cannot graduate trials.
        with self.assertRaises(PermissionError):
            graduate_trial(db, trial["id"], spec, actor_altitude="emp", policy=pol)

        grad = graduate_trial(
            db,
            trial["id"],
            spec,
            actor_altitude="hod",
            has_external_action_clause=True,
            external_action_clause_id="EA-001",
            policy=pol,
        )
        self.assertEqual(grad["status"], "graduated")
        self.assertTrue(grad["requires_permit_resign"])
        self.assertIn("holon permit sign", grad["remediation"])
        spec_text = spec.read_text(encoding="utf-8")
        self.assertIn('lane = "script"', spec_text)
        self.assertIn('fallback_lane = "agent"', spec_text)

        lev = autonomy_leverage_report(telemetry, list_trials(db, readonly=True))
        self.assertEqual(lev["total_runs"], 100)
        self.assertEqual(lev["deterministic_runs"], 80)
        self.assertEqual(lev["agentic_runs"], 20)
        self.assertEqual(lev["leverage_pct"], 80.0)
        self.assertEqual(lev["est_tokens_saved"], 170000.0)
        self.assertAlmostEqual(lev["est_cost_saved_usd"], 1.0)

        rb = rollback_trial(db, trial["id"], spec, reason="live schema drift")
        self.assertEqual(rb["status"], "rolled_back")
        self.assertIn('lane = "agent"', spec.read_text(encoding="utf-8"))
        self.assertNotIn("fallback_lane", spec.read_text(encoding="utf-8"))

    def test_constitutional_gate_real_git_worktree_and_rollback(self) -> None:
        db = self.tmp / "holding.db"
        repo = self.tmp / "kernel-repo"
        wt_root = self.tmp / "worktrees"
        _init_git_repo(repo, include_imports_checker=True)
        baseline_slo = {"doctor_err": 0, "error_rate": 0.01, "dispatch_refusal_rate": 0.0, "tick_s": 1.0}

        # 1. Passing mutation -> tag pre-evo-* & promote cleanly.
        m_ok = prepare_worktree(db, repo, "m-pass", worktree_root=wt_root)
        wt_ok = Path(m_ok["worktree_path"])
        (wt_ok / "holon" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
        (wt_ok / "holon" / "added_helper.py").write_text("OK = True\n", encoding="utf-8")
        _git(wt_ok, "add", ".")
        _git(wt_ok, "commit", "-m", "safe evolution")
        res_ok = run_constitutional_checks(
            db, "m-pass",
            test_cmd=[sys.executable, "-c", "import holon.app; assert holon.app.VALUE == 2"],
            baseline_slo=baseline_slo,
            canary_slo={"doctor_err": 0, "error_rate": 0.01, "dispatch_refusal_rate": 0.0, "tick_s": 1.05},
        )
        self.assertEqual(res_ok["status"], "passed", res_ok)
        promoted = promote_mutation(db, "m-pass", repo, promote_mode="ff_merge", cleanup_worktree=True)
        self.assertEqual(promoted["status"], "promoted")
        self.assertEqual(promoted["rollback_tag"], "pre-evo-m-pass")
        self.assertFalse(wt_ok.exists())
        self.assertIn("VALUE = 2", (repo / "holon" / "app.py").read_text(encoding="utf-8"))
        self.assertTrue((repo / "holon" / "added_helper.py").is_file())

        # Post-swap watchdog detects regression & rolls back cleanly (removing added file too!).
        wd = evaluate_post_swap_watchdog(
            db, "m-pass", repo,
            live_slo={"doctor_err": 2, "error_rate": 0.08, "dispatch_refusal_rate": 0.0, "tick_s": 2.0},
            baseline_slo=baseline_slo,
            apply_rollback=True,
        )
        self.assertTrue(wd["regressed"])
        self.assertTrue(wd["rolled_back"])
        self.assertEqual(wd["alert"]["event"], "kernel_rollback")
        self.assertIn("VALUE = 1", (repo / "holon" / "app.py").read_text(encoding="utf-8"))
        self.assertFalse((repo / "holon" / "added_helper.py").exists())

        # 2. Protected-gate tamper mutation REJECTED.
        m_tamper = prepare_worktree(db, repo, "m-tamper", worktree_root=wt_root)
        wt_t = Path(m_tamper["worktree_path"])
        (wt_t / "holon" / "planes" / "governance" / "contracts.py").write_text("# tampered\n", encoding="utf-8")
        _git(wt_t, "add", ".")
        _git(wt_t, "commit", "-m", "tamper contracts")
        res_t = run_constitutional_checks(db, "m-tamper")
        self.assertEqual(res_t["status"], "rejected")
        self.assertEqual(res_t["gates"]["protected_gate_tamper"]["status"], "failed")
        with self.assertRaises(ValueError):
            promote_mutation(db, "m-tamper", repo)
        # allow_self_amend alone is not enough since Sprint 4: an adr_ref naming
        # the approving ADR is required too (test_constitutional_gate_paths).
        res_t_allow = run_constitutional_checks(
            db, "m-tamper", allow_self_amend=True, adr_ref="AD-TEST-SELF-AMEND")
        self.assertEqual(res_t_allow["gates"]["protected_gate_tamper"]["status"], "passed")

        # 3. Cyclic-import mutation REJECTED.
        m_cyc = prepare_worktree(db, repo, "m-cycle", worktree_root=wt_root)
        wt_c = Path(m_cyc["worktree_path"])
        (wt_c / "holon" / "cyc_a.py").write_text("from holon import cyc_b\n", encoding="utf-8")
        (wt_c / "holon" / "cyc_b.py").write_text("from holon import cyc_a\n", encoding="utf-8")
        _git(wt_c, "add", ".")
        _git(wt_c, "commit", "-m", "introduce cycle")
        res_c = run_constitutional_checks(db, "m-cycle")
        self.assertEqual(res_c["status"], "rejected")
        self.assertEqual(res_c["gates"]["dag_zero_cycles"]["status"], "failed")

        # 4. Python 3.11 syntax defect REJECTED.
        m_syn = prepare_worktree(db, repo, "m-syntax", worktree_root=wt_root)
        wt_s = Path(m_syn["worktree_path"])
        (wt_s / "holon" / "bad_py311.py").write_text(
            "d = {'a': 1}\nx = f'{d['a']}'\n" if sys.version_info >= (3, 12) else "def broken(:\n",
            encoding="utf-8",
        )
        _git(wt_s, "add", ".")
        _git(wt_s, "commit", "-m", "py311 syntax defect")
        res_s = run_constitutional_checks(db, "m-syntax")
        self.assertEqual(res_s["status"], "rejected")
        self.assertEqual(res_s["gates"]["py311_syntax"]["status"], "failed")

        # 5. SLO regression canary REJECTED.
        m_slo = prepare_worktree(db, repo, "m-slo", worktree_root=wt_root)
        wt_l = Path(m_slo["worktree_path"])
        (wt_l / "holon" / "app.py").write_text("VALUE = 3\n", encoding="utf-8")
        _git(wt_l, "add", ".")
        _git(wt_l, "commit", "-m", "slow change")
        res_l = run_constitutional_checks(
            db, "m-slo",
            baseline_slo=baseline_slo,
            canary_slo={"doctor_err": 0, "error_rate": 0.05, "dispatch_refusal_rate": 0.0, "tick_s": 1.5},
        )
        self.assertEqual(res_l["status"], "rejected")
        self.assertEqual(res_l["gates"]["slo_canary"]["status"], "failed")
        self.assertEqual(len(list_mutations(db, readonly=True)), 5)

    def test_cli_evolve_smoke_db_free_readonly(self) -> None:
        home = self.tmp / "fresh-home"
        home.mkdir()
        cmds = [
            ["evolve", "status", "--format", "json"],
            ["evolve", "due", "--altitude", "all", "--format", "json"],
            ["evolve", "brief", "--altitude", "emp", "--scope", "career:P-001", "--cold-start", "--format", "json"],
            ["evolve", "incidents", "--status", "all", "--format", "json"],
            ["evolve", "crystallize", "status", "--format", "json"],
            ["evolve", "crystallize", "rank", "--format", "json"],
            ["evolve", "kernel-gate", "status", "--format", "json"],
        ]
        for argv in cmds:
            proc = subprocess.run(
                [sys.executable, "-m", "holon", "--home", str(home), *argv],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"{argv} failed: {proc.stderr}\n{proc.stdout}")
            data = json.loads(proc.stdout)
            self.assertIsInstance(data, (dict, list))
        # Ensure DB-free read-only commands never created work.db or memory.db.
        self.assertFalse((home / "work.db").exists())
        self.assertFalse((home / "memory.db").exists())


if __name__ == "__main__":
    unittest.main()
