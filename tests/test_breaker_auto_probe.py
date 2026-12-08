"""The unbound gate's bounded auto-probe: a NULL `check_id` is a budget, not a dead end.

Guards for the 2026-12-08 final-polish wave. THE DEFECT: a gate opened by a failure whose class
the Chair never bound in `[breaker] class_checks` carries `check_id IS NULL`, and `enter_probing`
refuses to open a gate that names no repair -- correctly. The consequence measured live was 129
gated rows holding claimable work, every one releasable only by a per-subject
`holon lifecycle release`, for faults that were transient. The fix is `Breaker.auto_probe_unbound`
plus the heartbeat wiring in `kernel_dispatch`: each unbound gate gets at most
`[breaker] unbound_probe_max` automatic probes, each after `unbound_probe_after_s` of cooldown, and
a subject that spends the budget stays gated for the Chair.

Zero-mock: these tests run the real `Breaker` against the real migrations.
"""

from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path

from holon.core import vocab
from holon.execution import breaker

ROOT = Path(__file__).resolve().parents[1] / "holon" / "migrations" / "work"


def db() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    for name in ("0037_automation_gates.sql", "0043_gate_auto_probes.sql"):
        c.executescript((ROOT / name).read_text())
    return c


def gate_row(c, subject="template:t1", stage="execute"):
    return c.execute(
        "SELECT state, check_id, auto_probes, probe_at, gated_at, note FROM automation_gates "
        "WHERE subject_key=? AND stage=?", (subject, stage)).fetchone()


