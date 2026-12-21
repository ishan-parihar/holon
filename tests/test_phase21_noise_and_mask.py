"""Phase 21 — `capabilities/memory` false alarm + the ×8 incident fan-out.

Three surgical fixes, one commit:

  * `capabilities/memory` is kernel/broker-only and deliberately sealed `---`:
    it holds `memory.db`, a `secrets()` file, so the isolation plan refuses
    recursive grants on it (`ISOLATION_REFUSED_SECRET_ROOT`). doctor's
    `_capability_reach` sweep used to page `isolation.reach` on the seal working
    as designed; `isolation.kernel_only_dirs` names the boundary and the sweep
    now reports it `info`/`intentional_kernel_only` — while a genuinely
    unreachable capability dir still reports `error`.

  * Instance-wide incident causes (`unit.failed`, `isolation.reach`,
    `budget_reconcile`, rubric lint) were minted once PER SHARD — 8 open immune
    rows for one host-level fact (measured live 2026-12-21). `_immune_repo`
    routes those records to `repo="holding"` so every shard's write dedupes
    into one row, and each shard's doctor reconcile closes its stale copies.

  * Housekeeping crashes and rubric findings now carry their sweep's `source`
    (`housekeeping`/`rubric`) and reconcile after a COMPLETE run, so a step or
    rule that goes clean resolves its own prior incident — `budget_reconcile`'s
    `ensure_schema_version` crash auto-closes on the next successful tick.
"""

import getpass
import sqlite3
import unittest
from pathlib import Path
from unittest import mock

from holon.execution import isolation
from holon.execution.service import Kernel
from tests.helpers import KernelCase

REPO = Path(__file__).resolve().parents[1]

CP_PIPELINE = (
    '[pipeline]\nresearch = "never"\nshape = "never"\nretro = "never"\n'
    '[healing]\ndoctor_every_min = 0\nbackup_every_h = 0\nlint_every_min = 30\n'
    'allow_unisolated_exec = true\n'
    '[control_plane]\nenabled = true\n'
)


def _incidents(db: Path, like: str) -> list[dict]:
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT repo, process_id, source, title, status, hit_count, resolved_reason "
            "FROM immune_incidents WHERE title LIKE ? ORDER BY repo", (like,))]
    finally:
        conn.close()


class ShardedCase(KernelCase):
    """A control-plane-enabled home plus on-demand shard Kernels sharing it."""

    pipeline = CP_PIPELINE

    def setUp(self):
        super().setUp()
        from holon.planes.runtime_wiring import install_plane_hooks, uninstall_plane_hooks
        install_plane_hooks()
        self.addCleanup(uninstall_plane_hooks)
        from holon.execution import plane_bridge as _pb
        self.telemetry = _pb.immune_db_path(self.home.root)
        self._shards: list[Kernel] = []

    def tearDown(self):
        for k in self._shards:
            try:
                k.close()
            except Exception:
                pass
        super().tearDown()

    def shard(self, sid: str) -> Kernel:
        db = self.tmp / f"work-{sid.replace(':', '_')}.db"
        k = Kernel(self.home, work_db_path=db, shard_id=sid)
        self._shards.append(k)
        return k


class InstanceWideDoctorRouting(ShardedCase):
    """`unit.failed` / `isolation.reach` are host-level facts: every shard sees
    the same one, so the ledger must hold ONE row — on `holding` — not eight."""

    def test_unit_failed_from_every_shard_is_one_holding_row(self):
        intent = "`holon doctor` reports a fault: unit x.service is failed"
        for sid in ("holding", "venture:a", "venture:b", "service:s"):
            self.shard(sid)._incident("Incident: doctor reports unit.failed",
                                     intent, source="doctor")
        rows = _incidents(self.telemetry, "%unit.failed%")
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0]["repo"], "holding")
        self.assertEqual(rows[0]["hit_count"], 4)

    def test_isolation_reach_from_every_shard_is_one_holding_row(self):
        intent = "`holon doctor` reports a fault: the agent user cannot x capabilities/x"
        for sid in ("holding", "venture:a", "venture:b"):
            self.shard(sid)._incident("Incident: doctor reports isolation.reach",
                                     intent, source="doctor")
        rows = _incidents(self.telemetry, "%isolation.reach%")
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0]["repo"], "holding")

    def test_venture_scoped_doctor_findings_stay_on_their_shard(self):
        self.shard("venture:a")._incident("Incident: doctor reports graph.stuck",
                                          "shard a graph is stuck", source="doctor")
        self.shard("venture:b")._incident("Incident: doctor reports graph.stuck",
                                          "shard b graph is stuck", source="doctor")
        rows = _incidents(self.telemetry, "%graph.stuck%")
        self.assertEqual({r["repo"] for r in rows}, {"venture:a", "venture:b"}, rows)


