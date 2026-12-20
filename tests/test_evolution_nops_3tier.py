"""Sprint 5 Task 5.2: 3-tier N-ops evolution intake, cost-capped, $0 deterministic.

Proves: emp/hod/ceo due triggers compile tier briefs with real context,
cooldowns are respected, HOD missing-process proposals materialize as
`state="proposed"` PR-* records, deterministic intake runs with
`auto_dispatch_agentic_evo=false` spawning zero harness work, and the daily
agentic caps block excess dispatches with an explicit reason.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from holon.planes.evolution import intake as evo_intake
from holon.planes.evolution.scheduler import (
    default_evolution_db_path,
    record_op,
    record_review_completed,
    register_scope,
)


def _write_toml(home: Path, text: str) -> None:
    (home / "holon.toml").write_text(text, encoding="utf-8")


BASE_TOML = """
[evolution]
emp_ops_n = 3
hod_ops_n = 4
ceo_ops_n = 5
emp_cooldown_m = 15
hod_cooldown_h = 6
ceo_cooldown_h = 24
staleness_days = 7
auto_dispatch_agentic_evo = false
max_agentic_evo_per_day_dept = 2
max_agentic_evo_per_day_ceo = 1
"""


class FakeWork:
    def __init__(self):
        self.calls = []

    def add_work(self, title, intent, **kw):
        self.calls.append({"title": title, "intent": intent, **kw})
        return {"id": f"w_{len(self.calls)}"}


class FakeOrg:
    def dept(self, slug):
        raise LookupError(slug)


class FakeKernel:
    """Minimal kernel stand-in: wconn (sqlite3.Row), work, org, home, readonly."""

    def __init__(self, home: Path):
        self.home = type("H", (), {"root": home})()
        self.readonly = False
        self.work = FakeWork()
        self.org = FakeOrg()
        self.wconn = sqlite3.connect(":memory:")
        self.wconn.row_factory = sqlite3.Row
        self.wconn.executescript(
            """
            CREATE TABLE tasks (id TEXT PRIMARY KEY, stage TEXT, dept_id TEXT,
                assignee TEXT, approver TEXT, requested_by TEXT, source TEXT,
                title TEXT, intent TEXT, acceptance TEXT, task_class TEXT,
                project_ref TEXT, workdir TEXT, priority INTEGER, risk TEXT,
                status TEXT, max_attempts INTEGER, due TEXT, created_at TEXT,
                updated_at TEXT, parent_id TEXT, root_id TEXT, depth INTEGER);
            CREATE TABLE runs (id TEXT PRIMARY KEY, task_id TEXT, kind TEXT,
                employee_id TEXT, driver TEXT, attempt INTEGER, status TEXT,
                started_at TEXT, ended_at TEXT, exit_code INTEGER,
                tokens_in INTEGER, tokens_out INTEGER, cost REAL,
                tool_calls INTEGER, duration_s REAL, failure_class TEXT);
            CREATE TABLE events (id INTEGER PRIMARY KEY, ts TEXT, entity TEXT,
                entity_id TEXT, kind TEXT, note TEXT, actor TEXT);
            """
        )


class EvolutionNops3TierTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="holon-s5-evo-")
        root = self._tmp.name
        self.home = Path(root)
        # multi_repo layout so TopologyPaths resolves venture/service dirs.
        (self.home / "holding").mkdir()
        (self.home / "ventures" / "demo").mkdir(parents=True)
        (self.home / "ventures" / "demo" / "processes").mkdir()
        _write_toml(self.home, BASE_TOML)
        self.evo_db = default_evolution_db_path(self.home)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _due_emp(self, n: int = 3) -> None:
        register_scope(self.evo_db, "emp", "eng:PR-001")
        for _ in range(n):
            record_op(self.evo_db, "emp", "eng:PR-001", succeeded=True)

    def _due_hod(self, n: int = 4) -> None:
        register_scope(self.evo_db, "hod", "demo")
        for _ in range(n):
            record_op(self.evo_db, "hod", "demo", succeeded=True)

    def _due_ceo(self, n: int = 5) -> None:
        register_scope(self.evo_db, "ceo", "holding")
        for _ in range(n):
            record_op(self.evo_db, "ceo", "holding", succeeded=True)

    def test_emp_hits_n_compiles_self_review_brief_and_cooldown(self) -> None:
        self._due_emp(3)
        kernel = FakeKernel(self.home)
        # Seed one failed run so the brief carries real failure evidence.
        kernel.wconn.execute(
            "INSERT INTO tasks (id,title,intent,status,created_at,updated_at,"
            "project_ref) VALUES ('t1','run PR-001','x','done','2026-12-01',"
            "'2026-12-01','PR-001')"
        )
        kernel.wconn.execute(
            "INSERT INTO runs (id,task_id,kind,status,started_at,failure_class,"
            "tokens_in,tokens_out,cost) VALUES ('r1','t1','execute','failed',"
            "'2026-12-01','timeout',1000,200,0.01)"
        )
        out = evo_intake.run_intake(self.home, kernel=kernel)
        self.assertEqual(out["due_count"], 1)
        self.assertEqual(out["llm_calls"], 0)
        b = out["briefs"][0]
        self.assertEqual(b["altitude"], "emp")
        self.assertTrue(b["brief_written"])
        text = Path(b["brief_path"]).read_text()
        self.assertIn("emp:eng:PR-001", text)
        self.assertIn("timeout", text)  # failure_classes surfaced
        # Dispatch stayed deterministic: auto_dispatch=false -> no work spawned.
        self.assertEqual(out["dispatch"][0]["action"], "brief_only_disabled")
        self.assertEqual(kernel.work.calls, [])

        # Cooldown: the review was marked completed, so an immediate re-intake
        # emits nothing new for this scope.
        out2 = evo_intake.run_intake(self.home, kernel=kernel)
        self.assertEqual(out2["due_count"], 0)

    def test_hod_brief_embeds_qa_and_missing_process_proposals(self) -> None:
        self._due_hod(4)
        proposal = {
            "objective_id": "demo:OB-009",
            "repo": "demo",
            "title": "Weekly credibility digest",
            "state": "approved",
            "mental_model": "measurement",
            "suggested_lane": "script",
            "blocking_downstream_count": 2,
            "rationale": "leaf objective with zero enacting processes",
        }
        with mock.patch.object(
            evo_intake, "_hod_context",
            return_value={
                "dept": "demo",
                "dept_qa_summary": {"errors": 1, "warnings": 3},
                "gaps": ["PR-001: missing entrypoint"],
                "missing_process_proposals": [proposal],
                "emp_evolutions": ["eng:PR-001: ops_since_review=3"],
                "immune_clusters": ["inc_1 [x] hit"],
            },
        ):
            out = evo_intake.run_intake(self.home)
        self.assertEqual(out["due_count"], 1)
        b = out["briefs"][0]
        self.assertEqual(b["altitude"], "hod")
        text = Path(b["brief_path"]).read_text()
        self.assertIn("Missing-Process Proposals", text)
        self.assertIn("Weekly credibility digest", text)
        # The proposal materialized as a state=proposed PR-* record.
        props = out["process_proposals"]
        self.assertEqual(len(props), 1)
        self.assertEqual(props[0]["action"], "created")
        self.assertEqual(props[0]["process_id"], "PR-001")
        written = Path(props[0]["file"])
        self.assertTrue(written.is_file())
        body = written.read_text()
        self.assertIn('state: "proposed"', body)
        self.assertIn('objective_ids: ["OB-009"]', body)
        self.assertIn('mode: "deterministic"', body)

        # Idempotent: a second intake does not duplicate the PR record.
        with mock.patch.object(
            evo_intake, "_hod_context",
            return_value={"dept": "demo", "missing_process_proposals": [proposal]},
        ):
            # Force due again by rewinding the ledger review timestamp.
            import sqlite3 as _sq
            conn = _sq.connect(str(self.evo_db))
            conn.execute("UPDATE evolution_ledger SET last_review_at=NULL, "
                         "ops_since_review=4 WHERE scope_key='hod:demo'")
            conn.commit(); conn.close()
            out2 = evo_intake.run_intake(self.home)
        self.assertEqual(out2["process_proposals"][0]["action"], "already_proposed")

    def test_ceo_brief_embeds_holding_delta_and_board_inputs(self) -> None:
        self._due_ceo(5)
        kernel = FakeKernel(self.home)
        kernel.wconn.execute(
            "INSERT INTO tasks (id,title,intent,status,created_at,updated_at) "
            "VALUES ('t9','obj','x','needs_input','2026-12-19','2026-12-19')"
        )
        out = evo_intake.run_intake(self.home, kernel=kernel)
        self.assertEqual(out["due_count"], 1)
        b = out["briefs"][0]
        self.assertEqual(b["altitude"], "ceo")
        text = Path(b["brief_path"]).read_text()
        self.assertIn("Autonomy Leverage Ratio", text)
        self.assertIn("constitutional_gate", text)
        self.assertEqual(out["dispatch"][0]["action"], "brief_only_disabled")

    def test_dry_run_writes_nothing_and_records_no_review(self) -> None:
        self._due_emp(3)
        out = evo_intake.run_intake(self.home, dry_run=True)
        self.assertEqual(out["due_count"], 1)
        self.assertFalse(out["briefs"][0]["brief_written"])
        self.assertFalse(Path(out["briefs"][0]["brief_path"]).exists())
        # Review NOT completed -> still due on the next pass.
        out2 = evo_intake.run_intake(self.home, dry_run=True)
        self.assertEqual(out2["due_count"], 1)

    def test_agentic_cap_blocks_excess_with_explicit_reason(self) -> None:
        # Arm auto-dispatch with dept cap = 1; two due emp scopes -> second blocked.
        (self.home / "holon.toml").write_text(
            BASE_TOML.replace("auto_dispatch_agentic_evo = false",
                              "auto_dispatch_agentic_evo = true")
            .replace("max_agentic_evo_per_day_dept = 2",
                     "max_agentic_evo_per_day_dept = 1"),
            encoding="utf-8",
        )
        register_scope(self.evo_db, "emp", "eng:PR-001")
        register_scope(self.evo_db, "emp", "eng:PR-002")
        for _ in range(3):
            record_op(self.evo_db, "emp", "eng:PR-001", succeeded=True)
            record_op(self.evo_db, "emp", "eng:PR-002", succeeded=True)
        kernel = FakeKernel(self.home)
        out = evo_intake.run_intake(self.home, kernel=kernel)
        self.assertEqual(out["due_count"], 2)
        actions = {d["action"] for d in out["dispatch"]}
        self.assertIn("dispatched", actions)
        self.assertIn("cap_blocked", actions)
        blocked = [d for d in out["dispatch"] if d["action"] == "cap_blocked"][0]
        self.assertIn("daily agentic evolution cap", blocked["reason"])
        # Exactly ONE agentic task was created.
        self.assertEqual(len(kernel.work.calls), 1)

    def test_every_ops_alias_overrides_ops_n(self) -> None:
        (self.home / "holon.toml").write_text(
            BASE_TOML + "\n[evolution.extra]\n", encoding="utf-8"
        )
        # Rewrite with every_ops cadence instead.
        _write_toml(self.home, """
[evolution]
emp_every_ops = 2
hod_ops_n = 25
ceo_ops_n = 100
emp_cooldown_m = 15
hod_cooldown_h = 6
ceo_cooldown_h = 24
staleness_days = 7
auto_dispatch_agentic_evo = false
max_agentic_evo_per_day_dept = 2
max_agentic_evo_per_day_ceo = 1
""")
        register_scope(self.evo_db, "emp", "eng:PR-001")
        record_op(self.evo_db, "emp", "eng:PR-001", succeeded=True)
        record_op(self.evo_db, "emp", "eng:PR-001", succeeded=True)
        out = evo_intake.run_intake(self.home)
        self.assertEqual(out["evolution_config"]["emp_ops_n"], 2)
        self.assertEqual(out["due_count"], 1)


if __name__ == "__main__":
    unittest.main()
