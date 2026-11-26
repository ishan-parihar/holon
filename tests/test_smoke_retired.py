"""A check whose subject is gone must report as retired, not execute and fail.

MEASURED LIVE 2026-11-26: `holon smoke` runs 125 checks and 10 `warn`. Six of those ten declare
themselves RETIRED or Demoted in their own reason field — "the organism genome contract governs
organism pools; this department now lives in the Holon instance" — and the runner had no concept of
that state, so each still executed, still failed on a path that no longer exists, and still opened a
breaker. Those six hold **3,570 refusals** of real ready work.

The operator's cost is the part that matters: a gate whose failures mean "a retired check found a
deleted file" is indistinguishable from one meaning "a live fault", so the whole gate reads as noise.
`retired` makes the distinction executable.
"""
import unittest

from tests.helpers import KernelCase


class ARetiredCheckReportsRatherThanExecutes(KernelCase):

    def _checks(self, rows):
        """Declare checks into the live config the same way the operator's holon.toml does."""
        k = self.k
        k.config.setdefault("smoke", {}).setdefault("dept", {})["eng"] = {"checks": rows}
        return k

    def test_a_retired_check_is_not_executed(self):
        k = self.k
        self._checks([{"name": "genome doctor (gone)", "cmd": "exit 7", "critical": False,
                    "timeout": 5, "reason": "RETIRED 2026-11-12: the pool moved into the instance",
                    "retired": True}])
        k._exec = lambda cmd, cwd, env, timeout: (0, "")     # any execution would be observable
        out = k.run_smoke("eng")
        self.assertEqual(len(out), 1, "the retired check is still listed")
        self.assertIsNone(out[0]["ok"], "and it is neither pass nor fail")
        self.assertTrue(out[0]["retired"], "it reports as retired")

    def test_a_live_check_still_runs(self):
        """The control: the arm must not swallow real checks."""
        k = self.k
        self._checks([{"name": "a live probe", "cmd": "exit 3", "critical": False, "timeout": 5,
                    "reason": "still live"}])
        out = k.run_smoke("eng")
        self.assertIs(out[0]["ok"], False, "a live check runs and its exit code is read")
        self.assertFalse(out[0].get("retired"), "and it is not marked retired")

    def test_the_retired_reason_carries_why(self):
        k = self.k
        self._checks([{"name": "gone", "cmd": "exit 1", "critical": False, "timeout": 5,
                    "reason": "RETIRED 2026-11-12: this department now lives in the Holon instance",
                    "retired": True}])
        out = k.run_smoke("eng")
        self.assertIn("RETIRED", out[0]["tail"],
                      "the operator sees WHY it is retired without opening the config")


if __name__ == "__main__":
    unittest.main()
