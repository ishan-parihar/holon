"""Phase 4 Task 2: supervisor continuity -- the holon-watchdog N-1 survivor.

Zero-mock over a real temp $HOLON_HOME (and a temp systemd dir for install).
The cutover must never silently drop watchdog coverage, and status must surface
holon.service, the watchdog survivor, the supervised child subsystems, and any
remaining legacy units -- zero blind spots for an operator or agent.

    install   reports the watchdog survivor present/absent (never silent).
    cutover   keeps holon-watchdog as an explicit no-op survivor step.
    status    surfaces service + watchdog + children + legacy in one read-back.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from holon import cli
from holon.cli.supervisor import LEGACY_UNITS, WATCHDOG_UNITS
from holon.core.paths import Home
from holon.execution.service import Kernel


def _cli(*args: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            rc = cli.main(list(args))
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 0
    return rc, out.getvalue()


class InstallKeepsWatchdog(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Home(Path(tempfile.mkdtemp()))
        self.k = Kernel(self.home, actor="chair", readonly=False)
        self.k.auth.init_chair_key()
        self.sd = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        self.k.close()

    def _install(self, *extra: str) -> tuple[int, str]:
        return _cli("--home", str(self.home.root), "supervisor", "install",
                    "--systemd-dir", str(self.sd), "--json", *extra)

    def test_install_reports_watchdog_absent(self) -> None:
        rc, out = self._install()
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertEqual(payload["n1_survivor"], "holon-watchdog")
        self.assertEqual(payload["watchdog_units_present"], [],
                         "no watchdog units in a fresh temp dir")

    def test_install_reports_watchdog_present(self) -> None:
        for u in WATCHDOG_UNITS:
            (self.sd / u).write_text("# fake watchdog unit\n")
        rc, out = self._install()
        payload = json.loads(out)
        self.assertEqual(sorted(payload["watchdog_units_present"]), sorted(WATCHDOG_UNITS))


class CutoverKeepsWatchdog(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Home(Path(tempfile.mkdtemp()))
        self.k = Kernel(self.home, actor="chair", readonly=False)
        self.k.auth.init_chair_key()

    def tearDown(self) -> None:
        self.k.close()

    def test_cutover_keeps_watchdog_and_never_disables_it(self) -> None:
        rc, out = _cli("--home", str(self.home.root), "supervisor", "cutover",
                       "--dry-run", "--json")
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertEqual(payload["n1_survivor"], "holon-watchdog")
        # the survivor is an explicit keep step, never a disable
        self.assertEqual(payload["survivor"]["action"], "keep (N-1 survivor)")
        disabled = {s["unit"] for s in payload["steps"]}
        self.assertNotIn("holon-watchdog", disabled,
                         "cutover must never disable the N-1 survivor")
        for legacy in LEGACY_UNITS:
            self.assertIn(legacy, disabled, f"the legacy unit {legacy} must be in the plan")


class StatusSurfacesEverything(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Home(Path(tempfile.mkdtemp()))
        self.k = Kernel(self.home, actor="chair", readonly=False)
        self.k.auth.init_chair_key()

    def tearDown(self) -> None:
        self.k.close()

    def test_status_has_no_blind_spots(self) -> None:
        rc, out = _cli("--home", str(self.home.root), "supervisor", "status", "--json")
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        for key in ("holon_service_installed", "n1_survivor", "watchdog_units_present",
                    "watchdog_ok", "supervised_children", "legacy_units_present"):
            self.assertIn(key, payload, f"status is blind to {key}")
        self.assertEqual(payload["n1_survivor"], "holon-watchdog")
        # children is always a list (possibly empty), never missing
        self.assertIsInstance(payload["supervised_children"], list)

    def test_status_text_names_the_survivor_and_children(self) -> None:
        rc, out = _cli("--home", str(self.home.root), "supervisor", "status")
        self.assertEqual(rc, 0)
        self.assertIn("holon-watchdog N-1 survivor", out)
        self.assertIn("supervised child subsystems", out)


if __name__ == "__main__":
    unittest.main()