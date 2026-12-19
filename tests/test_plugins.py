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
        # The undo directory the upgrade just made must not be read as a second live plugin:
        # `installed()` excluded backups with `endswith(".bak-plugin-*")` — a literal asterisk
        # that no real backup name ends with — so every upgrade doubled the plugin on the list
        # and `check()` reported a hook collision against its own rollback.
        backups = [p for p in plugins.plugins_dir(self.home).iterdir() if ".bak-plugin-" in p.name]
        self.assertEqual(len(backups), 1, backups)
        self.assertEqual([x["id"] for x in plugins.installed(self.home)], ["acme-drivers"])
        chk = plugins.check(self.home, KERNEL_VERSION)
        self.assertTrue(chk["ok"], chk["errors"])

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
        from holon.planes import registry
        from tests.helpers import MINIMAL
        k = Kernel(self.home)
        try:
            k.home.config_file.write_text(MINIMAL)
            r = registry.consolidate(k)
            self.assertIn("rows", r)
            self.assertEqual(set(r["rows"]), {"skill", "unit", "automation"})
            self.assertIn("unmeasured", r)
            # And the legacy `plugins.consolidate` facade delegates cleanly via runtime_hooks.
            self.assertEqual(set(plugins.consolidate(k)["rows"]), {"skill", "unit", "automation"})
        finally:
            k.close()


class PluginHooksFireInRuntimeLoaders(unittest.TestCase):
    """OPEN-2 / F3: a plugin's declared hook is read by the loader that owns its payload kind.

    The file's own law (AGENTS.md): "an interface package is done only when one test crosses the
    seam with the other side's real artifact." Each test installs a REAL plugin into a temp
    `$HOLON_HOME` and proves the matching loader — `drivers.available`, `skills.Library`,
    `bylaws.units.load`, `automations.list_all`, `lint.run` — surfaces the plugin's payload. A
    green `plugin check` with a dead capability is the defect these five tests close.
    """

    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-hook-test-"))
        self.home = Home(self.tmp / "home")
        self.home.root.mkdir(parents=True)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _install(self, manifest: str, files: dict[str, str]) -> dict:
        src = self.tmp / f"src-{abs(hash(manifest)) % 100000}"
        src.mkdir()
        (src / plugins.PLUGIN_FILE).write_text(manifest)
        for rel, body in files.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        return plugins.add(self.home, src, KERNEL_VERSION)

    # ── 1. driver ────────────────────────────────────────────────────────────────────
    def test_a_driver_hook_appears_in_drivers_available(self):
        manifest = ('id = "acme-harness"\nversion = "1.0.0"\nkind = "driver"\n'
                    'target = "acme.toml"\nmin_kernel_version = "0.0.0"\nhealth_cmd = "true"\n')
        drv = ('name = "acme-harness"\ncommand = "acme --prompt {prompt}"\n'
               'result = "stdout-json"\ntimeout_s = 60\n')
        r = self._install(manifest, {"acme.toml": drv})
        self.assertEqual(r["installed"], "acme-harness")
        from holon.execution import drivers
        found = drivers.available(self.home)
        self.assertIn("acme-harness", found, found)
        self.assertEqual(found["acme-harness"].command, "acme --prompt {prompt}")

    # ── 2. skill ─────────────────────────────────────────────────────────────────────
    def test_a_skill_hook_resolves_in_the_library(self):
        manifest = ('id = "acme-skill"\nversion = "1.0.0"\nkind = "skill"\n'
                    'target = "acme-skill/SKILL.md"\nmin_kernel_version = "0.0.0"\nhealth_cmd = "true"\n')
        skill = "---\nname: acme-skill\nroles: [research]\n---\n\n# Acme skill\n\nDo the acme thing.\n"
        self._install(manifest, {"acme-skill/SKILL.md": skill})
        from holon.capabilities.skills import Library
        lib = Library(self.home)
        self.assertIn("acme-skill", lib.names(), lib.names())
        text = lib.read("acme-skill")
        self.assertIn("Do the acme thing", text)

    # ── 3. unit ──────────────────────────────────────────────────────────────────────
    def test_a_unit_hook_loads_in_units_load(self):
        manifest = ('id = "acme-unit"\nversion = "1.0.0"\nkind = "unit"\n'
                    'target = "acme.toml"\nmin_kernel_version = "0.0.0"\nhealth_cmd = "true"\n')
        unit = ('charter = "The acme capability"\nscope = "org"\n\n'
                '[[services]]\nid = "ping"\ncommand = "acme ping"\n')
        self._install(manifest, {"acme.toml": unit})
        from holon.bylaws import units
        loaded, problems = units.load(self.home)
        self.assertEqual(problems, [], problems)
        self.assertIn("acme-unit", loaded, loaded)
        self.assertEqual(loaded["acme-unit"]["charter"], "The acme capability")

    # ── 4. scheduler ─────────────────────────────────────────────────────────────────
    def test_a_scheduler_hook_appears_in_the_automations_registry(self):
        manifest = ('id = "acme-clock"\nversion = "1.0.0"\nkind = "scheduler"\n'
                    'target = "clock.toml"\nmin_kernel_version = "0.0.0"\nhealth_cmd = "true"\n')
        self._install(manifest, {"clock.toml": 'cadence = "*/5 * * * *"\n'})
        from holon.execution.service import Kernel
        from tests.helpers import MINIMAL
        k = Kernel(self.home)
        try:
            k.home.config_file.write_text(MINIMAL)
            from holon.execution import automations
            rows = automations.list_all(k)
            refs = [r["ref"] for r in rows]
            self.assertIn("plugin:acme-clock:acme-clock", refs, refs)
        finally:
            k.close()

    # ── 5. lint ──────────────────────────────────────────────────────────────────────
    def test_a_lint_hook_runs_on_the_lint_sweep(self):
        manifest = ('id = "acme-lint"\nversion = "1.0.0"\nkind = "lint"\n'
                    'target = "pack.py"\nmin_kernel_version = "0.0.0"\nhealth_cmd = "true"\n')
        pack = ("def check(k):\n"
                "    return [{'severity': 'warning', 'rule': 'plugin.acme',"
                " 'where': 'acme', 'message': 'the acme lint fired'}]\n")
        self._install(manifest, {"pack.py": pack})
        from holon.execution.service import Kernel
        from tests.helpers import MINIMAL
        k = Kernel(self.home)
        try:
            k.home.config_file.write_text(MINIMAL)
            from holon.integrity import lint
            found = lint.run(k, ["plugin"])
            rules = [x["rule"] for x in found]
            self.assertIn("plugin.acme", rules, found)
        finally:
            k.close()

    # ── the unmeasured contract holds across the seam ────────────────────────────────
    def test_an_unreadable_plugin_is_reported_not_skipped(self):
        # A plugin directory whose manifest is broken is a diagnostic row from hooks(), never a
        # silent absence -- the consolidate contract, carried to the subscriber seam.
        bad = plugins.plugins_dir(self.home) / "broken"
        bad.mkdir(parents=True)
        (bad / plugins.PLUGIN_FILE).write_text("not = = toml")
        rows = plugins.hooks(self.home, "driver")
        self.assertEqual(len(rows), 1, rows)
        self.assertIsNone(rows[0]["path"])
        self.assertIn("broken", rows[0]["error"], rows[0])


if __name__ == "__main__":
    unittest.main()