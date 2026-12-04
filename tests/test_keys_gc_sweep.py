"""O-1 (completion): the heartbeat sweeps orphan Chair keys on an interval.

THE DEFECT THIS GUARDS. `holon keys gc` exists and quarantines orphan Chair key files (keys whose
own instance database is gone), but until 2026-11-23 it had NO automatic caller — the live instance
had accumulated 127 of them, one per scratch instance ever stood up. A mechanism with a command and
no recurring caller is the "built, tested, never fired" class this codebase keeps finding.

The fix mirrors `_backup` exactly: gate on `[healing] keys_gc_every_h`, record a `keys_gc_ts`
setting, and when the interval has elapsed run `keys.plan` + `keys.apply(force=False)` (quarantine,
never unlink — a recovery is a `mv`). These tests pin: (a) the sweep runs when due and quarantines
an orphan; (b) it is a no-op before the interval elapses; (c) it never unlinks (quarantine only).
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from tests.helpers import KernelCase


class TheHeartbeatSweepsOrphanKeys(KernelCase):
    def setUp(self):
        super().setUp()
        # point the key dir at a scratch dir we control; the running instance's own key is
        # `mine.chair`, and a SEPARATE orphan file (`deadbeef.chair`) is the sweep target — it must
        # not be this instance's key, or `keys.plan` keeps it.
        # KernelCase already made `self.keydir` (tmp/keys, mode 700) and pointed
        # HOLON_CHAIR_KEY_FILE at its chair.key; add this instance's live key beside it.
        self.keydir = self.tmp / "keys"
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(self.keydir / "mine.chair")
        (self.keydir / "mine.chair").write_text("hck_live\n")
        os.chmod(self.keydir / "mine.chair", 0o600)
        # rebuild the kernel so auth.chair_key_path() resolves into our scratch dir
        self.k.close()
        from holon.execution.service import Kernel
        self.k = Kernel(self.home)
        # an orphan: a key no local instance database claims
        (self.keydir / "deadbeef.chair").write_text("hck_orphan\n")
        os.chmod(self.keydir / "deadbeef.chair", 0o600)

    def tearDown(self):
        os.environ.pop("HOLON_CHAIR_KEY_FILE", None)
        super().tearDown()

    def test_the_sweep_quarantines_an_orphan_when_due(self):
        k = self.k
        k.config["healing"]["keys_gc_every_h"] = 24
        # force it due: no keys_gc_ts recorded yet
        out = k._keys_gc()
        self.assertIsInstance(out, list)
        self.assertTrue(any(x.get("quarantined") == 1 for x in out if isinstance(x, dict)),
                        f"the sweep must report one quarantined orphan; got {out}")
        # moved to quarantine, not unlinked
        self.assertFalse((self.keydir / "deadbeef.chair").exists(),
                         "the orphan must leave the live key dir")
        self.assertTrue((self.keydir / "keys.quarantine" / "deadbeef.chair").exists(),
                        "the orphan must be in quarantine (reversible), not unlinked")

    def test_the_sweep_is_a_noop_before_the_interval_elapses(self):
        k = self.k
        k.config["healing"]["keys_gc_every_h"] = 24
        k._keys_gc()                       # first run: sweeps, records the stamp
        # a second orphan appears; the sweep must NOT touch it yet (interval not elapsed)
        (self.keydir / "cafe1234.chair").write_text("hck_orphan2\n")
        out2 = k._keys_gc()
        self.assertTrue((self.keydir / "cafe1234.chair").exists(),
                        "before the interval elapses the sweep is a no-op")
        self.assertNotIn("cafe1234.chair", " ".join(str(x) for x in out2))

    def test_the_sweep_is_disabled_when_every_h_is_zero(self):
        k = self.k
        k.config["healing"]["keys_gc_every_h"] = 0
        out = k._keys_gc()
        self.assertEqual(out, [], "keys_gc_every_h=0 disables the sweep")


if __name__ == "__main__":
    unittest.main()