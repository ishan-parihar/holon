"""Phase 14: operational load red-team & scalability stress harness.

Six brutal scenarios over isolated `tempfile.TemporaryDirectory()` sandboxes
(plus one read-only live probe): multi-shard WAL concurrency & fault isolation,
the 1,000-failure autoimmune storm under the 60/25/15 lane quota, an 8-vector
adversarial `contract_scoped`/RT-12 bypass battery, N-ops evolution burst /
cooldown / crystallize / kernel-mutate rollback, a 2,500-node federated DAG
scalability run with E310/E315 leak resistance, and a live `~/holon`
read-only latency & health probe.

Every stressor runs against throwaway homes/repos — live `~/holon` is only
ever probed read-only.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.core import runtime_hooks
from holon.core.paths import Home
from holon.core.topology import TopologyPaths
from holon.core import secrets as secrets_mod
from holon.execution import plane_bridge
from holon.execution.pool import KernelPool
from holon.execution.service import Kernel
from holon.graph import dag as dag_engine
from holon.graph.models import GraphEdge, GraphNode, WorkspaceGraph
from holon.planes.evolution import (
    CrystallizationPolicy,
    create_trial,
    evaluate_due,
    evaluate_post_swap_watchdog,
    graduate_trial,
    prepare_worktree,
    promote_mutation,
    promote_to_shadow,
    record_op,
    record_replay,
    record_review_completed,
    record_shadow_observation,
    record_sub_review,
    rollback_trial,
    run_constitutional_checks,
    verify_equivalence,
)
from holon.planes.evolution import cycle as evo_cycle
from holon.planes.evolution.scheduler import default_evolution_db_path
from holon.planes.governance import contracts as contracts_mod
from holon.planes.governance import authority as authority_mod
from holon.planes.governance.gate_queue import default_gate_db_path, list_requests
from holon.planes.immune import incidents as inc_mod
from holon.planes.immune.incidents import (
    close_incident,
    detect_cross_venture_clusters,
    list_incidents,
)
from holon.planes.platform import git_sync
from holon.planes.platform.topology_scaffold import (
    init_workspace,
    scaffold_service,
    scaffold_venture,
)
from holon.planes.runtime_wiring import install_plane_hooks, uninstall_plane_hooks

REPO_ROOT = Path(__file__).resolve().parents[1]
LIVE_HOME = Path.home() / "holon"
CHAIR_KEY = b"phase14-test-chair-key-material-32b"


def _write_toml(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _init_multi_repo_home(tmp: Path, *, extra_toml: str = "") -> Home:
    init_workspace(tmp, init_git=False)
    scaffold_venture(tmp, "career-pipeline", init_git=False)
    scaffold_venture(tmp, "trading-ops", init_git=False)
    scaffold_venture(tmp, "community-loo", init_git=False)
    scaffold_venture(tmp, "design-aesthetics", init_git=False)
    scaffold_venture(tmp, "freelance-agency", init_git=False)
    scaffold_venture(tmp, "oss-growth", init_git=False)
    scaffold_service(tmp, "opportunity-recon", init_git=False)
    _write_toml(
        tmp / "holon.toml",
        '[healing]\ndoctor_every_min = 0\nallow_unisolated_exec = true\n\n' + extra_toml,
    )
    return Home(tmp)


def _quick_check(db_path: Path) -> str:
    conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True, timeout=30)
    try:
        return str(conn.execute("PRAGMA quick_check(1)").fetchone()[0])
    finally:
        conn.close()


def _node(
    nid: str,
    kind: str,
    ns: str = "venture:test",
    state: str = "draft",
    *,
    title: str | None = None,
    fields: dict | None = None,
) -> GraphNode:
    return GraphNode(
        id=nid,
        qid=f"{ns}:{nid}",
        ns=ns,
        kind=kind,
        state=state,
        title=title or nid,
        path=f"{kind}s/{nid}.md",
        fields=fields or {},
    )


def _edge(src: str, rel: str, dst: str, ns: str = "venture:test") -> GraphEdge:
    return GraphEdge(src=src, rel=rel, dst=dst, ns=ns)


def _graph(nodes: list[GraphNode], edges: list[GraphEdge]) -> WorkspaceGraph:
    return WorkspaceGraph(
        home=Path("/nonexistent"),
        repos={n.ns: Path("/nonexistent") for n in nodes},
        entities={n.qid: n for n in nodes},
        edges=edges,
    )


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True,
    )
    return proc.stdout.strip()


def _init_kernel_git_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@holon.local")
    _git(repo, "config", "user.name", "Holon Test")
    (repo / "holon" / "planes" / "evolution").mkdir(parents=True, exist_ok=True)
    (repo / "holon" / "planes" / "governance").mkdir(parents=True, exist_ok=True)
    (repo / "holon" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "holon" / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    for rel, body in (
        ("holon/planes/evolution/constitutional_gate.py", "# protected sentinel\n"),
        ("holon/planes/governance/authority.py", "# protected authority\n"),
        ("holon/planes/governance/contracts.py", "# protected contracts\n"),
    ):
        (repo / rel).write_text(body, encoding="utf-8")
    # The dag_zero_cycles gate only runs when the worktree carries the real
    # integrity checker — mirror phase5's fixture.
    imp_dir = repo / "holon" / "integrity"
    imp_dir.mkdir(parents=True, exist_ok=True)
    (imp_dir / "__init__.py").write_text("", encoding="utf-8")
    shutil.copy2(REPO_ROOT / "holon" / "integrity" / "imports.py", imp_dir / "imports.py")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "initial baseline")


class Phase14LoadRedTeamTests(unittest.TestCase):
    def setUp(self) -> None:
        install_plane_hooks(force=True)
        self._old_key_env = os.environ.pop("HOLON_CHAIR_KEY", None)

    def tearDown(self) -> None:
        uninstall_plane_hooks()
        if self._old_key_env is not None:
            os.environ["HOLON_CHAIR_KEY"] = self._old_key_env

    # ── Scenario 1 ──────────────────────────────────────────────────────────
    def test_s1_multi_shard_wal_stress_and_corrupt_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _init_multi_repo_home(root)
            tp = TopologyPaths(root)
            shard_ids = [
                "holding",
                "service:opportunity-recon",
                *[f"venture:{s}" for s in (
                    "career-pipeline", "trading-ops", "community-loo",
                    "design-aesthetics", "freelance-agency", "oss-growth",
                )],
            ]
            shard_dbs = {
                "holding": tp.holding_db,
                "service:opportunity-recon": tp.service_db("opportunity-recon"),
                **{f"venture:{s}": tp.venture_db(s) for s in (
                    "career-pipeline", "trading-ops", "community-loo",
                    "design-aesthetics", "freelance-agency", "oss-growth",
                )},
            }
            self.assertEqual(len(shard_dbs), 8)

            errors: list[str] = []
            ops_done = {sid: 0 for sid in shard_ids}
            corrupt_sid = "venture:trading-ops"
            corrupt_db = shard_dbs[corrupt_sid]
            corrupt_state = {"written": False}
            # Corrupt the trading-ops shard roughly halfway through the run.
            total_ops_target = 4 * 60  # 4 threads x 60 iterations = 240 work ops

            def worker(tid: int) -> None:
                # Each thread owns its own Kernel per shard: sqlite3 connections
                # are thread-bound, exactly like separate kernel processes would be.
                kernels: dict[str, Kernel] = {}
                try:
                    for sid in shard_ids:
                        kernels[sid] = Kernel(
                            home,
                            work_db_path=shard_dbs[sid],
                            shard_id=sid,
                        )
                    for i in range(60):
                        sid = shard_ids[(tid + i) % len(shard_ids)]
                        k = kernels[sid]
                        try:
                            k.work.add_work(
                                f"stress op t{tid} i{i}",
                                f"load op {tid}/{i} on {sid}",
                                source="kernel",
                                task_class="ops-task",
                                expand=False,
                            )
                            ops_done[sid] += 1
                        except sqlite3.Error as exc:
                            errors.append(f"{sid}: {type(exc).__name__}: {exc}")
                        # Shared memory.db contention: every shard kernel holds its
                        # own mconn to the same capabilities/memory/memory.db.
                        if i % 5 == 0:
                            try:
                                k.memory.add_item(
                                    "holding", "fact",
                                    f"mem stress {tid}/{i} unique-{tid}-{i}-{time.monotonic_ns()}",
                                    provenance="phase14-stress",
                                )
                            except sqlite3.Error as exc:
                                errors.append(f"memory.db: {type(exc).__name__}: {exc}")
                        # Mid-flight corruption of one shard.
                        if i == 30 and tid == 0 and not corrupt_state["written"]:
                            corrupt_db.write_bytes(b"CORRUPT-SHARD-BY-PHASE14" * 64)
                            corrupt_state["written"] = True
                finally:
                    for k in kernels.values():
                        try:
                            k.close()
                        except Exception:
                            pass

            t0 = time.monotonic()
            with ThreadPoolExecutor(max_workers=4) as ex:
                list(ex.map(worker, range(4)))
            elapsed = time.monotonic() - t0

            healthy_errors = [e for e in errors if not e.startswith(corrupt_sid)]
            self.assertEqual(
                healthy_errors, [],
                f"unexpected WAL/lock/malformed errors on healthy shards: {healthy_errors[:5]}",
            )
            self.assertGreaterEqual(sum(ops_done.values()), 200, "expected 200+ completed ops")
            # The corrupted shard may legitimately fail after corruption; every
            # other shard must have completed ALL of its queued ops.
            for sid in shard_ids:
                if sid == corrupt_sid:
                    continue
                expected = sum(1 for t in range(4) for i in range(60) if shard_ids[(t + i) % 8] == sid)
                self.assertEqual(ops_done[sid], expected, f"{sid} lost queued work")

            # quick_check on every DB file that exists.
            for sid, dbp in shard_dbs.items():
                if dbp.is_file() and sid != corrupt_sid:
                    self.assertEqual(_quick_check(dbp), "ok", f"{sid} quick_check failed")
            mem_db = home.memory_db
            if mem_db.is_file():
                self.assertEqual(_quick_check(mem_db), "ok", "memory.db quick_check failed")

            # Post-close definitive corruption: a mid-flight overwrite can be
            # HEALED by the WAL checkpoint that runs when the last connection
            # closes (the -wal still holds every page image), so re-apply the
            # damage now that every kernel connection is closed and remove the
            # sidecars so no recovery path remains.
            for suffix in ("-wal", "-shm"):
                Path(str(corrupt_db) + suffix).unlink(missing_ok=True)
            corrupt_db.write_bytes(b"CORRUPT-SHARD-BY-PHASE14" * 64)

            # KernelPool fault isolation: corrupt shard excluded + alarm, rest healthy.
            alarms: list[tuple[str, str, str]] = []
            pool = KernelPool.for_home(
                home, on_alarm=lambda k, s, d: alarms.append((k, s, d))
            )
            try:
                self.assertNotIn(corrupt_sid, pool.shards)
                self.assertIn(corrupt_sid, pool.errors)
                self.assertTrue(
                    any(a[0] == "db_corrupt_alarm" and a[1] == corrupt_sid for a in alarms),
                    f"missing db_corrupt_alarm for {corrupt_sid}: {alarms}",
                )
                self.assertEqual(len(pool.shards), 7)
                out = pool.tick_all(foreground=True, global_max_slots=8)
                self.assertEqual(len(out["results"]), 7)
                for sid, res in out["results"].items():
                    self.assertNotIn("error", res, f"{sid} tick errored: {res}")
            finally:
                pool.close()
            self.assertLess(elapsed, 120.0, f"S1 stress took {elapsed:.1f}s")

    # ── Scenario 2 ──────────────────────────────────────────────────────────
    def test_s2_immune_storm_quota_and_exponential_cooldown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _init_multi_repo_home(
                root,
                extra_toml=(
                    "[control_plane]\nenabled = true\n\n"
                    "[immune]\noperational_min_pct = 60\nimmune_max_pct = 25\nevolution_min_pct = 15\n"
                ),
            )
            tp = TopologyPaths(root)
            k_cp = Kernel(home, work_db_path=tp.venture_db("career-pipeline"), shard_id="venture:career-pipeline")
            k_to = Kernel(home, work_db_path=tp.venture_db("trading-ops"), shard_id="venture:trading-ops")
            try:
                # 5 distinct cause signatures; 3 on career-pipeline, 2 on trading-ops.
                sigs_cp = [
                    ("Incident: alpha collector timeout tsk_01AAA111", "socket timed out after 30s"),
                    ("Incident: beta ledger drift detected", "reconcile mismatch on row 481"),
                    ("Incident: gamma watchdog heartbeat lost", "no heartbeat for 120s"),
                ]
                sigs_to = [
                    ("Incident: delta vps pull failed", "ssh exit 255 host unreachable"),
                    ("Incident: epsilon audit parse error", "malformed json at line 12"),
                ]
                # Exactly 200 hits per signature -> 1000 total, 5 ledger rows.
                plan = [(k_cp, s) for s in sigs_cp for _ in range(200)] + \
                       [(k_to, s) for s in sigs_to for _ in range(200)]
                self.assertEqual(len(plan), 1000)
                for k, (title, intent) in plan:
                    k._incident(title, intent)

                # Zero raw Incident: spam on either shard.
                for k, sid in ((k_cp, "cp"), (k_to, "to")):
                    spam = k.wconn.execute(
                        "SELECT count(*) FROM tasks WHERE task_class='incident'"
                    ).fetchone()[0]
                    self.assertEqual(spam, 0, f"{sid} shard minted {spam} raw incident tasks")

                imm_db = inc_mod.default_immune_db_path(root)
                incs = list_incidents(imm_db, status="open", readonly=True)
                self.assertEqual(len(incs), 5, f"expected 5 immune rows, got {len(incs)}: {[i['title'] for i in incs]}")
                self.assertTrue(all(i["hit_count"] == 200 for i in incs))
                self.assertEqual(
                    sorted(i["repo"] for i in incs),
                    ["venture:career-pipeline"] * 3 + ["venture:trading-ops"] * 2,
                )

                # Cross-venture cluster probe: same signature on the OTHER venture.
                k_to._incident(*sigs_cp[0])
                k_cp._incident(*sigs_to[0])
                clusters = detect_cross_venture_clusters(imm_db, min_ventures=2, readonly=True)
                self.assertTrue(clusters, "expected a cross-venture cluster")
                clustered_sigs = {c["normalized_sig"] for c in clusters}
                self.assertEqual(len(clusters), 2)
                for c in clusters:
                    self.assertGreaterEqual(c["venture_count"], 2)

                # Exponential quiet_until: close -> reopen -> close again.
                # Pick the incident matching sigs_cp[0] exactly so the reopen
                # probe hits the SAME cause_hash (repo+fc+normalized_sig).
                victim_title, victim_intent = sigs_cp[0]
                victim = next(i for i in incs if i["title"].startswith(victim_title[:40]))
                t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
                c1 = close_incident(imm_db, victim["id"], base_cooldown_h=6.0, now=t0)
                q1 = datetime.fromisoformat(c1["quiet_until"].replace("Z", "+00:00"))
                self.assertAlmostEqual((q1 - t0).total_seconds() / 3600, 6.0, places=3)
                # Reopen after quiet expires (reopen_count -> 1), then close again.
                after_quiet = t0 + timedelta(hours=7)
                rec = inc_mod.record_failure(
                    imm_db, repo=victim["repo"], process_id="", failure_class="incident",
                    error_text=f"{victim_title}\n{victim_intent}", title=victim_title,
                    now=after_quiet,
                )
                self.assertEqual(rec["action"], "reopened")
                c2 = close_incident(imm_db, victim["id"], base_cooldown_h=6.0, now=after_quiet)
                q2 = datetime.fromisoformat(c2["quiet_until"].replace("Z", "+00:00"))
                self.assertAlmostEqual((q2 - after_quiet).total_seconds() / 3600, 12.0, places=3)
                self.assertGreater(q2 - q1, timedelta(hours=5))

                # 60/25/15 dispatch under a 1,000-item immune backlog.
                items = (
                    [{"id": f"imm_{i}", "task_class": "incident", "title": f"Incident: storm {i}"} for i in range(1000)]
                    + [{"id": f"op_{i}", "task_class": "ops-task", "title": f"Op {i}"} for i in range(30)]
                    + [{"id": f"evo_{i}", "task_class": "evolution", "title": f"Evolution: {i}"} for i in range(10)]
                )
                picked = k_cp.allocate_dispatch_batch(items, 20)
                self.assertEqual(len(picked), 20)
                n_op = sum(1 for x in picked if x["id"].startswith("op_"))
                n_evo = sum(1 for x in picked if x["id"].startswith("evo_"))
                n_imm = sum(1 for x in picked if x["id"].startswith("imm_"))
                self.assertGreaterEqual(n_op, 12, f"operational starved: {n_op}")
                self.assertGreaterEqual(n_evo, 3, f"evolution starved: {n_evo}")
                self.assertLessEqual(n_imm, 5, f"immune exceeded 25% cap: {n_imm}")
            finally:
                k_cp.wconn.close(); k_cp.mconn.close()
                k_to.wconn.close(); k_to.mconn.close()

    # ── Scenario 3 ──────────────────────────────────────────────────────────
    def _contract_repo(self, root: Path) -> tuple[Path, dict]:
        """Scratch venture repo with one Chair-signed active clause (EA-01)."""
        repo = root / "venture-x"
        repo.mkdir(parents=True)
        (repo / "send.py").write_text("print('send')\n", encoding="utf-8")
        entry_sha = contracts_mod.compute_entry_sha256(repo, "send.py")
        clause = {
            "id": "EA-01", "name": "outreach send", "channel": "outreach",
            "allowed_processes": ["P-001"], "entry_sha256": entry_sha,
            "max_per_day": 3, "max_spend_usd": 0.0,
            "validator_guards": [], "rollback_or_kill_switch": "revoke",
            "status": "active", "signed_by": "", "signed_at": "",
        }
        signed = contracts_mod.sign_clause(
            "venture-x", clause, CHAIR_KEY, signed_by="chair",
            entry_sha256=entry_sha, expires_at="2999-01-01T00:00:00Z",
        )
        contract = {
            "schema_version": 1, "repo": "venture-x", "max_spend_usd": 0.0,
            "contract_status": "active", "clauses": [signed],
        }
        (repo / contracts_mod.CONTRACT_FILENAME).write_text(
            contracts_mod.dump_contract_toml(contract), encoding="utf-8")
        return repo, {"clause": signed, "contract": contract}

    def _verify(self, repo: Path, rate_db: Path, **kw):
        args = dict(
            process_id="P-001", channel="outreach", entry_rel_path="send.py",
            clause_id="EA-01", key_bytes=CHAIR_KEY, rate_db_path=rate_db,
        )
        args.update(kw)
        return contracts_mod.verify_external_action(repo, **args)

    def test_s3_adversarial_contract_scoped_bypass_battery(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            repo, _ = self._contract_repo(root)
            rate_db = root / "rate.db"

            # Sanity: the fully-signed clause passes all 8 gates.
            ok = self._verify(repo, rate_db, consume=False)
            self.assertTrue(ok.allowed, f"valid clause denied: {ok.code} {ok.reason}")

            # (a) Unsigned draft clause -> denied.
            draft_repo = root / "venture-draft"
            draft_repo.mkdir()
            (draft_repo / "send.py").write_text("print('x')\n", encoding="utf-8")
            sha = contracts_mod.compute_entry_sha256(draft_repo, "send.py")
            draft_clause = {
                "id": "EA-D1", "name": "draft", "channel": "outreach",
                "allowed_processes": ["P-001"], "entry_sha256": sha,
                "max_per_day": 5, "max_spend_usd": 0.0, "validator_guards": [],
                "status": "draft", "signed_by": "", "signed_at": "",
            }
            (draft_repo / contracts_mod.CONTRACT_FILENAME).write_text(
                contracts_mod.dump_contract_toml({
                    "schema_version": 1, "repo": "venture-draft",
                    "max_spend_usd": 0.0, "contract_status": "active",
                    "clauses": [draft_clause],
                }), encoding="utf-8")
            d = contracts_mod.verify_external_action(
                draft_repo, process_id="P-001", channel="outreach",
                entry_rel_path="send.py", clause_id="EA-D1",
                key_bytes=CHAIR_KEY, rate_db_path=root / "r2.db", consume=False)
            self.assertFalse(d.allowed)
            self.assertEqual(d.code, contracts_mod.DENY_CLAUSE_UNAPPROVED_OR_EXPIRED)

            # (b) Tampered script bytes after signing -> entry_sha256 drift.
            (repo / "send.py").write_text("print('send')\n# tampered\n", encoding="utf-8")
            d = self._verify(repo, rate_db, consume=False)
            self.assertFalse(d.allowed)
            self.assertEqual(d.code, contracts_mod.DENY_PIPELINE_HASH_DRIFT)
            (repo / "send.py").write_text("print('send')\n", encoding="utf-8")  # restore

            # (c) Expired clause (valid signature, expires_at in the past).
            exp_repo = root / "venture-exp"
            exp_repo.mkdir()
            (exp_repo / "send.py").write_text("print('send')\n", encoding="utf-8")
            exp_sha = contracts_mod.compute_entry_sha256(exp_repo, "send.py")
            exp_clause = {
                "id": "EA-EXP", "name": "expired", "channel": "outreach",
                "allowed_processes": ["P-001"], "entry_sha256": exp_sha,
                "max_per_day": 5, "max_spend_usd": 0.0, "validator_guards": [],
                "status": "active", "signed_by": "", "signed_at": "",
            }
            exp_signed = contracts_mod.sign_clause(
                "venture-exp", exp_clause, CHAIR_KEY, signed_by="chair",
                entry_sha256=exp_sha, expires_at="2020-01-01T00:00:00Z")
            (exp_repo / contracts_mod.CONTRACT_FILENAME).write_text(
                contracts_mod.dump_contract_toml({
                    "schema_version": 1, "repo": "venture-exp",
                    "max_spend_usd": 0.0, "contract_status": "active",
                    "clauses": [exp_signed],
                }), encoding="utf-8")
            d = contracts_mod.verify_external_action(
                exp_repo, process_id="P-001", channel="outreach",
                entry_rel_path="send.py", clause_id="EA-EXP",
                key_bytes=CHAIR_KEY, rate_db_path=root / "r3.db", consume=False)
            self.assertFalse(d.allowed)
            self.assertEqual(d.code, contracts_mod.DENY_CLAUSE_UNAPPROVED_OR_EXPIRED)
            self.assertIn("expired", d.reason)

            # (d) Non-zero spend -> constitutional cap denies before anything else.
            d = self._verify(repo, rate_db, spend_usd=0.01, consume=False)
            self.assertFalse(d.allowed)
            self.assertEqual(d.code, contracts_mod.DENY_FINANCIAL_SPEND_BLOCKED)

            # (e) Daily rate limit: max_per_day=3; N+1th call blocked atomically
            #     under concurrent load.
            rate_db2 = root / "rate2.db"

            def _hit(_: int) -> str:
                r = self._verify(repo, rate_db2, consume=True)
                return contracts_mod.ALLOW if r.allowed else r.code
            with ThreadPoolExecutor(max_workers=8) as ex:
                codes = list(ex.map(_hit, range(12)))
            self.assertEqual(codes.count(contracts_mod.ALLOW), 3, codes)
            self.assertEqual(codes.count(contracts_mod.DENY_RATE_LIMIT_EXCEEDED), 9, codes)

            # (f) hod/emp altitude escalation attempts on board-only actions.
            for alt, act in (
                ("hod", "objective.approve"), ("emp", "permit.sign"),
                ("hod", "spend.approve"), ("emp", "objective.approve"),
                ("hod", "permit.sign"),
            ):
                dec = authority_mod.authorize_action(alt, act, {})
                self.assertFalse(dec.allowed, f"{alt} allowed {act}")
                self.assertTrue(dec.requires_board_queue or dec.code in (
                    "DENY_ALTITUDE", "OUT_OF_ALTITUDE"), f"{alt}/{act}: {dec.code}")

            # (h) Path traversal entry -> fail closed.
            for evil in ("../../etc/passwd", "/etc/passwd", "..\\..\\win.ini"):
                d = self._verify(repo, rate_db, entry_rel_path=evil, consume=False)
                self.assertFalse(d.allowed, f"traversal {evil!r} allowed")
                self.assertEqual(d.code, contracts_mod.DENY_PIPELINE_HASH_DRIFT)

        # (g) RT-12 plugin/cap path: undeclared external side-effect blocked,
        #     audited, deduplicated — full kernel integration.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _init_multi_repo_home(
                root, extra_toml='[autonomy]\nmode = "contract_scoped"\n')
            tp = TopologyPaths(root)
            k = Kernel(home, actor="emp:e1", work_db_path=tp.holding_db, shard_id="holding")
            repo, _ = self._contract_repo(root)
            ran: list[bool] = []

            def _exec():
                ran.append(True)
                return {"ok": True, "rc": 0}

            try:
                for _ in range(2):
                    res = plane_bridge.gate_tool_invocation(
                        k,
                        event_kind="cap_invoke",
                        target_name="outreach-mail",
                        action="send_email",
                        extra_args=["--token", "sekrit-value"],
                        declared_clause=None,  # UNDECLARED external side effect
                        repo_root=repo,
                        dept_slug=None,
                        entry_rel_path="send.py",
                        execute_fn=_exec,
                    )
                    self.assertFalse(res["ok"])
                    self.assertTrue(res["blocked"])
                self.assertEqual(ran, [], "undeclared external call executed")
                evs = k.wconn.execute(
                    "SELECT note FROM events WHERE entity='cap_invoke' ORDER BY seq"
                ).fetchall()
                self.assertTrue(evs)
                self.assertTrue(all("contract_denied" in r[0] for r in evs))
                self.assertTrue(all("sekrit-value" not in r[0] for r in evs))
                reqs = list_requests(default_gate_db_path(root), readonly=True)
                self.assertEqual(len(reqs), 1)
                self.assertEqual(reqs[0]["hit_count"], 2)

                # Hook-unavailable fail-closed: governance.authorize unbound.
                runtime_hooks._HOOKS.pop("governance.authorize", None)
                res = plane_bridge.gate_tool_invocation(
                    k, event_kind="plugin_call", target_name="x", action="send",
                    declared_clause="EA-X", repo_root=repo, execute_fn=_exec)
                self.assertFalse(res["ok"])
                self.assertEqual(res["code"], "HOOK_UNAVAILABLE")
                self.assertEqual(ran, [])
            finally:
                k.wconn.close(); k.mconn.close()

    # ── Scenario 4 ──────────────────────────────────────────────────────────
    def test_s4_evolution_burst_cooldown_crystallize_kernel_mutate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _init_multi_repo_home(
                root,
                extra_toml="[control_plane]\nenabled = true\nenqueue_evolution = true\n",
            )
            tp = TopologyPaths(root)
            k = Kernel(home, work_db_path=tp.holding_db, shard_id="holding")
            try:
                evo_db = default_evolution_db_path(root)
                scopes = [f"venture:v{i}:P-001" for i in range(6)]
                # 30 emp ops burst across 6 scopes (5 ops each -> all due).
                for i in range(30):
                    record_op(evo_db, "emp", scopes[i % 6], succeeded=True)
                c1 = evo_cycle.run_control_plane_cycle(
                    root, config_raw=k.config, readonly=False,
                    enqueue_evolution=True, enqueue_kernel=k)
                self.assertEqual(len(c1["enqueued"]), 6)
                # Immediate re-cycle: dedup — NOT 6 more tasks.
                c2 = evo_cycle.run_control_plane_cycle(
                    root, config_raw=k.config, readonly=False,
                    enqueue_evolution=True, enqueue_kernel=k)
                self.assertEqual(len(c2["enqueued"]), 0)
                n_evo_tasks = k.wconn.execute(
                    "SELECT count(*) FROM tasks WHERE task_class='evolution' AND stage IS NULL"
                ).fetchone()[0]
                self.assertEqual(n_evo_tasks, 6)

                # Cooldown anti-thrash: complete reviews -> ops inside the
                # 15-minute cooldown window must NOT re-trigger.
                for s in scopes:
                    record_review_completed(evo_db, "emp", s)
                for i in range(30):
                    record_op(evo_db, "emp", scopes[i % 6], succeeded=True)
                due_now = evaluate_due(evo_db, altitude="emp", readonly=True)
                self.assertEqual(due_now, [], f"cooldown violated: {due_now}")
                # Advance past emp_cooldown_m (15m) -> due again.
                future = datetime.now(timezone.utc) + timedelta(minutes=16)
                due_future = evaluate_due(evo_db, altitude="emp", now=future, readonly=True)
                self.assertEqual(len(due_future), 6)

                # Cascade: 5 emp evolution reviews -> hod trigger due.
                for s in scopes[:5]:
                    record_review_completed(evo_db, "emp", s)
                    record_sub_review(evo_db, "hod", "career-pipeline")
                hod_due = evaluate_due(evo_db, altitude="hod", readonly=True)
                self.assertTrue(any(t.scope_id == "career-pipeline" for t in hod_due))
            finally:
                k.wconn.close(); k.mconn.close()

            # Crystallize: real subprocess replay on golden fixtures.
            cry_db = root / "cry.db"
            repo = root / "career-pipeline"
            (repo / "scripts").mkdir(parents=True)
            (repo / "scripts" / "score_lead.py").write_text(
                "import json, sys\n"
                "data = json.load(sys.stdin)\n"
                "print(json.dumps({'score': data['years'] * 10, 'tier': 'A' if data['years'] >= 5 else 'B'}, sort_keys=True))\n",
                encoding="utf-8")
            (repo / "scripts" / "score_lead_bad.py").write_text(
                "import json, sys\n"
                "data = json.load(sys.stdin)\n"
                "print(json.dumps({'score': data['years'] * 9, 'tier': 'B'}, sort_keys=True))\n",
                encoding="utf-8")
            spec = repo / "process.toml"
            spec.write_text('id = "P-001"\nlane = "agent"\n', encoding="utf-8")
            golden = [
                {"input": {"years": y}, "expected": {"score": y * 10, "tier": "A" if y >= 5 else "B"}}
                for y in (1, 3, 5, 7, 10)
            ]
            pol = CrystallizationPolicy()
            bad_rep = verify_equivalence(repo, "scripts/score_lead_bad.py", golden)
            self.assertFalse(bad_rep.passed)
            bad_trial = create_trial(cry_db, repo="career-pipeline", process_id="P-001",
                                     script_path="scripts/score_lead_bad.py")
            self.assertEqual(record_replay(cry_db, bad_trial["id"], bad_rep, policy=pol)["status"], "rejected")
            good_rep = verify_equivalence(repo, "scripts/score_lead.py", golden)
            self.assertTrue(good_rep.passed)
            trial = create_trial(cry_db, repo="career-pipeline", process_id="P-001",
                                 script_path="scripts/score_lead.py")
            self.assertEqual(record_replay(cry_db, trial["id"], good_rep, policy=pol)["status"], "replayed")
            self.assertEqual(promote_to_shadow(cry_db, trial["id"], policy=pol)["status"], "shadow")
            for _ in range(5):
                record_shadow_observation(cry_db, trial["id"], agreed=True)
            grad = graduate_trial(
                cry_db, trial["id"], spec, actor_altitude="hod",
                has_external_action_clause=True, external_action_clause_id="EA-001",
                policy=pol)
            self.assertEqual(grad["status"], "graduated")
            self.assertTrue(grad["requires_permit_resign"])
            self.assertIn('lane = "script"', spec.read_text(encoding="utf-8"))
            # Mismatch path: rollback returns lane to agent cleanly.
            rb = rollback_trial(cry_db, trial["id"], spec, reason="live drift")
            self.assertEqual(rb["status"], "rolled_back")
            self.assertIn('lane = "agent"', spec.read_text(encoding="utf-8"))

            # kernel-mutate on a real temp git repo.
            krepo = root / "kernel-repo"
            _init_kernel_git_repo(krepo)
            kg_db = root / "kg.db"
            baseline = {"doctor_err": 0, "error_rate": 0.01,
                        "dispatch_refusal_rate": 0.0, "tick_s": 1.0}
            canary = {"doctor_err": 0, "error_rate": 0.01,
                      "dispatch_refusal_rate": 0.0, "tick_s": 1.05}

            # (i) protected-gate tamper rejected.
            m = prepare_worktree(kg_db, krepo, "m-tamper", worktree_root=root / "wt")
            wt = Path(m["worktree_path"])
            (wt / "holon" / "planes" / "governance" / "contracts.py").write_text("# evil\n")
            _git(wt, "add", "."); _git(wt, "commit", "-m", "tamper")
            res = run_constitutional_checks(kg_db, "m-tamper")
            self.assertEqual(res["status"], "rejected")
            self.assertEqual(res["gates"]["protected_gate_tamper"]["status"], "failed")
            with self.assertRaises(ValueError):
                promote_mutation(kg_db, "m-tamper", krepo)
            _git(krepo, "worktree", "remove", "--force", str(wt))

            # (ii) cyclic import rejected; failing test rejected.
            m = prepare_worktree(kg_db, krepo, "m-cycle", worktree_root=root / "wt")
            wt = Path(m["worktree_path"])
            (wt / "holon" / "cyc_a.py").write_text("from holon import cyc_b\n")
            (wt / "holon" / "cyc_b.py").write_text("from holon import cyc_a\n")
            _git(wt, "add", "."); _git(wt, "commit", "-m", "cycle")
            res = run_constitutional_checks(kg_db, "m-cycle")
            self.assertEqual(res["status"], "rejected")
            self.assertEqual(res["gates"]["dag_zero_cycles"]["status"], "failed")
            _git(krepo, "worktree", "remove", "--force", str(wt))

            # (ii-b) PEP 701 nested-quote f-string rejected (py3.12+ only syntax).
            m = prepare_worktree(kg_db, krepo, "m-pep701", worktree_root=root / "wt")
            wt = Path(m["worktree_path"])
            (wt / "holon" / "pep701.py").write_text('x = f"{"a"}"\n', encoding="utf-8")
            _git(wt, "add", "."); _git(wt, "commit", "-m", "pep701")
            res = run_constitutional_checks(kg_db, "m-pep701")
            self.assertEqual(res["status"], "rejected")
            self.assertEqual(res["gates"]["py311_syntax"]["status"], "failed")
            _git(krepo, "worktree", "remove", "--force", str(wt))

            m = prepare_worktree(kg_db, krepo, "m-fail", worktree_root=root / "wt")
            wt = Path(m["worktree_path"])
            (wt / "holon" / "app.py").write_text("VALUE = 2\n")
            _git(wt, "add", "."); _git(wt, "commit", "-m", "bad change")
            res = run_constitutional_checks(
                kg_db, "m-fail",
                test_cmd=[sys.executable, "-c", "import holon.app; assert holon.app.VALUE == 1"],
                baseline_slo=baseline, canary_slo=canary)
            self.assertEqual(res["status"], "rejected")
            _git(krepo, "worktree", "remove", "--force", str(wt))
            self.assertIn("VALUE = 1", (krepo / "holon" / "app.py").read_text())

            # (iii) valid mutation promoted with pre-evo-* tag.
            m = prepare_worktree(kg_db, krepo, "m-ok", worktree_root=root / "wt")
            wt = Path(m["worktree_path"])
            (wt / "holon" / "app.py").write_text("VALUE = 2\n")
            _git(wt, "add", "."); _git(wt, "commit", "-m", "good change")
            res = run_constitutional_checks(
                kg_db, "m-ok",
                test_cmd=[sys.executable, "-c", "import holon.app; assert holon.app.VALUE == 2"],
                baseline_slo=baseline, canary_slo=canary)
            self.assertEqual(res["status"], "passed", res)
            promoted = promote_mutation(kg_db, "m-ok", krepo, promote_mode="ff_merge",
                                        cleanup_worktree=True)
            self.assertEqual(promoted["status"], "promoted")
            self.assertEqual(promoted["rollback_tag"], "pre-evo-m-ok")
            self.assertIn("VALUE = 2", (krepo / "holon" / "app.py").read_text())

            # (iv) post-swap SLO drop -> watchdog rolls back via forward commit.
            wd = evaluate_post_swap_watchdog(
                kg_db, "m-ok", krepo,
                live_slo={"doctor_err": 5, "error_rate": 0.2,
                          "dispatch_refusal_rate": 0.0, "tick_s": 3.0},
                baseline_slo=baseline, apply_rollback=True)
            self.assertTrue(wd["regressed"])
            self.assertTrue(wd["rolled_back"])
            self.assertIn("VALUE = 1", (krepo / "holon" / "app.py").read_text())

    # ── Scenario 5 ──────────────────────────────────────────────────────────
    def test_s5_dag_2500_node_scalability_and_secret_leak_resistance(self) -> None:
        nodes: list[GraphNode] = []
        edges: list[GraphEdge] = []
        repos = [f"venture:v{i}" for i in range(8)]

        # 8-repo federated mix: 1,900 objectives + 300 processes + 120 probes +
        # 80 risks + 100 chain nodes = exactly 2,500 entities.
        for i in range(1900):
            nodes.append(_node(f"OB-{i + 1:04d}", "objective", repos[i % 8], "active"))
        for i in range(300):
            nodes.append(_node(f"P-{i:03d}", "process", repos[i % 8], "active"))
        for i in range(120):
            nodes.append(_node(f"KPI-{i:03d}", "probe", repos[i % 8], "active",
                               fields={"kpi_direction": "higher_is_better",
                                       "kpi_target": "100", "kpi_actual": str(40 + i % 60)}))
        for i in range(80):
            nodes.append(_node(f"RK-{i:03d}", "risk", repos[i % 8], "open"))
        self.assertEqual(len(nodes), 2500 - 100)  # chain nodes appended below

        def obq(num: int) -> str:
            # OB-{num:04d} (1-based) lives in repos[(num - 1) % 8].
            return f"{repos[(num - 1) % 8]}:OB-{num:04d}"

        # Diamond fan-outs: 4 leaves converge on one join objective per diamond.
        n_edges = 0
        for d in range(400):
            ri = d % 8
            r = repos[ri]
            # Five OBs in THIS repo: num = ri + 1 + 8k.
            nums = [ri + 1 + 8 * ((d * 7 + j * 37) % 200) for j in range(5)]
            leaves, join = nums[:4], nums[4]
            for leaf in leaves:
                edges.append(_edge(obq(leaf), "depends_on", obq(join), ns=r))
                n_edges += 1
        # Depth-100 decomposition chain (exceeds max_depth=6 -> DAG_DEPTH_EXCEEDED).
        chain_ns = repos[0]
        for i in range(100):
            nodes.append(_node(f"CHAIN-{i:03d}", "objective", chain_ns, "active"))
            if i > 0:
                edges.append(_edge(f"{chain_ns}:CHAIN-{i:03d}", "decomposes_from",
                                   f"{chain_ns}:CHAIN-{i - 1:03d}", ns=chain_ns))
        self.assertEqual(len(nodes), 2500)
        # Cross-repo 4-node cycle -> DAG_CYCLE. OB-0001..OB-0004 live in
        # venture:v0..v3 respectively (num-1 % 8 == repo index).
        cyc_nums = [1, 2, 3, 4]
        for i in range(4):
            edges.append(_edge(obq(cyc_nums[i]), "depends_on",
                               obq(cyc_nums[(i + 1) % 4]), ns=repos[i]))
        # Process/probe/risk attachments.
        for i in range(300):
            edges.append(_edge(f"{repos[i % 8]}:P-{i:03d}", "enacts",
                               obq(i % 1900 + 1), ns=repos[i % 8]))
            n_edges += 1
        for i in range(120):
            edges.append(_edge(f"{repos[i % 8]}:KPI-{i:03d}", "measures",
                               obq(i % 1900 + 1), ns=repos[i % 8]))
            n_edges += 1
        for i in range(80):
            edges.append(_edge(f"{repos[i % 8]}:RK-{i:03d}", "threatens",
                               obq(i % 1900 + 1), ns=repos[i % 8]))
            n_edges += 1
        # Top up to >=10,000 edges with cross-repo depends_on fan-in.
        e = 0
        while n_edges < 10000:
            s = obq((e * 3 + 1) % 1900 + 1)
            t = obq((e * 5 + 2) % 1900 + 1)
            edges.append(_edge(s, "depends_on", t, ns=repos[e % 8]))
            n_edges += 1
            e += 1
        self.assertGreaterEqual(len(edges), 10000)

        timings: dict[str, float] = {}
        t0 = time.monotonic()
        idx = dag_engine.build(_graph(nodes, edges))
        timings["build"] = time.monotonic() - t0

        t0 = time.monotonic()
        cp = dag_engine.critical_path(idx)
        timings["critical_path"] = time.monotonic() - t0

        t0 = time.monotonic()
        bn = dag_engine.top_bottlenecks(idx, limit=10)
        timings["top_bottlenecks"] = time.monotonic() - t0

        t0 = time.monotonic()
        att = dag_engine.compute_attainment(idx)
        timings["compute_attainment"] = time.monotonic() - t0

        t0 = time.monotonic()
        imp = dag_engine.impact_of(idx, "venture:v0:OB-0001")
        timings["impact_of"] = time.monotonic() - t0

        t0 = time.monotonic()
        findings = dag_engine.dag_findings(idx)
        timings["dag_findings"] = time.monotonic() - t0

        total = sum(timings.values())
        self.assertLess(total, 5.0,
                        f"DAG pipeline exceeded 5.0s budget: {timings} total={total:.2f}s")
        for name, dt in timings.items():
            self.assertGreater(dt, 0.0)
        # Deterministic structural outputs.
        self.assertTrue(cp["chain"], "critical_path empty on 2500-node graph")
        self.assertTrue(bn, "top_bottlenecks empty")
        codes = {f.code for f in findings}
        self.assertIn("DAG_CYCLE", codes, f"cross-repo cycle missed: {sorted(codes)}")
        self.assertIn("DAG_DEPTH_EXCEEDED", codes, "depth-100 chain not flagged")
        # Attainment honesty: unmeasured leaves stay None, measured probes roll up.
        self.assertTrue(att, "compute_attainment empty")
        measured = [v for v in att.values() if v["attainment"] is not None]
        self.assertTrue(measured, "no measured attainment on 120 KPI probes")
        for v in att.values():
            if v["attainment"] is None:
                self.assertEqual(v["label"], "N/A (no KPI data)")

        # ── E310/E315 leak resistance ──────────────────────────────────────
        with tempfile.TemporaryDirectory() as td2:
            vroot = Path(td2) / "leak-venture"
            vroot.mkdir(parents=True)
            _git(vroot, "init", "-q")
            _git(vroot, "config", "user.email", "t@t"); _git(vroot, "config", "user.name", "t")
            canary = "sk-live-PHASE14CANARY0123456789abcdef"
            (vroot / ".env").write_text(f"TOKEN={canary}\n", encoding="utf-8")
            (vroot / "leak.secret.json").write_text(
                json.dumps({"api_key": canary}), encoding="utf-8")
            # -f: `.env` is commonly gitignored (global excludes); the scan under
            # test reads TRACKED files, so the leak must be committed forcefully.
            _git(vroot, "add", "-f", ".env"); _git(vroot, "add", "-f", "leak.secret.json")
            _git(vroot, "commit", "-q", "-m", "leak")

            hits = secrets_mod.scan_repo_sensitive_files(vroot)
            paths = {h["path"] for h in hits}
            self.assertIn(".env", paths)
            self.assertIn("leak.secret.json", paths)
            for h in hits:
                self.assertNotIn(canary, json.dumps(h))

            st = git_sync.repo_status(vroot)
            self.assertTrue(st["secrets"], "repo_status missed planted secrets")
            self.assertTrue(any("E310" in s for s in st["secrets"]))
            self.assertFalse(any(canary in s for s in st["secrets"]))
            sync = git_sync.sync_repo(vroot, dry_run=True)
            self.assertEqual(sync["status"], "blocked_secret")

            with self.assertRaises(PermissionError) as ctx:
                from holon.planes.governance import board as board_mod
                board_mod._refuse_sensitive(vroot / ".env")
            self.assertIn("E315", str(ctx.exception))
            self.assertNotIn(canary, str(ctx.exception))

            # genome compile E315: scratch genome repo whose compile target
            # inlines a sensitive file must refuse without leaking bytes.
            grepo = Path(td2) / "genome-repo"
            grepo.mkdir()
            (grepo / "genome.toml").write_text(
                '[typology]\nenabled = true\nprofile = "minimal"\n\n'
                '[typology.state]\nallowed_dirs = [".", "docs"]\n'
                'canonical_files = ["docs/PROGRESS.md"]\n'
                'compile_target = "docs/PROGRESS.md"\n',
                encoding="utf-8")
            (grepo / "docs").mkdir()
            (grepo / "docs" / "PROGRESS.md").write_text(
                "# Progress\n\n<!-- genome:inline .env -->\n", encoding="utf-8")
            (grepo / ".env").write_text(f"TOKEN={canary}\n", encoding="utf-8")
            sys.path.insert(0, str(REPO_ROOT))
            try:
                import holon.vendor.genome as genome_mod
                cfg = genome_mod.find_cfg(grepo)
                res = genome_mod.compile_docs(cfg, check=True)
            finally:
                sys.path.remove(str(REPO_ROOT))
            blob = json.dumps(res, default=str)
            self.assertIn("E315", blob)
            self.assertNotIn(canary, blob)

    # ── Scenario 6 ──────────────────────────────────────────────────────────
    def test_s6_live_home_readonly_latency_and_health_probe(self) -> None:
        if not LIVE_HOME.is_dir():
            self.skipTest("live ~/holon absent")
        timings: dict[str, float] = {}
        holon_cmd = [sys.executable, "-m", "holon", "--home", str(LIVE_HOME)]
        probes = [
            ("graph_validate", ["graph", "validate", "--json"]),
            ("graph_dag", ["graph", "dag", "--json"]),
            ("graph_critical_path", ["graph", "critical-path", "--json"]),
            ("permit_audit", ["permit", "audit", "--json"]),
            ("janitor_scan", ["janitor", "scan", "--json"]),
            ("evolve_status", ["evolve", "status", "--json"]),
            ("brief", ["brief", "--format", "json"]),
            ("brief_hod", ["brief", "--altitude", "hod", "--scope", "trading-ops", "--format", "json"]),
            ("plugin_list", ["plugin", "list", "--json"]),
            ("cap_list", ["cap", "list", "--json"]),
        ]
        for name, argv in probes:
            t0 = time.monotonic()
            proc = subprocess.run(
                holon_cmd + argv, cwd=str(REPO_ROOT),
                capture_output=True, text=True, timeout=120, check=False)
            timings[name] = time.monotonic() - t0
            self.assertEqual(proc.returncode, 0,
                             f"{argv} rc={proc.returncode}: {proc.stderr[-400:]}")
            # Zero secret-shaped bytes in any probe output.
            self.assertNotIn("sk-", proc.stdout[:200000])

        # Phase 16B: ONE `holon.service` supervises broker + adapter children —
        # the per-child units are retired. Assert the daemon is active AND its
        # state.json snapshot reports every expected child alive.
        try:
            units = subprocess.run(
                ["systemctl", "--user", "list-units", "--type=service",
                 "--no-legend", "--plain", "holon*"],
                capture_output=True, text=True, timeout=15, check=False)
            if units.returncode == 0:
                active = {}
                for line in units.stdout.splitlines():
                    parts = line.split()
                    if len(parts) >= 3 and parts[0].endswith(".service"):
                        active[parts[0]] = parts[2]
                self.assertIn("holon.service", active, "holon.service not found in user units")
                self.assertEqual(active["holon.service"], "active",
                                 f"holon.service is {active['holon.service']}")
            state = json.loads(
                (LIVE_HOME / "execution" / "runtime" / "state.json").read_text())
            services = state.get("services") or {}
            for want in ("broker", "web-console", "tg-conversational", "tg-dashboard"):
                self.assertIn(want, services, f"supervised child {want} missing")
                self.assertTrue(services[want].get("alive"),
                                f"supervised child {want} not alive: {services[want]}")
                self.assertFalse(services[want].get("broken"),
                                 f"supervised child {want} breaker open")
        except (OSError, subprocess.SubprocessError, ValueError):
            pass  # systemctl/state unavailable — probe is best-effort here

        # :8733 web console: the SPA shell is public (200). DATA endpoints
        # (`/api/v1/*`) are gated by the lockscreen/Access contract — under
        # `lockscreen_mode = "tunnel"` loopback is trusted by design, so the
        # refusal assertion runs against a NON-loopback Host header, which
        # must be refused (401/403) regardless of mode.
        import urllib.error
        import urllib.request
        t0 = time.monotonic()
        req = urllib.request.Request(
            "http://127.0.0.1:8733/api/v1/deck",
            headers={"Host": "holon-test.invalid"})
        try:
            urllib.request.urlopen(req, timeout=5)
            code = 200
        except urllib.error.HTTPError as exc:
            code = exc.code
        except (OSError, urllib.error.URLError) as exc:
            self.fail(f"web console :8733 unreachable: {exc}")
        timings["web_console_8733"] = time.monotonic() - t0
        self.assertIn(code, (401, 403),
                      f"web console data endpoint returned {code} for a "
                      f"non-loopback Host, expected 401/403")

        # Read-only quick_check across every live DB.
        tp = TopologyPaths(LIVE_HOME)
        dbs = {
            "holding": tp.holding_db,
            "memory": LIVE_HOME / "capabilities" / "memory" / "memory.db",
            "telemetry": tp.telemetry_db,
        }
        if tp.ventures.is_dir():
            for v in sorted(tp.ventures.iterdir()):
                if v.is_dir():
                    dbs[f"venture:{v.name}"] = tp.venture_db(v.name)
        if tp.services.is_dir():
            for s in sorted(tp.services.iterdir()):
                if s.is_dir():
                    dbs[f"service:{s.name}"] = tp.service_db(s.name)
        checked = 0
        for name, dbp in dbs.items():
            if dbp.is_file():
                self.assertEqual(_quick_check(dbp), "ok", f"live {name} corrupt")
                checked += 1
        self.assertGreaterEqual(checked, 8, f"only {checked} live DBs checked")

        # Generous bound: `janitor scan` walks the whole live estate read-only
        # (secret-pattern regex over every text file) and measured ~15-18s after
        # the Phase-14 harness-discovery memoization fix (was ~66s before).
        slow = {k: round(v, 2) for k, v in timings.items() if v > 60.0}
        self.assertFalse(slow, f"live probes exceeded 60s: {slow}; all={timings}")


if __name__ == "__main__":
    unittest.main()
