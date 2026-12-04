"""Tests for Slice 2: cumulative budget reservations and provider/credential circuits."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from holon.capabilities.decisions import Decider
from tests.helpers import KernelCase


class ProviderCircuitAndRateLimitTests(unittest.TestCase):
    def test_circuit_opens_on_retryable_failures_skips_auth_errors_and_recovers_via_half_open(self):
        from holon.core import circuit

        now_val = [100.0]
        cb = circuit.ProviderCircuit(threshold=2, cooldown_s=30.0, clock=lambda: now_val[0])
        k = circuit.circuit_key("https://api.example/v1", "m1", api_key="secret-a")
        k_other = circuit.circuit_key("https://api.example/v1", "m1", api_key="secret-b")

        # Non-retryable (e.g. 401) never trips the breaker
        cb.record_failure(k, retryable=False)
        cb.record_failure(k, retryable=False)
        self.assertTrue(cb.allow(k)[0])

        # Two consecutive retryable failures open ONLY that credential's bucket
        cb.record_failure(k, retryable=True)
        self.assertTrue(cb.allow(k)[0])
        cb.record_failure(k, retryable=True)
        self.assertFalse(cb.allow(k)[0])
        self.assertTrue(cb.allow(k_other)[0])

        # Advance past cooldown -> half-open allows 1 probe, blocks second concurrent probe
        now_val[0] += 31.0
        self.assertTrue(cb.allow(k)[0])
        self.assertFalse(cb.allow(k)[0])

        # Success closes circuit
        cb.record_success(k)
        self.assertTrue(cb.allow(k)[0])

    def test_rate_limit_tracker_harvests_headers_and_preempts_when_zero(self):
        from holon.core import circuit

        now_val = [500.0]
        rl = circuit.RateLimitTracker(clock=lambda: now_val[0])
        k = circuit.circuit_key("https://api.example/v1", "m1", api_key="k")
        rl.harvest(k, {"X-RateLimit-Remaining-Requests": "0", "Retry-After": "12"})
        wait = rl.retry_after(k)
        self.assertIsNotNone(wait)
        self.assertGreater(wait, 10.0)
        now_val[0] += 13.0
        self.assertIsNone(rl.retry_after(k))

    def test_decider_skips_open_primary_circuit_straight_to_fallback(self):
        d = Decider({
            "url": "https://primary.invalid/v1/decide",
            "model": "p-model",
            "fallback_url": "https://fallback.invalid/v1/decide",
            "fallback_model": "fb-model",
            "timeout_s": 5,
            "fallback_timeout_s": 5,
        })
        calls = []

        def fake_urlopen(req, timeout=0):
            calls.append(req.full_url)
            if "primary" in req.full_url:
                raise urllib.error.HTTPError(req.full_url, 503, "unavailable", {}, io.BytesIO(b"busy"))
            resp = mock.MagicMock()
            resp.__enter__ = lambda s: s
            resp.__exit__ = lambda s, *a: False
            resp.headers = {}
            resp.read = lambda: json.dumps({"answers": {"q1": {"yes": 0.9}}}).encode()
            return resp

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            for _ in range(3):
                ans = d.ask("state", {"q1": {"type": "noul", "yes": "y", "no": "n"}})
                self.assertEqual(ans, {"q1": {"yes": 0.9}})
                self.assertEqual(d.answered_by, "fb-model")
            # On the 4th call primary circuit is OPEN, so primary is not even attempted
            calls.clear()
            ans = d.ask("state", {"q1": {"type": "noul", "yes": "y", "no": "n"}})
            self.assertEqual(ans, {"q1": {"yes": 0.9}})
            self.assertEqual(calls, ["https://fallback.invalid/v1/decide"])


class CumulativeBudgetTests(unittest.TestCase):
    def test_unknown_liability_never_counts_as_zero_and_distinguishes_unsettled(self):
        from holon.execution import budget

        pol = budget.BudgetPolicy(max_usd=1.0, max_tokens=1000)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = budget.BudgetLedger(Path(tmp) / "budgets.sqlite3")
            ledger.reserve("dept:eng", "run_1", budget.BudgetLiability(tokens=400, usd=0.4))
            # Unsettled reservation blocks further spend under tight cap with BudgetUnsettled
            with self.assertRaises(budget.BudgetUnsettled):
                ledger.check_admission("dept:eng", pol, incoming=budget.BudgetLiability(tokens=700, usd=0.7))

            # Settle run_1 at 200 tokens / $0.20 -> now 700 tokens / $0.70 fits under 1000 / $1.00
            ledger.reconcile("run_1", budget.BudgetLiability(tokens=200, usd=0.2))
            ledger.check_admission("dept:eng", pol, incoming=budget.BudgetLiability(tokens=700, usd=0.7))

            # A settled UNKNOWN liability permanently fails BudgetAdmissionError (not BudgetUnsettled)
            ledger.reserve("dept:eng", "run_2", budget.BudgetLiability(tokens=100, usd=0.1))
            ledger.reconcile("run_2", budget.BudgetLiability(tokens=None, usd=None, cost_state="unknown"))
            with self.assertRaises(budget.BudgetAdmissionError) as ctx:
                ledger.check_admission("dept:eng", pol, incoming=budget.BudgetLiability(tokens=50, usd=0.05))
            self.assertNotIsInstance(ctx.exception, budget.BudgetUnsettled)

class KernelCumulativeBudgetTests(KernelCase):
    config = "[budget]\nmax_tokens_per_dept_per_day = 500\nreservation_tokens_per_run = 300\n"

    def test_kernel_over_budget_reads_cumulative_token_and_usd_caps(self):
        d = self.k.org.dept("eng")
        self.add("Task A", dept="eng")
        self.add("Task B", dept="eng")
        c1 = self.k.claim(stage="plan", employee_id=self.hod)
        self.assertIsNotNone(c1)
        # 1st run reserved 300; remaining 200 < reservation 300 -> dept is now over_budget
        self.assertIn(d["id"], self.k.over_budget())
        # Reconcile run 1 with 150 tokens -> 150 + 300 <= 500 -> dept is back under budget
        self.k.budget_ledger.reconcile(c1.run["id"], tokens_in=100, tokens_out=50, cost=0.01)
        self.assertNotIn(d["id"], self.k.over_budget())


class BudgetReleaseOnAbnormalEndTests(KernelCase):
    config = "[budget]\nmax_tokens_per_dept_per_day = 500\nreservation_tokens_per_run = 300\n"

    def test_abandoned_run_releases_its_budget(self):
        """A run that never submits must not hold the department's reservation."""
        d = self.k.org.dept("eng")
        self.add("Task A", dept="eng")
        c = self.k.claim(stage="plan", employee_id=self.hod)
        self.assertIsNotNone(c)
        self.assertIn(d["id"], self.k.over_budget())
        self.k.work.release(c.run["id"], "failed", "the harness died")
        self.assertNotIn(d["id"], self.k.over_budget())


