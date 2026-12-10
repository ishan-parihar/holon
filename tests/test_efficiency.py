"""Task 4: proactive efficiency & adaptive-cadence self-upgrade — zero-mock tests.

Four claims, each against the real Kernel on a scratch instance:
  (a) a healthy recurring schedule whose recent done instances cost multiples of its own
      baseline opens a bounded `efficiency-optimize` task — capped per cycle, deduped while open;
  (b) `idle_runs` consecutive zero-delta firings raise `schedules.backoff` (and `take_due`
      actually skips windows), and the first instance that writes anything restores cadence;
  (c) the `[cadence] graduate_sweep_every_h` pass feeds `merge-audit list` without merging and
      without rewriting a decided row on the next sweep;
  (d) a verified skill change whose after-window runs regress reverts its files, mints a new
      playbook version where one exists, quarantines the artifact, and cools down — while a
      healthy upgrade is kept.
"""

import json
import unittest
from datetime import datetime, timedelta, timezone

from holon.core.db import now
from holon.execution import efficiency
from tests.helpers import KernelCase


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class Efficiency(KernelCase):
    """Fixture: an approved recurring plan + armed schedule, then fabricated firings."""

    def _recurring(self, title="Digest", cron="0 9 * * *"):
        w = self.add(title, dept="eng", task_class="digest")
        approval = self.plan(w, writes=[], assignee=self.dev1, lane="script", command="true")
        plan_id = self.k.work.needs(approval["id"])[0]
        self.k.approve(approval["id"], note="ok", recurring=True)
        return self.k.schedules.add("recurring", cron, template_id=plan_id), plan_id

    def _instance(self, plan_id, *, status="done", tokens=0, writes=(), when=None,
                  run_status="succeeded", attempt=1):
        """One firing of the recurring plan, with an execute stage, an output and a run."""
        w = self.k.work.instantiate_recurring(plan_id, label=(when or "t")[:16])
        if status != w["status"]:
            self.k.wconn.execute("UPDATE tasks SET status=? WHERE id=?", (status, w["id"]))
        if when:
            self.k.wconn.execute("UPDATE tasks SET created_at=? WHERE id=?", (when, w["id"]))
        stage = self.k.work._add_stage(w, "execute", [])
        ts = when or now()
        self.k.wconn.execute(
            "INSERT INTO outputs (id, task_id, kind, body, summary, documentation, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (f"out_{w['id']}", stage["id"], "execute",
             json.dumps({"outcome": "success", "writes": list(writes), "summary": "s"}),
             "s", "d", ts))
        rid = f"run_{w['id']}"
        self.k.wconn.execute(
            "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at, "
            "tokens_in, tokens_out, attempt) VALUES (?,?,?,?,?,?,?,?,?)",
            (rid, stage["id"], "execute", run_status, ts, ts, tokens, 0, attempt))
        self.k.wconn.commit()
        return w

    def _eff_cfg(self, **kw):
        self.k.config.setdefault("efficiency", {}).update(kw)

    def _record(self, name="brief-x", prev="OLD CONTENT\n"):
        slug = "eng"
        p = self.k.skills.instance / f"@{slug}" / name / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("NEW CONTENT\n")
        work = self.add("Refine skill: x", dept="eng", task_class="skill-refinement")
        efficiency.record_upgrade(
            self.k, work, slug,
            [{"skill": name, "file": "SKILL.md", "why": "test"}],
            {p: prev}, {})
        # age the record past upgrade_measure_h so the judge runs this audit
        upgrades = json.loads(self.k.wconn.execute(
            "SELECT value FROM settings WHERE key='eff_upgrades'").fetchone()[0])
        old = _iso(datetime.now(timezone.utc) - timedelta(hours=30))
        for u in upgrades:
            u["at"] = old
        self.k.wconn.execute("UPDATE settings SET value=? WHERE key='eff_upgrades'",
                             (json.dumps(upgrades),))
        self.k.wconn.commit()
        return p

    def _skill_runs(self, name, dept_id, *, status, tokens, started, attempt=1,
                    failure_class=None, driver=None):
        starts = started if isinstance(started, list) else [started] * len(status)
        classes = failure_class if isinstance(failure_class, list) else [failure_class] * len(status)
        drivers = driver if isinstance(driver, list) else [driver] * len(status)
        self._skill_run_seq = getattr(self, "_skill_run_seq", 0) + 1
        for i, (st, tk) in enumerate(zip(status, tokens)):
            ts = starts[i]
            ts = ts if isinstance(ts, str) else _iso(ts)
            rid = f"{name}_{st}_{i}_{ts[:10]}_{i}_{self._skill_run_seq}"
            w = self.add(f"w-{rid}", dept="eng")
            stage = self.k.work._add_stage(w, "execute", [])
            self.k.wconn.execute(
                "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at, "
                "tokens_in, tokens_out, attempt, failure_class, driver) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (rid, stage["id"], "execute", st, ts, ts, tk, 0, attempt,
                 classes[i], drivers[i]))
            self.k.wconn.execute(
                "INSERT OR IGNORE INTO run_skills (run_id, skill, dept) VALUES (?,?,?)",
                (rid, name, dept_id))
        self.k.wconn.commit()


