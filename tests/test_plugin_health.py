"""0.3: plugin.load / plugin.health doctor checks surface a broken plugin by name.

A broken plugin used to hide behind a generic smoke failure. These guards prove the two checks
name it: an invalid manifest is `plugin.load`, a failing `health_cmd` is `plugin.health`, and a
healthy plugin produces neither.
"""

import unittest

from holon.capabilities import plugins
from tests.helpers import KernelCase

_VALID = """\
id = "acme"
version = "1.0.0"
kind = "driver"
min_kernel_version = "0.1.0"
target = "acme.toml"
health_cmd = "{cmd}"
"""


class PluginHealthChecks(unittest.TestCase):
    def setUp(self):
        self.case = KernelCase()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.home = self.case.home
        self.pdir = plugins.plugins_dir(self.home)

    def _install(self, pid, manifest, payload=True):
        d = self.pdir / pid
        d.mkdir(parents=True, exist_ok=True)
        (d / plugins.PLUGIN_FILE).write_text(manifest)
        if payload:
            (d / "acme.toml").write_text("x = 1\n")

    def _checks(self):
        return {(c, m.split(":")[0]) for _s, c, m in plugins.findings(self.home, "0.1.0")}

    def test_invalid_manifest_is_plugin_load(self):
        self._install("bad", "this is not toml = = =")
        checks = self._checks()
        self.assertIn(("plugin.load", "bad"), checks)

    def test_failing_health_cmd_is_plugin_health(self):
        self._install("sick", _VALID.format(cmd="exit 3"))
        checks = self._checks()
        self.assertIn(("plugin.health", "sick"), checks)

    def test_healthy_plugin_has_no_findings(self):
        self._install("well", _VALID.format(cmd="true"))
        self.assertEqual(plugins.findings(self.home, "0.1.0"), [])


if __name__ == "__main__":
    unittest.main()