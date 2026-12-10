"""Dept-scoped console panes: board, sessions and schedules answer one department.

The console was estate-wide: the Chair saw every department at once and a head of
department had no glass of their own. These three panes close that — `?dept=<slug>`
scopes the stage board, the recent-runs stream and the schedule list to one
department, which is the view a department head works from.

Guards pinned here:
- a slug that is not the charset the boards use is refused before it becomes argv
  (the same option-injection guard `trace` applies to ids);
- a malformed answer says it is malformed rather than rendering an empty pane that
  reads as health;
- the board keeps exact counts while trimming rows, so a backlog of hundreds can be
  read without flooding the pane.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters" / "web"))

import holon_web  # noqa: E402


STAGES = [
    {"id": "tsk_a", "title": "first work", "stage": "research", "status": "ready",
     "priority": 1, "risk": "normal", "assignee": "emp_1", "created_at": "2026-01-01T00:00:00Z"},
    {"id": "tsk_b", "title": "second work", "stage": "research", "status": "open",
     "priority": 2, "risk": "low", "assignee": "emp_2", "created_at": "2026-01-02T00:00:00Z"},
    {"id": "tsk_c", "title": "third work", "stage": None, "status": "open",
     "priority": 3, "risk": "normal", "assignee": "", "created_at": "2026-01-03T00:00:00Z"},
]

EMPLOYEES = [
    {"id": "emp_1", "dept": "eng", "name": "maker"},
    {"id": "emp_2", "dept": "ops", "name": "other maker"},
]

RUNS = {"runs": [
    {"id": "run_a", "employee_id": "emp_1", "kind": "research", "driver": "jcode",
     "status": "succeeded", "tokens_in": 1200, "tokens_out": 40, "duration_s": 12.5,
     "trace_id": "hidden", "telemetry": {"context_chars": 999}},
    {"id": "run_b", "employee_id": "emp_2", "kind": "verify", "driver": "jcode",
     "status": "failed", "tokens_in": 900, "tokens_out": 10, "duration_s": 3.0},
]}

SCHEDULES = [
    {"id": "sch_a", "name": "daily sweep", "cron": "0 6 * * *", "enabled": True,
     "employee_id": "emp_1", "stage": "execute", "last_run_at": "2026-01-01T06:00:00Z",
     "missed": 0, "failure_streak": 0, "next_run_at": "2026-01-02T06:00:00Z"},
    {"id": "sch_b", "name": "hourly check", "cron": "0 * * * *", "enabled": False,
     "employee_id": "emp_2", "stage": "verify", "last_run_at": "2026-01-01T07:00:00Z",
     "missed": 2, "failure_streak": 1, "next_run_at": None},
    {"id": "sch_c", "name": "ownerless wake", "cron": "*/15 * * * *", "enabled": True,
     "employee_id": None, "stage": "shape"},
]


def _routed(argv):
    """A fake `_run` answering by the command pair, the way the real CLI would."""
    head = " ".join(str(a) for a in argv[:2])
    if head == "task list":
        return (0, json.dumps(STAGES))
    if head == "emp list":
        return (0, json.dumps(EMPLOYEES))
    if head == "observe runs":
        return (0, json.dumps(RUNS))
    if head == "schedule list":
        return (0, json.dumps(SCHEDULES))
    return (1, "")


class DeptBoardPane(unittest.TestCase):
    def test_board_groups_by_stage_with_exact_counts(self):
        with mock.patch.object(holon_web, "_run", side_effect=_routed):
            out = holon_web._default_reads()["board"]("dept=eng")
        self.assertEqual("eng", out["dept"])
        by_stage = {g["stage"]: g for g in out["groups"]}
        self.assertEqual(2, by_stage["research"]["count"])
        self.assertEqual(1, by_stage["(work)"]["count"],
                         "a stage-less row is work, not dropped")
        self.assertEqual("tsk_a", by_stage["research"]["rows"][0]["id"])

    def test_board_refuses_a_slug_that_could_become_an_option(self):
        with mock.patch.object(holon_web, "_run", side_effect=_routed):
            out = holon_web._default_reads()["board"]("dept=a%20b")
        self.assertIn("error", out)

    def test_board_without_a_slug_says_so(self):
        with mock.patch.object(holon_web, "_run", side_effect=_routed):
            out = holon_web._default_reads()["board"]("")
        self.assertIn("error", out)


class DeptSessionsPane(unittest.TestCase):
    def test_sessions_keeps_only_this_departments_runs_and_trims(self):
        with mock.patch.object(holon_web, "_run", side_effect=_routed):
            out = holon_web._default_reads()["sessions"]("dept=eng")
        self.assertEqual(1, out["count"])
        run = out["runs"][0]
        self.assertEqual("run_a", run["id"])
        self.assertNotIn("trace_id", run, "the pane trims to the fields a head reads")
        self.assertNotIn("telemetry", run)

    def test_sessions_unknown_department_answers_an_empty_list_not_an_error(self):
        with mock.patch.object(holon_web, "_run", side_effect=_routed):
            out = holon_web._default_reads()["sessions"]("dept=nowhere")
        self.assertEqual([], out["runs"])


class DeptSchedulesPane(unittest.TestCase):
    def test_schedules_keeps_only_this_departments_rows(self):
        # Schedules name an employee, not a department: the join is emp->dept.
        with mock.patch.object(holon_web, "_run", side_effect=_routed):
            out = holon_web._default_reads()["schedules"]("dept=eng")
        self.assertEqual(1, out["count"])
        self.assertEqual("sch_a", out["schedules"][0]["id"],
                         "ownerless and other-department rows are excluded")

    def test_schedules_malformed_answer_is_said_not_hidden(self):
        with mock.patch.object(holon_web, "_run", return_value=(0, "not json")):
            out = holon_web._default_reads()["schedules"]("dept=eng")
        self.assertIn("error", out)


if __name__ == "__main__":
    unittest.main()
