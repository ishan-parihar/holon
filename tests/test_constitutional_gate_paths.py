"""Sprint 4 Task 4.3/4.6 — the six protected constitutional paths.

`PROTECTED_GATE_PATHS` grew from 3 to 6: the three governance files plus
`holon/execution/isolation.py`, `holon/integrity/imports.py` and
`holon/execution/policy.py` — the trust boundary, the DAG law, and the
 guardrail wall itself. Touching any of them requires BOTH
`allow_self_amend=True` AND a non-empty `adr_ref`, and the pair is written
into the mutation manifest as a Chair notice — never silent. Every other
kernel file flows through the same six gates without that extra bar.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

from holon.planes.evolution import constitutional_gate as cg


PROTECTED = "holon/execution/policy.py"
UNPROTECTED = "holon/execution/work.py"


class ProtectedGatePaths(unittest.TestCase):
    def test_exactly_six_and_the_expected_set(self):
        self.assertEqual(cg.PROTECTED_GATE_PATHS, (
            "holon/planes/evolution/constitutional_gate.py",
            "holon/planes/governance/authority.py",
            "holon/planes/governance/contracts.py",
            "holon/execution/isolation.py",
            "holon/integrity/imports.py",
            "holon/execution/policy.py",
        ))


class ConstitutionalGate(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self.repo = self.tmp / "kernel"
        self.repo.mkdir()
        self._git(self.repo, "init", "-q")
        self._git(self.repo, "config", "user.email", "t@t")
        self._git(self.repo, "config", "user.name", "t")
        # A minimal kernel tree: the protected file plus one ordinary file.
        # `holon/integrity/imports.py` is deliberately absent so gate 4 reports
        # skipped_no_module rather than exercising the real DAG inside a fixture.
        for rel in (PROTECTED, UNPROTECTED):
            p = self.repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("X = 1\n")
        self._git(self.repo, "add", "-A")
        self._git(self.repo, "commit", "-qm", "base")
        self.db = self.tmp / "gate.db"
        cg._connect(self.db).close()

    def tearDown(self):
        self._td.cleanup()

    @staticmethod
    def _git(cwd: Path, *args):
        return subprocess.run(["git", "-C", str(cwd), *args],
                              check=True, capture_output=True, text=True)

    def _mutation(self, mutation_id: str, changed: str) -> dict:
        row = cg.prepare_worktree(self.db, self.repo, mutation_id,
                                  worktree_root=self.tmp / "wts")
        wt = Path(row["worktree_path"])
        p = wt / changed
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("X = 2  # evolved\n")
        self._git(wt, "add", "-A")
        self._git(wt, "commit", "-qm", "mutate")
        return row

    def _run(self, mutation_id: str, **kw):
        row = cg.run_constitutional_checks(self.db, mutation_id, **kw)
        row["gates"] = json.loads(row["gates_json"] or "{}")
        return row

    def _row(self, mutation_id: str) -> dict:
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        r = conn.execute("SELECT * FROM kernel_mutations WHERE id=?",
                         (mutation_id,)).fetchone()
        conn.close()
        return dict(r)

    def test_protected_without_amend_is_rejected_with_chair_notice(self):
        self._mutation("m1", PROTECTED)
        out = self._run("m1")
        self.assertEqual(out["status"], "rejected")
        g1 = out["gates"]["protected_gate_tamper"]
        self.assertEqual(g1["status"], "failed")
        self.assertEqual(g1["files"], [PROTECTED])
        notice = g1["chair_notice"]
        self.assertIsNotNone(notice)
        self.assertEqual(notice["kind"], "protected_gate_amendment")
        self.assertEqual(notice["mutation_id"], "m1")
        self.assertIn(PROTECTED, notice["files"])

    def test_protected_with_amend_but_no_adr_is_still_rejected(self):
        self._mutation("m2", PROTECTED)
        out = self._run("m2", allow_self_amend=True)
        self.assertEqual(out["status"], "rejected")
        self.assertEqual(out["gates"]["protected_gate_tamper"]["status"], "failed")

    def test_protected_with_amend_and_adr_passes_and_records_notice(self):
        self._mutation("m3", PROTECTED)
        out = self._run("m3", allow_self_amend=True, adr_ref="AD-2026-001")
        g1 = out["gates"]["protected_gate_tamper"]
        self.assertEqual(g1["status"], "passed")
        self.assertEqual(g1["adr_ref"], "AD-2026-001")
        notice = g1["chair_notice"]
        self.assertEqual(notice["adr_ref"], "AD-2026-001")
        self.assertTrue(notice["allow_self_amend"])
        # the pair is in the persisted manifest too — never silent
        gates_json = json.loads(self._row("m3")["gates_json"])
        self.assertEqual(
            gates_json["protected_gate_tamper"]["chair_notice"]["adr_ref"],
            "AD-2026-001")

    def test_unprotected_kernel_file_flows_clean(self):
        self._mutation("m4", UNPROTECTED)
        out = self._run("m4")
        g1 = out["gates"]["protected_gate_tamper"]
        self.assertEqual(g1["status"], "passed")
        self.assertEqual(g1["files"], [])
        self.assertIsNone(g1["chair_notice"],
                          "no protected path touched => no Chair notice")

    def test_each_of_the_six_paths_is_protected(self):
        for i, path in enumerate(cg.PROTECTED_GATE_PATHS):
            mid = f"m{i}"
            self._mutation(mid, path)
            out = self._run(mid)
            self.assertEqual(out["status"], "rejected", path)
            self.assertEqual(
                out["gates"]["protected_gate_tamper"]["files"], [path])


if __name__ == "__main__":
    unittest.main()
