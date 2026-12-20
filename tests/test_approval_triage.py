"""Tests for holon.integrity.approval_triage — read-only approval.starvation triage."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from holon.integrity import approval_triage as at


def _seed_db(path: Path, rows: list[dict]) -> None:
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE tasks (id TEXT PRIMARY KEY, title TEXT, intent TEXT,"
        " task_class TEXT, risk TEXT, status TEXT, blocked_reason TEXT,"
        " dept_id TEXT, project_ref TEXT, source TEXT, created_at TEXT,"
        " updated_at TEXT)"
    )
    for r in rows:
        conn.execute(
            "INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (r.get("id", "tsk_x"), r.get("title", ""), r.get("intent", ""),
             r.get("task_class", ""), r.get("risk", "low"),
             r.get("status", "needs_input"), r.get("blocked_reason", ""),
             r.get("dept_id"), r.get("project_ref"), r.get("source", ""),
             r.get("created_at", "2026-01-01"), r.get("updated_at", "2026-01-01")),
        )
    conn.commit()
    conn.close()


def _starved(task_id, title, task_class="incident", risk="low",
             blocked="awaiting approval from chair", **kw):
    return {"id": task_id, "title": title, "task_class": task_class,
            "risk": risk, "blocked_reason": blocked, **kw}


class TriageClassificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.home = Path(root)
        self.db = self.home / "holding.db"

    def tearDown(self):
        self.tmp.cleanup()

    def _triage(self, rows, lint_rules=None):
        _seed_db(self.db, rows)
        return at.triage_scope(self.db, "holding", lint_error_rules=lint_rules)

    def test_rubric_incident_stale_when_rule_not_failing(self):
        res = self._triage(
            [_starved("tsk_a", "Incident: the rubric fails bind.config")],
            lint_rules={"other.rule"},
        )
        items = res["categories"]["archive_stale_candidate"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "tsk_a")
        self.assertIn("bind.config", items[0]["check_result"])

    def test_rubric_incident_chair_when_rule_still_fails(self):
        res = self._triage(
            [_starved("tsk_b", "Incident: the rubric fails schema.entrypoint")],
            lint_rules={"schema.entrypoint"},
        )
        self.assertEqual(len(res["categories"]["chair_decision"]), 1)
        self.assertEqual(res["categories"]["chair_decision"][0]["id"], "tsk_b")

    def test_rubric_incident_unknown_when_no_lint_probe(self):
        res = self._triage(
            [_starved("tsk_c", "Incident: the rubric fails bind.config")],
            lint_rules=None,
        )
        self.assertEqual(len(res["categories"]["unknown_needs_review"]), 1)

    def test_breach_incident_terminal_work_is_stale(self):
        rows = [
            _starved("tsk_d", "Incident: script work tsk_done breached its approval"),
            _starved("tsk_done", "x", task_class="improvement", status="done",
                     blocked=""),
        ]
        res = self._triage(rows)
        stale = res["categories"]["archive_stale_candidate"]
        self.assertEqual([i["id"] for i in stale], ["tsk_d"])
        self.assertEqual(stale[0]["referenced_work_status"], "done")

    def test_breach_incident_open_work_is_chair(self):
        rows = [
            _starved("tsk_e", "Incident: script work tsk_live breached its approval"),
            _starved("tsk_live", "x", task_class="improvement", status="needs_input",
                     blocked="awaiting approval"),
        ]
        res = self._triage(rows)
        self.assertEqual(len(res["categories"]["chair_decision"]), 1)

    def test_chair_markers_win(self):
        res = self._triage([
            _starved("tsk_f", "Promote objective OB-001 to active",
                     task_class="improvement"),
            _starved("tsk_g", "Re-route the live approve seat authority",
                     task_class="improvement"),
            _starved("tsk_h", "irreversible migration of holding.db",
                     task_class="improvement", risk="irreversible"),
        ])
        self.assertEqual(len(res["categories"]["chair_decision"]), 3)

    def test_routine_skill_refinement_is_policy_eligible(self):
        res = self._triage([
            _starved("tsk_i", "Refine skill: operation-daily-shape-check",
                     task_class="skill-refinement"),
            _starved("tsk_j", "Operation: script-lane snapshot (no body)",
                     task_class="improvement"),
        ])
        ids = {i["id"] for i in res["categories"]["policy_eligible"]}
        self.assertEqual(ids, {"tsk_i", "tsk_j"})

    def test_unmatched_incident_is_unknown(self):
        res = self._triage([
            _starved("tsk_k", "Incident: the loop failed with traceback"),
        ])
        self.assertEqual(len(res["categories"]["unknown_needs_review"]), 1)

    def test_only_approval_blocked_needs_input_rows_counted(self):
        rows = [
            _starved("tsk_l", "needs approval"),
            _starved("tsk_m", "blocked on input not approval",
                     blocked="needs_input: missing file"),
            _starved("tsk_n", "already done", status="done"),
            _starved("tsk_o", "open work", status="open"),
            _starved("tsk_p2", "another approval wait"),
        ]
        res = self._triage(rows)
        self.assertEqual(res["total"], 2)

    def test_manifest_write(self):
        _seed_db(self.db, [_starved("tsk_p", "Refine skill: operation-x",
                                    task_class="skill-refinement")])
        result = at.triage_scope(self.db, "holding")
        path = at.write_manifest(self.home, {"scopes": [result], "total_starved": 1,
                                             "totals": {}, "evaluated_at": "t"})
        self.assertTrue(path.is_file())
        self.assertIn("reports/triage", str(path))
        data = json.loads(path.read_text())
        self.assertEqual(data["total_starved"], 1)


if __name__ == "__main__":
    unittest.main()
