"""Observability Phase 2: `holon trace`, `holon observe`, the web-console observability
panes, the `provider_error`/`rate_limit` classifier rules, and `[gc]` run-detail archival.

Each class pins one surface the phase added:

- `trace` resolves a work, a stage task, a run, a dispatch and an event seq to the same
  `trace_id`, and reports the whole causal story — tasks, runs with telemetry and failure
  digests, dispatches, hash-chained events (verified), and runtime.jsonl matches;
- `observe` answers all six views in `--json` and in the compact human form;
- the console's new panes are reads of commands that already work, and `trace`'s id cannot
  become an option;
- `PI_AI_ERROR` and HTTP 429 classify into `provider_error`/`rate_limit`, not `unknown`;
- `[gc] archive_run_detail_after_d` moves old runs' heavy JSON columns to the archive
  JSONL, clears the columns, leaves `events` untouched, and counts in `--dry-run`.
"""

from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tests.helpers import KernelCase

from holon.execution import diagnostics
from holon.execution.work import Claimant


def _claimed_run(k, workdir, hod, log_text="step 1 ok\nFATAL: boom\n[exit] 1\n"):
    """A real claimed run on a script work, closed `failed` — the shape every trace test needs."""
    log = Path(workdir) / "run.log"
    log.write_text(log_text)
    w = k.add_script_work("w", "do it", "exit 1", dept="eng",
                          workdir=str(workdir), author="emp:" + hod)
    k.work.decide(w["approval"]["id"], "approve", "fine")
    node = k.work.latest(w["work"]["id"], "execute")
    got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
    rid = got[1]["id"]
    k.wconn.execute("UPDATE runs SET log_path=? WHERE id=?", (str(log), rid))
    k.work._close_run(rid, "failed", 1)
    return w["work"]["id"], node["id"], rid


class TraceResolvesEveryIdKind(KernelCase):
    def setUp(self):
        super().setUp()
        self.work_id, self.task_id, self.run_id = _claimed_run(self.k, self.workdir, self.hod)
        self.trace_id = self.k.work.get(self.work_id)["root_id"] or self.work_id
        # a dispatch row that names the run, the way the dispatch ledger leaves one
        from holon.core import ids
        self.dsp = ids.new_id("dispatch")
        self.k.wconn.execute(
            "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at,"
            " finished_at, outcome, why, run_id, trace_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (self.dsp, None, self.dev1, "execute",
             "2026-01-01T00:00:00.000000Z", "2026-01-01T00:01:00.000000Z",
             "spawned", None, self.run_id, self.trace_id))

    def _by(self, ident):
        return diagnostics.trace(self.k, ident)

    def test_a_work_id_resolves_to_its_trace(self):
        out = self._by(self.work_id)
        self.assertEqual(out["trace_id"], self.trace_id)
        self.assertEqual(out["resolved"]["kind"], "task")
        self.assertTrue(out["tasks"])
        self.assertTrue(any(r["id"] == self.run_id for r in out["runs"]))
        self.assertTrue(out["chain"]["checked"] > 0)
        self.assertEqual(out["chain"]["breaks"], [])

    def test_a_run_id_and_a_task_id_resolve_the_same_story(self):
        for ident in (self.run_id, self.task_id):
            out = self._by(ident)
            self.assertEqual(out["trace_id"], self.trace_id, ident)
            self.assertTrue(any(r["id"] == self.run_id for r in out["runs"]))

    def test_a_dispatch_id_resolves_through_its_run(self):
        out = self._by(self.dsp)
        self.assertEqual(out["trace_id"], self.trace_id)
        self.assertEqual(out["resolved"]["kind"], "dispatch")
        self.assertTrue(any(d["id"] == self.dsp for d in out["dispatches"]))

    def test_an_event_seq_resolves_through_the_event(self):
        seq = self.k.wconn.execute(
            "SELECT seq FROM events WHERE entity_id=? ORDER BY seq DESC LIMIT 1",
            (self.work_id,)).fetchone()[0]
        out = self._by(str(seq))
        self.assertEqual(out["trace_id"], self.trace_id)
        self.assertEqual(out["resolved"]["via"]["kind"], "event_seq")

    def test_an_unknown_id_is_a_lookup_error_not_a_crash(self):
        with self.assertRaises(diagnostics.TraceNotFound):
            self._by("run_doesnotexist")

    def test_a_tampered_event_is_flagged_in_the_chain_window(self):
        seq = self.k.wconn.execute(
            "SELECT seq FROM events WHERE entity_id=? ORDER BY seq DESC LIMIT 1",
            (self.work_id,)).fetchone()[0]
        self.k.wconn.execute("UPDATE events SET note='edited after the fact' WHERE seq=?",
                             (seq,))
        out = self._by(self.work_id)
        self.assertTrue(out["chain"]["breaks"],
                        "an edited event must surface as a chain break, not pass silently")

    def test_the_failure_digest_survives_the_run_directory(self):
        rid = self.run_id
        row = self.k.work.get_run(rid)
        self.k.wconn.execute("UPDATE runs SET log_path=NULL WHERE id=?", (rid,))
        rdir = self.k.home.run_dir(rid)
        import shutil
        shutil.rmtree(rdir, ignore_errors=True)
        out = self._by(rid)
        run = next(r for r in out["runs"] if r["id"] == rid)
        self.assertIsNotNone(run.get("failure_digest"),
                             "the digest is a column; deleting the dir cannot take it")

    def test_trace_text_is_the_compact_human_story(self):
        text = diagnostics.trace_text(self._by(self.run_id))
        self.assertIn(self.trace_id, text)
        self.assertIn(self.run_id, text)
        self.assertIn("chain", text.lower())

    def test_since_until_and_db_windows_apply(self):
        out = self._by(self.run_id)
        self.assertIn("events", out)
        # a window in the far future sees no events
        future = diagnostics.trace(self.k, self.run_id,
                                   since="2999-01-01T00:00:00Z")
        self.assertEqual(future["event_count"], 0)
        # --db adds the saturation snapshot without failing on a scratch home
        withdb = diagnostics.trace(self.k, self.run_id, include_db=True)
        self.assertIn("db", withdb)


