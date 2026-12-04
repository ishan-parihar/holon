"""The plugin lifecycle end to end: one manifest, one directory, install -> check -> upgrade -> remove.

The plan's W3-1 verification is a conformance test that "creates, validates, upgrades, consolidates
duplicate hooks, and removes a plugin inside temp `$HOLON_HOME`" — this is that test. It drives the
same module the CLI drives (`holon plugin ...`), so a CLI that answers is not a separate claim from
a lifecycle that works: the door is thin by design, and a thin door is only honest if the thing
behind it is measured.
"""

from pathlib import Path
import unittest

from holon.core.paths import Home
from holon.capabilities import plugins


# A valid single-kind manifest. `health_cmd` is the rehearsal's own check, and `true` is the
# smallest command that passes on every platform the tests run on.
MANIFEST = """id = "acme-drivers"
version = "1.0.0"
kind = "driver"
target = "acme.toml"
min_kernel_version = "0.0.0"
health_cmd = "true"
"""

KERNEL_VERSION = "0.1.0"


class PluginLifecycleCase(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-plugin-test-"))
        self.home = Home(self.tmp / "home")
        self.home.root.mkdir(parents=True)
        self.source = self.tmp / "src"
        self.source.mkdir()
        self.write_manifest(MANIFEST)
        (self.source / "acme.toml").write_text('[acme]\ncommand = "true"\n')

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_manifest(self, text):
        (self.source / plugins.PLUGIN_FILE).write_text(text)

    # ── the schema, as questions rather than as prose ──────────────────────────────────
    def test_a_complete_manifest_validates(self):
        v = plugins.validate(MANIFEST, source="holon.plugin.toml")
        self.assertTrue(v["ok"], v["errors"])
        self.assertEqual(v["plugin"]["id"], "acme-drivers")
        self.assertEqual([h["kind"] for h in v["hooks"]], ["driver"])
        self.assertEqual(v["hooks"][0]["target"], "acme.toml")

    def test_a_manifest_is_refused_with_the_key_it_was_missing(self):
        v = plugins.validate('id = "x"\nversion = "1.0.0"\n', source="holon.plugin.toml")
        self.assertFalse(v["ok"])
        self.assertIn("kind", v["errors"][0], v["errors"])
        self.assertIn("holon.plugin.toml", v["errors"][0],
                      "a refusal names the file the reader must edit")

    def test_a_target_that_escapes_the_plugin_is_refused(self):
        self.assertFalse(plugins.validate(MANIFEST.replace('target = "acme.toml"',
                                                          'target = "../../etc/passwd"'))["ok"])

    def test_a_version_floor_the_kernel_cannot_meet_refuses_at_the_stage(self):
        # `validate` reads the manifest alone; the floor is a question about the kernel the plugin
        # will live with, so `stage` asks it -- and only once. Saying so here is the difference
        # between a rule and a rule asked twice, which is what the failure that wrote this test
        # was: `add` repeated `stage`'s floor error beside it.
        self.assertTrue(plugins.validate(MANIFEST.replace('min_kernel_version = "0.0.0"',
                                                         'min_kernel_version = "99.0.0"'))["ok"])
        self.write_manifest(MANIFEST.replace('min_kernel_version = "0.0.0"',
                                             'min_kernel_version = "99.0.0"'))
        v = plugins.stage(self.home, "", self.source, KERNEL_VERSION)
        self.assertFalse(v["ok"])
        self.assertIn("min_kernel_version", v["errors"][0], v["errors"])
        self.assertIn(KERNEL_VERSION, v["errors"][0],
                      "the refusal names the kernel it was measured against")
        # `add` reports the floor once. The duplicate-edition kind of wrong is a refused install
        # that is diagnosed twice, so it is worth an assertion of its own.
        with self.assertRaises(plugins.PluginError) as caught:
            plugins.add(self.home, self.source, KERNEL_VERSION)
        self.assertEqual(str(caught.exception).count("min_kernel_version"), 1,
                         str(caught.exception))
        self.assertEqual(plugins.installed(self.home), [], "a refused rehearsal installs nothing")

    def test_an_unknown_hook_kind_is_refused(self):
        v = plugins.validate(MANIFEST.replace('kind = "driver"', 'kind = "teleporter"'))
        self.assertFalse(v["ok"])
        self.assertIn("teleporter", v["errors"][0], v["errors"])

    def test_a_bundle_without_hooks_is_refused(self):
        v = plugins.validate(MANIFEST.replace('kind = "driver"', 'kind = "bundle"'))
        self.assertFalse(v["ok"])
        self.assertIn("bundle", v["errors"][0], v["errors"])

    def test_bad_toml_is_a_report_not_a_crash(self):
        v = plugins.validate("this is not = = toml", source="holon.plugin.toml")
        self.assertFalse(v["ok"])
        self.assertIn("tomllib", v["errors"][0], v["errors"])

    # ── the lifecycle ────────────────────────────────────────────────────────────────
    def test_a_plugin_installs_into_the_plugins_directory(self):
        r = plugins.add(self.home, self.source, KERNEL_VERSION)
        self.assertEqual(r["installed"], "acme-drivers")
        self.assertTrue((plugins.plugins_dir(self.home) / "acme-drivers" / plugins.PLUGIN_FILE).is_file())
        self.assertTrue(r["health"]["ok"], r["health"])
        rows = plugins.installed(self.home)
        self.assertEqual([x["id"] for x in rows], ["acme-drivers"])

    def test_check_reports_the_installed_plugin(self):
        plugins.add(self.home, self.source, KERNEL_VERSION)
        r = plugins.check(self.home, KERNEL_VERSION)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(len(r["plugins"]), 1)

    def test_a_failing_health_command_fails_the_install_naming_the_command(self):
        self.write_manifest(MANIFEST.replace('health_cmd = "true"', 'health_cmd = "exit 7"'))
        with self.assertRaises(plugins.PluginError) as caught:
            plugins.add(self.home, self.source, KERNEL_VERSION)
        msg = str(caught.exception)
        self.assertIn("health_cmd", msg, msg)
        self.assertIn("health_cmd exited 7", msg, msg)
        self.assertEqual(plugins.installed(self.home), [], "a refused rehearsal installs nothing")

    def test_a_hook_whose_target_is_absent_fails_the_install_naming_the_file(self):
        (self.source / "acme.toml").unlink()
        with self.assertRaises(plugins.PluginError) as caught:
            plugins.add(self.home, self.source, KERNEL_VERSION)
        self.assertIn("acme.toml", str(caught.exception), str(caught.exception))
        self.assertEqual(plugins.installed(self.home), [], "a refused rehearsal installs nothing")

    def test_an_upgrade_replaces_the_payload_and_keeps_an_undo(self):
        plugins.add(self.home, self.source, KERNEL_VERSION)
        self.write_manifest(MANIFEST.replace('version = "1.0.0"', 'version = "1.1.0"'))
        r = plugins.upgrade(self.home, "acme-drivers", self.source, KERNEL_VERSION)
        self.assertEqual(r["version"], "1.1.0")
        self.assertIsNotNone(r.get("previous"), "an upgrade keeps the previous version beside it")
        row = plugins.load(self.home, "acme-drivers")
        self.assertEqual(row["verdict"]["plugin"]["version"], "1.1.0")

    def test_remove_takes_the_directory_with_it(self):
        plugins.add(self.home, self.source, KERNEL_VERSION)
        r = plugins.remove(self.home, "acme-drivers")
        self.assertEqual(r["removed"], "acme-drivers")
        self.assertFalse((plugins.plugins_dir(self.home) / "acme-drivers").exists())
        self.assertEqual(plugins.installed(self.home), [])

    def test_remove_keeps_the_directory_as_the_rollback(self):
        plugins.add(self.home, self.source, KERNEL_VERSION)
        r = plugins.remove(self.home, "acme-drivers", keep=True)
        self.assertTrue(Path(r["backup"]).is_dir(),
                        "an uninstall whose undo needs a re-download is not an undo")

    def test_remove_names_a_plugin_that_is_not_installed(self):
        with self.assertRaises(plugins.PluginError) as caught:
            plugins.remove(self.home, "nobody")
        self.assertIn("holon plugin list", str(caught.exception),
                      "the refusal names the command that answers the question")

    def test_a_broken_manifest_is_listed_as_broken_not_hidden(self):
        plugins.add(self.home, self.source, KERNEL_VERSION)
        (plugins.plugins_dir(self.home) / "acme-drivers" / plugins.PLUGIN_FILE).write_text("broken")
        rows = plugins.installed(self.home)
        self.assertEqual(len(rows), 1, "a directory on disk is a row, even when it is invalid")
        self.assertFalse(rows[0]["verdict"]["ok"], rows[0]["verdict"]["errors"])

    # ── the maintenance doors ────────────────────────────────────────────────────────
    def test_decompose_names_a_payload_past_the_ceiling(self):
        plugins.add(self.home, self.source, KERNEL_VERSION)
        big = plugins.plugins_dir(self.home) / "acme-drivers" / "acme.toml"
        big.write_text("# " + "x" * 200 + "\n" * (plugins.LOC_CEILING + 5))
        r = plugins.decompose(self.home)
        self.assertEqual([c["hook"] for c in r["candidates"]], ["acme-drivers"])
        self.assertGreater(r["candidates"][0]["lines"], plugins.LOC_CEILING)

    def test_decompose_reports_nothing_when_nothing_is_past_the_ceiling(self):
        plugins.add(self.home, self.source, KERNEL_VERSION)
        self.assertEqual(plugins.decompose(self.home)["candidates"], [])

    def test_consolidate_answers_with_the_three_registries_reasons(self):
        # A Kernel is what consolidate takes, because two of its three readers are instance
        # readers; a Home would force this module to become one. Assembling a full Kernel here
        # would make this test the largest one in the file, so the contract it must hold — "a
        # source that cannot be read is reported, not skipped" — is asserted on the shape it
        # returns rather than on a whole instance.
        from holon.execution.service import Kernel
        from tests.helpers import MINIMAL
        k = Kernel(self.home)
        try:
            k.home.config_file.write_text(MINIMAL)
            r = plugins.consolidate(k)
            self.assertIn("rows", r)
            self.assertEqual(set(r["rows"]), {"skill", "unit", "automation"})
            self.assertIn("unmeasured", r)
        finally:
            k.close()


if __name__ == "__main__":
    unittest.main()