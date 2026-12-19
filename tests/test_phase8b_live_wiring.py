"""End-to-end proof tests for Phase 8B live runtime wiring (no fake mocks on wired seams)."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from holon.core import runtime_hooks
from holon.core.paths import Home
from holon.execution.pool import KernelPool
from holon.execution.service import Kernel
from holon.execution.work import TransitionError
from holon.planes.evolution.cycle import run_control_plane_cycle
from holon.planes.evolution.scheduler import (
    default_evolution_db_path,
    evaluate_due,
    record_op,
    record_review_completed,
    record_sub_review,
)
from holon.planes.governance.contracts import (
    compute_entry_sha256,
    dump_contract_toml,
    load_contract,
    sign_clause,
)
from holon.planes.governance.gate_queue import default_gate_db_path, list_requests
from holon.planes.immune.incidents import default_immune_db_path, list_incidents
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture
from holon.planes.runtime_wiring import install_plane_hooks


def _write_toml(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _init_multi_repo_home(tmp: Path, *, extra_toml: str = "") -> Home:
    init_workspace(tmp, init_git=False)
    scaffold_venture(tmp, "career-pipeline", init_git=False)
    scaffold_venture(tmp, "trading-ops", init_git=False)
    _write_toml(
        tmp / "holon.toml",
        '[healing]\ndoctor_every_min = 0\nallow_unisolated_exec = true\n\n' + extra_toml,
    )
    return Home(tmp)


def _setup_script_work(k: Kernel, *, dept: str, title: str, cmd: str,
                       plan_extra: dict | None = None, objective_id: str | None = None) -> tuple[dict, dict]:
    """Create a work item with an approved script plan ready for `run_script()`."""
    w = k.work.add_work(
        title,
        f"Run {title}",
        dept=dept,
        source="chair",
        task_class="ops-task",
        lane="script",
        expand=False,
        objective_id=objective_id,
    )
    p = k.work._add_stage(w, "plan", [])
    # Claim & submit plan directly through Work so approval binds cleanly.
    plan_node = k.work.get(p["id"])
    body = {
        "kind": "plan",
        "approach": "run script",
        "lane": "script",
        "command": cmd,
        "steps": ["execute command"],
        "acceptance": ["exit 0"],
        **(plan_extra or {}),
    }
    k.work.conn.execute(
        "INSERT INTO outputs (id, task_id, kind, body, created_at) VALUES (?, ?, 'plan', ?, datetime('now'))",
        (f"out_{w['id']}", plan_node["id"], json.dumps(body)),
    )
    k.work.conn.execute(
        "UPDATE tasks SET status='done', outcome='plan', grade=2 WHERE id=?",
        (plan_node["id"],),
    )
    appr = k.work._add_stage(w, "approve", [plan_node["id"]], approver="chair")
    k.work.conn.execute(
        "UPDATE tasks SET status='done', outcome='approve', approver='chair', decided_by='chair', grade=2 WHERE id=?",
        (appr["id"],),
    )
    ex = k.work._add_stage(w, "execute", [appr["id"]])
    return w, ex


def _make_git_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(repo), check=True)
    (repo / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(repo), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo), check=True)


class Phase8BLiveWiringTests(unittest.TestCase):
    def setUp(self) -> None:
        install_plane_hooks(force=True)
        self._old_key_env = os.environ.pop("HOLON_CHAIR_KEY", None)

    def tearDown(self) -> None:
        if self._old_key_env is not None:
            os.environ["HOLON_CHAIR_KEY"] = self._old_key_env
        else:
            os.environ.pop("HOLON_CHAIR_KEY", None)

    def test_01_hook_inversion_bus_registers_all_slots(self) -> None:
        self.assertTrue(runtime_hooks.plane_hooks_installed())
        for name in runtime_hooks.PLANE_HOOK_NAMES:
            self.assertIsNotNone(runtime_hooks.get(name), f"missing hook {name}")

    def test_02_kernel_pool_multi_shard_and_corrupt_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _init_multi_repo_home(root)
            # First open creates healthy holding, career-pipeline, and trading-ops shards.
            pool = KernelPool.for_home(home)
            try:
                self.assertEqual(pool.mode, "multi_repo")
                self.assertIn("holding", pool.shards)
                self.assertIn("venture:career-pipeline", pool.shards)
                self.assertIn("venture:trading-ops", pool.shards)
                # Verify WAL + synchronous=FULL + busy_timeout>=30000 on every shard.
                for sid, sk in pool.shards.items():
                    sync = sk.wconn.execute("PRAGMA synchronous").fetchone()[0]
                    bto = sk.wconn.execute("PRAGMA busy_timeout").fetchone()[0]
                    self.assertEqual(sync, 2, f"{sid} synchronous != FULL")
                    self.assertGreaterEqual(bto, 30000, f"{sid} busy_timeout < 30000")
            finally:
                pool.close()

            # Corrupt trading-ops.db on disk and ensure career-pipeline still ticks cleanly.
            bad_db = root / "var" / "db" / "ventures" / "trading-ops.db"
            bad_db.write_bytes(b"NOT A VALID SQLITE DATABASE" * 16)

            alarms: list[tuple[str, str, str]] = []
            pool2 = KernelPool.for_home(home, on_alarm=lambda k, s, d: alarms.append((k, s, d)))
            try:
                self.assertNotIn("venture:trading-ops", pool2.shards)
                self.assertIn("venture:trading-ops", pool2.errors)
                self.assertIn("venture:career-pipeline", pool2.shards)
                self.assertTrue(any(a[0] == "db_corrupt_alarm" and a[1] == "venture:trading-ops" for a in alarms))

                out = pool2.tick_all(foreground=True, global_max_slots=6)
                self.assertIn("venture:career-pipeline", out["results"])
                self.assertIn("holding", out["results"])
                self.assertNotIn("error", out["results"]["venture:career-pipeline"])
            finally:
                pool2.close()

    def test_03_objective_binding_warn_strict_and_exempt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _init_multi_repo_home(root)
            k = Kernel(home)
            try:
                w = k.work.add_work("Unlinked feature", "Do work", source="chair", task_class="feature", expand=False)
                evs = k.wconn.execute(
                    "SELECT note FROM events WHERE entity_id=? AND note LIKE 'objective_unlinked:%'",
                    (w["id"],),
                ).fetchall()
                self.assertEqual(len(evs), 1, "expected objective_unlinked warning event")

                # System/meta classes are exempt from objective binding checks.
                for cls in ("incident", "repair", "evolution", "board", "skill-refinement", "improvement"):
                    sys_w = k.work.add_work(f"Sys {cls}", "Meta", source="kernel", task_class=cls, expand=False)
                    sys_evs = k.wconn.execute(
                        "SELECT note FROM events WHERE entity_id=? AND note LIKE 'objective_unlinked:%'",
                        (sys_w["id"],),
                    ).fetchall()
                    self.assertEqual(len(sys_evs), 0, f"class {cls} should be exempt")
            finally:
                k.close()

            # Strict mode refuses unlinked non-system tasks.
            _write_toml(
                root / "holon.toml",
                '[healing]\ndoctor_every_min = 0\n\n'
                '[graph]\nvalidate_objective_links = true\nstrict_objective_binding = true\n',
            )
            k2 = Kernel(home)
            try:
                with self.assertRaises(ValueError):
                    k2.work.add_work("Blocked unlinked", "No objective", source="chair", task_class="feature", expand=False)
            finally:
                k2.close()

    def test_04_contract_scoped_signed_allow_unsigned_dedup_and_approve_fence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key_path = root / "chair_outside.key"
            key_path.write_bytes(b"test-chair-signing-key-32-bytes!!")
            os.chmod(key_path, 0o600)
            os.environ["HOLON_CHAIR_KEY"] = str(key_path)

            home = _init_multi_repo_home(
                root,
                extra_toml='[autonomy]\nmode = "contract_scoped"\n',
            )
            k = Kernel(home)
            try:
                # Ensure department exists in work.db.
                k.wconn.execute(
                    "INSERT OR IGNORE INTO departments (id, slug, name, mission, created_at) "
                    "VALUES ('dept_cp', 'career-pipeline', 'Career Pipeline', 'Jobs', datetime('now'))"
                )
                vrepo = root / "ventures" / "career-pipeline"
                script_file = vrepo / "scripts" / "apply.py"
                marker = root / "ran_marker.txt"
                script_file.parent.mkdir(parents=True, exist_ok=True)
                script_file.write_text(
                    f"from pathlib import Path\nPath({str(marker)!r}).write_text('ran')\nprint('ok')\n",
                    encoding="utf-8",
                )
                cmd = f"{sys.executable} {script_file}"

                # A) Unsigned external action is REFUSED before subprocess launch, 5x -> 1 deduped gate row.
                for i in range(5):
                    w, ex = _setup_script_work(
                        k,
                        dept="career-pipeline",
                        title=f"Submit job application {i}",
                        cmd=cmd,
                        plan_extra={
                            "process_id": "P-001",
                            "external_action_clause": "EA-001",
                            "channel": "job_portal_submit",
                            "entry_rel_path": "scripts/apply.py",
                            "guard_results": {"G-001": True},
                        },
                    )
                    res = k.run_script(ex["id"])
                    self.assertTrue(res and res.get("contract_denied"), f"attempt {i} should deny")
                    self.assertFalse(marker.exists(), "subprocess must NOT launch when denied")
                    self.assertEqual(res["work"]["status"], "blocked")
                    evs = k.wconn.execute(
                        "SELECT note FROM events WHERE entity_id=? AND note LIKE 'contract_denied:%'",
                        (w["id"],),
                    ).fetchall()
                    self.assertEqual(len(evs), 1)

                gates = list_requests(default_gate_db_path(root), status="pending", readonly=True)
                self.assertEqual(len(gates), 1, "5 identical denials must collapse to 1 gate row")
                self.assertEqual(gates[0]["hit_count"], 5)

                # B) Sign EA-001 clause -> pipeline runs unblocked immediately!
                entry_sha = compute_entry_sha256(vrepo, "scripts/apply.py")
                clause = {
                    "id": "EA-001",
                    "name": "Submit vetted application",
                    "channel": "job_portal_submit",
                    "allowed_processes": ["P-001"],
                    "entry_sha256": entry_sha,
                    "max_per_day": 5,
                    "max_spend_usd": 0.0,
                    "validator_guards": ["G-001"],
                    "rollback_or_kill_switch": "revoke",
                    "status": "active",
                    "signed_by": "chair",
                    "signed_at": "2026-12-20T00:00:00Z",
                    "expires_at": "",
                    "spend_override_approved": False,
                }
                clause = sign_clause("career-pipeline", clause, key_bytes=key_path.read_bytes())
                (vrepo / "external_actions.contract.toml").write_text(
                    dump_contract_toml({
                        "schema_version": 1,
                        "repo": "career-pipeline",
                        "max_spend_usd": 0.0,
                        "contract_status": "active",
                        "clauses": [clause],
                    }),
                    encoding="utf-8",
                )
                self.assertEqual(load_contract(vrepo / "external_actions.contract.toml")["contract_status"], "active")

                _, ex_ok = _setup_script_work(
                    k,
                    dept="career-pipeline",
                    title="Submit signed application",
                    cmd=cmd,
                    plan_extra={
                        "process_id": "P-001",
                        "external_action_clause": "EA-001",
                        "channel": "job_portal_submit",
                        "entry_rel_path": "scripts/apply.py",
                        "guard_results": {"G-001": True},
                    },
                )
                res_ok = k.run_script(ex_ok["id"])
                self.assertIsNotNone(res_ok)
                self.assertFalse(res_ok.get("contract_denied"))
                self.assertTrue(marker.exists(), "signed EA-001 must execute subprocess")

                # C) Non-Board altitude cannot approve Board-only action (objective.approve).
                obj = k.work.add_work("New OB-001", "Grow revenue", dept="career-pipeline",
                                      source="chair", task_class="objective", expand=False)
                p = k.work._add_stage(obj, "plan", [])
                k.work.conn.execute(
                    "INSERT INTO outputs (id, task_id, kind, body, created_at) VALUES (?, ?, 'plan', ?, datetime('now'))",
                    ("out_obj", p["id"], json.dumps({"kind": "plan", "action_kind": "objective.approve"})),
                )
                k.work.conn.execute("UPDATE tasks SET status='done', outcome='plan' WHERE id=?", (p["id"],))
                appr = k.work._add_stage(obj, "approve", [p["id"]], approver="chair")
                with self.assertRaises(TransitionError):
                    k.decide(appr["id"], "approve", decider="emp:emp_fake_hod")
                old_actor = k.actor
                k.actor = "emp:emp_fake_hod"
                try:
                    with self.assertRaises(TransitionError):
                        k.approve(appr["id"])
                finally:
                    k.actor = old_actor
            finally:
                k.close()

    def test_05_immune_incidents_dedupe_and_60_25_15_lane_quota(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _init_multi_repo_home(
                root,
                extra_toml=(
                    '[control_plane]\nenabled = true\n\n'
                    '[immune]\noperational_min_pct = 60\nimmune_max_pct = 25\nevolution_min_pct = 15\n'
                ),
            )
            k = Kernel(home)
            try:
                # 200 repeated raw failures -> 0 work.db Incident: spam tasks, 1 row (hit_count=200).
                for _ in range(200):
                    k._incident("Incident: runs keep failing on tsk_01ABC", "Connection timed out at line 42")

                spam = k.wconn.execute(
                    "SELECT count(*) FROM tasks WHERE task_class='incident'"
                ).fetchone()[0]
                self.assertEqual(spam, 0, "control_plane mode must suppress raw work.db incident spam")

                incs = list_incidents(default_immune_db_path(root), status="open", readonly=True)
                self.assertEqual(len(incs), 1)
                self.assertEqual(incs[0]["hit_count"], 200)

                # Dispatching 10 slots under heavy immune backlog still reserves >=6 operational & >=2 evolution.
                items = (
                    [{"id": f"imm_{i}", "task_class": "incident", "title": f"Incident: fail {i}"} for i in range(50)]
                    + [{"id": f"op_{i}", "task_class": "ops-task", "title": f"Op {i}"} for i in range(10)]
                    + [{"id": f"evo_{i}", "task_class": "evolution", "title": f"Evolution: {i}"} for i in range(4)]
                )
                picked = k.allocate_dispatch_batch(items, 10)
                self.assertEqual(len(picked), 10)
                n_op = sum(1 for x in picked if x["id"].startswith("op_"))
                n_evo = sum(1 for x in picked if x["id"].startswith("evo_"))
                n_imm = sum(1 for x in picked if x["id"].startswith("imm_"))
                self.assertGreaterEqual(n_op, 6)
                self.assertGreaterEqual(n_evo, 2)
                self.assertLessEqual(n_imm, 2)
            finally:
                k.close()

    def test_06_closed_loop_evolution_cascade_and_kernel_mutate_cli(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _init_multi_repo_home(
                root,
                extra_toml='[control_plane]\nenabled = true\nenqueue_evolution = true\n',
            )
            k = Kernel(home)
            try:
                evo_db = default_evolution_db_path(root)
                # 5 completed emp ops trigger 1 due evolution review.
                for _ in range(5):
                    record_op(evo_db, "emp", "career-pipeline:P-001", succeeded=True)

                c1 = run_control_plane_cycle(
                    root,
                    config_raw=k.config,
                    readonly=False,
                    enqueue_evolution=True,
                    enqueue_kernel=k,
                )
                self.assertEqual(len(c1["enqueued"]), 1)
                self.assertEqual(c1["enqueued"][0]["scope_key"], "emp:career-pipeline:P-001")

                # Re-running cycle does NOT mint duplicates.
                c2 = run_control_plane_cycle(
                    root,
                    config_raw=k.config,
                    readonly=False,
                    enqueue_evolution=True,
                    enqueue_kernel=k,
                )
                self.assertEqual(len(c2["enqueued"]), 0)

                # Completing 5 emp evolutions cascades to hod due!
                for idx in range(5):
                    record_review_completed(evo_db, "emp", f"career-pipeline:P-{idx:03d}")
                    record_sub_review(evo_db, "hod", "career-pipeline")
                due_hod = evaluate_due(evo_db, altitude="hod", now=datetime.now(timezone.utc), readonly=True)
                self.assertTrue(any(t.scope_id == "career-pipeline" for t in due_hod))

                # Real temp git worktree mutation via `holon evolve kernel-mutate` CLI.
                git_repo = root / "kernel_sim"
                _make_git_repo(git_repo)

                # Pass -> promotes with pre-evo-mut-pass tag.
                proc_ok = subprocess.run(
                    [
                        sys.executable, "-m", "holon", "--home", str(root),
                        "evolve", "kernel-mutate",
                        "--id", "mut-pass",
                        "--repo", str(git_repo),
                        "--apply-cmd", f"{sys.executable} -c \"from pathlib import Path; Path('app.py').write_text('VALUE = 2\\n')\"",
                        "--test-cmd", f"{sys.executable} -c \"import app; assert app.VALUE == 2\"",
                        "--promote",
                        "--format", "json",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc_ok.returncode, 0, proc_ok.stdout + proc_ok.stderr)
                tags = subprocess.run(
                    ["git", "tag", "--list", "pre-evo-mut-pass"],
                    cwd=str(git_repo), capture_output=True, text=True, check=True,
                ).stdout.strip()
                self.assertEqual(tags, "pre-evo-mut-pass")
                self.assertEqual((git_repo / "app.py").read_text(), "VALUE = 2\n")

                # Fail -> rejects leaving live branch untouched!
                proc_fail = subprocess.run(
                    [
                        sys.executable, "-m", "holon", "--home", str(root),
                        "evolve", "kernel-mutate",
                        "--id", "mut-fail",
                        "--repo", str(git_repo),
                        "--apply-cmd", f"{sys.executable} -c \"from pathlib import Path; Path('app.py').write_text('VALUE = 999\\n')\"",
                        "--test-cmd", f"{sys.executable} -c \"import app; assert app.VALUE == 2\"",
                        "--promote",
                        "--format", "json",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(proc_fail.returncode, 0)
                self.assertEqual((git_repo / "app.py").read_text(), "VALUE = 2\n")
            finally:
                k.close()

    def test_07_legacy_single_compatibility(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_toml(root / "holon.toml", '[healing]\ndoctor_every_min = 0\n')
            home = Home(root)
            pool = KernelPool.for_home(home)
            try:
                self.assertEqual(pool.mode, "legacy_single")
                self.assertEqual(list(pool.shards.keys()), ["legacy"])
                k = pool.shards["legacy"]

                # No objective_unlinked warning on legacy_single.
                w = k.work.add_work("Legacy task", "Run it", source="chair", task_class="feature", expand=False)
                evs = k.wconn.execute(
                    "SELECT note FROM events WHERE entity_id=? AND note LIKE 'objective_unlinked:%'",
                    (w["id"],),
                ).fetchall()
                self.assertEqual(len(evs), 0)

                # Legacy incident still opens in work.db when control_plane.enabled=false.
                res = k._incident("Incident: legacy fault", "details")
                self.assertIsNotNone(res)
                self.assertIn("incident", res)
                cnt = k.wconn.execute(
                    "SELECT count(*) FROM tasks WHERE stage IS NULL AND task_class='incident'"
                ).fetchone()[0]
                self.assertEqual(cnt, 1)

                # FIFO slice when control_plane.enabled=false.
                items = [{"id": f"imm_{i}", "task_class": "incident", "title": f"Incident: {i}"} for i in range(5)]
                picked = k.allocate_dispatch_batch(items, 3)
                self.assertEqual([x["id"] for x in picked], ["imm_0", "imm_1", "imm_2"])
            finally:
                pool.close()


if __name__ == "__main__":
    unittest.main()