class HousekeepingRoutingAndResolve(ShardedCase):
    """`budget_reconcile` rides the same instance-wide route, and a clean run
    resolves its own crash row through the `housekeeping` sweep reconcile."""

    TITLE = "Incident: the budget_reconcile housekeeping step failed"

    def test_budget_reconcile_failure_is_one_holding_row(self):
        intent = "`budget_reconcile` raised SchemaBehind: ensure_schema_version"
        for sid in ("holding", "venture:a", "venture:b", "service:s"):
            self.shard(sid)._incident(self.TITLE, intent, source="housekeeping")
        rows = _incidents(self.telemetry, "%budget_reconcile%")
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0]["repo"], "holding")
        self.assertEqual(rows[0]["source"], "housekeeping")
        self.assertEqual(rows[0]["hit_count"], 4)

    def test_successful_run_resolves_the_prior_crash_row(self):
        intent = "`budget_reconcile` raised RuntimeError: boom"
        self.shard("venture:a")._incident(self.TITLE, intent, source="housekeeping")
        rows = _incidents(self.telemetry, "%budget_reconcile%")
        self.assertEqual(rows[0]["status"], "open")
        # The next tick's chain ran clean: nothing re-failed, so the sweep's
        # seen set is empty and reconcile closes the row `check_passed`.
        self.shard("holding")._reconcile_immune("housekeeping", set())
        rows = _incidents(self.telemetry, "%budget_reconcile%")
        self.assertEqual(rows[0]["status"], "resolved")
        self.assertEqual(rows[0]["resolved_reason"], "check_passed")

    def test_a_step_that_still_fails_stays_open(self):
        from holon.execution import plane_bridge as _pb
        title = "Incident: the sweep_leases housekeeping step failed"
        intent = "`sweep_leases` raised RuntimeError: still broken"
        venture = self.shard("venture:a")
        venture._incident(title, intent, source="housekeeping")
        seen = {_pb.kernel_incident_hash("venture:a", title, intent)}
        venture._reconcile_immune("housekeeping", seen)
        rows = _incidents(self.telemetry, "%sweep_leases%")
        self.assertEqual(rows[0]["status"], "open", "a re-failed step keeps its row")
        self.assertEqual(rows[0]["repo"], "venture:a",
                         "shard-scoped steps stay on their own shard")


class RubricRouting(ShardedCase):
    """`depth.section` and friends: one `holding` row per rule, ghost rows on
    venture repos resolved by the holding shard's complete lint sweep."""

    def setUp(self):
        super().setUp()
        # multi_repo layout so `_immune_repos` enumerates every shard repo.
        (self.home.root / "ventures" / "a").mkdir(parents=True)
        (self.home.root / "services" / "s").mkdir(parents=True)

    def _lint_findings(self):
        return [{"severity": "error", "rule": "depth.section",
                 "where": "skill lifeos-master",
                 "message": "a protocol skill needs '## Protocol'"}]

    def test_depth_section_is_one_holding_row_and_ghosts_resolve(self):
        # A legacy per-shard row, exactly as earlier shards minted it: kernel
        # source, venture repo. The retag migration moves it to `rubric`.
        legacy = self.shard("venture:a")
        legacy._incident("Incident: the rubric fails depth.section",
                         "1 finding(s) from `holon lint`, rule depth.section.\n"
                         "skill lifeos-master: a protocol skill needs '## Protocol'",
                         source="kernel")
        holding = self.shard("holding")
        with mock.patch("holon.integrity.lint.run", return_value=self._lint_findings()):
            out = holding._lint_health()
        self.assertTrue(out, "the failing rule must surface")
        rows = _incidents(self.telemetry, "%depth.section%")
        by_repo = {r["repo"]: r for r in rows}
        self.assertIn("holding", by_repo)
        self.assertEqual(by_repo["holding"]["status"], "open")
        self.assertEqual(by_repo["holding"]["source"], "rubric")
        self.assertIn("venture:a", by_repo)
        self.assertEqual(by_repo["venture:a"]["status"], "resolved",
                         "the holding sweep's reconcile closes the per-shard ghost")
        self.assertEqual(by_repo["venture:a"]["resolved_reason"], "check_passed")

    @staticmethod
    def _reset_lint_ts(k: Kernel) -> None:
        # `_lint_health` is cadence-gated on the `lint_ts` stamp; age it so the
        # next call counts as due.
        k.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('lint_ts', ?)",
                        ("2000-01-01T00:00:00.000000Z",))

    def test_a_rule_that_goes_clean_resolves_its_own_row(self):
        holding = self.shard("holding")
        with mock.patch("holon.integrity.lint.run", return_value=self._lint_findings()):
            holding._lint_health()
        rows = _incidents(self.telemetry, "%depth.section%")
        self.assertEqual(rows[0]["status"], "open")
        self._reset_lint_ts(holding)
        with mock.patch("holon.integrity.lint.run", return_value=[]):
            holding._lint_health()
        rows = _incidents(self.telemetry, "%depth.section%")
        self.assertEqual(rows[0]["status"], "resolved")
        self.assertEqual(rows[0]["resolved_reason"], "check_passed")


