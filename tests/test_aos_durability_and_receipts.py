"""Tests for Slice 5: command ledger, workspace scope, run receipts, cordon, and OCI sandbox."""

from __future__ import annotations

import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from holon.execution import command_ledger, sandbox
from holon.integrity import cordon, receipts
from tests.helpers import KernelCase


class TheCommandIdAtTheDispatchDoor(unittest.TestCase):
    """A1. The ledger had no writer, so a retried delivery repeated its side effect.

    Driven through `cli.main`, not the ledger directly: the gap was the WIRING, and a test of
    `accept` alone would have passed for the whole period the mechanism was inert.
    """

    def test_a_repeated_command_id_runs_once_and_a_new_one_runs_again(self):
        import contextlib
        import io
        import json
        import tempfile
        from pathlib import Path as P
        from holon import cli
        from holon.core.paths import Home
        from holon.execution.service import Kernel

        home = Home(P(tempfile.mkdtemp()) / "home")
        argv = ["--home", str(home.root), "--json", "msg", "send", "chair", "the retry is real"]

        def run(extra):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli.main([*argv, *extra])
            return rc, json.loads(buf.getvalue())

        rc_first, first = run(["--command-id", "retry-1"])
        rc_retry, again = run(["--command-id", "retry-1"])
        rc_second, second = run(["--command-id", "retry-2"])

        self.assertEqual(0, rc_first, "a fresh id must run")
        self.assertIn("id", first)
        self.assertEqual(0, rc_retry, "a duplicate is success, not a failure: the side effect landed")
        self.assertFalse(again["applied"])
        self.assertEqual("duplicate", again["reason"])
        self.assertIn("id", second, "a different id is a different command")
        self.assertNotEqual(first["id"], second["id"])

        k = Kernel(home, readonly=True)
        try:
            self.assertEqual(2, len(k.work.messages(limit=50)),
                             "one retry of one id wrote a second message")
        finally:
            k.close()


class CommandLedgerAndScopeTests(unittest.TestCase):
    def test_command_ledger_dedup_ttl_supersede_and_durable_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "commands.sqlite3"
            ledger = command_ledger.CommandLedger(db_path)

            ok, reason = ledger.accept("cmd-1", source="cli", payload={"task": "a"}, ttl_s=60.0, now_ts=1000.0)
            self.assertTrue(ok)
            self.assertEqual(reason, "accepted")

            # Durable across fresh instance
            ledger2 = command_ledger.CommandLedger(db_path)
            ok_dup, reason_dup = ledger2.accept("cmd-1", source="cli", payload={"task": "a"}, ttl_s=60.0, now_ts=1010.0)
            self.assertFalse(ok_dup)
            self.assertEqual(reason_dup, "duplicate")

            # Expired command (issued too long ago) rejected before execution
            ok_exp, reason_exp = ledger2.accept(
                "cmd-old", source="cli", ttl_s=30.0, issued_at=900.0, now_ts=1000.0
            )
            self.assertFalse(ok_exp)
            self.assertEqual(reason_exp, "expired")

            # Supersede marks old pending/accepted cmd-2 superseded
            ledger2.accept("cmd-2", source="webhook", now_ts=1000.0)
            ok_new, reason_new = ledger2.accept("cmd-3", source="webhook", supersedes="cmd-2", now_ts=1005.0)
            self.assertTrue(ok_new)
            self.assertEqual(reason_new, "accepted")
            ok_sup, reason_sup = ledger2.accept("cmd-2", source="webhook", now_ts=1006.0)
            self.assertFalse(ok_sup)
            self.assertEqual(reason_sup, "superseded")

    def test_workspace_scope_freeze_rejects_drifted_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws1 = Path(tmp) / "ws1"
            ws2 = Path(tmp) / "ws2"
            ws1.mkdir()
            ws2.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=ws1, check=True)
            subprocess.run(["git", "init", "-q"], cwd=ws2, check=True)

            bound = command_ledger.bind_workspace_scope(ws1)
            command_ledger.assert_same_scope(bound, ws1)
            with self.assertRaises(command_ledger.WorkspaceScopeError):
                command_ledger.assert_same_scope(bound, ws2)

    def test_every_refusal_names_the_action_that_clears_it(self):
        """W2-3: a refusal that names no action is a refusal that gets retried.

        `accept` returns a bare enum -- "duplicate", "expired" -- and every caller surfaces it
        verbatim, so the enum stays the interface. What was missing was the teaching beside it: a
        retryer told only `expired` re-sends the same stale intent, and a dispatcher told only
        `duplicate` runs a second time to see whether it was really a duplicate. Each enumerated
        refusal must carry a remediation that names a DIFFERENT action, not a restatement of the
        reason: the duplicate fix is to read the existing result, the expired fix is to re-issue
        with a fresh timestamp.
        """
        seen = {}
        for reason in ("duplicate", "superseded", "expired", "accepted"):
            detail = command_ledger.refusal_detail(reason)
            self.assertEqual(detail, command_ledger.refusal_detail(reason),
                             "refusal_detail must be deterministic")
            seen[reason] = detail.get("remediation", "")

        # A refusal with a known clearing action names it. `accepted` is not a refusal.
        for reason in ("duplicate", "superseded", "expired"):
            self.assertTrue(seen[reason].strip(),
                            f"{reason} names no action, so its retry teaches nothing")

        # And the actions differ, which is the whole point: one table cannot map three refusals
        # to the same sentence.
        self.assertEqual(3, len({seen[r] for r in ("duplicate", "superseded", "expired")}))
        self.assertIn("already ran", seen["duplicate"])
        self.assertIn("fresh", seen["expired"])

        # Reachable from the ledger alone, because that is what the CLI holds when it refuses.
        with tempfile.TemporaryDirectory() as tmp:
            led = command_ledger.CommandLedger(Path(tmp) / "commands.sqlite3")
            self.assertEqual(seen["duplicate"], led.refusal_detail("duplicate")["remediation"])