class TokenOutliers(Efficiency):

    def test_a_cost_outlier_opens_one_bounded_optimization_task(self):
        s, plan_id = self._recurring()
        self._eff_cfg(token_recent_runs=2, token_baseline_runs=3, token_outlier_mult=2.0)
        base = datetime(2026, 12, 1, tzinfo=timezone.utc)
        # three cheap baseline firings, then two expensive recent ones
        for i in range(3):
            self._instance(plan_id, tokens=100, when=_iso(base + timedelta(days=i)))
        for i in range(2):
            self._instance(plan_id, tokens=500, when=_iso(base + timedelta(days=10 + i)))
        rep = efficiency.audit(self.k)
        self.assertEqual(len(rep["outliers"]), 1, rep)
        work = self.k.work.get(rep["outliers"][0]["work"])
        self.assertEqual(work["task_class"], "efficiency-optimize")
        self.assertEqual(work["source"], "kernel")
        # a second audit does not stack another copy while the first is still open
        rep2 = efficiency.audit(self.k)
        self.assertEqual(rep2["outliers"], [], rep2)

    def test_the_cycle_cap_bounds_what_the_optimizer_may_spend(self):
        s1, p1 = self._recurring("One")
        s2, p2 = self._recurring("Two", cron="0 10 * * *")   # distinct clock: same cron+command is a refused duplicate
        self._eff_cfg(token_recent_runs=1, token_baseline_runs=2,
                      token_outlier_mult=1.5, max_tasks_per_cycle=1)
        base = datetime(2026, 12, 1, tzinfo=timezone.utc)
        for plan_id in (p1, p2):
            self._instance(plan_id, tokens=100, when=_iso(base))
            self._instance(plan_id, tokens=100, when=_iso(base + timedelta(days=1)))
            self._instance(plan_id, tokens=900, when=_iso(base + timedelta(days=2)))
        rep = efficiency.audit(self.k)
        self.assertEqual(len(rep["outliers"]), 1, rep)

    def test_a_schedule_inside_its_baseline_opens_nothing(self):
        s, plan_id = self._recurring()
        self._eff_cfg(token_recent_runs=2, token_baseline_runs=3, token_outlier_mult=2.0)
        base = datetime(2026, 12, 1, tzinfo=timezone.utc)
        for i in range(5):
            self._instance(plan_id, tokens=100 + i * 10,
                           when=_iso(base + timedelta(days=i)))
        rep = efficiency.audit(self.k)
        self.assertEqual(rep["outliers"], [], rep)