class TraceCliContract(KernelCase):
    """`holon trace` through the real argv path: --json and the compact default."""

    def _traceable(self):
        return _claimed_run(self.k, self.workdir, self.hod)

    def _main(self, *argv):
        from holon.cli import main
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--home", str(self.home.root), *argv])
        return rc, buf.getvalue()

    def test_trace_json_and_compact(self):
        _w, _t, rid = self._traceable()
        rc, out = self._main("trace", rid, "--json")
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertEqual(payload["resolved"]["kind"], "run")
        self.assertTrue(payload["runs"])
        rc, out = self._main("trace", rid)
        self.assertEqual(rc, 0)
        self.assertIn(rid, out)

    def test_trace_unknown_id_exits_1(self):
        rc, _out = self._main("trace", "run_nope", "--json")
        self.assertEqual(rc, 1)

    def test_observe_summary_default_rewrite(self):
        from holon.cli._dispatch import _observe_summary_default
        self.assertEqual(_observe_summary_default(["observe"]),
                         ["observe", "summary"])
        self.assertEqual(_observe_summary_default(["--json", "observe"]),
                         ["--json", "observe", "summary"])
        self.assertEqual(_observe_summary_default(["--home", "/x", "observe", "--json"]),
                         ["--home", "/x", "observe", "summary", "--json"])
        # a sub-view is never rewritten, and "observe" as an ARGUMENT is never touched
        self.assertEqual(_observe_summary_default(["observe", "tick"]),
                         ["observe", "tick"])
        self.assertEqual(_observe_summary_default(["task", "add", "observe"]),
                         ["task", "add", "observe"])
        self.assertEqual(_observe_summary_default(["observe", "bogus"]),
                         ["observe", "bogus"])


