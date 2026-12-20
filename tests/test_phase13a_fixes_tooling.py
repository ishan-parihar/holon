"""Phase 13A tests: multi-repo auth/nowake/singleton triggers and RT-05/06/08/09/12."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from holon import cli, mcp
from holon.core.paths import Home
from holon.core.topology import TopologyPaths
from holon.execution import plane_bridge, pool, security
from holon.execution.service import Kernel
from holon.graph.loader import load_workspace_graph
from holon.graph.models import AlignmentScore, WorkspaceGraph
from holon.graph.validator import validate_workspace
from holon.integrity import doctor
from holon.planes.governance.gate_queue import default_gate_db_path, list_requests
from holon.planes.runtime_wiring import install_plane_hooks, uninstall_plane_hooks


def _make_multi_repo_home(tmp: Path) -> Home:
    (tmp / "holding").mkdir(parents=True)
    (tmp / "holding" / "holding.toml").write_text('name = "holding"\n', encoding="utf-8")
    (tmp / "ventures" / "alpha").mkdir(parents=True)
    (tmp / "ventures" / "alpha" / "layout.toml").write_text('slug = "alpha"\n', encoding="utf-8")
    (tmp / "var" / "db" / "ventures").mkdir(parents=True)
    (tmp / "holon.toml").write_text(
        '[autonomy]\nmode = "contract_scoped"\n',
        encoding="utf-8",
    )
    return Home(tmp)


class TestPhase13AMultiRepoAuthAndDoctor(unittest.TestCase):
    def test_venture_shard_inherits_holding_chair_key_hash_and_instance_id(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _make_multi_repo_home(root)
            tp = TopologyPaths(root)
            key_file = root / "chair.key"
            with mock.patch.dict(os.environ, {"HOLON_CHAIR_KEY_FILE": str(key_file)}):
                hk = Kernel(home, work_db_path=tp.holding_db, shard_id="holding")
                hk.auth.init_chair_key()
                holding_iid = hk.auth.instance_id
                self.assertTrue(hk.auth.configured)

                # Venture shard has NO chair_key_hash or instance_id of its own.
                vk = Kernel(home, work_db_path=tp.venture_db("alpha"), shard_id="venture:alpha")
                self.assertTrue(vk.auth.configured)
                self.assertEqual(vk.auth.instance_id, holding_iid)
                self.assertEqual(vk.auth.chair_key_path(), hk.auth.chair_key_path())

                # Doctor on the venture shard must NOT fire security.auth.
                findings = doctor.run(vk)
                sec_auth = [f for f in findings if f.get("check") == "security.auth"]
                self.assertEqual(sec_auth, [], f"unexpected security.auth: {sec_auth}")

                # CLI dispatch in multi_repo mode must NOT create execution/runtime/work.db stub.
                # (Sprint 1: `home.work_db` now resolves to the holding shard itself, so the
                # ghost path is named literally — that is the file the defect grew.)
                stub = home.root / "execution" / "runtime" / "work.db"
                if stub.exists():
                    stub.unlink()
                rc = cli.main(["--home", str(root), "whoami", "--json"])
                self.assertEqual(rc, 0)
                self.assertFalse(stub.exists(), "CLI dispatch created empty work.db stub in multi_repo mode")

                vk.wconn.close()
                vk.mconn.close()
                hk.wconn.close()
                hk.mconn.close()

    def test_paused_wave_venture_shard_suppresses_schedule_nowake(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _make_multi_repo_home(root)
            tp = TopologyPaths(root)
            hk = Kernel(home, work_db_path=tp.holding_db, shard_id="holding")
            vk = Kernel(home, work_db_path=tp.venture_db("alpha"), shard_id="venture:alpha")
            # Active employee + paused recurring schedule (no wake schedules)
            vk.wconn.execute(
                "INSERT INTO departments(id, slug, name, created_at) VALUES ('d1','alpha','Alpha','2026-01-01T00:00:00Z')"
            )
            vk.wconn.execute(
                "INSERT INTO employees(id, name, title, dept_id, job_description, driver, roles, status, hired_at, hired_reason) "
                "VALUES ('e1','Worker','Executor','d1','Worker JD','test-driver','[\"executor\"]','active','2026-01-01T00:00:00Z','test')"
            )
            vk.wconn.execute(
                "INSERT INTO schedules(id, kind, cron, enabled, created_at) "
                "VALUES ('s1','recurring','0 9 * * *',0,'2026-01-01T00:00:00Z')"
            )
            vk.wconn.commit()
            nowake = [f for f in doctor.run(vk) if f.get("check") == "schedule.nowake"]
            self.assertEqual(nowake, [], f"paused-wave shard should suppress schedule.nowake: {nowake}")
            vk.wconn.close()
            vk.mconn.close()
            hk.wconn.close()
            hk.mconn.close()

    def test_non_holding_shard_skips_singleton_triggers(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _make_multi_repo_home(root)
            tp = TopologyPaths(root)
            vk = Kernel(home, work_db_path=tp.venture_db("alpha"), shard_id="venture:alpha")
            with mock.patch.object(vk, "_backup", side_effect=AssertionError("backup ran on venture shard")), \
                 mock.patch.object(vk, "_keys_gc", side_effect=AssertionError("keys_gc ran on venture shard")), \
                 mock.patch.object(vk, "_memory_expiry", side_effect=AssertionError("expiry ran on venture shard")), \
                 mock.patch.object(vk, "_lint_health", side_effect=AssertionError("rubric ran on venture shard")):
                vk.triggers()
            vk.wconn.close()
            vk.mconn.close()


class TestPhase13AToolingRedTeamClosures(unittest.TestCase):
    def setUp(self):
        install_plane_hooks(force=True)

    def tearDown(self):
        uninstall_plane_hooks()

    def test_rt12_external_invocation_blocked_audited_and_deduped(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _make_multi_repo_home(root)
            tp = TopologyPaths(root)
            k = Kernel(home, actor="emp:e1", work_db_path=tp.holding_db, shard_id="holding")
            ran = []

            def _exec():
                ran.append(True)
                return {"ok": True, "rc": 0}

            res1 = plane_bridge.gate_tool_invocation(
                k,
                event_kind="cap_invoke",
                target_name="outreach-mail",
                action="send_email",
                extra_args=["--token", "super-secret-value", "--dry-run"],
                declared_clause="EA-OUTREACH-01",
                repo_root=root / "ventures" / "alpha",
                dept_slug="alpha",
                entry_rel_path="send_email.py",
                execute_fn=_exec,
            )
            res2 = plane_bridge.gate_tool_invocation(
                k,
                event_kind="cap_invoke",
                target_name="outreach-mail",
                action="send_email",
                extra_args=["--token=another-secret"],
                declared_clause="EA-OUTREACH-01",
                repo_root=root / "ventures" / "alpha",
                dept_slug="alpha",
                entry_rel_path="send_email.py",
                execute_fn=_exec,
            )
            self.assertFalse(res1["ok"])
            self.assertTrue(res1["blocked"])
            self.assertFalse(res2["ok"])
            self.assertEqual(ran, [], "blocked external invocation must not execute")

            # Hash-chained events recorded with secrets redacted!
            ev_rows = k.wconn.execute(
                "SELECT entity, note FROM events WHERE entity='cap_invoke' ORDER BY seq"
            ).fetchall()
            self.assertEqual(len(ev_rows), 2)
            for row in ev_rows:
                note = row[1]
                self.assertIn("contract_denied", note)
                self.assertNotIn("super-secret-value", note)
                self.assertNotIn("another-secret", note)
                self.assertIn("[REDACTED]", note)

            # Deduplicated into board_gate_requests (1 row, hit_count == 2)
            reqs = list_requests(default_gate_db_path(root), readonly=True)
            self.assertEqual(len(reqs), 1)
            self.assertEqual(reqs[0]["hit_count"], 2)
            k.wconn.close()
            k.mconn.close()

    def test_rt05_mcp_role_commands_cover_read_doors_and_block_chair_mutations(self):
        all_role_fams = set().union(*mcp.ROLE_COMMANDS.values())
        for fam in ("permit", "evolve", "doctor", "admit", "status", "queues", "board", "guide", "help", "whoami", "plugin", "cap"):
            self.assertIn(fam, all_role_fams, f"MCP ROLE_COMMANDS missing {fam}")
        agent_paths = {" ".join(p) for p in mcp.agent_commands()}
        for banned in ("board decide", "permit sign", "evolve kernel-mutate", "janitor apply", "janitor rollback"):
            self.assertNotIn(banned, agent_paths, f"chair mutation leaked into agent_commands: {banned}")

    def test_rt06_compact_cli_index_under_7200_bytes(self):
        full = cli.manifest(include_globals=True)
        compact = cli._compact_manifest(full)
        blob = json.dumps(compact, ensure_ascii=False, default=str, separators=(",", ":"))
        self.assertLessEqual(len(blob), 7_200, f"compact index is {len(blob)} B (> 7,200 B)")

    def test_rt08_capability_help_points_to_canonical_cap_prefix(self):
        full = {c["command"]: c["help"] for c in cli.manifest(include_globals=False)}
        self.assertIn("holon cap", full["capability list"])
        self.assertIn("holon cap", full["capability show"])
        self.assertIn("holon cap", full["capability doctor"])

    def test_rt09_zero_ob_repo_reports_none_and_na_label(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = _make_multi_repo_home(root)
            g = WorkspaceGraph(
                home=home.root,
                repos={"holding": root / "holding", "alpha": root / "ventures" / "alpha"},
            )
            rep = validate_workspace(g)
            self.assertFalse(rep.scores["alpha"].initialized)
            self.assertIsNone(rep.scores["alpha"].total)
            self.assertEqual(rep.scores["alpha"].display(), "N/A (0 OB-*)")
            self.assertFalse(rep.overall_score.initialized)
            self.assertIsNone(rep.overall_score.total)
            self.assertEqual(rep.overall_score.display(), "N/A (0 OB-*)")


if __name__ == "__main__":
    unittest.main()