class IdleBackoff(Efficiency):

    def test_zero_delta_firings_back_off_and_work_restores_cadence(self):
        s, plan_id = self._recurring(cron="0 * * * *")
        self._eff_cfg(idle_runs=2, backoff_step=1, backoff_max=12)
        base = datetime(2026, 12, 1, tzinfo=timezone.utc)
        # two clean firings that wrote nothing
        self._instance(plan_id, writes=(), when=_iso(base))
        self._instance(plan_id, writes=(), when=_iso(base + timedelta(hours=1)))
        rep = efficiency.audit(self.k)
        self.assertEqual(rep["idle"], [{"schedule": s["id"], "backoff": 1, "idle": True}], rep)
        self.assertEqual(self.k.schedules.get(s["id"])["backoff"], 1)
        # take_due honours the skip: armed now, the next fire is two windows out, not one
        at = datetime(2026, 12, 2, 0, 0, tzinfo=timezone.utc)
        self.k.wconn.execute("UPDATE schedules SET next_run_at=? WHERE id=?",
                             (_iso(at - timedelta(hours=1)), s["id"]))
        due = self.k.schedules.take_due(at)
        self.assertEqual([d["id"] for d in due], [s["id"]])
        nxt = datetime.fromisoformat(self.k.schedules.get(s["id"])["next_run_at"].replace("Z", "+00:00"))
        self.assertEqual(nxt, at + timedelta(hours=2), nxt)  # hourly cron, backoff 1 -> every 2h
        # real work arrives: the next audit restores the authored cadence
        self._instance(plan_id, writes=["report.txt"], when=_iso(base + timedelta(hours=3)))
        rep2 = efficiency.audit(self.k)
        self.assertEqual(rep2["idle"], [{"schedule": s["id"], "backoff": 0, "restored": True}], rep2)
        self.assertEqual(self.k.schedules.get(s["id"])["backoff"], 0)

    def test_backoff_is_capped_and_a_failure_is_not_idle_evidence(self):
        s, plan_id = self._recurring()
        self._eff_cfg(idle_runs=2, backoff_step=5, backoff_max=3)
        base = datetime(2026, 12, 1, tzinfo=timezone.utc)
        for i in range(2):
            self._instance(plan_id, writes=(), when=_iso(base + timedelta(hours=i)))
        efficiency.audit(self.k)
        self.assertEqual(self.k.schedules.get(s["id"])["backoff"], 3)  # capped at max, not 5
        # a failed firing is the breaker's story: the audit neither backs off nor restores
        s2, p2 = self._recurring("Other", cron="30 * * * *")
        self._instance(p2, status="failed", writes=(), when=_iso(base))
        self._instance(p2, writes=(), when=_iso(base + timedelta(hours=1)))
        rep = efficiency.audit(self.k)
        self.assertNotIn(s2["id"], [r["schedule"] for r in rep["idle"]], rep)
        self.assertEqual(self.k.schedules.get(s2["id"])["backoff"], 0)


class GraduateSweep(Efficiency):

    def _seed_candidate(self):
        # the admission bar ([governance] graduate_min_reuse=2): a skill must be proven in
        # two department layers, or run >= graduate_recurring_runs times, before it queues
        for dept in ("ops", "eng"):
            skill = self.home.root / "skills" / f"@{dept}" / "release-checklist"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("---\nname: release-checklist\n---\n\nRun it.\n")
        for i in range(3):
            rid = f"grad_run_{i}"
            self.k.wconn.execute(
                "INSERT OR IGNORE INTO run_skills (run_id, skill, dept) VALUES (?,?,?)",
                (rid, "release-checklist", "ops"))
        self.k.wconn.commit()

    def test_the_sweep_feeds_merge_audit_and_never_rewrites_a_decision(self):
        from holon.execution import workspace
        self._seed_candidate()
        rep = efficiency.graduate_sweep(self.k)
        self.assertTrue(rep["queued"], rep)
        pending = workspace.list_merge_audits(self.home.runtime_dir, status="pending")
        grad = [i for i in pending if i.get("kind") == "graduation"]
        self.assertEqual(len(grad), 1, pending)
        self.assertEqual(grad[0]["branch"], "graduate/skill/release-checklist")
        # decide it, then sweep again: the decided row must NOT be rewritten to pending
        workspace.decide_merge_audit(self.home.runtime_dir, grad[0]["id"],
                                     approve=False, actor="test", note="no")
        rep2 = efficiency.graduate_sweep(self.k)
        self.assertEqual(rep2["queued"], [], rep2)
        self.assertEqual(rep2["already_queued"], 1, rep2)
        after = [i for i in workspace.list_merge_audits(self.home.runtime_dir)
                 if i.get("kind") == "graduation"]
        self.assertEqual(after[0]["status"], "rejected", after)

    def test_the_cadence_loop_runs_the_sweep_on_its_stamp(self):
        self._seed_candidate()
        self.k.config["cadence"]["graduate_sweep_every_h"] = 0.0001  # ~0.36s: effectively due
        out = self.k._efficiency_audit()
        self.assertTrue(any("graduate" in o for o in out), out)
        # stamped now: an immediate second pass is a settings read, not a rescan
        out2 = self.k._efficiency_audit()
        self.assertFalse(any("graduate" in o for o in out2), out2)