class ObserveViews(KernelCase):
    """All six views answer in --json and in the compact human form."""

    def _main(self, *argv):
        from holon.cli import main
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--home", str(self.home.root), *argv])
        return rc, buf.getvalue()

    def test_summary_json_and_text(self):
        _w, _t, rid = _claimed_run(self.k, self.workdir, self.hod)
        rc, out = self._main("observe", "--json")
        self.assertEqual(rc, 0)
        data = json.loads(out)
        for key in ("planes", "pool", "notify", "refusals_24h", "evolution_7d"):
            self.assertIn(key, data)
        rc, out = self._main("observe")
        self.assertEqual(rc, 0)
        self.assertIn("daemon", out)
        self.assertIn("tick", out)

    def test_tick_pool_notify_runs_evolution_views(self):
        _w, _t, rid = _claimed_run(self.k, self.workdir, self.hod)
        for view in ("tick", "pool", "notify", "runs", "evolution"):
            rc, out = self._main("observe", view, "--json")
            self.assertEqual(rc, 0, view)
            json.loads(out)  # must be a JSON document
            rc, out = self._main("observe", view)
            self.assertEqual(rc, 0, view)
            self.assertTrue(out.strip(), f"{view} printed nothing")

    def test_observe_runs_filters(self):
        _w, _t, rid = _claimed_run(self.k, self.workdir, self.hod)
        rc, out = self._main("observe", "runs", "--failed-only", "--json")
        data = json.loads(out)
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["runs"][0]["id"], rid)
        rc, out = self._main("observe", "runs", "--driver", "nosuchdriver", "--json")
        self.assertEqual(json.loads(out)["count"], 0)

    def test_notify_view_reports_the_cursor_gap(self):
        rc, out = self._main("observe", "notify", "--json")
        data = json.loads(out)
        self.assertIn("lag", data)
        self.assertIn("events_top", data)

    def test_summary_text_renders_the_pool_block_it_is_given(self):
        """The renderer reads `data["pool"]` — the key observe_summary emits — not a
        `planes.pool` that never exists. Live 2026-12-09: every saturation field
        printed `?`/`None` because the text arm looked under the wrong parent."""
        from holon.execution import diagnostics
        data = {
            "planes": {"daemon": {"alive": True, "state_age_s": 3.0, "units": {}},
                       "tick": {"completed_ok_at": 1796832614.0,
                                "completed_age_s": 12.0, "error": None}},
            "pool": {"pool": {"active": 0, "max_workers": 24, "queued": 0,
                              "timed_out": 0},
                     "writer": {"queue_depth": 0, "flush_p95_ms": 76.9},
                     "db_bytes": {"work.db": 234774528, "work.db-wal": 4264232},
                     "db_contention": {"busy_events": 0},
                     "state_age_s": 3.0},
            "notify": {"notify_seq": 5, "events_top": 9, "lag": 4,
                       "last_sent_at": None, "failing_streak": 0},
            "refusals_24h": {},
            "evolution_7d": {},
        }
        text = diagnostics.observe_summary_text(data)
        self.assertIn("0/24 active", text)
        self.assertIn("223.9MiB", text)
        self.assertIn("p95=76.9ms", text)
        self.assertNotIn("NoneB", text)
        self.assertNotIn("state None", text)


class TerminatedRunKeepsItsUsage(KernelCase):
    """A run that dies before `submit` still lands `usage.json`'s tokens on its row.

    Measured live 2026-12-09: `run_01M9DP53…` closed `failed` with
    `usage.json = {"tool_calls":1,"tokens_in":33329,"tokens_out":433}` on disk and
    NULL `runs.tokens_in/out` — only the lease sweep recovered the file, so every
    crash/timeout/abandon close lost the measurement.
    """

    def test_an_abnormally_closed_run_records_usage_json(self):
        _w, _t, rid = _claimed_run(self.k, self.workdir, self.hod)
        rdir = self.k.home.run_dir(rid)
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "usage.json").write_text(
            json.dumps({"tool_calls": 1, "tokens_in": 33329, "tokens_out": 433}))
        # re-close path: the run is already failed; simulate the terminate hook the
        # way _close_run fires it for a run whose directory still holds usage.json
        self.k._run_terminated(rid)
        row = self.k.work.get_run(rid)
        self.assertEqual(row["tokens_in"], 33329)
        self.assertEqual(row["tokens_out"], 433)
        self.assertEqual(row["tool_calls"], 1)

    def test_a_run_with_no_usage_file_keeps_its_row(self):
        _w, _t, rid = _claimed_run(self.k, self.workdir, self.hod)
        self.k.work.set_run_usage(rid, 7, 8, None)
        self.k._run_terminated(rid)
        row = self.k.work.get_run(rid)
        self.assertEqual(row["tokens_in"], 7)
        self.assertEqual(row["tokens_out"], 8)


class FailureClassifierPhase2(KernelCase):
    """`PI_AI_ERROR` and 429 land on named transient classes, not `unknown`."""

    def _classify(self, text):
        from holon.execution import failure
        log = self.workdir / "driver.log"
        log.write_text(text)
        return failure.classify_log(str(log))[0]

    def test_pi_ai_error_is_a_provider_error(self):
        self.assertEqual(
            self._classify("noise\ndsh: PI_AI_ERROR: the request failed after the "
                           "response had started\n"),
            "provider_error")

    def test_http_429_is_a_rate_limit(self):
        self.assertEqual(
            self._classify("upstream said HTTP 429 too many requests\n"),
            "rate_limit")

    def test_provider_error_gets_the_transient_budget(self):
        from holon.execution import breaker
        mode, _budget = breaker.disposition_for("execution", "provider_error")
        self.assertEqual(mode, "agent")

    def test_result_landed_still_wins_over_prose(self):
        # the ordering law: an agent's prose quoting an error must not outrank the
        # driver's own terminal line — result_landed is checked first for that reason
        self.assertEqual(
            self._classify("I hit PI_AI_ERROR earlier but recovered\n"
                           "the run's result was already in\n"),
            "result_landed")


