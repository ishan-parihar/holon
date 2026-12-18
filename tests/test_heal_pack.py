"""The heal verdict census must follow checks emitted by hostcheck.py as well as doctor.py.

Those host checks carry real heal dispositions (approval.starvation, audit.chain, launcher.dead,
smoke.critical, unit.dead_path, unit.failed). Reading only doctor.py marked every one stale.
"""
import unittest
from holon.integrity import lint
from tests.helpers import KernelCase


class HostcheckVerdicts(KernelCase):
    def test_hostcheck_emissions_are_not_reported_as_stale(self):
        findings = lint.Findings()
        lint.pack_heal(self.k, findings)
        stale = {f["message"] for f in findings if f["rule"] == "heal.stale_verdict"}
        for check in ("approval.starvation", "audit.chain", "launcher.dead", "smoke.critical",
                      "unit.dead_path", "unit.failed"):
            self.assertFalse(any(check in msg for msg in stale), check)


if __name__ == "__main__":
    unittest.main()