"""The doctor's smoke arm: a retired check is reported as retired, not as a failing one."""

from tests.helpers import KernelCase


class ARetiredCheckIsNotAFailingOne(KernelCase):
    """`run_smoke` marks a retired check `ok=None, retired=True`; doctor read `None` as a failure.

    The printer was fixed in `4904c03` -- "the old line tested `if r['ok']` -- so None read as
    falsy, printed `warn` or `FAIL`, and counted in `bad`". Doctor's smoke arm carries the SAME
    line and was never touched, which is this session's recurring shape: one arm wired, its
    sibling not.

    MEASURED LIVE 2026-11-26: the live config declares **8 retired checks** and doctor reported
    `smoke.critical` for one -- "failed (exit None) after 0s of a 30s budget" -- which is the
    retired arm's own output shape (`exit_code=None, seconds=0.0`). It is an ERROR, so it opens an
    incident and reaches the Chair on every tick, for a check the operator marked gone.
    """

    def _retired_fixture(self):
        self.k.config["smoke"] = {"every_min": 5, "dept": {"mine": {"checks": [
            {"name": "gone-on-purpose", "cmd": "false", "critical": True,
             "retired": True, "retired_reason": "its subject was deleted on 2026-11-12"},
            {"name": "a-real-fault", "cmd": "false", "critical": True,
             "reason": "a live check that is genuinely failing"},
        ]}}}

    def test_a_retired_check_is_not_a_critical_error(self):
        self._retired_fixture()
        from holon.integrity import doctor
        gone = [f for f in doctor.run(self.k)
                if f["check"] == "smoke.critical" and "gone-on-purpose" in f["message"]]
        self.assertEqual(gone, [], "a retired check must not report as a critical failure")

    def test_a_retired_check_is_still_reported_somewhere(self):
        """Silencing it would be the worse defect: the operator must still see 'N retired'."""
        self._retired_fixture()
        from holon.integrity import doctor
        rows = [f for f in doctor.run(self.k)
                if "retired" in f["check"].lower() or "gone-on-purpose" in f["message"]]
        self.assertTrue(rows, "a retired check is reported AS retired, not dropped")
        for f in rows:
            self.assertNotEqual(f["severity"], "error", "retired is not a fault")

    def test_a_live_failing_check_still_reports_as_critical(self):
        """The fix must not silence a real fault -- that is the defect the whole arm guards."""
        self._retired_fixture()
        from holon.integrity import doctor
        live = [f for f in doctor.run(self.k)
                if f["check"] == "smoke.critical" and "a-real-fault" in f["message"]]
        self.assertEqual(len(live), 1, "a live failing check is still a critical error")
        self.assertEqual(live[0]["severity"], "error")