class RunDetailArchival(KernelCase):
    """`[gc] archive_run_detail_after_d`: old detail JSON → archive JSONL, columns cleared."""

    def _old_run_with_detail(self):
        _w, _t, rid = _claimed_run(self.k, self.workdir, self.hod)
        self.k.wconn.execute(
            "UPDATE runs SET ended_at=?, telemetry=?, failure_digest=? WHERE id=?",
            ("2020-01-01T00:00:00.000000Z",
             json.dumps({"context_chars": 24000, "context_budget": 24000,
                         "kb_search_hits": 3}),
             json.dumps({"exit_code": 1, "log_tail": "boom"}), rid))
        return rid

    def test_dry_run_counts_the_archival_without_touching_rows(self):
        from holon.integrity import gc
        rid = self._old_run_with_detail()
        self.k.config["gc"] = {"archive_run_detail_after_d": 14}
        p = gc.plan(self.k)
        self.assertEqual(p["run_details"]["rows"], 1)
        row = self.k.work.get_run(rid)
        self.assertIsNotNone(row["telemetry"], "a dry run archives nothing")

    def test_apply_archives_then_clears_and_events_untouched(self):
        from holon.integrity import gc
        rid = self._old_run_with_detail()
        self.k.config["gc"] = {"archive_run_detail_after_d": 14}
        events_before = self.k.wconn.execute("SELECT count(*) FROM events").fetchone()[0]
        tail_before = self.k.wconn.execute(
            "SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()[0]
        p = gc.plan(self.k)
        out = gc.apply(self.k, p, force=True)
        self.assertEqual(out["details_archived"], 1)
        row = self.k.work.get_run(rid)
        self.assertIsNone(row["telemetry"])
        self.assertIsNone(row["failure_digest"])
        # the thin summary fields are columns and stay
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["exit_code"], 1)
        # the snapshot is in the archive, whole
        archive = Path(out["archive_path"])
        self.assertTrue(archive.exists())
        snap = json.loads(archive.read_text().strip())
        self.assertEqual(snap["run_id"], rid)
        self.assertEqual(snap["telemetry"]["kb_search_hits"], 3)
        self.assertEqual(snap["failure_digest"]["log_tail"], "boom")
        # events: append-only, untouched — same count, same tail hash
        self.assertEqual(self.k.wconn.execute(
            "SELECT count(*) FROM events").fetchone()[0], events_before)
        self.assertEqual(self.k.wconn.execute(
            "SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()[0], tail_before)

    def test_a_recent_run_is_never_archived(self):
        from holon.integrity import gc
        _w, _t, rid = _claimed_run(self.k, self.workdir, self.hod)
        self.k.wconn.execute("UPDATE runs SET telemetry=? WHERE id=?",
                             (json.dumps({"context_chars": 1}), rid))
        self.k.config["gc"] = {"archive_run_detail_after_d": 14}
        p = gc.plan(self.k)
        self.assertEqual(p["run_details"]["rows"], 0)
        gc.apply(self.k, p, force=True)
        self.assertIsNotNone(self.k.work.get_run(rid)["telemetry"])

    def test_window_zero_keeps_everything(self):
        from holon.integrity import gc
        rid = self._old_run_with_detail()
        self.k.config["gc"] = {"archive_run_detail_after_d": 0}
        p = gc.plan(self.k)
        self.assertEqual(p["run_details"]["rows"], 0)
        self.assertEqual(p["run_details"]["days"], 0)


class WebConsoleObservabilityPanes(unittest.TestCase):
    """The new panes are registered reads; `trace` cannot be option-injected."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                               / "adapters" / "web"))
        import holon_web
        cls.web = holon_web

    def test_the_observability_panes_are_registered(self):
        reads = self.web._default_reads()
        for pane in ("runtime", "tick", "notify", "pool", "evolution", "runs", "trace"):
            self.assertIn(pane, reads, f"pane {pane} missing")
            self.assertIn(pane, self.web.READS)

    def test_trace_pane_refuses_a_non_id(self):
        out = self.web._needs("trace?id=--evil")
        self.assertIn("error", out)
        out = self.web._needs("trace?id=")
        self.assertIn("error", out)

    def test_query_string_reaches_only_the_named_pane(self):
        # `trace` is the only pane taking a query; a qs on another name still resolves it
        self.assertEqual(self.web._needs("nosuchpane?id=x"), [])
