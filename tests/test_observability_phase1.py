"""Observability Phase 1: truthful heartbeat, notify blackout sensors, pre-GC failure
digests, per-run telemetry, trace_id, and the runtime saturation snapshot.

Each class pins one blind spot the phase closed:

- a tick that stamps `started` then dies must NOT read as alive — `completed_ok_at`
  is the liveness truth and `heartbeat.tick` names the half-dead shape;
- `notify.lag` / `notify.failing` must fire when the Chair's channel goes quiet;
- `gc` must preserve a bounded failure digest before it deletes the run directory;
- `runs.telemetry` + `trace_id` carry the prompt/struggle/causal record end to end;
- `runtime/state.json` + `logs/runtime.jsonl` carry the pool/writer/DB saturation
  picture `supervisor status` reports.
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from tests.helpers import KernelCase


def _tick(k):
    from holon.execution import tick_state
    return tick_state


class HealStatusSurface(KernelCase):
    """`holon status` carries the two heal readings (round-6 step 3): oscillation
    proximity from `settings.heal_osc` (write-only until this surface) and
    delegated-queue concentration. Both are pure reads, contained."""

    def _seed_osc(self, data: dict):
        import json as _json
        with self.k.wconn:
            self.k.wconn.execute(
                "INSERT OR REPLACE INTO settings VALUES ('heal_osc', ?)",
                (_json.dumps(data),))

    def test_hot_act_near_limit_names_itself(self):
        from datetime import datetime, timezone
        from holon.execution import heal_status
        now = datetime.now(timezone.utc).isoformat()
        self._seed_osc({"isolation.broker_stale|x": [now, now]})
        r = heal_status.read(self.k, [])
        self.assertEqual(r["hot_acts_total"], 1)
        self.assertEqual(r["hot_acts"][0]["check"], "isolation.broker_stale")
        self.assertFalse(r["hot_acts"][0]["at_limit"])
        self.assertIn("near limit", heal_status.brief(r))

    def test_act_at_limit_escalates_in_brief(self):
        from datetime import datetime, timezone
        from holon.execution import heal_status
        now = datetime.now(timezone.utc).isoformat()
        self._seed_osc({"isolation.reach|y": [now, now, now]})
        r = heal_status.read(self.k, [])
        self.assertTrue(r["hot_acts"][0]["at_limit"])
        self.assertIn("AT LIMIT", heal_status.brief(r))

    def test_delegated_concentration_names_top_seat(self):
        from holon.execution import heal_status
        delegated = [{"approver": "Ava"}] * 6 + [{"approver": "Rook"}, {"approver": "Nia"}]
        r = heal_status.read(self.k, delegated)
        self.assertEqual(r["delegated_top"][0]["approver"], "Ava")
        self.assertEqual(r["delegated_top"][0]["share_pct"], 75.0)
        self.assertIn("concentrated", heal_status.brief(r))

    def test_quiet_estate_reads_quiet(self):
        from holon.execution import heal_status
        r = heal_status.read(self.k, [{"approver": "A"}, {"approver": "B"}, {"approver": "C"}])
        self.assertIn("no act near its oscillation limit", heal_status.brief(r))


class TickTruthIsSplit(KernelCase):
    """`started` advances, `completed_ok` does not — the `9cf1682` half-dead shape."""

    def test_started_records_holder_pid_and_phase(self):
        import os
        ts = _tick(self.k)
        ts.mark_started(self.k.home)
        st = ts.read(self.k.home)
        self.assertEqual(st.get("pid"), os.getpid())
        self.assertEqual(st.get("phase"), "started")
        self.assertIsNotNone(st.get("phase_at"))

    def test_phase_stamp_advances_without_touching_completion(self):
        ts = _tick(self.k)
        ts.mark_started(self.k.home)
        before = ts.read(self.k.home)
        ts.mark_phase(self.k.home, "dispatch")
        after = ts.read(self.k.home)
        self.assertEqual(after.get("phase"), "dispatch")
        self.assertGreaterEqual(after.get("phase_at", 0), before.get("phase_at", 0))
        self.assertIsNone(after.get("completed_ok_at"))

    def test_completed_stamps_phase_completed(self):
        ts = _tick(self.k)
        ts.mark_completed(self.k.home, {}, 5.0)
        st = ts.read(self.k.home)
        self.assertEqual(st.get("phase"), "completed")
        self.assertEqual(st.get("phase_at"), st.get("completed_ok_at"))

    def test_a_failed_tick_leaves_completed_ok_frozen(self):
        ts = _tick(self.k)
        ts.mark_started(self.k.home)
        ts.mark_failed(self.k.home, RuntimeError("sweep died"))
        st = ts.read(self.k.home)
        self.assertIsNone(st.get("completed_ok_at"))
        self.assertIn("sweep died", st["error"])
        state, _age = __import__("holon.integrity.doctor", fromlist=["x"]).heartbeat_age_minutes(self.k)
        # no completed stamp anywhere -> the same reading an instance that never ticked gives
        self.assertEqual(state, "absent")

    def test_a_completed_tick_is_the_liveness_stamp(self):
        from holon.integrity import doctor
        ts = _tick(self.k)
        ts.mark_completed(self.k.home, {"salvage_ms": 1.0}, 12.5)
        state, age = doctor.heartbeat_age_minutes(self.k)
        self.assertEqual(state, "fresh")
        self.assertIsNotNone(age)
        self.assertLess(age, 1.0)

    def test_doctor_names_a_tick_that_starts_but_never_completes(self):
        from holon.integrity import doctor
        ts = _tick(self.k)
        ts.mark_started(self.k.home)
        ts.mark_failed(self.k.home, "dispatch loop exploded")
        found = [f for f in doctor.run(self.k) if f["check"] == "heartbeat.tick"]
        self.assertTrue(found, "a persisted tick error must surface as heartbeat.tick")
        self.assertEqual(found[0]["severity"], "error")
        self.assertIn("dispatch loop exploded", found[0]["message"])

    def test_doctor_is_silent_after_a_clean_tick(self):
        from holon.integrity import doctor
        ts = _tick(self.k)
        ts.mark_completed(self.k.home, {}, 5.0)
        found = [f for f in doctor.run(self.k) if f["check"] == "heartbeat.tick"]
        self.assertEqual(found, [])

    def test_a_stale_completed_stamp_still_trips_heartbeat_stale(self):
        """Backdate completed_ok past the stale window: the completed stamp — not `started` —
        is what heartbeat.stale reads, so an old completion is stale even with a fresh start."""
        from holon.integrity import doctor
        clock = self.k.home.root / ".clock"
        clock.mkdir(parents=True, exist_ok=True)
        old = time.time() - (doctor.HEARTBEAT_STALE_MIN + 2) * 60
        (clock / "tick_state.json").write_text(json.dumps(
            {"started_at": time.time(), "completed_ok_at": old, "duration_ms": 10.0}))
        state, _age = doctor.heartbeat_age_minutes(self.k)
        self.assertEqual(state, "stale")


class NotifyBlackoutSensors(KernelCase):
    """`notify.lag` / `notify.failing`: the silent-notification blackout alarms."""

    def _notify_on(self):
        self.k.config["notify"] = {"command": "true", "seq_lag_events": 3,
                                   "failing_streak": 3, "max_silence_h": 0}

    def _events(self, n, entity="task", to="ready"):
        for i in range(n):
            self.k.work._event(entity, f"e{i}", None, to, "x")

    def test_seq_lag_warns_when_the_cursor_trails_events(self):
        from holon.integrity import doctor
        self._notify_on()
        self.k.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('notify_seq','0')")
        self._events(6)
        found = [f for f in doctor.run(self.k) if f["check"] == "notify.lag"]
        self.assertTrue(found, "a cursor 6 events behind with threshold 3 must warn")
        self.assertEqual(found[0]["severity"], "warning")

    def test_no_lag_no_finding(self):
        from holon.integrity import doctor
        self._notify_on()
        self.k.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('notify_seq','999999')")
        found = [f for f in doctor.run(self.k) if f["check"].startswith("notify.")]
        self.assertEqual(found, [])

    def test_a_failing_streak_errors(self):
        from holon.integrity import doctor
        self._notify_on()
        self._events(3, entity="notify", to="failed")
        found = [f for f in doctor.run(self.k) if f["check"] == "notify.failing"]
        self.assertTrue(found, "three consecutive failed sends must error")
        self.assertEqual(found[0]["severity"], "error")

    def test_no_notify_command_means_no_blackout_to_detect(self):
        from holon.integrity import doctor
        # MINIMAL config has no [notify] command: silence is the contract, not a blackout.
        self._events(3, entity="notify", to="failed")
        found = [f for f in doctor.run(self.k) if f["check"].startswith("notify.")]
        self.assertEqual(found, [])


class FailureDigestSurvivesGC(KernelCase):
    """A failed run's structured digest outlives its directory."""

    def _failed_run(self):
        from holon.execution.work import Claimant
        log = self.workdir / "run.log"
        log.write_text("step 1 ok\nFATAL: permission denied writing /etc/holon\n[exit] 1\n")
        w = self.k.add_script_work("w", "do it", "exit 1", dept="eng",
                                   workdir=str(self.workdir), author="emp:" + self.hod)
        self.k.work.decide(w["approval"]["id"], "approve", "fine")
        node = self.k.work.latest(w["work"]["id"], "execute")
        got = self.k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        rid = got[1]["id"]
        self.k.wconn.execute("UPDATE runs SET log_path=? WHERE id=?", (str(log), rid))
        self.k.work._close_run(rid, "failed", 1)
        return rid, w["work"]["id"]

    def test_close_run_writes_the_digest_while_the_log_exists(self):
        rid, _wid = self._failed_run()
        row = self.k.work.get_run(rid)
        self.assertTrue(row["failure_digest"], "a failed close must persist failure_digest")
        d = json.loads(row["failure_digest"])
        self.assertEqual(d["exit_code"], 1)
        self.assertIn("permission denied", d["log_tail"])
        self.assertTrue(d["log_present"])
        self.assertEqual(d["lane"], "script")

    def test_a_run_closed_without_submit_keeps_its_telemetry(self):
        """The live gap measured 2026-12-09: crash/timeout/abandon closes never reach
        `submit`, so `runs.telemetry` stayed NULL while `brief.json`/`usage.json` sat
        in the run directory. `_close_run` fires `run_terminated`, which now persists
        the telemetry before the budget release."""
        from holon.execution.work import Claimant
        w = self.k.add_script_work("w", "do it", "exit 1", dept="eng",
                                   workdir=str(self.workdir), author="emp:" + self.hod)
        self.k.work.decide(w["approval"]["id"], "approve", "fine")
        node = self.k.work.latest(w["work"]["id"], "execute")
        got = self.k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        rid = got[1]["id"]
        rdir = self.k.home.run_dir(rid)
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "brief.json").write_text(json.dumps({"context": {"context_chars": 4321}}))
        (rdir / "usage.json").write_text(json.dumps({"guard_blocks": 2}))
        self.k.work._close_run(rid, "failed", 1)
        row = self.k.work.get_run(rid)
        t = json.loads(row["telemetry"] or "{}")
        self.assertEqual(t.get("context_chars"), 4321)
        self.assertEqual(t.get("guard_blocks"), 2)

    def test_gc_backfills_the_digest_before_deleting_the_directory(self):
        from holon.integrity import gc
        rid, wid = self._failed_run()
        # Simulate a run closed before 0046: the column is NULL and the evidence is only
        # on disk. Backdate everything gc's window reads.
        self.k.wconn.execute("UPDATE runs SET failure_digest=NULL, ended_at=? WHERE id=?",
                             ("2020-01-01T00:00:00.000000Z", rid))
        self.k.wconn.execute("UPDATE tasks SET status='failed' WHERE id=?", (wid,))
        rdir = self.k.home.run_dir(rid)
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "driver.log").write_text("crash tail: segfault at 0x0\n")
        # the digest reads `runs.log_path`: point it at the run dir's own log, the way a
        # real close leaves it, so the backfill reads the evidence gc is about to delete
        self.k.wconn.execute("UPDATE runs SET log_path=? WHERE id=?",
                             (str(rdir / "driver.log"), rid))
        self.k.config["retention"] = {"runs_days": 1}
        p = gc.plan(self.k)
        self.assertTrue(any(i["run"] == rid for i in p["run_dirs"]),
                        "the closed failed work's run dir must be in the plan")
        gc.apply(self.k, p, force=True)
        row = self.k.work.get_run(rid)
        self.assertTrue(row["failure_digest"],
                        "gc must write the digest before the directory is gone")
        d = json.loads(row["failure_digest"])
        self.assertIn("segfault", d["log_tail"])
        self.assertFalse(rdir.exists(), "and the directory is collected")


