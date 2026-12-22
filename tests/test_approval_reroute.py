"""Tests for the Wave-3 C.4 legacy approval reroute sweep.

`approval_triage.reroute_*` re-runs the Sprint-4 `resolve_plan_approval`
router read-only over starved approval waits and buckets each work; `--apply`
(Chair only) retargets READY approve stages. Fixtures are hand-seeded
shard-shaped DBs — the same shape `test_approval_triage` uses, plus the
outputs/departments/employees/authority tables the router's context needs.
"""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from holon.integrity import approval_triage as at

TS = "2026-01-01T00:00:00.000000Z"
CONFIG = {"autonomy": {"mode": "contract_scoped"}, "authority": {}}

TASK_COLS = ("id", "root_id", "parent_id", "depth", "stage", "dept_id",
             "assignee", "approver", "requested_by", "source", "title",
             "intent", "acceptance", "task_class", "project_ref", "workdir",
             "priority", "risk", "status", "attempt", "max_attempts",
             "created_at", "updated_at", "lane", "grade", "outcome",
             "decision_note", "decided_by", "decided_at", "blocked_reason",
             "objective_id", "recurring")


def _task(**kw):
    d = {c: None for c in TASK_COLS}
    d.update({"id": "tsk_x", "title": "", "intent": "", "task_class": "ops",
              "risk": "normal", "status": "needs_input",
              "blocked_reason": "an approval has waited 6h+ for chair",
              "dept_id": "dept_eng", "created_at": TS, "updated_at": TS,
              "priority": 0, "risk": "normal", "attempt": 1, "max_attempts": 3,
              "lane": "standard"})
    d.update(kw)
    return d


