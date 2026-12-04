"""Tests for Slice 4: dependency-aware validation fingerprints, warm-skip cache, and prompt hygiene."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from holon.capabilities import context
from holon.execution import staleness
from tests.helpers import KernelCase


class ValidationFingerprintTests(unittest.TestCase):
    def test_fingerprint_binds_scope_bytes_rules_and_instruction_and_rejects_escapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            ws.mkdir()
            (ws / "a.py").write_text("x = 1\n")

            fp1 = staleness.compute_validation_fingerprint(
                ws, ["a.py"], rules_digest="r1", instruction="check a.py")
            fp2 = staleness.compute_validation_fingerprint(
                ws, ["a.py"], rules_digest="r1", instruction="check a.py")
            self.assertEqual(fp1["fingerprint"], fp2["fingerprint"])

            # Different instruction on the same scope MUST produce a different fingerprint
            fp_diff_instr = staleness.compute_validation_fingerprint(
                ws, ["a.py"], rules_digest="r1", instruction="audit security of a.py")
            self.assertNotEqual(fp1["fingerprint"], fp_diff_instr["fingerprint"])

            # Different rules digest MUST produce a different fingerprint
            fp_diff_rules = staleness.compute_validation_fingerprint(
                ws, ["a.py"], rules_digest="r2", instruction="check a.py")
            self.assertNotEqual(fp1["fingerprint"], fp_diff_rules["fingerprint"])

            # Mutating scoped file invalidates fingerprint
            (ws / "a.py").write_text("x = 2\n")
            fp_mutated = staleness.compute_validation_fingerprint(
                ws, ["a.py"], rules_digest="r1", instruction="check a.py")
            self.assertNotEqual(fp1["fingerprint"], fp_mutated["fingerprint"])

            # Path traversal / absolute path fails closed
            with self.assertRaises(ValueError):
                staleness.compute_validation_fingerprint(ws, ["../outside.py"], instruction="x")
            with self.assertRaises(ValueError):
                staleness.compute_validation_fingerprint(ws, ["/etc/passwd"], instruction="x")

    def test_validation_cache_supersedes_prior_work_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = staleness.ValidationCache(Path(tmp) / "val_cache.sqlite3")
            cache.record("fp_1", work_id="tsk_1", scope=["a.py"], results=[{"command": "ok", "ok": True}])
            hit = cache.lookup("fp_1")
            self.assertIsNotNone(hit)
            self.assertEqual(hit["status"], "fresh")

            cache.supersede_work("tsk_1")
            self.assertIsNone(cache.lookup("fp_1"))


class KernelReusableChecksTests(KernelCase):
    config = (
        '[checks]\ncommands = ["python3 -c \\"import pathlib; pathlib.Path(\'ran.count\').open(\'a\').write(\'1\\\\n\')\\""]\n'
        'cache_reusable = true\n'
    )

    def test_reusable_checks_warm_skip_when_scoped_files_and_rules_are_unchanged(self):
        (self.workdir / "target.py").write_text("v = 1\n")
        w1 = self.add("Check target", dept="eng")
        self.plan_and_approve(w1, writes=["target.py"], grade=0)
        res1 = self.k.run_checks(self.k.work.get(w1["id"]))
        self.assertTrue(all(r["ok"] for r in res1))
        self.assertFalse(any(r.get("reused") for r in res1))

        # Second identical work with identical scope + instruction reuses cached check
        w2 = self.add("Check target", dept="eng")
        self.plan_and_approve(w2, writes=["target.py"], grade=0)
        res2 = self.k.run_checks(self.k.work.get(w2["id"]))
        self.assertTrue(all(r["ok"] and r.get("reused") for r in res2))
        self.assertEqual(len((self.workdir / "ran.count").read_text().splitlines()), 1)

        # Modify target.py -> fingerprint changes -> check runs fresh again
        (self.workdir / "target.py").write_text("v = 2\n")
        res3 = self.k.run_checks(self.k.work.get(w2["id"]))
        self.assertFalse(any(r.get("reused") for r in res3))
        self.assertEqual(len((self.workdir / "ran.count").read_text().splitlines()), 2)


class PromptHygieneTests(KernelCase):
    def test_large_gold_standard_renders_evidence_index_instead_of_dumping_4k_inline(self):
        w1 = self.add("Recurring job", dept="eng", task_class="ops")
        self.plan_and_approve(w1, writes=["a.txt"], grade=0)
        c1 = self.k.claim("execute", self.dev1, task_id=w1["id"])
        big_doc = "HEADER\n" + ("evidence line\n" * 200)
        self.k.submit(c1.run["id"], self.exec_env(documentation=big_doc, writes=["a.txt"]))
        v1 = self.k.claim("verify", self.dev2, task_id=w1["id"])
        self.k.submit(v1.run["id"], {"verdict": "pass", "note": "ok"})

        w2 = self.add("Recurring job", dept="eng", task_class="ops")
        self.plan_and_approve(w2, writes=["a.txt"], grade=0)
        c2 = self.k.claim("execute", self.dev1, task_id=w2["id"])
        ctx_md = (c2.brief_dir / "context.md").read_text()
        self.assertIn("evidence_index", ctx_md.lower())
        self.assertIn("readback", ctx_md.lower())
        # Should NOT inline all 2,800+ chars of raw big_doc
        self.assertLess(ctx_md.count("evidence line"), 30)


if __name__ == "__main__":
    unittest.main()