class UpgradeGuard(Efficiency):
    """A verified skill change is recorded, judged, and reverted when it regresses."""

    def test_a_regressed_upgrade_reverts_quarantines_and_cools_down(self):
        self._eff_cfg(upgrade_measure_h=24, upgrade_window_h=72, upgrade_min_runs=3,
                      fail_rate_slack=0.10, token_cost_mult=1.5, quarantine_h=72)
        p = self._record()
        dept_id = self.k.org.dept("eng")["id"]
        nowdt = datetime.now(timezone.utc)
        at = nowdt - timedelta(hours=30)
        # before: healthy; after: every run fails at 3x the tokens
        self._skill_runs("brief-x", dept_id, status=["succeeded"] * 3,
                         tokens=[100, 100, 100], started=[at - timedelta(hours=h) for h in (60, 50, 40)])
        self._skill_runs("brief-x", dept_id, status=["failed"] * 3,
                         tokens=[300, 300, 300], started=[nowdt - timedelta(hours=h) for h in (20, 10, 5)])
        rep = efficiency.audit(self.k)
        self.assertEqual(len(rep["upgrades"]), 1, rep)
        self.assertEqual(rep["upgrades"][0]["verdict"], "reverted", rep)
        self.assertEqual(p.read_text(), "OLD CONTENT\n")
        self.assertTrue(efficiency._quarantined(self.k, "eng", "brief-x"))
        # the refinement loops skip a quarantined artifact
        self.assertTrue(self.k._efficiency_quarantined("eng", "brief-x"))
        self.assertFalse(self.k._efficiency_quarantined("eng", "other-skill"))

    def test_a_healthy_upgrade_is_kept(self):
        self._eff_cfg(upgrade_measure_h=24, upgrade_window_h=72, upgrade_min_runs=3,
                      fail_rate_slack=0.10, token_cost_mult=1.5)
        p = self._record()
        dept_id = self.k.org.dept("eng")["id"]
        nowdt = datetime.now(timezone.utc)
        at = nowdt - timedelta(hours=30)
        self._skill_runs("brief-x", dept_id, status=["succeeded"] * 3,
                         tokens=[100, 100, 100], started=[at - timedelta(hours=h) for h in (60, 50, 40)])
        self._skill_runs("brief-x", dept_id, status=["succeeded"] * 3,
                         tokens=[110, 105, 115], started=[nowdt - timedelta(hours=h) for h in (20, 10, 5)])
        rep = efficiency.audit(self.k)
        self.assertEqual(len(rep["upgrades"]), 1, rep)
        self.assertEqual(rep["upgrades"][0]["verdict"], "kept", rep)
        self.assertEqual(p.read_text(), "NEW CONTENT\n")
        self.assertFalse(efficiency._quarantined(self.k, "eng", "brief-x"))

    def test_an_upgrade_too_young_to_judge_waits(self):
        self._eff_cfg(upgrade_measure_h=24)
        slug = "eng"
        p = self.k.skills.instance / f"@{slug}" / "brief-y" / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("NEW\n")
        work = self.add("Refine skill: y", dept="eng", task_class="skill-refinement")
        efficiency.record_upgrade(self.k, work, slug,
                                  [{"skill": "brief-y", "file": "SKILL.md", "why": "t"}],
                                  {p: "OLD\n"}, {})
        rep = efficiency.audit(self.k)
        self.assertEqual(rep["upgrades"], [], rep)  # recorded, not yet judged
        upgrades = json.loads(self.k.wconn.execute(
            "SELECT value FROM settings WHERE key='eff_upgrades'").fetchone()[0])
        self.assertFalse(upgrades[0]["judged"])