def _seed_shard(db: Path, *, works, plans, approves, depts=None, employees=None,
                authority=None):
    """works/approves: task-row kwargs; plans: (plan_stage_id, work_id, body_dict)."""
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE tasks (" + ", ".join(f"{c} TEXT" for c in TASK_COLS) + ")")
    conn.execute("CREATE TABLE task_needs (task_id TEXT, needs_id TEXT,"
                 " PRIMARY KEY (task_id, needs_id))")
    conn.execute(
        "CREATE TABLE outputs (id TEXT PRIMARY KEY, task_id TEXT, run_id TEXT,"
        " kind TEXT, body TEXT, summary TEXT, documentation TEXT, created_at TEXT)")
    conn.execute(
        "CREATE TABLE departments (id TEXT PRIMARY KEY, slug TEXT, name TEXT,"
        " head_id TEXT, status TEXT)")
    conn.execute(
        "CREATE TABLE employees (id TEXT PRIMARY KEY, name TEXT, dept_id TEXT,"
        " roles TEXT, status TEXT, slot TEXT)")
    conn.execute(
        "CREATE TABLE authority (approver TEXT, task_class TEXT, max_grade INTEGER,"
        " updated_at TEXT, reason TEXT)")
    conn.execute(
        "CREATE TABLE events (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT,"
        " entity TEXT, entity_id TEXT, from_status TEXT, to_status TEXT,"
        " actor TEXT, note TEXT, prev_hash TEXT, hash TEXT, trace_id TEXT)")
    for w in works:
        conn.execute(
            f"INSERT INTO tasks ({', '.join(TASK_COLS)})"
            f" VALUES ({', '.join('?' * len(TASK_COLS))})",
            tuple(w.get(c) for c in TASK_COLS))
    for a in approves:
        conn.execute(
            f"INSERT INTO tasks ({', '.join(TASK_COLS)})"
            f" VALUES ({', '.join('?' * len(TASK_COLS))})",
            tuple(a.get(c) for c in TASK_COLS))
        conn.execute("INSERT INTO task_needs VALUES (?,?)",
                     (a["id"], a["_needs"]))
    for pid, wid, body in plans:
        conn.execute(
            "INSERT INTO tasks (id, parent_id, depth, stage, dept_id, status,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (pid, wid, 1, "plan", "dept_eng", "done", TS, TS))
        conn.execute(
            "INSERT INTO outputs (id, task_id, run_id, kind, body, created_at)"
            " VALUES (?,?,?,?,?,?)",
            ("out_" + pid, pid, "run_x", "plan", json.dumps(body), TS))
    for d in depts or []:
        conn.execute("INSERT INTO departments VALUES (?,?,?,?,?)",
                     (d["id"], d["slug"], d.get("name", d["slug"]),
                      d.get("head_id"), d.get("status", "active")))
    for e in employees or []:
        conn.execute("INSERT INTO employees VALUES (?,?,?,?,?,?)",
                     (e["id"], e.get("name", e["id"]), e.get("dept_id"),
                      json.dumps(e.get("roles", [])), e.get("status", "active"),
                      e.get("slot")))
    for a in authority or []:
        conn.execute("INSERT INTO authority VALUES (?,?,?,?,?)",
                     (a["approver"], a["task_class"], a["max_grade"], TS,
                      a.get("reason", "test")))
    conn.commit()
    conn.close()


def _plan_body(**kw):
    b = {"kind": "plan", "author": "emp_exec", "writes": ["hello.txt"],
         "steps": ["write hello.txt"], "writes_fingerprint": "fp123",
         "reads_fingerprint": "rfp", "findings": "empty dir"}
    b.update(kw)
    return b


class RerouteFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.home = Path(root)
        self.db = self.home / "var" / "db" / "holding.db"
        self.depts = [
            {"id": "dept_eng", "slug": "eng", "head_id": "emp_hod"},
            {"id": "dept_exec", "slug": "executive", "head_id": "emp_ceo"},
        ]
        self.employees = [
            {"id": "emp_exec", "dept_id": "dept_eng", "roles": ["executor"]},
            {"id": "emp_hod", "dept_id": "dept_eng", "roles": ["head", "planner"]},
            {"id": "emp_ceo", "dept_id": "dept_exec", "roles": ["head", "planner"],
             "slot": "ceo"},
        ]
        self.authority = [
            {"approver": "emp:emp_exec", "task_class": "*", "max_grade": 3},
            {"approver": "emp:emp_hod", "task_class": "*", "max_grade": 2},
        ]

    def tearDown(self):
        self.tmp.cleanup()

    def _work_with_plan(self, wid="tsk_w1", approve_id="tsk_a1",
                        approve_status="ready", plan_over=None,
                        approve_over=None, work_over=None):
        work = _task(id=wid, **(work_over or {}))
        approve = _task(id=approve_id, parent_id=wid, depth=1, stage="approve",
                        status=approve_status, approver="chair", grade=2,
                        task_class=work["task_class"], dept_id=work["dept_id"],
                        title=f"approve: {work['title']}",
                        _needs=None, **(approve_over or {}))
        approve["_needs"] = "tsk_p1"
        plan = _plan_body(**(plan_over or {}))
        _seed_shard(self.db, works=[work], approves=[approve],
                    plans=[("tsk_p1", wid, plan)], depts=self.depts,
                    employees=self.employees, authority=self.authority)
        # _seed_shard inserts approves with _needs key stripped? no — it reads a["_needs"]
        return work, approve, plan

    def _classify(self):
        return at.reroute_all(self.home, config=CONFIG)


class RerouteClassificationTests(RerouteFixture):
    def test_routine_employee_plan_routes_policy_auto(self):
        self._work_with_plan(work_over={"task_class": "ops-script",
                                        "title": "Daily drift check"})
        res = self._classify()
        t = res["totals"]
        self.assertEqual(t["reroute_policy_auto"], 1)
        item = res["scopes"][0]["categories"]["reroute_policy_auto"][0]
        self.assertEqual(item["approve_id"], "tsk_a1")
        self.assertEqual(item["approve_status"], "ready")
        self.assertEqual(item["route"], "policy_auto")

    def test_department_governance_routes_hod(self):
        # 'improvement' is a HOD task class in autonomy.py
        self._work_with_plan(work_over={"task_class": "improvement",
                                        "title": "Refine the dept process"})
        res = self._classify()
        self.assertEqual(res["totals"]["reroute_hod"], 1)
        item = res["scopes"][0]["categories"]["reroute_hod"][0]
        self.assertEqual(item["route"], "hod")

    def test_objective_class_stays_chair(self):
        self._work_with_plan(work_over={"task_class": "objective",
                                        "title": "Objective OB-1 work"})
        res = self._classify()
        self.assertEqual(res["totals"]["stay_chair"], 1)
        self.assertEqual(res["totals"]["reroute_policy_auto"], 0)

    def test_missing_writes_fingerprint_never_policy_auto(self):
        # C-02: a plan with no hashable writes takes the HOD lane, never the
        # zero-friction lane — the guard lives inside the router itself.
        self._work_with_plan(work_over={"task_class": "ops-script"},
                             plan_over={"writes_fingerprint": None,
                                        "writes": []})
        res = self._classify()
        self.assertEqual(res["totals"]["reroute_policy_auto"], 0)
        self.assertEqual(res["totals"]["reroute_hod"], 1)
        item = res["scopes"][0]["categories"]["reroute_hod"][0]
        self.assertIn("missing_writes_fingerprint", item["policy_rule"])

    def test_apply_plan_never_takes_policy_auto(self):
        self._work_with_plan(work_over={"task_class": "ops-script"},
                             plan_over={"apply": {"kind": "config"}})
        res = self._classify()
        # the router names policy_auto but submit_plan's own rule keeps apply
        # plans out of the zero-friction lane -> stay_chair
        self.assertEqual(res["totals"]["reroute_policy_auto"], 0)
        self.assertEqual(res["totals"]["stay_chair"], 1)

    def test_external_action_stays_chair_fail_closed(self):
        self._work_with_plan(work_over={"task_class": "ops-script"},
                             plan_over={"external_action": True})
        res = self._classify()
        self.assertEqual(res["totals"]["stay_chair"], 1)

    def test_no_plan_output_is_unknown(self):
        work = _task(id="tsk_w2", title="mystery")
        approve = _task(id="tsk_a2", parent_id="tsk_w2", depth=1, stage="approve",
                        status="ready", approver="chair", grade=2,
                        task_class="ops", dept_id="dept_eng",
                        title="approve: mystery", _needs=None)
        _seed_shard(self.db, works=[work], approves=[approve], plans=[],
                    depts=self.depts, employees=self.employees,
                    authority=self.authority)
        res = self._classify()
        self.assertEqual(res["totals"]["unknown"], 1)

    def test_supervised_mode_routes_nothing(self):
        self._work_with_plan(work_over={"task_class": "ops-script"})
        res = at.reroute_all(self.home,
                             config={"autonomy": {"mode": "supervised"},
                                     "authority": {}})
        # under supervised the kernel never calls the router — the sweep
        # reports the fail-closed truth rather than a hypothetical route
        self.assertEqual(res["totals"]["reroute_policy_auto"], 0)
        self.assertEqual(res["totals"]["reroute_hod"], 0)
        self.assertEqual(res["totals"]["stay_chair"], 1)


class RerouteApplyTests(RerouteFixture):
    def _ready_policy_auto(self):
        self._work_with_plan(work_over={"task_class": "ops-script",
                                        "title": "Daily drift check"})

    def test_apply_policy_auto_decides_and_mints_execute(self):
        self._ready_policy_auto()
        res = self._classify()
        mpath = at.write_reroute_manifest(
            res, at.reroute_manifest_path(self.home))
        self.assertTrue(mpath.is_file(), "manifest written before mutation")
        res = at.apply_reroute(self.home, res, actor="chair")
        self.assertEqual(len(res["applied"]), 1)
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        try:
            a = conn.execute("SELECT * FROM tasks WHERE id='tsk_a1'").fetchone()
            self.assertEqual(a["status"], "done")
            self.assertEqual(a["outcome"], "approve")
            self.assertEqual(a["decided_by"], "policy:process_autonomy")
            ex = conn.execute(
                "SELECT * FROM tasks WHERE parent_id='tsk_w1' AND stage='execute'"
            ).fetchone()
            self.assertIsNotNone(ex, "the execute stage submit_plan would mint")
            self.assertEqual(ex["status"], "ready")
            need = conn.execute(
                "SELECT needs_id FROM task_needs WHERE task_id=?",
                (ex["id"],)).fetchone()
            self.assertEqual(need["needs_id"], "tsk_a1")
            ev = conn.execute(
                "SELECT * FROM events WHERE entity_id='tsk_a1'").fetchall()
            self.assertTrue(any(e["to_status"] == "done" for e in ev))
            self.assertTrue(all(e["hash"] for e in ev), "hash-chained events")
        finally:
            conn.close()

    def test_apply_hod_retargets_approver_with_event(self):
        self._work_with_plan(work_over={"task_class": "improvement",
                                        "title": "Refine process"})
        res = self._classify()
        at.write_reroute_manifest(res, at.reroute_manifest_path(self.home))
        res = at.apply_reroute(self.home, res, actor="chair")
        self.assertEqual(len(res["applied"]), 1)
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        try:
            a = conn.execute("SELECT * FROM tasks WHERE id='tsk_a1'").fetchone()
            self.assertEqual(a["approver"], "emp:emp_hod")
            self.assertEqual(a["assignee"], "emp_hod")
            self.assertEqual(a["status"], "ready", "a retarget is not a decision")
            ev = conn.execute(
                "SELECT * FROM events WHERE entity_id='tsk_a1'").fetchone()
            self.assertIn("reroute-legacy", ev["note"])
        finally:
            conn.close()

    def test_claimed_approval_is_never_touched(self):
        self._work_with_plan(work_over={"task_class": "improvement"},
                             approve_status="claimed")
        res = self._classify()
        self.assertEqual(res["totals"]["reroute_hod"], 1)
        item = res["scopes"][0]["categories"]["reroute_hod"][0]
        self.assertEqual(item["approve_status"], "claimed")
        at.write_reroute_manifest(res, at.reroute_manifest_path(self.home))
        res = at.apply_reroute(self.home, res, actor="chair")
        self.assertEqual(res["applied"], [])
        conn = sqlite3.connect(self.db)
        try:
            self.assertEqual(conn.execute(
                "SELECT approver FROM tasks WHERE id='tsk_a1'").fetchone()[0],
                "chair")
        finally:
            conn.close()

    def test_stay_chair_and_unknown_are_never_mutated(self):
        self._work_with_plan(wid="tsk_w1", approve_id="tsk_a1",
                             work_over={"task_class": "objective"})
        res = self._classify()
        at.write_reroute_manifest(res, at.reroute_manifest_path(self.home))
        res = at.apply_reroute(self.home, res, actor="chair")
        self.assertEqual(res["applied"], [])

    def test_dry_run_writes_nothing(self):
        self._ready_policy_auto()
        before = self.db.read_bytes()
        res = self._classify()
        self.assertEqual(res["totals"]["reroute_policy_auto"], 1)
        self.assertEqual(self.db.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