class TraceAndRunTelemetry(KernelCase):
    """trace_id end to end, and the bounded per-run telemetry row."""

    def _claimed(self):
        from holon.execution.work import Claimant
        w = self.k.add_script_work("w", "do it", "exit 0", dept="eng",
                                   workdir=str(self.workdir), author="emp:" + self.hod)
        self.k.work.decide(w["approval"]["id"], "approve", "fine")
        node = self.k.work.latest(w["work"]["id"], "execute")
        return self.k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)

    def test_the_run_and_its_events_carry_the_work_trace_id(self):
        _c, run = self._claimed()
        work = self.k.work.get(run["task_id"])
        trace = work["root_id"]
        self.assertEqual(run["trace_id"], trace,
                         "runs.trace_id is the work's root_id (0046)")
        rows = self.k.wconn.execute(
            "SELECT trace_id FROM events WHERE entity='run' AND entity_id=?", (run["id"],)).fetchall()
        self.assertTrue(rows)
        self.assertTrue(all(r["trace_id"] == trace for r in rows),
                        "every audit event the run emits names the same trace")

    def test_dispatch_rows_pick_up_the_run_trace(self):
        _c, run = self._claimed()
        did = self.k.begin_dispatch(None, self.dev1, "execute")
        self.k.record_dispatch(did, "dispatched", None, run["id"])
        row = self.k.wconn.execute("SELECT trace_id FROM dispatches WHERE id=?", (did,)).fetchone()
        self.assertEqual(row["trace_id"], run["trace_id"])

    def test_holon_trace_id_reaches_the_worker_environment(self):
        from holon.execution import drivers
        brief = {"run_id": "r1", "task_id": "t1", "stage": "execute", "employee_id": "e1",
                 "brief_md": "/tmp/x/BRIEF.md", "result_path": "/tmp/x/result.json",
                 "trace_id": "trace-abc"}
        env = drivers.run_env(self.k.home, brief, "tok")
        self.assertEqual(env["HOLON_TRACE_ID"], "trace-abc")

    def test_run_telemetry_merges_and_persists(self):
        _c, run = self._claimed()
        self.k.work.set_run_telemetry(run["id"], {"context_chars": 100, "kb_search_hits": 2})
        self.k.work.set_run_telemetry(run["id"], {"guard_blocks": 1})
        row = self.k.work.get_run(run["id"])
        t = json.loads(row["telemetry"])
        self.assertEqual(t["context_chars"], 100)
        self.assertEqual(t["kb_search_hits"], 2)
        self.assertEqual(t["guard_blocks"], 1, "a second write merges, never erases")

    def test_collect_run_telemetry_reads_the_run_directory(self):
        _c, run = self._claimed()
        rdir = self.k.home.run_dir(run["id"])
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "brief.json").write_text(json.dumps(
            {"context": {"context_chars": 5000, "context_budget": 8000,
                         "truncated_sections": ["memory"], "kb_search_hits": 3}}))
        (rdir / "usage.json").write_text(json.dumps(
            {"tool_calls": 4, "guard_blocks": 2,
             "guard_block_top": [{"reason": "observe posture", "count": 2}]}))
        (rdir / "refusals.jsonl").write_text(
            '{"reason": "scope"}\n{"reason": "scope"}\n{"reason": "policy"}\n')
        data = self.k._collect_run_telemetry(run["id"])
        self.assertEqual(data["context_chars"], 5000)
        self.assertEqual(data["kb_search_hits"], 3)
        self.assertEqual(data["guard_blocks"], 2)
        self.assertEqual(data["policy_refusals"], 3)
        self.assertEqual(list(data["refusal_top"][0]), ["scope", 2])
        self.k._persist_run_telemetry(run["id"])
        row = self.k.work.get_run(run["id"])
        self.assertEqual(json.loads(row["telemetry"])["policy_refusals"], 3)

    def test_a_contract_breach_still_persists_the_runs_telemetry(self):
        """A body that dies before result.json never reaches the stage branches — the breach
        path must still record what the run directory says (measured live 2026-12-09: every
        fast-failing dsh run closed with telemetry NULL)."""
        w = self.add("Build the thing", dept="eng")
        self.plan_and_approve(w, planner=self.hod, assignee=self.dev1,
                              writes=[str(self.workdir / "out.md")])
        c = self.k.claim("execute", self.dev1,
                         task_id=self.k.work.latest(w["id"], "execute")["id"])
        rdir = self.k.home.run_dir(c.run["id"])
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "brief.json").write_text(json.dumps({"context": {"context_chars": 7000}}))
        out = self.k.submit(c.run["id"], None, exit_code=1)
        self.assertIn("breach", out)
        row = self.k.work.get_run(c.run["id"])
        t = json.loads(row["telemetry"] or "{}")
        self.assertEqual(t.get("context_chars"), 7000,
                         "a breached run keeps the context telemetry its brief recorded")

    def test_context_telemetry_parses_the_degraded_list(self):
        meta = {"chars": 9000, "budget": 8000, "sections": ["a", "b"],
                "degraded": ["truncated 'memory recall'", "budget exhausted before 'kb'"],
                "recall_items": 3, "recall_episodes": 1,
                "kb_routed": 5, "kb_searches": 1, "kb_hits": 4}
        t = self.k._context_telemetry(meta)
        self.assertEqual(t["context_chars"], 9000)
        self.assertEqual(t["truncated_sections"], ["memory recall", "kb"])
        self.assertEqual(t["memory_recall_hits"], 4)
        self.assertEqual(t["kb_search_hits"], 4)
        self.assertIsNone(self.k._context_telemetry(None))

    def test_refusal_summary_aggregates_top_reasons(self):
        _c, run = self._claimed()
        for why in ("scope denied", "scope denied", "rate limited"):
            did = self.k.begin_dispatch(None, self.dev1, "execute")
            self.k.record_dispatch(did, "refused", why)
        s = self.k.refusal_summary(window_hours=24)
        self.assertEqual(s["total_refusals"], 3)
        self.assertEqual(s["top_reasons"][0]["reason"], "scope denied")
        self.assertEqual(s["top_reasons"][0]["count"], 2)
        self.assertIn("eng", s["by_dept"])


