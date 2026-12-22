"""A scratch home's secrets stay inside that home — `holon init` on a throwaway
HOLON_HOME must never mint a `.chair` into the LIVE `~/.config/holon/keys/`.

Measured live 2026-12-22 (v2.1.3 §B.3): running `holon init` against a /tmp
HOLON_HOME wrote a stray `<new-instance>.chair` into the operator's real key
dir — 185 credential-shaped files had accumulated there, one per scratch
instance ever initialized on the machine. `Home.secrets_home` is the one
resolver: `HOLON_SECRETS_DIR` wins, the primary `~/holon` instance keeps the
historical `~/.config/holon`, and every other home keeps `<home>/.secrets`.
"""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from holon.core.paths import Home
from holon.execution.service import Kernel

ENV_KEYS = ("HOLON_CHAIR_KEY_FILE", "HOLON_CHAIR_KEY", "HOLON_KEY", "HOLON_RUN_TOKEN",
            "HOLON_SECRETS_DIR")


class InitKeyIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-keyiso-"))
        self._env = {k: os.environ.get(k) for k in ENV_KEYS}
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        self.home = Home(self.tmp / "home")
        self.home.root.mkdir(parents=True)
        self.k = Kernel(self.home)

    def tearDown(self):
        self.k.close()
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _live_key_dir(self) -> Path:
        return Path("~/.config/holon/keys").expanduser()

    def test_scratch_init_writes_the_chair_key_inside_the_home(self):
        live = self._live_key_dir()
        before = set(live.glob("*.chair")) if live.is_dir() else set()

        path = self.k.auth.init_chair_key()

        self.assertIsNotNone(path)
        self.assertEqual(path.parent, self.home.secrets_home / "keys")
        self.assertTrue(path.is_file())
        self.assertEqual(path.parent, self.home.root / ".secrets" / "keys")
        after = set(live.glob("*.chair")) if live.is_dir() else set()
        self.assertEqual(before, after,
                         "init on a scratch home polluted the live ~/.config/holon/keys")

    def test_the_primary_home_keeps_the_shared_config_dir(self):
        primary = Home(Path("~/holon").expanduser())
        self.assertEqual(primary.secrets_home, Path("~/.config/holon").expanduser())
        self.assertEqual(primary.secrets_home / "keys",
                         Path("~/.config/holon/keys").expanduser())
        # ...and a second real-looking home is NOT primary.
        other = Home(self.tmp / "elsewhere")
        self.assertEqual(other.secrets_home, self.tmp / "elsewhere" / ".secrets")

    def test_holon_secrets_dir_overrides_every_home(self):
        vault = self.tmp / "vault"
        os.environ["HOLON_SECRETS_DIR"] = str(vault)
        self.assertEqual(self.home.secrets_home, vault)
        primary = Home(Path("~/holon").expanduser())
        self.assertEqual(primary.secrets_home, vault)

    def test_restore_extracts_secrets_under_the_home_not_the_live_dir(self):
        from holon.integrity import backup
        src = self.tmp / "backup-src"
        bundle_key = src / "secrets" / "config" / "holon" / "keys" / "deadbeef.chair"
        bundle_key.parent.mkdir(parents=True)
        bundle_key.write_text("hck_scratch\n")
        live_target = self._live_key_dir() / "deadbeef.chair"
        self.assertFalse(live_target.exists())

        restored, notes = backup._extract_secrets(src, self.k)

        self.assertEqual(notes, [])
        target = self.home.root / ".secrets" / "keys" / "deadbeef.chair"
        self.assertIn(str(target), restored)
        self.assertTrue(target.is_file())
        self.assertFalse(live_target.exists(),
                         "restore on a scratch home wrote into the live key dir")


if __name__ == "__main__":
    unittest.main()
