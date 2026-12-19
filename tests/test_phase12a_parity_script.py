"""Temp-fixture test for `tools/phase12a_complete_v2_parity.py`."""

from __future__ import annotations

import importlib.util
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from holon.core.db import connect, migrate
from holon.execution.pool import KernelPool
from holon.planes.platform import topology_scaffold

ROOT = Path(__file__).resolve().parents[1]


def _load_mod():
    spec = importlib.util.spec_from_file_location("phase12a_parity", ROOT / "tools" / "phase12a_complete_v2_parity.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class TestPhase12AParityScript(unittest.TestCase):
    def test_dry_run_and_apply_on_temp_fixture(self) -> None:
        mod = _load_mod()
        with tempfile.TemporaryDirectory() as td:
            v1 = Path(td) / "v1"
            v2 = Path(td) / "v2"
            kernel = Path(td) / "kernel"
            (kernel / "docs" / "design").mkdir(parents=True)
            (kernel / "docs" / "design" / "dup.md").write_text("repo version\n", encoding="utf-8")

            # Seed minimal v1 work.db with real kernel schema.
            wdb = v1 / "execution" / "runtime" / "work.db"
            wdb.parent.mkdir(parents=True)
            c = connect(wdb, readonly=False)
            migrate(c, "work")
            c.execute("PRAGMA foreign_keys = OFF")
            for did, slug in (
                ("d_exec", "executive"),
                ("d_recon", "opportunity-recon"),
                ("d_car", "career-pipeline"),
                ("d_ops", "ops"),
            ):
                c.execute(
                    "INSERT INTO departments (id, slug, name, mission, status, created_at) VALUES (?,?,?,?,?,?)",
                    (did, slug, slug, slug, "active", "2026-01-01T00:00:00Z"),
                )
            for tid, did, title in (
                ("t_exec", "d_exec", "exec task"),
                ("t_recon", "d_recon", "recon task"),
                ("t_car", "d_car", "career task"),
                ("t_ops", "d_ops", "ops noise"),
            ):
                c.execute(
                    "INSERT INTO tasks (id, root_id, source, title, intent, status, dept_id, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (tid, tid, "chair", title, title, "open", did, "2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z"),
                )
            # Duplicate authority key (emp:<id> vs bare <id>) -> keep strictest (min) grade!
            c.execute(
                "INSERT INTO authority (approver, task_class, max_grade, updated_at, reason) VALUES (?,?,?,?,?)",
                ("emp:emp_ava", "skill-refinement", 2, "2026-01-01", "a"),
            )
            c.execute(
                "INSERT INTO authority (approver, task_class, max_grade, updated_at, reason) VALUES (?,?,?,?,?)",
                ("emp_ava", "skill-refinement", 3, "2026-01-01", "b"),
            )
            # Retired ops employee.
            c.execute(
                "INSERT INTO employees (id, name, title, dept_id, job_description, driver, status, hired_at, hired_reason) VALUES (?,?,?,?,?,?,?,?,?)",
                ("e_ops", "OpsBot", "Ops", "d_ops", "retire me", "jcode", "active", "2026-01-01", "seed"),
            )
            c.execute(
                "INSERT INTO employees (id, name, title, dept_id, job_description, driver, status, hired_at, hired_reason) VALUES (?,?,?,?,?,?,?,?,?)",
                ("emp_ava", "Ava", "CEO", "d_exec", "lead", "jcode", "active", "2026-01-01", "seed"),
            )
            c.commit()
            c.close()

            # Seed v1 memory.db.
            mdb = v1 / "capabilities" / "memory" / "memory.db"
            mdb.parent.mkdir(parents=True)
            mc = connect(mdb, readonly=False)
            migrate(mc, "memory")
            mc.execute(
                "INSERT INTO items (id, scope, kind, content, provenance, fingerprint, valid_from) "
                "VALUES ('m1', 'org', 'fact', 'durable fact', 'test', 'fp1', '2026-01-01T00:00:00Z')"
            )
            mc.commit()
            mc.close()

            # Seed capability & secret (secret must be skipped!).
            (v1 / "capabilities" / "identity").mkdir(parents=True)
            (v1 / "capabilities" / "identity" / "profile.md").write_text("clean profile\n", encoding="utf-8")
            (v1 / "capabilities" / "identity" / ".env").write_text("NO_COPY=1\n", encoding="utf-8")
            (v1 / "capabilities" / "identity" / "old.bak").write_text("skip\n", encoding="utf-8")
            (v1 / "holon.toml").write_text('[web]\nlockscreen_mode = "tunnel"\n[budget]\nunlimited = true\n', encoding="utf-8")
            (v1 / "docs" / "design").mkdir(parents=True)
            (v1 / "docs" / "design" / "dup.md").write_text("v1 version\n", encoding="utf-8")
            (v1 / "docs" / "design" / "only_v1.md").write_text("unique\n", encoding="utf-8")

            # Seed minimal v2 scaffold.
            topology_scaffold.init_workspace(v2, init_git=False)
            topology_scaffold.scaffold_venture(v2, "career-pipeline", init_git=False)
            topology_scaffold.scaffold_service(v2, "opportunity-recon", init_git=False)
            (v2 / "plugins" / "lifeos").mkdir(parents=True)

            # Dry-run writes nothing to memory.db.
            dr = mod.run_parity(v1, v2, kernel, apply=False)
            self.assertEqual(dr["mode"], "dry_run")
            self.assertEqual(dr["shards"]["holding"]["tasks"], 1)
            self.assertEqual(dr["shards"]["service:opportunity-recon"]["tasks"], 1)
            self.assertEqual(dr["shards"]["venture:career-pipeline"]["tasks"], 1)
            self.assertFalse((v2 / "capabilities" / "memory" / "memory.db").exists())

            # Apply executes idempotently.
            ap = mod.run_parity(v1, v2, kernel, apply=True)
            self.assertTrue(ap["memory_db"]["ok"])
            self.assertEqual(ap["memory_db"]["dst_rows"], 1)
            self.assertTrue((v2 / "capabilities" / "identity" / "profile.md").is_file())
            self.assertFalse((v2 / "capabilities" / "identity" / ".env").exists())
            self.assertFalse((v2 / "capabilities" / "identity" / "old.bak").exists())
            self.assertEqual(ap["holon_toml"]["lockscreen_mode"], "always")
            self.assertEqual(ap["retired_roles"]["count"], 1)
            self.assertEqual(ap["org_state"]["docs"]["unique_copied"], 1)
            self.assertEqual(len(ap["org_state"]["docs"]["collisions"]), 1)

            # Verify strictest authority grade kept (2, not 3) and single canonical key.
            hc = sqlite3.connect(f"file:{v2 / 'var/db/holding.db'}?mode=ro", uri=True)
            auth = hc.execute("SELECT approver, task_class, max_grade FROM authority").fetchall()
            hc.close()
            self.assertEqual(auth, [("emp:emp_ava", "skill-refinement", 2)])

            # Verify KernelPool opens holding, service, and venture shards cleanly.
            pool = KernelPool.for_home(v2, readonly=True)
            self.assertEqual(pool.errors, {})
            self.assertIn("holding", pool.shards)
            self.assertIn("service:opportunity-recon", pool.shards)
            self.assertIn("venture:career-pipeline", pool.shards)
            pool.close()


if __name__ == "__main__":
    unittest.main()
