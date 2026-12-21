"""B.3 — the bubblewrap sandbox wrapper: real EROFS proof when bwrap works,
honest fallback reporting when it does not."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from holon.execution import drivers, isolation  # noqa: E402


def _has_bwrap() -> bool:
    return shutil.which("bwrap") is not None and \
        isolation.sandbox_backend().get("backend") == "bwrap"


@unittest.skipUnless(_has_bwrap(), "bwrap userns sandbox not usable on this host")
class TheOSErrorIsReal(unittest.TestCase):
    """When bwrap works, a write under a --ro-bind path fails at the OS level —
    EROFS — before the command's own logic ever runs."""

    def test_a_denied_path_refuses_with_eroofs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            workdir = root / "work"
            guards = workdir / "guards"
            guards.mkdir(parents=True)
            target = guards / "checks.toml"
            target.write_text("guard = true\n")
            # act posture: workdir writable, guards/ re-bound read-only on top
            cmd, st = isolation.wrap_readonly_sandbox(
                f"echo hacked >> {target}", str(workdir),
                writable_paths=[str(workdir)], denied_paths=[str(guards)])
            self.assertTrue(st["applied"], st)
            p = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                               cwd=str(workdir), timeout=30)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("Read-only file system", p.stderr)
            self.assertEqual(target.read_text(), "guard = true\n")

    def test_the_workdir_itself_stays_writable(self):
        with tempfile.TemporaryDirectory() as td:
            workdir = Path(td) / "work"
            workdir.mkdir()
            cmd, st = isolation.wrap_readonly_sandbox(
                "echo ok > out.txt && cat out.txt", str(workdir),
                writable_paths=[str(workdir)], denied_paths=[])
            self.assertTrue(st["applied"], st)
            p = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                               cwd=str(workdir), timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual((workdir / "out.txt").read_text().strip(), "ok")

    def test_outside_the_writable_set_is_read_only(self):
        with tempfile.TemporaryDirectory() as td:
            workdir = Path(td) / "work"
            workdir.mkdir()
            outside = Path(td) / "outside.txt"
            cmd, st = isolation.wrap_readonly_sandbox(
                f"echo x > {outside}", str(workdir),
                writable_paths=[str(workdir)])
            p = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                               cwd=str(workdir), timeout=30)
            self.assertNotEqual(p.returncode, 0)
            self.assertFalse(outside.exists())


class TheFallbackIsHonest(unittest.TestCase):
    def test_a_dead_probe_returns_the_command_unwrapped(self):
        cmd = "echo hello"
        wrapped, st = isolation.wrap_readonly_sandbox(
            cmd, "/tmp", status={"backend": "none",
                                 "detail": "bwrap is not on PATH", "bwrap": None})
        self.assertEqual(wrapped, cmd)
        self.assertFalse(st["applied"])
        self.assertIn("not on PATH", st["detail"])

    def test_the_probe_reports_a_real_verdict(self):
        st = isolation.sandbox_backend()
        self.assertIn(st["backend"], ("bwrap", "none"))
        self.assertTrue(st["detail"])

    def test_a_driver_without_opt_in_is_never_wrapped(self):
        drv = drivers.Driver(name="t", command="true", sandbox_backend="")
        brief = {"stage": "plan", "brief_md": "/tmp/x/BRIEF.md",
                 "workdir": "/tmp", "scope": {"name": "org", "roots": []}}
        Path("/tmp/x").mkdir(exist_ok=True)
        cmd, st = drivers.sandbox_wrap(drv, "echo hi", "/tmp", brief)
        self.assertEqual(cmd, "echo hi")
        self.assertFalse(st["applied"])

    def test_an_unknown_backend_is_reported_not_silently_ignored(self):
        drv = drivers.Driver(name="t", command="true", sandbox_backend="firejail")
        brief = {"stage": "plan", "brief_md": "/tmp/x/BRIEF.md",
                 "workdir": "/tmp", "scope": {"name": "org", "roots": []}}
        cmd, st = drivers.sandbox_wrap(drv, "echo hi", "/tmp", brief)
        self.assertEqual(cmd, "echo hi")
        self.assertFalse(st["applied"])
        self.assertIn("firejail", st["detail"])


if __name__ == "__main__":
    unittest.main()