class CircuitPersistenceTests(unittest.TestCase):
    def test_circuit_state_survives_a_new_instance(self):
        """A fresh CLI process must inherit the open circuit, not re-hammer the lane."""
        from holon.core import circuit

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "circuit.sqlite3"
            key = circuit.circuit_key("https://api.example/v1", "m1", api_key="k")
            first = circuit.ProviderCircuit(threshold=1, cooldown_s=3600.0, path=path)
            first.record_failure(key, retryable=True)
            self.assertFalse(first.allow(key)[0])
            second = circuit.ProviderCircuit(threshold=1, cooldown_s=3600.0, path=path)
            self.assertFalse(second.allow(key)[0])

    def test_rate_limit_state_survives_a_new_instance(self):
        from holon.core import circuit

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "circuit.sqlite3"
            key = circuit.circuit_key("https://api.example/v1", "m1", api_key="k")
            first = circuit.RateLimitTracker(path=path)
            first.harvest(key, {"X-RateLimit-Remaining-Requests": "0", "Retry-After": "600"})
            self.assertIsNotNone(first.retry_after(key))
            second = circuit.RateLimitTracker(path=path)
            self.assertIsNotNone(second.retry_after(key))


class IntakeSourceDedupeTests(unittest.TestCase):
    class _Org:
        def depts(self):
            return [{"slug": "eng", "id": "dep_eng"}]

    class _Kernel:
        actor = "kernel"

        def __init__(self):
            self.org = IntakeSourceDedupeTests._Org()

        def _metric_breaches(self, slug):
            return ["repeat_count_max: 4 > 1", "cost_usd: 9 > 2"]

    def test_a_breach_is_counted_once_across_both_metric_sources(self):
        """Both source names used to read the same function, doubling every breach."""
        from holon.execution.variation import intake

        got = intake.collect(self._Kernel())
        breaches = [s for s in got["shortfalls"]
                    if s["source"] in ("metric_breach", "repeated_workaround")]
        self.assertEqual(sorted(s["source"] for s in breaches),
                         ["metric_breach", "repeated_workaround"])
        self.assertEqual(len({s["key"] for s in breaches}), len(breaches))


if __name__ == "__main__":
    unittest.main()