class RuntimeLogAndSaturation(KernelCase):
    """`runtime/state.json` + `logs/runtime.jsonl`: the live saturation picture."""

    def test_emit_and_state_roundtrip(self):
        from holon.execution import runtime_log
        runtime_log.emit(self.k.home, "tick", ok=True, duration_ms=12.5)
        runtime_log.write_state(self.k.home, {"pool": {"active": 2}})
        log = runtime_log.log_dir(self.k.home) / "runtime.jsonl"
        self.assertTrue(log.exists())
        rec = json.loads(log.read_text().strip().splitlines()[-1])
        self.assertEqual(rec["kind"], "tick")
        self.assertTrue(rec["ts"].endswith("Z"))
        st = runtime_log.read_state(self.k.home)
        self.assertEqual(st["pool"]["active"], 2)
        self.assertIn("ts", st)

    def test_saturation_merges_stored_state_with_live_measurements(self):
        from holon.execution import runtime_log
        runtime_log.write_state(self.k.home, {"pool": {"active": 7, "max_workers": 24},
                                             "writer": {"queue_depth": 3}})
        snap = runtime_log.saturation(self.k.home)
        self.assertEqual(snap["pool"]["active"], 7,
                         "the daemon's in-memory counters survive via state.json")
        self.assertIn("work.db", snap["db_bytes"])
        self.assertIn("tick", snap)

    def test_pool_stats_count_lifecycle(self):
        from holon.execution.supervisor import WorkerPool
        pool = WorkerPool(max_workers=2)
        tmp = Path(tempfile.mkdtemp())
        prepared = {"command": [sys.executable, "-c", "pass"], "cwd": str(tmp),
                    "env": {}, "run": "r1", "result_path": str(tmp / "r1" / "result.json")}
        fut = pool.submit(prepared)
        fut.result(timeout=30)
        pool.shutdown(wait=True)
        s = pool.stats()
        self.assertEqual(s["submitted"], 1)
        self.assertEqual(s["completed"], 1)
        self.assertEqual(s["active"], 0)

    def test_kernel_writer_stats_track_flush_latency(self):
        from holon.execution.supervisor import KernelWriter
        w = KernelWriter(self.k.home, kernel_factory=lambda: object())
        seen = []
        w.call(lambda k: seen.append(k))
        w.start()
        w.stop(timeout=10)
        s = w.stats()
        self.assertEqual(s["processed"], 1)
        self.assertEqual(s["errors"], 0)
        self.assertIsNotNone(s["flush_p50_ms"])
        self.assertEqual(len(seen), 1)

    def test_runtime_artifacts_accept_a_bare_path_home(self):
        """The supervisor holds `k.home.root` — a Path whose `.root` attribute is the
        FILESYSTEM root. runtime_log/tick_state must not read that as the instance:
        measured live 2026-12-09, `state.json`/`runtime.jsonl` never appeared because
        every write was silently swallowed resolving `/execution/runtime`."""
        from holon.execution import runtime_log, tick_state
        bare = Path(self.k.home.root)          # exactly what Supervisor stores
        tick_state.mark_completed(bare, {"salvage_ms": 1.0}, 3.0)
        self.assertTrue((bare / ".clock" / "tick_state.json").exists())
        runtime_log.emit(bare, "probe", ok=True)
        runtime_log.write_state(bare, {"pool": {"active": 0}})
        self.assertTrue((bare / "execution" / "runtime" / "state.json").exists())
        self.assertTrue((bare / "execution" / "runtime" / "logs" / "runtime.jsonl").exists())
        self.assertEqual(runtime_log.read_state(bare)["pool"]["active"], 0)

    def test_supervisor_status_reports_the_runtime_snapshot(self):
        from holon.execution import runtime_log
        runtime_log.write_state(self.k.home, {"pool": {"active": 1, "max_workers": 4}})
        from holon.cli.supervisor import cmd_supervisor_status
        import io
        from contextlib import redirect_stdout
        args = type("A", (), {"json": True, "compact": False})()
        buf = io.StringIO()
        with redirect_stdout(buf):
            cmd_supervisor_status(args, self.k)
        out = json.loads(buf.getvalue())
        self.assertIn("runtime", out)
        self.assertEqual(out["runtime"]["pool"]["active"], 1)


