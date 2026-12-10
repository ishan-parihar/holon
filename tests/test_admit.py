"""Hardening wave B: the universal admission gate (`holon/integrity/admit.py`).

Zero-mock: real files on disk, real subprocess smoke probes, a real Kernel for the
enforcement seams. The suite proves the gate refuses a half-baked naive script with a
structured repair envelope, that fixing what the envelope names turns the same file to
PASS, that legacy files are grandfathered, and that the creation seams (script work,
operations, schedules, plugins, skills) actually consult it.
"""
from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from holon.core.paths import Home
from holon.integrity import admit
from tests.helpers import KernelCase

# A host-home path the battery must catch, built so this published file never carries the
# literal the scrub law forbids: `/home/` + a name + `/` assembled at runtime.
HOST_DIR = "/home/" + "fixture-user"


class AdmitFile(unittest.TestCase):
    """The battery itself, on real files — needs a home root, not a Kernel."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="admit-"))
        self.home = Home(self.tmp / "home")
        self.home.root.mkdir(parents=True)
        self.dir = Path(tempfile.mkdtemp(prefix="admit-files-"))

    def script(self, name="tool.py", body="", mode=0o644):
        p = self.dir / name
        p.write_text(body)
        os.chmod(p, mode)
        return p

    # ── the half-baked naive script: every defect class at once ──────────
    def test_half_baked_script_is_refused_with_envelope(self):
        p = self.script(body=(
            "import os\n"
            "API_KEY = \"sk-abcdefghijklmnopqrstuvwxyz123456\"\n"
            "def go():\n"
            "    open(\"" + HOST_DIR + "/holon/departments/x/kb/store.json\", \"w\").write('{}')\n"
            "    return 1/0\n"))
        os.chmod(p, 0o600)
        v = admit.admit_file(p, home_root=self.home.root)
        self.assertFalse(v["ok"])
        codes = {f["error_code"] for f in v["findings"]}
        # mode, host path, plaintext secret, raw store write, missing smoke probe
        self.assertTrue({"mode_too_restrictive", "host_path", "plaintext_secret",
                         "raw_store_write", "no_smoke_probe"} <= codes, codes)
        env = v["envelope"]
        for key in ("error_code", "file", "invariant_violated", "exact_fix_steps",
                    "copy_paste_command", "reusable_primitives"):
            self.assertIn(key, env)
        self.assertTrue(env["exact_fix_steps"], "the envelope must name fix steps")
        self.assertTrue(env["copy_paste_command"], "the envelope must name a command")

    def test_fixing_what_the_envelope_names_turns_it_to_pass(self):
        p = self.script(body=(
            "import os\n"
            "def go():\n"
            "    return os.environ.get('HOLON_HOME', '.')\n"
            "if __name__ == '__main__':\n"
            "    import sys\n"
            "    if '--self-test' in sys.argv:\n"
            "        print('ok')\n"
            "        sys.exit(0)\n"))
        v = admit.admit_file(p, home_root=self.home.root)
        self.assertTrue(v["ok"], json.dumps(v["findings"], indent=1))
        self.assertIsNotNone(v["smoke"])
        self.assertEqual(v["smoke"]["exit_code"], 0)

    def test_syntax_error_is_refused(self):
        p = self.script(body="def broken(:\n    pass\n")
        v = admit.admit_file(p, home_root=self.home.root, skip_smoke=True)
        self.assertFalse(v["ok"])
        self.assertIn("syntax_error", {f["error_code"] for f in v["findings"]})

    def test_bash_n_for_shell_scripts(self):
        good = self.script("ok.sh", "#!/bin/sh\necho hi\n")
        v = admit.admit_file(good, home_root=self.home.root)
        self.assertTrue(v["ok"], json.dumps(v["findings"], indent=1))
        bad = self.script("bad.sh", "#!/bin/sh\nif then fi\n")
        v2 = admit.admit_file(bad, home_root=self.home.root)
        self.assertFalse(v2["ok"])
        self.assertIn("syntax_error", {f["error_code"] for f in v2["findings"]})

    def test_missing_self_test_is_an_error_not_a_warning(self):
        p = self.script(body="print('hello')\n")
        v = admit.admit_file(p, home_root=self.home.root)
        self.assertFalse(v["ok"])
        self.assertIn("no_smoke_probe", {f["error_code"] for f in v["findings"]})

    def test_explicit_smoke_cmd_is_run(self):
        p = self.script(body="print('hi')\n")
        v = admit.admit_file(p, home_root=self.home.root, smoke_cmd="true")
        self.assertTrue(v["ok"], json.dumps(v["findings"], indent=1))
        self.assertEqual(v["smoke"]["exit_code"], 0)
        v2 = admit.admit_file(p, home_root=self.home.root, smoke_cmd="false")
        self.assertFalse(v2["ok"])
        self.assertIn("smoke_failed", {f["error_code"] for f in v2["findings"]})

    def test_plugin_manifest_keys(self):
        d = self.dir / "plug"
        d.mkdir()
        (d / "holon.plugin.toml").write_text('id = "x"\n')
        v = admit.admit_file(d / "holon.plugin.toml", kind="plugin",
                             home_root=self.home.root, skip_smoke=True)
        self.assertFalse(v["ok"])
        self.assertIn("manifest_missing_key", {f["error_code"] for f in v["findings"]})

    def test_force_new_records_the_override(self):
        p = self.script(body="print('x')\n")
        v = admit.admit_file(p, home_root=self.home.root, force_new=True)
        self.assertTrue(v["ok"])
        self.assertTrue(v.get("forced"))


class AdmitAutomation(KernelCase):
    """Cron validity + duplicate-clock detection against live schedules."""

    def test_invalid_cron_refused(self):
        v = admit.admit_automation(self.k, cron="not a cron", kind="recurring")
        self.assertFalse(v["ok"])
        self.assertIn("cron_invalid", {f["error_code"] for f in v["findings"]})

    def test_same_cron_different_command_is_only_a_warning(self):
        # two different jobs may share a window; that is a staggered cadence, not a duplicate
        v = admit.admit_automation(self.k, cron="0 9 * * *", kind="recurring",
                                   command="echo a")
        self.assertTrue(v["ok"])

    def test_duplicate_clock_refused(self):
        # two operations with the same command+cron through the real seam
        a = self.k.add_operation("Job A", "do a thing", dept="eng", cron="15 3 * * *",
                                 command="true", why="test")
        self.k.work.decide(a["id"], "approve", "ok")
        # approving the second identical operation must refuse at schedules.insert —
        # two clocks on one job double-fire it
        b = self.k.add_operation("Job B", "do a thing", dept="eng", cron="15 3 * * *",
                                 command="true", why="test")
        with self.assertRaises(ValueError) as cm:
            self.k.work.decide(b["id"], "approve", "ok")
        self.assertIn("cron_duplicate", str(cm.exception))
        self.assertIn("Two clocks on one job", str(cm.exception))
        rows = self.k.wconn.execute(
            "SELECT COUNT(*) c FROM schedules WHERE cron='15 3 * * *' AND enabled=1").fetchone()
        self.assertEqual(rows["c"], 1)


class AdmitEnforcement(KernelCase):
    """The creation seams consult the gate; legacy files are grandfathered."""

    def setUp(self):
        super().setUp()
        self.dir = Path(tempfile.mkdtemp(prefix="admit-gate-"))

    def _bad_script(self):
        p = self.dir / "bad.py"
        p.write_text("import os\nX = '" + HOST_DIR + "/secret'\nprint(1/0)\n")
        os.chmod(p, 0o644)
        return p

    def test_add_script_work_refuses_a_failing_script(self):
        p = self._bad_script()
        # give it a passing probe so the ONLY failure is the host path — the refusal must
        # name that, proving the battery ran rather than a blanket ban
        p.write_text("import os\nX = '" + HOST_DIR + "/secret'\n"
                     "import sys\n"
                     "if '--self-test' in sys.argv: sys.exit(0)\n")
        with self.assertRaises(Exception) as cm:
            self.k.add_script_work("bad", "run the bad script", f"python3 {p}",
                                   dept="eng", author="emp:" + self.hod)
        self.assertTrue(hasattr(cm.exception, "findings"),
                        f"expected an AdmitError envelope, got {cm.exception!r}")
        codes = {f["error_code"] for f in cm.exception.findings}
        self.assertIn("host_path", codes)

    def test_add_script_work_accepts_a_clean_script(self):
        p = self.dir / "good.py"
        p.write_text("import sys\n"
                     "if '--self-test' in sys.argv: print('ok'); sys.exit(0)\n"
                     "print('done')\n")
        os.chmod(p, 0o644)
        r = self.k.add_script_work("good", "run the good script", f"python3 {p}",
                                   dept="eng", author="emp:" + self.hod)
        self.assertIn("work", r)

    def test_inline_command_without_file_passes(self):
        r = self.k.add_script_work("inline", "count lines", "wc -l < in.txt",
                                   dept="eng", author="emp:" + self.hod)
        self.assertIn("work", r)

    def test_grandfathered_legacy_file_passes(self):
        # a file whose mtime predates the admit epoch is baselined, not checked
        p = self.dir / "legacy.py"
        p.write_text("X = '" + HOST_DIR + "/old'\nprint('legacy')\n")
        os.chmod(p, 0o644)
        old = 946684800  # 2000-01-01: far before any epoch this test could stamp
        os.utime(p, (old, old))
        v = admit.gate_path(self.k, p, kind="script")
        self.assertTrue(v["ok"], json.dumps(v.get("findings"), indent=1))
        self.assertTrue(v.get("grandfathered"))

    def test_modified_legacy_file_is_checked(self):
        p = self.dir / "legacy2.py"
        p.write_text("print('v1')\n")
        os.chmod(p, 0o644)
        old = 946684800
        os.utime(p, (old, old))
        v1 = admit.gate_path(self.k, p, kind="script")
        self.assertTrue(v1["ok"])
        # now MODIFY it (new mtime + new bytes): it is a modified addition and must pass
        # the battery — and this content has no smoke probe, so it must now FAIL
        p.write_text("print('v2 — modified after baseline')\n")
        os.utime(p, None)
        v2 = admit.gate_path(self.k, p, kind="script")
        self.assertFalse(v2["ok"])
        self.assertIn("no_smoke_probe", {f["error_code"] for f in v2["findings"]})

    def test_admit_disabled_by_config(self):
        self.k.config["admit"] = {"enabled": False}
        p = self._bad_script()
        v = admit.gate_path(self.k, p, kind="script")
        self.assertTrue(v["ok"])
        self.assertEqual(v.get("enforcement"), "disabled")


class AdmitCli(KernelCase):
    """`holon admit` end-to-end through the real dispatch."""

    def test_cli_refusal_and_pass(self):
        import subprocess
        import sys
        p = Path(tempfile.mkdtemp()) / "half.py"
        p.write_text("X = '" + HOST_DIR + "/x'\n")
        env = dict(os.environ, HOLON_HOME=str(self.home.root))
        r = subprocess.run([sys.executable, "-m", "holon", "admit", str(p), "--json"],
                           capture_output=True, text=True, env=env, cwd=str(Path(__file__).resolve().parents[1]))
        self.assertEqual(r.returncode, 1)
        out = json.loads(r.stdout)
        self.assertFalse(out["ok"])
        self.assertTrue(out["envelope"]["exact_fix_steps"])

        good = Path(tempfile.mkdtemp()) / "clean.py"
        good.write_text("import sys\n"
                        "if '--self-test' in sys.argv: sys.exit(0)\nprint('ok')\n")
        r2 = subprocess.run([sys.executable, "-m", "holon", "admit", str(good), "--json"],
                            capture_output=True, text=True, env=env,
                            cwd=str(Path(__file__).resolve().parents[1]))
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertTrue(json.loads(r2.stdout)["ok"])


if __name__ == "__main__":
    unittest.main()
