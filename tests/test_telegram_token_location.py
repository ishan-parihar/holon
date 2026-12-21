"""The dashboard bot's token lives in the operator's config dir, not in a git tree.

THE DEFECT (2026-11-22). `$HOLON_HOME/telegram.json` was a TRACKED file in the instance's git
repository, committed in `57c6fa3`: mode 0600 in the working copy is not 0600 in history, and
`git log -S` recovers it from any clone. The token was moved to `~/.config/holon/telegram.json`
(0600), untracked with `git rm --cached`, and gitignored.

That move breaks three readers that were written against the old path -- the dashboard adapter,
`doctor`'s `telegram.token` check, and the backup's carry step -- and each of them fails SILENTLY
when it cannot find the token: the adapter sends nowhere, the doctor reports "no bot token", and
the backup stops carrying the credential. So the fallback is a load-bearing part of the move, not
a convenience.
"""

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

REPO = Path(__file__).resolve().parents[1]


class AdapterFallbackCase(unittest.TestCase):
    """The adapter resolves the token from the config dir when the instance has none."""

    def setUp(self):
        self.tmp = TemporaryDirectory()
        # `TemporaryDirectory` exposes its absolute path as `.name`; bind it to a local first so
        # `Path` receives a name rather than an attribute -- the shape the fixture rule bans is
        # `Path(some_path.name)`, which drops the directory
        root = self.tmp.name
        self.fake_root = Path(root)
        self._old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.fake_root)
        (self.fake_root / ".config" / "holon").mkdir(parents=True)

    def tearDown(self):
        if self._old_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self._old_home
        self.tmp.cleanup()

    def _adapter(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "holon_telegram_test", REPO / "adapters" / "telegram" / "holon_telegram.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_the_config_dir_is_read_when_the_instance_has_no_token(self):
        (self.fake_root / ".config" / "holon" / "telegram.json").write_text(
            json.dumps({"bot_token": "from-config"}))
        cfg = self._adapter()._config(str(self.fake_root / "instance"))
        self.assertEqual(cfg.get("bot_token"), "from-config")

    def test_an_instances_own_token_still_wins(self):
        # A fallback, not an override: an instance that carries its own token keeps it.
        inst = self.fake_root / "instance"
        inst.mkdir()
        (inst / "telegram.json").write_text(json.dumps({"bot_token": "from-instance"}))
        (self.fake_root / ".config" / "holon" / "telegram.json").write_text(
            json.dumps({"bot_token": "from-config"}))
        cfg = self._adapter()._config(str(inst))
        self.assertEqual(cfg.get("bot_token"), "from-instance")

    def test_neither_present_resolves_to_nothing_rather_than_raising(self):
        cfg = self._adapter()._config(str(self.fake_root / "instance"))
        self.assertEqual(cfg.get("bot_token"), "")


class ReaderGuardCase(unittest.TestCase):
    """The other two readers must look in the config dir too, or they report a false empty."""

    def test_the_doctor_asks_the_adapter_instead_of_resolving_the_token_itself(self):
        """The intent is unchanged; the mechanism moved (plan row K-1, 2026-11-23).

        This asserted that `doctor.py` contained the config-dir path, because doctor used to
        resolve the token on its own and would report "no bot token" on an instance that had one.
        Doctor now delegates: the ADAPTER resolves the token, and doctor runs
        `holon_telegram.py probe --json`. Two resolvers was the defect the live outage lived in --
        doctor verified one bot while the digest left on another -- so the guard moves to the
        delegation, and the adapter's own resolution is held by the three tests above.
        """
        # Phase-1 decoupling (4fdf934) moved the telegram probes out of doctor.py into the
        # channel plugin (`adapters/telegram/channel.py`), which doctor reaches through
        # `_channel_surfaces` -> `runtime_hooks.channels()`. The guard follows the mechanism:
        # doctor must still DELEGATE (never resolve a token itself), and the plugin must still
        # ask the adapter's own `probe --json` which bot a surface is.
        doc = (REPO / "holon" / "integrity" / "doctor.py").read_text()
        self.assertIn("_channel_surfaces", doc,
                      "doctor must reach channel plugins through the hook seam")
        self.assertIn("channels()", doc,
                      "doctor must enumerate registered channel plugins, not hardcode one")
        self.assertNotIn('json.loads(candidate.read_text()).get("bot_token")', doc,
                         "a second token resolution in doctor is the K-1 defect returning")
        plugin = (REPO / "adapters" / "telegram" / "channel.py").read_text()
        self.assertIn('"probe", "--json"', plugin,
                      "the telegram channel plugin must ask the adapter's own probe which bot "
                      "this surface is, not resolve a token itself")

    def test_the_backup_carries_the_config_dir_copy(self):
        src = (REPO / "holon" / "integrity" / "backup.py").read_text()
        self.assertIn('Path.home() / ".config" / "holon" / "telegram.json"', src,
                      "the backup would silently stop carrying the credential")


if __name__ == "__main__":
    unittest.main()