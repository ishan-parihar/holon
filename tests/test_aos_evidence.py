"""Tests for Slice 3: split verification status, verbatim witness validation, and contradiction guard."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from holon.core import contract, vocab
from tests.helpers import KernelCase


class SplitStatusAndAdmissionTests(unittest.TestCase):
    def test_worker_cannot_self_promote_claim_support_status(self):
        from holon.execution import evidence

        status = evidence.classify_output_status(
            "execute",
            {"outcome": "success", "claim_support_status": "independently_supported",
             "worker_self_rating": 0.99},
        )
        self.assertEqual(status["claim_support_status"], "worker_asserted")
        self.assertEqual(status["worker_self_rating"], 0.99)
        self.assertFalse(evidence.durable_admission_allowed(status, {"outcome": "success"}))

        verified_status = evidence.classify_output_status(
            "execute",
            {"outcome": "success", "witnesses": [{"source": "a.py:1:2", "quote": "x = 1"}]},
            checks=[{"command": "pytest", "ok": True}],
        )
        self.assertEqual(verified_status["claim_support_status"], "independently_supported")
        self.assertEqual(verified_status["grounding_status"], "grounded")
        self.assertTrue(evidence.durable_admission_allowed(verified_status, {"outcome": "success"}))

    def test_instruction_echo_is_filtered_from_memory_admission(self):
        from holon.execution import evidence

        self.assertTrue(evidence.is_instruction_echo("Role: executor. Return only result.json"))
        self.assertFalse(evidence.is_instruction_echo("SQLite WAL mode requires BEGIN IMMEDIATE for chain writes."))

    def test_memory_admission_is_narrower_than_durable_admission(self):
        """Round 326: plan/research/shape/approve have no evidence channel, so under the strict
        predicate their learnings could NEVER consolidate -- `tests/test_pipeline` lost every
        lesson they wrote. Memory admission refuses only what durable admission exists to stop:
        a failed, degraded or blocker-hit run."""
        from holon.execution import evidence

        worker_asserted = {"execution_status": "completed",
                           "claim_support_status": "worker_asserted"}
        # worker-asserted is NOT durable, but it IS rememberable
        self.assertFalse(evidence.durable_admission_allowed(worker_asserted, {}))
        self.assertTrue(evidence.memory_admission_allowed(worker_asserted, {}))
        # a failed or degraded run remembers nothing
        self.assertFalse(evidence.memory_admission_allowed(
            {"execution_status": "failed"}, {}))
        self.assertFalse(evidence.memory_admission_allowed(
            {"execution_status": "degraded"}, {}))
        # and blockers veto regardless of status
        self.assertFalse(evidence.memory_admission_allowed(worker_asserted,
                                                          {"blockers": ["x"]}))


class VerbatimWitnessAndContradictionTests(unittest.TestCase):
    def test_verbatim_witness_verifies_bounded_slice_and_rejects_symlinks_or_fabrications(self):
        from holon.execution import evidence

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "mod.py").write_text("line1\ndef alpha():\n    return 42\n")
            secret = Path(tmp) / "outside.txt"
            secret.write_text("secret token")
            # Put workspace inside a subdir so outside.txt is truly outside
            ws = root / "ws"
            ws.mkdir()
            (ws / "mod.py").write_text("line1\ndef alpha():\n    return 42\n")
            (ws / "link.py").symlink_to(secret)

            ok = evidence.verify_witnesses(ws, [{"source": "mod.py:2:3", "quote": "return 42"}])
            self.assertTrue(ok["ok"], ok)
            self.assertEqual(ok["verified_count"], 1)

            bad_quote = evidence.verify_witnesses(ws, [{"source": "mod.py:2:3", "quote": "return 99"}])
            self.assertFalse(bad_quote["ok"])

            bad_sym = evidence.verify_witnesses(ws, [{"source": "link.py", "quote": "secret"}])
            self.assertFalse(bad_sym["ok"])

            bad_escape = evidence.verify_witnesses(ws, [{"source": "../outside.txt", "quote": "secret"}])
            self.assertFalse(bad_escape["ok"])

    def test_detect_contradictions_flags_opposite_claims_at_same_locus(self):
        from holon.execution import evidence

        conflicts = evidence.detect_contradictions([
            {"id": "out_1", "text": "mod.py:12 token_check is safe and verified"},
            {"id": "out_2", "text": "mod.py:12 token_check is broken and missing validation"},
        ])
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["locus"], "mod.py:12")


class KernelWitnessIntegrationTests(KernelCase):
    def test_contract_accepts_witnesses_and_kernel_rejects_fabricated_quote(self):
        (self.workdir / "app.py").write_text("def ok():\n    return True\n")
        w = self.add("Check app", dept="eng")
        self.plan_and_approve(w, writes=["app.py"], grade=0)
        c = self.k.claim(stage="execute", employee_id=self.dev1)
        env = self.exec_env(
            writes=["app.py"],
            witnesses=[{"source": "app.py:1:2", "quote": "THIS DOES NOT EXIST"}],
        )
        contract.validate("execute", env)
        out = self.k.submit(c.run["id"], env)
        self.assertFalse(out["witnesses"]["ok"])
        self.assertIn("witnesses", out["verification_status"])


if __name__ == "__main__":
    unittest.main()