class UpgradeGuardInsulation(Efficiency):
    """Hardening wave A: provider outages and token-blind drivers must not convict an
    upgrade. Measured live 2026-12-09: `rate_limit`+`provider_error` were 278 of the
    estate's recent failures, and jcode's cumulative session tokens (~510k avg vs ~219k
    per-run) would dominate every cost comparison."""

    def test_a_provider_outage_does_not_revert_a_healthy_upgrade(self):
        """Every 'after' run died on rate_limit/provider_error — the artifact is
        unmeasured, not regressed: verdict must not be `reverted`."""
        self._eff_cfg(upgrade_measure_h=24, upgrade_window_h=72, upgrade_min_runs=3,
                      fail_rate_slack=0.10, token_cost_mult=1.5, quarantine_h=72)
        p = self._record()
        dept_id = self.k.org.dept("eng")["id"]
        nowdt = datetime.now(timezone.utc)
        at = nowdt - timedelta(hours=30)
        self._skill_runs("brief-x", dept_id, status=["succeeded"] * 3,
                         tokens=[100, 100, 100],
                         started=[at - timedelta(hours=h) for h in (60, 50, 40)])
        # the whole after-window is a provider outage: throttled and mid-stream errors
        self._skill_runs("brief-x", dept_id,
                         status=["failed"] * 6,
                         tokens=[9000, 9000, 9000, 9000, 9000, 9000],
                         failure_class=["rate_limit", "provider_error"] * 3,
                         started=[nowdt - timedelta(hours=h) for h in (20, 15, 10, 8, 5, 2)])
        rep = efficiency.audit(self.k)
        verdicts = [u.get("verdict") for u in rep["upgrades"]]
        self.assertNotIn("reverted", verdicts,
                         f"transient provider failures must not convict the upgrade: {rep}")
        self.assertEqual(p.read_text(), "NEW CONTENT\n")
        self.assertFalse(efficiency._quarantined(self.k, "eng", "brief-x"))

    def test_cumulative_token_driver_does_not_skew_the_cost_verdict(self):
        """A driver that declares `tokens_cumulative` reports session totals; counting
        them would fake a 30x cost regression. Token-blind drivers still count for
        failure rate, never for tokens."""
        from types import SimpleNamespace
        from holon.execution import failure
        failure.bind_drivers({"cumdrv": SimpleNamespace(
            journal_ledger=False, tokens_cumulative=True)})
        self.addCleanup(failure.bind_drivers, None)
        self._eff_cfg(upgrade_measure_h=24, upgrade_window_h=72, upgrade_min_runs=3,
                      fail_rate_slack=0.10, token_cost_mult=1.5)
        p = self._record()
        dept_id = self.k.org.dept("eng")["id"]
        nowdt = datetime.now(timezone.utc)
        at = nowdt - timedelta(hours=30)
        self._skill_runs("brief-x", dept_id, status=["succeeded"] * 3,
                         tokens=[100, 100, 100], driver="deepseek-harness",
                         started=[at - timedelta(hours=h) for h in (60, 50, 40)])
        # after: same work on the cumulative driver with absurd session totals — must NOT
        # read as a token regression (and the runs still succeed, so no failure regression)
        self._skill_runs("brief-x", dept_id, status=["succeeded"] * 3,
                         tokens=[2_900_000, 2_500_000, 2_700_000], driver="cumdrv",
                         started=[nowdt - timedelta(hours=h) for h in (20, 10, 5)])
        rep = efficiency.audit(self.k)
        self.assertEqual([u.get("verdict") for u in rep["upgrades"]], ["kept"], rep)
        self.assertEqual(p.read_text(), "NEW CONTENT\n")