class WaveAHardening(KernelCase):
    """Hardening wave A: a beat on a finished run is silent, dispatch.log rotates under
    the same `[runtime_log]` cap, swallowed write failures are counted, and every
    `triggers()` loop's timing survives into `tick_state.json` + `runtime.jsonl`."""

    config = "[runtime_log]\nmax_mb = 0.0002\nkeep = 2\n"

    def _run_row(self, status="running"):
        ts = "2026-12-09T00:00:00.000Z"
        w = self.add("beat target")
        stage = self.k.work._add_stage(w, "execute", [])
        rid = f"run_{status}"
        self.k.wconn.execute(
            "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at, "
            "tokens_in, tokens_out, attempt) VALUES (?,?,?,?,?,?,?,?,?)",
            (rid, stage["id"], "execute", status, ts, ts if status != "running" else None,
             0, 0, 1))
        self.k.wconn.commit()
        return rid

    def test_a_heartbeat_on_a_terminal_run_is_a_silent_noop(self):
        rid = self._run_row("succeeded")
        before = self.k.work.get_run(rid)
        out = self.k.work.heartbeat(rid)          # must NOT raise TransitionError
        self.assertEqual(out["status"], "succeeded")
        self.assertEqual(out["heartbeat_at"], before["heartbeat_at"])

    def test_a_heartbeat_on_a_live_run_still_renews(self):
        rid = self._run_row("running")
        out = self.k.work.heartbeat(rid)
        self.assertEqual(out["status"], "running")
        self.assertIsNotNone(out["heartbeat_at"])
        self.assertIsNotNone(out["lease_until"])

    def test_dispatch_log_rotates_at_the_configured_cap(self):
        from holon.execution import runtime_log
        target = runtime_log.runtime_dir(self.k.home) / "dispatch.log"
        target.parent.mkdir(parents=True, exist_ok=True)
        runtime_log.append(self.k.home, "dispatch.log", "x" * 400 + "\n")
        runtime_log.append(self.k.home, "dispatch.log", "y" * 400 + "\n")
        runtime_log.append(self.k.home, "dispatch.log", "z" * 400 + "\n")
        siblings = list(target.parent.glob("dispatch.*.log"))
        self.assertTrue(siblings, "the oversized dispatch.log must rotate to a sibling")
        self.assertLessEqual(len(siblings), 2, "keep=2 bounds the rotated siblings")
        self.assertTrue(target.exists())

    def test_a_swallowed_write_failure_is_counted_not_invisible(self):
        from holon.execution import runtime_log
        # runtime.jsonl as a DIRECTORY: the open("a") fails, the counter file (a sibling
        # in runtime_dir) still writes — exactly the "log broken, gauge alive" shape.
        home2 = Path(tempfile.mkdtemp()) / "home2"
        (home2 / "execution" / "runtime" / "logs" / "runtime.jsonl").mkdir(parents=True)
        runtime_log.emit(home2, "tick", ok=True)
        counts = runtime_log.error_counts(home2)
        self.assertGreaterEqual(int(counts.get("emit", 0)), 1,
                                f"a failed emit must land in log_errors.json: {counts}")
        self.assertGreaterEqual(int(counts.get("total", 0)), 1)

    def test_saturation_surfaces_the_log_error_counters(self):
        from holon.execution import runtime_log
        runtime_log.note_error(self.k.home, "emit")
        runtime_log.note_error(self.k.home, "append")
        snap = runtime_log.saturation(self.k.home)
        self.assertEqual(snap["log_errors"]["emit"], 1)
        self.assertEqual(snap["log_errors"]["append"], 1)
        self.assertEqual(snap["log_errors"]["total"], 2)

    def test_per_loop_timings_persist_to_tick_state_and_the_report(self):
        from holon.execution import tick_state
        tick_state.mark_completed(self.k.home, {"tick_ms": 5.0}, 7.5,
                                  loops={"wake": 1.5, "doctor": 4000.0, "gc": 0.25})
        st = tick_state.read(self.k.home)
        self.assertEqual(st["loops"]["doctor"], 4000.0)
        self.assertEqual(st["loops"]["wake"], 1.5)
        self.assertEqual(st["phases"]["tick_ms"], 5.0)

    def test_doctor_check_timings_persist_and_sort_slowest_first(self):
        """`doctor_ms` says how long; `doctor_checks` says which section owned it."""
        from holon.execution import tick_state
        tick_state.mark_completed(self.k.home, {}, 7.5,
                                  doctor={"units": 12.0, "graph": 4200.0, "security": 3.0})
        st = tick_state.read(self.k.home)
        self.assertEqual(st["doctor_checks"]["graph"], 4200.0)
        k = self.k
        k._doctor_check_ms = {"units": 12.0, "graph": 4200.0, "security": 3.0}
        rep = k.tick_report()
        self.assertEqual(next(iter(rep["doctor_checks"])), "graph")
        # and `observe tick` renders the same slowest-first line
        from holon.execution.diagnostics import observe_tick_text
        text = observe_tick_text({"tick_state": st})
        self.assertIn("doctor checks(ms)", text)
        self.assertLess(text.index("graph=4200.0"), text.index("units=12.0"))

    def test_doctor_run_survives_a_time_patch_without_monotonic(self):
        """The section clock binds `monotonic` at import: tests that patch
        `doctor.time` wholesale — a namespace carrying only `time()` — must not
        crash the sweep (regression: `AttributeError: SimpleNamespace.monotonic`,
        found by the full suite 2026-12-11)."""
        import types
        from unittest import mock
        from holon.integrity import doctor
        with mock.patch.object(doctor, "time",
                               types.SimpleNamespace(time=lambda: time.time())):
            doctor.run(self.k)
        ms = getattr(self.k, "_doctor_check_ms", None) or {}
        self.assertTrue(ms, "a completed run must leave its per-section timings behind")

    def test_a_check_that_raises_still_leaves_the_partial_breakdown(self):
        """Live 2026-12-11: a corrupt `memory.db` made `_memory_structural` raise
        `sqlite3.DatabaseError`, `doctor.run` died mid-sweep, and `tick_state`
        recorded `doctor_checks: null` — the breakdown existed only on success.
        Sections must flush as they close so the crash keeps its diagnostics."""
        from unittest import mock
        from holon.integrity import doctor

        def boom(k, add):
            raise RuntimeError("simulated corrupt store")

        with mock.patch.object(doctor, "_memory_structural", boom):
            with self.assertRaises(RuntimeError):
                doctor.run(self.k)
        ms = getattr(self.k, "_doctor_check_ms", None) or {}
        self.assertIn("units", ms, "sections before the crash must be recorded")
        self.assertNotIn("entropy", ms, "sections after the crash never ran")

    def test_tick_report_returns_phases_and_the_slowest_loops(self):
        k = self.k
        k._trigger_ms = {"wake": 1.0, "doctor": 9000.0, "gc": 2.0, "a": 3.0, "b": 4.0}
        rep = k.tick_report()
        self.assertIn("phases", rep)
        self.assertIn("loops", rep)
        self.assertEqual(next(iter(rep["loops"])), "doctor",
                         "the slowest loop must sort first so a 900s tick names its owner")
        self.assertLessEqual(len(rep["loops"]), 10)
        self.assertEqual(rep["loops_total"], 5)

    def test_the_tick_emit_carries_phases_and_loops_into_runtime_jsonl(self):
        """`tick_state.json` is the cache; `runtime.jsonl`'s `tick` record is the log.
        The supervisor merges `tick_extras()` (the kernel's `tick_report`) into the emit,
        so a 900 s tick is attributable from the log alone."""
        from holon.execution import supervisor as S, runtime_log
        home = Path(tempfile.mkdtemp())
        sup = S.Supervisor(home, child_manager=S.ChildManager(home), tick_fn=lambda: None,
                           tick_every_s=0.01, drift_check_s=0.0,
                           tick_extras=lambda: {"phases": {"loops_ms": 900000.0},
                                                "loops": {"doctor": 899000.0},
                                                "loops_total": 25})
        sup.run(max_seconds=0.3)
        log = runtime_log.log_dir(home) / "runtime.jsonl"
        ticks = [json.loads(l) for l in log.read_text().splitlines()
                 if '"tick"' in l]
        ticks = [r for r in ticks if r.get("kind") == "tick" and r.get("ok")]
        self.assertTrue(ticks, "the supervisor must emit tick records")
        self.assertEqual(ticks[-1]["loops"]["doctor"], 899000.0)
        self.assertEqual(ticks[-1]["phases"]["loops_ms"], 900000.0)
        self.assertEqual(ticks[-1]["loops_total"], 25)