class KernelOnlyMemoryBoundary(KernelCase):
    """`capabilities/memory` holds `memory.db` — a `secrets()` file — so the
    plan refuses recursive grants on it and doctor's reach sweep must classify
    the seal `intentional_kernel_only`, not a broken `isolation.reach` error."""

    def setUp(self):
        super().setUp()
        cfg = self.home.config_file
        cfg.write_text(cfg.read_text() + f'\n[isolation]\nagent_user = "{getpass.getuser()}"\n')
        self.k.close()
        self.k = Kernel(self.home)
        # `connect(home.memory_db)` already created the store; touch is a no-op
        # then and guarantees `secrets()` sees it either way.
        self.k.home.memory_db.touch(exist_ok=True)

    def test_kernel_only_dirs_names_secret_parents(self):
        dirs = {p.resolve() for p in isolation.kernel_only_dirs(self.k)}
        self.assertIn(self.k.home.memory_db.parent.resolve(), dirs)
        plain = self.k.home.root / "capabilities" / "plain"
        plain.mkdir(parents=True, exist_ok=True)
        self.assertNotIn(plain.resolve(), dirs)

    def _reach_findings(self):
        from holon.integrity import doctor
        out = []

        def add(severity, check, message, **extra):
            out.append({"severity": severity, "check": check,
                        "message": message, **extra})

        doctor._capability_reach(self.k, add)
        return out

    def test_sealed_memory_dir_is_info_not_error_but_real_faults_still_fire(self):
        memdir = self.k.home.memory_db.parent
        decoy = self.k.home.root / "capabilities" / "plain"
        decoy.mkdir(parents=True, exist_ok=True)
        memdir.chmod(0o000)
        decoy.chmod(0o000)
        self.addCleanup(memdir.chmod, 0o755)
        self.addCleanup(decoy.chmod, 0o755)
        findings = self._reach_findings()
        errors = [f for f in findings
                  if f["severity"] == "error" and f["check"] == "isolation.reach"]
        self.assertTrue(any("plain" in f["message"] for f in errors),
                        f"a genuinely unreachable capability dir must still error: {errors}")
        self.assertFalse(any("memory" in f["message"] for f in errors),
                         f"the sealed secret boundary must not error: {errors}")
        infos = [f for f in findings if "intentional_kernel_only" in f["message"]]
        self.assertTrue(infos, "the seal is classified, not silent")
        self.assertTrue(all(f["severity"] == "info" for f in infos), infos)

    def test_probe_unreadable_memory_dir_is_info_but_real_fault_errors(self):
        """The runner probe's `unreadable` list is the emitter the live
        instance actually paged on: `_isolation` must apply the same
        `kernel_only_dirs` classification `_capability_reach` does."""
        from holon.integrity import doctor
        memdir = self.k.home.memory_db.parent
        decoy = self.k.home.root / "var" / "needs-read"
        decoy.mkdir(parents=True, exist_ok=True)
        probe_result = {
            "user": getpass.getuser(), "error": "",
            "readable_secrets": [], "unwritable": [],
            "unreadable": [str(memdir), str(decoy)],
        }
        out = []

        def add(severity, check, message, **extra):
            out.append({"severity": severity, "check": check,
                        "message": message, **extra})

        with mock.patch.object(isolation, "probe", return_value=probe_result):
            doctor._isolation(self.k, add)
        reach = [f for f in out if f["check"] == "isolation.reach"]
        self.assertTrue(any(f["severity"] == "info" and "intentional_kernel_only" in f["message"]
                            and "memory" in f["message"] for f in reach),
                        f"sealed memory dir must downgrade to info: {reach}")
        self.assertTrue(any(f["severity"] == "error" and "needs-read" in f["message"]
                            for f in reach),
                        f"a genuinely unreadable path must still error: {reach}")
        self.assertFalse(any(f["severity"] == "error" and "memory" in f["message"]
                             for f in reach), reach)


if __name__ == "__main__":
    unittest.main()