class TelemetryRefinements(Efficiency):
    """`runs.telemetry` -> bounded refinement proposals (hardening wave A §3.1)."""

    def _telemetry_runs(self, dept_id, teles, when=None):
        ts = when or now()
        for i, tel in enumerate(teles):
            rid = f"tel_{dept_id}_{i}_{ts[:16]}"
            w = self.add(f"w-{rid}", dept="eng")
            stage = self.k.work._add_stage(w, "execute", [])
            self.k.wconn.execute(
                "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at, telemetry) "
                "VALUES (?,?,?,?,?,?,?)",
                (rid, stage["id"], "execute", "succeeded", ts, ts, json.dumps(tel)))
        self.k.wconn.commit()

    def test_chronic_kb_starvation_and_guard_friction_open_refinements(self):
        self._eff_cfg(max_tasks_per_cycle=4, telemetry_min_runs=3)
        dept_id = self.k.org.dept("eng")["id"]
        tel = {"truncated_sections": ["Knowledge hits (genome ask --index)"],
               "kb_search_calls": 1, "kb_search_hits": 0,
               "guard_blocks": 4,
               "guard_block_top": [{"reason": "observe posture refused write", "count": 4}]}
        self._telemetry_runs(dept_id, [tel] * 4)
        rep = efficiency.audit(self.k)
        kinds = {t["signal"] for t in rep["telemetry"]}
        self.assertIn("knowledge-starved", kinds, rep)
        self.assertIn("kb-search-empty", kinds, rep)
        self.assertIn("guard-friction", kinds, rep)
        titles = [t["title"] for t in self.k.wconn.execute(
            "SELECT title FROM tasks WHERE requested_by='kernel:telemetry'")]
        self.assertTrue(any("Telemetry refinement" in t for t in titles), titles)

    def test_healthy_telemetry_opens_nothing(self):
        self._eff_cfg(max_tasks_per_cycle=2, telemetry_min_runs=3)
        dept_id = self.k.org.dept("eng")["id"]
        tel = {"truncated_sections": [], "kb_search_calls": 1, "kb_search_hits": 4,
               "guard_blocks": 0}
        self._telemetry_runs(dept_id, [tel] * 4)
        rep = efficiency.audit(self.k)
        self.assertEqual(rep["telemetry"], [])


class StagnationFailureLeg(KernelCase):
    """`_dept_stagnation`'s second input: a department that mostly FAILS is stagnant
    even when a stray run verifies (hardening wave A §3.1)."""

    config = "[dept.eng]\nobjectives = [\"ship verified work\"]\n"

    def _dept_runs(self, dept_id, statuses):
        ts = now()
        for i, st in enumerate(statuses):
            rid = f"stag_{i}"
            w = self.add(f"w-{rid}", dept="eng")
            stage = self.k.work._add_stage(w, "execute", [])
            self.k.wconn.execute(
                "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at) "
                "VALUES (?,?,?,?,?,?)", (rid, stage["id"], "execute", st, ts, ts))
        self.k.wconn.commit()

    def test_a_mostly_failing_department_surfaces_as_stagnant(self):
        dept_id = self.k.org.dept("eng")["id"]
        # 6 of 7 runs dead — above the 0.6 default failure leg
        self._dept_runs(dept_id, ["failed"] * 6 + ["succeeded"])
        # recurring firings inside the window: requested_by='recurring:...' rows
        for i in range(3):
            self.add(f"recurring fire {i}", dept="eng", intent="i",
                     requested_by="recurring:tpl_x")
        rep = efficiency.stagnation_scan(self.k)
        hit = [s for s in rep["stagnant"] if s["dept"] == "eng"]
        self.assertTrue(hit, f"a 6/7-failure department must surface: {rep}")
        self.assertIn("failure-bound", hit[0]["kind"])

    def test_a_healthy_department_is_not_stagnant(self):
        dept_id = self.k.org.dept("eng")["id"]
        self._dept_runs(dept_id, ["succeeded"] * 7)
        rep = efficiency.stagnation_scan(self.k)
        self.assertEqual([s for s in rep["stagnant"] if s["dept"] == "eng"], [])


if __name__ == "__main__":
    unittest.main()