class EventChainUnderConcurrency(unittest.TestCase):
    """`events` is hash-chained; concurrent writers must never break it (Task 3 guard)."""

    def test_parallel_writers_keep_one_unbroken_chain(self):
        from holon.core import db as dbmod
        tmp = Path(tempfile.mkdtemp())
        path = tmp / "work.db"
        conn = dbmod.connect(path)
        dbmod.migrate(conn, "work")
        conn.close()
        conns = [dbmod.connect(path) for _ in range(4)]
        try:
            def write(tag):
                # a connection is bound to the thread that opened it — each writer
                # opens its own, exactly as the daemon's per-thread kernels do
                c = dbmod.connect(path)
                try:
                    for i in range(25):
                        with dbmod.write_txn(c):
                            dbmod.log_event(c, "task", f"{tag}-{i}", None, "ready", "test")
                finally:
                    c.close()
            threads = [threading.Thread(target=write, args=(f"t{n}",)) for n in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=60)
            chain = dbmod.walk_chain(conns[0])
            self.assertEqual(chain["breaks"], [],
                             f"the hash chain broke under concurrent writers: {chain['breaks'][:3]}")
            n = conns[0].execute("SELECT count(*) FROM events").fetchone()[0]
            self.assertEqual(n, 100)
        finally:
            for c in conns:
                c.close()


if __name__ == "__main__":
    unittest.main()
