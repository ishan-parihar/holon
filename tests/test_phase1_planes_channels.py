"""Phase 1 contract tests: support planes, service.py facade, channel hook decoupling, and runtime fixes."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from holon.core import plugin_hooks, runtime_hooks
from holon.core.paths import Home
from holon.execution import isolation
from holon.execution.service import Kernel
from holon.integrity import doctor, heal, lint
from holon.planes import LEGACY_DEPT_TO_PLANE, PLANES, immune, platform, registry
from holon.ux import views as ux_views
from tests.helpers import MINIMAL


class PlanesAndFacadeTests(unittest.TestCase):
    def test_planes_map_legacy_support_depts(self):
        self.assertEqual(
            LEGACY_DEPT_TO_PLANE,
            {"ops": "immune", "platform-ops": "platform", "tools": "registry"},
        )
        self.assertEqual(set(PLANES), {"immune", "platform", "registry"})
        self.assertEqual(immune.PLANE["replaces_dept"], "ops")
        self.assertEqual(platform.PLANE["replaces_dept"], "platform-ops")
        self.assertEqual(registry.PLANE["replaces_dept"], "tools")

    def test_service_facade_and_extracted_mixins_respect_loc_ceilings(self):
        repo = Path(__file__).resolve().parents[1]
        service_loc = len((repo / "holon" / "execution" / "service.py").read_text().splitlines())
        self.assertLessEqual(service_loc, 700, f"service.py facade grew to {service_loc} LOC")
        for mod in (
            "kernel_authority.py",
            "kernel_lifecycle.py",
            "kernel_skills.py",
            "kernel_memory_ops.py",
            "kernel_operations.py",
        ):
            loc = len((repo / "holon" / "execution" / mod).read_text().splitlines())
            self.assertLessEqual(loc, 1200, f"{mod} exceeded 1200 LOC ({loc})")

    def test_planes_run_against_temp_home(self):
        tmp = Path(tempfile.mkdtemp(prefix="holon-planes-"))
        try:
            home = Home(tmp)
            home.root.mkdir(parents=True, exist_ok=True)
            home.config_file.write_text(MINIMAL)
            k = Kernel(home)
            try:
                disk = platform.disk_status(home)
                self.assertIn(disk["level"], {"ok", "warning", "error"})
                dbh = platform.db_health(home.work_db)
                self.assertTrue(dbh["ok"])
                self.assertEqual(dbh["synchronous"], 2)
                stag = immune.stagnation_summary(k)
                self.assertIn("open_incidents_sampled", stag)
                cons = registry.consolidate(k)
                self.assertEqual(set(cons["rows"]), {"skill", "unit", "automation"})
            finally:
                k.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ChannelHookDecouplingTests(unittest.TestCase):
    def setUp(self):
        runtime_hooks.clear_channels()

    def tearDown(self):
        runtime_hooks.clear_channels()

    def test_channel_is_a_valid_plugin_hook_kind(self):
        self.assertIn("channel", plugin_hooks.HOOK_KINDS)
        for existing in ("driver", "skill", "unit", "scheduler", "lint"):
            self.assertIn(existing, plugin_hooks.HOOK_KINDS)

    def test_zero_channel_plugins_runs_doctor_heal_lint_and_pulse_cleanly(self):
        tmp = Path(tempfile.mkdtemp(prefix="holon-nochan-"))
        try:
            home = Home(tmp)
            home.root.mkdir(parents=True, exist_ok=True)
            home.config_file.write_text(MINIMAL)
            k = Kernel(home)
            try:
                found: list[tuple[str, str, str]] = []
                doctor._channel_surfaces(k, lambda sev, chk, msg: found.append((sev, chk, msg)))
                self.assertEqual(found, [])
                self.assertEqual(heal.classify({"check": "telegram.serve"}), "report")
                self.assertEqual(k._restart_units("telegram.serve"), [])
                self.assertFalse(lint._chat_anchor_hit("telegram: 1234567890"))
                pulse = ux_views.pulse(k)
                self.assertIsInstance(pulse, dict)
            finally:
                k.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_telegram_channel_hook_registers_checks_heal_restart_and_anchor(self):
        from adapters.telegram import channel as tg_channel

        tmp = Path(tempfile.mkdtemp(prefix="holon-tgchan-"))
        try:
            home = Home(tmp)
            home.root.mkdir(parents=True, exist_ok=True)
            home.config_file.write_text(MINIMAL)
            k = Kernel(home)
            try:
                tg_channel.register()
                self.assertEqual(heal.classify({"check": "telegram.serve"}), "agent")
                self.assertEqual(heal.classify({"check": "telegram.token"}), "report")
                self.assertIn("telegram.serve", heal.all_auto_restart_checks())
                self.assertEqual(
                    k._restart_units("telegram.serve"),
                    ["holon-telegram-dashboard.service"],
                )
                self.assertTrue(lint._chat_anchor_hit("telegram: 1234567890"))
                called = []
                with mock.patch.object(
                    tg_channel, "doctor_checks", side_effect=lambda kk, add: called.append("tg")
                ):
                    tg_channel.register()
                    doctor._channel_surfaces(k, lambda *a: None)
                self.assertEqual(called, ["tg"])
            finally:
                k.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_core_modules_have_no_functional_telegram_code(self):
        repo = Path(__file__).resolve().parents[1]
        for rel in (
            "holon/integrity/doctor.py",
            "holon/integrity/heal.py",
            "holon/execution/kernel_housekeeping.py",
            "holon/execution/kernel_dispatch.py",
            "holon/execution/supervisor.py",
            "holon/ux/views.py",
            "holon/cli/ux.py",
        ):
            text = (repo / rel).read_text()
            self.assertNotIn("telegram.", text, f"functional telegram check leaked into {rel}")
            self.assertNotIn("holon-telegram-", text, f"telegram unit leaked into {rel}")
