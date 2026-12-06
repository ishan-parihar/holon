"""`holon backup` refuses a copy that cannot survive the disk it protects (Q6).

A backup inside `$HOLON_HOME` lives on the tree it protects; a backup on the instance's own
filesystem dies with the disk. `backup(..., off_device=True)` — the posture `holon backup`
takes — refuses both, walking up to the nearest EXISTING ancestor for the device compare because
`--to` may name a directory that does not exist yet. The library default stays permissive: the
heartbeat's scheduled copy relies on doctor's `backup.same_device` warning instead, and an
operator's explicit `--allow-same-device` overrides.
"""
import unittest
from pathlib import Path

from holon.integrity import backup as B
from tests.helpers import KernelCase


class OffDeviceRefusals(KernelCase):

    def test_a_destination_inside_the_instance_is_refused(self):
        dest = self.home.root / "backups" / "nested"
        with self.assertRaises(ValueError) as ctx:
            B.backup(self.k, str(dest), off_device=True)
        self.assertIn("inside the instance", str(ctx.exception))
        self.assertIn("--allow-same-device", str(ctx.exception),
                      "the refusal names the override")

    def test_the_instance_root_itself_is_refused(self):
        with self.assertRaises(ValueError):
            B.backup(self.k, str(self.home.root), off_device=True)

    def test_a_destination_on_the_same_device_is_refused(self):
        # the fixture's tmp root and the instance share one filesystem, as a same-disk
        # --to would on a real host
        dest = self.tmp / "elsewhere" / "backups"
        with self.assertRaises(ValueError) as ctx:
            B.backup(self.k, str(dest), off_device=True)
        self.assertIn("own device", str(ctx.exception))

    def test_a_not_yet_existing_directory_is_checked_at_its_ancestor(self):
        dest = self.tmp / "no" / "such" / "tree" / "yet"
        with self.assertRaises(ValueError):
            B.backup(self.k, str(dest), off_device=True)

    def test_the_library_default_stays_permissive(self):
        """The heartbeat's scheduled copy is not the operator's `--to`: it keeps the old
        behaviour and lets doctor's warning carry the signal."""
        out = B.backup(self.k, str(self.tmp / "libdest"))
        self.assertTrue(Path(out["path"]).exists())

    def test_the_explicit_override_writes_anyway(self):
        out = B.backup(self.k, str(self.home.root / "inside-backups"), off_device=False)
        self.assertTrue(Path(out["path"]).exists())


if __name__ == "__main__":
    unittest.main()