class AutoProbeCase(unittest.TestCase):
    def setUp(self):
        self.conn = db()
        self.b = breaker.Breaker(self.conn)

    def tearDown(self):
        self.conn.close()

    def _unbound_gate(self, subject="template:t1", stage="execute"):
        # an `agent`-class failure below threshold stays a streak; three of them gate it, with no
        # check bound -- exactly the NULL check_id population measured live.
        for _ in range(vocab.BREAKER_THRESHOLDS["agent"]):
            self.b.record_failure(subject, stage, "agent")
        self.assertIsNone(gate_row(self.conn, subject, stage)["check_id"])
        return subject

    def _age(self, subject="template:t1", stage="execute", seconds=4000):
        # backdate gated_at past any cooldown under test
        self.conn.execute(
            "UPDATE automation_gates SET gated_at=datetime('now', ?) WHERE subject_key=? AND stage=?",
            (f"-{int(seconds)} seconds", subject, stage))
        self.conn.commit()

    # ── the release itself ──────────────────────────────────────────────────────
    def test_an_unbound_gate_past_cooldown_is_released_to_one_probe(self):
        s = self._unbound_gate()
        self._age(s)
        self.assertEqual(self.b.auto_probe_unbound(after_s=900), [s])
        row = gate_row(self.conn, s)
        self.assertEqual(row["state"], "probing")
        self.assertEqual(row["auto_probes"], 1)
        self.assertIsNotNone(row["probe_at"])
        self.assertIn("auto-probe 1", row["note"] or "")

    def test_a_gate_inside_its_cooldown_is_not_touched(self):
        s = self._unbound_gate()  # gated_at = now, inside any positive cooldown
        self.assertEqual(self.b.auto_probe_unbound(after_s=900), [])
        self.assertEqual(gate_row(self.conn, s)["state"], "gated")
        self.assertEqual(gate_row(self.conn, s)["auto_probes"], 0)

    def test_a_bound_gate_is_never_auto_probed(self):
        # a bound gate re-arms on its check passing; probing it without the check would be the
        # clock-ladder the breaker exists to refuse.
        for _ in range(vocab.BREAKER_THRESHOLDS["agent"]):
            self.b.record_failure("template:t9", "execute", "agent", check_id="unit.down")
        self._age("template:t9")
        self.assertEqual(self.b.auto_probe_unbound(after_s=900), [])
        self.assertEqual(gate_row(self.conn, "template:t9")["state"], "gated")

    def test_the_probe_budget_is_finite(self):
        s = self._unbound_gate()
        self._age(s)
        # spend the whole budget: probe -> fail -> age -> probe -> fail -> age -> probe
        for expected in (1, 2, 3):
            self.assertEqual(self.b.auto_probe_unbound(after_s=900, max_probes=3), [s])
            self.b.record_probe_failure(s, "execute")   # the probe ran and failed: re-lock
            self.assertEqual(gate_row(self.conn, s)["state"], "gated")
            self.assertEqual(gate_row(self.conn, s)["auto_probes"], expected)
            self._age(s)
        # budget spent: the next sweep leaves it gated for the Chair
        self.assertEqual(self.b.auto_probe_unbound(after_s=900, max_probes=3), [])
        self.assertEqual(gate_row(self.conn, s)["state"], "gated")
        self.assertEqual(gate_row(self.conn, s)["auto_probes"], 3)

    def test_a_successful_probe_clears_the_gate_and_the_budget_resets_with_the_row(self):
        s = self._unbound_gate()
        self._age(s)
        self.b.auto_probe_unbound(after_s=900)
        self.b.record_success(s, "execute")
        self.assertIsNone(gate_row(self.conn, s))
        # a LATER failure opens a fresh gate with a fresh budget -- the budget belongs to the
        # incident, not to the subject forever.
        for _ in range(vocab.BREAKER_THRESHOLDS["agent"]):
            self.b.record_failure(s, "execute", "agent")
        self._age(s)
        self.assertEqual(self.b.auto_probe_unbound(after_s=900), [s])
        self.assertEqual(gate_row(self.conn, s)["auto_probes"], 1)

    def test_a_probe_that_never_runs_still_spent_budget(self):
        # the probe grant is the spend: a wedged subject must not re-arm every cooldown forever.
        s = self._unbound_gate()
        self._age(s)
        self.b.auto_probe_unbound(after_s=900, max_probes=1)
        # probe_at is fresh -> revert_stale_probes has not fired yet; age it, then revert.
        self.conn.execute(
            "UPDATE automation_gates SET probe_at=datetime('now','-2 hours') "
            "WHERE subject_key=? AND stage=?", (s, "execute"))
        self.conn.commit()
        self.b.revert_stale_probes(900)
        row = gate_row(self.conn, s)
        self.assertEqual(row["state"], "gated")
        self.assertEqual(row["auto_probes"], 1)
        self._age(s)
        self.assertEqual(self.b.auto_probe_unbound(after_s=900, max_probes=1), [],
                         "the spent budget holds even though the probe never ran")

    def test_the_batch_bound_limits_one_sweep(self):
        for i in range(4):
            s = f"template:t{i}"
            for _ in range(vocab.BREAKER_THRESHOLDS["agent"]):
                self.b.record_failure(s, "execute", "agent")
            self._age(s)
        self.assertEqual(len(self.b.auto_probe_unbound(after_s=900, batch=2)), 2)
        gated = self.conn.execute(
            "SELECT count(*) FROM automation_gates WHERE state='gated'").fetchone()[0]
        self.assertEqual(gated, 2)

    def test_max_probes_zero_disables_the_sweep(self):
        s = self._unbound_gate()
        self._age(s)
        self.assertEqual(self.b.auto_probe_unbound(after_s=900, max_probes=0), [])
        self.assertEqual(gate_row(self.conn, s)["state"], "gated")

    def test_retrying_streaks_are_not_gates_and_are_untouched(self):
        # below threshold the row is `retrying`: it holds nothing and the sweep must not probe it.
        self.b.record_failure("template:t5", "execute", "agent")
        self.assertEqual(self.b.auto_probe_unbound(after_s=0), [])
        row = gate_row(self.conn, "template:t5")
        self.assertEqual(row["state"], "retrying")


class WiringCase(unittest.TestCase):
    """The sweep must actually run on the heartbeat, and be configurable."""

    def test_the_tick_calls_auto_probe_unbound_with_config(self):
        import inspect
        from holon.execution import kernel_dispatch
        src = inspect.getsource(kernel_dispatch)
        self.assertIn("auto_probe_unbound", src,
                      "the heartbeat must run the unbound-gate sweep")
        self.assertIn("unbound_probe_max", src)
        self.assertIn("unbound_probe_after_s", src)

    def test_the_config_defaults_are_declared(self):
        from holon.execution import kernel_lib
        cfg = kernel_lib.DEFAULT_CONFIG["breaker"]
        self.assertEqual(cfg["unbound_probe_after_s"], 900)
        self.assertEqual(cfg["unbound_probe_max"], 3)
        self.assertEqual(cfg["unbound_probe_batch"], 10)


if __name__ == "__main__":
    unittest.main()
