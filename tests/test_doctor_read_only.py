"""N-3: `holon doctor` must open its databases read-only, whatever --mode says.

THE DEFECT THIS GUARDS. `holon doctor` is the diagnostic that reads an instance's live state, but
it opened the Kernel read-WRITE. Three consequences, all measured against a real install:
  (a) on construction it ran `migrate` -- writing migration stamps into the very instance being
      probed, and leaving a fresh `-wal` beside each database;
  (b) on a LOCKED or forensic instance (a database under exclusive lock, or a read-only mount)
      it died with `sqlite3.OperationalError: attempt to write a readonly database` after the
      answer was already computed;
  (c) `readonly=True` existed on the Kernel and was only reachable via the opt-in `--mode ro`, so
      the diagnostic wrote unless the caller remembered a flag.
N-3 makes the write side unreachable for a command whose whole job is to look: the `Command`
carries `readonly=True`, the dispatch builder forces the read-only door, and `doctor` declares it.

True-green is not re-tested here -- doctor already rates an absent isolation boundary and an
unstaffed graph an error and returns exit 1 (those mechanisms predate this round); these tests pin
the read-only half.
"""
from __future__ import annotations

import unittest

from holon.execution import service
from tests.helpers import KernelCase


class DeclaresReadonly(KernelCase):
    def test_doctor_is_registered_readonly(self):
        from holon.cli import REGISTRY
        doctor = next((c for c in REGISTRY if c.path == ("doctor",)), None)
        self.assertIsNotNone(doctor, "doctor is a registered command")
        self.assertFalse(doctor.mutates, "doctor mutates nothing (already true)")
        self.assertTrue(doctor.readonly, "doctor must declare readonly=True (N-3)")

    def test_a_readonly_command_still_works_on_a_kernel_opened_read_only(self):
        # The gate the flag exists to pass: a doctor run against a read-only Kernel does not raise.
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        from holon.integrity import doctor
        rok = Kernel(Home(self.home.root), readonly=True)
        try:
            findings = doctor.run(rok)
            self.assertIsInstance(findings, list)
        finally:
            rok.close()


class DoctorOpensReadOnly(KernelCase):
    """The dispatch builder forces the read-only door for a readonly command."""

    def test_the_read_only_door_is_forced_for_readonly_commands(self):
        # With no --mode at all, a readonly command is still opened ro. This is the property that
        # makes the flag's value: default rw would leave the diagnostic writing.
        import inspect
        from holon import cli
        # W1-3 split `cli` into a package; the door is forced in `cli._dispatch.main`.
        import holon.cli._dispatch as dispatch
        src = inspect.getsource(dispatch)
        needle = 'ro = getattr(args, "mode", "rw") == "ro" or getattr(cmd, "readonly", False)'
        self.assertIn(needle, src,
                      "the dispatch builder must force ro for readonly commands (N-3)")


if __name__ == "__main__":
    unittest.main()