class RunReceiptTests(KernelCase):
    def test_build_and_verify_receipt_offline_and_online(self):
        w = self.add("Receipt work", dept="eng")
        self.plan_and_approve(w, writes=["a.txt"], grade=0)
        c = self.k.claim("execute", self.dev1, task_id=w["id"])
        self.k.submit(c.run["id"], self.exec_env(writes=["a.txt"]))

        rcp = receipts.build_run_receipt(self.k.wconn, self.home, work_id=w["id"], run_id=c.run["id"])
        self.assertEqual(rcp["chain_breaks"], 0)
        self.assertIn("projection_digest", rcp)
        self.assertIn("receipt_digest", rcp)

        # Offline verification succeeds
        res_off = receipts.verify_run_receipt(rcp)
        self.assertTrue(res_off["ok"], res_off)

        # Online verification against DB succeeds
        res_on = receipts.verify_run_receipt(rcp, conn=self.k.wconn)
        self.assertTrue(res_on["ok"], res_on)

        # Timing normalization: timing fields must not appear inside canonical events
        for ev in rcp["events"]:
            self.assertNotIn("ts", ev)
            self.assertNotIn("created_at", ev)

        # Tampering fails verification
        tampered = copy.deepcopy(rcp)
        tampered["projection_digest"] = "0" * 64
        res_bad = receipts.verify_run_receipt(tampered)
        self.assertFalse(res_bad["ok"])


class WorkspaceScopeFreeze(KernelCase):
    """A run may not change its repository between claim and submit (the 2026-12-02 seam)."""

    def _claimed_execute(self):
        w = self.add("Scoped work", dept="eng")
        self.plan_and_approve(w, writes=["a.txt"], grade=0)
        return w, self.k.claim("execute", self.dev1, task_id=w["id"])

    def test_claim_freezes_the_root_and_a_clean_submit_releases_it(self):
        w, c = self._claimed_execute()
        key = f"run_scope:{c.run['id']}"
        row = self.k.wconn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        self.assertIsNotNone(row, "claim must record the repository it claimed into")
        self.assertEqual(json.loads(row[0])["root"], str(Path(self.workdir).resolve()))
        self.k.submit(c.run["id"], self.exec_env(writes=["a.txt"]))
        self.assertIsNone(self.k.wconn.execute(
            "SELECT 1 FROM settings WHERE key=?", (key,)).fetchone(),
            "the binding is consumed once, so settings does not grow a row per run")

    def test_a_submit_whose_bound_root_moved_is_refused(self):
        from holon.execution.work import TransitionError
        w, c = self._claimed_execute()
        key = f"run_scope:{c.run['id']}"
        with self.k.wconn:
            self.k.wconn.execute(
                "INSERT OR REPLACE INTO settings VALUES (?, ?)",
                (key, json.dumps({"root": str(Path(self.tmp) / "elsewhere"),
                                  "git_toplevel": ""})))
        with self.assertRaises(TransitionError):
            self.k.submit(c.run["id"], self.exec_env(writes=["a.txt"]))


class CordonAndSandboxTests(unittest.TestCase):
    def test_cordon_protects_core_integrity_and_tests(self):
        rep = cordon.evaluate_heal_paths([
            "holon/core/vocab.py",
            "tests/test_core.py",
            "holon/skills/custom.md",
            "../outside.py",
        ])
        self.assertFalse(rep["ok"])
        self.assertIn("holon/core/vocab.py", rep["cordoned"])
        self.assertIn("tests/test_core.py", rep["cordoned"])
        self.assertIn("../outside.py", rep["cordoned"])
        self.assertEqual(rep["allowed"], ["holon/skills/custom.md"])

        ok_rep = cordon.evaluate_heal_paths(["docs/notes.md"])
        self.assertTrue(ok_rep["ok"])
        self.assertEqual(ok_rep["cordoned"], [])

    def test_oci_sandbox_builds_hardened_no_net_read_only_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            argv = sandbox.build_oci_command(
                ["pytest", "-q"],
                Path(tmp),
                runtime="docker",
                image="python:3.12-slim",
                env={"HOLON_WORK_ID": "tsk_1", "HOLON_CHAIR_KEY": "secret"},
            )
        self.assertEqual(argv[:2], ["docker", "run"])
        self.assertIn("--network=none", argv)
        self.assertIn("--read-only", argv)
        self.assertIn("--cap-drop=ALL", argv)
        self.assertIn("--security-opt=no-new-privileges", argv)
        joined = " ".join(argv)
        self.assertNotIn("HOLON_CHAIR_KEY", joined)
        self.assertIn("HOLON_WORK_ID=tsk_1", joined)


if __name__ == "__main__":
    unittest.main()
