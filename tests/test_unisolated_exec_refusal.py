"""N-4: machine checks must not run as the Chair user when the isolation boundary is absent.

THE DEFECT THIS GUARDS (Hydrogen's IG-2). `run_checks` executes `[checks]` commands in the
work's workdir. `_exec` already routes them through the isolation runner when a boundary exists
(`if iso: isolation.run(...)`), but its fallback — `drivers.execute` — runs the command as a plain
subprocess **of the kernel process**, i.e. as the kernel/Chair user. On the fresh-install default
(isolation absent), `[checks]` commands are written into an AGENT-authored workdir and then run
with the Chair's privileges: an AI-controlled process gains code execution as the Chair, the exact
escalation the trust boundary exists to prevent. Measured as the seam it is, not as a live exploit:
this instance is isolated, so its checks run through the runner — the exposure is what a NEW
install gets, which is exactly the class the user asked to close.

The fix refuses rather than silently degrading: running machine checks with no isolation boundary
raises unless the operator explicitly allows it (`--allow-unisolated-exec` semantics), and a
`doctor` finding names the unisolated posture. These tests pin the refusal.

Non-isolated execution is a legitimate posture (a scratch home, a test fixture), so the refusal is
configurable — but the DEFAULT must be to refuse, because today the default is to run as the Chair
and say nothing.
"""
from __future__ import annotations

import unittest

from tests.helpers import KernelCase


class MachineChecksRefuseToRunAsTheChairUnisolated(KernelCase):
    def _work_with_check(self, k, cmd):
        w = k.add_script_work("job", "do it", "echo hi", dept="eng", workdir=str(self.workdir),
                              author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        wid = w["work"]["id"] if isinstance(w.get("work"), dict) else w["work"]
        work = k.work.get(wid)
        work["workdir"] = str(self.workdir)
        return work, cmd

    def test_run_checks_is_refused_when_isolation_is_absent(self):
        k = self.k
        if k.isolation:
            self.skipTest("this fixture is isolated; the guard is about the ABSENT boundary")
        # MINIMAL sets the override for scratch homes; this test is about the DEFAULT, so clear it.
        k.config["healing"]["allow_unisolated_exec"] = False
        work, cmd = self._work_with_check(k, "echo hi")
        # call run_checks directly with a targeted check spec
        k.config["checks"]["commands"] = [cmd]
        with self.assertRaises((PermissionError, RuntimeError)) as ctx:
            k.run_checks(dict(work, dept_id=None))
        msg = str(ctx.exception).lower()
        self.assertTrue(
            "isolation" in msg or "unisolated" in msg or "chair" in msg,
            f"the refusal must name why (isolation absent / would run as the Chair); got {ctx.exception!r}")

    def test_run_checks_is_allowed_when_explicitly_overridden(self):
        # The override exists so a scratch home / test fixture can still run its checks; the
        # default refuses, the flag (or a config switch) is the operator's call.
        k = self.k
        if k.isolation:
            self.skipTest("this fixture is isolated")
        work, cmd = self._work_with_check(k, "echo hi")
        k.config["checks"]["commands"] = [cmd]
        k.config["healing"]["allow_unisolated_exec"] = True
        out = k.run_checks(dict(work, dept_id=None))
        self.assertIsInstance(out, list, "an explicitly-allowed unisolated check still runs")
        if out:
            self.assertTrue(out[0]["ok"], "the allowed check ran and its result is reported")


if __name__ == "__main__":
    unittest.main()